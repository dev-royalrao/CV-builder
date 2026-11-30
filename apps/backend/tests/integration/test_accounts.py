"""Accounts: login, admin, and that one customer can never reach another's data."""

from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

import app.database as database
from app import auth
from app.config import settings
from app.main import app
from app.routers import auth as auth_router
from app.services import job_folders
from app.tenancy import owner_scope

pytestmark = pytest.mark.real_auth


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _signup(client: AsyncClient, email: str) -> dict[str, Any]:
    res = await client.post(
        "/api/v1/auth/signup", json={"email": email, "password": "correct horse 1"}
    )
    assert res.status_code == 200, res.text
    return res.json()["user"]


async def _resume_for(owner: str, sample: dict[str, Any]) -> str:
    with owner_scope(owner):
        row = await database.db.create_resume(
            content="x",
            is_master=True,
            processed_data=sample,
            processing_status="ready",
        )
    return row["resume_id"]


@pytest.fixture(autouse=True)
def _clean_failures() -> None:
    auth_router._failures.clear()


async def test_api_needs_login() -> None:
    async with _client() as client:
        res = await client.get("/api/v1/resumes/list")
        language = await client.get("/api/v1/config/language")
        change = await client.put(
            "/api/v1/config/language", json={"content_language": "es"}
        )
    assert res.status_code == 401
    assert language.status_code == 200  # the login page shows in the right language
    assert change.status_code == 401


async def test_customers_only_see_their_own_resumes(sample_resume: dict) -> None:
    async with _client() as a_client, _client() as b_client:
        a = await _signup(a_client, "a@example.com")
        b = await _signup(b_client, "b@example.com")
        a_resume = await _resume_for(a["user_id"], sample_resume)
        b_resume = await _resume_for(b["user_id"], sample_resume)

        listed = await a_client.get("/api/v1/resumes/list?include_master=true")
        ids = [r["resume_id"] for r in listed.json()["data"]]
        assert ids == [a_resume]

        assert (
            await a_client.get(f"/api/v1/resumes?resume_id={b_resume}")
        ).status_code == 404
        assert (await a_client.delete(f"/api/v1/resumes/{b_resume}")).status_code == 404
        patch = await a_client.patch(
            f"/api/v1/resumes/{b_resume}/title", json={"title": "taken"}
        )
        assert patch.status_code == 404

    with owner_scope(b["user_id"]):
        kept = await database.db.get_resume(b_resume)
    assert kept is not None and kept.get("title") != "taken"


async def test_job_folders_are_per_account(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("JOB_APPLICATIONS_DIR", str(tmp_path / "apps"))
    async with _client() as a_client, _client() as b_client:
        await _signup(a_client, "a@example.com")
        await _signup(b_client, "b@example.com")
        made = await a_client.post(
            "/api/v1/job-folders",
            json={"job_description": "Backend role. " * 10, "auto_build": False},
        )
        assert made.status_code == 200
        folder_id = made.json()["id"]
        assert (await b_client.get("/api/v1/job-folders")).json()["items"] == []
        assert (
            await b_client.get(f"/api/v1/job-folders/{folder_id}")
        ).status_code == 404
        assert (
            await b_client.delete(f"/api/v1/job-folders/{folder_id}")
        ).status_code == 404
        files = await b_client.get(f"/api/v1/job-folders/{folder_id}/files/jd.md")
        assert files.status_code == 404


async def test_admin_login_from_env_and_admin_only_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "admin_email", "Owner@Example.com")
    monkeypatch.setattr(settings, "admin_password", "admin pass 123")
    async with _client() as admin, _client() as customer:
        bad = await admin.post(
            "/api/v1/auth/admin/login",
            json={"email": "owner@example.com", "password": "nope"},
        )
        assert bad.status_code == 401
        # The customer login page never accepts the admin.
        wrong_door = await admin.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.com", "password": "admin pass 123"},
        )
        assert wrong_door.status_code == 401
        ok = await admin.post(
            "/api/v1/auth/admin/login",
            json={"email": "owner@example.com", "password": "admin pass 123"},
        )
        assert ok.status_code == 200 and ok.json()["user"]["role"] == "admin"
        await _signup(customer, "c@example.com")

        body = {"provider": "openai", "model": "gpt-4o-mini"}
        assert (
            await customer.put("/api/v1/config/llm-api-key", json=body)
        ).status_code == 403
        assert (await customer.post("/api/v1/config/reset", json={})).status_code == 403
        assert (
            await customer.post("/api/v1/job-finder/search", json={})
        ).status_code == 403
        # Nobody can register as the admin's email.
        taken = await customer.post(
            "/api/v1/auth/signup",
            json={"email": "owner@example.com", "password": "whatever123"},
        )
        assert taken.status_code == 400


async def test_logout_ends_the_session() -> None:
    async with _client() as client:
        await _signup(client, "a@example.com")
        assert (await client.get("/api/v1/resumes/list")).status_code == 200
        token = client.cookies.get(auth.SESSION_COOKIE)
        await client.post("/api/v1/auth/logout")
        client.cookies.set(auth.SESSION_COOKIE, token)  # replaying the old cookie
        assert (await client.get("/api/v1/resumes/list")).status_code == 401


async def test_render_token_reads_only_its_account(sample_resume: dict) -> None:
    a_resume = await _resume_for("acct-a", sample_resume)
    b_resume = await _resume_for("acct-b", sample_resume)
    token = auth.render_token("acct-a")
    async with _client() as client:
        headers = {"X-Render-Token": token}
        own = await client.get(f"/api/v1/resumes?resume_id={a_resume}", headers=headers)
        other = await client.get(
            f"/api/v1/resumes?resume_id={b_resume}", headers=headers
        )
        forged = await client.get(
            f"/api/v1/resumes?resume_id={b_resume}",
            headers={"X-Render-Token": token.replace("acct-a", "acct-b", 1)},
        )
        write = await client.delete(f"/api/v1/resumes/{a_resume}", headers=headers)
    assert own.status_code == 200
    assert other.status_code == 404
    assert forged.status_code == 401
    assert write.status_code == 401


async def test_login_attempts_are_limited() -> None:
    async with _client() as client:
        await _signup(client, "a@example.com")
        for _ in range(auth_router.MAX_FAILURES):
            res = await client.post(
                "/api/v1/auth/login", json={"email": "a@example.com", "password": "bad"}
            )
            assert res.status_code == 401
        blocked = await client.post(
            "/api/v1/auth/login",
            json={"email": "a@example.com", "password": "correct horse 1"},
        )
    assert blocked.status_code == 429


async def test_signup_can_be_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "allow_signup", False)
    async with _client() as client:
        res = await client.post(
            "/api/v1/auth/signup",
            json={"email": "x@example.com", "password": "12345678"},
        )
    assert res.status_code == 403


def test_password_hash_round_trip() -> None:
    stored = auth.hash_password("s3cret pass")
    assert stored.startswith("scrypt$") and "s3cret" not in stored
    assert auth.verify_password("s3cret pass", stored)
    assert not auth.verify_password("other", stored)


async def test_job_links_to_private_addresses_are_not_fetched() -> None:
    for url in ("http://127.0.0.1:8000/api/v1/health", "http://169.254.169.254/latest"):
        assert await job_folders.fetch_job_page(url) == ""
