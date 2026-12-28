import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import dataset_api, pipeline_api
from app.models.testing_status import TaskInfo, TaskStatus
from scripts.fetch_uim_pairs import confirmed_classes, fetch_pairs


class UimExportTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(dataset_api.router, prefix="/datasets")
        app.include_router(pipeline_api.router)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.repo = AsyncMock()
        app.dependency_overrides[dataset_api.repository] = lambda: self.repo
        self.run_id = uuid4()
        self.dataset_url = f"/datasets/runs/{self.run_id}/uim"
        self.session_url = f"/result/{self.run_id}/uim"

    def test_both_dataset_routes_stream_every_pair(self):
        self.repo.get.return_value = {"status": "completed"}
        row = {
            "input": "Покажи эдельвейс летом",
            "expected": {"object": "Эдельвейс", "modality": "image",
                         "attributes": {"Сезон": "лето"}},
            "provenance": {"template_id": "show", "template": "Покажи {object}{attributes}."},
        }

        async def sample_batches(run_id):
            self.assertEqual(run_id, self.run_id)
            for batch_start in (0, 512):
                yield [{**row, "sample_id": str(i)} for i in range(batch_start, min(batch_start + 512, 520))]

        self.repo.sample_batches = sample_batches
        response = self.client.get(self.dataset_url)
        download = self.client.get(f"{self.dataset_url}/download")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(download.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/json")
        self.assertNotIn("content-disposition", response.headers)
        self.assertIn(f'uim_pairs_{self.run_id}.json', download.headers["content-disposition"])
        document = response.json()
        self.assertEqual(document, download.json())
        self.assertEqual(set(document), {"format_version", "source", "items"})
        self.assertEqual(document["format_version"], "uim-mva/1")
        self.assertEqual(document["source"]["id"], str(self.run_id))
        self.assertEqual([item["id"] for item in document["items"]], [str(i) for i in range(520)])
        item = document["items"][0]
        self.assertEqual(item["expected"]["search_parameters"], {
            "modality_type": "Изображение",
            "object": {"name_synonyms": {"ru": ["Эдельвейс"]}, "properties": None},
            "resource": {"features": {"Сезон": "лето"}},
        })
        self.assertEqual(item["generation_template"]["id"], "show")
        self.assertIsNone(item["observed"])
        self.repo.samples.assert_not_called()

    def test_dataset_unavailable(self):
        self.repo.get.return_value = None
        self.assertEqual(self.client.get(self.dataset_url).status_code, 404)
        self.repo.get.return_value = {"status": "running"}
        self.assertEqual(self.client.get(self.dataset_url).status_code, 409)
        self.repo.sample_batches.assert_not_called()

    def test_legacy_report_and_missing_class(self):
        # Старый отчёт без qaPairs. Дубли медиа объединяются общим итератором QA.
        entry = {"metadata": {
            "generatedQuestion": "Расскажи про байкальскую нерпу",
            "fullBotResponse": {"slots": {"synonym": "нерпа", "template": "О1"},
                                "result": {"answer": "Байкальская нерпа обитает в Байкале."}},
            "template": "Расскажи про <ОФФ>",
        }, "checks": {}}
        report = {"sessionId": str(self.run_id), "results": [{
            "objectName": "Байкальская нерпа",
            "categories": {"textValidation": [entry], "imageValidation": [entry]},
        }]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            job = TaskInfo(session_id=str(self.run_id), status=TaskStatus.FAILED, result_file=str(path))
            with patch.dict(pipeline_api.ACTIVE_JOBS, {str(self.run_id): job}):
                response = self.client.get(self.session_url)
                self.assertEqual(response.status_code, 200)
                document = response.json()
                self.assertEqual(document["source"]["status"], "failed")
                item, = document["items"]
                self.assertIsNone(item["expected"]["class_template"])
                self.assertIsNone(item["expected"]["search_parameters"]["modality_type"])
                self.assertEqual(item["observed"]["class_template"], "О1")
                self.assertEqual(item["observed"]["answer_text"], "Байкальская нерпа обитает в Байкале.")
        self.assertEqual(self.client.get(self.session_url).status_code, 404)


    def test_session_returns_all_pairs(self):
        report = {"sessionId": str(self.run_id), "qaPairs": [
            {"question": f"Вопрос {index}", "expected_object": "Эдельвейс"} for index in range(250)
        ]}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            job = TaskInfo(session_id=str(self.run_id), status=TaskStatus.COMPLETED, result_file=str(path))
            with patch.dict(pipeline_api.ACTIVE_JOBS, {str(self.run_id): job}):
                response = self.client.get(self.session_url)
        self.assertEqual(response.status_code, 200)
        document = response.json()
        self.assertEqual(set(document), {"format_version", "source", "items"})
        self.assertEqual(len(document["items"]), 250)
        self.assertEqual(document["items"][-1]["question"], "Вопрос 249")


class ClassifierExportTests(unittest.TestCase):
    def test_fetch_uses_one_request_without_pagination(self):
        run_id = uuid4()
        document = {"format_version": "uim-mva/1", "source": {"kind": "dataset", "id": str(run_id)},
                    "items": [{"id": index} for index in range(250)]}
        with patch("scripts.fetch_uim_pairs.urlopen") as urlopen:
            response = Mock()
            response.read.return_value = json.dumps(document).encode()
            urlopen.return_value.__enter__.return_value = response
            self.assertEqual(fetch_pairs("http://localhost:3000", "dataset", run_id), document)
            urlopen.assert_called_once()
            self.assertEqual(urlopen.call_args.args[0].full_url,
                             f"http://localhost:3000/api/v1/pipeline_testing/datasets/runs/{run_id}/uim")

    def test_only_confirmed_classes_are_exported(self):
        rows = [
            {"question": "Покажи нерпу", "observed": {"class_template": "О1"}},
            {"question": "Расскажи о нерпе", "observed": {"class_template": "О3"}},
            {"question": "  РАССКАЖИ о нерпе  "},
            {"question": "Где нерпа", "review_status": "rejected"},
        ]
        references = [{"text": "расскажи о нерпе", "class": "О1"},
                      {"text": "Где нерпа", "class": "О5"}]
        self.assertEqual(confirmed_classes(references, rows),
                         [{"text": "Расскажи о нерпе", "class": "О1"}])

    def test_conflicting_confirmation_is_an_error(self):
        with self.assertRaises(ValueError):
            confirmed_classes([{"text": "Нерпа", "class": "О1"},
                               {"text": " нерпа ", "class": "О3"}], [])
