from fastapi import HTTPException, Request

from app.services.pipeline.dynamic_pipeline import IntegratedDynamicPipeline


def get_pipeline(request: Request) -> IntegratedDynamicPipeline:
    """Зависимость возвращает пайплайн, созданный при старте приложения (app.state.pipeline)."""
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        raise HTTPException(status_code=503, detail="Сервис тестирования ещё не инициализирован")
    return pipeline
