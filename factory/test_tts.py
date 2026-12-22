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
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mux import CAP_TIME_WORDS, holds_for_pages
from tts import (
    GOOGLE_TTS_BETA_URL,
    GOOGLE_TTS_URL,
    _save_google,
    google_ssml_with_marks,
    load_word_times,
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
            for name in ("VF_TTS", "VF_GOOGLE_TTS_KEY", "VF_VOICE_EN")
        }
        os.environ["VF_TTS"] = "google"
        os.environ["VF_GOOGLE_TTS_KEY"] = "test-key-not-real"
        os.environ.pop("VF_VOICE_EN", None)

    def tearDown(self) -> None:
        for name, value in self._env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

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


if __name__ == "__main__":
    unittest.main()
