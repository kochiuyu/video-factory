#!/usr/bin/env python3
"""Opt-in labelled contact sheets for visual QA.

Compose grids from existing slide PNGs. Paint missing stills only when
asked. Never call TTS or mux video. Animated beats use a still when one
exists, otherwise a placeholder tile.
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
import json
import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from catalog import existing_out_dir, lesson_path, out_dir as lesson_out_dir, out_root as resolve_out_root
from langs import bilingual_pair, label_code, parse_wanted, selected_cells
from paths import latin_regular
from slides import (
    H,
    W,
    apply_theme_fonts,
    cached_or_measure_fit_warnings,
    capture_landscape_fit_warnings,
    lesson_stamp,
    render_lesson_slides,
    stage_count,
    write_fit_warnings,
    write_stamp,
    write_stage_slides,
)
from theme import load_theme
from validate import load_lesson


SHEET_DIR_NAME = "contact-sheets"
MANIFEST_NAME = "manifest.json"
TILE_W = 384
LABEL_H = 36
GAP = 12
PAD = 16
HEAD_H = 64
COLS_DEFAULT = 4
BG = (247, 244, 238)
INK = (11, 31, 58)
MUTED = (70, 80, 96)
FIT_BORDER = (196, 72, 32)
PLACEHOLDER_BG = (226, 230, 236)
PLACEHOLDER_INK = (70, 80, 96)
FIT_RE = re.compile(
    r"landscape fit:\s*beat=(?P<beat>\S+)\s+lang=(?P<lang>\S+)\s+"
    r"role=(?P<role>\S+)\s+size=(?P<size>\d+)\s+below readable floor\s+(?P<floor>\d+)",
    re.IGNORECASE,
)
HIDDEN_LESSON_DIRS = {"_inbox", "_attic", "_drafts"}


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = latin_regular()
    if path:
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def parse_landscape_fit_warning(message: str) -> dict | None:
    """Parse a PR #116 warning line. Unknown text returns None."""
    match = FIT_RE.search(str(message or ""))
    if not match:
        return None
    return {
        "message": str(message).strip(),
        "beat": match.group("beat"),
        "lang": match.group("lang"),
        "role": match.group("role"),
        "size": int(match.group("size")),
        "floor": int(match.group("floor")),
    }


def collect_report_warnings(out_root: Path, lesson_id: str, source_name: str | None = None) -> list[str]:
    """Read landscape-fit warnings from the newest matching build report."""
    reports = Path(out_root) / "reports"
    if not reports.is_dir():
        return []
    found: list[str] = []
    files = sorted(reports.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            continue
        matched = False
        for item in items:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("lesson_id") or "")
            source = str(item.get("source") or "")
            if item_id != lesson_id and source != (source_name or "") and Path(source).stem != lesson_id:
                continue
            matched = True
            for warning in item.get("warnings") or []:
                text = str(warning)
                if text.startswith("landscape fit:") and text not in found:
                    found.append(text)
        if matched:
            break
    return found


def slide_folder_name(code: str, second: str | None) -> str:
    return code if not second else f"{code}+{second}"


def cells_for_sheets(
    lesson: dict,
    wanted: list[str] | None,
    *,
    match_titles: bool,
    label_lang: str,
) -> dict[str, tuple[str, str, str]]:
    cells = selected_cells(lesson, wanted)
    if match_titles:
        return cells
    shared = label_code(label_lang)
    return {
        name: (voice, captions, shared if name in {"en", "zh", "hk"} else slides)
        for name, (voice, captions, slides) in cells.items()
    }


def _lesson_yaml_files(folder: Path) -> list[Path]:
    found: dict[str, Path] = {}
    for path in folder.glob("*.yaml"):
        found[path.name] = path
    for sub in sorted(folder.iterdir()):
        if not sub.is_dir() or sub.name.startswith(".") or sub.name in HIDDEN_LESSON_DIRS:
            continue
        for path in sub.glob("*.yaml"):
            found[path.name] = path
    return sorted(found.values(), key=lambda p: p.name)


def _looks_like_lesson_output(folder: Path) -> bool:
    if not folder.is_dir():
        return False
    if any((folder / name).is_dir() for name in ("slides", "cells", "preview", "captions", "anim", SHEET_DIR_NAME)):
        return True
    return lesson_path(folder.name) is not None and not any(folder.glob("*.yaml"))


def resolve_inputs(raw_paths: list[Path]) -> list[dict]:
    """Turn YAML files, series folders, and lesson output folders into jobs."""
    jobs: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for raw in raw_paths:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        else:
            path = path.resolve()
        if path.is_file() and path.suffix.lower() in {".yaml", ".yml"}:
            key = ("yaml", str(path))
            if key not in seen:
                seen.add(key)
                jobs.append({"kind": "yaml", "yaml": path, "out_dir": None})
            continue
        if path.is_dir() and _looks_like_lesson_output(path):
            yaml_path = lesson_path(path.name)
            key = ("out", str(path))
            if key not in seen:
                seen.add(key)
                jobs.append({"kind": "output", "yaml": yaml_path, "out_dir": path, "lesson_id": path.name})
            continue
        if path.is_dir():
            files = _lesson_yaml_files(path)
            if not files:
                raise FileNotFoundError(f"No lesson YAML in {path}")
            for yaml_path in files:
                key = ("yaml", str(yaml_path.resolve()))
                if key not in seen:
                    seen.add(key)
                    jobs.append({"kind": "yaml", "yaml": yaml_path.resolve(), "out_dir": None})
            continue
        raise FileNotFoundError(f"Not a lesson YAML, series folder, or lesson output folder: {raw}")
    if not jobs:
        raise FileNotFoundError("Pass a lesson YAML, a series folder, or a lesson output folder.")
    return jobs


def _open_rgb(path: Path) -> Image.Image:
    with Image.open(path) as image:
        return image.convert("RGB")


def _fit_tile(image: Image.Image, width: int = TILE_W) -> Image.Image:
    height = max(1, round(image.height * width / max(1, image.width)))
    return image.resize((width, height), Image.Resampling.LANCZOS)


def placeholder_tile(label: str, size: tuple[int, int] = (int(W), int(H))) -> Image.Image:
    image = Image.new("RGB", size, PLACEHOLDER_BG)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, size[0] - 1, size[1] - 1], outline=(160, 168, 180), width=8)
    font = _font(48)
    text = label or "animated"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((size[0] - tw) / 2, (size[1] - th) / 2 - 20), text, font=font, fill=PLACEHOLDER_INK)
    sub = _font(32)
    note = "no rendered still"
    bbox = draw.textbbox((0, 0), note, font=sub)
    tw = bbox[2] - bbox[0]
    draw.text(((size[0] - tw) / 2, size[1] / 2 + 40), note, font=sub, fill=PLACEHOLDER_INK)
    return image


def _stage_paths(slide_dir: Path, index: int, beat_id: str) -> list[tuple[int, Path]]:
    if not slide_dir.is_dir():
        return []
    found = []
    for path in slide_dir.glob(f"{index:02d}_{beat_id}_s*.png"):
        match = re.search(r"_s(\d+)$", path.stem)
        if match:
            found.append((int(match.group(1)), path))
    return sorted(found)


def planned_tiles(lesson: dict, slide_dir: Path) -> list[dict]:
    """Every beat, and every staged still when those PNGs exist or stages are known."""
    tiles = []
    for index, beat in enumerate(lesson.get("beats") or [], start=1):
        beat_id = str(beat.get("id") or index)
        animated = str(beat.get("visual") or "") == "animated"
        staged = _stage_paths(slide_dir, index, beat_id)
        count = stage_count(beat)
        if staged:
            for stage, path in staged:
                tiles.append({
                    "index": index,
                    "beat": beat_id,
                    "stage": stage,
                    "animated": animated,
                    "path": path,
                })
            continue
        base = slide_dir / f"{index:02d}_{beat_id}.png"
        if base.is_file() or animated or count <= 1:
            tiles.append({
                "index": index,
                "beat": beat_id,
                "stage": None,
                "animated": animated,
                "path": base if base.is_file() else None,
            })
            continue
        for stage in range(1, count + 1):
            tiles.append({
                "index": index,
                "beat": beat_id,
                "stage": stage,
                "animated": animated,
                "path": None,
            })
    return tiles


def _warnings_for_tile(warnings: list[dict], beat: str, langs: set[str]) -> list[dict]:
    hits = []
    for row in warnings:
        if row.get("beat") != beat:
            continue
        lang = str(row.get("lang") or "")
        if langs and lang not in langs and lang != "?":
            continue
        hits.append(row)
    return hits


def _label_for(tile: dict) -> str:
    beat = tile["beat"]
    stage = tile.get("stage")
    if stage:
        return f"{tile['index']:02d}  {beat}  s{stage}"
    if tile.get("animated"):
        return f"{tile['index']:02d}  {beat}  animated"
    return f"{tile['index']:02d}  {beat}"


def compose_sheet(title: str, tiles: list[dict], cols: int = COLS_DEFAULT) -> tuple[Image.Image, list[dict]]:
    """Draw a labelled grid. Returns the sheet and tile boxes for the manifest."""
    cols = max(1, int(cols))
    sample_h = round(H * TILE_W / W)
    rows = max(1, (len(tiles) + cols - 1) // cols) if tiles else 1
    width = PAD * 2 + cols * TILE_W + (cols - 1) * GAP
    height = HEAD_H + PAD + rows * (sample_h + LABEL_H + GAP)
    sheet = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(sheet)
    draw.text((PAD, 18), title, font=_font(26), fill=INK)
    boxes = []
    for i, tile in enumerate(tiles):
        row, col = divmod(i, cols)
        x = PAD + col * (TILE_W + GAP)
        y = HEAD_H + row * (sample_h + LABEL_H + GAP)
        image = tile["image"]
        thumb = _fit_tile(image, TILE_W)
        if thumb.height != sample_h:
            canvas = Image.new("RGB", (TILE_W, sample_h), BG)
            canvas.paste(thumb, (0, max(0, (sample_h - thumb.height) // 2)))
            thumb = canvas
        sheet.paste(thumb, (x, y))
        flagged = bool(tile.get("landscape_fit"))
        if flagged:
            draw.rectangle([x, y, x + TILE_W - 1, y + sample_h - 1], outline=FIT_BORDER, width=6)
            badge = "FIT"
            font = _font(16)
            bw = draw.textbbox((0, 0), badge, font=font)
            badge_w = (bw[2] - bw[0]) + 12
            badge_h = (bw[3] - bw[1]) + 8
            draw.rectangle([x + TILE_W - badge_w - 8, y + 8, x + TILE_W - 8, y + 8 + badge_h], fill=FIT_BORDER)
            draw.text((x + TILE_W - badge_w - 2, y + 10), badge, font=font, fill=(255, 255, 255))
        elif tile.get("placeholder"):
            draw.rectangle([x, y, x + TILE_W - 1, y + sample_h - 1], outline=(160, 168, 180), width=2)
        label = tile.get("label") or _label_for(tile)
        draw.text((x, y + sample_h + 8), label, font=_font(16), fill=INK if not flagged else FIT_BORDER)
        boxes.append({
            "label": label,
            "box": [x, y, x + TILE_W, y + sample_h],
        })
    return sheet, boxes


def _ensure_slides(
    lesson: dict,
    slide_dir: Path,
    code: str,
    second: str | None,
    theme: dict,
    *,
    render: bool,
    stage_cards: bool,
) -> list[str]:
    warnings: list[str] = []
    missing_paint = False
    for index, beat in enumerate(lesson.get("beats") or [], start=1):
        if str(beat.get("visual") or "") == "animated":
            continue
        beat_id = str(beat.get("id") or index)
        base = slide_dir / f"{index:02d}_{beat_id}.png"
        staged = _stage_paths(slide_dir, index, beat_id)
        if not base.is_file() and not staged:
            missing_paint = True
            break
        if stage_cards and stage_count(beat) > 1 and not staged:
            missing_paint = True
            break
    if not missing_paint:
        return warnings
    if not render:
        return warnings
    slide_dir.mkdir(parents=True, exist_ok=True)
    durations = [float(beat.get("seconds") or 20) for beat in lesson.get("beats") or []]
    with capture_landscape_fit_warnings() as fit_warnings:
        render_lesson_slides(lesson, slide_dir, label_lang=code, theme=theme, second_lang=second)
        if stage_cards:
            write_stage_slides(
                lesson, slide_dir, code, durations, theme=theme, force=True, second_lang=second,
            )
        warnings.extend(fit_warnings)
    stamp = lesson_stamp(lesson, theme, code, second, stage_cards)
    write_stamp(slide_dir, stamp)
    write_fit_warnings(slide_dir, stamp, warnings)
    return warnings


def _measure_fit(
    lesson: dict,
    theme: dict,
    code: str,
    second: str | None,
    stage_cards: bool,
    slide_dir: Path,
) -> list[str]:
    durations = [float(beat.get("seconds") or 20) for beat in lesson.get("beats") or []]
    stamp = lesson_stamp(lesson, theme, code, second, stage_cards)
    return cached_or_measure_fit_warnings(
        slide_dir, stamp, lesson, theme, code, second,
        durations=durations if stage_cards else None,
        force=True,
    )


def write_lesson_sheets(
    lesson: dict,
    out_dir: Path,
    *,
    yaml_path: Path | None = None,
    wanted_cells: list[str] | None = None,
    match_titles: bool = False,
    label_lang: str = "en",
    theme_name: str | None = None,
    render: bool = False,
    measure_fit: bool = False,
    stage_cards: bool = True,
    cols: int = COLS_DEFAULT,
    extra_warnings: list[str] | None = None,
    out_root: Path | None = None,
) -> dict:
    """Write one labelled grid per cell, plus a JSON manifest, into the lesson output folder."""
    out_dir = Path(out_dir)
    dest = out_dir / SHEET_DIR_NAME
    dest.mkdir(parents=True, exist_ok=True)
    theme = load_theme(theme_name)
    for note in apply_theme_fonts(theme):
        print("theme:", note)
    lesson_id = str(lesson.get("id") or (yaml_path.stem if yaml_path else out_dir.name))
    source_name = yaml_path.name if yaml_path else f"{lesson_id}.yaml"
    report_root = Path(out_root) if out_root is not None else out_dir.parent.parent
    raw_warnings = list(extra_warnings or [])
    for warning in collect_report_warnings(report_root, lesson_id, source_name):
        if warning not in raw_warnings:
            raw_warnings.append(warning)
    cells = cells_for_sheets(lesson, wanted_cells, match_titles=match_titles, label_lang=label_lang)
    manifest: dict[str, Any] = {
        "lesson_id": lesson_id,
        "source": str(yaml_path) if yaml_path else None,
        "output_dir": str(out_dir),
        "render": bool(render),
        "measure_fit": bool(measure_fit),
        "cells": {},
        "landscape_fit_warnings": [],
        "sheets": [],
    }
    parsed_all: list[dict] = []
    written: list[Path] = []
    for name, (voice, captions, slides) in cells.items():
        code, second = bilingual_pair(voice, captions, slides)
        folder = slide_folder_name(code, second)
        slide_dir = out_dir / "slides" / folder
        cell_warnings = list(raw_warnings)
        cell_warnings.extend(_ensure_slides(
            lesson, slide_dir, code, second, theme, render=render, stage_cards=stage_cards,
        ))
        if measure_fit:
            for warning in _measure_fit(lesson, theme, code, second, stage_cards, slide_dir):
                if warning not in cell_warnings:
                    cell_warnings.append(warning)
        parsed = [row for row in (parse_landscape_fit_warning(text) for text in cell_warnings) if row]
        langs = {code, label_code(voice), folder}
        if second:
            langs.add(second)
        tiles_meta = []
        drawn = []
        for spec in planned_tiles(lesson, slide_dir):
            path = spec.get("path")
            placeholder = False
            source = None
            if path is not None and Path(path).is_file():
                image = _open_rgb(Path(path))
                source = str(Path(path))
            elif spec["animated"] or render is False:
                kind = "animated" if spec["animated"] else "missing slide"
                image = placeholder_tile(f"{spec['beat']}  {kind}")
                placeholder = True
            else:
                image = placeholder_tile(f"{spec['beat']}  missing slide")
                placeholder = True
            hits = _warnings_for_tile(parsed, spec["beat"], langs)
            tile = {
                **spec,
                "image": image,
                "placeholder": placeholder,
                "landscape_fit": hits,
                "label": _label_for(spec),
            }
            drawn.append(tile)
            tiles_meta.append({
                "index": spec["index"],
                "beat": spec["beat"],
                "stage": spec["stage"],
                "label": tile["label"],
                "animated": spec["animated"],
                "placeholder": placeholder,
                "source": source,
                "landscape_fit": hits,
            })
        title = f"{lesson_id}   {name}   {folder}"
        sheet, boxes = compose_sheet(title, drawn, cols=cols)
        for meta, box in zip(tiles_meta, boxes):
            meta["box"] = box["box"]
        sheet_name = f"{name.replace('+', '-')}.png"
        sheet_path = dest / sheet_name
        sheet.save(sheet_path, "PNG")
        sheet.close()
        for tile in drawn:
            tile["image"].close()
        written.append(sheet_path)
        for row in parsed:
            if row not in parsed_all:
                parsed_all.append(row)
        manifest["cells"][name] = {
            "voice": voice,
            "slide_folder": folder,
            "sheet": sheet_name,
            "tiles": tiles_meta,
            "landscape_fit_warnings": [row["message"] for row in parsed],
        }
        manifest["sheets"].append({"file": sheet_name, "cell": name, "slide_folder": folder})
        print(f"contact-sheet: {sheet_path}")
    manifest["landscape_fit_warnings"] = parsed_all
    manifest_path = dest / MANIFEST_NAME
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    written.append(manifest_path)
    print(f"contact-sheet: {manifest_path}")
    manifest["written"] = [str(path) for path in written]
    return manifest


def _job_lesson_and_out(job: dict, root: Path) -> tuple[dict, Path, Path | None]:
    yaml_path = job.get("yaml")
    out_dir = job.get("out_dir")
    if yaml_path is None:
        raise FileNotFoundError(
            f"No lesson YAML for output folder {out_dir}. Keep the folder name equal to the lesson id."
        )
    lesson = load_lesson(yaml_path)
    if isinstance(lesson, dict) and not lesson.get("_yaml"):
        lesson["_yaml"] = str(Path(yaml_path).resolve())
    lesson_id = str(lesson.get("id") or Path(yaml_path).stem)
    if out_dir is None:
        out_dir = existing_out_dir(lesson_id, root=root)
        if not out_dir.exists():
            out_dir = lesson_out_dir(lesson_id, root=root)
    return lesson, Path(out_dir), Path(yaml_path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Write labelled contact sheets from existing slide PNGs. No TTS or mux.",
    )
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Lesson YAML, series folder (lessons/STAT), or an existing lesson output folder.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Lesson output root. Default: $VF_OUT if set, otherwise <Downloads>/video-factory-out.",
    )
    parser.add_argument(
        "--cells",
        default="",
        help="Cells or language mixes to include, e.g. en,zh,hk,en+zh.",
    )
    parser.add_argument("--match-titles", action="store_true", help="Use each cell's slide language.")
    parser.add_argument("--labels", choices=("en", "zh"), default="en")
    parser.add_argument("--theme", default="cuhk-navy", help="Palette in themes/<name>.yaml.")
    parser.add_argument(
        "--render",
        action="store_true",
        help="Paint missing slide stills (slides only). Does not synthesize speech or mux video.",
    )
    parser.add_argument(
        "--measure-fit",
        action="store_true",
        help="Measure landscape text fit in memory and badge tiles under the readable floor.",
    )
    parser.add_argument(
        "--no-stage-cards",
        action="store_true",
        help="When painting, hold the finished slide; do not write staged stills.",
    )
    parser.add_argument("--cols", type=int, default=COLS_DEFAULT, help="Grid columns on each sheet.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = resolve_out_root(args.out)
    print("output root:", root)
    jobs = resolve_inputs(args.paths)
    wanted = parse_wanted(args.cells)
    failures = []
    for job in jobs:
        try:
            lesson, out_dir, yaml_path = _job_lesson_and_out(job, root)
            write_lesson_sheets(
                lesson,
                out_dir,
                yaml_path=yaml_path,
                wanted_cells=wanted,
                match_titles=args.match_titles,
                label_lang=args.labels,
                theme_name=args.theme,
                render=args.render,
                measure_fit=args.measure_fit,
                stage_cards=not args.no_stage_cards,
                cols=args.cols,
                out_root=root,
            )
        except Exception as exc:  # noqa: BLE001
            label = job.get("yaml") or job.get("out_dir") or job
            print(f"FAILED {label}: {exc}", flush=True)
            failures.append(str(label))
    if failures:
        raise SystemExit(f"{len(failures)} contact sheet job(s) failed: {', '.join(failures)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
