"""
Константы, enum-ы, дефолтные тексты и тарифные параметры FishMind AI.
"""
from __future__ import annotations

from enum import Enum


# ============================================================
# ENUM-Ы
# ============================================================

class ConsentType(str, Enum):
    PERSONAL_DATA = "personal_data"
    MARKETING = "marketing"


class ConsentStatus(str, Enum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    REVOKED = "revoked"


class PlanType(str, Enum):
    FREE = "free"
    PRO = "pro"
    PRO_6M = "pro_6m"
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
    FISHING_EXPERT = "fishing_expert"
    TACKLE_EXPERT = "tackle_expert"
    SHOPPING_EXPERT = "shopping_expert"
    PHOTO_EXPERT = "photo_expert"
    EDUCATION_EXPERT = "education_expert"
    PRODUCT_COMPARISON = "product_comparison"
    GENERAL = "general"


class AIRequestKind(str, Enum):
    TEXT = "text"
    PHOTO = "photo"
    FORECAST = "forecast"


# ============================================================
# ЛИМИТЫ
# ============================================================

DEFAULT_LIMITS: dict[str, dict[str, int]] = {
    PlanType.FREE.value: {"ai_requests": 2, "forecasts": 1, "photo_analyses": 1},
    PlanType.PRO.value: {"ai_requests": 30, "forecasts": 10, "photo_analyses": 10},
    PlanType.PRO_6M.value: {"ai_requests": 30, "forecasts": 10, "photo_analyses": 10},
    PlanType.PREMIUM.value: {"ai_requests": 100, "forecasts": 30, "photo_analyses": 30},
}


# ============================================================
# ТАРИФЫ И БОНУСЫ
# ============================================================

PRO_30D_PRICE = 499
PRO_30D_DAYS = 30
PRO_30D_BONUS_FIRST = 14

PRO_180D_PRICE = 2500
PRO_180D_DAYS = 180
PRO_180D_BONUS_FIRST = 30


def calc_6m_discount() -> tuple[int, float]:
    """
    Выгода тарифа 180 дней относительно 6 × 30 дней.
    Возвращает (выгода в рублях, выгода в процентах).
    """
    full = PRO_30D_PRICE * 6
    save = full - PRO_180D_PRICE
    pct = round(save / full * 100, 1) if full else 0.0
    return save, pct


# ============================================================
# ДЕФОЛТНЫЕ ТЕКСТЫ
# ============================================================

TEXTS: dict[str, str] = {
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
        "Перед продолжением ознакомьтесь с документами (кнопки ниже)."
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
    "menu_main": (
        "🎣 <b>FishMind AI</b>\n"
        "<i>Ваш персональный AI-помощник для рыбалки</i>\n\n"
        "Просто напишите сообщение или отправьте фото — "
        "я помогу с подготовкой, снастями, тактикой и не только."
    ),
    "error_generic": "😔 Что-то пошло не так. Попробуйте позже.",
    "error_ai_unavailable": "⚠️ AI-сервис временно недоступен. Попробуйте позже.",
    "error_limit_reached": (
        "⏳ Лимит запросов на сегодня исчерпан.\n"
        "Лимит обновится в 00:00 по московскому времени, "
        "или оформите PRO-подписку для увеличения лимита."
    ),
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
    "support_text": (
        "🛟 <b>Поддержка</b>\n\n"
        "Напишите ваш вопрос — администратор свяжется с вами."
    ),
    "tariff_free_title": "🆓 <b>Тариф FREE</b>\n\n0 ₽",
    "tariff_pro_title": "⭐ <b>Тариф PRO</b>\n\n499 ₽ / 30 дней",
}


# ============================================================
# ВЕРСИИ ДОКУМЕНТОВ
# ============================================================

CURRENT_PRIVACY_POLICY_VERSION = "1.0"
CURRENT_PERSONAL_DATA_CONSENT_VERSION = "1.0"


# ============================================================
# ЧАСОВЫЕ ПОЯСА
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