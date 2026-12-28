import unittest
from unittest.mock import AsyncMock
from app.services.generation.semantic_guard import SemanticGuard
from tests import test_pipeline


class SemanticTests(unittest.IsolatedAsyncioTestCase):
    async def test_pass_fail_uncertain(self):
        llm = AsyncMock()
        llm.analyze_text.return_value = {"reviews": [
            {"id": i, "verdict": v, "reason": "Объяснение"}
            for i, v in enumerate(["pass", "fail", "uncertain"])]}
        results = await SemanticGuard(llm).review("original", ["a", "b", "c"])
        self.assertEqual([r["status"] for r in results], ["PASS", "FAIL", "WARNING"])

    async def test_bad_payloads_never_pass(self):
        for data in [None, {}, {"error": "timeout"}, {"reviews": []},
                     {"reviews": [{"id": 0, "verdict": "pass", "reason": "ok"}]*2},
                     {"reviews": [{"id": True, "verdict": "pass", "reason": "ok"}]},
                     {"reviews": [{"id": 0, "verdict": True, "reason": "ok"}]}]:
            llm = AsyncMock()
            llm.analyze_text.return_value = data
            result = await SemanticGuard(llm).review("original", ["variant"])
            self.assertEqual(result[0]["status"], "SKIPPED")

    async def test_disabled_and_exception(self):
        llm = AsyncMock()
        result = await SemanticGuard(llm).review("original", ["original", "variant"], enabled=False)
        self.assertEqual([r["status"] for r in result], ["PASS", "SKIPPED"])
        llm.analyze_text.assert_not_called()
        llm.analyze_text.side_effect = RuntimeError("offline")
        self.assertEqual((await SemanticGuard(llm).review("a", ["b"]))[0]["status"], "SKIPPED")


class ChangedMeaningGenerator:
    async def generate(self, query, count, **kwargs):
        return [("Какой должна быть осина?", 5)]


class GuardPipelineTests(unittest.IsolatedAsyncioTestCase):
    setUp = test_pipeline.PipelineTests.setUp
    _run = test_pipeline.PipelineTests._run

    async def test_unreviewed_variant_not_sent(self):
        self.pipeline.generator = ChangedMeaningGenerator()
        bot = test_pipeline.FakeBot()
        _, report = await self._run("unchecked", bot, ["Что такое <ОФФ>?"])
        self.assertEqual(bot.queries, [])
        pair = report["qaPairs"][0]
        self.assertEqual(pair["semantic_status"], "SKIPPED")
        self.assertFalse(pair["training_ready"])

    async def test_failed_variant_not_sent_and_exported_as_rejected(self):
        self.pipeline.generator = ChangedMeaningGenerator()
        guard = AsyncMock()
        guard.review.return_value = [{"status": "FAIL", "displayName": "Смысл",
                                      "value": "Изменено намерение"}]
        self.pipeline.semantic_guard = guard
        bot = test_pipeline.FakeBot()
        _, report = await self._run("rejected", bot, ["Что такое <ОФФ>?"])
        self.assertEqual(bot.queries, [])
        self.assertEqual(report["qaPairs"][0]["review_status"], "rejected")
