"""Silent-clip cache keys and animated caption stages."""

from __future__ import annotations

import hashlib
from pathlib import Path

from cache import digest_obj, file_fingerprint
from scene_registry import label_lang, scene_spec, schedule_marks, step_count

from .fonts import _manim_version
from .spec import frame_size


def _factory_root() -> Path:
    """``factory/`` directory that holds anim, scene_registry, and draw helpers."""
    return Path(__file__).resolve().parent.parent


def _is_hashed_python(path: Path) -> bool:
    return path.is_file() and path.suffix == ".py" and "__pycache__" not in path.parts


_DRAWING_DIGEST_CACHE: tuple[tuple[tuple[str, int, int], ...], str] | None = None


def drawing_source_files(root: Path | None = None) -> list[tuple[str, Path]]:
    """Python sources that can change an animated silent movie.

    Paths are factory-relative POSIX names, sorted, so the digest is the same
    on Windows and Ubuntu. Missing optional files are skipped.
    """
    factory = Path(root) if root is not None else _factory_root()
    factory_resolved = factory.resolve()
    found: dict[str, Path] = {}

    def add(path: Path) -> None:
        if not _is_hashed_python(path):
            return
        try:
            rel = path.resolve().relative_to(factory_resolved).as_posix()
        except ValueError:
            return
        found[rel] = path

    anim = factory / "anim"
    if anim.is_dir():
        for path in anim.rglob("*.py"):
            add(path)
    registry = factory / "scene_registry"
    if registry.is_dir():
        for path in registry.rglob("*.py"):
            add(path)
    for name in ("scene_registry.py", "scene_manifest.py"):
        add(factory / name)
    if factory.is_dir():
        for path in factory.glob("*_draw.py"):
            add(path)
    return [(rel, found[rel]) for rel in sorted(found)]


def drawing_source_rels(root: Path | None = None) -> list[str]:
    """Factory-relative POSIX paths hashed by :func:`drawing_digest`."""
    return [rel for rel, _path in drawing_source_files(root)]


def drawing_digest(root: Path | None = None) -> str:
    """Stable digest of every source that can affect an animated silent movie.

    Hashes ``factory/anim/**/*.py``, ``factory/scene_registry/**/*.py``,
    ``factory/scene_registry.py`` and ``factory/scene_manifest.py`` when
    present, and every ``factory/*_draw.py`` helper. Relative POSIX paths
    and SHA-256 of newline-normalized bytes keep the digest the same on
    Windows and Ubuntu. Any edit to those files changes silent-clip cache
    keys. Unchanged sources keep the same digest, so a rebuild can reuse
    the cached movie. Importing this helper does not import Manim.
    """
    global _DRAWING_DIGEST_CACHE
    sources = drawing_source_files(root)
    if root is None:
        sig_items: list[tuple[str, int, int]] = []
        for rel, path in sources:
            st = path.stat()
            sig_items.append((rel, st.st_mtime_ns, st.st_size))
        sig = tuple(sig_items)
        cached = _DRAWING_DIGEST_CACHE
        if cached is not None and cached[0] == sig:
            return cached[1]
    hasher = hashlib.sha256()
    for rel, path in sources:
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).digest())
        hasher.update(b"\0")
    digest = hasher.hexdigest()[:20]
    if root is None:
        _DRAWING_DIGEST_CACHE = (sig, digest)
    return digest


def step_durations(holds: list[float], still_idx: list[int], n: int) -> list[float]:
    """Seconds each animation step stays up. The sum equals the beat audio.

    ``still_idx`` is the stage index ``pages_for_stages`` already assigned to
    each caption card. The last step absorbs any rounding residual, which is
    where the breath and trailing silence sit. Audio is never shortened.
    """
    n = max(1, int(n))
    totals = [0.0] * n
    for idx, hold in zip(still_idx, holds):
        try:
            i = int(idx)
        except (TypeError, ValueError):
            i = 0
        if i < 0:
            i = 0
        if i >= n:
            i = n - 1
        totals[i] += float(hold)
    target = sum(float(h) for h in holds)
    if totals:
        totals[-1] += target - sum(totals)
        if totals[-1] < 0:
            totals[-1] = 0.0
    return totals


def cache_key(
    spec: dict,
    durations: list[float],
    lang: str,
    frame: tuple[int, int],
    manim_version: str,
    marks: list | None = None,
) -> str:
    payload = {
        "spec": spec,
        "durations": [round(float(d), 3) for d in durations],
        "marks": marks or [],
        # Drawing sources, not a manual bump. A motion fix that leaves
        # parameters() unchanged still invalidates the silent clip.
        "drawing": drawing_digest(),
        # column_mul now finishes every product before the product sentence.
        # Other scenes keep the same silent-clip key.
        "column_finish": 1 if str(spec.get("scene") or "") == "column_mul" else 0,
        "lang": label_lang(lang),
        "frame": [int(frame[0]), int(frame[1])],
        "manim": str(manim_version),
    }
    # column_div writes the finished quotient in the first move of the last
    # step. Only that scene's silent-clip key changes.
    if str(spec.get("scene") or "") == "column_div":
        payload["column_div_finish"] = 1
    return digest_obj(payload)


def pages_for_animated(beat, text, dur, sub_lang, words, keep_units, frame_size=None):
    """Caption cards for an animated beat, one stage per authored step.

    This does not use ``stage_plan``. A short line still keeps every step,
    and the holds are the same ones the caption chip uses.
    """
    from mux import pages_for_stages, stage_scripts

    n = step_count(beat)
    chunks = stage_scripts(beat, sub_lang, n)
    pages, holds, still_idx, how = pages_for_stages(
        text, dur, n, chunks=chunks, words=words, keep_units=keep_units,
        frame_size=frame_size,
    )
    plan = list(range(1, n + 1))
    return pages, holds, plan, still_idx, how


def _silent_path(cache_dir: Path, lang: str, beat_id: str, key: str) -> Path:
    return Path(cache_dir) / label_lang(lang) / f"{beat_id}-{key}.mp4"


def animated_clip_key(
    beat: dict,
    lesson: dict,
    label: str,
    holds: list[float],
    still_idx: list[int],
    pages: list[str],
    audio: Path,
    *,
    captions: bool,
    progress_bar: bool,
    frame: tuple[int, int] | None = None,
    fps: int | None = None,
    words: list | None = None,
) -> str:
    from mux import clip_fps

    frame = frame or frame_size(lesson)
    durs = step_durations(holds, still_idx, step_count(beat))
    marks = schedule_marks(beat, durs, words)
    return digest_obj(
        {
            "silent": cache_key(scene_spec(beat, label), durs, label, frame, _manim_version(), marks),
            "pages": list(pages),
            "holds": [round(float(h), 3) for h in holds],
            "audio": file_fingerprint(Path(audio)),
            "captions": bool(captions),
            "bar": bool(progress_bar),
            "fps": int(fps if fps is not None else clip_fps()),
            "frame": [int(frame[0]), int(frame[1])],
        }
    )
