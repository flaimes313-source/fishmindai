"""
Сервис пользователя: профиль, настройки, удаление всех данных (ТЗ п. 5.1).
"""
from __future__ import annotations

import json
import logging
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
    """
    Реальное удаление данных пользователя из всех таблиц.
    Возвращает статистику удалённых записей.
    Платёжные записи (payments) сохраняются в обезличенном виде,
    если этого требует закон — но здесь для MVP удаляем всё,
    кроме бухгалтерских записей (пока их нет).
    """
    stats: dict[str, int] = {}

    # 1. Найти пользователя
    stmt = select(User).where(User.telegram_id == telegram_id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()

    if user is not None:
        user_id = user.id

        # 2. Дневник: сначала catches (FK), потом sessions
        sessions_stmt = select(FishingSession.id).where(FishingSession.user_id == user_id)
        sessions_res = await session.execute(sessions_stmt)
        session_ids = [row[0] for row in sessions_res.all()]

        if session_ids:
            await session.execute(delete(Catch).where(Catch.session_id.in_(session_ids)))
        await session.execute(delete(FishingSession).where(FishingSession.user_id == user_id))
        stats["fishing_sessions"] = len(session_ids)

        # 3. AI: messages -> conversations
        conv_stmt = select(AIConversation.id).where(AIConversation.user_id == user_id)
        conv_res = await session.execute(conv_stmt)
        conv_ids = [row[0] for row in conv_res.all()]
        if conv_ids:
            await session.execute(delete(AIMessage).where(AIMessage.conversation_id.in_(conv_ids)))
        await session.execute(delete(AIConversation).where(AIConversation.user_id == user_id))
        stats["ai_conversations"] = len(conv_ids)

        # 4. AI usage
        usage_stmt = delete(AIUsage).where(AIUsage.user_id == user_id)
        usage_res = await session.execute(usage_stmt)
        stats["ai_usage"] = usage_res.rowcount or 0

        # 5. Payments (MVP — удаляем; в будущем — обезличивать при необходимости)
        pay_stmt = delete(Payment).where(Payment.user_id == user_id)
        pay_res = await session.execute(pay_stmt)
        stats["payments"] = pay_res.rowcount or 0

        # 6. Подписка
        await session.execute(delete(Subscription).where(Subscription.user_id == user_id))

        # 7. Профиль
        await session.execute(delete(UserProfile).where(UserProfile.user_id == user_id))

        # 8. Сам пользователь
        await session.execute(delete(User).where(User.id == user_id))

    # 9. Согласия (по telegram_id, они могут быть и без user)
    consent_stmt = delete(UserConsent).where(UserConsent.telegram_id == telegram_id)
    consent_res = await session.execute(consent_stmt)
    stats["user_consents"] = consent_res.rowcount or 0

    await session.flush()
    logger.info("Deleted all data for telegram_id=%s: %s", telegram_id, stats)
    return stats