#!/usr/bin/env python3
"""Per-language narration loudness master on the PCM pad/concat path.

One integrated-loudness measurement is taken across a language's padded
beats so every beat gets the same gain. Beat-to-beat levels stay natural
and the concatenated ``<lang>.wav`` matches the mastered pads.
"""

from __future__ import annotations

import math
import os
import re
import subprocess
import threading
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from ff import atomic_replace, concat_escape, ffmpeg_timeout, probe_duration, run

TARGET_LUFS = -16.0
TRUE_PEAK_DBTP = -1.5
LOUDNESS_VERSION = 1
SILENCE_LUFS = -70.0
MAX_BOOST_DB = 24.0
MAX_CUT_DB = 24.0
GAIN_EPSILON_DB = 0.05

_DISABLE_VALUES = {"0", "off", "false", "no", "disable", "disabled"}
_SUMMARY_I = re.compile(r"I:\s+(-?inf|-?\d+(?:\.\d+)?)\s+LUFS", re.IGNORECASE)
_SUMMARY_PEAK = re.compile(r"Peak:\s+(-?inf|-?\d+(?:\.\d+)?)\s+dB", re.IGNORECASE)


@dataclass(frozen=True)
class LoudnessStats:
    integrated_lufs: float
    true_peak_dbtp: float


@dataclass(frozen=True)
class LoudnessPlan:
    enabled: bool
    skipped: bool
    gain_db: float
    limited: bool
    target_lufs: float
    true_peak_dbtp: float
    measured_lufs: float
    measured_peak_dbtp: float


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    if not math.isfinite(value):
        return default
    return value


def loudness_enabled() -> bool:
    raw = os.environ.get("VF_LOUDNESS", "").strip().lower()
    return raw not in _DISABLE_VALUES


def target_lufs() -> float:
    return _env_float("VF_LOUDNESS_LUFS", TARGET_LUFS)


def true_peak_dbtp() -> float:
    return _env_float("VF_TRUE_PEAK_DBTP", TRUE_PEAK_DBTP)


def _round_lufs(value: float) -> float:
    return round(float(value), 3)


def loudness_settings_mark() -> dict[str, int | float | bool]:
    """Cache payload for the current loudness target. Gain is stored after master."""
    return {
        "loudness_version": LOUDNESS_VERSION,
        "loudness_enabled": loudness_enabled(),
        "target_lufs": _round_lufs(target_lufs()),
        "true_peak_dbtp": _round_lufs(true_peak_dbtp()),
    }


def loudness_settings_match(saved: dict) -> bool:
    mark = loudness_settings_mark()
    return all(saved.get(key) == value for key, value in mark.items())


def _parse_level(raw: str) -> float:
    text = raw.strip().lower()
    if text in {"-inf", "inf", "+inf"}:
        return float(text.replace("+", ""))
    return float(text)


def parse_ebur128_summary(text: str) -> LoudnessStats:
    """Read integrated loudness and true peak from an ffmpeg ebur128 summary."""
    if "Summary:" not in text:
        raise RuntimeError(f"ffmpeg ebur128 summary missing\n{text[-800:]}")
    summary = text.rsplit("Summary:", 1)[-1]
    integrated = _SUMMARY_I.search(summary)
    peak = _SUMMARY_PEAK.search(summary)
    if not integrated or not peak:
        raise RuntimeError(f"Could not parse ebur128 summary\n{summary[-800:]}")
    return LoudnessStats(
        integrated_lufs=_parse_level(integrated.group(1)),
        true_peak_dbtp=_parse_level(peak.group(1)),
    )


def _ffmpeg_measure(args: list[str], timeout: int | None = None) -> str:
    limit = ffmpeg_timeout() if timeout is None else timeout
    try:
        proc = run(args, capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"ffmpeg timed out after {limit}s\n{' '.join(args[:8])}") from exc
    text = (proc.stderr or "") + (proc.stdout or "")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed with code {proc.returncode}\n{text[-2000:]}")
    return text


def measure_loudness(path: Path, timeout: int | None = None) -> LoudnessStats:
    """Integrated loudness (LUFS) and true peak (dBTP) of one audio file."""
    text = _ffmpeg_measure(
        ["-i", str(path), "-af", "ebur128=peak=true", "-f", "null", _null_sink()],
        timeout=timeout,
    )
    return parse_ebur128_summary(text)


def _null_sink() -> str:
    return "NUL" if os.name == "nt" else "-"


def measure_joined_loudness(paths: list[Path], timeout: int | None = None) -> LoudnessStats:
    """Measure one language track formed by concatenating padded beats."""
    if not paths:
        raise ValueError("measure_joined_loudness needs at least one audio path")
    if len(paths) == 1:
        return measure_loudness(paths[0], timeout=timeout)
    listing = paths[0].with_name(
        f"{paths[0].stem}.{os.getpid()}.{threading.get_ident()}.loudness.concat.txt"
    )
    try:
        listing.write_text(
            "".join(f"file '{concat_escape(path)}'\n" for path in paths),
            encoding="utf-8",
        )
        text = _ffmpeg_measure(
            [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(listing),
                "-af",
                "ebur128=peak=true",
                "-f",
                "null",
                _null_sink(),
            ],
            timeout=timeout,
        )
        return parse_ebur128_summary(text)
    finally:
        try:
            listing.unlink(missing_ok=True)
        except OSError:
            pass


def _finite(value: float) -> bool:
    return math.isfinite(value)


def is_silent(stats: LoudnessStats) -> bool:
    if not _finite(stats.integrated_lufs):
        return True
    return stats.integrated_lufs <= SILENCE_LUFS


def plan_loudness(stats: LoudnessStats) -> LoudnessPlan:
    """One gain for a whole language, limited when true-peak headroom is tight."""
    target = target_lufs()
    peak_target = true_peak_dbtp()
    enabled = loudness_enabled()
    if not enabled or is_silent(stats):
        return LoudnessPlan(
            enabled=enabled,
            skipped=True,
            gain_db=0.0,
            limited=False,
            target_lufs=target,
            true_peak_dbtp=peak_target,
            measured_lufs=stats.integrated_lufs,
            measured_peak_dbtp=stats.true_peak_dbtp,
        )
    gain = target - stats.integrated_lufs
    gain = max(-MAX_CUT_DB, min(MAX_BOOST_DB, gain))
    limited = False
    if _finite(stats.true_peak_dbtp) and (stats.true_peak_dbtp + gain) > peak_target:
        limited = True
    return LoudnessPlan(
        enabled=True,
        skipped=False,
        gain_db=round(gain, 3),
        limited=limited,
        target_lufs=target,
        true_peak_dbtp=peak_target,
        measured_lufs=stats.integrated_lufs,
        measured_peak_dbtp=stats.true_peak_dbtp,
    )


def _limit_linear(peak_dbtp: float) -> float:
    return 10 ** (float(peak_dbtp) / 20.0)


def _wav_duration(src: Path) -> float:
    if src.suffix.lower() == ".wav" and src.is_file():
        try:
            with wave.open(str(src), "rb") as handle:
                nframes = handle.getnframes()
                rate = handle.getframerate()
                if nframes > 0 and rate > 0:
                    return nframes / float(rate)
        except (wave.Error, OSError, EOFError):
            pass
    return probe_duration(src)


def apply_loudness_plan(src: Path, dest: Path, plan: LoudnessPlan) -> Path:
    """Apply one language plan to a PCM WAV without changing duration or format."""
    src = Path(src)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    duration = _wav_duration(src)
    filters: list[str] = []
    if not plan.skipped and abs(plan.gain_db) >= GAIN_EPSILON_DB:
        filters.append(f"volume={plan.gain_db:.3f}dB")
    if plan.limited:
        # alimiter is a sample-peak limiter. Oversample so inter-sample true
        # peaks stay under the dBTP ceiling after the language gain.
        limit = _limit_linear(plan.true_peak_dbtp)
        filters.extend(
            [
                "aresample=192000",
                f"alimiter=limit={limit:.6f}:attack=5:release=50:level=false:latency=true",
                "aresample=48000",
            ]
        )
    tmp = dest.with_name(f"{dest.stem}.{os.getpid()}.{threading.get_ident()}.loudness.tmp.wav")
    try:
        args = ["-y", "-i", str(src)]
        if filters:
            args.extend(["-af", ",".join(filters)])
        args.extend(
            [
                "-t",
                f"{duration:.3f}",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(tmp),
            ]
        )
        text_timeout = ffmpeg_timeout()
        try:
            proc = run(args, capture_output=True, text=True, timeout=text_timeout)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"ffmpeg timed out after {text_timeout}s\n{' '.join(args[:8])}") from exc
        if proc.returncode != 0:
            tail = ((proc.stderr or "") + (proc.stdout or ""))[-2000:]
            raise RuntimeError(f"ffmpeg failed with code {proc.returncode}\n{tail}")
        written = atomic_replace(tmp, dest)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    return written


def master_padded_wavs(paths: list[Path], *, workers: int | None = None) -> LoudnessPlan:
    """Measure the joined language track and apply one plan to every padded beat."""
    if not paths:
        raise ValueError("measure_joined_loudness needs at least one audio path")
    if not loudness_enabled():
        return plan_loudness(LoudnessStats(float("-inf"), float("-inf")))
    stats = measure_joined_loudness(paths)
    plan = plan_loudness(stats)
    if plan.skipped or (abs(plan.gain_db) < GAIN_EPSILON_DB and not plan.limited):
        return plan
    if workers is None:
        pool_size = 1 if os.name == "nt" else min(3, len(paths))
    else:
        pool_size = max(1, min(int(workers), len(paths)))
    if pool_size <= 1 or len(paths) <= 1:
        for path in paths:
            apply_loudness_plan(path, path, plan)
        return plan
    pool = ThreadPoolExecutor(max_workers=pool_size)
    try:
        futures = [pool.submit(apply_loudness_plan, path, path, plan) for path in paths]
        for fut in as_completed(futures):
            fut.result()
    except BaseException:
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)
    return plan


def plan_mark(plan: LoudnessPlan) -> dict[str, int | float | bool]:
    payload = loudness_settings_mark()
    payload.update(
        {
            "loudness_gain_db": round(float(plan.gain_db), 3),
            "loudness_limited": bool(plan.limited),
            "loudness_skipped": bool(plan.skipped),
        }
    )
    return payload


def saved_plan_matches(saved: dict, plan: LoudnessPlan | None = None) -> bool:
    if not loudness_settings_match(saved):
        return False
    if "loudness_gain_db" not in saved:
        return False
    if plan is None:
        return True
    try:
        saved_gain = saved["loudness_gain_db"]
        gain_ok = abs(float(saved_gain) - float(plan.gain_db)) < 0.0005
    except (KeyError, TypeError, ValueError):
        return False
    return (
        gain_ok
        and bool(saved.get("loudness_limited")) == bool(plan.limited)
        and bool(saved.get("loudness_skipped")) == bool(plan.skipped)
    )


def format_plan(plan: LoudnessPlan) -> str:
    measured = plan.measured_lufs
    measured_txt = "-inf" if not _finite(measured) else f"{measured:.1f}"
    if not plan.enabled:
        return "loudness: disabled"
    if plan.skipped:
        return f"loudness: skip silent/degenerate I={measured_txt} LUFS"
    limit = " limited" if plan.limited else ""
    return (
        f"loudness: I={measured_txt} -> {plan.target_lufs:.1f} LUFS "
        f"gain={plan.gain_db:+.2f} dB peak<={plan.true_peak_dbtp:.1f} dBTP{limit}"
    )
