"""Проекции общей разметки. Форматы не выдают себя за согласованный контракт обучения."""
import json

EXPORTS = {'structured': 'structured.jsonl', 'cross_encoder': 'cross_encoder_pairs.jsonl',
           'object_typos': 'object_typos.json', 'object': 'object_labels.jsonl',
           'modality': 'modality_labels.jsonl', 'attributes': 'attribute_labels.jsonl'}


def project_samples(samples, kind):
    if kind not in EXPORTS:
        raise ValueError('Неизвестный формат экспорта')
    if kind in ('cross_encoder', 'object_typos'):
        # Целая фраза не является названием с опечаткой. Не вырезаем изменённые
        # названия эвристикой: нужны специально сгенерированные object-only строки.
        if any(s['provenance'].get('mode') != 'objects' for s in samples):
            raise ValueError('Для пар названий выберите режим «Генерация синонимов» и создайте новый датасет')
        if kind == 'cross_encoder':
            rows = [{'typo': s['input'], 'correct_name': s['expected']['object']} for s in samples]
        else:
            groups = {}
            for s in samples:
                if s['provenance'].get('method') == 'typo':
                    groups.setdefault(s['expected']['object'], []).append(s['input'])
            return json.dumps(groups, ensure_ascii=False, indent=2).encode('utf-8')
    elif kind == 'structured':
        rows = samples
    else:
        rows = [{'sample_id': s['sample_id'], 'input': s['input'], 'label': s['expected'][kind],
                 'split': s['split']} for s in samples]
    return ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows).encode('utf-8')
