"""
Сервис пользователя: профиль, настройки, удаление данных,
PRO-доступ (бессрочный белый список с безлимитом),
статистика и стоимость по моделям,
детальные настройки уведомлений.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import PlanType, SubscriptionStatus
from app.database.models import (
    AIConversation, AIMessage, AIUsage, Catch, FishingSession,
    Payment, Subscription, User, UserConsent, UserProfile,
)


logger = logging.getLogger(__name__)

PRICE_PER_1K_TOKENS = {
    "GigaChat": 0.065,
    "GigaChat-2": 0.065,
    "GigaChat-Pro": 0.5,
    "GigaChat-2-Pro": 0.5,
    "GigaChat-Max": 0.65,
    "GigaChat-2-Max": 0.65,
}


def _calc_cost(tokens: int, model: str | None) -> float:
    if tokens <= 0:
        return 0.0
    price = PRICE_PER_1K_TOKENS.get(model or "", None)
    if price is None:
        price = PRICE_PER_1K_TOKENS["GigaChat-Pro"]
    return (tokens / 1000) * price


# ============================================================
# ЧТЕНИЕ
# ============================================================

async def get_user(session: AsyncSession, telegram_id: int) -> Optional[User]:
    stmt = select(User).where(User.telegram_id == telegram_id, User.is_deleted.is_(False))
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_profile(session: AsyncSession, user_id: int) -> Optional[UserProfile]:
    stmt = select(UserProfile).where(UserProfile.user_id == user_id)
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_subscription(session: AsyncSession, user_id: int) -> Optional[Subscription]:
    stmt = select(Subscription).where(Subscription.user_id == user_id)
    return (await session.execute(stmt)).scalar_one_or_none()


async def get_all_users(session: AsyncSession, limit: int = 20, offset: int = 0) -> list[User]:
    stmt = (
        select(User)
        .where(User.is_deleted.is_(False))
        .order_by(User.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all())


# ============================================================
# РЕДАКТИРОВАНИЕ ПРОФИЛЯ
# ============================================================

async def set_region(session: AsyncSession, user_id: int, region: str) -> None:
    await session.execute(
        update(UserProfile).where(UserProfile.user_id == user_id).values(region=region[:128])
    )


async def set_experience(session: AsyncSession, user_id: int, level: str) -> None:
    allowed = {"novice", "amateur", "pro"}
    if level not in allowed:
        raise ValueError(f"Invalid experience level: {level}")
    await session.execute(
        update(UserProfile).where(UserProfile.user_id == user_id).values(experience_level=level)
    )


async def toggle_notifications(session: AsyncSession, user_id: int) -> bool:
    profile = await get_profile(session, user_id)
    if profile is None:
        return False
    profile.notifications_enabled = not profile.notifications_enabled
    await session.flush()
    return profile.notifications_enabled


async def toggle_weather_notifications(session: AsyncSession, user_id: int) -> bool:
    profile = await get_profile(session, user_id)
    if profile is None:
        return False
    profile.weather_notifications_enabled = not profile.weather_notifications_enabled
    await session.flush()
    return profile.weather_notifications_enabled


async def set_weather_notify_time(session: AsyncSession, user_id: int, time_str: str) -> bool:
    profile = await get_profile(session, user_id)
    if profile is None:
        return False
    profile.weather_notify_time = time_str
    await session.flush()
    return True


async def toggle_fishing_reminders(session: AsyncSession, user_id: int) -> bool:
    profile = await get_profile(session, user_id)
    if profile is None:
        return False
    profile.fishing_reminders_enabled = not profile.fishing_reminders_enabled
    await session.flush()
    return profile.fishing_reminders_enabled


async def set_fishing_reminder_time(session: AsyncSession, user_id: int, time_str: str) -> bool:
    profile = await get_profile(session, user_id)
    if profile is None:
        return False
    profile.fishing_reminder_time = time_str
    await session.flush()
    return True


async def add_favorite_fish(session: AsyncSession, user_id: int, fish: str) -> list[str]:
    profile = await get_profile(session, user_id)
    if profile is None:
        return []
    current: list[str] = []
    if profile.favorite_fish:
        try:
            current = json.loads(profile.favorite_fish)
        except Exception:
            current = []
    if fish not in current:
        current.append(fish)
    profile.favorite_fish = json.dumps(current, ensure_ascii=False)
    await session.flush()
    return current


async def remove_favorite_fish(session: AsyncSession, user_id: int, fish: str) -> list[str]:
    profile = await get_profile(session, user_id)
    if profile is None:
        return []
    current: list[str] = []
    if profile.favorite_fish:
        try:
            current = json.loads(profile.favorite_fish)
        except Exception:
            current = []
    current = [f for f in current if f != fish]
    profile.favorite_fish = json.dumps(current, ensure_ascii=False)
    await session.flush()
    return current


async def add_preferred_method(session: AsyncSession, user_id: int, method: str) -> list[str]:
    profile = await get_profile(session, user_id)
    if profile is None:
        return []
    current: list[str] = []
    if profile.preferred_methods:
        try:
            current = json.loads(profile.preferred_methods)
        except Exception:
            current = []
    if method not in current:
        current.append(method)
    profile.preferred_methods = json.dumps(current, ensure_ascii=False)
    await session.flush()
    return current


async def remove_preferred_method(session: AsyncSession, user_id: int, method: str) -> list[str]:
    profile = await get_profile(session, user_id)
    if profile is None:
        return []
    current: list[str] = []
    if profile.preferred_methods:
        try:
            current = json.loads(profile.preferred_methods)
        except Exception:
            current = []
    current = [m for m in current if m != method]
    profile.preferred_methods = json.dumps(current, ensure_ascii=False)
    await session.flush()
    return current


# ============================================================
# УДАЛЕНИЕ ДАННЫХ
# ============================================================

async def delete_all_user_data(session: AsyncSession, telegram_id: int) -> dict[str, int]:
    stats: dict[str, int] = {}
    user = await get_user(session, telegram_id)
    if user is not None:
        user_id = user.id

        sessions_stmt = select(FishingSession.id).where(FishingSession.user_id == user_id)
        session_ids = [row[0] for row in (await session.execute(sessions_stmt)).all()]
        if session_ids:
            await session.execute(delete(Catch).where(Catch.session_id.in_(session_ids)))
        await session.execute(delete(FishingSession).where(FishingSession.user_id == user_id))
        stats["fishing_sessions"] = len(session_ids)

        conv_stmt = select(AIConversation.id).where(AIConversation.user_id == user_id)
        conv_ids = [row[0] for row in (await session.execute(conv_stmt)).all()]
        if conv_ids:
            await session.execute(delete(AIMessage).where(AIMessage.conversation_id.in_(conv_ids)))
        await session.execute(delete(AIConversation).where(AIConversation.user_id == user_id))
        stats["ai_conversations"] = len(conv_ids)

        stats["ai_usage"] = (await session.execute(delete(AIUsage).where(AIUsage.user_id == user_id))).rowcount or 0
        stats["payments"] = (await session.execute(delete(Payment).where(Payment.user_id == user_id))).rowcount or 0
        await session.execute(delete(Subscription).where(Subscription.user_id == user_id))
        await session.execute(delete(UserProfile).where(UserProfile.user_id == user_id))
        await session.execute(delete(User).where(User.id == user_id))

    stats["user_consents"] = (await session.execute(delete(UserConsent).where(UserConsent.telegram_id == telegram_id))).rowcount or 0
    await session.flush()
    logger.info("Deleted all data for telegram_id=%s: %s", telegram_id, stats)
    return stats


# ============================================================
# УПРАВЛЕНИЕ PRO (БЕССРОЧНЫЙ БЕЛЫЙ СПИСОК + БЕЗЛИМИТ)
# ============================================================

async def grant_pro_by_telegram_id(session: AsyncSession, telegram_id: int) -> bool:
    user = await get_user(session, telegram_id)
    if user is None:
        return False
    sub = await get_subscription(session, user.id)
    if sub is None:
        sub = Subscription(user_id=user.id, plan=PlanType.FREE, status=SubscriptionStatus.ACTIVE)
        session.add(sub)
        await session.flush()
    sub.plan = PlanType.PRO
    sub.status = SubscriptionStatus.ACTIVE
    sub.expires_at = None
    sub.is_unlimited = True
    await session.flush()
    logger.info("grant_pro (forever, unlimited): telegram_id=%s", telegram_id)
    return True


async def revoke_pro_by_telegram_id(session: AsyncSession, telegram_id: int) -> bool:
    user = await get_user(session, telegram_id)
    if user is None:
        return False
    sub = await get_subscription(session, user.id)
    if sub is None:
        return False
    sub.plan = PlanType.FREE
    sub.expires_at = None
    sub.is_unlimited = False
    await session.flush()
    logger.info("revoke_pro: telegram_id=%s -> FREE", telegram_id)
    return True


async def get_all_pro_users(session: AsyncSession) -> list[User]:
    now = datetime.now(timezone.utc)
    stmt = (
        select(User)
        .join(Subscription)
        .where(
            Subscription.plan == PlanType.PRO,
            Subscription.status == SubscriptionStatus.ACTIVE,
            (Subscription.expires_at.is_(None)) | (Subscription.expires_at > now),
            User.is_deleted.is_(False),
        )
        .order_by(User.created_at.desc())
    )
    return list((await session.execute(stmt)).scalars().all())


# ============================================================
# СТАТИСТИКА И СТОИМОСТЬ
# ============================================================

async def get_user_stats(session: AsyncSession, telegram_id: int) -> dict:
    user = await get_user(session, telegram_id)
    if not user:
        return {}

    usage_rows = list(
        (await session.execute(select(AIUsage).where(AIUsage.user_id == user.id))).scalars().all()
    )

    total_requests = len(usage_rows)
    success_requests = sum(1 for u in usage_rows if u.success)
    tokens_in = sum((u.tokens_in or 0) for u in usage_rows)
    tokens_out = sum((u.tokens_out or 0) for u in usage_rows)
    total_tokens = tokens_in + tokens_out

    cost_rub = 0.0
    for u in usage_rows:
        t = (u.tokens_in or 0) + (u.tokens_out or 0)
        cost_rub += _calc_cost(t, u.model)

    recent_stmt = (
        select(AIUsage)
        .where(AIUsage.user_id == user.id)
        .order_by(AIUsage.created_at.desc())
        .limit(10)
    )
    recent = list((await session.execute(recent_stmt)).scalars().all())

    return {
        "user": user,
        "total_requests": total_requests,
        "success_requests": success_requests,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "total_tokens": total_tokens,
        "cost_rub": round(cost_rub, 2),
        "recent": recent,
    }


async def get_global_stats(session: AsyncSession) -> dict:
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = now - timedelta(days=7)
    month_start = now - timedelta(days=30)

    total_users = (
        await session.execute(select(func.count(User.id)).where(User.is_deleted.is_(False)))
    ).scalar() or 0

    total_pro = (
        await session.execute(
            select(func.count(Subscription.id)).where(
                Subscription.plan == PlanType.PRO,
                Subscription.status == SubscriptionStatus.ACTIVE,
            )
        )
    ).scalar() or 0

    all_usage = list((await session.execute(select(AIUsage))).scalars().all())

    total_requests = len(all_usage)
    total_tokens = sum(((u.tokens_in or 0) + (u.tokens_out or 0)) for u in all_usage)
    total_cost = sum(_calc_cost((u.tokens_in or 0) + (u.tokens_out or 0), u.model) for u in all_usage)

    today_requests = sum(1 for u in all_usage if u.created_at >= today_start)

    week_rows = [u for u in all_usage if u.created_at >= week_start]
    week_requests = len(week_rows)
    week_tokens = sum(((u.tokens_in or 0) + (u.tokens_out or 0)) for u in week_rows)
    week_cost = sum(_calc_cost((u.tokens_in or 0) + (u.tokens_out or 0), u.model) for u in week_rows)

    month_rows = [u for u in all_usage if u.created_at >= month_start]
    month_requests = len(month_rows)
    month_tokens = sum(((u.tokens_in or 0) + (u.tokens_out or 0)) for u in month_rows)
    month_cost = sum(_calc_cost((u.tokens_in or 0) + (u.tokens_out or 0), u.model) for u in month_rows)

    return {
        "total_users": total_users,
        "total_pro": total_pro,
        "total_requests": total_requests,
        "today_requests": today_requests,
        "total_tokens": total_tokens,
        "total_cost_rub": round(total_cost, 2),
        "week_requests": week_requests,
        "week_tokens": week_tokens,
        "week_cost_rub": round(week_cost, 2),
        "month_requests": month_requests,
        "month_tokens": month_tokens,
        "month_cost_rub": round(month_cost, 2),
    }


async def get_payments(session: AsyncSession, user_id: int, limit: int = 20) -> list:
    stmt = (
        select(Payment)
        .where(Payment.user_id == user_id)
        .order_by(Payment.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())