"""Тексти повідомлень бота."""
from html import escape

from bot.clothing import recommend

HELP_TEXT = (
    "Я показую погоду і підказую, що вдягти 👕\n\n"
    "• Напиши назву міста — і я покажу погоду на сьогодні\n"
    "• 📍 Погода тут — погода за твоєю геолокацією\n"
    "• 🏙 Мої міста — збережені міста; ⭐ позначає основне\n"
    "• 🔔 Ранкове сповіщення — щодня о 6:30 прогноз для основного міста\n\n"
    "Команди: /start, /help, /morning (надіслати ранкове повідомлення зараз)"
)


def _t(value: float) -> str:
    return f"{round(value):+d}°C".replace("+0", "0")


def format_weather(city_name: str, w: dict) -> str:
    lines = [
        f"🌤 <b>{escape(city_name)}</b> — сьогодні",
        "",
        f"Зараз: {_t(w['temp_now'])} (відчувається як {_t(w['feels_now'])}), {w['description_now']}",
        f"Протягом дня: від {_t(w['temp_min'])} до {_t(w['temp_max'])}, {w['description_day']}",
        f"💨 Вітер до {round(w['wind_max'])} м/с  ·  ☔ Опади: {round(w['pop'] * 100)}%",
        "",
        "👕 <b>Що вдягти:</b>",
    ]
    lines += [f"• {tip}" for tip in recommend(w)]
    return "\n".join(lines)
