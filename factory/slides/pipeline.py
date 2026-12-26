"""Threaded slide paint pipeline."""

from __future__ import annotations

import contextvars
import json
import os

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from theme import load_theme

from cache import atomic_write_text, png_readable, stamp_ok, write_mark
from paths import default_worker_jobs
from slides.staging import (
    slice_durations,
    stage_plan,
)
from slides.stamps import _slide_style_token, _theme_pixel_overrides, beat_stamp, layout_flags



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
            futures = [
                pool.submit(contextvars.copy_context().run, _paint_one, job)
                for job in jobs
            ]
            for job, fut in zip(jobs, futures):
                _path, err = fut.result()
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


def _stage_plan_path(dest: Path) -> Path:
    return dest / ".stage_plans.json"


def _load_stage_plans(dest: Path) -> dict:
    path = _stage_plan_path(dest)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_stage_plans(dest: Path, plans: dict) -> None:
    atomic_write_text(_stage_plan_path(dest), json.dumps(plans, sort_keys=True) + "\n")


def _lesson_for_style(lesson, style: str):
    """Return a lesson whose slide_style matches the stamp token."""
    if not isinstance(lesson, dict):
        return lesson
    if _slide_style_token(lesson.get("slide_style")) == style:
        return lesson
    painted = dict(lesson)
    if style:
        painted["slide_style"] = style
    else:
        painted.pop("slide_style", None)
    return painted


def _staged_still_ready(
    path: Path,
    beat,
    code,
    second_lang,
    theme,
    stage,
    fmt,
    slide_style,
    lesson=None,
    *,
    expected: str | None = None,
) -> bool:
    stamp = expected if expected is not None else beat_stamp(
        beat, code, second_lang, theme, stage, format=fmt, slide_style=slide_style, lesson=lesson,
    )
    return stamp_ok(path, stamp) and png_readable(path)


def write_stage_slides(lesson, dest: Path, code: str, durations, theme=None, force: bool = False, second_lang=None, slide_style=None):
    theme = theme or load_theme(None)
    if slide_style is None and isinstance(lesson, dict):
        slide_style = lesson.get("slide_style")
    style = _slide_style_token(slide_style)
    paint_lesson = _lesson_for_style(lesson, style)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    beats = lesson.get("beats") or []
    n = len(beats)
    written = []
    holds_all = []
    jobs = []
    painted = []
    fmt = lesson.get("format")
    flags = layout_flags(theme)
    pixels = _theme_pixel_overrides(theme)
    prev_plans = _load_stage_plans(dest)
    next_plans = dict(prev_plans)
    reused = 0
    for i, beat in enumerate(beats, start=1):
        if str(beat.get("visual") or "") == "animated":
            continue
        dur = float(durations[i - 1]) if i - 1 < len(durations) else float(beat.get("seconds") or 20)
        plan = stage_plan(beat, dur, force=force)
        holds = slice_durations(dur, plan)
        holds_all.append(holds)
        key = f"{i:02d}_{beat.get('id') or i}"
        next_plans[key] = list(plan)
        if plan == [0]:
            written.append(dest / f"{i:02d}_{beat.get('id') or i}.png")
            continue
        staged_paths = [dest / f"{i:02d}_{beat.get('id') or i}_s{st}.png" for st in plan]
        beat_fp_cache: dict[str, dict] = {}
        expected_stamps = [
            beat_stamp(
                beat,
                code,
                second_lang,
                theme,
                st,
                format=fmt,
                slide_style=style,
                lesson=paint_lesson,
                _flags=flags,
                _pixels=pixels,
                _still_fp=beat_fp_cache,
            )
            for st in plan
        ]
        plan_unchanged = prev_plans.get(key) == list(plan)
        if plan_unchanged and all(
            _staged_still_ready(path, beat, code, second_lang, theme, st, fmt, style, paint_lesson, expected=exp)
            for path, st, exp in zip(staged_paths, plan, expected_stamps)
        ):
            written.extend(staged_paths)
            reused += len(staged_paths)
            continue
        for st, path, exp in zip(plan, staged_paths, expected_stamps):
            jobs.append((beat, paint_lesson, i, n, code, theme, path, st, second_lang))
            painted.append((path, exp))
            written.append(path)
    if reused:
        print("slides: reuse", dest, f"({reused} staged png)")
    if jobs:
        _paint_jobs(jobs, "stage")
    for path, exp in painted:
        write_mark(path, exp)
    if next_plans != prev_plans or not _stage_plan_path(dest).is_file():
        _write_stage_plans(dest, next_plans)
    print("slides: wrote", dest)
    return written, holds_all
