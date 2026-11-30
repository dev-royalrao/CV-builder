"""Job Finder: jobs found online, rated against the master resume, plus portal connectors.

Everything lives in two JSON files in the data folder:

- ``job_finder.json``: ``{"jobs": [...]}``, each job found by a search or a URL scan.
- ``job_connectors.json``: ``{"connectors": [...]}``, the job portals the search uses.
"""

import copy
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator

from app.config import settings
from app.tenancy import current_owner, owner_dir

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()

JobOrigin = Literal["search", "scan"]
JobStatus = Literal["new", "applied", "dismissed"]


class FoundJob(BaseModel):
    """One job found online, as the agent reports it."""

    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=8, max_length=2000, description="Job posting page")
    apply_url: str = Field(
        default="", max_length=2000, description="Direct apply page if different"
    )
    location: str = Field(default="", max_length=200)
    work_mode: str = Field(
        default="", max_length=40, description="Remote/Hybrid/On-site"
    )
    source: str = Field(default="", max_length=80, description="LinkedIn, Naukri, …")
    salary: str = Field(default="", max_length=120)
    posted: str = Field(default="", max_length=80)
    experience: str = Field(default="", max_length=80)
    rating: float = Field(ge=0, le=10, description="Fit for the master resume, 0-10")
    rating_reason: str = Field(default="", max_length=600)
    matched_skills: list[str] = Field(default_factory=list, max_length=30)
    missing_skills: list[str] = Field(default_factory=list, max_length=30)
    description: str = Field(
        default="", max_length=20_000, description="Job description text, if read"
    )

    @field_validator("url", "apply_url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        if value and urlsplit(value).scheme not in ("http", "https"):
            raise ValueError("must be an http(s) link")
        return value.strip()


DEFAULT_CONNECTORS: list[dict[str, Any]] = [
    {
        "id": "linkedin",
        "name": "LinkedIn",
        "kind": "portal",
        "enabled": True,
        "url": "",
        "hint": "Paste a LinkedIn Jobs search URL with your filters (public search pages work best).",
    },
    {
        "id": "naukri",
        "name": "Naukri",
        "kind": "portal",
        "enabled": True,
        "url": "",
        "hint": "Paste a Naukri search URL, e.g. naukri.com/python-developer-jobs-in-gurgaon.",
    },
    {
        "id": "indeed",
        "name": "Indeed",
        "kind": "portal",
        "enabled": True,
        "url": "",
        "hint": "Paste an in.indeed.com search URL.",
    },
    {
        "id": "wellfound",
        "name": "Wellfound",
        "kind": "startup",
        "enabled": True,
        "url": "",
        "hint": "Startup jobs (formerly AngelList).",
    },
    {
        "id": "instahyre",
        "name": "Instahyre",
        "kind": "startup",
        "enabled": True,
        "url": "",
        "hint": "",
    },
    {
        "id": "cutshort",
        "name": "Cutshort",
        "kind": "startup",
        "enabled": True,
        "url": "",
        "hint": "",
    },
    {
        "id": "yc",
        "name": "YC Work at a Startup",
        "kind": "startup",
        "enabled": True,
        "url": "",
        "hint": "",
    },
    {
        "id": "careers",
        "name": "Company career pages",
        "kind": "careers",
        "enabled": True,
        "url": "",
        "hint": "Greenhouse, Lever, Ashby, Workday and company sites.",
    },
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _user_data() -> Path:
    return (
        owner_dir(settings.data_dir / "users")
        if current_owner.get()
        else settings.data_dir
    )


def _jobs_path() -> Path:
    return _user_data() / "job_finder.json"


def _connectors_path() -> Path:
    return _user_data() / "job_connectors.json"


def _read(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return copy.deepcopy(default)
    except (OSError, json.JSONDecodeError) as e:
        logger.error("Could not read %s: %s", path, e)
        return copy.deepcopy(default)
    return data if isinstance(data, dict) else copy.deepcopy(default)


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def normalize_url(url: str) -> str:
    """Same posting, same key: lowercase host, no query tracking, no trailing slash."""
    parts = urlsplit(url.strip())
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, "", ""))


# ---------------------------------------------------------------- jobs


def list_jobs(include_dismissed: bool = False) -> list[dict[str, Any]]:
    """Found jobs, best rating first, then newest."""
    with _LOCK:
        jobs = _read(_jobs_path(), {"jobs": []}).get("jobs", [])
    if not include_dismissed:
        jobs = [j for j in jobs if j.get("status") != "dismissed"]
    jobs.sort(key=lambda j: j.get("found_at") or "", reverse=True)
    jobs.sort(key=lambda j: float(j.get("rating") or 0), reverse=True)
    return jobs


def get_job(job_id: str) -> dict[str, Any] | None:
    """One found job by id (dismissed ones included)."""
    return next((j for j in list_jobs(True) if j["id"] == job_id), None)


def known_urls() -> list[str]:
    """Normalized URLs of every job already found (dismissed included), to skip."""
    return [j["key"] for j in list_jobs(True) if j.get("key")]


def save_jobs(
    jobs: list[FoundJob], origin: JobOrigin, run_id: str | None
) -> dict[str, int]:
    """Add new jobs and refresh ones already found (matched by normalized URL)."""
    added = updated = 0
    with _LOCK:
        data = _read(_jobs_path(), {"jobs": []})
        stored: list[dict[str, Any]] = data.setdefault("jobs", [])
        by_key = {j.get("key"): j for j in stored}
        for job in jobs:
            key = normalize_url(job.url)
            fields = job.model_dump()
            existing = by_key.get(key)
            if existing:
                # Keep the user's status and links; refresh what the agent read.
                existing.update(
                    {k: v for k, v in fields.items() if v not in ("", [], None)}
                )
                existing["updated_at"] = _now()
                updated += 1
            else:
                record = {
                    "id": uuid4().hex[:12],
                    "key": key,
                    **fields,
                    "origin": origin,
                    "run_id": run_id,
                    "status": "new",
                    "folder_id": None,
                    "found_at": _now(),
                    "updated_at": _now(),
                }
                stored.append(record)
                by_key[key] = record
                added += 1
        _write(_jobs_path(), data)
    return {"added": added, "updated": updated}


def update_job(job_id: str, **fields: Any) -> dict[str, Any] | None:
    """Merge fields into a found job."""
    with _LOCK:
        data = _read(_jobs_path(), {"jobs": []})
        for job in data.get("jobs", []):
            if job["id"] == job_id:
                job.update(fields)
                job["updated_at"] = _now()
                _write(_jobs_path(), data)
                return job
    return None


def clear_jobs(origin: JobOrigin | None = None) -> int:
    """Remove found jobs that were never applied to (all, or one origin)."""
    with _LOCK:
        data = _read(_jobs_path(), {"jobs": []})
        jobs = data.get("jobs", [])
        keep = [
            j
            for j in jobs
            if j.get("status") == "applied"
            or (origin is not None and j.get("origin") != origin)
        ]
        data["jobs"] = keep
        _write(_jobs_path(), data)
    return len(jobs) - len(keep)


# ---------------------------------------------------------------- connectors


def list_connectors() -> list[dict[str, Any]]:
    """Every connector: the defaults merged with what the user saved."""
    with _LOCK:
        saved = _read(_connectors_path(), {"connectors": []}).get("connectors", [])
    by_id = {c.get("id"): c for c in saved if isinstance(c, dict)}
    merged: list[dict[str, Any]] = []
    for default in DEFAULT_CONNECTORS:
        merged.append({**default, **by_id.pop(default["id"], {}), "custom": False})
    for custom in by_id.values():
        merged.append({**custom, "custom": True, "kind": "custom"})
    return merged


def save_connectors(connectors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Store the user's connector settings (enabled, url, name for custom ones)."""
    default_ids = {c["id"] for c in DEFAULT_CONNECTORS}
    clean: list[dict[str, Any]] = []
    for c in connectors:
        cid = str(c.get("id") or "").strip()[:40] or uuid4().hex[:8]
        entry: dict[str, Any] = {
            "id": cid,
            "enabled": bool(c.get("enabled", True)),
            "url": str(c.get("url") or "").strip()[:2000],
        }
        if cid not in default_ids:
            name = str(c.get("name") or "").strip()[:60]
            if not name:
                continue
            entry["name"] = name
            entry["hint"] = ""
        clean.append(entry)
    with _LOCK:
        _write(_connectors_path(), {"connectors": clean})
    return list_connectors()
