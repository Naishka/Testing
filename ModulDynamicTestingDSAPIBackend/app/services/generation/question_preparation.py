"""Предпросмотр через общие генераторы; этот этап никогда не создаёт клиента бота."""
from app.models.question_preparation import MAX_PREPARED_QUESTIONS, PreparedQuestion
from app.models.dataset_model import identity
from app.services.generation.configured_generator import ConfiguredGenerator
from app.services.generation.entity_matching import question_issues
from app.services.generation.labeled_dataset import digest


async def prepare_questions(pipeline, request, generation_config=None):
    factor = request.variants_per_phrase if request.source == "configured" else 1
    if request.dataset.upper_bound() * factor > MAX_PREPARED_QUESTIONS:
        raise ValueError(f"Для одного тестирования допускается до {MAX_PREPARED_QUESTIONS} вопросов. Уменьшите число объектов, шаблонов или вариантов.")
    rows, summary = await pipeline.generate_dataset(request.dataset)
    generator = ConfiguredGenerator(pipeline.generator, generation_config, typo_generator=pipeline.typo_generator) if request.source == "configured" else None
    result, seen = [], set()
    for row in rows:
        expected = row["expected"]
        variants = await generator.generate(row["input"], request.variants_per_phrase, obj_name=expected["object"], allow_llm=True) if generator else [(row["input"], row["provenance"].get("method_id", 1))]
        for text, method_id in variants:
            key = (identity(text), expected["object"], expected["modality"], tuple(sorted(expected["attributes"].items())))
            if key in seen:
                continue
            seen.add(key)
            item = PreparedQuestion(id=digest([row["sample_id"], text, method_id])[:24], text=text, original_text=text,
                object=expected["object"], modality=expected["modality"], attributes=expected["attributes"],
                class_template=expected.get("class_template"), classification_slots=expected.get("classification_slots"),
                template=row["provenance"]["template"], method_id=method_id,
                provenance={**row["provenance"], "source_sample_id": row["sample_id"], "preparation_source": request.source,
                            **({"configured_generation": generation_config.model_dump(mode="json")} if generator else {})})
            result.append({**item.model_dump(exclude_none=item.class_template is None),
                           "issues": question_issues(text, item.object, item.location)})
    if not result:
        raise ValueError("Генератор не создал вопросов. Проверьте шаблоны и настройки.")
    return {"questions": result, "summary": {**summary, "prepared_questions": len(result)},
            "preparation": request.model_dump(mode="json"),
            "generation_settings": generation_config.model_dump(mode="json") if generator else None}
