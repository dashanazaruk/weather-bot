"""Налаштування бота. Усі секрети беруться з файлу .env."""
import os
from datetime import time
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

load_dotenv()

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]

DB_CONNINFO = make_conninfo(
    host=os.getenv("DB_HOST", "localhost"),
    port=os.getenv("DB_PORT", "5432"),
    dbname=os.environ["POSTGRES_DB"],
    user=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
)

TIMEZONE = ZoneInfo(os.getenv("TIMEZONE", "Europe/Kyiv"))

_hour, _minute = map(int, os.getenv("NOTIFY_TIME", "06:30").split(":"))
NOTIFY_TIME = time(hour=_hour, minute=_minute, tzinfo=TIMEZONE)
