"""
Антифлуд middleware.
- Ограничивает частоту сообщений от одного пользователя (антиспам).
- Защита от обхода лимитов через быстрые повторные нажатия (ТЗ п. 8.1).
Реализация — in-memory TTL-кэш (без Redis, по ТЗ).
"""
from __future__ import annotations

import logging
import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject


logger = logging.getLogger(__name__)


class ThrottlingMiddleware(BaseMiddleware):
    """
    Простой антифлуд: не чаще одного события в `rate_limit` секунд
    от одного пользователя. Для callback — свой счётчик.
    """

    def __init__(self, rate_limit: float = 0.7) -> None:
        self.rate_limit = rate_limit
        # {user_id: {"message": ts, "callback": ts}}
        self._last_seen: dict[int, dict[str, float]] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None:
            return await handler(event, data)

        user_id = user.id
        now = time.monotonic()

        if isinstance(event, Message):
            key = "message"
        elif isinstance(event, CallbackQuery):
            key = "callback"
        else:
            return await handler(event, data)

        user_times = self._last_seen.setdefault(user_id, {})
        last = user_times.get(key, 0.0)

        if now - last < self.rate_limit:
            # Мягко игнорируем слишком частые события
            logger.debug("Throttled %s from user %s", key, user_id)
            if isinstance(event, CallbackQuery):
                await event.answer("Не так быстро 🙂", show_alert=False)
            return None

        user_times[key] = now
        # Чистим старые записи, чтобы не росла память
        if len(self._last_seen) > 10_000:
            cutoff = now - 60
            for uid in list(self._last_seen.keys()):
                u = self._last_seen[uid]
                if all(t < cutoff for t in u.values()):
                    del self._last_seen[uid]

        return await handler(event, data)