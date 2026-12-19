"""Date-card data for the opening frame of a morning-radio video."""
from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from .lunar import LunarDate, solar_to_lunar

_WEEKDAY_ZH = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
_WEEKDAY_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@dataclass(frozen=True)
class DateCard:
    solar: str            # 2026-12-12
    month_day: str        # 12/12
    weekday_zh: str       # 星期六
    weekday_en: str       # Saturday
    lunar: str            # 冬月初四
    lunar_year: int
    greeting_zh: str      # 早安，今天是十二月十二日，星期六
    greeting_en: str

    def to_dict(self) -> dict:
        return asdict(self)


_CN_NUM = "一二三四五六七八九十"


def _cn_number(n: int) -> str:
    if n <= 10:
        return _CN_NUM[n - 1]
    if n < 20:
        return "十" + _CN_NUM[n - 11]
    tens, ones = divmod(n, 10)
    return _CN_NUM[tens - 1] + "十" + (_CN_NUM[ones - 1] if ones else "")


def make_date_card(d: date) -> DateCard:
    lunar: LunarDate = solar_to_lunar(d)
    return DateCard(
        solar=d.isoformat(),
        month_day=f"{d.month:02d}/{d.day:02d}",
        weekday_zh=_WEEKDAY_ZH[d.weekday()],
        weekday_en=_WEEKDAY_EN[d.weekday()],
        lunar=str(lunar),
        lunar_year=lunar.year,
        greeting_zh=f"早安，今天是{_cn_number(d.month)}月{_cn_number(d.day)}日，{_WEEKDAY_ZH[d.weekday()]}",
        greeting_en=f"Good morning. Today is {_WEEKDAY_EN[d.weekday()]}, {d.strftime('%B')} {d.day}.",
    )


def render_date_card_text(card: DateCard) -> str:
    """Plain-text layout of the card (renderer-agnostic)."""
    return "\n".join([
        card.month_day,
        f"农历{card.lunar}",
        card.weekday_zh,
        card.greeting_zh,
    ])


@dataclass(frozen=True)
class DateCardLine:
    text: str
    font_px: int
    color: tuple[int, int, int]
    bold: bool
    center_x: int
    center_y: int


def date_card_layout(card: DateCard, size=(1920, 1080)) -> list[DateCardLine]:
    """Line positions for the PNG card, centred in the platform safe area.

    Margins match ``morning_radio.qa.safe_area_rect`` (right 17% for the
    like/comment rail, bottom 21% for author/caption, left 4%, top 3%),
    so a vertical card is not centred under the player's UI. Kept pure
    (no Pillow) so the layout is testable anywhere.
    """
    width, height = size
    left, top = round(width * 0.04), round(height * 0.03)
    safe_w = width - left - round(width * 0.17)
    safe_h = height - top - round(height * 0.21)
    base = min(width, height)
    specs = [
        (card.month_day, round(base * 0.20), (180, 40, 40), True),
        (f"农历{card.lunar}  {card.weekday_zh}", round(base * 0.065), (60, 60, 60), False),
        (card.greeting_zh, round(base * 0.05), (60, 60, 60), False),
        (card.greeting_en, round(base * 0.038), (120, 120, 120), False),
    ]
    gap = round(base * 0.045)
    total = sum(px for _, px, _, _ in specs) + gap * (len(specs) - 1)
    y = top + (safe_h - total) // 2
    lines = []
    for text, px, color, bold in specs:
        lines.append(DateCardLine(text, px, color, bold,
                                  left + safe_w // 2, y + px // 2))
        y += px + gap
    return lines


# Fonts with Chinese glyphs, in preference order. DejaVu (the old default)
# has none, so 农历/星期 rendered as tofu boxes.
_CJK_FONTS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-{weight}.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-{weight}.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "C:/Windows/Fonts/msyh{bold_suffix}.ttc",
    "C:/Windows/Fonts/simhei.ttf",
]


def find_cjk_font(bold: bool = False) -> str | None:
    """First available font that can actually draw Chinese, or None.

    ``MORNING_RADIO_FONT`` overrides the search (point it at any .ttf/.ttc).
    """
    override = os.environ.get("MORNING_RADIO_FONT")
    if override:
        return override if Path(override).exists() else None
    for template in _CJK_FONTS:
        path = template.format(weight="Bold" if bold else "Regular",
                               bold_suffix="bd" if bold else "")
        if Path(path).exists():
            return path
    return None


def render_date_card_png(card: DateCard, out_path: str, size=(1920, 1080)) -> str:
    """Render the PNG date card if Pillow is available.

    Draws month/day, lunar date + weekday, and the bilingual greeting,
    centred in the platform safe area with a CJK-capable font; each line
    shrinks to fit the safe width instead of running under the UI rail.
    Raises RuntimeError with a clear message when Pillow is missing,
    so callers can fall back to text/ffmpeg drawtext instead.
    """
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:  # pragma: no cover - depends on env
        raise RuntimeError(
            "Pillow is not installed; install it (pip install Pillow) "
            "or use render_date_card_text() / ffmpeg drawtext."
        ) from exc
    img = Image.new("RGB", size, (250, 247, 240))
    draw = ImageDraw.Draw(img)
    safe_w = size[0] - round(size[0] * 0.04) - round(size[0] * 0.17)
    for line in date_card_layout(card, size):
        font_path = find_cjk_font(line.bold)
        px = line.font_px
        while True:
            try:
                font = (ImageFont.truetype(font_path, px) if font_path
                        else ImageFont.load_default())
            except OSError:  # pragma: no cover
                font = ImageFont.load_default()
                break
            if draw.textlength(line.text, font=font) <= safe_w or px <= 12:
                break
            px = max(12, int(px * 0.9))
        draw.text((line.center_x, line.center_y), line.text,
                  fill=line.color, font=font, anchor="mm")
    img.save(out_path)
    return out_path
