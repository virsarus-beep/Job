# 📩 JobGen Bot

**AI-ассистент для генерации сопроводительных писем через Telegram**

[![Python 3.14](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Telegram Bot API](https://img.shields.io/badge/Telegram%20Bot-aiogram--3.x-blue.svg)](https://aiogram.dev/)
[![Status: Active Development](https://img.shields.io/badge/Status-Active%20Development-brightgreen.svg)](https://github.com/)

---

## 🎯 О проекте

**JobGen Bot** — Telegram-бот, который использует искусственный интеллект для создания персонализированных сопроводительных писем. Бот анализирует резюме кандидата и описание вакансии, затем генерирует качественное письмо в выбранном стиле коммуникации.

**Идеальное решение для:**
- Соискателей, которые часто отправляют резюме
- Рекрутеров, нуждающихся в масштабировании коммуникации
- HR-агентств с большим объемом корреспонденции

---

## ✨ Основные возможности

| Функция | Описание |
|---------|---------|
| 🔧 **Множество стилей письма** | Профессиональный, дружелюбный, краткий, формальный, на основе примеров, гибридный |
| 🤖 **AI-генерация** | Интеграция с LLM-моделями (HuggingFace, OpenRouter, Novita) |
| 💾 **Сохранение истории** | Все письма логируются в SQLite БД |
| 💳 **Система платежей** | Подписки (Free 10/месяц, Pro 100/месяц) через Robokassa |
| 📊 **Статистика пользователя** | Отслеживание использованных писем и лимитов |
| 🔐 **Безопасность** | Все секреты в .env, исходный код чист |
| 🚀 **Асинхронная архитектура** | Использует asyncio для высокой производительности |

---

## 🛠️ Технологический стек

**Backend:**
- ![Python](https://img.shields.io/badge/Python-3.14-blue) — основной язык
- ![aiogram](https://img.shields.io/badge/aiogram-3.25-blue) — Telegram Bot API
- ![SQLite](https://img.shields.io/badge/SQLite-асинхр.-green) — база данных

**AI & LLM:**
- **HuggingFace Inference API** — DeepSeek, Qwen, MiniMax модели
- **OpenRouter API** — альтернативные LLM
- **Novita API** — дополнительные провайдеры

**Дополнительно:**
- `aiohttp` (3.13.3) + `BeautifulSoup4` (4.14.3) — парсинг веб-страниц
- `PyPDF2` (3.0.1) + `python-docx` (1.1.2) — работа с документами
- `cryptography` — безопасность платежей
- `python-dotenv` — управление конфигурацией

---

## 📁 Структура проекта

```
JobGen Bot/
├── bot.py                      # Точка входа бота, обработчики команд
├── database.py                 # Асинхронная работа с SQLite
├── models.py                   # Интеграция с LLM-моделями
├── keyboards.py                # Telegram клавиатуры и кнопки
├── payments.py                 # Система платежей Robokassa
├── result.py                   # Flask сервер для webhook платежей
│
├── requirements.txt            # Зависимости Python
├── .env.example                # Шаблон конфигурации
├── .gitignore                  # Правила для Git
├── README.md                   # Документация (этот файл)
│
├── prompts/                    # Системные промты для LLM
│   ├── professional.txt
│   ├── friendly.txt
│   ├── formal.txt
│   ├── short.txt
│   ├── narrative.txt
│   ├── problem_based.txt
│   └── hybrid.txt
│
├── logs/                       # Логи приложения (не в Git)
├── temp/                       # Временные файлы (не в Git)
└── venv/                       # Виртуальное окружение (не в Git)
```

---

## 🚀 Быстрый старт

### Требования

- Python 3.14+
- pip (менеджер пакетов Python)
- macOS / Linux / Windows

### 1. Установка

```bash
# Клонирование проекта
git clone https://github.com/YOUR_USERNAME/jobgen-bot.git
cd jobgen-bot

# Создание виртуального окружения
python3 -m venv venv
source venv/bin/activate  # На Windows: venv\Scripts\activate

# Установка зависимостей
pip install -r requirements.txt
```

### 2. Настройка конфигурации

```bash
# Копирование шаблона
cp .env.example .env

# Редактирование .env с вашими значениями
nano .env  # или используйте ваш редактор
```

### 3. Запуск бота

```bash
# Активизируйте venv (если ещё не активирован)
source venv/bin/activate

# Запуск бота
python bot.py
```

**Ожидаемый вывод:**
```
[INFO] Запуск JobGen Bot... ✅
[INFO] Соединения с БД созданы ✅
[INFO] Команды меню зарегистрированы ✅
[INFO] Запуск polling...
```

---

## ⚙️ Конфигурация

Все параметры хранятся в файле `.env` (см. `.env.example`):

### Telegram Bot

```bash
TG_BOT_TOKEN=<ваш_токен_от_BotFather>     # Получить: https://t.me/BotFather
BOT_ID=<ID_бота>                           # Числовой ID бота
ADMIN_ID=<ваш_telegram_id>                 # Для админ-уведомлений
NOTIFY_CHAT_ID=<ID_чата>                   # Группа уведомлений
```

### LLM API Ключи

```bash
HF_TOKEN=<huggingface_token>               # https://huggingface.co/settings/tokens
OPENROUTER_API_KEY=<openrouter_key>        # https://openrouter.ai/keys
SERPER_API_KEY=<serper_key>                # https://serper.dev/
NOVITA_API_KEY=<novita_key>                # https://api.novita.ai/
```

### База данных

```bash
DB_PATH=jobgen_bot.db                      # Путь к SQLite БД
CHAT_HISTORY_DB_PATH=chat_history.db       # Центральная история (опционально)
```

### Платежи

```bash
ROBOKASSA_LOGIN=<ваш_логин>                # Лицензия Robokassa
ROBOKASSA_PASS1=<пароль_1>                 # Для Request URL
ROBOKASSA_PASS2=<пароль_2>                 # Для Result URL
ROBOKASSA_TEST_MODE=True                   # True для тестирования
```

### Пути

```bash
PROMPTS_DIR=prompts                        # Директория с промтами
LOG_DIR=logs                               # Директория с логами
TEMP_DIR=temp                              # Временные файлы
```

**⚠️ Важно:** Никогда не коммитьте настоящий `.env` в Git. Используйте только `.env.example` с заглушками.

---

## 📊 Использование

### Для конечных пользователей

1. **Запуск в Telegram** — найти бота по username
2. **/start** — начать диалог
3. **Загрузить резюме** — ссылка или текст
4. **Выбрать вакансию** — ссылка или описание
5. **Выбрать стиль** — из предложенных вариантов
6. **Получить письмо** — готовое сопроводительное письмо

### Для разработчиков

**Запуск локально:**
```bash
source venv/bin/activate
python bot.py
```

**Логирование:**
```bash
tail -f logs/bot.log
```

**Проверка БД:**
```bash
sqlite3 jobgen_bot.db "SELECT COUNT(*) FROM users;"
```

---

## 🔐 Безопасность

- **Секреты в .env** — все токены и пароли хранятся в `.env`, исключенном из Git
- **.gitignore** — защищает от случайной загрузки секретов
- **No hardcoded tokens** — никаких API ключей в коде
- **Encrypted payments** — данные платежей защищены подписью Robokassa
- **Audit logs** — все операции логируются в SQLite

**Рекомендации:**
- Никогда не делитесь `.env` с коллегами
- Используйте отдельные ключи для разработки и production
- Регулярно ротируйте API ключи
- Включите GitHub Secret Scanning для репозитория

---

## 📈 Производительность

- ⚡ **Асинхронная архитектура** — обработка 100+ пользователей одновременно
- 💾 **Легкая БД** — SQLite вместо тяжелых СУБД
- 🔄 **Кэширование** — результаты LLM кэшируются в памяти
- 🚀 **Быстрый ответ** — среднее время ответа 2-5 сек

---

## 🚀 Развертывание

### macOS (launchd)

Бот автоматически запускается при загрузке системы через launchd:

```bash
# Загрузка сервиса
launchctl load ~/Library/LaunchAgents/com.jobgen.bot.plist

# Выгрузка сервиса
launchctl unload ~/Library/LaunchAgents/com.jobgen.bot.plist

# Проверка статуса
launchctl list | grep jobgen
```

### Linux (systemd)

```bash
# Копирование и включение сервиса
sudo cp jobgen_bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable jobgen_bot
sudo systemctl start jobgen_bot

# Проверка логов
sudo journalctl -u jobgen_bot -f
```

---

## 🤝 Контакты и поддержка

- **Проблема?** → Создайте Issue в GitHub
- **Идея?** → Предложите через Pull Request
- **Вопрос?** → Напишите в обсуждениях

---

## 📜 Лицензия

Проект распространяется под лицензией **MIT**.
Это означает: вы можете свободно использовать, изменять и распространять код — при условии сохранения уведомления об авторских правах.
Подробности: [LICENSE](LICENSE)

---

## 📝 Об авторе

**Разработал Alex Penkin**

> 💼 Этот проект создан как кейс для портфолио.  
> Код открыт для изучения, но не предназначен для прямого использования в production без адаптации.

Проект демонстрирует:
- 🏗️ Асинхронное программирование на Python (asyncio)
- 🤖 Интеграцию с Telegram Bot API (aiogram)
- 🧠 Работу с LLM API (HuggingFace, OpenRouter, Novita)
- 💾 Асинхронную работу с БД (SQLite async)
- 💳 Интеграцию с платежными системами (Robokassa)
- 🔐 Практики безопасности (управление секретами, .env, .gitignore)
- 📦 DevOps (systemd, launchd, Docker-ready)

---

## 🔄 Дорожная карта

- [ ] Поддержка PDF-резюме через OCR
- [ ] Интеграция с LinkedIn API
- [ ] Шаблоны писем для разных позиций
- [ ] Многоязычная поддержка
- [ ] Web-интерфейс для управления
- [ ] Статистика по успешности писем

---

**⭐ Если проект вам нравится — поставьте звезду!**
