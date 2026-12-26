#!/usr/bin/env python3
"""Opt-in labelled contact sheets for visual QA.

Compose grids from existing slide PNGs. With render, paint missing stills
and repaint when the lesson stamp is stale. Without render, read the PNGs
already on disk. Never call TTS or mux video. Animated beats use a still
when one exists, otherwise a keyframe from a cached MP4 already on disk,
otherwise a placeholder tile. Keyframe extraction never starts Manim or TTS.
``--captions`` / ``--with-captions`` stamps caption-bar previews and a
caption-safe overlay on each tile so QA sheets show how captions sit on slides.
Portrait 9:16 lessons (or ``--format 9:16``) use tall tiles and extra columns.
Painted-layout fit, overflow, collision, and caption warnings badge the matching
tiles. ``--summary-json`` writes a machine-readable sidecar. Multiple YAML
paths, a series folder, or ``--out-dir`` write one sheet per lesson.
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

from cache import (
    file_fingerprint,
    folder_stamp_ok,
    png_readable,
    sha256_obj,
    write_folder_stamp,
)
from catalog import existing_out_dir, lesson_path, out_dir as lesson_out_dir, out_root as resolve_out_root
from langs import bilingual_pair, label_code, parse_wanted, selected_cells
from paths import latin_regular
from slides import (
    LAYOUT_VERSION,
    cached_or_measure_fit_warnings,
    capture_landscape_fit_warnings,
    frame_spec_for_lesson,
    use_theme_fonts,
    lesson_stamp,
    render_lesson_slides,
    stage_count,
    stamp_cache_reusable,
    write_fit_warnings,
    write_stamp,
    write_stage_slides,
)
from theme import load_theme
from validate import load_lesson, painted_fit_failures


SHEET_DIR_NAME = "contact-sheets"
MANIFEST_NAME = "manifest.json"
INDEX_NAME = "index.json"
SUMMARY_NAME = "summary.json"
BATCH_SUMMARY_NAME = "contact-sheet-summary.json"
TILE_W = 384
PORTRAIT_TILE_W = 216
LABEL_H = 36
PORTRAIT_LABEL_H = 32
GAP = 12
PAD = 16
HEAD_H = 64
PORTRAIT_HEAD_H = 56
COLS_DEFAULT = 4
PORTRAIT_COLS_DEFAULT = 6
MIN_MP4_BYTES = 256
BG = (247, 244, 238)
INK = (11, 31, 58)
MUTED = (70, 80, 96)
FIT_BORDER = (196, 72, 32)
OVERFLOW_BORDER = FIT_BORDER
COLLISION_BORDER = (160, 32, 32)
SHRINK_BORDER = (196, 140, 32)
CLEAN_BORDER = (46, 125, 82)
PLACEHOLDER_BG = (226, 230, 236)
PLACEHOLDER_INK = (70, 80, 96)
CAPTION_SAFE_OVERLAY = (196, 72, 32)
PORTRAIT_FORMATS = frozenset({"9:16", "portrait"})
LANDSCAPE_FORMATS = frozenset({"16:9", "landscape"})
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
COLLISION_RE = re.compile(
    r"(?:landscape|portrait) collision:\s*beat=(?P<beat>\S+)\s+lang=(?P<lang>\S+)\s+"
    r"role=(?P<role>\S+)\s+reason=(?P<reason>\S+)",
    re.IGNORECASE,
)
CAPTION_RE = re.compile(
    r"(?:landscape|portrait) caption:\s*beat=(?P<beat>\S+)\s+lang=(?P<lang>\S+)\s+"
    r"role=(?P<role>\S+)",
    re.IGNORECASE,
)
FIT_WARNING_PREFIXES = (
    "landscape fit:",
    "portrait fit:",
    "landscape overflow:",
    "portrait overflow:",
    "landscape caption:",
    "portrait caption:",
    "landscape collision:",
    "portrait collision:",
)
HIDDEN_LESSON_DIRS = {"_inbox", "_attic", "_drafts"}
BADGE_PRIORITY = ("COLLISION", "OVERFLOW", "SHRINK", "CAPTION")


@dataclass(frozen=True)
class SheetLayout:
    """Tile geometry and typography for one lesson contact sheet."""

    tile_w: int
    cols: int
    frame_w: int
    frame_h: int
    sample_h: int
    portrait: bool
    label_h: int = LABEL_H
    head_h: int = HEAD_H
    title_size: int = 26
    label_size: int = 16
    badge_size: int = 16
    format_token: str = "16:9"


_CS_FONT_LOCK = None
_CS_FONT_PATH_CACHE: dict[tuple[tuple[tuple[str, str], ...], str, str], str] = {}
_CS_FONT_OBJ_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def _cs_font_lock():
    global _CS_FONT_LOCK
    if _CS_FONT_LOCK is None:
        import threading

        _CS_FONT_LOCK = threading.Lock()
    return _CS_FONT_LOCK


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    from paths import active_font_overrides

    overrides = tuple(sorted(active_font_overrides().items()))
    env_key = os.environ.get("VF_FONT_LATIN", "")
    fonts_dir = os.environ.get("VF_FONTSDIR", "")
    path_key = (overrides, env_key, fonts_dir)
    lock = _cs_font_lock()
    with lock:
        path = _CS_FONT_PATH_CACHE.get(path_key)
    if path is None:
        path = latin_regular() or ""
        with lock:
            if len(_CS_FONT_PATH_CACHE) >= 32:
                _CS_FONT_PATH_CACHE.clear()
            _CS_FONT_PATH_CACHE[path_key] = path
    if not path:
        return ImageFont.load_default()
    obj_key = (path, int(size))
    with lock:
        cached = _CS_FONT_OBJ_CACHE.get(obj_key)
        if cached is not None:
            return cached
    loaded = ImageFont.truetype(path, size)
    with lock:
        if len(_CS_FONT_OBJ_CACHE) >= 64:
            _CS_FONT_OBJ_CACHE.clear()
        _CS_FONT_OBJ_CACHE[obj_key] = loaded
    return loaded


def _is_fit_warning(text: str) -> bool:
    value = str(text or "")
    return value.startswith(FIT_WARNING_PREFIXES) or bool(painted_fit_failures([value]))


def _warning_kind(text: str) -> str:
    lowered = str(text or "").lower()
    if "collision:" in lowered:
        return "collision"
    if "overflow:" in lowered:
        return "overflow"
    if "caption:" in lowered:
        return "caption"
    return "fit"


def parse_landscape_fit_warning(message: str) -> dict | None:
    """Parse a landscape or portrait fit, overflow, collision, or caption warning.

    Unknown text returns None.
    """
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
            "kind": "fit",
        }
    match = OVERFLOW_RE.search(text)
    if match:
        return {
            "message": text.strip(),
            "beat": match.group("beat"),
            "lang": match.group("lang"),
            "role": match.group("role"),
            "size": int(match.group("size")),
            "reason": match.group("reason"),
            "kind": "overflow",
        }
    match = COLLISION_RE.search(text)
    if match:
        return {
            "message": text.strip(),
            "beat": match.group("beat"),
            "lang": match.group("lang"),
            "role": match.group("role"),
            "reason": match.group("reason"),
            "kind": "collision",
        }
    match = CAPTION_RE.search(text)
    if match:
        return {
            "message": text.strip(),
            "beat": match.group("beat"),
            "lang": match.group("lang"),
            "role": match.group("role"),
            "kind": "caption",
        }
    if _is_fit_warning(text):
        beat_match = re.search(r"\bbeat=(\S+)", text)
        lang_match = re.search(r"\blang=(\S+)", text)
        role_match = re.search(r"\brole=(\S+)", text)
        return {
            "message": text.strip(),
            "beat": beat_match.group(1) if beat_match else "?",
            "lang": lang_match.group(1) if lang_match else "?",
            "role": role_match.group(1) if role_match else "layout",
            "kind": _warning_kind(text),
        }
    return None


def badge_for_warnings(hits: list[dict] | None) -> str | None:
    """Compact tile badge for painted-layout warnings. None means the tile is clean."""
    kinds = {str(row.get("kind") or _warning_kind(str(row.get("message") or ""))) for row in (hits or []) if isinstance(row, dict)}
    if "collision" in kinds or "caption" in kinds:
        return "COLLISION" if "collision" in kinds else "CAPTION"
    if "overflow" in kinds:
        return "OVERFLOW"
    if "fit" in kinds:
        return "SHRINK"
    if hits:
        return "SHRINK"
    return None


def badge_style(badge: str | None) -> tuple[tuple[int, int, int], str]:
    token = str(badge or "")
    if token == "COLLISION":
        return COLLISION_BORDER, "COLLISION"
    if token == "OVERFLOW":
        return OVERFLOW_BORDER, "OVERFLOW"
    if token == "CAPTION":
        return COLLISION_BORDER, "CAPTION"
    if token == "SHRINK":
        return SHRINK_BORDER, "SHRINK"
    return CLEAN_BORDER, ""


def _index_report_warnings(out_root: Path) -> list[dict[str, list[str]]]:
    """Load report files newest-first, mapping lesson_id/source keys to fit warnings."""
    reports = Path(out_root) / "reports"
    if not reports.is_dir():
        return []
    indexed: list[dict[str, list[str]]] = []
    files = sorted(reports.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            continue
        by_key: dict[str, list[str]] = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            warns = [str(w) for w in (item.get("warnings") or []) if _is_fit_warning(str(w))]
            item_id = str(item.get("lesson_id") or "")
            source = str(item.get("source") or "")
            keys = {k for k in (item_id, source, Path(source).stem if source else "") if k}
            for key in keys:
                bucket = by_key.setdefault(key, [])
                for text in warns:
                    if text not in bucket:
                        bucket.append(text)
        if by_key:
            indexed.append(by_key)
    return indexed


def collect_report_warnings(
    out_root: Path,
    lesson_id: str,
    source_name: str | None = None,
    *,
    report_index: list[dict[str, list[str]]] | None = None,
) -> list[str]:
    """Read landscape and portrait fit warnings from the newest matching build report."""
    indexed = _index_report_warnings(out_root) if report_index is None else report_index
    keys = (lesson_id, source_name or "", lesson_id)
    for by_key in indexed:
        found: list[str] = []
        matched = False
        for key in dict.fromkeys(k for k in keys if k):
            if key in by_key:
                matched = True
                for text in by_key[key]:
                    if text not in found:
                        found.append(text)
        if matched:
            return found
    return []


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


def _fit_tile(image: Image.Image, width: int = TILE_W, height: int | None = None) -> Image.Image:
    """Scale a still into the tile. Contain-fit when a target height is given so frames are never squashed."""
    src_w = max(1, int(image.width))
    src_h = max(1, int(image.height))
    if height is None:
        fitted_h = max(1, round(src_h * width / src_w))
        return image.resize((max(1, int(width)), fitted_h), Image.Resampling.LANCZOS)
    scale = min(max(1, int(width)) / src_w, max(1, int(height)) / src_h)
    fitted_w = max(1, round(src_w * scale))
    fitted_h = max(1, round(src_h * scale))
    return image.resize((fitted_w, fitted_h), Image.Resampling.LANCZOS)


def normalize_format_token(value: str | None) -> str | None:
    token = str(value or "").strip()
    if not token:
        return None
    lowered = token.lower()
    if token in PORTRAIT_FORMATS or lowered == "portrait":
        return "9:16"
    if token in LANDSCAPE_FORMATS or lowered == "landscape":
        return "16:9"
    return token


def apply_format_override(lesson: dict, format_override: str | None) -> dict:
    token = normalize_format_token(format_override)
    if not token or not isinstance(lesson, dict):
        return lesson
    updated = dict(lesson)
    updated["format"] = token
    return updated


def sample_slide_size(out_dir: Path | None) -> tuple[int, int] | None:
    """Read the first slide PNG size so a 9:16 still can drive portrait layout."""
    if out_dir is None:
        return None
    slides = Path(out_dir) / "slides"
    if not slides.is_dir():
        return None
    for path in sorted(slides.rglob("*.png")):
        try:
            with Image.open(path) as image:
                return int(image.width), int(image.height)
        except Exception:
            continue
    return None


def sheet_layout_for_lesson(
    lesson: dict | None,
    cols: int | None = None,
    *,
    format_override: str | None = None,
    sample_size: tuple[int, int] | None = None,
) -> SheetLayout:
    """Landscape stays 384px / 4 columns. Portrait uses narrower tiles and more columns."""
    payload = dict(lesson) if isinstance(lesson, dict) else {}
    override = normalize_format_token(format_override)
    if override:
        payload["format"] = override
    spec = frame_spec_for_lesson(payload)
    portrait = int(spec.height) > int(spec.width)
    frame_w, frame_h = int(spec.width), int(spec.height)
    if (
        not portrait
        and not override
        and sample_size is not None
        and int(sample_size[1]) > int(sample_size[0])
    ):
        portrait = True
        frame_w, frame_h = int(sample_size[0]), int(sample_size[1])
    tile_w = PORTRAIT_TILE_W if portrait else TILE_W
    default_cols = PORTRAIT_COLS_DEFAULT if portrait else COLS_DEFAULT
    use_cols = default_cols if cols is None else max(1, int(cols))
    sample_h = max(1, round(frame_h * tile_w / max(1, frame_w)))
    token = "9:16" if portrait else (normalize_format_token(payload.get("format")) or "16:9")
    if portrait:
        token = "9:16"
    return SheetLayout(
        tile_w=tile_w,
        cols=use_cols,
        frame_w=frame_w,
        frame_h=frame_h,
        sample_h=sample_h,
        portrait=portrait,
        label_h=PORTRAIT_LABEL_H if portrait else LABEL_H,
        head_h=PORTRAIT_HEAD_H if portrait else HEAD_H,
        title_size=22 if portrait else 26,
        label_size=14 if portrait else 16,
        badge_size=13 if portrait else 16,
        format_token=token,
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
        inset = max(4, round(int(frame_w) * 8 / 1920))
        stroke = max(2, round(min(int(frame_w), int(frame_h)) * 3 / 1080))
        draw.rectangle(
            [inset, y, int(frame_w) - inset - 1, int(frame_h) - inset - 1],
            outline=CAPTION_SAFE_OVERLAY,
            width=stroke,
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
    layout: SheetLayout | None = None,
    badges: bool = True,
) -> tuple[Image.Image, list[dict]]:
    """Draw a labelled grid. Returns the sheet and tile boxes for the manifest."""
    if layout is not None:
        cols = layout.cols
        tile_w = layout.tile_w
        frame_w = layout.frame_w
        frame_h = layout.frame_h
        sample_h = layout.sample_h
        label_h = layout.label_h
        head_h = layout.head_h
        title_size = layout.title_size
        label_size = layout.label_size
        badge_size = layout.badge_size
    else:
        cols = max(1, int(cols))
        tile_w = max(1, int(tile_w))
        sample_h = max(1, round(int(frame_h) * tile_w / max(1, int(frame_w))))
        portrait = int(frame_h) > int(frame_w)
        label_h = PORTRAIT_LABEL_H if portrait else LABEL_H
        head_h = PORTRAIT_HEAD_H if portrait else HEAD_H
        title_size = 22 if portrait else 26
        label_size = 14 if portrait else 16
        badge_size = 13 if portrait else 16
    cols = max(1, int(cols))
    tile_w = max(1, int(tile_w))
    rows = max(1, (len(tiles) + cols - 1) // cols) if tiles else 1
    width = PAD * 2 + cols * tile_w + (cols - 1) * GAP
    height = head_h + PAD + rows * (sample_h + label_h + GAP)
    sheet = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(sheet)
    title_font = _font(title_size)
    label_font = _font(label_size)
    badge_font = _font(badge_size) if badges else None
    draw.text((PAD, 18), title, font=title_font, fill=INK)
    boxes = []
    for i, tile in enumerate(tiles):
        row, col = divmod(i, cols)
        x = PAD + col * (tile_w + GAP)
        y = head_h + row * (sample_h + label_h + GAP)
        image = tile["image"]
        thumb = _fit_tile(image, tile_w, sample_h)
        fitted = thumb
        if thumb.size != (tile_w, sample_h):
            canvas = Image.new("RGB", (tile_w, sample_h), BG)
            paste_x = max(0, (tile_w - thumb.width) // 2)
            paste_y = max(0, (sample_h - thumb.height) // 2)
            canvas.paste(thumb, (paste_x, paste_y))
            _close_image(thumb)
            fitted = canvas
        sheet.paste(fitted, (x, y))
        _close_image(fitted)
        hits = tile.get("landscape_fit") or []
        badge = badge_for_warnings(hits if isinstance(hits, list) else [])
        flagged = bool(badge)
        if badges and flagged:
            color, label_badge = badge_style(badge)
            draw.rectangle([x, y, x + tile_w - 1, y + sample_h - 1], outline=color, width=6)
            assert badge_font is not None
            bw = draw.textbbox((0, 0), label_badge, font=badge_font)
            badge_w = (bw[2] - bw[0]) + 12
            badge_h = (bw[3] - bw[1]) + 8
            badge_x = max(x + 4, x + tile_w - badge_w - 8)
            draw.rectangle([badge_x, y + 8, x + tile_w - 8, y + 8 + badge_h], fill=color)
            draw.text((badge_x + 6, y + 10), label_badge, font=badge_font, fill=(255, 255, 255))
        elif tile.get("placeholder"):
            draw.rectangle([x, y, x + tile_w - 1, y + sample_h - 1], outline=(160, 168, 180), width=2)
        elif badges:
            draw.rectangle([x, y, x + tile_w - 1, y + sample_h - 1], outline=CLEAN_BORDER, width=2)
        label = tile.get("label") or _label_for(tile)
        label_color = INK
        if flagged and badges:
            label_color = badge_style(badge)[0]
        draw.text((x, y + sample_h + 8), label, font=label_font, fill=label_color)
        boxes.append({
            "label": label,
            "box": [x, y, x + tile_w, y + sample_h],
            "badge": badge,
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


def _warning_messages(rows: list[Any]) -> list[str]:
    messages = []
    for row in rows or []:
        if isinstance(row, dict):
            messages.append(str(row.get("message") or row))
        else:
            messages.append(str(row))
    return messages


def lesson_summary_payload(manifest: dict, layout: SheetLayout | None = None) -> dict[str, Any]:
    """Machine-readable per-lesson QA summary for ``--summary-json``."""
    tiles = []
    flagged = 0
    for cell, info in (manifest.get("cells") or {}).items():
        if not isinstance(info, dict):
            continue
        for tile in info.get("tiles") or []:
            if not isinstance(tile, dict):
                continue
            hits = tile.get("landscape_fit") or []
            badge = badge_for_warnings(hits if isinstance(hits, list) else [])
            if badge:
                flagged += 1
            tiles.append({
                "cell": cell,
                "index": tile.get("index"),
                "beat": tile.get("beat"),
                "stage": tile.get("stage"),
                "label": tile.get("label"),
                "badge": badge,
                "warnings": _warning_messages(hits if isinstance(hits, list) else []),
            })
    warnings = manifest.get("landscape_fit_warnings") or []
    payload = {
        "kind": "contact-sheet-summary",
        "lesson_id": manifest.get("lesson_id"),
        "source": manifest.get("source"),
        "format": manifest.get("format"),
        "portrait": bool(layout.portrait) if layout is not None else str(manifest.get("format") or "") in PORTRAIT_FORMATS,
        "cols": manifest.get("cols"),
        "tile_w": manifest.get("tile_w"),
        "sample_h": layout.sample_h if layout is not None else None,
        "captions": bool(manifest.get("captions")),
        "sheets": list(manifest.get("sheets") or []),
        "warning_count": len(warnings),
        "flagged_tiles": flagged,
        "fit_warnings": _warning_messages(warnings if isinstance(warnings, list) else []),
        "tiles": tiles,
        "output_dir": manifest.get("output_dir"),
    }
    return payload


def write_summary_json(path: Path, payload: dict[str, Any]) -> Path:
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"contact-sheet: {dest}")
    return dest


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Path):
        return value.name
    return value


def _public_lesson(lesson: dict) -> dict[str, Any]:
    return {
        str(key): _jsonable(lesson[key])
        for key in lesson
        if not str(key).startswith("_")
    }


def _theme_stamp_record(theme: dict | None, theme_name: str | None) -> dict[str, Any]:
    record: dict[str, Any] = {"name": str(theme_name or (theme or {}).get("id") or "cuhk-navy")}
    if isinstance(theme, dict):
        record["theme"] = _jsonable({key: theme[key] for key in sorted(theme) if key != "file"})
    name = str(theme_name or record["name"] or "cuhk-navy")
    theme_path = Path(__file__).resolve().parents[1] / "themes" / f"{name}.yaml"
    if theme_path.is_file():
        record["file"] = file_fingerprint(theme_path)
    return record


def _caption_option_record() -> dict[str, str]:
    from mux import caption_lines_env_value

    return {
        "size": os.environ.get("VF_CAPTION_SIZE", ""),
        "align": os.environ.get("VF_CAPTION_ALIGN", ""),
        "lines": caption_lines_env_value(),
        "opacity": os.environ.get("VF_CAPTION_OPACITY", ""),
    }


def _fingerprint_named(folder: Path, name: str) -> list[dict[str, Any]]:
    root = Path(folder)
    if not root.is_dir():
        return []
    found: list[dict[str, Any]] = []
    for path in sorted(root.rglob(name), key=lambda item: item.as_posix().replace("\\", "/")):
        if not path.is_file():
            continue
        fingerprint = file_fingerprint(path)
        try:
            fingerprint["rel"] = path.relative_to(root).as_posix()
        except ValueError:
            fingerprint["rel"] = path.name
        found.append(fingerprint)
    return found


def _fingerprint_tree(folder: Path, suffixes: tuple[str, ...]) -> list[dict[str, Any]]:
    root = Path(folder)
    if not root.is_dir():
        return []
    found: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().replace("\\", "/")):
        if not path.is_file() or path.suffix.lower() not in suffixes:
            continue
        fingerprint = file_fingerprint(path)
        try:
            fingerprint["rel"] = path.relative_to(root).as_posix()
        except ValueError:
            fingerprint["rel"] = path.name
        found.append(fingerprint)
    return found


def _fingerprint_slides_dir(folder: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    root = Path(folder)
    if not root.is_dir():
        return [], []
    slides: list[dict[str, Any]] = []
    fit_warnings: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*"), key=lambda item: item.as_posix().replace("\\", "/")):
        if not path.is_file():
            continue
        is_png = path.suffix.lower() == ".png"
        is_warn = path.name == ".fit-warnings.json"
        if not is_png and not is_warn:
            continue
        fingerprint = file_fingerprint(path)
        try:
            fingerprint["rel"] = path.relative_to(root).as_posix()
        except ValueError:
            fingerprint["rel"] = path.name
        if is_png:
            slides.append(fingerprint)
        else:
            fit_warnings.append(fingerprint)
    return slides, fit_warnings


def contact_sheet_stamp(
    lesson: dict,
    out_dir: Path,
    *,
    yaml_path: Path | None = None,
    wanted_cells: list[str] | None = None,
    match_titles: bool = False,
    label_lang: str = "en",
    theme_name: str | None = None,
    theme: dict | None = None,
    render: bool = False,
    measure_fit: bool = False,
    stage_cards: bool = True,
    cols: int | None = None,
    extra_warnings: list[str] | None = None,
    captions: bool = False,
    format_override: str | None = None,
    summary_json: bool = False,
    badges: bool = True,
    layout: SheetLayout | None = None,
) -> str:
    """Deterministic SHA-256 stamp for one lesson contact-sheet run."""
    slides_fp, fit_warnings_fp = _fingerprint_slides_dir(Path(out_dir) / "slides")
    has_animated = isinstance(lesson, dict) and any(
        isinstance(beat, dict) and str(beat.get("visual") or "") == "animated"
        for beat in (lesson.get("beats") or [])
    )
    payload = {
        "kind": "contact-sheet",
        "layout_version": LAYOUT_VERSION,
        "lesson": _public_lesson(lesson if isinstance(lesson, dict) else {}),
        "yaml": file_fingerprint(Path(yaml_path)) if yaml_path is not None else {"missing": True},
        "theme": _theme_stamp_record(theme, theme_name),
        "format": lesson_format_token(lesson),
        "format_override": normalize_format_token(format_override),
        "captions": bool(captions),
        "fit_check": bool(measure_fit),
        "measure_fit": bool(measure_fit),
        "summary_json": bool(summary_json),
        "render": bool(render),
        "stage_cards": bool(stage_cards),
        "cols": cols,
        "badges": bool(badges),
        "match_titles": bool(match_titles),
        "label_lang": label_lang,
        "wanted_cells": list(wanted_cells or []),
        "caption_options": _caption_option_record() if captions else {},
        "warnings": list(extra_warnings or []),
        "layout": {
            "tile_w": layout.tile_w,
            "cols": layout.cols,
            "frame_w": layout.frame_w,
            "frame_h": layout.frame_h,
            "sample_h": layout.sample_h,
            "portrait": layout.portrait,
            "format_token": layout.format_token,
        } if layout is not None else None,
        "slides": slides_fp,
        "fit_warnings": fit_warnings_fp,
        "clips": _fingerprint_tree(Path(out_dir) / "clips", (".mp4",)) if has_animated else [],
        "anim": _fingerprint_tree(Path(out_dir) / "anim", (".mp4",)) if has_animated else [],
        "anim_portrait": _fingerprint_tree(Path(out_dir) / "9x16" / "anim", (".mp4",)) if has_animated else [],
        "video_clips": _video_clip_fingerprints(lesson, yaml_path),
    }
    return sha256_obj(payload)


def _video_clip_fingerprints(lesson: dict, yaml_path: Path | None) -> list[dict[str, Any]]:
    """Resolved source-clip fingerprints so poster tiles rebuild when bytes change."""
    from video_clip import video_clip_fingerprint

    found: list[dict[str, Any]] = []
    if not isinstance(lesson, dict):
        return found
    yaml = Path(yaml_path) if yaml_path is not None else None
    if yaml is None:
        raw = lesson.get("_yaml")
        yaml = Path(str(raw)) if raw else None
    for beat in lesson.get("beats") or []:
        if not isinstance(beat, dict) or str(beat.get("visual") or "") != "video_clip":
            continue
        found.append({
            "id": str(beat.get("id") or ""),
            "en": video_clip_fingerprint(beat, lesson, "en", yaml),
            "zh": video_clip_fingerprint(beat, lesson, "zh", yaml),
            "zh_hk": video_clip_fingerprint(beat, lesson, "zh_hk", yaml),
            "clip_start": beat.get("clip_start"),
            "clip_end": beat.get("clip_end"),
        })
    return found


def video_clip_tile_image(
    beat: dict,
    lesson: dict,
    *,
    code: str,
    second: str | None,
    theme: dict,
    frame_size: tuple[int, int],
    yaml_path: Path | None,
    lang: str,
    index: int,
    n: int,
    backdrop_path: Path | None,
) -> tuple[Image.Image, bool, str | None]:
    """Poster still for a video_clip beat. Missing clips stay labelled, never raise."""
    from video_clip import compose_video_clip_poster

    backdrop = None
    if backdrop_path is not None and Path(backdrop_path).is_file():
        try:
            backdrop = _open_rgb(Path(backdrop_path))
        except Exception:
            backdrop = None
    try:
        image, placeholder, source = compose_video_clip_poster(
            beat,
            lesson,
            code=code,
            second=second,
            theme=theme,
            frame=frame_size,
            yaml_path=yaml_path,
            lang=lang,
            index=index,
            n=n,
            backdrop=backdrop,
        )
        return image, placeholder, source
    except Exception:
        if backdrop is not None:
            return backdrop, True, str(backdrop_path) if backdrop_path else None
        image = placeholder_tile(f"{beat.get('id') or 'clip'}  video_clip", size=frame_size)
        return image, True, None


def _load_cached_sheet_manifest(dest: Path) -> dict[str, Any] | None:
    manifest_path = Path(dest) / MANIFEST_NAME
    if not manifest_path.is_file():
        return None
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    sheets = payload.get("sheets") or []
    if not isinstance(sheets, list) or not sheets:
        return None
    for item in sheets:
        name = item.get("file") if isinstance(item, dict) else item
        if not name or not png_readable(Path(dest) / str(name)):
            return None
    return payload


def _reuse_lesson_sheets(
    dest: Path,
    manifest: dict[str, Any],
    layout: SheetLayout,
    *,
    summary_json: bool,
) -> dict[str, Any]:
    written: list[str] = []
    for item in manifest.get("sheets") or []:
        name = item.get("file") if isinstance(item, dict) else item
        if not name:
            continue
        sheet_path = Path(dest) / str(name)
        written.append(str(sheet_path))
        print(f"contact-sheet: reuse {sheet_path}")
    manifest_path = Path(dest) / MANIFEST_NAME
    written.append(str(manifest_path))
    print(f"contact-sheet: reuse {manifest_path}")
    reused = dict(manifest)
    if summary_json:
        summary_path = write_summary_json(Path(dest) / SUMMARY_NAME, lesson_summary_payload(reused, layout))
        if str(summary_path) not in written:
            written.append(str(summary_path))
        reused["summary"] = str(summary_path)
    reused["written"] = written
    return reused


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
    theme: dict | None = None,
    report_index: list[dict[str, list[str]]] | None = None,
    render: bool = False,
    measure_fit: bool = False,
    stage_cards: bool = True,
    cols: int | None = None,
    extra_warnings: list[str] | None = None,
    out_root: Path | None = None,
    captions: bool = False,
    format_override: str | None = None,
    summary_json: bool = False,
    badges: bool = True,
    force: bool = False,
) -> dict:
    """Write one labelled grid per cell, plus a JSON manifest, into the lesson output folder."""
    lesson = apply_format_override(lesson, format_override)
    if yaml_path is not None and isinstance(lesson, dict) and not lesson.get("_yaml"):
        lesson = dict(lesson)
        lesson["_yaml"] = str(Path(yaml_path).resolve())
    out_dir = Path(out_dir)
    dest = out_dir / SHEET_DIR_NAME
    dest.mkdir(parents=True, exist_ok=True)
    theme = theme if theme is not None else load_theme(theme_name)
    with use_theme_fonts(theme) as theme_notes:
        for note in theme_notes:
            print("theme:", note)
        lesson_id = str(lesson.get("id") or (yaml_path.stem if yaml_path else out_dir.name))
        source_name = yaml_path.name if yaml_path else f"{lesson_id}.yaml"
        report_root = Path(out_root) if out_root is not None else out_dir.parent.parent
        raw_warnings = painted_fit_failures(list(extra_warnings or []))
        for warning in collect_report_warnings(report_root, lesson_id, source_name, report_index=report_index):
            if warning not in raw_warnings:
                raw_warnings.append(warning)
        cells = cells_for_sheets(lesson, wanted_cells, match_titles=match_titles, label_lang=label_lang)
        layout = sheet_layout_for_lesson(
            lesson, cols, format_override=format_override, sample_size=sample_slide_size(out_dir),
        )
        rendered_warnings: dict[str, list[str]] | None = None
        if render:
            rendered_warnings = {}
            for _name, (voice, caption_lang, slides) in cells.items():
                code, second = bilingual_pair(voice, caption_lang, slides)
                folder = slide_folder_name(code, second)
                if folder in rendered_warnings:
                    continue
                slide_dir = out_dir / "slides" / folder
                rendered_warnings[folder] = _ensure_slides(
                    lesson, slide_dir, code, second, theme, render=True, stage_cards=stage_cards,
                )
        stamp = contact_sheet_stamp(
            lesson,
            out_dir,
            yaml_path=yaml_path,
            wanted_cells=wanted_cells,
            match_titles=match_titles,
            label_lang=label_lang,
            theme_name=theme_name,
            theme=theme,
            render=render,
            measure_fit=measure_fit,
            stage_cards=stage_cards,
            cols=cols,
            extra_warnings=raw_warnings,
            captions=captions,
            format_override=format_override,
            summary_json=summary_json,
            badges=badges,
            layout=layout,
        )
        if not force and folder_stamp_ok(dest, stamp):
            cached = _load_cached_sheet_manifest(dest)
            if cached is not None:
                return _reuse_lesson_sheets(dest, cached, layout, summary_json=summary_json)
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
            "sample_h": layout.sample_h,
            "portrait": layout.portrait,
            "cells": {},
            "landscape_fit_warnings": [],
            "sheets": [],
        }
        parsed_all: list[dict] = []
        written: list[Path] = []
        cell_render = False if rendered_warnings is not None else render
        if captions:
            from mux import caption_lines_for

            with caption_lines_for(lesson):
                manifest = _write_lesson_sheet_cells(
                    lesson, out_dir, dest, theme, cells, layout, frame_size,
                    beats_by_id, manifest, parsed_all, written,
                    raw_warnings=raw_warnings, render=cell_render, measure_fit=measure_fit,
                    stage_cards=stage_cards, captions=captions, lesson_id=lesson_id,
                    badges=badges, yaml_path=yaml_path, rendered_warnings=rendered_warnings,
                )
        else:
            manifest = _write_lesson_sheet_cells(
                lesson, out_dir, dest, theme, cells, layout, frame_size,
                beats_by_id, manifest, parsed_all, written,
                raw_warnings=raw_warnings, render=cell_render, measure_fit=measure_fit,
                stage_cards=stage_cards, captions=captions, lesson_id=lesson_id,
                badges=badges, yaml_path=yaml_path, rendered_warnings=rendered_warnings,
            )
        if summary_json:
            summary_path = write_summary_json(dest / SUMMARY_NAME, lesson_summary_payload(manifest, layout))
            written_paths = [str(path) for path in (manifest.get("written") or [])]
            if str(summary_path) not in written_paths:
                written_paths.append(str(summary_path))
            manifest["written"] = written_paths
            manifest["summary"] = str(summary_path)
        write_folder_stamp(dest, stamp)
        return manifest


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
    badges: bool = True,
    yaml_path: Path | None = None,
    rendered_warnings: dict[str, list[str]] | None = None,
) -> dict:
    for name, (voice, caption_lang, slides) in cells.items():
        code, second = bilingual_pair(voice, caption_lang, slides)
        folder = slide_folder_name(code, second)
        slide_dir = out_dir / "slides" / folder
        cell_warnings = list(raw_warnings)
        if rendered_warnings is not None and folder in rendered_warnings:
            cell_warnings.extend(rendered_warnings[folder])
        else:
            cell_warnings.extend(_ensure_slides(
                lesson, slide_dir, code, second, theme, render=render, stage_cards=stage_cards,
            ))
        if measure_fit:
            for warning in _measure_fit(lesson, theme, code, second, stage_cards, slide_dir):
                if warning not in cell_warnings:
                    cell_warnings.append(warning)
        cell_warnings = painted_fit_failures(cell_warnings)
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
            beat_total = max(1, len(lesson.get("beats") or []))
            yaml_for_clips = yaml_path
            if yaml_for_clips is None and lesson.get("_yaml"):
                yaml_for_clips = Path(str(lesson.get("_yaml")))
            for spec in planned_tiles(lesson, slide_dir):
                path = spec.get("path")
                placeholder = False
                source = None
                image: Image.Image
                beat = beats_by_id.get(str(spec["beat"])) or {}
                if str(beat.get("visual") or "") == "video_clip":
                    image, placeholder, source = video_clip_tile_image(
                        beat,
                        lesson,
                        code=code,
                        second=second,
                        theme=theme,
                        frame_size=frame_size,
                        yaml_path=yaml_for_clips,
                        lang=caption_lang or code,
                        index=int(spec.get("index") or 1),
                        n=beat_total,
                        backdrop_path=Path(path) if path is not None else None,
                    )
                elif path is not None and Path(path).is_file():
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
                    "badge": badge_for_warnings(hits),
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
                layout=layout,
                badges=badges,
            )
            for meta, box in zip(tiles_meta, boxes):
                meta["box"] = box["box"]
                meta["badge"] = box.get("badge")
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
        "--out-dir",
        dest="out",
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
    parser.add_argument("--labels", choices=("en", "zh", "zh_hk"), default="en")
    parser.add_argument("--theme", default="cuhk-navy", help="Palette in themes/<name>.yaml.")
    parser.add_argument(
        "--render",
        action="store_true",
        help="Paint missing or stale slide stills (slides only). Does not synthesize speech or mux video.",
    )
    parser.add_argument(
        "--measure-fit",
        "--fit-check",
        dest="measure_fit",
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
    parser.add_argument(
        "--format",
        dest="format",
        choices=("16:9", "9:16", "landscape", "portrait"),
        default=None,
        help="Override lesson frame format for layout and painting. Default: lesson format or 16:9.",
    )
    parser.add_argument(
        "--summary-json",
        action="store_true",
        help="Write a machine-readable JSON summary sidecar next to each lesson and at the output root.",
    )
    parser.add_argument(
        "--no-badges",
        action="store_true",
        help="Skip warning and clean-tile borders. Manifest warnings are still recorded.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Rewrite contact sheets even when the content stamp matches.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = resolve_out_root(args.out)
    print("output root:", root)
    jobs = resolve_inputs(args.paths)
    series_run = any(is_series_directory(path) for path in args.paths)
    batch_run = series_run or len(jobs) > 1
    wanted = parse_wanted(args.cells)
    failures = []
    index_entries: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    write_summary = bool(args.summary_json)
    report_index = _index_report_warnings(root) if jobs else None
    shared_theme = load_theme(args.theme) if jobs else None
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
                theme=shared_theme,
                report_index=report_index,
                render=args.render,
                measure_fit=args.measure_fit,
                stage_cards=not args.no_stage_cards,
                cols=args.cols,
                captions=args.captions,
                out_root=root,
                format_override=args.format,
                summary_json=write_summary,
                badges=not args.no_badges,
                force=bool(args.force),
            )
            if batch_run or write_summary:
                index_entries.append(series_index_entry(
                    lesson, manifest, yaml_path=yaml_path, out_dir=out_dir,
                ))
            if write_summary:
                reused_summary: dict[str, Any] | None = None
                summary_file = manifest.get("summary")
                if summary_file:
                    try:
                        parsed_summary = json.loads(Path(summary_file).read_text(encoding="utf-8"))
                        if isinstance(parsed_summary, dict):
                            reused_summary = parsed_summary
                    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                        reused_summary = None
                if reused_summary is not None:
                    summaries.append(reused_summary)
                else:
                    layout = sheet_layout_for_lesson(
                        apply_format_override(lesson, args.format),
                        args.cols,
                        format_override=args.format,
                        sample_size=sample_slide_size(out_dir),
                    )
                    summaries.append(lesson_summary_payload(manifest, layout))
        except Exception as exc:  # noqa: BLE001
            label = job.get("yaml") or job.get("out_dir") or job
            print(f"FAILED {label}: {exc}", flush=True)
            failures.append(str(label))
    if batch_run:
        write_series_index(root, index_entries)
    if write_summary:
        write_summary_json(root / BATCH_SUMMARY_NAME, {
            "kind": "contact-sheet-batch-summary",
            "output_root": str(root),
            "lesson_count": len(summaries),
            "lessons": summaries,
        })
    if failures:
        raise SystemExit(f"{len(failures)} contact sheet job(s) failed: {', '.join(failures)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
