"""
Интеграционный тест пайплайна на подставных зависимостях.

Бот, валидаторы и генератор заменены заглушками, поэтому тест не обращается
к сети, БД и нейросетям, но проходит весь сценарий: план вопросов, вызовы бота,
выбор валидатора, проверки метаданных, финализация статуса и запись отчётов.
"""
import json
import os
import tempfile
import unittest
from unittest import mock

from app.core.config import settings
from app.models.testing_status import ACTIVE_JOBS, TaskInfo, TaskStatus
from app.services.clients.bot_client import IBotClient
from app.services.files_repositories.base import ITemplateRepository, QuestionTemplate
from app.services.generation.strategies import SimpleGenerator
from app.services.pipeline.dynamic_pipeline import IntegratedDynamicPipeline
from app.services.validators.base import BaseMultiTurnValidator, BaseValidator
from app.services.validators.general_metadata_val import MetadataValidator
from app.services.validators.metadata_validator import PerformanceChecker


class FakeBot(IBotClient):
    def __init__(self, fail_on: str = None):
        self.queries, self.closed, self.fail_on = [], False, fail_on

    async def send_query(self, query):
        if self.fail_on and self.fail_on in query:
            raise RuntimeError("бот упал")
        self.queries.append(query)
        return {"result": {"answer": f"Ответ на: {query}"}, "search": {"debug": {"total_time": 0.5}}}

    async def aclose(self):
        self.closed = True


class FakeValidator(BaseValidator):
    async def validate(self, template, query, bot_res, mode, obj_name=""):
        checks = {"responsePresence": self._create_check("PASS", "Наличие ответа", "Ок")}
        return self._scenario(template, query, bot_res.get("result"), bot_res, checks)


class FakeChainValidator(BaseMultiTurnValidator):
    async def validate_chain(self, template, dialog_history, mode):
        checks = {"contextRetentionNLU": self._create_check("FAIL", "Удержание контекста", "Потерян")}
        return self._scenario(template, "Многоактовый сценарий", "история", [], checks)


class FakeFactory:
    def get_validator(self, validator_type):
        return FakeChainValidator() if int(validator_type) == 4 else FakeValidator()


class FakeTemplates(ITemplateRepository):
    def get_all_templates(self):
        return [QuestionTemplate(id=3, text="Расскажи про <ОФФ>")]


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(settings, "PATH_RESULTS_DIR", self.tmp.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        self.pipeline = IntegratedDynamicPipeline(
            validator_factory=FakeFactory(),
            generator=SimpleGenerator(),
            metadata_valid=MetadataValidator([PerformanceChecker()]),
            template_repo=FakeTemplates(),
            execution_repo=None,
        )

    async def _run(self, session_id, bot, templates, geo=None):
        ACTIVE_JOBS[session_id] = TaskInfo(session_id=session_id, status=TaskStatus.PENDING)
        self.addCleanup(ACTIVE_JOBS.pop, session_id, None)
        await self.pipeline.process_dynamic_testing(session_id, "no llm", ["осина"], bot, assistant_id=1,
                                                    geo_objs=geo, templates=templates)
        job = ACTIVE_JOBS[session_id]
        with open(job.result_file, encoding="utf-8") as f:
            return job, json.load(f)

    async def test_successful_session(self):
        bot = FakeBot()
        # Во втором шаблоне нет слова «где», иначе детектор модальности отнёс бы вопрос к картам
        templates = ["Что такое <ОФФ>?", "Расскажи про <ОФФ> около <Геообъект>", "Что такое <ОФФ>? | Где растёт?"]
        job, report = await self._run("s-ok", bot, templates, geo=["Култук", "Листвянка"])

        self.assertEqual((job.status, job.progress, job.error), (TaskStatus.COMPLETED, 100, None))
        self.assertTrue(bot.closed)
        # 1 вопрос + 2 геообъекта + 2 шага диалога
        self.assertEqual(len(bot.queries), 5)
        categories = report["results"][0]["categories"]
        self.assertEqual(len(categories["textValidation"]), 3)
        self.assertEqual(len(categories["multiTurnValidation"]), 1)
        self.assertIn("sla_latency", categories["textValidation"][0]["checks"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp.name, "report_s-ok.xlsx")))

    async def test_default_templates_used_when_not_passed(self):
        job, report = await self._run("s-default", FakeBot(), templates=None)
        self.assertEqual(job.status, TaskStatus.COMPLETED)
        self.assertEqual(report["results"][0]["categories"]["textValidation"][0]["metadata"]["template"],
                         "Расскажи про <ОФФ>")

    async def test_failure_keeps_partial_report(self):
        bot = FakeBot(fail_on="второй")
        job, report = await self._run("s-fail", bot, ["первый <ОФФ>", "второй <ОФФ>"])

        self.assertEqual(job.status, TaskStatus.FAILED)
        self.assertIn("бот упал", job.error)
        self.assertTrue(bot.closed)
        self.assertEqual(report["error"], job.error)
        self.assertEqual(len(report["results"][0]["categories"]["textValidation"]), 1)


if __name__ == "__main__":
    unittest.main()
