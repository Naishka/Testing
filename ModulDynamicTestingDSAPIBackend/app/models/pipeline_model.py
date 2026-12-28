"""
Pydantic-модели итогового JSON-отчёта.

Структура отчёта: сессия -> объекты (ОФФ) -> категории (text/image/map/multiTurn)
-> сценарии (один вопрос или диалог) -> набор проверок.
"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class CheckResult(BaseModel):
    """Результат одной элементарной проверки."""
    status: str  # PASS, FAIL, WARNING, SKIPPED, INFO
    displayName: str
    value: Any
    details: Optional[Any] = None


class ScenarioMetadata(BaseModel):
    """Контекст сценария: шаблон, отправленный вопрос и ответ бота."""
    template: str
    generatedQuestion: str
    botResponse: Optional[Any] = None
    fullBotResponse: Optional[Any] = None
    expectedObject: Optional[str] = None
    generationMethodId: Optional[int] = None
    geoName: Optional[str] = None
    reviewedByUser: Optional[bool] = None
    originalQuestion: Optional[str] = None
    humanEdited: Optional[bool] = None
    expectedModality: Optional[str] = None
    expectedAttributes: Optional[Dict[str, str]] = None
    questionProvenance: Optional[Dict[str, Any]] = None
    preparedQuestionId: Optional[str] = None


class ScenarioResult(BaseModel):
    metadata: ScenarioMetadata
    checks: Dict[str, CheckResult]


class ObjectResult(BaseModel):
    objectName: str
    categories: Dict[str, List[ScenarioResult]]


class TestStats(BaseModel):
    """Сводка по всем проверкам сессии. successRate считается в процентах."""
    totalTests: int
    passed: int
    failed: int
    successRate: float


class FullTestResult(BaseModel):
    sessionId: str
    timestamp: str
    testingMode: str
    summary: TestStats
    results: List[ObjectResult]
    qaPairs: List[Dict[str, Any]] = Field(default_factory=list)
    # Текст ошибки, если сессия завершилась досрочно (отчёт тогда частичный)
    error: Optional[str] = None
