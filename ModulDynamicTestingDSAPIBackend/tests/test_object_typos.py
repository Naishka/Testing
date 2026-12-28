"""Алгоритм, контракты HTTP, экспорт, восстановление и неблокирующий запуск."""

import asyncio
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.v1.api import api_router
from app.core.config import settings
from app.models.testing_status import ACTIVE_JOBS, TaskInfo, TaskStatus
from app.models.typo_model import StartTyposRequest
from app.services.files_repositories.typo_repo import DATASET_FILES, TypoRepository
from app.services.generation.object_typos import (
    build_dataset,
    identity,
    prepare_labels,
    reference_forms,
    validate,
)
from app.services.pipeline.session_manager import restore_sessions_from_disk
from app.services.pipeline.typo_service import create_job, run_generation

PREFIX = "/api/v1/pipeline_testing/object_typos"
NAMES = [
    "Осина",
    "Сосна сибирская",
    "Берёза повислая, Берёза бородавчатая",
    "Береза повислая",
]


class AlgorithmTests(unittest.TestCase):
    def test_reproducibility_synonyms_and_quality(self):
        entries = prepare_labels(NAMES)
        self.assertEqual(len(entries), 3)
        selected, report = build_dataset(entries, 42)
        self.assertEqual((selected, report), build_dataset(entries, 42))
        self.assertNotEqual(selected, build_dataset(entries, 43)[0])
        self.assertEqual(report["merged_source_labels"], 1)
        self.assertGreater(report["counts_by_error_count"]["2"], 0)
        validate(entries, selected)
        correct = {identity(form) for entry in entries for form in entry["forms"]}
        variants = [
            identity(v.value) for rows in selected.values() for v in rows.values()
        ]
        self.assertFalse(correct.intersection(variants))
        self.assertEqual(len(variants), len(set(variants)))

    def test_short_names_report_shortfall_without_fake_errors(self):
        _, report = build_dataset(prepare_labels(["Я", "Ёж"]))
        self.assertEqual(report["variants"], 0)
        self.assertEqual(len(report["shortfalls"]), 2)

    def test_parentheses_and_abbreviations(self):
        self.assertEqual(reference_forms("Осина ()"), ["Осина"])
        self.assertEqual(reference_forms("(Осина)"), ["Осина"])
        self.assertEqual(
            reference_forms("Сосна сибирская, С. кедровая"),
            ["Сосна сибирская", "Сосна кедровая"],
        )
        for value in ["()", ",,,", "123"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                prepare_labels([value])

    def test_progress_and_cancellation_by_callback(self):
        progress = []
        build_dataset(
            prepare_labels(NAMES),
            on_progress=lambda done, total: progress.append((done, total)),
        )
        self.assertEqual(progress[-1][0], progress[-1][1])
        self.assertEqual(progress, sorted(progress))
        with self.assertRaises(TimeoutError):
            build_dataset(
                prepare_labels(NAMES),
                on_progress=lambda *_: (_ for _ in ()).throw(TimeoutError()),
            )

    def test_request_rejects_unbounded_and_invalid_input(self):
        for data in [
            {"objects": []},
            {"objects": [" "]},
            {"objects": [123]},
            {"objects": ["a" * 161]},
            {"objects": ["осина"] * 1501},
            {"objects": ["осина\nсосна"]},
            {"objects": ["слово " * 13]},
            {"objects": ["осина"], "seed": True},
            {"objects": ["осина"], "seed": -1},
            {"objects": ["осина"], "seed": 1.2},
            {"objects": ["осина"], "output_dir": "C:/"},
        ]:
            with self.subTest(data=str(data)[:90]), self.assertRaises(ValidationError):
                StartTyposRequest.model_validate(data)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = patch.object(settings, "PATH_RESULTS_DIR", self.tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.saved = dict(ACTIVE_JOBS)
        ACTIVE_JOBS.clear()
        self.addCleanup(self.restore_registry)
        self.app = FastAPI()
        self.app.include_router(api_router, prefix="/api/v1")
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def restore_registry(self):
        ACTIVE_JOBS.clear()
        ACTIVE_JOBS.update(self.saved)

    def start(self):
        response = self.client.post(
            PREFIX + "/start", json={"objects": NAMES, "seed": 42}
        )
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()["status"], "pending")
        self.assertNotIn("result_file", response.json())
        return response.json()["session_id"]

    def test_full_api_and_all_five_export_formats(self):
        session_id = self.start()
        status = self.client.get(
            f"{PREFIX}/status/{session_id}"
        ).json()
        self.assertEqual((status["status"], status["progress"]), ("completed", 100))
        result = self.client.get(
            f"{PREFIX}/result/{session_id}"
        ).json()
        self.assertGreater(result["report"]["variants"], 0)
        self.assertLessEqual(len(result["preview"]), 200)
        archive = self.client.get(
            f"{PREFIX}/download/{session_id}/dataset.zip"
        )
        self.assertEqual(archive.status_code, 200)
        with ZipFile(io.BytesIO(archive.content)) as zip_file:
            self.assertEqual(set(zip_file.namelist()), set(DATASET_FILES))
            exported = {name: ([json.loads(line) for line in zip_file.read(name).splitlines()] if name.endswith(".jsonl") else json.loads(zip_file.read(name))) for name in DATASET_FILES}
        self.assertEqual(
            len(exported["training_pairs.json"]), result["report"]["variants"]
        )
        self.assertEqual(exported["generation_report.json"], result["report"])
        self.assertEqual(result["preview"], exported["training_pairs.json"][:200])
        for filename in DATASET_FILES:
            response = self.client.get(
                f"{PREFIX}/download/{session_id}/{filename}"
            )
            decoded = [json.loads(line) for line in response.content.splitlines()] if filename.endswith(".jsonl") else response.json()
            self.assertEqual(decoded, exported[filename])
        synonyms = [
            p
            for p in exported["training_pairs.json"]
            if p["source_form"] == "Берёза бородавчатая"
        ]
        self.assertTrue(synonyms)
        self.assertTrue(all(p["target"] == "Берёза повислая" for p in synonyms))
        history = self.client.get(PREFIX + "/sessions").json()
        self.assertEqual(history[0]["session_id"], session_id)
        self.assertNotIn("result_file", history[0])

    def test_validation_missing_and_unready_results(self):
        self.assertEqual(
            self.client.post(
                PREFIX + "/start", json={"objects": ["123"]}
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.get(
                PREFIX + "/status/not-a-uuid"
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.get(
                f"{PREFIX}/status/{uuid4()}"
            ).status_code,
            404,
        )
        job = create_job(StartTyposRequest(objects=["Осина"]))
        self.assertEqual(
            self.client.get(
                f"{PREFIX}/result/{job.session_id}"
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.post(
                PREFIX + "/start", json={"objects": ["Осина"]}
            ).status_code,
            429,
        )

    def test_namespace_isolation_and_download_allowlist(self):
        session_id = self.start()
        for suffix in [
            f"status/{session_id}",
            f"result/{session_id}",
            f"result/{session_id}/json",
        ]:
            self.assertEqual(
                self.client.get(
                    "/api/v1/pipeline_testing/" + suffix
                ).status_code,
                404,
            )
        old_id = str(uuid4())
        ACTIVE_JOBS[old_id] = TaskInfo(session_id=old_id, status=TaskStatus.PENDING)
        self.assertEqual(
            self.client.get(
                f"{PREFIX}/status/{old_id}"
            ).status_code,
            404,
        )
        for filename in ["task.json", "preview.json", ".env", "unknown.json"]:
            self.assertEqual(
                self.client.get(
                    f"{PREFIX}/download/{session_id}/{filename}"
                ).status_code,
                404,
            )
        self.assertEqual(
            self.client.get(
                f"/api/v1/pipeline_testing/status/{old_id}"
            ).status_code,
            200,
        )

    def test_restore_completed_interrupted_and_legacy_sessions(self):
        completed = self.start()
        interrupted = create_job(StartTyposRequest(objects=["Осина"]))
        legacy = str(uuid4())
        Path(self.tmp.name, f"result_{legacy}.json").write_text(
            '{"error":null}', encoding="utf-8"
        )
        ACTIVE_JOBS.clear()
        self.assertEqual(restore_sessions_from_disk(), 3)
        self.assertEqual(ACTIVE_JOBS[interrupted.session_id].status, TaskStatus.FAILED)
        self.assertEqual(ACTIVE_JOBS[legacy].status, TaskStatus.COMPLETED)
        self.assertEqual(
            self.client.get(
                f"{PREFIX}/result/{completed}"
            ).status_code,
            200,
        )
        self.assertEqual(restore_sessions_from_disk(), 0)

    def test_background_failure_persisted_and_capacity_released(self):
        with patch(
            "app.services.pipeline.typo_service.build_dataset",
            side_effect=RuntimeError("private/path/password"),
        ):
            session_id = self.start()
        status = self.client.get(
            f"{PREFIX}/status/{session_id}"
        ).json()
        self.assertEqual(status["status"], "failed")
        self.assertNotIn("password", status["error"])
        self.assertEqual(
            self.client.get(
                f"{PREFIX}/result/{session_id}"
            ).status_code,
            409,
        )
        self.start()

    def test_storage_failure_and_missing_artifact(self):
        with patch.object(
            TypoRepository, "save_task", side_effect=OSError("disk full")
        ):
            response = self.client.post(
                PREFIX + "/start", json={"objects": ["Осина"]}
            )
            self.assertEqual(response.status_code, 503)
            self.assertFalse(ACTIVE_JOBS)
        session_id = self.start()
        TypoRepository(self.tmp.name).directory(session_id).joinpath(
            "generation_report.json"
        ).unlink()
        self.assertEqual(
            self.client.get(
                f"{PREFIX}/result/{session_id}"
            ).status_code,
            404,
        )

    def test_timeout(self):
        request = StartTyposRequest(objects=["Осина"])
        job = create_job(request)
        with patch(
            "app.services.pipeline.typo_service.time.monotonic", side_effect=[0, 601]
        ):
            run_generation(job.session_id, request)
        self.assertEqual(ACTIVE_JOBS[job.session_id].status, TaskStatus.FAILED)
        self.assertIn("время", ACTIVE_JOBS[job.session_id].error)

    def test_background_worker_does_not_block_http_event_loop(self):
        entered, release = threading.Event(), threading.Event()
        original = build_dataset

        def slow_dataset(*args, **kwargs):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("Test worker was not released")
            return original(*args, **kwargs)

        async def scenario():
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                launch = asyncio.create_task(
                    client.post(PREFIX + "/start", json={"objects": ["Осина"]})
                )
                try:
                    self.assertTrue(await asyncio.to_thread(entered.wait, 2))
                    response = await asyncio.wait_for(
                        client.get(PREFIX + "/sessions"), timeout=1
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()[0]["status"], "running")
                    busy = await asyncio.wait_for(
                        client.post(PREFIX + "/start", json={"objects": ["Сосна"]}),
                        timeout=1,
                    )
                    self.assertEqual(busy.status_code, 429)
                finally:
                    release.set()
                    await launch

        with patch(
            "app.services.pipeline.typo_service.build_dataset", side_effect=slow_dataset
        ):
            asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
