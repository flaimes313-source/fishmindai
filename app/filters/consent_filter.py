"""
Фильтр согласия на обработку ПД (ТЗ п. 3).
Пропускает только пользователей, у которых есть актуальное принятое согласие.
Если REQUIRE_PERSONAL_DATA_CONSENT=False — пропускает всех (ТЗ п. 3.4).
"""
from __future__ import annotations

import logging
from typing import Any

from aiogram.filters import BaseFilter
from aiogram.types import TelegramObject
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.constants import ConsentStatus, ConsentType
from app.database.models import UserConsent


logger = logging.getLogger(__name__)


class HasConsentFilter(BaseFilter):
    """
    True, если:
      - REQUIRE_PERSONAL_DATA_CONSENT=False, ИЛИ
      - у пользователя есть UserConsent со status=accepted и consent_type=personal_data.
    """

    async def __call__(
        self, event: TelegramObject, session: AsyncSession | None = None
    ) -> bool:
        if not settings.require_personal_data_consent:
            return True

        user = getattr(event, "from_user", None)
        if user is None or session is None:
            return False

        stmt = (
            select(UserConsent.id)
            .where(
                UserConsent.telegram_id == user.id,
                UserConsent.consent_type == ConsentType.PERSONAL_DATA,
                UserConsent.status == ConsentStatus.ACCEPTED,
                UserConsent.revoked_at.is_(None),
            )
            .order_by(UserConsent.created_at.desc())
            .limit(1)
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none() is not None