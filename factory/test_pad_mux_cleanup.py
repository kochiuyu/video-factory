"""Padded-audio fingerprints and ffmpeg scratch-file cleanup."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import build
import pack
from anim.runner import _mux
from cache import file_fingerprint
from ff import check_call, video_ok
from mux import concat_clips, make_beat_clip, make_silent_master, mux_cell, stamp_caption
from preview import _stamp_caption_frame


def _set_mtime_ns(path: Path, mtime_ns: int) -> None:
    os.utime(path, ns=(mtime_ns, mtime_ns))


def _assert_content_fingerprint(test: unittest.TestCase, path: Path) -> None:
    """Clip and pad keys hash file bytes, not mtime."""
    fingerprint = file_fingerprint(path)
    test.assertEqual(fingerprint["path"], path.name)
    test.assertEqual(fingerprint["size"], path.stat().st_size)
    test.assertEqual(len(fingerprint["sha256"]), 64)
    test.assertNotIn("mtime_ns", fingerprint)
    test.assertNotIn("mtime", fingerprint)


class PadAudioFingerprintTests(unittest.TestCase):
    def test_reuses_cached_pad_when_source_bytes_match(self) -> None:
        calls = {"n": 0}

        def encode(args, timeout=180):
            calls["n"] += 1
            Path(args[-1]).write_bytes(b"padded-audio-body")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "beat.mp3"
            dest = root / "padded" / "beat.wav"
            src.write_bytes(b"source-mp3-v1")
            _set_mtime_ns(src, 1_700_000_000_000_000_000)
            with (
                patch("build.audio_ok", return_value=True),
                patch("build.probe_duration", return_value=2.0),
                patch("build.check_call", side_effect=encode),
            ):
                first = build.pad_audio(src, 2.0, dest)
                _assert_content_fingerprint(self, src)
                _assert_content_fingerprint(self, first)
                cached = first.read_bytes()
                mark = dest.with_name(dest.name + ".src").read_text(encoding="utf-8")
                self.assertIn('"sha256"', mark)
                self.assertNotIn("mtime_ns", mark)
                second = build.pad_audio(src, 2.0, dest)
            self.assertEqual(calls["n"], 1)
            self.assertEqual(second, dest)
            self.assertEqual(dest.read_bytes(), cached)
            _assert_content_fingerprint(self, dest)
            self.assertFalse(dest.with_name(f"{dest.stem}.{os.getpid()}.tmp.wav").exists())

    def test_reuses_cached_pad_when_source_mtime_moves_backward_or_forward(self) -> None:
        calls = {"n": 0}

        def encode(args, timeout=180):
            calls["n"] += 1
            Path(args[-1]).write_bytes(f"pad-{calls['n']}".encode())

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "beat.mp3"
            dest = root / "padded" / "beat.wav"
            src.write_bytes(b"source-mp3-v1")
            start = 1_700_000_000_000_000_000
            _set_mtime_ns(src, start)
            with (
                patch("build.audio_ok", return_value=True),
                patch("build.probe_duration", return_value=2.0),
                patch("build.check_call", side_effect=encode),
            ):
                build.pad_audio(src, 2.0, dest)
                cached = dest.read_bytes()
                _set_mtime_ns(src, start - 1_000_000_000)
                build.pad_audio(src, 2.0, dest)
                self.assertEqual(dest.read_bytes(), cached)
                _set_mtime_ns(src, start + 5_000_000_000)
                build.pad_audio(src, 2.0, dest)
            self.assertEqual(calls["n"], 1)
            self.assertEqual(dest.read_bytes(), cached)
            _assert_content_fingerprint(self, dest)

    def test_repads_when_size_changes_and_mtime_stays(self) -> None:
        calls = {"n": 0}

        def encode(args, timeout=180):
            calls["n"] += 1
            Path(args[-1]).write_bytes(f"pad-{calls['n']}-bytes".encode())

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "beat.mp3"
            dest = root / "padded" / "beat.wav"
            src.write_bytes(b"source-mp3-v1")
            _set_mtime_ns(src, 1_700_000_100_000_000_000)
            with (
                patch("build.audio_ok", return_value=True),
                patch("build.probe_duration", return_value=2.0),
                patch("build.check_call", side_effect=encode),
            ):
                build.pad_audio(src, 2.0, dest)
                stamped = src.stat().st_mtime_ns
                src.write_bytes(b"source-mp3-v1-replaced")
                _set_mtime_ns(src, stamped)
                self.assertEqual(src.stat().st_mtime_ns, stamped)
                self.assertNotEqual(src.stat().st_size, len(b"source-mp3-v1"))
                build.pad_audio(src, 2.0, dest)
            self.assertEqual(calls["n"], 2)
            self.assertEqual(dest.read_bytes(), b"pad-2-bytes")
            _assert_content_fingerprint(self, dest)

    def test_repads_when_same_size_bytes_change_and_mtime_is_restored(self) -> None:
        calls = {"n": 0}

        def encode(args, timeout=180):
            calls["n"] += 1
            Path(args[-1]).write_bytes(f"pad-{calls['n']}-bytes".encode())

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "beat.mp3"
            dest = root / "padded" / "beat.wav"
            src.write_bytes(b"source-mp3-v1")
            _set_mtime_ns(src, 1_700_000_200_000_000_000)
            stamped = src.stat().st_mtime_ns
            with (
                patch("build.audio_ok", return_value=True),
                patch("build.probe_duration", return_value=2.0),
                patch("build.check_call", side_effect=encode),
            ):
                build.pad_audio(src, 2.0, dest)
                src.write_bytes(b"source-mp3-v2")
                _set_mtime_ns(src, stamped)
                self.assertEqual(src.stat().st_size, len(b"source-mp3-v1"))
                self.assertEqual(src.stat().st_mtime_ns, stamped)
                build.pad_audio(src, 2.0, dest)
            self.assertEqual(calls["n"], 2)
            self.assertEqual(dest.read_bytes(), b"pad-2-bytes")
            _assert_content_fingerprint(self, dest)

    def test_tmp_wav_is_removed_when_ffmpeg_fails(self) -> None:
        def fail(args, timeout=180):
            Path(args[-1]).write_bytes(b"partial-wav")
            raise RuntimeError("ffmpeg failed")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "beat.mp3"
            dest = root / "padded" / "beat.wav"
            src.write_bytes(b"source-mp3-v1")
            scratch = dest.with_name(f"{dest.stem}.{os.getpid()}.tmp.wav")
            with patch("build.check_call", side_effect=fail):
                with self.assertRaises(RuntimeError) as caught:
                    build.pad_audio(src, 1.5, dest)
            self.assertIn("ffmpeg failed", str(caught.exception))
            self.assertFalse(scratch.exists())
            self.assertFalse(dest.exists())
            self.assertEqual(list(dest.parent.glob("*.tmp.wav")), [])


class StampCaptionCleanupTests(unittest.TestCase):
    def _slide(self, root: Path) -> Path:
        path = root / "slide.png"
        image = Image.new("RGB", (640, 360), (247, 244, 238))
        try:
            image.save(path)
        finally:
            image.close()
        return path

    def test_bar_png_removed_on_success_and_ffmpeg_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slide = self._slide(root)
            dest = root / "caption.png"
            bar = dest.with_name(dest.stem + "_bar.png")
            stamp_caption(slide, "Mean", dest, 640, 360)
            self.assertTrue(dest.is_file())
            self.assertTrue(dest.with_name(dest.name + ".stamp").is_file())
            self.assertFalse(bar.exists())
            with Image.open(dest) as stamped:
                self.assertEqual(stamped.size, (640, 360))

            def fail_composite(self, other):
                raise RuntimeError("ffmpeg failed")

            with patch.object(Image.Image, "alpha_composite", fail_composite):
                with self.assertRaises(RuntimeError) as caught:
                    stamp_caption(slide, "Mean again", root / "caption-fail.png", 640, 360)
            self.assertIn("ffmpeg failed", str(caught.exception))
            failed_bar = root / "caption-fail_bar.png"
            self.assertFalse(failed_bar.exists())
            self.assertFalse((root / "caption-fail.png").exists())

    def test_junk_caption_destination_is_restamped_and_intact_reuse_keeps_mtime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slide = self._slide(root)
            dest = root / "caption.png"
            stamp_caption(slide, "Mean", dest, 640, 360)
            with Image.open(dest) as stamped:
                stamped.load()
                self.assertEqual(stamped.size, (640, 360))
            frozen = 1_700_000_000
            os.utime(dest, (frozen, frozen))
            reused = stamp_caption(slide, "Mean", dest, 640, 360)
            self.assertEqual(reused, dest)
            self.assertEqual(int(dest.stat().st_mtime), frozen)
            with Image.open(dest) as stamped:
                stamped.load()
                self.assertEqual(stamped.size, (640, 360))

            stamp_path = dest.with_name(dest.name + ".stamp")
            stamp_before = stamp_path.read_text(encoding="utf-8")
            dest.write_bytes(b"not-a-png")
            self.assertTrue(stamp_path.is_file())
            self.assertEqual(stamp_path.read_text(encoding="utf-8"), stamp_before)
            rewritten = stamp_caption(slide, "Mean", dest, 640, 360)
            self.assertEqual(rewritten, dest)
            self.assertEqual(stamp_path.read_text(encoding="utf-8"), stamp_before)
            self.assertNotEqual(dest.read_bytes()[:9], b"not-a-png")
            with Image.open(dest) as stamped:
                stamped.load()
                self.assertEqual(stamped.format, "PNG")
                self.assertEqual(stamped.size, (640, 360))


def _fail_ffmpeg(args, timeout=180):
    Path(args[-1]).write_bytes(b"partial-mp4")
    raise RuntimeError("ffmpeg failed")


def _ok_ffmpeg(args, timeout=180):
    Path(args[-1]).write_bytes(b"joined-mp4")


class MuxTempCleanupTests(unittest.TestCase):
    def test_concat_clears_list_and_tmp_on_ffmpeg_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "a.mp4"
            second = root / "b.mp4"
            first.write_bytes(b"clip-a")
            second.write_bytes(b"clip-b")
            dest = root / "cell.mp4"
            with patch("mux.check_call", side_effect=_fail_ffmpeg):
                with self.assertRaises(RuntimeError):
                    concat_clips([first, second], dest)
            self.assertFalse(dest.with_suffix(".concat.txt").exists())
            self.assertFalse(dest.with_suffix(".tmp.mp4").exists())
            self.assertFalse(dest.exists())
            self.assertTrue(first.is_file())
            self.assertTrue(second.is_file())

    def test_concat_clears_list_after_success_and_single_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "a.mp4"
            second = root / "b.mp4"
            first.write_bytes(b"clip-a-bytes")
            second.write_bytes(b"clip-b-bytes")
            dest = root / "cell.mp4"
            with patch("mux.check_call", side_effect=_ok_ffmpeg):
                written = concat_clips([first, second], dest)
            self.assertEqual(written.read_bytes(), b"joined-mp4")
            self.assertFalse(dest.with_suffix(".concat.txt").exists())
            self.assertFalse(dest.with_suffix(".tmp.mp4").exists())

            single = root / "single.mp4"
            copied = concat_clips([first], single)
            self.assertEqual(copied.read_bytes(), first.read_bytes())
            self.assertFalse(single.with_suffix(".tmp.mp4").exists())
            self.assertFalse(single.with_suffix(".concat.txt").exists())

    def test_silent_master_and_beat_clip_clear_temps_on_ffmpeg_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slide = root / "slide.png"
            audio = root / "beat.mp3"
            slide.write_bytes(b"png")
            audio.write_bytes(b"mp3")
            silent = root / "silent.mp4"
            beat = root / "beat.mp4"
            with patch("mux.check_call", side_effect=_fail_ffmpeg):
                with self.assertRaises(RuntimeError):
                    make_silent_master([slide], [1.0], silent, progress_bar=False)
                with self.assertRaises(RuntimeError):
                    make_beat_clip([slide], [1.0], audio, beat, progress_bar=False)
                with self.assertRaises(RuntimeError):
                    mux_cell(silent, audio, root / "none.srt", root / "cell.mp4", "", cues=[])
            for path in (silent, beat, root / "cell.mp4"):
                self.assertFalse(path.with_suffix(".concat.txt").exists(), path.name)
                self.assertFalse(path.with_suffix(".tmp.mp4").exists(), path.name)
                self.assertFalse(path.exists(), path.name)


class ConcatAudioCleanupTests(unittest.TestCase):
    def test_concat_audio_clears_list_and_tmp_on_ffmpeg_failure(self) -> None:
        def fail(args, timeout=180):
            Path(args[-1]).write_bytes(b"partial-wav")
            raise RuntimeError("ffmpeg failed")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "a.wav"
            second = root / "b.wav"
            first.write_bytes(b"part-a")
            second.write_bytes(b"part-b")
            dest = root / "joined.wav"
            dest.write_bytes(b"previous-joined-audio")
            with patch("build.check_call", side_effect=fail):
                with self.assertRaises(RuntimeError) as caught:
                    build.concat_audio([first, second], dest)
            self.assertIn("ffmpeg failed", str(caught.exception))
            self.assertFalse(dest.with_suffix(".concat.txt").exists())
            self.assertFalse(dest.with_suffix(".tmp.wav").exists())
            self.assertEqual(dest.read_bytes(), b"previous-joined-audio")
            self.assertTrue(first.is_file())
            self.assertTrue(second.is_file())

    def test_concat_audio_clears_list_after_success(self) -> None:
        def encode(args, timeout=180):
            Path(args[-1]).write_bytes(b"joined-wav")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "a.wav"
            second = root / "b.wav"
            first.write_bytes(b"part-a")
            second.write_bytes(b"part-b")
            dest = root / "joined.wav"
            with patch("build.check_call", side_effect=encode):
                written = build.concat_audio([first, second], dest)
            self.assertEqual(written.read_bytes(), b"joined-wav")
            self.assertFalse(dest.with_suffix(".concat.txt").exists())
            self.assertFalse(dest.with_suffix(".tmp.wav").exists())


class SpeedCopyCleanupTests(unittest.TestCase):
    def test_speed_copy_clears_tmp_on_ffmpeg_failure(self) -> None:
        def fail(args, timeout=180):
            Path(args[-1]).write_bytes(b"partial-mp4")
            raise RuntimeError("ffmpeg failed")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "cell.mp4"
            dest = root / "cell-fast.mp4"
            src.write_bytes(b"source-mp4")
            dest.write_bytes(b"previous-speed-copy")
            with patch("pack.check_call", side_effect=fail):
                with self.assertRaises(RuntimeError) as caught:
                    pack.speed_copy(src, dest, 1.25)
            self.assertIn("ffmpeg failed", str(caught.exception))
            self.assertFalse(dest.with_suffix(".tmp.mp4").exists())
            self.assertEqual(dest.read_bytes(), b"previous-speed-copy")
            self.assertTrue(src.is_file())

    def test_speed_one_copies_then_reuses_stamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "cell.mp4"
            dest = root / "pack" / "cell.mp4"
            check_call([
                "-y", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.4",
                "-pix_fmt", "yuv420p", str(src),
            ])
            copied = pack.speed_copy(src, dest, 1.0)
            self.assertEqual(copied, dest)
            self.assertEqual(dest.read_bytes(), src.read_bytes())
            self.assertTrue(dest.with_name(dest.name + ".stamp").is_file())
            self.assertFalse(dest.with_suffix(".tmp.mp4").exists())
            first_bytes = dest.read_bytes()
            dest.write_bytes(b"kept-reuse-bytes")
            rebuilt = pack.speed_copy(src, dest, 1.0)
            self.assertEqual(rebuilt, dest)
            self.assertNotEqual(dest.read_bytes(), b"kept-reuse-bytes")
            self.assertTrue(video_ok(dest))
            self.assertEqual(dest.read_bytes(), src.read_bytes())
            self.assertFalse(dest.with_suffix(".tmp.mp4").exists())
            reused = pack.speed_copy(src, dest, 1.0)
            self.assertEqual(reused, dest)
            self.assertEqual(dest.read_bytes(), first_bytes)
            self.assertFalse(dest.with_suffix(".tmp.mp4").exists())


class AnimMuxCleanupTests(unittest.TestCase):
    def test_mux_clears_tmp_on_ffmpeg_failure(self) -> None:
        def fail(args, timeout=180):
            Path(args[-1]).write_bytes(b"partial-mp4")
            raise RuntimeError("ffmpeg failed")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "silent.mp4"
            audio = root / "beat.mp3"
            dest = root / "clip.mp4"
            video.write_bytes(b"silent-mp4")
            audio.write_bytes(b"beat-mp3")
            dest.write_bytes(b"previous-clip")
            with patch("ff.check_call", side_effect=fail):
                with self.assertRaises(RuntimeError) as caught:
                    _mux(video, audio, ["Mean"], [1.0], dest, (640, 360), 15, 1.0, False)
            self.assertIn("ffmpeg failed", str(caught.exception))
            self.assertFalse(dest.with_suffix(".tmp.mp4").exists())
            self.assertEqual(dest.read_bytes(), b"previous-clip")
            self.assertFalse((root / f".cap-{dest.stem}").exists())


class PreviewStampCleanupTests(unittest.TestCase):
    def _slide(self, root: Path) -> Path:
        path = root / "slide.png"
        image = Image.new("RGB", (640, 360), (247, 244, 238))
        try:
            image.save(path)
        finally:
            image.close()
        return path

    def test_bar_path_removed_on_success_and_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slide = self._slide(root)
            dest = root / "caption.png"
            bar = root / "caption-bar.png"
            written, err = _stamp_caption_frame(slide, "Mean", bar, dest, 640, 360)
            self.assertIsNone(err)
            self.assertEqual(written, dest)
            self.assertTrue(dest.is_file())
            self.assertFalse(bar.exists())
            with Image.open(dest) as stamped:
                self.assertEqual(stamped.size, (640, 360))

            fail_dest = root / "caption-fail.png"
            fail_bar = root / "caption-fail-bar.png"

            def fail_paste(self, other, box=None, mask=None):
                raise RuntimeError("stamp failed")

            with patch.object(Image.Image, "paste", fail_paste):
                failed, fail_err = _stamp_caption_frame(
                    slide, "Mean again", fail_bar, fail_dest, 640, 360
                )
            self.assertEqual(failed, fail_dest)
            self.assertIsNotNone(fail_err)
            self.assertIn("stamp failed", fail_err or "")
            self.assertFalse(fail_bar.exists())
            self.assertFalse(fail_dest.exists())


if __name__ == "__main__":
    unittest.main()
