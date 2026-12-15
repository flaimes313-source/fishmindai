"""
Точка входа FishMind AI.
"""
from __future__ import annotations

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.config import settings
from app.database.init_db import close_db, init_db
from app.middlewares.db_middleware import DbSessionMiddleware
from app.middlewares.throttling import ThrottlingMiddleware
from app.scheduler import setup_scheduler
from app.utils.logger import setup_logging


logger = logging.getLogger(__name__)


async def main() -> None:
    setup_logging()

    logger.info("Initializing database...")
    await init_db()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    dp.update.outer_middleware(ThrottlingMiddleware(rate_limit=0.7))
    dp.update.outer_middleware(DbSessionMiddleware())

    # Роутеры
    from app.handlers import start as start_mod
    from app.handlers import consent as consent_mod
    from app.handlers import menu as menu_mod
    from app.handlers import profile as profile_mod
    from app.handlers import history as history_mod
    from app.handlers import diary as diary_mod
    from app.handlers import support as support_mod
    from app.handlers import admin as admin_mod
    from app.handlers import ai_chat as ai_chat_mod

    dp.include_router(start_mod.router)
    dp.include_router(consent_mod.router)
    dp.include_router(menu_mod.router)
    dp.include_router(profile_mod.router)
    dp.include_router(history_mod.router)
    dp.include_router(diary_mod.router)
    dp.include_router(support_mod.router)
    dp.include_router(admin_mod.router)
    dp.include_router(ai_chat_mod.router)

    # Планировщик уведомлений
    scheduler = setup_scheduler(bot)
    scheduler.start()
    logger.info("Scheduler started")

    logger.info("Bot starting...")
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        scheduler.shutdown(wait=False)
        await close_db()
        await bot.session.close()
        logger.info("Bot stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Interrupted by user")
        sys.exit(0)