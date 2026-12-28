// src/services/dynamicTestingApi.test.js

import {
  startDynamicTest,
  getDynamicTestStatus,
  fetchDynamicTestResult,
  request,
} from "./dynamicTestingApi";

jest.mock("../config", () => ({
  DYNAMIC_API_URL: "http://localhost:5050/api/v1/pipeline_testing",
}));

test("скачивает Blob из API", async () => {
  const blob = new Blob(["dataset"]);
  global.fetch.mockResolvedValue({ ok: true, blob: async () => blob });
  expect(await request("http://test/download", {}, "blob")).toBe(blob);
  expect(global.fetch.mock.calls[0][1].headers).toEqual({
    "Content-Type": "application/json",
  });
});

test("выводит понятное сообщение валидации без повтора входных данных", async () => {
  global.fetch.mockResolvedValue(errorResponse(422, JSON.stringify({
    detail: [{ msg: "Нужно название", input: "private-input" }],
  })));
  await expect(request("http://test/start")).rejects.toThrow("Ошибка 422: Нужно название");
});

/**
 * Формирует заглушку успешного ответа сервера.
 *
 * @param {Object} body - Тело ответа.
 * @returns {Object} Объект, совместимый с ответом `fetch`.
 */
function okResponse(body) {
  return {
    ok: true,
    status: 200,
    json: async () => body,
    text: async () => JSON.stringify(body),
  };
}

/**
 * Формирует заглушку ответа сервера с ошибкой.
 *
 * @param {number} status - Код состояния HTTP.
 * @param {string} text - Текст ошибки.
 * @returns {Object} Объект, совместимый с ответом `fetch`.
 */
function errorResponse(status, text) {
  return {
    ok: false,
    status,
    json: async () => ({}),
    text: async () => text,
  };
}

beforeEach(() => {
  global.fetch = jest.fn();
});

afterEach(() => {
  jest.resetAllMocks();
});

describe("startDynamicTest", () => {
  test("отправляет параметры в формате сервиса и возвращает идентификатор сессии", async () => {
    global.fetch.mockResolvedValue(
      okResponse({ session_id: "abc-123" })
    );

    const sessionId = await startDynamicTest({
      mode: "no llm",
      assistantName: "Байкал ЭкоБот",
      endpointUrl: "http://localhost:8000/chat",
      apiToken: "  token  ",
      objects: ["Эдельвейс"],
      geoObjects: ["Култук"],
      templates: ["Где растёт <ОФФ>?"],
    });

    expect(sessionId).toBe("abc-123");

    const [url, options] =
      global.fetch.mock.calls[0];

    expect(url).toContain("/start");
    expect(options.method).toBe("POST");

    const payload = JSON.parse(options.body);

    expect(payload).toMatchObject({
      mode: "no llm",
      assistant_name: "Байкал ЭкоБот",
      endpoint_url: "http://localhost:8000/chat",
      objects: ["Эдельвейс"],
      geo_objects: ["Култук"],
      templates: ["Где растёт <ОФФ>?"],
    });

    // Токен передаётся без окружающих пробелов.
    expect(payload.api_token).toBe("token");
  });

  test("подставляет null вместо пустого токена", async () => {
    global.fetch.mockResolvedValue(
      okResponse({ session_id: "abc-123" })
    );

    await startDynamicTest({
      assistantName: "ВА",
      endpointUrl: "http://localhost:8000/chat",
      apiToken: "   ",
    });

    const payload = JSON.parse(
      global.fetch.mock.calls[0][1].body
    );

    expect(payload.api_token).toBeNull();
  });

  test("сообщает об ошибке, если сервер не вернул идентификатор сессии", async () => {
    global.fetch.mockResolvedValue(
      okResponse({})
    );

    await expect(
      startDynamicTest({
        assistantName: "ВА",
        endpointUrl: "http://localhost:8000/chat",
      })
    ).rejects.toThrow("session_id");
  });

  test("сообщает о коде ответа и тексте ошибки сервера", async () => {
    global.fetch.mockResolvedValue(
      errorResponse(422, "Поле objects обязательно")
    );

    await expect(
      startDynamicTest({
        assistantName: "ВА",
        endpointUrl: "http://localhost:8000/chat",
      })
    ).rejects.toThrow(
      "Ошибка 422: Поле objects обязательно"
    );
  });
});

describe("getDynamicTestStatus", () => {
  test("возвращает статус и прогресс выполнения", async () => {
    global.fetch.mockResolvedValue(
      okResponse({
        status: "running",
        progress: "42",
      })
    );

    const status = await getDynamicTestStatus(
      "abc-123"
    );

    expect(status).toEqual({
      status: "running",
      progress: 42,
    });

    expect(
      global.fetch.mock.calls[0][0]
    ).toContain("/status/abc-123");
  });

  test("подставляет значения по умолчанию при неполном ответе", async () => {
    global.fetch.mockResolvedValue(
      okResponse({})
    );

    const status = await getDynamicTestStatus(
      "abc-123"
    );

    expect(status).toEqual({
      status: "pending",
      progress: 0,
    });
  });
});

describe("fetchDynamicTestResult", () => {
  test("запрашивает отчёт в формате JSON", async () => {
    global.fetch.mockResolvedValue(
      okResponse({ summary: { totalTests: 1 } })
    );

    const result = await fetchDynamicTestResult(
      "abc-123"
    );

    expect(result.summary.totalTests).toBe(1);

    expect(
      global.fetch.mock.calls[0][0]
    ).toContain("/result/abc-123/json");
  });
});
