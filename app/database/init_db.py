"""
Инициализация схемы БД.
- create_all для MVP (без Alembic, как в ТЗ).
- Контролируемые SQL-скрипты для ручных изменений.
"""
from __future__ import annotations

import logging

from app.database.base import Base
from app.database.engine import db
# ВАЖНО: импорт моделей регистрирует их в Base.metadata
from app.database import models  # noqa: F401


logger = logging.getLogger(__name__)


async def init_db() -> None:
    """Создать все таблицы, если их нет. НЕ удаляет существующие данные."""
    await db.init()

    engine = db._engine  # type: ignore[attr-defined]
    if engine is None:
        raise RuntimeError("Engine not initialized")

    async with engine.begin() as conn:
        # create_all безопасен: создаёт только отсутствующие таблицы
        await conn.run_sync(Base.metadata.create_all)

    logger.info("Database schema initialized (create_all). Tables: %s",
                list(Base.metadata.tables.keys()))


async def close_db() -> None:
    await db.close()