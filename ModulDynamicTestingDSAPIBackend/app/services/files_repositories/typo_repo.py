"""Файловые артефакты генерации в общем PATH_RESULTS_DIR.

Файлы доступны только после завершения задачи. Manifest записывается атомарно,
поэтому перезапуск не выдаёт неполный датасет за готовый.
"""

import json
from pathlib import Path
from uuid import UUID, uuid4
from scripts.convert_object_typos import convert
from zipfile import ZIP_DEFLATED, ZipFile

from app.models.typo_model import TypoTaskInfo
from app.services.generation.object_typos import norm

DATASET_FILES = (
    "object_typos.json",
    "cross_encoder_pairs.jsonl",
    "training_pairs.json",
    "clean_pairs.json",
    "labels.json",
    "generation_report.json",
)
DOWNLOAD_FILES = (*DATASET_FILES, "dataset.zip")


class TypoRepository:
    def __init__(self, results_dir: str):
        self.root = Path(results_dir).resolve() / "object_typos"

    def directory(self, session_id: str) -> Path:
        # UUID исключает произвольные пути со стороны HTTP-клиента.
        return self.root / str(UUID(session_id))

    @staticmethod
    def save_json(path: Path, data) -> None:
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        temp.replace(path)

    def save_task(self, job: TypoTaskInfo) -> None:
        directory = self.directory(job.session_id)
        directory.mkdir(parents=True, exist_ok=True)
        self.save_json(directory / "task.json", job.model_dump(mode="json"))

    def read_tasks(self):
        for path in self.root.glob("*/task.json"):
            yield path

    def ensure_cross_encoder_pairs(self, session_id: str) -> Path:
        directory = self.directory(session_id)
        output = directory / "cross_encoder_pairs.jsonl"
        if not output.exists():
            temp = directory / f".cross_encoder_{uuid4().hex}.tmp"
            try:
                convert(directory / "object_typos.json", temp)
                temp.replace(output)
            finally:
                temp.unlink(missing_ok=True)
        return output

    def ensure_archive(self, session_id: str) -> Path:
        directory = self.directory(session_id)
        self.ensure_cross_encoder_pairs(session_id)
        archive_path = directory / "dataset.zip"
        if archive_path.exists():
            with ZipFile(archive_path) as archive:
                if set(DATASET_FILES) <= set(archive.namelist()):
                    return archive_path
        temp = directory / f".dataset_{uuid4().hex}.tmp"
        try:
            with ZipFile(temp, "w", ZIP_DEFLATED) as archive:
                for filename in DATASET_FILES:
                    archive.write(directory / filename, filename)
            temp.replace(archive_path)
        finally:
            temp.unlink(missing_ok=True)
        return archive_path

    def export(self, session_id, entries, selected, report, on_progress=None) -> str:
        directory = self.directory(session_id)
        directory.mkdir(parents=True, exist_ok=True)
        self.save_json(
            directory / "object_typos.json",
            {
                label: [v.value for v in rows.values()]
                for label, rows in selected.items()
            },
        )
        self.ensure_cross_encoder_pairs(session_id)
        if on_progress:
            on_progress(91)
        targets = {
            form: entry["canonical"] for entry in entries for form in entry["forms"]
        }
        preview = []
        # Большой файл пишется по одной паре, без второй копии датасета в памяти.
        with (directory / "training_pairs.json").open("w", encoding="utf-8") as stream:
            stream.write("[\n")
            first = True
            for label, rows in selected.items():
                for variant in rows.values():
                    pair = {
                        "input": variant.value,
                        "target": targets[label],
                        "source_form": variant.source_form,
                        "error_count": len(variant.operations),
                        "error_types": list(variant.operations),
                        "changed_words": list(variant.word_indices),
                    }
                    if not first:
                        stream.write(",\n")
                    first = False
                    json.dump(pair, stream, ensure_ascii=False)
                    if len(preview) < 200:
                        preview.append(pair)
            stream.write("\n]\n")
        self.save_json(
            directory / "clean_pairs.json",
            [
                {"input": norm(form), "target": entry["canonical"]}
                for entry in entries
                for form in entry["forms"]
            ],
        )
        self.save_json(directory / "labels.json", entries)
        self.save_json(directory / "generation_report.json", report)
        self.save_json(directory / "preview.json", preview)
        if on_progress:
            on_progress(96)
        with ZipFile(directory / "dataset.zip", "w", ZIP_DEFLATED) as archive:
            for filename in DATASET_FILES:
                archive.write(directory / filename, filename)
        return str(directory / "generation_report.json")

    def result(self, session_id: str) -> dict:
        directory = self.directory(session_id)
        report = json.loads(
            (directory / "generation_report.json").read_text(encoding="utf-8")
        )
        preview = json.loads((directory / "preview.json").read_text(encoding="utf-8"))
        self.ensure_cross_encoder_pairs(session_id)
        return {"report": report, "preview": preview, "files": list(DOWNLOAD_FILES)}
