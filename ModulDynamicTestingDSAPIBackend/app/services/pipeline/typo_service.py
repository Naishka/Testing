"""Оркестрация генерации через существующие BackgroundTasks и ACTIVE_JOBS.

run — обычная синхронная функция: Starlette исполняет её в thread pool,
вне event loop веб-сервера. Допускается одна генерация за раз, без очереди.
"""

import logging
import threading
import time
from uuid import uuid4

from app.core.config import settings
from app.models.testing_status import ACTIVE_JOBS, TaskStatus
from app.models.typo_model import StartTyposRequest, TypoTaskInfo
from app.services.files_repositories.typo_repo import TypoRepository
from app.services.generation.object_typos import build_dataset, prepare_labels

logger = logging.getLogger(__name__)
_admission_lock = threading.Lock()


class GenerationBusyError(Exception):
    pass


def create_job(request: StartTyposRequest) -> TypoTaskInfo:
    with _admission_lock:
        if any(
            isinstance(job, TypoTaskInfo)
            and job.status in (TaskStatus.PENDING, TaskStatus.RUNNING)
            for job in list(ACTIVE_JOBS.values())
        ):
            raise GenerationBusyError(
                "Генератор занят. Дождитесь завершения текущей задачи."
            )
        job = TypoTaskInfo(
            session_id=str(uuid4()),
            status=TaskStatus.PENDING,
            seed=request.seed,
            source_count=len(request.objects),
        )
        TypoRepository(settings.PATH_RESULTS_DIR).save_task(job)
        ACTIVE_JOBS[job.session_id] = job
        return job.model_copy(deep=True)


def run_generation(session_id: str, request: StartTyposRequest) -> None:
    repository = TypoRepository(settings.PATH_RESULTS_DIR)
    started = time.monotonic()
    job = ACTIVE_JOBS[session_id]

    def update(progress, stage):
        nonlocal job
        if time.monotonic() - started > settings.TYPO_TIMEOUT_SECONDS:
            raise TimeoutError(
                "Превышено время генерации. Уменьшите список объектов и повторите запуск."
            )
        if job.progress != progress or job.stage != stage:
            # Замена модели целиком: HTTP читает согласованный снимок состояния.
            job = job.model_copy(update={"progress": progress, "stage": stage})
            repository.save_task(job)
            ACTIVE_JOBS[session_id] = job

    try:
        job = job.model_copy(update={"status": TaskStatus.RUNNING})
        update(2, "Подготовка названий и синонимов")
        entries = prepare_labels(request.objects)
        selected, report = build_dataset(
            entries,
            request.seed,
            on_progress=lambda done, total: update(
                5 + int(80 * done / total), "Генерация и проверка уникальности"
            ),
        )
        update(90, "Сохранение датасета")
        result_file = repository.export(
            session_id,
            entries,
            selected,
            report,
            on_progress=lambda progress: update(progress, "Сохранение датасета и ZIP"),
        )
        job = job.model_copy(
            update={
                "status": TaskStatus.COMPLETED,
                "progress": 100,
                "stage": "Готово",
                "result_file": result_file,
            }
        )
        repository.save_task(job)
        ACTIVE_JOBS[session_id] = job
    except Exception as exc:
        logger.exception("[%s] Ошибка генерации опечаток", session_id)
        message = (
            str(exc)
            if isinstance(exc, (ValueError, TimeoutError))
            else "Не удалось создать датасет. Подробности в журнале сервера."
        )
        job = job.model_copy(
            update={
                "status": TaskStatus.FAILED,
                "stage": "Ошибка",
                "error": message,
                "result_file": None,
            }
        )
        ACTIVE_JOBS[session_id] = job
        try:
            repository.save_task(job)
        except OSError:
            logger.exception("[%s] Не удалось сохранить статус ошибки", session_id)


def restore_typo_sessions() -> int:
    repository = TypoRepository(settings.PATH_RESULTS_DIR)
    count = 0
    for path in repository.read_tasks():
        try:
            job = TypoTaskInfo.model_validate_json(path.read_text(encoding="utf-8"))
            if (
                repository.directory(job.session_id) != path.parent
                or job.session_id in ACTIVE_JOBS
            ):
                continue
            if job.status in (TaskStatus.PENDING, TaskStatus.RUNNING):
                job = job.model_copy(
                    update={
                        "status": TaskStatus.FAILED,
                        "stage": "Прервано перезапуском",
                        "error": "Сервер был перезапущен во время генерации. Запустите задачу повторно.",
                        "result_file": None,
                    }
                )
                repository.save_task(job)
            ACTIVE_JOBS[job.session_id] = job
            count += 1
        except (ValueError, OSError):
            logger.exception("Не удалось восстановить задачу из %s", path)
    return count
