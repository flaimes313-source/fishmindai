"""
Клавиатуры для админ-панели FishMind AI.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.database.models import User


def admin_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="👥 Пользователи", callback_data="admin:users")
    builder.button(text="📊 Статистика", callback_data="admin:stats")
    builder.button(text="📢 Реклама", callback_data="admin:ads")
    builder.button(text="⚙️ Настройки и тексты", callback_data="admin:settings")
    builder.button(text="📨 Рассылка", callback_data="admin:mailing")
    builder.button(text="❌ Закрыть", callback_data="admin:close")
    builder.adjust(2, 2, 2)
    return builder.as_markup()


def admin_users_list_kb(users: list[User]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for u in users:
        name = u.first_name or u.username or "—"
        blocked = " 🚫" if u.is_blocked else ""
        builder.button(
            text=f"{name} ({u.telegram_id}){blocked}",
            callback_data=f"admin:user:{u.telegram_id}",
        )
    builder.button(text="◀️ Назад", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()


def admin_user_detail_kb(telegram_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✉️ Написать", callback_data=f"admin:msg:{telegram_id}")
    builder.button(text="◀️ К списку", callback_data="admin:users")
    builder.adjust(2)
    return builder.as_markup()


def admin_whitelist_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Добавить PRO по ID", callback_data="admin:add_pro")
    builder.button(text="➖ Убрать PRO по ID", callback_data="admin:revoke_pro")
    builder.button(text="◀️ Назад", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()


def admin_ads_menu_kb(advertisers: list[dict]) -> InlineKeyboardMarkup:
    """Список рекламодателей кнопками."""
    builder = InlineKeyboardBuilder()
    for item in advertisers:
        adv = item["advertiser"]
        camp = item["campaign"]
        clicks = item["clicks"]
        status = "🟢" if camp.is_active else "🔴"
        builder.button(
            text=f"{status} {adv.name} (кликов: {clicks})",
            callback_data=f"admin:ad:{camp.id}",
        )
    builder.button(text="➕ Добавить рекламодателя", callback_data="admin:ads:add")
    builder.button(text="◀️ Назад", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()


def admin_ad_detail_kb(campaign_id: int, is_active: bool) -> InlineKeyboardMarkup:
    """Карточка кампании: вкл/выкл, удалить, обновить, назад."""
    builder = InlineKeyboardBuilder()
    toggle_text = "⏸ Выключить" if is_active else "▶️ Включить"
    builder.button(text=toggle_text, callback_data=f"admin:ad:toggle:{campaign_id}")
    builder.button(text="🗑 Удалить", callback_data=f"admin:ad:delete:{campaign_id}")
    builder.button(text="🔄 Обновить статистику", callback_data=f"admin:ad:{campaign_id}")
    builder.button(text="◀️ К списку", callback_data="admin:ads")
    builder.adjust(2, 1, 1)
    return builder.as_markup()


def admin_ad_delete_confirm_kb(campaign_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text="🗑 Да, удалить",
        callback_data=f"admin:ad:delete_confirm:{campaign_id}",
    )
    builder.button(text="❌ Отмена", callback_data=f"admin:ad:{campaign_id}")
    builder.adjust(2)
    return builder.as_markup()


def admin_mailing_type_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Только текст", callback_data="admin:mail:type:text")
    builder.button(text="🖼 Фото + текст", callback_data="admin:mail:type:photo")
    builder.button(text="◀️ Отмена", callback_data="admin:cancel")
    builder.adjust(1)
    return builder.as_markup()


def admin_mailing_audience_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Все пользователи", callback_data="admin:mail:aud:all")
    builder.button(text="Только PRO", callback_data="admin:mail:aud:pro")
    builder.button(text="Только FREE", callback_data="admin:mail:aud:free")
    builder.button(text="◀️ Отмена", callback_data="admin:cancel")
    builder.adjust(1)
    return builder.as_markup()


def admin_cancel_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="admin:cancel")
    return builder.as_markup()