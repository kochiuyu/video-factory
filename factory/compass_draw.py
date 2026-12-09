"""Four-direction rose and a map whose north arrow can leave the top of the page.

``turn`` on these pictures is a quarter-turn of the model, not a degree measure.
Zero keeps north at the top of the page. One quarter turns the north arrow to
the right. Letters stay upright. Manim is imported only when a picture is built.

Opt-in pictures, used only when a lesson asks for them:

- A map ``part`` of ``start`` rings the object you start from. ``reverse``
  rings P instead of O. The points themselves stay put.
- A rose ``part`` of ``face`` adds a facing arrow. The compass labels do not
  turn with it.
- ``mode`` ``route`` draws O, A, and B. North stays at the top of the page.
"""

from __future__ import annotations

import math

NAVY = "#0B1F3A"
GOLD = "#E0A83A"
GREEN = "#1F8A4C"
CREAM = "#F7F1E4"

# Screen directions, clockwise from up: north, east, south, west.
_DIRS = ((0.0, 1.0), (1.0, 0.0), (0.0, -1.0), (-1.0, 0.0))


def _init(board):
    board.vf_mid = []
    board.vf_later = []
    board.vf_fade = []
    board.vf_labels = []
    board.vf_lines = []
    board.vf_pivots = []
    board.vf_orbits = []
    board.vf_spin = 0.0
    board.vf_spin_step = 1
    board.vf_slide = None
    board.vf_slide_frac = 0.0
    board.vf_line = None
    board.vf_colors = []
    board.vf_mark = None
    board.vf_walk = None
    board.vf_hub = None
    board.vf_color_step = 1
    board.vf_reference = None
    board.vf_moves = []
    board.vf_page = None
    board.vf_page_top = None
    board.vf_north = None
    board.vf_north_label = None
    board.vf_o = None
    board.vf_p = None
    board.vf_pairs = []
    board.vf_shift = []
    board.vf_ring = None
    board.vf_finger = None
    board.vf_facing = None
    board.vf_return = []
    board.vf_outbound = []
    board.vf_a = None
    board.vf_b = None
    return board


def _pt(x, y):
    return (float(x), float(y), 0.0)


def _fit(mob, floor: float) -> None:
    """Bring a word to the type floor, including a word that started taller.

    ``styled`` is a fixed Manim size. On a narrow 9:16 frame that size is
    wider than the page, so a name has to come down to the floor before it
    is seated. The scene may still grow the finished picture.
    """
    height = float(mob.height)
    if floor > 0 and height > 0 and abs(height - floor) > 0.01:
        mob.scale(floor / height)


def _word(write, text: str, floor: float, color: str = NAVY):
    mob = write(str(text))
    _fit(mob, floor)
    mob.set_color(color)
    mob.set_z_index(6)
    return mob


def _along(mob, direction) -> float:
    """Half the label's box along a cardinal ray."""
    dx, dy = direction
    return abs(dx) * float(mob.width) / 2 + abs(dy) * float(mob.height) / 2


def _room_box() -> tuple[float, float]:
    """Width and height a picture can use before the scene would shrink it."""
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
    # Just inside the box the scene will accept, so labels are not shrunk.
    return cap * 0.97, room_h * 0.97


def _vec(index: int) -> tuple[float, float]:
    return _DIRS[index % 4]


def _arrow(start, end, color=NAVY, width=8, head_size=None):
    """A shaft plus a head. The shaft is the measurable direction."""
    from manim import Line, Polygon, VGroup

    sx, sy = float(start[0]), float(start[1])
    ex, ey = float(end[0]), float(end[1])
    dx, dy = ex - sx, ey - sy
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    head = min(0.22, length * 0.38) if head_size is None else head_size
    wide = head * 0.55
    base = _pt(ex - ux * head, ey - uy * head)
    shaft = Line(start, base, color=color, stroke_width=width)
    tip = Polygon(
        _pt(ex, ey),
        _pt(base[0] + px * wide, base[1] + py * wide),
        _pt(base[0] - px * wide, base[1] - py * wide),
        color=color,
        stroke_width=0,
        fill_color=color,
        fill_opacity=1,
    )
    group = VGroup(shaft, tip)
    group.vf_shaft = shaft
    group.vf_tail = start
    group.vf_head = end
    return group


def _hub(point):
    from manim import Circle

    dot = Circle(radius=0.01, stroke_width=0, fill_opacity=0)
    dot.move_to(point)
    return dot


def _clockwise(direction) -> tuple[float, float]:
    """Screen-clockwise perpendicular. Up turns toward the right."""
    dx, dy = direction
    return (dy, -dx)


def _box_inside(mob, half_w: float, half_h: float, margin: float) -> bool:
    return (
        float(mob.get_left()[0]) >= -half_w + margin
        and float(mob.get_right()[0]) <= half_w - margin
        and float(mob.get_bottom()[1]) >= -half_h + margin
        and float(mob.get_top()[1]) <= half_h - margin
    )


def _boxes_overlap(left, right, pad: float = 0.06) -> bool:
    return not (
        float(left.get_right()[0]) < float(right.get_left()[0]) - pad
        or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
        or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
        or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
    )


def _seat_n(label, tail, quarter: int, half_w: float, half_h: float) -> None:
    """Put N beside the arrow tail, inside the page and off the gold edge.

    The page does not turn with the arrow, so the side that stays inside
    changes with the quarter. A pure orbit swings N onto the top edge.
    """
    dx, dy = _vec(quarter)
    cw = _clockwise((dx, dy))
    sides = (cw, (-cw[0], -cw[1]), (-dx, -dy))
    gap = 0.14 + max(float(label.width), float(label.height)) / 2
    best = None
    for sx, sy in sides:
        for mul in (1.0, 1.3, 1.65):
            cx = tail[0] + sx * gap * mul
            cy = tail[1] + sy * gap * mul
            label.move_to(_pt(cx, cy))
            if not _box_inside(label, half_w, half_h, 0.10):
                continue
            # Stay next to this arrow, and prefer the seat nearer the middle.
            score = -(cx * cx + cy * cy)
            best = (score, cx, cy)
            break
    if best is None:
        label.move_to(_pt(tail[0], tail[1] - gap))
        return
    label.move_to(_pt(best[1], best[2]))


def _n_center(label, tail, quarter: int, half_w: float, half_h: float):
    saved = label.get_center()
    _seat_n(label, tail, quarter, half_w, half_h)
    point = (float(label.get_center()[0]), float(label.get_center()[1]))
    label.move_to(saved)
    return point


def _pose_centers(letter, name, direction, tip: float, gap: float):
    """Letter on the ray. The name stays with that letter and off the arrow.

    A wide name beyond a horizontal arm would eat the page, so it sits on the
    clockwise side and only steps out far enough to clear the arrowhead. A
    name on an upright arm sits further along the ray, where its width is
    centred and the page is taller.
    """
    dx, dy = direction
    px, py = _clockwise(direction)
    side = (px, py)
    letter_r = _along(letter, direction)
    letter_d = tip + gap + letter_r
    lx, ly = dx * letter_d, dy * letter_d
    wide_on_ray = _along(name, direction) > _along(name, side) + 0.02
    if not wide_on_ray:
        name_r = _along(name, direction)
        name_d = letter_d + letter_r + gap + name_r
        return (lx, ly), (dx * name_d, dy * name_d)
    # Beside the letter, fully off the shaft. A wide word may hang back
    # toward the hub, but it stays beside the arrow rather than on it.
    shift = _along(letter, side) + gap + _along(name, side)
    return (lx, ly), (lx + px * shift, ly + py * shift)


def _rose_span(letter_mobs, name_mobs, tip: float, gap: float, quarter: int):
    """Axis-aligned box of one rose pose, with the hub at the origin."""
    minx = miny = 1e9
    maxx = maxy = -1e9
    for index, (letter, name) in enumerate(zip(letter_mobs, name_mobs)):
        direction = _vec((index + quarter) % 4)
        (lx, ly), (nx, ny) = _pose_centers(letter, name, direction, tip, gap)
        for cx, cy, mob in ((lx, ly, letter), (nx, ny, name)):
            minx = min(minx, cx - float(mob.width) / 2)
            maxx = max(maxx, cx + float(mob.width) / 2)
            miny = min(miny, cy - float(mob.height) / 2)
            maxy = max(maxy, cy + float(mob.height) / 2)
    pad = 0.1
    for index in range(4):
        dx, dy = _vec((index + quarter) % 4)
        minx = min(minx, dx * tip - pad)
        maxx = max(maxx, dx * tip + pad)
        miny = min(miny, dy * tip - pad)
        maxy = max(maxy, dy * tip + pad)
    return minx, miny, maxx, maxy


def _rose_tip(letter_mobs, name_mobs, gap: float, turn: int) -> float:
    """Largest arrow whose start and end poses both fit at the type floor."""
    cap, room = _room_box()
    cap *= 0.96
    room *= 0.96
    quarters = [0]
    if turn % 4:
        quarters.append(turn % 4)
    lo, hi = 0.36, 1.35
    best = lo

    def fits(tip: float) -> bool:
        minx = miny = 1e9
        maxx = maxy = -1e9
        pad = 0.06
        for quarter in quarters:
            left, bottom, right, top = _rose_span(letter_mobs, name_mobs, tip, gap, quarter)
            minx, miny = min(minx, left), min(miny, bottom)
            maxx, maxy = max(maxx, right), max(maxy, top)
            boxes = []
            for index, (letter, name) in enumerate(zip(letter_mobs, name_mobs)):
                (lx, ly), (nx, ny) = _pose_centers(letter, name, _vec((index + quarter) % 4), tip, gap)
                boxes.append((lx - float(letter.width) / 2, ly - float(letter.height) / 2,
                              lx + float(letter.width) / 2, ly + float(letter.height) / 2))
                boxes.append((nx - float(name.width) / 2, ny - float(name.height) / 2,
                              nx + float(name.width) / 2, ny + float(name.height) / 2))
            for i, a in enumerate(boxes):
                for b in boxes[i + 1:]:
                    if a[2] + pad > b[0] and b[2] + pad > a[0] and a[3] + pad > b[1] and b[3] + pad > a[1]:
                        return False
        return (maxx - minx) <= cap and (maxy - miny) <= room

    for _ in range(18):
        tip = (lo + hi) / 2
        if fits(tip):
            best = tip
            lo = tip
        else:
            hi = tip
    return best


def rose_picture(labels: dict, write, floor: float, *, cue: bool = False):
    """Compass rose. Names and short forms stay with the matching arm."""
    from manim import Circle, VGroup

    part = str(labels.get("part") or "names")
    turn = int(labels.get("turn") or 0) % 4
    letters = list(labels.get("letters") or ["N", "E", "S", "W"])
    names = list(labels.get("names") or ["North", "East", "South", "West"])
    board = _init(VGroup())
    letter_mobs = [_word(write, text, floor, NAVY) for text in letters]
    name_mobs = [_word(write, text, floor, NAVY) for text in names]
    gap = max(0.20, floor * 0.42)
    shown_turn = 0 if part != "turn" else turn
    if cue:
        tip = 0.62
    else:
        tip = _rose_tip(letter_mobs, name_mobs, gap, shown_turn)
    start_quarter = 0 if (not cue and part == "turn") else turn
    for index, (letter, name) in enumerate(zip(letter_mobs, name_mobs)):
        screen = (index + start_quarter) % 4
        (lx, ly), (nx, ny) = _pose_centers(letter, name, _vec(screen), tip, gap)
        letter.move_to(_pt(lx, ly))
        name.move_to(_pt(nx, ny))
        letter.vf_dir = index
        name.vf_dir = index
        letter.vf_role = "letter"
        name.vf_role = "name"
    ring = Circle(radius=tip * 0.46, color=NAVY, stroke_width=5)
    ring.set_fill(opacity=0)
    hub = _hub(_pt(0, 0))
    arrows = []
    for index in range(4):
        screen = (index + start_quarter) % 4
        dx, dy = _vec(screen)
        color = GOLD if index == 0 else NAVY
        width = 12 if index == 0 else 7
        arrows.append(_arrow(_pt(0, 0), _pt(dx * tip, dy * tip), color, width))
    geometry = VGroup(ring, *arrows, hub)
    board.vf_lines = [arrow.vf_shaft for arrow in arrows]
    board.vf_labels = letter_mobs + name_mobs
    board.vf_pairs = list(zip(letter_mobs, name_mobs))
    board.vf_hub = hub
    board.vf_north = arrows[0]
    board.vf_north_label = letter_mobs[0]
    if part == "names" and not cue:
        board.vf_mid.extend(letter_mobs)
        for letter in letter_mobs:
            letter.set_opacity(0)
    if part == "order" and not cue:
        board.vf_colors.append((VGroup(arrows[0], letter_mobs[0], name_mobs[0]), GOLD))
        board.vf_colors.append((VGroup(arrows[2], letter_mobs[2], name_mobs[2]), GOLD))
        board.vf_colors.append((VGroup(arrows[1], letter_mobs[1], name_mobs[1]), GREEN))
        board.vf_colors.append((VGroup(arrows[3], letter_mobs[3], name_mobs[3]), GREEN))
    if part == "turn" and not cue and turn:
        board.vf_pivots = [(geometry, hub)]
        # Each name is seated for the arm it finishes on. A pure orbit would
        # swing a wide word back onto the arrow, so the letters slide to the
        # end seats while the arrows turn.
        moves = []
        for index, (letter, name) in enumerate(zip(letter_mobs, name_mobs)):
            final = (index + turn) % 4
            (lx, ly), (nx, ny) = _pose_centers(letter, name, _vec(final), tip, gap)
            # Invisible marks ride along with any later scale, so the slide
            # still ends on the seated name.
            for mob, point in ((letter, (lx, ly)), (name, (nx, ny))):
                mark = _hub(_pt(*point))
                mark.set_opacity(0)
                board.add(mark)
                moves.append((mob, mark))
        board.vf_moves = moves
        # Clockwise quarters: north leaves the top of the page toward the right.
        board.vf_spin = -math.radians(90 * turn)
        board.vf_spin_step = 0
        board.vf_colors.append((VGroup(arrows[0], letter_mobs[0], name_mobs[0]), GOLD))
        board.vf_colors.append((VGroup(arrows[2], letter_mobs[2], name_mobs[2]), GOLD))
        board.vf_colors.append((VGroup(arrows[1], letter_mobs[1], name_mobs[1]), GREEN))
        board.vf_colors.append((VGroup(arrows[3], letter_mobs[3], name_mobs[3]), GREEN))
        # Opposite pairs are marked after the turn, on the next line.
        board.vf_color_step = 1
    else:
        board.vf_color_step = 1
    if part in {"names", "order"} and not cue:
        from manim import Circle as WalkDot

        walker = WalkDot(radius=0.07, stroke_width=0, fill_color=GREEN, fill_opacity=1)
        walker.move_to(hub)
        walker.set_opacity(0)
        walker.set_z_index(7)
        marks = []
        for index in range(4):
            dx, dy = _vec(index)
            mark = _hub(_pt(dx * (tip + gap * 0.45), dy * (tip + gap * 0.45)))
            marks.append(mark)
        board.vf_walk = (walker, marks)
        board.add(walker, *marks)
    if not cue:
        # Hold room for the pose the turn ends on, so growing the opening
        # picture does not push the finished names into the title.
        minx = miny = 1e9
        maxx = maxy = -1e9
        quarters = [start_quarter]
        if part == "turn" and turn:
            quarters.append((start_quarter + turn) % 4)
        for quarter in quarters:
            left, bottom, right, top = _rose_span(letter_mobs, name_mobs, tip, gap, quarter)
            minx, miny = min(minx, left), min(miny, bottom)
            maxx, maxy = max(maxx, right), max(maxy, top)
        for x, y in ((minx, miny), (maxx, maxy)):
            mark = _hub(_pt(x, y))
            mark.set_opacity(0)
            board.add(mark)
    board.add(geometry, *letter_mobs, *name_mobs)
    return board


def rose_icon(write):
    """Small rose for the shapes hook. Letters only, north at the top."""
    from manim import Circle, VGroup

    tip = 0.85
    ring = Circle(radius=0.36, color=NAVY, stroke_width=6)
    ring.set_fill(opacity=0)
    arrows = []
    labels = []
    for index, text in enumerate(("N", "E", "S", "W")):
        dx, dy = _vec(index)
        arrows.append(_arrow(_pt(0, 0), _pt(dx * tip, dy * tip), GOLD if index == 0 else NAVY, 10 if index == 0 else 6))
        label = _word(write, text, 0.22, NAVY)
        label.move_to(_pt(dx * (tip + 0.28), dy * (tip + 0.28)))
        labels.append(label)
    return VGroup(ring, *arrows, *labels)


def _page(half_w: float, half_h: float):
    from manim import Line, Rectangle, VGroup

    sheet = Rectangle(
        width=half_w * 2,
        height=half_h * 2,
        stroke_color=NAVY,
        stroke_width=6,
        fill_color=CREAM,
        fill_opacity=1,
    )
    # The gold edge is the top of the page. It is not the north arrow.
    edge = Line(_pt(-half_w, half_h), _pt(half_w, half_h), color=GOLD, stroke_width=14)
    group = VGroup(sheet, edge)
    group.vf_top = edge
    return group


def _arm_map_turn(board, north, link, p_vis, p_label, o_label, o_vis, n_label, tail, turn, half_w, half_h):
    """Quarter-turns of the N arrow and of P. The page edge stays put.

    The same moves the existing map ``turn`` part already uses. A start
    picture calls this only when it also turns.
    """
    from manim import VGroup

    theta = -math.radians(90 * turn)
    tail_dot = _hub(_pt(*tail))
    board.add(tail_dot)
    board.vf_pivots = [(VGroup(north), tail_dot), (VGroup(link, p_vis), o_vis)]
    board.vf_orbits = [(p_label, o_vis), (o_label, o_vis)]
    end = _n_center(n_label, tail, turn, half_w, half_h)
    end_mark = _hub(_pt(*end))
    end_mark.set_opacity(0)
    board.add(end_mark)
    board.vf_moves = [(n_label, end_mark)]
    board.vf_spin = theta
    board.vf_spin_step = 0
    return theta


def _clear_of(label, at, radius: float, half_w: float, half_h: float) -> None:
    """Push a letter off a ring, and keep it on the page."""
    cx = float(label.get_center()[0])
    cy = float(label.get_center()[1])
    vx, vy = cx - float(at[0]), cy - float(at[1])
    dist = math.hypot(vx, vy) or 1.0
    need = radius + max(float(label.width), float(label.height)) / 2 + 0.14
    if dist < need:
        label.move_to(_pt(float(at[0]) + vx / dist * need, float(at[1]) + vy / dist * need))
    if _box_inside(label, half_w, half_h, 0.05):
        return
    # The far side of the point, still outside the ring.
    label.move_to(_pt(float(at[0]) - vx / dist * need, float(at[1]) - vy / dist * need))


def _approach(start, end, frac: float = 0.58):
    """A point along the segment, short of the far dot and its letter."""
    sx, sy = float(start[0]), float(start[1])
    ex, ey = float(end[0]), float(end[1])
    return _pt(sx + (ex - sx) * frac, sy + (ey - sy) * frac)


def map_picture(labels: dict, write, floor: float, *, cue: bool = False):
    """A page, an N arrow, and points O and P.

    The gold edge is the top of the page. It stays put when the arrow turns.
    """
    from manim import Line, VGroup

    direction = int(labels.get("direction") or 0) % 4
    turn = int(labels.get("turn") or 0) % 4
    part = str(labels.get("part") or "look")
    board = _init(VGroup())
    half_w, half_h = (1.7, 1.35) if cue else (2.35, 1.72)
    if not cue:
        cap, room = _room_box()
        fit = min(1.0, cap / (half_w * 2.2), room / (half_h * 2.2))
        half_w *= fit
        half_h *= fit
    else:
        fit = 1.0
    page = _page(half_w, half_h)
    board.vf_page = page
    board.vf_page_top = page.vf_top
    # Compass sits in the upper-right, inset so every quarter stays on the page.
    inset = (0.95 if cue else 1.15 * fit)
    inset = min(inset, half_w * 0.42, half_h * 0.42)
    tail = (half_w - inset, half_h - inset)
    arrow_len = 0.52 if cue else min(0.64 * fit, inset * 0.75)
    arrow_len = max(arrow_len, 0.34)
    show_quarter = 0 if (not cue and turn and part in {"turn", "start"}) else turn
    north_vec = _vec(show_quarter)
    north = _arrow(
        _pt(*tail),
        _pt(tail[0] + north_vec[0] * arrow_len, tail[1] + north_vec[1] * arrow_len),
        NAVY,
        12,
    )
    n_label = _word(write, "N", floor, NAVY)
    _seat_n(n_label, tail, show_quarter, half_w, half_h)
    n_label.vf_dir = 0
    n_label.vf_role = "letter"
    o_at = _pt(-0.15 if not cue else 0.0, -0.08)
    way = _vec((show_quarter + direction) % 4)
    reach = 1.05 if cue else min(1.05 * fit, half_w * 0.48, half_h * 0.48)
    p_at = _pt(o_at[0] + way[0] * reach, o_at[1] + way[1] * reach)
    o_dot = _hub(o_at)
    from manim import Circle

    o_vis = Circle(radius=0.08, stroke_color=NAVY, stroke_width=3, fill_color=GREEN, fill_opacity=1)
    o_vis.move_to(o_at)
    p_vis = Circle(radius=0.08, stroke_color=NAVY, stroke_width=3, fill_color=GOLD, fill_opacity=1)
    p_vis.move_to(p_at)
    link = Line(o_at, p_at, color="#7D8C99", stroke_width=5)
    o_label = _word(write, "O", floor, NAVY)
    p_label = _word(write, "P", floor, NAVY)
    # O sits on the far side of the dot, opposite the line to P.
    away = (-way[0], -way[1])
    o_gap = 0.18 + max(float(o_label.width), float(o_label.height)) / 2
    o_label.move_to(_pt(o_at[0] + away[0] * o_gap, o_at[1] + away[1] * o_gap))
    # Beside P, not further along the ray, so the letter stays inside the page.
    cw = _clockwise(way)
    p_gap = 0.18 + max(float(p_label.width), float(p_label.height)) / 2
    seated = None
    for sx, sy in (cw, (-cw[0], -cw[1])):
        for mul in (1.0, 1.35, 1.7):
            p_label.move_to(_pt(p_at[0] + sx * p_gap * mul, p_at[1] + sy * p_gap * mul))
            if not _box_inside(p_label, half_w, half_h, 0.06):
                continue
            if _boxes_overlap(p_label, o_label):
                continue
            centre = p_label.get_center()
            score = -(float(centre[0]) ** 2 + float(centre[1]) ** 2)
            if seated is None or score > seated[0]:
                seated = (score, float(centre[0]), float(centre[1]))
            break
    if seated is None:
        p_label.move_to(_pt(p_at[0] + cw[0] * p_gap, p_at[1] + cw[1] * p_gap))
    else:
        p_label.move_to(_pt(seated[1], seated[2]))
    o_label.vf_role = "o"
    p_label.vf_role = "p"
    extras = []
    if part == "model" or (cue and part == "model"):
        for index, text in enumerate(("N", "E", "S", "W")):
            if index == 0:
                continue
            screen = (show_quarter + index) % 4
            dx, dy = _vec(screen)
            extra = _word(write, text, floor, NAVY)
            extra.move_to(_pt(tail[0] + dx * (arrow_len + 0.36), tail[1] + dy * (arrow_len + 0.36)))
            extra.vf_dir = index
            extra.vf_role = "letter"
            extras.append(extra)
            if not cue:
                board.vf_fade.append(extra)
    board.vf_lines = [north.vf_shaft, link, page.vf_top]
    board.vf_labels = [n_label, o_label, p_label, *extras]
    board.vf_north = north
    board.vf_north_label = n_label
    board.vf_o = o_vis
    board.vf_p = p_vis
    board.vf_hub = o_vis
    if part == "look" or (cue and part != "start"):
        if not cue:
            board.vf_mid.extend((o_vis, o_label))
            board.vf_later.extend((p_vis, p_label, link))
    elif part == "turn" and turn:
        # O and P turn with the ray. N slides to a seat that stays inside
        # the page; orbiting it would park the letter on the gold edge.
        # The first line turns the page's arrow. The picture then holds.
        _arm_map_turn(
            board, north, link, p_vis, p_label, o_label, o_vis, n_label,
            tail, turn, half_w, half_h,
        )
    elif part == "model":
        board.vf_mid.extend((o_vis, o_label, p_vis, p_label, link))
    elif part == "start":
        # Same O and P either way. The ring marks where you start. A finger
        # then travels toward the other object. Neither point is moved.
        reverse = bool(labels.get("reverse"))
        if cue:
            # The page is already turned. A second spin would point N the wrong way.
            ring_at = p_vis.get_center() if reverse else o_vis.get_center()
            ring = Circle(radius=0.16, stroke_color=GREEN, stroke_width=7, fill_opacity=0)
            ring.move_to(ring_at)
            ring.set_z_index(4)
            if turn:
                north.set_color(GOLD)
                n_label.set_color(GOLD)
            _park(p_label, [n_label, o_label, o_vis, p_vis, ring], half_w, half_h)
            _park(o_label, [n_label, p_label, o_vis, p_vis, ring], half_w, half_h)
            board.vf_ring = ring
            extras = [ring]
            board.add(page, north, n_label, link, o_vis, p_vis, o_label, p_label, *extras)
            board.vf_share = "map"
            return board
        theta = 0.0
        if turn:
            theta = _arm_map_turn(
                board, north, link, p_vis, p_label, o_label, o_vis, n_label,
                tail, turn, half_w, half_h,
            )
            board.vf_colors.append((VGroup(north, n_label), GOLD))
            board.vf_color_step = 1
        end_p = _orbit(p_at, o_at, theta) if turn else p_at
        for at in (o_at, p_at, end_p):
            pad = Circle(radius=0.22, stroke_width=0, fill_opacity=0)
            pad.move_to(at)
            pad.set_opacity(0)
            board.add(pad)
        ring_at = end_p if reverse else o_at
        # Stroke only. set_opacity would fill the ring and hide the point.
        ring = Circle(radius=0.16, stroke_color=GREEN, stroke_width=7, fill_opacity=0)
        ring.set_stroke(opacity=0)
        ring.move_to(ring_at)
        ring.set_z_index(4)
        board.vf_ring = ring
        board.vf_reference = ring
        for label, at in ((o_label, o_at), (p_label, p_at)):
            _clear_of(label, at, 0.16, half_w, half_h)
        board.vf_stroke_in = [(2 if turn else 1, ring)]
        extras = [*extras, ring]
        if not turn:
            origin = end_p if reverse else o_at
            goal = o_at if reverse else end_p
            finger = Circle(radius=0.075, stroke_width=0, fill_color=GREEN, fill_opacity=1)
            finger.move_to(origin)
            finger.set_opacity(0)
            finger.set_z_index(6)
            # Sit just above the line so the stroke does not hide the fingertip.
            along = _approach(origin, goal, 0.48)
            dest = _hub(_pt(along[0], along[1] + 0.16))
            dest.set_opacity(0)
            board.add(dest)
            board.vf_finger = finger
            # One animation fades and moves it. A second animation on the
            # same dot would drop the fade.
            board.vf_shift.append((2, finger, dest))
            extras = [*extras, finger]
    board.add(page, north, n_label, link, o_vis, p_vis, o_label, p_label, *extras)
    if cue:
        board.vf_mid = []
        board.vf_later = []
        board.vf_fade = []
        board.vf_pivots = []
        board.vf_orbits = []
        board.vf_spin = 0.0
    return board


def _orbit(point, pivot, theta: float):
    from manim import np

    rel = np.array(point, dtype=float) - np.array(pivot, dtype=float)
    c, s = math.cos(theta), math.sin(theta)
    turned = np.array([rel[0] * c - rel[1] * s, rel[0] * s + rel[1] * c, 0.0])
    return np.array(pivot, dtype=float) + turned


def rose_cue(turn: int, write, floor: float, names: list[str]):
    picture = rose_picture(
        {
            "part": "names",
            "turn": int(turn) % 4,
            "names": names,
            "letters": ["N", "E", "S", "W"],
        },
        write,
        floor,
        cue=True,
    )
    for letter in picture.vf_labels:
        letter.set_opacity(1)
    picture.vf_share = "rose"
    return picture


def _park(label, avoid, half_w: float, half_h: float) -> None:
    """Slide a letter off a neighbour. Leave it when it is already clear."""
    home = label.get_center()
    blocked = [mob for mob in avoid if mob is not None]

    def clear() -> bool:
        if not _box_inside(label, half_w, half_h, 0.04):
            return False
        return not any(_boxes_overlap(label, mob, 0.12) for mob in blocked)

    if clear():
        return
    for dist in (0.16, 0.28, 0.42, 0.58):
        for step in range(8):
            ang = step * math.pi / 4
            label.move_to(_pt(float(home[0]) + math.cos(ang) * dist, float(home[1]) + math.sin(ang) * dist))
            if clear():
                return
    label.move_to(home)


def map_cue(direction: int, turn: int, write, floor: float, reverse: bool = False, start: bool = False):
    if start:
        picture = map_picture(
            {"direction": direction, "turn": turn, "part": "start", "reverse": reverse},
            write,
            floor,
            cue=True,
        )
        picture.vf_share = "map"
        return picture
    picture = map_picture(
        {"direction": direction, "turn": turn, "part": "look"},
        write,
        floor,
        cue=True,
    )
    if reverse:
        from manim import Circle

        ring = Circle(radius=0.14, stroke_color=GREEN, stroke_width=6, fill_opacity=0)
        ring.move_to(picture.vf_p.get_center())
        ring.set_z_index(4)
        picture.add(ring)
        picture.vf_ring = ring
    picture.vf_share = "map"
    return picture


def _rose_ready(labels: dict, write, floor: float, *, cue: bool):
    """A rose with every letter already showing. No walk and no paper turn."""
    shown = dict(labels)
    shown["part"] = "names"
    picture = rose_picture(shown, write, floor, cue=cue)
    for mob in picture.vf_labels:
        mob.set_opacity(1)
    picture.vf_mid = []
    picture.vf_later = []
    picture.vf_walk = None
    picture.vf_spin = 0.0
    picture.vf_pivots = []
    picture.vf_moves = []
    return picture


def _facing_arrow(screen: int, tip: float, *, cue: bool = False):
    """Green facing arrow, distinct from the gold north arm.

    The teaching arrow stays shorter than the north arm. A takeaway rose is
    small, and that short arrow disappears inside the hub, so the cue arrow
    starts outside the ring and runs past the compass arm.
    """
    from manim import Circle, VGroup

    dx, dy = _vec(screen)
    if cue:
        # Past the compass point, short of the letter on that arm.
        length = tip * 1.08
        start = tip * 0.62
        width = 6
        person_r = 0.045
        head_size = tip * 0.48
    else:
        length = max(0.28, tip * 0.58)
        start = 0.0
        width = 12
        person_r = 0.11
        head_size = None
    arrow = _arrow(
        _pt(dx * start, dy * start),
        _pt(dx * length, dy * length),
        GREEN,
        width,
        head_size,
    )
    person = Circle(radius=person_r, stroke_color=NAVY, stroke_width=3, fill_color=GREEN, fill_opacity=1)
    person.move_to(_pt(0, 0))
    person.set_z_index(6)
    for piece in arrow.get_family():
        piece.set_z_index(9)
    arrow.set_z_index(9)
    group = VGroup(arrow, person)
    group.vf_shaft = arrow.vf_shaft
    return group


def face_picture(labels: dict, write, floor: float, *, cue: bool = False):
    """Compass labels stay fixed. The facing arrow is a separate green mark."""
    turn = int(labels.get("turn") or 0) % 4
    facing = int(labels.get("facing") or 0) % 4
    picture = _rose_ready(labels, write, floor, cue=cue)
    north_len = 0.62
    shaft = picture.vf_north.vf_shaft
    north_len = math.hypot(
        float(shaft.get_end()[0] - shaft.get_start()[0]),
        float(shaft.get_end()[1] - shaft.get_start()[1]),
    ) or north_len
    reach = north_len
    head = getattr(picture.vf_north, "vf_head", None)
    if head is not None:
        reach = math.hypot(float(head[0]), float(head[1])) or north_len
    screen = (facing + turn) % 4
    # The teaching arrow is sized from the north shaft, so it stays shorter
    # than that arm. The cue is sized from the arrowhead, so it clears it.
    arrow = _facing_arrow(screen, reach if cue else north_len, cue=cue)
    picture.vf_facing = arrow
    picture.vf_face_dir = screen
    picture.vf_rose_turn = turn
    picture.vf_lines = list(picture.vf_lines) + [arrow.vf_shaft]
    picture.add(arrow)
    picture.vf_share = "face"
    return picture


def face_cue(facing: int, turn: int, write, floor: float, names: list[str]):
    picture = face_picture(
        {
            "part": "face",
            "turn": int(turn) % 4,
            "facing": int(facing) % 4,
            "names": names,
            "letters": ["N", "E", "S", "W"],
        },
        write,
        floor,
        cue=True,
    )
    return picture


def _leg(start, end, color, width=8):
    """An arrow that stops short of both dots, so the letters stay clear."""
    sx, sy = float(start[0]), float(start[1])
    ex, ey = float(end[0]), float(end[1])
    dx, dy = ex - sx, ey - sy
    length = math.hypot(dx, dy) or 1.0
    ux, uy = dx / length, dy / length
    gap = min(0.16, length * 0.18)
    return _arrow(
        _pt(sx + ux * gap, sy + uy * gap),
        _pt(ex - ux * gap, ey - uy * gap),
        color,
        width,
    )


def route_picture(labels: dict, write, floor: float, *, cue: bool = False):
    """O to A north, then A to B east. The return sits beside those legs.

    North stays at the top of the page. There is no line from O to B, so
    the route is not one diagonal.
    """
    from manim import Circle, VGroup

    part = str(labels.get("part") or "out")
    board = _init(VGroup())
    half_w, half_h = (1.55, 1.25) if cue else (2.35, 1.72)
    if not cue:
        cap, room = _room_box()
        fit = min(1.0, cap / (half_w * 2.2), room / (half_h * 2.2))
        half_w *= fit
        half_h *= fit
    page = _page(half_w, half_h)
    board.vf_page = page
    board.vf_page_top = page.vf_top
    inset = min(0.85 if cue else 1.05, half_w * 0.42, half_h * 0.38)
    tail = (half_w - inset, half_h - inset * 0.85)
    arrow_len = max(0.34, min(0.5, inset * 0.7))
    north = _arrow(_pt(*tail), _pt(tail[0], tail[1] + arrow_len), NAVY, 12)
    n_label = _word(write, "N", floor, NAVY)
    _seat_n(n_label, tail, 0, half_w, half_h)
    # O, A, B stay in this order on every route beat. A is north of O.
    # B is east of A, and stops short of the compass so B and N stay apart.
    # The return is offset so both strokes stay visible.
    span_n = min(half_h * 0.62, 1.2)
    ox = min(-0.15, tail[0] - 1.7)
    oy = min(-0.15, tail[1] - span_n - 0.35)
    o_at = _pt(ox, oy)
    a_at = _pt(ox, oy + span_n)
    b_x = min(ox + min(half_w * 0.5, 1.15), tail[0] - 0.95)
    if b_x < ox + 0.55:
        b_x = ox + 0.55
    b_at = _pt(b_x, a_at[1])
    offset = 0.22

    def dot(at, fill):
        mark = Circle(radius=0.08, stroke_color=NAVY, stroke_width=3, fill_color=fill, fill_opacity=1)
        mark.move_to(at)
        mark.set_z_index(5)
        return mark

    o_vis = dot(o_at, GREEN)
    a_vis = dot(a_at, GOLD)
    b_vis = dot(b_at, GOLD)
    o_label = _word(write, "O", floor, NAVY)
    a_label = _word(write, "A", floor, NAVY)
    b_label = _word(write, "B", floor, NAVY)
    o_label.move_to(_pt(ox - 0.34, oy))
    a_label.move_to(_pt(ox - 0.38, a_at[1]))
    # B sits above the east leg, clear of the return stroke underneath it.
    b_label.move_to(_pt(b_x, a_at[1] + 0.4))
    # N sits on the left of its arrow, clear of B and under the gold edge.
    n_label.move_to(_pt(tail[0] - 0.34, tail[1] + arrow_len * 0.35))
    if not _box_inside(n_label, half_w, half_h, 0.08) or _boxes_overlap(n_label, b_label, 0.08):
        _seat_n(n_label, tail, 0, half_w, half_h)
    for label, mark in ((o_label, o_vis), (a_label, a_vis), (b_label, b_vis)):
        if _boxes_overlap(label, mark, 0.04):
            label.shift((0, -0.24, 0))
    north_leg = _leg(o_at, a_at, NAVY, 8)
    east_leg = _leg(a_at, b_at, NAVY, 8)
    # Return sits east of the north leg and south of the east leg.
    west_leg = _leg(_pt(b_at[0], b_at[1] - offset), _pt(a_at[0] + offset, a_at[1] - offset), GREEN, 8)
    south_leg = _leg(_pt(a_at[0] + offset, a_at[1] - offset), _pt(o_at[0] + offset, o_at[1]), GREEN, 8)
    board.vf_north = north
    board.vf_north_label = n_label
    board.vf_o = o_vis
    board.vf_a = a_vis
    board.vf_b = b_vis
    board.vf_hub = o_vis
    board.vf_outbound = [north_leg, east_leg]
    board.vf_return = [west_leg, south_leg]
    board.vf_lines = [north.vf_shaft, north_leg.vf_shaft, east_leg.vf_shaft, west_leg.vf_shaft, south_leg.vf_shaft, page.vf_top]
    board.vf_labels = [n_label, o_label, a_label, b_label]
    # Both pictures include the return strokes, so scaling does not move
    # O, A, or B between the outward beat and the way back.
    for mob in board.vf_return:
        mob.set_opacity(0)
    show_return = cue and part == "back"
    if show_return:
        for mob in board.vf_return:
            mob.set_opacity(1)
    # Three spoken lines. Out: the north leg, the compass check, then east.
    # Back: hold the route, then west, then south.
    board.vf_route_steps = [[], [], []]
    board.vf_route_gold = None
    if not cue and part == "out":
        for mob in (north_leg, a_vis, a_label):
            mob.set_opacity(0)
        for mob in (east_leg, b_vis, b_label):
            mob.set_opacity(0)
        board.vf_route_steps = [
            [north_leg, a_vis, a_label],
            [],
            [east_leg, b_vis, b_label],
        ]
        board.vf_route_gold = (1, VGroup(north, n_label))
    elif not cue and part == "back":
        board.vf_route_steps = [[], [west_leg], [south_leg]]
    board.add(
        page, north, n_label,
        north_leg, east_leg, west_leg, south_leg,
        o_vis, a_vis, b_vis, o_label, a_label, b_label,
    )
    board.vf_share = "route"
    return board


def route_cue(part: str, write, floor: float):
    picture = route_picture({"part": part}, write, floor, cue=True)
    return picture
