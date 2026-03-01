-- =============================================================================
-- JobGen Bot - Database Schema v.001
-- SQLite database initialization script
-- =============================================================================
-- Run this script to create all required tables
-- sqlite3 jobgen_bot.db < database_schema.sql
-- =============================================================================

-- =============================================================================
-- Таблица пользователей и тарифов
-- =============================================================================
CREATE TABLE IF NOT EXISTS users (
    telegram_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    subscription_tier TEXT DEFAULT 'free',
    requests_count INTEGER DEFAULT 0,
    month_start TEXT DEFAULT (date('now')),
    subscription_end TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- =============================================================================
-- Таблица логов сообщений
-- =============================================================================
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

-- =============================================================================
-- Таблица платежей
-- =============================================================================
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

-- =============================================================================
-- Таблица резюме
-- =============================================================================
CREATE TABLE IF NOT EXISTS resumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    link TEXT NOT NULL,
    parsed_data TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- =============================================================================
-- Таблица вакансий
-- =============================================================================
CREATE TABLE IF NOT EXISTS vacancies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    link TEXT,
    text TEXT,
    parsed_data TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- =============================================================================
-- Таблица стилей пользователей
-- =============================================================================
CREATE TABLE IF NOT EXISTS user_styles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    style_name TEXT NOT NULL,
    style_example TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);

-- =============================================================================
-- Индексы для быстрого поиска
-- =============================================================================
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_messages_owner ON messages(owner_telegram_id);
CREATE INDEX IF NOT EXISTS idx_messages_from_id ON messages(from_id);
CREATE INDEX IF NOT EXISTS idx_payments_invoice ON payments(invoice_id);
CREATE INDEX IF NOT EXISTS idx_payments_telegram_id ON payments(telegram_id);
CREATE INDEX IF NOT EXISTS idx_resumes_telegram_id ON resumes(telegram_id);
CREATE INDEX IF NOT EXISTS idx_vacancies_telegram_id ON vacancies(telegram_id);
CREATE INDEX IF NOT EXISTS idx_user_styles_telegram_id ON user_styles(telegram_id);

-- =============================================================================
-- Конец файла
-- =============================================================================
