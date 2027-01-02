#!/usr/bin/env python3
"""Offline Google TTS timepoint tests. No live synthesis or network."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mux import CAP_TIME_WORDS, holds_for_pages
from tts import (
    GOOGLE_TTS_BETA_URL,
    GOOGLE_TTS_URL,
    _google_plain_payload,
    _reset_google_tts_runtime,
    _save_google,
    _speech_key,
    google_ssml_with_marks,
    google_tts_auth_headers,
    is_google_chirp3_voice,
    load_word_times,
    tts_backend,
    voice_for,
    word_times_desired,
    words_from_google_timepoints,
    words_sidecar,
)


AUDIO = b"ID3" + b"\x00" * 300
AUDIO_B64 = base64.b64encode(AUDIO).decode("ascii")


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _timepoints_for(text: str) -> list[dict]:
    marked = google_ssml_with_marks(text)
    assert marked is not None
    _ssml, tokens = marked
    rows = []
    t = 0.10
    for index, _token in enumerate(tokens):
        rows.append({"markName": f"w{index}", "timeSeconds": round(t, 3)})
        t += 0.25
    rows.append({"markName": "vfend", "timeSeconds": round(t, 3)})
    return rows


class GoogleTimepoints(unittest.TestCase):
    def setUp(self) -> None:
        self._env = {
            name: os.environ.get(name)
            for name in (
                "VF_TTS",
                "VF_GOOGLE_TTS_KEY",
                "GOOGLE_API_KEY",
                "GOOGLE_CLOUD_API_KEY",
                "VF_GOOGLE_TTS_CREDENTIALS",
                "GOOGLE_APPLICATION_CREDENTIALS",
                "VF_VOICE_EN",
                "VF_VOICE_ZH",
                "VF_VOICE_ZH_CN",
                "VF_VOICE_ZH_HK",
                "VF_CHIRP3_SPEAKER",
                "VF_TTS_RATE",
                "VF_TTS_PITCH",
            )
        }
        os.environ["VF_TTS"] = "google"
        os.environ["VF_GOOGLE_TTS_KEY"] = "test-key-not-real"
        for name in (
            "GOOGLE_API_KEY",
            "GOOGLE_CLOUD_API_KEY",
            "VF_GOOGLE_TTS_CREDENTIALS",
            "GOOGLE_APPLICATION_CREDENTIALS",
            "VF_VOICE_EN",
            "VF_VOICE_ZH",
            "VF_VOICE_ZH_CN",
            "VF_VOICE_ZH_HK",
            "VF_CHIRP3_SPEAKER",
            "VF_TTS_RATE",
            "VF_TTS_PITCH",
        ):
            os.environ.pop(name, None)
        _reset_google_tts_runtime()

    def tearDown(self) -> None:
        for name, value in self._env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        _reset_google_tts_runtime()

    def _save(self, text: str, dest: Path, handler) -> list[dict]:
        calls: list[dict] = []

        def fake_urlopen(req, timeout=60):  # noqa: ARG001
            payload = json.loads(req.data.decode("utf-8"))
            calls.append({"url": req.full_url, "payload": payload})
            return handler(req, payload, calls)

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            asyncio.run(_save_google(text, "en-US-Neural2-D", dest, "en"))
        return calls

    def test_ssml_marks_share_one_synthesize_request(self) -> None:
        text = "The mean is the total."
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "hook.mp3"

            def handler(req, payload, calls):
                self.assertEqual(req.full_url, GOOGLE_TTS_BETA_URL)
                self.assertEqual(payload["enableTimePointing"], ["SSML_MARK"])
                self.assertIn("<mark name=\"w0\"/>", payload["input"]["ssml"])
                self.assertNotIn("text", payload["input"])
                return _FakeResponse({
                    "audioContent": AUDIO_B64,
                    "timepoints": _timepoints_for(text),
                })

            calls = self._save(text, dest, handler)
            self.assertEqual(len(calls), 1)
            self.assertEqual(dest.read_bytes(), AUDIO)
            loaded = load_word_times(dest)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded[0]["text"], "The")
            payload = json.loads(words_sidecar(dest).read_text(encoding="utf-8"))
            self.assertEqual(payload["backend"], "google")
            pages = ["The mean", "is the total."]
            holds, how = holds_for_pages(2.0, pages, loaded)
            self.assertEqual(how, CAP_TIME_WORDS)
            self.assertAlmostEqual(sum(holds), 2.0)

    def test_missing_timepoints_keep_audio_without_a_second_request(self) -> None:
        text = "The mean is the total."
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "hook.mp3"

            def handler(req, payload, calls):
                return _FakeResponse({"audioContent": AUDIO_B64})

            calls = self._save(text, dest, handler)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["url"], GOOGLE_TTS_BETA_URL)
            self.assertEqual(dest.read_bytes(), AUDIO)
            self.assertFalse(words_sidecar(dest).exists())
            self.assertIsNone(load_word_times(dest))

    def test_rejected_marks_fall_back_to_plain_synthesis(self) -> None:
        text = "The mean is the total."
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "hook.mp3"

            def handler(req, payload, calls):
                if req.full_url == GOOGLE_TTS_BETA_URL:
                    raise urllib.error.HTTPError(
                        req.full_url,
                        400,
                        "Bad Request",
                        hdrs=None,
                        fp=io.BytesIO(
                            b'{"error":{"message":"This voice does not support SSML mark timepoints"}}'
                        ),
                    )
                self.assertEqual(req.full_url, GOOGLE_TTS_URL)
                self.assertEqual(payload["input"], {"text": text})
                self.assertNotIn("enableTimePointing", payload)
                return _FakeResponse({"audioContent": AUDIO_B64})

            calls = self._save(text, dest, handler)
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0]["url"], GOOGLE_TTS_BETA_URL)
            self.assertEqual(calls[1]["url"], GOOGLE_TTS_URL)
            self.assertEqual(dest.read_bytes(), AUDIO)
            self.assertIsNone(load_word_times(dest))

    def test_studio_voice_skips_marks_and_uses_one_plain_request(self) -> None:
        text = "The mean is the total."
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "hook.mp3"
            calls: list[str] = []

            def fake_urlopen(req, timeout=60):  # noqa: ARG001
                calls.append(req.full_url)
                payload = json.loads(req.data.decode("utf-8"))
                self.assertEqual(payload["input"], {"text": text})
                return _FakeResponse({"audioContent": AUDIO_B64})

            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                asyncio.run(_save_google(text, "en-US-Studio-O", dest, "en"))
            self.assertEqual(calls, [GOOGLE_TTS_URL])
            self.assertEqual(dest.read_bytes(), AUDIO)
            self.assertIsNone(load_word_times(dest))

    def test_timepoint_parser_requires_every_mark(self) -> None:
        words = words_from_google_timepoints(
            ["The", "mean"],
            [{"markName": "w0", "timeSeconds": 0.1}],
        )
        self.assertIsNone(words)
        parsed = words_from_google_timepoints(
            ["The", "mean"],
            [
                {"markName": "w0", "timeSeconds": 0.1},
                {"markName": "w1", "timeSeconds": 0.4},
                {"markName": "vfend", "timeSeconds": 0.8},
            ],
        )
        self.assertEqual(
            parsed,
            [
                {"text": "The", "start": 0.1, "end": 0.4},
                {"text": "mean", "start": 0.4, "end": 0.8},
            ],
        )


class _FakeGoogleCreds:
    load_calls = 0
    instances: list[_FakeGoogleCreds] = []

    def __init__(self) -> None:
        self.token = None
        self.valid = False
        self.expired = True
        self.refresh_calls = 0
        _FakeGoogleCreds.instances.append(self)

    def refresh(self, request) -> None:  # noqa: ARG002
        self.refresh_calls += 1
        self.token = "ya29.fake-oauth-token-do-not-leak"
        self.valid = True
        self.expired = False

    @classmethod
    def from_service_account_file(cls, path, scopes=None):  # noqa: ARG003
        cls.load_calls += 1
        if scopes != ["https://www.googleapis.com/auth/cloud-platform"]:
            raise AssertionError("unexpected oauth scopes")
        return cls()


class _FakeGoogleRequest:
    pass


def _install_fake_google_auth():
    _FakeGoogleCreds.load_calls = 0
    _FakeGoogleCreds.instances = []
    fake_sa = type("service_account", (), {"Credentials": _FakeGoogleCreds})
    return patch(
        "tts._google_auth_modules",
        return_value=(fake_sa, _FakeGoogleRequest),
    )


class Chirp3AndServiceAccount(unittest.TestCase):
    def setUp(self) -> None:
        self._env = {
            name: os.environ.get(name)
            for name in (
                "VF_TTS",
                "VF_GOOGLE_TTS_KEY",
                "GOOGLE_API_KEY",
                "GOOGLE_CLOUD_API_KEY",
                "VF_GOOGLE_TTS_CREDENTIALS",
                "GOOGLE_APPLICATION_CREDENTIALS",
                "VF_VOICE_EN",
                "VF_VOICE_ZH",
                "VF_VOICE_ZH_CN",
                "VF_VOICE_ZH_HK",
                "VF_CHIRP3_SPEAKER",
                "VF_TTS_RATE",
                "VF_TTS_PITCH",
            )
        }
        os.environ["VF_TTS"] = "google"
        os.environ["VF_GOOGLE_TTS_KEY"] = "test-key-not-real"
        for name in (
            "GOOGLE_API_KEY",
            "GOOGLE_CLOUD_API_KEY",
            "VF_GOOGLE_TTS_CREDENTIALS",
            "GOOGLE_APPLICATION_CREDENTIALS",
            "VF_VOICE_EN",
            "VF_VOICE_ZH",
            "VF_VOICE_ZH_CN",
            "VF_VOICE_ZH_HK",
            "VF_CHIRP3_SPEAKER",
            "VF_TTS_RATE",
            "VF_TTS_PITCH",
        ):
            os.environ.pop(name, None)
        _reset_google_tts_runtime()

    def tearDown(self) -> None:
        for name, value in self._env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        _reset_google_tts_runtime()

    def test_chirp3_aliases_keep_google_backend_and_default_voices(self) -> None:
        for alias in ("google-chirp3", "chirp3", "google-chirp3-hd", "chirp3-hd"):
            with self.subTest(alias=alias):
                os.environ["VF_TTS"] = alias
                self.assertEqual(tts_backend(), "google")
                self.assertEqual(voice_for("en"), "en-GB-Chirp3-HD-Aoede")
                self.assertEqual(voice_for("zh"), "cmn-CN-Chirp3-HD-Aoede")
                self.assertEqual(voice_for("zh_cn"), "cmn-CN-Chirp3-HD-Aoede")
                self.assertEqual(voice_for("zh_hk"), "yue-HK-Chirp3-HD-Aoede")

    def test_chirp3_speaker_and_voice_overrides(self) -> None:
        os.environ["VF_TTS"] = "google-chirp3"
        os.environ["VF_CHIRP3_SPEAKER"] = "kore"
        self.assertEqual(voice_for("en"), "en-GB-Chirp3-HD-Kore")
        self.assertEqual(voice_for("zh_cn"), "cmn-CN-Chirp3-HD-Kore")
        self.assertEqual(voice_for("zh_hk"), "yue-HK-Chirp3-HD-Kore")
        os.environ["VF_CHIRP3_SPEAKER"] = "SULAFAT"
        self.assertEqual(voice_for("en"), "en-GB-Chirp3-HD-Sulafat")
        os.environ["VF_VOICE_EN"] = "en-GB-Chirp3-HD-Aoede"
        os.environ["VF_VOICE_ZH_CN"] = "cmn-CN-Chirp3-HD-Aoede"
        os.environ["VF_VOICE_ZH_HK"] = "yue-HK-Chirp3-HD-Aoede"
        self.assertEqual(voice_for("en"), "en-GB-Chirp3-HD-Aoede")
        self.assertEqual(voice_for("zh"), "cmn-CN-Chirp3-HD-Aoede")
        self.assertEqual(voice_for("zh_hk"), "yue-HK-Chirp3-HD-Aoede")

    def test_google_and_edge_defaults_stay_backward_compatible(self) -> None:
        os.environ["VF_TTS"] = "google"
        self.assertEqual(tts_backend(), "google")
        self.assertEqual(voice_for("en"), "en-US-Neural2-D")
        self.assertEqual(voice_for("zh"), "cmn-CN-Neural2-C")
        self.assertEqual(voice_for("zh_hk"), "yue-HK-Neural2-D")
        os.environ["VF_TTS"] = "edge"
        self.assertEqual(tts_backend(), "edge")
        self.assertEqual(voice_for("en"), "en-US-GuyNeural")
        self.assertEqual(voice_for("zh"), "zh-CN-YunxiNeural")
        self.assertEqual(voice_for("zh_hk"), "zh-HK-WanLungNeural")

    def test_chirp3_payload_omits_pitch_and_default_rate(self) -> None:
        self.assertTrue(is_google_chirp3_voice("en-GB-Chirp3-HD-Aoede"))
        self.assertTrue(is_google_chirp3_voice("YUE-HK-CHIRP-3-HD-Kore"))
        self.assertFalse(is_google_chirp3_voice("en-US-Neural2-D"))
        payload = _google_plain_payload("Hello", "en-GB-Chirp3-HD-Aoede", "en")
        audio = payload["audioConfig"]
        self.assertEqual(audio["audioEncoding"], "MP3")
        self.assertNotIn("pitch", audio)
        self.assertNotIn("speakingRate", audio)
        os.environ["VF_TTS_RATE"] = "+10%"
        faster = _google_plain_payload("Hello", "en-GB-Chirp3-HD-Aoede", "en")
        self.assertEqual(faster["audioConfig"]["speakingRate"], 1.1)
        self.assertNotIn("pitch", faster["audioConfig"])
        neural = _google_plain_payload("Hello", "en-US-Neural2-D", "en")
        self.assertIn("pitch", neural["audioConfig"])
        self.assertIn("speakingRate", neural["audioConfig"])

    def test_chirp3_skips_marks_and_uses_one_plain_request(self) -> None:
        os.environ["VF_TTS"] = "google-chirp3"
        self.assertFalse(word_times_desired("en"))
        text = "The mean is the total."
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "hook.mp3"
            calls: list[dict] = []

            def fake_urlopen(req, timeout=60):  # noqa: ARG001
                payload = json.loads(req.data.decode("utf-8"))
                calls.append({"url": req.full_url, "payload": payload})
                self.assertEqual(payload["input"], {"text": text})
                self.assertNotIn("enableTimePointing", payload)
                self.assertNotIn("pitch", payload["audioConfig"])
                self.assertEqual(req.get_header("X-goog-api-key"), "test-key-not-real")
                return _FakeResponse({"audioContent": AUDIO_B64})

            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                asyncio.run(_save_google(text, "en-GB-Chirp3-HD-Aoede", dest, "en"))
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["url"], GOOGLE_TTS_URL)
            self.assertEqual(dest.read_bytes(), AUDIO)
            self.assertIsNone(load_word_times(dest))

    def test_chirp3_falls_back_from_v1_to_v1beta1(self) -> None:
        os.environ["VF_TTS"] = "google-chirp3"
        text = "The mean is the total."
        voice = "yue-HK-Chirp3-HD-Aoede"
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "hook.mp3"
            dest2 = Path(td) / "hook2.mp3"
            calls: list[str] = []

            def fake_urlopen(req, timeout=60):  # noqa: ARG001
                calls.append(req.full_url)
                if req.full_url == GOOGLE_TTS_URL:
                    raise urllib.error.HTTPError(
                        req.full_url,
                        400,
                        "Bad Request",
                        hdrs=None,
                        fp=io.BytesIO(b'{"error":{"message":"voice not found"}}'),
                    )
                self.assertEqual(req.full_url, GOOGLE_TTS_BETA_URL)
                return _FakeResponse({"audioContent": AUDIO_B64})

            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                asyncio.run(_save_google(text, voice, dest, "zh_hk"))
                asyncio.run(_save_google(text, voice, dest2, "zh_hk"))
            self.assertEqual(calls, [GOOGLE_TTS_URL, GOOGLE_TTS_BETA_URL, GOOGLE_TTS_BETA_URL])
            self.assertEqual(dest.read_bytes(), AUDIO)
            self.assertEqual(dest2.read_bytes(), AUDIO)

    def test_service_account_bearer_auth_and_token_cache(self) -> None:
        secret_token = "ya29.fake-oauth-token-do-not-leak"
        with tempfile.TemporaryDirectory() as td:
            creds_path = Path(td) / "sa.json"
            creds_path.write_text("{}", encoding="utf-8")
            os.environ.pop("VF_GOOGLE_TTS_KEY", None)
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(creds_path)
            dest = Path(td) / "hook.mp3"
            headers_seen: list[str] = []

            def fake_urlopen(req, timeout=60):  # noqa: ARG001
                headers_seen.append(req.get_header("Authorization") or "")
                self.assertIsNone(req.get_header("X-goog-api-key"))
                return _FakeResponse({
                    "audioContent": AUDIO_B64,
                    "timepoints": _timepoints_for("Hello there."),
                })

            with _install_fake_google_auth(), patch(
                "urllib.request.urlopen", side_effect=fake_urlopen
            ):
                asyncio.run(_save_google("Hello there.", "en-US-Neural2-D", dest, "en"))
                first = google_tts_auth_headers()
                second = google_tts_auth_headers()
                creds = _FakeGoogleCreds.instances[0]
                self.assertEqual(first, {"Authorization": f"Bearer {secret_token}"})
                self.assertEqual(second, first)
                self.assertEqual(_FakeGoogleCreds.load_calls, 1)
                self.assertEqual(creds.refresh_calls, 1)
                creds.valid = False
                creds.expired = True
                creds.token = None
                refreshed = google_tts_auth_headers()
            self.assertEqual(refreshed["Authorization"], f"Bearer {secret_token}")
            self.assertEqual(creds.refresh_calls, 2)
            self.assertTrue(headers_seen)
            self.assertTrue(all(item == f"Bearer {secret_token}" for item in headers_seen))

            creds.valid = False
            creds.expired = True
            creds.token = None
            tokens: list[str] = []

            def worker() -> None:
                tokens.append(google_tts_auth_headers()["Authorization"])

            _reset_google_tts_runtime()
            with _install_fake_google_auth():
                threads = [threading.Thread(target=worker) for _ in range(4)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()
                self.assertEqual(tokens, [f"Bearer {secret_token}"] * 4)
                self.assertEqual(_FakeGoogleCreds.load_calls, 1)
                self.assertEqual(_FakeGoogleCreds.instances[0].refresh_calls, 1)

    def test_explicit_vf_credentials_beat_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            creds_path = Path(td) / "sa.json"
            creds_path.write_text("{}", encoding="utf-8")
            os.environ["VF_GOOGLE_TTS_KEY"] = "test-key-not-real"
            os.environ["VF_GOOGLE_TTS_CREDENTIALS"] = str(creds_path)
            with _install_fake_google_auth():
                headers = google_tts_auth_headers()
            self.assertIn("Authorization", headers)
            self.assertNotIn("X-Goog-Api-Key", headers)

    def test_api_key_beats_google_application_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            creds_path = Path(td) / "sa.json"
            creds_path.write_text("{}", encoding="utf-8")
            os.environ["VF_GOOGLE_TTS_KEY"] = "test-key-not-real"
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(creds_path)
            headers = google_tts_auth_headers()
            self.assertEqual(headers, {"X-Goog-Api-Key": "test-key-not-real"})

    def test_missing_google_auth_is_actionable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            creds_path = Path(td) / "sa.json"
            creds_path.write_text("{}", encoding="utf-8")
            os.environ.pop("VF_GOOGLE_TTS_KEY", None)
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(creds_path)
            blocked = {
                "google": None,
                "google.oauth2": None,
                "google.auth": None,
                "google.auth.transport": None,
                "google.auth.transport.requests": None,
            }
            with patch.dict(sys.modules, blocked):
                with self.assertRaises(RuntimeError) as raised:
                    google_tts_auth_headers()
            message = str(raised.exception)
            self.assertIn("pip install google-auth", message)
            self.assertNotIn(str(creds_path), message)
            self.assertNotIn("ya29.", message)

    def test_speech_key_changes_with_chirp3_voice(self) -> None:
        os.environ["VF_TTS"] = "edge"
        edge_key = _speech_key("Hello there.", "en")
        os.environ["VF_TTS"] = "google"
        neural_key = _speech_key("Hello there.", "en")
        os.environ["VF_TTS"] = "google-chirp3"
        aoede_key = _speech_key("Hello there.", "en")
        os.environ["VF_CHIRP3_SPEAKER"] = "Kore"
        kore_key = _speech_key("Hello there.", "en")
        self.assertNotEqual(edge_key, aoede_key)
        self.assertNotEqual(neural_key, aoede_key)
        self.assertNotEqual(aoede_key, kore_key)
        os.environ["VF_CHIRP3_SPEAKER"] = "Aoede"
        self.assertEqual(_speech_key("Hello there.", "en"), aoede_key)


if __name__ == "__main__":
    unittest.main()
