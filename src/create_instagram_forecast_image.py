from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from forecast_expectation import (
    EXPECTATION_LABELS,
    EXPECTATION_SCORE_BANDS,
    cancellation_score,
    expectation_tier,
)


DEFAULT_SNAPSHOT = PROJECT_ROOT / "data" / "current_forecast.json"
SITE_MODEL = PROJECT_ROOT / "site" / "operation_model.json"
ROOT_MODEL = PROJECT_ROOT / "operation_model.json"
DEFAULT_MODEL = SITE_MODEL if SITE_MODEL.is_file() else ROOT_MODEL
JST = ZoneInfo("Asia/Tokyo")
IMAGE_SIZE = (1080, 1350)
WEEKDAYS = ("月", "火", "水", "木", "金", "土", "日")
COLORS = {
    "background": "#F5F8F6",
    "ink": "#17352F",
    "muted": "#65756F",
    "green": "#245C4B",
    "high_bg": "#EDF7F0",
    "high_line": "#B7D5C1",
    "medium_bg": "#FFF8E6",
    "medium_line": "#EAD9A9",
    "low_bg": "#FFF5F3",
    "low_line": "#ECC8C3",
    "unavailable_bg": "#F2F3F2",
    "white": "#FFFFFF",
}
WEATHER_LABELS = {
    0: "快晴",
    1: "晴れ",
    2: "晴れ時々曇り",
    3: "曇り",
    45: "霧",
    48: "霧",
    51: "霧雨",
    53: "霧雨",
    55: "強い霧雨",
    56: "凍る霧雨",
    57: "凍る霧雨",
    61: "弱い雨",
    63: "雨",
    65: "強い雨",
    66: "凍る雨",
    67: "凍る雨",
    71: "弱い雪",
    73: "雪",
    75: "強い雪",
    77: "あられ",
    80: "にわか雨",
    81: "にわか雨",
    82: "強いにわか雨",
    85: "にわか雪",
    86: "強いにわか雪",
    95: "雷雨",
    96: "ひょう・雷雨",
    99: "強い雷雨",
}
FONT_CANDIDATES = (
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"),
    Path("C:/Windows/Fonts/meiryo.ttc"),
    Path("C:/Windows/Fonts/YuGothR.ttc"),
)


def select_forecast_records(
    snapshot: dict[str, Any],
    today: date,
) -> list[dict[str, Any]]:
    records_by_date = {
        record["valid_date"]: record
        for record in snapshot.get("records", [])
        if isinstance(record, dict)
        and isinstance(record.get("valid_date"), str)
        and record["valid_date"] >= today.isoformat()
        and record.get("valid_hour_count") == 24
    }
    records = [
        records_by_date[day]
        for day in sorted(records_by_date)
    ][:14]
    if len(records) != 14:
        raise ValueError(
            f"The snapshot must contain 14 complete upcoming days; found {len(records)}"
        )
    expected_dates = [
        (date.fromisoformat(records[0]["valid_date"]) + timedelta(days=offset)).isoformat()
        for offset in range(14)
    ]
    if [record["valid_date"] for record in records] != expected_dates:
        raise ValueError("The snapshot has a gap in its 14-day forecast records")
    return records


def find_font(font_path: Path | None, size: int) -> ImageFont.FreeTypeFont:
    candidates = (font_path,) if font_path else FONT_CANDIDATES
    for candidate in candidates:
        if candidate and candidate.is_file():
            return ImageFont.truetype(str(candidate), size=size, index=0)
    raise FileNotFoundError(
        "A Japanese TrueType font is required. Install fonts-noto-cjk or pass --font."
    )


def format_date(value: str) -> str:
    parsed = date.fromisoformat(value)
    return f"{parsed.month}/{parsed.day}({WEEKDAYS[parsed.weekday()]})"


def build_caption(records: list[dict[str, Any]], site_url: str) -> str:
    first_date = date.fromisoformat(records[0]["valid_date"])
    last_date = date.fromisoformat(records[-1]["valid_date"])
    return (
        f"【堺の気球、14日間の予報】\n"
        f"{first_date.month}/{first_date.day}〜{last_date.month}/{last_date.day}の"
        "「飛ぶ期待度」をまとめました。\n"
        "高め・中程度・低めは試験モデルの相対スコア区分で、開催確率や"
        "運行確定情報ではありません。最新の予報と運行情報をご確認ください。\n"
        f"詳しくはサイトへ: {site_url}\n"
        "#おおさか堺バルーン #堺観光 #大阪観光 #気球"
    )


def draw_forecast_image(
    records: list[dict[str, Any]],
    model: dict[str, Any],
    today: date,
    output_path: Path,
    font_path: Path | None = None,
) -> None:
    if len(records) != 14:
        raise ValueError(f"Expected 14 forecast records, got {len(records)}")
    if model.get("expectation_score_bands") != EXPECTATION_SCORE_BANDS:
        raise ValueError("Model expectation score bands do not match the renderer")

    image = Image.new("RGB", IMAGE_SIZE, COLORS["background"])
    draw = ImageDraw.Draw(image)
    fonts = {
        "brand": find_font(font_path, 22),
        "title": find_font(font_path, 56),
        "subtitle": find_font(font_path, 28),
        "cell_date": find_font(font_path, 21),
        "weather": find_font(font_path, 19),
        "metric": find_font(font_path, 16),
        "expectation": find_font(font_path, 22),
        "note": find_font(font_path, 19),
        "footer": find_font(font_path, 17),
    }

    draw.text((60, 55), "OSAKA SAKAI BALLOON · 14-DAY OUTLOOK",
              font=fonts["brand"], fill=COLORS["green"])
    draw.text((60, 92), "飛ぶ予報", font=fonts["title"], fill=COLORS["ink"])
    draw.text(
        (62, 174),
        f"{format_date(records[0]['valid_date'])}〜"
        f"{format_date(records[-1]['valid_date'])}の飛ぶ期待度",
        font=fonts["subtitle"],
        fill=COLORS["ink"],
    )
    draw.text(
        (62, 220),
        "天気予報と過去データから試験的に推定",
        font=fonts["note"],
        fill=COLORS["muted"],
    )

    left = 56
    top = 286
    gap_x = 8
    gap_y = 14
    cell_width = 132
    cell_height = 250
    tier_colors = {
        "high": (COLORS["high_bg"], COLORS["high_line"], COLORS["green"]),
        "medium": (COLORS["medium_bg"], COLORS["medium_line"], "#805D1C"),
        "low": (COLORS["low_bg"], COLORS["low_line"], "#773C34"),
        "unavailable": (
            COLORS["unavailable_bg"],
            "#DCE2DE",
            COLORS["muted"],
        ),
    }

    for index, record in enumerate(records):
        row, column = divmod(index, 7)
        x = left + column * (cell_width + gap_x)
        y = top + row * (cell_height + gap_y)
        weather = record.get("weather") or {}
        score = cancellation_score(weather, model)
        tier = expectation_tier(score, model["expectation_score_bands"])
        background, border, foreground = tier_colors[tier]
        draw.rounded_rectangle(
            (x, y, x + cell_width, y + cell_height),
            radius=17,
            fill=background,
            outline=border,
            width=2,
        )
        draw.text(
            (x + cell_width // 2, y + 34),
            format_date(record["valid_date"]),
            font=fonts["cell_date"],
            fill=COLORS["ink"],
            anchor="mm",
        )
        weather_label = WEATHER_LABELS.get(
            weather.get("weather_code"), "天気情報なし"
        )
        draw.text(
            (x + cell_width // 2, y + 89),
            weather_label,
            font=fonts["weather"],
            fill=COLORS["ink"],
            anchor="mm",
        )
        pill_width = cell_width - 16
        draw.rounded_rectangle(
            (
                x + 8,
                y + 197,
                x + 8 + pill_width,
                y + 237,
            ),
            radius=12,
            fill=COLORS["white"],
            outline=border,
            width=1,
        )
        draw.text(
            (x + cell_width // 2, y + 185),
            "飛ぶ期待度",
            font=fonts["metric"],
            fill=COLORS["muted"],
            anchor="mm",
        )
        draw.text(
            (x + cell_width // 2, y + 217),
            EXPECTATION_LABELS[tier],
            font=fonts["expectation"],
            fill=foreground,
            anchor="mm",
        )

    footer_y = 826
    draw.rounded_rectangle(
        (56, footer_y, 1024, 1150),
        radius=20,
        fill=COLORS["white"],
        outline="#E2E9E4",
        width=2,
    )
    draw.text(
        (82, footer_y + 34),
        "予測の見方",
        font=fonts["subtitle"],
        fill=COLORS["ink"],
    )
    notes = (
        "「高め・中程度・低め」は、試験モデルの相対スコア区分です。",
        "開催確率ではなく、実際の開催・運休を保証するものではありません。",
        "14日先の過去検証は正答率63.0%（運休割合ベースライン74.0%）です。",
        "最終的な運行情報は必ず公式発表をご確認ください。",
    )
    for index, note in enumerate(notes):
        draw.text(
            (84, footer_y + 91 + index * 45),
            f"・{note}",
            font=fonts["note"],
            fill=COLORS["muted"],
        )
    draw.text(
        (60, 1196),
        "予報データ: Open-Meteo · 風速・突風は地上10mの値",
        font=fonts["footer"],
        fill=COLORS["muted"],
    )
    draw.text(
        (60, 1234),
        "https://okabesh.github.io/sakai-balloon-site/",
        font=fonts["footer"],
        fill=COLORS["green"],
    )
    draw.text(
        (60, 1285),
        f"更新日 {today.year}/{today.month}/{today.day} · 予報は更新により変わります",
        font=fonts["footer"],
        fill=COLORS["muted"],
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, format="JPEG", quality=90, optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create the daily Instagram 14-day forecast image."
    )
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--caption-output", type=Path, required=True)
    parser.add_argument("--today", type=date.fromisoformat)
    parser.add_argument("--font", type=Path)
    args = parser.parse_args()

    today = args.today or datetime.now(JST).date()
    try:
        snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
        model = json.loads(args.model.read_text(encoding="utf-8"))
        records = select_forecast_records(snapshot, today)
        draw_forecast_image(records, model, today, args.output, args.font)
        args.caption_output.parent.mkdir(parents=True, exist_ok=True)
        args.caption_output.write_text(
            build_caption(records, "https://okabesh.github.io/sakai-balloon-site/"),
            encoding="utf-8",
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"Instagram image generation failed: {exc}", file=sys.stderr)
        return 1

    print(f"Created 14-day Instagram forecast image: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
