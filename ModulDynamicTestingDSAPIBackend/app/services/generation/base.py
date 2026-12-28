from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple


@dataclass(frozen=True)
class QuestionVariant:
    """Результат общей стратегии с происхождением; старый API пар сохраняется."""
    text: str
    method_id: int
    metadata: Dict[str, Any] = field(default_factory=dict)

    def as_pair(self) -> Tuple[str, int]:
        return self.text, self.method_id


class IQuestionGenerator(ABC):
    """Общий интерфейс генераторов вопросов для тестирования и датасетов.

    generate сохраняет контракт (текст, id метода). generate_detailed расширяет
    его метаданными и по умолчанию поддерживает все прежние реализации.
    При count <= 0 возвращается пустой список.
    """
    @abstractmethod
    async def generate(self, query: str, count: int, **kwargs) -> List[Tuple[str, int]]:
        pass

    async def generate_detailed(self, query: str, count: int, **kwargs) -> List[QuestionVariant]:
        if count <= 0:
            return []
        metadata = {**kwargs.get("generation_metadata", {}), "strategy": type(self).__name__}
        return [QuestionVariant(text, int(method), dict(metadata))
                for text, method in await self.generate(query, count, **kwargs)]


async def detailed_variants(generator, query: str, count: int, **kwargs) -> List[QuestionVariant]:
    """Адаптация прежних duck-typed генераторов, не наследовавших интерфейс."""
    detailed = getattr(generator, "generate_detailed", None)
    if detailed is not None:
        return await detailed(query, count, **kwargs)
    metadata = {**kwargs.get("generation_metadata", {}), "strategy": type(generator).__name__}
    return [QuestionVariant(text, int(method), dict(metadata))
            for text, method in await generator.generate(query, count, **kwargs)]
