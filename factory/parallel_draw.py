"""Parallel lines, a sliding set square, and labelled quadrilaterals.

Manim is imported only when a picture is built. Drawing sizes are not spoken.
Side-length labels come from the lesson, because a diagram may be not to scale.
"""

from __future__ import annotations

import math
from typing import Any

NAVY = "#0B1F3A"
GOLD = "#E0A83A"
# Deeper gold for "?" and Meet / 相交 so the words stay readable on cream.
GOLD_TEXT = "#9A7209"
GREEN = "#1F8A4C"
CREAM = "#F4E2B0"
INK = "#143024"

_SIDE_NAMES = ("AB", "BC", "CD", "DA")
_PAIR_SIDES = {
    "AB-CD": (0, 2),
    "BC-DA": (1, 3),
}


def _pt(x: float, y: float) -> tuple[float, float, float]:
    return (float(x), float(y), 0.0)


def _as_xy(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    try:
        return (float(value[0]), float(value[1]))
    except (TypeError, ValueError):
        return None


def parse_segment(value: Any) -> tuple[tuple[float, float], tuple[float, float]] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    start, end = _as_xy(value[0]), _as_xy(value[1])
    if start is None or end is None:
        return None
    if math.hypot(end[0] - start[0], end[1] - start[1]) < 1e-6:
        return None
    return start, end


def parse_quad(value: Any) -> list[tuple[float, float]] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    points = [_as_xy(item) for item in value]
    if any(point is None for point in points):
        return None
    found = [point for point in points if point is not None]
    for i, left in enumerate(found):
        for right in found[i + 1 :]:
            if math.hypot(left[0] - right[0], left[1] - right[1]) < 1e-6:
                return None
    return found


def parse_line_pair(beat: dict) -> tuple[Any, Any] | None:
    points = beat.get("points")
    if isinstance(points, (list, tuple)) and len(points) == 2:
        first, second = parse_segment(points[0]), parse_segment(points[1])
        if first and second:
            return first, second
    first, second = parse_segment(beat.get("a")), parse_segment(beat.get("b"))
    if first and second:
        return first, second
    return None


def _dir(start: tuple[float, float], end: tuple[float, float]) -> tuple[float, float]:
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy) or 1.0
    return dx / length, dy / length


def _canonical_dir(start: tuple[float, float], end: tuple[float, float]) -> tuple[float, float]:
    """Point a parallel pair the same way: dx > 0, or dy > 0 when the side is vertical."""
    ux, uy = _dir(start, end)
    if abs(ux) < 1e-9:
        if uy < 0:
            return -ux, -uy
    elif ux < 0:
        return -ux, -uy
    return ux, uy


def _along_point(start, end, along: float) -> tuple[float, float]:
    return (
        start[0] + (end[0] - start[0]) * along,
        start[1] + (end[1] - start[1]) * along,
    )


def _cross(ax: float, ay: float, bx: float, by: float) -> float:
    return ax * by - ay * bx


def segments_parallel(first: Any, second: Any) -> bool:
    a1, a2 = first
    b1, b2 = second
    return abs(_cross(a2[0] - a1[0], a2[1] - a1[1], b2[0] - b1[0], b2[1] - b1[1])) < 1e-6


def line_intersection(first: Any, second: Any) -> tuple[float, float] | None:
    a1, a2 = first
    b1, b2 = second
    den = _cross(a2[0] - a1[0], a2[1] - a1[1], b2[0] - b1[0], b2[1] - b1[1])
    if abs(den) < 1e-9:
        return None
    t = _cross(b1[0] - a1[0], b1[1] - a1[1], b2[0] - b1[0], b2[1] - b1[1]) / den
    return (a1[0] + t * (a2[0] - a1[0]), a1[1] + t * (a2[1] - a1[1]))


def _extend(start: tuple[float, float], end: tuple[float, float], extra: float) -> tuple[tuple[float, float], tuple[float, float]]:
    ux, uy = _dir(start, end)
    return (start[0] - ux * extra, start[1] - uy * extra), (end[0] + ux * extra, end[1] + uy * extra)


def _perp_foot(point: tuple[float, float], start: tuple[float, float], end: tuple[float, float]) -> tuple[float, float]:
    ux, uy = _dir(start, end)
    vx, vy = point[0] - start[0], point[1] - start[1]
    t = vx * ux + vy * uy
    return (start[0] + ux * t, start[1] + uy * t)


def _room_box() -> tuple[float, float]:
    try:
        from manim import config

        from mux import caption_safe_top

        fw = float(config.frame_width or 14.0)
        fh = float(config.frame_height or 8.0)
        ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
        pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
    except Exception:
        return 6.0, 3.6
    safe_px = caption_safe_top(ph)
    bottom = fh / 2 - (safe_px / float(ph)) * fh + 0.12
    top = fh / 2 - 0.28
    unit = ph / max(fh, 0.1)
    title_h = (58.0 if ph > pw else 52.0) / unit
    room_h = max(1.6, top - title_h - 0.32 - bottom)
    cap = max(2.0, (fw - 0.8) * 0.90)
    return cap * 0.96, room_h * 0.94


def _fit_points(points: list[tuple[float, float]], pad: float) -> list[tuple[float, float]]:
    cap, room = _room_box()
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    width = max(max_x - min_x, 0.4)
    height = max(max_y - min_y, 0.4)
    scale = min((cap - 2 * pad) / width, (room - 2 * pad) / height)
    cx, cy = (min_x + max_x) / 2.0, (min_y + max_y) / 2.0
    return [((x - cx) * scale, (y - cy) * scale) for x, y in points]


def _line(start, end, color=NAVY, width=8):
    from manim import Line

    return Line(_pt(*start), _pt(*end), color=color, stroke_width=width)


def _dash(start, end, color=GOLD, width=7):
    from manim import DashedLine

    return DashedLine(_pt(*start), _pt(*end), color=color, stroke_width=width, dash_length=0.12)


def _dot(point, radius=0.07, color=GREEN):
    from manim import Circle

    mob = Circle(radius=radius, stroke_color=NAVY, stroke_width=3, fill_color=color, fill_opacity=1)
    mob.move_to(_pt(*point))
    mob.set_z_index(5)
    return mob


def _word(write, text: str, floor: float, color: str = NAVY):
    mob = write(str(text))
    height = float(mob.height)
    if floor > 0 and height > 0 and height < floor:
        mob.scale(floor / height)
    mob.set_color(color)
    mob.set_z_index(8)
    return mob


def _square_mark(origin, ax, ay, bx, by, size: float):
    from manim import Polygon, VGroup

    o = _pt(*origin)
    p = _pt(origin[0] + ax * size, origin[1] + ay * size)
    q = _pt(origin[0] + bx * size, origin[1] + by * size)
    r = _pt(p[0] + bx * size, p[1] + by * size)
    poly = Polygon(o, p, r, q, color=GOLD, stroke_width=4, fill_color=CREAM, fill_opacity=0.95)
    group = VGroup(poly)
    group.set_z_index(4)
    return group


def _gap_mark(start, end, along: float, length: float):
    ux, uy = _dir(start, end)
    px, py = -uy, ux
    mid = (start[0] + (end[0] - start[0]) * along, start[1] + (end[1] - start[1]) * along)
    a = (mid[0] - px * length / 2.0, mid[1] - py * length / 2.0)
    b = (mid[0] + px * length / 2.0, mid[1] + py * length / 2.0)
    mark = _line(a, b, GREEN, 7)
    mark.set_z_index(4)
    return mark


def _arrow_marks(
    start,
    end,
    count: int,
    outward: tuple[float, float],
    along: float = 0.5,
    direction: tuple[float, float] | None = None,
):
    from manim import Polygon, VGroup

    # Chevron heading is independent of the walk along the side, so opposite
    # parallel edges can share one canonical direction.
    hx, hy = direction if direction is not None else _dir(start, end)
    ax, ay = _dir(start, end)
    px, py = _along_point(start, end, along)
    mx = px + outward[0]
    my = py + outward[1]
    marks = VGroup()
    span = 0.11
    for index in range(count):
        shift = (index - (count - 1) / 2.0) * 0.16
        cx, cy = mx + ax * shift, my + ay * shift
        tip = _pt(cx + hx * span, cy + hy * span)
        left = _pt(cx - hx * span * 0.55 - hy * span * 0.7, cy - hy * span * 0.55 + hx * span * 0.7)
        right = _pt(cx - hx * span * 0.55 + hy * span * 0.7, cy - hy * span * 0.55 - hx * span * 0.7)
        chevron = Polygon(tip, left, right, color=GOLD, stroke_width=3, fill_color=GOLD, fill_opacity=1)
        marks.add(chevron)
    marks.set_z_index(5)
    marks.vf_dir = (hx, hy)
    marks.vf_along = along
    return marks


def _tick_marks(start, end, count: int, outward: tuple[float, float], along: float = 0.5):
    from manim import VGroup

    ux, uy = _dir(start, end)
    px, py = -uy, ux
    ax, ay = _along_point(start, end, along)
    mx = ax + outward[0] * 0.35
    my = ay + outward[1] * 0.35
    marks = VGroup()
    for index in range(count):
        shift = (index - (count - 1) / 2.0) * 0.10
        cx, cy = mx + ux * shift, my + uy * shift
        marks.add(_line((cx - px * 0.10, cy - py * 0.10), (cx + px * 0.10, cy + py * 0.10), GREEN, 6))
    marks.set_z_index(5)
    marks.vf_along = along
    return marks


def _setsquare(leg: float):
    from manim import Polygon, VGroup

    corner = _pt(0, 0)
    along = _pt(leg, 0)
    up = _pt(0, leg)
    tri = Polygon(corner, along, up, color=NAVY, stroke_width=5, fill_color="#D7E4F2", fill_opacity=0.92)
    mark = _square_mark((0, 0), 1, 0, 0, 1, leg * 0.22)
    group = VGroup(tri, mark)
    group.set_z_index(3)
    return group


def _ruler(width: float):
    from manim import Rectangle

    bar = Rectangle(
        width=width,
        height=0.20,
        stroke_color=NAVY,
        stroke_width=4,
        fill_color=GOLD,
        fill_opacity=0.88,
    )
    bar.set_z_index(2)
    return bar


def _overlap(left, right, pad: float = 0.08) -> bool:
    return not (
        float(left.get_right()[0]) < float(right.get_left()[0]) - pad
        or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
        or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
        or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
    )


def _blank_picture():
    from manim import VGroup

    picture = VGroup()
    picture.vf_mid = []
    picture.vf_later = []
    picture.vf_fade = []
    picture.vf_labels = []
    picture.vf_lines = []
    picture.vf_slide = None
    picture.vf_slide_frac = 0.0
    picture.vf_line = None
    picture.vf_letters = []
    picture.vf_gaps = []
    picture.vf_meet = None
    picture.vf_tool = None
    picture.vf_ruler = None
    picture.vf_marks = []
    picture.vf_arrows = []
    picture.vf_ticks = []
    picture.vf_sides = []
    picture.vf_parallel = False
    picture.vf_mode = ""
    return picture


def lines_picture(labels: dict, write, floor: float):
    from manim import VGroup

    pair = (labels.get("first"), labels.get("second"))
    first = parse_segment(pair[0]) if pair[0] is not None else None
    second = parse_segment(pair[1]) if pair[1] is not None else None
    if first is None or second is None:
        first = ((0.0, 0.0), (4.0, 0.0))
        second = ((0.0, 1.4), (4.0, 1.4))
    parallel = segments_parallel(first, second)
    meet = None if parallel else line_intersection(first, second)
    short = bool(labels.get("short", True))
    extras = []
    for start, end in (first, second):
        extras.extend([start, end])
        if short:
            long_a, long_b = _extend(start, end, math.hypot(end[0] - start[0], end[1] - start[1]) * 0.55)
            extras.extend([long_a, long_b])
    if meet is not None:
        extras.append(meet)
        extras.append((meet[0], meet[1] + 1.15))
    else:
        low = min(point[1] for point in extras)
        extras.append((0.0, low - 1.05))
    portrait = False
    try:
        from manim import config

        portrait = int(config.pixel_height or 0) > int(config.pixel_width or 0)
    except Exception:
        portrait = False
    fitted = _fit_points(extras, 0.24 if portrait else 0.42)
    if short:
        a1, a2, a3, a4, b1, b2, b3, b4 = fitted[:8]
        meet_fit = fitted[8] if meet is not None else None
    else:
        a1, a2, b1, b2 = fitted[:4]
        a3, a4, b3, b4 = a1, a2, b1, b2
        meet_fit = fitted[4] if meet is not None else None
    picture = _blank_picture()
    picture.vf_mode = "lines"
    picture.vf_parallel = parallel
    line_a = _line(a1, a2, NAVY, 9)
    line_b = _line(b1, b2, NAVY, 9)
    picture.add(line_a, line_b)
    picture.vf_lines = [line_a, line_b]
    if short:
        dashes = VGroup(
            _dash(a3, a1),
            _dash(a2, a4),
            _dash(b3, b1),
            _dash(b2, b4),
        )
        picture.add(dashes)
        picture.vf_mid = [dashes]
    later = VGroup()
    if parallel:
        gap = math.hypot(
            ((b1[0] + b2[0]) / 2.0) - _perp_foot(((b1[0] + b2[0]) / 2.0, (b1[1] + b2[1]) / 2.0), a1, a2)[0],
            ((b1[1] + b2[1]) / 2.0) - _perp_foot(((b1[0] + b2[0]) / 2.0, (b1[1] + b2[1]) / 2.0), a1, a2)[1],
        )
        gap = max(0.35, min(gap, 1.4))
        marks = VGroup()
        for along in (0.28, 0.50, 0.72):
            start = (a1[0] + (a2[0] - a1[0]) * along, a1[1] + (a2[1] - a1[1]) * along)
            foot = _perp_foot(start, b1, b2)
            marks.add(_line(start, foot, GREEN, 6))
            marks.add(_square_mark(start, *_dir(a1, a2), *_dir(start, foot), 0.12))
        later.add(marks)
        picture.vf_gaps = list(marks)
        note = _word(write, labels.get("same_gap") or "Same gap", floor, GREEN)
        low = min(a1[1], a2[1], b1[1], b2[1], a3[1], a4[1], b3[1], b4[1])
        note.move_to(_pt(0.0, low - 0.38 - float(note.height) / 2.0))
        later.add(note)
        picture.vf_labels.append(note)
    else:
        target = meet_fit or ((a2[0] + b2[0]) / 2.0, (a2[1] + b2[1]) / 2.0)
        ring = _dot(target, 0.09, GOLD)
        later.add(ring)
        picture.vf_meet = ring
        note = _word(write, labels.get("meet") or "Meet", floor, GOLD_TEXT)
        # Sit the word off both lines, above the meeting point.
        note.move_to(_pt(target[0], target[1] + 0.72 + float(note.height) / 2.0))
        later.add(note)
        picture.vf_labels.append(note)
    picture.add(later)
    picture.vf_later = [later]
    return picture


def slide_picture(labels: dict, write, floor: float):
    from manim import VGroup

    picture = _blank_picture()
    picture.vf_mode = "slide"
    sloping = bool(labels.get("slope"))
    cap, room = _room_box()
    span = min(cap * 0.78, 5.4 if cap > 5 else cap * 0.82)
    rise = 0.55 if sloping else 0.0
    base_y = -min(0.55, room * 0.18)
    left = (-span / 2.0, base_y)
    right = (span / 2.0, base_y + rise)
    first = _line(left, right, NAVY, 9)
    picture.add(first)
    picture.vf_lines = [first]
    ux, uy = _dir(left, right)
    px, py = -uy, ux
    ruler = _ruler(span * 0.92)
    ruler.rotate(math.atan2(uy, ux))
    ruler.move_to(_pt((left[0] + right[0]) / 2.0 - px * 0.42, (left[1] + right[1]) / 2.0 - py * 0.42))
    picture.add(ruler)
    picture.vf_ruler = ruler
    tool = _setsquare(min(1.15, span * 0.28))
    tool.rotate(math.atan2(uy, ux))
    start_shift = -span * 0.22
    tool.move_to(_pt(
        (left[0] + right[0]) / 2.0 + ux * start_shift + px * 0.02,
        (left[1] + right[1]) / 2.0 + uy * start_shift + py * 0.02,
    ))
    picture.add(tool)
    picture.vf_tool = tool
    picture.vf_slide = tool
    picture.vf_slide_frac = 0.0
    picture.vf_line = first
    gap = min(1.15, room * 0.28)
    second_left = (left[0] + px * gap, left[1] + py * gap)
    second_right = (right[0] + px * gap, right[1] + py * gap)
    second = _line(second_left, second_right, NAVY, 9)
    picture.add(second)
    picture.vf_lines.append(second)
    picture.vf_mid = [second]
    marks = VGroup()
    for along in (0.32, 0.68):
        a = (left[0] + (right[0] - left[0]) * along, left[1] + (right[1] - left[1]) * along)
        b = (second_left[0] + (second_right[0] - second_left[0]) * along, second_left[1] + (second_right[1] - second_left[1]) * along)
        marks.add(_line(a, b, GREEN, 6))
        marks.add(_square_mark(a, ux, uy, px, py, 0.12))
    picture.add(marks)
    picture.vf_later = [marks]
    picture.vf_gaps = list(marks)
    note = _word(write, labels.get("fixed") or "Fixed ruler", floor, NAVY)
    note.next_to(ruler, (0, -1, 0), buff=0.16)
    picture.add(note)
    picture.vf_labels.append(note)
    return picture


def _pair_list(value: Any) -> list[str]:
    if value in (None, "", False):
        return []
    if value in (True, "both", "true"):
        return ["AB-CD", "BC-DA"]
    if isinstance(value, str):
        token = value.strip().upper().replace("_", "-")
        if token in _PAIR_SIDES:
            return [token]
        if token in {"BOTH", "TRUE"}:
            return ["AB-CD", "BC-DA"]
        return []
    if isinstance(value, (list, tuple)):
        found = []
        for item in value:
            found.extend(_pair_list(item))
        return found
    return []


def quad_picture(labels: dict, write, floor: float):
    from manim import Polygon, VGroup

    raw = parse_quad(labels.get("points")) or [(0.0, 0.0), (4.0, 0.0), (5.2, 2.2), (1.2, 2.2)]
    portrait = False
    try:
        from manim import config

        portrait = int(config.pixel_height or 0) > int(config.pixel_width or 0)
    except Exception:
        portrait = False
    fitted = _fit_points(raw, 0.28 if portrait else 0.72)
    if portrait:
        letter_off_scale = 1.15
        label_off_scale = 2.15
    else:
        letter_off_scale = 1.45
        label_off_scale = 2.70
    picture = _blank_picture()
    picture.vf_mode = "quad"
    fill = Polygon(*[_pt(*point) for point in fitted], color=NAVY, stroke_width=8, fill_color="#EAF1F8", fill_opacity=0.55)
    picture.add(fill)
    sides = []
    for index in range(4):
        start, end = fitted[index], fitted[(index + 1) % 4]
        side = _line(start, end, NAVY, 8)
        sides.append(side)
        picture.add(side)
    picture.vf_lines = sides
    picture.vf_sides = sides
    cx = sum(p[0] for p in fitted) / 4.0
    cy = sum(p[1] for p in fitted) / 4.0
    letter_off = max(0.58 if portrait else 0.70, floor * letter_off_scale)
    mark_off = max(0.18 if portrait else 0.20, floor * 0.36)
    label_off = max(1.10 if portrait else 1.42, floor * label_off_scale)
    letters = []
    for name, point in zip("ABCD", fitted):
        ox, oy = point[0] - cx, point[1] - cy
        length = math.hypot(ox, oy) or 1.0
        label = _word(write, name, floor, NAVY)
        label.move_to(_pt(point[0] + ox / length * letter_off, point[1] + oy / length * letter_off))
        letters.append(label)
        picture.add(label)
        picture.vf_labels.append(label)
    picture.vf_letters = letters

    mid = VGroup()
    pairs = _pair_list(labels.get("parallel"))
    ticks = bool(labels.get("ticks"))
    highlight = str(labels.get("highlight_pair") or "").strip().upper().replace("_", "-")
    arrow_sides = {side for pair in pairs for side in _PAIR_SIDES[pair]}
    tick_sides = {0, 1, 2, 3} if ticks else set()
    arrows = []
    tick_groups = []
    for pair_index, pair in enumerate(pairs):
        for side_index in _PAIR_SIDES[pair]:
            start, end = fitted[side_index], fitted[(side_index + 1) % 4]
            mx, my = (start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0
            ox, oy = mx - cx, my - cy
            length = math.hypot(ox, oy) or 1.0
            outward = (ox / length * mark_off, oy / length * mark_off)
            # Keep the arrow off the equal-length tick when both sit on this side.
            along = 0.34 if side_index in tick_sides else 0.5
            marks = _arrow_marks(
                start, end, pair_index + 1, outward, along=along, direction=_canonical_dir(start, end),
            )
            marks.vf_side = side_index
            arrows.append(marks)
            mid.add(marks)
    if ticks:
        for pair_index, pair in enumerate(("AB-CD", "BC-DA")):
            for side_index in _PAIR_SIDES[pair]:
                start, end = fitted[side_index], fitted[(side_index + 1) % 4]
                mx, my = (start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0
                ox, oy = mx - cx, my - cy
                length = math.hypot(ox, oy) or 1.0
                outward = (ox / length * (mark_off * 0.35), oy / length * (mark_off * 0.35))
                along = 0.66 if side_index in arrow_sides else 0.5
                marks = _tick_marks(start, end, pair_index + 1, outward, along=along)
                marks.vf_side = side_index
                tick_groups.append(marks)
                mid.add(marks)
    picture.vf_arrows = arrows
    picture.vf_ticks = tick_groups
    if highlight in _PAIR_SIDES:
        for side_index in _PAIR_SIDES[highlight]:
            sides[side_index].set_color(GOLD)
            sides[side_index].set_stroke(width=12)
    if len(mid):
        picture.add(mid)
        picture.vf_mid = [mid]
        picture.vf_marks = list(mid)
        for letter, point in zip(letters, fitted):
            ox, oy = point[0] - cx, point[1] - cy
            span = math.hypot(ox, oy) or 1.0
            for _ in range(16):
                if not _overlap(letter, mid, pad=0.08):
                    break
                letter.shift((ox / span * 0.08, oy / span * 0.08, 0))

    later = VGroup()
    raw_lengths = labels.get("lengths")
    raw_reveal = labels.get("reveal")
    lengths = raw_lengths if isinstance(raw_lengths, dict) else {}
    reveal = raw_reveal if isinstance(raw_reveal, dict) else {}
    for side_index, name in enumerate(_SIDE_NAMES):
        text = str(lengths.get(name) or "").strip()
        if not text:
            continue
        start, end = fitted[side_index], fitted[(side_index + 1) % 4]
        mx, my = (start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0
        ox, oy = mx - cx, my - cy
        length = math.hypot(ox, oy) or 1.0
        shown = str(reveal.get(name) or text)
        label = _word(write, shown if name in reveal else text, floor, GREEN if name in reveal else NAVY)
        ux, uy = ox / length, oy / length
        label.move_to(_pt(mx + ux * label_off, my + uy * label_off))
        blockers = list(letters) + list(mid)
        for _ in range(18):
            if not any(_overlap(label, other, pad=0.10) for other in blockers):
                break
            label.shift((ux * 0.10, uy * 0.10, 0))
        picture.vf_labels.append(label)
        if name in reveal and text != shown:
            later.add(label)
            ask = _word(write, text, floor, GOLD_TEXT)
            ask.move_to(label.get_center())
            picture.add(ask)
            picture.vf_fade.append(ask)
        else:
            picture.add(label)
    if labels.get("right_angles"):
        corners = VGroup()
        for index, point in enumerate(fitted):
            prev_pt = fitted[(index - 1) % 4]
            next_pt = fitted[(index + 1) % 4]
            ax, ay = _dir(point, next_pt)
            bx, by = _dir(point, prev_pt)
            corners.add(_square_mark(point, ax, ay, bx, by, 0.16))
        picture.add(corners)
    if len(later):
        picture.add(later)
        picture.vf_later = [later]
    return picture


def parallel_picture(labels: dict, write, floor: float):
    mode = str(labels.get("mode") or "lines")
    if mode == "slide":
        return slide_picture(labels, write, floor)
    if mode == "quad":
        return quad_picture(labels, write, floor)
    return lines_picture(labels, write, floor)
