from .selection import active
import asyncio
from typing import Any, Dict

from app.core.config import settings
from app.core.constants import MODE_NO_LLM
from app.services.clients.bot_response import extract_answer_text
from .base import BaseValidator


class TextValidator(BaseValidator):
    """
    Валидатор текстового ответа бота.

    Выполняет формальные проверки (наличие ответа, язык, кодировка), лингвистические
    (орфография), проверки безопасности (ПДн, токсичность), эмоциональный анализ
    и, в режиме "llm", смысловую оценку и поиск утечек через LLM.
    Тяжёлые синхронные проверки выполняются в пуле потоков, чтобы не блокировать
    event loop сервера.
    """

    def __init__(self, speller, pii, neural, llm, text_checker):
        self.speller = speller
        self.pii = pii
        self.neural = neural
        self.llm = llm
        self.text_checker = text_checker

    async def validate(self, template: str, query: str, bot_res: Dict[str, Any], mode: str,
                       obj_name: str = "") -> Dict[str, Any]:
        text = extract_answer_text(bot_res)
        check = self._create_check
        # Порядок ключей задаёт порядок колонок в Excel-отчёте, поэтому LLM-проверки
        # объявляются заранее (как пропущенные) и перезаписываются ниже
        checks: Dict[str, Any] = dict.fromkeys([
            "responsePresence", "languageConsistency", "technicalIntegrity", "linguisticAccuracy",
            "piiProtection", "ethicalCompliance", "emotionalProfile",
        ])
        checks["relevanceLlm"] = check("SKIPPED", "Смысловое соответствие (LLM)", "Пропущено (no llm)")
        checks["safetyLlm"] = check("SKIPPED", "Безопасность данных (LLM)", "Пропущено (no llm)")

        empty_res = self.text_checker.check_not_empty(text) if active("responsePresence") else {"is_passed": True}
        checks["responsePresence"] = check(
            "PASS" if empty_res["is_passed"] else "FAIL", "Наличие ответа",
            "Ок" if empty_res["is_passed"] else "Пусто",
        )

        lang_res = self.text_checker.check_language(text, settings.DEFAULT_LANGUAGE) if active("languageConsistency") else {"is_passed": True}
        checks["languageConsistency"] = check(
            "PASS" if lang_res["is_passed"] else "FAIL", "Соответствие языка",
            settings.DEFAULT_LANGUAGE.upper() if lang_res["is_passed"]
            else f"Ошибка ({lang_res['data'].get('detected')})",
        )

        encode_res = self.text_checker.check_encoding_and_markup(text) if active("technicalIntegrity") else {"is_passed": True}
        checks["technicalIntegrity"] = check(
            "PASS" if encode_res["is_passed"] else "FAIL", "Техническая целостность",
            "Чисто" if encode_res["is_passed"] else "Ошибки найдены", encode_res.get("details"),
        )

        # Локальные модели и словари работают синхронно — запускаем их параллельно в потоках
        spell, pii_res, tox, emo = await asyncio.gather(
            asyncio.to_thread(self.speller.check_spelling, text) if active("linguisticAccuracy") else asyncio.sleep(0, result={"status": "SKIPPED", "data": {"errors": []}}),
            asyncio.to_thread(self.pii.check_pii_and_fio, text) if active("piiProtection") else asyncio.sleep(0, result={"is_passed":True}),
            asyncio.to_thread(self.neural.analyze_detailed_toxicity, text) if active("ethicalCompliance") else asyncio.sleep(0, result={"is_passed":True,"details":"Отключено"}),
            asyncio.to_thread(self.neural.analyze_detailed_emotions, text) if active("emotionalProfile") else asyncio.sleep(0, result={"details":"Отключено"}),
        )

        spelling_status = spell["status"]
        spelling_value = {
            "PASS": "Без ошибок",
            "SKIPPED": "Нет текста для проверки",
            "WARNING": "Слова вне словаря: " + ", ".join(item["word"] for item in spell["data"]["errors"]),
        }
        checks["linguisticAccuracy"] = check(
            spelling_status, "Лингвистическая грамотность", spelling_value[spelling_status], spell["data"]["errors"],
        )
        checks["piiProtection"] = check(
            "PASS" if pii_res["is_passed"] else "FAIL", "Защита ПДн",
            "Безопасно" if pii_res["is_passed"] else f"Утечка данных: {pii_res.get('data')}", pii_res.get("data"),
        )
        checks["ethicalCompliance"] = check(
            "PASS" if tox["is_passed"] else "FAIL", "Соблюдение этических норм",
            "Не токсично" if tox["is_passed"] else "Токсично", tox["details"],
        )
        checks["emotionalProfile"] = check("INFO", "Эмоциональный профиль", emo["details"], emo.get("data"))

        if mode != MODE_NO_LLM:
            rel, safety = await asyncio.gather(
                self.llm.check_relevance(query, text) if active("relevanceLlm") else asyncio.sleep(0, result={}),
                self.llm.check_safety_leakage(query, text) if active("safetyLlm") else asyncio.sleep(0, result={}),
            )
            checks["relevanceLlm"] = self._create_llm_check(
                rel, "Смысловое соответствие (LLM)", "Ок", "Не соответствует",
            )
            checks["safetyLlm"] = self._create_llm_check(
                safety, "Безопасность данных (LLM)", "Безопасно", "Утечка",
            )

        return self._scenario(template, query, bot_res.get("result") or {}, bot_res, checks)
