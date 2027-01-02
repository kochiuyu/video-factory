"""Weight-scale pictures for the opt-in weight_scale scene.

Manim is imported only when a picture is built. Existing measure, coin, time,
and capacity pictures never call this module. Diagrams are not real balances
or calibrated weighing scales. Later grams, scales, and records modes can opt
in without changing the meaning, balance, or units drawings.
"""

from __future__ import annotations

import math
from typing import Any

from shape_draw import CREAM, GOLD, NAVY, _round_outline

CARD = "#F7F1DE"
SPAN = "#D7E8DC"
FOAM = "#F4E2B0"
METAL = "#8A93A0"
PAN = "#E8F3FB"
BLOCK = "#7BA3C9"
BLOCK_B = "#C48A22"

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
    group.vf_labels = []
    group.vf_hide = []
    return group


def _copy(lang: str) -> dict[str, str]:
    code = str(lang or "en")
    if code == "zh":
        return {
            "weight": "重量",
            "heavier": "较重",
            "lighter": "较轻",
            "equal": "一样重",
            "unknown": "这次判断不了",
            "a": "A",
            "b": "B",
            "left": "左手",
            "right": "右手",
            "swap": "交换左右手",
            "predict": "先预测说理由",
            "tool": "再用工具核对",
            "foam": "大泡棉块",
            "metal": "小金属块",
            "larger": "较大",
            "smaller": "较小",
            "must_heavier": "A一定较重吗",
            "no": "否",
            "size_alone": "大小不能单独决定重量",
            "looks": "大小、颜色、外观",
            "not_enough": "都不能单独决定重量",
            "units_match": "单位相同，比较实测数",
            "empty": "空盘",
            "level": "两盘水平",
            "free": "横杆能自由活动",
            "centre": "物件放在盘中央",
            "wait": "等天平稳定",
            "lower": "较低一盘较重",
            "level_equal": "两盘水平就是一样重",
            "swap_check": "交换后再看",
            "still_down": "较重的仍会下沉",
            "invalid": "试验无效",
            "tilted_empty": "空盘已经倾斜",
            "stuck": "秤盘卡住",
            "same_units": "每个单位一样重",
            "diff_units": "单位重量不同",
            "more_units": "相同单位较多就较重",
            "count_alone": "不能只比较数量",
            "between": "4至5个之间",
            "not_exact": "不是刚好5个",
            "choose": "选相同重量的单位",
            "tiny": "单位太小很慢",
            "awkward": "单位比物件重就不方便",
            "shared": "共用标准单位",
            "grams": "克",
        }
    if code == "zh_hk":
        return {
            "weight": "重量",
            "heavier": "較重",
            "lighter": "較輕",
            "equal": "一樣重",
            "unknown": "今次判斷唔到",
            "a": "A",
            "b": "B",
            "left": "左手",
            "right": "右手",
            "swap": "交換左右手",
            "predict": "先預測講理由",
            "tool": "再用工具核對",
            "foam": "大泡棉塊",
            "metal": "小金屬塊",
            "larger": "較大",
            "smaller": "較細",
            "must_heavier": "A一定較重咩",
            "no": "唔一定",
            "size_alone": "大細唔可以單獨決定重量",
            "looks": "大細、顏色、外觀",
            "not_enough": "都唔可以單獨決定重量",
            "units_match": "單位相同，比較實測數",
            "empty": "空盤",
            "level": "兩盤水平",
            "free": "橫桿可以自由郁動",
            "centre": "物件放喺盤中央",
            "wait": "等天平穩定",
            "lower": "較低一盤較重",
            "level_equal": "兩盤水平即係一樣重",
            "swap_check": "交換之後再睇",
            "still_down": "較重嗰件仍然會下沉",
            "invalid": "試驗無效",
            "tilted_empty": "空盤已經傾斜",
            "stuck": "秤盤卡住",
            "same_units": "每個單位一樣重",
            "diff_units": "單位重量唔同",
            "more_units": "相同單位較多就較重",
            "count_alone": "唔可以只比較數量",
            "between": "4至5個之間",
            "not_exact": "唔係剛好5個",
            "choose": "揀相同重量嘅單位",
            "tiny": "單位太細好慢",
            "awkward": "單位比物件重就唔方便",
            "shared": "共用標準單位",
            "grams": "克",
        }
    return {
        "weight": "Weight",
        "heavier": "is heavier",
        "lighter": "Lighter",
        "equal": "Equal weight",
        "unknown": "Cannot tell",
        "a": "A",
        "b": "B",
        "left": "Left hand",
        "right": "Right hand",
        "swap": "Swap hands",
        "predict": "Predict first",
        "tool": "Check with a tool",
        "foam": "Large foam",
        "metal": "Small metal",
        "larger": "Larger",
        "smaller": "Smaller",
        "must_heavier": "Must A be heavier?",
        "no": "No",
        "size_alone": "Size does not decide",
        "looks": "Size, colour, looks",
        "not_enough": "Looks do not decide",
        "units_match": "Compare the numbers",
        "empty": "Empty pans",
        "level": "Pans are level",
        "free": "Beam moves freely",
        "centre": "Centre each object",
        "wait": "Wait until steady",
        "lower": "Lower pan is heavier",
        "level_equal": "Level means equal",
        "swap_check": "Swap and check",
        "still_down": "Heavier still drops",
        "invalid": "Invalid test",
        "tilted_empty": "Empty pans tilted",
        "stuck": "A pan is stuck",
        "same_units": "Same-weight units",
        "diff_units": "Different unit weights",
        "more_units": "More same units",
        "count_alone": "Do not count alone",
        "between": "between 4 and 5",
        "not_exact": "Not exactly 5",
        "choose": "Same-weight units",
        "tiny": "Tiny units are slow",
        "awkward": "A heavier unit is awkward",
        "shared": "Shared standard units",
        "grams": "g",
    }


def _words(labels: dict[str, Any]) -> dict[str, str]:
    return _copy(str(labels.get("lang") or "en"))


def _g_text(amount: int, words: dict[str, str]) -> str:
    unit = words["grams"]
    if unit == "g":
        return f"{amount} g"
    return f"{amount}{unit}"


def _label(text: str, write: Any, size: int = 40) -> Any:
    mob = write(str(text), size)
    mob.set_color(NAVY)
    return mob


def _text_bits(mob: Any) -> list[Any]:
    bits = []
    for piece in mob.get_family():
        text = getattr(piece, "text", None)
        if isinstance(text, str) and text.strip():
            bits.append(piece)
    return bits


def _wrap_lines(text: str, write: Any, size: int, max_w: float) -> Any:
    from manim import DOWN, VGroup

    raw = str(text)
    single = _label(raw, write, size)
    if not _portrait() or float(single.width) <= max_w:
        return single
    parts: list[str] = []
    if " " in raw.strip():
        current = ""
        for word in raw.split():
            trial = word if not current else f"{current} {word}"
            if current and float(_label(trial, write, size).width) > max_w:
                parts.append(current)
                current = word
            else:
                current = trial
        if current:
            parts.append(current)
    else:
        current = ""
        for char in raw:
            trial = current + char
            if current and float(_label(trial, write, size).width) > max_w:
                parts.append(current)
                current = char
            else:
                current = trial
        if current:
            parts.append(current)
        if len(parts) >= 2 and len(parts[-1]) <= 2 and len(parts[-2]) > 3:
            # Keep a short tail with the previous line when the chip can hold it.
            joined = parts[-2] + parts[-1]
            if float(_label(joined, write, size).width) <= max_w:
                parts[-2] = joined
                parts.pop()
            elif len(parts[-1]) == 1 and len(parts[-2]) > 2:
                parts[-1] = parts[-2][-1] + parts[-1]
                parts[-2] = parts[-2][:-1]
        cleaned: list[str] = []
        for part in parts:
            if cleaned and part[:1] in "，。！？、）》」』,.!?":
                cleaned[-1] += part[0]
                rest = part[1:]
                if rest:
                    cleaned.append(rest)
            else:
                cleaned.append(part)
        parts = [part for part in cleaned if part]
    if len(parts) <= 1:
        return single
    lines = VGroup(*[_label(part, write, size) for part in parts]).arrange(DOWN, buff=0.08)
    return lines


def _chip(text: str, write: Any, fill: str = CARD, size: int = 42) -> Any:
    from manim import RoundedRectangle, VGroup

    label = _wrap_lines(text, write, size, 3.55 if _portrait() else 11.2)
    box = RoundedRectangle(
        width=max(0.92, float(label.width) + 0.36),
        height=max(0.62, float(label.height) + 0.28),
        corner_radius=0.10,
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


def _block(
    width: float,
    height: float,
    fill: str,
    name: str,
    write: Any,
    tag_dir: Any | None = None,
    tag_size: int | None = None,
) -> Any:
    from manim import RoundedRectangle, VGroup

    body = RoundedRectangle(
        width=width,
        height=height,
        corner_radius=0.08,
        color=NAVY,
        stroke_width=5,
        fill_color=fill,
        fill_opacity=1,
    )
    _round_outline(body)
    size = tag_size if tag_size is not None else (42 if _portrait() else 40)
    tag = _wrap_lines(name or " ", write, size, 2.95 if _portrait() else 11.2)
    tag.next_to(body, DOWN if tag_dir is None else tag_dir, buff=0.16)
    if not name:
        tag.set_opacity(0)
        tag.scale(0.01)
    group = VGroup(body, tag)
    group.vf_body = body
    group.vf_tag = tag
    return group


def _hand(side: str, write: Any, words: dict[str, str], hold: Any | None = None) -> Any:
    from manim import RoundedRectangle, VGroup

    palm = RoundedRectangle(
        width=1.35 if not _portrait() else 1.28,
        height=0.62 if _portrait() else 0.72,
        corner_radius=0.18,
        color=NAVY,
        stroke_width=4,
        fill_color=CREAM,
        fill_opacity=1,
    )
    _round_outline(palm)
    caption = _chip(words[side], write, CARD, 42)
    caption.next_to(palm, DOWN, buff=0.14)
    pieces = [palm, caption]
    if hold is not None:
        hold.vf_body.next_to(palm, UP, buff=0.14)
        hold.vf_tag.next_to(hold.vf_body, UP, buff=0.16)
        pieces.insert(0, hold)
    group = VGroup(*pieces)
    group.vf_palm = palm
    group.vf_caption = caption
    group.vf_hold = hold
    return group


def _pan(width: float) -> Any:
    from manim import Arc, Line, VGroup

    bowl = Arc(radius=width / 2.0, start_angle=3.34, angle=2.74, color=NAVY, stroke_width=5)
    bowl.set_fill(PAN, opacity=1)
    rim = Line(LEFT * (width / 2.0), RIGHT * (width / 2.0), color=NAVY, stroke_width=5)
    group = VGroup(bowl, rim)
    group.vf_bowl = bowl
    group.vf_rim = rim
    return group


def _unit_block(size: float, fill: str) -> Any:
    from manim import RoundedRectangle

    block = RoundedRectangle(
        width=size,
        height=size,
        corner_radius=0.06,
        color=NAVY,
        stroke_width=4,
        fill_color=fill,
        fill_opacity=1,
    )
    _round_outline(block)
    return block


def _unit_row(count: int, size: float, fill: str) -> Any:
    from manim import VGroup

    blocks = [_unit_block(size, fill) for _ in range(max(0, count))]
    if not blocks:
        return VGroup()
    row = VGroup(*blocks)
    if _portrait() and count > 3:
        top = VGroup(*blocks[:3]).arrange(RIGHT, buff=0.12)
        bottom = VGroup(*blocks[3:]).arrange(RIGHT, buff=0.12)
        row = VGroup(top, bottom).arrange(DOWN, buff=0.12)
    else:
        row.arrange(RIGHT, buff=0.12)
    row.vf_blocks = blocks
    return row


def _pair_layout(left: Any, right: Any) -> Any:
    from manim import VGroup

    if _portrait():
        return VGroup(left, right).arrange(DOWN, buff=0.16)
    return VGroup(left, right).arrange(RIGHT, buff=0.48)


def _heavier_side(a: int, b: int, swapped: bool) -> str:
    left, right = (b, a) if swapped else (a, b)
    if left > right:
        return "left"
    if right > left:
        return "right"
    return "level"


def _object_fill(name: str, words: dict[str, str]) -> str:
    """Keep A and B on their own colours, including after a side swap."""
    if name == words["b"]:
        return BLOCK_B
    return BLOCK


def _hang_pan(pan: Any, end: Any, drop: float) -> None:
    """Place an upright pan so its rim hangs straight down from a beam end."""
    pan.shift(
        [
            float(end[0]) - float(pan.get_center()[0]),
            (float(end[1]) - drop) - float(pan.get_top()[1]),
            0.0,
        ]
    )


def _balance(
    write: Any,
    words: dict[str, str],
    left_name: str,
    right_name: str,
    tilt: str,
    empty: bool = False,
    stuck: bool = False,
) -> Any:
    from manim import Line, Polygon, VGroup

    _bind()
    span = 2.55 if not _portrait() else 2.15
    post_h = 1.35 if not _portrait() else 1.15
    base = Polygon(
        [-0.55, 0, 0],
        [0.55, 0, 0],
        [0.28, 0.22, 0],
        [-0.28, 0.22, 0],
        color=NAVY,
        stroke_width=5,
        fill_color=GOLD,
        fill_opacity=1,
    )
    post = Line([0, 0.22, 0], [0, 0.22 + post_h, 0], color=NAVY, stroke_width=7)
    beam = Line([-span / 2.0, 0, 0], [span / 2.0, 0, 0], color=NAVY, stroke_width=8)
    beam.move_to(post.get_end())
    # In this Manim build, a negative beam rotation raises the left end.
    # The heavier pan must finish lower, so a left-heavy tilt uses a positive angle.
    if tilt == "left":
        beam.rotate(0.18, about_point=beam.get_center())
    elif tilt == "right":
        beam.rotate(-0.18, about_point=beam.get_center())
    left_end = beam.get_start()
    right_end = beam.get_end()
    if float(left_end[0]) > float(right_end[0]):
        left_end, right_end = right_end, left_end
    left_pan = _pan(0.92 if not _portrait() else 0.84)
    right_pan = _pan(0.92 if not _portrait() else 0.84)
    drop = 0.78 if not empty else 0.62
    _hang_pan(left_pan, left_end, drop)
    _hang_pan(right_pan, right_end, drop)
    left_string = Line(left_end, left_pan.get_top(), color=NAVY, stroke_width=4)
    right_string = Line(right_end, right_pan.get_top(), color=NAVY, stroke_width=4)
    left_obj = None
    right_obj = None
    tags: list[Any] = []
    pieces: list[Any] = [base, post, beam, left_string, right_string, left_pan, right_pan]
    if not empty:
        left_obj = _block(0.42, 0.36, _object_fill(left_name, words), left_name, write, tag_dir=LEFT, tag_size=42)
        right_obj = _block(0.42, 0.36, _object_fill(right_name, words), right_name, write, tag_dir=RIGHT, tag_size=42)
        left_obj.vf_body.next_to(left_pan, UP, buff=0.12)
        right_obj.vf_body.next_to(right_pan, UP, buff=0.12)
        left_obj.vf_tag.next_to(left_obj.vf_body, LEFT, buff=0.18)
        right_obj.vf_tag.next_to(right_obj.vf_body, RIGHT, buff=0.18)
        pieces.extend([left_obj.vf_body, right_obj.vf_body, left_obj.vf_tag, right_obj.vf_tag])
        tags.extend([left_obj.vf_tag, right_obj.vf_tag])
    group = VGroup(*pieces)
    if stuck:
        mark = _chip(words["stuck"], write, GOLD, 42)
        mark.next_to(group, DOWN, buff=0.16)
        group.add(mark)
        group.vf_stuck = mark
    group.vf_beam = beam
    group.vf_left_pan = left_pan
    group.vf_right_pan = right_pan
    group.vf_left_obj = left_obj
    group.vf_right_obj = right_obj
    group.vf_left_name = left_name
    group.vf_right_name = right_name
    group.vf_labels = list(tags)
    if stuck:
        group.vf_labels.append(group.vf_stuck.vf_label)
    return group


def meaning_hands_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    left_obj = _block(
        0.58 if _portrait() else 0.68, 0.46 if _portrait() else 0.54, FOAM, words["a"], write, tag_dir=UP, tag_size=42,
    )
    right_obj = _block(
        0.42 if _portrait() else 0.48, 0.36 if _portrait() else 0.42, METAL, words["b"], write, tag_dir=UP, tag_size=42,
    )
    left = _hand("left", write, words, left_obj)
    right = _hand("right", write, words, right_obj)
    pair = _pair_layout(left, right)
    swap = _chip(words["swap"], write, SPAN, 42)
    predict = _chip(words["predict"], write, CARD, 42)
    tool = _chip(words["tool"], write, GOLD, 42)
    footer = VGroup(swap, predict, tool).arrange(DOWN, buff=0.10)
    footer.next_to(pair, DOWN, buff=0.14)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [swap, predict]
    board.vf_last = [tool]
    board.vf_labels = [
        left.vf_caption.vf_label, right.vf_caption.vf_label,
        left_obj.vf_tag, right_obj.vf_tag,
        swap.vf_label, predict.vf_label, tool.vf_label,
    ]
    return board


def meaning_size_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    foam = _block(1.35 if not _portrait() else 1.45, 1.05, FOAM, "", write)
    metal = _block(0.62 if _portrait() else 0.52, 0.54 if _portrait() else 0.46, METAL, "", write)
    foam_name = _chip(words["foam"], write, CARD, 42)
    metal_name = _chip(words["metal"], write, CARD, 42)
    foam_name.next_to(foam.vf_body, DOWN, buff=0.14)
    metal_name.next_to(metal.vf_body, DOWN, buff=0.14)
    foam_card = VGroup(foam.vf_body, foam_name)
    metal_card = VGroup(metal.vf_body, metal_name)
    pair = _pair_layout(foam_card, metal_card)
    ask = _chip(words["must_heavier"], write, CARD, 42)
    answer = _chip(words["no"], write, GOLD, 42)
    note = _chip(words["size_alone"], write, SPAN, 42)
    footer = VGroup(ask, answer, note).arrange(DOWN, buff=0.12)
    footer.next_to(pair, DOWN, buff=0.18)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [ask]
    board.vf_last = [answer, note]
    board.vf_labels = [foam_name.vf_label, metal_name.vf_label, ask.vf_label, answer.vf_label, note.vf_label]
    return board


def meaning_look_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    looks = _chip(words["looks"], write, CARD, 42)
    note = _chip(words["not_enough"], write, GOLD, 42)
    tool = _chip(words["tool"], write, SPAN, 42)
    group = VGroup(looks, note, tool).arrange(DOWN, buff=0.16)
    board = _fresh(group)
    board.vf_later = [note]
    board.vf_last = [tool]
    board.vf_labels = [looks.vf_label, note.vf_label, tool.vf_label]
    return board


def meaning_compare_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    a_g = int(labels.get("a_g") or 62)
    b_g = int(labels.get("b_g") or 53)
    left = _chip(f"{words['a']}  {_g_text(a_g, words)}", write, CARD, 42)
    right = _chip(f"{words['b']}  {_g_text(b_g, words)}", write, CARD, 42)
    pair = _pair_layout(left, right)
    match = _chip(words["units_match"], write, SPAN, 42)
    if a_g > b_g:
        verdict_text = f"{words['a']} {words['heavier']}"
    elif b_g > a_g:
        verdict_text = f"{words['b']} {words['heavier']}"
    else:
        verdict_text = words["equal"]
    verdict = _chip(verdict_text, write, GOLD, 42)
    footer = VGroup(match, verdict).arrange(DOWN, buff=0.12)
    footer.next_to(pair, DOWN, buff=0.18)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [match]
    board.vf_last = [verdict]
    board.vf_labels = [left.vf_label, right.vf_label, match.vf_label, verdict.vf_label]
    return board


def meaning_board(labels: dict[str, Any], write: Any) -> Any:
    part = str(labels.get("part") or "").strip()
    if part == "size":
        return meaning_size_board(labels, write)
    if part == "look":
        return meaning_look_board(labels, write)
    if part == "compare":
        return meaning_compare_board(labels, write)
    return meaning_hands_board(labels, write)


def balance_empty_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    scale = _balance(write, words, "", "", "level", empty=True)
    empty = _chip(words["empty"], write, CARD, 42)
    level = _chip(words["level"], write, SPAN, 42)
    free = _chip(words["free"], write, GOLD, 42)
    footer = VGroup(empty, level, free).arrange(DOWN, buff=0.12)
    footer.next_to(scale, DOWN, buff=0.18)
    group = VGroup(scale, footer)
    board = _fresh(group)
    board.vf_later = [level]
    board.vf_last = [free]
    board.vf_labels = [empty.vf_label, level.vf_label, free.vf_label]
    return board


def balance_ready_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    scale = _balance(write, words, words["a"], words["b"], "level")
    centre = _chip(words["centre"], write, CARD, 42)
    wait = _chip(words["wait"], write, GOLD, 42)
    footer = VGroup(centre, wait).arrange(DOWN, buff=0.12)
    footer.next_to(scale, DOWN, buff=0.18)
    group = VGroup(scale, footer)
    board = _fresh(group)
    board.vf_later = [centre]
    board.vf_last = [wait]
    board.vf_labels = list(scale.vf_labels) + [centre.vf_label, wait.vf_label]
    return board


def _balance_result_board(labels: dict[str, Any], write: Any, swapped: bool) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    a = int(labels.get("a") or 300)
    b = int(labels.get("b") or 100)
    tilt = _heavier_side(a, b, swapped)
    left_name = words["b"] if swapped else words["a"]
    right_name = words["a"] if swapped else words["b"]
    scale = _balance(write, words, left_name, right_name, tilt)
    if tilt == "level":
        note = _chip(words["level_equal"], write, SPAN, 42)
        verdict = _chip(words["equal"], write, GOLD, 42)
    else:
        note = _chip(words["lower"], write, SPAN, 42)
        heavier = words["a"] if a > b else words["b"]
        verdict = _chip(f"{heavier} {words['heavier']}", write, GOLD, 42)
    extra = _chip(words["still_down"] if swapped else words["swap_check"], write, CARD, 42)
    footer = VGroup(note, extra, verdict).arrange(DOWN, buff=0.12)
    footer.next_to(scale, DOWN, buff=0.18)
    group = VGroup(scale, footer)
    board = _fresh(group)
    board.vf_later = [note, extra]
    board.vf_last = [verdict]
    board.vf_labels = list(scale.vf_labels) + [note.vf_label, extra.vf_label, verdict.vf_label]
    return board


def balance_tilt_board(labels: dict[str, Any], write: Any) -> Any:
    return _balance_result_board(labels, write, swapped=bool(labels.get("swapped")))


def balance_equal_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    scale = _balance(write, words, words["a"], words["b"], "level")
    note = _chip(words["level_equal"], write, SPAN, 42)
    verdict = _chip(words["equal"], write, GOLD, 42)
    footer = VGroup(note, verdict).arrange(DOWN, buff=0.12)
    footer.next_to(scale, DOWN, buff=0.18)
    group = VGroup(scale, footer)
    board = _fresh(group)
    board.vf_later = [note]
    board.vf_last = [verdict]
    board.vf_labels = list(scale.vf_labels) + [note.vf_label, verdict.vf_label]
    return board


def balance_invalid_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    scale = _balance(write, words, "", "", "left", empty=True, stuck=True)
    tilted = _chip(words["tilted_empty"], write, CARD, 42)
    invalid = _chip(words["invalid"], write, GOLD, 42)
    unknown = _chip(words["unknown"], write, SPAN, 42)
    footer = VGroup(tilted, invalid, unknown).arrange(DOWN, buff=0.12)
    footer.next_to(scale, DOWN, buff=0.18)
    group = VGroup(scale, footer)
    board = _fresh(group)
    board.vf_later = [tilted, invalid]
    board.vf_last = [unknown]
    board.vf_labels = list(scale.vf_labels) + [tilted.vf_label, invalid.vf_label, unknown.vf_label]
    return board


def balance_board(labels: dict[str, Any], write: Any) -> Any:
    part = str(labels.get("part") or "").strip()
    if part == "ready":
        return balance_ready_board(labels, write)
    if part == "equal":
        return balance_equal_board(labels, write)
    if part == "invalid":
        return balance_invalid_board(labels, write)
    if part in {"tilt", "swap"}:
        return balance_tilt_board(labels, write)
    return balance_empty_board(labels, write)


def units_choose_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    row = _unit_row(4, 0.38, BLOCK)
    choose = _chip(words["choose"], write, CARD, 42)
    same = _chip(words["same_units"], write, GOLD, 42)
    footer = VGroup(choose, same).arrange(DOWN, buff=0.12)
    footer.next_to(row, DOWN, buff=0.18)
    group = VGroup(row, footer)
    board = _fresh(group)
    board.vf_later = [choose]
    board.vf_last = [same]
    board.vf_labels = [choose.vf_label, same.vf_label]
    return board


def _units_compare_board(labels: dict[str, Any], write: Any, same: bool) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    a_units = int(labels.get("a_units") or 4)
    b_units = int(labels.get("b_units") or 6)
    left_units = _unit_row(a_units, 0.32 if not _portrait() else 0.30, BLOCK)
    right_units = _unit_row(b_units, 0.32 if not _portrait() else 0.30, BLOCK if same else BLOCK_B)
    left_name = _chip(f"{words['a']}  {a_units}", write, CARD, 42)
    right_name = _chip(f"{words['b']}  {b_units}", write, CARD, 42)
    left = VGroup(left_name, left_units).arrange(DOWN, buff=0.14)
    right = VGroup(right_name, right_units).arrange(DOWN, buff=0.14)
    pair = _pair_layout(left, right)
    if same:
        note = _chip(words["same_units"], write, SPAN, 42)
        if b_units > a_units:
            verdict_text = f"{words['b']} {words['heavier']}"
        elif a_units > b_units:
            verdict_text = f"{words['a']} {words['heavier']}"
        else:
            verdict_text = words["equal"]
        extra = _chip(words["more_units"], write, CARD, 42)
    else:
        note = _chip(words["diff_units"], write, SPAN, 42)
        verdict_text = words["unknown"]
        extra = _chip(words["count_alone"], write, CARD, 42)
    verdict = _chip(verdict_text, write, GOLD, 42)
    footer = VGroup(note, extra, verdict).arrange(DOWN, buff=0.12)
    footer.next_to(pair, DOWN, buff=0.18)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [note, extra]
    board.vf_last = [verdict]
    board.vf_labels = [
        left_name.vf_label, right_name.vf_label,
        note.vf_label, extra.vf_label, verdict.vf_label,
    ]
    return board


def units_range_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    low = int(labels.get("low") or 4)
    high = int(labels.get("high") or 5)
    low_row = _unit_row(low, 0.32, BLOCK)
    high_row = _unit_row(high, 0.32, BLOCK)
    low_chip = _chip(str(low), write, CARD, 42)
    high_chip = _chip(str(high), write, CARD, 42)
    left = VGroup(low_chip, low_row).arrange(DOWN, buff=0.14)
    right = VGroup(high_chip, high_row).arrange(DOWN, buff=0.14)
    pair = _pair_layout(left, right)
    between = words["between"] if low == 4 and high == 5 else f"{low}–{high}"
    record = _chip(between, write, GOLD, 42)
    not_exact = _chip(words["not_exact"], write, SPAN, 42)
    footer = VGroup(record, not_exact).arrange(DOWN, buff=0.12)
    footer.next_to(pair, DOWN, buff=0.18)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [record]
    board.vf_last = [not_exact]
    board.vf_labels = [low_chip.vf_label, high_chip.vf_label, record.vf_label, not_exact.vf_label]
    return board


def units_note_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    tiny = _chip(words["tiny"], write, CARD, 42)
    awkward = _chip(words["awkward"], write, SPAN, 42)
    shared = _chip(words["shared"], write, GOLD, 42)
    group = VGroup(tiny, awkward, shared).arrange(DOWN, buff=0.16)
    board = _fresh(group)
    board.vf_later = [awkward]
    board.vf_last = [shared]
    board.vf_labels = [tiny.vf_label, awkward.vf_label, shared.vf_label]
    return board


def units_board(labels: dict[str, Any], write: Any) -> Any:
    part = str(labels.get("part") or "").strip()
    if part == "choose":
        return units_choose_board(labels, write)
    if part == "diff":
        return _units_compare_board(labels, write, same=False)
    if part == "range":
        return units_range_board(labels, write)
    if part == "note":
        return units_note_board(labels, write)
    return _units_compare_board(labels, write, same=True)


def weight_board(labels: dict[str, Any], write: Any) -> Any:
    mode = str(labels.get("mode") or "").strip()
    if mode == "balance":
        board = balance_board(labels, write)
    elif mode == "units":
        board = units_board(labels, write)
    elif mode == "grams":
        board = grams_board(labels, write)
    elif mode == "scales":
        board = scales_board(labels, write)
    elif mode == "records":
        board = records_board(labels, write)
    else:
        board = meaning_board(labels, write)
    flat: list[Any] = []
    for mob in list(getattr(board, "vf_labels", []) or []):
        flat.extend(_text_bits(mob))
    board.vf_labels = flat
    return board


def weight_cue(picture: tuple, write: Any, lang: str = "en") -> Any:
    """Small takeaway drawing for one weight cue."""
    from manim import VGroup

    _bind()
    words = _copy(lang)
    mode = picture[1] if len(picture) > 1 else "meaning"
    if mode == "meaning":
        part = picture[2] if len(picture) > 2 else "hands"
        if part == "size":
            foam = _block(0.72, 0.52, FOAM, words["a"], write)
            metal = _block(0.32, 0.28, METAL, words["b"], write)
            pair = VGroup(foam, metal).arrange(RIGHT, buff=0.14)
            verdict = _chip(words["no"], write, GOLD, 32)
            verdict.next_to(pair, DOWN, buff=0.10)
            return VGroup(pair, verdict)
        if part == "compare":
            a_g = int(picture[3]) if len(picture) > 3 else 62
            b_g = int(picture[4]) if len(picture) > 4 else 53
            left = _chip(_g_text(a_g, words), write, CARD, 30)
            right = _chip(_g_text(b_g, words), write, CARD, 30)
            pair = VGroup(left, right).arrange(RIGHT, buff=0.12)
            heavier = words["a"] if a_g > b_g else words["b"]
            verdict = _chip(f"{heavier} {words['heavier']}", write, GOLD, 30)
            verdict.next_to(pair, DOWN, buff=0.08)
            return VGroup(pair, verdict)
        if part == "look":
            chip = _chip(words["looks"], write, CARD, 28)
            note = _chip(words["not_enough"], write, GOLD, 26)
            note.next_to(chip, DOWN, buff=0.08)
            return VGroup(chip, note)
        left = _chip(words["left"], write, CARD, 28)
        right = _chip(words["right"], write, CARD, 28)
        pair = VGroup(left, right).arrange(RIGHT, buff=0.12)
        note = _chip(words["swap"], write, GOLD, 26)
        note.next_to(pair, DOWN, buff=0.08)
        return VGroup(pair, note)
    if mode == "balance":
        part = picture[2] if len(picture) > 2 else "empty"
        if part == "invalid":
            chip = _chip(words["invalid"], write, GOLD, 30)
            note = _chip(words["unknown"], write, CARD, 24)
            note.next_to(chip, DOWN, buff=0.08)
            return VGroup(chip, note)
        if part == "equal":
            chip = _chip(words["equal"], write, GOLD, 30)
            note = _chip(words["level"], write, CARD, 26)
            note.next_to(chip, DOWN, buff=0.08)
            return VGroup(chip, note)
        if part in {"tilt", "swap"}:
            a = int(picture[3]) if len(picture) > 3 else 300
            b = int(picture[4]) if len(picture) > 4 else 100
            heavier = words["a"] if a > b else words["b"]
            chip = _chip(f"{heavier} {words['heavier']}", write, GOLD, 30)
            note = _chip(words["lower"], write, CARD, 26)
            note.next_to(chip, DOWN, buff=0.08)
            return VGroup(chip, note)
        chip = _chip(words["level"], write, GOLD, 30)
        note = _chip(words["free"], write, CARD, 26)
        note.next_to(chip, DOWN, buff=0.08)
        return VGroup(chip, note)
    if mode == "grams":
        return _grams_cue(picture, write, _later_copy(lang))
    if mode == "scales":
        return _scales_cue(picture, write, _later_copy(lang))
    if mode == "records":
        return _records_cue(picture, write, _later_copy(lang))
    part = picture[2] if len(picture) > 2 else "same"
    if part == "range":
        chip = _chip(words["between"], write, GOLD, 28)
        note = _chip(words["not_exact"], write, CARD, 26)
        note.next_to(chip, DOWN, buff=0.08)
        return VGroup(chip, note)
    if part == "choose":
        return _chip(words["choose"], write, GOLD, 28)
    if part == "note":
        return _chip(words["shared"], write, GOLD, 28)
    a_units = int(picture[3]) if len(picture) > 3 else 4
    b_units = int(picture[4]) if len(picture) > 4 else 6
    same = bool(picture[5]) if len(picture) > 5 else part != "diff"
    left = _chip(f"A {a_units}", write, CARD, 30)
    right = _chip(f"B {b_units}", write, CARD, 30)
    pair = VGroup(left, right).arrange(RIGHT, buff=0.12)
    if same:
        text = f"{words['b']} {words['heavier']}" if b_units > a_units else (
            f"{words['a']} {words['heavier']}" if a_units > b_units else words["equal"]
        )
    else:
        text = words["unknown"]
    verdict = _chip(text, write, GOLD, 26)
    verdict.next_to(pair, DOWN, buff=0.08)
    return VGroup(pair, verdict)


_LATER_PUNCT = "，。！？、；：,.!?;:"
_LATER_CLOSE = "，。！？、）》」』,.!?"


def _later_copy(lang: str) -> dict[str, str]:
    code = str(lang or "en")
    if code == "zh":
        return {
            "gram": "克",
            "kilo": "公斤",
            "g_written": "克写作g",
            "kg_written": "公斤写作kg",
            "equal_kg": "1000 g = 1 kg",
            "ten_hundreds": "十个100克，合共1公斤",
            "pencil": "轻巧铅笔",
            "rice": "一袋米",
            "pencil_g": "铅笔用g记录",
            "rice_kg": "一袋米，用kg记录",
            "unit_matters": "单位很重要",
            "two_heavier": "2公斤比900克重",
            "convert_two": "2 kg = 2000 g",
            "choose_range": "选合适量程",
            "clear_marks": "刻度要清楚",
            "check_unit": "先看单位",
            "check_zero": "空秤要读零",
            "centre_obj": "物件放中央",
            "wait_steady": "等指针稳定",
            "read_marks": "仔细读刻度",
            "each_interval": "先算每一格",
            "not_only_labels": "不要只看，有数字的刻度",
            "some_g": "有些秤显示g",
            "some_kg": "有些秤显示kg",
            "kg_vs_g": "1公斤和1克，差很远",
            "picture_not_tool": "图画，不是校准量具",
            "need_observe": "实际秤量，要另外观察",
            "familiar": "先量熟悉物件",
            "new_object": "新物件先估计",
            "keep_estimate": "保留原来的估计",
            "not_exact": "估计，不是准确读数",
            "choose_unit": "选合适单位，并写下来",
            "eraser": "小擦胶",
            "example_only": "这些是例子，不是实测",
            "same_weight": "表示相同重量",
            "always_unit": "一定写上单位",
            "no_decimal": "这里不用小数",
            "reading": "读数",
            "zero": "零",
            "steady": "指针稳定",
        }
    if code == "zh_hk":
        return {
            "gram": "克",
            "kilo": "公斤",
            "g_written": "克寫作g",
            "kg_written": "公斤寫作kg",
            "equal_kg": "1000 g = 1 kg",
            "ten_hundreds": "十個100克，合共1公斤",
            "pencil": "輕巧鉛筆",
            "rice": "一袋米",
            "pencil_g": "鉛筆用g記錄",
            "rice_kg": "一袋米，用kg記錄",
            "unit_matters": "單位好重要",
            "two_heavier": "2公斤比900克重",
            "convert_two": "2 kg = 2000 g",
            "choose_range": "揀合適量程",
            "clear_marks": "刻度要清楚",
            "check_unit": "先睇單位",
            "check_zero": "空秤要讀零",
            "centre_obj": "物件放中央",
            "wait_steady": "等指針穩定",
            "read_marks": "仔細讀刻度",
            "each_interval": "先計每一格",
            "not_only_labels": "唔好只睇，有數字嘅刻度",
            "some_g": "有啲秤顯示g",
            "some_kg": "有啲秤顯示kg",
            "kg_vs_g": "1公斤同1克，差好遠",
            "picture_not_tool": "圖畫，唔係校準量具",
            "need_observe": "實際秤量，要另外觀察",
            "familiar": "先量熟悉物件",
            "new_object": "新物件先估計",
            "keep_estimate": "保留原來嘅估計",
            "not_exact": "估計，唔係準確讀數",
            "choose_unit": "揀合適單位，並寫低",
            "eraser": "小擦膠",
            "example_only": "呢啲係例子，唔係實測",
            "same_weight": "表示相同重量",
            "always_unit": "一定寫上單位",
            "no_decimal": "呢度唔用小數",
            "reading": "讀數",
            "zero": "零",
            "steady": "指針穩定",
        }
    return {
        "gram": "gram",
        "kilo": "kilogram",
        "g_written": "A gram is written g",
        "kg_written": "A kilogram is written kg",
        "equal_kg": "1000 g = 1 kg",
        "ten_hundreds": "Ten 100 g weights make 1 kg",
        "pencil": "Light pencil",
        "rice": "Bag of rice",
        "pencil_g": "A pencil can use g",
        "rice_kg": "A bag of rice can use kg",
        "unit_matters": "The unit matters",
        "two_heavier": "2 kg is heavier than 900 g",
        "convert_two": "2 kg = 2000 g",
        "choose_range": "Choose a suitable range",
        "clear_marks": "Clear divisions",
        "check_unit": "Read the unit first",
        "check_zero": "Empty scale reads zero",
        "centre_obj": "Centre the object",
        "wait_steady": "Wait for a steady pointer",
        "read_marks": "Read the marks carefully",
        "each_interval": "Work out each interval",
        "not_only_labels": "Not only the labelled marks",
        "some_g": "Some scales show g",
        "some_kg": "Some scales show kg",
        "kg_vs_g": "1 kg and 1 g are very different",
        "picture_not_tool": "A picture is not a calibrated scale",
        "need_observe": "Real weighing needs observation",
        "familiar": "Measure familiar objects first",
        "new_object": "Estimate a new object first",
        "keep_estimate": "Keep the original estimate",
        "not_exact": "An estimate is not an exact reading",
        "choose_unit": "Choose a unit and write it",
        "eraser": "Small eraser",
        "example_only": "Examples, not your measurements",
        "same_weight": "the same weight",
        "always_unit": "Always write the unit",
        "no_decimal": "Decimals are not needed here",
        "reading": "Reading",
        "zero": "Zero",
        "steady": "Steady pointer",
    }


def _later_words(labels: dict[str, Any]) -> dict[str, str]:
    return _later_copy(str(labels.get("lang") or "en"))


def _later_g(amount: int, lang: str) -> str:
    if lang == "en":
        return f"{amount} g"
    return f"{amount}克"


def _later_kg(amount: int, lang: str) -> str:
    if lang == "en":
        return f"{amount} kg"
    return f"{amount}公斤"


def _later_tokens(text: str) -> list[str]:
    """Keep a number with its unit, and keep Latin words whole."""
    tokens: list[str] = []
    raw = str(text)
    index = 0
    while index < len(raw):
        char = raw[index]
        if char.isdigit():
            end = index + 1
            while end < len(raw) and raw[end].isdigit():
                end += 1
            unit_at = end
            while unit_at < len(raw) and raw[unit_at] == " ":
                unit_at += 1
            unit = ""
            if raw.startswith("kg", unit_at):
                unit = "kg"
            elif raw.startswith("g", unit_at) and (
                unit_at + 1 == len(raw)
                or not (raw[unit_at + 1].isascii() and raw[unit_at + 1].isalpha())
            ):
                unit = "g"
            if unit:
                tokens.append(raw[index:unit_at] + unit)
                index = unit_at + len(unit)
            elif raw.startswith("公斤", end):
                tokens.append(raw[index:end] + "公斤")
                index = end + 2
            elif raw.startswith("克", end):
                tokens.append(raw[index:end] + "克")
                index = end + 1
            else:
                tokens.append(raw[index:end])
                index = end
            continue
        if char.isascii() and char.isalpha():
            end = index + 1
            while end < len(raw) and raw[end].isascii() and raw[end].isalpha():
                end += 1
            tokens.append(raw[index:end])
            index = end
            continue
        tokens.append(char)
        index += 1
    return tokens


def _later_lines(text: str, write: Any, size: int, max_w: float) -> list[str]:
    """Wrap a later-mode chip without splitting a number from its unit."""
    raw = str(text)
    if float(_label(raw, write, size).width) <= max_w:
        return [raw]
    # Keep an equation together when it fits. Otherwise break before '=', never just after it.
    if "=" in raw:
        left, right = raw.split("=", 1)
        left = left.strip()
        right = right.strip()
        equals = f"= {right}" if right else "="
        if left and float(_label(left, write, size).width) <= max_w and float(_label(equals, write, size).width) <= max_w:
            return [left, equals]
    # Chinese classroom lines break after punctuation when the whole line is too wide.
    if any(char in _LATER_PUNCT for char in raw):
        clauses: list[str] = []
        buf = ""
        for char in raw:
            buf += char
            if char in _LATER_PUNCT:
                clauses.append(buf)
                buf = ""
        if buf:
            clauses.append(buf)
        if len(clauses) > 1:
            lines: list[str] = []
            for clause in clauses:
                piece = clause.strip()
                if not piece:
                    continue
                if float(_label(piece, write, size).width) <= max_w:
                    lines.append(piece)
                else:
                    lines.extend(_later_lines(piece, write, size, max_w))
            return lines
    groups: list[list[str]] = []
    current: list[str] = []

    def shown(tokens: list[str]) -> str:
        return "".join(tokens).strip()

    for token in _later_tokens(raw):
        if token in _LATER_PUNCT and current:
            current.append(token)
            continue
        trial = current + [token]
        if current and token != " " and float(_label(shown(trial), write, size).width) > max_w:
            groups.append(current)
            current = [] if token == " " else [token]
        else:
            current = trial
    if shown(current):
        groups.append(current)
    lines = [shown(group) for group in groups if shown(group)]
    cleaned: list[str] = []
    for line in lines:
        if cleaned and line[:1] in _LATER_CLOSE:
            cleaned[-1] += line[0]
            rest = line[1:].strip()
            if rest:
                cleaned.append(rest)
        else:
            cleaned.append(line)
    lines = [line for line in cleaned if line]
    # A single Chinese character is not a line. Move a whole previous token down.
    if len(lines) >= 2 and len(lines[-1]) == 1 and "\u4e00" <= lines[-1] <= "\u9fff":
        previous = _later_tokens(lines[-2])
        while previous and previous[-1] == " ":
            previous.pop()
        if len(previous) >= 2:
            moved = previous.pop()
            lines[-2] = "".join(previous).strip()
            lines[-1] = f"{moved}{lines[-1]}".strip()
    return [line for line in lines if line]


def _wrap_later(text: str, write: Any, size: int, max_w: float) -> Any:
    from manim import DOWN, VGroup

    raw = str(text)
    single = _label(raw, write, size)
    lines = _later_lines(raw, write, size, max_w)
    if len(lines) <= 1:
        return single
    return VGroup(*[_label(part, write, size) for part in lines]).arrange(DOWN, buff=0.10)


def _later_chip(text: str, write: Any, fill: str = CARD, size: int = 42) -> Any:
    from manim import RoundedRectangle, VGroup

    max_w = 3.70 if _portrait() else 10.4
    use = size
    # Prefer a one-line equation in 9:16 when a small size drop keeps it intact.
    if _portrait() and "=" in str(text):
        while use > 32 and float(_label(str(text), write, use).width) > max_w:
            use -= 2
    # The Chinese comparison conclusion stays one line when a size at or above
    # the later-mode floor fits. Other portrait chips keep their current wrap.
    if _portrait() and str(text) in {"2公斤比900克重"}:
        while use > 32 and float(_label(str(text), write, use).width) > max_w:
            use -= 2
    label = _wrap_later(text, write, use, max_w)
    # A long English word can be wider than the portrait chip. Shrink only this
    # later-mode chip, and stay above the 56 px portrait floor.
    while _portrait() and float(label.width) > max_w and use > 32:
        use -= 2
        label = _wrap_later(text, write, use, max_w)
    box = RoundedRectangle(
        width=max(1.08, float(label.width) + 0.56),
        height=max(0.78, float(label.height) + 0.42),
        corner_radius=0.12,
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


def _later_pair(left: Any, right: Any) -> Any:
    from manim import VGroup

    if _portrait():
        return VGroup(left, right).arrange(DOWN, buff=0.34)
    return VGroup(left, right).arrange(RIGHT, buff=0.56)


def dial_reading(index: int, step: int) -> int:
    """Reading on a ten-interval dial: index marks after zero, times the step."""
    return int(index) * int(step)


def dial_point(index: int, radius: float) -> tuple[float, float, float]:
    """Point on the MathQuiz semicircle: index 0 at the left, index 10 at the right."""
    angle = math.pi - int(index) * math.pi / 10.0
    return (radius * math.cos(angle), radius * math.sin(angle), 0.0)


def _dial(step: int, index: int, max_g: int, write: Any, unit: str) -> Any:
    from manim import Arc, Dot, Line, VGroup

    radius = 1.18 if not _portrait() else 1.05
    # Manim angles increase counterclockwise from the positive x-axis, so the
    # upper semicircle from the left mark to the right mark uses a negative sweep.
    arc = Arc(radius=radius, start_angle=math.pi, angle=-math.pi, color=NAVY, stroke_width=6)
    ticks = []
    labels = []
    tick_marks = []
    for mark in range(11):
        outer = dial_point(mark, radius)
        inner = dial_point(mark, radius * (0.82 if mark % 5 == 0 else 0.90))
        tick = Line(inner, outer, color=NAVY, stroke_width=5 if mark % 5 == 0 else 3)
        ticks.append(tick)
        tick_marks.append(outer)
        if mark % 5 == 0:
            tag = _label(str(mark * step), write, 40)
            # End labels sit fully outside the arc. A centred label lets the
            # stroke cross the digits, especially the wider 200 and 500 marks.
            gap = 0.18
            if mark == 0:
                tag.move_to([-radius - gap - float(tag.width) / 2.0, 0.0, 0.0])
            elif mark == 10:
                tag.move_to([radius + gap + float(tag.width) / 2.0, 0.0, 0.0])
            else:
                tag.move_to([0.0, radius + gap + float(tag.height) / 2.0, 0.0])
            labels.append(tag)
    hub = Dot(point=[0, 0, 0], radius=0.07, color=NAVY)
    end = dial_point(index, radius * 0.78)
    pointer = Line([0, 0, 0], end, color=GOLD, stroke_width=8)
    unit_tag = _label(unit, write, 40)
    unit_tag.next_to(hub, DOWN, buff=0.28)
    base_y = float(unit_tag.get_bottom()[1]) - 0.16
    base = Line([-radius * 0.72, base_y, 0], [radius * 0.72, base_y, 0], color=NAVY, stroke_width=6)
    group = VGroup(arc, *ticks, *labels, pointer, hub, unit_tag, base)
    group.vf_arc = arc
    group.vf_pointer = pointer
    group.vf_ticks = tick_marks
    group.vf_tick_mobs = ticks
    group.vf_index = int(index)
    group.vf_step = int(step)
    group.vf_max = int(max_g)
    group.vf_reading = dial_reading(index, step)
    group.vf_labels = labels + [unit_tag]
    group.vf_hub = hub
    return group


def grams_symbol_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    gram = _later_chip("g", write, GOLD, 52)
    kilo = _later_chip("kg", write, GOLD, 52)
    pair = _later_pair(gram, kilo)
    g_name = _later_chip(words["g_written"], write, CARD, 42)
    kg_name = _later_chip(words["kg_written"], write, SPAN, 42)
    footer = VGroup(g_name, kg_name).arrange(DOWN, buff=0.18)
    footer.next_to(pair, DOWN, buff=0.24)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [g_name]
    board.vf_last = [kg_name]
    board.vf_labels = [gram.vf_label, kilo.vf_label, g_name.vf_label, kg_name.vf_label]
    return board


def grams_equal_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    eq = _later_chip(words["equal_kg"], write, GOLD, 48)
    note = _later_chip(words["unit_matters"], write, CARD, 42)
    group = VGroup(eq, note).arrange(DOWN, buff=0.22)
    board = _fresh(group)
    board.vf_later = [note]
    board.vf_last = []
    board.vf_labels = [eq.vf_label, note.vf_label]
    return board


def grams_tens_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    blocks = [_unit_block(0.28 if not _portrait() else 0.30, BLOCK) for _ in range(10)]
    if _portrait():
        row = VGroup(
            VGroup(*blocks[:5]).arrange(RIGHT, buff=0.12),
            VGroup(*blocks[5:]).arrange(RIGHT, buff=0.12),
        ).arrange(DOWN, buff=0.12)
    else:
        row = VGroup(*blocks).arrange(RIGHT, buff=0.12)
    each = _later_chip("100 g" if str(labels.get("lang") or "en") == "en" else "100克", write, CARD, 42)
    total = _later_chip(words["ten_hundreds"], write, GOLD, 42)
    footer = VGroup(each, total).arrange(DOWN, buff=0.18)
    footer.next_to(row, DOWN, buff=0.24)
    group = VGroup(row, footer)
    board = _fresh(group)
    board.vf_later = [each]
    board.vf_last = [total]
    board.vf_labels = [each.vf_label, total.vf_label]
    return board


def grams_examples_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    lang = str(labels.get("lang") or "en")
    pencil = _later_chip(f"{words['pencil']}  {_later_g(12, lang)}", write, CARD, 42)
    rice = _later_chip(f"{words['rice']}  {_later_kg(5, lang)}", write, CARD, 42)
    pair = _later_pair(pencil, rice)
    note_g = _later_chip(words["pencil_g"], write, SPAN, 42)
    note_kg = _later_chip(words["rice_kg"], write, GOLD, 42)
    footer = VGroup(note_g, note_kg).arrange(DOWN, buff=0.18)
    footer.next_to(pair, DOWN, buff=0.24)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [note_g]
    board.vf_last = [note_kg]
    board.vf_labels = [pencil.vf_label, rice.vf_label, note_g.vf_label, note_kg.vf_label]
    return board


def grams_compare_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    lang = str(labels.get("lang") or "en")
    a_kg = int(labels.get("a_kg") or 2)
    b_g = int(labels.get("b_g") or 900)
    left = _later_chip(f"A  {_later_kg(a_kg, lang)}", write, CARD, 42)
    right = _later_chip(f"B  {_later_g(b_g, lang)}", write, CARD, 42)
    pair = _later_pair(left, right)
    converted = _later_chip(f"{_later_kg(a_kg, lang)} = {_later_g(a_kg * 1000, lang)}", write, SPAN, 42)
    verdict = _later_chip(words["two_heavier"] if a_kg == 2 and b_g == 900 else words["unit_matters"], write, GOLD, 42)
    footer = VGroup(converted, verdict).arrange(DOWN, buff=0.18)
    footer.next_to(pair, DOWN, buff=0.24)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [converted]
    board.vf_last = [verdict]
    board.vf_labels = [left.vf_label, right.vf_label, converted.vf_label, verdict.vf_label]
    return board


def grams_convert_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    lang = str(labels.get("lang") or "en")
    kg = int(labels.get("kg") or 2)
    start = _later_chip(_later_kg(kg, lang), write, CARD, 48)
    times = _later_chip(f"{kg} × 1000 g" if lang == "en" else f"{kg} × 1000克", write, SPAN, 42)
    result = _later_chip(_later_g(kg * 1000, lang), write, GOLD, 48)
    row = VGroup(start, times, result).arrange(DOWN if _portrait() else RIGHT, buff=0.22)
    board = _fresh(row)
    board.vf_later = [times]
    board.vf_last = [result]
    board.vf_labels = [start.vf_label, times.vf_label, result.vf_label]
    return board


def grams_board(labels: dict[str, Any], write: Any) -> Any:
    part = str(labels.get("part") or "").strip()
    if part == "equal":
        return grams_equal_board(labels, write)
    if part == "tens":
        return grams_tens_board(labels, write)
    if part == "examples":
        return grams_examples_board(labels, write)
    if part == "compare":
        return grams_compare_board(labels, write)
    if part == "convert":
        return grams_convert_board(labels, write)
    return grams_symbol_board(labels, write)


def _scale_fields(labels: dict[str, Any]) -> tuple[int, int, int]:
    step = int(labels.get("step") or 20)
    index = int(labels.get("index") or 1)
    max_g = int(labels.get("max") or labels.get("max_g") or step * 10)
    return step, index, max_g


def scales_choose_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    choose = _later_chip(words["choose_range"], write, CARD, 42)
    clear = _later_chip(words["clear_marks"], write, GOLD, 42)
    group = VGroup(choose, clear).arrange(DOWN, buff=0.22)
    board = _fresh(group)
    board.vf_later = [clear]
    board.vf_last = []
    board.vf_labels = [choose.vf_label, clear.vf_label]
    return board


def scales_zero_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    lang = str(labels.get("lang") or "en")
    dial = _dial(20, 0, 200, write, "g" if lang == "en" else "克")
    unit = _later_chip(words["check_unit"], write, CARD, 42)
    zero = _later_chip(words["check_zero"], write, GOLD, 42)
    footer = VGroup(unit, zero).arrange(DOWN, buff=0.18)
    footer.next_to(dial, DOWN, buff=0.24)
    group = VGroup(dial, footer)
    board = _fresh(group)
    board.vf_later = [unit]
    board.vf_last = [zero]
    board.vf_labels = list(dial.vf_labels) + [unit.vf_label, zero.vf_label]
    board.vf_dial = dial
    return board


def scales_ready_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    centre = _later_chip(words["centre_obj"], write, CARD, 42)
    wait = _later_chip(words["wait_steady"], write, SPAN, 42)
    read = _later_chip(words["read_marks"], write, GOLD, 42)
    group = VGroup(centre, wait, read).arrange(DOWN, buff=0.20)
    board = _fresh(group)
    board.vf_later = [wait]
    board.vf_last = [read]
    board.vf_labels = [centre.vf_label, wait.vf_label, read.vf_label]
    return board


def scales_interval_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    lang = str(labels.get("lang") or "en")
    step, index, max_g = _scale_fields(labels)
    dial = _dial(step, index, max_g, write, "g" if lang == "en" else "克")
    each = _later_chip(
        f"{words['each_interval']}  {step} g" if lang == "en" else f"{words['each_interval']}  {step}克",
        write, SPAN, 42,
    )
    note = _later_chip(words["not_only_labels"], write, GOLD, 42)
    footer = VGroup(each, note).arrange(DOWN, buff=0.18)
    footer.next_to(dial, DOWN, buff=0.24)
    group = VGroup(dial, footer)
    board = _fresh(group)
    board.vf_later = [each]
    board.vf_last = [note]
    board.vf_labels = list(dial.vf_labels) + [each.vf_label, note.vf_label]
    board.vf_dial = dial
    return board


def scales_read_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    lang = str(labels.get("lang") or "en")
    step, index, max_g = _scale_fields(labels)
    reading = dial_reading(index, step)
    dial = _dial(step, index, max_g, write, "g" if lang == "en" else "克")
    each = _later_chip(
        f"{index} × {step} g" if lang == "en" else f"{index} × {step}克",
        write, SPAN, 42,
    )
    result = _later_chip(_later_g(reading, lang), write, GOLD, 48)
    footer = VGroup(each, result).arrange(DOWN, buff=0.18)
    if _portrait():
        footer.next_to(dial, DOWN, buff=0.24)
        group = VGroup(dial, footer)
    else:
        footer.next_to(dial, RIGHT, buff=0.36)
        group = VGroup(dial, footer)
    board = _fresh(group)
    board.vf_later = [each]
    board.vf_last = [result]
    board.vf_labels = list(dial.vf_labels) + [each.vf_label, result.vf_label]
    board.vf_dial = dial
    return board


def scales_units_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    some_g = _later_chip(words["some_g"], write, CARD, 42)
    some_kg = _later_chip(words["some_kg"], write, CARD, 42)
    pair = _later_pair(some_g, some_kg)
    first = _later_chip(words["check_unit"], write, SPAN, 42)
    diff = _later_chip(words["kg_vs_g"], write, GOLD, 42)
    footer = VGroup(first, diff).arrange(DOWN, buff=0.18)
    footer.next_to(pair, DOWN, buff=0.24)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [first]
    board.vf_last = [diff]
    board.vf_labels = [some_g.vf_label, some_kg.vf_label, first.vf_label, diff.vf_label]
    return board


def scales_picture_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    picture = _later_chip(words["picture_not_tool"], write, CARD, 42)
    observe = _later_chip(words["need_observe"], write, GOLD, 42)
    group = VGroup(picture, observe).arrange(DOWN, buff=0.22)
    board = _fresh(group)
    board.vf_later = [observe]
    board.vf_last = []
    board.vf_labels = [picture.vf_label, observe.vf_label]
    return board


def scales_board(labels: dict[str, Any], write: Any) -> Any:
    part = str(labels.get("part") or "").strip()
    if part == "zero":
        return scales_zero_board(labels, write)
    if part == "ready":
        return scales_ready_board(labels, write)
    if part == "interval":
        return scales_interval_board(labels, write)
    if part == "read":
        return scales_read_board(labels, write)
    if part == "units":
        return scales_units_board(labels, write)
    if part == "picture":
        return scales_picture_board(labels, write)
    return scales_choose_board(labels, write)


def records_reference_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    familiar = _later_chip(words["familiar"], write, CARD, 42)
    new_obj = _later_chip(words["new_object"], write, GOLD, 42)
    group = VGroup(familiar, new_obj).arrange(DOWN, buff=0.22)
    board = _fresh(group)
    board.vf_later = [new_obj]
    board.vf_last = []
    board.vf_labels = [familiar.vf_label, new_obj.vf_label]
    return board


def records_estimate_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    keep = _later_chip(words["keep_estimate"], write, CARD, 42)
    note = _later_chip(words["not_exact"], write, GOLD, 42)
    group = VGroup(keep, note).arrange(DOWN, buff=0.22)
    board = _fresh(group)
    board.vf_later = [note]
    board.vf_last = []
    board.vf_labels = [keep.vf_label, note.vf_label]
    return board


def records_unit_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    lang = str(labels.get("lang") or "en")
    eraser = _later_chip(f"{words['eraser']}  {_later_g(20, lang)}", write, CARD, 42)
    rice_ask = _later_chip(f"{words['rice']}  5 __", write, CREAM, 42)
    rice = _later_chip(f"{words['rice']}  {_later_kg(5, lang)}", write, GOLD, 42)
    example = _later_chip(words["example_only"], write, SPAN, 42)
    pair = _later_pair(eraser, rice_ask)
    rice.move_to(rice_ask)
    example.next_to(pair, DOWN, buff=0.22)
    group = VGroup(pair, rice, example)
    board = _fresh(group)
    board.vf_later = [example]
    board.vf_last = [rice]
    board.vf_hide = [rice_ask]
    board.vf_labels = [
        eraser.vf_label, rice_ask.vf_label, rice.vf_label, example.vf_label,
    ]
    return board


def records_mixed_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _later_words(labels)
    lang = str(labels.get("lang") or "en")
    kg = int(labels.get("kg") or 1)
    grams = int(labels.get("g") or 30)
    total = kg * 1000 + grams
    if lang == "en":
        start_text = f"{kg} kg {grams} g"
    else:
        start_text = f"{kg}公斤{grams}克"
    start = _later_chip(start_text, write, CARD, 42)
    split = _later_chip(f"{kg * 1000} + {grams} = {total}", write, SPAN, 42)
    result = _later_chip(_later_g(total, lang), write, GOLD, 48)
    note = _later_chip(words["same_weight"], write, CARD, 42)
    row = VGroup(start, split, result, note).arrange(DOWN, buff=0.18)
    board = _fresh(row)
    board.vf_later = [split]
    board.vf_last = [result, note]
    board.vf_labels = [start.vf_label, split.vf_label, result.vf_label, note.vf_label]
    return board


def records_board(labels: dict[str, Any], write: Any) -> Any:
    part = str(labels.get("part") or "").strip()
    if part == "estimate":
        return records_estimate_board(labels, write)
    if part == "unit":
        return records_unit_board(labels, write)
    if part == "mixed":
        return records_mixed_board(labels, write)
    return records_reference_board(labels, write)


def _grams_cue(picture: tuple, write: Any, words: dict[str, str]) -> Any:
    from manim import VGroup

    part = picture[2] if len(picture) > 2 else "symbol"
    if part == "convert":
        kg = int(picture[3]) if len(picture) > 3 else 2
        chip = _later_chip(f"{kg * 1000} g", write, GOLD, 28)
        return chip
    if part == "compare":
        chip = _later_chip(words["two_heavier"], write, GOLD, 26)
        return chip
    if part == "tens":
        return _later_chip(words["ten_hundreds"], write, GOLD, 26)
    if part == "equal":
        return _later_chip(words["equal_kg"], write, GOLD, 28)
    if part == "examples":
        left = _later_chip(words["pencil_g"], write, CARD, 24)
        right = _later_chip(words["rice_kg"], write, GOLD, 24)
        return VGroup(left, right).arrange(DOWN, buff=0.08)
    pair = VGroup(_later_chip("g", write, GOLD, 28), _later_chip("kg", write, GOLD, 28)).arrange(RIGHT, buff=0.12)
    return pair


def _scales_cue(picture: tuple, write: Any, words: dict[str, str]) -> Any:
    from manim import VGroup

    part = picture[2] if len(picture) > 2 else "choose"
    if part == "read":
        step = int(picture[3]) if len(picture) > 3 else 20
        index = int(picture[4]) if len(picture) > 4 else 1
        reading = dial_reading(index, step)
        chip = _later_chip(f"{reading} g", write, GOLD, 28)
        note = _later_chip(words["steady"], write, CARD, 24)
        note.next_to(chip, DOWN, buff=0.08)
        return VGroup(chip, note)
    if part == "units":
        return _later_chip(words["kg_vs_g"], write, GOLD, 24)
    if part == "picture":
        return _later_chip(words["picture_not_tool"], write, GOLD, 24)
    if part == "interval":
        return _later_chip(words["each_interval"], write, GOLD, 26)
    if part == "zero":
        return _later_chip(words["check_zero"], write, GOLD, 26)
    if part == "ready":
        return _later_chip(words["wait_steady"], write, GOLD, 26)
    return _later_chip(words["choose_range"], write, GOLD, 26)


def _records_cue(picture: tuple, write: Any, words: dict[str, str]) -> Any:
    part = picture[2] if len(picture) > 2 else "reference"
    if part == "mixed":
        kg = int(picture[3]) if len(picture) > 3 else 1
        grams = int(picture[4]) if len(picture) > 4 else 30
        return _later_chip(f"{kg * 1000 + grams} g", write, GOLD, 28)
    if part == "unit":
        return _later_chip(words["choose_unit"], write, GOLD, 24)
    if part == "estimate":
        return _later_chip(words["keep_estimate"], write, GOLD, 24)
    return _later_chip(words["familiar"], write, GOLD, 24)
