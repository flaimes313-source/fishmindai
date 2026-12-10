"""
Оркестратор AI.
Принимает сообщение пользователя, определяет сценарий,
собирает контекст (профиль + погода для fishing_expert),
вызывает GigaChat, возвращает ответ.

ВАЖНО: погода запрашивается ТОЛЬКО если место подтверждено геокодингом.
Если место не найдено или дата не указана — модель обязана уточнить у пользователя,
а не выдумывать прогноз.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.constants import AIScenario
from app.database.models import User, UserProfile
from app.services.ai.adapter import AIAdapterError, adapter
from app.services.ai.prompts import get_system_prompt
from app.services.ai.scenarios import detect_scenario
from app.services.weather_service import (
    format_forecast_for_ai,
    geocode,
    get_forecast,
    get_weather_for_request,
)


logger = logging.getLogger(__name__)


class OrchestratorError(Exception):
    """Ошибка оркестратора (не удалось получить ответ AI)."""


# ---------- Извлечение даты и места ----------
_RELATIVE_DATES = {
    "сегодня": 0,
    "завтра": 1,
    "послезавтра": 2,
}


def _extract_date(text: str) -> Optional[str]:
    """Пытается понять дату из текста. Возвращает YYYY-MM-DD или None."""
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
    """
    Возвращает список ВСЕХ потенциальных мест из текста.
    Не фильтрует по существованию — это делает геокодинг.
    """
    candidates: list[str] = []
    patterns = [
        r"(?:под|в|на|около|возле|рядом с)\s+([А-ЯЁ][а-яё\-]+(?:\s+[А-ЯЁ][а-яё\-]+)*)",
    ]
    ignore = {
        "рыбалку", "рыбалка", "реку", "озеро", "водоём", "водоем",
        "щуку", "окуня", "судака", "карпа", "карася", "леща",
    }
    for pat in patterns:
        for m in re.finditer(pat, text):
            candidate = m.group(1)
            if candidate.lower() not in ignore:
                candidates.append(candidate)
    return candidates


async def _resolve_location(
    text: str, profile: Optional[UserProfile]
) -> Optional[tuple[str, float, float]]:
    """
    Пытается найти реальное место.
    Возвращает (name, lat, lon) или None.
    Приоритет: явно упомянутое в тексте (подтверждённое геокодингом) > регион профиля.
    """
    # 1. Явно упомянутые места — проверяем через геокодинг
    for candidate in _extract_location_candidates(text):
        loc = await geocode(candidate)
        if loc is not None:
            logger.info("Location resolved: %s -> %s (%s)", candidate, loc.name, loc.admin1)
            return (loc.name, loc.latitude, loc.longitude)
        else:
            logger.info("Location NOT found via geocode: %s", candidate)

    # 2. Fallback — регион из профиля
    if profile and profile.region:
        loc = await geocode(profile.region)
        if loc is not None:
            return (loc.name, loc.latitude, loc.longitude)

    return None


def _build_context(user: Optional[User], profile: Optional[UserProfile]) -> str:
    """Собирает краткий контекст профиля."""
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
    """
    scenario = detect_scenario(text, has_photo=False)
    system = get_system_prompt(scenario)
    context = _build_context(user, profile)
    if context:
        system = f"{system}\n\nКонтекст пользователя:\n{context}"

    # ---------- Погода для fishing_expert ----------
    if scenario == AIScenario.FISHING_EXPERT.value:
        date_str = _extract_date(text)
        resolved = await _resolve_location(text, profile)

        if resolved is None:
            # Место не подтверждено — просим уточнить
            system += (
                "\n\nВАЖНО: не удалось определить реальное место рыбалки. "
                "Не выдумывай место и не подставляй его из истории. "
                "Вежливо попроси пользователя указать конкретный населённый пункт "
                "или водоём (например: «под Санкт-Петербургом», «озеро Селигер»)."
            )
        elif date_str is None:
            # Место есть, даты нет
            system += (
                f"\n\nМесто рыбалки: {resolved[0]}. "
                "Дата не указана. Вежливо уточни у пользователя дату "
                "(например: «завтра», «в субботу», «2026-12-15»)."
            )
        else:
            # И место, и дата — запрашиваем погоду
            try:
                fc = await get_forecast(
                    location=type("L", (), {
                        "name": resolved[0],
                        "latitude": resolved[1],
                        "longitude": resolved[2],
                        "country": None,
                        "admin1": None,
                    })(),
                    date=date_str,
                )
                if fc is not None:
                    weather_block = format_forecast_for_ai(fc)
                    system += (
                        "\n\nАктуальные данные о погоде (Open-Meteo, "
                        f"получены {datetime.utcnow().isoformat()} UTC):\n"
                        f"{weather_block}\n"
                        "Используй эти данные для рекомендаций. "
                        "Не выдумывай другие погодные параметры."
                    )
                    logger.info("Weather data injected for %s on %s", resolved[0], date_str)
                else:
                    system += (
                        "\n\nВНИМАНИЕ: не удалось получить прогноз погоды для указанного места и даты. "
                        "Честно скажи пользователю об этом и не выдумывай погоду."
                    )
            except Exception:
                logger.exception("Weather service error")
                system += (
                    "\n\nВНИМАНИЕ: погодный сервис недоступен. "
                    "Сообщи пользователю и не выдумывай прогноз."
                )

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
    """Обрабатывает запрос с фотографией."""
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