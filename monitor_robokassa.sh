#!/bin/bash
# =============================================================================
# JobGen Bot - Monitor Robokassa Endpoint v.001
# =============================================================================
# Назначение: Проверка работоспособности callback URL Robokassa
# Запуск: Через cron (каждые 5 минут)
# =============================================================================

# Загрузка конфигурации
# Определяем директорию скрипта, чтобы работать от относительных путей
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
source "$SCRIPT_DIR/.env"

# Константы
TELEGRAM_BOT_TOKEN="${TG_BOT_TOKEN}"
ADMIN_ID="${ADMIN_ID}"
WEBHOOK_URL="https://your-domain.com/api/robokassa/result"
LOG_FILE="$SCRIPT_DIR/logs/monitor_robokassa.log"

# Дата и время
DATE=$(date "+%Y-%m-%d %H:%M:%S")

# Логирование
echo "[$DATE] Проверка Robokassa endpoint..." >> "$LOG_FILE"

# Тест endpoint (POST запрос с тестовыми данными)
RESPONSE=$(curl -s -w "\n%{http_code}" -X POST "$WEBHOOK_URL" \
  -d "OutSum=1" \
  -d "InvId=999999" \
  -d "SignatureValue=test" \
  -d "MerchantLogin=${ROBOKASSA_LOGIN}")

# Извлекаем HTTP код и тело ответа
HTTP_CODE=$(echo "$RESPONSE" | tail -n1)
BODY=$(echo "$RESPONSE" | head -n-1)

# Проверяем результат
if [ "$HTTP_CODE" = "200" ] || [ "$HTTP_CODE" = "400" ]; then
    # Система работает корректно
    echo "[$DATE] OK - HTTP Code: $HTTP_CODE, Response: $BODY" >> "$LOG_FILE"
    exit 0
else
    # Система сломана - отправляем уведомление
    MESSAGE="🚨 <b>ALERT: Robokassa Endpoint Broken!</b>%0A%0A"
    MESSAGE+="Date: $DATE%0A"
    MESSAGE+="HTTP Code: $HTTP_CODE%0A"
    MESSAGE+="Response: $BODY%0A%0A"
    MESSAGE+="<b>Что делать:</b>%0A"
    MESSAGE+="1. Проверить Nginx: nginx -t%0A"
    MESSAGE+="2. Проверить конфигурацию Robokassa%0A"
    MESSAGE+="3. Проверить логи: journalctl -u jobgen_bot -f%0A"
    MESSAGE+="4. При необходимости восстановить из бекапа"

    # Отправляем уведомление в Telegram
    curl -s -X POST "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/sendMessage" \
      -d "chat_id=$ADMIN_ID" \
      -d "text=$MESSAGE" \
      -d "parse_mode=HTML"

    echo "[$DATE] ERROR - Отправлено уведомление админу" >> "$LOG_FILE"
    exit 1
fi
