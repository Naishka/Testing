import { downloadTypoFile, getTypoStatus, parseObjectNames, startTypos } from "./objectTyposApi";
import { request } from "./dynamicTestingApi";

jest.mock("./dynamicTestingApi", () => ({ BASE_URL: "http://test/api/v1/pipeline_testing/", request: jest.fn() }));

beforeEach(() => jest.clearAllMocks());

test("поддерживает строки, синонимы, массив JSON и словарь с BOM", () => {
  expect(parseObjectNames("Осина\nБерёза повислая, Берёза бородавчатая")).toEqual(["Осина", "Берёза повислая, Берёза бородавчатая"]);
  expect(parseObjectNames('["Осина"]')).toEqual(["Осина"]);
  expect(parseObjectNames('\uFEFF{"Осина":{"id":1}}', true)).toEqual(["Осина"]);
});

test.each(["", "[]", "123", "[1]", "null", "[", '["123"]', '["осина\\nсосна"]', '[" "]'])
  ("отклоняет неправильный ввод %s", (input) => expect(() => parseObjectNames(input, true)).toThrow());

test("проверяет лимит числа названий и длины", () => {
  expect(() => parseObjectNames(Array(1501).fill("Осина").join("\n"))).toThrow();
  expect(() => parseObjectNames("а".repeat(161))).toThrow();
});

test("использует общий транспорт с корректными адресами и payload", () => {
  startTypos(["Осина"], 0);
  expect(request).toHaveBeenCalledWith("http://test/api/v1/pipeline_testing/object_typos/start", {
    method: "POST", body: JSON.stringify({ objects: ["Осина"], seed: 0 }),
  });
  getTypoStatus("a/b");
  expect(request.mock.calls[1][0]).toBe("http://test/api/v1/pipeline_testing/object_typos/status/a%2Fb");
  downloadTypoFile("id", "dataset.zip");
  expect(request.mock.calls[2]).toEqual(["http://test/api/v1/pipeline_testing/object_typos/download/id/dataset.zip", {}, "blob"]);
});
