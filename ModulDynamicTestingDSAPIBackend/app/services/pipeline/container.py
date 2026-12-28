"""
Сборка зависимостей пайплайна (composition root).

Здесь в одном месте создаются все тяжёлые сервисы: локальные нейросети,
LLM-клиенты, генераторы и валидаторы. Функция build_pipeline вызывается
один раз при старте приложения (lifespan в main.py), поэтому импорт модулей
API больше не загружает модели, а набор стратегий меняется в одном файле.
"""
import logging
from typing import Any, Dict

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.services.files_repositories.excel_repo import ExcelTemplateRepository
from app.services.generation.hybrid_generator import MultiStrategyGenerator
from app.services.generation.strategies import SimpleGenerator, TyposGenerator
from app.services.generation.pymorphy_engine import PymorphyEngine
from app.services.generation.template_generator import TemplateQuestionGenerator, WordOrderGenerator
from app.services.generation.semantic_guard import SemanticGuard
from app.services.image_validation.checkers import ImageChecker
from app.services.image_validation.map_classifier import MapClassifier
from app.services.image_validation.map_semantic_validator import MapSemanticValidator
from app.services.image_validation.nsfw_checker import ImageSafetyValidator
from app.services.llm_evaluator.provider import build_text_services
from app.services.llm_evaluator.gigachat_eval import SemanticsChecker
from app.services.llm_evaluator.vision_service import VisionLL_Service
from app.services.pipeline.dynamic_pipeline import IntegratedDynamicPipeline
from app.services.repositories.execution_repo import ExecutionRepository
from app.services.text_validation.checkers import TextChecker, TextCheckerPiiFIO
from app.services.text_validation.neural_checkers import NeuralValidator
from app.services.text_validation.spelling import LocalSpellingChecker
from app.services.validators.factory import ValidatorFactory
from app.services.validators.general_metadata_val import MetadataValidator
from app.services.validators.metadata_validator import (
    MultimediaSyncChecker, PerformanceChecker, RecognitionChecker, RetrievalChecker,
)

logger = logging.getLogger(__name__)


def build_local_question_generator(typo_generator=None):
    """Лёгкая сборка локальных стратегий для существующего фреймворка."""
    typos = typo_generator or TyposGenerator()
    strategies = MultiStrategyGenerator([SimpleGenerator(), WordOrderGenerator(), typos],
                                       strict=True, quota_policy="all")
    return TemplateQuestionGenerator(PymorphyEngine(), strategies)


def build_services() -> Dict[str, Any]:
    """Функция создаёт низкоуровневые сервисы, которые используют валидаторы."""
    llm, question_generator = build_text_services()
    return {
        'llm': llm,
        'question_generator': question_generator,
        'vlm': VisionLL_Service(llm.client),
        'text_checker': TextChecker(),
        'pii': TextCheckerPiiFIO(),
        'neural': NeuralValidator(),
        'speller': LocalSpellingChecker(),
        'img_checker': ImageChecker(),
        'nsfw': ImageSafetyValidator(),
        'map_classifier': MapClassifier(),
        'map_semantic': MapSemanticValidator(llm),
    }


def build_pipeline() -> IntegratedDynamicPipeline:
    """
    Функция собирает пайплайн тестирования.

    Локальный генератор используется и при разметке, и при тестировании.
    Для тестирования доступна также генерация через GigaChat.
    """
    logger.info("Инициализация сервисов и нейронных моделей...")
    services = build_services()

    typo_generator = TyposGenerator()
    local_generator = build_local_question_generator(typo_generator)
    generator = MultiStrategyGenerator([
        local_generator,
        services['question_generator'],
    ])
    metadata_validator = MetadataValidator([
        RetrievalChecker(),
        RecognitionChecker(),
        MultimediaSyncChecker(),
        PerformanceChecker(),
        SemanticsChecker(services['llm']),
    ])

    pipeline = IntegratedDynamicPipeline(
        validator_factory=ValidatorFactory(services),
        generator=generator,
        local_generator=local_generator,
        typo_generator=typo_generator,
        semantic_guard=SemanticGuard(services['llm']),
        metadata_valid=metadata_validator,
        template_repo=ExcelTemplateRepository(settings.PATH_TEMPLATES_EXCEL),
        execution_repo=ExecutionRepository(session_factory=AsyncSessionLocal),
    )
    logger.info("Пайплайн тестирования готов.")
    return pipeline
