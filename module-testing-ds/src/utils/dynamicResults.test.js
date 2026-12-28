// src/utils/dynamicResults.test.js

import {
  normalizeValue,
  flattenResults,
  buildStatusStats,
  buildCategoryStats,
} from "./dynamicResults";

/**
 * Пример отчёта сервиса динамического тестирования,
 * используемый в проверках преобразования данных.
 *
 * @type {Object}
 */
const SAMPLE_RESULT = {
  summary: {
    totalTests: 2,
    passed: 1,
    failed: 1,
    successRate: 50,
  },

  results: [
    {
      objectName: "Эдельвейс",

      categories: {
        textValidation: [
          {
            metadata: {
              template: "Где растёт <ОФФ>?",
              generatedQuestion:
                "Где растёт Эдельвейс?",
              botResponse: "В горах.",
            },

            checks: {
              hasAnswer: {
                displayName: "Наличие ответа",
                status: "PASS",
                value: true,
              },

              spelling: {
                displayName: "Орфография",
                status: "FAIL",
                value: 2,
                details: { errors: ["горах"] },
              },
            },
          },
        ],

        imageValidation: [
          {
            metadata: {
              generatedQuestion:
                "Покажи фото Эдельвейса",
              botResponse: null,
            },

            checks: {
              imageAvailable: {
                status: "SKIPPED",
              },
            },
          },
        ],
      },
    },
  ],
};

describe("normalizeValue", () => {
  test("возвращает пустую строку для отсутствующего значения", () => {
    expect(normalizeValue(null)).toBe("");
    expect(normalizeValue(undefined)).toBe("");
  });

  test("преобразует логическое значение в слово", () => {
    expect(normalizeValue(true)).toBe("Да");
    expect(normalizeValue(false)).toBe("Нет");
  });

  test("форматирует объект как JSON", () => {
    expect(
      normalizeValue({ errors: ["текст"] })
    ).toContain("errors");
  });

  test("сохраняет строку без изменений", () => {
    expect(normalizeValue("ответ")).toBe("ответ");
  });
});

describe("flattenResults", () => {
  test("возвращает пустой массив для некорректного отчёта", () => {
    expect(flattenResults(null)).toEqual([]);
    expect(flattenResults({})).toEqual([]);
    expect(
      flattenResults({ results: "строка" })
    ).toEqual([]);
  });

  test("формирует по одной строке на каждую проверку", () => {
    const rows = flattenResults(SAMPLE_RESULT);

    expect(rows).toHaveLength(3);
  });

  test("переводит наименование категории", () => {
    const rows = flattenResults(SAMPLE_RESULT);

    expect(rows[0].category).toBe(
      "Текстовая проверка"
    );
  });

  test("подставляет ключ проверки вместо отсутствующего названия", () => {
    const rows = flattenResults(SAMPLE_RESULT);

    const skipped = rows.find(
      (row) => row.checkKey === "imageAvailable"
    );

    expect(skipped.checkName).toBe(
      "imageAvailable"
    );
    expect(skipped.status).toBe("SKIPPED");
  });

  test("нормализует значения проверок и ответ ассистента", () => {
    const rows = flattenResults(SAMPLE_RESULT);

    expect(rows[0].value).toBe("Да");
    expect(rows[1].details).toContain("errors");

    const imageRow = rows.find(
      (row) => row.checkKey === "imageAvailable"
    );

    expect(imageRow.botResponse).toBe("");
  });
});

describe("buildStatusStats", () => {
  test("подсчитывает только встречающиеся статусы", () => {
    const stats = buildStatusStats(
      flattenResults(SAMPLE_RESULT)
    );

    expect(stats).toEqual([
      { name: "PASS", value: 1 },
      { name: "FAIL", value: 1 },
      { name: "SKIPPED", value: 1 },
    ]);
  });

  test("учитывает нестандартный статус", () => {
    const stats = buildStatusStats([
      { status: "WARNING" },
      { status: "WARNING" },
    ]);

    expect(stats).toEqual([
      { name: "WARNING", value: 2 },
    ]);
  });

  test("пропускает строки без статуса", () => {
    expect(
      buildStatusStats([{ status: "" }])
    ).toEqual([]);
  });
});

describe("buildCategoryStats", () => {
  test("подсчитывает количество проверок по категориям", () => {
    const stats = buildCategoryStats(
      flattenResults(SAMPLE_RESULT)
    );

    expect(stats).toEqual([
      { name: "Текстовая проверка", value: 2 },
      { name: "Проверка изображений", value: 1 },
    ]);
  });
});
