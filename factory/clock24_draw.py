"""24-hour clock pictures for the opt-in day_time mode clock24.

Manim is imported only when a picture is built. Existing day_time pictures
never call this module. Batch 19 parts to12 and dayends stay opt-in and do
not change the Batch 18 cache keys for context, pairs, and to24.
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
            "evening": "晚上",
            "subtract_twelve": "时数减12，分钟不变",
            "say_am": "01至11说上午",
            "midnight_hour": "00是午夜那一小时",
            "noon_hour": "12是中午那一小时",
            "clock_alone": "单靠钟面不能分辨相隔12小时",
            "include_part": "要说明时段",
            "tuesday": "星期二",
            "start_of_day": "这一天的开始",
            "end_of_day": "这一天的结束",
            "same_instant": "同一刻",
            "date_changes": "日期已改",
            "only_exact_end": "只用于正好结束",
            "next_start": "下一天开始五分钟",
            "noon_stays": "中午仍是12:00",
            "read_times": "本课读时刻，不计算经过时间",
            "exact_end": "正好结束",
            "exact_start": "正好开始",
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
            "evening": "晚上",
            "subtract_twelve": "時數減12，分鐘不變",
            "say_am": "01至11講上午",
            "midnight_hour": "00係午夜嗰一小時",
            "noon_hour": "12係中午嗰一小時",
            "clock_alone": "單靠鐘面，唔能夠分辨相隔12小時",
            "include_part": "要講時段",
            "tuesday": "星期二",
            "start_of_day": "呢一日嘅開始",
            "end_of_day": "呢一日嘅結束",
            "same_instant": "同一刻",
            "date_changes": "日期已經改咗",
            "only_exact_end": "淨係用嚟表示正好結束",
            "next_start": "下一日過咗五分鐘",
            "noon_stays": "中午仍然係12:00",
            "read_times": "本課讀時刻，唔計經過時間",
            "exact_end": "正好結束",
            "exact_start": "正好開始",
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
        "evening": "p.m.",
        "subtract_twelve": "Subtract 12; keep the minutes",
        "say_am": "01 to 11 say a.m.",
        "midnight_hour": "00 is the midnight hour",
        "noon_hour": "12 is the noon hour",
        "clock_alone": "A clock face cannot tell times 12 hours apart",
        "include_part": "Always include the day part",
        "tuesday": "Tuesday",
        "start_of_day": "Start of this day",
        "end_of_day": "End of this day",
        "same_instant": "Same instant",
        "date_changes": "The date changes",
        "only_exact_end": "Only for the exact end",
        "next_start": "Five minutes into the next day",
        "noon_stays": "Noon stays 12:00",
        "read_times": "We read times, not elapsed time",
        "exact_end": "Exact end",
        "exact_start": "Exact start",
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


def _chip19(text: str, write: Any, fill: str = CARD, size: int = 48) -> Any:
    """Batch 19 chips keep more room between the label and the border."""
    from manim import RoundedRectangle, VGroup

    label = write(text, size)
    label.set_color(NAVY)
    box = RoundedRectangle(
        width=max(0.80, float(label.width) + 0.40),
        height=max(0.54, float(label.height) + 0.14),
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


def _struck19(text: str, write: Any, size: int) -> Any:
    """Crossed-out Batch 19 times keep a clear margin before the next chip."""
    from manim import Line, VGroup

    label = write(str(text), size)
    label.set_color(NAVY)
    pad = 0.16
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


def _row19(bits: list[Any], buff: float | None = None) -> Any:
    """Batch 19 rows keep a clear gap between chips, notes, and crossed-out times."""
    if buff is None:
        buff = 0.26 if _portrait() else 0.30
    return _line(bits, buff)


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


def _to12_cue(labels: dict[str, Any], write: Any) -> Any:
    words = _words(labels)
    lang = str(labels.get("lang") or "en")
    start = _chip19("07:05", write, CARD, 28)
    answer = _chip19(_day_clock("7:05", words["am"], lang), write, GOLD, 28)
    row = _line([start, answer], 0.28)
    board = _fresh(row)
    board.vf_answer = answer
    _collect_labels(board)
    return board


def _dayends_cue(labels: dict[str, Any], write: Any) -> Any:
    words = _words(labels)
    monday = _chip19(f"{words['monday']} 24:00", write, CARD, 28)
    tuesday = _chip19(f"{words['tuesday']} 00:00", write, GOLD, 28)
    row = _line([monday, tuesday], 0.28)
    board = _fresh(row)
    board.vf_answer = tuesday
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
    if part == "to12" and stage == "afternoon":
        start = _chip19("20:09", write, CARD, size)
        minus = _chip19("−12", write, SPAN, size)
        answer = _chip19(_day_clock("8:09", words["evening"], lang), write, GOLD, size)
        rule = _note(words["subtract_twelve"], write, size, limit)
        if portrait:
            stack = _stack([start, minus, answer, rule], 0.16)
        else:
            stack = _stack([_row19([start, minus, answer]), rule], 0.18)
        # Subtract 12 is spoken on the first line. 8:09 p.m. waits for the answer.
        return finish(stack, [minus], [answer, rule])
    if part == "to12" and stage == "morning":
        start = _chip19("07:05", write, CARD, size)
        answer = _chip19(_day_clock("7:05", words["am"], lang), write, GOLD, size)
        rule = _note(words["say_am"], write, size, limit)
        stack = _stack([start, answer, rule], 0.16)
        return finish(stack, [rule], [answer])
    if part == "to12" and stage == "twelve":
        midnight = _chip19(f"00:00 → {words['midnight']}", write, CARD, size)
        noon = _chip19(f"12:00 → {words['noon']}", write, GOLD, size)
        mid_note = _note(words["midnight_hour"], write, size, limit)
        noon_note = _note(words["noon_hour"], write, size, limit)
        alone = _note(words["clock_alone"], write, size, limit)
        need = _note(words["include_part"], write, size, limit)
        if portrait:
            stack = _stack([midnight, mid_note, noon, noon_note, alone, need], 0.12)
        else:
            stack = _stack([
                _row19([midnight, mid_note]),
                _row19([noon, noon_note]),
                alone,
                need,
            ], 0.14)
        return finish(stack, [noon, noon_note, alone], [need])
    if part == "to12" and stage == "readam":
        start = _chip19("07:05", write, CARD, size)
        answer = _chip19(_day_clock("7:05", words["am"], lang), write, GOLD, size)
        stack = _stack([start, answer], 0.18)
        # 07:05 is named on the first line. 7:05 a.m. waits for the answer.
        return finish(stack, [], [answer])
    if part == "to12" and stage == "readpm":
        start = _chip19("16:07", write, CARD, size)
        minus = _chip19("−12", write, SPAN, size)
        answer = _chip19(_day_clock("4:07", words["pm"], lang), write, GOLD, size)
        stack = _stack([_row19([start, minus]), answer], 0.18)
        return finish(stack, [minus], [answer])
    if part == "dayends" and stage == "start":
        day = _chip19(words["monday"], write, SPAN, size)
        stamp = _chip19("00:00", write, GOLD, size)
        note = _note(words["start_of_day"], write, size, limit)
        stack = _stack([day, stamp, note], 0.16)
        return finish(stack, [stamp], [note])
    if part == "dayends" and stage == "end":
        monday = _chip19(f"{words['monday']} 24:00", write, CARD, size)
        same = _chip19(words["same_instant"], write, GOLD, size)
        tuesday = _chip19(f"{words['tuesday']} 00:00", write, CARD, size)
        changed = _note(words["date_changes"], write, size, limit)
        if portrait:
            stack = _stack([monday, same, tuesday, changed], 0.14)
        else:
            stack = _stack([_row19([monday, same, tuesday]), changed], 0.18)
        # Monday 24:00 is named on the first line. Tuesday 00:00 waits for the answer.
        return finish(stack, [same], [tuesday, changed])
    if part == "dayends" and stage == "only2400":
        keep = _chip19("24:00", write, GOLD, size)
        only = _note(words["only_exact_end"], write, size, limit)
        wrong = _struck19("24:05", write, size)
        nxt = _chip19(f"{words['tuesday']} 00:05", write, CARD, size)
        next_note = _note(words["next_start"], write, size, limit)
        noon = _chip19("12:00", write, CARD, size)
        noon_note = _note(words["noon_stays"], write, size, limit)
        read = _note(words["read_times"], write, size, limit)
        if portrait:
            stack = _stack([keep, only, wrong, nxt, next_note, noon, noon_note, read], 0.14)
        else:
            stack = _stack([
                _row19([keep, only]),
                _row19([wrong, nxt]),
                next_note,
                _row19([noon, noon_note]),
                read,
            ], 0.12)
        return finish(stack, [wrong, nxt, next_note, noon, noon_note], [read])
    if part == "dayends" and stage == "writeend":
        day = _chip19(words["monday"], write, SPAN, size)
        ask = _note(words["exact_end"], write, size, limit)
        heading = _chip19(words["hhmm"], write, CARD, size)
        answer = _chip19("24:00", write, GOLD, size)
        head = _stack([day, ask], 0.14) if portrait else _row19([day, ask])
        stack = _stack([head, heading, answer], 0.16)
        return finish(stack, [heading], [answer])
    if part == "dayends" and stage == "writestart":
        day = _chip19(words["tuesday"], write, SPAN, size)
        ask = _note(words["exact_start"], write, size, limit)
        heading = _chip19(words["hhmm"], write, CARD, size)
        answer = _chip19("00:00", write, GOLD, size)
        head = _stack([day, ask], 0.14) if portrait else _row19([day, ask])
        stack = _stack([head, heading, answer], 0.16)
        return finish(stack, [heading], [answer])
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


def _to12_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Read a 24-hour time aloud in 12-hour language, including the day part."""
    if cue:
        return _to12_cue(labels, write)
    staged = _stage_board(labels, write)
    if staged is not None:
        return staged
    words = _words(labels)
    portrait = _portrait()
    size = 48
    limit = _note_limit(False)
    lang = str(labels.get("lang") or "en")
    pm_from = _chip19("20:09", write, CARD, size)
    minus = _chip19("−12", write, SPAN, size)
    pm_to = _chip19(_day_clock("8:09", words["evening"], lang), write, GOLD, size)
    rule = _note(words["subtract_twelve"], write, size, limit)
    am_from = _chip19("07:05", write, CARD, size)
    am_to = _chip19(_day_clock("7:05", words["am"], lang), write, GOLD, size)
    say_am = _note(words["say_am"], write, size, limit)
    midnight = _chip19(f"00:00 → {words['midnight']}", write, CARD, size)
    noon = _chip19(f"12:00 → {words['noon']}", write, CARD, size)
    alone = _note(words["clock_alone"], write, size, limit)
    need = _note(words["include_part"], write, size, limit)
    also_from = _chip19("16:07", write, CARD, size)
    also_to = _chip19(_day_clock("4:07", words["pm"], lang), write, GOLD, size)
    if portrait:
        stack = _stack([
            pm_from,
            minus,
            pm_to,
            rule,
            _row19([am_from, am_to]),
            say_am,
            midnight,
            noon,
            alone,
            need,
            _row19([also_from, also_to]),
        ], 0.08)
    else:
        stack = _stack([
            _row19([pm_from, minus, pm_to]),
            rule,
            _row19([am_from, am_to]),
            say_am,
            _row19([midnight, noon]),
            alone,
            need,
            _row19([also_from, also_to]),
        ], 0.06)
    board = _fresh(stack)
    board.vf_later.extend([am_from, am_to, say_am, midnight, noon])
    board.vf_last = [alone, need, also_from, also_to]
    board.vf_answer = pm_to
    _collect_labels(board)
    return board


def _dayends_board(labels: dict[str, Any], write: Any, cue: bool = False) -> Any:
    """Noon and named-day midnight boundaries. 24:00 is only the exact end."""
    if cue:
        return _dayends_cue(labels, write)
    staged = _stage_board(labels, write)
    if staged is not None:
        return staged
    words = _words(labels)
    portrait = _portrait()
    size = 48
    limit = _note_limit(False)
    monday = _chip19(words["monday"], write, SPAN, size)
    start = _chip19("00:00", write, CARD, size)
    start_note = _note(words["start_of_day"], write, size, limit)
    end = _chip19("24:00", write, GOLD, size)
    end_note = _note(words["end_of_day"], write, size, limit)
    tuesday = _chip19(f"{words['tuesday']} 00:00", write, CARD, size)
    same = _chip19(words["same_instant"], write, GOLD, size)
    changed = _note(words["date_changes"], write, size, limit)
    wrong = _struck19("24:05", write, size)
    nxt = _chip19(f"{words['tuesday']} 00:05", write, CARD, size)
    noon = _chip19("12:00", write, CARD, size)
    noon_note = _note(words["noon_stays"], write, size, limit)
    read = _note(words["read_times"], write, size, limit)
    if portrait:
        stack = _stack([
            monday,
            start,
            start_note,
            end,
            end_note,
            tuesday,
            same,
            changed,
            wrong,
            nxt,
            noon,
            noon_note,
            read,
        ], 0.08)
    else:
        stack = _stack([
            _row19([monday, start]),
            start_note,
            _row19([end, tuesday, same]),
            end_note,
            changed,
            _row19([wrong, nxt]),
            _row19([noon, noon_note]),
            read,
        ], 0.10)
    board = _fresh(stack)
    board.vf_later.extend([end, end_note, tuesday, same, changed])
    board.vf_last = [wrong, nxt, noon, noon_note, read]
    board.vf_answer = start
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
    if part == "to12":
        return _to12_board(labels, write, cue=cue)
    if part == "dayends":
        return _dayends_board(labels, write, cue=cue)
    return _context_board(labels, write, cue=cue)
