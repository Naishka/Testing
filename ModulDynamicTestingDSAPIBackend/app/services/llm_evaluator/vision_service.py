import logging
from io import BytesIO
from typing import Any, Dict

import httpx
from app.services.llm_evaluator.gigachat_client import GigaChatClient
from PIL import Image

from app.services.llm_evaluator.json_utils import parse_llm_json

logger = logging.getLogger(__name__)

# Некоторые хостинги изображений отдают 403 клиентам без браузерного User-Agent
_BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


class VisionLL_Service:
    """Анализ изображений через загрузку JPEG в GigaChat API."""
    def __init__(self, client=None):
        self.client = client or GigaChatClient()

    @staticmethod
    async def _get_image_bytes(url: str) -> bytes:
        """Метод скачивает изображение и возвращает JPEG для загрузки в GigaChat."""
        async with httpx.AsyncClient(timeout=20.0, headers=_BROWSER_HEADERS, follow_redirects=True) as client:
            response = await client.get(url)

        if response.status_code != 200:
            raise ValueError(f"Ошибка загрузки: статус {response.status_code}")
        content_type = response.headers.get("content-type", "").lower()
        if "text/html" in content_type or response.content.lstrip().startswith(b"<!DOCTYPE"):
            raise ValueError("URL ведёт на HTML-страницу, а не на изображение")

        img = Image.open(BytesIO(response.content))
        if img.mode != "RGB":
            img = img.convert("RGB")
        buffered = BytesIO()
        img.thumbnail((2048, 2048))
        img.save(buffered, format="JPEG", quality=85)
        return buffered.getvalue()

    async def _ask_about_image(self, image_url: str, prompt: str) -> Dict[str, Any]:
        """Метод задаёт модели вопрос об изображении и разбирает JSON-ответ."""
        image = await self._get_image_bytes(image_url)
        content = await self.client.analyze_image(image, prompt)
        return parse_llm_json(content)

    async def get_image_description(self, image_url: str) -> Dict[str, Any]:
        """Метод возвращает {"description": str} — описание содержимого изображения."""
        try:
            return await self._ask_about_image(
                image_url,
                'Опиши подробно, что на фото. Верни ответ в формате JSON: {"description": "..."}',
            )
        except Exception as e:
            logger.warning("VLM не смогла описать изображение %s: %s", image_url, e)
            return {"description": f"Ошибка анализа: {e}"}

    async def verify_object_in_image(self, image_url: str, expected_object: str) -> Dict[str, Any]:
        """Метод проверяет, изображён ли на фото ожидаемый объект. Возвращает {"found", "details"}."""
        try:
            return await self._ask_about_image(
                image_url,
                f"Есть ли на фото объект «{expected_object}»? "
                'Ответь в JSON: {"found": bool, "details": "почему"}',
            )
        except Exception as e:
            logger.warning("VLM не смогла проверить изображение %s: %s", image_url, e)
            return {"found": False, "details": f"Ошибка анализа: {e}"}
