import React, { useEffect, useState } from "react";
import { getGenerationSettings, getLocalModels, saveGenerationSettings } from "../services/generationSettingsApi";
import "../styles/object-typos.css";

export default function GenerationSettingsPage() {
  const [config, setConfig] = useState(null);
  const [saved, setSaved] = useState(null);
  const [models, setModels] = useState([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getGenerationSettings().then((value) => { setConfig(value); setSaved(value); }).catch((err) => setError(err.message));
  }, []);

  const change = (key, value) => { setConfig((previous) => ({ ...previous, [key]: value })); setMessage(""); };

  async function check() {
    setBusy(true); setError(""); setMessage("");
    try {
      const data = await getLocalModels(config.question_method, config.server_url);
      setModels(data.models);
      setMessage(data.models.length ? `Сервер доступен. Найдено моделей: ${data.models.length}.` : "Сервер доступен, но моделей нет.");
    } catch (err) { setModels([]); setError(err.message); }
    finally { setBusy(false); }
  }

  async function submit(event) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      const value = await saveGenerationSettings(config);
      setSaved(value); setConfig(value); setMessage("Настройки сохранены. Следующая сессия использует их без перезапуска сервера.");
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return <main className="typos-page">
    <header className="page-heading">
      <h1>Настройки генерации</h1>
      <p>Настройки применяются к новым сессиям динамического тестирования.</p>
    </header>
    {error && <div className="status-error" role="alert">{error}</div>}
    {message && <div className="alert alert-success" role="status">{message}</div>}
    {!config ? <p>Загрузка настроек…</p> : <form onSubmit={submit}>
      <section className="card dynamic-form">
        <h2>Генерация вопросов</h2>
        <div className="form-group"><label htmlFor="question-method">Способ генерации</label>
          <select id="question-method" className="form-select" value={config.question_method}
            onChange={(event) => { change("question_method", event.target.value); setModels([]); }}>
            <option value="existing">Составной генератор с GigaChat</option>
            <option value="gigachat">GigaChat</option>
            <option value="openai_compatible">Другой локальный OpenAI-совместимый сервер</option>
          </select></div>
        {config.question_method !== "existing" && <>
          {config.question_method === "openai_compatible" && <div className="form-group"><label htmlFor="server-url">Адрес сервера</label>
            <input id="server-url" className="form-input" type="url" value={config.server_url}
              onChange={(event) => change("server_url", event.target.value)} required />
            <small>HTTP localhost или адрес частной сети, без пути.</small></div>}
          {config.question_method === "gigachat" && <p>GigaChat используется для вопросов и проверок текста и изображений. Ключ хранится на сервере.</p>}
          <div className="form-group"><label htmlFor="model-select">Модель</label>
            <select id="model-select" className="form-select" value={config.model} onChange={(event) => change("model", event.target.value)} required>
              <option value="">Выберите модель</option>
              {config.model && !models.includes(config.model) && <option value={config.model}>{config.model} (сохранена)</option>}
              {models.map((model) => <option key={model} value={model}>{model}</option>)}
            </select></div>
          <button className="dynamic-secondary-button" type="button" disabled={busy} onClick={check}>Проверить подключение и загрузить модели</button>
          <small>Для выбранной модели запускайте динамическое тестирование в режиме LLM. Недоступная модель вызовет ошибку запуска.</small>
        </>}
      </section>
      <section className="card dynamic-form">
        <h2>Генерация опечаток</h2>
        <label><input type="checkbox" checked={config.typos_enabled} onChange={(event) => change("typos_enabled", event.target.checked)} /> Включить генерацию опечаток</label>
        <div className="form-group"><label htmlFor="typo-method">Алгоритм</label>
          <select id="typo-method" className="form-select" value={config.typo_method}
            disabled={!config.typos_enabled} onChange={(event) => change("typo_method", event.target.value)}>
            <option value="adaptive">Адаптивные буквенные ошибки</option>
            <option value="transpose">Существующая перестановка букв</option>
          </select></div>
        <div className="typos-form-row">
          <div className="form-group"><label htmlFor="typo-probability">Вероятность опечатки (0–1)</label>
            <input id="typo-probability" className="form-input" type="number" min="0" max="1" step="0.05"
              disabled={!config.typos_enabled} value={config.typo_probability}
              onChange={(event) => change("typo_probability", Number(event.target.value))} /></div>
          <div className="form-group"><label htmlFor="typo-count">Максимум ошибок на вопрос</label>
            <select id="typo-count" className="form-select" value={config.typo_count}
              disabled={!config.typos_enabled} onChange={(event) => change("typo_count", Number(event.target.value))}>
              <option value="1">1</option><option value="2">2</option>
            </select></div>
        </div>
        <small>Названия объектов и геообъектов защищены от искусственных ошибок. Нейросетевого алгоритма опечаток в текущем проекте нет.</small>
      </section>
      <section className="card"><h2>Текущая конфигурация</h2>
        <p>Вопросы: <strong>{saved?.question_method}</strong>{saved?.model && saved.question_method !== "existing" ? ` · ${saved.model}` : ""}</p>
        <p>Опечатки: <strong>{saved?.typos_enabled ? `${saved.typo_method}, вероятность ${saved.typo_probability}, максимум ${saved.typo_count}` : "выключены"}</strong></p>
        <button type="submit" className="btn btn--launch" disabled={busy}>{busy ? "Сохранение…" : "Сохранить настройки"}</button>
      </section>
    </form>}
  </main>;
}
