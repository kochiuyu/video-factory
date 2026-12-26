"""Slide cache stamps and layout flags."""

from __future__ import annotations

import os
import threading

from pathlib import Path
from cache import digest_obj, file_sha256, folder_stamp_ok, png_readable, read_stamp_text, write_folder_stamp

LAYOUT_VERSION = "2026-12-23-wave7-full-portrait-fit-v1"

# Documented face overrides. They join layout_flags only when the resolved
# path differs from the no-override face, so a missing file keeps the stamp.
# When that happens, the stamp also follows the override file bytes so an
# in-place rewrite invalidates cached slides. Bundled and OS faces stay out.
_FONT_OVERRIDE_ENVS = (
    "VF_FONT_LATIN",
    "VF_FONT_LATIN_BOLD",
    "VF_FONT_CJK",
    "VF_FONT_CJK_BOLD",
    "VF_FONT_CJK_EXTRA",
    "VF_FONTSDIR",
)
_FONT_RESOLVE_LOCK = threading.Lock()

# Colour and decoration keys that change painted pixels. They join a lesson
# or beat stamp only when the theme differs from the resolved cuhk-navy defaults.
_THEME_COLOURS = ("bg", "ink", "muted", "white", "navy", "gold", "emerald", "wash", "wash2")
_THEME_DECOR = ("blobs", "corner")
_SOURCE_KEYS = ("source", "source_en", "source_zh", "source_zh_cn", "source_zh_hk")
_TITLE_KEYS = ("title", "title_en", "title_zh", "title_zh_cn", "title_zh_hk")
_WHATIS_VISUALS = {
    "whatis_title",
    "whatis_definition",
    "whatis_example",
    "whatis_contrast",
    "whatis_takeaway",
}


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


def _lesson_source_payload(lesson) -> dict:
    """Non-empty lesson-level source keys. Empty when the lesson sets none."""
    if not isinstance(lesson, dict):
        return {}
    return {
        key: str(lesson.get(key)).strip()
        for key in _SOURCE_KEYS
        if str(lesson.get(key) or "").strip()
    }


def _beat_source_text(beat, code, second) -> str:
    """Source line the beat itself would paint, matching the What-is footer."""
    from langs import field_native
    from slides.typography import field2

    if not isinstance(beat, dict):
        return ""
    if second:
        return field_native(beat, "source", code)
    return field2(beat, "source", code, second)


def _painted_lesson_source(beat, lesson, code, second) -> dict:
    """Lesson source keys that a What-is footer falls back to.

    Other visuals keep the usual title footer, and a beat-level source_*
    overrides the lesson line. Either case leaves the beat digest unchanged.
    """
    payload = _lesson_source_payload(lesson)
    if not payload:
        return {}
    visual = str((beat or {}).get("visual") or "")
    if visual not in _WHATIS_VISUALS:
        return {}
    if _beat_source_text(beat, code, second):
        return {}
    from langs import field_native
    from slides.typography import field2

    if second:
        painted = field_native(lesson, "source", code)
    else:
        painted = field2(lesson, "source", code, second)
    if not painted:
        return {}
    return payload


def _lesson_title_payload(lesson) -> dict:
    """Non-empty lesson-level title keys. Empty when the lesson sets none."""
    if not isinstance(lesson, dict):
        return {}
    return {
        key: str(lesson.get(key)).strip()
        for key in _TITLE_KEYS
        if str(lesson.get(key) or "").strip()
    }


def _focus_slide_style(lesson, slide_style=None) -> bool:
    if slide_style is None and isinstance(lesson, dict):
        slide_style = lesson.get("slide_style")
    return _slide_style_token(slide_style) == "focus"


def _lesson_footer_title(lesson, code) -> str:
    """Lesson title the non-focus footer paints, matching render_beat."""
    from langs import field, field_native

    if not isinstance(lesson, dict):
        return ""
    return field_native(lesson, "title", code) or field(lesson, "title", code)


def _beat_paints_lesson_title_fallback(beat, lesson, code, second) -> bool:
    """True when this card uses the lesson title because the beat title is empty."""
    from langs import field_native
    from slides.typography import field2

    if not isinstance(beat, dict) or not isinstance(lesson, dict):
        return False
    visual = str(beat.get("visual") or "")
    if visual in ("animated", "deck_slide", "video_clip"):
        return False
    if visual == "whatis_title":
        if not field_native(beat, "title", code) and field_native(lesson, "title", code):
            return True
        if second and not field_native(beat, "title", second) and field_native(lesson, "title", second):
            return True
        return False
    if visual in _WHATIS_VISUALS:
        return False
    if field2(beat, "title", code, second):
        return False
    return bool(field2(lesson, "title", code, second))


def _beat_footer_paints_lesson_title(beat, lesson, code, slide_style=None, second=None) -> bool:
    """Non-focus, non-What-is cards footer the lesson title."""
    if not isinstance(beat, dict):
        return False
    visual = str(beat.get("visual") or "")
    if visual in ("animated", "deck_slide") or visual in _WHATIS_VISUALS:
        return False
    if visual == "video_clip":
        from slides.typography import field2

        if not field2(beat, "title", code, second):
            return False
    if _focus_slide_style(lesson, slide_style):
        return False
    return bool(_lesson_footer_title(lesson, code))


def _painted_lesson_titles(beat, lesson, code, second, slide_style=None, *, _payload: dict | None = None) -> dict:
    """Lesson title keys this beat paints in the footer or as a title fallback.

    What-is cards footer a source line, not the lesson title. Focus cards skip
    the usual footer. Either case joins titles only when a fallback paints them.
    """
    payload = _payload if _payload is not None else _lesson_title_payload(lesson)
    if not payload:
        return {}
    if _beat_footer_paints_lesson_title(beat, lesson, code, slide_style, second=second):
        return payload
    if _beat_paints_lesson_title_fallback(beat, lesson, code, second):
        return payload
    return {}


def _lesson_painted_titles(lesson, code, second) -> dict:
    """Lesson title keys painted by any still beat in this language cell."""
    payload = _lesson_title_payload(lesson)
    if not payload or not isinstance(lesson, dict):
        return {}
    style = lesson.get("slide_style")
    for beat in lesson.get("beats") or []:
        if _painted_lesson_titles(beat, lesson, code, second, style, _payload=payload):
            return payload
    return {}


def _still_picture_fingerprint(beat, lesson) -> dict:
    """Content-addressed fingerprint of the resolved still_image file.

    Checkout mtimes differ across machines, so the stamp follows picture
    bytes rather than mtime. A missing or unreadable picture stays a
    missing fingerprint instead of raising, so a stamp can still be computed.
    """
    from slides.renderers_special import lesson_yaml, resolve_still_image

    raw = beat.get("image") if isinstance(beat, dict) else None
    found, _err = resolve_still_image(raw, lesson_yaml(lesson))
    label = Path(str(raw or "").strip()).name or "missing"
    if found is None:
        return {"path": label, "missing": True}
    try:
        if not found.is_file():
            return {"path": found.name, "missing": True}
        digest = file_sha256(found)
    except OSError:
        return {"path": found.name, "missing": True}
    return {"path": found.name, "sha256": digest}


def _deck_fingerprints(beat: dict, lesson) -> dict:
    from slides.staging import deck_images

    return {
        str(stage): _still_picture_fingerprint({"image": raw}, lesson)
        for stage, raw in deck_images(beat).items()
    }


def _lesson_still_fingerprints(lesson) -> list:
    """Resolved still and deck picture fingerprints in beat order."""
    if not isinstance(lesson, dict):
        return []
    found = []
    for beat in lesson.get("beats") or []:
        if isinstance(beat, dict) and str(beat.get("visual") or "") == "still_image":
            found.append(_still_picture_fingerprint(beat, lesson))
        elif isinstance(beat, dict) and beat.get("visual") == "deck_slide":
            found.append({"deck": _deck_fingerprints(beat, lesson)})
    return found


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
    # Only a lesson that sets a source changes the stamp, so existing caches
    # stay valid. Staged What-is cards also join these keys in beat_stamp.
    source_payload = _lesson_source_payload(lesson)
    if source_payload:
        payload["source"] = source_payload
    # Non-focus cards footer the lesson title, and several cards fall back to
    # it when the beat title is empty. Join those keys only when a still beat
    # paints them, so a lesson whose title never appears keeps the old digest.
    title_payload = _lesson_painted_titles(lesson, code, second)
    if title_payload:
        payload["titles"] = title_payload
    # YAML hashes the image path string. Join the resolved picture content hash
    # only when a still or deck beat is present, so replacing a file in place
    # invalidates the slide cache and lessons with no still keep the old digest.
    stills = _lesson_still_fingerprints(lesson)
    if stills:
        payload["stills"] = stills
    return digest_obj(payload)


def read_stamp(folder: Path) -> str:
    """Return the cached slide stamp, or "" when `.stamp` is missing or unreadable."""
    return read_stamp_text(Path(folder) / ".stamp")


def stamp_matches(folder: Path, stamp: str) -> bool:
    return folder_stamp_ok(folder, stamp)


def expected_cached_slides(
    folder: Path,
    lesson,
    *,
    stage_cards: bool,
    durations=None,
) -> list[Path]:
    """Base stills, plus planned staged ``_sN.png`` files when staging is on.

    Animated beats paint no slide PNG. Staged names follow the same
    ``force=True`` plan the build path writes.
    """
    from slides.staging import stage_plan

    folder = Path(folder)
    beats = (lesson or {}).get("beats") or []
    expected: list[Path] = []
    for index, beat in enumerate(beats, start=1):
        if str((beat or {}).get("visual") or "") == "animated":
            continue
        bid = (beat or {}).get("id") or index
        expected.append(folder / f"{index:02d}_{bid}.png")
        if not stage_cards:
            continue
        if durations is not None and index - 1 < len(durations):
            dur = float(durations[index - 1])
        else:
            dur = float((beat or {}).get("seconds") or 12)
        plan = stage_plan(beat, dur, force=True)
        if plan == [0]:
            continue
        for stage in plan:
            expected.append(folder / f"{index:02d}_{bid}_s{stage}.png")
    return expected


def cached_slides_complete(
    folder: Path,
    lesson,
    *,
    stage_cards: bool,
    durations=None,
) -> bool:
    """True when every expected base and staged PNG for this lesson is readable."""
    expected = expected_cached_slides(
        folder, lesson, stage_cards=stage_cards, durations=durations,
    )
    return all(png_readable(path) for path in expected)


def stamp_cache_reusable(
    folder: Path,
    stamp: str,
    lesson,
    *,
    stage_cards: bool,
    durations=None,
) -> bool:
    """Reuse a stamped slide folder only when the stamp and every expected PNG match."""
    return stamp_matches(folder, stamp) and cached_slides_complete(
        folder, lesson, stage_cards=stage_cards, durations=durations,
    )


def write_stamp(folder: Path, stamp: str) -> None:
    write_folder_stamp(folder, stamp)


def beat_stamp(
    beat: dict,
    code: str,
    second,
    theme,
    stage,
    format=None,
    slide_style=None,
    lesson=None,
    *,
    _flags: dict | None = None,
    _pixels: dict | None = None,
    _still_fp: dict[str, dict] | None = None,
) -> str:
    flags = _flags if _flags is not None else layout_flags(theme)
    payload = {"v": LAYOUT_VERSION, "beat": beat, "code": code, "second": second, "stage": stage, "flags": flags}
    fmt = str(format or "").strip()
    if fmt and fmt not in {"16:9", "landscape"}:
        payload["format"] = fmt
    # Keep the default cuhk-navy digest byte-identical. Only colours and
    # decorations that differ from that theme join the payload.
    pixels = _pixels if _pixels is not None else _theme_pixel_overrides(theme)
    if pixels:
        payload["pixels"] = pixels
    # An empty slide_style stays out, matching lesson_stamp. A set style
    # invalidates staged PNGs painted for another layout.
    style = _slide_style_token(slide_style)
    if style:
        payload["slide_style"] = style
    # What-is staged cards paint a lesson-level source footer. Join those
    # keys only when that line is on the card, so lessons with no source
    # keep the historical beat digest and staged reuse.
    source_payload = _painted_lesson_source(beat, lesson, code, second)
    if source_payload:
        payload["source"] = source_payload
    # Staged reuse follows beat_stamp. Join lesson titles when this card
    # footers or falls back to them, so a title edit cannot keep old PNGs.
    title_payload = _painted_lesson_titles(beat, lesson, code, second, slide_style)
    if title_payload:
        payload["titles"] = title_payload
    # still_image is unstaged, but the beat stamp still has to follow the
    # picture bytes. Other visuals keep the historical beat digest.
    if isinstance(beat, dict) and str(beat.get("visual") or "") == "still_image":
        if _still_fp is not None and "still" in _still_fp:
            payload["still"] = _still_fp["still"]
        else:
            fp = _still_picture_fingerprint(beat, lesson)
            if _still_fp is not None:
                _still_fp["still"] = fp
            payload["still"] = fp
    elif isinstance(beat, dict) and beat.get("visual") == "deck_slide":
        if _still_fp is not None and "deck" in _still_fp:
            payload["deck"] = _still_fp["deck"]
        else:
            fp = _deck_fingerprints(beat, lesson)
            if _still_fp is not None:
                _still_fp["deck"] = fp
            payload["deck"] = fp
    return digest_obj(payload)


def _resolved_font_faces(*, use_env: bool = True) -> dict[str, str]:
    """Current Latin/CJK faces and fonts directory, after env overrides."""
    from paths import (
        cjk_bold,
        cjk_regular,
        extra_cjk,
        fonts_dir,
        latin_bold,
        latin_regular,
    )

    return {
        "font_latin": str(latin_regular(use_env=use_env) or ""),
        "font_latin_bold": str(latin_bold(use_env=use_env) or ""),
        "font_cjk": str(cjk_regular(use_env=use_env) or ""),
        "font_cjk_bold": str(cjk_bold(use_env=use_env) or ""),
        "font_cjk_extra": str(extra_cjk(use_env=use_env) or ""),
        "fontsdir": str(fonts_dir(use_env=use_env) or ""),
    }


_NO_ENV_FONT_FACES: dict[str, str] | None = None


def _font_faces_without_overrides() -> dict[str, str]:
    """Resolve faces as if VF_FONT_* and VF_FONTSDIR were unset."""
    global _NO_ENV_FONT_FACES
    if _NO_ENV_FONT_FACES is None:
        _NO_ENV_FONT_FACES = _resolved_font_faces(use_env=False)
    return _NO_ENV_FONT_FACES


def _font_file_sha256(path: str) -> str | None:
    """SHA-256 of a resolved override face. None when the path is not a file.

    Checkout mtimes differ across machines, so the stamp follows font bytes
    rather than size or mtime. The handle is closed before this returns.
    """
    if not path:
        return None
    target = Path(path)
    if not target.is_file():
        return None
    try:
        return file_sha256(target)
    except OSError:
        return None


def _font_override_flags() -> dict[str, str]:
    """Resolved override paths that differ from the default faces.

    Empty when no override is set, or when a missing/unusable override falls
    back to the same path. Omitting the keys keeps the frozen cuhk-navy digest.
    A usable face override also records that file's SHA-256 so replacing the
    bytes at the same path invalidates the slide cache. ``fontsdir`` stays a
    path: it is a directory, not a face file.
    """
    from paths import active_font_overrides

    if not any(os.environ.get(key) for key in _FONT_OVERRIDE_ENVS) and not active_font_overrides():
        return {}
    with _FONT_RESOLVE_LOCK:
        current = _resolved_font_faces(use_env=True)
        baseline = _font_faces_without_overrides()
    flags: dict[str, str] = {}
    sha_by_path: dict[str, str | None] = {}
    for key, path in current.items():
        if path == baseline.get(key):
            continue
        flags[key] = path
        if key == "fontsdir":
            continue
        if path not in sha_by_path:
            sha_by_path[path] = _font_file_sha256(path)
        digest = sha_by_path[path]
        if digest:
            flags[f"{key}_sha256"] = digest
    return flags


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
    flags.update(_font_override_flags())
    return flags
