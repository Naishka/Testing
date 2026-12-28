from abc import ABC, abstractmethod
from typing import List

from pydantic import BaseModel


class QuestionTemplate(BaseModel):
    """Шаблон вопроса из файла: id строки и текст с плейсхолдерами <ОФФ>/<Геообъект>."""
    id: int
    text: str


class ITemplateRepository(ABC):
    """Интерфейс источника шаблонов вопросов."""

    @abstractmethod
    def get_all_templates(self) -> List[QuestionTemplate]:
        """Метод возвращает все шаблоны; при ошибке чтения — пустой список."""
