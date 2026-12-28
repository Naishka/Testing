// src/components/dynamic/DynamicTestStatus.jsx

import React from "react";
import PropTypes from "prop-types";
import { ArrowLeft } from "lucide-react";

/**
 * Компонент отображения статуса выполнения динамического тестирования.
 *
 * @param {Object} props
 * @param {string} props.sessionId - Идентификатор сессии тестирования.
 * @param {string} props.status - Текущий статус (pending, running, completed, failed).
 * @param {number} props.progress - Прогресс выполнения в процентах.
 * @param {boolean} props.loading - Признак активной загрузки.
 * @param {string} props.error - Текст ошибки.
 * @param {Function} props.onBack - Обработчик возврата к форме.
 *
 * @returns {JSX.Element}
 */
function DynamicTestStatus({
  sessionId = "",
  status = "pending",
  progress = 0,
  loading = false,
  error = "",
  onBack,
}) {
  /**
   * Возвращает CSS-класс для цветового оформления статуса.
   *
   * @returns {string}
   */
  function getStatusClass() {
    switch (status) {
      case "completed":
        return "status-success";

      case "failed":
        return "status-failed";

      case "running":
        return "status-running";

      default:
        return "status-pending";
    }
  }

  /**
   * Возвращает русское название статуса.
   *
   * @returns {string}
   */
  function getStatusLabel() {
    switch (status) {
      case "pending":
        return "Ожидание";

      case "running":
        return "Выполняется";

      case "completed":
        return "Завершено";

      case "failed":
        return "Ошибка";

      default:
        return status || "Ожидание";
    }
  }

  return (
    <div className="card dynamic-status-card">
      {/* Заголовок */}
      <div className="dynamic-status-header">
        <h2>Статус тестирования</h2>

        <button
          type="button"
          className="dynamic-secondary-button"
          onClick={onBack}
        >
          <ArrowLeft aria-hidden="true" /> Назад
        </button>
      </div>

      {/* Session ID */}
      <div className="status-block">
        <span className="status-label">
          Session ID
        </span>

        <code className="session-id">
          {sessionId || "-"}
        </code>
      </div>

      {/* Статус */}
      <div className="status-block">
        <span className="status-label">
          Текущий статус
        </span>

        <span
          className={`status-badge ${getStatusClass()}`}
        >
          {getStatusLabel()}
        </span>
      </div>

      {/* Прогресс */}
      <div className="status-block">
        <span className="status-label">
          Прогресс выполнения
        </span>

        <span className="progress-text">
          {progress}%
        </span>

        <progress aria-label="Прогресс тестирования" value={Math.max(0, Math.min(progress, 100))} max="100" />
      </div>

      {/* Сообщение о загрузке */}
      {loading && (
        <div className="status-loading">
          Выполняется тестирование...
        </div>
      )}

      {/* Ошибка */}
      {error && (
        <div className="status-error">
          Ошибка: {error}
        </div>
      )}
    </div>
  );
}

DynamicTestStatus.propTypes = {
  sessionId: PropTypes.string,
  status: PropTypes.string,
  progress: PropTypes.number,
  loading: PropTypes.bool,
  error: PropTypes.string,
  onBack: PropTypes.func.isRequired,
};

export default DynamicTestStatus;