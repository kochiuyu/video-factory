#!/usr/bin/env python3
"""TTS backends.

Default is Microsoft Edge neural voices via edge-tts.
Google Cloud TTS is selected with VF_TTS=google. VF_TTS=google-chirp3
(and the aliases chirp3, google-chirp3-hd, chirp3-hd) uses the same Google
backend with Chirp 3: HD voices.

Edge writes ``<beat>.mp3.words.json`` beside each MP3: word start/end in
seconds. Caption timing prefers that file and falls back to speech-weight
when it is missing or does not match the cards.

Google writes the same sidecar when the synthesize response includes SSML
mark timepoints. Those marks ride on the same request as the MP3, so the
paid character count stays one synthesis. A voice or endpoint that rejects
marks, or a response with no usable timepoints, keeps the MP3 and leaves
caption timing on speech-weight.

A cached Google MP3 is still reused when ``.words.json`` is missing, so a
rebuild does not spend another paid synthesis. ``synthesize_lesson`` records
that cache hit as sidecar status ``missing_on_cache_hit`` and prints a
warning. ``check_sidecar_status`` lets callers surface the same outcome.
Set ``VF_TTS_STRICT_SIDECAR=1`` to refuse that silent reuse without
resynthesizing; pass ``--force-tts`` when a new Google take is wanted.

``measure_wav_silence`` reports leading and trailing silence on 16-bit PCM
WAV narration. It is read-only and does not change duration contracts.

Edge voices can be overridden:
  VF_VOICE_EN=en-US-GuyNeural
  VF_VOICE_ZH=zh-CN-YunxiNeural
  VF_VOICE_ZH_CN=zh-CN-YunxiNeural
  VF_VOICE_ZH_HK=zh-HK-WanLungNeural

Google Cloud TTS:
  VF_TTS=google
  VF_GOOGLE_TTS_KEY=<API key>   (or GOOGLE_API_KEY)
  VF_VOICE_EN=en-US-Neural2-D
  VF_VOICE_ZH_CN=cmn-CN-Neural2-C
  VF_VOICE_ZH_HK=yue-HK-Neural2-D

Google Chirp 3: HD:
  VF_TTS=google-chirp3
  VF_CHIRP3_SPEAKER=Aoede   (or Sulafat, Kore)
  VF_VOICE_EN=en-GB-Chirp3-HD-Aoede
  VF_VOICE_ZH_CN=cmn-CN-Chirp3-HD-Aoede
  VF_VOICE_ZH_HK=yue-HK-Chirp3-HD-Aoede

Google auth precedence:
  1. VF_GOOGLE_TTS_CREDENTIALS (service-account JSON path), if set
  2. API key: VF_GOOGLE_TTS_KEY, GOOGLE_API_KEY, GOOGLE_CLOUD_API_KEY, or key file
  3. GOOGLE_APPLICATION_CREDENTIALS (service-account JSON path)
Service-account auth needs ``pip install google-auth``. Tokens are cached
and refreshed under a lock; secret values are never logged.
"""

from __future__ import annotations

import array
import asyncio
import base64
import json
import math
import os
import struct  # noqa: F401
import sys
import threading
import time
import urllib.error
import urllib.request
import wave
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from cache import digest_obj, stamp_ok, write_mark
from ff import audio_ok
from langs import beat_text, script_langs
from paths import replace_file

_EDGE_PATCH_LOCK = threading.Lock()
_EDGE_PATCHED = False
_REJECTED_MARK_VOICES: ContextVar[set[str] | None] = ContextVar("vf_tts_rejected_mark_voices", default=None)
_GOOGLE_AUTH_LOCK = threading.Lock()
_GOOGLE_SA_CREDS: Any = None
_GOOGLE_SA_CREDS_PATH = ""
_CHIRP3_BETA_LOCK = threading.Lock()
_CHIRP3_BETA_VOICES: set[str] = set()

TTS_TRIES = max(1, int(os.environ.get("VF_TTS_TRIES", "4")))
TTS_WAIT = float(os.environ.get("VF_TTS_WAIT", "2"))
TTS_CALL_TIMEOUT = float(os.environ.get("VF_TTS_TIMEOUT", "75"))

GOOGLE_TTS_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
GOOGLE_TTS_BETA_URL = "https://texttospeech.googleapis.com/v1beta1/text:synthesize"
GOOGLE_INPUT_LIMIT = 5000
GOOGLE_MARK_END = "vfend"
GOOGLE_WORD_BACKENDS = frozenset({"edge", "google"})
# Studio / Chirp / Gemini / Journey voices reject or ignore <mark>.
_GOOGLE_NO_MARK_FAMILIES = ("studio", "chirp", "gemini", "journey")
GOOGLE_VOICES = {
    "en": "en-US-Neural2-D",
    "zh": "cmn-CN-Neural2-C",
    "zh_cn": "cmn-CN-Neural2-C",
    "zh_hk": "yue-HK-Neural2-D",
}
GOOGLE_CHIRP3_VOICES = {
    "en": "en-GB-Chirp3-HD-{speaker}",
    "zh": "cmn-CN-Chirp3-HD-{speaker}",
    "zh_cn": "cmn-CN-Chirp3-HD-{speaker}",
    "zh_hk": "yue-HK-Chirp3-HD-{speaker}",
}
GOOGLE_TTS_ALIASES = frozenset({
    "google",
    "gcloud",
    "google-cloud",
    "gcp",
    "google-chirp3",
    "chirp3",
    "google-chirp3-hd",
    "chirp3-hd",
})
GOOGLE_CHIRP3_ALIASES = frozenset({
    "google-chirp3",
    "chirp3",
    "google-chirp3-hd",
    "chirp3-hd",
})
_CHIRP3_SPEAKERS = {
    "aoede": "Aoede",
    "sulafat": "Sulafat",
    "kore": "Kore",
}
GOOGLE_OAUTH_SCOPE = "https://www.googleapis.com/auth/cloud-platform"


def tts_backend() -> str:
    raw = os.environ.get("VF_TTS", "edge").strip().lower()
    if raw in GOOGLE_TTS_ALIASES:
        return "google"
    if raw in {"edge-then-google", "edge+google", "fallback"}:
        return "edge-then-google"
    return "edge"


def google_chirp3_preset() -> bool:
    """True when VF_TTS selects the Chirp 3: HD Google preset."""
    raw = os.environ.get("VF_TTS", "edge").strip().lower()
    return raw in GOOGLE_CHIRP3_ALIASES


def is_google_chirp3_voice(voice: str) -> bool:
    """True when ``voice`` is a Chirp 3 / Chirp3 family name."""
    name = (voice or "").strip().lower()
    return "chirp3" in name or "chirp-3" in name


def chirp3_speaker() -> str:
    """Speaker suffix for the Chirp 3: HD preset. Defaults to Aoede."""
    raw = (os.environ.get("VF_CHIRP3_SPEAKER") or "").strip()
    if not raw:
        return "Aoede"
    mapped = _CHIRP3_SPEAKERS.get(raw.lower())
    if mapped:
        return mapped
    return raw[:1].upper() + raw[1:].lower()


def _chirp3_voice(language: str) -> str:
    speaker = chirp3_speaker()
    if language == "zh_hk":
        template = GOOGLE_CHIRP3_VOICES["zh_hk"]
    elif language.startswith("zh"):
        template = GOOGLE_CHIRP3_VOICES["zh"]
    else:
        template = GOOGLE_CHIRP3_VOICES["en"]
    return template.format(speaker=speaker)


def tts_jobs() -> int:
    raw = os.environ.get("VF_TTS_JOBS", "3")
    try:
        n = int(str(raw).strip() or "3")
    except ValueError:
        n = 3
    return max(1, min(n, 4))


def google_api_key() -> str:
    key = _read_google_key()
    if not key:
        looked = (
            "VF_GOOGLE_TTS_KEY, GOOGLE_API_KEY, GOOGLE_CLOUD_API_KEY, "
            "a .env in the video-factory root, or secrets/google-tts-key.txt"
        )
        raise RuntimeError(
            "Google Cloud TTS is selected but no API key was found. "
            f"Looked in: {looked}. "
            "An API key is not the same as a service-account JSON. "
            "Create a key in Google Cloud Console, enable Cloud Text-to-Speech, "
            "then put the key in one of those places and restart the console."
        )
    return key


def _env_or_dotenv(name: str) -> str:
    val = (os.environ.get(name) or "").strip()
    if val:
        return val
    _load_dotenv()
    return (os.environ.get(name) or "").strip()


def google_sa_credentials_path() -> str:
    """Configured service-account JSON path, or empty. Never logs the path."""
    explicit = _env_or_dotenv("VF_GOOGLE_TTS_CREDENTIALS")
    if explicit:
        return explicit
    return _env_or_dotenv("GOOGLE_APPLICATION_CREDENTIALS")


def _google_sa_path_for_auth() -> str:
    """Service-account path chosen by the documented auth precedence."""
    explicit = _env_or_dotenv("VF_GOOGLE_TTS_CREDENTIALS")
    if explicit:
        return explicit
    if _read_google_key():
        return ""
    return _env_or_dotenv("GOOGLE_APPLICATION_CREDENTIALS")


def _google_auth_modules() -> tuple[Any, Any]:
    try:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account
    except ImportError as exc:
        raise RuntimeError(
            "Google Cloud TTS service-account JSON is configured but google-auth "
            "is not installed. Install it with: pip install google-auth"
        ) from exc
    return service_account, Request


def _reset_google_tts_runtime() -> None:
    """Clear cached OAuth credentials and Chirp 3 endpoint fallbacks."""
    global _GOOGLE_SA_CREDS, _GOOGLE_SA_CREDS_PATH
    with _GOOGLE_AUTH_LOCK:
        _GOOGLE_SA_CREDS = None
        _GOOGLE_SA_CREDS_PATH = ""
    with _CHIRP3_BETA_LOCK:
        _CHIRP3_BETA_VOICES.clear()


def _google_bearer_token(path: str) -> str:
    """Return a cached Cloud Platform Bearer token for the JSON at ``path``."""
    global _GOOGLE_SA_CREDS, _GOOGLE_SA_CREDS_PATH
    service_account, request_cls = _google_auth_modules()
    with _GOOGLE_AUTH_LOCK:
        if _GOOGLE_SA_CREDS is None or _GOOGLE_SA_CREDS_PATH != path:
            try:
                creds = service_account.Credentials.from_service_account_file(
                    path,
                    scopes=[GOOGLE_OAUTH_SCOPE],
                )
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "Google Cloud TTS could not load the service-account credentials."
                ) from exc
            _GOOGLE_SA_CREDS = creds
            _GOOGLE_SA_CREDS_PATH = path
        creds = _GOOGLE_SA_CREDS
        needs_refresh = (
            creds is None
            or not getattr(creds, "valid", False)
            or bool(getattr(creds, "expired", False))
            or not getattr(creds, "token", None)
        )
        if needs_refresh:
            if creds is None:
                raise RuntimeError(
                    "Google Cloud TTS could not load the service-account credentials."
                )
            try:
                creds.refresh(request_cls())
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    "Google Cloud TTS could not refresh the service-account OAuth token."
                ) from exc
        token = str(getattr(creds, "token", "") or "")
        if not token:
            raise RuntimeError(
                "Google Cloud TTS could not obtain an OAuth token from the service-account credentials."
            )
        return token


def google_tts_auth_headers() -> dict[str, str]:
    """Auth headers for Google TTS. API key or Bearer token; never logged."""
    sa_path = _google_sa_path_for_auth()
    if sa_path:
        return {"Authorization": f"Bearer {_google_bearer_token(sa_path)}"}
    key = _read_google_key()
    if key:
        return {"X-Goog-Api-Key": key}
    raise RuntimeError(
        "Google Cloud TTS is selected but no credentials were found. "
        "Set VF_GOOGLE_TTS_CREDENTIALS or GOOGLE_APPLICATION_CREDENTIALS to a "
        "service-account JSON path, or set VF_GOOGLE_TTS_KEY, GOOGLE_API_KEY, "
        "GOOGLE_CLOUD_API_KEY, a .env in the video-factory root, or "
        "secrets/google-tts-key.txt. Restart the console after you set credentials."
    )


def require_google_tts_credentials() -> None:
    """Raise when Google TTS cannot authenticate. Does not mint a token."""
    sa_path = _google_sa_path_for_auth()
    if sa_path:
        _google_auth_modules()
        try:
            present = Path(sa_path).is_file()
        except OSError:
            present = False
        if not present:
            raise RuntimeError(
                "Google Cloud TTS is selected but the service-account JSON file was not found."
            )
        return
    if _read_google_key():
        return
    raise RuntimeError(
        "Google Cloud TTS is selected but no credentials were found. "
        "Set VF_GOOGLE_TTS_CREDENTIALS or GOOGLE_APPLICATION_CREDENTIALS to a "
        "service-account JSON path, or set VF_GOOGLE_TTS_KEY, GOOGLE_API_KEY, "
        "GOOGLE_CLOUD_API_KEY, a .env in the video-factory root, or "
        "secrets/google-tts-key.txt. Restart the console after you set credentials."
    )


def _read_google_key() -> str:
    for name in ("VF_GOOGLE_TTS_KEY", "GOOGLE_API_KEY", "GOOGLE_CLOUD_API_KEY"):
        val = (os.environ.get(name) or "").strip()
        if val:
            return val
    _load_dotenv()
    for name in ("VF_GOOGLE_TTS_KEY", "GOOGLE_API_KEY", "GOOGLE_CLOUD_API_KEY"):
        val = (os.environ.get(name) or "").strip()
        if val:
            return val
    for path in _key_file_candidates():
        try:
            text = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if text:
            return text.splitlines()[0].strip().strip('"').strip("'")
    return ""


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _key_file_candidates() -> list[Path]:
    named = (os.environ.get("VF_GOOGLE_TTS_KEY_FILE") or "").strip()
    root = _project_root()
    paths = []
    if named:
        paths.append(Path(named))
    paths.extend([
        root / "secrets" / "google-tts-key.txt",
        root / ".google-tts-key",
        root / "google-tts-key.txt",
    ])
    return paths


def _load_dotenv() -> None:
    path = _project_root() / ".env"
    if not path.is_file():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def voice_for(language: str) -> str:
    backend = tts_backend()
    chirp3 = google_chirp3_preset()
    if language == "zh_hk":
        env = os.environ.get("VF_VOICE_ZH_HK")
        if env:
            return env
        if chirp3:
            return _chirp3_voice(language)
        return GOOGLE_VOICES["zh_hk"] if backend == "google" else "zh-HK-WanLungNeural"
    if language.startswith("zh"):
        env = os.environ.get("VF_VOICE_ZH_CN") or os.environ.get("VF_VOICE_ZH")
        if env:
            return env
        if chirp3:
            return _chirp3_voice(language)
        return GOOGLE_VOICES["zh"] if backend == "google" else "zh-CN-YunxiNeural"
    env = os.environ.get("VF_VOICE_EN")
    if env:
        return env
    if chirp3:
        return _chirp3_voice(language)
    return GOOGLE_VOICES["en"] if backend == "google" else "en-US-GuyNeural"


def language_code_for(language: str, voice: str) -> str:
    if voice and "-" in voice:
        parts = voice.split("-")
        if len(parts) >= 2:
            return f"{parts[0]}-{parts[1]}"
    if language == "zh_hk":
        return "yue-HK"
    if language.startswith("zh"):
        return "cmn-CN"
    return "en-US"


def tts_rate() -> str:
    return os.environ.get("VF_TTS_RATE", "+0%")


def tts_volume() -> str:
    return os.environ.get("VF_TTS_VOLUME", "+0%")


def tts_pitch() -> str:
    return os.environ.get("VF_TTS_PITCH", "+0Hz")


def _speaking_rate() -> float:
    raw = tts_rate().strip().rstrip("%")
    try:
        pct = float(raw)
    except ValueError:
        return 1.0
    return max(0.25, min(4.0, 1.0 + pct / 100.0))


def _pitch_semitones() -> float:
    raw = tts_pitch().strip().lower().rstrip("hz")
    try:
        hz = float(raw)
    except ValueError:
        return 0.0
    # Rough map: Edge pitch is in Hz; Google expects semitones.
    return max(-20.0, min(20.0, hz / 10.0))


def _volume_gain_db() -> float:
    raw = tts_volume().strip().rstrip("%")
    try:
        pct = float(raw)
    except ValueError:
        return 0.0
    if abs(pct) < 1e-6:
        return 0.0
    ratio = 1.0 + pct / 100.0
    if ratio <= 0.0:
        return -96.0
    return max(-96.0, min(16.0, round(20.0 * math.log10(ratio), 3)))


# Edge WordBoundary offset/duration are in 100 ns ticks.
EDGE_TICKS_PER_SECOND = 10_000_000


def words_sidecar(audio: Path) -> Path:
    """Word times for audio/en/beat.mp3 live at audio/en/beat.mp3.words.json."""
    return audio.with_name(audio.name + ".words.json")


def word_times_required() -> bool:
    """Edge speech is not reusable without the sidecar.

    Google reuses an MP3 with or without timepoints so an older cache is not
    re-synthesized. When a Google sidecar is present, caption timing uses it.
    """
    return tts_backend() == "edge"


SIDECAR_PRESENT = "present"
SIDECAR_MISSING_ON_CACHE_HIT = "missing_on_cache_hit"
SIDECAR_GENERATED = "generated"
SIDECAR_NOT_SUPPORTED = "not_supported"
SIDECAR_STATUSES = frozenset({
    SIDECAR_PRESENT,
    SIDECAR_MISSING_ON_CACHE_HIT,
    SIDECAR_GENERATED,
    SIDECAR_NOT_SUPPORTED,
})
_STRICT_SIDECAR_ON = {"1", "true", "yes", "on"}
PCM_FULL_SCALE = 32768.0
MOSTLY_SILENT_MIN_S = 0.05


@dataclass(frozen=True)
class SilenceDiagnostics:
    """Read-only leading/trailing silence for one PCM WAV."""

    duration_s: float
    leading_silence_s: float
    trailing_silence_s: float
    peak_dbfs: float
    is_mostly_silent: bool

    def as_dict(self) -> dict[str, float | bool]:
        return {
            "duration_s": self.duration_s,
            "leading_silence_s": self.leading_silence_s,
            "trailing_silence_s": self.trailing_silence_s,
            "peak_dbfs": self.peak_dbfs,
            "is_mostly_silent": self.is_mostly_silent,
        }


@dataclass(frozen=True)
class TtsBeatOutcome:
    """One beat's TTS result: backend, cache, sidecar, optional silence."""

    language: str
    beat_id: str
    path: str
    backend: str
    cache_hit: bool
    sidecar_status: str
    warning: str | None = None
    silence: SilenceDiagnostics | None = None

    def as_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "language": self.language,
            "beat_id": self.beat_id,
            "path": self.path,
            "backend": self.backend,
            "cache_hit": self.cache_hit,
            "sidecar_status": self.sidecar_status,
            "warning": self.warning,
            "silence": None if self.silence is None else self.silence.as_dict(),
        }
        return payload


_LAST_TTS_OUTCOMES: list[TtsBeatOutcome] = []


def last_tts_outcomes() -> list[TtsBeatOutcome]:
    """Per-beat outcomes from the most recent ``synthesize_lesson`` call."""
    return list(_LAST_TTS_OUTCOMES)


def tts_strict_sidecar() -> bool:
    """True when ``VF_TTS_STRICT_SIDECAR`` asks to refuse a silent sidecar miss."""
    raw = (os.environ.get("VF_TTS_STRICT_SIDECAR") or "").strip().lower()
    return raw in _STRICT_SIDECAR_ON


def word_times_desired(language: str = "en") -> bool:
    """True when caption alignment can use a word-time sidecar for this voice.

    Edge always wants the sidecar. Google wants it when the selected voice
    accepts SSML marks. This does not change cache reuse: a Google MP3 with a
    missing sidecar is still reused unless speech is overwritten.
    """
    backend = tts_backend()
    if backend == "google":
        return google_voice_supports_marks(voice_for(language))
    return True


def check_sidecar_status(
    audio: Path,
    *,
    cache_hit: bool = False,
    language: str = "en",
) -> str:
    """Sidecar outcome for one MP3 without synthesizing or rewriting audio.

    Returns ``present``, ``missing_on_cache_hit``, ``generated``, or
    ``not_supported``. Pass ``cache_hit=True`` after a cache reuse so a missing
    Google sidecar is reported instead of treated as a fresh take.
    """
    if words_sidecar_ok(audio):
        return SIDECAR_PRESENT if cache_hit else SIDECAR_GENERATED
    if not word_times_desired(language):
        return SIDECAR_NOT_SUPPORTED
    if cache_hit:
        return SIDECAR_MISSING_ON_CACHE_HIT
    return SIDECAR_NOT_SUPPORTED


def _sidecar_warning(language: str, beat_id: str, status: str) -> str | None:
    if status != SIDECAR_MISSING_ON_CACHE_HIT:
        return None
    return (
        f"tts: sidecar {status} {language}/{beat_id}; "
        "cached audio reused without resynthesis"
    )


def _record_tts_outcome(
    language: str,
    beat_id: str,
    dest: Path,
    *,
    cache_hit: bool,
    sidecar_status: str,
    warning: str | None = None,
    silence: SilenceDiagnostics | None = None,
) -> TtsBeatOutcome:
    outcome = TtsBeatOutcome(
        language=language,
        beat_id=beat_id,
        path=str(dest),
        backend=tts_backend(),
        cache_hit=cache_hit,
        sidecar_status=sidecar_status,
        warning=warning,
        silence=silence,
    )
    _LAST_TTS_OUTCOMES.append(outcome)
    return outcome


def _dbfs_from_peak(peak: int) -> float:
    if peak <= 0:
        return float("-inf")
    return 20.0 * math.log10(peak / PCM_FULL_SCALE)


def measure_wav_silence(
    wav_path: Path | str,
    threshold_dbfs: float = -50.0,
) -> SilenceDiagnostics:
    """Measure leading/trailing silence on a 16-bit PCM WAV.

    Uses the stdlib ``wave`` reader and ``struct`` unpacking so the helper
    stays available on Python 3.13, where ``audioop`` is gone. The file is
    only read: duration and samples are left unchanged. The WAV handle is
    closed before this returns.
    """
    path = Path(wav_path)
    with wave.open(str(path), "rb") as wav:
        channels = wav.getnchannels()
        sampwidth = wav.getsampwidth()
        rate = wav.getframerate()
        nframes = wav.getnframes()
        comptype = wav.getcomptype()
        raw = wav.readframes(nframes)
    if comptype not in {"NONE", "not compressed"}:
        raise ValueError(f"WAV is not uncompressed PCM: {path}")
    if sampwidth != 2:
        raise ValueError(f"WAV is not 16-bit PCM: {path}")
    if channels < 1 or rate <= 0:
        raise ValueError(f"WAV has an unusable format: {path}")
    duration_s = nframes / float(rate)
    if nframes <= 0 or not raw:
        return SilenceDiagnostics(
            duration_s=duration_s,
            leading_silence_s=duration_s,
            trailing_silence_s=duration_s,
            peak_dbfs=float("-inf"),
            is_mostly_silent=True,
        )
    expected = nframes * channels
    nbytes = expected * 2
    if len(raw) < nbytes:
        raise ValueError(f"WAV PCM data is truncated: {path}")
    samples = array.array("h")
    samples.frombytes(raw[:nbytes])
    if sys.byteorder != "little":
        samples.byteswap()
    limit = PCM_FULL_SCALE * math.pow(10.0, float(threshold_dbfs) / 20.0)
    peak = max(-min(samples), max(samples))
    peak_dbfs = _dbfs_from_peak(peak)
    if peak <= limit:
        return SilenceDiagnostics(
            duration_s=duration_s,
            leading_silence_s=duration_s,
            trailing_silence_s=duration_s,
            peak_dbfs=peak_dbfs,
            is_mostly_silent=True,
        )
    leading = 0
    trailing = 0
    if channels == 1:
        while leading < nframes and abs(samples[leading]) <= limit:
            leading += 1
        while trailing < nframes and abs(samples[nframes - 1 - trailing]) <= limit:
            trailing += 1
    else:
        while leading < nframes:
            base = leading * channels
            if any(abs(samples[base + ch]) > limit for ch in range(channels)):
                break
            leading += 1
        while trailing < nframes:
            base = (nframes - 1 - trailing) * channels
            if any(abs(samples[base + ch]) > limit for ch in range(channels)):
                break
            trailing += 1
    leading_s = leading / float(rate)
    trailing_s = trailing / float(rate)
    spoken_s = max(0.0, duration_s - leading_s - trailing_s)
    mostly = peak_dbfs <= float(threshold_dbfs) or spoken_s < MOSTLY_SILENT_MIN_S
    return SilenceDiagnostics(
        duration_s=duration_s,
        leading_silence_s=leading_s,
        trailing_silence_s=trailing_s,
        peak_dbfs=peak_dbfs,
        is_mostly_silent=mostly,
    )


def words_from_edge_ndjson(path: Path) -> list[dict]:
    """Normalize edge-tts WordBoundary NDJSON into seconds."""
    words: list[dict] = []
    if not path.is_file():
        return words
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        row = json.loads(raw)
        if not isinstance(row, dict) or row.get("type") != "WordBoundary":
            continue
        start = round(float(row["offset"]) / EDGE_TICKS_PER_SECOND, 3)
        end = round(start + float(row["duration"]) / EDGE_TICKS_PER_SECOND, 3)
        words.append({"text": str(row.get("text") or ""), "start": start, "end": end})
    return words


def write_words_sidecar(audio: Path, words: list[dict], backend: str = "edge") -> Path:
    dest = words_sidecar(audio)
    payload = {
        "words": [
            {
                "text": str(word.get("text") or ""),
                "start": round(float(word["start"]), 3),
                "end": round(float(word["end"]), 3),
            }
            for word in words
        ],
        "backend": backend,
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.name}.{os.getpid()}.tmp.json")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return replace_file(tmp, dest)


def _load_words_payload(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("backend") not in GOOGLE_WORD_BACKENDS:
        return None
    words = data.get("words")
    if not isinstance(words, list):
        return None
    for word in words:
        if not isinstance(word, dict):
            return None
        if "text" not in word or "start" not in word or "end" not in word:
            return None
        try:
            float(word["start"])
            float(word["end"])
        except (TypeError, ValueError):
            return None
    return data


def words_sidecar_ok(audio: Path) -> bool:
    return _load_words_payload(words_sidecar(audio)) is not None


def load_word_times(audio: Path) -> list[dict] | None:
    """Word timings for this MP3, or None when the sidecar is missing or unusable."""
    data = _load_words_payload(words_sidecar(audio))
    if data is None:
        return None
    return [
        {"text": str(word["text"]), "start": float(word["start"]), "end": float(word["end"])}
        for word in data["words"]
    ]


def _ensure_edge_wss_patched():
    global _EDGE_PATCHED
    import edge_tts
    import edge_tts.communicate as edge_communicate
    import edge_tts.constants as edge_constants

    if not _EDGE_PATCHED:
        with _EDGE_PATCH_LOCK:
            if not _EDGE_PATCHED:
                token = getattr(edge_constants, "TRUSTED_CLIENT_TOKEN", "6A5AA1D4EAFF4E9FB37E23D68491D6F4")
                new_wss = (
                    "wss://api.msedgeservices.com/tts/cognitiveservices/websocket/v1"
                    f"?Ocp-Apim-Subscription-Key={token}"
                )
                # communicate.py binds WSS_URL at import time, so patching constants alone
                # leaves the old host in the request that actually gets sent.
                edge_constants.WSS_URL = new_wss
                edge_communicate.WSS_URL = new_wss
                _EDGE_PATCHED = True
                print("tts: using api.msedgeservices.com")
    return edge_tts


async def _save_edge(text: str, voice: str, dest: Path) -> None:
    edge_tts = _ensure_edge_wss_patched()

    dest.parent.mkdir(parents=True, exist_ok=True)
    meta = dest.with_name(dest.name + ".boundary.ndjson")
    try:
        comm = edge_tts.Communicate(
            text,
            voice,
            rate=tts_rate(),
            volume=tts_volume(),
            pitch=tts_pitch(),
            boundary="WordBoundary",
        )
        await comm.save(str(dest), str(meta))
        words = words_from_edge_ndjson(meta)
        write_words_sidecar(dest, words)
    finally:
        try:
            meta.unlink(missing_ok=True)
        except OSError:
            pass


def _is_cjk_char(ch: str) -> bool:
    return "\u4e00" <= ch <= "\u9fff"


def google_mark_tokens(text: str) -> list[tuple[int, str]]:
    """Spoken tokens that receive an SSML mark, as (start index, token text)."""
    body = text or ""
    out: list[tuple[int, str]] = []
    i, n = 0, len(body)
    while i < n:
        ch = body[i]
        if ch.isspace() or (not ch.isalnum() and not _is_cjk_char(ch)):
            i += 1
            continue
        if _is_cjk_char(ch):
            out.append((i, ch))
            i += 1
            continue
        j = i + 1
        while j < n and not body[j].isspace() and not _is_cjk_char(body[j]):
            j += 1
        token = body[i:j]
        if any(c.isalnum() for c in token):
            out.append((i, token))
        i = j
    return out


def google_ssml_with_marks(text: str) -> tuple[str, list[str]] | None:
    """SSML with one mark per spoken token, or None when marks cannot be used."""
    tokens = google_mark_tokens(text)
    if not tokens:
        return None
    parts = ["<speak>"]
    cursor = 0
    words: list[str] = []
    for index, (start, token) in enumerate(tokens):
        parts.append(xml_escape(text[cursor:start]))
        parts.append(f'<mark name="w{index}"/>')
        words.append(token)
        cursor = start
    parts.append(xml_escape(text[cursor:]))
    parts.append(f'<mark name="{GOOGLE_MARK_END}"/>')
    parts.append("</speak>")
    ssml = "".join(parts)
    if len(ssml.encode("utf-8")) > GOOGLE_INPUT_LIMIT:
        return None
    return ssml, words


def google_voice_supports_marks(voice: str) -> bool:
    name = (voice or "").strip().lower()
    return bool(name) and not any(family in name for family in _GOOGLE_NO_MARK_FAMILIES)


def words_from_google_timepoints(words: list[str], timepoints: object) -> list[dict] | None:
    """Turn SSML mark timepoints into the Edge sidecar word list."""
    if not words or not isinstance(timepoints, list) or not timepoints:
        return None
    by_name: dict[str, float] = {}
    for row in timepoints:
        if not isinstance(row, dict):
            continue
        name = str(row.get("markName") or row.get("mark_name") or "")
        raw = row.get("timeSeconds", row.get("time_seconds"))
        if raw is None:
            continue
        try:
            stamp = float(raw)
        except (TypeError, ValueError):
            continue
        if name and stamp >= 0:
            by_name[name] = stamp
    starts: list[float] = []
    for index in range(len(words)):
        key = f"w{index}"
        if key not in by_name:
            return None
        starts.append(by_name[key])
    if any(starts[i] + 1e-6 < starts[i - 1] for i in range(1, len(starts))):
        return None
    end_audio = by_name.get(GOOGLE_MARK_END)
    out: list[dict] = []
    for index, word in enumerate(words):
        start = starts[index]
        if index + 1 < len(starts):
            end = starts[index + 1]
        elif end_audio is not None and end_audio >= start:
            end = end_audio
        else:
            end = start + 0.12
        if end < start:
            return None
        out.append({"text": word, "start": round(start, 3), "end": round(end, 3)})
    return out


def _google_plain_payload(text: str, voice: str, language: str) -> dict:
    audio_config: dict[str, object] = {
        "audioEncoding": "MP3",
    }
    rate = _speaking_rate()
    if is_google_chirp3_voice(voice):
        if abs(rate - 1.0) > 1e-9:
            audio_config["speakingRate"] = rate
    else:
        audio_config["speakingRate"] = rate
        audio_config["pitch"] = _pitch_semitones()
    gain_db = _volume_gain_db()
    if abs(gain_db) > 1e-6:
        audio_config["volumeGainDb"] = gain_db
    return {
        "input": {"text": text},
        "voice": {
            "languageCode": language_code_for(language, voice),
            "name": voice,
        },
        "audioConfig": audio_config,
    }


def _google_marked_payload(ssml: str, voice: str, language: str) -> dict:
    payload = _google_plain_payload("", voice, language)
    payload["input"] = {"ssml": ssml}
    payload["enableTimePointing"] = ["SSML_MARK"]
    return payload


def _google_error_rejects_marks(code: int, detail: str) -> bool:
    if code == 404:
        return True
    text = (detail or "").lower()
    hints = (
        "ssml",
        "<mark",
        "mark>",
        "timepoint",
        "time pointing",
        "enabletimepointing",
        "ssml_mark",
    )
    return any(hint in text for hint in hints)


def _google_http_code(exc: Exception) -> int:
    detail = str(exc)
    if "HTTP " not in detail:
        return 0
    try:
        return int(detail.split("HTTP ", 1)[1].split(":", 1)[0])
    except ValueError:
        return 0


def _chirp3_prefers_beta(voice: str) -> bool:
    with _CHIRP3_BETA_LOCK:
        return voice in _CHIRP3_BETA_VOICES


def _remember_chirp3_beta(voice: str) -> None:
    with _CHIRP3_BETA_LOCK:
        _CHIRP3_BETA_VOICES.add(voice)


def _google_post(url: str, payload: dict, auth: dict[str, str] | str) -> dict:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    if isinstance(auth, str):
        headers["X-Goog-Api-Key"] = auth
    else:
        headers.update(auth)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TTS_CALL_TIMEOUT) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Google Cloud TTS HTTP {exc.code}: {detail[:400]}") from exc
    if not isinstance(body, dict):
        raise RuntimeError("Google Cloud TTS returned a non-object response")
    return body


def _google_plain_synthesize(text: str, voice: str, language: str, auth: dict[str, str] | str) -> dict:
    payload = _google_plain_payload(text, voice, language)
    url = GOOGLE_TTS_URL
    if is_google_chirp3_voice(voice) and _chirp3_prefers_beta(voice):
        url = GOOGLE_TTS_BETA_URL
    try:
        return _google_post(url, payload, auth)
    except RuntimeError as exc:
        if (
            url == GOOGLE_TTS_URL
            and is_google_chirp3_voice(voice)
            and _google_http_code(exc) in {400, 404}
        ):
            _remember_chirp3_beta(voice)
            return _google_post(GOOGLE_TTS_BETA_URL, payload, auth)
        raise


def _google_audio_bytes(body: dict) -> bytes:
    audio = body.get("audioContent")
    if not audio:
        raise RuntimeError("Google Cloud TTS returned no audioContent")
    return base64.b64decode(audio)


class _GoogleMarksRejected(RuntimeError):
    """The marked synthesize request failed before any audio was billed."""


def _google_synthesize(
    text: str,
    voice: str,
    language: str,
    auth: dict[str, str] | str,
) -> tuple[bytes, list[dict] | None]:
    """One paid synthesis. Marks share that request when the voice allows it."""
    rejected = _REJECTED_MARK_VOICES.get()
    marked = None
    if google_voice_supports_marks(voice) and (rejected is None or voice not in rejected):
        marked = google_ssml_with_marks(text)
    if marked is not None:
        ssml, tokens = marked
        try:
            body = _google_post(
                GOOGLE_TTS_BETA_URL,
                _google_marked_payload(ssml, voice, language),
                auth,
            )
        except RuntimeError as exc:
            if _google_error_rejects_marks(_google_http_code(exc), str(exc)):
                raise _GoogleMarksRejected(str(exc)) from exc
            raise
        audio = _google_audio_bytes(body)
        words = words_from_google_timepoints(tokens, body.get("timepoints"))
        return audio, words
    body = _google_plain_synthesize(text, voice, language, auth)
    return _google_audio_bytes(body), None


async def _save_google(text: str, voice: str, dest: Path, language: str) -> None:
    auth = google_tts_auth_headers()
    dest.parent.mkdir(parents=True, exist_ok=True)

    def _call() -> tuple[bytes, list[dict] | None]:
        try:
            return _google_synthesize(text, voice, language, auth)
        except _GoogleMarksRejected as exc:
            rejected = _REJECTED_MARK_VOICES.get()
            if rejected is not None:
                rejected.add(voice)
            print(f"tts: Google SSML marks unavailable ({exc}); plain synthesis")
            body = _google_plain_synthesize(text, voice, language, auth)
            return _google_audio_bytes(body), None

    audio, words = await asyncio.to_thread(_call)
    dest.write_bytes(audio)
    side = words_sidecar(dest)
    if words:
        write_words_sidecar(dest, words, backend="google")
    else:
        try:
            side.unlink(missing_ok=True)
        except OSError:
            pass


async def _save(text: str, voice: str, dest: Path, language: str = "en") -> None:
    backend = tts_backend()
    if backend == "google":
        await _save_google(text, voice, dest, language)
        return
    if backend == "edge-then-google":
        try:
            await _save_edge(text, voice, dest)
            return
        except Exception as exc:  # noqa: BLE001
            print(f"tts: Edge failed ({type(exc).__name__}); trying Google")
            google_voice = _google_voice(language)
            await _save_google(text, google_voice, dest, language)
            return
    await _save_edge(text, voice, dest)


def _google_voice(language: str) -> str:
    if language == "zh_hk":
        return os.environ.get("VF_VOICE_ZH_HK_GOOGLE") or GOOGLE_VOICES["zh_hk"]
    if language.startswith("zh"):
        return os.environ.get("VF_VOICE_ZH_CN_GOOGLE") or GOOGLE_VOICES["zh"]
    return os.environ.get("VF_VOICE_EN_GOOGLE") or GOOGLE_VOICES["en"]


def _is_non_retryable_tts_error(exc: Exception) -> bool:
    if not isinstance(exc, RuntimeError):
        return False
    msg = str(exc)
    if "no API key was found" in msg or "no credentials were found" in msg:
        return True
    if "google-auth is not installed" in msg:
        return True
    if "service-account JSON file was not found" in msg:
        return True
    return any(code in msg for code in ("Google Cloud TTS HTTP 400:", "Google Cloud TTS HTTP 401:", "Google Cloud TTS HTTP 403:"))


def _tmp_mp3(dest: Path, attempt: int) -> Path:
    return dest.with_name(f"{dest.stem}.{os.getpid()}.{attempt}.part.mp3")


def _drop_tmp(path: Path) -> None:
    for extra in (path, words_sidecar(path), path.with_name(path.name + ".boundary.ndjson")):
        try:
            extra.unlink(missing_ok=True)
        except OSError:
            pass


def _commit_audio(tmp: Path, dest: Path) -> Path:
    """Move the MP3 into place, and the word sidecar with it.

    A take with no sidecar drops any previous timings before the new audio
    replaces the old file.
    """
    side_tmp = words_sidecar(tmp)
    side_dest = words_sidecar(dest)
    if side_tmp.is_file():
        replace_file(side_tmp, side_dest)
    else:
        try:
            side_dest.unlink(missing_ok=True)
        except OSError:
            pass
    return replace_file(tmp, dest)


def synthesize(text: str, language: str, dest: Path) -> Path:
    voice = voice_for(language)
    last: Exception | None = None
    for attempt in range(1, TTS_TRIES + 1):
        tmp = _tmp_mp3(dest, attempt)
        try:
            _drop_tmp(tmp)
            asyncio.run(asyncio.wait_for(_save(text, voice, tmp, language), TTS_CALL_TIMEOUT))
            if not tmp.exists() or tmp.stat().st_size < 256:
                raise RuntimeError(f"TTS produced no audio: {dest}")
            return _commit_audio(tmp, dest)
        except Exception as exc:  # noqa: BLE001
            last = exc
            _drop_tmp(tmp)
            if _is_non_retryable_tts_error(exc):
                break
            print(f"tts retry {attempt}/{TTS_TRIES} {language} {dest.stem}: {type(exc).__name__}")
            if attempt < TTS_TRIES:
                time.sleep(TTS_WAIT * attempt)
    raise RuntimeError(_fail_message(last)) from last


def _speech_payload(text: str, lang: str) -> dict:
    payload = {
        "backend": tts_backend(),
        "text": text,
        "voice": voice_for(lang),
        "rate": tts_rate(),
        "volume": tts_volume(),
        "pitch": tts_pitch(),
    }
    if word_times_required():
        payload["timestamps"] = "edge-words"
    return payload


def _speech_key(text: str, lang: str) -> str:
    return digest_obj(_speech_payload(text, lang))


def _reuse_speech(dest: Path, key: str) -> bool:
    if not dest.exists() or not stamp_ok(dest, key) or not audio_ok(dest):
        return False
    if word_times_required() and not words_sidecar_ok(dest):
        return False
    return True


def _fail_message(last: Exception | None) -> str:
    if tts_backend() == "google":
        return (
            "Google Cloud TTS failed. Check VF_GOOGLE_TTS_KEY or "
            "GOOGLE_APPLICATION_CREDENTIALS / VF_GOOGLE_TTS_CREDENTIALS, that the "
            "Text-to-Speech API is enabled, and that the voice name is valid. "
            f"Last error: {last}"
        )
    return (
        "Speech service refused the connection (403). "
        "Microsoft moved the Edge TTS host in October 2026; "
        "the factory now points at api.msedgeservices.com. "
        "If this still fails, wait a minute and rebuild without Regenerate speech, "
        f"or set VF_TTS=google. Last error: {last}"
    )


async def _save_with_retries(text: str, lang: str, dest: Path) -> Path:
    voice = voice_for(lang)
    last: Exception | None = None
    for attempt in range(1, TTS_TRIES + 1):
        tmp = _tmp_mp3(dest, attempt)
        try:
            _drop_tmp(tmp)
            await asyncio.wait_for(_save(text, voice, tmp, lang), TTS_CALL_TIMEOUT)
            if not tmp.exists() or tmp.stat().st_size < 256:
                raise RuntimeError(f"TTS produced no audio: {dest}")
            if os.name == "nt":
                await asyncio.sleep(0.2)
            return _commit_audio(tmp, dest)
        except Exception as exc:  # noqa: BLE001
            last = exc
            _drop_tmp(tmp)
            if _is_non_retryable_tts_error(exc):
                break
            print(f"tts retry {attempt}/{TTS_TRIES} {lang} {dest.stem}: {type(exc).__name__}")
            if attempt < TTS_TRIES:
                await asyncio.sleep(TTS_WAIT * attempt)
    raise RuntimeError(_fail_message(last)) from last


def synthesize_lesson(
    lesson: dict,
    audio_root: Path,
    overwrite: bool = False,
    langs: list[str] | None = None,
) -> dict[str, list[Path]]:
    langs = list(langs) if langs else script_langs(lesson)
    out: dict[str, list[Path]] = {lang: [] for lang in langs}
    pending: list[tuple[str, dict, Path, str, str]] = []
    planned = [(lang, beat) for lang in langs for beat in lesson["beats"]]
    total = max(1, len(planned))
    done = 0
    require_words = word_times_required()
    _LAST_TTS_OUTCOMES.clear()
    print(f"tts backend: {tts_backend()}")
    for lang in langs:
        print(
            f"tts voice {lang}: {voice_for(lang)} "
            f"rate={tts_rate()} volume={tts_volume()} pitch={tts_pitch()}"
        )
        for beat in lesson["beats"]:
            dest = audio_root / lang / f"{beat['id']}.mp3"
            done += 1
            text = beat_text(beat, lang)
            key = _speech_key(text, lang)
            beat_id = str(beat["id"])
            out[lang].append(dest)
            if not overwrite and dest.exists():
                stamp_hit = stamp_ok(dest, key)
                playable = audio_ok(dest)
                sidecar_ok: bool | None = None
                if stamp_hit and playable:
                    sidecar_ok = words_sidecar_ok(dest)
                    if not require_words or sidecar_ok:
                        if sidecar_ok:
                            status = SIDECAR_PRESENT
                        elif not word_times_desired(lang):
                            status = SIDECAR_NOT_SUPPORTED
                        else:
                            status = SIDECAR_MISSING_ON_CACHE_HIT
                        warning = _sidecar_warning(lang, beat_id, status)
                        if warning:
                            print(warning)
                        _record_tts_outcome(
                            lang,
                            beat_id,
                            dest,
                            cache_hit=True,
                            sidecar_status=status,
                            warning=warning,
                        )
                        if warning and tts_strict_sidecar():
                            raise RuntimeError(
                                f"{warning}. Strict sidecar mode keeps the cached MP3 and "
                                "does not resynthesize; pass --force-tts to regenerate, "
                                "or unset VF_TTS_STRICT_SIDECAR."
                            )
                        print(f"progress: speech {done}/{total} {lang}/{beat['id']} reuse")
                        continue
                    print(f"tts: word times missing {lang}/{beat['id']}")
                elif playable and not stamp_hit:
                    print(f"tts: script changed {lang}/{beat['id']}")
                else:
                    print(f"tts: replacing broken {lang}/{beat['id']}")
            pending.append((lang, beat, dest, text, key))
    if not pending:
        return out
    workers = tts_jobs()
    print(f"tts jobs: {len(pending)} to speak, {workers} in flight")

    async def _run() -> None:
        sem = asyncio.Semaphore(workers)
        finished = 0
        rejected_token = _REJECTED_MARK_VOICES.set(set())

        async def one(lang: str, beat: dict, dest: Path, text: str, key: str) -> None:
            nonlocal finished
            async with sem:
                print(f"tts: {lang}/{beat['id']}")
                await _save_with_retries(text, lang, dest)
                words = load_word_times(dest)
                if words:
                    print(f"tts: {lang}/{beat['id']} {len(words)} word times")
                elif require_words:
                    print(f"tts: {lang}/{beat['id']} no word times")
                write_mark(dest, key)
                beat_id = str(beat["id"])
                status = SIDECAR_GENERATED if words is not None else SIDECAR_NOT_SUPPORTED
                _record_tts_outcome(
                    lang,
                    beat_id,
                    dest,
                    cache_hit=False,
                    sidecar_status=status,
                )
                finished += 1
                print(f"progress: speech {finished}/{len(pending)} {lang}/{beat['id']}")

        try:
            await asyncio.gather(*(one(*job) for job in pending))
        finally:
            _REJECTED_MARK_VOICES.reset(rejected_token)

    asyncio.run(_run())
    return out
