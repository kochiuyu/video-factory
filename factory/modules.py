#!/usr/bin/env python3
"""Join short lessons into a 5–10 minute teaching module."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

from build_report import BuildReport  # noqa: E402
from cache import stamp_ok, write_mark  # noqa: E402
from ff import probe_duration, video_ok  # noqa: E402
from mux import concat_clips as _default_concat_clips, concat_clips_key  # noqa: E402
from pack import parse_speeds, write_experiment_pack  # noqa: E402
from quiz import export_module_quiz  # noqa: E402
from catalog import MODULES, lesson_path, out_dir as lesson_out_dir  # noqa: E402
from validate import load_lesson, validate  # noqa: E402

concat_clips = _default_concat_clips

ROOT = Path(__file__).resolve().parents[1]


def _load_yaml_fast(path: Path) -> Any:
    return yaml.load(path.read_text(encoding="utf-8-sig"), Loader=_YAML_LOADER)


def is_minicourse(data: object) -> bool:
    if isinstance(data, Path):
        if data.parent.name == "minicourses":
            return True
        if data.parent.name == "modules":
            return False
        try:
            data = _load_yaml_fast(data)
        except Exception:
            return False
    return isinstance(data, dict) and data.get("kind") == "minicourse"


def is_module(data: object) -> bool:
    if isinstance(data, Path):
        if data.parent.name == "minicourses":
            return False
        if data.parent.name == "modules":
            return True
        try:
            data = _load_yaml_fast(data)
        except Exception:
            return False
    if not isinstance(data, dict) or data.get("kind") == "minicourse":
        return False
    return data.get("kind") == "module" or bool(data.get("lessons"))


def load_module(path: Path) -> dict[str, Any]:
    path = Path(path)
    data = _load_yaml_fast(path)
    if not isinstance(data, dict):
        raise ValueError("Module file must be a mapping.")
    data["_path"] = path
    return data


def module_errors(mod: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not mod.get("id"):
        errors.append("Missing field: id")
    if not mod.get("title_en"):
        errors.append("Missing field: title_en")
    raw_ids = mod.get("lessons")
    if raw_ids is None:
        ids: list[Any] = []
    elif isinstance(raw_ids, list):
        ids = list(raw_ids)
    else:
        errors.append("lessons must be a list.")
        ids = []
    if len(ids) < 2:
        errors.append("A module needs at least two lessons.")
    if len(ids) > 6:
        errors.append("A module should stay under six lessons (5–10 minutes).")
    seen: set[Any] = set()
    total = 0.0
    for lid in ids:
        try:
            hash(lid)
        except TypeError:
            errors.append(f"Invalid lesson id {lid!r}.")
            continue
        if lid in seen:
            errors.append(f"Duplicate lesson {lid}.")
        seen.add(lid)
        path = lesson_path(lid)
        if path is None:
            errors.append(f"Lesson not found: {lid}.yaml")
            continue
        try:
            lesson = load_lesson(path)
            errs = [e for e in validate(lesson, glyphs=False) if not e.startswith("Beat seconds")]
            errors.extend(f"{lid}: {e}" for e in errs)
            total += float(lesson.get("duration_target_s") or 0)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{lid}: {exc}")
    if total and (total < 240 or total > 720):
        errors.append(f"Stacked target is {int(total)}s; grant modules are 5–10 minutes.")
    return errors


def build_minicourse(
    course_path: Path,
    out_root: Path,
    *,
    label_lang: str = "en",
    tts: bool = True,
    force_tts: bool = False,
    wanted_cells: list[str] | None = None,
    match_titles: bool = False,
    theme_name: str | None = None,
    progress_bar: bool = True,
    stage_cards: bool = True,
    experiment_pack: bool = False,
    pack_speeds: list[float] | None = None,
    pack_nocap: bool = False,
    slides_only: bool = False,
    caption_preview: bool = False,
    contact_sheet: bool = False,
    force: bool = False,
    report: BuildReport | None = None,
) -> list[Path]:
    """Paint each short. Do not concatenate, and do not apply the six-lesson module cap."""
    from build import build

    course = load_module(course_path)
    raw_ids = course.get("lessons")
    errors: list[str] = []
    if not course.get("id"):
        errors.append("Missing field: id")
    if raw_ids is None:
        ids: list[Any] = []
    elif isinstance(raw_ids, list):
        ids = list(raw_ids)
    else:
        errors.append("lessons must be a list.")
        ids = []
    if len(ids) < 2:
        errors.append("A mini-course needs at least two lessons.")
    seen: set[Any] = set()
    resolved_children: dict[Any, Path] = {}
    for lid in ids:
        if lid in seen:
            errors.append(f"Duplicate lesson {lid}.")
        seen.add(lid)
        child = lesson_path(lid)
        if child is None:
            errors.append(f"Lesson not found: {lid}.yaml")
        else:
            resolved_children[lid] = child
    if errors:
        print("INVALID mini-course:")
        for e in errors:
            print(" -", e)
        raise ValueError(f"Invalid collection {course_path.name}")
    print(f"mini-course: {course['id']} <- {len(ids)} shorts, not joined")
    child_kw: dict[str, Any] = dict(
        label_lang=label_lang,
        tts=tts,
        force_tts=force_tts,
        slides_only=slides_only,
        caption_preview=caption_preview,
        contact_sheet=contact_sheet,
        wanted_cells=wanted_cells,
        match_titles=match_titles,
        theme_name=theme_name,
        progress_bar=progress_bar,
        stage_cards=stage_cards,
        experiment_pack=experiment_pack,
        pack_speeds=pack_speeds,
        pack_nocap=pack_nocap,
        force=force,
    )
    videos: list[Path] = []
    failures: list[Any] = []
    for lid in ids:
        print(f"\n######## {lid} ########")
        try:
            child = resolved_children.get(lid) or lesson_path(lid)
            if child is None:
                raise FileNotFoundError(f"Lesson not found: {lid}.yaml")
            rendered = report.run(child, build, out_root, **child_kw) if report else build(child, out_root, **child_kw)
            videos.extend(rendered)
        except Exception as exc:
            print(f"FAILED {lid}: {exc}")
            failures.append(lid)
    if failures:
        raise RuntimeError(f"Mini-course members failed: {', '.join(failures)}")
    print(f"mini-course: finished {len(ids)} shorts; no concat")
    return videos


def list_modules() -> list[Path]:
    MODULES.mkdir(exist_ok=True)
    # Case-sensitive name, then POSIX path: pathlib sort is case-insensitive on Windows.
    return sorted(MODULES.glob("*.yaml"), key=lambda path: (path.name, path.as_posix()))


def _shift_srt(text: str, offset: float, start_index: int) -> tuple[str, int]:
    lines = text.lstrip("\ufeff").splitlines()
    out: list[str] = []
    index = start_index
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.isdigit() and i + 1 < len(lines) and " --> " in lines[i + 1]:
            out.append(str(index))
            index += 1
            out.append(_shift_stamp_line(lines[i + 1], offset))
            i += 2
            while i < len(lines) and lines[i].strip():
                out.append(lines[i])
                i += 1
            out.append("")
            continue
        i += 1
    return "\n".join(out).rstrip() + "\n", index


def _shift_stamp_line(line: str, offset: float) -> str:
    a, b = line.split(" --> ", 1)
    return f"{_add(a.strip(), offset)} --> {_add(b.strip(), offset)}"


def _add(stamp: str, offset: float) -> str:
    from mux import format_srt_timestamp

    hh, mm, rest = stamp.replace(".", ",").split(":")
    ss, ms = (rest + ",000").split(",")[:2]
    total = int(hh) * 3600 + int(mm) * 60 + int(ss) + int(ms[:3].ljust(3, "0")) / 1000.0 + offset
    return format_srt_timestamp(total)


def _concat_srts(parts: list[tuple[Path, float]], dest: Path) -> Path | None:
    if not any(p.is_file() for p, _d in parts):
        return None
    chunks: list[str] = []
    idx = 1
    t = 0.0
    for path, dur in parts:
        if path.is_file():
            body, idx = _shift_srt(path.read_text(encoding="utf-8-sig"), t, idx)
            chunks.append(body)
        t += max(dur, 0.0)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(chunks).strip() + "\n", encoding="utf-8", newline="\n")
    return dest


def build_module(
    module_path: Path,
    out_root: Path,
    *,
    label_lang: str = "en",
    tts: bool = True,
    force_tts: bool = False,
    wanted_cells: list[str] | None = None,
    match_titles: bool = False,
    theme_name: str | None = None,
    progress_bar: bool = True,
    stage_cards: bool = True,
    experiment_pack: bool = False,
    pack_speeds: list[float] | None = None,
    pack_nocap: bool = False,
    slides_only: bool = False,
    caption_preview: bool = False,
    contact_sheet: bool = False,
    force: bool = False,
    report: BuildReport | None = None,
) -> list[Path]:
    from build import StepClock, build

    mod = load_module(module_path)
    errors = module_errors(mod)
    fatal = [e for e in errors if "Stacked target" not in e]
    if fatal:
        print("INVALID module:")
        for e in fatal:
            print(" -", e)
        raise ValueError(f"Invalid module {module_path.name}")
    for e in errors:
        print("note:", e)
    mid = mod["id"]
    members = list(mod.get("lessons") or [])
    print(f"module: {mid} <- {' + '.join(members)}")
    export_module_quiz(mod, lesson_out_dir(mid, module=True, root=out_root))
    child_kw: dict[str, Any] = dict(
        label_lang=label_lang,
        tts=tts,
        force_tts=force_tts,
        slides_only=slides_only,
        caption_preview=caption_preview,
        contact_sheet=contact_sheet,
        wanted_cells=wanted_cells,
        match_titles=match_titles,
        theme_name=theme_name,
        progress_bar=progress_bar,
        stage_cards=stage_cards,
        experiment_pack=False,
        pack_speeds=None,
        pack_nocap=False,
        nocap_cells=bool(experiment_pack and pack_nocap),
        write_pdfs=False,
        force=force,
    )
    n = len(members)
    clock = StepClock(report)
    member_videos: dict[Any, dict[str, Path]] = {}
    resolved_paths: dict[Any, Path] = {}
    for i, lid in enumerate(members, start=1):
        print(f"progress: module {i}/{n} build {lid}")
        print(f"######## {lid} (module part {i}/{n}) ########")
        child = lesson_path(lid)
        if child is None:
            raise FileNotFoundError(f"Lesson not found: {lid}.yaml")
        resolved_paths[lid] = child
        verified = report.run(child, build, out_root, **child_kw) if report else build(child, out_root, **child_kw)
        member_videos[lid] = {path.stem.removeprefix(f"{lid}_"): path for path in verified}
        clock.lap(lid)
    if slides_only or caption_preview:
        n_png = 0
        folder_kind = "preview" if caption_preview else "slides"
        for lid in members:
            folder = lesson_out_dir(lid, module=False, root=out_root) / folder_kind
            if folder.is_dir():
                n_png += sum(1 for _ in folder.rglob("*.png"))
        print(f"module: {n_png} {folder_kind} PNG across {len(members)} shorts; skip module mux")
        print(f"{'caption-preview' if caption_preview else 'slides-only'}: wrote {n_png} PNG files; skipped TTS and mux")
        try:
            from pdfexport import export_preview_pdfs

            pdf_kinds = ("captions",) if caption_preview else ("slides",)
            pdfs = export_preview_pdfs(mid, out_root, pdf_kinds, force=force)
            if pdfs:
                print("pdf:", ", ".join(p.name for p in pdfs))
        except Exception as exc:  # noqa: BLE001
            print(f"pdf skip: {exc}")
        clock.total()
        return []
    out_dir = lesson_out_dir(mid, module=True, root=out_root)
    cell_dir = out_dir / "cells"
    cell_dir.mkdir(parents=True, exist_ok=True)
    srt_dir = out_dir / "srt"
    srt_dir.mkdir(parents=True, exist_ok=True)
    names = set.intersection(*(set(rows) for rows in member_videos.values()))
    if not names:
        raise RuntimeError(f"No video cuts are available across every lesson in {mid}.")
    videos: list[Path] = []
    for name in sorted(names):
        clips = [member_videos[lid][name] for lid in members]
        dest = cell_dir / f"{mid}_{name}.mp4"
        print(f"progress: module-join {name}")
        print(f"module concat: {dest.name} ({len(clips)} lessons)")
        join_key = concat_clips_key(clips)
        reused = stamp_ok(dest, join_key) and video_ok(dest)
        if reused:
            print(f"module concat: reuse {dest.name}")
        elif concat_clips is _default_concat_clips:
            concat_clips(clips, dest, key=join_key)
        else:
            concat_clips(clips, dest)
            write_mark(dest, join_key)
        if not name.endswith("_nocap"):
            srt_paths = [clip.parent.parent / "srt" / f"{name}.srt" for clip in clips]
            has_srt = any(p.is_file() for p in srt_paths)
            srt_parts = [
                (p, probe_duration(clip) if has_srt else 0.0)
                for p, clip in zip(srt_paths, clips)
            ]
            _concat_srts(srt_parts, srt_dir / f"{name}.srt")
        duration = probe_duration(dest)
        print("cell:", dest, f"({duration:.1f}s)")
        if report:
            report.video(name, dest, duration, reused)
        videos.append(dest)
    if experiment_pack:
        from langs import label_code, selected_cells
        from pack import pack_videos

        first_id = members[0]
        first_path = resolved_paths.get(first_id) or lesson_path(first_id)
        if first_path is None:
            raise FileNotFoundError(f"Lesson not found: {first_id}.yaml")
        first = load_lesson(first_path)
        cells = selected_cells(first, wanted_cells)
        if not match_titles:
            shared = label_code(label_lang)
            cells = {
                name: (voice, captions, shared if name in {"en", "zh", "hk"} else slides)
                for name, (voice, captions, slides) in cells.items()
            }
        csv_path = write_experiment_pack(
            out_dir, mid, cells, pack_speeds or parse_speeds(None), sources=videos,
        )
        packed = pack_videos(csv_path)
        if report:
            for path in packed:
                report.video(path.stem, path, probe_duration(path))
        videos.extend(packed)
        print("experiment-pack:", csv_path)
    clock.lap("join")
    print(f"module: done {mid}")
    clock.total()
    return videos
