"""Один импорт для датасетов и подготовки вопросов, без изменения исходного файла."""
import csv
import io
import json

from app.models.dataset_model import DatasetObject, DatasetRequest, identity
from app.services.generation.object_typos import prepare_labels


def read_objects(body, filename, *, column=0, sheet=None, header=None, preview=False, split_aliases=False):
    filename = filename.lower()
    sheets = []
    rows = None
    if filename.endswith('.xlsx'):
        from openpyxl import load_workbook
        book = load_workbook(io.BytesIO(body), read_only=True, data_only=True)
        try:
            sheets = book.sheetnames
            if sheet is not None and sheet not in sheets:
                raise ValueError('Лист Excel не найден')
            selected = book[sheet] if sheet else book.active
            sheet = selected.title
            # Потоковые XLSX могут не содержать <dimension>; openpyxl тогда
            # возвращает None. Ширину также проверяем ниже по прочитанным строкам.
            if selected.max_column is not None and selected.max_column > 100:
                raise ValueError('В таблице больше 100 столбцов')
            rows = list(selected.iter_rows(values_only=True))
        finally:
            book.close()
    elif filename.endswith('.csv'):
        content = body.decode('utf-8-sig')
        try:
            dialect = csv.Sniffer().sniff(content[:4096], delimiters=',;\t')
            reader = csv.reader(io.StringIO(content), dialect)
        except csv.Error:
            reader = csv.reader(io.StringIO(content))
        rows = list(reader)
    elif filename.endswith('.txt'):
        values = [line.strip() for line in body.decode('utf-8-sig').splitlines() if line.strip()]
    elif filename.endswith('.json'):
        data = json.loads(body.decode('utf-8-sig'))
        values = data.get('objects') if isinstance(data, dict) else data
    else:
        raise ValueError('Поддерживаются TXT, CSV, JSON и XLSX')

    metadata = {}
    if rows is not None:
        width = max((len(r) for r in rows), default=0)
        if width > 100 or not rows:
            raise ValueError('Нужна непустая таблица, не более 100 столбцов')
        if not 0 <= column < width:
            raise ValueError('Выбранного столбца нет в таблице')
        metadata = {'sheets': sheets, 'sheet': sheet, 'rows': len(rows),
                    'columns': [{'index': i, 'label': str(rows[0][i] or f'Столбец {i + 1}') if i < len(rows[0]) else f'Столбец {i + 1}'} for i in range(width)],
                    'preview': [[str(v) if v is not None else '' for v in row] for row in rows[:6]]}
        if preview:
            return metadata
        if header is None:
            first = str(rows[0][column] or '') if column < len(rows[0]) else ''
            header = identity(first) in ('name', 'object', 'объект', 'название', 'название объекта', 'русское', 'латинское', '№')
        values = [row[column] for row in rows[1 if header else 0:] if len(row) > column and row[column] is not None and str(row[column]).strip()]
    if not isinstance(values, list):
        raise ValueError('Нужен список названий или объектов {name, aliases}')
    if values and isinstance(values[0], str) and identity(values[0]) in ('name', 'object', 'объект', 'название', 'название объекта'):
        values = values[1:]
    source_count = len(values)
    if split_aliases:
        if not all(isinstance(v, str) for v in values):
            raise ValueError('Разбор синонимов доступен для списка строк')
        values = [{'name': item['canonical'], 'aliases': item['forms'][1:]} for item in prepare_labels(values)]
    unique = {}
    for value in values:
        obj = DatasetObject.model_validate({'name': value} if isinstance(value, str) else value)
        key = identity(obj.name)
        if key in unique:
            previous = unique[key]
            previous.aliases = list(dict.fromkeys([*previous.aliases, *obj.aliases]))
        else:
            unique[key] = obj
    # Проверяем имена и пересечения синонимов без генерации.
    parsed = DatasetRequest(objects=list(unique.values()), mode='objects')
    return {**metadata, 'objects': [o.model_dump() for o in parsed.objects],
            'source_count': source_count, 'imported_count': len(parsed.objects),
            'duplicates_merged': source_count - len(parsed.objects)}
