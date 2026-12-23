"""Equal-groups planning helpers and step-mark scheduling."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

# Static imports for names ruff cannot see through _pull.
from .core import _as_int
from .scenes_count import _part_pair
from .layout import (
    count_event,
    count_marks,
    removal_marks,
)

from . import core as _core
from . import scenes_count as _scenes_count
from . import scenes_lesson as _scenes_lesson
from . import layout as _layout

def _pull(mod: Any) -> None:
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith('__') or value is None:
            continue
        dest.setdefault(key, value)

_pull(_core)
_pull(_scenes_count)
_pull(_scenes_lesson)
_pull(_layout)

# Bound by the package facade after every registry module is loaded.
step_count: Callable[[dict], int] | None = None


_EQUAL_MODES = ("groups", "unequal", "rearrange", "sentence", "array", "facts", "split", "zero", "table")
_SENTENCE_ACTIONS = ("write", "contrast", "story")
_ARRAY_ACTIONS = ("count", "turn", "pair", "parts", "fact", "story")
_FACT_ACTIONS = ("", "neighbour")
_SPLIT_OPS = ("+", "-")
_ZERO_ACTIONS = ("", "contrast")
_TABLE_ACTIONS = ("track", "blank", "pairs")


def _equal_counts(beat: dict) -> list[int] | None:
    raw = (beat or {}).get("counts")
    if not isinstance(raw, (list, tuple)) or not raw:
        return None
    nums = [_as_int(v) for v in raw]
    if any(n is None for n in nums):
        return None
    return [int(n) for n in nums if n is not None]


def equal_groups_moves(counts: list[int], each: int) -> list[int]:
    """New group index for each counter, in the order the trays are drawn.

    A counter stays when its group is one of the finished groups and that
    group still has room. Only the extras move. ``each`` must divide the total.
    """
    total = sum(int(n) for n in counts)
    groups = total // int(each)
    start: list[int] = []
    for group, count in enumerate(counts):
        start.extend([group] * int(count))
    target = [-1] * total
    filled = [0] * groups
    for index, group in enumerate(start):
        if group < groups and filled[group] < each:
            target[index] = group
            filled[group] += 1
    hole = 0
    for index in range(total):
        if target[index] >= 0:
            continue
        while hole < groups and filled[hole] >= each:
            hole += 1
        target[index] = hole
        filled[hole] += 1
    return target


def equal_groups_problems(beat: dict) -> list[str]:
    """Parameter errors for ``equal_groups``. Empty when the beat can be drawn."""
    mode = str((beat or {}).get("mode") or "").strip()
    if mode not in _EQUAL_MODES:
        return [f"equal_groups mode must be {', '.join(_EQUAL_MODES)}, not {mode!r}."]
    if mode == "groups":
        groups, each = _as_int(beat.get("groups")), _as_int(beat.get("each"))
        # 1 is one tray, or one counter in a tray. 2–10 still draws the old picture.
        if groups is None or each is None or not 1 <= groups <= 10 or not 1 <= each <= 10:
            return ["equal_groups mode groups needs groups from 1 to 10 and each from 1 to 10."]
        if groups * each > 40:
            return ["equal_groups mode groups stays within 40 counters."]
        kinds = str(beat.get("kinds") or "").strip()
        if not kinds:
            if "round" in beat or "square" in beat:
                return ["equal_groups mode groups uses round and square only with kinds: two."]
            return []
        if kinds != "two":
            return ["equal_groups mode groups kinds must be two, or omitted."]
        rnd, sq = _as_int(beat.get("round")), _as_int(beat.get("square"))
        if rnd is None or sq is None or rnd < 1 or sq < 1:
            return ["equal_groups kinds two needs round and square, each at least 1."]
        if rnd + sq != each:
            return ["equal_groups kinds two needs round plus square to equal each."]
        return []
    if mode == "unequal":
        counts = _equal_counts(beat)
        if counts is None or not 2 <= len(counts) <= 5 or any(not 1 <= n <= 10 for n in counts):
            return ["equal_groups mode unequal needs 2 to 5 counts, each from 1 to 10."]
        if len(set(counts)) == 1:
            return ["equal_groups mode unequal needs groups that are not all the same size."]
        if sum(counts) > 20:
            return ["equal_groups mode unequal stays within 20 counters."]
        return []
    if mode == "rearrange":
        counts = _equal_counts(beat)
        each = _as_int(beat.get("each"))
        if counts is None or not 2 <= len(counts) <= 5 or any(not 1 <= n <= 10 for n in counts):
            return ["equal_groups mode rearrange needs 2 to 5 counts, each from 1 to 10."]
        total = sum(counts)
        if total > 20:
            return ["equal_groups mode rearrange stays within 20 counters."]
        if each is None or not 2 <= each <= 10 or total % each != 0:
            return ["equal_groups mode rearrange needs each from 2 to 10, and each must divide the total."]
        groups = total // each
        if not 2 <= groups <= 6:
            return ["equal_groups mode rearrange makes 2 to 6 groups."]
        if counts == [each] * groups:
            return ["equal_groups mode rearrange changes the grouping."]
        return []
    if mode == "sentence":
        groups, each = _as_int(beat.get("groups")), _as_int(beat.get("each"))
        action = str(beat.get("action") or "write").strip()
        if groups is None or each is None or not 2 <= groups <= 6 or not 1 <= each <= 10:
            return ["equal_groups mode sentence needs groups from 2 to 6 and each from 1 to 10."]
        if groups * each > 40:
            return ["equal_groups mode sentence stays within 40 counters."]
        if action not in _SENTENCE_ACTIONS:
            return ["equal_groups mode sentence action must be write or contrast."]
        if groups + each == groups * each:
            return ["equal_groups mode sentence does not use 2 × 2, because 2 + 2 equals the product."]
        return []
    if mode == "array":
        rows, cols = _as_int(beat.get("rows")), _as_int(beat.get("cols"))
        action = str(beat.get("action") or "").strip()
        if rows is None or cols is None or not 1 <= rows <= 10 or not 1 <= cols <= 10:
            return ["equal_groups mode array needs rows from 1 to 10 and cols from 1 to 10."]
        if rows * cols > 80:
            return ["equal_groups mode array stays within 80 counters."]
        if action not in _ARRAY_ACTIONS:
            return ["equal_groups mode array action must be count, turn, pair, parts, fact, or story."]
        if action == "parts":
            k = _as_int(beat.get("k"))
            if k is None or not 1 <= k < rows:
                return ["equal_groups mode array action parts needs k from 1 to one less than the rows."]
        return []
    if mode == "split":
        return _split_problems(beat)
    if mode == "zero":
        return _zero_problems(beat)
    if mode == "table":
        return _table_problems(beat)
    each, groups, more = _as_int(beat.get("each")), _as_int(beat.get("groups")), _as_int(beat.get("more"))
    action = str(beat.get("action") or "").strip()
    if more is None:
        more = 0
    if each is None or groups is None or not 1 <= each <= 10 or not 1 <= groups <= 10:
        return ["equal_groups mode facts needs each from 1 to 10 and groups from 1 to 10."]
    if more not in {0, 1}:
        return ["equal_groups mode facts adds at most one more group."]
    if action not in _FACT_ACTIONS:
        return ["equal_groups mode facts action must be neighbour when it is set."]
    if action == "neighbour" and more != 1:
        return ["equal_groups mode facts action neighbour adds one group."]
    if groups + more > 10:
        return ["equal_groups mode facts stays within 10 groups."]
    if (groups + more) * each > 100:
        return ["equal_groups mode facts stays within 100 counters."]
    return []


def _split_problems(beat: dict) -> list[str]:
    """Bounds for a fact split. The number in each group stays ``b``."""
    a, b, k = _as_int(beat.get("a")), _as_int(beat.get("b")), _as_int(beat.get("k"))
    op = str(beat.get("op") or "+").strip()
    if op not in _SPLIT_OPS:
        return ["equal_groups mode split op must be + or -."]
    if b is None or not 2 <= b <= 10:
        return ["equal_groups mode split needs b from 2 to 10. That number stays in each group."]
    if op == "+":
        if a is None or k is None or not 2 <= a <= 10 or not 1 <= k < a:
            return ["equal_groups mode split with + needs a from 2 to 10 and k from 1 to a - 1."]
        if a * b > 100:
            return ["equal_groups mode split stays within 100 counters."]
        return []
    if a is None or k is None or not 2 <= a <= 9 or not a < k <= 10:
        return ["equal_groups mode split with - starts from k groups, k from a + 1 to 10, and keeps a groups."]
    if k * b > 100:
        return ["equal_groups mode split stays within 100 counters."]
    return []


def _product_tokens(raw: Any) -> list[str] | None:
    """Equation tokens for a table product. None when the cell is blank or invalid."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, str) and "+" in raw:
        left, right = raw.split("+", 1)
        a, b = _as_int(left), _as_int(right)
        if a is None or b is None or not 0 <= a <= 100 or not 0 <= b <= 100:
            return None
        return ["=", str(a), "+", str(b)]
    number = _as_int(raw)
    if number is None or not 0 <= number <= 100:
        return None
    return ["=", str(number)]


def _table_cells(beat: dict) -> tuple[list[dict], str | None]:
    """Parsed table cells, or an error string. At most four, so the row stays readable."""
    action = str((beat or {}).get("action") or "track").strip()
    raw = (beat or {}).get("cells")
    if action not in _TABLE_ACTIONS:
        return [], "equal_groups mode table action must be track, blank, or pairs."
    if not isinstance(raw, (list, tuple)) or not 1 <= len(raw) <= 4:
        return [], "equal_groups mode table needs 1 to 4 cells."
    if action == "pairs" and len(raw) != 4:
        return [], "equal_groups mode table action pairs needs 4 cells."
    if action == "track" and len(raw) > 3:
        return [], "equal_groups mode table action track shows at most 3 cells."
    cells: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            return [], "equal_groups mode table cells are a factor pair and an optional product."
        a, b = _as_int(item[0]), _as_int(item[1])
        if a is None or b is None or not 0 <= a <= 10 or not 0 <= b <= 10:
            return [], "equal_groups mode table factors are from 0 to 10."
        product = _product_tokens(item[2]) if len(item) > 2 else None
        if action == "track" and product is None:
            return [], "equal_groups mode table action track needs a product in each cell."
        if action != "blank" and len(item) > 2 and item[2] not in (None, "") and product is None:
            return [], "equal_groups mode table product must be a number up to 100, or a sum like 42+7."
        blank = action == "blank" or product is None
        cells.append({
            "a": int(a),
            "b": int(b),
            "times": [str(int(a)), "×", str(int(b))],
            "product": [] if blank else product,
            "blank": blank,
        })
    return cells, None


def _table_problems(beat: dict) -> list[str]:
    _cells, error = _table_cells(beat)
    return [error] if error else []


def _zero_problems(beat: dict) -> list[str]:
    """Empty trays (n × 0) or no trays (0 × n), including 0 × 0.

    ``contrast`` is n empty trays beside n × 0 = 0 and n + 0 = n.
    """
    groups, each = _as_int(beat.get("groups")), _as_int(beat.get("each"))
    action = str(beat.get("action") or "").strip()
    if action not in _ZERO_ACTIONS:
        return ["equal_groups mode zero action must be contrast when it is set."]
    if groups is None or each is None or not 0 <= groups <= 10 or not 0 <= each <= 10:
        return ["equal_groups mode zero needs groups and each from 0 to 10."]
    if groups != 0 and each != 0:
        return ["equal_groups mode zero needs a factor of 0."]
    if action == "contrast" and (groups < 1 or each != 0):
        return ["equal_groups mode zero contrast shows empty trays: groups from 1 to 10 and each 0."]
    return []


def equal_groups_plan(beat: dict) -> dict[str, Any]:
    """Numbers the ``equal_groups`` scene draws. The beat must already be valid."""
    problems = equal_groups_problems(beat)
    if problems:
        raise ValueError(problems[0])
    mode = str(beat.get("mode") or "").strip()
    if mode == "groups":
        groups, each = int(beat["groups"]), int(beat["each"])
        grouped = {
            "mode": mode,
            "groups": groups,
            "each": each,
            "counts": [each] * groups,
            "total": groups * each,
            "steps": 3,
        }
        # Omitting kinds keeps the earlier plan, including every existing groups beat.
        if str(beat.get("kinds") or "").strip() == "two":
            grouped["kinds"] = "two"
            grouped["round"] = int(beat["round"])
            grouped["square"] = int(beat["square"])
        return grouped
    if mode == "unequal":
        counts = _equal_counts(beat) or []
        return {
            "mode": mode,
            "counts": counts,
            "total": sum(counts),
            "equal": False,
            "steps": 3,
        }
    if mode == "rearrange":
        counts = _equal_counts(beat) or []
        each = int(beat["each"])
        total = sum(counts)
        groups = total // each
        return {
            "mode": mode,
            "counts": counts,
            "each": each,
            "groups": groups,
            "total": total,
            "target": [each] * groups,
            "moves": equal_groups_moves(counts, each),
            "steps": 3,
        }
    if mode == "sentence":
        groups, each = int(beat["groups"]), int(beat["each"])
        action = str(beat.get("action") or "write").strip()
        total = groups * each
        return {
            "mode": mode,
            "action": action,
            "groups": groups,
            "each": each,
            "counts": [each] * groups,
            "total": total,
            "addends": [each] * groups,
            "times": [groups, each, total],
            "swapped": [each, groups, total],
            "plus": [groups, each, groups + each],
            "steps": 3,
        }
    if mode == "array":
        rows, cols = int(beat["rows"]), int(beat["cols"])
        action = str(beat.get("action") or "").strip()
        plan: dict[str, Any] = {
            "mode": mode,
            "action": action,
            "rows": rows,
            "cols": cols,
            "total": rows * cols,
            "row_totals": [cols * i for i in range(1, rows + 1)],
            "col_totals": [rows * i for i in range(1, cols + 1)],
            "turned_rows": cols,
            "turned_cols": rows,
            "steps": 3,
        }
        if action == "parts":
            k = int(beat["k"])
            part1 = k * cols
            part2 = (rows - k) * cols
            plan["k"] = k
            plan["part1"] = part1
            plan["part2"] = part2
            plan["sum"] = [part1, part2, part1 + part2]
        return plan
    if mode == "split":
        return _split_plan(beat)
    if mode == "zero":
        groups, each = int(beat["groups"]), int(beat["each"])
        action = str(beat.get("action") or "").strip()
        if each == 0:
            times = [groups, 0, 0]
        else:
            times = [0, each, 0]
        plan = {
            "mode": mode,
            "action": action,
            "groups": groups,
            "each": each,
            "times": times,
            "total": 0,
            "steps": 3,
        }
        if action == "contrast":
            plan["plus"] = [groups, 0, groups]
        return plan
    if mode == "table":
        cells, error = _table_cells(beat)
        if error:
            raise ValueError(error)
        return {
            "mode": mode,
            "action": str(beat.get("action") or "track").strip(),
            "cells": cells,
            "methods": bool(beat.get("methods")),
            "steps": 3,
        }
    each, groups = int(beat["each"]), int(beat["groups"])
    more = _as_int(beat.get("more"))
    more = 0 if more is None else more
    built = groups + more
    action = str(beat.get("action") or "").strip()
    plan = {
        "mode": mode,
        "each": each,
        "groups": groups,
        "more": more,
        "total": groups * each,
        "next_total": built * each,
        "skip": [each * i for i in range(1, groups + 1)],
        "next_skip": [each * i for i in range(1, built + 1)],
        "fact": [groups, each, groups * each],
        "next_fact": [built, each, built * each],
        "steps": 3,
    }
    if action == "neighbour":
        plan["action"] = action
        plan["bridge"] = [groups * each, each, built * each]
    return plan


def _split_plan(beat: dict) -> dict[str, Any]:
    """Numbers for a fact split. ``op`` ``-`` starts at ``k`` groups and removes whole groups."""
    a, b, k = int(beat["a"]), int(beat["b"]), int(beat["k"])
    op = str(beat.get("op") or "+").strip()
    if op == "-":
        start_total = k * b
        drop = k - a
        drop_total = drop * b
        product = a * b
        return {
            "mode": "split",
            "op": op,
            "a": a,
            "b": b,
            "k": k,
            "rows": k,
            "cols": b,
            "keep": a,
            "drop": drop,
            "part1": start_total,
            "part2": drop_total,
            "total": product,
            "double": False,
            "start_fact": [k, b, start_total],
            "minus": [start_total, drop_total, product],
            "fact": [a, b, product],
            "steps": 3,
        }
    part1 = k * b
    part2 = (a - k) * b
    product = a * b
    return {
        "mode": "split",
        "op": op,
        "a": a,
        "b": b,
        "k": k,
        "rows": a,
        "cols": b,
        "keep": k,
        "drop": a - k,
        "part1": part1,
        "part2": part2,
        "total": product,
        "double": k * 2 == a,
        "sum": [part1, part2, product],
        "fact": [a, b, product],
        "steps": 3,
    }


def _times_tokens(factors: list[int]) -> list[str]:
    left, right, product = factors
    return [str(left), "×", str(right), "=", str(product)]


def _sum_tokens(values: list[int], total: int) -> list[str]:
    tokens: list[str] = []
    for index, value in enumerate(values):
        if index:
            tokens.append("+")
        tokens.append(str(value))
    tokens.extend(["=", str(total)])
    return tokens


def equal_groups_counts(beat: dict) -> list[tuple[int, int]]:
    """(step index, landings) for a skip-count or a row and column count.

    Other ``equal_groups`` beats keep an even motion. Audio is never trimmed.
    """
    if str((beat or {}).get("scene") or "").strip() != "equal_groups":
        return []
    if equal_groups_problems(beat):
        return []
    plan = equal_groups_plan(beat)
    if plan["mode"] == "facts":
        return [(0, int(plan["groups"]))]
    if plan["mode"] == "array" and plan.get("action") == "count":
        return [(1, int(plan["rows"])), (2, int(plan["cols"]))]
    return []


def schedule_marks(beat: dict, durations: list[float], words: Any) -> list[list[float]]:
    """Per-step landing offsets. An empty list means even spacing for that step."""
    count_steps = step_count
    if count_steps is None:
        raise TypeError("'NoneType' object is not callable")
    n_steps = count_steps(beat)
    marks: list[list[float]] = [[] for _ in range(n_steps)]
    event = count_event(beat)
    if event and durations:
        index, n = event
        if 0 <= index < len(durations):
            found = count_marks(words, sum(float(d) for d in durations[:index]), float(durations[index]), n)
            if found:
                marks[index] = [round(float(x), 3) for x in found]
    for index, n in equal_groups_counts(beat):
        if not durations or not 0 <= index < len(durations) or marks[index]:
            continue
        found = count_marks(words, sum(float(d) for d in durations[:index]), float(durations[index]), n)
        if found:
            marks[index] = [round(float(x), 3) for x in found]
    leave = str((beat or {}).get("leave") or "").strip()
    pair = _part_pair(beat) if str((beat or {}).get("scene") or "") == "part_whole" else None
    if leave in {"a", "b"} and pair and durations and len(durations) >= 3:
        a, b = pair
        covered = a if leave == "a" else b
        kept = b if leave == "a" else a
        found = removal_marks(words, sum(float(d) for d in durations[:2]), float(durations[2]), covered, kept)
        if found:
            marks[2] = [round(float(x), 3) for x in found]
    return marks

