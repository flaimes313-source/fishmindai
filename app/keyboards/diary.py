"""
Клавиатуры дневника рыбалки.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def diary_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Добавить запись", callback_data="diary:add")
    builder.button(text="📖 Мои записи", callback_data="diary:list")
    builder.button(text="◀️ Назад", callback_data="diary:back")
    builder.adjust(2, 1)
    return builder.as_markup()


def diary_cancel_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="diary:cancel")
    return builder.as_markup()


def diary_skip_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="⏭ Пропустить", callback_data="diary:skip")
    builder.button(text="❌ Отмена", callback_data="diary:cancel")
    builder.adjust(2)
    return builder.as_markup()


def diary_list_kb(sessions: list) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for s in sessions:
        date_str = s.trip_date.strftime("%d.%m.%Y")
        builder.button(
            text=f"📅 {date_str} — {s.waterbody_name[:30]}",
            callback_data=f"diary:view:{s.id}",
        )
    builder.button(text="◀️ Назад", callback_data="diary:back")
    builder.adjust(1)
    return builder.as_markup()


def diary_view_kb(session_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🗑 Удалить", callback_data=f"diary:delete:{session_id}")
    builder.button(text="◀️ К списку", callback_data="diary:list")
    builder.adjust(2)
    return builder.as_markup()


def diary_delete_confirm_kb(session_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🗑 Да, удалить", callback_data=f"diary:delete_confirm:{session_id}")
    builder.button(text="❌ Отмена", callback_data=f"diary:view:{session_id}")
    builder.adjust(2)
    return builder.as_markup()