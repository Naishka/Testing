import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from app.models.session_history import DynamicTaskInfo
from app.models.testing_status import TaskInfo, TaskStatus
from app.services.pipeline.session_manager import build_session_history


def db_row(session_id, status, **values):
    return {
        "id": session_id,
        "assistant_name": "ЭкоБот",
        "started_at": datetime(2026, 11, 20, 4, 0),
        "progress": 0,
        "status": status,
        **values,
    }


class SessionHistoryTests(unittest.TestCase):
    def test_distinguishes_live_jobs_from_stale_database_records(self):
        rows = [
            db_row("queued", "pending"),
            db_row("stale", "running"),
            db_row("live", "pending"),
        ]
        jobs = {"live": DynamicTaskInfo(session_id="live", status=TaskStatus.RUNNING, progress=42)}

        entries = {row.session_id: row for row in build_session_history(rows, jobs)}

        self.assertEqual(entries["queued"].status, "not_started")
        self.assertEqual(entries["stale"].status, "interrupted")
        self.assertEqual(entries["live"].status, "running")
        self.assertEqual(entries["live"].progress, 42)
        self.assertEqual(entries["live"].started_at.tzinfo, timezone.utc)

    def test_prefers_report_checks_preserves_database_only_runs_and_file_only_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory, "result.json")
            report_path.write_text(json.dumps({
                "timestamp": "2026-11-25T04:30:00+00:00",
                "summary": {"passed": 3, "failed": 8},
            }))
            file_job = TaskInfo(session_id="file-only", status=TaskStatus.COMPLETED, result_file=str(report_path))
            done_job = TaskInfo(session_id="done", status=TaskStatus.FAILED, result_file=str(report_path))
            rows = [
                db_row("done", "failed", passed=1, failed=0, scenario_count=1),
                db_row("database-only", "completed", passed=2, failed=1, scenario_count=3),
            ]
            entries = build_session_history(rows, {"done": done_job, "file-only": file_job})

        self.assertEqual(entries[0].session_id, "file-only")
        self.assertIsNone(entries[0].started_at)
        self.assertEqual(entries[0].report_saved_at.day, 25)
        by_id = {entry.session_id: entry for entry in entries}
        self.assertTrue(by_id["done"].has_report)
        self.assertEqual(by_id["done"].status, "failed")
        self.assertEqual(by_id["done"].counts.failed, 8)
        self.assertEqual(by_id["done"].counts.unit, "checks")
        self.assertFalse(by_id["database-only"].has_report)
        self.assertEqual(by_id["database-only"].counts.unit, "scenarios")
        self.assertNotIn("result_file", by_id["done"].model_dump())
