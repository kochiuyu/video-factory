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
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in diagnose._GOOGLE_KEY_ENV and key not in diagnose._GOOGLE_SA_ENV
        }
        with patch.dict(os.environ, env, clear=True), patch.object(
            diagnose, "_google_key_file_present", return_value=False,
        ), patch.object(diagnose, "_google_sa_credentials_present", return_value=False):
            self.assertFalse(diagnose.google_tts_credentials_present())

    def test_service_account_credentials_are_boolean_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            creds = Path(tmp) / "sa.json"
            creds.write_text('{"private_key":"do-not-leak-sa-secret"}', encoding="utf-8")
            env = {
                key: value
                for key, value in os.environ.items()
                if key not in diagnose._GOOGLE_KEY_ENV and key not in diagnose._GOOGLE_SA_ENV
            }
            env["GOOGLE_APPLICATION_CREDENTIALS"] = str(creds)
            env["VF_TTS"] = "google-chirp3"
            with patch.dict(os.environ, env, clear=True), patch.object(
                diagnose, "_google_key_file_present", return_value=False,
            ):
                self.assertTrue(diagnose.google_tts_credentials_present())
                self.assertEqual(diagnose._tts_backend_name(), "google")
                payload = {
                    "present": diagnose.google_tts_credentials_present(),
                    "backend": diagnose._tts_backend_name(),
                }
            blob = json.dumps(payload)
            self.assertNotIn(str(creds), blob)
            self.assertNotIn("do-not-leak-sa-secret", blob)
            self.assertIs(payload["present"], True)

            env["VF_GOOGLE_TTS_CREDENTIALS"] = str(creds)
            env.pop("GOOGLE_APPLICATION_CREDENTIALS", None)
            with patch.dict(os.environ, env, clear=True), patch.object(
                diagnose, "_google_key_file_present", return_value=False,
            ):
                self.assertTrue(diagnose.google_tts_credentials_present())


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


class ReplaceFileAtomicityTests(unittest.TestCase):
    def test_missing_src_preserves_dest(self) -> None:
        import paths

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / "keep.mp4"
            dest.write_bytes(b"original")
            with self.assertRaises(FileNotFoundError):
                paths.replace_file(root / "missing.mp4", dest)
            self.assertEqual(dest.read_bytes(), b"original")

    def test_same_file_is_noop(self) -> None:
        import paths

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "same.mp4"
            dest.write_bytes(b"data")
            self.assertEqual(paths.replace_file(dest, dest), dest)
            self.assertEqual(dest.read_bytes(), b"data")

    def test_repeated_permission_error_never_unlinks_dest(self) -> None:
        import paths

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src.mp4"
            dest = root / "dest.mp4"
            src.write_bytes(b"new")
            dest.write_bytes(b"old")
            with patch.object(paths.os, "replace", side_effect=PermissionError("locked")), patch.object(
                paths.time, "sleep"
            ):
                with self.assertRaises(PermissionError):
                    paths.replace_file(src, dest, attempts=3)
            self.assertEqual(dest.read_bytes(), b"old")
            self.assertEqual(src.read_bytes(), b"new")

    def test_exdev_stages_sibling_temp_and_replaces(self) -> None:
        import errno
        import paths

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src.mp4"
            dest = root / "dest.mp4"
            src.write_bytes(b"new-bytes")
            dest.write_bytes(b"old-bytes")
            real_replace = os.replace
            calls = []

            def fake_replace(a, b):
                calls.append((Path(a), Path(b)))
                if len(calls) == 1:
                    raise OSError(errno.EXDEV, "cross-device link")
                return real_replace(a, b)

            with patch.object(paths.os, "replace", side_effect=fake_replace):
                paths.replace_file(src, dest, attempts=2)
            self.assertEqual(dest.read_bytes(), b"new-bytes")
            self.assertFalse(src.exists())
            self.assertEqual(calls[1][0].parent, dest.parent)


class ProbeGeometryTests(unittest.TestCase):
    def test_ffprobe_applies_rotation_and_sar(self) -> None:
        payload = {
            "streams": [{
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1080,
                "height": 1920,
                "sample_aspect_ratio": "1:1",
                "side_data_list": [{"rotation": -90}],
                "duration": "1.000",
            }],
            "format": {"duration": "1.000"},
        }
        proc = _completed(stdout=json.dumps(payload))
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "rot.mp4"
            media.write_bytes(b"x")
            with patch.object(ff, "run_ffprobe", return_value=proc):
                info = ff.probe_media(media)
        self.assertEqual((info["width"], info["height"]), (1920, 1080))

        payload_sar = {
            "streams": [{
                "codec_type": "video",
                "codec_name": "h264",
                "width": 720,
                "height": 480,
                "sample_aspect_ratio": "4:3",
                "tags": {"rotate": "90"},
                "duration": "1.000",
            }],
            "format": {"duration": "1.000"},
        }
        proc_sar = _completed(stdout=json.dumps(payload_sar))
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "sar.mp4"
            media.write_bytes(b"x")
            with patch.object(ff, "run_ffprobe", return_value=proc_sar):
                info_sar = ff.probe_media(media)
        self.assertEqual((info_sar["width"], info_sar["height"]), (480, 960))

    def test_ffmpeg_fallback_applies_rotation_and_skips_attached_pic(self) -> None:
        sample = (
            "Input #0, mov,mp4, from 'phone.mp4':\n"
            "  Duration: 00:00:02.00, start: 0.000000, bitrate: 1000 kb/s\n"
            "  Stream #0:0[0x1]: Video: mjpeg, yuvj420p, 300x300 (attached pic)\n"
            "  Stream #0:1[0x2]: Video: h264, yuv420p, 1920x1080 [SAR 1:1 DAR 16:9], 30 fps\n"
            "    Side data:\n"
            "      displaymatrix: rotation of -90.00 degrees\n"
            "  Stream #0:2[0x3]: Audio: aac, 48000 Hz, stereo\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "phone.mp4"
            media.write_bytes(b"x")
            with patch.object(ff, "run_ffprobe", side_effect=FileNotFoundError("no ffprobe")), patch.object(
                ff, "_ffmpeg_info", return_value=sample
            ):
                info = ff.probe_media(media)
        self.assertTrue(info["ok"])
        self.assertEqual(info["video_codec"], "h264")
        self.assertEqual((info["width"], info["height"]), (1080, 1920))
        self.assertTrue(info["has_audio"])

    def test_wav_probe_duration_uses_stdlib_fast_path_without_ffprobe(self) -> None:
        import wave

        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "tone.wav"
            with wave.open(str(wav_path), "wb") as handle:
                handle.setnchannels(1)
                handle.setsampwidth(2)
                handle.setframerate(8000)
                handle.writeframes(b"\x00\x00" * 2000)
            with (
                patch.object(ff, "run_ffprobe", side_effect=AssertionError("should not call ffprobe")),
                patch.object(ff, "run", side_effect=AssertionError("should not call ffmpeg")),
            ):
                dur = ff.probe_duration(wav_path)
        self.assertAlmostEqual(dur, 0.25, places=4)

    def test_diagnose_main_import_manim_prints_status_in_human_mode(self) -> None:
        buf = io.StringIO()
        with (
            patch.object(diagnose, "cjk_regular", return_value="MockCJK.ttf"),
            patch.object(diagnose, "latin_regular", return_value="MockLatin.ttf"),
            patch.object(diagnose, "extra_cjk", return_value=""),
            patch.object(diagnose, "face_paths", return_value=[]),
            patch.object(diagnose, "bundled_cjk", return_value=""),
            patch.object(diagnose, "bundled_latin", return_value=""),
            patch.object(diagnose, "fonts_dir", return_value=""),
            patch.object(diagnose, "caption_font_name", return_value="Arial"),
            patch.object(diagnose, "write_probe", return_value=Path("probe.png")),
            patch.object(diagnose, "char_ok", return_value=True),
            patch.object(diagnose, "lesson_yaml_paths", return_value=[]),
            patch.object(
                diagnose,
                "_manim_info",
                return_value={"imported": True, "version": "0.18.1"},
            ) as manim_mock,
            redirect_stdout(buf),
        ):
            diagnose.main(["--import-manim"])
        manim_mock.assert_called_once_with(import_manim=True)
        self.assertIn("manim   : ok (0.18.1)", buf.getvalue())

