"""Incremental rebuilds: required voices, padded audio, and join stamps."""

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
import modules
from cache import stamp_ok
from langs import selected_cells
from mux import concat_clips, concat_clips_key


def _release_build_logs() -> None:
    build._detach_log()


def _write_tone(path: Path, seconds: float = 0.8, freq: int = 440) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ff.check_call([
        "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds:.3f}",
        "-c:a", "libmp3lame", str(path),
    ])


def _write_movie(dest: Path, seconds: float = 0.4) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    ff.check_call([
        "-y", "-f", "lavfi", "-i", f"color=c=black:s=64x64:d={seconds:.3f}",
        "-pix_fmt", "yuv420p", str(dest),
    ])


def _tri_lesson(*, clock: str | None = None, lesson_id: str = "INCR-TRI") -> dict:
    lesson = {
        "id": lesson_id,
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
    if clock:
        lesson["clock"] = clock
    return lesson


def _build_env() -> dict[str, str]:
    return {
        "VF_CLIP_JOBS": "1",
        "VF_BEAT_FADE": "0",
        "VF_PAD_CAP": "",
    }


class RequiredVoiceSelection(unittest.TestCase):
    def test_own_clock_cells_en_needs_only_english(self) -> None:
        lesson = _tri_lesson()
        cells = selected_cells(lesson, ["en"])
        self.assertEqual(build.narration_langs_for_cells(lesson, cells), ["en"])

    def test_shared_clock_cells_en_keeps_participating_tracks(self) -> None:
        lesson = _tri_lesson(clock="shared")
        cells = selected_cells(lesson, ["en"])
        self.assertEqual(
            build.narration_langs_for_cells(lesson, cells),
            ["en", "zh_cn", "zh_hk"],
        )

    def test_default_cells_keep_every_script_track(self) -> None:
        lesson = _tri_lesson()
        cells = selected_cells(lesson, None)
        self.assertEqual(
            build.narration_langs_for_cells(lesson, cells),
            ["en", "zh_cn", "zh_hk"],
        )


class StubTtsVoiceBuilds(unittest.TestCase):
    def _stub_synth(self, seen: list[list[str]]):
        def fake(lesson, audio_root, overwrite=False, langs=None):
            chosen = list(langs or [])
            seen.append(chosen)
            for lang in chosen:
                for beat in lesson["beats"]:
                    dest = Path(audio_root) / lang / f"{beat['id']}.mp3"
                    if overwrite or not dest.is_file():
                        _write_tone(dest)
            return {lang: [] for lang in chosen}

        return fake

    def _run_build(self, lesson: dict, wanted: list[str] | None, seen: list[list[str]]) -> Path:
        root = Path(self.tmp.name).resolve()
        source = root / f"{lesson['id']}.yaml"
        source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
        out_root = root / "out"
        with patch.dict(os.environ, _build_env()), patch.object(
            build, "synthesize_lesson", side_effect=self._stub_synth(seen),
        ), patch("tts.synthesize_lesson", side_effect=AssertionError("network TTS")):
            with redirect_stdout(StringIO()):
                build.build(
                    source, out_root, "en",
                    tts=True, wanted_cells=wanted, match_titles=True,
                    progress_bar=False, write_pdfs=False,
                )
        return out_root / "lessons" / lesson["id"]

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        _release_build_logs()
        self.tmp.cleanup()

    def test_cells_en_own_clock_synthesizes_only_english(self) -> None:
        seen: list[list[str]] = []
        lesson_out = self._run_build(_tri_lesson(), ["en"], seen)
        self.assertEqual(seen, [["en"]])
        self.assertTrue((lesson_out / "audio" / "en" / "opening.mp3").is_file())
        self.assertFalse((lesson_out / "audio" / "zh_cn").exists())
        self.assertFalse((lesson_out / "audio" / "zh_hk").exists())
        self.assertFalse((lesson_out / "audio" / "zh").exists())

    def test_shared_clock_cells_en_still_synthesizes_participating_tracks(self) -> None:
        seen: list[list[str]] = []
        lesson_out = self._run_build(_tri_lesson(clock="shared"), ["en"], seen)
        self.assertEqual(seen, [["en", "zh_cn", "zh_hk"]])
        for lang in ("en", "zh_cn", "zh_hk"):
            self.assertTrue((lesson_out / "audio" / lang / "opening.mp3").is_file(), lang)

    def test_default_cells_still_synthesize_every_script_track(self) -> None:
        seen: list[list[str]] = []
        self._run_build(_tri_lesson(lesson_id="INCR-ALL"), None, seen)
        self.assertEqual(seen, [["en", "zh_cn", "zh_hk"]])

    def test_second_own_clock_en_build_still_skips_unpaid_voices(self) -> None:
        seen: list[list[str]] = []
        lesson = _tri_lesson(lesson_id="INCR-UNPAID")
        lesson_out = self._run_build(lesson, ["en"], seen)
        self.assertEqual(seen, [["en"]])
        padded = lesson_out / "audio" / "padded" / "en" / "opening.wav"
        joined = lesson_out / "audio" / "en.wav"
        self.assertTrue(padded.is_file())
        self.assertTrue(joined.is_file())
        padded_bytes = padded.read_bytes()
        joined_bytes = joined.read_bytes()
        lesson_out = self._run_build(lesson, ["en"], seen)
        self.assertEqual(seen, [["en"], ["en"]])
        self.assertFalse((lesson_out / "audio" / "zh_cn").exists())
        self.assertFalse((lesson_out / "audio" / "zh_hk").exists())
        self.assertEqual(padded.read_bytes(), padded_bytes)
        self.assertEqual(joined.read_bytes(), joined_bytes)


class OwnClockProbeSelection(unittest.TestCase):
    def test_no_tts_cells_en_does_not_probe_unused_tracks(self) -> None:
        lesson = _tri_lesson(lesson_id="INCR-PROBE")
        probed: list[str] = []
        real_ok = build.audio_ok

        def tracking_ok(path: Path) -> bool:
            probed.append(Path(path).as_posix())
            return real_ok(path)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_root = root / "out"
            audio_root = out_root / "lessons" / lesson["id"] / "audio"
            for lang in ("en", "zh_cn", "zh_hk"):
                _write_tone(audio_root / lang / "opening.mp3")
            try:
                with patch.dict(os.environ, _build_env()), patch.object(build, "audio_ok", tracking_ok):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
            finally:
                _release_build_logs()
            joined = " ".join(probed)
            self.assertIn("/audio/en/", joined)
            self.assertNotIn("/audio/zh_cn/", joined)
            self.assertNotIn("/audio/zh_hk/", joined)


class PadConcatJoinReuse(unittest.TestCase):
    def test_second_build_reuses_padded_audio_and_concat(self) -> None:
        lesson = _tri_lesson(lesson_id="INCR-REUSE")
        pad_encodes = {"n": 0}
        concat_encodes = {"n": 0}
        real_check = build.check_call

        def counting_check(args, timeout=180):
            text = [str(item) for item in args]
            if any(item.startswith("apad=") for item in text):
                pad_encodes["n"] += 1
            if "copy" in text and any(item.endswith(".tmp.wav") for item in text):
                concat_encodes["n"] += 1
            return real_check(args, timeout)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_root = root / "out"
            audio = out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3"
            _write_tone(audio, 0.8)
            try:
                with patch.dict(os.environ, _build_env()), patch.object(build, "check_call", counting_check):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    lesson_out = out_root / "lessons" / lesson["id"]
                    padded = lesson_out / "audio" / "padded" / "en" / "opening.wav"
                    joined = lesson_out / "audio" / "en.wav"
                    self.assertTrue(padded.is_file())
                    self.assertTrue(joined.is_file())
                    self.assertTrue(stamp_ok(joined, build.concat_audio_key([padded])))
                    first_pad = pad_encodes["n"]
                    first_concat = concat_encodes["n"]
                    self.assertGreaterEqual(first_pad, 1)
                    self.assertGreaterEqual(first_concat, 1)
                    padded_bytes = padded.read_bytes()
                    joined_bytes = joined.read_bytes()
                    padded_mtime = padded.stat().st_mtime_ns
                    joined_mtime = joined.stat().st_mtime_ns

                    with redirect_stdout(StringIO()) as log:
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    self.assertEqual(pad_encodes["n"], first_pad)
                    self.assertEqual(concat_encodes["n"], first_concat)
                    self.assertEqual(padded.read_bytes(), padded_bytes)
                    self.assertEqual(joined.read_bytes(), joined_bytes)
                    self.assertEqual(padded.stat().st_mtime_ns, padded_mtime)
                    self.assertEqual(joined.stat().st_mtime_ns, joined_mtime)
                    self.assertIn("concat-audio: reuse", log.getvalue())
            finally:
                _release_build_logs()

    def test_changed_source_audio_or_hold_invalidates_pad_and_concat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "beat.mp3"
            dest = root / "padded" / "beat.wav"
            joined = root / "en.wav"
            dest.parent.mkdir(parents=True, exist_ok=True)
            _write_tone(src, 0.6)
            padded = build.pad_audio(src, 1.0, dest)
            build.concat_audio([padded], joined)
            first_pad = dest.read_bytes()
            first_join = joined.read_bytes()

            reused = build.pad_audio(src, 1.0, dest)
            self.assertEqual(reused.read_bytes(), first_pad)
            build.concat_audio([padded], joined)
            self.assertEqual(joined.read_bytes(), first_join)

            build.pad_audio(src, 1.4, dest)
            self.assertNotEqual(dest.read_bytes(), first_pad)
            build.concat_audio([dest], joined)
            self.assertNotEqual(joined.read_bytes(), first_join)

            _write_tone(src, 0.9, freq=550)
            build.pad_audio(src, 1.4, dest)
            after_source = dest.read_bytes()
            build.concat_audio([dest], joined)
            self.assertNotEqual(after_source, first_pad)

    def test_caption_change_rebuilds_clips_but_reuses_padded_audio(self) -> None:
        lesson = _tri_lesson(lesson_id="INCR-CAPTION")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_root = root / "out"
            audio = out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3"
            _write_tone(audio, 0.8)
            pad_encodes = {"n": 0}
            real_check = build.check_call

            def counting_check(args, timeout=180):
                if any(str(item).startswith("apad=") for item in args):
                    pad_encodes["n"] += 1
                return real_check(args, timeout)

            try:
                with patch.dict(os.environ, _build_env()), patch.object(build, "check_call", counting_check):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    lesson_out = out_root / "lessons" / lesson["id"]
                    clip = lesson_out / "clips" / "en" / "01_opening.mp4"
                    padded = lesson_out / "audio" / "padded" / "en" / "opening.wav"
                    first_clip = clip.read_bytes()
                    first_pad = padded.read_bytes()
                    first_pads = pad_encodes["n"]
                    lesson["beats"][0]["en"] = "Keep the revised clip."
                    source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
                    with redirect_stdout(StringIO()) as log:
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    self.assertEqual(pad_encodes["n"], first_pads)
                    self.assertEqual(padded.read_bytes(), first_pad)
                    self.assertNotEqual(clip.read_bytes(), first_clip)
                    self.assertNotIn("clip: reuse", log.getvalue())
            finally:
                _release_build_logs()


class ConcatStampUnits(unittest.TestCase):
    def test_concat_audio_reuses_until_part_order_or_bytes_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first_src = root / "a.mp3"
            second_src = root / "b.mp3"
            first = root / "padded" / "a.wav"
            second = root / "padded" / "b.wav"
            dest = root / "joined.wav"
            _write_tone(first_src, 0.4, freq=330)
            _write_tone(second_src, 0.5, freq=550)
            build.pad_audio(first_src, 0.8, first)
            build.pad_audio(second_src, 0.9, second)
            calls = {"n": 0}
            real = build.check_call

            def counting(args, timeout=180):
                calls["n"] += 1
                return real(args, timeout)

            with patch.object(build, "check_call", counting):
                build.concat_audio([first, second], dest)
                self.assertEqual(calls["n"], 1)
                stamp = dest.with_name(dest.name + ".stamp")
                self.assertTrue(stamp.is_file())
                kept = dest.read_bytes()
                build.concat_audio([first, second], dest)
                self.assertEqual(calls["n"], 1)
                self.assertEqual(dest.read_bytes(), kept)
                build.concat_audio([second, first], dest)
                self.assertEqual(calls["n"], 2)
            _write_tone(first_src, 0.7, freq=330)
            build.pad_audio(first_src, 1.1, first)
            with patch.object(build, "check_call", counting):
                build.concat_audio([second, first], dest)
                self.assertEqual(calls["n"], 3)
            stamp.unlink()
            dest.unlink()
            first.unlink()
            second.unlink()
            first_src.unlink()
            second_src.unlink()
            first.with_name(first.name + ".src").unlink(missing_ok=True)
            second.with_name(second.name + ".src").unlink(missing_ok=True)

    def test_concat_audio_reuses_after_mtime_touch_and_misses_same_size_rewrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first_src = root / "a.mp3"
            second_src = root / "b.mp3"
            first = root / "padded" / "a.wav"
            second = root / "padded" / "b.wav"
            dest = root / "joined.wav"
            _write_tone(first_src, 0.4, freq=330)
            _write_tone(second_src, 0.5, freq=550)
            build.pad_audio(first_src, 0.8, first)
            build.pad_audio(second_src, 0.9, second)
            calls = {"n": 0}
            real = build.check_call

            def counting(args, timeout=180):
                calls["n"] += 1
                return real(args, timeout)

            with patch.object(build, "check_call", counting):
                build.concat_audio([first, second], dest)
                self.assertEqual(calls["n"], 1)
                kept = dest.read_bytes()
                touched = 1_710_000_000_000_000_000
                os.utime(first, ns=(touched, touched))
                os.utime(second, ns=(touched, touched))
                build.concat_audio([first, second], dest)
                self.assertEqual(calls["n"], 1)
                self.assertEqual(dest.read_bytes(), kept)
                stamped = first.stat().st_mtime_ns
                payload = bytearray(first.read_bytes())
                payload[-1] ^= 0xFF
                first.write_bytes(bytes(payload))
                os.utime(first, ns=(stamped, stamped))
                build.concat_audio([first, second], dest)
                self.assertEqual(calls["n"], 2)
            first.unlink()
            second.unlink()
            dest.unlink()
            first_src.unlink()
            second_src.unlink()
            first.with_name(first.name + ".src").unlink(missing_ok=True)
            second.with_name(second.name + ".src").unlink(missing_ok=True)
            dest.with_name(dest.name + ".stamp").unlink(missing_ok=True)

    def test_concat_clips_reuses_until_clip_bytes_or_order_change(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "a.mp4"
            second = root / "b.mp4"
            dest = root / "joined.mp4"
            _write_movie(first, 0.3)
            _write_movie(second, 0.4)
            concat_clips([first, second], dest)
            self.assertTrue(stamp_ok(dest, concat_clips_key([first, second])))
            kept = dest.read_bytes()
            mtime = dest.stat().st_mtime_ns
            with redirect_stdout(StringIO()) as log:
                concat_clips([first, second], dest)
            self.assertIn("concat: reuse", log.getvalue())
            self.assertEqual(dest.read_bytes(), kept)
            self.assertEqual(dest.stat().st_mtime_ns, mtime)
            concat_clips([second, first], dest)
            self.assertNotEqual(dest.stat().st_mtime_ns, mtime)
            dest.unlink()
            dest.with_name(dest.name + ".stamp").unlink()
            first.unlink()
            second.unlink()


class ModuleJoinReuse(unittest.TestCase):
    def test_second_module_build_reuses_join_until_member_clip_changes(self) -> None:
        first = _tri_lesson(lesson_id="INCR-M1")
        second = _tri_lesson(lesson_id="INCR-M2")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            lesson_files = {}
            out_root = root / "out"
            for lesson in (first, second):
                path = root / f"{lesson['id']}.yaml"
                path.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
                lesson_files[lesson["id"]] = path
                audio = out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3"
                _write_tone(audio, 0.8)
            module_path = root / "INCR-MOD.yaml"
            module_path.write_text(
                yaml.safe_dump({
                    "id": "INCR-MOD",
                    "kind": "module",
                    "title_en": "Join cache",
                    "lessons": [first["id"], second["id"]],
                }, allow_unicode=True),
                encoding="utf-8",
            )

            def fake_lesson_path(lid: str):
                return lesson_files.get(str(lid).removesuffix(".yaml"))

            try:
                with patch.dict(os.environ, _build_env()), patch.object(
                    modules, "lesson_path", side_effect=fake_lesson_path,
                ):
                    with redirect_stdout(StringIO()):
                        modules.build_module(
                            module_path, out_root,
                            label_lang="en", tts=False, wanted_cells=["en"],
                            match_titles=True, progress_bar=False,
                        )
                    dest = out_root / "modules" / "INCR-MOD" / "cells" / "INCR-MOD_en.mp4"
                    self.assertTrue(dest.is_file())
                    self.assertTrue(dest.with_name(dest.name + ".stamp").is_file())
                    first_bytes = dest.read_bytes()
                    first_mtime = dest.stat().st_mtime_ns
                    with redirect_stdout(StringIO()) as log:
                        modules.build_module(
                            module_path, out_root,
                            label_lang="en", tts=False, wanted_cells=["en"],
                            match_titles=True, progress_bar=False,
                        )
                    self.assertIn("module concat: reuse", log.getvalue())
                    self.assertEqual(dest.read_bytes(), first_bytes)
                    self.assertEqual(dest.stat().st_mtime_ns, first_mtime)

                    member_clip = out_root / "lessons" / first["id"] / "cells" / f"{first['id']}_en.mp4"
                    _write_movie(member_clip, 0.6)
                    with redirect_stdout(StringIO()) as changed:
                        modules.build_module(
                            module_path, out_root,
                            label_lang="en", tts=False, wanted_cells=["en"],
                            match_titles=True, progress_bar=False,
                        )
                    self.assertNotIn("module concat: reuse", changed.getvalue())
                    self.assertTrue(ff.video_ok(dest))
            finally:
                _release_build_logs()


class WindowsSafeHandles(unittest.TestCase):
    def test_rebuild_with_one_clip_job_closes_handles_before_unlink(self) -> None:
        lesson = _tri_lesson(lesson_id="INCR-WIN")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_root = root / "out"
            audio = out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3"
            _write_tone(audio, 0.8)
            try:
                with patch.dict(os.environ, _build_env()):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
            finally:
                _release_build_logs()
            self.assertEqual(build._LOG_HANDLES, [])
            lesson_out = out_root / "lessons" / lesson["id"]
            targets = [
                lesson_out / "audio" / "padded" / "en" / "opening.wav",
                lesson_out / "audio" / "en.wav",
                lesson_out / "cells" / f"{lesson['id']}_en.mp4",
                lesson_out / "build.log",
            ]
            for path in targets:
                self.assertTrue(path.is_file(), path)
                stamp = path.with_name(path.name + ".stamp")
                path.unlink()
                self.assertFalse(path.exists())
                if stamp.is_file():
                    stamp.unlink()
                    self.assertFalse(stamp.exists())


if __name__ == "__main__":
    unittest.main()
