from typing import Any, Dict, Tuple

from app.core.constants import CATEGORY_BY_VALIDATOR, MULTITURN_SEPARATOR, ValidatorType
from app.services.clients.bot_response import dig

_MAP_QUERY_KEYWORDS = ("где", "на карте", "координаты", "маршрут")
_IMAGE_QUERY_KEYWORDS = ("фото", "покажи", "выглядит", "картинка", "изображение")


class ModalityDetector:
    """
    Сервис определяет модальность ответа бота, чтобы выбрать подходящий валидатор.

    Приоритет признаков: многоактовость запроса -> модальность из NLU (slots.modality)
    -> фактический контент (карта/картинки) -> ключевые слова в вопросе -> текст.
    """

    @staticmethod
    def _result(validator_type: ValidatorType) -> Tuple[str, int]:
        return CATEGORY_BY_VALIDATOR[validator_type], int(validator_type)

    @classmethod
    def detect(cls, bot_res: Dict[str, Any], query: str) -> Tuple[str, int]:
        """Метод возвращает пару (ключ категории в отчёте, тип валидатора)."""
        if MULTITURN_SEPARATOR in query:
            return cls._result(ValidatorType.MULTITURN)

        modality_slot = str(dig(bot_res, "slots", "modality", default="")).lower()
        if "гео" in modality_slot or "карт" in modality_slot:
            return cls._result(ValidatorType.MAP)
        if "изображен" in modality_slot or "фото" in modality_slot:
            return cls._result(ValidatorType.IMAGE)

        if bot_res.get("static_map") or bot_res.get("interactive_map"):
            return cls._result(ValidatorType.MAP)
        images = dig(bot_res, "result", "images")
        if isinstance(images, list) and images:
            return cls._result(ValidatorType.IMAGE)

        query_lower = query.lower()
        if any(kw in query_lower for kw in _MAP_QUERY_KEYWORDS):
            return cls._result(ValidatorType.MAP)
        if any(kw in query_lower for kw in _IMAGE_QUERY_KEYWORDS):
            return cls._result(ValidatorType.IMAGE)

        return cls._result(ValidatorType.TEXT)
