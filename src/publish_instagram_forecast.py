from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any


DEFAULT_API_VERSION = "v27.0"
GRAPH_API_ROOT = "https://graph.facebook.com"


def request_json(
    url: str,
    token: str,
    form_data: dict[str, str] | None = None,
) -> dict[str, Any]:
    body = (
        urllib.parse.urlencode(form_data).encode("utf-8")
        if form_data is not None
        else None
    )
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            try:
                payload = json.loads(response.read().decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    "Instagram Graph API returned invalid JSON"
                ) from exc
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Instagram Graph API returned HTTP {exc.code}: {detail}"
        ) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"Instagram Graph API request failed: {exc}") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("Instagram Graph API returned an invalid response")
    if "error" in payload:
        raise RuntimeError(
            "Instagram Graph API error: "
            + json.dumps(payload["error"], ensure_ascii=False)
        )
    return payload


def wait_for_image(image_url: str, attempts: int = 8, delay_seconds: int = 5) -> None:
    for attempt in range(attempts):
        request = urllib.request.Request(image_url, method="HEAD")
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                if response.status == 200:
                    return
                if attempt == attempts - 1:
                    raise RuntimeError(
                        f"Instagram image URL returned HTTP {response.status}: "
                        + image_url
                    )
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError):
            if attempt == attempts - 1:
                raise RuntimeError(
                    "The Instagram image URL is not publicly available: "
                    + image_url
                )
        if attempt < attempts - 1:
            time.sleep(delay_seconds)


def publish_image(
    instagram_user_id: str,
    access_token: str,
    image_url: str,
    caption: str,
    api_version: str = DEFAULT_API_VERSION,
) -> str:
    root = f"{GRAPH_API_ROOT}/{api_version}/{instagram_user_id}"
    container = request_json(
        f"{root}/media",
        access_token,
        {
            "image_url": image_url,
            "caption": caption,
            "alt_text": "おおさか堺バルーンの14日間の飛ぶ期待度予報",
        },
    )
    container_id = container.get("id")
    if not isinstance(container_id, str) or not container_id:
        raise RuntimeError("Instagram did not return a media container ID")

    container_url = (
        f"{GRAPH_API_ROOT}/{api_version}/{container_id}?"
        + urllib.parse.urlencode({"fields": "status_code"})
    )
    for attempt in range(12):
        status = request_json(container_url, access_token).get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram media container status: {status}")
        if attempt == 11:
            raise RuntimeError("Instagram media container did not finish processing")
        time.sleep(5)

    published = request_json(
        f"{root}/media_publish",
        access_token,
        {"creation_id": container_id},
    )
    media_id = published.get("id")
    if not isinstance(media_id, str) or not media_id:
        raise RuntimeError("Instagram did not return a published media ID")
    return media_id


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Publish a generated forecast image to Instagram."
    )
    parser.add_argument("--date", type=date.fromisoformat, required=True)
    parser.add_argument("--image-url", required=True)
    parser.add_argument("--caption-file", type=Path, required=True)
    parser.add_argument("--posted-date-file", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--api-version",
        default=os.environ.get("INSTAGRAM_GRAPH_API_VERSION", DEFAULT_API_VERSION),
    )
    args = parser.parse_args()

    user_id = os.environ.get("INSTAGRAM_USER_ID", "").strip()
    access_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "").strip()
    if not user_id or not access_token:
        message = (
            "Instagram post skipped: configure INSTAGRAM_USER_ID and "
            "INSTAGRAM_ACCESS_TOKEN in GitHub Actions secrets."
        )
        print(message)
        summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_path:
            with Path(summary_path).open("a", encoding="utf-8") as summary:
                summary.write(f"\n> {message}\n")
        return 0

    if not args.force and args.posted_date_file.exists():
        last_posted_date = args.posted_date_file.read_text(encoding="utf-8").strip()
        if last_posted_date == args.date.isoformat():
            print(f"Instagram post already recorded for {last_posted_date}; skipping.")
            return 0

    try:
        caption = args.caption_file.read_text(encoding="utf-8")
        wait_for_image(args.image_url)
        media_id = publish_image(
            user_id,
            access_token,
            args.image_url,
            caption,
            args.api_version,
        )
    except (OSError, RuntimeError) as exc:
        print(f"Instagram publishing failed: {exc}", file=sys.stderr)
        return 1

    args.posted_date_file.parent.mkdir(parents=True, exist_ok=True)
    args.posted_date_file.write_text(args.date.isoformat() + "\n", encoding="utf-8")
    print(f"Published Instagram media {media_id} for {args.date.isoformat()}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
