"""Every /api/v1 request runs as a logged-in account (or is refused).

Pure ASGI so the account's ``owner_scope`` covers the whole request, including
background tasks the route starts (they copy the context).
"""

import json
from http.cookies import SimpleCookie
from typing import Any

from starlette.types import ASGIApp, Receive, Scope, Send

from app import auth, site_settings
from app.tenancy import owner_scope

API = "/api/v1"
PUBLIC = {
    f"{API}/health",
    f"{API}/auth/login",
    f"{API}/auth/admin/login",
    f"{API}/auth/signup",
    f"{API}/auth/logout",
    f"{API}/auth/me",
}
# Readable before login (the login page loads the UI language); writes still need login.
PUBLIC_READS = {f"{API}/config/language"}
# Admin only for any method: the owner's own Claude Code, ChatGPT sign-in, tailoring queue.
ADMIN_ANY = (
    f"{API}/admin",
    f"{API}/chatgpt",
    f"{API}/job-finder/search",
    f"{API}/job-finder/scan",
    f"{API}/job-finder/runs",
)
# Admin only for writes: site-wide AI settings, API keys, prompts, reset.
ADMIN_WRITE = (f"{API}/config",)
READ_METHODS = {"GET", "HEAD", "OPTIONS"}


async def _reply(send: Send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(b"content-type", b"application/json")],
        }
    )
    await send({"type": "http.response.body", "body": body})


def _header(scope: Scope, name: bytes) -> str:
    for key, value in scope.get("headers", []):
        if key == name:
            return value.decode("latin-1")
    return ""


def session_token(scope: Scope) -> str:
    cookie = SimpleCookie()
    cookie.load(_header(scope, b"cookie"))
    morsel = cookie.get(auth.SESSION_COOKIE)
    return morsel.value if morsel else ""


def _switched_off(path: str, method: str) -> str | None:
    """The label of a site switch the admin turned off that blocks this request."""
    features = site_settings.features()
    for feature, prefixes in site_settings.FEATURE_PATHS.items():
        if not features[feature] and path.startswith(prefixes):
            return site_settings.FEATURES[feature]["label"]
    if method == "POST" and path == f"{API}/job-folders" and not features["new_jobs"]:
        return site_settings.FEATURES["new_jobs"]["label"]
    return None


class AuthMiddleware:
    """Attach the account to the request and scope all data access to it."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path: str = scope.get("path", "")
        method = scope.get("method", "GET")
        if (
            scope["type"] != "http"
            or not path.startswith(API)
            or path in PUBLIC
            or (path in PUBLIC_READS and method in READ_METHODS)
        ):
            await self.app(scope, receive, send)
            return

        # The PDF renderer (headless Chromium -> print page -> here) reads with a
        # short-lived signed token instead of a cookie.
        render = _header(scope, b"x-render-token")
        if render and method in READ_METHODS:
            owner = auth.owner_for_render_token(render)
            if owner:
                with owner_scope(owner):
                    await self.app(scope, receive, send)
                return

        user = await auth.user_for_token(session_token(scope))
        if user is None:
            await _reply(send, 401, "Sign in to continue.")
            return
        is_admin = user["role"] == "admin"
        admin_only = path.startswith(ADMIN_ANY) or (
            path.startswith(ADMIN_WRITE) and method not in READ_METHODS
        )
        if admin_only and not is_admin:
            await _reply(send, 403, "Only the site admin can do this.")
            return
        if not is_admin:
            off = _switched_off(path, method)
            if off:
                await _reply(send, 403, f"{off} is turned off right now.")
                return
        state: dict[str, Any] = scope.setdefault("state", {})
        state["user"] = user
        with owner_scope(user["user_id"]):
            await self.app(scope, receive, send)
