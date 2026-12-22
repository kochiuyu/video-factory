"""Offline animated layout and caption-safe probe.

Validates animated scene specs against 16:9 and 9:16 frames without rendering
Manim movies. Importing this module does not import Manim.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

LANDSCAPE_FRAME = (1920, 1080)
PORTRAIT_FRAME = (1080, 1920)
DEFAULT_FRAMES = (LANDSCAPE_FRAME, PORTRAIT_FRAME)
DEFAULT_LANGS = ("en", "zh", "zh_hk")

# Same caption-safe box ``anim.primitives._safe_limits`` uses, in Manim units.
_FRAME_HEIGHT = 8.0
_SIDE = 0.4
_TOP_PAD = 0.28
_CAPTION_GAP = 0.12
# settle() / _place_shape() may shrink a picture. Below this, labels miss the floor.
_MIN_FIT_SCALE = 0.55


def _as_frame(frame: tuple[int, int] | list[int] | None) -> tuple[int, int]:
    if frame is None:
        return LANDSCAPE_FRAME
    width, height = int(frame[0]), int(frame[1])
    return width, height


def frame_geometry(frame: tuple[int, int] | list[int] | None = None) -> dict[str, Any]:
    """Caption-safe teaching box for one pixel frame. Does not import Manim."""
    from mux import caption_safe_top

    width, height = _as_frame(frame)
    portrait = height > width
    fw = _FRAME_HEIGHT * width / float(max(height, 1))
    fh = _FRAME_HEIGHT
    safe_px = int(caption_safe_top(height))
    bottom = fh / 2 - (safe_px / float(max(height, 1))) * fh + _CAPTION_GAP
    top = fh / 2 - _TOP_PAD
    left = -fw / 2 + _SIDE
    right = fw / 2 - _SIDE
    return {
        "width": width,
        "height": height,
        "portrait": portrait,
        "frame_width": fw,
        "frame_height": fh,
        "caption_safe_top": safe_px,
        "left": left,
        "right": right,
        "bottom": bottom,
        "top": top,
        "safe_width": right - left,
        "safe_height": top - bottom,
        "caption_band": height - safe_px,
    }


def _fit_scale(est_w: float, est_h: float, box: dict[str, Any]) -> float:
    safe_w = float(box["safe_width"])
    safe_h = float(box["safe_height"])
    scale = 1.0
    if est_w > safe_w > 0:
        scale = min(scale, safe_w / est_w)
    if est_h > safe_h > 0:
        scale = min(scale, safe_h / est_h)
    return scale


def _count_objects_extent(count: int, mode: str) -> tuple[float, float]:
    if mode == "zero" or count <= 0:
        # Tray is 5.4 wide. Portrait settle() scales it into the safe width.
        return (5.4, 3.4)
    radius = 0.34 if count >= 10 else 0.30
    dx = radius * 2 + 0.24
    cols = min(5, count)
    rows_n = max(1, (count + cols - 1) // cols)
    width = dx * max(cols - 1, 0) + radius * 2 + 0.9
    height = dx * max(rows_n - 1, 0) + radius * 2 + 0.85 + 1.4
    return (width, height)


def _number_blocks_extent(count: int, portrait: bool) -> tuple[float, float]:
    count = max(0, int(count))
    ten_thousands = count // 10000
    thousands = (count // 1000) % 10
    hundreds = (count // 100) % 10
    tens = (count // 10) % 10
    ones = count % 10
    cards = max(ten_thousands, thousands, 1)
    if portrait:
        cols = min(5, cards) if cards > 5 else cards
        rows = max(1, (cards + cols - 1) // cols)
        width = 0.72 * cols + 0.12 * max(cols - 1, 0) + 1.2
        height = 0.9 * rows + 0.55 * (1 if hundreds or tens or ones else 0) + 1.6
    else:
        width = 0.72 * cards + 0.12 * max(cards - 1, 0) + 1.6
        height = 2.4
    if hundreds:
        width = max(width, 1.8)
        height += 0.4
    return (width, height)


def _shape_line_extent(part: str, n: int, portrait: bool) -> tuple[float, float]:
    part = str(part or "marks")
    n = max(1, int(n or 3))
    if part == "marks":
        if portrait:
            return (1.2, 0.55 * n + 0.9)
        return (0.55 * n + 0.9, 1.4)
    if part == "lines":
        # Straight and curved strokes are about 3.2 units wide.
        if portrait:
            return (3.4, 3.6)
        return (7.4, 2.2)
    if part == "links":
        return (3.6, 3.2) if portrait else (5.2, 2.6)
    # routes: two points, a straight stroke, and a curve.
    if portrait:
        return (2.4, 3.4)
    return (3.0, 2.4)


def estimate_scene_extent(spec: dict, frame: tuple[int, int] | list[int]) -> tuple[float, float]:
    """Conservative picture size in Manim units for one scene spec and frame."""
    from scene_registry import group_columns, ordinal_columns, track_columns

    width, height = _as_frame(frame)
    portrait = height > width
    scene = str((spec or {}).get("scene") or "")
    labels = spec.get("labels") if isinstance(spec.get("labels"), dict) else {}
    params = spec if isinstance(spec, dict) else {}

    if scene == "count_objects":
        count = int(params.get("count") or labels.get("count") or 0)
        mode = str(params.get("mode") or labels.get("mode") or "count")
        return _count_objects_extent(count, mode)
    if scene == "number_blocks":
        count = int(params.get("count") or labels.get("count") or 0)
        return _number_blocks_extent(count, portrait)
    if scene == "number_track":
        low = int(params.get("low") or labels.get("low") or 0)
        high = int(params.get("high") or labels.get("high") or 20)
        span = max(1, high - low + 1)
        cols = track_columns(span, width, height)
        rows = max(1, (span + cols - 1) // cols)
        cell = 0.46
        return (cols * cell + 0.8, rows * cell + 1.6)
    if scene == "ordinal_row":
        n = int(params.get("n") or labels.get("n") or 1)
        cols = ordinal_columns(n, width, height, one_row=bool(params.get("one_row")))
        rows = max(1, (n + cols - 1) // cols)
        return (cols * 0.7 + 0.6, rows * 0.9 + 1.4)
    if scene == "equal_groups":
        boxes = int(params.get("groups") or labels.get("groups") or 1)
        size = int(params.get("each") or labels.get("each") or 1)
        cols = group_columns(boxes, size, portrait)
        rows = max(1, (boxes + cols - 1) // cols)
        return (cols * 1.4 + 0.6, rows * 1.6 + 1.2)
    if scene == "shape_line":
        part = str(params.get("part") or labels.get("part") or "marks")
        n = int(params.get("n") or labels.get("n") or 3)
        return _shape_line_extent(part, n, portrait)
    if scene == "ten_and_ones":
        count = int(params.get("count") or labels.get("count") or 10)
        if count >= 20 and portrait:
            return (3.2, 5.4)
        if count >= 20:
            return (7.2, 3.2)
        extras = max(0, count - 10)
        if portrait and extras:
            return (3.4, 4.6)
        return (4.8 + 0.72 * extras, 3.2)
    if scene == "lesson_takeaway":
        from .takeaway import takeaway_grid

        n = 3
        cues = labels.get("cues") or params.get("cues")
        if isinstance(cues, list) and cues:
            n = len(cues)
        grid = takeaway_grid(width, height, n)
        safe_w = float(grid["right"]) - float(grid["left"])
        rows_h = float(grid["rows_top"]) - float(grid["rows_bottom"])
        return (safe_w, rows_h + float(grid["heading_h"]))
    if scene == "lesson_hook":
        return (3.6, 3.2) if portrait else (5.0, 3.0)
    # Other scenes settle into the caption-safe box. Use a modest default.
    return (3.8, 3.2) if portrait else (6.0, 3.4)


def _speech_lines(beat: dict, lang: str, steps: int) -> list[str]:
    suffix = {"en": "en", "zh": "zh", "zh_hk": "zh_hk"}.get(lang, "en")
    lines = []
    for index in range(1, max(1, int(steps)) + 1):
        text = str(beat.get(f"s{index}_{suffix}") or "").strip()
        if text:
            lines.append(text)
    return lines


def probe_beat(
    beat: dict,
    lang: str = "en",
    frame: tuple[int, int] | list[int] | None = None,
) -> list[str]:
    """Problems for one animated beat on one frame. Empty means caption-safe."""
    from mux import caption_line_count, caption_pages
    from scene_registry import label_lang, scene_problems, scene_spec, step_count

    problems: list[str] = []
    if str((beat or {}).get("visual") or "") != "animated":
        return problems
    width, height = _as_frame(frame)
    beat_id = str(beat.get("id") or beat.get("scene") or "?")
    where = f"{beat_id} {width}x{height} {label_lang(lang)}"

    if width <= 0 or height <= 0:
        problems.append(f"{where}: frame size must be positive.")
        return problems
    ratio = width / float(height)
    landscape = abs(ratio - 16 / 9) < 0.02
    portrait = abs(ratio - 9 / 16) < 0.02
    if not landscape and not portrait:
        problems.append(f"{where}: animated frames must be 16:9 or 9:16.")

    box = frame_geometry((width, height))
    if box["caption_safe_top"] <= 0 or box["caption_safe_top"] >= height:
        problems.append(f"{where}: caption-safe top {box['caption_safe_top']} is outside the frame.")
    if box["safe_width"] <= 0.5 or box["safe_height"] <= 0.5:
        problems.append(
            f"{where}: caption-safe teaching box is too small "
            f"({box['safe_width']:.2f} x {box['safe_height']:.2f})."
        )
    if box["caption_band"] < 48:
        problems.append(f"{where}: caption band is only {box['caption_band']} px.")

    spec_problems = scene_problems(beat)
    for row in spec_problems:
        problems.append(f"{where}: {row}")
    if spec_problems:
        return problems

    spec = scene_spec(beat, lang)
    labels = spec.get("labels") if isinstance(spec.get("labels"), dict) else {}
    if not labels:
        problems.append(f"{where}: scene spec has no labels.")
    steps = step_count(beat)
    if steps < 1:
        problems.append(f"{where}: animated scene needs at least one step.")

    est_w, est_h = estimate_scene_extent(spec, (width, height))
    scale = _fit_scale(est_w, est_h, box)
    if scale < _MIN_FIT_SCALE:
        problems.append(
            f"{where}: estimated picture {est_w:.2f}x{est_h:.2f} fits at scale "
            f"{scale:.2f}, below {_MIN_FIT_SCALE:.2f}."
        )

    max_lines = caption_line_count()
    for text in _speech_lines(beat, label_lang(lang), steps):
        pages = caption_pages(text, frame_size=(width, height))
        if not pages:
            problems.append(f"{where}: caption wrap produced no cards.")
            continue
        for page in pages:
            lines = [line for line in str(page).split("\n") if line.strip()]
            if len(lines) > max_lines:
                problems.append(
                    f"{where}: caption card has {len(lines)} lines, max {max_lines}."
                )
    return problems


def probe_lesson(
    lesson: dict,
    frames: tuple[tuple[int, int], ...] | list[tuple[int, int]] | None = None,
    langs: tuple[str, ...] | list[str] | None = None,
) -> list[str]:
    """Problems for every animated beat on each frame and language."""
    frames = tuple(frames) if frames is not None else DEFAULT_FRAMES
    langs = tuple(langs) if langs is not None else DEFAULT_LANGS
    problems: list[str] = []
    beats = lesson.get("beats") if isinstance(lesson, dict) else None
    if not isinstance(beats, list):
        return ["lesson has no beats."]
    animated = [beat for beat in beats if isinstance(beat, dict) and beat.get("visual") == "animated"]
    if not animated:
        return problems
    for frame in frames:
        box = frame_geometry(frame)
        if box["safe_height"] <= 0:
            problems.append(f"{frame[0]}x{frame[1]}: caption-safe teaching height is empty.")
        for lang in langs:
            for beat in animated:
                problems.extend(probe_beat(beat, lang, frame))
    return problems


def probe_lesson_path(
    path: str | Path,
    frames: tuple[tuple[int, int], ...] | list[tuple[int, int]] | None = None,
    langs: tuple[str, ...] | list[str] | None = None,
) -> list[str]:
    """Load a lesson YAML and run :func:`probe_lesson`."""
    from validate import load_lesson

    lesson = load_lesson(Path(path))
    found = probe_lesson(lesson, frames=frames, langs=langs)
    lesson_id = str(lesson.get("id") or Path(path).stem)
    return [f"{lesson_id}: {row}" if not row.startswith(f"{lesson_id}:") else row for row in found]
