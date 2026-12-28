import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import DynamicTestForm from "./DynamicTestForm";
import { getDatasetCatalog } from "../../services/datasetApi";
import { previewDynamicQuestions } from "../../services/dynamicTestingApi";

jest.mock("../../services/datasetApi", () => ({
  ...jest.requireActual("../../services/datasetApi"),
  getDatasetCatalog: jest.fn(), importDatasetObjects: jest.fn(),
}));
jest.mock("../../services/dynamicTestingApi", () => ({ BASE_URL: "http://localhost/api", request: jest.fn(), previewDynamicQuestions: jest.fn() }));

const template = { id: "show", modality: "image", case: "accs", text: "Покажи {object}.", alternate: "{object} покажи." };
const rows = [1, 2].map((n) => ({ id: `q${n}`, text: n === 1 ? "Покажи Осину." : "Осину покажи.",
  original_text: n === 1 ? "Покажи Осину." : "Осину покажи.", object: "Осина", modality: "image", attributes: {},
  template: template.text, method_id: 1, provenance: { strategy: "SimpleGenerator" }, issues: [] }));

beforeEach(() => {
  jest.clearAllMocks();
  getDatasetCatalog.mockResolvedValue({ objects: ["Осина"], templates: [template] });
  previewDynamicQuestions.mockImplementation(async (request) => ({ questions: rows, preparation: request, summary: { warnings: [] } }));
});

async function prepare() {
  fireEvent.change(screen.getByPlaceholderText("Например: Эдельвейс"), { target: { value: "Осина" } });
  fireEvent.click(screen.getByRole("button", { name: "Добавить" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Подготовить вопросы" })).toBeEnabled());
  fireEvent.click(screen.getByRole("button", { name: "Подготовить вопросы" }));
  await screen.findByLabelText("Вопрос 1");
}

test("готовит без бота, сохраняет правку, исключает вопрос и отправляет только проверенный список", async () => {
  const onStart = jest.fn();
  render(<DynamicTestForm onStart={onStart} />);
  expect(screen.getByRole("button", { name: /Отправить выбранные вопросы ЭкоБоту/ })).toBeDisabled();
  await prepare();
  expect(onStart).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("Вопрос 1"), { target: { value: "Пожалуйста, покажи осину." } });
  fireEvent.click(screen.getByLabelText("Отправить вопрос 2"));
  fireEvent.click(screen.getByLabelText("Вопросы проверены — список готов к отправке"));
  fireEvent.click(screen.getByRole("button", { name: "Ассистент" }));
  fireEvent.change(screen.getByLabelText("Название ассистента"), { target: { value: "ЭкоБот" } });
  fireEvent.change(screen.getByLabelText("Адрес API"), { target: { value: "http://localhost:8000/query" } });
  fireEvent.click(screen.getByRole("button", { name: /Отправить выбранные вопросы ЭкоБоту/ }));
  await waitFor(() => expect(onStart).toHaveBeenCalledTimes(1));
  const payload = onStart.mock.calls[0][0];
  expect(payload.reviewedQuestions).toHaveLength(1);
  expect(payload.reviewedQuestions[0]).toMatchObject({ text: "Пожалуйста, покажи осину.", original_text: "Покажи Осину.", object: "Осина" });
  expect(payload.reviewedQuestions[0]).not.toHaveProperty("issues");
  expect(previewDynamicQuestions).toHaveBeenCalledTimes(1);
});

test("изменение настроек делает предпросмотр устаревшим и блокирует отправку", async () => {
  render(<DynamicTestForm onStart={jest.fn()} />);
  await prepare();
  fireEvent.click(screen.getByLabelText("Вопросы проверены — список готов к отправке"));
  await waitFor(() => expect(screen.getByRole("button", { name: /Отправить выбранные вопросы ЭкоБоту/ })).toBeEnabled());
  fireEvent.click(screen.getByLabelText("Добавлять опечатки"));
  expect(screen.getByRole("button", { name: /Отправить выбранные вопросы ЭкоБоту/ })).toBeDisabled();
  expect(screen.getByText(/Настройки или объекты изменились/)).toBeInTheDocument();
});

test("отправляет подготовленный вопрос по классу без конкретного объекта", async () => {
  const onStart = jest.fn();
  const request = {
    source: "local", variants_per_phrase: 5,
    dataset: { name: "Вопросы для динамического тестирования", mode: "classification", classification_classes: ["Г7"] },
  };
  getDatasetCatalog.mockResolvedValue({
    objects: [], templates: [template],
    classification_classes: [{ code: "Г7", description: "Достопримечательности места", samples: 6 }],
  });
  previewDynamicQuestions.mockResolvedValue({
    preparation: request, summary: { warnings: [] },
    questions: [{ ...rows[0], text: "Что посмотреть на Ольхоне?", object: null, modality: "text", class_template: "Г7" }],
  });
  render(<DynamicTestForm onStart={onStart} />);
  await screen.findByRole("option", { name: "По шаблонам классификации ЭкоАссистента" });
  fireEvent.change(screen.getByLabelText("Способ подготовки"), { target: { value: "classification" } });
  fireEvent.click(screen.getByRole("button", { name: "Подготовить вопросы" }));
  expect(await screen.findByText("Г7", { selector: ".prepared-question-context strong" })).toBeInTheDocument();
  expect(previewDynamicQuestions).toHaveBeenCalledWith(request);
  fireEvent.click(screen.getByLabelText("Вопросы проверены — список готов к отправке"));
  fireEvent.click(screen.getByRole("button", { name: "Ассистент" }));
  fireEvent.change(screen.getByLabelText("Название ассистента"), { target: { value: "ЭкоБот" } });
  fireEvent.change(screen.getByLabelText("Адрес API"), { target: { value: "http://localhost:8000/query" } });
  fireEvent.click(screen.getByRole("button", { name: /Отправить выбранные вопросы ЭкоБоту/ }));
  await waitFor(() => expect(onStart).toHaveBeenCalledWith(expect.objectContaining({
    objects: [], reviewedQuestions: [expect.objectContaining({ class_template: "Г7", object: null })],
  })));
});

test("после правки вопроса нужно снова проверить список; пустой вопрос нельзя отправить", async () => {
  render(<DynamicTestForm onStart={jest.fn()} />);
  await prepare();
  fireEvent.click(screen.getByLabelText("Вопросы проверены — список готов к отправке"));
  fireEvent.change(screen.getByLabelText("Вопрос 1"), { target: { value: "" } });
  expect(screen.getByLabelText("Вопросы проверены — список готов к отправке")).toBeDisabled();
  expect(screen.getByRole("button", { name: /Отправить выбранные вопросы ЭкоБоту/ })).toBeDisabled();
});

test("ошибка генератора не разрешает отправить старый список", async () => {
  render(<DynamicTestForm onStart={jest.fn()} />);
  await prepare();
  fireEvent.click(screen.getByLabelText("Вопросы проверены — список готов к отправке"));
  previewDynamicQuestions.mockRejectedValueOnce(new Error("Генератор недоступен"));
  fireEvent.click(screen.getByRole("button", { name: "Подготовить вопросы" }));
  await screen.findByText("Генератор недоступен");
  expect(screen.getByRole("button", { name: /Отправить выбранные вопросы ЭкоБоту/ })).toBeDisabled();
});

test("передаёт изменённый шаблон и настройки нейросетевого предпросмотра", async () => {
  render(<DynamicTestForm onStart={jest.fn()} />);
  await prepare();
  fireEvent.click(screen.getByText("Редактировать шаблоны"));
  fireEvent.change(screen.getByLabelText("Фраза шаблона 1"), { target: { value: "Хочу увидеть {object}." } });
  fireEvent.change(screen.getByLabelText("Способ подготовки"), { target: { value: "configured" } });
  fireEvent.change(screen.getByLabelText("Вариантов на исходную фразу"), { target: { value: "2" } });
  fireEvent.click(screen.getByRole("button", { name: "Подготовить вопросы" }));
  await waitFor(() => expect(previewDynamicQuestions).toHaveBeenCalledTimes(2));
  expect(previewDynamicQuestions.mock.calls[1][0]).toMatchObject({ source: "configured", variants_per_phrase: 2,
    dataset: { templates: [expect.objectContaining({ text: "Хочу увидеть {object}." })] } });
});
