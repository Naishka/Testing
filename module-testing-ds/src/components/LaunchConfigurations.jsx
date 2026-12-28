import React, { useState } from "react";
import { request } from "../services/dynamicTestingApi";
import "./LaunchConfigurations.css";

export default function LaunchConfigurations({ kind, build, restore, disabled }) {
  const base = `/api/v1/${kind}`;
  const url = base + "/configurations";
  const [list, setList] = useState([]);
  const [current, setCurrent] = useState(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const endpoint = current && `${window.location.origin}${base}/start/${current.id}`;

  async function perform(action) {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      await action();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function select(id) {
    perform(async () => {
      const row = id ? await request(url + "/" + id) : null;
      if (row) restore(row.parameters);
      setName(row?.name || "");
      setCurrent(row);
    });
  }

  function save(update) {
    perform(async () => {
      const parameters = build();
      const saved = await request(update ? url + "/" + current.id : url, {
        method: update ? "PUT" : "POST",
        body: JSON.stringify({ name: name.trim(), parameters, revision: update ? current.revision : undefined }),
      });
      setCurrent(saved);
      setName(saved.name);
      setList(rows => [...rows.filter(row => row.id !== saved.id), saved].sort((a, b) => a.id - b.id));
      setMessage("Сохранено. По этому адресу запускается последняя сохранённая версия.");
    });
  }

  return <details className="launch-configs" onToggle={e => {
    if (e.currentTarget.open) perform(async () => setList(await request(url)));
  }}>
    <summary>Конфигурации запуска</summary>
    <fieldset disabled={disabled || busy}>
      <label>Сохранённая конфигурация
        <select className="form-select" value={current?.id || ""} onChange={e => select(e.target.value)}>
          <option value="">Новая из текущих параметров</option>
          {list.map(row => <option key={row.id} value={row.id}>#{row.id} · {row.name}</option>)}
        </select>
      </label>
      <label>Название конфигурации
        <input className="form-input" maxLength={100} value={name} onChange={e => setName(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter") e.preventDefault(); }} />
      </label>
      <div className="launch-actions">
        {current && <button type="button" className="dynamic-secondary-button" disabled={!name.trim()}
          onClick={() => save(true)}>Сохранить изменения</button>}
        <button type="button" className="dynamic-secondary-button" disabled={!name.trim()}
          onClick={() => save(false)}>Сохранить как новую</button>
      </div>
      {current && <div className="launch-actions">
        <code>POST {endpoint}</code>
        <button type="button" className="dynamic-secondary-button" onClick={() => perform(async () => {
          await navigator.clipboard.writeText(endpoint);
          setMessage("Адрес скопирован. Отправьте POST без тела запроса.");
        })}>Скопировать адрес</button>
      </div>}
      {kind === "testing" && <small>Конфигурация общая. Для сохранения очистите поле токена.</small>}
      {busy && <small>Загрузка…</small>}
      {message && <small role="status">{message}</small>}
      {error && <div className="status-error" role="alert">{error}</div>}
    </fieldset>
  </details>;
}
