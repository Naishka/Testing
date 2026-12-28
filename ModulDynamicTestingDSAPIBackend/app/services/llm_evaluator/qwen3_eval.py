"""Совместимость старого пути импорта; все вызовы выполняет GigaChat."""
from app.services.llm_evaluator.gigachat_eval import GigaChatService, SemanticsChecker

PolzaAiService = GigaChatService
