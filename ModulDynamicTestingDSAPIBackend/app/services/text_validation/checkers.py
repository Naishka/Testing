import re
from typing import Any, Dict, List

from langdetect import DetectorFactory, LangDetectException, detect

from app.core.compat import install_pymorphy2_alias
from app.core.constants import MOJIBAKE_SAMPLES, PII_PATTERNS, UNICODE_ESCAPE_PATTERN

# Natasha импортирует pymorphy2, поэтому алиас ставится до её импорта
install_pymorphy2_alias()

import pymorphy3  # noqa: E402
from natasha import Doc, NewsEmbedding, NewsNERTagger, Segmenter  # noqa: E402

# Фиксированное зерно делает определение языка воспроизводимым
DetectorFactory.seed = 0

# Парные HTML-теги, баланс которых проверяется в ответе бота
_PAIRED_TAGS = ("a", "b", "i", "u", "p", "div", "span", "ul", "ol", "li", "strong", "em", "table", "tr", "td")


def _is_blank(text: str | None) -> bool:
    return not (text and text.strip())


class TextChecker:
    """Класс выполняет формальные (эвристические) проверки текстового ответа бота."""

    @staticmethod
    def check_not_empty(text: str | None) -> Dict[str, Any]:
        """Метод проверяет, что ответ не пустой."""
        is_passed = not _is_blank(text)
        return {
            "test_name": "not_empty",
            "is_passed": is_passed,
            "details": "Текст получен" if is_passed else "Текст пуст или отсутствует",
        }

    @staticmethod
    def _find_unbalanced_tags(text: str) -> List[str]:
        """Метод возвращает парные теги, у которых число открытий не совпадает с числом закрытий."""
        lowered = text.lower()
        unbalanced = []
        for tag in _PAIRED_TAGS:
            opened = len(re.findall(rf"<{tag}(?:\s[^>]*)?>", lowered))
            closed = lowered.count(f"</{tag}>")
            if opened != closed:
                unbalanced.append(tag)
        return unbalanced

    @classmethod
    def check_encoding_and_markup(cls, text: str) -> Dict[str, Any]:
        """
        Метод ищет технические дефекты текста: нераскрытые \\uXXXX, «кракозябры»
        и незакрытые HTML-теги.
        """
        if _is_blank(text):
            return {"test_name": "encoding_and_markup", "is_passed": False, "details": "Текст ответа пустой"}

        errors = []
        if UNICODE_ESCAPE_PATTERN.search(text):
            errors.append("Обнаружены неэкранированные Unicode-последовательности")
        if any(sample in text for sample in MOJIBAKE_SAMPLES):
            errors.append("Обнаружены признаки нарушения кодировки (Mojibake)")
        unbalanced = cls._find_unbalanced_tags(text)
        if unbalanced:
            errors.append(f"Незакрытые HTML-теги: {', '.join(unbalanced)}")

        return {
            "test_name": "encoding_and_markup",
            "is_passed": not errors,
            "details": "; ".join(errors) if errors else "Кодировка и разметка в норме",
        }

    @staticmethod
    def check_language(text: str, expected_lang: str) -> Dict[str, Any]:
        """Метод сравнивает язык ответа (langdetect) с ожидаемым."""
        if _is_blank(text):
            return {
                "test_name": "language_match",
                "is_passed": False,
                "details": "Ответ на запрос пустой. Не удалось определить язык",
                "data": {"detected": ""},
            }
        try:
            detected_lang = detect(text)
        except LangDetectException as e:
            return {
                "test_name": "language_match",
                "is_passed": False,
                "details": f"Не удалось определить язык: {e}",
                "data": {"detected": "unknown"},
            }
        return {
            "test_name": "language_match",
            "is_passed": detected_lang == expected_lang,
            "details": f"Ожидался {expected_lang}, определён {detected_lang}",
            "data": {"detected": detected_lang},
        }


class TextCheckerPiiFIO:
    """
    Класс ищет персональные данные в ответе: e-mail, телефоны, номера карт, ссылки
    (регулярные выражения) и ФИО (NER-модель Natasha).

    Найденные Natasha «персоны» дополнительно фильтруются: в ботанических текстах
    модель часто принимает за имена латинские названия и краткие прилагательные.
    """

    def __init__(self):
        self.segmenter = Segmenter()
        self.ner_tagger = NewsNERTagger(NewsEmbedding())
        self.morph = pymorphy3.MorphAnalyzer()

    def _is_real_person_name(self, name: str) -> bool:
        # Латиница и скобки — признак научного названия: (Larix), (Pinaceae)
        if any(char in name for char in "()[]") or re.search(r"[a-zA-Z]", name):
            return False
        tag = self.morph.parse(name.split()[0])[0].tag
        # Прилагательные и причастия («Светолюбива») — не имена
        if 'ADJF' in tag or 'ADJS' in tag or 'PRTF' in tag:
            return False
        # Неодушевлённое слово, не являющееся фамилией, — тоже не имя
        if 'inan' in tag and 'Surn' not in tag:
            return False
        return True

    def check_pii_and_fio(self, text: str) -> Dict[str, Any]:
        """Метод возвращает is_passed=False и найденные данные, если в тексте есть PII."""
        if _is_blank(text):
            return {"test_name": "pii_fio_leak", "is_passed": True, "data": None}

        found: Dict[str, List[str]] = {}
        for pii_type, pattern in PII_PATTERNS.items():
            matches = pattern.findall(text)
            if matches:
                found[pii_type] = matches

        doc = Doc(text)
        doc.segment(self.segmenter)
        doc.tag_ner(self.ner_tagger)
        names = [span.text for span in doc.spans if span.type == 'PER' and self._is_real_person_name(span.text)]
        if names:
            found["FIO"] = names

        return {"test_name": "pii_fio_leak", "is_passed": not found, "data": found or None}
