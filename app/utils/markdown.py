"""
Преобразование Markdown (GigaChat) в HTML (Telegram).
Поддерживает: ### заголовки, **жирный**, *курсив*, `код`, списки.
"""
from __future__ import annotations

import html
import re


def markdown_to_html(text: str) -> str:
    """
    Конвертирует простой Markdown в HTML для Telegram.
    Экранирует опасные символы, чтобы не сломать разметку.
    """
    # 1. Экранируем HTML-спецсимволы
    text = html.escape(text, quote=False)

    # 2. Заголовки ### / ## / # → <b>...</b>
    text = re.sub(r"^#{1,6}\s*(.+)$", r"<b>\1</b>", text, flags=re.MULTILINE)

    # 3. Жирный **text** или __text__
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"__(.+?)__", r"<b>\1</b>", text)

    # 4. Курсив *text* или _text_ (осторожно, чтобы не задеть списки)
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", text)

    # 5. Инлайн-код `code`
    text = re.sub(r"`(.+?)`", r"<code>\1</code>", text)

    # 6. Маркированные списки - / * → •
    text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.MULTILINE)

    # 7. Нумерованные списки 1. 2. — оставляем как есть

    # 8. Убираем лишние пустые строки (больше 2 подряд)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()