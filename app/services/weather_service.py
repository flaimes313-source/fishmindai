"""
Погодный сервис.
- Геокодинг: Open-Meteo + fallback Nominatim (OSM) для кириллицы.
- Прогноз: Open-Meteo.
- Кэш в памяти.
- Алиасы для разговорных названий.
- Фильтр не-РФ результатов (для русских запросов).
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Optional

import aiohttp

from app.config import settings


logger = logging.getLogger(__name__)


class WeatherError(Exception):
    pass


@dataclass
class GeoLocation:
    name: str
    latitude: float
    longitude: float
    country: Optional[str] = None
    admin1: Optional[str] = None


@dataclass
class WeatherForecast:
    location: GeoLocation
    date: str
    temperature_max: Optional[float] = None
    temperature_min: Optional[float] = None
    wind_speed_max: Optional[float] = None
    wind_direction: Optional[int] = None
    pressure: Optional[float] = None
    precipitation: Optional[float] = None
    cloud_cover: Optional[int] = None
    weather_code: Optional[int] = None
    raw: dict = field(default_factory=dict)


_CACHE: dict[str, tuple[float, object]] = {}


def _cache_get(key: str) -> Optional[object]:
    item = _CACHE.get(key)
    if item is None:
        return None
    ts, value = item
    if time.time() - ts > settings.weather_cache_ttl:
        _CACHE.pop(key, None)
        return None
    return value


def _cache_set(key: str, value: object) -> None:
    _CACHE[key] = (time.time(), value)


# ---------- Алиасы ----------
_CITY_ALIASES: dict[str, str] = {
    "питер": "Санкт-Петербург",
    "питере": "Санкт-Петербург",
    "спб": "Санкт-Петербург",
    "санкт-петербург": "Санкт-Петербург",
    "санкт петербург": "Санкт-Петербург",
    "мск": "Москва",
    "москва": "Москва",
    "москве": "Москва",
    "екб": "Екатеринбург",
    "нск": "Новосибирск",
    "карелия": "Карелия",
    "карелии": "Карелия",
    "карелию": "Карелия",
    "череповец": "Череповец",
    "череповце": "Череповец",
    "череповца": "Череповец",
    "миасс": "Миасс",
    "миассе": "Миасс",
}

_RU_COUNTRIES = {"Россия", "Russia", "Беларусь", "Belarus", "Казахстан", "Kazakhstan"}


def _normalize_city(city: str) -> str:
    low = city.strip().lower()
    return _CITY_ALIASES.get(low, city.strip())


def _build_candidates(city: str) -> list[str]:
    city = city.strip()
    candidates = [city]
    norm = _normalize_city(city)
    if norm != city:
        candidates.insert(0, norm)
    if "-" in city:
        candidates.append(city.replace("-", " "))
    if " " in city:
        candidates.append(city.replace(" ", "-"))
    if not city.lower().endswith(("ия", "ии", "ию")):
        for suffix in ("ом", "ем", "ой", "ей", "у", "ю"):
            if city.lower().endswith(suffix) and len(city) > len(suffix) + 3:
                candidates.append(city[: -len(suffix)])
    seen: set[str] = set()
    result: list[str] = []
    for c in candidates:
        key = c.lower()
        if key not in seen:
            seen.add(key)
            result.append(c)
    return result


# ---------- Nominatim (fallback) ----------
async def _geocode_nominatim(city: str) -> Optional[GeoLocation]:
    """Fallback-геокодер через Nominatim (OpenStreetMap)."""
    params = {
        "q": city,
        "format": "jsonv2",
        "limit": 1,
        "addressdetails": 1,
        "accept-language": "ru",
    }
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            async with session.get(
                "https://nominatim.openstreetmap.org/search",
                params=params,
                headers={"User-Agent": "FishMindAI/1.0 (contact: admin@fishmind.ai)"},
            ) as resp:
                if resp.status != 200:
                    logger.warning("Nominatim HTTP %s for %s", resp.status, city)
                    return None
                data = await resp.json()
        except aiohttp.ClientError as e:
            logger.warning("Nominatim network error for %s: %s", city, e)
            return None

    if not data:
        logger.info("Nominatim: no results for %s", city)
        return None

    top = data[0]
    address = top.get("address") or {}
    name = (
        address.get("city")
        or address.get("town")
        or address.get("village")
        or address.get("municipality")
        or city
    )
    country = address.get("country")
    if country and country not in _RU_COUNTRIES:
        logger.info("Nominatim gave non-RU result for %s: %s (%s)", city, name, country)
        return None

    loc = GeoLocation(
        name=name,
        latitude=float(top["lat"]),
        longitude=float(top["lon"]),
        country=country,
        admin1=address.get("state"),
    )
    logger.info("Geocode OK (Nominatim): %s -> %s (%s, %s)", city, loc.name, loc.admin1, loc.country)
    return loc


# ---------- Геокодинг ----------
async def geocode(city: str, count: int = 1) -> Optional[GeoLocation]:
    """
    Ищет координаты.
    1) Open-Meteo (быстро).
    2) Если пусто или страна не РФ/СНГ — Nominatim (кириллица).
    """
    for cand in _build_candidates(city):
        key = f"geo:{cand.lower()}:{count}"
        cached = _cache_get(key)
        if cached is not None:
            return cached  # type: ignore[return-value]

        params = {"name": cand, "count": count, "language": "ru", "format": "json"}
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            try:
                async with session.get(settings.weather_geocode_url, params=params) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json()
            except aiohttp.ClientError:
                continue

        results = data.get("results") or []
        if not results:
            continue

        r = results[0]
        country = r.get("country")
        if country and country not in _RU_COUNTRIES:
            logger.info(
                "Open-Meteo gave non-RU result for %s: %s (%s) — trying Nominatim",
                city, r.get("name"), country,
            )
            continue

        loc = GeoLocation(
            name=r.get("name", cand),
            latitude=float(r["latitude"]),
            longitude=float(r["longitude"]),
            country=country,
            admin1=r.get("admin1"),
        )
        _cache_set(key, loc)
        logger.info("Geocode OK (Open-Meteo): %s -> %s (%s, %s)", city, loc.name, loc.admin1, loc.country)
        return loc

    loc = await _geocode_nominatim(city)
    if loc is not None:
        _cache_set(f"geo:{city.lower()}:nominatim", loc)
        return loc

    logger.info("Geocode: city not found (both Open-Meteo and Nominatim): %s", city)
    return None


# ---------- Прогноз ----------
async def get_forecast(location: GeoLocation, date: str) -> Optional[WeatherForecast]:
    key = f"fc:{location.latitude:.4f}:{location.longitude:.4f}:{date}"
    cached = _cache_get(key)
    if cached is not None:
        return cached  # type: ignore[return-value]

    params = {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "daily": ",".join([
            "temperature_2m_max", "temperature_2m_min", "wind_speed_10m_max",
            "wind_direction_10m_dominant", "pressure_msl_mean",
            "precipitation_sum", "cloud_cover_mean", "weather_code",
        ]),
        "timezone": "auto",
        "start_date": date,
        "end_date": date,
    }
    timeout = aiohttp.ClientTimeout(total=15)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            async with session.get(settings.weather_forecast_url, params=params) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
        except aiohttp.ClientError:
            return None

    daily = data.get("daily") or {}
    if not daily or not daily.get("time"):
        return None

    def _first(key_name: str):
        arr = daily.get(key_name)
        if arr and len(arr) > 0:
            return arr[0]
        return None

    forecast = WeatherForecast(
        location=location, date=date,
        temperature_max=_first("temperature_2m_max"),
        temperature_min=_first("temperature_2m_min"),
        wind_speed_max=_first("wind_speed_10m_max"),
        wind_direction=_first("wind_direction_10m_dominant"),
        pressure=_first("pressure_msl_mean"),
        precipitation=_first("precipitation_sum"),
        cloud_cover=_first("cloud_cover_mean"),
        weather_code=_first("weather_code"),
        raw=data,
    )
    _cache_set(key, forecast)
    logger.info("Forecast OK: %s on %s", location.name, date)
    return forecast


def weather_code_to_text(code: Optional[int]) -> str:
    if code is None:
        return "нет данных"
    mapping = {
        0: "ясно", 1: "преимущественно ясно", 2: "переменная облачность", 3: "пасмурно",
        45: "туман", 48: "изморозь", 51: "слабая морось", 53: "морось", 55: "сильная морось",
        61: "слабый дождь", 63: "дождь", 65: "сильный дождь",
        71: "слабый снег", 73: "снег", 75: "сильный снег",
        80: "слабые ливни", 81: "ливни", 82: "сильные ливни",
        95: "гроза", 96: "гроза с градом", 99: "сильная гроза с градом",
    }
    return mapping.get(code, f"код {code}")


def wind_direction_to_text(deg: Optional[int]) -> str:
    if deg is None:
        return "нет данных"
    directions = ["С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ"]
    idx = int((deg % 360) / 45 + 0.5) % 8
    return f"{directions[idx]} ({deg}°)"


def format_forecast_for_ai(fc: WeatherForecast) -> str:
    loc = fc.location
    return (
        f"Погода в локации: {loc.name}"
        f"{' (' + loc.admin1 + ')' if loc.admin1 else ''}"
        f"{', ' + loc.country if loc.country else ''}\n"
        f"Дата: {fc.date}\n"
        f"Температура: от {fc.temperature_min}°C до {fc.temperature_max}°C\n"
        f"Ветер: {fc.wind_speed_max} км/ч, направление {wind_direction_to_text(fc.wind_direction)}\n"
        f"Давление: {fc.pressure} гПа\n"
        f"Осадки: {fc.precipitation} мм\n"
        f"Облачность: {fc.cloud_cover}%\n"
        f"Описание: {weather_code_to_text(fc.weather_code)}\n"
    )


async def get_weather_for_request(city: str, date: str) -> Optional[WeatherForecast]:
    loc = await geocode(city)
    if loc is None:
        return None
    return await get_forecast(loc, date)