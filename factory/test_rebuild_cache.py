"""Rebuild cache: keep stamped clips, copy concat, skip restage, zip lengths."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build
import ff
from mux import concat_clips, write_concat
from slides import render_lesson_slides, stage_plan, write_stage_slides
from theme import load_theme


def _release_build_logs(previous):
    """Close build.log handles before a temp directory is removed."""
    stdout, stderr = previous
    for stream in (sys.stdout, sys.stderr):
        if stream is stdout or stream is stderr:
            continue
        for handle in getattr(stream, "streams", [])[1:]:
            handle.close()
    sys.stdout, sys.stderr = stdout, stderr


def _tiny_lesson() -> dict:
    return {
        "id": "REBUILD-CACHE",
        "title_en": "Cache",
        "title_zh": "缓存",
        "title_zh_hk": "快取",
        "beats": [{
            "id": "opening",
            "visual": "title_card",
            "seconds": 2,
            "title_en": "Cache",
            "title_zh": "缓存",
            "title_zh_hk": "快取",
            "en": "Keep the clip.",
            "zh": "留下片段。",
            "zh_hk": "留低片段。",
        }],
    }


def _stage_lesson() -> dict:
    return {
        "id": "REBUILD-STAGE",
        "title_en": "Stages",
        "title_zh": "阶段",
        "beats": [{
            "id": "vs",
            "visual": "two_column",
            "seconds": 12,
            "kicker_en": "COMPARE",
            "title_en": "Two views",
            "title_zh": "两种看法",
            "left_en": "The mean uses every value.",
            "left_zh": "均值用到每一个数。",
            "right_en": "The median ignores the gap.",
            "right_zh": "中位数不管差距。",
            "en": "Mean versus median.",
            "zh": "均值对中位数。",
        }],
    }


class SweepKeepsStampedIntermediates(unittest.TestCase):
    def test_successful_video_sweep_keeps_clips_and_captions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            clips = out / "clips" / "en"
            captions = out / "captions" / "en"
            padded = out / "audio" / "padded" / "en"
            bars = out / "preview" / "_bars"
            for folder in (clips, captions, padded, bars):
                folder.mkdir(parents=True)
            clip = clips / "01_opening.mp4"
            clip.write_bytes(b"clip-bytes")
            (clips / "01_opening.mp4.stamp").write_text("abc\n", encoding="utf-8")
            caption = captions / "01_opening_01.png"
            caption.write_bytes(b"caption-bytes")
            (captions / "01_opening_01.png.stamp").write_text("cap\n", encoding="utf-8")
            (padded / "opening.mp3").write_bytes(b"pad")
            (bars / "bar.png").write_bytes(b"bar")
            concat = out / "cells" / "lesson.concat.txt"
            concat.parent.mkdir()
            concat.write_text("file 'x'\n", encoding="utf-8")
            raw = out / "audio" / "en" / "opening.mp3"
            raw.parent.mkdir(parents=True)
            raw.write_bytes(b"raw-speech")

            build.sweep_intermediates(out, videos=True)

            self.assertTrue(clip.is_file())
            self.assertEqual(clip.read_bytes(), b"clip-bytes")
            self.assertTrue((clips / "01_opening.mp4.stamp").is_file())
            self.assertTrue(caption.is_file())
            self.assertTrue((captions / "01_opening_01.png.stamp").is_file())
            self.assertFalse(padded.exists())
            self.assertFalse(bars.exists())
            self.assertFalse(concat.exists())
            self.assertTrue(raw.is_file())

    def test_keep_intermediates_skips_the_whole_sweep(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            padded = out / "audio" / "padded" / "en"
            padded.mkdir(parents=True)
            leftover = padded / "opening.mp3"
            leftover.write_bytes(b"pad")
            with patch.dict(os.environ, {"VF_KEEP_INTERMEDIATES": "1"}):
                build.sweep_intermediates(out, videos=True)
            self.assertTrue(leftover.is_file())

    def test_sweep_removes_tts_scratch_and_keeps_speech(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            audio = out / "audio" / "en"
            audio.mkdir(parents=True)
            speech = audio / "opening.mp3"
            sidecar = audio / "opening.mp3.words.json"
            speech.write_bytes(b"raw-speech")
            sidecar.write_text('{"backend":"edge","words":[]}\n', encoding="utf-8")
            leftovers = [
                audio / "hook.123.1.part.mp3",
                audio / "hook.123.1.part.mp3.words.json",
                audio / "hook.123.1.part.mp3.boundary.ndjson",
            ]
            for path in leftovers:
                path.write_bytes(b"scratch")

            build.sweep_intermediates(out, videos=True)

            for path in leftovers:
                self.assertFalse(path.exists(), path.name)
            self.assertTrue(speech.is_file())
            self.assertEqual(speech.read_bytes(), b"raw-speech")
            self.assertTrue(sidecar.is_file())
            self.assertEqual(sidecar.read_text(encoding="utf-8"), '{"backend":"edge","words":[]}\n')

    def test_keep_intermediates_keeps_tts_scratch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            audio = out / "audio" / "en"
            audio.mkdir(parents=True)
            leftovers = [
                audio / "hook.123.1.part.mp3",
                audio / "hook.123.1.part.mp3.words.json",
                audio / "hook.123.1.part.mp3.boundary.ndjson",
            ]
            for path in leftovers:
                path.write_bytes(b"scratch")
            with patch.dict(os.environ, {"VF_KEEP_INTERMEDIATES": "1"}):
                build.sweep_intermediates(out, videos=True)
            for path in leftovers:
                self.assertTrue(path.is_file(), path.name)


class ConcatCopiesSingleClip(unittest.TestCase):
    def test_single_beat_concat_preserves_source_clip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "clips" / "01_opening.mp4"
            source.parent.mkdir()
            payload = b"cached-beat-clip-bytes"
            source.write_bytes(payload)
            dest = root / "cells" / "lesson_en.mp4"
            concat_clips([source], dest)
            self.assertTrue(source.is_file())
            self.assertTrue(dest.is_file())
            self.assertEqual(source.read_bytes(), payload)
            self.assertEqual(dest.read_bytes(), payload)


class WriteConcatLengths(unittest.TestCase):
    def test_mismatched_slides_and_durations_raise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slides = [root / "a.png", root / "b.png"]
            with self.assertRaises(ValueError) as caught:
                write_concat(slides, [1.0], root / "list.concat.txt")
            self.assertIn("lengths differ", str(caught.exception))

    def test_beat_assembly_zip_raises_on_mismatch(self) -> None:
        with self.assertRaises(ValueError) as caught:
            list(build._zip_eq(["a", "b"], [1.0], what="beats en"))
        self.assertIn("lengths differ", str(caught.exception))


class RestageSkip(unittest.TestCase):
    def test_unchanged_stage_plan_does_not_rewrite_stills(self) -> None:
        lesson = _stage_lesson()
        theme = load_theme("cuhk-navy")
        beat = lesson["beats"][0]
        self.assertEqual(stage_plan(beat, 12.0), [1, 2, 3])
        self.assertEqual(stage_plan(beat, 3.0), [0])
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "slides"
            render_lesson_slides(lesson, dest, label_lang="en", theme=theme)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            staged = [
                dest / "01_vs_s1.png",
                dest / "01_vs_s2.png",
                dest / "01_vs_s3.png",
            ]
            for path in staged:
                self.assertTrue(path.is_file(), path)
                os.utime(path, (1_700_000_000, 1_700_000_000))
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            for path in staged:
                self.assertEqual(int(path.stat().st_mtime), 1_700_000_000, path.name)

            write_stage_slides(lesson, dest, "en", [3.0], theme=theme)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            for path in staged:
                self.assertNotEqual(int(path.stat().st_mtime), 1_700_000_000, path.name)


class ClipReuseOnRebuild(unittest.TestCase):
    def test_second_build_reuses_cached_clip(self) -> None:
        lesson = _tiny_lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_root = root / "out"
            audio = out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3"
            audio.parent.mkdir(parents=True)
            ff.check_call([
                "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.8",
                "-c:a", "libmp3lame", str(audio),
            ])
            env = {
                "VF_CLIP_JOBS": "1",
                "VF_BEAT_FADE": "0",
                "VF_PAD_CAP": "",
            }
            previous = sys.stdout, sys.stderr
            encode_calls = {"n": 0}
            real_encode = build.make_beat_clip

            def counting_encode(*args, **kwargs):
                encode_calls["n"] += 1
                return real_encode(*args, **kwargs)

            try:
                with patch.dict(os.environ, env), patch.object(build, "make_beat_clip", counting_encode):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    lesson_out = out_root / "lessons" / lesson["id"]
                    clip = lesson_out / "clips" / "en" / "01_opening.mp4"
                    caption_dir = lesson_out / "captions" / "en"
                    self.assertTrue(clip.is_file())
                    self.assertTrue((clip.parent / "01_opening.mp4.stamp").is_file())
                    self.assertTrue(caption_dir.is_dir())
                    self.assertTrue(any(caption_dir.glob("*.png")))
                    self.assertFalse((lesson_out / "audio" / "padded").exists())
                    first_mtime = clip.stat().st_mtime_ns
                    first_bytes = clip.read_bytes()
                    first_calls = encode_calls["n"]
                    self.assertGreaterEqual(first_calls, 1)

                    with redirect_stdout(StringIO()) as log:
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    self.assertEqual(encode_calls["n"], first_calls)
                    self.assertTrue(clip.is_file())
                    self.assertEqual(clip.stat().st_mtime_ns, first_mtime)
                    self.assertEqual(clip.read_bytes(), first_bytes)
                    self.assertIn("clip: reuse", log.getvalue())
            finally:
                _release_build_logs(previous)


if __name__ == "__main__":
    unittest.main()
