"""Настройка генерации и обнаружение моделей локального сервера."""

import httpx
from app.services.llm_evaluator.gigachat_client import GigaChatClient
from fastapi import APIRouter, HTTPException

from app.services.generation.runtime_settings import (
    GenerationSettings,
    load_generation_settings,
    local_url,
    save_generation_settings,
)

router = APIRouter()


async def models_for(provider: str, server_url: str) -> list[str]:
    if provider == "gigachat":
        try:
            return await GigaChatClient().models()
        except Exception as exc:
            raise HTTPException(503, f"GigaChat недоступен: {exc}") from exc
    if provider != "openai_compatible":
        raise HTTPException(422, "Выберите GigaChat или OpenAI-совместимый сервер.")
    try:
        url = local_url(server_url)
        endpoint = "/v1/models"
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            response = await client.get(url + endpoint)
            response.raise_for_status()
            data = response.json()
        models = [
            item.get("id")
            for item in data.get("data", [])
        ]
        return sorted({name for name in models if isinstance(name, str) and name})
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (httpx.HTTPError, KeyError, TypeError) as exc:
        raise HTTPException(
            503, f"Не удалось подключиться к серверу моделей: {exc}"
        ) from exc


@router.get("", response_model=GenerationSettings)
def current():
    try:
        return load_generation_settings()
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Не удалось прочитать настройки генерации.") from exc


@router.get("/models")
async def models(provider: str, server_url: str):
    return {"models": await models_for(provider, server_url)}


@router.put("", response_model=GenerationSettings)
async def save(value: GenerationSettings):
    if value.question_method != "existing":
        available = await models_for(value.question_method, value.server_url)
        if value.model not in available:
            raise HTTPException(422, "Выбранная модель отсутствует на сервере.")
    try:
        save_generation_settings(value)
    except OSError as exc:
        raise HTTPException(503, "Не удалось сохранить настройки генерации.") from exc
    return value
