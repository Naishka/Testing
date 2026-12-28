from typing import Any, Dict

from app.services.llm_evaluator.base import ILLMService


class MapSemanticValidator:
    """
    Проверка через LLM, решает ли присланная ботом карта запрос пользователя.

    Сервис получает LLM-клиент извне, чтобы не создавать отдельное подключение
    к GigaChat на каждый валидатор.
    """

    SYSTEM_PROMPT = (
        "Ты — эксперт по ГИС и навигации.\n"
        "Задание: оцени, насколько данная карта и её описание решают запрос пользователя.\n"
        'Верни строго JSON: {"is_passed": bool, "reasoning": "аргументация", "score": int}'
    )

    def __init__(self, llm_service: ILLMService):
        self.llm = llm_service

    async def validate_map_context(self, user_query: str, map_description: str, map_url: str) -> Dict[str, Any]:
        return await self.llm.analyze_text(
            self.SYSTEM_PROMPT,
            f"Пользователь спросил: {user_query}\n"
            f"Бот предоставил описание: {map_description}\n"
            f"Бот предоставил ссылку на карту: {map_url}",
        )
