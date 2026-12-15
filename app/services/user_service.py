"""
Сервис пользователя: профиль, настройки, удаление данных (ТЗ п. 5.1),
управление PRO-доступом (бессрочный белый список),
статистика и расчёт стоимости GigaChat.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import ConsentStatus, PlanType, SubscriptionStatus
from app.database.models import (
    AIConversation,
    AIMessage,
    AIUsage,
    Catch,
    FishingSession,
    Payment,
    Subscription,
    User,
    UserConsent,
    UserProfile,
)


logger = logging.getLogger(__name__)

# Тарифы GigaChat для ИП/юрлиц (синхронный режим), ₽ за 1000 токенов
# Источник: https://developers.sber.ru/docs/ru/gigachat/tariffs/legal-tariffs
PRICE_PER_1K_TOKENS = {
    "GigaChat": 0.065,        # Lite
    "GigaChat-2": 0.065,      # Lite
    "GigaChat-Pro": 0.5,      # Pro
    "GigaChat-2-Pro": 0.5,    # Pro
    "GigaChat-Max": 0.65,     # Max
    "GigaChat-2-Max": 0.65,   # Max
}


# ============================================================
# ЧТЕНИЕ ПРОФИЛЯ
# ============================================================

async def get_user(session: AsyncSession, telegram_id: int) -> Optional[User]:
    stmt = select(User).where(User.telegram_id == telegram_id, User.is_deleted.is_(False))
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_profile(session: AsyncSession, user_id: int) -> Optional[UserProfile]:
    stmt = select(UserProfile).where(UserProfile.user_id == user_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_subscription(session: AsyncSession, user_id: int) -> Optional[Subscription]:
    stmt = select(Subscription).where(Subscription.user_id == user_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_all_users(session: AsyncSession, limit: int = 20, offset: int = 0) -> list[User]:
    stmt = (
        select(User)
        .where(User.is_deleted.is_(False))
        .order_by(User.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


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


async def set_favorite_fish(session: AsyncSession, user_id: int, fish_list: list[str]) -> None:
    payload = json.dumps(fish_list, ensure_ascii=False)
    await session.execute(
        update(UserProfile).where(UserProfile.user_id == user_id).values(favorite_fish=payload)
    )


async def set_preferred_methods(session: AsyncSession, user_id: int, methods: list[str]) -> None:
    payload = json.dumps(methods, ensure_ascii=False)
    await session.execute(
        update(UserProfile).where(UserProfile.user_id == user_id).values(preferred_methods=payload)
    )


# ============================================================
# УДАЛЕНИЕ ВСЕХ ДАННЫХ (ТЗ п. 5.1)
# ============================================================

async def delete_all_user_data(session: AsyncSession, telegram_id: int) -> dict[str, int]:
    """Реальное удаление данных пользователя из всех таблиц."""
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

        usage_stmt = delete(AIUsage).where(AIUsage.user_id == user_id)
        stats["ai_usage"] = (await session.execute(usage_stmt)).rowcount or 0

        pay_stmt = delete(Payment).where(Payment.user_id == user_id)
        stats["payments"] = (await session.execute(pay_stmt)).rowcount or 0

        await session.execute(delete(Subscription).where(Subscription.user_id == user_id))
        await session.execute(delete(UserProfile).where(UserProfile.user_id == user_id))
        await session.execute(delete(User).where(User.id == user_id))

    consent_stmt = delete(UserConsent).where(UserConsent.telegram_id == telegram_id)
    stats["user_consents"] = (await session.execute(consent_stmt)).rowcount or 0

    await session.flush()
    logger.info("Deleted all data for telegram_id=%s: %s", telegram_id, stats)
    return stats


# ============================================================
# УПРАВЛЕНИЕ PRO (БЕССРОЧНЫЙ БЕЛЫЙ СПИСОК)
# ============================================================

async def grant_pro_by_telegram_id(session: AsyncSession, telegram_id: int) -> bool:
    """
    Выдаёт PRO навсегда (белый список).
    expires_at = None означает бессрочно.
    """
    user = await get_user(session, telegram_id)
    if user is None:
        logger.warning("grant_pro: user not found by telegram_id=%s", telegram_id)
        return False

    sub = await get_subscription(session, user.id)
    if sub is None:
        sub = Subscription(
            user_id=user.id,
            plan=PlanType.FREE,
            status=SubscriptionStatus.ACTIVE,
        )
        session.add(sub)
        await session.flush()

    sub.plan = PlanType.PRO
    sub.status = SubscriptionStatus.ACTIVE
    sub.expires_at = None  # Бессрочно
    await session.flush()
    logger.info("grant_pro (forever): telegram_id=%s", telegram_id)
    return True


async def revoke_pro_by_telegram_id(session: AsyncSession, telegram_id: int) -> bool:
    """Забирает PRO (переводит на FREE) по Telegram ID."""
    user = await get_user(session, telegram_id)
    if user is None:
        logger.warning("revoke_pro: user not found by telegram_id=%s", telegram_id)
        return False

    sub = await get_subscription(session, user.id)
    if sub is None:
        return False

    sub.plan = PlanType.FREE
    sub.expires_at = None
    await session.flush()
    logger.info("revoke_pro: telegram_id=%s switched to FREE", telegram_id)
    return True


async def get_all_pro_users(session: AsyncSession) -> list[User]:
    """Список всех пользователей с активным PRO (бессрочным или не истёкшим)."""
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
    result = await session.execute(stmt)
    return list(result.scalars().all())


# ============================================================
# СТАТИСТИКА И СТОИМОСТЬ
# ============================================================

async def get_user_stats(session: AsyncSession, telegram_id: int) -> dict:
    """
    Детальная статистика по пользователю:
    - всего запросов (успешных/неуспешных)
    - суммарные токены (in/out)
    - приблизительная стоимость в рублях
    - последние 10 запросов
    """
    user = await get_user(session, telegram_id)
    if not user:
        return {}

    # Запросы и токены (используем case, а не func.case)
    usage_stmt = select(
        func.count(AIUsage.id),
        func.sum(case((AIUsage.success.is_(True), 1), else_=0)),
        func.sum(AIUsage.tokens_in),
        func.sum(AIUsage.tokens_out),
    ).where(AIUsage.user_id == user.id)
    row = (await session.execute(usage_stmt)).first()
    total_requests = row[0] or 0
    success_requests = row[1] or 0
    tokens_in = row[2] or 0
    tokens_out = row[3] or 0
    total_tokens = tokens_in + tokens_out

    # Стоимость (по тарифу Pro: 0.5 ₽/1K токенов)
    price_per_1k = PRICE_PER_1K_TOKENS.get("GigaChat-Pro", 0.5)
    cost_rub = (total_tokens / 1000) * price_per_1k

    # Последние 10 запросов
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
    """Общая статистика по боту."""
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

    total_requests = (
        await session.execute(select(func.count(AIUsage.id)))
    ).scalar() or 0

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today_requests = (
        await session.execute(
            select(func.count(AIUsage.id)).where(AIUsage.created_at >= today_start)
        )
    ).scalar() or 0

    total_tokens = (
        await session.execute(
            select(func.coalesce(func.sum(AIUsage.tokens_in), 0) + func.coalesce(func.sum(AIUsage.tokens_out), 0))
        )
    ).scalar() or 0

    return {
        "total_users": total_users,
        "total_pro": total_pro,
        "total_requests": total_requests,
        "today_requests": today_requests,
        "total_tokens": total_tokens,
    }
import json as _json


async def add_favorite_fish(session: AsyncSession, user_id: int, fish: str) -> list[str]:
    """Добавляет рыбу в список любимых. Возвращает обновлённый список."""
    profile = await get_profile(session, user_id)
    if profile is None:
        return []
    current: list[str] = []
    if profile.favorite_fish:
        try:
            current = _json.loads(profile.favorite_fish)
        except Exception:
            current = []
    if fish not in current:
        current.append(fish)
    profile.favorite_fish = _json.dumps(current, ensure_ascii=False)
    await session.flush()
    return current


async def remove_favorite_fish(session: AsyncSession, user_id: int, fish: str) -> list[str]:
    profile = await get_profile(session, user_id)
    if profile is None:
        return []
    current: list[str] = []
    if profile.favorite_fish:
        try:
            current = _json.loads(profile.favorite_fish)
        except Exception:
            current = []
    current = [f for f in current if f != fish]
    profile.favorite_fish = _json.dumps(current, ensure_ascii=False)
    await session.flush()
    return current


async def add_preferred_method(session: AsyncSession, user_id: int, method: str) -> list[str]:
    profile = await get_profile(session, user_id)
    if profile is None:
        return []
    current: list[str] = []
    if profile.preferred_methods:
        try:
            current = _json.loads(profile.preferred_methods)
        except Exception:
            current = []
    if method not in current:
        current.append(method)
    profile.preferred_methods = _json.dumps(current, ensure_ascii=False)
    await session.flush()
    return current


async def remove_preferred_method(session: AsyncSession, user_id: int, method: str) -> list[str]:
    profile = await get_profile(session, user_id)
    if profile is None:
        return []
    current: list[str] = []
    if profile.preferred_methods:
        try:
            current = _json.loads(profile.preferred_methods)
        except Exception:
            current = []
    current = [m for m in current if m != method]
    profile.preferred_methods = _json.dumps(current, ensure_ascii=False)
    await session.flush()
    return current


async def get_payments(session: AsyncSession, user_id: int, limit: int = 20) -> list:
    """История платежей пользователя."""
    from app.database.models import Payment
    stmt = (
        select(Payment)
        .where(Payment.user_id == user_id)
        .order_by(Payment.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())