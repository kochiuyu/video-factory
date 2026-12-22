"""Landscape fit floors, warning capture, and sidecar cache."""

from __future__ import annotations

import json
import os
import threading

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from theme import load_theme

from slides.spec import (
    _SLIDE_BEAT,
    _SLIDE_LANG,
    _SLIDE_SECOND,
    active_frame,
    frame_is_portrait,
)
from slides.stamps import stamp_matches

_FIT_SINK: ContextVar[list | None] = ContextVar("vf_landscape_fit_warnings", default=None)
# Slide paints run on a pool that does not copy context. The stack is the
# sink those workers append to. The context var is the same list on this thread.
_FIT_SINK_STACK: list[list[str]] = []
_FIT_LOCK = threading.Lock()
_SECONDARY_OF = {
    "title": "title_sub",
    "hook": "hook_sub",
    "hook_bilingual": "hook_sub",
    "number": "unit",
    "formula": "caption",
    "claim": "caption",
    "body": "caption",
}


FIT_WARNINGS_NAME = ".fit-warnings.json"


def write_fit_warnings(folder: Path, stamp: str, warnings) -> None:
    """Save landscape-fit warnings beside `.stamp` so a warm reuse can replay them."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    payload = {"stamp": str(stamp), "warnings": [str(item) for item in (warnings or [])]}
    (folder / FIT_WARNINGS_NAME).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def read_fit_warnings(folder: Path, stamp: str) -> list[str] | None:
    """Return cached warnings when the sidecar matches `.stamp`. None means measure."""
    folder = Path(folder)
    if not stamp_matches(folder, stamp):
        return None
    path = folder / FIT_WARNINGS_NAME
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or str(payload.get("stamp") or "") != str(stamp):
        return None
    warnings = payload.get("warnings")
    if not isinstance(warnings, list) or any(not isinstance(item, str) for item in warnings):
        return None
    return list(warnings)


def cached_or_measure_fit_warnings(
    folder: Path,
    stamp: str,
    lesson,
    theme,
    code,
    second=None,
    durations=None,
    force: bool = False,
) -> list[str]:
    """Replay sidecar warnings on a matching stamp, otherwise measure and refresh."""
    import slides

    cached = read_fit_warnings(folder, stamp)
    if cached is not None:
        return cached
    with capture_landscape_fit_warnings() as measured:
        slides.measure_landscape_fit(
            lesson, theme, code, second, durations=durations, force=force,
        )
        warnings = list(measured)
    write_fit_warnings(folder, stamp, warnings)
    return warnings


def _secondary_role(role: str | None) -> str | None:
    return _SECONDARY_OF.get(role or "")


# Second line of a bilingual title or hook. Other roles name the slide language.
_PAIR_SECONDARY = frozenset({"title_sub", "hook_sub"})


def _fit_language(role: str) -> str:
    if role in _PAIR_SECONDARY:
        return _SLIDE_SECOND.get() or _SLIDE_LANG.get() or "?"
    return _SLIDE_LANG.get() or "?"


def _fit_sink() -> list[str] | None:
    sink = _FIT_SINK.get()
    if sink is None and _FIT_SINK_STACK:
        sink = _FIT_SINK_STACK[-1]
    return sink


def _append_fit_warning(message: str) -> None:
    sink = _fit_sink()
    if sink is None:
        return
    with _FIT_LOCK:
        if message not in sink:
            sink.append(message)


def _fit_kind(noun: str) -> str:
    frame = "portrait" if frame_is_portrait() else "landscape"
    return f"{frame} {noun}"


def _record_landscape_fit(role: str | None, size: int, lang: str | None = None) -> None:
    """Note a landscape face that is under its readable floor. The face is unchanged."""
    if not role:
        return
    floors = active_frame().floors
    floor = floors.get(role)
    if floor is None or int(size) >= int(floor):
        return
    if _fit_sink() is None:
        return
    message = (
        f"{_fit_kind('fit')}: beat={_SLIDE_BEAT.get() or '?'} "
        f"lang={lang or _fit_language(role)} role={role} size={int(size)} "
        f"below readable floor {int(floor)}"
    )
    _append_fit_warning(message)


def _record_layout_overflow(
    role: str | None,
    reason: str,
    size: int | None = None,
    lang: str | None = None,
) -> None:
    """Note text that still overflows after shrinking, or lines that were dropped."""
    if _fit_sink() is None:
        return
    role_name = role or "paint"
    size_bit = f" size={int(size)}" if size is not None else ""
    message = (
        f"{_fit_kind('overflow')}: beat={_SLIDE_BEAT.get() or '?'} "
        f"lang={lang or _fit_language(role_name)} role={role_name}{size_bit} "
        f"reason={reason}"
    )
    _append_fit_warning(message)


def fit_paint_targets(lesson) -> list[tuple[str, str | None]]:
    """Mono script languages, then every bilingual pair those scripts can paint."""
    from langs import label_code, script_langs

    codes: list[str] = []
    for lang in script_langs(lesson or {}):
        code = label_code(lang)
        if code not in codes:
            codes.append(code)
    targets: list[tuple[str, str | None]] = [(code, None) for code in codes]
    for primary in codes:
        for second in codes:
            if second != primary:
                targets.append((primary, second))
    return targets


def record_caption_collision(image) -> None:
    """Warn when teaching pixels sit in the active caption chip's band.

    Default landscape content ends at CONTENT_BOTTOM. Raising VF_CAPTION_SIZE
    or VF_CAPTION_LINES lifts the caption chip into that band. The footer
    below CONTENT_BOTTOM is ignored. Focus layout already keeps content clear.
    """
    if image is None or _fit_sink() is None:
        return
    from mux import CAPTION_SIZE_DEFAULT, caption_line_count, caption_safe_top
    from slides.spec import CONTENT_BOTTOM, H, W, _FOCUS

    raw_size = os.environ.get("VF_CAPTION_SIZE", CAPTION_SIZE_DEFAULT) or CAPTION_SIZE_DEFAULT
    try:
        size = int(raw_size)
    except (TypeError, ValueError):
        size = int(CAPTION_SIZE_DEFAULT)
    lines = caption_line_count()
    safe = caption_safe_top(int(H), size=size, lines=lines)
    limit = int(CONTENT_BOTTOM)
    if safe >= limit:
        return
    rgb = image.convert("RGB")
    try:
        bg = rgb.getpixel((int(W) // 2, 8))
        px = rgb.load()
        if px is None:
            return
        width, height = rgb.size
        hit = False
        top = max(0, int(safe))
        bottom = min(int(height), limit)
        for yy in range(top, bottom):
            for xx in range(28, width - 28, 2):
                if px[xx, yy] != bg:
                    hit = True
                    break
            if hit:
                break
        if not hit:
            return
        style = "focus" if _FOCUS.get() else "default"
        message = (
            f"{_fit_kind('caption')}: beat={_SLIDE_BEAT.get() or '?'} "
            f"lang={_SLIDE_LANG.get() or '?'} role=caption "
            f"content_bottom={limit} caption_safe_top={int(safe)} "
            f"size={size} lines={lines} style={style} "
            f"collides with caption area"
        )
        _append_fit_warning(message)
    finally:
        rgb.close()


@contextmanager
def capture_landscape_fit_warnings():
    """Collect landscape fit warnings from renders on this thread and its workers."""
    sink: list[str] = []
    _FIT_SINK_STACK.append(sink)
    token = _FIT_SINK.set(sink)
    try:
        yield sink
    finally:
        _FIT_SINK.reset(token)
        _FIT_SINK_STACK.pop()


def measure_landscape_fit(lesson, theme, code, second=None, durations=None, force: bool = False) -> None:
    """Paint each beat in memory so a reused slide folder still records fit warnings.

    Nothing is written. Pass durations to include the same staged stills a fresh
    paint would write. The faces are the ones that paint would draw.
    """
    import slides

    theme = theme or load_theme(None)
    beats = lesson.get("beats") or []
    n = len(beats)
    for i, beat in enumerate(beats, start=1):
        if str(beat.get("visual") or "") == "animated":
            continue
        painted = slides.render_beat(beat, lesson, i, n, lang_labels=code, theme=theme, second_lang=second)
        try:
            record_caption_collision(painted)
            if durations is None:
                continue
            dur = float(durations[i - 1]) if i - 1 < len(durations) else float(beat.get("seconds") or 20)
            plan = slides.stage_plan(beat, dur, force=force)
            if plan == [0]:
                continue
            for st in plan:
                staged = slides.render_beat(
                    beat, lesson, i, n, lang_labels=code, theme=theme,
                    stage=st, second_lang=second,
                )
                if staged is not None:
                    record_caption_collision(staged)
                    staged.close()
        finally:
            if painted is not None:
                painted.close()
