from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone
from typing import Any


EXPECTATION_SCORE_BANDS = {
    "high_max_cancellation_score": 0.4,
    "low_min_cancellation_score": 0.6,
}

EXPECTATION_LABELS = {
    "high": "高め",
    "medium": "中程度",
    "low": "低め",
    "unavailable": "算出不可",
}

FEATURE_COLUMNS = [
    "precipitation_sum_mm",
    "precipitation_hours",
    "temperature_2m_mean_c",
    "temperature_2m_max_c",
    "wind_speed_10m_max_kmh",
    "wind_gusts_10m_max_kmh",
    "wind_direction_sin",
    "wind_direction_cos",
    "weather_code",
]


def validate_model_bundle(bundle: dict[str, Any]) -> None:
    models = bundle.get("models")
    if bundle.get("schema_version") != "1.0.0" or not isinstance(models, dict):
        raise ValueError("Invalid forecast model bundle")
    if set(models) != {str(day) for day in range(1, 15)}:
        raise ValueError("Forecast model bundle must contain leads 1 through 14")
    for day in range(1, 15):
        model = models[str(day)]
        if not isinstance(model, dict):
            raise ValueError(f"Invalid model for lead {day}")
        standardization = model.get("standardization")
        training = model.get("training_data")
        validation = model.get("validation")
        if not all(isinstance(item, dict) for item in (standardization, training, validation)):
            raise ValueError(f"Invalid model for lead {day}")
        metrics = validation.get("metrics")
        baseline = validation.get("baseline_metrics")
        if not isinstance(metrics, dict) or not isinstance(baseline, dict):
            raise ValueError(f"Invalid model for lead {day}")
        arrays = [
            standardization.get("mean"),
            standardization.get("scale"),
            model.get("coefficients"),
        ]
        if (
            model.get("schema_version") != "1.1.0"
            or model.get("model_type") != "logistic_regression"
            or model.get("feature_columns") != FEATURE_COLUMNS
            or model.get("threshold") != 0.5
            or model.get("expectation_score_bands") != EXPECTATION_SCORE_BANDS
            or training.get("forecast_model") != "ecmwf_ifs"
            or training.get("lead_days_nominal") != day
            or validation.get("lead_days_nominal") != day
            or any(
                not isinstance(values, list)
                or len(values) != len(FEATURE_COLUMNS)
                or any(
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    for value in values
                )
                for values in arrays
            )
            or any(value <= 0 for value in standardization["scale"])
            or not isinstance(model.get("intercept"), (int, float))
            or not math.isfinite(model["intercept"])
            or any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0 <= value <= 1
                for value in (
                    metrics.get("accuracy"),
                    metrics.get("false_negative_rate_cancelled"),
                    baseline.get("accuracy"),
                )
            )
        ):
            raise ValueError(f"Invalid model for lead {day}")


def forecast_model_lead(record: dict[str, Any], snapshot: dict[str, Any]) -> int | None:
    if snapshot.get("model") != "ecmwf_ifs" or record.get("valid_hour_count") != 24:
        return None
    try:
        run = datetime.fromisoformat(snapshot["forecast_run_time"].replace("Z", "+00:00"))
        if run.utcoffset() is None:
            return None
        valid_date = date.fromisoformat(record["valid_date"])
        start = datetime.combine(valid_date, time.min, timezone(timedelta(hours=9)))
        hours = (start - run).total_seconds() / 3600
    except (KeyError, AttributeError, TypeError, ValueError):
        return None
    if record.get("forecast_lead_time_hours_start") != hours:
        return None
    lead = math.ceil((hours - 3) / 24)
    return lead if 1 <= lead <= 14 else None


def cancellation_score(weather: dict[str, Any], model: dict[str, Any]) -> float | None:
    direction = weather.get("wind_direction_10m_circular_mean_deg")
    if not isinstance(direction, (int, float)) or not math.isfinite(direction):
        return None

    radians = math.radians(direction)
    features = [
        weather.get("precipitation_sum_mm"),
        weather.get("precipitation_hours"),
        weather.get("temperature_2m_mean_c"),
        weather.get("temperature_2m_max_c"),
        weather.get("wind_speed_10m_max_kmh"),
        weather.get("wind_gusts_10m_max_kmh"),
        math.sin(radians),
        math.cos(radians),
        weather.get("weather_code"),
    ]
    if any(
        not isinstance(value, (int, float)) or not math.isfinite(value)
        for value in features
    ):
        return None

    standardization = model["standardization"]
    score = float(model["intercept"])
    for index, value in enumerate(features):
        standardized = (
            value - standardization["mean"][index]
        ) / standardization["scale"][index]
        score += standardized * model["coefficients"][index]
    return (
        1 / (1 + math.exp(-score))
        if score >= 0
        else math.exp(score) / (1 + math.exp(score))
    )


def expectation_tier(
    cancellation_score_value: float | None,
    bands: dict[str, float] | None = None,
) -> str:
    if cancellation_score_value is None:
        return "unavailable"
    score_bands = bands or EXPECTATION_SCORE_BANDS
    if cancellation_score_value < score_bands["high_max_cancellation_score"]:
        return "high"
    if cancellation_score_value >= score_bands["low_min_cancellation_score"]:
        return "low"
    return "medium"
