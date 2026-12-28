"""Локальные формулировки и значения полей для фреймов ЭкоАссистента."""
import json
from collections import Counter
from pathlib import Path

from app.models.dataset_model import identity
from app.services.generation.cancellation import check_cancelled
from app.services.generation.labeled_dataset import digest

FRAMES = json.loads(Path(__file__).with_name("classification_frames.json").read_text(encoding="utf-8"))
VERSION = "ecoassistant-classification/1.0"
MODALITIES = {"текст": "text", "изображение": "image", "гео": "map"}

# Словоформы используются в тексте, а нормализованные значения сохраняются в разметке.
BIO = (
    dict(object="байкальская нерпа", accusative="байкальскую нерпу", genitive="байкальской нерпы",
         kind="фауна", season="зима", when="зимой", location="Листвянка", where="возле Листвянки"),
    dict(object="байкальский омуль", accusative="байкальского омуля", genitive="байкальского омуля",
         kind="фауна", season="лето", when="летом", location="Ольхон", where="около Ольхона"),
    dict(object="даурский рододендрон", accusative="даурский рододендрон", genitive="даурского рододендрона",
         kind="флора", season="осень", when="осенью", location="Байкал", where="возле Байкала"),
)
GEO = (
    dict(object="Байкальский музей", genitive="Байкальского музея", location="Листвянка", where="в Листвянке"),
    dict(object="мыс Бурхан", genitive="мыса Бурхан", location="Ольхон", where="на Ольхоне"),
    dict(object="бухта Песчаная", genitive="бухты Песчаной", location="Байкал", where="на Байкале"),
)
LISTS = (
    dict(kind="фауна", category="животные", plural="животных", location="Листвянка", where="в Листвянке",
         rarity="редкие", rarity_genitive="редких", property="редкость",
         season="лето", when="летом", feature="музей", places="музеи", places_genitive="музеев"),
    dict(kind="флора", category="растения", plural="растений", location="Ольхон", where="на Ольхоне",
         rarity="редкие", rarity_genitive="редких", property="редкость",
         season="зима", when="зимой", feature="мыс", places="мысы", places_genitive="мысов"),
    dict(kind="флора", category="растения", plural="растений", location="Байкал", where="около Байкала",
         rarity="краснокнижные", rarity_genitive="краснокнижных", property="красная книга",
         season="весна", when="весной", feature="бухта", places="бухты", places_genitive="бухт"),
)
SERVICES = (
    dict(object="входной билет", property="бронирование", action="забронировать входной билет",
         location="Байкальский музей", where="в Байкальском музее"),
    dict(object="экскурсия", property="запись", action="записаться на экскурсию",
         location="Байкальский заповедник", where="в Байкальском заповеднике"),
    dict(object="входной билет", property="стоимость", action="узнать стоимость входного билета",
         location="музей Тальцы", where="в музее Тальцы"),
)

# Для каждого класса указываем допустимые сочетания значений и формулировки.
TEMPLATES = {
    "О1": (BIO, "Расскажи про {accusative}.", "Дай общее описание {genitive}."),
    "О2": (BIO, "К какому семейству относится {object}?", "Укажи семейство {genitive}."),
    "О3": (BIO, "Покажи фото {genitive} {when}.", "Как выглядит {object} {when} на фотографии?"),
    "О4": (BIO, "Покажи фото {genitive}.", "Можно посмотреть снимок {genitive}?"),
    "О5": (BIO, "Где {where} встречается {object}?", "Покажи на карте места обитания {genitive} {where}."),
    "О6": (BIO, "Покажи на карте общий ареал {genitive}.", "Нужна карта распространения {genitive}."),
    "О7": (LISTS, "Дай список {rarity_genitive} {plural}.", "Какие {rarity} {category} есть в справочнике?"),
    "О8": (LISTS, "Какие {rarity} {category} встречаются {where}?", "Дай список {rarity_genitive} {plural} {where}."),
    "О9": (LISTS, "Покажи фото {rarity_genitive} {plural} {when}.",
           "Найди изображения {rarity_genitive} {plural}, сделанные {when}."),
    "О10": (LISTS, "Какие растения и животные встречаются {where}?", "Расскажи обо всей живой природе {where}."),
    "О11": (LISTS, "Покажи растения и животных {where} на карте.", "Нужна карта всей живой природы {where}."),
    "О12": (LISTS, "Какие {category} встречаются {where}?", "Перечисли, какие {category} есть {where}."),
    "Г1": (GEO, "Что известно про объект «{object}»?", "Дай краткое описание {genitive}."),
    "Г2": (GEO, "Дай описание {genitive} {where}.", "Чем примечателен объект «{object}» {where}?"),
    "Г3": (GEO, "Отметь на карте объект «{object}».", "Покажи местоположение {genitive} на карте."),
    "Г4": (LISTS, "Какие {places} находятся {where}?", "Дай список {places_genitive} {where}."),
    "Г5": (LISTS, "Покажи на карте {places} {where}.", "Отметь все {places} {where} на карте."),
    "Г6": (LISTS, "Дай список всех {places_genitive} из справочника.", "Какие {places} внесены в каталог?"),
    "Г7": (LISTS, "Какие интересные места стоит посетить {where}?", "Подскажи достопримечательности {where}."),
    "У1": (SERVICES, "Как {action}?", "Подскажи, как можно {action}."),
    "У2": (SERVICES, "Как {action} {where}?", "Подскажи, как можно {action} {where}."),
    "У3": (LISTS, "Какие услуги доступны посетителям {where}?", "Перечисли услуги для посетителей {where}."),
}


def classification_catalog():
    return [{"code": code, "description": frame["description"], "samples": classification_size([code])}
            for code, frame in FRAMES.items()]


def classification_size(codes):
    size = 0
    for code in codes:
        bindings, *patterns = TEMPLATES[code]
        size += len(bindings) * len(patterns)
    return size


def expected_slots(code, values):
    frame = FRAMES[code]
    available = {
        "OBJECT_TYPE": values.get("kind"), "OBJECT_NAME": values.get("object"),
        "LOCATION": values.get("location"), "PROPERTY": "семейство" if code == "О2" else values.get("property"),
        "FEATURE": values.get("season") if code in ("О3", "О9") else values.get("feature"),
        "IS_FOLLOWUP": False,
        **frame["fixed"],
    }
    return {name: available[name] for name in frame["slots"]}


def generate_classification_pairs(request, progress=None, cancel_control=None):
    rows = {}
    conflicts = set()
    duplicates = 0
    for index, code in enumerate(request.classification_classes, 1):
        bindings, *patterns = TEMPLATES[code]
        for values in bindings:
            slots = expected_slots(code, values)
            expected = {
                "object": slots.get("OBJECT_NAME"),
                "modality": MODALITIES.get(slots.get("MODALITY")),
                "attributes": {"Сезон": slots["FEATURE"]} if code in ("О3", "О9") else {},
                "class_template": code,
                "classification_slots": slots,
            }
            group = identity(expected["object"] or slots.get("LOCATION") or f"{code} {slots.get('FEATURE', '')}")
            for number, pattern in enumerate(patterns, 1):
                check_cancelled(cancel_control)
                question = pattern.format(**values)
                key = identity(question)
                if key in conflicts:
                    continue
                if key in rows:
                    if rows[key]["expected"] == expected:
                        duplicates += 1
                    else:
                        del rows[key]
                        conflicts.add(key)
                    continue
                rows[key] = {
                    "sample_id": digest([VERSION, question, expected])[:24],
                    "input": question, "expected": expected, "group_id": digest(group)[:16],
                    "review_status": "pending", "training_ready": False,
                    "provenance": {
                        "template_id": f"{code}-{number}", "template": pattern,
                        "method": "template", "method_name": "Шаблон классификации", "method_id": 1,
                        "mode": "classification", "generator_version": VERSION, "operations": [],
                    },
                }
        if progress:
            progress(index, len(request.classification_classes))

    check_cancelled(cancel_control)
    samples = list(rows.values())
    groups = sorted({row["group_id"] for row in samples})
    holdout = max(1, len(groups) // 10) if len(groups) >= 3 else 0
    splits = {group: ("test" if index < holdout else "validation" if index < holdout * 2 else "train")
              for index, group in enumerate(groups)}
    for row in samples:
        row["split"] = splits[row["group_id"]]
    return samples, {
        "schema_version": "local-labeled-dataset/1.0", "generator_version": VERSION,
        "request_digest": digest(request.model_dump(mode="json")), "samples": len(samples),
        "objects": len({row["expected"]["object"] for row in samples if row["expected"]["object"]}),
        "by_class": dict(Counter(row["expected"]["class_template"] for row in samples)),
        "by_modality": dict(Counter(row["expected"]["modality"] or "none" for row in samples)),
        "by_split": dict(Counter(row["split"] for row in samples)),
        "by_method": {"template": len(samples)}, "duplicates_removed": duplicates,
        "ambiguous_inputs_removed": len(conflicts), "manual_review_required": True,
    }
