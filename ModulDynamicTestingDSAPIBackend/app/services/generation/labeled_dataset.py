"""Разметка и разбиение результатов существующего фреймворка генерации.

Алгоритмы склонения, опечаток и вариантов фраз здесь не реализуются:
их выполняют IQuestionGenerator, MultiStrategyGenerator и общие стратегии.
"""
import asyncio
import hashlib
import itertools
import json
from collections import Counter
from functools import lru_cache

from app.models.dataset_model import ClassificationDatasetRequest, DatasetGenerationRequest, CompareRequest, identity
from app.services.generation.base import IQuestionGenerator
from app.services.generation.strategies import TypoOptions

from .cancellation import check_cancelled

VERSION = "labeled-phrases/3.0"


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@lru_cache(maxsize=1)
def _default_builder():
    # Только совместимый CLI-вход; HTTP использует app.state.pipeline.
    from app.services.pipeline.container import build_local_question_generator
    return LabeledDatasetBuilder(build_local_question_generator())


def inflect_name(name, case):
    """Совместимость прежнего helper; реализация в существующем PymorphyEngine."""
    return _default_builder().generator.engine.inflect_phrase(name, case)


def generate_dataset(request: DatasetGenerationRequest, progress=None):
    """Совместимость CLI/скриптов через ту же сборку и стратегии."""
    return _default_builder().build(request, progress)


def attribute_options(request):
    if not request.include_attributes:
        return [{}]
    groups = request.attribute_groups
    return ({group.name: value for group, value in zip(groups, combination) if value is not None}
            for combination in itertools.product(*[[None, *g.values] for g in groups]))



class LabeledDatasetBuilder:
    """Собирает разметку и выборки, делегируя генерацию внедрённому интерфейсу."""
    def __init__(self, generator: IQuestionGenerator):
        self.generator = generator

    def build(self, request: DatasetGenerationRequest, progress=None, cancel_control=None):
        """Синхронный вход для worker thread; общий интерфейс стратегий асинхронный."""
        if isinstance(request, ClassificationDatasetRequest):
            from app.services.generation.classification_pairs import generate_classification_pairs

            return generate_classification_pairs(request, progress, cancel_control)
        return asyncio.run(self._build(request, progress, cancel_control))

    async def _build(self, request, progress=None, cancel_control=None):
        check_cancelled(cancel_control)
        rows = {}
        conflicts = set()
        duplicate_count = 0
        ambiguous_count = 0
        morphology_warnings = set()
        shortfalls = 0
        split_keys = sorted([o.name for o in request.objects], key=lambda name: digest([request.seed, identity(name)]))
        holdout = max(1, len(split_keys) // 10) if len(split_keys) >= 3 else 0
        split = {name: ("test" if i < holdout else "validation" if i < holdout * 2 else "train") for i, name in enumerate(split_keys)}

        def add(question, expected, provenance, operations):
            nonlocal duplicate_count, ambiguous_count
            key = identity(question)
            if key in conflicts:
                return
            if key in rows:
                if rows[key]["expected"] != expected:
                    del rows[key]
                    conflicts.add(key)
                    ambiguous_count += 1
                else:
                    duplicate_count += 1
                return
            rows[key] = {
                "sample_id": digest([VERSION, question, expected])[:24],
                "input": question, "expected": expected, "split": split[expected["object"]],
                "group_id": digest(identity(expected["object"]))[:16],
                "review_status": "pending", "training_ready": False,
                "provenance": {**provenance, "operations": operations},
            }

        for index, obj in enumerate(request.objects):
            check_cancelled(cancel_control)
            forms = list(dict.fromkeys([obj.name, *(obj.aliases if request.use_aliases else [])]))
            for template in request.active_templates():
                for form in forms:
                    for attributes in attribute_options(request):
                        check_cancelled(cancel_control)
                        patterns = 1 + bool(request.word_order and template.alternate)
                        count = patterns * (1 + (request.typos_per_phrase if request.typos_enabled else 0))
                        diagnostics = {}
                        options = TypoOptions(typos_enabled=request.typos_enabled,
                                              typos_per_phrase=request.typos_per_phrase,
                                              typo_count=request.typo_count, typo_target=request.typo_target,
                                              seed=request.seed, typo_operations=tuple(request.typo_operations) if request.typo_operations else None)
                        variants = await self.generator.generate_detailed(
                            template.text, count,
                            phrase_template=template.text, alternate_template=template.alternate,
                            grammatical_case=template.case, template_id=template.id,
                            source_form=form, obj_name=obj.name, attributes={k: v if isinstance(v, str) else v.text for k, v in attributes.items()},
                            word_order=request.word_order, seed=request.seed,
                            typo_options=options, allow_llm=False,
                            generation_diagnostics=diagnostics)
                        check_cancelled(cancel_control)
                        duplicate_count += diagnostics.get("duplicates_removed", 0)
                        if request.typos_enabled:
                            shortfalls += max(0, patterns * request.typos_per_phrase - sum(
                                variant.metadata.get("method") == "typo" for variant in variants))
                        expected = {"object": obj.name, "modality": template.modality if request.mode == "phrases" else None,
                                    "attributes": {k: v if isinstance(v, str) else v.value for k, v in attributes.items()}}
                        for variant in variants:
                            provenance = {**variant.metadata, "generator_version": VERSION,
                                          "method_id": variant.method_id, "mode": request.mode,
                                          "execution": "local", "uses_neural_network": False,
                                          "attribute_surface": {k: v if isinstance(v, str) else v.text for k, v in attributes.items()}}
                            provenance["method_name"] = {"template": "Шаблон и склонение", "word_order": "Другой порядок слов", "typo": "Буквенные опечатки"}.get(provenance.get("method"), "Локальная генерация")
                            if template.id.startswith("action_"):
                                provenance["action_id"] = template.id[len("action_"):].rsplit("_", 1)[0]
                            if not provenance.get("morphology_reliable", False):
                                morphology_warnings.add(form)
                            add(variant.text, expected, provenance, provenance.get("operations", []))
            if progress:
                progress(index+1, len(request.objects))
        check_cancelled(cancel_control)
        samples = list(rows.values())
        report = {
            "schema_version": "local-labeled-dataset/1.0", "generator_version": VERSION,
            "request_digest": digest(request.model_dump(mode="json")), "seed": request.seed,
            "framework": {"interface": "IQuestionGenerator", "composite": "MultiStrategyGenerator",
                          "local_generator": type(self.generator).__name__,
                          "strategies": [type(s).__name__ for s in getattr(getattr(self.generator, "strategies", None), "generators", [])]},
            "objects": len(request.objects), "samples": len(samples),
            "by_modality": dict(Counter(row["expected"]["modality"] or "none" for row in samples)),
            "by_split": dict(Counter(row["split"] for row in samples)),
            "by_method": dict(Counter(row["provenance"]["method"] for row in samples)),
            "duplicates_removed": duplicate_count, "ambiguous_inputs_removed": ambiguous_count,
            "typo_shortfall": shortfalls, "morphology_review": sorted(morphology_warnings),
            "split_strategy": "object-disjoint", "manual_review_required": True,
            "warnings": (["Для разбиения по объектам нужно не менее трёх объектов; все примеры помещены в train."] if len(split_keys) < 3 else [])
                        + (["Часть названий требует проверки склонения: " + ", ".join(sorted(morphology_warnings)[:10])] if morphology_warnings else [])
                        + (["Варианты с конфликтующими целевыми метками исключены."] if ambiguous_count else []),
        }
        check_cancelled(cancel_control)
        return samples, report


def compare_predictions(samples, request: CompareRequest):
    provided = {p.sample_id: p for p in request.predictions}
    known = {s["sample_id"] for s in samples}
    if set(provided) - known:
        raise ValueError("В файле есть sample_id, которых нет в выбранном датасете")
    details = []
    field_passes = Counter()
    passed = 0
    for sample in samples:
        predicted = provided.get(sample["sample_id"])
        actual = predicted.model_dump(exclude={"sample_id"}) if predicted else None
        checks = {}
        for field in request.fields:
            expected = sample["expected"][field]
            got = actual[field] if actual else None
            if isinstance(expected, dict):
                ok = isinstance(got, dict) and {identity(k): identity(v) for k, v in expected.items()} == {identity(k): identity(v) for k, v in got.items()}
            else:
                ok = got is None if expected is None else isinstance(got, str) and identity(expected) == identity(got)
            checks[field] = ok
            field_passes[field] += int(ok)
        ok = bool(predicted) and all(checks.values())
        passed += int(ok)
        details.append({"sample_id": sample["sample_id"], "input": sample["input"],
                        "expected": sample["expected"], "actual": actual, "checks": checks,
                        "status": "MISSING" if not predicted else "PASS" if ok else "FAIL"})
    total = len(samples)
    summary = {"total": total, "provided": len(provided), "missing": total-len(provided),
               "passed": passed, "failed": len(provided)-passed,
               "coverage": len(provided)/total if total else 0,
               "accuracy_overall": passed/total if total else 0,
               "accuracy_on_provided": passed/len(provided) if provided else 0,
               "fields": request.fields, "field_passes": dict(field_passes)}
    return {"summary": summary, "results": details}
