import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import EcoObjectPicker from "./EcoObjectPicker";
import { request } from "../services/dynamicTestingApi";

jest.mock("../services/dynamicTestingApi", () => ({ request: jest.fn() }));

test("импортирует объект по синониму, если в справочнике есть запись без названия", async () => {
  request.mockResolvedValue({ items: [
    { id: 1, name: null, synonyms: [] },
    { id: 2, name: "Кипрей", object_type: "Растение", synonyms: ["иван-чай", null] },
  ] });
  const onImport = jest.fn();
  render(<EcoObjectPicker idPrefix="test" onImport={onImport} />);
  fireEvent.click(screen.getByRole("button", { name: "Загрузить объекты ЭкоАссистента" }));
  fireEvent.change(await screen.findByLabelText("Поиск в справочнике ЭкоАссистента"), { target: { value: "иван-чай" } });
  fireEvent.click(screen.getByRole("checkbox", { name: /Кипрей/ }));
  fireEvent.click(screen.getByRole("button", { name: "Импортировать выбранные объекты" }));
  expect(onImport).toHaveBeenCalledWith([{ name: "Кипрей", aliases: ["иван-чай"] }]);
});

test("показывает ошибку и оставляет кнопку загрузки при неверном ответе", async () => {
  request.mockResolvedValue({ items: null });
  render(<EcoObjectPicker idPrefix="test" onImport={jest.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: "Загрузить объекты ЭкоАссистента" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("неизвестном формате");
  expect(screen.getByRole("button", { name: "Загрузить объекты ЭкоАссистента" })).toBeEnabled();
});

test("импортирует первые или случайные объекты из полного справочника", async () => {
  request.mockResolvedValue({ items: ["Осина", "Кипрей", "Шиповник"].map((name, id) => ({ id, name })) });
  const onImport = jest.fn();
  render(<EcoObjectPicker idPrefix="test" onImport={onImport} />);
  fireEvent.click(screen.getByRole("button", { name: "Загрузить объекты ЭкоАссистента" }));
  const quantity = await screen.findByLabelText("Количество объектов (от 1 до 3)");
  const first = screen.getByRole("button", { name: "Добавить первые" });
  const random = screen.getByRole("button", { name: "Добавить случайные" });

  for (const value of ["", "0", "1.5", "4"]) {
    fireEvent.change(quantity, { target: { value } });
    expect(first).toBeDisabled();
    expect(random).toBeDisabled();
  }

  fireEvent.change(quantity, { target: { value: "2" } });
  fireEvent.change(screen.getByLabelText("Поиск в справочнике ЭкоАссистента"), { target: { value: "Шиповник" } });
  fireEvent.click(first);
  expect(onImport.mock.lastCall[0].map(item => item.name)).toEqual(["Осина", "Кипрей"]);

  const rng = jest.spyOn(Math, "random").mockReturnValue(0.99);
  try {
    fireEvent.click(random);
    expect(onImport.mock.lastCall[0].map(item => item.name)).toEqual(["Шиповник", "Осина"]);
  } finally {
    rng.mockRestore();
  }

  fireEvent.change(quantity, { target: { value: "3" } });
  fireEvent.click(random);
  expect(new Set(onImport.mock.lastCall[0].map(item => item.name)).size).toBe(3);
});
