"""Job folders: waiting folders, finalize naming, file access and trash."""

import json
from pathlib import Path

import pytest

from app.services import job_folders


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "Job Applications"
    monkeypatch.setenv("JOB_APPLICATIONS_DIR", str(target))
    monkeypatch.setattr(job_folders.sys, "platform", "linux")
    return target


def test_waiting_folder_saves_jd_and_link(root: Path) -> None:
    created = job_folders.create_waiting(
        "Build APIs in Python.", "https://x.io/job", ""
    )
    folder = Path(created["path"])
    assert folder.parent == root
    assert created["status"] == "waiting"
    jd = (folder / "jd.md").read_text()
    assert "Source: https://x.io/job" in jd and "Build APIs in Python." in jd
    assert [item["id"] for item in job_folders.list_folders()] == [created["id"]]


def test_link_only_uses_fetched_text(root: Path) -> None:
    created = job_folders.create_waiting("", "https://x.io/job", "Fetched posting text")
    assert "Fetched posting text" in (Path(created["path"]) / "jd.md").read_text()


def test_finalize_renames_to_company_role(root: Path) -> None:
    created = job_folders.create_waiting("JD", "", "")
    folder, meta = job_folders.finalize_meta(
        created["id"], "Acme / Inc", "Platform Engineer", "r1", "j1", "Clean JD"
    )
    assert folder.name == "Acme Inc_Platform Engineer"
    assert meta["status"] == "ready" and meta["resume_id"] == "r1"
    assert json.loads((folder / "job.json").read_text())["company"] == "Acme / Inc"
    assert (folder / "jd.md").read_text() == "Clean JD\n"


def test_finalize_never_overwrites_another_job(root: Path) -> None:
    first = job_folders.create_waiting("JD", "", "")
    second = job_folders.create_waiting("JD", "", "")
    job_folders.finalize_meta(first["id"], "Acme", "Dev", "r1", None, None)
    folder, _ = job_folders.finalize_meta(second["id"], "Acme", "Dev", "r2", None, None)
    assert folder.name == "Acme_Dev (2)"


def test_read_file_only_serves_known_files(root: Path) -> None:
    created = job_folders.create_waiting("JD", "", "")
    assert job_folders.read_file(created["id"], "jd.md").name == "jd.md"
    with pytest.raises(FileNotFoundError):
        job_folders.read_file(created["id"], "job.json")
    with pytest.raises(FileNotFoundError):
        job_folders.read_file(created["id"], "../../etc/passwd")


def test_trash_moves_folder_out(root: Path) -> None:
    created = job_folders.create_waiting("JD", "", "")
    job_folders.trash_folder(created["id"])
    assert job_folders.list_folders() == []
    assert any((root / ".trash").iterdir())


def test_html_to_text_strips_markup() -> None:
    text = job_folders._html_to_text(
        "<html><head><title>x</title></head><body><script>bad()</script>"
        "<h1>Engineer</h1><ul><li>Python</li><li>SQL &amp; APIs</li></ul></body></html>"
    )
    assert "bad()" not in text
    assert "Engineer" in text and "- Python" in text and "SQL & APIs" in text
