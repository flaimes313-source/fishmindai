"""
Профиль пользователя: просмотр, настройки, удаление всех данных.
"""
from __future__ import annotations

import json
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import PlanType, TEXTS
from app.keyboards.profile import delete_confirm_kb, profile_kb
from app.services.user_service import (
    delete_all_user_data,
    get_profile,
    get_subscription,
    get_user,
    toggle_notifications,
)


logger = logging.getLogger(__name__)
router = Router(name="profile")


def _format_profile(user, profile, subscription) -> str:
    region = profile.region if profile and profile.region else "не указан"
    exp_map = {"novice": "Новичок", "amateur": "Любитель", "pro": "Опытный"}
    exp = exp_map.get(profile.experience_level, "не указан") if profile else "не указан"
    notif = "вкл" if (profile and profile.notifications_enabled) else "выкл"

    plan = subscription.plan.value if subscription else "free"
    plan_label = "PRO" if plan == PlanType.PRO.value else "FREE"
    expires = subscription.expires_at.strftime("%d.%m.%Y") if (subscription and subscription.expires_at) else "—"

    return (
        f"{TEXTS['profile_title']}\n\n"
        f"🆔 Telegram ID: <code>{user.telegram_id}</code>\n"
        f"👤 Имя: {user.first_name or '—'}\n"
        f"📅 Регистрация: {user.created_at.strftime('%d.%m.%Y')}\n"
        f"📍 Регион: {region}\n"
        f"📊 Опыт: {exp}\n"
        f"🔔 Уведомления: {notif}\n\n"
        f"⭐ Тариф: <b>{plan_label}</b>\n"
        f"📆 Действует до: {expires}"
    )


async def show_profile(message: Message, session: AsyncSession | None = None) -> None:
    """Показ профиля (вызывается и из меню, и по /profile)."""
    # Если session не передана — берём из middleware data
    if session is None:
        # middleware кладёт сессию в data; но здесь мы в обычном хендлере,
        # поэтому вызываем из message с session из data через хендлер ниже.
        # Эта ветка используется только если вызвать напрямую.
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


@router.callback_query(F.data == "profile:toggle_notifications")
async def cb_toggle_notifications(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if user is None:
        await call.answer("Пользователь не найден", show_alert=True)
        return
    new_value = await toggle_notifications(session, user.id)
    await call.answer(f"Уведомления: {'вкл' if new_value else 'выкл'}")
    # Обновим профиль
    profile = await get_profile(session, user.id)
    subscription = await get_subscription(session, user.id)
    try:
        await call.message.edit_text(
            _format_profile(user, profile, subscription),
            reply_markup=profile_kb(),
        )
    except Exception:
        pass


@router.callback_query(F.data == "profile:delete_all")
async def cb_delete_all(call: CallbackQuery) -> None:
    await call.message.edit_text(
        TEXTS["profile_delete_confirm"],
        reply_markup=delete_confirm_kb(),
    )
    await call.answer()


@router.callback_query(F.data == "profile:delete_cancel")
async def cb_delete_cancel(call: CallbackQuery) -> None:
    await call.message.edit_text("Удаление отменено.")
    await call.answer()


@router.callback_query(F.data == "profile:delete_confirm")
async def cb_delete_confirm(call: CallbackQuery, session: AsyncSession) -> None:
    stats = await delete_all_user_data(session, call.from_user.id)
    logger.info("User %s deleted all data: %s", call.from_user.id, stats)
    await call.message.edit_text(TEXTS["profile_delete_done"], reply_markup=None)
    await call.answer("Данные удалены")


@router.callback_query(F.data.startswith("profile:edit_"))
async def cb_edit_placeholder(call: CallbackQuery) -> None:
    await call.answer("Редактирование появится в следующем обновлении", show_alert=True)