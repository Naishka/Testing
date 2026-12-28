import React, { useEffect, useRef, useState } from "react";
import { ArrowDownToLine, ChevronLeft, ChevronRight, RefreshCw, Search } from "lucide-react";
import { fetchDynamicSessions, fetchDynamicTestResult } from "../../services/dynamicTestingApi";

const PAGE_SIZE = 8;
const dateFormat = new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" });

const LABELS = {
  pending: "Ожидает запуска",
  running: "Выполняется",
  not_started: "Не запустился",
  rejected: "Не запустился",
  interrupted: "Прерван",
  failed: "Сбой сессии",
  unknown: "Статус неизвестен",
};

function appearance(session) {
  const { status, counts } = session;
  if (status === "pending" || status === "running") return { label: LABELS[status], tone: "live", group: "active" };
  if (status === "failed" || status === "interrupted") return { label: LABELS[status], tone: "danger", group: "failed" };
  if (status !== "completed") {
    return { label: LABELS[status] || LABELS.unknown, tone: "quiet", group: status === "unknown" ? "other" : "failed" };
  }
  if (counts?.failed > 0) {
    const many = counts.failed >= counts.passed;
    return { label: many ? "Много ошибок" : "Есть ошибки", tone: many ? "danger" : "warning", group: "issues" };
  }
  if (counts?.passed > 0) return { label: "Без ошибок", tone: "success", group: "success" };
  return { label: "Без оценки", tone: "quiet", group: "other" };
}

function SessionRow({ session, onOpen, onWatch, onSelectId, disabled, opening }) {
  const { label, tone } = appearance(session);
  const { session_id: id, assistant_name: name, started_at: started, report_saved_at: saved, counts } = session;
  const date = started || saved;
  const isDated = date && !Number.isNaN(Date.parse(date));
  const active = session.status === "pending" || session.status === "running";
  const evaluated = counts ? counts.passed + counts.failed : 0;

  return (
    <li className="session-history-row">
      <div className="session-row-identity">
        <strong>{name || "Сессия тестирования"}</strong>
        {id ? <code>{id}</code> : <small>Session ID не выдан</small>}
      </div>
      <div className="session-row-date">
        {isDated ? <time dateTime={date}>{dateFormat.format(new Date(date))}</time> : <small>Дата неизвестна</small>}
        {!started && isDated && <small>Дата отчёта</small>}
      </div>
      <div className="session-row-outcome">
        <span className={`session-outcome session-outcome--${tone}`}>{label}</span>
        {evaluated > 0 && (
          <small>{counts.unit === "scenarios" ? "Сценарии" : "Проверки"} · Ошибки {counts.failed} из {evaluated}</small>
        )}
        {active && <small>Прогресс {session.progress}%</small>}
      </div>
      <div className="session-row-action">
        {session.has_report ? (
          <button type="button" className="dynamic-secondary-button" disabled={disabled} onClick={() => onOpen(id)}>
            {opening ? "Загрузка…" : "Открыть отчёт"}
          </button>
        ) : active ? (
          <button type="button" className="dynamic-secondary-button" disabled={disabled} onClick={() => onWatch(session)}>Смотреть статус</button>
        ) : (
          <>
            <small>{id ? "Отчёт отсутствует" : session.message}</small>
            {id && <button type="button" className="utility-button" disabled={disabled} onClick={() => onSelectId(id)}>Подставить ID</button>}
          </>
        )}
      </div>
    </li>
  );
}

export default function DynamicSessionHistory({ sessionId, onSessionIdChange, onOpenReport, onWatchSession }) {
  const [history, setHistory] = useState({ sessions: [], database_available: true });
  const [pending, setPending] = useState(true);
  const [historyError, setHistoryError] = useState("");
  const [lookupError, setLookupError] = useState("");
  const [openingId, setOpeningId] = useState("");
  const [revision, setRevision] = useState(0);
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState("all");
  const [page, setPage] = useState(0);
  const requestRef = useRef(null);
  const manualInput = useRef(null);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      setPending(true);
      setHistoryError("");
      try {
        const data = await fetchDynamicSessions(controller.signal);
        if (!controller.signal.aborted && data) setHistory(data);
      } catch {
        if (!controller.signal.aborted) setHistoryError("Не удалось загрузить историю сессий");
      } finally {
        if (!controller.signal.aborted) setPending(false);
      }
    }
    load();
    return () => controller.abort();
  }, [revision]);

  useEffect(() => () => { requestRef.current = null; }, []);

  async function open(id) {
    const trimmed = id.trim();
    if (!trimmed) {
      setLookupError("Введите Session ID");
      manualInput.current?.focus();
      return;
    }
    const request = {};
    requestRef.current = request;
    onSessionIdChange(trimmed);
    setLookupError("");
    setOpeningId(trimmed);
    try {
      const report = await fetchDynamicTestResult(trimmed);
      if (requestRef.current === request) onOpenReport(trimmed, report);
    } catch (error) {
      if (requestRef.current === request) setLookupError(error.message || "Не удалось открыть отчёт");
    } finally {
      if (requestRef.current === request) setOpeningId("");
    }
  }

  function selectId(id) {
    onSessionIdChange(id);
    setLookupError("");
    manualInput.current?.focus();
  }

  const search = query.trim().toLocaleLowerCase("ru");
  const sessions = [...history.sessions, ...(history.attempts || [])].sort(
    (left, right) => (Date.parse(right.started_at || right.report_saved_at) || 0) - (Date.parse(left.started_at || left.report_saved_at) || 0)
  );
  const filtered = sessions.filter((item) => (
    (group === "all" || appearance(item).group === group)
    && (!search || [item.session_id, item.assistant_name].some((value) => value?.toLocaleLowerCase("ru").includes(search)))
  ));
  const currentPage = Math.min(page, Math.max(0, Math.ceil(filtered.length / PAGE_SIZE) - 1));
  const start = currentPage * PAGE_SIZE;

  return (
    <div className="session-history-view">
      <section className="card session-loader-card">
        <h2>Получение результата</h2>
        <form onSubmit={(event) => { event.preventDefault(); open(sessionId); }}>
          <label htmlFor="session-id-input">Session ID</label>
          <div className="session-loader-row">
            <input
              ref={manualInput}
              id="session-id-input"
              type="text"
              value={sessionId}
              onChange={(event) => { onSessionIdChange(event.target.value); setLookupError(""); }}
              placeholder="Введите Session ID"
              className="dynamic-input technical-value"
              autoComplete="off"
              spellCheck={false}
              disabled={Boolean(openingId)}
            />
            <button type="submit" className="dynamic-submit-button" disabled={Boolean(openingId)}>
              <ArrowDownToLine aria-hidden="true" /> Загрузить
            </button>
          </div>
          {lookupError && <p className="status-error" role="alert">{lookupError}</p>}
        </form>
      </section>
      <section className="card session-history-card" aria-labelledby="session-history-title" aria-busy={pending}>
        <div className="session-history-heading">
          <div>
            <h2 id="session-history-title">История тестирования</h2>
            <p>Выберите сессию, чтобы открыть отчёт или посмотреть статус</p>
          </div>
          <button type="button" className="dynamic-secondary-button" disabled={pending} onClick={() => setRevision((value) => value + 1)}>
            <RefreshCw aria-hidden="true" /> Обновить
          </button>
        </div>
        <div className="session-history-filters">
          <label className="session-search">
            <span className="visually-hidden">Поиск по истории</span>
            <Search aria-hidden="true" />
            <input
              className="form-input"
              placeholder="Session ID или ассистент"
              value={query}
              onChange={(event) => { setQuery(event.target.value); setPage(0); }}
            />
          </label>
          <label>
            <span className="visually-hidden">Фильтр по статусу</span>
            <select className="form-select" value={group} onChange={(event) => { setGroup(event.target.value); setPage(0); }}>
              <option value="all">Все статусы</option>
              <option value="active">Активные</option>
              <option value="success">Без ошибок</option>
              <option value="issues">С ошибками в проверках</option>
              <option value="failed">Сбои и незапущенные</option>
              <option value="other">Без оценки</option>
            </select>
          </label>
        </div>
        {historyError && <p className="status-error" role="alert">{historyError}</p>}
        {!history.database_available && <p className="status-loading" role="status">База недоступна. Показаны доступные отчёты и запуски</p>}
        {filtered.length ? (
          <>
            <ul className="session-history-list">
              {filtered.slice(start, start + PAGE_SIZE).map((item) => (
                <SessionRow
                  key={item.session_id || item.attempt_id}
                  session={item}
                  onOpen={open}
                  onWatch={onWatchSession}
                  onSelectId={selectId}
                  disabled={Boolean(openingId)}
                  opening={Boolean(openingId) && openingId === item.session_id}
                />
              ))}
            </ul>
            <div className="session-history-pagination">
              <span aria-live="polite">{start + 1}–{Math.min(start + PAGE_SIZE, filtered.length)} из {filtered.length}</span>
              {filtered.length > PAGE_SIZE && (
                <div>
                  <button type="button" className="dynamic-secondary-button" aria-label="Предыдущая страница" disabled={start === 0} onClick={() => setPage(currentPage - 1)}><ChevronLeft aria-hidden="true" /></button>
                  <button type="button" className="dynamic-secondary-button" aria-label="Следующая страница" disabled={start + PAGE_SIZE >= filtered.length} onClick={() => setPage(currentPage + 1)}><ChevronRight aria-hidden="true" /></button>
                </div>
              )}
            </div>
          </>
        ) : !historyError && (
          <p className="session-history-empty" role="status">
            {pending ? "Загрузка истории…" : sessions.length ? "По этим условиям ничего не найдено" : "В истории пока нет сессий"}
          </p>
        )}
        {filtered.some((item) => item.status === "completed" && item.counts?.failed > 0) && (
          <small className="session-history-note">«Много ошибок» — не меньше половины оценённых проверок или сценариев завершились ошибкой</small>
        )}
      </section>
    </div>
  );
}
