"""Представление сохранённых пар в структуре УИМ МВА."""
import json
from collections.abc import AsyncGenerator, Iterable, Iterator
from contextlib import aclosing
from hashlib import sha256
from typing import Any

from app.services.clients.bot_response import dig, extract_class_template
from app.services.pipeline.qa_dataset import build_qa_pairs, iter_qa_scenarios

FORMAT_VERSION = "uim-mva/1"
MODALITIES = {"text": "Текст", "image": "Изображение", "map": "Карта"}


def _expected(name: str | None, modality: str | None, features: dict | None, properties: dict | None,
              class_template: str | None = None, classification_slots: dict | None = None) -> dict:
    expected = {
        "search_parameters": {
            "modality_type": MODALITIES.get(modality, modality),
            "object": {"name_synonyms": {"ru": [name]}, "properties": properties} if name else None,
            "resource": {"features": features} if features is not None else None,
        },
        "class_template": class_template,
    }
    if classification_slots is not None:
        expected["classification_slots"] = classification_slots
    return expected


def _observed(pair: dict, response: dict) -> dict | None:
    # Экспортируем критерии, отдельно от результатов retrieval и служебных данных.
    criteria = dig(response, "search_request", "search_parameters")
    if isinstance(criteria, dict):
        criteria = {key: criteria[key] for key in ("modality_type", "object", "resource") if key in criteria}
    else:
        criteria = None
    class_template = extract_class_template(response) or pair.get("observed_class_template")
    if not any((criteria, class_template, pair.get("answer"), pair.get("predicted_object"))):
        return None
    return {
        "search_parameters": criteria,
        "class_template": class_template,
        "object_name": pair.get("predicted_object"),
        "answer_text": pair.get("answer") or None,
    }


def dataset_pairs(rows: Iterable[dict]) -> Iterator[dict[str, Any]]:
    for row in rows:
        expected = row["expected"]
        source = row["provenance"]
        yield {
            "id": row["sample_id"],
            "question": row["input"],
            "expected": _expected(expected["object"], expected["modality"], expected.get("attributes"),
                                  expected.get("properties"), expected.get("class_template"),
                                  expected.get("classification_slots")),
            "observed": None,
            "generation_template": {"id": source.get("template_id"), "text": source.get("template")},
            "split": row.get("split"),
            "review_status": row.get("review_status", "pending"),
            "training_ready": row.get("training_ready", False),
        }


def session_pairs(report: dict) -> Iterator[dict[str, Any]]:
    scenarios = report.get("results") or []
    metadata = {
        (question, name): meta
        for question, name, meta, _ in iter_qa_scenarios(scenarios)
    }
    pairs = report.get("qaPairs")
    if pairs is None:
        pairs = build_qa_pairs(scenarios)
    for pair in pairs:
        question = pair["question"]
        name = pair["expected_object"]
        meta = metadata.get((question, name), {})
        source = meta.get("questionProvenance") or {}
        # Старые отчёты не содержат preparedQuestionId.
        pair_id = sha256(f"{report.get('sessionId', '')}\0{question}\0{name}".encode()).hexdigest()[:24]
        yield {
            "id": meta.get("preparedQuestionId") or pair_id,
            "question": question,
            "expected": _expected(name, meta.get("expectedModality"), meta.get("expectedAttributes"),
                                  meta.get("expectedProperties"), pair.get("expected_class_template"),
                                  pair.get("expected_classification_slots")),
            "observed": _observed(pair, meta.get("fullBotResponse") or {}),
            "generation_template": {"id": source.get("template_id"), "text": pair.get("template")},
            "geo_name": pair.get("geo_name"),
            "review_status": pair.get("review_status", "pending"),
            "training_ready": pair.get("training_ready", False),
        }


def uim_header(kind: str, source_id, status: str) -> dict:
    return {"format_version": FORMAT_VERSION,
            "source": {"kind": kind, "id": str(source_id), "status": status}}


async def stream_uim_dataset(run_id, sample_batches: AsyncGenerator[list[dict], None]):
    """Сериализовать все пары, читая сохранённые записи небольшими пакетами."""
    header = json.dumps(uim_header("dataset", run_id, "completed"), ensure_ascii=False)
    yield header.removesuffix("}") + ', "items": ['
    separator = ""
    async with aclosing(sample_batches):
        async for batch in sample_batches:
            yield separator + ",\n".join(
                json.dumps(pair, ensure_ascii=False) for pair in dataset_pairs(batch)
            )
            separator = ",\n"
    yield "]}\n"
