"""Bounded process pool for independent Manim silent movies.

Manim is imported only inside a worker that actually renders. Importing this
module does not import Manim. Each worker writes into its own media directory
and places the finished movie with an atomic replace.
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import tempfile
import uuid
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from typing import Any

# Conservative cap: Manim scenes are memory-heavy compared with slide paint.
MANIM_JOBS_CAP = 4
_POSIX_DEFAULT_JOBS = 2
_WIN_DEFAULT_JOBS = 1
_MIN_MOVIE_BYTES = 256

SilentRenderer = Callable[..., None]


def manim_workers() -> int:
    """Process-pool size for silent Manim movies.

    ``VF_MANIM_JOBS`` overrides the default. Windows stays at one worker unless
    the env var asks for more. Linux and macOS default to two, capped by CPU
    count and ``MANIM_JOBS_CAP``.
    """
    default = _WIN_DEFAULT_JOBS if os.name == "nt" else _POSIX_DEFAULT_JOBS
    raw = os.environ.get("VF_MANIM_JOBS")
    if raw is None or not str(raw).strip():
        n = default
    else:
        try:
            n = int(str(raw).strip())
        except ValueError:
            n = default
    return _bound_workers(n)


def _bound_workers(n: int) -> int:
    cpu = os.cpu_count() or 1
    return max(1, min(int(n), MANIM_JOBS_CAP, cpu))


def render_silent_movies_batch(
    jobs: Sequence[Mapping[str, Any]],
    *,
    workers: int | None = None,
    renderer: SilentRenderer | str | None = None,
) -> list[Path]:
    """Render independent silent movies, sharing work for identical cache keys.

    Each job mapping needs ``beat``, ``spec``, ``durs``, ``marks``, ``frame``,
    ``fps``, ``dest``, and ``key``. Jobs with the same ``key`` are rendered
    once; the movie is copied onto every dest that still needs it. A dest that
    already holds a readable silent movie is reused.

    ``workers`` defaults to :func:`manim_workers`. ``renderer`` is the Manim
    render hook; production leaves it unset. Tests may pass a top-level
    callable or a ``module:function`` string so spawn workers can import it
    without Manim.

    Returns dest paths in the same order as ``jobs``.
    """
    normalized = [_normalize_job(job, index) for index, job in enumerate(jobs)]
    if not normalized:
        return []

    pool_size = manim_workers() if workers is None else _bound_workers(workers)
    groups: OrderedDict[str, list[int]] = OrderedDict()
    for index, job in enumerate(normalized):
        groups.setdefault(job["key"], []).append(index)

    pending: list[dict[str, Any]] = []
    copies: list[tuple[Path, Path]] = []
    reusable_set: set[Path] = set()
    probed_bad: set[Path] = set()
    for indices in groups.values():
        dests = [normalized[i]["dest"] for i in indices]
        reusable = _first_reusable(dests, probed_bad)
        if reusable is not None:
            reusable_set.add(reusable)
            for dest in dests:
                if dest != reusable:
                    copies.append((reusable, dest))
            continue
        primary = dict(normalized[indices[0]])
        pending.append(primary)
        for dest in dests[1:]:
            copies.append((primary["dest"], dest))

    if pending:
        _render_pending(pending, pool_size, renderer)

    for src, dest in copies:
        if src.resolve() == dest.resolve():
            continue
        if dest in reusable_set:
            continue
        if dest not in probed_bad and _first_reusable([dest]) is not None:
            reusable_set.add(dest)
            continue
        _atomic_copy(src, dest)
        src_meta = src.with_suffix(".json")
        if src_meta.is_file():
            _atomic_copy(src_meta, dest.with_suffix(".json"))

    return [job["dest"] for job in normalized]


def _normalize_job(job: Mapping[str, Any], index: int) -> dict[str, Any]:
    missing = [name for name in ("beat", "spec", "durs", "frame", "fps", "dest", "key") if name not in job]
    if missing:
        raise ValueError(f"silent movie job {index} is missing {', '.join(missing)}")
    dest = Path(job["dest"])
    frame = job["frame"]
    return {
        "beat": dict(job["beat"] or {}),
        "spec": dict(job["spec"] or {}),
        "durs": [float(value) for value in job["durs"]],
        "marks": list(job.get("marks") or []),
        "frame": (int(frame[0]), int(frame[1])),
        "fps": int(job["fps"]),
        "dest": dest,
        "key": str(job["key"]),
    }


def _first_reusable(dests: Sequence[Path], probed_bad: set[Path] | None = None) -> Path | None:
    from .runner import _silent_movie_ok

    for dest in dests:
        if _silent_movie_ok(dest):
            return dest
        if probed_bad is not None:
            probed_bad.add(dest)
    return None


def _render_pending(
    pending: list[dict[str, Any]],
    pool_size: int,
    renderer: SilentRenderer | str | None,
) -> None:
    from concurrent.futures import as_completed

    payloads = [_payload(job, renderer) for job in pending]
    if pool_size <= 1 or len(payloads) == 1:
        for payload in payloads:
            _pool_render_job(payload)
        return
    ctx = get_context("spawn")
    workers = min(pool_size, len(payloads))
    pool = ProcessPoolExecutor(max_workers=workers, mp_context=ctx)
    try:
        futures = [pool.submit(_pool_render_job, payload) for payload in payloads]
        for future in as_completed(futures):
            future.result()
    except BaseException:
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)


def _payload(job: Mapping[str, Any], renderer: SilentRenderer | str | None) -> dict[str, Any]:
    renderer_ref: SilentRenderer | str | None
    if renderer is None or isinstance(renderer, str):
        renderer_ref = renderer
    else:
        renderer_ref = _callable_ref(renderer)
    return {
        "beat": job["beat"],
        "spec": job["spec"],
        "durs": list(job["durs"]),
        "marks": list(job["marks"]),
        "frame": list(job["frame"]),
        "fps": int(job["fps"]),
        "dest": str(job["dest"]),
        "key": job["key"],
        "renderer": renderer_ref,
    }


def _callable_ref(renderer: SilentRenderer) -> SilentRenderer | str:
    """Prefer an import path so Windows spawn workers can reload the hook."""
    module = getattr(renderer, "__module__", "") or ""
    name = getattr(renderer, "__qualname__", "") or getattr(renderer, "__name__", "")
    if module and name and "<" not in name and "." not in name:
        return f"{module}:{name}"
    return renderer


def _resolve_renderer(renderer: SilentRenderer | str | None) -> SilentRenderer:
    if renderer is None:
        return _default_silent_renderer
    if isinstance(renderer, str):
        module_name, sep, attr = renderer.partition(":")
        if not sep or not module_name or not attr:
            raise ValueError(f"silent movie renderer must be module:function, got {renderer!r}")
        loaded = getattr(importlib.import_module(module_name), attr)
        if not callable(loaded):
            raise TypeError(f"silent movie renderer {renderer!r} is not callable")
        return loaded
    return renderer


def _default_silent_renderer(
    beat: Any,
    spec: Any,
    durs: Any,
    marks: Any,
    frame: Any,
    fps: Any,
    dest: Any,
    media_dir: Any = None,
) -> None:
    from .fonts import require_manim
    from .runner import _render_silent

    require_manim()
    _render_silent(beat, spec, durs, marks, frame, fps, Path(dest), media_dir=media_dir)


def _pool_render_job(payload: Mapping[str, Any]) -> str:
    """Render one silent movie in this process with an isolated Manim media dir."""
    dest = Path(payload["dest"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    beat = payload["beat"]
    beat_id = beat.get("id") if isinstance(beat, dict) else None
    renderer = _resolve_renderer(payload.get("renderer"))
    media_dir = tempfile.mkdtemp(prefix="vf-manim-")
    partial = dest.with_name(f".{dest.name}.{os.getpid()}.{uuid.uuid4().hex}.partial")
    try:
        renderer(
            beat,
            payload["spec"],
            payload["durs"],
            payload["marks"],
            tuple(payload["frame"]),
            int(payload["fps"]),
            partial,
            media_dir=media_dir,
        )
        if not partial.is_file() or partial.stat().st_size < _MIN_MOVIE_BYTES:
            raise RuntimeError(f"Manim did not write a movie for {beat_id}")
        from ff import atomic_replace

        atomic_replace(partial, dest)
        from scene_registry import label_lang

        meta_path = dest.with_suffix(".json")
        meta_tmp = meta_path.with_name(f".{meta_path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
        spec = payload["spec"]
        try:
            meta_tmp.write_text(
                json.dumps(
                    {
                        "steps": list(payload["durs"]),
                        "frame": list(payload["frame"]),
                        "scene": spec.get("scene") if isinstance(spec, dict) else None,
                        "lang": spec.get("lang") if isinstance(spec, dict) else label_lang("en"),
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            atomic_replace(meta_tmp, meta_path)
        finally:
            try:
                meta_tmp.unlink(missing_ok=True)
            except OSError:
                pass
        return str(dest)
    finally:
        shutil.rmtree(media_dir, ignore_errors=True)
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass


def _atomic_copy(src: Path, dest: Path) -> None:
    from ff import atomic_replace

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.{os.getpid()}.{uuid.uuid4().hex}.copy")
    try:
        shutil.copy2(src, tmp)
        atomic_replace(tmp, dest)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
