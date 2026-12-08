"""
Клавиатуры экрана согласия на обработку ПД (ТЗ п. 3).
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.config import settings


def consent_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📄 Согласие на обработку ПД", url=settings.personal_data_consent_url)
    builder.button(text="📄 Политика обработки ПД", url=settings.privacy_policy_url)
    builder.button(text="✅ Принимаю", callback_data="consent:accept")
    builder.button(text="❌ Не принимаю", callback_data="consent:reject")
    builder.adjust(1, 1, 2)
    return builder.as_markup()