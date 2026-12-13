import asyncio
import logging
import time
from collections import Counter
from datetime import date, timedelta

import httpx

logger = logging.getLogger(__name__)

async def _on_request(request: httpx.Request) -> None:
    request.extensions["started"] = time.perf_counter()

async def _on_response(response: httpx.Response) -> None:
    request = response.request
    elapsed = (time.perf_counter() - request.extensions.get("started", time.perf_counter())) * 1000
    logger.info("%s %s%s -> %d (%.0f мс)", request.method, request.url.host, request.url.path,
                response.status_code, elapsed)

client = httpx.AsyncClient(
    timeout=10,
    headers={"User-Agent": "WeatherClothesBot/1.0 (coursework, LNU)"},
    event_hooks={"request": [_on_request], "response": [_on_response]},
)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

HOURLY_VARS = "temperature_2m,apparent_temperature,precipitation_probability,weather_code,wind_speed_10m"
DAILY_VARS = "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max"
FORECAST_MAX_DAYS = 16

WEATHER_CODES = {
    0: "ясно", 1: "переважно ясно", 2: "мінлива хмарність", 3: "хмарно",
    45: "туман", 48: "туман з інеєм",
    51: "легка мряка", 53: "мряка", 55: "сильна мряка",
    56: "крижана мряка", 57: "крижана мряка",
    61: "невеликий дощ", 63: "дощ", 65: "сильний дощ",
    66: "крижаний дощ", 67: "крижаний дощ",
    71: "невеликий сніг", 73: "сніг", 75: "сильний сніг", 77: "снігова крупа",
    80: "невелика злива", 81: "злива", 82: "сильна злива",
    85: "невеликий снігопад", 86: "сильний снігопад",
    95: "гроза", 96: "гроза з градом", 99: "гроза з сильним градом",
}
RAIN_CODES = set(range(51, 68)) | {80, 81, 82, 95, 96, 99}
SNOW_CODES = {71, 73, 75, 77, 85, 86}


def describe(code: int) -> str:
    return WEATHER_CODES.get(code, "без опису")


async def _get(url: str, **params) -> dict:
    response = await client.get(url, params=params)
    response.raise_for_status()
    return response.json()


async def find_city(query: str) -> dict | None:
    data = await _get(GEOCODING_URL, name=query, count=1, language="uk", format="json")
    results = data.get("results")
    if not results:
        return None
    r = results[0]
    return {"name": r["name"], "country": r.get("country_code", ""), "lat": r["latitude"], "lon": r["longitude"]}


async def city_by_coords(lat: float, lon: float) -> dict | None:
    data = await _get(REVERSE_URL, lat=lat, lon=lon, format="json", zoom=10, **{"accept-language": "uk"})
    address = data.get("address", {})
    name = address.get("city") or address.get("town") or address.get("village") or address.get("municipality")
    if not name:
        return None
    return {
        "name": name,
        "country": address.get("country_code", "").upper(),
        "lat": float(data["lat"]),
        "lon": float(data["lon"]),
    }


async def get_today_weather(lat: float, lon: float) -> dict:
    data = await _get(
        FORECAST_URL,
        latitude=lat,
        longitude=lon,
        current="temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        hourly=HOURLY_VARS,
        wind_speed_unit="ms",
        timezone="auto",
        forecast_days=1,
    )
    return summarize_today(data)


def summarize_today(data: dict) -> dict:
    current = data["current"]
    hourly = data["hourly"]

    now_hour = current["time"][:13]
    idx = [i for i, t in enumerate(hourly["time"]) if t[:13] >= now_hour] or [len(hourly["time"]) - 1]

    temps = [current["temperature_2m"]] + [hourly["temperature_2m"][i] for i in idx]
    feels = [current["apparent_temperature"]] + [hourly["apparent_temperature"][i] for i in idx]
    winds = [current["wind_speed_10m"]] + [hourly["wind_speed_10m"][i] for i in idx]
    codes = [current["weather_code"]] + [hourly["weather_code"][i] for i in idx]
    pops = [hourly["precipitation_probability"][i] or 0 for i in idx]

    day_code = Counter(hourly["weather_code"][i] for i in idx).most_common(1)[0][0]

    return {
        "temp_now": current["temperature_2m"],
        "feels_now": current["apparent_temperature"],
        "description_now": describe(current["weather_code"]),
        "temp_min": min(temps),
        "temp_max": max(temps),
        "feels_min": min(feels),
        "feels_max": max(feels),
        "wind_max": max(winds),
        "pop": max(pops) / 100,
        "rain": any(c in RAIN_CODES for c in codes),
        "snow": any(c in SNOW_CODES for c in codes),
        "description_day": describe(day_code),
        "hourly": {
            "hours": [int(t[11:13]) for t in hourly["time"]],
            "temp": hourly["temperature_2m"],
            "feels": hourly["apparent_temperature"],
            "pop": [p or 0 for p in hourly["precipitation_probability"]],
        },
        "now_hour": int(current["time"][11:13]) + int(current["time"][14:16]) / 60,
    }


async def get_tomorrow_weather(lat: float, lon: float) -> dict:
    data = await _get(
        FORECAST_URL, latitude=lat, longitude=lon,
        hourly=HOURLY_VARS, wind_speed_unit="ms", timezone="auto", forecast_days=2,
    )
    return summarize_tomorrow(data)


def summarize_tomorrow(data: dict) -> dict:
    hourly = data["hourly"]
    tomorrow = hourly["time"][24][:10]
    idx = [i for i, t in enumerate(hourly["time"]) if t[:10] == tomorrow and 7 <= int(t[11:13]) <= 22]

    codes = [hourly["weather_code"][i] for i in idx]
    return {
        "date": date.fromisoformat(tomorrow),
        "temp_min": min(hourly["temperature_2m"][i] for i in idx),
        "temp_max": max(hourly["temperature_2m"][i] for i in idx),
        "feels_min": min(hourly["apparent_temperature"][i] for i in idx),
        "feels_max": max(hourly["apparent_temperature"][i] for i in idx),
        "wind_max": max(hourly["wind_speed_10m"][i] for i in idx),
        "pop": max(hourly["precipitation_probability"][i] or 0 for i in idx) / 100,
        "rain": any(c in RAIN_CODES for c in codes),
        "snow": any(c in SNOW_CODES for c in codes),
        "description_day": describe(Counter(codes).most_common(1)[0][0]),
    }


async def get_daily_forecast(lat: float, lon: float, days: int) -> list[dict]:
    data = await _get(
        FORECAST_URL, latitude=lat, longitude=lon,
        daily=DAILY_VARS, wind_speed_unit="ms", timezone="auto",
        forecast_days=min(days, FORECAST_MAX_DAYS),
    )
    return parse_daily(data)


def parse_daily(data: dict) -> list[dict]:
    d = data["daily"]
    return [
        {
            "date": date.fromisoformat(t),
            "code": d["weather_code"][i],
            "tmin": d["temperature_2m_min"][i],
            "tmax": d["temperature_2m_max"][i],
            "pop": (d["precipitation_probability_max"][i] or 0) / 100,
            "wind": d["wind_speed_10m_max"][i],
        }
        for i, t in enumerate(d["time"])
        if d["temperature_2m_max"][i] is not None
    ]


def _years_ago(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year - n)
    except ValueError:
        return d.replace(year=d.year - n, day=28)


async def get_month_outlook(lat: float, lon: float, years: int = 3) -> tuple[list[dict], list[dict]]:
    forecast = await get_daily_forecast(lat, lon, FORECAST_MAX_DAYS)

    start = (forecast[-1]["date"] if forecast else date.today()) + timedelta(days=1)
    end = start + timedelta(days=13)

    async def one_year(n: int) -> dict:
        return await _get(
            ARCHIVE_URL, latitude=lat, longitude=lon,
            start_date=_years_ago(start, n).isoformat(), end_date=_years_ago(end, n).isoformat(),
            daily="temperature_2m_max,temperature_2m_min,precipitation_sum", timezone="auto",
        )

    history = await asyncio.gather(*(one_year(n) for n in range(1, years + 1)))
    return forecast, summarize_climate(history, start)


def summarize_climate(history: list[dict], start: date) -> list[dict]:
    weeks = []
    for w in range(2):
        tmin, tmax, rainy_days = [], [], 0
        for year in history:
            d = year["daily"]
            for i in range(w * 7, min(w * 7 + 7, len(d["time"]))):
                if d["temperature_2m_min"][i] is not None:
                    tmin.append(d["temperature_2m_min"][i])
                    tmax.append(d["temperature_2m_max"][i])
                if (d["precipitation_sum"][i] or 0) >= 1:
                    rainy_days += 1
        if tmin:
            weeks.append({
                "start": start + timedelta(days=w * 7),
                "end": start + timedelta(days=w * 7 + 6),
                "tmin": sum(tmin) / len(tmin),
                "tmax": sum(tmax) / len(tmax),
                "rainy_days": round(rainy_days / len(history)),
            })
    return weeks
