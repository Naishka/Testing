import React, { useState } from "react";
import EcoObjectPicker from "./EcoObjectPicker";
import { importDatasetObjects } from "../services/datasetApi";

export default function ObjectListImport({ onImport, disabled, idPrefix = "objects" }) {
  const [file, setFile] = useState(null);
  const [table, setTable] = useState(null);
  const [column, setColumn] = useState(0);
  const [sheet, setSheet] = useState("");
  const [header, setHeader] = useState(true);
  const [aliases, setAliases] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function load(selected, selectedSheet = "") {
    setBusy(true); setError(""); setMessage(""); setTable(null);
    try {
      if (/\.(xlsx|csv)$/i.test(selected.name)) {
        const value = await importDatasetObjects(selected, {preview: true, ...(selectedSheet ? {sheet: selectedSheet} : {})});
        const recommended = value.columns.find((item) => /^(русское|русское название|название|название объекта|объект|name|object)$/i.test(item.label.trim()));
        setTable(value); setSheet(value.sheet || ""); setColumn(recommended?.index ?? 0);
      } else {
        const value = await importDatasetObjects(selected);
        onImport(value.objects); setMessage(`Импортировано объектов: ${value.objects.length}.`);
      }
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  async function apply() {
    setBusy(true); setError(""); setMessage("");
    try {
      const value = await importDatasetObjects(file, {column, header, split_aliases: aliases, ...(sheet ? {sheet} : {})});
      onImport(value.objects);
      setMessage(`Прочитано названий: ${value.source_count}. Импортировано объектов: ${value.imported_count}. Объединено повторов: ${value.duplicates_merged}.`);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <div className="object-list-import">
    <EcoObjectPicker onImport={onImport} disabled={disabled || busy} idPrefix={idPrefix} />
    <label htmlFor={`${idPrefix}-upload`}>Загрузить список из TXT, CSV, JSON или Excel</label>
    <input id={`${idPrefix}-upload`} type="file" accept=".txt,.csv,.json,.xlsx" aria-describedby={`${idPrefix}-format-help`} disabled={disabled || busy} onChange={(e) => {const selected = e.target.files?.[0]; if (selected) {setFile(selected); load(selected);} e.target.value = "";}} />
    <details className="upload-format-help" id={`${idPrefix}-format-help`}>
      <summary>Форматы файлов и примеры</summary>
      <p>Загрузите список названий объектов. Признаки и шаблоны вопросов задаются отдельно в настройках генерации.</p>
      <dl className="upload-format-help__formats">
        <div><dt>Excel (.xlsx) и CSV (.csv)</dt><dd>Одно название в ячейке, каждый объект на отдельной строке. Например, столбец «Русское»: Осина, Сосна. После выбора файла укажите столбец с названиями и отметьте, есть ли строка заголовка. Старый формат .xls не поддерживается.</dd></div>
        <div><dt>Текстовый файл (.txt)</dt><dd>Кодировка UTF-8, по одному названию на строку.</dd></div>
        <div><dt>JSON (.json)</dt><dd>Массив названий или объектов с полями <code>name</code> и <code>aliases</code>. Синонимы указываются списком в <code>aliases</code>.</dd></div>
      </dl>
      <details><summary>Примеры содержимого TXT и JSON</summary>
        <p>TXT:</p><pre><code>{"Осина\nСосна обыкновенная\nЛиственница сибирская"}</code></pre>
        <p>JSON с синонимом:</p><pre><code>{JSON.stringify([{name:"Осина",aliases:["Тополь дрожащий"]},{name:"Сосна обыкновенная",aliases:[]}],null,2)}</code></pre>
      </details>
      <p className="upload-format-help__limits">Для CSV используйте UTF-8; разделитель — запятая, точка с запятой или табуляция. Загрузка заменяет текущий список объектов.</p>
    </details>

    {table && <fieldset disabled={disabled || busy}><legend>Параметры импорта {file.name}</legend>
      {!!table.sheets?.length && <label>Лист Excel<select className="form-select" value={sheet} onChange={(e) => load(file, e.target.value)}>{table.sheets.map((name) => <option key={name}>{name}</option>)}</select></label>}
      <label>Столбец с названиями<select className="form-select" value={column} onChange={(e) => setColumn(Number(e.target.value))}>{table.columns.map((item) => <option key={item.index} value={item.index}>{item.index + 1}. {item.label}</option>)}</select></label>
      <label><input type="checkbox" checked={header} onChange={(e) => setHeader(e.target.checked)} /> Первая строка — заголовок</label>
      <label><input type="checkbox" checked={aliases} onChange={(e) => setAliases(e.target.checked)} /> Разобрать синонимы, перечисленные через запятую или в скобках</label>
      <div className="typos-table-wrap"><table className="table"><caption>Первые строки файла · всего {table.rows}</caption><tbody>{table.preview.map((row, i) => <tr key={i}>{row.map((value, j) => <td key={j} className={j === column ? "dataset-expected" : undefined}>{value}</td>)}</tr>)}</tbody></table></div>
      <button type="button" className="dynamic-secondary-button" onClick={apply}>Импортировать выбранный столбец</button>
    </fieldset>}
    {busy && <p role="status">Чтение файла…</p>}{message && <p role="status">{message}</p>}{error && <p className="status-error" role="alert">{error}</p>}
  </div>;
}
