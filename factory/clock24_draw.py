"""24-hour clock pictures for the opt-in day_time mode clock24.

Manim is imported only when a picture is built. Existing day_time pictures
never call this module. Batch 19 can add part to12 and part dayends later
without changing the Batch 18 cache keys for context, pairs, and to24.
"""

from __future__ import annotations

from typing import Any

from shape_draw import GOLD, NAVY, _round_outline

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
    group.vf_labels = []
    return group


def _copy(lang: str) -> dict[str, str]:
    code = str(lang or "en")
    if code == "zh":
        return {
            "am": "上午",
            "pm": "下午",
            "or_part": "早上还是晚上？",
            "unclear": "无法确定",
            "need_part": "要加上午、下午或时段",
            "different": "不同",
            "date_matters": "日期仍然重要",
            "monday": "星期一",
            "hours": "时数",
            "minutes": "分钟数",
            "hour_range": "00至23",
            "minute_range": "00至59",
            "two_digits": "两组都写两位",
            "not_short": "不写9:7",
            "after_midnight": "午夜后5分钟",
            "after_noon": "中午后5分钟",
            "no_swap": "不可交换两组数字",
            "keep_hour": "保留时数，补零",
            "add_twelve": "时数加12，分钟不变",
            "noon": "中午12时",
            "midnight": "午夜",
            "not_2400": "不是24:00",
            "hhmm": "HH:MM",
        }
    if code == "zh_hk":
        return {
            "am": "上午",
            "pm": "下午",
            "or_part": "朝早定晚上？",
            "unclear": "唔清楚",
            "need_part": "要加上午、下午或者時段",
            "different": "唔同",
            "date_matters": "日期仍然重要",
            "monday": "星期一",
            "hours": "時數",
            "minutes": "分鐘數",
            "hour_range": "00至23",
            "minute_range": "00至59",
            "two_digits": "兩組都寫兩位",
            "not_short": "唔寫9:7",
            "after_midnight": "午夜後5分鐘",
            "after_noon": "中午之後5分鐘",
            "no_swap": "唔好交換兩組數字",
            "keep_hour": "保留時數，補零",
            "add_twelve": "時數加12，分鐘不變",
            "noon": "中午12時",
            "midnight": "午夜",
            "not_2400": "唔係24:00",
            "hhmm": "HH:MM",
        }
    return {
        "am": "a.m.",
        "pm": "p.m.",
        "or_part": "Morning or evening?",
        "unclear": "Unclear",
        "need_part": "Need a.m., p.m., or a day part",
        "different": "Different",
        "date_matters": "The date still matters",
        "monday": "Monday",
        "hours": "Hours",
        "minutes": "Minutes",
        "hour_range": "00 to 23",
        "minute_range": "00 to 59",
        "two_digits": "Two digits in both pairs",
        "not_short": "not 9:7",
        "after_midnight": "5 min after midnight",
        "after_noon": "5 min after noon",
        "no_swap": "Do not swap the pairs",
        "keep_hour": "Keep the hour; add a zero",
        "add_twelve": "Add 12; keep the minutes",
        "noon": "12 noon",
        "midnight": "Midnight",
        "not_2400": "not 24:00",
        "hhmm": "HH:MM",
    }


def _words(labels: dict[str, Any]) -> dict[str, str]:
    return _copy(str(labels.get("lang") or "en"))


def _wrap_to_width(text: str, write: Any, size: int, limit: float) -> str:
    raw = str(text)
    probe = write(raw, size)
    if float(probe.width) <= limit or "\n" in raw:
        return raw
    if " " in raw:
        words = raw.split()
        lines: list[str] = []
        current = ""
        for word in words:
            trial = word if not current else f"{current} {word}"
            if float(write(trial, size).width) <= limit:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return "\n".join(lines)
    # Break after a comma when that keeps both sides readable.
    for mark in ("，", ",", "、"):
        if mark in raw:
            head, tail = raw.split(mark, 1)
            left = head + mark
            if tail and float(write(left, size).width) <= limit and float(write(tail, size).width) <= limit:
                return left + "\n" + tail
    chars = list(raw)
    lines = []
    current = ""
    for char in chars:
        trial = current + char
        if current and float(write(trial, size).width) > limit:
            lines.append(current)
            current = char
        else:
            current = trial
    if current:
        lines.append(current)
    # A lone final character is hard to read. Move one character down with it.
    if len(lines) >= 2 and len(lines[-1]) == 1 and len(lines[-2]) > 1:
        lines[-1] = lines[-2][-1] + lines[-1]
        lines[-2] = lines[-2][:-1]
    return "\n".join(lines)


def _day_clock(clock: str, part: str, lang: str) -> str:
    """Chinese writes the day part before the time. English keeps 7:05 a.m."""
    if str(lang or "en") in {"zh", "zh_hk"}:
        return f"{part}{clock}"
    return f"{clock} {part}"


def _chip(text: str, write: Any, fill: str = CARD, size: int = 48) -> Any:
    from manim import RoundedRectangle, VGroup

    label = write(text, size)
    label.set_color(NAVY)
    box = RoundedRectangle(
        width=max(0.72, float(label.width) + 0.24),
        height=max(0.52, float(label.height) + 0.14),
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


def _struck(text: str, write: Any, size: int) -> Any:
    from manim import Line, VGroup

    label = write(str(text), size)
    label.set_color(NAVY)
    pad = 0.06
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


def _note(text: str, write: Any, size: int, limit: float) -> Any:
    shown = _wrap_to_width(text, write, size, limit)
    label = write(shown, size)
    label.set_color(NAVY)
    return label


def _line(bits: list[Any], buff: float = 0.12) -> Any:
    from manim import VGroup

    return VGroup(*bits).arrange(RIGHT, buff=buff)


def _stack(bits: list[Any], buff: float = 0.12) -> Any:
    from manim import VGroup

    return VGroup(*bits).arrange(DOWN, buff=buff)


def _collect_labels(board: Any) -> None:
    found: list[Any] = []
    for piece in board.get_family():
        text = getattr(piece, "text", None)
        if isinstance(text, str) and text.strip():
            found.append(piece)
    board.vf_labels = found


def _note_limit(cue: bool) -> float:
    if cue:
        return 3.2
    return 5.6 if _portrait() else 11.2


def _context_cue(labels: dict[str, Any], write: Any) -> Any:
    words = _words(labels)
    bare = _chip("7:30", write, CARD, 28)
    unclear = _chip(words["unclear"], write, GOLD, 28)
    ask = _note(words["or_part"], write, 24, _note_limit(True))
    row = _line([bare, ask, unclear], 0.1)
    board = _fresh(row)
    board.vf_unclear = unclear
    _collect_labels(board)
    return board


def _pairs_cue(labels: dict[str, Any], write: Any) -> Any:
    words = _words(labels)
    heading = _chip(words["hhmm"], write, GOLD, 28)
    good = _chip("09:07", write, CARD, 28)
    row = _line([heading, good], 0.1)
    board = _fresh(row)
    board.vf_good = good
    _collect_labels(board)
    return board


def _to24_cue(labels: dict[str, Any], write: Any) -> Any:
    words = _words(labels)
    lang = str(labels.get("lang") or "en")
    start = _chip(_day_clock("7:05", words["am"], lang), write, CARD, 28)
    answer = _chip("07:05", write, GOLD, 28)
    row = _line([start, answer], 0.1)
    board = _fresh(row)
    board.vf_answer = answer
    _collect_labels(board)
    return board


def _context_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Bare 12-hour notices are unclear. Named-day 24-hour pairs can differ."""
    if cue:
        return _context_cue(labels, write)
    staged = _stage_board(labels, write)
    if staged is not None:
        return staged
    words = _words(labels)
    portrait = _portrait()
    size = 48
    limit = _note_limit(False)
    bare = _chip("7:30", write, CARD, size)
    also = _chip("1:00", write, CARD, size)
    ask = _note(words["or_part"], write, size, limit)
    unclear = _chip(words["unclear"], write, GOLD, size)
    need = _note(words["need_part"], write, size, limit)
    day = _chip(words["monday"], write, SPAN, size)
    morning = _chip("07:30", write, CARD, size)
    evening = _chip("19:30", write, CARD, size)
    pair_a = _chip("02:07", write, CARD, size)
    pair_b = _chip("14:07", write, CARD, size)
    different = _chip(words["different"], write, GOLD, size)
    date_note = _note(words["date_matters"], write, size, limit)
    if portrait:
        stack = _stack([
            _line([bare, also]),
            ask,
            _line([unclear]),
            need,
            day,
            _line([morning, evening]),
            different,
            _line([pair_a, pair_b]),
            date_note,
        ], 0.1)
    else:
        stack = _stack([
            _line([bare, also, ask, unclear]),
            need,
            _line([day, morning, evening, different]),
            _line([pair_a, pair_b, date_note]),
        ], 0.14)
    board = _fresh(stack)
    board.vf_later.extend([unclear, need])
    board.vf_last = [day, morning, evening, pair_a, pair_b, different, date_note]
    board.vf_unclear = unclear
    board.vf_different = different
    _collect_labels(board)
    return board


def _pairs_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """HH:MM digit pairs. Left is hours, right is minutes. Do not swap them."""
    if cue:
        return _pairs_cue(labels, write)
    staged = _stage_board(labels, write)
    if staged is not None:
        return staged
    words = _words(labels)
    portrait = _portrait()
    size = 48
    limit = _note_limit(False)
    heading = _chip(words["hhmm"], write, GOLD, size)
    hours = _chip(f"{words['hours']} {words['hour_range']}", write, CARD, size)
    minutes = _chip(f"{words['minutes']} {words['minute_range']}", write, CARD, size)
    good = _chip("09:07", write, GOLD, size)
    bad = _struck("9:7", write, size)
    not_short = _note(words["not_short"], write, size, limit)
    two = _note(words["two_digits"], write, size, limit)
    midnight = _chip("00:05", write, CARD, size)
    noon = _chip("12:05", write, CARD, size)
    mid_note = _note(words["after_midnight"], write, size, limit)
    noon_note = _note(words["after_noon"], write, size, limit)
    swap = _note(words["no_swap"], write, size, limit)
    worked_a = _chip("07:05", write, GOLD, size)
    worked_b = _chip("16:07", write, GOLD, size)
    if portrait:
        stack = _stack([
            heading,
            hours,
            minutes,
            _line([good, bad, not_short]),
            two,
            _line([midnight, noon]),
            mid_note,
            noon_note,
            _line([worked_a, worked_b]),
            swap,
        ], 0.1)
    else:
        stack = _stack([
            _line([heading, hours, minutes]),
            _line([good, bad, not_short, two]),
            _line([midnight, mid_note, noon, noon_note]),
            _line([worked_a, worked_b, swap]),
        ], 0.14)
    board = _fresh(stack)
    board.vf_later.extend([good, bad, not_short, two, midnight, mid_note, noon, noon_note])
    board.vf_last = [worked_a, worked_b, swap]
    board.vf_good = good
    _collect_labels(board)
    return board


def _stage_board(labels: dict[str, Any], write: Any) -> Any | None:
    """One teaching beat. Later answers stay hidden until that beat asks for them."""
    stage = str(labels.get("stage") or "").strip()
    if not stage:
        return None
    words = _words(labels)
    lang = str(labels.get("lang") or "en")
    portrait = _portrait()
    size = 48
    limit = _note_limit(False)
    part = str(labels.get("part") or "").strip()

    def finish(stack: Any, later: list[Any], last: list[Any]) -> Any:
        board = _fresh(stack)
        board.vf_later.extend(later)
        board.vf_last = last
        _collect_labels(board)
        return board

    if part == "context" and stage == "bare":
        bare = _chip("7:30", write, CARD, size)
        ask = _note(words["or_part"], write, size, limit)
        unclear = _chip(words["unclear"], write, GOLD, size)
        need = _note(words["need_part"], write, size, limit)
        stack = _stack([bare, ask, unclear, need], 0.16) if portrait else _stack([
            _line([bare, ask]),
            _line([unclear, need]),
        ], 0.18)
        return finish(stack, [ask], [unclear, need])
    if part == "context" and stage == "notice":
        bare = _chip("1:00", write, CARD, size)
        ask = _note(words["or_part"], write, size, limit)
        unclear = _chip(words["unclear"], write, GOLD, size)
        need = _note(words["need_part"], write, size, limit)
        stack = _stack([bare, ask, unclear, need], 0.16)
        # The first line already says the bare notice is not clear.
        return finish(stack, [ask], [need])
    if part == "context" and stage == "ask":
        bare = _chip("1:00", write, CARD, size)
        ask = _note(words["or_part"], write, size, limit)
        unclear = _chip(words["unclear"], write, GOLD, size)
        need = _note(words["need_part"], write, size, limit)
        stack = _stack([bare, ask, unclear, need], 0.16)
        # The question is spoken on the first line. Unclear waits for the answer.
        return finish(stack, [], [unclear, need])
    if part == "context" and stage == "named":
        day = _chip(words["monday"], write, SPAN, size)
        morning = _chip("07:30", write, CARD, size)
        evening = _chip("19:30", write, CARD, size)
        different = _chip(words["different"], write, GOLD, size)
        date_note = _note(words["date_matters"], write, size, limit)
        row = _stack([day, _line([morning, evening]), different, date_note], 0.14) if portrait else _line(
            [day, morning, evening, different]
        )
        stack = row if portrait else _stack([row, date_note], 0.18)
        return finish(stack, [morning, evening, different], [date_note])
    if part == "context" and stage == "compare":
        day = _chip(words["monday"], write, SPAN, size)
        pair_a = _chip("02:07", write, CARD, size)
        pair_b = _chip("14:07", write, CARD, size)
        different = _chip(words["different"], write, GOLD, size)
        stack = _stack([day, _line([pair_a, pair_b]), different], 0.16)
        # Both notices are named on the first line. Different waits for the answer.
        return finish(stack, [], [different])
    if part == "pairs" and stage == "anatomy":
        heading = _chip(words["hhmm"], write, GOLD, size)
        hours = _chip(f"{words['hours']} {words['hour_range']}", write, CARD, size)
        minutes = _chip(f"{words['minutes']} {words['minute_range']}", write, CARD, size)
        good = _chip("09:07", write, GOLD, size)
        stack = _stack([heading, hours, minutes, good], 0.14) if portrait else _stack([
            _line([heading, hours, minutes]),
            good,
        ], 0.18)
        return finish(stack, [hours, minutes], [good])
    if part == "pairs" and stage == "zeros":
        good = _chip("09:07", write, GOLD, size)
        bad = _struck("9:7", write, size)
        not_short = _note(words["not_short"], write, size, limit)
        two = _note(words["two_digits"], write, size, limit)
        stack = _stack([_line([good, bad]), not_short, two], 0.16)
        return finish(stack, [bad, not_short], [two])
    if part == "pairs" and stage == "midnight":
        midnight = _chip("00:05", write, CARD, size)
        noon = _chip("12:05", write, CARD, size)
        mid_note = _note(words["after_midnight"], write, size, limit)
        noon_note = _note(words["after_noon"], write, size, limit)
        swap = _note(words["no_swap"], write, size, limit)
        if portrait:
            stack = _stack([midnight, mid_note, noon, noon_note, swap], 0.14)
        else:
            stack = _stack([
                _line([midnight, mid_note]),
                _line([noon, noon_note]),
                swap,
            ], 0.16)
        return finish(stack, [noon, noon_note], [swap])
    if part == "pairs" and stage in {"write05", "write07"}:
        hour = "07" if stage == "write05" else "16"
        minute = "05" if stage == "write05" else "07"
        answer_text = "07:05" if stage == "write05" else "16:07"
        hour_chip = _chip(f"{words['hours']} {hour}", write, CARD, size)
        minute_chip = _chip(f"{words['minutes']} {minute}", write, CARD, size)
        answer = _chip(answer_text, write, GOLD, size)
        stack = _stack([_line([hour_chip, minute_chip]), answer], 0.18)
        # Both pairs are named on the first line. The HH:MM label waits for the answer.
        return finish(stack, [], [answer])
    if part == "to24" and stage == "morning":
        start = _chip(_day_clock("7:05", words["am"], lang), write, CARD, size)
        keep = _note(words["keep_hour"], write, size, limit)
        answer = _chip("07:05", write, GOLD, size)
        stack = _stack([start, keep, answer], 0.16)
        # Keep the hour is spoken on the first line. 07:05 waits for the answer.
        return finish(stack, [], [answer])
    if part == "to24" and stage == "writeam":
        start = _chip(_day_clock("7:05", words["am"], lang), write, CARD, size)
        keep = _note(words["keep_hour"], write, size, limit)
        answer = _chip("07:05", write, GOLD, size)
        stack = _stack([start, keep, answer], 0.16)
        return finish(stack, [keep], [answer])
    if part == "to24" and stage == "afternoon":
        start = _chip(_day_clock("4:08", words["pm"], lang), write, CARD, size)
        plus = _chip("+12", write, SPAN, size)
        answer = _chip("16:08", write, GOLD, size)
        add = _note(words["add_twelve"], write, size, limit)
        also = _chip(_day_clock("4:07", words["pm"], lang), write, CARD, size)
        also_to = _chip("16:07", write, GOLD, size)
        if portrait:
            stack = _stack([start, plus, answer, add, _line([also, also_to])], 0.12)
        else:
            stack = _stack([
                _line([start, plus, answer]),
                add,
                _line([also, also_to]),
            ], 0.16)
        # Add 12 is spoken on the first line. 16:08 waits until that conversion is spoken.
        return finish(stack, [answer], [also, also_to])
    if part == "to24" and stage == "writepm":
        start = _chip(_day_clock("4:07", words["pm"], lang), write, CARD, size)
        plus = _chip("+12", write, SPAN, size)
        answer = _chip("16:07", write, GOLD, size)
        stack = _stack([_line([start, plus]), answer], 0.18)
        return finish(stack, [plus], [answer])
    if part == "to24" and stage == "twelve":
        noon = _chip(f"{words['noon']} → 12:00", write, GOLD, size)
        wrong = _struck("24:00", write, size)
        not_2400 = _note(words["not_2400"], write, size, limit)
        midnight = _chip(f"{words['midnight']} → 00:00", write, CARD, size)
        am_twelve = _chip(f"{_day_clock('12:15', words['am'], lang)} → 00:15", write, CARD, size)
        pm_twelve = _chip(f"{_day_clock('12:15', words['pm'], lang)} → 12:15", write, CARD, size)
        if portrait:
            stack = _stack([noon, _line([wrong, not_2400]), midnight, am_twelve, pm_twelve], 0.12)
        else:
            stack = _stack([_line([noon, wrong, not_2400]), midnight, am_twelve, pm_twelve], 0.14)
        return finish(stack, [midnight, am_twelve], [pm_twelve])
    return None


def _to24_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Convert a.m./p.m. times to 24-hour notation, including the special 12 rule."""
    if cue:
        return _to24_cue(labels, write)
    staged = _stage_board(labels, write)
    if staged is not None:
        return staged
    words = _words(labels)
    portrait = _portrait()
    size = 48
    limit = _note_limit(False)
    lang = str(labels.get("lang") or "en")
    am_from = _chip(_day_clock("7:05", words["am"], lang), write, CARD, size)
    am_to = _chip("07:05", write, GOLD, size)
    keep = _note(words["keep_hour"], write, size, limit)
    pm_from = _chip(_day_clock("4:08", words["pm"], lang), write, CARD, size)
    plus = _chip("+12", write, SPAN, size)
    pm_to = _chip("16:08", write, GOLD, size)
    also_from = _chip(_day_clock("4:07", words["pm"], lang), write, CARD, size)
    also_to = _chip("16:07", write, GOLD, size)
    add = _note(words["add_twelve"], write, size, limit)
    noon = _chip(f"{words['noon']} → 12:00", write, GOLD, size)
    wrong = _struck("24:00", write, size)
    not_2400 = _note(words["not_2400"], write, size, limit)
    midnight = _chip(f"{words['midnight']} → 00:00", write, CARD, size)
    am_twelve = _chip(f"{_day_clock('12:15', words['am'], lang)} → 00:15", write, CARD, size)
    pm_twelve = _chip(f"{_day_clock('12:15', words['pm'], lang)} → 12:15", write, CARD, size)
    if portrait:
        stack = _stack([
            _line([am_from, am_to]),
            keep,
            _line([pm_from, plus, pm_to]),
            _line([also_from, also_to]),
            add,
            noon,
            _line([wrong, not_2400]),
            midnight,
            am_twelve,
            pm_twelve,
        ], 0.08)
    else:
        stack = _stack([
            _line([am_from, am_to, keep]),
            _line([pm_from, plus, pm_to, add]),
            _line([also_from, also_to]),
            _line([noon, wrong, not_2400]),
            midnight,
            _line([am_twelve, pm_twelve]),
        ], 0.12)
    board = _fresh(stack)
    board.vf_later.extend([pm_from, plus, pm_to, also_from, also_to, add])
    board.vf_last = [noon, wrong, not_2400, midnight, am_twelve, pm_twelve]
    board.vf_answer = am_to
    _collect_labels(board)
    return board


def clock24_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Draw one opt-in 24-hour picture. Existing day_time modes never call this."""
    _bind()
    part = str(labels.get("part") or "").strip()
    if part == "pairs":
        return _pairs_board(labels, write, cue=cue)
    if part == "to24":
        return _to24_board(labels, write, cue=cue)
    return _context_board(labels, write, cue=cue)
