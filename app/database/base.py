"""
Базовый класс и миксины для всех моделей SQLAlchemy 2.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Главный DeclarativeBase для всего проекта."""
    pass


class IDMixin:
    """Автоинкрементный первичный ключ."""
    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )


class TimestampMixin:
    """Поля created_at / updated_at с автообновлением."""
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )