"""Build-manifest emission and content-addressed clip/caption/join/pad keys."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import yaml
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build
import ff
from cache import file_fingerprint, stamp_ok
from factory.manifest import (
    SCHEMA_VERSION,
    canonical_dumps,
    diff_lesson_manifests,
    load_json,
)
from mux import caption_stamp_key, concat_clips_key, stamp_caption


def _set_mtime_ns(path: Path, mtime_ns: int) -> None:
    os.utime(path, ns=(mtime_ns, mtime_ns))


def _touch_mtime(path: Path, mtime_ns: int = 1_710_000_000_000_000_000) -> None:
    before = path.stat().st_mtime_ns
    _set_mtime_ns(path, mtime_ns)
    if path.stat().st_mtime_ns == before:
        _set_mtime_ns(path, mtime_ns + 5_000_000_000)
    if path.stat().st_mtime_ns == before:
        raise AssertionError(f"mtime did not change for {path}")


def _rewrite_same_size_restore_mtime(path: Path) -> None:
    payload = bytearray(path.read_bytes())
    if not payload:
        raise AssertionError(f"{path} is empty")
    payload[-1] ^= 0xFF
    stamped = path.stat().st_mtime_ns
    path.write_bytes(bytes(payload))
    _set_mtime_ns(path, stamped)


def _write_png(path: Path, color: tuple[int, int, int] = (247, 244, 238)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (640, 360), color)
    try:
        image.save(path)
    finally:
        image.close()
    return path


def _release_build_logs(previous: tuple) -> None:
    stdout, stderr = previous
    for stream in (sys.stdout, sys.stderr):
        if stream is stdout or stream is stderr:
            continue
        for handle in getattr(stream, "streams", [])[1:]:
            handle.close()
    sys.stdout, sys.stderr = stdout, stderr
    build._detach_log()


def _tiny_lesson(lesson_id: str = "MANIFEST-BUILD") -> dict:
    return {
        "id": lesson_id,
        "title_en": "Manifest",
        "title_zh": "清单",
        "title_zh_hk": "清單",
        "duration_target_s": 2,
        "beats": [{
            "id": "opening",
            "visual": "title_card",
            "seconds": 2,
            "title_en": "Manifest",
            "title_zh": "清单",
            "title_zh_hk": "清單",
            "en": "Keep the manifest.",
            "zh": "留下清单。",
            "zh_hk": "留低清單。",
        }],
    }


def _assert_sha256_fingerprint(test: unittest.TestCase, path: Path) -> None:
    fingerprint = file_fingerprint(path)
    test.assertEqual(fingerprint["path"], path.name)
    test.assertEqual(fingerprint["size"], path.stat().st_size)
    test.assertEqual(len(fingerprint["sha256"]), 64)
    test.assertNotIn("mtime_ns", fingerprint)
    test.assertNotIn("mtime", fingerprint)


class ContentAddressedCacheKeyTests(unittest.TestCase):
    def test_join_key_matches_concat_clips_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "a.mp4"
            second = root / "b.mp4"
            first.write_bytes(b"clip-a-bytes")
            second.write_bytes(b"clip-b-bytes")
            clips = [first, second]
            self.assertEqual(build.join_key(clips), concat_clips_key(clips))
            self.assertEqual(build.join_key(clips), build.join_key([first, second]))
            self.assertNotEqual(build.join_key(clips), build.join_key([second, first]))

    def test_mtime_touch_does_not_change_clip_join_pad_or_caption_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            still = _write_png(root / "still.png")
            audio = root / "opening.wav"
            audio.write_bytes(b"padded-wav-bytes-for-clip-key")
            pad_src = root / "opening.mp3"
            pad_src.write_bytes(b"source-mp3-bytes")
            pad_dest = root / "padded" / "opening.wav"
            pad_dest.parent.mkdir()
            pad_dest.write_bytes(b"padded-wav-placeholder")
            clip_a = root / "01_opening.mp4"
            clip_b = root / "02_close.mp4"
            clip_a.write_bytes(b"clip-mp4-aaaa")
            clip_b.write_bytes(b"clip-mp4-bbbb")
            caption = root / "caption.png"
            holds = [1.0]

            clip_before = build._clip_key([still], holds, audio, True, "on")
            join_before = build.join_key([clip_a, clip_b])
            concat_before = concat_clips_key([clip_a, clip_b])
            caption_before = caption_stamp_key(still, "Mean", 640, 360)
            build._write_pad_source_mark(pad_src, pad_dest, 2.0)
            self.assertTrue(build._pad_source_matches(pad_src, pad_dest, 2.0))
            stamp_caption(still, "Mean", caption, 640, 360)
            stamp_path = caption.with_name(caption.name + ".stamp")
            self.assertEqual(stamp_path.read_text(encoding="utf-8").strip(), caption_before)
            caption_mtime = caption.stat().st_mtime_ns

            for path in (still, pad_src, clip_a, clip_b, audio):
                _touch_mtime(path)
                _assert_sha256_fingerprint(self, path)

            self.assertEqual(build._clip_key([still], holds, audio, True, "on"), clip_before)
            self.assertEqual(build.join_key([clip_a, clip_b]), join_before)
            self.assertEqual(concat_clips_key([clip_a, clip_b]), concat_before)
            self.assertEqual(build.join_key([clip_a, clip_b]), concat_clips_key([clip_a, clip_b]))
            self.assertTrue(build._pad_source_matches(pad_src, pad_dest, 2.0))
            self.assertEqual(caption_stamp_key(still, "Mean", 640, 360), caption_before)
            reused = stamp_caption(still, "Mean", caption, 640, 360)
            self.assertEqual(reused, caption)
            self.assertEqual(stamp_path.read_text(encoding="utf-8").strip(), caption_before)
            self.assertEqual(caption.stat().st_mtime_ns, caption_mtime)
            self.assertTrue(stamp_ok(caption, caption_before))

    def test_same_size_byte_change_invalidates_clip_join_pad_and_caption_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            still = root / "still.png"
            still.write_bytes(b"still-png-bytes-aaaa")
            audio = root / "opening.wav"
            audio.write_bytes(b"padded-wav-bytes-for-clip-key")
            pad_src = root / "opening.mp3"
            pad_src.write_bytes(b"source-mp3-bytes")
            pad_dest = root / "padded" / "opening.wav"
            pad_dest.parent.mkdir()
            pad_dest.write_bytes(b"padded-wav-placeholder")
            clip_a = root / "01_opening.mp4"
            clip_b = root / "02_close.mp4"
            clip_a.write_bytes(b"clip-mp4-aaaa")
            clip_b.write_bytes(b"clip-mp4-bbbb")
            holds = [1.0]

            clip_before = build._clip_key([still], holds, audio, True, "on")
            join_before = build.join_key([clip_a, clip_b])
            concat_before = concat_clips_key([clip_a, clip_b])
            caption_before = caption_stamp_key(still, "Mean", 640, 360)
            build._write_pad_source_mark(pad_src, pad_dest, 2.0)
            self.assertTrue(build._pad_source_matches(pad_src, pad_dest, 2.0))

            still_size = still.stat().st_size
            _rewrite_same_size_restore_mtime(still)
            self.assertEqual(still.stat().st_size, still_size)
            self.assertNotEqual(build._clip_key([still], holds, audio, True, "on"), clip_before)
            self.assertNotEqual(caption_stamp_key(still, "Mean", 640, 360), caption_before)

            audio_size = audio.stat().st_size
            clip_after_still = build._clip_key([still], holds, audio, True, "on")
            _rewrite_same_size_restore_mtime(audio)
            self.assertEqual(audio.stat().st_size, audio_size)
            self.assertNotEqual(build._clip_key([still], holds, audio, True, "on"), clip_after_still)

            pad_size = pad_src.stat().st_size
            _rewrite_same_size_restore_mtime(pad_src)
            self.assertEqual(pad_src.stat().st_size, pad_size)
            self.assertFalse(build._pad_source_matches(pad_src, pad_dest, 2.0))

            clip_size = clip_a.stat().st_size
            _rewrite_same_size_restore_mtime(clip_a)
            self.assertEqual(clip_a.stat().st_size, clip_size)
            self.assertNotEqual(build.join_key([clip_a, clip_b]), join_before)
            self.assertNotEqual(concat_clips_key([clip_a, clip_b]), concat_before)
            self.assertEqual(build.join_key([clip_a, clip_b]), concat_clips_key([clip_a, clip_b]))


class BuildManifestEmissionTests(unittest.TestCase):
    def test_synthetic_lesson_build_writes_deterministic_manifest(self) -> None:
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
            try:
                with patch.dict(os.environ, env):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    lesson_out = out_root / "lessons" / lesson["id"]
                    manifest_path = lesson_out / "build_manifest.json"
                    self.assertTrue(manifest_path.is_file(), manifest_path)
                    first_text = manifest_path.read_text(encoding="utf-8")
                    first = load_json(manifest_path)
                    self.assertEqual(first_text, canonical_dumps(first))
                    self.assertEqual(first["schema_version"], SCHEMA_VERSION)
                    self.assertEqual(first["kind"], "lesson")
                    self.assertEqual(first["lesson_id"], lesson["id"])
                    self.assertEqual(first["yaml"]["path"], source.name)
                    self.assertEqual(first["yaml"]["sha256"], file_fingerprint(source)["sha256"])
                    self.assertNotIn("mtime_ns", first["yaml"])
                    self.assertTrue(first["artifacts"])
                    kinds = {item["kind"] for item in first["artifacts"]}
                    self.assertIn("slide", kinds)
                    self.assertIn("clip", kinds)
                    self.assertIn("video", kinds)
                    for item in first["artifacts"]:
                        self.assertNotIn("\\", item["path"])
                        self.assertFalse(Path(item["path"]).is_absolute())
                        self.assertEqual(len(item["sha256"]), 64)
                    cell = lesson_out / "cells" / f"{lesson['id']}_en.mp4"
                    clip = lesson_out / "clips" / "en" / "01_opening.mp4"
                    self.assertTrue(cell.is_file())
                    self.assertTrue(clip.is_file())
                    cell_stamp = cell.with_name(cell.name + ".stamp").read_text(encoding="utf-8").strip()
                    self.assertEqual(cell_stamp, build.join_key([clip]))
                    self.assertEqual(cell_stamp, concat_clips_key([clip]))

                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    second_text = manifest_path.read_text(encoding="utf-8")
                    second = load_json(manifest_path)
                    self.assertEqual(first_text, second_text)
                    diff = diff_lesson_manifests(first, second)
                    self.assertTrue(diff["identical"])
                    self.assertEqual(diff["reasons"], [])
                    self.assertEqual(first["content_digest"], second["content_digest"])
            finally:
                _release_build_logs(previous)

    def test_slides_only_and_caption_preview_skip_manifest(self) -> None:
        lesson = _tiny_lesson("MANIFEST-PREVIEW")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_root = root / "out"
            previous = sys.stdout, sys.stderr
            try:
                with redirect_stdout(StringIO()):
                    build.build(
                        source, out_root, "en",
                        tts=False, slides_only=True, wanted_cells=["en"],
                        match_titles=True, write_pdfs=False,
                    )
                lesson_out = out_root / "lessons" / lesson["id"]
                self.assertTrue((lesson_out / "slides").is_dir())
                self.assertFalse((lesson_out / "build_manifest.json").exists())
                with redirect_stdout(StringIO()):
                    build.build(
                        source, out_root, "en",
                        tts=False, caption_preview=True, wanted_cells=["en"],
                        match_titles=True, write_pdfs=False,
                    )
                self.assertFalse((lesson_out / "build_manifest.json").exists())
            finally:
                _release_build_logs(previous)

    def test_write_lesson_build_manifest_is_atomic_and_loadable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson_dir = root / "lessons" / "MANIFEST-ATOMIC"
            yaml_path = root / "MANIFEST-ATOMIC.yaml"
            yaml_path.write_text("id: MANIFEST-ATOMIC\nbeats: []\n", encoding="utf-8")
            slide = lesson_dir / "slides" / "en" / "01_hook.png"
            slide.parent.mkdir(parents=True)
            slide.write_bytes(b"slide-bytes")
            dest = build.write_lesson_build_manifest(
                lesson_dir, yaml_path=yaml_path, lesson_id="MANIFEST-ATOMIC",
            )
            self.assertEqual(dest, lesson_dir / "build_manifest.json")
            payload = json.loads(dest.read_text(encoding="utf-8"))
            self.assertEqual(payload["lesson_id"], "MANIFEST-ATOMIC")
            leftovers = list(lesson_dir.glob("build_manifest.json.*.tmp"))
            self.assertEqual(leftovers, [])
            again = build.write_lesson_build_manifest(
                lesson_dir, yaml_path=yaml_path, lesson_id="MANIFEST-ATOMIC",
            )
            self.assertEqual(dest.read_text(encoding="utf-8"), again.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
