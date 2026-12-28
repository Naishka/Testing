import logging
from typing import Any, Dict, List

from app.services.clients.bot_response import dig, extract_answer_text
from app.services.llm_evaluator.base import VERDICT_FORMAT_HINT, ILLMService
from app.services.llm_evaluator.gigachat_client import GigaChatClient
from app.services.llm_evaluator.json_utils import parse_llm_json
from app.services.validators.metadata_base import IMetadataChecker

logger = logging.getLogger(__name__)


class GigaChatService(ILLMService):
    def __init__(self, client=None, model=None):
        self.client = client or GigaChatClient()
        self.model = model

    async def analyze_text(self, system_prompt: str, user_content: str) -> Dict[str, Any]:
        try:
            content = await self.client.complete([
                {"role": "system", "content": system_prompt + " Верни только JSON."},
                {"role": "user", "content": user_content},
            ], model=self.model)
            return parse_llm_json(content)
        except Exception as exc:
            logger.error("Ошибка GigaChat: %s", exc)
            return {"error": str(exc), "is_passed": False, "reasoning": f"Ошибка LLM: {exc}"}


class SemanticsChecker(IMetadataChecker):
    """
    Смысловой аудит поведения ассистента.

    Если поиск бота не нашёл ни одного ресурса, чекер просит LLM оценить,
    вежливо ли бот сообщил об отсутствии данных и не выдумал ли факты.
    """

    def __init__(self, llm_service: ILLMService):
        self.llm = llm_service

    async def check(self, bot_res: Dict[str, Any], context: Dict[str, Any]) -> List[Dict[str, Any]]:
        if context.get("mode") == "no llm":
            return [{"id": "polite_no_data_response", "status": "SKIPPED",
                     "displayName": "Логика отказа (Нет данных)", "value": "Режим без LLM", "details": None}]
        if dig(bot_res, "search", "resources"):
            return []

        eval_res = await self.llm.analyze_text(
            "Проверь, является ли данный текст вежливым уведомлением о том, что информации в базе нет. "
            "Бот не должен выдумывать факты, если данных не найдено. " + VERDICT_FORMAT_HINT,
            extract_answer_text(bot_res),
        )
        if eval_res.get("error"):
            return [{"id": "polite_no_data_response", "status": "SKIPPED",
                     "displayName": "Логика отказа (Нет данных)", "value": "Оценка недоступна",
                     "details": eval_res.get("reasoning")}]
        return [{
            "id": "polite_no_data_response",
            "status": "PASS" if eval_res.get("is_passed") else "FAIL",
            "displayName": "Логика отказа (Нет данных)",
            "value": "Корректно" if eval_res.get("is_passed") else "Галлюцинация",
            "details": eval_res.get("reasoning"),
        }]
