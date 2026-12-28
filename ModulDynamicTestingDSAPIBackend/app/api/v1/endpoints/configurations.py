"""Именованные конфигурации запуска генерации и тестирования."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException
from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator
from sqlalchemy import text

from app.api.deps import get_pipeline
from app.core.database import AsyncSessionLocal
from app.models.dataset_model import DatasetGenerationRequest
from . import dataset_api, pipeline_api
from .models import StartTestingRequest

router = APIRouter()
Kind = Literal["generation", "testing"]
dataset_adapter = TypeAdapter(DatasetGenerationRequest)


class Configuration(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parameters: dict

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class Revision(Configuration):
    revision: int = Field(ge=1)


async def validated(kind, params):
    try:
        if kind == "generation":
            value = dataset_adapter.validate_python(params)
            if value.mode == "phrases" and value.use_actions and "actions" not in value.model_fields_set:
                value = await dataset_api.repository().resolve_actions(value)
            return value
        if params.get("api_token"):
            raise HTTPException(422, "Общие конфигурации не сохраняют токены. Очистите поле токена.")
        value = StartTestingRequest.model_validate({**params, "user_id": 1})
        if not value.assistant_name.strip() or not (value.endpoint_url or "").strip():
            raise HTTPException(422, "Укажите название и адрес API ассистента.")
        return value
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_input=False, include_context=False)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/{kind}/configurations")
async def configurations(kind: Kind):
    async with AsyncSessionLocal() as db:
        rows = await db.execute(text("""
            SELECT id, name, revision FROM launch_configurations
            WHERE kind = :kind ORDER BY id
        """), {"kind": kind})
        return rows.mappings().all()


@router.get("/{kind}/configurations/{config_id}")
async def read_configuration(kind: Kind, config_id: int):
    async with AsyncSessionLocal() as db:
        result = await db.execute(text("""
            SELECT id, name, parameters, revision FROM launch_configurations
            WHERE id = :id AND kind = :kind
        """), {"id": config_id, "kind": kind})
        row = result.mappings().first()
        if row is None:
            raise HTTPException(404, "Конфигурация не найдена")
        return row


async def save(kind, data, config_id=None):
    value = await validated(kind, data.parameters)
    args = {"kind": kind, "name": data.name,
            "parameters": value.model_dump_json(exclude={"api_token"})}
    if config_id is None:
        query = """
            INSERT INTO launch_configurations (kind, name, parameters)
            VALUES (:kind, :name, CAST(:parameters AS jsonb))
        """
    else:
        args.update(id=config_id, revision=data.revision)
        query = """
            UPDATE launch_configurations SET name = :name,
                parameters = CAST(:parameters AS jsonb), revision = revision + 1
            WHERE id = :id AND kind = :kind AND revision = :revision
        """
    async with AsyncSessionLocal() as db, db.begin():
        result = await db.execute(text(query + " RETURNING id, name, revision"), args)
        row = result.mappings().first()
        if row is None:
            raise HTTPException(409, "Конфигурация изменилась или недоступна. Загрузите её заново.")
        return row


@router.post("/{kind}/configurations", status_code=201)
async def create_configuration(kind: Kind, data: Configuration):
    return await save(kind, data)


@router.put("/{kind}/configurations/{config_id}")
async def update_configuration(kind: Kind, config_id: int, data: Revision):
    return await save(kind, data, config_id)


@router.post("/generation/start/{config_id}", status_code=202)
async def generate(config_id: int, tasks: BackgroundTasks, pipeline=Depends(get_pipeline)):
    config = await read_configuration("generation", config_id)
    value = await validated("generation", config["parameters"])
    job = await dataset_api.start(value, tasks, dataset_api.repository(), pipeline)
    return {"run_id": job["id"], "status": job["status"], "progress": job["progress"]}


@router.post("/testing/start/{config_id}", status_code=202)
async def test_assistant(config_id: int, tasks: BackgroundTasks, pipeline=Depends(get_pipeline),
                         attempt: UUID | None = Header(None, alias="X-Launch-Attempt")):
    config = await read_configuration("testing", config_id)
    return await pipeline_api.start_testing(config["parameters"], tasks, pipeline, attempt)


router.add_api_route("/generation/check/{run_id}", dataset_api.status, methods=["GET"])
router.add_api_route("/testing/check/{session_id}", pipeline_api.get_status, methods=["GET"])
router.add_api_route("/generation/results/{run_id}", dataset_api.export_uim_dataset, methods=["GET"])
router.add_api_route("/testing/results/{session_id}", pipeline_api.get_json_result, methods=["GET"])
