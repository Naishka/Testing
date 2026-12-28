"""Доступ Baikal к справочникам и операциям ЭкоАссистента."""
import httpx
from fastapi import APIRouter, HTTPException, Request

from app.core.config import settings

router = APIRouter()
CORE_OPERATIONS = {"search_pipeline", "classify", "callback_more", "callback_simplify"}
DICTIONARIES = {
    "objects", "synonyms", "objects/grouped", "synonyms/grouped",
}
SESSION_POST = {
    "chat/search", "chat/callback", "chat/classify", "chat/predict_plant",
    "chat/transcribe", "chat/promo-setting", "chat/multi-act-setting",
    "chat/semantic-router-setting", "chat/similar-objects-setting", "testing/start",
}


async def upstream(base, path, request, *, session=False):
    headers = {"Accept": "application/json"}
    if session and request.headers.get("authorization"):
        headers["Authorization"] = request.headers["authorization"]
    if request.headers.get("content-type"):
        headers["Content-Type"] = request.headers["content-type"]
    try:
        async with httpx.AsyncClient(timeout=settings.BOT_REQUEST_TIMEOUT) as client:
            response = await client.request(
                request.method, f"{base.rstrip('/')}/{path}",
                params=request.query_params.multi_items(), headers=headers,
                content=await request.body() if request.method == "POST" else None,
            )
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "ЭкоАссистент не ответил вовремя") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "Не удалось подключиться к ЭкоАссистенту") from exc
    if not response.is_success:
        raise HTTPException(response.status_code, f"ЭкоАссистент вернул HTTP {response.status_code}")
    try:
        return response.json()
    except ValueError as exc:
        raise HTTPException(502, "ЭкоАссистент вернул ответ в неизвестном формате") from exc


@router.get("/dictionaries/")
async def dictionary_metadata(request: Request):
    return await upstream(settings.ECOASSISTANT_CORE_URL, "dictionaries/", request)


@router.get("/dictionaries/{collection:path}")
async def dictionary_collection(collection: str, request: Request):
    if collection not in DICTIONARIES and not (
        collection.startswith("objects/") and collection.removeprefix("objects/").isascii()
        and collection.removeprefix("objects/").isdecimal()
    ):
        raise HTTPException(404, "Справочник не найден")
    return await upstream(settings.ECOASSISTANT_CORE_URL, f"dictionaries/{collection}", request)


@router.post("/core/{operation}")
async def core_operation(operation: str, request: Request):
    if operation not in CORE_OPERATIONS:
        raise HTTPException(404, "Операция не найдена")
    return await upstream(settings.ECOASSISTANT_CORE_URL, operation, request)


def session_base():
    if not settings.ECOASSISTANT_SESSION_URL:
        raise HTTPException(503, "Задайте адрес сессионного API ЭкоАссистента")
    return settings.ECOASSISTANT_SESSION_URL


@router.get("/session/testing/{operation}/{session_id}")
async def testing_session(operation: str, session_id: str, request: Request):
    if operation not in ("check", "results") or not session_id.isascii() or not session_id.replace("-", "").replace("_", "").isalnum():
        raise HTTPException(404, "Операция или сессия не найдена")
    return await upstream(session_base(), f"testing/{operation}/{session_id}", request,
                          session=True)


@router.post("/session/{operation:path}")
async def session_operation(operation: str, request: Request):
    if operation not in SESSION_POST:
        raise HTTPException(404, "Операция не найдена")
    return await upstream(session_base(), operation, request,
                          session=True)
