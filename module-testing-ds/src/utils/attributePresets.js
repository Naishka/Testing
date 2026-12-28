const values = (pairs) => pairs.map(([text, value]) => ({text, value}));

export const ATTRIBUTE_PRESETS = [
  {name: "сезон", label: "Сезон", values: values([["весной", "весна"], ["летом", "лето"], ["осенью", "осень"], ["зимой", "зима"]])},
  {name: "место", label: "Место", values: values([["в лесу", "лес"], ["на лугу", "луг"], ["в горах", "горы"], ["на берегу воды", "берег водоёма"], ["на болоте", "болото"], ["в степи", "степь"]])},
  {name: "регион", label: "Регион", values: values([["в Иркутской области", "Иркутская область"], ["в Республике Бурятия", "Республика Бурятия"], ["в Забайкальском крае", "Забайкальский край"]])},
  {name: "стадия", label: "Стадия развития", values: values([["во время цветения", "цветение"], ["при плодоношении", "плодоношение"], ["в период покоя", "покой"]])},
  {name: "освещение", label: "Освещение", values: values([["на солнце", "солнце"], ["в тени", "тень"], ["в полутени", "полутень"]])},
  {name: "погода", label: "Погода", values: values([["в дождь", "дождь"], ["в сухую погоду", "сухая погода"], ["после снегопада", "снегопад"]])},
  {name: "часть", label: "Часть растения", values: values([["с листьями", "листья"], ["с цветками", "цветки"], ["с плодами", "плоды"]])},
  {name: "время суток", label: "Время суток", values: values([["утром", "утро"], ["днём", "день"], ["вечером", "вечер"], ["ночью", "ночь"]])},
];

const identity = (text) => text.toLowerCase().replace(/ё/g, "е").trim().replace(/\s+/g, " ");
const surface = (value) => typeof value === "string" ? value : value.text;

export function mergeAttributePreset(groups, preset) {
  const index = groups.findIndex((group) => identity(group.name) === identity(preset.name));
  if (index < 0) {
    return [...groups, {name: preset.name, values: preset.values}];
  }
  const existing = groups[index];
  const known = new Set(existing.values.map((value) => identity(surface(value))));
  const additions = preset.values.filter((value) => !known.has(identity(value.text)));
  return groups.map((group, i) => i === index ? {...existing, values: [...existing.values, ...additions]} : group);
}

export const formatAttributeGroups = (groups) => groups.map((group) => `${group.name}: ${group.values.map((value) => typeof value === "string" ? value : `${value.text} => ${value.value}`).join(" | ")}`).join("\n");
