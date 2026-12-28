import React from "react";

export default function ClassificationClassPicker({ classes, selected, onChange }) {
  const count = classes.reduce((sum, item) => selected.includes(item.code) ? sum + item.samples : sum, 0);
  const allSelected = selected.length === classes.length;
  return <fieldset>
    <legend>Шаблоны классификации ЭкоАссистента</legend>
    <p aria-live="polite">Выбрано классов: {selected.length}. До {count} вопросов.</p>
    <details>
      <summary>Выбрать классы</summary>
      <button type="button" className="dynamic-secondary-button"
        onClick={() => onChange(allSelected ? [] : classes.map((item) => item.code))}>
        {allSelected ? "Снять выбор со всех классов" : "Выбрать все классы"}
      </button>
      {classes.map(({ code, description }) => <div key={code}>
        <label><input type="checkbox" checked={selected.includes(code)}
          onChange={(event) => onChange(event.target.checked ? [...selected, code] : selected.filter((item) => item !== code))} />
          {" "}<strong>{code}</strong> — {description}
        </label>
      </div>)}
    </details>
  </fieldset>;
}
