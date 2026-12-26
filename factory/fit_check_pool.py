"""Process-pool dispatch for batch lesson validation and fit-check.

Workers are spawned (Windows-safe) and reuse imported slide modules, the
default theme, and font caches. Results stay in the same order as the input
paths so CLI output matches a sequential run.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from typing import Any

from paths import default_worker_jobs

# Match slide/preview pools: POSIX defaults to 3, Windows stays at 1 unless asked.
_FIT_JOBS_CAP = 8


def bound_validate_jobs(n: int, *, cap_files: int | None = None) -> int:
    """Clamp a requested worker count to a positive, CPU-safe size."""
    cpu = os.cpu_count() or 1
    workers = max(1, min(int(n), _FIT_JOBS_CAP, cpu))
    if cap_files is not None:
        workers = min(workers, max(1, int(cap_files)))
    return workers


def resolve_validate_jobs(
    requested: int | None,
    *,
    fit_check: bool,
    file_count: int,
) -> int:
    """Pick a batch worker count.

    ``--jobs`` wins, then ``VF_VALIDATE_JOBS``. Fit-check on more than one
    file defaults to the factory paint-pool size. Plain validation stays
    sequential unless the caller asks for workers.
    """
    if file_count <= 1:
        return 1
    raw: int | None = requested
    if raw is None:
        env = os.environ.get("VF_VALIDATE_JOBS")
        if env is not None and str(env).strip():
            try:
                raw = int(str(env).strip())
            except ValueError:
                raw = None
    if raw is None:
        if fit_check:
            try:
                raw = int(str(default_worker_jobs()).strip() or "1")
            except ValueError:
                raw = 1
        else:
            raw = 1
    return bound_validate_jobs(raw, cap_files=file_count)


def init_validate_worker() -> None:
    """Warm imports and the default theme once per worker process."""
    factory = str(Path(__file__).resolve().parent)
    if factory not in sys.path:
        sys.path.insert(0, factory)
    import slides  # noqa: F401
    from glyphs import scan_lesson  # noqa: F401
    from validate import _cached_theme, fit_check_warnings  # noqa: F401

    _cached_theme(None, None)


def check_lesson_path(payload: tuple[str, bool]) -> dict[str, Any]:
    """Validate one YAML path. Picklable for spawn workers."""
    path_str, fit_check = payload
    path = Path(path_str)
    from validate import _load_and_check

    try:
        lesson, errors, warns, fit_warns = _load_and_check(path, fit_check=fit_check)
    except Exception as exc:  # noqa: BLE001 — parent keeps going after one bad file
        return {
            "kind": "error",
            "path": path_str,
            "message": str(exc),
        }
    return {
        "kind": "checked",
        "path": path_str,
        "lesson": lesson,
        "errors": list(errors),
        "warns": list(warns),
        "fit_warns": list(fit_warns),
    }


def map_lesson_checks(
    paths: Sequence[Path],
    *,
    fit_check: bool,
    jobs: int,
) -> list[dict[str, Any]]:
    """Check every path, sequentially or in a spawn pool. Order is preserved."""
    payloads = [(str(path), bool(fit_check)) for path in paths]
    workers = bound_validate_jobs(jobs, cap_files=len(payloads) or 1)
    if workers <= 1 or len(payloads) <= 1:
        return [check_lesson_path(payload) for payload in payloads]
    ctx = get_context("spawn")
    try:
        pool = ProcessPoolExecutor(
            max_workers=workers,
            mp_context=ctx,
            initializer=init_validate_worker,
        )
    except (OSError, PermissionError, ValueError):
        return [check_lesson_path(payload) for payload in payloads]
    try:
        return list(pool.map(check_lesson_path, payloads, chunksize=1))
    except BaseException:
        pool.shutdown(wait=True, cancel_futures=True)
        raise
    else:
        pool.shutdown(wait=True)
