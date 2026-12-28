import re
from typing import Any, Dict

from pymorphy3 import MorphAnalyzer
from spellchecker import SpellChecker


class LocalSpellingChecker:
    """
    Локальная проверка орфографии (pyspellchecker, без внешних запросов).

    Учитывает русские словоформы. Слова, которых нет в словарях, возвращает для ручной проверки.
    Метод синхронный: вызывающий код запускает его через asyncio.to_thread.
    """

    MAX_SUGGESTIONS = 3

    def __init__(self):
        self.spell_ru = SpellChecker(language='ru')
        self.spell_en = SpellChecker(language='en')
        self.morph = MorphAnalyzer()

    def check_spelling(self, text: str) -> Dict[str, Any]:
        if not (text and text.strip()):
            return {"test_name": "local_spelling_check", "is_passed": False, "status": "SKIPPED", "data": {"errors": []}}

        words = re.findall(r'\b\w+\b', text.lower())
        # Слова, не найденные в русском словаре, повторно проверяются по английскому
        unknown = self.spell_en.unknown(self.spell_ru.unknown(words))

        unverified = [
            {
                "word": word,
                "suggestions": sorted(self.spell_ru.candidates(word) or self.spell_en.candidates(word) or [])
                [:self.MAX_SUGGESTIONS],
            }
            for word in sorted(unknown)
            if not self.morph.word_is_known(word)
        ]
        return {
            "test_name": "local_spelling_check",
            "is_passed": not unverified,
            "status": "WARNING" if unverified else "PASS",
            "data": {"errors": unverified},
        }
