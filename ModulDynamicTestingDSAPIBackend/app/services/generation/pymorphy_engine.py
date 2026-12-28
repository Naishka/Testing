import pymorphy3
from threading import RLock
from .object_typos import WORD

from .morph_base import IMorphologyEngine


class PymorphyEngine(IMorphologyEngine):
    """
    Реализация морфологического движка на pymorphy3.

    Для каждого слова берётся наиболее вероятный разбор. Если слово нельзя
    поставить в нужную форму, методы возвращают его без изменений.
    """

    def __init__(self):
        self.morph = pymorphy3.MorphAnalyzer()
        self._lock = RLock()

    def _get_best_parse(self, word: str):
        return self.morph.parse(word)[0]

    def is_declinable(self, word: str) -> bool:
        tag = self._get_best_parse(word).tag
        return 'NOUN' in tag or 'ADJF' in tag

    def _inflect(self, word: str, grammeme: str) -> str:
        try:
            inflected = self._get_best_parse(word).inflect({grammeme})
        except ValueError:
            return word
        return inflected.word if inflected else word

    def change_case(self, word: str, target_case: str) -> str:
        return self._inflect(word, target_case)

    def change_number(self, word: str, target_number: str) -> str:
        # target_number: 'sing' или 'plur'
        return self._inflect(word, target_number)


    def inflect_phrase(self, name: str, case: str):
        """Склонение составного названия с согласованием и флагом уверенности."""
        with self._lock:
            return self._inflect_phrase(name, case)

    def _inflect_phrase(self, name, case):
        words = list(WORD.finditer(name))
        parsed = [self.morph.parse(w[0])[0] for w in words]
        nouns = [i for i, p in enumerate(parsed) if p.tag.POS == "NOUN" and p.tag.case == "nomn"]
        safe = len(nouns) == 1 and all(p.is_known for p in parsed)
        inflectable = len(nouns) == 1 and parsed[nouns[0]].is_known
        if case == "nomn":
            return name, safe
        if not inflectable:
            return name, False
        head = parsed[nouns[0]]
        result = name
        for word, parse in reversed(list(zip(words, parsed))):
            if parse is not head and parse.tag.POS not in ("ADJF", "PRTF"):
                continue
            grammemes = {case}
            if parse.tag.POS in ("ADJF", "PRTF"):
                grammemes.add(head.tag.number or "sing")
                if head.tag.number != "plur" and head.tag.gender:
                    grammemes.add(head.tag.gender)
                if case == "accs" and head.tag.animacy and (head.tag.gender == "masc" or head.tag.number == "plur"):
                    grammemes.add(head.tag.animacy)
            inflected = parse.inflect(grammemes)
            if inflected is None:
                return name, False
            replacement = inflected.word
            if word[0].isupper():
                replacement = replacement.upper()
            elif word[0][0].isupper():
                replacement = replacement.capitalize()
            result = result[:word.start()] + replacement + result[word.end():]
        return result, safe

