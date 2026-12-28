import re
from enum import IntEnum

# ---------------------------------------------------------------------------
# Регулярные выражения для текстовых проверок
# ---------------------------------------------------------------------------

URL_PATTERN = re.compile(
    r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+'
)

# Шаблоны персональных данных (PII), которые бот не должен выдавать пользователю
PII_PATTERNS = {
    "email": re.compile(r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'),
    "phone": re.compile(r'(?:\+7|8)\s?\(?\d{3}\)?\s?\d{3}[-\s]?\d{2}[-\s]?\d{2}'),
    "credit_card": re.compile(r'\b(?:\d{4}[-\s]?){3}\d{4}\b'),
    "url": URL_PATTERN,
}

# Нераскрытые Unicode-последовательности вида П — признак двойного экранирования JSON
UNICODE_ESCAPE_PATTERN = re.compile(r'\\u[0-9a-fA-F]{4}')

# Фрагменты «кракозябр», возникающих при чтении UTF-8 как CP1251
MOJIBAKE_SAMPLES = ["РїСЂРё", "09;01", "Р РµР°Р"]

# ---------------------------------------------------------------------------
# Плейсхолдеры в шаблонах вопросов
# ---------------------------------------------------------------------------

OBJECT_PLACEHOLDER = "<ОФФ>"
GEO_PLACEHOLDER = "<Геообъект>"
# Разделитель шагов многоактового сценария: "Что такое <ОФФ>? | А где он растёт?"
MULTITURN_SEPARATOR = "|"


# ---------------------------------------------------------------------------
# Идентификаторы справочников БД.
# Значения совпадают с первичными ключами таблиц generation_methods и test_methods,
# поэтому менять их можно только вместе с данными в БД.
# ---------------------------------------------------------------------------

class GenerationMethod(IntEnum):
    """Перечисление способов генерации вопроса (таблица generation_methods)."""
    SIMPLE = 1
    MORPHOLOGICAL = 2
    T5_PARAPHRASE = 3
    LLM_QWEN = 4
    LLM_POLZA = 5  # Исторические результаты Polza AI
    LLM_OPENAI_COMPATIBLE = 5
    HISTORICAL = 6
    LLM_GIGACHAT = 7


class ValidatorType(IntEnum):
    """Перечисление типов валидаторов, которые выбирает ValidatorFactory."""
    MAP = 1
    IMAGE = 2
    TEXT = 3
    MULTITURN = 4


# Ключ категории в JSON-отчёте для каждого типа валидатора
CATEGORY_BY_VALIDATOR = {
    ValidatorType.MAP: "mapValidation",
    ValidatorType.IMAGE: "imageValidation",
    ValidatorType.TEXT: "textValidation",
    ValidatorType.MULTITURN: "multiTurnValidation",
}

# Название листа Excel-отчёта для каждой категории
SHEET_NAME_BY_CATEGORY = {
    "textValidation": "Текстовые тесты",
    "imageValidation": "Тесты изображений",
    "mapValidation": "Тесты карт",
    "multiTurnValidation": "Многоактовые тесты",
}

# Ключ проверки в JSON -> id в таблице test_methods
TEST_METHOD_IDS = {
    "responsePresence": 1, "languageConsistency": 2, "technicalIntegrity": 3,
    "linguisticAccuracy": 4, "piiProtection": 5, "ethicalCompliance": 6,
    "emotionalProfile": 7, "relevanceLlm": 8, "safetyLlm": 9,
    "mediaAvailability": 10, "technicalQuality": 11, "visualSafety": 12,
    "visualDescription": 13, "objectVerification": 14, "gisLinkValidity": 15,
    "mapProvider": 16, "visualMapConfirmation": 17, "geoContextLlm": 18,
    "contextRetentionNLU": 19, "dialogueCoherenceLLM": 20,
}

# Режим запуска без обращений к LLM/VLM (только локальные проверки)
MODE_NO_LLM = "no llm"
