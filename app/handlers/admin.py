"""
Админ-панель: PRO, пользователи, статистика, реклама, настройки, рассылка.
"""
from __future__ import annotations
import logging

from aiogram import F, Router, Bot
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.filters.admin_filter import IsAdminFilter
from app.keyboards.admin import (
    admin_menu_kb, admin_whitelist_kb, admin_cancel_kb,
    admin_users_list_kb, admin_user_detail_kb, admin_ads_menu_kb,
    admin_ad_detail_kb, admin_mailing_type_kb, admin_mailing_audience_kb,
)
from app.services.user_service import (
    grant_pro_by_telegram_id, revoke_pro_by_telegram_id, get_all_pro_users,
    get_all_users, get_user_stats, get_global_stats,
)
from app.services.advertising_service import (
    create_advertiser, get_all_advertisers_with_stats, get_campaign_stats,
)
from app.services.mailing_service import send_mailing

logger = logging.getLogger(__name__)
router = Router(name="admin")
router.message.filter(IsAdminFilter())
router.callback_query.filter(IsAdminFilter())


class AdminStates(StatesGroup):
    waiting_for_add_id = State()
    waiting_for_remove_id = State()
    waiting_for_ad_name = State()
    waiting_for_ad_url = State()
    waiting_for_ad_keywords = State()
    waiting_for_mailing_text = State()
    waiting_for_mailing_photo = State()
    waiting_for_mailing_button_text = State()
    waiting_for_mailing_button_url = State()
    waiting_for_personal_msg_text = State()


@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    await message.answer("🛠 <b>Админ-панель</b>", reply_markup=admin_menu_kb())


@router.callback_query(F.data == "admin:close")
async def cb_close(call: CallbackQuery) -> None:
    await call.message.delete()
    await call.answer()


@router.callback_query(F.data == "admin:back")
async def cb_back(call: CallbackQuery) -> None:
    await call.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu_kb())
    await call.answer()


# --- ПОЛЬЗОВАТЕЛИ ---
@router.callback_query(F.data == "admin:users")
async def cb_users(call: CallbackQuery, session: AsyncSession) -> None:
    users = await get_all_users(session, limit=30)
    await call.message.edit_text("👤 <b>Пользователи</b>", reply_markup=admin_users_list_kb(users))
    await call.answer()


@router.callback_query(F.data.startswith("admin:user:"))
async def cb_user_detail(call: CallbackQuery, session: AsyncSession) -> None:
    telegram_id = int(call.data.split(":")[2])
    stats = await get_user_stats(session, telegram_id)
    if not stats:
        await call.answer("Не найден", show_alert=True); return

    u = stats["user"]
    blocked = "🚫" if u.is_blocked else "✅"
    text = (
        f"👤 <b>{u.first_name or '—'}</b> (@{u.username or '—'})\n"
        f"🆔 <code>{u.telegram_id}</code> | {blocked}\n"
        f"📅 {u.created_at.strftime('%d.%m.%Y')}\n\n"
        f"📊 Запросов: {stats['total_requests']} (успешных {stats['success_requests']})\n"
        f"🔤 Токены: {stats['total_tokens']} | 💰 Стоимость: <b>{stats['cost_rub']} ₽</b>"
    )
    await call.message.edit_text(text, reply_markup=admin_user_detail_kb(telegram_id))
    await call.answer()


@router.callback_query(F.data.startswith("admin:msg:"))
async def cb_personal_msg(call: CallbackQuery, state: FSMContext) -> None:
    tg_id = int(call.data.split(":")[2])
    await call.message.edit_text(f"Введите сообщение для <code>{tg_id}</code>:", reply_markup=admin_cancel_kb())
    await state.update_data(target_user_id=tg_id)
    await state.set_state(AdminStates.waiting_for_personal_msg_text)
    await call.answer()


@router.message(AdminStates.waiting_for_personal_msg_text)
async def process_personal_msg(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    tg_id = data["target_user_id"]
    try:
        await bot.send_message(tg_id, f"✉️ <b>Сообщение от администратора:</b>\n\n{message.text}")
        await message.answer("✅ Отправлено.", reply_markup=admin_menu_kb())
    except Exception as e:
        await message.answer(f"❌ Ошибка: {e}", reply_markup=admin_menu_kb())
    await state.clear()


# --- СТАТИСТИКА ---
@router.callback_query(F.data == "admin:stats")
async def cb_stats(call: CallbackQuery, session: AsyncSession) -> None:
    stats = await get_global_stats(session)
    text = (
        f"📊 <b>Общая статистика</b>\n\n"
        f"Пользователей: <b>{stats['total_users']}</b>\n"
        f"PRO: <b>{stats['total_pro']}</b>\n"
        f"Запросов сегодня: <b>{stats['today_requests']}</b>\n"
        f"Всего токенов: <b>{stats['total_tokens']}</b>"
    )
    await call.message.edit_text(text, reply_markup=admin_menu_kb())
    await call.answer()


# --- РЕКЛАМА ---
@router.callback_query(F.data == "admin:ads")
async def cb_ads(call: CallbackQuery, session: AsyncSession) -> None:
    advertisers = await get_all_advertisers_with_stats(session)
    if not advertisers:
        text = "📢 <b>Реклама</b>\n\nПока нет добавленных рекламодателей."
    else:
        text = "📢 <b>Реклама</b>\n\nНажмите на рекламодателя, чтобы увидеть статистику:"
    await call.message.edit_text(text, reply_markup=admin_ads_menu_kb(advertisers))
    await call.answer()


@router.callback_query(F.data.startswith("admin:ad:"))
async def cb_ad_detail(call: CallbackQuery, session: AsyncSession) -> None:
    campaign_id = int(call.data.split(":")[2])
    stats = await get_campaign_stats(session, campaign_id)
    text = (
        f"📢 <b>Кампания #{campaign_id}</b>\n\n"
        f"Всего кликов: <b>{stats['total_clicks']}</b>\n"
        f"Сегодня: <b>{stats['today_clicks']}</b>"
    )
    await call.message.edit_text(text, reply_markup=admin_ad_detail_kb(campaign_id))
    await call.answer()


@router.callback_query(F.data == "admin:ads:add")
async def cb_ads_add(call: CallbackQuery, state: FSMContext) -> None:
    await call.message.edit_text("Введите название магазина:", reply_markup=admin_cancel_kb())
    await state.set_state(AdminStates.waiting_for_ad_name)
    await call.answer()


@router.message(AdminStates.waiting_for_ad_name)
async def process_ad_name(message: Message, state: FSMContext) -> None:
    await state.update_data(ad_name=message.text)
    await message.answer("Введите ссылку (URL):")
    await state.set_state(AdminStates.waiting_for_ad_url)


@router.message(AdminStates.waiting_for_ad_url)
async def process_ad_url(message: Message, state: FSMContext) -> None:
    await state.update_data(ad_url=message.text)
    await message.answer("Введите ключевые слова через запятую (например: спиннинг, катушка, блесна):")
    await state.set_state(AdminStates.waiting_for_ad_keywords)


@router.message(AdminStates.waiting_for_ad_keywords)
async def process_ad_keywords(message: Message, state: FSMContext, session: AsyncSession) -> None:
    data = await state.get_data()
    keywords = [k.strip() for k in message.text.split(",") if k.strip()]
    await create_advertiser(session, name=data["ad_name"], url=data["ad_url"], keywords=keywords)
    await message.answer("✅ Рекламодатель добавлен.", reply_markup=admin_menu_kb())
    await state.clear()


# --- РАССЫЛКА ---
@router.callback_query(F.data == "admin:mailing")
async def cb_mailing(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text("📨 <b>Рассылка</b>\nВыберите тип:", reply_markup=admin_mailing_type_kb())
    await call.answer()


@router.callback_query(F.data.startswith("admin:mail:type:"))
async def cb_mailing_type(call: CallbackQuery, state: FSMContext) -> None:
    mail_type = call.data.split(":")[3]  # text или photo
    await state.update_data(mail_type=mail_type)
    if mail_type == "photo":
        await call.message.edit_text("Отправьте фото для рассылки:", reply_markup=admin_cancel_kb())
        await state.set_state(AdminStates.waiting_for_mailing_photo)
    else:
        await call.message.edit_text("Введите текст рассылки:", reply_markup=admin_cancel_kb())
        await state.set_state(AdminStates.waiting_for_mailing_text)
    await call.answer()


@router.message(AdminStates.waiting_for_mailing_photo)
async def process_mailing_photo(message: Message, state: FSMContext) -> None:
    if not message.photo:
        await message.answer("Пожалуйста, отправьте фото.")
        return
    await state.update_data(photo_file_id=message.photo[-1].file_id)
    await message.answer("Введите подпись к фото (текст):")
    await state.set_state(AdminStates.waiting_for_mailing_text)


@router.message(AdminStates.waiting_for_mailing_text)
async def process_mailing_text(message: Message, state: FSMContext) -> None:
    await state.update_data(mail_text=message.text)
    await message.answer("Добавить кнопку-ссылку? Введите текст кнопки (или /skip, чтобы пропустить):")
    await state.set_state(AdminStates.waiting_for_mailing_button_text)


@router.message(AdminStates.waiting_for_mailing_button_text)
async def process_button_text(message: Message, state: FSMContext) -> None:
    if message.text == "/skip":
        await state.update_data(button_text=None, button_url=None)
        await message.answer("Выберите аудиторию:", reply_markup=admin_mailing_audience_kb())
        await state.set_state(None)
    else:
        await state.update_data(button_text=message.text)
        await message.answer("Введите URL для кнопки:")
        await state.set_state(AdminStates.waiting_for_mailing_button_url)


@router.message(AdminStates.waiting_for_mailing_button_url)
async def process_button_url(message: Message, state: FSMContext) -> None:
    await state.update_data(button_url=message.text)
    await message.answer("Выберите аудиторию:", reply_markup=admin_mailing_audience_kb())
    await state.set_state(None)


@router.callback_query(F.data.startswith("admin:mail:aud:"))
async def cb_mailing_audience(call: CallbackQuery, state: FSMContext, session: AsyncSession, bot: Bot) -> None:
    audience = call.data.split(":")[3]
    data = await state.get_data()
    await call.message.edit_text("⏳ Начинаю рассылку...")
    await call.answer()

    stats = await send_mailing(
        session, bot,
        text=data.get("mail_text", ""),
        audience=audience,
        photo_file_id=data.get("photo_file_id"),
        button_text=data.get("button_text"),
        button_url=data.get("button_url"),
    )
    await call.message.answer(
        f"✅ Рассылка завершена.\n"
        f"Отправлено: {stats['sent']}\n"
        f"Заблокировали: {stats['blocked']}\n"
        f"Ошибок: {stats['failed']}",
        reply_markup=admin_menu_kb()
    )
    await state.clear()


@router.callback_query(F.data == "admin:cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu_kb())
    await call.answer()