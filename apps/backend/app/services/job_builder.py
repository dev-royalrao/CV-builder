"""Build one job folder on the server: tailored resume, cover letter, PDFs.

Uses the app's own AI pipeline (whatever LLM_PROVIDER the .env sets), so it
works on a hosted server for every account. Runs as a background task inside
the request's account context.
"""

import asyncio
import logging
import re
from typing import Any

from app import site_settings
from app.ai_budget import operation_budget
from app.config import settings
from app.config_cache import get_content_language
from app.database import db
from app.services import job_folders
from app.services.cover_letter import generate_cover_letter
from app.services.job_folder_export import export_folder_files
from app.services.queue_worker import extract_job_details

logger = logging.getLogger(__name__)

MIN_JD_CHARS = 50
_RUNNING: set[str] = set()
_TASKS: set[asyncio.Task[None]] = set()


class BuildError(Exception):
    """A build cannot start or finish; the message is safe to show."""


def run_status(meta: dict[str, Any]) -> str | None:
    """``running`` only while this process is building it (a restart ends a build)."""
    if meta["id"] in _RUNNING:
        return "running"
    status = meta.get("run_status")
    return "failed" if status == "running" else status


def _jd_text(raw: str) -> str:
    text = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    text = re.sub(r"^Source: \S+\s*$", "", text, flags=re.M)
    return text.strip()


async def _build(folder_id: str) -> None:
    try:
        folder, meta = job_folders.find_folder(folder_id)
        jd = _jd_text((folder / job_folders.JD_FILE).read_text(encoding="utf-8"))
        if len(jd) < MIN_JD_CHARS:
            raise BuildError(
                "The job description is too short (the link could not be read). "
                "Paste the full description and add the job again."
            )
        master = await db.get_master_resume()
        if not master or master.get("processing_status") != "ready":
            raise BuildError("Add your master resume first.")

        from app.routers import resumes

        job = await db.create_job(content=jd, resume_id=master["resume_id"])
        async with operation_budget(settings.request_timeout_seconds):
            tailored, improved, _, _, _ = await resumes.execute_tailoring_pipeline(
                resume_id=master["resume_id"], job_id=job["job_id"]
            )
            if (
                site_settings.enabled("cover_letter")
                and not (tailored.get("cover_letter") or "").strip()
            ):
                letter = await generate_cover_letter(
                    improved, jd, get_content_language()
                )
                await db.update_resume(tailored["resume_id"], {"cover_letter": letter})

        guessed = extract_job_details(jd)
        stored_job = await db.get_job(job["job_id"]) or {}
        keywords = stored_job.get("job_keywords") or {}
        company = (
            meta.get("company_hint")
            or guessed["company"]
            or keywords.get("company")
            or "Company"
        )
        role = (
            meta.get("role_hint") or guessed["role"] or keywords.get("role") or "Role"
        )
        await db.update_resume(
            tailored["resume_id"], {"title": f"{role} @ {company}"[:80]}
        )
        job_folders.finalize_meta(
            folder_id, company, role, tailored["resume_id"], job["job_id"], None
        )
        result = await export_folder_files(folder_id)
        job_folders.update_meta(
            folder_id, run_status="done", build_error=" ".join(result["errors"]) or None
        )
    except BuildError as e:
        job_folders.update_meta(folder_id, run_status="failed", build_error=str(e))
    except Exception as e:
        logger.error("Job folder build %s failed: %s", folder_id, e)
        job_folders.update_meta(
            folder_id,
            run_status="failed",
            build_error="Could not build the resume and cover letter. Try again.",
        )
    finally:
        _RUNNING.discard(folder_id)


def start_build(folder_id: str) -> dict[str, Any]:
    """Start building in the background (no-op if already building)."""
    job_folders.find_folder(folder_id)  # 404 before starting
    if folder_id not in _RUNNING:
        _RUNNING.add(folder_id)
        job_folders.update_meta(folder_id, run_status="running", build_error=None)
        task = asyncio.create_task(_build(folder_id))
        _TASKS.add(task)
        task.add_done_callback(_TASKS.discard)
    return {"id": folder_id, "status": "running"}
