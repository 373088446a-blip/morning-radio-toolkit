"""Command line interface: python -m morning_radio <command>."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from datetime import date
from pathlib import Path

from .copywriting import THEME_NAMES, freshness_warnings
from .datecard import make_date_card, render_date_card_png, render_date_card_text
from .ffmpeg_build import run_build
from .plan import LAYOUTS, EpisodePlan, make_plan, validate_plan
from .qa import check_audio, check_footage, filming_checklist
from .subtitles import build_cues, rescale_durations, to_ass, to_srt


def _parse_date(text: str | None) -> date:
    if not text:
        return date.today()
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(
            f"日期 {text!r} 不对，应为 YYYY-MM-DD，如 2026-12-12") from None


def _load_plan(path: str) -> EpisodePlan:
    """Read a plan file, naming the file in plain language on failure.

    A typo'd path, a half-saved file or a hand-edit that broke the JSON
    used to surface as a raw FileNotFoundError / JSONDecodeError /
    TypeError traceback that never said which file was at fault.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(
            f"读不到计划文件 {path}：{exc.strerror or exc}") from None
    try:
        return EpisodePlan.from_json(text)
    except (json.JSONDecodeError, TypeError, AttributeError,
            ValueError) as exc:
        raise ValueError(
            f"计划文件 {path} 不是有效的计划 JSON（{exc}）："
            "用 plan 命令重新生成，或对照 examples/ 里的格式检查") from None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="morning_radio",
        description="早安电台视频工具包 / Morning-radio video toolkit",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("date-card", help="生成日期卡数据（公历/星期/农历）")
    p.add_argument("--date", help="YYYY-MM-DD，默认今天")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.add_argument("--png", help="渲染 PNG 日期卡到此路径（需要 Pillow）")
    p.add_argument("--layout", choices=["horizontal", "vertical"],
                   default="horizontal", help="PNG 尺寸：横屏1920x1080 / 竖屏1080x1920")

    p = sub.add_parser("plan", help="生成一集的完整计划 JSON")
    p.add_argument("--date", help="YYYY-MM-DD，默认今天")
    p.add_argument("--layout", choices=["horizontal", "vertical"], default="horizontal",
                   help="horizontal=抖音横屏, vertical=TikTok竖屏9:16")
    p.add_argument("--theme", choices=THEME_NAMES,
                   help="文案主题，默认按日期轮换（12 个主题）")
    p.add_argument("--total-seconds", type=float, default=22.0,
                   help="视频总时长（秒），默认 22；镜头时长按台词字数分配")
    p.add_argument("--out", help="写入文件，默认打印到终端")

    p = sub.add_parser("subtitles", help="由计划生成双语字幕 SRT/ASS")
    p.add_argument("plan_file", help="plan 命令生成的 JSON")
    p.add_argument("--format", choices=["srt", "ass"], default="ass")
    p.add_argument("--audio-seconds", type=float,
                   help="真实旁白音频时长（秒）：字幕按比例对齐到旁白结尾")
    p.add_argument("--out", help="写入文件，默认打印到终端")

    p = sub.add_parser("check", help="检查计划与素材（缺素材/低清/时长）")
    p.add_argument("plan_file")

    p = sub.add_parser("checklist", help="打印拍摄清单")
    p.add_argument("plan_file")

    p = sub.add_parser("freshness", help="检查今日文案与旧计划是否太像")
    p.add_argument("plan_file")
    p.add_argument("--against", nargs="+", required=True,
                   help="旧计划 JSON，可多个")

    p = sub.add_parser("build", help="拼装视频（默认 dry-run，只打印 ffmpeg 命令）")
    p.add_argument("plan_file")
    p.add_argument("--subtitles", required=True, help="ASS 字幕文件")
    p.add_argument("--out", default="morning-radio.mp4")
    p.add_argument("--run", action="store_true", help="真的执行 ffmpeg（默认只预览命令）")

    args = parser.parse_args(argv)
    try:
        return _run(args)
    except subprocess.CalledProcessError as exc:
        print(f"出错：ffmpeg 执行失败（退出码 {exc.returncode}），"
              "看上面的 ffmpeg 输出找原因", file=sys.stderr)
        return 2
    except OSError as exc:
        if exc.filename == "ffmpeg":
            print("出错：找不到 ffmpeg，先安装 ffmpeg 再拼装", file=sys.stderr)
        else:
            where = f" {exc.filename}" if exc.filename else ""
            print(f"出错：读写{where} 失败：{exc.strerror or exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"出错：{exc}", file=sys.stderr)
        return 2


def _run(args) -> int:

    if args.command == "date-card":
        card = make_date_card(_parse_date(args.date))
        if args.png:
            size = (1920, 1080) if args.layout == "horizontal" else (1080, 1920)
            try:
                render_date_card_png(card, args.png, size=size)
            except RuntimeError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            print(f"已写入 {args.png}（{size[0]}x{size[1]}）")
            return 0
        print(json.dumps(card.to_dict(), ensure_ascii=False, indent=2)
              if args.json else render_date_card_text(card))
        return 0

    if args.command == "plan":
        if not math.isfinite(args.total_seconds) or args.total_seconds <= 0:
            raise ValueError(
                f"--total-seconds 是 {args.total_seconds}，应为正数秒，"
                "如 22（默认）或 18")
        plan = make_plan(_parse_date(args.date), args.layout, args.theme,
                         total_seconds=args.total_seconds)
        text = plan.to_json()
        if args.out:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
            print(f"已写入 {args.out}（主题：{plan.theme}，{len(plan.shots)} 个镜头）")
        else:
            print(text)
        return 0

    plan = _load_plan(args.plan_file)

    if args.command == "subtitles":
        durations = [s.duration for s in plan.shots]
        # `is not None`, not truthiness: --audio-seconds 0 used to be
        # silently ignored, emitting subtitles aligned to nothing.
        if args.audio_seconds is not None:
            if not math.isfinite(args.audio_seconds) or args.audio_seconds <= 0:
                raise ValueError(
                    f"--audio-seconds 是 {args.audio_seconds}，应为真实旁白"
                    "时长的正数秒，如 20.5")
            durations = rescale_durations(durations, args.audio_seconds)
        cues = build_cues(
            [(s.line_zh, s.line_en) for s in plan.shots],
            plan.total_seconds,
            durations=durations,
        )
        if plan.layout not in LAYOUTS:
            raise ValueError(
                f"未知版式 {plan.layout!r}，应为 horizontal 或 vertical")
        width, height = plan.size
        text = to_srt(cues) if args.format == "srt" else to_ass(cues, width, height)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"已写入 {args.out}")
        else:
            print(text, end="")
        return 0

    if args.command == "check":
        problems = validate_plan(plan) + check_footage(plan) + check_audio(plan)
        # validate_plan and check_footage both flag missing footage; dedupe.
        problems = list(dict.fromkeys(problems))
        if problems:
            print("发现问题：")
            for problem in problems:
                print(f"  - {problem}")
            return 1
        print("检查通过：计划完整，素材齐全。")
        return 0

    if args.command == "checklist":
        print(filming_checklist(plan))
        return 0

    if args.command == "freshness":
        today = "".join(s.line_zh for s in plan.shots)
        recent = []
        for f in args.against:
            old = _load_plan(f)
            recent.append("".join(s.line_zh for s in old.shots))
        warnings = freshness_warnings(today, recent)
        if warnings:
            print("文案不够新：")
            for w in warnings:
                print(f"  - {w}")
            return 1
        print("文案新鲜度检查通过：与旧计划不重复。")
        return 0

    if args.command == "build":
        print(run_build(plan, args.subtitles, args.out, dry_run=not args.run))
        if not args.run:
            print("\n(dry-run：未执行。确认无误后加 --run 真正拼装。)", file=sys.stderr)
        return 0

    return 2  # pragma: no cover


if __name__ == "__main__":
    raise SystemExit(main())
