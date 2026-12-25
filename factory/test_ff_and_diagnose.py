"""FFmpeg wrapper timeouts, probe_media, and structured diagnose output."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import diagnose
import ff


def shutil_which_ffprobe() -> bool:
    try:
        ff.ffprobe_exe()
        return True
    except FileNotFoundError:
        return False


def shutil_which_ffmpeg() -> bool:
    try:
        ff.ffmpeg_exe()
        return True
    except FileNotFoundError:
        return False


def _completed(
    *,
    returncode: int = 0,
    stdout: str = "",
    stderr: str = "",
    args: list[str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args or ["ffmpeg"], returncode, stdout, stderr)


class TimeoutConfigTests(unittest.TestCase):
    def test_default_timeout_is_used_when_env_is_missing(self) -> None:
        env = {key: value for key, value in os.environ.items() if key != "VF_FFMPEG_TIMEOUT"}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(ff.ffmpeg_timeout(), 180)

    def test_env_timeout_and_invalid_values(self) -> None:
        with patch.dict(os.environ, {"VF_FFMPEG_TIMEOUT": "12"}):
            self.assertEqual(ff.ffmpeg_timeout(), 12)
        for raw in ("", "  ", "nope", "0", "-4"):
            with self.subTest(raw=raw), patch.dict(os.environ, {"VF_FFMPEG_TIMEOUT": raw}):
                self.assertEqual(ff.ffmpeg_timeout(), 180)

    def test_run_applies_default_timeout_when_omitted(self) -> None:
        proc = _completed()
        with patch.object(ff, "ffmpeg_exe", return_value="ffmpeg"), patch.object(
            ff.subprocess, "run", return_value=proc,
        ) as run, patch.dict(os.environ, {"VF_FFMPEG_TIMEOUT": "11"}):
            ff.run(["-version"])
        self.assertEqual(run.call_args.kwargs.get("timeout"), 11)
        self.assertEqual(run.call_args.kwargs.get("stdin"), subprocess.DEVNULL)


class StderrTailTests(unittest.TestCase):
    def test_short_text_is_unchanged(self) -> None:
        text = "Input #0\nError: boom\n"
        self.assertEqual(ff.bounded_stderr_tail(text, limit=2000), text)

    def test_truncation_keeps_the_final_error_line(self) -> None:
        last = "Error: Invalid data found when processing input"
        blob = ("codec dump line\n" * 400) + last
        tail = ff.bounded_stderr_tail(blob, limit=80)
        self.assertIn(last, tail)
        self.assertLessEqual(len(tail), 80 + len(last) + 1)
        self.assertFalse(tail.startswith("odec dump"))

    def test_command_summary_keeps_the_output_path(self) -> None:
        args = ["-y", "-i", "in.wav"] + [f"-flag{i}" for i in range(20)] + ["out.tmp.wav"]
        summary = ff.command_summary(args, max_args=6)
        self.assertIn("...", summary)
        self.assertTrue(summary.endswith("out.tmp.wav"))


class CheckCallDiagnosticsTests(unittest.TestCase):
    def test_nonzero_exit_includes_command_and_error_line(self) -> None:
        last = "Error: muxer does not support codec"
        stderr = ("frame=  12 fps=0.0\n" * 300) + last + "\n"
        proc = _completed(returncode=1, stderr=stderr)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "clip.tmp.mp4"
            dest.write_bytes(b"partial")
            with patch.object(ff, "ffmpeg_exe", return_value="ffmpeg"), patch.object(
                ff.subprocess, "run", return_value=proc,
            ):
                with self.assertRaises(RuntimeError) as raised:
                    ff.check_call(["-y", "-i", "in.mp4", str(dest)])
            message = str(raised.exception)
            self.assertIn("ffmpeg failed with code 1", message)
            self.assertIn("command:", message)
            self.assertIn(last, message)
            self.assertFalse(dest.exists())

    def test_timeout_cleans_new_output_and_reports_command(self) -> None:
        timeout = subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=5, stderr="still working\n")
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out.tmp.wav"
            dest.write_bytes(b"partial-bytes")
            with patch.object(ff, "ffmpeg_exe", return_value="ffmpeg"), patch.object(
                ff.subprocess, "run", side_effect=timeout,
            ):
                with self.assertRaises(RuntimeError) as raised:
                    ff.check_call(["-y", "-i", "in.wav", str(dest)], timeout=5)
            message = str(raised.exception)
            self.assertIn("ffmpeg timed out after 5s", message)
            self.assertIn("command:", message)
            self.assertFalse(dest.exists())

    def test_failed_call_does_not_delete_preexisting_final_output(self) -> None:
        proc = _completed(returncode=1, stderr="Error: nope\n")
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "keep.mp4"
            dest.write_bytes(b"original")
            with patch.object(ff, "ffmpeg_exe", return_value="ffmpeg"), patch.object(
                ff.subprocess, "run", return_value=proc,
            ):
                with self.assertRaises(RuntimeError):
                    ff.check_call(["-y", "-i", "in.mp4", str(dest)])
            self.assertTrue(dest.is_file())
            self.assertEqual(dest.read_bytes(), b"original")

    def test_input_files_are_not_treated_as_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.wav"
            src.write_bytes(b"source")
            paths = ff.candidate_output_paths(["-y", "-i", str(src), str(Path(tmp) / "out.wav")])
            self.assertEqual([path.name for path in paths], ["out.wav"])
            self.assertTrue(src.is_file())


class ProbeMediaTests(unittest.TestCase):
    def test_missing_file_returns_structured_error(self) -> None:
        missing = Path("definitely-missing-vf-probe.mp4")
        info = ff.probe_media(missing)
        self.assertFalse(info["ok"])
        self.assertFalse(info["has_video"])
        self.assertFalse(info["has_audio"])
        self.assertIn("not found", info["error"])

    def test_ffprobe_json_maps_video_and_audio_fields(self) -> None:
        payload = {
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "h264",
                    "width": 1280,
                    "height": 720,
                    "duration": "2.500",
                },
                {
                    "codec_type": "audio",
                    "codec_name": "aac",
                    "sample_rate": "48000",
                    "channels": 2,
                    "duration": "2.500",
                },
            ],
            "format": {"duration": "2.500"},
        }
        proc = _completed(stdout=json.dumps(payload))
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "clip.mp4"
            media.write_bytes(b"not-a-real-movie")
            with patch.object(ff, "run_ffprobe", return_value=proc) as probe:
                info = ff.probe_media(media, timeout=4)
        self.assertTrue(info["ok"])
        self.assertTrue(info["has_video"])
        self.assertTrue(info["has_audio"])
        self.assertEqual(info["video_codec"], "h264")
        self.assertEqual(info["audio_codec"], "aac")
        self.assertEqual(info["width"], 1280)
        self.assertEqual(info["height"], 720)
        self.assertEqual(info["sample_rate"], 48000)
        self.assertEqual(info["channels"], 2)
        self.assertEqual(info["duration_s"], 2.5)
        self.assertEqual(probe.call_args.kwargs.get("timeout"), 4)

    def test_corrupt_file_returns_error_without_raising(self) -> None:
        proc = _completed(returncode=1, stderr="Invalid data found when processing input\n")
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "junk.mp4"
            media.write_bytes(b"xxxx")
            with patch.object(ff, "run_ffprobe", return_value=proc):
                info = ff.probe_media(media)
        self.assertFalse(info["ok"])
        self.assertIn("Invalid data found", info["error"])

    def test_invalid_json_is_safe(self) -> None:
        proc = _completed(stdout="{not-json")
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "clip.mp4"
            media.write_bytes(b"xxxx")
            with patch.object(ff, "run_ffprobe", return_value=proc):
                info = ff.probe_media(media)
        self.assertFalse(info["ok"])
        self.assertIn("invalid JSON", info["error"])

    def test_missing_ffprobe_is_safe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "clip.mp4"
            media.write_bytes(b"xxxx")
            with patch.object(ff, "run_ffprobe", side_effect=FileNotFoundError("ffprobe was not found")):
                info = ff.probe_media(media)
        self.assertFalse(info["ok"])
        self.assertTrue(info["error"])

    @unittest.skipUnless(shutil_which_ffmpeg(), "ffmpeg is required for the live fallback probe")
    def test_missing_ffprobe_falls_back_to_ffmpeg_for_a_real_clip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "tray.mp4"
            ff.check_call(
                [
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=red:s=160x90:d=1.000:r=15",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-an",
                    str(media),
                ],
                timeout=20,
            )
            with patch.object(ff, "run_ffprobe", side_effect=FileNotFoundError("ffprobe was not found")):
                info = ff.probe_media(media, timeout=20)
        self.assertTrue(info["ok"], info)
        self.assertTrue(info["has_video"])
        self.assertFalse(info["has_audio"])
        self.assertEqual(info["video_codec"], "h264")
        self.assertEqual(info["width"], 160)
        self.assertEqual(info["height"], 90)
        self.assertGreater(info["duration_s"] or 0, 0.9)

    @unittest.skipUnless(shutil_which_ffmpeg(), "ffmpeg is required for the live probe")
    def test_live_probe_reads_generated_wav(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / "tone.wav"
            ff.check_call(
                [
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:duration=0.3",
                    "-ac",
                    "1",
                    "-ar",
                    "48000",
                    str(wav),
                ],
                timeout=20,
            )
            info = ff.probe_media(wav, timeout=20)
            self.assertTrue(info["ok"], info)
            self.assertTrue(info["has_audio"])
            self.assertFalse(info["has_video"])
            self.assertEqual(info["sample_rate"], 48000)
            self.assertEqual(info["channels"], 1)
            self.assertGreater(info["duration_s"] or 0, 0.2)
            wav.unlink()
            self.assertFalse(wav.exists())


class DiagnoseCollectTests(unittest.TestCase):
    def test_collect_diagnostics_reports_required_keys_without_secrets(self) -> None:
        secret = "super-secret-google-tts-key-do-not-leak"
        fake_ffmpeg = {
            "found": True,
            "path": "ffmpeg",
            "version": "ffmpeg version test",
            "error": None,
        }
        listing_encoders = " V..... libx264\n A..... aac\n A..... pcm_s16le\n"
        listing_filters = " ... loudnorm          A->A       EBU R128 loudness normalization\n"
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"
            with patch.dict(
                os.environ,
                {
                    "VF_OUT": str(out_dir),
                    "VF_TTS": "google",
                    "VF_GOOGLE_TTS_KEY": secret,
                },
            ), patch("ff.ffmpeg_exe", return_value="ffmpeg"), patch(
                "ff.ffprobe_exe", return_value="ffprobe",
            ), patch.object(diagnose, "_tool_version", return_value=fake_ffmpeg), patch.object(
                diagnose, "_ffmpeg_listing", side_effect=[listing_encoders, listing_filters],
            ):
                payload = diagnose.collect_diagnostics()
            blob = json.dumps(payload)
            self.assertNotIn(secret, blob)
            self.assertEqual(payload["python"]["platform"], sys.platform)
            self.assertTrue(payload["ffmpeg"]["encoders"]["libx264"])
            self.assertTrue(payload["ffmpeg"]["encoders"]["aac"])
            self.assertTrue(payload["ffmpeg"]["encoders"]["pcm_s16le"])
            self.assertTrue(payload["ffmpeg"]["filters"]["loudnorm"])
            self.assertTrue(payload["pillow"]["available"])
            self.assertTrue(payload["fonts"]["en"])
            self.assertTrue(payload["fonts"]["zh"])
            self.assertTrue(payload["fonts"]["zh_hk"])
            self.assertIn("available", payload["manim"])
            self.assertFalse(payload["manim"]["imported"])
            self.assertEqual(payload["tts"]["backend"], "google")
            self.assertTrue(payload["tts"]["google_credentials_present"])
            self.assertTrue(payload["output"]["writable"])
            self.assertIsInstance(payload["output"]["disk_free_bytes"], int)
            self.assertNotIn("manim", sys.modules)

    def test_collect_diagnostics_does_not_import_manim_by_default(self) -> None:
        before = "manim" in sys.modules
        with patch.object(diagnose, "_module_available", return_value=True), patch.dict(
            os.environ, {"VF_OUT": tempfile.gettempdir()},
        ), patch("ff.ffmpeg_exe", side_effect=FileNotFoundError("missing")), patch(
            "ff.ffprobe_exe", side_effect=FileNotFoundError("missing"),
        ):
            payload = diagnose.collect_diagnostics()
        self.assertTrue(payload["manim"]["available"])
        self.assertFalse(payload["manim"]["imported"])
        if not before:
            self.assertNotIn("manim", sys.modules)

    def test_json_cli_prints_object_and_skips_probe_png(self) -> None:
        fake = {"ok": True, "python": {"platform": sys.platform}}
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"
            with patch.object(diagnose, "collect_diagnostics", return_value=fake), patch.dict(
                os.environ, {"VF_OUT": str(out_dir)},
            ), redirect_stdout(buf):
                diagnose.main(["--json"])
            self.assertFalse((out_dir / "cjk_probe.png").exists())
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["ok"], True)

    def test_human_main_without_cli_args_keeps_legacy_lines(self) -> None:
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lessons = root / "lessons"
            lessons.mkdir()
            out_dir = root / "out"
            with patch.object(diagnose, "LESSONS", lessons), patch.dict(
                os.environ, {"VF_OUT": str(out_dir)},
            ), redirect_stdout(buf):
                diagnose.main()
            probe = out_dir / "cjk_probe.png"
            self.assertTrue(probe.is_file())
            probe.unlink()
        text = buf.getvalue()
        self.assertIn("platform:", text)
        self.assertIn("latin   :", text)
        self.assertIn("cjk     :", text)
        self.assertIn("probe   :", text)

    def test_google_credentials_are_boolean_only(self) -> None:
        secret = "another-secret-value-xyz"
        with patch.dict(os.environ, {"VF_GOOGLE_TTS_KEY": secret}, clear=False):
            self.assertTrue(diagnose.google_tts_credentials_present())
        env = {key: value for key, value in os.environ.items() if key not in diagnose._GOOGLE_KEY_ENV}
        with patch.dict(os.environ, env, clear=True), patch.object(
            diagnose, "_google_key_file_present", return_value=False,
        ):
            self.assertFalse(diagnose.google_tts_credentials_present())


class ProbeDurationCompatTests(unittest.TestCase):
    def test_probe_duration_timeout_still_raises_runtimeerror(self) -> None:
        timeout = subprocess.TimeoutExpired(cmd=["ffmpeg", "-i", "clip.mp3"], timeout=7)
        with patch.object(ff, "ffmpeg_exe", return_value="ffmpeg"), patch.object(
            ff.subprocess, "run", side_effect=timeout,
        ) as run:
            with self.assertRaises(RuntimeError) as raised:
                ff.probe_duration(Path("clip.mp3"), timeout=7)
        self.assertIn("ffmpeg timed out after 7s", str(raised.exception))
        self.assertEqual(run.call_args.kwargs.get("timeout"), 7)
