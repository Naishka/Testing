"""Совместимость интерфейса текстовой оценки после перехода на GigaChat."""
from app.services.llm_evaluator.gigachat_eval import GigaChatService


class LLMService(GigaChatService):
    def __init__(self, model=None):
        super().__init__(model=model)
