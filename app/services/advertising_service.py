"""
Сервис для управления рекламой (Вариант А из сводного документа).
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Advertiser, AdCampaign, AdClick, User

logger = logging.getLogger(__name__)

# --- Рекламодатели ---
async def create_advertiser(session: AsyncSession, name: str, url: str, desc: str = "") -> Advertiser:
    adv = Advertiser(name=name, website_url=url, description=desc)
    session.add(adv)
    await session.flush()
    return adv

async def get_active_campaigns(session: AsyncSession) -> list[AdCampaign]:
    now = datetime.now(timezone.utc)
    stmt = (
        select(AdCampaign)
        .where(
            AdCampaign.is_active.is_(True),
            (AdCampaign.starts_at.is_(None)) | (AdCampaign.starts_at <= now),
            (AdCampaign.ends_at.is_(None)) | (AdCampaign.ends_at >= now),
        )
        .order_by(AdCampaign.priority.desc())
    )
    return list((await session.execute(stmt)).scalars().all())

async def record_ad_click(session: AsyncSession, campaign_id: int, user_id: Optional[int]):
    click = AdClick(campaign_id=campaign_id, user_id=user_id)
    session.add(click)
    await session.flush()

# --- Статистика рекламы ---
async def get_ad_stats(session: AsyncSession):
    # В реальном проекте тут будет сложный JOIN, для MVP просто считаем клики
    total_clicks = len((await session.execute(select(AdClick))).scalars().all())
    return {"total_clicks": total_clicks}