"""Generate and audit questions without a database or bot. Run from project root."""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.llm_evaluator.provider import build_text_services
from app.services.generation.entity_matching import question_issues
from app.services.generation.semantic_guard import SemanticGuard


async def run(args):
    evaluator, generator = build_text_services()
    guard = SemanticGuard(evaluator)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Refuse overwrite: previous review results may contain manual annotations.
    try:
        with path.open("x", encoding="utf-8") as output:
            for obj in args.objects:
                for template in args.templates:
                    original = template.replace("<ОФФ>", obj)
                    variants = await generator.generate(original, args.count, obj_name=obj)
                    issues = [question_issues(q, obj) for q, _ in variants]
                    indices = [i for i, errors in enumerate(issues) if not errors]
                    verdicts = await guard.review(original, [variants[i][0] for i in indices])
                    reviews = dict(zip(indices, verdicts))
                    for i, (question, method) in enumerate(variants):
                        review = reviews.get(i, {"status": "SKIPPED", "value": "Структурная ошибка"})
                        row = {"original": original, "question": question, "expected_object": obj,
                               "template": template, "generation_method_id": method,
                               "generation_fallback": method == 1,
                               "issues": issues[i], "semantic_status": review["status"],
                               "semantic_reason": review["value"], "answer": None,
                               "group_label": None, "training_ready": False,
                               "review_status": "rejected" if issues[i] or review["status"] == "FAIL" else "pending"}
                        output.write(json.dumps(row, ensure_ascii=False) + "\n")
                    output.flush()
                    print(f"{obj}: {len(variants)} candidates saved", flush=True)
    finally:
        pass  # HTTP-сессии GigaChat закрываются после каждого запроса.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects", nargs="+", default=["осина", "берёза", "нерпа"])
    parser.add_argument("--templates", nargs="+", default=["Что такое <ОФФ>?"])
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if not 1 <= args.count <= 20:
        parser.error("count must be between 1 and 20")
    if any("<ОФФ>" not in t for t in args.templates):
        parser.error("Each template must contain <ОФФ>")
    asyncio.run(run(args))
