import ObjectListImport from "../ObjectListImport";
import React, { useEffect, useRef, useState } from "react";
import DatasetGenerationOptions, { DATASET_OPTION_DEFAULTS, MODALITY_LABELS } from "../DatasetGenerationOptions";
import ClassificationClassPicker from "../ClassificationClassPicker";
import { getDatasetCatalog, parseAttributeGroups, parseDatasetObjects } from "../../services/datasetApi";
import { previewDynamicQuestions } from "../../services/dynamicTestingApi";
import "../../styles/datasets.css";
import "../../styles/question-preparation.css";

const PAGE_SIZE = 20;

export default function QuestionPreparationPanel({ objects, setObjects, onPlanChange, disabled, savedPlan }) {
  const preparation = savedPlan?.question_preparation;
  const initial = preparation?.dataset;
  const [restored, setRestored] = useState(false);
  const [catalog, setCatalog] = useState(null);
  const [source, setSource] = useState(initial?.mode === "classification" ? "classification" : preparation?.source || "local");
  const [classCodes, setClassCodes] = useState([]);
  const [count, setCount] = useState(preparation?.variants_per_phrase || 5);
  const [modalities, setModalities] = useState(initial?.modalities || ["text", "image", "map"]);
  const [options, setOptions] = useState(() => {
    const defaults = { ...DATASET_OPTION_DEFAULTS };
    if (initial?.mode === "phrases") {
      for (const key of [...Object.keys(defaults), "actions", "typo_operations"]) defaults[key] = initial[key];
    }
    return defaults;
  });
  const [groupsText, setGroupsText] = useState(initial?.attribute_groups?.map(group =>
    group.name + ": " + group.values.map(v => typeof v === "string" ? v : v.text + " => " + v.value).join(" | ")
  ).join("\n") || "сезон: зимой => зима | летом => лето\nместо: на берегу воды | в лесу");
  const [templatesText, setTemplatesText] = useState("");
  const [preview, setPreview] = useState(null);
  const [rows, setRows] = useState([]);
  const [approved, setApproved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [page, setPage] = useState(0);
  const classification = source === "classification";
  const fingerprint = JSON.stringify({ objects, source, classCodes, count, modalities, options, groupsText, templatesText });
  const latestFingerprint = useRef(fingerprint);
  latestFingerprint.current = fingerprint;

  useEffect(() => {
    let alive = true;
    getDatasetCatalog().then((value) => {
      if (alive) {
        setCatalog(value); setTemplatesText(JSON.stringify(initial?.templates || value.templates, null, 2));
        setClassCodes(initial?.classification_classes || (value.classification_classes || []).map(({ code }) => code));
      }
    }).catch((err) => { if (alive) setError(err.message); });
    return () => { alive = false; };
  }, [initial]);

  useEffect(() => { setApproved(false); }, [fingerprint]);
  useEffect(() => {
    if (!catalog || !savedPlan || restored) return;
    setPreview({ fingerprint, response: { preparation, summary: {} } });
    setRows(savedPlan.reviewed_questions.map(row => ({ ...row, selected: true })));
    setRestored(true);
    setApproved(true);
  }, [catalog, savedPlan, restored, fingerprint, preparation]);
  const selected = rows.filter((row) => row.selected);
  const stale = preview && preview.fingerprint !== fingerprint;
  const valid = selected.length > 0 && selected.every((row) => row.text.trim() && row.text.length <= 2000 && !Array.from(row.text).some((c) => c.charCodeAt(0) < 32 || c === "|") && !row.text.includes("{object}") && !row.text.includes("<ОФФ>"));
  useEffect(() => {
    onPlanChange(approved && !stale && valid ? {
      questions: selected.map(({ selected: ignored, issues, ...row }) => ({ ...row, text: row.text.trim() })),
      preparation: preview.response.preparation,
    } : null);
    // selected is derived from rows; avoid publishing a new plan on unrelated renders.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [approved, stale, valid, rows, preview, onPlanChange]);

  async function generate() {
    setError(""); setApproved(false); setPreview(null); setRows([]); onPlanChange(null);
    const startedFor = fingerprint;
    try {
      const name = "Вопросы для динамического тестирования";
      const dataset = classification ? { name, mode: "classification", classification_classes: classCodes } : {
        name, objects: parseDatasetObjects(objects.join("\n")),
        modalities, templates: JSON.parse(templatesText), ...options,
        attribute_groups: options.include_attributes ? parseAttributeGroups(groupsText) : [],
      };
      if (!classification && !Array.isArray(dataset.templates)) throw new Error("Шаблоны должны быть массивом JSON.");
      setBusy(true);
      const response = await previewDynamicQuestions({ source: classification ? "local" : source, dataset, variants_per_phrase: count });
      if (latestFingerprint.current !== startedFor) throw new Error("Настройки изменились во время генерации. Подготовьте вопросы заново.");
      setPreview({ fingerprint: startedFor, response });
      setRows(response.questions.map((row) => ({ ...row, selected: true })));
      setPage(0);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  function edit(id, changes) {
    setApproved(false);
    setRows((current) => current.map((row) => row.id === id ? { ...row, ...changes } : row));
  }

  return <section className="question-preparation datasets-page" aria-label="Подготовка вопросов">
    <h3>1. Подготовьте вопросы</h3>
    <p>Отредактируйте вопросы перед отправкой ЭкоБоту. Отправка начнётся после запуска тестирования.</p>
    <p>Подготовка по шаблонам работает локально.</p>
    {error && <div className="status-error" role="alert">{error}</div>}
    <fieldset disabled={disabled || busy}>
      <legend>Настройки вопросов</legend>
      <label htmlFor="question-source">Способ подготовки</label>
      <select id="question-source" className="form-select" value={source} onChange={(e) => setSource(e.target.value)}>
        <option value="local">По шаблонам — как в «Размеченных данных»</option>
        <option value="configured">Через генератор из «Настроек генерации»</option>
        {!!catalog?.classification_classes?.length && <option value="classification">По шаблонам классификации ЭкоАссистента</option>}
      </select>
      {source === "configured" && <><p>Сначала создаются исходные фразы по шаблонам ниже, затем выбранный генератор (например, GigaChat) создаёт варианты. Его модель и опечатки задаются в «Настройках генерации». Нейросеть может давать разные варианты при повторном запуске.</p><label htmlFor="question-count">Вариантов на исходную фразу</label><input id="question-count" className="form-input" type="number" min="1" max="10" value={count} onChange={(e) => setCount(Number(e.target.value))} /></>}
      {catalog && (classification ? <ClassificationClassPicker classes={catalog.classification_classes}
        selected={classCodes} onChange={setClassCodes} /> : <>
        <ObjectListImport idPrefix="question" disabled={disabled || busy} onImport={(items) => setObjects(items.map((item) => [item.name, ...(item.aliases || [])].join(" | ")))} />
        <DatasetGenerationOptions idPrefix="question" catalog={catalog} modalities={modalities} setModalities={setModalities}
          options={options} setOptions={setOptions} groupsText={groupsText} setGroupsText={setGroupsText}
          templatesText={templatesText} setTemplatesText={setTemplatesText} />
      </>)}
      <p>Не более 1000 вопросов за запуск. Для большего набора используйте отдельную вкладку «Размеченные данные».</p>
      <button type="button" className="btn btn--launch" disabled={!catalog || (classification ? !classCodes.length : !objects.length)} onClick={generate}>{busy ? "Подготовка вопросов…" : "Подготовить вопросы"}</button>
    </fieldset>
    {preview && <div className="question-preview">
      <h3>2. Проверьте и исправьте вопросы</h3>
      {stale && <p className="status-error" role="alert">Настройки или объекты изменились. Подготовьте вопросы заново перед отправкой.</p>}
      {preview.response.summary.warnings?.filter((message) => !message.startsWith("Для разбиения по объектам")).map((message) => <p key={message}>{message}</p>)}
      <p aria-live="polite">Подготовлено: {rows.length}. Выбрано для отправки: {selected.length}.</p>
      <button type="button" className="dynamic-secondary-button" disabled={disabled || busy || stale} onClick={() => { setApproved(false); setRows((current) => current.map((row) => ({ ...row, selected: !current.every((r) => r.selected) }))); }}>{rows.every((row) => row.selected) ? "Снять выбор со всех" : "Выбрать все"}</button>
      <fieldset disabled={disabled || busy || stale}>
        <legend>Список вопросов</legend>
        {rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map((row, index) => {
          const n = page * PAGE_SIZE + index + 1;
          return <div className={`prepared-question ${row.selected ? "" : "prepared-question--excluded"}`} key={row.id}>
            <label><input type="checkbox" checked={row.selected} onChange={(e) => edit(row.id, { selected: e.target.checked })} /> Отправить вопрос {n}</label>
            <label htmlFor={`question-${row.id}`}>Вопрос {n}</label>
            <textarea id={`question-${row.id}`} className="form-textarea" rows={2} maxLength={2000} value={row.text} onChange={(e) => edit(row.id, { text: e.target.value })} />
            <div className="prepared-question-context">
              {row.object && <span>Ожидаемый объект: <strong>{row.object}</strong></span>}
              {row.class_template ? <>
                <span>Ожидаемый класс: <strong>{row.class_template}</strong></span>
                <span>Модальность: {MODALITY_LABELS[row.modality] || "Не задаётся"}</span>
              </> : <label>Ожидаемая модальность {n}<select className="form-select" value={row.modality} onChange={(e) => edit(row.id, { modality: e.target.value })}>{Object.entries(MODALITY_LABELS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>}
            </div>
            {Object.keys(row.attributes).length > 0 && <p>Признаки: {Object.entries(row.attributes).map(([key, value]) => `${key}: ${value}`).join(", ")}</p>}
            {row.text !== row.original_text ? <small>Изменён вручную. Исходный вариант: {row.original_text}</small> : row.issues?.length > 0 && <p className="prepared-warning">Проверьте название объекта и формулировку. Для тестов с опечатками и синонимами изменение названия может быть намеренным.</p>}
            <details><summary>Источник вопроса</summary><p>{row.template} · {row.provenance.strategy || row.provenance.preparation_source}</p>
              {row.classification_slots && <pre>{JSON.stringify(row.classification_slots, null, 2)}</pre>}
            </details>
          </div>;
        })}
      </fieldset>
      <div className="question-pagination"><button type="button" className="dynamic-secondary-button" disabled={page === 0} onClick={() => setPage(page - 1)}>Предыдущие вопросы</button><span>Страница {page + 1} из {Math.max(1, Math.ceil(rows.length / PAGE_SIZE))}</span><button type="button" className="dynamic-secondary-button" disabled={(page + 1) * PAGE_SIZE >= rows.length} onClick={() => setPage(page + 1)}>Следующие вопросы</button></div>
      {!valid && <p role="alert">Выберите хотя бы один готовый вопрос. Выбранные вопросы не должны быть пустыми, содержать плейсхолдеры или разделитель |.</p>}
      <label><input type="checkbox" checked={approved && !stale} disabled={disabled || busy || stale || !valid} onChange={(e) => setApproved(e.target.checked)} /> Вопросы проверены — список готов к отправке</label>
      <p>ЭкоБоту будут отправлены только выбранные фразы в показанном виде. Повторной генерации и добавления опечаток при отправке не будет.</p>
    </div>}
  </section>;
}
