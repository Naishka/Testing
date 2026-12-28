import asyncio
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import settings
from app.api.v1.endpoints import dataset_api
from app.models.dataset_model import DatasetRequest, CompareRequest, DatasetTemplate
from app.services.generation.labeled_dataset import generate_dataset, compare_predictions, inflect_name
from app.services.repositories.dataset_repo import FILES, export_dataset, directory


class GeneratorTests(unittest.TestCase):
    def test_inflects_feminine_and_multiword_species_without_changing_label(self):
        self.assertEqual(inflect_name("Лиственница сибирская", "accs"), ("Лиственницу сибирскую", True))
        request = DatasetRequest(objects=["Лиственница сибирская"], modalities=["image"], word_order=False)
        rows, _ = generate_dataset(request)
        self.assertIn("Покажи Лиственницу сибирскую.", [r["input"] for r in rows])
        self.assertTrue(all(r["expected"]["object"] == "Лиственница сибирская" for r in rows))
        self.assertTrue(all(r["review_status"] == "pending" and not r["training_ready"] for r in rows))

    def test_repeatability_seed_typo_budget_and_object_disjoint_splits(self):
        request = DatasetRequest(objects=["Осина", "Берёза", "Сосна", "Ель", "Пихта"], typos_enabled=True, typo_count=2)
        a, report = generate_dataset(request)
        self.assertEqual((a, report), generate_dataset(request))
        changed, _ = generate_dataset(request.model_copy(update={"seed": 999}))
        self.assertNotEqual([r["input"] for r in a], [r["input"] for r in changed])
        groups = {}
        for row in a:
            groups.setdefault(row["expected"]["object"], set()).add(row["split"])
            if row["provenance"]["method"] == "typo":
                self.assertEqual(len(row["provenance"]["operations"]), 2)
                self.assertNotEqual(row["input"], row["provenance"]["clean_input"])
        self.assertTrue(all(len(value) == 1 for value in groups.values()))
        self.assertEqual(len({r["sample_id"] for r in a}), len(a))
        self.assertEqual(set(report["by_split"]), {"train", "validation", "test"})

    def test_attribute_combinations_never_include_two_seasons(self):
        request = DatasetRequest(objects=["Осина"], modalities=["image"], include_attributes=True,
                                 attribute_groups=[{"name": "сезон", "values": ["зимой", "летом"]},
                                                   {"name": "место", "values": ["у воды"]}])
        rows, _ = generate_dataset(request)
        combinations = {json.dumps(r["expected"]["attributes"], sort_keys=True) for r in rows}
        self.assertEqual(len(combinations), 6)
        self.assertTrue(all(not ("зимой" in r["input"] and "летом" in r["input"]) for r in rows))

    def test_typo_target_protects_object_or_limits_edits_to_object(self):
        for target in ("object", "outside_object"):
            rows, _ = generate_dataset(DatasetRequest(objects=["Осина"], typos_enabled=True, typo_target=target))
            for row in rows:
                if row["provenance"]["method"] != "typo":
                    continue
                meta = row["provenance"]
                if target == "outside_object":
                    self.assertIn(meta["object_form"].lower(), row["input"].lower())
                else:
                    clean = meta["clean_input"]
                    start = clean.lower().index(meta["object_form"].lower())
                    self.assertTrue(all(start <= op["start"] <= op["end"] <= start+len(meta["object_form"]) for op in meta["operations"]))

    def test_ambiguous_inputs_are_removed_instead_of_mislabeled(self):
        # «Осина» и «Осину» при склонении могут дать одинаковый запрос.
        template = DatasetTemplate(id="show", modality="image", text="Покажи {object}.", case="accs")
        with patch("app.services.generation.pymorphy_engine.PymorphyEngine.inflect_phrase", return_value=("Осину", True)):
            rows, report = generate_dataset(DatasetRequest(objects=["Осина", "Осину"], templates=[template]))
        self.assertEqual(rows, [])
        self.assertEqual(report["ambiguous_inputs_removed"], 1)

    def test_bounds_alias_conflicts_and_invalid_templates(self):
        bad = [
            {"objects": []},
            {"objects": ["Осина", "осина"]},
            {"objects": [{"name": "Осина", "aliases": ["Дерево"]}, {"name": "Сосна", "aliases": ["дерево"]}]},
            {"objects": ["Осина"], "include_attributes": True},
            {"objects": ["Осина"], "templates": [{"id": "x", "modality": "text", "text": "{object.__class__}"}]},
            {"objects": ["Осина"], "seed": True},
        ]
        for value in bad:
            with self.subTest(value=str(value)[:90]), self.assertRaises(ValidationError):
                DatasetRequest.model_validate(value)

    def test_clean_export_roundtrip_and_blank_prediction_template(self):
        request = DatasetRequest(objects=["Осина", "Сосна", "Берёза"])
        rows, report = generate_dataset(request)
        run_id = str(uuid4())
        with tempfile.TemporaryDirectory() as temp, patch.object(settings, "PATH_RESULTS_DIR", temp):
            export_dataset(run_id, request.model_dump(mode="json"), rows, report)
            folder = directory(run_id)
            loaded = [json.loads(line) for line in (folder / "dataset.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(loaded, rows)
            blank = json.loads((folder / "prediction_template.json").read_text(encoding="utf-8"))
            self.assertTrue(all(p["object"] is None and p["modality"] is None for p in blank["predictions"]))
            with ZipFile(folder / "dataset.zip") as archive:
                self.assertEqual(set(archive.namelist()), FILES - {"dataset.zip"})


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.rows, _ = generate_dataset(DatasetRequest(objects=["Осина"], modalities=["image"], word_order=False))

    def test_missing_and_wrong_fields_do_not_receive_pass(self):
        row = self.rows[0]
        result = compare_predictions(self.rows, CompareRequest(predictions=[{"sample_id": row["sample_id"], "object": "Другое дерево", "modality": "image", "attributes": {}}]))
        self.assertEqual(result["summary"]["passed"], 0)
        self.assertEqual(result["summary"]["failed"], 1)
        self.assertEqual(result["summary"]["missing"], len(self.rows)-1)
        self.assertEqual(result["summary"]["accuracy_overall"], 0)

    def test_selected_fields_allow_partial_recognition_and_exact_object_identity(self):
        row = self.rows[0]
        data = {"sample_id": row["sample_id"], "object": "осина"}
        result = compare_predictions(self.rows, CompareRequest(predictions=[data], fields=["object"]))
        self.assertEqual(result["summary"]["passed"], 1)
        data["object"] = "Осина сибирская"
        self.assertEqual(compare_predictions(self.rows, CompareRequest(predictions=[data], fields=["object"]))["summary"]["passed"], 0)

    def test_duplicate_and_foreign_ids_rejected(self):
        value = {"sample_id": self.rows[0]["sample_id"]}
        with self.assertRaises(ValidationError):
            CompareRequest(predictions=[value, value])
        with self.assertRaisesRegex(ValueError, "sample_id"):
            compare_predictions(self.rows, CompareRequest(predictions=[{"sample_id": "a"*24}]))


class FakeRepository:
    def __init__(self):
        self.runs = {}
        self.saved_samples = {}
        self.saved_comparisons = {}

    async def actions(self):
        return []

    async def create(self, run_id, snapshot):
        self.runs[run_id] = {"id": run_id, "status": "pending", "progress": 0, "request_snapshot": snapshot, "created_at": "2026-11-07T00:00:00+00:00"}

    async def update(self, run_id, status, progress, summary=None, error=None):
        self.runs[str(run_id)].update(status=status, progress=progress, summary=summary, error=error)

    async def get(self, run_id):
        return self.runs.get(str(run_id))

    async def list(self):
        return list(self.runs.values())

    async def store_samples(self, run_id, rows, cancel_control=None):
        self.saved_samples[str(run_id)] = rows

    async def discard_samples(self, run_id):
        self.saved_samples.pop(str(run_id), None)

    async def samples(self, run_id, offset=0, limit=100, modality=None):
        rows = self.saved_samples[str(run_id)]
        rows = [r for r in rows if not modality or r["expected"]["modality"] == modality]
        return {"items": rows[offset:offset+limit], "total": len(rows), "offset": offset, "limit": limit}

    async def all_samples(self, run_id):
        return self.saved_samples[str(run_id)]

    async def save_comparison(self, run_id, comparison_id, request, result):
        self.saved_comparisons[comparison_id] = result

    async def comparison(self, run_id, comparison_id):
        return self.saved_comparisons.get(str(comparison_id))


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        patcher = patch.object(settings, "PATH_RESULTS_DIR", self.temp.name)
        patcher.start(); self.addCleanup(patcher.stop)
        self.repo = FakeRepository()
        app = FastAPI()
        app.include_router(dataset_api.router, prefix="/datasets")
        app.dependency_overrides[dataset_api.repository] = lambda: self.repo
        from app.services.pipeline.container import build_local_question_generator
        from app.services.pipeline.dynamic_pipeline import IntegratedDynamicPipeline
        from app.services.generation.hybrid_generator import MultiStrategyGenerator
        local = build_local_question_generator()
        self.pipeline = IntegratedDynamicPipeline(None, MultiStrategyGenerator([local]), None, None,
                                                 local_generator=local, typo_generator=local.strategies.generators[-1])
        app.dependency_overrides[dataset_api.get_pipeline] = lambda: self.pipeline
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        dataset_api._busy = False

    def test_run_history_pagination_download_and_comparison(self):
        self.assertEqual(self.client.get("/datasets/catalog").status_code, 200)
        response = self.client.post("/datasets/start", json={"objects": ["Осина", "Сосна", "Берёза"]})
        self.assertEqual(response.status_code, 202, response.text)
        run_id = response.json()["id"]
        root = f"/datasets/runs/{run_id}"
        info = self.client.get(root).json()
        self.assertEqual(info["status"], "completed")
        self.assertEqual(info["request_snapshot"]["objects"][0]["name"], "Осина")
        page = self.client.get(root+"/samples?limit=2&modality=image").json()
        self.assertEqual(len(page["items"]), 2)
        self.assertTrue(all(row["expected"]["modality"] == "image" for row in page["items"]))
        self.assertEqual(self.client.get(root+"/download/dataset.zip").status_code, 200)
        self.assertEqual(self.client.get(root+"/download/request.secret").status_code, 404)
        row = page["items"][0]
        response = self.client.post(root+"/compare", json={"predictions": [{"sample_id": row["sample_id"], **row["expected"]}]})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["summary"]["passed"], 1)
        comparison_id = response.json()["id"]
        self.assertEqual(self.client.get(root+f"/comparisons/{comparison_id}").status_code, 200)

    def test_import_text_json_csv_and_excel_preserves_objects(self):
        from openpyxl import Workbook
        book = Workbook()
        book.active.append(["Название"]); book.active.append(["Осина"]); book.active.append(["Сосна"])
        buffer = io.BytesIO(); book.save(buffer)
        files = {"objects.txt": "Осина\nСосна".encode(), "objects.json": json.dumps(["Осина", "Сосна"], ensure_ascii=False).encode(),
                 "objects.csv": "Название;Примечание\nОсина;Первое\nСосна;Второе".encode(), "objects.xlsx": buffer.getvalue()}
        for name, body in files.items():
            with self.subTest(name=name):
                response = self.client.post("/datasets/import", params={"filename": name}, content=body, headers={"Content-Type": "application/octet-stream"})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual([item["name"] for item in response.json()["objects"]], ["Осина", "Сосна"])

    def test_failure_is_not_published_as_completed(self):
        with patch.object(self.pipeline, "generate_dataset", side_effect=OSError("disk/private-path")):
            response = self.client.post("/datasets/start", json={"objects": ["Осина"]})
        info = self.client.get(f"/datasets/runs/{response.json()['id']}").json()
        self.assertEqual(info["status"], "failed")
        self.assertNotIn("private-path", info["error"])
        self.assertEqual(self.client.get(f"/datasets/runs/{info['id']}/download/dataset.zip").status_code, 409)


class ValidationSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_map_and_multiturn_do_not_construct_validators(self):
        from types import SimpleNamespace
        from tests.test_pipeline import FakeBot, FakeTemplates
        from app.services.pipeline.dynamic_pipeline import IntegratedDynamicPipeline
        from app.services.generation.strategies import SimpleGenerator
        from app.services.validators.general_metadata_val import MetadataValidator
        factory = __import__("unittest.mock", fromlist=["Mock"]).Mock()
        factory.get_validator.side_effect = AssertionError("Отключённая проверка была вызвана")
        pipeline = IntegratedDynamicPipeline(factory, SimpleGenerator(), MetadataValidator([]), FakeTemplates())
        categories = {key: [] for key in ("textValidation", "imageValidation", "mapValidation", "multiTurnValidation")}
        bot = FakeBot()
        base = SimpleNamespace(text="Где встречается осина?", template="Где встречается <ОФФ>?", geo_name=None)
        await pipeline._run_single("s", "no llm", "осина", base, bot, 1, categories, validation_categories=["textValidation"])
        self.assertEqual(len(bot.queries), 1)
        self.assertEqual(categories["mapValidation"][0]["checks"]["validation_selection"]["status"], "SKIPPED")
        base.text = "Расскажи про осину | Где она встречается?"
        await pipeline._run_multiturn("s", "no llm", "осина", base, bot, 1, categories, validation_categories=["textValidation"])
        self.assertEqual(len(bot.queries), 1)
        factory.get_validator.assert_not_called()
