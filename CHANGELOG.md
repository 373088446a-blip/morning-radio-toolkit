# Changelog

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
