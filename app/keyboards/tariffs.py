"""
Клавиатуры тарифов.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def tariffs_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="⭐ Оформить PRO (499 ₽)", callback_data="tariff:buy_pro")
    builder.button(text="ℹ️ Что входит в PRO", callback_data="tariff:pro_info")
    builder.button(text="◀️ Назад", callback_data="tariff:back")
    builder.adjust(1, 1, 1)
    return builder.as_markup()


def payment_method_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="💳 ЮKassa", callback_data="pay:yookassa")
    builder.button(text="⭐ Telegram Stars", callback_data="pay:stars")
    builder.button(text="❌ Отмена", callback_data="pay:cancel")
    builder.adjust(1, 1, 1)
    return builder.as_markup()