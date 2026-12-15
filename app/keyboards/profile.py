"""
Клавиатуры профиля: настройки, часовой пояс, рыбы, способы ловли,
тарифы, детальные уведомления.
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
    builder.button(text="🔔 Уведомления", callback_data="profile:notif:menu")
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


# ---------- Любимые рыбы ----------
FISH_OPTIONS = [
    "Щука", "Окунь", "Судак", "Карп", "Карась",
    "Лещ", "Сом", "Форель", "Налим",
]


def fish_kb(selected: list[str]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for f in FISH_OPTIONS:
        mark = "✅ " if f in selected else "▫️ "
        builder.button(text=f"{mark}{f}", callback_data=f"profile:fish:{f}")
    builder.button(text="◀️ Назад", callback_data="profile:back")
    builder.adjust(2, 2, 2, 2, 1, 1)
    return builder.as_markup()


# ---------- Способы ловли ----------
METHOD_OPTIONS = [
    "Спиннинг", "Фидер", "Поплавок",
    "Карпфишинг", "Троллинг", "Зимняя ловля",
]


def methods_kb(selected: list[str]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for m in METHOD_OPTIONS:
        mark = "✅ " if m in selected else "▫️ "
        builder.button(text=f"{mark}{m}", callback_data=f"profile:method:{m}")
    builder.button(text="◀️ Назад", callback_data="profile:back")
    builder.adjust(2, 2, 2, 1)
    return builder.as_markup()


# ---------- Тарифы ----------
def tariffs_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="⭐ PRO 30 дней — 499 ₽", callback_data="tariff:buy_30d")
    builder.button(
        text="⭐ PRO 180 дней — 2500 ₽ (выгодно!)",
        callback_data="tariff:buy_180d",
    )
    builder.button(text="ℹ️ Что входит в PRO", callback_data="tariff:pro_info")
    builder.button(text="◀️ Назад", callback_data="profile:back")
    builder.adjust(1, 1, 1, 1)
    return builder.as_markup()


# ---------- Платежи ----------
def payments_back_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="◀️ Назад", callback_data="profile:back")
    return builder.as_markup()


# ---------- Детальные уведомления ----------
def notifications_kb(profile) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    w_mark = "✅" if profile.weather_notifications_enabled else "❌"
    f_mark = "✅" if profile.fishing_reminders_enabled else "❌"
    builder.button(
        text=f"{w_mark} Погода ({profile.weather_notify_time})",
        callback_data="profile:notif:weather_toggle",
    )
    builder.button(text="🕒 Время погоды", callback_data="profile:notif:weather_time")
    builder.button(
        text=f"{f_mark} Рыбалка ({profile.fishing_reminder_time})",
        callback_data="profile:notif:fishing_toggle",
    )
    builder.button(text="🕒 Время рыбалки", callback_data="profile:notif:fishing_time")
    builder.button(text="ℹ️ Подписка: всегда вкл", callback_data="profile:notif:sub_info")
    builder.button(text="◀️ Назад", callback_data="profile:back")
    builder.adjust(1)
    return builder.as_markup()


TIME_OPTIONS = ["08:00", "09:00", "12:00", "18:00", "20:00"]


def notify_time_kb(kind: str, selected: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for t in TIME_OPTIONS:
        mark = "✅ " if t == selected else "▫️ "
        builder.button(text=f"{mark}{t}", callback_data=f"profile:notif:{kind}_time:{t}")
    builder.button(text="◀️ Назад", callback_data="profile:notif:menu")
    builder.adjust(2, 2, 1, 1)
    return builder.as_markup()