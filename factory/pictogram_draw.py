"""Opt-in pictogram pictures: object cards, equal symbols, and a one-card key.

Manim is imported only when a picture is built. Lessons that never name
``pictogram`` do not call this module, so existing scenes keep their drawing.
"""

from __future__ import annotations

from typing import Any

from shape_draw import CREAM, GOLD, GREEN, NAVY

DOWN: Any
LEFT: Any
RIGHT: Any
UP: Any
VGroup: Any

CATS = ("pencil", "book", "ball")


def chart_words(lang: str) -> dict[str, Any]:
    """On-screen chart words. zh is 简体. zh_hk is spoken Cantonese in 繁體."""
    table = {
        "en": {
            "title": "Our model card collection",
            "cats": ["Pencil", "Book", "Ball"],
            "key": "1 card",
            "key_name": "Key",
            "not_data": "Not a card",
            "not_likes": "Not what children like",
            "not_colour": "Not colour",
            "same": "Same cards",
            "different": "Different cards",
            "same_size": "Same size",
            "not_height": "Not the count",
        },
        "zh": {
            "title": "我们的模型卡片集",
            "cats": ["铅笔", "书本", "球"],
            "key": "1张卡",
            "key_name": "图例",
            "not_data": "不是资料",
            "not_likes": "不是学生喜好",
            "not_colour": "不靠颜色",
            "same": "同一批卡",
            "different": "不同的卡",
            "same_size": "一样大",
            "not_height": "不是数量",
        },
        "zh_hk": {
            "title": "我哋嘅模型卡片集",
            "cats": ["鉛筆", "書本", "球"],
            "key": "1張卡",
            "key_name": "圖例",
            "not_data": "唔係資料",
            "not_likes": "唔係學生喜好",
            "not_colour": "唔靠顏色",
            "same": "同一批卡",
            "different": "唔同嘅卡",
            "same_size": "一樣大",
            "not_height": "唔係數量",
        },
    }
    return table.get(lang, table["en"])


def _fresh(group: Any) -> Any:
    group.vf_later = []
    group.vf_last = []
    group.vf_exit = []
    group.vf_seq = []
    group.vf_seq_last = []
    group.vf_symbols = []
    group.vf_rings = []
    group.vf_cat_labels = []
    group.vf_key = None
    group.vf_key_circle = None
    group.vf_strokes = []
    group.vf_align = None
    group.vf_counts = ()
    return group


def _tag(mob: Any, role: str) -> Any:
    mob.vf_role = role
    return mob


def _floor_height() -> float:
    """48px at 1080p, 56px on a 1920-tall 9:16 frame."""
    from manim import config

    pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
    ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
    portrait = ph > pw
    ref = 1920.0 if portrait else 1080.0
    base = 56.0 if portrait else 48.0
    unit = ph / float(config.frame_height or 8.0)
    return (base * (ph / ref)) / unit


def _portrait() -> bool:
    from manim import config

    return float(config.frame_height) > float(config.frame_width)


def _room() -> tuple[float, float]:
    """Width and height the picture may use before the beat title is seated."""
    from manim import config

    fw = float(config.frame_width)
    fh = float(config.frame_height)
    portrait = fh > fw
    # Beat title sits above the picture. The caption chip sits below it.
    return fw - (0.95 if portrait else 1.05), fh - (3.15 if portrait else 2.55)


def _label(text: str, write: Any, floor: float) -> Any:
    glyph = write(text, 48)
    height = float(glyph.height) or 1.0
    if abs(height - floor) / height > 0.02:
        glyph.scale(floor / height)
    return _tag(glyph, "label")


def _wrap_title(text: str, write: Any, floor: float, max_w: float) -> Any:
    from manim import VGroup

    glyph = _label(text, write, floor)
    if float(glyph.width) <= max_w or max_w <= 0:
        return _tag(glyph, "title")
    raw = str(text)
    if " " in raw:
        words = raw.split()
        cut = max(1, len(words) // 2)
        lines = [" ".join(words[:cut]), " ".join(words[cut:])]
    else:
        cut = max(1, len(raw) // 2)
        lines = [raw[:cut], raw[cut:]]
    block = VGroup(*[_label(line, write, floor) for line in lines if line]).arrange(DOWN, buff=floor * 0.18)
    return _tag(block, "title")


def _symbol(radius: float) -> Any:
    from manim import Circle

    dot = Circle(
        radius=radius,
        color=NAVY,
        stroke_width=3,
        fill_color=GOLD,
        fill_opacity=1,
    )
    dot.vf_radius = radius
    return _tag(dot, "symbol")


def _ring(target: Any, pad: float = 0.05) -> Any:
    from manim import Circle

    radius = float(getattr(target, "vf_radius", 0.0) or 0.0)
    if radius <= 0:
        radius = max(float(target.width), float(target.height)) / 2.0
    ring = Circle(radius=radius + pad, color=GREEN, stroke_width=5)
    ring.set_fill(opacity=0)
    ring.move_to(target)
    ring.vf_stroke_only = True
    ring.vf_owner = target
    return _tag(ring, "ring")


def _frame_ring(target: Any, pad: float) -> Any:
    """A box around one category name, with room before the next name.

    A circle would cover the row beside a long label. The box uses the word's
    own width plus the pad. An extra fixed margin reached the next name on a
    vertical chart, where Pencil and Book sit side by side.
    """
    from manim import RoundedRectangle

    rect = RoundedRectangle(
        width=float(target.width) + pad * 2,
        height=float(target.height) + pad * 2,
        corner_radius=0.06,
        color=GREEN,
        stroke_width=4,
    )
    rect.set_fill(opacity=0)
    rect.move_to(target)
    rect.vf_stroke_only = True
    rect.vf_owner = target
    return _tag(rect, "ring")


def _spacer(radius: float) -> Any:
    """Keeps an empty category's place without drawing a data symbol."""
    from manim import RoundedRectangle

    slot = RoundedRectangle(
        width=radius * 2,
        height=radius * 2,
        corner_radius=radius * 0.2,
        stroke_width=0,
        fill_opacity=0,
    )
    slot.set_stroke(opacity=0)
    slot.vf_radius = radius
    slot.vf_empty = True
    slot.vf_role = "spacer"
    return slot


def _card(kind: str, side: float) -> Any:
    """One model object card. Every card is the same size."""
    from manim import Circle, Line, RoundedRectangle, Triangle, VGroup

    card = RoundedRectangle(
        width=side,
        height=side * 1.18,
        corner_radius=side * 0.12,
        color=NAVY,
        stroke_width=3,
        fill_color=CREAM,
        fill_opacity=1,
    )
    if kind == "pencil":
        body = RoundedRectangle(
            width=side * 0.16,
            height=side * 0.62,
            corner_radius=side * 0.04,
            color=NAVY,
            stroke_width=2,
            fill_color=GOLD,
            fill_opacity=1,
        )
        tip = Triangle(color=NAVY, stroke_width=2, fill_color=NAVY, fill_opacity=1)
        tip.scale(side * 0.16 / max(float(tip.width), 0.01))
        tip.next_to(body, UP, buff=0)
        icon = VGroup(body, tip)
    elif kind == "book":
        cover = RoundedRectangle(
            width=side * 0.62,
            height=side * 0.72,
            corner_radius=side * 0.04,
            color=NAVY,
            stroke_width=2,
            fill_color="#F7F1E4",
            fill_opacity=1,
        )
        spine = Line(
            cover.get_left() + (cover.get_right() - cover.get_left()) * 0.22 + UP * cover.height * 0.36,
            cover.get_left() + (cover.get_right() - cover.get_left()) * 0.22 + DOWN * cover.height * 0.36,
            color=NAVY,
            stroke_width=2,
        )
        icon = VGroup(cover, spine)
    else:
        ball = Circle(
            radius=side * 0.28,
            color=NAVY,
            stroke_width=2,
            fill_color=GREEN,
            fill_opacity=1,
        )
        icon = VGroup(ball)
    icon.move_to(card)
    group = VGroup(card, icon)
    group.vf_kind = kind
    group.vf_side = side
    return _tag(group, "card")


def _cards_for(counts: Any, side: float) -> list[Any]:
    cards: list[Any] = []
    for kind, count in zip(CATS, counts):
        cards.extend(_card(kind, side) for _ in range(int(count)))
    return cards


def _cross(target: Any) -> Any:
    from manim import Line, VGroup

    span = max(float(target.width), float(target.height))
    a = Line(LEFT * span * 0.55, RIGHT * span * 0.55, color="#9B3A2F", stroke_width=5)
    b = Line(UP * span * 0.4, DOWN * span * 0.4, color="#9B3A2F", stroke_width=5)
    mark = VGroup(a, b)
    mark.move_to(target)
    mark.vf_stroke_only = True
    return _tag(mark, "note")


def _strike(target: Any) -> Any:
    """A line through a wrong phrase. It stays the height of that phrase."""
    from manim import DL, Line, UR

    line = Line(
        target.get_corner(DL),
        target.get_corner(UR),
        color="#9B3A2F",
        stroke_width=4,
    )
    line.vf_stroke_only = True
    return _tag(line, "note")


def _budget() -> tuple[float, float]:
    """Width and height _place_shape will keep before it scales the picture."""
    from manim import config

    from mux import caption_safe_top

    fh = float(config.frame_height)
    fw = float(config.frame_width)
    ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
    bottom = fh / 2 - (caption_safe_top(ph) / float(ph)) * fh + 0.12
    top = fh / 2 - 0.28
    side = 0.4
    cap = ((fw / 2 - side) - (-fw / 2 + side)) * 0.92
    # Beat title, the gap under it, and a little air above the caption.
    room_h = (top - 0.85) - bottom
    return cap, max(2.2, room_h)


def _note(text: str, write: Any, floor: float) -> Any:
    return _tag(_label(text, write, floor), "note")


def _empty_slot(radius: float) -> Any:
    from manim import RoundedRectangle

    slot = RoundedRectangle(
        width=radius * 2,
        height=radius * 2,
        corner_radius=radius * 0.35,
        color=NAVY,
        stroke_width=2,
        fill_opacity=0,
    )
    slot.set_stroke(opacity=0.45)
    slot.vf_radius = radius
    slot.vf_empty = True
    return _tag(slot, "empty")


def _key_box(write: Any, words: dict[str, Any], floor: float, radius: float) -> Any:
    """The example circle lives in the key. It is not a data symbol."""
    from manim import RoundedRectangle, VGroup

    circle = _symbol(radius)
    circle.vf_key_example = True
    caption = _label(words["key"], write, floor)
    name = _label(words["key_name"], write, floor)
    row = VGroup(circle, caption).arrange(RIGHT, buff=max(0.2, floor * 0.55))
    body = VGroup(name, row).arrange(DOWN, buff=floor * 0.22)
    name.align_to(row, LEFT)
    pad_x, pad_y = floor * 0.45, floor * 0.28
    box = RoundedRectangle(
        width=float(body.width) + pad_x * 2,
        height=float(body.height) + pad_y * 2,
        corner_radius=0.08,
        color=NAVY,
        stroke_width=3,
        fill_color="#F7F1E4",
        fill_opacity=1,
    )
    body.move_to(box)
    group = VGroup(box, body)
    group.vf_circle = circle
    return _tag(group, "key"), circle


def _horizontal(counts: Any, write: Any, words: dict[str, Any], floor: float, max_w: float, *, title: bool, key: bool) -> Any:
    """Equal circles in rows that share a left edge. Empty rows keep a label."""
    from manim import Line, VGroup

    names = [_label(word, write, floor) for word in words["cats"]]
    label_w = max(float(name.width) for name in names)
    gap = max(0.1, floor * 0.28)
    title_block = _wrap_title(words["title"], write, floor, max_w) if title else None
    avail_w = max_w - label_w - gap * 2 - floor * 0.4
    widest = max(1, max(int(n) for n in counts))
    radius = (avail_w - (widest - 1) * gap) / (2 * widest)
    radius = max(floor * 0.42, min(radius, floor * 0.95))
    row_gap = max(gap, radius * 0.55)
    rows = []
    symbols = []
    slots = []
    for name, count in zip(names, counts):
        count = int(count)
        if count:
            dots = [_symbol(radius) for _ in range(count)]
            row = VGroup(*dots).arrange(RIGHT, buff=gap)
            symbols.extend(dots)
        else:
            slot = _spacer(radius)
            row = VGroup(slot)
            slots.append(slot)
        line = VGroup(name, row).arrange(RIGHT, buff=gap)
        rows.append(line)
    body = VGroup(*rows).arrange(DOWN, buff=row_gap)
    edge = max(float(line[1].get_left()[0]) for line in rows)
    for line in rows:
        line[1].shift(RIGHT * (edge - float(line[1].get_left()[0])))
    parts = []
    if title_block is not None:
        parts.append(title_block)
    parts.append(body)
    key_group = None
    key_circle = None
    if key:
        key_group, key_circle = _key_box(write, words, floor, radius)
        parts.append(key_group)
    picture = VGroup(*parts).arrange(DOWN, buff=max(0.16, floor * 0.4))
    if title_block is not None:
        title_block.align_to(body, LEFT)
    if key_group is not None:
        # The key sits under the rows, clear of every data circle.
        key_group.next_to(body, DOWN, buff=max(0.22, floor * 0.5))
        if title_block is not None:
            title_block.next_to(body, UP, buff=max(0.14, floor * 0.35))
    label_right = max(float(line[0].get_right()[0]) for line in rows)
    symbol_left = min(float(line[1].get_left()[0]) for line in rows)
    guide_x = (label_right + symbol_left) / 2.0
    guide = Line(
        [guide_x, float(rows[0][1].get_top()[1]), 0],
        [guide_x, float(rows[-1][1].get_bottom()[1]), 0],
        color=GREEN,
        stroke_width=4,
    )
    guide.vf_stroke_only = True
    picture.add(guide)
    _fresh(picture)
    picture.vf_symbols = symbols
    picture.vf_cat_labels = names
    picture.vf_rows = [line[1] for line in rows]
    picture.vf_key = key_group
    picture.vf_key_circle = key_circle
    picture.vf_guide = _tag(guide, "guide")
    picture.vf_counts = tuple(int(n) for n in counts)
    picture.vf_radius = radius
    picture.vf_empty_slots = slots
    picture.vf_title_block = title_block
    # The guide is a later emphasis. Callers move it if step 1 needs it.
    picture.remove(guide)
    return picture


def _vertical(counts: Any, write: Any, words: dict[str, Any], floor: float, max_w: float, *, title: bool, key: bool, cells: bool) -> Any:
    """Equal cells stacked from one baseline. Empty columns keep their name."""
    from manim import Line, RoundedRectangle, VGroup

    names = [_label(word, write, floor) for word in words["cats"]]
    gap = max(0.12, floor * 0.32)
    name_h = max(float(name.height) for name in names)
    label_w = max(float(name.width) for name in names)
    title_block = _wrap_title(words["title"], write, floor, max_w) if title else None
    # Names sit under the columns. The pitch has to clear the widest name.
    avail_w = max(label_w * 3 + gap * 4, max_w - floor * 0.4)
    pitch_room = avail_w / 3.0
    radius = min(floor * 0.72, (pitch_room - gap) / 2.0, (label_w * 0.72) / 2.0)
    radius = max(floor * 0.36, radius)
    cell = radius * 2 + gap * 1.05
    pitch = max(cell + gap * 0.35, label_w + gap * 1.2)
    columns = []
    symbols = []
    cell_boxes = []
    baseline_y = 0.0
    for index, count in enumerate(counts):
        count = int(count)
        x = (index - 1) * pitch
        col_parts = []
        for k in range(max(count, 1 if cells else 0)):
            box = RoundedRectangle(
                width=cell,
                height=cell,
                corner_radius=0.04,
                color=NAVY,
                stroke_width=2,
                fill_opacity=0,
            )
            box.set_stroke(opacity=0.35)
            box.move_to([x, baseline_y + cell / 2 + k * cell, 0])
            box.vf_role = "cell"
            if cells:
                col_parts.append(box)
                cell_boxes.append(box)
        for k in range(count):
            dot = _symbol(radius)
            dot.move_to([x, baseline_y + cell / 2 + k * cell, 0])
            symbols.append(dot)
            col_parts.append(dot)
        if not col_parts:
            slot = _spacer(radius)
            slot.move_to([x, baseline_y + cell / 2, 0])
            col_parts.append(slot)
        names[index].move_to([x, baseline_y - name_h * 0.7 - gap, 0])
        columns.append(VGroup(*col_parts))
    body_parts = [mob for col in columns for mob in col] + names
    body = VGroup(*body_parts)
    base = Line(
        [float(columns[0].get_left()[0]) - gap * 0.2, baseline_y, 0],
        [float(columns[-1].get_right()[0]) + gap * 0.2, baseline_y, 0],
        color=NAVY,
        stroke_width=4,
    )
    base.vf_role = "guide"
    parts = [body, base]
    if title_block is not None:
        title_block.next_to(body, UP, buff=max(0.16, floor * 0.35))
        parts.append(title_block)
    key_group = None
    key_circle = None
    if key:
        key_group, key_circle = _key_box(write, words, floor, radius)
        # Under the names, so the key is not a circle in the columns.
        key_group.next_to(body, DOWN, buff=max(0.18, floor * 0.4))
        parts.append(key_group)
    picture = VGroup(*parts)
    _fresh(picture)
    picture.vf_symbols = symbols
    picture.vf_cat_labels = names
    picture.vf_columns = columns
    picture.vf_key = key_group
    picture.vf_key_circle = key_circle
    picture.vf_baseline = base
    picture.vf_cells = cell_boxes
    picture.vf_counts = tuple(int(n) for n in counts)
    picture.vf_radius = radius
    picture.vf_title_block = title_block
    return picture


def _group_row(kind: str, count: int, name: str, write: Any, floor: float, side: float) -> Any:
    from manim import VGroup

    label = _label(name, write, floor)
    if count:
        cards = VGroup(*[_card(kind, side) for _ in range(count)]).arrange(RIGHT, buff=side * 0.18)
    else:
        cards = VGroup(_spacer(side * 0.42))
    badge = _label(str(int(count)), write, floor)
    row = VGroup(label, cards, badge).arrange(RIGHT, buff=max(0.16, floor * 0.4))
    return row, list(cards), badge


def _card_groups(counts: Any, write: Any, words: dict[str, Any], floor: float, max_w: float, *, badges: bool) -> Any:
    side = min(floor * 1.35, max_w * 0.12)
    side = max(floor * 0.9, side)
    rows = []
    cards = []
    badges_m = []
    for kind, count, name in zip(CATS, counts, words["cats"]):
        row, made, badge = _group_row(kind, int(count), name, write, floor, side)
        rows.append(row)
        cards.extend(made)
        badges_m.append(badge)
    # Centre the rows, then slide each row so the labels share a right edge.
    # The gap after every label is the same, so the cards share a left edge.
    picture = VGroup(*rows).arrange(DOWN, buff=max(0.14, floor * 0.35))
    # One label column and one card column. A centred row would slide the cards.
    label_right = max(float(row[0].get_right()[0]) for row in rows)
    gap_x = max(0.16, floor * 0.4)
    for row in rows:
        row.shift(RIGHT * (label_right - float(row[0].get_right()[0])))
    card_right = max(float(row[1].get_right()[0]) for row in rows)
    for row in rows:
        row[2].shift(RIGHT * (card_right + gap_x - float(row[2].get_left()[0])))
    if float(picture.width) > max_w > 0:
        # Shrink the cards, then put the labels back to the floor.
        picture.scale(max_w / float(picture.width))
        for row in rows:
            label = row[0]
            height = float(label.height) or 1.0
            if height < floor:
                label.scale(floor / height)
    _fresh(picture)
    picture.vf_symbols = []
    picture.vf_cards = [card for card in cards if getattr(card, "vf_role", "") == "card"]
    picture.vf_cat_labels = [row[0] for row in rows]
    picture.vf_badges = badges_m
    picture.vf_counts = tuple(int(n) for n in counts)
    picture.vf_rows = rows
    if not badges:
        for badge in badges_m:
            picture.remove(badge)
    return picture


def _mixed_cards(counts: Any, floor: float, max_w: float) -> Any:
    """A loose cluster. Two cards overlap, so one is easy to miss."""
    from manim import VGroup

    side = min(floor * 1.45, max_w / 5.5)
    side = max(floor * 0.95, side)
    cards = _cards_for(counts, side)
    if not cards:
        cards = [_card("pencil", side)]
    cols = 3
    for index, card in enumerate(cards):
        col, row = index % cols, index // cols
        card.move_to([col * side * 1.35, -row * side * 1.45, 0])
    # Tuck the second card behind the first. The ring later marks the hidden one.
    if len(cards) >= 2:
        cards[1].shift(LEFT * side * 0.55 + DOWN * side * 0.08)
        cards[0].set_z_index(2)
        cards[1].set_z_index(1)
    picture = VGroup(*cards)
    _fresh(picture)
    picture.vf_cards = cards
    picture.vf_counts = tuple(int(n) for n in counts)
    picture.vf_hidden = cards[1] if len(cards) >= 2 else cards[0]
    picture.vf_repeat = cards[min(4, len(cards) - 1)]
    return picture


def _jumble(counts: Any, floor: float, box: Any) -> Any:
    """The same cards, pulled toward the middle so the sort has a start."""
    from manim import VGroup

    side = min(floor * 1.15, float(box.width) / 6.0)
    side = max(floor * 0.72, side)
    cards = _cards_for(counts, side)
    centre = box.get_center()
    for index, card in enumerate(cards):
        card.move_to(centre + RIGHT * ((index % 3) - 1) * side * 0.55 + UP * ((index % 4) - 1.5) * side * 0.42)
        card.rotate(0.12 * ((index % 5) - 2))
        card.set_z_index(3)
    return VGroup(*cards), cards


def _pair_lines(upper: Any, lower: Any, n: int) -> Any:
    from manim import Line, VGroup

    lines = []
    for index in range(n):
        a = upper[index]
        b = lower[index]
        start = a.get_bottom() + DOWN * 0.02
        end = b.get_top() + UP * 0.02
        line = Line(start, end, color=GREEN, stroke_width=4)
        line.vf_stroke_only = True
        lines.append(_tag(line, "guide"))
    return VGroup(*lines)


def _decorate_bar(height: float) -> Any:
    from manim import Rectangle, VGroup

    bar = Rectangle(
        width=height * 0.18,
        height=height,
        color=NAVY,
        stroke_width=3,
        fill_color="#C46B4A",
        fill_opacity=0.9,
    )
    mark = _cross(bar)
    group = VGroup(bar, mark)
    group.vf_role = "note"
    return group


def _show(mob: Any) -> Any:
    if getattr(mob, "vf_stroke_only", False):
        return mob.animate.set_stroke(opacity=1)
    return mob.animate.set_opacity(1)


def _hide(mob: Any) -> None:
    if getattr(mob, "vf_stroke_only", False):
        mob.set_stroke(opacity=0)
    else:
        mob.set_opacity(0)


def _board(labels: dict[str, Any], write: Any) -> Any:
    """The finished picture, with later parts hidden by :func:`play_pictogram`."""
    from manim import VGroup

    part = str(labels.get("part") or "")
    counts = tuple(int(n) for n in (labels.get("counts") or (0, 0, 0)))
    also = tuple(int(n) for n in (labels.get("also") or ()))
    words = chart_words(str(labels.get("lang") or "en"))
    floor = _floor_height()
    max_w, max_h = _room()
    portrait = _portrait()
    focus = int(labels.get("focus") or 0)

    def across(spec: Any, *, title: bool = True, key: bool = True) -> Any:
        return _horizontal(spec, write, words, floor, max_w * (0.96 if portrait else 0.9), title=title, key=key)

    def up(spec: Any, *, title: bool = True, key: bool = True, cells: bool = False) -> Any:
        return _vertical(
            spec, write, words, floor, max_w * (0.92 if portrait else 0.72),
            title=title, key=key, cells=cells,
        )

    if part == "mixed":
        picture = _mixed_cards(counts, floor, max_w * 0.9)
        ring = _ring(picture.vf_hidden, pad=floor * 0.12)
        again = _ring(picture.vf_repeat, pad=floor * 0.28)
        picture.add(ring, again)
        picture.vf_later = [ring]
        picture.vf_last = [again]
        picture.vf_rings = [ring, again]
        return picture

    if part == "sort":
        neat = _card_groups(counts, write, words, floor, max_w * 0.92, badges=True)
        jumble, _cards = _jumble(counts, floor, neat)
        jumble.move_to(neat)
        for badge in neat.vf_badges:
            _hide(badge)
        for label in neat.vf_cat_labels:
            _hide(label)
        for card in neat.vf_cards:
            _hide(card)
        picture = VGroup(jumble, neat)
        _fresh(picture)
        picture.vf_cards = neat.vf_cards
        picture.vf_cat_labels = neat.vf_cat_labels
        picture.vf_badges = neat.vf_badges
        picture.vf_counts = counts
        picture.vf_exit = [jumble]
        picture.vf_later = list(neat.vf_cat_labels) + list(neat.vf_cards)
        picture.vf_last = list(neat.vf_badges)
        return picture

    if part == "rows":
        picture = across(counts, title=True, key=True)
        note = _note(words["same_size"], write, floor)
        note.next_to(picture, DOWN, buff=floor * 0.35)
        picture.add(picture.vf_guide, note)
        picture.vf_later = [note]
        picture.vf_last = [picture.vf_guide]
        return picture

    if part == "title":
        picture = across(counts, title=False, key=True)
        heading = _wrap_title(words["title"], write, floor, max_w * 0.9)
        heading.next_to(picture, UP, buff=floor * 0.35)
        crossed = _note(words["not_likes"], write, floor * 0.9)
        strike = _strike(crossed)
        reject = VGroup(crossed, strike)
        # Under the chart, so the wrong title does not sit on a row.
        reject.next_to(picture, DOWN, buff=floor * 0.35)
        picture.add(heading, reject)
        picture.vf_title_block = heading
        picture.vf_later = [heading]
        picture.vf_last = [reject]
        return picture

    if part == "labels":
        picture = across(counts, title=True, key=False)
        swatch = VGroup(
            _symbol(picture.vf_radius * 0.7),
            _symbol(picture.vf_radius * 0.7),
            _symbol(picture.vf_radius * 0.7),
        ).arrange(RIGHT, buff=floor * 0.2)
        for dot, colour in zip(swatch, ("#C46B4A", "#3C6EAE", GREEN)):
            dot.set_fill(colour)
        cross = _cross(swatch)
        caption = _note(words["not_colour"], write, floor * 0.9)
        reject = VGroup(swatch, cross, caption).arrange(RIGHT, buff=floor * 0.25)
        reject.next_to(picture, DOWN, buff=floor * 0.35)
        bracket = _frame_ring(picture.vf_cat_labels[focus], floor * 0.12)
        picture.add(bracket, reject)
        picture.vf_rings = [bracket]
        picture.vf_later = [bracket]
        picture.vf_last = [reject]
        return picture

    if part == "key":
        picture = across(counts, title=True, key=True)
        ring = _ring(picture.vf_key_circle, pad=floor * 0.08)
        aside = _note(words["not_data"], write, floor * 0.9)
        aside.next_to(picture.vf_key, RIGHT, buff=floor * 0.35)
        empty_labels = [label for label, count in zip(picture.vf_cat_labels, counts) if int(count) == 0]
        boxes = [_frame_ring(label, floor * 0.1) for label in empty_labels]
        picture.add(ring, aside, *boxes)
        picture.vf_rings = [ring, *boxes]
        picture.vf_later = [ring, aside]
        picture.vf_last = boxes
        return picture

    if part == "read":
        picture = across(counts, title=True, key=True)
        label_ring = _frame_ring(picture.vf_cat_labels[focus], floor * 0.1)
        row = picture.vf_rows[focus]
        marks = [
            _ring(dot, pad=max(0.03, floor * 0.05))
            for dot in row
            if not getattr(dot, "vf_empty", False)
        ]
        picture.add(label_ring, *marks)
        picture.vf_rings = [label_ring, *marks]
        picture.vf_later = [label_ring]
        picture.vf_seq = marks
        return picture

    if part == "match":
        picture = across(counts, title=True, key=False)
        pencil = [dot for dot in picture.vf_rows[0] if not getattr(dot, "vf_empty", False)]
        book = [dot for dot in picture.vf_rows[1] if not getattr(dot, "vf_empty", False)]
        paired = min(len(pencil), len(book))
        lines = _pair_lines(pencil, book, paired)
        extra = [_ring(dot, pad=floor * 0.06) for dot in pencil[paired:]]
        picture.add(lines, *extra)
        picture.vf_rings = extra
        picture.vf_later = [lines]
        picture.vf_last = extra
        return picture

    if part == "tie":
        picture = across(counts, title=True, key=False)
        best = max(counts)
        rings = [
            _frame_ring(label, floor * 0.1)
            for label, count in zip(picture.vf_cat_labels, counts)
            if int(count) == best and best > 0
        ]
        empty_labels = [label for label, count in zip(picture.vf_cat_labels, counts) if int(count) == 0]
        empty_rings = [_frame_ring(label, floor * 0.1) for label in empty_labels]
        picture.add(*rings, *empty_rings)
        picture.vf_rings = rings + empty_rings
        picture.vf_later = rings
        picture.vf_last = empty_rings
        return picture

    if part == "columns":
        picture = up(counts, title=True, key=True, cells=False)
        name = picture.vf_cat_labels[focus]
        label_ring = _frame_ring(name, floor * 0.1)
        stack = [dot for dot in picture.vf_columns[focus] if getattr(dot, "vf_role", "") == "symbol"]
        # Bottom symbol first, so the count rises from the baseline.
        stack = sorted(stack, key=lambda dot: float(dot.get_center()[1]))
        marks = [_ring(dot, pad=max(0.03, floor * 0.05)) for dot in stack]
        picture.add(label_ring, *marks)
        picture.vf_rings = [label_ring, *marks]
        picture.vf_later = [label_ring]
        picture.vf_seq = marks
        return picture

    if part == "stack":
        picture = up(counts, title=True, key=False, cells=True)
        rings = [_ring(dot, pad=floor * 0.04) for dot in picture.vf_symbols]
        bar = _decorate_bar(floor * 1.7)
        caption = _note(words["not_height"], write, floor * 0.85)
        # The crossed bar is a decoration, not a count. Keep it under the names.
        deco = VGroup(bar, caption).arrange(RIGHT, buff=floor * 0.3)
        deco.next_to(picture, DOWN, buff=floor * 0.35)
        picture.add(*rings, deco)
        picture.vf_rings = rings
        for dot in picture.vf_symbols:
            _hide(dot)
        picture.vf_later = list(picture.vf_symbols)
        picture.vf_last = rings + [deco]
        return picture

    if part == "both":
        left = up(counts, title=False, key=False, cells=False)
        right = across(counts, title=False, key=False)
        note = _note(words["same"], write, floor)
        cap, room_h = _budget()
        gap = floor * 0.45
        side_by_side = float(left.width) + float(right.width) + float(note.width) + gap * 2
        if side_by_side <= cap:
            chart = VGroup(left, note, right).arrange(RIGHT, buff=gap)
        else:
            chart = VGroup(left, note, right).arrange(DOWN, buff=gap)
        heading = _wrap_title(words["title"], write, floor, max_w * 0.9)
        heading.next_to(chart, UP, buff=floor * 0.3)
        picture = VGroup(heading, chart)
        _fresh(picture)
        picture.vf_symbols = list(left.vf_symbols) + list(right.vf_symbols)
        picture.vf_cat_labels = list(left.vf_cat_labels) + list(right.vf_cat_labels)
        picture.vf_counts = counts
        picture.vf_later = [right]
        picture.vf_last = [note]
        _hide(right)
        _hide(note)
        return picture

    if part == "sources":
        first = _card_groups(counts, write, words, floor, max_w * (0.92 if portrait else 0.48), badges=True)
        second = _card_groups(also, write, words, floor, max_w * (0.92 if portrait else 0.48), badges=True)
        note = _note(words["different"], write, floor)
        if portrait:
            picture = VGroup(first, note, second).arrange(DOWN, buff=floor * 0.35)
        else:
            picture = VGroup(first, note, second).arrange(RIGHT, buff=floor * 0.35)
        _fresh(picture)
        picture.vf_cards = list(first.vf_cards) + list(second.vf_cards)
        picture.vf_cat_labels = list(first.vf_cat_labels) + list(second.vf_cat_labels)
        picture.vf_counts = counts
        picture.vf_also = also
        picture.vf_later = [first]
        picture.vf_last = [second, note]
        _hide(first)
        _hide(second)
        _hide(note)
        piles = VGroup(_mixed_cards(counts, floor * 0.8, max_w * 0.4), _mixed_cards(also, floor * 0.8, max_w * 0.4))
        piles.arrange(RIGHT if not portrait else DOWN, buff=floor * 0.4)
        piles.move_to(picture)
        picture.add(piles)
        picture.vf_exit = [piles]
        return picture

    if part in {"build", "check"}:
        # Each chart keeps its title inside its own half, so the two titles do not meet.
        half = min(max_w * (0.46 if portrait else 0.42), _budget()[0] * 0.46)
        horizontal = _horizontal(counts, write, words, floor, half, title=True, key=True)
        vertical = _vertical(also, write, words, floor, half, title=True, key=True, cells=False)
        cap, room_h = _budget()
        gap = floor * 0.4
        side_by_side = float(horizontal.width) + float(vertical.width) + gap
        if side_by_side <= cap:
            pair = VGroup(horizontal, vertical).arrange(RIGHT, buff=gap)
        else:
            pair = VGroup(horizontal, vertical).arrange(DOWN, buff=gap)
        note = _note(words["different"], write, floor)
        note.next_to(pair, DOWN, buff=floor * 0.3)
        picture = VGroup(pair, note)
        _fresh(picture)
        picture.vf_symbols = list(horizontal.vf_symbols) + list(vertical.vf_symbols)
        picture.vf_cat_labels = list(horizontal.vf_cat_labels) + list(vertical.vf_cat_labels)
        picture.vf_key = horizontal.vf_key
        picture.vf_key_circle = horizontal.vf_key_circle
        picture.vf_counts = counts
        picture.vf_also = also
        picture.vf_rows = horizontal.vf_rows
        picture.vf_columns = vertical.vf_columns
        if part == "build":
            for dot in picture.vf_symbols:
                _hide(dot)
            _hide(note)
            picture.vf_seq = list(horizontal.vf_symbols)
            picture.vf_seq_last = list(vertical.vf_symbols)
            picture.vf_last = [note]
        else:
            _hide(note)
            rings = [_ring(dot, pad=max(0.03, floor * 0.04)) for dot in picture.vf_symbols]
            empty_labels = [
                label for label, count in zip(vertical.vf_cat_labels, also) if int(count) == 0
            ]
            empty_rings = [_frame_ring(label, floor * 0.1) for label in empty_labels]
            picture.add(*rings, *empty_rings)
            picture.vf_rings = rings + empty_rings
            picture.vf_later = rings
            picture.vf_last = empty_rings + [note]
        return picture

    picture = across(counts, title=True, key=True)
    return picture


def play_pictogram(board: Any, title: Any, picture: Any, place: Any) -> None:
    """Three spoken lines. Later marks appear on the line that names them."""
    for mob in list(picture.vf_later) + list(picture.vf_last) + list(picture.vf_seq) + list(picture.vf_seq_last):
        _hide(mob)
    place(board, title, picture, grow=True)
    board.vf_title = title
    board.vf_picture = picture

    def appear(mob: Any) -> Any:
        def go(mob: Any = mob) -> Any:
            return _show(mob)
        return go

    def vanish(mob: Any) -> Any:
        def go(mob: Any = mob) -> Any:
            return mob.animate.set_opacity(0)
        return go

    board.spend(0)
    step2 = [vanish(mob) for mob in picture.vf_exit]
    step2 += [appear(mob) for mob in picture.vf_later]
    step2 += [appear(mob) for mob in picture.vf_seq]
    if picture.vf_seq and not picture.vf_later and not picture.vf_exit:
        board.spend_each(1, [appear(mob) for mob in picture.vf_seq])
    elif step2:
        board.spend_each(1, step2)
    else:
        board.spend(1)
    step3 = [appear(mob) for mob in picture.vf_last]
    step3 += [appear(mob) for mob in picture.vf_seq_last]
    if picture.vf_seq_last and not picture.vf_last:
        board.spend_each(2, [appear(mob) for mob in picture.vf_seq_last])
    elif step3:
        board.spend_each(2, step3)
    else:
        board.spend(2)


def _hook(labels: dict[str, Any], write: Any) -> Any:
    """A small hook picture. Teaching beats use the full board."""
    kind = str(labels.get("kind") or "mixed")
    counts = tuple(int(n) for n in (labels.get("counts") or ((3, 2, 4) if kind == "mixed" else (4, 2, 3))))
    words = chart_words(str(labels.get("lang") or "en"))
    floor = _floor_height() * 0.72
    max_w, _max_h = _room()
    if kind == "columns":
        picture = _vertical(counts, write, words, floor, max_w * 0.7, title=False, key=False, cells=False)
    elif kind == "rows":
        picture = _horizontal(counts, write, words, floor, max_w * 0.8, title=False, key=True)
    else:
        picture = _mixed_cards(counts, floor, max_w * 0.7)
    return picture


def _cue(picture: Any, write: Any, lang: str) -> Any:
    """One takeaway picture. A uniform scale later keeps the gaps."""
    part = picture[1]
    counts = tuple(picture[2])
    also = tuple(picture[3]) if len(picture) > 3 else ()
    words = chart_words(lang)
    floor = _floor_height() * 0.85
    max_w = 6.2
    if part == "mixed":
        return _mixed_cards(counts, floor, max_w)
    if part == "groups":
        return _card_groups(counts, write, words, floor, max_w, badges=True)
    if part == "title":
        # The collection name is the picture. The key would only shrink it.
        return _horizontal(counts, write, words, floor, max_w, title=True, key=False)
    if part == "rows":
        chart = _horizontal(counts, write, words, floor, max_w, title=False, key=False)
        chart.add(chart.vf_guide)
        return chart
    if part == "columns":
        return _vertical(counts, write, words, floor, max_w * 0.8, title=False, key=False, cells=False)
    if part == "key":
        chart = _horizontal(counts, write, words, floor, max_w, title=False, key=True)
        rings = []
        if chart.vf_key_circle is not None:
            rings.append(_ring(chart.vf_key_circle, pad=floor * 0.06))
        rings.extend(
            _frame_ring(label, floor * 0.08)
            for label, count in zip(chart.vf_cat_labels, counts)
            if int(count) == 0
        )
        chart.add(*rings)
        chart.vf_rings = rings
        return chart
    if part == "match":
        chart = _horizontal(counts, write, words, floor, max_w, title=False, key=False)
        pencil = [dot for dot in chart.vf_rows[0] if not getattr(dot, "vf_empty", False)]
        book = [dot for dot in chart.vf_rows[1] if not getattr(dot, "vf_empty", False)]
        lines = _pair_lines(pencil, book, min(len(pencil), len(book)))
        extra = [_ring(dot, pad=floor * 0.05) for dot in pencil[len(book):]]
        chart.add(lines, *extra)
        chart.vf_rings = extra
        return chart
    if part == "tie":
        chart = _horizontal(counts, write, words, floor, max_w, title=False, key=False)
        best = max(counts)
        rings = [
            _frame_ring(label, floor * 0.08)
            for label, count in zip(chart.vf_cat_labels, counts)
            if int(count) == best and best > 0
        ]
        empty_rings = [
            _frame_ring(label, floor * 0.08)
            for label, count in zip(chart.vf_cat_labels, counts)
            if int(count) == 0
        ]
        chart.add(*rings, *empty_rings)
        return chart
    if part == "both":
        left = _vertical(counts, write, words, floor * 0.8, max_w * 0.48, title=False, key=False, cells=False)
        right = _horizontal(counts, write, words, floor * 0.8, max_w * 0.7, title=False, key=False)
        note = _note(words["same"], write, floor * 0.8)
        # Side by side, so a short takeaway row does not shrink the stacks away.
        return VGroup(left, note, right).arrange(RIGHT, buff=0.18)
    if part == "sources":
        first = _card_groups(counts, write, words, floor * 0.75, max_w, badges=True)
        second = _card_groups(also or counts, write, words, floor * 0.75, max_w, badges=True)
        note = _note(words["different"], write, floor * 0.75)
        group = VGroup(first, note, second).arrange(DOWN, buff=0.12)
        group.vf_cards = list(first.vf_cards) + list(second.vf_cards)
        group.vf_cat_labels = list(first.vf_cat_labels) + list(second.vf_cat_labels)
        return group
    return _horizontal(counts, write, words, floor, max_w, title=True, key=True)


# Manim directions are bound when a picture is built. The helpers above call
# them after that import. Importing this module does not import Manim, so the
# names are filled on first use.
def _bind() -> None:
    global DOWN, LEFT, RIGHT, UP, VGroup
    import manim

    DOWN = manim.DOWN
    LEFT = manim.LEFT
    RIGHT = manim.RIGHT
    UP = manim.UP
    VGroup = manim.VGroup


def _ensure() -> None:
    if "RIGHT" not in globals():
        _bind()


def pictogram_board(labels: dict[str, Any], write: Any) -> Any:  # noqa: F811
    _ensure()
    return _board(labels, write)


def hook_icon(labels: dict[str, Any], write: Any) -> Any:  # noqa: F811
    _ensure()
    return _hook(labels, write)


def chart_cue(picture: Any, write: Any, lang: str) -> Any:  # noqa: F811
    _ensure()
    return _cue(picture, write, lang)
