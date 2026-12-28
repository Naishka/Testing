"""Юнит-тесты проверок метаданных, текстовых эвристик и формирования отчётов."""
import json
import os
import tempfile
import unittest

from app.services.pipeline.report_writer import build_excel_rows, calculate_stats, save_reports
from app.services.text_validation.checkers import TextChecker
from app.services.validators.metadata_validator import (
    MultimediaSyncChecker, PerformanceChecker, RecognitionChecker, RetrievalChecker,
)


def _status(checks, check_id):
    return next(c["status"] for c in checks if c["id"] == check_id)


class MetadataCheckerTests(unittest.IsolatedAsyncioTestCase):
    async def test_recognition_empty_synonym_is_failure(self):
        checks = await RecognitionChecker().check({"slots": {"synonym": None}}, {"obj_name": "Осина", "query": ""})
        self.assertEqual(_status(checks, "slot_entity_match"), "FAIL")

    async def test_recognition_match_and_modality(self):
        checks = await RecognitionChecker().check(
            {"slots": {"synonym": "осина обыкновенная", "modality": "Текст"}},
            {"obj_name": "Осина", "object_aliases": ["осина обыкновенная"], "query": "покажи фото осины"},
        )
        self.assertEqual(_status(checks, "slot_entity_match"), "PASS")
        self.assertEqual(_status(checks, "modality_recognition"), "FAIL")

    async def test_retrieval_with_null_blocks(self):
        checks = await RetrievalChecker().check({"search": {"llm_answer": None, "resources": None}}, {})
        self.assertEqual(_status(checks, "retrieval_grounding"), "PASS")
        self.assertEqual(_status(checks, "db_object_linking"), "FAIL")

    async def test_sync_detects_unregistered_ids(self):
        bot_res = {"search": {"resources": [{"id": 1}]}, "result": {"objects": [{"id": 1}, {"id": 2}]}}
        self.assertEqual(_status(await MultimediaSyncChecker().check(bot_res, {}), "resource_id_sync"), "FAIL")

    async def test_performance_without_time_is_skipped(self):
        self.assertEqual((await PerformanceChecker().check({}, {}))[0]["status"], "SKIPPED")
        slow = {"search": {"debug": {"total_time": 3.2}}}
        self.assertEqual((await PerformanceChecker().check(slow, {}))[0]["status"], "WARNING")


class TextCheckerTests(unittest.TestCase):
    def test_unbalanced_markup_detected(self):
        self.assertFalse(TextChecker.check_encoding_and_markup("Ответ <b>жирный текст")["is_passed"])
        self.assertTrue(TextChecker.check_encoding_and_markup("Ответ <b>жирный</b> текст")["is_passed"])

    def test_empty_text(self):
        self.assertFalse(TextChecker.check_not_empty("   ")["is_passed"])
        self.assertFalse(TextChecker.check_language("", "ru")["is_passed"])


def _scenario(status, value="ok"):
    return {
        "metadata": {"template": "t", "generatedQuestion": "q", "botResponse": {"answer": "a"}, "fullBotResponse": {}},
        "checks": {"c1": {"status": status, "displayName": "Проверка", "value": value, "details": None},
                   "c2": {"status": "INFO", "displayName": "Инфо", "value": {"x": 1}, "details": None}},
    }


RESULTS = [{
    "objectName": "Осина",
    "categories": {
        "textValidation": [_scenario("PASS")],
        "multiTurnValidation": [_scenario("FAIL")],
        "imageValidation": [],
    },
}]


class ReportWriterTests(unittest.TestCase):
    def test_stats_count_only_decisive_statuses(self):
        stats = calculate_stats(RESULTS)
        self.assertEqual((stats.totalTests, stats.passed, stats.failed, stats.successRate), (4, 1, 1, 50.0))

    def test_excel_rows_include_multiturn_and_serialize_dicts(self):
        sheets = build_excel_rows(RESULTS)
        self.assertEqual(set(sheets), {"textValidation", "multiTurnValidation"})
        row = sheets["textValidation"][0]
        self.assertEqual(json.loads(row["Ответ бота"]), {"answer": "a"})
        self.assertEqual(json.loads(row["Инфо"]), {"x": 1})

    def test_save_reports_writes_json_and_excel(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = save_reports(tmp, "sid", "no llm", RESULTS, error="частичный")
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["error"], "частичный")
            self.assertTrue(os.path.exists(os.path.join(tmp, "report_sid.xlsx")))


if __name__ == "__main__":
    unittest.main()
