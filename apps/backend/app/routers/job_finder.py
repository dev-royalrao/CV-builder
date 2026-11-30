"""Job Finder: search online, scan URLs, rate jobs, and apply with one click."""

import logging
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import claude_runner, job_builder, job_finder, job_folders
from app.services.agent_prompts import scan_prompt, search_prompt

router = APIRouter(prefix="/job-finder", tags=["Job finder"])
logger = logging.getLogger(__name__)

MAX_SCAN_URLS = 20


class SearchRequest(BaseModel):
    """Optional extra focus for a search (e.g. 'remote only', 'fintech')."""

    focus: str = Field(default="", max_length=500)


class ScanRequest(BaseModel):
    """Company career pages or job links to scan."""

    urls: list[str] = Field(min_length=1, max_length=MAX_SCAN_URLS)


class ConnectorIn(BaseModel):
    """One connector as the settings page sends it."""

    id: str = Field(default="", max_length=40)
    name: str = Field(default="", max_length=60)
    enabled: bool = True
    url: str = Field(default="", max_length=2000)


class ConnectorsRequest(BaseModel):
    """Every connector's settings."""

    connectors: list[ConnectorIn] = Field(max_length=40)


def _valid_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def _no_claude() -> HTTPException:
    return HTTPException(
        status_code=503,
        detail="Claude Code was not found on this Mac. Install it or open the Claude app once.",
    )


async def _start(
    kind: claude_runner.RunKind, prompt: str, target: str | None, label: str
) -> dict[str, Any]:
    try:
        return await claude_runner.start_run(kind, prompt, target=target, label=label)
    except claude_runner.ClaudeNotFoundError:
        raise _no_claude()
    except OSError as e:
        logger.error("Could not start Claude Code: %s", e)
        raise HTTPException(status_code=500, detail="Could not start Claude Code.")


async def start_folder_build(folder_id: str, label: str = "") -> dict[str, Any]:
    """Build one job folder on the server with the app's AI (see job_builder)."""
    return job_builder.start_build(folder_id)


@router.get("")
async def get_job_finder() -> dict[str, Any]:
    """Found jobs plus the latest search and scan runs."""
    searches = claude_runner.list_runs("search")
    scans = claude_runner.list_runs("scan")
    return {
        "jobs": job_finder.list_jobs(),
        "search_run": searches[0] if searches else None,
        "scan_run": scans[0] if scans else None,
        "claude_available": claude_runner.claude_available(),
        "connectors_enabled": sum(
            1 for c in job_finder.list_connectors() if c.get("enabled")
        ),
    }


@router.post("/search")
async def start_search(request: SearchRequest) -> dict[str, Any]:
    """Search the web for jobs that fit the master resume."""
    running = claude_runner.active_run("search")
    if running:
        return running
    return await _start("search", search_prompt(request.focus), None, "Job search")


@router.post("/scan")
async def start_scan(request: ScanRequest) -> dict[str, Any]:
    """Read company career pages or job links and keep the best openings."""
    urls = list(dict.fromkeys(u.strip() for u in request.urls if u.strip()))
    bad = [u for u in urls if not _valid_url(u)]
    if bad or not urls:
        raise HTTPException(status_code=400, detail="Use full links (https://…).")
    running = claude_runner.active_run("scan")
    if running:
        return running
    return await _start("scan", scan_prompt(urls), None, f"Scan {len(urls)} link(s)")


@router.post("/jobs/{job_id}/apply")
async def apply_to_job(job_id: str) -> dict[str, Any]:
    """Add the job to Job Applications and start building its resume and cover letter."""
    job = job_finder.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    apply_url = job.get("apply_url") or job["url"]
    folder_id = job.get("folder_id")
    try:
        if not folder_id or not _folder_exists(folder_id):
            jd = job.get("description") or ""
            header = f"{job['title']} at {job['company']}"
            if job.get("location"):
                header += f" ({job['location']})"
            created = job_folders.create_waiting(
                f"{header}\n\n{jd}".strip(), job["url"], ""
            )
            folder_id = created["id"]
            job_folders.update_meta(
                folder_id, company_hint=job["company"], role_hint=job["title"]
            )
    except OSError as e:
        logger.error("Could not create folder for found job %s: %s", job_id, e)
        raise HTTPException(status_code=500, detail="Could not create the job folder.")
    job_finder.update_job(job_id, status="applied", folder_id=folder_id)
    folder = job_folders.get_folder(folder_id)
    run = None
    if folder.get("status") == job_folders.STATUS_WAITING:
        run = await start_folder_build(folder_id, f"{job['title']} @ {job['company']}")
    return {"apply_url": apply_url, "folder_id": folder_id, "run": run}


def _folder_exists(folder_id: str) -> bool:
    try:
        job_folders.find_folder(folder_id)
    except job_folders.JobFolderNotFoundError:
        return False
    return True


@router.post("/jobs/{job_id}/dismiss")
async def dismiss_job(job_id: str) -> dict[str, Any]:
    """Hide a found job (later searches skip it)."""
    job = job_finder.update_job(job_id, status="dismissed")
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.delete("/jobs")
async def clear_jobs(origin: job_finder.JobOrigin | None = None) -> dict[str, int]:
    """Clear found jobs you have not applied to."""
    return {"removed": job_finder.clear_jobs(origin)}


@router.get("/runs/{run_id}")
async def get_run(run_id: str) -> dict[str, Any]:
    """A run's status and its output so far."""
    run = claude_runner.get_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return {**run, "output": claude_runner.read_log(run_id)}


@router.post("/runs/{run_id}/stop")
async def stop_run(run_id: str) -> dict[str, bool]:
    """Stop a running search, scan or build."""
    return {"stopped": claude_runner.stop_run(run_id)}


@router.get("/connectors")
async def get_connectors() -> dict[str, Any]:
    """Job portals the search uses."""
    return {"connectors": job_finder.list_connectors()}


@router.put("/connectors")
async def put_connectors(request: ConnectorsRequest) -> dict[str, Any]:
    """Save which portals are on, their search URLs, and custom sources."""
    for c in request.connectors:
        if c.url and not _valid_url(c.url):
            raise HTTPException(
                status_code=400,
                detail=f"“{c.name or c.id}” needs a full link (https://…).",
            )
    return {
        "connectors": job_finder.save_connectors(
            [c.model_dump() for c in request.connectors]
        )
    }
