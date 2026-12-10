"""Преобразование Markdown (GigaChat) в HTML (Telegram)."""
from __future__ import annotations
import html
import re

def markdown_to_html(text: str) -> str:
    text = html.escape(text, quote=False)
    
    # Заголовки
    text = re.sub(r"^#{1,6}\s*(.+)$", r"<b>\1</b>", text, flags=re.MULTILINE)
    
    # Жирный
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"__(.+?)__", r"<b>\1</b>", text)
    
    # Курсив
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", text)
    
    # Код
    text = re.sub(r"`(.+?)`", r"<code>\1</code>", text)
    
    # Списки
    text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.MULTILINE)
    
    # Горизонтальные линии --- убираем или меняем на пустую строку
    text = re.sub(r"^---+$", "", text, flags=re.MULTILINE)
    
    # Убираем лишние пустые строки
    text = re.sub(r"\n{3,}", "\n\n", text)
    
    return text.strip()