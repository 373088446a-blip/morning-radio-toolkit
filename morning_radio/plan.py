"""Episode plan: the single source of truth for one day's video."""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import date

from .copywriting import generate_copy
from .datecard import make_date_card
from .special_days import special_day_note
from .subtitles import build_cues, narration_pace

LAYOUTS = {
    "horizontal": (1920, 1080),  # Douyin 横屏
    "vertical": (1080, 1920),    # TikTok / Douyin 竖屏 9:16
}

# A shot's visual may be a still image instead of a clip — above all the
# opening date-card PNG. Assembly loops it for the shot's duration and
# footage QA checks its size but not a (nonexistent) clip length.
STILL_IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


def is_still_image(path: str) -> bool:
    return path.lower().endswith(STILL_IMAGE_SUFFIXES)


@dataclass
class Shot:
    line_zh: str
    line_en: str
    footage: str = ""        # path to real filmed/stock clip for THIS line
    shot_hint: str = ""
    duration: float = 0.0    # filled from subtitle timing


@dataclass
class EpisodePlan:
    day: str
    theme: str
    layout: str = "horizontal"
    total_seconds: float = 22.0
    date_card: dict = field(default_factory=dict)
    shots: list[Shot] = field(default_factory=list)
    narration_audio: str = ""   # natural narration, moderate pace
    music_audio: str = ""       # gentle piano, kept under the voice
    music_volume: float = 0.18
    # The piano bed is looped and cut at total_seconds; without fades it
    # starts and stops abruptly under the narration. Fade it in gently
    # and out over the closing blessing (0 disables either fade).
    music_fade_in_seconds: float = 0.8
    music_fade_out_seconds: float = 2.5
    special_day_note: str = ""  # memorial-day / festival warning, if any

    @property
    def size(self) -> tuple[int, int]:
        return LAYOUTS[self.layout]

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_dict(cls, data: dict) -> "EpisodePlan":
        """Build a plan from parsed JSON, checking every field's type.

        Plans are hand-edited (footage paths, durations), and the
        classic slips — a number quoted as ``"22"``, a field blanked
        to ``null``, ``true`` for a duration — used to load fine and
        then crash ``check``/``subtitles``/``build`` with a raw
        TypeError traceback far from the field at fault (verified).
        Reject them here, naming the field. The input dict is not
        mutated, so callers may reuse it.
        """
        if not isinstance(data, dict):
            raise ValueError(
                f"计划应为 JSON 对象，实际是 {_type_name(data)}")
        data = dict(data)
        unknown = sorted(set(data) - _PLAN_FIELDS)
        if unknown:
            raise ValueError(
                f"计划里有不认识的字段 {unknown}（拼写错了？），"
                f"可用字段：{sorted(_PLAN_FIELDS)}")
        for name in ("day", "theme"):
            if name not in data:
                raise ValueError(f"计划缺少必填字段 {name}")
            _require_str(name, data[name])
        for name in _PLAN_STR_FIELDS - {"day", "theme"}:
            if name in data:
                _require_str(name, data[name])
        for name in _PLAN_NUMBER_FIELDS:
            if name in data:
                data[name] = _require_number(name, data[name])
        if "date_card" in data and not isinstance(data["date_card"], dict):
            raise ValueError(
                f"date_card 应为 JSON 对象，实际是 "
                f"{_type_name(data['date_card'])}")
        raw_shots = data.pop("shots", [])
        if not isinstance(raw_shots, list):
            raise ValueError(
                f"shots 应为镜头列表，实际是 {_type_name(raw_shots)}")
        shots = [_shot_from_dict(i, s) for i, s in enumerate(raw_shots, 1)]
        return cls(shots=shots, **data)

    @classmethod
    def from_json(cls, text: str) -> "EpisodePlan":
        return cls.from_dict(json.loads(text))


_PLAN_STR_FIELDS = {"day", "theme", "layout", "narration_audio",
                    "music_audio", "special_day_note"}
_PLAN_NUMBER_FIELDS = {"total_seconds", "music_volume",
                       "music_fade_in_seconds", "music_fade_out_seconds"}
_PLAN_FIELDS = (_PLAN_STR_FIELDS | _PLAN_NUMBER_FIELDS
                | {"date_card", "shots"})
_SHOT_STR_FIELDS = {"line_zh", "line_en", "footage", "shot_hint"}
_SHOT_FIELDS = _SHOT_STR_FIELDS | {"duration"}


def _type_name(value) -> str:
    return {type(None): "null", bool: "true/false", str: "字符串",
            list: "列表", dict: "对象"}.get(type(value),
                                            type(value).__name__)


def _require_str(name: str, value) -> None:
    if not isinstance(value, str):
        raise ValueError(
            f"{name} 应为字符串，实际是 {_type_name(value)}："
            "检查这个字段是不是填错了")


def _require_number(name: str, value) -> float:
    # bool is an int subclass: total_seconds: true would silently
    # become a 1-second episode instead of an obvious typo.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        hint = "（去掉数字外面的引号）" if isinstance(value, str) else ""
        raise ValueError(
            f"{name} 应为数字，实际是 {_type_name(value)}{hint}")
    return float(value)


def _shot_from_dict(index: int, data) -> Shot:
    if not isinstance(data, dict):
        raise ValueError(
            f"第{index}个镜头应为 JSON 对象，实际是 {_type_name(data)}")
    unknown = sorted(set(data) - _SHOT_FIELDS)
    if unknown:
        raise ValueError(
            f"第{index}个镜头里有不认识的字段 {unknown}（拼写错了？），"
            f"可用字段：{sorted(_SHOT_FIELDS)}")
    data = dict(data)
    for name in ("line_zh", "line_en"):
        if name not in data:
            raise ValueError(f"第{index}个镜头缺少必填字段 {name}")
    for name in _SHOT_STR_FIELDS:
        if name in data:
            _require_str(f"第{index}个镜头的 {name}", data[name])
    if "duration" in data:
        data["duration"] = _require_number(
            f"第{index}个镜头的 duration", data["duration"])
    return Shot(**data)


def make_plan(d: date, layout: str = "horizontal", theme: str | None = None,
              total_seconds: float = 22.0) -> EpisodePlan:
    if layout not in LAYOUTS:
        raise ValueError(f"layout must be one of {list(LAYOUTS)}")
    copy = generate_copy(d, theme)
    cues = build_cues([(l.zh, l.en) for l in copy.lines], total_seconds)
    shots = [
        Shot(line_zh=l.zh, line_en=l.en, shot_hint=l.shot_hint,
             duration=round(c.end - c.start, 3))
        for l, c in zip(copy.lines, cues)
    ]
    # Default fades (0.8 + 2.5) assume the usual ~22s episode; on a
    # short plan they would exceed the total and validate/build would
    # refuse a plan this function just generated. Scale them down
    # proportionally so a generated plan is always buildable as-is.
    fade_in, fade_out = 0.8, 2.5
    if fade_in + fade_out > total_seconds:
        scale = total_seconds / (fade_in + fade_out)
        fade_in, fade_out = round(fade_in * scale, 3), round(fade_out * scale, 3)
    return EpisodePlan(
        day=d.isoformat(), theme=copy.theme, layout=layout,
        total_seconds=total_seconds,
        date_card=make_date_card(d).to_dict(), shots=shots,
        music_fade_in_seconds=fade_in, music_fade_out_seconds=fade_out,
        special_day_note=special_day_note(d) or "",
    )


def validate_plan(plan: EpisodePlan, narration_text: str | None = None) -> list[str]:
    """Return a list of problems (empty == OK). Plain-language warnings."""
    problems: list[str] = []
    if plan.special_day_note.startswith("⚠"):
        problems.append(plan.special_day_note)
    if plan.layout not in LAYOUTS:
        problems.append(f"未知版式 {plan.layout!r}，应为 horizontal 或 vertical")
    # NaN/Infinity slip through every range comparison below (all
    # comparisons with NaN are False), and Python's json module reads
    # them back from a hand-edited plan file, so finiteness is checked
    # explicitly for every timing number.
    if not math.isfinite(plan.total_seconds) or plan.total_seconds <= 0:
        problems.append(
            f"total_seconds 是 {plan.total_seconds}，应为正数（通常 22）")
    if not 0.0 <= plan.music_volume <= 1.0:
        problems.append(
            f"music_volume 是 {plan.music_volume}，应在 0 到 1 之间"
            "（0.18 左右是钢琴垫在旁白下面的常用值）")
    for field_name, fade in (("music_fade_in_seconds", plan.music_fade_in_seconds),
                             ("music_fade_out_seconds", plan.music_fade_out_seconds)):
        if (not math.isfinite(fade) or fade < 0
                or (math.isfinite(plan.total_seconds)
                    and plan.total_seconds > 0
                    and fade > plan.total_seconds)):
            problems.append(
                f"{field_name} 是 {fade}s，应在 0 到总时长 "
                f"{plan.total_seconds:g}s 之间（0 表示不淡入/淡出）")
    if (math.isfinite(plan.total_seconds) and plan.total_seconds > 0
            and math.isfinite(plan.music_fade_in_seconds)
            and math.isfinite(plan.music_fade_out_seconds)
            and plan.music_fade_in_seconds + plan.music_fade_out_seconds
            > plan.total_seconds):
        problems.append(
            "钢琴淡入+淡出时长超过总时长，音乐还没淡入完就开始淡出了："
            "缩短 music_fade_in_seconds / music_fade_out_seconds")
    if not plan.shots:
        problems.append("没有镜头：至少需要日期卡 + 街景 + 结尾祝福")
    for i, shot in enumerate(plan.shots, 1):
        if not shot.line_zh.strip():
            problems.append(f"第{i}个镜头没有中文台词")
        if not shot.line_en.strip():
            problems.append(f"第{i}个镜头没有英文翻译（双语字幕要求中英都有）")
        if not shot.footage:
            if i == 1:
                problems.append("第1个镜头还没有素材：填日期卡 PNG（date-card --png 生成）"
                                "或一段开场素材，不然开场台词没有画面")
            else:
                problems.append(f"第{i}个镜头还没有素材：每句台词要配一段真实街景（{shot.shot_hint}）")
        if not math.isfinite(shot.duration) or shot.duration <= 0:
            problems.append(f"第{i}个镜头时长是 {shot.duration}s，应为正数")
    if (plan.shots and math.isfinite(plan.total_seconds)
            and plan.total_seconds > 0):
        pace = narration_pace([s.line_zh for s in plan.shots], plan.total_seconds)
        if pace > 5.0:
            problems.append(
                f"旁白语速约 {pace:.1f} 字/秒，太快了：删减文案或延长总时长，"
                "早安电台要适中、像聊天")
        elif pace < 2.2:
            problems.append(
                f"旁白语速约 {pace:.1f} 字/秒，太慢了：会有大段空档，"
                "补一句文案或缩短总时长")
    total = sum(s.duration for s in plan.shots)
    if (plan.shots and math.isfinite(total)
            and math.isfinite(plan.total_seconds)
            and abs(total - plan.total_seconds) > 0.5):
        problems.append(f"镜头总时长 {total:.1f}s 与目标 {plan.total_seconds:.0f}s 差太多")
    if narration_text is not None:
        subtitle_text = "".join(s.line_zh for s in plan.shots)
        if subtitle_text.replace(" ", "") != narration_text.replace(" ", ""):
            problems.append("字幕与旁白不一致：字幕必须和旁白一字一句对得上")
    return problems
