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
    "background": "#F8F7F2",
    "ink": "#203B4C",
    "muted": "#6A7777",
    "green": "#2C5968",
    "sun": "#E6B34E",
    "cloud": "#F8FBFC",
    "hill": "#DDEBCD",
    "hill_dark": "#C8DFBF",
    "shadow": "#EBE7DE",
    "card": "#FFFEFB",
    "high_bg": "#DCEEDC",
    "high_line": "#A7CDAA",
    "medium_bg": "#FFF0C9",
    "medium_line": "#E7C879",
    "low_bg": "#F9DEDA",
    "low_line": "#DCA7A1",
    "unavailable_bg": "#F2F3F2",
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
TITLE_FONT_CANDIDATES = (
    Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"),
    Path("C:/Windows/Fonts/YuMincho.ttc"),
    Path("C:/Windows/Fonts/msmincho.ttc"),
)


def select_forecast_records(
    snapshot: dict[str, Any],
    today: date,
) -> list[dict[str, Any]]:
    if not isinstance(snapshot.get("records"), list):
        raise ValueError("The snapshot must contain forecast records")
    records_by_date = {
        record["valid_date"]: record
        for record in snapshot["records"]
        if isinstance(record, dict)
        and isinstance(record.get("valid_date"), str)
        and record.get("valid_hour_count") == 24
    }
    expected_dates = [
        (today + timedelta(days=offset)).isoformat() for offset in range(1, 15)
    ]
    if not any(day in records_by_date for day in expected_dates):
        raise ValueError("The snapshot contains no complete forecast days after today")
    return [
        records_by_date.get(day, {"valid_date": day, "valid_hour_count": 0})
        for day in expected_dates
    ]


def find_font(font_path: Path | None, size: int) -> ImageFont.FreeTypeFont:
    candidates = (font_path,) if font_path else FONT_CANDIDATES
    for candidate in candidates:
        if candidate and candidate.is_file():
            return ImageFont.truetype(str(candidate), size=size, index=0)
    raise FileNotFoundError(
        "A Japanese TrueType font is required. Install fonts-noto-cjk or pass --font."
    )


def find_title_font(font_path: Path | None, size: int) -> ImageFont.FreeTypeFont:
    if font_path:
        return find_font(font_path, size)
    for candidate in TITLE_FONT_CANDIDATES:
        if candidate.is_file():
            return ImageFont.truetype(str(candidate), size=size, index=0)
    return find_font(None, size)


def fit_font(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: Path | None,
    size: int,
    max_width: int,
) -> ImageFont.FreeTypeFont:
    while size >= 14:
        font = find_font(font_path, size)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 1
    raise ValueError(f"Text does not fit in forecast card: {text}")


def draw_cloud(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    center_y: int,
    scale: float = 1.0,
    color: str = COLORS["cloud"],
) -> None:
    blobs = (
        (-23, -2, 1.0),
        (-8, -13, 1.12),
        (10, -8, 0.94),
        (24, 1, 0.72),
    )
    for offset_x, offset_y, radius_scale in blobs:
        radius_x = round(15 * scale * radius_scale)
        radius_y = round(14 * scale * radius_scale)
        x = round(center_x + offset_x * scale)
        y = round(center_y + offset_y * scale)
        draw.ellipse(
            (x - radius_x, y - radius_y, x + radius_x, y + radius_y),
            fill=color,
        )
    draw.rounded_rectangle(
        (
            round(center_x - 30 * scale),
            round(center_y - 1 * scale),
            round(center_x + 31 * scale),
            round(center_y + 15 * scale),
        ),
        radius=round(8 * scale),
        fill=color,
    )


def draw_sun(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    center_y: int,
    radius: int,
) -> None:
    ray_inner = radius + 5
    ray_outer = radius + 12
    directions = (
        (0, -1),
        (1, -1),
        (1, 0),
        (1, 1),
        (0, 1),
        (-1, 1),
        (-1, 0),
        (-1, -1),
    )
    for direction_x, direction_y in directions:
        draw.line(
            (
                center_x + direction_x * ray_inner,
                center_y + direction_y * ray_inner,
                center_x + direction_x * ray_outer,
                center_y + direction_y * ray_outer,
            ),
            fill="#D99D38",
            width=3,
        )
    draw.ellipse(
        (
            center_x - radius,
            center_y - radius,
            center_x + radius,
            center_y + radius,
        ),
        fill="#F5CB6D",
        outline="#D99D38",
        width=2,
    )


def draw_weather_icon(
    draw: ImageDraw.ImageDraw,
    weather_code: int | None,
    center_x: int,
    center_y: int,
) -> None:
    if weather_code in (0, 1):
        draw_sun(draw, center_x, center_y, 15)
    elif weather_code == 2:
        draw_sun(draw, center_x + 11, center_y - 8, 12)
        draw_cloud(draw, center_x - 1, center_y + 5, 0.88, "#E4EEF1")
    elif weather_code in (71, 73, 75, 77, 85, 86):
        draw_cloud(draw, center_x, center_y - 7, 0.9, "#DCE8EC")
        for offset_x in (-14, 0, 14):
            x = center_x + offset_x
            y = center_y + 17
            draw.line((x - 4, y, x + 4, y), fill="#7798A8", width=2)
            draw.line((x, y - 4, x, y + 4), fill="#7798A8", width=2)
    elif weather_code in (95, 96, 99):
        draw_cloud(draw, center_x, center_y - 8, 0.9, "#AFC3CC")
        draw.polygon(
            (
                (center_x + 3, center_y + 8),
                (center_x - 5, center_y + 21),
                (center_x + 1, center_y + 21),
                (center_x - 2, center_y + 31),
                (center_x + 9, center_y + 17),
                (center_x + 3, center_y + 17),
            ),
            fill="#E5B54E",
        )
    elif weather_code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        draw_cloud(draw, center_x, center_y - 8, 0.9, "#D8E5E9")
        for offset_x in (-14, 0, 14):
            draw.line(
                (
                    center_x + offset_x + 3,
                    center_y + 13,
                    center_x + offset_x - 2,
                    center_y + 24,
                ),
                fill="#7798A8",
                width=3,
            )
    else:
        draw_cloud(draw, center_x, center_y, 0.9, "#D8E5E9")
        if weather_code in (45, 48):
            for offset_y in (15, 21):
                draw.line(
                    (
                        center_x - 19,
                        center_y + offset_y,
                        center_x + 19,
                        center_y + offset_y,
                    ),
                    fill="#9CB1B8",
                    width=2,
                )


def draw_hot_air_balloon(
    draw: ImageDraw.ImageDraw,
    center_x: int,
    top: int,
    scale: float = 1.0,
) -> None:
    def point(offset_x: int, offset_y: int) -> tuple[int, int]:
        return (
            round(center_x + offset_x * scale),
            round(top + offset_y * scale),
        )

    outline = "#4B6877"
    envelope = [
        point(0, 0),
        point(20, 1),
        point(38, 6),
        point(51, 16),
        point(59, 32),
        point(61, 48),
        point(56, 68),
        point(47, 90),
        point(34, 111),
        point(18, 126),
        point(0, 132),
        point(-18, 126),
        point(-34, 111),
        point(-47, 90),
        point(-56, 68),
        point(-61, 48),
        point(-59, 32),
        point(-51, 16),
        point(-38, 6),
        point(-20, 1),
    ]
    draw.polygon(envelope, fill="#F2E6C6")
    panels = (
        (
            point(0, 1),
            point(-20, 1),
            point(-39, 7),
            point(-53, 20),
            point(-60, 38),
            point(-55, 67),
            point(-39, 99),
            point(-20, 120),
            point(0, 132),
        ),
        (
            point(0, 1),
            point(-15, 1),
            point(-28, 6),
            point(-25, 58),
            point(-18, 105),
            point(-9, 125),
            point(0, 132),
        ),
        (
            point(-11, 1),
            point(11, 1),
            point(15, 111),
            point(0, 132),
            point(-15, 111),
        ),
        (
            point(0, 1),
            point(15, 1),
            point(28, 6),
            point(25, 58),
            point(18, 105),
            point(9, 125),
            point(0, 132),
        ),
        (
            point(0, 1),
            point(20, 1),
            point(39, 7),
            point(53, 20),
            point(60, 38),
            point(55, 67),
            point(39, 99),
            point(20, 120),
            point(0, 132),
        ),
    )
    for panel, color in zip(
        panels,
        ("#A8CFD8", "#FBF5E5", "#F2DDA6", "#FBF5E5", "#A8CFD8"),
    ):
        draw.polygon(panel, fill=color)
    draw.line(envelope + [envelope[0]], fill=outline, width=max(1, round(2 * scale)))
    draw.line(
        (point(-15, 126), point(-8, 143)),
        fill=outline,
        width=max(1, round(2 * scale)),
    )
    draw.line(
        (point(15, 126), point(8, 143)),
        fill=outline,
        width=max(1, round(2 * scale)),
    )
    basket = (
        point(-10, 142)[0],
        point(-10, 142)[1],
        point(10, 160)[0],
        point(10, 160)[1],
    )
    draw.rounded_rectangle(
        basket,
        radius=max(1, round(3 * scale)),
        fill="#B99168",
        outline=outline,
        width=max(1, round(2 * scale)),
    )


def draw_hero_background(draw: ImageDraw.ImageDraw) -> None:
    start = (250, 248, 242)
    end = (220, 239, 247)
    for x in range(IMAGE_SIZE[0]):
        ratio = x / (IMAGE_SIZE[0] - 1)
        color = tuple(
            round(start[channel] * (1 - ratio) + end[channel] * ratio)
            for channel in range(3)
        )
        draw.line((x, 0, x, 342), fill=color)

    draw_cloud(draw, 665, 178, 1.15)
    draw_cloud(draw, 1024, 115, 0.84)
    draw.ellipse((470, 256, 870, 352), fill=COLORS["hill"])
    draw.ellipse((670, 245, 1140, 352), fill=COLORS["hill_dark"])
    draw.ellipse((887, 267, 1210, 352), fill="#B8D3AD")
    for tree_x, tree_y, tree_scale in ((670, 296, 1.0), (1025, 291, 1.12)):
        draw.line(
            (tree_x, tree_y + 31, tree_x, tree_y - 15),
            fill="#78946F",
            width=5,
        )
        for leaf_x, leaf_y, radius in (
            (-14, -12, 14),
            (0, -24, 17),
            (14, -12, 14),
        ):
            x = round(tree_x + leaf_x * tree_scale)
            y = round(tree_y + leaf_y * tree_scale)
            r = round(radius * tree_scale)
            draw.ellipse(
                (x - r, y - r, x + r, y + r),
                fill="#9FC397",
            )
    draw_hot_air_balloon(draw, 842, 40, 1.04)


def format_date(value: str) -> str:
    parsed = date.fromisoformat(value)
    return f"{parsed.month}/{parsed.day}({WEEKDAYS[parsed.weekday()]})"


def build_caption(records: list[dict[str, Any]]) -> str:
    first_date = date.fromisoformat(records[0]["valid_date"])
    last_date = date.fromisoformat(records[-1]["valid_date"])
    return (
        f"【堺の気球｜14日間の予報】\n"
        f"{first_date.month}/{first_date.day}〜{last_date.month}/{last_date.day}の"
        "「飛ぶ期待度」をまとめました。\n"
        "「高め・中程度・低め」は試験モデルによる相対評価です。"
        "開催確率や運行の確定情報ではありません。\n"
        "14日先の過去検証の正答率は63.0%、運休割合ベースラインは74.0%で、"
        "他の日数の精度は未検証です。\n"
        "本日の運行情報は公式発表をご確認ください。\n"
        "詳しい予報・最新の更新はプロフィールのリンクからご覧ください。\n"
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
    expected_dates = [
        (today + timedelta(days=offset)).isoformat() for offset in range(1, 15)
    ]
    if [record.get("valid_date") for record in records] != expected_dates:
        raise ValueError("Forecast records must cover tomorrow through 14 days ahead")
    if model.get("expectation_score_bands") != EXPECTATION_SCORE_BANDS:
        raise ValueError("Model expectation score bands do not match the renderer")

    image = Image.new("RGB", IMAGE_SIZE, COLORS["background"])
    draw = ImageDraw.Draw(image)
    draw_hero_background(draw)
    fonts = {
        "brand": find_font(font_path, 25),
        "heading": find_title_font(font_path, 52),
        "title": find_title_font(font_path, 96),
        "date_range": find_font(font_path, 34),
        "footer": find_font(font_path, 21),
    }

    draw_hot_air_balloon(draw, 72, 32, 0.19)
    draw.text(
        (96, 48),
        "おおさか堺バルーン｜14日間の予報",
        font=fonts["brand"],
        fill=COLORS["green"],
        anchor="lm",
    )
    draw.text((58, 77), "明日から14日間の", font=fonts["heading"], fill=COLORS["ink"])
    draw.text((58, 145), "気球予報", font=fonts["title"], fill=COLORS["ink"])
    draw.rounded_rectangle(
        (60, 267, 415, 307),
        radius=20,
        fill="#FFFEFB",
        outline="#DBD8CE",
        width=1,
    )
    draw.text(
        (237, 287),
        "試験モデルによる参考情報",
        font=fonts["footer"],
        fill=COLORS["muted"],
        anchor="mm",
    )
    draw.text(
        (64, 313),
        f"{format_date(records[0]['valid_date'])}〜"
        f"{format_date(records[-1]['valid_date'])}",
        font=fonts["date_range"],
        fill=COLORS["ink"],
    )
    draw.text((560, 330), "飛ぶ期待度", font=fonts["footer"], fill=COLORS["ink"])

    left = 28
    top = 371
    gap_x = 12
    gap_y = 18
    cell_width = 136
    cell_height = 235
    tier_colors = {
        "high": (COLORS["high_bg"], COLORS["high_line"], "#205C34"),
        "medium": (COLORS["medium_bg"], COLORS["medium_line"], "#80510C"),
        "low": (COLORS["low_bg"], COLORS["low_line"], "#833B37"),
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
            (x + 1, y + 4, x + cell_width + 1, y + cell_height + 4),
            radius=18,
            fill=COLORS["shadow"],
        )
        draw.rounded_rectangle(
            (x, y, x + cell_width, y + cell_height),
            radius=18,
            fill=COLORS["card"],
            outline=border,
            width=1,
        )
        center_x = x + cell_width // 2
        is_weekend = date.fromisoformat(record["valid_date"]).weekday()
        draw.text(
            (center_x, y + 25),
            format_date(record["valid_date"]),
            font=fit_font(
                draw, format_date(record["valid_date"]), font_path, 24, cell_width - 12
            ),
            fill=(
                "#4D7895"
                if is_weekend == 5
                else "#B86E5D"
                if is_weekend == 6
                else COLORS["ink"]
            ),
            anchor="mm",
        )
        weather_code = weather.get("weather_code")
        has_forecast = record.get("valid_hour_count") == 24
        if has_forecast:
            icon = Image.new("RGBA", (100, 100))
            draw_weather_icon(
                ImageDraw.Draw(icon),
                weather_code if isinstance(weather_code, int) else None,
                50,
                50,
            )
            icon = icon.resize((130, 130), Image.Resampling.LANCZOS)
            image.paste(icon, (center_x - 65, y + 37), icon)
        weather_label = (
            WEATHER_LABELS.get(weather_code, "天気情報なし")
            if has_forecast
            else "データなし"
        )
        draw.text(
            (center_x, y + 165),
            weather_label,
            font=fit_font(draw, weather_label, font_path, 24, cell_width - 12),
            fill=COLORS["ink"],
            anchor="mm",
        )
        pill_width = cell_width - 20
        draw.rounded_rectangle(
            (
                x + 10,
                y + 190,
                x + 10 + pill_width,
                y + 226,
            ),
            radius=12,
            fill=background,
            outline=border,
            width=1,
        )
        draw.text(
            (center_x, y + 208),
            EXPECTATION_LABELS[tier],
            font=fit_font(
                draw, EXPECTATION_LABELS[tier], font_path, 24, pill_width - 8
            ),
            fill=foreground,
            anchor="mm",
        )

    draw.rounded_rectangle(
        (44, 897, 1036, 1024),
        radius=24,
        fill="#FFF2D0",
        outline="#E8C77B",
        width=2,
    )
    draw.text(
        (540, 933),
        "開催確率ではありません",
        font=find_font(font_path, 36),
        fill=COLORS["ink"],
        anchor="mm",
    )
    draw.text(
        (540, 986),
        "本日・最終判断は公式発表をご確認ください",
        font=find_font(font_path, 26),
        fill=COLORS["ink"],
        anchor="mm",
    )
    draw.text(
        (540, 1053),
        "14日先の検証：正答率63.0%／単純基準（運休割合）74.0%（他は未検証）",
        font=fonts["footer"],
        fill=COLORS["muted"],
        anchor="mm",
    )
    draw.text(
        (540, 1085),
        f"更新日 {today.year}/{today.month}/{today.day}｜予報データ：Open-Meteo",
        font=fonts["footer"],
        fill=COLORS["muted"],
        anchor="mm",
    )
    draw.rounded_rectangle(
        (80, 1140, 1000, 1232),
        radius=46,
        fill="#245D8C",
    )
    draw.text(
        (540, 1186),
        "最新の予報はプロフィールから ›",
        font=find_font(font_path, 36),
        fill="#FFFFFF",
        anchor="mm",
    )
    draw.text(
        (540, 1285),
        "「高め・中程度・低め」は飛ぶ期待度の相対評価です",
        font=fonts["footer"],
        fill=COLORS["muted"],
        anchor="mm",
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
            build_caption(records),
            encoding="utf-8",
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        print(f"Instagram image generation failed: {exc}", file=sys.stderr)
        return 1

    print(f"Created 14-day Instagram forecast image: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
