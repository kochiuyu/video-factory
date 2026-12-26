"""Landscape fit floors, warning capture, and sidecar cache."""

from __future__ import annotations

import json
import os
import threading

from collections.abc import Iterator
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
    from cache import atomic_write_text

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    payload = {"stamp": str(stamp), "warnings": [str(item) for item in (warnings or [])]}
    atomic_write_text(
        folder / FIT_WARNINGS_NAME,
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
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
    if sink is None:
        with _FIT_LOCK:
            if _FIT_SINK_STACK:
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


def _record_layout_collision(
    role: str | None,
    reason: str,
    lang: str | None = None,
    **fields: object,
) -> None:
    """Note a teaching-area box or painted-pixel overlap. Paint is unchanged."""
    if _fit_sink() is None:
        return
    role_name = role or "layout"
    extra = "".join(f" {key}={fields[key]}" for key in fields)
    message = (
        f"{_fit_kind('collision')}: beat={_SLIDE_BEAT.get() or '?'} "
        f"lang={lang or _SLIDE_LANG.get() or '?'} role={role_name} "
        f"reason={reason}{extra}"
    )
    _append_fit_warning(message)


def _geom_int(geom: object, name: str, default: int = 0) -> int:
    try:
        return int(getattr(geom, name))
    except (TypeError, ValueError, AttributeError):
        return int(default)


def _iter_boxes(rows: object) -> list[tuple[int, int, int, int]]:
    found: list[tuple[int, int, int, int]] = []
    if not isinstance(rows, (list, tuple)):
        return found
    for row in rows:
        if isinstance(row, (list, tuple)) and len(row) == 4 and all(
            isinstance(item, (int, float)) for item in row
        ):
            found.append((int(row[0]), int(row[1]), int(row[2]), int(row[3])))
            continue
        if isinstance(row, (list, tuple)):
            found.extend(_iter_boxes(row))
    return found


def record_table_collision(geom: object) -> None:
    """Warn when table_grid rows, cells, or the panel enter a reserved band.

    Checks the footer/stamp band, the panel against CONTENT_BOTTOM, and the
    last row against the panel. QA only: geometry and painted pixels stay the
    same.
    """
    if geom is None or _fit_sink() is None:
        return
    last_row_bottom = _geom_int(geom, "last_row_bottom")
    footer_top = _geom_int(geom, "footer_top")
    panel_bottom = _geom_int(geom, "panel_bottom")
    content_bottom = _geom_int(geom, "content_bottom")
    if last_row_bottom > footer_top:
        _record_layout_collision(
            "table_grid",
            "footer_overlap",
            last_row_bottom=last_row_bottom,
            footer_top=footer_top,
        )
    if last_row_bottom > panel_bottom:
        _record_layout_collision(
            "table_grid",
            "row_exceeds_panel",
            last_row_bottom=last_row_bottom,
            panel_bottom=panel_bottom,
        )
    if panel_bottom > content_bottom:
        _record_layout_collision(
            "table_grid",
            "panel_exceeds_content",
            panel_bottom=panel_bottom,
            content_bottom=content_bottom,
        )
    if last_row_bottom > content_bottom:
        _record_layout_collision(
            "table_grid",
            "row_exceeds_content",
            last_row_bottom=last_row_bottom,
            content_bottom=content_bottom,
        )
    boxes = []
    boxes.extend(_iter_boxes(getattr(geom, "cell_boxes", ())))
    boxes.extend(_iter_boxes(getattr(geom, "header_boxes", ())))
    boxes.extend(_iter_boxes(getattr(geom, "label_boxes", ())))
    for box in boxes:
        if box[3] > footer_top:
            _record_layout_collision(
                "table_grid",
                "box_overlaps_footer",
                box_bottom=box[3],
                footer_top=footer_top,
            )
            break
    for box in boxes:
        if box[3] > panel_bottom:
            _record_layout_collision(
                "table_grid",
                "box_exceeds_panel",
                box_bottom=box[3],
                panel_bottom=panel_bottom,
            )
            break
    for box in boxes:
        if box[3] > content_bottom:
            _record_layout_collision(
                "table_grid",
                "box_exceeds_content",
                box_bottom=box[3],
                content_bottom=content_bottom,
            )
            break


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
    rgb, owned = _as_rgb(image)
    try:
        bg = rgb.getpixel((int(W) // 2, 8))
        px = rgb.load()
        if px is None:
            return
        width, height = rgb.size
        hit = False
        top = max(0, int(safe))
        bottom = min(int(height), limit)
        left = 28
        right = width - 28
        if bottom <= top or right <= left:
            return
        # A uniform band cannot trip the every-other-pixel scan below.
        if not _band_differs_from(rgb, (left, top, right, bottom), bg):
            return
        for yy in range(top, bottom):
            for xx in range(left, right, 2):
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
        if owned:
            rgb.close()


def _rgb_tuple(value: object) -> tuple[int, int, int] | None:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        try:
            return (int(value[0]), int(value[1]), int(value[2]))
        except (TypeError, ValueError):
            return None
    return None


def _theme_rgb(theme: dict | None, key: str) -> tuple[int, int, int] | None:
    if not isinstance(theme, dict):
        return None
    return _rgb_tuple(theme.get(key))


def _caption_metrics() -> tuple[int, int, int]:
    from mux import CAPTION_SIZE_DEFAULT, caption_line_count, caption_safe_top
    from slides.spec import H

    raw_size = os.environ.get("VF_CAPTION_SIZE", CAPTION_SIZE_DEFAULT) or CAPTION_SIZE_DEFAULT
    try:
        size = int(raw_size)
    except (TypeError, ValueError):
        size = int(CAPTION_SIZE_DEFAULT)
    lines = caption_line_count()
    safe = caption_safe_top(int(H), size=size, lines=lines)
    return size, lines, int(safe)


def _chrome_colors(theme: dict | None, bg: tuple[int, int, int]) -> set[tuple[int, int, int]]:
    colors = {bg}
    for key in ("bg", "wash", "wash2"):
        rgb = _theme_rgb(theme, key)
        if rgb is not None:
            colors.add(rgb)
    return colors


def _footer_chrome_band() -> tuple[int, int]:
    from slides.spec import H

    # Lesson-title footer and beat dots sit just above the default caption chip.
    # Include a few extra rows so anti-aliased footer edges stay chrome.
    return int(H) - 140, int(H) - 90


def _near_blend(
    pixel: tuple[int, int, int],
    start: tuple[int, int, int] | None,
    end: tuple[int, int, int] | None,
    tol: int = 14,
) -> bool:
    """True when pixel sits on the anti-aliased blend between two chrome colours."""
    if start is None or end is None:
        return False
    delta = [end[i] - start[i] for i in range(3)]
    denom = sum(value * value for value in delta) or 1
    offset = [pixel[i] - start[i] for i in range(3)]
    mix = max(0.0, min(1.0, sum(offset[i] * delta[i] for i in range(3)) / denom))
    proj = tuple(int(round(start[i] + mix * delta[i])) for i in range(3))
    return max(abs(pixel[i] - proj[i]) for i in range(3)) <= int(tol)


def _as_rgb(image):
    """Return an RGB view of image. Caller closes it only when owned is True."""
    if getattr(image, "mode", None) == "RGB":
        return image, False
    return image.convert("RGB"), True


def _band_differs_from(image, box: tuple[int, int, int, int], bg: object) -> bool:
    """True when any pixel in box may differ from bg. False means a uniform match."""
    sampled = _pixel_rgb(bg)
    if sampled is None:
        return True
    crop = image.crop(box)
    converted = None
    try:
        work = crop
        if getattr(crop, "mode", None) != "RGB":
            converted = crop.convert("RGB")
            work = converted
        extrema = work.getextrema()
        if not isinstance(extrema, tuple) or len(extrema) < 3:
            return True
        for index in range(3):
            channel = extrema[index]
            if not isinstance(channel, tuple) or len(channel) < 2:
                return True
            if int(channel[0]) != sampled[index] or int(channel[1]) != sampled[index]:
                return True
        return False
    finally:
        crop.close()
        if converted is not None:
            converted.close()


def _pixel_rgb(pixel) -> tuple[int, int, int] | None:
    if isinstance(pixel, tuple) and len(pixel) >= 3:
        return (int(pixel[0]), int(pixel[1]), int(pixel[2]))
    return None


def _band_palette(image, box: tuple[int, int, int, int]) -> list[tuple[int, int, int]] | None:
    """Unique RGB colours in box, or None when the crop is too varied to summarise."""
    crop = image.crop(box)
    converted = None
    try:
        work = crop
        if getattr(crop, "mode", None) != "RGB":
            converted = crop.convert("RGB")
            work = converted
        palette = work.getcolors(maxcolors=8192)
        if palette is None:
            return None
        colors: list[tuple[int, int, int]] = []
        for _count, pixel in palette:
            rgb = _pixel_rgb(pixel)
            if rgb is not None:
                colors.append(rgb)
        return colors
    finally:
        crop.close()
        if converted is not None:
            converted.close()


def _footer_chrome_pixel(
    color: tuple[int, int, int],
    theme: dict | None,
    *,
    palette: tuple[tuple[int, int, int] | None, tuple[int, int, int] | None, tuple[int, int, int] | None, tuple[int, int, int] | None] | None = None,
) -> bool:
    if palette is not None:
        muted, gold, bg, wash = palette
    else:
        muted = _theme_rgb(theme, "muted")
        gold = _theme_rgb(theme, "gold")
        bg = _theme_rgb(theme, "bg")
        wash = _theme_rgb(theme, "wash")
    return (
        color in {muted, gold}
        or _near_blend(color, bg, muted)
        or _near_blend(color, bg, gold)
        or _near_blend(color, wash, muted)
    )


def _scan_teaching_pixels(
    image,
    *,
    top: int,
    bottom: int,
    x0: int,
    x1: int,
    chrome: set[tuple[int, int, int]],
    ignore_footer_chrome: bool,
    theme: dict | None,
) -> tuple[int, int] | None:
    rgb_image, owned = _as_rgb(image)
    try:
        width, height = rgb_image.size
        y0 = max(0, int(top))
        y1 = min(int(height), int(bottom))
        left = max(0, int(x0))
        right = min(int(width), int(x1))
        if y1 <= y0 or right <= left:
            return None
        footer_top, footer_bot = _footer_chrome_band()
        bands = [(y0, y1, False)]
        if ignore_footer_chrome:
            bands = []
            if y0 < footer_top:
                bands.append((y0, min(y1, footer_top), False))
            overlap_top = max(y0, footer_top)
            overlap_bot = min(y1, footer_bot + 1)
            if overlap_bot > overlap_top:
                bands.append((overlap_top, overlap_bot, True))
            if y1 > footer_bot + 1:
                bands.append((max(y0, footer_bot + 1), y1, False))
        footer_palette = (
            _theme_rgb(theme, "muted"),
            _theme_rgb(theme, "gold"),
            _theme_rgb(theme, "bg"),
            _theme_rgb(theme, "wash"),
        ) if ignore_footer_chrome else None
        for band_top, band_bot, footer_band in bands:
            if band_bot <= band_top:
                continue
            palette = _band_palette(rgb_image, (left, band_top, right, band_bot))
            if palette is None:
                px = rgb_image.load()
                if px is None:
                    return None
                for yy in range(band_top, band_bot):
                    for xx in range(left, right, 2):
                        rgb_color = _pixel_rgb(px[xx, yy])
                        if rgb_color is None or rgb_color in chrome:
                            continue
                        if footer_band and _footer_chrome_pixel(rgb_color, theme, palette=footer_palette):
                            continue
                        return xx, yy
                continue
            if any(
                color not in chrome and not (footer_band and _footer_chrome_pixel(color, theme, palette=footer_palette))
                for color in palette
            ):
                return left, band_top
        return None
    finally:
        if owned:
            rgb_image.close()


def record_painted_collision(image, theme: dict | None = None) -> None:
    """Warn when teaching pixels enter the caption band.

    Captions are active on the finished video. Default chips sit below
    CONTENT_BOTTOM; raised chips lift into the teaching area. Decoration
    wash, side bars, and the lesson-title footer are ignored. QA only.
    """
    if image is None or _fit_sink() is None:
        return
    from slides.spec import CONTENT_BOTTOM, H, W

    _size, _lines, safe = _caption_metrics()
    rgb, owned = _as_rgb(image)
    try:
        bg_pixel = rgb.getpixel((int(W) // 2, 8))
        sampled = _pixel_rgb(bg_pixel)
        bg = sampled if sampled is not None else (0, 0, 0)
        chrome = _chrome_colors(theme, bg)
        # Teaching overflow into a raised chip, then any teaching paint that
        # crosses the caption-safe top even when the chip sits in the footer band.
        hit = _scan_teaching_pixels(
            rgb,
            top=safe,
            bottom=int(H),
            x0=28,
            x1=int(W) - 28,
            chrome=chrome,
            ignore_footer_chrome=True,
            theme=theme,
        )
    finally:
        if owned:
            rgb.close()
    if hit is None:
        return
    _record_layout_collision(
        "caption",
        "caption_bleed",
        caption_safe_top=int(safe),
        content_bottom=int(CONTENT_BOTTOM),
        hit_x=hit[0],
        hit_y=hit[1],
    )


def record_table_paint_collision(image, geom: object, theme: dict | None = None) -> None:
    """Warn when painted table cells or the navy panel enter a reserved band."""
    if image is None or geom is None or _fit_sink() is None:
        return
    from slides.spec import CONTENT_BOTTOM, W

    white = _theme_rgb(theme, "white") or (255, 255, 255)
    navy = _theme_rgb(theme, "navy")
    footer_top = _geom_int(geom, "footer_top")
    panel_bottom = _geom_int(geom, "panel_bottom")
    content_bottom = _geom_int(geom, "content_bottom", int(CONTENT_BOTTOM))
    grid_left = _geom_int(geom, "grid_left", 64)
    grid_right = _geom_int(geom, "grid_right", int(W) - 64)
    _size, _lines, safe = _caption_metrics()

    rgb, owned = _as_rgb(image)
    try:
        width, height = rgb.size

        def _palette_matches(box: tuple[int, int, int, int], wants: set[tuple[int, int, int]]) -> set[tuple[int, int, int]]:
            x0, y0, x1, y1 = box
            if x1 <= x0 or y1 <= y0 or not wants:
                return set()
            palette = _band_palette(rgb, box)
            if palette is None:
                px = rgb.load()
                if px is None:
                    return set()
                found: set[tuple[int, int, int]] = set()
                for yy in range(max(0, y0), min(height, y1)):
                    for xx in range(max(0, x0), min(width, x1), 2):
                        color = _pixel_rgb(px[xx, yy])
                        if color in wants:
                            assert color is not None
                            found.add(color)
                            if len(found) == len(wants):
                                return found
                return found
            return wants.intersection(palette)

        footer_box = (
            max(0, grid_left),
            max(0, footer_top),
            min(width, grid_right),
            min(height, max(footer_top, panel_bottom)),
        )
        if _palette_matches(footer_box, {white}):
            _record_layout_collision(
                "table_grid",
                "painted_footer_overlap",
                footer_top=footer_top,
                hit_y=footer_top,
            )
        below_box = (64, min(height, content_bottom + 1), min(width, int(W) - 64), height)
        below_wants = {white}
        if navy is not None:
            below_wants.add(navy)
        below_hits = _palette_matches(below_box, below_wants)
        if white in below_hits:
            _record_layout_collision(
                "table_grid",
                "painted_exceeds_content",
                content_bottom=content_bottom,
                hit_y=content_bottom + 1,
            )
        if navy is not None and navy in below_hits:
            _record_layout_collision(
                "table_grid",
                "painted_panel_exceeds_content",
                content_bottom=content_bottom,
                hit_y=content_bottom + 1,
            )
        caption_box = (64, max(0, int(safe)), min(width, int(W) - 64), height)
        if _palette_matches(caption_box, below_wants):
            _record_layout_collision(
                "table_grid",
                "painted_caption_bleed",
                caption_safe_top=int(safe),
                hit_y=int(safe),
            )
    finally:
        if owned:
            rgb.close()


@contextmanager
def capture_landscape_fit_warnings() -> Iterator[list[str]]:
    """Collect landscape fit warnings from renders on this thread and its workers."""
    sink: list[str] = []
    with _FIT_LOCK:
        _FIT_SINK_STACK.append(sink)
    token = _FIT_SINK.set(sink)
    try:
        yield sink
    finally:
        _FIT_SINK.reset(token)
        with _FIT_LOCK:
            for idx in range(len(_FIT_SINK_STACK) - 1, -1, -1):
                if _FIT_SINK_STACK[idx] is sink:
                    del _FIT_SINK_STACK[idx]
                    break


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
                    staged.close()
        finally:
            if painted is not None:
                painted.close()
