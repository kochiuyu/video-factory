#!/usr/bin/env python3
"""Locate ffmpeg on Windows, macOS, or Linux and run it."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

from paths import ffmpeg_candidates, replace_file

_FFMPEG: str | None = None
_FFPROBE: str | None = None
_FFPROBE_CACHE: dict[tuple[str | None, str | None, str | None, str | None], str] = {}

DEFAULT_FFMPEG_TIMEOUT = 180
_STDERR_TAIL_CHARS = 2000
_COMMAND_SUMMARY_ARGS = 10
_NULL_SINKS = frozenset({"-", "nul", "pipe:", "/dev/null"})


def _usable(path: str | Path | None) -> str | None:
    if not path:
        return None
    p = Path(path)
    if p.is_file() and p.name not in {".", ".."}:
        return str(p)
    return None


def ffmpeg_exe() -> str:
    global _FFMPEG
    if _FFMPEG:
        return _FFMPEG
    env = (os.environ.get("FFMPEG") or os.environ.get("VF_FFMPEG") or "").strip()
    hit = _usable(env)
    if hit:
        _FFMPEG = hit
        return _FFMPEG
    hit = _usable(shutil.which("ffmpeg") or shutil.which("ffmpeg.exe"))
    if hit:
        _FFMPEG = hit
        return _FFMPEG
    for cand in ffmpeg_candidates():
        hit = _usable(cand)
        if hit:
            _FFMPEG = hit
            return _FFMPEG
    try:
        import imageio_ffmpeg

        hit = _usable(imageio_ffmpeg.get_ffmpeg_exe())
        if hit:
            _FFMPEG = hit
            return _FFMPEG
    except Exception:
        pass
    raise FileNotFoundError(
        "ffmpeg was not found. The factory cannot assemble video without it.\n\n"
        "Windows:\n"
        "  winget install Gyan.FFmpeg\n"
        "  pip install imageio-ffmpeg\n\n"
        "macOS:\n"
        "  brew install ffmpeg\n"
        "  pip install imageio-ffmpeg\n\n"
        "Linux:\n"
        "  sudo apt install ffmpeg\n"
        "  sudo dnf install ffmpeg\n"
        "  pip install imageio-ffmpeg\n\n"
        "Then open a new terminal. Or set FFMPEG to the full path of the binary."
    )


def _ffprobe_candidates() -> list[Path]:
    items: list[Path] = []
    raw = (os.environ.get("FFPROBE") or os.environ.get("VF_FFPROBE") or "").strip()
    if raw:
        items.append(Path(raw))
    try:
        ffmpeg = Path(ffmpeg_exe())
    except FileNotFoundError:
        ffmpeg = None
    if ffmpeg is not None:
        sibling_names = ["ffprobe", "ffprobe.exe"]
        items.extend(ffmpeg.with_name(name) for name in sibling_names)
        # imageio-ffmpeg ships ffmpeg as a versioned binary; look beside it.
        items.extend(ffmpeg.parent / name for name in sibling_names)
    which = shutil.which("ffprobe") or shutil.which("ffprobe.exe")
    if which:
        items.append(Path(which))
    items.extend(
        [
            Path("/opt/homebrew/bin/ffprobe"),
            Path("/usr/local/bin/ffprobe"),
            Path("/usr/bin/ffprobe"),
            Path(r"C:\ffmpeg\bin\ffprobe.exe"),
            Path(r"C:\Program Files\ffmpeg\bin\ffprobe.exe"),
            Path.home() / "scoop" / "apps" / "ffmpeg" / "current" / "bin" / "ffprobe.exe",
            Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / "ffprobe.exe",
        ]
    )
    seen: set[str] = set()
    unique: list[Path] = []
    for item in items:
        key = str(item)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def ffprobe_exe() -> str:
    """Locate ffprobe beside ffmpeg, on PATH, or via FFPROBE / VF_FFPROBE."""
    global _FFPROBE
    if _FFPROBE:
        return _FFPROBE
    key = (os.environ.get("FFPROBE"), os.environ.get("VF_FFPROBE"), os.environ.get("PATH"), _FFMPEG)
    cached = _FFPROBE_CACHE.get(key)
    if cached is not None:
        if cached:
            return cached
        raise FileNotFoundError(
            "ffprobe was not found. Install a full FFmpeg build that includes ffprobe, "
            "or set FFPROBE / VF_FFPROBE to the binary path."
        )
    env = (os.environ.get("FFPROBE") or os.environ.get("VF_FFPROBE") or "").strip()
    hit = _usable(env)
    if hit:
        _FFPROBE = hit
        _FFPROBE_CACHE[key] = hit
        return hit
    for cand in _ffprobe_candidates():
        hit = _usable(cand)
        if hit:
            _FFPROBE = hit
            _FFPROBE_CACHE[key] = hit
            return hit
    _FFPROBE_CACHE[key] = ""
    raise FileNotFoundError(
        "ffprobe was not found. Install a full FFmpeg build that includes ffprobe, "
        "or set FFPROBE / VF_FFPROBE to the binary path."
    )


def ffmpeg_timeout(default: int = DEFAULT_FFMPEG_TIMEOUT) -> int:
    """Seconds before a wedged ffmpeg/ffprobe call is treated as failed."""
    raw = os.environ.get("VF_FFMPEG_TIMEOUT")
    if raw is None or not str(raw).strip():
        return default
    try:
        value = int(str(raw).strip())
    except ValueError:
        return default
    return value if value > 0 else default


def _as_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def bounded_stderr_tail(text: str, limit: int = _STDERR_TAIL_CHARS) -> str:
    """Keep a bounded tail without dropping the final FFmpeg error line."""
    blob = text or ""
    if not blob:
        return ""
    stripped = blob.rstrip("\n")
    last_line = stripped.splitlines()[-1] if stripped else ""
    if len(blob) <= limit:
        return blob
    tail = blob[-limit:]
    newline = tail.find("\n")
    if newline != -1 and newline + 1 < len(tail):
        tail = tail[newline + 1 :]
    if last_line and last_line not in tail:
        if tail and not tail.endswith("\n"):
            tail += "\n"
        tail += last_line
    return tail


def command_summary(args: list[str], *, max_args: int = _COMMAND_SUMMARY_ARGS) -> str:
    """Short, log-safe rendering of an ffmpeg argument list."""
    parts = [str(item) for item in args]
    if len(parts) <= max_args:
        return " ".join(parts)
    shown = parts[:max_args]
    last = parts[-1]
    summary = " ".join(shown) + " ..."
    if last not in shown:
        summary += " " + last
    return summary


def _is_temp_output(path: Path) -> bool:
    name = path.name.lower()
    return (
        ".tmp." in name
        or name.endswith(".tmp")
        or name.endswith(".partial")
    )


def _input_paths(args: list[str]) -> set[str]:
    found: set[str] = set()
    idx = 0
    while idx < len(args):
        if args[idx] == "-i" and idx + 1 < len(args):
            found.add(str(args[idx + 1]))
            idx += 2
            continue
        idx += 1
    return found


def candidate_output_paths(args: list[str]) -> list[Path]:
    """Output and scratch paths that a failed ffmpeg call may have written."""
    inputs = _input_paths(args)
    found: list[Path] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        if not raw or raw.lower() in _NULL_SINKS:
            return
        if raw in inputs:
            return
        path = Path(raw)
        key = str(path)
        if key in seen:
            return
        seen.add(key)
        found.append(path)

    last: str | None = None
    for item in reversed(args):
        text = str(item)
        if text == "-":
            break
        if text.startswith("-"):
            continue
        last = text
        break
    if last is not None:
        _add(last)
    for item in args:
        path = Path(str(item))
        if _is_temp_output(path):
            _add(str(item))
    return found


def snapshot_outputs(args: list[str]) -> list[tuple[Path, bool]]:
    snap: list[tuple[Path, bool]] = []
    for path in candidate_output_paths(args):
        try:
            existed = path.exists()
        except OSError:
            existed = False
        snap.append((path, existed))
    return snap


def cleanup_failed_outputs(snapshot: list[tuple[Path, bool]]) -> None:
    """Remove partial temp outputs after a failed or timed-out ffmpeg call."""
    for path, existed in snapshot:
        try:
            if not path.exists():
                continue
            if _is_temp_output(path) or not existed:
                path.unlink()
        except OSError:
            pass


def _prepare_run_kwargs(kwargs: dict[str, Any]) -> dict[str, Any]:
    prepared = dict(kwargs)
    if "timeout" not in prepared:
        prepared["timeout"] = ffmpeg_timeout()
    if prepared.get("text") or prepared.get("universal_newlines"):
        prepared.setdefault("encoding", "utf-8")
        prepared.setdefault("errors", "replace")
    prepared.setdefault("stdin", subprocess.DEVNULL)
    if sys.platform.startswith("win"):
        prepared.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return prepared


def _run_tool(
    exe: str,
    args: list[str],
    *,
    nostdin: bool = True,
    **kwargs: Any,
) -> subprocess.CompletedProcess[Any]:
    cmd = [exe, "-hide_banner"]
    # ffprobe rejects -nostdin; keep stdin closed at the subprocess layer instead.
    if nostdin:
        cmd.append("-nostdin")
    cmd.extend(args)
    return subprocess.run(cmd, **_prepare_run_kwargs(kwargs))


def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[Any]:
    return _run_tool(ffmpeg_exe(), args, nostdin=True, **kwargs)


def run_ffprobe(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[Any]:
    return _run_tool(ffprobe_exe(), args, nostdin=False, **kwargs)


def _timeout_message(
    tool: str,
    timeout: int | float | None,
    args: list[str],
    exc: subprocess.TimeoutExpired,
) -> str:
    captured = bounded_stderr_tail(_as_text(exc.stderr) + _as_text(exc.stdout))
    lines = [
        f"{tool} timed out after {timeout}s",
        f"command: {command_summary(args)}",
    ]
    if captured:
        lines.append(captured)
    return "\n".join(lines)


def _failure_message(tool: str, returncode: int, args: list[str], stdout: str, stderr: str) -> str:
    tail = bounded_stderr_tail((stderr or "") + (stdout or ""))
    lines = [
        f"{tool} failed with code {returncode}",
        f"command: {command_summary(args)}",
    ]
    if tail:
        lines.append(tail)
    return "\n".join(lines)


def check_call(args: list[str], timeout: int | None = None) -> None:
    limit = ffmpeg_timeout() if timeout is None else timeout
    snapshot = snapshot_outputs(args)
    try:
        proc = run(args, capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired as exc:
        cleanup_failed_outputs(snapshot)
        raise RuntimeError(_timeout_message("ffmpeg", limit, args, exc)) from exc
    if proc.returncode != 0:
        cleanup_failed_outputs(snapshot)
        raise RuntimeError(
            _failure_message(
                "ffmpeg",
                proc.returncode,
                args,
                proc.stdout or "",
                proc.stderr or "",
            )
        )


def audio_ok(path: Path) -> bool:
    """True if the file looks like playable audio, not an empty leftover."""
    try:
        if not path.is_file() or path.stat().st_size < 256:
            return False
        return probe_duration(path) > 0.05
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return False


def video_ok(path: Path) -> bool:
    """True if the file looks like a playable movie, not junk or an empty leftover."""
    try:
        if not path.is_file() or path.stat().st_size < 256:
            return False
        return probe_duration(path) > 0.05
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return False


def _ffmpeg_info(path: Path, timeout: int | None = None) -> str:
    """Return ffmpeg -i stderr/stdout for ``path``. Raises on timeout."""
    limit = ffmpeg_timeout() if timeout is None else timeout
    args = ["-i", str(path)]
    try:
        proc = run(
            args,
            capture_output=True,
            text=True,
            timeout=limit,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(_timeout_message("ffmpeg", limit, args, exc)) from exc
    return (proc.stderr or "") + (proc.stdout or "")


def probe_duration(path: Path, timeout: int | None = None) -> float:
    p = Path(path)
    if p.suffix.lower() == ".wav" and p.is_file():
        try:
            with wave.open(str(p), "rb") as handle:
                nframes = handle.getnframes()
                rate = handle.getframerate()
                if nframes > 0 and rate > 0:
                    return nframes / float(rate)
        except (wave.Error, OSError, EOFError):
            pass
    text = _ffmpeg_info(p, timeout=timeout)
    match = _DURATION_RE.search(text)
    if not match:
        raise RuntimeError(f"Could not read duration of {p}\n{bounded_stderr_tail(text, 800)}")
    h, m, s = match.groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def probe_audio(path: Path, timeout: int | None = None) -> dict[str, int | str | float]:
    """Codec, sample rate, channels, and duration of the first audio stream."""
    text = _ffmpeg_info(path, timeout=timeout)
    duration_match = _DURATION_RE.search(text)
    if not duration_match:
        raise RuntimeError(f"Could not read duration of {path}\n{bounded_stderr_tail(text, 800)}")
    h, m, s = duration_match.groups()
    duration = int(h) * 3600 + int(m) * 60 + float(s)
    for line in text.splitlines():
        if "Audio:" not in line:
            continue
        codec_match = _AUDIO_CODEC_RE.search(line)
        rate_match = _SAMPLE_RATE_RE.search(line)
        if not codec_match or not rate_match:
            continue
        channels = _channels_from_audio_line(line)
        if channels is None:
            continue
        return {
            "codec": codec_match.group(1),
            "sample_rate": int(rate_match.group(1)),
            "channels": channels,
            "duration": duration,
        }
    raise RuntimeError(f"Could not read audio stream of {path}\n{bounded_stderr_tail(text, 800)}")


def _empty_media_probe(path: Path, error: str) -> dict[str, Any]:
    return {
        "ok": False,
        "path": str(path),
        "error": error,
        "has_video": False,
        "has_audio": False,
        "duration_s": None,
        "video_codec": None,
        "audio_codec": None,
        "width": None,
        "height": None,
        "sample_rate": None,
        "channels": None,
        "video": None,
        "audio": None,
    }


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    return number


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _stream_duration(stream: dict[str, Any], fmt: dict[str, Any]) -> float | None:
    for raw in (stream.get("duration"), fmt.get("duration")):
        parsed = _as_float(raw)
        if parsed is not None:
            return parsed
    return None


_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_VIDEO_CODEC_RE = re.compile(r"Video:\s*([A-Za-z0-9_]+)")
_AUDIO_CODEC_RE = re.compile(r"Audio:\s*([A-Za-z0-9_]+)")
_FRAME_SIZE_RE = re.compile(r"\b(\d{2,5})x(\d{2,5})\b")
_SAMPLE_RATE_RE = re.compile(r"(\d+)\s*Hz")
_CHANNEL_COUNT_RE = re.compile(r"(\d+)\s*channels", re.IGNORECASE)


def _channels_from_audio_line(line: str) -> int | None:
    if re.search(r"\bmono\b", line, re.IGNORECASE):
        return 1
    if re.search(r"\bstereo\b", line, re.IGNORECASE):
        return 2
    match = _CHANNEL_COUNT_RE.search(line)
    if match:
        return int(match.group(1))
    return None


_SAR_RE = re.compile(r"\bSAR\s+(\d+):(\d+)\b")
_DISPLAYMATRIX_ROT_RE = re.compile(r"displaymatrix:\s*rotation\s+of\s+(-?\d+(?:\.\d+)?)\s*degrees", re.IGNORECASE)
_ROTATE_TAG_RE = re.compile(r"\brotate\s*:\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)


def _parse_rotation(stream: dict[str, Any]) -> float | None:
    tags = stream.get("tags")
    if isinstance(tags, dict):
        raw = _as_float(tags.get("rotate"))
        if raw is not None:
            return raw
    side_data = stream.get("side_data_list")
    if isinstance(side_data, list):
        for item in side_data:
            if not isinstance(item, dict):
                continue
            raw = _as_float(item.get("rotation"))
            if raw is not None:
                return raw
    return None


def _apply_display_geometry(
    width: int | None,
    height: int | None,
    rotation: float | None,
    sar: str | None,
) -> tuple[int | None, int | None]:
    if width is None or height is None or width <= 0 or height <= 0:
        return width, height
    eff_w = width
    eff_h = height
    if sar and isinstance(sar, str):
        raw_sar = sar.strip().upper()
        if raw_sar not in {"", "0:1", "N/A", "1:1"} and ":" in raw_sar:
            num_txt, _, den_txt = raw_sar.partition(":")
            num = _as_int(num_txt)
            den = _as_int(den_txt)
            if num is not None and den is not None and num > 0 and den > 0 and num != den:
                eff_w = max(1, int(round(eff_w * num / den)))
    if rotation is not None and abs(int(round(rotation))) % 180 == 90:
        eff_w, eff_h = eff_h, eff_w
    return eff_w, eff_h


def _probe_media_ffmpeg(path: Path, timeout: int | None = None) -> dict[str, Any]:
    """Structured probe from ``ffmpeg -i`` when ffprobe is unavailable.

    ``imageio-ffmpeg`` ships ffmpeg without a sibling ffprobe, which is the
    CI and fallback install path in ``requirements.txt``.
    """
    try:
        text = _ffmpeg_info(path, timeout=timeout)
    except FileNotFoundError as exc:
        return _empty_media_probe(path, str(exc))
    except RuntimeError as exc:
        return _empty_media_probe(path, str(exc))
    except OSError as exc:
        return _empty_media_probe(path, f"ffmpeg could not start: {exc}")

    duration = None
    duration_match = _DURATION_RE.search(text)
    if duration_match:
        hours, minutes, seconds = duration_match.groups()
        duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)

    video_info: dict[str, Any] | None = None
    audio_info: dict[str, Any] | None = None
    video_sar: str | None = None
    video_rot: float | None = None
    in_video_stream = False
    for line in text.splitlines():
        if "Stream #" in line:
            in_video_stream = False
            if video_info is None and "Video:" in line:
                if "(attached pic)" in line.lower():
                    continue
                codec_match = _VIDEO_CODEC_RE.search(line)
                size_match = _FRAME_SIZE_RE.search(line)
                if codec_match:
                    sar_match = _SAR_RE.search(line)
                    if sar_match:
                        video_sar = f"{sar_match.group(1)}:{sar_match.group(2)}"
                    video_info = {
                        "codec": codec_match.group(1),
                        "width": int(size_match.group(1)) if size_match else None,
                        "height": int(size_match.group(2)) if size_match else None,
                        "duration_s": duration,
                    }
                    in_video_stream = True
            elif audio_info is None and "Audio:" in line:
                codec_match = _AUDIO_CODEC_RE.search(line)
                rate_match = _SAMPLE_RATE_RE.search(line)
                if codec_match:
                    audio_info = {
                        "codec": codec_match.group(1),
                        "sample_rate": int(rate_match.group(1)) if rate_match else None,
                        "channels": _channels_from_audio_line(line),
                        "duration_s": duration,
                    }
            continue
        if in_video_stream and video_rot is None:
            rot_match = _DISPLAYMATRIX_ROT_RE.search(line) or _ROTATE_TAG_RE.search(line)
            if rot_match:
                video_rot = _as_float(rot_match.group(1))

    if video_info is not None:
        eff_w, eff_h = _apply_display_geometry(
            video_info["width"],
            video_info["height"],
            video_rot,
            video_sar,
        )
        video_info["width"] = eff_w
        video_info["height"] = eff_h

    if duration is None or (video_info is None and audio_info is None):
        detail = bounded_stderr_tail(text, 800) or f"Could not read media of {path}"
        return _empty_media_probe(path, detail)

    return {
        "ok": True,
        "path": str(path),
        "error": None,
        "has_video": video_info is not None,
        "has_audio": audio_info is not None,
        "duration_s": duration,
        "video_codec": None if video_info is None else video_info["codec"],
        "audio_codec": None if audio_info is None else audio_info["codec"],
        "width": None if video_info is None else video_info["width"],
        "height": None if video_info is None else video_info["height"],
        "sample_rate": None if audio_info is None else audio_info["sample_rate"],
        "channels": None if audio_info is None else audio_info["channels"],
        "video": video_info,
        "audio": audio_info,
    }


def probe_media(path: Path | str, timeout: int | None = None) -> dict[str, Any]:
    """Structured media metadata from ``ffprobe -of json``.

    When ffprobe is missing, fall back to ``ffmpeg -i`` so imageio-ffmpeg
    installs can still validate clips. Missing, unreadable, or corrupt files
    return ``ok=False`` with an error string instead of raising.
    KeyboardInterrupt and SystemExit still propagate.
    """
    media = Path(path)
    try:
        if not media.is_file():
            return _empty_media_probe(media, f"media file not found: {media}")
    except OSError as exc:
        return _empty_media_probe(media, f"could not stat {media}: {exc}")

    limit = ffmpeg_timeout() if timeout is None else timeout
    args = [
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(media),
    ]
    try:
        proc = run_ffprobe(args, capture_output=True, text=True, timeout=limit)
    except FileNotFoundError:
        return _probe_media_ffmpeg(media, timeout=limit)
    except subprocess.TimeoutExpired as exc:
        return _empty_media_probe(media, _timeout_message("ffprobe", limit, args, exc))
    except OSError as exc:
        return _empty_media_probe(media, f"ffprobe could not start: {exc}")

    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    if proc.returncode != 0:
        detail = bounded_stderr_tail(stderr + stdout) or f"ffprobe exited {proc.returncode}"
        return _empty_media_probe(media, detail)
    try:
        payload = json.loads(stdout or "{}")
    except json.JSONDecodeError as exc:
        return _empty_media_probe(media, f"ffprobe returned invalid JSON: {exc}")
    if not isinstance(payload, dict):
        return _empty_media_probe(media, "ffprobe returned a non-object JSON payload")

    streams = payload.get("streams") or []
    raw_format = payload.get("format")
    fmt: dict[str, Any] = raw_format if isinstance(raw_format, dict) else {}
    video_stream: dict[str, Any] | None = None
    audio_stream: dict[str, Any] | None = None
    if isinstance(streams, list):
        for stream in streams:
            if not isinstance(stream, dict):
                continue
            kind = str(stream.get("codec_type") or "")
            raw_disposition = stream.get("disposition")
            disposition = raw_disposition if isinstance(raw_disposition, dict) else {}
            if kind == "video" and video_stream is None and not disposition.get("attached_pic"):
                video_stream = stream
            elif kind == "audio" and audio_stream is None:
                audio_stream = stream

    duration = _as_float(fmt.get("duration"))
    if duration is None and video_stream is not None:
        duration = _stream_duration(video_stream, fmt)
    if duration is None and audio_stream is not None:
        duration = _stream_duration(audio_stream, fmt)

    video_info = None
    audio_info = None
    if video_stream is not None:
        eff_w, eff_h = _apply_display_geometry(
            _as_int(video_stream.get("width")),
            _as_int(video_stream.get("height")),
            _parse_rotation(video_stream),
            video_stream.get("sample_aspect_ratio") if isinstance(video_stream.get("sample_aspect_ratio"), str) else None,
        )
        video_info = {
            "codec": video_stream.get("codec_name"),
            "width": eff_w,
            "height": eff_h,
            "duration_s": _stream_duration(video_stream, fmt),
        }
    if audio_stream is not None:
        audio_info = {
            "codec": audio_stream.get("codec_name"),
            "sample_rate": _as_int(audio_stream.get("sample_rate")),
            "channels": _as_int(audio_stream.get("channels")),
            "duration_s": _stream_duration(audio_stream, fmt),
        }

    return {
        "ok": True,
        "path": str(media),
        "error": None,
        "has_video": video_info is not None,
        "has_audio": audio_info is not None,
        "duration_s": duration,
        "video_codec": None if video_info is None else video_info["codec"],
        "audio_codec": None if audio_info is None else audio_info["codec"],
        "width": None if video_info is None else video_info["width"],
        "height": None if video_info is None else video_info["height"],
        "sample_rate": None if audio_info is None else audio_info["sample_rate"],
        "channels": None if audio_info is None else audio_info["channels"],
        "video": video_info,
        "audio": audio_info,
    }


def concat_escape(path: Path) -> str:
    return path.resolve().as_posix().replace("'", r"'\''")


def require() -> str:
    exe = ffmpeg_exe()
    print(f"ffmpeg: {exe}", file=sys.stderr)
    return exe


atomic_replace = replace_file
