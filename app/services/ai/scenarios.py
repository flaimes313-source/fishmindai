"""
Определение сценария по запросу пользователя.
Простая эвристика по ключевым словам + fallback в general.
Позже можно заменить на классификатор через LLM.
"""
from __future__ import annotations

from app.constants import AIScenario


# Ключевые слова для каждого сценария (нижний регистр)
_KEYWORDS: dict[str, list[str]] = {
    AIScenario.FISHING_EXPERT.value: [
        "щука", "окунь", "судак", "карп", "карась", "лещ", "сом", "налим", "форель",
        "прогноз", "погода", "клёв", "клев", "тактика", "место", "водоём", "водоем",
        "завтра", "сегодня", "выезд", "поездка", "ловить", "рыбалка",
    ],
    AIScenario.TACKLE_EXPERT.value: [
        "спиннинг", "удочка", "удилище", "катушка", "леска", "плетёнка", "плетенка",
        "поводок", "оснастка", "крючок", "балансир", "воблер", "блесна", "джеркбейт",
        "фидер", "поплавок", "снасть", "снасти",
    ],
    AIScenario.SHOPPING_EXPERT.value: [
        "купить", "цена", "стоимость", "магазин", "заказать", "бюджет", "рублей",
        "подобрать", "подбери", "где купить", "наличие",
    ],
    AIScenario.PHOTO_EXPERT.value: [
        "фото", "фотография", "снимок", "на фото", "посмотри", "что за рыба",
        "определи", "распознай",
    ],
    AIScenario.EDUCATION_EXPERT.value: [
        "как", "объясни", "научи", "что такое", "чем отличается", "разница",
        "техника", "узел", "монтаж", "инструкция",
    ],
    AIScenario.PRODUCT_COMPARISON.value: [
        "сравни", "сравнение", "лучше", "хуже", "что выбрать", "или",
        "отличие", "разница между",
    ],
}


def detect_scenario(text: str, has_photo: bool = False) -> str:
    """
    Определяет сценарий по тексту и наличию фото.
    Приоритет: photo > product_comparison > shopping > tackle > education > fishing > general.
    """
    if has_photo:
        return AIScenario.PHOTO_EXPERT.value

    lowered = text.lower()

    # Приоритетный порядок проверки
    priority = [
        AIScenario.PRODUCT_COMPARISON.value,
        AIScenario.SHOPPING_EXPERT.value,
        AIScenario.TACKLE_EXPERT.value,
        AIScenario.EDUCATION_EXPERT.value,
        AIScenario.FISHING_EXPERT.value,
    ]

    for scenario in priority:
        for kw in _KEYWORDS[scenario]:
            if kw in lowered:
                return scenario

    return AIScenario.GENERAL.value