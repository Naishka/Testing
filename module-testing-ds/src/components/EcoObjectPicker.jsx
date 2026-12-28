import React, { useState } from "react";
import { request } from "../services/dynamicTestingApi";

const dictionaryUrl = "/api/v1/ecoassistant/dictionaries";

function sampleObjects(objects, count) {
  const shuffled = [...objects];
  for (let index = 0; index < count; index += 1) {
    const other = index + Math.floor(Math.random() * (shuffled.length - index));
    [shuffled[index], shuffled[other]] = [shuffled[other], shuffled[index]];
  }
  return shuffled.slice(0, count);
}

export default function EcoObjectPicker({ onImport, disabled, idPrefix }) {
  const [objects, setObjects] = useState([]);
  const [quantity, setQuantity] = useState("1");
  const [query, setQuery] = useState("");
  const [chosen, setChosen] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loaded, setLoaded] = useState(false);

  async function load() {
    setBusy(true);
    setError("");
    try {
      const result = await request(`${dictionaryUrl}/objects`);
      if (!Array.isArray(result?.items)) {
        throw new Error("ЭкоАссистент вернул справочник в неизвестном формате.");
      }
      const validObjects = result.items
        .filter(item => typeof item?.name === "string" && item.name.trim())
        .map(item => ({
          ...item,
          name: item.name.trim(),
          object_type: typeof item.object_type === "string" ? item.object_type : "",
          synonyms: Array.isArray(item.synonyms)
            ? item.synonyms.filter(alias => typeof alias === "string" && alias.trim()).map(alias => alias.trim())
            : [],
        }));
      if (result.items.length && !validObjects.length) {
        throw new Error("В справочнике нет объектов с названием.");
      }
      setObjects(validObjects);
      setLoaded(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function importObjects(selected) {
    const used = new Set();
    const unique = selected.filter(item => {
      const key = item.name.toLocaleLowerCase();
      if (used.has(key)) return false;
      used.add(key);
      return true;
    });
    onImport(unique.map(item => ({
      name: item.name,
      aliases: item.synonyms.filter(alias => {
        const key = alias.toLocaleLowerCase();
        if (used.has(key)) return false;
        used.add(key);
        return true;
      }),
    })));
  }

  const count = Number(quantity);
  const validCount = Number.isInteger(count) && count >= 1 && count <= objects.length;
  const search = query.trim().toLocaleLowerCase();
  const matches = objects.filter(item => [item.name, ...item.synonyms]
    .some(name => name.toLocaleLowerCase().includes(search)));
  return <div>
    {!loaded && <button type="button" className="dynamic-secondary-button" disabled={disabled || busy} onClick={load}>
      {busy ? "Загрузка…" : "Загрузить объекты ЭкоАссистента"}
    </button>}
    {error && <p role="alert">{error}</p>}
    {loaded && <fieldset disabled={disabled}>
      {objects.length > 0 && <div>
        <label htmlFor={`${idPrefix}-eco-quantity`}>Количество объектов (от 1 до {objects.length})</label>
        <input id={`${idPrefix}-eco-quantity`} className="form-input" type="number" min={1}
          max={objects.length} step={1} value={quantity} onChange={event => setQuantity(event.target.value)} />
        <button type="button" className="dynamic-secondary-button" disabled={!validCount}
          onClick={() => importObjects(objects.slice(0, count))}>Добавить первые</button>
        <button type="button" className="dynamic-secondary-button" disabled={!validCount}
          onClick={() => importObjects(sampleObjects(objects, count))}>Добавить случайные</button>
      </div>}
      <label htmlFor={`${idPrefix}-eco-search`}>Поиск в справочнике ЭкоАссистента</label>
      <input id={`${idPrefix}-eco-search`} className="form-input" value={query} onChange={event => setQuery(event.target.value)} />
      <p role="status">Найдено {matches.length}, показано {Math.min(15, matches.length)}. Выбрано {chosen.length}.</p>
      {matches.slice(0, 15).map(item => <label key={item.id}>
        <input type="checkbox" checked={chosen.includes(item.id)} onChange={event => {
          setChosen(event.target.checked ? [...chosen, item.id] : chosen.filter(id => id !== item.id));
        }} /> {item.name} · {item.object_type}
      </label>)}
      <button type="button" className="dynamic-secondary-button" disabled={!chosen.length} onClick={() => {
        const selectedIds = new Set(chosen);
        importObjects(objects.filter(item => selectedIds.has(item.id)));
      }}>Импортировать выбранные объекты</button>
    </fieldset>}
  </div>;
}
