"""Second, timing, and a.m./p.m. finishing-time pictures.

Manim is imported only when a picture is built. Existing day_time pictures
never call this module. An illustrated dial is not a real calibrated clock.
"""

from __future__ import annotations

import math
from typing import Any

from shape_draw import CREAM, GOLD, GREEN, NAVY, _round_outline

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
            "s": "s",
            "second": "秒",
            "min": "min",
            "minute": "分钟",
            "hour": "hour",
            "hour_word": "小时",
            "zero": "0",
            "start": "开始",
            "intervals": "数间隔",
            "not_clock": "示意图，不是真正的一秒时钟",
            "sixty": "60秒 = 1分钟",
            "one_turn": "转一圈 = 1分钟",
            "agree": "约定开始和结束",
            "late": "活动开始后才按表",
            "no": "否",
            "estimate": "先估计",
            "keep": "保留原估计",
            "record": "记下读数",
            "tenths": "屏幕十分之一秒不保证精度",
            "example": "例子",
            "shorter": "较短",
            "action_a": "活动A",
            "action_b": "活动B",
            "am": "上午",
            "pm": "下午",
            "not_time": "不是钟面时间",
            "sixty_min": "60分钟 = 1小时",
        }
    if code == "zh_hk":
        return {
            "s": "s",
            "second": "秒",
            "min": "min",
            "minute": "分鐘",
            "hour": "hour",
            "hour_word": "小時",
            "zero": "0",
            "start": "開始",
            "intervals": "數間隔",
            "not_clock": "示意圖，唔係真正嘅一秒時鐘",
            "sixty": "60秒 = 1分鐘",
            "one_turn": "轉一圈 = 1分鐘",
            "agree": "約定開始同結束",
            "late": "活動開始後先撳錶",
            "no": "唔係",
            "estimate": "先估計",
            "keep": "保留原估計",
            "record": "記低讀數",
            "tenths": "畫面十分之一秒唔保證精度",
            "example": "例子",
            "shorter": "較短",
            "action_a": "活動A",
            "action_b": "活動B",
            "am": "上午",
            "pm": "下午",
            "not_time": "唔係鐘面時間",
            "sixty_min": "60分鐘 = 1小時",
        }
    return {
        "s": "s",
        "second": "Second",
        "min": "min",
        "minute": "Minute",
        "hour": "hour",
        "hour_word": "Hour",
        "zero": "0",
        "start": "Start",
        "intervals": "Count intervals",
        "not_clock": "A model, not a real one-second clock",
        "sixty": "60 seconds = 1 minute",
        "one_turn": "One full turn = 1 minute",
        "agree": "Agree start and finish",
        "late": "Stopwatch started after the activity began",
        "no": "No",
        "estimate": "Estimate first",
        "keep": "Keep that estimate",
        "record": "Record the reading",
        "tenths": "Screen tenths do not guarantee accuracy",
        "example": "Example",
        "shorter": "Shorter",
        "action_a": "Action A",
        "action_b": "Action B",
        "am": "a.m.",
        "pm": "p.m.",
        "not_time": "Not a clock time",
        "sixty_min": "60 minutes = 1 hour",
    }


def _words(labels: dict[str, Any]) -> dict[str, str]:
    return _copy(str(labels.get("lang") or "en"))


def _wrap(text: str, width: int) -> str:
    raw = str(text)
    if len(raw) <= width or "\n" in raw:
        return raw
    if " " in raw:
        words = raw.split()
        lines: list[str] = []
        current = ""
        for word in words:
            trial = word if not current else f"{current} {word}"
            if len(trial) <= width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return "\n".join(lines)
    mid = max(1, (len(raw) + 1) // 2)
    return raw[:mid] + "\n" + raw[mid:]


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


def _pointer(down: bool = False) -> Any:
    from manim import Triangle

    tri = Triangle(color=GREEN, stroke_width=0, fill_color=GREEN, fill_opacity=1)
    tri.scale(0.16)
    tri.rotate(-math.pi / 2)
    if down:
        tri.rotate(-math.pi / 2)
    return tri


def _outline(target: Any, width: float = 5, buff: float = 0.08) -> Any:
    from manim import SurroundingRectangle

    ring = SurroundingRectangle(target, color=GREEN, buff=buff, stroke_width=width)
    ring.set_fill(opacity=0)
    ring.vf_stroke_only = True
    return ring


def _struck(text: str, write: Any, size: int) -> Any:
    from manim import Line, VGroup

    label = write(str(text), size)
    pad = 0.08
    left = float(label.get_left()[0]) - pad
    right = float(label.get_right()[0]) + pad
    bottom = float(label.get_bottom()[1]) - pad
    top = float(label.get_top()[1]) + pad
    down = Line([left, top, 0], [right, bottom, 0], color=NAVY, stroke_width=4)
    up = Line([right, top, 0], [left, bottom, 0], color=NAVY, stroke_width=4)
    down.vf_strike = True
    up.vf_strike = True
    group = VGroup(label, down, up)
    group.vf_label = label
    return group


def _next_hour(hour: int) -> int:
    return 1 if int(hour) == 12 else int(hour) + 1


def _forward_plan(hour: int, minute: int, duration: int) -> dict[str, Any]:
    hour = int(hour)
    minute = int(minute)
    duration = int(duration)
    end_total = (hour % 12) * 60 + minute + duration
    end_h = (end_total // 60) % 12
    end_h = 12 if end_h == 0 else end_h
    end_m = end_total % 60
    plan: dict[str, Any] = {"end_h": end_h, "end_m": end_m, "kind": "same"}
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


def _clock_text(hour: int, minute: int, meridiem: str, words: dict[str, str]) -> str:
    stamp = f"{int(hour)}:{int(minute):02d}"
    tag = words["am"] if meridiem == "am" else words["pm"]
    if tag in {"上午", "下午"}:
        return f"{tag}{stamp}"
    return f"{stamp} {tag}"


def _seconds_text(number: int, words: dict[str, str]) -> str:
    if words["second"] == "Second":
        return f"{int(number)} s"
    return f"{int(number)}秒"


def _seconds_zero(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Start at 0. The next tick is 1 second. Count intervals, not the start."""
    from manim import VGroup

    words = _words(labels)
    size = 28 if cue else 48
    marks = []
    for number in range(0, 4):
        fill = GOLD if number == 0 else CARD
        marks.append(_chip(str(number), write, fill, size))
    gaps = []
    for _index in range(3):
        gaps.append(_chip("+1 s" if words["second"] == "Second" else "+1秒", write, SPAN, 22 if cue else 40))
    row_bits: list[Any] = [marks[0]]
    for gap, mark in zip(gaps, marks[1:]):
        row_bits.extend([gap, mark])
    row = VGroup(*row_bits)
    if _portrait() and not cue:
        row = VGroup(
            marks[0], gaps[0], marks[1], gaps[1], marks[2], gaps[2], marks[3],
        ).arrange(DOWN, buff=0.08)
    else:
        row.arrange(RIGHT, buff=0.1 if cue else 0.14)
    start = write(words["start"], 24 if cue else 44)
    note = write(words["intervals"], 24 if cue else 44)
    model_text = words["not_clock"]
    if _portrait() and not cue:
        model_text = _wrap(model_text, 12)
    model = write(model_text, 22 if cue else 44)
    stack = VGroup(row, start, note, model).arrange(DOWN, buff=0.22)
    board = _fresh(stack)
    board.vf_later.extend([gaps[0], marks[1], note])
    board.vf_last = [gaps[1], marks[2], gaps[2], marks[3], model]
    board.vf_marks = marks
    board.vf_start = 0
    return board


def _seconds_symbol(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    from manim import VGroup

    words = _words(labels)
    size = 28 if cue else 40
    cards = [
        _chip(f"{words['s']} = {words['second']}", write, GOLD, size),
        _chip(f"{words['min']} = {words['minute']}", write, CARD, size),
        _chip(f"{words['hour']} = {words['hour_word']}", write, CARD, size),
    ]
    row = VGroup(*cards)
    if _portrait() and not cue:
        row.arrange(DOWN, buff=0.14)
    else:
        row.arrange(RIGHT, buff=0.14)
    ring = _outline(cards[0], 4 if cue else 6)
    group = VGroup(row, ring)
    board = _fresh(group)
    board.vf_later.append(cards[0])
    board.vf_last = [ring]
    board.vf_cards = cards
    board.vf_answer = cards[0]
    return board


def _seconds_minute(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Sixty equal intervals. One full turn is one minute."""
    from manim import Circle, Line, VGroup

    words = _words(labels)
    radius = 1.15 if cue else (1.15 if _portrait() else 1.55)
    face = Circle(
        radius=radius,
        color=NAVY,
        stroke_width=5,
        fill_color=CREAM,
        fill_opacity=1,
    )
    _round_outline(face)
    ticks = []
    tick_outer = radius * 0.96
    tick_inner = radius * 0.86
    for index in range(60):
        angle = math.pi / 2 - index * (2 * math.pi / 60)
        ux, uy = math.cos(angle), math.sin(angle)
        inner = tick_inner if index % 5 else radius * 0.80
        tick = Line(
            [inner * ux, inner * uy, 0],
            [tick_outer * ux, tick_outer * uy, 0],
            color=NAVY,
            stroke_width=3 if index % 5 == 0 else 2,
        )
        ticks.append(_round_outline(tick))
    labels_n = []
    for number, index in ((0, 0), (15, 15), (30, 30), (45, 45)):
        angle = math.pi / 2 - index * (2 * math.pi / 60)
        ux, uy = math.cos(angle), math.sin(angle)
        mark = write(str(number), 20 if cue else 48)
        mark.move_to([radius * 0.62 * ux, radius * 0.62 * uy, 0])
        labels_n.append(mark)
    dial = VGroup(face, *ticks, *labels_n)
    sixty_text = words["sixty"]
    turn_text = words["one_turn"]
    model_text = words["not_clock"]
    if _portrait() and not cue:
        sixty_text = _wrap(sixty_text, 12)
        turn_text = _wrap(turn_text, 12)
        model_text = _wrap(model_text, 12)
    sixty = write(sixty_text, 26 if cue else 44)
    turn = write(turn_text, 22 if cue else 44)
    model = write(model_text, 20 if cue else 44)
    stack = VGroup(dial, sixty, turn, model).arrange(DOWN, buff=0.12)
    board = _fresh(stack)
    board.vf_later.extend([sixty, turn])
    board.vf_last = [model]
    board.vf_ticks = ticks
    board.vf_equation = sixty
    return board


def seconds_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    _bind()
    part = str(labels.get("part") or "zero")
    if part == "symbol":
        return _seconds_symbol(labels, write, cue=cue)
    if part == "minute":
        return _seconds_minute(labels, write, cue=cue)
    return _seconds_zero(labels, write, cue=cue)


def _timing_fair(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    from manim import Line, VGroup

    words = _words(labels)
    size = 26 if cue else 40
    agree = _chip(words["agree"], write, CARD, size)
    late_text = words["late"]
    if cue:
        late_text = _wrap(late_text, 14)
    elif _portrait():
        late_text = _wrap(late_text, 16)
    late = _chip(late_text, write, SPAN, size)
    verdict = _chip(words["no"], write, GOLD, 36 if cue else 48)
    if cue:
        stack = VGroup(agree, late, verdict).arrange(DOWN, buff=0.12)
        board = _fresh(stack)
        board.vf_later.append(late)
        board.vf_last = [verdict]
        board.vf_verdict = verdict
        return board
    bar = Line([-1.6, 0, 0], [1.6, 0, 0], color=NAVY, stroke_width=6)
    start_dot = write(words["start"], 40)
    start_dot.next_to(bar, UP, buff=0.1)
    start_dot.align_to(bar, LEFT)
    late_mark = write("▶", 56)
    late_mark.move_to([0.55, 0.28, 0])
    track = VGroup(start_dot, bar, late_mark)
    stack = VGroup(agree, track, late, verdict).arrange(DOWN, buff=0.18)
    board = _fresh(stack)
    board.vf_later.extend([late, late_mark])
    board.vf_last = [verdict]
    board.vf_verdict = verdict
    return board


def _timing_estimate(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    from manim import VGroup

    words = _words(labels)
    size = 26 if cue else 40
    estimate = _chip(words["estimate"], write, CARD, size)
    keep = _chip(words["keep"], write, SPAN, size)
    record = _chip(f"{words['record']}  s", write, GOLD, size)
    tenths_text = words["tenths"]
    if _portrait() and not cue:
        tenths_text = _wrap(tenths_text, 16)
    tenths = write(tenths_text, 20 if cue else 40)
    if cue:
        row = VGroup(estimate, keep, record).arrange(DOWN, buff=0.1)
    else:
        row = VGroup(estimate, keep, record).arrange(DOWN, buff=0.14)
    stack = VGroup(row, tenths).arrange(DOWN, buff=0.14)
    board = _fresh(stack)
    board.vf_later.append(keep)
    board.vf_last = [record, tenths]
    board.vf_record = record
    return board


def _timing_compare(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    from manim import VGroup

    words = _words(labels)
    a = int(labels.get("a") or 27)
    b = int(labels.get("b") or 26)
    size = 26 if cue else 40
    header = write(words["example"], 24 if cue else 36)
    card_a = _chip(f"{words['action_a']}: {_seconds_text(a, words)}", write, CARD, size)
    card_b = _chip(f"{words['action_b']}: {_seconds_text(b, words)}", write, CARD, size)
    shorter_is_b = b < a
    winner = card_b if shorter_is_b else card_a
    name = "B" if shorter_is_b else "A"
    low, high = (b, a) if shorter_is_b else (a, b)
    verdict = write(f"{name}  {words['shorter']}", 26 if cue else 40)
    inequality = write(
        f"{_seconds_text(low, words)} < {_seconds_text(high, words)}",
        24 if cue else 40,
    )
    cards = VGroup(card_a, card_b)
    if cue or (_portrait() and not cue):
        cards.arrange(DOWN, buff=0.14)
    else:
        cards.arrange(RIGHT, buff=0.32)
    stack = VGroup(header, cards, verdict, inequality).arrange(DOWN, buff=0.12)
    ring = _outline(winner, 4 if cue else 6)
    board = _fresh(VGroup(stack, ring))
    board.vf_later.extend([card_a, card_b])
    board.vf_last = [verdict, inequality, ring]
    board.vf_cards = [card_a, card_b]
    board.vf_verdict = verdict
    return board


def timing_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    _bind()
    part = str(labels.get("part") or "fair")
    if part == "estimate":
        return _timing_estimate(labels, write, cue=cue)
    if part == "compare":
        return _timing_compare(labels, write, cue=cue)
    return _timing_fair(labels, write, cue=cue)


def forward_meridiem_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Count forward with a.m. or p.m. Existing forward pictures never call this."""
    from manim import VGroup

    _bind()
    words = _words(labels)
    hour = int(labels["hour"])
    minute = int(labels["minute"])
    duration = int(labels["duration"])
    ask = str(labels.get("ask") or "finish")
    meridiem = str(labels.get("meridiem") or "am")
    plan = _forward_plan(hour, minute, duration)
    size = 28 if cue else 40
    start = _chip(_clock_text(hour, minute, meridiem, words), write, CARD, size)
    end = _chip(
        _clock_text(int(plan["end_h"]), int(plan["end_m"]), meridiem, words),
        write,
        GOLD if ask == "finish" else CARD,
        size,
    )
    lang = str(labels.get("lang") or "en")
    if lang == "zh":
        duration_text = f"{duration}分钟"
    elif lang == "zh_hk":
        duration_text = f"{duration}分鐘"
    else:
        duration_text = f"{duration} min"
    duration_chip = _chip(
        duration_text,
        write,
        GOLD if ask == "elapsed" else CARD,
        24 if cue else 36,
    )
    bits: list[Any] = [start]
    later: list[Any] = []
    last: list[Any] = [end]
    hop_labels: list[Any] = []
    if plan["kind"] == "cross":
        bridge = _chip(
            _clock_text(int(plan["bridge_h"]), int(plan["bridge_m"]), meridiem, words),
            write,
            CARD,
            size,
        )
        portrait_stack = _portrait() and not cue
        arrow_1 = _pointer(down=portrait_stack)
        arrow_2 = _pointer(down=portrait_stack)
        to_hour = write(f"+{plan['to_hour']}", 20 if cue else 36)
        rest = write(f"+{plan['rest']}", 20 if cue else 36)
        bits.extend([arrow_1, bridge, arrow_2, end])
        later.extend([arrow_1, bridge, to_hour, arrow_2, rest])
        hop_labels.extend([to_hour, rest])
        row = VGroup(*bits)
        if portrait_stack:
            row.arrange(DOWN, buff=0.18)
            to_hour.next_to(arrow_1, RIGHT, buff=0.16)
            rest.next_to(arrow_2, RIGHT, buff=0.16)
        else:
            row.arrange(RIGHT, buff=0.12)
            to_hour.next_to(arrow_1, UP, buff=0.06)
            rest.next_to(arrow_2, UP, buff=0.06)
            chip_top = max(
                float(start.get_top()[1]),
                float(bridge.get_top()[1]),
                float(end.get_top()[1]),
            )
            for hop in (to_hour, rest):
                lift = chip_top + 0.08 - float(hop.get_bottom()[1])
                if lift > 0:
                    hop.shift(UP * lift)
    else:
        portrait_stack = _portrait() and not cue
        arrow = _pointer(down=portrait_stack)
        bits.extend([arrow, end])
        later.append(arrow)
        row = VGroup(*bits)
        if portrait_stack:
            row.arrange(DOWN, buff=0.16)
        else:
            row.arrange(RIGHT, buff=0.12)
    duration_chip.next_to(row, DOWN, buff=0.14)
    extras: list[Any] = [row, duration_chip, *hop_labels]
    wrong = None
    note = None
    if ask == "finish" and plan["kind"] == "cross":
        wrong = _struck(f"{hour}:{minute + duration}", write, 24 if cue else 36)
        note = write(words["sixty_min"], 20 if cue else 36)
        wrong.next_to(duration_chip, DOWN, buff=0.1)
        note.next_to(wrong, DOWN, buff=0.08)
        extras.extend([wrong, note])
        last.extend([wrong, note])
    group = VGroup(*extras)
    board = _fresh(group)
    board.vf_later.extend(later)
    board.vf_last = last
    board.vf_plan = plan
    board.vf_wrong = wrong
    if cue and _portrait():
        board.vf_title_clearance = True
    return board
