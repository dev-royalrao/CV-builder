"""Admin dashboard API: customers, logins, revenue, site switches and the AI choice.

Mounted under /api/v1/admin; the auth middleware lets only the admin in.
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from app import site_settings
from app.database import db
from app.models import AuthSession, Payment, Resume, User
from app.tenancy import all_owners

router = APIRouter(prefix="/admin", tags=["Admin"])
logger = logging.getLogger(__name__)


class UserUpdate(BaseModel):
    is_active: bool


class SettingsUpdate(BaseModel):
    features: dict[str, bool] | None = None
    ai_provider: site_settings.AiProvider | None = None


class PaymentIn(BaseModel):
    """A payment received outside the site (e.g. UPI), recorded by hand."""

    user_id: str = Field(max_length=64)
    amount: float = Field(gt=0, le=10_000_000, description="In rupees")
    note: str = Field(default="", max_length=200)


def _ago(**delta: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(**delta)).isoformat()


async def _scalar(stmt: Any) -> Any:
    with all_owners():
        async with db._session() as session:
            return await session.scalar(stmt)


async def _rows(stmt: Any) -> list[Any]:
    with all_owners():
        async with db._session() as session:
            return list((await session.execute(stmt)).all())


def _customers() -> Any:
    return User.role != "admin"


@router.get("/overview")
async def overview() -> dict[str, Any]:
    """Headline numbers for the dashboard."""
    now = datetime.now(timezone.utc).isoformat()
    paid = Payment.status == "paid"
    return {
        "customers": await _scalar(
            select(func.count()).select_from(User).where(_customers())
        ),
        "active_customers": await _scalar(
            select(func.count()).select_from(User).where(_customers(), User.is_active)
        ),
        "signups_7d": await _scalar(
            select(func.count())
            .select_from(User)
            .where(_customers(), User.created_at >= _ago(days=7))
        ),
        "signups_30d": await _scalar(
            select(func.count())
            .select_from(User)
            .where(_customers(), User.created_at >= _ago(days=30))
        ),
        "logins_24h": await _scalar(
            select(func.count())
            .select_from(AuthSession)
            .where(AuthSession.created_at >= _ago(hours=24))
        ),
        "active_sessions": await _scalar(
            select(func.count())
            .select_from(AuthSession)
            .where(AuthSession.revoked.is_(False), AuthSession.expires_at > now)
        ),
        "resumes_built": await _scalar(
            select(func.count()).select_from(Resume).where(Resume.is_master.is_(False))
        ),
        "master_resumes": await _scalar(
            select(func.count()).select_from(Resume).where(Resume.is_master.is_(True))
        ),
        "revenue_minor": await _scalar(
            select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(paid)
        ),
        "revenue_30d_minor": await _scalar(
            select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(
                paid, Payment.created_at >= _ago(days=30)
            )
        ),
        "payments": await _scalar(
            select(func.count()).select_from(Payment).where(paid)
        ),
        "currency": "INR",
    }


@router.get("/users")
async def users() -> dict[str, Any]:
    """Every customer with their usage and what they paid."""
    built = dict(
        await _rows(
            select(Resume.owner_id, func.count())
            .where(Resume.is_master.is_(False))
            .group_by(Resume.owner_id)
        )
    )
    paid = dict(
        await _rows(
            select(Payment.user_id, func.sum(Payment.amount_minor))
            .where(Payment.status == "paid")
            .group_by(Payment.user_id)
        )
    )
    logins = dict(
        await _rows(
            select(AuthSession.user_id, func.count()).group_by(AuthSession.user_id)
        )
    )
    rows = await _rows(
        select(User).where(_customers()).order_by(User.created_at.desc())
    )
    return {
        "users": [
            {
                "user_id": u.user_id,
                "email": u.email,
                "name": u.name,
                "is_active": u.is_active,
                "created_at": u.created_at,
                "last_login_at": u.last_login_at,
                "logins": logins.get(u.user_id, 0),
                "resumes_built": built.get(u.user_id, 0),
                "paid_minor": paid.get(u.user_id, 0) or 0,
            }
            for (u,) in rows
        ]
    }


@router.patch("/users/{user_id}")
async def update_user(user_id: str, body: UserUpdate) -> dict[str, Any]:
    """Enable or disable a customer. Disabling also logs them out everywhere."""
    async with db._write_session() as session:
        user = await session.get(User, user_id)
        if user is None or user.role == "admin":
            raise HTTPException(status_code=404, detail="Customer not found")
        user.is_active = body.is_active
        if not body.is_active:
            await session.execute(
                update(AuthSession)
                .where(AuthSession.user_id == user_id)
                .values(revoked=True)
            )
        await session.commit()
    return {"user_id": user_id, "is_active": body.is_active}


@router.post("/users/{user_id}/logout")
async def logout_user(user_id: str) -> dict[str, bool]:
    """End every session of one customer."""
    async with db._write_session() as session:
        await session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id)
            .values(revoked=True)
        )
        await session.commit()
    return {"ok": True}


@router.get("/logins")
async def logins(limit: int = 100) -> dict[str, Any]:
    """Recent logins, newest first."""
    rows = await _rows(
        select(AuthSession, User.email, User.role)
        .join(User, User.user_id == AuthSession.user_id)
        .order_by(AuthSession.created_at.desc())
        .limit(max(1, min(limit, 500)))
    )
    now = datetime.now(timezone.utc).isoformat()
    return {
        "logins": [
            {
                "email": email,
                "role": role,
                "at": s.created_at,
                "ip": s.ip,
                "device": s.user_agent,
                "active": not s.revoked and s.expires_at > now,
            }
            for s, email, role in rows
        ]
    }


@router.get("/payments")
async def payments(limit: int = 200) -> dict[str, Any]:
    """Recent payments with the customer's email."""
    rows = await _rows(
        select(Payment, User.email)
        .join(User, User.user_id == Payment.user_id, isouter=True)
        .order_by(Payment.created_at.desc())
        .limit(max(1, min(limit, 1000)))
    )
    return {
        "payments": [
            {
                "payment_id": p.payment_id,
                "email": email,
                "amount_minor": p.amount_minor,
                "currency": p.currency,
                "status": p.status,
                "provider": p.provider,
                "note": p.note,
                "created_at": p.created_at,
            }
            for p, email in rows
        ]
    }


@router.post("/payments")
async def record_payment(body: PaymentIn) -> dict[str, Any]:
    """Record money received outside the site (UPI, bank transfer)."""
    async with db._write_session() as session:
        user = await session.get(User, body.user_id)
        if user is None or user.role == "admin":
            raise HTTPException(status_code=404, detail="Customer not found")
        payment = Payment(
            payment_id=uuid4().hex,
            user_id=body.user_id,
            amount_minor=round(body.amount * 100),
            note=body.note.strip(),
        )
        session.add(payment)
        await session.commit()
    return {"payment_id": payment.payment_id}


@router.get("/settings")
async def get_settings() -> dict[str, Any]:
    """Site switches (with labels) and the AI choice."""
    values = site_settings.features()
    return {
        "features": [
            {"key": key, "label": meta["label"], "enabled": values[key]}
            for key, meta in site_settings.FEATURES.items()
        ],
        "ai": site_settings.ai_choice(),
    }


@router.put("/settings")
async def put_settings(body: SettingsUpdate) -> dict[str, Any]:
    """Turn features on or off, or switch the AI provider."""
    if body.ai_provider and not site_settings.is_ready(body.ai_provider):
        prefix = body.ai_provider.upper()
        raise HTTPException(
            status_code=400,
            detail=f"Set {prefix}_API_KEY, {prefix}_API_BASE and {prefix}_MODEL in the backend .env first.",
        )
    try:
        site_settings.save(feature_values=body.features, ai_provider=body.ai_provider)
    except OSError as e:
        logger.error("Could not save site settings: %s", e)
        raise HTTPException(status_code=500, detail="Could not save. Please try again.")
    return await get_settings()


@router.post("/ai/test")
async def test_ai() -> dict[str, Any]:
    """Send one tiny request to the chosen AI."""
    from app.llm import check_llm_health, get_llm_config

    config = get_llm_config()
    try:
        result = await check_llm_health(config)
    except Exception as e:
        logger.error("AI test failed: %s", e)
        return {
            "ok": False,
            "provider": config.provider,
            "detail": "The AI did not answer.",
        }
    return {
        "ok": bool(result.get("healthy")),
        "provider": config.provider,
        "model": config.model,
        "detail": ""
        if result.get("healthy")
        else "The AI did not answer. Check the key and model.",
    }
