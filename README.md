# 早安电台视频工具包 · Morning Radio Toolkit

把每天一条的「早安电台」短视频制作流程做成可复用的小工具：
日期卡开场（公历 + 星期 + **核实过的农历**）→ 真实街景实拍蒙太奇 →
结尾祝福 + 红花特写，约 22 秒，中英双语字幕，温柔钢琴垫底。

A small toolkit that turns a daily "morning radio" short-video workflow
into reusable code: date-card opening (Gregorian date, weekday, and a
**verified Chinese lunar date**) → real street-footage montage → closing
blessing with a red-flower close-up, ~22 seconds, bilingual subtitles,
gentle piano under a natural narration.

## 制作原则 / Production rules (baked into the code)

- **农历必须核实**，不能从前一天往后数。转换算法覆盖 1900–2100，
  并用黄历核对过：2026-12-05 十月廿七、12-08 十月三十、12-12 冬月初四。
  *Always verify the lunar date; never count forward from yesterday's card.*
- **文案每天换新**，12 个主题按日轮换，相邻两天不重复；主题数不是 7 的倍数，
  不会每周同一天重复同一套文案。
  *Fresh copy daily; themes rotate so consecutive days differ.*
- **真实实拍，不要 AI 街景**；素材要高清原片，不放大凑数（会糊，QA 会拦）。
  *Real filmed footage only, true HD originals — no upscaling into blur.*
- **一句台词配一段画面**，画面内容要对得上台词。
  *One shot per narration line, matched to what the line says.*
- **旁白自然连贯**（像聊天，不是逐字读字幕），语速适中；
  **字幕和旁白一字一句对得上**，中文在上、英文在下。
  *Natural narration; subtitles match it word for word, Chinese above English.*
- **横竖两版**：抖音横屏 1920×1080、TikTok 竖屏 1080×1920；
  竖版从素材重新排版，不把横版硬裁小，日期卡和字幕不会被切掉。
  *Horizontal and vertical layouts; vertical is re-laid-out from source.*
- **先预览、确认后再发布**；现成素材拼的视频有被平台限流的风险，
  自己拍的街景更稳妥。*Preview first; publish only after approval.*

## 安装 / Install

只需要 Python 3.10+ 和 ffmpeg（拼装视频时用）。无第三方依赖；
可选 Pillow 用于渲染 PNG 日期卡。

Requires Python 3.10+ and ffmpeg (for assembly). No third-party
dependencies; Pillow is optional for PNG date cards.

```bash
git clone <this-repo>
cd morning-radio-toolkit
python3 -m morning_radio --help
```

## 快速开始 / Quickstart

```bash
# 1. 日期卡：公历 / 星期 / 农历
python3 -m morning_radio date-card --date 2026-12-12
# 12/12
# 农历冬月初四
# 星期六
# 早安，今天是十二月十二日，星期六

# 1b. 渲染 PNG 日期卡（需要 Pillow；竖版加 --layout vertical）
python3 -m morning_radio date-card --date 2026-12-12 --png date-card.png

# 2. 生成一集计划（文案、镜头、时长、拍摄提示；总时长默认 22 秒，
#    可用 --total-seconds 18 改短/改长，镜头时长会自动按台词分配）
python3 -m morning_radio plan --date 2026-12-12 --layout vertical \
    --out examples/plan-2026-12-12-vertical.json

# 3. 打印拍摄清单，照着拍街景（每段 3-4 秒，拿稳）
python3 -m morning_radio checklist examples/plan-2026-12-12-vertical.json

# 4. 把素材路径填进计划 JSON 后，生成双语字幕
python3 -m morning_radio subtitles examples/plan-2026-12-12-vertical.json \
    --format ass --out examples/subtitles-2026-12-12.ass

# 5. 检查素材（缺素材 / 低清 / 时长不够 / 同一段素材重复用都会报出来）
python3 -m morning_radio check examples/plan-2026-12-12-vertical.json

# 6. 拼装（默认 dry-run，只打印 ffmpeg 命令；确认后加 --run）
python3 -m morning_radio build examples/plan-2026-12-12-vertical.json \
    --subtitles examples/subtitles-2026-12-12.ass --out morning.mp4
```

## 作为库使用 / Library use

```python
from datetime import date
from morning_radio import make_date_card, make_plan, solar_to_lunar

print(solar_to_lunar(date(2026, 12, 12)))   # 冬月初四
print(make_date_card(date(2026, 12, 12)).greeting_zh)
plan = make_plan(date(2026, 12, 12), layout="vertical")
print(plan.to_json())
```

## 项目结构 / Layout

```
morning_radio/
  lunar.py         农历转换（1900-2100，黄历核对）
  datecard.py      日期卡数据与渲染
  copywriting.py   每日文案主题轮换
  subtitles.py     双语字幕时间轴（SRT / ASS）
  plan.py          一集计划（JSON）与校验
  ffmpeg_build.py  ffmpeg 拼装命令生成（dry-run 默认）
  solar_terms.py   二十四节气（太阳黄经计算，北京时间）+ 每节气文案提示
  special_days.py  特殊日守卫（公祭日/纪念日肃穆提醒、节日与节气提示）
  qa.py            素材检查（ffprobe 分辨率/时长，含手机旋转元数据）与拍摄清单
  cli.py           命令行入口
examples/          示例计划与字幕
tests/             单元测试（python3 -m unittest discover -s tests）
```

## 测试 / Tests

```bash
python3 -m unittest discover -s tests -v
```

## 说明 / Notes

- 节气当天计划里会自动带文案提示（如冬至讲饺子团圆、清明肃穆缅怀）；节气按太阳黄经计算、北京时间定日，2026 年 24 个节气已与黄历表逐一核对，交节接近午夜时发布前再对照黄历。
- 字幕时间轴默认按台词字数估算；量到真实旁白时长后，用 `subtitles --audio-seconds <秒>` 按比例对齐到旁白结尾。`check` 还会提醒语速过快（>5 字/秒）或过慢（<2.2 字/秒）。
- PNG 日期卡自动找带中文字形的字体（找不到时可用环境变量 `MORNING_RADIO_FONT` 指定字体文件），文字居中在平台安全区内，不会被右侧点赞栏和底部文案盖住。把日期卡 PNG 填进计划第 1 个镜头的 `footage`，拼装时会自动循环撑满开场时长；任何镜头缺素材时 `build` 会直接报错指出是第几个镜头，不会悄悄跳过导致字幕和画面错位。
- ASS 双语字幕同样收进安全区：字号按画面短边算（竖屏不会过大），中文按标点、英文按单词自动换行，底部边距避开作者名和文案区，中文在英文上方不重叠。
- 旁白和钢琴混音时音量按计划里的数值原样生效（旁白 1.0、钢琴默认 `music_volume` 0.18 垫在人声下面，取值范围 0–1）；不会被 ffmpeg 的 `amix` 默认归一化再砍一半。钢琴是循环垫底、到片尾截断的，所以默认淡入 0.8 秒、结尾祝福上淡出 2.5 秒（计划里 `music_fade_in_seconds` / `music_fade_out_seconds` 可改，0 为不淡）；旁白不做淡入淡出，免得吃掉头尾的字。旁白比总时长短没关系，钢琴会垫满结尾再淡出；旁白比总时长长会被截掉最后几个字，`check` 会提前提醒（音频文件不存在也会报）。素材、旁白或钢琴文件损坏/没下载完、把音频填进素材位，`check` 也会逐个指出是哪个镜头、哪个文件，不会直接报错崩掉；没装 ffmpeg（找不到 ffprobe）会明确提醒先安装。
- 命令行写错时只回一行大白话并以退出码 2 结束（不甩 traceback）：计划文件路径打错、JSON 改坏、`--date` 格式不对、`--audio-seconds` 不是正数（0 也会拦，不会悄悄忽略导致字幕没对齐旁白）、镜头没填素材、没装 ffmpeg，都会指明是哪个文件/哪个参数。计划里 `layout` 拼错（如 `vertica`）时 `check` 会指出版式不对、其余素材问题照样逐个报（只跳过没有目标尺寸可比的分辨率判断），`checklist` 会直接报错而不是把未知版式当竖屏，免得按错方向拍。字幕文件放在带单引号、`=`、分号等特殊字符的文件夹里也能拼装，路径转义已按 ffmpeg 的双层解析处理。
- 本工具不负责发布到任何平台；发布前请确认账号、时间和可见范围。
- 素材、音乐请使用自己拍摄或有授权的内容。

## License

MIT — see [LICENSE](LICENSE).
