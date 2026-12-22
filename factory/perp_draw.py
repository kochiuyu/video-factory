"""Perpendicular lines and the shortest connection to a line.

Manim is imported only when a picture is built. Drawing sizes are not spoken
and are not written on the picture. A longer connection stays a longer line;
the right-angle mark stays a small square.
"""

from __future__ import annotations

import math

NAVY = "#0B1F3A"
GOLD = "#E0A83A"
GREEN = "#1F8A4C"
CREAM = "#F4E2B0"
INK = "#143024"

# Point P sits this far off the line. Neighbours sit further along it, so a
# sloping connection is plainly longer than the perpendicular one.
_HEIGHT = 1.28
_GAP = 1.52


def _init(board):
    board.vf_mid = []
    board.vf_later = []
    board.vf_fade = []
    board.vf_labels = []
    board.vf_lines = []
    board.vf_pivots = []
    board.vf_orbits = []
    board.vf_spin = 0.0
    board.vf_spin_step = 2
    board.vf_slide = None
    board.vf_slide_frac = 0.0
    board.vf_line = None
    board.vf_colors = []
    board.vf_mark = None
    board.vf_walk = None
    board.vf_hub = None
    board.vf_color_step = 1
    board.vf_reference = None
    board.vf_perp = None
    board.vf_slopes = []
    board.vf_points = []
    return board


def _pt(x, y):
    return (float(x), float(y), 0.0)


def _room_box() -> tuple[float, float]:
    """Width and height a picture can use before the scene would shrink it.

    Labels are drawn at the type floor. Shrinking the whole picture would
    shrink those labels, so the geometry stays inside this box.
    """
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


def _fit_factor(width: float, height: float) -> float:
    cap, room = _room_box()
    if width <= 0 or height <= 0:
        return 1.0
    return min(1.0, cap / width, room / height)


def _fit(mob, floor: float) -> None:
    height = float(mob.height)
    if floor > 0 and height > 0 and height < floor:
        mob.scale(floor / height)


def _word(write, text: str, floor: float, color: str = NAVY):
    mob = write(str(text))
    _fit(mob, floor)
    mob.set_color(color)
    mob.set_z_index(6)
    return mob


def _unit(deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    return math.cos(rad), math.sin(rad)


def _line(start, end, color=NAVY, width=8):
    from manim import Line

    return Line(start, end, color=color, stroke_width=width)


def _dot(point, radius=0.075):
    from manim import Circle

    dot = Circle(
        radius=radius,
        stroke_color=NAVY,
        stroke_width=3,
        fill_color=GREEN,
        fill_opacity=1,
    )
    dot.move_to(point)
    dot.set_z_index(4)
    return dot


def _square(origin, ax, ay, bx, by, size: float):
    """A filled right-angle mark. The arms follow the two lines."""
    from manim import Polygon, VGroup

    o = _pt(origin[0], origin[1])
    p = _pt(origin[0] + ax * size, origin[1] + ay * size)
    q = _pt(origin[0] + bx * size, origin[1] + by * size)
    r = _pt(p[0] + bx * size, p[1] + by * size)
    poly = Polygon(
        o, p, r, q,
        color=GOLD,
        stroke_width=5,
        fill_color=CREAM,
        fill_opacity=0.96,
    )
    arm_a = _line(o, p, GOLD, 8)
    arm_b = _line(o, q, GOLD, 8)
    group = VGroup(poly, arm_a, arm_b)
    group.vf_arms = [arm_a, arm_b]
    group.set_z_index(3)
    return group


def _hub(point):
    from manim import Circle

    dot = Circle(radius=0.01, stroke_width=0, fill_opacity=0)
    dot.move_to(point)
    return dot


def _setsquare(leg: float):
    """Right triangle with its right-angle corner at the origin, one leg on +x."""
    from manim import Polygon, VGroup

    corner = _pt(0, 0)
    along = _pt(leg, 0)
    up = _pt(0, leg)
    tri = Polygon(
        corner, along, up,
        color=NAVY,
        stroke_width=6,
        fill_color="#D7E4F2",
        fill_opacity=0.92,
    )
    mark = _square((0, 0), 1, 0, 0, 1, leg * 0.22)
    edge = _line(corner, up, NAVY, 7)
    corner_dot = _dot(corner, 0.012)
    corner_dot.set_fill(opacity=0)
    corner_dot.set_stroke(opacity=0)
    group = VGroup(tri, mark, edge, corner_dot)
    group.vf_corner_dot = corner_dot
    group.vf_edge = edge
    group.set_z_index(3)
    return group


def _ruler():
    from manim import Rectangle

    bar = Rectangle(
        width=5.1,
        height=0.22,
        stroke_color=NAVY,
        stroke_width=4,
        fill_color=GOLD,
        fill_opacity=0.85,
    )
    bar.move_to(_pt(0, -0.36))
    return bar


def _seat_clear(label, lines, direction, gap=0.08) -> None:
    """Nudge a label along ``direction`` until it misses every line."""
    from manim import np

    step = np.array([direction[0], direction[1], 0.0], dtype=float)
    norm = float(np.linalg.norm(step)) or 1.0
    step = step / norm * 0.06
    for _ in range(12):
        if not _hits(label, lines, gap):
            return
        label.shift(step)


def _hits(label, lines, pad: float) -> bool:
    left = float(label.get_left()[0]) - pad
    right = float(label.get_right()[0]) + pad
    bottom = float(label.get_bottom()[1]) - pad
    top = float(label.get_top()[1]) + pad
    for line in lines:
        if _segment_hits(
            float(line.get_start()[0]), float(line.get_start()[1]),
            float(line.get_end()[0]), float(line.get_end()[1]),
            left, right, bottom, top,
        ):
            return True
    return False


def _segment_hits(ax, ay, bx, by, left, right, bottom, top) -> bool:
    def inside(x, y):
        return left <= x <= right and bottom <= y <= top

    if inside(ax, ay) or inside(bx, by):
        return True

    def crosses(x3, y3, x4, y4):
        den = (ax - bx) * (y3 - y4) - (ay - by) * (x3 - x4)
        if abs(den) < 1e-9:
            return False
        t = ((ax - x3) * (y3 - y4) - (ay - y3) * (x3 - x4)) / den
        u = ((ax - x3) * (ay - by) - (ay - y3) * (ax - bx)) / den
        return 0 <= t <= 1 and 0 <= u <= 1

    return any((
        crosses(left, bottom, right, bottom),
        crosses(right, bottom, right, top),
        crosses(right, top, left, top),
        crosses(left, top, left, bottom),
    ))


def cross_picture(turn: float, reference: bool, *, cue: bool = False):
    """Two lines meeting at a right angle. ``turn`` rotates the pair."""
    from manim import VGroup

    half = 1.15 if cue else 1.55
    if not cue:
        half *= _fit_factor(half * 2.15, half * 2.15)
    board = _init(VGroup())
    hub = _hub(_pt(0, 0))
    first = _line(_pt(-half, 0), _pt(half, 0), width=10)
    second = _line(_pt(0, -half), _pt(0, half), width=10)
    geometry = VGroup(first, second, hub)
    board.vf_lines = [first, second]
    board.vf_hub = hub
    if reference:
        mark = _square((0, 0), 1, 0, 0, 1, 0.34 if cue else 0.42)
        geometry.add(mark)
        board.vf_reference = mark
        # A green fill, not a second colour animation. Colour and opacity on
        # the same mark cancel, and the corner disappears.
        mark.set_fill(GREEN, opacity=0.92)
        mark.set_stroke(GREEN, width=8, opacity=1)
        mark.set_z_index(5)
        board.vf_mid.append(mark)
    if turn:
        board.vf_pivots = [(geometry, hub)]
        board.vf_spin = math.radians(float(turn))
        board.vf_spin_step = 2
    board.add(geometry)
    if cue:
        # A takeaway cue is the finished pair, already turned, square showing.
        if turn:
            geometry.rotate(math.radians(float(turn)), about_point=hub.get_center())
        board.vf_pivots = []
        board.vf_spin = 0.0
        board.vf_mid = []
        if board.vf_reference is not None:
            board.vf_reference.set_stroke(color=GREEN, width=8)
        board.vf_mark = None
    return board


def construct_picture(off: bool, write, floor: float):
    """Set square on the line. ``off`` puts P off the line and slides the tool."""
    from manim import DashedLine, VGroup

    board = _init(VGroup())
    leg = 1.45
    fit = _fit_factor(5.3, leg + 1.15)
    leg *= fit
    base = _line(_pt(-2.55 * fit, 0), _pt(2.55 * fit, 0), width=10)
    ruler = _ruler()
    ruler.scale(fit, about_point=_pt(0, 0))
    tool = _setsquare(leg)
    board.vf_line = base
    board.vf_lines = [base]
    board.vf_tool = tool
    board.vf_slide = tool
    board.vf_slide_frac = 0.34
    if off:
        # P sits on the upright short edge, not past the set square.
        p_point = _pt(0, leg * 0.68)
        drawn = DashedLine(
            _pt(0, 0), _pt(0, leg * 0.92),
            color=INK, stroke_width=7, dash_length=0.12,
        )
        label_at = _pt(-0.58, leg * 0.68)
        nudge = (-1, 0.05)
    else:
        p_point = _pt(0, 0)
        drawn = DashedLine(_pt(0, -0.15), _pt(0, leg + 0.35), color=INK, stroke_width=7, dash_length=0.12)
        label_at = _pt(-0.72 * max(fit, 0.55), 0.48)
        nudge = (-1, 0.35)
    point = _dot(p_point, 0.08)
    label = _word(write, "P", floor, NAVY)
    label.move_to(label_at)
    _seat_clear(label, [base, drawn], nudge, gap=0.1)
    board.vf_labels = [label]
    board.vf_points = [point]
    board.vf_later = [drawn]
    board.vf_lines.append(drawn)
    board.add(ruler, base, drawn, tool, point, label)
    return board


def _reserve_spin(board, geometry, labels, hub, turn: float) -> None:
    """Keep a turned drawing inside the title.

    The turn is about the hub, not the middle of the box, so the finished
    line can climb into the title. Scale about the hub until both poses fit,
    and hold invisible corners so the scene does not grow the picture back.
    """
    from manim import DL, DR, UL, UR, np

    theta = math.radians(turn)
    centre = np.array(hub.get_center(), dtype=float)

    def corners(group):
        found = []
        for mob in group:
            for direction in (UL, UR, DL, DR):
                found.append(np.array(mob.get_corner(direction), dtype=float))
        return found

    def union(group):
        pts = corners(group)
        spun = [_orbit(point, centre, theta) for point in pts]
        everything = pts + spun
        minx = min(float(point[0]) for point in everything)
        maxx = max(float(point[0]) for point in everything)
        miny = min(float(point[1]) for point in everything)
        maxy = max(float(point[1]) for point in everything)
        return minx, miny, maxx, maxy

    cap, room = _room_box()
    # The real title is often taller than the estimate used for the room.
    cap *= 0.84
    room *= 0.84
    minx, miny, maxx, maxy = union(list(geometry) + list(labels))
    width = max(maxx - minx, 0.1)
    height = max(maxy - miny, 0.1)
    factor = min(1.0, cap / width, room / height)
    if factor < 0.995:
        geometry.scale(factor, about_point=centre)
        for label in labels:
            moved = centre + (np.array(label.get_center(), dtype=float) - centre) * factor
            label.move_to(moved)
        minx, miny, maxx, maxy = union(list(geometry) + list(labels))
    for x, y in ((minx, miny), (maxx, maxy)):
        mark = _hub(_pt(x, y))
        mark.set_opacity(0)
        board.add(mark)


def distance_picture(labels: dict, write, floor: float, *, cue: bool = False):
    """P joined to A, B, and C. The perpendicular connection is the shortest."""
    from manim import VGroup

    foot = int(labels.get("foot") or 0)
    turn = float(labels.get("turn") or 0)
    reference = bool(labels.get("reference"))
    part = str(labels.get("part") or "compare")
    span = 2 * (_GAP + 0.9)
    tall = _HEIGHT + 1.35
    # A quarter-turn swaps the long side onto the short side of the page.
    if cue:
        fit = 1.0
    elif part == "spin" or turn:
        fit = _fit_factor(max(span, tall), max(span, tall))
    else:
        fit = _fit_factor(span, tall)
    gap = _GAP * fit
    height = _HEIGHT * fit
    xs = (-gap, 0.0, gap)
    names = ("A", "B", "C")
    board = _init(VGroup())
    half = gap + 0.7 * fit
    base = _line(_pt(-half, 0), _pt(half, 0), width=10)
    hub = _hub(_pt(0, height * 0.45))
    px = xs[foot]
    p_point = _pt(px, height)
    dots = [_dot(_pt(x, 0), 0.07) for x in xs]
    p_dot = _dot(p_point, 0.08)
    perp = _line(p_point, _pt(px, 0), NAVY, 10)
    slopes = []
    for index, x in enumerate(xs):
        if index == foot:
            continue
        slopes.append(_line(p_point, _pt(x, 0), "#3D5A73", 7))
    square = None
    if reference:
        # Sit the square on the open side of the foot, toward the middle.
        side = 1.0 if foot < 2 else -1.0
        if foot == 1:
            side = 1.0
        square = _square((px, 0), side, 0, 0, 1, 0.30 * fit)
    end_labels = []
    for name, x, _mark in zip(names, xs, dots):
        label = _word(write, name, floor * (0.82 if cue else 1.0), NAVY)
        outward = -1.0 if x < px else 1.0
        if abs(x - px) < 1e-6:
            # The foot label sits opposite the set-square mark.
            outward = -side if square is not None else 1.0
        label.move_to(_pt(
            x + outward * (0.22 + float(label.width) / 2),
            -0.22 - float(label.height) / 2,
        ))
        _seat_clear(label, [base, perp, *slopes], (outward or 0, -1), gap=0.1)
        end_labels.append(label)
    p_label = _word(write, "P", floor * (0.82 if cue else 1.0), NAVY)
    p_label.move_to(_pt(px, height + 0.08 + float(p_label.height) / 2))
    _seat_clear(p_label, [perp, *slopes], (0, 1), gap=0.08)
    labels_row = end_labels + [p_label]
    geometry = VGroup(base, perp, *slopes, *dots, p_dot, hub)
    if square is not None:
        geometry.add(square)
    board.vf_line = base
    board.vf_lines = [base, perp, *slopes]
    board.vf_perp = perp
    board.vf_slopes = slopes
    board.vf_reference = square
    board.vf_hub = hub
    board.vf_labels = labels_row
    board.vf_points = dots + [p_dot]
    if part == "shortest":
        for slope in slopes:
            board.vf_later.append(slope)
        if square is not None:
            board.vf_colors.append((square, GREEN))
    elif part == "spin":
        board.vf_pivots = [(geometry, hub)]
        board.vf_orbits = [(label, hub) for label in labels_row]
        board.vf_spin = math.radians(turn)
        board.vf_spin_step = 0
        if square is not None:
            board.vf_mark = square
        _reserve_spin(board, geometry, labels_row, hub, turn)
    else:
        board.vf_mid.extend(slopes)
        board.vf_mid.append(perp)
        perp.set_opacity(0)
    if cue:
        if turn:
            geometry.rotate(math.radians(turn), about_point=hub.get_center())
            for label in labels_row:
                label.move_to(_orbit(label.get_center(), hub.get_center(), math.radians(turn)))
        for slope in slopes:
            slope.set_opacity(1)
        if perp.get_stroke_opacity() < 0.5:
            perp.set_opacity(1)
        board.vf_mid = []
        board.vf_later = []
        board.vf_pivots = []
        board.vf_orbits = []
        board.vf_spin = 0.0
        board.vf_colors = []
        board.vf_mark = None
    board.add(geometry, *labels_row)
    return board


def _orbit(point, pivot, theta: float):
    from manim import np

    rel = np.array(point) - np.array(pivot)
    c, s = math.cos(theta), math.sin(theta)
    turned = np.array([rel[0] * c - rel[1] * s, rel[0] * s + rel[1] * c, 0.0])
    return np.array(pivot) + turned


def _cue_still(board):
    """A takeaway picture is the finished drawing, with nothing left to slide in."""
    for mob in list(getattr(board, "vf_later", []) or []):
        mob.set_opacity(1)
    board.vf_mid = []
    board.vf_later = []
    board.vf_slide = None
    board.vf_pivots = []
    board.vf_orbits = []
    board.vf_spin = 0.0
    board.vf_colors = []
    return board


def _compact_construct(off: bool, write, floor: float):
    """One set-square drawing sized for half of a takeaway row.

    The teaching picture is a full-frame ruler. Two of those side by side
    shrink until the point off the line no longer reads, so this copy keeps
    a short line and a set square large enough to see.
    """
    from manim import DashedLine, VGroup

    board = _init(VGroup())
    leg = 0.78
    base = _line(_pt(-0.95, 0), _pt(0.95, 0), width=7)
    ruler = _ruler()
    ruler.scale(0.36)
    ruler.move_to(_pt(0, -0.22))
    tool = _setsquare(leg)
    nudge: tuple[int, float]
    if off:
        p_point = _pt(0, leg * 0.62)
        drawn = DashedLine(_pt(0, 0), _pt(0, leg * 0.88), color=INK, stroke_width=5, dash_length=0.08)
        label_at = _pt(-0.42, leg * 0.62)
        nudge = (-1, 0)
    else:
        p_point = _pt(0, 0)
        drawn = DashedLine(_pt(0, 0.05), _pt(0, leg * 0.95), color=INK, stroke_width=5, dash_length=0.08)
        label_at = _pt(-0.46, 0.28)
        nudge = (-1, 0.2)
    point = _dot(p_point, 0.055)
    label = _word(write, "P", min(floor, 0.16), NAVY)
    label.move_to(label_at)
    _seat_clear(label, [base, drawn], nudge, gap=0.06)
    board.vf_labels = [label]
    board.vf_points = [point]
    board.vf_lines = [base, drawn]
    board.vf_tool = tool
    board.add(ruler, base, drawn, tool, point, label)
    return board


def construct_pair(write, floor: float):
    """The on-line and off-line constructions, side by side on one row."""
    from manim import RIGHT, VGroup

    left = _compact_construct(False, write, floor)
    right = _compact_construct(True, write, floor)
    pair = VGroup(left, right)
    pair.arrange(RIGHT, buff=0.18)
    pair.vf_share = "construct"
    pair.vf_labels = list(left.vf_labels) + list(right.vf_labels)
    pair.vf_points = list(left.vf_points) + list(right.vf_points)
    pair.vf_lines = list(left.vf_lines) + list(right.vf_lines)
    return pair


def cross_cue(turn: int, reference: bool):
    picture = cross_picture(float(turn), bool(reference), cue=True)
    picture.vf_share = "cross"
    return picture


def distance_cue(foot: int, turn: int, reference: bool, write, floor: float):
    picture = distance_picture(
        {"foot": foot, "turn": turn, "reference": reference, "part": "compare"},
        write,
        floor,
        cue=True,
    )
    picture.vf_share = "distance"
    return picture
