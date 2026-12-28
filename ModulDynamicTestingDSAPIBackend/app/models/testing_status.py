from enum import Enum
from typing import Dict, Optional

from pydantic import BaseModel


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskInfo(BaseModel):
    """Состояние фоновой задачи тестирования, которое отдаёт эндпоинт /status."""
    session_id: str
    status: TaskStatus
    progress: int = 0  # Процент выполнения, 0..100
    result_file: Optional[str] = None
    error: Optional[str] = None


# Реестр задач в памяти процесса.
# Ограничение: реестр не разделяется между воркерами uvicorn, поэтому сервер
# запускается с одним воркером. После рестарта завершённые сессии
# восстанавливаются из файлов результатов (см. session_manager.restore_sessions_from_disk).
ACTIVE_JOBS: Dict[str, TaskInfo] = {}
