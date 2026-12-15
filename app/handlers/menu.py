"""
Обработка кнопок главного меню.
"""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import TEXTS


logger = logging.getLogger(__name__)
router = Router(name="menu")


@router.message(F.text == "💬 Задать вопрос AI")
async def menu_ai(message: Message, session: AsyncSession) -> None:
    await message.answer(
        "💬 Напишите ваш вопрос или отправьте фото — я отвечу.\n\n"
        "Например:\n"
        "• «Завтра еду на щуку под Санкт-Петербургом. Что посоветуешь?»\n"
        "• «Подбери спиннинг до 5000 рублей»\n"
        "• «Чем отличается флюорокарбон от обычной лески?»"
    )


@router.message(F.text == "👤 Мой профиль")
async def menu_profile(message: Message, session: AsyncSession) -> None:
    from app.handlers.profile import show_profile
    await show_profile(message, session=session)


@router.message(F.text == "📔 Дневник")
async def menu_diary(message: Message, session: AsyncSession) -> None:
    from app.handlers.diary import cmd_diary
    await cmd_diary(message, session)


@router.message(F.text == "🕓 История")
async def menu_history(message: Message, session: AsyncSession) -> None:
    from app.handlers.history import show_history
    await show_history(message, session)


@router.message(F.text == "⭐ Тарифы")
async def menu_tariffs(message: Message, session: AsyncSession) -> None:
    await message.answer("⭐ Раздел тарифов появится после подключения оплаты.")


@router.message(F.text == "🛟 Поддержка")
async def menu_support(message: Message) -> None:
    # Обработчик в support.py (FSM). Здесь не перехватываем.
    pass