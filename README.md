# Погода | Що вдягти? — Telegram-бот

Бот показує прогноз погоди на сьогодні та рекомендує, що вдягти.
Щоранку о 6:30 надсилає прогноз для основного міста користувача.

## Технології
Python 3.12 · python-telegram-bot · Open-Meteo API · Nominatim (OpenStreetMap) · PostgreSQL 16 · Docker Compose

## Структура
```
bot/
  main.py         — команди, кнопки, щоденна розсилка
  config.py       — налаштування з .env
  db.py           — робота з PostgreSQL
  weather_api.py  — погода (Open-Meteo) і пошук міст
  clothing.py     — алгоритм рекомендацій одягу
  messages.py     — тексти повідомлень
db/init.sql       — схема бази даних
```

## Запуск
1. Скопіювати `.env.example` у `.env` і заповнити токен бота і пароль бази.
2. Запустити:
   ```
   docker compose up --build
   ```
3. Зупинити: `Ctrl+C` або `docker compose down`.

## Запуск з PyCharm (для розробки)
1. Запустити лише базу: `docker compose up db`
2. Встановити бібліотеки: `pip install -r requirements.txt`
3. Запустити модуль `bot.main` (Run → Edit Configurations → Module name: `bot.main`).
