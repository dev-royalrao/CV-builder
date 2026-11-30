"""Accounts: password hashing, sessions, the env admin, and PDF render tokens."""

import hashlib
import hmac
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from app.config import settings
from app.database import db
from app.models import AuthSession, User

logger = logging.getLogger(__name__)

SESSION_COOKIE = "jrc_session"
ADMIN_USER_ID = "admin"
RENDER_TOKEN_SECONDS = 300
MIN_PASSWORD_LENGTH = 8
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# scrypt parameters (RFC 7914 interactive): ~16 MB, fast enough per login.
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


class AuthError(Exception):
    """Login or sign-up refused; the message is safe to show."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _secret() -> bytes:
    if not settings.secret_key:
        # Dev fallback so a fresh checkout runs; sessions reset on restart.
        if not hasattr(_secret, "_dev"):
            logger.warning("SECRET_KEY is not set; using a temporary key.")
            _secret._dev = secrets.token_bytes(32)  # type: ignore[attr-defined]
        return _secret._dev  # type: ignore[attr-defined]
    return settings.secret_key.encode()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    digest = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt_hex), dklen=32, **_SCRYPT
    )
    return hmac.compare_digest(digest.hex(), digest_hex)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _user_dict(row: User) -> dict[str, Any]:
    return {
        "user_id": row.user_id,
        "email": row.email,
        "name": row.name,
        "role": row.role,
        "is_active": row.is_active,
        "created_at": row.created_at,
        "last_login_at": row.last_login_at,
    }


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def ensure_admin() -> None:
    """Create or refresh the admin account from ADMIN_EMAIL. The admin owns no
    resumes or jobs; it only runs the admin dashboard."""
    if not settings.admin_email:
        return
    email = normalize_email(settings.admin_email)
    async with db._write_session() as session:
        row = await session.get(User, ADMIN_USER_ID)
        if row is None:
            session.add(
                User(user_id=ADMIN_USER_ID, email=email, name="Admin", role="admin")
            )
        else:
            row.email, row.role, row.is_active = email, "admin", True
        await session.commit()


async def create_user(email: str, password: str, name: str) -> dict[str, Any]:
    email = normalize_email(email)
    if not _EMAIL.match(email):
        raise AuthError("Enter a valid email address.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AuthError(
            f"Use at least {MIN_PASSWORD_LENGTH} characters for the password."
        )
    if is_admin_email(email):
        raise AuthError("An account with this email already exists.")
    async with db._write_session() as session:
        exists = await session.scalar(select(User.user_id).where(User.email == email))
        if exists:
            raise AuthError("An account with this email already exists.")
        row = User(
            user_id=uuid4().hex,
            email=email,
            name=name.strip()[:80],
            password_hash=hash_password(password),
        )
        session.add(row)
        await session.commit()
        return _user_dict(row)


def is_admin_email(email: str) -> bool:
    return bool(settings.admin_email) and normalize_email(email) == normalize_email(
        settings.admin_email
    )


async def authenticate(email: str, password: str, *, admin: bool) -> dict[str, Any]:
    """The account for these credentials, or AuthError.

    The admin logs in only on the admin login (``admin=True``); the customer
    login never accepts the admin's credentials, and the reverse.
    """
    email = normalize_email(email)
    if admin != is_admin_email(email):
        raise AuthError("Wrong email or password.")
    if admin:
        ok = bool(settings.admin_password) and hmac.compare_digest(
            password.encode(), settings.admin_password.encode()
        )
        if not ok:
            raise AuthError("Wrong email or password.")
        await ensure_admin()
        user_id = ADMIN_USER_ID
    else:
        async with db._session() as session:
            row = await session.scalar(select(User).where(User.email == email))
        if (
            row is None
            or row.role == "admin"
            or not verify_password(password, row.password_hash)
        ):
            raise AuthError("Wrong email or password.")
        if not row.is_active:
            raise AuthError("This account is disabled. Contact support.")
        user_id = row.user_id
    async with db._write_session() as session:
        row = await session.get(User, user_id)
        row.last_login_at = _now().isoformat()
        await session.commit()
        return _user_dict(row)


ADMIN_SESSION_HOURS = 12


async def start_session(
    user_id: str, ip: str, user_agent: str, *, admin: bool = False
) -> str:
    """A new session token (returned once; only its hash is stored).
    Admin sessions last 12 hours; customer sessions SESSION_DAYS."""
    token = secrets.token_urlsafe(32)
    lifetime = (
        timedelta(hours=ADMIN_SESSION_HOURS)
        if admin
        else timedelta(days=settings.session_days)
    )
    async with db._write_session() as session:
        session.add(
            AuthSession(
                token_hash=_token_hash(token),
                user_id=user_id,
                expires_at=(_now() + lifetime).isoformat(),
                ip=ip[:64],
                user_agent=user_agent[:300],
            )
        )
        await session.commit()
    return token


async def user_for_token(token: str) -> dict[str, Any] | None:
    """The active account behind a session cookie."""
    if not token:
        return None
    async with db._session() as session:
        row = await session.get(AuthSession, _token_hash(token))
        if row is None or row.revoked or row.expires_at < _now().isoformat():
            return None
        user = await session.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    return _user_dict(user)


async def end_session(token: str) -> None:
    async with db._write_session() as session:
        row = await session.get(AuthSession, _token_hash(token))
        if row is not None:
            row.revoked = True
            await session.commit()


def render_token(owner_id: str) -> str:
    """Short-lived token letting the PDF renderer read one account's data."""
    expires = int(_now().timestamp()) + RENDER_TOKEN_SECONDS
    payload = f"{owner_id}.{expires}"
    sig = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def owner_for_render_token(token: str) -> str | None:
    try:
        owner_id, expires, sig = token.rsplit(".", 2)
    except ValueError:
        return None
    expected = hmac.new(_secret(), f"{owner_id}.{expires}".encode(), hashlib.sha256)
    if not hmac.compare_digest(expected.hexdigest(), sig):
        return None
    if not expires.isdigit() or int(expires) < _now().timestamp():
        return None
    return owner_id
