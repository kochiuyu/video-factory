"""Openings for the P2 angle scene. Manim is imported only when a picture is built.

The opening mark is a fixed arc. A longer side runs past that arc, so a longer
drawing does not look like a larger opening. Degree numbers are not drawn.
"""

from __future__ import annotations

import math
from typing import Any

NAVY = "#0B1F3A"
GOLD = "#E0A83A"
GREEN = "#1F8A4C"
CREAM = "#F4E2B0"

# The arc stays inside the shortest side this scene allows (length 40).
_ARC = {False: 0.46, True: 0.34}
_ARM = {False: 0.36, True: 0.28}
_DOT = 0.07


def ray_units(length: float, portrait: bool) -> float:
    """Side length in Manim units. The opening arc does not use this."""
    scale = 0.92 if portrait else 1.32
    return scale * (float(length) / 95.0)


def _dist(a: Any, b: Any) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


def _wrap(delta: float) -> float:
    while delta > math.pi:
        delta -= 2 * math.pi
    while delta < -math.pi:
        delta += 2 * math.pi
    return delta


def _fit_floor(mob: Any, floor: float) -> None:
    height = float(mob.height)
    if floor > 0 and height > 0 and height < floor:
        mob.scale(floor / height)


def _heading_of(start: Any, end: Any) -> float:
    return math.atan2(float(end[1]) - float(start[1]), float(end[0]) - float(start[0]))


def _visible_far(parts: Any, vertex: Any) -> Any:
    far = None
    best = -1.0
    for part in parts:
        try:
            opacity = float(part.get_stroke_opacity())
        except Exception:
            opacity = 1.0
        if opacity < 0.15:
            continue
        for pt in (part.get_start(), part.get_end()):
            dist = _dist(pt, vertex)
            if dist > best:
                best = dist
                far = pt
    return far


def measure_opening(group: Any) -> float:
    """Degrees between the two visible sides."""
    vertex = group.vf_dot.get_center()
    dirs = []
    for parts in group.vf_sides:
        far = _visible_far(parts, vertex)
        if far is None:
            continue
        dx = float(far[0]) - float(vertex[0])
        dy = float(far[1]) - float(vertex[1])
        norm = math.hypot(dx, dy) or 1.0
        dirs.append((dx / norm, dy / norm))
    if len(dirs) < 2:
        return 0.0
    dot = max(-1.0, min(1.0, dirs[0][0] * dirs[1][0] + dirs[0][1] * dirs[1][1]))
    return math.degrees(math.acos(dot))


def measure_radius(group: Any) -> float:
    """Radius of the opening arc, from the shared point to the arc."""
    vertex = group.vf_dot.get_center()
    arc = group.vf_arc
    points = list(arc.get_points()) if arc is not None else []
    if not points:
        return 0.0
    dists = [_dist(pt, vertex) for pt in points]
    return sum(dists) / len(dists)


def side_length(group: Any, index: int) -> float:
    vertex = group.vf_dot.get_center()
    far = _visible_far(group.vf_sides[index], vertex)
    if far is None:
        return 0.0
    return _dist(far, vertex)


def side_heading(group: Any, index: int) -> float:
    vertex = group.vf_dot.get_center()
    far = _visible_far(group.vf_sides[index], vertex)
    if far is None:
        return 0.0
    return _heading_of(vertex, far)


def reference_headings(group: Any) -> list[float]:
    """Direction of each arm of the right-angle corner."""
    if group.vf_reference is None:
        return []
    vertex = group.vf_dot.get_center()
    headings = []
    for arm in group.vf_reference.vf_arms:
        far = arm.get_end()
        if _dist(arm.get_start(), vertex) > _dist(far, vertex):
            far = arm.get_start()
        headings.append(_heading_of(vertex, far))
    return headings


def _endpoint(degrees: float, dist: float) -> tuple[float, float, float]:
    rad = math.radians(degrees)
    return (dist * math.cos(rad), dist * math.sin(rad), 0.0)


def _build_angle(
    opening: float,
    length: float,
    turn: float,
    portrait: bool,
    *,
    color: str,
    stroke: float,
    wedge: str,
    reference: bool,
    end_length: float | None = None,
) -> Any:
    """One opening. The arc radius ignores ``length``."""
    from manim import Arc, Circle, Line, Polygon, Sector, VGroup

    units = ray_units(length, portrait)
    end_units = units if end_length is None else ray_units(end_length, portrait)
    short = min(units, end_units)
    long = max(units, end_units)
    # The core passes the arc. The extra piece is only the change in side length.
    arc_r = _ARC[portrait]
    core = max(arc_r + 0.16, short)
    if long < core:
        core = long
    origin = (0.0, 0.0, 0.0)
    sector = Sector(
        radius=arc_r,
        angle=math.radians(opening),
        start_angle=0,
        color=wedge,
        fill_color=wedge,
        fill_opacity=0.55,
        stroke_width=0,
    )
    arc = Arc(
        radius=arc_r,
        start_angle=0,
        angle=math.radians(opening),
        color=NAVY,
        stroke_width=6,
    )
    sides = []
    stretch_in = []
    stretch_out = []
    for deg in (0.0, float(opening)):
        core_line = Line(origin, _endpoint(deg, core), color=color, stroke_width=stroke)
        parts = [core_line]
        if long - core > 0.05:
            extra = Line(
                _endpoint(deg, core),
                _endpoint(deg, long),
                color=color,
                stroke_width=stroke,
            )
            parts.append(extra)
            # Start length is ``length``. End length is ``end_length`` when set.
            if end_length is not None and end_units > units + 0.04:
                extra.set_stroke(opacity=0)
                stretch_in.append(extra)
            elif end_length is not None and end_units + 0.04 < units:
                stretch_out.append(extra)
        sides.append(parts)
    dot = Circle(
        radius=_DOT,
        stroke_width=3,
        stroke_color=NAVY,
        fill_color=GREEN,
        fill_opacity=1,
    )
    pieces = [sector, arc]
    ref = None
    if reference:
        arm = _ARM[portrait]
        square = Polygon(
            origin,
            (arm, 0.0, 0.0),
            (arm, arm, 0.0),
            (0.0, arm, 0.0),
            color=GOLD,
            stroke_width=5,
            fill_color=CREAM,
            fill_opacity=0.96,
        )
        arm_a = Line(origin, (arm, 0.0, 0.0), color=GOLD, stroke_width=8)
        arm_b = Line(origin, (0.0, arm, 0.0), color=GOLD, stroke_width=8)
        ref = VGroup(square, arm_a, arm_b)
        ref.vf_arms = [arm_a, arm_b]
        pieces.append(ref)
    for parts in sides:
        pieces.extend(parts)
    pieces.append(dot)
    visual = VGroup(*pieces)
    if turn:
        visual.rotate(math.radians(turn), about_point=origin)
    visual.vf_dot = dot
    visual.vf_sides = sides
    visual.vf_arc = arc
    visual.vf_wedge = sector
    visual.vf_reference = ref
    visual.vf_opening = float(opening)
    visual.vf_length = float(length)
    visual.vf_color = color
    visual.vf_stretch_in = stretch_in
    visual.vf_stretch_out = stretch_out
    return visual


def _seat_label(label: Any, visual: Any, margin: float) -> None:
    """Put the name under the drawing, clear of the sides and of a small turn."""
    bottom = float(visual.get_bottom()[1]) - margin
    center = float(visual.get_center()[0])
    label.move_to((center, bottom - 0.14 - float(label.height) / 2.0, 0.0))


def _kind_rule(above: Any, below: Any) -> Any:
    """A short rule between two stacked kinds, clear of both names."""
    from manim import Line

    word = above.vf_label
    top = float(word.get_bottom()[1]) if word is not None else float(above.get_bottom()[1])
    bot = float(below.vf_visual.get_top()[1])
    y = top - (top - bot) * 0.62
    x0 = min(float(above.get_left()[0]), float(below.get_left()[0]))
    x1 = max(float(above.get_right()[0]), float(below.get_right()[0]))
    span = (x1 - x0) * 0.42
    mid = (x0 + x1) / 2.0
    return Line((mid - span / 2.0, y, 0.0), (mid + span / 2.0, y, 0.0), color=NAVY, stroke_width=4)


def _divider(portrait: bool, left: Any, right: Any) -> Any:
    """A short rule in the gap. ``left`` is the upper card when the frame is tall."""
    from manim import Line

    if portrait:
        y = (float(left.get_bottom()[1]) + float(right.get_top()[1])) / 2.0
        x0 = min(float(left.get_left()[0]), float(right.get_left()[0]))
        x1 = max(float(left.get_right()[0]), float(right.get_right()[0]))
        span = (x1 - x0) * 0.62
        mid = (x0 + x1) / 2.0
        return Line((mid - span / 2.0, y, 0.0), (mid + span / 2.0, y, 0.0), color=NAVY, stroke_width=4)
    x = (float(left.get_right()[0]) + float(right.get_left()[0])) / 2.0
    y0 = min(float(left.get_bottom()[1]), float(right.get_bottom()[1]))
    y1 = max(float(left.get_top()[1]), float(right.get_top()[1]))
    span = (y1 - y0) * 0.62
    mid = (y0 + y1) / 2.0
    return Line((x, mid - span / 2.0, 0.0), (x, mid + span / 2.0, 0.0), color=NAVY, stroke_width=4)


def angle_icon() -> Any:
    """A small opening for the shapes hook. No degree mark."""
    picture = _build_angle(55, 95, 0, False, color=NAVY, stroke=8, wedge=GOLD, reference=False)
    return picture


def angle_cue(opening: int, turn: int, length: int, reference: bool) -> Any:
    """One opening for a takeaway row. No degree mark.

    ``vf_share`` keeps every cue on one scale, so a longer side stays longer
    and the opening arc stays the same size from row to row.
    """
    picture = _build_angle(
        float(opening),
        float(length),
        float(turn),
        False,
        color=NAVY,
        stroke=7,
        wedge=GOLD,
        reference=bool(reference),
    )
    picture.vf_share = "angle"
    return picture


def _label(write: Any, text: str, floor: float, color: str) -> Any:
    mob = write(text)
    _fit_floor(mob, floor)
    mob.set_color(color)
    return mob


def angle_board(labels: dict[str, Any], write: Any, portrait: bool, floor: float) -> Any:
    """The picture for one angle beat. Start poses are already separated."""
    from manim import DOWN, RIGHT, VGroup

    mode = str(labels.get("mode") or "one")
    words = labels.get("words") or {}
    board = VGroup()
    board.vf_angles = []
    board.vf_labels = []
    board.vf_divider = None
    board.vf_fade_divider = False
    board.vf_moving = None
    board.vf_hinge_sweep = 0.0
    board.vf_align = None
    board.vf_spins = []
    board.vf_spin_step = 0
    board.vf_later = []
    board.vf_mid = []
    board.vf_stretch_in = []
    board.vf_stretch_out = []
    board.vf_mark_fit = None

    def adopt(visual: Any, name: str | None, margin: float) -> Any:
        label = None
        if name:
            label = _label(write, name, floor, visual.vf_color)
            _seat_label(label, visual, margin)
            board.vf_labels.append(label)
        card_parts = [visual] if label is None else [visual, label]
        card = VGroup(*card_parts)
        card.vf_visual = visual
        card.vf_dot = visual.vf_dot
        card.vf_color = visual.vf_color
        card.vf_sides = visual.vf_sides
        card.vf_arc = visual.vf_arc
        card.vf_reference = visual.vf_reference
        card.vf_opening = visual.vf_opening
        card.vf_label = label
        board.vf_angles.append(card)
        return card

    if mode == "kinds":
        openings = list(labels.get("openings") or [45, 90, 130])
        lengths = list(labels.get("lengths") or [80, 120, 70])
        names = list(labels.get("kind_names") or ["", "", ""])
        spins = (20, -16, 24)
        cards = []
        for opening, length, name, spin in zip(openings, lengths, names, spins):
            end = length + 40 if length < 100 else length - 40
            visual = _build_angle(
                float(opening),
                float(length),
                0,
                portrait,
                color=NAVY,
                stroke=8,
                wedge=GOLD,
                reference=abs(float(opening) - 90) < 0.5,
                end_length=float(end),
            )
            margin = ray_units(max(length, end), portrait) * abs(math.sin(math.radians(spin))) + 0.16
            card = adopt(visual, str(name), margin)
            cards.append(card)
            board.vf_spins.append((visual, visual.vf_dot, math.radians(spin)))
            board.vf_stretch_in.extend(visual.vf_stretch_in)
            board.vf_stretch_out.extend(visual.vf_stretch_out)
        board.vf_spin_step = 2
        row = VGroup(*cards)
        row.arrange(DOWN if portrait else RIGHT, buff=0.55)
        if portrait and len(cards) >= 2:
            # Sit the rule in the open gap, not under the name like an underline.
            marks = [_kind_rule(above, below) for above, below in zip(cards, cards[1:])]
            board.vf_divider = VGroup(*marks)
            board.add(row, board.vf_divider)
        else:
            board.add(row)
        return board

    opening = float(labels.get("a") or 60)
    length = float(labels.get("length") or 95)
    turn = float(labels.get("turn") or 0)
    reference = bool(labels.get("reference"))

    if mode == "pair":
        raw_b = labels.get("b")
        other = float(raw_b) if raw_b is not None else opening
        lengths = list(labels.get("lengths") or [length, length])
        overlay = bool(labels.get("overlay"))
        first = _build_angle(
            opening, float(lengths[0]), 0, portrait,
            color=NAVY, stroke=8, wedge=GOLD, reference=False,
        )
        second = _build_angle(
            other, float(lengths[1]), turn, portrait,
            color=GREEN if overlay else NAVY,
            stroke=14 if overlay else 8,
            wedge=CREAM if overlay else GOLD,
            reference=False,
        )
        # Overlay keeps the names in a legend so they do not ride along and
        # land on the drawing. A side-by-side pair keeps a name under each one.
        name_a = str(words.get("a") or "A")
        name_b = str(words.get("b") or "B")
        pair_spin = 0.0 if overlay else 16.0
        margin = 0.12
        if pair_spin:
            longer = max(float(lengths[0]), float(lengths[1]))
            margin = ray_units(longer, portrait) * math.sin(math.radians(pair_spin)) + 0.18
        if overlay:
            card_a = adopt(first, None, 0.0)
            card_b = adopt(second, None, 0.0)
        else:
            card_a = adopt(first, name_a, margin)
            card_b = adopt(second, name_b, margin)
        if overlay:
            # Names stay under the angle that does not move, so the aligned
            # pair and its legend finish together.
            board.vf_align = (second, first)
            board.vf_fade_divider = True
            legend_a = _label(write, name_a, floor, NAVY)
            legend_b = _label(write, name_b, floor, GREEN)
            legend = VGroup(legend_a, legend_b).arrange(RIGHT, buff=0.55)
            legend.next_to(card_a, DOWN, buff=0.28)
            if portrait:
                card_b.next_to(legend, DOWN, buff=0.36)
            else:
                card_b.next_to(card_a, RIGHT, buff=0.7)
            board.vf_labels.extend((legend_a, legend_b))
            board.add(legend)
        else:
            card_b.next_to(card_a, DOWN if portrait else RIGHT, buff=0.5)
            board.vf_spins = [
                (first, first.vf_dot, math.radians(pair_spin)),
                (second, second.vf_dot, math.radians(pair_spin)),
            ]
            board.vf_spin_step = 3
        if overlay and portrait:
            # The names sit between the two openings. The rule stays in the
            # gap under the names, and it fades once the openings line up.
            from manim import Line

            y = (float(legend.get_bottom()[1]) + float(card_b.get_top()[1])) / 2.0
            x0 = min(float(card_a.get_left()[0]), float(card_b.get_left()[0]))
            x1 = max(float(card_a.get_right()[0]), float(card_b.get_right()[0]))
            span = (x1 - x0) * 0.5
            mid = (x0 + x1) / 2.0
            divider = Line(
                (mid - span / 2.0, y, 0.0),
                (mid + span / 2.0, y, 0.0),
                color=NAVY,
                stroke_width=4,
            )
        else:
            divider = _divider(portrait, card_a, card_b)
        board.vf_divider = divider
        board.add(card_a, card_b, divider)
        return board

    visual = _build_angle(
        opening, length, turn, portrait,
        color=NAVY, stroke=8, wedge=GOLD, reference=reference,
    )
    card = adopt(visual, None, 0.0)
    if mode == "hinge":
        start = min(16.0, opening * 0.35)
        if opening - start < 14:
            start = max(8.0, opening - 14.0)
        board.vf_moving = visual.vf_sides[1][0]
        board.vf_hinge_sweep = math.radians(opening - start)
        board.vf_later = [visual.vf_wedge, visual.vf_arc]
    if reference:
        board.vf_mid = [visual.vf_reference]
        if abs(opening - 90) < 0.5:
            board.vf_mark_fit = visual.vf_arc
    board.add(card)
    return board


def hinge_close(board: Any) -> None:
    """Fold the moving side in. Called after the picture is fitted."""
    if board.vf_moving is None or board.vf_hinge_sweep <= 0:
        return
    dot = board.vf_angles[0].vf_dot.get_center()
    board.vf_moving.rotate(-board.vf_hinge_sweep, about_point=dot)


def align_animation(moving: Any, target: Any) -> Any:
    """Swing the tracing onto the other opening: shared point, then one side."""
    from manim import MoveToTarget

    moving.generate_target()
    origin = moving.vf_dot.get_center()
    dest = target.vf_dot.get_center()
    delta = _wrap(side_heading(target, 0) - side_heading(moving, 0))
    moving.target.rotate(delta, about_point=origin)
    moving.target.shift(dest - origin)
    return MoveToTarget(moving)
