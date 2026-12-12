"""Робота з базою даних PostgreSQL."""
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from bot import config

pool = AsyncConnectionPool(config.DB_CONNINFO, open=False, kwargs={"row_factory": dict_row})


async def open_pool() -> None:
    await pool.open()
    await pool.wait()


async def close_pool() -> None:
    await pool.close()

async def upsert_user(telegram_id: int, username: str | None, first_name: str | None) -> None:
    """Додає нового користувача або оновлює ім'я існуючого."""
    async with pool.connection() as conn:
        await conn.execute(
            """
            INSERT INTO users (telegram_id, username, first_name)
            VALUES (%s, %s, %s)
            ON CONFLICT (telegram_id) DO UPDATE
                SET username = EXCLUDED.username,
                    first_name = EXCLUDED.first_name
            """,
            (telegram_id, username, first_name),
        )


async def toggle_notifications(telegram_id: int) -> bool:
    """Вмикає/вимикає ранкове сповіщення. Повертає новий стан."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            UPDATE users SET notifications_enabled = NOT notifications_enabled
            WHERE telegram_id = %s
            RETURNING notifications_enabled
            """,
            (telegram_id,),
        )
        row = await cur.fetchone()
        return row["notifications_enabled"]

async def get_or_create_city(name: str, country: str, lat: float, lon: float) -> int:
    """Повертає id міста; якщо такого ще немає в довіднику, додає його."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            INSERT INTO cities (name, country, latitude, longitude)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (name, country) DO UPDATE SET name = EXCLUDED.name
            RETURNING id
            """,
            (name, country, lat, lon),
        )
        row = await cur.fetchone()
        return row["id"]

async def get_city(city_id: int) -> dict | None:
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT * FROM cities WHERE id = %s", (city_id,))
        return await cur.fetchone()

async def add_user_city(user_id: int, city_id: int) -> bool:
    """Зберігає місто користувачу. Перше збережене місто автоматично стає основним.
    Повертає False, якщо місто вже було в списку."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            INSERT INTO user_cities (user_id, city_id, is_default)
            VALUES (%s, %s, NOT EXISTS (
                SELECT 1 FROM user_cities WHERE user_id = %s AND is_default
            ))
            ON CONFLICT DO NOTHING
            """,
            (user_id, city_id, user_id),
        )
        return cur.rowcount > 0

async def list_user_cities(user_id: int) -> list[dict]:
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            SELECT c.id, c.name, c.country, c.latitude, c.longitude, uc.is_default
            FROM user_cities uc
            JOIN cities c ON c.id = uc.city_id
            WHERE uc.user_id = %s
            ORDER BY uc.is_default DESC, uc.added_at
            """,
            (user_id,),
        )
        return await cur.fetchall()

async def set_default_city(user_id: int, city_id: int) -> None:
    """Робить місто основним (для ранкової розсилки)."""
    async with pool.connection() as conn:
        await conn.execute(
            "UPDATE user_cities SET is_default = FALSE WHERE user_id = %s", (user_id,)
        )
        await conn.execute(
            "UPDATE user_cities SET is_default = TRUE WHERE user_id = %s AND city_id = %s",
            (user_id, city_id),
        )

async def remove_user_city(user_id: int, city_id: int) -> None:
    """Видаляє місто зі списку. Якщо воно було основним, основним стає найстаріше з решти."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            "DELETE FROM user_cities WHERE user_id = %s AND city_id = %s RETURNING is_default",
            (user_id, city_id),
        )
        row = await cur.fetchone()
        if row and row["is_default"]:
            await conn.execute(
                """
                UPDATE user_cities SET is_default = TRUE
                WHERE user_id = %s AND city_id = (
                    SELECT city_id FROM user_cities WHERE user_id = %s
                    ORDER BY added_at LIMIT 1
                )
                """,
                (user_id, user_id),
            )

async def get_morning_recipients() -> list[dict]:
    """Усі користувачі з увімкненим сповіщенням разом з їхнім основним містом."""
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            SELECT u.telegram_id, c.id AS city_id, c.name, c.latitude, c.longitude
            FROM users u
            JOIN user_cities uc ON uc.user_id = u.telegram_id AND uc.is_default
            JOIN cities c ON c.id = uc.city_id
            WHERE u.notifications_enabled
            """
        )
        return await cur.fetchall()
