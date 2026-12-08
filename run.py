"""
Точка входа FishMind AI.
Запускает бота, инициализирует БД, подключает middlewares и роутеры.

По мере прохождения этапов список подключаемых роутеров будет расти.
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
from app.utils.logger import setup_logging


logger = logging.getLogger(__name__)


async def main() -> None:
    setup_logging()

    # 1. БД
    logger.info("Initializing database...")
    await init_db()

    # 2. Бот и диспетчер
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()

    # 3. Middlewares (порядок важен)
    dp.update.outer_middleware(ThrottlingMiddleware(rate_limit=0.7))
    dp.update.outer_middleware(DbSessionMiddleware())

    # 4. Роутеры (подключаем по мере готовности этапов)
    from app.handlers import start as start_router_mod
    from app.handlers import consent as consent_router_mod

    dp.include_router(start_router_mod.router)
    dp.include_router(consent_router_mod.router)

    # TODO (этап 7+): menu, profile, ai_chat, diary, history, support, tariffs, payments, admin

    logger.info("Bot starting...")
    try:
        # Удаляем вебхук, если был, и запускаем polling
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await close_db()
        await bot.session.close()
        logger.info("Bot stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Interrupted by user")
        sys.exit(0)