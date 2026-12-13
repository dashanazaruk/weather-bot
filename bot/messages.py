from datetime import date
from html import escape

from bot.clothing import recommend
from bot.weather_api import RAIN_CODES, SNOW_CODES

HELP_TEXT = (
    "Я показую погоду і підказую, що вдягти 👕\n\n"
    "• Напиши назву міста — і я покажу погоду на сьогодні з погодинним графіком\n"
    "• 📅 Завтра, 🗓 7 днів, 📆 16 днів — прогноз для збережених міст\n"
    "  (якщо міст кілька, бот запитає, яке показати)\n"
    "• 📍 Погода тут — погода за твоєю геолокацією\n"
    "• 🏙 Мої міста — збережені міста; ⭐ позначає основне\n"
    "• 🔔 Ранкове сповіщення — щодня о 6:30 прогноз для основного міста\n\n"
    "Команди: /start, /help, /morning (надіслати ранкове повідомлення зараз)"
)

WEEKDAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "нд"]


def _t(value: float) -> str:
    return f"{round(value):+d}°C".replace("+0", "0")


def _range(tmin: float, tmax: float) -> str:
    return f"{round(tmin):+d}…{round(tmax):+d}°C".replace("+0", "0")


def _day(d: date) -> str:
    return f"{WEEKDAYS[d.weekday()]} {d:%d.%m}"


def _emoji(code: int) -> str:
    if code == 0:
        return "☀️"
    if code in (1, 2):
        return "🌤"
    if code == 3:
        return "☁️"
    if code in (45, 48):
        return "🌫"
    if code >= 95:
        return "⛈"
    if code in SNOW_CODES:
        return "🌨"
    if code in RAIN_CODES:
        return "🌧"
    return "🌡"


def _clothing(w: dict) -> list[str]:
    return ["", "👕 <b>Що вдягти:</b>"] + [f"• {tip}" for tip in recommend(w)]


def format_weather(city_name: str, w: dict) -> str:
    lines = [
        f"🌤 <b>{escape(city_name)}</b> — сьогодні",
        "",
        f"Зараз: {_t(w['temp_now'])} (відчувається як {_t(w['feels_now'])}), {w['description_now']}",
        f"Протягом дня: від {_t(w['temp_min'])} до {_t(w['temp_max'])}, {w['description_day']}",
        f"💨 Вітер до {round(w['wind_max'])} м/с  ·  ☔ Опади: {round(w['pop'] * 100)}%",
    ]
    return "\n".join(lines + _clothing(w))


def format_tomorrow(city_name: str, w: dict) -> str:
    lines = [
        f"🌤 <b>{escape(city_name)}</b> — завтра, {_day(w['date'])}",
        "",
        f"Вдень: від {_t(w['temp_min'])} до {_t(w['temp_max'])}, {w['description_day']}",
        f"Відчувається як: від {_t(w['feels_min'])} до {_t(w['feels_max'])}",
        f"💨 Вітер до {round(w['wind_max'])} м/с  ·  ☔ Опади: {round(w['pop'] * 100)}%",
    ]
    return "\n".join(lines + _clothing(w))


def _daily_lines(days: list[dict]) -> list[str]:
    lines = []
    for d in days:
        line = f"{_day(d['date'])}  {_emoji(d['code'])}  {_range(d['tmin'], d['tmax'])}"
        if d["pop"] >= 0.3:
            line += f"  ☔ {round(d['pop'] * 100)}%"
        lines.append(line)
    return lines


def format_daily(city_name: str, days: list[dict]) -> str:
    header = [f"📅 <b>{escape(city_name)}</b> — прогноз на {len(days)} днів", ""]
    return "\n".join(header + _daily_lines(days))


def format_month(city_name: str, days: list[dict], climate: list[dict]) -> str:
    lines = [
        f"🗓 <b>{escape(city_name)}</b> — погода на місяць",
        "",
        f"<b>Прогноз на {len(days)} днів:</b>",
        *_daily_lines(days),
    ]
    if climate:
        lines += ["", "<b>Далі — орієнтовно, за даними попередніх років:</b>"]
        for week in climate:
            lines.append(
                f"{week['start']:%d.%m}–{week['end']:%d.%m}: зазвичай {_range(week['tmin'], week['tmax'])}, "
                f"днів з опадами ~{week['rainy_days']}"
            )
        lines += [
            "",
            "<i>Точний прогноз погоди можливий лише приблизно на 2 тижні вперед, "
            "тому для решти місяця показано кліматичну норму.</i>",
        ]
    return "\n".join(lines)
