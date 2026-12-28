"""
Формирование итоговых отчётов сессии тестирования (JSON и Excel).

Функции модуля не зависят от сети, моделей и БД, поэтому покрываются
юнит-тестами (tests/test_report_writer.py).
"""
import json
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd

from app.core.constants import SHEET_NAME_BY_CATEGORY
from app.models.pipeline_model import FullTestResult, TestStats
from app.services.pipeline.qa_dataset import build_qa_pairs

logger = logging.getLogger(__name__)

# Максимальная длина текста в ячейке Excel
EXCEL_CELL_LIMIT = 32767


def calculate_stats(results: List[Dict[str, Any]]) -> TestStats:
    """
    Функция считает сводку по всем проверкам всех сценариев.
    В процент успеха входят только проверки со статусами PASS и FAIL.
    """
    statuses = [
        check.get("status")
        for obj in results
        for scenarios in obj["categories"].values()
        for scenario in scenarios
        for check in scenario["checks"].values()
    ]
    passed = statuses.count("PASS")
    failed = statuses.count("FAIL")
    decisive = passed + failed
    return TestStats(
        totalTests=len(statuses),
        passed=passed,
        failed=failed,
        successRate=round(passed / decisive * 100, 2) if decisive else 0.0,
    )


def _to_cell(value: Any) -> Any:
    """Функция приводит значение к типу, который openpyxl умеет записать в ячейку."""
    if value is None or isinstance(value, (str, int, float, bool)):
        result = value
    else:
        result = json.dumps(value, ensure_ascii=False, default=str)
    if isinstance(result, str) and len(result) > EXCEL_CELL_LIMIT:
        result = result[:EXCEL_CELL_LIMIT - 3] + "..."
    return result


def build_excel_rows(results: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Функция «уплощает» иерархический отчёт в строки по категориям.
    Колонки: объект, шаблон, вопрос, ответ бота, затем по колонке на каждую проверку
    (заголовок — displayName проверки, значение — value).
    """
    sheets: Dict[str, List[Dict[str, Any]]] = {}
    for obj in results:
        for category, scenarios in obj["categories"].items():
            for scenario in scenarios:
                meta = scenario["metadata"]
                row = {
                    "Объект": obj["objectName"],
                    "Шаблон": meta.get("template"),
                    "Сгенерированный вопрос": meta.get("generatedQuestion"),
                    "Ответ бота": meta.get("botResponse"),
                    "Полный ответ бота": meta.get("fullBotResponse"),
                }
                if meta.get("reviewedByUser"):
                    row.update({"Вопрос до правки": meta.get("originalQuestion"),
                                "Вопрос изменён вручную": meta.get("humanEdited"),
                                "Ожидаемая модальность": meta.get("expectedModality"),
                                "Ожидаемые признаки": meta.get("expectedAttributes"),
                                "Источник вопроса": meta.get("questionProvenance")})
                for check in scenario["checks"].values():
                    row[check["displayName"]] = check["value"]
                sheets.setdefault(category, []).append({k: _to_cell(v) for k, v in row.items()})
    return sheets


def write_excel_report(path: str, results: List[Dict[str, Any]]) -> bool:
    """Функция записывает Excel-отчёт (лист на категорию). Возвращает False, если данных нет."""
    sheets = build_excel_rows(results)
    if not sheets:
        return False
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for category, rows in sheets.items():
            # Имя листа Excel ограничено 31 символом
            sheet_name = SHEET_NAME_BY_CATEGORY.get(category, category)[:31]
            pd.DataFrame(rows).to_excel(writer, sheet_name=sheet_name, index=False)
    return True


def save_reports(results_dir: str, session_id: str, mode: str, results: List[Dict[str, Any]],
                 error: Optional[str] = None) -> str:
    """
    Функция сохраняет JSON-отчёт (основной формат, его отдаёт API) и Excel-отчёт
    в каталог `results_dir`. Возвращает путь к JSON-файлу.
    Сбой записи Excel логируется и не считается ошибкой сессии.
    """
    os.makedirs(results_dir, exist_ok=True)
    report = FullTestResult(
        sessionId=session_id,
        timestamp=datetime.now().isoformat(),
        testingMode=mode,
        summary=calculate_stats(results),
        results=results,
        error=error,
        qaPairs=build_qa_pairs(results),
    )
    json_path = os.path.abspath(os.path.join(results_dir, f"result_{session_id}.json"))
    with open(json_path, "w", encoding="utf-8") as f:
        f.write(report.model_dump_json(indent=2))

    with open(os.path.join(results_dir, f"qa_{session_id}.jsonl"), "w", encoding="utf-8") as f:
        for pair in report.qaPairs:
            f.write(json.dumps(pair, ensure_ascii=False) + "\n")

    excel_path = os.path.join(results_dir, f"report_{session_id}.xlsx")
    try:
        if write_excel_report(excel_path, results):
            logger.info("[%s] Excel-отчёт сохранён: %s", session_id, excel_path)
        else:
            logger.warning("[%s] Excel-отчёт не создан: нет данных.", session_id)
    except Exception as e:
        logger.error("[%s] Ошибка при записи Excel: %s", session_id, e, exc_info=True)

    return json_path
