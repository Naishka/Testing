// src/pages/DynamicTestingPage.test.jsx

import React from "react";
import {
  render,
  screen,
  fireEvent,
  waitFor,
  within,
} from "@testing-library/react";

import DynamicTestingPage from "./DynamicTestingPage";

import {
  startDynamicTest,
  getDynamicTestStatus,
  fetchDynamicTestResult,
  fetchDynamicSessions,
  fetchLaunchAttempt,
} from "../services/dynamicTestingApi";

jest.mock("../services/dynamicTestingApi");
jest.mock("../components/dynamic/QuestionPreparationPanel", () => () => null);

/**
 * Отчёт, возвращаемый заглушкой сервиса тестирования.
 *
 * @type {Object}
 */
const RESULT = {
  summary: {
    totalTests: 1,
    passed: 1,
    failed: 0,
    successRate: 100,
  },

  results: [
    {
      objectName: "Эдельвейс",

      categories: {
        textValidation: [
          {
            metadata: {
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
            },
          },
        ],
      },
    },
  ],
};

/**
 * Заполняет форму запуска минимально необходимыми значениями.
 *
 * @returns {void}
 */
function fillForm() {
  fireEvent.click(screen.getByLabelText("Подготовить и проверить вопросы перед отправкой"));
  fireEvent.change(
    screen.getByPlaceholderText(
      "Например: Эдельвейс"
    ),
    { target: { value: "Эдельвейс" } }
  );

  fireEvent.click(
    screen.getAllByRole("button", {
      name: "Добавить",
    })[0]
  );

  fireEvent.click(
    screen.getByRole("button", {
      name: "Ассистент",
    })
  );

  fireEvent.change(
    screen.getByLabelText("Название ассистента"),
    { target: { value: "Байкал ЭкоБот" } }
  );

  fireEvent.change(
    screen.getByLabelText("Адрес API"),
    {
      target: {
        value: "http://localhost:8000/chat",
      },
    }
  );
}

beforeEach(() => {
  jest.resetAllMocks();
  Object.defineProperty(window, "crypto", {
    configurable: true,
    value: { randomUUID: () => "c61670ea-f333-4bbd-98c1-045560c7735a" },
  });
  fetchDynamicSessions.mockResolvedValue({ sessions: [], database_available: true });
});

describe("DynamicTestingPage", () => {
  test("после сбоя ассистента возврат к форме сохраняет введённые параметры", async () => {
    startDynamicTest.mockResolvedValue("offline-session");
    getDynamicTestStatus.mockResolvedValue({ status: "failed", progress: 0 });
    render(<DynamicTestingPage />);
    fillForm();
    fireEvent.click(screen.getByRole("button", { name: /Запустить тестирование/ }));
    await screen.findByText(/Тестирование завершилось с ошибкой/);
    fireEvent.click(screen.getByRole("button", { name: /Назад/ }));
    expect(screen.getByLabelText("Название ассистента")).toHaveValue("Байкал ЭкоБот");
    expect(screen.getByLabelText("Адрес API")).toHaveValue("http://localhost:8000/chat");
    fireEvent.click(screen.getByRole("button", { name: "Тестирование" }));
    expect(screen.getByText("Эдельвейс")).toBeVisible();
  });

  test("запускает сессию и показывает отчёт после её завершения", async () => {
    startDynamicTest.mockResolvedValue(
      "abc-123"
    );

    getDynamicTestStatus.mockResolvedValue({
      status: "completed",
      progress: 100,
    });

    fetchDynamicTestResult.mockResolvedValue(
      RESULT
    );

    render(<DynamicTestingPage />);

    fillForm();

    fireEvent.click(
      screen.getByRole("button", {
        name: /Запустить тестирование/,
      })
    );

    await waitFor(() =>
      expect(
        screen.getByText(
          "Результаты тестирования"
        )
      ).toBeInTheDocument()
    );

    expect(startDynamicTest).toHaveBeenCalledTimes(
      1
    );

    expect(
      fetchDynamicTestResult
    ).toHaveBeenCalledWith("abc-123");

    // Сводка и строка таблицы построены по отчёту.
    expect(
      screen.getByText("100%")
    ).toBeInTheDocument();

    expect(
      screen.getByText("Наличие ответа")
    ).toBeInTheDocument();
  });

  test("показывает текст ошибки, если сессия не запустилась", async () => {
    startDynamicTest.mockRejectedValue(
      Object.assign(new Error("Ошибка 401: Unauthorized"), { status: 401 })
    );

    render(<DynamicTestingPage />);

    fillForm();

    fireEvent.click(
      screen.getByRole("button", {
        name: /Запустить тестирование/,
      })
    );

    await waitFor(() =>
      expect(
        screen.getByText(
          /Ошибка 401: Unauthorized/
        )
      ).toBeInTheDocument()
    );

    expect(
      getDynamicTestStatus
    ).not.toHaveBeenCalled();
  });

  test("сообщает о незаполненном идентификаторе сессии", async () => {
    render(<DynamicTestingPage />);

    fireEvent.click(
      screen.getByRole("button", {
        name: /Получение результата/,
      })
    );

    await screen.findByText("В истории пока нет сессий");
    fireEvent.click(
      screen.getByRole("button", {
        name: "Загрузить",
      })
    );

    expect(
      screen.getByText(/Введите Session ID/)
    ).toBeInTheDocument();

    expect(
      fetchDynamicTestResult
    ).not.toHaveBeenCalled();
  });

  test("показывает исход и дату сессии и открывает выбранный отчёт", async () => {
    const date = "2026-11-26T13:15:00Z";
    fetchDynamicSessions.mockResolvedValue({
      database_available: true,
      sessions: [
        { session_id: "old-pending", status: "not_started", started_at: "2026-11-25T06:30:00Z" },
        { session_id: "many-errors", status: "completed", started_at: date, has_report: true, counts: { passed: 2, failed: 5, unit: "checks" } },
        { session_id: "clean-run", status: "completed", started_at: "2026-11-26T14:00:00Z", has_report: true, counts: { passed: 8, failed: 0, unit: "checks" } },
      ],
    });
    fetchDynamicTestResult.mockResolvedValue(RESULT);
    render(<DynamicTestingPage />);
    fireEvent.click(screen.getByRole("button", { name: "Получение результата" }));

    const warning = await screen.findByText("Много ошибок");
    const row = warning.closest("li");
    expect(row.querySelector("time")).toHaveAttribute("datetime", date);
    expect(screen.getAllByRole("listitem")[0]).toHaveTextContent("clean-run");
    expect(screen.getByText("Не запустился")).toBeVisible();
    expect(screen.getByText("Без ошибок", { selector: ".session-outcome" })).toBeVisible();

    fireEvent.change(screen.getByLabelText("Поиск по истории"), { target: { value: "many-errors" } });
    expect(screen.queryByText("old-pending")).not.toBeInTheDocument();

    fireEvent.click(within(row).getByRole("button", { name: "Открыть отчёт" }));
    expect(await screen.findByText("Результаты тестирования")).toBeVisible();
    expect(fetchDynamicTestResult).toHaveBeenCalledWith("many-errors");
  });

  test("находит сессию, когда ответ на запуск потерялся", async () => {
    startDynamicTest.mockRejectedValue(new TypeError("Network error"));
    fetchLaunchAttempt.mockResolvedValue({ status: "accepted", session_id: "recovered-session" });
    getDynamicTestStatus.mockResolvedValue({ status: "running", progress: 20 });

    render(<DynamicTestingPage />);
    fillForm();
    fireEvent.click(screen.getByRole("button", { name: /Запустить тестирование/ }));

    await waitFor(() => expect(getDynamicTestStatus).toHaveBeenCalledWith("recovered-session"));
    expect(fetchLaunchAttempt).toHaveBeenCalledWith(startDynamicTest.mock.calls[0][0].attemptId);
    expect(startDynamicTest).toHaveBeenCalledTimes(1);
  });

  test("показывает отклонённую попытку без выданного Session ID", async () => {
    startDynamicTest.mockRejectedValue(Object.assign(new Error("Ошибка запуска"), { status: 422 }));
    fetchDynamicSessions.mockResolvedValue({
      sessions: [], database_available: true,
      attempts: [{ attempt_id: "rejected-1", status: "rejected", assistant_name: "ЭкоБот",
                   started_at: "2026-11-26T06:30:00Z", message: "Ошибка запуска" }],
    });
    render(<DynamicTestingPage />);
    fillForm();
    fireEvent.click(screen.getByRole("button", { name: /Запустить тестирование/ }));
    await screen.findByText("Ошибка: Ошибка запуска");

    fireEvent.click(screen.getByRole("button", { name: "Получение результата" }));
    expect(await screen.findByText("Не запустился")).toBeVisible();
    expect(screen.getByText("Session ID не выдан")).toBeVisible();
    await waitFor(() => expect(screen.getByRole("button", { name: "Обновить" })).toBeEnabled());
    expect(fetchDynamicTestResult).not.toHaveBeenCalled();
  });

  test("загружает отчёт по введённому идентификатору сессии", async () => {
    fetchDynamicTestResult.mockResolvedValue(
      RESULT
    );

    render(<DynamicTestingPage />);

    fireEvent.click(
      screen.getByRole("button", {
        name: /Получение результата/,
      })
    );

    fireEvent.change(
      screen.getByPlaceholderText(
        "Введите Session ID"
      ),
      { target: { value: "  abc-123  " } }
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Загрузить",
      })
    );

    await waitFor(() =>
      expect(
        screen.getByText(
          "Результаты тестирования"
        )
      ).toBeInTheDocument()
    );

    // Пробелы вокруг идентификатора отбрасываются.
    expect(
      fetchDynamicTestResult
    ).toHaveBeenCalledWith("abc-123");
  });
});
