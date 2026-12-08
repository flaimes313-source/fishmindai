"""
Асинхронный движок SQLAlchemy и фабрика сессий.
Использует asyncpg (PostgreSQL на BotHost).
"""
from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings


logger = logging.getLogger(__name__)


class Database:
    """Обёртка над engine + sessionmaker."""

    def __init__(self) -> None:
        self._engine: AsyncEngine | None = None
        self._sessionmaker: async_sessionmaker[AsyncSession] | None = None

    async def init(self) -> None:
        """Инициализация engine и sessionmaker."""
        if self._engine is not None:
            return

        self._engine = create_async_engine(
            settings.database_url,
            echo=False,
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,
            pool_recycle=3600,
        )
        self._sessionmaker = async_sessionmaker(
            self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        logger.info("Database engine initialized (asyncpg)")

    async def close(self) -> None:
        """Закрытие engine при выключении."""
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._sessionmaker = None
            logger.info("Database engine closed")

    @property
    def sessionmaker(self) -> async_sessionmaker[AsyncSession]:
        if self._sessionmaker is None:
            raise RuntimeError("Database not initialized. Call await db.init() first.")
        return self._sessionmaker

    async def get_session(self) -> AsyncSession:
        """Создать новую сессию (используется в middleware)."""
        return self.sessionmaker()


# Глобальный синглтон
db = Database()