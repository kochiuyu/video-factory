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
            "noon": "中午12时",
            "midnight": "午夜12时",
            "not_noon": "午夜12时不是中午12时",
            "later_not_start": "加在结束时间会得到更迟时刻，不是开始",
            "check_forward": "向前核对",
            "count_back": "倒数",
            "digit_gap": "只减分钟数字会算错",
            "sum_gap": "两段相加",
            "hours_unit": "小时",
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
            "noon": "中午12時",
            "midnight": "午夜12時",
            "not_noon": "午夜12時唔係中午12時",
            "later_not_start": "加喺結束時間會得到更遲時刻，唔係開始",
            "check_forward": "向前核對",
            "count_back": "倒數",
            "digit_gap": "淨係減分鐘數字會計錯",
            "sum_gap": "兩段加埋",
            "hours_unit": "小時",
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
        "noon": "12 noon",
        "midnight": "12 midnight",
        "not_noon": "12 midnight is not 12 noon",
        "later_not_start": "Adding to the finish finds a later time, not the start",
        "check_forward": "Check forward",
        "count_back": "Count back",
        "digit_gap": "Subtracting minute digits alone can fail",
        "sum_gap": "Add the two parts",
        "hours_unit": "hours",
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


def _back_plan(hour: int, minute: int, duration: int) -> dict[str, Any]:
    """Work back from a finishing time. ``hour`` and ``minute`` are the finish."""
    hour = int(hour)
    minute = int(minute)
    duration = int(duration)
    finish_total = (hour % 12) * 60 + minute
    start_total = finish_total - duration
    start_h = (start_total // 60) % 12
    start_h = 12 if start_h == 0 else start_h
    start_m = start_total % 60
    plan: dict[str, Any] = {
        "start_h": start_h,
        "start_m": start_m,
        "kind": "same",
        "finish_h": hour,
        "finish_m": minute,
    }
    if duration == 60:
        plan["kind"] = "hour"
        return plan
    if minute == 0 and duration > 0:
        plan["kind"] = "cross"
        plan["bridge_h"] = hour
        plan["bridge_m"] = 0
        plan["to_hour"] = 0
        plan["rest"] = duration
        plan["start_h"] = start_h
        plan["start_m"] = start_m
        return plan
    if minute != 0 and duration > minute:
        plan["kind"] = "cross"
        plan["bridge_h"] = hour
        plan["bridge_m"] = 0
        plan["to_hour"] = minute
        plan["rest"] = duration - minute
    return plan


def _stamp_minutes(hour: int, minute: int, period: str) -> int:
    """Minutes from midnight. Noon is 12:00, midnight is 0:00."""
    hour = int(hour)
    minute = int(minute)
    tag = str(period or "").strip()
    if tag == "midnight":
        return minute
    if tag == "noon":
        return 12 * 60 + minute
    if tag == "am":
        base = 0 if hour == 12 else hour
        return base * 60 + minute
    base = 12 if hour == 12 else hour + 12
    return base * 60 + minute


def _hours_plan(
    hour: int,
    minute: int,
    period: str,
    end_hour: int,
    end_minute: int,
    end_period: str,
    duration: int,
) -> dict[str, Any]:
    start_m = _stamp_minutes(hour, minute, period)
    end_m = _stamp_minutes(end_hour, end_minute, end_period)
    plan: dict[str, Any] = {
        "kind": "same",
        "duration": int(duration),
        "start_m": start_m,
        "end_m": end_m,
    }
    noon = 12 * 60
    midnight = 0
    if start_m < noon < end_m or (start_m < noon and end_m == noon):
        to_noon = (noon - start_m) // 60
        rest = int(duration) - to_noon
        if to_noon > 0 and rest > 0:
            plan["kind"] = "noon"
            plan["to_noon"] = to_noon
            plan["rest"] = rest
            plan["bridge"] = (12, 0, "noon")
    elif start_m == midnight and end_m == noon:
        plan["kind"] = "midnight_noon"
    elif start_m < midnight + 12 * 60 and end_m > midnight and start_m == midnight:
        plan["kind"] = "from_midnight"
    return plan


def _clock_text(hour: int, minute: int, meridiem: str, words: dict[str, str]) -> str:
    stamp = f"{int(hour)}:{int(minute):02d}"
    tag = words["am"] if meridiem == "am" else words["pm"]
    if tag in {"上午", "下午"}:
        return f"{tag}{stamp}"
    return f"{stamp} {tag}"


def _hour_stamp(hour: int, minute: int, period: str, words: dict[str, str]) -> str:
    tag = str(period or "").strip()
    if tag == "noon":
        return words["noon"] if int(minute) == 0 else f"{words['noon']} {int(minute):02d}"
    if tag == "midnight":
        return words["midnight"] if int(minute) == 0 else f"{words['midnight']} {int(minute):02d}"
    return _clock_text(hour, minute, "am" if tag == "am" else "pm", words)


def _back_pointer(down: bool = False) -> Any:
    # Landscape counts leftward. A portrait stack already runs downward, so
    # the same downward pointer used by a forward count stays pointed at the start.
    if down:
        return _pointer(down=True)
    pointer = _pointer(down=False)
    pointer.rotate(math.pi)
    return pointer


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
    elif ask == "elapsed" and plan["kind"] == "cross":
        # Digit subtraction such as 20 − 45 is not the gap. The two hops add.
        wrong = _struck(f"{plan['end_m']}-{minute}", write, 24 if cue else 36)
        if lang == "zh":
            sum_text = f"{plan['to_hour']} + {plan['rest']} = {duration}分钟"
        elif lang == "zh_hk":
            sum_text = f"{plan['to_hour']} + {plan['rest']} = {duration}分鐘"
        else:
            sum_text = f"{plan['to_hour']} + {plan['rest']} = {duration} min"
        note = write(sum_text, 20 if cue else 36)
        warn = write(words["digit_gap"], 20 if cue else 36)
        if _portrait() and not cue:
            warn = write(_wrap(words["digit_gap"], 14), 20 if cue else 36)
        wrong.next_to(duration_chip, DOWN, buff=0.1)
        note.next_to(wrong, DOWN, buff=0.08)
        warn.next_to(note, DOWN, buff=0.08)
        extras.extend([wrong, note, warn])
        last.extend([duration_chip, wrong, note, warn])
        later.extend(hop_labels)
    elif ask == "elapsed":
        last.append(duration_chip)
    group = VGroup(*extras)
    board = _fresh(group)
    board.vf_later.extend(later)
    board.vf_last = last
    board.vf_plan = plan
    board.vf_wrong = wrong
    if cue and _portrait():
        board.vf_title_clearance = True
    return board


def _duration_text(duration: int, lang: str) -> str:
    if lang == "zh":
        return f"{int(duration)}分钟"
    if lang == "zh_hk":
        return f"{int(duration)}分鐘"
    return f"{int(duration)} min"


def _hours_text(duration: int, lang: str) -> str:
    if lang == "zh":
        return f"{int(duration)}小时"
    if lang == "zh_hk":
        return f"{int(duration)}小時"
    unit = "hour" if int(duration) == 1 else "hours"
    return f"{int(duration)} {unit}"


def forward_start_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Work back from a finish time. Existing finish and elapsed pictures never call this."""
    from manim import VGroup

    _bind()
    words = _words(labels)
    hour = int(labels["hour"])
    minute = int(labels["minute"])
    duration = int(labels["duration"])
    meridiem = str(labels.get("meridiem") or "am")
    plan = _back_plan(hour, minute, duration)
    lang = str(labels.get("lang") or "en")
    size = 28 if cue else 40
    finish = _chip(_clock_text(hour, minute, meridiem, words), write, CARD, size)
    start = _chip(
        _clock_text(int(plan["start_h"]), int(plan["start_m"]), meridiem, words),
        write,
        GOLD,
        size,
    )
    duration_chip = _chip(_duration_text(duration, lang), write, CARD, 24 if cue else 36)
    bits: list[Any] = [finish]
    later: list[Any] = []
    last: list[Any] = [start]
    hop_labels: list[Any] = []
    portrait_stack = _portrait() and not cue
    if plan["kind"] == "cross" and int(plan.get("to_hour") or 0) > 0:
        bridge = _chip(
            _clock_text(int(plan["bridge_h"]), int(plan["bridge_m"]), meridiem, words),
            write,
            CARD,
            size,
        )
        arrow_1 = _back_pointer(down=portrait_stack)
        arrow_2 = _back_pointer(down=portrait_stack)
        to_hour = write(f"−{plan['to_hour']}", 20 if cue else 36)
        rest = write(f"−{plan['rest']}", 20 if cue else 36)
        bits.extend([arrow_1, bridge, arrow_2, start])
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
                float(finish.get_top()[1]),
                float(bridge.get_top()[1]),
                float(start.get_top()[1]),
            )
            for hop in (to_hour, rest):
                lift = chip_top + 0.16 - float(hop.get_bottom()[1])
                if lift > 0:
                    hop.shift(UP * lift)
    else:
        arrow = _back_pointer(down=portrait_stack)
        hop = write(f"−{duration}", 20 if cue else 36)
        bits.extend([arrow, start])
        later.extend([arrow, hop])
        hop_labels.append(hop)
        row = VGroup(*bits)
        if portrait_stack:
            row.arrange(DOWN, buff=0.16)
            hop.next_to(arrow, RIGHT, buff=0.16)
        else:
            row.arrange(RIGHT, buff=0.12)
            hop.next_to(arrow, UP, buff=0.06)
            lift = float(finish.get_top()[1]) + 0.16 - float(hop.get_bottom()[1])
            if lift > 0:
                hop.shift(UP * lift)
    duration_chip.next_to(row, DOWN, buff=0.14)
    start_text = _clock_text(int(plan["start_h"]), int(plan["start_m"]), meridiem, words)
    finish_text = _clock_text(hour, minute, meridiem, words)
    check_text = f"{start_text} + {_duration_text(duration, lang)} = {finish_text}"
    if _portrait() and not cue:
        check_text = f"{start_text} + {_duration_text(duration, lang)}\n= {finish_text}"
    check = write(check_text, 20 if cue else 36)
    warn_text = words["later_not_start"]
    if _portrait() and not cue:
        warn_text = _wrap(warn_text, 16)
    warn = write(warn_text, 20 if cue else 36)
    check.next_to(duration_chip, DOWN, buff=0.1)
    warn.next_to(check, DOWN, buff=0.08)
    extras: list[Any] = [row, duration_chip, check, warn, *hop_labels]
    last.extend([check, warn])
    group = VGroup(*extras)
    board = _fresh(group)
    board.vf_later.extend(later)
    board.vf_last = last
    board.vf_plan = plan
    if cue and _portrait():
        board.vf_title_clearance = True
    return board


def hours_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Whole-hour start, finish, or duration. Existing day_time pictures never call this."""
    from manim import VGroup

    _bind()
    words = _words(labels)
    hour = int(labels["hour"])
    minute = int(labels.get("minute") or 0)
    period = str(labels.get("period") or "am")
    end_hour = int(labels["end_hour"])
    end_minute = int(labels.get("end_minute") or 0)
    end_period = str(labels.get("end_period") or "am")
    duration = int(labels["duration"])
    ask = str(labels.get("ask") or "elapsed")
    lang = str(labels.get("lang") or "en")
    plan = _hours_plan(hour, minute, period, end_hour, end_minute, end_period, duration)
    size = 26 if cue else 38
    start = _chip(
        _hour_stamp(hour, minute, period, words),
        write,
        GOLD if ask == "start" else CARD,
        size,
    )
    end = _chip(
        _hour_stamp(end_hour, end_minute, end_period, words),
        write,
        GOLD if ask == "finish" else CARD,
        size,
    )
    duration_chip = _chip(
        _hours_text(duration, lang),
        write,
        GOLD if ask == "elapsed" else CARD,
        24 if cue else 36,
    )
    bits: list[Any] = [start]
    later: list[Any] = []
    last: list[Any] = [end if ask != "elapsed" else duration_chip]
    hop_labels: list[Any] = []
    portrait_stack = _portrait() and not cue
    backward = ask == "start"
    if plan["kind"] == "noon":
        bridge = _chip(words["noon"], write, CARD, size)
        arrow_1 = _back_pointer(down=portrait_stack) if backward else _pointer(down=portrait_stack)
        arrow_2 = _back_pointer(down=portrait_stack) if backward else _pointer(down=portrait_stack)
        sign = "−" if backward else "+"
        first_hop = plan["rest"] if backward else plan["to_noon"]
        second_hop = plan["to_noon"] if backward else plan["rest"]
        hop_1 = write(f"{sign}{first_hop}", 20 if cue else 36)
        hop_2 = write(f"{sign}{second_hop}", 20 if cue else 36)
        if backward:
            bits = [end, arrow_1, bridge, arrow_2, start]
        else:
            bits = [start, arrow_1, bridge, arrow_2, end]
        later.extend([arrow_1, bridge, hop_1, arrow_2, hop_2])
        hop_labels.extend([hop_1, hop_2])
        row = VGroup(*bits)
        if portrait_stack:
            row.arrange(DOWN, buff=0.18)
            hop_1.next_to(arrow_1, RIGHT, buff=0.16)
            hop_2.next_to(arrow_2, RIGHT, buff=0.16)
        else:
            row.arrange(RIGHT, buff=0.12)
            hop_1.next_to(arrow_1, UP, buff=0.06)
            hop_2.next_to(arrow_2, UP, buff=0.06)
            chip_top = max(float(item.get_top()[1]) for item in (start, bridge, end))
            for hop in (hop_1, hop_2):
                lift = chip_top + 0.16 - float(hop.get_bottom()[1])
                if lift > 0:
                    hop.shift(UP * lift)
    else:
        arrow = _back_pointer(down=portrait_stack) if backward else _pointer(down=portrait_stack)
        hop = write(("−" if backward else "+") + str(duration), 20 if cue else 36)
        if backward:
            bits = [end, arrow, start]
        else:
            bits = [start, arrow, end]
        later.extend([arrow, hop])
        hop_labels.append(hop)
        row = VGroup(*bits)
        if portrait_stack:
            row.arrange(DOWN, buff=0.16)
            hop.next_to(arrow, RIGHT, buff=0.16)
        else:
            row.arrange(RIGHT, buff=0.12)
            hop.next_to(arrow, UP, buff=0.06)
            chip_top = max(float(start.get_top()[1]), float(end.get_top()[1]))
            lift = chip_top + 0.16 - float(hop.get_bottom()[1])
            if lift > 0:
                hop.shift(UP * lift)
    duration_chip.next_to(row, DOWN, buff=0.14)
    extras: list[Any] = [row, duration_chip, *hop_labels]
    note = None
    if period == "midnight" or end_period == "midnight" or plan["kind"] == "midnight_noon":
        note_text = words["not_noon"]
        if _portrait() and not cue:
            note_text = _wrap(note_text, 14)
        note = write(note_text, 20 if cue else 36)
        note.next_to(duration_chip, DOWN, buff=0.1)
        extras.append(note)
        last.append(note)
    group = VGroup(*extras)
    board = _fresh(group)
    board.vf_later.extend(later)
    board.vf_last = last
    board.vf_plan = plan
    if cue and _portrait():
        board.vf_title_clearance = True
    return board
