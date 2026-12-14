# Contributing

Thanks for helping improve the Morning Radio Toolkit.

## Ground rules

- **Real footage only.** Features should assume self-filmed or properly
  licensed street footage; do not add AI-generated street imagery.
- **Verify lunar dates.** Any change to `morning_radio/lunar.py` must
  keep the almanac-verified reference dates in the tests passing, and
  new reference dates should cite the almanac/source checked.
- **Subtitles match narration word for word**, Chinese above English.
- **No upscaling into blur.** QA should warn, not silently stretch
  low-resolution clips.
- **Preview before publish.** Anything that talks to a platform must
  default to dry-run and require explicit confirmation.

## Development

```bash
python3 -m unittest discover -s tests -v
python3 -m morning_radio --help
```

- Python 3.10+, standard library only (Pillow stays optional).
- Keep modules small and single-purpose; add tests for new behaviour.
- Update `CHANGELOG.md` under an "Unreleased" heading.

## Pull requests

Describe what changed, why, and how you tested it. Screenshots or a
sample plan/subtitle output help for layout changes.
