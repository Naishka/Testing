from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from app.core.config import settings

# Движок создаётся один раз на процесс. Строка подключения берётся из настроек
# (а значит, из .env), а не из захардкоженного значения.
# pool_pre_ping заставляет пул проверять соединение перед выдачей, чтобы после
# перезапуска PostgreSQL не получать ошибки «connection is closed».
engine = create_async_engine(settings.DATABASE_URL, echo=False, pool_pre_ping=True)

# Фабрика асинхронных сессий. expire_on_commit=False позволяет читать атрибуты
# ORM-объектов после commit() без повторного запроса к БД.
AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

# Базовый класс для всех ORM-моделей проекта
Base = declarative_base()
