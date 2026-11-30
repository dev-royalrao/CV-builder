"""Tools for the Job Finder page: what to search, and where to store what you found."""

from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError

from app.database import db
from app.services import job_finder
from app.services.job_finder import FoundJob


async def get_job_finder_context() -> dict[str, Any]:
    """Before a job search or scan: the default master resume id, the job portals the user switched on (with any search URL they saved), and the URLs already found (skip those)."""
    masters = await db.list_master_resumes()
    default = next((m for m in masters if m.get("is_default_master")), None) or (
        masters[0] if masters else None
    )
    return {
        "master_resume_id": default["resume_id"] if default else None,
        "connectors": [
            {k: c.get(k) for k in ("id", "name", "kind", "url", "hint")}
            for c in job_finder.list_connectors()
            if c.get("enabled")
        ],
        "known_urls": job_finder.known_urls(),
    }


async def save_found_jobs(
    jobs: list[FoundJob],
    origin: Literal["search", "scan"] = "search",
    run_id: str | None = None,
) -> dict[str, Any]:
    """Store jobs you found and rated (0-10 fit for the master resume) so the Job Finder page lists them. Jobs already stored (same URL) are refreshed, not duplicated. Call it as you go, in batches."""
    if not jobs:
        raise ToolError("Pass at least one job.")
    counts = job_finder.save_jobs(jobs, origin, run_id)
    return {**counts, "total": len(job_finder.list_jobs())}
