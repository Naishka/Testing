// src/index.js

import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import "bootstrap/dist/css/bootstrap.min.css";
import "./index.css";
import "./App.css";
import "./styles/dynamic-testing.css";

import App from "./App.jsx";

/**
 * Точка входа приложения.
 *
 * Модуль монтирует корневой компонент в элемент `#root`,
 * подключает маршрутизацию и глобальные стили.
 */
const root = ReactDOM.createRoot(
  document.getElementById("root")
);

root.render(
  <BrowserRouter>
    <React.StrictMode>
      <App />
    </React.StrictMode>
  </BrowserRouter>
);
