// src/utils/dynamicResults.js

/**
 * Модуль содержит преобразования отчёта динамического тестирования.
 *
 * Сервис возвращает отчёт в виде дерева
 * «объект → категория → тест → проверка». Для таблицы и диаграмм
 * требуется плоский набор строк и агрегаты по нему, поэтому
 * преобразования вынесены из компонента в отдельный модуль
 * и покрыты модульными тестами.
 */

/**
 * Русские наименования категорий проверок.
 *
 * @type {Object<string, string>}
 */
export const CATEGORY_NAMES = {
  textValidation: "Текстовая проверка",
  imageValidation: "Проверка изображений",
  mapValidation: "Проверка карт",
};

/**
 * Приводит значение проверки к строке, пригодной для вывода.
 *
 * Логические значения заменяются словами «Да» и «Нет», объекты
 * и массивы форматируются как JSON, отсутствующие значения —
 * пустой строкой.
 *
 * @param {*} value - Значение произвольного типа.
 * @returns {string} Строковое представление значения.
 */
export function normalizeValue(value) {
  if (value === null || value === undefined) {
    return "";
  }

  if (typeof value === "string") {
    return value;
  }

  if (typeof value === "number") {
    return String(value);
  }

  if (typeof value === "boolean") {
    return value ? "Да" : "Нет";
  }

  if (typeof value === "object") {
    return JSON.stringify(value, null, 2);
  }

  return String(value);
}

/**
 * Преобразует отчёт тестирования в плоский массив строк таблицы.
 *
 * Одна строка соответствует одной проверке одного вопроса.
 *
 * @param {Object} [result] - Отчёт, полученный от сервиса.
 * @returns {Array<Object>} Строки таблицы проверок.
 */
export function flattenResults(result) {
  const rows = [];

  if (!Array.isArray(result?.results)) {
    return rows;
  }

  result.results.forEach((objectResult) => {
    const objectName =
      objectResult?.objectName || "Без названия";

    const categories =
      objectResult?.categories || {};

    Object.entries(categories).forEach(
      ([categoryName, tests]) => {
        if (!Array.isArray(tests)) {
          return;
        }

        tests.forEach((test, testIndex) => {
          const metadata = test?.metadata || {};
          const checks = test?.checks || {};

          Object.entries(checks).forEach(
            ([checkKey, check]) => {
              rows.push({
                objectName,

                category:
                  CATEGORY_NAMES[categoryName] ||
                  categoryName,

                testNumber: testIndex + 1,

                template: metadata.template || "",

                question:
                  metadata.generatedQuestion || "",

                botResponse: normalizeValue(
                  metadata.botResponse
                ),

                checkKey,

                checkName:
                  check?.displayName || checkKey,

                status: check?.status || "",

                value: normalizeValue(
                  check?.value
                ),

                details: normalizeValue(
                  check?.details
                ),
              });
            }
          );
        });
      }
    );
  });

  return rows;
}

/**
 * Подсчитывает количество проверок по каждому статусу.
 *
 * Базовые статусы (`PASS`, `FAIL`, `SKIPPED`, `INFO`) учитываются
 * всегда, нестандартные статусы добавляются по мере появления.
 * Статусы с нулевым количеством в результат не включаются.
 *
 * @param {Array<Object>} rows - Строки таблицы проверок.
 * @returns {Array<{name: string, value: number}>}
 *   Количество проверок по статусам.
 */
export function buildStatusStats(rows) {
  const counters = {
    PASS: 0,
    FAIL: 0,
    SKIPPED: 0,
    INFO: 0,
  };

  rows.forEach((row) => {
    if (!row.status) {
      return;
    }

    counters[row.status] =
      (counters[row.status] || 0) + 1;
  });

  return Object.entries(counters)
    .filter(([, value]) => value > 0)
    .map(([name, value]) => ({ name, value }));
}

/**
 * Подсчитывает количество проверок по категориям.
 *
 * @param {Array<Object>} rows - Строки таблицы проверок.
 * @returns {Array<{name: string, value: number}>}
 *   Количество проверок по категориям.
 */
export function buildCategoryStats(rows) {
  const counters = {};

  rows.forEach((row) => {
    if (!row.category) {
      return;
    }

    counters[row.category] =
      (counters[row.category] || 0) + 1;
  });

  return Object.entries(counters).map(
    ([name, value]) => ({ name, value })
  );
}
