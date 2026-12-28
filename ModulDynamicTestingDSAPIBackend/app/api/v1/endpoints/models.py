from typing import List, Literal, Optional

from pydantic import BaseModel, Field, model_validator
from app.models.question_preparation import PreparedQuestion, QuestionPreviewRequest, MAX_PREPARED_QUESTIONS
from app.models.dataset_model import identity


class StartTestingRequest(BaseModel):
    """
    Тело запроса POST /pipeline_testing/start.

    Если `templates` не передан, шаблоны загружаются из Excel-файла PATH_TEMPLATES_EXCEL.
    Если `endpoint_url` не передан, используется BOT_DOMAIN + BOT_TEST_QUERY_PATH из настроек.
    """
    # "llm" — все проверки, "no llm" — только локальные (без обращений к LLM/VLM)
    mode: Literal["llm", "no llm"] = "llm"

    validation_categories: List[Literal["textValidation", "imageValidation", "mapValidation", "multiTurnValidation"]] = Field(
        default_factory=lambda: ["textValidation", "imageValidation", "mapValidation", "multiTurnValidation"], min_length=1, max_length=4)

    user_id: int

    assistant_name: str
    assistant_code_name: Optional[str] = None

    # Полный URL метода бота, например https://host/core-api/search_pipeline
    endpoint_url: Optional[str] = None
    api_token: Optional[str] = None

    objects: List[str] = Field(..., description="Названия объектов, используемых в вопросах")
    geo_objects: List[str] = Field(default_factory=list, description="Значения для плейсхолдера <Геообъект>")
    templates: List[str] = Field(default_factory=list, description="Шаблоны вопросов с плейсхолдером <ОФФ>")

    selected_checks: Optional[List[str]] = Field(default=None, min_length=1, max_length=27)

    reviewed_questions: Optional[List[PreparedQuestion]] = Field(default=None, min_length=1, max_length=MAX_PREPARED_QUESTIONS)
    question_preparation: Optional[QuestionPreviewRequest] = None

    @model_validator(mode="after")
    def validate_reviewed_plan(self):
        if self.selected_checks is not None:
            from app.services.validators.selection import CHECK_IDS
            if len(set(self.selected_checks)) != len(self.selected_checks) or not set(self.selected_checks) <= CHECK_IDS:
                raise ValueError("Неизвестные или повторяющиеся проверки")
        if self.reviewed_questions is not None:
            names = {identity(name) for name in self.objects}
            if any(q.object is not None and identity(q.object) not in names for q in self.reviewed_questions):
                raise ValueError("Объект подготовленного вопроса отсутствует в списке тестирования")
            if len({q.id for q in self.reviewed_questions}) != len(self.reviewed_questions):
                raise ValueError("Идентификаторы подготовленных вопросов не должны повторяться")
        elif self.question_preparation is not None:
            raise ValueError("Сначала подготовьте и проверьте вопросы")
        elif not self.objects:
            raise ValueError("Добавьте хотя бы один объект тестирования")
        return self
