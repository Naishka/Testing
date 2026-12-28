import logging
import os
from logging.handlers import RotatingFileHandler

from app.core.config import settings

LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s"


def setup_logging() -> None:
    """
    Функция настраивает корневой логгер проекта.

    Сообщения пишутся в консоль и в файл `<PATH_LOGS_DIR>/server.log` с ротацией
    (до 10 МБ на файл, хранится 5 архивных копий). Повторный вызов не добавляет
    обработчики второй раз, поэтому функцию безопасно вызывать при перезагрузке uvicorn.
    """
    root_logger = logging.getLogger()
    if getattr(root_logger, "_project_configured", False):
        return

    os.makedirs(settings.PATH_LOGS_DIR, exist_ok=True)
    formatter = logging.Formatter(LOG_FORMAT)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(logging.INFO)

    file_handler = RotatingFileHandler(
        os.path.join(settings.PATH_LOGS_DIR, "server.log"),
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.DEBUG)

    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    root_logger._project_configured = True

    # Сторонние библиотеки слишком многословны на уровне INFO
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("transformers").setLevel(logging.ERROR)

    logging.info("Система логирования инициализирована.")
