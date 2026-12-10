"""
Погодный сервис Open-Meteo.
- Геокодинг: geocoding-api.open-meteo.com/v1/search
- Прогноз: api.open-meteo.com/v1/forecast
- Кэш в памяти (без Redis, по ТЗ), TTL из настроек.
- Отдельный адаптер — легко заменить провайдера.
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
    """Ошибка погодного сервиса."""


@dataclass
class GeoLocation:
    name: str
    latitude: float
    longitude: float
    country: Optional[str] = None
    admin1: Optional[str] = None  # регион/область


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


# ---------- Кэш в памяти ----------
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


# ---------- Геокодинг ----------
async def geocode(city: str, count: int = 1) -> Optional[GeoLocation]:
    """
    Ищет координаты по названию населённого пункта.
    Возвращает GeoLocation или None.
    """
    key = f"geo:{city.lower()}:{count}"
    cached = _cache_get(key)
    if cached is not None:
        return cached  # type: ignore[return-value]

    params = {
        "name": city,
        "count": count,
        "language": "ru",
        "format": "json",
    }
    timeout = aiohttp.ClientTimeout(total=10)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            async with session.get(settings.weather_geocode_url, params=params) as resp:
                if resp.status != 200:
                    logger.warning("Geocode failed: %s", resp.status)
                    return None
                data = await resp.json()
        except aiohttp.ClientError as e:
            logger.warning("Geocode network error: %s", e)
            return None

    results = data.get("results") or []
    if not results:
        return None

    r = results[0]
    loc = GeoLocation(
        name=r.get("name", city),
        latitude=float(r["latitude"]),
        longitude=float(r["longitude"]),
        country=r.get("country"),
        admin1=r.get("admin1"),
    )
    _cache_set(key, loc)
    return loc


# ---------- Прогноз ----------
async def get_forecast(location: GeoLocation, date: str) -> Optional[WeatherForecast]:
    """
    Получает прогноз на дату (YYYY-MM-DD) для координат.
    Использует daily-параметры Open-Meteo.
    """
    key = f"fc:{location.latitude:.4f}:{location.longitude:.4f}:{date}"
    cached = _cache_get(key)
    if cached is not None:
        return cached  # type: ignore[return-value]

    params = {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "daily": ",".join([
            "temperature_2m_max",
            "temperature_2m_min",
            "wind_speed_10m_max",
            "wind_direction_10m_dominant",
            "pressure_msl_mean",
            "precipitation_sum",
            "cloud_cover_mean",
            "weather_code",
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
                    logger.warning("Forecast failed: %s", resp.status)
                    return None
                data = await resp.json()
        except aiohttp.ClientError as e:
            logger.warning("Forecast network error: %s", e)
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
        location=location,
        date=date,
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
    return forecast


# ---------- Сборка текстового блока для AI ----------
def weather_code_to_text(code: Optional[int]) -> str:
    """Расшифровка WMO weather code (Open-Meteo)."""
    if code is None:
        return "нет данных"
    mapping = {
        0: "ясно",
        1: "преимущественно ясно",
        2: "переменная облачность",
        3: "пасмурно",
        45: "туман",
        48: "изморозь",
        51: "слабая морось",
        53: "морось",
        55: "сильная морось",
        61: "слабый дождь",
        63: "дождь",
        65: "сильный дождь",
        71: "слабый снег",
        73: "снег",
        75: "сильный снег",
        80: "слабые ливни",
        81: "ливни",
        82: "сильные ливни",
        95: "гроза",
        96: "гроза с градом",
        99: "сильная гроза с градом",
    }
    return mapping.get(code, f"код {code}")


def wind_direction_to_text(deg: Optional[int]) -> str:
    if deg is None:
        return "нет данных"
    directions = ["С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ"]
    idx = int((deg % 360) / 45 + 0.5) % 8
    return f"{directions[idx]} ({deg}°)"


def format_forecast_for_ai(fc: WeatherForecast) -> str:
    """Формирует текстовый блок с погодой для вставки в промпт."""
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


async def get_weather_for_request(
    city: str, date: str
) -> Optional[WeatherForecast]:
    """
    Удобная обёртка: геокодинг + прогноз.
    Возвращает None, если данные не получены.
    """
    loc = await geocode(city)
    if loc is None:
        logger.info("Weather: city not found: %s", city)
        return None
    return await get_forecast(loc, date)