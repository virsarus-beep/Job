# -*- coding: utf-8 -*-
"""
================================================================================
# JobGen Result URL Handler v.001 — Обработчик платежей Robokassa
# ============================================================================
#
# Назначение:
# — Flask-приложение для приёма уведомлений от Robokassa
# — Проверка подписи платежа
# — Обновление статуса в базе данных
# — Отправка уведомления пользователю
#
#=============================================================================
"""

import os
import sys
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from flask import Flask, request
import asyncio

# Добавление пути для импортов
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

# Конфигурация
ROBOKASSA_CONFIG = {
    "merchant_login": os.getenv("ROBOKASSA_LOGIN", ""),
    "password_2": os.getenv("ROBOKASSA_PASS2", ""),
}

# Токен бота для уведомлений
BOT_TOKEN = os.getenv("TG_BOT_TOKEN", "")
ADMIN_ID = int(os.getenv("ADMIN_ID", "468889968"))

# Путь к базе данных (по умолчанию — рядом с результатом скриптом)
BASE_DIR = Path(__file__).parent
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "jobgen_bot.db"))

app = Flask(__name__)


def verify_signature(out_sum: str, inv_id: str, signature_value: str) -> bool:
    """
    Проверяет подпись платежа от Robokassa.
    
    Формула: OutSum:InvId:Password2
    """
    signature_base = f"{out_sum}:{inv_id}:{ROBOKASSA_CONFIG['password_2']}"
    expected_signature = hashlib.md5(signature_base.encode('utf-8')).hexdigest().lower()
    return signature_value.lower() == expected_signature


async def update_payment_status(inv_id: str, status: str = "success"):
    """
    Обновляет статус платежа в базе данных.
    """
    import aiosqlite
    
    paid_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE payments SET status = ?, paid_at = ? WHERE invoice_id = ?",
            (status, paid_at, inv_id)
        )
        await db.commit()


async def activate_user_subscription(telegram_id: int):
    """
    Активирует подписку пользователя после успешного платежа.
    """
    from datetime import timedelta
    
    tariff_start = datetime.now().strftime('%Y-%m-%d')
    subscription_end = (datetime.now() + timedelta(days=30)).strftime('%Y-%m-%d')
    
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            UPDATE users
            SET subscription_tier = 'pro',
                requests_count = 0,
                month_start = ?,
                subscription_end = ?
            WHERE telegram_id = ?
        """, (tariff_start, subscription_end, telegram_id))
        await db.commit()


async def get_telegram_id_by_invoice(inv_id: str) -> int:
    """
    Возвращает telegram_id по invoice_id из таблицы платежей.
    """
    import aiosqlite
    
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT telegram_id FROM payments WHERE invoice_id = ?",
            (inv_id,)
        )
        row = await cursor.fetchone()
        return row[0] if row else None


async def send_telegram_notification(telegram_id: int, amount: float):
    """
    Отправляет уведомление пользователю об успешном платеже.
    """
    from aiogram import Bot
    
    bot = Bot(token=BOT_TOKEN)
    
    text = (
        f"🎉 <b>Оплата успешно получена!</b>\n\n"
        f"Ваш тариф: <b>PRO</b>\n"
        f"Лимит: <b>100 запросов</b> в месяц\n\n"
        f"💰 Сумма: {int(amount)} руб\n"
        f"📅 Активирован: {datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n"
        f"✅ Тариф активирован! Можете пользоваться ботом."
    )
    
    try:
        await bot.send_message(telegram_id, text, parse_mode="HTML")
        logger.info(f"[result.py] Уведомление отправлено user_id={telegram_id}")
    except Exception as e:
        logger.error(f"[result.py] Ошибка отправки уведомления: {e}")
    finally:
        await bot.session.close()


@app.route('/api/robokassa/result', methods=['POST'])
def robokassa_result():
    """
    Обработка Result URL от Robokassa.
    
    Robokassa отправляет POST-запрос с параметрами:
    - OutSum: Сумма платежа
    - InvId: ID заказа (invoice_id)
    - SignatureValue: Подпись запроса
    """
    out_sum = request.form.get('OutSum', '')
    inv_id = request.form.get('InvId', '')
    signature_value = request.form.get('SignatureValue', '').lower()
    
    logger.info(f"[result.py] Получен платёж: out_sum={out_sum}, inv_id={inv_id}")
    
    # Проверяем подпись
    if not verify_signature(out_sum, inv_id, signature_value):
        logger.error(f"[result.py] ОШИБКА подписи: получена={signature_value}")
        return "bad sign", 400
    
    logger.info(f"[result.py] Подпись верна")
    
    # Запускаем асинхронную обработку в синхронном контексте
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        # Получаем telegram_id по invoice_id
        telegram_id = loop.run_until_complete(get_telegram_id_by_invoice(inv_id))
        
        if not telegram_id:
            logger.error(f"[result.py] Платёж не найден: inv_id={inv_id}")
            return "OK", 200
        
        # Обновляем статус платежа
        loop.run_until_complete(update_payment_status(inv_id, "success"))
        
        # Активируем подписку пользователя
        loop.run_until_complete(activate_user_subscription(telegram_id))
        
        # Отправляем уведомление пользователю
        amount = float(out_sum)
        loop.run_until_complete(send_telegram_notification(telegram_id, amount))
        
        logger.info(f"[result.py] Платёж обработан успешно: inv_id={inv_id}, user_id={telegram_id}")
        
    except Exception as e:
        logger.error(f"[result.py] Ошибка обработки платежа: {e}")
    finally:
        loop.close()
    
    return "OK"


if __name__ == '__main__':
    port = int(os.getenv("RESULT_PORT", 5000))
    logger.info(f"[result.py] Запуск Flask-приложения на порту {port}")
    app.run(host='0.0.0.0', port=port, debug=False)
