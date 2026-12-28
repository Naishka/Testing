import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.api.v1.endpoints.typo_api import router, convert_upload
from app.services.files_repositories.typo_repo import TypoRepository, DATASET_FILES
from app.services.generation.object_typos import prepare_labels, build_dataset
from scripts.convert_object_typos import convert


class ConverterTests(unittest.TestCase):
    def test_exact_contract_bom_unicode_and_empty(self):
        data = {"Осина": ["Асина", "Оисна"], "Берёза": ["Бирёза"]}
        result = convert_upload(('\ufeff' + json.dumps(data, ensure_ascii=False)).encode())
        self.assertEqual([json.loads(line) for line in result.splitlines()], [
            {"typo": typo, "correct_name": name} for name, variants in data.items() for typo in variants])
        self.assertEqual(convert_upload(b'{}'), b'')

    def test_rejects_invalid_shapes_and_normalized_duplicates(self):
        for data in ([], {"Осина": "Асина"}, {"Осина": [""]}, {"Осина": ["Ёж", "еж"]}, {"Осина": ["асина"], "Сосна": [" АСИНА "]}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                convert_upload(json.dumps(data, ensure_ascii=False).encode())

    def test_cli_does_not_overwrite_source_or_destination(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder)/'object_typos.json', Path(folder)/'pairs.jsonl'
            source.write_text('{"Осина":["Асина"]}', encoding='utf-8')
            self.assertEqual(convert(source, output), (1, 1))
            with self.assertRaises(FileExistsError): convert(source, output)
            with self.assertRaises(ValueError): convert(source, source)

    def test_generated_export_and_legacy_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            repo, sid = TypoRepository(folder), str(uuid4())
            entries = prepare_labels(['Осина', 'Сосна'])
            selected, report = build_dataset(entries, 42)
            repo.export(sid, entries, selected, report)
            directory = repo.directory(sid)
            data = json.loads((directory/'object_typos.json').read_text(encoding='utf-8'))
            pairs = [json.loads(line) for line in (directory/'cross_encoder_pairs.jsonl').read_text(encoding='utf-8').splitlines()]
            self.assertEqual(pairs, [{"typo": typo, "correct_name": name} for name, variants in data.items() for typo in variants])
            with ZipFile(directory/'dataset.zip') as archive:
                self.assertEqual(archive.read('cross_encoder_pairs.jsonl'), (directory/'cross_encoder_pairs.jsonl').read_bytes())
            # Reconstruct an old artifact set and verify lazy upgrade without changing its source.
            source = (directory/'object_typos.json').read_bytes()
            (directory/'cross_encoder_pairs.jsonl').unlink()
            with ZipFile(directory/'dataset.zip', 'w') as archive:
                for name in DATASET_FILES:
                    if not name.endswith('.jsonl'): archive.write(directory/name, name)
            self.assertIn('cross_encoder_pairs.jsonl', repo.result(sid)['files'])
            repo.ensure_archive(sid)
            with ZipFile(directory/'dataset.zip') as archive: self.assertIn('cross_encoder_pairs.jsonl', archive.namelist())
            self.assertEqual((directory/'object_typos.json').read_bytes(), source)

    def test_http_conversion_content_type_and_errors(self):
        app = FastAPI(); app.include_router(router)
        with TestClient(app) as client:
            headers = {'Content-Type':'application/octet-stream'}
            response = client.post('/convert', content='{"Осина":["Асина"]}'.encode(), headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertIn('application/x-ndjson', response.headers['content-type'])
            self.assertEqual(response.json(), {"typo":"Асина", "correct_name":"Осина"})
            self.assertEqual(client.post('/convert', content=b'[]', headers=headers).status_code, 422)
            self.assertEqual(client.post('/convert', content=b' '*(10*1024*1024+1), headers=headers).status_code, 413)
