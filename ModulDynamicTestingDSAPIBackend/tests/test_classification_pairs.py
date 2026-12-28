import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import dataset_api, pipeline_api
from app.api.v1.endpoints.models import StartTestingRequest
from app.core.config import settings
from app.models.dataset_model import ClassificationDatasetRequest
from app.models.question_preparation import PreparedQuestion
from app.models.testing_status import ACTIVE_JOBS, TaskInfo
from app.services.generation.classification_pairs import FRAMES, generate_classification_pairs
from app.services.pipeline.uim_export import session_pairs
from tests.test_pipeline import FakeBot
from tests.test_question_preparation import pipeline


class ClassificationPairTests(unittest.TestCase):
    def test_all_frames_produce_unique_questions_with_their_own_slots(self):
        request = ClassificationDatasetRequest(mode="classification", classification_classes=list(FRAMES))
        samples, summary = generate_classification_pairs(request)
        self.assertEqual(len(summary["by_class"]), 22)
        self.assertEqual(summary["by_class"], dict.fromkeys(FRAMES, 6))
        self.assertEqual(len(samples), request.upper_bound())
        self.assertEqual(len({row["input"] for row in samples}), len(samples))
        self.assertEqual(samples, generate_classification_pairs(request)[0])
        for row in samples:
            expected = row["expected"]
            frame = FRAMES[expected["class_template"]]
            slots = expected["classification_slots"]
            self.assertEqual(set(slots), set(frame["slots"]))
            self.assertTrue(all(slots[name] == value for name, value in frame["fixed"].items()))
            self.assertEqual(expected["object"], slots.get("OBJECT_NAME"))
            self.assertFalse(row["training_ready"])
        self.assertTrue(all(row["expected"]["modality"] is None for row in samples
                            if row["expected"]["class_template"] == "О12"))

    def test_dataset_generation_persists_and_exports_labeled_pairs(self):
        app = FastAPI()
        app.state.pipeline = pipeline()
        app.include_router(dataset_api.router)
        repo = AsyncMock()
        repo.actions.return_value = [{
            "id": "describe", "modality": "text", "case": "loct",
            "forms": ["Опиши"], "preposition": "", "punctuation": ".",
        }]
        repo.get.return_value = {"status": "completed"}
        app.dependency_overrides[dataset_api.repository] = lambda: repo
        payload = {"mode": "classification", "classification_classes": ["О3", "Г7"]}

        async def sample_batches(run_id):
            self.assertEqual(str(run_id), repo.store_samples.await_args.args[0])
            yield repo.store_samples.await_args.args[1]

        repo.sample_batches = sample_batches
        with tempfile.TemporaryDirectory() as folder, patch.object(settings, "PATH_RESULTS_DIR", folder), TestClient(app) as client:
            catalog = client.get("/catalog").json()
            self.assertEqual(len(catalog["classification_classes"]), 22)
            self.assertEqual(catalog["actions"], repo.actions.return_value)
            self.assertEqual(client.post("/estimate", json=payload).json(), {"upper_bound": 12, "classes": 2})
            self.assertEqual(client.post("/estimate", json={**payload, "classification_classes": ["UNKNOWN"]}).status_code, 422)
            response = client.post("/start", json=payload)
            self.assertEqual(response.status_code, 202)
            run_id = response.json()["id"]
            export = client.get(f"/runs/{run_id}/uim")
            self.assertEqual(export.status_code, 200)
            rows = export.json()["items"]
            path = Path(folder) / "labeled_datasets" / run_id / "dataset.csv"
            with path.open(encoding="utf-8-sig", newline="") as stream:
                self.assertEqual({row["class_template"] for row in csv.DictReader(stream)}, {"О3", "Г7"})
        self.assertEqual(len(rows), 12)
        self.assertTrue(all(row["observed"] is None for row in rows))
        image = next(row for row in rows if row["expected"]["class_template"] == "О3")
        self.assertEqual(image["expected"]["search_parameters"]["resource"]["features"], {"Сезон": "зима"})
        self.assertTrue(image["generation_template"]["id"].startswith("О3-"))
        place = next(row for row in rows if row["expected"]["class_template"] == "Г7")
        self.assertIsNone(place["expected"]["search_parameters"]["object"])
        self.assertEqual(place["expected"]["classification_slots"]["LOCATION"], "Листвянка")


class ClassificationTestingTests(unittest.IsolatedAsyncioTestCase):
    async def test_prepared_objectless_question_preserves_actual_and_expected_classes(self):
        pipe = pipeline()
        pipe.execution_repo = AsyncMock()
        app = FastAPI()
        app.state.pipeline = pipe
        app.include_router(pipeline_api.router)
        payload = {"dataset": {"mode": "classification", "classification_classes": ["Г7"]}}
        with TestClient(app) as client:
            response = client.post("/questions/preview", json=payload)
        self.assertEqual(response.status_code, 200)
        preview = response.json()
        self.assertEqual(len(preview["questions"]), 6)
        question = PreparedQuestion.model_validate({key: value for key, value in preview["questions"][0].items()
                                                     if key != "issues"})
        request = StartTestingRequest(user_id=1, assistant_name="Тест", objects=[], reviewed_questions=[question],
                                      question_preparation=preview["preparation"])
        bot = FakeBot()
        bot.send_query = AsyncMock(return_value={"slots": {"template": "Г4"}, "result": {"answer": "Байкальский музей."}})
        session_id = "classification-objectless"
        ACTIVE_JOBS[session_id] = TaskInfo(session_id=session_id, status="pending")
        try:
            with tempfile.TemporaryDirectory() as folder, patch.object(settings, "PATH_RESULTS_DIR", folder):
                await pipe.process_dynamic_testing(session_id, "no llm", request.objects, bot, 1,
                                                  reviewed_questions=request.reviewed_questions,
                                                  validation_categories=["mapValidation"])
                job = ACTIVE_JOBS[session_id]
                self.assertEqual(job.status.value, "completed")
                report = json.loads(Path(job.result_file).read_text(encoding="utf-8"))
        finally:
            ACTIVE_JOBS.pop(session_id, None)
        bot.send_query.assert_awaited_once_with(question.text)
        self.assertIsNone(pipe.execution_repo.save_test_result.await_args.kwargs["object_name"])
        pair, = session_pairs(report)
        self.assertEqual(pair["question"], question.text)
        self.assertEqual(pair["expected"]["class_template"], "Г7")
        self.assertEqual(pair["expected"]["classification_slots"]["LOCATION"], "Листвянка")
        self.assertIsNone(pair["expected"]["search_parameters"]["object"])
        self.assertEqual(pair["observed"]["class_template"], "Г4")
        self.assertEqual(pair["observed"]["answer_text"], "Байкальский музей.")
