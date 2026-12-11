"""
Сервис для управления настройками и промптами.
"""
from __future__ import annotations
import logging
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Setting, PromptTemplate

logger = logging.getLogger(__name__)

async def get_setting(session: AsyncSession, key: str, default: str = "") -> str:
    stmt = select(Setting.value).where(Setting.key == key)
    result = (await session.execute(stmt)).scalar_one_or_none()
    return result if result is not None else default

async def set_setting(session: AsyncSession, key: str, value: str):
    stmt = select(Setting).where(Setting.key == key)
    setting = (await session.execute(stmt)).scalar_one_or_none()
    if setting:
        setting.value = value
    else:
        session.add(Setting(key=key, value=value, description="Updated via admin panel"))
    await session.flush()

async def get_all_prompts(session: AsyncSession) -> list[PromptTemplate]:
    stmt = select(PromptTemplate).order_by(PromptTemplate.name)
    return list((await session.execute(stmt)).scalars().all())

async def update_prompt(session: AsyncSession, name: str, content: str):
    stmt = update(PromptTemplate).where(PromptTemplate.name == name).values(content=content)
    await session.execute(stmt)