"""Footage checklist / QA.

Hard rules from production:
- Real filmed footage only; no AI street imagery.
- True HD originals; never upscale or crop a small clip into blur.
- Footage must match the narration line it sits under.
- Stock-footage montages carry platform "self-only visibility" risk;
  self-filmed footage is preferred. Preview first, publish only on OK.
"""
from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .plan import EpisodePlan, is_still_image


@dataclass(frozen=True)
class ClipInfo:
    path: str
    # Displayed dimensions: already swapped for 90/270-degree rotation,
    # so a vertical phone clip reports 1080x1920, not its stored 1920x1080.
    width: int
    height: int
    duration: float
    fps: float
    rotation: int = 0


def _stream_rotation(stream: dict) -> int:
    """Rotation in degrees from Display Matrix side data or legacy tag."""
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            return int(round(float(side["rotation"]))) % 360
    tag = stream.get("tags", {}).get("rotate")
    return int(float(tag)) % 360 if tag is not None else 0


def parse_probe_json(data: dict, path: str) -> ClipInfo:
    """Turn ffprobe JSON into ClipInfo (pure, so it is testable)."""
    stream = data["streams"][0]
    width, height = int(stream["width"]), int(stream["height"])
    rotation = _stream_rotation(stream)
    if rotation % 180 == 90:
        width, height = height, width
    fps = 0.0
    for key in ("avg_frame_rate", "r_frame_rate"):
        num, _, den = str(stream.get(key, "0/1")).partition("/")
        if float(den or 1) and float(num):
            fps = float(num) / float(den or 1)
            break
    # Still images (date-card PNG) may report no format duration at all.
    duration = data.get("format", {}).get("duration")
    return ClipInfo(path, width, height,
                    float(duration) if duration else 0.0, round(fps, 2),
                    rotation)


def probe_clip(path: str) -> ClipInfo:
    """Read clip metadata with ffprobe (JSON output)."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_streams", "-show_format", "-of", "json", path],
        capture_output=True, text=True, check=True,
    )
    return parse_probe_json(json.loads(out.stdout), path)


def parse_format_duration(data: dict) -> float:
    """Container duration in seconds from ffprobe JSON (0 if absent)."""
    duration = data.get("format", {}).get("duration")
    return float(duration) if duration else 0.0


def probe_audio_duration(path: str) -> float:
    """Read an audio file's duration with ffprobe (JSON output)."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-of", "json", path],
        capture_output=True, text=True, check=True,
    )
    return parse_format_duration(json.loads(out.stdout))


def check_audio(plan: EpisodePlan,
                probe_duration=probe_audio_duration) -> list[str]:
    """Warnings for missing audio / narration that would be clipped.

    Assembly caps the output at total_seconds, so a narration longer
    than that loses its last words without any error. A shorter
    narration is fine: the piano bed (trimmed to total_seconds) fills
    the tail and fades out. Music length itself does not matter — it
    is looped. Empty narration/music paths mean "not recorded yet"
    and are left to validate_plan's workflow, not flagged here.
    """
    problems: list[str] = []
    for label, path in (("旁白", plan.narration_audio),
                        ("钢琴音乐", plan.music_audio)):
        if path and not Path(path).exists():
            problems.append(f"{label}文件不存在：{path}")
    if plan.narration_audio and Path(plan.narration_audio).exists():
        seconds = probe_duration(plan.narration_audio)
        if seconds <= 0:
            problems.append(
                f"读不到旁白时长：{plan.narration_audio}，确认它是可播放的音频")
        elif seconds > plan.total_seconds + 0.05:
            problems.append(
                f"旁白 {seconds:.1f}s 长于总时长 {plan.total_seconds:g}s，"
                "结尾会被截断：延长 total_seconds（镜头时长也要跟着拉长）"
                "或把旁白读快一点重录")
    return problems


def check_footage(plan: EpisodePlan, probe=probe_clip) -> list[str]:
    """Warnings for missing / low-res / too-short / reused footage.

    Empty == OK. Reuse is flagged because a shot has no trim offset:
    the same file assigned to two shots replays the identical segment
    from its start under two different lines (the classic copy-paste
    slip when filling in footage paths by hand), instead of each line
    getting its own matched scene.
    """
    width, height = plan.size
    problems: list[str] = []
    seen: dict[tuple[int, int], int] = {}  # (device, inode) -> first shot
    for i, shot in enumerate(plan.shots, 1):
        if not shot.footage:
            hint = ("填日期卡 PNG 或开场素材" if i == 1 else shot.shot_hint)
            problems.append(f"第{i}镜头缺素材：{shot.line_zh}（{hint}）")
            continue
        path = Path(shot.footage)
        if not path.exists():
            problems.append(f"第{i}镜头素材不存在：{shot.footage}")
            continue
        # Identity by device+inode, so the same clip reached via a
        # relative path, an absolute path or a symlink still counts.
        stat = path.stat()
        first = seen.setdefault((stat.st_dev, stat.st_ino), i)
        if first != i:
            problems.append(
                f"第{i}镜头和第{first}镜头用了同一段素材（{shot.footage}）："
                "同一文件会从头原样重播，每句台词换一段对得上的画面")
        info = probe(shot.footage)
        if info.width < width or info.height < height:
            problems.append(
                f"第{i}镜头素材只有 {info.width}x{info.height}，低于目标 {width}x{height}："
                "不要放大凑数，会糊，换高清原片"
            )
        # A still image is looped to the shot length at build time, so
        # only real clips can be too short for their line.
        if not is_still_image(shot.footage) and info.duration + 0.05 < shot.duration:
            problems.append(
                f"第{i}镜头素材时长 {info.duration:.1f}s 短于台词 {shot.duration:.1f}s"
            )
    return problems


def filming_checklist(plan: EpisodePlan) -> str:
    """Shot list to hand to whoever films the street scenes."""
    orientation = "横屏 16:9" if plan.layout == "horizontal" else "竖屏 9:16"
    lines = [
        f"拍摄清单 {plan.day}（{orientation}，每段 3-4 秒，拿稳手机）",
        "要求：真实街景实拍、高清原片、画面与台词对应、结尾红花特写。",
    ]
    for i, shot in enumerate(plan.shots, 1):
        lines.append(f"{i}. [{shot.duration:.1f}s] {shot.line_zh} —— {shot.shot_hint}")
    return "\n".join(lines)


def safe_area_rect(width: int, height: int) -> tuple[int, int, int, int]:
    """Text-safe rectangle (x, y, w, h) inside platform UI overlays.

    Short-video players cover the right edge (like/comment rail) and the
    bottom (author name + caption). Keep burned-in text inside this rect
    or the platform UI will hide it. Margins scale with frame size:
    right 17%, bottom 21%, left/top 4%/3%.
    """
    left = round(width * 0.04)
    top = round(height * 0.03)
    right = round(width * 0.17)
    bottom = round(height * 0.21)
    return left, top, width - left - right, height - top - bottom


def check_text_box(width: int, height: int, box: tuple[int, int, int, int]) -> list[str]:
    """Warn when a text box (x, y, w, h) sticks out of the safe area."""
    sx, sy, sw, sh = safe_area_rect(width, height)
    x, y, w, h = box
    problems = []
    if x < sx:
        problems.append(f"文字框左边 {x}px 超出安全区（应 ≥{sx}px）")
    if y < sy:
        problems.append(f"文字框顶部 {y}px 超出安全区（应 ≥{sy}px）")
    if x + w > sx + sw:
        problems.append("文字框右边会被点赞/评论栏盖住，往左收")
    if y + h > sy + sh:
        problems.append("文字框底部会被作者名和文案盖住，往上收")
    return problems
