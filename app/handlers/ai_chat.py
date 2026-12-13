"""
Основной AI-чат: текст и фото.
- Проверка лимита.
- Сохранение сообщений.
- Запрос к оркестратору.
- Сохранение usage (токены).
- Конвертация Markdown → HTML.
- Показ релевантной рекламы (после ответа AI).
"""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import AIRequestKind, TEXTS
from app.services.advertising_service import get_relevant_campaign, record_ad_click
from app.services.ai.limits import check_limit, record_usage
from app.services.ai.orchestrator import OrchestratorError, process_photo, process_text
from app.services.history_service import (
    add_message,
    get_or_create_active_conversation,
    get_recent_messages,
)
from app.services.user_service import get_profile, get_user
from app.utils.markdown import markdown_to_html


logger = logging.getLogger(__name__)
router = Router(name="ai_chat")


def _is_main_menu_button(text: str | None) -> bool:
    if not text:
        return False
    return text in {
        "💬 Задать вопрос AI",
        "👤 Мой профиль",
        "📔 Дневник",
        "🕓 История",
        "⭐ Тарифы",
        "🛟 Поддержка",
    }


async def _maybe_send_ad(
    message: Message,
    session: AsyncSession,
    user_id: int | None,
    query_text: str,
) -> None:
    """Ищет релевантную рекламу и отправляет её отдельным сообщением."""
    campaign = await get_relevant_campaign(session, query_text)
    if not campaign:
        return

    ad_kb = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(
                text=f"🛒 {campaign.title}",
                callback_data=f"ad:click:{campaign.id}",
            )
        ]]
    )
    try:
        await message.answer(
            f"<i>Рекламное предложение</i>\n\n"
            f"<b>{campaign.title}</b>\n"
            f"{campaign.ad_url}",
            reply_markup=ad_kb,
            disable_web_page_preview=True,
        )
    except Exception:
        logger.exception("Failed to send ad message")


@router.message(F.photo)
async def handle_photo(message: Message, session: AsyncSession) -> None:
    """Обработка фото."""
    user = message.from_user
    if user is None:
        return

    db_user = await get_user(session, user.id)
    if db_user is None:
        await message.answer("Нажмите /start, чтобы начать.")
        return

    allowed, used, limit = await check_limit(session, db_user.id)
    if not allowed:
        await message.answer(TEXTS["error_limit_reached"])
        return

    caption = message.caption or ""
    try:
        photo = message.photo[-1]
        file = await message.bot.download(photo, destination=None)
        if file is None:
            await message.answer("Не удалось загрузить фото. Попробуйте ещё раз.")
            return
        image_bytes = file.read()
    except Exception:
        logger.exception("Failed to download photo")
        await message.answer("Не удалось загрузить фото. Попробуйте ещё раз.")
        return

    conv = await get_or_create_active_conversation(
        session, db_user.id, title=caption[:60] or "Фото"
    )
    await add_message(session, conv.id, "user", caption or "[фото]", file_id=photo.file_id)

    history_msgs = await get_recent_messages(session, conv.id, limit=6)
    history = [
        {"role": m.role, "content": m.content}
        for m in history_msgs
        if m.role in ("user", "assistant")
        and m.content
        and not m.content.startswith("[")
    ]

    await message.bot.send_chat_action(message.chat.id, "typing")
    profile = await get_profile(session, db_user.id)
    try:
        scenario, answer, usage = await process_photo(
            session, db_user, profile, caption, image_bytes
        )
    except OrchestratorError:
        logger.exception("Orchestrator error (photo)")
        await record_usage(
            session, db_user.id, AIRequestKind.PHOTO.value,
            success=False, error_message="orchestrator_error",
        )
        await message.answer(TEXTS["error_ai_unavailable"])
        return

    await add_message(session, conv.id, "assistant", answer)
    await record_usage(
        session, db_user.id, AIRequestKind.PHOTO.value, scenario=scenario, success=True,
        tokens_in=usage.get("prompt_tokens"),
        tokens_out=usage.get("completion_tokens"),
    )

    await message.answer(markdown_to_html(answer)[:4000])


@router.message(F.text & ~F.text.startswith("/"))
async def handle_text(message: Message, session: AsyncSession) -> None:
    """Обработка текста (кроме команд и кнопок меню)."""
    user = message.from_user
    if user is None:
        return

    text = (message.text or "").strip()
    if not text:
        return
    if _is_main_menu_button(text):
        return

    db_user = await get_user(session, user.id)
    if db_user is None:
        await message.answer("Нажмите /start, чтобы начать.")
        return

    allowed, used, limit = await check_limit(session, db_user.id)
    if not allowed:
        await message.answer(TEXTS["error_limit_reached"])
        return

    conv = await get_or_create_active_conversation(session, db_user.id, title=text[:60])
    await add_message(session, conv.id, "user", text)

    history_msgs = await get_recent_messages(session, conv.id, limit=8)
    history = [
        {"role": m.role, "content": m.content}
        for m in history_msgs
        if m.role in ("user", "assistant") and m.content
    ]

    await message.bot.send_chat_action(message.chat.id, "typing")
    profile = await get_profile(session, db_user.id)
    try:
        scenario, answer, usage = await process_text(session, db_user, profile, text, history=history)
    except OrchestratorError:
        logger.exception("Orchestrator error (text)")
        await record_usage(
            session, db_user.id, AIRequestKind.TEXT.value,
            success=False, error_message="orchestrator_error",
        )
        await message.answer(TEXTS["error_ai_unavailable"])
        return

    await add_message(session, conv.id, "assistant", answer)
    await record_usage(
        session, db_user.id, AIRequestKind.TEXT.value, scenario=scenario, success=True,
        tokens_in=usage.get("prompt_tokens"),
        tokens_out=usage.get("completion_tokens"),
    )

    await message.answer(markdown_to_html(answer)[:4000])

    # --- Реклама (после ответа AI) ---
    await _maybe_send_ad(message, session, db_user.id, text)


@router.callback_query(F.data.startswith("ad:click:"))
async def handle_ad_click(call: CallbackQuery, session: AsyncSession) -> None:
    """Учёт клика по рекламе."""
    if call.data is None or call.from_user is None:
        return
    try:
        campaign_id = int(call.data.split(":")[2])
    except (ValueError, IndexError):
        await call.answer()
        return

    db_user = await get_user(session, call.from_user.id)
    user_id = db_user.id if db_user else None
    await record_ad_click(session, campaign_id, user_id)
    await call.answer("Спасибо за интерес!")