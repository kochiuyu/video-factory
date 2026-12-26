#!/usr/bin/env python3
"""Assemble a lesson into a silent master and, if audio exists, four language cells.

Once the YAML is valid, this script is the entire production job:
slides, TTS (if audio is missing), a per-language beat clock
(`clock: shared` opts into one shared clock), four cells.
"""

from __future__ import annotations

import sys
from pathlib import Path as _PathForBoot

_FACTORY = _PathForBoot(__file__).resolve().parent
sys.path.insert(0, str(_FACTORY))
try:
    from utf8io import force_utf8  # noqa: E402
except ModuleNotFoundError:
    import os as _os

    def force_utf8() -> None:
        _os.environ.setdefault("PYTHONUTF8", "1")
        _os.environ.setdefault("PYTHONIOENCODING", "utf-8")
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            reconf = getattr(stream, "reconfigure", None)
            if reconf is None:
                continue
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass

force_utf8()

import argparse
import contextvars
import json
import os
import shutil
import sys
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ff import audio_ok, atomic_replace, check_call, concat_escape, require as require_ffmpeg, video_ok  # noqa: E402
_default_audio_ok = audio_ok
_default_video_ok = video_ok
from langs import (  # noqa: E402
    beat_text,
    bilingual_pair,
    label_code,
    parse_wanted,
    script_langs,
    selected_cells,
)
from mux import (  # noqa: E402
    CAP_TIME_WEIGHT,
    CAP_TIME_WORDS,
    caption_lines_for,
    align_word_times,
    analyze_caption_beat,
    caption_alignment_mode,
    caption_pages,
    concat_clips,
    concat_clips_key,
    format_caption_qa_console,
    holds_for_pages,
    make_beat_clip,
    pages_for_stages,
    probe_duration,
    caption_orphans,
    stage_scripts,
    stamp_caption,
    summarize_caption_qa,
    write_caption_qa,
    write_srt,
    _caption_letters,
)
_default_concat_clips = concat_clips
_default_probe_duration = probe_duration
from paths import fonts_dir  # noqa: E402
from modules import build_minicourse, build_module, is_module, load_module  # noqa: E402
import catalog  # noqa: E402
from catalog import (  # noqa: E402
    LESSONS,
    MINICOURSES,
    MODULES,
    lesson_path,
    migrate_out_layout,
    out_dir as lesson_out_dir,
    out_root as resolve_out_root,
)
from pack import pack_videos, parse_speeds, write_experiment_pack  # noqa: E402
from quiz import export_lesson_quiz  # noqa: E402
from cover import font as cover_font, write_cover  # noqa: E402
from build_report import (  # noqa: E402
    BuildReport,
    failed_lesson_paths,
    load_report,
    merge_resumed_report,
)
from cache import digest_obj, file_fingerprint, stamp_ok, write_mark  # noqa: E402
from loudness import (  # noqa: E402
    LoudnessPlan,
    format_plan,
    loudness_settings_mark,
    loudness_settings_match,
    master_padded_wavs,
    plan_mark,
    saved_plan_matches,
)
from preview import render_caption_previews  # noqa: E402
from pdfexport import export_preview_pdfs  # noqa: E402
from slides import (  # noqa: E402
    cached_or_measure_fit_warnings,
    capture_landscape_fit_warnings,
    use_theme_fonts,
    lesson_stamp,
    list_slide_pngs,
    render_lesson_slides,
    stage_plan,
    stamp_cache_reusable,
    stills_for_beat,
    write_fit_warnings,
    write_stamp,
    write_stage_slides,
)
from theme import load_theme  # noqa: E402
from youtube import load_series_links, write_youtube_sidecars, youtube_warnings  # noqa: E402
from tts import (  # noqa: E402
    check_sidecar_status,
    google_api_key,
    last_tts_outcomes,
    load_word_times,
    measure_wav_silence,
    synthesize_lesson,
    tts_backend,
    tts_pitch,
    tts_rate,
    tts_volume,
    voice_for,
)
from validate import load_lesson, validate  # noqa: E402

FONTSDIR = fonts_dir()

_LOG_HANDLES: list = []
_LOG_STREAMS: tuple | None = None


def _preview_stem(still: Path, page_i: int, n_pages: int) -> str:
    stem = still.stem
    if n_pages <= 1:
        return stem
    return f"{stem}_c{page_i}"


def _publish_caption_preview(stamped: Path, still: Path, preview_dir: Path, page_i: int, n_pages: int) -> None:
    """Reuse the mux caption PNG as the Captions-tab preview. No second paint."""
    preview_dir.mkdir(parents=True, exist_ok=True)
    dest = preview_dir / f"{_preview_stem(still, page_i, n_pages)}.png"
    with _PREVIEW_LOCK:
        if dest.exists() and dest.stat().st_mtime >= stamped.stat().st_mtime and dest.stat().st_size == stamped.stat().st_size:
            return
        try:
            dest.unlink(missing_ok=True)
            os.link(stamped, dest)
        except OSError:
            shutil.copy2(stamped, dest)


def _clip_workers() -> int:
    default = "1" if sys.platform.startswith("win") else "3"
    raw = os.environ.get("VF_CLIP_JOBS", default)
    try:
        n = int(str(raw).strip() or default)
    except ValueError:
        n = int(default)
    cpu = os.cpu_count() or 2
    return max(1, min(n, 4, cpu))


def _windows_jobs() -> bool:
    return os.name == "nt"


def _parse_job_count(name: str, default: str, cap: int) -> int:
    raw = os.environ.get(name, default)
    try:
        n = int(str(raw).strip() or default)
    except ValueError:
        n = int(default)
    cpu = os.cpu_count() or 2
    return max(1, min(n, cap, cpu))


def _pad_workers() -> int:
    """Bounded pad_audio pool. Windows stays serial unless VF_PAD_JOBS is set."""
    default = "1" if _windows_jobs() else "3"
    return _parse_job_count("VF_PAD_JOBS", default, 4)


def _cell_workers() -> int:
    """Bounded per-lesson cell pool. Windows stays serial unless VF_CELL_JOBS is set."""
    default = "1" if _windows_jobs() else "2"
    return _parse_job_count("VF_CELL_JOBS", default, 4)


def _lesson_workers() -> int:
    """Bounded --all lesson pool. Default serial so a 633-lesson batch cannot OOM."""
    default = "1"
    return _parse_job_count("VF_LESSON_JOBS", default, 2)


_PAD_GATE_LOCK = threading.Lock()
_PAD_GATE: threading.BoundedSemaphore | None = None
_PAD_GATE_SIZE = 0
_CLIP_GATE_LOCK = threading.Lock()
_CLIP_GATE: threading.BoundedSemaphore | None = None
_CLIP_GATE_SIZE = 0
_ANIM_LOCK = threading.Lock()
_PREVIEW_LOCK = threading.Lock()
_TTS_LESSON_LOCK = threading.Lock()
_PRINT_LOCK = threading.Lock()
_LAST_LOG_LOCK = threading.Lock()
_LOG_HANDLES_VAR: contextvars.ContextVar[list | None] = contextvars.ContextVar(
    "vf_log_handles", default=None,
)
_PARALLEL_LESSONS_ENABLED = False


def _resize_gate(current: threading.BoundedSemaphore | None, size: int, held: int) -> threading.BoundedSemaphore:
    if current is not None and held == size:
        return current
    return threading.BoundedSemaphore(size)


def _pad_gate() -> threading.BoundedSemaphore:
    global _PAD_GATE, _PAD_GATE_SIZE
    size = _pad_workers()
    with _PAD_GATE_LOCK:
        _PAD_GATE = _resize_gate(_PAD_GATE, size, _PAD_GATE_SIZE)
        _PAD_GATE_SIZE = size
        return _PAD_GATE


def _clip_gate() -> threading.BoundedSemaphore:
    global _CLIP_GATE, _CLIP_GATE_SIZE
    size = _clip_workers()
    with _CLIP_GATE_LOCK:
        _CLIP_GATE = _resize_gate(_CLIP_GATE, size, _CLIP_GATE_SIZE)
        _CLIP_GATE_SIZE = size
        return _CLIP_GATE


def _cell_clip_workers(cell_jobs: int) -> int:
    """Keep clip encodes inside VF_CLIP_JOBS and avoid nested cell×clip pools."""
    clip_jobs = _clip_workers()
    if cell_jobs <= 1:
        return clip_jobs
    return 1


def _run_bounded(items: list, workers: int, fn: Callable) -> list:
    """Run ``fn`` over ``items`` and return results in input order."""
    if not items:
        return []
    if workers <= 1 or len(items) <= 1:
        return [fn(item) for item in items]
    results: list = [None] * len(items)
    pool = ThreadPoolExecutor(max_workers=max(1, min(workers, len(items))))
    try:
        futures = {
            pool.submit(contextvars.copy_context().run, fn, item): index
            for index, item in enumerate(items)
        }
        for fut in as_completed(futures):
            results[futures[fut]] = fut.result()
    except BaseException:
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)
    return results


def _atomic_write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        atomic_replace(tmp, path)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _clip_key(
    stills: list[Path],
    holds: list[float],
    audio: Path,
    progress_bar: bool,
    cap: str,
    cap_time: str = CAP_TIME_WEIGHT,
    size: tuple[int, int] = (1920, 1080),
) -> str:
    from mux import clip_fps

    fp_by_path: dict[Path, dict] = {}
    still_fps: list[dict] = []
    for p in stills:
        fp = fp_by_path.get(p)
        if fp is None:
            fp = file_fingerprint(p)
            fp_by_path[p] = fp
        still_fps.append(fp)

    payload = {
        "stills": still_fps,
        "holds": [round(float(h), 3) for h in holds],
        "audio": file_fingerprint(audio),
        "bar": progress_bar,
        "cap": cap,
        # VF_STILL_FADE is unused by make_beat_clip (concat, no card dissolve).
        # Leaving it in the key caused spurious misses when the env var changed.
        "beat_fade": os.environ.get("VF_BEAT_FADE", "0"),
        "fps": clip_fps(),
        "join": "concat",
        "cap_time": cap_time,
    }
    width, height = int(size[0]), int(size[1])
    # 1920×1080 keeps the key that production caches already stored.
    if (width, height) != (1920, 1080):
        payload["frame"] = [width, height]
    return digest_obj(payload)


def join_key(clips: list[Path]) -> str:
    """Content-addressed concat stamp. Same payload as ``mux.concat_clips_key``."""
    return concat_clips_key(list(clips))


BUILD_MANIFEST_NAME = "build_manifest.json"


def write_lesson_build_manifest(
    lesson_dir: Path,
    *,
    yaml_path: Path | None = None,
    lesson_id: str | None = None,
    engine: Mapping[str, str] | None = None,
) -> Path:
    """Write a deterministic ``build_manifest.json`` beside finished lesson outputs.

    The payload comes from ``factory.manifest.build_lesson_manifest``: POSIX
    relative paths, streaming SHA-256, and no host timestamps. The file is
    replaced atomically so a parallel ``--all`` worker cannot leave a partial
    JSON document in another lesson directory.
    """
    from manifest import build_lesson_manifest, canonical_dumps

    lesson_dir = Path(lesson_dir)
    manifest = build_lesson_manifest(
        lesson_dir,
        yaml_path=Path(yaml_path) if yaml_path is not None else None,
        lesson_id=lesson_id or lesson_dir.name,
        engine=engine,
    )
    dest = lesson_dir / BUILD_MANIFEST_NAME
    _atomic_write_text(dest, canonical_dumps(manifest))
    print("manifest:", dest)
    return dest


def _reuse_video(path: Path, key: str) -> bool:
    """Reuse a stamped clip or cell only when the movie is readable.

    Probe duration only after the stamp hits, so a miss does not pay for ffmpeg.
    """
    return stamp_ok(path, key) and video_ok(path)


def _reuse_video_duration(path: Path, key: str) -> float | None:
    """Return probed duration when ``path`` matches ``key`` and is readable, else None."""
    if not stamp_ok(path, key):
        return None
    if video_ok is _default_video_ok and probe_duration is _default_probe_duration:
        try:
            if not path.is_file() or path.stat().st_size < 256:
                return None
            dur = float(probe_duration(path))
            return dur if dur > 0 else None
        except (OSError, RuntimeError, ValueError):
            return None
    if not video_ok(path):
        return None
    return float(probe_duration(path))


def _run_one_clip(stills, holds, audio, clip, key, bar: bool, size: tuple[int, int] = (1920, 1080)) -> Path:
    print(f"clip: start {clip.name} ({len(stills)} stills)", flush=True)
    with _clip_gate():
        make_beat_clip(stills, holds, audio, clip, progress_bar=bar, size=size)
    write_mark(clip, key)
    return clip


def _encode_clips(pending: list[tuple], workers: int, cell_i: int, n_cells: int, n_beats: int) -> None:
    done = 0
    total = max(1, len(pending))
    if workers <= 1 or len(pending) <= 1:
        for clip, stills, holds, audio, key, label, bar, size in pending:
            _run_one_clip(stills, holds, audio, clip, key, bar, size)
            done += 1
            print(f"clip: encoded {label}")
            print(f"progress: clip {cell_i}/{n_cells} {done}/{total} {label}")
        return
    pool = ThreadPoolExecutor(max_workers=max(1, min(workers, len(pending))))
    try:
        futures = {
            pool.submit(
                contextvars.copy_context().run,
                _run_one_clip,
                stills,
                holds,
                audio,
                clip,
                key,
                bar,
                size,
            ): label
            for clip, stills, holds, audio, key, label, bar, size in pending
        }
        for fut in as_completed(futures):
            label = futures[fut]
            fut.result()
            done += 1
            print(f"clip: encoded {label}")
            print(f"progress: clip {cell_i}/{n_cells} {done}/{total} {label}")
    except BaseException:
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)


class _Tee:
    def __init__(self, *streams) -> None:
        self.streams = streams

    def write(self, data: str) -> int:
        text = data if isinstance(data, str) else data.decode("utf-8", "replace")
        for stream in self.streams:
            try:
                stream.write(text)
            except UnicodeEncodeError:
                raw = text.encode("utf-8", "replace")
                buf = getattr(stream, "buffer", None)
                if buf is not None:
                    buf.write(raw)
                else:
                    stream.write(text.encode("ascii", "backslashreplace").decode("ascii"))
            try:
                stream.flush()
            except Exception:
                pass
        return len(text)

    def flush(self) -> None:
        for stream in self.streams:
            stream.flush()


def _close_log_handle(handle) -> None:
    if handle is None:
        return
    try:
        handle.flush()
    except Exception:
        pass
    try:
        handle.close()
    except Exception:
        pass


class _LockedStream:
    """Serialize writes to a shared stream when lessons run in parallel."""

    def __init__(self, stream) -> None:
        self.stream = stream

    def write(self, data: str) -> int:
        with _PRINT_LOCK:
            return self.stream.write(data)

    def flush(self) -> None:
        with _PRINT_LOCK:
            self.stream.flush()

    def __getattr__(self, name: str):
        return getattr(self.stream, name)


class _ThreadLogTee:
    """Send each lesson thread to its own build.log plus the shared console."""

    def __init__(self, fallback, *, error: bool = False) -> None:
        self.fallback = fallback
        self.error = error

    def write(self, data: str) -> int:
        handles = _LOG_HANDLES_VAR.get()
        streams = [self.fallback]
        if handles:
            streams.extend(handles)
        return _Tee(*streams).write(data)

    def flush(self) -> None:
        handles = _LOG_HANDLES_VAR.get() or []
        self.fallback.flush()
        for handle in handles:
            try:
                handle.flush()
            except Exception:
                pass


def _parallel_lesson_logs() -> bool:
    return bool(_PARALLEL_LESSONS_ENABLED)


def _detach_log() -> None:
    """Restore stdout/stderr and close build log handles from `_attach_log`."""
    global _LOG_STREAMS
    if _parallel_lesson_logs():
        handles = list(_LOG_HANDLES_VAR.get() or [])
        _LOG_HANDLES_VAR.set(None)
        for handle in handles:
            _close_log_handle(handle)
        return
    handles = list(_LOG_HANDLES)
    previous = _LOG_STREAMS
    _LOG_HANDLES.clear()
    _LOG_STREAMS = None
    if previous is not None:
        sys.stdout, sys.stderr = previous
    for handle in handles:
        _close_log_handle(handle)


def _attach_log(out_dir: Path, lesson_id: str, root: Path | None = None) -> Path:
    global _LOG_STREAMS
    _detach_log()
    out_dir.mkdir(parents=True, exist_ok=True)
    lesson_log = out_dir / "build.log"
    latest = (Path(root) if root is not None else resolve_out_root()) / "last_build.log"
    latest.parent.mkdir(parents=True, exist_ok=True)
    handle = None
    latest_handle = None
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    header = f"\n===== {lesson_id}  {stamp} =====\n"
    if _parallel_lesson_logs():
        try:
            handle = lesson_log.open("a", encoding="utf-8")
            latest_handle = latest.open("a", encoding="utf-8")
            lesson_lock = threading.Lock()
            handle.write(header)
            with _LAST_LOG_LOCK:
                latest_handle.write(header)
            _LOG_HANDLES_VAR.set([
                _LockedHandle(handle, lesson_lock),
                _LockedHandle(latest_handle, _LAST_LOG_LOCK),
            ])
            print("log file:", lesson_log)
            print("latest  :", latest)
            return lesson_log
        except Exception:
            _LOG_HANDLES_VAR.set(None)
            _close_log_handle(handle)
            _close_log_handle(latest_handle)
            raise
    previous = (sys.stdout, sys.stderr)
    try:
        handle = lesson_log.open("a", encoding="utf-8")
        latest_handle = latest.open("a", encoding="utf-8")
        handle.write(header)
        latest_handle.write(header)
        sys.stdout = _Tee(previous[0], handle, latest_handle)
        sys.stderr = _Tee(previous[1], handle, latest_handle)
        _LOG_HANDLES[:] = [handle, latest_handle]
        _LOG_STREAMS = previous
        print("log file:", lesson_log)
        print("latest  :", latest)
        return lesson_log
    except Exception:
        sys.stdout, sys.stderr = previous
        _LOG_HANDLES.clear()
        _LOG_STREAMS = None
        _close_log_handle(handle)
        _close_log_handle(latest_handle)
        raise


class _LockedHandle:
    def __init__(self, handle, lock: threading.Lock | None = None) -> None:
        self.handle = handle
        self._lock = lock if lock is not None else _LAST_LOG_LOCK

    def write(self, data: str) -> int:
        with self._lock:
            return self.handle.write(data)

    def flush(self) -> None:
        with self._lock:
            self.handle.flush()

    def close(self) -> None:
        with self._lock:
            self.handle.close()

    @property
    def closed(self) -> bool:
        return bool(getattr(self.handle, "closed", False))


def narration_word_times(audio_root: Path, spoken_lang: str, beat_id: str) -> list:
    """Word starts for one beat, from the spoken MP3.

    The padded copy that gets muxed has no sidecar. Count landings need
    these starts, and they still line up: the pad is silence after the speech.
    """
    found = load_word_times(audio_root / spoken_lang / f"{beat_id}.mp3")
    return list(found) if found else []


# Narration pad/concat stay lossless PCM so mux is the only AAC encode.
# 48 kHz matches CLIP_A, so mux does not resample again. Stereo matches
# the AAC layout written into each beat clip.
PAD_SAMPLE_RATE = 48000
PAD_CHANNELS = 2
PAD_CODEC = "pcm_s16le"
PAD_CONTAINER = "wav"
PAD_REUSE_SLACK_S = 0.08


def padded_wav_path(pad_dir: Path, src: Path) -> Path:
    """Padded PCM path for one spoken beat. Source TTS stays ``<beat>.mp3``."""
    return Path(pad_dir) / f"{Path(src).stem}.wav"


def concat_wav_path(audio_root: Path, lang: str) -> Path:
    """Joined PCM narration track for one language."""
    return Path(audio_root) / f"{lang}.wav"


def _pad_pcm_mark() -> dict[str, int | str]:
    return {
        "codec": PAD_CODEC,
        "sample_rate": PAD_SAMPLE_RATE,
        "channels": PAD_CHANNELS,
        "container": PAD_CONTAINER,
    }


def _pad_cache_mark() -> dict[str, int | str | float | bool]:
    payload: dict[str, int | str | float | bool] = dict(_pad_pcm_mark())
    payload.update(loudness_settings_mark())
    return payload


def _pad_source_mark(dest: Path) -> Path:
    """Sidecar next to a padded WAV recording the source size, SHA-256, and PCM format."""
    return dest.with_name(dest.name + ".src")


def _pad_seconds_key(seconds: float) -> float:
    return round(float(seconds), 3)


def _write_pad_source_mark(src: Path, dest: Path, seconds: float) -> None:
    fingerprint = file_fingerprint(src)
    payload = {
        "size": fingerprint.get("size"),
        "sha256": fingerprint.get("sha256"),
        "seconds": _pad_seconds_key(seconds),
        **_pad_cache_mark(),
    }
    _atomic_write_text(_pad_source_mark(dest), json.dumps(payload, sort_keys=True) + "\n")


def _read_pad_source_mark(dest: Path) -> dict | None:
    try:
        saved = json.loads(_pad_source_mark(dest).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None
    return saved if isinstance(saved, dict) else None


def _pad_format_matches(saved: dict) -> bool:
    mark = _pad_pcm_mark()
    return all(saved.get(key) == value for key, value in mark.items())


def _pad_loudness_settings_match(saved: dict) -> bool:
    return loudness_settings_match(saved)


def _pad_saved_matches(saved: dict | None, src: Path, seconds: float | None = None) -> bool:
    if saved is None:
        return False
    fingerprint = file_fingerprint(src)
    if fingerprint.get("missing"):
        return False
    if saved.get("size") != fingerprint.get("size") or saved.get("sha256") != fingerprint.get("sha256"):
        return False
    if not _pad_format_matches(saved):
        return False
    if not _pad_loudness_settings_match(saved):
        return False
    if seconds is None:
        return True
    saved_seconds = saved.get("seconds")
    if saved_seconds is None:
        return False
    try:
        return abs(float(saved_seconds) - _pad_seconds_key(seconds)) < 0.0005
    except (TypeError, ValueError):
        return False


def _pad_source_matches(src: Path, dest: Path, seconds: float | None = None) -> bool:
    """True when the padded WAV matches this source MP3, PCM format, and loudness target."""
    return _pad_saved_matches(_read_pad_source_mark(dest), src, seconds)


def _pad_wav_ok_and_matches_duration(dest: Path, seconds: float) -> bool:
    if audio_ok is _default_audio_ok and probe_duration is _default_probe_duration:
        try:
            if not dest.is_file() or dest.stat().st_size < 256:
                return False
            dur = float(probe_duration(dest))
            return dur > 0 and abs(dur - float(seconds)) < PAD_REUSE_SLACK_S
        except (OSError, RuntimeError, ValueError):
            return False
    if not audio_ok(dest):
        return False
    try:
        return abs(probe_duration(dest) - float(seconds)) < PAD_REUSE_SLACK_S
    except (OSError, RuntimeError, ValueError):
        return False


def _unlink_quiet(*paths: Path) -> None:
    """Remove ffmpeg scratch files. A missing path is already cleaned up."""
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def drop_legacy_mp3_cache(wav_path: Path, *, keep: Path | None = None) -> None:
    """Remove a leftover padded/concat MP3 that the PCM path no longer reads."""
    wav_path = Path(wav_path)
    if wav_path.suffix.lower() != ".wav":
        return
    legacy = wav_path.with_suffix(".mp3")
    if keep is not None:
        try:
            if legacy.resolve() == Path(keep).resolve():
                return
        except OSError:
            pass
    _unlink_quiet(
        legacy,
        legacy.with_name(legacy.name + ".src"),
        legacy.with_name(legacy.name + ".stamp"),
        legacy.with_suffix(".concat.txt"),
        legacy.with_suffix(".tmp.mp3"),
    )


def pad_audio(src: Path, seconds: float, dest: Path, *, reuse: bool = True) -> Path:
    """Decode ``src`` once to PCM WAV and pad to ``seconds``.

    Reuse ``dest`` only when its duration matches, the PCM format stamp
    still matches, the loudness target still matches, and the source MP3
    still has the size and SHA-256 recorded at pad time. A re-synthesized
    file, including a same-size rewrite whose mtime was restored, is
    padded again. Copying or restoring ``audio/`` keeps the padded WAV
    warm when the source bytes did not change. A changed pad/hold length
    or loudness target also rebuilds. Legacy ``.mp3`` padded files next
    to ``dest`` are removed so cache lookup cannot pick them up. Pass
    ``reuse=False`` to force a fresh pad from the source MP3, which
    language mastering uses when one beat changed and every beat in that
    language must be measured again.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    drop_legacy_mp3_cache(dest, keep=src)
    if (
        reuse
        and dest.is_file()
        and dest.suffix.lower() == ".wav"
        and _pad_source_matches(src, dest, seconds)
        and _pad_wav_ok_and_matches_duration(dest, seconds)
    ):
        return dest
    tmp = dest.with_name(f"{dest.stem}.{os.getpid()}.{threading.get_ident()}.tmp.wav")
    try:
        with _pad_gate():
            check_call(
                [
                    "-y",
                    "-i",
                    str(src),
                    "-af",
                    f"apad=whole_dur={seconds:.3f}",
                    "-t",
                    f"{seconds:.3f}",
                    "-ar",
                    str(PAD_SAMPLE_RATE),
                    "-ac",
                    str(PAD_CHANNELS),
                    "-c:a",
                    PAD_CODEC,
                    str(tmp),
                ]
            )
        written = atomic_replace(tmp, dest)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    _write_pad_source_mark(src, written, seconds)
    drop_legacy_mp3_cache(written, keep=src)
    return written


def concat_audio_key(parts: list[Path]) -> str:
    """Stamp payload for a joined narration track. Order is part of the key."""
    return digest_obj({
        "parts": [file_fingerprint(p) for p in parts],
        "join": "concat-audio",
        **_pad_cache_mark(),
    })


def concat_audio(parts: list[Path], out_path: Path) -> Path:
    """Join padded PCM WAV beats with stream copy. No lossy re-encode."""
    out_path = Path(out_path)
    drop_legacy_mp3_cache(out_path)
    key = concat_audio_key(parts)
    if (
        out_path.suffix.lower() == ".wav"
        and stamp_ok(out_path, key)
        and audio_ok(out_path)
    ):
        print(f"concat-audio: reuse {out_path.name}")
        return out_path
    lst = out_path.with_suffix(".concat.txt")
    tmp = out_path.with_suffix(".tmp.wav")
    try:
        lst.write_text("".join(f"file '{concat_escape(p)}'\n" for p in parts), encoding="utf-8")
        check_call(
            [
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(lst),
                "-c",
                "copy",
                "-f",
                "wav",
                str(tmp),
            ]
        )
        written = atomic_replace(tmp, out_path)
        write_mark(written, key)
        drop_legacy_mp3_cache(written)
        return written
    finally:
        _unlink_quiet(lst, tmp)


def _pad_duration_matches(dest: Path, seconds: float) -> bool:
    try:
        return dest.is_file() and abs(probe_duration(dest) - float(seconds)) < PAD_REUSE_SLACK_S
    except (OSError, RuntimeError, ValueError):
        return False


def language_master_ready(
    sources: list[Path],
    durations: list[float],
    pads: list[Path],
) -> bool:
    """True when every padded beat is already mastered for the current target."""
    if not sources or len(sources) != len(durations) or len(sources) != len(pads):
        return False
    gains: list[float] = []
    for src, seconds, pad in zip(sources, durations, pads):
        pad = Path(pad)
        if not pad.is_file() or pad.suffix.lower() != ".wav":
            return False
        saved = _read_pad_source_mark(pad)
        if not _pad_saved_matches(saved, src, seconds):
            return False
        if not _pad_wav_ok_and_matches_duration(pad, seconds):
            return False
        assert saved is not None
        if not saved_plan_matches(saved):
            return False
        try:
            gains.append(float(saved["loudness_gain_db"]))
        except (KeyError, TypeError, ValueError):
            return False
    return max(gains) - min(gains) < 0.0005


def _write_pad_loudness_mark(dest: Path, plan: LoudnessPlan) -> None:
    saved = _read_pad_source_mark(dest) or {}
    saved.update(plan_mark(plan))
    _atomic_write_text(_pad_source_mark(dest), json.dumps(saved, sort_keys=True) + "\n")


def master_language_pads(
    sources: list[Path],
    pads: list[Path],
    lang: str,
) -> list[Path]:
    """Apply one loudness plan to every padded beat of ``lang``."""
    plan = master_padded_wavs(pads)
    print(f"{lang} {format_plan(plan)}")
    for pad in pads:
        _write_pad_loudness_mark(pad, plan)
    return pads


def pad_language_narration(
    sources: list[Path],
    durations: list[float],
    pad_dir: Path,
    lang: str,
    workers: int | None = None,
) -> list[Path]:
    """Pad, then master, one language. Reuse mastered WAVs when nothing changed."""
    pads = [padded_wav_path(pad_dir, src) for src in sources]
    ready = language_master_ready(sources, durations, pads)
    jobs = list(_zip_eq(sources, durations, pads, what=f"pad {lang}"))
    if ready:
        for src, _duration, dest in jobs:
            drop_legacy_mp3_cache(dest, keep=src)
        print(f"loudness: reuse {lang}")
        return pads
    pool = _pad_workers() if workers is None else max(1, int(workers))

    def _pad_one(job: tuple) -> Path:
        src, duration, dest = job
        return pad_audio(src, duration, dest, reuse=False)

    pads = _run_bounded(jobs, pool, _pad_one)
    return master_language_pads(sources, pads, lang)


def pad_lesson_narration(
    langs: list[str],
    tracks: dict[str, list[Path]],
    lang_durations: dict[str, list[float]],
    audio_root: Path,
) -> dict[str, list[Path]]:
    """Pad every selected language, then master each language as one unit.

    Beat pads may run together. Loudness mastering still waits until that
    language's pads finish so every beat shares one coherent plan.
    """
    workers = _pad_workers()
    print("pad-jobs", workers)
    prepared: list[tuple[str, list[Path], list[float], list[Path], bool]] = []
    jobs: list[tuple[Path, float, Path]] = []
    for lang in langs:
        sources = list(tracks[lang])
        durations = list(lang_durations[lang])
        pad_dir = audio_root / "padded" / lang
        pads = [padded_wav_path(pad_dir, src) for src in sources]
        ready = language_master_ready(sources, durations, pads)
        prepared.append((lang, sources, durations, pads, ready))
        if ready:
            for src, dest in _zip_eq(sources, pads, what=f"pad {lang}"):
                drop_legacy_mp3_cache(dest, keep=src)
            continue
        for src, duration, dest in _zip_eq(sources, durations, pads, what=f"pad {lang}"):
            jobs.append((src, duration, dest))

    def _pad_one(job: tuple[Path, float, Path]) -> Path:
        src, duration, dest = job
        return pad_audio(src, duration, dest, reuse=False)

    padded_paths = _run_bounded(jobs, workers, _pad_one) if jobs else []
    by_dest = {Path(path): path for path in padded_paths}
    padded: dict[str, list[Path]] = {}
    for lang, sources, _durations, pads, ready in prepared:
        if ready:
            print(f"loudness: reuse {lang}")
            padded[lang] = pads
        else:
            lang_pads = [by_dest.get(Path(dest), dest) for dest in pads]
            padded[lang] = master_language_pads(sources, lang_pads, lang)
        concat_audio(padded[lang], concat_wav_path(audio_root, lang))
    return padded


def _env_float(name: str) -> float | None:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def pad_cap() -> float | None:
    """Silence cap for `clock: shared` only. VF_PAD_CAP=1.0 limits the pad
    after each beat to about that many seconds. Unset = pad fully to the
    longest language, so every cell has the same beat lengths. The default
    per-language clock ignores this."""
    cap = _env_float("VF_PAD_CAP")
    return None if cap is None or cap < 0 else cap


# Default clock: each language keeps its own speech, then this breath.
# It is the only silence after a line. `clock: shared` does not add it;
# that path pads toward the longest language (see pad_cap).
OWN_BREATH_S = 0.4


def owns_speech_clock(lesson: dict) -> bool:
    """Per-language timing is the default for every lesson.

    Each language's beat is that language's speech plus OWN_BREATH_S.
    `clock: own` is an explicit alias. `clock: shared` opts into the
    shared clock, which pads each beat toward the longest language.
    """
    flag = str(lesson.get("clock") or "").strip().lower()
    return flag != "shared"


def speech_breath_durations(raw: dict[str, list[float]], breath: float = OWN_BREATH_S) -> dict[str, list[float]]:
    """Each language keeps its own speech length, plus one short breath."""
    return {lang: [float(d) + breath for d in vals] for lang, vals in raw.items()}


def capped_durations(raw: dict[str, list[float]], shared: list[float], cap: float | None) -> dict[str, list[float]]:
    if cap is None:
        return {lang: list(shared) for lang in raw}
    return {lang: [min(d, r + cap) for r, d in _zip_eq(vals, shared, what=f"pad-cap {lang}")] for lang, vals in raw.items()}


def hold_limits() -> tuple[float, float, bool]:
    warn = _env_float("VF_HOLD_WARN") or 20.0
    fail = _env_float("VF_HOLD_FAIL") or 30.0
    strict = os.environ.get("VF_STRICT_HOLD", "").strip().lower() in {"1", "true", "yes", "on"}
    return warn, fail, strict


def still_holds(plan: list[int], still_idx: list[int], holds: list[float]) -> list[tuple[str, float]]:
    """(stage label, seconds on screen) per still, from the caption page holds."""
    totals: dict[int, float] = {}
    for k, h in zip(still_idx, holds):
        totals[k] = totals.get(k, 0.0) + float(h)
    out = []
    for k in sorted(totals):
        label = "base" if plan == [0] else f"s{plan[min(k, len(plan) - 1)]}"
        out.append((label, totals[k]))
    return out


def write_narration_pack(lesson: dict, out_dir: Path) -> Path:
    """Sidecar the Voice connector needs: one record per beat per language."""
    jobs = []
    for lang in script_langs(lesson):
        for beat in lesson["beats"]:
            jobs.append(
                {
                    "lesson_id": lesson["id"],
                    "beat_id": beat["id"],
                    "language": lang,
                    "text": beat_text(beat, lang),
                    "dest_path": str(out_dir / "audio" / lang / f"{beat['id']}.mp3"),
                    "with_timestamps": True,
                }
            )
    path = out_dir / "narration_jobs.json"
    path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def fmt_duration(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes, rem = divmod(seconds, 60)
    if minutes < 60:
        return f"{int(minutes)}m {rem:.1f}s"
    hours, minutes = divmod(int(minutes), 60)
    return f"{hours}h {minutes}m {rem:.1f}s"


class StepClock:
    def __init__(self, report: BuildReport | None = None) -> None:
        self.report = report
        self.t0 = time.perf_counter()
        self.mark = self.t0
        self.rows: list[tuple[str, float]] = []
        self._lock = threading.Lock()

    def lap(self, name: str) -> float:
        with self._lock:
            now = time.perf_counter()
            dt = now - self.mark
            self.mark = now
            self.rows.append((name, dt))
            if self.report:
                self.report.phase(name, dt)
            print(f"timing: {name} {fmt_duration(dt)}")
            return dt

    def total(self) -> float:
        dt = time.perf_counter() - self.t0
        print(f"timing: total {fmt_duration(dt)}")
        if self.rows:
            bits = ", ".join(f"{name} {fmt_duration(sec)}" for name, sec in self.rows)
            print(f"timing: breakdown {bits}")
        return dt


def _zip_eq(*seqs, what: str):
    """Zip beat-assembly sequences and fail fast on a length mismatch."""
    lengths = [len(seq) for seq in seqs]
    if len(set(lengths)) > 1:
        raise ValueError(f"{what} lengths differ: {lengths}")
    return zip(*seqs)


def sweep_intermediates(out_dir: Path, *, videos: bool = False) -> None:
    """Drop build leftovers once the deliverables are on disk.

    Keep cells, slides, stamped beat clips, caption overlays, caption
    previews, PDFs, quizzes, SRT, covers, raw speech, and reusable
    ``audio/padded`` PCM WAV tracks so the next rebuild can skip pad and concat.
    Remove bar frames, concat lists, leftover TTS scratch files
    (*.part.mp3, *.part.mp3.words.json, *.boundary.ndjson), and stale
    padded/concat MP3 leftovers from the previous lossy path.
    ``videos`` is kept for callers; padded audio is no longer wiped after
    a successful video build. Set VF_KEEP_INTERMEDIATES=1 to skip.
    """
    if os.environ.get("VF_KEEP_INTERMEDIATES", "").strip().lower() in {"1", "true", "yes", "on"}:
        return
    if not out_dir.is_dir():
        return
    removed = 0

    def drop_tree(path: Path) -> None:
        nonlocal removed
        if not path.is_dir():
            return
        shutil.rmtree(path, ignore_errors=True)
        removed += 1

    # ``videos`` used to wipe padded audio after a successful mux. Those
    # files are now a rebuild cache: pad_audio reuses them when the source
    # MP3 and target duration still match.
    drop_tree(out_dir / "preview" / "_bars")
    audio_dir = out_dir / "audio"
    padded_root = audio_dir / "padded"
    for dirpath, _dirnames, filenames in os.walk(out_dir):
        cur_dir = Path(dirpath)
        in_audio_top = cur_dir == audio_dir
        in_padded = cur_dir == padded_root or padded_root in cur_dir.parents
        for name in filenames:
            drop = False
            if in_padded and (
                name.lower().endswith(".mp3")
                or name.endswith(".mp3.src")
                or name.endswith(".mp3.stamp")
            ):
                drop = True
            elif in_audio_top and (
                name.lower().endswith(".mp3")
                or name.endswith(".mp3.stamp")
                or name.endswith(".mp3.src")
            ):
                drop = True
            elif (
                name.endswith(".concat.txt")
                or ".tmp." in name
                or name.endswith(".tmp.mp4")
                or name.endswith(".tmp.mp3")
                or name.endswith(".tmp.wav")
                or name.endswith(".part.mp3")
                or name.endswith(".part.mp3.words.json")
                or name.endswith(".boundary.ndjson")
            ):
                drop = True
            if drop:
                (cur_dir / name).unlink(missing_ok=True)
                removed += 1
    if removed:
        print(f"cleanup: removed {removed} intermediate item(s)")


def _write_preview_pdfs(
    lid: str,
    out_root: Path,
    kinds: tuple[str, ...],
    *,
    force: bool = False,
    theme: dict | str | None = None,
    lesson: dict | None = None,
) -> None:
    try:
        written = export_preview_pdfs(
            lid, out_root, kinds, lesson=lesson, theme=theme, force=force,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"pdf skip: {exc}")
        return
    if written:
        print("pdf:", ", ".join(p.name for p in written))


def selected_voices(cells: dict) -> list[str]:
    """Narration tracks used by the selected cells, in cell order."""
    return list(dict.fromkeys(voice for voice, _, _ in cells.values()))


def narration_langs_for_cells(lesson: dict, cells: dict) -> list[str]:
    """Voices to synthesize and probe for this cut selection.

    Default all-cells builds keep every script track. Own-clock partial
    builds only need the selected voices. Shared-clock builds still need
    every participating script track so beat lengths stay aligned.
    """
    selected = selected_voices(cells)
    if not selected:
        return []
    if owns_speech_clock(lesson):
        return selected
    participating = list(script_langs(lesson))
    for voice in selected:
        if voice not in participating:
            participating.append(voice)
    return participating


def load_audio_tracks(
    lesson: dict,
    audio_root: Path,
    required: list[str],
    langs: list[str] | None = None,
    *,
    durations_out: dict[str, list[float]] | None = None,
) -> dict[str, list[Path]]:
    """Load complete narration tracks needed for this build.

    Required tracks must be readable. ``langs`` defaults to every script
    track. Pass the voices from ``narration_langs_for_cells`` so an
    own-clock ``--cells en`` build does not probe unused languages, while
    ``clock: shared`` still loads every participating track.
    """
    tracks: dict[str, list[Path]] = {}
    missing: list[str] = []
    wanted = list(langs) if langs is not None else script_langs(lesson)
    fast_probe = audio_ok is _default_audio_ok and probe_duration is _default_probe_duration
    for lang in wanted:
        parts = [audio_root / lang / f"{beat['id']}.mp3" for beat in lesson["beats"]]
        unusable: list[Path] = []
        durs: list[float] = []
        for part in parts:
            if fast_probe:
                try:
                    if not part.is_file() or part.stat().st_size < 256:
                        unusable.append(part)
                        continue
                    dur = float(probe_duration(part))
                except (OSError, RuntimeError, ValueError):
                    unusable.append(part)
                    continue
                if dur <= 0:
                    unusable.append(part)
                else:
                    durs.append(dur)
            elif not audio_ok(part):
                unusable.append(part)
        if not unusable:
            tracks[lang] = parts
            if durations_out is not None and fast_probe:
                durations_out[lang] = durs
        elif lang in required:
            missing.extend(part.relative_to(audio_root).as_posix() for part in unusable)
    if missing:
        raise RuntimeError("Missing or unreadable audio: " + ", ".join(missing))
    return tracks


def write_cell_covers(lesson_path: Path, lesson: dict, cells: dict, cell_slides: dict, out_dir: Path) -> None:
    """One 1920x1080 cover per cell: topic, slide language, speech language.

    Cover titles follow the cell name (en / zh / hk / en+zh / …), not the
    shared --labels override used when painting video slides.
    """
    cover_dir = out_dir / "covers"
    for name, (audio_lang, _sub, _slide) in cells.items():
        # Cell name already encodes mono/bilingual slide language; do not use
        # cell_slides (those follow the shared --labels override for video slides).
        slide_key = name
        dest = cover_dir / f"{lesson['id']}_{name}.png"
        write_cover(lesson_path, slide_key, audio_lang, dest, lesson=lesson)
        print("cover:", dest)


def check_holds_and_orphans(lesson, cells, lang_durations, durations, pages_fn) -> list[str]:
    """C4b: warn when one still stays on screen > VF_HOLD_WARN (20 s); with
    VF_STRICT_HOLD=1 (or --strict-hold) fail above VF_HOLD_FAIL (30 s).
    Also warn about caption sentences that would end on a 1-2 word card."""
    from anim import frame_size

    warn, fail, strict = hold_limits()
    seen: set[tuple[object, ...]] = set()
    msgs: list[str] = []
    fatal: list[str] = []
    frame = frame_size(lesson)
    for _name, (audio_lang, sub_lang, _slide) in cells.items():
        for beat, dur in _zip_eq(lesson["beats"], lang_durations.get(audio_lang, durations), what=f"holds {audio_lang}"):
            _pages, holds, plan, still_idx, _how = pages_fn(beat, dur, sub_lang, audio_lang, quiet=True)
            if plan != [0] and len(set(still_idx)) != len(plan):
                key = ("count", audio_lang, sub_lang, beat["id"])
                if key not in seen:
                    seen.add(key)
                    msgs.append(f"stills: {lesson['id']} {beat['id']} ({audio_lang}/{sub_lang}): {len(plan)} stages but captions reach {len(set(still_idx))} stills")
            for label, secs in still_holds(plan, still_idx, holds):
                hold_key = (audio_lang, beat["id"], label)
                if secs <= warn or hold_key in seen:
                    continue
                seen.add(hold_key)
                line = (
                    f"hold: {lesson['id']} beat {beat['id']} stage {label} ({audio_lang} voice) "
                    f"stays {secs:.1f}s on one still (> {warn:.0f}s); split that stage's script "
                    f"into two chunks or add a stage so the slide changes sooner"
                )
                msgs.append(line)
                if secs > fail:
                    fatal.append(line)
    for code in sorted({sub for _a, sub, _s in cells.values()}):
        n = 0
        for beat in lesson["beats"]:
            bad = caption_orphans(beat_text(beat, code), frame_size=frame)
            n += len(bad)
            for row in bad[:1]:
                msgs.append(f"orphan: {lesson['id']} {beat['id']} ({code}) last caption card is short: {row}")
        if n:
            msgs.append(f"orphan: {lesson['id']} ({code}) {n} sentence(s) end on a 1-2 word card")
    for m in msgs:
        print("warn:", m)
    if strict and fatal:
        print(f"FAIL (VF_STRICT_HOLD): {len(fatal)} still(s) over {fail:.0f}s")
        raise RuntimeError(f"{len(fatal)} still(s) exceed the strict hold limit")
    return msgs


def strict_captions_enabled(flag: bool = False) -> bool:
    """CLI --strict-captions, or VF_STRICT_CAPTIONS for module builds."""
    if flag:
        return True
    raw = str(os.environ.get("VF_STRICT_CAPTIONS", "")).strip().lower()
    return raw not in {"", "0", "false", "no", "off"}


def cached_beat_words(
    audio_root: Path | None,
    spoken_lang: str,
    beat_id: str,
) -> tuple[list[dict] | None, bool]:
    """Load ``<beat>.mp3.words.json`` when the sidecar is already on disk.

    The MP3 itself may be absent: caption-preview never calls TTS, but a
    previous build can leave Google/Edge timepoints beside the planned audio
    path. A missing sidecar is not an error.
    """
    if audio_root is None:
        return None, False
    audio = Path(audio_root) / spoken_lang / f"{beat_id}.mp3"
    sidecar = audio.with_name(audio.name + ".words.json")
    if not sidecar.is_file():
        return None, False
    return load_word_times(audio), True


def preview_beat_duration(planned: float, words: list[dict] | None) -> float:
    """Keep the YAML clock, unless cached word times run past it."""
    dur = max(float(planned), 0.05)
    if not words:
        return dur
    try:
        last = max(float(word.get("end") or 0.0) for word in words)
    except (TypeError, ValueError):
        return dur
    return max(dur, last)


def preview_beat_pages_and_holds(
    lesson: dict,
    beat: dict,
    dur: float,
    sub_lang: str,
    spoken_lang: str | None = None,
    quiet: bool = False,
    stage_cards: bool = True,
    audio_root: Path | None = None,
    words: list[dict] | None = None,
) -> tuple[list[str], list[float], list[int], list[int], str]:
    """Caption pages for --caption-preview.

    Uses cached ``.words.json`` timepoints when they exist for this beat and
    spoken language. Otherwise falls back to planned seconds and speech-weight.
    """
    from anim import frame_size

    text = beat_text(beat, sub_lang)
    keep_units = bool(lesson.get("caption_keep"))
    frame = frame_size(lesson)
    spoken = spoken_lang or sub_lang
    words_json = False
    if words is None:
        words, words_json = cached_beat_words(audio_root, spoken, str(beat.get("id") or ""))
    elif words:
        words_json = True
    dur = preview_beat_duration(dur, words)
    if str(beat.get("visual") or "") == "animated":
        from anim import pages_for_animated

        pages, holds, plan, still_idx, how = pages_for_animated(
            beat, text, dur, sub_lang, words, keep_units, frame_size=frame
        )
        if words_json and how != CAP_TIME_WORDS and not quiet:
            reason = align_word_times(dur, pages, words).reason if words else "unreadable_words"
            print(
                f"caption timing: {spoken}/{beat['id']} word match failed ({reason or 'letter_mismatch'}); speech-weight"
            )
        return pages, holds, plan, still_idx, how
    plan = stage_plan(beat, dur) if stage_cards else [0]
    if plan == [0]:
        pages = caption_pages(text, keep_units, frame_size=frame)
        holds, how = holds_for_pages(dur, pages, words)
        still_idx = [0] * max(1, len(pages))
        if words_json and how != CAP_TIME_WORDS and not quiet:
            reason = align_word_times(dur, pages, words).reason if words else "unreadable_words"
            print(
                f"caption timing: {spoken}/{beat['id']} word match failed ({reason or 'letter_mismatch'}); speech-weight"
            )
        return pages, holds, plan, still_idx, how
    chunks = stage_scripts(beat, sub_lang, len(plan))
    pages = []
    still_idx = []
    for i, chunk in enumerate(chunks):
        bits = caption_pages(chunk, keep_units, frame_size=frame)
        pages.extend(bits)
        still_idx.extend([i] * len(bits))
    shown = pages or [" "]
    holds, how = holds_for_pages(dur, shown, words)
    if words_json and how != CAP_TIME_WORDS and not quiet:
        reason = align_word_times(dur, shown, words).reason if words else "unreadable_words"
        print(
            f"caption timing: {spoken}/{beat['id']} word match failed ({reason or 'letter_mismatch'}); speech-weight"
        )
    return shown, holds, plan, still_idx or [0], how


def check_preview_holds_and_orphans(
    lesson: dict,
    cells: dict,
    stage_cards: bool = True,
    audio_root: Path | None = None,
) -> list[str]:
    """Same hold / orphan / coverage diagnostics as mux, using planned seconds.

    Cached ``.words.json`` timepoints are used when present so preview holds
    match a later mux of the same audio folder.
    """
    durations = [float(beat.get("seconds") or 12) for beat in lesson["beats"]]
    langs = list(dict.fromkeys(voice for voice, _, _ in cells.values()))
    lang_durations = {lang: list(durations) for lang in langs}

    def pages_fn(beat, dur, sub_lang, audio_lang=None, quiet=False):
        return preview_beat_pages_and_holds(
            lesson, beat, dur, sub_lang, audio_lang, quiet=quiet, stage_cards=stage_cards,
            audio_root=audio_root,
        )

    msgs = check_holds_and_orphans(lesson, cells, lang_durations, durations, pages_fn)
    seen: set[str] = set()
    for _name, (_audio, sub_lang, _slide) in cells.items():
        if sub_lang in seen:
            continue
        seen.add(sub_lang)
        for beat, dur in zip(lesson["beats"], durations):
            pages, _holds, _plan, _idx, _how = pages_fn(beat, dur, sub_lang, quiet=True)
            src = _caption_letters(beat_text(beat, sub_lang))
            got = _caption_letters("".join(pages))
            if src and got != src:
                line = f"caption coverage miss: {len(got)} of {len(src)} chars"
                print(line)
                msgs.append(line)
    return msgs


def caption_qa_path(out_dir: Path) -> Path:
    """caption_qa.json sits beside the stamped preview frames."""
    return Path(out_dir) / "preview" / "caption_qa.json"


def collect_caption_qa(
    lesson: dict,
    cells: dict,
    *,
    pages_fn,
    durations_for,
    audio_root: Path | None,
    preview: bool,
    strict: bool,
) -> dict:
    """Run the mux caption QA analyzer over every selected cell and beat."""
    from anim import frame_size

    frame = frame_size(lesson)
    rows = []
    for name, (audio_lang, sub_lang, _slide) in cells.items():
        durs = list(durations_for(audio_lang))
        for beat, planned in _zip_eq(lesson["beats"], durs, what=f"caption-qa {name}"):
            spoken = audio_lang or sub_lang
            words, words_json = cached_beat_words(audio_root, spoken, str(beat.get("id") or ""))
            dur = preview_beat_duration(planned, words) if preview else max(float(planned), 0.05)
            pages, holds, _plan, _idx, how = pages_fn(beat, planned, sub_lang, spoken, quiet=True)
            alignment = caption_alignment_mode(words_json, how)
            reason = None
            if words_json and how != CAP_TIME_WORDS:
                if words:
                    reason = align_word_times(dur, pages, words).reason or "letter_mismatch"
                else:
                    reason = "unreadable_words"
            rows.append(analyze_caption_beat(
                lang=sub_lang,
                beat_id=str(beat.get("id") or ""),
                text=beat_text(beat, sub_lang),
                pages=pages,
                holds=holds,
                duration=dur,
                alignment=alignment,
                words_json=words_json,
                fallback_reason=reason,
                cell=name,
                frame_size=frame,
            ))
    return summarize_caption_qa(
        str(lesson.get("id") or ""),
        rows,
        strict=strict,
        preview=preview,
    )


def emit_caption_qa(
    lesson: dict,
    cells: dict,
    out_dir: Path,
    *,
    pages_fn,
    durations_for,
    audio_root: Path | None,
    preview: bool,
    strict: bool,
    report: BuildReport | None = None,
) -> dict:
    """Write caption_qa.json, print the console summary, and fail when strict."""
    summary = collect_caption_qa(
        lesson, cells,
        pages_fn=pages_fn,
        durations_for=durations_for,
        audio_root=audio_root,
        preview=preview,
        strict=strict,
    )
    dest = write_caption_qa(summary, caption_qa_path(out_dir))
    for line in format_caption_qa_console(summary):
        print(line)
    print(f"caption-qa: wrote {dest}")
    if report:
        report.artifact(dest, "caption_qa")
        for row in summary.get("warnings") or []:
            report.warn(str(row.get("message") or row))
        for row in summary.get("errors") or []:
            report.warn(str(row.get("message") or row))
    if strict and summary.get("errors"):
        raise RuntimeError(
            f"strict-captions: {len(summary['errors'])} caption QA error(s)"
        )
    return summary


def lesson_has_animated(lesson: dict) -> bool:
    beats = lesson.get("beats") if isinstance(lesson, dict) else None
    if not isinstance(beats, list):
        return False
    return any(isinstance(beat, dict) and str(beat.get("visual") or "") == "animated" for beat in beats)


def require_manim_for_lesson(lesson: dict, *, slides_only: bool, caption_preview: bool) -> None:
    """Fail before slides or TTS when an animated lesson cannot render.

    Slide-only and caption-preview runs paint stills and do not call Manim.
    Lessons with no ``visual: animated`` beat stay runnable without Manim.
    """
    if slides_only or caption_preview or not lesson_has_animated(lesson):
        return
    from anim.fonts import require_manim

    require_manim()


def prepare_short(
    source: Path, root: Path, *, label_lang: str, tts: bool,
    slides_only: bool, caption_preview: bool, wanted_cells: list[str] | None,
    match_titles: bool, theme_name: str | None, report: BuildReport | None,
):
    """Validate the selected inputs before painting, encoding or calling TTS."""
    started = time.perf_counter()
    lesson = load_lesson(source)
    # In-memory hint so a still beside the YAML resolves. Not a lesson field.
    if isinstance(lesson, dict) and not lesson.get("_yaml"):
        lesson["_yaml"] = str(Path(source).resolve())
    out_dir = lesson_out_dir(lesson.get("id", source.stem), root=root)
    errors = validate(lesson, source=source)
    fatal = [error for error in errors if not error.startswith("Beat seconds")]
    if fatal:
        raise ValueError("Invalid lesson:\n - " + "\n - ".join(fatal))
    for note in errors:
        print("note:", note)
        if report:
            report.warn(note)
    require_manim_for_lesson(lesson, slides_only=slides_only, caption_preview=caption_preview)

    cells = selected_cells(lesson, wanted_cells)
    if not match_titles:
        shared = label_code(label_lang)
        cells = {
            name: (voice, captions, shared if name in {"en", "zh", "hk"} else slides)
            for name, (voice, captions, slides) in cells.items()
        }
    if report:
        report.item["lesson_id"] = lesson.get("id", source.stem)
        report.cuts(cells)
    theme = load_theme(theme_name)
    if report:
        report.item["theme"] = theme["id"]
    for label, cjk in (("Latin bold", False), ("CJK", True)):
        try:
            cover_font(32, cjk=cjk)
        except OSError as exc:
            raise RuntimeError(
                f"Cannot load the {label} cover font. Restore the bundled fonts/ files and run diagnose.py."
            ) from exc
    tracks = {}
    if not (slides_only or caption_preview):
        require_ffmpeg()
        if tts:
            backend = tts_backend()
            if backend == "google":
                google_api_key()
            if report:
                report.item["narration"] = {
                    "backend": backend,
                    "rate": tts_rate(), "pitch": tts_pitch(), "volume": tts_volume(),
                    "voices": {lang: voice_for(lang) for lang in script_langs(lesson)},
                }
        else:
            required = selected_voices(cells)
            tracks = load_audio_tracks(
                lesson, out_dir / "audio", required, langs=narration_langs_for_cells(lesson, cells),
            )
            if report:
                report.item["narration"] = {"backend": "local", "tracks": list(tracks)}
    if report:
        report.phase("preflight", time.perf_counter() - started)
    return lesson, out_dir, cells, theme, tracks


_YAML_LOADER: Any = None


def _yaml_kind(path: Path) -> str:
    """Classify ``path`` as 'minicourse', 'module', or 'lesson' in one read."""
    global _YAML_LOADER
    if path.parent.name == "minicourses":
        return "minicourse"
    if path.parent.name == "modules":
        return "module"
    try:
        import yaml

        if _YAML_LOADER is None:
            _YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
        data = yaml.load(path.read_text(encoding="utf-8-sig"), Loader=_YAML_LOADER)
    except Exception:
        return "lesson"
    if not isinstance(data, dict):
        return "lesson"
    if data.get("kind") == "minicourse":
        return "minicourse"
    if data.get("kind") == "module" or bool(data.get("lessons")):
        return "module"
    return "lesson"


def preflight(source: Path, root: Path, *, report: BuildReport, **options) -> list[Path]:
    kind = _yaml_kind(source)
    if kind in {"minicourse", "module"}:
        collection = load_module(source)
        ids = collection.get("lessons")
        if not isinstance(ids, list) or len(ids) < 2 or not all(isinstance(lid, str) for lid in ids):
            raise ValueError("A collection needs at least two lesson IDs.")
        if len(set(ids)) != len(ids):
            raise ValueError("Collection contains duplicate lesson IDs.")
        failed = []
        for lid in ids:
            child = lesson_path(lid)
            if child is None:
                failed.append(f"{lid}: lesson file missing")
                continue
            try:
                report.run(child, check_short, root, **options)
            except Exception as exc:
                failed.append(f"{lid}: {exc}")
        if failed:
            raise ValueError("Collection preflight failed:\n - " + "\n - ".join(failed))
    else:
        check_short(source, root, report=report, **options)
    print("preflight: passed", source.name)
    return []


def check_short(source: Path, root: Path, *, report: BuildReport, **options) -> None:
    keys = ("label_lang", "tts", "slides_only", "caption_preview", "wanted_cells", "match_titles", "theme_name")
    lesson, _out_dir, _cells, theme, _tracks = prepare_short(
        source, root, report=report, **{key: options[key] for key in keys}
    )
    if options.get("fit_check"):
        from validate import fit_check_warnings

        warnings = fit_check_warnings(lesson, theme=theme)
        print(f"fit-check: {len(warnings)} warning(s)")
        for warning in warnings:
            print("warn:", warning)
            print("fit-check:", warning)
            if report:
                report.warn(warning)


def build(
    lesson_path: Path,
    out_root: Path,
    label_lang: str,
    tts: bool = True,
    force_tts: bool = False,
    slides_only: bool = False,
    caption_preview: bool = False,
    wanted_cells: list[str] | None = None,
    match_titles: bool = False,
    theme_name: str | None = None,
    progress_bar: bool = True,
    stage_cards: bool = True,
    experiment_pack: bool = False,
    pack_speeds: list[float] | None = None,
    pack_nocap: bool = False,
    nocap_cells: bool = False,
    write_pdfs: bool = True,
    contact_sheet: bool = False,
    strict_captions: bool = False,
    strict_sidecars: bool = False,
    force: bool = False,
    report: BuildReport | None = None,
    *,
    engine: Mapping[str, str] | None = None,
) -> list[Path]:
    lesson, out_dir, cells, theme, tracks = prepare_short(
        lesson_path, out_root, label_lang=label_lang, tts=tts, slides_only=slides_only,
        caption_preview=caption_preview, wanted_cells=wanted_cells, match_titles=match_titles,
        theme_name=theme_name, report=report,
    )
    strict_captions = strict_captions_enabled(strict_captions)
    strict_sidecars = strict_sidecars_enabled(strict_sidecars)
    videos: list[Path] = []
    build_state: dict[str, Any] = {}
    diagnostics_recorded = False
    try:
        with caption_lines_for(lesson):
            videos = _assemble_lesson(
                lesson_path, lesson, out_dir, cells, theme, tracks, out_root,
                label_lang=label_lang, match_titles=match_titles,
                tts=tts, force_tts=force_tts, slides_only=slides_only,
                caption_preview=caption_preview, progress_bar=progress_bar,
                stage_cards=stage_cards, experiment_pack=experiment_pack,
                pack_speeds=pack_speeds, pack_nocap=pack_nocap, nocap_cells=nocap_cells,
                write_pdfs=write_pdfs, contact_sheet=contact_sheet,
                strict_captions=strict_captions, force=force, report=report,
                engine=engine, build_state=build_state,
            )
        record_lesson_build_diagnostics(
            report,
            lesson=lesson,
            out_dir=out_dir,
            cells=cells,
            slides_only=slides_only,
            caption_preview=caption_preview,
            tts=tts,
            tts_outcomes=build_state.get("tts_outcomes"),
        )
        diagnostics_recorded = True
        if strict_sidecars:
            verify_required_sidecars(
                lesson,
                out_dir,
                cells,
                slides_only=slides_only,
                caption_preview=caption_preview,
                write_pdfs=write_pdfs,
            )
        return videos
    except Exception:
        if not diagnostics_recorded:
            record_lesson_build_diagnostics(
                report,
                lesson=lesson,
                out_dir=out_dir,
                cells=cells,
                slides_only=slides_only,
                caption_preview=caption_preview,
                tts=tts,
                tts_outcomes=build_state.get("tts_outcomes"),
            )
        raise


def _assemble_lesson(
    lesson_path: Path,
    lesson: dict,
    out_dir: Path,
    cells: dict,
    theme,
    tracks,
    out_root: Path,
    *,
    label_lang: str,
    match_titles: bool,
    tts: bool,
    force_tts: bool,
    slides_only: bool,
    caption_preview: bool,
    progress_bar: bool,
    stage_cards: bool,
    experiment_pack: bool,
    pack_speeds: list[float] | None,
    pack_nocap: bool,
    nocap_cells: bool = False,
    write_pdfs: bool,
    contact_sheet: bool,
    strict_captions: bool,
    force: bool = False,
    report: BuildReport | None,
    engine: Mapping[str, str] | None = None,
    build_state: dict[str, Any] | None = None,
) -> list[Path]:
    try:
        with use_theme_fonts(theme) as theme_notes:
            return _assemble_logged(
                lesson_path, lesson, out_dir, cells, theme, tracks, out_root,
                label_lang=label_lang, match_titles=match_titles,
                tts=tts, force_tts=force_tts, slides_only=slides_only,
                caption_preview=caption_preview, progress_bar=progress_bar,
                stage_cards=stage_cards, experiment_pack=experiment_pack,
                pack_speeds=pack_speeds, pack_nocap=pack_nocap, nocap_cells=nocap_cells,
                write_pdfs=write_pdfs, contact_sheet=contact_sheet,
                strict_captions=strict_captions, force=force, report=report,
                theme_notes=theme_notes,
                engine=engine,
                build_state=build_state,
            )
    finally:
        _detach_log()


def _assemble_logged(
    lesson_path: Path,
    lesson: dict,
    out_dir: Path,
    cells: dict,
    theme,
    tracks,
    out_root: Path,
    *,
    label_lang: str,
    match_titles: bool,
    tts: bool,
    force_tts: bool,
    slides_only: bool,
    caption_preview: bool,
    progress_bar: bool,
    stage_cards: bool,
    experiment_pack: bool,
    pack_speeds: list[float] | None,
    pack_nocap: bool,
    nocap_cells: bool = False,
    write_pdfs: bool,
    contact_sheet: bool,
    strict_captions: bool,
    force: bool = False,
    report: BuildReport | None,
    theme_notes: list[str] | None = None,
    engine: Mapping[str, str] | None = None,
    build_state: dict[str, Any] | None = None,
) -> list[Path]:
    make_nocap = bool(nocap_cells or (experiment_pack and pack_nocap))
    langs = selected_voices(cells)
    audio_root = out_dir / "audio"
    _attach_log(out_dir, lesson.get("id", lesson_path.stem), out_root)
    export_lesson_quiz(lesson, out_dir)
    print("tracks:", ", ".join(langs) or "(none)")
    print("cells:", ", ".join(cells) or "(none)")
    print("titles:", "match cell language" if match_titles else f"shared {label_lang}")
    series_links = load_series_links(lesson_path, str(lesson.get("id") or ""))
    for warning in youtube_warnings(lesson, cells, series_links):
        print("warn:", warning)
        if report:
            report.warn(warning)
    for path in write_youtube_sidecars(lesson, cells, out_dir, series_links):
        print("youtube:", path)
    clock = StepClock(report)
    for note in (theme_notes or []):
        print("theme:", note)
    cell_slides: dict[str, tuple[str, str | None]] = {}
    for name, (voice, cap, slide) in cells.items():
        cell_slides[name] = bilingual_pair(voice, cap, slide)
    codes: list[tuple[str, str | None]] = []
    for pair in cell_slides.values():
        if pair not in codes:
            codes.append(pair)
    if not codes:
        fallback = label_code(label_lang)
        codes = [(fallback, None)]
    slide_sets: dict[tuple[str, str | None], list[Path]] = {}
    fit_warnings_all: list[str] = []
    preview_holds = [float(beat.get("seconds") or 12) for beat in lesson["beats"]]
    keep_folders = {code if not second else f"{code}+{second}" for code, second in codes}
    slides_root = out_dir / "slides"
    if slides_root.is_dir():
        for child in slides_root.iterdir():
            if child.is_dir() and child.name not in keep_folders:
                shutil.rmtree(child, ignore_errors=True)
    print("slide folders:", ", ".join(sorted(keep_folders)) or "(none)")
    print(f"progress: slides 0/{max(1, len(codes))} start")
    for slide_i, (code, second) in enumerate(codes, start=1):
        folder = code if not second else f"{code}+{second}"
        slide_dir = out_dir / "slides" / folder
        stamp = lesson_stamp(lesson, theme, code, second, stage_cards)
        fold_t0 = time.perf_counter()
        with capture_landscape_fit_warnings() as fit_warnings:
            if stamp_cache_reusable(
                slide_dir, stamp, lesson, stage_cards=stage_cards, durations=preview_holds,
            ):
                slide_sets[(code, second)] = list_slide_pngs(slide_dir)
                fit_warnings.extend(cached_or_measure_fit_warnings(
                    slide_dir, stamp, lesson, theme, code, second,
                    durations=preview_holds if stage_cards else None,
                    force=True,
                ))
                print("slides: reuse", slide_dir, f"({len(slide_sets[(code, second)])} png)")
                print(f"progress: slides {slide_i}/{len(codes)} {folder} reuse")
                print(f"timing: slides {folder} {fmt_duration(time.perf_counter() - fold_t0)}")
            else:
                slide_sets[(code, second)] = render_lesson_slides(
                    lesson,
                    slide_dir,
                    label_lang=code,
                    theme=theme,
                    second_lang=second,
                )
                if stage_cards:
                    write_stage_slides(
                        lesson,
                        slide_dir,
                        code,
                        preview_holds,
                        theme=theme,
                        force=True,
                        second_lang=second,
                        slide_style=lesson.get("slide_style"),
                    )
                write_stamp(slide_dir, stamp)
                write_fit_warnings(slide_dir, stamp, fit_warnings)
                print("slides:", slide_dir, "bilingual" if second else "single")
                print(f"progress: slides {slide_i}/{len(codes)} {folder}")
                print(f"timing: slides {folder} {fmt_duration(time.perf_counter() - fold_t0)}")
        for warning in fit_warnings:
            print("warn:", warning)
            if report:
                report.warn(warning)
            if warning not in fit_warnings_all:
                fit_warnings_all.append(warning)
    slides = slide_sets[codes[0]] if codes and codes[0] in slide_sets else []
    jobs_path = write_narration_pack(lesson, out_dir)
    print("narration jobs:", jobs_path)
    clock.lap("slides")
    if contact_sheet:
        from contact_sheet import write_lesson_sheets

        sheets = write_lesson_sheets(
            lesson,
            out_dir,
            yaml_path=lesson_path,
            wanted_cells=list(cells),
            match_titles=match_titles,
            label_lang=label_lang,
            theme_name=(theme.get("id") if isinstance(theme, dict) else None),
            render=False,
            measure_fit=False,
            stage_cards=stage_cards,
            extra_warnings=fit_warnings_all,
            out_root=out_root,
            force=force,
        )
        if report:
            for path in sheets.get("written") or []:
                artifact = Path(path)
                if artifact.is_file():
                    report.artifact(artifact, "contact_sheet")
        clock.lap("contact sheet")
    animated_only = bool(lesson.get("beats")) and all(
        str(b.get("visual") or "") == "animated" for b in lesson["beats"]
    )
    if (slides_only or caption_preview) and not any(slide_sets.values()):
        if animated_only and contact_sheet and slides_only:
            print("slides-only: animated scenes have no slide stills; contact sheets used placeholders")
            clock.total()
            return []
        if animated_only:
            raise RuntimeError(
                "This lesson is animated scenes only. A full build (with Manim installed) writes the video. "
                "--slides-only and --caption-preview paint slide stills, and this lesson has none."
            )
        raise RuntimeError("No slides were rendered.")
    if caption_preview:
        try:
            previews = render_caption_previews(
                lesson,
                slides,
                out_dir,
                langs=langs,
                match_titles=match_titles,
                shared_slides=slides,
                theme=theme,
                stage_cards=stage_cards,
                cells=cells,
                force=force,
            )
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"caption-preview failed: {exc}") from exc
        if not previews:
            raise RuntimeError("caption-preview failed: no frames written")
        if report:
            for preview in previews:
                report.artifact(preview, "caption_preview")
        print(f"caption-preview: wrote {len(previews)} stamped frames; skipped TTS and mux")
        warnings = check_preview_holds_and_orphans(
            lesson, cells, stage_cards=stage_cards, audio_root=audio_root,
        )
        if report:
            for warning in warnings:
                report.warn(warning)
        preview_durations = [float(beat.get("seconds") or 12) for beat in lesson["beats"]]

        def preview_pages(beat, dur, sub_lang, audio_lang=None, quiet=False):
            return preview_beat_pages_and_holds(
                lesson, beat, dur, sub_lang, audio_lang, quiet=quiet,
                stage_cards=stage_cards, audio_root=audio_root,
            )

        emit_caption_qa(
            lesson, cells, out_dir,
            pages_fn=preview_pages,
            durations_for=lambda _lang: preview_durations,
            audio_root=audio_root,
            preview=True,
            strict=strict_captions,
            report=report,
        )
        clock.lap("caption preview")
        if write_pdfs:
            _write_preview_pdfs(
                lesson["id"], out_root, ("captions",),
                force=force, theme=theme, lesson=lesson,
            )
        write_cell_covers(lesson_path, lesson, cells, cell_slides, out_dir)
        sweep_intermediates(out_dir)
        clock.lap("covers")
        clock.total()
        return []
    if slides_only:
        if report:
            for images in slide_sets.values():
                for image in images:
                    report.artifact(image, "slide")
        print(f"slides-only: wrote {sum(len(v) for v in slide_sets.values())} PNG files; skipped TTS and mux")
        if write_pdfs:
            _write_preview_pdfs(
                lesson["id"], out_root, ("slides",),
                force=force, theme=theme, lesson=lesson,
            )
        write_cell_covers(lesson_path, lesson, cells, cell_slides, out_dir)
        sweep_intermediates(out_dir)
        clock.lap("covers")
        clock.total()
        return []
    probed_raw_len: dict[str, list[float]] = {}
    if tts:
        audio_langs = narration_langs_for_cells(lesson, cells)
        print("tts: preparing narration")
        with _TTS_LESSON_LOCK:
            synthesize_lesson(lesson, audio_root, overwrite=force_tts, langs=audio_langs)
            if build_state is not None:
                build_state["tts_outcomes"] = list(last_tts_outcomes())
        tracks = load_audio_tracks(
            lesson, audio_root, audio_langs, langs=audio_langs, durations_out=probed_raw_len,
        )
    clock.lap("speech")
    raw_len = {
        lang: probed_raw_len[lang] if lang in probed_raw_len else [probe_duration(path) for path in parts]
        for lang, parts in tracks.items()
    }
    durations = [max(values) for values in _zip_eq(*raw_len.values(), what="speech durations")]
    cap = pad_cap()
    if owns_speech_clock(lesson):
        lang_durations = speech_breath_durations(raw_len)
        durations = [max(values) for values in _zip_eq(*lang_durations.values(), what="speech clocks")]
        print(f"clock: own speech + {OWN_BREATH_S:.1f}s breath (no shared pad)")
        for lang, raws in raw_len.items():
            held = ", ".join(
                f"{beat['id']} {raw:.1f}+{OWN_BREATH_S:.1f}s"
                for beat, raw in _zip_eq(lesson["beats"], raws, what=f"clock {lang}")
            )
            print(f"clock: {lang} {held}")
    else:
        lang_durations = capped_durations(raw_len, durations, cap)
        if cap is not None:
            saved = {lang: sum(durations) - sum(lang_durations[lang]) for lang in langs}
            print("pad-cap:", cap, "s;", ", ".join(f"{k} -{v:.1f}s" for k, v in saved.items()))
    padded = pad_lesson_narration(langs, tracks, lang_durations, audio_root)
    tracks = padded

    non_anim_beats = [b for b in lesson["beats"] if str(b.get("visual") or "") != "animated"]
    non_anim_durs = [d for b, d in zip(lesson["beats"], durations) if str(b.get("visual") or "") != "animated"]
    non_anim_previews = [p for b, p in zip(lesson["beats"], preview_holds) if str(b.get("visual") or "") != "animated"]
    stage_plans_already_satisfied = bool(stage_cards) and (
        [stage_plan(b, d) for b, d in zip(non_anim_beats, non_anim_durs)]
        == [stage_plan(b, p, force=True) for b, p in zip(non_anim_beats, non_anim_previews)]
    )
    for code, second in codes:
        folder = code if not second else f"{code}+{second}"
        if stage_cards and not stage_plans_already_satisfied:
            write_stage_slides(
                lesson,
                out_dir / "slides" / folder,
                code,
                durations,
                theme=theme,
                second_lang=second,
                slide_style=lesson.get("slide_style"),
            )
        print("stage stills:", out_dir / "slides" / folder)
    clock.lap("stage stills")

    from anim import frame_size

    frame = frame_size(lesson)
    memo_lock = threading.Lock()
    word_times_cache: dict[tuple[str, str], list] = {}
    pages_cache: dict[tuple[str, float, str, str], tuple[list[str], list[float], list[int], list[int], str]] = {}
    warned_align: set[tuple[str, str]] = set()

    def _cached_word_times(spoken: str, beat_id: str) -> list:
        key = (spoken, beat_id)
        with memo_lock:
            if key in word_times_cache:
                return word_times_cache[key]
        found = load_word_times(audio_root / spoken / f"{beat_id}.mp3")
        words: list = list(found) if found else []
        with memo_lock:
            word_times_cache.setdefault(key, words)
            return word_times_cache[key]

    def beat_pages_and_holds(
        beat: dict,
        dur: float,
        sub_lang: str,
        spoken_lang: str | None = None,
        quiet: bool = False,
    ) -> tuple[list[str], list[float], list[int], list[int], str]:
        # Captions are sub_lang. Word times come from the spoken MP3 so a
        # bilingual cell follows that cell's voice. A mismatch falls back.
        spoken = spoken_lang or sub_lang
        beat_id = str(beat["id"])
        ckey = (beat_id, round(float(dur), 6), sub_lang, spoken)
        with memo_lock:
            cached = pages_cache.get(ckey)
        if cached is not None:
            pages, holds, plan, still_idx, how = cached
            if not quiet and how != CAP_TIME_WORDS:
                words = _cached_word_times(spoken, beat_id)
                if words:
                    with memo_lock:
                        first_warn = (spoken, beat_id) not in warned_align
                        if first_warn:
                            warned_align.add((spoken, beat_id))
                    if first_warn:
                        reason = align_word_times(dur, pages, words).reason or "letter_mismatch"
                        print(
                            f"caption timing: {spoken}/{beat_id} word match failed ({reason}); speech-weight"
                        )
            return cached
        words = _cached_word_times(spoken, beat_id)
        text = beat_text(beat, sub_lang)
        keep_units = bool(lesson.get("caption_keep"))
        if str(beat.get("visual") or "") == "animated":
            from anim import pages_for_animated

            pages, holds, plan, still_idx, how = pages_for_animated(
                beat, text, dur, sub_lang, words, keep_units, frame_size=frame
            )
            result = (pages, holds, plan, still_idx, how)
        else:
            plan = stage_plan(beat, dur) if stage_cards else [0]
            if plan == [0]:
                pages = caption_pages(text, keep_units, frame_size=frame)
                holds, how = holds_for_pages(dur, pages, words)
                still_idx = [0] * max(1, len(pages))
            else:
                chunks = stage_scripts(beat, sub_lang, len(plan))
                pages, holds, still_idx, how = pages_for_stages(
                    text, dur, len(plan), chunks=chunks, words=words, keep_units=keep_units,
                    frame_size=frame,
                )
            result = (pages, holds, plan, still_idx, how)
        with memo_lock:
            pages_cache[ckey] = result
        if words and how != CAP_TIME_WORDS and not quiet:
            with memo_lock:
                first_warn = (spoken, beat_id) not in warned_align
                if first_warn:
                    warned_align.add((spoken, beat_id))
            if first_warn:
                reason = align_word_times(dur, pages, words).reason or "letter_mismatch"
                print(
                    f"caption timing: {spoken}/{beat_id} word match failed ({reason}); speech-weight"
                )
        return result

    def cues(spoken_lang: str, caption_lang: str) -> list[tuple[float, float, str]]:
        t = 0.0
        out = []
        for beat, d in _zip_eq(lesson["beats"], lang_durations.get(spoken_lang, durations), what=f"cues {spoken_lang}"):
            pages, holds, _plan, _idx, _how = beat_pages_and_holds(beat, d, caption_lang, spoken_lang)
            for page, hold in _zip_eq(pages, holds, what=f"cue holds {beat['id']}"):
                h = max(float(hold), 0.001)
                span = max(h - 0.02, min(h, 0.35))
                out.append((t, t + span, page))
                t += float(hold)
        return out

    from mux import clip_fps

    workers = _clip_workers()
    print(
        "motion: dissolve",
        os.environ.get("VF_STILL_FADE", "0.18"),
        "beat-fade",
        os.environ.get("VF_BEAT_FADE", "0"),
        "fps",
        clip_fps(),
        "clip-jobs",
        workers,
    )
    videos = []
    warnings = check_holds_and_orphans(lesson, cells, lang_durations, durations, beat_pages_and_holds)
    if report:
        for warning in warnings:
            report.warn(warning)
    if strict_captions:
        emit_caption_qa(
            lesson, cells, out_dir,
            pages_fn=beat_pages_and_holds,
            durations_for=lambda lang: lang_durations.get(lang, durations),
            audio_root=audio_root,
            preview=False,
            strict=True,
            report=report,
        )
    srt_dir = out_dir / "srt"
    srt_dir.mkdir(parents=True, exist_ok=True)
    n_beats = len(lesson["beats"])
    n_cells = max(1, len(cells))
    cell_jobs = _cell_workers()
    effective_cell_jobs = min(cell_jobs, n_cells)
    clip_jobs = _cell_clip_workers(effective_cell_jobs)
    print("cell-jobs", effective_cell_jobs)
    report_lock = threading.Lock()

    def _report_video(name: str, dest: Path, duration: float, reused: bool) -> None:
        if not report:
            return
        with report_lock:
            report.video(name, dest, duration, reused)

    def _encode_one_cell(cell_i: int, name: str, audio_lang: str, sub_lang: str, slide_lang: str) -> list[Path]:
        from slides.spec import frame_spec_for_lesson, use_frame

        cell_videos: list[Path] = []
        with use_frame(frame_spec_for_lesson(lesson)):
            code, second = cell_slides.get(name, (slide_lang, None))
            folder = code if not second else f"{code}+{second}"
            slide_dir = out_dir / "slides" / folder
            stamp_dir = out_dir / "captions" / name
            clip_dir = out_dir / "clips" / name
            clips: list[Path] = []
            nocap_clips: list[Path] = []
            parts = tracks[audio_lang]
            pending: list[tuple] = []
            cell_durs = lang_durations.get(audio_lang, durations)
            for i, (beat, dur, audio) in enumerate(_zip_eq(lesson["beats"], cell_durs, parts, what=f"beats {name}"), start=1):
                pages, holds, plan, still_idx, cap_time = beat_pages_and_holds(
                    beat, dur, sub_lang, audio_lang
                )
                print(f"captions {name}/{beat['id']}: {len(pages)} cards ({cap_time})")
                if str(beat.get("visual") or "") == "animated":
                    from anim import anim_cache_dir, animated_clip_key, render_animated_clip

                    spoken_words = _cached_word_times(audio_lang, str(beat["id"]))
                    cache = anim_cache_dir(out_dir, lesson)
                    clip = clip_dir / f"{i:02d}_{beat['id']}.mp4"
                    clip_key = animated_clip_key(
                        beat, lesson, code, holds, still_idx, pages, audio,
                        captions=True, progress_bar=progress_bar, words=spoken_words,
                    )
                    clips.append(clip)
                    if _reuse_video(clip, clip_key):
                        print(f"clip: reuse {clip.name}")
                    else:
                        print(f"clip: start {clip.name} (animated)", flush=True)
                        with _clip_gate():
                            render_animated_clip(
                                beat, lesson, label_lang_code=code, holds=holds, still_idx=still_idx,
                                pages=pages, audio=audio, dest=clip, cache_dir=cache,
                                captions=True, progress_bar=progress_bar, words=spoken_words,
                            )
                        write_mark(clip, clip_key)
                    if make_nocap:
                        raw_clip = clip_dir / f"{i:02d}_{beat['id']}_nocap.mp4"
                        raw_key = animated_clip_key(
                            beat, lesson, code, holds, still_idx, pages, audio,
                            captions=False, progress_bar=progress_bar, words=spoken_words,
                        )
                        nocap_clips.append(raw_clip)
                        if _reuse_video(raw_clip, raw_key):
                            print(f"clip: reuse {raw_clip.name}")
                        else:
                            with _clip_gate():
                                render_animated_clip(
                                    beat, lesson, label_lang_code=code, holds=holds, still_idx=still_idx,
                                    pages=pages, audio=audio, dest=raw_clip, cache_dir=cache,
                                    captions=False, progress_bar=progress_bar, words=spoken_words,
                                )
                            write_mark(raw_clip, raw_key)
                    continue
                if str(beat.get("visual") or "") == "video_clip":
                    from slides.stamps import beat_stamp
                    from video_clip import render_video_clip_beat, video_clip_key

                    yaml_hint = Path(str(lesson.get("_yaml") or lesson_path))
                    clip = clip_dir / f"{i:02d}_{beat['id']}.mp4"
                    backdrop_stamp = beat_stamp(
                        beat, code, second, theme, None,
                        format=lesson.get("format"),
                        slide_style=lesson.get("slide_style"),
                        lesson=lesson,
                    )
                    clip_key = video_clip_key(
                        beat, lesson, lang=audio_lang, slide_lang=code, second=second,
                        pages=pages, holds=holds, audio=audio,
                        captions=True, progress_bar=progress_bar, frame=frame,
                        backdrop_stamp=backdrop_stamp, yaml_path=yaml_hint, theme=theme,
                        index=i, n=n_beats,
                    )
                    clips.append(clip)
                    if _reuse_video(clip, clip_key):
                        print(f"clip: reuse {clip.name}")
                    else:
                        print(f"clip: start {clip.name} (video_clip)", flush=True)
                        with _clip_gate():
                            render_video_clip_beat(
                                beat, lesson, lang=audio_lang, slide_lang=code, dest=clip, audio=audio,
                                duration=dur, pages=pages, holds=holds, yaml_path=yaml_hint,
                                captions=True, progress_bar=progress_bar, theme=theme,
                                frame=frame, second_lang=second, index=i, n=n_beats,
                            )
                        write_mark(clip, clip_key)
                    if make_nocap:
                        raw_clip = clip_dir / f"{i:02d}_{beat['id']}_nocap.mp4"
                        raw_key = video_clip_key(
                            beat, lesson, lang=audio_lang, slide_lang=code, second=second,
                            pages=pages, holds=holds, audio=audio,
                            captions=False, progress_bar=progress_bar, frame=frame,
                            backdrop_stamp=backdrop_stamp, yaml_path=yaml_hint, theme=theme,
                            index=i, n=n_beats,
                        )
                        nocap_clips.append(raw_clip)
                        if _reuse_video(raw_clip, raw_key):
                            print(f"clip: reuse {raw_clip.name}")
                        else:
                            with _clip_gate():
                                render_video_clip_beat(
                                    beat, lesson, lang=audio_lang, slide_lang=code, dest=raw_clip, audio=audio,
                                    duration=dur, pages=pages, holds=holds, yaml_path=yaml_hint,
                                    captions=False, progress_bar=progress_bar, theme=theme,
                                    frame=frame, second_lang=second, index=i, n=n_beats,
                                )
                            write_mark(raw_clip, raw_key)
                    continue
                base = stills_for_beat(slide_dir, i, beat, plan)
                if not base:
                    raise RuntimeError(f"Missing slide for {name}/{beat['id']}")
                stills = [base[min(k, len(base) - 1)] for k in still_idx]
                stamped: list[Path] = []
                for j, (still, page) in enumerate(_zip_eq(stills, pages, what=f"captions {name}/{beat['id']}"), start=1):
                    dest = stamp_dir / f"{i:02d}_{beat['id']}_{j:02d}.png"
                    stamp_caption(still, page, dest, frame[0], frame[1])
                    stamped.append(dest)
                    _publish_caption_preview(dest, still, out_dir / "preview" / folder, j, len(pages))
                clip = clip_dir / f"{i:02d}_{beat['id']}.mp4"
                clip_key = _clip_key(
                    stamped, holds, audio, progress_bar, cap="on", cap_time=cap_time, size=frame,
                )
                clips.append(clip)
                if _reuse_video(clip, clip_key):
                    print(f"clip: reuse {clip.name}")
                else:
                    pending.append((clip, stamped, holds, audio, clip_key, f"{name}/{beat['id']}", progress_bar, frame))
                if make_nocap:
                    raw_clip = clip_dir / f"{i:02d}_{beat['id']}_nocap.mp4"
                    raw_key = _clip_key(
                        stills[: len(holds)], holds, audio, progress_bar, cap="off", cap_time=cap_time, size=frame,
                    )
                    nocap_clips.append(raw_clip)
                    if _reuse_video(raw_clip, raw_key):
                        print(f"clip: reuse {raw_clip.name}")
                    else:
                        pending.append(
                            (
                                raw_clip,
                                stills[: len(holds)],
                                holds,
                                audio,
                                raw_key,
                                f"{name}/{beat['id']}_nocap",
                                progress_bar,
                                frame,
                            )
                        )
            if pending:
                print(f"progress: clip {cell_i}/{n_cells} 0/{n_beats} {name} encode {len(pending)}")
                _encode_clips(pending, clip_jobs, cell_i, n_cells, n_beats)
            dest = out_dir / "cells" / f"{lesson['id']}_{name}.mp4"
            print(f"concat: {name} ({len(clips)} beats)")
            print(f"progress: concat {cell_i}/{n_cells} {name}")
            cell_join_key = join_key(clips)
            reused_dur = _reuse_video_duration(dest, cell_join_key)
            if reused_dur is not None:
                reused = True
                print(f"concat: reuse {dest.name}")
                duration = reused_dur
            else:
                reused = False
                if concat_clips is _default_concat_clips:
                    concat_clips(clips, dest, key=cell_join_key)
                else:
                    concat_clips(clips, dest)
                    write_mark(dest, cell_join_key)
                duration = probe_duration(dest)
            write_srt(cues(audio_lang, sub_lang), srt_dir / f"{name}.srt")
            print("cell:", dest, f"({duration:.1f}s)")
            _report_video(name, dest, duration, reused)
            cell_videos.append(dest)
            if make_nocap and nocap_clips:
                off = out_dir / "cells" / f"{lesson['id']}_{name}_nocap.mp4"
                print(f"concat: {name}_nocap ({len(nocap_clips)} beats)")
                off_key = join_key(nocap_clips)
                off_reused_dur = _reuse_video_duration(off, off_key)
                if off_reused_dur is not None:
                    reused = True
                    print(f"concat: reuse {off.name}")
                    duration = off_reused_dur
                else:
                    reused = False
                    if concat_clips is _default_concat_clips:
                        concat_clips(nocap_clips, off, key=off_key)
                    else:
                        concat_clips(nocap_clips, off)
                        write_mark(off, off_key)
                    duration = probe_duration(off)
                print("cell:", off, f"({duration:.1f}s)")
                _report_video(f"{name}_nocap", off, duration, reused)
                cell_videos.append(off)
            clock.lap(f"video {name}")
        return cell_videos

    cell_specs = [
        (cell_i, name, audio_lang, sub_lang, slide_lang)
        for cell_i, (name, (audio_lang, sub_lang, slide_lang)) in enumerate(cells.items(), start=1)
    ]

    if any(str(b.get("visual") or "") == "animated" for b in lesson["beats"]):
        import anim
        import anim.runner as anim_runner

        if anim.render_animated_clip is anim_runner.render_animated_clip:
            from anim import anim_cache_dir, animated_clip_key, render_silent_movies_batch
            from anim.cache import _silent_path, cache_key, step_durations
            from anim.fonts import _manim_version, require_manim
            from scene_registry import scene_spec, schedule_marks, step_count

            cache = anim_cache_dir(out_dir, lesson)
            fps = int(clip_fps())
            silent_jobs: list[dict[str, Any]] = []
            manim_ver: str | None = None
            for _cell_i, name, audio_lang, sub_lang, slide_lang in cell_specs:
                code, _second = cell_slides.get(name, (slide_lang, None))
                clip_dir = out_dir / "clips" / name
                parts = tracks[audio_lang]
                cell_durs = lang_durations.get(audio_lang, durations)
                for i, (beat, dur, audio) in enumerate(
                    _zip_eq(lesson["beats"], cell_durs, parts, what=f"anim batch {name}"), start=1
                ):
                    if str(beat.get("visual") or "") != "animated":
                        continue
                    pages, holds, _plan, still_idx, _cap_time = beat_pages_and_holds(
                        beat, dur, sub_lang, audio_lang, quiet=True
                    )
                    spoken_words = _cached_word_times(audio_lang, str(beat["id"]))
                    clip = clip_dir / f"{i:02d}_{beat['id']}.mp4"
                    clip_key = animated_clip_key(
                        beat, lesson, code, holds, still_idx, pages, audio,
                        captions=True, progress_bar=progress_bar, words=spoken_words,
                    )
                    needs_render = not _reuse_video(clip, clip_key)
                    if not needs_render and make_nocap:
                        raw_clip = clip_dir / f"{i:02d}_{beat['id']}_nocap.mp4"
                        raw_key = animated_clip_key(
                            beat, lesson, code, holds, still_idx, pages, audio,
                            captions=False, progress_bar=progress_bar, words=spoken_words,
                        )
                        needs_render = not _reuse_video(raw_clip, raw_key)
                    if not needs_render:
                        continue
                    if manim_ver is None:
                        require_manim()
                        manim_ver = _manim_version()
                    n = step_count(beat)
                    durs = step_durations(holds, still_idx, n)
                    marks = schedule_marks(beat, durs, spoken_words)
                    spec = scene_spec(beat, code)
                    key = cache_key(spec, durs, code, frame, manim_ver, marks)
                    silent = _silent_path(cache, code, str(beat.get("id") or "beat"), key)
                    silent_jobs.append(
                        {
                            "beat": beat,
                            "spec": spec,
                            "durs": durs,
                            "marks": marks,
                            "frame": frame,
                            "fps": fps,
                            "dest": silent,
                            "key": key,
                        }
                    )
            if silent_jobs:
                render_silent_movies_batch(silent_jobs)

    def _run_cell_spec(spec: tuple) -> list[Path]:
        cell_i, name, audio_lang, sub_lang, slide_lang = spec
        return _encode_one_cell(cell_i, name, audio_lang, sub_lang, slide_lang)

    if effective_cell_jobs <= 1 or len(cell_specs) <= 1:
        for cell_spec in cell_specs:
            videos.extend(_encode_one_cell(*cell_spec))
    else:
        for cell_videos in _run_bounded(cell_specs, effective_cell_jobs, _run_cell_spec):
            videos.extend(cell_videos)
    if experiment_pack:
        csv_path = write_experiment_pack(out_dir, lesson["id"], cells, pack_speeds, sources=videos)
        packed = pack_videos(csv_path)
        if report:
            for path in packed:
                report.video(path.stem, path, probe_duration(path))
        videos.extend(packed)
        print("experiment-pack:", csv_path)
        clock.lap("experiment pack")
    write_cell_covers(lesson_path, lesson, cells, cell_slides, out_dir)
    sweep_intermediates(out_dir, videos=True)
    clock.lap("covers")
    write_lesson_build_manifest(
        out_dir,
        yaml_path=lesson_path,
        lesson_id=str(lesson.get("id") or lesson_path.stem),
        engine=engine,
    )
    clock.total()
    return videos


_STRICT_SIDECARS_ON = {"1", "true", "yes", "on"}


def strict_sidecars_enabled(flag: bool = False) -> bool:
    """CLI --strict-sidecars, or VF_STRICT_SIDECARS for nested module builds."""
    if flag:
        return True
    raw = str(os.environ.get("VF_STRICT_SIDECARS", "")).strip().lower()
    return raw in _STRICT_SIDECARS_ON


def _finite_float(value: float) -> bool:
    return value == value and value not in (float("inf"), float("-inf"))


def _nonempty_file(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def expected_lesson_sidecars(
    lesson: dict,
    out_dir: Path,
    cells: dict,
    *,
    slides_only: bool = False,
    caption_preview: bool = False,
    write_pdfs: bool = True,
) -> list[tuple[str, Path]]:
    """Sidecars this lesson mode is expected to leave on disk."""
    lid = str(lesson.get("id") or Path(out_dir).name)
    out_dir = Path(out_dir)
    expected: list[tuple[str, Path]] = [
        ("quiz", out_dir / "quiz" / f"{lid}_quiz.csv"),
        ("quiz", out_dir / "quiz" / f"{lid}_quiz.html"),
        ("quiz", out_dir / "quiz" / f"{lid}_quiz_key.html"),
    ]
    animated_only = bool(lesson.get("beats")) and all(
        isinstance(beat, dict) and str(beat.get("visual") or "") == "animated"
        for beat in lesson["beats"]
    )
    if not (animated_only and slides_only):
        for name in cells:
            expected.append(("cover", out_dir / "covers" / f"{lid}_{name}.png"))
            if not slides_only and not caption_preview:
                expected.append(("srt", out_dir / "srt" / f"{name}.srt"))
    else:
        for name in cells:
            if not slides_only and not caption_preview:
                expected.append(("srt", out_dir / "srt" / f"{name}.srt"))
    if write_pdfs and (slides_only or caption_preview) and not (animated_only and slides_only):
        kind = "captions" if caption_preview else "slides"
        slides_root = out_dir / "slides"
        folders: list[str] = []
        if slides_root.is_dir():
            folders = sorted(child.name for child in slides_root.iterdir() if child.is_dir())
        if not folders:
            folders = [
                code if not second else f"{code}+{second}"
                for code, second in (
                    (slide, None) for _voice, _cap, slide in cells.values()
                )
            ]
        seen_pdf: set[str] = set()
        for folder in folders:
            dest = out_dir / "pdf" / f"{lid}_{folder.replace('+', '-')}_{kind}.pdf"
            key = dest.as_posix()
            if key not in seen_pdf:
                seen_pdf.add(key)
                expected.append(("pdf", dest))
    if not slides_only and not caption_preview:
        expected.append(("manifest", out_dir / BUILD_MANIFEST_NAME))
        if lesson_has_animated(lesson):
            from anim.spec import anim_cache_dir

            expected.append(("silent_movie", anim_cache_dir(out_dir, lesson)))
    return expected


def missing_required_sidecars(
    lesson: dict,
    out_dir: Path,
    cells: dict,
    *,
    slides_only: bool = False,
    caption_preview: bool = False,
    write_pdfs: bool = True,
) -> list[str]:
    """Return human-readable problems for missing or empty required sidecars."""
    problems: list[str] = []
    for kind, path in expected_lesson_sidecars(
        lesson,
        out_dir,
        cells,
        slides_only=slides_only,
        caption_preview=caption_preview,
        write_pdfs=write_pdfs,
    ):
        if kind == "silent_movie":
            movies = [
                movie
                for movie in Path(path).rglob("*.mp4")
                if movie.is_file() and movie.stat().st_size > 0
            ] if Path(path).is_dir() else []
            if not movies:
                problems.append("silent_movie: missing animated cache movies")
            continue
        if not path.is_file():
            problems.append(f"{kind}: missing {path.name}")
        elif path.stat().st_size <= 0:
            problems.append(f"{kind}: empty {path.name}")
    return problems


def verify_required_sidecars(
    lesson: dict,
    out_dir: Path,
    cells: dict,
    *,
    slides_only: bool = False,
    caption_preview: bool = False,
    write_pdfs: bool = True,
) -> None:
    problems = missing_required_sidecars(
        lesson,
        out_dir,
        cells,
        slides_only=slides_only,
        caption_preview=caption_preview,
        write_pdfs=write_pdfs,
    )
    if problems:
        raise RuntimeError("strict-sidecars: " + "; ".join(problems))


def _record_build_manifest_sidecar(report: BuildReport, out_dir: Path) -> None:
    manifest = Path(out_dir) / BUILD_MANIFEST_NAME
    if not manifest.is_file():
        return
    relative = report._root_relative(manifest, f"{Path(out_dir).name}/{BUILD_MANIFEST_NAME}")
    entry = {"kind": "manifest", "path": relative}
    sidecars = report.item.setdefault("sidecars", [])
    artifacts = report.item.setdefault("artifacts", [])
    if entry not in sidecars:
        sidecars.append(dict(entry))
    if entry not in artifacts:
        artifacts.append(dict(entry))


def _loudness_from_pad(wav: Path) -> dict[str, Any] | None:
    saved = _read_pad_source_mark(wav)
    if not saved:
        return None
    payload: dict[str, Any] = {}
    for key in (
        "loudness_gain_db",
        "loudness_limited",
        "loudness_skipped",
        "target_lufs",
        "true_peak_dbtp",
        "loudness_enabled",
    ):
        if key in saved:
            payload[key] = saved[key]
    return payload or None


def _tts_outcome_for(lang: str, beat_id: str, audio: Path) -> Any:
    target = Path(audio)
    for outcome in last_tts_outcomes():
        if outcome.language != lang or outcome.beat_id != str(beat_id):
            continue
        try:
            if Path(outcome.path).resolve() == target.resolve():
                return outcome
        except OSError:
            if Path(outcome.path) == target:
                return outcome
    return None


def _tts_outcome_key(lang: str, beat_id: str, audio: Path) -> tuple[str, str, str]:
    target = Path(audio)
    try:
        resolved = str(target.resolve())
    except OSError:
        resolved = str(target)
    return (lang, str(beat_id), resolved)


def record_lesson_build_diagnostics(
    report: BuildReport | None,
    *,
    lesson: dict,
    out_dir: Path,
    cells: dict,
    slides_only: bool = False,
    caption_preview: bool = False,
    tts: bool = True,
    tts_outcomes: list[Any] | None = None,
) -> None:
    """Fill schema v2 sidecar, beat, and loudness slots without extra TTS."""
    if report is None or not report.active:
        return
    try:
        report.record_sidecars(out_dir)
        _record_build_manifest_sidecar(report, out_dir)
    except Exception as exc:  # noqa: BLE001
        report.warn(f"sidecar listing skipped: {exc}")
    beats = lesson.get("beats") if isinstance(lesson, dict) else None
    if not isinstance(beats, list):
        return
    skip_reason = "caption-preview" if caption_preview else "slides-only" if slides_only else ""
    if skip_reason:
        for beat in beats:
            if isinstance(beat, dict) and beat.get("id"):
                report.record_beat_status(
                    str(beat["id"]),
                    "skipped",
                    diagnostics={"reason": skip_reason},
                )
        return
    langs = list(dict.fromkeys(
        voice for voice, _captions, _slides in cells.values()
    )) if cells else []
    audio_root = Path(out_dir) / "audio"
    backend = tts_backend() if tts else "local"
    narration = report.item.get("narration")
    if isinstance(narration, dict) and narration.get("backend"):
        backend = str(narration["backend"])
    outcomes = last_tts_outcomes() if tts_outcomes is None else tts_outcomes
    outcomes_by_key: dict[tuple[str, str, str], Any] = {}
    for item in outcomes:
        key = _tts_outcome_key(item.language, item.beat_id, Path(item.path))
        outcomes_by_key.setdefault(key, item)
    for lang in langs:
        for beat in beats:
            if not isinstance(beat, dict) or not beat.get("id"):
                continue
            beat_id = str(beat["id"])
            mp3 = audio_root / lang / f"{beat_id}.mp3"
            wav = audio_root / "padded" / lang / f"{beat_id}.wav"
            diagnostics: dict[str, Any] = {}
            sidecar_status = None
            loudness = None
            error = None
            status = "ok"
            outcome = outcomes_by_key.get(_tts_outcome_key(lang, beat_id, mp3))
            if outcome is not None:
                sidecar_status = outcome.sidecar_status
                backend = outcome.backend or backend
                diagnostics["cache_hit"] = bool(outcome.cache_hit)
                if outcome.warning:
                    diagnostics["warning"] = outcome.warning
            elif mp3.is_file():
                try:
                    sidecar_status = check_sidecar_status(mp3, cache_hit=True, language=lang)
                except Exception as exc:  # noqa: BLE001
                    sidecar_status = "unreadable"
                    diagnostics["sidecar_error"] = str(exc)
            else:
                status = "failed"
                error = f"missing audio {lang}/{beat_id}.mp3"
            if wav.is_file():
                try:
                    silence = measure_wav_silence(wav)
                    diagnostics["silence"] = {
                        key: (None if isinstance(value, float) and not _finite_float(value) else value)
                        for key, value in silence.as_dict().items()
                    }
                except Exception as exc:  # noqa: BLE001
                    diagnostics["silence_error"] = str(exc)
                loudness = _loudness_from_pad(wav)
            report.record_beat_status(
                beat_id,
                status,
                lang=lang,
                error=error,
                tts_backend=backend,
                tts_sidecar=sidecar_status,
                loudness=loudness,
                diagnostics=diagnostics,
            )


def record_collection_sidecars(report: BuildReport | None, source: Path, root: Path) -> None:
    """Record module/minicourse sidecars on the active collection item."""
    if report is None or not report.active:
        return
    try:
        data = load_lesson(source)
    except Exception:
        return
    lid = str(data.get("id") or source.stem)
    if is_module(source):
        out_dir = lesson_out_dir(lid, module=True, root=root)
    else:
        out_dir = lesson_out_dir(lid, module=False, root=root)
    if out_dir.is_dir():
        try:
            report.record_sidecars(out_dir)
            _record_build_manifest_sidecar(report, out_dir)
        except Exception as exc:  # noqa: BLE001
            report.warn(f"sidecar listing skipped: {exc}")


def discover_batch_paths(*, lessons: bool, collections: bool) -> list[Path]:
    """Lesson YAMLs and, when requested, module and minicourse collections."""
    paths: list[Path] = []
    seen: set[Path] = set()
    groups: list[list[Path]] = []
    if lessons:
        groups.append(list(catalog.iter_lesson_paths()))
    if collections:
        groups.append(list(catalog.iter_module_paths()))
        groups.append(list(catalog.iter_minicourse_paths()))
    for group in groups:
        for path in group:
            resolved = Path(path)
            if resolved in seen:
                continue
            seen.add(resolved)
            paths.append(resolved)
    return paths


def resolve_resume_source(name: str, search: list[Path] | None = None) -> Path | None:
    """Map a report ``source`` filename back to a lesson, module, or minicourse YAML."""
    raw = str(name).strip()
    if not raw:
        return None
    candidate = Path(raw)
    if candidate.is_file():
        return candidate
    filename = candidate.name
    if search:
        for path in search:
            if path.name == filename or path.name == raw:
                return path
    found = lesson_path(filename)
    if found is not None:
        return found
    for folder in (MODULES, MINICOURSES, LESSONS):
        path = folder / filename
        if path.is_file():
            return path
    return None


def write_merged_resume_report(report_path: Path, prior: dict[str, Any], rerun: dict[str, Any]) -> dict[str, Any]:
    merged = merge_resumed_report(prior, rerun)
    if "elapsed_s" in rerun:
        merged["elapsed_s"] = rerun["elapsed_s"]
    _atomic_write_text(report_path, json.dumps(merged, ensure_ascii=False, indent=2) + "\n")
    return merged


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("lesson", type=Path, nargs="?", help="Lesson YAML, or omit with --all.")
    p.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Lesson output root. Default: $VF_OUT if set, otherwise <Downloads>/video-factory-out (fallback <repo>/out).",
    )
    p.add_argument(
        "--migrate-output",
        action="store_true",
        help="Move verified legacy output folders into lessons/ or modules/ and exit.",
    )
    p.add_argument("--labels", choices=("en", "zh", "zh_hk"), default="en")
    p.add_argument("--no-tts", action="store_true", help="Do not call TTS; require existing MP3s.")
    p.add_argument("--force-tts", action="store_true", help="Regenerate all beat audio.")
    p.add_argument(
        "--force",
        action="store_true",
        help="Regenerate caption-preview frames, contact sheets, and preview PDFs even when content stamps match.",
    )
    p.add_argument("--preflight", action="store_true", help="Check inputs without rendering or contacting a speech provider.")
    p.add_argument(
        "--fit-check",
        action="store_true",
        help="With --preflight, paint beat slides in memory and report landscape/portrait fit warnings.",
    )
    p.add_argument("--slides-only", action="store_true", help="Paint PNGs and stop.")
    p.add_argument(
        "--caption-preview",
        action="store_true",
        help="Paint slides and stamp caption bars; no TTS or mux.",
    )
    p.add_argument(
        "--strict-captions",
        action="store_true",
        help="Fail the build or caption preview when caption QA reports severe errors.",
    )
    p.add_argument(
        "--contact-sheet",
        action="store_true",
        help="After slides, write labelled contact-sheet PNGs and a JSON manifest. No extra TTS or mux.",
    )
    p.add_argument(
        "--cells",
        default="",
        help="Primary language (en, zh, hk) or primary+second for bilingual slides (en+zh, zh+en).",
    )
    p.add_argument(
        "--match-titles",
        action="store_true",
        help="Paint slide titles in the cell language (EN / 简体 / 繁體).",
    )
    p.add_argument(
        "--all",
        action="store_true",
        help="Build every YAML in lessons/ with the same flags.",
    )
    p.add_argument(
        "--include-modules",
        action="store_true",
        help="With --all, also build modules/*.yaml and minicourses/*.yaml.",
    )
    p.add_argument(
        "--all-modules",
        action="store_true",
        help="Build every module and minicourse YAML with the same flags.",
    )
    p.add_argument(
        "--resume",
        type=Path,
        default=None,
        metavar="REPORT",
        help="Resume a prior build report and rebuild only failed or incomplete lessons.",
    )
    p.add_argument(
        "--only-failed",
        action="store_true",
        help="With --resume, rebuild only failed or incomplete lessons from that report.",
    )
    p.add_argument(
        "--strict-sidecars",
        action="store_true",
        help="Fail a lesson when an expected sidecar is missing or empty.",
    )
    p.add_argument(
        "--theme",
        default="cuhk-navy",
        help="Palette in themes/<name>.yaml (preview with --slides-only).",
    )
    p.add_argument(
        "--no-progress-bar",
        action="store_true",
        help="Do not draw the gold beat bar on the silent master.",
    )
    p.add_argument(
        "--no-stage-cards",
        action="store_true",
        help="Hold the finished slide for the whole beat; do not reveal cards in order.",
    )
    p.add_argument(
        "--experiment-pack",
        action="store_true",
        help="After cells, write speed variants, optional no-caption twins, and treatments.csv.",
    )
    p.add_argument(
        "--pack-speeds",
        default="",
        help="Comma list of playback speeds, e.g. 1,1.25,1.5,2",
    )
    p.add_argument(
        "--pack-nocap",
        action="store_true",
        help="Also mux a caption-off twin of each cell before speeding.",
    )
    p.add_argument(
        "--bundle",
        default="",
        help="Write CUHK-VF-<ECON|ACC|GBA|LAE|GAME>.zip under <out>/_packs from existing lesson and module outputs, then exit.",
    )
    p.add_argument(
        "--strict-hold",
        action="store_true",
        help="Fail when one still holds longer than VF_HOLD_FAIL (30 s). Same as VF_STRICT_HOLD=1.",
    )
    p.add_argument(
        "--pad-cap",
        default="",
        help="Cap silence added after each beat per language, in seconds (e.g. 1.0). Same as VF_PAD_CAP.",
    )
    args = p.parse_args()
    if args.fit_check and not args.preflight:
        p.error("--fit-check requires --preflight")
    env_updates: dict[str, str] = {}
    if args.strict_hold:
        env_updates["VF_STRICT_HOLD"] = "1"
    if args.strict_captions:
        env_updates["VF_STRICT_CAPTIONS"] = "1"
    if args.strict_sidecars:
        env_updates["VF_STRICT_SIDECARS"] = "1"
    if args.pad_cap:
        env_updates["VF_PAD_CAP"] = args.pad_cap
    saved_env: dict[str, str | None] = {k: os.environ.get(k) for k in env_updates}
    os.environ.update(env_updates)
    try:
        args.out = resolve_out_root(args.out)
        print("output root:", args.out)
        if args.migrate_output:
            if args.lesson or args.all or args.bundle:
                p.error("--migrate-output is a standalone operation")
            for row in migrate_out_layout(args.out):
                print("out-migrate:", row)
            return
        off = {"0", "false", "no", "off"}
        progress_bar = not args.no_progress_bar and os.environ.get("VF_PROGRESS_BAR", "1").lower() not in off
        stage_cards = not args.no_stage_cards and os.environ.get("VF_STAGE_CARDS", "1").lower() not in off
        experiment_pack = args.experiment_pack or os.environ.get("VF_EXPERIMENT_PACK", "").lower() not in {"", "0", "false", "no", "off"}
        pack_nocap = args.pack_nocap or os.environ.get("VF_PACK_NOCAP", "").lower() not in {"", "0", "false", "no", "off"}
        pack_speeds = parse_speeds(args.pack_speeds or os.environ.get("VF_PACK_SPEEDS", ""))
        if args.bundle:
            from bundle import write_course_zip
            path = write_course_zip(args.bundle.strip().upper(), args.out)
            print("bundle:", path)
            return
        opts = dict(
            label_lang=args.labels,
            tts=not args.no_tts,
            force_tts=args.force_tts,
            slides_only=args.slides_only,
            caption_preview=args.caption_preview,
            contact_sheet=args.contact_sheet,
            wanted_cells=parse_wanted(args.cells),
            match_titles=args.match_titles,
            theme_name=args.theme,
            progress_bar=progress_bar,
            stage_cards=stage_cards,
            experiment_pack=experiment_pack,
            pack_speeds=pack_speeds,
            pack_nocap=pack_nocap,
            strict_captions=bool(args.strict_captions),
            strict_sidecars=bool(args.strict_sidecars),
            force=bool(args.force),
        )
        if args.only_failed and args.resume is None:
            p.error("--only-failed requires --resume")
        if args.include_modules and not (args.all or args.all_modules or args.resume is not None):
            p.error("--include-modules requires --all, --all-modules, or --resume")
        prior_report: dict | None = None
        resume_search: list[Path] = []
        if args.all_modules:
            paths = discover_batch_paths(lessons=False, collections=True)
            if not paths:
                raise SystemExit(f"No YAML files in {MODULES} or {MINICOURSES}")
            resume_search = list(paths)
        elif args.all:
            paths = discover_batch_paths(lessons=True, collections=bool(args.include_modules))
            if not paths:
                raise SystemExit(f"No YAML files in {LESSONS}")
            resume_search = list(paths)
        elif args.lesson is not None:
            paths = [args.lesson]
            resume_search = [args.lesson]
        elif args.resume is not None:
            paths = []
            resume_search = discover_batch_paths(lessons=True, collections=True)
        else:
            p.error("Pass a lesson YAML or use --all")

        if args.resume is not None:
            resume_path = Path(args.resume)
            if not resume_path.is_file():
                rooted = Path(args.out) / resume_path
                if rooted.is_file():
                    resume_path = rooted
            if not resume_path.is_file():
                raise SystemExit(f"Resume report not found: {args.resume}")
            prior_report = load_report(resume_path)
            failed_names = failed_lesson_paths(prior_report)
            if not failed_names:
                print("resume: no failed lessons remain")
                return
            resolved: list[Path] = []
            missing: list[str] = []
            allowed = {path.name for path in paths} if (args.all or args.all_modules) else None
            for name in failed_names:
                if allowed is not None and Path(name).name not in allowed and name not in allowed:
                    continue
                found = resolve_resume_source(name, resume_search or paths)
                if found is None:
                    missing.append(name)
                    continue
                if found not in resolved:
                    resolved.append(found)
            if missing:
                raise SystemExit("resume: could not resolve failed lesson(s): " + ", ".join(missing))
            if not resolved:
                print("resume: no failed lessons remain")
                return
            paths = resolved
            print("resume:", ", ".join(path.name for path in paths))

        mode = ("preflight" if args.preflight else "caption_preview" if args.caption_preview
                else "slides" if args.slides_only else "video")
        settings = {**opts, "pad_cap": pad_cap()}
        report = BuildReport(args.out, mode, settings)
        batch = bool(args.all or args.all_modules or (args.resume is not None and len(paths) > 1))
        lesson_jobs = _lesson_workers() if batch else 1
        if batch:
            print("lesson-jobs", lesson_jobs)

        shared_engine: dict[str, str] | None = None
        if batch and not args.preflight and any(_yaml_kind(path) == "lesson" for path in paths):
            from manifest import engine_record

            shared_engine = engine_record()

        def _runner_for(path: Path) -> tuple[Callable[..., Any], dict]:
            if args.preflight:
                return preflight, {**opts, "fit_check": bool(args.fit_check)}
            kind = _yaml_kind(path)
            if kind == "minicourse":
                # modules.py does not take strict_captions; VF_STRICT_CAPTIONS covers nested builds.
                module_opts = {
                    k: v for k, v in opts.items()
                    if k not in {"strict_captions", "strict_sidecars"}
                }

                def _run_minicourse(source: Path, root: Path, *, report: BuildReport, **kwargs: Any) -> Any:
                    result = build_minicourse(source, root, report=report, **kwargs)
                    record_collection_sidecars(report, source, root)
                    return result

                return _run_minicourse, module_opts
            if kind == "module":
                module_opts = {
                    k: v for k, v in opts.items()
                    if k not in {"strict_captions", "strict_sidecars"}
                }

                def _run_module(source: Path, root: Path, *, report: BuildReport, **kwargs: Any) -> Any:
                    result = build_module(source, root, report=report, **kwargs)
                    record_collection_sidecars(report, source, root)
                    return result

                return _run_module, module_opts
            return build, ({**opts, "engine": shared_engine} if shared_engine is not None else opts)

        def _lesson_out_for(path: Path, local: BuildReport | None = None) -> Path:
            lid = ""
            if local is not None and local.items:
                item_lid = local.items[0].get("lesson_id")
                if item_lid:
                    lid = str(item_lid)
            if not lid:
                try:
                    lesson = load_lesson(path)
                    lid = str(lesson.get("id") or path.stem)
                except Exception:
                    lid = path.stem
            return lesson_out_dir(lid, root=args.out)

        def _write_lesson_report(path: Path, local: BuildReport, failed: bool) -> Path:
            payload = dict(local.data)
            item_failed = any(item.get("status") == "failed" for item in local.items)
            payload["status"] = "failed" if failed or item_failed else "complete"
            payload["failed_sources"] = [path.name] if failed or item_failed else []
            text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
            reports_dir = Path(args.out) / "reports" / "lessons"
            dest = reports_dir / f"{path.stem}.json"
            _atomic_write_text(dest, text)
            out_dir = _lesson_out_for(path, local)
            if out_dir.is_dir():
                _atomic_write_text(out_dir / "build_report.json", text)
            print("lesson-report:", dest)
            return dest

        def _run_one_lesson(path: Path) -> tuple[str, BuildReport, str | None]:
            if batch:
                print(f"\n######## {path.name} ########")
            local = BuildReport(args.out, mode, settings)
            runner, run_opts = _runner_for(path)
            error: str | None = None
            try:
                local.run(path, runner, args.out, **run_opts)
            except Exception as exc:  # noqa: BLE001
                print(f"FAILED {path.name}: {exc}", flush=True)
                error = path.name
            _write_lesson_report(path, local, failed=error is not None)
            return path.name, local, error

        failures: list[str] = []
        if lesson_jobs <= 1 or len(paths) <= 1:
            for path in paths:
                _name, local, error = _run_one_lesson(path)
                report.items.extend(local.items)
                if error:
                    failures.append(error)
        else:
            previous_stdout, previous_stderr = sys.stdout, sys.stderr
            global _PARALLEL_LESSONS_ENABLED
            _PARALLEL_LESSONS_ENABLED = True
            sys.stdout = _ThreadLogTee(_LockedStream(previous_stdout))
            sys.stderr = _ThreadLogTee(_LockedStream(previous_stderr), error=True)
            try:
                for _name, local, error in _run_bounded(paths, lesson_jobs, _run_one_lesson):
                    report.items.extend(local.items)
                    if error:
                        failures.append(error)
            finally:
                sys.stdout, sys.stderr = previous_stdout, previous_stderr
                _PARALLEL_LESSONS_ENABLED = False
        report_path = report.write(failures)
        if prior_report is not None:
            merged = write_merged_resume_report(report_path, prior_report, report.data)
            failures = list(merged.get("failed_sources") or [])
            print("resume-report:", json.dumps(report_path.relative_to(args.out).as_posix()), flush=True)
        print("build-report:", json.dumps(report_path.relative_to(args.out).as_posix()), flush=True)
        if failures:
            raise SystemExit(f"{len(failures)} lesson build(s) failed: {', '.join(failures)}")
        if args.all or args.all_modules:
            print(f"batch: finished {len(paths)} lessons")
    finally:
        for k, prev in saved_env.items():
            if prev is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = prev


if __name__ == "__main__":
    main()
