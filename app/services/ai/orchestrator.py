"""
Оркестратор AI.
Принимает сообщение пользователя, определяет сценарий,
собирает контекст (профиль + погода для fishing_expert),
вызывает GigaChat, возвращает ответ.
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
from app.services.weather_service import format_forecast_for_ai, get_weather_for_request


logger = logging.getLogger(__name__)


class OrchestratorError(Exception):
    """Ошибка оркестратора (не удалось получить ответ AI)."""


# ---------- Извлечение даты и места из текста ----------
_RELATIVE_DATES = {
    "сегодня": 0,
    "завтра": 1,
    "послезавтра": 2,
}


def _extract_date(text: str) -> Optional[str]:
    """
    Пытается понять дату из текста.
    Возвращает YYYY-MM-DD или None.
    """
    lowered = text.lower()

    # Относительные даты
    for word, offset in _RELATIVE_DATES.items():
        if word in lowered:
            return (date.today() + timedelta(days=offset)).isoformat()

    # Явный формат YYYY-MM-DD
    m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    if m:
        return m.group(1)

    # Формат DD.MM.YYYY или DD.MM
    m = re.search(r"(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?", text)
    if m:
        day, month, year = m.groups()
        year = year or str(date.today().year)
        try:
            return date(int(year), int(month), int(day)).isoformat()
        except ValueError:
            return None

    return None


def _extract_location(text: str, profile: Optional[UserProfile]) -> Optional[str]:
    """
    Пытается понять место.
    Приоритет: явно упомянутое в тексте > регион из профиля.
    """
    # Простая эвристика: ищем названия после предлогов
    # Например: "под Санкт-Петербургом", "в Москве", "на озере ..."
    patterns = [
        r"(?:под|в|на|около|возле|рядом с)\s+([А-ЯЁ][а-яё\-]+(?:\s+[А-ЯЁ][а-яё\-]+)*)",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            candidate = m.group(1)
            # Игнорируем общие слова
            if candidate.lower() not in {"рыбалку", "рыбалка", "реку", "озеро", "водоём", "водоем"}:
                return candidate

    # Fallback — регион из профиля
    if profile and profile.region:
        return profile.region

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
        location = _extract_location(text, profile)
        if date_str and location:
            try:
                fc = await get_weather_for_request(location, date_str)
                if fc is not None:
                    weather_block = format_forecast_for_ai(fc)
                    system += (
                        "\n\nАктуальные данные о погоде (Open-Meteo, "
                        f"получены {datetime.utcnow().isoformat()} UTC):\n"
                        f"{weather_block}\n"
                        "Используй эти данные для рекомендаций. "
                        "Не выдумывай другие погодные параметры."
                    )
                    logger.info("Weather data injected for %s on %s", location, date_str)
                else:
                    system += (
                        "\n\nВНИМАНИЕ: не удалось получить актуальные данные о погоде. "
                        "Честно скажи пользователю об этом и не выдумывай прогноз."
                    )
            except Exception:
                logger.exception("Weather service error")
                system += (
                    "\n\nВНИМАНИЕ: погодный сервис недоступен. "
                    "Сообщи пользователю и не выдумывай прогноз."
                )
        elif not date_str:
            system += (
                "\n\nЕсли для ответа нужна погода — уточни у пользователя дату и место."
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