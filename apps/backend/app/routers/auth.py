"""Sign up, log in, log out, and who am I."""

import logging
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import auth, site_settings
from app.auth_middleware import session_token
from app.config import settings

router = APIRouter(prefix="/auth", tags=["Auth"])
logger = logging.getLogger(__name__)

# Brute-force brake: at most this many failed logins per IP+email per window.
MAX_FAILURES = 10
FAILURE_WINDOW_SECONDS = 15 * 60
# The admin login is much stricter: per IP, and a site-wide cap that stops a
# spread-out (many IPs) password guess against the one admin account.
MAX_ADMIN_FAILURES = 3
MAX_ADMIN_FAILURES_SITEWIDE = 10
ADMIN_KEY = "admin|*"
_failures: dict[str, deque[float]] = defaultdict(deque)


def signup_open() -> bool:
    """.env ALLOW_SIGNUP is the hard switch; the admin dashboard is the everyday one."""
    return settings.allow_signup and site_settings.enabled("signup")


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class SignupRequest(LoginRequest):
    name: str = Field(default="", max_length=80)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def _too_many(key: str, limit: int = MAX_FAILURES) -> bool:
    window = _failures[key]
    cutoff = time.monotonic() - FAILURE_WINDOW_SECONDS
    while window and window[0] < cutoff:
        window.popleft()
    return len(window) >= limit


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        auth.SESSION_COOKIE,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


async def _login(
    request: Request, response: Response, user: dict[str, Any]
) -> dict[str, Any]:
    token = await auth.start_session(
        user["user_id"],
        _client_ip(request),
        request.headers.get("user-agent", ""),
        admin=user["role"] == "admin",
    )
    _set_cookie(response, token)
    return {"user": user}


@router.post("/signup")
async def signup(
    body: SignupRequest, request: Request, response: Response
) -> dict[str, Any]:
    """Create a customer account and log it in."""
    if not signup_open():
        raise HTTPException(status_code=403, detail="Sign-ups are closed right now.")
    try:
        user = await auth.create_user(body.email, body.password, body.name)
    except auth.AuthError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return await _login(request, response, user)


@router.post("/login")
async def login(
    body: LoginRequest, request: Request, response: Response
) -> dict[str, Any]:
    """Log in with email and password."""
    # Keyed on the direct peer, not X-Forwarded-For (which a client can forge).
    peer = request.client.host if request.client else ""
    key = f"{peer}|{auth.normalize_email(body.email)}"
    if _too_many(key):
        raise HTTPException(
            status_code=429, detail="Too many attempts. Try again in 15 minutes."
        )
    try:
        user = await auth.authenticate(body.email, body.password, admin=False)
    except auth.AuthError as e:
        _failures[key].append(time.monotonic())
        raise HTTPException(status_code=401, detail=str(e))
    _failures.pop(key, None)
    return await _login(request, response, user)


@router.post("/admin/login")
async def admin_login(
    body: LoginRequest, request: Request, response: Response
) -> dict[str, Any]:
    """The admin's own login (customers cannot log in here, nor the admin elsewhere)."""
    peer = request.client.host if request.client else ""
    key = f"admin|{peer}"
    if _too_many(key, MAX_ADMIN_FAILURES) or _too_many(
        ADMIN_KEY, MAX_ADMIN_FAILURES_SITEWIDE
    ):
        raise HTTPException(
            status_code=429, detail="Too many attempts. Try again in 15 minutes."
        )
    try:
        user = await auth.authenticate(body.email, body.password, admin=True)
    except auth.AuthError:
        now = time.monotonic()
        _failures[key].append(now)
        _failures[ADMIN_KEY].append(now)
        logger.warning("Failed admin login from %s", peer)
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    _failures.pop(key, None)
    return await _login(request, response, user)


@router.post("/logout")
async def logout(request: Request, response: Response) -> dict[str, bool]:
    """End this session."""
    token = session_token(request.scope)
    if token:
        await auth.end_session(token)
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
async def me(request: Request) -> dict[str, Any]:
    """The logged-in account, or null."""
    user = await auth.user_for_token(session_token(request.scope))
    return {
        "user": user,
        "signup_open": signup_open(),
        "features": site_settings.features(),
    }
