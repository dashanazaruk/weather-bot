"""Погода і пошук міст.

Open-Meteo (https://open-meteo.com) — прогноз погоди і пошук міста за назвою.
Nominatim / OpenStreetMap — назва міста за координатами (для геолокації).
Обидва сервіси безкоштовні й не потребують API-ключа.
"""
from collections import Counter

import httpx

client = httpx.AsyncClient(
    timeout=10,
    headers={"User-Agent": "WeatherClothesBot/1.0 (coursework, LNU)"},
)

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"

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
    """Шукає місто за назвою (Open-Meteo Geocoding)."""
    data = await _get(GEOCODING_URL, name=query, count=1, language="uk", format="json")
    results = data.get("results")
    if not results:
        return None
    r = results[0]
    return {"name": r["name"], "country": r.get("country_code", ""), "lat": r["latitude"], "lon": r["longitude"]}


async def city_by_coords(lat: float, lon: float) -> dict | None:
    """Визначає місто за координатами (Nominatim, зворотний геокодинг)."""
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
    """Поточна погода + погодинний прогноз на сьогодні."""
    data = await _get(
        FORECAST_URL,
        latitude=lat,
        longitude=lon,
        current="temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        hourly="temperature_2m,apparent_temperature,precipitation_probability,weather_code,wind_speed_10m",
        wind_speed_unit="ms",
        timezone="auto",
        forecast_days=1,
    )
    return summarize_today(data)


def summarize_today(data: dict) -> dict:
    """Зводить відповідь API в один словник, з яким зручно працювати далі."""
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
    }
