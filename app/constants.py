"""
Константы, enum-ы и дефолтные тексты FishMind AI.
Тексты в БД (prompt_templates, settings) могут переопределять эти значения,
но эти — используются как fallback и как значения по умолчанию.
"""
from __future__ import annotations

from enum import Enum


# ============================================================
# ENUM-Ы
# ============================================================

class ConsentType(str, Enum):
    """Тип согласия (на будущее — можно расширять)."""
    PERSONAL_DATA = "personal_data"
    MARKETING = "marketing"


class ConsentStatus(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    REVOKED = "revoked"


class PlanType(str, Enum):
    FREE = "free"
    PRO = "pro"
    # Задел на будущее по сводному документу
    PREMIUM = "premium"


class SubscriptionStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    PENDING = "pending"


class PaymentProvider(str, Enum):
    YOOKASSA = "yookassa"
    TELEGRAM_STARS = "telegram_stars"


class PaymentStatus(str, Enum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    CANCELED = "canceled"
    REFUNDED = "refunded"


class AIScenario(str, Enum):
    """Сценарии AI-оркестратора (по ТЗ и сводному документу)."""
    FISHING_EXPERT = "fishing_expert"
    TACKLE_EXPERT = "tackle_expert"
    SHOPPING_EXPERT = "shopping_expert"
    PHOTO_EXPERT = "photo_expert"
    EDUCATION_EXPERT = "education_expert"
    PRODUCT_COMPARISON = "product_comparison"
    GENERAL = "general"


class AIRequestKind(str, Enum):
    """Тип AI-запроса для учёта лимитов."""
    TEXT = "text"
    PHOTO = "photo"
    FORECAST = "forecast"


# ============================================================
# ЛИМИТЫ (fallback, если в БД не переопределены)
# ============================================================

DEFAULT_LIMITS: dict[str, dict[str, int]] = {
    PlanType.FREE.value: {
        "ai_requests": 2,
        "forecasts": 1,
        "photo_analyses": 1,
    },
    PlanType.PRO.value: {
        "ai_requests": 30,
        "forecasts": 10,
        "photo_analyses": 10,
    },
    PlanType.PREMIUM.value: {
        "ai_requests": 100,
        "forecasts": 30,
        "photo_analyses": 30,
    },
}


# ============================================================
# ДЕФОЛТНЫЕ ТЕКСТЫ (могут переопределяться из БД)
# ============================================================

TEXTS: dict[str, str] = {
    # ---------- Согласие ----------
    "consent_intro": (
        "🎣 <b>Добро пожаловать в FishMind AI!</b>\n\n"
        "Для работы сервиса нам необходимо обрабатывать персональные "
        "данные, связанные с вашим использованием бота.\n\n"
        "Мы обрабатываем необходимые данные для:\n"
        "• предоставления AI-ответов;\n"
        "• сохранения профиля и истории запросов;\n"
        "• ведения рыболовного дневника;\n"
        "• управления подпиской и платежами;\n"
        "• работы службы поддержки.\n\n"
        "Перед продолжением ознакомьтесь с документами "
        "(кнопки ниже)."
    ),
    "consent_rejected": (
        "Без согласия на обработку персональных данных мы не можем "
        "предоставить доступ к функциям FishMind AI.\n\n"
        "Если вы передумаете, нажмите /start и примите условия."
    ),
    "consent_accepted": (
        "✅ Спасибо! Согласие принято.\n\n"
        "Теперь вы можете пользоваться FishMind AI."
    ),

    # ---------- Меню ----------
    "menu_main": (
        "🎣 <b>FishMind AI</b>\n"
        "<i>Ваш персональный AI-помощник для рыбалки</i>\n\n"
        "Просто напишите сообщение или отправьте фото — "
        "я помогу с подготовкой, снастями, тактикой и не только."
    ),

    # ---------- Ошибки ----------
    "error_generic": (
        "😔 Что-то пошло не так. Попробуйте позже."
    ),
    "error_ai_unavailable": (
        "⚠️ AI-сервис временно недоступен. Попробуйте позже."
    ),
    "error_limit_reached": (
        "⏳ Лимит запросов на сегодня исчерпан.\n"
        "Лимит обновится в 00:00 по московскому времени, "
        "или оформите PRO-подписку для увеличения лимита."
    ),

    # ---------- Профиль ----------
    "profile_title": "👤 <b>Ваш профиль</b>",
    "profile_delete_confirm": (
        "⚠️ <b>Вы действительно хотите удалить все данные FishMind AI?</b>\n\n"
        "Будут удалены:\n"
        "• профиль;\n"
        "• история AI-запросов;\n"
        "• дневник рыбалки;\n"
        "• фотографии (file_id);\n"
        "• настройки.\n\n"
        "<b>Восстановить их будет невозможно.</b>"
    ),
    "profile_delete_done": (
        "✅ Все ваши данные удалены.\n"
        "Если захотите вернуться — нажмите /start."
    ),

    # ---------- Поддержка ----------
    "support_text": (
        "🛟 <b>Поддержка</b>\n\n"
        "Напишите ваш вопрос — администратор свяжется с вами."
    ),

    # ---------- Тарифы ----------
    "tariff_free_title": "🆓 <b>Тариф FREE</b>\n\n0 ₽",
    "tariff_pro_title": "⭐ <b>Тариф PRO</b>\n\n499 ₽ / 30 дней",
}


# ============================================================
# ВЕРСИИ ДОКУМЕНТОВ (на момент написания кода)
# ============================================================

CURRENT_PRIVACY_POLICY_VERSION = "1.0"
CURRENT_PERSONAL_DATA_CONSENT_VERSION = "1.0"
# ============================================================
# ЧАСОВЫЕ ПОЯСА (Россия + СНГ)
# ============================================================

TIMEZONES: list[tuple[str, str]] = [
    ("Europe/Kaliningrad", "Калининград (UTC+2)"),
    ("Europe/Moscow", "Москва (UTC+3)"),
    ("Europe/Samara", "Самара (UTC+4)"),
    ("Asia/Yekaterinburg", "Екатеринбург (UTC+5)"),
    ("Asia/Omsk", "Омск (UTC+6)"),
    ("Asia/Novosibirsk", "Новосибирск (UTC+7)"),
    ("Asia/Krasnoyarsk", "Красноярск (UTC+7)"),
    ("Asia/Irkutsk", "Иркутск (UTC+8)"),
    ("Asia/Yakutsk", "Якутск (UTC+9)"),
    ("Asia/Vladivostok", "Владивосток (UTC+10)"),
    ("Asia/Magadan", "Магадан (UTC+11)"),
    ("Asia/Kamchatka", "Камчатка (UTC+12)"),
]

DEFAULT_TIMEZONE = "Europe/Moscow"