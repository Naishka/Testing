"""Export auditable QA candidates, without treating bot predictions as ground truth."""
from app.services.clients.bot_response import dig, extract_answer_text, extract_class_template


def iter_qa_scenarios(results):
    seen = set()
    for obj in results:
        for category, scenarios in obj["categories"].items():
            if category == "multiTurnValidation":
                continue  # Follow-up questions require dialogue context.
            for scenario in scenarios:
                meta, checks = scenario["metadata"], scenario["checks"]
                question = meta.get("generatedQuestion", "")
                expected = (meta.get("expectedObject") if meta.get("expectedClassTemplate")
                            else meta.get("expectedObject") or obj["objectName"])
                key = (" ".join(question.casefold().split()), expected)
                if key in seen:
                    continue
                seen.add(key)
                yield question, expected, meta, checks


def build_qa_pairs(results):
    pairs = []
    for question, expected, meta, checks in iter_qa_scenarios(results):
        response = meta.get("fullBotResponse") or {}
        answer = extract_answer_text(response)
        integrity = checks.get("generation_integrity", {}).get("status", "SKIPPED")
        recognition = checks.get("slot_entity_match", {}).get("status", "SKIPPED")
        semantics = checks.get("generation_semantics", {}).get("status", "SKIPPED")
        pair = {
            "question": question, "answer": answer,
            "expected_object": expected,
            "predicted_object": dig(response, "slots", "synonym"),
            "group_label": None,
            "template": meta.get("template"), "geo_name": meta.get("geoName"),
            "generation_method_id": meta.get("generationMethodId"),
            "generation_status": integrity, "recognition_status": recognition,
            "semantic_status": semantics,
            "semantic_reason": checks.get("generation_semantics", {}).get("value"),
            "review_status": "rejected" if "FAIL" in (integrity, semantics) else "pending",
            "training_ready": False,
            "answer_present": bool(answer.strip()),
        }
        if expected_class := meta.get("expectedClassTemplate"):
            pair.update(expected_class_template=expected_class,
                        expected_classification_slots=meta["expectedClassificationSlots"],
                        observed_class_template=extract_class_template(response))
        pairs.append(pair)
    return pairs
