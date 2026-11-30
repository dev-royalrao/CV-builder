"""Job Finder: found-job store, connectors, apply flow and the Claude runner (no real Claude)."""

from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services import (
    agent_prompts,
    claude_runner,
    job_builder,
    job_finder,
    job_folders,
)
from app.services.job_finder import FoundJob

REPO = Path(__file__).resolve().parents[4]


@pytest.fixture
def client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture(autouse=True)
def apps_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "Job Applications"
    monkeypatch.setenv("JOB_APPLICATIONS_DIR", str(target))
    return target


@pytest.fixture
def fake_claude(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Record runs instead of starting Claude Code."""
    started: list[dict[str, Any]] = []

    async def start_run(
        kind: str, prompt: str, target: str | None = None, label: str = ""
    ) -> dict[str, Any]:
        run = {"id": f"run{len(started)}", "kind": kind, "target": target}
        run.update(status="running", prompt=prompt, label=label)
        started.append(run)
        return run

    monkeypatch.setattr(claude_runner, "start_run", start_run)
    monkeypatch.setattr(claude_runner, "active_run", lambda kind, target=None: None)
    monkeypatch.setattr(claude_runner, "claude_available", lambda: True)
    return started


@pytest.fixture
def fake_builds(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record server builds instead of running the AI pipeline."""
    started: list[str] = []

    def start_build(folder_id: str) -> dict[str, Any]:
        started.append(folder_id)
        return {"id": folder_id, "status": "running"}

    monkeypatch.setattr(job_builder, "start_build", start_build)
    return started


def _job(url: str, rating: float, **extra: Any) -> FoundJob:
    return FoundJob(
        title="Backend Engineer", company="Acme", url=url, rating=rating, **extra
    )


def test_save_jobs_dedupes_by_url_and_keeps_status() -> None:
    first = job_finder.save_jobs([_job("https://x.io/jobs/1?utm=a", 7)], "search", "r1")
    assert first == {"added": 1, "updated": 0}
    stored = job_finder.list_jobs()[0]
    job_finder.update_job(stored["id"], status="applied")
    again = job_finder.save_jobs([_job("https://X.io/jobs/1/", 8.5)], "search", "r2")
    assert again == {"added": 0, "updated": 1}
    [job] = job_finder.list_jobs()
    assert job["rating"] == 8.5 and job["status"] == "applied"


def test_list_sorts_by_rating_and_hides_dismissed() -> None:
    job_finder.save_jobs(
        [
            _job("https://a.io/1", 5),
            _job("https://a.io/2", 9),
            _job("https://a.io/3", 7),
        ],
        "search",
        None,
    )
    assert [j["rating"] for j in job_finder.list_jobs()] == [9, 7, 5]
    low = job_finder.list_jobs()[-1]
    job_finder.update_job(low["id"], status="dismissed")
    assert len(job_finder.list_jobs()) == 2
    assert "https://a.io/1" in job_finder.known_urls()


def test_found_job_rejects_bad_rating_and_links() -> None:
    with pytest.raises(ValueError):
        _job("https://a.io/1", 11)
    with pytest.raises(ValueError):
        _job("javascript:alert(1)", 5)


def test_connectors_merge_defaults_and_custom() -> None:
    ids = [c["id"] for c in job_finder.list_connectors()]
    assert {"linkedin", "naukri", "indeed", "wellfound", "careers"} <= set(ids)
    saved = job_finder.save_connectors(
        [
            {"id": "naukri", "enabled": False, "url": "https://naukri.com/x"},
            {"id": "", "name": "Hirist", "enabled": True, "url": ""},
            {"id": "", "name": "", "enabled": True},  # nameless custom: dropped
        ]
    )
    naukri = next(c for c in saved if c["id"] == "naukri")
    assert naukri["enabled"] is False and naukri["url"] == "https://naukri.com/x"
    customs = [c for c in saved if c["custom"]]
    assert [c["name"] for c in customs] == ["Hirist"]


async def test_apply_creates_folder_and_starts_build(
    client: AsyncClient, fake_builds: list[str], apps_dir: Path
) -> None:
    job_finder.save_jobs(
        [
            _job(
                "https://acme.io/jobs/1",
                8,
                apply_url="https://acme.io/apply/1",
                description="Python, FastAPI.",
            )
        ],
        "search",
        None,
    )
    job_id = job_finder.list_jobs()[0]["id"]
    async with client:
        res = await client.post(f"/api/v1/job-finder/jobs/{job_id}/apply")
    assert res.status_code == 200
    body = res.json()
    assert body["apply_url"] == "https://acme.io/apply/1"
    folder = job_folders.get_folder(body["folder_id"])
    assert folder["status"] == "waiting" and folder["role_hint"] == "Backend Engineer"
    assert "Python, FastAPI." in (Path(folder["path"]) / "jd.md").read_text()
    assert fake_builds == [body["folder_id"]]
    assert job_finder.get_job(job_id)["status"] == "applied"


async def test_scan_rejects_non_http_links(
    client: AsyncClient, fake_claude: list[dict[str, Any]]
) -> None:
    async with client:
        bad = await client.post("/api/v1/job-finder/scan", json={"urls": ["ftp://x"]})
        good = await client.post(
            "/api/v1/job-finder/scan", json={"urls": ["https://acme.io/careers"]}
        )
    assert bad.status_code == 400
    assert good.status_code == 200
    assert "https://acme.io/careers" in fake_claude[0]["prompt"]


async def test_add_job_auto_builds(client: AsyncClient, fake_builds: list[str]) -> None:
    async with client:
        res = await client.post(
            "/api/v1/job-folders", json={"job_description": "A role. " * 10}
        )
    assert res.status_code == 200
    assert fake_builds == [res.json()["id"]]


def test_prompts_point_at_existing_skills() -> None:
    for prompt in (
        agent_prompts.search_prompt("remote"),
        agent_prompts.scan_prompt(["https://a.io"]),
    ):
        skill = prompt.split("Read ")[1].split(" ")[0]
        assert (REPO / skill).is_file(), skill
        assert "{run_id}" in prompt or "abc" in prompt


def test_find_claude_prefers_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "claude"
    fake.write_text("#!/bin/sh\n")
    monkeypatch.setenv("CLAUDE_BIN", str(fake))
    assert claude_runner.find_claude() == str(fake)


async def test_server_build_writes_resume_and_cover_letter(
    isolated_db: Any, sample_resume: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The server pipeline fills the folder; nothing calls Claude Code."""
    from app.routers import resumes

    master = await isolated_db.create_resume(
        content="m",
        is_master=True,
        processed_data=sample_resume,
        processing_status="ready",
    )
    calls: list[str] = []

    async def pipeline(resume_id: str, job_id: str, prompt_id: Any = None) -> Any:
        calls.append(resume_id)
        tailored = await isolated_db.create_resume(
            content="t", processed_data=sample_resume, processing_status="ready"
        )
        return tailored, sample_resume, [], "req", {}

    async def letter(*_args: Any) -> str:
        return "Dear Hiring Manager, ..."

    async def export(folder_id: str) -> dict[str, Any]:
        return {**job_folders.get_folder(folder_id), "errors": []}

    monkeypatch.setattr(resumes, "execute_tailoring_pipeline", pipeline)
    monkeypatch.setattr(job_builder, "generate_cover_letter", letter)
    monkeypatch.setattr(job_builder, "export_folder_files", export)

    created = job_folders.create_waiting(
        "Job title: Platform Engineer\nCompany: Acme Corp\n" + "Build APIs. " * 10,
        "",
        "",
    )
    job_builder.start_build(created["id"])
    for task in list(job_builder._TASKS):
        await task

    folder = job_folders.get_folder(created["id"])
    assert calls == [master["resume_id"]]
    assert folder["status"] == "ready" and folder["run_status"] == "done"
    assert folder["company"] == "Acme Corp" and folder["role"] == "Platform Engineer"
    tailored = await isolated_db.get_resume(folder["resume_id"])
    assert tailored["cover_letter"].startswith("Dear Hiring Manager")
    assert tailored["title"] == "Platform Engineer @ Acme Corp"


async def test_server_build_needs_a_real_description() -> None:
    created = job_folders.create_waiting("", "https://example.com/job", "")
    job_builder.start_build(created["id"])
    for task in list(job_builder._TASKS):
        await task
    folder = job_folders.get_folder(created["id"])
    assert folder["run_status"] == "failed"
    assert "too short" in folder["build_error"]
