"""Per-language PCM loudness master: LUFS match, true peak, cache reuse."""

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

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build
import ff
import loudness
from cache import stamp_ok


def _release_build_logs() -> None:
    build._detach_log()


def _unlink_quiet(*paths: Path) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        stamp = path.with_name(path.name + ".stamp")
        src_mark = path.with_name(path.name + ".src")
        _unlink_quiet_file(stamp)
        _unlink_quiet_file(src_mark)


def _unlink_quiet_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _write_wav(path: Path, lavfi: str, extra_af: str | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    args = ["-y", "-f", "lavfi", "-i", lavfi]
    if extra_af:
        args.extend(["-af", extra_af])
    args.extend(["-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(path)])
    ff.check_call(args)


def _encode_mp3(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    ff.check_call(["-y", "-i", str(src), "-c:a", "libmp3lame", str(dest)])


def _write_tone_lufs(dest: Path, lufs: float, seconds: float = 1.6, freq: int = 440) -> None:
    """Deterministic MP3 near ``lufs``, simulating one Edge TTS loudness."""
    wav = dest.with_suffix(".src.wav")
    scaled = dest.with_suffix(".scaled.wav")
    try:
        _write_wav(wav, f"sine=frequency={freq}:duration={seconds:.3f}:sample_rate=48000")
        measured = loudness.measure_loudness(wav).integrated_lufs
        gain = float(lufs) - float(measured)
        ff.check_call([
            "-y", "-i", str(wav), "-af", f"volume={gain:.3f}dB",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(scaled),
        ])
        _encode_mp3(scaled, dest)
    finally:
        _unlink_quiet_file(wav)
        _unlink_quiet_file(scaled)


def _write_hot_peak(dest: Path, seconds: float = 1.6) -> None:
    """Quiet bed plus peaks near -1 dBFS, so mastering must protect true peak."""
    mixed = dest.with_suffix(".hot.wav")
    try:
        ff.check_call([
            "-y",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds:.3f}:sample_rate=48000",
            "-f", "lavfi", "-i",
            f"aevalsrc=if(lt(mod(t\\,0.25)\\,0.002)\\,0.89\\,0):s=48000:d={seconds:.3f}",
            "-filter_complex",
            "[0:a]volume=2dB[bed];[bed][1:a]amix=inputs=2:duration=first:"
            "dropout_transition=0:normalize=0,aformat=sample_fmts=s16:channel_layouts=stereo",
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(mixed),
        ])
        _encode_mp3(mixed, dest)
    finally:
        _unlink_quiet_file(mixed)


def _write_silence(dest: Path, seconds: float = 1.2) -> None:
    wav = dest.with_suffix(".silence.wav")
    try:
        _write_wav(wav, f"anullsrc=r=48000:cl=stereo:d={seconds:.3f}")
        _encode_mp3(wav, dest)
    finally:
        _unlink_quiet_file(wav)


def _tiny_lesson(lesson_id: str = "LOUD-REUSE") -> dict:
    return {
        "id": lesson_id,
        "title_en": "Loudness",
        "title_zh": "响度",
        "title_zh_hk": "響度",
        "duration_target_s": 2,
        "beats": [{
            "id": "opening",
            "visual": "title_card",
            "seconds": 2,
            "title_en": "Loudness",
            "title_zh": "响度",
            "title_zh_hk": "響度",
            "en": "Keep the clip.",
            "zh": "留下片段。",
            "zh_hk": "留低片段。",
        }],
    }


def _build_env(**extra: str) -> dict[str, str]:
    env = {
        "VF_CLIP_JOBS": "1",
        "VF_BEAT_FADE": "0",
        "VF_PAD_CAP": "",
        "VF_LOUDNESS": "",
        "VF_LOUDNESS_LUFS": "",
        "VF_TRUE_PEAK_DBTP": "",
    }
    env.update(extra)
    return env


class LoudnessMeasureAndMasterTests(unittest.TestCase):
    def test_two_language_levels_master_to_shared_lufs_and_peak(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            en_src = root / "en" / "opening.mp3"
            zh_src = root / "zh" / "opening.mp3"
            _write_tone_lufs(en_src, -19.0, freq=440)
            _write_tone_lufs(zh_src, -24.0, freq=330)
            en_pad = root / "padded" / "en" / "opening.wav"
            zh_pad = root / "padded" / "zh" / "opening.wav"
            en_join = root / "en.wav"
            zh_join = root / "zh.wav"
            en_speech = ff.probe_duration(en_src)
            zh_speech = ff.probe_duration(zh_src)
            en_target = en_speech + build.OWN_BREATH_S
            zh_target = zh_speech + build.OWN_BREATH_S
            en_pads = build.pad_language_narration([en_src], [en_target], en_pad.parent, "en")
            zh_pads = build.pad_language_narration([zh_src], [zh_target], zh_pad.parent, "zh")
            build.concat_audio(en_pads, en_join)
            build.concat_audio(zh_pads, zh_join)

            en_stats = loudness.measure_loudness(en_join)
            zh_stats = loudness.measure_loudness(zh_join)
            self.assertLess(abs(en_stats.integrated_lufs - zh_stats.integrated_lufs), 1.0)
            self.assertLess(abs(en_stats.integrated_lufs - loudness.TARGET_LUFS), 1.0)
            self.assertLess(abs(zh_stats.integrated_lufs - loudness.TARGET_LUFS), 1.0)
            self.assertLessEqual(en_stats.true_peak_dbtp, loudness.TRUE_PEAK_DBTP)
            self.assertLessEqual(zh_stats.true_peak_dbtp, loudness.TRUE_PEAK_DBTP)
            self.assertLessEqual(
                loudness.measure_loudness(en_pads[0]).true_peak_dbtp,
                loudness.TRUE_PEAK_DBTP,
            )

            self.assertAlmostEqual(ff.probe_duration(en_pads[0]), en_target, delta=build.PAD_REUSE_SLACK_S)
            self.assertAlmostEqual(ff.probe_duration(zh_pads[0]), zh_target, delta=build.PAD_REUSE_SLACK_S)
            self.assertAlmostEqual(
                ff.probe_duration(en_join),
                ff.probe_duration(en_pads[0]),
                delta=build.PAD_REUSE_SLACK_S,
            )
            self.assertEqual(ff.probe_audio(en_pads[0])["codec"], "pcm_s16le")
            self.assertEqual(ff.probe_audio(en_join)["sample_rate"], 48000)
            self.assertEqual(ff.probe_audio(en_join)["channels"], 2)
            mark = json.loads(en_pads[0].with_name(en_pads[0].name + ".src").read_text(encoding="utf-8"))
            self.assertEqual(mark["target_lufs"], -16.0)
            self.assertEqual(mark["true_peak_dbtp"], -1.5)
            self.assertIn("loudness_gain_db", mark)

    def test_hot_peak_stays_under_true_peak_ceiling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "opening.mp3"
            dest = root / "padded" / "opening.wav"
            _write_hot_peak(src)
            speech = ff.probe_duration(src)
            target = speech + build.OWN_BREATH_S
            pads = build.pad_language_narration([src], [target], dest.parent, "en")
            stats = loudness.measure_loudness(pads[0])
            self.assertLessEqual(stats.true_peak_dbtp, loudness.TRUE_PEAK_DBTP)
            self.assertAlmostEqual(ff.probe_duration(pads[0]), target, delta=build.PAD_REUSE_SLACK_S)

    def test_silent_input_does_not_crash_or_apply_absurd_gain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "opening.mp3"
            dest_dir = root / "padded"
            _write_silence(src)
            speech = ff.probe_duration(src)
            target = speech + build.OWN_BREATH_S
            pads = build.pad_language_narration([src], [target], dest_dir, "en")
            self.assertTrue(pads[0].is_file())
            self.assertAlmostEqual(ff.probe_duration(pads[0]), target, delta=build.PAD_REUSE_SLACK_S)
            mark = json.loads(pads[0].with_name(pads[0].name + ".src").read_text(encoding="utf-8"))
            self.assertTrue(mark["loudness_skipped"])
            self.assertEqual(mark["loudness_gain_db"], 0.0)
            stats = loudness.measure_loudness(pads[0])
            self.assertTrue(loudness.is_silent(stats) or stats.integrated_lufs <= -60.0)


class LoudnessCacheTests(unittest.TestCase):
    def test_unchanged_rebuild_reuses_mastered_wavs_and_skips_unpaid_tts(self) -> None:
        lesson = _tiny_lesson()
        tts_calls: list[list[str]] = []
        pad_encodes = {"n": 0}
        concat_copies = {"n": 0}
        real_check = build.check_call

        def fake_synth(lesson, audio_root, overwrite=False, langs=None):
            chosen = list(langs or [])
            tts_calls.append(chosen)
            for lang in chosen:
                dest = Path(audio_root) / lang / "opening.mp3"
                if overwrite:
                    raise AssertionError("loudness rebuild must not overwrite spoken MP3s")
                if not dest.is_file():
                    raise AssertionError("spoken MP3 must already exist; unpaid TTS stays skipped")
            return {lang: [] for lang in chosen}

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
            words = audio.with_name(audio.name + ".words.json")
            _write_tone_lufs(audio, -19.0)
            words.write_text('[{"word":"Keep","start":0.0,"end":0.3}]\n', encoding="utf-8")
            spoken_bytes = audio.read_bytes()
            words_bytes = words.read_bytes()
            try:
                with patch.dict(os.environ, _build_env()), patch.object(
                    build, "synthesize_lesson", side_effect=fake_synth,
                ), patch.object(build, "check_call", counting_check), patch(
                    "tts.synthesize_lesson", side_effect=AssertionError("network TTS"),
                ):
                    with redirect_stdout(StringIO()):
                        build.build(
                            source, out_root, "en",
                            tts=True, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    lesson_out = out_root / "lessons" / lesson["id"]
                    padded = lesson_out / "audio" / "padded" / "en" / "opening.wav"
                    joined = lesson_out / "audio" / "en.wav"
                    self.assertTrue(padded.is_file())
                    self.assertTrue(joined.is_file())
                    self.assertTrue(stamp_ok(joined, build.concat_audio_key([padded])))
                    first_pad = pad_encodes["n"]
                    first_concat = concat_copies["n"]
                    self.assertGreaterEqual(first_pad, 1)
                    padded_bytes = padded.read_bytes()
                    joined_bytes = joined.read_bytes()
                    padded_mtime = padded.stat().st_mtime_ns
                    with redirect_stdout(StringIO()) as log:
                        build.build(
                            source, out_root, "en",
                            tts=True, wanted_cells=["en"], match_titles=True,
                            progress_bar=False, write_pdfs=False,
                        )
                    self.assertEqual(pad_encodes["n"], first_pad)
                    self.assertEqual(concat_copies["n"], first_concat)
                    self.assertEqual(padded.read_bytes(), padded_bytes)
                    self.assertEqual(joined.read_bytes(), joined_bytes)
                    self.assertEqual(padded.stat().st_mtime_ns, padded_mtime)
                    self.assertIn("loudness: reuse en", log.getvalue())
                    self.assertIn("concat-audio: reuse", log.getvalue())
                    self.assertEqual(audio.read_bytes(), spoken_bytes)
                    self.assertEqual(words.read_bytes(), words_bytes)
                    self.assertEqual(tts_calls, [["en"], ["en"]])
            finally:
                _release_build_logs()
            _unlink_quiet(padded, joined, lesson_out / "build.log", audio, words)

    def test_changed_loudness_target_rebuilds_pad_concat_mux_only(self) -> None:
        lesson = _tiny_lesson(lesson_id="LOUD-TARGET")
        pad_encodes = {"n": 0}
        real_check = build.check_call

        def counting_check(args, timeout=180):
            if any(str(item).startswith("apad=") for item in args):
                pad_encodes["n"] += 1
            return real_check(args, timeout)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_root = root / "out"
            audio = out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3"
            words = audio.with_name(audio.name + ".words.json")
            _write_tone_lufs(audio, -19.0)
            words.write_text('[{"word":"Keep","start":0.0,"end":0.3}]\n', encoding="utf-8")
            spoken_bytes = audio.read_bytes()
            words_bytes = words.read_bytes()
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
                    clip = lesson_out / "clips" / "en" / "01_opening.mp4"
                    first_pad = padded.read_bytes()
                    first_join = joined.read_bytes()
                    first_clip = clip.read_bytes()
                    first_pads = pad_encodes["n"]
                    with patch.dict(os.environ, _build_env(VF_LOUDNESS_LUFS="-18.0")):
                        with redirect_stdout(StringIO()):
                            build.build(
                                source, out_root, "en",
                                tts=False, wanted_cells=["en"], match_titles=True,
                                progress_bar=False, write_pdfs=False,
                            )
                    self.assertGreater(pad_encodes["n"], first_pads)
                    self.assertNotEqual(padded.read_bytes(), first_pad)
                    self.assertNotEqual(joined.read_bytes(), first_join)
                    self.assertNotEqual(clip.read_bytes(), first_clip)
                    self.assertEqual(audio.read_bytes(), spoken_bytes)
                    self.assertEqual(words.read_bytes(), words_bytes)
                    stats = loudness.measure_loudness(joined)
                    self.assertLess(abs(stats.integrated_lufs - (-18.0)), 1.0)
                    mark = json.loads(padded.with_name(padded.name + ".src").read_text(encoding="utf-8"))
                    self.assertEqual(mark["target_lufs"], -18.0)
            finally:
                _release_build_logs()
            _unlink_quiet(padded, joined, clip, lesson_out / "build.log", audio, words)

    def test_vf_loudness_disabled_skips_measure_joined_loudness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "beat.wav"
            wav.write_bytes(b"RIFF")
            with (
                patch.dict(os.environ, {"VF_LOUDNESS": "0"}),
                patch.object(
                    loudness,
                    "measure_joined_loudness",
                    side_effect=AssertionError("should not measure when VF_LOUDNESS=0"),
                ),
            ):
                plan = loudness.master_padded_wavs([wav])
        self.assertFalse(plan.enabled)
        self.assertTrue(plan.skipped)

    def test_noop_gain_skips_ffmpeg_reencode_when_target_differs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "beat.wav"
            wav.write_bytes(b"RIFF")
            stats = loudness.LoudnessStats(integrated_lufs=-18.02, true_peak_dbtp=-3.0)
            with (
                patch.dict(os.environ, {"VF_LOUDNESS": "1", "VF_LOUDNESS_LUFS": "-18.0", "VF_TRUE_PEAK_DBTP": "-1.5"}),
                patch.object(loudness, "measure_joined_loudness", return_value=stats),
                patch.object(
                    loudness,
                    "apply_loudness_plan",
                    side_effect=AssertionError("should skip re-encode for near-zero gain"),
                ),
            ):
                plan = loudness.master_padded_wavs([wav])
        self.assertTrue(plan.enabled)
        self.assertFalse(plan.skipped)
        self.assertFalse(plan.limited)
        self.assertEqual(plan.target_lufs, -18.0)
        self.assertLess(abs(plan.gain_db), loudness.GAIN_EPSILON_DB)


if __name__ == "__main__":
    unittest.main()
