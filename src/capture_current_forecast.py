from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from forecast_data import (
    JST,
    MODEL,
    aggregate_local_day,
    fetch_single_run,
    required_forecast_days,
)


DEFAULT_ARCHIVE_DIR = PROJECT_ROOT / "data" / "forecast_archive"
DEFAULT_LATEST_FILE = PROJECT_ROOT / "data" / "current_forecast.json"


def latest_run_time(now: datetime) -> datetime:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    candidate = now.astimezone(timezone.utc) - timedelta(hours=12)
    return candidate.replace(
        hour=(candidate.hour // 6) * 6,
        minute=0,
        second=0,
        microsecond=0,
    )


def fetch_forecast(now: datetime | None = None) -> dict[str, Any]:
    reference_time = now or datetime.now(timezone.utc)
    candidate = latest_run_time(reference_time)
    today = reference_time.astimezone(JST).date()
    required_dates = {
        (today + timedelta(days=offset)).isoformat() for offset in range(1, 14)
    }
    final_date = (today + timedelta(days=14)).isoformat()
    fallback = None
    errors = []
    for hours_back in range(0, 13, 6):
        run_time = candidate - timedelta(hours=hours_back)
        try:
            payload = fetch_single_run(run_time, required_forecast_days(15))
            fetched_at = datetime.now(timezone.utc)
            snapshot = build_snapshot(payload, fetched_at, run_time)
            available_dates = {record["valid_date"] for record in snapshot["records"]}
            missing_dates = sorted(required_dates - available_dates)
            if missing_dates:
                raise ValueError(
                    "Missing complete JST forecast days: " + ", ".join(missing_dates)
                )
            if final_date in available_dates:
                return snapshot
            if fallback is None:
                fallback = snapshot
        except (RuntimeError, ValueError) as exc:
            errors.append(f"{run_time.isoformat()}: {exc}")
    if fallback is not None:
        return fallback
    raise RuntimeError(
        "Could not retrieve an ECMWF IFS run with 13 complete days starting tomorrow. "
        "Attempts: "
        + " | ".join(errors)
    )


def build_snapshot(
    payload: dict[str, Any],
    fetched_at: datetime,
    forecast_run_time: datetime,
) -> dict[str, Any]:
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
                "forecast_lead_time_hours_start": int(
                    (
                        datetime(
                            valid_date.year,
                            valid_date.month,
                            valid_date.day,
                            tzinfo=JST,
                        ).astimezone(timezone.utc)
                        - forecast_run_time
                    ).total_seconds()
                    // 3600
                ),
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
        "provider": "Open-Meteo Single Runs API",
        "provider_url": "https://open-meteo.com/en/docs/single-runs-api",
        "model": MODEL,
        "coordinates": {"latitude": 34.5733, "longitude": 135.4830},
        "timezone": "Asia/Tokyo",
        "forecast_run_time": forecast_run_time.astimezone(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "forecast_available_at": None,
        "fetched_at": fetched_at.astimezone(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        ),
        "records": records,
        "incomplete_days": incomplete_days,
        "note": (
            "ECMWF IFS single run. fetched_at is the retrieval time; "
            "forecast_run_time is the model initialization time. "
            "Incomplete JST days are omitted."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Capture and archive a current ECMWF IFS single run."
    )
    parser.add_argument("--archive-dir", type=Path, default=DEFAULT_ARCHIVE_DIR)
    parser.add_argument("--latest-file", type=Path, default=DEFAULT_LATEST_FILE)
    args = parser.parse_args()

    try:
        snapshot = fetch_forecast()
    except RuntimeError as exc:
        print(f"Forecast capture failed: {exc}", file=sys.stderr)
        return 1

    fetched_at = datetime.fromisoformat(snapshot["fetched_at"])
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
