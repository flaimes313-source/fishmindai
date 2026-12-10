"""
Сервис пользователя: профиль, настройки, удаление всех данных (ТЗ п. 5.1),
а также управление PRO-доступом (белый список для админа).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import delete, select, update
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
    new_value = not profile.notifications_enabled
    profile.notifications_enabled = new_value
    await session.flush()
    return new_value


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

    stmt = select(User).where(User.telegram_id == telegram_id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()

    if user is not None:
        user_id = user.id

        sessions_stmt = select(FishingSession.id).where(FishingSession.user_id == user_id)
        sessions_res = await session.execute(sessions_stmt)
        session_ids = [row[0] for row in sessions_res.all()]

        if session_ids:
            await session.execute(delete(Catch).where(Catch.session_id.in_(session_ids)))
        await session.execute(delete(FishingSession).where(FishingSession.user_id == user_id))
        stats["fishing_sessions"] = len(session_ids)

        conv_stmt = select(AIConversation.id).where(AIConversation.user_id == user_id)
        conv_res = await session.execute(conv_stmt)
        conv_ids = [row[0] for row in conv_res.all()]
        if conv_ids:
            await session.execute(delete(AIMessage).where(AIMessage.conversation_id.in_(conv_ids)))
        await session.execute(delete(AIConversation).where(AIConversation.user_id == user_id))
        stats["ai_conversations"] = len(conv_ids)

        usage_stmt = delete(AIUsage).where(AIUsage.user_id == user_id)
        usage_res = await session.execute(usage_stmt)
        stats["ai_usage"] = usage_res.rowcount or 0

        pay_stmt = delete(Payment).where(Payment.user_id == user_id)
        pay_res = await session.execute(pay_stmt)
        stats["payments"] = pay_res.rowcount or 0

        await session.execute(delete(Subscription).where(Subscription.user_id == user_id))
        await session.execute(delete(UserProfile).where(UserProfile.user_id == user_id))
        await session.execute(delete(User).where(User.id == user_id))

    consent_stmt = delete(UserConsent).where(UserConsent.telegram_id == telegram_id)
    consent_res = await session.execute(consent_stmt)
    stats["user_consents"] = consent_res.rowcount or 0

    await session.flush()
    logger.info("Deleted all data for telegram_id=%s: %s", telegram_id, stats)
    return stats


# ============================================================
# УПРАВЛЕНИЕ PRO (БЕЛЫЙ СПИСОК ДЛЯ АДМИНА)
# ============================================================

async def grant_pro_by_telegram_id(
    session: AsyncSession, telegram_id: int, days: int = 30
) -> bool:
    """
    Выдаёт PRO пользователю по Telegram ID (для белого списка админа).
    Если PRO уже активен — продлевает на `days` дней.
    Возвращает True, если пользователь найден.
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

    now = datetime.now(timezone.utc)
    sub.plan = PlanType.PRO
    sub.status = SubscriptionStatus.ACTIVE
    if sub.expires_at and sub.expires_at > now:
        sub.expires_at = sub.expires_at + timedelta(days=days)
    else:
        sub.expires_at = now + timedelta(days=days)

    await session.flush()
    logger.info("grant_pro: telegram_id=%s, expires_at=%s", telegram_id, sub.expires_at)
    return True


async def revoke_pro_by_telegram_id(session: AsyncSession, telegram_id: int) -> bool:
    """
    Забирает PRO (переводит на FREE) по Telegram ID.
    Возвращает True, если подписка была найдена и изменена.
    """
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
    """Возвращает список всех пользователей с активным PRO (и не истёкшим)."""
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
        .order_by(Subscription.expires_at.desc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())