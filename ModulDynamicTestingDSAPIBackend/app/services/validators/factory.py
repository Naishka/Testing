from typing import Any, Dict, Union

from app.core.constants import ValidatorType
from app.services.validators.base import BaseMultiTurnValidator, BaseValidator
from app.services.validators.image_validator import ImageValidator
from app.services.validators.map_validator import MapValidator
from app.services.validators.multiturn_validator import MultiTurnValidator
from app.services.validators.text_validator import TextValidator


class ValidatorFactory:
    """
    Фабрика валидаторов.

    Валидаторы создаются один раз при инициализации фабрики и затем переиспользуются:
    они не хранят состояния между вызовами, а тяжёлые модели живут в `services`.
    """

    def __init__(self, services: Dict[str, Any]):
        s = services
        self._validators: Dict[ValidatorType, Union[BaseValidator, BaseMultiTurnValidator]] = {
            ValidatorType.TEXT: TextValidator(s['speller'], s['pii'], s['neural'], s['llm'], s['text_checker']),
            ValidatorType.IMAGE: ImageValidator(s['img_checker'], s['nsfw'], s['vlm'], s['text_checker']),
            ValidatorType.MAP: MapValidator(s['img_checker'], s['map_classifier'], s['map_semantic'], s['text_checker']),
            ValidatorType.MULTITURN: MultiTurnValidator(s['llm']),
        }

    def get_validator(self, validator_type: int) -> Union[BaseValidator, BaseMultiTurnValidator]:
        """Метод возвращает валидатор по его типу (см. ValidatorType)."""
        try:
            return self._validators[ValidatorType(validator_type)]
        except ValueError as e:
            raise ValueError(f"Неизвестный тип валидатора: {validator_type}") from e
