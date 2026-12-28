import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import ObjectTyposPage from "./ObjectTyposPage";
import * as api from "../services/objectTyposApi";

jest.mock("../services/objectTyposApi", () => ({
  ...jest.requireActual("../services/objectTyposApi"),
  startTypos: jest.fn(), listTypoSessions: jest.fn(), getTypoStatus: jest.fn(),
  getTypoResult: jest.fn(), downloadTypoFile: jest.fn(),
  convertObjectTypos: jest.fn(),
}));

const JOB = { session_id: "test-id", status: "completed", progress: 100, stage: "Готово", seed: 42,
  source_count: 1, created_at: "2026-01-01T00:00:00Z" };
const RESULT = {
  report: { source_names: 1, classes: 1, forms_count: 1, variants: 1, merged_source_labels: 0,
    rejected_correct_forms: 0, ambiguous_variants_removed: 0,
    shortfalls: { Осина: { requested: 16, actual: 1 } },
    per_object: { Осина: { requested: 16, actual: 1, one_error: 1, two_errors: 0 } } },
  preview: [{ input: "осинаа", target: "Осина", source_form: "Осина", error_types: ["repeat_letter"] }],
  files: ["dataset.zip", "training_pairs.json"],
};

function show(route = "/object-typos") {
  return render(<MemoryRouter initialEntries={[route]}><ObjectTyposPage /></MemoryRouter>);
}

beforeEach(() => {
  jest.clearAllMocks();
  api.listTypoSessions.mockResolvedValue([]);
  api.startTypos.mockResolvedValue(JOB);
  api.getTypoStatus.mockResolvedValue(JOB);
  api.getTypoResult.mockResolvedValue(RESULT);
});

test("передаёт выбранный object_typos.json конвертеру без новой генерации", async () => {
  window.URL.createObjectURL = jest.fn().mockReturnValue("blob:test-converter");
  const click = jest.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  api.convertObjectTypos.mockResolvedValue(new Blob(['{"typo":"Асина","correct_name":"Осина"}\n']));
  show();
  const button = screen.getByRole("button", { name: "Преобразовать и скачать JSONL" });
  expect(button).toBeDisabled();
  const file = new File(['{"Осина":["Асина"]}'], "object_typos.json", {type:"application/json"});
  fireEvent.change(screen.getByLabelText("Файл object_typos.json для конвертации"), { target: { files: [file] } });
  fireEvent.click(button);
  await waitFor(() => expect(click).toHaveBeenCalled());
  expect(api.convertObjectTypos).toHaveBeenCalledWith(file);
  expect(api.startTypos).not.toHaveBeenCalled();
  click.mockRestore();
});

test("показывает отказ конвертера при повторяющихся опечатках", async () => {
  api.convertObjectTypos.mockRejectedValue(new Error("Повторяющаяся опечатка"));
  show();
  fireEvent.change(screen.getByLabelText("Файл object_typos.json для конвертации"), { target: { files: [new File(['{}'], "object_typos.json")] } });
  fireEvent.click(screen.getByRole("button", { name: "Преобразовать и скачать JSONL" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Повторяющаяся опечатка");
});

test("запускает генерацию и показывает результаты с предупреждением о недоборе", async () => {
  show();
  fireEvent.change(screen.getByLabelText("Названия объектов"), { target: { value: "Осина" } });
  fireEvent.click(screen.getByRole("button", { name: "Сгенерировать датасет" }));
  expect(await screen.findByRole("heading", { name: "Результаты генерации" })).toBeInTheDocument();
  expect(api.startTypos).toHaveBeenCalledWith(["Осина"]);
  expect(screen.getByText("осинаа")).toBeInTheDocument();
  expect(screen.getByText(/квота недостижима/)).toBeInTheDocument();
});

test("не отправляет пустой список и показывает ошибку API", async () => {
  api.startTypos.mockRejectedValue(new Error("Генератор занят"));
  show();
  fireEvent.click(screen.getByRole("button", { name: "Сгенерировать датасет" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("от 1 до 1500");
  expect(api.startTypos).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("Названия объектов"), { target: { value: "Осина" } });
  fireEvent.click(screen.getByRole("button", { name: "Сгенерировать датасет" }));
  expect(await screen.findByText("Генератор занят")).toBeInTheDocument();
});

test("восстанавливает задачу из ссылки и отображает ошибку фонового выполнения", async () => {
  api.getTypoStatus.mockResolvedValue({ ...JOB, status: "failed", error: "Сервер был перезапущен" });
  show("/object-typos?session=test-id");
  expect(await screen.findByText("Сервер был перезапущен")).toBeInTheDocument();
  expect(api.getTypoStatus).toHaveBeenCalledWith("test-id", expect.any(AbortSignal));
  expect(api.getTypoResult).not.toHaveBeenCalled();
});

test("позволяет повторить запрос статуса после сетевой ошибки", async () => {
  api.getTypoStatus.mockRejectedValueOnce(new Error("Сеть недоступна")).mockResolvedValue(JOB);
  show("/object-typos?session=test-id");
  expect(await screen.findByText("Сеть недоступна")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Обновить" }));
  expect(await screen.findByRole("heading", { name: "Результаты генерации" })).toBeInTheDocument();
});

test("импортирует JSON и не запускает генерацию автоматически", async () => {
  show();
  const file = { size: 100, text: jest.fn().mockResolvedValue('\uFEFF{"Осина":{}}') };
  fireEvent.change(screen.getByLabelText("Загрузить JSON"), { target: { files: [file] } });
  await waitFor(() => expect(screen.getByLabelText("Названия объектов")).toHaveValue("Осина"));
  expect(api.startTypos).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText("Загрузить JSON"), { target: { files: [{ size: 1024 * 1024 + 1 }] } });
  expect(await screen.findByRole("alert")).toHaveTextContent("1 МБ");
});

test("скачивание использует авторизованный API и показывает ошибку", async () => {
  api.downloadTypoFile.mockRejectedValue(new Error("Файл отсутствует"));
  show("/object-typos?session=test-id");
  fireEvent.click(await screen.findByRole("button", { name: "Скачать всё (ZIP)" }));
  expect(await screen.findByText("Файл отсутствует")).toBeInTheDocument();
  expect(api.downloadTypoFile).toHaveBeenCalledWith("test-id", "dataset.zip");
});
