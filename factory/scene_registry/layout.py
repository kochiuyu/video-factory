"""Track layout, ordinal columns, and spoken-count marks."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

# Static imports for names ruff cannot see through _pull.
from .core import (
    _as_int,
    ordinal_visits,
)
from .scenes_count import (
    _part_pair,
    _part_pair_problems,
)
from .scenes_lesson import (
    _hop_step,
    _motif,
)

from . import core as _core
from . import scenes_count as _scenes_count
from . import scenes_lesson as _scenes_lesson

def _pull(mod: Any) -> None:
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith('__') or value is None:
            continue
        dest.setdefault(key, value)

_pull(_core)
_pull(_scenes_count)
_pull(_scenes_lesson)

# Bound by the package facade after every registry module is loaded.
_ESTIMATE_REFERENCES: tuple[int, ...] | frozenset[int] | set[int] | None = None
_estimate_totals: Callable[[int, int], list[int]] | None = None


def track_columns(count: int, pixel_width: int, pixel_height: int, min_cell: float = 0.42) -> int:
    """Numbers on one row of the track.

    A 0–20 track fits on one row at 16:9, so a hop across 10 stays a sideways
    move. 9:16 wraps only when a cell would be smaller than ``min_cell``.
    """
    count = max(1, int(count))
    pw = max(1, int(pixel_width))
    ph = max(1, int(pixel_height))
    usable = 8.0 * (pw / ph) - 1.15
    gap = 0.08

    def cell(cols: int) -> float:
        return (usable - gap * (max(cols, 1) - 1)) / max(cols, 1)

    if cell(count) >= min_cell:
        return count
    cols = count
    while cols > 1 and cell(cols) < min_cell:
        cols -= 1
    return max(1, cols)


def group_columns(boxes: int, size: int, portrait: bool) -> int:
    """Columns of equal groups. Fives use two columns in 9:16 so the totals stay readable."""
    boxes = max(1, int(boxes))
    if portrait and int(size) >= 5:
        return min(2, boxes)
    if portrait:
        return min(3, boxes)
    return min(6, boxes)


def ordinal_columns(n: int, pixel_width: int, pixel_height: int, one_row: bool = False) -> int:
    """Columns for an ordinal row. ``one_row`` never snakes, even in 9:16."""
    n = max(1, int(n))
    if one_row:
        return n
    return track_columns(n, pixel_width, pixel_height, min_cell=0.46)


def track_slots(values: list[int], cols: int, *, left_to_right: bool) -> dict[int, tuple[int, int]]:
    """Map each track value to ``(row, column)``.

    Portrait rows read left to right, and the next row starts at the left.
    Landscape keeps the snake. A one-row track never turns, so 16:9 is the
    same line of numbers either way.
    """
    cols = max(1, int(cols))
    slots: dict[int, tuple[int, int]] = {}
    if left_to_right:
        for i, value in enumerate(values):
            slots[int(value)] = (i // cols, i % cols)
        return slots
    row_i, col_i, direction = 0, 0, 1
    for i, value in enumerate(values):
        slots[int(value)] = (row_i, col_i)
        if i == len(values) - 1:
            break
        nxt = col_i + direction
        if nxt < 0 or nxt >= cols:
            row_i += 1
            direction *= -1
        else:
            col_i = nxt
    return slots


def count_event(beat: dict) -> tuple[int, int] | None:
    """(step index, how many count landings) for a beat that counts aloud.

    The landing count includes the number the marker is already on, so
    "Nine. Ten. Eleven. Twelve." is four landings. ``ten_and_ones`` counts
    during its first line. A beat whose speech is not a count returns None
    from :func:`count_marks` and keeps an even motion.
    """
    scene = str((beat or {}).get("scene") or "").strip()
    if scene == "number_track":
        start, end = _as_int(beat.get("start")), _as_int(beat.get("end"))
        if start is None or end is None or start == end:
            return None
        return 1, abs(end - start) + 1
    if scene == "count_objects" and str(beat.get("mode") or "").strip() == "count":
        count = _as_int(beat.get("count"))
        if count is None or count < 1:
            return None
        return 1, count
    if scene == "ten_and_ones":
        count = _as_int(beat.get("count"))
        if count is None or count < 1:
            return None
        return 0, count
    if scene == "ordinal_row":
        n = _as_int(beat.get("n"))
        mark = _as_int(beat.get("mark"))
        direction = str(beat.get("direction") or "").strip()
        mode = str(beat.get("mode") or "").strip()
        if n is None or mark is None or direction not in {"left", "right"} or mode not in {"ordinal", "total"}:
            return None
        if not 1 <= n <= 20 or not 1 <= mark <= n:
            return None
        return 1, len(ordinal_visits(n, mark, direction, mode))
    if scene == "pair_counters":
        n = _as_int(beat.get("n"))
        if n is None or not 0 <= n <= 20:
            return None
        pairs = n // 2
        if pairs < 1:
            return None
        return 1, pairs
    if scene == "part_whole":
        pair = _part_pair(beat)
        if pair is None:
            return None
        a, b = pair
        if _part_pair_problems(beat) or a < 0 or b < 0:
            return None
        return 1, 2
    if scene == "number_blocks":
        mode = str(beat.get("mode") or "").strip()
        if mode == "tens":
            count = _as_int(beat.get("count"))
            if count is None or not 0 <= count <= 99999:
                return None
            if (
                beat.get("rows")
                or beat.get("exchange")
                or beat.get("also") is not None
                or str(beat.get("focus") or "").strip()
            ):
                return None
            if count > 9999:
                ten_thousands = count // 10000
                if ten_thousands < 1:
                    return None
                return 0, ten_thousands
            if count > 999:
                thousands = count // 1000
                if thousands < 1:
                    return None
                return 0, thousands
            if count > 100:
                hundreds = count // 100
                if hundreds < 1:
                    return None
                return 0, hundreds
            tens = count // 10
            if tens < 1:
                return None
            return 0, tens
        if mode == "hop":
            start, end = _as_int(beat.get("start")), _as_int(beat.get("end"))
            step = _hop_step(beat)
            if start is None or end is None or step is None or start == end:
                return None
            if not (0 <= start <= 99999 and 0 <= end <= 99999):
                return None
            span = abs(end - start)
            if step == 1 and span > 5:
                return None
            if step == 100 and (span % 100 != 0 or not 1 <= span // 100 <= 7):
                return None
            if step == 1000 and (span % 1000 != 0 or not 1 <= span // 1000 <= 7):
                return None
            if step not in {1, 100, 1000}:
                return None
            return 1, span // step + 1
        if mode == "groups":
            boxes = _as_int(beat.get("n"))
            if boxes is None or not 1 <= boxes <= 6:
                return None
            return 1, boxes
        return None
    if scene == "estimate_group":
        reference = _as_int(beat.get("reference"))
        if reference is not None:
            # P2 reference check lands one running total per group on line 2.
            # The 11–29 count stays on its own line and is not this branch.
            if str(beat.get("part") or "").strip() != "check":
                return None
            count = _as_int(beat.get("count"))
            references = _ESTIMATE_REFERENCES
            estimate_totals = _estimate_totals
            if references is None:
                raise TypeError("argument of type 'NoneType' is not iterable")
            if estimate_totals is None:
                raise TypeError("'NoneType' object is not callable")
            if reference not in references or count is None:
                return None
            totals = estimate_totals(reference, count)
            if not totals or len(totals) > 6:
                return None
            return 1, len(totals)
        if str(beat.get("part") or "").strip() != "count":
            return None
        count = _as_int(beat.get("count"))
        if count is None or not 11 <= count <= 29 or count % 10 == 0:
            return None
        tens, ones = divmod(count, 10)
        return 0, tens + ones
    if scene == "row_match":
        if str(beat.get("part") or "").strip() != "gap":
            return None
        a, b = _as_int(beat.get("a")), _as_int(beat.get("b"))
        if a is None or b is None or a == b:
            return None
        return 0, abs(a - b)
    if scene == "shape_line":
        if str(beat.get("part") or "").strip() != "marks":
            return None
        count = _as_int(beat.get("n")) or 3
        if not 1 <= count <= 4:
            return None
        return 1, count
    if scene == "flat_shape":
        if str(beat.get("part") or "one").strip() != "one":
            return None
        sides = {"triangle": 3, "quad": 4, "pentagon": 5, "hexagon": 6}.get(str(beat.get("kind") or "").strip())
        if not sides:
            return None
        return 1, sides
    if scene == "lesson_takeaway":
        # A ten-frame recap counts the three ones on its last line
        # ("Find the ten first. Then count the rest.").
        if _motif(beat) == "ten_frame" and str(beat.get("s4_en") or "").strip():
            return 3, 3
        # A counters recap counts on its first line ("… one, two, three, four, five.").
        count = _as_int(beat.get("count"))
        if count is None or count < 1:
            return None
        return 0, count
    return None


def count_marks(words: Any, step_start: float, step_dur: float, n: int) -> list[float] | None:
    """Offsets inside one step for ``n`` count landings, from TTS word starts.

    A count line is often a short lead-in and then one word per number, so the
    last ``n`` words that begin inside the step are the count. Returns None
    when the sidecar does not have that many words; the scene then spaces the
    motions evenly across the step. Audio is never trimmed.
    """
    n = int(n)
    if n <= 0 or step_dur <= 0 or not words:
        return None
    begin = float(step_start)
    end = begin + float(step_dur)
    inside: list[float] = []
    for word in words:
        if not isinstance(word, dict):
            continue
        try:
            start_raw: Any = word.get("start")
            start = float(start_raw)
        except (TypeError, ValueError):
            continue
        if begin - 0.08 <= start < end - 0.04:
            inside.append(start)
    if len(inside) < n:
        return None
    chosen = inside[-n:]
    offsets = [max(0.0, start - begin) for start in chosen]
    if any(offsets[i] > offsets[i + 1] + 1e-6 for i in range(len(offsets) - 1)):
        return None
    if offsets[-1] >= float(step_dur):
        return None
    return offsets


_EN_NUMBER = {
    0: "zero",
    1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six",
    7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven", 12: "twelve",
    13: "thirteen", 14: "fourteen", 15: "fifteen", 16: "sixteen",
    17: "seventeen", 18: "eighteen",
}
_CJK_NUMBER = {
    0: ("零",),
    1: ("一",),
    2: ("二", "两", "兩"),
    3: ("三",),
    4: ("四",),
    5: ("五",),
    6: ("六",),
    7: ("七",),
    8: ("八",),
    9: ("九",),
    10: ("十",),
    11: ("十一",),
    12: ("十二",),
    13: ("十三",),
    14: ("十四",),
    15: ("十五",),
    16: ("十六",),
    17: ("十七",),
    18: ("十八",),
}


def _spoken_number(text: str, n: int) -> bool:
    """True when a TTS word is the number ``n`` in English or Chinese."""
    raw = str(text or "").strip().strip(".,!?;:。？，、")
    if not raw or n not in _EN_NUMBER:
        return False
    if raw.lower() == _EN_NUMBER[n] or raw == str(n):
        return True
    # "None are left" is zero. The counters still leave on "four" and the
    # difference lands on this word.
    if n == 0 and raw.lower() == "none":
        return True
    core = raw
    for suffix in ("个", "個"):
        if core.endswith(suffix) and len(core) > len(suffix):
            core = core[: -len(suffix)]
            break
    return core in _CJK_NUMBER[n]


def removal_marks(words: Any, step_start: float, step_dur: float, covered: int, kept: int) -> list[float] | None:
    """Offsets for a part leaving, then the part that stays.

    The first word in the step that names ``covered`` is the departure.
    The next word that names ``kept`` is the amount left. Returns None when
    either word is missing, and the scene then shares the step evenly.
    """
    if step_dur <= 0 or not words:
        return None
    begin = float(step_start)
    end = begin + float(step_dur)
    covered_at = None
    kept_at = None
    for word in words:
        if not isinstance(word, dict):
            continue
        try:
            start_raw: Any = word.get("start")
            start = float(start_raw)
        except (TypeError, ValueError):
            continue
        if not (begin - 0.08 <= start < end - 0.04):
            continue
        text = str(word.get("text") or "")
        if covered_at is None and _spoken_number(text, int(covered)):
            covered_at = start
            continue
        if covered_at is not None and _spoken_number(text, int(kept)):
            kept_at = start
            break
    if covered_at is None or kept_at is None:
        return None
    offsets = [max(0.0, covered_at - begin), max(0.0, kept_at - begin)]
    if offsets[1] < offsets[0] or offsets[-1] >= float(step_dur):
        return None
    return offsets

