import ast
import json
import re
from typing import Any, Dict

_JSON_OBJECT_RE = re.compile(r"\{.*\}", re.DOTALL)


def parse_llm_json(text: str) -> Dict[str, Any]:
    """
    Функция извлекает JSON-объект из ответа языковой модели.

    Модели часто оборачивают JSON в ```json ... ``` или добавляют текст до и после,
    а иногда отвечают «питоновским» словарём с одинарными кавычками. Функция берёт
    фрагмент от первой «{» до последней «}» и пробует json.loads, затем ast.literal_eval.
    Если ничего не получилось, выбрасывается ValueError.
    """
    match = _JSON_OBJECT_RE.search(text or "")
    if not match:
        raise ValueError(f"В ответе модели нет JSON-объекта: {text[:200]!r}")

    fragment = match.group(0)
    try:
        return json.loads(fragment)
    except json.JSONDecodeError:
        pass
    try:
        # Python-литерал: заменяем JSON-значения на питоновские аналоги
        python_like = re.sub(r"\btrue\b", "True", fragment)
        python_like = re.sub(r"\bfalse\b", "False", python_like)
        python_like = re.sub(r"\bnull\b", "None", python_like)
        result = ast.literal_eval(python_like)
    except (ValueError, SyntaxError) as e:
        raise ValueError(f"Не удалось разобрать JSON из ответа модели: {e}") from e
    if not isinstance(result, dict):
        raise ValueError("Ответ модели не является JSON-объектом")
    return result
