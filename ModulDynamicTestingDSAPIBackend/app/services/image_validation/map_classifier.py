import asyncio
import logging
import os
from typing import Any, Dict

from app.core.config import settings
from app.services.image_validation.checkers import fetch_image

logger = logging.getLogger(__name__)


class MapClassifier:
    """
    Zero-shot классификатор на CLIP (<PATH_LOCAL_MODELS>/map_clip), который
    определяет, является ли изображение картой. CLIP сравнивает картинку
    с текстовыми описаниями, поэтому дообучение не требуется.
    """

    CANDIDATE_LABELS = ["a map or atlas", "a geographic schematic", "a photograph of nature", "a person", "an animal"]
    MAP_LABELS = {"a map or atlas", "a geographic schematic"}
    CONFIDENCE_THRESHOLD = 0.4

    def __init__(self, local_path: str = None):
        import torch
        from transformers import pipeline

        path = local_path or os.path.join(settings.PATH_LOCAL_MODELS, "map_clip")
        logger.info("Загрузка локальной модели CLIP из %s", path)
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        self.classifier = pipeline("zero-shot-image-classification", model=path, torch_dtype=dtype)

    async def is_it_a_map(self, url: str) -> Dict[str, Any]:
        """Метод возвращает is_passed=True, если самая вероятная метка — «карта» и уверенность выше порога."""
        try:
            img = await fetch_image(url, timeout=15.0)
            results = await asyncio.to_thread(self.classifier, img, candidate_labels=self.CANDIDATE_LABELS)
        except Exception as e:
            return {"is_passed": False, "details": f"Ошибка анализа: {e}"}

        label, score = results[0]['label'], results[0]['score']
        is_map = label in self.MAP_LABELS and score > self.CONFIDENCE_THRESHOLD
        return {
            "test_name": "is_map_detection_clip",
            "is_passed": is_map,
            "top_prediction": label,
            "confidence": round(score, 4),
            "details": "Изображение идентифицировано как карта" if is_map else f"Это больше похоже на {label}",
        }
