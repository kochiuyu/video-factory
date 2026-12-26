#!/usr/bin/env python3
"""Optional ``visual: video_clip`` — safe paths, validation, framing, and mux.

A video_clip beat stays unstaged, like ``still_image``. Paths resolve beside
the lesson YAML, then the repo root, then a gitignored media root, then the
local output root. The beat MP4 is one ffmpeg pass: static backdrop, contain-
fit video, caption cards, optional gold progress bar, and muxed audio.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

VIDEO_CLIP_VISUAL = "video_clip"
VIDEO_SUFFIXES = frozenset({".mp4", ".mov", ".webm"})
CLIP_FITS = frozenset({"hold", "loop"})
CLIP_AUDIOS = frozenset({"mute", "duck", "keep"})
CLIP_AUDIO_DUCK_VOLUME = 0.12
FRAMED_MARGIN = 64
FULL_MARGIN = 24
FRAME_INSET = 8
_STAGED_SPEECH = re.compile(r"^(?:s|stage)[1-9](?:_|$)")
_LANG_VIDEO_KEYS = {
    "en": "video_en",
    "zh": "video_zh",
    "zh_cn": "video_zh",
    "zh_hk": "video_zh_hk",
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def media_root() -> Path:
    """Gitignored local clip folder. ``VF_MEDIA_ROOT`` wins when set."""
    raw = (os.environ.get("VF_MEDIA_ROOT") or "").strip()
    if raw:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = repo_root() / path
        return path.resolve()
    return (repo_root() / "media").resolve()


def clip_out_root() -> Path:
    """Local output root used as a last-resort clip location.

    Prefer ``VF_OUT`` so validation does not create the Downloads default.
    """
    env = (os.environ.get("VF_OUT") or "").strip()
    if env:
        path = Path(env).expanduser()
        if not path.is_absolute():
            path = repo_root() / path
        return path.resolve()
    from catalog import OUT, out_root

    try:
        return Path(out_root()).resolve()
    except (OSError, SystemExit, ValueError):
        return OUT.resolve()


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return False
    return True


def _is_url(text: str) -> bool:
    raw = text.strip().lower()
    return "://" in raw or raw.startswith("//") or raw.startswith("http:") or raw.startswith("file:")


def _has_parent_ref(text: str) -> bool:
    return any(part == ".." for part in Path(text.replace("\\", "/")).parts)


def _is_absolute_path(text: str) -> bool:
    candidate = Path(text)
    if candidate.is_absolute():
        return True
    # Windows drive-relative and UNC paths are absolute for this resolver.
    if len(text) >= 2 and text[1] == ":":
        return True
    return text.startswith("\\\\") or text.startswith("//")


def video_lang_code(lang: str | None) -> str:
    token = str(lang or "en").strip()
    if token in {"zh_hk", "zhhk", "hk"}:
        return "zh_hk"
    if token in {"zh", "zh_cn", "zhcn"}:
        return "zh"
    return "en"


def beat_video_raw(beat: dict[str, Any], lang: str | None) -> Any:
    """Language override, then the shared ``video`` key."""
    if not isinstance(beat, dict):
        return None
    key = _LANG_VIDEO_KEYS.get(video_lang_code(lang), "video_en")
    override = beat.get(key)
    if isinstance(override, str) and override.strip():
        return override
    if override not in (None, "") and not isinstance(override, str):
        return override
    return beat.get("video")


def lesson_video_langs(lesson: dict[str, Any] | None) -> list[str]:
    """Declared languages, or the legacy en/zh/(zh_hk) set."""
    from langs import declared_languages, has_hk_speech

    data = lesson if isinstance(lesson, dict) else {}
    try:
        declared = declared_languages(data)
    except ValueError:
        declared = None
    if declared:
        return list(declared)
    langs = ["en", "zh"]
    beats = data.get("beats") or []
    if any(isinstance(beat, dict) and has_hk_speech(beat) for beat in beats):
        langs.append("zh_hk")
    return langs


def resolve_video_clip(
    raw: Any,
    yaml_path: Path | None = None,
    root: Path | None = None,
) -> tuple[Path | None, str]:
    """Resolve a clip path. Reject URLs, absolute paths, and ``..`` traversal."""
    repo = (root or repo_root()).resolve()
    if not isinstance(raw, str):
        return None, "video_clip video must be a relative path."
    text = raw.strip()
    if not text:
        return None, "video_clip missing video."
    if any(ch in text for ch in "\n\r\t\x00"):
        return None, "video_clip video must be a relative path."
    if _is_url(text):
        return None, "video_clip video must be a relative path, not a URL."
    if _is_absolute_path(text):
        return None, "video_clip video must be a relative path, not an absolute path."
    if _has_parent_ref(text):
        return None, "video_clip video must stay inside the allowed roots."
    suffix = Path(text).suffix.lower()
    if suffix not in VIDEO_SUFFIXES:
        return None, "video_clip video must be a .mp4, .mov, or .webm file."

    candidate = Path(text)
    parts = candidate.parts
    candidate_media = Path(*parts[1:]) if parts and parts[0].lower() == "media" and len(parts) > 1 else candidate
    candidate_out = Path(*parts[1:]) if parts and parts[0].lower() == "out" and len(parts) > 1 else candidate

    ordered: list[tuple[Path, Path, Path]] = []
    if yaml_path is not None:
        yaml = Path(yaml_path)
        beside = yaml if yaml.is_dir() else yaml.parent
        try:
            beside_resolved = beside.resolve()
        except OSError:
            beside_resolved = beside
        if _inside(beside_resolved, repo) or beside_resolved == repo:
            ordered.append((beside_resolved, repo, candidate))
    ordered.append((repo, repo, candidate))

    saw_escape = False

    def _try_candidates(entries: list[tuple[Path, Path, Path]]) -> tuple[Path | None, str | None]:
        nonlocal saw_escape
        for base, confine, rel in entries:
            try:
                resolved = (base / rel).resolve()
            except OSError:
                return None, "video_clip video must be a relative path."
            if not _inside(resolved, confine):
                saw_escape = True
                continue
            if resolved.is_file():
                return resolved, ""
        return None, None

    hit, err = _try_candidates(ordered)
    if err is not None or hit is not None:
        return hit, err or ""

    media = media_root()
    media_entries: list[tuple[Path, Path, Path]] = [(media, media, candidate)]
    if candidate_media != candidate:
        media_entries.append((media, media, candidate_media))
    hit, err = _try_candidates(media_entries)
    if err is not None or hit is not None:
        return hit, err or ""

    out = clip_out_root()
    out_entries: list[tuple[Path, Path, Path]] = [(out, out, candidate)]
    if candidate_out != candidate:
        out_entries.append((out, out, candidate_out))
    hit, err = _try_candidates(out_entries)
    if err is not None or hit is not None:
        return hit, err or ""

    if saw_escape:
        return None, "video_clip video must stay inside the allowed roots."
    return None, "video_clip video file was not found."


def _finite_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def clip_start_of(beat: dict[str, Any]) -> tuple[float | None, str]:
    if "clip_start" not in beat or beat.get("clip_start") in (None, ""):
        return 0.0, ""
    number = _finite_number(beat.get("clip_start"))
    if number is None:
        return None, "video_clip clip_start must be a non-negative number."
    if number < 0:
        return None, "video_clip clip_start must be a non-negative number."
    return number, ""


def clip_end_of(beat: dict[str, Any], start: float) -> tuple[float | None, str]:
    if "clip_end" not in beat or beat.get("clip_end") in (None, ""):
        return None, ""
    number = _finite_number(beat.get("clip_end"))
    if number is None:
        return None, "video_clip clip_end must be a number greater than clip_start."
    if number <= start:
        return None, "video_clip clip_end must be greater than clip_start."
    return number, ""


def clip_fit_of(beat: dict[str, Any]) -> tuple[str | None, str]:
    if "clip_fit" not in beat or beat.get("clip_fit") in (None, ""):
        return "hold", ""
    raw = beat.get("clip_fit")
    if not isinstance(raw, str) or raw.strip().lower() not in CLIP_FITS:
        return None, 'video_clip clip_fit must be "hold" or "loop".'
    return raw.strip().lower(), ""


def clip_audio_of(beat: dict[str, Any]) -> tuple[str | None, str]:
    if "clip_audio" not in beat or beat.get("clip_audio") in (None, ""):
        return "mute", ""
    raw = beat.get("clip_audio")
    if not isinstance(raw, str) or raw.strip().lower() not in CLIP_AUDIOS:
        return None, 'video_clip clip_audio must be "mute", "duck", or "keep".'
    return raw.strip().lower(), ""


def probe_clip(path: Path) -> dict[str, Any]:
    from ff import probe_media

    return probe_media(path)


def video_clip_problems(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None = None,
    yaml_path: Path | None = None,
) -> list[str]:
    """Authoring errors for one video_clip beat. Empty for other visuals."""
    if not isinstance(beat, dict) or beat.get("visual") != VIDEO_CLIP_VISUAL:
        return []
    problems: list[str] = []
    if any(
        isinstance(key, str) and _STAGED_SPEECH.match(key) and str(val or "").strip()
        for key, val in beat.items()
    ):
        problems.append("video_clip uses unstaged speech (en / zh / zh_hk), not s1_*.")

    start, start_err = clip_start_of(beat)
    if start_err:
        problems.append(start_err)
        start = 0.0
    end_value, end_err = clip_end_of(beat, float(start or 0.0))
    if end_err:
        problems.append(end_err)
    _fit, fit_err = clip_fit_of(beat)
    if fit_err:
        problems.append(fit_err)
    audio_mode, audio_err = clip_audio_of(beat)
    if audio_err:
        problems.append(audio_err)

    langs = lesson_video_langs(lesson)
    seen_paths: dict[str, Path] = {}
    resolved_cache: dict[object, tuple[Path | None, str]] = {}
    for lang in langs:
        raw = beat_video_raw(beat, lang)
        if raw in (None, "") or (isinstance(raw, str) and not raw.strip()):
            problems.append(f"video_clip missing video for language {lang}.")
            continue
        cache_key = raw if isinstance(raw, (str, bytes, int, float, bool)) else id(raw)
        cached = resolved_cache.get(cache_key)
        if cached is None:
            cached = resolve_video_clip(raw, yaml_path)
            resolved_cache[cache_key] = cached
        path, err = cached
        if err:
            problems.append(f"{err} ({lang})")
            continue
        if path is None:
            problems.append(f"video_clip video file was not found. ({lang})")
            continue
        seen_paths[lang] = path

    probed: dict[Path, dict[str, Any]] = {}
    for lang, path in seen_paths.items():
        info = probed.get(path)
        if info is None:
            info = probe_clip(path)
            probed[path] = info
        if not info.get("ok") or not info.get("has_video"):
            problems.append(f"video_clip video could not be read ({path.name}, {lang}).")
            continue
        duration = info.get("duration_s")
        video_info = info.get("video") if isinstance(info.get("video"), dict) else {}
        if duration is None:
            duration = video_info.get("duration_s") if isinstance(video_info, dict) else None
        try:
            duration_s = float(duration) if duration is not None else None
        except (TypeError, ValueError):
            duration_s = None
        if duration_s is None or duration_s <= 0:
            problems.append(f"video_clip video duration could not be read ({path.name}, {lang}).")
            continue
        if start is not None and not start_err and start >= duration_s:
            problems.append(
                f"video_clip clip_start must be less than the video duration ({path.name}, {lang})."
            )
        if end_value is not None and end_value > duration_s + 1e-3:
            problems.append(
                f"video_clip clip_end must not exceed the video duration ({path.name}, {lang})."
            )
        if audio_mode == "keep" and not info.get("has_audio"):
            problems.append(
                f"video_clip clip_audio keep needs an audio stream ({path.name}, {lang})."
            )
    return problems


def beat_has_clip_title(beat: dict[str, Any], code: str, second: str | None = None) -> bool:
    from slides.typography import field2

    return bool(field2(beat, "title", code, second))


def framing_mode(beat: dict[str, Any], code: str = "en", second: str | None = None) -> str:
    return "framed" if beat_has_clip_title(beat, code, second) else "full"


def _even(value: int) -> int:
    number = int(value)
    return number if number % 2 == 0 else number - 1


def _compute_target_box(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None = None,
    *,
    code: str = "en",
    second: str | None = None,
    theme: dict[str, Any] | None = None,
    frame: tuple[int, int] | None = None,
) -> tuple[int, int, int, int]:
    from PIL import Image, ImageDraw

    from mux import caption_safe_top
    from slides.renderers_special import _paint_compact_title, _still_note, _still_title_top
    from slides.spec import LANDSCAPE_SPEC, PORTRAIT_SPEC, _FOCUS, frame_spec_for_lesson, use_frame
    from slides.typography import field2
    from theme import load_theme

    lesson = lesson or {}
    theme = theme or load_theme(None)
    focus = str(lesson.get("slide_style") or "").strip().lower() == "focus"
    if focus:
        theme = {**theme, "focus_layout": True, "blobs": False, "corner": False}
    spec = frame_spec_for_lesson(lesson)
    if frame is not None:
        width, height = int(frame[0]), int(frame[1])
        if (width, height) == (int(PORTRAIT_SPEC.width), int(PORTRAIT_SPEC.height)):
            spec = PORTRAIT_SPEC
        elif (width, height) == (int(LANDSCAPE_SPEC.width), int(LANDSCAPE_SPEC.height)):
            spec = LANDSCAPE_SPEC
    else:
        width, height = int(spec.width), int(spec.height)
    safe = caption_safe_top(height)
    mode = framing_mode(beat, code, second)
    if mode == "full":
        margin = FULL_MARGIN
        box_x = margin
        box_y = margin
        box_w = max(2, width - 2 * margin)
        box_h = max(2, safe - 2 * margin)
        if box_y + box_h >= safe:
            box_h = max(2, safe - box_y - 1)
        return (box_x, box_y, box_w, box_h)

    focus_token = _FOCUS.set(focus)
    probe = Image.new("RGB", (8, 8))
    try:
        with use_frame(spec):
            draw = ImageDraw.Draw(probe)
            title = field2(beat, "title", code, second)
            top = _paint_compact_title(draw, title, theme, _still_title_top(beat, code, second))
            note = _still_note(beat, code, second)
            reserve = 46 if note else 0
            left = FRAMED_MARGIN
            right = width - FRAMED_MARGIN
            bottom = safe - 2
            if reserve and bottom - top - reserve < 160:
                reserve = 0
            box_x = left
            box_y = top
            box_w = max(2, right - left)
            box_h = max(2, bottom - reserve - top)
            if box_y + box_h >= safe:
                box_h = max(2, safe - box_y - 1)
            return (box_x, box_y, box_w, box_h)
    finally:
        probe.close()
        _FOCUS.reset(focus_token)


def video_clip_target_box(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None = None,
    *,
    code: str = "en",
    second: str | None = None,
    theme: dict[str, Any] | None = None,
    frame: tuple[int, int] | None = None,
) -> tuple[int, int, int, int]:
    """Deterministic target rectangle (x, y, w, h), strictly above captions."""
    return _compute_target_box(
        beat, lesson, code=code, second=second, theme=theme, frame=frame,
    )


def paint_video_clip_backdrop(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None = None,
    *,
    code: str = "en",
    second: str | None = None,
    theme: dict[str, Any] | None = None,
    frame: tuple[int, int] | None = None,
    index: int = 1,
    n: int = 1,
) -> tuple[Any, tuple[int, int, int, int]]:
    """Paint the static backdrop and return ``(image, target_box)``."""
    from PIL import Image, ImageDraw

    from mux import caption_safe_top
    from slides.canvas import draw_footer, draw_kicker, new_canvas, resolve_kicker
    from slides.renderers_special import (
        _paint_compact_title,
        _paint_muted_line,
        _still_note,
        _still_title_top,
    )
    from slides.spec import LANDSCAPE_SPEC, PORTRAIT_SPEC, _FOCUS, frame_spec_for_lesson, use_frame
    from slides.typography import field2
    from theme import load_theme

    lesson = lesson or {}
    theme = theme or load_theme(None)
    focus = str(lesson.get("slide_style") or "").strip().lower() == "focus"
    if focus:
        theme = {**theme, "focus_layout": True, "blobs": False, "corner": False}
    spec = frame_spec_for_lesson(lesson)
    if frame is not None:
        width, height = int(frame[0]), int(frame[1])
        if (width, height) == (int(PORTRAIT_SPEC.width), int(PORTRAIT_SPEC.height)):
            spec = PORTRAIT_SPEC
        elif (width, height) == (int(LANDSCAPE_SPEC.width), int(LANDSCAPE_SPEC.height)):
            spec = LANDSCAPE_SPEC
    else:
        width, height = int(spec.width), int(spec.height)
    safe = caption_safe_top(height)
    mode = framing_mode(beat, code, second)

    focus_token = _FOCUS.set(focus)
    img: Any = None
    try:
        with use_frame(spec):
            if mode == "full":
                img = Image.new("RGB", (width, height), theme["bg"])
                draw = ImageDraw.Draw(img)
                margin = FULL_MARGIN
                box_x = margin
                box_y = margin
                box_w = max(2, width - 2 * margin)
                box_h = max(2, safe - 2 * margin)
                # Keep the box strictly above the caption band.
                if box_y + box_h >= safe:
                    box_h = max(2, safe - box_y - 1)
                draw.rectangle(
                    [box_x, box_y, box_x + box_w - 1, box_y + box_h - 1],
                    outline=theme.get("muted") or theme["navy"],
                )
                return img, (box_x, box_y, box_w, box_h)

            img, draw = new_canvas(theme)
            from langs import field, field_native

            foot = field_native(lesson, "title", code) or field(lesson, "title", code) or str(lesson.get("id") or "")
            if not focus:
                draw_footer(draw, foot, index, n, theme)
            kicker = resolve_kicker(beat, code)
            if second:
                other_k = resolve_kicker(beat, second)
                if other_k and other_k != kicker:
                    kicker = f"{kicker}  {other_k}" if kicker else other_k
            if not focus:
                draw_kicker(draw, kicker, theme)
            title = field2(beat, "title", code, second)
            top = _paint_compact_title(draw, title, theme, _still_title_top(beat, code, second))
            note = _still_note(beat, code, second)
            reserve = 46 if note else 0
            left = FRAMED_MARGIN
            right = width - FRAMED_MARGIN
            bottom = safe - 2
            if reserve and bottom - top - reserve < 160:
                reserve = 0
                note = ""
            box_x = left
            box_y = top
            box_w = max(2, right - left)
            box_h = max(2, bottom - reserve - top)
            if box_y + box_h >= safe:
                box_h = max(2, safe - box_y - 1)
            draw.rounded_rectangle(
                [box_x, box_y, box_x + box_w - 1, box_y + box_h - 1],
                radius=18,
                outline=theme["navy"],
                width=4,
            )
            if note:
                cap_y = box_y + box_h + 8
                if cap_y + 28 < safe:
                    _paint_muted_line(draw, note, box_x, cap_y, box_w, theme)
            return img, (box_x, box_y, box_w, box_h)
    except Exception:
        if img is not None:
            _close_image(img)
        raise
    finally:
        _FOCUS.reset(focus_token)


def _close_image(image: Any) -> None:
    closer = getattr(image, "close", None)
    if closer is None:
        return
    try:
        closer()
    except Exception:
        pass


def poster_seek_seconds(beat: dict[str, Any], duration_s: float | None) -> float:
    """Representative poster time: midpoint of the trim, else ``clip_start``."""
    start, _ = clip_start_of(beat)
    start_s = float(start or 0.0)
    if duration_s is None:
        return max(0.0, start_s)
    try:
        probed = float(duration_s)
    except (TypeError, ValueError):
        return max(0.0, start_s)
    if probed <= 0:
        return max(0.0, start_s)
    start_s, end_s, segment = clip_timing(beat, probed)
    midpoint = start_s + (segment / 2.0)
    if midpoint >= end_s:
        midpoint = start_s
    return max(0.0, midpoint)


def extract_clip_frame(path: Path, seek_s: float) -> Any | None:
    """Grab one RGB frame with ffmpeg. Failures return None."""
    from ff import check_call, ffmpeg_timeout
    from PIL import Image

    clip = Path(path)
    try:
        if not clip.is_file() or clip.stat().st_size <= 0:
            return None
    except OSError:
        return None
    seeks = [max(0.0, float(seek_s))]
    if seeks[0] > 0.05:
        seeks.append(0.0)
    limit = ffmpeg_timeout(default=30)

    with tempfile.TemporaryDirectory(prefix="vf-clip-poster-") as tmp:
        dest = Path(tmp) / "poster.png"
        for seek in seeks:
            try:
                dest.unlink(missing_ok=True)
            except OSError:
                pass
            try:
                check_call(
                    [
                        "-y",
                        "-ss",
                        f"{seek:.3f}",
                        "-i",
                        str(clip),
                        "-frames:v",
                        "1",
                        "-f",
                        "image2",
                        str(dest),
                    ],
                    timeout=limit,
                )
            except Exception:
                continue
            try:
                if not dest.is_file() or dest.stat().st_size <= 0:
                    continue
            except OSError:
                continue
            try:
                with Image.open(dest) as opened:
                    frame = opened.convert("RGB")
                    frame.load()
                    return frame
            except Exception:
                continue
    return None


def _label_clip_box(
    image: Any,
    box: tuple[int, int, int, int],
    label: str,
    theme: dict[str, Any] | None,
) -> None:
    from PIL import ImageDraw, ImageFont

    from paths import latin_regular

    draw = ImageDraw.Draw(image)
    box_x, box_y, box_w, box_h = box
    ink = (theme or {}).get("muted") or (theme or {}).get("navy") or (70, 80, 96)
    try:
        font_path = latin_regular()
        font = ImageFont.truetype(font_path, 36) if font_path else ImageFont.load_default()
        sub = ImageFont.truetype(font_path, 24) if font_path else ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()
        sub = font
    title = "video_clip"
    note = label or "clip missing"
    title_box = draw.textbbox((0, 0), title, font=font)
    note_box = draw.textbbox((0, 0), note, font=sub)
    title_w, title_h = title_box[2] - title_box[0], title_box[3] - title_box[1]
    note_w = note_box[2] - note_box[0]
    cx = box_x + box_w / 2
    cy = box_y + box_h / 2
    draw.text((cx - title_w / 2, cy - title_h - 8), title, font=font, fill=ink)
    draw.text((cx - note_w / 2, cy + 8), note, font=sub, fill=ink)


def paste_contained_frame(
    canvas: Any,
    frame: Any,
    box: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    """Contain-fit ``frame`` into ``box`` using the shared overlay rectangle."""
    from PIL import Image

    overlay = contain_overlay_rect(int(frame.width), int(frame.height), box)
    x, y, dst_w, dst_h = overlay
    fitted = frame.resize((max(1, dst_w), max(1, dst_h)), Image.Resampling.LANCZOS)
    try:
        canvas.paste(fitted, (x, y))
    finally:
        if fitted is not frame:
            _close_image(fitted)
    return overlay


def compose_video_clip_poster(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None = None,
    *,
    code: str = "en",
    second: str | None = None,
    theme: dict[str, Any] | None = None,
    frame: tuple[int, int] | None = None,
    yaml_path: Path | None = None,
    lang: str | None = None,
    index: int = 1,
    n: int = 1,
    backdrop: Any | None = None,
) -> tuple[Any, bool, str | None]:
    """Paint the video_clip backdrop and composite a poster frame.

    Returns ``(image, placeholder, source)``. A missing or unreadable clip
    keeps the painted backdrop and labels the target box instead of raising.
    Geometry comes from ``paint_video_clip_backdrop`` / ``contain_overlay_rect``.
    """
    from theme import load_theme

    lesson = lesson or {}
    theme = theme or load_theme(None)
    voice = lang or code
    image = backdrop
    box: tuple[int, int, int, int]
    if image is None:
        image, box = paint_video_clip_backdrop(
            beat, lesson, code=code, second=second, theme=theme, frame=frame,
            index=index, n=n,
        )
    else:
        box = _compute_target_box(
            beat, lesson, code=code, second=second, theme=theme,
            frame=frame or (int(image.size[0]), int(image.size[1])),
        )
    path, _err = resolved_clip_for_lang(beat, voice, yaml_path)
    raw = beat_video_raw(beat, voice)
    missing_label = Path(str(raw or "").strip()).name or "clip missing"
    if path is None:
        _label_clip_box(image, box, missing_label, theme)
        return image, True, None
    info = probe_clip(path)
    duration = info.get("duration_s") if info.get("ok") else None
    try:
        duration_s = float(duration) if duration is not None else None
    except (TypeError, ValueError):
        duration_s = None
    seek = poster_seek_seconds(beat, duration_s)
    poster = extract_clip_frame(path, seek)
    if poster is None:
        _label_clip_box(image, box, missing_label, theme)
        return image, True, str(path)
    try:
        paste_contained_frame(image, poster, box)
    finally:
        _close_image(poster)
    return image, False, str(path)


def contain_overlay_rect(
    src_w: int,
    src_h: int,
    box: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    """Contain-fit size and centered origin inside ``box``. Never crops."""
    box_x, box_y, box_w, box_h = box
    inset = FRAME_INSET if box_w > 2 * FRAME_INSET and box_h > 2 * FRAME_INSET else 0
    inner_w = max(2, box_w - 2 * inset)
    inner_h = max(2, box_h - 2 * inset)
    src_w = max(1, int(src_w))
    src_h = max(1, int(src_h))
    scale = min(inner_w / src_w, inner_h / src_h)
    dst_w = max(2, _even(min(inner_w, int(src_w * scale + 1e-6))))
    dst_h = max(2, _even(min(inner_h, int(src_h * scale + 1e-6))))
    x = box_x + inset + (inner_w - dst_w) // 2
    y = box_y + inset + (inner_h - dst_h) // 2
    return x, y, dst_w, dst_h


def resolved_clip_for_lang(
    beat: dict[str, Any],
    lang: str | None,
    yaml_path: Path | None = None,
) -> tuple[Path | None, str]:
    return resolve_video_clip(beat_video_raw(beat, lang), yaml_path)


def clip_timing(beat: dict[str, Any], duration_s: float) -> tuple[float, float, float]:
    """Return ``(start, end, segment_duration)`` clamped to the probed length."""
    start, _ = clip_start_of(beat)
    start_s = float(start or 0.0)
    end, _ = clip_end_of(beat, start_s)
    end_s = float(duration_s if end is None else end)
    if end_s > duration_s:
        end_s = float(duration_s)
    if end_s <= start_s:
        end_s = min(duration_s, start_s + 0.05)
    return start_s, end_s, max(0.05, end_s - start_s)


def video_clip_fingerprint(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None,
    lang: str | None,
    yaml_path: Path | None = None,
) -> dict[str, Any]:
    from cache import file_fingerprint

    path, _err = resolved_clip_for_lang(beat, lang, yaml_path)
    if path is None:
        raw = beat_video_raw(beat, lang)
        label = Path(str(raw or "").strip()).name or "missing"
        return {"path": label, "missing": True}
    return file_fingerprint(path)


def video_clip_key(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None,
    *,
    lang: str,
    second: str | None,
    pages: list[str],
    holds: list[float],
    audio: Path,
    captions: bool,
    progress_bar: bool,
    frame: tuple[int, int],
    backdrop_stamp: str,
    yaml_path: Path | None = None,
    theme: dict[str, Any] | None = None,
    slide_lang: str | None = None,
    index: int = 1,
    n: int = 1,
) -> str:
    from cache import digest_obj, file_fingerprint
    from mux import clip_fps

    start, _ = clip_start_of(beat)
    end, _ = clip_end_of(beat, float(start or 0.0))
    fit, _ = clip_fit_of(beat)
    audio_mode, _ = clip_audio_of(beat)
    slide_code = video_lang_code(slide_lang or lang)
    sec = video_lang_code(second) if second else None
    if sec == slide_code:
        sec = None
    payload: dict[str, Any] = {
        "visual": VIDEO_CLIP_VISUAL,
        "video": video_clip_fingerprint(beat, lesson, lang, yaml_path),
        "clip_start": 0.0 if start is None else round(float(start), 4),
        "clip_end": None if end is None else round(float(end), 4),
        "clip_fit": fit or "hold",
        "clip_audio": audio_mode or "mute",
        "framing": framing_mode(beat, slide_code, sec),
        "backdrop": backdrop_stamp,
        "pages": list(pages),
        "holds": [round(float(h), 3) for h in holds],
        "audio": file_fingerprint(audio) if audio_mode != "keep" else {"keep": True},
        "captions": bool(captions),
        "bar": bool(progress_bar),
        "fps": clip_fps(),
        "frame": [int(frame[0]), int(frame[1])],
        "lang": video_lang_code(lang),
        "slide_lang": slide_code,
        "second": sec or "",
        "index": int(index),
        "n": int(n),
        "theme": (theme or {}).get("id") if isinstance(theme, dict) else "",
    }
    if captions:
        payload["cap_size"] = os.environ.get("VF_CAPTION_SIZE", "")
        payload["cap_align"] = os.environ.get("VF_CAPTION_ALIGN", "")
        payload["cap_opacity"] = os.environ.get("VF_CAPTION_OPACITY", "")
    return digest_obj(payload)


def _unlink_quiet(*paths: Path) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def render_video_clip_beat(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None,
    *,
    lang: str,
    dest: Path,
    audio: Path,
    duration: float,
    pages: list[str],
    holds: list[float],
    yaml_path: Path | None = None,
    captions: bool = True,
    progress_bar: bool = True,
    theme: dict[str, Any] | None = None,
    frame: tuple[int, int] | None = None,
    second_lang: str | None = None,
    index: int = 1,
    n: int = 1,
    slide_lang: str | None = None,
) -> Path:
    """Composite one video_clip beat into the standard beat MP4."""
    from ff import atomic_replace, check_call, ffmpeg_timeout
    from mux import CLIP_A, _caption_card, clip_fps, clip_v_args
    from slides.spec import frame_spec_for_lesson

    lesson = lesson or {}
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    spec = frame_spec_for_lesson(lesson)
    width, height = (int(spec.width), int(spec.height)) if frame is None else (int(frame[0]), int(frame[1]))
    total = max(float(duration), 0.05)
    code = video_lang_code(slide_lang or lang)
    second = video_lang_code(second_lang) if second_lang else None
    if second == code:
        second = None

    path, err = resolved_clip_for_lang(beat, lang, yaml_path)
    if path is None:
        raise ValueError(err or "video_clip video file was not found.")
    info = probe_clip(path)
    if not info.get("ok") or not info.get("has_video"):
        raise ValueError(f"video_clip video could not be read ({path.name}).")
    src_w = int(info.get("width") or 0) or 2
    src_h = int(info.get("height") or 0) or 2
    probed_dur = float(info.get("duration_s") or 0.0)
    start_s, end_s, segment = clip_timing(beat, probed_dur)
    fit, fit_err = clip_fit_of(beat)
    if fit_err or fit is None:
        raise ValueError(fit_err or "video_clip clip_fit is invalid.")
    audio_mode, audio_err = clip_audio_of(beat)
    if audio_err or audio_mode is None:
        raise ValueError(audio_err or "video_clip clip_audio is invalid.")
    if audio_mode == "keep" and not info.get("has_audio"):
        raise ValueError(f"video_clip clip_audio keep needs an audio stream ({path.name}).")

    backdrop, box = paint_video_clip_backdrop(
        beat, lesson, code=code, second=second, theme=theme, frame=(width, height),
        index=index, n=n,
    )
    overlay_x, overlay_y, overlay_w, overlay_h = contain_overlay_rect(src_w, src_h, box)
    work = dest.parent / f".vclip-{dest.stem}"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    backdrop_path = work / "backdrop.png"
    tmp = dest.with_suffix(".tmp.mp4")
    has_clip_audio = bool(info.get("has_audio"))
    encode_timeout = ffmpeg_timeout(default=300)
    try:
        backdrop.save(backdrop_path, "PNG")
        backdrop.close()

        fps = clip_fps()
        needs_loop = fit == "loop" and total > segment + 1e-3
        is_trimmed = start_s > 1e-3 or end_s < probed_dur - 0.02
        cmd: list[str] = [
            "-y",
            "-framerate",
            str(fps),
            "-loop",
            "1",
            "-t",
            f"{total:.3f}",
            "-i",
            str(backdrop_path),
        ]
        if needs_loop:
            if is_trimmed:
                loop_src = work / "loop_src.mp4"
                trim_cmd = [
                    "-y",
                    "-ss",
                    f"{start_s:.3f}",
                    "-i",
                    str(path),
                    "-t",
                    f"{segment:.3f}",
                    "-r",
                    str(fps),
                    "-vf",
                    f"scale='trunc(iw*sar/2)*2':ih,setsar=1,"
                    f"scale={overlay_w}:{overlay_h}:force_original_aspect_ratio=decrease:"
                    f"force_divisible_by=2,setsar=1",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-crf",
                    "16",
                    "-pix_fmt",
                    "yuv420p",
                ]
                if has_clip_audio and audio_mode != "mute":
                    trim_cmd += ["-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k"]
                else:
                    trim_cmd += ["-an"]
                trim_cmd.append(str(loop_src))
                check_call(trim_cmd, timeout=encode_timeout)
            else:
                loop_src = path
            cmd += ["-stream_loop", "-1", "-i", str(loop_src)]
        else:
            cmd += ["-ss", f"{start_s:.3f}", "-t", f"{segment:.3f}", "-i", str(path)]

        tts_index: int | None = None
        if audio_mode != "keep":
            cmd += ["-i", str(audio)]
            tts_index = 2

        spans: list[tuple[float, float]] = []
        if captions:
            t = 0.0
            shown = pages or [" "]
            hold_list = holds or [total]
            for i, (page, hold) in enumerate(zip(shown, hold_list)):
                hold_s = max(float(hold), 0.0)
                start_t, end_t = t, t + hold_s
                t = end_t
                if hold_s <= 0:
                    continue
                png = work / f"cap-{i:02d}.png"
                _caption_card(page, png, width, height)
                spans.append((start_t, end_t))
                cmd += ["-framerate", str(fps), "-loop", "1", "-t", f"{total:.3f}", "-i", str(png)]

        hold_pad = max(0.0, total - segment) if fit == "hold" else 0.0
        video_chain = (
            f"[1:v]fps={fps},scale='trunc(iw*sar/2)*2':ih,setsar=1,"
            f"scale={overlay_w}:{overlay_h}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2,setsar=1,format=yuv420p"
        )
        if fit == "hold" and hold_pad > 0:
            video_chain += f",tpad=stop_mode=clone:stop_duration={hold_pad:.3f}"
        video_chain += f",trim=duration={total:.3f},setpts=PTS-STARTPTS[clip]"

        parts = [
            f"[0:v]setsar=1,format=yuv420p,trim=duration={total:.3f},setpts=PTS-STARTPTS[base]",
            video_chain,
            f"[base][clip]overlay={overlay_x}:{overlay_y}:shortest=0[v0]",
        ]
        current = "v0"
        first_overlay = 2 if tts_index is None else 3
        for i, (start_t, end_t) in enumerate(spans):
            parts.append(f"[{first_overlay + i}:v]format=rgba[ov{i}]")
            nxt = f"c{i}"
            parts.append(
                f"[{current}][ov{i}]overlay=0:0:enable='between(t,{start_t:.3f},{end_t:.3f})'[{nxt}]"
            )
            current = nxt
        if progress_bar and total > 0:
            parts.append(f"color=c=0xC4A35A@0.28:s={width}x8:d={total + 1:.3f},format=rgba[rail]")
            parts.append(f"color=c=0xC4A35A:s={width}x8:d={total + 1:.3f},format=rgba[gold]")
            parts.append(f"[{current}][rail]overlay=0:0[vrail]")
            parts.append(f"[vrail][gold]overlay=x='-{width}+{width}*t/{total:.3f}':y=0[vout]")
        else:
            parts.append(f"[{current}]format=yuv420p[vout]")

        map_audio = True
        if audio_mode == "keep":
            if needs_loop:
                audio_chain = (
                    f"[1:a]aresample=48000,aformat=channel_layouts=stereo,"
                    f"apad=pad_dur={total:.3f},atrim=duration={total:.3f},asetpts=PTS-STARTPTS[aout]"
                )
            else:
                audio_chain = (
                    f"[1:a]atrim=start=0:duration={segment:.3f},asetpts=PTS-STARTPTS,"
                    f"aresample=48000,aformat=channel_layouts=stereo,"
                    f"apad=pad_dur={total:.3f},atrim=duration={total:.3f}[aout]"
                )
            parts.append(audio_chain)
        elif audio_mode == "duck" and has_clip_audio and tts_index is not None:
            parts.append(
                f"[{tts_index}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"apad=pad_dur={total:.3f},atrim=duration={total:.3f}[atts]"
            )
            if needs_loop:
                duck = (
                    f"[1:a]volume={CLIP_AUDIO_DUCK_VOLUME},aresample=48000,aformat=channel_layouts=stereo,"
                    f"apad=pad_dur={total:.3f},atrim=duration={total:.3f},asetpts=PTS-STARTPTS[aduck]"
                )
            else:
                duck = (
                    f"[1:a]atrim=start=0:duration={segment:.3f},asetpts=PTS-STARTPTS,"
                    f"volume={CLIP_AUDIO_DUCK_VOLUME},aresample=48000,aformat=channel_layouts=stereo,"
                    f"apad=pad_dur={total:.3f},atrim=duration={total:.3f}[aduck]"
                )
            parts.append(duck)
            parts.append("[atts][aduck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]")
        elif tts_index is not None:
            parts.append(
                f"[{tts_index}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"apad=pad_dur={total:.3f},atrim=duration={total:.3f}[aout]"
            )
        else:
            map_audio = False

        cmd += ["-filter_complex", ";".join(parts), "-map", "[vout]"]
        if map_audio:
            cmd += ["-map", "[aout]"]
        cmd += [
            *clip_v_args(),
            *CLIP_A,
            "-t",
            f"{total:.3f}",
            "-movflags",
            "+faststart",
            str(tmp),
        ]
        check_call(cmd, timeout=encode_timeout)
        return atomic_replace(tmp, dest)
    finally:
        try:
            backdrop.close()
        except Exception:
            pass
        shutil.rmtree(work, ignore_errors=True)
        _unlink_quiet(tmp)
