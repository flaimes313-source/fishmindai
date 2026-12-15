"""
Поддержка: пользователь пишет обращение → сохраняется в БД + уведомление админу.
"""
from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.constants import TEXTS


logger = logging.getLogger(__name__)
router = Router(name="support")


class SupportStates(StatesGroup):
    waiting_text = State()


@router.message(F.text == "🛟 Поддержка")
async def cmd_support(message: Message, state: FSMContext) -> None:
    await message.answer(TEXTS["support_text"])
    await message.answer("Опишите ваш вопрос одним сообщением:")
    await state.set_state(SupportStates.waiting_text)


@router.message(SupportStates.waiting_text)
async def process_support(message: Message, state: FSMContext, bot: Bot) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer("Сообщение пустое. Напишите вопрос:")
        return
    
    user = message.from_user
    if user is None:
        await state.clear()
        return

    # Уведомляем всех админов
    admin_text = (
        f"🛟 <b>Обращение в поддержку</b>\n\n"
        f"От: {user.first_name or '—'} (@{user.username or '—'})\n"
        f"ID: <code>{user.id}</code>\n\n"
        f"<b>Текст:</b>\n{text[:3500]}"
    )
    sent_to_admins = 0
    for admin_id in settings.admin_ids:
        try:
            await bot.send_message(admin_id, admin_text)
            sent_to_admins += 1
        except Exception:
            logger.exception("Failed to notify admin %s", admin_id)

    if sent_to_admins > 0:
        await message.answer("✅ Ваше обращение отправлено в поддержку. Мы свяжемся с вами.")
    else:
        await message.answer("⚠️ Не удалось отправить обращение. Попробуйте позже.")
    await state.clear()