"""
Лимиты AI-запросов.
- Белый список (is_unlimited) — безлимит (10^9).
- PRO / PRO_6M — дневной лимит из настроек.
- FREE — дневной лимит из настроек.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.constants import PlanType
from app.database.models import AIUsage, Subscription


logger = logging.getLogger(__name__)
MSK = timezone(timedelta(hours=3))
UNLIMITED = 10**9


def _today_start_msk() -> datetime:
    now = datetime.now(MSK)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


async def get_today_ai_count(session: AsyncSession, user_id: int) -> int:
    start = _today_start_msk()
    stmt = select(func.count(AIUsage.id)).where(
        AIUsage.user_id == user_id,
        AIUsage.created_at >= start,
        AIUsage.success.is_(True),
    )
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def get_user_plan(session: AsyncSession, user_id: int) -> str:
    stmt = select(Subscription).where(Subscription.user_id == user_id)
    result = await session.execute(stmt)
    sub = result.scalar_one_or_none()
    if sub is None:
        return PlanType.FREE.value
    if sub.is_unlimited:
        return "unlimited"
    if sub.plan in (PlanType.PRO, PlanType.PRO_6M) and sub.expires_at is not None:
        now = datetime.now(timezone.utc)
        if sub.expires_at < now:
            return PlanType.FREE.value
    return sub.plan.value


async def get_daily_limit(plan: str) -> int:
    if plan == "unlimited":
        return UNLIMITED
    if plan in (PlanType.PRO.value, PlanType.PRO_6M.value):
        return settings.pro_ai_requests_per_day
    if plan == PlanType.PREMIUM.value:
        return 100
    return settings.free_ai_requests_per_day


async def check_limit(session: AsyncSession, user_id: int) -> tuple[bool, int, int]:
    plan = await get_user_plan(session, user_id)
    if plan == "unlimited":
        return True, 0, UNLIMITED
    limit = await get_daily_limit(plan)
    used = await get_today_ai_count(session, user_id)
    return used < limit, used, limit


async def record_usage(
    session: AsyncSession,
    user_id: int,
    kind: str,
    scenario: str | None = None,
    success: bool = True,
    error_message: str | None = None,
    tokens_in: Optional[int] = None,
    tokens_out: Optional[int] = None,
    model: Optional[str] = None,
) -> AIUsage:
    usage = AIUsage(
        user_id=user_id,
        kind=kind,
        scenario=scenario,
        success=success,
        error_message=error_message,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        model=model,
    )
    session.add(usage)
    await session.flush()
    return usage