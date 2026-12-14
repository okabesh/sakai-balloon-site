from __future__ import annotations

import math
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
