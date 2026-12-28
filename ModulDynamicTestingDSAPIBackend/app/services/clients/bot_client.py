import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

import httpx

from app.services.clients.bot_response import parse_bot_response

logger = logging.getLogger(__name__)


class IBotClient(ABC):
    """Интерфейс клиента тестируемого бота. Пайплайн зависит только от него."""

    @abstractmethod
    async def send_query(self, query: str) -> Dict[str, Any]:
        """Метод отправляет вопрос боту и возвращает его ответ в виде словаря."""

    async def aclose(self) -> None:
        """Метод освобождает сетевые ресурсы клиента. По умолчанию ничего не делает."""


class EcobotHttpClient(IBotClient):
    """
    HTTP-клиент «ЭкоБота».

    Клиент создаётся на одну сессию тестирования и переиспользует одно
    TCP-соединение для всех вопросов. Если задан `api_token`, он передаётся
    в заголовке `Authorization: Bearer <token>`.
    Ошибки сети и HTTP не пробрасываются наружу: клиент возвращает словарь
    с ключом "error", а валидаторы фиксируют такой ответ как проваленный.
    """

    def __init__(self, url: str, api_token: Optional[str] = None, timeout: float = 40.0):
        self.url = url
        headers = {"Authorization": f"Bearer {api_token}"} if api_token else {}
        self._client = httpx.AsyncClient(timeout=timeout, headers=headers)

    async def send_query(self, query: str) -> Dict[str, Any]:
        try:
            response = await self._client.post(self.url, json={"query": query})
        except httpx.HTTPError as e:
            logger.warning("Бот недоступен (%s): %s", self.url, e)
            return {"error": str(e)}

        if response.status_code != 200:
            logger.warning("Бот вернул HTTP %s на запрос '%s'", response.status_code, query)
            return {"error": f"Status {response.status_code}"}

        try:
            return parse_bot_response(response.json())
        except ValueError:
            return parse_bot_response(response.text)

    async def aclose(self) -> None:
        await self._client.aclose()
