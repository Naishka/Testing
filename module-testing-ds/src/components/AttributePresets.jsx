import React, { useState } from "react";
import { parseAttributeGroups } from "../services/datasetApi";
import { ATTRIBUTE_PRESETS, mergeAttributePreset, formatAttributeGroups } from "../utils/attributePresets";

export default function AttributePresets({ groupsText, setGroupsText }) {
  const [error, setError] = useState("");
  function add(preset) {
    setError("");
    try {setGroupsText(formatAttributeGroups(mergeAttributePreset(parseAttributeGroups(groupsText), preset)));}
    catch (err) {setError(err.message);}
  }
  return <fieldset><legend>Готовые группы признаков</legend>
    <p>Выберите условия, подходящие вашим объектам. Кнопки дополняют список ниже; формулировки и метки можно редактировать.</p>
    <div className="datasets-options">{ATTRIBUTE_PRESETS.map((preset) => <button key={preset.name} type="button" className="dynamic-secondary-button" onClick={() => add(preset)}>{preset.label} ({preset.values.length})</button>)}</div>
    <small>Число сочетаний растёт при добавлении групп и значений.</small>
    {error && <p className="status-error" role="alert">{error}</p>}
  </fieldset>;
}
