"""
Сервис дневника рыбалки.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.models import Catch, FishingSession


logger = logging.getLogger(__name__)


async def create_session(
    session: AsyncSession,
    user_id: int,
    trip_date: datetime,
    waterbody_name: str,
    location_details: Optional[str] = None,
    method: Optional[str] = None,
    tackle_description: Optional[str] = None,
    bait_used: Optional[str] = None,
    notes: Optional[str] = None,
) -> FishingSession:
    s = FishingSession(
        user_id=user_id,
        trip_date=trip_date,
        waterbody_name=waterbody_name,
        location_details=location_details,
        method=method,
        tackle_description=tackle_description,
        bait_used=bait_used,
        notes=notes,
    )
    session.add(s)
    await session.flush()
    logger.info("FishingSession created: id=%s user=%s", s.id, user_id)
    return s


async def list_sessions(session: AsyncSession, user_id: int, limit: int = 20) -> list[FishingSession]:
    stmt = (
        select(FishingSession)
        .where(FishingSession.user_id == user_id)
        .order_by(FishingSession.trip_date.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_session(session: AsyncSession, session_id: int, user_id: int) -> Optional[FishingSession]:
    stmt = (
        select(FishingSession)
        .where(FishingSession.id == session_id, FishingSession.user_id == user_id)
        .options(selectinload(FishingSession.catches))
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def delete_session(session: AsyncSession, session_id: int, user_id: int) -> bool:
    s = await get_session(session, session_id, user_id)
    if s is None:
        return False
    await session.delete(s)
    await session.flush()
    return True