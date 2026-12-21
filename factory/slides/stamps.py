"""Slide cache stamps and layout flags."""

from __future__ import annotations

import os

from pathlib import Path
from cache import digest_obj

LAYOUT_VERSION = "2026-11-04-reveal-steps-type-v1"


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
    # Keep every existing 16:9 stamp byte-identical. Only a portrait lesson
    # adds format, so a 9:16 rebuild cannot reuse a landscape cache.
    fmt = str(lesson.get("format") or "").strip()
    if fmt and fmt not in {"16:9", "landscape"}:
        payload["format"] = fmt
    style = str(lesson.get("slide_style") or "").strip().lower()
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


def stamp_matches(folder: Path, stamp: str) -> bool:
    mark = folder / ".stamp"
    return mark.is_file() and mark.read_text(encoding="utf-8").strip() == stamp


def write_stamp(folder: Path, stamp: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".stamp").write_text(stamp + "\n", encoding="utf-8")


def beat_stamp(beat: dict, code: str, second, theme, stage, format=None) -> str:
    payload = {"v": LAYOUT_VERSION, "beat": beat, "code": code, "second": second, "stage": stage, "flags": layout_flags(theme)}
    fmt = str(format or "").strip()
    if fmt and fmt not in {"16:9", "landscape"}:
        payload["format"] = fmt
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
