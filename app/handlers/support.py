"""
Поддержка:
- Пользователь пишет обращение → уведомление всем админам с кнопкой «Ответить».
- Админ нажимает «Ответить» → вводит текст → сообщение уходит пользователю.
"""
from __future__ import annotations

import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.constants import TEXTS
from app.filters.admin_filter import IsAdminFilter


logger = logging.getLogger(__name__)
router = Router(name="support")


class SupportStates(StatesGroup):
    waiting_text = State()


class AdminReplyStates(StatesGroup):
    waiting_reply_text = State()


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

    admin_text = (
        f"🛟 <b>Обращение в поддержку</b>\n\n"
        f"От: {user.first_name or '—'} (@{user.username or '—'})\n"
        f"ID: <code>{user.id}</code>\n\n"
        f"<b>Текст:</b>\n{text[:3500]}"
    )
    reply_kb = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(
                text="✉️ Ответить",
                callback_data=f"support:reply:{user.id}",
            )
        ]]
    )

    sent_to_admins = 0
    for admin_id in settings.admin_ids:
        try:
            await bot.send_message(admin_id, admin_text, reply_markup=reply_kb)
            sent_to_admins += 1
        except Exception:
            logger.exception("Failed to notify admin %s", admin_id)

    if sent_to_admins > 0:
        await message.answer("✅ Ваше обращение отправлено в поддержку. Мы свяжемся с вами.")
    else:
        await message.answer("⚠️ Не удалось отправить обращение. Попробуйте позже.")
    await state.clear()


# ---------- Ответ админа ----------
@router.callback_query(IsAdminFilter(), F.data.startswith("support:reply:"))
async def cb_support_reply(call: CallbackQuery, state: FSMContext) -> None:
    try:
        user_tg_id = int(call.data.split(":")[2])
    except (ValueError, IndexError):
        await call.answer("Ошибка", show_alert=True)
        return

    await call.message.answer(
        f"✉️ Введите ответ для пользователя <code>{user_tg_id}</code>:"
    )
    await state.update_data(reply_user_id=user_tg_id)
    await state.set_state(AdminReplyStates.waiting_reply_text)
    await call.answer()


@router.message(AdminReplyStates.waiting_reply_text)
async def process_admin_reply(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    user_tg_id = data.get("reply_user_id")
    if not user_tg_id:
        await message.answer("Ошибка: не найден пользователь.")
        await state.clear()
        return

    reply_text = (message.text or "").strip()
    if not reply_text:
        await message.answer("Ответ не может быть пустым. Введите снова:")
        return

    try:
        await bot.send_message(
            user_tg_id,
            f"✉️ <b>Ответ службы поддержки:</b>\n\n{reply_text}",
        )
        await message.answer("✅ Ответ отправлен пользователю.")
    except Exception as e:
        logger.exception("Failed to send support reply")
        await message.answer(f"❌ Не удалось отправить: {e}")
    await state.clear()