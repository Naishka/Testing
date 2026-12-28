import React from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import DynamicResultsViewer from "./DynamicResultsViewer";

test("сортирует статусы отчёта в обе стороны, сохраняя порядок одинаковых статусов", () => {
  const checks = {
    answer: { displayName: "Ответ получен", status: "PASS" },
    language: { displayName: "Язык неверный", status: "FAIL" },
    spelling: { displayName: "Ошибка в слове", status: "FAIL" },
    source: { displayName: "Проверка источника", status: "SKIPPED" },
  };
  const result = { results: [{ objectName: "Эдельвейс", categories: { textValidation: [{ checks }] } }] };
  render(<DynamicResultsViewer result={result} onBack={() => {}} />);
  const table = within(screen.getByRole("table"));
  const sort = table.getByRole("button", { name: "Статус" });
  const checksInOrder = () => table.getAllByRole("row").slice(1)
    .map((row) => within(row).getAllByRole("cell")[4].textContent);
  expect(checksInOrder()).toEqual(["Ответ получен", "Язык неверный", "Ошибка в слове", "Проверка источника"]);

  fireEvent.click(sort);
  expect(sort.closest("th")).toHaveAttribute("aria-sort", "ascending");
  expect(checksInOrder()).toEqual(["Язык неверный", "Ошибка в слове", "Проверка источника", "Ответ получен"]);

  fireEvent.click(sort);
  expect(sort.closest("th")).toHaveAttribute("aria-sort", "descending");
  expect(checksInOrder()).toEqual(["Ответ получен", "Проверка источника", "Язык неверный", "Ошибка в слове"]);
});
