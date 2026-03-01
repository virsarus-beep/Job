# -*- coding: utf-8 -*-
"""
================================================================================
# ЧЕК-ЛИСТ ПЕРЕД ОТПРАВКОЙ (ОБЯЗАТЕЛЬНО ВЫПОЛНИТЬ!)
# ================================================================================
# [x] 1. Обновить версию файла в заголовке (v.066)
# [x] 2. Обновить версию в CHANGELOG.md
# ================================================================================
================================================================================
# JobGen Bot v.068 — Telegram бот для генерации сопроводительных писем
# ============================================================================
#
# Назначение:
# — Основной файл бота с логикой обработки сообщений
# — Интеграция с aiogram 3.x
# — Машина состояний (FSM) для управления диалогом
# — Логирование всех сообщений в SQLite
#
# Новое в v.068:
# — Добавлена константа STYLE_DESCRIPTIONS с описаниями 7 стилей
# — Исправлен NameError: 'STYLE_DESCRIPTIONS' is not defined
#
# Новое в v.067:
# — Исправлена кнопка "📝 Изменить стиль": добавлен state.set_state(Form.vacancy_received)
# — Теперь при изменении стиля состояние корректно устанавливается перед показом меню
# — Обработчики выбора стилей (cb_style, cb_select_style) работают правильно
#
#=============================================================================
"""

import logging
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

# Загружаем переменные из .env файла
from dotenv import load_dotenv
load_dotenv()

# Добавление пути для импортов
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# === Настройка логирования ===
# Base directory of the project, used for constructing default paths
BASE_DIR = Path(__file__).parent

LOG_DIR = os.getenv("LOG_DIR", str(BASE_DIR / "logs"))
Path(LOG_DIR).mkdir(parents=True, exist_ok=True)

# Temporary directory for downloads/parsing
TEMP_DIR = os.getenv("TEMP_DIR", str(BASE_DIR / "temp"))
Path(TEMP_DIR).mkdir(parents=True, exist_ok=True)

# Создаём обработчики
# 1. Основной лог — всё INFO и выше
main_handler = logging.FileHandler(f"{LOG_DIR}/bot.log", mode='a', encoding='utf-8')
main_handler.setLevel(logging.INFO)
main_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))

# 2. Лог ошибок — только ERROR и CRITICAL  
error_handler = logging.FileHandler(f"{LOG_DIR}/bot_error.log", mode='a', encoding='utf-8')
error_handler.setLevel(logging.ERROR)
error_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))

# 3. Консоль
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))

# Настройка корневого логера
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    encoding='utf-8',
    handlers=[main_handler, error_handler, console_handler]
)

logger = logging.getLogger(__name__)


# === Aiogram ===
from aiogram import Bot, Dispatcher, types, F, Router
from aiogram.filters import Command, StateFilter, or_f
from aiogram.enums import ParseMode
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
    FSInputFile, BotCommand,
)
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.client.default import DefaultBotProperties


# === Модули проекта ===
import database
import models
import payments
import keyboards as kb
import aiosqlite
from database import DB_PATH


# =============================================================================
# 1. КОНФИГУРАЦИЯ
# =============================================================================

def _get_str(env_key: str, default: str) -> str:
    """Безопасно читает строку из окружения."""
    val = os.getenv(env_key, "")
    return val.strip() if val else default


def _get_int(env_key: str, default: int) -> int:
    """Безопасно читает int из окружения."""
    val = os.getenv(env_key, "")
    try:
        return int(val.strip()) if val else default
    except (ValueError, TypeError):
        return default


# Параметры бота
TOKEN = _get_str("TG_BOT_TOKEN")  # Требует переменной окружения TG_BOT_TOKEN в .env
BOT_ID = _get_int("BOT_ID", 8)
ADMIN_ID = _get_int("ADMIN_ID", 468889968)
NOTIFY_CHAT_ID = _get_int("NOTIFY_CHAT_ID", -1002802983497)


# =============================================================================
# 1a. MENU COMMANDS — Команды в меню ☰
# =============================================================================

# Список команд для меню бота (появляется при нажатии на ☰ справа от поля ввода)
# Команда /stats доступна только админу через ручной ввод
COMMANDS = [
    BotCommand(command="start", description="👋 Что умеет бот"),
    BotCommand(command="account", description="👤 Мой профиль"),
    BotCommand(command="premium", description="🔥 Премиум"),
    BotCommand(command="resume", description="📋 Отправить резюме"),
    BotCommand(command="vacancy", description="📋 Отправить новую вакансию"),
    BotCommand(command="settings", description="⚙️ Настройки"),
    BotCommand(command="help", description="🛠 Поддержка"),
]


async def setup_bot_commands():
    """Регистрирует команды бота в меню ☰.
    
    Примечание: Команды /stats и /model видны всем пользователям,
    но их обработчики проверяют admin_id и возвращают "доступ запрещён"
    для неадминистраторов.
    """
    try:
        await bot.set_my_commands(commands=COMMANDS)
        logger.info("[setup_bot_commands] Команды меню зарегистрированы успешно")
    except Exception as e:
        logger.error(f"[setup_bot_commands] Ошибка регистрации команд: {e}")


# =============================================================================
# 2. FSM СОСТОЯНИЯ
# =============================================================================

class Form(StatesGroup):
    """Машина состояний для сценария генерации письма."""
    
    # Начальные состояния
    new_user = State()
    main_menu = State()
    
    # Согласие на обработку персональных данных
    await_consent = State()
    
    # Сценарий резюме
    await_resume_file = State()
    await_resume_link = State()
    resume_parsing = State()
    resume_received = State()
    
    # Сценарий вакансии
    await_vacancy_input = State()
    await_vacancy_link = State()
    await_vacancy_text = State()
    vacancy_parsing = State()
    vacancy_received = State()
    
    # Генерация письма
    choose_style = State()
    generating_letter = State()
    style_confirmation = State()
    finished = State()


class PaymentStates(StatesGroup):
    """Состояния для оплаты."""
    awaiting_payment = State()
    payment_check = State()


class SupportStates(StatesGroup):
    """Состояния для обработки обращений в поддержку."""
    awaiting_request = State()  # Ожидание запроса от пользователя
    ticket_active = State()     # Тикет активен, поддержка может ответить


class PromoStates(StatesGroup):
    """Состояния для команды /promo — добавление бонусов пользователю."""
    awaiting_user_id = State()  # Ожидание ввода ID пользователя
    awaiting_bonus_amount = State()  # Ожидание ввода количества бонусов


# =============================================================================
# 2a. КОНСТАНТЫ ОПИСАНИЙ СТИЛЕЙ
# =============================================================================

STYLE_DESCRIPTIONS = {
    "standard": "Классический формат сопроводительного письма. Подходит для массовых откликов на вакансии.",
    "motivational": "Акцент на личной мотивации и ценностях кандидата. Показывает энтузиазм и интерес к компании.",
    "pitch": "Краткий и ёмкий стиль: проблема → решение → результат. Идеально для современных стартапов.",
    "narrative": "Формат storytelling: кандидат как герой истории. Рассказывает о карьерном пути и достижениях.",
    "case_based": "Конкретные примеры с цифрами и метриками. Демонстрирует результаты прошлой работы.",
    "problem_based": "Фокус на болях компании и предлагаемых решениях. Аналитический подход к потребностям работодателя.",
    "hybrid": "Сочетание аналитики, кейсов и мотивации. Универсальный стиль для большинства вакансий.",
}


# =============================================================================
# 3. ГЕНЕРАТОР ID ОБРАЩЕНИЙ
# =============================================================================

import random
import string

def generate_ticket_id() -> str:
    """Генерирует случайный 8-значный ID обращения."""
    chars = string.ascii_uppercase + string.digits
    return ''.join(random.choice(chars) for _ in range(8))


# =============================================================================
# 4. HELPER ФУНКЦИИ
# =============================================================================

bot = Bot(
    token=TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    timeout=10,
)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()
dp.include_router(router)


# =============================================================================
# 4. HELPER ФУНКЦИИ
# =============================================================================

async def send_and_log(
    user_id: int,
    username: str,
    text: str,
    reply_markup=None,
    parse_mode=ParseMode.HTML,
):
    """Отправляет сообщение и логирует его.
    
    Если у пользователя включена клавиатура вакансии — добавляет её к сообщению.
    Аватически заменяет MAIN_MENU_KEYBOARD на VACANCY_KEYBOARD для удобства.
    """
    # Проверяем, нужно ли добавить клавиатуру вакансии
    if reply_markup is None:
        # Проверяем в базе — есть ли у пользователя клавиатура вакансии
        has_keyboard = await database.user_has_vacancy_keyboard(user_id)
        if has_keyboard:
            reply_markup = kb.VACANCY_KEYBOARD
    elif reply_markup == kb.MAIN_MENU_KEYBOARD:
        # Если используется MAIN_MENU_KEYBOARD — проверяем, нужно ли заменить на VACANCY_KEYBOARD
        has_keyboard = await database.user_has_vacancy_keyboard(user_id)
        if has_keyboard:
            reply_markup = kb.VACANCY_KEYBOARD
    
    # Сохраняем сообщение бота в БД
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=BOT_ID,
        from_username=None,
        to_id=user_id,
        to_username=username,
        direction="from_bot",
        text=text,
        bot_id=BOT_ID,
    )
    
    # Отправляем сообщение
    return await bot.send_message(
        chat_id=user_id,
        text=text,
        reply_markup=reply_markup,
        parse_mode=parse_mode,
        link_preview_options=types.LinkPreviewOptions(is_disabled=True),
    )


async def is_admin(user_id: int) -> bool:
    """Проверяет, является ли пользователь админом."""
    return user_id == ADMIN_ID


# =============================================================================
# 4a. ФУНКЦИИ ПОДДЕРЖКИ
# =============================================================================

async def send_support_request_to_admin(
    ticket_id: str,
    user_id: int,
    username: str,
    message_text: str
):
    """Отправляет уведомление админу о новом обращении."""
    from datetime import datetime
    
    moscow_tz = datetime.now().strftime("%d.%m.%Y %H:%M") + " (МСК)"
    
    admin_text = (
        f"🚨 <b>НОВЫЙ ЗАПРОС В ПОДДЕРЖКУ</b>\n\n"
        f"📌 <b>ID обращения:</b> #{ticket_id}\n"
        f"👤 <b>Пользователь:</b> @{username}\n"
        f"🕐 <b>Время:</b> {moscow_tz}\n\n"
        f"📝 <b>Сообщение:</b>\n"
        f"{message_text}"
    )
    
    try:
        await bot.send_message(
            chat_id=NOTIFY_CHAT_ID,
            text=admin_text,
            parse_mode=ParseMode.HTML,
        )
        logger.info(f"[support] Уведомление отправлено в чат поддержки: ticket #{ticket_id}")
    except Exception as e:
        logger.error(f"[support] Ошибка отправки: {e}")


async def send_ticket_confirmation(user_id: int, username: str, ticket_id: str):
    """Отправляет пользователю подтверждение о принятии обращения."""
    confirmation_text = (
        f"✅ <b>Запрос принят в работу</b>\n\n"
        f"ID обращения: <code>#{ticket_id}</code>\n\n"
        f"Ваше сообщение передано в отдел поддержки. Мы ответим вам в кратчайшие сроки."
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=confirmation_text,
    )


async def send_resume_request(user_id: int, username: str, state: FSMContext, first_name: str = "Пользователь"):
    """Отправляет приветственное сообщение с просьбой отправить резюме."""
    await state.set_state(Form.await_resume_file)
    
    welcome_text = (
        f"👋 Привет, {first_name}! Я <b>JobGen</b>\n\n"
        f"Я помогаю создавать сопроводительные письма для откликов на вакансии, чтобы тебя взяли на работу.\n\n"
        f"Первым делом отправь мне своё резюме — я внимательно изучу твои ключевые навыки и опыт, чтобы выгодно тебя представить в сопроводительном письме.\n\n"
        f"Потом ты находишь вакансию, например, на hh.ru — и присылаешь мне её описание или ссылку. Я прочитаю не только требования, но и то, что написано между строк: что работодателю действительно нужно.\n\n"
        f"Через 30 секунд я пришлю тебе готовое сопроводительное письмо. Ты можешь скопировать его и сразу откликнуться или нажать кнопку, чтобы изменить стиль сообщения.\n\n"
        f"Мы вместе сможем выработать такой стиль ответов, чтобы тебе на 100% нравились мои тексты.\n\n"
        f"Попробуем? Отправь своё резюме для ознакомления."
    )
    
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(
        text="📎 Отправить резюме",
        callback_data="send_resume"
    ))
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=welcome_text,
        reply_markup=builder.as_markup(),
    )


# =============================================================================
# 5. КОМАНДА /START
# =============================================================================


@router.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    """Приветствие и регистрация пользователя."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    first_name = message.from_user.first_name or "Пользователь"
    
    # Логируем сообщение пользователя
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=message.text,
        bot_id=BOT_ID,
    )
    
    # Сохраняем/обновляем пользователя в БД
    is_new = await database.save_user(user_id, username, first_name)
    
    # Уведомление админу о новом пользователе
    if is_new:
        try:
            await bot.send_message(
                NOTIFY_CHAT_ID,
                f"📥 Новый пользователь зашел в JobGen\n\n"
                f"🔹 Пользователь: @{username}\n"
                f"🔹 Telegram ID: {user_id}",
                parse_mode=ParseMode.HTML,
            )
        except Exception as e:
            logger.warning(f"Не удалось отправить уведомление: {e}")
    
    # ВСЕГДА показываем приветствие с кнопкой "📎 Отправить резюме"
    # Проверка согласия происходит при нажатии на кнопку
    await send_resume_request(user_id, username, state, first_name)


async def ask_resume_file(user_id: int, username: str):
    """Просит отправить файл резюме (после принятия согласия)."""
    text = (
        "📄 <b>Теперь пришли своё резюме</b>\n\n"
        "Я умею читать:\n"
        "• 📎 Файлы PDF и DOC/DOCX\n"
        "• 📝 Обычный текст прямо в чате\n\n"
        "⚠️ Пожалуйста, не присылай фото или сканы, я не смогу их прочитать.\n\n"
        "Просто прикрепи файл или вставь текст своего резюме 👇"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
    )


# =============================================================================
# 5б. КОМАНДА /ACCOUNT
# =============================================================================

@router.message(Command("account"))
async def cmd_account(message: types.Message, state: FSMContext):
    """Показывает статистику пользователя."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    # Логируем команду
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=message.text,
        bot_id=BOT_ID,
    )
    
    # Сбрасываем счётчик если прошло 30 дней
    await database.reset_monthly_limits_if_needed(user_id)
    
    # Получаем данные пользователя
    tariff_info = await database.get_user_tariff_info(user_id)
    
    # Формируем текст
    tier_name = "PREMIUM" if tariff_info["is_pro"] else "FREE"
    period = tariff_info["period"]
    requests_used = tariff_info["requests_count"]
    requests_limit = tariff_info["limit"]
    
    text = (
        f"📊 <b>ВАША СТАТИСТИКА</b>\n\n"
        f"Тариф: {tier_name} ({requests_used}/{requests_limit} {period})\n\n"
        f"📄 Сгенерировано писем: {requests_used}\n\n"
        f"Нужно больше? Подключите /premium"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
    )


# =============================================================================
# 4a. КОМАНДА /VACANCY (ОТПРАВКА НОВОЙ ВАКАНСИИ)
# =============================================================================

@router.message(Command("vacancy"))
async def cmd_vacancy(message: types.Message, state: FSMContext):
    """Команда /vacancy — быстрый переход к отправке вакансии."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    # Логируем команду
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=message.text,
        bot_id=BOT_ID,
    )
    
    # Проверяем, есть ли резюме
    resume_data = await database.get_last_resume(user_id)
    if not resume_data:
        # Нет резюме — просим отправить
        await state.set_state(Form.await_resume_file)
        await ask_resume_file(user_id, username)
        return
    
    # Есть резюме — переходим к вводу вакансии
    await state.set_state(Form.await_vacancy_text)
    
    text = (
        "📋 <b>Отправьте вакансию</b>\n\n"
        "Скопируй всё описание (требования, обязанности, условия) и отправь сюда текстом 👇\n\n"
        "Я проанализирую, что важно работодателю, и напишу сопроводительное письмо специально под эту вакансию."
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
    )


# =============================================================================
# 4б. ОБРАБОТКА КНОПКИ "ОТПРАВИТЬ НОВУЮ ВАКАНСИЮ"
# =============================================================================

@router.message(F.text == "📋 Отправить новую вакансию")
async def handle_vacancy_button(message: types.Message, state: FSMContext):
    """Обработка нажатия на кнопку клавиатуры '📋 Отправить новую вакансию'."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    # Логируем нажатие
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 📋 Отправить новую вакансию]",
        bot_id=BOT_ID,
    )
    
    # Вызываем ту же логику, что и /vacancy
    await cmd_vacancy(message, state)


# =============================================================================
# 4b. КОМАНДА /premium
# =============================================================================

@router.message(Command("premium"))
async def cmd_premium(message: types.Message, state: FSMContext):
    """Показывает информацию о Premium-подписке с кнопкой оплаты."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    # Логируем команду
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=message.text,
        bot_id=BOT_ID,
    )
    
    # Генерируем invoice_id и ссылку для оплаты
    invoice_id = payments.generate_invoice_id()
    amount = payments.TARIFF_CONFIG["pro"]["price"]
    
    # Сохраняем платёж в БД
    await database.create_payment(user_id, invoice_id, amount, "pro")
    
    # Генерируем ссылку для оплаты
    payment_url = payments.generate_payment_link(invoice_id, amount, username, "pro")
    
    text = (
        "🎁 Премиум-подписка\n\n"
        "Расширьте возможности бота с Premium-подпиской:\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "БЕСПЛАТНО — навсегда 🔓\n\n"
        "• 10 запросов в месяц\n"
        "• Поддержка в Telegram\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "ПРЕМИУМ — 190 ₽/месяц 💎\n\n"
        "• 100 запросов в месяц\n"
        "• Приоритетная поддержка\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "Выберите тариф👇"
    )
    
    # Клавиатура с URL-кнопкой для оплаты
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💎 Премиум (190 ₽)", url=payment_url)],
        ]
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=keyboard,
    )


@router.callback_query(F.data == "buy_premium")
async def cb_buy_premium(callback: types.CallbackQuery, state: FSMContext):
    """Обработка кнопки '💎 Премиум (190 ₽)' — ссылка уже в кнопке, просто подтверждаем нажатие."""
    await callback.answer()
    
    # Получаем информацию о пользователе из callback
    user_id = callback.from_user.id
    username = callback.from_user.username or f"user_{user_id}"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 💎 Премиум (190 ₽)]",
        bot_id=BOT_ID,
    )
    
    # Генерируем invoice_id и сумму
    invoice_id = payments.generate_invoice_id()
    amount = payments.TARIFF_CONFIG["pro"]["price"]
    
    # Создаём запись о платеже в базе данных
    await database.create_payment(user_id, invoice_id, amount, "pro")
    
    # Генерируем ссылку для оплаты
    payment_url = payments.generate_payment_link(invoice_id, amount, username, "pro")
    
    # Создаём inline-кнопку с ссылкой на оплату
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить 190 ₽", url=payment_url)],
        ]
    )
    
    # Редактируем текущее сообщение — показываем кнопку с ссылкой
    text = (
        "💎 <b>Премиум-подписка</b>\n\n"
        f"Сумма: <b>{amount} ₽/месяц</b>\n\n"
        "Нажмите кнопку ниже для оплаты:"
    )
    
    await callback.message.edit_text(
        text=text,
        reply_markup=keyboard,
        parse_mode=ParseMode.HTML,
    )
    
    await callback.answer()


# =============================================================================
# 4b. КОМАНДА /SETTINGS (НАСТРОЙКИ)
# =============================================================================

@router.message(Command("settings"))
async def cmd_settings(message: types.Message, state: FSMContext):
    """Показывает настройки бота и позволяет выбрать модель AI."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    # Логируем команду
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=message.text,
        bot_id=BOT_ID,
    )
    
    # Получаем текущую модель пользователя
    current_model_id = await models.get_user_model(user_id)
    current_model_info = models.get_model_info(current_model_id)
    current_model_name = current_model_info["name"] if current_model_info else "Неизвестно"
    current_model_desc = current_model_info["description"] if current_model_info else ""
    
    # Формируем текст со списком всех моделей
    all_models = models.get_all_models()
    models_list = []
    for model_id, info in all_models.items():
        prefix = "👉 " if model_id == current_model_id else "  "
        models_list.append(f"{prefix}{info['name']} — {info['description']}")
    
    models_text = "\n".join(models_list)
    
    text = (
        f"⚙️ <b>Настройки</b>\n\n"
        f"Текущая модель: <b>{current_model_name}</b>\n\n"
        f"{models_text}\n\n"
        f"Выбери другую модель 👇"
    )
    
    # Создаём кнопки для выбора модели (в один ряд)
    builder = InlineKeyboardBuilder()
    
    # Собираем все кнопки моделей в один ряд
    model_buttons = []
    for model_id, info in all_models.items():
        if model_id != current_model_id:
            model_buttons.append(InlineKeyboardButton(
                text=info["name"],
                callback_data=f"set_model_{model_id}"
            ))
    
    # Добавляем все кнопки в один ряд
    if model_buttons:
        builder.row(*model_buttons)
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data.startswith("set_model_"))
async def cb_set_model(callback: types.CallbackQuery, state: FSMContext):
    """Обработка выбора модели пользователем."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Извлекаем ID модели из callback_data
    model_id = callback.data.replace("set_model_", "")
    
    # Проверяем, что модель существует
    model_info = models.get_model_info(model_id)
    if not model_info:
        await callback.answer("Модель не найдена", show_alert=True)
        return
    
    # Сохраняем выбор модели
    success = await models.set_user_model(user_id, model_id)
    
    if success:
        # Логируем изменение
        await database.save_message(
            owner_telegram_id=BOT_ID,
            from_id=user_id,
            from_username=username,
            to_id=BOT_ID,
            to_username=None,
            direction="from_client",
            text=f"[Изменена модель на: {model_info['name']}]",
            bot_id=BOT_ID,
        )
        
        # Отправляем сообщение об успешном изменении
        success_text = (
            f"✅ <b>Модель изменена!</b>\n\n"
            f"Теперь используется: <b>{model_info['name']}</b>\n"
            f"📝 {model_info['description']}"
        )
        
        await bot.send_message(
            chat_id=user_id,
            text=success_text,
            parse_mode=ParseMode.HTML,
        )
        
        await callback.answer(f"✅ {model_info['name']}")
    else:
        await callback.answer("Ошибка сохранения", show_alert=True)


# =============================================================================
# 5a. КНОПКА "ОТПРАВИТЬ РЕЗЮМЕ"
# =============================================================================

@router.callback_query(F.data == "send_resume")
async def cb_send_resume(callback: types.CallbackQuery, state: FSMContext):
    """Обработка кнопки '📎 Отправить резюме' — проверяет согласие."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 📎 Отправить резюме]",
        bot_id=BOT_ID,
    )
    
    # Проверяем, давал ли пользователь согласие
    user = await database.get_user(user_id)
    
    if user and user.get('consent_given'):
        # Согласие уже есть — сразу просим резюме
        await state.set_state(Form.await_resume_file)
        await ask_resume_file(user_id, username)
    else:
        # Нужно принять согласие
        await state.set_state(Form.await_consent)
        
        consent_text = (
            "Отлично, начинаем!\n"
            "Чтобы я мог работать с твоим резюме и вакансиями, мне нужно твоё согласие\n\n"
            f"📄 <a href=\"{kb.AGREEMENT_URL}\">Пользовательское соглашение</a>\n"
            f"🔒 <a href=\"{kb.PRIVACY_URL}\">Политика конфиденциальности</a>\n\n"
            f"Нажимая «Принимаю», ты соглашаешься с <a href=\"{kb.PERSONAL_DATA_URL}\">обработкой персональных данных</a> и <a href=\"{kb.MARKETING_URL}\">рекламными рассылками</a>."
        )
        
        await send_and_log(
            user_id=user_id,
            username=username,
            text=consent_text,
            reply_markup=kb.get_consent_keyboard(),
        )
    
    await callback.answer()


# =============================================================================
# 5б. СОГЛАСИЕ НА ОБРАБОТКУ ДАННЫХ
# =============================================================================

@router.callback_query(F.data == "accept_consent", StateFilter(Form.await_consent))
async def cb_accept_consent(callback: types.CallbackQuery, state: FSMContext):
    """Обрабатывает принятие согласия и переходит к вводу резюме."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: ☑️ Принимаю]",
        bot_id=BOT_ID,
    )
    
    # Сохраняем согласие в БД
    await database.save_consent(user_id)
    
    await state.set_state(Form.await_resume_file)
    
    text = (
        "📄 <b>Теперь пришли своё резюме</b>\n\n"
        "Я умею читать:\n"
        "• 📎 Файлы PDF и DOC/DOCX\n"
        "• 📝 Обычный текст прямо в чате\n\n"
        "⚠️ Пожалуйста, не присылай фото или сканы, я не смогу их прочитать.\n\n"
        "Просто прикрепи файл или вставь текст своего резюме 👇"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
    )
    
    await callback.answer()


# =============================================================================
# 6. КОМАНДА /RESUME
# =============================================================================

@router.message(Command("resume"))
async def cmd_resume(message: types.Message, state: FSMContext):
    """Запрос резюме — пропускает согласие если уже дано."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    first_name = message.from_user.first_name or "Пользователь"
    
    # Логируем сообщение
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=message.text,
        bot_id=BOT_ID,
    )
    
    # Проверяем, давал ли пользователь согласие
    user = await database.get_user(user_id)
    
    if user and user.get('consent_given'):
        # Уже принял согласие — сразу просим резюме
        await state.set_state(Form.await_resume_file)
        await ask_resume_file(user_id, username)
    else:
        # Нужно принять согласие
        await state.set_state(Form.await_consent)
        
        consent_text = (
            "Чтобы я мог работать с твоим резюме и вакансиями, мне нужно твоё согласие\n\n"
            f"📄 <a href=\"{kb.AGREEMENT_URL}\">Пользовательское соглашение</a>\n"
            f"🔒 <a href=\"{kb.PRIVACY_URL}\">Политика конфиденциальности</a>\n\n"
            f"Нажимая «Принимаю», ты соглашаешься с <a href=\"{kb.PERSONAL_DATA_URL}\">обработкой персональных данных</a> и <a href=\"{kb.MARKETING_URL}\">рекламными рассылками</a>."
        )
        
        await send_and_log(
            user_id=user_id,
            username=username,
            text=consent_text,
            reply_markup=kb.get_consent_keyboard(),
        )


# =============================================================================
# 7. СОГЛАСИЕ НА ОБРАБОТКУ ДАННЫХ
# =============================================================================

@router.callback_query(F.data == "send_resume", StateFilter(Form.await_consent))
async def cb_send_resume(callback: types.CallbackQuery, state: FSMContext):
    """Показывает экран согласия на обработку персональных данных."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 📎 Отправить резюме]",
        bot_id=BOT_ID,
    )
    
    consent_text = (
        "Отлично, начинаем!\n"
        "Чтобы я мог работать с твоим резюме и вакансиями, мне нужно твоё согласие\n\n"
        f"📄 <a href=\"{kb.AGREEMENT_URL}\">Пользовательское соглашение</a>\n"
        f"🔒 <a href=\"{kb.PRIVACY_URL}\">Политика конфиденциальности</a>\n\n"
        f"Нажимая «Принимаю», ты соглашаешься с <a href=\"{kb.PERSONAL_DATA_URL}\">обработкой персональных данных</a> и <a href=\"{kb.MARKETING_URL}\">рекламными рассылками</a>."
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=consent_text,
        reply_markup=kb.get_consent_keyboard(),
    )
    
    await callback.answer()


@router.callback_query(F.data == "accept_consent", StateFilter(Form.await_consent))
async def cb_accept_consent(callback: types.CallbackQuery, state: FSMContext):
    """Обрабатывает принятие согласия и переходит к вводу резюме."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: ☑️ Принимаю]",
        bot_id=BOT_ID,
    )
    
    # Сохраняем согласие в БД
    await database.save_consent(user_id)
    
    await state.set_state(Form.await_resume_file)
    
    text = (
        "📄 <b>Теперь пришли своё резюме</b>\n\n"
        "Я умею читать:\n"
        "• 📎 Файлы PDF и DOC/DOCX\n"
        "• 📝 Обычный текст прямо в чате\n\n"
        "⚠️ Пожалуйста, не присылай фото или сканы, я не смогу их прочитать.\n\n"
        "Просто прикрепи файл или вставь текст своего резюме 👇"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
    )
    
    await callback.answer()

@router.callback_query(F.data == "menu_new_letter", StateFilter(Form.main_menu))
async def cb_new_letter(callback: types.CallbackQuery, state: FSMContext):
    """Начало создания нового письма."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 📝 Новое письмо]",
        bot_id=BOT_ID,
    )
    
    await state.set_state(Form.await_resume_file)
    
    text = (
        "📄 <b>Теперь пришли своё резюме</b>\n\n"
        "Я умею читать:\n"
        "• 📎 Файлы PDF и DOC/DOCX\n"
        "• 📝 Обычный текст прямо в чате\n\n"
        "⚠️ Пожалуйста, не присылай фото или сканы, я не смогу их прочитать.\n\n"
        "Просто прикрепи файл или вставь текст своего резюме 👇"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_back_keyboard("back_to_menu"),
    )
    
    await callback.answer()


@router.callback_query(F.data == "menu_profile", StateFilter(Form.main_menu))
async def cb_profile(callback: types.CallbackQuery, state: FSMContext):
    """Просмотр профиля."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 👤 Профиль]",
        bot_id=BOT_ID,
    )
    
    tariff_info = await database.get_user_tariff_info(user_id)
    last_resume = await database.get_last_resume(user_id)
    last_vacancy = await database.get_last_vacancy(user_id)
    
    # Формируем сообщение профиля
    profile_text = (
        f"👤 <b>Ваш профиль</b>\n\n"
        f"🆔 Telegram ID: <code>{user_id}</code>\n"
        f"👤 @{username}\n\n"
        f"💎 <b>Тариф:</b> {tariff_info['tier_name']}\n"
        f"📊 <b>Использовано:</b> {tariff_info['remaining']}/{tariff_info['limit']} писем\n"
        f"📅 <b>Период:</b> {tariff_info['period']}\n"
    )
    
    if tariff_info["subscription_end"]:
        profile_text += f"⏰ <b>Подписка до:</b> {tariff_info['subscription_end']}\n"
    
    profile_text += "\n"
    
    if last_resume:
        profile_text += f"📄 <b>Последнее резюме:</b>\n{last_resume.get('link', 'Ссылка')}\n"
    
    if last_vacancy:
        profile_text += f"\n🎯 <b>Последняя вакансия:</b>\n{last_vacancy.get('link', 'Ссылка')}\n"
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=profile_text,
        reply_markup=kb.get_profile_keyboard(),
    )
    
    await callback.answer()


@router.callback_query(F.data == "menu_pro", StateFilter(Form.main_menu))
async def cb_pro(callback: types.CallbackQuery, state: FSMContext):
    """Информация о подписке Pro."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 💎 Pro]",
        bot_id=BOT_ID,
    )
    
    tariff_info = await database.get_user_tariff_info(user_id)
    
    if tariff_info["is_pro"]:
        text = (
            "💎 <b>У вас уже есть подписка Pro!</b>\n\n"
            f"📊 Осталось писем: {tariff_info['remaining']}/{tariff_info['limit']}\n"
            f"⏰ Подписка действует до: {tariff_info['subscription_end'] or 'неограниченно'}\n\n"
            "Спасибо за поддержку проекта! 🎉"
        )
        reply_markup = kb.get_back_keyboard("menu_back")
    else:
        text = (
            "💎 <b>Подписка Pro</b>\n\n"
            "<b>Что вы получаете:</b>\n"
            "• 100 сопроводительных писем в месяц\n"
            "• Приоритетная поддержка\n"
            "• Ранний доступ к новым функциям\n\n"
            "<b>Стоимость:</b> 190 ₽/месяц\n\n"
            "Хотите оформить подписку?"
        )
        reply_markup = kb.get_pay_keyboard()
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=reply_markup,
    )
    
    await callback.answer()


@router.callback_query(F.data == "menu_settings", StateFilter(Form.main_menu))
async def cb_settings(callback: types.CallbackQuery, state: FSMContext):
    """Настройки бота."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: ⚙️ Настройки]",
        bot_id=BOT_ID,
    )
    
    current_model = models.get_current_model()
    model_info = models.get_model_info(current_model)
    
    text = (
        "⚙️ <b>Настройки</b>\n\n"
        f"<b>Текущая модель:</b> {model_info['name']}\n"
        f"<i>{model_info['description']}</i>\n\n"
        "Выберите действие:"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_settings_keyboard(),
    )
    
    await callback.answer()


# =============================================================================
# 7. ВВОД РЕЗЮМЕ
# =============================================================================

@router.message(StateFilter(Form.await_resume_file), F.document)
async def handle_resume_document(message: types.Message, state: FSMContext):
    """Обработка документа резюме (PDF, DOC, DOCX)."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    document = message.document
    file_name = document.file_name or "resume"
    file_ext = Path(file_name).suffix.lower()
    
    # Проверяем по расширению файла
    allowed_extensions = ['.pdf', '.doc', '.docx']
    
    if file_ext not in allowed_extensions:
        await send_and_log(
            user_id=user_id,
            username=username,
            text="⚠️ <b>Неподдерживаемый формат файла</b>\n\n"
                 "Поддерживаются форматы:\n"
                 "• PDF (.pdf)\n"
                 "• Word (.doc, .docx)\n\n"
                 "Пожалуйста, отправьте резюме в поддерживаемом формате.",
            reply_markup=kb.get_back_keyboard("back_to_consent"),
        )
        return
    
    # Логируем
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=f"[Документ: {file_name}]",
        bot_id=BOT_ID,
    )
    
    await state.set_state(Form.resume_parsing)
    
    # Уведомление о парсинге
    await send_and_log(
        user_id=user_id,
        username=username,
        text=f"📄 <b>Получен файл:</b> {file_name}\n\n"
             "🔄 <b>Читаю резюме...</b>\n\n"
             "Пожалуйста, подождите...",
    )
    
    # Скачиваем файл во временную папку (конфигурируется через TEMP_DIR)
    file_path = os.path.join(TEMP_DIR, f"resume_{user_id}_{document.file_id}{file_ext}")
    Path(TEMP_DIR).mkdir(parents=True, exist_ok=True)
    
    try:
        await bot.download(document, destination=file_path)
        
        # Парсим документ
        resume_data = await models.parse_document_resume(file_path)
        
        # Удаляем временный файл
        Path(file_path).unlink(missing_ok=True)
        
        if "error" in resume_data:
            await send_and_log(
                user_id=user_id,
                username=username,
                text=f"🚫 <b>Ошибка чтения файла</b>\n\n{resume_data['error']}\n\n"
                     "Попробуйте отправить резюме в другом формате или вставьте текст вручную.",
                reply_markup=kb.get_back_keyboard("back_to_consent"),
            )
            await state.set_state(Form.await_resume_file)
            return
        
        # Сохраняем резюме
        await database.save_resume(user_id, f"file://{file_name}", resume_data)
        
        await state.set_state(Form.resume_received)
        
        # Показываем результат
        name = resume_data.get("name", "Кандидат")
        skills = resume_data.get("skills", [])
        skills_text = ", ".join(skills[:5]) if skills else "не указаны"
        
        vacancy_text = (
            "✅ <b>Принято!</b>\n\n"
            "Я внимательно прочитал твоё резюме и запомнил ключевые навыки, опыт и то, чем ты можешь заинтересовать работодателя.\n\n"
            "📋 <b>Теперь скопируй описание вакансии</b>\n\n"
            "Найди вакансию, скопируй всё описание (требования, обязанности, условия) и отправь сюда текстом.\n\n"
            "Я проанализирую, что важно работодателю, и напишу сопроводительное письмо специально под эту вакансию."
        )
        
        await send_and_log(
            user_id=user_id,
            username=username,
            text=vacancy_text,
        )
        
    except Exception as e:
        logger.error(f"[bot] Ошибка обработки документа: {e}")
        await send_and_log(
            user_id=user_id,
            username=username,
            text="🚫 <b>Произошла ошибка при чтении файла</b>\n\n"
                 "Попробуйте отправить резюме в виде текста или ссылки.",
            reply_markup=kb.get_back_keyboard("back_to_consent"),
        )
        await state.set_state(Form.await_resume_file)


@router.message(StateFilter(Form.await_resume_file), F.text.startswith("http"))
async def handle_resume_link(message: types.Message, state: FSMContext):
    """Обработка ссылки на резюме."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    link = message.text.strip()
    
    # Логируем сообщение
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=link,
        bot_id=BOT_ID,
    )
    
    await state.set_state(Form.resume_parsing)
    
    # Парсим резюме
    await send_and_log(
        user_id=user_id,
        username=username,
        text="🔄 <b>Парсинг резюме...</b>\n\nПожалуйста, подождите...",
    )
    
    resume_data = await models.parse_hh_resume(link)
    
    if "error" in resume_data:
        await send_and_log(
            user_id=user_id,
            username=username,
            text=f"🚫 <b>Ошибка парсинга резюме</b>\n\n{resume_data['error']}\n\n"
                 "Попробуйте отправить резюме в виде текста или файла.",
            reply_markup=kb.get_back_keyboard("back_to_consent"),
        )
        await state.set_state(Form.await_resume_file)
        return
    
    # Сохраняем резюме
    await database.save_resume(user_id, link, resume_data)
    
    await state.set_state(Form.resume_received)
    
    vacancy_text = (
        "✅ <b>Принято!</b>\n\n"
        "Я внимательно прочитал твоё резюме и запомнил ключевые навыки, опыт и то, чем ты можешь заинтересовать работодателя.\n\n"
        "📋 <b>Теперь скопируй описание вакансии</b>\n\n"
        "Найди вакансию, скопируй всё описание (требования, обязанности, условия) и отправь сюда текстом.\n\n"
        "Я проанализирую, что важно работодателю, и напишу сопроводительное письмо специально под эту вакансию."
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=vacancy_text,
    )


@router.message(StateFilter(Form.await_resume_file))
async def handle_resume_text(message: types.Message, state: FSMContext):
    """Обработка текста резюме."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    text_resume = message.text.strip()
    
    # Логируем сообщение
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=text_resume,
        bot_id=BOT_ID,
    )
    
    # Сохраняем резюме как текст
    resume_data = {"raw_text": text_resume, "name": "Введено вручную"}
    await database.save_resume(user_id, "manual", resume_data)
    
    await state.set_state(Form.resume_received)
    
    vacancy_text = (
        "✅ <b>Принято!</b>\n\n"
        "Я внимательно прочитал твоё резюме и запомнил ключевые навыки, опыт и то, чем ты можешь заинтересовать работодателя.\n\n"
        "📋 <b>Теперь скопируй описание вакансии</b>\n\n"
        "Найди вакансию, скопируй всё описание (требования, обязанности, условия) и отправь сюда текстом.\n\n"
        "Я проанализирую, что важно работодателю, и напишу сопроводительное письмо специально под эту вакансию."
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=vacancy_text,
    )


# =============================================================================
# 8. ВВОД ВАКАНСИИ
# =============================================================================

@router.callback_query(F.data == "input_link", or_f(StateFilter(Form.await_vacancy_input), StateFilter(Form.resume_received)))
async def cb_vacancy_link(callback: types.CallbackQuery, state: FSMContext):
    """Пользователь выбрал ввод ссылки на вакансию."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 🔗 Ссылка на вакансию]",
        bot_id=BOT_ID,
    )
    
    await state.set_state(Form.await_vacancy_link)
    
    text = (
        "🔗 <b>Отправьте ссылку на вакансию</b>\n\n"
        "Поддерживаются ссылки HeadHunter.\n"
        "Пример: https://hh.ru/vacancy/123456789\n\n"
        "Или нажмите 'Назад' для выбора другого способа."
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_back_keyboard("back_to_vacancy_input"),
    )
    
    await callback.answer()


@router.callback_query(F.data == "input_text", or_f(StateFilter(Form.await_vacancy_input), StateFilter(Form.resume_received)))
async def cb_vacancy_text(callback: types.CallbackQuery, state: FSMContext):
    """Пользователь выбрал ввод текста вакансии."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие кнопки
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 📝 Текст вакансии]",
        bot_id=BOT_ID,
    )
    
    await state.set_state(Form.await_vacancy_text)
    
    text = (
        "📝 <b>Введите текст вакансии</b>\n\n"
        "Скопируйте и вставьте описание вакансии:\n"
        "• Требования\n"
        "• Обязанности\n"
        "• Условия\n\n"
        "Или нажмите 'Назад' для выбора другого способа."
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_cancel_keyboard("back_to_vacancy_input"),
    )
    
    await callback.answer()


@router.callback_query(F.data.startswith("back_to_vacancy_input"), StateFilter(Form))
async def cb_back_to_vacancy_input(callback: types.CallbackQuery, state: FSMContext):
    """Возврат к выбору способа ввода вакансии."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    await state.set_state(Form.await_vacancy_input)
    
    text = "🎯 <b>Отправьте вакансию</b>\n\nКак вам удобнее?"
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_input_type_keyboard(),
    )
    
    await callback.answer()


@router.message(StateFilter(Form.resume_received))
async def handle_vacancy_direct_text(message: types.Message, state: FSMContext):
    """Обработка прямого текста вакансии (без выбора способа ввода).
    
    Пользователь может сразу вставить текст вакансии после сохранения резюме.
    """
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    text_vacancy = message.text.strip()
    
    # Проверяем, что это не команда
    if text_vacancy.startswith('/'):
        return
    
    # Проверяем длину текста
    if len(text_vacancy) < 50:
        await send_and_log(
            user_id=user_id,
            username=username,
            text="⚠️ <b>Кажется, это слишком коротко</b>\n\n"
                 "Пожалуйста, скопируй <b>полное описание вакансии</b>:\n"
                 "• Требования к кандидату\n"
                 "• Обязанности\n"
                 "• Условия работы\n\n"
                 "Отправь полное описание — так я смогу написать качественное сопроводительное письмо.",
        )
        return
    
    # Логируем сообщение
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=text_vacancy,
        bot_id=BOT_ID,
    )
    
    # Сохраняем вакансию
    vacancy_data = {"raw_text": text_vacancy}
    await database.save_vacancy(user_id, text=text_vacancy, parsed_data=vacancy_data)
    
    # Включаем клавиатуру с кнопкой вакансии
    await database.enable_vacancy_keyboard(user_id)
    
    await state.set_state(Form.vacancy_received)
    
    # Сразу генерируем письмо в стиле HYBRID (по умолчанию)
    await generate_letter(user_id, username, "hybrid", state)


@router.message(StateFilter(Form.await_vacancy_link))
async def handle_vacancy_link(message: types.Message, state: FSMContext):
    """Обработка ссылки на вакансию."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    link = message.text.strip()
    
    # Логируем сообщение
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=link,
        bot_id=BOT_ID,
    )
    
    # Проверяем, что это ссылка
    if not link.startswith("http"):
        await send_and_log(
            user_id=user_id,
            username=username,
            text="🚫 Пожалуйста, отправьте корректную ссылку",
            reply_markup=kb.get_cancel_keyboard("back_to_vacancy_input"),
        )
        return
    
    await state.set_state(Form.vacancy_parsing)
    
    # Парсим вакансию
    await send_and_log(
        user_id=user_id,
        username=username,
        text="🔄 <b>Парсинг вакансии...</b>\n\nПожалуйста, подождите...",
    )
    
    vacancy_data = await models.parse_hh_vacancy(link)
    
    if "error" in vacancy_data:
        await send_and_log(
            user_id=user_id,
            username=username,
            text=f"🚫 <b>Ошибка парсинга вакансии</b>\n\n{vacancy_data['error']}\n\nПопробуйте ввести текст вакансии вручную.",
            reply_markup=kb.get_input_type_keyboard(),
        )
        await state.set_state(Form.await_vacancy_input)
        return
    
    # Сохраняем вакансию
    await database.save_vacancy(user_id, link, parsed_data=vacancy_data)
    
    # Включаем клавиатуру с кнопкой вакансии
    await database.enable_vacancy_keyboard(user_id)
    
    await state.set_state(Form.vacancy_received)
    
    # Сразу генерируем письмо в стиле HYBRID (по умолчанию)
    await generate_letter(user_id, username, "hybrid", state)


@router.message(StateFilter(Form.await_vacancy_text))
async def handle_vacancy_text(message: types.Message, state: FSMContext):
    """Обработка текста вакансии."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    text_vacancy = message.text.strip()
    
    # Проверяем длину текста
    if len(text_vacancy) < 50:
        await send_and_log(
            user_id=user_id,
            username=username,
            text="⚠️ <b>Кажется, это слишком коротко</b>\n\n"
                 "Пожалуйста, скопируй <b>полное описание вакансии</b>:\n"
                 "• Требования к кандидату\n"
                 "• Обязанности\n"
                 "• Условия работы\n\n"
                 "Отправь полное описание — так я смогу написать качественное сопроводительное письмо.",
        )
        return
    
    # Логируем сообщение
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=text_vacancy,
        bot_id=BOT_ID,
    )
    
    # Сохраняем вакансию
    vacancy_data = {"raw_text": text_vacancy}
    await database.save_vacancy(user_id, text=text_vacancy, parsed_data=vacancy_data)
    
    # Включаем клавиатуру с кнопкой вакансии
    await database.enable_vacancy_keyboard(user_id)
    
    await state.set_state(Form.vacancy_received)
    
    # Сразу генерируем письмо в стиле HYBRID (по умолчанию)
    await generate_letter(user_id, username, "hybrid", state)


async def choose_style(user_id: int, username: str):
    """Переход к выбору стиля письма."""
    text = (
        "✍️ <b>Выберите стиль сопроводительного письма</b>\n\n"
        "Мы подготовили 7 проверенных стилей, которые повышают отклик работодателей.\n\n"
        "📋 <b>Стандартный</b> — классический формат для массовых откликов\n"
        "🎯 <b>Мотивационный</b> — фокус на личной мотивации и ценностях\n"
        "💥 <b>Питч-стиль</b> — краткий и ёмкий: проблема-решение-результат\n"
        "📖 <b>Нарративный</b> — storytelling: вы герой истории\n"
        "📊 <b>Кейс-ориентированный</b> — конкретные примеры с цифрами\n"
        "⚠️ <b>Проблемно-ориентированный</b> — анализ болей компании\n"
        "🎭 <b>Гибридный сторителлинг</b> — аналитика + кейсы + мотивация\n\n"
        "👇 Выберите стиль:"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_style_selection_keyboard(),
    )


# =============================================================================
# 9. ВЫБОР СТИЛЯ И ГЕНЕРАЦИЯ
# =============================================================================

@router.callback_query(F.data.startswith("style_"), StateFilter(Form.vacancy_received))
async def cb_style(callback: types.CallbackQuery, state: FSMContext):
    """Выбор стиля письма — показываем информацию о стиле."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    style_id = callback.data.replace("style_", "")
    
    # Получаем информацию о стиле
    style_info = models.get_style_info(style_id)
    if not style_info:
        await callback.answer("❌ Стиль не найден")
        return
    
    description = STYLE_DESCRIPTIONS.get(style_id, style_info.get("description", ""))
    
    text = (
        f"✍️ <b>{style_info['name']}</b>\n\n"
        f"{description}\n\n"
        "Хотите сгенерировать письмо в этом стиле?"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_style_info_keyboard(style_id),
    )
    
    await callback.answer()


@router.callback_query(F.data.startswith("select_style_"), StateFilter(Form.vacancy_received))
async def cb_select_style(callback: types.CallbackQuery, state: FSMContext):
    """Пользователь выбрал стиль — запускаем генерацию."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    style_id = callback.data.replace("select_style_", "")
    
    # Сохраняем выбранный стиль
    await state.update_data(selected_style=style_id)
    await state.set_state(Form.generating_letter)
    
    # Запускаем генерацию
    await generate_letter(user_id, username, style_id, state)
    
    await callback.answer()


@router.callback_query(F.data == "back_to_styles", StateFilter(Form.vacancy_received))
async def cb_back_to_styles(callback: types.CallbackQuery, state: FSMContext):
    """Возврат к выбору стиля."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    await choose_style(user_id, username)
    await callback.answer()


@router.callback_query(F.data == "change_style")
async def cb_change_style(callback: types.CallbackQuery, state: FSMContext):
    """Пользователь хочет изменить стиль — показываем меню выбора 7 стилей."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    # Логируем нажатие
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Нажата кнопка: 📝 Изменить стиль]",
        bot_id=BOT_ID,
    )
    
    # Устанавливаем состояние vacancy_received для корректной работы обработчиков выбора стилей
    await state.set_state(Form.vacancy_received)
    
    # Вызываем choose_style — показывает меню 7 стилей
    await choose_style(user_id, username)
    
    await callback.answer()


# =============================================================================
# 9b. ГЕНЕРАЦИЯ ПИСЬМА
# =============================================================================

async def generate_letter(user_id: int, username: str, style: str, state: FSMContext):
    """Генерация сопроводительного письма.
    
    Args:
        user_id: ID пользователя
        username: Username пользователя
        style: ID выбранного стиля
        state: Контекст FSM для управления состояниями
    """
    # Проверяем лимиты
    can_make, message = await database.can_make_request(user_id)
    if not can_make:
        await send_and_log(
            user_id=user_id,
            username=username,
            text=message,
            reply_markup=kb.get_pay_keyboard(),
        )
        await state.set_state(Form.main_menu)
        return
    
    # Получаем данные
    resume_data = await database.get_last_resume(user_id)
    vacancy_data = await database.get_last_vacancy(user_id)
    
    if not resume_data or not vacancy_data:
        await send_and_log(
            user_id=user_id,
            username=username,
            text="🚫 Ошибка: данные не найдены. Начните заново.",
            reply_markup=kb.MAIN_MENU_KEYBOARD,
        )
        await state.set_state(Form.main_menu)
        return
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text="✍️ <b>Генерация письма...</b>\n\nЭто займёт 10-30 секунд...",
    )
    
    # Генерируем письмо (теперь возвращает словарь)
    result = await models.generate_cover_letter(
        resume_data=resume_data.get("parsed_data", {}),
        vacancy_data=vacancy_data.get("parsed_data", {}),
        style=style,
        telegram_id=user_id,
    )
    
    letter = result.get("letter", "")
    style_used = result.get("style_used", style)
    style_name = result.get("style_name", style)
    
    if letter.startswith("🚫"):
        await send_and_log(
            user_id=user_id,
            username=username,
            text=f"{letter}\n\nПопробуйте позже или выберите другую модель.",
            reply_markup=kb.MAIN_MENU_KEYBOARD,
        )
        await state.set_state(Form.main_menu)
        return
    
    # Увеличиваем счётчик запросов
    await database.increment_requests(user_id)
    
    # Инкрементируем счётчик для проверки сброса лимитов
    await database.reset_monthly_limits_if_needed(user_id)
    
    # Сохраняем письмо и стиль в состоянии
    await state.update_data(generated_letter=letter, used_style=style_used, used_style_name=style_name)
    await state.set_state(Form.style_confirmation)
    
    # Показываем письмо
    text = (
        "✅ <b>Ответ на вакансию готов!</b>\n\n"
        f"<pre>{letter}</pre>\n\n"
        f"💡 <i>Стиль: {style_name}</i>\n\n"
        "📋 Скопируйте текст выше и отправьте работодателю в сопроводительном письме."
    )
    
    # Отправляем письмо
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=None,
    )
    
    # Второе сообщение — предложение изменить стиль
    change_style_text = (
        "🔄 <b>Хотите изменить стиль письма?</b>\n\n"
        "👇 Нажмите кнопку ниже, чтобы выбрать другой стиль:"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=change_style_text,
        reply_markup=kb.get_change_style_keyboard(),
    )


# =============================================================================
# 10. ПОДТВЕРЖДЕНИЕ СТИЛЯ (упрощённое — теперь стиль меняется через выбор)
# =============================================================================

@router.callback_query(F.data.startswith("style_"), StateFilter(Form.style_confirmation))
async def cb_style_from_confirmation(callback: types.CallbackQuery, state: FSMContext):
    """Пользователь хочет изменить стиль из экрана подтверждения."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    style_id = callback.data.replace("style_", "")
    
    # Получаем информацию о стиле
    style_info = models.get_style_info(style_id)
    if not style_info:
        await callback.answer("❌ Стиль не найден")
        return
    
    description = STYLE_DESCRIPTIONS.get(style_id, style_info.get("description", ""))
    
    # Получаем текущее письмо
    state_data = await state.get_data()
    current_letter = state_data.get("generated_letter", "")
    
    text = (
        f"✍️ <b>{style_info['name']}</b>\n\n"
        f"{description}\n\n"
        f"<b>Текущее письмо:</b>\n{current_letter[:300]}...\n\n"
        "Хотите сгенерировать письмо в этом стиле?"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_style_info_keyboard(style_id),
    )
    
    await callback.answer()


@router.callback_query(F.data.startswith("select_style_"), StateFilter(Form.style_confirmation))
async def cb_select_style_from_confirmation(callback: types.CallbackQuery, state: FSMContext):
    """Пользователь выбрал новый стиль — регенерируем и сохраняем."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    style_id = callback.data.replace("select_style_", "")
    
    # Сохраняем стиль пользователя
    await models.set_user_style(user_id, style_id)
    
    # Запускаем генерацию с новым стилем
    await generate_letter(user_id, username, style_id, state)
    
    await callback.answer()


@router.callback_query(F.data == "back_to_styles", StateFilter(Form.style_confirmation))
async def cb_back_to_styles_from_confirmation(callback: types.CallbackQuery, state: FSMContext):
    """Возврат к выбору стиля из режима подтверждения."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    state_data = await state.get_data()
    letter = state_data.get("generated_letter", "")
    style_name = state_data.get("used_style_name", "")
    
    text = (
        "🔄 <b>Хотите изменить стиль?</b>\n\n"
        f"<b>Текущее письмо:</b>\n{letter[:300]}...\n\n"
        f"<i>Сейчас используется «{style_name}» стиль</i>\n\n"
        "👇 Выберите новый стиль:"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_style_selection_keyboard(),
    )
    
    await callback.answer()


# =============================================================================
# 11. ЗАВЕРШЕНИЕ И ВОЗВРАТ В МЕНЮ
# =============================================================================

@router.callback_query(F.data == "regenerate", StateFilter(Form.finished))
async def cb_regenerate(callback: types.CallbackQuery, state: FSMContext):
    """Перегенерация письма."""
    await cb_new_letter(callback, state)


@router.callback_query(F.data == "new_letter", StateFilter(Form.finished))
async def cb_new_letter_from_finished(callback: types.CallbackQuery, state: FSMContext):
    """Создание нового письма."""
    await cb_new_letter(callback, state)


@router.callback_query(F.data == "back_to_menu", StateFilter(Form.finished))
async def cb_back_to_menu(callback: types.CallbackQuery, state: FSMContext):
    """Возврат в главное меню."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    tariff_info = await database.get_user_tariff_info(user_id)
    
    text = (
        f"📋 <b>Главное меню</b>\n\n"
        f"📊 Тариф: {tariff_info['tier_name']}\n"
        f"📝 Осталось: {tariff_info['remaining']}/{tariff_info['limit']} писем"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.MAIN_MENU_KEYBOARD,
    )
    
    await state.set_state(Form.main_menu)
    
    await callback.answer()


# =============================================================================
# 12. КОМАНДА /PAY
# =============================================================================

@router.message(Command("pay"))
async def cmd_pay(message: types.Message, state: FSMContext):
    """Оплата подписки Pro."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    tariff_info = await database.get_user_tariff_info(user_id)
    
    if tariff_info["is_pro"]:
        text = (
            "💎 <b>У вас уже есть подписка Pro!</b>\n\n"
            f"📊 Осталось писем: {tariff_info['remaining']}/{tariff_info['limit']}\n"
            "Спасибо за поддержку! 🎉"
        )
        await send_and_log(user_id, username, text, reply_markup=kb.MAIN_MENU_KEYBOARD)
        return
    
    # Создаём платёж
    invoice_id = payments.generate_invoice_id()
    amount = payments.TARIFF_CONFIG["pro"]["price"]
    
    # Сохраняем платёж в БД
    await database.create_payment(user_id, invoice_id, amount, "pro")
    
    # Генерируем ссылку
    payment_url = payments.generate_payment_link(invoice_id, amount, username, "pro")
    
    text = (
        "💳 <b>Оформление подписки Pro</b>\n\n"
        f"💰 Стоимость: {amount} ₽/месяц\n"
        f"📊 Лимит: 100 писем\n\n"
        "Нажмите кнопку ниже для перехода к оплате:"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_payment_url_keyboard(payment_url),
    )
    
    await state.set_state(PaymentStates.awaiting_payment)


# =============================================================================
# 13. КОМАНДА /PROFILE
# =============================================================================

@router.message(Command("profile"))
async def cmd_profile(message: types.Message, state: FSMContext):
    """Просмотр профиля."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    tariff_info = await database.get_user_tariff_info(user_id)
    
    text = (
        f"👤 <b>Ваш профиль</b>\n\n"
        f"🆔 ID: <code>{user_id}</code>\n"
        f"👤 @{username}\n\n"
        f"💎 <b>Тариф:</b> {tariff_info['tier_name']}\n"
        f"📊 <b>Использовано:</b> {tariff_info['remaining']}/{tariff_info['limit']}\n"
        f"📅 <b>Период:</b> {tariff_info['period']}\n"
    )
    
    if tariff_info["subscription_end"]:
        text += f"\n⏰ <b>Подписка до:</b> {tariff_info['subscription_end']}"
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.MAIN_MENU_KEYBOARD,
    )


# =============================================================================
# 14a. КОМАНДА /TEST_PAY (ТЕСТОВЫЙ ПЛАТЁЖ 3 РУБЛЯ)
# =============================================================================

@router.message(Command("test_pay"))
async def cmd_test_pay(message: types.Message, state: FSMContext):
    """Тестовый платёж 3 рубля — только для админов."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    # Проверяем, что это админ
    if not await is_admin(user_id):
        await send_and_log(
            user_id=user_id,
            username=username,
            text="🚫 <b>Доступ запрещён</b>\n\nЭта команда доступна только администраторам.",
        )
        return
    
    # Логируем команду
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Команда: /test_pay]",
        bot_id=BOT_ID,
    )
    
    # Генерируем ссылку на тестовый платёж и получаем invoice_id
    invoice_id, payment_url = payments.generate_test_payment_link(user_id, username)
    
    # Сохраняем платёж в базу (статус waiting_payment — ожидание оплаты)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """INSERT INTO payments (telegram_id, invoice_id, amount, tariff_type, currency, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, invoice_id, 3.0, "test", "RUB", "waiting_payment", datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        )
        await db.commit()
    
    text = (
        "🧪 <b>ТЕСТОВЫЙ ПЛАТЁЖ</b>\n\n"
        "Сумма: <b>3 рубля</b>\n\n"
        "После оплаты:\n"
        "• Вы получите уведомление в боте\n"
        "• Уведомление будет отправлено в чат админов\n"
        "• Тариф НЕ будет изменён\n\n"
        "Нажмите кнопку ниже для перехода к оплате:"
    )
    
    # Клавиатура с кнопкой оплаты
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить 3 ₽", url=payment_url)],
        ]
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=keyboard,
    )


# =============================================================================
# 14b. КОМАНДА /STATS (СТАТИСТИКА БОТА)
# =============================================================================

@router.message(Command("stats"))
async def cmd_stats(message: types.Message, state: FSMContext):
    """Показывает статистику бота — только для админов."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    # Проверяем, что это админ
    if not await is_admin(user_id):
        await send_and_log(
            user_id=user_id,
            username=username,
            text="🚫 <b>Доступ запрещён</b>\n\nЭта команда доступна только администраторам.",
        )
        return
    
    # Логируем команду
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=message.text,
        bot_id=BOT_ID,
    )
    
    # Получаем статистику
    stats = await database.get_bot_stats()
    
    # Форматируем сообщение
    text = (
        f"📈 <b>СТАТИСТИКА JOBGEN</b>\n\n"
        f"👥 <b>ПОЛЬЗОВАТЕЛИ</b>\n"
        f"├ Всего пользователей: {stats['total_users']}\n"
        f"├ Новых за 7 дней: {stats['new_users_7days']}\n"
        f"└ Premium: {stats['premium_users']}\n\n"
        f"📄 <b>ГЕНЕРАЦИЯ ПИСЕМ</b>\n"
        f"└ Всего создано: {stats['total_letters']}\n\n"
        f"💰 <b>ОПЛАТЫ</b>\n"
        f"├ Успешных платежей: {stats['total_payments']}\n"
        f"└ Общая сумма: {stats['total_revenue']} ₽"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
    )


# =============================================================================
# 14c. КОМАНДА /PROMO (ДОБАВЛЕНИЕ БОНУСОВ)
# =============================================================================

@router.message(Command("promo"))
async def cmd_promo(message: types.Message, state: FSMContext):
    """Добавление бонусных запросов пользователю — только для админов."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    # Проверяем, что это админ
    if not await is_admin(user_id):
        await send_and_log(
            user_id=user_id,
            username=username,
            text="🚫 <b>Доступ запрещён</b>\n\nЭта команда доступна только администраторам.",
        )
        return
    
    # Логируем команду
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text="[Команда: /promo]",
        bot_id=BOT_ID,
    )
    
    # Переходим в состояние ожидания ID пользователя
    await state.set_state(PromoStates.awaiting_user_id)
    
    text = (
        "🎁 <b>Добавление бонусов пользователю</b>\n\n"
        "Введите Telegram ID пользователя, которому нужно добавить бонусы:"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_cancel_keyboard("cancel_promo"),
    )


@router.message(StateFilter(PromoStates.awaiting_user_id))
async def handle_promo_user_id(message: types.Message, state: FSMContext):
    """Обработка ввода ID пользователя для команды /promo."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    target_id_text = message.text.strip()
    
    # Проверяем, что это не команда
    if target_id_text.startswith('/'):
        return
    
    # Проверяем, что введен корректный ID
    try:
        target_id = int(target_id_text)
    except ValueError:
        await send_and_log(
            user_id=user_id,
            username=username,
            text="⚠️ <b>Некорректный ID</b>\n\n"
                 "Пожалуйста, введите числовой Telegram ID пользователя.",
            reply_markup=kb.get_cancel_keyboard("cancel_promo"),
        )
        return
    
    # Сохраняем target_id в состоянии
    await state.update_data(promo_target_id=target_id)
    
    # Проверяем, существует ли пользователь
    target_user = await database.get_user(target_id)
    if target_user:
        tariff_info = await database.get_user_tariff_info(target_id)
        text = (
            f"✅ <b>Пользователь найден</b>\n\n"
            f"🆔 ID: <code>{target_id}</code>\n"
            f"👤 @{target_user.get('username', '-')}\n"
            f"💎 Тариф: {tariff_info['tier_name']}\n"
            f"📊 Текущий лимит: {tariff_info['requests_count']}/{tariff_info['limit']}\n\n"
            f"🎁 <b>Введите количество бонусов для добавления:</b>"
        )
    else:
        text = (
            f"⚠️ <b>Пользователь не найден</b>\n\n"
            f"Пользователь с ID <code>{target_id}</code> ещё не запускал бота.\n"
            f"Бонусы будут начислены при первом запуске.\n\n"
            f"🎁 <b>Введите количество бонусов для добавления:</b>"
        )
    
    # Переходим в состояние ожидания количества бонусов
    await state.set_state(PromoStates.awaiting_bonus_amount)
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.get_cancel_keyboard("cancel_promo"),
    )


@router.message(StateFilter(PromoStates.awaiting_bonus_amount))
async def handle_promo_amount(message: types.Message, state: FSMContext):
    """Обработка ввода количества бонусов."""
    admin_id = message.from_user.id
    username = message.from_user.username or "-"
    amount_text = message.text.strip()
    
    # Проверяем, что это не команда
    if amount_text.startswith('/'):
        return
    
    # Проверяем, что введено корректное число
    try:
        bonus_amount = int(amount_text)
        if bonus_amount <= 0:
            raise ValueError
    except ValueError:
        await send_and_log(
            user_id=admin_id,
            username=username,
            text="⚠️ <b>Некорректное количество</b>\n\n"
                 "Пожалуйста, введите положительное число.",
            reply_markup=kb.get_cancel_keyboard("cancel_promo"),
        )
        return
    
    # Получаем сохранённый target_id
    state_data = await state.get_data()
    target_id = state_data.get('promo_target_id')
    
    if not target_id:
        await send_and_log(
            user_id=admin_id,
            username=username,
            text="🚫 <b>Ошибка</b>\n\n"
                 "Не найден ID пользователя. Начните заново с команды /promo",
        )
        await state.clear()
        return
    
    # Добавляем бонусы
    success = await database.add_user_bonus(target_id, bonus_amount)
    
    if success:
        # Получаем обновлённую информацию о пользователе
        target_user = await database.get_user(target_id)
        tariff_info = await database.get_user_tariff_info(target_id)
        
        text = (
            f"✅ <b>Бонусы успешно начислены!</b>\n\n"
            f"👤 Пользователь: @{target_user.get('username', '-')}\n"
            f"🆔 ID: <code>{target_id}</code>\n"
            f"🎁 Добавлено бонусов: +{bonus_amount}\n\n"
            f"📊 <b>Новый лимит:</b> {tariff_info['requests_count']}/{tariff_info['limit']}\n"
            f"📊 <b>Бонусы:</b> {tariff_info['extra_limit']}\n\n"
            f"Бонусы действуют до следующего сброса лимитов."
        )
        
        # Логируем админу
        await send_and_log(
            user_id=admin_id,
            username=username,
            text=text,
        )
        
        logger.info(f"[promo] Бонусы добавлены: admin={admin_id}, target={target_id}, amount={bonus_amount}")
    else:
        await send_and_log(
            user_id=admin_id,
            username=username,
            text="🚫 <b>Ошибка</b>\n\n"
                 "Не удалось начислить бонусы. Попробуйте ещё раз.",
            reply_markup=kb.get_cancel_keyboard("cancel_promo"),
        )
    
    # Сбрасываем состояние
    await state.clear()


@router.callback_query(F.data == "cancel_promo", StateFilter(PromoStates))
async def cb_cancel_promo(callback: types.CallbackQuery, state: FSMContext):
    """Отмена команды /promo."""
    user_id = callback.from_user.id
    username = callback.from_user.username or "-"
    
    await state.clear()
    
    text = "🚫 <b>Операция отменена</b>"
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
    )
    
    await callback.answer()
async def cmd_help(message: types.Message, state: FSMContext):
    """Обращение в поддержку."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    # Логируем команду
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=message.text,
        bot_id=BOT_ID,
    )
    
    # Переходим в состояние ожидания запроса
    await state.set_state(SupportStates.awaiting_request)
    
    text = (
        "🛠 <b>Центр поддержки AI Lab</b>\n\n"
        "Если у вас есть вопросы по работе сервиса, предложения по улучшению или сложности с оплатой — напишите нам прямо здесь.\n\n"
        "Наша команда проверит ваш запрос и ответит в течение 15 минут."
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
    )


@router.message(StateFilter(SupportStates.awaiting_request))
async def handle_help_request(message: types.Message, state: FSMContext):
    """Обработка запроса в поддержку от пользователя."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    message_text = message.text.strip()
    
    # Проверяем, что это не команда
    if message_text.startswith('/'):
        return
    
    # Генерируем ID обращения
    ticket_id = generate_ticket_id()
    
    # Логируем сообщение пользователя
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=f"[Запрос в поддержку #{ticket_id}]: {message_text}",
        bot_id=BOT_ID,
    )
    
    # Отправляем подтверждение пользователю
    await send_ticket_confirmation(user_id, username, ticket_id)
    
    # Отправляем уведомление админу
    await send_support_request_to_admin(ticket_id, user_id, username, message_text)
    
    # Сохраняем ticket_id в состоянии
    await state.update_data(support_ticket_id=ticket_id)
    
    # Переходим в состояние активного тикета
    await state.set_state(SupportStates.ticket_active)


@router.message(StateFilter(SupportStates.ticket_active))
async def handle_help_active(message: types.Message, state: FSMContext):
    """Обработка сообщений в активном тикете."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    message_text = message.text.strip()
    
    # Проверяем, что это не команда
    if message_text.startswith('/'):
        return
    
    # Получаем ticket_id
    state_data = await state.get_data()
    ticket_id = state_data.get('support_ticket_id', 'UNKNOWN')
    
    # Логируем сообщение пользователя
    await database.save_message(
        owner_telegram_id=BOT_ID,
        from_id=user_id,
        from_username=username,
        to_id=BOT_ID,
        to_username=None,
        direction="from_client",
        text=f"[Сообщение в активном тикете #{ticket_id}]: {message_text}",
        bot_id=BOT_ID,
    )
    
    # Уведомляем админа о новом сообщении
    from datetime import datetime
    moscow_tz = datetime.now().strftime("%d.%m.%Y %H:%M") + " (МСК)"
    
    admin_text = (
        f"💬 <b>НОВОЕ СООБЩЕНИЕ В ТИКЕТЕ</b>\n\n"
        f"📌 <b>ID обращения:</b> #{ticket_id}\n"
        f"👤 <b>Пользователь:</b> @{username}\n"
        f"🕐 <b>Время:</b> {moscow_tz}\n\n"
        f"📝 <b>Сообщение:</b>\n"
        f"{message_text}"
    )
    
    try:
        await bot.send_message(
            chat_id=NOTIFY_CHAT_ID,
            text=admin_text,
            parse_mode=ParseMode.HTML,
        )
    except Exception as e:
        logger.error(f"[support] Ошибка уведомления: {e}")
    
    # Отвечаем пользователю
    await send_and_log(
        user_id=user_id,
        username=username,
        text="📨 Ваше сообщение передано в поддержку. Ожидайте ответа.",
    )


# =============================================================================
# 15. ПЕРЕХОД В ГЛАВНОЕ МЕНЮ
# =============================================================================

@router.message(F.text == "☰", StateFilter(Form))
async def handle_menu_button(message: types.Message, state: FSMContext):
    """Обработка кнопки Меню."""
    await cmd_start(message, state)


@router.message(F.text == "❌ Отмена", StateFilter(Form))
async def handle_cancel(message: types.Message, state: FSMContext):
    """Обработка кнопки Отмена."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    tariff_info = await database.get_user_tariff_info(user_id)
    
    text = (
        "📋 <b>Главное меню</b>\n\n"
        f"📊 Тариф: {tariff_info['tier_name']}\n"
        f"📝 Осталось: {tariff_info['remaining']}/{tariff_info['limit']} писем"
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.MAIN_MENU_KEYBOARD,
    )
    
    await state.set_state(Form.main_menu)


# =============================================================================
# 16. DEFAULT HANDLER
# =============================================================================

@router.message(StateFilter(Form.main_menu))
async def handle_main_menu(message: types.Message, state: FSMContext):
    """Обработка сообщений в главном меню."""
    user_id = message.from_user.id
    username = message.from_user.username or "-"
    
    tariff_info = await database.get_user_tariff_info(user_id)
    
    text = (
        "📋 <b>Главное меню</b>\n\n"
        f"📊 Тариф: {tariff_info['tier_name']}\n"
        f"📝 Осталось: {tariff_info['remaining']}/{tariff_info['limit']} писем\n\n"
        "Пожалуйста, выберите действие из меню."
    )
    
    await send_and_log(
        user_id=user_id,
        username=username,
        text=text,
        reply_markup=kb.MAIN_MENU_KEYBOARD,
    )


# =============================================================================
# 17. ЗАПУСК БОТА
# =============================================================================

# Глобальный флаг для graceful shutdown
shutdown_event = asyncio.Event()


async def graceful_shutdown():
    """Graceful shutdown — закрываем соединения."""
    logger.info("[main] Начало graceful shutdown...")
    
    # Устанавливаем флаг остановки
    shutdown_event.set()
    
    # Закрываем соединения с БД
    try:
        await database.close_db_connection()
        logger.info("[main] Соединения с БД закрыты")
    except Exception as e:
        logger.warning(f"[main] Ошибка при закрытии БД: {e}")
    
    logger.info("[main] Graceful shutdown завершён")


def signal_handler(signum, frame):
    """Обработчик сигналов SIGTERM/SIGINT."""
    logger.info(f"[main] Получен сигнал {signum} — останавливаем polling...")
    # Устанавливаем флаг, который проверит polling
    shutdown_event.set()


async def main():
    """Запуск бота."""
    logger.info("[main] Запуск JobGen Bot...")
    
    # Регистрируем обработчики сигналов
    import signal
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    logger.info("[main] Обработчики сигналов установлены")
    
    # Загружаем промты
    models.load_prompts()
    logger.info("[main] Промты загружены")
    
    # Инициализируем соединения с БД
    await database.init_db_connection()
    await database.init_chat_history_connection()
    logger.info("[main] Соединения с БД созданы")
    
    # Создаём таблицы
    await database.init_database()
    logger.info("[main] Таблицы БД готовы")
    
    # Регистрируем команды меню ☰
    await setup_bot_commands()
    logger.info("[main] Команды меню зарегистрированы")
    
    # Уведомление админу о старте
    try:
        await bot.send_message(
            NOTIFY_CHAT_ID,
            "🟢 JobGen Bot запущен"
        )
        logger.info("[main] Уведомление о старте отправлено")
    except Exception as e:
        logger.warning(f"[main] Не удалось отправить уведомление о старте: {e}")
    
    # Запускаем polling с остановкой по SIGTERM
    logger.info("[main] Запуск polling...")
    await dp.start_polling(bot, stop_signals=("SIGTERM", "SIGINT"))
    
    # После остановки polling выполняем graceful_shutdown
    logger.info("[main] Polling остановлен — выполняем shutdown...")
    await graceful_shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("[main] Бот остановлен")
