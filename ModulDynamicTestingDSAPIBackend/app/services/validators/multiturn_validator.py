from .selection import active
from typing import Any, Dict, List

from app.core.constants import MODE_NO_LLM
from app.services.clients.bot_response import dig, extract_answer_text
from .base import BaseMultiTurnValidator

# Сколько символов ответа бота на каждом шаге попадает в отчёт и в промпт LLM
_TURN_PREVIEW_LENGTH = 150


class MultiTurnValidator(BaseMultiTurnValidator):
    """
    Валидатор многоактовых диалогов.

    Проверяет, что NLU бота сохранил сущность первого шага до последнего
    (удержание контекста), и в режиме "llm" — логическую связность диалога.
    """

    def __init__(self, llm_service):
        self.llm = llm_service

    @staticmethod
    def _first_synonym(bot_res: Dict[str, Any]) -> str:
        """Метод возвращает первое русское название объекта, распознанное NLU бота."""
        synonyms = dig(bot_res, "search", "object_criteria", "name_synonyms", "ru")
        if isinstance(synonyms, list) and synonyms:
            return str(synonyms[0] or "")
        return ""

    @staticmethod
    def _format_history(dialog_history: List[Dict[str, Any]]) -> str:
        lines = []
        for i, turn in enumerate(dialog_history, start=1):
            bot_text = extract_answer_text(turn["bot_res"])[:_TURN_PREVIEW_LENGTH]
            lines.append(f"Шаг {i} | Пользователь: {turn['query']}\nШаг {i} | Бот: {bot_text}...\n")
        return "\n".join(lines)

    def _check_context_retention(self, dialog_history: List[Dict[str, Any]]) -> Dict[str, Any]:
        first_obj = self._first_synonym(dialog_history[0]["bot_res"])
        last_obj = self._first_synonym(dialog_history[-1]["bot_res"])
        if not first_obj:
            return self._create_check("FAIL", "Удержание контекста (NLU Slots)",
                                      "Сущность не распознана в 1 акте", "Поле name_synonyms бота пустое")
        is_retained = first_obj == last_obj
        return self._create_check(
            "PASS" if is_retained else "FAIL", "Удержание контекста (NLU Slots)",
            "✅ Сохранен" if is_retained else "❌ Потерян",
            f"Акт 1: '{first_obj}' -> Акт {len(dialog_history)}: '{last_obj}'",
        )

    async def validate_chain(self, template: str, dialog_history: List[Dict[str, Any]], mode: str) -> Dict[str, Any]:
        history_text = self._format_history(dialog_history)
        checks = {
            "contextRetentionNLU": self._check_context_retention(dialog_history) if active("contextRetentionNLU") else self._create_check("SKIPPED", "Удержание контекста", "Отключено"),
            "dialogueCoherenceLLM": self._create_check("SKIPPED", "Логическая связность (LLM)", "Пропущено (no llm)"),
        }

        if mode != MODE_NO_LLM and active("dialogueCoherenceLLM"):
            system_prompt = (
                "Ты эксперт по тестированию чат-ботов. Проанализируй историю многошагового диалога. "
                "Оцени, не потерял ли бот контекст (тему) разговора на последних шагах при ответе "
                "на уточняющие вопросы (например, с местоимениями он/она/где).\n"
                'Ответь строго в JSON: {"is_passed": true/false, "reasoning": "почему"}'
            )
            eval_res = await self.llm.analyze_text(system_prompt, history_text)
            checks["dialogueCoherenceLLM"] = self._create_llm_check(
                eval_res, "Логическая связность (LLM)", "✅ Логично", "❌ Сбой логики",
            )

        return self._scenario(
            template, "Многоактовый сценарий", history_text,
            [{"query": t["query"], "response": t["bot_res"]} for t in dialog_history],
            checks,
        )
