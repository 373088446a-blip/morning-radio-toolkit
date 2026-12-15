"""Special-day guard: days where cheerful morning copy would be wrong.

A daily morning video must not greet a national memorial day with
red roses and a smile. ``special_day_note`` returns a plain-language
warning for such dates (and a gentle note for major solar terms /
festivals), or ``None`` for ordinary days. The plan carries the note
so it is seen before filming or publishing, not after.
"""
from __future__ import annotations

from datetime import date

from .solar_terms import solar_term_on

# (month, day) -> (name, guidance). Memorial days: solemn or skip.
MEMORIAL_DAYS = {
    (7, 7): ("七七事变纪念日", "文案要肃穆，不要用欢快祝福和红花收尾；停更一天也可以。"),
    (9, 18): ("九一八事变纪念日", "文案要肃穆，不要用欢快祝福和红花收尾；停更一天也可以。"),
    (9, 30): ("烈士纪念日", "文案要肃穆，以缅怀为主，不要用欢快祝福收尾。"),
    (12, 13): ("南京大屠杀死难者国家公祭日",
               "文案要肃穆、画面降饱和，去掉咖啡和红玫瑰段；停更一天也是稳妥选择。"),
}

# Fixed-date festivals worth a themed (still warm) greeting.
FESTIVALS = {
    (1, 1): ("元旦", "可以做新年主题：新的一年、新的开始。"),
    (5, 1): ("劳动节", "可以致敬劳动者，街景多拍清晨忙碌的人。"),
    (10, 1): ("国庆节", "可以做家国主题，画面庄重喜庆。"),
}


def special_day_note(d: date) -> str | None:
    """Return a warning/note for special dates, else None."""
    key = (d.month, d.day)
    if key in MEMORIAL_DAYS:
        name, guidance = MEMORIAL_DAYS[key]
        return f"⚠ {d.isoformat()} 是{name}。{guidance}发布前先确认，宁可停更也不要发欢快版。"
    if key in FESTIVALS:
        name, guidance = FESTIVALS[key]
        return f"今天是{name}。{guidance}"
    term = solar_term_on(d)
    if term is not None:
        # 清明 is both a term and a tomb-sweeping day: keep it solemn.
        solemn = "⚠ " if term.name == "清明" else ""
        return (f"{solemn}今天是{term.name}（节气）。{term.copy_hint}"
                "交节日期发布前对照黄历核对一遍。")
    return None
