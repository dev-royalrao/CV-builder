"""Admin dashboard API and the site switches it controls."""

from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import app
from app.routers import auth as auth_router

pytestmark = pytest.mark.real_auth


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture(autouse=True)
def admin_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "admin_email", "boss@example.com")
    monkeypatch.setattr(settings, "admin_password", "boss pass 456")
    monkeypatch.setattr(settings, "gemini_api_key", "g-key")
    monkeypatch.setattr(settings, "groq_api_key", "")
    auth_router._failures.clear()


async def _admin(client: AsyncClient) -> None:
    res = await client.post(
        "/api/v1/auth/admin/login",
        json={"email": "boss@example.com", "password": "boss pass 456"},
    )
    assert res.status_code == 200, res.text


async def _customer(
    client: AsyncClient, email: str = "c@example.com"
) -> dict[str, Any]:
    res = await client.post(
        "/api/v1/auth/signup", json={"email": email, "password": "cust pass 789"}
    )
    assert res.status_code == 200, res.text
    return res.json()["user"]


async def test_customers_cannot_use_the_admin_api_or_admin_login() -> None:
    async with _client() as c:
        await _customer(c)
        assert (await c.get("/api/v1/admin/overview")).status_code == 403
        res = await c.post(
            "/api/v1/auth/admin/login",
            json={"email": "c@example.com", "password": "cust pass 789"},
        )
        assert res.status_code == 401


async def test_admin_login_locks_after_three_failures() -> None:
    async with _client() as c:
        for _ in range(auth_router.MAX_ADMIN_FAILURES):
            bad = await c.post(
                "/api/v1/auth/admin/login",
                json={"email": "boss@example.com", "password": "guess"},
            )
            assert bad.status_code == 401
        locked = await c.post(
            "/api/v1/auth/admin/login",
            json={"email": "boss@example.com", "password": "boss pass 456"},
        )
    assert locked.status_code == 429


async def test_overview_users_payments_and_disable() -> None:
    async with _client() as admin, _client() as cust:
        user = await _customer(cust)
        await _admin(admin)
        paid = await admin.post(
            "/api/v1/admin/payments",
            json={"user_id": user["user_id"], "amount": 499.5, "note": "UPI"},
        )
        assert paid.status_code == 200
        overview = (await admin.get("/api/v1/admin/overview")).json()
        assert overview["customers"] == 1 and overview["revenue_minor"] == 49950
        users = (await admin.get("/api/v1/admin/users")).json()["users"]
        assert [(u["email"], u["paid_minor"]) for u in users] == [
            ("c@example.com", 49950)
        ]
        logins = (await admin.get("/api/v1/admin/logins")).json()["logins"]
        assert {entry["email"] for entry in logins} == {
            "c@example.com",
            "boss@example.com",
        }

        assert (await cust.get("/api/v1/resumes/list")).status_code == 200
        off = await admin.patch(
            f"/api/v1/admin/users/{user['user_id']}", json={"is_active": False}
        )
        assert off.status_code == 200
        # Disabling logs the customer out and blocks new logins.
        assert (await cust.get("/api/v1/resumes/list")).status_code == 401
        again = await cust.post(
            "/api/v1/auth/login",
            json={"email": "c@example.com", "password": "cust pass 789"},
        )
        assert again.status_code == 401


async def test_switches_turn_features_off_for_customers_only() -> None:
    async with _client() as admin, _client() as cust:
        await _customer(cust)
        await _admin(admin)
        res = await admin.put(
            "/api/v1/admin/settings",
            json={
                "features": {"resume_maker": False, "new_jobs": False, "signup": False}
            },
        )
        assert res.status_code == 200
        values = {f["key"]: f["enabled"] for f in res.json()["features"]}
        assert values["resume_maker"] is False and values["job_finder"] is True

        wizard = await cust.post("/api/v1/resume-wizard/turn", json={})
        assert wizard.status_code == 403
        add = await cust.post("/api/v1/job-folders", json={"job_description": "x" * 60})
        assert add.status_code == 403
        assert (await cust.get("/api/v1/auth/me")).json()["features"][
            "new_jobs"
        ] is False

    async with _client() as newcomer:
        closed = await newcomer.post(
            "/api/v1/auth/signup",
            json={"email": "n@example.com", "password": "12345678"},
        )
    assert closed.status_code == 403


async def test_ai_choice_needs_a_key_and_drives_the_llm_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.llm import get_llm_config

    monkeypatch.setattr(settings, "llm_from_env", True)
    async with _client() as admin:
        await _admin(admin)
        no_key = await admin.put("/api/v1/admin/settings", json={"ai_provider": "groq"})
        assert no_key.status_code == 400
        ok = await admin.put("/api/v1/admin/settings", json={"ai_provider": "gemini"})
        assert ok.status_code == 200 and ok.json()["ai"]["provider"] == "gemini"
    config = get_llm_config()
    assert config.provider == "gemini" and config.api_key == "g-key"


async def test_admin_login_locks_site_wide_after_ten_failures() -> None:
    """Guesses spread over many addresses still lock the admin login."""
    from app.routers.auth import ADMIN_KEY, MAX_ADMIN_FAILURES_SITEWIDE

    assert MAX_ADMIN_FAILURES_SITEWIDE == 10
    auth_router._failures[ADMIN_KEY].extend([__import__("time").monotonic()] * 10)
    async with _client() as c:
        locked = await c.post(
            "/api/v1/auth/admin/login",
            json={"email": "boss@example.com", "password": "boss pass 456"},
        )
    assert locked.status_code == 429


async def test_openai_compatible_gateway_is_chosen_with_its_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.llm import get_llm_config

    monkeypatch.setattr(settings, "llm_from_env", True)
    monkeypatch.setattr(settings, "omniroute_api_base", "https://omni.example.com/v1")
    monkeypatch.setattr(settings, "omniroute_model", "auto")
    async with _client() as admin:
        await _admin(admin)
        half = await admin.put(
            "/api/v1/admin/settings", json={"ai_provider": "freellmapi"}
        )
        assert half.status_code == 400  # nothing set for it yet
        ok = await admin.put(
            "/api/v1/admin/settings", json={"ai_provider": "omniroute"}
        )
        assert ok.status_code == 200
        ready = {p["id"]: p["ready"] for p in ok.json()["ai"]["providers"]}
        assert ready == {
            "gemini": True,
            "groq": False,
            "omniroute": True,
            "freellmapi": False,
        }
    config = get_llm_config()
    assert config.provider == "openai_compatible"
    assert config.api_base == "https://omni.example.com/v1" and config.model == "auto"
