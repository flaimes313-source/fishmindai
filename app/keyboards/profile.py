"""
Клавиатуры профиля: настройки, удаление данных.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def profile_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✏️ Изменить регион", callback_data="profile:edit_region")
    builder.button(text="🐟 Любимые рыбы", callback_data="profile:edit_fish")
    builder.button(text="🎣 Способы ловли", callback_data="profile:edit_methods")
    builder.button(text="📊 Уровень опыта", callback_data="profile:edit_experience")
    builder.button(text="🔔 Уведомления", callback_data="profile:toggle_notifications")
    builder.button(text="⭐ Тариф", callback_data="profile:tariff")
    builder.button(text="💳 История платежей", callback_data="profile:payments")
    builder.button(text="📄 Политика ПД", url="https://example.ru/privacy")
    builder.button(text="🗑 Удалить все данные", callback_data="profile:delete_all")
    builder.adjust(2, 2, 2, 1, 1, 1)
    return builder.as_markup()


def delete_confirm_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🗑 Да, удалить всё", callback_data="profile:delete_confirm")
    builder.button(text="❌ Отмена", callback_data="profile:delete_cancel")
    builder.adjust(2)
    return builder.as_markup()