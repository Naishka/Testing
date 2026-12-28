import asyncio
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import UUID

import httpx
from pydantic import SecretStr

from app.core.config import settings
from app.services.generation.runtime_settings import load_generation_settings
from app.services.llm_evaluator.gigachat_client import GigaChatClient
from app.services.llm_evaluator.vision_service import VisionLL_Service


class ClientTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        key_patch = patch.object(settings, "GIGACHAT_CREDENTIALS", SecretStr("test-credentials"))
        key_patch.start()
        self.addCleanup(key_patch.stop)

    async def test_concurrent_requests_share_token_and_refresh_expired_milliseconds(self):
        calls = {"auth": 0, "chat": 0}
        def handle(request):
            if request.url.path.endswith("/oauth"):
                calls["auth"] += 1
                self.assertEqual(request.headers["Authorization"], "Basic test-credentials")
                self.assertEqual(UUID(request.headers["RqUID"]).version, 4)
                self.assertIn(b"scope=GIGACHAT_API_PERS", request.content)
                return httpx.Response(200, json={"access_token": f"token{calls['auth']}", "expires_at": (time.time() + 1800) * 1000})
            calls["chat"] += 1
            self.assertEqual(request.headers["Authorization"], f"Bearer token{calls['auth']}")
            self.assertEqual(json.loads(request.content)["model"], settings.GIGACHAT_MODEL)
            return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
        client = GigaChatClient(transport=httpx.MockTransport(handle))
        await asyncio.gather(*(client.complete([{"role": "user", "content": "test"}]) for _ in range(4)))
        self.assertEqual(calls, {"auth": 1, "chat": 4})
        client._expires_at = time.time() - 1
        await client.complete([])
        self.assertEqual(calls, {"auth": 2, "chat": 5})

    async def test_unauthorized_refreshes_once_and_does_not_retry_other_errors(self):
        calls = {"auth": 0, "chat": 0}
        def handle(request):
            if request.url.path.endswith("/oauth"):
                calls["auth"] += 1
                return httpx.Response(200, json={"access_token": str(calls["auth"]), "expires_at": time.time() + 1800})
            calls["chat"] += 1
            return httpx.Response(401, json={"error": "expired"})
        client = GigaChatClient(transport=httpx.MockTransport(handle))
        with self.assertRaises(httpx.HTTPStatusError):
            await client.complete([])
        self.assertEqual(calls, {"auth": 2, "chat": 2})

    async def test_429_retries_after_provider_delay(self):
        responses = iter([httpx.Response(429, headers={"Retry-After": "3"}),
                          httpx.Response(200, json={"choices": [{"message": {"content": "Ответ"}}]})])
        client = GigaChatClient(transport=httpx.MockTransport(lambda _: next(responses)))
        with patch.object(client, "_access_token", AsyncMock(return_value="token")):
            with patch("app.services.llm_evaluator.gigachat_client.asyncio.sleep", new_callable=AsyncMock) as sleep:
                self.assertEqual(await client.complete([]), "Ответ")
                sleep.assert_awaited_once_with(3)

    async def test_different_clients_share_one_queue(self):
        active = 0

        async def handle(request):
            nonlocal active
            active += 1
            self.assertEqual(active, 1)
            await asyncio.sleep(0.01)
            active -= 1
            return httpx.Response(200, json={"choices": [{"message": {"content": "Ответ"}}]})

        clients = [GigaChatClient(transport=httpx.MockTransport(handle)) for _ in range(3)]
        for client in clients:
            client._access_token = AsyncMock(return_value="token")
        self.assertEqual(await asyncio.gather(*(client.complete([]) for client in clients)), ["Ответ"] * 3)

    async def test_persistent_429_skips_evaluation_after_bounded_retries(self):
        from app.services.llm_evaluator.gigachat_eval import GigaChatService
        from app.services.validators.base import CheckBuilderMixin

        transport = httpx.MockTransport(lambda _: httpx.Response(429))
        client = GigaChatClient(transport=transport)
        with patch.object(client, "_access_token", AsyncMock(return_value="token")):
            with patch("app.services.llm_evaluator.gigachat_client.asyncio.sleep", new_callable=AsyncMock) as sleep:
                result = await GigaChatService(client).check_relevance("Что такое сосна?", "Хвойное дерево.")
                self.assertEqual([call.args[0] for call in sleep.await_args_list], [1, 2, 4])
        check = CheckBuilderMixin()._create_llm_check(result, "Смысл", "Ок", "Не соответствует")
        self.assertEqual(check["status"], "SKIPPED")
        self.assertIn("429", check["details"])

    async def test_image_upload_attachment_and_delete_even_on_chat_error(self):
        for fail in (False, True):
            paths = []
            def handle(request):
                paths.append(request.url.path)
                if request.url.path.endswith("/oauth"):
                    return httpx.Response(200, json={"access_token": "token", "expires_at": time.time() + 1800})
                if request.url.path.endswith("/files"):
                    self.assertIn(b'name="purpose"', request.content)
                    self.assertIn(b"general", request.content)
                    self.assertIn(b"image/jpeg", request.content)
                    return httpx.Response(200, json={"id": "uploaded-image"})
                if request.url.path.endswith("/delete"):
                    return httpx.Response(200, json={"deleted": True})
                data = json.loads(request.content)
                self.assertEqual(data["messages"][0]["attachments"], ["uploaded-image"])
                self.assertEqual(data["model"], settings.GIGACHAT_VISION_MODEL)
                return httpx.Response(500 if fail else 200, json={"choices": [{"message": {"content": '{"found": true}'}}]})
            client = GigaChatClient(transport=httpx.MockTransport(handle))
            if fail:
                with self.assertRaises(httpx.HTTPStatusError):
                    await client.analyze_image(b"jpeg", "Что на фото?")
            else:
                self.assertEqual(await client.analyze_image(b"jpeg", "Что на фото?"), '{"found": true}')
            self.assertTrue(paths[-1].endswith("/files/uploaded-image/delete"))

    async def test_vision_failure_does_not_confirm_object(self):
        client = AsyncMock()
        client.analyze_image.side_effect = RuntimeError("offline")
        vision = VisionLL_Service(client)
        with patch.object(vision, "_get_image_bytes", AsyncMock(return_value=b"jpeg")):
            result = await vision.verify_object_in_image("https://example.com/image.jpg", "осина")
        self.assertFalse(result["found"])
        self.assertIn("Ошибка", result["details"])


class MigrationTests(unittest.TestCase):
    def test_legacy_ollama_settings_use_gigachat_model(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(settings, "PATH_RESULTS_DIR", directory):
            Path(directory, "generation_settings.json").write_text(json.dumps({
                "question_method": "ollama", "model": "qwen3:8b", "typos_enabled": True,
            }), encoding="utf-8")
            config = load_generation_settings()
            self.assertEqual(config.question_method, "gigachat")
            self.assertEqual(config.model, settings.GIGACHAT_MODEL)
            self.assertTrue(config.typos_enabled)
