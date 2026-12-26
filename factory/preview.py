#!/usr/bin/env python3
"""Stamp caption bars onto slides so wrapping can be checked before mux."""

from __future__ import annotations

import re
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from PIL import Image

import os
import time

from cache import file_fingerprint, png_readable, sha256_obj
from langs import bilingual_pair, label_code, script_langs
from mux import _caption_card, _caption_letters, caption_lines_env_value, caption_pages, stage_scripts
from paths import default_worker_jobs
from slides import (
    LAYOUT_VERSION,
    frame_spec_for_lesson,
    lesson_stamp,
    render_lesson_slides,
    stamp_cache_reusable,
    stamp_matches,
    write_stamp,
    write_stage_slides,
)


def _preview_workers() -> int:
    default = default_worker_jobs()
    raw = os.environ.get("VF_PREVIEW_JOBS") or os.environ.get("VF_CLIP_JOBS", default)
    try:
        n = int(str(raw).strip() or default)
    except ValueError:
        n = int(default)
    cpu = os.cpu_count() or 2
    return max(1, min(n, 4, cpu))


def _stamp_caption_frame(
    slide: Path,
    page: str,
    bar_path: Path,
    dest: Path,
    frame_w: int = 1920,
    frame_h: int = 1080,
) -> tuple[Path, str | None]:
    base = overlay = None
    try:
        if not slide.is_file():
            raise FileNotFoundError(slide)
        bar = _caption_card(page, bar_path, frame_w, frame_h)
        opened_slide = Image.open(slide)
        opened_bar = Image.open(bar)
        try:
            base = opened_slide.convert("RGBA")
            overlay = opened_bar.convert("RGBA")
        finally:
            opened_slide.close()
            opened_bar.close()
        if overlay.size != base.size:
            resized = overlay.resize(base.size)
            overlay.close()
            overlay = resized
        base.paste(overlay, (0, 0), overlay)
        dest.parent.mkdir(parents=True, exist_ok=True)
        rgb = base.convert("RGB")
        try:
            rgb.save(dest, "PNG")
        finally:
            rgb.close()
        return dest, None
    except Exception as exc:  # noqa: BLE001
        return dest, f"{type(exc).__name__}: {exc}"
    finally:
        if overlay is not None:
            overlay.close()
        if base is not None:
            base.close()
        try:
            bar_path.unlink(missing_ok=True)
        except OSError:
            pass


def list_preview_pngs(folder: Path) -> list[Path]:
    """Caption-preview stills, including staged ``_sN`` and multi-page ``_cN`` names.

    ``list_slide_pngs()`` keeps only unstaged base slides. Preview folders store
    the stamped frames themselves, so reuse must keep those suffixed names.
    """
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.glob("*.png") if path.is_file())


def _preview_frames_ready(folder: Path, expected: list[Path]) -> bool:
    if not expected:
        return False
    present = {path.name for path in list_preview_pngs(folder)}
    return all(path.name in present and png_readable(path) for path in expected)


def _stage_num(path: Path) -> int:
    match = re.search(r"_s(\d+)$", path.stem)
    return int(match.group(1)) if match else 0


def _beat_for_slide(path: Path, beats: list[dict]) -> dict | None:
    stem = path.stem
    core = re.sub(r"_s\d+$", "", stem)
    core = re.sub(r"_c\d+$", "", core)
    bid = core.split("_", 1)[1] if "_" in core else core
    for beat in beats:
        if beat.get("id") == bid:
            return beat
    print(f"preview warn: no beat id {bid!r} for {path.name}")
    return None


def _plan_caption_preview_jobs(
    pack: list[Path],
    beats: list[dict],
    lang: str,
    dest_dir: Path,
    cap_dir: Path,
    frame_w: int,
    frame_h: int,
) -> tuple[list[tuple[Path, str, Path, Path, int, int]], list[str]]:
    jobs: list[tuple[Path, str, Path, Path, int, int]] = []
    failures: list[str] = []
    grouped: dict[str, list[tuple[Path, dict]]] = {}
    beat_by_id = {beat.get("id"): beat for beat in beats}
    for slide in pack:
        stem = slide.stem
        core = re.sub(r"_s\d+$", "", stem)
        core = re.sub(r"_c\d+$", "", core)
        bid = core.split("_", 1)[1] if "_" in core else core
        beat = beat_by_id.get(bid)
        if beat is None:
            print(f"preview warn: no beat id {bid!r} for {slide.name}")
            failures.append(f"preview skip unmatched {slide.name}")
            continue
        grouped.setdefault(beat["id"], []).append((slide, beat))
    for items in grouped.values():
        beat = items[0][1]
        slides_for = [slide for slide, _ in items]
        staged = [slide for slide in slides_for if _stage_num(slide)]
        if staged:
            slides_for = sorted(staged, key=_stage_num)
        else:
            slides_for = sorted(slides_for, key=lambda path: path.name)
        chunks = stage_scripts(beat, lang, len(slides_for))
        pages_all: list[str] = []
        for slide, chunk in zip(slides_for, chunks):
            pages = caption_pages(chunk, frame_size=(frame_w, frame_h))
            pages_all.extend(pages)
            for i, page in enumerate(pages, start=1):
                stem = slide.stem if len(pages) == 1 else f"{slide.stem}_c{i}"
                jobs.append((slide, page, cap_dir / f"{stem}.png", dest_dir / f"{stem}.png", frame_w, frame_h))
        expected = "".join(chunks)
        if _caption_letters(expected) != _caption_letters("".join(pages_all)):
            print(f"preview coverage miss {beat.get('id')} {lang}")
    return jobs, failures


def render_caption_previews(
    lesson: dict,
    slides: list[Path],
    out_dir: Path,
    langs: list[str] | None = None,
    match_titles: bool = False,
    shared_slides: list[Path] | None = None,
    theme: dict | None = None,
    stage_cards: bool = True,
    cells: dict[str, tuple[str, str, str]] | None = None,
    force: bool = False,
) -> list[Path]:
    del slides, shared_slides
    langs = list(langs) if langs else script_langs(lesson)
    spec = frame_spec_for_lesson(lesson)
    frame_w, frame_h = spec.width, spec.height
    beats = lesson["beats"]
    written: list[Path] = []
    failures: list[str] = []
    durations = [float(beat.get("seconds") or 20) for beat in beats]
    plans: list[tuple[str, str, str, str | None, str, str]] = []
    if cells:
        for name, (voice, _cap, slide_lang) in cells.items():
            code, second = bilingual_pair(voice, _cap, slide_lang)
            slide_folder = code if not second else f"{code}+{second}"
            plans.append((name, voice, code, second, slide_folder, slide_folder))
    if not plans:
        for lang in langs:
            code = label_code(lang) if match_titles else label_code(langs[0])
            dest_folder = code if match_titles else label_code(lang)
            plans.append((lang, lang, code, None, code, dest_folder))
    keep = {dest_folder for _n, _v, _c, _s, _slide_f, dest_folder in plans}
    preview_root = out_dir / "preview"
    if preview_root.is_dir():
        for child in preview_root.iterdir():
            if child.is_dir() and child.name not in keep and child.name != "_bars":
                shutil.rmtree(child, ignore_errors=True)
    done_folders: set[str] = set()
    unique: list[str] = []
    for _n, _v, _c, _s, _slide_f, dest_folder in plans:
        if dest_folder not in unique:
            unique.append(dest_folder)
    plan_n = max(1, len(unique))
    plan_i = 0
    for _name, lang, code, second, folder, dest_name in plans:
        if dest_name in done_folders:
            continue
        done_folders.add(dest_name)
        plan_i += 1
        fold_t0 = time.perf_counter()
        slide_dir = out_dir / "slides" / folder
        need = lesson_stamp(lesson, theme, code, second, stage_cards)
        pack: list[Path] = []
        try:
            # Base stills must all be present. write_stage_slides restores any
            # missing staged _sN.png after this unstaged completeness check.
            base_reusable = stamp_cache_reusable(
                slide_dir, need, lesson, stage_cards=False, durations=durations,
            )
            if not base_reusable:
                pack = render_lesson_slides(
                    lesson, slide_dir, label_lang=code, theme=theme, second_lang=second
                )
                write_stamp(slide_dir, need)
                print(f"preview slides rebuilt {folder} ({len(pack)} png)")
            if stage_cards:
                staged, _holds = write_stage_slides(
                    lesson,
                    slide_dir,
                    code,
                    durations,
                    theme=theme,
                    force=True,
                    second_lang=second,
                    slide_style=lesson.get("slide_style"),
                )
                if staged:
                    pack = staged
                elif not pack and slide_dir.is_dir():
                    pack = sorted(p for p in slide_dir.glob("*.png"))
            elif base_reusable and slide_dir.is_dir():
                pack = sorted(p for p in slide_dir.glob("*.png"))
        except Exception as exc:  # noqa: BLE001
            msg = f"preview cannot paint slides {folder}: {type(exc).__name__}: {exc}"
            print(msg)
            failures.append(msg)
            continue
        pack = [p for p in pack if p.is_file()]
        if not pack:
            msg = f"preview skip {folder}: no slide PNGs in {slide_dir}"
            print(msg)
            failures.append(msg)
            continue
        dest_dir = out_dir / "preview" / dest_name
        cap_opts = {
            "kind": "caption-preview",
            "layout_version": LAYOUT_VERSION,
            "size": os.environ.get("VF_CAPTION_SIZE", ""),
            "align": os.environ.get("VF_CAPTION_ALIGN", ""),
            "lines": caption_lines_env_value(),
            "opacity": os.environ.get("VF_CAPTION_OPACITY", ""),
            "lang": lang,
            "folder": dest_name,
            "code": code,
            "second": second,
            "match_titles": bool(match_titles),
            "stage_cards": bool(stage_cards),
            "frame": [int(frame_w), int(frame_h)],
            "theme": {
                key: theme[key]
                for key in sorted(theme)
                if key != "file"
            } if isinstance(theme, dict) else None,
            "slides": need,
            "slide_files": [
                {**file_fingerprint(path), "name": path.name}
                for path in pack
            ],
            "scripts": [stage_scripts(beat, lang, 8) for beat in beats],
            "lesson": {
                key: lesson[key]
                for key in lesson
                if not str(key).startswith("_")
            } if isinstance(lesson, dict) else {},
            "v": "2026-09-19-preview-stage-lines",
        }
        cap_stamp = sha256_obj(cap_opts)
        cap_dir = out_dir / "preview" / "_bars" / lang
        jobs, plan_failures = _plan_caption_preview_jobs(
            pack, beats, lang, dest_dir, cap_dir, frame_w, frame_h,
        )
        expected = [job[3] for job in jobs]
        if (
            not force
            and stamp_matches(dest_dir, cap_stamp)
            and _preview_frames_ready(dest_dir, expected)
        ):
            kept = sorted(path for path in expected if path.is_file())
            written.extend(kept)
            print(f"preview reuse {dest_name} ({len(kept)} png)")
            print(f"progress: preview {plan_i}/{plan_n} {dest_name} reuse")
            print(f"timing: captions {dest_name} {time.perf_counter() - fold_t0:.1f}s")
            continue
        failures.extend(plan_failures)
        dest_dir.mkdir(parents=True, exist_ok=True)
        for stale in dest_dir.glob("*.png"):
            stale.unlink()
        workers = _preview_workers()
        print(f"preview stamp {dest_name}: {len(jobs)} frames, {workers} workers")
        if jobs:
            if workers <= 1 or len(jobs) <= 1:
                for job in jobs:
                    dest, err = _stamp_caption_frame(*job)
                    if err:
                        msg = f"preview fail {dest_name}/{dest.stem}: {err}"
                        print(msg)
                        failures.append(msg)
                    else:
                        written.append(dest)
            else:
                pool = ThreadPoolExecutor(max_workers=workers)
                try:
                    futs = [pool.submit(_stamp_caption_frame, *job) for job in jobs]
                    for fut in as_completed(futs):
                        dest, err = fut.result()
                        if err:
                            msg = f"preview fail {dest_name}/{dest.stem}: {err}"
                            print(msg)
                            failures.append(msg)
                        else:
                            written.append(dest)
                except BaseException:
                    pool.shutdown(wait=True, cancel_futures=True)
                    raise
                else:
                    pool.shutdown(wait=True)
        if any(dest_dir.glob("*.png")):
            write_stamp(dest_dir, cap_stamp)
        print(f"progress: preview {plan_i}/{plan_n} {dest_name}")
        print(f"timing: captions {dest_name} {time.perf_counter() - fold_t0:.1f}s")
    if not written:
        detail = "; ".join(failures[:6]) or "no caption frames"
        raise RuntimeError(f"caption preview wrote no frames ({detail})")
    if failures:
        print(f"preview notes: {len(failures)} issue(s), {len(written)} frames kept")
    return written
