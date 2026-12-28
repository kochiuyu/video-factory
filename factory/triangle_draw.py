"""Triangles, three-strip closing tests, and a collinear lift.

Manim is imported only when a picture is built. Drawing sizes are not spoken.
Named kinds, tick marks, and the right-angle square come from the lesson.
"""

from __future__ import annotations

import math
from typing import Any

NAVY = "#0B1F3A"
GOLD = "#E0A83A"
GOLD_TEXT = "#9A7209"
GREEN = "#1F8A4C"
CREAM = "#F4E2B0"
INK = "#143024"
FILL = "#EAF1F8"

KIND_ALIASES = {
    "equilateral": "equilateral",
    "iso_right": "iso_right",
    "isoright": "iso_right",
    "right": "right",
    "isosceles": "isosceles",
    "iso": "isosceles",
    "scalene": "scalene",
}

# Side lengths AB, BC, CA for each named card. Right kinds put the right
# angle at A so the square mark has a stable corner before turn/reflect.
KIND_LENGTHS = {
    "equilateral": (4.0, 4.0, 4.0),
    "iso_right": (3.0, 3.0 * math.sqrt(2.0), 3.0),
    "right": (3.0, 5.0, 4.0),
    "isosceles": (5.0, 4.0, 4.0),
    "scalene": (4.0, 6.0, 5.0),
}

NAME_ORDER = ("isosceles", "equilateral", "scalene", "right", "iso_right")

NAME_WORDS = {
    "isosceles": {"en": "isosceles", "zh": "等腰", "zh_hk": "等腰"},
    "equilateral": {"en": "equilateral", "zh": "等边", "zh_hk": "等邊"},
    "scalene": {"en": "scalene", "zh": "不等边", "zh_hk": "不等邊"},
    "right": {"en": "right-angled", "zh": "直角", "zh_hk": "直角"},
    "iso_right": {"en": "isosceles right-angled", "zh": "等腰直角", "zh_hk": "等腰直角"},
}


def badge_name_words(names: list[str], lang: str) -> list[str]:
    """Write applicable names as a list, with a comma between chips."""
    code = lang if lang in NAME_WORDS["isosceles"] else "en"
    words = [NAME_WORDS[name][code] for name in names if name in NAME_WORDS]
    if len(words) <= 1:
        return words
    mark = ", " if code == "en" else "、"
    return [word + mark for word in words[:-1]] + [words[-1]]

ASK_ALIASES = {
    "iso": "isosceles",
    "isosceles": "isosceles",
    "equilateral": "equilateral",
    "scalene": "scalene",
    "right": "right",
    "iso_right": "iso_right",
    "isoright": "iso_right",
    "any": "any",
}

YES_WORDS = {"en": "Yes", "zh": "是", "zh_hk": "係"}
NO_WORDS = {"en": "No", "zh": "不是", "zh_hk": "唔係"}


def _pt(x: float, y: float) -> tuple[float, float, float]:
    return (float(x), float(y), 0.0)


def parse_kind(value: Any) -> str | None:
    token = str(value or "").strip()
    if not token:
        return None
    return KIND_ALIASES.get(token) or KIND_ALIASES.get(token.lower().replace("-", "_"))


def parse_lengths(value: Any) -> tuple[float, float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    found: list[float] = []
    for item in value:
        if isinstance(item, bool) or item in (None, ""):
            return None
        try:
            number = float(item)
        except (TypeError, ValueError):
            return None
        if number <= 0:
            return None
        found.append(number)
    return found[0], found[1], found[2]


def parse_turn(value: Any) -> float | None:
    """Quarter-turns 0–3, or a drawing angle in degrees."""
    if value in (None, ""):
        return 0.0
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:  # NaN
        return None
    if float(int(number)) == number and 0 <= int(number) <= 3:
        return float(int(number) * 90)
    if -360.0 <= number <= 360.0:
        return number
    return None


def lengths_feasible(lengths: tuple[float, float, float]) -> bool:
    a, b, c = lengths
    return a + b > c and a + c > b and b + c > a


def sides_close(a: float, b: float, tol: float = 1e-6) -> bool:
    scale = max(abs(a), abs(b), 1.0)
    return abs(a - b) <= tol * scale


def _rot(x: float, y: float, deg: float) -> tuple[float, float]:
    t = math.radians(deg)
    c, s = math.cos(t), math.sin(t)
    return (x * c - y * s, x * s + y * c)


def _hyp(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _dir(start: tuple[float, float], end: tuple[float, float]) -> tuple[float, float]:
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy) or 1.0
    return dx / length, dy / length


def triangle_from_lengths(ab: float, bc: float, ca: float) -> list[tuple[float, float]]:
    """Place A at the origin, B on the x-axis, C above the base."""
    x = (ca * ca + ab * ab - bc * bc) / (2.0 * ab)
    y2 = max(0.0, ca * ca - x * x)
    return [(0.0, 0.0), (ab, 0.0), (x, math.sqrt(y2))]


def apply_pose(
    points: list[tuple[float, float]],
    turn_deg: float,
    reflect: bool,
) -> list[tuple[float, float]]:
    posed = [(-x, y) if reflect else (x, y) for x, y in points]
    if abs(turn_deg) > 1e-9:
        posed = [_rot(x, y, turn_deg) for x, y in posed]
    cx = sum(p[0] for p in posed) / len(posed)
    cy = sum(p[1] for p in posed) / len(posed)
    return [(x - cx, y - cy) for x, y in posed]


def side_lengths(points: list[tuple[float, float]]) -> tuple[float, float, float]:
    a, b, c = points
    return _hyp(a, b), _hyp(b, c), _hyp(c, a)


def right_vertex(points: list[tuple[float, float]]) -> int | None:
    for index, origin in enumerate(points):
        prev_pt = points[(index - 1) % 3]
        next_pt = points[(index + 1) % 3]
        ax, ay = origin[0] - prev_pt[0], origin[1] - prev_pt[1]
        bx, by = next_pt[0] - origin[0], next_pt[1] - origin[1]
        if abs(ax * bx + ay * by) <= 1e-4 * max(_hyp(prev_pt, origin) * _hyp(origin, next_pt), 1.0):
            return index
    return None


def classify_lengths(lengths: tuple[float, float, float], points: list[tuple[float, float]] | None = None) -> dict[str, bool]:
    ab, bc, ca = lengths
    equal_ab_bc = sides_close(ab, bc)
    equal_bc_ca = sides_close(bc, ca)
    equal_ca_ab = sides_close(ca, ab)
    equal_pairs = int(equal_ab_bc) + int(equal_bc_ca) + int(equal_ca_ab)
    equilateral = equal_pairs == 3
    isosceles = equal_pairs >= 1
    scalene = equal_pairs == 0
    right = right_vertex(points) is not None if points is not None else False
    if points is None:
        sides = sorted(lengths)
        right = sides_close(sides[0] ** 2 + sides[1] ** 2, sides[2] ** 2, tol=1e-4)
    return {
        "isosceles": isosceles,
        "equilateral": equilateral,
        "scalene": scalene,
        "right": right,
        "iso_right": bool(right and isosceles),
    }


def applicable_names(flags: dict[str, bool]) -> list[str]:
    return [name for name in NAME_ORDER if flags.get(name)]


def ask_holds(ask: str, flags: dict[str, bool]) -> bool:
    if ask == "any":
        return True
    return bool(flags.get(ask))


def strip_plan(lengths: tuple[float, float, float]) -> dict[str, Any]:
    indexed = sorted(enumerate(lengths), key=lambda item: (item[1], item[0]))
    short_a = indexed[0]
    short_b = indexed[1]
    longest = indexed[2]
    total = short_a[1] + short_b[1]
    if total > longest[1] + 1e-9:
        outcome = "close"
    elif abs(total - longest[1]) <= 1e-9:
        outcome = "flat"
    else:
        outcome = "gap"
    return {
        "lengths": [lengths[0], lengths[1], lengths[2]],
        "left": short_a[1],
        "right": short_b[1],
        "base": longest[1],
        "left_index": short_a[0],
        "right_index": short_b[0],
        "base_index": longest[0],
        "sum": total,
        "outcome": outcome,
    }


def strip_check_text(plan: dict[str, Any]) -> str:
    left = plan["left"]
    right = plan["right"]
    base = plan["base"]
    total = plan["sum"]

    def fmt(value: float) -> str:
        if abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
        return f"{value:g}"

    left_s, right_s, base_s, total_s = fmt(left), fmt(right), fmt(base), fmt(total)
    if plan["outcome"] == "close":
        return f"{left_s} + {right_s} = {total_s} > {base_s}"
    if plan["outcome"] == "flat":
        return f"{left_s} + {right_s} = {base_s}"
    return f"{left_s} + {right_s} = {total_s} < {base_s}"


def resolve_check(beat: dict) -> dict[str, Any] | None:
    kind = parse_kind(beat.get("kind"))
    lengths = parse_lengths(beat.get("lengths"))
    if kind is None and lengths is None:
        return None
    if lengths is None and kind is not None:
        lengths = KIND_LENGTHS[kind]
    if lengths is None or not lengths_feasible(lengths):
        return None
    turn = parse_turn(beat.get("turn"))
    if turn is None:
        return None
    reflect = bool(beat.get("reflect"))
    raw = triangle_from_lengths(*lengths)
    points = apply_pose(raw, turn, reflect)
    flags = classify_lengths(side_lengths(points), points)
    ask_token = str(beat.get("ask") or "").strip()
    ask = ASK_ALIASES.get(ask_token) or ASK_ALIASES.get(ask_token.lower().replace("-", "_")) if ask_token else ""
    return {
        "kind": kind or "",
        "lengths": [lengths[0], lengths[1], lengths[2]],
        "turn": turn,
        "reflect": reflect,
        "points": points,
        "flags": flags,
        "names": applicable_names(flags),
        "ask": ask or "",
        "holds": ask_holds(ask, flags) if ask else None,
        "ticks": True if beat.get("ticks") in (None, "") else bool(beat.get("ticks")),
        "right_angle": True if beat.get("right_angle") in (None, "") else bool(beat.get("right_angle")),
        "vertices": bool(beat.get("vertices")),
        "reveal": bool(beat.get("reveal") or beat.get("badges") or beat.get("verdict") or ask),
        "badges": bool(beat.get("badges") or beat.get("reveal")),
        "verdict": bool(beat.get("verdict") or ask),
    }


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


def _portrait() -> bool:
    try:
        from manim import config

        return int(config.pixel_height or 0) > int(config.pixel_width or 0)
    except Exception:
        return False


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
    poly = Polygon(o, p, r, q, color=GOLD_TEXT, stroke_width=4, fill_color=CREAM, fill_opacity=0.95)
    group = VGroup(poly)
    group.set_z_index(4)
    return group


def _tick_marks(start, end, count: int, outward: tuple[float, float], along: float = 0.5):
    from manim import VGroup

    ux, uy = _dir(start, end)
    px, py = -uy, ux
    ax, ay = start[0] + (end[0] - start[0]) * along, start[1] + (end[1] - start[1]) * along
    mx = ax + outward[0] * 0.22
    my = ay + outward[1] * 0.22
    marks = VGroup()
    for index in range(count):
        shift = (index - (count - 1) / 2.0) * 0.10
        cx, cy = mx + ux * shift, my + uy * shift
        marks.add(_line((cx - px * 0.11, cy - py * 0.11), (cx + px * 0.11, cy + py * 0.11), GREEN, 6))
    marks.set_z_index(5)
    marks.vf_along = along
    return marks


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
    picture.vf_letters = []
    picture.vf_ticks = []
    picture.vf_marks = []
    picture.vf_square = None
    picture.vf_badges = []
    picture.vf_verdict = None
    picture.vf_strips = []
    picture.vf_strip_labels = []
    picture.vf_hinges = []
    picture.vf_swings = []
    picture.vf_check = None
    picture.vf_mode = ""
    picture.vf_outcome = ""
    picture.vf_lift = None
    picture.vf_lift_from = None
    picture.vf_lift_to = None
    picture.vf_sides = []
    picture.vf_dots = []
    return picture


def _tick_groups(points: list[tuple[float, float]], lengths: tuple[float, float, float]):
    cx = sum(p[0] for p in points) / 3.0
    cy = sum(p[1] for p in points) / 3.0
    groups = []
    assigned: dict[int, int] = {}
    next_count = 1
    sides = ((0, 1, lengths[0]), (1, 2, lengths[1]), (2, 0, lengths[2]))
    for index, (_i, _j, length) in enumerate(sides):
        match = None
        for earlier, (_a, _b, other) in enumerate(sides[:index]):
            if sides_close(length, other):
                match = assigned[earlier]
                break
        if match is None:
            equals = sum(1 for _x, _y, other in sides if sides_close(length, other))
            if equals < 2:
                assigned[index] = 0
                continue
            assigned[index] = next_count
            next_count += 1
        else:
            assigned[index] = match
    for index, (i, j, _length) in enumerate(sides):
        count = assigned.get(index) or 0
        if count <= 0:
            continue
        start, end = points[i], points[j]
        mx, my = (start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0
        ox, oy = mx - cx, my - cy
        span = math.hypot(ox, oy) or 1.0
        marks = _tick_marks(start, end, count, (ox / span, oy / span))
        marks.vf_side = index
        groups.append(marks)
    return groups


def check_picture(labels: dict, write, floor: float):
    from manim import Polygon, VGroup

    resolved = resolve_check(labels) or resolve_check({"kind": "equilateral"})
    assert resolved is not None
    portrait = _portrait()
    raw_points = list(resolved["points"])
    extras = list(raw_points)
    extras.append((0.0, min(p[1] for p in raw_points) - (2.45 if portrait else 1.85)))
    extras.append((0.0, max(p[1] for p in raw_points) + 0.95))
    fitted = _fit_points(extras, 0.26 if portrait else 0.48)
    points = fitted[:3]
    picture = _blank_picture()
    picture.vf_mode = "check"
    fill = Polygon(*[_pt(*point) for point in points], color=NAVY, stroke_width=8, fill_color=FILL, fill_opacity=0.55)
    picture.add(fill)
    sides = []
    for index in range(3):
        side = _line(points[index], points[(index + 1) % 3], NAVY, 8)
        sides.append(side)
        picture.add(side)
    picture.vf_lines = sides
    lengths = side_lengths(points)
    marks = VGroup()
    ticks = []
    if resolved["ticks"]:
        ticks = _tick_groups(points, lengths)
        for group in ticks:
            marks.add(group)
    picture.vf_ticks = ticks
    square = None
    corner = right_vertex(points)
    if resolved["right_angle"] and corner is not None:
        origin = points[corner]
        prev_pt = points[(corner - 1) % 3]
        next_pt = points[(corner + 1) % 3]
        ax, ay = _dir(origin, next_pt)
        bx, by = _dir(origin, prev_pt)
        square = _square_mark(origin, ax, ay, bx, by, 0.16 if portrait else 0.18)
        marks.add(square)
    picture.vf_square = square
    if len(marks):
        picture.add(marks)
        picture.vf_mid = [marks]
        picture.vf_marks = list(marks)

    letters = []
    if resolved["vertices"]:
        cx = sum(p[0] for p in points) / 3.0
        cy = sum(p[1] for p in points) / 3.0
        letter_off = max(0.52 if portrait else 0.62, floor * (1.15 if portrait else 1.35))
        for name, point in zip("ABC", points):
            ox, oy = point[0] - cx, point[1] - cy
            span = math.hypot(ox, oy) or 1.0
            label = _word(write, name, floor, NAVY)
            label.move_to(_pt(point[0] + ox / span * letter_off, point[1] + oy / span * letter_off))
            blockers = list(ticks) + ([square] if square is not None else [])
            for _ in range(16):
                if not any(_overlap(label, other, pad=0.08) for other in blockers):
                    break
                label.shift((ox / span * 0.08, oy / span * 0.08, 0))
            letters.append(label)
            picture.add(label)
            picture.vf_labels.append(label)
    picture.vf_letters = letters

    later = VGroup()
    lang = str(labels.get("lang") or "en")
    if lang not in NAME_WORDS["isosceles"]:
        lang = "en"
    badges = []
    # Labels already decide badges versus a Yes/No verdict. Do not treat a
    # verdict reveal as a request to write every applicable name.
    show_names = bool(labels.get("badges"))
    show_verdict = bool(labels.get("verdict")) and resolved["holds"] is not None
    if show_names:
        words = list(labels.get("name_words") or badge_name_words(list(resolved["names"]), lang))
        chips = [_word(write, word, floor, GREEN) for word in words]
        badges.extend(chips)
        if chips:
            cap, _room = _room_box()
            row = VGroup(*chips)
            row.arrange((1, 0, 0), buff=0.22)
            if portrait or float(row.width) > cap * 0.92:
                mid = 1 if portrait and len(chips) >= 3 else max(1, (len(chips) + 1) // 2)
                if portrait and len(chips) >= 3:
                    rows = [VGroup(chip) for chip in chips]
                    row = VGroup(*rows).arrange((0, -1, 0), buff=0.18)
                else:
                    top = VGroup(*chips[:mid]).arrange((1, 0, 0), buff=0.28)
                    if mid < len(chips):
                        bot = VGroup(*chips[mid:]).arrange((1, 0, 0), buff=0.28)
                        row = VGroup(top, bot).arrange((0, -1, 0), buff=0.20)
                    else:
                        row = top
            low = min(p[1] for p in points)
            row.move_to(_pt(0.0, low - 0.48 - float(row.height) / 2.0))
            later.add(row)
            picture.vf_labels.extend(badges)
    picture.vf_badges = badges
    verdict = None
    if show_verdict:
        holds = bool(resolved["holds"])
        text = (YES_WORDS if holds else NO_WORDS)[lang]
        verdict = _word(write, text, floor, GREEN if holds else GOLD_TEXT)
        low = min(p[1] for p in points)
        if badges:
            low = min(low, float(later.get_bottom()[1]) if len(later) else low)
        verdict.move_to(_pt(0.0, low - 0.38 - float(verdict.height) / 2.0))
        later.add(verdict)
        picture.vf_labels.append(verdict)
    picture.vf_verdict = verdict
    if len(later):
        picture.add(later)
        picture.vf_later = [later]
        blockers = list(letters) + list(ticks) + ([square] if square is not None else [])
        for _ in range(28):
            hits = [
                label
                for label in list(badges) + ([verdict] if verdict is not None else [])
                if any(_overlap(label, other, pad=0.12) for other in blockers)
            ]
            if not hits:
                break
            later.shift((0, -0.08, 0))
        if letters:
            cx = sum(p[0] for p in points) / 3.0
            cy = sum(p[1] for p in points) / 3.0
            for label, point in zip(letters, points):
                ox, oy = point[0] - cx, point[1] - cy
                span = math.hypot(ox, oy) or 1.0
                for _ in range(16):
                    hits = [other for other in list(badges) + ([verdict] if verdict is not None else []) + list(ticks) + ([square] if square is not None else []) if _overlap(label, other, pad=0.10)]
                    if not hits:
                        break
                    label.shift((ox / span * 0.08, oy / span * 0.08, 0))
    return picture


def _circle_hit(left, right, len_left, len_right) -> tuple[float, float] | None:
    dx, dy = right[0] - left[0], right[1] - left[1]
    dist = math.hypot(dx, dy) or 1.0
    if dist > len_left + len_right + 1e-9 or dist < abs(len_left - len_right) - 1e-9:
        return None
    a = (len_left * len_left - len_right * len_right + dist * dist) / (2.0 * dist)
    h2 = max(0.0, len_left * len_left - a * a)
    h = math.sqrt(h2)
    mx = left[0] + a * dx / dist
    my = left[1] + a * dy / dist
    return (mx - h * dy / dist, my + h * dx / dist)


def strips_picture(labels: dict, write, floor: float):
    from manim import VGroup

    lengths = parse_lengths(labels.get("lengths")) or (3.0, 4.0, 5.0)
    plan = strip_plan(lengths)
    portrait = _portrait()
    cap, room = _room_box()
    span = min(cap * 0.72, 5.2 if not portrait else cap * 0.78)
    reserve = max(1.35, floor * 2.6 + 0.85)
    tallest = max(plan["left"], plan["right"], 0.4)
    scale = min(span / max(plan["base"], 0.4), max(0.18, (room - reserve) / tallest))
    base = plan["base"] * scale
    left_len = plan["left"] * scale
    right_len = plan["right"] * scale
    base_y = -min(0.35, room * 0.12)
    left = (-base / 2.0, base_y)
    right = (base / 2.0, base_y)
    picture = _blank_picture()
    picture.vf_mode = "strips"
    picture.vf_outcome = str(plan["outcome"])
    base_line = _line(left, right, NAVY, 12)
    picture.add(base_line)
    picture.vf_lines = [base_line]

    def upright(hinge, length, sign):
        tip = (hinge[0] + sign * 0.18, hinge[1] + length)
        return tip

    left_tip = upright(left, left_len, -1.0)
    right_tip = upright(right, right_len, 1.0)
    left_strip = _line(left, left_tip, GREEN, 11)
    right_strip = _line(right, right_tip, GREEN, 11)
    picture.add(left_strip, right_strip)
    picture.vf_strips = [left_strip, right_strip]
    picture.vf_hinges = [left, right]

    def fmt(value: float) -> str:
        if abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
        return f"{value:g}"

    labels_mobs = []
    base_lab = _word(write, fmt(plan["base"]), floor, NAVY)
    base_lab.move_to(_pt(0.0, base_y - 0.28 - float(base_lab.height) / 2.0))
    left_lab = _word(write, fmt(plan["left"]), floor, GREEN)
    left_lab.move_to(_pt(left_tip[0] - 0.42, (left[1] + left_tip[1]) / 2.0))
    right_lab = _word(write, fmt(plan["right"]), floor, GREEN)
    right_lab.move_to(_pt(right_tip[0] + 0.42, (right[1] + right_tip[1]) / 2.0))
    for mob in (base_lab, left_lab, right_lab):
        picture.add(mob)
        picture.vf_labels.append(mob)
        labels_mobs.append(mob)
    picture.vf_strip_labels = [base_lab, left_lab, right_lab]

    outcome = plan["outcome"]
    if outcome == "close":
        hit = _circle_hit(left, right, left_len, right_len) or (0.0, base_y + min(left_len, right_len) * 0.6)
        left_end, right_end = hit, hit
    elif outcome == "flat":
        left_end = (left[0] + left_len, base_y)
        right_end = (right[0] - right_len, base_y)
    else:
        gap = max(0.28, (base - left_len - right_len) * 0.55)
        left_end = (left[0] + left_len, base_y + 0.02)
        right_end = (right[0] - right_len, base_y + 0.02)
        # Keep a clear visible gap even after the fit.
        mid = (left_end[0] + right_end[0]) / 2.0
        if right_end[0] - left_end[0] < gap:
            left_end = (mid - gap / 2.0, left_end[1])
            right_end = (mid + gap / 2.0, right_end[1])
    picture.vf_swings = [
        (left, left_tip, left_end),
        (right, right_tip, right_end),
    ]
    later = VGroup()
    check = _word(write, strip_check_text(plan), floor, GREEN if outcome == "close" else GOLD_TEXT)
    top = max(left_tip[1], right_tip[1], left_end[1], right_end[1])
    check.move_to(_pt(0.0, top + 0.36 + float(check.height) / 2.0))
    later.add(check)
    picture.add(later)
    picture.vf_later = [later]
    picture.vf_check = check
    picture.vf_labels.append(check)
    picture.vf_mid = []
    return picture


def collinear_picture(labels: dict, write, floor: float):
    from manim import Polygon, VGroup

    portrait = _portrait()
    span = 3.4 if portrait else 4.6
    a = (-span / 2.0, -0.15)
    b = (0.0, -0.15)
    c = (span / 2.0, -0.15)
    lifted = (0.0, 1.55 if portrait else 1.35)
    picture = _blank_picture()
    picture.vf_mode = "collinear"
    line = _line(a, c, NAVY, 8)
    picture.add(line)
    picture.vf_lines = [line]
    dots = VGroup()
    from manim import Circle

    for point in (a, b, c):
        dot = Circle(radius=0.08, stroke_color=NAVY, stroke_width=3, fill_color=GREEN, fill_opacity=1)
        dot.move_to(_pt(*point))
        dot.set_z_index(6)
        dots.add(dot)
    picture.add(dots)
    picture.vf_dots = list(dots)
    # AB and BC start on AC. They stay joined to B while that corner lifts.
    sides = VGroup(_line(a, b, NAVY, 8), _line(b, c, NAVY, 8))
    sides.set_z_index(2)
    picture.add(sides)
    picture.vf_sides = list(sides)
    letters = []
    for name, point, dy in (("A", a, -0.52), ("B", b, 0.48), ("C", c, -0.52)):
        label = _word(write, name, floor, NAVY)
        label.move_to(_pt(point[0], point[1] + dy))
        letters.append(label)
        picture.add(label)
        picture.vf_labels.append(label)
    picture.vf_letters = letters
    target = Circle(radius=0.01, stroke_opacity=0, fill_opacity=0)
    target.move_to(_pt(*lifted))
    letter_target = Circle(radius=0.01, stroke_opacity=0, fill_opacity=0)
    letter_target.move_to(_pt(lifted[0], lifted[1] + 0.48))
    picture.add(target, letter_target)
    picture.vf_lift = dots[1]
    picture.vf_lift_mark = target
    picture.vf_lift_letter = letters[1]
    picture.vf_lift_letter_mark = letter_target
    picture.vf_lift_from = b
    picture.vf_lift_to = lifted
    fill = Polygon(
        _pt(*a), _pt(*lifted), _pt(*c),
        color=NAVY, stroke_width=0, fill_color=FILL, fill_opacity=0.45,
    )
    fill.set_z_index(1)
    picture.add(fill)
    picture.vf_later = [fill]
    picture.vf_mid = []
    return picture


def attach_collinear_sides(picture) -> None:
    """Keep sides AB and BC joined to corner B while it lifts off AC."""
    sides = list(getattr(picture, "vf_sides", []) or [])
    dots = list(getattr(picture, "vf_dots", []) or [])
    if len(sides) < 2 or len(dots) < 3:
        return
    left, right = sides[0], sides[1]
    start, corner, end = dots[0], dots[1], dots[2]

    def follow_left(mob):
        mob.put_start_and_end_on(start.get_center(), corner.get_center())

    def follow_right(mob):
        mob.put_start_and_end_on(corner.get_center(), end.get_center())

    left.add_updater(follow_left)
    right.add_updater(follow_right)
    follow_left(left)
    follow_right(right)


def _fit_picture(picture, floor: float):
    """Keep the teaching picture inside the caption-safe box without shrinking labels."""
    cap, room = _room_box()
    width = float(picture.width)
    height = float(picture.height)
    if width > cap > 0 or height > room > 0:
        factor = min(
            cap / width if width > cap > 0 else 1.0,
            room / height if height > room > 0 else 1.0,
        )
        if factor < 0.999:
            picture.scale(factor)
    for label in list(getattr(picture, "vf_labels", []) or []):
        height = float(label.height)
        if floor > 0 and height > 0 and height + 1e-6 < floor:
            label.scale(floor / height)
    return picture


def triangle_picture(labels: dict, write, floor: float):
    mode = str(labels.get("mode") or "check")
    if mode == "strips":
        picture = strips_picture(labels, write, floor)
    elif mode == "collinear":
        picture = collinear_picture(labels, write, floor)
    else:
        picture = check_picture(labels, write, floor)
    return _fit_picture(picture, floor)
