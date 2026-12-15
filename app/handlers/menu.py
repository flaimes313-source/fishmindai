"""
Обработка кнопок главного меню.
"""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import calc_6m_discount
from app.keyboards.profile import tariffs_kb
from app.services.user_service import get_subscription, get_user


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
    user = await get_user(session, message.from_user.id)
    if not user:
        await message.answer("Нажмите /start, чтобы начать.")
        return

    sub = await get_subscription(session, user.id)
    plan = sub.plan.value if sub else "free"
    plan_label = "PRO" if plan.startswith("pro") else "FREE"
    expires = "—"
    if sub and sub.expires_at:
        expires = sub.expires_at.strftime("%d.%m.%Y")
    elif sub and plan.startswith("pro"):
        expires = "бессрочно"

    save, pct = calc_6m_discount()

    text = (
        f"⭐ <b>Тарифы FishMind AI</b>\n\n"
        f"Ваш тариф: <b>{plan_label}</b> (до {expires})\n\n"
        f"<b>FREE — 0 ₽</b>\n"
        f"• 2 AI-запроса в день\n"
        f"• 1 прогноз в день\n"
        f"• 1 фотоанализ в день\n\n"
        f"<b>PRO 30 дней — 499 ₽</b>\n"
        f"• 30 AI-запросов в день\n"
        f"• 10 прогнозов в день\n"
        f"• 10 фотоанализов в день\n"
        f"🎁 При первой покупке +14 дней в подарок (итого 44)\n\n"
        f"<b>PRO 180 дней — 2500 ₽</b>\n"
        f"• Всё из PRO 30 дней\n"
        f"• Выгода {save} ₽ (≈{pct}%)\n"
        f"🎁 При первой покупке +30 дней в подарок (итого 210)\n\n"
        f"<i>Оплата через ЮKassa — в ближайшем обновлении.</i>"
    )
    await message.answer(text, reply_markup=tariffs_kb())