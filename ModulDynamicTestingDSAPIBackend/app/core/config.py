from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, SecretStr


class Settings(BaseSettings):
    """
    Класс хранит все настройки приложения.

    Значения читаются из переменных окружения, а при их отсутствии — из файла `.env`
    в корне проекта. Поля без значения по умолчанию обязательны: если их нет,
    приложение не запустится и сообщит, какой переменной не хватает.
    """
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # Лишние переменные в .env не считаются ошибкой
    )

    # --- API ---
    PROJECT_NAME: str = "Dialogue System Testing"
    API_V1_STR: str = "/api/v1"
    # Адреса фронтенда, которым разрешены кросс-доменные запросы.
    # В .env задаётся JSON-списком: CORS_ORIGINS=["http://localhost:3000"]
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # --- База данных ---
    # Формат: postgresql+asyncpg://<user>:<password>@<host>:<port>/<db>
    DATABASE_URL: str

    # --- Тестируемый бот (используется, если в запросе не передан endpoint_url) ---
    BOT_DOMAIN: str
    BOT_TEST_QUERY_PATH: str = "/core-api/search_pipeline"
    BOT_REQUEST_TIMEOUT: float = 40.0
    ECOASSISTANT_CORE_URL: str = "https://cloud-b.istu.edu/ecoassistant/core-api"
    ECOASSISTANT_SESSION_URL: str = ""

    # --- Параметры тестирования ---
    DEFAULT_LANGUAGE: str = "ru"
    # Сколько вариаций генерируется для каждого базового вопроса
    GENERATED_QUESTIONS_COUNT: int = 5
    TYPO_TIMEOUT_SECONDS: int = Field(default=600, ge=10, le=3600)
    # --- GigaChat: текстовые и мультимодальные проверки ---
    GIGACHAT_CREDENTIALS: SecretStr = SecretStr("")
    GIGACHAT_SCOPE: str = "GIGACHAT_API_PERS"
    GIGACHAT_BASE_URL: str = "https://api.giga.chat/v1"
    GIGACHAT_AUTH_URL: str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    GIGACHAT_MODEL: str = "GigaChat-2"
    GIGACHAT_VISION_MODEL: str = "GigaChat-2-Pro"
    GIGACHAT_CA_BUNDLE_FILE: Optional[str] = "certs/russian_trusted_root_ca_pem.crt"

    # --- HuggingFace (нужен только для генераторов, качающих модели из хаба) ---
    HF_TOKEN: Optional[str] = None

    # --- Пути ---
    PATH_TEMPLATES_EXCEL: str = "doc/template_sen.xlsx"
    PATH_LOCAL_MODELS: str = "./local_models"
    PATH_RESULTS_DIR: str = "./results"
    PATH_LOGS_DIR: str = "./logs"


settings = Settings()
