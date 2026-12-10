"""
Упрощённая проверка лимитов AI-запросов на этапе 9.
Полноценный limits_service — на этапе 12.

Считаем количество УСПЕШНЫХ AI-запросов за сегодня (МСК) в ai_usage.
Неудачные попытки (success=False) НЕ расходуют лимит (ТЗ п. 8.5).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.constants import PlanType
from app.database.models import AIUsage, Subscription


logger = logging.getLogger(__name__)

MSK = timezone(timedelta(hours=3))


def _today_start_msk() -> datetime:
    now = datetime.now(MSK)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


async def get_today_ai_count(session: AsyncSession, user_id: int) -> int:
    """Количество УСПЕШНЫХ AI-запросов за сегодня (МСК)."""
    start = _today_start_msk()
    stmt = select(func.count(AIUsage.id)).where(
        AIUsage.user_id == user_id,
        AIUsage.created_at >= start,
        AIUsage.success.is_(True),  # ← только успешные
    )
    result = await session.execute(stmt)
    return int(result.scalar_one() or 0)


async def get_user_plan(session: AsyncSession, user_id: int) -> str:
    stmt = select(Subscription).where(Subscription.user_id == user_id)
    result = await session.execute(stmt)
    sub = result.scalar_one_or_none()
    if sub is None:
        return PlanType.FREE.value
    if sub.plan == PlanType.PRO and sub.expires_at is not None:
        now = datetime.now(timezone.utc)
        if sub.expires_at < now:
            return PlanType.FREE.value
    return sub.plan.value


async def get_daily_limit(plan: str) -> int:
    if plan == PlanType.PRO.value:
        return settings.pro_ai_requests_per_day
    if plan == PlanType.PREMIUM.value:
        return 100
    return settings.free_ai_requests_per_day


async def check_limit(session: AsyncSession, user_id: int) -> tuple[bool, int, int]:
    """
    Возвращает (allowed, used, limit).
    allowed=True, если used < limit.
    """
    plan = await get_user_plan(session, user_id)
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
) -> AIUsage:
    usage = AIUsage(
        user_id=user_id,
        kind=kind,
        scenario=scenario,
        success=success,
        error_message=error_message,
    )
    session.add(usage)
    await session.flush()
    return usage