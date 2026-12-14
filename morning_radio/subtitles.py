"""Bilingual subtitle timing (SRT + ASS).

Layout rule: Chinese on top, English below, matching the narration
word for word. Timing is estimated from character count unless explicit
durations are supplied; always re-check against the real narration audio.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Cue:
    start: float  # seconds
    end: float
    zh: str
    en: str


def estimate_durations(lines_zh: list[str], total_seconds: float = 22.0,
                       min_seconds: float = 2.0) -> list[float]:
    """Split total runtime proportionally to Chinese character count."""
    if not lines_zh:
        return []
    weights = [max(len(s.strip()), 4) for s in lines_zh]
    raw = [total_seconds * w / sum(weights) for w in weights]
    # Enforce a minimum, then rescale the rest.
    durations = [max(r, min_seconds) for r in raw]
    scale = total_seconds / sum(durations)
    return [round(d * scale, 3) for d in durations]


def rescale_durations(durations: list[float], total_seconds: float) -> list[float]:
    """Scale shot durations to the *actual* narration audio length.

    Timing estimated from character count drifts from a real recording;
    when the voice track is measured (e.g. with ffprobe), rescale every
    cue proportionally so subtitles end exactly with the narration
    instead of running ahead of or behind it.
    """
    if total_seconds <= 0:
        raise ValueError("total_seconds must be positive")
    if not durations or any(d <= 0 for d in durations):
        raise ValueError("durations must all be positive")
    scale = total_seconds / sum(durations)
    scaled = [round(d * scale, 3) for d in durations]
    # Absorb rounding drift into the last cue so the total is exact.
    scaled[-1] = round(scaled[-1] + (total_seconds - sum(scaled)), 3)
    return scaled


def spoken_chars(text: str) -> int:
    """Characters actually spoken (punctuation/space do not take time)."""
    return sum(1 for ch in text if ch.isalnum())


def narration_pace(lines_zh: list[str], total_seconds: float) -> float:
    """Spoken Chinese characters per second at the given runtime."""
    if total_seconds <= 0:
        raise ValueError("total_seconds must be positive")
    return sum(spoken_chars(s) for s in lines_zh) / total_seconds


def build_cues(pairs: list[tuple[str, str]], total_seconds: float = 22.0,
               durations: list[float] | None = None,
               start_offset: float = 0.0) -> list[Cue]:
    if durations is None:
        durations = estimate_durations([zh for zh, _ in pairs], total_seconds)
    if len(durations) != len(pairs):
        raise ValueError("durations length must match number of lines")
    cues, t = [], start_offset
    for (zh, en), dur in zip(pairs, durations):
        cues.append(Cue(round(t, 3), round(t + dur, 3), zh, en))
        t += dur
    return cues


def _srt_time(s: float) -> str:
    ms = int(round(s * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    sec, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


def _ass_time(s: float) -> str:
    cs = int(round(s * 100))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6_000)
    sec, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{sec:02d}.{cs:02d}"


def to_srt(cues: list[Cue]) -> str:
    blocks = []
    for i, c in enumerate(cues, 1):
        blocks.append(f"{i}\n{_srt_time(c.start)} --> {_srt_time(c.end)}\n{c.zh}\n{c.en}\n")
    return "\n".join(blocks)


def _ass_escape(text: str) -> str:
    # Braces start ASS override tags and raw newlines break the event line.
    return (text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
            .replace("\r\n", "\\N").replace("\n", "\\N"))


def to_ass(cues: list[Cue], width: int = 1920, height: int = 1080) -> str:
    """ASS with Chinese (larger) above English (smaller), bottom-centred."""
    zh_size = max(36, height // 22)
    en_size = max(24, height // 34)
    header = f"""[Script Info]
Title: Morning Radio bilingual subtitles
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ZH,Microsoft YaHei,{zh_size},&H00FFFFFF,&H000000FF,&H80000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,40,40,{height // 9},1
Style: EN,Arial,{en_size},&H00E8E8E8,&H000000FF,&H80000000,&H64000000,0,0,0,0,100,100,0,0,1,2,1,2,40,40,{height // 22},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for c in cues:
        events.append(f"Dialogue: 0,{_ass_time(c.start)},{_ass_time(c.end)},ZH,,0,0,0,,{_ass_escape(c.zh)}")
        events.append(f"Dialogue: 0,{_ass_time(c.start)},{_ass_time(c.end)},EN,,0,0,0,,{_ass_escape(c.en)}")
    return header + "\n".join(events) + "\n"
