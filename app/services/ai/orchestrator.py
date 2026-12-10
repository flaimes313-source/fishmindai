"""
Оркестратор AI.
Жёстко блокирует запросы, если место не подтверждено геокодингом или нет даты.
Добавлен стоп-лист для вымышленных мест.
"""
from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import AIScenario
from app.database.models import User, UserProfile
from app.services.ai.adapter import AIAdapterError, adapter
from app.services.ai.prompts import get_system_prompt
from app.services.ai.scenarios import detect_scenario
from app.services.weather_service import (
    GeoLocation,
    format_forecast_for_ai,
    geocode,
    get_forecast,
)


logger = logging.getLogger(__name__)


class OrchestratorError(Exception):
    pass


_RELATIVE_DATES = {"сегодня": 0, "завтра": 1, "послезавтра": 2}

# Стоп-лист для вымышленных или нерелевантных мест (в нижнем регистре)
_FAKE_PLACES = {
    "атлантида", "атлантиду", "марс", "луна", "нарния", "средиземье",
    "хогвартс", "готем", "ваканда", "нигде", "космос",
}


def _extract_date(text: str) -> Optional[str]:
    lowered = text.lower()
    for word, offset in _RELATIVE_DATES.items():
        if word in lowered:
            return (date.today() + timedelta(days=offset)).isoformat()

    m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    if m:
        return m.group(1)

    m = re.search(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?", text)
    if m:
        day, month, year = m.groups()
        year = year or str(date.today().year)
        try:
            return date(int(year), int(month), int(day)).isoformat()
        except ValueError:
            return None
    return None


def _extract_location_candidates(text: str) -> list[str]:
    candidates: list[str] = []
    patterns = [
        r"(?:под|в|на|около|возле|рядом с)\s+([А-ЯЁ][а-яё\-]+(?:\s+[А-ЯЁ][а-яё\-]+)*)",
    ]
    ignore = {
        "рыбалку", "рыбалка", "реку", "озеро", "водоём", "водоем",
        "щуку", "окуня", "судака", "карпа", "карася", "леща"
    }
    for pat in patterns:
        for m in re.finditer(pat, text):
            candidate = m.group(1)
            if candidate.lower() not in ignore:
                candidates.append(candidate)
    return candidates


async def _resolve_location(text: str, profile: Optional[UserProfile]) -> Optional[GeoLocation]:
    candidates = _extract_location_candidates(text)
    
    # Проверка на вымышленные места
    for cand in candidates:
        if cand.lower() in _FAKE_PLACES:
            logger.info("Fake location detected: %s", cand)
            return None

    for candidate in candidates:
        loc = await geocode(candidate)
        if loc is not None:
            # Дополнительная проверка: если геокодер нашел что-то в другой стране (не РФ/СНГ),
            # можно отсечь, но пока оставим так.
            return loc
        logger.info("Location NOT found via geocode: %s", candidate)

    if profile and profile.region:
        loc = await geocode(profile.region)
        if loc is not None:
            return loc
    return None


def _build_context(user: Optional[User], profile: Optional[UserProfile]) -> str:
    if user is None:
        return ""
    parts: list[str] = []
    if profile:
        if profile.region:
            parts.append(f"Регион пользователя: {profile.region}.")
        if profile.experience_level:
            exp_map = {"novice": "новичок", "amateur": "любитель", "pro": "опытный"}
            parts.append(f"Уровень опыта: {exp_map.get(profile.experience_level, profile.experience_level)}.")
    return "\n".join(parts)


async def process_text(
    session: AsyncSession,
    user: Optional[User],
    profile: Optional[UserProfile],
    text: str,
    history: Optional[list[dict[str, str]]] = None,
) -> tuple[str, str]:
    scenario = detect_scenario(text, has_photo=False)
    
    # --- ЖЁСТКАЯ БЛОКИРОВКА ДЛЯ FISHING_EXPERT ---
    if scenario == AIScenario.FISHING_EXPERT.value:
        date_str = _extract_date(text)
        resolved = await _resolve_location(text, profile)

        if resolved is None:
            logger.info("Location not resolved, returning hardcoded clarification")
            return scenario, (
                "Я не смог определить место рыбалки. "
                "Уточните, пожалуйста, конкретный населённый пункт или водоём "
                "(например: «под Санкт-Петербургом», «озеро Селигер»)."
            )

        if date_str is None:
            logger.info("Date not specified, returning hardcoded clarification")
            return scenario, (
                f"Место понял: {resolved.name}. "
                "А на какую дату планируете рыбалку? "
                "Напишите, например: «завтра», «в субботу» или «2026-12-15»."
            )

        try:
            fc = await get_forecast(location=resolved, date=date_str)
            if fc is None:
                return scenario, (
                    "Не удалось получить прогноз погоды для указанного места и даты. "
                    "Попробуйте уточнить место или дату."
                )
        except Exception:
            logger.exception("Weather service error")
            return scenario, "Погодный сервис временно недоступен. Попробуйте позже."

        # Если дошли сюда — погода есть, собираем промпт
        system = get_system_prompt(scenario)
        context = _build_context(user, profile)
        if context:
            system += f"\n\nКонтекст пользователя:\n{context}"
        
        weather_block = format_forecast_for_ai(fc)
        system += (
            "\n\nАктуальные данные о погоде (Open-Meteo):\n"
            f"{weather_block}\n"
            "Используй эти данные. Не выдумывай другие погодные параметры."
        )
        logger.info("Weather data injected for %s on %s", resolved.name, date_str)

    else:
        # Для остальных сценариев — обычный промпт
        system = get_system_prompt(scenario)
        context = _build_context(user, profile)
        if context:
            system += f"\n\nКонтекст пользователя:\n{context}"

    # Вызов AI (только если не сработала блокировка)
    messages: list[dict] = [{"role": "system", "content": system}]
    
    # Жёсткая очистка истории от вымышленных мест, чтобы модель не цеплялась за них
    if history:
        clean_history = []
        for msg in history:
            content_lower = msg.get("content", "").lower()
            if not any(fake in content_lower for fake in _FAKE_PLACES):
                clean_history.append(msg)
        messages.extend(clean_history)
        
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