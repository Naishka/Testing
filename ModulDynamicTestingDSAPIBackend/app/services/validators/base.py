from .selection import filter_checks
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Union

# Валидатор возвращает один сценарий (текст) или список (по одному на картинку/карту)
ValidationResult = Union[Dict[str, Any], List[Dict[str, Any]]]


class CheckBuilderMixin:
    """Примесь с общими методами построения результатов проверок."""

    @staticmethod
    def _create_check(status: str, display_name: str, value: Any, details: Any = None) -> Dict[str, Any]:
        """Метод возвращает результат одной проверки в едином формате отчёта."""
        return {"status": status, "displayName": display_name, "value": value, "details": details}

    def _create_llm_check(self, result, name, passed_value, failed_value):
        if result.get("error"):
            return self._create_check("SKIPPED", name, "Оценка недоступна", result.get("reasoning"))
        passed = bool(result.get("is_passed"))
        return self._create_check("PASS" if passed else "FAIL", name,
                                  passed_value if passed else failed_value, result.get("reasoning"))

    @staticmethod
    def _scenario(template: str, query: str, bot_response: Any, full_response: Any,
                  checks: Dict[str, Any]) -> Dict[str, Any]:
        """Метод собирает сценарий отчёта: метаданные запроса и набор проверок."""
        return {
            "metadata": {
                "template": template,
                "generatedQuestion": query,
                "botResponse": bot_response,
                "fullBotResponse": full_response,
            },
            "checks": filter_checks(checks),
        }


class BaseValidator(CheckBuilderMixin, ABC):
    """Интерфейс валидатора одиночного вопроса (текст, изображение, карта)."""

    @abstractmethod
    async def validate(self, template: str, query: str, bot_res: Dict[str, Any], mode: str,
                       obj_name: str = "") -> ValidationResult:
        """
        Метод проверяет ответ бота `bot_res` на вопрос `query`.
        `mode` == "no llm" отключает проверки с обращением к LLM/VLM.
        """


class BaseMultiTurnValidator(CheckBuilderMixin, ABC):
    """Интерфейс валидатора многоактового диалога."""

    @abstractmethod
    async def validate_chain(self, template: str, dialog_history: List[Dict[str, Any]], mode: str) -> Dict[str, Any]:
        """
        Метод проверяет уже проведённый диалог.
        `dialog_history` — список шагов вида {"query": str, "bot_res": dict}.
        """
