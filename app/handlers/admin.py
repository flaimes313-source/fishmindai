"""
Админ-панель. Доступна только для ADMIN_TELEGRAM_IDS.
"""
from __future__ import annotations
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.filters.admin_filter import IsAdminFilter
from app.keyboards.admin import admin_menu_kb, admin_whitelist_kb, admin_cancel_kb
from app.services.user_service import (
    grant_pro_by_telegram_id,
    revoke_pro_by_telegram_id,
    get_all_pro_users,
    get_all_users,
    get_user_stats,
    get_global_stats,
)

logger = logging.getLogger(__name__)
router = Router(name="admin")
router.message.filter(IsAdminFilter())
router.callback_query.filter(IsAdminFilter())

class AdminStates(StatesGroup):
    waiting_for_add_id = State()
    waiting_for_remove_id = State()
    waiting_for_user_id_view = State()

@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    await message.answer("🛠 <b>Админ-панель</b>\nВыберите действие:", reply_markup=admin_menu_kb())

@router.callback_query(F.data == "admin:close")
async def cb_close(call: CallbackQuery) -> None:
    await call.message.delete()
    await call.answer()

@router.callback_query(F.data == "admin:back")
async def cb_back(call: CallbackQuery) -> None:
    await call.message.edit_text("🛠 <b>Админ-панель</b>\nВыберите действие:", reply_markup=admin_menu_kb())
    await call.answer()

# --- БЕЛЫЙ СПИСОК PRO ---
@router.callback_query(F.data == "admin:whitelist")
async def cb_whitelist(call: CallbackQuery, session: AsyncSession) -> None:
    pro_users = await get_all_pro_users(session)
    text = "👥 <b>Белый список (PRO)</b>\n\n"
    if pro_users:
        text += "<b>Текущие PRO:</b>\n"
        for u in pro_users[:10]:
            text += f"• <code>{u.telegram_id}</code> — {u.first_name or u.username or '—'}\n"
        if len(pro_users) > 10: text += f"...и ещё {len(pro_users) - 10}\n"
    else:
        text += "Нет активных PRO.\n"
    await call.message.edit_text(text, reply_markup=admin_whitelist_kb())
    await call.answer()

@router.callback_query(F.data == "admin:add_pro")
async def cb_add_pro(call: CallbackQuery, state: FSMContext) -> None:
    await call.message.edit_text("Отправьте Telegram ID для выдачи PRO (бессрочно):", reply_markup=admin_cancel_kb())
    await state.set_state(AdminStates.waiting_for_add_id)
    await call.answer()

@router.message(AdminStates.waiting_for_add_id)
async def process_add_id(message: Message, state: FSMContext, session: AsyncSession) -> None:
    text = message.text.strip()
    if not text.isdigit():
        await message.answer("Ошибка: ID должен быть числом.")
        return
    success = await grant_pro_by_telegram_id(session, int(text))
    if success:
        await message.answer(f"✅ PRO выдан навсегда для ID <code>{text}</code>.", reply_markup=admin_menu_kb())
    else:
        await message.answer(f"❌ Пользователь с ID <code>{text}</code> не найден (нажмите /start).", reply_markup=admin_menu_kb())
    await state.clear()

@router.callback_query(F.data == "admin:revoke_pro")
async def cb_revoke_pro(call: CallbackQuery, state: FSMContext) -> None:
    await call.message.edit_text("Отправьте Telegram ID для снятия PRO:", reply_markup=admin_cancel_kb())
    await state.set_state(AdminStates.waiting_for_remove_id)
    await call.answer()

@router.message(AdminStates.waiting_for_remove_id)
async def process_remove_id(message: Message, state: FSMContext, session: AsyncSession) -> None:
    text = message.text.strip()
    if not text.isdigit():
        await message.answer("Ошибка: ID должен быть числом.")
        return
    success = await revoke_pro_by_telegram_id(session, int(text))
    if success:
        await message.answer(f"✅ PRO снят для ID <code>{text}</code>.", reply_markup=admin_menu_kb())
    else:
        await message.answer(f"❌ Пользователь с ID <code>{text}</code> не найден.", reply_markup=admin_menu_kb())
    await state.clear()

# --- ВСЕ ПОЛЬЗОВАТЕЛИ ---
@router.callback_query(F.data == "admin:users")
async def cb_users(call: CallbackQuery, session: AsyncSession) -> None:
    users = await get_all_users(session, limit=20)
    text = "👤 <b>Последние 20 пользователей</b>\n\n"
    for u in users:
        status = "🚫" if u.is_blocked else ""
        text += f"• <code>{u.telegram_id}</code> | {u.first_name or u.username or '—'} {status}\n"
    text += "\nДля просмотра детальной статистики отправьте ID пользователя."
    
    await call.message.edit_text(text, reply_markup=admin_cancel_kb())
    await call.answer()
    # Здесь мы не ставим FSM, а используем следующее сообщение как запрос. Для простоты можно добавить кнопку "Назад"
    # В реальном проекте лучше сделать пагинацию, но для MVP покажем список.

@router.callback_query(F.data == "admin:stats")
async def cb_stats(call: CallbackQuery, session: AsyncSession) -> None:
    stats = await get_global_stats(session)
    text = (
        f"📊 <b>Общая статистика</b>\n\n"
        f"Всего пользователей: <b>{stats['total_users']}</b>\n"
        f"Активных PRO: <b>{stats['total_pro']}</b>\n"
        f"Всего AI-запросов: <b>{stats['total_requests']}</b>\n"
        f"Запросов сегодня: <b>{stats['today_requests']}</b>\n"
    )
    await call.message.edit_text(text, reply_markup=admin_menu_kb())
    await call.answer()

@router.callback_query(F.data == "admin:cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu_kb())
    await call.answer()