import logging
from typing import List, Tuple

from app.core.constants import GenerationMethod
from .base import IQuestionGenerator, QuestionVariant, detailed_variants

logger = logging.getLogger(__name__)


class MultiStrategyGenerator(IQuestionGenerator):
    """Существующий композит: общий сбор, дедупликация и лимит результатов.

    По умолчанию сохраняет прежние квоты и переживает сбой отдельной стратегии.
    Полный набор локальных вариантов использует quota_policy='all', а strict=True
    не позволяет представить ошибку локальной генерации как готовый датасет.
    """
    def __init__(self, generators: List[IQuestionGenerator], *, strict=False, quota_policy="balanced"):
        if quota_policy not in ("balanced", "all"):
            raise ValueError("Неизвестная политика квот")
        self.generators = generators
        self.strict = strict
        self.quota_policy = quota_policy

    async def generate(self, query: str, count: int, **kwargs) -> List[Tuple[str, int]]:
        return [variant.as_pair() for variant in await self.generate_detailed(query, count, **kwargs)]

    async def generate_detailed(self, query: str, count: int, **kwargs) -> List[QuestionVariant]:
        if count <= 0:
            return []
        fallback = QuestionVariant(query, int(GenerationMethod.SIMPLE), {
            **kwargs.get("generation_metadata", {}), "strategy": "SimpleGenerator"})
        if not self.generators:
            return [fallback]
        count_per_gen = max(1, -(-count // len(self.generators)))
        unique = {}
        for generator in self.generators:
            quota = count if self.quota_policy == "all" else max(count_per_gen, count-len(unique))
            try:
                variants = await detailed_variants(generator, query, quota, **kwargs)
            except Exception as exc:
                if self.strict:
                    raise
                logger.warning("Ошибка генератора %s: %s", type(generator).__name__, exc)
                continue
            for variant in variants:
                text = variant.text.strip()
                key = " ".join(text.casefold().split())
                if not text:
                    continue
                if key in unique:
                    diagnostics = kwargs.get("generation_diagnostics")
                    if diagnostics is not None:
                        diagnostics["duplicates_removed"] = diagnostics.get("duplicates_removed", 0)+1
                else:
                    unique[key] = QuestionVariant(text, variant.method_id, dict(variant.metadata))
        return list(unique.values())[:count] or [fallback]
