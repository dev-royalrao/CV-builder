"""Tools for the per-job folders in ``Job Applications/``."""

from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from app.services import job_folders
from app.services.job_folder_export import export_folder_files


async def list_job_folders(status: str | None = None) -> dict[str, Any]:
    """List job folders. status='waiting' gives the jobs pasted in the app that still need a resume and cover letter; each has a path, its jd.md and an optional url."""
    items = job_folders.list_folders()
    if status:
        items = [item for item in items if item.get("status") == status]
    return {"root": str(job_folders.applications_root()), "items": items}


async def create_job_folder(job_description: str = "", url: str = "") -> dict[str, Any]:
    """Create a waiting job folder for a JD (or link) given in chat, so it gets its own folder like jobs pasted in the app."""
    if not job_description.strip() and not url.strip():
        raise ToolError("Give job_description or url.")
    return job_folders.create_waiting(job_description, url.strip(), "")


async def save_job_folder(
    folder_id: str,
    company: str,
    role: str,
    resume_id: str,
    job_id: str | None = None,
    job_description: str | None = None,
) -> dict[str, Any]:
    """Finish a job folder: rename it <Company>_<Role>, link the tailored resume, write jd.md (pass job_description when the folder only had a link), then render resume.pdf, cover-letter.md and cover-letter.pdf. Call after tailor_and_verify and set_cover_letter. Safe to call again after edits."""
    if not company.strip() or not role.strip():
        raise ToolError("company and role are required.")
    try:
        job_folders.finalize_meta(
            folder_id, company, role, resume_id, job_id, job_description
        )
    except job_folders.JobFolderNotFoundError as e:
        raise ToolError(f"No job folder with id {folder_id}.") from e
    return await export_folder_files(folder_id)
