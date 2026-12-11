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
        builder.button(text=f"{name} ({u.telegram_id}){blocked}", callback_data=f"admin:user:{u.telegram_id}")
    builder.button(text="◀️ Назад", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()

def admin_user_detail_kb(telegram_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✉️ Написать", callback_data=f"admin:msg:{telegram_id}")
    builder.button(text="◀️ К списку", callback_data="admin:users")
    builder.adjust(2)
    return builder.as_markup()

def admin_ads_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Добавить рекламодателя", callback_data="admin:ads:add")
    builder.button(text="📊 Статистика кликов", callback_data="admin:ads:stats")
    builder.button(text="◀️ Назад", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()

def admin_mailing_audience_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Все пользователи", callback_data="admin:mail:all")
    builder.button(text="Только PRO", callback_data="admin:mail:pro")
    builder.button(text="Только FREE", callback_data="admin:mail:free")
    builder.button(text="◀️ Отмена", callback_data="admin:cancel")
    builder.adjust(1)
    return builder.as_markup()