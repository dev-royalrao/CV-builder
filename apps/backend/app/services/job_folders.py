"""Per-job folders on disk: ``Job Applications/<Company>_<Role>/``.

Each folder is the record of one job application. ``job.json`` holds its metadata;
next to it live ``jd.md`` (the job description), ``cover-letter.md`` and
``cover-letter.pdf``, and ``resume.pdf`` (the tailored resume). A job pasted in
the app starts as a *waiting* folder; the coding agent (``/job-creator``) reads
it, tailors the resume, writes the cover letter and calls :func:`finalize`.
"""

import asyncio
import html
import ipaddress
import json
import logging
import os
import re
import shutil
import socket
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from app.config import settings
from app.tenancy import owner_dir

logger = logging.getLogger(__name__)

META_FILE = "job.json"
JD_FILE = "jd.md"
COVER_MD = "cover-letter.md"
COVER_PDF = "cover-letter.pdf"
RESUME_PDF = "resume.pdf"
# Files the API may serve from a job folder.
SERVABLE_FILES = {JD_FILE, COVER_MD, COVER_PDF, RESUME_PDF}

STATUS_WAITING = "waiting"
STATUS_READY = "ready"

MAX_JD_CHARS = 60_000
FETCH_TIMEOUT_SECONDS = 15.0
_UNSAFE = re.compile(r"[^\w\s.&+-]", re.UNICODE)
_SPACES = re.compile(r"\s+")


class JobFolderNotFoundError(Exception):
    """No job folder has this id."""


def applications_root() -> Path:
    """Folder holding every job folder (``JOB_APPLICATIONS_DIR`` overrides it)."""
    override = os.environ.get("JOB_APPLICATIONS_DIR")
    if override:
        root = Path(override).expanduser()
    else:
        # apps/backend/data -> repository root
        root = settings.data_dir.resolve().parent.parent.parent / "Job Applications"
    root = owner_dir(root)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_name(value: str, fallback: str) -> str:
    """Turn a company or role into a Finder-friendly folder-name part."""
    cleaned = _SPACES.sub(" ", _UNSAFE.sub(" ", value or "")).strip(" .")
    return (cleaned or fallback)[:60].strip()


def _read_meta(folder: Path) -> dict[str, Any] | None:
    try:
        meta = json.loads((folder / META_FILE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return meta if isinstance(meta, dict) and meta.get("id") else None


def _write_meta(folder: Path, meta: dict[str, Any]) -> None:
    meta["updated_at"] = _now()
    (folder / META_FILE).write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _summary(folder: Path, meta: dict[str, Any]) -> dict[str, Any]:
    return {
        **meta,
        "folder_name": folder.name,
        "path": str(folder),
        "files": sorted(name for name in SERVABLE_FILES if (folder / name).is_file()),
    }


def _iter_folders() -> list[tuple[Path, dict[str, Any]]]:
    found: list[tuple[Path, dict[str, Any]]] = []
    for child in applications_root().iterdir():
        if child.is_dir():
            meta = _read_meta(child)
            if meta:
                found.append((child, meta))
    return found


def list_folders() -> list[dict[str, Any]]:
    """Every job folder, newest first."""
    items = [_summary(folder, meta) for folder, meta in _iter_folders()]
    items.sort(key=lambda m: m.get("created_at") or "", reverse=True)
    return items


def find_folder(folder_id: str) -> tuple[Path, dict[str, Any]]:
    """The folder and metadata for an id."""
    for folder, meta in _iter_folders():
        if meta["id"] == folder_id:
            return folder, meta
    raise JobFolderNotFoundError(folder_id)


def get_folder(folder_id: str) -> dict[str, Any]:
    """Summary of one job folder."""
    folder, meta = find_folder(folder_id)
    return _summary(folder, meta)


def read_file(folder_id: str, name: str) -> Path:
    """Path of a servable file in a job folder."""
    if name not in SERVABLE_FILES:
        raise FileNotFoundError(name)
    folder, _ = find_folder(folder_id)
    path = folder / name
    if not path.is_file():
        raise FileNotFoundError(name)
    return path


def _html_to_text(markup: str) -> str:
    """Rough readable text from an HTML page (scripts, styles and tags removed)."""
    markup = re.sub(
        r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", markup
    )
    markup = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr|section)>", "\n", markup)
    markup = re.sub(r"(?i)<li[^>]*>", "\n- ", markup)
    text = html.unescape(re.sub(r"<[^>]+>", " ", markup))
    lines = [_SPACES.sub(" ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _public_host(host: str) -> bool:
    """True when every address the host resolves to is on the public internet."""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    return bool(infos) and all(
        ipaddress.ip_address(info[4][0]).is_global for info in infos
    )


async def fetch_job_page(url: str) -> str:
    """Best-effort text of a job posting page. Empty when it cannot be read.

    Only public internet hosts, checked on every redirect, so a pasted link can
    never make the server call itself or the private network.
    """
    try:
        async with httpx.AsyncClient(
            timeout=FETCH_TIMEOUT_SECONDS,
            follow_redirects=False,
            headers={"User-Agent": "Mozilla/5.0 (Job Resume Creator)"},
        ) as client:
            for _ in range(5):
                parts = urlsplit(url)
                if parts.scheme not in ("http", "https") or not parts.hostname:
                    return ""
                if not await asyncio.to_thread(_public_host, parts.hostname):
                    logger.warning("Refused to fetch non-public job link %s", url)
                    return ""
                response = await client.get(url)
                if response.is_redirect:
                    url = (
                        str(response.next_request.url) if response.next_request else ""
                    )
                    continue
                response.raise_for_status()
                break
            else:
                return ""
    except httpx.HTTPError as e:
        logger.warning("Could not fetch job link %s: %s", url, e)
        return ""
    text = response.text[: MAX_JD_CHARS * 4]
    if "html" not in response.headers.get("content-type", "html"):
        return text[:MAX_JD_CHARS]
    return _html_to_text(text)[:MAX_JD_CHARS]


def create_waiting(job_description: str, url: str, fetched_text: str) -> dict[str, Any]:
    """Create a folder for a job pasted in the app, waiting for the agent."""
    folder_id = uuid4().hex[:12]
    stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
    folder = applications_root() / f"_Waiting {stamp} {folder_id[:4]}"
    folder.mkdir(parents=True, exist_ok=False)

    parts: list[str] = []
    if url:
        parts.append(f"Source: {url}\n")
    if job_description.strip():
        parts.append(job_description.strip())
    elif fetched_text:
        parts.append(
            f"<!-- Text fetched automatically from the link -->\n\n{fetched_text}"
        )
    else:
        parts.append(
            "<!-- The link could not be read automatically. "
            "Claude Code will open it when it processes this job. -->"
        )
    (folder / JD_FILE).write_text("\n".join(parts).strip() + "\n", encoding="utf-8")

    meta: dict[str, Any] = {
        "id": folder_id,
        "status": STATUS_WAITING,
        "company": "",
        "role": "",
        "url": url,
        "resume_id": None,
        "job_id": None,
        "created_at": _now(),
    }
    _write_meta(folder, meta)
    return _summary(folder, meta)


def _unique_folder(name: str, current: Path) -> Path:
    root = applications_root()
    candidate = root / name
    n = 2
    while candidate.exists() and candidate.resolve() != current.resolve():
        candidate = root / f"{name} ({n})"
        n += 1
    return candidate


def finalize_meta(
    folder_id: str,
    company: str,
    role: str,
    resume_id: str | None,
    job_id: str | None,
    job_description: str | None,
) -> tuple[Path, dict[str, Any]]:
    """Name the folder ``<Company>_<Role>``, mark it ready and store the links."""
    folder, meta = find_folder(folder_id)
    target = _unique_folder(
        f"{safe_name(company, 'Company')}_{safe_name(role, 'Role')}", folder
    )
    if target.resolve() != folder.resolve():
        folder.rename(target)
        folder = target
    if job_description and job_description.strip():
        source = f"Source: {meta['url']}\n\n" if meta.get("url") else ""
        (folder / JD_FILE).write_text(
            source + job_description.strip() + "\n", encoding="utf-8"
        )
    meta.update(
        {
            "status": STATUS_READY,
            "company": company.strip(),
            "role": role.strip(),
            "resume_id": resume_id or meta.get("resume_id"),
            "job_id": job_id or meta.get("job_id"),
        }
    )
    _write_meta(folder, meta)
    return folder, meta


def write_cover_letter_md(folder: Path, cover_letter: str | None) -> None:
    """Save the cover letter text, or remove a stale copy when there is none."""
    path = folder / COVER_MD
    if cover_letter and cover_letter.strip():
        path.write_text(cover_letter.strip() + "\n", encoding="utf-8")
    elif path.exists():
        path.unlink()


def update_meta(folder_id: str, **fields: Any) -> dict[str, Any]:
    """Merge fields into a folder's metadata."""
    folder, meta = find_folder(folder_id)
    meta.update(fields)
    _write_meta(folder, meta)
    return _summary(folder, meta)


def trash_folder(folder_id: str) -> dict[str, Any]:
    """Move a job folder to the macOS Trash (or a ``.trash`` folder elsewhere)."""
    folder, meta = find_folder(folder_id)
    trash = Path.home() / ".Trash"
    if sys.platform != "darwin" or not trash.is_dir():
        trash = applications_root() / ".trash"
        trash.mkdir(exist_ok=True)
    target = trash / folder.name
    if target.exists():
        target = trash / f"{folder.name} {datetime.now().strftime('%H%M%S')}"
    shutil.move(str(folder), str(target))
    return meta
