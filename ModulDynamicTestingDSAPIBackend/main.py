"""
Точка входа FastAPI-приложения «Модуль динамического тестирования диалоговых систем».

Запуск для разработки:  python main.py
Запуск в контейнере:    uvicorn main:app --host 0.0.0.0 --port 5050
"""
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1.api import api_router
from app.core.config import settings
from app.core.database import engine
from app.core.reference_data import ensure_gigachat_method
from app.services.repositories.dataset_repo import ensure_dataset_schema, DatasetRepository
from app.core.logging_config import setup_logging
from app.services.repositories.launch_repo import ensure_launch_schema
from app.services.pipeline.container import build_pipeline
from app.services.pipeline.session_manager import restore_sessions_from_disk

setup_logging()
logger = logging.getLogger(__name__)


async def check_database_connection() -> bool:
    """Проверяет БД и добавляет GigaChat в справочник методов в одной транзакции."""
    try:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
            await ensure_gigachat_method(conn)
            await ensure_dataset_schema(conn)
            await ensure_launch_schema(conn)
    except Exception as e:
        logger.error("Не удалось подключиться к базе данных: %s", e)
        logger.warning("Сервер продолжит работу, но запуск сессий тестирования будет завершаться ошибкой.")
        return False
    logger.info("Подключение к PostgreSQL установлено.")
    return True


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Жизненный цикл приложения: при старте восстанавливаются сессии из файлов,
    проверяется БД и один раз загружаются все модели; при остановке закрывается пул соединений.
    """
    logger.info("Запуск системы тестирования диалоговых агентов...")
    restore_sessions_from_disk()
    if await check_database_connection():
        await DatasetRepository().recover()
    app.state.pipeline = build_pipeline()
    yield
    logger.info("Остановка сервера. Закрытие подключений к БД...")
    await engine.dispose()


app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Модуль статического и динамического тестирования диалоговых систем",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)


if __name__ == "__main__":
    # reload выключен: при перезагрузке модели загружались бы повторно
    uvicorn.run("main:app", host="127.0.0.1", port=5050)
