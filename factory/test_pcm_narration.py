"""Single-PCM pad, concat, and mux: lossless WAV until one AAC encode."""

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

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build
import ff
from mux import make_beat_clip


def _write_tone(path: Path, seconds: float = 0.8, freq: int = 440) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ff.check_call([
        "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds:.3f}",
        "-c:a", "libmp3lame", str(path),
    ])


def _write_slide(path: Path) -> None:
    image = Image.new("RGB", (320, 180), (247, 244, 238))
    try:
        image.save(path)
    finally:
        image.close()


def _tiny_lesson() -> dict:
    return {
        "id": "PCM-REUSE",
        "title_en": "PCM",
        "title_zh": "PCM",
        "title_zh_hk": "PCM",
        "duration_target_s": 2,
        "beats": [{
            "id": "opening",
            "visual": "title_card",
            "seconds": 2,
            "title_en": "PCM",
            "title_zh": "PCM",
            "title_zh_hk": "PCM",
            "en": "Keep the clip.",
            "zh": "留下片段。",
            "zh_hk": "留低片段。",
        }],
    }


class PadAudioPcmTests(unittest.TestCase):
    def test_pad_audio_writes_48k_pcm_wav_matching_speech_plus_breath(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "opening.mp3"
            dest = root / "padded" / "opening.wav"
            _write_tone(src, 0.8)
            speech = ff.probe_duration(src)
            target = speech + build.OWN_BREATH_S
            padded = build.pad_audio(src, target, dest)
            info = ff.probe_audio(padded)
            self.assertEqual(padded.suffix, ".wav")
            self.assertEqual(info["codec"], "pcm_s16le")
            self.assertEqual(info["sample_rate"], 48000)
            self.assertEqual(info["channels"], 2)
            self.assertAlmostEqual(float(info["duration"]), target, delta=0.08)
            self.assertAlmostEqual(ff.probe_duration(padded), target, delta=0.08)
            mark = json.loads(dest.with_name(dest.name + ".src").read_text(encoding="utf-8"))
            self.assertEqual(mark["codec"], "pcm_s16le")
            self.assertEqual(mark["sample_rate"], 48000)
            self.assertEqual(mark["channels"], 2)
            self.assertEqual(mark["container"], "wav")
            self.assertIn("seconds", mark)
            self.assertEqual(mark["size"], src.stat().st_size)
            self.assertEqual(len(mark["sha256"]), 64)
            self.assertNotIn("mtime_ns", mark)

    def test_legacy_mp3_pad_is_dropped_and_not_reused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "opening.mp3"
            dest = root / "padded" / "opening.wav"
            dest.parent.mkdir()
            _write_tone(src, 0.6)
            legacy = dest.with_suffix(".mp3")
            legacy.write_bytes(b"legacy-padded-mp3")
            legacy.with_name(legacy.name + ".src").write_text("{}\n", encoding="utf-8")
            padded = build.pad_audio(src, 1.0, dest)
            self.assertTrue(padded.is_file())
            self.assertEqual(ff.probe_audio(padded)["codec"], "pcm_s16le")
            self.assertFalse(legacy.exists())
            self.assertFalse(legacy.with_name(legacy.name + ".src").exists())


class ConcatAudioPcmTests(unittest.TestCase):
    def test_concat_audio_copies_pcm_and_matches_sum_of_padded_beats(self) -> None:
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
            seen: list[list[str]] = []
            real = build.check_call

            def capture(args, timeout=180):
                seen.append([str(item) for item in args])
                return real(args, timeout)

            with patch.object(build, "check_call", side_effect=capture):
                joined = build.concat_audio([first, second], dest)
            self.assertTrue(any("-c" in args and "copy" in args for args in seen))
            self.assertFalse(any("libmp3lame" in args for args in seen))
            info = ff.probe_audio(joined)
            self.assertEqual(info["codec"], "pcm_s16le")
            self.assertEqual(info["sample_rate"], 48000)
            expected = ff.probe_duration(first) + ff.probe_duration(second)
            self.assertAlmostEqual(float(info["duration"]), expected, delta=0.08)
            self.assertAlmostEqual(ff.probe_duration(joined), 1.7, delta=0.08)

    def test_legacy_concat_mp3_is_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "opening.mp3"
            padded = root / "padded" / "opening.wav"
            dest = root / "en.wav"
            _write_tone(src, 0.5)
            build.pad_audio(src, 0.9, padded)
            legacy = dest.with_suffix(".mp3")
            legacy.write_bytes(b"legacy-concat-mp3")
            legacy.with_name(legacy.name + ".stamp").write_text("old\n", encoding="utf-8")
            joined = build.concat_audio([padded], dest)
            self.assertTrue(joined.is_file())
            self.assertEqual(ff.probe_audio(joined)["codec"], "pcm_s16le")
            self.assertFalse(legacy.exists())
            self.assertFalse(legacy.with_name(legacy.name + ".stamp").exists())


class BeatClipAacTests(unittest.TestCase):
    def test_make_beat_clip_encodes_aac_48k_matching_padded_duration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "opening.mp3"
            padded = root / "padded" / "opening.wav"
            slide = root / "slide.png"
            clip = root / "beat.mp4"
            _write_tone(src, 0.8)
            speech = ff.probe_duration(src)
            target = speech + build.OWN_BREATH_S
            build.pad_audio(src, target, padded)
            _write_slide(slide)
            make_beat_clip([slide], [target], padded, clip, progress_bar=False)
            info = ff.probe_audio(clip)
            self.assertEqual(info["codec"], "aac")
            self.assertEqual(info["sample_rate"], 48000)
            self.assertAlmostEqual(ff.probe_duration(clip), ff.probe_duration(padded), delta=0.08)
            self.assertAlmostEqual(float(info["duration"]), target, delta=0.08)


class IncrementalPcmReuseTests(unittest.TestCase):
    def test_rebuild_reuses_padded_and_concat_wav_on_unchanged_inputs(self) -> None:
        lesson = _tiny_lesson()
        pad_encodes = {"n": 0}
        concat_copies = {"n": 0}
        real_check = build.check_call

        def counting_check(args, timeout=180):
            text = [str(item) for item in args]
            if any(item.startswith("apad=") for item in text):
                pad_encodes["n"] += 1
            if "copy" in text and any(item.endswith(".tmp.wav") for item in text):
                concat_copies["n"] += 1
            return real_check(args, timeout)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_root = root / "out"
            audio = out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3"
            _write_tone(audio, 0.8)
            env = {"VF_CLIP_JOBS": "1", "VF_BEAT_FADE": "0", "VF_PAD_CAP": ""}
            try:
                with patch.dict(os.environ, env), patch.object(build, "check_call", counting_check):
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
                    self.assertFalse((lesson_out / "audio" / "padded" / "en" / "opening.mp3").exists())
                    self.assertFalse((lesson_out / "audio" / "en.mp3").exists())
                    self.assertEqual(ff.probe_audio(padded)["codec"], "pcm_s16le")
                    self.assertEqual(ff.probe_audio(joined)["codec"], "pcm_s16le")
                    first_pad = pad_encodes["n"]
                    first_concat = concat_copies["n"]
                    self.assertGreaterEqual(first_pad, 1)
                    self.assertGreaterEqual(first_concat, 1)
                    padded_bytes = padded.read_bytes()
                    joined_bytes = joined.read_bytes()
                    with redirect_stdout(StringIO()) as log:
                        build.build(
                            source, out_root, "en",
                            tts=False, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    self.assertEqual(pad_encodes["n"], first_pad)
                    self.assertEqual(concat_copies["n"], first_concat)
                    self.assertEqual(padded.read_bytes(), padded_bytes)
                    self.assertEqual(joined.read_bytes(), joined_bytes)
                    self.assertIn("concat-audio: reuse", log.getvalue())
            finally:
                build._detach_log()
            for path in (padded, joined, lesson_out / "build.log"):
                self.assertTrue(path.is_file(), path)
                path.unlink()
                stamp = path.with_name(path.name + ".stamp")
                src_mark = path.with_name(path.name + ".src")
                if stamp.is_file():
                    stamp.unlink()
                if src_mark.is_file():
                    src_mark.unlink()


if __name__ == "__main__":
    unittest.main()
