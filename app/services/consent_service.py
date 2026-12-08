"""
Сервис согласий на обработку ПД (ТЗ п. 3.6).
- Хранит историю: accepted / rejected / revoked (не перезаписывает).
- Фиксирует версию согласия, версию политики, URL документов.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.constants import ConsentStatus, ConsentType
from app.database.models import User, UserConsent, UserProfile, Subscription
from app.constants import PlanType, SubscriptionStatus


logger = logging.getLogger(__name__)


async def get_last_consent(
    session: AsyncSession, telegram_id: int
) -> Optional[UserConsent]:
    """Последняя запись согласия пользователя (любого статуса)."""
    stmt = (
        select(UserConsent)
        .where(
            UserConsent.telegram_id == telegram_id,
            UserConsent.consent_type == ConsentType.PERSONAL_DATA,
        )
        .order_by(UserConsent.created_at.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def has_active_consent(session: AsyncSession, telegram_id: int) -> bool:
    """Есть ли актуальное принятое согласие (не отозванное)."""
    stmt = (
        select(UserConsent.id)
        .where(
            UserConsent.telegram_id == telegram_id,
            UserConsent.consent_type == ConsentType.PERSONAL_DATA,
            UserConsent.status == ConsentStatus.ACCEPTED,
            UserConsent.revoked_at.is_(None),
        )
        .limit(1)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none() is not None


async def save_consent(
    session: AsyncSession,
    telegram_id: int,
    status: ConsentStatus,
    user_id: Optional[int] = None,
) -> UserConsent:
    """
    Записывает событие согласия (accepted/rejected).
    Старые записи не трогает — всегда новый ряд.
    """
    consent = UserConsent(
        telegram_id=telegram_id,
        user_id=user_id,
        consent_type=ConsentType.PERSONAL_DATA,
        status=status,
        consent_version=settings.personal_data_consent_version,
        policy_version=settings.privacy_policy_version,
        consent_url=settings.personal_data_consent_url,
        policy_url=settings.privacy_policy_url,
    )
    session.add(consent)
    await session.flush()
    logger.info(
        "Consent saved: telegram_id=%s status=%s version=%s",
        telegram_id,
        status.value,
        settings.personal_data_consent_version,
    )
    return consent


async def revoke_consent(session: AsyncSession, telegram_id: int) -> bool:
    """
    Отзыв согласия: помечает последнее accepted как revoked.
    Возвращает True, если что-то отозвано.
    """
    stmt = (
        select(UserConsent)
        .where(
            UserConsent.telegram_id == telegram_id,
            UserConsent.consent_type == ConsentType.PERSONAL_DATA,
            UserConsent.status == ConsentStatus.ACCEPTED,
            UserConsent.revoked_at.is_(None),
        )
        .order_by(UserConsent.created_at.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    consent = result.scalar_one_or_none()
    if consent is None:
        return False
    consent.status = ConsentStatus.REVOKED
    consent.revoked_at = datetime.now(timezone.utc)
    await session.flush()
    logger.info("Consent revoked: telegram_id=%s", telegram_id)
    return True


async def ensure_user_and_profile(
    session: AsyncSession, telegram_id: int, username: Optional[str],
    first_name: Optional[str], last_name: Optional[str],
) -> User:
    """
    Создаёт пользователя и профиль, если их нет.
    Возвращает объект User.
    """
    stmt = select(User).where(User.telegram_id == telegram_id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
        )
        session.add(user)
        await session.flush()

        # Профиль
        session.add(UserProfile(user_id=user.id))
        # Подписка FREE
        session.add(
            Subscription(
                user_id=user.id,
                plan=PlanType.FREE,
                status=SubscriptionStatus.ACTIVE,
            )
        )
        await session.flush()
        logger.info("Created user + profile + subscription: %s", telegram_id)
    else:
        # Обновляем username/имя на случай смены
        if username != user.username:
            user.username = username
        if first_name != user.first_name:
            user.first_name = first_name
        if last_name != user.last_name:
            user.last_name = last_name
        await session.flush()

    return user