"""Command line interface: python -m morning_radio <command>."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .copywriting import THEME_NAMES, freshness_warnings
from .datecard import make_date_card, render_date_card_png, render_date_card_text
from .ffmpeg_build import run_build
from .plan import EpisodePlan, make_plan, validate_plan
from .qa import check_audio, check_footage, filming_checklist
from .subtitles import build_cues, rescale_durations, to_ass, to_srt


def _parse_date(text: str | None) -> date:
    return date.fromisoformat(text) if text else date.today()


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
        plan = make_plan(_parse_date(args.date), args.layout, args.theme)
        text = plan.to_json()
        if args.out:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
            print(f"已写入 {args.out}（主题：{plan.theme}，{len(plan.shots)} 个镜头）")
        else:
            print(text)
        return 0

    plan = EpisodePlan.from_json(Path(args.plan_file).read_text(encoding="utf-8"))

    if args.command == "subtitles":
        durations = [s.duration for s in plan.shots]
        if args.audio_seconds:
            durations = rescale_durations(durations, args.audio_seconds)
        cues = build_cues(
            [(s.line_zh, s.line_en) for s in plan.shots],
            plan.total_seconds,
            durations=durations,
        )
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
            old = EpisodePlan.from_json(Path(f).read_text(encoding="utf-8"))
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
