import unittest

from app.services.generation.entity_matching import contains_entity, same_entity, question_issues
from app.services.generation.hybrid_generator import MultiStrategyGenerator
from app.services.llm_evaluator.generation_q import _normalize_variants
from app.services.pipeline.qa_dataset import build_qa_pairs
from app.services.validators.metadata_validator import RecognitionChecker
from tests import test_pipeline


class EntityTests(unittest.TestCase):
    def test_case_inflection_and_yo(self):
        self.assertTrue(same_entity("ОСИНЫ", "осина"))
        self.assertTrue(same_entity("берёза", "береза"))
        self.assertTrue(contains_entity("Расскажи о сибирской сосне", "сибирская сосна"))

    def test_substrings_and_species_are_not_equivalent(self):
        for actual, expected in [("косина", "осина"), ("сосна", "сосна сибирская"),
                                 ("сосна обыкновенная", "сосна сибирская"), ("осина", "")]:
            self.assertFalse(same_entity(actual, expected))
        self.assertFalse(contains_entity("Что такое косина?", "осина"))

    def test_generation_guards(self):
        self.assertEqual(question_issues("Расскажи об осине", "осина"), [])
        self.assertIn("expected_object_missing", question_issues("Расскажи о березе", "осина"))
        self.assertIn("expected_geo_missing", question_issues("Где осина?", "осина", "Култук"))
        self.assertIn("unresolved_placeholder", question_issues("Где <ОФФ>?", "осина"))

    def test_llm_invalid_payload_not_coerced_to_questions(self):
        for payload in ["вопрос", {"question": "вопрос"}, None, 12]:
            self.assertEqual(_normalize_variants(payload), [])
        self.assertEqual(_normalize_variants([None, 7, {"other": "x"}, {"question": 4},
                                              ["Вопрос", "type"], "Вопрос"]), ["Вопрос"])

    def test_dataset_deduplicates_media_and_preserves_expected_label(self):
        scenario = {
            "metadata": {"generatedQuestion": "Расскажи об осине", "expectedObject": "осина",
                         "fullBotResponse": {"slots": {"synonym": "береза"},
                                             "result": {"answer": "Ответ бота"}}},
            "checks": {"generation_integrity": {"status": "PASS"},
                       "slot_entity_match": {"status": "FAIL"}},
        }
        pairs = build_qa_pairs([{"objectName": "Осина", "categories": {
            "imageValidation": [scenario, scenario], "multiTurnValidation": [scenario]}}])
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["expected_object"], "осина")
        self.assertEqual(pairs[0]["predicted_object"], "береза")
        self.assertEqual(pairs[0]["recognition_status"], "FAIL")
        self.assertEqual(pairs[0]["review_status"], "pending")


class AsyncQualityTests(unittest.IsolatedAsyncioTestCase):
    async def test_malformed_slots_are_failure(self):
        for slots in [[], "осина", {"synonym": ["осина"]}]:
            checks = await RecognitionChecker().check({"slots": slots}, {"obj_name": "осина"})
            self.assertEqual(checks[0]["status"], "FAIL")

    async def test_zero_count(self):
        self.assertEqual(await MultiStrategyGenerator([]).generate("q", 0), [])


class BadGenerator:
    async def generate(self, query, count, **kwargs):
        return [("Расскажи о березе", 2), (query, 1)]


class QualityPipelineTests(unittest.IsolatedAsyncioTestCase):
    setUp = test_pipeline.PipelineTests.setUp
    _run = test_pipeline.PipelineTests._run

    async def test_bad_question_is_reported_but_not_sent_to_bot(self):
        self.pipeline.generator = BadGenerator()
        bot = test_pipeline.FakeBot()
        job, report = await self._run("quality", bot, ["Расскажи про <ОФФ>"])
        self.assertEqual(bot.queries, ["Расскажи про осина"])
        pairs = report["qaPairs"]
        self.assertEqual(len(pairs), 2)
        self.assertEqual(pairs[0]["review_status"], "rejected")
        self.assertEqual(pairs[1]["expected_object"], "осина")
        self.assertEqual(pairs[1]["review_status"], "pending")
        self.assertIsNone(pairs[1]["group_label"])
        self.assertTrue(pairs[1]["answer_present"])
