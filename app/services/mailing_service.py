"""
Сервис массовой рассылки.
"""
from __future__ import annotations
import asyncio
import logging
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User, Subscription
from app.constants import PlanType

logger = logging.getLogger(__name__)

async def send_mailing(session: AsyncSession, bot: Bot, text: str, audience: str) -> dict:
    """
    audience: "all", "pro", "free", "specific"
    """
    stmt = select(User).where(User.is_deleted.is_(False))
    if audience == "pro":
        stmt = stmt.join(Subscription).where(Subscription.plan == PlanType.PRO)
    elif audience == "free":
        stmt = stmt.outerjoin(Subscription).where((Subscription.plan == PlanType.FREE) | (Subscription.plan.is_(None)))
    
    users = list((await session.execute(stmt)).scalars().all())
    
    stats = {"sent": 0, "failed": 0, "blocked": 0}
    
    for user in users:
        try:
            await bot.send_message(user.telegram_id, text)
            stats["sent"] += 1
            await asyncio.sleep(0.05)  # Антифлуд Telegram (лимит ~30 msg/sec)
        except TelegramForbiddenError:
            # Пользователь заблокировал бота
            user.is_blocked = True
            stats["blocked"] += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)
        except Exception as e:
            logger.error(f"Mailing error to {user.telegram_id}: {e}")
            stats["failed"] += 1
            
    await session.flush()
    logger.info(f"Mailing finished: {stats}")
    return stats