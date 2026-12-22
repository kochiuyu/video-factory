"""Silent-clip cache keys and animated caption stages."""

from __future__ import annotations

import hashlib
from pathlib import Path

from cache import audio_content_fingerprint, digest_obj
from scene_registry import label_lang, scene_spec, schedule_marks, step_count

from .fonts import _manim_version
from .spec import frame_size


def drawing_digest() -> str:
    """Stable digest of animated drawing sources under ``factory/anim``.

    Any edit to those files changes silent-clip cache keys. Unchanged sources
    keep the same digest, so a rebuild can reuse the cached movie. Importing
    this helper does not import Manim.
    """
    root = Path(__file__).resolve().parent
    hasher = hashlib.sha256()
    for path in sorted(root.glob("*.py"), key=lambda item: item.name):
        hasher.update(path.name.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes().replace(b"\r\n", b"\n"))
        hasher.update(b"\0")
    return hasher.hexdigest()[:20]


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
            "audio": audio_content_fingerprint(Path(audio)),
            "captions": bool(captions),
            "bar": bool(progress_bar),
            "fps": int(fps if fps is not None else clip_fps()),
            "frame": [int(frame[0]), int(frame[1])],
        }
    )
