from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from app.database.models import User

def admin_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="👥 Белый список (PRO)", callback_data="admin:whitelist")
    builder.button(text="👤 Пользователи", callback_data="admin:users")
    builder.button(text="📊 Статистика", callback_data="admin:stats")
    builder.button(text="❌ Закрыть", callback_data="admin:close")
    builder.adjust(1)
    return builder.as_markup()

def admin_whitelist_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Добавить PRO по ID", callback_data="admin:add_pro")
    builder.button(text="➖ Убрать PRO по ID", callback_data="admin:revoke_pro")
    builder.button(text="◀️ Назад", callback_data="admin:back")
    builder.adjust(1)
    return builder.as_markup()

def admin_cancel_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="❌ Отмена", callback_data="admin:cancel")
    return builder.as_markup()

def admin_users_list_kb(users: list[User]) -> InlineKeyboardMarkup:
    """Кнопки со списком пользователей (каждый — активная кнопка)."""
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
    builder.button(text="🔄 Обновить", callback_data=f"admin:user:{telegram_id}")
    builder.button(text="◀️ К списку", callback_data="admin:users")
    builder.adjust(2)
    return builder.as_markup()