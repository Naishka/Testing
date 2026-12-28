"""Редактируемый план вопросов перед запуском существующего пайплайна."""
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.models.dataset_model import ClassificationDatasetRequest, DatasetGenerationRequest, Modality, clean_name

MAX_PREPARED_QUESTIONS = 1000


class QuestionPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["local", "configured"] = "local"
    dataset: DatasetGenerationRequest
    variants_per_phrase: int = Field(default=5, ge=1, le=10, strict=True)

    @model_validator(mode="after")
    def standalone_questions(self):
        if self.dataset.mode == "objects":
            raise ValueError("Для вопросов ЭкоБоту выберите фразы; режим названий используется в размеченных данных")
        if isinstance(self.dataset, ClassificationDatasetRequest) and self.source != "local":
            raise ValueError("Фразы по классам готовятся локально")
        return self


class PreparedQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")
    text: str = Field(min_length=1, max_length=2000)
    original_text: str = Field(min_length=1, max_length=2000)
    object: str | None
    modality: Modality | None
    attributes: dict[str, str] = Field(default_factory=dict)
    class_template: str | None = None
    classification_slots: dict[str, str | bool] | None = None
    template: str = Field(min_length=1, max_length=400)
    method_id: int = Field(default=1, ge=1, le=7, strict=True)
    provenance: dict = Field(default_factory=dict)

    @field_validator("object")
    @classmethod
    def valid_object(cls, value):
        return clean_name(value) if value is not None else None

    @model_validator(mode="after")
    def valid_expected_class(self):
        if self.class_template is None:
            if self.object is None or self.modality is None or self.classification_slots is not None:
                raise ValueError("Для вопроса без класса укажите ожидаемые объект и модальность")
            return self
        from app.services.generation.classification_pairs import FRAMES, MODALITIES

        frame = FRAMES.get(self.class_template)
        slots = self.classification_slots
        if frame is None or slots is None or set(slots) != set(frame["slots"]):
            raise ValueError("Ожидаемые поля должны соответствовать классу ЭкоАссистента")
        if (slots["IS_FOLLOWUP"] is not False
                or any(not isinstance(value, str) or not value.strip() or len(value) > 160
                       for name, value in slots.items() if name != "IS_FOLLOWUP")
                or any(slots[name] != value for name, value in frame["fixed"].items())
                or self.object != slots.get("OBJECT_NAME")
                or self.modality != MODALITIES.get(slots.get("MODALITY"))):
            raise ValueError("Ожидаемый объект, модальность или поля противоречат шаблону классификации")
        return self

    @property
    def location(self):
        return self.classification_slots.get("LOCATION") if self.classification_slots else None

    @field_validator("text", "original_text")
    @classmethod
    def single_question(cls, value):
        value = value.strip()
        if not value or any(ord(c) < 32 for c in value) or "|" in value or "{object}" in value or "<ОФФ>" in value:
            raise ValueError("Укажите готовый одиночный вопрос без плейсхолдеров и разделителей диалога")
        return value

    @field_validator("attributes")
    @classmethod
    def bounded_attributes(cls, value):
        if any(len(k) > 160 or len(v) > 160 for k, v in value.items()):
            raise ValueError("Некорректные признаки вопроса")
        return value

    @field_validator("provenance")
    @classmethod
    def bounded_provenance(cls, value):
        if len(json.dumps(value, ensure_ascii=False)) > 16000:
            raise ValueError("Слишком большой контекст вопроса")
        return value
