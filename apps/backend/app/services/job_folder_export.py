"""Write a job folder's files (resume and cover letter PDFs) from the database."""

import logging
from pathlib import Path
from typing import Any

from app.config import settings
from app.database import db
from app.pdf import PRINT_ERROR_SELECTOR, PDFRenderError, render_resume_pdf
from app.schemas.models import PageFitSettings
from app.services import job_folders
from app.services.page_fit import print_margins, resume_print_url

logger = logging.getLogger(__name__)


async def export_folder_files(folder_id: str) -> dict[str, Any]:
    """Refresh ``resume.pdf``, ``cover-letter.md`` and ``cover-letter.pdf``.

    Returns the folder summary plus ``errors``: one short message per file that
    could not be written (for example when the web app is not running).
    """
    folder, meta = job_folders.find_folder(folder_id)
    errors: list[str] = []
    resume_id = meta.get("resume_id")
    if not resume_id:
        return {
            **job_folders.get_folder(folder_id),
            "errors": ["No resume linked yet."],
        }

    resume = await db.get_resume(resume_id)
    if not resume:
        return {
            **job_folders.get_folder(folder_id),
            "errors": ["The linked resume no longer exists."],
        }

    fit = PageFitSettings()
    try:
        pdf = await render_resume_pdf(
            resume_print_url(resume_id, fit), fit.pageSize, margins=print_margins(fit)
        )
        (folder / job_folders.RESUME_PDF).write_bytes(pdf)
    except PDFRenderError as e:
        logger.error("Resume PDF render failed for folder %s: %s", folder_id, e)
        errors.append("Resume PDF could not be rendered. Is the web app running?")

    cover_letter = resume.get("cover_letter")
    job_folders.write_cover_letter_md(folder, cover_letter)
    cover_pdf = folder / job_folders.COVER_PDF
    if cover_letter and cover_letter.strip():
        url = f"{settings.frontend_base_url}/print/cover-letter/{resume_id}?pageSize={fit.pageSize}"
        try:
            pdf = await render_resume_pdf(
                url,
                fit.pageSize,
                selector=f".cover-letter-print, {PRINT_ERROR_SELECTOR}",
            )
            cover_pdf.write_bytes(pdf)
        except PDFRenderError as e:
            logger.error("Cover letter PDF failed for folder %s: %s", folder_id, e)
            errors.append("Cover letter PDF could not be rendered.")
    elif cover_pdf.exists():
        Path(cover_pdf).unlink()

    return {**job_folders.get_folder(folder_id), "errors": errors}
