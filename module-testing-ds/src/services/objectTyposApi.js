import { BASE_URL, request } from "./dynamicTestingApi";

const URL = `${BASE_URL.replace(/\/$/, "")}/object_typos`;
const idPath = (id) => encodeURIComponent(id);

// Тот же адрес сервера, Bearer-токен и обработчик HTTP, что у тестирования.
export const startTypos = (objects, seed) => request(`${URL}/start`, {
  method: "POST", body: JSON.stringify({ objects, seed }),
});
export const listTypoSessions = () => request(`${URL}/sessions`);
export const getTypoStatus = (id, signal) => request(`${URL}/status/${idPath(id)}`, { signal });
export const getTypoResult = (id, signal) => request(`${URL}/result/${idPath(id)}`, { signal });
export const downloadTypoFile = (id, filename) => request(
  `${URL}/download/${idPath(id)}/${encodeURIComponent(filename)}`, {}, "blob"
);

export function parseObjectNames(text, jsonOnly = false) {
  const value = text.replace(/^\uFEFF/, "").trim();
  let names;
  if (jsonOnly || value.startsWith("[") || value.startsWith("{")) {
    let parsed;
    try { parsed = JSON.parse(value); }
    catch { throw new Error("Некорректный JSON. Нужен массив строк или объект, ключи которого — названия."); }
    names = Array.isArray(parsed) ? parsed
      : parsed && typeof parsed === "object" ? Object.keys(parsed) : null;
  } else {
    // Запятые сохраняются: в алгоритме они разделяют синонимы одного класса.
    names = value.split(/\r?\n/).map((name) => name.trim()).filter(Boolean);
  }
  if (!Array.isArray(names) || names.some((name) => typeof name !== "string")) {
    throw new Error("Названия должны быть строками.");
  }
  if (!names.length || names.length > 1500) throw new Error("Укажите от 1 до 1500 названий.");
  if (names.some((name) => !name.trim() || name.length > 160 || !/[а-яёa-z]/i.test(name) || [...name].some((char) => char.charCodeAt(0) < 32))) {
    throw new Error("Каждое название должно содержать буквы, не более 160 символов и не содержать переводов строк.");
  }
  return names.map((name) => name.trim());
}

export const convertObjectTypos = (file) => request(`${URL}/convert`, {
  method: "POST", body: file, headers: { "Content-Type": "application/octet-stream" },
}, "blob");
