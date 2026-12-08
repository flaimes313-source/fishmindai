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
    builder.adjust(2)
    return builder.as_markup()


def diary_cancel_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="diary:cancel")
    return builder.as_markup()