"""
Сервис истории AI-диалогов.
- Создание/получение диалога.
- Добавление сообщений.
- Список диалогов пользователя.
- Загрузка сообщений диалога.
"""
from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database.models import AIConversation, AIMessage


logger = logging.getLogger(__name__)


async def get_or_create_active_conversation(
    session: AsyncSession, user_id: int, title: Optional[str] = None
) -> AIConversation:
    """
    Берёт последний диалог пользователя (за последние 24 часа) или создаёт новый.
    Для MVP — один активный диалог на пользователя.
    """
    stmt = (
        select(AIConversation)
        .where(AIConversation.user_id == user_id)
        .order_by(AIConversation.updated_at.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    conv = result.scalar_one_or_none()
    if conv is not None:
        return conv

    conv = AIConversation(user_id=user_id, title=title or "Диалог")
    session.add(conv)
    await session.flush()
    return conv


async def create_conversation(
    session: AsyncSession, user_id: int, title: Optional[str] = None
) -> AIConversation:
    conv = AIConversation(user_id=user_id, title=title or "Диалог")
    session.add(conv)
    await session.flush()
    return conv


async def add_message(
    session: AsyncSession,
    conversation_id: int,
    role: str,
    content: str,
    file_id: Optional[str] = None,
) -> AIMessage:
    """role: 'user' | 'assistant' | 'system'."""
    msg = AIMessage(
        conversation_id=conversation_id,
        role=role,
        content=content,
        file_id=file_id,
    )
    session.add(msg)
    await session.flush()
    return msg


async def list_conversations(
    session: AsyncSession, user_id: int, limit: int = 10
) -> list[AIConversation]:
    stmt = (
        select(AIConversation)
        .where(AIConversation.user_id == user_id)
        .order_by(AIConversation.updated_at.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_conversation(
    session: AsyncSession, conversation_id: int, user_id: int
) -> Optional[AIConversation]:
    stmt = (
        select(AIConversation)
        .where(AIConversation.id == conversation_id, AIConversation.user_id == user_id)
        .options(selectinload(AIConversation.messages))
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_recent_messages(
    session: AsyncSession, conversation_id: int, limit: int = 10
) -> list[AIMessage]:
    """Последние N сообщений диалога (для контекста LLM)."""
    stmt = (
        select(AIMessage)
        .where(AIMessage.conversation_id == conversation_id)
        .order_by(AIMessage.created_at.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    msgs = list(result.scalars().all())
    msgs.reverse()
    return msgs


async def delete_conversation(
    session: AsyncSession, conversation_id: int, user_id: int
) -> bool:
    conv = await get_conversation(session, conversation_id, user_id)
    if conv is None:
        return False
    await session.delete(conv)
    await session.flush()
    return True