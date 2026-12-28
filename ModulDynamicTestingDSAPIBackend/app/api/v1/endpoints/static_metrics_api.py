"""Read-only access to legacy static metrics stored in VATest."""

from fastapi import APIRouter, Query
from sqlalchemy import text

from app.core.database import AsyncSessionLocal

router = APIRouter()

METRIC_COLUMNS = (
    "ent", "int_m", "flow", "nl", "path_m", "lpe", "wl", "spl", "tpi",
    "wptp", "vptp", "pptp", "wpop", "vpop", "cpop", "fact", "fpath", "cl",
)


def _format_metrics(row):
    if row is None:
        return []
    return [
        {"Наименование": name.upper(), "Тип": "Числовая", "Описание": "", "Значение": row[name]}
        for name in METRIC_COLUMNS if row[name] is not None
    ]


@router.get("/testing-metrics")
async def testing_metrics(interview_id: int = Query(ge=1)):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("SELECT * FROM metricas WHERE id_va = :id ORDER BY id DESC LIMIT 1"),
            {"id": interview_id},
        )
        row = result.mappings().first()
    return {"metrics": _format_metrics(row), "recomendations": []}


@router.get("/get-analytics-all")
async def analytics_all():
    async with AsyncSessionLocal() as session:
        result = await session.execute(text(
            "SELECT DISTINCT ON (id_va) * FROM metricas ORDER BY id_va, id DESC"
        ))
        rows = result.mappings().all()
    return {str(row["id_va"]): {"metrics": _format_metrics(row)} for row in rows}
