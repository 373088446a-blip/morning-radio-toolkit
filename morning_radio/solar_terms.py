"""The 24 solar terms (二十四节气), computed from the Sun's longitude.

A solar term begins the moment the Sun's apparent ecliptic longitude
crosses a multiple of 15°. Dates are reckoned in Beijing time (UTC+8),
the way Chinese almanacs print them. The low-precision Meeus solar
longitude used here is good to about 0.01° (roughly a quarter hour of
solar motion), which matched every published 2026 term date when
checked; still, treat a term landing within an hour of midnight as
"verify against an almanac before publishing", same as the lunar date.

Each term carries a one-line copy hint for the morning video, so a
冬至 episode talks about 饺子 and the longest night instead of generic
sunshine.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

_BEIJING = timezone(timedelta(hours=8))


@dataclass(frozen=True)
class SolarTerm:
    name: str          # 冬至
    longitude: int     # apparent solar longitude, degrees (270 for 冬至)
    copy_hint: str     # 文案提示


# In calendar order starting from 小寒 (early January).
_TERMS: tuple[SolarTerm, ...] = (
    SolarTerm("小寒", 285, "天冷了，提醒大家添衣保暖，喝点热的。"),
    SolarTerm("大寒", 300, "一年最冷的时候，文案讲坚持和盼春。"),
    SolarTerm("立春", 315, "春天开始了，文案讲新的希望、万物复苏。"),
    SolarTerm("雨水", 330, "春雨贵如油，画面可以拍雨后街道。"),
    SolarTerm("惊蛰", 345, "春雷响、万物醒，文案讲唤醒和出发。"),
    SolarTerm("春分", 0, "昼夜平分，文案讲平衡和不偏不倚。"),
    SolarTerm("清明", 15, "清明既是节气也是祭扫日：文案要肃穆，缅怀先人，不要欢快祝福。"),
    SolarTerm("谷雨", 30, "春雨润百谷，文案讲耕耘和播种希望。"),
    SolarTerm("立夏", 45, "夏天开始了，文案讲生长和热情。"),
    SolarTerm("小满", 60, "小满未满，文案讲知足和留有余地。"),
    SolarTerm("芒种", 75, "忙着播种收获，文案讲勤劳和珍惜时间。"),
    SolarTerm("夏至", 90, "白天最长，文案讲光明和珍惜时光；注意防暑。"),
    SolarTerm("小暑", 105, "开始热了，提醒大家防暑、多喝水。"),
    SolarTerm("大暑", 120, "一年最热，文案讲静心和清凉。"),
    SolarTerm("立秋", 135, "秋天开始了，文案讲收获和凉爽。"),
    SolarTerm("处暑", 150, "暑气渐退，文案讲天凉好个秋。"),
    SolarTerm("白露", 165, "露水凝结，早晚凉了，提醒添衣。"),
    SolarTerm("秋分", 180, "昼夜平分，文案讲丰收和感恩。"),
    SolarTerm("寒露", 195, "露水更凉，文案讲保暖和养生。"),
    SolarTerm("霜降", 210, "开始有霜，文案讲秋意深、注意保暖。"),
    SolarTerm("立冬", 225, "冬天开始了，文案讲藏养和温暖。"),
    SolarTerm("小雪", 240, "开始下雪，画面可以拍初雪街景。"),
    SolarTerm("大雪", 255, "雪下大了，文案讲银装素裹、注意防滑保暖。"),
    SolarTerm("冬至", 270, "夜最长、昼最短，北方吃饺子南方吃汤圆，文案讲团圆和盼春。"),
)


def _sun_longitude(dt: datetime) -> float:
    """Apparent ecliptic longitude of the Sun, degrees (Meeus, low precision)."""
    jd = dt.timestamp() / 86400.0 + 2440587.5
    t = (jd - 2451545.0) / 36525.0
    mean_long = 280.46646 + t * (36000.76983 + 0.0003032 * t)
    mean_anom = math.radians(357.52911 + t * (35999.05029 - 0.0001537 * t))
    centre = (
        (1.914602 - t * (0.004817 + 0.000014 * t)) * math.sin(mean_anom)
        + (0.019993 - 0.000101 * t) * math.sin(2 * mean_anom)
        + 0.000289 * math.sin(3 * mean_anom)
    )
    omega = math.radians(125.04 - 1934.136 * t)
    apparent = mean_long + centre - 0.00569 - 0.00478 * math.sin(omega)
    return apparent % 360.0


def _crossing(year: int, longitude: int) -> datetime:
    """Beijing-time instant the Sun reaches ``longitude`` in ``year``."""
    def signed_gap(dt: datetime) -> float:
        return (_sun_longitude(dt) - longitude + 180.0) % 360.0 - 180.0

    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    prev_t, prev_gap = start, signed_gap(start)
    for i in range(1, 371):
        t = start + timedelta(days=i)
        gap = signed_gap(t)
        if prev_gap < 0 <= gap:
            lo, hi = prev_t, t
            for _ in range(48):  # bisect to well under a minute
                mid = lo + (hi - lo) / 2
                if signed_gap(mid) < 0:
                    lo = mid
                else:
                    hi = mid
            return hi.astimezone(_BEIJING)
        prev_t, prev_gap = t, gap
    raise ValueError(f"no crossing of {longitude}° found in {year}")


def solar_terms_in_year(year: int) -> list[tuple[date, SolarTerm]]:
    """All 24 term dates (Beijing) in a year, in calendar order."""
    return [(_crossing(year, term.longitude).date(), term) for term in _TERMS]


def solar_term_on(d: date) -> SolarTerm | None:
    """The solar term beginning on ``d`` (Beijing date), else None."""
    for term_date, term in solar_terms_in_year(d.year):
        if term_date == d:
            return term
    return None


def next_solar_term(d: date) -> tuple[date, SolarTerm]:
    """The first solar term strictly after ``d`` (for planning ahead)."""
    for year in (d.year, d.year + 1):
        for term_date, term in solar_terms_in_year(year):
            if term_date > d:
                return term_date, term
    raise AssertionError("unreachable: every year has 24 terms")
