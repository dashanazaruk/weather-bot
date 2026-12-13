CREATE TABLE IF NOT EXISTS users (
    telegram_id            BIGINT PRIMARY KEY,
    username               VARCHAR(64),
    first_name             VARCHAR(128),
    notifications_enabled  BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS cities (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(128)     NOT NULL,
    country     CHAR(2)          NOT NULL,
    latitude    NUMERIC(8, 5)    NOT NULL,
    longitude   NUMERIC(8, 5)    NOT NULL,
    UNIQUE (name, country),
    CONSTRAINT cities_latitude_check CHECK (latitude BETWEEN -90 AND 90),
    CONSTRAINT cities_longitude_check CHECK (longitude BETWEEN -180 AND 180)
);

CREATE TABLE IF NOT EXISTS user_cities (
    user_id     BIGINT  NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    city_id     INTEGER NOT NULL REFERENCES cities(id) ON DELETE CASCADE,
    is_default  BOOLEAN NOT NULL DEFAULT FALSE,
    added_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, city_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS one_default_city_per_user
    ON user_cities (user_id)
    WHERE is_default;
