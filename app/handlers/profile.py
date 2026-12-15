"""
Профиль пользователя: просмотр, редактирование (регион, часовой пояс,
рыба, способы ловли, опыт, уведомления), удаление данных.
"""
from __future__ import annotations

import json
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import DEFAULT_TIMEZONE, PlanType, TEXTS
from app.keyboards.profile import (
    back_to_profile_kb,
    delete_confirm_kb,
    experience_kb,
    profile_kb,
    timezone_kb,
)
from app.services.user_service import (
    delete_all_user_data,
    get_profile,
    get_subscription,
    get_user,
    set_experience,
    set_region,
    toggle_notifications,
)


logger = logging.getLogger(__name__)
router = Router(name="profile")


class ProfileStates(StatesGroup):
    waiting_region = State()
    waiting_fish = State()
    waiting_methods = State()


def _tz_label(tz_id: str | None) -> str:
    from app.constants import TIMEZONES
    if not tz_id:
        return "не указан"
    for tid, label in TIMEZONES:
        if tid == tz_id:
            return label
    return tz_id


def _format_profile(user, profile, subscription) -> str:
    region = profile.region if profile and profile.region else "не указан"
    exp_map = {"novice": "Новичок", "amateur": "Любитель", "pro": "Опытный"}
    exp = exp_map.get(profile.experience_level, "не указан") if profile else "не указан"
    notif = "вкл" if (profile and profile.notifications_enabled) else "выкл"
    tz = _tz_label(profile.timezone if profile else None)

    plan = subscription.plan.value if subscription else "free"
    plan_label = "PRO" if plan == PlanType.PRO.value else "FREE"
    expires = "—"
    if subscription and subscription.expires_at:
        expires = subscription.expires_at.strftime("%d.%m.%Y")
    elif subscription and plan == PlanType.PRO.value:
        expires = "бессрочно"

    return (
        f"{TEXTS['profile_title']}\n\n"
        f"🆔 Telegram ID: <code>{user.telegram_id}</code>\n"
        f"👤 Имя: {user.first_name or '—'}\n"
        f"📅 Регистрация: {user.created_at.strftime('%d.%m.%Y')}\n"
        f"📍 Регион: {region}\n"
        f"🌍 Часовой пояс: {tz}\n"
        f"📊 Опыт: {exp}\n"
        f"🔔 Уведомления: {notif}\n\n"
        f"⭐ Тариф: <b>{plan_label}</b>\n"
        f"📆 Действует до: {expires}"
    )


async def show_profile(message: Message, session: AsyncSession | None = None) -> None:
    if session is None:
        return
    user = await get_user(session, message.from_user.id)
    if user is None:
        await message.answer("Пользователь не найден. Нажмите /start.")
        return
    profile = await get_profile(session, user.id)
    subscription = await get_subscription(session, user.id)
    await message.answer(
        _format_profile(user, profile, subscription),
        reply_markup=profile_kb(),
    )


@router.message(F.text == "/profile")
async def cmd_profile(message: Message, session: AsyncSession) -> None:
    await show_profile(message, session=session)


@router.callback_query(F.data == "profile:back")
async def cb_back(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    profile = await get_profile(session, user.id)
    subscription = await get_subscription(session, user.id)
    try:
        await call.message.edit_text(
            _format_profile(user, profile, subscription),
            reply_markup=profile_kb(),
        )
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data == "profile:toggle_notifications")
async def cb_toggle_notifications(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if user is None:
        await call.answer("Пользователь не найден", show_alert=True); return
    new_value = await toggle_notifications(session, user.id)
    await call.answer(f"Уведомления: {'вкл' if new_value else 'выкл'}")
    profile = await get_profile(session, user.id)
    subscription = await get_subscription(session, user.id)
    try:
        await call.message.edit_text(
            _format_profile(user, profile, subscription),
            reply_markup=profile_kb(),
        )
    except Exception:
        pass


# ---------- Регион ----------
@router.callback_query(F.data == "profile:edit_region")
async def cb_edit_region(call: CallbackQuery, state: FSMContext) -> None:
    await call.message.edit_text(
        "📍 Введите ваш регион или основной водоём (например: «Санкт-Петербург», «Подмосковье»):",
        reply_markup=back_to_profile_kb(),
    )
    await state.set_state(ProfileStates.waiting_region)
    await call.answer()


@router.message(ProfileStates.waiting_region)
async def process_region(message: Message, state: FSMContext, session: AsyncSession) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer("Регион не может быть пустым. Введите снова:")
        return
    user = await get_user(session, message.from_user.id)
    if user:
        await set_region(session, user.id, text[:128])
    await message.answer(f"✅ Регион сохранён: {text}")
    await show_profile(message, session=session)
    await state.clear()


# ---------- Часовой пояс ----------
@router.callback_query(F.data == "profile:edit_timezone")
async def cb_edit_timezone(call: CallbackQuery) -> None:
    await call.message.edit_text(
        "🌍 Выберите ваш часовой пояс:",
        reply_markup=timezone_kb(),
    )
    await call.answer()


@router.callback_query(F.data.startswith("profile:tz:"))
async def cb_set_timezone(call: CallbackQuery, session: AsyncSession) -> None:
    tz_id = call.data.split(":", 2)[2]
    user = await get_user(session, call.from_user.id)
    if user is None:
        await call.answer("Нажмите /start", show_alert=True); return
    profile = await get_profile(session, user.id)
    if profile is None:
        await call.answer("Профиль не найден", show_alert=True); return
    profile.timezone = tz_id
    await session.flush()
    await call.answer(f"Часовой пояс: {_tz_label(tz_id)}")
    subscription = await get_subscription(session, user.id)
    try:
        await call.message.edit_text(
            _format_profile(user, profile, subscription),
            reply_markup=profile_kb(),
        )
    except Exception:
        pass


# ---------- Опыт ----------
@router.callback_query(F.data == "profile:edit_experience")
async def cb_edit_experience(call: CallbackQuery) -> None:
    await call.message.edit_text(
        "📊 Выберите ваш уровень опыта:",
        reply_markup=experience_kb(),
    )
    await call.answer()


@router.callback_query(F.data.startswith("profile:exp:"))
async def cb_set_experience(call: CallbackQuery, session: AsyncSession) -> None:
    level = call.data.split(":")[2]
    user = await get_user(session, call.from_user.id)
    if user is None:
        await call.answer("Нажмите /start", show_alert=True); return
    try:
        await set_experience(session, user.id, level)
    except ValueError:
        await call.answer("Некорректный уровень", show_alert=True); return
    await call.answer("Сохранено")
    profile = await get_profile(session, user.id)
    subscription = await get_subscription(session, user.id)
    try:
        await call.message.edit_text(
            _format_profile(user, profile, subscription),
            reply_markup=profile_kb(),
        )
    except Exception:
        pass


# ---------- Рыба и способы ловли (заглушки-заготовки) ----------
@router.callback_query(F.data == "profile:edit_fish")
async def cb_edit_fish(call: CallbackQuery) -> None:
    await call.answer("Редактирование любимых рыб появится позже", show_alert=True)


@router.callback_query(F.data == "profile:edit_methods")
async def cb_edit_methods(call: CallbackQuery) -> None:
    await call.answer("Редактирование способов ловли появится позже", show_alert=True)


# ---------- Тариф / платежи (заглушки до этапа оплаты) ----------
@router.callback_query(F.data == "profile:tariff")
async def cb_tariff(call: CallbackQuery) -> None:
    await call.answer("Раздел тарифов появится позже", show_alert=True)


@router.callback_query(F.data == "profile:payments")
async def cb_payments(call: CallbackQuery) -> None:
    await call.answer("История платежей появится после подключения оплаты", show_alert=True)


# ---------- Удаление данных ----------
@router.callback_query(F.data == "profile:delete_all")
async def cb_delete_all(call: CallbackQuery) -> None:
    await call.message.edit_text(
        TEXTS["profile_delete_confirm"],
        reply_markup=delete_confirm_kb(),
    )
    await call.answer()


@router.callback_query(F.data == "profile:delete_cancel")
async def cb_delete_cancel(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if user:
        profile = await get_profile(session, user.id)
        subscription = await get_subscription(session, user.id)
        await call.message.edit_text(
            _format_profile(user, profile, subscription),
            reply_markup=profile_kb(),
        )
    else:
        await call.message.edit_text("Удаление отменено.")
    await call.answer()


@router.callback_query(F.data == "profile:delete_confirm")
async def cb_delete_confirm(call: CallbackQuery, session: AsyncSession) -> None:
    stats = await delete_all_user_data(session, call.from_user.id)
    logger.info("User %s deleted all data: %s", call.from_user.id, stats)
    await call.message.edit_text(TEXTS["profile_delete_done"], reply_markup=None)
    await call.answer("Данные удалены")