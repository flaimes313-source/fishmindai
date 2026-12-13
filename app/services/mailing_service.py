"""
Сервис массовой рассылки: текст или фото с подписью + inline-кнопка.
"""
from __future__ import annotations
import asyncio
import logging
from typing import Optional

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User, Subscription
from app.constants import PlanType

logger = logging.getLogger(__name__)


async def send_mailing(
    session: AsyncSession,
    bot: Bot,
    text: str,
    audience: str,
    photo_file_id: Optional[str] = None,
    button_text: Optional[str] = None,
    button_url: Optional[str] = None,
) -> dict:
    """
    audience: "all", "pro", "free".
    Если передан photo_file_id — отправляется фото с подписью.
    Если button_text и button_url — добавляется inline-кнопка-ссылка.
    """
    stmt = select(User).where(User.is_deleted.is_(False))
    if audience == "pro":
        stmt = stmt.join(Subscription).where(Subscription.plan == PlanType.PRO)
    elif audience == "free":
        stmt = stmt.outerjoin(Subscription).where(
            (Subscription.plan == PlanType.FREE) | (Subscription.plan.is_(None))
        )

    users = list((await session.execute(stmt)).scalars().all())
    stats = {"sent": 0, "failed": 0, "blocked": 0}

    reply_markup = None
    if button_text and button_url:
        reply_markup = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=button_text, url=button_url)]]
        )

    for user in users:
        try:
            if photo_file_id:
                await bot.send_photo(
                    chat_id=user.telegram_id,
                    photo=photo_file_id,
                    caption=text[:1024],  # лимит Telegram для caption
                    reply_markup=reply_markup,
                )
            else:
                await bot.send_message(
                    chat_id=user.telegram_id,
                    text=text,
                    reply_markup=reply_markup,
                    disable_web_page_preview=False,
                )
            stats["sent"] += 1
            await asyncio.sleep(0.05)  # антифлуд
        except TelegramForbiddenError:
            user.is_blocked = True
            stats["blocked"] += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
            try:
                if photo_file_id:
                    await bot.send_photo(user.telegram_id, photo_file_id, caption=text[:1024], reply_markup=reply_markup)
                else:
                    await bot.send_message(user.telegram_id, text, reply_markup=reply_markup)
                stats["sent"] += 1
            except Exception:
                stats["failed"] += 1
        except Exception as e:
            logger.error("Mailing error to %s: %s", user.telegram_id, e)
            stats["failed"] += 1

    await session.flush()
    logger.info("Mailing finished: %s", stats)
    return stats