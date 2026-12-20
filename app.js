"use strict";

const FORECAST_PATHS = window.location.pathname.includes("/site/")
  ? ["../data/current_forecast.json", "data/current_forecast.json"]
  : ["data/current_forecast.json", "../data/current_forecast.json"];
const FORECAST_DAY_COUNT = 14;
const STALE_AFTER_HOURS = 12;
const MODEL_PATH = "operation_models.json";
const GA_MEASUREMENT_ID = "G-JT5KG0WJR9";
const ANALYTICS_CONSENT_KEY = "sakai-ga4-analytics-consent-v1";
const MODEL_FEATURE_COLUMNS = [
  "precipitation_sum_mm",
  "precipitation_hours",
  "temperature_2m_mean_c",
  "temperature_2m_max_c",
  "wind_speed_10m_max_kmh",
  "wind_gusts_10m_max_kmh",
  "wind_direction_sin",
  "wind_direction_cos",
  "weather_code",
];
const EXPECTATION_LABELS = {
  high: "高め",
  medium: "中程度",
  low: "低め",
  unavailable: "算出不可",
};

window.dataLayer = window.dataLayer || [];
let analyticsConsentGranted = false;
let googleTagLoaded = false;
let forecastViewObserver;
const forecastViewTimers = new WeakMap();
const viewedForecastCards = new WeakSet();

window.gtag = function () {
  window.dataLayer.push(arguments);
};

const WEATHER_LABELS = {
  0: ["快晴", "☀️"],
  1: ["おおむね晴れ", "🌤️"],
  2: ["晴れ時々くもり", "⛅"],
  3: ["くもり", "☁️"],
  45: ["霧", "🌫️"],
  48: ["着氷性の霧", "🌫️"],
  51: ["弱い霧雨", "🌦️"],
  53: ["霧雨", "🌦️"],
  55: ["強い霧雨", "🌧️"],
  56: ["弱い着氷性の霧雨", "🌧️"],
  57: ["強い着氷性の霧雨", "🌧️"],
  61: ["弱い雨", "🌧️"],
  63: ["雨", "🌧️"],
  65: ["強い雨", "🌧️"],
  66: ["弱い着氷性の雨", "🌧️"],
  67: ["強い着氷性の雨", "🌧️"],
  71: ["弱い雪", "🌨️"],
  73: ["雪", "🌨️"],
  75: ["強い雪", "❄️"],
  77: ["雪あられ", "🌨️"],
  80: ["弱いにわか雨", "🌦️"],
  81: ["にわか雨", "🌧️"],
  82: ["強いにわか雨", "🌧️"],
  85: ["弱いにわか雪", "🌨️"],
  86: ["強いにわか雪", "❄️"],
  95: ["雷雨", "⛈️"],
  96: ["ひょうを伴う雷雨", "⛈️"],
  99: ["強いひょうを伴う雷雨", "⛈️"],
};

const elements = {
  calendar: document.querySelector("#outlook-calendar"),
  calendarGrid: document.querySelector("#calendar-grid"),
  emptyState: document.querySelector("#empty-state"),
  errorState: document.querySelector("#error-state"),
  forecastCount: document.querySelector("#forecast-count"),
  forecastList: document.querySelector("#forecast-list"),
  modelDetailsList: document.querySelector("#model-details-list"),
  modelWarningSummary: document.querySelector("#model-warning-summary"),
  retryForecast: document.querySelector("#retry-forecast"),
  staleNotice: document.querySelector("#stale-notice"),
  updatedAt: document.querySelector("#updated-at"),
  weekendFilter: document.querySelector("#weekend-filter"),
};

function trackFunnelEvent(event, parameters) {
  if (!analyticsConsentGranted) {
    return;
  }
  window.gtag("event", event, parameters);
}

function formatPercent(value) {
  return `${formatNumber(value * 100, 1)}%`;
}

function loadGoogleTag() {
  if (googleTagLoaded) {
    return;
  }
  googleTagLoaded = true;
  window.gtag("js", new Date());
  window.gtag("config", GA_MEASUREMENT_ID);
  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${GA_MEASUREMENT_ID}`;
  script.addEventListener("error", () => {
    googleTagLoaded = false;
    console.error("Could not load Google Analytics.");
  });
  document.head.append(script);
}

function saveAnalyticsConsent(granted) {
  analyticsConsentGranted = granted;
  try {
    window.localStorage.setItem(
      ANALYTICS_CONSENT_KEY,
      granted ? "granted" : "denied",
    );
  } catch (error) {
    console.error("Could not save analytics consent:", error);
  }
}

function initializeAnalyticsConsent() {
  const banner = document.querySelector("#analytics-consent");
  const acceptButton = document.querySelector("#analytics-accept");
  const rejectButton = document.querySelector("#analytics-reject");
  const settingsButton = document.querySelector("#analytics-settings");

  let savedConsent;
  try {
    savedConsent = window.localStorage.getItem(ANALYTICS_CONSENT_KEY);
  } catch (error) {
    console.error("Could not read analytics consent:", error);
  }

  analyticsConsentGranted = savedConsent === "granted";
  banner.hidden = savedConsent === "granted" || savedConsent === "denied";
  if (analyticsConsentGranted) {
    loadGoogleTag();
  }

  acceptButton.addEventListener("click", () => {
    saveAnalyticsConsent(true);
    banner.hidden = true;
    loadGoogleTag();
    observeForecastViews(getTokyoDateString());
  });
  rejectButton.addEventListener("click", () => {
    const shouldReload = googleTagLoaded;
    saveAnalyticsConsent(false);
    banner.hidden = true;
    if (shouldReload) {
      window.location.reload();
    }
  });
  settingsButton.addEventListener("click", () => {
    banner.hidden = false;
    acceptButton.focus();
  });
  if (analyticsConsentGranted) {
    observeForecastViews(getTokyoDateString());
  }
}

function getTokyoDateString(date = new Date()) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Tokyo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(date);
  const values = Object.fromEntries(parts.map(({ type, value }) => [type, value]));
  return `${values.year}-${values.month}-${values.day}`;
}

function addDays(dateString, days) {
  const date = new Date(`${dateString}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function parseDate(dateString) {
  return new Date(`${dateString}T12:00:00+09:00`);
}

function formatForecastDate(dateString) {
  return new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo",
    month: "numeric",
    day: "numeric",
    weekday: "short",
  }).format(parseDate(dateString));
}

function formatSnapshotTime(timestamp) {
  const date = new Date(timestamp);
  if (!Number.isFinite(date.getTime())) {
    return "更新時刻を確認できません";
  }
  return new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo",
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function formatNumber(value, digits = 0) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "—";
  }
  return new Intl.NumberFormat("ja-JP", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

function getWeatherLabel(weatherCode) {
  return WEATHER_LABELS[weatherCode] ?? ["天気情報なし", "❔"];
}

function validateModel(model, lead) {
  const featureCount = MODEL_FEATURE_COLUMNS.length;
  const numericArrays = [
    model?.standardization?.mean,
    model?.standardization?.scale,
    model?.coefficients,
  ];
  if (
    model?.schema_version !== "1.1.0" ||
    model.model_type !== "logistic_regression" ||
    model.threshold !== 0.5 ||
    model.expectation_score_bands?.high_max_cancellation_score !== 0.4 ||
    model.expectation_score_bands?.low_min_cancellation_score !== 0.6 ||
    JSON.stringify(model.feature_columns) !==
      JSON.stringify(MODEL_FEATURE_COLUMNS) ||
    numericArrays.some(
      (values) =>
        !Array.isArray(values) ||
        values.length !== featureCount ||
        values.some((value) => typeof value !== "number" || !Number.isFinite(value)),
    ) ||
    model.standardization.scale.some((value) => value <= 0) ||
    typeof model.intercept !== "number" ||
    !Number.isFinite(model.intercept) ||
    model.training_data?.forecast_model !== "ecmwf_ifs" ||
    model.training_data?.lead_days_nominal !== lead ||
    model.validation?.lead_days_nominal !== lead ||
    [
      model.validation?.metrics?.accuracy,
      model.validation?.metrics?.false_negative_rate_cancelled,
      model.validation?.baseline_metrics?.accuracy,
    ].some((value) => !Number.isFinite(value) || value < 0 || value > 1)
  ) {
    throw new Error("Operation prediction model does not match the expected format");
  }
  return model;
}

function validateModels(bundle) {
  if (
    bundle?.schema_version !== "1.0.0" ||
    !bundle.models ||
    Object.keys(bundle.models).length !== FORECAST_DAY_COUNT
  ) {
    throw new Error("Operation model bundle does not match the expected format");
  }
  for (let lead = 1; lead <= FORECAST_DAY_COUNT; lead += 1) {
    validateModel(bundle.models[lead], lead);
  }
  return bundle;
}

function getForecastModelLead(record, snapshot) {
  if (
    typeof snapshot.forecast_run_time !== "string" ||
    !/(Z|[+-]\d{2}:\d{2})$/.test(snapshot.forecast_run_time)
  ) {
    return null;
  }
  const run = Date.parse(snapshot.forecast_run_time);
  const start = Date.parse(`${record.valid_date}T00:00:00+09:00`);
  const hours = (start - run) / 3_600_000;
  if (
    snapshot.model !== "ecmwf_ifs" ||
    record.valid_hour_count !== 24 ||
    !Number.isFinite(hours) ||
    record.forecast_lead_time_hours_start !== hours
  ) {
    return null;
  }
  const lead = Math.ceil((hours - 3) / 24);
  return lead >= 1 && lead <= FORECAST_DAY_COUNT ? lead : null;
}

function getModelFeatures(record) {
  const weather = record.weather ?? {};
  const direction = weather.wind_direction_10m_circular_mean_deg;
  if (typeof direction !== "number" || !Number.isFinite(direction)) {
    return null;
  }
  const radians = (direction * Math.PI) / 180;
  const values = [
    weather.precipitation_sum_mm,
    weather.precipitation_hours,
    weather.temperature_2m_mean_c,
    weather.temperature_2m_max_c,
    weather.wind_speed_10m_max_kmh,
    weather.wind_gusts_10m_max_kmh,
    Math.sin(radians),
    Math.cos(radians),
    weather.weather_code,
  ];
  return values.every(
    (value) => typeof value === "number" && Number.isFinite(value),
  )
    ? values
    : null;
}

function getOperationPrediction(record, models, snapshot) {
  const lead = getForecastModelLead(record, snapshot);
  const model = lead === null ? null : models.models[lead];
  if (!model) {
    return {
      label: "算出不可",
      explanation: "予報のリード時間に対応するモデルを確認できません",
      expectation: "unavailable",
      modelLead: null,
    };
  }
  const features = getModelFeatures(record);
  if (!features) {
    return {
      label: "算出不可",
      explanation: "予測に必要な気象予報値が不足しています",
      expectation: "unavailable",
      modelLead: lead,
    };
  }

  let score = model.intercept;
  for (let index = 0; index < features.length; index += 1) {
    const standardized =
      (features[index] - model.standardization.mean[index]) /
      model.standardization.scale[index];
    score += standardized * model.coefficients[index];
  }
  const cancellationScore =
    score >= 0
      ? 1 / (1 + Math.exp(-score))
      : Math.exp(score) / (1 + Math.exp(score));
  const expectation =
    cancellationScore < model.expectation_score_bands.high_max_cancellation_score
      ? "high"
      : cancellationScore >=
          model.expectation_score_bands.low_min_cancellation_score
        ? "low"
        : "medium";
  const explanations = {
    high: "試験モデルのスコアは、相対的に開催側へ傾いています",
    medium: "試験モデルのスコアは判定境界付近です",
    low: "試験モデルのスコアは、相対的に運休側へ傾いています",
  };
  return {
    label: EXPECTATION_LABELS[expectation],
    explanation: explanations[expectation],
    expectation,
    modelLead: lead,
  };
}

function getLeadDays(validDate, today) {
  return Math.round(
    (Date.parse(`${validDate}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) /
      86_400_000,
  );
}

function getLeadLabel(validDate, today) {
  const leadDays = getLeadDays(validDate, today);
  return leadDays === 0 ? "今日" : `${leadDays}日先`;
}

function createMetric(label, value, unit, digits = 0) {
  const wrapper = document.createElement("div");
  const term = document.createElement("dt");
  const description = document.createElement("dd");
  term.textContent = label;
  description.append(
    document.createTextNode(formatNumber(value, digits)),
    document.createElement("small"),
  );
  description.lastChild.textContent = unit;
  wrapper.append(term, description);
  return wrapper;
}

function windMetersPerSecond(value) {
  return typeof value === "number" && Number.isFinite(value) ? value / 3.6 : null;
}

function createCalendarDay(validDate, record, today, models, snapshot, onSelect) {
  const prediction = record
    ? getOperationPrediction(record, models, snapshot)
    : { label: "データなし", expectation: "unavailable" };
  const button = document.createElement("button");
  button.type = "button";
  button.className = `calendar-day expectation-${prediction.expectation}`;
  button.dataset.validDate = validDate;
  button.setAttribute("aria-pressed", "false");
  button.setAttribute(
    "aria-label",
    `${formatForecastDate(validDate)} ${record ? `飛ぶ期待度：${prediction.label}` : "予報データなし"}`,
  );
  button.addEventListener("click", () => {
    trackFunnelEvent("forecast_date_selected", {
      target_date: validDate,
      lead_days: getLeadDays(validDate, today),
      source: "calendar",
    });
    onSelect(validDate);
  });

  const date = document.createElement("span");
  date.className = "calendar-date";
  date.textContent = formatForecastDate(validDate);
  const lead = document.createElement("span");
  lead.className = "calendar-lead";
  lead.textContent = getLeadLabel(validDate, today);
  const result = document.createElement("strong");
  result.textContent = prediction.label;
  button.append(date, lead, result);
  return button;
}

function createCard(record, today, models, snapshot) {
  const weather = record.weather ?? {};
  const [weatherDescription, weatherIcon] = getWeatherLabel(weather.weather_code);
  const prediction = getOperationPrediction(record, models, snapshot);
  const article = document.createElement("article");
  article.className = "forecast-card";
  article.id = `date-${record.valid_date}`;
  article.dataset.validDate = record.valid_date;

  const top = document.createElement("div");
  top.className = "card-top";
  const date = document.createElement("div");
  date.className = "card-date";
  const dateNumber = document.createElement("span");
  dateNumber.className = "date-number";
  dateNumber.textContent = formatForecastDate(record.valid_date);
  date.append(dateNumber);
  const lead = document.createElement("span");
  lead.className = "lead-tag";
  lead.textContent = getLeadLabel(record.valid_date, today);
  top.append(date, lead);

  const outlookPanel = document.createElement("div");
  outlookPanel.className = [
    "outlook",
    `expectation-${prediction.expectation}`,
  ]
    .filter(Boolean)
    .join(" ");
  const icon = document.createElement("span");
  icon.className = "weather-icon";
  icon.setAttribute("aria-hidden", "true");
  icon.textContent = weatherIcon;
  const outlookText = document.createElement("div");
  const label = document.createElement("span");
  label.className = "outlook-label";
  label.textContent = "飛ぶ期待度";
  const result = document.createElement("strong");
  result.textContent = prediction.label;
  outlookText.append(label, result);
  outlookPanel.append(icon, outlookText);

  const summary = document.createElement("p");
  summary.className = "weather-description";
  summary.textContent = weatherDescription;

  const metrics = document.createElement("dl");
  metrics.className = "weather-metrics";
  metrics.append(
    createMetric("最大風速（地上10m）", windMetersPerSecond(weather.wind_speed_10m_max_kmh), "m/s", 1),
    createMetric("最大突風（地上10m）", windMetersPerSecond(weather.wind_gusts_10m_max_kmh), "m/s", 1),
    createMetric("降水量", weather.precipitation_sum_mm, "mm", 1),
  );

  const details = document.createElement("details");
  details.className = "card-detail";
  const detailSummary = document.createElement("summary");
  detailSummary.textContent = "予測と天気の詳しい情報";
  const detailCopy = document.createElement("p");
  detailCopy.className = "detail-copy";
  const selectedModel =
    prediction.modelLead === null ? null : models.models[prediction.modelLead];
  const leadNotice = selectedModel
    ? `名目${prediction.modelLead}日前モデルの00 UTC予報による過去検証は正答率${formatPercent(selectedModel.validation.metrics.accuracy)}、運休見逃し率${formatPercent(selectedModel.validation.metrics.false_negative_rate_cancelled)}です。現在の予報run時刻が異なる場合の精度は未検証です。`
    : "";
  detailCopy.textContent =
    `${prediction.explanation}。${leadNotice}` +
    "期待度はモデルの相対的なスコア区分で、開催確率ではありません。" +
    "風速・突風は地上10mの予報値で、公式の運行基準や現地判断を示すものではありません。";
  const detailedMetrics = document.createElement("dl");
  detailedMetrics.className = "weather-metrics detail-metrics";
  detailedMetrics.append(
    createMetric("最高気温", weather.temperature_2m_max_c, "°C", 1),
    createMetric("雨の時間", weather.precipitation_hours, "時間"),
  );
  details.append(detailSummary, detailCopy, detailedMetrics);

  const action = document.createElement("div");
  action.className = "card-action";
  const actionStep = document.createElement("span");
  actionStep.className = "action-step";
  actionStep.textContent = "最終確認は公式サイトで";
  const officialLink = document.createElement("a");
  officialLink.className = "official-card-cta";
  officialLink.href = "https://osaka-balloon.jp/";
  officialLink.target = "_blank";
  officialLink.rel = "noopener noreferrer";
  officialLink.setAttribute(
    "aria-label",
    `${formatForecastDate(record.valid_date)}の運行情報を公式サイトで確認`,
  );
  officialLink.append(
    document.createTextNode("公式情報を確認"),
    Object.assign(document.createElement("span"), {
      textContent: "↗",
      ariaHidden: "true",
    }),
  );
  officialLink.addEventListener("click", () => {
    trackFunnelEvent("official_site_click", {
      target_date: record.valid_date,
      lead_days: getLeadDays(record.valid_date, today),
    });
  });
  const actionNote = document.createElement("p");
  actionNote.className = "action-note";
  actionNote.textContent =
    "この予測は運行を保証しません。予約・運行情報は公式サイトでご確認ください。";
  action.append(actionStep, officialLink, actionNote);

  article.append(top, outlookPanel, summary, metrics, details, action);
  return article;
}

function validateSnapshot(snapshot) {
  if (
    !snapshot ||
    !Array.isArray(snapshot.records) ||
    typeof snapshot.fetched_at !== "string"
  ) {
    throw new Error("Forecast snapshot does not match the expected format");
  }
  return snapshot;
}

async function fetchSnapshot() {
  let lastError;
  for (const path of FORECAST_PATHS) {
    try {
      const response = await fetch(path, { cache: "no-store" });
      if (!response.ok) {
        throw new Error(`Forecast request failed with status ${response.status}`);
      }
      return validateSnapshot(await response.json());
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError ?? new Error("Forecast data could not be loaded");
}

async function fetchModel() {
  const response = await fetch(MODEL_PATH, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Operation model request failed with status ${response.status}`);
  }
  return validateModels(await response.json());
}

function renderModelDisclosure(models) {
  const metrics = models.models[13].validation.metrics;
  const baseline = models.models[13].validation.baseline_metrics;
  elements.modelWarningSummary.textContent =
    `13日前モデルの過去検証は正答率${formatPercent(metrics.accuracy)} ` +
    `（運休割合ベースライン${formatPercent(baseline.accuracy)}）。` +
    `実際に運休した日の${formatPercent(metrics.false_negative_rate_cancelled)}を` +
    "開催側に誤判定しています。";

  const details = [
    "予報の対象日までの時間に最も近い1〜14日前モデルを使用します。同距離の場合は短いリードのモデルを選びます。",
    "モデルは00 UTCに初期化された予報で学習・検証しており、他の時刻のrunへの適用精度は未検証です。",
    "各日を選ぶと、使用モデルの過去検証結果を確認できます。対応するモデルがない場合は算出不可と表示します。",
    "運行ラベルには予約カレンダーの表示から推定した値を含み、確定した運行実績ではありません。",
    "出力スコアは確率として較正されていません。推定を運行保証や安全判断に使わず、公式発表を確認してください。",
  ];
  elements.modelDetailsList.replaceChildren(
    ...details.map((text) => {
      const item = document.createElement("li");
      item.textContent = text;
      return item;
    }),
  );
}

function updateFreshness(snapshot) {
  const fetchedAt = new Date(snapshot.fetched_at);
  const runTime = snapshot.forecast_run_time
    ? ` · 予報モデルrun ${formatSnapshotTime(snapshot.forecast_run_time)}`
    : "";
  elements.updatedAt.textContent =
    `予報取得 ${formatSnapshotTime(snapshot.fetched_at)}（日本時間）${runTime}`;
  const ageHours = (Date.now() - fetchedAt.getTime()) / 3_600_000;
  elements.staleNotice.hidden =
    Number.isFinite(ageHours) && ageHours <= STALE_AFTER_HOURS;
}

function renderForecasts(snapshot, models) {
  const today = getTokyoDateString();
  const dates = Array.from({ length: FORECAST_DAY_COUNT }, (_, index) =>
    addDays(today, index + 1),
  );
  const records = new Map(
    snapshot.records
      .filter(
        (record) =>
          typeof record.valid_date === "string" &&
          dates.includes(record.valid_date) &&
          record.valid_hour_count === 24,
      )
      .map((record) => [record.valid_date, record]),
  );

  function selectDate(validDate) {
    const record = records.get(validDate);
    elements.calendarGrid.querySelectorAll(".calendar-day").forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.validDate === validDate));
    });
    elements.forecastList.querySelectorAll(".forecast-card").forEach((card) => {
      forecastViewObserver?.unobserve(card);
      const timeoutId = forecastViewTimers.get(card);
      if (timeoutId !== undefined) {
        window.clearTimeout(timeoutId);
        forecastViewTimers.delete(card);
      }
    });
    elements.forecastList.replaceChildren();
    elements.emptyState.hidden = Boolean(record);
    if (record) {
      elements.forecastList.append(createCard(record, today, models, snapshot));
      if (analyticsConsentGranted) {
        observeForecastViews(today);
      }
    } else {
      elements.emptyState.textContent =
        `${formatForecastDate(validDate)}の予報データがありません。予測できないことは運休を意味しません。公式情報をご確認ください。`;
    }
  }

  elements.calendarGrid.replaceChildren();
  elements.forecastCount.textContent = `${records.size} / ${FORECAST_DAY_COUNT}日分の予報を表示`;
  elements.calendarGrid.append(
    ...dates.map((validDate) =>
      createCalendarDay(validDate, records.get(validDate), today, models, snapshot, selectDate),
    ),
  );
  elements.calendarGrid.setAttribute("aria-busy", "false");
  elements.weekendFilter.disabled = false;
  elements.weekendFilter.setAttribute("aria-pressed", "false");
  selectDate(dates[0]);
}

function observeForecastViews(today) {
  if (!analyticsConsentGranted || !("IntersectionObserver" in window)) {
    return;
  }
  if (!forecastViewObserver) {
    forecastViewObserver = new IntersectionObserver(
      (entries, currentObserver) => {
        for (const entry of entries) {
          const card = entry.target;
          if (entry.isIntersecting && entry.intersectionRatio >= 0.5) {
            if (viewedForecastCards.has(card) || forecastViewTimers.has(card)) {
              continue;
            }
            const timeoutId = window.setTimeout(() => {
              forecastViewTimers.delete(card);
              if (!analyticsConsentGranted) {
                return;
              }
              viewedForecastCards.add(card);
              trackFunnelEvent("forecast_date_viewed", {
                target_date: card.dataset.validDate,
                lead_days: getLeadDays(card.dataset.validDate, today),
              });
              currentObserver.unobserve(card);
            }, 1000);
            forecastViewTimers.set(card, timeoutId);
            continue;
          }
          const timeoutId = forecastViewTimers.get(card);
          if (timeoutId !== undefined) {
            window.clearTimeout(timeoutId);
            forecastViewTimers.delete(card);
          }
        }
      },
      { threshold: 0.5 },
    );
  }
  elements.forecastList
    .querySelectorAll(".forecast-card")
    .forEach((card) => {
      if (card.dataset.analyticsObserved !== "true") {
        card.dataset.analyticsObserved = "true";
        forecastViewObserver.observe(card);
      }
    });
}

async function loadForecasts() {
  elements.errorState.hidden = true;
  elements.staleNotice.hidden = true;
  elements.emptyState.hidden = true;
  elements.retryForecast.disabled = true;
  elements.weekendFilter.disabled = true;
  elements.calendarGrid.setAttribute("aria-busy", "true");
  const placeholder = document.createElement("span");
  placeholder.className = "loading-placeholder";
  placeholder.textContent = "予報を読み込み中…";
  elements.calendarGrid.replaceChildren(placeholder);
  elements.forecastList.replaceChildren();
  elements.updatedAt.textContent = "予報を読み込み中…";
  elements.forecastCount.textContent = "予報を読み込み中…";
  try {
    const [snapshot, model] = await Promise.all([
      fetchSnapshot(),
      fetchModel(),
    ]);
    updateFreshness(snapshot);
    renderModelDisclosure(model);
    renderForecasts(snapshot, model);
  } catch (error) {
    elements.errorState.hidden = false;
    elements.updatedAt.textContent = "更新時刻を確認できません";
    elements.forecastCount.textContent = "予報を表示できません";
    elements.calendarGrid.replaceChildren();
    elements.calendarGrid.setAttribute("aria-busy", "false");
    console.error("Could not display forecast data:", error);
  } finally {
    elements.retryForecast.disabled = false;
  }
}

function start() {
  initializeAnalyticsConsent();
  document.querySelector("#hero-official-link")?.addEventListener("click", () => {
    trackFunnelEvent("official_status_click", { link_location: "hero" });
  });
  document.querySelector("#official-panel-link")?.addEventListener("click", () => {
    trackFunnelEvent("official_status_click", { link_location: "official_panel" });
  });
  elements.retryForecast.addEventListener("click", loadForecasts);
  elements.weekendFilter.addEventListener("click", () => {
    const weekendsOnly = elements.weekendFilter.getAttribute("aria-pressed") !== "true";
    elements.weekendFilter.setAttribute("aria-pressed", String(weekendsOnly));
    elements.calendarGrid.querySelectorAll(".calendar-day").forEach((button) => {
      const weekday = parseDate(button.dataset.validDate).getUTCDay();
      button.hidden = weekendsOnly && weekday !== 0 && weekday !== 6;
    });
    const selected = elements.calendarGrid.querySelector('[aria-pressed="true"]');
    if (selected?.hidden) {
      elements.calendarGrid.querySelector(".calendar-day:not([hidden])")?.click();
    }
  });
  let displayedDate = getTokyoDateString();
  let midnightTimer;
  const refreshForNewDay = () => {
    const currentDate = getTokyoDateString();
    if (currentDate !== displayedDate) {
      displayedDate = currentDate;
      loadForecasts();
    }
    window.clearTimeout(midnightTimer);
    const nextMidnight = Date.parse(`${addDays(currentDate, 1)}T00:00:00+09:00`);
    midnightTimer = window.setTimeout(
      refreshForNewDay,
      Math.max(1000, nextMidnight - Date.now() + 1000),
    );
  };
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) {
      refreshForNewDay();
    }
  });
  refreshForNewDay();
  loadForecasts();
}

start();
