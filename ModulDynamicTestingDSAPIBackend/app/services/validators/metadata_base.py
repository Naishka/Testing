from abc import ABC, abstractmethod
from typing import Any, Dict, List


class IMetadataChecker(ABC):
    """Интерфейс блока проверок служебных метаданных ответа бота (slots, search, debug)."""

    @abstractmethod
    async def check(self, bot_res: Dict[str, Any], context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Метод возвращает список проверок вида {"id", "status", "displayName", "value", "details"?}.
        `context` содержит исходный вопрос ("query") и ожидаемый объект ("obj_name").
        """
