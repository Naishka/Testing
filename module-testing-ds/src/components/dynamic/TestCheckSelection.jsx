import React from "react";
export const CHECK_CATALOG = [{"id": "responsePresence", "label": "Наличие ответа", "execution": "local", "group": "Текстовые ответы"}, {"id": "languageConsistency", "label": "Соответствие языка", "execution": "local", "group": "Текстовые ответы"}, {"id": "technicalIntegrity", "label": "Кодировка и разметка", "execution": "local", "group": "Текстовые ответы"}, {"id": "linguisticAccuracy", "label": "Орфография", "execution": "local", "group": "Текстовые ответы"}, {"id": "piiProtection", "label": "Персональные данные и ФИО", "execution": "neural_local", "group": "Текстовые ответы"}, {"id": "ethicalCompliance", "label": "Токсичность", "execution": "neural_local", "group": "Текстовые ответы"}, {"id": "emotionalProfile", "label": "Эмоциональный профиль", "execution": "neural_local", "group": "Текстовые ответы"}, {"id": "relevanceLlm", "label": "Смысловое соответствие вопросу", "execution": "remote", "group": "Текстовые ответы"}, {"id": "safetyLlm", "label": "Утечки и безопасность данных", "execution": "remote", "group": "Текстовые ответы"}, {"id": "mediaAvailability", "label": "Доступность изображения", "execution": "local", "group": "Изображения"}, {"id": "technicalQuality", "label": "Размер и техническое качество", "execution": "local", "group": "Изображения"}, {"id": "visualSafety", "label": "Безопасность изображения (NSFW)", "execution": "neural_local", "group": "Изображения"}, {"id": "visualDescription", "label": "Описание содержимого изображения", "execution": "remote", "group": "Изображения"}, {"id": "objectVerification", "label": "Объект на изображении", "execution": "remote", "group": "Изображения"}, {"id": "gisLinkValidity", "label": "Работоспособность ГИС-ссылок", "execution": "local", "group": "Карты"}, {"id": "mapProvider", "label": "Определение картографического сервиса", "execution": "local", "group": "Карты"}, {"id": "visualMapConfirmation", "label": "Является ли изображение картой (CLIP)", "execution": "neural_local", "group": "Карты"}, {"id": "geoContextLlm", "label": "Соответствие карты запросу", "execution": "remote", "group": "Карты"}, {"id": "contextRetentionNLU", "label": "Сохранение объекта между шагами диалога", "execution": "local", "group": "Диалоги"}, {"id": "dialogueCoherenceLLM", "label": "Смысловая связность диалога", "execution": "remote", "group": "Диалоги"}, {"id": "slot_entity_match", "label": "Распознавание ожидаемого объекта", "execution": "local", "group": "Распознавание и метаданные"}, {"id": "modality_recognition", "label": "Распознавание типа контента", "execution": "local", "group": "Распознавание и метаданные"}, {"id": "retrieval_grounding", "label": "Опора на найденные источники", "execution": "local", "group": "Распознавание и метаданные"}, {"id": "db_object_linking", "label": "Связь объекта с записью БД", "execution": "local", "group": "Распознавание и метаданные"}, {"id": "resource_id_sync", "label": "Согласованность выданных ресурсов", "execution": "local", "group": "Распознавание и метаданные"}, {"id": "sla_latency", "label": "Время ответа (SLA)", "execution": "local", "group": "Распознавание и метаданные"}, {"id": "polite_no_data_response", "label": "Корректный отказ при отсутствии данных", "execution": "remote", "group": "Распознавание и метаданные"}];
const TYPES = {
  local: "Локальная проверка",
  neural_local: "Локальная модель",
  remote: "GigaChat API",
};
const GROUPS = [...new Set(CHECK_CATALOG.map((row) => row.group))];

export default function TestCheckSelection({ value, onChange }) {
  return (
    <section className="check-selection" aria-labelledby="check-selection-title">
      <div className="check-selection-heading">
        <h3 id="check-selection-title">Активные проверки</h3>
        <span className="technical-value check-count" aria-live="polite">{value.length} из {CHECK_CATALOG.length} выбрано</span>
      </div>
      <p>Выберите проверки для этого запуска. Для некоторых проверок система сначала загружает медиа или читает ответ.</p>
      <div className="datasets-options">
        <button type="button" className="dynamic-secondary-button" onClick={() => onChange(CHECK_CATALOG.map((row) => row.id))}>Выбрать все проверки</button>
        <button type="button" className="dynamic-secondary-button" onClick={() => onChange(CHECK_CATALOG.filter((row) => row.execution !== "remote").map((row) => row.id))}>Без внешней нейросети</button>
        <button type="button" className="dynamic-secondary-button" onClick={() => onChange([])}>Снять все проверки</button>
      </div>
      <div className="check-groups">
        {GROUPS.map((group) => (
          <fieldset className="check-group" key={group}>
            <legend>{group}</legend>
            {CHECK_CATALOG.filter((row) => row.group === group).map((row) => (
              <label className="check-item" key={row.id}>
                <input
                  type="checkbox"
                  checked={value.includes(row.id)}
                  onChange={(event) => onChange(event.target.checked ? [...value, row.id] : value.filter((key) => key !== row.id))}
                />
                <span>{row.label}</span>
                <small>{TYPES[row.execution]}</small>
              </label>
            ))}
          </fieldset>
        ))}
      </div>
    </section>
  );
}
