"""Генерация датасетов объектов внутри API динамического тестирования."""

import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from starlette.concurrency import run_in_threadpool
from scripts.convert_object_typos import convert
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import FileResponse, Response

from app.core.config import settings
from app.models.testing_status import ACTIVE_JOBS, TaskStatus
from app.models.typo_model import StartTyposRequest, TypoTaskInfo
from app.services.files_repositories.typo_repo import DOWNLOAD_FILES, TypoRepository
from app.services.pipeline.typo_service import (
    GenerationBusyError,
    create_job,
    run_generation,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def get_job(session_id: UUID, completed=False) -> TypoTaskInfo:
    job = ACTIVE_JOBS.get(str(session_id))
    if not isinstance(job, TypoTaskInfo):
        raise HTTPException(404, "Задача генерации не найдена")
    if completed and job.status != TaskStatus.COMPLETED:
        raise HTTPException(409, job.error or "Результат ещё не готов")
    return job.model_copy(deep=True)


@router.post(
    "/start",
    status_code=202,
    response_model=TypoTaskInfo,
    response_model_exclude={"result_file"},
)
def start(request: StartTyposRequest, background_tasks: BackgroundTasks):
    try:
        job = create_job(request)
    except GenerationBusyError as exc:
        raise HTTPException(429, str(exc), headers={"Retry-After": "5"}) from exc
    except OSError as exc:
        logger.exception("Каталог результатов недоступен")
        raise HTTPException(
            503,
            "Не удалось сохранить задачу. Проверьте каталог результатов на сервере.",
        ) from exc
    background_tasks.add_task(run_generation, job.session_id, request)
    return job


@router.get(
    "/sessions",
    response_model=list[TypoTaskInfo],
    response_model_exclude={"__all__": {"result_file"}},
)
def sessions():
    jobs = [job for job in list(ACTIVE_JOBS.values()) if isinstance(job, TypoTaskInfo)]
    return sorted(jobs, key=lambda job: job.created_at, reverse=True)[:20]


@router.get(
    "/status/{session_id}",
    response_model=TypoTaskInfo,
    response_model_exclude={"result_file"},
)
def status(session_id: UUID):
    return get_job(session_id)


@router.get("/result/{session_id}")
def result(session_id: UUID):
    get_job(session_id, completed=True)
    try:
        return TypoRepository(settings.PATH_RESULTS_DIR).result(str(session_id))
    except (OSError, ValueError) as exc:
        logger.exception("[%s] Не удалось прочитать датасет", session_id)
        raise HTTPException(
            404, "Файлы результата отсутствуют или повреждены. Повторите генерацию."
        ) from exc


@router.get("/download/{session_id}/{filename}")
def download(session_id: UUID, filename: str):
    get_job(session_id, completed=True)
    if filename not in DOWNLOAD_FILES:
        raise HTTPException(404, "Файл не найден")
    repository = TypoRepository(settings.PATH_RESULTS_DIR)
    try:
        if filename == "cross_encoder_pairs.jsonl":
            path = repository.ensure_cross_encoder_pairs(str(session_id))
        elif filename == "dataset.zip":
            path = repository.ensure_archive(str(session_id))
        else:
            path = repository.directory(str(session_id)) / filename
    except ValueError as exc:
        raise HTTPException(422, f"Не удалось преобразовать пары: {exc}") from exc
    except OSError as exc:
        raise HTTPException(404, "Исходные файлы результата недоступны") from exc
    if not path.is_file():
        raise HTTPException(404, "Файл отсутствует на сервере")
    media_type = "application/zip" if filename.endswith(".zip") else "application/json"
    if filename.endswith(".jsonl"):
        media_type = "application/x-ndjson"
    return FileResponse(path, media_type=media_type, filename=filename)


def convert_upload(content: bytes) -> bytes:
    with TemporaryDirectory(prefix="object_typos_converter_") as folder:
        source, output = Path(folder) / "object_typos.json", Path(folder) / "cross_encoder_pairs.jsonl"
        source.write_bytes(content)
        convert(source, output)
        return output.read_bytes()


@router.post("/convert")
async def convert_object_typos_upload(request: Request):
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > 10 * 1024 * 1024:
            raise HTTPException(413, "Файл должен быть не больше 10 МБ")
        content.extend(chunk)
    try:
        result = await run_in_threadpool(convert_upload, bytes(content))
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(422, f"Некорректный object_typos.json: {exc}") from exc
    except OSError as exc:
        logger.exception("Не удалось создать файл пар")
        raise HTTPException(503, "Не удалось создать файл пар на сервере") from exc
    return Response(result, media_type="application/x-ndjson", headers={
        "Content-Disposition": 'attachment; filename="cross_encoder_pairs.jsonl"'})
