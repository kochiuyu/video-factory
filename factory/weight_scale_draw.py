"""Weight-scale pictures for the opt-in weight_scale scene.

Manim is imported only when a picture is built. Existing measure, coin, time,
and capacity pictures never call this module. Diagrams are not real balances
or calibrated weighing scales. Later grams, scale, and records modes can opt
in without changing the meaning, balance, or units drawings.
"""

from __future__ import annotations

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
