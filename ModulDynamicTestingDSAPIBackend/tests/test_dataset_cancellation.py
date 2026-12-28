import asyncio
import tempfile
import unittest
from threading import Event
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi import FastAPI
from app.api.v1.endpoints import dataset_api
from app.core.config import settings
from app.models.dataset_model import DatasetRequest
from app.services.generation.base import IQuestionGenerator, QuestionVariant
from app.services.generation.labeled_dataset import LabeledDatasetBuilder, generate_dataset
from app.services.generation.cancellation import GenerationCancelled, GenerationControl
from app.services.repositories.dataset_repo import export_dataset
from tests.test_labeled_datasets import FakeRepository


class DatasetCancellationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.repo=FakeRepository()
        self.app=FastAPI()
        self.app.include_router(dataset_api.router)
        self.app.dependency_overrides[dataset_api.repository]=lambda:self.repo
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url='http://test')
        dataset_api._busy=False
        dataset_api._controls.clear()
        self.temp=tempfile.TemporaryDirectory()
        self.patch=patch.object(settings,'PATH_RESULTS_DIR',self.temp.name)
        self.patch.start()

    async def asyncTearDown(self):
        await self.client.aclose()
        self.patch.stop()
        self.temp.cleanup()
        dataset_api._controls.clear()
        dataset_api._busy=False

    async def prepare(self, request):
        run_id=str(uuid4())
        await self.repo.create(run_id,request.model_dump(mode='json'))
        dataset_api._controls[run_id]=GenerationControl()
        dataset_api._busy=True
        return run_id

    async def assert_cancelled(self, run_id, task):
        response=await self.client.post(f'/runs/{run_id}/cancel')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['status'],'cancelling')
        await asyncio.wait_for(task,timeout=3)
        self.assertEqual(self.repo.runs[run_id]['status'],'cancelled')
        self.assertNotIn(run_id,self.repo.saved_samples)
        self.assertFalse(dataset_api._busy)
        self.assertNotIn(run_id,dataset_api._controls)
        response=await self.client.get(f'/runs/{run_id}/download/dataset.jsonl')
        self.assertEqual(response.status_code,409)
        self.assertEqual((await self.client.post(f'/runs/{run_id}/cancel')).json()['status'],'cancelled')

    async def test_cancel_during_variants_of_first_object_stops_worker(self):
        entered=Event()
        class SlowGenerator(IQuestionGenerator):
            calls=0
            async def generate(self,query,count,**kwargs):
                return []
            async def generate_detailed(self,query,count,**kwargs):
                self.calls+=1
                entered.set()
                await asyncio.sleep(0.005)
                return [QuestionVariant(f'Вариант {self.calls}',1,{'method':'template','morphology_reliable':True})]
        generator=SlowGenerator()
        builder=LabeledDatasetBuilder(generator)
        class Pipeline:
            async def generate_dataset(self,request,progress=None,cancel_control=None):
                return await asyncio.to_thread(builder.build,request,progress,cancel_control)
        request=DatasetRequest(objects=['Осина'],include_attributes=True,
            attribute_groups=[{'name':f'признак {i}','values':[f'вариант {j}' for j in range(12)]} for i in range(5)])
        run_id=await self.prepare(request)
        task=asyncio.create_task(dataset_api.run_generation(run_id,request,self.repo,Pipeline()))
        self.assertTrue(await asyncio.to_thread(entered.wait,2))
        await self.assert_cancelled(run_id,task)
        self.assertLess(generator.calls,100)
        calls=generator.calls
        await asyncio.sleep(0.02)
        self.assertEqual(generator.calls,calls)

    async def test_cancel_before_start_never_calls_pipeline(self):
        request=DatasetRequest(objects=['Осина'])
        run_id=await self.prepare(request)
        response=await self.client.post(f'/runs/{run_id}/cancel')
        self.assertEqual(response.status_code,200)
        self.assertEqual((await self.client.get(f'/runs/{run_id}')).json()['status'],'cancelling')
        await dataset_api.run_generation(run_id,request,self.repo,object())
        self.assertEqual(self.repo.runs[run_id]['status'],'cancelled')

    async def test_cancel_during_export(self):
        entered=Event()
        class Pipeline:
            async def generate_dataset(self,request,progress=None,cancel_control=None):
                return await asyncio.to_thread(generate_dataset,request)
        def exporting(run_id,request,rows,summary,control):
            entered.set()
            while not control.requested.wait(0.01):
                pass
            control.check()
        request=DatasetRequest(objects=['Осина'])
        run_id=await self.prepare(request)
        with patch.object(dataset_api,'export_dataset',side_effect=exporting):
            task=asyncio.create_task(dataset_api.run_generation(run_id,request,self.repo,Pipeline()))
            self.assertTrue(await asyncio.to_thread(entered.wait,2))
            await self.assert_cancelled(run_id,task)

    async def test_cancel_during_database_write_discards_partial_rows(self):
        entered=asyncio.Event()
        class Pipeline:
            async def generate_dataset(self,request,progress=None,cancel_control=None):
                return await asyncio.to_thread(generate_dataset,request)
        async def writing(run_id,rows,cancel_control=None):
            self.repo.saved_samples[run_id]=rows[:1]
            entered.set()
            while not cancel_control.requested.is_set():
                await asyncio.sleep(0.001)
            cancel_control.check()
        self.repo.store_samples=writing
        request=DatasetRequest(objects=['Осина'])
        run_id=await self.prepare(request)
        task=asyncio.create_task(dataset_api.run_generation(run_id,request,self.repo,Pipeline()))
        await asyncio.wait_for(entered.wait(),timeout=2)
        await self.assert_cancelled(run_id,task)

    async def test_finished_and_committing_run_cannot_be_cancelled(self):
        request=DatasetRequest(objects=['Осина'])
        run_id=await self.prepare(request)
        dataset_api._controls[run_id].finishing=True
        self.assertEqual((await self.client.post(f'/runs/{run_id}/cancel')).status_code,409)
        await self.repo.update(run_id,'completed',100)
        self.assertEqual((await self.client.post(f'/runs/{run_id}/cancel')).status_code,409)
        self.assertEqual(self.repo.runs[run_id]['status'],'completed')

    async def test_real_export_obeys_already_cancelled_control(self):
        control=GenerationControl();control.requested.set()
        with self.assertRaises(GenerationCancelled):
            export_dataset(str(uuid4()),{},[],{},control)
