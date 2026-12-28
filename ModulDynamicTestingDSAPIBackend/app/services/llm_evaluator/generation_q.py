import logging
from typing import Any, List, Tuple

from app.services.llm_evaluator.gigachat_client import GigaChatClient

from app.core.constants import GenerationMethod
from app.services.generation.base import IQuestionGenerator
from app.services.llm_evaluator.json_utils import parse_llm_json

logger = logging.getLogger(__name__)

_VARIATION_RULES = (
    "Сохраняй исходный смысл, объект, географическое название и тип запроса. "
    "Не добавляй другие объекты, отрицания или новые факты. Не отвечай на вопрос. "
    "Вариации должны включать: разные формулировки, разный порядок слов, возможные опечатки, "
    "грамматически согласованные падежи, изменение структуры предложения, разный уровень вежливости. "
    "Не делай опечатки в названиях объектов и мест. "
)


def _normalize_variants(raw_variants: Any) -> List[str]:
    """
    Функция приводит список вариаций из ответа модели к списку строк.

    Модель может вернуть как ["вопрос", ...], так и [["вопрос", "вид вариации"], ...]
    или [{"question": ...}, ...]. Пустые элементы отбрасываются.
    """
    if not isinstance(raw_variants, list):
        return []
    result = []
    for item in raw_variants or []:
        if isinstance(item, str):
            text = item
        elif isinstance(item, (list, tuple)) and item:
            text = item[0]
        elif isinstance(item, dict):
            text = item.get("question") or item.get("text")
        else:
            continue
        if not isinstance(text, str):
            continue
        text = text.strip()
        if text and text not in result:
            result.append(text)
    return result


class GigaChatGenerator(IQuestionGenerator):
    """Генератор вариаций вопросов через GigaChat."""
    def __init__(self, client=None):
        self.client = client or GigaChatClient()

    async def generate(self, query: str, count: int, **kwargs) -> List[Tuple[str, int]]:
        if count <= 0:
            return []
        if not kwargs.get("allow_llm", True):
            return [(query, int(GenerationMethod.SIMPLE))]
        rules = _VARIATION_RULES if kwargs.get("allow_typos", True) else _VARIATION_RULES.replace("возможные опечатки, ", "")
        prompt = (f"Создай ровно {count} вариаций вопроса пользователя. " + rules
                  + 'Верни только JSON: {"variants": ["вопрос 1", "вопрос 2"]}')
        try:
            content = await self.client.complete([
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"Шаблон вопроса: {query}"},
            ], temperature=1)
            variants = _normalize_variants(parse_llm_json(content).get("variants"))
            logger.info("GigaChat сгенерировал %d вариаций", len(variants))
        except Exception as exc:
            logger.warning("GigaChat не сгенерировал вариации: %s", exc)
            variants = []
        return [(v, int(GenerationMethod.LLM_GIGACHAT)) for v in variants[:count]] or [(query, int(GenerationMethod.SIMPLE))]


# Совместимость импортов для внешних скриптов; прежние провайдеры не вызываются.
LLMServiceGenerationQuestions = GigaChatGenerator
PolzaGPTGenerator = GigaChatGenerator
