"""Kilometre and millimetre pictures for the opt-in measure_line modes.

Manim is imported only when a picture is built. Existing centimetre and metre
pictures never call this module. Diagrams are not a walk, a scale map, or a
calibrated ruler.
"""

from __future__ import annotations

from typing import Any

from shape_draw import NAVY, _round_outline

# Darkened gold. Pale yellow is not used on these pictures.
GOLD = "#9A7209"
EMERALD = "#1F8A4C"
CARD = "#F7F1DE"
SPAN = "#D7E8DC"

DOWN: Any
LEFT: Any
RIGHT: Any
UP: Any


def _bind() -> None:
    global DOWN, LEFT, RIGHT, UP
    import manim

    DOWN = manim.DOWN
    LEFT = manim.LEFT
    RIGHT = manim.RIGHT
    UP = manim.UP


def _portrait() -> bool:
    from manim import config

    return float(config.frame_width) < float(config.frame_height)


def _fresh(group: Any) -> Any:
    group.vf_later = []
    group.vf_strokes = []
    group.vf_align = None
    group.vf_marked = None
    group.vf_last = []
    return group


def _copy(lang: str) -> dict[str, str]:
    code = str(lang or "en")
    if code == "zh":
        return {
            "km": "公里",
            "m": "米",
            "cm": "厘米",
            "mm": "毫米",
            "each": "每段100米",
            "spaces": "10个间隔",
            "not_lines": "数间隔，不是边界线",
            "not_size": "并非实际大小",
            "same_unit": "单位相同，比较数字",
            "not_drawing": "不要按图的长短判断",
            "length": "长度",
            "distance": "距离",
            "tunnel": "隧道",
            "bridge": "桥梁",
            "route": "路线",
            "zero": "零刻度",
            "start": "起点",
            "end": "终点",
            "span": "间隔",
            "screw": "小螺丝",
            "book": "书本",
            "room": "房间",
            "long_route": "长路程",
            "choose": "选单位",
        }
    if code == "zh_hk":
        return {
            "km": "公里",
            "m": "米",
            "cm": "厘米",
            "mm": "毫米",
            "each": "每段100米",
            "spaces": "10個間隔",
            "not_lines": "數間隔，唔係邊界線",
            "not_size": "並非實際大小",
            "same_unit": "單位相同，比較數字",
            "not_drawing": "唔好按圖嘅長短判斷",
            "length": "長度",
            "distance": "距離",
            "tunnel": "隧道",
            "bridge": "橋樑",
            "route": "路線",
            "zero": "零刻度",
            "start": "起點",
            "end": "終點",
            "span": "間隔",
            "screw": "小螺絲",
            "book": "書本",
            "room": "房間",
            "long_route": "長路程",
            "choose": "選單位",
        }
    return {
        "km": "km",
        "m": "m",
        "cm": "cm",
        "mm": "mm",
        "each": "Each 100 m",
        "spaces": "10 spaces",
        "not_lines": "Count spaces, not lines",
        "not_size": "Not actual size",
            "same_unit": "Same unit: km",
            "not_drawing": "Compare the numbers",
        "length": "Length",
        "distance": "Distance",
        "tunnel": "Tunnel",
        "bridge": "Bridge",
        "route": "Route",
        "zero": "Zero mark",
        "start": "Start",
        "end": "End",
        "span": "Spaces",
        "screw": "Small screw",
        "book": "Book",
        "room": "Room",
        "long_route": "Long route",
        "choose": "Choose a unit",
    }


def _words(labels: dict[str, Any]) -> dict[str, str]:
    return _copy(str(labels.get("lang") or "en"))


def _unit(number: int, unit: str, words: dict[str, str]) -> str:
    mark = words[unit]
    if mark in {"km", "m", "cm", "mm"}:
        return f"{number} {mark}"
    return f"{number}{mark}"


def _chip(text: str, write: Any, fill: str = CARD, size: int = 40) -> Any:
    from manim import RoundedRectangle, VGroup

    label = write(text, size)
    label.set_color(NAVY)
    box = RoundedRectangle(
        width=max(0.64, float(label.width) + 0.22),
        height=max(0.5, float(label.height) + 0.16),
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
    cell.vf_label = label
    return cell


def _km_sections(labels: dict[str, Any], write: Any) -> Any:
    """Ten equal 100 m sections. Running totals count up to 1000 m = 1 km."""
    from manim import Rectangle, VGroup

    words = _words(labels)
    count = int(labels.get("n") or 10)
    portrait = _portrait()
    width = 0.58 if not portrait else 0.46
    height = 0.48
    bars = []
    totals = []
    for index in range(count):
        fill = GOLD if index % 2 == 0 else SPAN
        piece = Rectangle(
            width=width,
            height=height,
            color=NAVY,
            stroke_width=3,
            fill_color=fill,
            fill_opacity=1,
        )
        bars.append(_round_outline(piece))
        if portrait:
            total = write(str((index + 1) * 100), 40)
        else:
            total = _chip(str((index + 1) * 100), write, CARD, 40)
        totals.append(total)
    if portrait:
        row_a = VGroup(*bars[:5]).arrange(RIGHT, buff=0)
        row_b = VGroup(*bars[5:]).arrange(RIGHT, buff=0)
        block = VGroup(row_a, row_b).arrange(DOWN, buff=0.16)
        count_rows = [
            VGroup(*totals[index:index + 3]).arrange(RIGHT, buff=0.28)
            for index in range(0, 9, 3)
        ]
        count_rows.append(totals[9])
        count_row = VGroup(*count_rows).arrange(DOWN, buff=0.1)
    else:
        block = VGroup(*bars).arrange(RIGHT, buff=0)
        chips_a = VGroup(*totals[:5]).arrange(RIGHT, buff=0.1)
        chips_b = VGroup(*totals[5:]).arrange(RIGHT, buff=0.1)
        count_row = VGroup(chips_a, chips_b).arrange(DOWN, buff=0.08)
    unit_mark = write("metres" if words["m"] == "m" else words["m"], 42)
    count_line = VGroup(count_row, unit_mark).arrange(DOWN, buff=0.14)
    count_line.next_to(block, DOWN, buff=0.14)
    each = write(words["each"], 42)
    each.next_to(block, UP, buff=0.14)
    one = write(f"{_unit(1, 'km', words)} = {_unit(1000, 'm', words)}", 44)
    two = write(f"{_unit(2, 'km', words)} = {_unit(2000, 'm', words)}", 44)
    equations = VGroup(one, two).arrange(DOWN, buff=0.12)
    equations.next_to(count_line, DOWN, buff=0.16)
    note = write(words["not_size"], 42)
    note.next_to(equations, DOWN, buff=0.1)
    group = VGroup(block, each, count_line, equations, note)
    board = _fresh(group)
    board.vf_bars = bars
    board.vf_later.extend(totals)
    board.vf_last = [one, two, note]
    board.vf_equation = one
    board.vf_spaces = count
    return board


def _km_convert(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    words = _words(labels)
    kilometres = int(labels.get("k") or 1)
    left = _chip(_unit(kilometres, "km", words), write, GOLD, 48)
    right = _chip(_unit(kilometres * 1000, "m", words), write, SPAN, 48)
    eq = write("=", 72)
    if float(eq.height) < float(left.vf_label.height):
        eq.scale(float(left.vf_label.height) / float(eq.height))
    if _portrait():
        row = VGroup(left, eq, right).arrange(DOWN, buff=0.12)
    else:
        row = VGroup(left, eq, right).arrange(RIGHT, buff=0.18)
    note = write(words["not_size"], 42)
    note.next_to(row, DOWN, buff=0.18)
    group = VGroup(row, note)
    board = _fresh(group)
    board.vf_later.append(right)
    board.vf_last = [note]
    board.vf_answer = right
    return board


def _kind_word(labels: dict[str, Any], words: dict[str, str]) -> str:
    kind = str(labels.get("kind") or "").strip()
    if kind in words:
        return words[kind]
    context = str(labels.get("context") or "length")
    return words["distance"] if context == "distance" else words["length"]


def _km_compare(labels: dict[str, Any], write: Any) -> Any:
    """Two recorded km values. Cards stay the same size, so drawing length is not the evidence."""
    from manim import VGroup

    words = _words(labels)
    left_km = int(labels.get("a") or 1)
    right_km = int(labels.get("b") or 1)
    kind = _kind_word(labels, words)
    context = str(labels.get("context") or "length")
    role = words["distance"] if context == "distance" else words["length"]

    def card(name: str, value: int) -> Any:
        title = write(f"{name}  {kind}", 44)
        record = write(_unit(value, "km", words), 50)
        body = VGroup(title, record).arrange(DOWN, buff=0.1)
        frame = _chip(" ", write, CARD, 36)
        frame.vf_box.stretch_to_fit_width(max(2.8, float(body.width) + 0.45))
        frame.vf_box.stretch_to_fit_height(max(1.45, float(body.height) + 0.4))
        body.move_to(frame.vf_box)
        frame.vf_label.set_opacity(0)
        packed = VGroup(frame.vf_box, body)
        packed.vf_record = record
        return packed

    first = card("A", left_km)
    second = card("B", right_km)
    shared = max(float(first.width), float(second.width))
    for packed in (first, second):
        packed[0].stretch_to_fit_width(shared)
        packed[1].move_to(packed[0])
    pair = VGroup(first, second)
    if _portrait():
        pair.arrange(DOWN, buff=0.22)
    else:
        pair.arrange(RIGHT, buff=0.28)
    unit = _chip(words["km"], write, GOLD, 42)
    cue = write(words["same_unit"], 42)
    warn = write(words["not_drawing"], 42)
    role_chip = write(role, 42)
    if left_km < right_km:
        verdict_text = f"{left_km} < {right_km}"
    elif left_km > right_km:
        verdict_text = f"{left_km} > {right_km}"
    else:
        verdict_text = f"{left_km} = {right_km}"
    verdict = _chip(verdict_text, write, SPAN, 48)
    notes = VGroup(unit, cue, warn, role_chip).arrange(DOWN, buff=0.08)
    stack = VGroup(pair, notes, verdict).arrange(DOWN, buff=0.12)
    board = _fresh(stack)
    board.vf_later.extend([unit, cue, warn, role_chip])
    board.vf_last = [verdict]
    board.vf_verdict = verdict
    board.vf_cards = [first, second]
    return board


def _mm_ruler(
    start: int,
    end: int,
    write: Any,
    words: dict[str, str],
    *,
    cm_marks: bool,
    extra: tuple[int, ...] = (),
    space_from: int | None = None,
    space_to: int | None = None,
) -> Any:
    """A millimetre scale. ``start`` and ``end`` are millimetre marks."""
    from manim import Line, Rectangle, VGroup, config

    span = max(1, end - start)
    portrait = _portrait()
    width = 3.05 if portrait else 6.4
    step = width / span
    left = -width / 2
    base_y = 0.0
    body = Rectangle(
        width=width + 0.18,
        height=0.78,
        color=NAVY,
        stroke_width=4,
        fill_color=CARD,
        fill_opacity=1,
    )
    _round_outline(body)
    body.move_to([0, base_y + 0.16, 0])
    spine = Line([left, base_y, 0], [left + width, base_y, 0], color=NAVY, stroke_width=4)
    ticks = []
    numbers = []
    number_marks = []
    spaces = []
    labelled = set(extra)
    required = set(extra)
    if start <= 0 <= end:
        labelled.add(0)
        required.add(0)
    if not labelled:
        labelled.update({start, end})
        required.update({start, end})
    if not cm_marks:
        gap = 5 if portrait else 4
        for mark in range(start, end + 1):
            if mark % 10 == 0 and all(abs(mark - item) >= gap for item in labelled):
                labelled.add(mark)
        for mark in range(start, end + 1):
            if mark % 5 == 0 and all(abs(mark - item) >= gap for item in labelled):
                labelled.add(mark)
    for index in range(span + 1):
        mark = start + index
        x = left + index * step
        tall = 0.30 if (cm_marks and mark % 10 == 0) or mark % 5 == 0 else 0.16
        tick = Line([x, base_y, 0], [x, base_y + tall, 0], color=NAVY, stroke_width=3)
        ticks.append(_round_outline(tick))
        show = (mark % 10 == 0) if cm_marks else mark in labelled
        if show:
            if cm_marks and mark % 10 == 0:
                if not mark:
                    text = "0"
                elif mark == end:
                    text = _unit(mark // 10, "cm", words)
                else:
                    text = str(mark // 10)
            else:
                text = str(mark)
            number = write(text, 44)
            number.next_to(body, DOWN, buff=0.12)
            number.set_x(x)
            numbers.append(number)
            number_marks.append(mark)
        if index < span:
            in_span = space_from is None or space_to is None or space_from <= mark < space_to
            if in_span:
                gap = Rectangle(
                    width=max(0.04, step * 0.72),
                    height=0.16,
                    color=EMERALD,
                    stroke_width=0,
                    fill_color=EMERALD,
                    fill_opacity=0.9,
                )
                gap.move_to([x + step / 2, base_y + 0.48, 0])
                spaces.append(gap)
    # Helper marks stay only when they keep a 16px gap from the next label.
    px_per = float(config.pixel_width) / float(config.frame_width)
    min_gap = 16.0 / px_per
    kept_numbers: list[Any] = []
    kept_marks: list[int] = []
    for number, mark in zip(numbers, number_marks):
        if kept_numbers:
            label_gap = float(number.get_left()[0]) - float(kept_numbers[-1].get_right()[0])
            if label_gap < min_gap and mark not in required:
                continue
            if label_gap < min_gap and kept_marks[-1] not in required:
                kept_numbers.pop()
                kept_marks.pop()
        kept_numbers.append(number)
        kept_marks.append(mark)
    numbers = kept_numbers
    group = VGroup(body, spine, *ticks, *numbers, *spaces)
    group.vf_left = left
    group.vf_step = step
    group.vf_start = start
    group.vf_ticks = ticks
    group.vf_spaces = spaces
    group.vf_numbers = numbers
    group.vf_body = body
    return group


def _x_at(ruler: Any, mark: int) -> float:
    return float(ruler.vf_left) + (mark - int(ruler.vf_start)) * float(ruler.vf_step)


def _mm_zoom(labels: dict[str, Any], write: Any) -> Any:
    """Zoomed 0 to 1 cm or 0 to 2 cm. Highlights the 10 spaces in each centimetre."""
    from manim import VGroup

    words = _words(labels)
    centimetres = int(labels.get("cm") or 1)
    end = centimetres * 10
    ruler = _mm_ruler(0, end, write, words, cm_marks=True)
    spaces_note = write(words["spaces"], 42)
    lines_text = words["not_lines"]
    if _portrait() and words["mm"] == "mm":
        lines_text = "Count spaces,\nnot lines"
    lines_note = write(lines_text, 42)
    one = write(f"{_unit(10, 'mm', words)} = {_unit(1, 'cm', words)}", 44)
    first_text = f"{_unit(1, 'cm', words)} {_unit(0, 'mm', words)} = {_unit(10, 'mm', words)}"
    second_text = f"{_unit(2, 'cm', words)} {_unit(0, 'mm', words)} = {_unit(20, 'mm', words)}"
    if _portrait():
        first_text = first_text.replace(" = ", "\n= ")
        second_text = second_text.replace(" = ", "\n= ")
    first = write(first_text, 44)
    second = write(second_text, 44)
    notes = VGroup(spaces_note, lines_note).arrange(DOWN, buff=0.08)
    notes.next_to(ruler, UP, buff=0.16)
    equations = VGroup(one, first, second).arrange(DOWN, buff=0.1)
    equations.next_to(VGroup(*ruler.vf_numbers) if ruler.vf_numbers else ruler, DOWN, buff=0.16)
    group = VGroup(ruler, notes, equations)
    board = _fresh(group)
    board.vf_later.extend([*ruler.vf_spaces, spaces_note, lines_note])
    board.vf_last = [one, first, second]
    board.vf_spaces = ruler.vf_spaces
    board.vf_ticks = ruler.vf_ticks
    board.vf_equation = one
    return board


def _mm_measure(labels: dict[str, Any], write: Any, *, dots: bool) -> Any:
    from manim import Circle, Line, Rectangle, VGroup

    words = _words(labels)
    start = int(labels.get("a") or 0)
    end = int(labels.get("b") or 1)
    length = end - start
    low = 0 if start == 0 else max(0, start - 2)
    high = end + (2 if end % 5 else 0)
    if high - low < 10:
        high = low + 10
    ruler = _mm_ruler(
        low, high, write, words, cm_marks=False, extra=(start, end),
        space_from=start, space_to=end,
    )
    x0 = _x_at(ruler, start)
    x1 = _x_at(ruler, end)
    y = float(ruler.vf_body.get_top()[1]) + 0.38
    if dots:
        left_dot = Circle(radius=0.1, color=NAVY, stroke_width=3, fill_color=GOLD, fill_opacity=1)
        right_dot = Circle(radius=0.1, color=NAVY, stroke_width=3, fill_color=GOLD, fill_opacity=1)
        left_dot.move_to([x0, y, 0])
        right_dot.move_to([x1, y, 0])
        join = Line([x0, y, 0], [x1, y, 0], color=EMERALD, stroke_width=6)
        measured = VGroup(join, left_dot, right_dot)
    else:
        strip = Rectangle(
            width=max(0.2, x1 - x0),
            height=0.28,
            color=NAVY,
            stroke_width=3,
            fill_color=GOLD,
            fill_opacity=1,
        )
        _round_outline(strip)
        strip.move_to([(x0 + x1) / 2, y, 0])
        measured = strip
    start_lab = write(words["zero"] if start == 0 else words["start"], 42)
    end_lab = write(words["end"], 42)
    start_lab.next_to(measured, UP, buff=0.1)
    end_lab.next_to(measured, UP, buff=0.1)
    start_lab.set_x(x0)
    end_lab.set_x(x1)
    if float(start_lab.get_right()[0]) + 0.12 > float(end_lab.get_left()[0]):
        start_lab.next_to(measured, UP, buff=0.1)
        end_lab.next_to(measured, UP, buff=0.1)
        start_lab.align_to(measured, LEFT)
        end_lab.align_to(measured, RIGHT)
    span_bar = Rectangle(
        width=max(0.16, x1 - x0),
        height=0.1,
        color=EMERALD,
        stroke_width=0,
        fill_color=EMERALD,
        fill_opacity=0.85,
    )
    span_bar.move_to([(x0 + x1) / 2, float(ruler.vf_body.get_bottom()[1]) + 0.08, 0])
    span = write(f"{end} − {start} = {length}" if start else f"{length}", 42)
    answer = write(_unit(length, "mm", words), 50)
    reading = VGroup(span, answer).arrange(DOWN, buff=0.08)
    reading.next_to(VGroup(*ruler.vf_numbers) if ruler.vf_numbers else ruler, DOWN, buff=0.16)
    group = VGroup(ruler, span_bar, measured, start_lab, end_lab, reading)
    board = _fresh(group)
    board.vf_later.extend([span_bar, measured, start_lab, end_lab, span])
    board.vf_last = [answer]
    board.vf_answer = answer
    board.vf_length = length
    return board


def _mm_compound(labels: dict[str, Any], write: Any) -> Any:
    from manim import Rectangle, VGroup

    words = _words(labels)
    centimetres = int(labels.get("cm") or 0)
    millimetres = int(labels.get("mm") or 0)
    groups = []
    for _index in range(centimetres):
        block = Rectangle(
            width=0.95 if _portrait() else 1.15,
            height=0.42,
            color=NAVY,
            stroke_width=3,
            fill_color=GOLD,
            fill_opacity=1,
        )
        groups.append(_round_outline(block))
    extra = None
    span_w = 0.95 if _portrait() else 1.15
    if millimetres:
        extra = Rectangle(
            width=max(0.28, span_w * millimetres / 10),
            height=0.42,
            color=NAVY,
            stroke_width=3,
            fill_color=SPAN,
            fill_opacity=1,
        )
        extra = _round_outline(extra)
    pieces = list(groups)
    if extra is not None:
        pieces.append(extra)
    row = VGroup(*pieces).arrange(RIGHT, buff=0.12) if pieces else VGroup()
    mixed = f"{_unit(centimetres, 'cm', words)} {_unit(millimetres, 'mm', words)}"
    head = write(mixed, 44)
    head.next_to(row, UP, buff=0.16)
    tens = " + ".join([_unit(10, "mm", words)] * centimetres) if words["mm"] == "mm" else "＋".join(
        [_unit(10, "mm", words)] * centimetres
    )
    if millimetres:
        join = " + " if words["mm"] == "mm" else "＋"
        tens = f"{tens}{join}{_unit(millimetres, 'mm', words)}" if tens else _unit(millimetres, "mm", words)
    if _portrait() and words["mm"] == "mm":
        tens = tens.replace(" + ", "\n+ ")
    breakdown = write(tens, 42)
    breakdown.next_to(row, DOWN, buff=0.14)
    total = write(f"{mixed} = {_unit(centimetres * 10 + millimetres, 'mm', words)}", 44)
    total.next_to(breakdown, DOWN, buff=0.12)
    group = VGroup(row, head, breakdown, total)
    board = _fresh(group)
    board.vf_later.extend([breakdown, *groups])
    if extra is not None:
        board.vf_later.append(extra)
    board.vf_last = [total]
    board.vf_bars = pieces
    board.vf_answer = total
    return board


def _mm_units(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    words = _words(labels)
    number = int(labels.get("n") or 1)
    item = str(labels.get("item") or "screw")
    answer_unit = str(labels.get("unit") or "mm")
    name = words.get(item) or words["screw"]
    prompt = write(f"{name}: {number} __", 44)
    badges = []
    for unit in ("mm", "cm", "m", "km"):
        fill = GOLD if unit == answer_unit else CARD
        badges.append(_chip(words[unit], write, fill, 46))
    row = VGroup(*badges)
    if _portrait():
        row.arrange_in_grid(rows=2, cols=2, buff=0.16)
    else:
        row.arrange(RIGHT, buff=0.16)
    chosen = write(_unit(number, answer_unit, words), 50)
    stack = VGroup(prompt, row, chosen).arrange(DOWN, buff=0.2)
    board = _fresh(stack)
    board.vf_later.extend(badges)
    board.vf_last = [chosen]
    board.vf_badges = badges
    board.vf_answer = chosen
    return board


def kilometre_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    action = str(labels.get("action") or "")
    if action == "convert":
        return _km_convert(labels, write)
    if action == "compare":
        return _km_compare(labels, write)
    return _km_sections(labels, write)


def millimetre_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    action = str(labels.get("action") or "")
    if action == "zoom":
        return _mm_zoom(labels, write)
    if action == "dots":
        return _mm_measure(labels, write, dots=True)
    if action == "compound":
        return _mm_compound(labels, write)
    if action == "units":
        return _mm_units(labels, write)
    return _mm_measure(labels, write, dots=False)
