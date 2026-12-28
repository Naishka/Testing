import json
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.v1.endpoints import pipeline_api
from app.api.v1.endpoints.models import StartTestingRequest
from app.core.config import settings
from app.models.dataset_model import DatasetRequest, DatasetTemplate
from app.models.question_preparation import PreparedQuestion, QuestionPreviewRequest
from app.models.testing_status import ACTIVE_JOBS, TaskInfo
from app.services.generation.question_preparation import prepare_questions
from app.services.generation.runtime_settings import GenerationSettings
from app.services.generation.strategies import SimpleGenerator
from app.services.pipeline.container import build_local_question_generator
from app.services.pipeline.dynamic_pipeline import IntegratedDynamicPipeline
from app.services.validators.general_metadata_val import MetadataValidator
from tests.test_pipeline import FakeBot, FakeFactory, FakeTemplates


def pipeline():
    return IntegratedDynamicPipeline(FakeFactory(), SimpleGenerator(), MetadataValidator([]), FakeTemplates(),
                                     local_generator=build_local_question_generator())


def question(**changes):
    return PreparedQuestion(**{**dict(id="q1", text="Покажи асину.", original_text="Покажи Осину.",
                            object="Осина", modality="image", template="Покажи {object}."), **changes})


class PreparationTests(unittest.IsolatedAsyncioTestCase):
    async def test_preview_uses_same_framework_and_never_creates_bot(self):
        pipe = pipeline()
        req = QuestionPreviewRequest(dataset=DatasetRequest(objects=["Осина"], typos_enabled=True))
        with patch.object(pipe.local_generator, "generate_detailed", wraps=pipe.local_generator.generate_detailed) as generate, patch.object(pipeline_api, "EcobotHttpClient") as bot:
            left = await prepare_questions(pipe, req)
            right = await prepare_questions(pipe, req)
        self.assertTrue(generate.called)
        self.assertEqual(left, right)
        self.assertEqual(len(left["questions"]), 24)
        self.assertEqual({q["object"] for q in left["questions"]}, {"Осина"})
        bot.assert_not_called()

    async def test_configured_preview_preserves_generation_settings(self):
        req = QuestionPreviewRequest(source="configured", variants_per_phrase=2, dataset=DatasetRequest(
            objects=["Осина"], word_order=False, templates=[DatasetTemplate(id="show", modality="image", text="Покажи {object}.", case="accs")]))
        config = GenerationSettings(question_method="gigachat", model="GigaChat-2")
        with patch("app.services.generation.question_preparation.ConfiguredGenerator") as cls:
            cls.return_value.generate = AsyncMock(return_value=[("Пожалуйста, покажи Осину.", 7)])
            result = await prepare_questions(pipeline(), req, config)
        cls.return_value.generate.assert_awaited_once()
        self.assertEqual(result["questions"][0]["method_id"], 7)
        self.assertEqual(result["questions"][0]["provenance"]["configured_generation"]["model"], "GigaChat-2")

    async def test_limit_checked_before_generation(self):
        pipe = Mock(generate_dataset=AsyncMock())
        req = QuestionPreviewRequest(source="configured", dataset=DatasetRequest(objects=[f"Растение {n}" for n in range(50)]))
        with self.assertRaisesRegex(ValueError, "1000"):
            await prepare_questions(pipe, req, GenerationSettings())
        pipe.generate_dataset.assert_not_called()

    async def test_reviewed_plan_sends_exact_edits_without_generator_or_semantic_guard(self):
        pipe, bot = pipeline(), FakeBot()
        pipe.generator = Mock(generate=AsyncMock(side_effect=AssertionError("must not regenerate")))
        pipe.semantic_guard = Mock(review=AsyncMock(side_effect=AssertionError("must not re-review")))
        rows = [question(), question(id="q2", text="Мне нужна фотография осины.", original_text="Как выглядит Осина?")]
        with tempfile.TemporaryDirectory() as temp, patch.object(settings, "PATH_RESULTS_DIR", temp):
            ACTIVE_JOBS["reviewed-plan-test"] = TaskInfo(session_id="reviewed-plan-test", status="pending")
            try:
                await pipe.process_dynamic_testing("reviewed-plan-test", "no llm", ["Осина"], bot, 1,
                    reviewed_questions=rows, validation_categories=["mapValidation"])
                job = ACTIVE_JOBS["reviewed-plan-test"]
                self.assertEqual(job.status.value, "completed")
                from pathlib import Path
                report = json.loads(Path(job.result_file).read_text(encoding="utf-8"))
            finally:
                ACTIVE_JOBS.pop("reviewed-plan-test", None)
        self.assertEqual(bot.queries, [q.text for q in rows])
        self.assertTrue(bot.closed)
        pipe.generator.generate.assert_not_called()
        pipe.semantic_guard.review.assert_not_called()
        scenarios = [s for c in report["results"][0]["categories"].values() for s in c]
        self.assertTrue(all(s["metadata"]["reviewedByUser"] for s in scenarios))
        self.assertEqual(scenarios[0]["metadata"]["originalQuestion"], "Покажи Осину.")
        self.assertTrue(scenarios[0]["metadata"]["humanEdited"])
        self.assertEqual(scenarios[0]["metadata"]["expectedModality"], "image")
        self.assertEqual(report["summary"]["passed"], 0)


class PreparationApiTests(unittest.TestCase):
    def test_reviewed_plan_rejects_empty_unknown_duplicate_and_unexpanded_questions(self):
        base = dict(user_id=1, assistant_name="test", assistant_code_name="test", objects=["Осина"])
        for rows in ([], [question(object="Сосна")], [question(), question()]):
            with self.assertRaises(ValidationError):
                StartTestingRequest(**base, reviewed_questions=rows)
        for text in (" ", "Покажи {object}.", "Первый | второй", "Строка\nвторая"):
            with self.assertRaises(ValidationError):
                question(text=text)

    def test_preview_http_does_not_create_execution_session(self):
        app = FastAPI()
        app.state.pipeline = pipeline()
        app.include_router(pipeline_api.router)
        with patch.object(pipeline_api, "ExecutionRepository") as repo, TestClient(app) as client:
            response = client.post("/questions/preview", json={"dataset": {"objects": ["Осина"]}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["questions"]), 12)
        repo.assert_not_called()

    def test_start_reviewed_plan_skips_model_availability_and_saves_plan_without_token(self):
        app = FastAPI()
        app.state.pipeline = Mock(process_dynamic_testing=AsyncMock())
        app.include_router(pipeline_api.router)
        config = GenerationSettings(question_method="gigachat", model="GigaChat-2")
        with (
            patch.object(pipeline_api.launch_repo, "claim_attempt", new_callable=AsyncMock, return_value=True),
            patch.object(pipeline_api, "load_generation_settings", return_value=config),
            patch.object(pipeline_api, "models_for", new_callable=AsyncMock) as models,
            patch.object(pipeline_api, "ExecutionRepository") as repo,
            patch.object(pipeline_api, "EcobotHttpClient"),
            TestClient(app) as client,
        ):
            repo.return_value.init_session = AsyncMock(return_value=(1, 1))
            response = client.post("/start", json={
                "user_id": 1, "assistant_name": "test", "assistant_code_name": "test", "mode": "no llm",
                "objects": ["Осина"], "api_token": "private-test-token", "reviewed_questions": [question().model_dump()]})
            self.assertEqual(response.status_code, 200)
            ACTIVE_JOBS.pop(response.json()["session_id"], None)
            snapshot = repo.return_value.init_session.call_args.kwargs["request_snapshot"]
            self.assertNotIn("api_token", snapshot)
            self.assertEqual(snapshot["reviewed_questions"][0]["text"], "Покажи асину.")
            models.assert_not_called()
            self.assertEqual(app.state.pipeline.process_dynamic_testing.call_args.kwargs["reviewed_questions"][0].text, "Покажи асину.")
