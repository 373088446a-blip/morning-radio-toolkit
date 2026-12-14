"""Date-card data for the opening frame of a morning-radio video."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date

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


def render_date_card_png(card: DateCard, out_path: str, size=(1920, 1080)) -> str:
    """Render a simple PNG date card if Pillow is available.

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
    try:
        big = ImageFont.truetype("DejaVuSans-Bold.ttf", size[1] // 5)
        small = ImageFont.truetype("DejaVuSans.ttf", size[1] // 14)
    except OSError:  # pragma: no cover
        big = small = ImageFont.load_default()
    draw.text((size[0] // 2, size[1] // 3), card.month_day,
              fill=(180, 40, 40), font=big, anchor="mm")
    draw.text((size[0] // 2, size[1] // 2),
              f"农历{card.lunar}  {card.weekday_zh}",
              fill=(60, 60, 60), font=small, anchor="mm")
    img.save(out_path)
    return out_path
