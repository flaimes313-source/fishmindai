"""
Настройка логирования FishMind AI.
- Логи в консоль и в файл logs/fishmind.log
- Ротация по размеру
- Секреты в логи не попадают (см. filter)
"""
from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.config import settings


LOGS_DIR = Path(__file__).resolve().parent.parent.parent / "logs"
LOGS_DIR.mkdir(exist_ok=True)
LOG_FILE = LOGS_DIR / "fishmind.log"


class SecretFilter(logging.Filter):
    """Скрывает потенциальные секреты в логах (токены, пароли)."""

    _patterns = [
        re.compile(r"(bot\d+:[A-Za-z0-9_\-]+)", re.IGNORECASE),
        re.compile(r"(password[=:]\s*)([^\s,;]+)", re.IGNORECASE),
        re.compile(r"(secret[=:]\s*)([^\s,;]+)", re.IGNORECASE),
        re.compile(r"(token[=:]\s*)([^\s,;]+)", re.IGNORECASE),
        re.compile(r"(api[_-]?key[=:]\s*)([^\s,;]+)", re.IGNORECASE),
    ]

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for pat in self._patterns:
            msg = pat.sub(lambda m: m.group(1) + "***", msg)
        record.msg = msg
        record.args = ()
        return True


def setup_logging() -> logging.Logger:
    """Инициализация логгера. Вызывается один раз в run.py."""
    level = getattr(logging, settings.log_level, logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)
    # Очищаем, если повторный вызов
    for h in list(root.handlers):
        root.removeHandler(h)

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    secret_filter = SecretFilter()

    # Консоль
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(level)
    console.setFormatter(fmt)
    console.addFilter(secret_filter)
    root.addHandler(console)

    # Файл (ротация 10 МБ × 5)
    file_handler = RotatingFileHandler(
        LOG_FILE, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(fmt)
    file_handler.addFilter(secret_filter)
    root.addHandler(file_handler)

    # Приглушаем шумные библиотеки
    logging.getLogger("aiogram").setLevel(logging.INFO)
    logging.getLogger("aiogram.event").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("aiohttp").setLevel(logging.WARNING)

    logger = logging.getLogger("fishmind")
    logger.info("Logging initialized. Level=%s", settings.log_level)
    return logger