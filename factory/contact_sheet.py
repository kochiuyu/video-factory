#!/usr/bin/env python3
"""Opt-in labelled contact sheets for visual QA.

Compose grids from existing slide PNGs. With render, paint missing stills
and repaint when the lesson stamp is stale. Without render, read the PNGs
already on disk. Never call TTS or mux video. Animated beats use a still
when one exists, otherwise a keyframe from a cached MP4 already on disk,
otherwise a placeholder tile. Keyframe extraction never starts Manim or TTS.
``--captions`` / ``--with-captions`` stamps caption-bar previews and a
caption-safe overlay on each tile so QA sheets show how captions sit on slides.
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
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from catalog import existing_out_dir, lesson_path, out_dir as lesson_out_dir, out_root as resolve_out_root
from langs import bilingual_pair, label_code, parse_wanted, selected_cells
from paths import latin_regular
from slides import (
    apply_theme_fonts,
    cached_or_measure_fit_warnings,
    capture_landscape_fit_warnings,
    frame_spec_for_lesson,
    lesson_stamp,
    render_lesson_slides,
    stage_count,
    stamp_cache_reusable,
    write_fit_warnings,
    write_stamp,
    write_stage_slides,
)
from theme import load_theme
from validate import load_lesson


SHEET_DIR_NAME = "contact-sheets"
MANIFEST_NAME = "manifest.json"
INDEX_NAME = "index.json"
TILE_W = 384
PORTRAIT_TILE_W = 216
LABEL_H = 36
GAP = 12
PAD = 16
HEAD_H = 64
COLS_DEFAULT = 4
PORTRAIT_COLS_DEFAULT = 6
MIN_MP4_BYTES = 256
BG = (247, 244, 238)
INK = (11, 31, 58)
MUTED = (70, 80, 96)
FIT_BORDER = (196, 72, 32)
PLACEHOLDER_BG = (226, 230, 236)
PLACEHOLDER_INK = (70, 80, 96)
CAPTION_SAFE_OVERLAY = (196, 72, 32)
FIT_RE = re.compile(
    r"(?:landscape|portrait) fit:\s*beat=(?P<beat>\S+)\s+lang=(?P<lang>\S+)\s+"
    r"role=(?P<role>\S+)\s+size=(?P<size>\d+)\s+below readable floor\s+(?P<floor>\d+)",
    re.IGNORECASE,
)
OVERFLOW_RE = re.compile(
    r"(?:landscape|portrait) overflow:\s*beat=(?P<beat>\S+)\s+lang=(?P<lang>\S+)\s+"
    r"role=(?P<role>\S+)\s+size=(?P<size>\d+)\s+reason=(?P<reason>\S+)",
    re.IGNORECASE,
)
FIT_WARNING_PREFIXES = (
    "landscape fit:",
    "portrait fit:",
    "landscape overflow:",
    "portrait overflow:",
    "landscape caption:",
    "portrait caption:",
)
HIDDEN_LESSON_DIRS = {"_inbox", "_attic", "_drafts"}


@dataclass(frozen=True)
class SheetLayout:
    """Tile geometry for one lesson contact sheet."""

    tile_w: int
    cols: int
    frame_w: int
    frame_h: int
    sample_h: int
    portrait: bool


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = latin_regular()
    if path:
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _is_fit_warning(text: str) -> bool:
    return str(text or "").startswith(FIT_WARNING_PREFIXES)


def parse_landscape_fit_warning(message: str) -> dict | None:
    """Parse a landscape or portrait fit or overflow warning. Unknown text returns None."""
    text = str(message or "")
    match = FIT_RE.search(text)
    if match:
        return {
            "message": text.strip(),
            "beat": match.group("beat"),
            "lang": match.group("lang"),
            "role": match.group("role"),
            "size": int(match.group("size")),
            "floor": int(match.group("floor")),
        }
    match = OVERFLOW_RE.search(text)
    if not match:
        return None
    return {
        "message": text.strip(),
        "beat": match.group("beat"),
        "lang": match.group("lang"),
        "role": match.group("role"),
        "size": int(match.group("size")),
        "reason": match.group("reason"),
    }


def collect_report_warnings(out_root: Path, lesson_id: str, source_name: str | None = None) -> list[str]:
    """Read landscape and portrait fit warnings from the newest matching build report."""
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
                if _is_fit_warning(text) and text not in found:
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
    if (folder / "9x16").is_dir():
        return True
    return lesson_path(folder.name) is not None and not any(folder.glob("*.yaml"))


def _resolve_input_path(raw: Path) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        return (Path.cwd() / path).resolve()
    return path.resolve()


def is_series_directory(raw: Path) -> bool:
    """True when the path is a folder of lesson YAMLs, not one lesson output."""
    path = _resolve_input_path(raw)
    return path.is_dir() and not _looks_like_lesson_output(path)


def resolve_inputs(raw_paths: list[Path]) -> list[dict]:
    """Turn YAML files, series folders, and lesson output folders into jobs."""
    jobs: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for raw in raw_paths:
        path = _resolve_input_path(raw)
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
        converted = image.convert("RGB")
        converted.load()
        return converted


def _close_image(image: Image.Image | None) -> None:
    if image is None:
        return
    try:
        image.close()
    except Exception:
        pass


def _fit_tile(image: Image.Image, width: int = TILE_W) -> Image.Image:
    height = max(1, round(image.height * width / max(1, image.width)))
    return image.resize((width, height), Image.Resampling.LANCZOS)


def sheet_layout_for_lesson(lesson: dict | None, cols: int | None = None) -> SheetLayout:
    """Landscape stays 384px / 4 columns. Portrait uses narrower tiles and more columns."""
    spec = frame_spec_for_lesson(lesson if isinstance(lesson, dict) else {})
    portrait = int(spec.height) > int(spec.width)
    tile_w = PORTRAIT_TILE_W if portrait else TILE_W
    default_cols = PORTRAIT_COLS_DEFAULT if portrait else COLS_DEFAULT
    use_cols = default_cols if cols is None else max(1, int(cols))
    sample_h = max(1, round(int(spec.height) * tile_w / max(1, int(spec.width))))
    return SheetLayout(
        tile_w=tile_w,
        cols=use_cols,
        frame_w=int(spec.width),
        frame_h=int(spec.height),
        sample_h=sample_h,
        portrait=portrait,
    )


def placeholder_tile(label: str, size: tuple[int, int] | None = None) -> Image.Image:
    frame = size or (1920, 1080)
    image = Image.new("RGB", frame, PLACEHOLDER_BG)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, frame[0] - 1, frame[1] - 1], outline=(160, 168, 180), width=8)
    font = _font(48)
    text = label or "animated"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((frame[0] - tw) / 2, (frame[1] - th) / 2 - 20), text, font=font, fill=PLACEHOLDER_INK)
    sub = _font(32)
    note = "no rendered still"
    bbox = draw.textbbox((0, 0), note, font=sub)
    tw = bbox[2] - bbox[0]
    draw.text(((frame[0] - tw) / 2, frame[1] / 2 + 40), note, font=sub, fill=PLACEHOLDER_INK)
    return image


def _usable_mp4(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size >= MIN_MP4_BYTES
    except OSError:
        return False


def _cache_lang_names(code: str, voice: str, folder: str) -> list[str]:
    names: list[str] = []
    for raw in (code, voice, folder, label_code(voice), "en"):
        token = str(raw or "").strip()
        if not token or "+" in token:
            continue
        mapped = label_code(token) if token != "zh_hk" else "zh_hk"
        if token in {"hk", "zh_hk", "zhhk"}:
            mapped = "zh_hk"
        if mapped not in names:
            names.append(mapped)
    return names


def anim_cache_roots(out_dir: Path, lesson: dict | None) -> list[Path]:
    """Match factory.anim.anim_cache_dir: landscape anim/, portrait 9x16/anim/."""
    root = Path(out_dir)
    spec = frame_spec_for_lesson(lesson if isinstance(lesson, dict) else {})
    if int(spec.height) > int(spec.width):
        return [root / "9x16" / "anim", root / "anim"]
    return [root / "anim", root / "9x16" / "anim"]


def find_cached_animated_mp4(
    out_dir: Path,
    lesson: dict,
    *,
    beat_id: str,
    index: int,
    cell_name: str,
    lang_names: list[str],
) -> Path | None:
    """Return a cached animated beat MP4 already on disk, or None.

    Looks at muxed cell clips first, then the silent Manim cache written by
    factory.anim: ``anim/<lang>/<beat>-<key>.mp4`` or
    ``9x16/anim/<lang>/<beat>-<key>.mp4``. Does not import Manim or TTS.
    """
    root = Path(out_dir)
    clip = root / "clips" / cell_name / f"{int(index):02d}_{beat_id}.mp4"
    if _usable_mp4(clip):
        return clip
    nocap = root / "clips" / cell_name / f"{int(index):02d}_{beat_id}_nocap.mp4"
    if _usable_mp4(nocap):
        return nocap
    newest: Path | None = None
    newest_mtime = -1.0
    for cache_root in anim_cache_roots(root, lesson):
        lang_dirs: list[Path] = []
        for lang in lang_names:
            folder = cache_root / lang
            if folder.is_dir():
                lang_dirs.append(folder)
        if cache_root.is_dir():
            for child in sorted(cache_root.iterdir()):
                if child.is_dir() and child not in lang_dirs:
                    lang_dirs.append(child)
        for folder in lang_dirs:
            try:
                matches = list(folder.glob(f"{beat_id}-*.mp4"))
            except OSError:
                continue
            for match in matches:
                if not _usable_mp4(match):
                    continue
                try:
                    mtime = match.stat().st_mtime
                except OSError:
                    continue
                if mtime >= newest_mtime:
                    newest = match
                    newest_mtime = mtime
    return newest


def _ffmpeg_available() -> bool:
    try:
        from ff import ffmpeg_exe

        ffmpeg_exe()
        return True
    except Exception:
        return False


def _keyframe_seek_seconds(mp4: Path) -> list[float]:
    seeks = [0.0]
    try:
        from ff import probe_duration

        duration = float(probe_duration(mp4))
        if duration > 0.1:
            midpoint = max(0.0, duration / 2.0)
            seeks = [midpoint, 0.0]
    except Exception:
        seeks = [0.0]
    return seeks


def extract_video_keyframe(mp4: Path) -> Image.Image | None:
    """Grab one representative frame with ffmpeg. Failures return None."""
    if not _usable_mp4(mp4) or not _ffmpeg_available():
        return None
    try:
        from ff import check_call
    except Exception:
        return None
    with tempfile.TemporaryDirectory(prefix="vf-sheet-frame-") as tmp:
        dest = Path(tmp) / "keyframe.png"
        for seek in _keyframe_seek_seconds(mp4):
            try:
                if dest.exists():
                    dest.unlink()
            except OSError:
                pass
            try:
                check_call(
                    [
                        "-y",
                        "-ss",
                        f"{seek:.3f}",
                        "-i",
                        str(mp4),
                        "-frames:v",
                        "1",
                        "-f",
                        "image2",
                        str(dest),
                    ],
                    timeout=30,
                )
            except Exception:
                continue
            if not dest.is_file() or dest.stat().st_size <= 0:
                continue
            try:
                return _open_rgb(dest)
            except Exception:
                continue
    return None


def animated_tile_image(
    out_dir: Path,
    lesson: dict,
    spec: dict,
    *,
    cell_name: str,
    lang_names: list[str],
    frame_size: tuple[int, int],
) -> tuple[Image.Image, bool, str | None]:
    """Still PNG, else cached-MP4 keyframe, else placeholder. Never renders Manim."""
    path = spec.get("path")
    if path is not None and Path(path).is_file():
        return _open_rgb(Path(path)), False, str(Path(path))
    if spec.get("animated"):
        mp4 = find_cached_animated_mp4(
            out_dir,
            lesson,
            beat_id=str(spec.get("beat") or ""),
            index=int(spec.get("index") or 0),
            cell_name=cell_name,
            lang_names=lang_names,
        )
        if mp4 is not None:
            frame = extract_video_keyframe(mp4)
            if frame is not None:
                return frame, False, str(mp4)
        image = placeholder_tile(f"{spec['beat']}  animated", size=frame_size)
        return image, True, None
    image = placeholder_tile(f"{spec['beat']}  missing slide", size=frame_size)
    return image, True, None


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


def _active_caption_metrics() -> tuple[int, int]:
    from mux import (
        CAPTION_SIZE_DEFAULT,
        CAPTION_SIZE_MAX,
        CAPTION_SIZE_MIN,
        caption_line_count,
    )

    raw = os.environ.get("VF_CAPTION_SIZE", CAPTION_SIZE_DEFAULT) or CAPTION_SIZE_DEFAULT
    try:
        size = int(raw)
    except (TypeError, ValueError):
        size = int(CAPTION_SIZE_DEFAULT)
    size = max(int(CAPTION_SIZE_MIN), min(int(CAPTION_SIZE_MAX), size))
    return size, caption_line_count()


def caption_preview_text(
    lesson: dict,
    beat: dict | None,
    captions_lang: str,
    *,
    stage: int | None,
    frame_size: tuple[int, int],
) -> str:
    """First caption page for this tile. Empty speech returns an empty string."""
    if not isinstance(beat, dict):
        return ""
    from langs import beat_text
    from mux import caption_pages, stage_scripts
    from slides import stage_count

    count = max(1, int(stage_count(beat) or 1))
    if stage:
        chunks = stage_scripts(beat, captions_lang, count)
        index = min(max(int(stage) - 1, 0), max(0, len(chunks) - 1))
        chunk = chunks[index] if chunks else ""
    else:
        chunk = beat_text(beat, captions_lang)
    pages = caption_pages(chunk, frame_size=frame_size)
    text = pages[0] if pages else ""
    return str(text or "").strip()


def overlay_caption_preview(
    image: Image.Image,
    text: str,
    *,
    frame_w: int,
    frame_h: int,
) -> Image.Image:
    """Stamp a caption-safe overlay and, when speech exists, a caption-bar preview.

    Returns a new RGB image. The caller still owns ``image``.
    """
    from mux import _caption_card, caption_safe_top

    src: Image.Image | None = image.convert("RGB")
    fitted: Image.Image | None = src
    overlay = None
    base = None
    stamped = None
    try:
        assert src is not None
        if src.size != (int(frame_w), int(frame_h)):
            fitted = src.resize((int(frame_w), int(frame_h)), Image.Resampling.LANCZOS)
            _close_image(src)
            src = fitted
        assert src is not None
        size, lines = _active_caption_metrics()
        safe = caption_safe_top(int(frame_h), size=size, lines=lines)
        draw = ImageDraw.Draw(src)
        y = max(0, min(int(frame_h) - 1, int(safe)))
        draw.rectangle(
            [8, y, int(frame_w) - 9, int(frame_h) - 9],
            outline=CAPTION_SAFE_OVERLAY,
            width=3,
        )
        body = str(text or "").strip()
        if not body:
            stamped = src
            src = None
            return stamped
        with tempfile.TemporaryDirectory(prefix="vf-sheet-caption-") as tmp:
            bar_path = Path(tmp) / "bar.png"
            _caption_card(body, bar_path, int(frame_w), int(frame_h))
            with Image.open(bar_path) as opened_bar:
                overlay = opened_bar.convert("RGBA")
                overlay.load()
            assert src is not None
            if overlay.size != src.size:
                resized = overlay.resize(src.size)
                _close_image(overlay)
                overlay = resized
            base = src.convert("RGBA")
            base.paste(overlay, (0, 0), overlay)
            stamped = base.convert("RGB")
            stamped.load()
        return stamped
    finally:
        _close_image(overlay)
        _close_image(base)
        if src is not None and src is not stamped:
            _close_image(src)
        if fitted is not None and fitted is not src and fitted is not stamped:
            _close_image(fitted)


def compose_sheet(
    title: str,
    tiles: list[dict],
    cols: int = COLS_DEFAULT,
    *,
    tile_w: int = TILE_W,
    frame_w: int = 1920,
    frame_h: int = 1080,
) -> tuple[Image.Image, list[dict]]:
    """Draw a labelled grid. Returns the sheet and tile boxes for the manifest."""
    cols = max(1, int(cols))
    tile_w = max(1, int(tile_w))
    sample_h = max(1, round(int(frame_h) * tile_w / max(1, int(frame_w))))
    rows = max(1, (len(tiles) + cols - 1) // cols) if tiles else 1
    width = PAD * 2 + cols * tile_w + (cols - 1) * GAP
    height = HEAD_H + PAD + rows * (sample_h + LABEL_H + GAP)
    sheet = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(sheet)
    draw.text((PAD, 18), title, font=_font(26), fill=INK)
    boxes = []
    for i, tile in enumerate(tiles):
        row, col = divmod(i, cols)
        x = PAD + col * (tile_w + GAP)
        y = HEAD_H + row * (sample_h + LABEL_H + GAP)
        image = tile["image"]
        thumb = _fit_tile(image, tile_w)
        fitted = thumb
        if thumb.height != sample_h:
            canvas = Image.new("RGB", (tile_w, sample_h), BG)
            canvas.paste(thumb, (0, max(0, (sample_h - thumb.height) // 2)))
            _close_image(thumb)
            fitted = canvas
        sheet.paste(fitted, (x, y))
        _close_image(fitted)
        flagged = bool(tile.get("landscape_fit"))
        if flagged:
            draw.rectangle([x, y, x + tile_w - 1, y + sample_h - 1], outline=FIT_BORDER, width=6)
            badge = "FIT"
            font = _font(16)
            bw = draw.textbbox((0, 0), badge, font=font)
            badge_w = (bw[2] - bw[0]) + 12
            badge_h = (bw[3] - bw[1]) + 8
            draw.rectangle([x + tile_w - badge_w - 8, y + 8, x + tile_w - 8, y + 8 + badge_h], fill=FIT_BORDER)
            draw.text((x + tile_w - badge_w - 2, y + 10), badge, font=font, fill=(255, 255, 255))
        elif tile.get("placeholder"):
            draw.rectangle([x, y, x + tile_w - 1, y + sample_h - 1], outline=(160, 168, 180), width=2)
        label = tile.get("label") or _label_for(tile)
        draw.text((x, y + sample_h + 8), label, font=_font(16), fill=INK if not flagged else FIT_BORDER)
        boxes.append({
            "label": label,
            "box": [x, y, x + tile_w, y + sample_h],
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
    """Reuse slide PNGs when they are present.

    With ``render``, reuse only when the lesson stamp matches and every
    expected base and staged PNG is on disk. Without ``render``, leave files
    on disk unchanged.
    """
    warnings: list[str] = []
    if not render:
        return warnings
    expected_stamp = lesson_stamp(lesson, theme, code, second, stage_cards)
    durations = [float(beat.get("seconds") or 20) for beat in lesson.get("beats") or []]
    if stamp_cache_reusable(
        slide_dir, expected_stamp, lesson, stage_cards=stage_cards, durations=durations,
    ):
        return warnings
    slide_dir.mkdir(parents=True, exist_ok=True)
    with capture_landscape_fit_warnings() as fit_warnings:
        render_lesson_slides(lesson, slide_dir, label_lang=code, theme=theme, second_lang=second)
        if stage_cards:
            write_stage_slides(
                lesson, slide_dir, code, durations, theme=theme, force=True, second_lang=second,
                slide_style=lesson.get("slide_style"),
            )
        warnings.extend(fit_warnings)
    write_stamp(slide_dir, expected_stamp)
    write_fit_warnings(slide_dir, expected_stamp, warnings)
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


def lesson_format_token(lesson: dict | None) -> str:
    if not isinstance(lesson, dict):
        return "16:9"
    fmt = str(lesson.get("format") or "").strip()
    return fmt or "16:9"


def series_index_entry(
    lesson: dict,
    manifest: dict,
    *,
    yaml_path: Path | None,
    out_dir: Path,
) -> dict[str, Any]:
    warnings = manifest.get("landscape_fit_warnings") or []
    warning_messages = []
    for row in warnings:
        if isinstance(row, dict):
            warning_messages.append(str(row.get("message") or row))
        else:
            warning_messages.append(str(row))
    sheets = []
    dest = Path(out_dir) / SHEET_DIR_NAME
    for item in manifest.get("sheets") or []:
        if isinstance(item, dict) and item.get("file"):
            sheets.append(str(dest / str(item["file"])))
        elif item:
            sheets.append(str(item))
    langs = list((manifest.get("cells") or {}).keys())
    return {
        "lesson_id": str(manifest.get("lesson_id") or lesson.get("id") or ""),
        "source": str(yaml_path) if yaml_path else manifest.get("source"),
        "format": lesson_format_token(lesson),
        "sheets": sheets,
        "langs": langs,
        "beat_count": len(lesson.get("beats") or []),
        "fit_warnings": warning_messages,
        "fit_warning_count": len(warning_messages),
        "output_dir": str(out_dir),
    }


def write_series_index(out_root: Path, entries: list[dict[str, Any]]) -> Path:
    """Write a series-level index.json summarizing processed lessons."""
    root = Path(out_root)
    root.mkdir(parents=True, exist_ok=True)
    payload = {
        "kind": "contact-sheet-index",
        "output_root": str(root),
        "lesson_count": len(entries),
        "lessons": entries,
    }
    path = root / INDEX_NAME
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"contact-sheet: {path}")
    return path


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
    cols: int | None = None,
    extra_warnings: list[str] | None = None,
    out_root: Path | None = None,
    captions: bool = False,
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
    layout = sheet_layout_for_lesson(lesson, cols)
    frame_size = (layout.frame_w, layout.frame_h)
    beats_by_id = {
        str(beat.get("id") or ""): beat
        for beat in (lesson.get("beats") or [])
        if isinstance(beat, dict)
    }
    manifest: dict[str, Any] = {
        "lesson_id": lesson_id,
        "source": str(yaml_path) if yaml_path else None,
        "output_dir": str(out_dir),
        "format": lesson_format_token(lesson),
        "render": bool(render),
        "measure_fit": bool(measure_fit),
        "captions": bool(captions),
        "cols": layout.cols,
        "tile_w": layout.tile_w,
        "cells": {},
        "landscape_fit_warnings": [],
        "sheets": [],
    }
    parsed_all: list[dict] = []
    written: list[Path] = []
    if captions:
        from mux import caption_lines_for

        with caption_lines_for(lesson):
            return _write_lesson_sheet_cells(
                lesson, out_dir, dest, theme, cells, layout, frame_size,
                beats_by_id, manifest, parsed_all, written,
                raw_warnings=raw_warnings, render=render, measure_fit=measure_fit,
                stage_cards=stage_cards, captions=captions, lesson_id=lesson_id,
            )
    return _write_lesson_sheet_cells(
        lesson, out_dir, dest, theme, cells, layout, frame_size,
        beats_by_id, manifest, parsed_all, written,
        raw_warnings=raw_warnings, render=render, measure_fit=measure_fit,
        stage_cards=stage_cards, captions=captions, lesson_id=lesson_id,
    )


def _write_lesson_sheet_cells(
    lesson: dict,
    out_dir: Path,
    dest: Path,
    theme: dict,
    cells: dict[str, tuple[str, str, str]],
    layout: SheetLayout,
    frame_size: tuple[int, int],
    beats_by_id: dict[str, dict],
    manifest: dict[str, Any],
    parsed_all: list[dict],
    written: list[Path],
    *,
    raw_warnings: list[str],
    render: bool,
    measure_fit: bool,
    stage_cards: bool,
    captions: bool,
    lesson_id: str,
) -> dict:
    for name, (voice, caption_lang, slides) in cells.items():
        code, second = bilingual_pair(voice, caption_lang, slides)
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
        lang_names = _cache_lang_names(code, voice, folder)
        tiles_meta = []
        drawn: list[dict] = []
        sheet: Image.Image | None = None
        sheet_name = f"{name.replace('+', '-')}.png"
        sheet_path = dest / sheet_name
        try:
            for spec in planned_tiles(lesson, slide_dir):
                path = spec.get("path")
                placeholder = False
                source = None
                image: Image.Image
                if path is not None and Path(path).is_file():
                    image = _open_rgb(Path(path))
                    source = str(Path(path))
                elif spec["animated"]:
                    image, placeholder, source = animated_tile_image(
                        out_dir,
                        lesson,
                        spec,
                        cell_name=name,
                        lang_names=lang_names,
                        frame_size=frame_size,
                    )
                else:
                    image = placeholder_tile(f"{spec['beat']}  missing slide", size=frame_size)
                    placeholder = True
                caption_text = ""
                if captions:
                    caption_text = caption_preview_text(
                        lesson,
                        beats_by_id.get(str(spec["beat"])),
                        caption_lang,
                        stage=spec.get("stage"),
                        frame_size=frame_size,
                    )
                    stamped = overlay_caption_preview(
                        image,
                        caption_text,
                        frame_w=layout.frame_w,
                        frame_h=layout.frame_h,
                    )
                    _close_image(image)
                    image = stamped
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
                    "caption": caption_text,
                })
            title = f"{lesson_id}   {name}   {folder}"
            if captions:
                title = f"{title}   captions"
            sheet, boxes = compose_sheet(
                title,
                drawn,
                cols=layout.cols,
                tile_w=layout.tile_w,
                frame_w=layout.frame_w,
                frame_h=layout.frame_h,
            )
            for meta, box in zip(tiles_meta, boxes):
                meta["box"] = box["box"]
            sheet.save(sheet_path, "PNG")
        finally:
            _close_image(sheet)
            for tile in drawn:
                _close_image(tile.get("image"))
        written.append(sheet_path)
        for row in parsed:
            if row not in parsed_all:
                parsed_all.append(row)
        manifest["cells"][name] = {
            "voice": voice,
            "caption_lang": caption_lang,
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
        help="Paint missing or stale slide stills (slides only). Does not synthesize speech or mux video.",
    )
    parser.add_argument(
        "--measure-fit",
        action="store_true",
        help="Measure slide text fit in memory and badge tiles under the readable floor.",
    )
    parser.add_argument(
        "--no-stage-cards",
        action="store_true",
        help="When painting, hold the finished slide; do not write staged stills.",
    )
    parser.add_argument(
        "--cols",
        type=int,
        default=None,
        help="Grid columns on each sheet. Default: 4 for 16:9, 6 for 9:16 / portrait.",
    )
    parser.add_argument(
        "--captions",
        "--with-captions",
        dest="captions",
        action="store_true",
        help="Stamp caption-bar previews and a caption-safe overlay on each tile. No TTS or mux.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = resolve_out_root(args.out)
    print("output root:", root)
    jobs = resolve_inputs(args.paths)
    series_run = any(is_series_directory(path) for path in args.paths)
    wanted = parse_wanted(args.cells)
    failures = []
    index_entries: list[dict[str, Any]] = []
    for job in jobs:
        try:
            lesson, out_dir, yaml_path = _job_lesson_and_out(job, root)
            manifest = write_lesson_sheets(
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
                captions=args.captions,
                out_root=root,
            )
            if series_run:
                index_entries.append(series_index_entry(
                    lesson, manifest, yaml_path=yaml_path, out_dir=out_dir,
                ))
        except Exception as exc:  # noqa: BLE001
            label = job.get("yaml") or job.get("out_dir") or job
            print(f"FAILED {label}: {exc}", flush=True)
            failures.append(str(label))
    if series_run:
        write_series_index(root, index_entries)
    if failures:
        raise SystemExit(f"{len(failures)} contact sheet job(s) failed: {', '.join(failures)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
