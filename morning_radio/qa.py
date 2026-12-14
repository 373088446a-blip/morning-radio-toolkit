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

from .plan import EpisodePlan


@dataclass(frozen=True)
class ClipInfo:
    path: str
    width: int
    height: int
    duration: float
    fps: float


def probe_clip(path: str) -> ClipInfo:
    """Read clip metadata with ffprobe (JSON output)."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate:format=duration",
         "-of", "json", path],
        capture_output=True, text=True, check=True,
    )
    data = json.loads(out.stdout)
    stream = data["streams"][0]
    num, _, den = stream.get("r_frame_rate", "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    return ClipInfo(path, int(stream["width"]), int(stream["height"]),
                    float(data["format"]["duration"]), round(fps, 2))


def check_footage(plan: EpisodePlan, probe=probe_clip) -> list[str]:
    """Warnings for missing / low-res / too-short footage. Empty == OK."""
    width, height = plan.size
    problems: list[str] = []
    for i, shot in enumerate(plan.shots, 1):
        if i == 1:
            continue  # date-card opening
        if not shot.footage:
            problems.append(f"第{i}镜头缺素材：{shot.line_zh}（{shot.shot_hint}）")
            continue
        if not Path(shot.footage).exists():
            problems.append(f"第{i}镜头素材不存在：{shot.footage}")
            continue
        info = probe(shot.footage)
        if info.width < width or info.height < height:
            problems.append(
                f"第{i}镜头素材只有 {info.width}x{info.height}，低于目标 {width}x{height}："
                "不要放大凑数，会糊，换高清原片"
            )
        if info.duration + 0.05 < shot.duration:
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
