from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Any


LATITUDE = 34.5733
LONGITUDE = 135.4830
JST = timezone(timedelta(hours=9))
MODEL = "ecmwf_ifs"
SINGLE_RUNS_URL = "https://single-runs-api.open-meteo.com/v1/forecast"
HOURLY_VARIABLES = (
    "weather_code,"
    "precipitation,"
    "temperature_2m,"
    "wind_speed_10m,"
    "wind_gusts_10m,"
    "wind_direction_10m"
)


def fetch_single_run(run_time: datetime, forecast_days: int) -> dict[str, Any]:
    if run_time.tzinfo is None:
        raise ValueError("run_time must be timezone-aware")
    run_utc = run_time.astimezone(timezone.utc)
    if run_utc.minute or run_utc.second or run_utc.microsecond:
        raise ValueError("run_time must be aligned to a model run hour")
    if run_utc.hour not in (0, 6, 12, 18):
        raise ValueError("ECMWF IFS run_time must be 00, 06, 12, or 18 UTC")
    if not 1 <= forecast_days <= 16:
        raise ValueError("forecast_days must be between 1 and 16")

    parameters = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "run": run_utc.strftime("%Y-%m-%dT%H:%M"),
        "models": MODEL,
        "forecast_days": forecast_days,
        "hourly": HOURLY_VARIABLES,
        "timezone": "GMT",
    }
    url = SINGLE_RUNS_URL + "?" + urllib.parse.urlencode(parameters)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "osaka-sakai-balloon-mvp/1.0"},
    )

    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if payload.get("error"):
                raise RuntimeError(
                    f"Open-Meteo API error: {payload.get('reason', 'unknown error')}"
                )
            if "hourly" not in payload:
                raise RuntimeError("Open-Meteo response has no hourly data")
            return payload
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2**attempt)
                continue
            raise RuntimeError(
                f"Open-Meteo returned HTTP {exc.code}: {body}"
            ) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt < 2:
                time.sleep(2**attempt)
                continue
            raise RuntimeError(f"Open-Meteo request failed: {exc}") from exc

    raise RuntimeError("Open-Meteo request failed after retries")


def aggregate_local_day(
    payload: dict[str, Any],
    valid_date: date,
) -> dict[str, float | int | None]:
    hourly = payload.get("hourly")
    if not isinstance(hourly, dict):
        raise ValueError("forecast payload hourly field must be an object")

    required = (
        "time",
        "weather_code",
        "precipitation",
        "temperature_2m",
        "wind_speed_10m",
        "wind_gusts_10m",
        "wind_direction_10m",
    )
    missing = [key for key in required if key not in hourly]
    if missing:
        raise ValueError("forecast payload is missing hourly fields: " + ", ".join(missing))

    selected: list[dict[str, Any]] = []
    for index, timestamp in enumerate(hourly["time"]):
        valid_time_utc = datetime.fromisoformat(timestamp).replace(tzinfo=timezone.utc)
        if valid_time_utc.astimezone(JST).date() != valid_date:
            continue
        selected.append(
            {
                key: hourly[key][index]
                for key in required[1:]
            }
        )

    if len(selected) != 24:
        raise ValueError(
            f"Expected 24 hourly forecasts for {valid_date.isoformat()}, found {len(selected)}"
        )

    def values(field: str) -> list[float]:
        result = [row[field] for row in selected]
        if any(value is None for value in result):
            raise ValueError(f"{field} contains missing values for {valid_date.isoformat()}")
        return [float(value) for value in result]

    precipitation = values("precipitation")
    temperatures = values("temperature_2m")
    wind_speeds = values("wind_speed_10m")
    gusts = values("wind_gusts_10m")
    weather_codes = [int(value) for value in values("weather_code")]
    directions = [
        float(row["wind_direction_10m"])
        for row in selected
        if row["wind_direction_10m"] is not None
    ]
    if directions:
        sin_mean = sum(math.sin(math.radians(value)) for value in directions)
        cos_mean = sum(math.cos(math.radians(value)) for value in directions)
        direction = (
            int(round(math.degrees(math.atan2(sin_mean, cos_mean)) % 360))
            if sin_mean or cos_mean
            else None
        )
    else:
        direction = None

    most_common_code = Counter(weather_codes).most_common(1)[0][0]
    return {
        "weather_code": most_common_code,
        "precipitation_sum_mm": round(sum(precipitation), 3),
        "precipitation_hours": sum(value > 0 for value in precipitation),
        "temperature_2m_mean_c": round(sum(temperatures) / len(temperatures), 3),
        "temperature_2m_max_c": round(max(temperatures), 3),
        "wind_speed_10m_max_kmh": round(max(wind_speeds), 3),
        "wind_gusts_10m_max_kmh": round(max(gusts), 3),
        "wind_direction_10m_circular_mean_deg": direction,
        "valid_hour_count": len(selected),
    }


def target_run_time(valid_date: date, lead_days: int) -> datetime:
    if lead_days < 1:
        raise ValueError("lead_days must be at least 1")
    run_date = valid_date - timedelta(days=lead_days)
    return datetime(run_date.year, run_date.month, run_date.day, tzinfo=timezone.utc)


def required_forecast_days(lead_days: int) -> int:
    if lead_days < 1:
        raise ValueError("lead_days must be at least 1")
    return lead_days + 1
