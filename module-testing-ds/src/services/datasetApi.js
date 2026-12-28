import { BASE_URL, request } from "./dynamicTestingApi";

const URL = `${BASE_URL.replace(/\/$/, "")}/datasets`;
const id = encodeURIComponent;
export const getDatasetCatalog = () => request(`${URL}/catalog`);
export const startDataset = (value) => request(`${URL}/start`, { method: "POST", body: JSON.stringify(value) });
export const cancelDataset = (runId) => request(`${URL}/runs/${id(runId)}/cancel`, { method: "POST" });
export const listDatasets = () => request(`${URL}/runs`);
export const getDataset = (runId, signal) => request(`${URL}/runs/${id(runId)}`, { signal });
export const getDatasetSamples = (runId, page = 0, modality = "", signal) => request(
  `${URL}/runs/${id(runId)}/samples?offset=${page * 50}&limit=50${modality ? `&modality=${id(modality)}` : ""}`, { signal }
);
export const downloadDataset = (runId, filename) => request(`${URL}/runs/${id(runId)}/download/${id(filename)}`, {}, "blob");
export const datasetUimDownloadUrl = (runId) => `${URL}/runs/${id(runId)}/uim/download`;
export const importDatasetObjects = (file, options = {}) => request(`${URL}/import?${new URLSearchParams({filename: file.name, ...options})}`, {
  method: "POST", body: file, headers: { "Content-Type": "application/octet-stream" },
});
export const compareDataset = (runId, value) => request(`${URL}/runs/${id(runId)}/compare`, { method: "POST", body: JSON.stringify(value) });
export const getDatasetComparison = (runId, comparisonId) => request(`${URL}/runs/${id(runId)}/comparisons/${id(comparisonId)}`);
export const downloadComparison = (runId, comparisonId) => request(`${URL}/runs/${id(runId)}/comparisons/${id(comparisonId)}`, {}, "blob");

export function parseDatasetObjects(text) {
  const rows = text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  if (!rows.length) throw new Error("Укажите хотя бы один объект.");
  return rows.map((line) => {
    const [name, ...aliases] = line.split("|").map((word) => word.trim());
    if (!name || aliases.some((word) => !word)) throw new Error("У каждого объекта должно быть название; синонимы разделяются символом |.");
    return { name, aliases };
  });
}

export function parseAttributeGroups(text) {
  return text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean).map((line) => {
    const position = line.indexOf(":");
    if (position <= 0) throw new Error("Группа признаков: название: значение | значение.");
    const name = line.slice(0, position).trim();
    const values = line.slice(position+1).split("|").map((item) => item.trim());
    if (values.some((value) => !value)) throw new Error("Значения признаков не должны быть пустыми.");
    return { name, values: values.map((item) => {
      const parts = item.split("=>").map((part) => part.trim());
      if (parts.length > 2 || parts.some((part) => !part)) throw new Error("Признак: форма => метка. Например, зимой => зима.");
      return parts.length === 2 ? { text: parts[0], value: parts[1] } : item;
    }) };
  });
}
