import asyncio
import logging
import re
from html import escape

from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bot import config, db, weather_api
from bot.chart import render_hourly_chart
from bot.messages import HELP_TEXT, format_daily, format_month, format_tomorrow, format_weather

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

BTN_LOCATION = "📍 Погода тут"
BTN_CITIES = "🏙 Мої міста"
BTN_NOTIFY = "🔔 Ранкове сповіщення"
BTN_HELP = "ℹ️ Допомога"
BTN_TOMORROW = "📅 Завтра"
BTN_10DAYS = "🗓 10 днів"
BTN_MONTH = "📆 Місяць"

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        [KeyboardButton(BTN_LOCATION, request_location=True)],
        [BTN_TOMORROW, BTN_10DAYS, BTN_MONTH],
        [BTN_CITIES, BTN_NOTIFY],
        [BTN_HELP],
    ],
    resize_keyboard=True,
)


def button(text: str) -> filters.MessageFilter:
    return filters.Regex(f"^{re.escape(text)}$")


async def register(update: Update) -> None:
    user = update.effective_user
    await db.upsert_user(user.id, user.username, user.first_name)


def forecast_row(city_id: int) -> list[InlineKeyboardButton]:
    return [
        InlineKeyboardButton("Завтра", callback_data=f"tmr:{city_id}"),
        InlineKeyboardButton("10 днів", callback_data=f"d10:{city_id}"),
        InlineKeyboardButton("Місяць", callback_data=f"m30:{city_id}"),
    ]


def forecast_buttons(city_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([forecast_row(city_id)])


def save_button(city_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [forecast_row(city_id), [InlineKeyboardButton("➕ Зберегти місто", callback_data=f"save:{city_id}")]]
    )


async def forecast_text(kind: str, city: dict) -> str:
    lat, lon = float(city["latitude"]), float(city["longitude"])
    if kind == "tmr":
        return format_tomorrow(city["name"], await weather_api.get_tomorrow_weather(lat, lon))
    if kind == "d10":
        return format_daily(city["name"], await weather_api.get_daily_forecast(lat, lon, 10))
    days, climate = await weather_api.get_month_outlook(lat, lon)
    return format_month(city["name"], days, climate)


async def default_city(user_id: int) -> dict | None:
    cities = await db.list_user_cities(user_id)
    return next((c for c in cities if c["is_default"]), None)


async def make_chart(w: dict) -> bytes | None:
    try:
        return await asyncio.to_thread(render_hourly_chart, w["hourly"], w["now_hour"])
    except Exception:
        logger.exception("Не вдалося намалювати графік")
        return None


async def send_today(
    bot, chat_id: int, city_name: str, w: dict,
    reply_markup: InlineKeyboardMarkup | None = None, greeting: str = "", chart: bytes | None = None,
) -> None:
    text = greeting + format_weather(city_name, w)
    if chart is None:
        chart = await make_chart(w)
    if chart and len(text) <= 1024:
        await bot.send_photo(chat_id, chart, caption=text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)
    else:
        await bot.send_message(chat_id, text, reply_markup=reply_markup, parse_mode=ParseMode.HTML)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await register(update)
    name = escape(update.effective_user.first_name or "")
    await update.message.reply_text(
        f"Привіт, {name}! 👋\n\n{HELP_TEXT}",
        reply_markup=MAIN_KEYBOARD,
        parse_mode=ParseMode.HTML,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(HELP_TEXT, reply_markup=MAIN_KEYBOARD)


async def morning_now(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    default = await default_city(update.effective_user.id)
    if not default:
        await update.message.reply_text("Спершу збережи хоча б одне місто 🏙")
        return
    w = await weather_api.get_today_weather(float(default["latitude"]), float(default["longitude"]))
    await send_today(
        context.bot, update.effective_chat.id, default["name"], w,
        reply_markup=forecast_buttons(default["id"]), greeting="Доброго ранку! ☀️\n\n",
    )


FORECAST_TITLES = {"tmr": "на завтра", "d10": "на 10 днів", "m30": "на місяць"}


async def forecast_for_default(update: Update, kind: str) -> None:
    await register(update)
    cities = await db.list_user_cities(update.effective_user.id)

    if not cities:
        await update.message.reply_text(
            "Спершу збережи місто 🏙\nНапиши його назву і натисни «➕ Зберегти місто»."
        )
        return

    if len(cities) == 1:
        city = cities[0]
        await update.message.reply_text(
            await forecast_text(kind, city), reply_markup=forecast_buttons(city["id"]), parse_mode=ParseMode.HTML
        )
        return

    rows = [
        [InlineKeyboardButton(("⭐ " if c["is_default"] else "") + c["name"], callback_data=f"{kind}:{c['id']}")]
        for c in cities
    ]
    await update.message.reply_text(
        f"Для якого міста показати прогноз {FORECAST_TITLES[kind]}?", reply_markup=InlineKeyboardMarkup(rows)
    )


async def tomorrow_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await forecast_for_default(update, "tmr")


async def ten_days_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await forecast_for_default(update, "d10")


async def month_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await forecast_for_default(update, "m30")


async def city_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await register(update)
    city = await weather_api.find_city(update.message.text.strip())
    if not city:
        await update.message.reply_text("Місто не знайдено 🤔 Перевір назву і спробуй ще раз.")
        return
    city_id = await db.get_or_create_city(city["name"], city["country"], city["lat"], city["lon"])
    w = await weather_api.get_today_weather(city["lat"], city["lon"])
    await send_today(context.bot, update.effective_chat.id, city["name"], w, reply_markup=save_button(city_id))


async def location_weather(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await register(update)
    loc = update.message.location
    w = await weather_api.get_today_weather(loc.latitude, loc.longitude)
    city = await weather_api.city_by_coords(loc.latitude, loc.longitude)

    if city:
        city_id = await db.get_or_create_city(city["name"], city["country"], city["lat"], city["lon"])
        await send_today(context.bot, update.effective_chat.id, city["name"], w, reply_markup=save_button(city_id))
    else:
        await send_today(context.bot, update.effective_chat.id, "Твоє місце", w)


async def cities_view(user_id: int) -> tuple[str, InlineKeyboardMarkup | None]:
    cities = await db.list_user_cities(user_id)
    if not cities:
        return "У тебе ще немає збережених міст.\nНапиши назву міста, щоб знайти його 🔎", None

    rows = [
        [
            InlineKeyboardButton(("⭐ " if c["is_default"] else "") + c["name"], callback_data=f"w:{c['id']}"),
            InlineKeyboardButton("⭐", callback_data=f"def:{c['id']}"),
            InlineKeyboardButton("🗑", callback_data=f"del:{c['id']}"),
        ]
        for c in cities
    ]
    text = (
        "🏙 Твої міста\n\n"
        "Натисни на назву — побачиш погоду.\n"
        "⭐ — зробити основним (для ранкового сповіщення)\n"
        "🗑 — видалити"
    )
    return text, InlineKeyboardMarkup(rows)


async def my_cities(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await register(update)
    text, markup = await cities_view(update.effective_user.id)
    await update.message.reply_text(text, reply_markup=markup)


async def toggle_notify(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await register(update)
    enabled = await db.toggle_notifications(update.effective_user.id)
    time_str = config.NOTIFY_TIME.strftime("%H:%M")
    if enabled:
        text = f"🔔 Ранкове сповіщення увімкнено. Щодня о {time_str} я надсилатиму прогноз для основного міста."
        if not await db.list_user_cities(update.effective_user.id):
            text += "\n\nАле спершу збережи хоча б одне місто 🏙"
    else:
        text = "🔕 Ранкове сповіщення вимкнено."
    await update.message.reply_text(text)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    action, city_id = query.data.split(":")
    city_id = int(city_id)
    user_id = query.from_user.id

    if action == "save":
        await register(update)
        added = await db.add_user_city(user_id, city_id)
        await query.answer("✅ Місто збережено" if added else "Це місто вже є у твоєму списку")
        await query.edit_message_reply_markup(forecast_buttons(city_id))

    elif action == "w":
        await query.answer()
        city = await db.get_city(city_id)
        w = await weather_api.get_today_weather(float(city["latitude"]), float(city["longitude"]))
        await send_today(context.bot, query.message.chat_id, city["name"], w, reply_markup=forecast_buttons(city_id))

    elif action in ("tmr", "d10", "m30"):
        await query.answer()
        city = await db.get_city(city_id)
        text = await forecast_text(action, city)
        await query.message.reply_text(text, reply_markup=forecast_buttons(city_id), parse_mode=ParseMode.HTML)

    elif action in ("def", "del"):
        if action == "def":
            await db.set_default_city(user_id, city_id)
            await query.answer("⭐ Тепер це основне місто")
        else:
            await db.remove_user_city(user_id, city_id)
            await query.answer("🗑 Місто видалено")
        text, markup = await cities_view(user_id)
        try:
            await query.edit_message_text(text, reply_markup=markup)
        except BadRequest as e:
            if "not modified" not in str(e):
                raise


async def send_morning(context: ContextTypes.DEFAULT_TYPE) -> None:
    recipients = await db.get_morning_recipients()
    logger.info("Ранкова розсилка: %d користувачів", len(recipients))
    cache: dict[int, tuple[dict, bytes | None]] = {}

    for r in recipients:
        try:
            if r["city_id"] not in cache:
                w = await weather_api.get_today_weather(float(r["latitude"]), float(r["longitude"]))
                cache[r["city_id"]] = (w, await make_chart(w))
            w, chart = cache[r["city_id"]]
            await send_today(
                context.bot, r["telegram_id"], r["name"], w,
                reply_markup=forecast_buttons(r["city_id"]), greeting="Доброго ранку! ☀️\n\n", chart=chart,
            )
        except Forbidden:
            logger.info("Користувач %s заблокував бота", r["telegram_id"])
        except Exception:
            logger.exception("Не вдалося надіслати повідомлення %s", r["telegram_id"])
        await asyncio.sleep(0.05)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Помилка під час обробки", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message:
        await update.effective_message.reply_text("😕 Щось пішло не так. Спробуй, будь ласка, пізніше.")


async def on_startup(app: Application) -> None:
    await db.open_pool()
    await app.bot.set_my_commands(
        [
            BotCommand("start", "Почати роботу"),
            BotCommand("help", "Що вміє бот"),
            BotCommand("morning", "Ранкове повідомлення зараз"),
        ]
    )
    logger.info("Бот запущено. Розсилка щодня о %s", config.NOTIFY_TIME.strftime("%H:%M %Z"))


async def on_shutdown(app: Application) -> None:
    await db.close_pool()
    await weather_api.client.aclose()


def main() -> None:
    app = (
        Application.builder()
        .token(config.TELEGRAM_TOKEN)
        .post_init(on_startup)
        .post_shutdown(on_shutdown)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("morning", morning_now))
    app.add_handler(MessageHandler(filters.LOCATION, location_weather))
    app.add_handler(MessageHandler(button(BTN_CITIES), my_cities))
    app.add_handler(MessageHandler(button(BTN_NOTIFY), toggle_notify))
    app.add_handler(MessageHandler(button(BTN_HELP), help_command))
    app.add_handler(MessageHandler(button(BTN_TOMORROW), tomorrow_button))
    app.add_handler(MessageHandler(button(BTN_10DAYS), ten_days_button))
    app.add_handler(MessageHandler(button(BTN_MONTH), month_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, city_search))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_error_handler(on_error)

    app.job_queue.run_daily(send_morning, time=config.NOTIFY_TIME, name="morning")

    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
