"""Capacity jug pictures for the opt-in capacity_jug scene.

Manim is imported only when a picture is built. Existing measure, coin, and
time pictures never call this module. Diagrams are not real measuring jugs.
Litres, scale, and records pictures are opt-in. They do not change the
Batch 16 meaning, pour, or cups drawings.
"""

from __future__ import annotations

from typing import Any

from shape_draw import CREAM, GOLD, NAVY, _round_outline

CARD = "#F7F1DE"
WATER = "#4C9BE8"
WATER_DEEP = "#2F74B8"
SPAN = "#D7E8DC"
GLASS = "#E8F3FB"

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
    group.vf_waters = []
    group.vf_fills = []
    group.vf_hide = []
    return group


def _copy(lang: str) -> dict[str, str]:
    code = str(lang or "en")
    if code == "zh":
        return {
            "ml": "毫升",
            "capacity": "容量",
            "now": "现在",
            "full": "盛满",
            "brim": "满口线",
            "a": "A",
            "b": "B",
            "tall": "较高",
            "narrow": "较窄",
            "short": "较矮",
            "wide": "较宽",
            "must_more": "A一定盛得更多吗？",
            "no": "否",
            "height_unreliable": "不能只看高度",
            "space": "B仍有空位",
            "equal": "相等",
            "leftover": "A仍有水",
            "unfair": "不能比较，重新开始",
            "b_greater": "B容量较大",
            "a_greater": "A容量较大",
            "same_cap": "容量相等",
            "unknown": "无法比较",
            "same_cup": "同一杯，同一水位",
            "diff_cup": "杯的大小不同",
            "cupfuls": "整杯",
            "empty": "空",
            "partly": "未盛满",
            "not_empty": "未倒空",
            "space_left": "有空位",
            "water_left": "仍有水",
            "spill": "洒了水",
            "start_again": "重新正确测试",
            "litre": "升",
            "milli": "毫升",
            "also_used": "也写作 l 和 ml",
            "prefer_l": "L较清楚，l像数字1",
            "units_not_names": "单位，不是容器名称",
            "names_ml": "ml表示mL",
            "portions": "十份100毫升",
            "fill_litre": "盛满1升",
            "not_size": "并非实际大小",
            "level": "水平面",
            "eye": "平视水面",
            "from_above": "不要从上方看",
            "interval": "每格",
            "water_amt": "这是水量",
            "fill_first": "先盛满容器",
            "example": "例子",
            "small_cup": "小杯",
            "large_bucket": "大水桶",
            "keep_est": "先保留估计",
            "choose_unit": "选合适单位",
        }
    if code == "zh_hk":
        return {
            "ml": "毫升",
            "capacity": "容量",
            "now": "而家",
            "full": "盛滿",
            "brim": "滿口線",
            "a": "A",
            "b": "B",
            "tall": "較高",
            "narrow": "較窄",
            "short": "較矮",
            "wide": "較闊",
            "must_more": "A一定盛得更多咩？",
            "no": "唔一定",
            "height_unreliable": "唔可以只睇高度",
            "space": "B仲有空位",
            "equal": "一樣大",
            "leftover": "A仲有水",
            "unfair": "比較唔到，重新開始",
            "b_greater": "B容量較大",
            "a_greater": "A容量較大",
            "same_cap": "容量一樣大",
            "unknown": "比較唔到",
            "same_cup": "同一隻杯，同一水位",
            "diff_cup": "杯嘅大小唔同",
            "cupfuls": "整杯",
            "empty": "空",
            "partly": "未盛滿",
            "not_empty": "未倒空",
            "space_left": "有空位",
            "water_left": "仲有水",
            "spill": "瀉咗水",
            "start_again": "再正確試過",
            "litre": "升",
            "milli": "毫升",
            "also_used": "亦寫作 l 同 ml",
            "prefer_l": "L較清楚，l似數字1",
            "units_not_names": "單位，唔係容器名稱",
            "names_ml": "ml即係mL",
            "portions": "十份100毫升",
            "fill_litre": "盛滿1升",
            "not_size": "並非實際大小",
            "level": "水平面",
            "eye": "平視水面",
            "from_above": "唔好從上面睇",
            "interval": "每格",
            "water_amt": "呢個係水量",
            "fill_first": "先盛滿容器",
            "example": "例子",
            "small_cup": "小杯",
            "large_bucket": "大水桶",
            "keep_est": "先保留估計",
            "choose_unit": "揀合適單位",
        }
    return {
        "ml": "mL",
        "capacity": "Capacity",
        "now": "Now",
        "full": "Full",
        "brim": "Full line",
        "a": "A",
        "b": "B",
        "tall": "Tall",
        "narrow": "Narrow",
        "short": "Short",
        "wide": "Wide",
        "must_more": "Must A hold more?",
        "no": "No",
        "height_unreliable": "Not just height",
        "space": "Space left in B",
        "equal": "Equal",
        "leftover": "Water left in A",
        "unfair": "Cannot compare",
        "b_greater": "B holds more",
        "a_greater": "A holds more",
        "same_cap": "Equal capacity",
        "unknown": "Unknown",
        "same_cup": "Same cup, same fill",
        "diff_cup": "Different-sized cups",
        "cupfuls": "cupfuls",
        "empty": "Empty",
        "partly": "Partly full",
        "not_empty": "Not empty",
        "space_left": "Space left",
        "water_left": "Water left",
        "spill": "Water spilled",
        "start_again": "Start again correctly",
        "litre": "litre",
        "milli": "millilitre",
        "also_used": "Also l and ml",
        "prefer_l": "Prefer L: l looks like 1",
        "units_not_names": "Units, not names",
        "names_ml": "ml names mL",
        "portions": "Ten 100 mL portions",
        "fill_litre": "Fill a 1 L measure",
        "not_size": "Not actual size",
        "level": "Level surface",
        "eye": "Eye level",
        "from_above": "Not from above",
        "interval": "Each mark",
        "water_amt": "Water amount inside",
        "fill_first": "Fill the container first",
        "example": "Example",
        "small_cup": "Small cup",
        "large_bucket": "Large bucket",
        "keep_est": "Keep the estimate first",
        "choose_unit": "Choose a sensible unit",
    }


def _words(labels: dict[str, Any]) -> dict[str, str]:
    return _copy(str(labels.get("lang") or "en"))


def _ml_text(amount: int, words: dict[str, str]) -> str:
    unit = words["ml"]
    if unit == "mL":
        return f"{amount} mL"
    return f"{amount}{unit}"


def _label(text: str, write: Any, size: int = 40) -> Any:
    mob = write(str(text), size)
    mob.set_color(NAVY)
    return mob


def _chip(text: str, write: Any, fill: str = CARD, size: int = 40) -> Any:
    from manim import RoundedRectangle, VGroup

    label = _label(text, write, size)
    box = RoundedRectangle(
        width=max(0.72, float(label.width) + 0.24),
        height=max(0.48, float(label.height) + 0.16),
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


def _water_rect(width: float, height: float, fill: float) -> Any:
    from manim import Rectangle

    ratio = max(0.0, min(1.0, float(fill)))
    water_h = max(0.0, (height - 0.14) * ratio)
    water = Rectangle(
        width=max(0.08, width - 0.14),
        height=max(0.02, water_h) if water_h > 0.02 else 0.02,
        color=WATER_DEEP,
        stroke_width=0,
        fill_color=WATER,
        fill_opacity=0.92 if ratio > 0.01 else 0.0,
    )
    water.vf_ratio = ratio
    return water


def set_water_fill(jug: Any, fill: float) -> None:
    """Resize the water inside a jug and keep it sitting on the base."""
    body = jug.vf_body
    water = jug.vf_water
    width = float(body.width)
    height = float(body.height)
    ratio = max(0.0, min(1.0, float(fill)))
    water_h = max(0.02, (height - 0.14) * ratio) if ratio > 0.01 else 0.02
    water.stretch_to_fit_width(max(0.08, width - 0.14))
    water.stretch_to_fit_height(water_h)
    water.set_fill(WATER, opacity=0.92 if ratio > 0.01 else 0.0)
    water.set_stroke(WATER_DEEP, width=0)
    water.move_to(body.get_bottom() + UP * (0.07 + water_h / 2.0))
    water.vf_ratio = ratio
    jug.vf_fill = ratio


def _jug(
    width: float,
    height: float,
    fill: float,
    write: Any,
    name: str,
    words: dict[str, str],
    brim: bool = True,
) -> Any:
    from manim import Line, RoundedRectangle, VGroup

    body = RoundedRectangle(
        width=width,
        height=height,
        corner_radius=0.08,
        color=NAVY,
        stroke_width=5,
        fill_color=GLASS,
        fill_opacity=1,
    )
    _round_outline(body)
    water = _water_rect(width, height, fill)
    water.move_to(body.get_bottom() + UP * (0.07 + float(water.height) / 2.0))
    brim_line = Line(
        body.get_left() + RIGHT * 0.06 + UP * (height / 2.0 - 0.08),
        body.get_right() + LEFT * 0.06 + UP * (height / 2.0 - 0.08),
        color=GOLD,
        stroke_width=5,
    )
    if not brim:
        brim_line.set_opacity(0)
    tag = _label(name or " ", write, 52 if _portrait() else 48)
    tag.next_to(body, DOWN, buff=0.12)
    if not name:
        tag.set_opacity(0)
        tag.next_to(body, DOWN, buff=0.02)
        tag.scale(0.01)
    # Water sits on the glass fill so the level stays visible.
    group = VGroup(body, water, brim_line, tag)
    group.vf_body = body
    group.vf_water = water
    group.vf_brim = brim_line
    group.vf_tag = tag
    group.vf_fill = max(0.0, min(1.0, float(fill)))
    group.vf_words = words
    return group


def _cup_icon(size: float, write: Any, fill: float = 1.0) -> Any:
    cup = _jug(size, size * 0.92, fill, write, "", {"ml": "mL"}, brim=True)
    cup.vf_tag.set_opacity(0)
    return cup


def _cup_row(count: int, size: float, write: Any, fill: float = 1.0) -> Any:
    from manim import VGroup

    cups = [_cup_icon(size, write, fill) for _ in range(max(0, count))]
    if not cups:
        return VGroup()
    row = VGroup(*cups)
    if _portrait() and count > 3:
        top = VGroup(*cups[:3]).arrange(RIGHT, buff=0.1)
        bottom = VGroup(*cups[3:]).arrange(RIGHT, buff=0.1)
        row = VGroup(top, bottom).arrange(DOWN, buff=0.1)
    else:
        row.arrange(RIGHT, buff=0.1)
    row.vf_cups = cups
    return row


def _pair_layout(left: Any, right: Any) -> Any:
    from manim import VGroup

    if _portrait():
        return VGroup(left, right).arrange(DOWN, buff=0.28)
    return VGroup(left, right).arrange(RIGHT, buff=0.55)


def meaning_full_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    portrait = _portrait()
    full_ml = int(labels.get("full_ml") or 400)
    now_ml = int(labels.get("now_ml") or 50)
    jug = _jug(1.55 if not portrait else 1.7, 2.35 if not portrait else 2.55, 1.0, write, words["capacity"], words)
    brim_chip = _chip(f"{words['brim']}  {_ml_text(full_ml, words)}", write, CREAM, 40)
    brim_chip.next_to(jug.vf_body, UP, buff=0.14)
    now_chip = _chip(f"{words['now']}  {_ml_text(now_ml, words)}", write, SPAN, 40)
    cap_chip = _chip(f"{words['capacity']}  {_ml_text(full_ml, words)}", write, GOLD, 42)
    notes = VGroup(now_chip, cap_chip).arrange(DOWN, buff=0.12)
    if portrait:
        notes.next_to(jug, DOWN, buff=0.18)
        group = VGroup(brim_chip, jug, notes)
    else:
        notes.next_to(jug, RIGHT, buff=0.36)
        group = VGroup(brim_chip, jug, notes)
    board = _fresh(group)
    board.vf_jug = jug
    board.vf_later = [now_chip]
    board.vf_last = [cap_chip]
    board.vf_labels = [brim_chip.vf_label, now_chip.vf_label, cap_chip.vf_label, jug.vf_tag]
    board.vf_waters = [jug]
    board.vf_fills = [(jug, now_ml / float(full_ml))]
    board.vf_start_fills = [(jug, 1.0)]
    return board


def meaning_shape_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    portrait = _portrait()
    tall = _jug(0.92 if not portrait else 0.92, 2.05 if not portrait else 1.55, 0.72, write, words["a"], words)
    wide = _jug(1.85 if not portrait else 1.85, 1.15 if not portrait else 0.92, 0.72, write, words["b"], words)
    cue_size = 48 if portrait else 42
    tall_cue = _chip(f"{words['tall']} · {words['narrow']}", write, CARD, cue_size)
    wide_cue = _chip(f"{words['short']} · {words['wide']}", write, CARD, cue_size)
    tall_cue.next_to(tall.vf_body, UP, buff=0.12)
    wide_cue.next_to(wide.vf_body, UP, buff=0.12)
    left = VGroup(tall_cue, tall)
    right = VGroup(wide_cue, wide)
    pair = _pair_layout(left, right)
    ask = _chip(words["must_more"], write, CREAM, 50 if portrait else 44)
    verdict = _chip(words["no"], write, GOLD, 52 if portrait else 48)
    note = _chip(words["height_unreliable"], write, SPAN, 48 if portrait else 42)
    footer = VGroup(ask, verdict, note).arrange(DOWN, buff=0.1)
    footer.next_to(pair, DOWN, buff=0.18)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [tall_cue, wide_cue, note]
    board.vf_last = [ask, verdict]
    board.vf_labels = [
        tall_cue.vf_label, wide_cue.vf_label, note.vf_label,
        ask.vf_label, verdict.vf_label, tall.vf_tag, wide.vf_tag,
    ]
    return board


def _pour_fills(outcome: str) -> tuple[float, float, float, float]:
    """Start A, start B, end A, end B."""
    if outcome == "space":
        return 1.0, 0.0, 0.0, 0.62
    if outcome == "equal":
        return 1.0, 0.0, 0.0, 1.0
    if outcome == "leftover":
        return 1.0, 0.0, 0.38, 1.0
    return 0.42, 0.36, 0.42, 0.36


def pour_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    portrait = _portrait()
    outcome = str(labels.get("outcome") or "space")
    start_a, start_b, end_fill_a, end_fill_b = _pour_fills(outcome)
    jug_a = _jug(1.35 if not portrait else 1.45, 2.05 if not portrait else 1.85, start_a, write, words["a"], words)
    jug_b = _jug(1.55 if not portrait else 1.65, 2.25 if not portrait else 2.05, start_b, write, words["b"], words)
    pair = _pair_layout(jug_a, jug_b)
    start_note = words["partly"] if outcome == "unfair" else words["full"]
    start_b_note = words["not_empty"] if outcome == "unfair" else words["empty"]
    chip_a = _chip(f"A  {start_note}", write, CARD, 42)
    chip_b = _chip(f"B  {start_b_note}", write, CARD, 42)
    starts = VGroup(chip_a, chip_b).arrange(RIGHT if not portrait else DOWN, buff=0.12)
    starts.next_to(pair, UP, buff=0.14)
    if outcome == "space":
        end_a, end_b_note = words["empty"], words["space_left"]
        mid = _chip(words["space"], write, SPAN, 40)
        verdict = _chip(words["b_greater"], write, GOLD, 42)
    elif outcome == "equal":
        end_a, end_b_note = words["empty"], words["full"]
        mid = _chip(words["equal"], write, SPAN, 40)
        verdict = _chip(words["same_cap"], write, GOLD, 42)
    elif outcome == "leftover":
        end_a, end_b_note = words["water_left"], words["full"]
        mid = _chip(words["leftover"], write, SPAN, 40)
        verdict = _chip(words["a_greater"], write, GOLD, 42)
    else:
        end_a, end_b_note = words["partly"], words["not_empty"]
        mid = _chip(words["unfair"], write, SPAN, 40)
        verdict = _chip(words["start_again"], write, GOLD, 42)
    ends = None
    spill = None
    if outcome != "unfair":
        end_chip_a = _chip(f"A  {end_a}", write, CARD, 42)
        end_chip_b = _chip(f"B  {end_b_note}", write, CARD, 42)
        ends = VGroup(end_chip_a, end_chip_b).arrange(RIGHT if not portrait else DOWN, buff=0.12)
        ends.move_to(starts)
    else:
        from manim import Ellipse

        puddle = Ellipse(
            width=0.72, height=0.22, color=WATER_DEEP, stroke_width=2,
            fill_color=WATER, fill_opacity=0.9,
        )
        spill_chip = _chip(words["spill"], write, SPAN, 40)
        spill = VGroup(puddle, spill_chip).arrange(RIGHT, buff=0.12)
    footer_parts = [spill, mid, verdict] if spill is not None else [mid, verdict]
    footer = VGroup(*footer_parts).arrange(DOWN, buff=0.1)
    footer.next_to(pair, DOWN, buff=0.16)
    pieces = [starts, pair, footer]
    if ends is not None:
        pieces.append(ends)
    group = VGroup(*pieces)
    board = _fresh(group)
    board.vf_jug_a = jug_a
    board.vf_jug_b = jug_b
    if ends is not None:
        board.vf_hide = [starts]
        board.vf_later = [ends, mid]
        board.vf_labels = [
            end_chip_a.vf_label, end_chip_b.vf_label, mid.vf_label, verdict.vf_label,
            jug_a.vf_tag, jug_b.vf_tag,
        ]
        board.vf_fills = [(jug_a, end_fill_a), (jug_b, end_fill_b)]
    else:
        board.vf_later = [mid, spill_chip]
        board.vf_labels = [
            chip_a.vf_label, chip_b.vf_label, mid.vf_label, verdict.vf_label,
            spill_chip.vf_label, jug_a.vf_tag, jug_b.vf_tag,
        ]
        board.vf_fills = []
    board.vf_waters = [jug_a, jug_b]
    board.vf_start_fills = [(jug_a, start_a), (jug_b, start_b)]
    return board


def cups_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    portrait = _portrait()
    a_cups = int(labels.get("a_cups") or 3)
    b_cups = int(labels.get("b_cups") or 5)
    same = bool(labels.get("same"))
    jug_a = _jug(1.15 if not portrait else 1.25, 1.55 if not portrait else 1.4, 1.0, write, words["a"], words)
    jug_b = _jug(1.35 if not portrait else 1.45, 1.75 if not portrait else 1.55, 1.0, write, words["b"], words)
    pair = _pair_layout(jug_a, jug_b)
    size_a = 0.56 if same else 0.70
    size_b = 0.56 if same else 0.40
    row_a = _cup_row(a_cups, size_a, write, 1.0)
    row_b = _cup_row(b_cups, size_b, write, 1.0)
    count_a = _chip(f"A  {a_cups}  {words['cupfuls']}", write, CARD, 38)
    count_b = _chip(f"B  {b_cups}  {words['cupfuls']}", write, CARD, 38)
    block_a = VGroup(count_a, row_a).arrange(DOWN, buff=0.1)
    block_b = VGroup(count_b, row_b).arrange(DOWN, buff=0.1)
    cups = _pair_layout(block_a, block_b)
    cups.next_to(pair, DOWN, buff=0.16)
    note = _chip(words["same_cup"] if same else words["diff_cup"], write, CREAM, 38)
    if same:
        if b_cups > a_cups:
            verdict_text = f"B  ({b_cups} > {a_cups})" if label_lang_safe(labels) == "en" else words["b_greater"]
        elif a_cups > b_cups:
            verdict_text = f"A  ({a_cups} > {b_cups})" if label_lang_safe(labels) == "en" else words["a_greater"]
        else:
            verdict_text = words["same_cap"]
        verdict = _chip(verdict_text, write, GOLD, 42)
    else:
        verdict = _chip(words["unknown"], write, GOLD, 42)
    footer = VGroup(note, verdict).arrange(DOWN, buff=0.1)
    footer.next_to(cups, DOWN, buff=0.14)
    group = VGroup(pair, cups, footer)
    board = _fresh(group)
    board.vf_later = [cups, note]
    board.vf_last = [verdict]
    labels_mobs = [
        count_a.vf_label, count_b.vf_label, note.vf_label, verdict.vf_label,
        jug_a.vf_tag, jug_b.vf_tag,
    ]
    board.vf_labels = labels_mobs
    return board


def label_lang_safe(labels: dict[str, Any]) -> str:
    code = str(labels.get("lang") or "en")
    return code if code in {"en", "zh", "zh_hk"} else "en"


def _l_text(amount: int, words: dict[str, str]) -> str:
    unit = words["litre"]
    if unit == "litre":
        return f"{amount} L"
    return f"{amount}{unit}"


def _mixed_text(litres: int, ml: int, words: dict[str, str]) -> str:
    if words["litre"] == "litre":
        return f"{litres} L {ml} mL"
    return f"{litres}{words['litre']}{ml}{words['milli']}"


def _portion_chip(write: Any, words: dict[str, str], size: int = 40) -> Any:
    # The header already names 100 mL. Short chips keep ten portions readable.
    del words
    return _chip("100", write, SPAN, size)


def _portion_grid(write: Any, words: dict[str, str]) -> Any:
    from manim import VGroup

    chips = [_portion_chip(write, words, 40) for _ in range(10)]
    top = VGroup(*chips[:5]).arrange(RIGHT, buff=0.08)
    bottom = VGroup(*chips[5:]).arrange(RIGHT, buff=0.08)
    grid = VGroup(top, bottom).arrange(DOWN, buff=0.08)
    grid.vf_chips = chips
    return grid


def _eye_mark(write: Any, words: dict[str, str]) -> Any:
    from manim import Circle, Line, VGroup

    white = Circle(radius=0.16, color=NAVY, stroke_width=4, fill_color=CREAM, fill_opacity=1)
    pupil = Circle(radius=0.06, color=NAVY, stroke_width=0, fill_color=NAVY, fill_opacity=1)
    pupil.move_to(white)
    sight = Line(white.get_right(), white.get_right() + RIGHT * 0.42, color=GOLD, stroke_width=5)
    eye = VGroup(white, pupil, sight)
    tag = _chip(words["eye"], write, GOLD, 40)
    if _portrait():
        tag.next_to(eye, RIGHT, buff=0.08)
    else:
        tag.next_to(eye, DOWN, buff=0.08)
    group = VGroup(eye, tag)
    group.vf_tag = tag
    return group


def _measure_cup(max_ml: int, step_ml: int, water_ml: int, write: Any, words: dict[str, str]) -> Any:
    from manim import Line, VGroup

    portrait = _portrait()
    width = 1.25 if not portrait else 1.35
    height = 2.7 if not portrait else 2.45
    fill = 0.0 if max_ml <= 0 else max(0.0, min(1.0, float(water_ml) / float(max_ml)))
    jug = _jug(width, height, fill, write, "", words, brim=False)
    body = jug.vf_body
    ticks = VGroup()
    labels: list[Any] = []
    steps = max(1, int(max_ml // max(1, step_ml)))
    water_tick = None
    pending: list[tuple[int, float, Any, Any]] = []
    for index in range(steps + 1):
        value = index * step_ml
        y = body.get_bottom()[1] + 0.08 + (height - 0.16) * (value / float(max_ml))
        major = value in {0, max_ml} or value == max_ml // 2 or value == water_ml
        tick = Line(
            body.get_left() + RIGHT * 0.02 + UP * (y - body.get_center()[1]),
            body.get_left() + RIGHT * (0.22 if major else 0.12) + UP * (y - body.get_center()[1]),
            color=GOLD if value == water_ml else NAVY,
            stroke_width=5 if major else 3,
        )
        ticks.add(tick)
        if major:
            mark = _label(str(value), write, 40)
            mark.next_to(tick, LEFT, buff=0.06)
            pending.append((value, y, mark, tick))
        if value == water_ml:
            water_tick = tick
    rank = {water_ml: 0, max_ml: 1, 0: 2}
    kept_y: list[float] = []
    for _value, y, mark, _tick in sorted(pending, key=lambda row: rank.get(row[0], 3)):
        if any(abs(y - other) < 0.46 for other in kept_y):
            continue
        kept_y.append(y)
        labels.append(mark)
        ticks.add(mark)
    water_line = Line(
        body.get_left() + RIGHT * 0.08,
        body.get_right() + LEFT * 0.08,
        color=GOLD,
        stroke_width=5,
    )
    water_y = body.get_bottom()[1] + 0.07 + (height - 0.14) * fill
    water_line.move_to([body.get_center()[0], water_y, 0])
    group = VGroup(jug, ticks, water_line)
    group.vf_jug = jug
    group.vf_ticks = ticks
    group.vf_water_line = water_line
    group.vf_tick_labels = labels
    group.vf_water_tick = water_tick
    return group


def litres_symbol_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    portrait = _portrait()
    litre = _chip("L", write, GOLD, 56 if portrait else 52)
    litre_name = _chip(words["litre"], write, CARD, 42)
    milli = _chip("mL", write, GOLD, 56 if portrait else 52)
    milli_name = _chip(words["milli"], write, CARD, 42)
    left = VGroup(litre, litre_name).arrange(DOWN, buff=0.08)
    right = VGroup(milli, milli_name).arrange(DOWN, buff=0.08)
    if portrait:
        pair = VGroup(left, right).arrange(DOWN, buff=0.12)
    else:
        pair = VGroup(left, right).arrange(RIGHT, buff=0.55)
    also = _chip(words["also_used"], write, CREAM, 42)
    prefer = _chip(words["prefer_l"], write, SPAN, 42)
    units = _chip(words["units_not_names"], write, GOLD, 42)
    names = _chip(words["names_ml"], write, SPAN, 42)
    if portrait:
        footer = VGroup(also, prefer, names, units).arrange(DOWN, buff=0.08)
    else:
        footer = VGroup(
            VGroup(also, prefer).arrange(RIGHT, buff=0.12),
            VGroup(names, units).arrange(RIGHT, buff=0.12),
        ).arrange(DOWN, buff=0.1)
    footer.next_to(pair, DOWN, buff=0.14)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [also, prefer, names]
    board.vf_last = [units]
    board.vf_labels = [
        litre.vf_label, litre_name.vf_label, milli.vf_label, milli_name.vf_label,
        also.vf_label, prefer.vf_label, names.vf_label, units.vf_label,
    ]
    return board


def litres_portions_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    portrait = _portrait()
    jug = _jug(1.15 if not portrait else 1.25, 1.7 if not portrait else 1.55, 1.0, write, words["fill_litre"], words)
    one = _chip(_l_text(1, words), write, GOLD, 42)
    one.next_to(jug.vf_body, UP, buff=0.1)
    grid = _portion_grid(write, words)
    ten = _chip(words["portions"], write, CARD, 40)
    block = VGroup(ten, grid).arrange(DOWN, buff=0.08)
    if portrait:
        block.next_to(VGroup(one, jug), DOWN, buff=0.12)
        core = VGroup(one, jug, block)
    else:
        block.next_to(jug, RIGHT, buff=0.24)
        core = VGroup(one, jug, block)
    eq = _chip(f"{_ml_text(1000, words)} = {_l_text(1, words)}", write, GOLD, 42)
    note = _chip(words["not_size"], write, CREAM, 40)
    footer = VGroup(eq, note).arrange(RIGHT if not portrait else DOWN, buff=0.1)
    footer.next_to(core, DOWN, buff=0.12)
    group = VGroup(core, footer)
    board = _fresh(group)
    board.vf_later = [grid, ten]
    board.vf_last = [eq, note]
    board.vf_labels = [one.vf_label, jug.vf_tag, ten.vf_label, eq.vf_label, note.vf_label]
    board.vf_labels.extend(chip.vf_label for chip in grid.vf_chips)
    return board


def litres_convert_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    litres = int(labels.get("litres") or 2)
    total = litres * 1000
    start = _chip(_l_text(litres, words), write, CARD, 48)
    times = _chip(f"{litres} × {_ml_text(1000, words)}", write, SPAN, 42)
    result = _chip(_ml_text(total, words), write, GOLD, 48)
    eq = _chip(f"{_l_text(litres, words)} = {_ml_text(total, words)}", write, GOLD, 42)
    note = _chip(words["not_size"], write, CREAM, 40)
    row = VGroup(start, times, result).arrange(DOWN if _portrait() else RIGHT, buff=0.16)
    footer = VGroup(eq, note).arrange(DOWN, buff=0.1)
    footer.next_to(row, DOWN, buff=0.16)
    group = VGroup(row, footer)
    board = _fresh(group)
    board.vf_later = [times]
    board.vf_last = [result, eq, note]
    board.vf_labels = [start.vf_label, times.vf_label, result.vf_label, eq.vf_label, note.vf_label]
    return board


def litres_board(labels: dict[str, Any], write: Any) -> Any:
    part = str(labels.get("part") or "").strip()
    if part == "portions":
        return litres_portions_board(labels, write)
    if part == "convert":
        return litres_convert_board(labels, write)
    return litres_symbol_board(labels, write)


def scale_eye_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import Line, VGroup

    _bind()
    words = _words(labels)
    portrait = _portrait()
    max_ml = int(labels.get("max_ml") or 200)
    step_ml = int(labels.get("step_ml") or 20)
    water_ml = int(labels.get("water_ml") or 20)
    cup = _measure_cup(max_ml, step_ml, water_ml, write, words)
    table = Line(LEFT * 1.3, RIGHT * 1.3, color=NAVY, stroke_width=6)
    table.next_to(cup, DOWN, buff=0.08)
    level = _chip(words["level"], write, CARD, 40)
    level.next_to(table, DOWN, buff=0.08)
    eye = _eye_mark(write, words)
    water_y = float(cup.vf_water_line.get_center()[1])
    eye.next_to(cup, RIGHT, buff=0.16 if portrait else 0.22)
    eye.shift(UP * (water_y - float(eye.get_center()[1])))
    core = VGroup(cup, table, eye, level)
    interval = _chip(f"{words['interval']}  {_ml_text(step_ml, words)}", write, SPAN, 40)
    above = _chip(words["from_above"], write, CREAM, 40)
    footer = VGroup(interval, above).arrange(DOWN, buff=0.08)
    footer.next_to(core, DOWN, buff=0.12)
    group = VGroup(core, footer)
    board = _fresh(group)
    board.vf_later = [eye, interval]
    board.vf_last = [above]
    board.vf_labels = [eye.vf_tag.vf_label, level.vf_label, interval.vf_label, above.vf_label]
    board.vf_labels.extend(cup.vf_tick_labels)
    return board


def scale_read_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    portrait = _portrait()
    max_ml = int(labels.get("max_ml") or 200)
    step_ml = int(labels.get("step_ml") or 20)
    water_ml = int(labels.get("water_ml") or 20)
    cup = _measure_cup(max_ml, step_ml, water_ml, write, words)
    interval = _chip(f"{words['interval']}  {_ml_text(step_ml, words)}", write, SPAN, 40)
    reading = _chip(_ml_text(water_ml, words), write, GOLD, 46)
    water_note = _chip(words["water_amt"], write, CARD, 40)
    fill_note = _chip(words["fill_first"], write, CREAM, 40)
    notes = VGroup(interval, reading, water_note, fill_note).arrange(DOWN, buff=0.08)
    if portrait:
        notes.next_to(cup, DOWN, buff=0.12)
        group = VGroup(cup, notes)
    else:
        notes.next_to(cup, RIGHT, buff=0.28)
        group = VGroup(cup, notes)
    board = _fresh(group)
    board.vf_later = [interval, water_note]
    board.vf_last = [reading, fill_note]
    board.vf_labels = [
        interval.vf_label, reading.vf_label, water_note.vf_label, fill_note.vf_label,
    ]
    board.vf_labels.extend(cup.vf_tick_labels)
    return board


def scale_capacity_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    portrait = _portrait()
    max_ml = int(labels.get("max_ml") or 200)
    step_ml = int(labels.get("step_ml") or 20)
    water_ml = int(labels.get("water_ml") or 20)
    cup = _measure_cup(max_ml, step_ml, water_ml, write, words)
    target = _jug(1.15 if not portrait else 1.25, 1.55 if not portrait else 1.4, 1.0, write, words["capacity"], words)
    pair = _pair_layout(cup, target)
    water_note = _chip(words["water_amt"], write, CARD, 40)
    fill_note = _chip(words["fill_first"], write, GOLD, 40)
    footer = VGroup(water_note, fill_note).arrange(DOWN, buff=0.1)
    footer.next_to(pair, DOWN, buff=0.14)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [target, water_note]
    board.vf_last = [fill_note]
    board.vf_labels = [water_note.vf_label, fill_note.vf_label, target.vf_tag]
    board.vf_labels.extend(cup.vf_tick_labels)
    return board


def scale_board(labels: dict[str, Any], write: Any) -> Any:
    part = str(labels.get("part") or "read").strip() or "read"
    if part == "eye":
        return scale_eye_board(labels, write)
    if part == "capacity":
        return scale_capacity_board(labels, write)
    return scale_read_board(labels, write)


def records_unit_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    cup = _chip(f"{words['small_cup']}  {_ml_text(200, words)}", write, CARD, 40)
    bucket_ask = _chip(f"{words['large_bucket']}  8 __", write, CREAM, 40)
    bucket = _chip(f"{words['large_bucket']}  {_l_text(8, words)}", write, GOLD, 40)
    example = _chip(words["example"], write, SPAN, 40)
    keep = _chip(words["keep_est"], write, CARD, 40)
    choose = _chip(words["choose_unit"], write, GOLD, 40)
    pair = VGroup(cup, bucket_ask).arrange(DOWN if _portrait() else RIGHT, buff=0.14)
    footer = VGroup(example, keep, choose, bucket).arrange(DOWN, buff=0.1)
    footer.next_to(pair, DOWN, buff=0.16)
    group = VGroup(pair, footer)
    board = _fresh(group)
    board.vf_later = [example, keep]
    board.vf_last = [choose, bucket]
    board.vf_hide = [bucket_ask]
    board.vf_labels = [
        cup.vf_label, bucket_ask.vf_label, bucket.vf_label,
        example.vf_label, keep.vf_label, choose.vf_label,
    ]
    return board


def records_mixed_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    litres = int(labels.get("litres") or 1)
    ml = int(labels.get("ml") or 0)
    total = litres * 1000 + ml
    start = _chip(_mixed_text(litres, ml, words), write, CARD, 42)
    split = _chip(f"{litres * 1000} + {ml} = {total}", write, SPAN, 42)
    result = _chip(_ml_text(total, words), write, GOLD, 46)
    row = VGroup(start, split, result).arrange(DOWN, buff=0.12)
    board = _fresh(row)
    board.vf_later = [split]
    board.vf_last = [result]
    board.vf_labels = [start.vf_label, split.vf_label, result.vf_label]
    return board


def records_board(labels: dict[str, Any], write: Any) -> Any:
    part = str(labels.get("part") or "").strip()
    if part == "mixed":
        return records_mixed_board(labels, write)
    return records_unit_board(labels, write)


def capacity_board(labels: dict[str, Any], write: Any) -> Any:
    mode = str(labels.get("mode") or "").strip()
    if mode == "meaning":
        part = str(labels.get("part") or "").strip()
        if part == "shape":
            return meaning_shape_board(labels, write)
        return meaning_full_board(labels, write)
    if mode == "pour":
        return pour_board(labels, write)
    if mode == "litres":
        return litres_board(labels, write)
    if mode == "scale":
        return scale_board(labels, write)
    if mode == "records":
        return records_board(labels, write)
    return cups_board(labels, write)


def capacity_cue(picture: tuple, write: Any, lang: str = "en") -> Any:
    """Small takeaway drawing for one capacity cue."""
    from manim import VGroup

    _bind()
    words = _copy(lang)
    mode = picture[1] if len(picture) > 1 else "meaning"
    if mode == "meaning":
        part = picture[2] if len(picture) > 2 else "full"
        if part == "shape":
            tall = _jug(0.42, 1.05, 0.7, write, words["a"], words)
            wide = _jug(0.82, 0.58, 0.7, write, words["b"], words)
            pair = VGroup(tall, wide).arrange(RIGHT, buff=0.16)
            verdict = _chip(words["no"], write, GOLD, 36)
            verdict.next_to(pair, DOWN, buff=0.08)
            return VGroup(pair, verdict)
        full_ml = int(picture[3]) if len(picture) > 3 else 400
        now_ml = int(picture[4]) if len(picture) > 4 else 50
        jug = _jug(0.62, 1.05, now_ml / float(full_ml), write, words["capacity"], words)
        chip = _chip(_ml_text(full_ml, words), write, GOLD, 36)
        chip.next_to(jug, RIGHT, buff=0.1)
        return VGroup(jug, chip)
    if mode == "pour":
        outcome = picture[2] if len(picture) > 2 else "space"
        _start_a, _start_b, end_a, end_b = _pour_fills(str(outcome))
        jug_a = _jug(0.48, 0.92, end_a, write, words["a"], words)
        jug_b = _jug(0.56, 1.02, end_b, write, words["b"], words)
        pair = VGroup(jug_a, jug_b).arrange(RIGHT, buff=0.16)
        if outcome == "space":
            text = words["b_greater"]
        elif outcome == "equal":
            text = words["same_cap"]
        elif outcome == "leftover":
            text = words["a_greater"]
        else:
            text = words["unfair"]
        verdict = _chip(text, write, GOLD, 32)
        verdict.next_to(pair, DOWN, buff=0.08)
        return VGroup(pair, verdict)
    if mode == "litres":
        part = picture[2] if len(picture) > 2 else "symbol"
        if part == "convert":
            litres = int(picture[3]) if len(picture) > 3 else 2
            chip = _chip(f"{_l_text(litres, words)} = {_ml_text(litres * 1000, words)}", write, GOLD, 32)
            note = _chip(words["not_size"], write, CREAM, 26)
            note.next_to(chip, DOWN, buff=0.06)
            return VGroup(chip, note)
        if part == "portions":
            chip = _chip(f"{_ml_text(1000, words)} = {_l_text(1, words)}", write, GOLD, 32)
            note = _chip(words["not_size"], write, CREAM, 26)
            note.next_to(chip, DOWN, buff=0.06)
            return VGroup(chip, note)
        left = _chip("L", write, GOLD, 36)
        right = _chip("mL", write, GOLD, 36)
        pair = VGroup(left, right).arrange(RIGHT, buff=0.12)
        note = _chip(words["units_not_names"], write, CREAM, 26)
        note.next_to(pair, DOWN, buff=0.06)
        return VGroup(pair, note)
    if mode == "scale":
        part = picture[2] if len(picture) > 2 else "read"
        water_ml = int(picture[5]) if len(picture) > 5 else 20
        step_ml = int(picture[4]) if len(picture) > 4 else 20
        chip = _chip(_ml_text(water_ml, words), write, GOLD, 34)
        note = _chip(
            words["eye"] if part == "eye" else (
                words["fill_first"] if part == "capacity" else f"{words['interval']} {_ml_text(step_ml, words)}"
            ),
            write, CREAM, 26,
        )
        note.next_to(chip, DOWN, buff=0.06)
        return VGroup(chip, note)
    if mode == "records":
        part = picture[2] if len(picture) > 2 else "unit"
        if part == "mixed":
            litres = int(picture[3]) if len(picture) > 3 else 1
            ml = int(picture[4]) if len(picture) > 4 else 30
            chip = _chip(_ml_text(litres * 1000 + ml, words), write, GOLD, 34)
            note = _chip(_mixed_text(litres, ml, words), write, CARD, 26)
            note.next_to(chip, DOWN, buff=0.06)
            return VGroup(chip, note)
        chip = _chip(_l_text(8, words), write, GOLD, 34)
        note = _chip(words["example"], write, CREAM, 26)
        note.next_to(chip, DOWN, buff=0.06)
        return VGroup(chip, note)
    a_cups = int(picture[2]) if len(picture) > 2 else 3
    b_cups = int(picture[3]) if len(picture) > 3 else 5
    same = bool(picture[4]) if len(picture) > 4 else False
    left = _chip(f"A {a_cups}", write, CARD, 34)
    right = _chip(f"B {b_cups}", write, CARD, 34)
    pair = VGroup(left, right).arrange(RIGHT, buff=0.12)
    if same:
        text = words["b_greater"] if b_cups > a_cups else (
            words["a_greater"] if a_cups > b_cups else words["same_cap"]
        )
    else:
        text = words["unknown"]
    verdict = _chip(text, write, GOLD, 32)
    verdict.next_to(pair, DOWN, buff=0.08)
    note = _chip(words["same_cup"] if same else words["diff_cup"], write, CREAM, 28)
    note.next_to(verdict, DOWN, buff=0.06)
    return VGroup(pair, verdict, note)
