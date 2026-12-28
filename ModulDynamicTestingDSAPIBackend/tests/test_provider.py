import unittest
from unittest.mock import AsyncMock, patch

from app.core.constants import GenerationMethod
from app.services.llm_evaluator import provider
from app.services.llm_evaluator.generation_q import GigaChatGenerator
from app.services.llm_evaluator.gigachat_eval import GigaChatService


class ProviderTests(unittest.TestCase):
    def test_text_and_generation_share_oauth_client(self):
        with patch.object(provider, "GigaChatClient") as client:
            evaluator, generator = provider.build_text_services()
        self.assertIsInstance(evaluator, GigaChatService)
        self.assertIsInstance(generator, GigaChatGenerator)
        self.assertIs(evaluator.client, generator.client)
        self.assertIs(evaluator.client, client.return_value)


class GigaChatServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_query_is_last_user_message_and_variants_are_deduplicated(self):
        client = AsyncMock()
        client.complete.return_value = '{"variants": ["Что представляет собой осина?", "Что представляет собой осина?", "Ещё вопрос?"]}'
        result = await GigaChatGenerator(client).generate("Что такое осина?", 1, allow_typos=False)
        messages = client.complete.call_args.args[0]
        self.assertEqual([m["role"] for m in messages], ["system", "user"])
        self.assertIn("Что такое осина?", messages[-1]["content"])
        self.assertNotIn("возможные опечатки", messages[0]["content"])
        self.assertEqual(result, [("Что представляет собой осина?", int(GenerationMethod.LLM_GIGACHAT))])

    async def test_generation_failure_is_explicit_simple_fallback(self):
        client = AsyncMock()
        client.complete.side_effect = RuntimeError("offline")
        generator = GigaChatGenerator(client)
        self.assertEqual(await generator.generate("Вопрос?", 3), [("Вопрос?", 1)])
        client.complete.reset_mock()
        self.assertEqual(await generator.generate("Вопрос?", 0), [])
        client.complete.assert_not_called()

    async def test_evaluation_invalid_json_and_transport_failure_do_not_pass(self):
        client = AsyncMock()
        service = GigaChatService(client)
        for reply in ("не JSON", ""):
            client.complete.return_value = reply
            self.assertFalse((await service.analyze_text("Проверь", "Ответ"))["is_passed"])
        client.complete.side_effect = RuntimeError("offline")
        self.assertFalse((await service.analyze_text("Проверь", "Ответ"))["is_passed"])

    async def test_evaluation_parses_verdict(self):
        client = AsyncMock()
        client.complete.return_value = '{"is_passed": true, "score": 9}'
        self.assertTrue((await GigaChatService(client).analyze_text("Проверь", "Ответ"))["is_passed"])


class NoLlmGenerationTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_llm_returns_original_without_network_call(self):
        client = AsyncMock()
        generator = GigaChatGenerator(client)
        self.assertEqual(await generator.generate("Что такое осина?", 3, allow_llm=False), [("Что такое осина?", 1)])
        client.complete.assert_not_called()


class NoLlmMetadataTests(unittest.IsolatedAsyncioTestCase):
    async def test_semantic_metadata_check_respects_no_llm(self):
        from app.services.llm_evaluator.gigachat_eval import SemanticsChecker
        llm = AsyncMock()
        checks = await SemanticsChecker(llm).check({}, {"mode": "no llm"})
        self.assertEqual(checks[0]["status"], "SKIPPED")
        llm.analyze_text.assert_not_called()
