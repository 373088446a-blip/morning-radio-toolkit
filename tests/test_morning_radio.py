import unittest
from datetime import date

from morning_radio.copywriting import generate_copy, theme_for_date
from morning_radio.datecard import make_date_card
from morning_radio.ffmpeg_build import build_ffmpeg_command, command_to_string
from morning_radio.lunar import solar_to_lunar
from morning_radio.plan import EpisodePlan, make_plan, validate_plan
from morning_radio.qa import ClipInfo, check_footage, filming_checklist
from morning_radio.subtitles import build_cues, estimate_durations, to_ass, to_srt


class LunarTest(unittest.TestCase):
    def test_verified_december_2026(self):
        # Checked against a printed almanac (黄历); earlier hand-counted
        # cards were one day behind — these are the correct values.
        expected = {
            5: "十月廿七", 6: "十月廿八", 7: "十月廿九", 8: "十月三十",
            12: "冬月初四", 13: "冬月初五", 15: "冬月初七",
        }
        for day, name in expected.items():
            self.assertEqual(str(solar_to_lunar(date(2026, 12, day))), name)

    def test_chinese_new_year(self):
        self.assertEqual(str(solar_to_lunar(date(2024, 2, 10))), "正月初一")
        self.assertEqual(str(solar_to_lunar(date(2025, 1, 29))), "正月初一")
        self.assertEqual(str(solar_to_lunar(date(2026, 2, 17))), "正月初一")

    def test_out_of_range(self):
        with self.assertRaises(ValueError):
            solar_to_lunar(date(1899, 12, 31))


class DateCardTest(unittest.TestCase):
    def test_card(self):
        card = make_date_card(date(2026, 12, 12))
        self.assertEqual(card.month_day, "12/12")
        self.assertEqual(card.weekday_zh, "星期六")
        self.assertEqual(card.lunar, "冬月初四")
        self.assertIn("十二月十二日", card.greeting_zh)


class CopyTest(unittest.TestCase):
    def test_fresh_theme_rotation(self):
        themes = [theme_for_date(date(2026, 12, d)) for d in range(5, 13)]
        for a, b in zip(themes, themes[1:]):
            self.assertNotEqual(a, b)

    def test_copy_structure(self):
        copy = generate_copy(date(2026, 12, 12))
        self.assertTrue(copy.lines[0].zh.startswith("早安"))
        self.assertEqual(len(copy.lines), 4)
        self.assertIn("红花", copy.lines[-1].shot_hint)


class SubtitleTest(unittest.TestCase):
    def test_timing_sums_to_total(self):
        durations = estimate_durations(["短。", "这是一句比较长的台词，需要多一点时间。"], 22.0)
        self.assertAlmostEqual(sum(durations), 22.0, places=2)
        self.assertGreater(durations[1], durations[0])

    def test_srt_and_ass_bilingual(self):
        cues = build_cues([("早安。", "Good morning.")], 4.0)
        srt = to_srt(cues)
        self.assertIn("00:00:00,000 --> 00:00:04,000", srt)
        self.assertIn("早安。", srt)
        self.assertIn("Good morning.", srt)
        ass = to_ass(cues, 1080, 1920)
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn("Style: ZH", ass)
        self.assertIn("Style: EN", ass)


class PlanTest(unittest.TestCase):
    def test_make_and_validate(self):
        plan = make_plan(date(2026, 12, 12), layout="vertical")
        self.assertEqual(plan.size, (1080, 1920))
        self.assertEqual(plan.date_card["lunar"], "冬月初四")
        problems = validate_plan(plan)
        # Footage not assigned yet -> warnings, but structure is sound.
        self.assertTrue(any("素材" in p for p in problems))
        for shot in plan.shots[1:]:
            shot.footage = "clip.mp4"
        self.assertEqual(validate_plan(plan), [])

    def test_subtitle_narration_mismatch_flagged(self):
        plan = make_plan(date(2026, 12, 12))
        for shot in plan.shots[1:]:
            shot.footage = "clip.mp4"
        problems = validate_plan(plan, narration_text="完全不一样的旁白")
        self.assertTrue(any("一字一句" in p for p in problems))

    def test_json_round_trip(self):
        plan = make_plan(date(2026, 12, 13))
        again = EpisodePlan.from_json(plan.to_json())
        self.assertEqual(again.day, "2026-12-13")
        self.assertEqual(len(again.shots), len(plan.shots))


class FfmpegTest(unittest.TestCase):
    def _plan_with_footage(self, layout="horizontal"):
        plan = make_plan(date(2026, 12, 12), layout=layout)
        for i, shot in enumerate(plan.shots):
            shot.footage = f"clip{i}.mp4"
        plan.narration_audio = "voice.wav"
        plan.music_audio = "piano.mp3"
        return plan

    def test_horizontal_command(self):
        cmd = build_ffmpeg_command(self._plan_with_footage(), "subs.ass", "out.mp4")
        text = command_to_string(cmd)
        self.assertIn("scale=1920:1080", text)
        self.assertIn("concat=n=4", text)
        self.assertIn("subtitles=", text)
        self.assertIn("amix=inputs=2", text)
        self.assertIn("volume=0.18", text)  # piano under voice

    def test_vertical_relayout_not_shrink(self):
        cmd = build_ffmpeg_command(self._plan_with_footage("vertical"), "subs.ass")
        self.assertIn("scale=1080:1920", command_to_string(cmd))

    def test_no_footage_raises(self):
        with self.assertRaises(ValueError):
            build_ffmpeg_command(make_plan(date(2026, 12, 12)), "subs.ass")


class QaTest(unittest.TestCase):
    def test_low_res_and_missing_flagged(self):
        plan = make_plan(date(2026, 12, 12))
        plan.shots[1].footage = __file__  # exists; probe is stubbed below
        problems = check_footage(
            plan, probe=lambda p: ClipInfo(p, 640, 360, 1.0, 25.0))
        self.assertTrue(any("不要放大" in p for p in problems))
        self.assertTrue(any("缺素材" in p for p in problems))

    def test_checklist(self):
        text = filming_checklist(make_plan(date(2026, 12, 12), layout="vertical"))
        self.assertIn("竖屏 9:16", text)
        self.assertIn("真实街景实拍", text)


if __name__ == "__main__":
    unittest.main()



class SpecialDayTest(unittest.TestCase):
    def test_memorial_day_guard(self):
        from morning_radio import special_day_note
        note = special_day_note(date(2026, 12, 13))
        self.assertIn("国家公祭日", note)
        plan = make_plan(date(2026, 12, 13))
        self.assertEqual(plan.special_day_note, note)
        self.assertTrue(any("国家公祭日" in p for p in validate_plan(plan)))

    def test_ordinary_day_has_no_note(self):
        from morning_radio import special_day_note
        self.assertIsNone(special_day_note(date(2026, 12, 15)))
        self.assertEqual(make_plan(date(2026, 12, 15)).special_day_note, "")


class NarrationAlignmentTest(unittest.TestCase):
    def test_rescale_to_actual_audio(self):
        from morning_radio.subtitles import rescale_durations
        scaled = rescale_durations([5.0, 5.0, 12.0], 19.8)
        self.assertAlmostEqual(sum(scaled), 19.8, places=3)
        self.assertAlmostEqual(scaled[0], scaled[1], places=3)
        with self.assertRaises(ValueError):
            rescale_durations([1.0], 0)

    def test_pace_guard(self):
        plan = make_plan(date(2026, 12, 15), total_seconds=8.0)
        for shot in plan.shots[1:]:
            shot.footage = "clip.mp4"
        self.assertTrue(any("太快" in p for p in validate_plan(plan)))
        slow = make_plan(date(2026, 12, 15), total_seconds=60.0)
        for shot in slow.shots[1:]:
            shot.footage = "clip.mp4"
        self.assertTrue(any("太慢" in p for p in validate_plan(slow)))

    def test_ass_escapes_braces_and_newlines(self):
        cues = build_cues([("早安{\\pos(0,0)}\n你好", "Hi {there}")], 4.0)
        ass = to_ass(cues)
        self.assertIn("\\{", ass)
        self.assertIn("\\N", ass)
        self.assertNotIn("早安{\\pos", ass)
