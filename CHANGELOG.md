# Changelog

## 0.1.22 — 2027-01-02

- A layout typo in a hand-edited plan (`"layout": "vertica"`) no
  longer crashes `check` or misleads `checklist`. `check_footage`
  read `plan.size` unconditionally, so it died with a bare
  `KeyError: 'vertica'` traceback (verified) and hid every footage
  result, even though `validate_plan` already names the problem in
  plain language; `filming_checklist` labelled anything
  non-horizontal as vertical, so the same typo sent the filmer out
  shooting 9:16 for a plan that was never vertical. `check_footage`
  now reports the unknown layout in the same wording (the CLI dedupe
  merges it with `validate_plan`'s) and still checks existence,
  reuse, readability and clip length — only the resolution
  comparison is skipped, since there is no target size until the
  layout is fixed. `filming_checklist` refuses with a plain
  ValueError (CLI exit 2) instead of guessing an orientation.

## 0.1.21 — 2027-01-01

- A hand-edited plan with a wrong-typed field no longer crashes
  `check`/`subtitles`/`build` with a traceback. Quoting a number
  (`"total_seconds": "22"`), blanking a field to `null`, or a quoted
  shot `duration` all loaded fine and then died inside validation
  with a raw `TypeError`/`AttributeError` that never named the field
  (verified); `true` as a duration silently meant 1 second, since
  bool is an int subclass. `EpisodePlan.from_dict` now checks every
  field's type on load and rejects the plan naming the field (with a
  "去掉数字外面的引号" hint for quoted numbers), as it does for a
  missing `day`/`theme`, a non-list `shots`, and unknown fields
  (the classic typo'd key). Plain JSON ints are still accepted, old
  plans missing optional fields still load, and `from_dict` no
  longer mutates the caller's dict (it used to pop `shots` out).

## 0.1.20 — 2026-12-31

- `build` now survives a subtitle path containing an apostrophe or
  `=`. The `subtitles=` argument is parsed twice (filtergraph, then
  filter options), and the old `\'` inside the quotes ended the quote,
  so a folder like `it's [a];b,c` made ffmpeg parse the rest of the
  path as more filters and die with "No such filter: 'b'" (verified
  end-to-end); an unescaped `=` was read as an option assignment.
  New `escape_subtitle_path` closes the quote around a triple-escaped
  apostrophe and backslash-escapes `:`/`=` inside the quotes, while
  `;`, `,` and `[ ]` stay literal there. Verified end-to-end with
  ffmpeg: a subtitle file under `it's [a];b,c=d e/` now assembles.

## 0.1.19 — 2026-12-30

- `plan` now takes `--total-seconds` (default 22, unchanged). The
  library always accepted a total, but the CLI never exposed it, so a
  shorter or longer episode meant hand-editing `total_seconds` *and*
  every shot duration in the JSON — they must sum to the total or
  validation complains. Shot durations are now allocated to the
  requested total by line length as before; 0/negative/NaN/Infinity
  are rejected naming the flag. `make_plan` also scales the default
  piano fades (0.8s in + 2.5s out) down proportionally on very short
  totals, instead of generating a plan whose own fades exceed its
  length and which `build` then refuses.

## 0.1.18 — 2026-12-29

- The CLI now answers common mistakes in one plain line (exit 2)
  instead of a traceback — or worse, silence. `--audio-seconds 0` was
  silently ignored by a truthiness check and emitted subtitles
  aligned to nothing with exit 0 (verified); 0/negative/NaN/Infinity
  are now rejected naming the flag. A typo'd plan path, a broken or
  hand-mangled plan JSON and a bad `--date` previously died with raw
  `FileNotFoundError`/`JSONDecodeError`/`TypeError` tracebacks that
  never named the file at fault; they now say which file and what to
  do. `build` refusing a plan with missing footage, a missing ffmpeg
  and an ffmpeg failure under `--run` are likewise one line each.
  `build_cues`/`estimate_durations` also reject non-positive or
  non-finite durations instead of emitting cues that end before they
  start (or at NaN).

## 0.1.17 — 2026-12-28

- `check` no longer crashes on the very files it exists to diagnose:
  a corrupt or half-downloaded clip, narration or piano file made
  ffprobe exit non-zero and `check_footage`/`check_audio` died with a
  `CalledProcessError` traceback (verified), hiding every other
  shot's result; an audio file pasted into a footage slot returned
  no video stream and died with `IndexError`. Probe failures are now
  plain-language problems naming the shot/file, the remaining shots
  are still checked, `parse_probe_json` raises `ValueError` for a
  missing video stream, and a missing ffprobe itself is reported
  once ("先安装 ffmpeg") instead of once per shot. The piano file is
  now probed for readability too — its length still does not matter
  (it loops), but an unreadable one previously only surfaced as a
  raw ffmpeg error at build time.

## 0.1.16 — 2026-12-27

- Non-finite timing numbers no longer slip through: Python's `json`
  reads `NaN`/`Infinity` back from a hand-edited plan file, and every
  range comparison with NaN is False, so a NaN music fade or shot
  duration passed `validate_plan` with no problems and `build`
  happily emitted `-t nan` for ffmpeg to choke on (verified before
  the fix). `total_seconds`, shot durations and both music fades are
  now checked with `math.isfinite` in `validate_plan` (plain-language
  problem) and `build_ffmpeg_command` (ValueError), as are
  `rescale_durations`/`narration_pace` inputs (a `--audio-seconds nan`
  would have rescaled every cue to NaN). An unknown `layout` in
  `build` is now a plain ValueError naming the valid layouts instead
  of a bare `KeyError`.

## 0.1.15 — 2026-12-26

- Footage QA now flags the same file assigned to two shots. A shot
  has no trim offset, so reuse replays the identical segment from its
  start under two different lines — the classic copy-paste slip when
  filling in footage paths by hand — yet it passed `check` clean
  (verified: one file on every shot returned no problems). Identity
  is by device+inode, so the same clip reached via a relative path,
  an absolute path or a symlink still counts; distinct clips are
  unaffected.

## 0.1.14 — 2026-12-25

- The piano tail no longer dies with the narration: `amix` used
  `duration=first`, and the narration is the first input, so the whole
  audio track ended the moment the voice stopped — verified with a 5s
  voice in a 22s plan, the output audio stream was 5.0s, the closing
  seconds were silent, and the 0.1.13 fade-out (scheduled at the
  video's end) never played. The music chain is now trimmed to
  exactly `total_seconds` (`atrim`) and the mix uses
  `duration=longest`, so the bed fills the tail and fades out on
  time. Verified end-to-end with ffmpeg: 3s voice + looped piano in
  an 8s plan assembled to 8.0s audio = 8.0s video, piano audible
  after the voice ended (-36.0 dB at 4-5s) and faded by the end
  (-54.7 dB over the last 0.5s).
- New `qa.check_audio`, wired into the `check` command: flags a
  narration/music path that does not exist (previously only a raw
  ffmpeg error at build time) and a narration longer than
  `total_seconds`, whose last words assembly would silently clip.
  A shorter narration is fine now that the piano fills the tail.

## 0.1.13 — 2026-12-24

- The piano bed now fades in and out instead of starting and stopping
  abruptly: it is looped (`-stream_loop -1`) and cut at
  `total_seconds`, so the closing blessing used to end mid-note at
  full bed level. New plan fields `music_fade_in_seconds` (default
  0.8) and `music_fade_out_seconds` (default 2.5, over the closing
  line; 0 disables either) drive ffmpeg `afade` on the music chain
  only — the narration is never faded, which would eat its first and
  last words. Old plan JSON without the fields loads with the
  defaults. Fades are range-checked in `validate_plan` and `build`
  (each 0..total, and fade-in + fade-out must not exceed the total).
  Verified end-to-end with ffmpeg: 4 clips + looped constant-tone bed
  assembled to exactly 22.0s; `volumedetect` mean level -46.8 dB over
  the first 0.4s, -36.0 dB mid-video, -56.7 dB over the last 0.4s.

## 0.1.12 — 2026-12-24

- Narration no longer comes out at half volume: ffmpeg's `amix`
  defaults to `normalize=true`, scaling every input by 1/inputs, so
  the voice track (`volume=1.0`) was silently halved (-6 dB) and the
  piano bed landed at 0.09 instead of the intended 0.18. The mix now
  passes `normalize=0`, so the explicit `volume=` filters are the
  levels you actually get. Verified with sine tones and
  `volumedetect` (mean -33.0 dB before, -27.0 dB after, vs -27.1 dB
  for the voice alone) and end-to-end: 4 clips + narration + looped
  piano assembled to exactly 22.0s.
- `music_volume` is now range-checked (0 to 1): `validate_plan`
  flags it in plain language and `build` refuses out-of-range values
  instead of handing ffmpeg a nonsensical gain.

## 0.1.11 — 2026-12-23

- The date-card PNG can now actually open the video: a shot whose
  footage is a still image (`.png/.jpg/.jpeg/.webp/.bmp`) is looped
  (`-loop 1`) for the shot's duration at build time instead of
  contributing a single frame, and footage QA size-checks it without
  demanding a clip length (ffprobe may report no duration for a still).
  New exported `is_still_image`.
- Assembly no longer silently drops a shot with no footage: subtitles
  and narration are timed for every line, so a dropped shot shifted
  all later lines against the picture. `build` now refuses and names
  the shots to fill in; `validate_plan`/`check` likewise flag a missing
  opening visual (fill in the date-card PNG) and non-positive shot
  durations. Verified end-to-end with ffmpeg: date-card PNG + 3 clips
  assembled to exactly 22.0s at 1920x1080.

## 0.1.10 — 2026-12-22

- Copy themes expanded from 7 to 12 (added 平安是福/坚持热爱/善待自己/
  脚踏实地/保持微笑, each with bilingual lines matched to filmable
  street scenes). Exactly 7 themes locked the rotation to the
  weekday: the same copy returned verbatim every Tuesday (95%
  character-bigram similarity a week apart — above the freshness
  check's own 35% warning threshold). 12 is not a multiple of 7, so
  themes drift against the week and a theme returns on a different
  weekday each cycle; worst pairwise similarity between theme bodies
  is under 8%. New exported `THEME_NAMES`; CLI `plan --theme` now
  validates against it.

## 0.1.9 — 2026-12-21

- Footage QA now reads phone rotation metadata: phones store vertical
  video as landscape pixels plus a Display Matrix rotation (older
  Android uses a `rotate` tag), and ffprobe reported the stored size,
  so a true 1080x1920 self-filmed clip failed a vertical plan's
  resolution check while a rotated landscape clip could wrongly pass
  a horizontal one. `ClipInfo` now carries displayed width/height and
  `rotation`; parsing is split into pure `parse_probe_json`, and fps
  prefers `avg_frame_rate` over the container timebase rate.

## 0.1.8 — 2026-12-20

- ASS subtitles fixed for vertical video: font size scaled with frame
  height, so 1080x1920 got 87px Chinese type and a 17-character line
  ran ~1480px wide and was clipped (WrapStyle 2 never wraps), while
  the bottom margins sat inside the player's author/caption block.
  Type now scales with the short side, lines wrap to the platform
  safe area (Chinese breaks after punctuation, English at word
  boundaries; new exported `wrap_subtitle_text`), side margins clear
  the right like rail, and the Chinese block sits above the tallest
  English block. Example vertical ASS regenerated.

## 0.1.7 — 2026-12-19

- Date-card PNG fixed: it used DejaVu, which has no Chinese glyphs, so
  农历/星期 rendered as tofu boxes. It now searches for a CJK-capable
  font (Noto Sans CJK / WenQuanYi / PingFang / Microsoft YaHei;
  `MORNING_RADIO_FONT` overrides), draws the bilingual greeting as well
  as month/day + lunar + weekday, centres every line inside the
  platform safe area (clear of the right like rail and bottom caption),
  and shrinks a line to fit the safe width. New pure
  `date_card_layout()` is testable without Pillow, and the CLI gained
  `date-card --png <path> [--layout vertical]`.

## 0.1.6 — 2026-12-18

- Platform safe-area check: `safe_area_rect` / `check_text_box` in
  `morning_radio.qa` keep burned-in text clear of the short-video
  player's right like/comment rail and bottom author/caption block,
  so subtitles and screenshot text are not hidden by platform UI.

## 0.1.5 — 2026-12-17

- Copy freshness check: new `freshness` CLI command compares today's
  narration against recent episode plans (character-bigram similarity,
  works for Chinese) and warns above 35% overlap, so daily copy does
  not quietly repeat yesterday's lines.

## 0.1.4 — 2026-12-16

- Traditional lunar festivals: 春节/元宵节/端午节/七夕/中秋节/重阳节/
  腊八节 now carry a themed copy hint in the plan's
  `special_day_note`, matched through the lunar conversion (they move
  every year; leap months never count). 除夕 is detected as the last
  day of 腊月 (29th or 30th), so short-腊月 years are handled.
  2026 dates verified (春节 02-17, 中秋 09-25, 除夕 02-16 腊月廿九).
  Memorial days still win over any coinciding festival or term.

## 0.1.3 — 2026-12-15

- Solar terms (二十四节气): new `solar_terms.py` computes each term from
  the Sun's apparent ecliptic longitude (Meeus low-precision, Beijing
  time). All 24 term dates for 2026 verified against published almanac
  tables (e.g. 大雪 12-07, 冬至 12-22). `solar_term_on`,
  `solar_terms_in_year` and `next_solar_term` are exported.
- Term days now carry a copy hint in the plan's `special_day_note`
  (冬至: 饺子/汤圆、团圆盼春; 清明 flagged solemn like a memorial day;
  memorial days still win when a term coincides, e.g. 小暑 on Jul 7).
- Added `examples/plan-2026-12-22-dongzhi.json` (lunar 冬月十四).
- Synced `pyproject.toml` version with the package (was stuck at 0.1.0).

## 0.1.2 — 2026-12-14

- Narration alignment: `subtitles --audio-seconds <n>` rescales every cue
  proportionally to the measured voice-track length, so subtitles end
  exactly with the narration instead of drifting from the estimate.
- Pace guard in `validate_plan`: warns when copy would need >5 or
  <2.2 spoken characters/second for the target runtime (too rushed /
  too much dead air for a morning-radio read).
- ASS output now escapes `{`, `}` and newlines in cue text so a stray
  brace can no longer inject an override tag or break an event line.

## 0.1.1 — 2026-12-14

- Special-day guard: plans for national memorial days (e.g. Dec 13,
  南京大屠杀死难者国家公祭日) now carry a solemn-tone warning in the
  plan JSON and in `validate_plan`, so a cheerful greeting is never
  published on such a day by accident. Festival notes for 元旦/劳动节/国庆节.
- Verified 2026-12-15 = 农历冬月初七 against an almanac; added
  `examples/plan-2026-12-15.json`.

## 0.1.0 — 2026-12-13

First release, extracted from a daily morning-radio video workflow.

- Lunar calendar conversion (1900–2100), verified against an almanac
  (e.g. 2026-12-12 = 冬月初四).
- Date-card data (Gregorian date, weekday, lunar date, greeting).
- Daily copy themes with no-repeat rotation; one shot per line,
  red-flower close-up ending.
- Bilingual subtitle timing with SRT and ASS output
  (Chinese above English, matching narration word for word).
- Episode plan JSON as the single source of truth, with validation
  (missing footage, missing translation, subtitle/narration mismatch).
- ffmpeg assembly command builder: concat real-footage clips, burn
  subtitles, mix narration over gentle piano; horizontal 1920×1080
  and vertical 1080×1920 re-layout. Dry-run by default.
- Footage QA via ffprobe (resolution/duration) and a filming checklist.
- CLI: `date-card`, `plan`, `subtitles`, `check`, `checklist`, `build`.
