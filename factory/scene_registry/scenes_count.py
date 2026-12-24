"""Counting scenes: one ten through part-whole."""

from __future__ import annotations

from typing import Any

# Static imports for names ruff cannot see through _pull.
from .core import (
    SceneKind,
    _as_int,
    _copy,
    crosses_ten,
    label_lang,
    ordinal_visits,
    ordinal_word,
    zh_cardinal,
)


from . import core as _core

def _pull(mod: Any) -> None:
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith('__') or value is None:
            continue
        dest.setdefault(key, value)

_pull(_core)


class OneTen(SceneKind):
    """Ten loose counters gather into one frame. The ones sit beside it."""

    name = "one_ten"
    steps = 4

    def problems(self, beat: dict) -> list[str]:
        count = _as_int(beat.get("count"))
        if count is None or not 10 <= count <= 20:
            return ["one_ten count must be an integer from 10 to 20."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        copy = _copy(lang)
        count_raw: Any = beat.get("count")
        count = int(count_raw)
        ones = 0 if count >= 20 else max(0, count - 10)
        return {
            "title": copy["full_frame"],
            "one_ten": copy["one_ten"],
            "ones": copy["ones"].format(n=ones) if ones else "",
        }

    def parameters(self, beat: dict) -> dict:
        count_raw: Any = beat.get("count")
        return {"count": int(count_raw)}


class TenAndOnes(SceneKind):
    """A full ten-frame, the ones beside it, and the number sentence.

    ``count: 20`` draws two full frames and ``20 = 10 + 10``.
    """

    name = "ten_and_ones"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        count = _as_int(beat.get("count"))
        if count is None or not 10 <= count <= 20:
            return ["ten_and_ones count must be an integer from 10 to 20."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        copy = _copy(lang)
        count_raw: Any = beat.get("count")
        count = int(count_raw)
        ones = 0 if count >= 20 else max(0, count - 10)
        if count >= 20:
            equation = ["20", "=", "10", "+", "10"]
            ten_label = copy["two_tens"]
        elif ones == 0:
            equation = ["10", "=", "10", "+", "0"]
            ten_label = copy["one_ten"]
        else:
            equation = [str(count), "=", "10", "+", str(ones)]
            ten_label = copy["one_ten"]
        return {
            "title": copy["ten_title"],
            "one_ten": ten_label,
            "ones": copy["ones"].format(n=ones) if ones else "",
            "equation": equation,
        }

    def parameters(self, beat: dict) -> dict:
        count_raw: Any = beat.get("count")
        return {"count": int(count_raw)}


class MakeTen(SceneKind):
    """Move ones into the empty cells of a ten-frame, then read what is left."""

    name = "make_ten"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        a = _as_int(beat.get("a"))
        b = _as_int(beat.get("b"))
        if a is None or b is None or not (1 <= a <= 9 and 1 <= b <= 12 and (10 - a) <= b and a + b <= 20):
            return ["make_ten needs a from 1 to 9 and enough b to fill the ten without passing 20."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        copy = _copy(lang)
        a_raw: Any = beat.get("a")
        b_raw: Any = beat.get("b")
        a = int(a_raw)
        b = int(b_raw)
        move = 10 - a
        rest = b - move
        return {
            "title": copy["make_title"],
            "equation1": [str(a), "+", str(move), "=", "10"],
            "equation2": ["10", "+", str(rest), "=", str(a + b)],
        }

    def parameters(self, beat: dict) -> dict:
        a_raw: Any = beat.get("a")
        b_raw: Any = beat.get("b")
        return {"a": int(a_raw), "b": int(b_raw)}


class CountObjects(SceneKind):
    """Counters light one by one, move without changing the total, or show 0.

    ``mode`` is ``count``, ``rearrange``, or ``zero``. ``count`` is how many
    counters (1–20), or 0 when the tray is empty.
    """

    name = "count_objects"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode not in {"count", "rearrange", "zero"}:
            return [f"count_objects mode must be count, rearrange, or zero, not {mode!r}."]
        count = _as_int(beat.get("count"))
        if mode == "zero":
            if count != 0:
                return ["count_objects mode zero needs count 0 (an empty tray)."]
            return []
        if count is None or not 1 <= count <= 20:
            return [f"count_objects mode {mode} needs a count from 1 to 20."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        copy = _copy(lang)
        mode = str(beat.get("mode") or "").strip()
        count = _as_int(beat.get("count"))
        count = 0 if count is None else count
        if mode == "zero":
            title, note = copy["empty_tray"], copy["zero_word"]
            answer = "0"
        elif mode == "rearrange":
            title, note = copy["moved"], copy["still"].format(n=count)
            answer = str(count)
        else:
            title, note = copy["count_title"], copy["last_number"]
            answer = str(count)
        return {
            "title": title,
            "question": copy["how_many"],
            "touch": copy["touch_once"],
            "note": note,
            "answer": answer,
            "mode": mode,
        }

    def parameters(self, beat: dict) -> dict:
        count_raw: Any = beat.get("count")
        return {"mode": str(beat.get("mode") or "").strip(), "count": int(count_raw)}


class NumberTrack(SceneKind):
    """A number track and a marker that hops on or back, including across 10.

    ``low`` and ``high`` are the track ends (default classroom track: 0 to 20).
    ``start`` and ``end`` are where the marker begins and where it lands.
    """

    name = "number_track"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        low, high = _as_int(beat.get("low")), _as_int(beat.get("high"))
        start, end = _as_int(beat.get("start")), _as_int(beat.get("end"))
        if None in (low, high, start, end):
            return ["number_track needs integer low, high, start, and end."]
        if not (0 <= low < high <= 30) or (high - low) > 20:
            return ["number_track needs 0 <= low < high <= 30, with at most 20 steps on the track."]
        if not (low <= start <= high and low <= end <= high):
            return [f"number_track start and end must lie on the track from {low} to {high}."]
        if start == end:
            return ["number_track start and end must be different, so the marker can hop."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        copy = _copy(lang)
        start_raw: Any = beat.get("start")
        end_raw: Any = beat.get("end")
        start = int(start_raw)
        end = int(end_raw)
        onward = end > start
        return {
            "title": copy["on_title"] if onward else copy["back_title"],
            "step": copy["one_more"] if onward else copy["one_less"],
            "cross": copy["cross_ten"] if crosses_ten(start, end) else "",
            "start_at": copy["start_at"].format(n=start),
            "answer": str(end),
        }

    def parameters(self, beat: dict) -> dict:
        start_raw: Any = beat.get("start")
        end_raw: Any = beat.get("end")
        low_raw: Any = beat.get("low")
        high_raw: Any = beat.get("high")
        start = int(start_raw)
        end = int(end_raw)
        return {
            "low": int(low_raw),
            "high": int(high_raw),
            "start": start,
            "end": end,
            "crosses_ten": crosses_ten(start, end),
        }


class OrdinalRow(SceneKind):
    """A row of tokens. One is marked. Count a place, or count how many.

    ``n`` is how many tokens (1–20). ``mark`` is the marked token, 1-based
    from the left, so it stays put when the count starts at the other end.
    ``direction`` is ``left`` or ``right``. ``mode`` ``ordinal`` pops place
    labels up to that token. ``mode`` ``total`` counts every token and shows
    how many. A later lesson can reuse the same scene with a different row.
    """

    name = "ordinal_row"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        n = _as_int(beat.get("n"))
        mark = _as_int(beat.get("mark"))
        direction = str(beat.get("direction") or "").strip()
        mode = str(beat.get("mode") or "").strip()
        problems: list[str] = []
        if n is None or not 1 <= n <= 20:
            problems.append("ordinal_row n must be an integer from 1 to 20.")
        if direction not in {"left", "right"}:
            problems.append(f"ordinal_row direction must be left or right, not {direction!r}.")
        if mode not in {"ordinal", "total"}:
            problems.append(f"ordinal_row mode must be ordinal or total, not {mode!r}.")
        if n is not None and 1 <= n <= 20:
            if mark is None or not 1 <= mark <= n:
                problems.append(f"ordinal_row mark must be an integer from 1 to {n}.")
        elif mark is None:
            problems.append("ordinal_row needs an integer mark.")
        return problems

    def labels(self, beat: dict, lang: str) -> dict:
        copy = _copy(lang)
        n_raw: Any = beat.get("n")
        mark_raw: Any = beat.get("mark")
        n = int(n_raw)
        mark = int(mark_raw)
        direction = str(beat.get("direction") or "").strip()
        mode = str(beat.get("mode") or "").strip()
        places = len(ordinal_visits(n, mark, direction, mode))
        if mode == "total":
            words = [zh_cardinal(i) if label_lang(lang) != "en" else str(i) for i in range(1, places + 1)]
            title = copy["how_many_title"]
            note = copy["how_many"]
            answer = zh_cardinal(n) if label_lang(lang) != "en" else str(n)
        else:
            words = [ordinal_word(lang, i) for i in range(1, places + 1)]
            title = copy["place_title"]
            note = copy["from_left"] if direction == "left" else copy["from_right"]
            answer = words[-1] if words else ""
        out: dict[str, Any] = {
            "title": title,
            "note": note,
            "answer": answer,
            "ordinals": words,
            "mode": mode,
            "direction": direction,
            "n": n,
            "mark": mark,
        }
        if beat.get("one_row"):
            out["one_row"] = True
        return out

    def parameters(self, beat: dict) -> dict:
        n_raw: Any = beat.get("n")
        mark_raw: Any = beat.get("mark")
        out: dict[str, Any] = {
            "n": int(n_raw),
            "mark": int(mark_raw),
            "direction": str(beat.get("direction") or "").strip(),
            "mode": str(beat.get("mode") or "").strip(),
        }
        if beat.get("one_row"):
            out["one_row"] = True
        return out


class PairCounters(SceneKind):
    """Counters slide into pairs. One leftover counter is marked.

    ``n`` is how many counters (0–20). ``n // 2`` pairs form on the second
    spoken line, and ``n % 2`` stays alone. A later lesson can reuse the
    scene with a different count.
    """

    name = "pair_counters"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        n = _as_int(beat.get("n"))
        if n is None or not 0 <= n <= 20:
            return ["pair_counters n must be an integer from 0 to 20."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        copy = _copy(lang)
        n_raw: Any = beat.get("n")
        n = int(n_raw)
        pairs, leftover = divmod(n, 2)
        if label_lang(lang) == "en":
            words = [str(i) for i in range(1, pairs + 1)]
        else:
            words = [zh_cardinal(i) for i in range(1, pairs + 1)]
        even = leftover == 0
        return {
            "title": copy["pair_title"],
            "note": copy["none_left"] if even else copy["one_left"],
            "answer": copy["even_word"] if even else copy["odd_word"],
            "pairs": words,
            "n": n,
            "pair_count": pairs,
            "leftover": leftover,
        }

    def parameters(self, beat: dict) -> dict:
        n_raw: Any = beat.get("n")
        return {"n": int(n_raw)}


def _part_bonds(beat: dict) -> list[list[int]] | None:
    """Takeaway cues. Each bond is ``[left, right]`` or ``[whole]``."""
    raw = (beat or {}).get("bonds")
    if not isinstance(raw, list) or not raw:
        return None
    bonds: list[list[int]] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or not item:
            return None
        nums = [_as_int(n) for n in item]
        if any(n is None for n in nums):
            return None
        bonds.append([int(n) for n in nums if n is not None])
    return bonds


def _part_bond_problems(beat: dict) -> list[str]:
    bonds = _part_bonds(beat)
    if bonds is None:
        return ["parts takeaway needs bonds, a list of [left, right] or [whole]."]
    if not 1 <= len(bonds) <= 4:
        return ["parts takeaway bonds must be 1 to 4 cues."]
    for bond in bonds:
        if len(bond) == 1:
            if not 1 <= bond[0] <= 18:
                return ["a parts whole must be an integer from 1 to 18."]
            continue
        if len(bond) != 2:
            return ["each parts bond is one whole or two parts."]
        a, b = bond
        if b < 0:
            if not 0 <= a <= 9 or not 1 <= -b <= 9 or not 1 <= a - b <= 18:
                return ["a removed part is a negative right-hand count from -1 to -9 beside a kept part from 0 to 9."]
            continue
        if not 0 <= a <= 9 or not 0 <= b <= 9 or not 1 <= a + b <= 18:
            return ["parts bonds use parts from 0 to 9 whose sum is from 1 to 18."]
    return []


def _part_word(lang: str, n: int) -> str:
    if label_lang(lang) == "en":
        return str(int(n))
    return zh_cardinal(n)


def _part_pair(beat: dict) -> tuple[int, int] | None:
    """The two parts. Each is 0–9, not both zero, and the whole is 1–18."""
    a = _as_int((beat or {}).get("a"))
    b = _as_int((beat or {}).get("b"))
    if a is None or b is None:
        return None
    return a, b


def _part_pair_problems(beat: dict) -> list[str]:
    pair = _part_pair(beat)
    if pair is None:
        return ["part_whole needs integers a and b."]
    a, b = pair
    if not 0 <= a <= 9 or not 0 <= b <= 9 or a + b < 1 or not 1 <= a + b <= 18:
        return ["part_whole a and b must be integers from 0 to 9, not both 0, whose sum is from 1 to 18."]
    whole = _as_int((beat or {}).get("whole"))
    if whole is not None and whole != a + b:
        return [f"part_whole whole must equal a + b ({a + b})."]
    return []


class PartWhole(SceneKind):
    """A whole splits into two coloured parts, then joins again.

    ``a`` and ``b`` are the parts (each 0–9, not both 0, sum 1–18). A part of
    0 is an empty mat. ``also`` is a second
    left-hand part of the same whole: the counters move, and the whole stays.
    ``cover`` is ``a`` or ``b``: that part is covered and the bond is read
    as a subtraction. ``leave`` is ``a`` or ``b``: that part moves away on
    the last line, landing on the spoken number words, and an empty circle
    stays where each counter was. The two part labels land on the spoken words.
    """

    name = "part_whole"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        found = _part_pair_problems(beat)
        if found:
            return found
        pair = _part_pair(beat)
        if pair is None:
            raise TypeError("cannot unpack non-iterable NoneType object")
        a, b = pair
        whole = a + b
        also = _as_int(beat.get("also")) if "also" in beat else None
        cover = str(beat.get("cover") or "").strip()
        if "also" in beat and (also is None or not 1 <= also <= whole - 1 or also == a):
            return [f"part_whole also must be an integer from 1 to {whole - 1}, other than {a}."]
        if cover and cover not in {"a", "b"}:
            return ["part_whole cover must be a or b."]
        leave = str(beat.get("leave") or "").strip()
        if leave and leave not in {"a", "b"}:
            return ["part_whole leave must be a or b."]
        if also is not None and cover:
            return ["part_whole uses either also or cover, not both."]
        if also is not None and leave:
            return ["part_whole uses either also or leave, not both."]
        if cover and leave:
            return ["part_whole uses either cover or leave, not both."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        copy = _copy(lang)
        pair = _part_pair(beat)
        if pair is None:
            raise TypeError("cannot unpack non-iterable NoneType object")
        a, b = pair
        whole = a + b
        also = _as_int(beat.get("also")) if "also" in beat else None
        cover = str(beat.get("cover") or "").strip()
        out: dict[str, Any] = {
            "title": copy["part_title"],
            "a": a,
            "b": b,
            "whole": whole,
            "left": _part_word(lang, a),
            "right": _part_word(lang, b),
            "whole_word": _part_word(lang, whole),
            "equation": [str(whole), "=", str(a), "+", str(b)],
            "cover": cover,
        }
        if also is not None:
            out["also"] = also
            out["also_left"] = _part_word(lang, also)
            out["also_right"] = _part_word(lang, whole - also)
            out["also_equation"] = [str(whole), "=", str(also), "+", str(whole - also)]
        leave = str(beat.get("leave") or "").strip()
        if leave in {"a", "b"}:
            out["leave"] = leave
        if cover in {"a", "b"} or leave in {"a", "b"}:
            which = cover if cover in {"a", "b"} else leave
            kept = b if which == "a" else a
            covered = a if which == "a" else b
            out["covered_equation"] = [str(whole), "-", str(covered), "=", str(kept)]
        return out

    def parameters(self, beat: dict) -> dict:
        pair = _part_pair(beat)
        if pair is None:
            raise TypeError("cannot unpack non-iterable NoneType object")
        a, b = pair
        params: dict[str, Any] = {"a": a, "b": b}
        if "also" in beat:
            params["also"] = _as_int(beat.get("also"))
        cover = str(beat.get("cover") or "").strip()
        if cover:
            params["cover"] = cover
        leave = str(beat.get("leave") or "").strip()
        if leave:
            params["leave"] = leave
        return params


_FRACTION_MODES = (
    "equal",
    "mark",
    "set",
    "bounds",
    "overlay",
    "compare",
    "join",
    "remove",
)
_FRACTION_TITLES = {
    "equal": {"en": "One whole strip", "zh": "一整条纸带", "zh_hk": "一整條紙帶"},
    "mark": {"en": "Marked parts", "zh": "标记的份", "zh_hk": "標記嘅份"},
    "set": {"en": "One whole set", "zh": "一组是一个整体", "zh_hk": "一組係一個整體"},
    "bounds": {"en": "None and all", "zh": "没有与全部", "zh_hk": "冇同全部"},
    "overlay": {"en": "Same-size strips", "zh": "同大的纸带", "zh_hk": "同大嘅紙帶"},
    "compare": {"en": "Compare the shares", "zh": "比较图中的份", "zh_hk": "比較圖中嘅份"},
    "join": {"en": "Join the shares", "zh": "合并图中的份", "zh_hk": "合併圖中嘅份"},
    "remove": {"en": "Remove a share", "zh": "取走图中的份", "zh_hk": "取走圖中嘅份"},
}


def _int_list(value) -> list[int] | None:
    """YAML list of positive whole numbers, or None when the field is unusable."""
    if not isinstance(value, (list, tuple)) or not value:
        return None
    found: list[int] = []
    for item in value:
        number = _as_int(item)
        if number is None or number < 1:
            return None
        found.append(number)
    return found


def _flag(beat: dict, key: str, default: bool) -> bool:
    if key not in (beat or {}):
        return default
    value = beat.get(key)
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    if text in {"1", "true", "yes"}:
        return True
    if text in {"0", "false", "no"}:
        return False
    return default


def fraction_model_plan(beat: dict) -> dict | None:
    """Resolved picture for one fraction_model beat. None when the beat is not ready."""
    mode = str((beat or {}).get("mode") or "").strip()
    if mode not in _FRACTION_MODES:
        return None
    numerals = _flag(beat or {}, "numerals", mode != "equal")
    plan: dict = {"mode": mode, "numerals": numerals}
    if mode == "equal":
        widths = _int_list((beat or {}).get("widths"))
        if widths is None or not 2 <= len(widths) <= 8:
            return None
        marked = _as_int((beat or {}).get("marked"))
        marked = 0 if marked is None else marked
        if not 0 <= marked <= len(widths):
            return None
        also = (beat or {}).get("also_widths")
        also_widths = None
        if also is not None:
            also_widths = _int_list(also)
            if also_widths is None or not 2 <= len(also_widths) <= 8:
                return None
        plan.update({
            "widths": widths,
            "marked": marked,
            "equal": len(set(widths)) == 1,
            "also_widths": also_widths,
            "ask": _flag(beat or {}, "ask", False),
        })
        return plan
    if mode in {"mark", "bounds"}:
        parts = _as_int((beat or {}).get("parts"))
        marked = _as_int((beat or {}).get("marked"))
        if parts is None or marked is None or not 2 <= parts <= 12 or not 0 <= marked <= parts:
            return None
        kind = str((beat or {}).get("kind") or "bar").strip() or "bar"
        if kind not in {"bar", "set"}:
            return None
        if mode == "bounds" and marked not in {0, parts}:
            return None
        plan.update({
            "parts": parts,
            "marked": marked,
            "kind": kind,
            "widths": [1] * parts,
            "whole": marked == parts,
            "zero": marked == 0,
        })
        also_parts = _as_int((beat or {}).get("also_parts"))
        also_marked = _as_int((beat or {}).get("also_marked"))
        also_kind = str((beat or {}).get("also_kind") or "").strip()
        if also_parts is not None or also_marked is not None or also_kind:
            if also_parts is None or also_marked is None:
                return None
            if not 2 <= also_parts <= 12 or not 0 <= also_marked <= also_parts:
                return None
            if mode == "bounds" and also_marked not in {0, also_parts}:
                return None
            if also_kind and also_kind not in {"bar", "set"}:
                return None
            plan["also_parts"] = also_parts
            plan["also_marked"] = also_marked
            plan["also_kind"] = also_kind or kind
        return plan
    if mode == "set":
        total = _as_int((beat or {}).get("total"))
        marked = _as_int((beat or {}).get("marked"))
        if total is None or marked is None or not 2 <= total <= 12 or not 0 <= marked <= total:
            return None
        plan.update({
            "total": total,
            "marked": marked,
            "parts": total,
            "kind": "set",
            "widths": [1] * total,
            "mix": _flag(beat or {}, "mix", False),
        })
        also_total = _as_int((beat or {}).get("also_total"))
        if also_total is not None:
            if not 2 <= also_total <= 12 or marked > also_total:
                return None
            plan["also_total"] = also_total
        return plan
    if mode in {"overlay", "compare"}:
        a_marked = _as_int((beat or {}).get("a_marked"))
        a_parts = _as_int((beat or {}).get("a_parts"))
        b_marked = _as_int((beat or {}).get("b_marked"))
        b_parts = _as_int((beat or {}).get("b_parts"))
        if None in (a_marked, a_parts, b_marked, b_parts):
            return None
        if not (2 <= a_parts <= 12 and 2 <= b_parts <= 12):
            return None
        if not (0 <= a_marked <= a_parts and 0 <= b_marked <= b_parts):
            return None
        same = a_marked * b_parts == b_marked * a_parts
        plan.update({
            "a_marked": a_marked,
            "a_parts": a_parts,
            "b_marked": b_marked,
            "b_parts": b_parts,
            "equivalent": same,
        })
        c_marked = _as_int((beat or {}).get("c_marked"))
        c_parts = _as_int((beat or {}).get("c_parts"))
        if c_marked is not None or c_parts is not None:
            if c_marked is None or c_parts is None:
                return None
            if not 2 <= c_parts <= 12 or not 0 <= c_marked <= c_parts:
                return None
            plan["c_marked"] = c_marked
            plan["c_parts"] = c_parts
            plan["triple"] = a_marked * c_parts == c_marked * a_parts and same
        plan["ask"] = _flag(beat or {}, "ask", False)
        return plan
    if mode == "join":
        parts = _as_int((beat or {}).get("parts"))
        a = _as_int((beat or {}).get("a"))
        b = _as_int((beat or {}).get("b"))
        if None in (parts, a, b) or not 2 <= parts <= 12:
            return None
        if a < 0 or b < 0 or a + b > parts:
            return None
        plan.update({"parts": parts, "a": a, "b": b, "joined": a + b, "widths": [1] * parts})
        if "c" in (beat or {}):
            c = _as_int((beat or {}).get("c"))
            if c is None or c < 0 or a + b + c > parts:
                return None
            plan["c"] = c
            plan["joined"] = a + b + c
        return plan
    parts = _as_int((beat or {}).get("parts"))
    marked = _as_int((beat or {}).get("marked"))
    removed = _as_int((beat or {}).get("removed"))
    if None in (parts, marked, removed) or not 2 <= parts <= 12:
        return None
    if not 0 <= marked <= parts or not 0 <= removed <= marked:
        return None
    left = marked - removed
    plan.update({
        "parts": parts,
        "marked": marked,
        "removed": removed,
        "left": left,
        "widths": [1] * parts,
    })
    if "removed_b" in (beat or {}):
        removed_b = _as_int((beat or {}).get("removed_b"))
        if removed_b is None or removed_b < 0 or removed + removed_b > marked:
            return None
        plan["removed_b"] = removed_b
        plan["left"] = marked - removed - removed_b
    return plan


class FractionModel(SceneKind):
    """Opt-in fraction strips and sets.

    ``mode`` is ``equal``, ``mark``, ``set``, ``bounds``, ``overlay``,
    ``compare``, ``join``, or ``remove``. Three spoken lines. ``equal``
    draws one outlined strip whose part widths show the amounts, including
    an unequal split. ``mark`` shades equal parts and can write the
    numerator and denominator. ``set`` outlines one whole set of counters.
    ``bounds`` shows none marked or every part marked. ``overlay`` lines up
    same-size strips. ``ask: true`` writes Yes or No under an equal-parts
    picture or a same-size pair. ``mix: true`` rearranges the same marked
    counters. ``compare``, ``join``, and ``remove`` stay ready for
    a later comparing or pictured-operation lesson. Optional ``c`` on
    ``join`` adds a third lettered share. Optional ``removed_b`` on
    ``remove`` crosses out a second removed group. Omitting those fields
    keeps the two-share pictures. Omitting this scene leaves every earlier
    scene unchanged.
    """

    name = "fraction_model"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode not in _FRACTION_MODES:
            return ["fraction_model mode must be equal, mark, set, bounds, overlay, compare, join, or remove."]
        if fraction_model_plan(beat) is None:
            return [f"fraction_model mode {mode} has a missing or out-of-range picture."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        mode = str(beat.get("mode") or "mark").strip()
        if mode not in _FRACTION_MODES:
            mode = "mark"
        title = _FRACTION_TITLES[mode].get(code, _FRACTION_TITLES[mode]["en"])
        out = {"title": title, "mode": mode}
        plan = fraction_model_plan(beat) if not self.problems(beat) else None
        if plan is None:
            return out
        out.update(plan)
        yes = {"en": "Yes", "zh": "是", "zh_hk": "係"}[code]
        no = {"en": "No", "zh": "否", "zh_hk": "唔係"}[code]
        zero = {"en": "Zero", "zh": "零", "zh_hk": "零"}[code]
        one = {"en": "One whole", "zh": "一个整体", "zh_hk": "一個整體"}[code]
        if mode == "equal":
            out["answer"] = (yes if plan["equal"] else no) if plan.get("ask") else ""
        elif mode == "bounds":
            out["answer"] = zero if plan["zero"] else one
        elif mode in {"overlay", "compare"}:
            out["answer"] = (yes if plan["equivalent"] else no) if plan.get("ask") else ""
        elif mode == "mark" or mode == "set":
            marked = plan["marked"]
            parts = plan["parts"]
            out["answer"] = f"{marked}/{parts}" if plan.get("numerals", True) else ""
        elif mode == "join":
            out["answer"] = str(plan["joined"])
        elif mode == "remove":
            out["answer"] = str(plan["left"])
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        params: dict = {"mode": mode}
        plan = fraction_model_plan(beat)
        if plan is None:
            return params
        for key, value in plan.items():
            if key == "mode" or value is None:
                continue
            params[key] = value
        return params

