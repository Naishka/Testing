import React from "react";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "./App";

test.each(["/", "/login", "/testing-va"])("открывает тестирование напрямую с адреса %s", async (path) => {
  global.fetch = jest.fn().mockResolvedValue({ ok: true, json: async () => [] });
  render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>);
  expect(await screen.findByRole("link", { name: "Тестирование ВА" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: "Размеченные данные" })).toHaveAttribute("href", "/datasets");
  expect(screen.queryByRole("button", { name: "Выход" })).not.toBeInTheDocument();
});
