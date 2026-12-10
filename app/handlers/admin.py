"""
Админ-панель. Доступна только для ADMIN_TELEGRAM_IDS.
Позволяет выдавать/забирать PRO по Telegram ID.
"""
from __future__ import annotations
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.filters.admin_filter import IsAdminFilter
from app.keyboards.admin import admin_menu_kb, admin_users_menu_kb, admin_cancel_kb
from app.services.user_service import (
    grant_pro_by_telegram_id,
    revoke_pro_by_telegram_id,
    get_all_pro_users,
)

logger = logging.getLogger(__name__)
router = Router(name="admin")
# Фильтр админа на весь роутер
router.message.filter(IsAdminFilter())
router.callback_query.filter(IsAdminFilter())

class AdminStates(StatesGroup):
    waiting_for_add_id = State()
    waiting_for_remove_id = State()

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

@router.callback_query(F.data == "admin:users")
async def cb_users(call: CallbackQuery, session: AsyncSession) -> None:
    pro_users = await get_all_pro_users(session)
    text = "👥 <b>Управление PRO-доступом</b>\n\n"
    
    if pro_users:
        text += "<b>Текущие PRO-пользователи:</b>\n"
        for u in pro_users[:10]:  # Показываем первых 10
            name = u.first_name or u.username or "Без имени"
            text += f"• <code>{u.telegram_id}</code> — {name}\n"
        if len(pro_users) > 10:
            text += f"...и ещё {len(pro_users) - 10}\n"
    else:
        text += "Нет активных PRO-подписок.\n"
        
    await call.message.edit_text(text, reply_markup=admin_users_menu_kb())
    await call.answer()

@router.callback_query(F.data == "admin:add_pro")
async def cb_add_pro(call: CallbackQuery, state: FSMContext) -> None:
    await call.message.edit_text(
        "Отправьте Telegram ID пользователя, которому нужно выдать PRO:",
        reply_markup=admin_cancel_kb()
    )
    await state.set_state(AdminStates.waiting_for_add_id)
    await call.answer()

@router.message(AdminStates.waiting_for_add_id)
async def process_add_id(message: Message, state: FSMContext, session: AsyncSession) -> None:
    text = message.text.strip()
    if not text.isdigit():
        await message.answer("Ошибка: ID должен состоять только из цифр. Попробуйте снова.")
        return
    
    tg_id = int(text)
    success = await grant_pro_by_telegram_id(session, tg_id, days=30)
    
    if success:
        await message.answer(
            f"✅ Пользователю <code>{tg_id}</code> выдан PRO на 30 дней.",
            reply_markup=admin_menu_kb()
        )
    else:
        await message.answer(
            f"❌ Пользователь с ID <code>{tg_id}</code> не найден в базе. "
            "Он должен сначала запустить бота (/start).",
            reply_markup=admin_menu_kb()
        )
    await state.clear()

@router.callback_query(F.data == "admin:revoke_pro")
async def cb_revoke_pro(call: CallbackQuery, state: FSMContext) -> None:
    await call.message.edit_text(
        "Отправьте Telegram ID пользователя, у которого нужно забрать PRO:",
        reply_markup=admin_cancel_kb()
    )
    await state.set_state(AdminStates.waiting_for_remove_id)
    await call.answer()

@router.message(AdminStates.waiting_for_remove_id)
async def process_remove_id(message: Message, state: FSMContext, session: AsyncSession) -> None:
    text = message.text.strip()
    if not text.isdigit():
        await message.answer("Ошибка: ID должен состоять только из цифр. Попробуйте снова.")
        return
    
    tg_id = int(text)
    success = await revoke_pro_by_telegram_id(session, tg_id)
    
    if success:
        await message.answer(
            f"✅ У пользователя <code>{tg_id}</code> забран PRO. Теперь он на тарифе FREE.",
            reply_markup=admin_menu_kb()
        )
    else:
        await message.answer(
            f"❌ Пользователь с ID <code>{tg_id}</code> не найден или у него нет PRO.",
            reply_markup=admin_menu_kb()
        )
    await state.clear()

@router.callback_query(F.data == "admin:cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text("🛠 <b>Админ-панель</b>\nВыберите действие:", reply_markup=admin_menu_kb())
    await call.answer()