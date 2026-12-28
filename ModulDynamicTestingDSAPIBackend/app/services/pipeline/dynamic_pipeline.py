import gc
import asyncio
import logging
from app.services.validators.selection import selected_scope, active
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.constants import (
    GEO_PLACEHOLDER, MULTITURN_SEPARATOR, OBJECT_PLACEHOLDER, GenerationMethod, ValidatorType,
)
from app.models.testing_status import ACTIVE_JOBS, TaskInfo, TaskStatus
from app.services.clients.bot_client import IBotClient
from app.services.files_repositories.base import ITemplateRepository
from app.services.generation.base import IQuestionGenerator
from app.services.generation.entity_matching import contains_entity, question_issues
from app.services.generation.semantic_guard import SemanticGuard
from app.services.pipeline.report_writer import save_reports
from app.services.repositories.execution_repo import ExecutionRepository
from app.services.validators.factory import ValidatorFactory
from app.services.validators.general_metadata_val import MetadataValidator
from app.services.validators.modality_detector import ModalityDetector

logger = logging.getLogger(__name__)

# Прогресс сессии пишется в БД не чаще, чем раз в столько базовых вопросов
DB_PROGRESS_EVERY = 5


@dataclass
class BaseQuery:
    """Базовый вопрос: шаблон с подставленными объектом и (опционально) геообъектом."""
    template: str
    text: str
    geo_name: Optional[str] = None

    @property
    def is_multiturn(self) -> bool:
        return MULTITURN_SEPARATOR in self.text


def expand_template(template: str, obj_name: str, geo_objects: List[str]) -> List[BaseQuery]:
    """
    Функция подставляет объект в шаблон и размножает его по геообъектам.

    Шаблон с <Геообъект> даёт по вопросу на каждый геообъект; если геообъекты
    не переданы, такой шаблон пропускается (возвращается пустой список).
    """
    text = template.replace(OBJECT_PLACEHOLDER, obj_name)
    if OBJECT_PLACEHOLDER not in template and not contains_entity(text, obj_name):
        stripped = text.rstrip()
        punctuation = stripped[-1] if stripped.endswith(("?", "!", ".")) else ""
        if punctuation:
            stripped = stripped[:-1].rstrip()
        text = f"{stripped} {obj_name}{punctuation}"
    if GEO_PLACEHOLDER not in text:
        return [BaseQuery(template, text)]
    return [BaseQuery(template, text.replace(GEO_PLACEHOLDER, geo), geo) for geo in geo_objects]


def _free_gpu_memory() -> None:
    """Функция освобождает кэш CUDA после сессии, если torch и GPU доступны."""
    gc.collect()
    try:
        import torch
    except ImportError:
        return
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


class IntegratedDynamicPipeline:
    """
    Оркестратор динамического тестирования диалогового бота.

    Для каждого объекта (ОФФ) и шаблона пайплайн:
      1. строит базовые вопросы (expand_template);
      2. для одиночного вопроса генерирует вариации, отправляет каждую боту,
         определяет модальность ответа и прогоняет подходящий валидатор
         и проверки метаданных;
      3. для многоактового шаблона (шаги через «|») проводит диалог по шагам
         и проверяет его целиком;
      4. сохраняет каждую итерацию в БД, а в конце — JSON и Excel-отчёты.

    Пайплайн создаётся один раз при старте приложения (см. container.py)
    и обслуживает все сессии; клиент бота передаётся на каждую сессию отдельно.
    """

    def __init__(self,
                 validator_factory: ValidatorFactory,
                 generator: IQuestionGenerator,
                 metadata_valid: MetadataValidator,
                 template_repo: ITemplateRepository,
                 execution_repo: Optional[ExecutionRepository] = None,
                 questions_per_template: int = None, semantic_guard=None,
                 local_generator=None, typo_generator=None):
        self.factory = validator_factory
        self.generator = generator
        self.local_generator = local_generator
        self.typo_generator = typo_generator
        if local_generator is not None:
            from app.services.generation.labeled_dataset import LabeledDatasetBuilder
            self.dataset_builder = LabeledDatasetBuilder(local_generator)
        else:
            self.dataset_builder = None
        self.semantic_guard = semantic_guard or SemanticGuard(None)
        self.metadata_valid = metadata_valid
        self.template_repo = template_repo
        self.execution_repo = execution_repo
        self.questions_per_template = questions_per_template or settings.GENERATED_QUESTIONS_COUNT
        self.modality_detector = ModalityDetector()

    async def generate_dataset(self, request, progress=None, cancel_control=None):
        """Генерация разметки через тот же экземпляр локальной стратегии."""
        if self.dataset_builder is None:
            raise RuntimeError("Локальный генератор не подключён в composition root")
        return await asyncio.to_thread(self.dataset_builder.build, request, progress, cancel_control)

    def generation_description(self):
        local = self.local_generator
        strategies = getattr(getattr(local, "strategies", None), "generators", [])
        return {"pipeline": type(self).__name__, "interface": "IQuestionGenerator",
                "composite": "MultiStrategyGenerator", "local_generator": type(local).__name__,
                "morphology_engine": type(getattr(local, "engine", None)).__name__,
                "strategies": [type(strategy).__name__ for strategy in strategies],
                "shared_with_dynamic_testing": local is not None and any(item is local for item in getattr(self.generator, "generators", [])),
                "shared_typos_with_settings": self.typo_generator is not None and any(item is self.typo_generator for item in strategies)}

    def default_templates(self) -> List[str]:
        """Метод возвращает шаблоны из файлового репозитория (если клиент их не передал)."""
        return [t.text for t in self.template_repo.get_all_templates()]

    # ------------------------------------------------------------------
    # Главный сценарий
    # ------------------------------------------------------------------
    @selected_scope
    async def process_dynamic_testing(self, session_id: str, mode: str, objs: List[str], bot_client: IBotClient,
                                      assistant_id: int, geo_objs: Optional[List[str]] = None,
                                      templates: Optional[List[str]] = None, generation_config=None, validation_categories=None, reviewed_questions=None, selected_checks=None) -> None:
        """
        Метод выполняет сессию тестирования в фоне и обновляет её состояние в ACTIVE_JOBS и БД.
        Отчёт сохраняется всегда, даже при сбое: в этом случае он частичный и содержит текст ошибки.
        """
        job = ACTIVE_JOBS.get(session_id)
        if job is None:
            logger.error("[%s] Сессия не зарегистрирована в ACTIVE_JOBS", session_id)
            return

        from app.services.generation.configured_generator import ConfiguredGenerator
        from app.services.generation.runtime_settings import GenerationSettings
        generator = ConfiguredGenerator(self.generator, generation_config or GenerationSettings(), typo_generator=self.typo_generator)

        geo_objs = geo_objs or []
        templates = templates or self.default_templates()
        results_by_object: Dict[str, Dict[str, Any]] = {}
        error: Optional[str] = None
        job.status = TaskStatus.RUNNING
        await self._update_db_progress(session_id, 0, "running")
        logger.info("[%s] Старт тестирования. Режим: %s, объектов: %d, шаблонов: %d",
                    session_id, mode, len(objs), len(templates))

        try:
            if not templates and reviewed_questions is None:
                raise ValueError("Список шаблонов пуст: передайте templates в запросе или заполните Excel-файл.")

            if reviewed_questions is None:
                plan = {obj: [q for t in templates for q in expand_template(t, obj, geo_objs)] for obj in objs}
            else:
                from app.models.dataset_model import identity
                plan = {obj: [q for q in reviewed_questions if q.object is not None and identity(q.object) == identity(obj)]
                        for obj in objs}
                objectless = [q for q in reviewed_questions if q.object is None]
                if objectless:
                    plan[None] = objectless
            total = sum(len(queries) for queries in plan.values())
            skipped = sum(1 for t in templates if GEO_PLACEHOLDER in t) if not geo_objs else 0
            if skipped:
                logger.warning("[%s] Пропущено шаблонов с %s (не переданы geo_objects): %d",
                               session_id, GEO_PLACEHOLDER, skipped)
            if total == 0:
                raise ValueError("Нет ни одного вопроса для тестирования (проверьте шаблоны и геообъекты).")

            done = 0
            for obj_name, queries in plan.items():
                logger.info("[%s] Тестирование объекта: %s", session_id, obj_name)
                categories = {key: [] for key in
                              ("textValidation", "imageValidation", "mapValidation", "multiTurnValidation")}
                display_name = obj_name.capitalize() if obj_name else "Запросы без конкретного объекта"
                results_by_object[obj_name] = {"objectName": display_name, "categories": categories}

                for base_query in queries:
                    if reviewed_questions is not None:
                        await self._run_single(session_id, mode, obj_name,
                            BaseQuery(base_query.template, base_query.text, base_query.location), bot_client, assistant_id,
                            categories, validation_categories=validation_categories, prepared_question=base_query)
                    elif base_query.is_multiturn:
                        await self._run_multiturn(session_id, mode, obj_name, base_query, bot_client,
                                                  assistant_id, categories, validation_categories=validation_categories)
                    else:
                        await self._run_single(session_id, mode, obj_name, base_query, bot_client,
                                               assistant_id, categories, generator=generator, validation_categories=validation_categories)
                    done += 1
                    self._set_progress(job, done, total)
                    if done % DB_PROGRESS_EVERY == 0:
                        await self._update_db_progress(session_id, job.progress)

            logger.info("[%s] Все тесты завершены.", session_id)
        except Exception as e:
            logger.error("[%s] Критический сбой: %s", session_id, e, exc_info=True)
            error = str(e)
        finally:
            await bot_client.aclose()
            await self._finalize(job, session_id, mode, results_by_object, error)

    # ------------------------------------------------------------------
    # Шаги сценария
    # ------------------------------------------------------------------
    async def _run_single(self, session_id: str, mode: str, obj_name: str | None, base_query: BaseQuery,
                          bot_client: IBotClient, assistant_id: int, categories: Dict[str, list], generator=None, validation_categories=None, prepared_question=None) -> None:
        """Метод тестирует одиночный вопрос: генерирует вариации и проверяет ответ на каждую."""
        variations = [(prepared_question.text, prepared_question.method_id)] if prepared_question is not None else await (generator or self.generator).generate(
            base_query.text, count=self.questions_per_template,
            obj_name=obj_name, geo_name=base_query.geo_name, allow_llm=mode == "llm",
        )

        valid_indices = [i for i, (q, _) in enumerate(variations)
                         if not question_issues(q, obj_name, base_query.geo_name)]
        reviewed = [] if prepared_question is not None else await self.semantic_guard.review(
            base_query.text, [variations[i][0] for i in valid_indices], enabled=mode == "llm")
        semantic_checks = dict(zip(valid_indices, reviewed))
        for index, (question, gen_method_id) in enumerate(variations):
            issues = question_issues(question, obj_name, base_query.geo_name)
            generation_check = {
                "status": "FAIL" if issues else "PASS",
                "displayName": "Сохранение объекта и структуры вопроса",
                "value": ", ".join(issues) if issues else "Объект и геообъект сохранены",
                "details": {"issues": issues, "semanticReviewRequired": True},
            }
            semantic_check = semantic_checks.get(index, {
                "status": "SKIPPED", "displayName": "Смысл и корректность перефразировки",
                "value": "Вопрос не прошёл структурную проверку", "details": None})
            preparation_meta = {}
            if prepared_question is not None:
                preparation_meta = {
                    "reviewedByUser": True, "originalQuestion": prepared_question.original_text,
                    "humanEdited": question != prepared_question.original_text,
                    "expectedModality": prepared_question.modality,
                    "expectedAttributes": prepared_question.attributes,
                    "questionProvenance": prepared_question.provenance,
                    "preparedQuestionId": prepared_question.id,
                }
                if prepared_question.class_template is not None:
                    preparation_meta.update(expectedClassTemplate=prepared_question.class_template,
                                            expectedClassificationSlots=prepared_question.classification_slots,
                                            geoName=base_query.geo_name)
                generation_check = {
                    "status": "INFO", "displayName": "Подготовка вопроса пользователем",
                    "value": "Отправлен утверждённый текст без повторной генерации",
                    "details": {"structuralIssues": issues, "humanEdited": preparation_meta["humanEdited"]},
                }
                semantic_check = {"status": "INFO", "displayName": "Проверка вопроса перед отправкой",
                                  "value": "Пользователь подтвердил список; автоматическая смысловая проверка не выполнялась"}
            if prepared_question is None and (issues or semantic_check["status"] != "PASS"):
                categories["textValidation"].append({
                    "metadata": {"template": base_query.template, "generatedQuestion": question,
                                 "expectedObject": obj_name, "generationMethodId": gen_method_id,
                                 "geoName": base_query.geo_name},
                    "checks": {"generation_integrity": generation_check,
                               "generation_semantics": semantic_check},
                })
                continue
            logger.debug("[%s] Запрос к боту: %s", session_id, question)
            bot_response = await bot_client.send_query(question)

            category_key, validator_id = self.modality_detector.detect(bot_response, question)
            if validation_categories is not None and category_key not in validation_categories:
                scenario = {"metadata": {"template": base_query.template, "generatedQuestion": question,
                                         "expectedObject": obj_name, "generationMethodId": gen_method_id,
                                         "fullBotResponse": bot_response, "botResponse": None, **preparation_meta},
                            "checks": {**({"generation_integrity": generation_check, "generation_semantics": semantic_check} if prepared_question is not None else {}), "validation_selection": {"status": "SKIPPED", "displayName": "Выбор проверок",
                                                                 "value": "Эта категория отключена в настройках запуска"}}}
                categories[category_key].append(scenario)
                if self.execution_repo:
                    await self.execution_repo.save_test_result(session_id=session_id, assistant_id=assistant_id,
                        object_name=obj_name, query=question, bot_response=bot_response, test_result=scenario,
                        template_text=base_query.template, geo_name=base_query.geo_name, method_id=gen_method_id)
                continue
            validator = self.factory.get_validator(validator_id)
            result = await validator.validate(base_query.template, question, bot_response, mode, obj_name=obj_name or "")
            metadata_checks = await self.metadata_valid.get_metadata_checks(
                bot_res=bot_response, query=question, obj_name=obj_name, mode=mode,
            )

            # Валидатор текста возвращает один сценарий, валидаторы медиа — список
            scenarios = result if isinstance(result, list) else [result]
            for scenario in scenarios:
                scenario["metadata"].update({"expectedObject": obj_name, "generationMethodId": gen_method_id,
                                             "geoName": base_query.geo_name, **preparation_meta})
                scenario["checks"]["generation_integrity"] = generation_check
                scenario["checks"]["generation_semantics"] = semantic_check
                scenario["checks"].update(metadata_checks)
                categories[category_key].append(scenario)
                if self.execution_repo:
                    await self.execution_repo.save_test_result(
                        session_id=session_id, assistant_id=assistant_id, object_name=obj_name,
                        query=question, bot_response=bot_response, test_result=scenario,
                        template_text=base_query.template, geo_name=base_query.geo_name,
                        method_id=gen_method_id,
                    )

    async def _run_multiturn(self, session_id: str, mode: str, obj_name: str, base_query: BaseQuery,
                             bot_client: IBotClient, assistant_id: int, categories: Dict[str, list], validation_categories=None) -> None:
        """Метод проводит многоактовый диалог по шагам шаблона и проверяет его целиком."""
        if (not active("contextRetentionNLU") and not active("dialogueCoherenceLLM")) or (validation_categories is not None and "multiTurnValidation" not in validation_categories):
            categories["multiTurnValidation"].append({
                "metadata": {"template": base_query.template, "generatedQuestion": base_query.text},
                "checks": {"validation_selection": {"status": "SKIPPED", "displayName": "Выбор проверок",
                                                     "value": "Многоактовые диалоги отключены"}}})
            return
        steps = [s.strip() for s in base_query.text.split(MULTITURN_SEPARATOR) if s.strip()]
        dialog_history = []
        for step_query in steps:
            logger.debug("[%s] Акт диалога: %s", session_id, step_query)
            dialog_history.append({"query": step_query, "bot_res": await bot_client.send_query(step_query)})

        validator = self.factory.get_validator(ValidatorType.MULTITURN)
        result = await validator.validate_chain(base_query.template, dialog_history, mode)
        categories["multiTurnValidation"].append(result)

        if self.execution_repo:
            # В bot_responses сохраняется ответ последнего шага: по нему проверяется удержание контекста
            await self.execution_repo.save_test_result(
                session_id=session_id, assistant_id=assistant_id, object_name=obj_name,
                query=base_query.text, bot_response=dialog_history[-1]["bot_res"], test_result=result,
                template_text=base_query.template, geo_name=base_query.geo_name,
                method_id=int(GenerationMethod.SIMPLE), is_multiturn=True,
            )

    # ------------------------------------------------------------------
    # Состояние сессии
    # ------------------------------------------------------------------
    @staticmethod
    def _set_progress(job: TaskInfo, done: int, total: int) -> None:
        # 100% выставляется только после сохранения отчёта, поэтому здесь максимум 99
        job.progress = min(99, int(done / total * 100))

    async def _update_db_progress(self, session_id: str, progress: int, status: Optional[str] = None) -> None:
        if self.execution_repo:
            await self.execution_repo.update_session_progress(session_id, progress, status)

    async def _finalize(self, job: TaskInfo, session_id: str, mode: str,
                        results_by_object: Dict[str, Dict[str, Any]], error: Optional[str]) -> None:
        """Метод сохраняет отчёты и выставляет итоговый статус сессии в памяти и в БД."""
        try:
            job.result_file = save_reports(settings.PATH_RESULTS_DIR, session_id, mode,
                                           list(results_by_object.values()), error)
            logger.info("[%s] Отчёты сохранены: %s", session_id, job.result_file)
        except Exception as e:
            logger.error("[%s] Ошибка сохранения отчётов: %s", session_id, e, exc_info=True)
            error = error or f"Ошибка записи файлов: {e}"

        if error:
            job.status, job.error = TaskStatus.FAILED, error
        else:
            job.status, job.progress = TaskStatus.COMPLETED, 100
        await self._update_db_progress(session_id, job.progress, job.status.value)
        _free_gpu_memory()
