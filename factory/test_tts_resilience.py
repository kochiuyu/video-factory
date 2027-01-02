#!/usr/bin/env python3
"""TTS cache sidecar diagnostics and PCM WAV silence measurement.

No live synthesis, network, or paid API calls. WAV handles are closed before
temporary files are removed.
"""

from __future__ import annotations

import math
import os
import struct
import sys
import tempfile
import unittest
import wave
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cache import write_mark
from tts import (
    SIDECAR_GENERATED,
    SIDECAR_MISSING_ON_CACHE_HIT,
    SIDECAR_NOT_SUPPORTED,
    SIDECAR_PRESENT,
    _reuse_speech,
    _speech_key,
    check_sidecar_status,
    last_tts_outcomes,
    measure_wav_silence,
    synthesize_lesson,
    tts_backend,
    voice_for,
    word_times_desired,
    word_times_required,
    words_sidecar,
    write_words_sidecar,
)


AUDIO = b"ID3" + b"\x00" * 300
LESSON = {
    "id": "TTS-RESILIENCE",
    "beats": [{
        "id": "hook",
        "en": "Hello there.",
        "zh": "你好。",
    }],
}


def _word(text: str, start: float, end: float) -> dict:
    return {"text": text, "start": start, "end": end}


def _write_cached_mp3(dest: Path, text: str, lang: str = "en") -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(AUDIO)
    write_mark(dest, _speech_key(text, lang))


def _write_pcm_wav(
    path: Path,
    frames: list[tuple[int, ...]],
    *,
    rate: int = 24000,
    channels: int = 1,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    packed = bytearray()
    for frame in frames:
        if len(frame) != channels:
            raise AssertionError("frame channel count")
        packed.extend(struct.pack("<" + "h" * channels, *frame))
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(packed))


def _tone_frames(
    seconds: float,
    *,
    rate: int,
    channels: int,
    amplitude: int,
) -> list[tuple[int, ...]]:
    n = int(round(seconds * rate))
    frame = tuple(amplitude for _ in range(channels))
    return [frame] * n


def _silent_frames(seconds: float, *, rate: int, channels: int) -> list[tuple[int, ...]]:
    return _tone_frames(seconds, rate=rate, channels=channels, amplitude=0)


class SidecarCacheReuse(unittest.TestCase):
    def setUp(self) -> None:
        self._env = {
            name: os.environ.get(name)
            for name in (
                "VF_TTS",
                "VF_GOOGLE_TTS_KEY",
                "VF_VOICE_EN",
                "VF_VOICE_ZH",
                "VF_VOICE_ZH_CN",
                "VF_VOICE_ZH_HK",
                "VF_CHIRP3_SPEAKER",
                "VF_TTS_STRICT_SIDECAR",
            )
        }
        os.environ.pop("VF_VOICE_EN", None)
        os.environ.pop("VF_VOICE_ZH", None)
        os.environ.pop("VF_VOICE_ZH_CN", None)
        os.environ.pop("VF_VOICE_ZH_HK", None)
        os.environ.pop("VF_CHIRP3_SPEAKER", None)
        os.environ.pop("VF_TTS_STRICT_SIDECAR", None)
        os.environ["VF_GOOGLE_TTS_KEY"] = "test-key-not-real"

    def tearDown(self) -> None:
        for name, value in self._env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def _synth(self, audio_root: Path, overwrite: bool = False) -> tuple[dict, str]:
        buf = StringIO()
        with redirect_stdout(buf):
            out = synthesize_lesson(LESSON, audio_root, overwrite=overwrite, langs=["en"])
        return out, buf.getvalue()

    def test_word_times_required_stays_edge_only(self) -> None:
        os.environ["VF_TTS"] = "edge"
        self.assertTrue(word_times_required())
        self.assertTrue(word_times_desired("en"))
        os.environ["VF_TTS"] = "google"
        self.assertFalse(word_times_required())
        self.assertTrue(word_times_desired("en"))
        os.environ["VF_VOICE_EN"] = "en-US-Studio-O"
        self.assertFalse(word_times_desired("en"))
        os.environ.pop("VF_VOICE_EN", None)
        os.environ["VF_TTS"] = "google-chirp3"
        self.assertEqual(tts_backend(), "google")
        self.assertFalse(word_times_required())
        self.assertFalse(word_times_desired("en"))
        self.assertEqual(voice_for("en"), "en-GB-Chirp3-HD-Aoede")

    def test_google_cache_hit_with_sidecar_present_does_not_resynthesize(self) -> None:
        os.environ["VF_TTS"] = "google"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "en" / "hook.mp3"
            _write_cached_mp3(dest, "Hello there.")
            write_words_sidecar(dest, [_word("Hello", 0.0, 0.3), _word("there", 0.3, 0.6)], backend="google")
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=AssertionError("paid TTS"),
            ):
                out, log = self._synth(root)
            self.assertEqual(out["en"], [dest])
            self.assertEqual(dest.read_bytes(), AUDIO)
            self.assertTrue(words_sidecar(dest).is_file())
            self.assertIn("reuse", log)
            self.assertNotIn(SIDECAR_MISSING_ON_CACHE_HIT, log)
            outcomes = last_tts_outcomes()
            self.assertEqual(len(outcomes), 1)
            row = outcomes[0]
            self.assertEqual(row.backend, "google")
            self.assertTrue(row.cache_hit)
            self.assertEqual(row.sidecar_status, SIDECAR_PRESENT)
            self.assertIsNone(row.warning)
            self.assertEqual(
                check_sidecar_status(dest, cache_hit=True, language="en"),
                SIDECAR_PRESENT,
            )

    def test_google_cache_hit_missing_sidecar_reuses_without_resynthesis(self) -> None:
        os.environ["VF_TTS"] = "google"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "en" / "hook.mp3"
            _write_cached_mp3(dest, "Hello there.")
            self.assertFalse(words_sidecar(dest).exists())
            key = _speech_key("Hello there.", "en")
            with patch("tts.audio_ok", return_value=True):
                self.assertTrue(_reuse_speech(dest, key))
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=AssertionError("paid TTS"),
            ):
                out, log = self._synth(root)
            self.assertEqual(out["en"], [dest])
            self.assertEqual(dest.read_bytes(), AUDIO)
            self.assertFalse(words_sidecar(dest).exists())
            self.assertIn("reuse", log)
            self.assertIn(SIDECAR_MISSING_ON_CACHE_HIT, log)
            self.assertIn("without resynthesis", log)
            outcomes = last_tts_outcomes()
            self.assertEqual(len(outcomes), 1)
            row = outcomes[0]
            self.assertEqual(row.backend, "google")
            self.assertTrue(row.cache_hit)
            self.assertEqual(row.sidecar_status, SIDECAR_MISSING_ON_CACHE_HIT)
            self.assertIsNotNone(row.warning)
            self.assertEqual(
                check_sidecar_status(dest, cache_hit=True, language="en"),
                SIDECAR_MISSING_ON_CACHE_HIT,
            )

    def test_google_force_tts_resynthesizes_even_when_sidecar_is_missing(self) -> None:
        os.environ["VF_TTS"] = "google"
        calls: list[Path] = []

        async def fake_save(text: str, lang: str, dest: Path) -> Path:
            calls.append(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(AUDIO + b"fresh")
            write_words_sidecar(
                dest,
                [_word("Hello", 0.0, 0.3), _word("there", 0.3, 0.6)],
                backend="google",
            )
            return dest

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "en" / "hook.mp3"
            _write_cached_mp3(dest, "Hello there.")
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=fake_save,
            ):
                out, _log = self._synth(root, overwrite=True)
            self.assertEqual(out["en"], [dest])
            self.assertEqual(calls, [dest])
            self.assertEqual(dest.read_bytes(), AUDIO + b"fresh")
            outcomes = last_tts_outcomes()
            self.assertEqual(len(outcomes), 1)
            row = outcomes[0]
            self.assertEqual(row.backend, "google")
            self.assertFalse(row.cache_hit)
            self.assertEqual(row.sidecar_status, SIDECAR_GENERATED)
            self.assertEqual(
                check_sidecar_status(dest, cache_hit=False, language="en"),
                SIDECAR_GENERATED,
            )

    def test_google_strict_sidecar_refuses_reuse_without_resynthesis(self) -> None:
        os.environ["VF_TTS"] = "google"
        os.environ["VF_TTS_STRICT_SIDECAR"] = "1"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "en" / "hook.mp3"
            _write_cached_mp3(dest, "Hello there.")
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=AssertionError("paid TTS"),
            ):
                with self.assertRaises(RuntimeError) as raised:
                    self._synth(root)
            self.assertIn(SIDECAR_MISSING_ON_CACHE_HIT, str(raised.exception))
            self.assertEqual(dest.read_bytes(), AUDIO)
            self.assertFalse(words_sidecar(dest).exists())
            outcomes = last_tts_outcomes()
            self.assertEqual(outcomes[0].sidecar_status, SIDECAR_MISSING_ON_CACHE_HIT)

    def test_google_studio_cache_hit_without_sidecar_is_not_supported(self) -> None:
        os.environ["VF_TTS"] = "google"
        os.environ["VF_VOICE_EN"] = "en-US-Studio-O"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "en" / "hook.mp3"
            _write_cached_mp3(dest, "Hello there.")
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=AssertionError("paid TTS"),
            ):
                _out, log = self._synth(root)
            self.assertNotIn(SIDECAR_MISSING_ON_CACHE_HIT, log)
            row = last_tts_outcomes()[0]
            self.assertTrue(row.cache_hit)
            self.assertEqual(row.sidecar_status, SIDECAR_NOT_SUPPORTED)

    def test_edge_cache_hit_with_sidecar_still_reuses(self) -> None:
        os.environ["VF_TTS"] = "edge"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "en" / "hook.mp3"
            _write_cached_mp3(dest, "Hello there.")
            write_words_sidecar(dest, [_word("Hello", 0.0, 0.3), _word("there", 0.3, 0.6)])
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=AssertionError("network TTS"),
            ):
                _out, log = self._synth(root)
            self.assertIn("reuse", log)
            row = last_tts_outcomes()[0]
            self.assertEqual(row.backend, "edge")
            self.assertTrue(row.cache_hit)
            self.assertEqual(row.sidecar_status, SIDECAR_PRESENT)

    def test_edge_cache_hit_without_sidecar_still_resynthesizes(self) -> None:
        os.environ["VF_TTS"] = "edge"
        calls: list[Path] = []

        async def fake_save(text: str, lang: str, dest: Path) -> Path:
            calls.append(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(AUDIO + b"edge")
            write_words_sidecar(dest, [_word("Hello", 0.0, 0.4)])
            return dest

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "en" / "hook.mp3"
            _write_cached_mp3(dest, "Hello there.")
            key = _speech_key("Hello there.", "en")
            with patch("tts.audio_ok", return_value=True):
                self.assertFalse(_reuse_speech(dest, key))
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=fake_save,
            ):
                _out, log = self._synth(root)
            self.assertEqual(calls, [dest])
            self.assertIn("word times missing", log)
            row = last_tts_outcomes()[0]
            self.assertEqual(row.backend, "edge")
            self.assertFalse(row.cache_hit)
            self.assertEqual(row.sidecar_status, SIDECAR_GENERATED)

    def test_chirp3_cache_hit_on_unchanged_beat(self) -> None:
        os.environ["VF_TTS"] = "google-chirp3"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "en" / "hook.mp3"
            _write_cached_mp3(dest, "Hello there.")
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=AssertionError("paid TTS"),
            ):
                _out, log = self._synth(root)
            self.assertIn("reuse", log)
            row = last_tts_outcomes()[0]
            self.assertEqual(row.backend, "google")
            self.assertTrue(row.cache_hit)
            self.assertEqual(row.sidecar_status, SIDECAR_NOT_SUPPORTED)

    def test_switching_edge_to_chirp3_or_speaker_misses_cache(self) -> None:
        calls: list[str] = []

        async def fake_save(text: str, lang: str, dest: Path) -> Path:
            calls.append(voice_for(lang))
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(AUDIO + b"fresh")
            return dest

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dest = root / "en" / "hook.mp3"
            os.environ["VF_TTS"] = "edge"
            _write_cached_mp3(dest, "Hello there.")
            write_words_sidecar(dest, [_word("Hello", 0.0, 0.3), _word("there", 0.3, 0.6)])
            os.environ["VF_TTS"] = "google-chirp3"
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=fake_save,
            ):
                _out, log = self._synth(root)
            self.assertEqual(calls, ["en-GB-Chirp3-HD-Aoede"])
            self.assertNotIn("reuse", log)

            calls.clear()
            dest.write_bytes(AUDIO)
            write_mark(dest, _speech_key("Hello there.", "en"))
            os.environ["VF_CHIRP3_SPEAKER"] = "Kore"
            with patch("tts.audio_ok", return_value=True), patch(
                "tts._save_with_retries",
                side_effect=fake_save,
            ):
                _out, log = self._synth(root)
            self.assertEqual(calls, ["en-GB-Chirp3-HD-Kore"])
            self.assertNotIn("reuse", log)


class WavSilenceDiagnostics(unittest.TestCase):
    def test_clean_speech_has_little_leading_or_trailing_silence(self) -> None:
        rate = 24000
        frames = _tone_frames(0.40, rate=rate, channels=1, amplitude=8000)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "clean.wav"
            _write_pcm_wav(path, frames, rate=rate, channels=1)
            before = path.read_bytes()
            stats = measure_wav_silence(path)
            self.assertEqual(path.read_bytes(), before)
            self.assertAlmostEqual(stats.duration_s, 0.40, places=3)
            self.assertLess(stats.leading_silence_s, 0.01)
            self.assertLess(stats.trailing_silence_s, 0.01)
            self.assertFalse(stats.is_mostly_silent)
            expected_peak = 20.0 * math.log10(8000 / 32768.0)
            self.assertAlmostEqual(stats.peak_dbfs, expected_peak, places=3)

    def test_leading_and_trailing_silence_are_measured(self) -> None:
        rate = 24000
        frames = (
            _silent_frames(0.20, rate=rate, channels=1)
            + _tone_frames(0.30, rate=rate, channels=1, amplitude=6000)
            + _silent_frames(0.25, rate=rate, channels=1)
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "padded.wav"
            _write_pcm_wav(path, frames, rate=rate, channels=1)
            stats = measure_wav_silence(path, threshold_dbfs=-50.0)
            self.assertAlmostEqual(stats.duration_s, 0.75, places=3)
            self.assertAlmostEqual(stats.leading_silence_s, 0.20, places=3)
            self.assertAlmostEqual(stats.trailing_silence_s, 0.25, places=3)
            self.assertFalse(stats.is_mostly_silent)

    def test_pure_silence_is_mostly_silent(self) -> None:
        rate = 24000
        frames = _silent_frames(0.50, rate=rate, channels=1)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "silent.wav"
            _write_pcm_wav(path, frames, rate=rate, channels=1)
            stats = measure_wav_silence(path)
            self.assertAlmostEqual(stats.duration_s, 0.50, places=3)
            self.assertAlmostEqual(stats.leading_silence_s, 0.50, places=3)
            self.assertAlmostEqual(stats.trailing_silence_s, 0.50, places=3)
            self.assertTrue(stats.is_mostly_silent)
            self.assertTrue(math.isinf(stats.peak_dbfs) and stats.peak_dbfs < 0)

    def test_stereo_48k_pcm_s16le_leading_trailing_silence(self) -> None:
        rate = 48000
        channels = 2
        frames = (
            _silent_frames(0.10, rate=rate, channels=channels)
            + _tone_frames(0.20, rate=rate, channels=channels, amplitude=9000)
            + _silent_frames(0.15, rate=rate, channels=channels)
        )
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "stereo.wav"
            _write_pcm_wav(path, frames, rate=rate, channels=channels)
            with wave.open(str(path), "rb") as wav:
                self.assertEqual(wav.getnchannels(), 2)
                self.assertEqual(wav.getsampwidth(), 2)
                self.assertEqual(wav.getframerate(), 48000)
                self.assertEqual(wav.getcomptype(), "NONE")
            stats = measure_wav_silence(path)
            self.assertAlmostEqual(stats.duration_s, 0.45, places=3)
            self.assertAlmostEqual(stats.leading_silence_s, 0.10, places=3)
            self.assertAlmostEqual(stats.trailing_silence_s, 0.15, places=3)
            self.assertFalse(stats.is_mostly_silent)
            payload = stats.as_dict()
            self.assertEqual(
                set(payload),
                {
                    "duration_s",
                    "leading_silence_s",
                    "trailing_silence_s",
                    "peak_dbfs",
                    "is_mostly_silent",
                },
            )

    def test_measure_wav_silence_does_not_import_audioop(self) -> None:
        import tts as tts_mod

        source = Path(tts_mod.__file__).read_text(encoding="utf-8")
        self.assertNotRegex(source, r"(?m)^\s*(import audioop|from audioop\b)")
        self.assertIn("import wave", source)
        self.assertIn("import struct", source)

    def test_non_retryable_http_and_missing_key_skip_retry_sleeps(self) -> None:
        import tts as tts_mod

        messages = (
            "Google Cloud TTS HTTP 400: bad request",
            "Google Cloud TTS HTTP 401: invalid key",
            "Google Cloud TTS HTTP 403: forbidden",
            "Google Cloud TTS is selected but no API key was found.",
            "Google Cloud TTS is selected but no credentials were found.",
        )
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out.mp3"
            for msg in messages:
                with self.subTest(msg=msg):
                    calls = 0

                    async def fake_save(*_args, _msg: str = msg, **_kwargs):
                        nonlocal calls
                        calls += 1
                        raise RuntimeError(_msg)

                    with (
                        patch.object(tts_mod, "_save", side_effect=fake_save),
                        patch.object(tts_mod.time, "sleep") as sleep_mock,
                        redirect_stdout(StringIO()),
                    ):
                        with self.assertRaises(RuntimeError):
                            tts_mod.synthesize("Hello", "en", dest)
                    self.assertEqual(calls, 1)
                    sleep_mock.assert_not_called()

    def test_measure_wav_silence_all_zero_and_non_silent_pcm(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            silent_wav = Path(tmp) / "silent.wav"
            _write_pcm_wav(silent_wav, _silent_frames(0.25, rate=24000, channels=1), rate=24000, channels=1)
            silent_stats = measure_wav_silence(silent_wav)
            self.assertTrue(silent_stats.is_mostly_silent)
            self.assertAlmostEqual(silent_stats.duration_s, 0.25, places=3)
            self.assertFalse(math.isfinite(silent_stats.peak_dbfs) and silent_stats.peak_dbfs > -60.0)

            loud_wav = Path(tmp) / "loud.wav"
            _write_pcm_wav(loud_wav, _tone_frames(0.25, rate=24000, channels=1, amplitude=8000), rate=24000, channels=1)
            loud_stats = measure_wav_silence(loud_wav)
            self.assertFalse(loud_stats.is_mostly_silent)
            self.assertTrue(math.isfinite(loud_stats.peak_dbfs))
            self.assertGreater(loud_stats.peak_dbfs, -20.0)


if __name__ == "__main__":
    unittest.main()
