"""
Сервис рекламы: добавление, поиск релевантной кампании, статистика.
"""
from __future__ import annotations
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Advertiser, AdCampaign, AdClick

logger = logging.getLogger(__name__)


async def create_advertiser(
    session: AsyncSession, name: str, url: str, keywords: list[str], desc: str = ""
) -> Advertiser:
    """Создаёт рекламодателя и кампанию с ключевыми словами."""
    adv = Advertiser(name=name, website_url=url, description=desc)
    session.add(adv)
    await session.flush()

    campaign = AdCampaign(
        advertiser_id=adv.id,
        title=name,
        ad_url=url,
        keywords=json.dumps(keywords, ensure_ascii=False),
        is_active=True,
    )
    session.add(campaign)
    await session.flush()
    logger.info("Advertiser created: %s (%s) kw=%s", name, url, keywords)
    return adv


async def get_relevant_campaign(
    session: AsyncSession, query_text: str
) -> Optional[AdCampaign]:
    """
    Ищет активную кампанию, чьи ключевые слова встречаются в запросе.
    Учитывает падежи (ищет по корню слова) и регистр.
    """
    now = datetime.now(timezone.utc)
    stmt = select(AdCampaign).where(
        AdCampaign.is_active.is_(True),
        (AdCampaign.starts_at.is_(None)) | (AdCampaign.starts_at <= now),
        (AdCampaign.ends_at.is_(None)) | (AdCampaign.ends_at >= now),
    ).order_by(AdCampaign.priority.desc())

    campaigns = list((await session.execute(stmt)).scalars().all())
    query_lower = query_text.lower()
    
    logger.info("Checking ads for query: '%s'. Found %d active campaigns.", query_lower, len(campaigns))

    for camp in campaigns:
        if not camp.keywords:
            continue
        try:
            keywords = json.loads(camp.keywords)
        except (json.JSONDecodeError, TypeError):
            continue
            
        for kw in keywords:
            # Берем корень слова (первые 4-5 букв), чтобы игнорировать падежи
            # Например: "катушка" -> "катуш", "катушку" -> "катуш"
            kw_root = kw.lower()[:5]
            if kw_root in query_lower:
                logger.info("Relevant campaign found: %s (matched kw='%s' in query)", camp.title, kw)
                return camp
                
    logger.info("No relevant campaigns found for query: '%s'", query_lower)
    return None


async def record_ad_click(session: AsyncSession, campaign_id: int, user_id: Optional[int] = None):
    click = AdClick(campaign_id=campaign_id, user_id=user_id)
    session.add(click)
    await session.flush()
    logger.info("Ad click recorded: campaign_id=%s, user_id=%s", campaign_id, user_id)


async def get_all_advertisers_with_stats(session: AsyncSession) -> list[dict]:
    """Возвращает список рекламодателей с количеством кликов."""
    stmt = (
        select(Advertiser, AdCampaign, func.count(AdClick.id))
        .join(AdCampaign, AdCampaign.advertiser_id == Advertiser.id)
        .outerjoin(AdClick, AdClick.campaign_id == AdCampaign.id)
        .group_by(Advertiser.id, AdCampaign.id)
        .order_by(Advertiser.created_at.desc())
    )
    result = await session.execute(stmt)
    items = []
    for adv, camp, clicks in result.all():
        items.append({
            "advertiser": adv,
            "campaign": camp,
            "clicks": clicks,
        })
    return items


async def get_campaign_stats(session: AsyncSession, campaign_id: int) -> dict:
    """Статистика по конкретной кампании."""
    total = (await session.execute(
        select(func.count(AdClick.id)).where(AdClick.campaign_id == campaign_id)
    )).scalar() or 0

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today = (await session.execute(
        select(func.count(AdClick.id)).where(
            AdClick.campaign_id == campaign_id,
            AdClick.created_at >= today_start,
        )
    )).scalar() or 0

    return {"total_clicks": total, "today_clicks": today}