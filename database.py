# -*- coding: utf-8 -*-
"""
================================================================================
# ЧЕК-ЛИСТ ПЕРЕД ОТПРАВКОЙ (ОБЯЗАТЕЛЬНО ВЫПОЛНИТЬ!)
# ================================================================================
# [x] 1. Обновить версию файла в заголовке (v.018)
# [x] 2. Обновить версию в CHANGELOG.md
# ================================================================================
================================================================================
# JobGen Database v.018 — Подключение к SQLite и операции с БД
# ============================================================================
#
# Назначение:
# — Асинхронное подключение к SQLite через aiosqlite
# — CRUD операции для пользователей, сообщений, платежей
# — Новое: функция save_user() всегда обновляет username (исправлен баг с None)
#
#=============================================================================
"""

import logging
import os
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

logger = logging.getLogger(__name__)

# =============================================================================
# 1. КОНФИГУРАЦИЯ ПОДКЛЮЧЕНИЯ
# =============================================================================

# derive defaults relative to project directory
BASE_DIR = Path(__file__).parent
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "jobgen_bot.db"))
CHAT_HISTORY_DB_PATH = os.getenv("CHAT_HISTORY_DB_PATH", str(BASE_DIR / "chat_history.db"))

# Глобальные соединения
_db_connection = None
_chat_history_connection = None


async def init_db_connection() -> aiosqlite.Connection:
    """
    Инициализирует соединение с локальной SQLite.
    
    Returns:
        Connection: Соединение aiosqlite
    """
    global _db_connection
    
    if _db_connection is None:
        _db_connection = await aiosqlite.connect(DB_PATH, timeout=30)
        # Включаем foreign keys
        await _db_connection.execute("PRAGMA foreign_keys = ON")
        # Режим WAL для лучшей производительности
        await _db_connection.execute("PRAGMA journal_mode=WAL")
        logger.info(f"[database] Соединение с SQLite создано: {DB_PATH}")
    
    return _db_connection


async def init_chat_history_connection() -> aiosqlite.Connection:
    """
    Инициализирует соединение с центральной БД истории чатов.
    
    Returns:
        Connection: Соединение aiosqlite
    """
    global _chat_history_connection
    
    if _chat_history_connection is None:
        _chat_history_connection = await aiosqlite.connect(CHAT_HISTORY_DB_PATH, timeout=30)
        logger.info(f"[database] Соединение с chat_history создано: {CHAT_HISTORY_DB_PATH}")
    
    return _chat_history_connection


async def close_db_connection():
    """Закрывает соединения с базами данных."""
    global _db_connection, _chat_history_connection
    
    if _db_connection is not None:
        await _db_connection.close()
        _db_connection = None
        logger.info("[database] Соединение с SQLite закрыто")
    
    if _chat_history_connection is not None:
        await _chat_history_connection.close()
        _chat_history_connection = None
        logger.info("[database] Соединение с chat_history закрыто")


async def get_db() -> aiosqlite.Connection:
    """
    Получает соединение с базой данных.
    
    Returns:
        Connection: Соединение aiosqlite
    """
    return await init_db_connection()


# =============================================================================
# 2. ИНИЦИАЛИЗАЦИЯ ТАБЛИЦ
# =============================================================================

SCHEMA_SQL = """
-- Таблица пользователей и тарифов
CREATE TABLE IF NOT EXISTS users (
    telegram_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    subscription_tier TEXT DEFAULT 'free',
    requests_count INTEGER DEFAULT 0,
    month_start TEXT DEFAULT (date('now')),
    subscription_end TEXT,
    consent_given INTEGER DEFAULT 0,
    consent_at TEXT,
    vacancies_sent INTEGER DEFAULT 0,
    preferred_model TEXT DEFAULT 'minimax',
    preferred_style TEXT DEFAULT 'hybrid',
    has_vacancy_keyboard INTEGER DEFAULT 0,
    extra_limit INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Таблица логов сообщений
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_telegram_id INTEGER NOT NULL,
    from_id INTEGER NOT NULL,
    from_username TEXT,
    to_id INTEGER NOT NULL,
    to_username TEXT,
    direction TEXT NOT NULL,
    text TEXT,
    bot_id INTEGER DEFAULT 8,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Таблица платежей
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    invoice_id TEXT UNIQUE NOT NULL,
    amount REAL NOT NULL,
    tariff_type TEXT NOT NULL,
    currency TEXT DEFAULT 'RUB',
    payment_method TEXT,
    status TEXT DEFAULT 'waiting_payment',
    created_at TEXT DEFAULT (datetime('now'))
);

-- Таблица резюме
CREATE TABLE IF NOT EXISTS resumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    link TEXT NOT NULL,
    parsed_data TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Таблица вакансий
CREATE TABLE IF NOT EXISTS vacancies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    link TEXT,
    text TEXT,
    parsed_data TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Таблица стилей пользователей
CREATE TABLE IF NOT EXISTS user_styles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    style_name TEXT NOT NULL,
    style_example TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Индексы для быстрого поиска
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_messages_owner ON messages(owner_telegram_id);
CREATE INDEX IF NOT EXISTS idx_messages_from_id ON messages(from_id);
CREATE INDEX IF NOT EXISTS idx_payments_invoice ON payments(invoice_id);
CREATE INDEX IF NOT EXISTS idx_payments_telegram_id ON payments(telegram_id);
CREATE INDEX IF NOT EXISTS idx_resumes_telegram_id ON resumes(telegram_id);
CREATE INDEX IF NOT EXISTS idx_vacancies_telegram_id ON vacancies(telegram_id);
CREATE INDEX IF NOT EXISTS idx_user_styles_telegram_id ON user_styles(telegram_id);
"""


async def init_database():
    """
    Создаёт все таблицы в базе данных.
    
    Используется при первом запуске или миграции.
    """
    conn = await get_db()
    
    # Выполняем весь SQL скрипт
    await conn.executescript(SCHEMA_SQL)
    await conn.commit()
    
    # Добавляем поле vacancies_sent для существующих пользователей
    try:
        await conn.execute("ALTER TABLE users ADD COLUMN vacancies_sent INTEGER DEFAULT 0")
        await conn.commit()
        logger.info("[database] Поле vacancies_sent добавлено")
    except Exception as e:
        if "duplicate column name" in str(e):
            logger.info("[database] Поле vacancies_sent уже существует")
        else:
            logger.error(f"[database] Ошибка добавления vacancies_sent: {e}")
    
    # Добавляем поле preferred_model для существующих пользователей
    try:
        await conn.execute("ALTER TABLE users ADD COLUMN preferred_model TEXT DEFAULT 'minimax'")
        await conn.commit()
        logger.info("[database] Поле preferred_model добавлено")
    except Exception as e:
        if "duplicate column name" in str(e):
            logger.info("[database] Поле preferred_model уже существует")
        else:
            logger.error(f"[database] Ошибка добавления preferred_model: {e}")
    
    # Добавляем поле preferred_style для существующих пользователей
    try:
        await conn.execute("ALTER TABLE users ADD COLUMN preferred_style TEXT DEFAULT 'hybrid'")
        await conn.commit()
        logger.info("[database] Поле preferred_style добавлено")
    except Exception as e:
        if "duplicate column name" in str(e):
            logger.info("[database] Поле preferred_style уже существует")
        else:
            logger.error(f"[database] Ошибка добавления preferred_style: {e}")
    
    # Добавляем поле has_vacancy_keyboard для существующих пользователей
    try:
        await conn.execute("ALTER TABLE users ADD COLUMN has_vacancy_keyboard INTEGER DEFAULT 0")
        await conn.commit()
        logger.info("[database] Поле has_vacancy_keyboard добавлено")
    except Exception as e:
        if "duplicate column name" in str(e):
            logger.info("[database] Поле has_vacancy_keyboard уже существует")
        else:
            logger.error(f"[database] Ошибка добавления has_vacancy_keyboard: {e}")
    
    # Добавляем поле extra_limit для существующих пользователей (бонусы)
    try:
        await conn.execute("ALTER TABLE users ADD COLUMN extra_limit INTEGER DEFAULT 0")
        await conn.commit()
        logger.info("[database] Поле extra_limit добавлено")
    except Exception as e:
        if "duplicate column name" in str(e):
            logger.info("[database] Поле extra_limit уже существует")
        else:
            logger.error(f"[database] Ошибка добавления extra_limit: {e}")
    
    logger.info("[database] Все таблицы созданы или уже существуют")
    
    return True


# =============================================================================
# 3. ОПЕРАЦИИ С ПОЛЬЗОВАТЕЛЯМИ
# =============================================================================

async def save_user(telegram_id: int, username: str = None, first_name: str = None) -> bool:
    """
    Сохраняет пользователя в таблицу users или обновляет данные.
    
    Параметры:
        telegram_id: ID пользователя Telegram
        username: Username пользователя
        first_name: Имя пользователя
    
    Возвращает:
        True если пользователь создан, False если обновлён
    """
    conn = await get_db()
    
    # Сначала пробуем обновить (всегда обновляем username - мог измениться)
    cursor = await conn.execute("""
        UPDATE users SET username = ?, first_name = ?
        WHERE telegram_id = ?
    """, (username, first_name, telegram_id))
    
    await conn.commit()
    
    # Если ничего не обновилось — вставляем нового пользователя
    if cursor.rowcount == 0:
        await conn.execute("""
            INSERT INTO users (telegram_id, username, first_name)
            VALUES (?, ?, ?)
        """, (telegram_id, username, first_name))
        await conn.commit()
        logger.info(f"[database] Пользователь {telegram_id} создан, username=@{username}")
        return True
    else:
        logger.info(f"[database] Пользователь {telegram_id} обновлён, username=@{username}")
        return False


async def save_consent(telegram_id: int) -> bool:
    """
    Сохраняет согласие пользователя на обработку персональных данных.
    
    Параметры:
        telegram_id: ID пользователя Telegram
    
    Возвращает:
        True если успешно
    """
    conn = await get_db()
    
    consent_at = datetime.now().isoformat(sep=' ', timespec='seconds')
    
    await conn.execute("""
        UPDATE users SET consent_given = 1, consent_at = ?
        WHERE telegram_id = ?
    """, (consent_at, telegram_id))
    
    await conn.commit()
    
    # Запись в центральную БД chat_history
    try:
        chat_conn = await init_chat_history_connection()
        
        # Сначала добавляем запись если пользователя нет (INSERT OR IGNORE)
        await chat_conn.execute("""
            INSERT OR IGNORE INTO users (telegram_id, consent_given, consent_at)
            VALUES (?, 0, NULL)
        """, (telegram_id,))
        
        # Обновляем согласие
        await chat_conn.execute("""
            UPDATE users SET consent_given = 1, consent_at = ?
            WHERE telegram_id = ?
        """, (consent_at, telegram_id))
        
        await chat_conn.commit()
        logger.info(f"[database] Согласие сохранено в chat_history: user={telegram_id}")
    except Exception as e:
        logger.error(f"[database] Ошибка записи согласия в chat_history: {e}")
    
    logger.info(f"[database] Согласие сохранено: user={telegram_id}, time={consent_at}")
    return True


async def get_user(telegram_id: int) -> Optional[Dict[str, Any]]:
    """
    Получает данные пользователя по ID.
    
    Параметры:
        telegram_id: ID пользователя Telegram
    
    Возвращает:
        Словарь с данными пользователя или None
    """
    conn = await get_db()
    
    cursor = await conn.execute("""
        SELECT telegram_id, username, first_name, subscription_tier,
               requests_count, month_start, subscription_end, consent_given, 
               vacancies_sent, preferred_model, preferred_style, has_vacancy_keyboard, extra_limit, created_at
        FROM users WHERE telegram_id = ?
    """, (telegram_id,))
    
    row = await cursor.fetchone()
    
    if row is None:
        return None
    
    return {
        "telegram_id": row[0],
        "username": row[1],
        "first_name": row[2],
        "subscription_tier": row[3],
        "requests_count": row[4],
        "month_start": row[5],
        "subscription_end": row[6],
        "consent_given": row[7],
        "vacancies_sent": row[8],
        "preferred_model": row[9],
        "preferred_style": row[10],
        "has_vacancy_keyboard": row[11],
        "extra_limit": row[12],
        "created_at": row[13],
    }


async def get_user_tariff_info(telegram_id: int) -> Dict[str, Any]:
    """
    Возвращает информацию о тарифе пользователя.
    
    Параметры:
        telegram_id: ID пользователя Telegram
    
    Возвращает:
        Словарь с информацией о тарифе
    """
    user = await get_user(telegram_id)
    
    if user is None:
        # Новый пользователь — бесплатный тариф
        return {
            "tier": "free",
            "tier_name": "Free",
            "requests_count": 0,
            "month_start": datetime.now().strftime("%Y-%m-%d"),
            "subscription_end": None,
            "remaining": 10,
            "limit": 10,
            "extra_limit": 0,
            "period": "месяц",
            "is_pro": False,
        }
    
    tier = user.get("subscription_tier", "free")
    extra_limit = user.get("extra_limit", 0)
    
    # Определяем базовые лимиты
    if tier == "pro":
        base_limit = 100
    else:
        base_limit = 10
    
    # Итоговый лимит = базовый + бонусы
    limit = base_limit + extra_limit
    
    # Проверяем сброс лимитов (новый месяц)
    month_start = user.get("month_start")
    if month_start:
        try:
            start_date = datetime.strptime(month_start, "%Y-%m-%d").date()
            if (datetime.now().date() - start_date).days >= 30:
                requests_count = 0
            else:
                requests_count = user.get("requests_count", 0)
        except (ValueError, TypeError):
            requests_count = 0
    else:
        requests_count = 0
    
    remaining = limit - requests_count
    if remaining < 0:
        remaining = 0
    
    tier_name = "Pro" if tier == "pro" else "Free"
    
    return {
        "tier": tier,
        "tier_name": tier_name,
        "requests_count": requests_count,
        "month_start": month_start,
        "subscription_end": user.get("subscription_end"),
        "remaining": remaining,
        "limit": limit,
        "extra_limit": extra_limit,
        "period": "месяц",
        "is_pro": tier == "pro",
    }


async def can_make_request(telegram_id: int) -> tuple:
    """
    Проверяет, может ли пользователь сделать запрос.
    
    Параметры:
        telegram_id: ID пользователя Telegram
    
    Возвращает:
        (can_make: bool, message: str)
    """
    tariff_info = await get_user_tariff_info(telegram_id)
    remaining = tariff_info["remaining"]
    limit = tariff_info["limit"]
    period = tariff_info["period"]
    tier_name = tariff_info["tier_name"]
    
    if remaining > 0:
        return True, None
    
    # Лимит исчерпан
    message = (
        f"🚫 <b>Лимит исчерпан</b>\n\n"
        f"Ваш тариф: <b>{tier_name}</b>\n"
        f"Использовано: {limit}/{limit} за {period}\n\n"
        f"<b>Хотите продолжить?</b>\n"
        f"Оплатите подписку Pro за 190 ₽ и получите ещё 100 запросов.\n\n"
        f"💰 <b>Стоимость: 190 ₽/месяц</b>\n\n"
        f"/premium — Оформить подписку"
    )
    
    return False, message


async def increment_requests(telegram_id: int) -> bool:
    """
    Увеличивает счётчик запросов пользователя.
    
    Параметры:
        telegram_id: ID пользователя Telegram
    
    Возвращает:
        True если успешно, False если произошла ошибка
    """
    try:
        conn = await get_db()
        await conn.execute("""
            UPDATE users SET requests_count = requests_count + 1
            WHERE telegram_id = ?
        """, (telegram_id,))
        await conn.commit()
        return True
    except Exception as e:
        logger.error(f"[database] Ошибка инкремента запросов: {e}")
        return False


async def reset_monthly_limits_if_needed(telegram_id: int) -> bool:
    """
    Сбрасывает лимиты, если прошёл месяц.
    Также сбрасывает бонусы (extra_limit) — они действуют только до следующего сброса.
    
    Параметры:
        telegram_id: ID пользователя Telegram
    
    Возвращает:
        True если сброшено, False если ещё не время
    """
    try:
        conn = await get_db()
        
        # Проверяем и сбрасываем лимиты + бонусы
        cursor = await conn.execute("""
            UPDATE users
            SET requests_count = 0, extra_limit = 0, month_start = date('now')
            WHERE telegram_id = ?
              AND (month_start IS NULL OR 
                   CAST(julianday('now') - julianday(month_start) AS INTEGER) >= 30)
        """, (telegram_id,))
        
        await conn.commit()
        
        # Проверяем, была ли обновлена запись
        return cursor.rowcount > 0
        
    except Exception as e:
        logger.error(f"[database] Ошибка сброса лимитов: {e}")
        return False


async def add_user_bonus(telegram_id: int, bonus_amount: int) -> bool:
    """
    Добавляет бонусные запросы пользователю.
    Бонусы увеличивают лимит (extra_limit), а не счётчик использования.
    
    Параметры:
        telegram_id: ID пользователя Telegram
        bonus_amount: Количество бонусных запросов для добавления
    
    Возвращает:
        True если успешно, False если произошла ошибка
    """
    try:
        conn = await get_db()
        await conn.execute("""
            UPDATE users SET extra_limit = extra_limit + ?
            WHERE telegram_id = ?
        """, (bonus_amount, telegram_id))
        await conn.commit()
        
        logger.info(f"[database] Бонусы добавлены: user={telegram_id}, amount={bonus_amount}")
        return True
    except Exception as e:
        logger.error(f"[database] Ошибка добавления бонусов: {e}")
        return False


# =============================================================================
# 4. ОПЕРАЦИИ С СООБЩЕНИЯМИ (ЛОГИРОВАНИЕ)
# =============================================================================

async def save_message(
    owner_telegram_id: int,
    from_id: int,
    from_username: str = None,
    to_id: int | None = None,
    to_username: str = None,
    direction: str = "unknown",
    text: str = None,
    bot_id: int = 8,
    created_at: str = None,
    attachment_type: str = None,
    attachment_url: str = None,
    error_text: str = None
) -> int:
    """
    Сохраняет сообщение в локальную БД и в центральную историю чатов.
    
    Параметры:
        owner_telegram_id: ID владельца лога (обычно BOT_ID)
        from_id: ID отправителя
        from_username: Username отправителя
        to_id: ID получателя
        to_username: Username получателя
        direction: Направление (from_client, from_bot, to_client)
        text: Текст сообщения
        bot_id: ID бота
        created_at: Дата создания (автоматически NOW())
        attachment_type: Тип вложения
        attachment_url: URL вложения
        error_text: Текст ошибки
    
    Возвращает:
        ID созданной записи в локальной БД
    """
    if created_at is None:
        created_at = datetime.now().isoformat(sep=' ', timespec='seconds')
    
    conn = await get_db()
    
    cursor = await conn.execute("""
        INSERT INTO messages (
            owner_telegram_id, from_id, from_username, to_id, to_username,
            direction, text, bot_id, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (owner_telegram_id, from_id, from_username, to_id, to_username,
        direction, text, bot_id, created_at))
    
    await conn.commit()
    msg_id = cursor.lastrowid
    
    # Логируем в центральную БД истории чатов
    try:
        chat_conn = await init_chat_history_connection()
        await chat_conn.execute("""
            INSERT INTO messages (
                owner_telegram_id, bot_id, from_id, from_username, to_id, to_username,
                direction, text, attachment_type, attachment_url, is_read, created_at, error_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
        """, (owner_telegram_id, bot_id, from_id, from_username, to_id, to_username,
            direction, text, attachment_type, attachment_url, created_at, error_text))
        await chat_conn.commit()
        logger.debug(f"[database] Сообщение сохранено в chat_history: {msg_id}")
    except Exception as e:
        logger.error(f"[database] Ошибка записи в chat_history: {e}")
    
    return msg_id


async def get_user_messages(telegram_id: int, limit: int = 100) -> List[Dict[str, Any]]:
    """
    Получает историю сообщений пользователя.
    
    Параметры:
        telegram_id: ID пользователя
        limit: Максимальное количество записей
    
    Возвращает:
        Список словарей с сообщениями
    """
    conn = await get_db()
    
    cursor = await conn.execute("""
        SELECT id, from_id, from_username, to_id, to_username,
               direction, text, created_at
        FROM messages
        WHERE owner_telegram_id = ?
        ORDER BY created_at DESC
        LIMIT ?
    """, (telegram_id, limit))
    
    rows = await cursor.fetchall()
    
    return [
        {
            "id": row[0],
            "from_id": row[1],
            "from_username": row[2],
            "to_id": row[3],
            "to_username": row[4],
            "direction": row[5],
            "text": row[6],
            "created_at": row[7],
        }
        for row in rows
    ]


# =============================================================================
# 5. ОПЕРАЦИИ С ПЛАТЕЖАМИ
# =============================================================================

async def create_payment(
    telegram_id: int,
    invoice_id: str,
    amount: float,
    tariff_type: str
) -> int:
    """
    Создаёт запись о платеже.
    
    Параметры:
        telegram_id: ID пользователя
        invoice_id: Уникальный ID платежа
        amount: Сумма платежа
        tariff_type: Тип тарифа ('pro')
    
    Возвращает:
        ID созданной записи
    """
    conn = await get_db()
    
    cursor = await conn.execute("""
        INSERT INTO payments (telegram_id, invoice_id, amount, tariff_type, status)
        VALUES (?, ?, ?, ?, 'waiting_payment')
    """, (telegram_id, invoice_id, amount, tariff_type))
    
    await conn.commit()
    payment_id = cursor.lastrowid
    
    logger.info(f"[database] Создан платёж: user={telegram_id}, invoice={invoice_id}, amount={amount}")
    return payment_id


async def update_payment_status(
    invoice_id: str,
    status: str,
    payment_method: str = None
) -> bool:
    """
    Обновляет статус платежа.
    
    Параметры:
        invoice_id: ID платежа
        status: Новый статус
        payment_method: Метод оплаты
    
    Возвращает:
        True если успешно
    """
    try:
        conn = await get_db()
        
        if payment_method:
            await conn.execute("""
                UPDATE payments
                SET status = ?, payment_method = ?
                WHERE invoice_id = ?
            """, (status, payment_method, invoice_id))
        else:
            await conn.execute("""
                UPDATE payments SET status = ?
                WHERE invoice_id = ?
            """, (status, invoice_id))
        
        await conn.commit()
        
        logger.info(f"[database] Платёж {invoice_id} обновлён: {status}")
        return True
        
    except Exception as e:
        logger.error(f"[database] Ошибка обновления платежа: {e}")
        return False


async def activate_subscription(telegram_id: int, tariff_type: str = "pro") -> bool:
    """
    Активирует подписку пользователя после успешного платежа.
    
    Параметры:
        telegram_id: ID пользователя
        tariff_type: Тип тарифа ('pro')
    
    Возвращает:
        True если успешно
    """
    try:
        subscription_end = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
        
        conn = await get_db()
        await conn.execute("""
            UPDATE users
            SET subscription_tier = ?,
                requests_count = 0,
                month_start = date('now'),
                subscription_end = ?
            WHERE telegram_id = ?
        """, (tariff_type, subscription_end, telegram_id))
        
        await conn.commit()
        
        logger.info(f"[database] Подписка активирована: user={telegram_id}, tier={tariff_type}, end={subscription_end}")
        return True
        
    except Exception as e:
        logger.error(f"[database] Ошибка активации подписки: {e}")
        return False


async def enable_vacancy_keyboard(telegram_id: int) -> bool:
    """
    Включает отображение клавиатуры с кнопкой отправки вакансии.
    
    Параметры:
        telegram_id: ID пользователя
    
    Возвращает:
        True если успешно
    """
    try:
        conn = await get_db()
        await conn.execute("""
            UPDATE users SET has_vacancy_keyboard = 1
            WHERE telegram_id = ?
        """, (telegram_id,))
        await conn.commit()
        logger.info(f"[database] Клавиатура вакансии включена: user={telegram_id}")
        return True
    except Exception as e:
        logger.error(f"[database] Ошибка включения клавиатуры вакансии: {e}")
        return False


async def user_has_vacancy_keyboard(telegram_id: int) -> bool:
    """
    Проверяет, нужно ли показывать пользователю клавиатуру с кнопкой вакансии.
    
    Параметры:
        telegram_id: ID пользователя
    
    Возвращает:
        True если клавиатуру нужно показывать
    """
    user = await get_user(telegram_id)
    if user:
        return bool(user.get('has_vacancy_keyboard', 0))
    return False


async def get_payment_by_invoice(invoice_id: str) -> Optional[Dict[str, Any]]:
    """
    Получает платёж по invoice_id.
    
    Параметры:
        invoice_id: ID платежа
    
    Возвращает:
        Словарь с данными платежа или None
    """
    conn = await get_db()
    
    cursor = await conn.execute("""
        SELECT id, telegram_id, invoice_id, amount, tariff_type,
               currency, payment_method, status, created_at
        FROM payments WHERE invoice_id = ?
    """, (invoice_id,))
    
    row = await cursor.fetchone()
    
    if row is None:
        return None
    
    return {
        "id": row[0],
        "telegram_id": row[1],
        "invoice_id": row[2],
        "amount": row[3],
        "tariff_type": row[4],
        "currency": row[5],
        "payment_method": row[6],
        "status": row[7],
        "created_at": row[8],
    }


# =============================================================================
# 6. ОПЕРАЦИИ С РЕЗЮМЕ И ВАКАНСИЯМИ
# =============================================================================

async def save_resume(
    telegram_id: int,
    link: str,
    parsed_data: dict = None
) -> int:
    """
    Сохраняет или обновляет резюме пользователя.
    Если резюме уже есть — обновляет, иначе создаёт новое.
    
    Параметры:
        telegram_id: ID пользователя
        link: Ссылка на резюме
        parsed_data: Распарсенные данные (JSON)
    
    Возвращает:
        ID записи
    """
    import json
    
    conn = await get_db()
    
    parsed_json = json.dumps(parsed_data, ensure_ascii=False) if parsed_data else None
    
    # Проверяем есть ли уже резюме
    existing = await conn.execute(
        "SELECT id FROM resumes WHERE telegram_id = ? ORDER BY id DESC LIMIT 1",
        (telegram_id,)
    )
    existing_row = await existing.fetchone()
    
    if existing_row:
        # Обновляем существующее
        await conn.execute("""
            UPDATE resumes 
            SET link = ?, parsed_data = ?, created_at = datetime('now')
            WHERE id = ?
        """, (link, parsed_json, existing_row[0]))
        resume_id = existing_row[0]
        logger.info(f"[database] Резюме обновлено: user={telegram_id}, id={resume_id}")
    else:
        # Создаём новое
        cursor = await conn.execute("""
            INSERT INTO resumes (telegram_id, link, parsed_data)
            VALUES (?, ?, ?)
        """, (telegram_id, link, parsed_json))
        await conn.commit()
        resume_id = cursor.lastrowid
        logger.info(f"[database] Резюме создано: user={telegram_id}, id={resume_id}")
    
    return resume_id


async def get_last_resume(telegram_id: int) -> Optional[Dict[str, Any]]:
    """
    Получает последнее резюме пользователя.
    
    Параметры:
        telegram_id: ID пользователя
    
    Возвращает:
        Словарь с данными резюме или None
    """
    import json
    
    conn = await get_db()
    
    cursor = await conn.execute("""
        SELECT id, telegram_id, link, parsed_data, created_at
        FROM resumes
        WHERE telegram_id = ?
        ORDER BY created_at DESC
        LIMIT 1
    """, (telegram_id,))
    
    row = await cursor.fetchone()
    
    if row is None:
        return None
    
    parsed_data = None
    if row[3]:
        try:
            parsed_data = json.loads(row[3])
        except json.JSONDecodeError:
            pass
    
    return {
        "id": row[0],
        "telegram_id": row[1],
        "link": row[2],
        "parsed_data": parsed_data,
        "created_at": row[4],
    }


async def save_vacancy(
    telegram_id: int,
    link: str = None,
    text: str = None,
    parsed_data: dict = None
) -> int:
    """
    Сохраняет вакансию пользователя.
    
    Параметры:
        telegram_id: ID пользователя
        link: Ссылка на вакансию
        text: Текст вакансии
        parsed_data: Распарсенные данные (JSON)
    
    Возвращает:
        ID созданной записи
    """
    import json
    
    conn = await get_db()
    
    parsed_json = json.dumps(parsed_data, ensure_ascii=False) if parsed_data else None
    
    cursor = await conn.execute("""
        INSERT INTO vacancies (telegram_id, link, text, parsed_data)
        VALUES (?, ?, ?, ?)
    """, (telegram_id, link, text, parsed_json))
    
    await conn.commit()
    vacancy_id = cursor.lastrowid
    
    # Инкрементируем счётчик отправленных откликов
    await conn.execute("""
        UPDATE users SET vacancies_sent = vacancies_sent + 1
        WHERE telegram_id = ?
    """, (telegram_id,))
    await conn.commit()
    
    logger.info(f"[database] Вакансия сохранена: user={telegram_id}, link={link}")
    return vacancy_id


async def get_last_vacancy(telegram_id: int) -> Optional[Dict[str, Any]]:
    """
    Получает последнюю вакансию пользователя.
    
    Параметры:
        telegram_id: ID пользователя
    
    Возвращает:
        Словарь с данными вакансии или None
    """
    import json
    
    conn = await get_db()
    
    cursor = await conn.execute("""
        SELECT id, telegram_id, link, text, parsed_data, created_at
        FROM vacancies
        WHERE telegram_id = ?
        ORDER BY created_at DESC
        LIMIT 1
    """, (telegram_id,))
    
    row = await cursor.fetchone()
    
    if row is None:
        return None
    
    parsed_data = None
    if row[4]:
        try:
            parsed_data = json.loads(row[4])
        except json.JSONDecodeError:
            pass
    
    return {
        "id": row[0],
        "telegram_id": row[1],
        "link": row[2],
        "text": row[3],
        "parsed_data": parsed_data,
        "created_at": row[5],
    }


# =============================================================================
# 7. ОПЕРАЦИИ СО СТИЛЯМИ
# =============================================================================

async def save_user_style(
    telegram_id: int,
    style_name: str,
    style_example: str = None
) -> int:
    """
    Сохраняет стиль пользователя.
    
    Параметры:
        telegram_id: ID пользователя
        style_name: Название стиля
        style_example: Пример стиля
    
    Возвращает:
        ID созданной записи
    """
    conn = await get_db()
    
    cursor = await conn.execute("""
        INSERT INTO user_styles (telegram_id, style_name, style_example)
        VALUES (?, ?, ?)
    """, (telegram_id, style_name, style_example))
    
    await conn.commit()
    style_id = cursor.lastrowid
    
    logger.info(f"[database] Стиль сохранён: user={telegram_id}, style={style_name}")
    return style_id


async def get_user_style(telegram_id: int) -> Optional[Dict[str, Any]]:
    """
    Получает последний выбранный стиль пользователя.
    
    Параметры:
        telegram_id: ID пользователя
    
    Возвращает:
        Словарь с данными стиля или None
    """
    conn = await get_db()
    
    cursor = await conn.execute("""
        SELECT id, telegram_id, style_name, style_example, created_at
        FROM user_styles
        WHERE telegram_id = ?
        ORDER BY created_at DESC
        LIMIT 1
    """, (telegram_id,))
    
    row = await cursor.fetchone()
    
    if row is None:
        return None
    
    return {
        "id": row[0],
        "telegram_id": row[1],
        "style_name": row[2],
        "style_example": row[3],
        "created_at": row[4],
    }


# =============================================================================
# 8. СТАТИСТИКА
# =============================================================================

async def get_global_stats() -> Dict[str, Any]:
    """
    Получает глобальную статистику бота.
    
    Возвращает:
        Словарь со статистикой
    """
    conn = await get_db()
    
    # Общее количество пользователей
    cursor = await conn.execute("SELECT COUNT(*) FROM users")
    total_users = (await cursor.fetchone())[0]
    
    # Пользователи по тарифам
    cursor = await conn.execute("SELECT COUNT(*) FROM users WHERE subscription_tier = 'free'")
    free_users = (await cursor.fetchone())[0]
    
    cursor = await conn.execute("SELECT COUNT(*) FROM users WHERE subscription_tier = 'pro'")
    pro_users = (await cursor.fetchone())[0]
    
    # Общее количество запросов
    cursor = await conn.execute("SELECT SUM(requests_count) FROM users")
    total_requests = (await cursor.fetchone())[0] or 0
    
    # Количество платежей
    cursor = await conn.execute("SELECT COUNT(*) FROM payments WHERE status = 'success'")
    total_payments = (await cursor.fetchone())[0]
    
    return {
        "total_users": total_users,
        "free_users": free_users,
        "pro_users": pro_users,
        "total_requests": total_requests,
        "total_payments": total_payments or 0,
    }


async def get_user_resumes_count(telegram_id: int) -> int:
    """
    Возвращает количество загруженных резюме пользователя.
    
    Параметры:
        telegram_id: ID пользователя Telegram
    
    Возвращает:
        Количество резюме
    """
    conn = await get_db()
    
    cursor = await conn.execute(
        "SELECT COUNT(*) FROM resumes WHERE telegram_id = ?",
        (telegram_id,)
    )
    
    result = await cursor.fetchone()
    return result[0] if result else 0


async def get_user_vacancies_count(telegram_id: int) -> int:
    """
    Возвращает количество откликов на вакансии пользователя.
    
    Параметры:
        telegram_id: ID пользователя Telegram
    
    Возвращает:
        Количество вакансий
    """
    conn = await get_db()
    
    cursor = await conn.execute(
        "SELECT COUNT(*) FROM vacancies WHERE telegram_id = ?",
        (telegram_id,)
    )
    
    result = await cursor.fetchone()
    return result[0] if result else 0


async def get_bot_stats() -> Dict[str, int]:
    """
    Возвращает статистику бота для команды /stats.
    
    Возвращает:
        Словарь со статистикой:
        - total_users: Всего пользователей
        - new_users_7days: Новых за 7 дней
        - premium_users: Пользователей Premium
        - total_letters: Всего создано писем
        - total_payments: Успешных платежей
        - total_revenue: Общая сумма платежей
    """
    conn = await get_db()
    
    # Всего пользователей
    cursor = await conn.execute("SELECT COUNT(*) FROM users")
    total_users = (await cursor.fetchone())[0]
    
    # Новых пользователей за 7 дней
    cursor = await conn.execute(
        "SELECT COUNT(*) FROM users WHERE created_at >= datetime('now', '-7 days')"
    )
    new_users_7days = (await cursor.fetchone())[0]
    
    # Premium пользователей
    cursor = await conn.execute("SELECT COUNT(*) FROM users WHERE subscription_tier = 'pro'")
    premium_users = (await cursor.fetchone())[0]
    
    # Всего создано писем (сумма requests_count)
    cursor = await conn.execute("SELECT SUM(requests_count) FROM users")
    total_letters = (await cursor.fetchone())[0] or 0
    
    # Успешных платежей
    cursor = await conn.execute("SELECT COUNT(*) FROM payments WHERE status = 'paid'")
    total_payments = (await cursor.fetchone())[0]
    
    # Общая сумма платежей
    cursor = await conn.execute("SELECT SUM(amount) FROM payments WHERE status = 'paid'")
    total_revenue = (await cursor.fetchone())[0] or 0
    
    return {
        "total_users": total_users,
        "new_users_7days": new_users_7days,
        "premium_users": premium_users,
        "total_letters": total_letters,
        "total_payments": total_payments,
        "total_revenue": total_revenue,
    }
