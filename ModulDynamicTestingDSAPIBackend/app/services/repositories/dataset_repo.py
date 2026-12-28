"""PostgreSQL хранит задания, разметку и сравнения; файлы — готовые выгрузки."""
import csv
import json
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile, ZIP_DEFLATED

from sqlalchemy import text

from app.services.generation.cancellation import check_cancelled

from app.models.dataset_model import DatasetRequest
from app.core.config import settings
from app.core.database import AsyncSessionLocal

FILES = {"dataset.jsonl", "dataset.csv", "train.jsonl", "validation.jsonl", "test.jsonl",
         "manifest.json", "request.json", "prediction_template.json", "dataset.zip"}


async def ensure_dataset_schema(connection):
    path = Path(__file__).resolve().parents[3] / "scripts/db/migrate_labeled_datasets.sql"
    sql = "\n".join(line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("--"))
    for statement in sql.split(";"):
        if statement.strip():
            await connection.execute(text(statement))


def directory(run_id):
    return Path(settings.PATH_RESULTS_DIR).resolve() / "labeled_datasets" / str(UUID(str(run_id)))


def _sample_payload(row):
    data = dict(row)
    meta = dict(data["provenance"])
    data.update({key: meta.pop(key) for key in ("group_id", "review_status", "training_ready")})
    data["provenance"] = meta
    return data


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def export_dataset(run_id, request, samples, summary, cancel_control=None):
    check_cancelled(cancel_control)
    folder = directory(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    atomic_json(folder / "request.json", request)
    atomic_json(folder / "manifest.json", summary)
    atomic_json(folder / "prediction_template.json", {"predictions": [
        {"sample_id": s["sample_id"], "object": None, "modality": None, "attributes": None} for s in samples
    ]})
    for name, rows in [("dataset", samples), *((split, [s for s in samples if s["split"] == split]) for split in ("train", "validation", "test"))]:
        with (folder / f"{name}.jsonl").open("w", encoding="utf-8") as stream:
            for sample in rows:
                check_cancelled(cancel_control)
                stream.write(json.dumps(sample, ensure_ascii=False) + "\n")
    with (folder / "dataset.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        labeled_classes = request.get("mode") == "classification"
        header = ["sample_id", "input", "object", "modality", "attributes", "split", "template_id", "method", "review_status"]
        if labeled_classes:
            header += ["class_template", "classification_slots"]
        writer.writerow(header)
        for s in samples:
            check_cancelled(cancel_control)
            row = [s["sample_id"], s["input"], s["expected"]["object"], s["expected"]["modality"], json.dumps(s["expected"]["attributes"], ensure_ascii=False), s["split"], s["provenance"]["template_id"], s["provenance"]["method"], s["review_status"]]
            if labeled_classes:
                row += [s["expected"]["class_template"], json.dumps(s["expected"]["classification_slots"], ensure_ascii=False)]
            # Excel не должен трактовать пользовательские строки как формулы.
            writer.writerow(["'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@")) else value for value in row])
    with ZipFile(folder / "dataset.zip", "w", ZIP_DEFLATED) as archive:
        for filename in sorted(FILES - {"dataset.zip"}):
            check_cancelled(cancel_control)
            with (folder / filename).open("rb") as source, archive.open(filename, "w", force_zip64=True) as target:
                while chunk := source.read(1024 * 1024):
                    check_cancelled(cancel_control)
                    target.write(chunk)
    check_cancelled(cancel_control)


def serialize_run(row):
    value = dict(row)
    value["id"] = str(value["id"])
    value["created_at"] = value["created_at"].isoformat()
    return value


class DatasetRepository:
    async def resolve_actions(self, value):
        if isinstance(value, DatasetRequest) and value.mode == "phrases" and value.use_actions and "actions" not in value.model_fields_set:
            return DatasetRequest.model_validate({**value.model_dump(), "actions": await self.actions()})
        return value

    async def actions(self):
        async with AsyncSessionLocal() as session:
            result = await session.execute(text(
                'SELECT id, modality, grammatical_case AS "case", forms, preposition, punctuation '
                'FROM dataset_actions ORDER BY sort_order, id'
            ))
            return [dict(row) for row in result.mappings()]

    async def create(self, run_id, snapshot):
        async with AsyncSessionLocal() as session, session.begin():
            await session.execute(text("INSERT INTO labeled_dataset_runs (id, status, request_snapshot) VALUES (:id, 'pending', CAST(:request AS jsonb))"), {"id": UUID(run_id), "request": json.dumps(snapshot, ensure_ascii=False)})

    async def update(self, run_id, status, progress, summary=None, error=None):
        async with AsyncSessionLocal() as session, session.begin():
            await session.execute(text("UPDATE labeled_dataset_runs SET status=:status, progress=:progress, summary=CAST(:summary AS jsonb), error=:error WHERE id=:id"), {"id": UUID(str(run_id)), "status": status, "progress": progress, "summary": json.dumps(summary, ensure_ascii=False) if summary is not None else None, "error": error})

    async def store_samples(self, run_id, samples, cancel_control=None):
        statement = text("INSERT INTO labeled_dataset_samples (run_id, sample_id, input, expected, split, provenance) VALUES (:run_id, :sample_id, :input, CAST(:expected AS jsonb), :split, CAST(:provenance AS jsonb))")
        async with AsyncSessionLocal() as session, session.begin():
            for offset in range(0, len(samples), 500):
                check_cancelled(cancel_control)
                values = [{"run_id": UUID(str(run_id)), "sample_id": s["sample_id"], "input": s["input"], "expected": json.dumps(s["expected"], ensure_ascii=False), "split": s["split"], "provenance": json.dumps({**s["provenance"], "group_id": s["group_id"], "review_status": s["review_status"], "training_ready": False}, ensure_ascii=False)} for s in samples[offset:offset+500]]
                await session.execute(statement, values)
                check_cancelled(cancel_control)

    async def discard_samples(self, run_id):
        async with AsyncSessionLocal() as session, session.begin():
            await session.execute(text("DELETE FROM labeled_dataset_samples WHERE run_id=:id"), {"id": UUID(str(run_id))})

    async def list(self):
        async with AsyncSessionLocal() as session:
            result = await session.execute(text("SELECT id, created_at, status, progress, summary, error, request_snapshot->>'name' AS name FROM labeled_dataset_runs ORDER BY created_at DESC LIMIT 50"))
            return [serialize_run(row) for row in result.mappings()]

    async def get(self, run_id):
        async with AsyncSessionLocal() as session:
            row = (await session.execute(text("SELECT * FROM labeled_dataset_runs WHERE id=:id"), {"id": UUID(str(run_id))})).mappings().first()
            if not row:
                return None
            value = serialize_run(row)
            comparisons = await session.execute(text("SELECT id, created_at, result->'summary' AS summary FROM labeled_dataset_comparisons WHERE run_id=:id ORDER BY created_at DESC LIMIT 10"), {"id": UUID(str(run_id))})
            value["comparisons"] = [serialize_run(item) for item in comparisons.mappings()]
            return value

    async def samples(self, run_id, offset=0, limit=100, modality=None):
        clause = " AND expected->>'modality'=:modality" if modality else ""
        params = {"id": UUID(str(run_id)), "offset": offset, "limit": limit, "modality": modality}
        async with AsyncSessionLocal() as session:
            result = await session.execute(text("SELECT sample_id, input, expected, split, provenance FROM labeled_dataset_samples WHERE run_id=:id" + clause + " ORDER BY sample_id LIMIT :limit OFFSET :offset"), params)
            rows = [_sample_payload(row) for row in result.mappings()]
            total = await session.scalar(text("SELECT count(*) FROM labeled_dataset_samples WHERE run_id=:id" + clause), params)
            return {"items": rows, "total": total, "offset": offset, "limit": limit}

    async def sample_batches(self, run_id):
        """Серверный курсор для полной выгрузки готового набора."""
        statement = text(
            "SELECT sample_id, input, expected, split, provenance FROM labeled_dataset_samples "
            "WHERE run_id=:id ORDER BY sample_id"
        )
        async with AsyncSessionLocal() as session:
            result = await session.stream(statement, {"id": run_id})
            try:
                async for batch in result.mappings().partitions(512):
                    yield [_sample_payload(row) for row in batch]
            finally:
                await result.close()

    async def all_samples(self, run_id):
        result = []
        offset = 0
        while True:
            page = await self.samples(run_id, offset=offset, limit=2000)
            result.extend(page["items"])
            offset += len(page["items"])
            if not page["items"] or offset >= page["total"]:
                return result

    async def save_comparison(self, run_id, comparison_id, request, result):
        async with AsyncSessionLocal() as session, session.begin():
            await session.execute(text("INSERT INTO labeled_dataset_comparisons (id, run_id, request_snapshot, result) VALUES (:id, :run_id, CAST(:request AS jsonb), CAST(:result AS jsonb))"), {"id": UUID(comparison_id), "run_id": UUID(str(run_id)), "request": json.dumps(request, ensure_ascii=False), "result": json.dumps(result, ensure_ascii=False)})

    async def comparison(self, run_id, comparison_id):
        async with AsyncSessionLocal() as session:
            return await session.scalar(text("SELECT result FROM labeled_dataset_comparisons WHERE id=:id AND run_id=:run_id"), {"id": UUID(str(comparison_id)), "run_id": UUID(str(run_id))})

    async def recover(self):
        async with AsyncSessionLocal() as session, session.begin():
            await session.execute(text("UPDATE labeled_dataset_runs SET status='failed', error='Генерация прервана перезапуском сервера. Повторите запуск.' WHERE status IN ('pending', 'running')"))
