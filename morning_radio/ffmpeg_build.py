"""Build the ffmpeg command that assembles one episode.

Pipeline: trim/scale each real-footage clip to its line duration ->
concat -> burn bilingual ASS subtitles -> mix narration over gentle
piano (music ducked under voice) -> H.264/AAC MP4.

Vertical (TikTok) output is re-laid-out from the source clips at
1080x1920; a horizontal master is never just shrunk/cropped, so the
date card and subtitles are never cut off.
"""
from __future__ import annotations

import math
import shlex
import subprocess

from .plan import LAYOUTS, EpisodePlan, is_still_image


def escape_subtitle_path(path: str) -> str:
    """Quote a subtitle path for ffmpeg's ``subtitles=`` filter argument.

    The path is parsed twice — once as filtergraph syntax, once as the
    filter's own options — so the escaping is not the obvious one.
    Inside the single quotes, ``;``, ``,`` and ``[ ]`` are safe as-is,
    but ``:`` (option separator, e.g. a Windows drive letter) and ``=``
    (option assignment) still need a backslash. An apostrophe cannot
    appear inside the quotes at all: ``\\'`` there ends the quote and
    the rest of the path is parsed as more filters (verified: a folder
    like ``it's [a];b,c`` died with "No such filter: 'b'"). The quote
    must be closed, the apostrophe written triple-escaped for the two
    parsing levels, and the quote reopened. Backslashes become ``/``
    first so Windows paths work.
    """
    escaped = (path.replace("\\", "/")
               .replace(":", "\\:")
               .replace("=", "\\=")
               .replace("'", "'\\\\\\''"))
    return f"'{escaped}'"


def build_ffmpeg_command(plan: EpisodePlan, subtitle_file: str,
                         output: str = "morning-radio.mp4",
                         fps: int = 25) -> list[str]:
    if plan.layout not in LAYOUTS:
        raise ValueError(
            f"layout must be one of {list(LAYOUTS)}, got {plan.layout!r}")
    # NaN/Infinity pass every range comparison (comparisons with NaN
    # are all False) and Python's json reads them from a hand-edited
    # plan, so without this the command would carry "-t nan" to ffmpeg.
    if not math.isfinite(plan.total_seconds) or plan.total_seconds <= 0:
        raise ValueError(
            f"total_seconds must be a positive number, "
            f"got {plan.total_seconds}")
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError(f"fps must be positive, got {fps}")
    width, height = plan.size
    # Never silently drop a shot without footage: subtitles and narration
    # are timed for every line, so a dropped shot shifts all later lines
    # against the picture. Refuse and name the shots to fill in.
    missing = [str(i) for i, s in enumerate(plan.shots, 1) if not s.footage]
    if missing:
        raise ValueError(
            "shots " + ", ".join(missing) + " have no footage; assign a clip "
            "(shot 1 may be the date-card PNG) to every shot before building")
    bad_duration = [str(i) for i, s in enumerate(plan.shots, 1)
                    if not math.isfinite(s.duration) or s.duration <= 0]
    if bad_duration:
        raise ValueError(
            "shots " + ", ".join(bad_duration) + " have non-positive duration")
    if not 0.0 <= plan.music_volume <= 1.0:
        raise ValueError(
            f"music_volume must be between 0 and 1, got {plan.music_volume}")
    for name, fade in (("music_fade_in_seconds", plan.music_fade_in_seconds),
                       ("music_fade_out_seconds", plan.music_fade_out_seconds)):
        if not math.isfinite(fade) or fade < 0 or fade > plan.total_seconds:
            raise ValueError(
                f"{name} must be between 0 and total_seconds "
                f"({plan.total_seconds:g}), got {fade:g}")
    if plan.music_fade_in_seconds + plan.music_fade_out_seconds > plan.total_seconds:
        raise ValueError(
            "music fade-in + fade-out exceed total_seconds; "
            "the bed would start fading out before it finished fading in")
    clips = plan.shots

    cmd: list[str] = ["ffmpeg", "-y"]
    for shot in clips:
        if is_still_image(shot.footage):
            # A still (e.g. the date-card PNG) is one frame; loop it or
            # the concat gets a single frame instead of the shot length.
            cmd += ["-loop", "1"]
        cmd += ["-t", f"{shot.duration:.3f}", "-i", shot.footage]
    audio_inputs = []
    if plan.narration_audio:
        cmd += ["-i", plan.narration_audio]
        audio_inputs.append(("narration", len(clips) + len(audio_inputs)))
    if plan.music_audio:
        cmd += ["-stream_loop", "-1", "-i", plan.music_audio]
        audio_inputs.append(("music", len(clips) + len(audio_inputs)))

    filters: list[str] = []
    for i, _shot in enumerate(clips):
        filters.append(
            f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},fps={fps},setsar=1,format=yuv420p[v{i}]"
        )
    concat_in = "".join(f"[v{i}]" for i in range(len(clips)))
    filters.append(f"{concat_in}concat=n={len(clips)}:v=1:a=0[base]")
    filters.append(f"[base]subtitles={escape_subtitle_path(subtitle_file)}[vout]")

    audio_map: list[str] = []
    if audio_inputs:
        parts = []
        for kind, idx in audio_inputs:
            vol = 1.0 if kind == "narration" else plan.music_volume
            chain = f"volume={vol},aresample=48000"
            if kind == "music":
                # The bed is looped; trim it to exactly total_seconds so
                # the mix has a finite end at the video's end (see amix
                # below), then fade it in under the opening line and out
                # over the closing blessing instead of starting/stopping
                # abruptly. The narration is never faded — that would
                # eat the first/last words.
                chain += f",atrim=0:{plan.total_seconds:.3f}"
                if plan.music_fade_in_seconds > 0:
                    chain += (f",afade=t=in:st=0:"
                              f"d={plan.music_fade_in_seconds:.3f}")
                if plan.music_fade_out_seconds > 0:
                    start = plan.total_seconds - plan.music_fade_out_seconds
                    chain += (f",afade=t=out:st={start:.3f}:"
                              f"d={plan.music_fade_out_seconds:.3f}")
            filters.append(f"[{idx}:a]{chain}[{kind}]")
            parts.append(f"[{kind}]")
        if len(parts) == 2:
            # normalize=0 is essential: amix defaults to scaling every
            # input by 1/inputs, which silently halved the narration
            # (-6 dB) on top of the explicit volume= filters above.
            # duration=longest, not first: the narration is the first
            # input and usually ends before total_seconds, so "first"
            # cut the whole audio track (piano included) the moment the
            # voice stopped — the fade-out scheduled at the video's end
            # never played and the closing seconds were silent. The
            # music chain is trimmed to total_seconds above, so longest
            # ends exactly at the video's end; a narration longer than
            # total_seconds is still capped by the output -t, which
            # qa.check_audio warns about before building.
            filters.append(f"{''.join(parts)}amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[aout]")
        else:
            filters.append(f"{parts[0]}anull[aout]")
        audio_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "160k"]

    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", *audio_map,
        "-t", f"{plan.total_seconds:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-movflags", "+faststart", output,
    ]
    return cmd


def command_to_string(cmd: list[str]) -> str:
    return " ".join(shlex.quote(part) for part in cmd)


def run_build(plan: EpisodePlan, subtitle_file: str, output: str,
              dry_run: bool = True) -> str:
    """Return the command string; only execute when dry_run is False."""
    cmd = build_ffmpeg_command(plan, subtitle_file, output)
    text = command_to_string(cmd)
    if not dry_run:
        subprocess.run(cmd, check=True)
    return text
