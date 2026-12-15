"""
Админ-панель: PRO, пользователи, статистика (с ценой и срезами неделя/месяц),
реклама (вкл/выкл/удалить), рассылка, настройки-заглушка.
"""
from __future__ import annotations

import logging
from zoneinfo import ZoneInfo

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.filters.admin_filter import IsAdminFilter
from app.keyboards.admin import (
    admin_ad_delete_confirm_kb,
    admin_ad_detail_kb,
    admin_ads_menu_kb,
    admin_cancel_kb,
    admin_mailing_audience_kb,
    admin_mailing_type_kb,
    admin_menu_kb,
    admin_user_detail_kb,
    admin_users_list_kb,
    admin_whitelist_kb,
)
from app.services.advertising_service import (
    create_advertiser,
    delete_campaign,
    get_all_advertisers_with_stats,
    get_campaign,
    get_campaign_stats,
    toggle_campaign_status,
)
from app.services.mailing_service import send_mailing
from app.services.user_service import (
    get_all_pro_users,
    get_all_users,
    get_global_stats,
    get_profile,
    get_user_stats,
    grant_pro_by_telegram_id,
    revoke_pro_by_telegram_id,
)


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
    waiting_for_mailing_photo = State()
    waiting_for_mailing_text = State()
    waiting_for_mailing_button_text = State()
    waiting_for_mailing_button_url = State()
    waiting_for_personal_msg_text = State()


def _local_time(dt, tz_name: str | None):
    """Переводит datetime в часовой пояс пользователя (или оставляет UTC)."""
    try:
        if tz_name:
            return dt.astimezone(ZoneInfo(tz_name))
    except Exception:
        pass
    return dt


# ============================================================
# ГЛАВНОЕ МЕНЮ
# ============================================================

@router.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    await message.answer("🛠 <b>Админ-панель</b>", reply_markup=admin_menu_kb())


@router.callback_query(F.data == "admin:close")
async def cb_close(call: CallbackQuery) -> None:
    await call.message.delete()
    await call.answer()


@router.callback_query(F.data == "admin:back")
async def cb_back(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu_kb())
    await call.answer()


@router.callback_query(F.data == "admin:cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text("🛠 <b>Админ-панель</b>", reply_markup=admin_menu_kb())
    await call.answer()


# ============================================================
# ПОЛЬЗОВАТЕЛИ
# ============================================================

@router.callback_query(F.data == "admin:users")
async def cb_users(call: CallbackQuery, session: AsyncSession) -> None:
    users = await get_all_users(session, limit=30)
    if not users:
        await call.message.edit_text(
            "👤 <b>Пользователи</b>\n\nПока никто не запускал бота.",
            reply_markup=admin_menu_kb(),
        )
        await call.answer()
        return
    await call.message.edit_text(
        "👤 <b>Пользователи</b>\nНажмите на пользователя для деталей:",
        reply_markup=admin_users_list_kb(users),
    )
    await call.answer()


@router.callback_query(F.data.startswith("admin:user:"))
async def cb_user_detail(call: CallbackQuery, session: AsyncSession) -> None:
    try:
        telegram_id = int(call.data.split(":")[2])
    except (ValueError, IndexError):
        await call.answer("Некорректный ID", show_alert=True)
        return

    stats = await get_user_stats(session, telegram_id)
    if not stats:
        await call.answer("Пользователь не найден", show_alert=True)
        return

    u = stats["user"]
    profile = await get_profile(session, u.id)
    tz_name = profile.timezone if profile else None
    blocked = "🚫 Заблокировал" if u.is_blocked else "✅ Активен"

    recent_lines = []
    for r in stats["recent"]:
        local_dt = _local_time(r.created_at, tz_name)
        ts = local_dt.strftime("%d.%m %H:%M")
        status = "✅" if r.success else "❌"
        tokens = f"{r.tokens_in or 0}+{r.tokens_out or 0}"
        recent_lines.append(f"{status} {ts} | {r.kind} | токены: {tokens}")

    text = (
        f"👤 <b>{u.first_name or '—'}</b> (@{u.username or '—'})\n"
        f"🆔 <code>{u.telegram_id}</code>\n"
        f"📅 Регистрация: {_local_time(u.created_at, tz_name).strftime('%d.%m.%Y')}\n"
        f"🌍 Часовой пояс: {tz_name or 'UTC'}\n"
        f"Статус: {blocked}\n\n"
        f"📊 <b>Статистика:</b>\n"
        f"• Запросов: {stats['total_requests']} (успешных: {stats['success_requests']})\n"
        f"• Токены: {stats['tokens_in']} in + {stats['tokens_out']} out = <b>{stats['total_tokens']}</b>\n"
        f"• Стоимость: <b>{stats['cost_rub']} ₽</b>\n\n"
        f"📝 <b>Последние запросы (время в TZ пользователя):</b>\n"
        + ("\n".join(recent_lines) if recent_lines else "—")
    )
    try:
        await call.message.edit_text(text, reply_markup=admin_user_detail_kb(telegram_id))
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data.startswith("admin:msg:"))
async def cb_personal_msg(call: CallbackQuery, state: FSMContext) -> None:
    tg_id = int(call.data.split(":")[2])
    await call.message.edit_text(
        f"Введите сообщение для пользователя <code>{tg_id}</code>:",
        reply_markup=admin_cancel_kb(),
    )
    await state.update_data(target_user_id=tg_id)
    await state.set_state(AdminStates.waiting_for_personal_msg_text)
    await call.answer()


@router.message(AdminStates.waiting_for_personal_msg_text)
async def process_personal_msg(message: Message, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    tg_id = data.get("target_user_id")
    try:
        await bot.send_message(tg_id, f"✉️ <b>Сообщение от администратора:</b>\n\n{message.text}")
        await message.answer("✅ Отправлено.", reply_markup=admin_menu_kb())
    except Exception as e:
        logger.exception("Personal message error")
        await message.answer(f"❌ Ошибка: {e}", reply_markup=admin_menu_kb())
    await state.clear()


# ============================================================
# СТАТИСТИКА
# ============================================================

@router.callback_query(F.data == "admin:stats")
async def cb_stats(call: CallbackQuery, session: AsyncSession) -> None:
    stats = await get_global_stats(session)
    text = (
        f"📊 <b>Общая статистика</b>\n\n"
        f"Пользователей: <b>{stats['total_users']}</b>\n"
        f"Активных PRO: <b>{stats['total_pro']}</b>\n\n"
        f"<b>Всего:</b>\n"
        f"• Запросов: <b>{stats['total_requests']}</b>\n"
        f"• Токенов: <b>{stats['total_tokens']}</b>\n"
        f"• Стоимость: <b>{stats['total_cost_rub']} ₽</b>\n\n"
        f"<b>Сегодня:</b>\n"
        f"• Запросов: <b>{stats['today_requests']}</b>\n\n"
        f"<b>За 7 дней:</b>\n"
        f"• Запросов: <b>{stats['week_requests']}</b>\n"
        f"• Токенов: <b>{stats['week_tokens']}</b>\n"
        f"• Стоимость: <b>{stats['week_cost_rub']} ₽</b>\n\n"
        f"<b>За 30 дней:</b>\n"
        f"• Запросов: <b>{stats['month_requests']}</b>\n"
        f"• Токенов: <b>{stats['month_tokens']}</b>\n"
        f"• Стоимость: <b>{stats['month_cost_rub']} ₽</b>"
    )
    try:
        await call.message.edit_text(text, reply_markup=admin_menu_kb())
    except Exception:
        pass
    await call.answer()


# ============================================================
# БЕЛЫЙ СПИСОК PRO
# ============================================================

@router.callback_query(F.data == "admin:whitelist")
async def cb_whitelist(call: CallbackQuery, session: AsyncSession) -> None:
    pro_users = await get_all_pro_users(session)
    text = "👥 <b>Белый список (PRO)</b>\n\n"
    if pro_users:
        text += "<b>Текущие PRO:</b>\n"
        for u in pro_users[:15]:
            text += f"• <code>{u.telegram_id}</code> — {u.first_name or u.username or '—'}\n"
        if len(pro_users) > 15:
            text += f"...и ещё {len(pro_users) - 15}\n"
    else:
        text += "Нет активных PRO.\n"
    await call.message.edit_text(text, reply_markup=admin_whitelist_kb())
    await call.answer()


@router.callback_query(F.data == "admin:add_pro")
async def cb_add_pro(call: CallbackQuery, state: FSMContext) -> None:
    await call.message.edit_text(
        "Отправьте Telegram ID для выдачи PRO (бессрочно):",
        reply_markup=admin_cancel_kb(),
    )
    await state.set_state(AdminStates.waiting_for_add_id)
    await call.answer()


@router.message(AdminStates.waiting_for_add_id)
async def process_add_id(message: Message, state: FSMContext, session: AsyncSession) -> None:
    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer("Ошибка: ID должен состоять только из цифр.")
        return
    success = await grant_pro_by_telegram_id(session, int(text))
    if success:
        await message.answer(
            f"✅ PRO выдан навсегда для ID <code>{text}</code>.",
            reply_markup=admin_menu_kb(),
        )
    else:
        await message.answer(
            f"❌ Пользователь с ID <code>{text}</code> не найден (нажмите /start).",
            reply_markup=admin_menu_kb(),
        )
    await state.clear()


@router.callback_query(F.data == "admin:revoke_pro")
async def cb_revoke_pro(call: CallbackQuery, state: FSMContext) -> None:
    await call.message.edit_text(
        "Отправьте Telegram ID для снятия PRO:",
        reply_markup=admin_cancel_kb(),
    )
    await state.set_state(AdminStates.waiting_for_remove_id)
    await call.answer()


@router.message(AdminStates.waiting_for_remove_id)
async def process_remove_id(message: Message, state: FSMContext, session: AsyncSession) -> None:
    text = (message.text or "").strip()
    if not text.isdigit():
        await message.answer("Ошибка: ID должен состоять только из цифр.")
        return
    success = await revoke_pro_by_telegram_id(session, int(text))
    if success:
        await message.answer(
            f"✅ PRO снят для ID <code>{text}</code>.",
            reply_markup=admin_menu_kb(),
        )
    else:
        await message.answer(
            f"❌ Пользователь с ID <code>{text}</code> не найден или у него нет PRO.",
            reply_markup=admin_menu_kb(),
        )
    await state.clear()


# ============================================================
# РЕКЛАМА
# ============================================================

@router.callback_query(F.data == "admin:ads")
async def cb_ads(call: CallbackQuery, session: AsyncSession) -> None:
    advertisers = await get_all_advertisers_with_stats(session)
    if not advertisers:
        text = "📢 <b>Реклама</b>\n\nПока нет добавленных рекламодателей."
    else:
        text = "📢 <b>Реклама</b>\n\nНажмите на рекламодателя для статистики:"
    try:
        await call.message.edit_text(text, reply_markup=admin_ads_menu_kb(advertisers))
    except Exception:
        await call.message.edit_reply_markup(reply_markup=admin_ads_menu_kb(advertisers))
    await call.answer()


@router.callback_query(
    F.data.startswith("admin:ad:")
    & ~F.data.contains("toggle")
    & ~F.data.contains("delete")
)
async def cb_ad_detail(call: CallbackQuery, session: AsyncSession) -> None:
    parts = call.data.split(":")
    try:
        campaign_id = int(parts[2])
    except (ValueError, IndexError):
        await call.answer("Некорректный ID", show_alert=True)
        return

    stats = await get_campaign_stats(session, campaign_id)
    camp = await get_campaign(session, campaign_id)
    if camp is None:
        await call.answer("Кампания не найдена", show_alert=True)
        return
    is_active = camp.is_active
    status_text = "🟢 Активна" if is_active else "🔴 На паузе"

    text = (
        f"📢 <b>Кампания #{campaign_id}</b>\n\n"
        f"Статус: {status_text}\n"
        f"Всего кликов: <b>{stats['total_clicks']}</b>\n"
        f"Сегодня: <b>{stats['today_clicks']}</b>\n\n"
        f"<i>Данные обновлены</i>"
    )
    try:
        await call.message.edit_text(text, reply_markup=admin_ad_detail_kb(campaign_id, is_active))
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data.startswith("admin:ad:toggle:"))
async def cb_ad_toggle(call: CallbackQuery, session: AsyncSession) -> None:
    try:
        campaign_id = int(call.data.split(":")[3])
    except (ValueError, IndexError):
        await call.answer("Ошибка", show_alert=True)
        return
    new_status = await toggle_campaign_status(session, campaign_id)
    await call.answer("Включено ✅" if new_status else "Выключено ⏸")
    camp = await get_campaign(session, campaign_id)
    stats = await get_campaign_stats(session, campaign_id)
    if camp:
        status_text = "🟢 Активна" if camp.is_active else "🔴 На паузе"
        text = (
            f"📢 <b>Кампания #{campaign_id}</b>\n\n"
            f"Статус: {status_text}\n"
            f"Всего кликов: <b>{stats['total_clicks']}</b>\n"
            f"Сегодня: <b>{stats['today_clicks']}</b>\n\n"
            f"<i>Данные обновлены</i>"
        )
        try:
            await call.message.edit_text(
                text, reply_markup=admin_ad_detail_kb(campaign_id, camp.is_active)
            )
        except Exception:
            pass


@router.callback_query(F.data.startswith("admin:ad:delete:"))
async def cb_ad_delete_confirm(call: CallbackQuery) -> None:
    try:
        campaign_id = int(call.data.split(":")[3])
    except (ValueError, IndexError):
        await call.answer("Ошибка", show_alert=True)
        return
    try:
        await call.message.edit_text(
            f"⚠️ <b>Вы уверены, что хотите удалить кампанию #{campaign_id}?</b>\n\n"
            "Это действие необратимо. Статистика кликов будет потеряна.",
            reply_markup=admin_ad_delete_confirm_kb(campaign_id),
        )
    except Exception:
        pass
    await call.answer()


@router.callback_query(F.data.startswith("admin:ad:delete_confirm:"))
async def cb_ad_delete(call: CallbackQuery, session: AsyncSession) -> None:
    try:
        campaign_id = int(call.data.split(":")[3])
    except (ValueError, IndexError):
        await call.answer("Ошибка", show_alert=True)
        return
    success = await delete_campaign(session, campaign_id)
    if success:
        await call.answer("Удалено")
        advertisers = await get_all_advertisers_with_stats(session)
        text = (
            "📢 <b>Реклама</b>\n\nНажмите на рекламодателя для статистики:"
            if advertisers else "📢 <b>Реклама</b>\n\nПока нет добавленных рекламодателей."
        )
        try:
            await call.message.edit_text(text, reply_markup=admin_ads_menu_kb(advertisers))
        except Exception:
            pass
    else:
        await call.answer("Кампания не найдена", show_alert=True)


@router.callback_query(F.data == "admin:ads:add")
async def cb_ads_add(call: CallbackQuery, state: FSMContext) -> None:
    await call.message.edit_text(
        "Введите название магазина (рекламодателя):",
        reply_markup=admin_cancel_kb(),
    )
    await state.set_state(AdminStates.waiting_for_ad_name)
    await call.answer()


@router.message(AdminStates.waiting_for_ad_name)
async def process_ad_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not name:
        await message.answer("Название не может быть пустым. Введите снова:")
        return
    await state.update_data(ad_name=name)
    await message.answer("Введите ссылку (URL) на магазин:")
    await state.set_state(AdminStates.waiting_for_ad_url)


@router.message(AdminStates.waiting_for_ad_url)
async def process_ad_url(message: Message, state: FSMContext) -> None:
    url = (message.text or "").strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        await message.answer("Ссылка должна начинаться с http:// или https://. Введите снова:")
        return
    await state.update_data(ad_url=url)
    await message.answer("Введите ключевые слова через запятую (например: спиннинг, катушка):")
    await state.set_state(AdminStates.waiting_for_ad_keywords)


@router.message(AdminStates.waiting_for_ad_keywords)
async def process_ad_keywords(message: Message, state: FSMContext, session: AsyncSession) -> None:
    raw = (message.text or "").strip()
    keywords = [k.strip() for k in raw.split(",") if k.strip()]
    if not keywords:
        await message.answer("Нужно хотя бы одно ключевое слово. Введите снова:")
        return

    data = await state.get_data()
    try:
        await create_advertiser(
            session,
            name=data["ad_name"],
            url=data["ad_url"],
            keywords=keywords,
        )
        await message.answer(
            f"✅ Рекламодатель «{data['ad_name']}» добавлен.\n"
            f"Ключевые слова: {', '.join(keywords)}",
            reply_markup=admin_menu_kb(),
        )
    except Exception as e:
        logger.exception("create_advertiser error")
        await message.answer(f"❌ Ошибка: {e}", reply_markup=admin_menu_kb())
    await state.clear()


# ============================================================
# РАССЫЛКА
# ============================================================

@router.callback_query(F.data == "admin:mailing")
async def cb_mailing(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.message.edit_text(
        "📨 <b>Массовая рассылка</b>\n\nВыберите тип:",
        reply_markup=admin_mailing_type_kb(),
    )
    await call.answer()


@router.callback_query(F.data.startswith("admin:mail:type:"))
async def cb_mailing_type(call: CallbackQuery, state: FSMContext) -> None:
    mail_type = call.data.split(":")[3]
    await state.update_data(mail_type=mail_type)
    if mail_type == "photo":
        await call.message.edit_text("Отправьте фото для рассылки:", reply_markup=admin_cancel_kb())
        await state.set_state(AdminStates.waiting_for_mailing_photo)
    else:
        await call.message.edit_text("Введите текст рассылки:", reply_markup=admin_cancel_kb())
        await state.set_state(AdminStates.waiting_for_mailing_text)
    await call.answer()


@router.message(AdminStates.waiting_for_mailing_photo, F.photo)
async def process_mailing_photo(message: Message, state: FSMContext) -> None:
    await state.update_data(photo_file_id=message.photo[-1].file_id)
    await message.answer("Фото получено. Введите подпись (текст под фото):", reply_markup=admin_cancel_kb())
    await state.set_state(AdminStates.waiting_for_mailing_text)


@router.message(AdminStates.waiting_for_mailing_photo)
async def process_mailing_photo_invalid(message: Message) -> None:
    await message.answer("Пожалуйста, отправьте именно фото.")


@router.message(AdminStates.waiting_for_mailing_text)
async def process_mailing_text(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if not text:
        await message.answer("Текст не может быть пустым. Введите снова:")
        return
    await state.update_data(mail_text=text)
    await message.answer(
        "Добавить кнопку-ссылку? Введите текст кнопки (или /skip, чтобы пропустить):",
        reply_markup=admin_cancel_kb(),
    )
    await state.set_state(AdminStates.waiting_for_mailing_button_text)


@router.message(AdminStates.waiting_for_mailing_button_text)
async def process_mailing_button_text(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    if raw == "/skip":
        await state.update_data(button_text=None, button_url=None)
        await message.answer("Выберите аудиторию для рассылки:", reply_markup=admin_mailing_audience_kb())
        await state.set_state(None)
        return
    if not raw:
        await message.answer("Текст кнопки не может быть пустым. Введите снова или /skip:")
        return
    await state.update_data(button_text=raw)
    await message.answer("Введите URL для кнопки (http:// или https://):")
    await state.set_state(AdminStates.waiting_for_mailing_button_url)


@router.message(AdminStates.waiting_for_mailing_button_url)
async def process_mailing_button_url(message: Message, state: FSMContext) -> None:
    url = (message.text or "").strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        await message.answer("URL должен начинаться с http:// или https://. Введите снова:")
        return
    await state.update_data(button_url=url)
    await message.answer("Выберите аудиторию для рассылки:", reply_markup=admin_mailing_audience_kb())
    await state.set_state(None)


@router.callback_query(F.data.startswith("admin:mail:aud:"))
async def cb_mailing_audience(
    call: CallbackQuery, state: FSMContext, session: AsyncSession, bot: Bot
) -> None:
    audience = call.data.split(":")[3]
    data = await state.get_data()
    text = data.get("mail_text", "")
    photo_file_id = data.get("photo_file_id")
    button_text = data.get("button_text")
    button_url = data.get("button_url")

    if not text:
        await call.answer("Нет текста для рассылки", show_alert=True)
        return

    await call.message.edit_text("⏳ Начинаю рассылку...")
    await call.answer()

    try:
        stats = await send_mailing(
            session=session,
            bot=bot,
            text=text,
            audience=audience,
            photo_file_id=photo_file_id,
            button_text=button_text,
            button_url=button_url,
        )
        summary = (
            f"✅ Рассылка завершена.\n\n"
            f"Отправлено: <b>{stats['sent']}</b>\n"
            f"Заблокировали бота: <b>{stats['blocked']}</b>\n"
            f"Ошибок: <b>{stats['failed']}</b>"
        )
    except Exception as e:
        logger.exception("Mailing error")
        summary = f"❌ Ошибка рассылки: {e}"

    await call.message.answer(summary, reply_markup=admin_menu_kb())
    await state.clear()


# ============================================================
# НАСТРОЙКИ (заглушка)
# ============================================================

@router.callback_query(F.data == "admin:settings")
async def cb_settings(call: CallbackQuery) -> None:
    await call.message.edit_text(
        "⚙️ <b>Настройки</b>\n\n"
        "Редактирование промптов и текстов появится в следующем обновлении.\n"
        "Сейчас настройки задаются через переменные окружения (.env / BotHost).",
        reply_markup=admin_menu_kb(),
    )
    await call.answer()