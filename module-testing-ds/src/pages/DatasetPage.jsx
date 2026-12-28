import LaunchConfigurations from "../components/LaunchConfigurations";
import ObjectListImport from "../components/ObjectListImport";
import { convertObjectTypos } from "../services/objectTyposApi";
import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import * as api from "../services/datasetApi";
import "../styles/object-typos.css";
import "../styles/datasets.css";
import DatasetGenerationOptions, { DATASET_OPTION_DEFAULTS } from "../components/DatasetGenerationOptions";
import DatasetSizeNotice from "../components/DatasetSizeNotice";
import ClassificationClassPicker from "../components/ClassificationClassPicker";

const LABELS = { text: "Текст", image: "Изображения", map: "Карты" };
const STATUSES = { pending: "Ожидание", running: "Генерация", completed: "Готово", failed: "Ошибка", cancelling: "Отмена…", cancelled: "Отменено" };
const defaults = DATASET_OPTION_DEFAULTS;
const objectLines = (objects) => objects.map((obj) => typeof obj === "string" ? obj : [obj.name, ...(obj.aliases || [])].join(" | ")).join("\n");

function saveBlob(blob, filename) {
  const url = window.URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url; anchor.download = filename; anchor.click();
  setTimeout(() => window.URL.revokeObjectURL(url), 1000);
}

export default function DatasetPage() {
  const [params, setParams] = useSearchParams();
  const runId = params.get("run") || "";
  const [catalog, setCatalog] = useState(null);
  const [name, setName] = useState("Новый датасет");
  const [classification, setClassification] = useState(false);
  const [classCodes, setClassCodes] = useState([]);
  const [objectsText, setObjectsText] = useState("");
  const [modalities, setModalities] = useState(["text", "image", "map"]);
  const [options, setOptions] = useState(defaults);
  const [groupsText, setGroupsText] = useState("сезон: зимой => зима | летом => лето\nместо: на берегу воды | в лесу");
  const [templatesText, setTemplatesText] = useState("");
  const [runs, setRuns] = useState([]);
  const [run, setRun] = useState(null);
  const [preview, setPreview] = useState(null);
  const [page, setPage] = useState(0);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [pollVersion, setPollVersion] = useState(0);
  const [predictionText, setPredictionText] = useState("");
  const [fields, setFields] = useState(["object", "modality", "attributes"]);
  const [comparison, setComparison] = useState(null);
  const [conversionFile, setConversionFile] = useState(null);

  useEffect(() => {
    let alive = true;
    Promise.all([api.getDatasetCatalog(), api.listDatasets()]).then(([data, history]) => {
      if (!alive) return;
      setCatalog(data); setTemplatesText(JSON.stringify(data.templates, null, 2)); setRuns(history);
      setClassCodes((data.classification_classes || []).map(({ code }) => code));
    }).catch((err) => { if (alive) setError(err.message); });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    setRun(null); setPreview(null); setComparison(null); setPage(0);
    if (!runId) return undefined;
    const controller = new AbortController();
    let timer;
    async function poll() {
      try {
        const data = await api.getDataset(runId, controller.signal);
        if (controller.signal.aborted) return;
        setRun(data);
        if (["pending", "running", "cancelling"].includes(data.status)) timer = setTimeout(poll, 1500);
        else setRuns(await api.listDatasets());
      } catch (err) { if (!controller.signal.aborted) setError(err.message); }
    }
    poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [runId, pollVersion]);

  useEffect(() => {
    if (run?.status !== "completed") return undefined;
    const controller = new AbortController();
    api.getDatasetSamples(runId, page, filter, controller.signal).then((value) => {
      if (!controller.signal.aborted) setPreview(value);
    }).catch((err) => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [runId, run?.status, page, filter]);

  const toggle = (values, value) => values.includes(value) ? values.filter((item) => item !== value) : [...values, value];

  function generationValue() {
    if (classification) {
      return { name: name.trim(), mode: "classification", classification_classes: classCodes };
    }
    const templates = options.mode === "objects" || options.use_actions ? catalog.templates : JSON.parse(templatesText);
    if (!Array.isArray(templates)) throw new Error("Шаблоны должны быть массивом.");
    return {name: name.trim(), objects: api.parseDatasetObjects(objectsText), modalities, templates,
      ...options, ...(options.use_actions ? {actions: options.actions || catalog.actions || []} : {}),
      attribute_groups: options.include_attributes ? api.parseAttributeGroups(groupsText) : []};
  }
  let sizeValue = null;
  try {
    if (catalog && !classification) sizeValue = generationValue();
  } catch { /* Незаконченные поля проверяются при отправке формы. */ }

  async function start(event) {
    event.preventDefault(); setError(""); setBusy("generate");
    try {
      if (!classification && !modalities.length) throw new Error("Выберите хотя бы одну модальность.");
      const value = generationValue();
      const result = await api.startDataset(value);
      setParams({ run: result.id }); setComparison(null);
    } catch (err) { setError(err instanceof SyntaxError ? "Некорректный JSON шаблонов." : err.message); }
    finally { setBusy(""); }
  }

  async function cancelGeneration() {
    setError(""); setBusy("cancel");
    try {
      const result = await api.cancelDataset(runId);
      setRun((current) => current?.id === runId ? {...current, status: result.status} : current);
      setPollVersion((value) => value + 1);
    } catch (err) { setError(err.message); }
    finally { setBusy(""); }
  }

  async function download(filename) {
    setError(""); setBusy(filename);
    try { saveBlob(await api.downloadDataset(runId, filename), filename); }
    catch (err) { setError(err.message); }
    finally { setBusy(""); }
  }

  function restore(value) {
    setName(value.name);
    setClassification(value.mode === "classification");
    if (value.mode === "classification") {
      setClassCodes(value.classification_classes);
      return;
    }
    setObjectsText(objectLines(value.objects)); setModalities(value.modalities);
    setOptions({...defaults, ...Object.fromEntries(Object.entries(value).filter(([key]) => key in defaults || ["actions", "typo_operations"].includes(key)))});
    setGroupsText(value.attribute_groups.map((group) => `${group.name}: ${group.values.map((v) => typeof v === "string" ? v : `${v.text} => ${v.value}`).join(" | ")}`).join("\n"));
    setTemplatesText(JSON.stringify(value.templates, null, 2));
  }

  async function compare() {
    setError(""); setBusy("compare"); setComparison(null);
    try {
      const value = JSON.parse(predictionText);
      if (!fields.length) throw new Error("Выберите хотя бы одно поле сравнения.");
      setComparison(await api.compareDataset(runId, { predictions: Array.isArray(value) ? value : value.predictions, fields }));
      setRun(await api.getDataset(runId));
    } catch (err) { setError(err instanceof SyntaxError ? "Некорректный JSON результатов распознавания." : err.message); }
    finally { setBusy(""); }
  }

  const generating = ["pending", "running", "cancelling"].includes(run?.status);
  const classificationRun = run?.request_snapshot.mode === "classification";
  return <main className="typos-page datasets-page">
    <header className="page-heading">
      <h1>Размеченные данные</h1>
      <p>Генерируйте запросы с ожидаемой разметкой.</p>
    </header>
    {error && <div className="status-error" role="alert">{error}<button type="button" className="dynamic-secondary-button" onClick={() => { setError(""); setPollVersion((v) => v+1); }}>Повторить загрузку</button></div>}
    {!catalog ? <p>Загрузка шаблонов…</p> : <form onSubmit={start}>
      <section className="card dynamic-form">
        <h2>Параметры запуска</h2>
        <LaunchConfigurations kind="generation" build={generationValue} restore={restore} disabled={!!busy || generating} />
        <div className="field-stack">
          <label htmlFor="dataset-name">Название запуска</label>
          <input id="dataset-name" className="form-input" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} required />
        </div>
        {!!catalog.classification_classes?.length && <div className="field-stack">
          <label htmlFor="dataset-template-source">Набор шаблонов</label>
          <select id="dataset-template-source" className="form-select" value={classification ? "classification" : "custom"}
            onChange={(e) => setClassification(e.target.value === "classification")}>
            <option value="custom">Фразы и названия объектов</option>
            <option value="classification">Шаблоны классификации ЭкоАссистента</option>
          </select>
        </div>}
        {!classification &&
        <div className="dataset-source-grid">
          <div className="dataset-manual">
            <div className="field-stack">
              <label htmlFor="dataset-objects">Объекты, по одному в строке</label>
              <textarea id="dataset-objects" aria-describedby="dataset-object-help" className="form-input datasets-textarea" value={objectsText} onChange={(e) => setObjectsText(e.target.value)} placeholder={"Осина\nЛиственница сибирская"} required />
              <small id="dataset-object-help">Синонимы можно указать после <code>|</code></small>
            </div>
          </div>
          <ObjectListImport idPrefix="dataset" disabled={!!busy || generating} onImport={(objects) => setObjectsText(objectLines(objects))} />
        </div>}
      </section>
      <section className="card dynamic-form">
        <h2>Что генерировать</h2>
        {classification ? <ClassificationClassPicker classes={catalog.classification_classes}
          selected={classCodes} onChange={setClassCodes} /> : <DatasetGenerationOptions allowObjectMode catalog={catalog} modalities={modalities} setModalities={setModalities}
          options={options} setOptions={setOptions} groupsText={groupsText} setGroupsText={setGroupsText}
          templatesText={templatesText} setTemplatesText={setTemplatesText} />}
        <DatasetSizeNotice value={sizeValue} />
        <p className="typos-note">Синтетическую разметку нужно проверить перед обучением.</p>
        <button className="btn btn--launch" type="submit" disabled={!!busy || generating || (classification && !classCodes.length)}>{generating ? "Генерация выполняется…" : "Сгенерировать датасет"}</button>
      </section>
    </form>}
    <section className="card dynamic-form"><details><summary>Конвертация ранее сохранённого object_typos.json</summary><label htmlFor="dataset-converter">Файл словаря опечаток</label><input id="dataset-converter" type="file" accept=".json" onChange={(e) => setConversionFile(e.target.files?.[0] || null)} /><button type="button" className="dynamic-secondary-button" disabled={!conversionFile || !!busy} onClick={async () => {setBusy("convert"); setError(""); try {saveBlob(await convertObjectTypos(conversionFile), "cross_encoder_pairs.jsonl");} catch(err) {setError(err.message);} finally {setBusy("");}}}>Преобразовать в пары для кросс-энкодера</button></details><p><a href="/object-typos">Ранее созданные запуски генератора опечаток</a></p></section>
    <section className="card dynamic-form">
      {generating && <p><button type="button" className="dynamic-secondary-button" disabled={!!busy || run?.status === "cancelling"} onClick={cancelGeneration}>{run?.status === "cancelling" ? "Остановка генерации…" : "Отменить генерацию"}</button></p>}
      <h2>История запусков</h2><label htmlFor="dataset-history">Выбрать запуск</label>
      <select id="dataset-history" className="form-select" value={runId} onChange={(e) => { setError(""); setParams(e.target.value ? { run: e.target.value } : {}); }}><option value="">Выберите запуск</option>{runId && !runs.some((r) => r.id === runId) && <option value={runId}>{runId}</option>}{runs.map((r) => <option key={r.id} value={r.id}>{r.name || "Датасет"} · {new Date(r.created_at).toLocaleString()} · {STATUSES[r.status]}</option>)}</select>
      {run && <div aria-live="polite"><p><strong>{STATUSES[run.status]}</strong> · {run.progress}% · {run.request_snapshot.name}</p><progress aria-label="Прогресс генерации датасета" value={run.progress} max="100" />
        {classificationRun ? <p>Классов выбрано: {run.request_snapshot.classification_classes.length}</p>
          : <p>Исходных объектов: {run.request_snapshot.objects.length}</p>}
        {run.error && <div className="status-error" role="alert">{run.error}</div>}
        <button className="dynamic-secondary-button" type="button" onClick={() => restore(run.request_snapshot)}>Повторить настройки этого запуска</button><details><summary>Сохранённые параметры запуска</summary><pre>{JSON.stringify(run.request_snapshot, null, 2)}</pre></details>
      </div>}
    </section>
    {run?.status === "completed" && <>
      <section className="card">
        <h2>Результат генерации</h2>
        <div className="typos-stats">{[["Примеров", run.summary.samples], ["Объектов", run.summary.objects], ["С опечатками", run.summary.by_method.typo || 0], ["Неоднозначностей исключено", run.summary.ambiguous_inputs_removed]].map(([label, value]) => <div key={label}><strong>{value}</strong><span>{label}</span></div>)}</div>
        <div className="typos-downloads">
          <a className="dynamic-secondary-button" href={api.datasetUimDownloadUrl(runId)} download>
            Скачать пары УИМ МВА (JSON)
          </a>
        </div>
        <label htmlFor="dataset-filter">Показать модальность</label><select id="dataset-filter" className="form-select" value={filter} onChange={(e) => { setFilter(e.target.value); setPage(0); }}><option value="">Все модальности</option>{Object.entries(LABELS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select>
        {preview && <>
          <div className="typos-table-wrap"><table className="table table-striped">
            <thead><tr><th>Фраза</th>{classificationRun && <th>Ожидаемый класс</th>}
              <th>Ожидаемый объект</th><th>Модальность</th><th>Признаки</th><th>Источник</th><th>Выборка</th>
            </tr></thead>
            <tbody>{preview.items.map((sample) => <tr key={sample.sample_id}>
              <td>{sample.input}</td>
              {classificationRun && <td>{sample.expected.class_template}</td>}
              <td><span className="dataset-expected">{sample.expected.object || "—"}</span></td>
              <td>{LABELS[sample.expected.modality] || "Не задаётся"}</td>
              <td>{Object.entries(sample.expected.attributes).map(([key, value]) => `${key}: ${value}`).join(", ") || "—"}</td>
              <td>{sample.provenance.method_name || sample.provenance.method}<details><summary>Метаинформация</summary>
                <pre>{JSON.stringify({ expected: sample.expected, generation: sample.provenance }, null, 2)}</pre><code>{sample.sample_id}</code>
              </details></td>
              <td>{sample.split}</td>
            </tr>)}</tbody>
          </table></div>
          <div className="typos-heading-row"><button className="dynamic-secondary-button" disabled={page === 0} onClick={() => setPage(page-1)}>Назад</button><span>Страница {page+1} из {Math.max(1, Math.ceil(preview.total/50))} · Всего {preview.total}</span><button className="dynamic-secondary-button" disabled={(page+1)*50 >= preview.total} onClick={() => setPage(page+1)}>Далее</button></div>
        </>}
      </section>
      <section className="card dynamic-form">
        <h2>Проверка распознавания</h2>
        {!!run.comparisons?.length && <details><summary>Сохранённые сравнения</summary>{run.comparisons.map((item) => <p key={item.id}><button type="button" className="dynamic-secondary-button" disabled={!!busy} onClick={async () => { setBusy("comparison"); try { const result = await api.getDatasetComparison(runId, item.id); setComparison({ id: item.id, ...result, results: result.results.slice(0, 200) }); } catch (err) { setError(err.message); } finally { setBusy(""); } }}>{new Date(item.created_at).toLocaleString()} · Совпало {item.summary.passed} из {item.summary.total}</button></p>)}</details>}<p>Загрузите результаты своей системы для этого датасета. Отсутствующие ответы учитываются отдельно; сравниваются выбранные поля.</p>
        <button type="button" className="dynamic-secondary-button" disabled={!!busy} onClick={() => download("prediction_template.json")}>Скачать форму результатов</button>
        <label htmlFor="prediction-file">Результаты распознавания (JSON)</label><input id="prediction-file" type="file" accept=".json" onChange={async (e) => { const file = e.target.files?.[0]; if (!file) return; try { setPredictionText(await file.text()); } catch { setError("Не удалось прочитать файл результатов."); } }} />
        <label htmlFor="predictions-json">Или вставьте результаты в JSON</label><textarea id="predictions-json" className="form-input datasets-code" value={predictionText} onChange={(e) => setPredictionText(e.target.value)} placeholder={'{"predictions":[{"sample_id":"…","object":"Осина","modality":"image","attributes":{}}]}'} />
        <fieldset><legend>Поля сравнения</legend><div className="datasets-options">{[["object", "Объект"], ["modality", "Модальность"], ["attributes", "Признаки"]].map(([key, label]) => <label key={key}><input type="checkbox" checked={fields.includes(key)} onChange={() => setFields(toggle(fields, key))} /> {label}</label>)}</div></fieldset>
        <button type="button" className="btn btn--launch" disabled={!!busy || !predictionText.trim()} onClick={compare}>Сравнить с ожидаемым результатом</button>
        {comparison && <div aria-live="polite"><h3>Результат сравнения</h3><p>Совпало: {comparison.summary.passed} · Ошибок: {comparison.summary.failed} · Нет ответа: {comparison.summary.missing}</p><p>Покрытие: {(comparison.summary.coverage*100).toFixed(1)}% · Совпадений от всего датасета: {(comparison.summary.accuracy_overall*100).toFixed(1)}%</p><button className="dynamic-secondary-button" disabled={!!busy} onClick={async () => { setBusy("comparison"); try { saveBlob(await api.downloadComparison(runId, comparison.id), "comparison.json"); } catch (err) { setError(err.message); } finally { setBusy(""); } }}>Скачать полный отчёт сравнения</button><div className="typos-table-wrap"><table className="table"><thead><tr><th>Фраза</th><th>Статус</th><th>Получено</th></tr></thead><tbody>{comparison.results.map((item) => <tr key={item.sample_id}><td>{item.input}</td><td>{item.status}</td><td>{item.actual ? JSON.stringify(item.actual) : "Нет ответа"}</td></tr>)}</tbody></table></div></div>}
      </section>
    </>}
  </main>;
}
