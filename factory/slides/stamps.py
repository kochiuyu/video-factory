"""Slide cache stamps and layout flags."""

from __future__ import annotations

import os

from pathlib import Path
from cache import digest_obj

LAYOUT_VERSION = "2026-11-04-reveal-steps-type-v1"

# Colour and decoration keys that change painted pixels. They join a lesson
# or beat stamp only when the theme differs from the resolved cuhk-navy defaults.
_THEME_COLOURS = ("bg", "ink", "muted", "white", "navy", "gold", "emerald", "wash", "wash2")
_THEME_DECOR = ("blobs", "corner")


def _slide_style_token(value) -> str:
    return str(value or "").strip().lower()


def _rgb(value) -> tuple[int, int, int] | None:
    if isinstance(value, (tuple, list)) and len(value) >= 3:
        try:
            return (int(value[0]), int(value[1]), int(value[2]))
        except (TypeError, ValueError):
            return None
    if isinstance(value, str) and value.strip():
        from theme import hex_rgb

        try:
            return hex_rgb(value)
        except ValueError:
            return None
    return None


def _decor_flag(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _theme_pixel_overrides(theme) -> dict:
    """Non-default colour and decoration values.

    A missing theme, a theme id string, and the default cuhk-navy palette all
    return an empty dict so the historical lesson and beat digests stay
    byte-identical.
    """
    if not isinstance(theme, dict):
        return {}
    from theme import DEFAULTS

    overrides: dict = {}
    for key in _THEME_COLOURS:
        if key not in theme or theme[key] in (None, ""):
            continue
        current = _rgb(theme[key])
        baseline = _rgb(DEFAULTS[key])
        if current is not None and baseline is not None and current != baseline:
            overrides[key] = [current[0], current[1], current[2]]
    for key in _THEME_DECOR:
        if key not in theme or theme[key] is None:
            continue
        default = bool(DEFAULTS[key])
        flag = _decor_flag(theme[key])
        if flag != default:
            overrides[key] = flag
    return overrides


def lesson_stamp(lesson, theme, code, second, stage_cards) -> str:
    theme_id = (theme or {}).get("id") if isinstance(theme, dict) else theme
    payload = {
        "v": LAYOUT_VERSION,
        "id": lesson.get("id"),
        "code": code,
        "second": second,
        "stage": bool(stage_cards),
        "theme": theme_id,
        "flags": layout_flags(theme),
        "beats": digest_obj(lesson.get("beats") or []),
    }
    # Keep the default cuhk-navy digest byte-identical. Only colours and
    # decorations that differ from that theme join the payload.
    pixels = _theme_pixel_overrides(theme)
    if pixels:
        payload["pixels"] = pixels
    # Keep every existing 16:9 stamp byte-identical. Only a portrait lesson
    # adds format, so a 9:16 rebuild cannot reuse a landscape cache.
    fmt = str(lesson.get("format") or "").strip()
    if fmt and fmt not in {"16:9", "landscape"}:
        payload["format"] = fmt
    style = _slide_style_token(lesson.get("slide_style"))
    if style:
        payload["slide_style"] = style
    # Lesson-level source is not part of the beat digest. Only a lesson that
    # sets one changes the stamp, so existing caches stay valid.
    source_keys = ("source", "source_en", "source_zh", "source_zh_cn", "source_zh_hk")
    source_payload = {
        key: str(lesson.get(key)).strip()
        for key in source_keys
        if str(lesson.get(key) or "").strip()
    }
    if source_payload:
        payload["source"] = source_payload
    return digest_obj(payload)


def read_stamp(folder: Path) -> str:
    """Return the cached slide stamp, or "" when `.stamp` is missing."""
    mark = Path(folder) / ".stamp"
    if not mark.is_file():
        return ""
    return mark.read_text(encoding="utf-8").strip()


def stamp_matches(folder: Path, stamp: str) -> bool:
    mark = folder / ".stamp"
    return mark.is_file() and mark.read_text(encoding="utf-8").strip() == stamp


def write_stamp(folder: Path, stamp: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".stamp").write_text(stamp + "\n", encoding="utf-8")


def beat_stamp(beat: dict, code: str, second, theme, stage, format=None, slide_style=None) -> str:
    payload = {"v": LAYOUT_VERSION, "beat": beat, "code": code, "second": second, "stage": stage, "flags": layout_flags(theme)}
    fmt = str(format or "").strip()
    if fmt and fmt not in {"16:9", "landscape"}:
        payload["format"] = fmt
    # Keep the default cuhk-navy digest byte-identical. Only colours and
    # decorations that differ from that theme join the payload.
    pixels = _theme_pixel_overrides(theme)
    if pixels:
        payload["pixels"] = pixels
    # An empty slide_style stays out, matching lesson_stamp. A set style
    # invalidates staged PNGs painted for another layout.
    style = _slide_style_token(slide_style)
    if style:
        payload["slide_style"] = style
    return digest_obj(payload)


def layout_flags(theme=None) -> dict:
    """Env / theme switches that change pixels, so slide caches never mix them."""
    from slides.typography import typography_level

    t = theme if isinstance(theme, dict) else {}
    flags = {
        "legacy_reveal": os.environ.get("VF_LEGACY_REVEAL", "").strip().lower() in {"1", "true", "yes", "on"},
        "typography": typography_level(theme),
        "title_font": str(t.get("title_font") or ""),
        "body_font": str(t.get("body_font") or ""),
    }
    if t.get("focus_layout"):
        flags["focus_layout"] = True
    return flags
