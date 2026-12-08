"""
/start и первый запуск: показываем экран согласия (если требуется).
"""
from __future__ import annotations

import logging
from typing import Optional

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.constants import TEXTS
from app.keyboards.common import main_menu_kb
from app.keyboards.consent import consent_kb
from app.services.consent_service import (
    ensure_user_and_profile,
    has_active_consent,
    save_consent,
)
from app.constants import ConsentStatus


logger = logging.getLogger(__name__)
router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession) -> None:
    user = message.from_user
    if user is None:
        return

    # Создаём/обновляем пользователя и профиль (это безопасно и до согласия)
    await ensure_user_and_profile(
        session,
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )

    # Если согласие не требуется — сразу меню
    if not settings.require_personal_data_consent:
        await message.answer(TEXTS["menu_main"], reply_markup=main_menu_kb())
        return

    # Проверяем активное согласие
    if await has_active_consent(session, user.id):
        await message.answer(TEXTS["menu_main"], reply_markup=main_menu_kb())
        return

    # Иначе — экран согласия
    await message.answer(
        TEXTS["consent_intro"],
        reply_markup=consent_kb(),
        disable_web_page_preview=True,
    )