"""Генерация и сравнение размеченных данных, независимые от доступности бота."""
import asyncio
import logging
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from app.api.deps import get_pipeline
from app.models.dataset_model import ClassificationDatasetRequest, DatasetGenerationRequest, CompareRequest, default_templates, DEMO_OBJECTS, Modality
from app.services.generation.classification_pairs import classification_catalog
from app.services.generation.labeled_dataset import compare_predictions
from app.services.pipeline.uim_export import stream_uim_dataset
from app.services.generation.cancellation import GenerationControl, GenerationCancelled
from app.services.repositories.dataset_repo import DatasetRepository, FILES, directory, export_dataset

logger = logging.getLogger(__name__)
router = APIRouter()
_busy = False
_controls = {}


def repository():
    return DatasetRepository()


async def require_run(run_id, repo, completed=False):
    row = await repo.get(run_id)
    if row is None:
        raise HTTPException(404, "Запуск не найден")
    if completed and row["status"] != "completed":
        raise HTTPException(409, "Датасет ещё не готов")
    return row


def visible_status(row):
    control = _controls.get(str(row["id"]))
    if control and control.requested.is_set() and row["status"] in ("pending", "running"):
        return {**row, "status": "cancelling"}
    return row


async def run_generation(run_id, request, repo, pipeline):
    global _busy
    control = _controls.setdefault(str(run_id), GenerationControl())
    pending = []
    async def drain_progress():
        if pending:
            await asyncio.gather(*(asyncio.wrap_future(f) for f in pending), return_exceptions=True)
            pending.clear()
    try:
        control.check()
        await repo.update(run_id, "running", 5)
        loop = asyncio.get_running_loop()
        def progress(done, total):
            control.check()
            if done == total or done % max(1, total // 10) == 0:
                pending.append(asyncio.run_coroutine_threadsafe(repo.update(run_id, "running", 5+int(70*done/total)), loop))
        samples, summary = await pipeline.generate_dataset(request, progress, cancel_control=control)
        await drain_progress()
        control.check()
        if not samples:
            raise ValueError("Не осталось однозначных примеров. Измените объекты или шаблоны")
        await repo.update(run_id, "running", 80)
        await asyncio.to_thread(export_dataset, run_id, request.model_dump(mode="json"), samples, summary, control)
        control.check()
        await repo.store_samples(run_id, samples, cancel_control=control)
        control.check()
        # После этой точки результат фиксируется; поздняя отмена получает 409.
        control.finishing = True
        await repo.update(run_id, "completed", 100, summary=summary)
    except GenerationCancelled:
        await drain_progress()
        try:
            await repo.discard_samples(run_id)
        except Exception:
            logger.exception("Не удалось удалить неполные записи отменённого запуска %s", run_id)
        await repo.update(run_id, "cancelled", 0, error="Генерация отменена пользователем.")
    except Exception:
        await drain_progress()
        logger.exception("Ошибка генерации размеченного датасета %s", run_id)
        try:
            await repo.update(run_id, "failed", 0, error="Генерация не завершена. Подробности в журнале сервера; повторите запуск.")
        except Exception:
            logger.exception("Не удалось сохранить статус запуска %s", run_id)
    finally:
        _controls.pop(str(run_id), None)
        _busy = False


@router.get("/catalog")
async def catalog(repo=Depends(repository)):
    try:
        actions = await repo.actions()
    except Exception as exc:
        logger.exception("Не удалось прочитать словарь действий")
        raise HTTPException(503, "Словарь действий недоступен") from exc
    return {"schema_version": "local-labeled-dataset/1.0", "objects": DEMO_OBJECTS,
            "templates": [t.model_dump() for t in default_templates()],
            "actions": actions,
            "classification_classes": classification_catalog(),
            "note": "Демонстрационные объекты и шаблоны можно изменить. Формат используется внутри этого модуля."}


@router.post("/estimate")
async def estimate(value: DatasetGenerationRequest, repo=Depends(repository)):
    if not isinstance(value, ClassificationDatasetRequest) and value.use_actions and "actions" not in value.model_fields_set:
        try:
            value = await repo.resolve_actions(value)
        except ValueError as exc:
            raise HTTPException(422, "Проверьте действия для выбранных модальностей") from exc
    if isinstance(value, ClassificationDatasetRequest):
        return {"upper_bound": value.upper_bound(), "classes": len(value.classification_classes)}
    return {"upper_bound": value.upper_bound(), "objects": len(value.objects), "templates": len(value.active_templates())}


@router.post("/import")
async def import_objects(request: Request, filename: str = Query(max_length=200),
                         column: int = Query(0, ge=0, le=99), sheet: str | None = Query(None, max_length=100),
                         header: bool | None = None, preview: bool = False, split_aliases: bool = False):
    from app.services.generation.object_import import read_objects
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
    try:
        return await asyncio.to_thread(read_objects, body, filename, column=column,
                                       sheet=sheet, header=header, preview=preview, split_aliases=split_aliases)
    except Exception as exc:
        logger.info("Отклонён файл объектов: %s", type(exc).__name__)
        detail = str(exc) if isinstance(exc, ValueError) and not hasattr(exc, 'errors') else "Проверьте столбец: нужны названия с буквами, синонимы не должны пересекаться"
        raise HTTPException(422, detail) from exc


@router.post("/start", status_code=202)
async def start(value: DatasetGenerationRequest, tasks: BackgroundTasks, repo=Depends(repository), pipeline=Depends(get_pipeline)):
    global _busy
    if _busy:
        raise HTTPException(429, "Генерация уже выполняется. Дождитесь завершения")
    _busy = True
    run_id = str(uuid4())
    try:
        if not isinstance(value, ClassificationDatasetRequest) and value.use_actions and "actions" not in value.model_fields_set:
            value = await repo.resolve_actions(value)
        await repo.create(run_id, value.model_dump(mode="json"))
    except ValueError as exc:
        _busy = False
        raise HTTPException(422, "Проверьте действия для выбранных модальностей") from exc
    except Exception as exc:
        _busy = False
        logger.exception("Не удалось зарегистрировать генерацию")
        raise HTTPException(503, "База данных недоступна. Задание не запущено") from exc
    _controls[run_id] = GenerationControl()
    tasks.add_task(run_generation, run_id, value, repo, pipeline)
    return {"id": run_id, "status": "pending", "progress": 0}


@router.get("/runs")
async def runs(repo=Depends(repository)):
    return [visible_status(row) for row in await repo.list()]


@router.get("/runs/{run_id}")
async def status(run_id: UUID, repo=Depends(repository)):
    return visible_status(await require_run(run_id, repo))


@router.get("/runs/{run_id}/samples")
async def samples(run_id: UUID, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), modality: Modality | None = None, repo=Depends(repository)):
    await require_run(run_id, repo, True)
    return await repo.samples(run_id, offset, limit, modality)


@router.get("/runs/{run_id}/uim", response_class=StreamingResponse)
async def export_uim_dataset(run_id: UUID, repo=Depends(repository)):
    """Все пары УИМ МВА из завершённого запуска генерации."""
    await require_run(run_id, repo, completed=True)
    return StreamingResponse(
        stream_uim_dataset(run_id, repo.sample_batches(run_id)),
        media_type="application/json",
    )


@router.get("/runs/{run_id}/uim/download", response_class=StreamingResponse)
async def download_uim_dataset(run_id: UUID, repo=Depends(repository)):
    """Скачать весь набор одним JSON-файлом."""
    response = await export_uim_dataset(run_id, repo)
    response.headers["Content-Disposition"] = f'attachment; filename="uim_pairs_{run_id}.json"'
    return response


@router.get("/runs/{run_id}/download/{filename}")
async def download(run_id: UUID, filename: str, repo=Depends(repository)):
    await require_run(run_id, repo, True)
    if filename not in FILES:
        raise HTTPException(404, "Файл не найден")
    path = directory(run_id) / filename
    if not path.is_file():
        raise HTTPException(404, "Файл выгрузки отсутствует")
    return FileResponse(path, filename=filename)


@router.post("/runs/{run_id}/compare")
async def compare(run_id: UUID, value: CompareRequest, repo=Depends(repository)):
    await require_run(run_id, repo, True)
    rows = await repo.all_samples(run_id)
    try:
        result = await asyncio.to_thread(compare_predictions, rows, value)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    comparison_id = str(uuid4())
    await repo.save_comparison(run_id, comparison_id, value.model_dump(mode="json"), result)
    return {"id": comparison_id, "summary": result["summary"], "results": result["results"][:200]}


@router.get("/runs/{run_id}/comparisons/{comparison_id}")
async def comparison(run_id: UUID, comparison_id: UUID, repo=Depends(repository)):
    result = await repo.comparison(run_id, comparison_id)
    if result is None:
        raise HTTPException(404, "Сравнение не найдено")
    return JSONResponse(result, headers={"Content-Disposition": 'attachment; filename="comparison.json"'})


@router.get("/framework")
def framework(pipeline=Depends(get_pipeline)):
    """Диагностика фактически собранных классов без секретов и настроек доступа."""
    return pipeline.generation_description()


@router.get("/runs/{run_id}/export/{kind}")
async def export_projection(run_id: UUID, kind: str, repo=Depends(repository)):
    from fastapi.responses import Response
    from app.services.generation.dataset_exports import EXPORTS, project_samples
    await require_run(run_id, repo, True)
    if kind not in EXPORTS:
        raise HTTPException(404, "Неизвестный формат экспорта")
    rows = await repo.all_samples(run_id)
    try:
        data = await asyncio.to_thread(project_samples, rows, kind)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(data, media_type="application/json" if kind == "object_typos" else "application/x-ndjson",
                    headers={"Content-Disposition": f'attachment; filename="{EXPORTS[kind]}"'})


@router.post("/runs/{run_id}/cancel")
async def cancel_generation(run_id: UUID, repo=Depends(repository)):
    row = await require_run(run_id, repo)
    if row["status"] == "cancelled":
        return {"id": str(run_id), "status": "cancelled"}
    control = _controls.get(str(run_id))
    if row["status"] not in ("pending", "running") or control is None or control.finishing:
        raise HTTPException(409, "Этот запуск уже завершён или недоступен для отмены")
    control.requested.set()
    return {"id": str(run_id), "status": "cancelling"}
