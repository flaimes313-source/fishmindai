"""
Сервис уведомлений:
- Напоминание о рыбалке (за 1 день до даты из дневника).
- Утренний прогноз погоды (по региону профиля).
- Напоминание о подписке (за 3 дня до окончания PRO).
Учитывает часовой пояс пользователя и флаг notifications_enabled.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import PlanType, SubscriptionStatus
from app.database.engine import db
from app.database.models import FishingSession, Subscription, User, UserProfile
from app.services.weather_service import format_forecast_for_ai, get_weather_for_request


logger = logging.getLogger(__name__)


def _local_now(tz_name: str | None) -> datetime:
    """Возвращает текущее время в часовом поясе пользователя (или UTC)."""
    try:
        from zoneinfo import ZoneInfo
        if tz_name:
            return datetime.now(ZoneInfo(tz_name))
    except Exception:
        pass
    return datetime.now(timezone.utc)


async def _get_users_with_notifications(session: AsyncSession) -> list[tuple[User, UserProfile]]:
    """Пользователи с включёнными уведомлениями и не удалённые."""
    stmt = (
        select(User, UserProfile)
        .join(UserProfile, UserProfile.user_id == User.id)
        .where(
            User.is_deleted.is_(False),
            User.is_blocked.is_(False),
            UserProfile.notifications_enabled.is_(True),
        )
    )
    result = await session.execute(stmt)
    return [(u, p) for u, p in result.all()]


# ============================================================
# НАПОМИНАНИЕ О РЫБАЛКЕ
# ============================================================

async def send_fishing_reminders(bot: Bot) -> int:
    """
    За 1 день до даты рыбалки из дневника (в 08:00 по локальному времени).
    Возвращает количество отправленных.
    """
    sent = 0
    async with await db.get_session() as session:
        users = await _get_users_with_notifications(session)
        for user, profile in users:
            local_now = _local_now(profile.timezone)
            if local_now.hour != 8:
                continue

            tomorrow_local = (local_now + timedelta(days=1)).date()
            # Находим сессии на завтра (по локальной дате)
            stmt = (
                select(FishingSession)
                .where(FishingSession.user_id == user.id)
                .order_by(FishingSession.trip_date.asc())
            )
            sessions = list((await session.execute(stmt)).scalars().all())
            for s in sessions:
                # trip_date хранится в UTC; сравниваем даты с учётом TZ
                trip_date_local = s.trip_date.astimezone(
                    local_now.tzinfo
                ).date() if s.trip_date.tzinfo else s.trip_date.date()
                if trip_date_local != tomorrow_local:
                    continue

                text = (
                    f"📔 <b>Напоминание о рыбалке</b>\n\n"
                    f"Завтра вы планировали: <b>{s.waterbody_name}</b>\n"
                    f"🎣 Способ: {s.method or '—'}\n"
                    f"🪱 Приманка: {s.bait_used or '—'}\n\n"
                    f"Хорошего клёва! 🐟"
                )
                try:
                    await bot.send_message(user.telegram_id, text)
                    sent += 1
                    logger.info("Fishing reminder sent to %s (session=%s)", user.telegram_id, s.id)
                except Exception:
                    logger.exception("Failed to send fishing reminder to %s", user.telegram_id)
    return sent


# ============================================================
# УТРЕННИЙ ПРОГНОЗ ПОГОДЫ
# ============================================================

async def send_morning_weather(bot: Bot) -> int:
    """
    Утром (08:00 по локальному времени) отправляет краткий прогноз
    для региона из профиля, если он указан.
    """
    sent = 0
    async with await db.get_session() as session:
        users = await _get_users_with_notifications(session)
        for user, profile in users:
            local_now = _local_now(profile.timezone)
            if local_now.hour != 8:
                continue
            if not profile.region:
                continue

            try:
                fc = await get_weather_for_request(profile.region, local_now.date().isoformat())
            except Exception:
                logger.exception("Weather fetch failed for %s", profile.region)
                fc = None

            if fc is None:
                continue

            text = (
                f"🌤 <b>Прогноз погоды на сегодня</b>\n"
                f"📍 {profile.region}\n\n"
                f"{format_forecast_for_ai(fc)}\n"
                f"Хорошего дня и удачной рыбалки!"
            )
            try:
                await bot.send_message(user.telegram_id, text)
                sent += 1
                logger.info("Weather forecast sent to %s (%s)", user.telegram_id, profile.region)
            except Exception:
                logger.exception("Failed to send weather to %s", user.telegram_id)
    return sent


# ============================================================
# НАПОМИНАНИЕ О ПОДПИСКЕ
# ============================================================

async def send_subscription_reminders(bot: Bot) -> int:
    """
    За 3 дня до окончания PRO — напоминание продлить.
    Если подписка уже истекла — разовое уведомление о переходе на FREE.
    """
    sent = 0
    now_utc = datetime.now(timezone.utc)

    async with await db.get_session() as session:
        users = await _get_users_with_notifications(session)
        for user, profile in users:
            local_now = _local_now(profile.timezone)
            if local_now.hour != 8:
                continue

            sub = (
                await session.execute(
                    select(Subscription).where(Subscription.user_id == user.id)
                )
            ).scalar_one_or_none()
            if sub is None or sub.plan != PlanType.PRO:
                continue
            if sub.expires_at is None:
                continue  # бессрочный (белый список) — не уведомляем

            days_left = (sub.expires_at - now_utc).days
            if days_left == 3:
                text = (
                    f"⏳ <b>Подписка PRO заканчивается</b>\n\n"
                    f"Осталось дней: <b>{days_left}</b>\n"
                    f"Дата окончания: {sub.expires_at.strftime('%d.%m.%Y')}\n\n"
                    f"Продлите подписку, чтобы сохранить доступ к расширенным функциям."
                )
                try:
                    await bot.send_message(user.telegram_id, text)
                    sent += 1
                    logger.info("Subscription reminder (3 days) sent to %s", user.telegram_id)
                except Exception:
                    logger.exception("Failed to send sub reminder to %s", user.telegram_id)

            elif sub.expires_at < now_utc and sub.status == SubscriptionStatus.ACTIVE:
                # Подписка истекла — переводим на FREE и уведомляем
                sub.plan = PlanType.FREE
                sub.status = SubscriptionStatus.EXPIRED
                text = (
                    f"ℹ️ <b>Подписка PRO истекла</b>\n\n"
                    f"Вы переведены на тариф FREE.\n"
                    f"Оформить PRO снова можно в разделе «⭐ Тарифы»."
                )
                try:
                    await bot.send_message(user.telegram_id, text)
                    sent += 1
                    logger.info("Subscription expired notice sent to %s", user.telegram_id)
                except Exception:
                    logger.exception("Failed to send expiry notice to %s", user.telegram_id)

        await session.commit()
    return sent