from .selection import active, filter_checks
import logging
from typing import Any, Dict, List

from .metadata_base import IMetadataChecker

logger = logging.getLogger(__name__)


class MetadataValidator:
    """
    Композит, который запускает все чекеры метаданных и объединяет их результаты
    в словарь checks (ключ — id проверки). Сбой одного чекера не мешает остальным.
    """

    def __init__(self, checkers: List[IMetadataChecker]):
        self.checkers = checkers

    async def get_metadata_checks(self, bot_res: Dict[str, Any], query: str, obj_name: str | None, mode: str = "llm") -> Dict[str, Any]:
        context = {"query": query, "obj_name": obj_name, "mode": mode}
        all_checks: Dict[str, Any] = {}
        for checker in self.checkers:
            ids = {"RecognitionChecker": ["slot_entity_match", "modality_recognition"], "RetrievalChecker": ["retrieval_grounding", "db_object_linking"], "MultimediaSyncChecker": ["resource_id_sync"], "PerformanceChecker": ["sla_latency"], "SemanticsChecker": ["polite_no_data_response"]}.get(type(checker).__name__)
            if ids and not any(active(key) for key in ids):
                for key in ids:
                    all_checks[key] = {"status": "SKIPPED", "displayName": key, "value": "Отключено пользователем"}
                continue
            try:
                results = await checker.check(bot_res, context)
            except Exception as e:
                logger.warning("Чекер метаданных %s упал: %s", checker.__class__.__name__, e)
                continue
            for res in results:
                all_checks[res["id"]] = {
                    "status": res["status"],
                    "displayName": res["displayName"],
                    "value": res["value"],
                    "details": res.get("details"),
                }
        return filter_checks(all_checks)
