"""
Оркестратор AI.
- Гибкая логика для справочных вопросов и прогнозов.
- Извлечение места: явные названия, алиасы, приоритет текущего текста.
- Контекст: если пользователь пишет только дату («Завтра»), место берём из истории.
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
from app.services.weather_service import GeoLocation, format_forecast_for_ai, geocode, get_forecast


logger = logging.getLogger(__name__)


class OrchestratorError(Exception):
    pass


_RELATIVE_DATES = {"сегодня": 0, "завтра": 1, "послезавтра": 2}
_FAKE_PLACES = {
    "атлантида", "атлантиду", "марс", "луна", "нарния",
    "средиземье", "хогвартс", "готем", "ваканда", "нигде", "космос",
}

_FORECAST_KEYWORDS = [
    "завтра", "сегодня", "послезавтра", "прогноз", "клёв", "клев",
    "поеду", "еду", "планирую", "собираюсь", "выезд", "поездка",
    "что посоветуешь", "как подготовиться", "на какую дату",
    "на рыбалку", "на рыбалке",
]

_REFERENCE_KEYWORDS = [
    "водится ли", "водится", "обитает", "ареал", "встречается",
    "какая рыба", "какие рыбы", "есть ли", "можно ли поймать",
    "распространена", "распространение",
]

# Явные названия мест (для быстрого извлечения)
_KNOWN_PLACES = [
    "санкт-петербург", "санкт петербург", "спб", "питер", "питере",
    "москва", "москве", "мск", "карелия", "карелии", "карелию",
    "ладожское озеро", "ладога", "селигер", "волга", "ока",
    "екатеринбург", "новосибирск", "казань", "сочи", "мурманск",
]


def _is_reference_question(text: str) -> bool:
    low = text.lower()
    return any(kw in low for kw in _REFERENCE_KEYWORDS)


def _wants_forecast(text: str) -> bool:
    low = text.lower()
    if any(kw in low for kw in _FORECAST_KEYWORDS):
        return True
    if re.search(r"\d{4}-\d{2}-\d{2}", text):
        return True
    if re.search(r"\d{1,2}\.\d{1,2}(?:\.\d{4})?", text):
        return True
    return False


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
    """
    Извлекает кандидатов места:
    1) Явные известные названия (Питер, СПб, Карелия...).
    2) После предлогов «под/в/на» — но не длиннее 3 слов.
    """
    candidates: list[str] = []
    low = text.lower()

    # 1. Явные названия
    for place in _KNOWN_PLACES:
        if place in low:
            candidates.append(place)

    # 2. После предлогов (максимум 3 слова, не захватывая глаголы)
    pattern = r"(?:под|в|на|около|возле|рядом с)\s+([А-ЯЁ][а-яё\-]+(?:\s+[А-ЯЁ][а-яё\-]+){0,2})"
    ignore = {
        "рыбалку", "рыбалка", "реку", "озеро", "водоём", "водоем",
        "щуку", "окуня", "судака", "карпа", "карася", "леща",
    }
    for m in re.finditer(pattern, text):
        c = m.group(1).strip()
        if c.lower() not in ignore:
            candidates.append(c)

    # Уникальные
    seen: set[str] = set()
    result: list[str] = []
    for c in candidates:
        key = c.lower()
        if key not in seen:
            seen.add(key)
            result.append(c)
    return result


async def _resolve_location_from_text(text: str) -> Optional[GeoLocation]:
    for cand in _extract_location_candidates(text):
        if cand.lower() in _FAKE_PLACES:
            logger.info("Fake location detected: %s", cand)
            return None
        loc = await geocode(cand)
        if loc is not None:
            return loc
        logger.info("Location NOT found via geocode: %s", cand)
    return None


async def _resolve_location(
    text: str, profile: Optional[UserProfile], history: Optional[list[dict[str, str]]] = None
) -> Optional[GeoLocation]:
    """
    Приоритет:
    1) Явно в текущем тексте.
    2) В истории (если пользователь отвечает коротко, например «Завтра»).
    3) Регион из профиля.
    """
    loc = await _resolve_location_from_text(text)
    if loc is not None:
        return loc

    if history:
        for msg in reversed(history):
            content = msg.get("content", "")
            if not content:
                continue
            loc = await _resolve_location_from_text(content)
            if loc is not None:
                logger.info("Location found in history: %s", loc.name)
                return loc

    if profile and profile.region:
        loc = await geocode(profile.region)
        if loc is not None:
            return loc
    return None


def _build_context(user: Optional[User], profile: Optional[UserProfile]) -> str:
    if user is None:
        return ""
    parts = []
    if profile:
        if profile.region:
            parts.append(f"Регион пользователя: {profile.region}.")
        if profile.experience_level:
            exp_map = {"novice": "новичок", "amateur": "любитель", "pro": "опытный"}
            parts.append(f"Уровень опыта: {exp_map.get(profile.experience_level, profile.experience_level)}.")
        if profile.favorite_fish:
            parts.append(f"Любимые виды рыбы: {profile.favorite_fish}.")
        if profile.preferred_methods:
            parts.append(f"Предпочитаемые способы ловли: {profile.preferred_methods}.")
    return "\n".join(parts)


async def process_text(
    session: AsyncSession,
    user: Optional[User],
    profile: Optional[UserProfile],
    text: str,
    history: Optional[list[dict[str, str]]] = None,
) -> tuple[str, str, dict]:
    scenario = detect_scenario(text, has_photo=False)
    system = get_system_prompt(scenario)
    context = _build_context(user, profile)
    if context:
        system += f"\n\nКонтекст пользователя:\n{context}"

    is_reference = _is_reference_question(text)
    wants_forecast = _wants_forecast(text)

    if scenario == AIScenario.FISHING_EXPERT.value and not is_reference:
        date_str = _extract_date(text)
        resolved = await _resolve_location(text, profile, history)

        if wants_forecast:
            if resolved is None:
                return (
                    scenario,
                    "Я не смог определить место рыбалки. "
                    "Уточните, пожалуйста, конкретный населённый пункт или водоём "
                    "(например: «под Санкт-Петербургом», «озеро Селигер»).",
                    {},
                )
            if date_str is None:
                return (
                    scenario,
                    f"Место понял: {resolved.name}. "
                    "А на какую дату планируете рыбалку? "
                    "Напишите, например: «завтра», «в субботу» или «2026-12-15».",
                    {},
                )
            try:
                fc = await get_forecast(location=resolved, date=date_str)
                if fc is None:
                    return (
                        scenario,
                        "Не удалось получить прогноз погоды для указанного места и даты. "
                        "Попробуйте уточнить место или дату.",
                        {},
                    )
            except Exception:
                logger.exception("Weather service error")
                return scenario, "Погодный сервис временно недоступен. Попробуйте позже.", {}

            system += (
                "\n\nАктуальные данные о погоде (Open-Meteo):\n"
                f"{format_forecast_for_ai(fc)}\n"
                "Используй эти данные. Не выдумывай другие погодные параметры."
            )
            logger.info("Weather data injected for %s on %s", resolved.name, date_str)
        else:
            system += (
                "\n\nЭто справочный/общий вопрос о рыбалке. "
                "Не требуй дату и не запрашивай прогноз погоды. "
                "Отвечай по существу с учётом региона пользователя, если он известен. "
                "НЕ используй тему из предыдущих сообщений — отвечай именно на текущий вопрос."
            )
    elif is_reference:
        system += (
            "\n\nЭто справочный вопрос (ареал/наличие вида/повадки). "
            "Не требуй дату и не запрашивай прогноз погоды. "
            "Отвечай фактами: если вид не водится в регионе пользователя — честно скажи об этом "
            "и предложи альтернативы. Не выдумывай ареалы. "
            "НЕ используй тему из предыдущих сообщений — отвечай именно на текущий вопрос."
        )
    else:
        system += (
            "\n\nНе требуй дату и не запрашивай прогноз погоды, если вопрос этого не предполагает. "
            "НЕ используй тему из предыдущих сообщений — отвечай именно на текущий вопрос."
        )

    messages: list[dict] = [{"role": "system", "content": system}]

    if history and not is_reference:
        clean_history = [
            msg for msg in history
            if not any(fake in msg.get("content", "").lower() for fake in _FAKE_PLACES)
        ]
        messages.extend(clean_history)

    messages.append({"role": "user", "content": text})

    try:
        answer, usage = await adapter.chat(messages=messages)
    except AIAdapterError as e:
        logger.exception("AI adapter error in process_text")
        raise OrchestratorError(str(e)) from e

    return scenario, answer, usage


async def process_photo(
    session: AsyncSession,
    user: Optional[User],
    profile: Optional[UserProfile],
    text: str,
    image_bytes: bytes,
) -> tuple[str, str, dict]:
    scenario = AIScenario.PHOTO_EXPERT.value
    system = get_system_prompt(scenario)
    context = _build_context(user, profile)
    prompt_text = text or "Посмотри на фотографию и опиши, что на ней изображено, с учётом рыболовного контекста."
    if context:
        prompt_text = f"{prompt_text}\n\nКонтекст пользователя:\n{context}"

    try:
        answer, usage = await adapter.chat_with_image(text=prompt_text, image_bytes=image_bytes)
    except AIAdapterError as e:
        logger.exception("AI adapter error in process_photo")
        raise OrchestratorError(str(e)) from e

    return scenario, answer, usage