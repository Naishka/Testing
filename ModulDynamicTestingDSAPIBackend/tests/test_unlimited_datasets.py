import asyncio
import unittest
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.v1.endpoints import dataset_api
from app.models.dataset_model import DatasetRequest, CompareRequest
from app.services.generation.object_import import read_objects
from app.services.generation.labeled_dataset import generate_dataset
from app.services.repositories.dataset_repo import DatasetRepository


class UnlimitedDatasets(unittest.TestCase):
    def test_more_objects_rows_and_bytes_are_imported_without_truncation(self):
        names = [f'Растение {i}' for i in range(10005)]
        body = ('название\n' + '\n'.join(names)).encode()
        result = read_objects(body, 'objects.csv', header=True)
        self.assertEqual(result['imported_count'], len(names))
        self.assertEqual(result['objects'][-1]['name'], names[-1])
        app = FastAPI()
        app.include_router(dataset_api.router)
        # Файл >2 МБ с повторами: импортировать все строки и объединить повторы.
        data = ('Осина\n' * 200001).encode()
        self.assertGreater(len(data), 2000000)
        with TestClient(app) as client:
            response = client.post('/import?filename=objects.txt', content=data)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['source_count'], 200001)
            self.assertEqual(response.json()['imported_count'], 1)

    def test_large_estimate_and_more_attribute_groups_values_and_aliases(self):
        request = DatasetRequest(objects=[{'name': f'Объект {i}', 'aliases': []} for i in range(5001)],
            include_attributes=True, attribute_groups=[{'name': f'Группа {i}', 'values': [f'Значение {j}' for j in range(12)]} for i in range(5)])
        self.assertGreater(request.upper_bound(), 50000)
        aliases = DatasetRequest(objects=[{'name': 'Осина', 'aliases': [f'Синоним {i}' for i in range(12)]}])
        self.assertEqual(len(aliases.objects[0].aliases), 12)

    def test_reusable_lazy_attribute_combinations_for_each_object(self):
        request = DatasetRequest(objects=['Осина','Сосна'], word_order=False,
            templates=[{'id':'show','text':'Покажи {object}{attributes}.','modality':'image','case':'accs'}],
            include_attributes=True, attribute_groups=[{'name':f'Признак {i}','values':[f'условие {i}']} for i in range(5)])
        rows,_ = generate_dataset(request)
        self.assertEqual(len(rows), 64)
        self.assertTrue(any(len(r['expected']['attributes'])==5 for r in rows))
        for name in ('Осина','Сосна'):
            self.assertEqual(sum(r['expected']['object']==name for r in rows),32)

    def test_export_repository_reads_past_fifty_thousand(self):
        repo = DatasetRepository()
        size = 50003
        async def page(run_id, offset=0, limit=100, modality=None):
            return {'items': list(range(offset,min(offset+limit,size))), 'total': size}
        repo.samples = AsyncMock(side_effect=page)
        rows = asyncio.run(repo.all_samples('example'))
        self.assertEqual(len(rows), size)
        self.assertEqual(rows[-1],size-1)

    def test_comparison_accepts_more_than_fifty_thousand_predictions(self):
        rows = [{'sample_id':f'{i:024x}', 'attributes':{f'Признак {j}':str(j) for j in range(5)}} for i in range(50001)]
        request = CompareRequest(predictions=rows)
        self.assertEqual(len(request.predictions),50001)
