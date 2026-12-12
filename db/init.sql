-- Схема бази даних для Telegram-бота прогнозу погоди
-- Виконується автоматично при першому запуску контейнера PostgreSQL

-- Користувачі бота
CREATE TABLE IF NOT EXISTS users (
    telegram_id            BIGINT PRIMARY KEY,          -- ID користувача в Telegram
    username               VARCHAR(64),
    first_name             VARCHAR(128),
    notifications_enabled  BOOLEAN     NOT NULL DEFAULT TRUE,  -- чи надсилати ранкове повідомлення о 6:30
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Міста (довідник; одне місто зберігається один раз, навіть якщо його додали багато користувачів)
CREATE TABLE IF NOT EXISTS cities (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(128)     NOT NULL,   -- назва міста
    country     CHAR(2)          NOT NULL,   -- код країни, напр. 'UA'
    latitude    NUMERIC(8, 5)    NOT NULL,
    longitude   NUMERIC(8, 5)    NOT NULL,
    UNIQUE (name, country)
);

-- Зв'язок "користувач - місто" (багато-до-багатьох)
CREATE TABLE IF NOT EXISTS user_cities (
    user_id     BIGINT  NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    city_id     INTEGER NOT NULL REFERENCES cities(id)         ON DELETE CASCADE,
    is_default  BOOLEAN NOT NULL DEFAULT FALSE,  -- основне місто для ранкової розсилки
    added_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, city_id)
);

-- У кожного користувача може бути лише ОДНЕ основне місто
CREATE UNIQUE INDEX IF NOT EXISTS one_default_city_per_user
    ON user_cities (user_id)
    WHERE is_default;
