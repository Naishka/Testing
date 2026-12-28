import json
import logging
import os
import uuid

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_pipeline
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models.pipeline_model import FullTestResult
from app.models.session_history import DynamicTaskInfo, SessionHistory, RejectedLaunchAttempt
from app.models.testing_status import ACTIVE_JOBS, TaskInfo, TaskStatus
from app.services.clients.bot_client import EcobotHttpClient
from app.services.pipeline.dynamic_pipeline import IntegratedDynamicPipeline
from app.services.pipeline.session_manager import build_session_history
from app.services.pipeline.uim_export import session_pairs, uim_header
from app.services.repositories.execution_repo import ExecutionRepository, UserNotFoundError
from app.services.repositories import launch_repo
from app.services.generation.runtime_settings import load_generation_settings
from app.api.v1.endpoints.generation_settings_api import models_for
from .models import StartTestingRequest
from app.models.question_preparation import QuestionPreviewRequest
from app.services.repositories.dataset_repo import DatasetRepository
from app.services.generation.question_preparation import prepare_questions

logger = logging.getLogger(__name__)

router = APIRouter()


def _get_job_with_result(session_id: str) -> TaskInfo:
    """
    Функция возвращает задачу, у которой уже есть файл отчёта.
    Отчёт доступен и для FAILED-сессий: в нём частичные результаты и текст ошибки.
    """
    job = ACTIVE_JOBS.get(session_id)
    if job is None or getattr(job, "task_type", None) == "object_typos":
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    if job.status not in (TaskStatus.COMPLETED, TaskStatus.FAILED):
        raise HTTPException(status_code=400, detail=f"Результат ещё не готов. Текущий статус: {job.status.value}")
    if not job.result_file or not os.path.exists(job.result_file):
        raise HTTPException(status_code=404, detail="Файл результата отсутствует на сервере")
    return job


@router.post("/start", response_model=TaskInfo)
async def start_testing(payload: dict, background_tasks: BackgroundTasks,
                        pipeline: IntegratedDynamicPipeline = Depends(get_pipeline),
                        attempt_id: uuid.UUID | None = Header(default=None, alias="X-Launch-Attempt")):
    """Регистрация попытки, защита от повторного запуска и создание сессии."""
    attempt_id = attempt_id or uuid.uuid4()
    assistant_name = payload.get("assistant_name")
    name = assistant_name[:200] if isinstance(assistant_name, str) else "Сессия тестирования"
    if not await launch_repo.claim_attempt(attempt_id, name):
        attempt = await launch_repo.get_attempt(attempt_id)
        if attempt["session_id"]:
            sid = str(attempt["session_id"])
            return ACTIVE_JOBS.get(sid) or TaskInfo(
                session_id=sid, status=TaskStatus(attempt["session_status"]),
            )
        if attempt["status_code"] is not None:
            raise HTTPException(attempt["status_code"], attempt["message"])
        raise HTTPException(409, "Попытка ещё обрабатывается")

    try:
        params = {"user_id": 1, **payload}
        try:
            request = StartTestingRequest.model_validate(params)
        except ValidationError as exc:
            fields = ", ".join(".".join(map(str, error["loc"])) or "параметры запуска"
                               for error in exc.errors()[:5])
            raise HTTPException(422, f"Проверьте параметры: {fields}") from exc
        return await _start_session(request, str(attempt_id), background_tasks, pipeline)
    except HTTPException as exc:
        await launch_repo.reject_attempt(attempt_id, exc.status_code, str(exc.detail))
        raise
    except Exception as exc:
        logger.exception("Сбой при обработке попытки %s", attempt_id)
        await launch_repo.reject_attempt(attempt_id, 503, "Не удалось зарегистрировать запуск")
        raise HTTPException(503, "Не удалось зарегистрировать запуск") from exc


@router.get("/attempts/{attempt_id}")
async def get_start_attempt(attempt_id: uuid.UUID):
    attempt = await launch_repo.get_attempt(attempt_id)
    if attempt is None:
        raise HTTPException(404, "Попытка не зарегистрирована")
    if attempt["session_id"]:
        return {"status": "accepted", "session_id": attempt["session_id"]}
    if attempt["status_code"] is not None:
        return {"status": "rejected", "message": attempt["message"]}
    return {"status": "pending"}


async def _start_session(request: StartTestingRequest, session_id: str,
                         background_tasks: BackgroundTasks, pipeline: IntegratedDynamicPipeline):
    try:
        generation_config = load_generation_settings()
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Настройки генерации недоступны") from exc
    if request.reviewed_questions is None and generation_config.question_method != "existing":
        if request.mode != "llm":
            raise HTTPException(422, "Для выбранной модели требуется режим LLM.")
        if generation_config.model not in await models_for(generation_config.question_method, generation_config.server_url):
            raise HTTPException(503, "Выбранная модель больше не доступна на сервере.")
    endpoint_url = request.endpoint_url or f"{settings.BOT_DOMAIN.rstrip('/')}{settings.BOT_TEST_QUERY_PATH}"
    templates = list(dict.fromkeys(q.template for q in request.reviewed_questions)) if request.reviewed_questions is not None else request.templates or pipeline.default_templates()
    if not templates:
        raise HTTPException(status_code=422, detail="Не переданы шаблоны, и файл шаблонов по умолчанию пуст")

    try:
        assistant_id, _ = await ExecutionRepository(AsyncSessionLocal).init_session(
            session_id=session_id,
            user_id=request.user_id,
            mode=request.mode,
            assistant_name=request.assistant_name,
            assistant_code=request.assistant_code_name,
            endpoint_url=endpoint_url,
            api_token=request.api_token,
            objects=request.objects,
            geo_objects=request.geo_objects,
            templates=templates,
            request_snapshot={**request.model_dump(exclude={"api_token"}),
                              "endpoint_url": endpoint_url, "templates": templates,
                              "generation_settings": generation_config.model_dump(mode="json")},
        )
    except UserNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        # Без записи в БД сессию не запускаем, чтобы не создавать «фантомных» сессий
        logger.error("Ошибка инициализации сессии в БД: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Ошибка инициализации сессии в БД")

    task_info = DynamicTaskInfo(
        session_id=session_id,
        status=TaskStatus.PENDING,
        assistant_name=request.assistant_name,
    )
    ACTIVE_JOBS[session_id] = task_info

    # Клиент бота создаётся на сессию: у каждой сессии свой URL и токен
    bot_client = EcobotHttpClient(url=endpoint_url, api_token=request.api_token,
                                  timeout=settings.BOT_REQUEST_TIMEOUT)
    background_tasks.add_task(
        pipeline.process_dynamic_testing,
        session_id=session_id,
        mode=request.mode,
        objs=request.objects,
        bot_client=bot_client,
        assistant_id=assistant_id,
        geo_objs=request.geo_objects,
        templates=templates,
        generation_config=generation_config,
        validation_categories=request.validation_categories,
        selected_checks=request.selected_checks,
        reviewed_questions=request.reviewed_questions,
    )
    return task_info


@router.get("/checks")
def check_catalog():
    from app.services.validators.selection import CATALOG
    return CATALOG


@router.post("/questions/preview")
async def preview_questions(request: QuestionPreviewRequest, pipeline: IntegratedDynamicPipeline = Depends(get_pipeline)):
    """Подготовка без сессии тестирования, отправки вопросов и доступа к токену ЭкоБота."""
    try:
        dataset = await DatasetRepository().resolve_actions(request.dataset)
        request = request.model_copy(update={"dataset": dataset})
        config = load_generation_settings() if request.source == "configured" else None
        return await prepare_questions(pipeline, request, config)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        logger.error("Не удалось подготовить вопросы: %s", type(exc).__name__)
        raise HTTPException(503, "Не удалось подготовить вопросы. Проверьте подключение генератора и повторите попытку.") from exc


@router.get("/sessions", response_model=SessionHistory)
async def list_sessions():
    try:
        rows = await ExecutionRepository(AsyncSessionLocal).list_sessions()
        attempts = await launch_repo.list_rejected_attempts()
        database_available = True
    except (SQLAlchemyError, OSError):
        logger.warning("База данных недоступна при загрузке истории тестирования", exc_info=True)
        rows, attempts, database_available = [], [], False

    jobs = {
        session_id: job for session_id, job in ACTIVE_JOBS.items()
        if getattr(job, "task_type", None) != "object_typos"
    }
    return SessionHistory(
        sessions=await run_in_threadpool(build_session_history, rows, jobs),
        database_available=database_available,
        attempts=[RejectedLaunchAttempt(**item) for item in attempts],
    )


@router.get("/status/{session_id}", response_model=TaskInfo)
async def get_status(session_id: str):
    """Эндпоинт возвращает статус и прогресс сессии."""
    job = ACTIVE_JOBS.get(session_id)
    if job is None or getattr(job, "task_type", None) == "object_typos":
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    return job


@router.get("/result/{session_id}")
async def get_result(session_id: str):
    """Эндпоинт отдаёт JSON-отчёт сессии файлом для скачивания."""
    job = _get_job_with_result(session_id)
    return FileResponse(path=job.result_file, media_type="application/json", filename=f"result_{session_id}.json")


@router.get("/result/{session_id}/uim")
def export_uim_session(session_id: uuid.UUID):
    """Все пары УИМ МВА из сохранённого отчёта тестирования."""
    job = _get_job_with_result(str(session_id))
    try:
        with open(job.result_file, encoding="utf-8") as report_file:
            items = list(session_pairs(json.load(report_file)))
    except FileNotFoundError as exc:
        raise HTTPException(404, "Файл результата отсутствует на сервере") from exc
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        logger.error("Ошибка чтения пар сессии %s: %s", session_id, type(exc).__name__)
        raise HTTPException(500, "Ошибка чтения пар сессии") from exc
    return {**uim_header("session", session_id, job.status.value), "items": items}


@router.get("/result/{session_id}/json", response_model=FullTestResult)
async def get_json_result(session_id: str):
    """
    Эндпоинт возвращает содержимое JSON-отчёта в теле ответа.
    Файл отдаётся как есть (JSONResponse), без повторной валидации по FullTestResult:
    отчёты ранних версий имеют другую структуру и иначе приводили бы к ошибке 500.
    """
    job = _get_job_with_result(session_id)
    try:
        with open(job.result_file, "r", encoding="utf-8") as f:
            return JSONResponse(content=json.load(f))
    except (OSError, ValueError) as e:
        raise HTTPException(status_code=500, detail=f"Ошибка чтения данных: {e}")


@router.get("/config/{session_id}")
async def session_config(session_id: uuid.UUID):
    async with AsyncSessionLocal() as session:
        value = await session.scalar(text("SELECT snapshot FROM test_run_configs WHERE session_id=:id"), {"id": session_id})
    if value is None:
        raise HTTPException(404, "Сохранённая конфигурация не найдена")
    return value
