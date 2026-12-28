import asyncio
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.v1.api import api_router
from app.core.config import settings
from app.core.constants import GenerationMethod
from app.services.generation.configured_generator import ConfiguredGenerator
from app.services.generation.runtime_settings import GenerationSettings, load_generation_settings, save_generation_settings


class StubGenerator:
    async def generate(self, query, count, **kwargs):
        return [(query, int(GenerationMethod.SIMPLE))]


class GenerationSettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = patch.object(settings, "PATH_RESULTS_DIR", self.tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        app = FastAPI()
        app.include_router(api_router, prefix="/api/v1")
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.url = "/api/v1/pipeline_testing/generation_settings"

    def test_default_persistence(self):
        initial = self.client.get(self.url).json()
        self.assertEqual(initial["question_method"], "existing")
        initial.update(typos_enabled=True, typo_method="adaptive", typo_probability=1, typo_count=2)
        response = self.client.put(self.url, json=initial)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(load_generation_settings().model_dump(), initial)
        self.assertEqual(self.client.get(self.url).json(), initial)

    def test_invalid_and_unavailable_model(self):
        value = GenerationSettings().model_dump()
        value.update(question_method="gigachat", model="missing")
        with patch("app.api.v1.endpoints.generation_settings_api.models_for", side_effect=__import__("fastapi").HTTPException(503, "offline")):
            response = self.client.put(self.url, json=value)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(load_generation_settings().question_method, "existing")
        value.update(server_url="http://example.com")
        self.assertEqual(self.client.put(self.url, json=value).status_code, 422)
        for bad in ["http://localhost:11434/api", "https://localhost:11434", "http://user:pass@localhost:11434"]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                GenerationSettings(server_url=bad)

    def test_model_discovery_and_selection(self):
        async def fake_models(provider, server_url):
            self.assertEqual((provider, server_url), ("gigachat", "http://localhost:11434"))
            return ["GigaChat-2", "GigaChat-2-Pro"]

        with patch("app.api.v1.endpoints.generation_settings_api.models_for", side_effect=fake_models):
            response = self.client.get(self.url + "/models",
                                       params={"provider": "gigachat", "server_url": "http://localhost:11434"})
            self.assertEqual(response.json()["models"], ["GigaChat-2", "GigaChat-2-Pro"])
            config = GenerationSettings(question_method="gigachat", model="GigaChat-2")
            self.assertEqual(self.client.put(self.url, json=config.model_dump()).status_code, 200)
            self.assertEqual(load_generation_settings().model, "GigaChat-2")
            rejected = config.model_copy(update={"model": "other"})
            self.assertEqual(self.client.put(self.url, json=rejected.model_dump()).status_code, 422)

    def test_disabled_typos_and_question_generator_independence(self):
        async def check():
            plain = ConfiguredGenerator(StubGenerator(), GenerationSettings())
            self.assertEqual(await plain.generate("Расскажи про Осину", 3, obj_name="Осину"),
                             [("Расскажи про Осину", int(GenerationMethod.SIMPLE))])
            config = GenerationSettings(typos_enabled=True, typo_probability=1, typo_count=1)
            with_typos = ConfiguredGenerator(StubGenerator(), config)
            result = await with_typos.generate("Расскажи подробнее про Осину", 3, obj_name="Осину")
            self.assertNotEqual(result[0][0], "Расскажи подробнее про Осину")
            self.assertIn("Осину", result[0][0])
            self.assertEqual(result[0][1], int(GenerationMethod.SIMPLE))
            unavailable = ConfiguredGenerator(StubGenerator(), GenerationSettings(question_method="gigachat", model="missing"))
            with patch("app.services.generation.configured_generator.GigaChatClient", side_effect=RuntimeError("offline")):
                with self.assertRaisesRegex(RuntimeError, "недоступен"):
                    await unavailable.generate("Расскажи про Осину", 3)

        asyncio.run(check())


if __name__ == "__main__":
    unittest.main()
