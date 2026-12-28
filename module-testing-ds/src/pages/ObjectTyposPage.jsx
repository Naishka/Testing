import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  downloadTypoFile, getTypoResult, getTypoStatus,
  listTypoSessions, parseObjectNames, startTypos,
  convertObjectTypos,
} from "../services/objectTyposApi";
import "../styles/object-typos.css";

const STATUS = { pending: "Ожидание", running: "Выполняется", completed: "Завершено", failed: "Ошибка" };
const OPERATIONS = {
  delete_letter: "Пропуск буквы", transpose_letters: "Перестановка букв",
  repeat_letter: "Повтор буквы", keyboard_substitution: "Соседняя клавиша",
  phonetic_substitution: "Фонетическая замена", insert_letter: "Лишняя буква",
  remove_space: "Пропуск пробела",
};

export default function ObjectTyposPage() {
  const [params, setParams] = useSearchParams();
  const sessionId = params.get("session") || "";
  const [text, setText] = useState("");
  const [job, setJob] = useState(null);
  const [result, setResult] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [error, setError] = useState("");
  const [pollError, setPollError] = useState("");
  const [historyError, setHistoryError] = useState("");
  const [starting, setStarting] = useState(false);
  const [reading, setReading] = useState(false);
  const [downloading, setDownloading] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(0);
  const [conversionFile, setConversionFile] = useState(null);
  const [converting, setConverting] = useState(false);
  const busy = starting || reading || (sessionId && (!job || ["pending", "running"].includes(job.status)));

  useEffect(() => {
    let active = true;
    listTypoSessions().then((data) => {
      if (active) { setSessions(data); setHistoryError(""); }
    }).catch(() => { if (active) setHistoryError("Не удалось загрузить историю. Проверьте подключение к API."); });
    return () => { active = false; };
  }, [refresh, job?.status]);

  useEffect(() => {
    setJob(null); setResult(null); setPollError(""); setFilter(""); setPage(0);
    if (!sessionId) return undefined;
    const controller = new AbortController();
    let timer;
    async function poll() {
      try {
        const next = await getTypoStatus(sessionId, controller.signal);
        if (controller.signal.aborted) return;
        setJob(next); setPollError("");
        if (next.status === "completed") {
          const data = await getTypoResult(sessionId, controller.signal);
          if (!controller.signal.aborted) setResult(data);
        } else if (next.status !== "failed") {
          timer = setTimeout(poll, 1500);
        }
      } catch (err) {
        if (!controller.signal.aborted) setPollError(err.message || "Не удалось получить состояние задачи.");
      }
    }
    poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [sessionId, refresh]);

  async function submit(event) {
    event.preventDefault(); setError("");
    try {
      const objects = parseObjectNames(text);
      setStarting(true);
      const next = await startTypos(objects);
      setParams({ session: next.session_id });
      setRefresh((value) => value + 1);
    } catch (err) { setError(err.message); }
    finally { setStarting(false); }
  }

  async function upload(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setError(""); setReading(true);
    try {
      if (file.size > 1024 * 1024) throw new Error("JSON-файл должен быть не больше 1 МБ.");
      const names = parseObjectNames(await file.text(), true);
      setText(names.join("\n"));
    } catch (err) { setError(err.message); }
    finally { setReading(false); }
  }

  async function download(filename) {
    setError(""); setDownloading(filename);
    try {
      const blob = await downloadTypoFile(sessionId, filename);
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url; link.download = filename; document.body.appendChild(link);
      link.click(); link.remove();
      setTimeout(() => window.URL.revokeObjectURL(url), 1000);
    } catch (err) { setError(err.message); }
    finally { setDownloading(""); }
  }

  async function convertFile() {
    if (!conversionFile) return;
    setError(""); setConverting(true);
    try {
      if (conversionFile.size > 10 * 1024 * 1024) throw new Error("Файл должен быть не больше 10 МБ.");
      const blob = await convertObjectTypos(conversionFile);
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url; link.download = "cross_encoder_pairs.jsonl";
      document.body.appendChild(link); link.click(); link.remove();
      setTimeout(() => window.URL.revokeObjectURL(url), 1000);
    } catch (err) { setError(err.message); }
    finally { setConverting(false); }
  }

  const report = result?.report;
  const objectRows = Object.entries(report?.per_object || {}).filter(([name]) => name.toLowerCase().includes(filter.toLowerCase()));

  return (
    <main className="typos-page">
      <header className="page-heading">
        <h1>Генератор опечаток</h1>
        <p>Подготовьте варианты названий объектов, чтобы проверить, как ассистент распознаёт опечатки.</p>
      </header>
      {error && <div className="status-error" role="alert">{error}</div>}
      <section className="card">
        <h2>Новая генерация</h2>
        <form className="dynamic-form" onSubmit={submit}>
          <div className="form-group">
            <label htmlFor="typo-objects">Названия объектов</label>
            <textarea id="typo-objects" className="form-textarea" rows={7} value={text}
              maxLength={500000} disabled={busy} onChange={(event) => setText(event.target.value)}
              placeholder={"Осина\nСосна сибирская\nБерёза повислая, Берёза бородавчатая"}
              aria-describedby="typo-help" />
            <small id="typo-help">По одному объекту на строку или JSON. Запятые и скобки обозначают явные синонимы.
              До 1500 названий, до 160 символов и 12 слов в каждом.</small>
          </div>
          <div className="typos-form-row">
            <div className="form-group">
              <label htmlFor="typo-file">Загрузить JSON</label>
              <input id="typo-file" className="form-input" type="file" accept=".json,application/json"
                disabled={busy} onChange={upload} />
              <small>Массив строк или словарь с названиями в ключах, до 1 МБ. Загрузка заменяет список.</small>
            </div>
          </div>
          <div className="example-box">Количество вариантов выбирается автоматически: 8–24 для одного слова и 80–400 для фразы.
            До двух ошибок; правильные названия и неоднозначные варианты исключаются.</div>
          <button className="btn btn--launch" type="submit" disabled={busy}>
            {starting ? "Запуск…" : reading ? "Чтение файла…" : "Сгенерировать датасет"}
          </button>
        </form>
      </section>

      <section className="card" aria-label="Конвертер для кросс-энкодера">
        <h2>Конвертер для кросс-энкодера</h2>
        <p>Загрузите готовый object_typos.json. Конвертер создаёт пары «опечатка — правильное название» без повторной генерации опечаток.</p>
        <label htmlFor="converter-file">Файл object_typos.json для конвертации</label>
        <input id="converter-file" className="form-input" type="file" accept=".json,application/json" disabled={converting} onChange={(e) => setConversionFile(e.target.files?.[0] || null)} />
        <small>До 10 МБ. Формат: {`{"Осина": ["Асина", "Оисна"]}`}. Повторяющиеся опечатки после нормализации вызывают ошибку.</small>
        <button className="dynamic-secondary-button" type="button" disabled={!conversionFile || converting} onClick={convertFile}>{converting ? "Преобразование…" : "Преобразовать и скачать JSONL"}</button>
        <p>В каждой строке: <code>typo</code> и <code>correct_name</code>. Правильное название берётся из ключа исходного JSON. Это пары для дальнейшей обработки, обучение модели здесь не запускается.</p>
      </section>

      <section className="card" aria-label="Задачи генерации">
        <div className="typos-heading-row"><h2>Задачи генерации</h2>
          <button className="dynamic-secondary-button" onClick={() => setRefresh((value) => value + 1)}>Обновить</button>
        </div>
        {historyError && <p role="alert">{historyError}</p>}
        <div className="form-group">
          <label htmlFor="typo-session">Последние 20 задач</label>
          <select id="typo-session" className="form-select" value={sessionId}
            onChange={(event) => setParams(event.target.value ? { session: event.target.value } : {})}>
            <option value="">Выберите задачу</option>
            {sessionId && !sessions.some((item) => item.session_id === sessionId) && <option value={sessionId}>{sessionId}</option>}
            {sessions.map((item) => <option key={item.session_id} value={item.session_id}>
              {new Date(item.created_at).toLocaleString()} · {item.source_count} названий · {STATUS[item.status]} · {item.session_id.slice(0, 8)}
            </option>)}
          </select>
        </div>
        {sessionId && <div className="typos-status" aria-live="polite">
          <p>Задача: <code>{sessionId}</code></p>
          {job ? <>
            <p><strong>{STATUS[job.status]}</strong> · {job.stage} · {job.progress}%</p>
            <progress value={job.progress} max="100" aria-label="Прогресс генерации" />
            <small>Исходных названий: {job.source_count}. Ссылка на эту страницу сохраняет выбранную задачу.</small>
            {job.error && <div className="status-error" role="alert">{job.error}</div>}
          </> : <p>Получение состояния…</p>}
          {pollError && <div className="status-error" role="alert">{pollError}
            <p>Нажмите «Обновить», чтобы повторить запрос. Задача на сервере продолжает выполняться.</p>
          </div>}
        </div>}
      </section>

      {report && <section className="card" aria-label="Результаты генерации">
        <h2>Результаты генерации</h2>
        <div className="typos-stats">
          {[["Исходных названий", report.source_names], ["Классов", report.classes],
            ["Форм названий", report.forms_count], ["Опечаток", report.variants]].map(([label, value]) =>
            <div key={label}><strong>{Number(value).toLocaleString()}</strong><span>{label}</span></div>)}
        </div>
        <p>Объединено исходных меток: {report.merged_source_labels}. Исключено правильных форм: {report.rejected_correct_forms}.
          Неоднозначных вариантов удалено: {report.ambiguous_variants_removed}.</p>
        {!!Object.keys(report.shortfalls || {}).length && <div className="alert alert-warning" role="status">
          У {Object.keys(report.shortfalls).length} форм квота недостижима без усиления ошибок. Фактические количества показаны ниже.
        </div>}
        <div className="typos-downloads">
          {result.files.map((filename) => <button key={filename} className="dynamic-secondary-button"
            disabled={!!downloading} onClick={() => download(filename)}>
            {downloading === filename ? "Скачивание…" : filename === "dataset.zip" ? "Скачать всё (ZIP)" : filename === "cross_encoder_pairs.jsonl" ? "Пары для кросс-энкодера (JSONL)" : filename}
          </button>)}
        </div>
        <p>Файл cross_encoder_pairs.jsonl создан конвертером из object_typos.json и также включён в ZIP.</p>
        <p className="typos-note">Синтетические эвристики: распределение не отражает измеренную частоту реальных ошибок и не доказывает точность классификатора.</p>
        <h3>Количество вариантов по названиям</h3>
        <label htmlFor="typo-filter">Найти название</label>
        <input id="typo-filter" className="form-input" value={filter}
          onChange={(event) => { setFilter(event.target.value); setPage(0); }} />
        <div className="typos-table-wrap"><table className="table table-striped">
          <thead><tr><th>Название</th><th>Квота</th><th>Создано</th><th>1 ошибка</th><th>2 ошибки</th></tr></thead>
          <tbody>{objectRows.slice(page * 25, page * 25 + 25).map(([name, row]) => <tr key={name}>
            <td>{name}</td><td>{row.requested}</td><td>{row.actual}</td><td>{row.one_error}</td><td>{row.two_errors}</td>
          </tr>)}</tbody>
        </table></div>
        {!objectRows.length && <p>Нет совпадений.</p>}
        <div className="typos-heading-row">
          <button className="dynamic-secondary-button" disabled={page === 0} onClick={() => setPage(page - 1)}>Назад</button>
          <span>Страница {page + 1} из {Math.max(1, Math.ceil(objectRows.length / 25))}</span>
          <button className="dynamic-secondary-button" disabled={(page + 1) * 25 >= objectRows.length} onClick={() => setPage(page + 1)}>Далее</button>
        </div>
        <details><summary>Распределение ошибок и исправления исходных названий</summary>
          <ul>{Object.entries(report.counts_by_error_type || {}).map(([name, count]) => <li key={name}>{OPERATIONS[name] || name}: {count}</li>)}</ul>
          <p>Исправлено смешений латиницы и кириллицы: {report.source_homoglyph_repairs?.length || 0}.</p>
          {report.source_homoglyph_repairs?.map((item, index) => <p key={index}>{item.original} → {item.normalized}</p>)}
        </details>
        <h3>Примеры обучающих пар</h3>
        <p>Первые {result.preview.length} пар из {report.variants}. Полный набор — в training_pairs.json.</p>
        <div className="typos-table-wrap typos-preview"><table className="table table-striped">
          <thead><tr><th>Опечатка</th><th>Целевая метка</th><th>Исходная форма</th><th>Ошибки</th></tr></thead>
          <tbody>{result.preview.map((pair, index) => <tr key={index}>
            <td>{pair.input}</td><td>{pair.target}</td><td>{pair.source_form}</td>
            <td>{pair.error_types.map((name) => OPERATIONS[name] || name).join(", ")}</td>
          </tr>)}</tbody>
        </table></div>
      </section>}
    </main>
  );
}
