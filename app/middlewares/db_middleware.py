"""
Middleware, который создаёт AsyncSession на каждый апдейт
и прокидывает её в хендлеры через data["session"].
После обработки — commit/rollback и закрытие сессии.
"""
from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.engine import db


logger = logging.getLogger(__name__)


class DbSessionMiddleware(BaseMiddleware):
    """Пробрасывает AsyncSession в хендлеры."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        session: AsyncSession = await db.get_session()
        data["session"] = session
        try:
            result = await handler(event, data)
            await session.commit()
            return result
        except Exception:
            await session.rollback()
            logger.exception("DB session rollback due to handler error")
            raise
        finally:
            await session.close()