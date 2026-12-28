// Верхняя оценка той же декартовой комбинации, что DatasetRequest.upper_bound.
// Это не генерация: повторяющиеся и неоднозначные фразы затем исключает сервер.
export function estimateDatasetSize(value) {
  const objects = value.objects || [];
  const forms = objects.reduce((sum, object) => sum + 1 + (value.use_aliases ? (object.aliases || []).length : 0), 0);
  let patterns;
  if (value.mode === "objects") {
    patterns = (value.object_cases || ["nomn"]).length;
  } else if (value.use_actions) {
    patterns = (value.actions || []).filter((action) => value.modalities.includes(action.modality))
      .reduce((sum, action) => sum + action.forms.length * (1 + Number(!!value.word_order)), 0);
  } else {
    patterns = (value.templates || []).filter((template) => value.modalities.includes(template.modality))
      .reduce((sum, template) => sum + 1 + Number(!!(value.word_order && template.alternate)), 0);
  }
  const attributes = value.include_attributes ? (value.attribute_groups || []).reduce((product, group) => product * (1 + group.values.length), 1) : 1;
  const typoVariants = 1 + (value.typos_enabled ? value.typos_per_phrase : 0);
  return {objects: objects.length, forms, patterns, attributes, typoVariants,
    upperBound: forms * patterns * attributes * typoVariants};
}

export const formatSampleCount = (value) => String(value).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
