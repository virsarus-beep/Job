# -*- coding: utf-8 -*-
"""
================================================================================
# ЧЕК-ЛИСТ ПЕРЕД ОТПРАВКОЙ (ОБЯЗАТЕЛЬНО ВЫПОЛНИТЬ!)
# ================================================================================
# [ ] 1. Обновить версию файла в заголовке (v.XXX)
# [ ] 2. Обновить версию в CHANGELOG.md
# [ ] 3. Только после этого отдавать результат
# ================================================================================
================================================================================
# JobGen Payments v.010 — Модуль оплаты через Robokassa
# ============================================================================
#
# Назначение:
# — Оплата подписки Pro через Robokassa
# — Генерация ссылок для оплаты
# — Верификация платежей через Result URL
# — Проверка тарифа и лимитов пользователя
# — Тестовый платёж 3 рубля для проверки системы
#
# Тарифы:
# — Free: 10 писем/месяц бесплатно
# — Pro: 100 писем/месяц за 190 ₽
# — Test: 3 рубля (без изменения тарифа)
#
#=============================================================================
"""

import logging
import hashlib
import urllib.parse
import time
import random
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Optional, Dict, Any

import os

logger = logging.getLogger(__name__)

# =============================================================================
# 1. КОНФИГУРАЦИЯ ROBOKASSA
# =============================================================================

ROBOKASSA_CONFIG = {
    "merchant_login": "marketingtime",
    "password_1": "mtEV5Fdw9PMXp0pIl4F6",
    "password_2": "J2CQO82VRM5Q2OkcknMv",
    "test_mode": False,
}

# URL для тестового/боевого режима
ROBOKASSA_URLS = {
    "test": {
        "payment": "https://auth.robokassa.ru/Merchant/Index.aspx",
        "result": "https://test.robokassa.ru/Payment/Result",
    },
    "live": {
        "payment": "https://auth.robokassa.ru/Merchant/Index.aspx",
        "result": "https://merchant.roboxchange.com/Payment/Result",
    }
}

# =============================================================================
# 2. ТАРИФЫ И ЦЕНЫ
# =============================================================================

TARIFF_CONFIG = {
    "free": {
        "name": "Free",
        "limit": 10,
        "period": "месяц",
        "price": 0,
    },
    "pro": {
        "name": "Pro",
        "limit": 100,
        "period": "месяц",
        "price": 190,  # Цена в рублях
    }
}


# =============================================================================
# 3. ГЕНЕРАЦИЯ ССЫЛКИ ДЛЯ ОПЛАТЫ
# =============================================================================

def generate_payment_link(
    invoice_id: str,
    amount: float,
    username: str,
    tariff: str = "pro"
) -> str:
    """
    Генерирует ссылку для оплаты через Robokassa.
    
    Параметры:
        invoice_id: Уникальный ID платежа
        amount: Сумма платежа
        username: Username пользователя
        tariff: Тип тарифа ('pro')
    
    Возвращает:
        Строка с URL для оплаты
    """
    config = ROBOKASSA_CONFIG
    urls = ROBOKASSA_URLS["live"] if not config["test_mode"] else ROBOKASSA_URLS["test"]
    
    # Сумма с 2 знаками после запятой
    amount_str = f"{amount:.2f}"
    
    # Описание платежа
    tariff_name = TARIFF_CONFIG.get(tariff, {}).get("name", "Подписка")
    description = f"Подписка {tariff_name} для @{username}"
    
    # Формируем Signature Value
    # Формат: MerchantLogin:OutSum:InvId:Password1
    signature_base = f"{config['merchant_login']}:{amount_str}:{invoice_id}:{config['password_1']}"
    signature = hashlib.md5(signature_base.encode('utf-8')).hexdigest()
    
    # Кодируем описание
    description_encoded = urllib.parse.quote(description)
    
    # Формируем ссылку
    payment_url = (
        f"{urls['payment']}?"
        f"MerchantLogin={config['merchant_login']}"
        f"&OutSum={amount_str}"
        f"&InvId={invoice_id}"
        f"&Description={description_encoded}"
        f"&SignatureValue={signature}"
    )
    
    logger.info(f"[payments] Создана ссылка оплаты: invoice_id={invoice_id}, amount={amount_str}")
    
    return payment_url


def generate_invoice_id() -> str:
    """
    Генерирует уникальный ID платежа на основе времени.
    
    Возвращает:
        Уникальный ID в виде строки
    """
    # Используем микросекунды для гарантии уникальности
    return str(int(time.time() * 1000000))


def generate_test_payment_link(telegram_id: int, username: str = "user") -> tuple[str, str]:
    """
    Генерирует ссылку для тестового платежа (3 рубля).
    Использует уникальный числовой invoice_id в формате random.randint.
    
    Параметры:
        telegram_id: ID пользователя
        username: Username пользователя
    
    Возвращает:
        Кортеж: (invoice_id, URL для оплаты 3 рублей)
    """
    config = ROBOKASSA_CONFIG
    urls = ROBOKASSA_URLS["live"] if not config["test_mode"] else ROBOKASSA_URLS["test"]
    
    amount = 3.0
    amount_str = f"{amount:.2f}"
    # Уникальный числовой ID в диапазоне 1–2147483647 (требование Robokassa)
    invoice_id = str(random.randint(1, 2147483647))
    
    # Описание платежа
    description = f"Тестовый платёж JobGen для @{username}"
    
    # Формируем Signature Value
    # Формат: MerchantLogin:OutSum:InvId:Password1
    signature_base = f"{config['merchant_login']}:{amount_str}:{invoice_id}:{config['password_1']}"
    signature = hashlib.md5(signature_base.encode('utf-8')).hexdigest()
    
    # Кодируем описание
    description_encoded = urllib.parse.quote(description)
    
    # Формируем ссылку
    payment_url = (
        f"{urls['payment']}?"
        f"MerchantLogin={config['merchant_login']}"
        f"&OutSum={amount_str}"
        f"&InvId={invoice_id}"
        f"&Description={description_encoded}"
        f"&SignatureValue={signature}"
    )
    
    logger.info(f"[payments] Создана ссылка тестового платежа: telegram_id={telegram_id}, invoice_id={invoice_id}, amount={amount_str}")
    
    return invoice_id, payment_url


# =============================================================================
# 4. ВЕРИФИКАЦИЯ ПЛАТЕЖА
# =============================================================================

def verify_payment_signature(
    out_amount: str,
    inv_id: str,
    signature_value: str
) -> tuple:
    """
    Проверяет подпись платежа от Robokassa.
    
    Параметры:
        out_amount: Сумма платежа
        inv_id: ID заказа (invoice_id)
        signature_value: Подпись из Robokassa
    
    Возвращает:
        (success: bool, message: str)
    """
    config = ROBOKASSA_CONFIG
    
    # Проверяем подпись
    # Формат: OutSum:InvId:Password2
    signature_base = f"{out_amount}:{inv_id}:{config['password_2']}"
    expected_signature = hashlib.md5(signature_base.encode('utf-8')).hexdigest().upper()
    
    if signature_value.upper() != expected_signature:
        logger.error(f"[payments] Неверная подпись: получена={signature_value}, ожидалась={expected_signature}")
        return False, "Неверная подпись"
    
    # Проверяем сумму
    try:
        amount = float(out_amount)
        if amount <= 0:
            return False, "Неверная сумма"
    except ValueError:
        return False, "Ошибка суммы"
    
    return True, "Подпись верна"


def verify_payment_request(
    merchant_id: str,
    out_amount: str,
    inv_id: str,
    signature_value: str
) -> tuple:
    """
    Полная верификация платежа от Robokassa.
    
    Параметры:
        merchant_id: Merchant Login из конфига
        out_amount: Сумма платежа
        inv_id: ID заказа (invoice_id)
        signature_value: Подпись из Robokassa
    
    Возвращает:
        (success: bool, message: str, amount: float)
    """
    config = ROBOKASSA_CONFIG
    
    # Проверяем Merchant Login
    if merchant_id != config["merchant_login"]:
        logger.error(f"[payments] Неверный merchant_id: {merchant_id}")
        return False, "Неверный merchant_id", 0
    
    # Проверяем подпись
    success, message = verify_payment_signature(out_amount, inv_id, signature_value)
    if not success:
        return False, message, 0
    
    # Проверяем сумму
    try:
        amount = float(out_amount)
        if amount <= 0:
            return False, "Неверная сумма", 0
    except ValueError:
        return False, "Ошибка суммы", 0
    
    return True, "Платёж верифицирован", amount


# =============================================================================
# 5. ПОЛУЧЕНИЕ ИНФОРМАЦИИ О ТАРИФЕ
# =============================================================================

async def get_tariff_info(telegram_id: int, db) -> Dict[str, Any]:
    """
    Возвращает информацию о тарифе пользователя.
    
    Параметры:
        telegram_id: ID пользователя
        db: Объект базы данных
    
    Возвращает:
        Словарь с информацией о тарифе
    """
    from database import get_user_tariff_info
    
    tariff_info = await get_user_tariff_info(telegram_id)
    
    remaining = tariff_info["remaining"]
    limit = tariff_info["limit"]
    period = tariff_info["period"]
    tier = tariff_info["tier"]
    
    # Определяем цену тарифа
    price = TARIFF_CONFIG.get(tier, {}).get("price", 0)
    
    return {
        "tier": tier,
        "tier_name": TARIFF_CONFIG.get(tier, {}).get("name", "Unknown"),
        "remaining": remaining,
        "limit": limit,
        "period": period,
        "price": price,
        "is_pro": tier == "pro",
        "subscription_end": tariff_info.get("subscription_end"),
    }


def get_payment_message(telegram_id: int, tariff_info: Dict[str, Any]) -> Optional[str]:
    """
    Возвращает текст с предложением оплаты для пользователя.
    
    Параметры:
        telegram_id: ID пользователя (для форматирования, не используется)
        tariff_info: Информация о тарифе
    
    Возвращает:
        Строка с текстом сообщения или None
    """
    remaining = tariff_info["remaining"]
    limit = tariff_info["limit"]
    period = tariff_info["period"]
    tier_name = tariff_info["tier_name"]
    price = tariff_info["price"]
    
    # Если лимит исчерпан
    if remaining <= 0:
        message = (
            f"🚫 <b>Лимит исчерпан</b>\n\n"
            f"Ваш тариф: <b>{tier_name}</b>\n"
            f"Использовано: {limit}/{limit} за {period}\n\n"
            f"<b>Хотите продолжить?</b>\n"
            f"Оплатите подписку Pro и получите ещё 100 запросов.\n\n"
            f"💰 <b>Стоимость: {price} ₽/месяц</b>\n\n"
            f"/premium — Оформить подписку"
        )
        return message
    
    # Если осталось мало запросов
    if remaining <= 3:
        message = (
            f"⚠️ <b>Заканчиваются запросы</b>\n\n"
            f"Ваш тариф: <b>{tier_name}</b>\n"
            f"Осталось: <b>{remaining}/{limit}</b> за {period}\n\n"
            f"<b>Не хотите остаться без запросов?</b>\n"
            f"Оплатите подписку Pro за {price} ₽ и получите ещё 100 запросов.\n\n"
            f"💰 <b>Стоимость: {price} ₽/месяц</b>\n\n"
            f"/premium — Оформить подписку"
        )
        return message
    
    # Обычное состояние — не предлагаем оплату
    return None


# =============================================================================
# 6. ПРОВЕРКА ВОЗМОЖНОСТИ ЗАПРОСА
# =============================================================================

async def can_make_request(telegram_id: int, db) -> tuple:
    """
    Проверяет, может ли пользователь выполнить запрос.
    
    Параметры:
        telegram_id: ID пользователя
        db: Объект базы данных
    
    Возвращает:
        (can_make: bool, message: str)
    """
    from database import get_user_tariff_info
    
    tariff_info = await get_user_tariff_info(telegram_id)
    
    remaining = tariff_info["remaining"]
    limit = tariff_info["limit"]
    period = tariff_info["period"]
    tier_name = tariff_info["tier"]
    price = TARIFF_CONFIG.get("pro", {}).get("price", 190)
    
    if remaining > 0:
        return True, None
    
    # Лимит исчерпан — предлагаем оплатить
    message = (
        f"🚫 <b>Лимит исчерпан</b>\n\n"
        f"Ваш тариф: <b>{tier_name.upper()}</b>\n"
        f"Использовано: {limit}/{limit} за {period}\n\n"
        f"<b>Хотите продолжить?</b>\n"
        f"Оплатите подписку Pro за {price} ₽ и получите ещё 100 запросов.\n\n"
        f"💰 <b>Стоимость: {price} ₽/месяц</b>\n\n"
        f"/premium — Оформить подписку"
    )
    
    return False, message


# =============================================================================
# 7. АКТИВАЦИЯ ПОДПИСКИ
# =============================================================================

async def activate_subscription(telegram_id: int, tariff_type: str = "pro"):
    """
    Активирует подписку пользователя после успешного платежа.
    
    Параметры:
        telegram_id: ID пользователя
        tariff_type: Тип тарифа ('pro')
    
    Возвращает:
        True если успешно, False если ошибка
    """
    from database import get_db
    
    tariff_start = datetime.now().strftime('%Y-%m-%d')
    subscription_end = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
    
    db = await get_db()
    try:
        # Обновляем тариф пользователя
        await db.execute("""
            UPDATE users
            SET subscription_tier = ?,
                requests_count = 0,
                month_start = ?,
                subscription_end = ?
            WHERE telegram_id = ?
        """, (tariff_type, tariff_start, subscription_end, telegram_id))
        
        await db.commit()
        logger.info(f"[payments] Активирована подписка {tariff_type} для user_id={telegram_id}")
        return True
        
    except Exception as e:
        logger.error(f"[payments] Ошибка активации подписки: {e}")
        return False


def get_tariff_by_amount(amount: float) -> str:
    """
    Определяет тариф по сумме платежа.
    
    Параметры:
        amount: Сумма платежа
    
    Возвращает:
        Тип тарифа ('pro')
    """
    if amount >= 190:
        return "pro"  # 100 запросов
    return "pro"


# =============================================================================
# 8. ПРИМЕРЫ ИСПОЛЬЗОВАНИЯ
# =============================================================================

if __name__ == "__main__":
    # Пример генерации ссылки оплаты
    invoice_id = generate_invoice_id()
    link = generate_payment_link(
        invoice_id=invoice_id,
        amount=190.00,
        username="test_user",
        tariff="pro"
    )
    print(f"Ссылка для оплаты: {link}")
    print(f"Invoice ID: {invoice_id}")
