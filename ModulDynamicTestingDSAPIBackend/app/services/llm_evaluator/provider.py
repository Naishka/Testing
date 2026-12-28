"""Единый провайдер текста и генерации вопросов — GigaChat."""
from app.services.llm_evaluator.gigachat_client import GigaChatClient
from app.services.llm_evaluator.gigachat_eval import GigaChatService
from app.services.llm_evaluator.generation_q import GigaChatGenerator


def build_text_services():
    client = GigaChatClient()
    return GigaChatService(client), GigaChatGenerator(client)
