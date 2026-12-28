// src/services/dynamicTestingApi.js

import { DYNAMIC_API_URL } from "../config";

/**
 * Модуль содержит запросы к API динамического тестирования.
 *
 * Сценарий работы сервиса состоит из трёх шагов:
 *   1) `POST /start` — запуск сессии, сервер возвращает `session_id`;
 *   2) `GET /status/{session_id}` — опрос состояния и прогресса;
 *   3) `GET /result/{session_id}/json` — получение отчёта.
 */

/**
 * Базовый адрес API динамического тестирования.
 *
 * @type {string}
 */
export const BASE_URL = DYNAMIC_API_URL;

/**
 * Выполняет HTTP-запрос к сервису тестирования.
 *
 * @param {string} url - Полный адрес запроса.
 * @param {Object} [options] - Параметры запроса для `fetch`.
 * @returns {Promise<Object>} Тело ответа сервера.
 * @throws {Error} Если сервер вернул код, отличный от 2xx.
 */
export async function request(url, options = {}, responseType = "json") {
  const response = await fetch(url, {
    ...options,

    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
  });

  if (!response.ok) {
    let errorText = await response.text();
    try {
      const { detail } = JSON.parse(errorText);
      if (typeof detail === "string") errorText = detail;
      else if (Array.isArray(detail)) errorText = detail.slice(0, 5).map((item) => item.msg).join("; ");
    } catch {
      // Прокси и старые версии API могут возвращать обычный текст.
    }

    const error = new Error(`Ошибка ${response.status}: ${errorText}`);
    error.status = response.status;
    throw error;
  }

  if (response.status === 204) return null;
  return responseType === "blob" ? await response.blob() : await response.json();
}

/**
 * Запускает сессию динамического тестирования.
 *
 * @param {Object} params - Параметры запуска.
 * @param {string} [params.mode="llm"] - Режим тестирования
 *   (`llm` — все проверки, `no llm` — проверки без обращения к LLM).
 * @param {string} params.assistantName - Название ассистента.
 * @param {string} params.endpointUrl - Адрес тестируемого ассистента.
 * @param {string} [params.apiToken] - Токен тестируемого ассистента.
 * @param {Array<string>} [params.objects] - Объекты тестирования.
 * @param {Array<string>} [params.geoObjects] - Географические объекты.
 * @param {Array<string>} [params.templates] - Шаблоны вопросов.
 * @param {string} [params.baseUrl] - Базовый адрес сервиса.
 * @returns {Promise<string>} Идентификатор созданной сессии.
 * @throws {Error} Если сервер не вернул идентификатор сессии.
 */
export async function startDynamicTest({ baseUrl = BASE_URL, attemptId, ...params }) {
  const payload = testingPayload(params);
  const data = await request(
    `${baseUrl}/start`,
    {
      method: "POST",
      headers: attemptId ? { "X-Launch-Attempt": attemptId } : {},
      body: JSON.stringify(payload),
    }
  );

  if (!data?.session_id) {
    throw new Error("Сервер не вернул session_id");
  }
  return data.session_id;
}

export function testingPayload({
  mode = "llm",

  assistantName,

  endpointUrl,
  apiToken,

  objects = [],
  geoObjects = [],
  templates = [],

  validationCategories,
  selectedChecks,
  reviewedQuestions,
  questionPreparation,
}) {
  const payload = {
    assistant_name: assistantName || "",

    endpoint_url: endpointUrl || "",

    api_token: apiToken?.trim() || null,

    mode,

    objects,

    geo_objects: geoObjects,

    templates,
  };

  if (validationCategories) payload.validation_categories = validationCategories;
  if (selectedChecks) payload.selected_checks = selectedChecks;
  if (reviewedQuestions) payload.reviewed_questions = reviewedQuestions;
  if (questionPreparation) payload.question_preparation = questionPreparation;

  return payload;
}

export const fetchLaunchAttempt = (id) => request(`${BASE_URL}/attempts/${encodeURIComponent(id)}`);

export const fetchDynamicSessions = (signal) => request(`${BASE_URL}/sessions`, { signal });

export const previewDynamicQuestions = (value) => request(`${BASE_URL}/questions/preview`, {
  method: "POST", body: JSON.stringify(value),
});

/**
 * Запрашивает состояние сессии тестирования.
 *
 * @param {string} sessionId - Идентификатор сессии.
 * @param {string} [baseUrl] - Базовый адрес сервиса.
 * @returns {Promise<{status: string, progress: number}>}
 *   Статус сессии (`pending`, `running`, `completed`, `failed`)
 *   и прогресс выполнения в процентах.
 */
export async function getDynamicTestStatus(
  sessionId,
  baseUrl = BASE_URL
) {
  const data = await request(
    `${baseUrl}/status/${encodeURIComponent(
      sessionId
    )}`,
    {
      method: "GET",
    }
  );

  return {
    status: data?.status || "pending",

    progress: Number(data?.progress) || 0,
  };
}

/**
 * Запрашивает отчёт о выполненном тестировании.
 *
 * @param {string} sessionId - Идентификатор сессии.
 * @param {string} [baseUrl] - Базовый адрес сервиса.
 * @returns {Promise<Object>} Отчёт в формате JSON.
 */
export async function fetchDynamicTestResult(
  sessionId,
  baseUrl = BASE_URL
) {
  return await request(
    `${baseUrl}/result/${encodeURIComponent(
      sessionId
    )}/json`,
    {
      method: "GET",
    }
  );
}
