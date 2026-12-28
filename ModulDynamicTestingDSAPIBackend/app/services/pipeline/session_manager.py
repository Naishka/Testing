import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache

from app.models.session_history import HistoryCounts, SessionHistoryEntry

from app.core.config import settings
from app.models.testing_status import ACTIVE_JOBS, TaskInfo, TaskStatus
from app.services.pipeline.typo_service import restore_typo_sessions

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReportMetadata:
    saved_at: datetime
    error: str | None
    counts: HistoryCounts | None


@lru_cache(maxsize=512)
def _read_report_metadata(path: str, modified_at_ns: int, size: int) -> ReportMetadata | None:
    # Размер и mtime в ключе отличают заменённый отчёт от исходного файла.
    try:
        with open(path, encoding="utf-8") as report_file:
            report = json.load(report_file)
    except (OSError, ValueError) as exc:
        logger.warning("Не удалось прочитать отчёт %s: %s", os.path.basename(path), exc)
        return None
    if not isinstance(report, dict):
        return None

    summary = report.get("summary")
    counts = None
    if isinstance(summary, dict):
        passed = summary.get("passed")
        failed = summary.get("failed")
        if type(passed) is int and type(failed) is int and min(passed, failed) >= 0:
            counts = HistoryCounts(passed=passed, failed=failed, unit="checks")

    saved_at = datetime.fromtimestamp(modified_at_ns / 1_000_000_000, timezone.utc)
    timestamp = report.get("timestamp")
    if isinstance(timestamp, str):
        try:
            report_date = datetime.fromisoformat(timestamp)
        except ValueError:
            pass
        else:
            if report_date.tzinfo is not None:
                saved_at = report_date
    error = report.get("error")
    return ReportMetadata(saved_at, str(error) if error else None, counts)


def _report_metadata(path: str | None) -> ReportMetadata | None:
    if not path:
        return None
    try:
        stat = os.stat(path)
    except OSError:
        return None
    return _read_report_metadata(path, stat.st_mtime_ns, stat.st_size)


def _stored_status(status: str | None) -> str:
    return {
        "pending": "not_started",
        "running": "interrupted",
        "completed": "completed",
        "failed": "failed",
    }.get(status, "unknown")


def build_session_history(rows, jobs: dict[str, TaskInfo]) -> list[SessionHistoryEntry]:
    stored = {str(row["id"]): row for row in rows}
    entries = []
    for session_id in stored.keys() | jobs.keys():
        row = stored.get(session_id, {})
        job = jobs.get(session_id)
        report = _report_metadata(job.result_file) if job else None
        started_at = row.get("started_at") or getattr(job, "started_at", None)
        if started_at is not None and started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)

        counts = report.counts if report else None
        if counts is None and row.get("scenario_count"):
            counts = HistoryCounts(passed=row["passed"], failed=row["failed"], unit="scenarios")

        status = job.status.value if job else _stored_status(row.get("status"))
        entries.append(SessionHistoryEntry(
            session_id=session_id,
            assistant_name=row.get("assistant_name") or getattr(job, "assistant_name", None),
            started_at=started_at,
            report_saved_at=report.saved_at if report else None,
            status=status,
            progress=job.progress if job else (row.get("progress") or 0),
            has_report=report is not None and status in {"completed", "failed"},
            counts=counts,
        ))

    earliest = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(entries, key=lambda item: (item.started_at or item.report_saved_at or earliest, item.session_id), reverse=True)


def restore_sessions_from_disk() -> int:
    """
    Функция восстанавливает реестр ACTIVE_JOBS из файлов result_<uuid>.json.

    Благодаря этому после рестарта сервера клиенты могут получить результаты
    прошлых сессий. Если в отчёте записана ошибка, сессия восстанавливается
    со статусом FAILED. Возвращает число восстановленных сессий.
    """
    typo_count = restore_typo_sessions()
    results_dir = settings.PATH_RESULTS_DIR
    if not os.path.isdir(results_dir):
        logger.info("Папка результатов %s не найдена. Восстановление не требуется.", results_dir)
        return typo_count

    count = 0
    for filename in os.listdir(results_dir):
        if not (filename.startswith("result_") and filename.endswith(".json")):
            continue
        session_id = filename[len("result_"):-len(".json")]
        if session_id in ACTIVE_JOBS:
            continue
        file_path = os.path.abspath(os.path.join(results_dir, filename))
        metadata = _report_metadata(file_path)
        if metadata is None:
            continue
        error = metadata.error

        ACTIVE_JOBS[session_id] = TaskInfo(
            session_id=session_id,
            status=TaskStatus.FAILED if error else TaskStatus.COMPLETED,
            progress=100,
            result_file=file_path,
            error=error,
        )
        count += 1

    if count:
        logger.info("Восстановлено сессий из файлов результатов: %d", count)
    return count + typo_count
