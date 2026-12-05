"""Right solids with marked faces, base traces, and labels.

Used only by the opt-in ``solid_faces`` scene. ``shape_draw.solid_picture``
is unchanged, so ``solid_shape``, the shapes hook, and solid takeaway cues
keep their current drawing path.
"""

from __future__ import annotations

import math

from shape_draw import CREAM, GOLD, NAVY, SIDE, _equator_half, _round_outline

GREEN = "#1F8A4C"
PAPER = "#FFF8EA"
BACK = "#A87420"


class _V:
    def __init__(self, x: float, y: float, z: float):
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)

    def screen(self) -> tuple[float, float, float]:
        # Cabinet projection. Depth runs up and to the right. Negative z is near.
        return (self.x + self.z * 0.52, self.y + self.z * 0.30, 0.0)


def _ngon(n: int, radius: float, y: float) -> list[_V]:
    """A regular base. One edge faces the child, so a side is not a sharp point."""
    points = []
    for index in range(n):
        angle = -math.pi / 2 + math.pi / n + index * (2 * math.pi / n)
        points.append(_V(radius * math.cos(angle), y, radius * math.sin(angle)))
    return points


def _mean_screen(points: list[_V]) -> tuple[float, float, float]:
    screens = [point.screen() for point in points]
    count = float(len(screens))
    return (
        sum(point[0] for point in screens) / count,
        sum(point[1] for point in screens) / count,
        0.0,
    )


def _poly(points: list[tuple[float, float, float]], fill: str, opacity: float = 1):
    from manim import Polygon

    mob = Polygon(
        *points,
        color=NAVY,
        stroke_width=5,
        fill_color=fill,
        fill_opacity=opacity,
    )
    return _round_outline(mob)


def _stroke_copy(mob):
    """A green rim on one face. The fill underneath stays the face colour."""
    copy = mob.copy()
    copy.set_fill(opacity=0)
    copy.set_stroke(GREEN, width=8, opacity=1)
    copy.set_z_index(4)
    return copy


def _join_ends(near: list[_V], far: list[_V], near_fill: str, far_fill: str, side_fill: str):
    """Two matching ends and the quads between them. The near end is drawn last."""
    from manim import VGroup

    quads = []
    for index in range(len(near)):
        quad = [near[index], near[(index + 1) % len(near)], far[(index + 1) % len(far)], far[index]]
        depth = sum(point.z for point in quad) / 4.0
        quads.append((depth, quad))
    quads.sort(key=lambda item: item[0], reverse=True)
    far_face = _poly([point.screen() for point in far], far_fill)
    faces = [far_face]
    lateral = []
    front_depth = min(item[0] for item in quads)
    for depth, quad in quads:
        fill = side_fill if depth <= front_depth + 0.05 else BACK
        face = _poly([point.screen() for point in quad], fill)
        faces.append(face)
        lateral.append((depth, face, quad))
    near_face = _poly([point.screen() for point in near], near_fill)
    faces.append(near_face)
    group = VGroup(*faces)
    front = min(lateral, key=lambda item: item[0])
    return group, near_face, far_face, front


def _triangle_end(x: float, z: float, scale: float = 1.0) -> list[_V]:
    return [
        _V(x - 0.72 * scale, -0.5 * scale, z),
        _V(x + 0.72 * scale, -0.5 * scale, z),
        _V(x, 0.68 * scale, z),
    ]


def _prism(n: int, lie: bool = False):
    if n == 3 and not lie:
        near = _triangle_end(0.0, -0.2)
        far = _triangle_end(0.42, 0.72, 0.82)
        group, base, other, front = _join_ends(near, far, GOLD, CREAM, SIDE)
        return {
            "group": group,
            "faces": {"B": base, "Bp": other, "L": front[1]},
            "anchors": {
                "B": _mean_screen(near),
                "Bp": _mean_screen(far),
                "L": _mean_screen(front[2]),
            },
        }
    if lie:
        left = _end_gon(n, 0.7, -0.95) if n != 3 else [
            _V(-0.95, -0.55, -0.42), _V(-0.95, -0.55, 0.48), _V(-0.95, 0.62, 0.02),
        ]
        right = _end_gon(n, 0.7, 0.95) if n != 3 else [
            _V(0.95, -0.5, -0.38), _V(0.95, -0.5, 0.42), _V(0.95, 0.55, 0.02),
        ]
        group, base, other, front = _join_ends(left, right, CREAM, GOLD, SIDE)
        return {
            "group": group,
            "faces": {"B": base, "Bp": other, "L": front[1]},
            "anchors": {
                "B": _mean_screen(left),
                "Bp": _mean_screen(right),
                "L": _mean_screen(front[2]),
            },
        }
    bottom = _ngon(n, 0.78, -0.62)
    top = _ngon(n, 0.78, 0.62)
    group, base, other, front = _join_ends(top, bottom, CREAM, SIDE, GOLD)
    return {
        "group": group,
        "faces": {"B": base, "Bp": other, "L": front[1]},
        "anchors": {
            "B": _mean_screen(top),
            "Bp": min(bottom, key=lambda point: point.z).screen(),
            "L": _mean_screen(front[2]),
        },
    }


def _end_gon(n: int, radius: float, x: float) -> list[_V]:
    """A base standing at one end of a solid that is lying on its side."""
    points = []
    for index in range(n):
        angle = -math.pi / 2 + math.pi / n + index * (2 * math.pi / n)
        points.append(_V(x, radius * math.cos(angle), radius * math.sin(angle)))
    return points


def _pyramid(n: int, lie: bool = False):
    from manim import VGroup

    if lie:
        base = _end_gon(n, 0.78, -0.85)
        apex = _V(1.0, 0.05, 0.0)
    else:
        base = _ngon(n, 0.95, -0.42)
        apex = _V(0.18, 1.05, 0.28)
    triangles = []
    for index in range(n):
        tri = [base[index], base[(index + 1) % n], apex]
        depth = sum(point.z for point in tri) / 3.0
        triangles.append((depth, tri))
    triangles.sort(key=lambda item: item[0], reverse=True)
    base_face = _poly([point.screen() for point in base], SIDE)
    faces = [base_face]
    drawn = []
    front = triangles[-1][0]
    for depth, tri in triangles:
        fill = GOLD if depth <= front + 0.12 else BACK
        face = _poly([point.screen() for point in tri], fill)
        faces.append(face)
        drawn.append((depth, face, tri))
    # The base rim stays visible, so the trace is not the only place the base appears.
    faces.append(_poly([point.screen() for point in base], SIDE, opacity=0))
    group = VGroup(*faces)
    front_face = min(drawn, key=lambda item: item[0])
    anchor_b = min(base, key=lambda point: point.z).screen()
    if lie:
        anchor_b = _mean_screen(base)
    return {
        "group": group,
        "faces": {"B": base_face, "L": front_face[1]},
        "anchors": {"B": anchor_b, "L": _mean_screen(front_face[2])},
    }


def _cylinder():
    from manim import Ellipse, Rectangle, VGroup

    body = _round_outline(Rectangle(
        width=1.55, height=1.28, color=NAVY, stroke_width=5,
        fill_color=GOLD, fill_opacity=1,
    ))
    top = _round_outline(Ellipse(
        width=1.55, height=0.42, color=NAVY, stroke_width=5,
        fill_color=CREAM, fill_opacity=1,
    ))
    top.shift((0, 0.64, 0))
    bottom = _round_outline(Ellipse(
        width=1.55, height=0.42, color=NAVY, stroke_width=5,
        fill_color=SIDE, fill_opacity=1,
    ))
    bottom.shift((0, -0.64, 0))
    group = VGroup(bottom, body, top)
    return {
        "group": group,
        "faces": {"B": top, "Bp": bottom, "C": body},
        "anchors": {
            "B": (float(top.get_center()[0]), float(top.get_top()[1]) - 0.06, 0.0),
            "Bp": (float(bottom.get_center()[0]), float(bottom.get_bottom()[1]) + 0.06, 0.0),
            "C": (float(body.get_right()[0]) - 0.08, float(body.get_center()[1]), 0.0),
        },
    }


def _cone():
    from manim import Ellipse, Polygon, VGroup

    body = _round_outline(Polygon(
        (-0.78, -0.42, 0), (0.78, -0.42, 0), (0, 1.08, 0),
        color=NAVY, stroke_width=5, fill_color=GOLD, fill_opacity=1,
    ))
    base = _round_outline(Ellipse(
        width=1.56, height=0.42, color=NAVY, stroke_width=5,
        fill_color=SIDE, fill_opacity=1,
    ))
    base.shift((0, -0.42, 0))
    group = VGroup(body, base)
    return {
        "group": group,
        "faces": {"B": base, "C": body},
        "anchors": {
            "B": (0.0, float(base.get_bottom()[1]) + 0.05, 0.0),
            "C": (0.42, 0.28, 0.0),
        },
    }


def _sphere():
    from manim import Circle, VGroup

    ball = _round_outline(Circle(
        radius=0.92, color=NAVY, stroke_width=5, fill_color=GOLD, fill_opacity=1,
    ))
    shine = Circle(radius=0.2, color=CREAM, stroke_width=0, fill_color=CREAM, fill_opacity=1)
    shine.shift((-0.26, 0.3, 0))
    group = VGroup(ball, _equator_half(False), _equator_half(True), shine)
    return {
        "group": group,
        "faces": {"C": ball},
        "anchors": {"C": (0.55, 0.15, 0.0)},
    }


def _model(family: str, n: int, lie: bool = False):
    if family == "prism":
        return _prism(n, lie)
    if family == "pyramid":
        return _pyramid(n, lie)
    if family == "cylinder":
        built = _cylinder()
    elif family == "cone":
        built = _cone()
    else:
        return _sphere()
    if lie:
        built["group"].rotate(-math.pi / 2)
        for key, face in built["faces"].items():
            built["anchors"][key] = (
                float(face.get_center()[0]),
                float(face.get_center()[1]),
                0.0,
            )
    return built


def _overlap(one, other, pad: float = 0.02) -> bool:
    return not (
        float(one.get_right()[0]) < float(other.get_left()[0]) - pad
        or float(other.get_right()[0]) < float(one.get_left()[0]) - pad
        or float(one.get_top()[1]) < float(other.get_bottom()[1]) - pad
        or float(other.get_top()[1]) < float(one.get_bottom()[1]) - pad
    )


def _direction(anchor, center):
    from manim import DOWN, LEFT, RIGHT, UP

    dx = float(anchor[0]) - float(center[0])
    dy = float(anchor[1]) - float(center[1])
    if abs(dx) >= abs(dy):
        return RIGHT if dx >= 0 else LEFT
    return UP if dy >= 0 else DOWN


def _fit_floor(mob, floor: float):
    height = float(mob.height)
    if floor > 0 and height > 0 and height < floor:
        mob.scale(floor / height)
    return mob


def _place_tag(tag, anchor, solid, floor: float):
    _fit_floor(tag, floor)
    center = solid.get_center()
    direction = _direction(anchor, center)
    tag.move_to(anchor)
    extent = float(tag.width) / 2.0 if abs(float(direction[0])) > 0.5 else float(tag.height) / 2.0
    tag.shift(direction * (extent + 0.36))
    for _ in range(18):
        if not _overlap(tag, solid, 0.2):
            break
        tag.shift(direction * 0.06)
    return tag


def _separate(tags, solid):
    from manim import DOWN, LEFT, RIGHT, UP

    order = (RIGHT, LEFT, UP, DOWN)
    for _ in range(10):
        hit = False
        for index, left in enumerate(tags):
            for right in tags[index + 1:]:
                if not _overlap(left, right, 0.1):
                    continue
                hit = True
                delta = right.get_center() - left.get_center()
                if float(delta[0]) ** 2 + float(delta[1]) ** 2 < 1e-6:
                    delta = UP
                else:
                    length = math.hypot(float(delta[0]), float(delta[1]))
                    delta = delta / length
                right.shift(delta * 0.08)
                left.shift(delta * -0.04)
        if not hit:
            break
    for tag in tags:
        center = solid.get_center()
        direction = _direction(tag.get_center(), center)
        for _ in range(10):
            if not _overlap(tag, solid, 0.12):
                break
            tag.shift(direction * 0.06)
        _ = order


def _leader(anchor, tag):
    from manim import Line

    center = tag.get_center()
    dx = float(anchor[0]) - float(center[0])
    dy = float(anchor[1]) - float(center[1])
    half_w = max(float(tag.width) / 2.0, 0.01)
    half_h = max(float(tag.height) / 2.0, 0.01)
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        start = (float(center[0]), float(center[1]) - half_h, 0.0)
    else:
        scale = max(abs(dx) / half_w, abs(dy) / half_h)
        start = (float(center[0]) + dx / scale, float(center[1]) + dy / scale, 0.0)
    line = Line(start, anchor, color=NAVY, stroke_width=2.5)
    line.set_z_index(3)
    return line


def _flat_trace(family: str, n: int):
    """A stroke on a sheet of paper. It is flat, and it is not the solid."""
    from manim import Circle, Polygon, RoundedRectangle, VGroup

    if family in {"cylinder", "cone", "sphere"}:
        from manim import Line

        steps = 28
        shape = VGroup(*[
            Line(
                (0.42 * math.cos(2 * math.pi * index / steps), 0.42 * math.sin(2 * math.pi * index / steps), 0),
                (0.42 * math.cos(2 * math.pi * (index + 1) / steps), 0.42 * math.sin(2 * math.pi * (index + 1) / steps), 0),
                color=NAVY,
                stroke_width=5,
            ).set_fill(opacity=0)
            for index in range(steps)
        ])
    else:
        points = []
        count = max(3, n)
        # A flat side sits on the bottom, so a 4-sided trace is a square.
        for index in range(count):
            angle = -math.pi / 2 + math.pi / count + index * (2 * math.pi / count)
            points.append((0.46 * math.cos(angle), 0.46 * math.sin(angle), 0.0))
        from manim import Line

        shape = VGroup(*[
            Line(points[index], points[(index + 1) % count], color=NAVY, stroke_width=5).set_fill(opacity=0)
            for index in range(count)
        ])
    pad = RoundedRectangle(
        width=float(shape.width) + 0.46,
        height=float(shape.height) + 0.46,
        corner_radius=0.08,
        stroke_color=NAVY,
        stroke_width=3,
        fill_color=PAPER,
        fill_opacity=1,
    )
    shape.move_to(pad)
    group = VGroup(pad, shape)
    group.vf_trace = shape
    group.vf_paper = pad
    return group


def _shift_clear(mob, blocker, portrait: bool):
    from manim import DOWN, RIGHT

    direction = DOWN if portrait else RIGHT
    for _ in range(24):
        if not _overlap(mob, blocker, 0.18):
            break
        mob.shift(direction * 0.08)


def _dress(built, spec, write, floor: float, stick: bool):
    """Labels sit outside the finished solid. They are not spun onto it afterwards."""
    from manim import VGroup

    solid = built["group"]
    part = str(spec.get("part") or "")
    show = list(spec.get("show") or [])
    tags = []
    leaders = []
    marks = []
    tagged = {}
    for key in show:
        face = built["faces"].get(key)
        anchor = built["anchors"].get(key)
        if face is None or anchor is None:
            continue
        tag = write(str((spec.get("tags") or {}).get(key) or key), 42)
        tag.set_z_index(5)
        _place_tag(tag, anchor, solid, floor)
        tags.append(tag)
        tagged[key] = tag
        if part == key:
            marks.append(_stroke_copy(face))
    _separate(tags, solid)
    for key, tag in tagged.items():
        leaders.append(_leader(built["anchors"][key], tag))
    extras = [*marks, *leaders, *tags]
    group = VGroup(solid, *extras) if stick else VGroup(solid)
    return group, solid, tags, tagged, extras


def face_card(spec: dict, write, floor: float, portrait: bool, labels_now: bool = False):
    """One right solid, its labels, and an optional paper trace.

    A turn lays the same solid on its side. B stays on the base. The upright
    drawing fades out and the side drawing fades in, so the label is not
    spun into the faces. The trace is a sheet of paper beside that solid.
    """
    from manim import DOWN, RIGHT, VGroup

    family = str(spec.get("family") or "prism")
    count = int(spec.get("n") or 4)
    turn = float(spec.get("turn") or 0)
    lie = abs(turn) >= 45 and family != "sphere"
    # A pair already arrives with its labels. A single solid reveals them next.
    stick = lie or labels_now
    shown, solid, tags, tagged, extras = _dress(_model(family, count, lie), spec, write, floor, stick)
    upright = None
    if lie and not labels_now:
        upright, _up_solid, _up_tags, _up_map, _up_extra = _dress(
            _model(family, count, False), spec, write, floor, True,
        )
        if float(upright.height) > 0 and float(shown.height) > 0:
            upright.scale(float(shown.height) / float(upright.height))
        upright.move_to(shown)
    outline = None
    caption = None
    if spec.get("outline"):
        outline = _flat_trace(family, count)
        outline.next_to(shown, DOWN if portrait else RIGHT, buff=0.36)
        # A base label can sit on the same side as a stacked trace. Push the
        # paper past the label so B or B′ stays on the solid.
        blockers = [shown]
        if upright is not None:
            blockers.append(upright)
        if not stick:
            blockers.extend(extras)
        for blocker in blockers:
            _shift_clear(outline, blocker, portrait)
        if spec.get("view"):
            caption = write(str(spec.get("view_word") or "View"), 36)
            _fit_floor(caption, floor)
            caption.next_to(outline, DOWN, buff=0.1)
            caption.set_z_index(5)
    name = None
    if spec.get("named") and str(spec.get("name") or "").strip():
        name = write(str(spec.get("name")), 36)
        _fit_floor(name, floor * 0.92)
        name.set_z_index(5)
    pieces = [piece for piece in (upright, shown, *(extras if not stick else []), outline, caption) if piece is not None]
    block = VGroup(*pieces)
    if name is not None:
        name.next_to(block, DOWN, buff=0.14)
        if outline is not None and _overlap(name, outline, 0.06):
            name.next_to(outline, DOWN, buff=0.12)
        block = VGroup(block, name)
    block.vf_spin = None
    block.vf_pivot = solid
    block.vf_solid = solid
    block.vf_shown = shown
    block.vf_tags = tags
    block.vf_tag_map = tagged
    block.vf_outline = outline
    block.vf_name = name
    block.vf_caption = caption
    block.vf_family = family
    block.vf_later = [mob for mob in (outline, caption, name) if mob is not None]
    block.vf_hide = [upright] if upright is not None else []
    if lie and not labels_now:
        block.vf_mid = [shown]
    else:
        block.vf_mid = [] if stick else extras
    return block


def faces_board(labels: dict, write, portrait: bool, floor: float):
    """One solid, or two solids with a divider between them."""
    from manim import DOWN, LEFT, Line, RIGHT, UP, VGroup

    specs = list(labels.get("cards") or [])
    side_by_side = len(specs) > 1
    cards = [
        face_card(spec, write, floor, portrait, labels_now=side_by_side)
        for spec in specs
    ]
    divider = None
    if len(cards) == 2:
        if portrait:
            pair = VGroup(cards[0], cards[1]).arrange(DOWN, buff=0.62)
            divider = Line(LEFT, RIGHT, color=NAVY, stroke_width=5)
            gap_y = (float(cards[0].get_bottom()[1]) + float(cards[1].get_top()[1])) / 2.0
            divider.set_length(max(float(cards[0].width), float(cards[1].width)) * 0.92)
            divider.move_to((float(pair.get_center()[0]), gap_y, 0.0))
        else:
            pair = VGroup(cards[0], cards[1]).arrange(RIGHT, buff=0.62)
            divider = Line(DOWN, UP, color=NAVY, stroke_width=5)
            gap_x = (float(cards[0].get_right()[0]) + float(cards[1].get_left()[0])) / 2.0
            divider.set_length(max(float(cards[0].height), float(cards[1].height)) * 0.92)
            divider.move_to((gap_x, float(pair.get_center()[1]), 0.0))
        divider.set_z_index(2)
        board = VGroup(pair, divider)
    else:
        board = cards[0]
    board.vf_cards = cards
    board.vf_divider = divider
    board.vf_spin = None
    board.vf_turn = float(specs[0].get("turn") or 0) if len(cards) == 1 else 0.0
    board.vf_tags = [tag for card in cards for tag in card.vf_tags]
    board.vf_solids = [card.vf_solid for card in cards]
    board.vf_outlines = [card.vf_outline for card in cards if card.vf_outline is not None]
    board.vf_later = [mob for card in cards for mob in card.vf_later]
    board.vf_hide = [mob for card in cards for mob in card.vf_hide]
    if len(cards) == 2:
        # Second solid, then the traces. Each solid keeps the labels it arrived with.
        board.vf_mid = [cards[1].vf_shown, divider]
    else:
        board.vf_mid = list(cards[0].vf_mid)
    return board
