"""Контракт генератора датасета; лимиты ограничивают CPU и память задачи."""

from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    field_validator,
)

from app.models.testing_status import TaskInfo
from app.services.generation.object_typos import WORD, clean, prepare_labels

ObjectName = Annotated[
    str, StringConstraints(strict=True, min_length=1, max_length=160)
]


class StartTyposRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    objects: list[ObjectName] = Field(min_length=1, max_length=1500)
    seed: StrictInt = Field(default=42, ge=0, le=2147483647)

    @field_validator("objects")
    @classmethod
    def validate_objects(cls, values: list[str]) -> list[str]:
        normalized = []
        for value in values:
            if any(ord(char) < 32 for char in value):
                raise ValueError("Название не должно содержать управляющие символы.")
            value = clean(value)
            words = WORD.findall(value)
            if not words or len(words) > 12:
                raise ValueError("Название должно содержать от 1 до 12 слов.")
            normalized.append(value)
        entries = prepare_labels(normalized)
        if sum(len(entry["forms"]) for entry in entries) > 3000:
            raise ValueError("Допускается не более 3000 форм с учётом синонимов.")
        return normalized


class TypoTaskInfo(TaskInfo):
    task_type: Literal["object_typos"] = "object_typos"
    seed: int = 42
    source_count: int = 0
    stage: str = "Ожидание запуска"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
