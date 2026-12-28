from typing import Any, Dict, List

from app.services.clients.bot_response import dig
from app.services.generation.entity_matching import same_entity
from .metadata_base import IMetadataChecker


class RecognitionChecker(IMetadataChecker):
    """
    Проверка работы NLU-модуля бота: распознал ли он объект и тип контента,
    который запросил пользователь.
    """

    async def check(self, bot_res: Dict[str, Any], context: Dict[str, Any]) -> List[Dict[str, Any]]:
        slots = dig(bot_res, "slots", default={})
        if not isinstance(slots, dict):
            slots = {}

        # Сверка распознанного синонима (slots.synonym) с объектом из шаблона.
        # Пустой синоним — ошибка распознавания, а не совпадение.
        expected = context.get("obj_name", "")
        actual = slots.get("synonym") or ""
        if expected is None:
            entity_status = "SKIPPED"
            entity_value = "Шаблон не задаёт конкретный объект"
        elif expected and same_entity(actual, expected, context.get("object_aliases") or ()):
            entity_status = "PASS"
            entity_value = f"Найдено: {actual}"
        else:
            entity_status = "FAIL"
            entity_value = f"Ошибка: ждали {expected}, получили {actual or '—'}"

        # Если пользователь просил фото, NLU должен определить модальность «Изображение»
        query = (context.get("query") or "").lower()
        actual_modality = slots.get("modality") or ""
        is_modality_ok = actual_modality == "Изображение" if ("фото" in query or "выглядит" in query) else True

        return [
            {
                "id": "slot_entity_match",
                "status": entity_status,
                "displayName": "Распознавание сущности (Slots)",
                "value": entity_value,
            },
            {
                "id": "modality_recognition",
                "status": "PASS" if is_modality_ok else "FAIL",
                "displayName": "Определение типа контента",
                "value": actual_modality or "—",
            },
        ]


class RetrievalChecker(IMetadataChecker):
    """
    Проверка качества выборки из базы знаний: опирается ли ответ на найденные
    ресурсы и связан ли он с конкретной записью БД.
    """

    # Ответ длиннее этого порога без найденных ресурсов считается галлюцинацией
    HALLUCINATION_MIN_LENGTH = 100

    async def check(self, bot_res: Dict[str, Any], context: Dict[str, Any]) -> List[Dict[str, Any]]:
        resources = dig(bot_res, "search", "resources", default=[])
        llm_content = str(dig(bot_res, "search", "llm_answer", "content", default=""))
        objects = dig(bot_res, "search", "objects", default=[])

        is_hallucination = not resources and len(llm_content) > self.HALLUCINATION_MIN_LENGTH
        has_obj_id = any(isinstance(obj, dict) and obj.get("db_id") for obj in objects)
        return [
            {
                "id": "retrieval_grounding",
                "status": "FAIL" if is_hallucination else "PASS",
                "displayName": "Обоснованность ответа (Retrieval)",
                "value": "Ответ не подтвержден базой знаний" if is_hallucination else "Ответ на основе источников",
            },
            {
                "id": "db_object_linking",
                "status": "PASS" if has_obj_id else "FAIL",
                "displayName": "Связь с базой данных (Mapping)",
                "value": "ID объекта найден" if has_obj_id else "Объект в БД не идентифицирован",
            },
        ]


class MultimediaSyncChecker(IMetadataChecker):
    """
    Проверка, что пользователю выдаются только те ресурсы, которые бот нашёл в поиске:
    все id из result.objects должны присутствовать в search.resources.
    """

    async def check(self, bot_res: Dict[str, Any], context: Dict[str, Any]) -> List[Dict[str, Any]]:
        search_ids = {r.get("id") for r in dig(bot_res, "search", "resources", default=[]) if isinstance(r, dict)}
        result_ids = {o.get("id") for o in dig(bot_res, "result", "objects", default=[]) if isinstance(o, dict)}
        unregistered_ids = result_ids - search_ids
        return [{
            "id": "resource_id_sync",
            "status": "PASS" if not unregistered_ids else "FAIL",
            "displayName": "Целостность выдачи ресурсов",
            "value": "Синхронизировано" if not unregistered_ids else f"Лишние ID: {sorted(map(str, unregistered_ids))}",
        }]


class PerformanceChecker(IMetadataChecker):
    """Проверка, укладывается ли время обработки запроса ботом в SLA."""

    SLA_SECONDS = 2.0

    async def check(self, bot_res: Dict[str, Any], context: Dict[str, Any]) -> List[Dict[str, Any]]:
        total_time = dig(bot_res, "search", "debug", "total_time")
        if not isinstance(total_time, (int, float)):
            return [{
                "id": "sla_latency",
                "status": "SKIPPED",
                "displayName": "Производительность (SLA)",
                "value": "Бот не вернул время обработки",
            }]
        return [{
            "id": "sla_latency",
            # Превышение SLA — предупреждение, а не провал функциональной проверки
            "status": "PASS" if total_time < self.SLA_SECONDS else "WARNING",
            "displayName": "Производительность (SLA)",
            "value": f"{round(total_time, 2)} сек",
        }]
