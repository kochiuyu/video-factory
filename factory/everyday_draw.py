"""Drawings for the P1 everyday-maths scenes.

Manim is imported only when a picture is built. Lengths, coins, and clocks
do not fit the number or shape scenes, so they live here.
"""

from __future__ import annotations

import calendar
import math
from typing import Any

from shape_draw import CREAM, GOLD, GREEN, NAVY, SIDE, _round_outline

DOWN: Any
LEFT: Any
RIGHT: Any
UP: Any

COIN_VALUES = (10, 20, 50, 100, 200, 500, 1000)
_COIN_RADIUS_CACHE: dict[tuple[int, int], float] = {}
WEEKDAYS = {
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    "zh": ["一", "二", "三", "四", "五", "六", "日"],
    "zh_hk": ["一", "二", "三", "四", "五", "六", "日"],
}


def coin_face(cents: int) -> str:
    """The numeral printed on a labelled token. Not a real coin."""
    if cents >= 100 and cents % 100 == 0:
        return f"${cents // 100}"
    return f"{cents}¢"


def price_text(cents: int) -> str:
    return f"${cents // 100}.{cents % 100:02d}"


def _bind_directions() -> None:
    """Manim directions, bound once a picture is actually built."""
    global DOWN, LEFT, RIGHT, UP
    import manim

    DOWN = manim.DOWN
    LEFT = manim.LEFT
    RIGHT = manim.RIGHT
    UP = manim.UP


def _fresh(group: Any) -> Any:
    group.vf_later = []
    group.vf_strokes = []
    group.vf_align = None
    group.vf_marked = None
    return group


def _bar(width: float, height: float = 0.42) -> Any:
    from manim import Rectangle

    bar = Rectangle(
        width=max(0.24, float(width)),
        height=height,
        color=NAVY,
        stroke_width=5,
        fill_color=GOLD,
        fill_opacity=0.95,
    )
    return _round_outline(bar)


def _pip(color: str = GOLD, radius: float = 0.12) -> Any:
    from manim import Circle

    return Circle(
        radius=radius,
        color=NAVY,
        stroke_width=3,
        fill_color=color,
        fill_opacity=1,
    )


def _square(side: float) -> Any:
    from manim import Square

    tile = Square(
        side_length=side,
        color=NAVY,
        stroke_width=4,
        fill_color=GOLD,
        fill_opacity=0.95,
    )
    return _round_outline(tile)


def _cell(label: Any, fill: str = CREAM, min_w: float = 0.7, min_h: float = 0.58) -> Any:
    from manim import RoundedRectangle, VGroup

    box = RoundedRectangle(
        width=max(min_w, float(label.width) + 0.28),
        height=max(min_h, float(label.height) + 0.22),
        corner_radius=0.08,
        color=NAVY,
        stroke_width=4,
        fill_color=fill,
        fill_opacity=1,
    )
    _round_outline(box)
    label.move_to(box)
    cell = VGroup(box, label)
    cell.vf_box = box
    return cell


def _blank_cell(width: float, height: float) -> Any:
    from manim import RoundedRectangle

    box = RoundedRectangle(
        width=width,
        height=height,
        corner_radius=0.08,
        color=NAVY,
        stroke_width=3,
        fill_color=CREAM,
        fill_opacity=1,
    )
    return _round_outline(box)


def _pointer() -> Any:
    from manim import Triangle

    tri = Triangle(color=GREEN, stroke_width=0, fill_color=GREEN, fill_opacity=1)
    tri.scale(0.16)
    tri.rotate(-math.pi / 2)
    return tri


def _hand(length: float, degrees: float, width: float) -> Any:
    from manim import ORIGIN, UP, Line

    hand = Line(ORIGIN, UP * length, color=NAVY, stroke_width=width)
    hand.rotate(-math.radians(degrees), about_point=ORIGIN)
    return hand


def _unit_word(labels: dict[str, Any]) -> str:
    return str(labels.get("unit_word") or "cm")


def _reading(number: int, unit: str) -> str:
    if unit == "cm":
        return f"{number} cm"
    return f"{number}{unit}"


def _length_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    a, b = int(labels["a"]), int(labels["b"])
    action = str(labels["action"])
    unit = _unit_word(labels)
    names = labels.get("names")
    if names:
        left_name, right_name = names
    elif action == "ends":
        left_name, right_name = _reading(a, unit), _reading(b, unit)
    else:
        left_name, right_name = "1", "2"
    heights = (0.4, 0.78) if action == "width" else (0.42, 0.42)
    cards = []
    for value, name, height in ((a, left_name, heights[0]), (b, right_name, heights[1])):
        bar = _bar(0.36 * value, height)
        label = write(name, 32)
        label.next_to(bar, DOWN, buff=0.14)
        card = VGroup(bar, label)
        card.vf_bar = bar
        cards.append(card)
    group = VGroup(*cards).arrange(DOWN, buff=0.36)
    target = cards[0].vf_bar.get_left()[0]
    for card in cards[1:]:
        card.shift(RIGHT * (target - card.vf_bar.get_left()[0]))
    if action in {"look", "align"}:
        cards[1].shift(RIGHT * 0.95)
    extras = []
    if action == "match":
        for card in cards:
            dot = _pip(GREEN, 0.1)
            dot.next_to(card.vf_bar, RIGHT, buff=0.1)
            extras.append(dot)
            group.add(dot)
    board = _fresh(group)
    board.vf_bars = [card.vf_bar for card in cards]
    board.vf_later.extend(extras)
    if action == "align":
        board.vf_align = (cards[1], cards[0].vf_bar)
    elif action in {"look", "ends"}:
        marked = cards[0].vf_bar if a >= b else cards[1].vf_bar
        board.vf_strokes.append(marked)
        board.vf_marked = marked
    elif action == "width":
        # Green marks the longer strip. The thicker strip stays gold, so width
        # is not the answer.
        longer = cards[0].vf_bar if a >= b else cards[1].vf_bar
        board.vf_marked = longer
        board.vf_strokes.append(longer)
    return board


def _distance_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import Line, VGroup

    a, b = int(labels["a"]), int(labels["b"])
    action = str(labels["action"])
    unit = _unit_word(labels)
    show_units = bool(labels.get("units"))
    left = -2.2
    top_y, bot_y = 0.72, -0.72
    spine = Line([left, top_y, 0], [left, bot_y, 0], color=NAVY, stroke_width=8)
    _round_outline(spine)
    name = write("S", 36)
    name.next_to(spine, LEFT, buff=0.22)
    lanes = []
    lines = []
    for length, y in ((a, top_y), (b, bot_y)):
        start = [left, y, 0]
        end = [left + 0.46 * length, y, 0]
        line = Line(start, end, color=NAVY, stroke_width=8)
        _round_outline(line)
        pip = _pip(GOLD)
        pip.move_to(end)
        bits = [line, pip]
        if show_units:
            tag = write(_reading(length, unit), 28)
            tag.next_to(pip, RIGHT, buff=0.16)
            bits.append(tag)
        lanes.append(VGroup(*bits))
        lines.append(line)
    group = VGroup(spine, name, *lanes)
    board = _fresh(group)
    board.vf_bars = lines
    if action == "nearer":
        marked = lines[0] if a <= b else lines[1]
        board.vf_strokes.append(marked)
        board.vf_marked = marked
    elif action == "straight":
        board.vf_strokes.extend(lines)
    else:
        longer = 0 if a >= b else 1
        line = lines[longer]
        bend = _bend(line.get_start(), line.get_end(), up=(longer == 0))
        group.add(bend)
        board.vf_later.append(bend)
        board.vf_marked = bend
    return board


def _bend(start: Any, end: Any, up: bool = True) -> Any:
    from manim import Line, VGroup

    sx, sy, _sz = [float(v) for v in start]
    ex, ey, _ez = [float(v) for v in end]
    lift = 0.7 if up else -0.7
    # Leave the straight gap visible. The detour starts just off that line.
    mid_a = [sx, sy + lift, 0]
    mid_b = [ex, ey + lift, 0]
    path = VGroup(
        Line([sx, sy + (0.08 if up else -0.08), 0], mid_a, color=SIDE, stroke_width=6),
        Line(mid_a, mid_b, color=SIDE, stroke_width=6),
        Line(mid_b, [ex, ey + (0.08 if up else -0.08), 0], color=SIDE, stroke_width=6),
    )
    return path


def _tile_row(count: int, size: str) -> Any:
    from manim import VGroup

    side = 0.4 if size == "small" else 0.8
    tiles = [_square(side) for _ in range(count)]
    return VGroup(*tiles).arrange(RIGHT, buff=0)


def _units_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import Rectangle, VGroup

    action = str(labels["action"])
    if action == "cover":
        count = int(labels["count"])
        tiles = _tile_row(count, str(labels.get("size") or "small"))
        strip = Rectangle(
            width=float(tiles.width) + 0.08,
            height=float(tiles.height) + 0.16,
            color=NAVY,
            stroke_width=4,
            fill_color=CREAM,
            fill_opacity=1,
        )
        _round_outline(strip)
        strip.move_to(tiles)
        number = write(str(count), 36)
        number.next_to(strip, DOWN, buff=0.2)
        group = VGroup(strip, tiles, number)
        board = _fresh(group)
        board.vf_later.extend([tiles, number])
        board.vf_bars = list(tiles)
        return board
    if action == "more":
        low, high = int(labels["low"]), int(labels["high"])
        first = _tile_row(low, "small")
        second = _tile_row(high, "small")
        group = VGroup(first, second).arrange(DOWN, buff=0.32)
        target = first.get_left()[0]
        second.shift(RIGHT * (target - second.get_left()[0]))
        board = _fresh(group)
        longer = second if high >= low else first
        board.vf_strokes.extend(list(longer))
        board.vf_marked = longer
        board.vf_bars = list(first) + list(second)
        return board
    small = _tile_row(6, "small")
    large = _tile_row(3, "large")
    group = VGroup(small, large).arrange(DOWN, buff=0.32)
    large.shift(RIGHT * (small.get_left()[0] - large.get_left()[0]))
    board = _fresh(group)
    board.vf_later.append(large)
    board.vf_bars = list(small) + list(large)
    return board


def _ruler(cm: int, write: Any, numbered: bool) -> Any:
    from manim import Line, VGroup

    step = 0.46
    left = -cm * step / 2
    base = Line([left, 0, 0], [left + cm * step, 0, 0], color=NAVY, stroke_width=6)
    ticks = []
    labels = []
    for index in range(cm + 1):
        x = left + index * step
        ticks.append(Line([x, -0.14, 0], [x, 0.18, 0], color=NAVY, stroke_width=4))
        if numbered:
            label = write(str(index), 24)
            label.next_to(ticks[-1], DOWN, buff=0.08)
            labels.append(label)
    group = VGroup(base, *ticks, *labels)
    group.vf_left = left
    group.vf_step = step
    return group


def _scale_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import Rectangle, VGroup

    action = str(labels["action"])
    unit = _unit_word(labels)
    cm = int(labels.get("cm") or 1)
    if action == "one":
        cm = 1
    ruler = _ruler(cm, write, numbered=True)
    extras = []
    if action == "one":
        block = Rectangle(
            width=ruler.vf_step * 0.72,
            height=0.28,
            color=GREEN,
            stroke_width=0,
            fill_color=GREEN,
            fill_opacity=0.85,
        )
        block.move_to([ruler.vf_left + ruler.vf_step / 2, 0.42, 0])
        caption = write(_reading(1, unit), 32)
        caption.next_to(block, UP, buff=0.12)
        extras.extend([block, caption])
    elif action == "place":
        strip = _bar(ruler.vf_step * cm * 0.92, 0.36)
        strip.move_to([ruler.vf_left + ruler.vf_step * cm / 2, 0.55, 0])
        caption = write(_reading(cm, unit), 32)
        caption.next_to(strip, UP, buff=0.12)
        extras.extend([strip, caption])
    else:
        dots = []
        for index in range(cm):
            dot = _pip(GREEN, 0.1)
            dot.move_to([ruler.vf_left + ruler.vf_step * (index + 0.5), 0.42, 0])
            dots.append(dot)
        caption = write(str(cm), 36)
        caption.next_to(VGroup(*dots), UP, buff=0.12)
        extras.extend(dots + [caption])
    group = VGroup(ruler, *extras)
    board = _fresh(group)
    board.vf_later.extend(extras)
    board.vf_bars = [ruler]
    return board


def _reference_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    action = str(labels["action"])
    unit_word = _unit_word(labels)
    if action == "span":
        cm = int(labels.get("cm") or 10)
        bar = _bar(0.28 * cm, 0.46)
        caption = write(_reading(cm, unit_word), 32)
        caption.next_to(bar, DOWN, buff=0.18)
        group = VGroup(bar, caption)
        board = _fresh(group)
        board.vf_later.append(caption)
        board.vf_bars = [bar]
        return board
    unit = int(labels.get("unit") or 2)
    repeats = int(labels.get("repeats") or 3)
    one = _bar(0.4 * unit, 0.4)
    one_label = write(_reading(unit, unit_word), 28)
    one_label.next_to(one, DOWN, buff=0.12)
    sample = VGroup(one, one_label)
    copies = []
    for _ in range(repeats):
        copies.append(_bar(0.4 * unit, 0.4))
    row = VGroup(*copies).arrange(RIGHT, buff=0.08)
    total = write(_reading(unit * repeats, unit_word), 32)
    total.next_to(row, DOWN, buff=0.12)
    copy_group = VGroup(row, total)
    stack = VGroup(sample, copy_group).arrange(DOWN, buff=0.4)
    later = [copy_group]
    if action == "record":
        ruler = _ruler(max(unit * repeats, 1), write, numbered=True)
        ruler.next_to(stack, DOWN, buff=0.35)
        group = VGroup(stack, ruler)
        board = _fresh(group)
        board.vf_later.append(ruler)
        board.vf_bars = [one, *copies]
        return board
    board = _fresh(stack)
    board.vf_later.extend(later)
    board.vf_bars = [one, *copies]
    return board


def _tools_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    unit = _unit_word(labels)
    short = _bar(1.35, 0.4)
    long = _bar(4.8, 0.4)
    short_label = write(_reading(15, unit), 28)
    long_label = write(_reading(60, unit), 28)
    short_label.next_to(short, DOWN, buff=0.12)
    long_label.next_to(long, DOWN, buff=0.12)
    top = VGroup(short, short_label)
    bottom = VGroup(long, long_label)
    group = VGroup(top, bottom).arrange(DOWN, buff=0.4)
    bottom.shift(RIGHT * (short.get_left()[0] - long.get_left()[0]))
    board = _fresh(group)
    board.vf_strokes.append(long)
    board.vf_marked = long
    board.vf_bars = [short, long]
    return board


def _metre_copy(lang: str) -> dict[str, Any]:
    """On-screen words for the opt-in metre pictures. Centimetre lessons never call this."""
    code = str(lang or "en")
    if code == "zh":
        return {
            "m": "米",
            "cm": "厘米",
            "each": "每段10厘米",
            "equation": "1米 = 100厘米",
            "start": "起点",
            "end": "终点",
            "not_size": "并非实际大小",
            "walk": "绕路",
            "tools": ("米尺", "卷尺", "测距轮"),
            "span": "臂展",
            "arm": "臂长",
            "pace": "步幅",
            "not_metre": "不是1米",
            "example": "例子",
            "about": "大约",
            "object": "物件",
            "straight": "直线",
            "estimate": "估计",
        }
    if code == "zh_hk":
        return {
            "m": "米",
            "cm": "厘米",
            "each": "每段10厘米",
            "equation": "1米 = 100厘米",
            "start": "起點",
            "end": "終點",
            "not_size": "並非實際大小",
            "walk": "繞路",
            "tools": ("米尺", "捲尺", "測距輪"),
            "span": "臂展",
            "arm": "臂長",
            "pace": "步幅",
            "not_metre": "唔係1米",
            "example": "例子",
            "about": "大約",
            "object": "物件",
            "straight": "直線",
            "estimate": "估計",
        }
    return {
        "m": "m",
        "cm": "cm",
        "each": "Each 10 cm",
        "equation": "1 m = 100 cm",
        "start": "Start",
        "end": "End",
        "not_size": "Not actual size",
        "walk": "walk",
        "tools": ("Metre ruler", "Tape", "Trundle wheel"),
        "span": "Arm span",
        "arm": "Arm length",
        "pace": "Pace",
        "not_metre": "Not 1 m",
        "example": "Example",
        "about": "about",
        "object": "Object",
        "straight": "Straight",
        "estimate": "Estimate",
    }


def _metre_words(labels: dict[str, Any]) -> dict[str, Any]:
    return _metre_copy(str(labels.get("lang") or "en"))


def _portrait() -> bool:
    from manim import config

    return float(config.frame_width) < float(config.frame_height)


def _mixed_record(metres: int, centimetres: int, words: dict[str, Any]) -> str:
    if words["m"] == "m":
        if centimetres:
            return f"{metres} m {centimetres} cm"
        return f"{metres} m"
    if centimetres:
        return f"{metres}{words['m']}{centimetres}{words['cm']}"
    return f"{metres}{words['m']}"


def _join_sum(parts: list[str], words: dict[str, Any]) -> str:
    if words["cm"] == "cm":
        return " + ".join(parts)
    return "＋".join(parts)


def _metre_strips(labels: dict[str, Any], write: Any) -> Any:
    """Ten touching 10 cm strips, then the 1 m = 100 cm record.

    The strips are equal parts of the diagram. Their width is not a real centimetre.
    """
    from manim import Rectangle, VGroup

    words = _metre_words(labels)
    count = int(labels.get("n") or 10)
    strips = []
    for index in range(count):
        fill = GOLD if index % 2 == 0 else "#C6DDCE"
        piece = Rectangle(
            width=0.32,
            height=0.5,
            color=NAVY,
            stroke_width=3,
            fill_color=fill,
            fill_opacity=1,
        )
        strips.append(_round_outline(piece))
    row = VGroup(*strips).arrange(RIGHT, buff=0)
    each = write(words["each"], 36)
    each.next_to(row, DOWN, buff=0.16)
    equation = write(words["equation"], 40)
    equation.next_to(each, DOWN, buff=0.2)
    group = VGroup(row, each, equation)
    board = _fresh(group)
    board.vf_bars = strips
    board.vf_later.append(each)
    board.vf_last = [equation]
    board.vf_equation = equation
    return board


def _metre_joins(labels: dict[str, Any], write: Any) -> Any:
    """Two metre placements share one endpoint. The next zero sits on that point."""
    from manim import Line, VGroup

    words = _metre_words(labels)
    span = 1.45
    first = _bar(span, 0.42)
    second = _bar(span, 0.42)
    second.set_fill("#C6DDCE", opacity=1)
    pair = VGroup(first, second).arrange(RIGHT, buff=0)
    join_x = float(first.get_right()[0])
    left_x = float(first.get_left()[0])
    right_x = float(second.get_right()[0])
    y = float(first.get_center()[1])

    def tick(x: float) -> Any:
        mark = Line([x, y - 0.34, 0], [x, y + 0.34, 0], color=NAVY, stroke_width=4)
        return _round_outline(mark)

    tick_0, tick_1, tick_2 = tick(left_x), tick(join_x), tick(right_x)
    zero = write("0", 36)
    one = write(_mixed_record(1, 0, words), 36)
    two = write(_mixed_record(2, 0, words), 36)
    next_zero = write("0", 40)
    next_zero.set_color(GREEN)
    zero.next_to(tick_0, DOWN, buff=0.1)
    one.move_to([join_x, zero.get_center()[1], 0])
    two.next_to(tick_2, DOWN, buff=0.1)
    two.set_y(zero.get_center()[1])
    next_zero.next_to(tick_1, UP, buff=0.1)
    group = VGroup(pair, tick_0, tick_1, tick_2, zero, one, two, next_zero)
    board = _fresh(group)
    board.vf_bars = [first, second]
    board.vf_later.extend([second, tick_2, two, next_zero])
    board.vf_zero = next_zero
    board.vf_last = []
    return board


def _metre_scale(labels: dict[str, Any], write: Any) -> Any:
    """A labelled metre line. ``context`` is a ribbon or the straight distance A to B.

    ``route`` draws a longer walk on the last line. The scale is not actual size.
    """
    from manim import Line, VGroup

    words = _metre_words(labels)
    metres = int(labels.get("m") or 1)
    context = str(labels.get("context") or "object")
    last = max(5, metres + 1)
    step = 0.56
    left = -last * step / 2
    base_y = -0.35
    spine = Line([left, base_y, 0], [left + last * step, base_y, 0], color=NAVY, stroke_width=4)
    _round_outline(spine)
    ticks = []
    numbers = []
    for index in range(last + 1):
        x = left + index * step
        mark = Line([x, base_y - 0.16, 0], [x, base_y + 0.2, 0], color=NAVY, stroke_width=3)
        ticks.append(_round_outline(mark))
        number = write(str(index), 36)
        number.next_to(mark, DOWN, buff=0.06)
        numbers.append(number)
    note = write(words["not_size"], 36)
    note.next_to(VGroup(*numbers), DOWN, buff=0.12)
    end_x = left + metres * step
    # The measured part lies on the scale, so its end meets that metre mark.
    ribbon = _bar(max(0.36, end_x - left), 0.22)
    ribbon.move_to([(left + end_x) / 2, base_y, 0])
    reading = write(_mixed_record(metres, 0, words), 40)
    if context == "distance":
        start = write("A", 44)
        end = write("B", 44)
        reading.next_to(ribbon, UP, buff=0.1)
        reading.set_x((left + end_x) / 2)
        start.next_to(reading, UP, buff=0.06)
        end.next_to(reading, UP, buff=0.06)
        start.set_x(left)
        end.set_x(end_x)
        later = [ribbon, start, end, reading]
        pieces = [spine, ribbon, *ticks, *numbers, note, start, end, reading]
    else:
        start = end = None
        reading.next_to(ribbon, UP, buff=0.16)
        later = [ribbon, reading]
        pieces = [spine, ribbon, *ticks, *numbers, note, reading]
    last_bits = []
    if labels.get("route") and start is not None:
        # The walk sits above the names. It is not a right-angle mark.
        lift = 0.42
        above = max(float(start.get_top()[1]), float(end.get_top()[1])) + 0.12
        walk = VGroup(
            Line([left, above, 0], [left, above + lift, 0], color="#8A5A12", stroke_width=6),
            Line([left, above + lift, 0], [end_x, above + lift, 0], color="#8A5A12", stroke_width=6),
            Line([end_x, above + lift, 0], [end_x, above, 0], color="#8A5A12", stroke_width=6),
        )
        walk_name = write(words["walk"], 36)
        walk_name.next_to(walk, UP, buff=0.06)
        pieces.extend([walk, walk_name])
        last_bits.extend([walk, walk_name])
    group = VGroup(*pieces)
    board = _fresh(group)
    board.vf_later.extend(later)
    board.vf_last = last_bits
    board.vf_bars = [spine, ribbon]
    board.vf_route = bool(labels.get("route"))
    return board


def _metre_parts(labels: dict[str, Any], write: Any) -> Any:
    """Equal boxes name the metres and any leftover centimetres. Width is not length."""
    from manim import RoundedRectangle, VGroup

    words = _metre_words(labels)
    metres = int(labels.get("m") or 1)
    centimetres = int(labels.get("cm") or 0)
    metre_word = _mixed_record(1, 0, words)
    cm_word = ""
    if centimetres:
        cm_word = f"{centimetres} cm" if words["cm"] == "cm" else f"{centimetres}{words['cm']}"
    probe_m = write(metre_word, 32)
    probe_c = write(cm_word, 32) if cm_word else None
    box_w = max(
        1.15,
        float(probe_m.width) + 0.36,
        float(probe_c.width) + 0.36 if probe_c is not None else 0,
    )
    box_h = max(
        0.86,
        float(probe_m.height) + 0.36,
        float(probe_c.height) + 0.36 if probe_c is not None else 0,
    )
    boxes = []
    for _ in range(metres):
        title = write(metre_word, 32)
        box = RoundedRectangle(
            width=box_w,
            height=box_h,
            corner_radius=0.08,
            color=NAVY,
            stroke_width=4,
            fill_color=GOLD,
            fill_opacity=1,
        )
        _round_outline(box)
        title.move_to(box)
        boxes.append(VGroup(box, title))
    if cm_word:
        extra = write(cm_word, 32)
        box = RoundedRectangle(
            width=box_w,
            height=box_h,
            corner_radius=0.08,
            color=NAVY,
            stroke_width=4,
            fill_color="#C6DDCE",
            fill_opacity=1,
        )
        _round_outline(box)
        extra.move_to(box)
        boxes.append(VGroup(box, extra))
    row = VGroup(*boxes).arrange(RIGHT, buff=0.16)
    # One metre and no leftover centimetres is 1 m = 100 cm. A lone "100"
    # under the box reads as a second length.
    if metres == 1 and not centimetres:
        if words["cm"] == "cm":
            result = write("1 m = 100 cm", 40)
        else:
            result = write(f"1{words['m']} = 100{words['cm']}", 40)
        result.next_to(row, DOWN, buff=0.2)
        group = VGroup(row, result)
        board = _fresh(group)
        board.vf_bars = boxes
        board.vf_last = [result]
        board.vf_result = result
        return board
    parts = ["100"] * metres
    if centimetres:
        parts.append(str(centimetres))
    add = write(_join_sum(parts, words), 36)
    add.next_to(row, DOWN, buff=0.22)
    total = metres * 100 + centimetres
    result = write(
        f"= {total} cm" if words["cm"] == "cm" else f"＝{total}{words['cm']}",
        40,
    )
    result.next_to(add, DOWN, buff=0.14)
    group = VGroup(row, add, result)
    board = _fresh(group)
    board.vf_bars = boxes
    board.vf_later.append(add)
    board.vf_last = [result]
    board.vf_result = result
    return board


def _metre_records(labels: dict[str, Any], write: Any) -> Any:
    """Two mixed records. The last line rings the longer one."""
    from manim import Line, RoundedRectangle, VGroup

    words = _metre_words(labels)
    am, ac = int(labels.get("am") or 0), int(labels.get("ac") or 0)
    bm, bc = int(labels.get("bm") or 0), int(labels.get("bc") or 0)

    def card(letter: str, metres: int, centimetres: int) -> Any:
        head = write(f"{letter}:", 36)
        whole = write(_mixed_record(metres, 0, words), 36)
        rest = write(
            f"{centimetres} cm" if words["cm"] == "cm" else f"{centimetres}{words['cm']}",
            36,
        )
        line = VGroup(head, whole, rest).arrange(RIGHT, buff=0.16)
        box = RoundedRectangle(
            width=float(line.width) + 0.36,
            height=float(line.height) + 0.36,
            corner_radius=0.08,
            color=NAVY,
            stroke_width=4,
            fill_color=CREAM,
            fill_opacity=1,
        )
        _round_outline(box)
        line.move_to(box.get_center() + UP * 0.04)
        under = Line(rest.get_left(), rest.get_right(), color=GREEN, stroke_width=6)
        under.next_to(rest, DOWN, buff=0.05)
        group = VGroup(box, line, under)
        group.vf_under = under
        group.vf_box = box
        return group

    top, bottom = card("A", am, ac), card("B", bm, bc)
    stack = VGroup(top, bottom).arrange(DOWN, buff=0.28)
    left = top.get_left()[0]
    bottom.shift(RIGHT * (left - bottom.get_left()[0]))
    longer = am * 100 + ac - (bm * 100 + bc)
    chosen = top if longer > 0 else bottom if longer < 0 else None
    ring = None
    if chosen is not None:
        ring = RoundedRectangle(
            width=float(chosen.vf_box.width) + 0.16,
            height=float(chosen.vf_box.height) + 0.16,
            corner_radius=0.1,
            color=GREEN,
            stroke_width=6,
        )
        ring.set_fill(opacity=0)
        ring.move_to(chosen)
        ring.vf_stroke_only = True
    group = VGroup(stack, *([ring] if ring is not None else []))
    board = _fresh(group)
    board.vf_later.extend([top.vf_under, bottom.vf_under])
    board.vf_last = [ring] if ring is not None else []
    board.vf_ring = ring
    board.vf_cards = [top, bottom]
    return board


def _metre_tools(labels: dict[str, Any], write: Any) -> Any:
    """A metre ruler, a tape, and a trundle wheel. Several of them can work."""
    from manim import Circle, RoundedRectangle, VGroup

    words = _metre_words(labels)
    ruler = _bar(1.7, 0.28)
    case = RoundedRectangle(
        width=0.55,
        height=0.55,
        corner_radius=0.08,
        color=NAVY,
        stroke_width=4,
        fill_color=GOLD,
        fill_opacity=1,
    )
    _round_outline(case)
    tongue = _bar(1.15, 0.16)
    tongue.next_to(case, RIGHT, buff=0.06)
    tape = VGroup(case, tongue)
    wheel = Circle(radius=0.38, color=NAVY, stroke_width=5, fill_color=GOLD, fill_opacity=1)
    _round_outline(wheel)
    hub = Circle(radius=0.08, color=NAVY, stroke_width=3, fill_color=NAVY, fill_opacity=1)
    hub.move_to(wheel)
    wheel_icon = VGroup(wheel, hub)
    icons = (ruler, tape, wheel_icon)
    cards = []
    for icon, name in zip(icons, words["tools"]):
        label = write(name, 32)
        body = VGroup(icon, label).arrange(DOWN, buff=0.12)
        box = RoundedRectangle(
            width=max(2.15, float(body.width) + 0.32),
            height=float(body.height) + 0.28,
            corner_radius=0.1,
            color=NAVY,
            stroke_width=4,
            fill_color=CREAM,
            fill_opacity=1,
        )
        _round_outline(box)
        body.move_to(box)
        card = VGroup(box, body)
        card.vf_box = box
        cards.append(card)
    group = VGroup(*cards).arrange(DOWN if _portrait() else RIGHT, buff=0.22)
    board = _fresh(group)
    board.vf_strokes.extend(card.vf_box for card in cards)
    board.vf_bars = [ruler, tape, wheel_icon]
    board.vf_cards = cards
    board.vf_last = []
    return board


def _metre_tool_cue(labels: dict[str, Any], write: Any) -> Any:
    """The takeaway picture. Landscape keeps the teaching cards.

    Portrait stacks those cards into a cell that is shorter than it is wide,
    so the names shrink. A short row keeps the names readable there.
    """
    if not _portrait():
        return _metre_tools(labels, write)
    from manim import Circle, RoundedRectangle, VGroup

    words = _metre_words(labels)
    ruler = _bar(0.95, 0.16)
    case = RoundedRectangle(
        width=0.32, height=0.32, corner_radius=0.06,
        color=NAVY, stroke_width=3, fill_color=GOLD, fill_opacity=1,
    )
    _round_outline(case)
    tongue = _bar(0.62, 0.1)
    tongue.next_to(case, RIGHT, buff=0.04)
    tape = VGroup(case, tongue)
    wheel = Circle(radius=0.2, color=NAVY, stroke_width=4, fill_color=GOLD, fill_opacity=1)
    _round_outline(wheel)
    hub = Circle(radius=0.05, color=NAVY, stroke_width=2, fill_color=NAVY, fill_opacity=1)
    hub.move_to(wheel)
    icons = (ruler, tape, VGroup(wheel, hub))
    cards = []
    for icon, name in zip(icons, words["tools"]):
        parts = str(name).split()
        if len(parts) > 1:
            label = VGroup(*[write(part, 32) for part in parts]).arrange(DOWN, buff=0.02)
        else:
            label = write(name, 36)
        body = VGroup(icon, label).arrange(DOWN, buff=0.08)
        cards.append(body)
    return VGroup(*cards).arrange(RIGHT, buff=0.28)


def _cm_phrase(number: int, words: dict[str, Any], about: bool = False) -> str:
    """A centimetre record. ``about`` marks an estimate, not a measurement."""
    if words["cm"] == "cm":
        body = f"{number} cm"
    else:
        body = f"{number}{words['cm']}"
    if not about:
        return body
    gap = " " if words["cm"] == "cm" else ""
    return f"{words['about']}{gap}{body}"


def _named_card(icon: Any, name: Any, write: Any) -> Any:
    """One labelled card. The icon is a diagram, not a measured length."""
    from manim import RoundedRectangle, VGroup

    label = write(name, 32)
    body = VGroup(icon, label).arrange(DOWN, buff=0.1)
    box = RoundedRectangle(
        width=max(2.05, float(body.width) + 0.36),
        height=float(body.height) + 0.28,
        corner_radius=0.1,
        color=NAVY,
        stroke_width=4,
        fill_color=CREAM,
        fill_opacity=1,
    )
    _round_outline(box)
    body.move_to(box)
    card = VGroup(box, body)
    card.vf_box = box
    return card


def _cue_choice_card(icon: Any, name: Any, write: Any) -> Any:
    """A short takeaway card. Strokes stay thin, because a cue scale does not shrink them."""
    from manim import RoundedRectangle, VGroup

    label = write(name, 36)
    body = VGroup(icon, label).arrange(DOWN, buff=0.05)
    box = RoundedRectangle(
        width=float(body.width) + 0.2,
        height=float(body.height) + 0.14,
        corner_radius=0.08,
        color=NAVY,
        stroke_width=1.6,
        fill_color=CREAM,
        fill_opacity=1,
    )
    _round_outline(box)
    body.move_to(box)
    card = VGroup(box, body)
    card.vf_box = box
    return card


def _body_choices(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Arm span, arm length, or a pace. The last line says it is not 1 m.

    A portrait teaching beat stacks the three cards. A portrait takeaway cue
    keeps them in one row, so the small slot does not crush the labels.
    """
    from manim import Line, VGroup

    words = _metre_words(labels)
    portrait_cue = bool(cue and _portrait())
    span = _bar(0.72 if portrait_cue else 1.7, 0.1 if portrait_cue else 0.2)
    arm = _bar(0.42 if portrait_cue else 1.05, 0.1 if portrait_cue else 0.2)
    pace_w = 0.28 if portrait_cue else 0.32
    gap = Line([-pace_w, 0, 0], [pace_w, 0, 0], color=GREEN, stroke_width=3 if portrait_cue else 6)
    _round_outline(gap)
    left, right = _pip(NAVY, 0.05 if portrait_cue else 0.09), _pip(NAVY, 0.05 if portrait_cue else 0.09)
    left.move_to(gap.get_start())
    right.move_to(gap.get_end())
    pace = VGroup(gap, left, right)
    if portrait_cue:
        cards = [
            _cue_choice_card(span, words["span"], write),
            _cue_choice_card(arm, words["arm"], write),
            _cue_choice_card(pace, words["pace"], write),
        ]
        row = VGroup(*cards).arrange(RIGHT, buff=0.12)
    else:
        cards = [
            _named_card(span, words["span"], write),
            _named_card(arm, words["arm"], write),
            _named_card(pace, words["pace"], write),
        ]
        row = VGroup(*cards).arrange(DOWN if _portrait() else RIGHT, buff=0.18)
    note = write(words["not_metre"], 28 if portrait_cue else 36)
    note.next_to(row, DOWN, buff=0.08 if portrait_cue else 0.18)
    group = VGroup(row, note)
    board = _fresh(group)
    board.vf_strokes.extend(card.vf_box for card in cards)
    board.vf_last = [note]
    board.vf_cards = cards
    return board


def _body_readings(labels: dict[str, Any], write: Any) -> Any:
    """Two centimetre readings. The example label is on screen from the first line."""
    from manim import RoundedRectangle, VGroup

    words = _metre_words(labels)
    values = (int(labels.get("a") or 0), int(labels.get("b") or 0))
    texts = [write(_cm_phrase(value, words), 40) for value in values]
    width = max(2.2, *(float(text.width) + 0.48 for text in texts))
    height = max(0.9, *(float(text.height) + 0.4 for text in texts))
    cards = []
    for text in texts:
        box = RoundedRectangle(
            width=width,
            height=height,
            corner_radius=0.1,
            color=NAVY,
            stroke_width=4,
            fill_color=CREAM,
            fill_opacity=1,
        )
        _round_outline(box)
        text.move_to(box)
        card = VGroup(box, text)
        card.vf_box = box
        cards.append(card)
    pair = VGroup(*cards).arrange(DOWN if _portrait() else RIGHT, buff=0.24)
    banner = write(words["example"], 36)
    banner.next_to(pair, UP, buff=0.16)
    group = VGroup(banner, pair)
    board = _fresh(group)
    board.vf_later.append(cards[1])
    board.vf_cards = cards
    board.vf_bars = cards
    return board


def _body_copies(labels: dict[str, Any], write: Any) -> Any:
    """One reference length, then that many copies, then the approximate total."""
    from manim import VGroup

    words = _metre_words(labels)
    unit = int(labels.get("cm") or 50)
    count = int(labels.get("n") or 4)
    about = bool(labels.get("about"))
    # One row in both frames, so the copies read end to end. A portrait row
    # is narrowed to the safe width; the takeaway then scales that same row.
    bar_w = 1.05
    if _portrait() and count > 1:
        from manim import config

        side = 0.4
        room = float(config.frame_width) - 2 * side
        gaps = 0.1 * (count - 1)
        bar_w = min(1.05, max(0.42, (room - gaps) / count))
    bars = [_bar(bar_w, 0.28 if _portrait() else 0.32) for _ in range(count)]
    row = VGroup(*bars).arrange(RIGHT, buff=0.1 if _portrait() else 0.12)
    caption = write(_cm_phrase(unit, words, about), 32)
    caption.next_to(row, DOWN, buff=0.14)
    result = write(_cm_phrase(unit * count, words, about), 40)
    result.next_to(caption, DOWN, buff=0.12)
    group = VGroup(row, caption, result)
    board = _fresh(group)
    board.vf_later.extend(bars[1:])
    board.vf_last = [result]
    board.vf_bars = bars
    return board


def _body_targets(labels: dict[str, Any], write: Any) -> Any:
    """A new object and a straight distance, then an estimate with no measured number."""
    from manim import Line, VGroup

    words = _metre_words(labels)
    bar = _bar(2.3, 0.28)
    name = write(words["object"], 32)
    name.next_to(bar, DOWN, buff=0.1)
    obj = VGroup(bar, name)
    spine = Line([-1.25, 0, 0], [1.25, 0, 0], color=NAVY, stroke_width=6)
    _round_outline(spine)
    start, end = write("A", 36), write("B", 36)
    start.next_to(spine.get_start(), UP, buff=0.08)
    end.next_to(spine.get_end(), UP, buff=0.08)
    straight = write(words["straight"], 32)
    straight.next_to(spine, DOWN, buff=0.1)
    distance = VGroup(spine, start, end, straight)
    tag = _cell(write(words["estimate"], 36), GOLD, min_w=2.1, min_h=0.78)
    stack = VGroup(obj, distance, tag).arrange(DOWN, buff=0.26)
    board = _fresh(stack)
    board.vf_later.append(distance)
    board.vf_last = [tag]
    board.vf_bars = [bar, spine]
    return board


def _metre_board(labels: dict[str, Any], write: Any) -> Any:
    action = str(labels.get("action") or "")
    if action == "choices":
        return _body_choices(labels, write)
    if action == "readings":
        return _body_readings(labels, write)
    if action == "copies":
        return _body_copies(labels, write)
    if action == "targets":
        return _body_targets(labels, write)
    if action == "strips":
        return _metre_strips(labels, write)
    if action == "joins":
        return _metre_joins(labels, write)
    if action == "scale":
        return _metre_scale(labels, write)
    if action == "parts":
        return _metre_parts(labels, write)
    if action == "records":
        return _metre_records(labels, write)
    return _metre_tools(labels, write)


def measure_board(labels: dict[str, Any], write: Any) -> Any:
    """The teaching picture. Step-1 pieces sit on ``vf_later`` and ``vf_strokes``."""
    _bind_directions()
    mode = str(labels.get("mode") or "")
    if mode == "length":
        return _length_board(labels, write)
    if mode == "distance":
        return _distance_board(labels, write)
    if mode == "units":
        return _units_board(labels, write)
    if mode == "scale":
        return _scale_board(labels, write)
    if mode == "reference":
        return _reference_board(labels, write)
    if mode == "metre":
        return _metre_board(labels, write)
    if mode == "kilometre":
        from km_mm_draw import kilometre_board

        return kilometre_board(labels, write)
    if mode == "millimetre":
        from km_mm_draw import millimetre_board

        return millimetre_board(labels, write)
    return _tools_board(labels, write)


def _coin(cents: int, write: Any) -> Any:
    from manim import Circle, VGroup

    face = write(coin_face(cents), 30)
    radius = max(0.48, float(face.width) / 2 + 0.16, float(face.height) / 2 + 0.14)
    token = Circle(
        radius=radius,
        color=NAVY,
        stroke_width=5,
        fill_color=GOLD if cents >= 100 else CREAM,
        fill_opacity=1,
    )
    _round_outline(token)
    face.move_to(token)
    group = VGroup(token, face)
    group.vf_coin = token
    return group


def _ring(target: Any) -> Any:
    from manim import Circle

    ring = Circle(
        radius=max(float(target.width), float(target.height)) / 2 + 0.08,
        color=GREEN,
        stroke_width=6,
    )
    ring.set_fill(opacity=0)
    ring.move_to(target)
    # set_opacity would turn this stroke into a filled disc and hide the coin.
    ring.vf_stroke_only = True
    return ring


def _row_counts(count: int) -> list[int]:
    """How the coins split across rows.

    A wide frame keeps four on the top row (seven coins read 4 then 3). A tall
    frame cannot grow a four-across row, so seven coins read 2, 2, 3 and each
    coin can fill the width.
    """
    from manim import config

    portrait = float(config.frame_width) < float(config.frame_height)
    if portrait and count == 7:
        return [2, 2, 3]
    per = 4 if count > 4 else count
    counts = []
    left = count
    while left > 0:
        take = min(per, left)
        counts.append(take)
        left -= take
    return counts


def _mark_coin_fill(board: Any) -> None:
    """A row of several coins should grow out to the title-caption band."""
    if len(getattr(board, "vf_coins", []) or []) >= 4:
        board.vf_fill = "coins"


def _coin_rows(tokens: Any, per: int | None = None) -> Any:
    from manim import VGroup

    if per is None:
        counts = _row_counts(len(tokens))
    else:
        counts = []
        left = len(tokens)
        while left > 0:
            take = min(per, left)
            counts.append(take)
            left -= take
    rows = []
    start = 0
    for take in counts:
        rows.append(VGroup(*tokens[start:start + take]).arrange(RIGHT, buff=0.28))
        start += take
    return VGroup(*rows).arrange(DOWN, buff=0.3)


def coin_board(labels: dict[str, Any], write: Any) -> Any:
    _bind_directions()
    from manim import VGroup

    part = str(labels.get("part") or "show")
    coins = [int(value) for value in labels.get("coins") or []]
    if part == "price":
        tags = [_cell(write(price_text(int(value)), 40), GOLD, min_w=2.2, min_h=1.15) for value in labels.get("prices") or []]
        group = VGroup(*tags).arrange(RIGHT, buff=0.4)
        board = _fresh(group)
        board.vf_strokes.append(tags[0].vf_box)
        board.vf_marked = tags[0]
        return board
    if part == "cent":
        token = _coin(coins[0], write)
        word = "cents" if str(labels.get("lang") or "en") == "en" else "分"
        caption = write(f"{coins[0]} {word}" if word == "cents" else f"{coins[0]}{word}", 32)
        caption.next_to(token, DOWN, buff=0.22)
        group = VGroup(token, caption)
        board = _fresh(group)
        board.vf_later.append(caption)
        board.vf_coins = [token]
        return board
    tokens = [_coin(value, write) for value in coins]
    if part == "swap":
        other = [_coin(value, write) for value in labels.get("into") or []]
        left = _coin_rows(tokens, per=6)
        right = _coin_rows(other, per=6)
        arrow = _pointer()
        group = VGroup(left, arrow, right).arrange(RIGHT, buff=0.28)
        board = _fresh(group)
        board.vf_later.extend([arrow, right])
        board.vf_coins = tokens + other
        _mark_coin_fill(board)
        return board
    row = _coin_rows(tokens)
    if part == "total":
        total = sum(coins)
        tag = _cell(write(price_text(total), 36), GOLD, min_w=1.8, min_h=0.9)
        tag.next_to(row, DOWN, buff=0.28)
        group = VGroup(row, tag)
        board = _fresh(group)
        board.vf_later.append(tag)
        board.vf_coins = tokens
        _mark_coin_fill(board)
        return board
    focus = int(labels.get("focus") or 0)
    ring = _ring(tokens[focus].vf_coin)
    group = VGroup(row, ring)
    board = _fresh(group)
    board.vf_later.append(ring)
    board.vf_ring = ring
    board.vf_coins = tokens
    _mark_coin_fill(board)
    return board


def _minute_face(hour: int, minute: int, write: Any, radius: float, fives: bool, compact: bool = False) -> Any:
    """Sixty minute ticks. The twelve-tick face never calls this.

    ``fives`` marks the five ticks between 12 and 1, then writes 60.
    ``compact`` is a portrait takeaway cue. Its strokes stay thin, because
    scaling the cue does not shrink a stroke, and the minute ticks are long
    enough to count after that scale. A teaching clock leaves ``compact`` unset.
    """
    from manim import Arc, Circle, Line, VGroup

    face = Circle(
        radius=radius,
        color=NAVY,
        stroke_width=2.2 if compact else 6,
        fill_color=CREAM,
        fill_opacity=1,
    )
    _round_outline(face)
    if compact:
        tick_outer = radius * 0.97
        long_inner = radius * 0.74
        short_inner = radius * 0.86
        tick_gap = 0.07
        minute_len = radius * 0.58
        hour_len = radius * 0.36
        minute_stroke = 1.7
        hour_stroke = 3.2
        long_stroke = 1.7
        short_stroke = 1.0
        number_size = 18
        centre_r = 0.035
        hand_gap = minute_len + 0.05
    else:
        tick_outer = radius * 0.96
        long_inner = radius * 0.84
        short_inner = radius * 0.905
        # Wide enough that a smaller face (the 60 under the clock) still clears
        # every digit after the picture is fitted to the frame.
        tick_gap = 0.16
        minute_len = radius * 0.52
        hour_len = radius * 0.36
        minute_stroke = 5
        hour_stroke = 8
        long_stroke = 3.2
        short_stroke = 1.6
        number_size = 22
        centre_r = 0.07
        hand_gap = radius * 0.52 + 0.06
    tick_inner = long_inner
    ticks = []
    for index in range(60):
        angle = math.pi / 2 - index * (2 * math.pi / 60)
        ux, uy = math.cos(angle), math.sin(angle)
        long = index % 5 == 0
        inner = long_inner if long else short_inner
        tick = Line(
            [inner * ux, inner * uy, 0],
            [tick_outer * ux, tick_outer * uy, 0],
            color=NAVY,
            stroke_width=long_stroke if long else short_stroke,
        )
        ticks.append(_round_outline(tick))
    numbers = []
    for number in range(1, 13):
        angle = math.pi / 2 - number * (2 * math.pi / 12)
        ux, uy = math.cos(angle), math.sin(angle)
        label = write(str(number), number_size)
        reach = (float(label.width) * abs(ux) + float(label.height) * abs(uy)) / 2.0
        outer_room = tick_inner - tick_gap
        if reach > 0 and outer_room - reach < hand_gap + reach:
            fit = (outer_room - hand_gap) / 2.0
            if fit > 0:
                label.scale(fit / reach)
                reach = fit
        spot = outer_room - reach
        label.move_to([spot * ux, spot * uy, 0])
        numbers.append(label)
    minute_deg = minute / 60.0 * 360.0
    hour_deg = (hour % 12) * 30.0 + minute * 0.5
    minute_hand = _hand(minute_len, minute_deg, minute_stroke)
    hour_hand = _hand(hour_len, hour_deg, hour_stroke)
    centre = _pip(NAVY, centre_r)
    span = None
    sixty = None
    pieces = [face, *ticks, *numbers, minute_hand, hour_hand, centre]
    if fives:
        # Minutes 1 through 5, between 12 and 1. Inside the tick ring.
        span = Arc(
            radius=radius * 0.58,
            start_angle=math.pi / 2 - math.radians(6),
            angle=-math.radians(24),
            color=GREEN,
            stroke_width=7,
        )
        span.set_fill(opacity=0)
        span.vf_stroke_only = True
        pieces.append(span)
        sixty = write("60", 40)
    group = VGroup(*pieces)
    if sixty is not None:
        sixty.next_to(group, DOWN, buff=0.14)
        group.add(sixty)
    group.vf_face = face
    group.vf_hour = hour_hand
    group.vf_minute = minute_hand
    group.vf_ticks = ticks
    group.vf_numbers = numbers
    group.vf_span = span
    group.vf_sixty = sixty
    return group


def _clock(hour: int, minute: int, write: Any, radius: float = 1.7, every: bool = False, fives: bool = False, compact: bool = False) -> Any:
    if every:
        return _minute_face(hour, minute, write, radius, fives, compact=compact)
    from manim import Circle, Line, VGroup

    face = Circle(
        radius=radius,
        color=NAVY,
        stroke_width=6,
        fill_color=CREAM,
        fill_opacity=1,
    )
    _round_outline(face)
    # Ticks stay on a ring at the rim. Numerals sit on a smaller ring, with a
    # gap so a tick never runs through a digit. The minute hand still stops
    # short of 12 and 6.
    tick_outer = radius * 0.96
    tick_inner = radius * 0.88
    tick_gap = 0.08
    hand_gap = radius * 0.52 + 0.06
    ticks = []
    numbers = []
    for number in range(1, 13):
        angle = math.pi / 2 - number * (2 * math.pi / 12)
        ux, uy = math.cos(angle), math.sin(angle)
        tick = Line(
            [tick_inner * ux, tick_inner * uy, 0],
            [tick_outer * ux, tick_outer * uy, 0],
            color=NAVY,
            stroke_width=3,
        )
        ticks.append(_round_outline(tick))
        label = write(str(number), 22)
        reach = (float(label.width) * abs(ux) + float(label.height) * abs(uy)) / 2.0
        outer_room = tick_inner - tick_gap
        if reach > 0 and outer_room - reach < hand_gap + reach:
            fit = (outer_room - hand_gap) / 2.0
            if fit > 0:
                label.scale(fit / reach)
                reach = fit
        spot = outer_room - reach
        label.move_to([spot * ux, spot * uy, 0])
        numbers.append(label)
    minute_deg = minute / 60.0 * 360.0
    hour_deg = (hour % 12) * 30.0 + minute * 0.5
    minute_hand = _hand(radius * 0.52, minute_deg, 5)
    hour_hand = _hand(radius * 0.36, hour_deg, 8)
    centre = _pip(NAVY, 0.07)
    group = VGroup(face, *ticks, *numbers, minute_hand, hour_hand, centre)
    group.vf_face = face
    group.vf_hour = hour_hand
    group.vf_minute = minute_hand
    group.vf_ticks = ticks
    group.vf_numbers = numbers
    return group


def _hour_list(start: int, steps: int) -> list[int]:
    return [((start - 1 + index) % 12) + 1 for index in range(steps + 1)]


def _hop_text(hour: int, minute: int) -> str:
    if minute:
        return f"{hour}:{minute:02d}"
    return str(hour)


def _time_text(hour: int, minute: int, pad: bool = False) -> str:
    """A digital reading. Minutes always keep two digits. ``pad`` also pads the hour."""
    hh = f"{int(hour):02d}" if pad else str(int(hour))
    return f"{hh}:{int(minute):02d}"


def _next_hour(hour: int) -> int:
    return 1 if int(hour) == 12 else int(hour) + 1


def _forward_plan(hour: int, minute: int, duration: int) -> dict[str, Any]:
    """Where a forward count lands. At most one hour, because duration is 1 to 60.

    ``same`` stays inside the hour. ``cross`` reaches the next hour with some
    minutes left over. ``hour`` is exactly sixty minutes: the hour advances by
    one and the minute reading stays put.
    """
    hour = int(hour)
    minute = int(minute)
    duration = int(duration)
    end_total = (hour % 12) * 60 + minute + duration
    end_h = (end_total // 60) % 12
    end_h = 12 if end_h == 0 else end_h
    end_m = end_total % 60
    plan = {"end_h": end_h, "end_m": end_m, "kind": "same"}
    if duration == 60:
        plan["kind"] = "hour"
        return plan
    if minute != 0 and duration >= 60 - minute:
        plan["kind"] = "cross"
        plan["bridge_h"] = _next_hour(hour)
        plan["bridge_m"] = 0
        plan["to_hour"] = 60 - minute
        plan["rest"] = duration - (60 - minute)
    return plan


def _span_text(number: int, words: dict[str, Any]) -> str:
    unit = str(words.get("unit") or "min")
    if unit == "min":
        return f"{int(number)} min"
    return f"{int(number)}{unit}"


def _outline(target: Any, width: float = 5, buff: float = 0.08) -> Any:
    from manim import SurroundingRectangle

    ring = SurroundingRectangle(target, color=GREEN, buff=buff, stroke_width=width)
    ring.set_fill(opacity=0)
    ring.vf_stroke_only = True
    return ring


def _struck(text: str, write: Any, size: int, stroke: float = 4) -> Any:
    """A reading with a cross through it. The cross is the picture of 'do not write this'.

    A single digit is about as wide as it is tall. A corner-to-corner cross
    fills that glyph, so 0 reads as a crossed circle. A short light cross
    through the middle leaves the digit visible. A longer reading keeps the
    full cross, which already stays readable at teaching size.
    """
    from manim import Line, VGroup

    label = write(str(text), size)
    width = float(label.width)
    height = float(label.height)
    narrow = width < height * 1.45
    if narrow:
        cx = float(label.get_center()[0])
        cy = float(label.get_center()[1])
        half_w = width * 0.22
        half_h = height * 0.22
        # Sit the cross up and to the right of centre so it does not cover the digit.
        ox = width * 0.08
        oy = height * 0.1
        down = Line(
            [cx - half_w + ox, cy + half_h + oy, 0],
            [cx + half_w + ox, cy - half_h + oy, 0],
            color=NAVY, stroke_width=2,
        )
        up = Line(
            [cx + half_w + ox, cy + half_h + oy, 0],
            [cx - half_w + ox, cy - half_h + oy, 0],
            color=NAVY, stroke_width=2,
        )
    else:
        pad = 0.08
        left = float(label.get_left()[0]) - pad
        right = float(label.get_right()[0]) + pad
        bottom = float(label.get_bottom()[1]) - pad
        top = float(label.get_top()[1]) + pad
        down = Line([left, top, 0], [right, bottom, 0], color=NAVY, stroke_width=stroke)
        up = Line([right, top, 0], [left, bottom, 0], color=NAVY, stroke_width=stroke)
    down.vf_strike = True
    up.vf_strike = True
    group = VGroup(label, down, up)
    group.vf_label = label
    group.vf_narrow = narrow
    return group


def _readout(text: str, write: Any, size: int, fill: str = CREAM, min_w: float = 1.15) -> Any:
    chip = _cell(write(text, size), fill, min_w=min_w, min_h=0.72)
    chip.vf_reading = text
    return chip


def _tag(text: Any, write: Any, size: int) -> Any:
    return write(str(text), size)


def _mark_clearance(group: Any) -> None:
    """Portrait takeaway only. A wrapped title can sit on a new cue.

    Landscape cues, and every earlier picture, leave the flag unset.
    """
    if _portrait():
        group.vf_title_clearance = True


def _digital_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """09:06 split into the hour, the colon, and the minute.

    Line 2 marks the hour. Line 3 marks the minute. A cue shows the finished
    reading, because a takeaway line does not play the three steps.
    """
    from manim import VGroup

    hour = int(labels["hour"])
    minute = int(labels["minute"])
    pad = bool(labels.get("pad"))
    if cue:
        # One reading. The teaching beat is the one that splits hour and minute.
        chip = _readout(_time_text(hour, minute, pad), write, 52, min_w=1.7)
        board = _fresh(chip)
        board.vf_chips = [chip]
        board.vf_reading = _time_text(hour, minute, pad)
        _mark_clearance(board)
        return board
    size = 68
    word_size = 22 if cue else 32
    min_w = 0.78 if cue else 1.25
    hh = f"{hour:02d}" if pad else str(hour)
    mm = f"{minute:02d}"
    hour_chip = _readout(hh, write, size, min_w=min_w)
    colon = write(":", size)
    minute_chip = _readout(mm, write, size, min_w=min_w)
    # Leave a clear gap for the colon. The rings sit just outside each chip.
    row = VGroup(hour_chip, colon, minute_chip).arrange(RIGHT, buff=0.42)
    hour_word = _tag(labels.get("hour_word") or "Hour", write, word_size)
    minute_word = _tag(labels.get("minute_word") or "Minute", write, word_size)
    hour_word.next_to(hour_chip, DOWN, buff=0.1)
    minute_word.next_to(minute_chip, DOWN, buff=0.1)
    hour_ring = _outline(hour_chip, 4 if cue else 6)
    minute_ring = _outline(minute_chip, 4 if cue else 6)
    group = VGroup(row, hour_word, minute_word, hour_ring, minute_ring)
    group.vf_chips = [hour_chip, minute_chip]
    group.vf_one_row = row
    board = _fresh(group)
    board.vf_chips = group.vf_chips
    board.vf_reading = _time_text(hour, minute, pad)
    if cue:
        _mark_clearance(board)
        return board
    board.vf_later.extend([hour_ring, hour_word])
    board.vf_last = [minute_ring, minute_word]
    return board


def _order_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Two same-morning times, left to right. A mid time sits between them.

    The row stays one line in both frames. It is not folded into a grid.
    """
    from manim import VGroup

    part = str(labels.get("part") or "minutes")
    size = 32 if cue else 52
    min_w = 1.05 if cue else 1.45
    early = _readout(_time_text(int(labels["a_hour"]), int(labels["a_minute"])), write, size, min_w=min_w)
    late = _readout(_time_text(int(labels["b_hour"]), int(labels["b_minute"])), write, size, min_w=min_w)
    chips = [early, late]
    mid = None
    if labels.get("mid_hour") is not None and labels.get("mid_minute") is not None:
        mid = _readout(_time_text(int(labels["mid_hour"]), int(labels["mid_minute"])), write, size, min_w=min_w)
        chips = [early, mid, late]
    # A cue stays one row. The false "45 > 5" sits beside the times, not under them,
    # so a portrait cell does not shrink the readings.
    if cue and part == "hours":
        a_m = int(labels["a_minute"])
        b_m = int(labels["b_minute"])
        left_m, right_m = (a_m, b_m) if a_m >= b_m else (b_m, a_m)
        wrong = _struck(f"{left_m} > {right_m}", write, 28)
        chips.append(wrong)
    row = VGroup(*chips).arrange(RIGHT, buff=0.18 if cue else 0.42)
    if cue:
        group = VGroup(row)
        group.vf_chips = chips
        group.vf_one_row = row
        board = _fresh(group)
        board.vf_chips = chips
        _mark_clearance(board)
        return board
    bits = [row]
    early_tag = _tag(labels.get("earlier") or "Earlier", write, 28)
    late_tag = _tag(labels.get("later") or "Later", write, 28)
    early_tag.next_to(early, DOWN, buff=0.12)
    late_tag.next_to(late, DOWN, buff=0.12)
    bits.extend([early_tag, late_tag])
    rule = None
    between = None
    wrong = None
    # The rule sits above the times. Tags sit under each chip, so the two
    # lines do not cross.
    if part == "hours":
        rule = _tag(labels.get("hour_first") or "Hour first", write, 32)
        rule.next_to(row, UP, buff=0.22)
        bits.append(rule)
        a_m = int(labels["a_minute"])
        b_m = int(labels["b_minute"])
        left, right = (a_m, b_m) if a_m >= b_m else (b_m, a_m)
        wrong = _struck(f"{left} > {right}", write, 34)
        wrong.next_to(row, DOWN, buff=0.78)
        bits.append(wrong)
    else:
        rule = _tag(labels.get("compare_minutes") or "Compare minutes", write, 32)
        rule.next_to(row, UP, buff=0.22)
        bits.append(rule)
        if mid is not None:
            between = _tag(labels.get("between") or "Between", write, 28)
            between.next_to(mid, DOWN, buff=0.12)
            bits.append(between)
    group = VGroup(*bits)
    group.vf_chips = chips
    group.vf_one_row = row
    board = _fresh(group)
    board.vf_chips = chips
    if cue:
        _mark_clearance(board)
        return board
    later = [rule]
    last = []
    if mid is not None:
        last.append(mid)
        if between is not None:
            last.append(between)
    if wrong is not None:
        last.append(wrong)
    board.vf_later.extend(later)
    board.vf_last = last
    return board


def _records_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Two example minute records. The example label is on screen from the first line."""
    from manim import VGroup

    a = int(labels["a"])
    b = int(labels["b"])
    number_size = 32 if cue else 44
    header = _tag(labels.get("example") or "Example", write, 28 if cue else 36)
    unit = str(labels.get("unit") or "min")

    def card(name: str, minutes: int, fill: str) -> Any:
        # One line, so a portrait row does not stack the name over the minutes.
        line = write(f"{name}  {_span_text(minutes, {'unit': unit})}", number_size)
        box = _cell(line, fill, min_w=0.4 if cue else 1.85, min_h=0.62 if cue else 0.9)
        box.vf_name = name
        box.vf_minutes = minutes
        return box

    # Both cards stay cream. The last line rings the longer one, so line 1
    # does not give the answer away. A cue draws that ring immediately.
    card_a = card("A", a, CREAM)
    card_b = card("B", b, CREAM)
    result = None
    ring = None
    if a == b:
        result = _tag(labels.get("equal") or "Equal", write, 28 if cue else 36)
    else:
        result = _tag(labels.get("longer") or "Longer", write, 28 if cue else 36)
    if cue:
        # Header, both records, and the result stay on one line.
        pieces = [header, card_a, card_b, result]
        row = VGroup(*pieces).arrange(RIGHT, buff=0.16)
        if a != b:
            winner = card_a if a > b else card_b
            ring = _outline(winner, 4)
            group = VGroup(row, ring)
        else:
            group = VGroup(row)
        group.vf_chips = [card_a, card_b]
        group.vf_one_row = row
        board = _fresh(group)
        board.vf_chips = group.vf_chips
        board.vf_example = header
        _mark_clearance(board)
        return board
    row = VGroup(card_a, card_b).arrange(RIGHT, buff=0.55)
    header.next_to(row, UP, buff=0.16)
    bits = [header, row]
    if a == b:
        result.next_to(row, DOWN, buff=0.16)
        bits.append(result)
    else:
        winner = card_a if a > b else card_b
        result.next_to(winner, DOWN, buff=0.14)
        ring = _outline(winner, 6)
        bits.extend([result, ring])
    group = VGroup(*bits)
    group.vf_chips = [card_a, card_b]
    group.vf_one_row = row
    board = _fresh(group)
    board.vf_chips = group.vf_chips
    board.vf_example = header
    if cue:
        _mark_clearance(board)
        return board
    board.vf_later.append(card_b)
    last = [item for item in (result, ring) if item is not None]
    board.vf_last = last
    return board


def _forward_cue_board(labels: dict[str, Any], write: Any, plan: dict[str, Any]) -> Any:
    """The times stay one row. A false reading sits under the duration.

    Putting 3:70 or 10-35 on the time row shrinks it to a scribble. Under the
    duration chip it keeps a readable size. The teaching beat is unchanged.
    """
    from manim import VGroup

    hour = int(labels["hour"])
    minute = int(labels["minute"])
    duration = int(labels["duration"])
    ask = str(labels.get("ask") or "finish")
    size = 40
    unit = {"unit": labels.get("unit") or "min"}
    start = _readout(_time_text(hour, minute), write, size, min_w=0.2)
    end = _readout(
        _time_text(plan["end_h"], plan["end_m"]), write, size,
        GOLD if ask == "finish" else CREAM, min_w=0.2,
    )
    bits = [start]
    chips = [start]
    if plan["kind"] == "cross":
        bridge = _readout(_time_text(plan["bridge_h"], plan["bridge_m"]), write, size, min_w=0.2)
        bits.extend([_pointer(), bridge, _pointer(), end])
        chips.extend([bridge, end])
    else:
        bits.extend([_pointer(), end])
        chips.append(end)
    duration_chip = _readout(
        _span_text(duration, unit), write, 36,
        GOLD if ask == "elapsed" else CREAM, min_w=0.2,
    )
    bits.append(duration_chip)
    row = VGroup(*bits).arrange(RIGHT, buff=0.1)
    wrong = None
    # A cue is scaled down, and Manim leaves stroke widths in pixels.
    # A teaching-weight cross would blot these smaller readings.
    if ask == "elapsed" and plan["kind"] == "hour":
        wrong = _struck("0", write, 56, stroke=2)
    elif ask == "elapsed" and plan["kind"] == "cross":
        wrong = _struck(f"{plan['end_m']}-{minute}", write, 56, stroke=2)
    elif ask == "finish" and plan["kind"] == "cross":
        wrong = _struck(f"{hour}:{minute + duration}", write, 56, stroke=2)
    if wrong is not None:
        wrong.next_to(duration_chip, DOWN, buff=0.12)
    parts = [row]
    if wrong is not None:
        parts.append(wrong)
    if plan["kind"] == "hour" and ask == "finish":
        parts.append(_outline(end, 4))
    group = VGroup(*parts)
    group.vf_chips = chips
    group.vf_one_row = row
    group.vf_wrong = wrong
    board = _fresh(group)
    board.vf_chips = chips
    board.vf_plan = plan
    board.vf_wrong = wrong
    _mark_clearance(board)
    return board


def _forward_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Count forward from a start time. The row is one line, including a bridge hour.

    A finish answer is the clock time at the end. An elapsed answer is the
    duration, drawn in gold so it is not another clock time.
    """
    from manim import VGroup

    hour = int(labels["hour"])
    minute = int(labels["minute"])
    duration = int(labels["duration"])
    ask = str(labels.get("ask") or "finish")
    plan = _forward_plan(hour, minute, duration)
    if cue:
        return _forward_cue_board(labels, write, plan)
    size = 48
    min_w = 1.02 if cue else 1.4
    unit = {"unit": labels.get("unit") or "min"}
    start = _readout(_time_text(hour, minute), write, size, min_w=min_w)
    end = _readout(_time_text(plan["end_h"], plan["end_m"]), write, size, GOLD if ask == "finish" else CREAM, min_w=min_w)
    chips = [start]
    hop_bits = []
    arrow_1 = _pointer()
    if plan["kind"] == "cross":
        bridge = _readout(_time_text(plan["bridge_h"], plan["bridge_m"]), write, size, min_w=min_w)
        arrow_2 = _pointer()
        to_hour = _tag(f"+{plan['to_hour']}", write, 22 if cue else 28)
        rest = _tag(f"+{plan['rest']}", write, 22 if cue else 28)
        chips.extend([bridge, end])
        row = VGroup(start, arrow_1, bridge, arrow_2, end).arrange(RIGHT, buff=0.16)
        # Above the whole row, centred on each arrow, so the chunk labels
        # do not sit on the corners of the time chips.
        to_hour.next_to(row, UP, buff=0.12)
        rest.next_to(row, UP, buff=0.12)
        to_hour.set_x(float(arrow_1.get_center()[0]))
        rest.set_x(float(arrow_2.get_center()[0]))
        hop_bits.extend([arrow_1, bridge, to_hour, arrow_2, rest])
    else:
        chips.append(end)
        row = VGroup(start, arrow_1, end).arrange(RIGHT, buff=0.16 if cue else 0.22)
        hop_bits.append(arrow_1)
    bits = [row]
    duration_chip = _readout(_span_text(duration, unit), write, 26 if cue else 34, GOLD if ask == "elapsed" else CREAM, min_w=1.0 if cue else 1.3)
    duration_chip.next_to(row, DOWN, buff=0.18)
    bits.append(duration_chip)
    wrong = None
    if ask == "elapsed" and plan["kind"] == "hour":
        wrong = _struck("0", write, 28 if cue else 36)
    elif ask == "elapsed" and plan["kind"] == "cross":
        wrong = _struck(f"{plan['end_m']}-{minute}", write, 26 if cue else 32)
    elif ask == "finish" and plan["kind"] == "cross":
        wrong = _struck(f"{hour}:{minute + duration}", write, 26 if cue else 32)
    if wrong is not None:
        wrong.next_to(duration_chip, DOWN, buff=0.12)
        bits.append(wrong)
    finish_ring = None
    if plan["kind"] == "hour" and ask == "finish":
        finish_ring = _outline(end, 4 if cue else 6)
        bits.append(finish_ring)
    for extra in hop_bits:
        if extra not in row:
            bits.append(extra)
    group = VGroup(*bits)
    group.vf_chips = chips
    group.vf_one_row = row
    board = _fresh(group)
    board.vf_chips = chips
    board.vf_plan = plan
    if cue:
        _mark_clearance(board)
        return board
    if plan["kind"] == "cross":
        # Line 2 reaches the next hour and shows both chunks. Line 3 is the end.
        board.vf_later.extend([arrow_1, bridge, to_hour, arrow_2, rest])
        board.vf_last = [end]
        if ask == "elapsed":
            board.vf_last.append(duration_chip)
        if wrong is not None:
            board.vf_last.append(wrong)
    elif plan["kind"] == "hour":
        # Line 2 shows the hour move and the same minute. Line 3 marks the answer.
        board.vf_later.extend([arrow_1, end])
        board.vf_last = []
        if finish_ring is not None:
            board.vf_last.append(finish_ring)
        if ask == "elapsed":
            board.vf_last.append(duration_chip)
        if wrong is not None:
            board.vf_last.append(wrong)
    elif ask == "finish":
        board.vf_later.append(arrow_1)
        board.vf_last = [end]
    else:
        board.vf_later.extend([arrow_1, end])
        board.vf_last = [duration_chip]
    return board


def _digital_cue(picture: Any, write: Any, lang: str) -> Any:
    from scene_registry import minute_face_words

    words = minute_face_words(lang)
    pad = len(picture) > 4 and picture[4] is True
    return _digital_board({
        "hour": int(picture[2]),
        "minute": int(picture[3]),
        "pad": pad,
        **words,
    }, write, cue=True)


def _order_cue(picture: Any, write: Any, lang: str) -> Any:
    from scene_registry import minute_face_words

    words = minute_face_words(lang)
    labels = {
        "part": picture[2],
        "a_hour": int(picture[3]),
        "a_minute": int(picture[4]),
        "b_hour": int(picture[5]),
        "b_minute": int(picture[6]),
        **words,
    }
    if len(picture) > 8:
        labels["mid_hour"] = int(picture[7])
        labels["mid_minute"] = int(picture[8])
    return _order_board(labels, write, cue=True)


def _records_cue(picture: Any, write: Any, lang: str) -> Any:
    from scene_registry import minute_face_words

    words = minute_face_words(lang)
    return _records_board({
        "a": int(picture[2]),
        "b": int(picture[3]),
        **words,
    }, write, cue=True)


def _forward_cue(picture: Any, write: Any, lang: str) -> Any:
    from scene_registry import minute_face_words

    words = minute_face_words(lang)
    return _forward_board({
        "hour": int(picture[2]),
        "minute": int(picture[3]),
        "duration": int(picture[4]),
        "ask": picture[5],
        **words,
    }, write, cue=True)


def _hours_text(number: int, words: dict[str, Any]) -> str:
    unit = str(words.get("hours") or "h")
    if unit == "h":
        return f"{int(number)} h"
    return f"{int(number)}{unit}"


def _day_count(number: int, words: dict[str, Any]) -> str:
    unit = str(words.get("day_unit") or "days")
    if unit == "days":
        return f"{int(number)} days"
    return f"{int(number)}{unit}"


def _month_title(year: int, month: int, lang: str) -> str:
    if lang == "en":
        return f"{calendar.month_abbr[int(month)]} {int(year)}"
    return f"{int(year)}年{int(month)}月"


def _finish_cue(group: Any, chips: Any) -> Any:
    group.vf_chips = chips
    group.vf_one_row = chips[0] if len(chips) == 1 else group
    board = _fresh(group)
    board.vf_chips = chips
    if len(chips) > 1:
        board.vf_one_row = group
    _mark_clearance(board)
    return board


def _halves_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Midnight to noon, then noon to the next midnight. 12 hours and 12 hours.

    The picture is a duration. It does not write 13:00 or 24:00.
    """
    from manim import VGroup

    size = 26 if cue else 34
    midnight = _readout(labels.get("midnight") or "Midnight", write, size, min_w=1.0)
    noon = _readout(labels.get("noon") or "Noon", write, size, min_w=0.9)
    noon_again = _readout(labels.get("noon") or "Noon", write, size, min_w=0.9)
    midnight_again = _readout(labels.get("midnight") or "Midnight", write, size, min_w=1.0)
    first = _readout(_hours_text(12, labels), write, size, GOLD, min_w=0.8)
    second = _readout(_hours_text(12, labels), write, size, GOLD, min_w=0.8)
    total = _readout(_hours_text(24, labels), write, 30 if cue else 40, GOLD, min_w=0.9)
    sleep = _readout(labels.get("sleep") or "Sleep", write, 22 if cue else 28, min_w=0.7)
    if cue:
        row = VGroup(sleep, first, second, total).arrange(RIGHT, buff=0.1)
        board = _finish_cue(row, [sleep, first, second, total])
        board.vf_span = (12, 12, 24)
        return board
    top = VGroup(midnight, first, noon).arrange(RIGHT, buff=0.18)
    bottom = VGroup(noon_again, second, midnight_again).arrange(RIGHT, buff=0.18)
    bars = VGroup(top, bottom).arrange(DOWN, buff=0.28)
    sleep.next_to(bars, UP, buff=0.14)
    total.next_to(bars, DOWN, buff=0.18)
    group = VGroup(sleep, bars, total)
    board = _fresh(group)
    board.vf_later = [first]
    board.vf_last = [second]
    board.vf_span = (12, 12, 24)
    return board


def _period_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """A clock reading with a.m. or p.m. The digits alone do not name the period."""
    from manim import VGroup

    hour = int(labels["hour"])
    minute = int(labels["minute"])
    period = str(labels.get("period") or "am")
    face = str(labels.get("face") or "analogue")
    mark = labels.get("am") if period == "am" else labels.get("pm")
    situation = labels.get("morning") if period == "am" else labels.get("afternoon")
    reading = f"{_time_text(hour, minute)} {mark}"
    if cue:
        # The teaching clock is large. A takeaway row keeps the reading, which
        # already joins the time and a.m. or p.m.
        chip = _readout(reading, write, 32, GOLD, min_w=1.4)
        board = _finish_cue(chip, [chip])
        board.vf_reading = reading
        return board
    if face == "digital":
        digits = _readout(_time_text(hour, minute), write, 64, min_w=1.8)
        mark_chip = _readout(str(mark), write, 44, GOLD, min_w=1.15)
        situation_tag = _tag(situation, write, 34)
        row = VGroup(digits, mark_chip).arrange(RIGHT, buff=0.22)
        situation_tag.next_to(row, UP, buff=0.16)
        group = VGroup(situation_tag, row)
        board = _fresh(group)
        board.vf_later = [situation_tag]
        board.vf_last = [mark_chip]
        board.vf_reading = reading
        return board
    am = _readout(labels.get("am") or "a.m.", write, 36, GOLD if period == "am" else CREAM, min_w=1.05)
    pm = _readout(labels.get("pm") or "p.m.", write, 36, GOLD if period == "pm" else CREAM, min_w=1.05)
    noon = _tag(labels.get("noon") or "Noon", write, 28)
    rule = VGroup(am, noon, pm).arrange(RIGHT, buff=0.18)
    clock = _clock(hour, minute, write, radius=1.28, every=True)
    situation_tag = _tag(situation, write, 32)
    if _portrait():
        body = VGroup(clock, situation_tag).arrange(DOWN, buff=0.1)
    else:
        body = VGroup(clock, situation_tag).arrange(RIGHT, buff=0.28)
    joined = _readout(reading, write, 36, GOLD, min_w=1.8)
    stack = VGroup(rule, body, joined).arrange(DOWN, buff=0.2)
    ring = _outline(joined, 6)
    group = VGroup(stack, ring)
    board = _fresh(group)
    board.vf_later = [clock, situation_tag]
    board.vf_last = [joined, ring]
    board.vf_reading = reading
    board.vf_hour = clock.vf_hour
    board.vf_minute = clock.vf_minute
    board.vf_face = clock.vf_face
    return board


def _noon_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """12:00 on both clocks, named noon. No 12 a.m. or 12 p.m. label."""
    from manim import VGroup

    clock = _clock(12, 0, write, radius=0.32 if cue else 1.2)
    digital = _readout("12:00", write, 28 if cue else 48, min_w=1.0)
    word = _readout(labels.get("noon") or "Noon", write, 28 if cue else 40, GOLD, min_w=0.9)
    if cue:
        row = VGroup(digital, word).arrange(RIGHT, buff=0.1)
        board = _finish_cue(row, [digital, word])
        board.vf_reading = "12:00"
        return board
    clocks = VGroup(clock, digital).arrange(RIGHT, buff=0.36)
    word.next_to(clocks, DOWN, buff=0.2)
    ring = _outline(word, 6)
    group = VGroup(clocks, word, ring)
    board = _fresh(group)
    board.vf_later = [word]
    board.vf_last = [ring]
    board.vf_reading = "12:00"
    board.vf_hour = clock.vf_hour
    board.vf_minute = clock.vf_minute
    board.vf_face = clock.vf_face
    return board


def _midnight_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """12:00 midnight. Monday ends and Tuesday begins. The same digits can be noon."""
    from manim import VGroup

    size = 26 if cue else 40
    digital = _readout("12:00", write, size, min_w=1.0)
    night = _readout(labels.get("midnight") or "Midnight", write, size, GOLD, min_w=0.9)
    monday = _readout(f"{labels.get('monday') or 'Monday'} {labels.get('ends') or 'ends'}", write, 22 if cue else 30)
    tuesday = _readout(f"{labels.get('tuesday') or 'Tuesday'} {labels.get('begins') or 'begins'}", write, 22 if cue else 30)
    days = VGroup(monday, _pointer(), tuesday).arrange(RIGHT, buff=0.12)
    noon = _readout(f"12:00 {labels.get('noon') or 'Noon'}", write, 22 if cue else 30, min_w=1.2)
    if cue:
        # Hug the words. A wide minimum makes the portrait row shrink the digits.
        clock = _readout("12:00", write, 32, min_w=0.55)
        named = _readout(labels.get("midnight") or "Midnight", write, 32, GOLD, min_w=0.55)
        short_days = {
            "en": "Mon → Tue",
            "zh": "周一→周二",
            "zh_hk": "週一→週二",
        }
        when = _readout(
            short_days.get(str(labels.get("lang") or "en"), "Mon → Tue"),
            write, 30, min_w=0.55,
        )
        row = VGroup(clock, named, when).arrange(RIGHT, buff=0.08)
        board = _finish_cue(row, [clock, named, when])
        board.vf_reading = "12:00"
        return board
    top = VGroup(digital, night).arrange(RIGHT, buff=0.2)
    stack = VGroup(top, days, noon).arrange(DOWN, buff=0.22)
    board = _fresh(stack)
    board.vf_later = [days]
    board.vf_last = [noon]
    board.vf_reading = "12:00"
    return board


def _cards_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """A card just before midnight and a card just after it. Then the 24-hour day."""
    from manim import VGroup

    def card(day: str, time: str, when: str) -> Any:
        head = write(day, 22 if cue else 30)
        reading = _readout(time, write, 24 if cue else 40, min_w=0.8)
        note = write(when, 18 if cue else 26)
        col = VGroup(head, reading, note).arrange(DOWN, buff=0.06)
        return col, reading

    left, left_time = card(
        labels.get("monday") or "Monday", "11:59", labels.get("before") or "Before",
    )
    right, right_time = card(
        labels.get("tuesday") or "Tuesday", "12:01", labels.get("after") or "After",
    )
    little = _tag(labels.get("little") or "2 min", write, 20 if cue else 28)
    total = _readout(_hours_text(24, labels), write, 24 if cue else 36, GOLD, min_w=0.8)
    if cue:
        short_days = {
            "en": ("Mon", "Tue"),
            "zh": ("周一", "周二"),
            "zh_hk": ("週一", "週二"),
        }
        left_name, right_name = short_days.get(str(labels.get("lang") or "en"), ("Mon", "Tue"))
        before = _readout(f"{left_name} 11:59", write, 32, min_w=0.6)
        after = _readout(f"{right_name} 12:01", write, 32, GOLD, min_w=0.6)
        row = VGroup(before, after).arrange(RIGHT, buff=0.1)
        board = _finish_cue(row, [before, after])
        board.vf_reading = "12:01"
        return board
    pair = VGroup(left, little, right).arrange(RIGHT, buff=0.22)
    total.next_to(pair, DOWN, buff=0.22)
    ends = VGroup(
        _tag(labels.get("midnight") or "Midnight", write, 24),
        _pointer(),
        _tag(labels.get("midnight") or "Midnight", write, 24),
    ).arrange(RIGHT, buff=0.1)
    ends.next_to(total, DOWN, buff=0.1)
    group = VGroup(pair, total, ends)
    board = _fresh(group)
    board.vf_later = [little, right]
    board.vf_last = [total, ends]
    board.vf_span = (24,)
    return board


def _boundary_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    part = str(labels.get("part") or "noon")
    if part == "midnight":
        return _midnight_board(labels, write, cue)
    if part == "cards":
        return _cards_board(labels, write, cue)
    return _noon_board(labels, write, cue)


def _sheet_cell(text: Any, write: Any, size: int, width: float, height: float, fill: str) -> Any:
    from manim import VGroup

    if text:
        label = write(str(text), size)
        if float(label.width) > width - 0.06 and float(label.width) > 0:
            label.scale((width - 0.06) / float(label.width))
    else:
        label = None
    box = _blank_cell(width, height)
    if fill == GOLD:
        box.set_fill(GOLD, opacity=1)
    cell = VGroup(box, label) if label is not None else VGroup(box)
    if label is not None:
        label.move_to(box)
    cell.vf_box = box
    cell.vf_date = text or None
    return cell


def _month_sheet(year: int, month: int, labels: dict[str, Any], write: Any, full: bool = True, cue: bool = False) -> Any:
    """One month. The last numbered date is gold. Blank cells have no digit."""
    from manim import VGroup

    lang = str(labels.get("lang") or "en")
    names = list(labels.get("days") or WEEKDAYS.get(lang) or WEEKDAYS["en"])
    last = calendar.monthrange(int(year), int(month))[1]
    weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(int(year), int(month))
    skipped = False
    if not full:
        # Keep the opening week (its blanks are not dates) and the week that
        # holds the last date. The middle weeks stay off this smaller card.
        first = weeks[0]
        closing = next(week for week in weeks if last in week)
        skipped = first is not closing
        weeks = [first] if not skipped else [first, closing]
    date_size = 18 if cue else 28
    head_size = 14 if cue else 20
    title_size = 20 if cue else 32
    probe = write(str(last), date_size)
    cell_w = max(0.38 if cue else 0.56, float(probe.width) + (0.12 if cue else 0.2))
    cell_h = max(0.32 if cue else 0.48, float(probe.height) + (0.1 if cue else 0.16))
    heads = []
    for name in names:
        heads.append(_sheet_cell(name, write, head_size, cell_w, cell_h * 0.8, CREAM))
    header = VGroup(*heads).arrange(RIGHT, buff=0.04)
    rows = []
    last_cell = None
    blank = None
    dated = []
    for week in weeks:
        row_cells = []
        for number in week:
            if number == 0:
                cell = _sheet_cell("", write, date_size, cell_w, cell_h, CREAM)
                cell.vf_blank = True
                if blank is None:
                    blank = cell
            else:
                fill = GOLD if number == last else CREAM
                cell = _sheet_cell(str(number), write, date_size, cell_w, cell_h, fill)
                cell.vf_blank = False
                dated.append(cell)
                if number == last:
                    last_cell = cell
            row_cells.append(cell)
        rows.append(VGroup(*row_cells).arrange(RIGHT, buff=0.04))
    if skipped and len(rows) == 2:
        gap = write("…", head_size)
        grid = VGroup(rows[0], gap, rows[1]).arrange(DOWN, buff=0.08)
    else:
        grid = VGroup(*rows).arrange(DOWN, buff=0.08)
    for row in rows:
        row.shift(RIGHT * (header.get_left()[0] - row.get_left()[0]))
    title = write(_month_title(year, month, lang), title_size)
    if float(title.width) > float(header.width) and float(title.width) > 0:
        title.scale(float(header.width) / float(title.width))
    body = VGroup(header, grid).arrange(DOWN, buff=0.14)
    title.next_to(body, UP, buff=0.08)
    badge = _readout(_day_count(last, labels), write, 22 if cue else 32, GOLD, min_w=0.7)
    badge.next_to(body, DOWN, buff=0.08)
    group = VGroup(title, body, badge)
    group.vf_last_cell = last_cell
    group.vf_blank = blank
    group.vf_last_number = last
    group.vf_year = int(year)
    group.vf_month = int(month)
    group.vf_badge = badge
    group.vf_title = title
    group.vf_header = header
    group.vf_left = float(header.get_left()[0])
    group.vf_right = float(header.get_right()[0])
    group.vf_dated = dated
    return group


def _overlaps(left: Any, right: Any, pad: float = 0.04) -> bool:
    return not (
        float(left.get_right()[0]) < float(right.get_left()[0]) - pad
        or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
        or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
        or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
    )


def _event_count_label(number: int, labels: dict[str, Any]) -> str:
    lang = str(labels.get("lang") or "en")
    if lang == "en":
        unit = "day" if int(number) == 1 else "days"
        return f"{int(number)} {unit}"
    return _day_count(int(number), labels)


def _event_date_label(triple: Any, lang: str) -> str:
    _year, month, day = int(triple[0]), int(triple[1]), int(triple[2])
    if lang == "en":
        return f"{day} {calendar.month_abbr[month]}"
    if lang == "zh_hk":
        return f"{month}月{day}號"
    return f"{month}月{day}日"


def _mark_fill(box: Any) -> Any:
    """A gold wash inside a date cell. The date stays on top of it."""
    from manim import RoundedRectangle

    gold = RoundedRectangle(
        width=max(0.2, float(box.width) - 0.06),
        height=max(0.2, float(box.height) - 0.06),
        corner_radius=0.06,
        stroke_width=0,
        fill_color=GOLD,
        fill_opacity=1,
    )
    gold.move_to(box)
    gold.set_opacity(0)
    gold.vf_mark = True
    return gold


def _event_sheet(year: int, month: int, labels: dict[str, Any], write: Any, marked: set[int], compact: bool = False) -> Any:
    """One month for an event. The last date is not gold. Marks are opt-in washes."""
    from manim import VGroup

    lang = str(labels.get("lang") or "en")
    # Full weekday names, the same words as a length grid: Mon Tue Wed.
    # The cell is wider than the name, and a gap sits between columns,
    # so Wed does not touch Thu. This sheet is opt-in.
    names = list(labels.get("days") or WEEKDAYS.get(lang) or WEEKDAYS["en"])
    last = calendar.monthrange(int(year), int(month))[1]
    weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(int(year), int(month))
    gaps: list[bool] = []
    if compact:
        # A tall frame cannot grow six weeks under a second month.
        # Keep the opening week, so the month does not look as if it starts
        # on a later date, plus every marked week. An ellipsis marks a skip.
        want_blank = bool(labels.get("blanks"))
        indexes = [0]
        for index, week in enumerate(weeks):
            if any(number in marked for number in week) and index not in indexes:
                indexes.append(index)
        if want_blank and not any(0 in weeks[index] for index in indexes):
            for index, week in enumerate(weeks):
                if 0 in week:
                    indexes.append(index)
                    break
        indexes = sorted(set(indexes))
        gaps = [indexes[index + 1] - indexes[index] > 1 for index in range(len(indexes) - 1)]
        weeks = [weeks[index] for index in indexes]
    # Dates stay the large type. Weekday names are smaller, in a cell that
    # still has padding, so Mon and Tue do not run together.
    date_size = 40
    # Full weekday names, with a gap so Mon and Tue do not touch. The cell
    # stays close to the name so a blank-cell note can sit beside the ring.
    head_size = 22
    title_size = 42
    date_probe = write(str(last), date_size)
    head_probes = [write(name, head_size) for name in names]
    cell_w = max([float(date_probe.width), *[float(probe.width) for probe in head_probes]]) + 0.04
    cell_h = max(float(date_probe.height), max(float(probe.height) for probe in head_probes)) + 0.04
    heads = []
    for name in names:
        label = write(name, head_size)
        box = _blank_cell(cell_w, cell_h * 0.92)
        label.move_to(box)
        cell = VGroup(box, label)
        cell.vf_box = box
        heads.append(cell)
    header = VGroup(*heads).arrange(RIGHT, buff=0.04)
    rows = []
    blank = None
    by_day = {}
    for week in weeks:
        row_cells = []
        for number in week:
            if number == 0:
                cell = _sheet_cell("", write, date_size, cell_w, cell_h, CREAM)
                cell.vf_blank = True
                cell.vf_day = None
                cell.vf_gold = None
                if blank is None:
                    blank = cell
            else:
                box = _blank_cell(cell_w, cell_h)
                label = write(str(number), date_size)
                label.move_to(box)
                gold = _mark_fill(box) if number in marked else None
                parts = [box]
                if gold is not None:
                    parts.append(gold)
                parts.append(label)
                cell = VGroup(*parts)
                cell.vf_box = box
                cell.vf_date = str(number)
                cell.vf_blank = False
                cell.vf_day = number
                cell.vf_gold = gold
                by_day[number] = cell
            row_cells.append(cell)
        rows.append(VGroup(*row_cells).arrange(RIGHT, buff=0.04))
    parts = []
    ellipses = []
    for index, row in enumerate(rows):
        parts.append(row)
        if index < len(gaps) and gaps[index]:
            # The ellipsis character draws as three squares. Circles stay
            # round, and cream stays visible on the black portrait field.
            from manim import Circle

            radius = 0.08
            dots = []
            for _ in range(3):
                dot = Circle(radius=radius, stroke_width=0, fill_opacity=1)
                dot.set_fill("#F7F4EE", opacity=1)
                dot.set_stroke(width=0)
                dots.append(dot)
            gap = VGroup(*dots).arrange(RIGHT, buff=radius)
            parts.append(gap)
            ellipses.append(gap)
    grid = VGroup(*parts).arrange(DOWN, buff=0.04)
    if ellipses:
        # Air above and below the mark, so it does not touch the weeks.
        extra = 0.16
        for gap in ellipses:
            mark_y = float(gap.get_center()[1])
            for part in parts:
                if part is gap:
                    continue
                if float(part.get_center()[1]) < mark_y:
                    part.shift(DOWN * extra)
            gap.shift(DOWN * (extra / 2.0))
    for row in rows:
        row.shift(RIGHT * (header.get_left()[0] - row.get_left()[0]))
    for gap in ellipses:
        gap.set_x(float(header.get_center()[0]))
    title = write(_month_title(year, month, lang), title_size)
    if float(title.width) > float(header.width) and float(title.width) > 0:
        title.scale(float(header.width) / float(title.width))
    body = VGroup(header, grid).arrange(DOWN, buff=0.08)
    title.next_to(body, UP, buff=0.06)
    group = VGroup(title, body)
    group.vf_blank = blank
    group.vf_year = int(year)
    group.vf_month = int(month)
    group.vf_title = title
    group.vf_header = header
    group.vf_by_day = by_day
    group.vf_weeks = rows
    group.vf_ellipsis = ellipses
    group.vf_last_number = last
    return group


def _park_chip(chip: Any, cell: Any, sheet: Any, others: Any) -> Any:
    """Put a chip under its own date, on that month, clear of the other month."""
    chip.next_to(sheet, DOWN, buff=0.08)
    half = float(chip.width) / 2.0
    left = float(sheet.get_left()[0]) + half
    right = float(sheet.get_right()[0]) - half
    center = float(cell.get_center()[0])
    if right > left:
        chip.set_x(min(max(center, left), right))
    else:
        chip.set_x(float(sheet.get_center()[0]))
    # Stay on this date's column. Only move down, so a neighbour month
    # cannot pull the chip onto a different day.
    for _ in range(8):
        if not any(_overlaps(chip, other) for other in others):
            break
        chip.shift(DOWN * 0.1)
    return chip


def _seat_under_date(chip: Any, cell: Any, sheet: Any, sheets: Any) -> Any:
    """Put this chip under its date. A month below moves down, not the chip."""
    chip.next_to(cell, DOWN, buff=0.06)
    half = float(chip.width) / 2.0
    left = float(sheet.get_left()[0]) + half
    right = float(sheet.get_right()[0]) - half
    center = float(cell.get_center()[0])
    if right > left:
        chip.set_x(min(max(center, left), right))
    else:
        chip.set_x(float(sheet.get_center()[0]))
    for other in sheets:
        if other is sheet or float(other.get_center()[1]) >= float(sheet.get_center()[1]):
            continue
        if not _overlaps(chip, other):
            continue
        need = float(other.get_top()[1]) - float(chip.get_bottom()[1]) + 0.10
        if need > 0:
            other.shift(DOWN * need)
    return chip


def _event_cue(labels: dict[str, Any], write: Any) -> Any:
    """A takeaway chip names the count or the date. It is not a second calendar."""
    answer = str(labels.get("answer") or "count")
    marks = list(labels.get("marks") or [])
    lang = str(labels.get("lang") or "en")
    if answer == "aid":
        text = labels.get("not_saved") or "Not saved"
    elif answer == "last" and marks:
        text = _event_date_label(marks[-1], lang)
    elif answer == "first" and marks:
        text = _event_date_label(marks[0], lang)
    else:
        text = _event_count_label(len(marks), labels)
    chip = _readout(text, write, 32, GOLD, min_w=0.9)
    board = _finish_cue(chip, [chip])
    board.vf_reading = text
    return board


def _event_grid_board(labels: dict[str, Any], write: Any) -> Any:
    """Marked event dates on the length-grid months. Unmarked grids never call this."""
    from manim import VGroup

    lang = str(labels.get("lang") or "en")
    months = [(int(pair[0]), int(pair[1])) for pair in (labels.get("months") or [])]
    marks: list[tuple[int, int, int]] = [
        (int(triple[0]), int(triple[1]), int(triple[2]))
        for triple in (labels.get("marks") or [])
    ]
    early = {
        (int(triple[0]), int(triple[1]), int(triple[2]))
        for triple in (labels.get("early") or [])
    }
    step2 = {
        (int(triple[0]), int(triple[1]), int(triple[2]))
        for triple in (labels.get("step2") or [])
    }
    by_month: dict[tuple[int, int], set[int]] = {}
    for year, month, day in marks:
        by_month.setdefault((year, month), set()).add(day)
    compact = _portrait() and len(months) > 1
    sheets = [
        _event_sheet(
            year, month, labels, write, by_month.get((year, month), set()), compact=compact,
        )
        for year, month in months
    ]
    portrait = _portrait()
    stacked = portrait and len(sheets) > 1
    if stacked:
        row = VGroup(*sheets).arrange(DOWN, buff=0.28, aligned_edge=LEFT)
    else:
        row = VGroup(*sheets).arrange(RIGHT, buff=0.28, aligned_edge=UP)
    located = {}
    for sheet in sheets:
        for day, cell in sheet.vf_by_day.items():
            located[(sheet.vf_year, sheet.vf_month, day)] = (sheet, cell)
    line2 = []
    line3 = []
    for triple in marks:
        _sheet, cell = located[triple]
        gold = cell.vf_gold
        if gold is None:
            continue
        if triple in early:
            gold.set_opacity(1)
        elif step2 and triple not in step2:
            line3.append(gold)
        else:
            line2.append(gold)

    chips = []

    def add_chip(text: Any, when: int, cell: Any = None, sheet: Any = None, fill: str = GOLD) -> Any:
        chip = _readout(text, write, 40, fill, min_w=0.85)
        chip.vf_reading = text
        if cell is not None and sheet is not None:
            if stacked:
                chip.vf_host = (cell, sheet)
            else:
                others = [other for other in sheets if other is not sheet]
                _park_chip(chip, cell, sheet, others)
        chips.append(chip)
        if when == 2:
            line2.append(chip)
        elif when == 3:
            line3.append(chip)
        return chip

    if labels.get("show_day_one") and marks:
        sheet, cell = located[marks[0]]
        add_chip(str(labels.get("day_one") or "Day 1"), 1, cell, sheet)
    if labels.get("end") and marks:
        sheet, cell = located[marks[-1]]
        add_chip(labels.get("end_word") or "End", 1, cell, sheet)
    if labels.get("one") and step2:
        only = next(iter(step2))
        sheet, cell = located[only]
        add_chip(_event_count_label(1, labels), 2, cell, sheet)
    answer = str(labels.get("answer") or "count")
    if answer == "last":
        sheet, cell = located[marks[-1]]
        add_chip(_event_date_label(marks[-1], lang), 3, cell, sheet)
    elif answer == "first":
        sheet, cell = located[marks[0]]
        add_chip(_event_date_label(marks[0], lang), 3, cell, sheet)
    if answer != "aid":
        add_chip(_event_count_label(len(marks), labels), 3)
    if labels.get("aid"):
        add_chip(labels.get("not_score") or "Not a score", 2)
        add_chip(labels.get("not_saved") or "Not saved", 3)

    if stacked:
        # Top month first, so a chip under April can push May down once.
        seated = []
        for chip in chips:
            host = getattr(chip, "vf_host", None)
            if host is None:
                continue
            seated.append((chip, host[0], host[1]))
        seated.sort(key=lambda item: -float(item[2].get_center()[1]))
        for chip, cell, sheet in seated:
            _seat_under_date(chip, cell, sheet, sheets)

    note = None
    blank_ring = None
    if labels.get("blanks"):
        owner = next((sheet for sheet in sheets if sheet.vf_blank is not None), None)
        if owner is not None:
            # Stack a long label so it can sit beside the ring. One line of
            # "Not a date" is wider than the margin of a seven-column month.
            from manim import VGroup

            words = str(labels.get("not_date") or "Not a date")
            tokens = words.split()
            if len(tokens) >= 2:
                lines = [" ".join(tokens[:-1]), tokens[-1]]
            elif len(words) >= 4:
                mid = len(words) // 2
                lines = [words[:mid], words[mid:]]
            else:
                lines = [words]
            parts = []
            for line in lines:
                part = _tag(line, write, 40)
                part.vf_blank_note = True
                parts.append(part)
            note = VGroup(*parts).arrange(DOWN, aligned_edge=LEFT, buff=0.03)
            blank = owner.vf_blank
            on_left = abs(float(blank.get_left()[0]) - float(owner.vf_header.get_left()[0])) < 0.12
            note.vf_blank_note = True
            note.vf_reading = str(labels.get("not_date") or "Not a date")
            note.vf_on_left = on_left
            blank_ring = _outline(blank, 4, buff=0.03)
            line3.extend([item for item in (note, blank_ring) if item is not None])

    # A chip parked under a date has left the origin. The count sits under the months.
    parked = []
    pending = []
    for chip in chips:
        if abs(float(chip.get_center()[0])) < 0.01 and abs(float(chip.get_center()[1])) < 0.01:
            pending.append(chip)
        else:
            parked.append(chip)
    band = None
    if pending:
        # A tall frame is narrow. Stack the words under the months.
        band = VGroup(*pending).arrange(DOWN if stacked else RIGHT, buff=0.1)
        blockers = list(sheets) + parked
        band.next_to(row, DOWN, buff=0.12)
        for _ in range(12):
            if not any(_overlaps(band, block) for block in blockers):
                break
            band.shift(DOWN * 0.08)

    bits = [row, *parked]
    if band is not None:
        bits.append(band)
    if blank_ring is not None:
        bits.append(blank_ring)
    group = VGroup(*bits)
    board = _fresh(group)
    board.vf_sheets = sheets
    board.vf_marks = marks
    board.vf_later = line2
    board.vf_last = line3
    board.vf_blank_note = note
    board.vf_event = True
    if note is not None:
        board.vf_margin_note = note
        board.vf_margin_blank = blank
        board.vf_margin_on_left = bool(getattr(note, "vf_on_left", True))
    board.vf_years = [sheet.vf_year for sheet in sheets]
    board.vf_months = [sheet.vf_month for sheet in sheets]
    board.vf_last_dates = [sheet.vf_last_number for sheet in sheets]
    board.vf_band = band
    return board


def _length_grid_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    from manim import VGroup

    # Opt-in event dates. A length grid with no marks keeps the drawing below.
    if cue and (labels.get("marks") or str(labels.get("answer") or "") == "aid"):
        return _event_cue(labels, write)
    if labels.get("marks") and not cue:
        return _event_grid_board(labels, write)
    months = [(int(pair[0]), int(pair[1])) for pair in (labels.get("months") or [])]
    if cue:
        # A takeaway row is short. The month and its last date stay one readable
        # line. The teaching picture is the calendar those lengths were read from.
        lang = str(labels.get("lang") or "en")
        chips = []
        lasts = []
        # Three full names no longer fit a portrait row at a readable size.
        # Two months keep the month. Three months of one lesson keep the year.
        many = len(months) >= 3
        for year, month in months:
            last = calendar.monthrange(year, month)[1]
            lasts.append(last)
            if many:
                # "Feb 2026 28" drops under 36px on a portrait takeaway row.
                # The year and the length stay. The spoken line names February.
                label = f"{year}  {last}"
            elif len(months) == 2:
                short = calendar.month_abbr[month] if lang == "en" else f"{month}月"
                label = f"{short}  {last}"
            else:
                label = f"{_month_title(year, month, lang)}  {last}"
            chips.append(_readout(label, write, 30, GOLD, min_w=0.7))
        row = VGroup(*chips).arrange(RIGHT, buff=0.1)
        board = _finish_cue(row, chips)
        board.vf_last_dates = lasts
        board.vf_years = [year for year, _month in months]
        board.vf_months = [month for _year, month in months]
        return board
    # A portrait stack of full grids shrinks the dates. Keep the last week,
    # the weekday columns, and a large length when more than one month is stacked.
    full = not cue and not (_portrait() and len(months) > 1)
    sheets = [_month_sheet(year, month, labels, write, full=full, cue=cue) for year, month in months]
    portrait = _portrait()
    note = None
    blank_ring = None
    # Side by side in a wide frame, tops level so a shorter month does not
    # drop its title. A tall frame stacks compact cards.
    if portrait and len(sheets) > 1 and not cue:
        row = VGroup(*sheets).arrange(DOWN, buff=0.28, aligned_edge=LEFT)
    else:
        row = VGroup(*sheets).arrange(RIGHT, buff=0.12 if cue else 0.36, aligned_edge=UP)
    # Opt-in. The words sit beside the empty cell, not under the day count.
    show_blank = bool(labels.get("blanks")) and not cue
    owner = next((sheet for sheet in sheets if sheet.vf_blank is not None), None) if show_blank else None
    if owner is not None:
        note = _tag(labels.get("not_date") or "Not a date", write, 28)
        blank = owner.vf_blank
        limit = float(blank.height) * 0.92
        if float(note.height) > limit > 0:
            note.scale(limit / float(note.height))
        on_left = abs(float(blank.get_left()[0]) - float(owner.vf_header.get_left()[0])) < 0.12
        # Clear the ring, which sits just outside the cell.
        note.next_to(blank, LEFT if on_left else RIGHT, buff=0.22)
        note.vf_blank_note = True
        blank_ring = _outline(blank, 4, buff=0.03)
    bits = [row]
    if note is not None:
        bits.append(note)
    if blank_ring is not None:
        bits.append(blank_ring)
    group = VGroup(*bits)
    board = _fresh(group)
    board.vf_blank_note = note
    board.vf_sheets = sheets
    board.vf_last_dates = [sheet.vf_last_number for sheet in sheets]
    board.vf_years = [sheet.vf_year for sheet in sheets]
    board.vf_months = [sheet.vf_month for sheet in sheets]
    if cue:
        _mark_clearance(board)
        return board
    rings = []
    badges = []
    for sheet in sheets:
        if sheet.vf_last_cell is not None:
            rings.append(_outline(sheet.vf_last_cell, 4, buff=0.03))
        badges.append(sheet.vf_badge)
    for ring in rings:
        group.add(ring)
    board.vf_later = badges + rings
    board.vf_last = [item for item in (note, blank_ring) if item is not None]
    return board


def _length_list_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """The twelve lengths of one year. February is marked. Not a guess of 30."""
    from manim import VGroup

    year = int(labels.get("year") or 2027)
    lang = str(labels.get("lang") or "en")
    lengths = [calendar.monthrange(year, month)[1] for month in range(1, 13)]
    heading = write(str(year), 28 if cue else 36)

    def pair(month: int, last: int) -> Any:
        short = calendar.month_abbr[month] if lang == "en" else f"{month}月"
        name = write(short, 16 if cue else 22)
        number = write(str(last), 20 if cue else 32)
        box = _cell(name, CREAM, min_w=0.46 if cue else 0.7, min_h=0.4 if cue else 0.52)
        number.next_to(box, DOWN, buff=0.04)
        group = VGroup(box, number)
        group.vf_number = number
        return group

    cells = [pair(month, last) for month, last in enumerate(lengths, start=1)]
    if cue:
        groups = [
            _readout("7×31", write, 26, min_w=0.7),
            _readout("4×30", write, 26, min_w=0.7),
            _readout(f"{_month_title(year, 2, lang)} {lengths[1]}", write, 26, GOLD, min_w=0.8),
        ]
        row = VGroup(heading, *groups).arrange(RIGHT, buff=0.1)
        board = _finish_cue(row, groups)
        board.vf_year = year
        board.vf_lengths = lengths
        return board
    per = 4 if _portrait() else 6
    rows = []
    for start in range(0, 12, per):
        rows.append(VGroup(*cells[start:start + per]).arrange(RIGHT, buff=0.08))
    grid = VGroup(*rows).arrange(DOWN, buff=0.1)
    heading.next_to(grid, UP, buff=0.18)
    group = VGroup(heading, grid)
    board = _fresh(group)
    board.vf_year = year
    board.vf_lengths = lengths
    feb = cells[1]
    ring = _outline(feb.vf_number, 4, buff=0.04)
    group.add(ring)
    # Names stay on line 1. Every length appears on line 2. February is ringed last.
    board.vf_later = [cell.vf_number for cell in cells]
    board.vf_last = [ring]
    return board


def _length_total_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """365 or 366 from the month lengths. February's 28 or 29 is the evidence."""
    from manim import VGroup

    year = int(labels.get("year") or 2027)
    lang = str(labels.get("lang") or "en")
    feb = calendar.monthrange(year, 2)[1]
    total = 366 if feb == 29 else 365
    kind = labels.get("leap") if feb == 29 else labels.get("common")
    heading = write(f"{year} {kind}", 30 if cue else 34)
    thirtyone = _readout("7 × 31", write, 24 if cue else 36, min_w=0.8)
    thirty = _readout("4 × 30", write, 24 if cue else 36, min_w=0.8)
    feb_name = calendar.month_abbr[2] if lang == "en" else "2月"
    february = _readout(
        f"{feb_name} {feb}" if cue else f"{_month_title(year, 2, lang)} {feb}",
        write, 32 if cue else 36, GOLD, min_w=0.55 if cue else 0.9,
    )
    whole = _readout(str(total), write, 32 if cue else 44, GOLD, min_w=0.5 if cue else 0.8)
    if cue:
        row = VGroup(heading, february, whole).arrange(RIGHT, buff=0.08)
        board = _finish_cue(row, [february, whole])
        board.vf_year = year
        board.vf_total = total
        board.vf_feb = feb
        return board
    groups = VGroup(thirtyone, thirty).arrange(RIGHT, buff=0.24)
    stack = VGroup(heading, groups, february, whole).arrange(DOWN, buff=0.16)
    board = _fresh(stack)
    board.vf_later = [february]
    board.vf_last = [whole]
    board.vf_year = year
    board.vf_total = total
    board.vf_feb = feb
    return board


def _month_length_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    part = str(labels.get("part") or "grid")
    if part == "list":
        return _length_list_board(labels, write, cue)
    if part == "total":
        return _length_total_board(labels, write, cue)
    return _length_grid_board(labels, write, cue)


def _halves_cue(picture: Any, write: Any, lang: str) -> Any:
    from scene_registry import day_part_words

    return _halves_board(day_part_words(lang), write, cue=True)


def _period_cue(picture: Any, write: Any, lang: str) -> Any:
    from scene_registry import day_part_words

    words = day_part_words(lang)
    return _period_board({
        "hour": int(picture[2]),
        "minute": int(picture[3]),
        "period": picture[4],
        "face": picture[5],
        "lang": lang,
        **words,
    }, write, cue=True)


def _boundary_cue(picture: Any, write: Any, lang: str) -> Any:
    from scene_registry import day_part_words

    words = day_part_words(lang)
    return _boundary_board({"part": picture[2], "lang": lang, **words}, write, cue=True)


def _blank_cell_cue(labels: dict[str, Any], write: Any) -> Any:
    """A takeaway picture of one empty cell. It is not a day count."""
    from manim import VGroup

    cell = _blank_cell(0.78, 0.62)
    cell.vf_blank = True
    ring = _outline(cell, 4, buff=0.04)
    note = _readout(str(labels.get("not_date") or "Not a date"), write, 32, min_w=1.2)
    note.next_to(ring, RIGHT, buff=0.16)
    note.vf_blank_note = True
    group = VGroup(cell, ring, note)
    board = _finish_cue(group, [note])
    board.vf_blank_note = note
    board.vf_reading = str(labels.get("not_date") or "Not a date")
    return board


def _length_cue(picture: Any, write: Any, lang: str) -> Any:
    from scene_registry import day_part_words

    words = day_part_words(lang)
    part = picture[2]
    labels = {"part": part, "lang": lang, **words}
    flat = list(picture[3:])
    if flat and flat[-1] == "blank":
        flat = flat[:-1]
        labels["blanks"] = True
        if part == "grid":
            pairs = []
            for index in range(0, len(flat), 2):
                pairs.append([int(flat[index]), int(flat[index + 1])])
            labels["months"] = pairs
            return _blank_cell_cue(labels, write)
    mark_flat: list[Any] = []
    answer = ""
    if "marks" in flat:
        cut = flat.index("marks")
        mark_rest = flat[cut + 1:]
        flat = flat[:cut]
        answer = str(mark_rest[-1]) if mark_rest else ""
        mark_flat = list(mark_rest[:-1])
    if part == "grid":
        pairs = []
        for index in range(0, len(flat), 2):
            pairs.append([int(flat[index]), int(flat[index + 1])])
        labels["months"] = pairs
        if mark_flat:
            marks = []
            for index in range(0, len(mark_flat), 3):
                marks.append([int(mark_flat[index]), int(mark_flat[index + 1]), int(mark_flat[index + 2])])
            labels["marks"] = marks
            labels["answer"] = answer
    else:
        labels["year"] = int(picture[3])
    return _month_length_board(labels, write, cue=True)


def day_board(labels: dict[str, Any], write: Any) -> Any:
    _bind_directions()
    from manim import VGroup

    mode = str(labels.get("mode") or "clock")
    lang = str(labels.get("lang") or "en")
    if mode == "halves":
        return _halves_board(labels, write)
    if mode == "period":
        return _period_board(labels, write)
    if mode == "boundary":
        return _boundary_board(labels, write)
    if mode == "length":
        return _month_length_board(labels, write)
    if mode == "digital":
        return _digital_board(labels, write)
    if mode == "order":
        return _order_board(labels, write)
    if mode == "records":
        return _records_board(labels, write)
    if mode == "forward":
        if str(labels.get("ask") or "") == "start":
            from seconds_draw import forward_start_board

            return forward_start_board(labels, write)
        if labels.get("meridiem"):
            from seconds_draw import forward_meridiem_board

            return forward_meridiem_board(labels, write)
        return _forward_board(labels, write)
    if mode == "hours":
        from seconds_draw import hours_board

        return hours_board(labels, write)
    if mode == "seconds":
        from seconds_draw import seconds_board

        return seconds_board(labels, write)
    if mode == "timing":
        from seconds_draw import timing_board

        return timing_board(labels, write)
    if mode == "clock24":
        from clock24_draw import clock24_board

        return clock24_board(labels, write)
    if mode == "clock":
        clock = _clock(
            int(labels["hour"]),
            int(labels["minute"]),
            write,
            every=bool(labels.get("ticks")),
            fives=bool(labels.get("fives")),
        )
        board = _fresh(clock)
        if labels.get("fives"):
            if clock.vf_span is not None:
                board.vf_later.append(clock.vf_span)
            if clock.vf_sixty is not None:
                board.vf_last = [clock.vf_sixty]
        else:
            hand = clock.vf_hour if str(labels.get("hand") or "hour") == "hour" else clock.vf_minute
            board.vf_strokes.append(hand)
            board.vf_marked = hand
        board.vf_hour = clock.vf_hour
        board.vf_minute = clock.vf_minute
        board.vf_face = clock.vf_face
        return board
    if mode == "hops":
        minute = int(labels.get("minute") or 0)
        hours = _hour_list(int(labels["start"]), int(labels["steps"]))
        pieces = []
        later = []
        for index, hour in enumerate(hours):
            cell = _cell(write(_hop_text(hour, minute), 30), GOLD if index == len(hours) - 1 else CREAM)
            if index == 0:
                pieces.append(cell)
            else:
                arrow = _pointer()
                pieces.extend([arrow, cell])
                later.extend([arrow, cell])
        group = VGroup(*pieces).arrange(RIGHT, buff=0.14)
        board = _fresh(group)
        board.vf_later.extend(later)
        return board
    if mode == "week":
        names = list(labels.get("days") or WEEKDAYS[lang])
        cells = [_cell(write(name, 26), CREAM, min_w=0.78, min_h=0.7) for name in names]
        group = VGroup(*cells).arrange(RIGHT, buff=0.1)
        board = _fresh(group)
        board.vf_strokes.extend([cells[0].vf_box, cells[-1].vf_box])
        board.vf_marked = cells[-1]
        return board
    if mode == "months":
        cells = [_cell(write(str(number), 26), CREAM, min_w=0.62, min_h=0.58) for number in range(1, 13)]
        top = VGroup(*cells[:6]).arrange(RIGHT, buff=0.1)
        bottom = VGroup(*cells[6:]).arrange(RIGHT, buff=0.1)
        grid = VGroup(top, bottom).arrange(DOWN, buff=0.14)
        badge = _cell(write("12", 34), GOLD, min_w=0.8, min_h=0.7)
        badge.next_to(grid, DOWN, buff=0.24)
        group = VGroup(grid, badge)
        board = _fresh(group)
        board.vf_later.append(badge)
        return board
    year = int(labels.get("year") or 2026)
    month = int(labels.get("month") or 11)
    day = int(labels.get("day") or 18)
    names = list(labels.get("days") or WEEKDAYS[lang])
    probe = write("30", 22)
    cell_w = max(0.5, float(probe.width) + 0.22)
    cell_h = max(0.44, float(probe.height) + 0.16)
    heads = []
    for name in names:
        label = write(name, 20)
        if float(label.width) > cell_w - 0.08:
            label.scale((cell_w - 0.08) / float(label.width))
        box = _blank_cell(cell_w, cell_h)
        label.move_to(box)
        heads.append(VGroup(box, label))
    header = VGroup(*heads).arrange(RIGHT, buff=0.06)
    weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(year, month)
    rows = []
    marked = None
    for week in weeks:
        row_cells = []
        for number in week:
            if number == 0:
                row_cells.append(_blank_cell(cell_w, cell_h))
                continue
            label = write(str(number), 22)
            box = _blank_cell(cell_w, cell_h)
            label.move_to(box)
            cell = VGroup(box, label)
            row_cells.append(cell)
            if number == day:
                marked = box
        rows.append(VGroup(*row_cells).arrange(RIGHT, buff=0.06))
    grid = VGroup(*rows).arrange(DOWN, buff=0.06)
    heading = write(str(labels.get("month_name") or ""), 28)
    body = VGroup(header, grid).arrange(DOWN, buff=0.12)
    # arrange centres a short last week. Put every column back under its heading.
    for row in rows:
        row.shift(RIGHT * (header.get_left()[0] - row.get_left()[0]))
    if str(labels.get("month_name") or "").strip():
        group = VGroup(heading, body).arrange(DOWN, buff=0.16)
    else:
        group = body
    board = _fresh(group)
    if marked is not None:
        board.vf_strokes.append(marked)
        board.vf_marked = marked
    board.vf_day = day
    board.vf_column = calendar.weekday(year, month, day)
    return board


NOTE_ALT = "#D9E4F2"


def _note_token(value: int, write: Any, word: str, fill: str = CREAM) -> Any:
    """A plain value card. No portrait, pattern, or banknote frame."""
    from manim import RoundedRectangle, VGroup

    amount = write(f"${int(value)}", 44)
    kind = write(word, 40)
    stack = VGroup(amount, kind).arrange(DOWN, buff=0.08)
    box = RoundedRectangle(
        width=max(1.7, float(stack.width) + 0.42),
        height=max(1.85, float(stack.height) + 0.42),
        corner_radius=0.1,
        color=NAVY,
        stroke_width=5,
        fill_color=fill,
        fill_opacity=1,
    )
    _round_outline(box)
    stack.move_to(box)
    token = VGroup(box, stack)
    token.vf_value = int(value)
    token.vf_box = box
    return token


def _note_rows(tokens: Any) -> Any:
    from manim import VGroup

    portrait = _portrait()
    count = len(tokens)
    if portrait:
        per = 2 if count > 3 else count
    else:
        per = 3 if count > 3 else count
    rows = []
    start = 0
    while start < count:
        rows.append(VGroup(*tokens[start:start + per]).arrange(RIGHT, buff=0.28))
        start += per
    return VGroup(*rows).arrange(DOWN, buff=0.28)


def _label_floor() -> float:
    """48px at 1080p, 56px on a 1920-tall frame, in Manim units."""
    from manim import config

    pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
    ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
    portrait = ph > pw
    ref = 1920.0 if portrait else 1080.0
    base = 56.0 if portrait else 48.0
    unit = ph / float(config.frame_height or 8.0)
    return (base * (ph / ref)) / unit


def _at_least(mob: Any, floor: float | None = None) -> Any:
    need = _label_floor() if floor is None else floor
    height = float(mob.height)
    if height > 0 and height < need:
        mob.scale(need / height)
    return mob


def _money_rows(tokens: Any, per: int) -> Any:
    from manim import VGroup

    per = max(1, per)
    rows = []
    start = 0
    while start < len(tokens):
        rows.append(VGroup(*tokens[start:start + per]).arrange(RIGHT, buff=0.16))
        start += per
    return VGroup(*rows).arrange(DOWN, buff=0.16)


def _money_note(value: int, write: Any, word: str) -> Any:
    """A short value card. The amount is the label, so a crowded tray stays readable.

    The kind word is kept for the call, and is not drawn under the amount.
    A second line is what pushed these cards under the label floor.
    """
    from manim import RoundedRectangle, VGroup

    del word
    amount = _at_least(write(f"${int(value)}", 40))
    box = RoundedRectangle(
        width=float(amount.width) + 0.36,
        height=float(amount.height) + 0.28,
        corner_radius=0.1,
        color=NAVY,
        stroke_width=5,
        fill_color=CREAM,
        fill_opacity=1,
    )
    _round_outline(box)
    amount.move_to(box)
    token = VGroup(box, amount)
    token.vf_value = int(value)
    token.vf_box = box
    return token


def _coin_token_radius(write: Any) -> float:
    """One circle for every labelled coin. The widest face sets the radius.

    Growing each circle to its own label made 50¢ larger than $2 and $1.
    ``coin_row`` already keeps one coin size; these tokens do the same.
    """
    from manim import config

    key = (
        int(getattr(config, "pixel_width", 0) or 0),
        int(getattr(config, "pixel_height", 0) or 0),
    )
    cached = _COIN_RADIUS_CACHE
    if key in cached:
        return cached[key]
    widest = 0.0
    tallest = 0.0
    for cents in COIN_VALUES:
        face = _at_least(write(coin_face(int(cents)), 36))
        widest = max(widest, float(face.width))
        tallest = max(tallest, float(face.height))
    radius = max(widest / 2 + 0.18, tallest / 2 + 0.16, 0.42)
    cached[key] = radius
    return radius


def _money_coin(cents: int, write: Any) -> Any:
    from manim import Circle, VGroup

    face = _at_least(write(coin_face(cents), 36))
    radius = _coin_token_radius(write)
    room = radius * 2 - 0.28
    if room > 0 and float(face.width) > room:
        face.scale(room / float(face.width))
    token = Circle(
        radius=radius,
        color=NAVY,
        stroke_width=5,
        fill_color=GOLD if cents >= 100 else CREAM,
        fill_opacity=1,
    )
    _round_outline(token)
    face.move_to(token)
    group = VGroup(token, face)
    group.vf_coin = token
    group.vf_cents = int(cents)
    return group


def _money_piece(kind: str, cents: int, write: Any, word: str) -> Any:
    if kind == "note":
        return _money_note(int(cents) // 100, write, word)
    return _money_coin(int(cents), write)


def _chip(text: str, write: Any, fill: str = GOLD) -> Any:
    label = _at_least(write(str(text), 40))
    chip = _cell(label, fill, min_w=max(0.9, float(label.width) + 0.28), min_h=float(label.height) + 0.22)
    chip.vf_reading = str(text)
    return chip


def _sum_chip(text: str, write: Any) -> Any:
    """One amount stays one string. A wide sum breaks at plus signs, never inside a price."""
    from manim import VGroup

    line = str(text)
    chip = _chip(line, write, GOLD)
    cap = 3.05 if _portrait() else 11.0
    if float(chip.width) <= cap or " = " not in line:
        return chip
    left, right = line.split(" = ", 1)
    parts = [part.strip() for part in left.split(" + ") if part.strip()]
    rows = []
    if _portrait() and len(parts) > 2:
        for index in range(0, len(parts), 2):
            chunk = " + ".join(parts[index:index + 2])
            if index:
                chunk = "+ " + chunk
            rows.append(_chip(chunk, write, GOLD))
    else:
        rows.append(_chip(left, write, GOLD))
    rows.append(_chip("= " + right, write, GOLD))
    block = VGroup(*rows).arrange(DOWN, buff=0.08)
    block.vf_reading = line
    return block


def _tray_shell(tokens: Any, title: str, write: Any) -> Any:
    from manim import VGroup

    per = 2 if _portrait() else min(5, max(1, len(tokens)))
    if not _portrait() and len(tokens) == 4:
        per = 4
    row = _money_rows(tokens, per) if tokens else VGroup()
    box = _outline(row, 4, 0.14) if tokens else _outline(write(" ", 40), 4, 0.2)
    box.set_fill(opacity=0)
    name = _at_least(write(title, 40))
    if tokens:
        amount = tokens[0][1] if len(tokens[0]) > 1 else tokens[0]
        if float(amount.height) > float(name.height) > 0:
            name.scale(float(amount.height) / float(name.height))
    name.next_to(box, UP, buff=0.1)
    group = VGroup(name, box, row)
    group.vf_tokens = tokens
    group.vf_box = box
    return group


def _count_tray(labels: dict[str, Any], write: Any) -> Any:
    """Notes, then coins, then one price string. A ring points along the row."""
    from manim import VGroup

    word = str(labels.get("note") or "Note")
    pieces = [tuple(piece) for piece in (labels.get("pieces") or [])]
    notes = [_money_piece(kind, cents, write, word) for kind, cents in pieces if kind == "note"]
    coins = [_money_piece(kind, cents, write, word) for kind, cents in pieces if kind == "coin"]
    note_per = 3 if not _portrait() else (3 if len(notes) <= 3 else 2)
    coin_per = len(coins) if not _portrait() else (3 if len(coins) > 3 else max(1, len(coins)))
    note_row = _money_rows(notes, note_per) if notes else VGroup()
    coin_row = _money_rows(coins, coin_per) if coins else VGroup()
    body_bits = [row for row in (note_row, coin_row) if len(row)]
    body = VGroup(*body_bits).arrange(DOWN, buff=0.22) if body_bits else VGroup()
    total = _chip(str(labels.get("total") or ""), write, GOLD)
    total.next_to(body, DOWN, buff=0.18)
    ring = _ring(notes[0] if notes else coins[0])
    group = VGroup(body, total, ring)
    board = _fresh(group)
    board.vf_later = list(coins)
    board.vf_last = [total]
    board.vf_visit = list(notes)
    board.vf_visit_next = list(coins)
    board.vf_visit_last = [total]
    board.vf_ring = ring
    board.vf_tokens = notes + coins
    board.vf_total = total
    return board


def _span_box(tokens: Any, pad: float, color: str, stroke: float) -> Any:
    """A rounded outline around tokens that already belong to another group.

    A new VGroup would pull those tokens out of the row they sit in.
    """
    from manim import RoundedRectangle

    left = min(float(token.get_left()[0]) for token in tokens)
    right = max(float(token.get_right()[0]) for token in tokens)
    bottom = min(float(token.get_bottom()[1]) for token in tokens)
    top = max(float(token.get_top()[1]) for token in tokens)
    width = max(0.2, right - left + pad)
    height = max(0.2, top - bottom + pad)
    radius = min(0.14, width / 2 - 0.02, height / 2 - 0.02)
    rect = RoundedRectangle(
        width=width,
        height=height,
        corner_radius=max(0.04, radius),
        color=color,
        stroke_width=stroke,
    )
    rect.set_fill(opacity=0)
    rect.move_to([(left + right) / 2.0, (bottom + top) / 2.0, 0])
    return rect


def _pair_outline(first: Any, second: Any) -> Any:
    """One ring around the two coins that make a dollar. It stays off the next coin."""
    rect = _span_box((first, second), 0.1, GREEN, 6)
    rect.vf_stroke_only = True
    return rect


def _cent_count(labels: dict[str, Any], write: Any) -> Any:
    """50 cents, then 100 cents as one dollar, then the remaining coins. No total."""
    from manim import VGroup

    coins = [int(value) for value in (labels.get("coins") or [])]
    tokens = [_money_coin(value, write) for value in coins]
    per = len(tokens) if not _portrait() else (3 if len(tokens) > 3 else len(tokens))
    row = _money_rows(tokens, per)
    first = _chip(str(labels.get("first") or ""), write, CREAM)
    hundred = _chip(str(labels.get("hundred") or ""), write, GOLD)
    bits = [hundred]
    dollar = None
    if labels.get("dollar_one"):
        dollar = _chip(str(labels.get("dollar_one")), write, GOLD)
        bits.append(dollar)
    # Portrait is narrow. A row of cent chips would shrink every label.
    pair = VGroup(*bits).arrange(DOWN if _portrait() else RIGHT, buff=0.1)
    rest = [_chip(str(text), write, CREAM) for text in (labels.get("rest") or [])]
    rest_row = VGroup(*rest).arrange(DOWN if _portrait() else RIGHT, buff=0.08) if rest else VGroup()
    story = VGroup(first, pair, rest_row).arrange(DOWN, buff=0.12)
    story.next_to(row, DOWN, buff=0.2)
    ring = _ring(tokens[0])
    # The point is the two 50¢ coins. A circle that walks on to 10¢ crosses
    # the coin beside it, so the settled ring holds the pair and then stays.
    settled = None
    extra = []
    if len(tokens) >= 2 and int(getattr(tokens[0], "vf_cents", 0)) + int(getattr(tokens[1], "vf_cents", 0)) == 100:
        settled = _pair_outline(tokens[0], tokens[1])
        extra.append(settled)
    group = VGroup(row, story, ring, *extra)
    board = _fresh(group)
    later = [tokens[1], pair]
    last = list(tokens[2:]) + list(rest)
    board.vf_later = later
    board.vf_last = last
    board.vf_visit = [tokens[0]]
    board.vf_visit_next = []
    board.vf_visit_last = []
    board.vf_ring = ring
    board.vf_ring_settle = settled
    board.vf_tokens = tokens
    board.vf_dollar = dollar
    return board


def _record_boxes(labels: dict[str, Any], write: Any) -> Any:
    """One note, then a dollars box, then a cents box."""
    from manim import RoundedRectangle, VGroup

    word = str(labels.get("note") or "Note")
    note = _money_note(int(labels.get("value") or 0), write, word)

    def box(caption: str, number: int) -> Any:
        name = _at_least(write(caption, 36))
        amount = _at_least(write(str(int(number)), 40))
        stack = VGroup(name, amount).arrange(DOWN, buff=0.08)
        card = RoundedRectangle(
            width=max(1.7, float(stack.width) + 0.4),
            height=float(stack.height) + 0.36,
            corner_radius=0.1,
            color=NAVY,
            stroke_width=5,
            fill_color=CREAM,
            fill_opacity=1,
        )
        _round_outline(card)
        stack.move_to(card)
        group = VGroup(card, stack)
        group.vf_box = card
        return group

    dollars = box(str(labels.get("dollars_box") or "Dollars"), int(labels.get("dollars") or 0))
    cents = box(str(labels.get("cents_box") or "Cents"), int(labels.get("cents") or 0))
    pair = VGroup(dollars, cents).arrange(RIGHT, buff=0.28)
    if _portrait():
        group = VGroup(note, pair).arrange(DOWN, buff=0.28)
    else:
        group = VGroup(note, pair).arrange(RIGHT, buff=0.4)
    board = _fresh(group)
    board.vf_later = [dollars]
    board.vf_last = [cents]
    board.vf_tokens = [note]
    return board


def _spacer_like(token: Any) -> Any:
    """An invisible card that keeps a gap the same size as the note that fills it."""
    from manim import Rectangle

    box = Rectangle(
        width=max(0.4, float(token.width)),
        height=max(0.4, float(token.height)),
        stroke_width=0,
        fill_opacity=0,
    )
    box.set_opacity(0)
    return box


def _mark_gap_notes(tokens: Any) -> Any:
    """Gold cards with a dashed edge. The dash stays on the note, inside the tray.

    A second box around the pair met the solid tray outline and the note beside it.
    """
    from manim import DashedVMobject

    marks = []
    for token in tokens:
        box = token.vf_box
        box.set_fill(GOLD, opacity=1)
        # Width 0 stays invisible when a later fade sets the stroke opacity back on.
        box.set_stroke(width=0, opacity=0)
        guide = box.copy()
        guide.set_fill(opacity=0)
        guide.set_stroke(GREEN, width=5, opacity=1)
        # Inside the card, so the dash does not meet the solid tray outline.
        guide.scale(0.9)
        dashed = DashedVMobject(guide, num_dashes=10, dashed_ratio=0.55)
        dashed.set_color(GREEN)
        dashed.set_fill(opacity=0)
        dashed.move_to(box)
        dashed.vf_stroke_only = True
        marks.append(dashed)
    return marks


def _exchange_board(labels: dict[str, Any], write: Any) -> Any:
    """Two trays of note tokens. A gap fills in on the last line."""
    from manim import VGroup

    word = str(labels.get("note") or "Note")
    give = [_money_note(int(value), write, word) for value in (labels.get("give") or [])]
    give_tray = _tray_shell(give, str(labels.get("give_name") or "Give"), write)
    gap_values = list(labels.get("gap") or [])
    slots = []
    gap = []
    if gap_values:
        fixed = [_money_note(int(value), write, word) for value in (labels.get("fixed") or [])]
        gap = [_money_note(int(value), write, word) for value in gap_values]
        spacers = [_spacer_like(token) for token in gap]
        for token, spacer in zip(gap, spacers):
            slot = _pip(GOLD, max(0.18, min(float(token.width), float(token.height)) * 0.22))
            slots.append((slot, spacer))
        receive_tokens = fixed + spacers
    else:
        receive_tokens = [_money_note(int(value), write, word) for value in (labels.get("receive") or [])]
    receive_tray = _tray_shell(receive_tokens, str(labels.get("receive_name") or "Receive"), write)
    for slot, spacer in slots:
        slot.move_to(spacer)
    for token, (_slot, spacer) in zip(gap, slots):
        token.move_to(spacer)
    arrow = _pointer()
    if _portrait():
        arrow.rotate(-math.pi / 2)
        body = VGroup(give_tray, arrow, receive_tray).arrange(DOWN, buff=0.16)
    else:
        body = VGroup(give_tray, arrow, receive_tray).arrange(RIGHT, buff=0.2)
    # Arranging the trays moves the spacers. Seat the slots and the gap notes again.
    for slot, spacer in slots:
        slot.move_to(spacer)
    for token, (_slot, spacer) in zip(gap, slots):
        token.move_to(spacer)
    tail_bits = []
    count = None
    if gap_values:
        count = _chip(str(labels.get("count") or ""), write, GOLD)
        count.next_to(receive_tray, DOWN, buff=0.12)
        tail_bits.append(count)
        summed = _sum_chip(str(labels.get("sum_line") or ""), write)
        summed.next_to(count, DOWN, buff=0.1)
        tail_bits.append(summed)
    else:
        same = _chip(str(labels.get("same") or "Same value"), write, GOLD)
        same.next_to(body, DOWN, buff=0.16)
        tail_bits.append(same)
    if labels.get("not_pay"):
        aside = _chip(str(labels.get("not_pay")), write, CREAM)
        aside.next_to(tail_bits[-1], DOWN, buff=0.1)
        tail_bits.append(aside)
    gap_marks = _mark_gap_notes(gap) if gap else []
    # Dashes are separate so a fade can keep them as strokes. They sit on the
    # notes, inside the solid tray outline.
    group = VGroup(body, *tail_bits, *[slot for slot, _spacer in slots], *gap, *gap_marks)
    board = _fresh(group)
    if gap_values:
        # Fade the label, the stroke, and the notes already in the tray.
        # The whole tray must not fade as one group: that would also show
        # the gap notes, and set_opacity would fill the outline.
        board.vf_later = [arrow, receive_tray[0], receive_tray.vf_box] + list(fixed) + [slot for slot, _spacer in slots]
        board.vf_last = list(gap) + list(gap_marks) + tail_bits
    else:
        board.vf_later = [arrow]
        board.vf_last = [receive_tray[0], receive_tray.vf_box] + list(receive_tray.vf_tokens) + tail_bits
    board.vf_tokens = give + receive_tokens + gap
    board.vf_gap = gap
    board.vf_count = count
    board.vf_gap_marks = gap_marks
    return board


def _exact_pay(labels: dict[str, Any], write: Any) -> Any:
    """The price is one string. The tray under it is one way, not the only way."""
    from manim import VGroup

    word = str(labels.get("note") or "Note")
    name = _at_least(write(str(labels.get("item_name") or ""), 40))
    price = _chip(str(labels.get("price") or ""), write, GOLD)
    head = VGroup(name, price).arrange(DOWN, buff=0.12)
    pieces = [
        _money_piece(kind, cents, write, word)
        for kind, cents in (tuple(piece) for piece in (labels.get("pieces") or []))
    ]
    per = len(pieces) if not _portrait() else (2 if len(pieces) > 3 else max(1, len(pieces)))
    row = _money_rows(pieces, per) if pieces else VGroup()
    way = _chip(str(labels.get("one_way") or "One way"), write, CREAM)
    if len(row):
        row.next_to(head, DOWN, buff=0.22)
        way.next_to(row, DOWN, buff=0.16)
        group = VGroup(head, row, way)
    else:
        way.next_to(head, DOWN, buff=0.18)
        group = VGroup(head, way)
    board = _fresh(group)
    board.vf_later = list(pieces)
    board.vf_last = [way]
    board.vf_tokens = pieces
    board.vf_price = price
    return board


def note_board(labels: dict[str, Any], write: Any) -> Any:
    """Note-value tokens or one price tag. Coins and change pictures do not call this."""
    _bind_directions()
    from manim import VGroup

    part = str(labels.get("part") or "row")
    word = str(labels.get("note") or "Note")
    if part == "tray":
        return _count_tray(labels, write)
    if part == "cents":
        return _cent_count(labels, write)
    if part == "record":
        return _record_boxes(labels, write)
    if part == "exchange":
        return _exchange_board(labels, write)
    if part == "pay":
        return _exact_pay(labels, write)
    if part == "tag":
        return _price_tag(labels, write)
    if part == "same":
        value = int(labels.get("value") or 10)
        first = _note_token(value, write, word, CREAM)
        second = _note_token(value, write, word, NOTE_ALT)
        pieces = [first, second]
        later = [second]
        last = []
        if labels.get("coin"):
            coin = _coin(value * 100, write)
            pieces.append(coin)
            last.append(coin)
        row = VGroup(*pieces).arrange(RIGHT, buff=0.32)
        same = _readout(str(labels.get("same") or "Same value"), write, 40, GOLD, min_w=1.2)
        same.next_to(row, RIGHT, buff=0.24)
        same.set_y(float(row.get_center()[1]))
        disclaimer = _readout(str(labels.get("not_real") or "Not a real note"), write, 40, min_w=1.4)
        adult = None
        tail_bits = [disclaimer]
        if labels.get("coin"):
            adult = _readout(str(labels.get("adult") or "Ask an adult"), write, 40, min_w=1.2)
            tail_bits.append(adult)
        tail = VGroup(*tail_bits).arrange(RIGHT, buff=0.16)
        tail.next_to(VGroup(row, same), DOWN, buff=0.22)
        group = VGroup(row, same, tail)
        board = _fresh(group)
        board.vf_later = later
        board.vf_last = last + [same, tail]
        board.vf_tokens = pieces
        board.vf_same = same
        return board
    values = [int(value) for value in (labels.get("values") or [])]
    tokens = [_note_token(value, write, word) for value in values]
    split = (len(tokens) + 1) // 2
    top = tokens[:split]
    bottom = tokens[split:]
    group_tokens = _note_rows(tokens)
    caption = _readout(str(labels.get("not_real") or "Not a real note"), write, 40, min_w=1.4)
    caption.next_to(group_tokens, DOWN, buff=0.24)
    group = VGroup(group_tokens, caption)
    board = _fresh(group)
    board.vf_later = bottom
    board.vf_last = [caption]
    board.vf_tokens = tokens
    board.vf_top = top
    return board


def _fit_under(text: Any, write: Any, size: int, target: Any, fill: str = GOLD, limit: float = 4.6) -> Any:
    """Put the words under these digits. A long line wraps, still centred there."""
    from manim import VGroup

    words = [piece for piece in str(text).split() if piece]
    limit = max(float(limit), float(target.width) + 0.2)

    def line(body: Any) -> Any:
        return _readout(body, write, size, fill, min_w=0.6)

    if not words:
        chip = line(" ")
        chip.next_to(target, DOWN, buff=0.12)
        return chip
    rows = []
    current: list[str] = []
    for word in words:
        trial = " ".join(current + [word])
        if current and float(line(trial).width) > limit:
            rows.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        rows.append(" ".join(current))
    chip = line(rows[0]) if len(rows) == 1 else VGroup(*[line(row) for row in rows]).arrange(DOWN, buff=0.04)
    chip.next_to(target, DOWN, buff=0.12)
    chip.set_x(float(target.get_center()[0]))
    chip.vf_reading = str(text)
    return chip


def _price_tag(labels: dict[str, Any], write: Any) -> Any:
    """The price, then the dollar words, then the cents words beside those digits."""
    from manim import VGroup

    name = write(str(labels.get("item_name") or ""), 44)
    dollars_n = int(labels.get("dollars") or 0)
    cents_n = int(labels.get("cents") or 0)
    # One string keeps the point on the digit baseline. Three arranged
    # pieces centred the period between the dollar digits and the cents.
    price = write(f"${dollars_n}.{cents_n:02d}", 52)
    dollars = write(f"${dollars_n}", 52)
    cents = write(f"{cents_n:02d}", 52)
    dollars.set_opacity(0)
    cents.set_opacity(0)
    dollars.align_to(price, LEFT)
    dollars.set_y(float(price.get_center()[1]))
    cents.align_to(price, RIGHT)
    cents.set_y(float(price.get_center()[1]))
    name.next_to(price, UP, buff=0.16)
    whole = bool(labels.get("whole"))
    if whole:
        dollar_words = _fit_under(str(labels.get("dollar_words") or ""), write, 40, price, GOLD, 5.2)
        ring = _outline(dollar_words, 5)
        group = VGroup(name, price, dollar_words, ring)
        board = _fresh(group)
        board.vf_later = [dollar_words]
        board.vf_last = [ring]
    else:
        dollar_words = _fit_under(str(labels.get("dollar_words") or ""), write, 40, dollars, GOLD, 4.8)
        cent_words = _fit_under(str(labels.get("cent_words") or ""), write, 40, cents, GOLD, 3.2)
        if _overlaps(dollar_words, cent_words):
            cent_words.next_to(dollar_words, DOWN, buff=0.08)
            cent_words.set_x(float(cents.get_center()[0]))
        group = VGroup(name, price, dollar_words, cent_words)
        board = _fresh(group)
        board.vf_later = [dollar_words]
        board.vf_last = [cent_words]
        board.vf_cent_words = cent_words
    board.vf_price = price
    board.vf_dollars = dollars
    board.vf_cents = cents
    board.vf_dollar_words = dollar_words
    board.vf_item = name
    return board


def _cue_line(tokens: Any, buff: float = 0.1) -> Any:
    from manim import VGroup

    if not tokens:
        return VGroup()
    return VGroup(*tokens).arrange(RIGHT, buff=buff)


def _cue_note(value: int, write: Any) -> Any:
    return _money_note(int(value), write, "")


def _cue_arrow(height: float) -> Any:
    arrow = _pointer()
    if float(arrow.height) > 0 and height > 0:
        arrow.scale(min(2.2, height * 0.42 / float(arrow.height)))
    return arrow


def _cue_tray(pieces: Any, write: Any, words: dict[str, Any]) -> Any:
    """The notes and the coins, not a price chip standing in for the tray."""
    from manim import VGroup

    del words
    notes = [_cue_note(int(cents) // 100, write) for kind, cents in pieces if kind == "note"]
    coins = [_money_coin(int(cents), write) for kind, cents in pieces if kind == "coin"]
    if _portrait():
        return _cue_line(notes + coins, 0.08)
    note_row = _cue_line(notes, 0.1)
    coin_row = _cue_line(coins, 0.1)
    bits = [row for row in (note_row, coin_row) if len(row)]
    return VGroup(*bits).arrange(DOWN, buff=0.1)


def _cue_cents(coins: Any, write: Any) -> Any:
    """Every cent coin, with one ring around the two that make 100 cents."""
    from manim import VGroup

    tokens = [_money_coin(int(value), write) for value in coins]
    row = _cue_line(tokens, 0.14)
    bits = [row]
    if len(tokens) >= 2 and int(tokens[0].vf_cents) + int(tokens[1].vf_cents) == 100:
        bits.append(_pair_outline(tokens[0], tokens[1]))
    return VGroup(*bits)


def _cue_exchange(give: Any, receive: Any, gap: Any, write: Any, words: dict[str, Any]) -> Any:
    """Both sides of an exchange. A count chip is not the picture."""
    from manim import VGroup

    del words
    gave = _cue_line([_cue_note(int(value), write) for value in give], 0.08)
    if gap is not None:
        fixed = _cue_line([_cue_note(int(value), write) for value in receive], 0.08)
        gap_notes = [_cue_note(int(value), write) for value in gap]
        gap_row = _cue_line(gap_notes, 0.1)
        marks = _mark_gap_notes(gap_notes)
        marked = VGroup(gap_row, *marks)
        got = VGroup(fixed, marked).arrange(RIGHT, buff=0.16) if len(fixed) else marked
        count = len(give) + len(receive) + len(gap)
    else:
        got = _cue_line([_cue_note(int(value), write) for value in receive], 0.08)
        count = len(give) + len(receive)
    height = max(float(gave.height), float(got.height), 0.2)
    arrow = _cue_arrow(height)
    # A tall frame's cue band is a short strip, so the exchange stays one row.
    # A wide frame stacks only when one row would shrink the notes away.
    if (not _portrait()) and count >= 6:
        arrow.rotate(-math.pi / 2)
        return VGroup(gave, arrow, got).arrange(DOWN, buff=0.08)
    return VGroup(gave, arrow, got).arrange(RIGHT, buff=0.1)


def _cue_pay(picture: Any, write: Any, words: dict[str, Any], item: str) -> Any:
    """The price as one string, beside one way to make it."""
    from manim import VGroup

    name = _at_least(write(str(words.get(item) or item), 36))
    price = _chip(f"${int(picture[2])}.{int(picture[3]):02d}", write, GOLD)
    head = VGroup(name, price).arrange(RIGHT, buff=0.1)
    pieces = [
        _cue_note(int(cents) // 100, write) if kind == "note" else _money_coin(int(cents), write)
        for kind, cents in picture[4]
    ]
    if _portrait():
        return _cue_line([name, price, *pieces], 0.08)
    row = _cue_line(pieces, 0.08)
    return VGroup(head, row).arrange(DOWN, buff=0.1)


def _note_icon(picture: Any, write: Any, lang: str) -> Any:
    """A small cue. Teaching cards keep the larger note_board."""
    from scene_registry import note_words

    words = note_words(lang)
    kind = picture[1]
    if kind == "token":
        return _note_token(int(picture[2]), write, words["note"])
    if kind == "price":
        return _readout(f"${int(picture[2])}.{int(picture[3]):02d}", write, 36, GOLD, min_w=1.3)
    if kind == "row":
        values = list(picture[2])
        tokens = [_note_token(int(value), write, words["note"]) for value in values]
        return _note_rows(tokens)
    if kind == "same":
        value = int(picture[2])
        first = _note_token(value, write, words["note"], CREAM)
        second = _note_token(value, write, words["note"], NOTE_ALT)
        bits = [first, second]
        if len(picture) > 3 and picture[3] is True:
            bits.append(_coin(value * 100, write))
        from manim import VGroup

        return VGroup(*bits).arrange(RIGHT, buff=0.16)
    if kind == "tag":
        item, dollars, cents = picture[2], int(picture[3]), int(picture[4])
        whole = len(picture) > 5 and picture[5] is True
        labels = {
            "item_name": words.get(item, item),
            "dollars": dollars,
            "cents": cents,
            "dollar_words": words["dollars"][(dollars, cents)],
            "cent_words": words["cents"][(dollars, cents)],
            "whole": whole,
        }
        return _price_tag(labels, write)
    if kind == "tray":
        return _cue_tray(list(picture[2]), write, words)
    if kind == "cents":
        return _cue_cents(list(picture[2]), write)
    if kind == "record":
        from manim import VGroup

        dollars = _chip(str(int(picture[2])), write, CREAM)
        cents = _chip(str(int(picture[3])), write, CREAM)
        return VGroup(dollars, cents).arrange(RIGHT, buff=0.16)
    if kind == "exchange":
        return _cue_exchange(list(picture[2]), list(picture[3]), None, write, words)
    if kind == "gap":
        return _cue_exchange(list(picture[2]), list(picture[3]), list(picture[4]), write, words)
    if kind == "pay":
        item = picture[5] if len(picture) > 5 else "book"
        return _cue_pay(picture, write, words, str(item))
    return _note_token(10, write, words["note"])


def everyday_icon(picture: Any, write: Any, lang: str = "en") -> Any:
    """A small cue or hook picture. It stays readable beside one sentence."""
    _bind_directions()
    from manim import VGroup

    kind = picture[0]
    if kind == "capacity":
        from capacity_draw import capacity_cue

        return capacity_cue(picture, write, lang)
    if kind == "weight":
        from weight_scale_draw import weight_cue

        return weight_cue(picture, write, lang)
    if kind == "bars":
        from bar_chart_draw import bar_cue

        return bar_cue(picture, write, lang)
    if kind == "note":
        return _note_icon(picture, write, lang)
    if kind == "measure":
        mode = picture[1]
        if mode == "length":
            first = _bar(0.28 * int(picture[2]), 0.32)
            second = _bar(0.28 * int(picture[3]), 0.32)
            group = VGroup(first, second).arrange(DOWN, buff=0.18)
            second.shift(RIGHT * (first.get_left()[0] - second.get_left()[0]))
            return group
        if mode == "distance":
            return _distance_board({"a": picture[2], "b": picture[3], "action": "straight", "units": False}, write)
        if mode == "units":
            return _tile_row(min(int(picture[2]), 6), "small")
        if mode == "strips":
            return _metre_strips({"action": "strips", "n": int(picture[2]), "lang": lang}, write)
        if mode == "joins":
            return _metre_joins({"action": "joins", "lang": lang}, write)
        if mode == "metres":
            scale_labels = {
                "action": "scale", "m": int(picture[2]), "context": picture[3], "lang": lang,
            }
            if len(picture) > 4 and picture[4]:
                scale_labels["route"] = True
            return _metre_scale(scale_labels, write)
        if mode == "parts":
            return _metre_parts({
                "action": "parts", "m": int(picture[2]), "cm": int(picture[3]), "lang": lang,
            }, write)
        if mode == "records":
            return _metre_records({
                "action": "records",
                "am": int(picture[2]), "ac": int(picture[3]),
                "bm": int(picture[4]), "bc": int(picture[5]),
                "lang": lang,
            }, write)
        if mode == "metretools":
            return _metre_tool_cue({"action": "tools", "lang": lang}, write)
        if mode == "choices":
            return _body_choices({"action": "choices", "lang": lang}, write, cue=True)
        if mode == "readings":
            return _body_readings({
                "action": "readings", "a": int(picture[2]), "b": int(picture[3]), "lang": lang,
            }, write)
        if mode == "copies":
            return _body_copies({
                "action": "copies",
                "cm": int(picture[2]),
                "n": int(picture[3]),
                "about": len(picture) > 4 and bool(picture[4]),
                "lang": lang,
            }, write)
        if mode == "targets":
            board = _body_targets({"action": "targets", "lang": lang}, write)
            # Opt-in. A portrait takeaway title can sit on this bar. Landscape
            # cues and the teaching picture leave the flag unset.
            if _portrait():
                board.vf_title_clearance = True
            return board
        if mode == "kmsections":
            from km_mm_draw import kilometre_board

            return kilometre_board({"action": "sections", "n": int(picture[2]), "lang": lang}, write)
        if mode == "kmconvert":
            from km_mm_draw import kilometre_board

            return kilometre_board({"action": "convert", "k": int(picture[2]), "lang": lang}, write)
        if mode == "kmcompare":
            from km_mm_draw import kilometre_board

            compare_labels = {
                "action": "compare",
                "a": int(picture[2]),
                "b": int(picture[3]),
                "context": picture[4],
                "lang": lang,
            }
            if len(picture) > 5:
                compare_labels["kind"] = picture[5]
            return kilometre_board(compare_labels, write)
        if mode == "mmzoom":
            from km_mm_draw import millimetre_board

            return millimetre_board({"action": "zoom", "cm": int(picture[2]), "lang": lang}, write)
        if mode == "mmstrip":
            from km_mm_draw import millimetre_board

            return millimetre_board({
                "action": "strip", "a": int(picture[2]), "b": int(picture[3]), "lang": lang,
            }, write)
        if mode == "mmdots":
            from km_mm_draw import millimetre_board

            return millimetre_board({
                "action": "dots", "a": int(picture[2]), "b": int(picture[3]), "lang": lang,
            }, write)
        if mode == "mmcompound":
            from km_mm_draw import millimetre_board

            return millimetre_board({
                "action": "compound", "cm": int(picture[2]), "mm": int(picture[3]), "lang": lang,
            }, write)
        if mode == "mmunits":
            from km_mm_draw import millimetre_board

            return millimetre_board({
                "action": "units",
                "n": int(picture[2]),
                "item": picture[3],
                "unit": picture[4],
                "lang": lang,
            }, write)
        ruler = _ruler(int(picture[2]), write, numbered=True)
        if len(picture) > 3 and picture[3]:
            unit = write("cm" if lang == "en" else "厘米", 32)
            unit.next_to(ruler, RIGHT, buff=0.16)
            unit.align_to(ruler, DOWN)
            return VGroup(ruler, unit)
        return ruler
    if kind == "coin":
        if picture[1] == "price":
            return _cell(write(price_text(int(picture[2])), 32), GOLD, min_w=1.6, min_h=0.85)
        if picture[1] == "swap":
            left = VGroup(*[_coin(int(value), write) for value in picture[2]]).arrange(RIGHT, buff=0.08)
            right = VGroup(*[_coin(int(value), write) for value in picture[3]]).arrange(RIGHT, buff=0.08)
            return VGroup(left, _pointer(), right).arrange(RIGHT, buff=0.12)
        if picture[1] == "row":
            return VGroup(*[_coin(int(value), write) for value in picture[2]]).arrange(RIGHT, buff=0.08)
        return _coin(int(picture[1]), write)
    if picture[1] == "halves":
        return _halves_cue(picture, write, lang)
    if picture[1] == "period":
        return _period_cue(picture, write, lang)
    if picture[1] == "boundary":
        return _boundary_cue(picture, write, lang)
    if picture[1] == "length":
        return _length_cue(picture, write, lang)
    if picture[1] == "digital":
        return _digital_cue(picture, write, lang)
    if picture[1] == "order":
        return _order_cue(picture, write, lang)
    if picture[1] == "records":
        return _records_cue(picture, write, lang)
    if picture[1] == "forward":
        if len(picture) > 6:
            from scene_registry import minute_face_words

            words = minute_face_words(lang)
            labels = {
                "hour": int(picture[2]),
                "minute": int(picture[3]),
                "duration": int(picture[4]),
                "ask": picture[5],
                "meridiem": picture[6],
                "lang": lang,
                **words,
            }
            if len(picture) > 7 and picture[7] is True:
                labels["bridge"] = True
            if str(picture[5]) == "start":
                from seconds_draw import forward_start_board

                return forward_start_board(labels, write, cue=True)
            from seconds_draw import forward_meridiem_board

            return forward_meridiem_board(labels, write, cue=True)
        return _forward_cue(picture, write, lang)
    if picture[1] == "hours":
        from seconds_draw import hours_board
        from scene_registry import minute_face_words

        words = minute_face_words(lang)
        return hours_board({
            "ask": picture[2],
            "hour": int(picture[3]),
            "minute": int(picture[4]),
            "period": picture[5],
            "end_hour": int(picture[6]),
            "end_minute": int(picture[7]),
            "end_period": picture[8],
            "duration": int(picture[9]),
            "lang": lang,
            **words,
        }, write, cue=True)
    if picture[1] == "seconds":
        from seconds_draw import seconds_board

        return seconds_board({"part": picture[2], "lang": lang}, write, cue=True)
    if picture[1] == "timing":
        from seconds_draw import timing_board

        labels = {"part": picture[2], "lang": lang}
        if picture[2] == "compare" and len(picture) > 4:
            labels["a"] = int(picture[3])
            labels["b"] = int(picture[4])
        return timing_board(labels, write, cue=True)
    if picture[1] == "clock24":
        from clock24_draw import clock24_board

        return clock24_board({"part": picture[2], "lang": lang}, write, cue=True)
    if picture[1] == "clock":
        # True is the only ticks flag. A later "clear" token must not turn ticks on.
        every = len(picture) > 4 and picture[4] is True
        # Portrait cue only. Landscape cues and clocks without ticks stay as drawn.
        group = _clock(
            int(picture[2]), int(picture[3]), write, radius=1.15, every=every,
            compact=bool(every and _portrait()),
        )
        # Opt-in. A portrait title can sit on this clock. Earlier cues omit it.
        if picture[-1] == "clear" and _portrait():
            group.vf_title_clearance = True
        return group
    if picture[1] == "hops":
        minute = int(picture[4]) if len(picture) > 4 else 0
        hours = _hour_list(int(picture[2]), int(picture[3]))
        bits = []
        for index, hour in enumerate(hours):
            if index:
                bits.append(_pointer())
            bits.append(_cell(write(_hop_text(hour, minute), 24), CREAM, min_w=0.7, min_h=0.55))
        return VGroup(*bits).arrange(RIGHT, buff=0.08)
    if picture[1] == "week":
        names = WEEKDAYS.get(lang, WEEKDAYS["en"])
        cells = [_cell(write(name, 20), CREAM, min_w=0.55, min_h=0.48) for name in names]
        return VGroup(*cells).arrange(RIGHT, buff=0.06)
    if picture[1] == "months":
        cells = [_cell(write(str(number), 20), CREAM, min_w=0.42, min_h=0.4) for number in range(1, 13)]
        return VGroup(
            VGroup(*cells[:6]).arrange(RIGHT, buff=0.05),
            VGroup(*cells[6:]).arrange(RIGHT, buff=0.05),
        ).arrange(DOWN, buff=0.08)
    return _cell(write(str(picture[2]), 36), GOLD, min_w=0.9, min_h=0.8)
