// src/components/dynamic/DynamicTestForm.jsx

import React, { useState } from "react";
import LaunchConfigurations from "../LaunchConfigurations";
import { testingPayload } from "../../services/dynamicTestingApi";
import PropTypes from "prop-types";
import TestCheckSelection, { CHECK_CATALOG } from "./TestCheckSelection";
import QuestionPreparationPanel from "./QuestionPreparationPanel";

/**
 * Компонент отображает форму запуска динамического тестирования.
 *
 * Форма разделена на две вкладки: параметры тестирования
 * (объекты, географические объекты, шаблоны вопросов, режим)
 * и параметры тестируемого ассистента (название, кодовое имя,
 * адрес и токен). Перед отправкой выполняется проверка
 * обязательных полей; при ошибке форма открывает вкладку,
 * на которой находится незаполненное поле.
 *
 * @param {Object} props
 * @param {Function} props.onStart - Обработчик запуска тестирования.
 * @param {boolean} [props.loading] - Признак выполняемого запуска.
 * @returns {JSX.Element} Разметка формы.
 */
function DynamicTestForm({ onStart, loading = false }) {
  const [reviewQuestions, setReviewQuestions] = useState(true);
  const [preparedPlan, setPreparedPlan] = useState(null);
  // Активная вкладка формы: "test" либо "assistant".
  const [activeTab, setActiveTab] =
    useState("test");

  // Параметры тестируемого ассистента.
  const [assistantName, setAssistantName] =
    useState("");

  const [endpointUrl, setEndpointUrl] =
    useState("");

  const [apiToken, setApiToken] = useState("");

  // Параметры тестирования.
  const [objects, setObjects] = useState([]);

  const [geoObjects, setGeoObjects] = useState(
    []
  );

  const [templates, setTemplates] = useState([]);

  const [objectInput, setObjectInput] =
    useState("");

  const [geoObjectInput, setGeoObjectInput] =
    useState("");

  const [templateInput, setTemplateInput] =
    useState("");

  const [mode, setMode] = useState("llm");
  const [savedPlan, setSavedPlan] = useState(null);
  const [formVersion, setFormVersion] = useState(0);
  const [selectedChecks, setSelectedChecks] = useState(CHECK_CATALOG.map(row => row.id));
  const [validationCategories, setValidationCategories] = useState(["textValidation", "imageValidation", "mapValidation", "multiTurnValidation"]);

  // Текст ошибки проверки формы.
  const [validationError, setValidationError] =
    useState("");

  /**
   * Добавляет значение в список, отбрасывая пустые значения
   * и повторы.
   *
   * @param {string} value - Добавляемое значение.
   * @param {Array<string>} items - Текущий список.
   * @param {Function} setItems - Функция обновления списка.
   * @param {Function} setValue - Функция очистки поля ввода.
   * @returns {void}
   */
  function addItem(value, items, setItems, setValue) {
    const trimmed = value.trim();

    if (!trimmed) {
      return;
    }

    if (items.includes(trimmed)) {
      setValue("");

      return;
    }

    setItems([...items, trimmed]);
    setValue("");
  }

  /**
   * Удаляет значение из списка по его позиции.
   *
   * @param {number} index - Позиция удаляемого значения.
   * @param {Array<string>} items - Текущий список.
   * @param {Function} setItems - Функция обновления списка.
   * @returns {void}
   */
  function removeItem(index, items, setItems) {
    setItems(
      items.filter(
        (_, itemIndex) => itemIndex !== index
      )
    );
  }

  /**
   * Вызывает обработчик по нажатию клавиши Enter, не отправляя
   * форму целиком.
   *
   * @param {React.KeyboardEvent} event - Событие клавиатуры.
   * @param {Function} callback - Вызываемый обработчик.
   * @returns {void}
   */
  function handleKeyDown(event, callback) {
    if (event.key === "Enter") {
      event.preventDefault();

      callback();
    }
  }

  /**
   * Проверяет заполнение обязательных полей.
   *
   * @returns {{message: string, tab: string}|null}
   *   Описание первой найденной ошибки либо `null`,
   *   если форма заполнена верно.
   */
  function validate() {
    if (!reviewQuestions && objects.length === 0) {
      return {
        message:
          "Добавьте хотя бы один объект тестирования.",
        tab: "test",
      };
    }

    if (!assistantName.trim()) {
      return {
        message: "Укажите название ассистента.",
        tab: "assistant",
      };
    }

    if (!endpointUrl.trim()) {
      return {
        message: "Укажите адрес API.",
        tab: "assistant",
      };
    }

    return null;
  }

  /**
   * Проверяет форму и передаёт её значения обработчику запуска.
   *
   * @param {React.FormEvent} event - Событие отправки формы.
   * @returns {Promise<void>}
   */
  async function handleSubmit(event) {
    event.preventDefault();

    const validationResult = validate();

    if (validationResult) {
      setValidationError(
        validationResult.message
      );

      setActiveTab(validationResult.tab);

      return;
    }

    setValidationError("");

    if (reviewQuestions && !preparedPlan) {
      setValidationError("Подготовьте вопросы и отметьте, что список проверен."); setActiveTab("test"); return;
    }

    if (!selectedChecks.length) { setValidationError("Выберите хотя бы одну проверку."); setActiveTab("test"); return; }
    if (!validationCategories.length) {
      setValidationError("Выберите хотя бы одну категорию проверок."); setActiveTab("test"); return;
    }
    await onStart(parameters());
  }

  function parameters() {
    return {
      mode,
      validationCategories,
      selectedChecks,

      assistantName,

      endpointUrl,
      apiToken,

      objects: reviewQuestions ? [...new Set(preparedPlan.questions.map((q) => q.object).filter(Boolean))] : objects,
      geoObjects,
      templates,
      ...(reviewQuestions ? { reviewedQuestions: preparedPlan.questions, questionPreparation: preparedPlan.preparation } : {}),
    };
  }

  function configuration() {
    const issue = validate();
    if (issue) {
      setActiveTab(issue.tab);
      throw new Error(issue.message);
    }
    if (reviewQuestions && !preparedPlan) throw new Error("Подготовьте и подтвердите вопросы.");
    if (!selectedChecks.length) throw new Error("Выберите проверки.");
    if (apiToken.trim()) throw new Error("Очистите токен перед сохранением общей конфигурации.");
    return testingPayload(parameters());
  }

  function restore(value) {
    setValidationError("");
    setAssistantName(value.assistant_name);
    setEndpointUrl(value.endpoint_url);
    setApiToken("");
    setMode(value.mode);
    setSelectedChecks(value.selected_checks || CHECK_CATALOG.map(row => row.id));
    setValidationCategories(value.validation_categories);
    setGeoObjects(value.geo_objects);
    setTemplates(value.templates);
    setObjectInput("");
    setGeoObjectInput("");
    setTemplateInput("");
    const dataset = value.question_preparation?.dataset;
    const sourceObjects = dataset?.objects?.map(obj => [obj.name, ...obj.aliases].join(" | "));
    setObjects(sourceObjects || value.objects);
    setReviewQuestions(!!value.reviewed_questions);
    setPreparedPlan(null);
    setSavedPlan(value.reviewed_questions ? value : null);
    setFormVersion(version => version + 1);
    setActiveTab("test");
  }

  /**
   * Формирует поле ввода списка значений с перечнем добавленных
   * элементов.
   *
   * @param {Object} params - Параметры поля.
   * @param {string} params.label - Подпись поля.
   * @param {string} params.placeholder - Текст подсказки.
   * @param {string} params.value - Текущее значение поля ввода.
   * @param {Function} params.setValue - Функция обновления поля.
   * @param {Array<string>} params.items - Добавленные значения.
   * @param {Function} params.setItems - Функция обновления списка.
   * @returns {JSX.Element} Разметка поля ввода списка.
   */
  function renderListInput({
    inputId,
    label,
    placeholder,
    value,
    setValue,
    items,
    setItems,
  }) {
    return (
      <div className="form-group">
        <label htmlFor={inputId}>{label}</label>

        <div className="list-input">
          <input
            id={inputId}
            type="text"
            className="form-input"
            placeholder={placeholder}
            value={value}
            onChange={(event) =>
              setValue(event.target.value)
            }
            onKeyDown={(event) =>
              handleKeyDown(event, () =>
                addItem(
                  value,
                  items,
                  setItems,
                  setValue
                )
              )
            }
          />

          <button
            type="button"
            className="btn btn--primary"
            onClick={() =>
              addItem(
                value,
                items,
                setItems,
                setValue
              )
            }
          >
            Добавить
          </button>
        </div>

        {items.length > 0 && (
          <div className="tags-container">
            {items.map((item, index) => (
              <div
                key={`${item}-${index}`}
                className="tag"
              >
                <span>{item}</span>

                <button
                  type="button"
                  className="tag__remove"
                  aria-label={`Удалить ${item}`}
                  onClick={() =>
                    removeItem(
                      index,
                      items,
                      setItems
                    )
                  }
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="card">
      <h2>
        Параметры запуска
      </h2>

      <LaunchConfigurations kind="testing" build={configuration} restore={restore} disabled={loading} />
      {/* Вкладки формы */}
      <div className="form-tabs">
        <button
          type="button"
          className="form-tab"
          aria-pressed={activeTab === "test"}
          onClick={() => setActiveTab("test")}
        >
          Тестирование
        </button>

        <button
          type="button"
          className="form-tab"
          aria-pressed={activeTab === "assistant"}
          onClick={() =>
            setActiveTab("assistant")
          }
        >
          Ассистент
        </button>
      </div>

      <form
        className="dynamic-form"
        onSubmit={handleSubmit}
      >
        {/* Параметры тестирования */}
        {activeTab === "test" && (
          <>
            <label className="review-toggle"><input type="checkbox" checked={reviewQuestions} onChange={(e) => { setReviewQuestions(e.target.checked); setPreparedPlan(null); setSavedPlan(null); }} /> Подготовить и проверить вопросы перед отправкой</label>
            {renderListInput({
              inputId: "test-objects",
              label: "Объекты тестирования",
              placeholder:
                "Например: Эдельвейс",
              value: objectInput,
              setValue: setObjectInput,
              items: objects,
              setItems: setObjects,
            })}

            {!reviewQuestions && renderListInput({
              inputId: "test-locations",
              label:
                "Географические объекты",
              placeholder:
                "Например: Малое море",
              value: geoObjectInput,
              setValue: setGeoObjectInput,
              items: geoObjects,
              setItems: setGeoObjects,
            })}

            {!reviewQuestions && renderListInput({
              inputId: "test-templates",
              label: "Шаблоны вопросов",
              placeholder:
                "Например: Где произрастает {object}?",
              value: templateInput,
              setValue: setTemplateInput,
              items: templates,
              setItems: setTemplates,
            })}

            <TestCheckSelection value={selectedChecks} onChange={setSelectedChecks} />
          </>
        )}

        {reviewQuestions && <div hidden={activeTab !== "test"}><QuestionPreparationPanel key={formVersion} savedPlan={savedPlan} objects={objects} setObjects={setObjects} onPlanChange={setPreparedPlan} disabled={loading} /></div>}

        {/* Параметры тестируемого ассистента */}
        {activeTab === "assistant" && (
          <>
            <div className="form-group">
              <label htmlFor="assistant-name">
                Название ассистента
              </label>

              <input
                id="assistant-name"
                type="text"
                className="form-input"
                value={assistantName}
                onChange={(event) =>
                  setAssistantName(
                    event.target.value
                  )
                }
              />
            </div>

            <div className="form-group">
              <label htmlFor="endpoint-url">
                Адрес API
              </label>

              <input
                id="endpoint-url"
                type="text"
                className="form-input"
                placeholder="http://localhost:8000/chat"
                value={endpointUrl}
                onChange={(event) =>
                  setEndpointUrl(
                    event.target.value
                  )
                }
              />
              <button type="button" className="dynamic-secondary-button" onClick={() =>
                setEndpointUrl("https://cloud-b.istu.edu/ecoassistant/core-api/search_pipeline")
              }>Подставить адрес ЭкоАссистента</button>
            </div>

            <div className="form-group">
              <label htmlFor="api-token">
                Токен доступа (необязательно)
              </label>

              <input
                id="api-token"
                type="password"
                className="form-input"
                autoComplete="off"
                value={apiToken}
                onChange={(event) =>
                  setApiToken(
                    event.target.value
                  )
                }
              />
            </div>
          </>
        )}

        {/* Сообщение о незаполненных полях */}
        {validationError && (
          <div
            className="status-error"
            role="alert"
          >
            {validationError}
          </div>
        )}

        <button
          type="submit"
          className="btn btn--launch btn--full"
          disabled={loading || (reviewQuestions && !preparedPlan)}
        >
          <span>
            {loading
              ? "Запуск тестирования…"
              : reviewQuestions ? "Отправить выбранные вопросы ЭкоБоту" : "Запустить тестирование"}
          </span>
        </button>
      </form>
    </div>
  );
}

DynamicTestForm.propTypes = {
  onStart: PropTypes.func.isRequired,
  loading: PropTypes.bool,
};

export default DynamicTestForm;
