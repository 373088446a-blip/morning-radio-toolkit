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

    def test_theme_library_not_locked_to_weekday(self):
        # Exactly 7 themes locked the rotation to the weekday: the same
        # copy returned verbatim every week (95% similar, which the
        # freshness check itself flags). 12 themes drift against the week.
        from datetime import timedelta
        from morning_radio.copywriting import THEME_NAMES
        self.assertEqual(len(THEME_NAMES), 12)
        start = date(2026, 12, 22)
        cycle = [theme_for_date(start + timedelta(days=i)) for i in range(12)]
        self.assertEqual(sorted(cycle), sorted(THEME_NAMES))
        for i in range(14):
            day = start + timedelta(days=i)
            self.assertNotEqual(theme_for_date(day),
                                theme_for_date(day + timedelta(days=7)))

    def test_every_theme_complete_and_distinct(self):
        from itertools import combinations
        from morning_radio.copywriting import THEME_NAMES, copy_similarity
        bodies = {}
        for name in THEME_NAMES:
            copy = generate_copy(date(2026, 12, 22), theme=name)
            self.assertEqual(len(copy.lines), 4, name)
            for line in copy.lines:
                self.assertTrue(line.zh.strip() and line.en.strip(), name)
            bodies[name] = "".join(line.zh for line in copy.lines[1:])
        for a, b in combinations(THEME_NAMES, 2):
            # Below the freshness-warning threshold, so rotating themes
            # never trips the copy-freshness check against each other.
            self.assertLess(copy_similarity(bodies[a], bodies[b]), 0.35, (a, b))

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
        plan.shots[0].footage = "date-card.png"  # opening date card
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

    def test_subtitle_path_with_apostrophe_and_equals_escaped(self):
        # The subtitles= argument is parsed twice (filtergraph, then
        # filter options). A plain \' inside the quotes ended the
        # quote, so a folder like "it's [a];b,c" made ffmpeg parse
        # the rest of the path as filters ("No such filter: 'b'",
        # verified end-to-end), and an unescaped "=" was read as an
        # option assignment. The apostrophe must close the quote,
        # appear triple-escaped, and reopen it; ":" and "=" take a
        # single backslash inside the quotes.
        from morning_radio.ffmpeg_build import escape_subtitle_path
        self.assertEqual(
            escape_subtitle_path("it's [a];b,c=d/subs.ass"),
            "'it'\\\\\\''s [a];b,c\\=d/subs.ass'")
        self.assertEqual(
            escape_subtitle_path("C:\\videos\\subs.ass"),
            "'C\\:/videos/subs.ass'")
        cmd = build_ffmpeg_command(
            self._plan_with_footage(), "it's/subs.ass")
        filtergraph = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("subtitles='it'\\\\\\''s/subs.ass'", filtergraph)

    def test_mix_does_not_halve_narration(self):
        # amix defaults to normalize=true, scaling every input by
        # 1/inputs: the narration (volume=1.0) came out at half level
        # (-6 dB, verified with sine tones + volumedetect) and the
        # piano at 0.09 instead of the intended 0.18.
        cmd = build_ffmpeg_command(self._plan_with_footage(), "subs.ass")
        self.assertIn("amix=inputs=2:duration=longest:"
                      "dropout_transition=0:normalize=0",
                      command_to_string(cmd))

    def test_piano_tail_survives_narration_ending_early(self):
        # duration=first cut the whole audio track when the narration
        # (first input) ended: verified with a 5s voice + looped piano
        # in a 22s plan, the output audio stream was 5.0s and the
        # scheduled fade-out never played. The music chain is now
        # trimmed to total_seconds and the mix runs to the longest
        # input, so the piano fills the tail and fades out on time.
        cmd = build_ffmpeg_command(self._plan_with_footage(), "subs.ass")
        text = command_to_string(cmd)
        self.assertIn("atrim=0:22.000", text)
        self.assertNotIn("duration=first", text)

    def test_music_volume_out_of_range_rejected(self):
        for bad in (-0.1, 1.5):
            plan = self._plan_with_footage()
            plan.music_volume = bad
            with self.assertRaisesRegex(ValueError, "music_volume"):
                build_ffmpeg_command(plan, "subs.ass")
            self.assertTrue(any("music_volume" in p
                                for p in validate_plan(plan)))
        for ok in (0.0, 0.18, 1.0):
            plan = self._plan_with_footage()
            plan.music_volume = ok
            build_ffmpeg_command(plan, "subs.ass")  # must not raise
            self.assertFalse(any("music_volume" in p
                                 for p in validate_plan(plan)))

    def test_music_bed_fades_in_and_out_narration_not_faded(self):
        # The piano is looped and cut at total_seconds (22s): without
        # fades it starts/stops abruptly. Default: in over 0.8s, out
        # over the last 2.5s (starting at 19.5s). Narration never fades.
        cmd = build_ffmpeg_command(self._plan_with_footage(), "subs.ass")
        text = command_to_string(cmd)
        self.assertIn("afade=t=in:st=0:d=0.800", text)
        self.assertIn("afade=t=out:st=19.500:d=2.500", text)
        self.assertEqual(text.count("afade="), 2)
        # Zero disables a fade.
        plan = self._plan_with_footage()
        plan.music_fade_in_seconds = 0
        plan.music_fade_out_seconds = 0
        self.assertNotIn("afade=",
                         command_to_string(build_ffmpeg_command(plan, "subs.ass")))

    def test_music_fades_out_of_range_rejected(self):
        for fade_in, fade_out in ((-1, 2.5), (0.8, 23), (15, 15)):
            plan = self._plan_with_footage()
            plan.music_fade_in_seconds = fade_in
            plan.music_fade_out_seconds = fade_out
            with self.assertRaisesRegex(ValueError, "fade"):
                build_ffmpeg_command(plan, "subs.ass")
            self.assertTrue(any("fade" in p for p in validate_plan(plan)),
                            (fade_in, fade_out))

    def test_non_finite_timing_numbers_rejected(self):
        # Python's json reads NaN/Infinity back from a hand-edited
        # plan, and every range comparison with NaN is False, so a
        # NaN fade/duration used to pass validate_plan clean and
        # build emitted "-t nan" for ffmpeg to choke on.
        import json
        import math
        for field, bad in (("total_seconds", math.nan),
                           ("total_seconds", math.inf),
                           ("music_fade_in_seconds", math.nan),
                           ("music_fade_out_seconds", math.inf)):
            plan = self._plan_with_footage()
            setattr(plan, field, bad)
            with self.assertRaises(ValueError, msg=(field, bad)):
                build_ffmpeg_command(plan, "subs.ass")
            self.assertTrue(any(field in p for p in validate_plan(plan)),
                            (field, bad))
        plan = self._plan_with_footage()
        plan.shots[1].duration = math.nan
        with self.assertRaisesRegex(ValueError, "non-positive duration"):
            build_ffmpeg_command(plan, "subs.ass")
        self.assertTrue(any("第2个镜头时长" in p
                            for p in validate_plan(plan)))
        # The same values arriving via plan JSON (json accepts NaN).
        data = json.loads(self._plan_with_footage().to_json())
        data["music_fade_in_seconds"] = math.nan
        plan = EpisodePlan.from_json(json.dumps(data))
        self.assertTrue(any("music_fade_in_seconds" in p
                            for p in validate_plan(plan)))
        # Unknown layout is a plain ValueError, not a bare KeyError.
        plan = self._plan_with_footage()
        plan.layout = "diagonal"
        with self.assertRaisesRegex(ValueError, "layout"):
            build_ffmpeg_command(plan, "subs.ass")

    def test_old_plan_json_without_fade_fields_gets_defaults(self):
        import json
        plan = make_plan(date(2026, 12, 12))
        data = json.loads(plan.to_json())
        del data["music_fade_in_seconds"], data["music_fade_out_seconds"]
        again = EpisodePlan.from_json(json.dumps(data))
        self.assertEqual(again.music_fade_in_seconds, 0.8)
        self.assertEqual(again.music_fade_out_seconds, 2.5)

    def test_vertical_relayout_not_shrink(self):
        cmd = build_ffmpeg_command(self._plan_with_footage("vertical"), "subs.ass")
        self.assertIn("scale=1080:1920", command_to_string(cmd))

    def test_no_footage_raises(self):
        with self.assertRaises(ValueError):
            build_ffmpeg_command(make_plan(date(2026, 12, 12)), "subs.ass")

    def test_missing_middle_shot_raises_instead_of_dropping(self):
        # Dropping a shot would shift every later line against the
        # narration/subtitles, which are timed for all shots.
        plan = self._plan_with_footage()
        plan.shots[2].footage = ""
        with self.assertRaisesRegex(ValueError, "shots 3 have no footage"):
            build_ffmpeg_command(plan, "subs.ass")

    def test_date_card_png_is_looped_for_shot_duration(self):
        plan = self._plan_with_footage()
        plan.shots[0].footage = "date-card.PNG"
        cmd = build_ffmpeg_command(plan, "subs.ass")
        i = cmd.index("date-card.PNG")
        self.assertEqual(cmd[i - 5:i - 1], ["-loop", "1", "-t",
                                        f"{plan.shots[0].duration:.3f}"])
        # Real clips are not looped.
        self.assertEqual(cmd.count("-loop"), 1)


class QaTest(unittest.TestCase):
    def test_low_res_and_missing_flagged(self):
        plan = make_plan(date(2026, 12, 12))
        plan.shots[1].footage = __file__  # exists; probe is stubbed below
        problems = check_footage(
            plan, probe=lambda p: ClipInfo(p, 640, 360, 1.0, 25.0))
        self.assertTrue(any("不要放大" in p for p in problems))
        self.assertTrue(any("缺素材" in p for p in problems))

    def test_still_image_checked_for_size_not_duration(self):
        # Date-card PNG: looped at build time, so no clip-length warning,
        # but a too-small card still fails the no-upscale rule, and a
        # missing opening visual is flagged like any other shot.
        import tempfile
        from pathlib import Path
        from morning_radio.qa import parse_probe_json
        plan = make_plan(date(2026, 12, 12))
        with tempfile.TemporaryDirectory() as tmp:
            card = Path(tmp) / "date-card.png"
            card.write_bytes(b"png")
            plan.shots[0].footage = str(card)
            for n, shot in enumerate(plan.shots[1:], 2):
                clip = Path(tmp) / f"clip{n}.mp4"
                clip.write_bytes(b"clip")
                shot.footage = str(clip)
            problems = check_footage(
                plan, probe=lambda p: ClipInfo(
                    p, 1920, 1080, 0.0 if p.endswith(".png") else 9.0, 25.0))
            self.assertEqual(problems, [])
            problems = check_footage(
                plan, probe=lambda p: ClipInfo(p, 640, 360, 9.0, 25.0))
            self.assertTrue(any("第1镜头" in p and "不要放大" in p
                                for p in problems))
        plan.shots[0].footage = ""
        problems = check_footage(plan, probe=lambda p: ClipInfo(p, 1920, 1080, 9.0, 25.0))
        self.assertTrue(any("第1镜头缺素材" in p for p in problems))
        # ffprobe may report no duration for a still image.
        info = parse_probe_json(
            {"streams": [{"width": 1920, "height": 1080}], "format": {}},
            "date-card.png")
        self.assertEqual(info.duration, 0.0)

    def test_same_clip_on_two_shots_flagged(self):
        # A shot has no trim offset, so the same file on two shots
        # replays the identical segment under two lines — the classic
        # copy-paste slip when filling footage paths by hand. It used
        # to pass QA clean. Relative vs absolute spellings of the
        # same file must count too; distinct clips must not flag.
        import os
        import tempfile
        from pathlib import Path
        plan = make_plan(date(2026, 12, 12))
        probe = lambda p: ClipInfo(p, 1920, 1080, 9.0, 25.0)
        with tempfile.TemporaryDirectory() as tmp:
            clips = []
            for n in range(len(plan.shots)):
                clip = Path(tmp) / f"clip{n}.mp4"
                clip.write_bytes(b"clip")
                clips.append(clip)
            for shot, clip in zip(plan.shots, clips):
                shot.footage = str(clip)
            self.assertEqual(check_footage(plan, probe=probe), [])
            plan.shots[2].footage = os.path.relpath(clips[1])
            problems = check_footage(plan, probe=probe)
            self.assertEqual(len(problems), 1)
            self.assertIn("第3镜头和第2镜头用了同一段素材", problems[0])

    def test_rotated_phone_clip_reports_displayed_size(self):
        # Phones store vertical video as landscape pixels plus a
        # Display Matrix rotation; QA must judge the displayed size,
        # or a true 1080x1920 clip fails a vertical plan (and a
        # rotated landscape clip wrongly passes a horizontal one).
        from morning_radio.qa import parse_probe_json
        data = {"streams": [{
            "width": 1920, "height": 1080,
            "avg_frame_rate": "30000/1001", "r_frame_rate": "30/1",
            "side_data_list": [
                {"side_data_type": "Display Matrix", "rotation": -90}],
        }], "format": {"duration": "3.5"}}
        info = parse_probe_json(data, "phone.mp4")
        self.assertEqual((info.width, info.height), (1080, 1920))
        self.assertEqual(info.rotation, 270)
        self.assertAlmostEqual(info.fps, 29.97, places=2)
        # Legacy Android `rotate` tag, and 180 degrees keeps size.
        data["streams"][0].pop("side_data_list")
        data["streams"][0]["tags"] = {"rotate": "90"}
        self.assertEqual(parse_probe_json(data, "old.mp4").width, 1080)
        data["streams"][0]["tags"] = {"rotate": "180"}
        info = parse_probe_json(data, "upside-down.mp4")
        self.assertEqual((info.width, info.height), (1920, 1080))

    def test_unreadable_footage_and_audio_reported_not_raised(self):
        # check exists to diagnose exactly these files, but a corrupt
        # clip / narration crashed it with a CalledProcessError
        # traceback (verified), hiding every other shot's result; an
        # audio file in a footage slot gave IndexError from the empty
        # stream list. All must come back as plain-language problems,
        # and the remaining shots must still be checked.
        import subprocess
        import tempfile
        from pathlib import Path
        from morning_radio.qa import check_audio, parse_probe_json
        with self.assertRaises(ValueError):
            parse_probe_json({"streams": [], "format": {"duration": "3"}},
                             "voice.mp3")
        plan = make_plan(date(2026, 12, 12))
        with tempfile.TemporaryDirectory() as tmp:
            clips = []
            for n in range(len(plan.shots)):
                clip = Path(tmp) / f"clip{n}.mp4"
                clip.write_bytes(b"clip")
                clips.append(clip)
            for shot, clip in zip(plan.shots, clips):
                shot.footage = str(clip)

            def probe(p):
                if p == str(clips[1]):
                    raise subprocess.CalledProcessError(1, "ffprobe")
                return ClipInfo(p, 640, 360, 9.0, 25.0)

            problems = check_footage(plan, probe=probe)
            self.assertTrue(any("第2镜头素材读不到" in p for p in problems))
            # Later shots were still size-checked after the bad one.
            self.assertTrue(any("第3镜头" in p and "不要放大" in p
                                for p in problems))
            # ffprobe itself missing: one clear message, not one per shot.
            def no_ffprobe(p):
                raise FileNotFoundError("ffprobe")
            problems = check_footage(plan, probe=no_ffprobe)
            self.assertEqual(len(problems), 1)
            self.assertIn("找不到 ffprobe", problems[0])
            # Corrupt narration and piano: reported, not raised.
            plan.narration_audio = str(clips[0])
            plan.music_audio = str(clips[1])
            def bad_audio(p):
                raise subprocess.CalledProcessError(1, "ffprobe")
            problems = check_audio(plan, probe_duration=bad_audio)
            self.assertTrue(any("读不到旁白" in p for p in problems))
            self.assertTrue(any("读不到钢琴音乐" in p for p in problems))
            problems = check_audio(plan, probe_duration=no_ffprobe)
            self.assertEqual(len(problems), 1)
            self.assertIn("找不到 ffprobe", problems[0])

    def test_checklist(self):
        text = filming_checklist(make_plan(date(2026, 12, 12), layout="vertical"))
        self.assertIn("竖屏 9:16", text)
        self.assertIn("真实街景实拍", text)

    def test_unknown_layout_reported_not_crash_or_guessed(self):
        # A hand-edited layout typo ("vertica") crashed check with a
        # bare KeyError from plan.size (verified), hiding every
        # footage result, and filming_checklist silently labelled
        # anything non-horizontal as vertical — sending the filmer
        # out shooting 9:16 for a plan that was never vertical.
        # check_footage must name the layout and still report the
        # footage problems that need no target size; the checklist
        # must refuse rather than guess an orientation.
        import tempfile
        from pathlib import Path
        plan = make_plan(date(2026, 12, 12))
        plan.layout = "vertica"
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "clip.mp4"
            clip.write_bytes(b"clip")
            plan.shots[0].footage = str(clip)
            # Shot 2 missing, shot 1 too short for its line: both
            # still reported despite the unknown layout.
            probe = lambda p: ClipInfo(p, 640, 360, 1.0, 25.0)
            problems = check_footage(plan, probe=probe)
            self.assertTrue(any("未知版式 'vertica'" in p for p in problems))
            self.assertTrue(any("第2镜头缺素材" in p for p in problems))
            self.assertTrue(any("第1镜头素材时长" in p for p in problems))
            # No resolution verdict without a target size to judge by.
            self.assertFalse(any("不要放大" in p for p in problems))
        with self.assertRaisesRegex(ValueError, "未知版式"):
            filming_checklist(plan)

    def test_check_audio_missing_and_clipped_narration(self):
        # Assembly caps output at total_seconds: a longer narration
        # loses its last words silently, and a missing audio file only
        # surfaces as a raw ffmpeg error. check must flag both; a
        # shorter narration is fine (piano tail fills the rest).
        from morning_radio.qa import check_audio, parse_format_duration
        self.assertEqual(
            parse_format_duration({"format": {"duration": "19.8"}}), 19.8)
        self.assertEqual(parse_format_duration({"format": {}}), 0.0)
        plan = make_plan(date(2026, 12, 12))  # total 22s
        self.assertEqual(check_audio(plan), [])  # nothing recorded yet
        plan.narration_audio = "/no/such/voice.wav"
        plan.music_audio = "/no/such/piano.mp3"
        problems = check_audio(plan)
        self.assertTrue(any("旁白文件不存在" in p for p in problems))
        self.assertTrue(any("钢琴音乐文件不存在" in p for p in problems))
        plan.narration_audio = __file__  # exists; duration stubbed
        plan.music_audio = ""
        problems = check_audio(plan, probe_duration=lambda p: 25.0)
        self.assertTrue(any("结尾会被截断" in p for p in problems))
        self.assertEqual(
            check_audio(plan, probe_duration=lambda p: 19.8), [])
        problems = check_audio(plan, probe_duration=lambda p: 0.0)
        self.assertTrue(any("读不到旁白时长" in p for p in problems))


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
        # NaN (e.g. --audio-seconds nan) passes "<= 0" checks; it must
        # not rescale every cue to NaN.
        import math
        with self.assertRaises(ValueError):
            rescale_durations([1.0], math.nan)
        with self.assertRaises(ValueError):
            rescale_durations([math.inf], 10.0)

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


class SolarTermTest(unittest.TestCase):
    # Published 2026 term dates (Beijing), checked against almanac tables.
    EXPECTED_2026 = [
        (1, 5, "小寒"), (1, 20, "大寒"), (2, 4, "立春"), (2, 18, "雨水"),
        (3, 5, "惊蛰"), (3, 20, "春分"), (4, 5, "清明"), (4, 20, "谷雨"),
        (5, 5, "立夏"), (5, 21, "小满"), (6, 5, "芒种"), (6, 21, "夏至"),
        (7, 7, "小暑"), (7, 23, "大暑"), (8, 7, "立秋"), (8, 23, "处暑"),
        (9, 7, "白露"), (9, 23, "秋分"), (10, 8, "寒露"), (10, 23, "霜降"),
        (11, 7, "立冬"), (11, 22, "小雪"), (12, 7, "大雪"), (12, 22, "冬至"),
    ]

    def test_all_2026_terms_match_almanac(self):
        from morning_radio import solar_terms_in_year
        got = [(d.month, d.day, t.name) for d, t in solar_terms_in_year(2026)]
        self.assertEqual(got, self.EXPECTED_2026)

    def test_term_on_and_next(self):
        from morning_radio import next_solar_term, solar_term_on
        self.assertEqual(solar_term_on(date(2026, 12, 22)).name, "冬至")
        self.assertIsNone(solar_term_on(date(2026, 12, 15)))
        when, term = next_solar_term(date(2026, 12, 15))
        self.assertEqual((when, term.name), (date(2026, 12, 22), "冬至"))
        # Year boundary: after 冬至 comes next year's 小寒.
        when, term = next_solar_term(date(2026, 12, 31))
        self.assertEqual((when, term.name), (date(2027, 1, 5), "小寒"))

    def test_term_note_in_plan_and_qingming_solemn(self):
        from morning_radio import special_day_note
        note = special_day_note(date(2026, 12, 22))
        self.assertIn("冬至", note)
        self.assertIn("饺子", note)
        self.assertEqual(make_plan(date(2026, 12, 22)).special_day_note, note)
        # 清明 must be flagged solemn (⚠), and memorial days still win
        # over a coinciding term (2026-07-07 is both 小暑 and 七七事变纪念日).
        self.assertTrue(special_day_note(date(2026, 4, 5)).startswith("⚠"))
        self.assertIn("七七事变", special_day_note(date(2026, 7, 7)))

    def test_lunar_festivals_2026(self):
        from morning_radio import special_day_note
        # 2026 festival dates (Gregorian) verified against almanac tables.
        for d, name in [
            (date(2026, 1, 26), "腊八节"),
            (date(2026, 2, 16), "除夕"),      # 腊月廿九: short 腊月 year
            (date(2026, 2, 17), "春节"),
            (date(2026, 3, 3), "元宵节"),
            (date(2026, 6, 19), "端午节"),
            (date(2026, 8, 19), "七夕"),
            (date(2026, 9, 25), "中秋节"),
            (date(2026, 10, 18), "重阳节"),
        ]:
            self.assertIn(name, special_day_note(d), d)
        # An ordinary day stays quiet, and the plan carries the note.
        self.assertIsNone(special_day_note(date(2026, 9, 24)))
        self.assertIn("中秋节", make_plan(date(2026, 9, 25)).special_day_note)


class TestFreshness(unittest.TestCase):
    def test_identical_copy_is_flagged(self):
        from morning_radio.copywriting import freshness_warnings
        text = "早安，今天是十二月十七日，星期四。把脚步放慢一点。"
        self.assertTrue(freshness_warnings(text, [text]))

    def test_different_copy_passes(self):
        from morning_radio.copywriting import freshness_warnings
        a = "清晨的光落在肩上，昨天的烦恼就留在昨天吧。"
        b = "街边的早餐摊冒着热气，给家人发一句问候。"
        self.assertEqual(freshness_warnings(a, [b]), [])


class SafeAreaTest(unittest.TestCase):
    def test_vertical_safe_area(self):
        from morning_radio.qa import safe_area_rect, check_text_box
        x, y, w, h = safe_area_rect(1080, 1920)
        self.assertEqual((x, y), (43, 58))
        self.assertLess(x + w, 1080 - 150)   # clear of the like rail
        self.assertLess(y + h, 1920 - 350)   # clear of the caption block
        self.assertEqual(check_text_box(1080, 1920, (60, 300, 800, 1200)), [])
        self.assertTrue(check_text_box(1080, 1920, (40, 300, 1000, 1200)))
        self.assertTrue(check_text_box(1080, 1920, (60, 900, 800, 900)))


class DateCardPngTest(unittest.TestCase):
    def test_layout_inside_safe_area_both_orientations(self):
        from morning_radio.datecard import date_card_layout
        from morning_radio.qa import safe_area_rect
        card = make_date_card(date(2026, 12, 19))
        for size in [(1920, 1080), (1080, 1920)]:
            lines = date_card_layout(card, size)
            texts = [line.text for line in lines]
            self.assertIn("12/19", texts)
            self.assertTrue(any("农历" in t and "星期六" in t for t in texts))
            self.assertIn(card.greeting_zh, texts)
            self.assertIn(card.greeting_en, texts)
            sx, sy, sw, sh = safe_area_rect(*size)
            for line in lines:
                self.assertTrue(sx <= line.center_x <= sx + sw)
                self.assertTrue(sy <= line.center_y <= sy + sh)

    def test_font_override_and_missing_override(self):
        import os
        from unittest import mock
        from morning_radio.datecard import find_cjk_font
        with mock.patch.dict(os.environ, {"MORNING_RADIO_FONT": __file__}):
            self.assertEqual(find_cjk_font(), __file__)
        with mock.patch.dict(os.environ, {"MORNING_RADIO_FONT": "/no/such/font.ttf"}):
            self.assertIsNone(find_cjk_font())

    def test_render_png_when_pillow_available(self):
        import tempfile
        from pathlib import Path
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow not installed")
        from morning_radio.datecard import render_date_card_png
        card = make_date_card(date(2026, 12, 19))
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "card.png")
            self.assertEqual(render_date_card_png(card, out, size=(1080, 1920)), out)
            from PIL import Image
            with Image.open(out) as img:
                self.assertEqual(img.size, (1080, 1920))


class AssSafeAreaTest(unittest.TestCase):
    """Vertical ASS used to overflow: 87px type, no wrapping, and
    bottom margins inside the player's caption block."""

    def _styles(self, ass):
        styles = {}
        for line in ass.splitlines():
            if line.startswith("Style: "):
                fields = line[len("Style: "):].split(",")
                styles[fields[0]] = {
                    "size": int(fields[2]),
                    "margin_l": int(fields[19]),
                    "margin_r": int(fields[20]),
                    "margin_v": int(fields[21]),
                }
        return styles

    def test_vertical_subtitles_fit_safe_area(self):
        from morning_radio.qa import safe_area_rect
        from morning_radio.subtitles import text_width_px
        plan = make_plan(date(2026, 12, 20), layout="vertical")
        cues = build_cues([(s.line_zh, s.line_en) for s in plan.shots], 22.0)
        ass = to_ass(cues, 1080, 1920)
        styles = self._styles(ass)
        # Font scales with the short side, not the 1920 height.
        self.assertEqual(styles["ZH"]["size"], 1080 // 22)
        self.assertEqual(styles["EN"]["size"], 1080 // 34)
        sx, sy, sw, sh = safe_area_rect(1080, 1920)
        for style in styles.values():
            self.assertGreaterEqual(style["margin_l"], sx)
            self.assertGreaterEqual(1080 - style["margin_r"], sx + sw)
            # Bottom of the block clears the caption area.
            self.assertLessEqual(1920 - style["margin_v"], sy + sh)
        # Chinese sits above the English block.
        self.assertGreater(styles["ZH"]["margin_v"], styles["EN"]["margin_v"])
        # Every rendered line fits the safe width.
        for line in ass.splitlines():
            if not line.startswith("Dialogue:"):
                continue
            style_name = line.split(",")[3]
            text = line.split(",", 9)[9]
            for part in text.split("\\N"):
                self.assertLessEqual(
                    text_width_px(part, styles[style_name]["size"]), sw, part)

    def test_wrap_chinese_at_punctuation_and_english_at_words(self):
        from morning_radio.subtitles import wrap_subtitle_text
        zh = wrap_subtitle_text("把脚步放慢一点，看看身边的风景。", 49 * 9, 49)
        self.assertEqual(zh, ["把脚步放慢一点，", "看看身边的风景。"])
        en = wrap_subtitle_text(
            "Slow your steps a little, and look at the view around you.",
            31 * 12, 31)
        self.assertGreater(len(en), 1)
        self.assertEqual(" ".join(en),
                         "Slow your steps a little, and look at the view around you.")
        with self.assertRaises(ValueError):
            wrap_subtitle_text("早安", 0, 49)

    def test_horizontal_font_unchanged(self):
        ass = to_ass(build_cues([("早安。", "Good morning.")], 4.0), 1920, 1080)
        styles = self._styles(ass)
        self.assertEqual(styles["ZH"]["size"], 1080 // 22)
        self.assertIn("早安。", ass)


class CliErrorTest(unittest.TestCase):
    """Common user errors are one plain line + exit 2, never a traceback.

    Verified before the fix: --audio-seconds 0 was silently ignored
    (truthiness check) and emitted unaligned subtitles with exit 0,
    while a typo'd plan path, a broken plan JSON and a bad --date all
    died with raw tracebacks that never named the file at fault.
    """

    def _run_cli(self, argv):
        import contextlib
        import io
        from morning_radio.cli import main
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def _plan_file(self, tmp):
        import os
        path = os.path.join(tmp, "plan.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(make_plan(date(2026, 12, 12)).to_json())
        return path

    def test_audio_seconds_zero_and_nan_rejected_not_ignored(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._plan_file(tmp)
            for value in ("0", "-3", "nan", "inf"):
                code, out, err = self._run_cli(
                    ["subtitles", plan, "--audio-seconds", value])
                self.assertEqual(code, 2, value)
                self.assertIn("--audio-seconds", err)
                self.assertNotIn("Dialogue", out)
            code, out, _ = self._run_cli(
                ["subtitles", plan, "--audio-seconds", "20.5"])
            self.assertEqual(code, 0)
            self.assertIn("Dialogue", out)

    def test_missing_and_broken_plan_file_named(self):
        import os
        import tempfile
        code, _, err = self._run_cli(["check", "/nonexistent/plan.json"])
        self.assertEqual(code, 2)
        self.assertIn("/nonexistent/plan.json", err)
        self.assertNotIn("Traceback", err)
        with tempfile.TemporaryDirectory() as tmp:
            broken = os.path.join(tmp, "broken.json")
            with open(broken, "w", encoding="utf-8") as fh:
                fh.write("{broken")
            code, _, err = self._run_cli(["check", broken])
            self.assertEqual(code, 2)
            self.assertIn(broken, err)
            self.assertIn("不是有效的计划 JSON", err)

    def test_bad_date_plain_message(self):
        code, _, err = self._run_cli(["date-card", "--date", "2026-13-40"])
        self.assertEqual(code, 2)
        self.assertIn("YYYY-MM-DD", err)
        self.assertNotIn("Traceback", err)

    def test_build_without_footage_plain_message(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            plan = self._plan_file(tmp)  # no footage assigned
            code, _, err = self._run_cli(
                ["build", plan, "--subtitles", "subs.ass"])
            self.assertEqual(code, 2)
            self.assertIn("no footage", err)
            self.assertNotIn("Traceback", err)

    def test_nonpositive_cue_durations_rejected(self):
        import math
        for durations in ([5.0, -1.0], [0.0], [math.nan]):
            with self.assertRaises(ValueError):
                build_cues([("早安", "Morning")] * len(durations),
                           durations=durations)
        with self.assertRaises(ValueError):
            estimate_durations(["早安"], float("nan"))


class PlanTotalSecondsTest(unittest.TestCase):
    """plan --total-seconds: library supported it, CLI never exposed it.

    A shorter/longer episode previously meant hand-editing total_seconds
    AND every shot duration in the JSON (they must sum to the total),
    or the plan failed validation. Short totals also generated plans
    build refused: default fades 0.8+2.5 exceed a 2s total.
    """

    def _run_cli(self, argv):
        import contextlib
        import io
        from morning_radio.cli import main
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_cli_total_seconds_sets_total_and_shot_durations(self):
        import json
        code, out, _ = self._run_cli(
            ["plan", "--date", "2026-12-30", "--total-seconds", "18"])
        self.assertEqual(code, 0)
        plan = json.loads(out)
        self.assertEqual(plan["total_seconds"], 18.0)
        self.assertAlmostEqual(
            sum(s["duration"] for s in plan["shots"]), 18.0, delta=0.01)
        # Default unchanged when the flag is absent.
        code, out, _ = self._run_cli(["plan", "--date", "2026-12-30"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["total_seconds"], 22.0)

    def test_cli_total_seconds_rejects_non_positive_and_nan(self):
        for value in ("0", "-3", "nan", "inf"):
            code, out, err = self._run_cli(
                ["plan", "--date", "2026-12-30",
                 "--total-seconds", value])
            self.assertEqual(code, 2, value)
            self.assertIn("--total-seconds", err)
            self.assertEqual(out, "")

    def test_short_plan_scales_music_fades_to_fit(self):
        plan = make_plan(date(2026, 12, 30), total_seconds=2.0)
        self.assertLessEqual(
            plan.music_fade_in_seconds + plan.music_fade_out_seconds, 2.0)
        self.assertFalse(
            [p for p in validate_plan(plan) if "fade" in p or "淡" in p])
        normal = make_plan(date(2026, 12, 30))
        self.assertEqual(
            (normal.music_fade_in_seconds, normal.music_fade_out_seconds),
            (0.8, 2.5))


class PlanFileTypeTest(unittest.TestCase):
    """Wrong-typed fields in a hand-edited plan are named, not crashed on.

    Verified before the fix: total_seconds "22" (quoted), a null
    music_volume or line_zh, and a quoted shot duration all loaded
    fine, then ``check`` died with a raw TypeError/AttributeError
    traceback that never named the field. ``true`` as a duration
    silently meant 1 second (bool is an int subclass).
    """

    def _data(self):
        return make_plan(date(2026, 12, 12)).to_dict()

    def test_wrong_typed_fields_rejected_naming_the_field(self):
        cases = [
            ("total_seconds", lambda d: d.update(total_seconds="22")),
            ("total_seconds", lambda d: d.update(total_seconds=True)),
            ("music_volume", lambda d: d.update(music_volume=None)),
            ("duration", lambda d: d["shots"][0].update(duration="4.5")),
            ("line_zh", lambda d: d["shots"][0].update(line_zh=None)),
            ("shots", lambda d: d.update(shots={"a": 1})),
            ("theme", lambda d: d.pop("theme")),
            ("totl_seconds", lambda d: d.update(totl_seconds=22)),
        ]
        for field_name, mutate in cases:
            data = self._data()
            mutate(data)
            with self.assertRaises(ValueError) as ctx:
                EpisodePlan.from_dict(data)
            self.assertIn(field_name, str(ctx.exception), field_name)

    def test_int_numbers_accepted_and_input_not_mutated(self):
        data = self._data()
        data["total_seconds"] = 22  # JSON int, not float
        again = EpisodePlan.from_dict(data)
        self.assertEqual(again.total_seconds, 22.0)
        # from_dict used to pop "shots" out of the caller's dict.
        self.assertIn("shots", data)
        self.assertEqual(len(data["shots"]), len(again.shots))

    def test_cli_check_wrong_typed_plan_plain_message(self):
        import contextlib
        import io
        import json
        import os
        import tempfile
        from morning_radio.cli import main
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "plan.json")
            data = self._data()
            data["total_seconds"] = "22"
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(err):
                code = main(["check", path])
            self.assertEqual(code, 2)
            self.assertIn(path, err.getvalue())
            self.assertIn("total_seconds", err.getvalue())
            self.assertNotIn("Traceback", err.getvalue())
