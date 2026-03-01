# -*- coding: utf-8 -*-
"""
================================================================================
# ЧЕК-ЛИСТ ПЕРЕД ОТПРАВКОЙ (ОБЯЗАТЕЛЬНО ВЫПОЛНИТЬ!)
# ================================================================================
# [x] 1. Обновить версию файла в заголовке (v.010)
# [x] 2. Обновить версию в CHANGELOG.md
# ================================================================================
================================================================================
# JobGen Keyboards v.010 — Клавиатуры и кнопки для Telegram бота
# ============================================================================
#
# Назначение:
# — Reply-клавиатуры (основное меню)
# — Inline-клавиатуры (выбор стиля, подтверждение)
# — Кнопки навигации и действий
# — Клавиатура вакансии (новая)
#
# Новое в v.010:
# — Добавлена функция get_change_style_keyboard() с кнопкой "📝 Изменить стиль"
#
#=============================================================================
"""

from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder


# =============================================================================
# 1. REPLY-КЛАВИАТУРЫ (ГЛАВНОЕ МЕНЮ)
# =============================================================================

REPLY_MENU_TEXT = "☰"

MAIN_MENU_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📝 Новое письмо")],
        [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="⚙️ Настройки")],
        [KeyboardButton(text="💎 Pro")],
    ],
    resize_keyboard=True,
    is_persistent=True,
    input_field_placeholder="Выберите действие..."
)

# Клавиатура с кнопкой "📋 Отправить новую вакансию"
# Появляется после первой отправленной вакансии и остаётся навсегда
VACANCY_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📋 Отправить новую вакансию")],
    ],
    resize_keyboard=True,
    is_persistent=True,
    input_field_placeholder="Введите ссылку или текст вакансии..."
)

BACK_TO_MENU_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text=REPLY_MENU_TEXT)],
    ],
    resize_keyboard=True,
    is_persistent=True,
    input_field_placeholder="Вернуться в меню..."
)

CANCEL_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="❌ Отмена")],
    ],
    resize_keyboard=True,
    is_persistent=True,
    input_field_placeholder="Отмена..."
)


# =============================================================================
# 2. INLINE-КЛАВИАТУРЫ — СТИЛИ ПИСЕМ (НОВАЯ СИСТЕМА 7 СТИЛЕЙ)
# =============================================================================

def get_style_selection_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру выбора стиля сопроводительного письма.
    
    Кнопки (5 рядов):
    1. Стандартный | Мотивационный
    2. Питч-стиль | Нарративный
    3. Кейс-ориентированный
    4. Проблемно-ориентированный
    5. Гибридный сторителлинг
    """
    builder = InlineKeyboardBuilder()
    
    # Ряд 1: Стандартный + Мотивационный
    builder.row(
        InlineKeyboardButton(text="Стандартный", callback_data="style_standard"),
        InlineKeyboardButton(text="Мотивационный", callback_data="style_motivational")
    )
    
    # Ряд 2: Питч-стиль + Нарративный
    builder.row(
        InlineKeyboardButton(text="Питч-стиль", callback_data="style_pitch"),
        InlineKeyboardButton(text="Нарративный", callback_data="style_narrative")
    )
    
    # Ряд 3: Кейс-ориентированный (по центру)
    builder.row(
        InlineKeyboardButton(text="Кейс-ориентированный", callback_data="style_case_based")
    )
    
    # Ряд 4: Проблемно-ориентированный (по центру)
    builder.row(
        InlineKeyboardButton(text="Проблемно-ориентированный", callback_data="style_problem_based")
    )
    
    # Ряд 5: Гибридный сторителлинг (по центру)
    builder.row(
        InlineKeyboardButton(text="Гибридный сторителлинг", callback_data="style_hybrid")
    )
    
    return builder.as_markup()


def get_style_info_keyboard(style_id: str) -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру с описанием стиля и кнопкой 'Выбрать'.
    
    Параметры:
        style_id: ID стиля для кнопки 'Выбрать'
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="✅ Выбрать",
        callback_data=f"select_style_{style_id}"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔙 К стилям",
        callback_data="back_to_styles"
    ))
    
    return builder.as_markup()


# =============================================================================
# 2a. INLINE-КЛАВИАТУРЫ — СТИЛИ ПИСЕМ (СТАРАЯ СИСТЕМА 4 СТИЛЯ)
# =============================================================================

def get_style_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру выбора стиля сопроводительного письма.
    
    Кнопки:
    - Профессиональный
    - Дружелюбный
    - Краткий
    - Формальный
    - Свой стиль
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="💼 Профессиональный",
        callback_data="style_professional"
    ))
    
    builder.row(InlineKeyboardButton(
        text="😊 Дружелюбный",
        callback_data="style_friendly"
    ))
    
    builder.row(InlineKeyboardButton(
        text="⚡ Краткий",
        callback_data="style_short"
    ))
    
    builder.row(InlineKeyboardButton(
        text="📋 Формальный",
        callback_data="style_formal"
    ))
    
    builder.row(InlineKeyboardButton(
        text="✨ Свой стиль",
        callback_data="style_custom"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔙 Назад",
        callback_data="style_back"
    ))
    
    return builder.as_markup()


def get_confirm_style_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру подтверждения сгенерированного стиля.
    
    Кнопки:
    - Оставить
    - Изменить
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="✅ Оставить",
        callback_data="confirm_style_keep"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔄 Изменить",
        callback_data="confirm_style_change"
    ))
    
    return builder.as_markup()


def get_confirm_change_style_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру после выбора 'Изменить' стиль.
    
    Показывает те же стили + свой стиль.
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="💼 Профессиональный",
        callback_data="style_professional"
    ))
    
    builder.row(InlineKeyboardButton(
        text="😊 Дружелюбный",
        callback_data="style_friendly"
    ))
    
    builder.row(InlineKeyboardButton(
        text="⚡ Краткий",
        callback_data="style_short"
    ))
    
    builder.row(InlineKeyboardButton(
        text="📋 Формальный",
        callback_data="style_formal"
    ))
    
    builder.row(InlineKeyboardButton(
        text="✨ Свой стиль",
        callback_data="style_custom"
    ))
    
    return builder.as_markup()


# =============================================================================
# 3. INLINE-КЛАВИАТУРЫ — ГЛАВНОЕ МЕНЮ
# =============================================================================

def get_main_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает inline-клавиатуру главного меню.
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="📝 Новое письмо",
        callback_data="menu_new_letter"
    ))
    
    builder.row(InlineKeyboardButton(
        text="👤 Профиль",
        callback_data="menu_profile"
    ))
    
    builder.row(InlineKeyboardButton(
        text="⚙️ Настройки",
        callback_data="menu_settings"
    ))
    
    builder.row(InlineKeyboardButton(
        text="💎 Pro",
        callback_data="menu_pro"
    ))
    
    return builder.as_markup()


# =============================================================================
# 4. INLINE-КЛАВИАТУРЫ — ПРОФИЛЬ
# =============================================================================

def get_profile_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру профиля с действиями.
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="🔄 Обновить",
        callback_data="profile_refresh"
    ))
    
    builder.row(InlineKeyboardButton(
        text="📝 Изменить резюме",
        callback_data="profile_edit_resume"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔙 В меню",
        callback_data="profile_back"
    ))
    
    return builder.as_markup()


# =============================================================================
# 5. INLINE-КЛАВИАТУРЫ — НАСТРОЙКИ
# =============================================================================

def get_settings_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру настроек.
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="🤖 Выбор модели",
        callback_data="settings_model"
    ))
    
    builder.row(InlineKeyboardButton(
        text="✍️ Стиль письма",
        callback_data="settings_style"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔙 В меню",
        callback_data="settings_back"
    ))
    
    return builder.as_markup()


def get_model_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру выбора LLM-модели.
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="🐉 DeepSeek V3",
        callback_data="model_deepseek_v3"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🦙 Qwen 70B",
        callback_data="model_qwen_70b"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🗿 MiniMax",
        callback_data="model_minimax"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔙 Назад",
        callback_data="model_back"
    ))
    
    return builder.as_markup()


# =============================================================================
# 6. INLINE-КЛАВИАТУРЫ — ОПЛАТА
# =============================================================================

def get_pay_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру оплаты подписки Pro.
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="💳 Оплатить 190 ₽",
        callback_data="pay_confirm"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔙 Отмена",
        callback_data="pay_cancel"
    ))
    
    return builder.as_markup()


def get_payment_url_keyboard(payment_url: str) -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру со ссылкой на оплату.
    
    Параметры:
        payment_url: URL для оплаты
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="💳 Перейти к оплате",
        url=payment_url
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔄 Проверить оплату",
        callback_data="pay_check"
    ))
    
    builder.row(InlineKeyboardButton(
        text="❌ Отмена",
        callback_data="pay_cancel"
    ))
    
    return builder.as_markup()


# =============================================================================
# 7. INLINE-КЛАВИАТУРЫ — ВВОД ДАННЫХ
# =============================================================================

def get_input_type_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру выбора способа ввода (ссылка или текст).
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="🔗 Вставить ссылку",
        callback_data="input_link"
    ))
    
    builder.row(InlineKeyboardButton(
        text="📝 Ввести текст",
        callback_data="input_text"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔙 Назад",
        callback_data="input_back"
    ))
    
    return builder.as_markup()


def get_continue_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру продолжения (кнопка 'Продолжить').
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="➡️ Продолжить",
        callback_data="continue"
    ))
    
    return builder.as_markup()


def get_done_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру завершения (кнопка 'Готово').
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="✅ Готово",
        callback_data="done"
    ))
    
    return builder.as_markup()


# =============================================================================
# 8. INLINE-КЛАВИАТУРЫ — ГЕНЕРАЦИЯ ПИСЬМА
# =============================================================================

def get_regenerate_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру для перегенерации письма.
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="🔄 Перегенерировать",
        callback_data="regenerate"
    ))
    
    builder.row(InlineKeyboardButton(
        text="📋 Создать новое",
        callback_data="new_letter"
    ))
    
    builder.row(InlineKeyboardButton(
        text="🔙 В меню",
        callback_data="back_to_menu"
    ))
    
    return builder.as_markup()


def get_copy_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру с кнопкой копирования (информационная).
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="📋 Копировать",
        callback_data="copy_text"
    ))
    
    return builder.as_markup()


# =============================================================================
# 9. HELPER ФУНКЦИИ
# =============================================================================

def get_back_keyboard(callback_data: str = "back") -> InlineKeyboardMarkup:
    """
    Возвращает простую клавиатуру с кнопкой 'Назад'.
    
    Параметры:
        callback_data: Callback data для кнопки
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="🔙 Назад",
        callback_data=callback_data
    ))
    
    return builder.as_markup()


def get_cancel_keyboard(callback_data: str = "cancel") -> InlineKeyboardMarkup:
    """
    Возвращает простую клавиатуру с кнопкой 'Отмена'.
    
    Параметры:
        callback_data: Callback data для кнопки
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="❌ Отмена",
        callback_data=callback_data
    ))
    
    return builder.as_markup()


# =============================================================================
# 10. INLINE-КЛАВИАТУРЫ — СОГЛАСИЕ НА ОБРАБОТКУ ДАННЫХ
# =============================================================================

# Ссылки на документы
AGREEMENT_URL = "https://marketingtime24.ru/agreement"
PRIVACY_URL = "https://marketingtime24.ru/privacy.html"
PERSONAL_DATA_URL = "https://marketingtime24.ru/consent.html"
MARKETING_URL = "https://marketingtime24.ru/marketing.html"

def get_consent_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру согласия на обработку персональных данных.
    
    Формат:
    - Текст с описанием (в сообщении)
    - Два документа как ссылки ниже текста
    - Одна кнопка принятия в самом низу
    """
    builder = InlineKeyboardBuilder()
    
    # Только одна кнопка принятия внизу
    builder.row(InlineKeyboardButton(
        text="☑️ Принимаю",
        callback_data="accept_consent"
    ))
    
    return builder.as_markup()


# =============================================================================
# 11. INLINE-КЛАВИАТУРЫ — ИЗМЕНЕНИЕ СТИЛЯ ПОСЛЕ ГЕНЕРАЦИИ
# =============================================================================

def get_change_style_keyboard() -> InlineKeyboardMarkup:
    """
    Возвращает клавиатуру с кнопкой '📝 Изменить стиль'.
    
    Отправляется после сгенерированного письма.
    """
    builder = InlineKeyboardBuilder()
    
    builder.row(InlineKeyboardButton(
        text="📝 Изменить стиль",
        callback_data="change_style"
    ))
    
    return builder.as_markup()
