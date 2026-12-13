from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from forecast_data import JST, aggregate_local_day


FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
DEFAULT_ARCHIVE_DIR = PROJECT_ROOT / "data" / "forecast_archive"
DEFAULT_LATEST_FILE = PROJECT_ROOT / "data" / "current_forecast.json"
HOURLY_VARIABLES = (
    "weather_code,"
    "precipitation,"
    "temperature_2m,"
    "wind_speed_10m,"
    "wind_gusts_10m,"
    "wind_direction_10m"
)


def fetch_forecast() -> dict[str, Any]:
    parameters = {
        "latitude": 34.5733,
        "longitude": 135.4830,
        "forecast_days": 16,
        "hourly": HOURLY_VARIABLES,
        "timezone": "GMT",
    }
    url = FORECAST_URL + "?" + urllib.parse.urlencode(parameters)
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


def build_snapshot(payload: dict[str, Any], fetched_at: datetime) -> dict[str, Any]:
    hourly = payload["hourly"]
    valid_dates = sorted(
        {
            datetime.fromisoformat(timestamp)
            .replace(tzinfo=timezone.utc)
            .astimezone(JST)
            .date()
            for timestamp in hourly["time"]
        }
    )
    records = []
    incomplete_days = []
    for valid_date in valid_dates:
        try:
            weather = aggregate_local_day(payload, valid_date)
        except ValueError as exc:
            incomplete_days.append(
                {"valid_date": valid_date.isoformat(), "reason": str(exc)}
            )
            continue

        records.append(
            {
                "valid_date": valid_date.isoformat(),
                "valid_time_start": f"{valid_date.isoformat()}T00:00:00+09:00",
                "valid_time_end": (
                    f"{(valid_date + timedelta(days=1)).isoformat()}T00:00:00+09:00"
                ),
                "forecast_lead_time_hours_start": None,
                "weather": {
                    key: value
                    for key, value in weather.items()
                    if key != "valid_hour_count"
                },
                "valid_hour_count": weather["valid_hour_count"],
            }
        )

    if not records:
        raise ValueError("The forecast response contains no complete JST calendar days")

    return {
        "snapshot_schema_version": "1.0.0",
        "provider": "Open-Meteo Forecast API",
        "provider_url": "https://open-meteo.com/en/docs",
        "model": "best_match",
        "coordinates": {"latitude": 34.5733, "longitude": 135.4830},
        "timezone": "Asia/Tokyo",
        "forecast_run_time": None,
        "forecast_available_at": None,
        "fetched_at": fetched_at.astimezone(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "records": records,
        "incomplete_days": incomplete_days,
        "note": (
            "The API returns a continuously updated best-match forecast without "
            "a specific run initialization time. fetched_at is the retrieval time. "
            "Incomplete JST days are omitted."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Capture and archive a current 16-day best-match forecast."
    )
    parser.add_argument("--archive-dir", type=Path, default=DEFAULT_ARCHIVE_DIR)
    parser.add_argument("--latest-file", type=Path, default=DEFAULT_LATEST_FILE)
    args = parser.parse_args()

    try:
        payload = fetch_forecast()
        fetched_at = datetime.now(timezone.utc)
        snapshot = build_snapshot(payload, fetched_at)
    except (RuntimeError, ValueError) as exc:
        print(f"Forecast capture failed: {exc}", file=sys.stderr)
        return 1

    timestamp = fetched_at.strftime("%Y%m%dT%H%M%SZ")
    args.archive_dir.mkdir(parents=True, exist_ok=True)
    archive_path = args.archive_dir / f"forecast_{timestamp}.json"
    encoded = json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    archive_path.write_text(encoded, encoding="utf-8")
    args.latest_file.parent.mkdir(parents=True, exist_ok=True)
    args.latest_file.write_text(encoded, encoding="utf-8")
    print(
        f"Captured {len(snapshot['records'])} full local days; "
        f"archive: {archive_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
