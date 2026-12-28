// src/pages/DynamicTestingPage.jsx

import React, { useEffect, useRef, useState } from "react";

import DynamicTestForm from "../components/dynamic/DynamicTestForm";
import DynamicTestStatus from "../components/dynamic/DynamicTestStatus";
import DynamicResultsViewer from "../components/dynamic/DynamicResultsViewer";
import DynamicSessionHistory from "../components/dynamic/DynamicSessionHistory";

import {
  startDynamicTest,
  fetchLaunchAttempt,
  getDynamicTestStatus,
  fetchDynamicTestResult,
} from "../services/dynamicTestingApi";

/**
 * Интервал опроса состояния сессии, миллисекунды.
 *
 * @type {number}
 */
const POLL_INTERVAL_MS = 2000;

/**
 * Компонент страницы динамического тестирования.
 *
 * Страница объединяет три экрана: форму запуска сессии, экран
 * состояния с опросом сервиса и экран отчёта. Отдельная вкладка
 * позволяет загрузить готовый отчёт по идентификатору сессии.
 *
 * @returns {JSX.Element} Разметка страницы.
 */
function DynamicTestingPage() {
  // Активная вкладка: "start" либо "result".
  const [activeTab, setActiveTab] =
    useState("start");

  // Активный экран: "form", "status" либо "results".
  const [activeView, setActiveView] =
    useState("form");

  const [sessionId, setSessionId] = useState("");

  const [manualSessionId, setManualSessionId] =
    useState("");

  const [status, setStatus] = useState("pending");

  const [progress, setProgress] = useState(0);

  const [result, setResult] = useState(null);

  const [loading, setLoading] = useState(false);

  const [error, setError] = useState("");

  // Идентификатор отложенного опроса состояния сессии.
  const pollTimerRef = useRef(null);
  const unconfirmedLaunch = useRef(null);

  /**
   * Запускает сессию тестирования и переходит к экрану состояния.
   *
   * @param {Object} formData - Параметры запуска, собранные формой.
   * @returns {Promise<void>}
   */
  async function handleSubmit(formData) {
    const payload = JSON.stringify(formData);
    const attemptId = unconfirmedLaunch.current?.payload === payload
      ? unconfirmedLaunch.current.id
      : window.crypto.randomUUID();
    try {
      setLoading(true);

      setError("");
      setResult(null);
      setSessionId("");

      setStatus("pending");
      setProgress(0);

      let newSessionId;
      try {
        newSessionId = await startDynamicTest({ ...formData, attemptId });
      } catch (failure) {
        if (failure.status && failure.status < 500 && failure.status !== 409) {
          unconfirmedLaunch.current = null;
          throw failure;
        }
        const attempt = await fetchLaunchAttempt(attemptId).catch(() => null);
        if (attempt?.status === "rejected") {
          unconfirmedLaunch.current = null;
          throw new Error(attempt.message);
        }
        if (attempt?.status !== "accepted") {
          unconfirmedLaunch.current = { id: attemptId, payload };
          throw new Error("Запуск не подтверждён. Повтор с теми же параметрами проверит эту же попытку.");
        }
        newSessionId = attempt.session_id;
      }

      unconfirmedLaunch.current = null;
      setSessionId(newSessionId);
      setManualSessionId(newSessionId);
      setActiveView("status");
    } catch (err) {
      setStatus("failed");
      setError(err.message || "Ошибка запуска тестирования");
      setActiveView("status");
    } finally {
      setLoading(false);
    }
  }

  function handleOpenReport(id, report) {
    setSessionId(id);
    setResult(report);
    setActiveView("results");
  }

  function handleWatchSession(session) {
    setSessionId(session.session_id);
    setManualSessionId(session.session_id);
    setStatus(session.status);
    setProgress(session.progress);
    setError("");
    setActiveView("status");
  }

  function handleBack() {
    setActiveView("form");
    setLoading(false);
    setError("");
  }

  function selectTab(tab) {
    if (tab === activeTab) return;
    setActiveTab(tab);
    handleBack();
  }

  /**
   * Опрашивает состояние сессии, пока она не завершится.
   *
   * Опрос прекращается при уходе с экрана состояния: обработчик
   * очистки снимает отложенный вызов и запрещает запись
   * результатов запроса в состояние компонента.
   */
  useEffect(() => {
    if (activeView !== "status" || !sessionId) {
      return undefined;
    }

    let cancelled = false;

    /**
     * Выполняет один цикл опроса состояния сессии.
     *
     * @returns {Promise<void>}
     */
    async function checkStatus() {
      try {
        const data =
          await getDynamicTestStatus(sessionId);

        if (cancelled) {
          return;
        }

        setStatus(data?.status || "pending");
        setProgress(data?.progress || 0);

        if (data?.status === "completed") {
          try {
            setLoading(true);

            const jsonResult =
              await fetchDynamicTestResult(
                sessionId
              );

            if (cancelled) {
              return;
            }

            setResult(jsonResult);
            setActiveView("results");
          } catch (err) {
            if (!cancelled) {
              setError(
                err.message ||
                  "Ошибка получения результатов"
              );
            }
          } finally {
            if (!cancelled) {
              setLoading(false);
            }
          }

          return;
        }

        if (data?.status === "failed") {
          setError(
            "Тестирование завершилось с ошибкой"
          );

          return;
        }

        pollTimerRef.current = setTimeout(
          checkStatus,
          POLL_INTERVAL_MS
        );
      } catch (err) {
        if (!cancelled) {
          setError(
            err.message ||
              "Ошибка получения статуса"
          );
        }
      }
    }

    checkStatus();

    return () => {
      cancelled = true;

      if (pollTimerRef.current) {
        clearTimeout(pollTimerRef.current);

        pollTimerRef.current = null;
      }
    };
  }, [activeView, sessionId]);

  return (
    <main className="dynamic-testing-page">
      <header className="page-heading">
        <h1>Тестирование ВА</h1>
        <p>Подготовьте вопросы, выберите проверки и проверьте ответы ассистента.</p>
      </header>
      {/* Вкладки */}
      <div className="dynamic-tabs" aria-label="Работа с тестированием">
        <button
          type="button"
          className="dynamic-tab"
          aria-pressed={activeTab === "start"}
          onClick={() => selectTab("start")}
        >
          Запуск тестирования
        </button>

        <button
          type="button"
          className="dynamic-tab"
          aria-pressed={activeTab === "result"}
          onClick={() => selectTab("result")}
        >
          Получение результата
        </button>
      </div>

      <div hidden={activeTab !== "start" || activeView !== "form"}>
        <DynamicTestForm loading={loading} onStart={handleSubmit} />
      </div>

      {activeTab === "result" && activeView === "form" && (
        <DynamicSessionHistory
          sessionId={manualSessionId}
          onSessionIdChange={setManualSessionId}
          onOpenReport={handleOpenReport}
          onWatchSession={handleWatchSession}
        />
      )}

      {/* Экран состояния сессии */}
      {activeView === "status" && (
        <DynamicTestStatus
          sessionId={sessionId}
          status={status}
          progress={progress}
          loading={loading}
          error={error}
          onBack={handleBack}
        />
      )}

      {/* Экран отчёта */}
      {activeView === "results" && (
        <DynamicResultsViewer
          result={result}
          onBack={handleBack}
        />
      )}
    </main>
  );
}

export default DynamicTestingPage;
