"""Line segments and quadrilaterals for P2 squares and rectangles.

The numbers are drawing sizes. They are not spoken and they are not written
on the picture. A turn is a rotation of the same labelled drawing.

Manim is imported only when a picture is built. The geometry helpers are
plain numbers, so a test can check lengths and corners without rendering.
"""

from __future__ import annotations

import math
from typing import Any

NAVY = "#0B1F3A"
GOLD = "#E0A83A"
GREEN = "#1F8A4C"
CREAM = "#F4E2B0"

# Official quadsegments, centred, with screen y flipped so up is positive.
_LINK_P = (-95.0, 0.0)
_LINK_Q = (95.0, 0.0)
_LINK_BEND = (0.0, 80.0)
_LINK_C1 = (-75.0, -100.0)
_LINK_C2 = (80.0, -100.0)

# Official indented outline, centred, y flipped. The indent is the third vertex.
_OUTLINE = ((-100.0, 90.0), (90.0, 60.0), (-10.0, 0.0), (-60.0, -105.0))

# A 210px span, plus the corner letters, is the largest picture these lessons draw.
_QUAD_SPAN = 210.0


def _rot(x: float, y: float, deg: float) -> tuple[float, float]:
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    return (x * c - y * s, x * s + y * c)


def _hyp(a: Any, b: Any) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _norm(x: float, y: float) -> tuple[float, float]:
    length = math.hypot(x, y)
    if length < 1e-9:
        return (1.0, 0.0)
    return (x / length, y / length)


def _cubic(p0: Any, p1: Any, p2: Any, p3: Any, t: float) -> tuple[float, float]:
    u = 1.0 - t
    return (
        u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
        u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1],
    )


def _cubic_points(p0: Any, p1: Any, p2: Any, p3: Any, steps: int = 24) -> list[tuple[float, float]]:
    return [_cubic(p0, p1, p2, p3, i / steps) for i in range(steps + 1)]


def _poly_length(points: Any) -> float:
    return sum(_hyp(a, b) for a, b in zip(points, points[1:]))


def link_routes(turn: float = 0.0) -> dict[str, Any]:
    """Three paths between the same P and Q, then the whole drawing turned.

    Route 0 is the straight segment, route 1 is the bent path, route 2 is
    the curve. Lengths do not change when the drawing turns.
    """
    p, q = _rot(*_LINK_P, turn), _rot(*_LINK_Q, turn)
    bend = _rot(*_LINK_BEND, turn)
    c1, c2 = _rot(*_LINK_C1, turn), _rot(*_LINK_C2, turn)
    curve = _cubic_points(_LINK_P, _LINK_C1, _LINK_C2, _LINK_Q)
    curve = [_rot(x, y, turn) for x, y in curve]
    straight = [p, q]
    bent = [p, bend, q]
    return {
        "P": p,
        "Q": q,
        "bend": bend,
        "c1": c1,
        "c2": c2,
        "routes": (straight, bent, curve),
        "lengths": (
            _poly_length(straight),
            _poly_length(bent),
            _poly_length(curve),
        ),
    }


def straight_letter(index: int) -> str:
    """Which of A, B, C names the straight path. 0 is A, 1 is B, 2 is C."""
    return "ABC"[int(index) % 3]


def letter_route(index: int, straight: int) -> int:
    """Route drawn under letter i. The straight route keeps the letter ``straight``."""
    return (int(index) - int(straight)) % 3


def parallelogram(w: float, h: float, angle: float, turn: float = 0.0) -> list[tuple[float, float]]:
    """Vertices A B C D of a parallelogram. ``angle`` is the corner at A.

    ``w`` is AB and CD. ``h`` is BC and DA. Turning rotates that same drawing
    about its centre.
    """
    a = math.radians(angle)
    raw = [
        (0.0, 0.0),
        (float(w), 0.0),
        (float(w) + float(h) * math.cos(a), float(h) * math.sin(a)),
        (float(h) * math.cos(a), float(h) * math.sin(a)),
    ]
    cx = sum(p[0] for p in raw) / 4.0
    cy = sum(p[1] for p in raw) / 4.0
    return [_rot(x - cx, y - cy, turn) for x, y in raw]


def side_lengths(points: Any) -> list[float]:
    return [_hyp(points[i], points[(i + 1) % len(points)]) for i in range(len(points))]


def corner_degrees(points: Any) -> list[float]:
    """Interior angle at each vertex, in degrees, for a convex polygon."""
    found = []
    n = len(points)
    for i in range(n):
        cur = points[i]
        u = _norm(points[(i - 1) % n][0] - cur[0], points[(i - 1) % n][1] - cur[1])
        v = _norm(points[(i + 1) % n][0] - cur[0], points[(i + 1) % n][1] - cur[1])
        cross = u[0] * v[1] - u[1] * v[0]
        dot = max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))
        found.append(abs(math.degrees(math.atan2(cross, dot))))
    return found


def shares_vertex(left: int, right: int) -> bool:
    """True when two side indexes of ABCD meet at a corner."""
    a, b = int(left) % 4, int(right) % 4
    return (a - b) % 4 in {1, 3}


def outline_points() -> list[tuple[float, float]]:
    return [(float(p[0]), float(p[1])) for p in _OUTLINE]


def outline_is_indented(points: Any | None = None) -> bool:
    """One corner turns the other way, so the outline is closed and indented."""
    pts = list(points or outline_points())
    signs = []
    for i in range(4):
        a, b, c = pts[i], pts[(i + 1) % 4], pts[(i + 2) % 4]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        signs.append(cross > 0)
    return signs.count(True) in {1, 3}


def _room() -> tuple[float, float]:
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
    room_h = max(1.6, top - title_h - 0.28 - bottom)
    cap = max(2.0, (fw - 0.8) * 0.92)
    return cap * 0.97, room_h * 0.97


def _fit_word(write: Any, text: str, floor: float, color: str = NAVY) -> Any:
    mob = write(str(text))
    height = float(mob.height)
    if floor > 0 and height > 0 and height < floor:
        mob.scale(floor / height)
    mob.set_color(color)
    mob.set_z_index(8)
    return mob


def _pt(x: float, y: float) -> tuple[float, float, float]:
    return (float(x), float(y), 0.0)


def _span(points: Any) -> tuple[float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return max(xs) - min(xs), max(ys) - min(ys)


def link_scale(floor: float) -> float:
    """One scale for every segment picture, so a turn does not change the length."""
    width, height = 0.0, 0.0
    for turn in (0, 45, 90):
        geo = link_routes(turn)
        pts = [geo["P"], geo["Q"], geo["bend"], geo["c1"], geo["c2"]]
        w, h = _span(pts)
        width, height = max(width, w), max(height, h)
    cap, room = _room()
    # Bars sit beside the paths in a wide frame and under them in a tall one.
    wide = cap >= room
    if wide:
        cap *= 0.62
    else:
        # A tall frame has larger letters. Give the three paths more of the
        # room so a letter can sit between the straight path and the bend.
        room *= 0.78
    usable_w = max(0.8, cap * 0.92 - 2.8 * floor)
    usable_h = max(0.8, room * 0.90 - 2.6 * floor)
    return min(usable_w / max(width, 1.0), usable_h / max(height, 1.0))


def quad_scale(floor: float) -> float:
    """One scale for every quadrilateral, so a larger square stays larger."""
    cap, room = _room()
    # Leave room for the corner letters. The largest turned square must stay
    # above the caption, and a larger square must stay larger than a smaller one.
    usable = min(cap * 0.82, room * 0.74) - 3.1 * floor
    return max(0.004, usable / _QUAD_SPAN)


def _blank() -> Any:
    from manim import VGroup

    board = VGroup()
    board.vf_mid = []
    board.vf_later = []
    board.vf_fade = []
    board.vf_labels = []
    board.vf_lines = []
    board.vf_pivots = []
    board.vf_orbits = []
    board.vf_upright = []
    board.vf_spin = 0.0
    board.vf_spin_step = 2
    board.vf_slide = None
    board.vf_slide_frac = 0.0
    board.vf_line = None
    board.vf_colors = []
    board.vf_mark = None
    board.vf_walk = None
    board.vf_hub = None
    board.vf_color_step = 2
    board.vf_shift = []
    board.vf_stroke_in = []
    board.vf_letters = {}
    board.vf_checks = []
    board.vf_highlight = []
    board.vf_paths = []
    board.vf_polylines = []
    board.vf_straight = None
    board.vf_bars = None
    board.vf_ticks = []
    board.vf_corners = []
    board.vf_scale_lock = True
    board.vf_place = (0.0, 0.0)
    return board


def _line(start: Any, end: Any, color: str = NAVY, width: int = 8) -> Any:
    from manim import Line
    from manim.constants import CapStyleType

    mob = Line(_pt(*start), _pt(*end), color=color, stroke_width=width)
    mob.cap_style = CapStyleType.ROUND
    mob.set_z_index(2)
    return mob


def _dot(point: Any, radius: float = 0.07, fill: str = GREEN) -> Any:
    from manim import Circle

    dot = Circle(
        radius=radius,
        stroke_color=NAVY,
        stroke_width=3,
        fill_color=fill,
        fill_opacity=1,
    )
    dot.move_to(_pt(*point))
    dot.set_z_index(5)
    return dot


def _hits(mob: Any, ax: float, ay: float, bx: float, by: float, pad: float = 0.02) -> bool:
    left = float(mob.get_left()[0]) - pad
    right = float(mob.get_right()[0]) + pad
    bottom = float(mob.get_bottom()[1]) - pad
    top = float(mob.get_top()[1]) + pad

    def inside(x: float, y: float) -> bool:
        return left <= x <= right and bottom <= y <= top

    if inside(ax, ay) or inside(bx, by):
        return True
    # Edges of the label box. t runs along the stroke, u along the edge.
    edges = (
        (left, bottom, right, bottom),
        (right, bottom, right, top),
        (right, top, left, top),
        (left, top, left, bottom),
    )
    for x3, y3, x4, y4 in edges:
        den = (bx - ax) * (y4 - y3) - (by - ay) * (x4 - x3)
        if abs(den) < 1e-9:
            continue
        t = ((x3 - ax) * (y4 - y3) - (y3 - ay) * (x4 - x3)) / den
        u = ((x3 - ax) * (by - ay) - (y3 - ay) * (bx - ax)) / den
        if 0 <= t <= 1 and 0 <= u <= 1:
            return True
    return False


def _clear(mob: Any, blockers: Any, others: Any) -> bool:
    for ax, ay, bx, by in blockers:
        if _hits(mob, ax, ay, bx, by, 0.06):
            return False
    for other in others:
        if other is mob:
            continue
        if (
            float(mob.get_right()[0]) > float(other.get_left()[0]) - 0.04
            and float(other.get_right()[0]) > float(mob.get_left()[0]) - 0.04
            and float(mob.get_top()[1]) > float(other.get_bottom()[1]) - 0.04
            and float(other.get_top()[1]) > float(mob.get_bottom()[1]) - 0.04
        ):
            return False
    return True


def _seat(mob: Any, origin: Any, direction: Any, blockers: Any, others: Any) -> None:
    ux, uy = direction
    reach0 = max(float(mob.width), float(mob.height)) * 0.55 + 0.18
    # Prefer the requested side. If that side stays crowded, use the other.
    for sign in (1, -1):
        reach = reach0
        for _ in range(14):
            mob.move_to(_pt(origin[0] + ux * reach * sign, origin[1] + uy * reach * sign))
            if _clear(mob, blockers, others):
                return
            reach += 0.12


def _polyline_segments(points: Any) -> list[tuple[float, float, float, float]]:
    found = []
    for a, b in zip(points, points[1:]):
        found.append((a[0], a[1], b[0], b[1]))
    return found


def links_picture(labels: dict[str, Any], write: Any, floor: float) -> Any:
    """Three connections. The straight one is named by ``which`` and marked last."""
    from manim import VGroup

    which = int(labels.get("which") or 0)
    turn = float(labels.get("turn") or 0)
    story = str(labels.get("story") or "join")
    geo = link_routes(turn)
    scale = link_scale(floor)
    board = _blank()

    def xy(point: Any) -> tuple[float, float]:
        return (point[0] * scale, point[1] * scale)

    p, q = xy(geo["P"]), xy(geo["Q"])
    routes = geo["routes"]
    strokes = []
    polylines = []
    for index, route in enumerate(routes):
        pts = [xy(point) for point in route]
        polylines.append(pts)
        if index == 2:
            # Short segments, not a filled curve. A fade must not paint the inside.
            stroke = VGroup(*[_line(pts[i], pts[i + 1]) for i in range(len(pts) - 1)])
            strokes.append(stroke)
        elif index == 1:
            group = VGroup(_line(pts[0], pts[1]), _line(pts[1], pts[2]))
            strokes.append(group)
        else:
            strokes.append(_line(pts[0], pts[1]))
    straight = strokes[0]
    letters = {}
    blockers = []
    for pts in polylines:
        blockers.extend(_polyline_segments(pts))
    placed: list[Any] = []
    # P and Q go on first, so a path letter cannot sit on either point.
    for name, point, direction in (
        ("P", p, _rot(-1, 0, turn)),
        ("Q", q, _rot(1, 0, turn)),
    ):
        mob = _fit_word(write, name, floor)
        _seat(mob, point, direction, blockers, placed)
        letters[name] = mob
        placed.append(mob)
        board.add(mob)
    for index, letter in enumerate("ABC"):
        route = letter_route(index, which)
        pts = polylines[route]
        if len(pts) == 2:
            mid = ((pts[0][0] + pts[1][0]) / 2.0, (pts[0][1] + pts[1][1]) / 2.0)
        else:
            mid = pts[len(pts) // 2]
        # Sit the letter off the path. The bend's letter stays on the bend side.
        direction = _rot(0, 1 if route != 2 else -1, turn)
        mob = _fit_word(write, letter, floor)
        _seat(mob, mid, direction, blockers, placed)
        letters[letter] = mob
        placed.append(mob)
        board.add(mob)
    dots = VGroup(_dot(p), _dot(q))
    board.add(dots, *strokes)
    board.vf_paths = strokes
    board.vf_straight = straight
    board.vf_lines = [sub for stroke in strokes for sub in (stroke.submobjects or [stroke])]
    board.vf_polylines = polylines
    board.vf_letters = letters
    board.vf_labels = list(letters.values())
    board.vf_points = dots
    board.vf_lengths = geo["lengths"]
    board.vf_which = which
    if story == "short":
        board.vf_mid = _length_bars(board, labels, write, floor, letters, which, geo["lengths"])
    else:
        named = [letters[letter] for letter in "ABC"]
        board.vf_mid = list(strokes) + named
    board.vf_colors = [(straight, GOLD)]
    if board.vf_bars is not None:
        board.vf_colors.append((board.vf_short_bar, GOLD))
    return board


def _length_bars(board: Any, labels: dict[str, Any], write: Any, floor: float, letters: Any, which: int, lengths: Any) -> Any:
    """Three horizontal bars. The straight path's bar is the short one."""
    from manim import DOWN, LEFT, RIGHT, Rectangle, VGroup

    cap, room = _room()
    wide = cap >= room
    max_width = (cap * 0.34 if wide else cap * 0.72)
    longest = max(lengths)
    rows = []
    short_bar = None
    by_letter = {}
    for index in range(3):
        by_letter["ABC"[index]] = lengths[letter_route(index, which)]
    for letter in "ABC":
        width = max(0.35, max_width * (by_letter[letter] / longest))
        bar = Rectangle(
            width=width,
            height=max(0.1, floor * 0.34),
            stroke_color=NAVY,
            stroke_width=3,
            fill_color=CREAM,
            fill_opacity=1,
        )
        bar.set_z_index(2)
        # The path already has this letter. The bar repeats it, at the same size.
        name = letters[letter].copy()
        row = VGroup(name, bar).arrange(RIGHT, buff=0.14)
        rows.append(row)
        board.vf_labels.append(name)
        if letter == straight_letter(which):
            short_bar = bar
    group = VGroup(*rows).arrange(DOWN, buff=0.12, aligned_edge=LEFT)
    moved = [*board.vf_paths, *letters.values(), board.vf_points]
    board.remove(*moved)
    paths = VGroup(*board.vf_paths, *letters.values(), board.vf_points)
    if wide:
        body = VGroup(paths, group).arrange(RIGHT, buff=0.45)
    else:
        body = VGroup(paths, group).arrange(DOWN, buff=0.32)
    board.add(body)
    board.vf_bars = group
    board.vf_short_bar = short_bar
    board.vf_lines = list(board.vf_lines) + [short_bar]
    return [group]


def outline_picture(labels: dict[str, Any], write: Any, floor: float) -> Any:
    """Four segments close the official indented outline. The last line marks it closed."""
    scale = quad_scale(floor)
    pts = [(x * scale, y * scale) for x, y in outline_points()]
    # Centre the outline on the same scale as the other quadrilaterals.
    cx = sum(p[0] for p in pts) / 4.0
    cy = sum(p[1] for p in pts) / 4.0
    pts = [(x - cx, y - cy) for x, y in pts]
    board = _blank()
    edges = [_line(pts[i], pts[(i + 1) % 4], width=8) for i in range(4)]
    for edge in edges:
        board.add(edge)
    board.vf_lines = edges
    board.vf_polylines = [pts + [pts[0]]]
    board.vf_corners = pts
    board.vf_lengths = side_lengths(pts)
    board.vf_mid = edges[2:]
    board.vf_colors = [(edge, GOLD) for edge in edges]
    board.vf_color_step = 2
    return board


def _ticks_on(start: Any, end: Any, count: int, length: float = 0.16) -> Any:
    from manim import VGroup

    dx, dy = end[0] - start[0], end[1] - start[1]
    along = _norm(dx, dy)
    normal = (-along[1], along[0])
    mid = ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
    offsets = [0.0] if count == 1 else [-0.1, 0.1]
    marks = []
    for offset in offsets:
        centre = (mid[0] + along[0] * offset, mid[1] + along[1] * offset)
        a = (centre[0] - normal[0] * length, centre[1] - normal[1] * length)
        b = (centre[0] + normal[0] * length, centre[1] + normal[1] * length)
        marks.append(_line(a, b, NAVY, 5))
    group = VGroup(*marks)
    group.vf_count = count
    return group


def _corner_square(origin: Any, u: Any, v: Any, size: float, color: str = CREAM) -> Any:
    from manim import Polygon, VGroup

    o = _pt(*origin)
    p = _pt(origin[0] + u[0] * size, origin[1] + u[1] * size)
    q = _pt(origin[0] + v[0] * size, origin[1] + v[1] * size)
    r = _pt(p[0] + v[0] * size, p[1] + v[1] * size)
    poly = Polygon(o, p, r, q, color=GOLD, stroke_width=4, fill_color=color, fill_opacity=0.96)
    poly.set_z_index(3)
    group = VGroup(poly)
    group.vf_arms = (u, v)
    group.vf_origin = origin
    group.vf_size = size
    return group


def _tick_segments(ticks: Any) -> list[tuple[float, float, float, float]]:
    found = []
    for group in ticks:
        for mark in group:
            found.append((
                float(mark.get_start()[0]), float(mark.get_start()[1]),
                float(mark.get_end()[0]), float(mark.get_end()[1]),
            ))
    return found


def _check_segments(checks: Any) -> list[tuple[float, float, float, float]]:
    found = []
    for mark in checks:
        origin = mark.vf_origin
        u, v = mark.vf_arms
        size = float(mark.vf_size)
        corners = [
            origin,
            (origin[0] + u[0] * size, origin[1] + u[1] * size),
            (
                origin[0] + (u[0] + v[0]) * size,
                origin[1] + (u[1] + v[1]) * size,
            ),
            (origin[0] + v[0] * size, origin[1] + v[1] * size),
        ]
        found.extend(_polyline_segments(corners + [corners[0]]))
    return found


def _unit_pair(points: Any, index: int) -> tuple[tuple[float, float], tuple[float, float]]:
    cur = points[index]
    nxt = points[(index + 1) % 4]
    prev = points[(index - 1) % 4]
    u = _norm(nxt[0] - cur[0], nxt[1] - cur[1])
    v = _norm(prev[0] - cur[0], prev[1] - cur[1])
    return u, v


def _seat_letters(board: Any, write: Any, floor: float, points: Any, blockers: Any) -> Any:
    letters = {}
    placed: list[Any] = []
    centroid = (
        sum(p[0] for p in points) / len(points),
        sum(p[1] for p in points) / len(points),
    )
    for index, letter in enumerate("ABCD"):
        mob = _fit_word(write, letter, floor)
        direction = _norm(points[index][0] - centroid[0], points[index][1] - centroid[1])
        _seat(mob, points[index], direction, blockers, placed)
        letters[letter] = mob
        placed.append(mob)
        board.add(mob)
    board.vf_letters = letters
    board.vf_labels = list(letters.values())
    return letters


def _shared_dots(points: Any, left: Any, right: Any, color: str) -> Any:
    """A dot on each corner where a side in ``left`` meets a side in ``right``."""
    dots = []
    seen = set()
    for a in left:
        for b in right:
            if a == b or not shares_vertex(a, b):
                continue
            common = [v for v in (a, (a + 1) % 4) if v in (b, (b + 1) % 4)]
            if not common or common[0] in seen:
                continue
            seen.add(common[0])
            dots.append(_dot(points[common[0]], 0.09, color))
    return dots


def _neighbour_recolor(highlight: Any, also: Any) -> list[int]:
    """Highlighted sides that join the neighbour colour on the last line.

    A highlighted side that shares a corner with an ``also`` side is the side
    being named. The other highlighted sides are its neighbours, so they take
    the same colour as ``also``. Opposite pairs have no such split.
    """
    if not also:
        return []
    subjects = [side for side in highlight if any(shares_vertex(side, extra) for extra in also)]
    others = [side for side in highlight if side not in subjects]
    if not subjects or not others:
        return []
    return others


def _side_copies(points: Any, indexes: Any, color: str, width: int = 12) -> Any:
    copies = []
    for index in indexes:
        edge = _line(points[index], points[(index + 1) % 4], color, width)
        copies.append(edge)
    return copies


def sides_picture(labels: dict[str, Any], write: Any, floor: float) -> Any:
    """Labelled ABCD. Highlighted sides arrive, then the same drawing may turn."""
    from manim import Dot

    w = float(labels.get("w") or 140)
    h = float(labels.get("h") or 90)
    angle = float(labels.get("a") or 65)
    turn = float(labels.get("turn") or 0)
    highlight = [int(i) for i in (labels.get("highlight") or [])]
    also = [int(i) for i in (labels.get("also") or [])]
    # Build unturned, then let the scene rotate this same drawing.
    pts = [(x * 1.0, y * 1.0) for x, y in parallelogram(w, h, angle, 0)]
    scale = quad_scale(floor)
    pts = [(x * scale, y * scale) for x, y in pts]
    board = _blank()
    edges = [_line(pts[i], pts[(i + 1) % 4]) for i in range(4)]
    for edge in edges:
        board.add(edge)
    gold = _side_copies(pts, highlight, GOLD)
    green = _side_copies(pts, also, GREEN)
    for edge in gold + green:
        board.add(edge)
    blockers = _polyline_segments(pts + [pts[0]])
    for edge in gold + green:
        blockers.append((
            float(edge.get_start()[0]), float(edge.get_start()[1]),
            float(edge.get_end()[0]), float(edge.get_end()[1]),
        ))
    if labels.get("labels", True):
        _seat_letters(board, write, floor, pts, blockers)
    shared = _shared_dots(pts, highlight, highlight, GOLD)
    # A neighbour named on the last line gets its own corner dot. An opposite
    # pair does not, because those sides do not meet.
    neighbours = any(shares_vertex(a, b) for a in highlight for b in highlight if a != b)
    later_dots = _shared_dots(pts, highlight, also, GREEN) if neighbours else []
    for dot in shared + later_dots:
        board.add(dot)
    board.vf_lines = edges
    board.vf_highlight = gold + green
    board.vf_polylines = [pts + [pts[0]]]
    board.vf_corners = pts
    board.vf_lengths = side_lengths(pts)
    board.vf_angles = corner_degrees(pts)
    if abs(turn) > 0.1:
        board.vf_mid = gold + green + shared
        board.vf_later = []
    else:
        board.vf_mid = gold + shared
        board.vf_later = green + later_dots
    # The named side stays gold. Its two neighbours end on the same colour.
    recolor = _neighbour_recolor(highlight, also)
    gold_by_index = dict(zip(highlight, gold))
    board.vf_colors = [(gold_by_index[index], GREEN) for index in recolor]
    if abs(turn) > 0.1:
        from manim import VGroup

        hub = Dot(_pt(0, 0), radius=0.01)
        hub.set_opacity(0)
        board.add(hub)
        # Letters stay out of the turning group so they remain upright.
        drawing = VGroup(*edges, *gold, *green, *shared, *later_dots, hub)
        board.add(drawing)
        board.vf_hub = hub
        board.vf_pivots = [(drawing, hub)]
        board.vf_upright = [(mob, hub) for mob in board.vf_letters.values()]
        board.vf_spin = math.radians(turn)
        board.vf_spin_step = 2
    return board


def check_picture(labels: dict[str, Any], write: Any, floor: float) -> Any:
    """Equal-side ticks, then right-angle marks. A turn rotates the same drawing."""
    from manim import Dot

    w = float(labels.get("w") or 110)
    h = float(labels.get("h") or 110)
    angle = float(labels.get("a") or 90)
    turn = float(labels.get("turn") or 0)
    scale = quad_scale(floor)
    pts = [(x * scale, y * scale) for x, y in parallelogram(w, h, angle, 0)]
    board = _blank()
    edges = [_line(pts[i], pts[(i + 1) % 4], width=8) for i in range(4)]
    for edge in edges:
        board.add(edge)
    equal = abs(w - h) < 1.0
    ticks = []
    for i in range(4):
        count = 1 if equal or i % 2 == 0 else 2
        if not equal and i % 2 == 1:
            count = 2
        group = _ticks_on(pts[i], pts[(i + 1) % 4], count)
        ticks.append(group)
        board.add(group)
    checks = []
    if labels.get("checks", True) and all(abs(a - 90) < 2 for a in corner_degrees(pts)):
        for i in range(4):
            u, v = _unit_pair(pts, i)
            mark = _corner_square(pts[i], u, v, 0.16)
            checks.append(mark)
            board.add(mark)
    blockers = _polyline_segments(pts + [pts[0]])
    blockers.extend(_tick_segments(ticks))
    blockers.extend(_check_segments(checks))
    if labels.get("labels", True):
        _seat_letters(board, write, floor, pts, blockers)
    board.vf_lines = edges
    board.vf_ticks = ticks
    board.vf_checks = checks
    board.vf_corners = pts
    board.vf_lengths = side_lengths(pts)
    board.vf_angles = corner_degrees(pts)
    board.vf_polylines = [pts + [pts[0]]]
    if abs(turn) > 0.1:
        # Ticks are already there, so the turn carries the equal lengths.
        for group in ticks:
            group.set_opacity(1)
        from manim import VGroup

        hub = Dot(_pt(0, 0), radius=0.01)
        hub.set_opacity(0)
        board.add(hub)
        drawing = VGroup(*edges, *ticks, *checks, hub)
        board.add(drawing)
        board.vf_hub = hub
        board.vf_pivots = [(drawing, hub)]
        board.vf_upright = [(mob, hub) for mob in board.vf_letters.values()]
        board.vf_spin = math.radians(turn)
        board.vf_spin_step = 1
        board.vf_later = checks
    else:
        board.vf_mid = ticks
        board.vf_later = checks
    return board


def model_picture(labels: dict[str, Any], write: Any, floor: float) -> Any:
    """Equal strips at a pushed angle, then a repair that keeps those lengths."""
    w = float(labels.get("w") or 110)
    h = float(labels.get("h") or 110)
    angle = float(labels.get("a") or 60)
    scale = quad_scale(floor)
    board = _blank()
    board.vf_w = w
    board.vf_h = h
    board.vf_scale = scale
    board.vf_angle0 = angle
    equal = abs(w - h) < 1.0
    lines = [_line((0, 0), (1, 0), NAVY, 16) for _ in range(4)]
    joints = [_dot((0, 0), 0.09, GOLD) for _ in range(4)]
    ticks = []
    for i in range(4):
        count = 1 if equal or i % 2 == 0 else 2
        group = _ticks_on((0, 0), (1, 0), count, 0.18)
        ticks.append(group)
    for mob in lines + joints + ticks:
        board.add(mob)

    def apply(theta: float, turn: float = 0.0) -> list[tuple[float, float]]:
        shift = getattr(board, "vf_place", (0.0, 0.0))
        pts = [
            (x * scale + shift[0], y * scale + shift[1])
            for x, y in parallelogram(w, h, theta, turn)
        ]
        for i, line in enumerate(lines):
            line.put_start_and_end_on(_pt(*pts[i]), _pt(*pts[(i + 1) % 4]))
        for i, joint in enumerate(joints):
            joint.move_to(_pt(*pts[i]))
        for i, group in enumerate(ticks):
            start, end = pts[i], pts[(i + 1) % 4]
            dx, dy = end[0] - start[0], end[1] - start[1]
            along = _norm(dx, dy)
            normal = (-along[1], along[0])
            mid = ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
            offsets = [0.0] if group.vf_count == 1 else [-0.1, 0.1]
            for mark, offset in zip(group, offsets):
                centre = (mid[0] + along[0] * offset, mid[1] + along[1] * offset)
                a = (centre[0] - normal[0] * 0.18, centre[1] - normal[1] * 0.18)
                b = (centre[0] + normal[0] * 0.18, centre[1] + normal[1] * 0.18)
                mark.put_start_and_end_on(_pt(*a), _pt(*b))
        return pts

    start = apply(angle)
    u, _v = _unit_pair(start, 0)
    # A true right-angle arm. It lies on both strips only when the corner is a right angle.
    n = (-u[1], u[0])
    misfit = _corner_square(start[0], u, n, 0.2, CREAM)
    misfit.set_opacity(0)
    board.add(misfit)
    final = [(x * scale, y * scale) for x, y in parallelogram(w, h, 90, 0)]
    checks = []
    for i in range(4):
        fu, fv = _unit_pair(final, i)
        mark = _corner_square(final[i], fu, fv, 0.16)
        mark.set_opacity(0)
        checks.append(mark)
        board.add(mark)
    board.vf_apply = apply
    board.vf_lines = lines
    board.vf_ticks = ticks
    board.vf_checks = checks
    board.vf_misfit = misfit
    board.vf_joints = joints
    board.vf_corners = start
    board.vf_lengths = side_lengths(start)
    board.vf_angles = corner_degrees(start)
    # A push starts on the right angle and slants away. Repair stays the old path.
    board.vf_push = bool(labels.get("push"))
    board.vf_push_to = 60.0
    board.vf_push_turn = 28.0
    board.vf_repair = bool(labels.get("repair", True)) and not board.vf_push
    if board.vf_push:
        misfit.set_opacity(1)
    return board


def _remember(figure: Any, points: Any) -> None:
    figure.vf_corners[:] = points
    figure.vf_lengths[:] = side_lengths(points)
    figure.vf_angles[:] = corner_degrees(points)


def repair_animation(figure: Any) -> Any:
    """Open the pushed strips to right angles. Side lengths stay w and h."""
    from manim import Animation

    class _Repair(Animation):
        def __init__(self, mob: Any) -> None:
            super().__init__(mob)
            self.figure = mob

        def interpolate_mobject(self, alpha: float) -> None:
            start = float(self.figure.vf_angle0)
            theta = start + (90.0 - start) * alpha
            _remember(self.figure, self.figure.vf_apply(theta))

    return _Repair(figure)


def push_animation(figure: Any) -> Any:
    """Slant a right-angled model. Side lengths stay w and h."""
    from manim import Animation

    class _Push(Animation):
        def __init__(self, mob: Any) -> None:
            super().__init__(mob)
            self.figure = mob

        def begin(self) -> None:
            # The set square belongs on the right angle. The slant moves that
            # corner away, so the mark is gone for the whole push.
            self.figure.vf_misfit.set_opacity(0)
            super().begin()

        def interpolate_mobject(self, alpha: float) -> None:
            self.figure.vf_misfit.set_opacity(0)
            start = float(self.figure.vf_angle0)
            target = float(self.figure.vf_push_to)
            theta = start + (target - start) * alpha
            _remember(self.figure, self.figure.vf_apply(theta, 0.0))

    return _Push(figure)


def _set_square(mark: Any, corners: Any) -> None:
    poly = mark[0]
    pts = [_pt(*corner) for corner in corners]
    poly.set_points_as_corners([*pts, pts[0]])


def model_turn_animation(figure: Any) -> Any:
    """Turn the slanted model. The corner stays wrong."""
    from manim import Animation

    class _Turn(Animation):
        def __init__(self, mob: Any) -> None:
            super().__init__(mob)
            self.figure = mob

        def begin(self) -> None:
            poly = self.figure.vf_misfit[0]
            self.rest = [(float(v[0]), float(v[1])) for v in poly.get_vertices()]
            place = self.figure.vf_place
            self.center = (float(place[0]), float(place[1]))
            super().begin()

        def interpolate_mobject(self, alpha: float) -> None:
            self.figure.vf_misfit.set_opacity(0)
            turn = float(self.figure.vf_push_turn) * alpha
            theta = float(self.figure.vf_push_to)
            _remember(self.figure, self.figure.vf_apply(theta, turn))
            cx, cy = self.center
            spun = []
            for x, y in self.rest:
                rx, ry = _rot(x - cx, y - cy, turn)
                spun.append((cx + rx, cy + ry))
            _set_square(self.figure.vf_misfit, spun)
            self.figure.vf_misfit.set_opacity(0)

    return _Turn(figure)


# Official quadconstruct. y is up. A is the origin before the grid is centred.
# AB is 6 steps, AD and BC are 3 steps, and the set square's legs are 2.5 steps.
_GRID_STEP = 30.0


def construct_layout() -> dict[str, Any]:
    """The 6-by-3 dot-grid drawing, centred, before it is scaled to the frame."""
    step = _GRID_STEP
    dots = [(i * step, j * step) for i in range(-1, 8) for j in range(-1, 6)]
    corners = (
        (0.0, 0.0),
        (6.0 * step, 0.0),
        (6.0 * step, 3.0 * step),
        (0.0, 3.0 * step),
    )
    tool = (corners[0], (0.0, 2.5 * step), (2.5 * step, 0.0))
    xs = [p[0] for p in dots]
    ys = [p[1] for p in dots]
    cx = (min(xs) + max(xs)) / 2.0
    cy = (min(ys) + max(ys)) / 2.0

    def shift(point: Any) -> tuple[float, float]:
        return (point[0] - cx, point[1] - cy)

    return {
        "dots": [shift(p) for p in dots],
        "corners": [shift(p) for p in corners],
        "tool": [shift(p) for p in tool],
        "span": (max(xs) - min(xs), max(ys) - min(ys)),
        "ab": 6.0 * step,
        "ad": 3.0 * step,
        "tool_leg": 2.5 * step,
    }


def construct_scale(floor: float) -> float:
    """One scale for every construction stage, so the grid does not jump."""
    cap, room = _room()
    span = construct_layout()["span"]
    pad = 2.8 * floor
    usable_w = max(1.0, cap * 0.90 - pad)
    usable_h = max(1.0, room * 0.86 - pad)
    return min(usable_w / span[0], usable_h / span[1])


def _scaled(points: Any, scale: float) -> Any:
    return [(x * scale, y * scale) for x, y in points]


def construct_picture(labels: dict[str, Any], write: Any, floor: float) -> Any:
    """Dot grid, then AB, then the right-angled sides, then CD.

    ``stage`` is 1, 2, or 3. The hidden parts stay in the picture so every
    stage uses the same box. The set square is the diagram's tool, not a
    ruler in a child's hand.
    """
    from manim import Polygon, VGroup

    stage = int(labels.get("stage") or 1)
    layout = construct_layout()
    scale = construct_scale(floor)
    corners = _scaled(layout["corners"], scale)
    board = _blank()
    dots = VGroup(*[
        _dot(point, max(0.028, scale * _GRID_STEP * 0.09), NAVY) for point in _scaled(layout["dots"], scale)
    ])
    for dot in dots:
        dot.set_fill(NAVY, opacity=0.42)
        dot.set_stroke(width=0)
        dot.set_z_index(1)
    ab = _line(corners[0], corners[1])
    bc = _line(corners[1], corners[2])
    cd = _line(corners[2], corners[3])
    da = _line(corners[3], corners[0])
    sides = [ab, bc, cd, da]
    tool_pts = _scaled(layout["tool"], scale)
    tool = Polygon(
        *[_pt(*p) for p in tool_pts],
        color=GOLD,
        stroke_width=4,
        fill_color=CREAM,
        fill_opacity=0.96,
    )
    tool.set_z_index(4)
    checks = []
    for index in range(4):
        u, v = _unit_pair(corners, index)
        mark = _corner_square(corners[index], u, v, 0.15)
        checks.append(mark)
    ticks = []
    for index in range(4):
        count = 1 if index % 2 == 0 else 2
        group = _ticks_on(corners[index], corners[(index + 1) % 4], count)
        ticks.append(group)
    board.add(dots, *sides, tool, *checks, *ticks)
    blockers = _polyline_segments(corners + [corners[0]])
    blockers.extend(_polyline_segments(tool_pts + [tool_pts[0]]))
    blockers.extend(_tick_segments(ticks))
    blockers.extend(_check_segments(checks))
    for point in _scaled(layout["dots"], scale):
        blockers.append((point[0] - 0.02, point[1], point[0] + 0.02, point[1]))
    _seat_letters(board, write, floor, corners, blockers)
    # Start of this stage. Later lines reveal the rest.
    hidden = [bc, cd, da, tool, *checks, *ticks, board.vf_letters["C"], board.vf_letters["D"]]
    if stage == 1:
        hidden.extend([ab, board.vf_letters["A"], board.vf_letters["B"]])
    elif stage >= 3:
        # The set square stays at A until the check line fades it.
        hidden = [cd, checks[0], checks[2], checks[3], *ticks]
    for mob in hidden:
        mob.set_opacity(0)
    if stage >= 3:
        checks[1].set_opacity(1)
    board.vf_dots = dots
    board.vf_lines = sides
    board.vf_ab = ab
    board.vf_bc = bc
    board.vf_cd = cd
    board.vf_da = da
    board.vf_tool = tool
    board.vf_checks = checks
    board.vf_ticks = ticks
    board.vf_corners = corners
    board.vf_lengths = side_lengths(corners)
    board.vf_angles = corner_degrees(corners)
    board.vf_polylines = [corners + [corners[0]]]
    board.vf_stage = stage
    return board


def quad_takeaway(picture: Any, write: Any, floor: float = 0.28) -> Any:
    """A small end-state cue. An unknown picture is an error."""
    kind = picture[0]
    if kind == "links":
        return _links_cue(int(picture[1]), float(picture[2]), bool(picture[3]), write, floor)
    if kind == "outline":
        return _outline_cue(floor)
    if kind == "quad":
        return _quad_cue(picture, write, floor)
    if kind == "grid":
        return _grid_cue(int(picture[1]), write, floor)
    raise ValueError(f"takeaway cue fell back to the default: {picture!r}")


def _links_cue(straight: int, turn: float, short: bool, write: Any, floor: float) -> Any:
    from manim import DOWN, LEFT, RIGHT, Rectangle, VGroup

    geo = link_routes(turn)
    scale = 0.012
    p = (geo["P"][0] * scale, geo["P"][1] * scale)
    q = (geo["Q"][0] * scale, geo["Q"][1] * scale)

    def xy(point: Any) -> tuple[float, float]:
        return (point[0] * scale, point[1] * scale)

    straight_stroke = _line(p, q, GOLD, 6)
    bend = geo["routes"][1]
    bent = VGroup(_line(xy(bend[0]), xy(bend[1]), NAVY, 5), _line(xy(bend[1]), xy(bend[2]), NAVY, 5))
    curve_pts = [xy(point) for point in geo["routes"][2]]
    curve = VGroup(*[_line(curve_pts[i], curve_pts[i + 1], NAVY, 5) for i in range(len(curve_pts) - 1)])
    body = VGroup(curve, bent, straight_stroke, _dot(p, 0.05), _dot(q, 0.05))
    if short:
        lengths = geo["lengths"]
        longest = max(lengths)
        rows = []
        for index, letter in enumerate("ABC"):
            route = letter_route(index, straight)
            width = 0.85 * (lengths[route] / longest)
            bar = Rectangle(
                width=max(0.2, width),
                height=0.08,
                stroke_width=2,
                stroke_color=GOLD if route == 0 else NAVY,
                fill_color=GOLD if route == 0 else CREAM,
                fill_opacity=1,
            )
            rows.append(VGroup(_fit_word(write, letter, floor * 0.7), bar).arrange(RIGHT, buff=0.06))
        bars = VGroup(*rows).arrange(DOWN, buff=0.05, aligned_edge=LEFT)
        body = VGroup(body, bars).arrange(RIGHT, buff=0.42)
    body.vf_share = "links"
    return body


def _outline_cue(floor: float) -> Any:
    from manim import VGroup

    scale = 0.01
    pts = outline_points()
    cx = sum(p[0] for p in pts) / 4.0
    cy = sum(p[1] for p in pts) / 4.0
    pts = [((x - cx) * scale, (y - cy) * scale) for x, y in pts]
    body = VGroup(*[_line(pts[i], pts[(i + 1) % 4], GOLD, 5) for i in range(4)])
    body.vf_share = "quad"
    return body


def _quad_cue(picture: Any, write: Any, floor: float) -> Any:
    from manim import VGroup

    w, h, angle, turn = picture[1], picture[2], picture[3], picture[4]
    highlight = list(picture[5] or [])
    also = list(picture[6] or [])
    checks = bool(picture[7])
    model = bool(picture[8])
    show_labels = bool(picture[9])
    # Older cues stop at the labels flag and still draw the set square.
    show_mark = True if len(picture) < 11 else bool(picture[10])
    scale = 0.011
    pts = [(x * scale, y * scale) for x, y in parallelogram(w, h, angle, turn)]
    width = 10 if model else 6
    edges = [_line(pts[i], pts[(i + 1) % 4], NAVY, width) for i in range(4)]
    recolor = set(_neighbour_recolor(highlight, also))
    marks = []
    for index in highlight:
        color = GREEN if index in recolor else GOLD
        marks.append(_line(pts[index], pts[(index + 1) % 4], color, width + 2))
    for index in also:
        marks.append(_line(pts[index], pts[(index + 1) % 4], GREEN, width + 1))
    extras = []
    if checks and all(abs(a - 90) < 2 for a in corner_degrees(pts)):
        for i in range(4):
            u, v = _unit_pair(pts, i)
            extras.append(_corner_square(pts[i], u, v, 0.1))
    elif model and abs(angle - 90) > 2 and show_mark:
        u, _v = _unit_pair(pts, 0)
        extras.append(_corner_square(pts[0], u, (-u[1], u[0]), 0.12))
    letters = []
    if show_labels:
        centroid = (sum(p[0] for p in pts) / 4.0, sum(p[1] for p in pts) / 4.0)
        for index, letter in enumerate("ABCD"):
            mob = _fit_word(write, letter, floor * 0.75)
            direction = _norm(pts[index][0] - centroid[0], pts[index][1] - centroid[1])
            reach = max(float(mob.width), float(mob.height)) * 0.65 + 0.08
            mob.move_to(_pt(pts[index][0] + direction[0] * reach, pts[index][1] + direction[1] * reach))
            letters.append(mob)
    body = VGroup(*edges, *marks, *extras, *letters)
    body.vf_share = "quad"
    return body


def _grid_cue(stage: int, write: Any, floor: float) -> Any:
    """The construction stage the lesson just showed, at cue size."""
    from manim import Polygon, VGroup

    layout = construct_layout()
    scale = 0.0042
    corners = _scaled(layout["corners"], scale)
    dots = [
        _dot(point, 0.012, NAVY) for point in _scaled(layout["dots"], scale)
    ]
    for dot in dots:
        dot.set_fill(NAVY, opacity=0.45)
        dot.set_stroke(width=0)
    ab = _line(corners[0], corners[1], GOLD if stage == 1 else NAVY, 4)
    pieces = [*dots, ab]
    if stage >= 2:
        pieces.append(_line(corners[1], corners[2], NAVY, 4))
        pieces.append(_line(corners[3], corners[0], NAVY, 4))
        tool_pts = _scaled(layout["tool"], scale)
        tool = Polygon(
            *[_pt(*p) for p in tool_pts],
            color=GOLD,
            stroke_width=2,
            fill_color=CREAM,
            fill_opacity=0.96,
        )
        pieces.append(tool)
    if stage >= 3:
        pieces.append(_line(corners[2], corners[3], GOLD, 4))
    letters = []
    shown = "AB" if stage == 1 else "ABCD"
    centroid = (
        sum(p[0] for p in corners) / 4.0,
        sum(p[1] for p in corners) / 4.0,
    )
    for index, letter in enumerate("ABCD"):
        if letter not in shown:
            continue
        mob = _fit_word(write, letter, floor * 0.62)
        direction = _norm(corners[index][0] - centroid[0], corners[index][1] - centroid[1])
        reach = max(float(mob.width), float(mob.height)) * 0.7 + 0.05
        mob.move_to(_pt(
            corners[index][0] + direction[0] * reach,
            corners[index][1] + direction[1] * reach,
        ))
        letters.append(mob)
    body = VGroup(*pieces, *letters)
    # Same share as the other quadrilateral cues, so the three stages
    # keep one grid size.
    body.vf_share = "quad"
    return body
