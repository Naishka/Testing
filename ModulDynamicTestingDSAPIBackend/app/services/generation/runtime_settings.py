"""Настройки генерации, сохраняемые вместе с остальными файловыми результатами."""

import ipaddress
import json
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.config import settings


def local_url(value: str) -> str:
    parsed = urlparse(value)
    if (
        parsed.scheme != "http"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "Укажите адрес локального HTTP-сервера без пути и учётных данных."
        )
    try:
        allowed = (
            ipaddress.ip_address(parsed.hostname).is_private
            or ipaddress.ip_address(parsed.hostname).is_loopback
        )
    except ValueError:
        allowed = parsed.hostname == "localhost"
    if not allowed:
        raise ValueError("Допускаются localhost и адреса частной сети.")
    return value.rstrip("/")


class GenerationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_method: str = "existing"
    server_url: str = "http://localhost:11434"
    model: str = ""
    typos_enabled: bool = False
    typo_method: str = "adaptive"
    typo_probability: float = Field(default=0.3, ge=0, le=1)
    typo_count: int = Field(default=1, ge=1, le=2)

    @field_validator("question_method")
    @classmethod
    def question_choice(cls, value):
        if value not in ("existing", "gigachat", "openai_compatible"):
            raise ValueError("Неизвестный способ генерации вопросов.")
        return value

    @field_validator("typo_method")
    @classmethod
    def typo_choice(cls, value):
        if value not in ("adaptive", "transpose"):
            raise ValueError("Неизвестный способ генерации опечаток.")
        return value

    @field_validator("server_url")
    @classmethod
    def server_address(cls, value):
        return local_url(value)

    @model_validator(mode="after")
    def require_model(self):
        if self.question_method != "existing" and (
            not self.model
            or len(self.model) > 120
            or any(c.isspace() for c in self.model)
        ):
            raise ValueError("Выберите модель из списка сервера.")
        return self


def settings_path() -> Path:
    return Path(settings.PATH_RESULTS_DIR).resolve() / "generation_settings.json"


def load_generation_settings() -> GenerationSettings:
    path = settings_path()
    if not path.exists():
        return GenerationSettings()
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("question_method") == "ollama":
        data.update(question_method="gigachat", model=settings.GIGACHAT_MODEL)
    return GenerationSettings.model_validate(data)


def save_generation_settings(value: GenerationSettings) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(value.model_dump_json(indent=2), encoding="utf-8")
    temp.replace(path)
