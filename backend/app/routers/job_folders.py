"""Job folders: one folder per job with its JD, cover letter and tailored resume."""

import logging
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import site_settings
from app.database import db
from app.services import job_builder, job_folders
from app.services.job_folder_export import export_folder_files

router = APIRouter(prefix="/job-folders", tags=["Job folders"])
logger = logging.getLogger(__name__)

MEDIA_TYPES = {".md": "text/markdown; charset=utf-8", ".pdf": "application/pdf"}


class JobFolderCreateRequest(BaseModel):
    """A job pasted in the app: the description, a link to it, or both."""

    job_description: str = Field(default="", max_length=job_folders.MAX_JD_CHARS)
    url: str = Field(default="", max_length=2000)
    auto_build: bool = True


class CoverLetterUpdateRequest(BaseModel):
    """New cover letter text for a job folder."""

    content: str = Field(max_length=20_000)


def _not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Job not found")


@router.get("")
async def list_job_folders() -> dict[str, Any]:
    """Every job folder, newest first, with its background build status."""
    items = [
        {**item, "run_status": job_builder.run_status(item)}
        for item in job_folders.list_folders()
    ]
    return {"items": items}


@router.post("")
async def create_job_folder(request: JobFolderCreateRequest) -> dict[str, Any]:
    """Save a pasted JD and/or link, then build its resume and cover letter."""
    text = request.job_description.strip()
    url = request.url.strip()
    if url:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise HTTPException(
                status_code=400, detail="Enter a full link (https://…)."
            )
    if not text and not url:
        raise HTTPException(
            status_code=400, detail="Paste a job description or a link."
        )
    fetched = (
        await job_folders.fetch_job_page(url)
        if url and not text and site_settings.enabled("job_links")
        else ""
    )
    try:
        created = job_folders.create_waiting(text, url, fetched)
    except OSError as e:
        logger.error("Could not create job folder: %s", e)
        raise HTTPException(status_code=500, detail="Could not create the job folder.")
    if request.auto_build:
        job_builder.start_build(created["id"])
        created = {**job_folders.get_folder(created["id"]), "run_status": "running"}
    return created


@router.post("/{folder_id}/build")
async def build_job_folder(folder_id: str) -> dict[str, Any]:
    """Build (or rebuild) this job's resume and cover letter in the background."""
    try:
        return job_builder.start_build(folder_id)
    except job_folders.JobFolderNotFoundError:
        raise _not_found()


@router.get("/{folder_id}")
async def get_job_folder(folder_id: str) -> dict[str, Any]:
    """One job folder."""
    try:
        return job_folders.get_folder(folder_id)
    except job_folders.JobFolderNotFoundError:
        raise _not_found()


@router.get("/{folder_id}/files/{name}")
async def get_job_folder_file(folder_id: str, name: str) -> FileResponse:
    """A file from a job folder (shown inline in the browser)."""
    try:
        path = job_folders.read_file(folder_id, name)
    except (job_folders.JobFolderNotFoundError, FileNotFoundError):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES.get(path.suffix, "application/octet-stream"),
        content_disposition_type="inline",
        filename=path.name,
        headers={"Cache-Control": "no-store"},
    )


@router.post("/{folder_id}/refresh")
async def refresh_job_folder(folder_id: str) -> dict[str, Any]:
    """Re-render the resume and cover letter files after edits in the editor."""
    try:
        return await export_folder_files(folder_id)
    except job_folders.JobFolderNotFoundError:
        raise _not_found()


@router.put("/{folder_id}/cover-letter")
async def update_job_cover_letter(
    folder_id: str, request: CoverLetterUpdateRequest
) -> dict[str, Any]:
    """Save edited cover letter text, then refresh the folder's files."""
    try:
        _, meta = job_folders.find_folder(folder_id)
    except job_folders.JobFolderNotFoundError:
        raise _not_found()
    resume_id = meta.get("resume_id")
    if not resume_id or not await db.get_resume(resume_id):
        raise HTTPException(status_code=409, detail="This job has no resume yet.")
    await db.update_resume(resume_id, {"cover_letter": request.content})
    return await export_folder_files(folder_id)


@router.delete("/{folder_id}")
async def delete_job_folder(folder_id: str) -> dict[str, bool]:
    """Move the job folder to the Trash and delete its tailored resume."""
    try:
        meta = job_folders.trash_folder(folder_id)
    except job_folders.JobFolderNotFoundError:
        raise _not_found()
    except OSError as e:
        logger.error("Could not delete folder %s: %s", folder_id, e)
        raise HTTPException(status_code=500, detail="Could not delete the job.")
    resume_id = meta.get("resume_id")
    if resume_id:
        resume = await db.get_resume(resume_id)
        if resume and not resume.get("is_master"):
            await db.delete_resume(resume_id)
    return {"ok": True}
