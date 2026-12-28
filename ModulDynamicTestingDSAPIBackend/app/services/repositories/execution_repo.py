import hashlib
import logging
import uuid
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy import func, select, text
import json
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.constants import TEST_METHOD_IDS
from app.models.db_models import (
    BotEndpoint, BotResponse, GeneratedQuestion, GeoObject, QuestionTemplate, SessionGeoObject,
    SessionTemplate, SessionTestObject, TestCase, TestObject, TestSession, TestStep, TestStepLog, User,
    UserAssistantAccess, ValidationCheck, VirtualAssistant,
)
from app.services.clients.bot_response import dig, extract_answer_text

logger = logging.getLogger(__name__)

FINAL_STATUSES = {"completed", "failed"}


class UserNotFoundError(LookupError):
    """Исключение выбрасывается, если сессию пытаются создать для несуществующего пользователя."""


class ExecutionRepository:
    """
    Репозиторий фиксирует в PostgreSQL весь процесс тестирования.

    Иерархия записей одной итерации:
    test_sessions -> generated_questions -> test_step -> test_step_log -> test_cases
    -> bot_responses + validation_checks.

    Ошибки при сохранении результатов отдельных вопросов логируются и не прерывают
    тестирование: отчёт в файлах важнее полноты записи в БД. Ошибки при создании
    сессии, напротив, пробрасываются, чтобы API вернул клиенту 4xx/5xx.
    """

    def __init__(self, session_factory: async_sessionmaker):
        self.session_factory = session_factory

    # ------------------------------------------------------------------
    # Справочники: поиск или создание записи (без учёта регистра)
    # ------------------------------------------------------------------
    @staticmethod
    async def _get_or_create(session: AsyncSession, model, text_column, value: str, **fields) -> int:
        """
        Метод ищет запись `model`, у которой `text_column` совпадает с `value` без учёта регистра
        и остальные поля равны `fields`. Если записи нет, она создаётся. Возвращается её id.
        """
        stmt = select(model.id).where(func.lower(text_column) == value.lower())
        for name, field_value in fields.items():
            stmt = stmt.where(getattr(model, name) == field_value)
        existing_id = (await session.execute(stmt.limit(1))).scalar_one_or_none()
        if existing_id is not None:
            return existing_id

        obj = model(**{text_column.key: value}, **fields)
        session.add(obj)
        await session.flush()
        return obj.id

    async def _get_or_create_object(self, session, assistant_id: int, name: str) -> int:
        return await self._get_or_create(session, TestObject, TestObject.name_obj_ru, name, assistant_id=assistant_id)

    async def _get_or_create_geo(self, session, assistant_id: int, name: str) -> int:
        return await self._get_or_create(session, GeoObject, GeoObject.name_geo_ru, name, assistant_id=assistant_id)

    async def _get_or_create_template(self, session, assistant_id: int, text: str) -> int:
        # Шаблоны сравниваются точно: регистр плейсхолдеров значим
        stmt = select(QuestionTemplate.id).where(
            QuestionTemplate.assistant_id == assistant_id, QuestionTemplate.template_text == text,
        ).limit(1)
        existing_id = (await session.execute(stmt)).scalar_one_or_none()
        if existing_id is not None:
            return existing_id
        template = QuestionTemplate(assistant_id=assistant_id, template_text=text, is_active=True)
        session.add(template)
        await session.flush()
        return template.id

    @staticmethod
    async def _link(session, table, rows: Iterable[Dict[str, Any]]) -> None:
        """Метод вставляет связи «сессия — сущность», пропуская уже существующие."""
        rows = list(rows)
        if rows:
            await session.execute(pg_insert(table).values(rows).on_conflict_do_nothing())

    # ------------------------------------------------------------------
    # Сессия тестирования
    # ------------------------------------------------------------------
    async def init_session(
            self,
            session_id: str,
            user_id: int,
            mode: str,
            assistant_name: str,
            assistant_code: Optional[str],
            endpoint_url: str,
            api_token: Optional[str],
            objects: List[str],
            geo_objects: List[str],
            templates: List[str],
            request_snapshot: Optional[Dict[str, Any]] = None,
    ) -> Tuple[int, int]:
        """
        Метод в одной транзакции регистрирует новую сессию тестирования.

        Создаёт (или находит) ассистента и эндпоинт, выдаёт пользователю доступ
        к ассистенту, создаёт запись test_sessions и связывает с ней выбранные
        объекты, геообъекты и шаблоны. Возвращает (assistant_id, endpoint_id).
        Выбрасывает UserNotFoundError, если пользователя нет в БД.
        """
        sid = uuid.UUID(session_id)
        async with self.session_factory() as session:
            async with session.begin():
                if await session.get(User, user_id) is None:
                    raise UserNotFoundError(f"Пользователь с id={user_id} не найден")

                assistant_name = assistant_name.strip()
                assistant_id = None
                if not assistant_code:
                    assistant_id = await session.scalar(
                        select(VirtualAssistant.id)
                        .join(BotEndpoint, BotEndpoint.assistant_id == VirtualAssistant.id)
                        .where(func.lower(VirtualAssistant.name) == assistant_name.lower(),
                               BotEndpoint.url == endpoint_url)
                        .order_by(VirtualAssistant.id).limit(1)
                    )
                    identity = f"{assistant_name.lower()}\0{endpoint_url}"
                    assistant_code = "auto_" + hashlib.sha256(identity.encode()).hexdigest()

                if assistant_id is None:
                    await session.execute(
                        pg_insert(VirtualAssistant).values(name=assistant_name, code_name=assistant_code)
                        .on_conflict_do_nothing(index_elements=[VirtualAssistant.code_name])
                    )
                    assistant_id = await session.scalar(
                        select(VirtualAssistant.id).where(VirtualAssistant.code_name == assistant_code)
                    )

                await self._link(session, UserAssistantAccess.__table__,
                                 [{"user_id": user_id, "assistant_id": assistant_id}])

                endpoint = (await session.execute(
                    select(BotEndpoint)
                    .where(BotEndpoint.assistant_id == assistant_id, BotEndpoint.url == endpoint_url)
                    .order_by(BotEndpoint.id).limit(1)
                )).scalar_one_or_none()
                if endpoint is None:
                    endpoint = BotEndpoint(assistant_id=assistant_id, url=endpoint_url, api_token=api_token)
                    session.add(endpoint)
                    await session.flush()
                elif api_token and endpoint.api_token != api_token:
                    # Клиент прислал новый токен для известного эндпоинта
                    endpoint.api_token = api_token

                session.add(TestSession(
                    id=sid, user_id=user_id, assistant_id=assistant_id, endpoint_id=endpoint.id,
                    mode=mode, status="pending", progress=0,
                ))
                await session.flush()

                if request_snapshot is not None:
                    await session.execute(text("INSERT INTO test_run_configs (session_id, snapshot) VALUES (:id, CAST(:snapshot AS jsonb))"),
                                          {"id": sid, "snapshot": json.dumps(request_snapshot, ensure_ascii=False)})

                object_ids = {await self._get_or_create_object(session, assistant_id, n.strip())
                              for n in objects if n.strip()}
                geo_ids = {await self._get_or_create_geo(session, assistant_id, n.strip())
                           for n in geo_objects if n.strip()}
                template_ids = {await self._get_or_create_template(session, assistant_id, t.strip())
                                for t in templates if t.strip()}

                await self._link(session, SessionTestObject.__table__,
                                 [{"session_id": sid, "object_id": i} for i in object_ids])
                await self._link(session, SessionGeoObject.__table__,
                                 [{"session_id": sid, "geo_id": i} for i in geo_ids])
                await self._link(session, SessionTemplate.__table__,
                                 [{"session_id": sid, "template_id": i} for i in template_ids])

            return assistant_id, endpoint.id

    async def list_sessions(self):
        """Метаданные сессий и итоги сценариев для отчётов, которые остались только в БД."""
        outcomes = (
            select(
                TestStepLog.session_id,
                func.count().filter(TestCase.overall_status == "success").label("passed"),
                func.count().filter(TestCase.overall_status == "error").label("failed"),
                func.count().label("scenario_count"),
            )
            .select_from(TestStepLog)
            .join(BotResponse, BotResponse.test_step_log_id == TestStepLog.id)
            .join(TestCase, TestCase.id == BotResponse.test_case_id)
            .group_by(TestStepLog.session_id)
            .subquery()
        )
        statement = (
            select(
                TestSession.id,
                TestSession.started_at,
                TestSession.status,
                TestSession.progress,
                VirtualAssistant.name.label("assistant_name"),
                outcomes.c.passed,
                outcomes.c.failed,
                outcomes.c.scenario_count,
            )
            .select_from(TestSession)
            .join(VirtualAssistant, VirtualAssistant.id == TestSession.assistant_id)
            .outerjoin(outcomes, outcomes.c.session_id == TestSession.id)
        )
        async with self.session_factory() as session:
            return (await session.execute(statement)).mappings().all()

    async def update_session_progress(self, session_id: str, progress: int, status: Optional[str] = None) -> None:
        """Метод обновляет прогресс и статус сессии; для финальных статусов проставляет finished_at."""
        async with self.session_factory() as session:
            try:
                db_session = await session.get(TestSession, uuid.UUID(session_id))
                if db_session is None:
                    return
                db_session.progress = progress
                if status:
                    db_session.status = status
                    if status in FINAL_STATUSES:
                        db_session.finished_at = datetime.utcnow()
                await session.commit()
            except Exception as e:
                logger.error("Ошибка БД при обновлении сессии %s: %s", session_id, e)

    # ------------------------------------------------------------------
    # Результаты
    # ------------------------------------------------------------------
    async def save_test_result(
            self,
            session_id: str,
            assistant_id: int,
            object_name: Optional[str],
            query: str,
            bot_response: Dict[str, Any],
            test_result: Dict[str, Any],
            template_text: Optional[str] = None,
            geo_name: Optional[str] = None,
            method_id: Optional[int] = None,
            is_multiturn: bool = False,
    ) -> None:
        """Метод сохраняет одну итерацию тестирования во все таблицы цепочки исполнения."""
        sid = uuid.UUID(session_id)
        checks: Dict[str, Any] = test_result.get("checks") or {}
        async with self.session_factory() as session:
            try:
                object_id = await self._get_or_create_object(session, assistant_id, object_name) if object_name is not None else None
                geo_id = await self._get_or_create_geo(session, assistant_id, geo_name) if geo_name else None
                template_id = (await self._get_or_create_template(session, assistant_id, template_text)
                               if template_text else None)

                question = GeneratedQuestion(
                    template_id=template_id, object_id=object_id, geo_id=geo_id, method_id=method_id,
                    is_multiturn=is_multiturn, question_text=query,
                )
                session.add(question)
                await session.flush()

                step = TestStep(gen_q_id=question.id)
                session.add(step)
                await session.flush()

                step_log = TestStepLog(session_id=sid, test_step_id=step.id, run_status="done")
                session.add(step_log)
                await session.flush()

                statuses = {c.get("status") for c in checks.values()}
                overall = "error" if "FAIL" in statuses else "success" if "PASS" in statuses else "skipped"
                case = TestCase(
                    test_run_id=step.id,
                    dialog_session_id=sid if is_multiturn else None,
                    overall_status=overall,
                )
                session.add(case)
                await session.flush()

                answer = extract_answer_text(bot_response)
                response = BotResponse(
                    test_case_id=case.id,
                    test_step_log_id=step_log.id,
                    slots_recognized=bot_response.get("slots"),
                    search_params=dig(bot_response, "search", "object_criteria"),
                    llm_content=str(dig(bot_response, "search", "llm_answer", "content", default=answer)),
                    final_answer=answer,
                    found_resources=dig(bot_response, "search", "resources"),
                    total_time=dig(bot_response, "search", "debug", "total_time"),
                )
                session.add(response)
                await session.flush()

                for check_key, check_data in checks.items():
                    method = TEST_METHOD_IDS.get(check_key)
                    if method is None:
                        # Проверки метаданных (slot_entity_match и т.п.) в справочнике test_methods отсутствуют
                        logger.debug("Проверка '%s' не описана в test_methods, в БД не сохраняется", check_key)
                        continue
                    session.add(ValidationCheck(
                        test_case_id=case.id,
                        test_method_id=method,
                        response_id=response.id,
                        is_passed=check_data.get("status") == "PASS",
                        display_value=str(check_data.get("value", "")),
                        raw_data=check_data.get("details"),
                    ))

                await session.commit()
            except Exception as e:
                logger.error("Сбой БД при сохранении результата теста: %s", e, exc_info=True)
                await session.rollback()
