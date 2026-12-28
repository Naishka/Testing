import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import ObjectListImport from "./ObjectListImport";
import { importDatasetObjects } from "../services/datasetApi";

jest.mock("../services/datasetApi", () => ({importDatasetObjects: jest.fn()}));

test("показывает Excel и передаёт выбранный столбец, заголовок и разбор синонимов", async () => {
  const onImport = jest.fn();
  importDatasetObjects.mockResolvedValueOnce({sheets:["Sheet1"], sheet:"Sheet1", rows:1518,
    columns:[{index:0,label:"№"},{index:1,label:"Латинское"},{index:2,label:"Русское"}],
    preview:[["№","Латинское","Русское"],["1","Abies sibirica","Пихта сибирская"]]})
    .mockResolvedValueOnce({objects:[{name:"Пихта сибирская",aliases:[]}],source_count:1517,imported_count:1507,duplicates_merged:10});
  render(<ObjectListImport onImport={onImport} />);
  const file = new File(["xlsx"], "OFF_actual.xlsx");
  fireEvent.change(screen.getByLabelText("Загрузить список из TXT, CSV, JSON или Excel"), {target:{files:[file]}});
  expect(await screen.findByLabelText("Столбец с названиями")).toHaveValue("2");
  fireEvent.click(screen.getByLabelText(/Разобрать синонимы/));
  fireEvent.click(screen.getByRole("button", {name:"Импортировать выбранный столбец"}));
  await waitFor(() => expect(onImport).toHaveBeenCalledWith([{name:"Пихта сибирская",aliases:[]}]));
  expect(importDatasetObjects).toHaveBeenLastCalledWith(file, {column:2,header:true,split_aliases:true,sheet:"Sheet1"});
  expect(screen.getByRole("status")).toHaveTextContent("Импортировано объектов: 1507");
});

test("ошибка выбранного столбца не заменяет исходные объекты", async () => {
  importDatasetObjects.mockReset().mockResolvedValueOnce({sheets:[],rows:2,columns:[{index:0,label:"№"}],preview:[["№"],["1"]]})
    .mockRejectedValueOnce(new Error("Нужны названия с буквами"));
  const onImport=jest.fn(); render(<ObjectListImport onImport={onImport} />);
  fireEvent.change(screen.getByLabelText("Загрузить список из TXT, CSV, JSON или Excel"), {target:{files:[new File(["id\n1"],"ids.csv")]}});
  fireEvent.click(await screen.findByRole("button", {name:"Импортировать выбранный столбец"}));
  expect(await screen.findByRole("alert")).toHaveTextContent("Нужны названия с буквами");
  expect(onImport).not.toHaveBeenCalled();
});
