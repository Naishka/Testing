import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import DatasetPage from "./DatasetPage";
import * as api from "../services/datasetApi";

jest.mock("../services/datasetApi", () => ({
  ...jest.requireActual("../services/datasetApi"),
  getDatasetCatalog: jest.fn(), listDatasets: jest.fn(), startDataset: jest.fn(), getDataset: jest.fn(),
  getDatasetSamples: jest.fn(), importDatasetObjects: jest.fn(), compareDataset: jest.fn(),
  cancelDataset: jest.fn(),
}));

const templates = [{ id: "show", modality: "image", case: "accs", text: "Покажи {object}{attributes}." }];
const options = { word_order: true, use_aliases: false, typos_enabled: false, typos_per_phrase: 1, typo_count: 1, typo_target: "all", include_attributes: false, seed: 42 };
const snapshot = { name: "Проверка", objects: [{ name: "Осина", aliases: [] }], templates, modalities: ["image"], attribute_groups: [], ...options };
const sample = { sample_id: "a".repeat(24), input: "Покажи Осину.", expected: { object: "Осина", modality: "image", attributes: {} }, split: "train", provenance: { template_id: "show", method: "template" } };
const run = { id: "run-1", created_at: "2026-11-07T12:00:00Z", status: "completed", progress: 100, request_snapshot: snapshot,
  summary: { samples: 1, objects: 1, by_method: { template: 1 }, by_split: { train: 1 }, warnings: [], ambiguous_inputs_removed: 0 } };

beforeEach(() => {
  jest.clearAllMocks();
  api.getDatasetCatalog.mockResolvedValue({ objects: ["Осина", "Сосна"], templates });
  api.listDatasets.mockResolvedValue([]);
  api.startDataset.mockResolvedValue({ id: "run-1" });
  api.getDataset.mockResolvedValue(run);
  api.getDatasetSamples.mockResolvedValue({ items: [sample], total: 1 });
});

function open(route = "/datasets") {
  return render(<MemoryRouter initialEntries={[route]}><DatasetPage /></MemoryRouter>);
}

test("кнопка отмены останавливает запуск и показывает отмену без результата", async () => {
  api.getDataset.mockResolvedValueOnce({...run,status:"running",progress:5})
    .mockResolvedValue({...run,status:"cancelled",progress:0,error:"Генерация отменена пользователем."});
  api.cancelDataset.mockResolvedValue({id:"run-1",status:"cancelling"});
  open("/datasets?run=run-1");
  fireEvent.click(await screen.findByRole("button",{name:"Отменить генерацию"}));
  await waitFor(()=>expect(api.cancelDataset).toHaveBeenCalledWith("run-1"));
  expect(await screen.findByText("Отменено")).toBeInTheDocument();
  expect(screen.getByRole("alert")).toHaveTextContent("Генерация отменена пользователем.");
  expect(screen.queryByRole("heading",{name:"Результат генерации"})).not.toBeInTheDocument();
  expect(screen.getByRole("button",{name:"Сгенерировать датасет"})).not.toBeDisabled();
});

test("запускает размеченную генерацию с выбранной модальностью без параметров бота", async () => {
  open();
  fireEvent.change(await screen.findByLabelText("Объекты, по одному в строке"), {target: {value: "Осина\nСосна"}});
  fireEvent.click(screen.getByLabelText("Текст"));
  fireEvent.click(screen.getByLabelText("Карты"));
  fireEvent.click(screen.getByRole("button", { name: "Сгенерировать датасет" }));
  await waitFor(() => expect(api.startDataset).toHaveBeenCalledWith(expect.objectContaining({
    objects: [{ name: "Осина", aliases: [] }, { name: "Сосна", aliases: [] }], modalities: ["image"], templates,
  })));
  expect(api.startDataset.mock.calls[0][0]).not.toHaveProperty("endpoint_url");
  expect(await screen.findByRole("heading", { name: "Результат генерации" })).toBeInTheDocument();
});

test("генерирует по выбранному классу без списка объектов и показывает класс в результате", async () => {
  const classification_classes = [{ code: "Г7", description: "Достопримечательности места", samples: 6 }];
  const request = { name: "Новый датасет", mode: "classification", classification_classes: ["Г7"] };
  api.getDatasetCatalog.mockResolvedValue({ objects: [], templates, classification_classes });
  api.getDataset.mockResolvedValue({ ...run, request_snapshot: request });
  api.getDatasetSamples.mockResolvedValue({ items: [{
    ...sample, input: "Что посмотреть на Ольхоне?",
    expected: { object: null, modality: "text", attributes: {}, class_template: "Г7" },
  }], total: 1 });
  open();
  fireEvent.change(await screen.findByLabelText("Набор шаблонов"), { target: { value: "classification" } });
  expect(screen.queryByLabelText("Объекты, по одному в строке")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Сгенерировать датасет" }));
  await waitFor(() => expect(api.startDataset).toHaveBeenCalledWith(request));
  expect(await screen.findByRole("cell", { name: "Г7" })).toBeInTheDocument();
});

test("восстанавливает запуск по ссылке и показывает ожидаемую разметку", async () => {
  open("/datasets?run=run-1");
  expect(await screen.findByText("Покажи Осину.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Повторить настройки этого запуска" }));
  expect(screen.getByLabelText("Объекты, по одному в строке")).toHaveValue("Осина");
  expect(screen.getByLabelText("Название запуска")).toHaveValue("Проверка");
});

test("показывает ошибку сохранения вместо сообщения об успешной генерации", async () => {
  api.startDataset.mockRejectedValue(new Error("База данных недоступна"));
  open();
  fireEvent.change(await screen.findByLabelText("Объекты, по одному в строке"), { target: { value: "Осина" } });
  fireEvent.click(screen.getByRole("button", { name: "Сгенерировать датасет" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("База данных недоступна");
  expect(screen.queryByRole("heading", { name: "Результат генерации" })).not.toBeInTheDocument();
});

test("сравнивает загруженные результаты и показывает отсутствующие ответы", async () => {
  api.compareDataset.mockResolvedValue({ id: "comparison-1", summary: { passed: 0, failed: 1, missing: 2, coverage: 1/3, accuracy_overall: 0 },
    results: [{ ...sample, actual: { object: "Сосна" }, status: "FAIL" }] });
  open("/datasets?run=run-1");
  const field = await screen.findByLabelText("Или вставьте результаты в JSON");
  fireEvent.change(field, { target: { value: JSON.stringify({ predictions: [{ sample_id: sample.sample_id, object: "Сосна" }] }) } });
  fireEvent.click(screen.getByRole("button", { name: "Сравнить с ожидаемым результатом" }));
  expect(await screen.findByText(/Совпало: 0 · Ошибок: 1 · Нет ответа: 2/)).toBeInTheDocument();
  expect(api.compareDataset).toHaveBeenCalledWith("run-1", expect.objectContaining({ fields: ["object", "modality", "attributes"] }));
});

test("парсит синонимы и отдельные группы признаков", () => {
  expect(api.parseDatasetObjects("Осина | Тополь дрожащий\nСосна")).toEqual([{ name: "Осина", aliases: ["Тополь дрожащий"] }, { name: "Сосна", aliases: [] }]);
  expect(api.parseAttributeGroups("сезон: зимой | летом")).toEqual([{ name: "сезон", values: ["зимой", "летом"] }]);
  expect(() => api.parseAttributeGroups("без двоеточия")).toThrow();
  expect(() => api.parseDatasetObjects("")).toThrow();
});

test("передаёт режим названий, падежи и выбранные операции в общий запуск", async () => {
  open();
  fireEvent.change(await screen.findByLabelText("Объекты, по одному в строке"), {target:{value:"Осина | Тополь дрожащий"}});
  fireEvent.change(screen.getByLabelText("Что создавать"), {target:{value:"objects"}});
  fireEvent.click(screen.getByLabelText("Творительный"));
  fireEvent.click(screen.getByLabelText("Использовать синонимы"));
  fireEvent.click(screen.getByLabelText("Добавлять опечатки"));
  fireEvent.click(screen.getByLabelText("Удаление буквы"));
  fireEvent.click(screen.getByRole("button", {name:"Сгенерировать датасет"}));
  await waitFor(() => expect(api.startDataset).toHaveBeenCalled());
  const payload=api.startDataset.mock.calls[0][0];
  expect(payload.mode).toBe("objects"); expect(payload.object_cases).toEqual(["nomn","ablt"]);
  expect(payload.use_aliases).toBe(true); expect(payload.typo_operations).not.toContain("delete_letter");
  expect(payload.typo_operations).toContain("insert_letter");
});

test("отделяет форму признака от канонической метки", () => {
  expect(api.parseAttributeGroups("сезон: зимой => зима | летом => лето")).toEqual([
    {name:"сезон",values:[{text:"зимой",value:"зима"},{text:"летом",value:"лето"}]}]);
  expect(() => api.parseAttributeGroups("сезон: зимой =>")).toThrow();
});

test("разрешает запуск более 50 тысяч примеров с сохранением настроек", async () => {
  const fullTemplates=Array.from({length:6}, (_, i) => ({id:`template_${i}`,modality:["text","image","map"][i % 3],case:"nomn",text:"Покажи {object}{attributes}.",alternate:"{object}{attributes} покажи."}));
  api.getDatasetCatalog.mockResolvedValue({objects:[],templates:fullTemplates});
  open();
  const list=Array.from({length:1507},(_,i)=>`Объект ${i}`).join("\n");
  fireEvent.change(await screen.findByLabelText("Объекты, по одному в строке"), {target:{value:list}});
  fireEvent.click(screen.getByLabelText("Добавлять опечатки"));
  fireEvent.click(screen.getByLabelText("Учитывать признаки и свойства"));
  expect(screen.getByLabelText("Расчёт размера датасета")).toHaveTextContent("До 325 512 примеров");
  const startButton=screen.getByRole("button", {name:"Сгенерировать датасет"});
  expect(screen.getByLabelText("Объекты, по одному в строке")).toHaveValue(list);
  expect(screen.getByLabelText("Учитывать признаки и свойства")).toBeChecked();
  expect(startButton).not.toBeDisabled();
  fireEvent.click(startButton);
  await waitFor(() => expect(api.startDataset).toHaveBeenCalled());
  expect(api.startDataset.mock.calls[0][0].objects).toHaveLength(1507);
  expect(api.startDataset.mock.calls[0][0].include_attributes).toBe(true);
});

test("выдаёт один JSON УИМ МВА для всего запуска, независимо от фильтра", async () => {
  open("/datasets?run=run-1");
  const heading = await screen.findByRole("heading", { name: "Результат генерации" });
  const result = within(heading.closest("section"));
  const download = result.getByRole("link", { name: "Скачать пары УИМ МВА (JSON)" });
  expect(download).toHaveAttribute("href", "/api/v1/pipeline_testing/datasets/runs/run-1/uim/download");
  expect(result.getAllByRole("link")).toEqual([download]);
  expect(result.queryByLabelText("Формат для обучения")).not.toBeInTheDocument();
  expect(result.queryByRole("button", { name: /Скачать|dataset\.(jsonl|csv)/ })).not.toBeInTheDocument();
  fireEvent.change(result.getByLabelText("Показать модальность"), { target: { value: "image" } });
  expect(download).toHaveAttribute("href", "/api/v1/pipeline_testing/datasets/runs/run-1/uim/download");
  expect(screen.getByRole("button", { name: "Скачать форму результатов" })).toBeInTheDocument();
  await waitFor(() => expect(api.getDatasetSamples).toHaveBeenLastCalledWith("run-1", 0, "image", expect.anything()));
});
