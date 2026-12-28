"""Выбор генератора на уровне сессии без изменения composition root."""


from openai import AsyncOpenAI
from app.services.llm_evaluator.gigachat_client import GigaChatClient

from app.core.constants import GenerationMethod
from app.services.generation.base import IQuestionGenerator
from app.services.generation.strategies import TyposGenerator
from app.services.generation.runtime_settings import GenerationSettings
from app.services.llm_evaluator.generation_q import (
    _VARIATION_RULES,
    _normalize_variants,
)
from app.services.llm_evaluator.json_utils import parse_llm_json


class ConfiguredGenerator(IQuestionGenerator):
    def __init__(self, existing: IQuestionGenerator, config: GenerationSettings, typo_generator=None):
        self.existing = existing
        self.config = config
        self.typo_generator = typo_generator or TyposGenerator()
        self._gigachat_client = None

    async def generate(self, query: str, count: int, **kwargs):
        config = self.config
        if config.question_method == "existing":
            variants = await self.existing.generate(
                query, count, allow_typos=config.typos_enabled, **kwargs
            )
        else:
            prompt = (
                f"Создай до {count} вариантов вопроса, сохрани объект и смысл. "
                + _VARIATION_RULES.replace(
                    "возможные опечатки, ",
                    "" if not config.typos_enabled else "возможные опечатки, ",
                )
                + 'Верни JSON: {"variants":["..."]}.'
            )
            try:
                if config.question_method == "gigachat":
                    if self._gigachat_client is None:
                        self._gigachat_client = GigaChatClient()
                    content = await self._gigachat_client.complete([
                        {"role": "system", "content": prompt},
                        {"role": "user", "content": query},
                    ], model=config.model, temperature=1)
                    data = parse_llm_json(content)
                    method = int(GenerationMethod.LLM_GIGACHAT)
                else:
                    client = AsyncOpenAI(
                        base_url=config.server_url + "/v1",
                        api_key="local",
                        timeout=40,
                        max_retries=0,
                    )
                    response = await client.chat.completions.create(
                        model=config.model,
                        messages=[
                            {"role": "system", "content": prompt},
                            {"role": "user", "content": query},
                        ],
                    )
                    data = parse_llm_json(response.choices[0].message.content)
                    method = int(GenerationMethod.LLM_OPENAI_COMPATIBLE)
                texts = _normalize_variants(data.get("variants"))[:count]
            except Exception as exc:
                raise RuntimeError(
                    f"Генератор {config.question_method} недоступен: {exc}"
                ) from exc
            if not texts:
                raise RuntimeError("Выбранная модель не вернула вариантов вопросов.")
            variants = [(text, method) for text in texts]
        if not config.typos_enabled:
            return variants
        return [
            (
                self._add_typos(
                    text, kwargs.get("obj_name", ""), kwargs.get("geo_name")
                ),
                method,
            )
            for text, method in variants
        ]

    def _add_typos(self, text: str, obj_name: str, geo_name: str | None) -> str:
        return self.typo_generator.apply_settings(text, obj_name, geo_name, self.config)
