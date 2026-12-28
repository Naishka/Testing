import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.endpoints import dataset_api
from app.models.dataset_model import DatasetRequest, DatasetTemplate
from app.services.generation.base import IQuestionGenerator, QuestionVariant
from app.services.generation.configured_generator import ConfiguredGenerator
from app.services.generation.hybrid_generator import MultiStrategyGenerator
from app.services.generation.pymorphy_engine import PymorphyEngine
from app.services.generation.runtime_settings import GenerationSettings
from app.services.generation.strategies import SimpleGenerator, TyposGenerator
from app.services.llm_evaluator.generation_q import GigaChatGenerator
from app.services.pipeline import container


def assembled_pipeline():
    """Используем настоящий composition root; подменяем только тяжёлые модели."""
    llm_client = AsyncMock()
    services = {key: Mock() for key in (
        "speller", "pii", "neural", "text_checker", "img_checker", "nsfw", "vlm", "map_classifier", "map_semantic")}
    services.update(llm=AsyncMock(), question_generator=GigaChatGenerator(llm_client))
    with patch.object(container, "build_services", return_value=services):
        pipeline = container.build_pipeline()
    return pipeline, llm_client


class LegacyDuckGenerator:
    async def generate(self, query, count, **kwargs):
        return [("Другой вопрос", 3)]


class PoliteGenerator(IQuestionGenerator):
    async def generate(self, query, count, **kwargs):
        return [(query.replace("Покажи", "Пожалуйста, покажи"), 2)]


class FrameworkTests(unittest.IsolatedAsyncioTestCase):
    async def test_composition_root_shares_actual_objects_between_both_scenarios(self):
        pipeline, _ = assembled_pipeline()
        local = pipeline.local_generator
        self.assertIsInstance(local, IQuestionGenerator)
        self.assertIsInstance(local.engine, PymorphyEngine)
        self.assertIsInstance(local.strategies, MultiStrategyGenerator)
        self.assertIs(pipeline.dataset_builder.generator, local)
        self.assertIs(pipeline.generator.generators[0], local)
        self.assertIs(local.strategies.generators[-1], pipeline.typo_generator)
        description = pipeline.generation_description()
        self.assertTrue(description["shared_with_dynamic_testing"])
        self.assertTrue(description["shared_typos_with_settings"])

    async def test_dataset_and_dynamic_path_both_execute_existing_strategies(self):
        pipeline, llm_client = assembled_pipeline()
        typos = pipeline.typo_generator
        with patch.object(typos, "generate_detailed", wraps=typos.generate_detailed) as spy:
            rows, report = await pipeline.generate_dataset(DatasetRequest(objects=["Осина"], typos_enabled=True))
            after_dataset = spy.call_count
            pairs = await pipeline.generator.generate("Расскажи про Осину", 5, allow_llm=False)
            self.assertGreater(spy.call_count, after_dataset)
        self.assertGreater(after_dataset, 0)
        self.assertEqual(pairs, [("Расскажи про Осину", 1)])
        llm_client.complete.assert_not_called()
        self.assertEqual(len(rows), 24)
        self.assertEqual({r["provenance"]["strategy"] for r in rows}, {"SimpleGenerator", "WordOrderGenerator", "TyposGenerator"})
        self.assertTrue(all(r["provenance"]["method_id"] in (1, 2) for r in rows))
        self.assertEqual(report["framework"]["interface"], "IQuestionGenerator")

    async def test_adding_existing_interface_strategy_affects_both_consumers(self):
        pipeline, _ = assembled_pipeline()
        pipeline.local_generator.strategies.generators.insert(0, PoliteGenerator())
        template = DatasetTemplate(id="show", modality="image", text="Покажи {object}.", case="accs")
        rows, _ = await pipeline.generate_dataset(DatasetRequest(objects=["Осина"], templates=[template], word_order=False))
        self.assertEqual(rows[0]["input"], "Пожалуйста, покажи Осину.")
        self.assertEqual(rows[0]["provenance"]["strategy"], "PoliteGenerator")
        pairs = await pipeline.generator.generate("Покажи Осину.", 4, allow_llm=False)
        self.assertIn(("Пожалуйста, покажи Осину.", 2), pairs)

    async def test_old_tuple_and_duck_typed_contracts_remain_usable(self):
        generator = MultiStrategyGenerator([SimpleGenerator(), LegacyDuckGenerator()])
        self.assertEqual(await generator.generate("Исходный", 3), [("Исходный", 1), ("Другой вопрос", 3)])
        rich = await generator.generate_detailed("Исходный", 3)
        self.assertTrue(all(isinstance(v, QuestionVariant) for v in rich))
        self.assertEqual([v.as_pair() for v in rich], await generator.generate("Исходный", 3))
        self.assertEqual(await generator.generate("Исходный", 0), [])

    async def test_dataset_does_not_hide_local_strategy_failure(self):
        pipeline, _ = assembled_pipeline()
        with patch.object(pipeline.local_generator.strategies.generators[0], "generate", side_effect=RuntimeError("local-strategy-failed")):
            with self.assertRaisesRegex(RuntimeError, "local-strategy-failed"):
                await pipeline.generate_dataset(DatasetRequest(objects=["Осина"]))

    async def test_dynamic_settings_use_shared_typos_object(self):
        pipeline, _ = assembled_pipeline()
        config = GenerationSettings(typos_enabled=True, typo_probability=1)
        configured = ConfiguredGenerator(pipeline.generator, config, typo_generator=pipeline.typo_generator)
        with patch.object(pipeline.typo_generator, "apply_settings", wraps=pipeline.typo_generator.apply_settings) as spy:
            pairs = await configured.generate("Расскажи подробнее про Осину", 1, obj_name="Осину", allow_llm=False)
        spy.assert_called_once()
        self.assertIn("Осину", pairs[0][0])
        self.assertNotEqual(pairs[0][0], "Расскажи подробнее про Осину")

    async def test_concurrent_builds_do_not_mix_request_metadata(self):
        pipeline, _ = assembled_pipeline()
        left, right = await asyncio.gather(
            pipeline.generate_dataset(DatasetRequest(objects=["Осина"], seed=1, typos_enabled=True)),
            pipeline.generate_dataset(DatasetRequest(objects=["Сосна"], seed=2, typos_enabled=True)))
        for result, name, seed in ((left, "Осина", 1), (right, "Сосна", 2)):
            rows, _ = result
            self.assertEqual({row["expected"]["object"] for row in rows}, {name})
            self.assertEqual({row["provenance"]["source_object"] for row in rows}, {name})
            self.assertEqual({row["provenance"]["seed"] for row in rows}, {seed})


class PipelineDependencyTests(unittest.TestCase):
    def test_api_requires_initialized_framework_instead_of_creating_its_own(self):
        app = FastAPI()
        app.include_router(dataset_api.router, prefix="/datasets")
        with TestClient(app) as client:
            response = client.post("/datasets/start", json={"objects": ["Осина"]})
        self.assertEqual(response.status_code, 503)
        self.assertIn("инициализирован", response.json()["detail"])

    def test_framework_diagnostics_report_composition_root(self):
        pipeline, _ = assembled_pipeline()
        app = FastAPI()
        app.include_router(dataset_api.router, prefix="/datasets")
        app.state.pipeline = pipeline
        with TestClient(app) as client:
            response = client.get("/datasets/framework")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["pipeline"], "IntegratedDynamicPipeline")
        self.assertEqual(response.json()["strategies"], ["SimpleGenerator", "WordOrderGenerator", "TyposGenerator"])
        self.assertTrue(response.json()["shared_with_dynamic_testing"])
