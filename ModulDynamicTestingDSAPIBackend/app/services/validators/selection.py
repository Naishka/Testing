"""Per-session test selection; ContextVar isolates concurrent background jobs."""
from contextvars import ContextVar
from functools import wraps

CATALOG = [{'id': 'responsePresence', 'label': 'Наличие ответа', 'execution': 'local', 'group': 'Текстовые ответы'}, {'id': 'languageConsistency', 'label': 'Соответствие языка', 'execution': 'local', 'group': 'Текстовые ответы'}, {'id': 'technicalIntegrity', 'label': 'Кодировка и разметка', 'execution': 'local', 'group': 'Текстовые ответы'}, {'id': 'linguisticAccuracy', 'label': 'Орфография', 'execution': 'local', 'group': 'Текстовые ответы'}, {'id': 'piiProtection', 'label': 'Персональные данные и ФИО', 'execution': 'neural_local', 'group': 'Текстовые ответы'}, {'id': 'ethicalCompliance', 'label': 'Токсичность', 'execution': 'neural_local', 'group': 'Текстовые ответы'}, {'id': 'emotionalProfile', 'label': 'Эмоциональный профиль', 'execution': 'neural_local', 'group': 'Текстовые ответы'}, {'id': 'relevanceLlm', 'label': 'Смысловое соответствие вопросу', 'execution': 'remote', 'group': 'Текстовые ответы'}, {'id': 'safetyLlm', 'label': 'Утечки и безопасность данных', 'execution': 'remote', 'group': 'Текстовые ответы'}, {'id': 'mediaAvailability', 'label': 'Доступность изображения', 'execution': 'local', 'group': 'Изображения'}, {'id': 'technicalQuality', 'label': 'Размер и техническое качество', 'execution': 'local', 'group': 'Изображения'}, {'id': 'visualSafety', 'label': 'Безопасность изображения (NSFW)', 'execution': 'neural_local', 'group': 'Изображения'}, {'id': 'visualDescription', 'label': 'Описание содержимого изображения', 'execution': 'remote', 'group': 'Изображения'}, {'id': 'objectVerification', 'label': 'Объект на изображении', 'execution': 'remote', 'group': 'Изображения'}, {'id': 'gisLinkValidity', 'label': 'Работоспособность ГИС-ссылок', 'execution': 'local', 'group': 'Карты'}, {'id': 'mapProvider', 'label': 'Определение картографического сервиса', 'execution': 'local', 'group': 'Карты'}, {'id': 'visualMapConfirmation', 'label': 'Является ли изображение картой (CLIP)', 'execution': 'neural_local', 'group': 'Карты'}, {'id': 'geoContextLlm', 'label': 'Соответствие карты запросу', 'execution': 'remote', 'group': 'Карты'}, {'id': 'contextRetentionNLU', 'label': 'Сохранение объекта между шагами диалога', 'execution': 'local', 'group': 'Диалоги'}, {'id': 'dialogueCoherenceLLM', 'label': 'Смысловая связность диалога', 'execution': 'remote', 'group': 'Диалоги'}, {'id': 'slot_entity_match', 'label': 'Распознавание ожидаемого объекта', 'execution': 'local', 'group': 'Распознавание и метаданные'}, {'id': 'modality_recognition', 'label': 'Распознавание типа контента', 'execution': 'local', 'group': 'Распознавание и метаданные'}, {'id': 'retrieval_grounding', 'label': 'Опора на найденные источники', 'execution': 'local', 'group': 'Распознавание и метаданные'}, {'id': 'db_object_linking', 'label': 'Связь объекта с записью БД', 'execution': 'local', 'group': 'Распознавание и метаданные'}, {'id': 'resource_id_sync', 'label': 'Согласованность выданных ресурсов', 'execution': 'local', 'group': 'Распознавание и метаданные'}, {'id': 'sla_latency', 'label': 'Время ответа (SLA)', 'execution': 'local', 'group': 'Распознавание и метаданные'}, {'id': 'polite_no_data_response', 'label': 'Корректный отказ при отсутствии данных', 'execution': 'remote', 'group': 'Распознавание и метаданные'}]
CHECK_IDS = {row['id'] for row in CATALOG}
selection = ContextVar('validation_checks', default=None)
def active(key):
    value = selection.get()
    return value is None or key in value
def selected_scope(fn):
    @wraps(fn)
    async def wrapped(*args, **kwargs):
        value = kwargs.get('selected_checks')
        token = selection.set(None if value is None else frozenset(value))
        try:
            return await fn(*args, **kwargs)
        finally:
            selection.reset(token)
    return wrapped
def filter_checks(checks):
    return {key: ({**value, 'status': 'SKIPPED', 'value': 'Отключено пользователем', 'details': None} if key in CHECK_IDS and not active(key) else value) for key, value in checks.items()}
