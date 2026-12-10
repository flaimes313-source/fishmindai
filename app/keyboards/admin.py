from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

def admin_menu_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="👥 Белый список (PRO)", callback_data="admin:whitelist")
    builder.button(text="👤 Все пользователи", callback_data="admin:users")
    builder.button(text="📊 Статистика", callback_data="admin:stats")
    builder.button(text="❌ Закрыть", callback_data="admin:close")
    builder.adjust(1, 1, 1, 1)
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