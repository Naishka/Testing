"""Юнит-тесты чистых функций: разбор ответов бота и LLM, детектор модальности, генераторы."""
import unittest

from app.core.constants import GenerationMethod, ValidatorType
from app.services.clients.bot_response import dig, extract_answer_text, parse_bot_response
from app.services.generation.base import IQuestionGenerator
from app.services.generation.hybrid_generator import MultiStrategyGenerator
from app.services.generation.strategies import SimpleGenerator, TyposGenerator
from app.services.llm_evaluator.json_utils import parse_llm_json
from app.services.pipeline.dynamic_pipeline import expand_template
from app.services.validators.modality_detector import ModalityDetector


class BotResponseTests(unittest.TestCase):
    def test_dig_handles_missing_and_null_levels(self):
        data = {"search": {"llm_answer": None, "debug": {"total_time": 1.5}}}
        self.assertEqual(dig(data, "search", "debug", "total_time"), 1.5)
        self.assertIsNone(dig(data, "search", "llm_answer", "content"))
        self.assertEqual(dig(data, "nope", "x", default=[]), [])

    def test_extract_answer_text(self):
        self.assertEqual(extract_answer_text({"result": {"answer": "Ответ"}}), "Ответ")
        self.assertEqual(extract_answer_text({"content": "Текст"}), "Текст")
        self.assertEqual(extract_answer_text({"result": None, "error": "Status 500"}), "")

    def test_parse_bot_response_variants(self):
        self.assertEqual(parse_bot_response('{"a": 1}'), {"a": 1})
        self.assertEqual(parse_bot_response("{'a': True, 'b': None}"), {"a": True, "b": None})
        self.assertEqual(parse_bot_response("просто текст"), {"content": "просто текст"})


class LlmJsonTests(unittest.TestCase):
    def test_markdown_wrapped_json(self):
        self.assertEqual(parse_llm_json('```json\n{"is_passed": true}\n```'), {"is_passed": True})

    def test_python_like_dict(self):
        self.assertEqual(parse_llm_json("Ответ: {'score': 8, 'is_passed': true}"), {"score": 8, "is_passed": True})

    def test_no_json_raises(self):
        with self.assertRaises(ValueError):
            parse_llm_json("модель ответила без JSON")


class ModalityDetectorTests(unittest.TestCase):
    def detect(self, bot_res, query="Расскажи про осину"):
        return ModalityDetector.detect(bot_res, query)

    def test_priority_of_signals(self):
        self.assertEqual(self.detect({}, "Что это? | А где растёт?")[1], ValidatorType.MULTITURN)
        self.assertEqual(self.detect({"slots": {"modality": "Изображение"}})[1], ValidatorType.IMAGE)
        self.assertEqual(self.detect({"static_map": "http://x/map.png"})[1], ValidatorType.MAP)
        self.assertEqual(self.detect({"result": {"images": ["http://x/a.jpg"]}})[1], ValidatorType.IMAGE)
        self.assertEqual(self.detect({}, "Где растёт осина?")[0], "mapValidation")
        self.assertEqual(self.detect({"slots": None, "result": None}), ("textValidation", 3))


class ExpandTemplateTests(unittest.TestCase):
    def test_plain_template_gets_object(self):
        queries = expand_template("Где произрастает", "Эдельвейс", [])
        self.assertEqual([q.text for q in queries], ["Где произрастает Эдельвейс"])
        self.assertEqual(expand_template("Где произрастает?", "Эдельвейс", [])[0].text,
                         "Где произрастает Эдельвейс?")

    def test_object_only(self):
        queries = expand_template("Что такое <ОФФ>?", "Осина", ["Култук"])
        self.assertEqual([q.text for q in queries], ["Что такое Осина?"])
        self.assertIsNone(queries[0].geo_name)

    def test_geo_expansion_and_skip_without_geo(self):
        queries = expand_template("Где <ОФФ> около <Геообъект>?", "Осина", ["Култук", "Листвянка"])
        self.assertEqual([q.geo_name for q in queries], ["Култук", "Листвянка"])
        self.assertEqual(expand_template("Где <ОФФ> около <Геообъект>?", "Осина", []), [])

    def test_multiturn_flag(self):
        self.assertTrue(expand_template("Что такое <ОФФ>? | Где растёт?", "Осина", [])[0].is_multiturn)


class _FixedGenerator(IQuestionGenerator):
    def __init__(self, variants, fail=False):
        self.variants, self.fail, self.requested = variants, fail, None

    async def generate(self, query, count, **kwargs):
        self.requested = count
        if self.fail:
            raise RuntimeError("сбой генератора")
        return [(v, int(GenerationMethod.LLM_QWEN)) for v in self.variants]


class GeneratorTests(unittest.IsolatedAsyncioTestCase):
    async def test_hybrid_splits_quota_dedups_and_keeps_original(self):
        llm = _FixedGenerator(["Вариант 1", "Вариант 1", "Вариант 2", "Вариант 3", "Вариант 4"])
        result = await MultiStrategyGenerator([SimpleGenerator(), llm]).generate("Исходный", count=5)
        self.assertEqual(llm.requested, 4)  # Simple вернул один: остальные четыре запрашиваются у LLM.
        self.assertEqual(result[0], ("Исходный", int(GenerationMethod.SIMPLE)))
        self.assertEqual(len(result), 5)
        self.assertEqual(len({text for text, _ in result}), 5)

    async def test_hybrid_survives_failing_generator(self):
        result = await MultiStrategyGenerator([_FixedGenerator([], fail=True)]).generate("Исходный", count=3)
        self.assertEqual(result, [("Исходный", int(GenerationMethod.SIMPLE))])

    async def test_typos_generator_returns_tuples(self):
        result = await TyposGenerator(error_rate=1.0).generate("Расскажи пожалуйста про лиственницу", count=2)
        self.assertTrue(all(isinstance(t, str) and m == GenerationMethod.MORPHOLOGICAL for t, m in result))


if __name__ == "__main__":
    unittest.main()
