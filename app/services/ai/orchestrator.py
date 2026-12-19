"""
Оркестратор AI.
- Профиль (регион, любимые рыбы) НЕ подставляется как место.
- «Хочу на рыбалку» без места → уточняем: где и кого, предложить дату для прогноза.
- Место из текущего текста или последнего сообщения пользователя (не глубже).
- Если место и дата есть → погода + водоёмы + расстояния.
- Справочные вопросы — без даты.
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
    "россия", "россии", "планирую", "собираюсь", "поеду", "еду", "хочу",
    "подскажи", "посоветуй", "уверен", "наверное", "может", "кажется", "думаю",
}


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

    if history:
        for msg in reversed(history):
            if msg.get("role") != "user":
                continue
            content = msg.get("content", "")
            if not content:
                break
            candidates = _extract_location_candidates(content)
            for cand in candidates:
                if cand.lower() in _FAKE_PLACES:
                    continue
                loc = await geocode(cand)
                if loc is not None:
                    logger.info("Location found in last user message: %s", loc.name)
                    return loc, True
            break

    return None, False


def _build_context(user: Optional[User], profile: Optional[UserProfile]) -> str:
    """
    Контекст профиля — минимальный, БЕЗ региона и любимых рыб.
    (чтобы AI не навязывал их).
    """
    if user is None:
        return ""
    parts = []
    if profile and profile.experience_level:
        exp_map = {"novice": "новичок", "amateur": "любитель", "pro": "опытный"}
        parts.append(f"Уровень опыта: {exp_map.get(profile.experience_level, profile.experience_level)}.")
    return "\n".join(parts)


def _clarify_where_message() -> str:
    return (
        "Отлично! Где планируешь ловить и кого? "
        "Напиши город/водоём и рыбу. "
        "Если укажешь дату — сразу дам прогноз погоды и рекомендации."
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

    if scenario == AIScenario.FISHING_EXPERT.value and not is_reference:
        date_str = _extract_date(text)
        explicit, has_explicit = await _resolve_location_explicit(text, history)

        if has_explicit and explicit is None:
            return scenario, (
                "Не удалось определить указанное место. "
                "Уточни город или водоём — подберу рекомендации."
            ), {}

        resolved = explicit  # профиль НЕ подставляем

        if resolved is None:
            # Место не названо — уточняем (даже если профиль заполнен)
            return scenario, _clarify_where_message(), {}

        if date_str is None and wants_forecast:
            system += (
                "\n\nПользователь не указал дату. "
                "НЕ выдумывай погоду. Скажи: «Если скажешь дату — дам прогноз погоды»."
            )

        if date_str:
            try:
                fc = await get_forecast(location=resolved, date=date_str)
                if fc is None:
                    system += (
                        "\n\nНе удалось получить прогноз погоды для указанного места и даты. "
                        "Честно скажи об этом, не выдумывай."
                    )
                else:
                    system += (
                        "\n\nАктуальные данные о погоде (Open-Meteo):\n"
                        f"{format_forecast_for_ai(fc)}\n"
                        "Используй эти данные. Не выдумывай другие погодные параметры."
                    )
                    logger.info("Weather data injected for %s on %s", resolved.name, date_str)
            except Exception:
                logger.exception("Weather service error")
                system += "\n\nПогодный сервис временно недоступен. Сообщи пользователю."

        # Водоёмы рядом
        try:
            waterbodies = await get_waterbodies_near(resolved.latitude, resolved.longitude)
        except Exception:
            logger.exception("Overpass error")
            waterbodies = []
        if waterbodies:
            lines = [f"{name} — ~{dist} км" for name, dist in waterbodies]
            system += (
                f"\n\nПользователь спрашивает про место: {resolved.name} "
                f"({resolved.admin1 or ''}, {resolved.country or ''}), "
                f"координаты {resolved.latitude:.4f}, {resolved.longitude:.4f}.\n"
                "Реальные водоёмы рядом (из OpenStreetMap, с расстоянием):\n"
                + "\n".join(lines)
                + "\nИспользуй ТОЛЬКО эти названия водоёмов и указывай расстояние. "
                "Не выдумывай другие."
            )
            logger.info("Waterbodies injected: %d", len(waterbodies))
        else:
            system += (
                f"\n\nПользователь спрашивает про место: {resolved.name} "
                f"({resolved.admin1 or ''}, {resolved.country or ''}). "
                "Данные о водоёмах рядом получить не удалось — НЕ выдумывай названия, "
                "скажи, что не удалось получить список, и предложи уточнить у местных."
            )

        system += (
            "\n\nДай рекомендации по водоёмам, способам ловли, снастям и тактике "
            "для указанного места. Если знаешь короткие факты/отзывы о местах — упомяни "
            "с пометкой «по отзывам»."
        )
    elif is_reference:
        system += (
            "\n\nЭто справочный вопрос (ареал/наличие вида/повадки). "
            "Не требуй дату и не запрашивай прогноз погоды. "
            "Отвечай фактами: если вид не водится в регионе — честно скажи и предложи альтернативы. "
            "НЕ используй тему из предыдущих сообщений — отвечай именно на текущий вопрос."
        )
    else:
        system += (
            "\n\nЕсли вопрос не про рыбалку/рыб/снасти/водоёмы/природу/походы/лодки/моторы/"
            "безопасность/первую помощь/жильё у водоёма — шуточно верни разговор к рыбалке. "
            "Не требуй дату и не запрашивай прогноз погоды, если вопрос этого не предполагает."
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