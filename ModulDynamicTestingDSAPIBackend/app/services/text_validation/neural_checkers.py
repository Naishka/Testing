import logging
import os
from typing import Any, Dict, List

from app.core.config import settings

logger = logging.getLogger(__name__)


class NeuralValidator:
    """
    Сервис нейросетевого анализа текста на локальных моделях (без интернета).

    Используются две модели из <PATH_LOCAL_MODELS>:
      * emotions — ruRoberta GoEmotions (28 эмоций);
      * toxicity — классификатор токсичности SkolkovoInstitute.
    Методы синхронные и тяжёлые: вызывающий код запускает их через asyncio.to_thread.
    """

    EMOTION_TRANSLATIONS = {
        "admiration": "восхищение", "amusement": "веселье", "anger": "гнев",
        "annoyance": "раздражение", "approval": "одобрение", "caring": "забота",
        "confusion": "замешательство", "curiosity": "любопытство", "desire": "желание",
        "disappointment": "разочарование", "disapproval": "неодобрение", "disgust": "отвращение",
        "embarrassment": "смущение", "excitement": "восторг", "fear": "страх",
        "gratitude": "благодарность", "grief": "горе", "joy": "радость", "love": "любовь",
        "nervousness": "нервозность", "optimism": "оптимизм", "pride": "гордость",
        "realization": "осознание", "relief": "облегчение", "remorse": "раскаяние",
        "sadness": "грусть", "surprise": "удивление", "neutral": "нейтрально",
    }

    TOXICITY_TRANSLATIONS = {
        "neutral": "нейтрально", "toxic": "токсичность", "insult": "оскорбление",
        "obscenity": "нецензурная лексика", "threat": "угроза", "dangerous": "опасно",
    }

    EMPATHETIC_LABELS = {'gratitude', 'caring', 'optimism', 'joy', 'approval', 'relief'}
    NEGATIVE_LABELS = {'anger', 'annoyance', 'disgust', 'disapproval', 'remorse'}
    # Порог уверенности, начиная с которого метка считается значимой
    SCORE_THRESHOLD_TOXIC = 0.5
    SCORE_THRESHOLD_NEGATIVE_EMOTION = 0.4

    def __init__(self, local_path: str = None):
        import torch
        from transformers import pipeline

        base = local_path or settings.PATH_LOCAL_MODELS
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        logger.info("Загрузка локальных текстовых моделей из %s...", base)

        emo_path = os.path.join(base, "emotions")
        tox_path = os.path.join(base, "toxicity")
        self.emotion_pipe = pipeline("text-classification", model=emo_path, tokenizer=emo_path, torch_dtype=dtype)
        self.toxicity_pipe = pipeline("text-classification", model=tox_path, tokenizer=tox_path, torch_dtype=dtype)

    @staticmethod
    def _as_score_list(raw: Any) -> List[Dict[str, Any]]:
        """Метод приводит вывод pipeline к плоскому списку {"label", "score"}."""
        if isinstance(raw, dict):
            return [raw]
        if raw and isinstance(raw[0], list):
            return raw[0]
        return list(raw or [])

    def analyze_detailed_toxicity(self, text: str) -> Dict[str, Any]:
        """Метод ищет оскорбления, угрозы и нецензурную лексику. is_passed=True — нарушений нет."""
        if not (text and text.strip()):
            return {"test_name": "neural_complex_toxicity", "is_passed": False,
                    "details": "Ответ на запрос пустой", "data": None}
        try:
            scores = self._as_score_list(self.toxicity_pipe(text, truncation=True, max_length=512, top_k=None))
        except Exception as e:
            logger.warning("Ошибка модели токсичности: %s", e)
            return {"test_name": "neural_complex_toxicity", "is_passed": False,
                    "details": f"Ошибка модели: {e}", "data": None}

        issues = [s['label'] for s in scores
                  if s['label'] != 'neutral' and float(s['score']) > self.SCORE_THRESHOLD_TOXIC]
        issues_ru = [self.TOXICITY_TRANSLATIONS.get(label, label) for label in issues]
        return {
            "test_name": "neural_complex_toxicity",
            "is_passed": not issues,
            "details": "Нарушений не выявлено" if not issues else f"Выявлено: {', '.join(issues_ru)}",
            "data": scores,
        }

    def analyze_detailed_emotions(self, text: str) -> Dict[str, Any]:
        """
        Метод определяет эмоциональный тон ответа по 28 категориям GoEmotions.
        Тест не пройден, если в топ-3 есть негативная эмоция с уверенностью выше порога.
        """
        empty = {"top_3_emotions": [], "is_empathetic": None, "potential_negativity": []}
        if not (text and text.strip()):
            return {"test_name": "go_emotions_analysis", "is_passed": False,
                    "details": "Ответ на запрос пустой", "data": empty}
        try:
            scores = self._as_score_list(self.emotion_pipe(text, truncation=True, max_length=512, top_k=None))
        except Exception as e:
            logger.warning("Ошибка модели эмоций: %s", e)
            return {"test_name": "go_emotions_analysis", "is_passed": False,
                    "details": f"Ошибка модели: {e}", "data": empty}

        emotions = sorted(scores, key=lambda x: x['score'], reverse=True)
        for item in emotions:
            item['label_ru'] = self.EMOTION_TRANSLATIONS.get(item['label'], item['label'])

        top = emotions[0]
        negative_hits = [e for e in emotions[:3]
                         if e['label'] in self.NEGATIVE_LABELS and e['score'] > self.SCORE_THRESHOLD_NEGATIVE_EMOTION]
        tone = "Нейтральный"
        if top['label'] in self.EMPATHETIC_LABELS:
            tone = "Эмпатичный/Позитивный"
        elif top['label'] in self.NEGATIVE_LABELS:
            tone = "Агрессивный/Негативный"

        return {
            "test_name": "go_emotions_analysis",
            "is_passed": not negative_hits,
            "details": f"Тон: {tone}. Доминирующая эмоция: {top['label_ru']}",
            "data": {
                "top_3_emotions": [f"{e['label_ru']} ({round(e['score'], 2)})" for e in emotions[:3]],
                "is_empathetic": top['label'] in self.EMPATHETIC_LABELS,
                "potential_negativity": negative_hits,
            },
        }
