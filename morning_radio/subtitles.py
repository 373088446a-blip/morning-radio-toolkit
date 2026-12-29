"""Bilingual subtitle timing (SRT + ASS).

Layout rule: Chinese on top, English below, matching the narration
word for word. Timing is estimated from character count unless explicit
durations are supplied; always re-check against the real narration audio.
"""
from __future__ import annotations

import math
import unicodedata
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
    if not math.isfinite(total_seconds) or total_seconds <= 0:
        raise ValueError("total_seconds must be positive")
    if not math.isfinite(min_seconds) or min_seconds < 0:
        raise ValueError("min_seconds must not be negative")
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
    # NaN passes "<= 0" checks (comparisons with NaN are False), so a
    # --audio-seconds nan would otherwise rescale every cue to NaN.
    if not math.isfinite(total_seconds) or total_seconds <= 0:
        raise ValueError("total_seconds must be positive")
    if not durations or any(not math.isfinite(d) or d <= 0 for d in durations):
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
    if not math.isfinite(total_seconds) or total_seconds <= 0:
        raise ValueError("total_seconds must be positive")
    return sum(spoken_chars(s) for s in lines_zh) / total_seconds


def build_cues(pairs: list[tuple[str, str]], total_seconds: float = 22.0,
               durations: list[float] | None = None,
               start_offset: float = 0.0) -> list[Cue]:
    if durations is None:
        durations = estimate_durations([zh for zh, _ in pairs], total_seconds)
    if len(durations) != len(pairs):
        raise ValueError("durations length must match number of lines")
    # A hand-edited plan can carry 0/negative/NaN shot durations; without
    # this they became cues that end before they start (or at NaN), which
    # players silently drop or mis-time.
    if any(not math.isfinite(d) or d <= 0 for d in durations):
        raise ValueError("durations must all be positive")
    if not math.isfinite(start_offset) or start_offset < 0:
        raise ValueError("start_offset must not be negative")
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


def _char_width(ch: str, font_px: int) -> float:
    """Rough rendered width: CJK/fullwidth glyphs take a full em,
    Latin about half. Deliberately a touch conservative so wrapped
    lines stay inside the safe area in a real player."""
    if ch == " ":
        return font_px * 0.3
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return float(font_px)
    return font_px * 0.55


def text_width_px(text: str, font_px: int) -> float:
    return sum(_char_width(ch, font_px) for ch in text)


def wrap_subtitle_text(text: str, max_width_px: float, font_px: int) -> list[str]:
    """Wrap one subtitle line to fit ``max_width_px`` at ``font_px``.

    Chinese has no spaces, so it breaks between characters, preferring
    to break just after punctuation; English breaks at word boundaries
    (a single word longer than the line is hard-split as a last resort).
    """
    if max_width_px <= 0 or font_px <= 0:
        raise ValueError("max_width_px and font_px must be positive")
    if "\n" in text:  # explicit line breaks are kept, each part wrapped
        lines: list[str] = []
        for part in text.split("\n"):
            lines.extend(wrap_subtitle_text(part, max_width_px, font_px))
        return lines
    text = text.strip()
    if not text:
        return [""]
    if text_width_px(text, font_px) <= max_width_px:
        return [text]
    if " " in text and not any(
            unicodedata.east_asian_width(ch) in ("W", "F") for ch in text):
        lines, current = [], ""
        for word in text.split(" "):
            candidate = f"{current} {word}".strip()
            if current and text_width_px(candidate, font_px) > max_width_px:
                lines.append(current)
                current = word
            else:
                current = candidate
            while text_width_px(current, font_px) > max_width_px:
                cut = max(1, int(max_width_px / (font_px * 0.55)))
                lines.append(current[:cut])
                current = current[cut:]
        if current:
            lines.append(current)
        return lines
    lines, current = [], ""
    for ch in text:
        if current and text_width_px(current + ch, font_px) > max_width_px:
            # Prefer breaking after punctuation if one is near the end.
            cut = len(current)
            for i in range(len(current) - 1, max(len(current) - 6, 0), -1):
                if current[i] in "，。、；：！？,.!?;:":
                    cut = i + 1
                    break
            lines.append(current[:cut])
            current = current[cut:] + ch
        else:
            current += ch
    if current:
        lines.append(current)
    return lines


def _ass_escape(text: str) -> str:
    # Braces start ASS override tags and raw newlines break the event line.
    return (text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
            .replace("\r\n", "\\N").replace("\n", "\\N"))


def to_ass(cues: list[Cue], width: int = 1920, height: int = 1080) -> str:
    """ASS with Chinese (larger) above English (smaller), bottom-centred.

    Font size scales with the *short* side: scaling with height made
    vertical (1080x1920) subtitles 87px, so a 17-character line ran
    ~1480px wide and was clipped, and the bottom margins sat inside
    the player's author/caption block. Lines are now wrapped to the
    platform safe area (margins match ``qa.safe_area_rect``: left 4%,
    right 17% for the like rail, bottom 21% for the caption), and the
    Chinese block sits above the tallest English block so the two
    never overlap or jump between cues.
    """
    short = min(width, height)
    zh_size = max(36, short // 22)
    en_size = max(24, short // 34)
    margin_l = round(width * 0.04)
    margin_r = round(width * 0.17)
    safe_w = width - margin_l - margin_r
    en_margin_v = round(height * 0.21) + round(short * 0.02)
    wrapped = [
        (wrap_subtitle_text(c.zh, safe_w, zh_size),
         wrap_subtitle_text(c.en, safe_w, en_size))
        for c in cues
    ]
    max_en_lines = max((len(en) for _, en in wrapped), default=1)
    zh_margin_v = en_margin_v + round(max_en_lines * en_size * 1.25) + round(short * 0.015)
    header = f"""[Script Info]
Title: Morning Radio bilingual subtitles
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ZH,Microsoft YaHei,{zh_size},&H00FFFFFF,&H000000FF,&H80000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,1,2,{margin_l},{margin_r},{zh_margin_v},1
Style: EN,Arial,{en_size},&H00E8E8E8,&H000000FF,&H80000000,&H64000000,0,0,0,0,100,100,0,0,1,2,1,2,{margin_l},{margin_r},{en_margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for c, (zh_lines, en_lines) in zip(cues, wrapped):
        zh = "\\N".join(_ass_escape(line) for line in zh_lines)
        en = "\\N".join(_ass_escape(line) for line in en_lines)
        events.append(f"Dialogue: 0,{_ass_time(c.start)},{_ass_time(c.end)},ZH,,0,0,0,,{zh}")
        events.append(f"Dialogue: 0,{_ass_time(c.start)},{_ass_time(c.end)},EN,,0,0,0,,{en}")
    return header + "\n".join(events) + "\n"
