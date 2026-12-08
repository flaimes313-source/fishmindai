"""
Клавиатуры админ-панели (только для ADMIN_TELEGRAM_IDS).
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def admin_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="👥 Пользователи", callback_data="admin:users")
    builder.button(text="📊 Статистика", callback_data="admin:stats")
    builder.button(text="⚙️ Настройки", callback_data="admin:settings")
    builder.button(text="📝 Промпты", callback_data="admin:prompts")
    builder.button(text="📢 Реклама", callback_data="admin:ads")
    builder.button(text="💳 Платежи", callback_data="admin:payments")
    builder.button(text="❌ Закрыть", callback_data="admin:close")
    builder.adjust(2, 2, 2, 1)
    return builder.as_markup()


def admin_back_kb(callback_data: str = "admin:menu") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="◀️ Назад", callback_data=callback_data)
    return builder.as_markup()