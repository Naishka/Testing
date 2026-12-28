// src/setupTests.js

import "@testing-library/jest-dom";

import { TextEncoder, TextDecoder } from "util";

/**
 * Файл выполняется перед каждым набором тестов.
 *
 * Он подключает дополнительные проверки `jest-dom`
 * (`toBeInTheDocument`, `toHaveTextContent` и другие) и дополняет
 * окружение jsdom объектами `TextEncoder` и `TextDecoder`:
 * версия jsdom, входящая в react-scripts 5, их не содержит,
 * а react-router 7 обращается к ним при загрузке.
 */

if (typeof global.TextEncoder === "undefined") {
  global.TextEncoder = TextEncoder;
}

if (typeof global.TextDecoder === "undefined") {
  global.TextDecoder = TextDecoder;
}
