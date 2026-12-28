"""Шаблонная стратегия существующего IQuestionGenerator и её контекст."""
import re

from app.core.constants import GenerationMethod
from .base import IQuestionGenerator, QuestionVariant
from .morph_base import IMorphologyEngine
from .strategies import TypoOptions


class WordOrderGenerator(IQuestionGenerator):
    """Явно заданная альтернативная формулировка сохраняет смысл шаблона."""
    async def generate(self, query, count, **kwargs):
        return [variant.as_pair() for variant in await self.generate_detailed(query, count, **kwargs)]

    async def generate_detailed(self, query, count, **kwargs):
        alternative = kwargs.get("alternate_variant")
        if count <= 0 or alternative is None:
            return []
        return [QuestionVariant(alternative.text, int(GenerationMethod.MORPHOLOGICAL),
                                {**alternative.metadata, "strategy": type(self).__name__})]


class TemplateQuestionGenerator(IQuestionGenerator):
    """Подставляет контекст и вызывает общий MultiStrategyGenerator.

    Без явного шаблонного контекста исходный вопрос не меняется: это сохраняет
    поведение прежнего динамического тестирования и пользовательских шаблонов.
    """
    def __init__(self, morph_engine: IMorphologyEngine, strategies: IQuestionGenerator):
        self.engine = morph_engine
        self.strategies = strategies

    async def generate(self, query, count, **kwargs):
        return [variant.as_pair() for variant in await self.generate_detailed(query, count, **kwargs)]

    @staticmethod
    def _render(pattern, object_form, attributes):
        suffix = " " + " ".join(attributes.values()) if attributes else ""
        text = pattern.format(object=object_form, attributes=suffix)
        text = re.sub(r"\b([Оо]) ([АаОоИиУуЭэ])", lambda m: ("Об" if m[1].isupper() else "об")+" "+m[2], text)
        return text[0].upper()+text[1:]

    async def generate_detailed(self, query, count, **kwargs):
        if count <= 0:
            return []
        context = dict(kwargs)
        context.setdefault("typo_options", TypoOptions())
        pattern = context.get("phrase_template")
        alternative = None
        if pattern is not None:
            form = context["source_form"]
            case = context.get("grammatical_case", "nomn")
            object_form, reliable = self.engine.inflect_phrase(form, case)
            metadata = {"source_object": context["obj_name"], "source_form": form,
                        "object_form": object_form, "template_id": context["template_id"],
                        "template": pattern, "grammatical_case": case, "method": "template",
                        "morphology_reliable": reliable, "seed": context.get("seed", 42), "operations": []}
            query = self._render(pattern, object_form, context.get("attributes", {}))
            base = QuestionVariant(query, int(GenerationMethod.SIMPLE), metadata)
            alternate = context.get("alternate_template")
            if context.get("word_order", False) and alternate:
                alternative = QuestionVariant(self._render(alternate, object_form, context.get("attributes", {})),
                    int(GenerationMethod.MORPHOLOGICAL), {**metadata, "template": alternate, "method": "word_order"})
        else:
            base = QuestionVariant(query, int(GenerationMethod.SIMPLE), {
                **context.get("generation_metadata", {}), "method": "template", "operations": []})
        context.update(generation_metadata=base.metadata, clean_variants=[base, *([alternative] if alternative else [])],
                       alternate_variant=alternative)
        return await self.strategies.generate_detailed(query, count, **context)
