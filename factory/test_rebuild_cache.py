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
import pack
from cache import digest_obj, file_fingerprint, stamp_ok, write_mark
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


def _write_movie(dest: Path, seconds: float = 0.4) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    ff.check_call([
        "-y", "-f", "lavfi", "-i", f"color=c=black:s=64x64:d={seconds:.3f}",
        "-pix_fmt", "yuv420p", str(dest),
    ])


def _tiny_lesson() -> dict:
    return {
        "id": "REBUILD-CACHE",
        "title_en": "Cache",
        "title_zh": "缓存",
        "title_zh_hk": "快取",
        "duration_target_s": 2,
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
            (padded / "opening.wav").write_bytes(b"pad")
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
            self.assertTrue(padded.is_dir())
            self.assertTrue((padded / "opening.wav").is_file())
            self.assertFalse(bars.exists())
            self.assertFalse(concat.exists())
            self.assertTrue(raw.is_file())

    def test_successful_video_sweep_drops_legacy_padded_and_concat_mp3(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            padded = out / "audio" / "padded" / "en"
            padded.mkdir(parents=True)
            speech = out / "audio" / "en" / "opening.mp3"
            speech.parent.mkdir(parents=True)
            speech.write_bytes(b"raw-speech")
            (padded / "opening.wav").write_bytes(b"pcm-pad")
            (padded / "opening.mp3").write_bytes(b"legacy-pad")
            (padded / "opening.mp3.src").write_text("{}\n", encoding="utf-8")
            (out / "audio" / "en.wav").write_bytes(b"pcm-join")
            (out / "audio" / "en.mp3").write_bytes(b"legacy-join")
            (out / "audio" / "en.mp3.stamp").write_text("old\n", encoding="utf-8")

            build.sweep_intermediates(out, videos=True)

            self.assertTrue((padded / "opening.wav").is_file())
            self.assertTrue((out / "audio" / "en.wav").is_file())
            self.assertTrue(speech.is_file())
            self.assertFalse((padded / "opening.mp3").exists())
            self.assertFalse((padded / "opening.mp3.src").exists())
            self.assertFalse((out / "audio" / "en.mp3").exists())
            self.assertFalse((out / "audio" / "en.mp3.stamp").exists())

    def test_keep_intermediates_skips_the_whole_sweep(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            padded = out / "audio" / "padded" / "en"
            padded.mkdir(parents=True)
            leftover = padded / "opening.wav"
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
                    padded = lesson_out / "audio" / "padded" / "en" / "opening.wav"
                    self.assertTrue(padded.is_file())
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

    def test_junk_stamped_clip_and_concat_rebuild(self) -> None:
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
                    cell = lesson_out / "cells" / f"{lesson['id']}_en.mp4"
                    clip_stamp = clip.parent / "01_opening.mp4.stamp"
                    cell_stamp = cell.parent / f"{cell.name}.stamp"
                    self.assertTrue(ff.video_ok(clip))
                    self.assertTrue(ff.video_ok(cell))
                    first_calls = encode_calls["n"]
                    clip_key = clip_stamp.read_text(encoding="utf-8")

                    clip.write_bytes(b"not-a-movie-" + b"x" * 256)
                    self.assertGreaterEqual(clip.stat().st_size, 256)
                    self.assertEqual(clip_stamp.read_text(encoding="utf-8"), clip_key)
                    with redirect_stdout(StringIO()) as junk_clip_log:
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    self.assertGreater(encode_calls["n"], first_calls)
                    self.assertNotIn("clip: reuse", junk_clip_log.getvalue())
                    self.assertTrue(ff.video_ok(clip))
                    self.assertNotEqual(clip.read_bytes()[:12], b"not-a-movie-")

                    after_clip_calls = encode_calls["n"]
                    cell_key = cell_stamp.read_text(encoding="utf-8")
                    cell.write_bytes(b"not-a-movie-" + b"x" * 256)
                    self.assertGreaterEqual(cell.stat().st_size, 256)
                    self.assertEqual(cell_stamp.read_text(encoding="utf-8"), cell_key)
                    with redirect_stdout(StringIO()) as junk_cell_log:
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    self.assertEqual(encode_calls["n"], after_clip_calls)
                    self.assertIn("clip: reuse", junk_cell_log.getvalue())
                    self.assertNotIn("concat: reuse", junk_cell_log.getvalue())
                    self.assertTrue(ff.video_ok(cell))
                    self.assertNotEqual(cell.read_bytes()[:12], b"not-a-movie-")
            finally:
                _release_build_logs(previous)

    def test_reuse_probes_video_only_when_stamp_hits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.mp4"
            _write_movie(path)
            write_mark(path, "clip-key")
            with patch.object(build, "video_ok", wraps=build.video_ok) as probe:
                self.assertFalse(build._reuse_video(path, "other-key"))
                probe.assert_not_called()
                self.assertTrue(build._reuse_video(path, "clip-key"))
                probe.assert_called_once_with(path)


class PackReuseRequiresReadableVideo(unittest.TestCase):
    def test_placeholder_pack_bytes_are_not_reused_and_real_video_is(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "cell.mp4"
            dest = root / "pack" / "cell.mp4"
            _write_movie(src)
            copied = pack.speed_copy(src, dest, 1.0)
            self.assertEqual(copied, dest)
            self.assertTrue(ff.video_ok(dest))
            self.assertTrue(stamp_ok(dest, digest_obj({
                "src": file_fingerprint(src), "speed": 1.0,
            })))
            first_bytes = dest.read_bytes()

            dest.write_bytes(b"kept-reuse-bytes")
            self.assertTrue(stamp_ok(dest, digest_obj({
                "src": file_fingerprint(src), "speed": 1.0,
            })))
            rebuilt = pack.speed_copy(src, dest, 1.0)
            self.assertEqual(rebuilt, dest)
            self.assertNotEqual(dest.read_bytes(), b"kept-reuse-bytes")
            self.assertTrue(ff.video_ok(dest))
            self.assertEqual(dest.read_bytes(), src.read_bytes())
            self.assertFalse(dest.with_suffix(".tmp.mp4").exists())
            rebuilt_mtime = dest.stat().st_mtime_ns
            rebuilt_bytes = dest.read_bytes()

            reused = pack.speed_copy(src, dest, 1.0)
            self.assertEqual(reused, dest)
            self.assertEqual(dest.read_bytes(), rebuilt_bytes)
            self.assertEqual(dest.read_bytes(), first_bytes)
            self.assertEqual(dest.stat().st_mtime_ns, rebuilt_mtime)
            self.assertFalse(dest.with_suffix(".tmp.mp4").exists())


def _touch_mtime(path: Path, mtime_ns: int) -> None:
    os.utime(path, ns=(mtime_ns, mtime_ns))


def _rewrite_same_size_restore_mtime(path: Path) -> None:
    stamped = path.stat().st_mtime_ns
    payload = bytearray(path.read_bytes())
    payload[-1] ^= 0xFF
    path.write_bytes(bytes(payload))
    os.utime(path, ns=(stamped, stamped))


def _rewrite_mp3_same_size_new_tone(path: Path, freq: int = 880) -> None:
    """Replace MP3 bytes with a different tone, padded or trimmed to the old size."""
    original_size = path.stat().st_size
    stamped = path.stat().st_mtime_ns
    replacement = path.with_name(path.stem + "-rewrite.mp3")
    ff.check_call([
        "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration=0.8",
        "-c:a", "libmp3lame", str(replacement),
    ])
    payload = replacement.read_bytes()
    replacement.unlink()
    if len(payload) < original_size:
        payload = payload + (b"\0" * (original_size - len(payload)))
    elif len(payload) > original_size:
        payload = payload[:original_size]
    path.write_bytes(payload)
    os.utime(path, ns=(stamped, stamped))


class ContentAddressedRebuildTests(unittest.TestCase):
    def test_same_bytes_new_mtime_reuses_slide_pad_concat_and_clip_caches(self) -> None:
        lesson = _tiny_lesson()
        lesson["id"] = "REBUILD-MTIME"
        pad_encodes = {"n": 0}
        concat_copies = {"n": 0}
        clip_encodes = {"n": 0}
        real_check = build.check_call
        real_encode = build.make_beat_clip

        def counting_check(args, timeout=180):
            text = [str(item) for item in args]
            if any(item.startswith("apad=") for item in text):
                pad_encodes["n"] += 1
            if "copy" in text and any(item.endswith(".tmp.wav") for item in text):
                concat_copies["n"] += 1
            return real_check(args, timeout)

        def counting_encode(*args, **kwargs):
            clip_encodes["n"] += 1
            return real_encode(*args, **kwargs)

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
            env = {"VF_CLIP_JOBS": "1", "VF_BEAT_FADE": "0", "VF_PAD_CAP": ""}
            previous = sys.stdout, sys.stderr
            try:
                with patch.dict(os.environ, env), patch.object(
                    build, "check_call", counting_check,
                ), patch.object(build, "make_beat_clip", counting_encode):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    lesson_out = out_root / "lessons" / lesson["id"]
                    slide_dir = lesson_out / "slides" / "en"
                    padded = lesson_out / "audio" / "padded" / "en" / "opening.wav"
                    joined = lesson_out / "audio" / "en.wav"
                    clip = lesson_out / "clips" / "en" / "01_opening.mp4"
                    slides = sorted(slide_dir.glob("*.png"))
                    self.assertTrue(slides)
                    self.assertTrue(padded.is_file())
                    self.assertTrue(joined.is_file())
                    self.assertTrue(clip.is_file())
                    first_pad = pad_encodes["n"]
                    first_concat = concat_copies["n"]
                    first_clips = clip_encodes["n"]
                    slide_bytes = {path.name: path.read_bytes() for path in slides}
                    padded_bytes = padded.read_bytes()
                    joined_bytes = joined.read_bytes()
                    clip_bytes = clip.read_bytes()
                    touched = 1_710_000_000_123_456_789
                    for path in [*slides, audio, padded, joined, clip]:
                        _touch_mtime(path, touched)
                    with redirect_stdout(StringIO()) as log:
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    text = log.getvalue()
                    self.assertIn("slides: reuse", text)
                    self.assertIn("concat-audio: reuse", text)
                    self.assertIn("clip: reuse", text)
                    self.assertEqual(pad_encodes["n"], first_pad)
                    self.assertEqual(concat_copies["n"], first_concat)
                    self.assertEqual(clip_encodes["n"], first_clips)
                    self.assertEqual({path.name: path.read_bytes() for path in slides}, slide_bytes)
                    self.assertEqual(padded.read_bytes(), padded_bytes)
                    self.assertEqual(joined.read_bytes(), joined_bytes)
                    self.assertEqual(clip.read_bytes(), clip_bytes)
            finally:
                _release_build_logs(previous)

    def test_same_size_rewrite_with_restored_mtime_misses_pad_concat_and_clip_caches(self) -> None:
        lesson = _tiny_lesson()
        lesson["id"] = "REBUILD-REWRITE"
        pad_encodes = {"n": 0}
        concat_copies = {"n": 0}
        clip_encodes = {"n": 0}
        real_check = build.check_call
        real_encode = build.make_beat_clip

        def counting_check(args, timeout=180):
            text = [str(item) for item in args]
            if any(item.startswith("apad=") for item in text):
                pad_encodes["n"] += 1
            if "copy" in text and any(item.endswith(".tmp.wav") for item in text):
                concat_copies["n"] += 1
            return real_check(args, timeout)

        def counting_encode(*args, **kwargs):
            clip_encodes["n"] += 1
            return real_encode(*args, **kwargs)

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
            env = {"VF_CLIP_JOBS": "1", "VF_BEAT_FADE": "0", "VF_PAD_CAP": ""}
            previous = sys.stdout, sys.stderr
            try:
                with patch.dict(os.environ, env), patch.object(
                    build, "check_call", counting_check,
                ), patch.object(build, "make_beat_clip", counting_encode):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    lesson_out = out_root / "lessons" / lesson["id"]
                    padded = lesson_out / "audio" / "padded" / "en" / "opening.wav"
                    joined = lesson_out / "audio" / "en.wav"
                    clip = lesson_out / "clips" / "en" / "01_opening.mp4"
                    first_pad = pad_encodes["n"]
                    first_concat = concat_copies["n"]
                    first_clips = clip_encodes["n"]
                    first_fingerprint = file_fingerprint(audio)
                    original_size = audio.stat().st_size
                    stamped = audio.stat().st_mtime_ns
                    _rewrite_mp3_same_size_new_tone(audio)
                    self.assertEqual(audio.stat().st_size, original_size)
                    self.assertEqual(audio.stat().st_mtime_ns, stamped)
                    self.assertNotEqual(file_fingerprint(audio), first_fingerprint)
                    self.assertTrue(ff.audio_ok(audio))
                    with redirect_stdout(StringIO()) as log:
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    text = log.getvalue()
                    self.assertGreater(pad_encodes["n"], first_pad)
                    self.assertGreater(concat_copies["n"], first_concat)
                    self.assertGreater(clip_encodes["n"], first_clips)
                    self.assertNotIn("clip: reuse", text)
                    self.assertTrue(ff.audio_ok(padded))
                    self.assertTrue(ff.audio_ok(joined))
                    self.assertTrue(ff.video_ok(clip))
            finally:
                _release_build_logs(previous)

    def test_same_size_padded_wav_rewrite_with_restored_mtime_rebuilds_concat_and_clip(self) -> None:
        lesson = _tiny_lesson()
        lesson["id"] = "REBUILD-WAV"
        concat_copies = {"n": 0}
        clip_encodes = {"n": 0}
        real_check = build.check_call
        real_encode = build.make_beat_clip

        def counting_check(args, timeout=180):
            text = [str(item) for item in args]
            if "copy" in text and any(item.endswith(".tmp.wav") for item in text):
                concat_copies["n"] += 1
            return real_check(args, timeout)

        def counting_encode(*args, **kwargs):
            clip_encodes["n"] += 1
            return real_encode(*args, **kwargs)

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
            env = {"VF_CLIP_JOBS": "1", "VF_BEAT_FADE": "0", "VF_PAD_CAP": ""}
            previous = sys.stdout, sys.stderr
            try:
                with patch.dict(os.environ, env), patch.object(
                    build, "check_call", counting_check,
                ), patch.object(build, "make_beat_clip", counting_encode):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    lesson_out = out_root / "lessons" / lesson["id"]
                    padded = lesson_out / "audio" / "padded" / "en" / "opening.wav"
                    clip = lesson_out / "clips" / "en" / "01_opening.mp4"
                    first_concat = concat_copies["n"]
                    first_clips = clip_encodes["n"]
                    before = file_fingerprint(padded)
                    _rewrite_same_size_restore_mtime(padded)
                    self.assertEqual(file_fingerprint(padded)["size"], before["size"])
                    self.assertNotEqual(file_fingerprint(padded)["sha256"], before["sha256"])
                    with redirect_stdout(StringIO()) as log:
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    # Source MP3 bytes did not change, so pad reuse keeps the
                    # rewritten WAV. Concat and clip keys hash those WAV bytes.
                    self.assertGreater(concat_copies["n"], first_concat)
                    self.assertGreater(clip_encodes["n"], first_clips)
                    self.assertNotIn("clip: reuse", log.getvalue())
                    self.assertTrue(ff.video_ok(clip))
            finally:
                _release_build_logs(previous)


if __name__ == "__main__":
    unittest.main()
