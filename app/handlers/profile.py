"""
Профиль пользователя: просмотр, редактирование (регион, часовой пояс,
рыба, способы ловли, опыт), детальные уведомления, тарифы, платежи, удаление.
"""
from __future__ import annotations

import json
import logging

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import PlanType, TEXTS, calc_6m_discount
from app.keyboards.profile import (
    back_to_profile_kb,
    delete_confirm_kb,
    experience_kb,
    fish_kb,
    methods_kb,
    notifications_kb,
    notify_time_kb,
    payments_back_kb,
    profile_kb,
    tariffs_kb,
    timezone_kb,
)
from app.services.user_service import (
    add_favorite_fish,
    add_preferred_method,
    delete_all_user_data,
    get_payments,
    get_profile,
    get_subscription,
    get_user,
    remove_favorite_fish,
    remove_preferred_method,
    set_experience,
    set_fishing_reminder_time,
    set_region,
    set_weather_notify_time,
    toggle_fishing_reminders,
    toggle_notifications,
    toggle_weather_notifications,
)


logger = logging.getLogger(__name__)
router = Router(name="profile")


class ProfileStates(StatesGroup):
    waiting_region = State()


def _tz_label(tz_id: str | None) -> str:
    from app.constants import TIMEZONES
    if not tz_id:
        return "не указан"
    for tid, label in TIMEZONES:
        if tid == tz_id:
            return label
    return tz_id


def _json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(x) for x in data]
    except Exception:
        pass
    return []


def _format_profile(user, profile, subscription) -> str:
    region = profile.region if profile and profile.region else "не указан"
    exp_map = {"novice": "Новичок", "amateur": "Любитель", "pro": "Опытный"}
    exp = exp_map.get(profile.experience_level, "не указан") if profile else "не указан"
    notif = "вкл" if (profile and profile.notifications_enabled) else "выкл"
    tz = _tz_label(profile.timezone if profile else None)
    fish = _json_list(profile.favorite_fish if profile else None)
    methods = _json_list(profile.preferred_methods if profile else None)

    fish_str = ", ".join(fish) if fish else "не указаны"
    methods_str = ", ".join(methods) if methods else "не указаны"

    plan = subscription.plan.value if subscription else "free"
    plan_label = "PRO" if plan.startswith("pro") else "FREE"
    expires = "—"
    if subscription and subscription.expires_at:
        expires = subscription.expires_at.strftime("%d.%m.%Y")
    elif subscription and plan.startswith("pro"):
        expires = "бессрочно"

    bonus_line = ""
    if plan == PlanType.FREE.value:
        bonus_line = "\n🎁 При первой покупке PRO — 14 дней в подарок"

    return (
        f"{TEXTS['profile_title']}\n\n"
        f"🆔 Telegram ID: <code>{user.telegram_id}</code>\n"
        f"👤 Имя: {user.first_name or '—'}\n"
        f"📅 Регистрация: {user.created_at.strftime('%d.%m.%Y')}\n"
        f"📍 Регион: {region}\n"
        f"🌍 Часовой пояс: {tz}\n"
        f"🐟 Любимые рыбы: {fish_str}\n"
        f"🎣 Способы ловли: {methods_str}\n"
        f"📊 Опыт: {exp}\n"
        f"🔔 Уведомления: {notif}\n\n"
        f"⭐ Тариф: <b>{plan_label}</b>\n"
        f"📆 Действует до: {expires}"
        f"{bonus_line}"
    )


async def _safe_edit(call: CallbackQuery, text: str, reply_markup=None) -> None:
    try:
        await call.message.edit_text(text, reply_markup=reply_markup)
    except Exception:
        pass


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
    await _safe_edit(call, _format_profile(user, profile, subscription), profile_kb())
    await call.answer()


# ---------- Детальные уведомления ----------
@router.callback_query(F.data == "profile:notif:menu")
async def cb_notif_menu(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    profile = await get_profile(session, user.id)
    if not profile:
        await call.answer("Профиль не найден", show_alert=True); return

    text = (
        "🔔 <b>Настройки уведомлений</b>\n\n"
        "Здесь вы можете включать и отключать отдельные типы уведомлений "
        "и выбирать время их отправки.\n\n"
        f"🌤 Погода: {'вкл' if profile.weather_notifications_enabled else 'выкл'} "
        f"(в {profile.weather_notify_time})\n"
        f"📔 Напоминания о рыбалке: {'вкл' if profile.fishing_reminders_enabled else 'выкл'} "
        f"(в {profile.fishing_reminder_time})\n"
        "⏳ Окончание подписки: всегда вкл"
    )
    await _safe_edit(call, text, notifications_kb(profile))
    await call.answer()


@router.callback_query(F.data == "profile:notif:weather_toggle")
async def cb_notif_weather_toggle(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    new_val = await toggle_weather_notifications(session, user.id)
    await call.answer("🌤 Погода: вкл" if new_val else "🌤 Погода: выкл")
    profile = await get_profile(session, user.id)
    await cb_notif_menu(call, session)


@router.callback_query(F.data == "profile:notif:weather_time")
async def cb_notif_weather_time(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    profile = await get_profile(session, user.id)
    await _safe_edit(
        call,
        "🌤 Выберите время отправки прогноза погоды:",
        notify_time_kb("weather", profile.weather_notify_time),
    )
    await call.answer()


@router.callback_query(F.data.startswith("profile:notif:weather_time:"))
async def cb_notif_weather_time_set(call: CallbackQuery, session: AsyncSession) -> None:
    time_str = call.data.split(":")[-1]
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    await set_weather_notify_time(session, user.id, time_str)
    await call.answer(f"Время погоды: {time_str}")
    await cb_notif_menu(call, session)


@router.callback_query(F.data == "profile:notif:fishing_toggle")
async def cb_notif_fishing_toggle(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    new_val = await toggle_fishing_reminders(session, user.id)
    await call.answer("📔 Рыбалка: вкл" if new_val else "📔 Рыбалка: выкл")
    await cb_notif_menu(call, session)


@router.callback_query(F.data == "profile:notif:fishing_time")
async def cb_notif_fishing_time(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    profile = await get_profile(session, user.id)
    await _safe_edit(
        call,
        "📔 Выберите время напоминаний о рыбалке:",
        notify_time_kb("fishing", profile.fishing_reminder_time),
    )
    await call.answer()


@router.callback_query(F.data.startswith("profile:notif:fishing_time:"))
async def cb_notif_fishing_time_set(call: CallbackQuery, session: AsyncSession) -> None:
    time_str = call.data.split(":")[-1]
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    await set_fishing_reminder_time(session, user.id, time_str)
    await call.answer(f"Время рыбалки: {time_str}")
    await cb_notif_menu(call, session)


@router.callback_query(F.data == "profile:notif:sub_info")
async def cb_notif_sub_info(call: CallbackQuery) -> None:
    await call.answer("Уведомления об окончании подписки включены всегда", show_alert=True)


# ---------- Регион ----------
@router.callback_query(F.data == "profile:edit_region")
async def cb_edit_region(call: CallbackQuery, state: FSMContext) -> None:
    await _safe_edit(
        call,
        "📍 Введите ваш регион или основной водоём (например: «Санкт-Петербург», «Подмосковье»):",
        back_to_profile_kb(),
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
    await _safe_edit(call, "🌍 Выберите ваш часовой пояс:", timezone_kb())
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
    await _safe_edit(call, _format_profile(user, profile, subscription), profile_kb())


# ---------- Опыт ----------
@router.callback_query(F.data == "profile:edit_experience")
async def cb_edit_experience(call: CallbackQuery) -> None:
    await _safe_edit(call, "📊 Выберите ваш уровень опыта:", experience_kb())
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
    await _safe_edit(call, _format_profile(user, profile, subscription), profile_kb())


# ---------- Любимые рыбы ----------
@router.callback_query(F.data == "profile:edit_fish")
async def cb_edit_fish(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    profile = await get_profile(session, user.id)
    selected = _json_list(profile.favorite_fish if profile else None)
    await _safe_edit(
        call,
        "🐟 <b>Любимые рыбы</b>\nОтметьте виды (нажмите для переключения):",
        fish_kb(selected),
    )
    await call.answer()


@router.callback_query(F.data.startswith("profile:fish:"))
async def cb_toggle_fish(call: CallbackQuery, session: AsyncSession) -> None:
    fish = call.data.split(":", 2)[2]
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    profile = await get_profile(session, user.id)
    current = _json_list(profile.favorite_fish if profile else None)
    if fish in current:
        current = await remove_favorite_fish(session, user.id, fish)
    else:
        current = await add_favorite_fish(session, user.id, fish)
    await call.answer()
    await _safe_edit(
        call,
        "🐟 <b>Любимые рыбы</b>\nОтметьте виды (нажмите для переключения):",
        fish_kb(current),
    )


# ---------- Способы ловли ----------
@router.callback_query(F.data == "profile:edit_methods")
async def cb_edit_methods(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    profile = await get_profile(session, user.id)
    selected = _json_list(profile.preferred_methods if profile else None)
    await _safe_edit(
        call,
        "🎣 <b>Способы ловли</b>\nОтметьте предпочитаемые:",
        methods_kb(selected),
    )
    await call.answer()


@router.callback_query(F.data.startswith("profile:method:"))
async def cb_toggle_method(call: CallbackQuery, session: AsyncSession) -> None:
    method = call.data.split(":", 2)[2]
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    profile = await get_profile(session, user.id)
    current = _json_list(profile.preferred_methods if profile else None)
    if method in current:
        current = await remove_preferred_method(session, user.id, method)
    else:
        current = await add_preferred_method(session, user.id, method)
    await call.answer()
    await _safe_edit(
        call,
        "🎣 <b>Способы ловли</b>\nОтметьте предпочитаемые:",
        methods_kb(current),
    )


# ---------- Тарифы ----------
@router.callback_query(F.data == "profile:tariff")
async def cb_tariff(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    sub = await get_subscription(session, user.id)
    plan = sub.plan.value if sub else "free"
    plan_label = "PRO" if plan.startswith("pro") else "FREE"
    expires = "—"
    if sub and sub.expires_at:
        expires = sub.expires_at.strftime("%d.%m.%Y")
    elif sub and plan.startswith("pro"):
        expires = "бессрочно"

    save, pct = calc_6m_discount()

    text = (
        f"⭐ <b>Ваш тариф: {plan_label}</b>\n"
        f"📆 Действует до: {expires}\n\n"
        f"<b>FREE (0 ₽):</b>\n"
        f"• 2 AI-запроса в день\n"
        f"• 1 прогноз в день\n"
        f"• 1 фотоанализ в день\n\n"
        f"<b>PRO 30 дней — 499 ₽:</b>\n"
        f"• 30 AI-запросов в день\n"
        f"• 10 прогнозов в день\n"
        f"• 10 фотоанализов в день\n"
        f"• Расширенные рекомендации\n"
        f"🎁 <b>При первой покупке +14 дней в подарок</b> (итого 44 дня)\n\n"
        f"<b>PRO 180 дней — 2500 ₽:</b>\n"
        f"• Всё из PRO 30 дней\n"
        f"• Выгода <b>{save} ₽ (≈{pct}%)</b> относительно 6 месяцев по 499 ₽\n"
        f"🎁 <b>При первой покупке +30 дней в подарок</b> (итого 210 дней)\n\n"
        f"<i>Оплата через ЮKassa будет доступна в ближайшем обновлении.</i>"
    )
    await _safe_edit(call, text, tariffs_kb())
    await call.answer()


@router.callback_query(F.data == "tariff:pro_info")
async def cb_tariff_pro_info(call: CallbackQuery) -> None:
    await call.answer(
        "PRO включает 30 AI-запросов в день, 10 прогнозов и 10 фотоанализов. "
        "При первой покупке — бонусные дни.",
        show_alert=True,
    )


@router.callback_query(F.data == "tariff:buy_30d")
async def cb_tariff_buy_30d(call: CallbackQuery) -> None:
    await call.answer(
        "Оплата PRO 30 дней через ЮKassa появится в ближайшем обновлении",
        show_alert=True,
    )


@router.callback_query(F.data == "tariff:buy_180d")
async def cb_tariff_buy_180d(call: CallbackQuery) -> None:
    await call.answer(
        "Оплата PRO 180 дней через ЮKassa появится в ближайшем обновлении",
        show_alert=True,
    )


@router.callback_query(F.data == "tariff:buy_pro")
async def cb_tariff_buy_legacy(call: CallbackQuery) -> None:
    await call.answer(
        "Оплата PRO появится в ближайшем обновлении",
        show_alert=True,
    )


# ---------- История платежей ----------
@router.callback_query(F.data == "profile:payments")
async def cb_payments(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if not user:
        await call.answer("Нажмите /start", show_alert=True); return
    payments = await get_payments(session, user.id, limit=20)
    if not payments:
        text = "💳 <b>История платежей</b>\n\nПлатежей пока нет."
    else:
        lines = ["💳 <b>История платежей</b>\n"]
        for p in payments:
            ts = p.created_at.strftime("%d.%m.%Y %H:%M")
            lines.append(
                f"• {ts} — {p.amount} {p.currency} — {p.status.value} ({p.provider.value})"
            )
        text = "\n".join(lines)
    await _safe_edit(call, text[:4000], payments_back_kb())
    await call.answer()


# ---------- Удаление данных ----------
@router.callback_query(F.data == "profile:delete_all")
async def cb_delete_all(call: CallbackQuery) -> None:
    await _safe_edit(call, TEXTS["profile_delete_confirm"], delete_confirm_kb())
    await call.answer()


@router.callback_query(F.data == "profile:delete_cancel")
async def cb_delete_cancel(call: CallbackQuery, session: AsyncSession) -> None:
    user = await get_user(session, call.from_user.id)
    if user:
        profile = await get_profile(session, user.id)
        subscription = await get_subscription(session, user.id)
        await _safe_edit(call, _format_profile(user, profile, subscription), profile_kb())
    else:
        await _safe_edit(call, "Удаление отменено.")
    await call.answer()


@router.callback_query(F.data == "profile:delete_confirm")
async def cb_delete_confirm(call: CallbackQuery, session: AsyncSession) -> None:
    stats = await delete_all_user_data(session, call.from_user.id)
    logger.info("User %s deleted all data: %s", call.from_user.id, stats)
    await _safe_edit(call, TEXTS["profile_delete_done"], None)
    await call.answer("Данные удалены")