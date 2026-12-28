import React from "react";
import AttributePresets from "./AttributePresets";

export const DATASET_OPTION_DEFAULTS = { word_order: true, use_aliases: false, typos_enabled: false, typos_per_phrase: 1, typo_count: 1, typo_target: "all", include_attributes: false, seed: 42, mode: "phrases", object_cases: ["nomn"], use_actions: false };
export const MODALITY_LABELS = { text: "Текст", image: "Изображения", map: "Карты" };

export default function DatasetGenerationOptions({ catalog, modalities, setModalities, options, setOptions, groupsText, setGroupsText, templatesText, setTemplatesText, idPrefix = "dataset", allowObjectMode = false }) {
  const LABELS = MODALITY_LABELS;
  const toggle = (items, key) => items.includes(key) ? items.filter((item) => item !== key) : [...items, key];
  const option = (key, value) => setOptions((current) => ({ ...current, [key]: value }));
  let editableTemplates = [];
  try { const parsed = JSON.parse(templatesText); if (Array.isArray(parsed) && parsed.every((item) => item && typeof item === "object" && !Array.isArray(item))) editableTemplates = parsed; } catch { /* JSON editor retains incomplete input until corrected. */ }
  const changeTemplate = (index, changes) => setTemplatesText(JSON.stringify(editableTemplates.map((template, i) => i === index ? { ...template, ...changes } : template), null, 2));
  const objectMode = options.mode === "objects";
  const actions = options.actions?.length ? options.actions : (catalog.actions || []);
  const cases = [["nomn", "Именительный"], ["gent", "Родительный"], ["datv", "Дательный"], ["accs", "Винительный"], ["ablt", "Творительный"], ["loct", "Предложный"]];
  const typoTypes = {delete_letter: "Удаление буквы", insert_letter: "Вставка буквы", repeat_letter: "Повтор буквы", transpose_letters: "Перестановка соседних букв", keyboard_substitution: "Соседняя клавиша", phonetic_substitution: "Фонетическая замена"};
  return <div className="dataset-generation-options">
        {allowObjectMode && <label>Что создавать<select className="form-select" value={options.mode || "phrases"} onChange={(e) => setOptions((current) => ({...current, mode: e.target.value, include_attributes: false, typo_target: "all"}))}><option value="phrases">Фразы с объектом и модальностью</option><option value="objects">Генерация синонимов</option></select></label>}
        {objectMode && <fieldset><legend>Падежи названий</legend>{cases.map(([key, label]) => <label key={key}><input type="checkbox" checked={(options.object_cases || ["nomn"]).includes(key)} onChange={() => option("object_cases", toggle(options.object_cases || ["nomn"], key))} /> {label} </label>)}<p>Создаются названия без команд. Синонимы берутся из исходного списка после |; падежные формы создаются локально. Нейросеть не используется.</p></fieldset>}
        {!objectMode && <><label><input type="checkbox" checked={!!options.use_actions} onChange={(e) => setOptions((current) => ({...current, use_actions: e.target.checked, actions}))} /> Использовать словарь действий</label>
        {options.use_actions && <div><p>Действие задаёт модальность и падеж. Формулировки разделяются |. Изменения действуют для этого запуска.</p>{actions.map((action, index) => <fieldset key={action.id}><legend>Действие {action.id} · {LABELS[action.modality]} · {action.case}</legend><label>Формулировки действия {action.id}<input className="form-input" value={action.forms.join(" | ")} onChange={(e) => option("actions", actions.map((a, i) => i === index ? {...a, forms: e.target.value.split("|").map((s) => s.trim())} : a))} /></label><label>Предлог действия {action.id}<input className="form-input" value={action.preposition} onChange={(e) => option("actions", actions.map((a, i) => i === index ? {...a, preposition: e.target.value} : a))} /></label></fieldset>)}</div>}</>}
        <div hidden={objectMode}>
        <fieldset><legend>Модальности</legend><div className="datasets-options">{Object.entries(LABELS).map(([key, label]) => <label key={key}><input type="checkbox" checked={modalities.includes(key)} onChange={() => setModalities(toggle(modalities, key))} /> {label}</label>)}</div></fieldset></div>
        <div className="datasets-options">
          <label hidden={objectMode}><input type="checkbox" checked={options.word_order} onChange={(e) => option("word_order", e.target.checked)} /> Варианты порядка слов</label>
          <label><input type="checkbox" checked={options.use_aliases} onChange={(e) => option("use_aliases", e.target.checked)} /> Использовать синонимы</label>
          <label><input type="checkbox" checked={options.typos_enabled} onChange={(e) => option("typos_enabled", e.target.checked)} /> Добавлять опечатки</label>
        </div>
        {options.typos_enabled && <div className="datasets-controls">
          <label>Опечаток в варианте<select className="form-select" value={options.typo_count} onChange={(e) => option("typo_count", Number(e.target.value))}><option value={1}>1</option><option value={2}>2</option></select></label>
          <label>Вариантов с опечатками<input className="form-input" type="number" min="1" value={options.typos_per_phrase} onChange={(e) => option("typos_per_phrase", Number(e.target.value))} /></label>
          <label>Где делать опечатки<select className="form-select" value={options.typo_target} disabled={objectMode} onChange={(e) => option("typo_target", e.target.value)}><option value="all">Во всей фразе</option><option value="object">В названии объекта</option><option value="outside_object">Сохранять название объекта</option></select></label>
        </div>}
        {options.typos_enabled && <fieldset><legend>Типы опечаток</legend>{Object.entries(typoTypes).map(([key, label]) => <label key={key}><input type="checkbox" checked={(options.typo_operations || Object.keys(typoTypes)).includes(key)} onChange={() => option("typo_operations", toggle(options.typo_operations || Object.keys(typoTypes), key))} /> {label} </label>)}<p>Обычные локальные алгоритмы. Частоты реальных ошибок здесь не моделируются.</p></fieldset>}
        <label hidden={objectMode}><input type="checkbox" checked={options.include_attributes} onChange={(e) => option("include_attributes", e.target.checked)} /> Учитывать признаки и свойства</label>
        {options.include_attributes && <><AttributePresets groupsText={groupsText} setGroupsText={setGroupsText} /><label htmlFor={`${idPrefix}-attributes`}>Группы признаков</label><textarea id={`${idPrefix}-attributes`} className="form-input datasets-textarea" value={groupsText} onChange={(e) => setGroupsText(e.target.value)} /><small>Одна группа на строку: сезон: зимой =&gt; зима | летом =&gt; лето. Слева форма во фразе, справа метка в разметке. Из одной группы выбирается не больше одного значения; также создаются варианты без признаков.</small></>}
        <details hidden={objectMode || options.use_actions}><summary>Редактировать шаблоны</summary>
          <p>Вместо названия пишите {"{object}"}, вместо признаков — {"{attributes}"}. Выберите падеж названия для этой фразы.</p>
          {editableTemplates.map((template, index) => <fieldset key={index}>
            <legend>Шаблон {index + 1}</legend>
            <label>Фраза шаблона {index + 1}<input className="form-input" value={template.text || ""} onChange={(e) => changeTemplate(index, { text: e.target.value })} /></label>
            <label>Другой порядок слов {index + 1}<input className="form-input" value={template.alternate || ""} onChange={(e) => changeTemplate(index, { alternate: e.target.value || null })} /></label>
            <div className="datasets-controls">
              <label>Модальность шаблона {index + 1}<select className="form-select" value={template.modality} onChange={(e) => changeTemplate(index, { modality: e.target.value })}>{Object.entries(LABELS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
              <label>Падеж названия {index + 1}<select className="form-select" value={template.case || "nomn"} onChange={(e) => changeTemplate(index, { case: e.target.value })}>{[["nomn", "Именительный — осина"], ["gent", "Родительный — осины"], ["datv", "Дательный — осине"], ["accs", "Винительный — осину"], ["ablt", "Творительный — осиной"], ["loct", "Предложный — об осине"]].map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
            </div>
            <button type="button" className="dynamic-secondary-button" onClick={() => setTemplatesText(JSON.stringify(editableTemplates.filter((_, i) => i !== index), null, 2))}>Убрать шаблон {index + 1}</button>
          </fieldset>)}
          <button type="button" className="dynamic-secondary-button" onClick={() => setTemplatesText(JSON.stringify([...editableTemplates, { id: `custom_${Date.now()}`, modality: "text", case: "loct", text: "Расскажи о {object}{attributes}.", alternate: null }], null, 2))}>Добавить шаблон</button>
          <button type="button" className="dynamic-secondary-button" onClick={() => setTemplatesText(JSON.stringify(catalog.templates, null, 2))}>Вернуть примеры шаблонов</button>
          <details><summary>Расширенное редактирование JSON</summary><label htmlFor={`${idPrefix}-templates`}>Шаблоны в JSON</label><textarea id={`${idPrefix}-templates`} className="form-input datasets-code" value={templatesText} onChange={(e) => setTemplatesText(e.target.value)} /></details>
        </details>
  </div>;
}
