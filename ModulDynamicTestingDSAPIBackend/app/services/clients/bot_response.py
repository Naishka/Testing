"""
Вспомогательные функции для разбора ответа тестируемого бота.

Ответ бота — это вложенный JSON, в котором любой уровень может отсутствовать
или прийти как null. Функции модуля безопасно достают нужные поля, чтобы
валидаторы не падали с AttributeError на `None.get(...)`.
"""
import ast
import json
import logging
import re
from typing import Any, Dict

logger = logging.getLogger(__name__)


def dig(data: Any, *keys: str, default: Any = None) -> Any:
    """
    Функция последовательно спускается по ключам словаря и возвращает найденное значение.

    Если на каком-то уровне ключа нет или значение не является словарём,
    функция возвращает `default`. Пример: dig(res, "search", "debug", "total_time").
    """
    current = data
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
        if current is None:
            return default
    return current


def extract_answer_text(bot_res: Dict[str, Any]) -> str:
    """
    Функция возвращает текст ответа, который увидит пользователь.

    Порядок поиска: result.answer -> content -> пустая строка.
    При ошибке транспорта (ключ "error") функция тоже возвращает пустую строку,
    чтобы проверка «Наличие ответа» корректно получила FAIL.
    """
    answer = dig(bot_res, "result", "answer")
    if answer is None and isinstance(bot_res, dict):
        answer = bot_res.get("content")
    return str(answer) if answer is not None else ""


def extract_class_template(response: dict) -> str | None:
    value = dig(response, "slots", "template")
    return value.strip() if isinstance(value, str) and value.strip() else None


def parse_bot_response(raw_data: Any) -> Dict[str, Any]:
    """
    Функция приводит ответ бота к словарю.

    Бот может вернуть уже готовый dict, JSON-строку или строку в формате Python
    (с True/False/None и одинарными кавычками). Если распарсить не удалось,
    исходный текст кладётся в ключ "content".
    """
    if isinstance(raw_data, dict):
        return raw_data

    raw_str = str(raw_data)
    match = re.search(r"(\{.*\})", raw_str, re.DOTALL)
    if not match:
        return {"content": raw_str}

    candidate = match.group(1).strip()
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass
    try:
        parsed = ast.literal_eval(candidate)
        if isinstance(parsed, dict):
            return parsed
    except (ValueError, SyntaxError) as e:
        logger.debug("Не удалось разобрать ответ бота как Python-литерал: %s", e)
    return {"content": candidate}
