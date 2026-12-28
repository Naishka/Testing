"""Асинхронный GigaChat REST-клиент с общим OAuth-кэшем и проверкой TLS."""
import asyncio
import logging
import math
import ssl
import time
from email.utils import parsedate_to_datetime
from pathlib import Path
from uuid import uuid4
from weakref import WeakValueDictionary

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_request_locks = WeakValueDictionary()
_RETRY_DELAYS = (1, 2, 4)
_MAX_RETRY_WAIT = 15


def _retry_delay(response, fallback):
    value = response.headers.get("Retry-After")
    if value is None:
        return fallback
    try:
        delay = float(value)
    except ValueError:
        try:
            delay = parsedate_to_datetime(value).timestamp() - time.time()
        except (TypeError, ValueError, OverflowError):
            return fallback
    if not math.isfinite(delay):
        return fallback
    return max(0, delay)


class GigaChatClient:
    def __init__(self, transport=None):
        self._token = None
        self._expires_at = 0
        self._lock = asyncio.Lock()
        self._transport = transport
        self._ssl = ssl.create_default_context()
        if settings.GIGACHAT_CA_BUNDLE_FILE:
            ca = Path(settings.GIGACHAT_CA_BUNDLE_FILE)
            if not ca.is_absolute():
                ca = Path(__file__).resolve().parents[3] / ca
            self._ssl.load_verify_locations(cafile=str(ca))

    def _session(self):
        return httpx.AsyncClient(timeout=60, verify=self._ssl, transport=self._transport)

    async def _access_token(self):
        async with self._lock:
            if self._token and time.time() < self._expires_at - 60:
                return self._token
            credentials = settings.GIGACHAT_CREDENTIALS.get_secret_value().strip()
            if not credentials:
                raise RuntimeError("Заполните GIGACHAT_CREDENTIALS в .env")
            async with self._session() as client:
                response = await client.post(
                    settings.GIGACHAT_AUTH_URL,
                    headers={"Authorization": "Basic " + credentials,
                             "RqUID": str(uuid4()), "Accept": "application/json"},
                    data={"scope": settings.GIGACHAT_SCOPE},
                )
            response.raise_for_status()
            data = response.json()
            token = data.get("access_token")
            if not isinstance(token, str) or not token:
                raise ValueError("GigaChat не вернул токен доступа")
            expires = float(data["expires_at"])
            self._expires_at = expires / 1000 if expires > 100_000_000_000 else expires
            self._token = token
            return token

    async def request(self, method, path, **kwargs):
        # Все клиенты в одном процессе используют одну очередь запросов к провайдеру.
        loop = asyncio.get_running_loop()
        lock = _request_locks.setdefault(loop, asyncio.Lock())
        async with lock:
            retries = iter(_RETRY_DELAYS)
            refreshed = False
            while True:
                try:
                    token = await self._access_token()
                    async with self._session() as client:
                        response = await client.request(
                            method, settings.GIGACHAT_BASE_URL.rstrip("/") + path,
                            headers={"Authorization": "Bearer " + token}, **kwargs,
                        )
                    if response.status_code == 401 and not refreshed:
                        async with self._lock:
                            self._token = None
                        refreshed = True
                        continue
                    response.raise_for_status()
                    return response.json()
                except httpx.HTTPStatusError as error:
                    if error.response.status_code != 429:
                        raise
                    fallback = next(retries, None)
                    if fallback is None:
                        raise
                    delay = _retry_delay(error.response, fallback)
                    if delay > _MAX_RETRY_WAIT:
                        raise
                    await asyncio.sleep(delay)

    async def complete(self, messages, model=None, temperature=0):
        data = await self.request("POST", "/chat/completions", json={
            "model": model or settings.GIGACHAT_MODEL,
            "messages": messages, "temperature": temperature, "stream": False,
        })
        content = data["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("GigaChat вернул пустой ответ")
        return content

    async def models(self):
        data = await self.request("GET", "/models")
        return sorted({item["id"] for item in data.get("data", [])
                       if isinstance(item.get("id"), str) and item["id"].startswith("GigaChat")})

    async def analyze_image(self, image, prompt):
        uploaded = await self.request("POST", "/files", data={"purpose": "general"},
                                      files={"file": ("image.jpg", image, "image/jpeg")})
        file_id = uploaded["id"]
        try:
            return await self.complete([
                {"role": "user", "content": prompt, "attachments": [file_id]},
            ], model=settings.GIGACHAT_VISION_MODEL)
        finally:
            try:
                await self.request("POST", f"/files/{file_id}/delete")
            except Exception as exc:
                logger.warning("Не удалось удалить временное изображение GigaChat: %s", exc)
