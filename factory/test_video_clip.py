"""video_clip path, validation, geometry, mux, cache, and concat invariants."""

from __future__ import annotations

import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

FACTORY = Path(__file__).resolve().parent
ROOT = FACTORY.parent
if str(FACTORY) not in sys.path:
    sys.path.insert(0, str(FACTORY))

from cache import file_fingerprint, stamp_ok, write_mark  # noqa: E402
from ff import check_call, probe_media  # noqa: E402
from mux import CLIP_A, clip_v_args, concat_clips, make_beat_clip  # noqa: E402
from validate import validate  # noqa: E402
from video_clip import (  # noqa: E402
    paint_video_clip_backdrop,
    render_video_clip_beat,
    resolve_video_clip,
    video_clip_key,
    video_clip_problems,
    video_clip_target_box,
)

SEED = 20261225


def _ffmpeg_ok() -> bool:
    try:
        from ff import ffmpeg_exe

        ffmpeg_exe()
        return True
    except FileNotFoundError:
        return False


def write_color_clip(
    dest: Path,
    *,
    seconds: float = 1.0,
    size: str = "320x240",
    color: str = "red",
    audio: bool = False,
    freq: int = 440,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s={size}:d={seconds:.3f}:r=15",
    ]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds:.3f}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "15"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    else:
        cmd += ["-an"]
    cmd.append(str(dest))
    check_call(cmd)
    return dest


def write_silence(dest: Path, seconds: float = 1.2) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    check_call(
        [
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-t",
            f"{seconds:.3f}",
            str(dest),
        ]
    )
    return dest


def _lesson(beats: list[dict], **extra) -> dict:
    data = {
        "id": "CLIP-TEST",
        "title_en": "Clip lesson",
        "title_zh": "片段课",
        "title_zh_hk": "片段課",
        "duration_target_s": sum(float(b.get("seconds") or 0) for b in beats),
        "beats": beats,
    }
    data.update(extra)
    return data


class VideoClipPathTests(unittest.TestCase):
    def test_resolves_beside_yaml_then_repo_media_and_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            yaml_dir = work / "lesson"
            yaml_dir.mkdir()
            yaml_path = yaml_dir / "lesson.yaml"
            yaml_path.write_text("id: x\n", encoding="utf-8")
            beside = yaml_dir / "beside.mp4"
            beside.write_bytes(b"beside")
            found, err = resolve_video_clip("beside.mp4", yaml_path, root=work)
            self.assertEqual(err, "")
            self.assertEqual(found, beside.resolve())

            repo_clip = work / "root.mp4"
            repo_clip.write_bytes(b"root")
            found, err = resolve_video_clip("root.mp4", yaml_path, root=work)
            self.assertEqual(err, "")
            self.assertEqual(found, repo_clip.resolve())

            media = work / "media-root"
            media.mkdir()
            media_clip = media / "local.mp4"
            media_clip.write_bytes(b"media")
            with patch.dict(os.environ, {"VF_MEDIA_ROOT": str(media)}):
                found, err = resolve_video_clip("local.mp4", yaml_path, root=work)
                self.assertEqual(err, "")
                self.assertEqual(found, media_clip.resolve())
                nested = media / "nested.mp4"
                nested.write_bytes(b"nested")
                found, err = resolve_video_clip("media/nested.mp4", yaml_path, root=work)
                self.assertEqual(err, "")
                self.assertEqual(found, nested.resolve())

            out = work / "out-root"
            out.mkdir()
            out_clip = out / "cell.mp4"
            out_clip.write_bytes(b"out")
            with patch.dict(os.environ, {"VF_OUT": str(out), "VF_MEDIA_ROOT": str(media)}):
                found, err = resolve_video_clip("cell.mp4", yaml_path, root=work)
                self.assertEqual(err, "")
                self.assertEqual(found, out_clip.resolve())
                found, err = resolve_video_clip("out/cell.mp4", yaml_path, root=work)
                self.assertEqual(err, "")
                self.assertEqual(found, out_clip.resolve())

    def test_rejects_urls_parents_absolutes_and_bad_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            yaml_path = work / "lesson.yaml"
            yaml_path.write_text("id: x\n", encoding="utf-8")
            cases = [
                (None, "relative path"),
                ("", "missing video"),
                ("https://example.com/a.mp4", "URL"),
                ("http://example.com/a.mp4", "URL"),
                ("file://tmp/a.mp4", "URL"),
                ("../secret.mp4", "allowed roots"),
                (r"..\secret.mp4", "allowed roots"),
                ("clips/../../secret.mp4", "allowed roots"),
                (str((work / "abs.mp4").resolve()), "absolute"),
                ("clip.avi", ".mp4, .mov, or .webm"),
                ("clip.gif", ".mp4, .mov, or .webm"),
            ]
            for raw, needle in cases:
                with self.subTest(raw=raw):
                    found, err = resolve_video_clip(raw, yaml_path, root=work)
                    self.assertIsNone(found)
                    self.assertIn(needle, err)


class VideoClipValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not _ffmpeg_ok():
            raise unittest.SkipTest("ffmpeg required")

    def test_valid_and_invalid_timing_fit_audio(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            silent = write_color_clip(root / "silent.mp4", seconds=1.0, audio=False)
            voiced = write_color_clip(root / "voiced.mp4", seconds=1.0, audio=True)
            yaml_path = root / "lesson.yaml"
            yaml_path.write_text("id: CLIP-TEST\n", encoding="utf-8")
            lesson = _lesson(
                [{
                    "id": "clip",
                    "visual": "video_clip",
                    "seconds": 4,
                    "en": "Watch.",
                    "zh": "看。",
                    "video": "silent.mp4",
                }],
                languages=["en", "zh"],
            )
            lesson["_yaml"] = str(yaml_path)
            self.assertEqual(video_clip_problems(lesson["beats"][0], lesson, yaml_path), [])

            bad_start = dict(lesson["beats"][0], clip_start=-0.1)
            self.assertTrue(any("clip_start" in msg for msg in video_clip_problems(bad_start, lesson, yaml_path)))
            bad_end = dict(lesson["beats"][0], clip_start=0.2, clip_end=0.2)
            self.assertTrue(any("clip_end" in msg for msg in video_clip_problems(bad_end, lesson, yaml_path)))
            bad_fit = dict(lesson["beats"][0], clip_fit="stretch")
            self.assertTrue(any("clip_fit" in msg for msg in video_clip_problems(bad_fit, lesson, yaml_path)))
            bad_audio = dict(lesson["beats"][0], clip_audio="loud")
            self.assertTrue(any("clip_audio" in msg for msg in video_clip_problems(bad_audio, lesson, yaml_path)))
            staged = dict(lesson["beats"][0], s1_en="Nope.")
            self.assertTrue(any("unstaged" in msg for msg in video_clip_problems(staged, lesson, yaml_path)))

            duck_silent = dict(lesson["beats"][0], clip_audio="duck")
            self.assertEqual(video_clip_problems(duck_silent, lesson, yaml_path), [])
            keep_silent = dict(lesson["beats"][0], clip_audio="keep")
            self.assertTrue(any("audio stream" in msg for msg in video_clip_problems(keep_silent, lesson, yaml_path)))
            keep_voiced = dict(lesson["beats"][0], video="voiced.mp4", clip_audio="keep")
            self.assertEqual(video_clip_problems(keep_voiced, lesson, yaml_path), [])
            self.assertTrue(silent.is_file() and voiced.is_file())

    def test_language_overrides_and_validate_lesson(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            write_color_clip(root / "en.mp4", color="red")
            write_color_clip(root / "zh.mp4", color="blue")
            yaml_path = root / "lesson.yaml"
            beat = {
                "id": "clip",
                "visual": "video_clip",
                "seconds": 4,
                "en": "Watch.",
                "zh": "看。",
                "video_en": "en.mp4",
                "video_zh": "zh.mp4",
            }
            lesson = _lesson([beat], languages=["en", "zh"])
            yaml_path.write_text("id: CLIP-TEST\n", encoding="utf-8")
            self.assertEqual(video_clip_problems(beat, lesson, yaml_path), [])
            missing_zh = dict(beat)
            missing_zh.pop("video_zh")
            problems = video_clip_problems(missing_zh, lesson, yaml_path)
            self.assertTrue(any("zh" in msg for msg in problems))

            lesson["_yaml"] = str(yaml_path)
            errors = validate(lesson, glyphs=False, source=yaml_path)
            self.assertEqual(errors, [])

            late = dict(beat, clip_start=5)
            late_lesson = _lesson([late], languages=["en", "zh"])
            late_errors = validate(late_lesson, glyphs=False, source=yaml_path)
            self.assertTrue(any("clip_start" in msg for msg in late_errors))


class VideoClipGeometryTests(unittest.TestCase):
    def test_target_box_stays_above_captions_for_seeded_frames(self) -> None:
        from mux import caption_safe_top
        from theme import load_theme

        theme = load_theme("cuhk-navy")
        rng = random.Random(SEED)
        frames = [(1920, 1080), (1080, 1920)]
        beats = [
            {"id": "framed", "visual": "video_clip", "title_en": "Watch the tray", "caption_en": "Hold still"},
            {"id": "full", "visual": "video_clip"},
        ]
        lesson = {"id": "CLIP-GEOM", "title_en": "Lesson title"}
        for frame in frames:
            safe = caption_safe_top(frame[1])
            for beat in beats:
                for _ in range(4):
                    # Seeded aspect ratios only affect contain-fit later; the
                    # target box itself is a layout invariant of the frame.
                    _ = (rng.randint(160, 1920), rng.randint(120, 1920))
                    box = video_clip_target_box(
                        beat, lesson, code="en", theme=theme, frame=frame,
                    )
                    x, y, w, h = box
                    self.assertGreater(w, 8, box)
                    self.assertGreater(h, 8, box)
                    self.assertGreaterEqual(x, 0)
                    self.assertGreaterEqual(y, 0)
                    self.assertLessEqual(x + w, frame[0])
                    self.assertLess(y + h, safe, (frame, beat["id"], box, safe))
                    image, painted = paint_video_clip_backdrop(
                        beat, lesson, code="en", theme=theme, frame=frame,
                    )
                    try:
                        self.assertEqual(painted, box)
                        self.assertEqual(image.size, frame)
                    finally:
                        image.close()

    def test_focus_mode_backdrop_matches_render_beat(self) -> None:
        from PIL import ImageChops
        from slides import render_beat
        from theme import load_theme

        theme = load_theme("cuhk-navy")
        beat = {"id": "focus-clip", "visual": "video_clip", "kicker_en": "Demo", "title_en": "Focus"}
        lesson = {"id": "CLIP-FOCUS", "title_en": "Lesson", "slide_style": "focus"}
        direct, _box = paint_video_clip_backdrop(beat, lesson, code="en", theme=theme, frame=(1920, 1080))
        via_render = render_beat(beat, lesson, 1, 1, lang_labels="en", theme=theme)
        try:
            diff = ImageChops.difference(direct, via_render)
            self.assertIsNone(diff.getbbox(), "focus-mode video_clip backdrop diverged from render_beat")
        finally:
            direct.close()
            via_render.close()


@unittest.skipUnless(_ffmpeg_ok(), "ffmpeg required")
class VideoClipRenderTests(unittest.TestCase):
    def _render(self, root: Path, beat: dict, *, duration: float = 1.2, lang: str = "en") -> Path:
        audio = write_silence(root / "tts.wav", seconds=duration)
        dest = root / f"{beat['id']}-{beat.get('clip_fit', 'hold')}-{beat.get('clip_audio', 'mute')}.mp4"
        lesson = _lesson([beat], languages=["en"])
        lesson["_yaml"] = str(root / "lesson.yaml")
        (root / "lesson.yaml").write_text("id: CLIP-TEST\n", encoding="utf-8")
        render_video_clip_beat(
            beat,
            lesson,
            lang=lang,
            dest=dest,
            audio=audio,
            duration=duration,
            pages=["Watch the tray."],
            holds=[duration],
            yaml_path=root / "lesson.yaml",
            captions=True,
            progress_bar=True,
            frame=(1920, 1080),
        )
        return dest

    def test_hold_loop_mute_duck_keep_and_probe(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            write_color_clip(root / "short.mp4", seconds=0.4, audio=False)
            write_color_clip(root / "voiced.mp4", seconds=0.6, audio=True)
            cases = [
                {"id": "hold", "video": "short.mp4", "clip_fit": "hold", "clip_audio": "mute"},
                {"id": "loop", "video": "short.mp4", "clip_fit": "loop", "clip_audio": "mute"},
                {"id": "duck-silent", "video": "short.mp4", "clip_fit": "hold", "clip_audio": "duck"},
                {"id": "duck-audio", "video": "voiced.mp4", "clip_fit": "hold", "clip_audio": "duck"},
                {"id": "keep", "video": "voiced.mp4", "clip_fit": "hold", "clip_audio": "keep"},
            ]
            for case in cases:
                beat = {
                    "visual": "video_clip",
                    "seconds": 1.2,
                    "en": "Watch.",
                    "title_en": "Clip",
                    **case,
                }
                with self.subTest(case=case["id"]):
                    dest = self._render(root, beat, duration=1.2)
                    info = probe_media(dest)
                    self.assertTrue(info.get("ok"), info)
                    self.assertTrue(info.get("has_video"), info)
                    self.assertTrue(info.get("has_audio"), info)
                    self.assertEqual(info.get("width"), 1920)
                    self.assertEqual(info.get("height"), 1080)
                    self.assertAlmostEqual(float(info.get("duration_s") or 0), 1.2, delta=0.25)
                    audio = info.get("audio") or {}
                    self.assertEqual(int(audio.get("sample_rate") or 0), 48000)
                    self.assertEqual(int(audio.get("channels") or 0), 2)

    def test_cache_reuses_and_invalidates_on_bytes_or_trim(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            clip = write_color_clip(root / "clip.mp4", seconds=0.8, color="green")
            yaml_path = root / "lesson.yaml"
            yaml_path.write_text("id: CLIP-TEST\n", encoding="utf-8")
            audio = write_silence(root / "tts.wav", 1.0)
            beat = {
                "id": "clip",
                "visual": "video_clip",
                "seconds": 1.0,
                "en": "Watch.",
                "video": "clip.mp4",
                "clip_start": 0,
                "clip_fit": "hold",
                "clip_audio": "mute",
            }
            lesson = _lesson([beat], languages=["en"])
            dest = root / "beat.mp4"
            key = video_clip_key(
                beat, lesson, lang="en", second=None, pages=["Watch."], holds=[1.0],
                audio=audio, captions=True, progress_bar=True, frame=(1920, 1080),
                backdrop_stamp="backdrop-a", yaml_path=yaml_path,
            )
            render_video_clip_beat(
                beat, lesson, lang="en", dest=dest, audio=audio, duration=1.0,
                pages=["Watch."], holds=[1.0], yaml_path=yaml_path, frame=(1920, 1080),
            )
            write_mark(dest, key)
            self.assertTrue(stamp_ok(dest, key))
            first = file_fingerprint(clip)

            same = video_clip_key(
                beat, lesson, lang="en", second=None, pages=["Watch."], holds=[1.0],
                audio=audio, captions=True, progress_bar=True, frame=(1920, 1080),
                backdrop_stamp="backdrop-a", yaml_path=yaml_path,
            )
            self.assertEqual(same, key)

            write_color_clip(clip, seconds=0.8, color="yellow")
            self.assertNotEqual(file_fingerprint(clip)["sha256"], first["sha256"])
            changed_bytes = video_clip_key(
                beat, lesson, lang="en", second=None, pages=["Watch."], holds=[1.0],
                audio=audio, captions=True, progress_bar=True, frame=(1920, 1080),
                backdrop_stamp="backdrop-a", yaml_path=yaml_path,
            )
            self.assertNotEqual(changed_bytes, key)

            trimmed = dict(beat, clip_start=0.1)
            changed_trim = video_clip_key(
                trimmed, lesson, lang="en", second=None, pages=["Watch."], holds=[1.0],
                audio=audio, captions=True, progress_bar=True, frame=(1920, 1080),
                backdrop_stamp="backdrop-a", yaml_path=yaml_path,
            )
            self.assertNotEqual(changed_trim, changed_bytes)

    def test_concat_with_normal_slide_beat(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            write_color_clip(root / "clip.mp4", seconds=0.5, audio=False)
            yaml_path = root / "lesson.yaml"
            yaml_path.write_text("id: CLIP-TEST\n", encoding="utf-8")
            audio = write_silence(root / "tts.wav", 1.0)
            beat = {
                "id": "clip",
                "visual": "video_clip",
                "seconds": 1.0,
                "en": "Watch.",
                "video": "clip.mp4",
            }
            lesson = _lesson([beat], languages=["en"])
            clip_mp4 = root / "clip-beat.mp4"
            render_video_clip_beat(
                beat, lesson, lang="en", dest=clip_mp4, audio=audio, duration=1.0,
                pages=["Watch."], holds=[1.0], yaml_path=yaml_path, frame=(1920, 1080),
            )

            slide = root / "slide.png"
            with Image.new("RGB", (1920, 1080), (247, 244, 238)) as image:
                image.save(slide)
            slide_mp4 = root / "slide-beat.mp4"
            make_beat_clip([slide], [1.0], audio, slide_mp4, progress_bar=True, size=(1920, 1080))

            joined = root / "joined.mp4"
            concat_clips([clip_mp4, slide_mp4], joined)
            info = probe_media(joined)
            self.assertTrue(info.get("ok"), info)
            self.assertTrue(info.get("has_video"), info)
            self.assertTrue(info.get("has_audio"), info)
            self.assertGreater(float(info.get("duration_s") or 0), 1.6)
            self.assertTrue(clip_v_args())
            self.assertTrue(CLIP_A)

    def test_trimmed_loop_repeats_clip_start_instead_of_freezing(self) -> None:
        from video_clip import extract_clip_frame

        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            src = root / "multi.mp4"
            check_call([
                "-y",
                "-f", "lavfi", "-i", "color=c=blue:s=160x90:d=0.500:r=15",
                "-f", "lavfi", "-i", "color=c=red:s=160x90:d=0.500:r=15",
                "-f", "lavfi", "-i", "color=c=green:s=160x90:d=0.500:r=15",
                "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
                "-map", "[v]", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "15", "-an",
                str(src),
            ])
            beat = {
                "id": "loop-motion",
                "visual": "video_clip",
                "seconds": 2.4,
                "en": "Loop.",
                "video": "multi.mp4",
                "clip_start": 0.5,
                "clip_end": 1.5,
                "clip_fit": "loop",
                "clip_audio": "mute",
            }
            dest = self._render(root, beat, duration=2.4)
            f_start = extract_clip_frame(dest, 0.2)
            f_mid = extract_clip_frame(dest, 0.75)
            f_loop = extract_clip_frame(dest, 1.2)
            self.assertIsNotNone(f_start)
            self.assertIsNotNone(f_mid)
            self.assertIsNotNone(f_loop)
            assert f_start is not None and f_mid is not None and f_loop is not None
            try:
                p_start = f_start.getpixel((960, 450))
                p_mid = f_mid.getpixel((960, 450))
                p_loop = f_loop.getpixel((960, 450))
                # First half of trim is red (R > G, R > B); second half is green (G > R, G > B).
                self.assertGreater(p_start[0], p_start[1] + 50, p_start)
                self.assertGreater(p_mid[1], p_mid[0] + 50, p_mid)
                # After 1.0s segment finishes, t=1.2s must loop back to red (not stay green or jump to blue).
                self.assertGreater(p_loop[0], p_loop[1] + 50, p_loop)
                self.assertGreater(p_loop[0], p_loop[2] + 50, p_loop)
            finally:
                f_start.close()
                f_mid.close()
                f_loop.close()

    def test_duck_preserves_narration_loudness_without_6db_drop(self) -> None:
        from loudness import measure_loudness

        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            voiced = write_color_clip(root / "voiced.mp4", seconds=1.0, audio=True, freq=220)
            tts = root / "tts_tone.wav"
            check_call([
                "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1.2",
                "-ac", "2", "-ar", "48000", str(tts),
            ])
            lesson = _lesson([{
                "id": "duck-check",
                "visual": "video_clip",
                "seconds": 1.2,
                "en": "Watch.",
                "video": "voiced.mp4",
            }], languages=["en"])
            yaml_path = root / "lesson.yaml"
            yaml_path.write_text("id: CLIP-TEST\n", encoding="utf-8")
            mute_mp4 = root / "mute.mp4"
            duck_mp4 = root / "duck.mp4"
            render_video_clip_beat(
                dict(lesson["beats"][0], clip_audio="mute"),
                lesson, lang="en", dest=mute_mp4, audio=tts, duration=1.2,
                pages=["Watch."], holds=[1.2], yaml_path=yaml_path, frame=(1920, 1080),
            )
            render_video_clip_beat(
                dict(lesson["beats"][0], clip_audio="duck"),
                lesson, lang="en", dest=duck_mp4, audio=tts, duration=1.2,
                pages=["Watch."], holds=[1.2], yaml_path=yaml_path, frame=(1920, 1080),
            )
            mute_lufs = measure_loudness(mute_mp4).integrated_lufs
            duck_lufs = measure_loudness(duck_mp4).integrated_lufs
            self.assertAlmostEqual(duck_lufs, mute_lufs, delta=1.5)
            self.assertTrue(voiced.is_file())

    def test_slide_lang_index_n_and_bilingual_title_stamp(self) -> None:
        from slides.stamps import beat_stamp

        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            write_color_clip(root / "zh.mp4", seconds=0.6, color="blue")
            yaml_path = root / "lesson.yaml"
            yaml_path.write_text("id: CLIP-TEST\n", encoding="utf-8")
            audio = write_silence(root / "tts.wav", 0.8)
            beat = {
                "id": "bi",
                "visual": "video_clip",
                "seconds": 0.8,
                "title_zh": "中文标题",
                "video_zh": "zh.mp4",
            }
            lesson = {"id": "CLIP-BI", "title_en": "English lesson", "title_zh": "中文课", "beats": [beat]}
            key_a = video_clip_key(
                beat, lesson, lang="zh", slide_lang="en", second=None,
                pages=["p"], holds=[0.8], audio=audio, captions=True,
                progress_bar=True, frame=(1920, 1080), backdrop_stamp="b",
                yaml_path=yaml_path, index=1, n=3,
            )
            key_b = video_clip_key(
                beat, lesson, lang="zh", slide_lang="zh", second=None,
                pages=["p"], holds=[0.8], audio=audio, captions=True,
                progress_bar=True, frame=(1920, 1080), backdrop_stamp="b",
                yaml_path=yaml_path, index=1, n=3,
            )
            key_idx = video_clip_key(
                beat, lesson, lang="zh", slide_lang="en", second=None,
                pages=["p"], holds=[0.8], audio=audio, captions=True,
                progress_bar=True, frame=(1920, 1080), backdrop_stamp="b",
                yaml_path=yaml_path, index=2, n=3,
            )
            self.assertNotEqual(key_a, key_b)
            self.assertNotEqual(key_a, key_idx)

            stamp_1 = beat_stamp(beat, "en", "zh", None, None, lesson=lesson)
            lesson_edited = dict(lesson, title_en="Renamed lesson")
            stamp_2 = beat_stamp(beat, "en", "zh", None, None, lesson=lesson_edited)
            self.assertNotEqual(stamp_1, stamp_2)


if __name__ == "__main__":
    unittest.main()
