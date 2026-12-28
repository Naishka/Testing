import React from "react";
import { estimateDatasetSize, formatSampleCount as number } from "../utils/datasetSize";

export default function DatasetSizeNotice({ value }) {
  if (!value) return null;
  const estimate = estimateDatasetSize(value);
  if (!estimate.objects || !estimate.patterns) return null;
  return <div className="typos-note" aria-label="Расчёт размера датасета">
    <p><strong>До {number(estimate.upperBound)} примеров.</strong></p>
    <p>{number(estimate.forms)} названий с учётом синонимов × {estimate.patterns} формулировок или падежей × {estimate.attributes} сочетаний признаков × {estimate.typoVariants} вариантов (включая исходный).</p>
    <small>Фактическое число может быть меньше после исключения повторов и неоднозначностей.</small>
  </div>;
}
