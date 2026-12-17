"""
Оркестратор AI.
- Универсально для любого региона/населённого пункта.
- Водоёмы рядом — Overpass с расстоянием (км), кэш 24 ч.
- При уточнении даты — явно запрещаем AI говорить о погоде.
- Место ищется в истории для любых запросов (если не в тексте).
- Предлог «до» для «сколько км до Увильды».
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
    get_waterbodies_near,
)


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
    "на рыбалку", "на рыбалке", "хочу на рыбалку",
    "какая погода", "какая там погода", "погода",
]

_NEAR_HOME_KEYWORDS = [
    "недалеко от дома", "рядом с домом", "недалеко", "рядом",
    "дома", "в своём регионе", "в своем регионе", "поблизости",
    "около дома", "возле дома",
]

_REFERENCE_KEYWORDS = [
    "водится ли", "водится", "обитает", "ареал", "встречается",
    "какая рыба", "какие рыбы", "есть ли", "можно ли поймать",
    "распространена", "распространение",
]

_CONTINUATION_MARKERS = [
    "а он", "а она", "а оно", "а они", "а что с ним", "а как с ним",
    "а если там", "а в нём", "а в нем", "а про него", "а про неё",
    "а про нее", "а на него", "а на неё", "а на нее", "подробнее",
    "расскажи ещё", "расскажи еще", "продолжи", "а что ещё", "а что еще",
    "а ещё", "а еще", "и что", "а дальше", "тогда",
]

_STANDALONE_HINTS = [
    "хочу", "планирую", "собираюсь", "поеду", "еду",
    "подскажи", "посоветуй", "расскажи про",
]

_STOP_WORDS = {
    "я", "ты", "он", "она", "мы", "вы", "они", "это", "тот", "эта",
    "завтра", "сегодня", "послезавтра", "вчера", "утром", "вечером",
    "день", "ночь", "рыбалка", "рыбалку", "рыбалке", "рыба", "рыбу",
    "щука", "щуку", "окунь", "окуня", "судак", "судака", "карп", "карпа",
    "карась", "карася", "лещ", "леща", "сом", "сома", "налим", "форель",
    "спиннинг", "удочка", "катушка", "приманка", "блесна", "воблер",
    "погода", "прогноз", "клёв", "клев", "место", "водоём", "водоем",
    "озеро", "река", "реку", "пруд", "пруду", "канал", "залив",
    "дом", "дома", "город", "городе", "посёлок", "поселке", "деревня",
    "деревне", "село", "селе", "район", "область", "край", "регион",
    "россия", "россии", "карелия", "карелии", "москва", "москве",
    "питер", "питере", "спб", "санкт", "петербург", "петербургом",
    "планирую", "собираюсь", "поеду", "еду", "хочу", "подскажи",
    "посоветуй", "уверен", "наверное", "может", "кажется", "думаю",
}


def _is_reference_question(text: str) -> bool:
    low = text.lower()
    return any(kw in low for kw in _REFERENCE_KEYWORDS)


def _asks_near_home(text: str) -> bool:
    low = text.lower()
    return any(kw in low for kw in _NEAR_HOME_KEYWORDS)


def _wants_forecast(text: str) -> bool:
    low = text.lower()
    if any(kw in low for kw in _FORECAST_KEYWORDS):
        return True
    if re.search(r"\d{4}-\d{2}-\d{2}", text):
        return True
    if re.search(r"\d{1,2}\.\d{1,2}(?:\.\d{4})?", text):
        return True
    return False


def _is_continuation(text: str) -> bool:
    low = text.lower().strip()
    if low in _RELATIVE_DATES:
        return True
    if any(marker in low for marker in _CONTINUATION_MARKERS):
        return True
    return False


def _is_standalone(text: str) -> bool:
    low = text.lower()
    return any(h in low for h in _STANDALONE_HINTS)


def _should_pass_history(text: str, is_reference: bool) -> bool:
    if is_reference:
        return False
    if _is_standalone(text):
        return False
    if _is_continuation(text):
        return True
    words = [w for w in re.split(r"\s+", text.strip()) if w]
    if len(words) <= 3:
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
    candidates: list[str] = []

    patterns = [
        r"(?:под|в|на|около|возле|рядом с|до)\s+"
        r"(?:городе|посёлке|поселке|деревне|селе|озере|реке|пруду|канале|заливе)\s+"
        r"([А-ЯЁ][а-яё\-]+(?:\s+[А-ЯЁ][а-яё\-]+){0,2})",
        r"(?:под|в|на|около|возле|рядом с|до)\s+"
        r"([А-ЯЁ][а-яё\-]+(?:\s+[А-ЯЁ][а-яё\-]+){0,2})",
    ]
    ignore = {
        "рыбалку", "рыбалка", "реку", "озеро", "водоём", "водоем",
        "щуку", "окуня", "судака", "карпа", "карася", "леща",
        "домом", "дома", "городе", "посёлке", "поселке", "деревне",
        "селе", "озере", "реке", "пруду", "канале", "заливе",
    }
    for pat in patterns:
        for m in re.finditer(pat, text):
            c = m.group(1).strip()
            if c.lower() not in ignore:
                candidates.append(c)

    seen: set[str] = set()
    result: list[str] = []
    for c in candidates:
        key = c.lower()
        if key not in seen:
            seen.add(key)
            result.append(c)
    return result


async def _resolve_location_explicit(
    text: str, history: Optional[list[dict[str, str]]] = None
) -> tuple[Optional[GeoLocation], bool]:
    candidates = _extract_location_candidates(text)
    if candidates:
        for cand in candidates:
            if cand.lower() in _FAKE_PLACES:
                continue
            loc = await geocode(cand)
            if loc is not None:
                return loc, True
        return None, True

    if history and _is_continuation(text):
        for msg in reversed(history):
            content = msg.get("content", "")
            if not content:
                continue
            candidates = _extract_location_candidates(content)
            for cand in candidates:
                if cand.lower() in _FAKE_PLACES:
                    continue
                loc = await geocode(cand)
                if loc is not None:
                    logger.info("Location found in history: %s", loc.name)
                    return loc, True

    return None, False


async def _resolve_location_profile(profile: Optional[UserProfile]) -> Optional[GeoLocation]:
    if profile and profile.region:
        return await geocode(profile.region)
    return None


def _build_context(user: Optional[User], profile: Optional[UserProfile]) -> str:
    if user is None:
        return ""
    parts = []
    if profile:
        if profile.region:
            parts.append(f"Регион/город пользователя: {profile.region}.")
        if profile.experience_level:
            exp_map = {"novice": "новичок", "amateur": "любитель", "pro": "опытный"}
            parts.append(f"Уровень опыта: {exp_map.get(profile.experience_level, profile.experience_level)}.")
        if profile.favorite_fish:
            parts.append(f"Любимые виды рыбы: {profile.favorite_fish}.")
        if profile.preferred_methods:
            parts.append(f"Предпочитаемые способы ловли: {profile.preferred_methods}.")
    return "\n".join(parts)


def _clarify_location_message(profile: Optional[UserProfile]) -> str:
    if profile and profile.region:
        return (
            f"Уточните, пожалуйста, где именно вы находитесь в регионе «{profile.region}» — "
            "город, посёлок или конкретный водоём. Я подберу места и рекомендации рядом с вами."
        )
    return (
        "Уточните, пожалуйста, ваш город или населённый пункт — "
        "я подберу водоёмы и рекомендации рядом с вами."
    )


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
    near_home = _asks_near_home(text)

    if scenario == AIScenario.FISHING_EXPERT.value and not is_reference:
        date_str = _extract_date(text)
        explicit, has_explicit = await _resolve_location_explicit(text, history)

        if near_home:
            if explicit is None:
                return scenario, _clarify_location_message(profile), {}
            resolved = explicit
        else:
            if has_explicit:
                if explicit is None:
                    return scenario, (
                        "Не удалось определить указанное место. "
                        "Уточните, пожалуйста, город или населённый пункт."
                    ), {}
                resolved = explicit
            else:
                resolved = None
                if wants_forecast:
                    resolved = await _resolve_location_profile(profile)

        # Поиск места в истории для любых запросов (если не в тексте)
        if resolved is None and history:
            for msg in reversed(history):
                content = msg.get("content", "")
                if not content:
                    continue
                candidates = _extract_location_candidates(content)
                for cand in candidates:
                    if cand.lower() in _FAKE_PLACES:
                        continue
                    loc = await geocode(cand)
                    if loc is not None:
                        resolved = loc
                        logger.info("Location found in history (any query): %s", loc.name)
                        break
                if resolved is not None:
                    break

        if wants_forecast:
            if resolved is None:
                return scenario, _clarify_location_message(profile), {}

            if date_str is None:
                date_question = (
                    f"Место понял: {resolved.name}. "
                    "А на какую дату планируете рыбалку? "
                    "Напишите, например: «завтра», «в субботу» или «2026-12-15»."
                )
                system += (
                    "\n\nВАЖНО: сейчас ты ТОЛЬКО уточняешь дату. "
                    "НЕ говори о погоде, не пиши «нет данных о погоде», "
                    "не давай рекомендаций по погоде. Просто задай вопрос о дате."
                )
                return scenario, date_question, {}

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

            try:
                waterbodies = await get_waterbodies_near(resolved.latitude, resolved.longitude)
            except Exception:
                logger.exception("Overpass error")
                waterbodies = []
            if waterbodies:
                lines = [f"{name} — ~{dist} км" for name, dist in waterbodies]
                system += (
                    "\n\nРеальные водоёмы рядом с указанным местом (из OpenStreetMap, с расстоянием):\n"
                    + "\n".join(lines)
                    + "\nИспользуй ТОЛЬКО эти названия водоёмов и указывай расстояние от города. "
                    "Не выдумывай другие."
                )
                logger.info("Waterbodies injected: %d", len(waterbodies))
        else:
            # Если место найдено (например, «сколько км до Увильды»), даём его в промпт
            if resolved is not None:
                system += (
                    f"\n\nПользователь спрашивает про место: {resolved.name} "
                    f"(координаты: {resolved.latitude:.4f}, {resolved.longitude:.4f}). "
                    "Если нужны расстояния — используй эти координаты."
                )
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

    if history and _should_pass_history(text, is_reference):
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