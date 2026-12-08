"""
Общие клавиатуры: главное меню, отмена, назад.
"""
from __future__ import annotations

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu_kb() -> ReplyKeyboardMarkup:
    """Главное меню (Reply)."""
    kb = [
        [KeyboardButton(text="💬 Задать вопрос AI")],
        [KeyboardButton(text="👤 Мой профиль"), KeyboardButton(text="📔 Дневник")],
        [KeyboardButton(text="🕓 История"), KeyboardButton(text="⭐ Тарифы")],
        [KeyboardButton(text="🛟 Поддержка")],
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)


def cancel_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Отмена")]],
        resize_keyboard=True,
    )


def back_inline_kb(callback_data: str = "back") -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="◀️ Назад", callback_data=callback_data)
    return builder.as_markup()