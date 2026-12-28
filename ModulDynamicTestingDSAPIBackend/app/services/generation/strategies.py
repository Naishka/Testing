import hashlib
import json
import re
from dataclasses import dataclass
import random
from typing import List, Tuple

from app.core.constants import GenerationMethod
from .base import IQuestionGenerator, QuestionVariant
from .object_typos import word_edits, apply_edits



class SimpleGenerator(IQuestionGenerator):
    """Генератор возвращает исходный вопрос без изменений (базовая линия для сравнения)."""

    async def generate(self, query: str, count: int, **kwargs) -> List[Tuple[str, int]]:
        return [(query, int(GenerationMethod.SIMPLE))] if count > 0 else []


@dataclass(frozen=True)
class TypoOptions:
    typos_enabled: bool = False
    typos_per_phrase: int = 1
    typo_count: int = 1
    typo_target: str = "all"
    seed: int = 42
    typo_operations: tuple[str, ...] | None = None


def _typo_identity(value):
    return " ".join(value.casefold().replace("ё", "е").split())


class TyposGenerator(IQuestionGenerator):
    """
    Генератор вносит случайные опечатки: в слове длиннее 3 букв с вероятностью
    `error_rate` переставляются две соседние буквы. Варианты помечаются как морфологические,
    так как отдельного метода «опечатки» в справочнике generation_methods нет.
    """

    def __init__(self, error_rate: float = 0.3):
        self.error_rate = error_rate

    def _add_typos(self, text: str) -> str:
        new_words = []
        for word in text.split():
            if len(word) > 3 and random.random() < self.error_rate:
                idx = random.randint(1, len(word) - 2)
                chars = list(word)
                chars[idx], chars[idx + 1] = chars[idx + 1], chars[idx]
                word = "".join(chars)
            new_words.append(word)
        return " ".join(new_words)


    @staticmethod
    def variants_for_phrase(text, span, request):
        start, end = span
        edits = word_edits(text)
        if request.typo_operations is not None:
            edits = [e for e in edits if e.operation in request.typo_operations]
        if request.typo_target == "object":
            edits = [e for e in edits if e.start >= start and e.end <= end]
        elif request.typo_target == "outside_object":
            edits = [e for e in edits if e.end < start or e.start > end]
        # Не удаляем пробел между командой и названием: это уже может менять намерение.
        edits = [e for e in edits if e.operation != "remove_space"]
        rng = random.Random(int(hashlib.sha256(json.dumps([request.seed, text], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16], 16))
        rng.shuffle(edits)
        seen = {_typo_identity(text)}
        for first in edits:
            chosen = [first]
            if request.typo_count == 2:
                second = next((e for e in edits if e.end < first.start or e.start > first.end), None)
                if second is None:
                    continue
                chosen.append(second)
            variant = apply_edits(text, chosen)
            if _typo_identity(variant) in seen:
                continue
            seen.add(_typo_identity(variant))
            yield variant, [{"type": e.operation, "start": e.start, "end": e.end,
                             "before": text[e.start:e.end], "after": e.replacement} for e in chosen]
            if len(seen) > request.typos_per_phrase:
                break


    def apply_settings(self, text: str, obj_name: str, geo_name: str | None, config) -> str:
        protected = []
        for name in (obj_name, geo_name):
            if name:
                protected.extend(
                    (m.start(), m.end())
                    for m in re.finditer(re.escape(name), text, re.I)
                )
        operations = (
            {"transpose_letters"}
            if config.typo_method == "transpose"
            else {
                "delete_letter",
                "transpose_letters",
                "repeat_letter",
                "keyboard_substitution",
                "phonetic_substitution",
                "insert_letter",
                "remove_space",
            }
        )
        candidates = [
            edit
            for edit in word_edits(text.lower())
            if edit.operation in operations
            and not any(
                edit.start <= end and edit.end >= start for start, end in protected
            )
        ]
        if not candidates:
            return text
        seed = int.from_bytes(
            hashlib.sha256(
                (text + str(config.model) + str(config.typo_probability)).encode()
            ).digest()[:8],
            "big",
        )
        rng = random.Random(seed)
        if rng.random() > config.typo_probability:
            return text
        rng.shuffle(candidates)
        chosen = []
        for edit in candidates:
            if all(edit.end <= old.start or edit.start >= old.end for old in chosen):
                chosen.append(edit)
            if len(chosen) >= config.typo_count:
                break
        return apply_edits(text, chosen)


    async def generate_detailed(self, query, count, **kwargs):
        options = kwargs.get("typo_options")
        if options is None:
            return await super().generate_detailed(query, count, **kwargs)
        if count <= 0 or not options.typos_enabled:
            return []
        clean_variants = kwargs.get("clean_variants") or [QuestionVariant(query, int(GenerationMethod.SIMPLE), {})]
        result = []
        for clean in clean_variants:
            form = clean.metadata.get("object_form") or kwargs.get("obj_name", "")
            start = clean.text.casefold().find(form.casefold()) if form else -1
            if start < 0 and options.typo_target == "object":
                continue
            span = (start, start+len(form)) if start >= 0 else (-1, -1)
            for text, operations in self.variants_for_phrase(clean.text, span, options):
                result.append(QuestionVariant(text, int(GenerationMethod.MORPHOLOGICAL), {
                    **clean.metadata, "method": "typo", "clean_input": clean.text,
                    "operations": operations, "strategy": type(self).__name__}))
                if len(result) >= count:
                    return result
        return result

    async def generate(self, query: str, count: int = 1, **kwargs) -> List[Tuple[str, int]]:
        if kwargs.get("typo_options") is not None:
            return [variant.as_pair() for variant in await self.generate_detailed(query, count, **kwargs)]
        method_id = int(GenerationMethod.MORPHOLOGICAL)
        variants = {self._add_typos(query) for _ in range(count * 3)} - {query}
        return [(v, method_id) for v in list(variants)[:count]] or [(query, method_id)]
