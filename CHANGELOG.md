# Changelog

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
