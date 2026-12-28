// src/components/dynamic/DynamicTestForm.test.jsx

import React from "react";
import {
  render as rtlRender,
  screen,
  fireEvent,
  waitFor,
} from "@testing-library/react";

import DynamicTestForm from "./DynamicTestForm";
jest.mock("./QuestionPreparationPanel", () => () => null);

function render(element) {
  const result = rtlRender(element);
  fireEvent.click(screen.getByLabelText("Подготовить и проверить вопросы перед отправкой"));
  return result;
}

/**
 * Добавляет объект тестирования в список формы.
 *
 * @param {string} value - Наименование объекта.
 * @returns {void}
 */
function addObject(value) {
  fireEvent.change(
    screen.getByPlaceholderText(
      "Например: Эдельвейс"
    ),
    { target: { value } }
  );

  fireEvent.click(
    screen.getAllByRole("button", {
      name: "Добавить",
    })[0]
  );
}

/**
 * Заполняет вкладку параметров ассистента.
 *
 * @returns {void}
 */
function fillAssistantTab() {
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

describe("DynamicTestForm", () => {
  test("добавляет объект тестирования в список", () => {
    render(
      <DynamicTestForm onStart={jest.fn()} />
    );

    addObject("Эдельвейс");

    expect(
      screen.getByText("Эдельвейс")
    ).toBeInTheDocument();
  });

  test("не добавляет повторяющиеся объекты", () => {
    render(
      <DynamicTestForm onStart={jest.fn()} />
    );

    addObject("Эдельвейс");
    addObject("Эдельвейс");

    expect(
      screen.getAllByText("Эдельвейс")
    ).toHaveLength(1);
  });

  test("удаляет объект из списка", () => {
    render(
      <DynamicTestForm onStart={jest.fn()} />
    );

    addObject("Эдельвейс");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Удалить Эдельвейс",
      })
    );

    expect(
      screen.queryByText("Эдельвейс")
    ).not.toBeInTheDocument();
  });

  test("требует хотя бы один объект тестирования", () => {
    const onStart = jest.fn();

    render(<DynamicTestForm onStart={onStart} />);

    fireEvent.click(
      screen.getByRole("button", {
        name: /Запустить тестирование/,
      })
    );

    expect(
      screen.getByRole("alert")
    ).toHaveTextContent(
      "Добавьте хотя бы один объект тестирования."
    );

    expect(onStart).not.toHaveBeenCalled();
  });

  test("открывает вкладку ассистента при незаполненном названии", () => {
    const onStart = jest.fn();

    render(<DynamicTestForm onStart={onStart} />);

    addObject("Эдельвейс");

    fireEvent.click(
      screen.getByRole("button", {
        name: /Запустить тестирование/,
      })
    );

    expect(
      screen.getByRole("alert")
    ).toHaveTextContent(
      "Укажите название ассистента."
    );

    // Форма переключилась на вкладку с незаполненным полем.
    expect(
      screen.getByLabelText("Название ассистента")
    ).toBeInTheDocument();

    expect(onStart).not.toHaveBeenCalled();
  });

  test("передаёт заполненные параметры обработчику запуска", async () => {
    const onStart = jest.fn();

    render(<DynamicTestForm onStart={onStart} />);

    addObject("Эдельвейс");
    fillAssistantTab();

    fireEvent.click(
      screen.getByRole("button", {
        name: /Запустить тестирование/,
      })
    );

    await waitFor(() =>
      expect(onStart).toHaveBeenCalledTimes(1)
    );

    expect(onStart).toHaveBeenCalledWith({
      mode: "llm",
      selectedChecks: expect.arrayContaining(["responsePresence", "relevanceLlm", "sla_latency"]),
      validationCategories: ["textValidation", "imageValidation", "mapValidation", "multiTurnValidation"],
      assistantName: "Байкал ЭкоБот",
      endpointUrl: "http://localhost:8000/chat",
      apiToken: "",
      objects: ["Эдельвейс"],
      geoObjects: [],
      templates: [],
    });
  });

  test("блокирует кнопку запуска во время выполнения запроса", () => {
    render(
      <DynamicTestForm
        onStart={jest.fn()}
        loading
      />
    );

    expect(
      screen.getByRole("button", {
        name: /Запуск тестирования/,
      })
    ).toBeDisabled();
  });
});
