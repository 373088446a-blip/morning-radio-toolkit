"""Fresh daily copy templates.

Rules baked in from production experience:
- Copy must be fresh every day; never reuse yesterday's lines.
- Narration is natural and conversational, not a reading of on-screen text.
- Subtitles must match the narration word for word (enforced in plan QA).
- One footage shot per narration line.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .datecard import make_date_card

# (theme, [(zh, en), ...]) — opening greeting is prepended automatically.
# 12 themes, deliberately not a multiple of 7: with exactly 7 themes the
# rotation locked to the weekday, so every Tuesday (say) repeated the
# same copy verbatim (95% bigram similarity a week apart, which the
# freshness check itself would flag). 12 keeps consecutive days fresh
# and drifts against the week, so a theme returns on a different
# weekday each cycle.
_THEMES: list[tuple[str, list[tuple[str, str]]]] = [
    ("慢下来", [
        ("把脚步放慢一点，看看身边的风景。", "Slow your steps a little, and look at the view around you."),
        ("喝一杯温热的茶，让心里也暖起来。", "Have a warm cup of tea, and let your heart warm up too."),
        ("愿你今天，心安、事顺、人和。", "May your day be peaceful, smooth, and kind."),
    ]),
    ("向光而行", [
        ("清晨的光落在肩上，新的一天开始了。", "Morning light falls on your shoulders; a new day begins."),
        ("昨天的烦恼，就留在昨天吧。", "Leave yesterday's worries in yesterday."),
        ("愿你眼里有光，心中有爱，脚下有路。", "May your eyes hold light, your heart hold love, and your feet find the road."),
    ]),
    ("珍惜当下", [
        ("街边的早餐摊冒着热气，生活就是这样朴素。", "Steam rises from the breakfast stall; life is simple like this."),
        ("给家人发一句问候，给自己一个微笑。", "Send your family a greeting, and give yourself a smile."),
        ("愿你今天的每一步，都走得踏实安稳。", "May every step you take today be steady and sure."),
    ]),
    ("心怀感恩", [
        ("谢谢每一个平凡的清晨，让我们重新出发。", "Thank every ordinary morning for letting us start again."),
        ("路边的花开了，日子也在慢慢变好。", "The roadside flowers are blooming, and life is slowly getting better."),
        ("愿好运像阳光一样，洒满你的一天。", "May good luck fill your day like sunlight."),
    ]),
    ("从容前行", [
        ("不慌不忙，把手边的小事一件件做好。", "No rush — do the small things at hand, one by one."),
        ("风会吹散乌云，太阳总会出来。", "The wind will scatter the clouds; the sun will always come out."),
        ("愿你从容自在，笑对生活。", "May you stay calm and free, and smile at life."),
    ]),
    ("温暖相伴", [
        ("清晨的街道渐渐热闹起来，人间烟火最抚人心。", "The morning street comes alive; everyday warmth soothes the heart."),
        ("不管多忙，都要好好吃饭，好好休息。", "However busy you are, eat well and rest well."),
        ("愿你被这个世界温柔以待。", "May the world treat you gently."),
    ]),
    ("新的开始", [
        ("新的一天，新的希望，新的开始。", "A new day, new hope, a new beginning."),
        ("把目标写下来，一步一步去实现。", "Write your goal down, and reach it step by step."),
        ("愿你今天收获满满，不负时光。", "May your day be fruitful and worthy of the time."),
    ]),
    ("平安是福", [
        ("清晨的菜市场人来人往，日子热热闹闹。", "The morning market bustles with people; life is lively and warm."),
        ("出门慢一点，路上注意安全。", "Take it easy heading out, and stay safe on the road."),
        ("愿你和家人平安健康，笑口常开。", "May you and your family stay safe and healthy, and smile often."),
    ]),
    ("坚持热爱", [
        ("喜欢的事，值得每天花一点时间。", "What you love is worth a little time every day."),
        ("哪怕进步很小，也是在往前走。", "Even small progress is still moving forward."),
        ("愿你的坚持，慢慢开出花来。", "May your persistence slowly blossom."),
    ]),
    ("善待自己", [
        ("累了就歇一歇，不必事事硬撑。", "Rest when you are tired; you do not have to push through everything."),
        ("给自己倒杯水，也给心情放个假。", "Pour yourself a glass of water, and give your mood a break too."),
        ("愿你今天轻松一点，快乐一点。", "May today feel a little lighter and happier for you."),
    ]),
    ("脚踏实地", [
        ("把今天的事做好，就是最好的准备。", "Doing today's work well is the best preparation."),
        ("一步一个脚印，路自然越走越宽。", "One steady step at a time, and the road widens as you go."),
        ("愿你的努力，都有回音。", "May all your efforts be answered."),
    ]),
    ("保持微笑", [
        ("对迎面走来的人，轻轻点个头。", "Give a gentle nod to the people you pass."),
        ("笑一笑，很多烦恼就没那么重了。", "Smile, and many worries feel less heavy."),
        ("愿你的笑容，照亮这一整天。", "May your smile light up the whole day."),
    ]),
]


@dataclass(frozen=True)
class CopyLine:
    zh: str
    en: str
    shot_hint: str = ""


@dataclass(frozen=True)
class DailyCopy:
    day: str
    theme: str
    lines: tuple[CopyLine, ...]

    @property
    def narration_zh(self) -> str:
        return "".join(line.zh for line in self.lines)


THEME_NAMES: tuple[str, ...] = tuple(name for name, _ in _THEMES)


def theme_for_date(d: date) -> str:
    """Deterministic daily rotation; consecutive days never repeat."""
    return _THEMES[d.toordinal() % len(_THEMES)][0]


def generate_copy(d: date, theme: str | None = None) -> DailyCopy:
    card = make_date_card(d)
    chosen = None
    for name, lines in _THEMES:
        if theme is None and name == theme_for_date(d):
            chosen = (name, lines)
        if theme is not None and name == theme:
            chosen = (name, lines)
    if chosen is None:
        raise ValueError(f"unknown theme {theme!r}; choices: {list(THEME_NAMES)}")
    name, body = chosen
    lines = [CopyLine(card.greeting_zh + "。", card.greeting_en, "日期卡开场 / date card")]
    hints = ["街景实拍，与台词对应", "生活细节特写", "红花特写收尾 / red flower close-up"]
    for i, (zh, en) in enumerate(body):
        lines.append(CopyLine(zh, en, hints[min(i, len(hints) - 1)]))
    return DailyCopy(day=d.isoformat(), theme=name, lines=tuple(lines))


def _bigrams(text: str) -> set[str]:
    cleaned = "".join(ch for ch in text if ch.isalnum())
    return {cleaned[i:i + 2] for i in range(len(cleaned) - 1)}


def copy_similarity(a: str, b: str) -> float:
    """Character-bigram Jaccard similarity, 0..1 (works for Chinese copy)."""
    sa, sb = _bigrams(a), _bigrams(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def freshness_warnings(today_zh: str, recent_zh: list[str],
                       threshold: float = 0.35) -> list[str]:
    """Warn when today's narration is too close to a recent episode's.

    Daily copy must be fresh; reusing yesterday's lines is the fastest
    way to look like a batch-produced account.
    """
    warnings = []
    for i, old in enumerate(recent_zh):
        sim = copy_similarity(today_zh, old)
        if sim >= threshold:
            warnings.append(
                f"文案与第 {i + 1} 个旧计划相似度 {sim:.0%}，"
                f"超过 {threshold:.0%}，建议换文案")
    return warnings
