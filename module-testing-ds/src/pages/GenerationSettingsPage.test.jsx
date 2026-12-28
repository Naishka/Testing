import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import GenerationSettingsPage from "./GenerationSettingsPage";
import * as api from "../services/generationSettingsApi";

jest.mock("../services/generationSettingsApi");
const initial = { question_method: "existing", server_url: "http://localhost:11434", model: "",
  typos_enabled: false, typo_method: "adaptive", typo_probability: 0.3, typo_count: 1 };

beforeEach(() => {
  jest.clearAllMocks();
  api.getGenerationSettings.mockResolvedValue(initial);
  api.getLocalModels.mockResolvedValue({ models: ["GigaChat-2"] });
  api.saveGenerationSettings.mockImplementation(async (value) => value);
});

test("загружает модели GigaChat и сохраняет настройки опечаток", async () => {
  render(<GenerationSettingsPage />);
  await screen.findByLabelText("Способ генерации");
  fireEvent.change(screen.getByLabelText("Способ генерации"), { target: { value: "gigachat" } });
  fireEvent.click(screen.getByRole("button", { name: "Проверить подключение и загрузить модели" }));
  await screen.findByText(/Найдено моделей: 1/);
  fireEvent.change(screen.getByLabelText("Модель"), { target: { value: "GigaChat-2" } });
  fireEvent.click(screen.getByLabelText("Включить генерацию опечаток"));
  fireEvent.change(screen.getByLabelText("Вероятность опечатки (0–1)"), { target: { value: "1" } });
  fireEvent.click(screen.getByRole("button", { name: "Сохранить настройки" }));
  await waitFor(() => expect(api.saveGenerationSettings).toHaveBeenCalledWith(expect.objectContaining({
    question_method: "gigachat", model: "GigaChat-2", typos_enabled: true, typo_probability: 1,
  })));
  expect(await screen.findByText(/Следующая сессия использует их/)).toBeInTheDocument();
});

test("показывает ошибку недоступной модели", async () => {
  api.getLocalModels.mockRejectedValue(new Error("Сервер недоступен"));
  render(<GenerationSettingsPage />);
  await screen.findByLabelText("Способ генерации");
  fireEvent.change(screen.getByLabelText("Способ генерации"), { target: { value: "gigachat" } });
  fireEvent.click(screen.getByRole("button", { name: "Проверить подключение и загрузить модели" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Сервер недоступен");
});

test("GigaChat не запрашивает адрес локального сервера", async () => {
  render(<GenerationSettingsPage />);
  await screen.findByLabelText("Способ генерации");
  fireEvent.change(screen.getByLabelText("Способ генерации"), { target: { value: "gigachat" } });
  expect(screen.queryByLabelText("Адрес сервера")).not.toBeInTheDocument();
  expect(screen.getByText(/Ключ хранится на сервере/)).toBeInTheDocument();
});
