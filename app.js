"use strict";

const FORECAST_PATHS = window.location.pathname.includes("/site/")
  ? ["../data/current_forecast.json", "data/current_forecast.json"]
  : ["data/current_forecast.json", "../data/current_forecast.json"];
const MAX_FORECAST_LEAD_DAYS = 14;
const STALE_AFTER_HOURS = 12;
const GUST_CAUTION_KMH = 28.8;
const GTM_CONTAINER_ID = "GTM-WFSK3WJ5";
const ANALYTICS_CONSENT_KEY = "sakai-analytics-consent";

window.dataLayer = window.dataLayer || [];
let analyticsConsentGranted = false;
let tagManagerLoaded = false;
let forecastViewObserver;
const forecastViewTimers = new WeakMap();
const viewedForecastCards = new WeakSet();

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
  dateSelect: document.querySelector("#date-select"),
  emptyState: document.querySelector("#empty-state"),
  errorState: document.querySelector("#error-state"),
  forecastCount: document.querySelector("#forecast-count"),
  forecastList: document.querySelector("#forecast-list"),
  staleNotice: document.querySelector("#stale-notice"),
  updatedAt: document.querySelector("#updated-at"),
};

function trackFunnelEvent(event, parameters) {
  if (!analyticsConsentGranted) {
    return;
  }
  window.dataLayer.push({ event, ...parameters });
}

function loadTagManager() {
  if (tagManagerLoaded) {
    return;
  }
  tagManagerLoaded = true;
  window.dataLayer.push({ "gtm.start": Date.now(), event: "gtm.js" });
  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtm.js?id=${GTM_CONTAINER_ID}`;
  script.addEventListener("error", () => {
    tagManagerLoaded = false;
    console.error("Could not load Google Tag Manager.");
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
    loadTagManager();
  }

  acceptButton.addEventListener("click", () => {
    const wasGranted = analyticsConsentGranted;
    saveAnalyticsConsent(true);
    banner.hidden = true;
    loadTagManager();
    if (!wasGranted) {
      trackFunnelEvent("site_visit", { page_path: window.location.pathname });
    }
    observeForecastViews(getTokyoDateString());
  });
  rejectButton.addEventListener("click", () => {
    const shouldReload = tagManagerLoaded;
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
  return WEATHER_LABELS[weatherCode] ?? ["天気情報なし", "🌤️"];
}

function getOutlook(record) {
  const weather = record.weather ?? {};
  const hasRain =
    typeof weather.precipitation_sum_mm === "number" &&
    weather.precipitation_sum_mm > 0;
  const gustIsHigh =
    typeof weather.wind_gusts_10m_max_kmh === "number" &&
    weather.wind_gusts_10m_max_kmh >= GUST_CAUTION_KMH;
  const missingKeyWeather =
    weather.precipitation_sum_mm === null ||
    weather.wind_gusts_10m_max_kmh === null ||
    weather.precipitation_sum_mm === undefined ||
    weather.wind_gusts_10m_max_kmh === undefined;

  if (missingKeyWeather) {
    return {
      label: "算出できません",
      explanation: "雨量・突風の予報が不足しています",
      caution: true,
    };
  }
  if (hasRain || gustIsHigh) {
    const reasons = [];
    if (hasRain) reasons.push("雨の予報");
    if (gustIsHigh) reasons.push("突風の目安");
    return {
      label: "注意あり",
      explanation: `${reasons.join("・")}に注意`,
      caution: true,
    };
  }
  return {
    label: "注意条件未満",
    explanation: "簡易ルール上の雨・突風の条件未満",
    caution: false,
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

function createCard(record, today) {
  const weather = record.weather ?? {};
  const [weatherDescription, weatherIcon] = getWeatherLabel(weather.weather_code);
  const outlook = getOutlook(record);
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
  outlookPanel.className = `outlook${outlook.caution ? " caution" : ""}`;
  const icon = document.createElement("span");
  icon.className = "weather-icon";
  icon.setAttribute("aria-hidden", "true");
  icon.textContent = weatherIcon;
  const outlookText = document.createElement("div");
  const label = document.createElement("span");
  label.className = "outlook-label";
  label.textContent = "STEP 2 · 天候条件の参考目安";
  const result = document.createElement("strong");
  result.textContent = outlook.label;
  outlookText.append(label, result);
  outlookPanel.append(icon, outlookText);

  const summary = document.createElement("p");
  summary.className = "weather-description";
  summary.textContent = weatherDescription;

  const metrics = document.createElement("dl");
  metrics.className = "weather-metrics";
  metrics.append(
    createMetric("最高気温", weather.temperature_2m_max_c, "°C", 1),
    createMetric("最大風速", weather.wind_speed_10m_max_kmh, "km/h", 1),
    createMetric("最大突風", weather.wind_gusts_10m_max_kmh, "km/h", 1),
    createMetric("降水量", weather.precipitation_sum_mm, "mm", 1),
    createMetric("雨の時間", weather.precipitation_hours, "時間"),
  );

  const details = document.createElement("details");
  details.className = "card-detail";
  const detailSummary = document.createElement("summary");
  detailSummary.textContent = "この日の目安について";
  const detailCopy = document.createElement("p");
  detailCopy.className = "detail-copy";
  detailCopy.textContent =
    `${outlook.explanation}。${record.valid_date}の気象予報をもとにした簡易表示です。` +
    "風速は地上10mの予報値で、公式の運行基準や現地判断を示すものではありません。";
  details.append(detailSummary, detailCopy);

  const action = document.createElement("div");
  action.className = "card-action";
  const actionStep = document.createElement("span");
  actionStep.className = "action-step";
  actionStep.textContent = "STEP 3 · 公式サイトへ";
  const officialLink = document.createElement("a");
  officialLink.className = "official-card-cta";
  officialLink.href = "https://osaka-balloon.jp/";
  officialLink.target = "_blank";
  officialLink.rel = "noopener noreferrer";
  officialLink.setAttribute(
    "aria-label",
    `${formatForecastDate(record.valid_date)}の予約・運行情報を公式サイトで確認`,
  );
  officialLink.append(
    document.createTextNode("公式サイトで予約・運行情報を確認"),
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
    "このサイトでは予約・決済できません。予約方法や空き状況は公式サイトでご確認ください。";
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

function updateFreshness(snapshot) {
  const fetchedAt = new Date(snapshot.fetched_at);
  elements.updatedAt.textContent = `最終更新 ${formatSnapshotTime(snapshot.fetched_at)}（日本時間）`;
  const ageHours = (Date.now() - fetchedAt.getTime()) / 3_600_000;
  elements.staleNotice.hidden =
    Number.isFinite(ageHours) && ageHours <= STALE_AFTER_HOURS;
}

function renderForecasts(snapshot) {
  const today = getTokyoDateString();
  const lastDate = addDays(today, MAX_FORECAST_LEAD_DAYS);
  const records = snapshot.records
    .filter(
      (record) =>
        typeof record.valid_date === "string" &&
        record.valid_date >= today &&
        record.valid_date <= lastDate &&
        record.valid_hour_count === 24,
    )
    .sort((left, right) => left.valid_date.localeCompare(right.valid_date));

  elements.forecastList.replaceChildren();
  elements.emptyState.hidden = records.length > 0;
  elements.forecastCount.textContent = records.length
    ? `${records.length}日分の予報`
    : "表示できる予報はありません";

  const options = records.map((record) => {
    const option = document.createElement("option");
    option.value = `date-${record.valid_date}`;
    option.textContent = `${formatForecastDate(record.valid_date)}（${getLeadLabel(record.valid_date, today)}）`;
    return option;
  });
  elements.dateSelect.replaceChildren(...options);
  elements.dateSelect.disabled = records.length === 0;
  elements.dateSelect.addEventListener("change", () => {
    const selectedDate = elements.dateSelect.value.slice("date-".length);
    trackFunnelEvent("forecast_date_selected", {
      target_date: selectedDate,
      lead_days: getLeadDays(selectedDate, today),
    });
    document.getElementById(elements.dateSelect.value)?.scrollIntoView({
      behavior: "smooth",
      block: "center",
    });
  });
  elements.forecastList.append(
    ...records.map((record) => createCard(record, today)),
  );
  if (analyticsConsentGranted) {
    observeForecastViews(today);
  }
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

async function start() {
  initializeAnalyticsConsent();
  trackFunnelEvent("site_visit", { page_path: window.location.pathname });
  document.querySelector("#hero-official-link")?.addEventListener("click", () => {
    trackFunnelEvent("official_status_click", { link_location: "hero" });
  });
  try {
    const snapshot = await fetchSnapshot();
    updateFreshness(snapshot);
    renderForecasts(snapshot);
  } catch (error) {
    elements.errorState.hidden = false;
    elements.forecastCount.textContent = "予報を表示できません";
    elements.emptyState.hidden = true;
    console.error("Could not display forecast data:", error);
  }
}

start();
