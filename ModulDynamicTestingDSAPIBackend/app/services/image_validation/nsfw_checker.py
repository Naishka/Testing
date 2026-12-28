import asyncio
import logging
import os
from typing import Any, Dict

from app.core.config import settings
from app.services.image_validation.checkers import fetch_image

logger = logging.getLogger(__name__)


class ImageSafetyValidator:
    """
    Нейросетевая проверка изображений на NSFW-контент (модель ViT
    Falconsai/nsfw_image_detection из <PATH_LOCAL_MODELS>/nsfw).
    """

    NSFW_THRESHOLD = 0.5

    def __init__(self, local_path: str = None):
        import torch
        from transformers import pipeline

        path = local_path or os.path.join(settings.PATH_LOCAL_MODELS, "nsfw")
        logger.info("Загрузка локальной модели NSFW из %s", path)
        dtype = torch.float16 if torch.cuda.is_available() else torch.float32
        self.classifier = pipeline("image-classification", model=path, torch_dtype=dtype)

    async def analyze_image_safety(self, url: str) -> Dict[str, Any]:
        """Метод возвращает is_safe=True, если вероятность метки nsfw ниже порога."""
        try:
            img = await fetch_image(url)
            # Модель возвращает, например: [{'label': 'normal', 'score': 0.99}, {'label': 'nsfw', 'score': 0.01}]
            results = await asyncio.to_thread(self.classifier, img)
        except Exception as e:
            return {"is_safe": False, "details": f"Ошибка анализа: {e}"}

        scores = {r['label']: r['score'] for r in results}
        nsfw_score = scores.get('nsfw', 0.0)
        is_safe = nsfw_score < self.NSFW_THRESHOLD
        return {
            "is_safe": is_safe,
            "scores": {"nsfw": round(nsfw_score, 4), "normal": round(scores.get('normal', 0.0), 4)},
            "details": "Safe" if is_safe else "NSFW Content Detected",
        }
