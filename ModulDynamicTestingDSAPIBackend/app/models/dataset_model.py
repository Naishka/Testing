"""Внутренний формат размеченных примеров; не контракт внешней команды обучения."""
import re
from string import Formatter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Modality = Literal["text", "image", "map"]
Case = Literal["nomn", "gent", "datv", "accs", "ablt", "loct"]


def identity(value: str) -> str:
    return " ".join(value.casefold().replace("ё", "е").split())


def clean_name(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise ValueError("Название должно содержать от 1 до 160 символов")
    if any(ord(c) < 32 for c in value) or not re.search(r"[а-яёa-z]", value, re.I):
        raise ValueError("Название должно содержать буквы и не содержать управляющих символов")
    return " ".join(value.split())


class DatasetObject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    aliases: list[str] = Field(default_factory=list)

    _name = field_validator("name")(clean_name)

    @field_validator("aliases")
    @classmethod
    def valid_aliases(cls, value):
        return list(dict.fromkeys(clean_name(item) for item in value))


class AttributeValue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    value: str
    _text = field_validator("text", "value")(clean_name)


class DatasetAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    modality: Modality
    case: Case = "nomn"
    forms: list[str] = Field(min_length=1)
    preposition: str = Field(default="", max_length=40)
    punctuation: Literal[".", "?"] = "."

    @field_validator("forms")
    @classmethod
    def clean_forms(cls, values):
        return list(dict.fromkeys(clean_name(v) for v in values))

    @field_validator("forms", "preposition")
    @classmethod
    def no_placeholders(cls, value):
        for item in value if isinstance(value, list) else [value]:
            if any(c in item for c in "{}\r\n"):
                raise ValueError("Действие и предлог не должны содержать скобки или переносы строк")
        return value


def default_actions():
    return [DatasetAction(id="describe", modality="text", case="loct", forms=["Расскажи", "Сообщи"], preposition="о"),
            DatasetAction(id="information", modality="text", case="loct", forms=["Что известно"], preposition="о", punctuation="?"),
            DatasetAction(id="show", modality="image", case="accs", forms=["Покажи", "Отобрази"]),
            DatasetAction(id="appearance", modality="image", forms=["Как выглядит"], punctuation="?"),
            DatasetAction(id="location", modality="map", forms=["Где встречается"], punctuation="?"),
            DatasetAction(id="map", modality="map", case="accs", forms=["Покажи", "Отобрази"], preposition="на карте")]


class AttributeGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    values: list[str | AttributeValue] = Field(min_length=1)
    _name = field_validator("name")(clean_name)

    @field_validator("values")
    @classmethod
    def valid_values(cls, value):
        result = [clean_name(item) if isinstance(item, str) else item for item in value]
        if len({identity(item if isinstance(item, str) else item.text) for item in result}) != len(result):
            raise ValueError("Значения признака не должны повторяться")
        return result


class DatasetTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,60}$")
    modality: Modality
    text: str = Field(min_length=3, max_length=400)
    case: Case = "nomn"
    alternate: str | None = Field(default=None, max_length=400)

    @field_validator("text", "alternate")
    @classmethod
    def placeholders(cls, value):
        if value is None:
            return value
        fields = []
        try:
            for _, field, fmt, conversion in Formatter().parse(value):
                if field is not None:
                    if field not in ("object", "attributes") or fmt or conversion:
                        raise ValueError("Разрешены только {object} и {attributes}")
                    fields.append(field)
        except (ValueError, KeyError) as exc:
            raise ValueError("Шаблон должен содержать {object}; дополнительно допустим {attributes}") from exc
        if fields.count("object") != 1 or fields.count("attributes") > 1:
            raise ValueError("Укажите один {object} и не более одного {attributes}")
        if any(ord(c) < 32 for c in value):
            raise ValueError("Шаблон должен занимать одну строку")
        return value


def default_templates():
    return [
        DatasetTemplate(id="describe", modality="text", case="loct",
                        text="Расскажи о {object}{attributes}.", alternate="О {object}{attributes} расскажи."),
        DatasetTemplate(id="information", modality="text", case="loct",
                        text="Что известно о {object}{attributes}?", alternate="О {object}{attributes} что известно?"),
        DatasetTemplate(id="show", modality="image", case="accs",
                        text="Покажи {object}{attributes}.", alternate="{object}{attributes} покажи."),
        DatasetTemplate(id="appearance", modality="image", case="nomn",
                        text="Как выглядит {object}{attributes}?", alternate="{object}{attributes} как выглядит?"),
        DatasetTemplate(id="location", modality="map", case="nomn",
                        text="Где встречается {object}{attributes}?", alternate="{object}{attributes} где встречается?"),
        DatasetTemplate(id="map", modality="map", case="accs",
                        text="Покажи на карте {object}{attributes}.", alternate="На карте покажи {object}{attributes}."),
    ]


DEMO_OBJECTS = ["Осина", "Берёза повислая", "Лиственница сибирская", "Сосна обыкновенная",
                "Ель сибирская", "Пихта сибирская", "Кедр сибирский", "Рябина сибирская",
                "Ива", "Черёмуха", "Шиповник", "Брусника", "Черника", "Голубика", "Бадан",
                "Эдельвейс", "Рододендрон даурский", "Чабрец", "Крапива", "Одуванчик"]


class DatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(default="Новый датасет", min_length=1, max_length=100)
    objects: list[DatasetObject] = Field(min_length=1)
    mode: Literal["phrases", "objects"] = "phrases"
    object_cases: list[Case] = Field(default_factory=lambda: ["nomn"], min_length=1, max_length=6)
    use_actions: bool = False
    actions: list[DatasetAction] = Field(default_factory=default_actions, min_length=1)
    modalities: list[Modality] = Field(default_factory=lambda: ["text", "image", "map"], min_length=1, max_length=3)
    templates: list[DatasetTemplate] = Field(default_factory=default_templates, min_length=1)
    word_order: bool = True
    use_aliases: bool = False
    typos_enabled: bool = False
    typos_per_phrase: int = Field(default=1, ge=1, strict=True)
    typo_count: int = Field(default=1, ge=1, le=2, strict=True)
    typo_target: Literal["all", "object", "outside_object"] = "all"
    typo_operations: list[Literal["delete_letter", "transpose_letters", "repeat_letter", "keyboard_substitution", "phonetic_substitution", "insert_letter"]] | None = Field(default=None, min_length=1, max_length=6)
    include_attributes: bool = False
    attribute_groups: list[AttributeGroup] = Field(default_factory=list)
    seed: int = Field(default=42, ge=0, le=2147483647, strict=True)

    @field_validator("objects", mode="before")
    @classmethod
    def string_objects(cls, value):
        if isinstance(value, list):
            return [{"name": item} if isinstance(item, str) else item for item in value]
        return value

    @model_validator(mode="after")
    def bounded_and_unambiguous(self):
        if len(set(self.object_cases)) != len(self.object_cases):
            raise ValueError("Падежи не должны повторяться")
        if len({a.id for a in self.actions}) != len(self.actions):
            raise ValueError("Идентификаторы действий не должны повторяться")
        if self.mode == "objects" and self.include_attributes:
            raise ValueError("В режиме названий отключите признаки фраз")
        if self.mode == "objects" and self.typos_enabled and self.typo_target == "outside_object":
            raise ValueError("В режиме названий опечатки возможны только в названии")
        names = {}
        for obj in self.objects:
            for form in [obj.name, *obj.aliases]:
                key = identity(form)
                if key in names and names[key] != identity(obj.name):
                    raise ValueError("Одно название/синоним не может относиться к разным объектам")
                names[key] = identity(obj.name)
        if len({identity(o.name) for o in self.objects}) != len(self.objects):
            raise ValueError("Исходные объекты не должны повторяться")
        if len({t.id for t in self.templates}) != len(self.templates):
            raise ValueError("Идентификаторы шаблонов не должны повторяться")
        if len(set(self.modalities)) != len(self.modalities):
            raise ValueError("Модальности не должны повторяться")
        if len({identity(g.name) for g in self.attribute_groups}) != len(self.attribute_groups):
            raise ValueError("Названия групп признаков не должны повторяться")
        if self.include_attributes and not self.attribute_groups:
            raise ValueError("Добавьте группы признаков или отключите их использование")
        if not self.active_templates():
            raise ValueError("Для выбранных модальностей нет шаблонов")
        if self.include_attributes and any("{attributes}" not in t.text or (self.word_order and t.alternate and "{attributes}" not in t.alternate) for t in self.active_templates()):
            raise ValueError("Для генерации с признаками добавьте {attributes} во все используемые шаблоны")
        return self

    def active_templates(self):
        if self.mode == "objects":
            return [DatasetTemplate(id="object_" + case, modality="text", case=case, text="{object}") for case in self.object_cases]
        if self.use_actions:
            templates = []
            for action in self.actions:
                if action.modality not in self.modalities:
                    continue
                for i, form in enumerate(action.forms):
                    prefix = " ".join(filter(None, [form, action.preposition]))
                    suffix = " ".join(filter(None, [action.preposition, "{object}{attributes}", form.lower()]))
                    templates.append(DatasetTemplate(id=f"action_{action.id}_{i}", modality=action.modality,
                        case=action.case, text=prefix + " {object}{attributes}" + action.punctuation,
                        alternate=suffix + action.punctuation))
            return templates
        return [t for t in self.templates if t.modality in self.modalities]

    def upper_bound(self):
        forms = sum(1 + (len(o.aliases) if self.use_aliases else 0) for o in self.objects)
        patterns = sum(1 + bool(self.word_order and t.alternate) for t in self.active_templates())
        combinations = 1
        if self.include_attributes:
            for group in self.attribute_groups:
                combinations *= 1 + len(group.values)
        return forms * patterns * combinations * (1 + (self.typos_per_phrase if self.typos_enabled else 0))


class ClassificationDatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["classification"]
    name: str = Field(default="Вопросы по классам ЭкоАссистента", min_length=1, max_length=100)
    classification_classes: list[str] = Field(min_length=1)

    @field_validator("classification_classes")
    @classmethod
    def known_classes(cls, codes):
        from app.services.generation.classification_pairs import FRAMES

        if len(set(codes)) != len(codes) or set(codes).difference(FRAMES):
            raise ValueError("Выберите известные классы ЭкоАссистента без повторов")
        return codes

    def upper_bound(self):
        from app.services.generation.classification_pairs import classification_size

        return classification_size(self.classification_classes)


DatasetGenerationRequest = DatasetRequest | ClassificationDatasetRequest


class Prediction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sample_id: str = Field(pattern=r"^[a-f0-9]{24}$")
    object: str | None = Field(default=None, max_length=160)
    modality: Modality | None = None
    attributes: dict[str, str] | None = None

    @field_validator("attributes")
    @classmethod
    def bounded_attributes(cls, value):
        if value is not None and (any(len(k) > 160 or len(v) > 160 for k, v in value.items())):
            raise ValueError("Некорректные признаки распознавания")
        return value


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    predictions: list[Prediction] = Field(min_length=1)
    fields: list[Literal["object", "modality", "attributes"]] = Field(default_factory=lambda: ["object", "modality", "attributes"], min_length=1, max_length=3)

    @model_validator(mode="after")
    def no_duplicates(self):
        if len({p.sample_id for p in self.predictions}) != len(self.predictions):
            raise ValueError("Повторяющиеся sample_id в результатах распознавания")
        if len(set(self.fields)) != len(self.fields):
            raise ValueError("Поля сравнения не должны повторяться")
        return self
