from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.testing_status import TaskInfo


class DynamicTaskInfo(TaskInfo):
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    assistant_name: str | None = None


class HistoryCounts(BaseModel):
    passed: int
    failed: int
    unit: Literal["checks", "scenarios"]


class SessionHistoryEntry(BaseModel):
    session_id: str
    assistant_name: str | None = None
    started_at: datetime | None = None
    report_saved_at: datetime | None = None
    status: Literal["pending", "running", "completed", "failed", "not_started", "interrupted", "unknown"]
    progress: int = 0
    has_report: bool = False
    counts: HistoryCounts | None = None


class RejectedLaunchAttempt(BaseModel):
    attempt_id: UUID
    assistant_name: str
    started_at: datetime
    message: str
    status: Literal["rejected"] = "rejected"


class SessionHistory(BaseModel):
    sessions: list[SessionHistoryEntry]
    database_available: bool
    attempts: list[RejectedLaunchAttempt] = Field(default_factory=list)
