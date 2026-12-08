"""
Оркестратор AI.
Принимает сообщение пользователя, определяет сценарий,
собирает контекст (профиль), вызывает GigaChat, возвращает ответ.
"""
from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import AIScenario
from app.database.models import User, UserProfile
from app.services.ai.adapter import AIAdapterError, adapter
from app.services.ai.prompts import get_system_prompt
from app.services.ai.scenarios import detect_scenario


logger = logging.getLogger(__name__)


class OrchestratorError(Exception):
    """Ошибка оркестратора (не удалось получить ответ AI)."""


def _build_context(user: Optional[User], profile: Optional[UserProfile]) -> str:
    """Собирает краткий контекст профиля для системного промпта."""
    if user is None:
        return ""
    parts: list[str] = []
    if profile:
        if profile.region:
            parts.append(f"Регион пользователя: {profile.region}.")
        if profile.experience_level:
            exp_map = {"novice": "новичок", "amateur": "любитель", "pro": "опытный"}
            parts.append(f"Уровень опыта: {exp_map.get(profile.experience_level, profile.experience_level)}.")
        if profile.preferred_methods:
            parts.append(f"Предпочитаемые способы ловли: {profile.preferred_methods}.")
        if profile.favorite_fish:
            parts.append(f"Любимые виды рыбы: {profile.favorite_fish}.")
    return "\n".join(parts)


async def process_text(
    session: AsyncSession,
    user: Optional[User],
    profile: Optional[UserProfile],
    text: str,
    history: Optional[list[dict[str, str]]] = None,
) -> tuple[str, str]:
    """
    Обрабатывает текстовый запрос.
    Возвращает (scenario, answer_text).
    history — предыдущие сообщения [{"role":"user"/"assistant","content":...}].
    """
    scenario = detect_scenario(text, has_photo=False)
    system = get_system_prompt(scenario)
    context = _build_context(user, profile)
    if context:
        system = f"{system}\n\nКонтекст пользователя:\n{context}"

    messages: list[dict] = [{"role": "system", "content": system}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": text})

    try:
        answer = await adapter.chat(messages=messages)
    except AIAdapterError as e:
        logger.exception("AI adapter error in process_text")
        raise OrchestratorError(str(e)) from e

    return scenario, answer


async def process_photo(
    session: AsyncSession,
    user: Optional[User],
    profile: Optional[UserProfile],
    text: str,
    image_bytes: bytes,
) -> tuple[str, str]:
    """
    Обрабатывает запрос с фотографией.
    Возвращает (scenario, answer_text).
    """
    scenario = AIScenario.PHOTO_EXPERT.value
    system = get_system_prompt(scenario)
    context = _build_context(user, profile)

    prompt_text = text or "Посмотри на фотографию и опиши, что на ней изображено, с учётом рыболовного контекста."
    if context:
        prompt_text = f"{prompt_text}\n\nКонтекст пользователя:\n{context}"

    try:
        answer = await adapter.chat_with_image(text=prompt_text, image_bytes=image_bytes)
    except AIAdapterError as e:
        logger.exception("AI adapter error in process_photo")
        raise OrchestratorError(str(e)) from e

    return scenario, answer