"""
Планировщик задач APScheduler.
Запускает ежечасную проверку уведомлений (напоминания, погода, подписка).
"""
from __future__ import annotations

import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.services.notification_service import (
    send_fishing_reminders,
    send_morning_weather,
    send_subscription_reminders,
)


logger = logging.getLogger(__name__)


async def _run_notifications(bot: Bot) -> None:
    """Общая задача: проверка всех типов уведомлений."""
    try:
        n1 = await send_fishing_reminders(bot)
        n2 = await send_morning_weather(bot)
        n3 = await send_subscription_reminders(bot)
        logger.info(
            "Notifications run: fishing=%d weather=%d subscription=%d",
            n1, n2, n3,
        )
    except Exception:
        logger.exception("Notification scheduler error")


def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
    """
    Создаёт и настраивает планировщик.
    Запускается каждый час (в :00) — внутри проверяется локальное время 08:00.
    """
    scheduler = AsyncIOScheduler(timezone="UTC")

    # Каждый час в 00 минут
    scheduler.add_job(
        _run_notifications,
        CronTrigger(minute=0),
        args=[bot],
        id="hourly_notifications",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )

    logger.info("Scheduler configured (hourly notifications)")
    return scheduler