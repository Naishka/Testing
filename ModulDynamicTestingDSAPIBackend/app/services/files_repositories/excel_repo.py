import logging
from typing import List

import pandas as pd

from .base import ITemplateRepository, QuestionTemplate

logger = logging.getLogger(__name__)


class ExcelTemplateRepository(ITemplateRepository):
    """
    Загрузка шаблонов вопросов из Excel-файла.

    Ожидаемые колонки: `id` и `Шаблон`. Пустые строки пропускаются.
    Используется, когда клиент не передал шаблоны в запросе на запуск тестирования.
    """

    def __init__(self, file_path: str):
        self.file_path = file_path

    def get_all_templates(self) -> List[QuestionTemplate]:
        try:
            df = pd.read_excel(self.file_path)
        except Exception as e:
            logger.error("Ошибка загрузки шаблонов из Excel (%s): %s", self.file_path, e)
            return []
        df = df.dropna(subset=["Шаблон"])
        return [QuestionTemplate(id=int(row["id"]), text=str(row["Шаблон"]).strip()) for _, row in df.iterrows()]
