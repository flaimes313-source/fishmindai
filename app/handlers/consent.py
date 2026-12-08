"""
Обработка кнопок согласия: Принимаю / Не принимаю.
"""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import ConsentStatus, TEXTS
from app.keyboards.common import main_menu_kb
from app.services.consent_service import (
    ensure_user_and_profile,
    save_consent,
)


logger = logging.getLogger(__name__)
router = Router(name="consent")


@router.callback_query(F.data == "consent:accept")
async def consent_accept(call: CallbackQuery, session: AsyncSession) -> None:
    user = call.from_user
    if user is None:
        return

    # Гарантируем пользователя/профиль
    db_user = await ensure_user_and_profile(
        session,
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )

    await save_consent(
        session,
        telegram_id=user.id,
        status=ConsentStatus.ACCEPTED,
        user_id=db_user.id,
    )

    await call.message.edit_text(
        TEXTS["consent_accepted"],
        reply_markup=None,
    )
    await call.message.answer(TEXTS["menu_main"], reply_markup=main_menu_kb())
    await call.answer()


@router.callback_query(F.data == "consent:reject")
async def consent_reject(call: CallbackQuery, session: AsyncSession) -> None:
    user = call.from_user
    if user is None:
        return

    await save_consent(
        session,
        telegram_id=user.id,
        status=ConsentStatus.REJECTED,
    )

    await call.message.edit_text(
        TEXTS["consent_rejected"],
        reply_markup=None,
    )
    await call.answer()