"""
Клавиатуры профиля: настройки, часовой пояс, удаление данных.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.constants import TIMEZONES


def profile_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✏️ Регион", callback_data="profile:edit_region")
    builder.button(text="🌍 Часовой пояс", callback_data="profile:edit_timezone")
    builder.button(text="🐟 Любимые рыбы", callback_data="profile:edit_fish")
    builder.button(text="🎣 Способы ловли", callback_data="profile:edit_methods")
    builder.button(text="📊 Уровень опыта", callback_data="profile:edit_experience")
    builder.button(text="🔔 Уведомления", callback_data="profile:toggle_notifications")
    builder.button(text="⭐ Тариф", callback_data="profile:tariff")
    builder.button(text="💳 История платежей", callback_data="profile:payments")
    builder.button(text="🗑 Удалить все данные", callback_data="profile:delete_all")
    builder.adjust(2, 2, 2, 2, 1)
    return builder.as_markup()


def delete_confirm_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🗑 Да, удалить всё", callback_data="profile:delete_confirm")
    builder.button(text="❌ Отмена", callback_data="profile:delete_cancel")
    builder.adjust(2)
    return builder.as_markup()


def timezone_kb() -> InlineKeyboardMarkup:
    """Список часовых поясов."""
    builder = InlineKeyboardBuilder()
    for tz_id, tz_label in TIMEZONES:
        builder.button(text=tz_label, callback_data=f"profile:tz:{tz_id}")
    builder.button(text="◀️ Назад", callback_data="profile:back")
    builder.adjust(2)
    return builder.as_markup()


def experience_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🌱 Новичок", callback_data="profile:exp:novice")
    builder.button(text="🎣 Любитель", callback_data="profile:exp:amateur")
    builder.button(text="🏆 Опытный", callback_data="profile:exp:pro")
    builder.button(text="◀️ Назад", callback_data="profile:back")
    builder.adjust(2, 1)
    return builder.as_markup()


def back_to_profile_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="◀️ Назад", callback_data="profile:back")
    return builder.as_markup()