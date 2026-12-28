// src/components/dynamic/DynamicResultsViewer.jsx

import React, { useMemo, useRef, useState } from "react";
import PropTypes from "prop-types";
import { ArrowDown, ArrowLeft, ArrowUp, ArrowUpDown, Copy, Download } from "lucide-react";

import {
  flattenResults,
  buildStatusStats,
  buildCategoryStats,
} from "../../utils/dynamicResults";

const STATUS_ORDER = { FAIL: 0, WARNING: 1, SKIPPED: 2, INFO: 3, PASS: 4 };

const STATUS_LABELS = {
  PASS: "Успешно",
  FAIL: "Ошибки",
  SKIPPED: "Пропущено",
  INFO: "Информация",
};

/**
 * Компонент отображает карточки со сводной статистикой отчёта.
 *
 * @param {Object} props
 * @param {Object} [props.result] - Отчёт о тестировании.
 * @returns {JSX.Element|null} Разметка карточек либо `null`,
 *   если сводка в отчёте отсутствует.
 */
function SummaryCards({ result }) {
  const summary = result?.summary;

  if (!summary) {
    return null;
  }

  const items = [
    {
      label: "Всего тестов",
      value: summary.totalTests ?? 0,
      type: "info",
    },
    {
      label: "Успешно",
      value: summary.passed ?? 0,
      type: "success",
    },
    {
      label: "Ошибки",
      value: summary.failed ?? 0,
      type: "danger",
    },
    {
      label: "Успешность",
      value: `${summary.successRate ?? 0}%`,
      type: "rate",
    },
  ];

  return (
    <div className="results-summary-grid">
      {items.map((item) => (
        <div
          key={item.label}
          className={`results-summary-card card-${item.type}`}
        >
          <div className="results-summary-title">
            {item.label}
          </div>

          <div className="results-summary-value">
            {item.value}
          </div>
        </div>
      ))}
    </div>
  );
}

SummaryCards.propTypes = {
  result: PropTypes.object,
};

function CheckDistribution({ statuses, categories }) {
  if (!statuses.length && !categories.length) return null;

  return (
    <div className="results-distribution">
      {!!statuses.length && (
        <section className="card result-distribution-card">
          <h3>Распределение статусов</h3>
          <div className="result-status-bar" aria-hidden="true">
            {statuses.map(({ name, value }) => (
              <span key={name} className={`result-tone-${name.toLowerCase()}`} style={{ flexGrow: value }} />
            ))}
          </div>
          <dl className="result-status-list">
            {statuses.map(({ name, value }) => (
              <div key={name}>
                <dt><i className={`result-tone-${name.toLowerCase()}`} aria-hidden="true" />{STATUS_LABELS[name] || name}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
      {!!categories.length && (
        <section className="card result-distribution-card">
          <h3>Проверки по категориям</h3>
          <dl className="result-category-list">
            {categories.map(({ name, value }) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
          </dl>
        </section>
      )}
    </div>
  );
}

CheckDistribution.propTypes = {
  statuses: PropTypes.arrayOf(PropTypes.object).isRequired,
  categories: PropTypes.arrayOf(PropTypes.object).isRequired,
};

/**
 * Компонент отображает детализированную таблицу проверок.
 *
 * @param {Object} props
 * @param {Array<Object>} props.rows - Строки таблицы проверок.
 * @returns {JSX.Element|null} Разметка таблицы либо `null`,
 *   если строк нет.
 */
function ResultsTable({ rows }) {
  const [direction, setDirection] = useState(null);
  const tableScroll = useRef(null);
  const displayedRows = useMemo(() => {
    const indexed = (rows || []).map((row, index) => ({ row, index }));
    if (!direction) return indexed;

    return indexed.sort((left, right) => {
      const a = STATUS_ORDER[left.row.status] ?? 5;
      const b = STATUS_ORDER[right.row.status] ?? 5;
      return (a - b) * (direction === "ascending" ? 1 : -1);
    });
  }, [rows, direction]);
  const SortIcon = direction === "ascending" ? ArrowDown : direction === "descending" ? ArrowUp : ArrowUpDown;

  function toggleStatusSort() {
    setDirection((current) => current === "ascending" ? "descending" : "ascending");
    if (tableScroll.current) tableScroll.current.scrollTop = 0;
  }

  if (!rows || rows.length === 0) {
    return null;
  }

  return (
    <div className="card dynamic-visual-card">
      <h3>
        Детализированная таблица
      </h3>

      <div
        ref={tableScroll} className="scrollable-table" tabIndex={0} role="region" aria-label="Таблица результатов"
      >
        <table className="styled-table">
          <thead>
            <tr>
              <th>Объект</th>
              <th>Категория</th>
              <th>Вопрос</th>
              <th>Ответ ВА</th>
              <th>Проверка</th>
              <th scope="col" aria-sort={direction || "none"}>
                <button className="result-status-sort" type="button" onClick={toggleStatusSort}>
                  Статус <SortIcon size={14} aria-hidden="true" />
                </button>
              </th>
              <th>Значение</th>
              <th>Детали</th>
            </tr>
          </thead>

          <tbody>
            {displayedRows.map(({ row, index }) => (
              <tr
                key={`${row.objectName}-${row.category}-${row.checkKey}-${index}`}
              >
                <td>{row.objectName}</td>

                <td>{row.category}</td>

                <td>{row.question}</td>

                <td>
                  <div className="result-answer">
                    {row.botResponse}
                  </div>
                </td>

                <td>{row.checkName}</td>

                <td>
                  <span
                    className={`result-badge result-badge-${row.status.toLowerCase()}`}
                  >
                    {row.status}
                  </span>
                </td>

                <td>
                  <div className="result-cell-text">
                    {row.value}
                  </div>
                </td>

                <td>
                  <div className="result-cell-text">
                    {row.details}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

ResultsTable.propTypes = {
  rows: PropTypes.arrayOf(PropTypes.object),
};

/**
 * Компонент отображает отчёт динамического тестирования.
 *
 * Отчёт представлен сводными карточками, сводкой
 * распределения проверок, детализированной таблицей и исходным
 * текстом JSON с возможностью копирования и сохранения в файл.
 *
 * @param {Object} props
 * @param {Object} [props.result] - Отчёт, полученный от сервиса.
 * @param {Function} props.onBack - Обработчик возврата к форме.
 * @returns {JSX.Element} Разметка отчёта.
 */
function DynamicResultsViewer({
  result = null,
  onBack,
}) {
  const [notice, setNotice] = useState("");

  const rows = useMemo(
    () => flattenResults(result),
    [result]
  );

  const statusStats = useMemo(
    () => buildStatusStats(rows),
    [rows]
  );

  const categoryStats = useMemo(
    () => buildCategoryStats(rows),
    [rows]
  );

  const formattedJson = useMemo(
    () => JSON.stringify(result || {}, null, 2),
    [result]
  );

  /**
   * Копирует текст отчёта в буфер обмена.
   *
   * @returns {Promise<void>}
   */
  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(
        formattedJson
      );

      setNotice(
        "JSON скопирован в буфер обмена."
      );
    } catch (error) {
      console.error(
        "Ошибка копирования:",
        error
      );

      setNotice(
        "Не удалось скопировать JSON. " +
          "Текст отчёта доступен внизу страницы."
      );
    }
  }

  /**
   * Сохраняет отчёт в файл формата JSON.
   *
   * @returns {void}
   */
  function handleDownload() {
    const blob = new Blob([formattedJson], {
      type: "application/json",
    });

    const url = URL.createObjectURL(blob);

    const link = document.createElement("a");

    link.href = url;
    link.download = "dynamic_test_result.json";

    document.body.appendChild(link);

    link.click();

    document.body.removeChild(link);

    URL.revokeObjectURL(url);
  }

  return (
    <div className="dynamic-results-card">
      <div className="dynamic-results-header">
        <h2>Результаты тестирования</h2>

        <div className="dynamic-results-actions">
          <button
            type="button"
            className="dynamic-secondary-button"
            onClick={handleCopy}
          >
            <Copy aria-hidden="true" /> Копировать
          </button>

          <button
            type="button"
            className="dynamic-secondary-button"
            onClick={handleDownload}
          >
            <Download aria-hidden="true" /> Скачать JSON
          </button>

          <button
            type="button"
            className="dynamic-secondary-button"
            onClick={onBack}
          >
            <ArrowLeft aria-hidden="true" /> Назад
          </button>
        </div>
      </div>

      {notice && (
        <div
          className="status-loading"
          role="status"
        >
          {notice}
        </div>
      )}

      {result?.error && <p className="status-error" role="alert">{result.error}</p>}

      {/* Сводная статистика */}
      <SummaryCards result={result} />

      <CheckDistribution statuses={statusStats} categories={categoryStats} />

      {/* Таблица проверок */}
      <ResultsTable rows={rows} />

      {/* Исходный JSON */}
      <div className="dynamic-results-body">
        <pre className="dynamic-json-viewer">
          {formattedJson}
        </pre>
      </div>
    </div>
  );
}

DynamicResultsViewer.propTypes = {
  result: PropTypes.object,
  onBack: PropTypes.func.isRequired,
};

export default DynamicResultsViewer;
