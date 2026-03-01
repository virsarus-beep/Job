# -*- coding: utf-8 -*-
"""
================================================================================
# JobGen Models v.021 — Работа с LLM-моделями
# ============================================================================
#
# Назначение:
# — Интеграция с LLM-моделями через HuggingFace InferenceClient (provider="auto")
# — MiniMax M2.1, DeepSeek V3.2, Llama 3.1
# — Парсинг ссылок HeadHunter
# — Генерация сопроводительных писем
#
#=============================================================================
"""

import logging
import os
import json
import re
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

import aiohttp
from bs4 import BeautifulSoup
from PyPDF2 import PdfReader
from docx import Document

logger = logging.getLogger(__name__)

# =============================================================================
# 1. КОНФИГУРАЦИЯ API
# =============================================================================

# Hugging Face — OpenAI-совместимый Router API
HF_API_URL = "https://router.huggingface.co/v1/chat/completions"
HF_TOKEN = os.getenv("HF_TOKEN", "")

# Serper — Поиск (для парсинга HH)
SERPER_API_URL = "https://google.serper.io/search"
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")

# ScrapingAnt — Web Scraping API (обходит защиту)
SCRAPINGANT_API_URL = "https://api.scrapingant.com/v2/general"
SCRAPINGANT_API_KEY = os.getenv("SCRAPINGANT_API_KEY", "7f3d03170bdc4c8cb400072b9d07d9ef")


# =============================================================================
# 2. КОНФИГУРАЦИЯ МОДЕЛЕЙ
# =============================================================================

# =============================================================================
# 2. КОНФИГУРАЦИЯ МОДЕЛЕЙ (HuggingFace Router API)
# =============================================================================
# Формат hf_model: "модель:провайдер" (например, "MiniMaxAI/MiniMax-M2.1:novita")
# Провайдеры: novita, fireworks-ai, nebius, hf-inference, auto
# =============================================================================

AVAILABLE_MODELS = {
    "minimax_m2": {
        "name": "🗿 MiniMax M2.1",
        "provider": "huggingface",
        "hf_model": "MiniMaxAI/MiniMax-M2.1",
        "description": "Быстрый анализ",
        "max_tokens": 4096,
    },
    "deepseek_v3": {
        "name": "🐉 DeepSeek V3.2",
        "provider": "huggingface",
        "hf_model": "deepseek-ai/DeepSeek-V3.2",
        "description": "Сложные задачи",
        "max_tokens": 4096,
    },
    "llama_31": {
        "name": "🦙 Llama 3.1",
        "provider": "huggingface",
        "hf_model": "meta-llama/Llama-3.1-8B-Instruct",
        "description": "Универсальный",
        "max_tokens": 4096,
    },
}

# Модель по умолчанию (для новых пользователей)
DEFAULT_MODEL = "minimax_m2"

# Стиль по умолчанию (для новых пользователей)
DEFAULT_STYLE = "hybrid"

# Текущая выбранная модель (глобальная, для совместимости)
CURRENT_MODEL = "minimax_m2"


# =============================================================================
# 2a. КОНФИГУРАЦИЯ СТИЛЕЙ
# =============================================================================

AVAILABLE_STYLES = {
    "standard": {
        "name": "Стандартный",
        "description": "Классический формат: кто я, что умею, почему подхожу",
    },
    "motivational": {
        "name": "Мотивационный",
        "description": "Фокус на личной мотивации и ценностях",
    },
    "pitch": {
        "name": "Питч-стиль",
        "description": "Краткий ёмкий текст: проблема — решение — результат",
    },
    "narrative": {
        "name": "Нарративный",
        "description": "Storytelling: вы — герой истории",
    },
    "case_based": {
        "name": "Кейс-ориентированный",
        "description": "Конкретные примеры с цифрами: задача — действие — результат",
    },
    "problem_based": {
        "name": "Проблемно-ориентированный",
        "description": "Анализ болей компании и предложения по решению",
    },
    "hybrid": {
        "name": "Гибридный сторителлинг",
        "description": "Аналитика + кейсы + мотивация",
    },
}


def get_style_info(style_id: str) -> Optional[Dict[str, str]]:
    """
    Возвращает информацию о стиле.
    
    Параметры:
        style_id: ID стиля
    
    Возвращает:
        Словарь с name и description или None
    """
    return AVAILABLE_STYLES.get(style_id)


def get_all_styles() -> Dict[str, Dict[str, str]]:
    """Возвращает информацию о всех доступных стилях."""
    return AVAILABLE_STYLES


# =============================================================================
# 3. ЗАГРУЗКА ПРОМПТОВ
# =============================================================================

# by default, look for prompts folder next to this script
BASE_DIR = Path(__file__).parent
PROMPTS_DIR = os.getenv("PROMPTS_DIR", str(BASE_DIR / "prompts"))
_prompts_cache = {}


def load_prompts():
    """Загружает все .txt файлы из папки PROMPTS_DIR в кэш."""
    global _prompts_cache
    _prompts_cache = {}
    
    if not os.path.exists(PROMPTS_DIR):
        logger.warning(f"[models] Папка не найдена: {PROMPTS_DIR}")
        return
    
    for filename in os.listdir(PROMPTS_DIR):
        if filename.endswith(".txt"):
            filepath = os.path.join(PROMPTS_DIR, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    name = filename[:-4]
                    _prompts_cache[name] = f.read().strip()
                    logger.info(f"[models] Загружен промт: {name}")
            except Exception as e:
                logger.error(f"[models] Ошибка загрузки {filename}: {e}")
    
    logger.info(f"[models] Всего загружено: {len(_prompts_cache)} промтов")


def get_prompt(name: str, default: str = "") -> str:
    """Возвращает промт по имени из кэша."""
    return _prompts_cache.get(name, default)


# =============================================================================
# 4. ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# =============================================================================

def clean_text(text: str) -> str:
    """
    Очищает текст от лишних пробелов и переносов строк.
    
    Параметры:
        text: Исходный текст
    
    Возвращает:
        Очищенный текст
    """
    if not text:
        return ""
    
    # Убираем множественные переносы строк
    text = re.sub(r'\n{3,}', '\n\n', text)
    # Убираем пробелы в начале и конце строк
    lines = [line.strip() for line in text.split('\n')]
    # Убираем пустые строки
    lines = [line for line in lines if line]
    
    return '\n'.join(lines)


def truncate_text(text: str, max_length: int = 8000) -> str:
    """
    Обрезает текст до максимальной длины.
    
    Параметры:
        text: Исходный текст
        max_length: Максимальная длина
    
    Возвращает:
        Обрезанный текст
    """
    if len(text) <= max_length:
        return text
    
    return text[:max_length] + "\n\n[Текст обрезан для экономии токенов]"


# =============================================================================
# 5. ПАРСИНГ HEADHHUNTER (API + FALLBACK)
# =============================================================================

# HeadHunter API
HH_API_BASE = "https://api.hh.ru"

# Реалистичные заголовки для HH API
HH_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}

# Реалистичные заголовки для веб-парсинга
WEB_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Sec-Ch-Ua": '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}


async def parse_hh_resume(url: str) -> Dict[str, Any]:
    """
    Парсит резюме с HeadHunter.
    Сначала пробуем ScrapingAnt, затем API HH, затем fallback.
    """
    try:
        # Попытка 1: ScrapingAnt API (обходит защиту)
        if SCRAPINGANT_API_KEY:
            logger.info(f"[models] Парсинг резюме через ScrapingAnt...")
            result = await _parse_hh_with_scrapingant(url)
            if result and "error" not in result:
                logger.info(f"[models] ScrapingAnt успешно получил данные")
                return result
        
        # Попытка 2: API HH
        resume_id = url.split("/")[-1]
        if resume_id.startswith("?"):
            resume_id = url.split("/")[-2]
        
        api_url = f"{HH_API_BASE}/resumes/{resume_id}"
        
        async with aiohttp.ClientSession() as session:
            async with session.get(api_url, headers=HH_HEADERS, timeout=aiohttp.ClientTimeout(total=15)) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    name = f"{data.get('first_name', '')} {data.get('last_name', '')}".strip()
                    job_title = data.get('title', '')
                    
                    salary = data.get('salary')
                    salary_text = f"{salary['amount']} {salary['currency']}" if salary else None
                    
                    experience = []
                    for exp in data.get('experience', []):
                        exp_text = f"{exp['company']} — {exp['position']}\n{exp['start']} - {exp['end']}\n{exp['description']}"
                        experience.append(exp_text)
                    
                    skills = [s['name'] for s in data.get('skills', [])]
                    
                    return {
                        "name": name if name else "Неизвестно",
                        "job_title": job_title,
                        "salary": salary_text,
                        "experience": '\n\n'.join(experience) if experience else None,
                        "skills": skills,
                        "url": url,
                    }
                elif response.status == 403:
                    logger.warning(f"[models] HH API заблокирован (403)")
        
        # Fallback: просим пользователя ввести данные вручную
        return {
            "error": "headhunter_blocked",
            "message": "HeadHunter заблокировал автоматический доступ.",
            "suggestion": "Пожалуйста, отправьте резюме одним из способов:\n📎 Файл PDF/DOCX\n📝 Текстом в чат"
        }
                
    except Exception as e:
        logger.error(f"[models] Ошибка парсинга резюме HH: {e}")
        return {"error": str(e)}


async def _parse_hh_with_scrapingant(url: str) -> Optional[Dict[str, Any]]:
    """
    Парсит HH через ScrapingAnt API (обходит защиту Cloudflare/bot).
    """
    try:
        params = {
            "url": url,
            "x-api-key": SCRAPINGANT_API_KEY,
            "browser": "true",  # Используем реальный браузер
            "country_code": "ru",
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(SCRAPINGANT_API_URL, params=params, timeout=aiohttp.ClientTimeout(total=60)) as response:
                if response.status != 200:
                    logger.warning(f"[models] ScrapingAnt вернул {response.status}")
                    return None
                
                html = await response.text()
                soup = BeautifulSoup(html, 'lxml')
                
                # Имя
                name_tag = soup.find('h1')
                name = name_tag.text.strip() if name_tag else "Неизвестно"
                
                # Должность
                job_title = None
                job_title_tag = soup.find('div', {'data-qa': 'resume-block-title-position'})
                if job_title_tag:
                    job_title = job_title_tag.get_text(strip=True)
                
                # Навыки
                skills = []
                skills_section = soup.find('div', {'data-qa': 'resume-skills'})
                if skills_section:
                    skill_tags = skills_section.find_all('span', {'data-qa': 'resume__skill-item'})
                    skills = [s.get_text(strip=True) for s in skill_tags]
                
                # Опыт работы
                experience_blocks = soup.find_all('div', {'data-qa': 'resume-block-experience'})
                experience_texts = []
                for block in experience_blocks[:5]:  #最多5个工作经历
                    exp_text = block.get_text(separator=' ', strip=True)
                    if exp_text:
                        experience_texts.append(exp_text[:500])
                
                return {
                    "name": name,
                    "job_title": job_title,
                    "salary": None,
                    "experience": '\n\n'.join(experience_texts) if experience_texts else None,
                    "skills": skills,
                    "url": url,
                    "note": "Данные получены через ScrapingAnt API",
                }
                
    except Exception as e:
        logger.warning(f"[models] ScrapingAnt error: {e}")
        return None


async def _parse_hh_resume_web(url: str) -> Dict[str, Any]:
    """
    Веб-парсинг резюме HH с улучшенными заголовками.
    """
    try:
        # Пробуем с cookies сессии
        cookie_jar = aiohttp.CookieJar()
        
        async with aiohttp.ClientSession(cookie_jar=cookie_jar) as session:
            # Сначала получаем cookies с главной страницы
            await session.get("https://hh.ru", headers=WEB_HEADERS, timeout=aiohttp.ClientTimeout(total=10))
            
            async with session.get(url, headers=WEB_HEADERS, timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status != 200:
                    return {
                        "error": f"HTTP Error: {response.status}\n\nHeadHunter заблокировал запрос. Попробуйте:\n1. Отправить резюме текстом\n2. Отправить файл PDF/DOCX",
                        "help": True
                    }
                
                html = await response.text()
                soup = BeautifulSoup(html, 'lxml')
                
                # Имя из заголовка
                name_tag = soup.find('h1')
                name = name_tag.text.strip() if name_tag else "Неизвестно"
                
                # Пытаемся найти дополнительные данные
                job_title = None
                skills = []
                
                # Ищем блок с должностью
                job_title_tag = soup.find('div', {'data-qa': 'resume-block-title-position'})
                if job_title_tag:
                    job_title = job_title_tag.get_text(strip=True)
                
                # Ищем навыки
                skills_section = soup.find('div', {'data-qa': 'resume-skills'})
                if skills_section:
                    skill_tags = skills_section.find_all('span', {'data-qa': 'resume__skill-item'})
                    skills = [s.get_text(strip=True) for s in skill_tags]
                
                return {
                    "name": name,
                    "job_title": job_title,
                    "salary": None,
                    "experience": None,
                    "skills": skills,
                    "url": url,
                    "note": "Частичные данные из-за защиты HH.",
                }
                
    except Exception as e:
        logger.error(f"[models] Web parsing error: {e}")
        return {"error": f"Ошибка парсинга: {str(e)}\n\nОтправьте резюме текстом или файлом."}


async def parse_hh_vacancy(url: str) -> Dict[str, Any]:
    """
    Парсит вакансию с HeadHunter через API.
    
    Параметры:
        url: Ссылка на вакансию HH (например, https://hh.ru/vacancy/123456789)
    
    Возвращает:
        Словарь с распарсенными данными
    """
    try:
        # Извлекаем ID вакансии из URL
        vacancy_id = url.split("/")[-1]
        if vacancy_id.startswith("?"):
            vacancy_id = url.split("/")[-2]
        
        api_url = f"{HH_API_BASE}/vacancies/{vacancy_id}"
        
        # Попытки с повтором
        for attempt in range(3):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(api_url, headers=HH_HEADERS, timeout=aiohttp.ClientTimeout(total=30)) as response:
                        if response.status == 403:
                            logger.warning(f"[models] HH API вакансий вернул 403")
                            return {"error": "HeadHunter API временно недоступен (403). Попробуйте ввести описание вакансии вручную."}
                        
                        if response.status != 200:
                            if attempt < 2:
                                await asyncio.sleep(1)
                                continue
                            logger.warning(f"[models] HH API вакансий вернул {response.status}")
                            return {"error": f"HTTP Error: {response.status}\n\nHeadHunter недоступен. Введите описание вакансии вручную."}
                        
                        data = await response.json()
                        
                        # Извлекаем данные из API
                        title = data.get('name', 'Неизвестно')
                        
                        salary = data.get('salary')
                        if salary:
                            salary_text = f"{salary.get('from', 'договорная')} - {salary.get('to', '')} {salary['currency']}".strip()
                        else:
                            salary_text = "Не указана"
                        
                        # Требования (из description HTML)
                        description_html = data.get('description', '')
                        description_soup = BeautifulSoup(description_html, 'lxml')
                        description_text = description_soup.get_text().strip()[:2000]
                        
                        # Ключевые навыки
                        skills = [s['name'] for s in data.get('key_skills', [])]
                        
                        # Опыт и режим работы
                        experience = data.get('experience', {}).get('name', '')
                        employment = data.get('employment', {}).get('name', '')
                        schedule = data.get('schedule', {}).get('name', '')
                        
                        conditions = [exp for exp in [experience, employment, schedule] if exp]
                        
                        return {
                            "title": title,
                            "salary": salary_text,
                            "requirements": description_text,
                            "description": None,
                            "skills": skills,
                            "conditions": '\n'.join(conditions) if conditions else None,
                            "url": url,
                        }
                        
            except asyncio.TimeoutError:
                if attempt < 2:
                    await asyncio.sleep(1)
                    continue
                logger.warning(f"[models] Таймаут при обращении к HH API вакансий")
                return {"error": "Таймаут при обращении к HeadHunter. Введите описание вакансии вручную."}
                
    except Exception as e:
        logger.error(f"[models] Ошибка парсинга вакансии HH: {e}")
        return {"error": str(e)}


# =============================================================================
# 5a. ПАРСИНГ ДОКУМЕНТОВ (PDF, DOCX)
# =============================================================================


async def parse_document_resume(file_path: str) -> Dict[str, Any]:
    """
    Парсит резюме из файла PDF или DOCX.
    
    Параметры:
        file_path: Путь к файлу
    
    Возвращает:
        Словарь с извлечёнными данными
    """
    try:
        # Определяем тип файла
        file_ext = Path(file_path).suffix.lower()
        
        # Извлекаем текст в зависимости от типа
        if file_ext == '.pdf':
            text_content = await asyncio.to_thread(extract_text_from_pdf, file_path)
        elif file_ext in ['.docx', '.doc']:
            text_content = await asyncio.to_thread(extract_text_from_docx, file_path)
        else:
            return {"error": f"Неподдерживаемый формат файла: {file_ext}"}
        
        if not text_content or not text_content.strip():
            return {"error": "Не удалось извлечь текст из документа"}
        
        # Извлекаем базовую информацию
        name = extract_name_from_text(text_content)
        skills = extract_skills_from_text(text_content)
        
        return {
            "name": name,
            "raw_text": text_content,
            "skills": skills,
            "file_path": file_path,
            "file_type": file_ext,
        }
        
    except Exception as e:
        logger.error(f"[models] Ошибка парсинга документа: {e}")
        return {"error": str(e)}


def extract_text_from_pdf(file_path: str) -> str:
    """Извлекает текст из PDF файла."""
    reader = PdfReader(file_path)
    text_parts = []
    
    for page in reader.pages:
        text = page.extract_text()
        if text:
            text_parts.append(text)
    
    return '\n\n'.join(text_parts)


def extract_text_from_docx(file_path: str) -> str:
    """Извлекает текст из DOCX файла."""
    doc = Document(file_path)
    paragraphs = []
    
    # Извлекаем из параграфов
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            paragraphs.append(text)
    
    # Извлекаем из таблиц (если есть)
    for table in doc.tables:
        for row in table.rows:
            row_text = []
            for cell in row.cells:
                cell_text = cell.text.strip()
                if cell_text:
                    row_text.append(cell_text)
            if row_text:
                paragraphs.append(' | '.join(row_text))
    
    return '\n\n'.join(paragraphs)


def extract_name_from_text(text: str) -> str:
    """
    Пытается извлечь имя из текста резюме.
    Ищет в первых строках документа.
    """
    lines = text.strip().split('\n')[:10]
    
    for line in lines:
        line = line.strip()
        # Паттерны для поиска имени
        if line and len(line.split()) <= 4:
            skip_words = ['резюме', 'resume', 'обо мне', 'опыт', 'навыки', 'образование', 
                         'контакт', 'телефон', 'email', 'e-mail', 'summary', 'about']
            if not any(word in line.lower() for word in skip_words):
                return line
    
    return "Неизвестно"


def extract_skills_from_text(text: str) -> List[str]:
    """
    Пытается извлечь навыки из текста резюме.
    """
    skills = []
    text_lower = text.lower()
    
    common_skills = [
        'python', 'java', 'javascript', 'typescript', 'c++', 'c#', 'go', 'rust',
        'ruby', 'php', 'swift', 'kotlin', 'scala',
        'html', 'css', 'react', 'vue', 'angular', 'django', 'flask', 'fastapi',
        'spring', 'nodejs', 'sql', 'postgresql', 'mysql', 'mongodb', 'redis',
        'docker', 'kubernetes', 'aws', 'gcp', 'azure', 'git', 'jenkins',
    ]
    
    found_skills = set()
    for skill in common_skills:
        if skill in text_lower:
            formatted = skill.title() if skill.islower() else skill
            found_skills.add(formatted)
    
    return list(found_skills)


# =============================================================================
# 6. ВЫЗОВ LLM-МОДЕЛЕЙ (HuggingFace InferenceClient)
# =============================================================================

def _sync_call_huggingface(system_prompt: str, user_prompt: str, hf_model: str, max_tokens: int) -> str:
    """
    Синхронный вызов HuggingFace через InferenceClient.
    Выполняется в отдельном потоке через asyncio.to_thread().

    Параметры:
        system_prompt: Системный промт
        user_prompt: Промт пользователя
        hf_model: Имя модели (например, "MiniMaxAI/MiniMax-M2.1")
        max_tokens: Максимальное количество токенов

    Возвращает:
        Сгенерированный текст
    """
    from huggingface_hub import InferenceClient

    client = InferenceClient(
        provider="auto",
        api_key=HF_TOKEN
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    completion = client.chat.completions.create(
        model=hf_model,
        messages=messages,
        max_tokens=max_tokens,
        temperature=0.7,
    )

    return completion.choices[0].message.content


async def call_huggingface(system_prompt: str, user_prompt: str, model_id: str) -> str:
    """
    Вызов LLM-модели через HuggingFace InferenceClient (provider="auto").
    Поддерживает все модели: MiniMax M2.1, DeepSeek V3.2, Llama 3.1

    Параметры:
        system_prompt: Системный промт
        user_prompt: Промт пользователя
        model_id: ID модели из AVAILABLE_MODELS

    Возвращает:
        Сгенерированный текст
    """
    model_config = AVAILABLE_MODELS.get(model_id, AVAILABLE_MODELS[DEFAULT_MODEL])
    hf_model = model_config.get("hf_model", model_id)
    max_tokens = model_config.get("max_tokens", 4096)

    try:
        # Выполняем синхронный вызов в отдельном потоке
        response = await asyncio.wait_for(
            asyncio.to_thread(
                _sync_call_huggingface,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                hf_model=hf_model,
                max_tokens=max_tokens,
            ),
            timeout=120
        )

        return clean_text(response)

    except asyncio.TimeoutError:
        logger.error(f"[models] HuggingFace timeout ({model_id})")
        return "🚫 Ошибка: Превышено время ожидания ответа от модели (120 сек)"

    except Exception as e:
        error_str = str(e)
        logger.error(f"[models] HuggingFace exception ({model_id}): {error_str}")

        # Анализируем тип ошибки
        if "402" in error_str or "Payment Required" in error_str:
            return "🚫 Ошибка API: Превышен лимит использования (402 Payment Required)"
        elif "429" in error_str or "rate limit" in error_str.lower():
            return "🚫 Ошибка API: Превышен лимит запросов (429 Rate Limit)"
        elif "model" in error_str.lower() and "not found" in error_str.lower():
            return f"🚫 Ошибка API: Модель не найдена. Проверьте конфигурацию модели."
        elif "connection" in error_str.lower():
            return "🚫 Ошибка API: Проблема с подключением к серверу"
        else:
            return f"🚫 Ошибка API: {error_str[:100]}"


async def call_llm(system_prompt: str, user_prompt: str, model_id: str = None) -> str:
    """
    Универсальный вызов LLM-модели через HuggingFace Inference API.
    
    Параметры:
        system_prompt: Системный промт
        user_prompt: Промт пользователя
        model_id: ID модели (если None, используется по умолчанию)
    
    Возвращает:
        Сгенерированный текст
    """
    global CURRENT_MODEL
    
    # Определяем модель
    if not model_id:
        model_id = CURRENT_MODEL if CURRENT_MODEL in AVAILABLE_MODELS else DEFAULT_MODEL
    
    # Проверяем, что модель доступна
    if model_id not in AVAILABLE_MODELS:
        logger.error(f"[models] Модель не найдена: {model_id}, используем {DEFAULT_MODEL}")
        model_id = DEFAULT_MODEL
    
    model_config = AVAILABLE_MODELS[model_id]
    provider = model_config["provider"]
    
    logger.info(f"[models] Вызов модели: {model_config['name']} ({model_id})")
    
    if provider == "huggingface":
        return await call_huggingface(system_prompt, user_prompt, model_id)
    else:
        logger.error(f"[models] Неизвестный провайдер: {provider}")
        return "🚫 Ошибка: неизвестный провайдер"


# =============================================================================
# 7. ГЕНЕРАЦИЯ СОПРОВОДИТЕЛЬНОГО ПИСЬМА
# =============================================================================

async def generate_cover_letter(
    resume_data: Dict[str, Any],
    vacancy_data: Dict[str, Any],
    style: str = None,
    model_id: str = None,
    custom_style_example: str = None,
    telegram_id: int = None
) -> Dict[str, str]:
    """
    Генерирует сопроводительное письмо на основе резюме и вакансии.
    
    Параметры:
        resume_data: Данные резюме
        vacancy_data: Данные вакансии
        style: Стиль письма (если None — берёт из БД или DEFAULT_STYLE)
        model_id: ID модели
        custom_style_example: Пример стиля пользователя
        telegram_id: ID пользователя для получения стиля из БД
    
    Возвращает:
        Словарь: {"letter": текст письма, "style_used": использованный стиль}
    """
    # Определяем стиль
    if not style and telegram_id:
        style = await get_user_style(telegram_id)
    elif not style:
        style = DEFAULT_STYLE
    
    # Определяем модель (если не передана — берём из настроек пользователя)
    if not model_id and telegram_id:
        model_id = await get_user_model(telegram_id)
    elif not model_id:
        model_id = DEFAULT_MODEL
    
    # Форматируем данные для промта
    resume_text = format_resume_for_prompt(resume_data)
    vacancy_text = format_vacancy_for_prompt(vacancy_data)
    
    # Получаем системный промт
    if custom_style_example:
        # Используем пользовательский стиль
        system_prompt = get_custom_style_prompt(custom_style_example)
    else:
        system_prompt = get_prompt(style, get_prompt(DEFAULT_STYLE))
    
    # Формируем промт пользователя
    user_prompt = f"""
## РЕЗЮМЕ КАНДИДАТА:
{resume_text}

## ВАКАНСИЯ:
{vacancy_text}

## ЗАДАНИЕ:
Напиши сопроводительное письмо на русском языке, которое:
1. Соответствует указанному стилю
2. Подчёркивает релевантный опыт кандидата
3. Объясняет, почему кандидат подходит для этой позиции
4. Содержит призыв к действию

Пиши только текст письма, без заголовков и комментариев.
"""
    
    # Вызываем модель
    result = await call_llm(system_prompt, user_prompt, model_id)
    
    # Получаем информацию о стиле для отображения
    style_info = get_style_info(style)
    style_name = style_info["name"] if style_info else style
    
    return {
        "letter": result,
        "style_used": style,
        "style_name": style_name,
    }


def format_resume_for_prompt(data: Dict[str, Any]) -> str:
    """Форматирует данные резюме для промта.
    
    Если структурированные данные недоступны (например, резюме введено текстом),
    использует raw_text напрямую.
    """
    if not data or data.get("error"):
        return "Данные резюме недоступны"
    
    # Проверяем, есть ли структурированные данные
    has_structured_data = any(data.get(key) for key in ["name", "job_title", "experience", "skills"])
    
    if not has_structured_data and data.get("raw_text"):
        # Нет структурированных данных — используем raw_text напрямую
        raw = data["raw_text"]
        # Обрезаем, если слишком длинный
        if len(raw) > 3000:
            raw = raw[:3000] + "\n\n[Текст обрезан для экономии токенов]"
        return f"## РЕЗЮМЕ КАНДИДАТА (введено текстом):\n{raw}"
    
    parts = []
    
    if data.get("name"):
        parts.append(f"Имя: {data['name']}")
    
    if data.get("job_title"):
        parts.append(f"Должность: {data['job_title']}")
    
    if data.get("salary"):
        parts.append(f"Ожидания по зарплате: {data['salary']}")
    
    if data.get("experience"):
        parts.append(f"Опыт работы:\n{data['experience']}")
    
    if data.get("skills"):
        skills = ", ".join(data.get("skills", []))
        parts.append(f"Навыки: {skills}")
    
    # Если есть raw_text — добавляем как дополнительную информацию
    if data.get("raw_text"):
        raw = data["raw_text"]
        if len(raw) > 2000:
            raw = raw[:2000] + "\n\n[Часть текста обрезана]"
        parts.append(f"\n## Полный текст резюме:\n{raw}")
    
    return "\n".join(parts) if parts else "Информация о резюме ограничена"


def format_vacancy_for_prompt(data: Dict[str, Any]) -> str:
    """Форматирует данные вакансии для промта.
    
    Если структурированные данные недоступны (например, вакансия введена текстом),
    использует raw_text напрямую.
    """
    if not data or data.get("error"):
        return "Данные вакансии недоступны"
    
    # Проверяем, есть ли структурированные данные
    has_structured_data = any(data.get(key) for key in ["title", "requirements", "description", "conditions", "skills"])
    
    if not has_structured_data and data.get("raw_text"):
        # Нет структурированных данных — используем raw_text напрямую
        raw = data["raw_text"]
        # Обрезаем, если слишком длинный
        if len(raw) > 4000:
            raw = raw[:4000] + "\n\n[Текст обрезан для экономии токенов]"
        return f"## ВАКАНСИЯ (введена текстом):\n{raw}"
    
    parts = []
    
    if data.get("title"):
        parts.append(f"Должность: {data['title']}")
    
    if data.get("salary"):
        parts.append(f"Зарплата: {data['salary']}")
    
    if data.get("requirements"):
        parts.append(f"Требования:\n{data['requirements']}")
    
    if data.get("description"):
        parts.append(f"Описание:\n{data['description']}")
    
    if data.get("conditions"):
        parts.append(f"Условия:\n{data['conditions']}")
    
    if data.get("skills"):
        skills = ", ".join(data.get("skills", []))
        parts.append(f"Ключевые навыки: {skills}")
    
    # Если есть raw_text — добавляем как дополнительную информацию
    if data.get("raw_text"):
        raw = data["raw_text"]
        if len(raw) > 2000:
            raw = raw[:2000] + "\n\n[Часть текста обрезана]"
        parts.append(f"\n## Полный текст вакансии:\n{raw}")
    
    return "\n".join(parts) if parts else "Информация о вакансии ограничена"


def get_custom_style_prompt(example: str) -> str:
    """
    Создаёт системный промт на основе примера стиля пользователя.
    
    Параметры:
        example: Пример сопроводительного письма пользователя
    
    Возвращает:
        Системный промт
    """
    return f"""
Ты — профессиональный HR-специалист и копирайтер, который пишет идеальные сопроводительные письма.

Твой стиль письма основан на следующем примере:

{example}

Продолжай использовать этот стиль для всех новых писем.
Соблюдай:
- Тон (дружелюбный/формальный/деловой)
- Длину предложений
- Использование конкретных формулировок
- Структуру письма

Пиши качественные сопроводительные письма, которые помогают кандидатам получить работу.
"""


# =============================================================================
# 8. УПРАВЛЕНИЕ МОДЕЛЯМИ
# =============================================================================

def get_current_model() -> str:
    """Возвращает текущую выбранную модель."""
    global CURRENT_MODEL
    return CURRENT_MODEL


async def set_current_model(model_id: str) -> bool:
    """
    Устанавливает текущую модель.
    
    Параметры:
        model_id: ID модели
    
    Возвращает:
        True если успешно
    """
    global CURRENT_MODEL
    
    if model_id in AVAILABLE_MODELS:
        CURRENT_MODEL = model_id
        logger.info(f"[models] Модель изменена на: {model_id}")
        return True
    
    logger.error(f"[models] Неизвестная модель: {model_id}")
    return False


def get_model_info(model_id: str) -> Optional[Dict[str, Any]]:
    """
    Возвращает информацию о модели.
    
    Параметры:
        model_id: ID модели
    
    Возвращает:
        Словарь с информацией или None
    """
    return AVAILABLE_MODELS.get(model_id)


def get_all_models() -> Dict[str, Dict[str, Any]]:
    """Возвращает информацию о всех доступных моделях."""
    return AVAILABLE_MODELS


# =============================================================================
# 9. РАБОТА С БАЗОЙ ДАННЫХ (ПЕРСОНАЛЬНЫЕ НАСТРОЙКИ МОДЕЛИ)
# =============================================================================

# путь к sqlite по умолчанию берём из окружения или в папке проекта
# раньше тут был жёсткий /root/job_bot/jobgen_bot.db — заменяем на относительный
DB_PATH = os.getenv("DB_PATH", str(BASE_DIR / "jobgen_bot.db"))


async def get_user_model(telegram_id: int) -> str:
    """
    Получает модель пользователя из базы данных.
    Если модель не выбрана — возвращает модель по умолчанию.
    
    Параметры:
        telegram_id: ID пользователя
    
    Возвращает:
        ID модели ('minimax', 'deepseek_v3', 'qwen_70b')
    """
    import aiosqlite
    
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT preferred_model FROM users WHERE telegram_id = ?",
                (telegram_id,)
            ) as cursor:
                result = await cursor.fetchone()
        
        if result and result[0]:
            return result[0]
        
        # Если модель не выбрана — возвращаем по умолчанию
        return DEFAULT_MODEL
    
    except Exception as e:
        logger.error(f"[models] Ошибка получения модели пользователя: {e}")
        return DEFAULT_MODEL


async def set_user_model(telegram_id: int, model_id: str) -> bool:
    """
    Сохраняет выбор модели пользователя в базу данных.
    Также обновляет глобальную CURRENT_MODEL.
    
    Параметры:
        telegram_id: ID пользователя
        model_id: ID модели
    
    Возвращает:
        True если успешно
    """
    import aiosqlite
    
    # Проверяем, что модель существует
    if model_id not in AVAILABLE_MODELS:
        logger.error(f"[models] Неизвестная модель: {model_id}")
        return False
    
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            # Используем INSERT OR REPLACE для обновления
            await db.execute(
                "INSERT OR REPLACE INTO users (telegram_id, preferred_model) VALUES (?, ?)",
                (telegram_id, model_id)
            )
            await db.commit()
        
        # Обновляем глобальную модель
        global CURRENT_MODEL
        CURRENT_MODEL = model_id
        
        logger.info(f"[models] Модель пользователя {telegram_id} установлена: {model_id}")
        return True
    
    except Exception as e:
        logger.error(f"[models] Ошибка сохранения модели пользователя: {e}")
        return False


async def get_model_for_user(telegram_id: int) -> str:
    """
    Получает модель для генерации письма.
    Проверяет персональную настройку пользователя.
    
    Параметры:
        telegram_id: ID пользователя
    
    Возвращает:
        ID модели для использования
    """
    return await get_user_model(telegram_id)


# =============================================================================
# 9a. РАБОТА СО СТИЛЯМИ ПОЛЬЗОВАТЕЛЯ
# =============================================================================

async def get_user_style(telegram_id: int) -> str:
    """
    Получает стиль пользователя из базы данных.
    Если стиль не выбран — возвращает стиль по умолчанию.
    
    Параметры:
        telegram_id: ID пользователя
    
    Возвращает:
        ID стиля ('standard', 'motivational', 'pitch', 'narrative', 'case_based', 'problem_based', 'hybrid')
    """
    import aiosqlite
    
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT preferred_style FROM users WHERE telegram_id = ?",
                (telegram_id,)
            ) as cursor:
                result = await cursor.fetchone()
        
        if result and result[0]:
            return result[0]
        
        # Если стиль не выбран — возвращаем по умолчанию
        return DEFAULT_STYLE
    
    except Exception as e:
        logger.error(f"[models] Ошибка получения стиля пользователя: {e}")
        return DEFAULT_STYLE


async def set_user_style(telegram_id: int, style_id: str) -> bool:
    """
    Сохраняет выбор стиля пользователя в базу данных.
    
    Параметры:
        telegram_id: ID пользователя
        style_id: ID стиля
    
    Возвращает:
        True если успешно
    """
    import aiosqlite
    
    # Проверяем, что стиль существует
    if style_id not in AVAILABLE_STYLES:
        logger.error(f"[models] Неизвестный стиль: {style_id}")
        return False
    
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            # Используем INSERT OR REPLACE для обновления
            await db.execute(
                "INSERT OR REPLACE INTO users (telegram_id, preferred_style) VALUES (?, ?)",
                (telegram_id, style_id)
            )
            await db.commit()
        
        logger.info(f"[models] Стиль пользователя {telegram_id} установлен: {style_id}")
        return True
    
    except Exception as e:
        logger.error(f"[models] Ошибка сохранения стиля пользователя: {e}")
        return False


async def get_style_for_user(telegram_id: int) -> str:
    """
    Получает стиль для генерации письма.
    Проверяет персональную настройку пользователя.
    
    Параметры:
        telegram_id: ID пользователя
    
    Возвращает:
        ID стиля для использования
    """
    return await get_user_style(telegram_id)


# =============================================================================
# 10. ПРИМЕРЫ ИСПОЛЬЗОВАНИЯ
# =============================================================================

if __name__ == "__main__":
    # Загрузка промтов
    load_prompts()
    
    # Пример вызова
    import asyncio
    
    async def test():
        result = await call_llm(
            "Ты полезный ассистент.",
            "Напиши короткое приветствие для сопроводительного письма."
        )
        print(result)
    
    asyncio.run(test())
