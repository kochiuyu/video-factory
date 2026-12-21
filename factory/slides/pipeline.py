"""Threaded slide paint pipeline."""

from __future__ import annotations

import os

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from theme import load_theme

from paths import default_worker_jobs
from slides.staging import (
    slice_durations,
    stage_plan,
)



def _slide_workers() -> int:
    default = default_worker_jobs()
    raw = os.environ.get("VF_SLIDE_JOBS") or os.environ.get("VF_PREVIEW_JOBS") or os.environ.get("VF_CLIP_JOBS", default)
    try:
        n = int(str(raw).strip() or default)
    except ValueError:
        n = int(default)
    return max(1, min(n, 4, os.cpu_count() or 2))


def _paint_label(job) -> str:
    beat, _lesson, index, _n, _lang, _theme, path, stage, _second = job
    bid = (beat or {}).get("id") or index
    if stage:
        return f"beat={bid} stage={stage} ({Path(path).name})"
    return f"beat={bid} ({Path(path).name})"


def _paint_jobs(jobs, kind: str) -> None:
    workers = _slide_workers()
    print(f"slides: {kind} {len(jobs)} stills, {workers} workers")
    if not jobs:
        return
    fails = []
    if workers <= 1:
        for job in jobs:
            _path, err = _paint_one(job)
            if err:
                fails.append(f"{_paint_label(job)}: {err}")
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for job, (_path, err) in zip(jobs, pool.map(_paint_one, jobs)):
                if err:
                    fails.append(f"{_paint_label(job)}: {err}")
    for msg in fails:
        print("slides: fail", msg)
    if fails:
        raise RuntimeError(f"slides: {kind} failed: " + "; ".join(fails))


def _paint_one(args):
    import slides

    beat, lesson, index, n, lang, theme, path, stage, second = args
    img = None
    try:
        img = slides.render_beat(beat, lesson, index, n, lang_labels=lang, theme=theme, stage=stage, second_lang=second)
        path.parent.mkdir(parents=True, exist_ok=True)
        img.save(path, "PNG")
        return path, None
    except Exception as exc:
        return path, f"{type(exc).__name__}: {exc}"
    finally:
        if img is not None:
            img.close()


def render_lesson_slides(lesson, dest: Path, label_lang="en", theme=None, second_lang=None) -> list[Path]:
    theme = theme or load_theme(None)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    beats = lesson.get("beats") or []
    n = len(beats)
    jobs = []
    paths = []
    for i, beat in enumerate(beats, start=1):
        if str(beat.get("visual") or "") == "animated":
            continue
        path = dest / f"{i:02d}_{beat.get('id') or i}.png"
        paths.append(path)
        jobs.append((beat, lesson, i, n, label_lang, theme, path, None, second_lang))
    _paint_jobs(jobs, "paint")
    print("slides: wrote", dest)
    return paths


def write_stage_slides(lesson, dest: Path, code: str, durations, theme=None, force: bool = False, second_lang=None):
    theme = theme or load_theme(None)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    beats = lesson.get("beats") or []
    n = len(beats)
    written = []
    holds_all = []
    jobs = []
    for i, beat in enumerate(beats, start=1):
        if str(beat.get("visual") or "") == "animated":
            continue
        dur = float(durations[i - 1]) if i - 1 < len(durations) else float(beat.get("seconds") or 20)
        plan = stage_plan(beat, dur, force=force)
        holds = slice_durations(dur, plan)
        holds_all.append(holds)
        if plan == [0]:
            written.append(dest / f"{i:02d}_{beat.get('id') or i}.png")
            continue
        for st in plan:
            path = dest / f"{i:02d}_{beat.get('id') or i}_s{st}.png"
            jobs.append((beat, lesson, i, n, code, theme, path, st, second_lang))
            written.append(path)
    _paint_jobs(jobs, "stage")
    print("slides: wrote", dest)
    return written, holds_all
