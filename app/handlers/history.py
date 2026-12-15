"""
История AI-запросов: список диалогов, просмотр, удаление.
"""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.history_service import get_conversation, list_conversations, delete_conversation
from app.services.user_service import get_user


logger = logging.getLogger(__name__)
router = Router(name="history")


def _history_list_kb(convs):
    builder = InlineKeyboardBuilder()
    for c in convs:
        title = (c.title or "Диалог")[:30]
        builder.button(text=title, callback_data=f"hist:open:{c.id}")
    builder.adjust(1)
    return builder


async def show_history(message: Message, session: AsyncSession) -> None:
    user = message.from_user
    if user is None:
        return
    db_user = await get_user(session, user.id)
    if db_user is None:
        await message.answer("Нажмите /start, чтобы начать.")
        return

    convs = await list_conversations(session, db_user.id, limit=10)
    if not convs:
        await message.answer("🕓 История пуста. Задайте первый вопрос AI.")
        return

    builder = _history_list_kb(convs)
    await message.answer(
        "🕓 <b>Ваши последние диалоги</b>\n\nВыберите диалог для просмотра:",
        reply_markup=builder.as_markup(),
    )


@router.message(F.text == "🕓 История")
async def cmd_history(message: Message, session: AsyncSession) -> None:
    await show_history(message, session)


@router.callback_query(F.data.startswith("hist:open:"))
async def open_history_item(call: CallbackQuery, session: AsyncSession) -> None:
    if call.from_user is None or call.data is None:
        return
    conv_id = int(call.data.split(":")[2])
    db_user = await get_user(session, call.from_user.id)
    if db_user is None:
        await call.answer("Нажмите /start", show_alert=True); return

    conv = await get_conversation(session, conv_id, db_user.id)
    if conv is None:
        await call.answer("Диалог не найден", show_alert=True); return

    lines = [f"🕓 <b>{conv.title or 'Диалог'}</b>\n"]
    for m in conv.messages[-10:]:
        role = "👤 Вы" if m.role == "user" else "🤖 AI"
        content = m.content[:300]
        lines.append(f"<b>{role}:</b> {content}")
    text = "\n\n".join(lines)[:4000]

    builder = InlineKeyboardBuilder()
    builder.button(text="✏️ Продолжить диалог", callback_data=f"hist:continue:{conv.id}")
    builder.button(text="🗑 Удалить диалог", callback_data=f"hist:delete:{conv.id}")
    builder.button(text="◀️ Назад", callback_data="hist:back")
    builder.adjust(1, 1, 1)

    try:
        await call.message.edit_text(text, reply_markup=builder.as_markup())
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data == "hist:back")
async def back_to_history(call: CallbackQuery, session: AsyncSession) -> None:
    if call.from_user is None:
        return
    db_user = await get_user(session, call.from_user.id)
    if db_user is None:
        await call.answer("Нажмите /start", show_alert=True); return
    convs = await list_conversations(session, db_user.id, limit=10)
    builder = _history_list_kb(convs)
    try:
        await call.message.edit_text(
            "🕓 <b>Ваши последние диалоги</b>\n\nВыберите диалог:",
            reply_markup=builder.as_markup(),
        )
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data.startswith("hist:delete:"))
async def delete_history_item(call: CallbackQuery, session: AsyncSession) -> None:
    if call.from_user is None or call.data is None:
        return
    conv_id = int(call.data.split(":")[2])
    db_user = await get_user(session, call.from_user.id)
    if db_user is None:
        await call.answer("Нажмите /start", show_alert=True); return
    ok = await delete_conversation(session, conv_id, db_user.id)
    await call.answer("Удалено" if ok else "Не найдено")
    convs = await list_conversations(session, db_user.id, limit=10)
    if not convs:
        try:
            await call.message.edit_text("🕓 История пуста.")
        except Exception:
            pass
        return
    builder = _history_list_kb(convs)
    try:
        await call.message.edit_text(
            "🕓 <b>Ваши последние диалоги</b>\n\nВыберите диалог:",
            reply_markup=builder.as_markup(),
        )
    except Exception:
        pass


@router.callback_query(F.data.startswith("hist:continue:"))
async def continue_dialog(call: CallbackQuery) -> None:
    await call.message.answer("Просто напишите следующий вопрос — я продолжу диалог.")
    await call.answer()