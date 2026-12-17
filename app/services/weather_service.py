"""
Погодный сервис.
- Геокодинг: Nominatim (OSM) основной + Open-Meteo fallback.
- Прогноз: Open-Meteo.
- Водоёмы рядом: Overpass API (OSM) с retry, кэшем 24ч, расстояниями.
- Универсально для любого города/деревни России (и СНГ).
"""
from __future__ import annotations

import asyncio
import json as _json
import logging
import math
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
_OVERPASS_CACHE: dict[str, tuple[float, list[tuple[str, float]]]] = {}
_OVERPASS_TTL = 86400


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


def _overpass_cache_get(key: str) -> Optional[list[tuple[str, float]]]:
    item = _OVERPASS_CACHE.get(key)
    if item is None:
        return None
    ts, value = item
    if time.time() - ts > _OVERPASS_TTL:
        _OVERPASS_CACHE.pop(key, None)
        return None
    return value


def _overpass_cache_set(key: str, value: list[tuple[str, float]]) -> None:
    _OVERPASS_CACHE[key] = (time.time(), value)


_CITY_ALIASES: dict[str, str] = {
    "питер": "Санкт-Петербург",
    "питере": "Санкт-Петербург",
    "спб": "Санкт-Петербург",
    "мск": "Москва",
    "екб": "Екатеринбург",
    "нск": "Новосибирск",
}

_RU_COUNTRIES = {
    "Россия", "Russia",
    "Беларусь", "Belarus",
    "Казахстан", "Kazakhstan",
}


def _normalize_city(city: str) -> str:
    low = city.strip().lower()
    return _CITY_ALIASES.get(low, city.strip())


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# ---------- Nominatim ----------
async def _geocode_nominatim(city: str) -> Optional[GeoLocation]:
    params = {
        "q": city,
        "format": "jsonv2",
        "limit": 1,
        "addressdetails": 1,
        "accept-language": "ru",
        "countrycodes": "ru,by,kz",
    }
    timeout = aiohttp.ClientTimeout(total=12)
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
        or address.get("hamlet")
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


# ---------- Open-Meteo ----------
async def _geocode_open_meteo(city: str) -> Optional[GeoLocation]:
    params = {"name": city, "count": 1, "language": "ru", "format": "json"}
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            async with session.get(settings.weather_geocode_url, params=params) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
        except aiohttp.ClientError:
            return None

    results = data.get("results") or []
    if not results:
        return None

    r = results[0]
    country = r.get("country")
    if country and country not in _RU_COUNTRIES:
        logger.info("Open-Meteo gave non-RU result for %s: %s (%s)", city, r.get("name"), country)
        return None

    loc = GeoLocation(
        name=r.get("name", city),
        latitude=float(r["latitude"]),
        longitude=float(r["longitude"]),
        country=country,
        admin1=r.get("admin1"),
    )
    logger.info("Geocode OK (Open-Meteo): %s -> %s (%s, %s)", city, loc.name, loc.admin1, loc.country)
    return loc


async def geocode(city: str, count: int = 1) -> Optional[GeoLocation]:
    norm = _normalize_city(city)

    key = f"geo:{norm.lower()}:nominatim"
    cached = _cache_get(key)
    if cached is not None:
        return cached  # type: ignore[return-value]

    loc = await _geocode_nominatim(norm)
    if loc is not None:
        _cache_set(key, loc)
        return loc

    key2 = f"geo:{norm.lower()}:openmeteo"
    cached2 = _cache_get(key2)
    if cached2 is not None:
        return cached2  # type: ignore[return-value]

    loc = await _geocode_open_meteo(norm)
    if loc is not None:
        _cache_set(key2, loc)
        return loc

    logger.info("Geocode: city not found (both Nominatim and Open-Meteo): %s", city)
    return None


# ---------- Overpass: водоёмы рядом с расстоянием ----------
async def get_waterbodies_near(
    lat: float, lon: float, radius_km: int = 50
) -> list[tuple[str, float]]:
    """
    Ищет водоёмы рядом с координатами через Overpass API (OSM).
    Кэш 24 часа. Retry (2 попытки) на каждый хост.
    Хосты: VK Maps (Россия, без лимитов), overpass-api.de, private.coffee, kumi.systems.
    """
    cache_key = f"wb:{lat:.3f}:{lon:.3f}:{radius_km}"
    cached = _overpass_cache_get(cache_key)
    if cached is not None:
        return cached

    radius_m = radius_km * 1000
    query = f"""
    [out:json][timeout:10];
    (
      node["natural"="water"](around:{radius_m},{lat},{lon});
      way["natural"="water"](around:{radius_m},{lat},{lon});
      relation["natural"="water"](around:{radius_m},{lat},{lon});
      way["waterway"="river"](around:{radius_m},{lat},{lon});
      relation["waterway"="river"](around:{radius_m},{lat},{lon});
      way["landuse"="reservoir"](around:{radius_m},{lat},{lon});
    );
    out center tags 20;
    """
    hosts = [
        ("https://maps.mail.ru/osm/tools/overpass/api/interpreter", 20),
        ("https://overpass-api.de/api/interpreter", 12),
        ("https://overpass.private.coffee/api/interpreter", 12),
        ("https://overpass.kumi.systems/api/interpreter", 12),
    ]
    data = None

    for host, timeout_total in hosts:
        for attempt in range(2):
            timeout = aiohttp.ClientTimeout(total=timeout_total)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                try:
                    async with session.post(
                        host,
                        data={"data": query},
                        headers={"User-Agent": "FishMindAI/1.0 (contact: admin@fishmind.ai)"},
                    ) as resp:
                        if resp.status != 200:
                            logger.warning("Overpass %s HTTP %s (attempt %d)", host, resp.status, attempt + 1)
                            await asyncio.sleep(1 + attempt)
                            continue
                        text = await resp.text()
                        if not text.lstrip().startswith("{"):
                            logger.warning("Overpass %s non-JSON (attempt %d)", host, attempt + 1)
                            await asyncio.sleep(1 + attempt)
                            continue
                        data = _json.loads(text)
                        break
                except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                    logger.warning("Overpass %s error: %s (attempt %d)", host, e, attempt + 1)
                    await asyncio.sleep(1 + attempt)
                    continue
            if data:
                break
        if data:
            break

    if not data:
        logger.warning("Overpass: all hosts failed")
        return []

    result: list[tuple[str, float]] = []
    seen: set[str] = set()
    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        name = tags.get("name") or tags.get("name:ru")
        if not name or name in seen:
            continue
        seen.add(name)

        if "lat" in el and "lon" in el:
            wlat, wlon = float(el["lat"]), float(el["lon"])
        elif "center" in el:
            wlat, wlon = float(el["center"]["lat"]), float(el["center"]["lon"])
        else:
            continue

        dist_km = _haversine_km(lat, lon, wlat, wlon)
        result.append((name, round(dist_km, 1)))

    result.sort(key=lambda x: x[1])
    result = result[:10]
    _overpass_cache_set(cache_key, result)
    logger.info("Overpass found %d waterbodies near (%.4f, %.4f)", len(result), lat, lon)
    return result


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