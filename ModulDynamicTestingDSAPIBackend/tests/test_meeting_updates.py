import io
import json
import unittest
import re
from zipfile import ZipFile, ZIP_DEFLATED
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.v1.endpoints import dataset_api
from app.models.dataset_model import DatasetRequest, CompareRequest
from app.services.generation.object_import import read_objects
from app.services.generation.dataset_exports import project_samples
from app.services.generation.labeled_dataset import generate_dataset, compare_predictions


class MeetingUpdates(unittest.TestCase):
    def test_excel_without_dimension_imports_via_http(self):
        path = Path(__file__).resolve().parents[1] / 'doc/OFF_actual.xlsx'
        stream = io.BytesIO()
        with ZipFile(path) as source, ZipFile(stream, 'w', ZIP_DEFLATED) as target:
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename.startswith('xl/worksheets/') and item.filename.endswith('.xml'):
                    data = re.sub(rb'<dimension\b[^>]*/>', b'', data)
                target.writestr(item, data)
        app = FastAPI()
        app.include_router(dataset_api.router)
        with TestClient(app) as client:
            result = client.post('/import?filename=OFF_actual.xlsx&preview=true', content=stream.getvalue())
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()['rows'], 1518)
            result = client.post('/import?filename=OFF_actual.xlsx&column=2&header=true', content=stream.getvalue())
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()['imported_count'], 1507)

    def test_original_excel_column_selection_and_no_truncation(self):
        path = Path(__file__).resolve().parents[1] / 'doc/OFF_actual.xlsx'
        source = path.read_bytes()
        preview = read_objects(source, path.name, preview=True)
        self.assertEqual([c['label'] for c in preview['columns']], ['№', 'Латинское', 'Русское'])
        self.assertEqual(preview['rows'], 1518)
        data = read_objects(source, path.name, column=2, header=True)
        self.assertEqual((data['source_count'], data['imported_count'], data['duplicates_merged']), (1517, 1507, 10))
        self.assertEqual(data['objects'][0]['name'], 'Пихта сибирская')
        rows, report = generate_dataset(DatasetRequest(objects=data['objects'], mode='objects'))
        self.assertEqual(report['objects'], 1507)
        self.assertGreater(len(rows), 1400)
        self.assertEqual(path.read_bytes(), source)
        with self.assertRaises(ValueError):
            read_objects(source, path.name, column=0, header=True)

    def test_csv_header_toggle_duplicate_merge_and_alias_parser(self):
        data = read_objects('id;название\n1;Осина\n2;осина\n'.encode(), 'plants.csv', column=1, header=True)
        self.assertEqual((data['source_count'], data['imported_count']), (2, 1))
        data = read_objects('Кедр сибирский (Сосна сибирская)\n'.encode(), 'plants.txt', split_aliases=True)
        self.assertEqual(data['objects'][0]['aliases'], ['Сосна сибирская'])
        data = read_objects('Осина\nСосна\n'.encode(), 'plants.csv', header=False)
        self.assertEqual(len(data['objects']), 2)

    def test_import_api_preview_and_selected_column(self):
        app = FastAPI()
        app.include_router(dataset_api.router)
        with TestClient(app) as client:
            body = 'id;Русское\n1;Осина\n2;Сосна'.encode()
            preview = client.post('/import?filename=plants.csv&preview=true', content=body)
            self.assertEqual(preview.status_code, 200)
            self.assertNotIn('objects', preview.json())
            result = client.post('/import?filename=plants.csv&column=1&header=true', content=body)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(len(result.json()['objects']), 2)
            self.assertEqual(client.post('/import?filename=plants.csv&column=0&header=true', content=body).status_code, 422)

    def test_canonical_attributes_and_explicit_surface(self):
        request = DatasetRequest(objects=['Осина'], modalities=['image'], include_attributes=True,
            attribute_groups=[{'name': 'сезон', 'values': [{'text': 'зимой', 'value': 'зима'}]}])
        rows, _ = generate_dataset(request)
        winter = [r for r in rows if r['expected']['attributes']]
        self.assertTrue(winter)
        for row in winter:
            self.assertIn('зимой', row['input'])
            self.assertEqual(row['expected']['attributes'], {'сезон': 'зима'})
            self.assertEqual(row['provenance']['attribute_surface'], {'сезон': 'зимой'})

    def test_actions_control_phrases_modality_and_provenance(self):
        request = DatasetRequest(objects=['Осина'], use_actions=True,
            actions=[{'id': 'custom', 'modality': 'image', 'case': 'accs', 'forms': ['Покажи', 'Отобрази']}])
        rows, _ = generate_dataset(request)
        self.assertIn('Отобрази Осину.', [r['input'] for r in rows])
        self.assertTrue(all(r['expected']['modality'] == 'image' for r in rows))
        self.assertTrue(all(r['provenance']['action_id'] == 'custom' for r in rows))
        with self.assertRaises(ValidationError):
            DatasetRequest(objects=['Осина'], use_actions=True, actions=[{'id': 'x', 'modality': 'text', 'forms': ['{object.__class__}']}])

    def test_object_only_cases_aliases_and_selected_typo_operation(self):
        request = DatasetRequest(objects=[{'name': 'Осина', 'aliases': ['Тополь дрожащий']}],
            mode='objects', object_cases=['nomn', 'gent', 'datv', 'accs', 'ablt', 'loct'],
            use_aliases=True, typos_enabled=True, typo_operations=['insert_letter'])
        rows, summary = generate_dataset(request)
        self.assertEqual((rows, summary), generate_dataset(request))
        self.assertIn('Осиной', [r['input'] for r in rows])
        self.assertIn('Тополь дрожащий', [r['input'] for r in rows])
        self.assertTrue(all(r['expected']['object'] == 'Осина' and r['expected']['modality'] is None for r in rows))
        typo_rows = [r for r in rows if r['provenance']['method'] == 'typo']
        self.assertTrue(typo_rows)
        self.assertTrue(all(op['type'] == 'insert_letter' for r in typo_rows for op in r['provenance']['operations']))
        pairs = [json.loads(line) for line in project_samples(rows, 'cross_encoder').decode().splitlines()]
        self.assertEqual(pairs[0]['correct_name'], 'Осина')
        self.assertTrue(json.loads(project_samples(rows, 'object_typos'))['Осина'])
        predictions = [{'sample_id': r['sample_id'], **r['expected']} for r in rows]
        result = compare_predictions(rows, CompareRequest(predictions=predictions))
        self.assertEqual(result['summary']['passed'], len(rows))

    def test_exports_keep_full_phrases_separate_from_name_pairs(self):
        rows, _ = generate_dataset(DatasetRequest(objects=['Осина']))
        with self.assertRaises(ValueError):
            project_samples(rows, 'cross_encoder')
        with self.assertRaises(ValueError):
            project_samples(rows, 'object_typos')
        for kind in ('object', 'modality', 'attributes'):
            projected = [json.loads(line) for line in project_samples(rows, kind).decode().splitlines()]
            self.assertEqual(len(projected), len(rows))
            self.assertEqual(projected[0]['split'], rows[0]['split'])
            self.assertEqual(projected[0]['label'], rows[0]['expected'][kind])

    def test_object_mode_guards_attributes_and_outside_typos(self):
        for options in ({'typos_enabled': True, 'typo_target': 'outside_object'},
                        {'include_attributes': True, 'attribute_groups': [{'name': 'сезон', 'values': ['зимой']}]},
                        {'typos_enabled': True, 'typo_operations': []}):
            with self.assertRaises(ValidationError):
                DatasetRequest(objects=['Осина'], mode='objects', **options)
