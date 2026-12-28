import ast
import json
import logging
import re
from io import BytesIO
from typing import Any, Dict, List

import httpx
from PIL import Image

from app.core.constants import URL_PATTERN

logger = logging.getLogger(__name__)


async def fetch_image(url: str, timeout: float = 10.0) -> Image.Image:
    """
    Функция скачивает изображение по URL и возвращает его в режиме RGB.

    При HTTP-статусе, отличном от 200, или битом файле выбрасывается исключение:
    вызывающий код сам решает, как пометить проверку.
    """
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        response = await client.get(url)
    response.raise_for_status()
    return Image.open(BytesIO(response.content)).convert("RGB")


class ImageChecker:
    """Сервис поиска и технической проверки изображений и гео-ссылок в ответе бота."""

    GEO_PATTERNS = {
        "2GIS": re.compile(r'2gis\.ru|doublegis\.com'),
        "GoogleMaps": re.compile(r'google\.com/maps|goo\.gl/maps'),
        "YandexMaps": re.compile(r'yandex\.ru/maps|yandex\.net/maps'),
    }
    IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.webp', '.gif')

    @classmethod
    def extract_image_urls(cls, data: Any) -> List[str]:
        """
        Метод рекурсивно обходит структуру (dict/list/str) и возвращает уникальные
        ссылки на изображения. Строка, похожая на Python-литерал, предварительно разбирается.
        """
        if isinstance(data, str) and data[:1] in "[{":
            try:
                data = ast.literal_eval(data)
            except (ValueError, SyntaxError):
                pass

        urls: List[str] = []
        if isinstance(data, str):
            # Расширение проверяется без query-параметров: photo.jpg?size=big
            clean_url = data.split('?')[0].lower()
            if data.startswith('http') and clean_url.endswith(cls.IMAGE_EXTENSIONS):
                urls.append(data)
        elif isinstance(data, dict):
            for value in data.values():
                urls.extend(cls.extract_image_urls(value))
        elif isinstance(data, list):
            for item in data:
                urls.extend(cls.extract_image_urls(item))
        return list(dict.fromkeys(urls))

    @classmethod
    async def check_geo_links(cls, data: Any) -> List[Dict[str, Any]]:
        """
        Метод находит в данных ссылки на картографические сервисы (2ГИС, Google, Яндекс)
        и проверяет, что каждая открывается с кодом 200.
        """
        text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, default=str)
        found_links = []
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
            for url in dict.fromkeys(URL_PATTERN.findall(text)):
                provider = next((name for name, p in cls.GEO_PATTERNS.items() if p.search(url)), None)
                if provider is None:
                    continue
                try:
                    res = await client.get(url)
                    found_links.append({"url": url, "provider": provider,
                                        "is_valid": res.status_code == 200, "status_code": res.status_code})
                except httpx.HTTPError as e:
                    found_links.append({"url": url, "provider": provider, "is_valid": False, "error": str(e)})
        return found_links

    @staticmethod
    async def validate_url_and_size(url: str, min_size: int = 100) -> Dict[str, Any]:
        """Метод проверяет доступность изображения и что его стороны не меньше `min_size` пикселей."""
        try:
            img = await fetch_image(url)
        except Exception as e:
            return {"is_valid": False, "error": str(e)}
        width, height = img.size
        return {
            "is_valid": True,
            "width": width,
            "height": height,
            "is_not_tiny": width >= min_size and height >= min_size,
        }
