"""
ORM-модели SQLAlchemy.

Модели описывают фактическую схему базы VATest (PostgreSQL). Таблицы создаются
не через `Base.metadata.create_all`, а из SQL-дампа (см. `scripts/db/`), поэтому
при изменении схемы нужно править и дамп, и эти классы.

В БД есть и служебные таблицы, которые бэкенд пока не использует
(permissions, role_permissions, user_api_tokens, object_features, metricas):
они переносятся вместе с дампом, но ORM-классов для них нет.
"""
from datetime import datetime

from sqlalchemy import (
    ARRAY, BigInteger, Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.core.database import Base


# ==========================================
# 1. ПОЛЬЗОВАТЕЛИ И РОЛИ
# ==========================================
class Role(Base):
    __tablename__ = "roles"
    id = Column(BigInteger, primary_key=True)
    name = Column(Text, unique=True, nullable=False)
    description = Column(Text)


class User(Base):
    __tablename__ = "users"
    id = Column(BigInteger, primary_key=True)
    role_id = Column(BigInteger, ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    username = Column(Text, unique=True, nullable=False)
    email = Column(Text, unique=True, nullable=False)
    password_hash = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True)
    last_login = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow)


# ==========================================
# 2. СПРАВОЧНИКИ
# ==========================================
class VirtualAssistant(Base):
    """Тестируемый виртуальный ассистент (например, «Байкал ЭкоБот»)."""
    __tablename__ = "virtual_assistants"
    id = Column(BigInteger, primary_key=True)
    name = Column(Text, nullable=False)
    code_name = Column(Text, unique=True)
    description = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserAssistantAccess(Base):
    """Права пользователя на работу с ассистентом."""
    __tablename__ = "user_assistant_access"
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    assistant_id = Column(BigInteger, ForeignKey("virtual_assistants.id", ondelete="CASCADE"), primary_key=True)
    granted_at = Column(DateTime, default=datetime.utcnow)


class BotEndpoint(Base):
    """Полный URL, на который отправляются запросы к ассистенту, и его токен."""
    __tablename__ = "bot_endpoints"
    id = Column(BigInteger, primary_key=True)
    assistant_id = Column(BigInteger, ForeignKey("virtual_assistants.id", ondelete="CASCADE"), nullable=False)
    url = Column(Text, nullable=False)
    name = Column(Text)
    description = Column(Text)
    api_token = Column(Text, nullable=True)


class TestObject(Base):
    """Объект флоры и фауны (ОФФ), подставляемый в шаблоны вместо <ОФФ>."""
    __tablename__ = "test_objects"
    id = Column(BigInteger, primary_key=True)
    assistant_id = Column(BigInteger, ForeignKey("virtual_assistants.id", ondelete="CASCADE"), nullable=False)
    db_id = Column(Text)
    name_obj_ru = Column(Text, nullable=False)
    category = Column(Text)
    synonyms = Column(ARRAY(String))


class GeoObject(Base):
    """Географический объект, подставляемый в шаблоны вместо <Геообъект>."""
    __tablename__ = "geo_objects"
    id = Column(BigInteger, primary_key=True)
    assistant_id = Column(BigInteger, ForeignKey("virtual_assistants.id", ondelete="CASCADE"), nullable=False)
    name_geo_ru = Column(Text, nullable=False)
    name_geo_en = Column(Text)
    category = Column(Text)


class QuestionTemplate(Base):
    __tablename__ = "question_templates"
    id = Column(BigInteger, primary_key=True)
    assistant_id = Column(BigInteger, ForeignKey("virtual_assistants.id", ondelete="CASCADE"), nullable=False)
    template_text = Column(Text, nullable=False)
    modality = Column(Text)
    is_active = Column(Boolean, default=True)


class TestMethod(Base):
    """Справочник проверок; id совпадают с app.core.constants.TEST_METHOD_IDS."""
    __tablename__ = "test_methods"
    id = Column(BigInteger, primary_key=True)
    code_name = Column(Text, unique=True, nullable=False)
    display_name = Column(Text, nullable=False)
    modality_target = Column(Text)


class GenerationMethods(Base):
    """Справочник способов генерации; id совпадают с app.core.constants.GenerationMethod."""
    __tablename__ = "generation_methods"
    id = Column(BigInteger, primary_key=True)
    code_name = Column(Text, nullable=False)
    display_name = Column(Text, nullable=False)
    description = Column(Text)


# ==========================================
# 3. СЕССИИ ТЕСТИРОВАНИЯ И ИХ КОНФИГУРАЦИЯ
# ==========================================
class TestSession(Base):
    __tablename__ = "test_sessions"
    id = Column(UUID(as_uuid=True), primary_key=True)
    user_id = Column(BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    assistant_id = Column(BigInteger, ForeignKey("virtual_assistants.id", ondelete="CASCADE"), nullable=False)
    endpoint_id = Column(BigInteger, ForeignKey("bot_endpoints.id", ondelete="RESTRICT"), nullable=False)
    mode = Column(Text, nullable=False)
    started_at = Column(DateTime, default=datetime.utcnow)
    finished_at = Column(DateTime)
    status = Column(Text, default="pending")
    progress = Column(Integer, default=0)


# Связующие таблицы «сессия -> выбранные пользователем объекты/геообъекты/шаблоны»
class SessionTestObject(Base):
    __tablename__ = "user_test_objects"
    session_id = Column(UUID(as_uuid=True), ForeignKey("test_sessions.id", ondelete="CASCADE"), primary_key=True)
    object_id = Column(BigInteger, ForeignKey("test_objects.id", ondelete="CASCADE"), primary_key=True)


class SessionGeoObject(Base):
    __tablename__ = "user_geo_objects"
    session_id = Column(UUID(as_uuid=True), ForeignKey("test_sessions.id", ondelete="CASCADE"), primary_key=True)
    geo_id = Column(BigInteger, ForeignKey("geo_objects.id", ondelete="CASCADE"), primary_key=True)


class SessionTemplate(Base):
    __tablename__ = "user_templates"
    session_id = Column(UUID(as_uuid=True), ForeignKey("test_sessions.id", ondelete="CASCADE"), primary_key=True)
    template_id = Column(BigInteger, ForeignKey("question_templates.id", ondelete="CASCADE"), primary_key=True)


# ==========================================
# 4. ИСПОЛНЕНИЕ ТЕСТОВ
# Цепочка: generated_questions -> test_step -> test_step_log -> test_cases
#          -> bot_responses + validation_checks
# ==========================================
class GeneratedQuestion(Base):
    __tablename__ = "generated_questions"
    id = Column(BigInteger, primary_key=True)
    template_id = Column(BigInteger, ForeignKey("question_templates.id", ondelete="SET NULL"))
    object_id = Column(BigInteger, ForeignKey("test_objects.id", ondelete="CASCADE"), nullable=True)
    geo_id = Column(BigInteger, ForeignKey("geo_objects.id", ondelete="SET NULL"))
    method_id = Column(BigInteger, ForeignKey("generation_methods.id", ondelete="SET NULL"))
    is_multiturn = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    question_text = Column(Text)


class DialogTurn(Base):
    """Отдельный шаг многоактового сценария."""
    __tablename__ = "dialog_turns"
    id = Column(BigInteger, primary_key=True)
    gen_q_id = Column(BigInteger, ForeignKey("generated_questions.id"))
    turn_order = Column(Integer)
    multy_method_name = Column(Text)


class TestStep(Base):
    __tablename__ = "test_step"
    id = Column(BigInteger, primary_key=True)
    gen_q_id = Column(BigInteger, ForeignKey("generated_questions.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class TestStepLog(Base):
    __tablename__ = "test_step_log"
    id = Column(BigInteger, primary_key=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("test_sessions.id", ondelete="CASCADE"))
    test_step_id = Column(BigInteger, ForeignKey("test_step.id", ondelete="CASCADE"))
    run_status = Column(Text)


class TestCase(Base):
    __tablename__ = "test_cases"
    id = Column(BigInteger, primary_key=True)
    test_run_id = Column(BigInteger, ForeignKey("test_step.id", ondelete="CASCADE"), nullable=False)
    dialog_session_id = Column(UUID(as_uuid=True), ForeignKey("test_sessions.id", ondelete="CASCADE"))
    overall_status = Column(Text)
    executed_at = Column(DateTime, default=datetime.utcnow)


class BotResponse(Base):
    __tablename__ = "bot_responses"
    id = Column(BigInteger, primary_key=True)
    test_case_id = Column(BigInteger, ForeignKey("test_cases.id", ondelete="CASCADE"), unique=True, nullable=False)
    test_step_log_id = Column(BigInteger, ForeignKey("test_step_log.id", ondelete="CASCADE"))
    slots_recognized = Column(JSONB)
    search_params = Column(JSONB)
    llm_content = Column(Text)
    final_answer = Column(Text)
    found_resources = Column(JSONB)
    total_time = Column(Float)


class ValidationCheck(Base):
    __tablename__ = "validation_checks"
    id = Column(BigInteger, primary_key=True)
    test_case_id = Column(BigInteger, ForeignKey("test_cases.id", ondelete="CASCADE"), nullable=False)
    test_method_id = Column(BigInteger, ForeignKey("test_methods.id", ondelete="CASCADE"), nullable=False)
    # В БД у колонки нет внешнего ключа, поэтому здесь он тоже не объявлен
    response_id = Column(BigInteger)
    is_passed = Column(Boolean, nullable=False)
    display_value = Column(Text)
    raw_data = Column(JSONB)
