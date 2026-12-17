#!/usr/bin/env python3
"""Registry of parameterised animated scenes.

Drawing stays in ``anim.py`` and imports Manim only when a lesson renders.
This module checks the YAML and builds the on-screen label table. Importing
it does not import Manim, so slide lessons never need the optional install.

Add a scene in four steps:

1. Subclass :class:`SceneKind`. Set ``name`` and ``steps``. Implement
   ``problems`` (parameter errors), ``labels`` (per-language on-screen
   strings), and ``parameters`` (values stored in the cache key).
2. ``register`` an instance. Order in :data:`REGISTRY` is the documented order.
3. Draw the scene in ``anim._scene_types`` under the same ``name``. One
   narration line (``s1``, ``s2``, …) is one motion. ``steps`` is how many.
4. Add the YAML fields and an example to ``docs/ANIMATED_SCENES.md``.

``title_card`` and ``takeaway`` are slide visuals. They are not in this
registry. A beat chooses one or the other with ``visual``.
"""

from __future__ import annotations


def label_lang(lang: str) -> str:
    """On-screen language: en, zh (简体), or zh_hk (繁體)."""
    key = str(lang or "en").strip().lower().replace("-", "_")
    if key in {"zh_hk", "hk", "yue", "zh_yue"}:
        return "zh_hk"
    if key in {"zh", "zh_cn", "zhcn", "zh_hans", "cmn"}:
        return "zh"
    return "en"


def _as_int(value):
    """YAML integer, or None when the field is missing or not a whole number."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if text.startswith(("+", "-")):
            rest = text[1:]
            if rest.isdigit():
                return int(text)
            return None
        if text.isdigit():
            return int(text)
    return None


def en_ordinal(n: int) -> str:
    """1st, 2nd, 3rd, 4th, including the teens."""
    n = int(n)
    if 10 <= (n % 100) <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def zh_cardinal(n: int) -> str:
    """一 … 二十. Used inside 第一, 第二, and the spoken count labels."""
    n = int(n)
    digits = "零一二三四五六七八九"
    if n < 10:
        return digits[n]
    if n == 10:
        return "十"
    if n < 20:
        return "十" + digits[n - 10]
    if n == 20:
        return "二十"
    return str(n)


def zh_ordinal(n: int) -> str:
    return "第" + zh_cardinal(n)


def ordinal_word(lang: str, n: int) -> str:
    if label_lang(lang) == "en":
        return en_ordinal(n)
    return zh_ordinal(n)


def ordinal_visits(n: int, mark: int, direction: str, mode: str) -> list[int]:
    """0-based token indexes in the order they are counted.

    ``mark`` is 1-based from the left, so the same token stays put when the
    count starts at the other end. ``mode`` ``total`` visits every token.
    ``ordinal`` stops on the marked token.
    """
    order = list(range(int(n)))
    if str(direction) == "right":
        order.reverse()
    if str(mode) == "total":
        return order
    return order[: order.index(int(mark) - 1) + 1]


def crosses_ten(start: int, end: int) -> bool:
    """True when a hop from start to end passes the 10 boundary."""
    lo, hi = (start, end) if start <= end else (end, start)
    return lo < 10 < hi


def _copy(lang: str) -> dict[str, str]:
    """On-screen phrases. zh is 简体. zh_hk is 繁體, including spoken Cantonese."""
    table = {
        "en": {
            "ten_title": "A ten and some ones",
            "one_ten": "one ten",
            "two_tens": "two tens",
            "ones": "{n} ones",
            "make_title": "Make ten",
            "full_frame": "A full frame is one ten",
            "count_title": "Count each one",
            "touch_once": "Touch once",
            "how_many": "How many?",
            "last_number": "The last number",
            "still": "Still {n}",
            "moved": "Same counters",
            "empty_tray": "Empty tray",
            "zero_word": "zero",
            "on_title": "Count on",
            "back_title": "Count back",
            "one_more": "One more",
            "one_less": "One less",
            "cross_ten": "Cross ten",
            "start_at": "Start at {n}",
            "grade": "P1",
            "place_title": "Which place?",
            "how_many_title": "How many?",
            "from_left": "From the left",
            "from_right": "From the right",
            "pair_title": "Make pairs",
            "none_left": "All in pairs",
            "one_left": "One left over",
            "even_word": "Even",
            "odd_word": "Odd",
            "part_title": "Two parts",
        },
        "zh": {
            "ten_title": "一个十和一些一",
            "one_ten": "一个十",
            "two_tens": "两个十",
            "ones": "{n}个一",
            "make_title": "凑成十",
            "full_frame": "满框就是一个十",
            "count_title": "逐个点清楚",
            "touch_once": "每个只点一次",
            "how_many": "有几个？",
            "last_number": "最后的数",
            "still": "还是{n}个",
            "moved": "还是这些",
            "empty_tray": "空盘",
            "zero_word": "零",
            "on_title": "接着数",
            "back_title": "倒着数",
            "one_more": "多一个",
            "one_less": "少一个",
            "cross_ten": "跨过十",
            "start_at": "从{n}开始",
            "grade": "小一",
            "place_title": "第几个？",
            "how_many_title": "有多少个？",
            "from_left": "从左边",
            "from_right": "从右边",
            "pair_title": "两个配成一对",
            "none_left": "全部配成对",
            "one_left": "剩下一个",
            "even_word": "双数",
            "odd_word": "单数",
            "part_title": "两部分",
        },
        "zh_hk": {
            "ten_title": "一個十和一些一",
            "one_ten": "一個十",
            "two_tens": "兩個十",
            "ones": "{n}個一",
            "make_title": "湊成十",
            "full_frame": "滿框就係一個十",
            "count_title": "逐個指清楚",
            "touch_once": "每個只指一次",
            "how_many": "有幾多個？",
            "last_number": "最後嘅數",
            "still": "仲係{n}個",
            "moved": "仲係呢啲",
            "empty_tray": "空盤",
            "zero_word": "零",
            "on_title": "順住數",
            "back_title": "倒轉數",
            "one_more": "多一個",
            "one_less": "少一個",
            "cross_ten": "跨過十",
            "start_at": "由{n}開始",
            "grade": "小一",
            "place_title": "第幾個？",
            "how_many_title": "有幾多個？",
            "from_left": "由左邊",
            "from_right": "由右邊",
            "pair_title": "兩個配成一對",
            "none_left": "全部配成對",
            "one_left": "剩低一個",
            "even_word": "雙數",
            "odd_word": "單數",
            "part_title": "兩部分",
        },
    }
    return table[label_lang(lang)]


class SceneKind:
    """One parameterised scene. Subclasses validate, label, and name parameters."""

    name = ""
    steps = 3

    def step_count(self, beat: dict) -> int:
        return self.steps

    def problems(self, beat: dict) -> list[str]:
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        return {}

    def parameters(self, beat: dict) -> dict:
        """JSON-friendly values that change the picture. Included in the cache key."""
        return {}


REGISTRY: dict[str, SceneKind] = {}


def register(kind: SceneKind) -> SceneKind:
    REGISTRY[kind.name] = kind
    return kind


def _filled(beat: dict, suffix: str, n: int) -> list[str]:
    missing = []
    for i in range(1, n + 1):
        key = f"s{i}_{suffix}"
        if not str(beat.get(key) or "").strip():
            missing.append(key)
    return missing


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
        count = int(beat.get("count"))
        ones = 0 if count >= 20 else max(0, count - 10)
        return {
            "title": copy["full_frame"],
            "one_ten": copy["one_ten"],
            "ones": copy["ones"].format(n=ones) if ones else "",
        }

    def parameters(self, beat: dict) -> dict:
        return {"count": int(beat.get("count"))}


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
        count = int(beat.get("count"))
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
        return {"count": int(beat.get("count"))}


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
        a = int(beat.get("a"))
        b = int(beat.get("b"))
        move = 10 - a
        rest = b - move
        return {
            "title": copy["make_title"],
            "equation1": [str(a), "+", str(move), "=", "10"],
            "equation2": ["10", "+", str(rest), "=", str(a + b)],
        }

    def parameters(self, beat: dict) -> dict:
        return {"a": int(beat.get("a")), "b": int(beat.get("b"))}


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
        return {"mode": str(beat.get("mode") or "").strip(), "count": int(beat.get("count"))}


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
        start = int(beat.get("start"))
        end = int(beat.get("end"))
        onward = end > start
        return {
            "title": copy["on_title"] if onward else copy["back_title"],
            "step": copy["one_more"] if onward else copy["one_less"],
            "cross": copy["cross_ten"] if crosses_ten(start, end) else "",
            "start_at": copy["start_at"].format(n=start),
            "answer": str(end),
        }

    def parameters(self, beat: dict) -> dict:
        start = int(beat.get("start"))
        end = int(beat.get("end"))
        return {
            "low": int(beat.get("low")),
            "high": int(beat.get("high")),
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
        problems = []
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
        n = int(beat.get("n"))
        mark = int(beat.get("mark"))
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
        out = {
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
        out = {
            "n": int(beat.get("n")),
            "mark": int(beat.get("mark")),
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
        n = int(beat.get("n"))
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
        return {"n": int(beat.get("n"))}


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
        bonds.append([int(n) for n in nums])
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
        a, b = _part_pair(beat)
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
        a, b = _part_pair(beat)
        whole = a + b
        also = _as_int(beat.get("also")) if "also" in beat else None
        cover = str(beat.get("cover") or "").strip()
        out = {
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
        a, b = _part_pair(beat)
        params: dict = {"a": a, "b": b}
        if "also" in beat:
            params["also"] = _as_int(beat.get("also"))
        cover = str(beat.get("cover") or "").strip()
        if cover:
            params["cover"] = cover
        leave = str(beat.get("leave") or "").strip()
        if leave:
            params["leave"] = leave
        return params


_MOTIFS = {
    "counters", "ten_frame", "track", "ordinal", "pairs", "parts", "shapes",
    "measure", "money", "time", "charts",
}
_HOOK_KINDS = {
    "measure": {"length", "distance", "units", "ruler", "ribbon"},
    "money": {"coin", "price", "swap", "note", "tag"},
    "time": {"clock", "hops", "week"},
    "charts": {"mixed", "rows", "columns"},
}
_MEASURE_MODES = {"length", "distance", "units", "scale", "reference", "tools"}
_COIN_VALUES = {10, 20, 50, 100, 200, 500, 1000}


def _pair_n(beat: dict, default: int = 8) -> int:
    """Even example for a pairs hook or takeaway. Missing ``n`` is 8."""
    n = _as_int((beat or {}).get("n"))
    if n is None or not 0 <= n <= 20:
        return default
    return n


def _pair_n_problems(beat: dict) -> list[str]:
    if "n" not in (beat or {}):
        return []
    n = _as_int(beat.get("n"))
    if n is None or not 0 <= n <= 20:
        return ["pairs n must be an integer from 0 to 20."]
    return []


def _pair_also(beat: dict) -> int | None:
    if "also" not in (beat or {}):
        return None
    return _as_int(beat.get("also"))


def _pair_also_problems(beat: dict) -> list[str]:
    if "also" not in (beat or {}):
        return []
    n = _as_int(beat.get("also"))
    if n is None or not 0 <= n <= 20:
        return ["pairs also must be an integer from 0 to 20."]
    return []


def _motif(beat: dict) -> str:
    return str((beat or {}).get("motif") or "").strip()


def _ordinal_pair(beat: dict) -> tuple[int, int]:
    """Token count and 1-based mark. A missing pair defaults to six tokens, mark 3."""
    n = _as_int((beat or {}).get("n"))
    mark = _as_int((beat or {}).get("mark"))
    if n is None and mark is None:
        return 6, 3
    if n is None or mark is None or not 1 <= n <= 20 or not 1 <= mark <= n:
        return n or 0, mark or 0
    return n, mark


def _ordinal_pair_problems(beat: dict, required: bool = False) -> list[str]:
    n = _as_int((beat or {}).get("n"))
    mark = _as_int((beat or {}).get("mark"))
    if n is None and mark is None and not required:
        return []
    if n is None or not 1 <= n <= 20:
        return ["ordinal n must be an integer from 1 to 20."]
    if mark is None or not 1 <= mark <= n:
        return [f"ordinal mark must be an integer from 1 to {n}."]
    return []


def _beat_line(beat: dict, lang: str, index: int) -> str:
    """Spoken line s1/s2/s3 for this language. The on-screen takeaway uses the same words."""
    code = label_lang(lang)
    suffix = {"en": "en", "zh": "zh", "zh_hk": "zh_hk"}[code]
    return str(beat.get(f"s{index}_{suffix}") or "").strip()


_HOOK_DEFAULT = {"measure": "length", "money": "coin", "time": "clock", "charts": "mixed"}


def _hook_kind(beat: dict) -> str:
    motif = _motif(beat)
    written = str(beat.get("kind") or "").strip()
    if written:
        return written
    return _HOOK_DEFAULT.get(motif, "length")


def _hook_kind_problems(beat: dict) -> list[str]:
    motif = _motif(beat)
    kind = _hook_kind(beat)
    allowed = _HOOK_KINDS.get(motif) or set()
    if kind not in allowed:
        names = ", ".join(sorted(allowed))
        return [f"{motif} hook kind must be one of {names}, not {kind!r}."]
    return []


def _title_line(beat: dict, lang: str) -> str:
    code = label_lang(lang)
    suffix = {"en": "en", "zh": "zh", "zh_hk": "zh_hk"}[code]
    return str(beat.get(f"title_{suffix}") or beat.get("title_en") or "").strip()


def _hook_grade(beat: dict, lang: str) -> str:
    """P1 / 小一 unless the beat opts into P2 / 小二.

    Omitting ``grade`` keeps the P1 tag, so existing lessons do not change.
    """
    grade = str((beat or {}).get("grade") or "").strip()
    if grade == "P2":
        return {"en": "P2", "zh": "小二", "zh_hk": "小二"}[label_lang(lang)]
    return _copy(lang)["grade"]


class LessonHook(SceneKind):
    """Title and the lesson's objects arrive with the opening question.

    One spoken line. ``motif`` is ``counters``, ``ten_frame``, ``track``,
    ``ordinal``, ``pairs``, or ``parts``. An ordinal hook may set ``n`` and
    ``mark`` (defaults: 6 tokens, mark 3). A pairs hook may set ``n`` (default
    8). A parts hook may set ``a`` and ``b`` (defaults: 3 and 4).
    """

    name = "lesson_hook"
    steps = 1

    def problems(self, beat: dict) -> list[str]:
        grade = str(beat.get("grade") or "").strip()
        if grade and grade not in {"P1", "P2"}:
            return [f"lesson_hook grade must be P1 or P2, not {grade!r}."]
        if _motif(beat) not in _MOTIFS:
            names = ", ".join(sorted(_MOTIFS))
            return [f"lesson_hook motif must be one of {names}, not {_motif(beat)!r}."]
        if not _title_line(beat, "en"):
            return ["lesson_hook needs title_en (and title_zh / title_zh_hk)."]
        if _motif(beat) == "ordinal":
            return _ordinal_pair_problems(beat, required=False)
        if _motif(beat) == "pairs":
            return _pair_n_problems(beat)
        if _motif(beat) == "parts" and ("a" in beat or "b" in beat):
            return _part_pair_problems(beat)
        if _motif(beat) in _HOOK_KINDS:
            found = _hook_kind_problems(beat)
            if _motif(beat) == "charts" and "counts" in beat and _chart_counts(beat.get("counts")) is None:
                found.append("charts hook counts must be three integers from 0 to 6.")
            return found
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        out = {
            "grade": _hook_grade(beat, lang),
            "title": _title_line(beat, lang),
            "motif": _motif(beat),
        }
        if _motif(beat) == "ordinal":
            n, mark = _ordinal_pair(beat)
            out["n"] = n
            out["mark"] = mark
            if beat.get("one_row"):
                out["one_row"] = True
        if _motif(beat) == "pairs":
            out["n"] = _pair_n(beat)
        if _motif(beat) == "parts":
            pair = _part_pair(beat) or (3, 4)
            out["a"], out["b"] = pair
        if _motif(beat) == "shapes":
            out["kind"] = str(beat.get("kind") or "triangle").strip()
        if _motif(beat) in _HOOK_KINDS:
            out["kind"] = _hook_kind(beat)
            out["lang"] = label_lang(lang)
            if _motif(beat) == "charts" and "counts" in beat:
                counts = _chart_counts(beat.get("counts"))
                if counts:
                    out["counts"] = list(counts)
        if beat.get("shown"):
            out["shown"] = True
        return out

    def parameters(self, beat: dict) -> dict:
        params = {"motif": _motif(beat), "title": _title_line(beat, "en")}
        if str(beat.get("grade") or "").strip() == "P2":
            params["grade"] = "P2"
        if _motif(beat) == "ordinal":
            n, mark = _ordinal_pair(beat)
            params["n"] = n
            params["mark"] = mark
            if beat.get("one_row"):
                params["one_row"] = True
        if _motif(beat) == "pairs":
            params["n"] = _pair_n(beat)
        if _motif(beat) == "parts":
            pair = _part_pair(beat) or (3, 4)
            params["a"], params["b"] = pair
        if _motif(beat) == "shapes":
            params["kind"] = str(beat.get("kind") or "triangle").strip()
        if _motif(beat) in _HOOK_KINDS:
            params["kind"] = _hook_kind(beat)
            if _motif(beat) == "charts" and "counts" in beat:
                counts = _chart_counts(beat.get("counts"))
                if counts:
                    params["counts"] = list(counts)
        if beat.get("shown"):
            params["shown"] = True
        return params


# Pictures the track motif always draws. A takeaway that sets ``cues`` must
# not land on these. Index 2 and 3 are the same row, which is why a four-line
# track takeaway repeats 12, 11, 10, 9.
DEFAULT_TRACK_CUES = (
    (9, 10, 11, 12),
    (17, 18, 19, 20),
    (12, 11, 10, 9),
    (12, 11, 10, 9),
)


def _span(value, low: int, high: int) -> int | None:
    number = _as_int(value)
    if number is None or not low <= number <= high:
        return None
    return number


def _coin_values(raw) -> tuple[int, ...] | None:
    if not isinstance(raw, list) or not raw:
        return None
    values = []
    for item in raw:
        number = _as_int(item)
        if number not in _COIN_VALUES:
            return None
        values.append(number)
    return tuple(values)


def _measure_cue(spec: dict) -> tuple | None:
    mode = str(spec.get("mode") or "").strip()
    if mode == "length":
        left, right = _span(spec.get("a"), 1, 10), _span(spec.get("b"), 1, 10)
        if left is None or right is None:
            return None
        return ("measure", "length", left, right)
    if mode == "distance":
        left, right = _span(spec.get("a"), 1, 10), _span(spec.get("b"), 1, 10)
        if left is None or right is None or left == right:
            return None
        return ("measure", "distance", left, right)
    if mode == "units":
        count = _span(spec.get("count"), 1, 8)
        if count is None:
            return None
        return ("measure", "units", count)
    if mode == "ruler":
        cm = _span(spec.get("cm"), 1, 10)
        if cm is None:
            return None
        # Opt-in. A bare 0–1 ruler can be read as one metre, so a lesson may
        # ask for the centimetre unit. Omitting it keeps the old cue.
        if spec.get("unit"):
            return ("measure", "ruler", cm, True)
        return ("measure", "ruler", cm)
    if mode == "strips":
        count = _span(spec.get("n"), 1, 10)
        if count is None:
            return None
        return ("measure", "strips", count)
    if mode == "joins":
        return ("measure", "joins",)
    if mode == "metres":
        metres = _span(spec.get("m"), 1, 8)
        context = str(spec.get("context") or "object").strip()
        if metres is None or context not in {"object", "distance"}:
            return None
        if spec.get("route"):
            return ("measure", "metres", metres, context, True)
        return ("measure", "metres", metres, context)
    if mode == "parts":
        metres, centimetres = _span(spec.get("m"), 1, 9), _span(spec.get("cm"), 0, 99)
        if metres is None or centimetres is None:
            return None
        return ("measure", "parts", metres, centimetres)
    if mode == "records":
        values = [
            _span(spec.get("am"), 0, 9),
            _span(spec.get("ac"), 0, 99),
            _span(spec.get("bm"), 0, 9),
            _span(spec.get("bc"), 0, 99),
        ]
        if any(value is None for value in values):
            return None
        return ("measure", "records", *values)
    if mode == "metretools":
        return ("measure", "metretools",)
    if mode == "choices":
        return ("measure", "choices")
    if mode == "readings":
        left, right = _span(spec.get("a"), 1, 200), _span(spec.get("b"), 1, 200)
        if left is None or right is None or left == right:
            return None
        return ("measure", "readings", left, right)
    if mode == "copies":
        unit, repeats = _span(spec.get("cm"), 10, 100), _span(spec.get("n"), 2, 6)
        if unit is None or repeats is None or unit * repeats > 600:
            return None
        if spec.get("about"):
            return ("measure", "copies", unit, repeats, True)
        return ("measure", "copies", unit, repeats)
    if mode == "targets":
        return ("measure", "targets")
    return None


def _coin_cue(spec: dict) -> tuple | None:
    if "price" in spec:
        price = _span(spec.get("price"), 1, 10000)
        if price is None:
            return None
        return ("coin", "price", price)
    if "into" in spec:
        left, right = _coin_values(spec.get("coins")), _coin_values(spec.get("into"))
        if left is None or right is None or len(left) > 4 or len(right) > 6:
            return None
        return ("coin", "swap", left, right)
    if "coins" in spec:
        coins = _coin_values(spec.get("coins"))
        if coins is None or len(coins) > 6:
            return None
        return ("coin", "row", coins)
    coin = _as_int(spec.get("coin"))
    if coin not in _COIN_VALUES:
        return None
    return ("coin", coin)


def minute_face_words(lang: str) -> dict:
    """Short on-screen words for the opt-in digital, order, records, and forward pictures."""
    code = label_lang(lang)
    table = {
        "en": {
            "hour_word": "Hour",
            "minute_word": "Minute",
            "earlier": "Earlier",
            "later": "Later",
            "between": "Between",
            "compare_minutes": "Compare minutes",
            "hour_first": "Hour first",
            "example": "Example",
            "longer": "Longer",
            "equal": "Equal",
            "unit": "min",
        },
        "zh": {
            "hour_word": "时",
            "minute_word": "分",
            "earlier": "较早",
            "later": "较迟",
            "between": "中间",
            "compare_minutes": "比较分",
            "hour_first": "先看时",
            "example": "例子",
            "longer": "较久",
            "equal": "一样",
            "unit": "分钟",
        },
        "zh_hk": {
            "hour_word": "時",
            "minute_word": "分",
            "earlier": "較早",
            "later": "較遲",
            "between": "中間",
            "compare_minutes": "比較分",
            "hour_first": "先睇時",
            "example": "例子",
            "longer": "較耐",
            "equal": "一樣",
            "unit": "分鐘",
        },
    }
    return dict(table.get(code) or table["en"])


def day_part_words(lang: str) -> dict:
    """On-screen words for the opt-in halves, period, boundary, and length pictures.

    A clock, a hop, a week, the months, and a calendar do not read this table.
    """
    code = label_lang(lang)
    table = {
        "en": {
            "midnight": "Midnight",
            "noon": "Noon",
            "sleep": "Sleep",
            "hours": "h",
            "am": "a.m.",
            "pm": "p.m.",
            "morning": "Morning",
            "afternoon": "Afternoon",
            "before": "Before",
            "after": "After",
            "monday": "Monday",
            "tuesday": "Tuesday",
            "ends": "ends",
            "begins": "begins",
            "day_unit": "days",
            "not_date": "Not a date",
            "common": "Common",
            "leap": "Leap",
            "little": "2 min",
            "day_one": "Day 1",
            "end_word": "End",
            "not_saved": "Not saved",
            "not_score": "Not a score",
        },
        "zh": {
            "midnight": "午夜",
            "noon": "中午",
            "sleep": "睡觉",
            "hours": "小时",
            "am": "a.m.",
            "pm": "p.m.",
            "morning": "早上",
            "afternoon": "下午",
            "before": "午夜前",
            "after": "午夜后",
            "monday": "星期一",
            "tuesday": "星期二",
            "ends": "结束",
            "begins": "开始",
            "day_unit": "日",
            "not_date": "不是日期",
            "common": "平年",
            "leap": "闰年",
            "little": "2分钟",
            "day_one": "第1天",
            "end_word": "结束",
            "not_saved": "不保存",
            "not_score": "不是分数",
        },
        "zh_hk": {
            "midnight": "午夜",
            "noon": "中午",
            "sleep": "瞓覺",
            "hours": "個鐘",
            "am": "a.m.",
            "pm": "p.m.",
            "morning": "朝早",
            "afternoon": "下晝",
            "before": "午夜前",
            "after": "午夜後",
            "monday": "星期一",
            "tuesday": "星期二",
            "ends": "完",
            "begins": "開始",
            "day_unit": "日",
            "not_date": "唔係日子",
            "common": "平年",
            "leap": "閏年",
            "little": "2分鐘",
            "day_one": "第1日",
            "end_word": "結束",
            "not_saved": "唔儲低",
            "not_score": "唔係分數",
        },
    }
    return dict(table.get(code) or table["en"])


def _day_minutes(hour: int, minute: int) -> int:
    """Minutes from 12 on a 12-hour face. 12:00 is 0, so a morning runs forward."""
    return (int(hour) % 12) * 60 + int(minute)


def _day_pair(beat: dict, hour_key: str, minute_key: str):
    hour = _span(beat.get(hour_key), 1, 12)
    minute = _as_int(beat.get(minute_key))
    if hour is None or minute is None or not 0 <= minute <= 59:
        return None
    return hour, minute


def _digital_time_problems(beat: dict) -> list[str]:
    minute = _as_int(beat.get("minute"))
    if _span(beat.get("hour"), 1, 12) is None or minute is None or not 0 <= minute <= 59:
        return ["day_time digital clock needs an hour from 1 to 12 and a minute from 0 to 59."]
    if beat.get("pad") not in (None, True, False):
        return ["day_time digital pad must be true or omitted."]
    return []


def _order_time_problems(beat: dict) -> list[str]:
    part = str(beat.get("part") or "").strip()
    if part not in {"minutes", "hours"}:
        return ["day_time order part must be minutes or hours."]
    left = _day_pair(beat, "a_hour", "a_minute")
    right = _day_pair(beat, "b_hour", "b_minute")
    if left is None or right is None:
        return ["day_time order needs two times, each an hour from 1 to 12 and a minute from 0 to 59."]
    if _day_minutes(*left) >= _day_minutes(*right):
        return ["day_time order needs the first time earlier than the second in the same morning."]
    has_mid = beat.get("mid_hour") not in (None, "") or beat.get("mid_minute") not in (None, "")
    if part == "hours":
        if has_mid:
            return ["day_time order hours does not take a mid time."]
        return []
    if left[0] != right[0]:
        return ["day_time order minutes needs the same hour."]
    if not has_mid:
        return []
    mid = _day_pair(beat, "mid_hour", "mid_minute")
    if mid is None or mid[0] != left[0]:
        return ["day_time order mid time needs the same hour and a minute from 0 to 59."]
    if not _day_minutes(*left) < _day_minutes(*mid) < _day_minutes(*right):
        return ["day_time order mid time must sit strictly between the other two."]
    return []


def _records_time_problems(beat: dict) -> list[str]:
    if _span(beat.get("a"), 1, 60) is None or _span(beat.get("b"), 1, 60) is None:
        return ["day_time records need two whole-minute lengths from 1 to 60."]
    return []


def _forward_time_problems(beat: dict) -> list[str]:
    minute = _as_int(beat.get("minute"))
    ask = str(beat.get("ask") or "").strip()
    if _span(beat.get("hour"), 1, 12) is None or minute is None or not 0 <= minute <= 59 or _span(beat.get("duration"), 1, 60) is None:
        return ["day_time forward needs an hour from 1 to 12, a minute from 0 to 59, and a duration from 1 to 60."]
    if ask not in {"finish", "elapsed"}:
        return ["day_time forward ask must be finish or elapsed."]
    return []


def _length_months(beat: dict) -> list[tuple[int, int]] | None:
    """One to three real [year, month] pairs. None when the field is not that list."""
    raw = beat.get("months")
    if not isinstance(raw, list) or not 1 <= len(raw) <= 3:
        return None
    found: list[tuple[int, int]] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        year, month = _span(item[0], 2000, 2100), _span(item[1], 1, 12)
        if year is None or month is None:
            return None
        found.append((year, month))
    return found


def _halves_time_problems(beat: dict) -> list[str]:
    if beat.get("hour") not in (None, "") or beat.get("minute") not in (None, ""):
        return ["day_time halves does not take a clock time. It is a 24-hour duration."]
    return []


def _period_time_problems(beat: dict) -> list[str]:
    minute = _as_int(beat.get("minute"))
    period = str(beat.get("period") or "").strip()
    face = str(beat.get("face") or "").strip()
    if _span(beat.get("hour"), 1, 12) is None or minute is None or not 0 <= minute <= 59:
        return ["day_time period needs an hour from 1 to 12 and a minute from 0 to 59."]
    if period not in {"am", "pm"}:
        return ["day_time period must be am or pm."]
    if face not in {"analogue", "digital"}:
        return ["day_time period face must be analogue or digital."]
    return []


def _boundary_time_problems(beat: dict) -> list[str]:
    part = str(beat.get("part") or "").strip()
    if part not in {"noon", "midnight", "cards"}:
        return ["day_time boundary part must be noon, midnight, or cards."]
    if beat.get("period") or beat.get("face"):
        return ["day_time boundary does not take a.m. or p.m. labels."]
    return []


_EVENT_ANSWERS = {"count", "first", "last", "aid"}
_EVENT_KEYS = ("marks", "early", "step2", "answer", "one", "day_one", "end", "aid")


def _event_opted(beat: dict) -> bool:
    """True only when a lesson asks for event dates. A length grid omits these."""
    if not isinstance(beat, dict):
        return False
    for key in _EVENT_KEYS:
        if beat.get(key) not in (None, "", False):
            return True
    return False


def _event_date_list(raw, months: list[tuple[int, int]]) -> list[tuple[int, int, int]] | None:
    """[month, day] pairs that fall on exactly one shown month. None if malformed."""
    if not isinstance(raw, list) or not raw:
        return None
    import calendar as calendar_mod

    found: list[tuple[int, int, int]] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        month, day = _span(item[0], 1, 12), _as_int(item[1])
        if month is None or day is None:
            return None
        hits = [year for year, shown in months if shown == month]
        if len(hits) != 1:
            return None
        year = hits[0]
        if not 1 <= day <= calendar_mod.monthrange(year, month)[1]:
            return None
        found.append((year, month, day))
    return found


def _event_consecutive(marks: list[tuple[int, int, int]]) -> bool:
    """Both endpoints count, and the dates are the days in between as well."""
    import datetime

    dates = [datetime.date(year, month, day) for year, month, day in marks]
    if dates != sorted(dates):
        return False
    return all((right - left).days == 1 for left, right in zip(dates, dates[1:]))


def _event_mark_plan(beat: dict) -> tuple[dict | None, str]:
    """Event-date fields for a length grid. An empty dict means the lesson did not opt in."""
    if not _event_opted(beat):
        return {}, ""
    if str(beat.get("part") or "").strip() != "grid":
        return None, "day_time event marks are only for a length grid."
    months = _length_months(beat)
    if months is None:
        return None, "day_time length grid needs one to three [year, month] pairs."
    marks = _event_date_list(beat.get("marks"), months)
    if marks is None or not 1 <= len(marks) <= 8:
        return None, "day_time marks need 1 to 8 real [month, day] pairs on the shown months."
    if not _event_consecutive(marks):
        return None, "day_time marks must be consecutive dates, first day through last day."
    early: list[tuple[int, int, int]] = []
    if beat.get("early") not in (None, ""):
        parsed_early = _event_date_list(beat.get("early"), months)
        if parsed_early is None or any(item not in marks for item in parsed_early):
            return None, "day_time early dates must be marks on the shown months."
        early = parsed_early
    step2: list[tuple[int, int, int]] = []
    if beat.get("step2") not in (None, ""):
        parsed = _event_date_list(beat.get("step2"), months)
        if parsed is None or any(item not in marks for item in parsed):
            return None, "day_time step2 dates must be marks on the shown months."
        step2 = parsed
    if any(item in early for item in step2):
        return None, "day_time step2 dates are the next marks, not the ones already showing."
    answer = str(beat.get("answer") or "count").strip()
    if answer not in _EVENT_ANSWERS:
        return None, "day_time event answer must be count, first, last, or aid."
    if beat.get("one") and len(step2) != 1:
        return None, "day_time one day chip needs a single step2 date."
    if beat.get("day_one") and early != [marks[0]]:
        return None, "day_time day 1 chip needs the first mark alone on the first line."
    if beat.get("end") and early != [marks[-1]]:
        return None, "day_time end chip needs the last mark alone on the first line."
    if beat.get("one") and beat.get("day_one"):
        return None, "day_time uses either the one-day chip or the day 1 chip."
    plan = {
        "marks": [[year, month, day] for year, month, day in marks],
        "answer": answer,
    }
    if early:
        plan["early"] = [[year, month, day] for year, month, day in early]
    if step2:
        plan["step2"] = [[year, month, day] for year, month, day in step2]
    if beat.get("one"):
        plan["one"] = True
    if beat.get("day_one"):
        plan["day_one"] = True
    if beat.get("end"):
        plan["end"] = True
    if beat.get("aid") or answer == "aid":
        plan["aid"] = True
    return plan, ""


def _length_time_problems(beat: dict) -> list[str]:
    part = str(beat.get("part") or "").strip()
    if part not in {"grid", "list", "total"}:
        return ["day_time length part must be grid, list, or total."]
    if beat.get("blanks") and part != "grid":
        return ["day_time blanks is only for a length grid."]
    if _event_opted(beat) and part != "grid":
        return ["day_time event marks are only for a length grid."]
    if part == "grid":
        if _length_months(beat) is None:
            return ["day_time length grid needs one to three [year, month] pairs."]
        if beat.get("year") not in (None, ""):
            return ["day_time length grid takes months, not a separate year."]
        _plan, message = _event_mark_plan(beat)
        if message:
            return [message]
        return []
    if _span(beat.get("year"), 2000, 2100) is None:
        return ["day_time length list or total needs a year from 2000 to 2100."]
    if beat.get("months") not in (None, ""):
        return ["day_time length list or total does not take a months list."]
    return []


def _opt_in_time_parameters(beat: dict, mode: str) -> dict:
    """Cache fields for the new day_time modes. Clock parameters never call this."""
    params: dict = {"mode": mode}
    if mode == "digital":
        _copy_ints(beat, params, ("hour", "minute"))
        if beat.get("pad"):
            params["pad"] = True
    elif mode == "order":
        params["part"] = str(beat.get("part") or "").strip()
        _copy_ints(beat, params, ("a_hour", "a_minute", "b_hour", "b_minute", "mid_hour", "mid_minute"))
    elif mode == "records":
        _copy_ints(beat, params, ("a", "b"))
    elif mode == "forward":
        params["ask"] = str(beat.get("ask") or "").strip()
        _copy_ints(beat, params, ("hour", "minute", "duration"))
    elif mode == "period":
        params["period"] = str(beat.get("period") or "").strip()
        params["face"] = str(beat.get("face") or "").strip()
        _copy_ints(beat, params, ("hour", "minute"))
    elif mode == "boundary":
        params["part"] = str(beat.get("part") or "").strip()
    elif mode == "length":
        params["part"] = str(beat.get("part") or "").strip()
        if params["part"] == "grid":
            params["months"] = [[year, month] for year, month in (_length_months(beat) or [])]
            if beat.get("blanks"):
                params["blanks"] = True
            plan, _message = _event_mark_plan(beat)
            if plan:
                params.update(plan)
        else:
            _copy_ints(beat, params, ("year",))
    return params


def _order_cue(spec: dict) -> tuple | None:
    part = str(spec.get("part") or "").strip()
    if _order_time_problems(spec):
        return None
    if part not in {"minutes", "hours"}:
        return None
    picture = (
        "time", "order", part,
        int(spec["a_hour"]), int(spec["a_minute"]),
        int(spec["b_hour"]), int(spec["b_minute"]),
    )
    if spec.get("mid_hour") not in (None, "") or spec.get("mid_minute") not in (None, ""):
        picture = picture + (int(spec["mid_hour"]), int(spec["mid_minute"]))
    return picture


def _time_cue(spec: dict) -> tuple | None:
    mode = str(spec.get("mode") or "").strip()
    if mode == "clock":
        hour, minute = _span(spec.get("hour"), 1, 12), _as_int(spec.get("minute"))
        # Opt-in. A cue without ticks stays on minute 0 or 30, so earlier
        # clocks keep the same picture and the same cache tuple.
        if spec.get("ticks"):
            if hour is None or minute is None or not 0 <= minute <= 59:
                return None
            if spec.get("clear"):
                return ("time", "clock", hour, minute, True, "clear")
            return ("time", "clock", hour, minute, True)
        if hour is None or minute not in {0, 30}:
            return None
        if spec.get("clear"):
            return ("time", "clock", hour, minute, "clear")
        return ("time", "clock", hour, minute)
    if mode == "digital":
        if _digital_time_problems(spec):
            return None
        if spec.get("pad"):
            return ("time", "digital", int(spec["hour"]), int(spec["minute"]), True)
        return ("time", "digital", int(spec["hour"]), int(spec["minute"]))
    if mode == "order":
        return _order_cue(spec)
    if mode == "records":
        if _records_time_problems(spec):
            return None
        return ("time", "records", int(spec["a"]), int(spec["b"]))
    if mode == "forward":
        if _forward_time_problems(spec):
            return None
        return (
            "time", "forward",
            int(spec["hour"]), int(spec["minute"]), int(spec["duration"]),
            str(spec.get("ask") or "").strip(),
        )
    if mode == "halves":
        if _halves_time_problems(spec):
            return None
        return ("time", "halves")
    if mode == "period":
        if _period_time_problems(spec):
            return None
        return (
            "time", "period",
            int(spec["hour"]), int(spec["minute"]),
            str(spec.get("period") or "").strip(),
            str(spec.get("face") or "").strip(),
        )
    if mode == "boundary":
        if _boundary_time_problems(spec):
            return None
        return ("time", "boundary", str(spec.get("part") or "").strip())
    if mode == "length":
        if _length_time_problems(spec):
            return None
        part = str(spec.get("part") or "").strip()
        if part == "grid":
            flat: list[int] = []
            for year, month in _length_months(spec) or []:
                flat.extend([year, month])
            plan, _message = _event_mark_plan(spec)
            if plan:
                packed: list[int] = []
                for year, month, day in plan["marks"]:
                    packed.extend([int(year), int(month), int(day)])
                # The marks token is absent unless a lesson opts in, so an
                # earlier length cue stays (year, month) pairs only.
                return ("time", "length", "grid", *flat, "marks", *packed, plan["answer"])
            if spec.get("blanks"):
                # A blank-cell cue. Earlier grids omit blanks, so their tuple
                # stays the month pairs alone.
                return ("time", "length", "grid", *flat, "blank")
            return ("time", "length", "grid", *flat)
        return ("time", "length", part, int(spec["year"]))
    if mode == "hops":
        start, steps = _span(spec.get("start"), 1, 12), _span(spec.get("steps"), 1, 4)
        minute = _as_int(spec.get("minute")) or 0
        if start is None or steps is None or minute not in {0, 30}:
            return None
        return ("time", "hops", start, steps, minute)
    if mode == "week":
        return ("time", "week")
    if mode == "months":
        return ("time", "months")
    if mode == "day":
        day = _span(spec.get("day"), 1, 31)
        if day is None:
            return None
        return ("time", "day", day)
    return None


def _four_parts(count: int) -> tuple[int, int, int, int]:
    """Thousands, hundreds, tens, and ones of a number up to 9999."""
    thousands, rem = divmod(int(count), 1000)
    hundreds, rem = divmod(rem, 100)
    tens, ones = divmod(rem, 10)
    return thousands, hundreds, tens, ones


def _hop_step(beat: dict) -> int | None:
    """Ones hop when ``step`` is omitted. Hundreds hop when ``step`` is 100."""
    raw = (beat or {}).get("step")
    if raw is None or raw == "":
        return 1
    return _as_int(raw)


def takeaway_cue_picture(spec) -> tuple | None:
    """What one takeaway line draws. None means the cue is not a real picture.

    Callers must not substitute the track placeholder when this returns None.
    """
    if not isinstance(spec, dict):
        return None
    kind = str(spec.get("kind") or "").strip()
    if kind == "tens":
        count = _as_int(spec.get("count"))
        if count is None or not 0 <= count <= 9999:
            return None
        if count > 999:
            # A four-digit cue is the place picture. Rows and the ten-hundreds
            # exchange stay full scenes, so they are not a takeaway line.
            if spec.get("rows") or spec.get("exchange"):
                return None
            return ("four", *_four_parts(count))
        if spec.get("rows"):
            if count != 100:
                return None
            return ("rows",)
        if count > 100:
            hundreds, rem = divmod(count, 100)
            tens, ones = divmod(rem, 10)
            return ("places", hundreds, tens, ones)
        return ("tens", count // 10, count % 10)
    if kind == "compare":
        left, right = _as_int(spec.get("a")), _as_int(spec.get("b"))
        if left is None or right is None:
            return None
        if not 0 <= left <= 9999 or not 0 <= right <= 9999:
            return None
        if left == right:
            return ("compare", left, right, None)
        return ("compare", left, right, left if left > right else right)
    if kind == "tens_mark":
        left, right = _as_int(spec.get("a")), _as_int(spec.get("b"))
        if left is not None or right is not None:
            if left is None or right is None or left == right:
                return None
            if not 0 <= left <= 100 or not 0 <= right <= 100:
                return None
            return ("tens_mark", left, right)
        rods = _as_int(spec.get("rods"))
        if rods is None:
            rods = 4
        if not 1 <= rods <= 10:
            return None
        return ("tens_mark", rods)
    if kind == "tiles":
        values = spec.get("values")
        if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 6:
            return None
        numbers = []
        for value in values:
            number = _as_int(value)
            if number is None or not 0 <= number <= 9999:
                return None
            numbers.append(number)
        return ("tiles", tuple(numbers))
    if kind == "pairs":
        boxes = _as_int(spec.get("n"))
        extra = _as_int(spec.get("extra")) or 0
        if boxes is None or not 1 <= boxes <= 6 or extra not in (0, 1):
            return None
        return ("pairs", boxes, extra)
    if kind == "groups":
        size = _as_int(spec.get("a"))
        boxes = _as_int(spec.get("n"))
        extra = _as_int(spec.get("extra")) or 0
        if size in {200, 250, 500, 1000}:
            if boxes is None or not 1 <= boxes <= 6 or extra != 0:
                return None
            return ("groups", size, boxes, 0)
        if size in {20, 25, 50, 100}:
            if boxes is None or not 1 <= boxes <= 6 or extra != 0:
                return None
            return ("groups", size, boxes, 0)
        if size is None or boxes is None or not 2 <= size <= 5 or not 1 <= boxes <= 6:
            return None
        if extra < 0 or extra >= size or size * boxes + extra > 20:
            return None
        return ("groups", size, boxes, extra)
    if kind == "counters":
        count = _as_int(spec.get("n"))
        if count is None or not 1 <= count <= 12:
            return None
        return ("counters", count)
    if kind == "line":
        mode = str(spec.get("mode") or "").strip()
        if mode == "marks":
            count = _as_int(spec.get("n"))
            if count is None or not 1 <= count <= 4:
                return None
            return ("line", "marks", count)
        if mode in {"straight", "curve", "routes"}:
            return ("line", mode)
        return None
    if kind == "flat":
        items = spec.get("items")
        if isinstance(items, list):
            shapes = [str(item).strip() for item in items]
            if not 2 <= len(shapes) <= 3 or any(
                shape not in {"triangle", "quad", "pentagon", "hexagon", "circle"} for shape in shapes
            ):
                return None
            return ("flat", "row", tuple(shapes))
        shape = str(spec.get("shape") or "").strip()
        if shape not in {"triangle", "quad", "pentagon", "hexagon", "circle"}:
            return None
        turn = _as_int(spec.get("turn")) or 0
        if not -180 <= turn <= 180:
            return None
        return ("flat", shape, turn)
    if kind == "solid":
        items = spec.get("items")
        if isinstance(items, list):
            shapes = [str(item).strip() for item in items]
            if len(shapes) != 2 or any(
                shape not in {"prism", "cylinder", "pyramid", "cone", "sphere"} for shape in shapes
            ):
                return None
            layout = str(spec.get("layout") or "").strip()
            if layout == "stack":
                return ("solid", "stack", tuple(shapes))
            if layout not in {"", "pair"}:
                return None
            return ("solid", "pair", tuple(shapes))
        shape = str(spec.get("shape") or "").strip()
        if shape not in {"prism", "cylinder", "pyramid", "cone", "sphere"}:
            return None
        turn = _as_int(spec.get("turn")) or 0
        if not -180 <= turn <= 180:
            return None
        if turn:
            return ("solid", shape, turn)
        return ("solid", shape)
    if kind == "join":
        result = str(spec.get("result") or "").strip()
        if result not in {"quad", "triangle", "pentagon", "hexagon"}:
            return None
        return ("join", result)
    if kind == "place":
        layout = str(spec.get("layout") or "").strip()
        items = spec.get("items")
        if layout not in {"row", "column", "depth"} or not isinstance(items, list):
            return None
        names = [str(item).strip() for item in items]
        if any(name not in {"ball", "book", "cup"} for name in names):
            return None
        if layout == "row":
            if not 2 <= len(names) <= 3:
                return None
        elif len(names) != 2:
            return None
        return ("place", layout, tuple(names))
    if kind == "measure":
        return _measure_cue(spec)
    if kind == "coin":
        return _coin_cue(spec)
    if kind == "note":
        return _note_cue(spec)
    if kind == "time":
        return _time_cue(spec)
    if kind == "angle":
        opening = _as_int(spec.get("a"))
        if opening is None or not 15 <= opening <= 170:
            return None
        turn = _as_int(spec.get("turn")) or 0
        if not -180 <= turn <= 180:
            return None
        length = _as_int(spec.get("len"))
        if length is None:
            length = _as_int(spec.get("length")) or 95
        if not 40 <= length <= 160:
            return None
        return ("angle", opening, turn, length, bool(spec.get("reference")))
    if kind == "cross":
        turn = _as_int(spec.get("turn")) or 0
        if not -180 <= turn <= 180:
            return None
        return ("cross", turn, bool(spec.get("reference")))
    if kind == "construct":
        if spec.get("both"):
            return ("constructs",)
        return ("construct", bool(spec.get("off")))
    if kind == "distance":
        foot = _as_int(spec.get("foot"))
        turn = _as_int(spec.get("turn")) or 0
        if foot is None or foot not in {0, 1, 2} or not -180 <= turn <= 180:
            return None
        return ("distance", foot, turn, bool(spec.get("reference")))
    if kind == "rose":
        turn = _as_int(spec.get("turn")) or 0
        if turn not in {0, 1, 2, 3}:
            return None
        return ("rose", turn)
    if kind == "map":
        direction = _as_int(spec.get("direction"))
        turn = _as_int(spec.get("turn")) or 0
        if direction is None or direction not in {0, 1, 2, 3} or turn not in {0, 1, 2, 3}:
            return None
        reverse = spec.get("reverse") is True
        if spec.get("start") is True:
            return ("map", direction, turn, reverse, "start")
        if reverse:
            return ("map", direction, turn, True)
        return ("map", direction, turn)
    if kind == "face":
        facing = _as_int(spec.get("facing"))
        turn = _as_int(spec.get("turn")) or 0
        if facing is None or facing not in {0, 1, 2, 3} or turn not in {0, 1, 2, 3}:
            return None
        return ("face", facing, turn)
    if kind == "route":
        part = str(spec.get("part") or "").strip()
        if part not in {"out", "back"}:
            return None
        return ("route", part)
    if kind == "links":
        straight = _as_int(spec.get("straight"))
        turn = _as_int(spec.get("turn")) if spec.get("turn") not in (None, "") else 0
        if straight not in {0, 1, 2} or turn is None or not -180 <= turn <= 180:
            return None
        return ("links", straight, turn, spec.get("short") is True)
    if kind == "outline":
        return ("outline",)
    if kind == "quad":
        width = _quad_number(spec, "w", 40, 220)
        height = _quad_number(spec, "h", 40, 220)
        angle = _quad_number(spec, "a", 20, 160)
        turn = _as_int(spec.get("turn")) if spec.get("turn") not in (None, "") else 0
        if width is None or height is None or angle is None or turn is None or not -180 <= turn <= 180:
            return None
        highlight, message = _quad_sides(spec.get("highlight"), "highlight")
        if message:
            return None
        pair, message = _quad_sides(spec.get("pair"), "pair")
        if message:
            return None
        mark = spec.get("mark", None)
        if mark not in (None, True, False):
            return None
        picture = (
            "quad", width, height, angle, turn,
            tuple(highlight or []), tuple(pair or []),
            spec.get("checks") is True, spec.get("model") is True, spec.get("labels") is True,
        )
        # False is the only value that changes the picture. Omitting mark, or
        # setting it true, keeps the old ten-item cue and the old cache key.
        if mark is False:
            picture = picture + (False,)
        return picture
    if kind == "grid":
        stage = _as_int(spec.get("stage"))
        if stage not in {1, 2, 3}:
            return None
        return ("grid", stage)
    if kind == "chart":
        return _chart_cue_picture(spec)
    return None


def takeaway_cue_problems(beat: dict) -> list[str]:
    """Reject a cue list that is missing, the wrong length, or not a real picture."""
    raw = (beat or {}).get("cues")
    if raw is None:
        return []
    lines = 4 if str((beat or {}).get("s4_en") or "").strip() else 3
    if not isinstance(raw, list) or len(raw) != lines:
        return [f"lesson_takeaway cues must be one picture per spoken line ({lines})."]
    problems = []
    for index, spec in enumerate(raw, start=1):
        if takeaway_cue_picture(spec) is None:
            kind = spec.get("kind") if isinstance(spec, dict) else spec
            problems.append(
                f"lesson_takeaway cue {index} is {kind!r}, which is not a line picture. "
                "It must not fall back to the default track."
            )
    return problems


def takeaway_cue_list(beat: dict) -> list[tuple]:
    raw = (beat or {}).get("cues")
    if not isinstance(raw, list):
        return []
    pictures = []
    for spec in raw:
        picture = takeaway_cue_picture(spec)
        if picture is None:
            return []
        pictures.append(picture)
    return pictures


class LessonTakeaway(SceneKind):
    """Each spoken line appears with a small cue: counters, a ten-frame, or a track.

    Three spoken lines, or four when ``s4`` is written. The words on screen are
    those same lines. ``count`` on a four-line counters recap lights that many
    counters during the first line. ``cues`` gives each line its own picture
    and is not drawn as the track placeholder.
    """

    name = "lesson_takeaway"
    steps = 3

    def step_count(self, beat: dict) -> int:
        if str((beat or {}).get("s4_en") or "").strip():
            return 4
        return self.steps

    def problems(self, beat: dict) -> list[str]:
        if _motif(beat) not in _MOTIFS:
            names = ", ".join(sorted(_MOTIFS))
            return [f"lesson_takeaway motif must be one of {names}, not {_motif(beat)!r}."]
        if _motif(beat) == "ordinal":
            found = _ordinal_pair_problems(beat, required=False)
        elif _motif(beat) == "pairs":
            found = _pair_n_problems(beat) + _pair_also_problems(beat)
        elif _motif(beat) == "parts":
            found = _part_bond_problems(beat)
        else:
            found = []
        return found + takeaway_cue_problems(beat)

    def labels(self, beat: dict, lang: str) -> dict:
        copy = _copy(lang)
        n = self.step_count(beat)
        out = {
            "title": _title_line(beat, lang) or copy["grade"],
            "lines": [_beat_line(beat, lang, i) for i in range(1, n + 1)],
            "motif": _motif(beat),
            "count": _as_int(beat.get("count")) or 0,
        }
        if _motif(beat) == "ordinal":
            count, mark = _ordinal_pair(beat)
            out["n"] = count
            out["mark"] = mark
            out["left"] = ordinal_word(lang, mark)
            out["right"] = ordinal_word(lang, count - mark + 1)
            out["total"] = str(count) if label_lang(lang) == "en" else zh_cardinal(count)
            if beat.get("one_row"):
                out["one_row"] = True
        if _motif(beat) == "pairs":
            even = _pair_n(beat)
            if even % 2:
                even = max(0, even - 1)
            odd = min(20, even + 1)
            out["n"] = even
            out["odd"] = odd
            out["examples"] = [even, odd, 2]
            also = _pair_also(beat)
            if also is not None and 0 <= also <= 20:
                out["also"] = also
                out["also_word"] = str(also) if label_lang(lang) == "en" else zh_cardinal(also)
        if _motif(beat) == "parts":
            out["bonds"] = _part_bonds(beat) or []
        cues = takeaway_cue_list(beat)
        if cues:
            out["cues"] = cues
        if beat.get("shown"):
            out["shown"] = True
        return out

    def parameters(self, beat: dict) -> dict:
        params = {"motif": _motif(beat)}
        if self.step_count(beat) != self.steps:
            params["lines"] = self.step_count(beat)
        # Every takeaway uses the same row grid. The value is part of the
        # cache key, so a layout change does not reuse an older silent clip.
        params["arrangement"] = "grid-gap"
        count = _as_int(beat.get("count"))
        if count is not None:
            params["count"] = count
        if _motif(beat) == "ordinal":
            count_n, mark = _ordinal_pair(beat)
            params["n"] = count_n
            params["mark"] = mark
            if beat.get("one_row"):
                params["one_row"] = True
        if _motif(beat) == "pairs":
            params["n"] = _pair_n(beat)
            also = _pair_also(beat)
            if also is not None:
                params["also"] = also
        if _motif(beat) == "parts":
            params["bonds"] = _part_bonds(beat) or []
        cues = takeaway_cue_list(beat)
        if cues:
            params["cues"] = [list(picture) for picture in cues]
        if beat.get("shown"):
            params["shown"] = True
        return params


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
            if count is None or not 0 <= count <= 9999:
                return None
            if (
                beat.get("rows")
                or beat.get("exchange")
                or beat.get("also") is not None
                or str(beat.get("focus") or "").strip()
            ):
                return None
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
            if not (0 <= start <= 9999 and 0 <= end <= 9999):
                return None
            span = abs(end - start)
            if step == 1 and span > 5:
                return None
            if step == 100 and (span % 100 != 0 or not 1 <= span // 100 <= 7):
                return None
            if step not in {1, 100}:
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
            if reference not in _ESTIMATE_REFERENCES or count is None:
                return None
            totals = _estimate_totals(reference, count)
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


def count_marks(words, step_start: float, step_dur: float, n: int) -> list[float] | None:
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
            start = float(word.get("start"))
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


def removal_marks(words, step_start: float, step_dur: float, covered: int, kept: int) -> list[float] | None:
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
            start = float(word.get("start"))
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
    return [int(n) for n in nums]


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


def _product_tokens(raw) -> list[str] | None:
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
    cells = []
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


def equal_groups_plan(beat: dict) -> dict:
    """Numbers the ``equal_groups`` scene draws. The beat must already be valid."""
    problems = equal_groups_problems(beat)
    if problems:
        raise ValueError(problems[0])
    mode = str(beat.get("mode") or "").strip()
    if mode == "groups":
        groups, each = int(beat["groups"]), int(beat["each"])
        return {
            "mode": mode,
            "groups": groups,
            "each": each,
            "counts": [each] * groups,
            "total": groups * each,
            "steps": 3,
        }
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
        plan = {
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


def _split_plan(beat: dict) -> dict:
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


def schedule_marks(beat: dict, durations: list[float], words) -> list[list[float]]:
    """Per-step landing offsets. An empty list means even spacing for that step."""
    n_steps = step_count(beat)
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


_PLACE_GROUP_SIZES = {200, 250, 500, 1000}
_PLACE_NAMES = {
    "en": ["1000", "100", "10", "1"],
    "zh": ["千", "百", "十", "个"],
    "zh_hk": ["千", "百", "十", "個"],
}
_FOCUS_TITLES = {
    "thousands": {"en": "Thousands place", "zh": "千位", "zh_hk": "千位"},
    "hundreds": {"en": "Hundreds place", "zh": "百位", "zh_hk": "百位"},
    "tens": {"en": "Tens place", "zh": "十位", "zh_hk": "十位"},
    "ones": {"en": "Ones place", "zh": "个位", "zh_hk": "個位"},
}
_ZERO_NOTE = {
    "en": "0 keeps the place",
    "zh": "0留在空位",
    "zh_hk": "0留喺空位",
}


def _four_also(beat: dict) -> int | None:
    if "also" not in (beat or {}):
        return None
    return _as_int(beat.get("also"))


class NumberBlocks(SceneKind):
    """Tens bundles, a comparison, an order, a short hop, or equal groups.

    ``mode`` is ``tens``, ``numeral``, ``compare``, ``order``, ``hop``, or
    ``groups``. ``tens`` draws ``count`` (0–9999). Up to 100 it is bundles of
    ten and the leftover ones, unchanged. From 101 to 999 it is
    hundred-squares, ten-rods, and ones, with a 0 mat for an empty place.
    From 1000 it is thousands, hundreds, tens, and ones. ``rows: true`` with
    ``count: 100`` draws ten rows of ten squares instead of ten rods.
    ``exchange: true`` with ``count: 1000`` brings ten hundred-squares together
    into one thousand. ``compare`` shows ``a`` and ``b`` from 0 to 9999.
    ``symbol: true`` may set ``a == b`` and writes <, >, or =. ``order`` shows
    ``a``, ``b``, and optional ``n`` and ``mark``, left to right, each from 0
    to 9999. ``hop`` runs from ``start`` to ``end``. A step of 1 stays within
    five steps. ``step: 100`` stays within seven steps. ``groups`` draws ``n``
    boxes of ``a``. ``a`` is 2–5 with the total at most 20, or 20, 25, 50, or
    100 with no loose counters, or 200, 250, 500, or 1000 with no loose counters.
    """

    name = "number_blocks"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode == "tens":
            count = _as_int(beat.get("count"))
            if count is None or not 0 <= count <= 9999:
                return ["number_blocks mode tens needs a count from 0 to 9999."]
            if beat.get("rows") and count != 100:
                return ["number_blocks rows draws ten rows of ten, so count must be 100."]
            if beat.get("exchange"):
                if count != 1000 or beat.get("rows") or "also" in beat or beat.get("focus"):
                    return ["number_blocks exchange is ten hundreds making 1000."]
                return []
            focus = str(beat.get("focus") or "").strip()
            if focus and focus not in _FOCUS_TITLES:
                return ["number_blocks focus must be thousands, hundreds, tens, or ones."]
            if focus and count < 1000:
                return ["number_blocks focus is for a four-digit number."]
            also = _four_also(beat)
            if "also" in beat and (also is None or not 1000 <= also <= 9999):
                return ["number_blocks also must be a four-digit number."]
            if also is not None and count < 1000:
                return ["number_blocks also sits beside a four-digit count."]
            return []
        if mode == "numeral":
            number = _as_int(beat.get("n"))
            if number is None or not 1000 <= number <= 9999:
                return ["number_blocks mode numeral needs n from 1000 to 9999."]
            also = _four_also(beat)
            if "also" in beat and (also is None or not 1000 <= also <= 9999 or also == number):
                return ["number_blocks numeral also must be a different four-digit number."]
            return []
        if mode == "compare":
            a, b = _as_int(beat.get("a")), _as_int(beat.get("b"))
            if a is None or b is None or not (0 <= a <= 9999 and 0 <= b <= 9999):
                return ["number_blocks mode compare needs a and b from 0 to 9999."]
            if a == b and not beat.get("symbol"):
                return ["number_blocks mode compare needs two different numbers."]
            return []
        if mode == "order":
            values = _block_values(beat)
            if len(values) < 2:
                return ["number_blocks mode order needs a and b, and may add n and mark."]
            if any(v is None or not 0 <= v <= 9999 for v in values):
                return ["number_blocks mode order needs values from 0 to 9999."]
            return []
        if mode == "hop":
            start, end = _as_int(beat.get("start")), _as_int(beat.get("end"))
            step = _hop_step(beat)
            if start is None or end is None:
                return ["number_blocks mode hop needs integer start and end."]
            if step is None or step not in {1, 100}:
                return ["number_blocks hop step must be 1 or 100."]
            if not (0 <= start <= 9999 and 0 <= end <= 9999):
                return ["number_blocks mode hop needs start and end from 0 to 9999."]
            if start == end:
                return ["number_blocks mode hop needs a different start and end."]
            span = abs(end - start)
            if step == 1 and span > 5:
                return ["number_blocks mode hop stays within five steps, so the row stays readable."]
            if step == 100 and (span % 100 != 0 or not 1 <= span // 100 <= 7):
                return ["number_blocks hop by 100 stays within seven steps."]
            return []
        if mode == "groups":
            size, boxes, extra = _as_int(beat.get("a")), _as_int(beat.get("n")), _as_int(beat.get("b"))
            extra = 0 if extra is None else extra
            if size in _PLACE_GROUP_SIZES or size in {20, 25, 50, 100}:
                if boxes is None or not 1 <= boxes <= 6:
                    return ["number_blocks large groups need n from 1 to 6."]
                if extra != 0:
                    return ["number_blocks large groups do not take a loose extra."]
                return []
            if size is None or boxes is None or not 2 <= size <= 5 or not 1 <= boxes <= 6:
                return ["number_blocks mode groups needs a from 2 to 5 and n from 1 to 6."]
            if not 0 <= extra < size:
                return ["number_blocks mode groups extra b must be fewer than one group."]
            if size * boxes + extra > 20:
                return ["number_blocks mode groups total must stay within 20."]
            return []
        return [f"number_blocks mode must be tens, numeral, compare, order, hop, or groups, not {mode!r}."]

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        mode = str(beat.get("mode") or "").strip()
        titles = {
            "en": {
                "tens": "Tens and ones",
                "compare": "Which is larger?",
                "order": "In order",
                "hop": "Count on",
                "groups": "Equal groups",
            },
            "zh": {
                "tens": "十和个",
                "compare": "哪个大？",
                "order": "排好了",
                "hop": "接着数",
                "groups": "一组一组数",
            },
            "zh_hk": {
                "tens": "十同個",
                "compare": "邊個大呀？",
                "order": "排好咗",
                "hop": "跟住數",
                "groups": "一組一組數",
            },
        }
        title = titles.get(code, titles["en"]).get(mode, titles["en"]["tens"])
        if mode == "hop" and int(beat.get("end") or 0) < int(beat.get("start") or 0):
            # Forward hops keep "Count on". Only a downward hop changes the title,
            # so an existing forward hop draws the same heading.
            title = _copy(lang)["back_title"]
        if mode == "numeral":
            title = {"en": "Read the number", "zh": "读出这个数", "zh_hk": "讀出呢個數"}[code]
        if mode == "groups" and _as_int(beat.get("a")) in _PLACE_GROUP_SIZES:
            title = {"en": "Count each group", "zh": "每组都数", "zh_hk": "每組都數"}[code]
        if mode == "tens":
            count = int(beat.get("count"))
            focus = str(beat.get("focus") or "").strip()
            if beat.get("rows"):
                title = {"en": "One hundred", "zh": "一百", "zh_hk": "一百"}[code]
            elif beat.get("exchange"):
                title = {"en": "Ten hundreds", "zh": "十个百", "zh_hk": "十個百"}[code]
            elif count > 999:
                title = _FOCUS_TITLES.get(focus, {}).get(code) or {
                    "en": "Four places", "zh": "四个数位", "zh_hk": "四個數位",
                }[code]
            elif count > 100:
                title = {"en": "Hundreds", "zh": "百、十和个", "zh_hk": "百、十同個"}[code]
        out = {"title": title, "mode": mode}
        if mode == "tens":
            out["count"] = int(beat.get("count"))
            if beat.get("pair_ones"):
                out["pair_ones"] = True
            if beat.get("rods_only"):
                out["rods_only"] = True
            if beat.get("rows"):
                out["rows"] = True
            if beat.get("exchange"):
                out["exchange"] = True
            if int(beat.get("count") or 0) > 999 or beat.get("exchange"):
                out["places"] = list(_PLACE_NAMES.get(code, _PLACE_NAMES["en"]))
                out["zero_note"] = _ZERO_NOTE.get(code, _ZERO_NOTE["en"])
            focus = str(beat.get("focus") or "").strip()
            if focus:
                out["focus"] = focus
            also = _four_also(beat)
            if also is not None:
                out["also"] = also
        elif mode == "numeral":
            out["n"] = int(beat.get("n"))
            out["places"] = list(_PLACE_NAMES.get(code, _PLACE_NAMES["en"]))
            also = _four_also(beat)
            if also is not None:
                out["also"] = also
        elif mode == "compare":
            out["a"] = int(beat.get("a"))
            out["b"] = int(beat.get("b"))
            if beat.get("symbol"):
                out["symbol"] = True
            if int(beat.get("a") or 0) >= 1000 or int(beat.get("b") or 0) >= 1000:
                out["places"] = list(_PLACE_NAMES.get(code, _PLACE_NAMES["en"]))
        elif mode == "order":
            out["values"] = _block_values(beat)
        elif mode == "hop":
            out["start"] = int(beat.get("start"))
            out["end"] = int(beat.get("end"))
            step = _hop_step(beat) or 1
            # A ones hop omits step, so an existing 0–999 hop keeps its labels.
            if step != 1:
                out["step"] = step
        elif mode == "groups":
            extra = _as_int(beat.get("b"))
            out["a"] = int(beat.get("a"))
            out["n"] = int(beat.get("n"))
            out["extra"] = 0 if extra is None else extra
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        out = {"mode": mode}
        if mode == "tens":
            out["count"] = int(beat.get("count"))
            if beat.get("pair_ones"):
                out["pair_ones"] = True
            if beat.get("rods_only"):
                out["rods_only"] = True
            if beat.get("rows"):
                out["rows"] = True
            if beat.get("exchange"):
                out["exchange"] = True
            focus = str(beat.get("focus") or "").strip()
            if focus:
                out["focus"] = focus
            also = _four_also(beat)
            if also is not None:
                out["also"] = also
        elif mode == "numeral":
            out["n"] = int(beat.get("n"))
            also = _four_also(beat)
            if also is not None:
                out["also"] = also
        elif mode == "compare":
            out["a"] = int(beat.get("a"))
            out["b"] = int(beat.get("b"))
            if beat.get("symbol"):
                out["symbol"] = True
        elif mode == "order":
            out["values"] = _block_values(beat)
        elif mode == "hop":
            out["start"] = int(beat.get("start"))
            out["end"] = int(beat.get("end"))
            step = _hop_step(beat) or 1
            # Omit the default so an existing ones hop keeps its cache key.
            if step != 1:
                out["step"] = step
        elif mode == "groups":
            extra = _as_int(beat.get("b"))
            out["a"] = int(beat.get("a"))
            out["n"] = int(beat.get("n"))
            out["extra"] = 0 if extra is None else extra
        return out


def messy_spots(n: int, width: float, height: float, gap: float) -> list[tuple[float, float]]:
    """Deterministic messy centres inside a box, at least ``gap`` apart.

    The same count always lands in the same pile, so the clip cache stays stable.
    """
    n = max(0, int(n))
    gap = max(0.05, float(gap))
    width = max(float(width), gap)
    height = max(float(height), gap)
    spots: list[tuple[float, float]] = []
    state = 23

    def rnd() -> float:
        nonlocal state
        state = (1103515245 * state + 12345) & 0x7FFFFFFF
        return state / 0x7FFFFFFF

    guard = 0
    while len(spots) < n and guard < n * 200:
        guard += 1
        x = (rnd() - 0.5) * width
        y = (rnd() - 0.5) * height
        if all((x - px) ** 2 + (y - py) ** 2 >= gap * gap for px, py in spots):
            spots.append((x, y))
    cols = max(1, int(width / gap))
    col = row = 0
    while len(spots) < n:
        spots.append((-width / 2 + (col + 0.5) * gap, height / 2 - (row + 0.5) * gap))
        col += 1
        if col >= cols:
            col = 0
            row += 1
    return spots


_ESTIMATE_PARTS = ("pile", "ten", "guess", "count", "close")
_ESTIMATE_REFERENCES = (50, 100)
_ESTIMATE_REF_PARTS = ("ref", "compare", "check", "spread")


def _estimate_totals(reference: int, count: int) -> list[int]:
    """Running totals for full reference groups, then a remainder when there is one."""
    reference = int(reference)
    count = int(count)
    if reference <= 0 or count <= reference:
        return []
    full, rem = divmod(count, reference)
    totals = [(index + 1) * reference for index in range(full)]
    if rem:
        totals.append(count)
    return totals


class EstimateGroup(SceneKind):
    """One step of an estimate: the pile, one ten, the guess, the count, or the check.

    ``count`` is 11 to 29, so there is at least one ten to guess with and at
    least one one left to find. ``part`` picks the beat. The guess is that many
    tens. The count beat lands on every ten and every one.

    A ``reference`` of 50 or 100 is the P2 path: compare another collection
    with a counted tray, record ``times`` times that reference, then check by
    groups. That path is three spoken lines. Counts 11–29 do not set
    ``reference`` and keep the one-line parts above.
    """

    name = "estimate_group"
    steps = 1

    def step_count(self, beat: dict) -> int:
        if _as_int(beat.get("reference")) is not None:
            return 3
        return self.steps

    def problems(self, beat: dict) -> list[str]:
        if _as_int(beat.get("reference")) is not None:
            return self._reference_problems(beat)
        found = []
        count = _as_int(beat.get("count"))
        if count is None or not 11 <= count <= 29 or count % 10 == 0:
            found.append("estimate_group count must be an integer from 11 to 29 with some ones left.")
        part = str(beat.get("part") or "").strip()
        if part not in _ESTIMATE_PARTS:
            found.append("estimate_group part must be pile, ten, guess, count, or close.")
        return found

    def _reference_problems(self, beat: dict) -> list[str]:
        found = []
        reference = _as_int(beat.get("reference"))
        if reference not in _ESTIMATE_REFERENCES:
            found.append("estimate_group reference must be 50 or 100.")
        count = _as_int(beat.get("count"))
        times = _as_int(beat.get("times"))
        if reference in _ESTIMATE_REFERENCES:
            if count is None or not reference < count <= 999:
                found.append("estimate_group reference count must be greater than the reference and at most 999.")
            elif len(_estimate_totals(reference, count)) > 6 or not _estimate_totals(reference, count):
                found.append("estimate_group reference count must stay within six groups.")
        elif count is None or not 30 <= count <= 999:
            found.append("estimate_group reference count must be greater than the reference and at most 999.")
        if times is None or not 2 <= times <= 6:
            found.append("estimate_group times must be an integer from 2 to 6.")
        part = str(beat.get("part") or "").strip()
        if part not in _ESTIMATE_REF_PARTS:
            found.append("estimate_group with a reference uses part ref, compare, check, or spread.")
        if beat.get("spread") and part != "check":
            found.append("estimate_group spread is only for the check part.")
        return found

    def labels(self, beat: dict, lang: str) -> dict:
        if _as_int(beat.get("reference")) is not None:
            return self._reference_labels(beat, lang)
        code = label_lang(lang)
        titles = {
            "en": "About how many?",
            "zh": "大约有多少个？",
            "zh_hk": "大約有幾多個呀？",
        }
        count = int(beat.get("count"))
        tens, ones = divmod(count, 10)
        return {
            "title": titles.get(code, titles["en"]),
            "count": count,
            "tens": tens,
            "ones": ones,
            "guess": tens * 10,
            "part": str(beat.get("part") or "").strip(),
        }

    def _reference_labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        part = str(beat.get("part") or "").strip()
        titles = {
            "ref": {"en": "Our reference", "zh": "参考的一组", "zh_hk": "參考嘅一組"},
            "compare": {"en": "About how many?", "zh": "大约有多少？", "zh_hk": "大約有幾多呀？"},
            "check": {"en": "Count in groups", "zh": "分组来数", "zh_hk": "分組嚟數"},
            "spread": {"en": "Same number", "zh": "数量没变", "zh_hk": "數量冇變"},
        }
        about = {"en": "about", "zh": "大约", "zh_hk": "大約"}
        title = titles.get(part, titles["ref"]).get(code, titles.get(part, titles["ref"])["en"])
        reference = int(beat.get("reference"))
        count = int(beat.get("count"))
        times = int(beat.get("times"))
        guess = times * reference
        estimate = f"{about.get(code, about['en'])} {guess}" if code == "en" else f"{about.get(code, about['en'])}{guess}"
        out = {
            "title": title,
            "part": part,
            "reference": reference,
            "count": count,
            "times": times,
            "guess": guess,
            "about": about.get(code, about["en"]),
            "estimate": estimate,
            "totals": _estimate_totals(reference, count),
        }
        if beat.get("spread"):
            out["spread"] = True
        return out

    def parameters(self, beat: dict) -> dict:
        if _as_int(beat.get("reference")) is not None:
            reference = int(beat.get("reference"))
            count = int(beat.get("count"))
            times = int(beat.get("times"))
            out = {
                "reference": reference,
                "count": count,
                "times": times,
                "guess": times * reference,
                "part": str(beat.get("part") or "").strip(),
            }
            if beat.get("spread"):
                out["spread"] = True
            return out
        count = int(beat.get("count"))
        tens, ones = divmod(count, 10)
        return {
            "count": count,
            "tens": tens,
            "ones": ones,
            "guess": tens * 10,
            "part": str(beat.get("part") or "").strip(),
        }


def _block_values(beat: dict) -> list[int]:
    values = []
    for key in ("a", "b", "n", "mark"):
        number = _as_int(beat.get(key))
        if number is None:
            if key in {"a", "b"}:
                return []
            break
        values.append(number)
    return values


register(OneTen())
register(TenAndOnes())
register(MakeTen())
register(CountObjects())
register(NumberTrack())
register(OrdinalRow())
register(PairCounters())
register(PartWhole())
register(NumberBlocks())
def _place_values(beat: dict) -> list[int]:
    values = []
    for key in ("a", "b", "c"):
        number = _as_int(beat.get(key))
        if number is None:
            break
        values.append(number)
    return values


class PlaceSum(SceneKind):
    """Line up ones and tens, then add or take away. No borrowing.

    ``op`` is ``add`` or ``sub``. ``a`` and ``b`` are 0 to 99, and ``c`` is an
    optional third number for an addition. A subtraction stays within each
    column. The answer stays within 99. Three spoken lines: the numbers, the
    ones, then the tens.
    """

    name = "place_sum"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        op = str(beat.get("op") or "").strip()
        values = _place_values(beat)
        if op not in {"add", "sub"}:
            return ["place_sum op must be add or sub."]
        if len(values) < 2 or any(not 0 <= v <= 99 for v in values):
            return ["place_sum needs two or three numbers from 0 to 99."]
        if op == "sub" and len(values) != 2:
            return ["place_sum subtraction uses two numbers."]
        if op == "sub":
            if values[0] % 10 < values[1] % 10 or values[0] // 10 < values[1] // 10:
                return ["place_sum subtraction stays inside each column."]
        elif sum(values) > 99:
            return ["place_sum addition stays within 99."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        op = str(beat.get("op") or "add").strip()
        titles = {
            "add": {"en": "Ones, then tens", "zh": "先个位，再十位", "zh_hk": "先個位，再十位"},
            "sub": {"en": "Ones, then tens", "zh": "先个位，再十位", "zh_hk": "先個位，再十位"},
        }
        table = titles.get(op, titles["add"])
        return {
            "title": table.get(code, table["en"]),
            "op": op,
            "values": _place_values(beat),
        }

    def parameters(self, beat: dict) -> dict:
        return {"op": str(beat.get("op") or "add").strip(), "values": _place_values(beat)}


_COLUMN_OPS = ("add", "sub", "pair", "chain")
# Index by place: 0 ones, 1 tens, 2 hundreds. On screen they read left to right.
_COLUMN_HEADERS = {
    "en": ("O", "T", "H"),
    "zh": ("个", "十", "百"),
    "zh_hk": ("個", "十", "百"),
}
# Opt-in. A lone 十 is a symmetric cross in Noto and reads as a plus.
_COLUMN_PLACE_HEADERS = {
    "en": ("O", "T", "H"),
    "zh": ("个位", "十位", "百位"),
    "zh_hk": ("個位", "十位", "百位"),
}
_COLUMN_TITLES = {
    "add": {"en": "Right to left", "zh": "从右往左", "zh_hk": "由右至左"},
    "sub": {"en": "Exchange first", "zh": "先退位", "zh_hk": "先退位"},
    "pair": {"en": "A helpful pair", "zh": "先配一对", "zh_hk": "先配一對"},
    "chain": {"en": "Left to right", "zh": "由左至右", "zh_hk": "由左至右"},
}
# Opt-in. A subtraction with no exchange should not say "Exchange first".
_COLUMN_LEADS = {
    "columns": {"en": "Write the columns", "zh": "写成竖式", "zh_hk": "寫成直式"},
}
_COLUMN_STILL = {"en": "still {n}", "zh": "还是{n}", "zh_hk": "仲係{n}"}
_CHAIN_SIGNS = ("+-", "-+", "++", "--")
_CHAIN_TAGS = {
    "first": {"en": "First", "zh": "第一次", "zh_hk": "第一次"},
    "final": {"en": "Final", "zh": "最后", "zh_hk": "最後"},
}


def _column_values(beat: dict) -> list[int]:
    values = []
    for key in ("a", "b", "c"):
        number = _as_int((beat or {}).get(key))
        if number is None:
            break
        values.append(number)
    return values


def _column_pace(beat: dict) -> str:
    return str((beat or {}).get("pace") or "").strip()


def _column_heads(beat: dict) -> str:
    return str((beat or {}).get("heads") or "").strip()


def _column_hold(beat: dict) -> str:
    return str((beat or {}).get("hold") or "").strip()


def _column_lead(beat: dict) -> str:
    return str((beat or {}).get("lead") or "").strip()


def _chain_signs(beat: dict) -> str:
    raw = str((beat or {}).get("signs") or "").strip()
    raw = raw.replace("−", "-").replace("–", "-").replace(" ", "")
    return raw


def _column_trio(beat: dict, stem: str) -> tuple[str, str, str]:
    return (
        str((beat or {}).get(f"{stem}_en") or "").strip(),
        str((beat or {}).get(f"{stem}_zh") or "").strip(),
        str((beat or {}).get(f"{stem}_zh_hk") or "").strip(),
    )


def chain_plan(values: list[int], signs: str) -> dict:
    """Left-to-right two-step result. The first result starts the next step."""
    first_sign, second_sign = signs[0], signs[1]
    first = values[0] + values[1] if first_sign == "+" else values[0] - values[1]
    final = first + values[2] if second_sign == "+" else first - values[2]
    return {
        "signs": signs,
        "values": [int(v) for v in values],
        "first": int(first),
        "final": int(final),
    }


def column_hop_script(values: list[int]) -> list[dict]:
    """Spoken steps when subtraction uses ``pace: hops``.

    The first step only shows the columns. A borrow that skips a zero is
    one hop per column: a hundred becomes 10 tens before one of those tens
    becomes 10 ones. Each hop keeps the starting total. A borrow from the
    next column stays on the step that writes that digit.
    """
    a, b = int(values[0]), int(values[1])
    width = _column_width("sub", [a, b])
    working = [(a // 10 ** place) % 10 for place in range(width)]
    taken = [(b // 10 ** place) % 10 for place in range(width)]
    steps: list[dict] = [{"kind": "show", "digits": list(working), "kept": a}]

    def snapshot(kind: str, exchange: list[dict], place: int | None, write: int | None) -> dict:
        kept = sum(working[index] * 10 ** index for index in range(width))
        row = {"kind": kind, "exchange": exchange, "digits": list(working), "kept": kept}
        if place is not None:
            row["place"] = place
        if write is not None:
            row["write"] = write
        return row

    for place in range(width):
        exchange: list[dict] = []
        if working[place] < taken[place]:
            source = place + 1
            while source < width and working[source] == 0:
                source += 1
            if source >= width:
                raise ValueError(f"column_calc cannot exchange {a} - {b}.")
            if source > place + 1:
                cursor = source
                while cursor > place:
                    below = cursor - 1
                    hop = [
                        {"place": cursor, "old": working[cursor], "new": working[cursor] - 1},
                        {"place": below, "old": working[below], "new": working[below] + 10},
                    ]
                    working[cursor] -= 1
                    working[below] += 10
                    steps.append(snapshot("hop", hop, None, None))
                    cursor -= 1
            else:
                exchange = [
                    {"place": source, "old": working[source], "new": working[source] - 1},
                    {"place": place, "old": working[place], "new": working[place] + 10},
                ]
                working[source] -= 1
                working[place] += 10
        steps.append(snapshot("write", exchange, place, working[place] - taken[place]))
    return steps


def _round_power(total: int) -> int:
    """How many trailing zeros. 200 is 2. A sum that is not a ten is 0."""
    if total <= 0 or total % 10:
        return 0
    power = 0
    while total % 10 == 0:
        power += 1
        total //= 10
    return power


def _helpful_join(values: list[int]) -> tuple[int, int] | None:
    """Indexes of the friendliest pair.

    The pair that makes the roundest ten wins. A tie prefers the larger sum,
    then the pair that starts further left.
    """
    best = None
    found = None
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            power = _round_power(values[i] + values[j])
            if power <= 0:
                continue
            key = (power, values[i] + values[j], -i, -j)
            if best is None or key > best:
                best = key
                found = (i, j)
    return found


def _column_width(op: str, values: list[int]) -> int:
    if op == "sub":
        return 3 if values[0] >= 100 else 2
    biggest = max(list(values) + [sum(values)])
    return 3 if biggest >= 100 else 2


def column_calc_plan(op: str, values: list[int]) -> dict:
    """Column steps for one valid ``column_calc``. Place 0 is the ones.

    Addition records the incoming carry, the digit to write, and the carry
    sent to the next column. Subtraction records each exchange before the
    digit is written: the source column drops by 1, a skipped 0 becomes 9,
    and the short column gains 10. A pair joins the friendly ten first.
    """
    op = str(op or "").strip()
    values = [int(v) for v in values]
    if op == "pair":
        join = _helpful_join(values)
        i, j = join if join is not None else (0, min(1, len(values) - 1))
        pair_sum = values[i] + values[j]
        rest_index = next(k for k in range(len(values)) if k not in {i, j})
        rest = values[rest_index]
        return {
            "op": "pair",
            "values": values,
            "width": 0,
            "join": [i, j],
            "pair": [values[i], values[j]],
            "pair_sum": pair_sum,
            "rest_index": rest_index,
            "rest": rest,
            "total": pair_sum + rest,
            "places": [],
        }
    width = _column_width(op, values)
    if op == "sub":
        a, b = values[0], values[1]
        working = [(a // 10 ** place) % 10 for place in range(width)]
        taken = [(b // 10 ** place) % 10 for place in range(width)]
        places = []
        for place in range(width):
            exchange = []
            if working[place] < taken[place]:
                source = place + 1
                while source < width and working[source] == 0:
                    source += 1
                if source >= width:
                    raise ValueError(f"column_calc cannot exchange {a} - {b}.")
                exchange.append({
                    "place": source,
                    "old": working[source],
                    "new": working[source] - 1,
                })
                working[source] -= 1
                for mid in range(source - 1, place, -1):
                    exchange.append({"place": mid, "old": working[mid], "new": 9})
                    working[mid] = 9
                exchange.append({
                    "place": place,
                    "old": working[place],
                    "new": working[place] + 10,
                })
                working[place] += 10
            places.append({
                "place": place,
                "have": working[place],
                "take": taken[place],
                "write": working[place] - taken[place],
                "incoming": 0,
                "carry": 0,
                "exchange": exchange,
            })
        return {
            "op": "sub",
            "values": values,
            "width": width,
            "total": a - b,
            "places": places,
            "join": [],
        }
    carry = 0
    places = []
    for place in range(width):
        incoming = carry
        column_sum = sum((value // 10 ** place) % 10 for value in values) + incoming
        carry = column_sum // 10
        places.append({
            "place": place,
            "incoming": incoming,
            "have": column_sum,
            "take": 0,
            "write": column_sum % 10,
            "carry": carry,
            "exchange": [],
        })
    return {
        "op": "add",
        "values": values,
        "width": width,
        "total": sum(values),
        "places": places,
        "join": [],
    }


class ColumnCalc(SceneKind):
    """Add, subtract, regroup, or take two left-to-right steps.

    ``op`` is ``add``, ``sub``, ``pair``, or ``chain``. Addition takes two
    or three numbers from 0 to 999 and keeps the total within 999.
    Subtraction takes ``a`` and ``b`` with ``0 <= b <= a <= 999`` and can
    exchange across a zero. ``pair`` takes three numbers and joins the
    friendly ten first. ``chain`` takes three numbers and ``signs``
    (``+-``, ``-+``, ``++``, or ``--``) and records the first result, then
    the final result.     Spoken lines are the setup, then one line per column
    from the ones. A pair or a chain is three lines. ``pace: hops`` splits
    a cross-zero exchange into one line per hop. ``heads: places`` writes
    个位 / 十位 / 百位. ``hold: rest`` adds one still line after the columns
    are written. ``lead: columns`` replaces the exchange heading on a
    subtraction that does not borrow. Omitting these keeps the earlier
    column drawing.
    """

    name = "column_calc"
    steps = 4

    def step_count(self, beat: dict) -> int:
        op = str((beat or {}).get("op") or "").strip()
        if op in {"pair", "chain"}:
            return 3
        values = _column_values(beat or {})
        if (
            op == "sub"
            and _column_pace(beat) == "hops"
            and len(values) == 2
            and 0 <= values[1] <= values[0] <= 999
        ):
            return len(column_hop_script(values))
        if op == "sub":
            top = values[0] if values else 0
            return 1 + (3 if top >= 100 else 2) + self._extra_hold(beat, op)
        if op == "add" and values:
            return 1 + _column_width("add", values) + self._extra_hold(beat, op)
        return 3

    def _extra_hold(self, beat: dict, op: str) -> int:
        """One still line after the columns. Absent unless the beat asks."""
        if _column_hold(beat) != "rest" or op not in {"add", "sub"}:
            return 0
        if op == "sub" and _column_pace(beat) == "hops":
            return 0
        return 1

    def problems(self, beat: dict) -> list[str]:
        op = str(beat.get("op") or "").strip()
        values = _column_values(beat)
        pace = _column_pace(beat)
        heads = _column_heads(beat)
        found: list[str] = []
        if pace and pace != "hops":
            found.append("column_calc pace must be hops.")
        if heads and heads != "places":
            found.append("column_calc heads must be places.")
        hold = _column_hold(beat)
        lead = _column_lead(beat)
        if hold and hold != "rest":
            found.append("column_calc hold must be rest.")
        elif hold == "rest" and (op not in {"add", "sub"} or pace == "hops"):
            found.append("column_calc hold rest is an extra line after an addition or a subtraction.")
        if lead and lead != "columns":
            found.append("column_calc lead must be columns.")
        elif lead == "columns" and op != "sub":
            found.append("column_calc lead columns is for a subtraction.")
        elif (
            lead == "columns"
            and op == "sub"
            and len(values) == 2
            and 0 <= values[1] <= values[0] <= 999
        ):
            plan = column_calc_plan("sub", values)
            if any(place.get("exchange") for place in plan["places"]):
                found.append("column_calc lead columns is for a subtraction that does not exchange.")
        if op not in _COLUMN_OPS:
            found.append("column_calc op must be add, sub, pair, or chain.")
            return found
        for stem, label in (("unit", "unit"), ("tag1", "tag1"), ("tag2", "tag2")):
            trio = _column_trio(beat, stem)
            if any(trio) and not all(trio):
                found.append(f"column_calc {label} needs en, zh, and zh_hk together.")
        if op == "chain":
            if pace == "hops":
                found.append("column_calc pace hops is for subtraction.")
            if len(values) != 3 or any(not 0 <= value <= 999 for value in values):
                found.append("column_calc chain needs three numbers from 0 to 999.")
            signs = _chain_signs(beat)
            if signs not in _CHAIN_SIGNS:
                found.append("column_calc chain signs must be +-, -+, ++, or --.")
            elif len(values) == 3 and all(0 <= value <= 999 for value in values):
                plan = chain_plan(values, signs)
                if not (0 <= plan["first"] <= 999 and 0 <= plan["final"] <= 999):
                    found.append("column_calc chain keeps both results within 0 to 999.")
            return found
        if any(_column_trio(beat, stem)[0] for stem in ("unit", "tag1", "tag2")) or any(
            _column_trio(beat, stem)[1] or _column_trio(beat, stem)[2]
            for stem in ("unit", "tag1", "tag2")
        ):
            if op != "chain":
                found.append("column_calc unit and tags are for a chain.")
        if pace == "hops" and op != "sub":
            found.append("column_calc pace hops is for subtraction.")
        if op == "add":
            if len(values) < 2 or any(not 0 <= value <= 999 for value in values):
                found.append("column_calc addition needs two or three numbers from 0 to 999.")
            elif sum(values) > 999:
                found.append("column_calc addition stays within 999.")
            return found
        if op == "sub":
            if len(values) != 2:
                found.append("column_calc subtraction uses two numbers.")
            else:
                first, second = values
                if not (0 <= second <= first <= 999):
                    found.append("column_calc subtraction needs 0 <= b <= a <= 999.")
            return found
        if len(values) != 3 or any(not 0 <= value <= 999 for value in values):
            found.append("column_calc pair needs three numbers from 0 to 999.")
        elif sum(values) > 999:
            found.append("column_calc pair stays within 999.")
        elif _helpful_join(values) is None:
            found.append("column_calc pair needs two numbers that make a ten.")
        return found

    def _ready_plan(self, beat: dict, op: str, values: list[int]) -> dict | None:
        if op == "chain":
            return None
        if self.problems(dict(beat, op=op)):
            return None
        return column_calc_plan(op, values)

    def _chain_labels(self, beat: dict, code: str, values: list[int], signs: str) -> dict:
        title = _COLUMN_TITLES["chain"].get(code, _COLUMN_TITLES["chain"]["en"])
        out = {
            "title": title,
            "op": "chain",
            "values": values,
            "headers": [],
            "width": 0,
            "total": 0,
            "places": [],
            "join": [],
            "signs": signs,
        }
        if len(values) == 3 and signs in _CHAIN_SIGNS:
            plan = chain_plan(values, signs)
            if 0 <= plan["first"] <= 999 and 0 <= plan["final"] <= 999:
                out["first"] = plan["first"]
                out["final"] = plan["final"]
                out["total"] = plan["final"]
        for stem, fallback in (("tag1", "first"), ("tag2", "final")):
            trio = _column_trio(beat, stem)
            if all(trio):
                text = {"en": trio[0], "zh": trio[1], "zh_hk": trio[2]}.get(code, trio[0])
            else:
                text = _CHAIN_TAGS[fallback].get(code, _CHAIN_TAGS[fallback]["en"])
            out[stem] = text
        unit = _column_trio(beat, "unit")
        if all(unit):
            text = {"en": unit[0], "zh": unit[1], "zh_hk": unit[2]}.get(code, unit[0])
            out["unit"] = text
            # A Latin word needs its own gap. 本 / 張 already sit clear of the digits.
            if text.isascii():
                out["unit_gap"] = "word"
        return out

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        op = str(beat.get("op") or "add").strip()
        if op not in _COLUMN_OPS:
            op = "add"
        values = _column_values(beat)
        if op == "chain":
            return self._chain_labels(beat, code, values, _chain_signs(beat))
        title = _COLUMN_TITLES[op].get(code, _COLUMN_TITLES[op]["en"])
        if op == "sub" and _column_lead(beat) == "columns":
            titled = _COLUMN_LEADS["columns"]
            title = titled.get(code, titled["en"])
        out = {"title": title, "op": op, "values": values, "headers": [], "width": 0, "total": 0, "places": [], "join": []}
        plan = self._ready_plan(beat, op, values)
        if plan is None:
            return out
        width = int(plan.get("width") or 0)
        table = _COLUMN_PLACE_HEADERS if _column_heads(beat) == "places" else _COLUMN_HEADERS
        names = table.get(code, table["en"])
        out["headers"] = [names[place] for place in range(width - 1, -1, -1)]
        out["width"] = width
        out["total"] = int(plan.get("total") or 0)
        out["places"] = plan.get("places") or []
        out["join"] = list(plan.get("join") or [])
        if op == "sub" and values:
            out["still"] = _COLUMN_STILL.get(code, _COLUMN_STILL["en"]).format(n=values[0])
            if _column_pace(beat) == "hops" and len(values) == 2 and 0 <= values[1] <= values[0] <= 999:
                out["pace"] = "hops"
                out["script"] = column_hop_script(values)
        if op == "pair":
            out["pair"] = list(plan["pair"])
            out["pair_sum"] = int(plan["pair_sum"])
            out["rest"] = int(plan["rest"])
            out["rest_index"] = int(plan["rest_index"])
        if _column_heads(beat) == "places":
            out["heads"] = "places"
        if self._extra_hold(beat, op):
            out["hold"] = "rest"
        return out

    def parameters(self, beat: dict) -> dict:
        op = str(beat.get("op") or "").strip()
        values = _column_values(beat)
        params: dict = {"op": op, "values": values}
        if op == "chain":
            params["signs"] = _chain_signs(beat)
        elif op == "pair" and len(values) == 3:
            join = _helpful_join(values)
            if join is not None:
                params["join"] = [join[0], join[1]]
        elif op in {"add", "sub"} and values and not self.problems(beat):
            params["width"] = column_calc_plan(op, values)["width"]
        if _column_pace(beat) == "hops" and op == "sub":
            params["pace"] = "hops"
        if _column_heads(beat) == "places":
            params["heads"] = "places"
        if self._extra_hold(beat, op):
            params["hold"] = "rest"
        if _column_lead(beat) == "columns" and op == "sub":
            params["lead"] = "columns"
        return params


_ROW_PARTS = ("rows", "match", "gap", "hold", "equal")


class RowMatch(SceneKind):
    """Match two rows, then count the counters with no partner.

    ``a`` and ``b`` are 0 to 12. ``part`` is ``rows``, ``match``, ``gap``,
    ``hold``, or ``equal``. ``equal`` needs the same count on both rows.
    ``gap`` counts the unmatched counters, one landing per spoken number.
    """

    name = "row_match"
    steps = 1

    def problems(self, beat: dict) -> list[str]:
        found = []
        a, b = _as_int(beat.get("a")), _as_int(beat.get("b"))
        if a is None or b is None or not (0 <= a <= 12 and 0 <= b <= 12):
            found.append("row_match needs a and b from 0 to 12.")
        part = str(beat.get("part") or "").strip()
        if part not in _ROW_PARTS:
            found.append("row_match part must be rows, match, gap, hold, or equal.")
        elif part == "equal" and a is not None and b is not None and a != b:
            found.append("row_match part equal needs the same count on both rows.")
        elif part == "gap" and a is not None and b is not None and a == b:
            found.append("row_match part gap needs one row with counters left over.")
        return found

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        titles = {"en": "How many more?", "zh": "多多少？", "zh_hk": "多幾多呀？"}
        return {
            "title": titles.get(code, titles["en"]),
            "a": int(beat.get("a")),
            "b": int(beat.get("b")),
            "part": str(beat.get("part") or "").strip(),
        }

    def parameters(self, beat: dict) -> dict:
        return {
            "a": int(beat.get("a")),
            "b": int(beat.get("b")),
            "part": str(beat.get("part") or "").strip(),
        }



def _equal_phrase(lang: str) -> dict[str, str]:
    """On-screen words for ``equal_groups``. zh is 简体. zh_hk is 繁體."""
    table = {
        "en": {
            "groups": "Equal groups",
            "unequal": "Not equal",
            "rearrange": "Same counters",
            "write": "Multiply",
            "contrast": "Not this sum",
            "count": "Rows and columns",
            "turn": "Turn the array",
            "pair": "Same product",
            "facts": "Build the fact",
            "n_groups": "{n} groups",
            "n_each": "{n} in each",
            "not_equal": "Not equal",
            "still": "Still {n}",
            "equal_now": "Equal now",
            "product": "product",
            "multiply": "× sign",
            "not_this": "Not this",
            "same": "Same product",
            "n_rows": "{n} rows",
            "n_cols": "{n} columns",
            "in_row": "{n} in each row",
            "in_col": "{n} in each column",
            "same_counters": "Same counters",
            "add_group": "Add one group",
            "parts": "Two parts",
            "story": "The story",
            "split": "Two parts",
            "double": "Double",
            "remove": "Take away",
            "remove_group": "Take away one group",
            "remove_groups": "Take away {n} groups",
            "not_one": "Not one counter",
            "add_n": "Add {n}",
            "whole": "Whole group",
            "fact": "The fact",
            "one_group": "1 group",
            "one_row": "1 row",
            "one_col": "1 column",
            "empty_groups": "Empty groups",
            "no_groups": "No groups",
            "zero_contrast": "Not adding zero",
            "empty": "Empty",
            "none": "No trays taken",
            "would": "Each would hold {n}",
            "not_same": "Not the same",
            "known": "Known facts",
            "table": "One row",
            "blank_title": "Blank products",
            "counted": "Counted",
            "derived": "Derived",
            "recalled": "Recalled",
            "looked": "Looked up",
            "same_marks": "Same marks",
            "range": "2 × 2 to 10 × 10",
            "sections": "A small part",
        },
        "zh": {
            "groups": "等量分组",
            "unequal": "各组不同",
            "rearrange": "还是这些",
            "write": "乘法",
            "contrast": "不是相加",
            "count": "行和列",
            "turn": "转动排列",
            "pair": "积相同",
            "facts": "建立算式",
            "n_groups": "{n}组",
            "n_each": "每组{n}个",
            "not_equal": "不相等",
            "still": "还是{n}",
            "equal_now": "现在相等",
            "product": "积",
            "multiply": "乘号",
            "not_this": "不是相加",
            "same": "积相同",
            "n_rows": "{n}行",
            "n_cols": "{n}列",
            "in_row": "每行{n}个",
            "in_col": "每列{n}个",
            "same_counters": "还是这些",
            "add_group": "再加一组",
            "parts": "分成两部分",
            "story": "这个情境",
            "split": "分成两部分",
            "double": "加倍",
            "remove": "拿走",
            "remove_group": "拿走整组",
            "remove_groups": "拿走{n}组",
            "not_one": "不是一个",
            "add_n": "加{n}",
            "whole": "整组",
            "fact": "这条算式",
            "one_group": "1组",
            "one_row": "1行",
            "one_col": "1列",
            "empty_groups": "空组",
            "no_groups": "没有组",
            "zero_contrast": "不是加零",
            "empty": "空",
            "none": "没有取盘",
            "would": "每盘原定{n}个",
            "not_same": "不一样",
            "known": "已知算式",
            "table": "一行",
            "blank_title": "积先留空",
            "counted": "点算",
            "derived": "推算",
            "recalled": "记得",
            "looked": "查表",
            "same_marks": "分数不变",
            "range": "2 × 2到10 × 10",
            "sections": "一小部分",
        },
        "zh_hk": {
            "groups": "等量分組",
            "unequal": "各組唔同",
            "rearrange": "仲係呢啲",
            "write": "乘法",
            "contrast": "唔係相加",
            "count": "行同列",
            "turn": "轉動排列",
            "pair": "積相同",
            "facts": "建立算式",
            "n_groups": "{n}組",
            "n_each": "每組{n}個",
            "not_equal": "唔相等",
            "still": "仲係{n}",
            "equal_now": "而家相等",
            "product": "積",
            "multiply": "乘號",
            "not_this": "唔係相加",
            "same": "積相同",
            "n_rows": "{n}行",
            "n_cols": "{n}列",
            "in_row": "每行{n}個",
            "in_col": "每列{n}個",
            "same_counters": "仲係呢啲",
            "add_group": "再加一組",
            "parts": "分成兩部分",
            "story": "呢個情境",
            "split": "分成兩部分",
            "double": "加倍",
            "remove": "攞走",
            "remove_group": "攞走成組",
            "remove_groups": "攞走{n}組",
            "not_one": "唔係一個",
            "add_n": "加{n}",
            "whole": "成組",
            "fact": "呢條算式",
            "one_group": "1組",
            "one_row": "1行",
            "one_col": "1列",
            "empty_groups": "空組",
            "no_groups": "冇組",
            "zero_contrast": "唔係加零",
            "empty": "空",
            "none": "沒有取盤",
            "would": "每盤原定{n}個",
            "not_same": "唔同",
            "known": "已知算式",
            "table": "一行",
            "blank_title": "積先留空",
            "counted": "點算",
            "derived": "推算",
            "recalled": "記得",
            "looked": "查表",
            "same_marks": "分數不變",
            "range": "2 × 2到10 × 10",
            "sections": "一小部分",
        },
    }
    return table[label_lang(lang)]


def _count_word(copy: dict, n: int, many: str, one: str) -> str:
    """Plural label for 2–10. The singular form is only used when the count is 1."""
    if int(n) == 1:
        return copy[one]
    return copy[many].format(n=int(n))


def _equal_text(beat: dict, stem: str, lang: str) -> str:
    """A lesson-authored line for one language. Empty when that field is omitted."""
    code = label_lang(lang)
    return str((beat or {}).get(f"{stem}_{code}") or "").strip()


class EqualGroups(SceneKind):
    """Equal groups, a story, a fact split, a multiplication sentence, an array, or a fact family.

    ``number_blocks`` mode ``groups`` is unchanged. Pictures for P2-NUM-12 to
    P2-NUM-15 keep the same fields and the same limits they already use.

    ``mode`` ``groups`` takes ``groups`` (1–10) and ``each`` (1–10), at most 40
    counters. A 1 is one tray, or one counter in a tray. Counts from 2 to 10
    draw the same picture as before. ``unequal`` takes ``counts`` (2–5 trays,
    1–10 each, not all equal, total at most 20). ``rearrange`` takes those
    counts and ``each``, which must divide the total and make a different
    grouping. ``sentence`` takes ``groups`` (2–6), ``each`` (1–10), and
    ``action`` ``write``, ``contrast``, or ``story``. ``story`` may set
    ``left_*``, ``right_*``, and ``unit_*`` so the two factors and the total
    carry a unit. ``array`` takes ``rows`` (1–10), ``cols`` (1–10), at most 80
    counters, and ``action`` ``count``, ``turn``, ``pair``, ``parts``,
    ``fact``, or ``story``. A row or column of 1 is legal, including a turn
    that connects 1 × n with n × 1. ``fact`` writes one product. ``story``
    uses the same unit labels as a sentence story. ``parts`` also takes
    ``k``, the first part's row count. ``facts`` takes ``each`` (1–10),
    ``groups`` (1–10), and ``more`` (0 or 1). The finished set stays within
    10 groups and 100 counters. ``action: neighbour`` adds one group and
    writes the bridge sum instead of skip-counting. ``split`` takes ``a``
    groups of ``b``, ``k``, and ``op`` ``+`` or ``-``. ``+`` builds ``k``
    groups and ``a - k`` groups. ``-`` starts from ``k`` groups and removes
    ``k - a`` whole groups. A double is a ``+`` split whose two parts are
    equal. ``zero`` draws n empty trays (``each: 0``) or no trays
    (``groups: 0``), including 0 × 0. ``action: contrast`` puts n × 0 = 0
    beside n + 0 = n. ``table`` draws 1 to 4 cells, with blank products,
    a swapped pair, or method labels. Three spoken lines.
    """

    name = "equal_groups"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        return equal_groups_problems(beat)

    def labels(self, beat: dict, lang: str) -> dict:
        if equal_groups_problems(beat):
            return {"title": "", "mode": str(beat.get("mode") or "").strip()}
        plan = equal_groups_plan(beat)
        copy = _equal_phrase(lang)
        mode = plan["mode"]
        action = str(plan.get("action") or "")
        title_key = action if mode in {"sentence", "array"} else mode
        out = dict(plan)
        out["title"] = copy[title_key] if title_key in copy else copy["groups"]
        group_n = plan.get("groups")
        if not group_n:
            group_n = len(plan.get("counts") or [])
        out["groups_label"] = _count_word(copy, int(group_n or 0), "n_groups", "one_group")
        out["each_label"] = copy["n_each"].format(n=plan.get("each") or 0)
        out["not_equal"] = copy["not_equal"]
        out["still"] = copy["still"].format(n=plan.get("total") or 0)
        out["equal_now"] = copy["equal_now"]
        out["product"] = copy["product"]
        out["multiply"] = copy["multiply"]
        out["not_this"] = copy["not_this"]
        out["same"] = copy["same"]
        out["same_counters"] = copy["same_counters"]
        out["add_group"] = copy["add_group"]
        if mode == "array":
            out["rows_label"] = _count_word(copy, plan["rows"], "n_rows", "one_row")
            out["cols_label"] = _count_word(copy, plan["cols"], "n_cols", "one_col")
            out["in_row"] = copy["in_row"].format(n=plan["cols"])
            out["in_col"] = copy["in_col"].format(n=plan["rows"])
            out["turned_rows_label"] = _count_word(copy, plan["turned_rows"], "n_rows", "one_row")
            out["turned_in_row"] = copy["in_row"].format(n=plan["turned_cols"])
        if mode == "sentence":
            out["add_tokens"] = _sum_tokens(plan["addends"], plan["total"])
            out["times_tokens"] = _times_tokens(plan["times"])
            out["swap_tokens"] = _times_tokens(plan["swapped"])
            out["plus_tokens"] = _sum_tokens(plan["plus"][:2], plan["plus"][2])
        if mode == "array" and action in {"turn", "pair", "parts", "fact", "story"}:
            out["times_tokens"] = _times_tokens([plan["rows"], plan["cols"], plan["total"]])
        if mode == "array" and action in {"turn", "pair", "parts", "story"}:
            out["swap_tokens"] = _times_tokens([plan["cols"], plan["rows"], plan["total"]])
        if mode == "array" and action == "parts":
            out["sum_tokens"] = _sum_tokens(plan["sum"][:2], plan["sum"][2])
            out["part1_label"] = str(plan["part1"])
            out["part2_label"] = str(plan["part2"])
        if mode == "sentence" and action == "story":
            left = _equal_text(beat, "left", lang)
            right = _equal_text(beat, "right", lang)
            unit = _equal_text(beat, "unit", lang)
            if left:
                out["groups_label"] = left
            if right:
                out["each_label"] = right
            out["unit_label"] = unit or str(plan.get("total") or "")
            out["title"] = copy["story"]
        if mode == "array" and action == "story":
            left = _equal_text(beat, "left", lang)
            right = _equal_text(beat, "right", lang)
            unit = _equal_text(beat, "unit", lang)
            if left:
                out["groups_label"] = left
            else:
                out["groups_label"] = out.get("rows_label") or ""
            if right:
                out["each_label"] = right
            else:
                out["each_label"] = out.get("in_row") or ""
            out["unit_label"] = unit or str(plan.get("total") or "")
            out["title"] = copy["story"]
        if mode == "facts":
            out["fact_tokens"] = _times_tokens(plan["fact"])
            out["next_tokens"] = _times_tokens(plan["next_fact"])
            if plan.get("action") == "neighbour":
                out["bridge_tokens"] = _sum_tokens(plan["bridge"][:2], plan["bridge"][2])
                out["add_n"] = copy["add_n"].format(n=plan["each"])
        if mode == "split":
            if plan["op"] == "-":
                out["title"] = copy["remove"]
            else:
                out["title"] = copy["double"] if plan.get("double") else copy["split"]
            out["part1_label"] = str(plan["part1"])
            out["part2_label"] = str(plan["part2"])
            out["fact_tokens"] = _times_tokens(plan["fact"])
            out["double_label"] = copy["double"]
            out["whole"] = copy["whole"]
            out["not_one"] = copy["not_one"]
            if plan["op"] == "+":
                out["sum_tokens"] = _sum_tokens(plan["sum"][:2], plan["sum"][2])
            else:
                out["start_tokens"] = _times_tokens(plan["start_fact"])
                out["minus_tokens"] = [str(plan["minus"][0]), "−", str(plan["minus"][1]), "=", str(plan["minus"][2])]
                drop = int(plan["drop"])
                out["remove_label"] = copy["remove_group"] if drop == 1 else copy["remove_groups"].format(n=drop)
        if mode == "zero":
            if action == "contrast":
                out["title"] = copy["zero_contrast"]
            elif int(plan.get("groups") or 0) == 0:
                out["title"] = copy["no_groups"]
            else:
                out["title"] = copy["empty_groups"]
            out["empty"] = copy["empty"]
            out["none"] = copy["none"]
            out["not_same"] = copy["not_same"]
            out["times_tokens"] = _times_tokens(plan["times"])
            if plan.get("plus"):
                out["plus_tokens"] = _sum_tokens(plan["plus"][:2], plan["plus"][2])
            if int(plan.get("groups") or 0) == 0:
                if int(plan.get("each") or 0) == 0:
                    out["would"] = copy["n_each"].format(n=0)
                else:
                    out["would"] = copy["would"].format(n=plan["each"])
            else:
                out["groups_label"] = _count_word(copy, int(plan["groups"]), "n_groups", "one_group")
                out["each_label"] = copy["n_each"].format(n=0)
        if mode == "table":
            if action == "blank":
                out["title"] = copy["blank_title"]
            elif action == "pairs":
                out["title"] = copy["sections"]
            elif action == "track":
                out["title"] = copy["known"]
            else:
                out["title"] = copy["table"]
            out["methods_labels"] = [copy["counted"], copy["derived"], copy["recalled"], copy["looked"]]
            out["same_marks"] = copy["same_marks"]
            out["range"] = copy["range"]
            out["sections"] = copy["sections"]
        if mode == "unequal":
            out["groups_label"] = copy["n_groups"].format(n=len(plan["counts"]))
        if mode == "rearrange":
            out["groups_label"] = copy["n_groups"].format(n=plan["groups"])
            out["each_label"] = copy["n_each"].format(n=plan["each"])
        return out

    def parameters(self, beat: dict) -> dict:
        if equal_groups_problems(beat):
            return {"mode": str(beat.get("mode") or "").strip()}
        plan = equal_groups_plan(beat)
        kept = (
            "mode", "action", "groups", "each", "counts", "rows", "cols",
            "more", "total", "a", "b", "k", "op",
        )
        return {key: plan[key] for key in kept if key in plan}


def _money_pair(raw, cents_max: int) -> tuple[int, int] | None:
    """Dollars and cents. Cents may pass 99 only when one dollar was renamed."""
    if isinstance(raw, bool) or not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    dollars, cents = _as_int(raw[0]), _as_int(raw[1])
    if dollars is None or cents is None:
        return None
    if not 0 <= dollars <= 999 or not 0 <= cents <= cents_max:
        return None
    return dollars, cents


def _money_value(pair: tuple[int, int]) -> int:
    return pair[0] * 100 + pair[1]


def _money_add(left: tuple[int, int], right: tuple[int, int]) -> tuple[int, int]:
    total = _money_value(left) + _money_value(right)
    return total // 100, total % 100


def _one_dollar_rename(before: tuple[int, int], after: tuple[int, int]) -> bool:
    """1 dollar becomes 100 cents. The amount of money stays the same."""
    return after[0] == before[0] - 1 and after[1] == before[1] + 100


def money_change_plan(beat: dict) -> dict:
    """Numbers ``money_change`` draws. The beat must already be valid."""
    part = str(beat.get("part") or "").strip()
    if part == "change":
        paid = _money_pair(beat.get("paid"), 99)
        price = _money_pair(beat.get("price"), 99)
        regroup = _money_pair(beat.get("regroup"), 199)
        left = _money_pair(beat.get("left"), 99)
        assert paid and price and regroup and left
        return {"part": part, "paid": paid, "price": price, "regroup": regroup, "left": left}
    if part == "count":
        price = _money_pair(beat.get("price"), 99)
        paid = _money_pair(beat.get("paid"), 99)
        hops_raw = beat.get("hops") or []
        hops = [_money_pair(item, 99) for item in hops_raw]
        assert price and paid and len(hops) == 2 and all(hops)
        first = _money_add(price, hops[0])
        change = _money_add(hops[0], hops[1])
        return {
            "part": part,
            "price": price,
            "hops": hops,
            "paid": paid,
            "reach": [first, paid],
            "change": change,
        }
    start = _money_pair(beat.get("start"), 99)
    first = _money_pair(beat.get("first"), 99)
    after = _money_pair(beat.get("after"), 99)
    regroup = _money_pair(beat.get("regroup"), 199)
    second = _money_pair(beat.get("second"), 99)
    left = _money_pair(beat.get("left"), 99)
    assert start and first and after and regroup and second and left
    return {
        "part": "spend",
        "start": start,
        "first": first,
        "after": after,
        "regroup": regroup,
        "second": second,
        "left": left,
    }


_MONEY_PARTS = ("change", "count", "spend")
_MONEY_UNIT = {
    "en": ("dollars", "cents"),
    "zh": ("元", "分"),
    "zh_hk": ("元", "分"),
}
_MONEY_ROLE = {
    "paid": {"en": "Paid", "zh": "付款", "zh_hk": "付款"},
    "price": {"en": "Price", "zh": "价钱", "zh_hk": "價錢"},
    "same": {"en": "Same", "zh": "同值", "zh_hk": "同值"},
    "change": {"en": "Change", "zh": "找赎", "zh_hk": "找贖"},
    "left": {"en": "Left", "zh": "余下", "zh_hk": "餘低"},
    "start": {"en": "Start", "zh": "原有", "zh_hk": "原有"},
    "spent": {"en": "Spend", "zh": "花去", "zh_hk": "花咗"},
    "now": {"en": "Now", "zh": "现在", "zh_hk": "而家"},
}
_MONEY_EXCHANGE = {
    "en": "1 dollar = 100 cents",
    "zh": "1元 = 100分",
    "zh_hk": "1元 = 100分",
}
_MONEY_TITLES = {
    "change": {"en": "Give change", "zh": "找赎", "zh_hk": "找贖"},
    "count": {"en": "Count on", "zh": "数上去", "zh_hk": "數上去"},
    "spend": {"en": "Two spends", "zh": "买两件", "zh_hk": "買兩件"},
}


def _money_hop_tag(hop: tuple[int, int], code: str) -> str:
    dollars, cents = hop
    unit_d, unit_c = _MONEY_UNIT[code]
    if code == "en":
        if dollars and cents:
            phrase = f"+ {dollars} {unit_d} {cents} {unit_c}"
        elif dollars:
            phrase = f"+ {dollars} {unit_d}"
        else:
            phrase = f"+ {cents} {unit_c}"
        return phrase + "."
    if dollars and cents:
        return f"+ {dollars}{unit_d}{cents}{unit_c}"
    if dollars:
        return f"+ {dollars}{unit_d}"
    return f"+ {cents}{unit_c}"


def _money_line(role: str, pair: tuple[int, int], code: str, *, sign: str = "", note: str = "") -> dict:
    line = {
        "role": _MONEY_ROLE[role][code],
        "sign": sign,
        "dollars": pair[0],
        "cents": pair[1],
        "unit_d": _MONEY_UNIT[code][0],
        "unit_c": _MONEY_UNIT[code][1],
        "gold": pair[1] >= 100,
        "note": note,
    }
    # Latin words need a real gap. 元 and 分 already sit against the digits.
    if code == "en":
        line["unit_gap"] = "word"
    return line


class MoneyChange(SceneKind):
    """Dollars and cents, one renamed dollar, and the change.

    ``part`` is ``change``, ``count``, or ``spend``. Amounts are
    ``[dollars, cents]``. A renamed dollar is written as 100 cents, so
    10 dollars 0 cents becomes 9 dollars 100 cents. Three spoken lines.
    ``coin_row`` is unchanged: this scene is opt-in.
    """

    name = "money_change"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        part = str(beat.get("part") or "").strip()
        if part not in _MONEY_PARTS:
            return ["money_change part must be change, count, or spend."]
        if part == "change":
            paid = _money_pair(beat.get("paid"), 99)
            price = _money_pair(beat.get("price"), 99)
            regroup = _money_pair(beat.get("regroup"), 199)
            left = _money_pair(beat.get("left"), 99)
            if paid is None or price is None or left is None:
                return ["money_change change needs paid, price, and left as dollars and cents, cents 0 to 99."]
            if regroup is None or not _one_dollar_rename(paid, regroup):
                return ["money_change regroup renames 1 dollar as 100 cents, and the money stays the same."]
            if _money_value(price) > _money_value(paid):
                return ["money_change price cannot be more than the payment."]
            if _money_value(paid) - _money_value(price) != _money_value(left):
                return ["money_change left must be the payment take away the price."]
            return []
        if part == "count":
            price = _money_pair(beat.get("price"), 99)
            paid = _money_pair(beat.get("paid"), 99)
            hops_raw = beat.get("hops")
            if not isinstance(hops_raw, list) or len(hops_raw) != 2:
                return ["money_change count needs two hops."]
            hops = [_money_pair(item, 99) for item in hops_raw]
            if price is None or paid is None or any(hop is None or _money_value(hop) <= 0 for hop in hops):
                return ["money_change count needs a price, a payment, and two hops of dollars and cents."]
            if _money_add(_money_add(price, hops[0]), hops[1]) != paid:
                return ["money_change count must reach the payment."]
            return []
        start = _money_pair(beat.get("start"), 99)
        first = _money_pair(beat.get("first"), 99)
        after = _money_pair(beat.get("after"), 99)
        regroup = _money_pair(beat.get("regroup"), 199)
        second = _money_pair(beat.get("second"), 99)
        left = _money_pair(beat.get("left"), 99)
        if any(item is None for item in (start, first, after, second, left)):
            return ["money_change spend needs start, first, after, second, and left as dollars and cents."]
        if _money_value(start) - _money_value(first) != _money_value(after):
            return ["money_change after must be the start take away the first spend."]
        if regroup is None or not _one_dollar_rename(after, regroup):
            return ["money_change regroup renames 1 dollar as 100 cents, and the money stays the same."]
        if _money_value(regroup) - _money_value(second) != _money_value(left):
            return ["money_change left must be the regrouped money take away the second spend."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        part = str(beat.get("part") or "").strip()
        title = _MONEY_TITLES.get(part, _MONEY_TITLES["change"])
        out = {
            "title": title.get(code, title["en"]),
            "part": part,
            "lang": code,
            "rows": [],
        }
        if self.problems(beat):
            return out
        plan = money_change_plan(beat)
        note = _MONEY_EXCHANGE.get(code, _MONEY_EXCHANGE["en"])
        if part == "change":
            out["rows"] = [
                {"lines": [
                    _money_line("paid", plan["paid"], code),
                    _money_line("price", plan["price"], code),
                ]},
                {"lines": [_money_line("same", plan["regroup"], code, note=note)]},
                {"lines": [_money_line("change", plan["left"], code)]},
            ]
        elif part == "count":
            out["rows"] = [
                {"lines": [_money_line("price", plan["price"], code)]},
                {"lines": [_money_line("now", plan["reach"][0], code, sign=_money_hop_tag(plan["hops"][0], code))]},
                {"lines": [
                    _money_line("paid", plan["paid"], code, sign=_money_hop_tag(plan["hops"][1], code)),
                    _money_line("change", plan["change"], code),
                ]},
            ]
        else:
            out["rows"] = [
                {"lines": [
                    _money_line("start", plan["start"], code),
                    _money_line("spent", plan["first"], code, sign="−"),
                    _money_line("left", plan["after"], code, sign="="),
                ]},
                {"lines": [_money_line("same", plan["regroup"], code, sign="=", note=note)]},
                {"lines": [
                    _money_line("spent", plan["second"], code, sign="−"),
                    _money_line("left", plan["left"], code, sign="="),
                ]},
            ]
        return out

    def parameters(self, beat: dict) -> dict:
        part = str(beat.get("part") or "").strip()
        if self.problems(beat):
            return {"part": part}
        plan = money_change_plan(beat)
        params = {"part": part}
        for key, value in plan.items():
            if key == "part":
                continue
            if isinstance(value, tuple):
                params[key] = [value[0], value[1]]
            elif isinstance(value, list) and value and isinstance(value[0], tuple):
                params[key] = [[item[0], item[1]] for item in value]
            else:
                params[key] = value
        return params


def share_groups_plan(beat: dict) -> dict:
    """Counters, trays or groups, and any leftover. The beat must already be valid."""
    mode = str(beat.get("mode") or "").strip()
    part = str(beat.get("part") or "").strip()
    total = int(beat.get("n"))
    size = int(beat.get("d"))
    full, left = divmod(total, size)
    if mode == "share":
        return {"mode": mode, "part": part, "n": total, "d": size, "each": full, "groups": size, "left": left}
    return {"mode": mode, "part": part, "n": total, "d": size, "each": size, "groups": full, "left": left}


_SHARE_MODES = ("share", "group")
_SHARE_PARTS = ("fair", "left")
_SHARE_TITLES = {
    "share": {"en": "Share equally", "zh": "平均分", "zh_hk": "平均分"},
    "group": {"en": "Make groups", "zh": "分组", "zh_hk": "分組"},
}


def _share_count_label(n: int, kind: str, code: str) -> str:
    """Short on-screen words. ``kind`` is trays, each, groups, size, or left."""
    if code == "en":
        if kind == "trays":
            return "1 tray" if n == 1 else f"{n} trays"
        if kind == "each":
            return f"{n} in each"
        if kind == "groups":
            return "1 group" if n == 1 else f"{n} groups"
        if kind == "size":
            return f"{n} in a group"
        return f"{n} left"
    if code == "zh":
        if kind == "trays":
            return f"{n}盘"
        if kind == "each":
            return f"每盘{n}个"
        if kind == "groups":
            return f"{n}组"
        if kind == "size":
            return f"每组{n}个"
        return f"剩{n}个"
    if kind == "trays":
        return f"{n}盤"
    if kind == "each":
        return f"每盤{n}個"
    if kind == "groups":
        return f"{n}組"
    if kind == "size":
        return f"每組{n}個"
    return f"剩{n}個"


_SHARE_ASIDE = {
    "share": {"en": "Not one more", "zh": "不够再分", "zh_hk": "唔夠再分"},
    "group": {"en": "Not a full group", "zh": "不够一组", "zh_hk": "唔夠一組"},
}

# Opt-in pictures for naming a remainder, checking, and comparing two divisions.
# Omitted ``read`` never consults these tables.
_SHARE_READS = ("names", "open", "check", "array", "pair", "story", "seats")
_SHARE_STORIES = ("stickers", "packs")
_SHARE_REM = {"en": "remainder", "zh": "余", "zh_hk": "餘"}
_SHARE_ROLES = {
    "en": ("dividend", "divisor", "quotient", "remainder"),
    "zh": ("被除数", "除数", "商", "余数"),
    "zh_hk": ("被除數", "除數", "商", "餘數"),
}


def _share_plain_problems(beat: dict) -> list[str]:
    """The batch-9 checks. Callers use this only when ``read`` is omitted."""
    mode = str(beat.get("mode") or "").strip()
    part = str(beat.get("part") or "").strip()
    if mode not in _SHARE_MODES:
        return ["share_groups mode must be share or group."]
    if part not in _SHARE_PARTS:
        return ["share_groups part must be fair or left."]
    total, size = _span(beat.get("n"), 1, 24), _span(beat.get("d"), 2, 6)
    if total is None or size is None:
        return ["share_groups needs n from 1 to 24 and d from 2 to 6."]
    full, left = divmod(total, size)
    if full < 1 or full > 8:
        return ["share_groups makes 1 to 8 full shares or full groups."]
    if mode == "share" and full > 8:
        return ["share_groups keeps at most 8 counters in a tray."]
    if part == "fair" and left != 0:
        return ["share_groups fair uses every counter."]
    if part == "left" and not 0 < left < size:
        return ["share_groups left keeps a leftover smaller than one more share or group."]
    return []


def _share_quot(n_raw, d_raw) -> tuple[str, int, int]:
    """Quotient and remainder for an opt-in division. Zero is never the divisor."""
    total, size = _as_int(n_raw), _as_int(d_raw)
    if size == 0:
        return "share_groups does not divide by zero.", 0, 0
    if total is None or size is None or not 0 <= total <= 24 or not 1 <= size <= 8:
        return "share_groups read needs n from 0 to 24 and d from 1 to 8.", 0, 0
    quotient, remainder = divmod(total, size)
    if quotient > 8:
        return "share_groups read makes at most 8 full shares or full groups.", quotient, remainder
    return "", quotient, remainder


def _share_part_fit(part: str, remainder: int) -> str:
    if part not in _SHARE_PARTS:
        return "share_groups part must be fair or left."
    if remainder == 0 and part != "fair":
        return "share_groups remainder 0 uses part fair."
    if remainder > 0 and part != "left":
        return "share_groups with a remainder uses part left."
    return ""


def _share_read_problems(beat: dict) -> list[str]:
    read = str(beat.get("read") or "").strip()
    if read not in _SHARE_READS:
        return [f"share_groups read must be one of {', '.join(_SHARE_READS)}."]
    mode = str(beat.get("mode") or "").strip()
    part = str(beat.get("part") or "").strip()
    if read == "pair":
        if mode != "group":
            return ["share_groups pair uses mode group."]
        if part:
            return ["share_groups pair does not take part."]
        err, _q, _r = _share_quot(beat.get("n"), beat.get("d"))
        if err:
            return [err]
        other = beat.get("also")
        if not isinstance(other, (list, tuple)) or len(other) != 2:
            return ["share_groups pair needs also: [n, d] for the second division."]
        err, _q2, _r2 = _share_quot(other[0], other[1])
        return [err] if err else []
    if mode not in _SHARE_MODES:
        return ["share_groups mode must be share or group."]
    err, quotient, remainder = _share_quot(beat.get("n"), beat.get("d"))
    if err:
        return [err]
    total = int(_as_int(beat.get("n")) or 0)
    fit = _share_part_fit(part, remainder)
    if read == "names":
        if total == 0 and mode != "share":
            return ["share_groups shows 0 counters as empty trays, so use mode share."]
        if mode == "share" and quotient == 0 and total != 0:
            return ["share_groups share with quotient 0 is only a total of 0. Use mode group for a quotient of 0."]
        return [fit] if fit else []
    if read == "open":
        if mode != "group":
            return ["share_groups open uses mode group."]
        if quotient < 2:
            return ["share_groups open holds back one full group, so the quotient is at least 2."]
        return [fit] if fit else []
    if read == "check":
        if mode != "group":
            return ["share_groups check uses mode group."]
        if quotient < 1:
            return ["share_groups check needs at least one full group."]
        return [fit] if fit else []
    if read == "array":
        if mode != "group" or part != "fair" or remainder != 0 or quotient < 1:
            return ["share_groups array uses mode group and part fair, with at least one row."]
        return []
    if read == "story":
        story = str(beat.get("story") or "").strip()
        if story not in _SHARE_STORIES:
            return ["share_groups story must be stickers or packs."]
        if story == "stickers" and mode != "share":
            return ["share_groups stickers uses mode share."]
        if story == "packs" and mode != "group":
            return ["share_groups packs uses mode group."]
        if quotient < 1 or remainder <= 0:
            return ["share_groups story keeps a remainder and at least one full share or pack."]
        return [fit] if fit else []
    if mode != "group":
        return ["share_groups seats uses mode group."]
    if quotient < 1 or remainder <= 0:
        return ["share_groups seats needs full tables and children still standing."]
    return [fit] if fit else []


def _share_sentence(n: int, d: int, q: int, r: int, code: str) -> str:
    """One remainder fact. The quotient stays with the remainder."""
    if code == "en":
        return f"{n} ÷ {d} = {q} remainder {r}"
    word = "余" if code == "zh" else "餘"
    return f"{n}÷{d}={q}{word}{r}"


def _share_eq_lines(n: int, d: int, q: int, r: int, code: str) -> list[str]:
    return [_share_sentence(n, d, q, r, code)]


def _share_motion(read: str, mode: str, n: int, d: int, q: int) -> str:
    if read == "open":
        return "open"
    if read == "check":
        return "check"
    if read == "array":
        return "array"
    if read == "pair":
        return "pair"
    if read == "seats":
        return "seats"
    if mode == "share" and n == 0:
        return "empty"
    if mode == "group" and d == 1 and q >= 1:
        return "ones"
    if mode == "group" and q == 0:
        return "none"
    if mode == "share":
        return "share"
    return "group"


def _share_read_labels(beat: dict, code: str) -> dict:
    """On-screen words for one opt-in division picture. The beat is already valid."""
    read = str(beat.get("read") or "").strip()
    mode = str(beat.get("mode") or "").strip()
    part = str(beat.get("part") or "").strip()
    _err, quotient, remainder = _share_quot(beat.get("n"), beat.get("d"))
    total, size = int(beat.get("n")), int(beat.get("d"))
    if mode == "share":
        each, groups = quotient, size
    else:
        each, groups = size, quotient
    motion = _share_motion(read, mode, total, size, quotient)
    sentence = _share_sentence(total, size, quotient, remainder, code)
    steps: list[list[str]] = [[], [], []]
    title = ""
    extra: dict = {}
    if read == "names":
        dividend, divisor, quo_word = _SHARE_ROLES[code][:3]
        if total == 0:
            title = {"en": "Share zero", "zh": "分0个", "zh_hk": "分0個"}[code]
        elif quotient == 0:
            title = {"en": "Quotient 0", "zh": "商是0", "zh_hk": "商係0"}[code]
        elif remainder == 0 and size == 1 and mode == "share":
            title = {"en": "One tray", "zh": "一个盘", "zh_hk": "一個盤"}[code]
        elif remainder == 0 and size == 1 and mode == "group":
            title = {"en": "Groups of 1", "zh": "每组1个", "zh_hk": "每組1個"}[code]
        elif remainder == 0 and total == size and mode == "share":
            title = {"en": "One in each", "zh": "每盘1个", "zh_hk": "每盤1個"}[code]
        elif remainder == 0:
            title = {"en": "Remainder 0", "zh": "余数是0", "zh_hk": "餘數係0"}[code]
        else:
            title = {"en": "Quotient and remainder", "zh": "商和余数", "zh_hk": "商同餘數"}[code]
        steps = [
            [f"{total} {dividend}"],
            [f"{size} {divisor}", f"{quotient} {quo_word}"],
            _share_eq_lines(total, size, quotient, remainder, code),
        ]
    elif read == "open":
        title = {"en": "Not finished yet", "zh": "还没分完", "zh_hk": "未分完"}[code]
        held, loose = quotient - 1, remainder + size
        note = {
            "en": "Not finished",
            "zh": "还没分完",
            "zh_hk": "未分完",
        }[code]
        smaller = {
            "en": f"{remainder} is smaller than {size}",
            "zh": f"{remainder}比{size}小",
            "zh_hk": f"{remainder}比{size}細",
        }[code]
        steps = [
            [*_share_eq_lines(total, size, held, loose, code), note],
            [],
            [*_share_eq_lines(total, size, quotient, remainder, code), smaller],
        ]
        extra = {"open_groups": held, "open_left": loose, "open_equation": _share_sentence(total, size, held, loose, code)}
    elif read == "check":
        title = {"en": f"Check {total} ÷ {size}", "zh": f"验算{total}÷{size}", "zh_hk": f"驗算{total}÷{size}"}[code]
        product = size * quotient
        steps = [
            [f"{size} × {quotient} = {product}"],
            [f"{quotient} × {size} = {product}"],
            [f"{product} + {remainder} = {total}", f"{_SHARE_REM[code]} {remainder}"],
        ]
        sentence = f"{size} × {quotient} + {remainder} = {total}"
        extra = {"product": product}
    elif read == "array":
        title = {"en": "Two division facts", "zh": "两条除法", "zh_hk": "兩條除法"}[code]
        steps = [
            [f"{quotient} × {size} = {total}"],
            [f"{total} ÷ {quotient} = {size}"],
            [f"{total} ÷ {size} = {quotient}"],
        ]
        sentence = f"{total} ÷ {quotient} = {size}"
        extra = {"rows": quotient, "cols": size, "equation_2": f"{total} ÷ {size} = {quotient}"}
    elif read == "pair":
        title = {"en": "Two questions", "zh": "两条题目", "zh_hk": "兩條題目"}[code]
        other = beat.get("also")
        n2, d2 = int(other[0]), int(other[1])
        q2, r2 = divmod(n2, d2)
        steps = [
            _share_eq_lines(total, size, quotient, remainder, code),
            _share_eq_lines(n2, d2, q2, r2, code),
            [{"en": "Not the same", "zh": "结果不同", "zh_hk": "結果唔同"}[code]],
        ]
        extra = {
            "also": [n2, d2],
            "also_q": q2,
            "also_r": r2,
            "equation_2": _share_sentence(n2, d2, q2, r2, code),
        }
    elif read == "story":
        story = str(beat.get("story") or "").strip()
        if story == "stickers":
            title = {"en": "Share the stickers", "zh": "分贴纸", "zh_hk": "分貼紙"}[code]
            each_line = {"en": f"{quotient} each", "zh": f"每人{quotient}张", "zh_hk": f"每人{quotient}張"}[code]
            left_line = {"en": f"{remainder} kept", "zh": f"老师留{remainder}张", "zh_hk": f"老師留{remainder}張"}[code]
        else:
            title = {"en": "Full packs", "zh": "完整包装", "zh_hk": "完整包裝"}[code]
            each_line = {"en": f"{quotient} full packs", "zh": f"{quotient}个完整包", "zh_hk": f"{quotient}個完整包"}[code]
            left_line = {"en": f"{remainder} loose", "zh": f"{remainder}枝未包", "zh_hk": f"{remainder}枝未包"}[code]
        steps = [[], [each_line], [*_share_eq_lines(total, size, quotient, remainder, code), left_line]]
        extra = {"story": story, "line_a": each_line, "line_b": left_line}
    else:
        tables = quotient + 1
        title = {"en": "How many tables?", "zh": "要多少桌？", "zh_hk": "要幾多桌？"}[code]
        count = {"en": f"{tables} tables", "zh": f"{tables}桌", "zh_hk": f"{tables}桌"}[code]
        steps = [[], _share_eq_lines(total, size, quotient, remainder, code), [count]]
        extra = {"tables": tables, "line_a": count}
    out = {
        "title": title,
        "mode": mode,
        "part": part,
        "lang": code,
        "read": read,
        "motion": motion,
        "n": total,
        "d": size,
        "each": each,
        "groups": groups,
        "left": remainder,
        "quotient": quotient,
        "remainder": remainder,
        "line_a": extra.pop("line_a", ""),
        "line_b": extra.pop("line_b", ""),
        "aside": "",
        "equation": sentence,
        "steps": steps,
    }
    out.update(extra)
    return out


class ShareGroups(SceneKind):
    """Share counters into equal trays, or make groups of a fixed size.

    ``mode`` is ``share`` or ``group``. ``part`` is ``fair`` or ``left``.
    ``n`` is the counters and ``d`` is the trays, or the size of one group.
    A leftover is shown aside. It is not named as a remainder. Three spoken
    lines. ``equal_groups`` and ``number_blocks`` are unchanged.

    ``read`` is opt-in. When it is omitted, the checks and the labels above
    are the whole picture. ``names``, ``open``, ``check``, ``array``,
    ``pair``, ``story``, and ``seats`` add the division pictures used once
    remainders are named. Those beats may use n 0–24 and d 1–8. Zero is
    never the divisor.
    """

    name = "share_groups"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        read = str(beat.get("read") or "").strip()
        if not read:
            if beat.get("also") is not None or str(beat.get("story") or "").strip():
                return ["share_groups also and story need an opt-in read."]
            return _share_plain_problems(beat)
        return _share_read_problems(beat)

    def labels(self, beat: dict, lang: str) -> dict:
        if str(beat.get("read") or "").strip():
            code = label_lang(lang)
            mode = str(beat.get("mode") or "").strip()
            part = str(beat.get("part") or "").strip()
            if self.problems(beat):
                return {
                    "title": "",
                    "mode": mode,
                    "part": part,
                    "lang": code,
                    "read": str(beat.get("read") or "").strip(),
                    "n": 0,
                    "d": 0,
                    "each": 0,
                    "groups": 0,
                    "left": 0,
                    "line_a": "",
                    "line_b": "",
                    "aside": "",
                    "equation": "",
                    "steps": [[], [], []],
                }
            return _share_read_labels(beat, code)
        code = label_lang(lang)
        mode = str(beat.get("mode") or "").strip()
        part = str(beat.get("part") or "").strip()
        title = _SHARE_TITLES.get(mode, _SHARE_TITLES["share"])
        out = {
            "title": title.get(code, title["en"]),
            "mode": mode,
            "part": part,
            "lang": code,
            "n": 0,
            "d": 0,
            "each": 0,
            "groups": 0,
            "left": 0,
            "line_a": "",
            "line_b": "",
            "aside": "",
            "equation": "",
        }
        if self.problems(beat):
            return out
        plan = share_groups_plan(beat)
        out.update({key: plan[key] for key in ("n", "d", "each", "groups", "left")})
        if mode == "share":
            out["line_a"] = _share_count_label(plan["groups"], "trays", code)
            out["line_b"] = _share_count_label(plan["each"], "each", code)
        else:
            out["line_a"] = _share_count_label(plan["each"], "size", code)
            out["line_b"] = _share_count_label(plan["groups"], "groups", code)
        if part == "left":
            out["line_b"] = _share_count_label(plan["left"], "left", code)
            out["aside"] = _SHARE_ASIDE[mode].get(code, _SHARE_ASIDE[mode]["en"])
        else:
            out["equation"] = f"{plan['n']} ÷ {plan['d']} = {plan['groups'] if mode == 'group' else plan['each']}"
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        part = str(beat.get("part") or "").strip()
        read = str(beat.get("read") or "").strip()
        if not read:
            if self.problems(beat):
                return {"mode": mode, "part": part}
            return share_groups_plan(beat)
        if self.problems(beat):
            return {"mode": mode, "part": part, "read": read}
        face = _share_read_labels(beat, "en")
        kept = {
            "read": read,
            "mode": mode,
            "part": part,
            "motion": face.get("motion"),
            "n": face["n"],
            "d": face["d"],
            "each": face["each"],
            "groups": face["groups"],
            "left": face["left"],
            "quotient": face["quotient"],
            "remainder": face["remainder"],
        }
        for key in ("open_groups", "open_left", "product", "rows", "cols", "also", "also_q", "also_r", "tables", "story"):
            if key in face:
                kept[key] = face[key]
        return kept


register(EstimateGroup())
register(RowMatch())
register(PlaceSum())
register(ColumnCalc())
register(EqualGroups())
register(ShareGroups())


_FLAT_KINDS = ("triangle", "quad", "pentagon", "hexagon", "circle")
_SOLID_KINDS = ("prism", "cylinder", "pyramid", "cone", "sphere")
_LINE_PARTS = ("marks", "lines", "routes", "links")
_FLAT_PARTS = ("one", "row", "turn", "outline", "sides", "check", "model", "build")
_LINK_STORIES = ("join", "short", "tilt")
_JOIN_RESULTS = ("quad", "triangle", "pentagon", "hexagon")
_FLAT_NAMES = {
    "triangle": {"en": "Triangle", "zh": "三角形", "zh_hk": "三角形"},
    "quad": {"en": "Four sides", "zh": "四条边", "zh_hk": "四條邊"},
    "pentagon": {"en": "Five sides", "zh": "五条边", "zh_hk": "五條邊"},
    "hexagon": {"en": "Six sides", "zh": "六条边", "zh_hk": "六條邊"},
    "circle": {"en": "Round", "zh": "圆形", "zh_hk": "圓形"},
}
_SOLID_NAMES = {
    "prism": {"en": "Prism", "zh": "柱体", "zh_hk": "柱體"},
    "cylinder": {"en": "Cylinder", "zh": "圆柱体", "zh_hk": "圓柱體"},
    "pyramid": {"en": "Pyramid", "zh": "锥体", "zh_hk": "錐體"},
    "cone": {"en": "Cone", "zh": "圆锥体", "zh_hk": "圓錐體"},
    "sphere": {"en": "Sphere", "zh": "球体", "zh_hk": "球體"},
}
_LINE_WORDS = {
    "straight": {"en": "Straight", "zh": "直的", "zh_hk": "直嘅"},
    "curve": {"en": "Curved", "zh": "弯的", "zh_hk": "彎嘅"},
}


def _shape_heading(beat: dict, lang: str, fallback: dict[str, str]) -> str:
    code = label_lang(lang)
    suffix = {"en": "en", "zh": "zh", "zh_hk": "zh_hk"}[code]
    written = str(beat.get(f"title_{suffix}") or "").strip()
    return written or fallback.get(code, fallback["en"])


def _named(table: dict, key: str, lang: str) -> str:
    code = label_lang(lang)
    row = table.get(key) or {}
    return row.get(code, row.get("en", ""))


def _quad_number(beat: dict, key: str, low: int, high: int):
    number = _as_int((beat or {}).get(key))
    if number is None or not low <= number <= high:
        return None
    return number


def _quad_sides(value, name: str) -> tuple[list[int] | None, str]:
    if value is None:
        return [], ""
    if not isinstance(value, list):
        return None, f"flat_shape {name} must be a list of sides."
    found = []
    for item in value:
        number = _as_int(item)
        if number is None or number not in {0, 1, 2, 3} or number in found:
            return None, f"flat_shape {name} uses each side 0, 1, 2, or 3 once."
        found.append(number)
    return found, ""


class ShapeLine(SceneKind):
    """Points, a straight line, and a curve. Three spoken lines.

    ``part`` is ``marks``, ``lines``, or ``routes``. ``marks`` counts ``n``
    places (1 to 4) on the second line.

    ``part: links`` is opt-in. It draws three connections between P and Q.
    ``straight`` is which of A, B, C is the straight segment. ``turn`` rotates
    that same drawing. ``story`` is ``join``, ``short``, or ``tilt``. Leaving
    ``part`` as marks, lines, or routes ignores those fields.
    """

    name = "shape_line"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        part = str(beat.get("part") or "").strip()
        if part == "links":
            if _as_int(beat.get("straight")) not in {0, 1, 2}:
                return ["shape_line links straight must be 0, 1, or 2."]
            turn = _as_int(beat.get("turn")) if beat.get("turn") not in (None, "") else 0
            if turn is None or not -180 <= turn <= 180:
                return ["shape_line links turn must be a whole number from -180 to 180."]
            if str(beat.get("story") or "").strip() not in _LINK_STORIES:
                return ["shape_line links story must be join, short, or tilt."]
            return []
        if part not in _LINE_PARTS:
            return ["shape_line part must be marks, lines, or routes."]
        if part == "marks":
            count = _as_int(beat.get("n")) or 3
            if not 1 <= count <= 4:
                return ["shape_line marks need n from 1 to 4."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        part = str(beat.get("part") or "").strip()
        if part == "links":
            turn = _as_int(beat.get("turn")) if beat.get("turn") not in (None, "") else 0
            return {
                "title": _shape_heading(beat, lang, {
                    "en": "Line segments",
                    "zh": "线段",
                    "zh_hk": "線段",
                }),
                "part": "links",
                "which": _as_int(beat.get("straight")) or 0,
                "turn": 0 if turn is None else turn,
                "story": str(beat.get("story") or "").strip(),
            }
        count = _as_int(beat.get("n")) or 3
        return {
            "title": _shape_heading(beat, lang, {
                "en": "Points and lines",
                "zh": "点和线",
                "zh_hk": "點同線",
            }),
            "part": part,
            "n": count,
            "straight": _named(_LINE_WORDS, "straight", lang),
            "curve": _named(_LINE_WORDS, "curve", lang),
        }

    def parameters(self, beat: dict) -> dict:
        part = str(beat.get("part") or "").strip()
        if part == "links":
            face = self.labels(beat, "en")
            return {
                "part": "links",
                "straight": face["which"],
                "turn": face["turn"],
                "story": face["story"],
            }
        return {"part": part, "n": _as_int(beat.get("n")) or 3}


def _flat_quad_problems(beat: dict, part: str) -> list[str]:
    """Opt-in quadrilateral pictures. ``one``, ``row``, and ``turn`` never call this."""
    if part == "outline":
        return []
    if part == "build":
        stage = _as_int(beat.get("stage"))
        if stage not in {1, 2, 3}:
            return ["flat_shape build stage must be 1, 2, or 3."]
        return []
    width = _quad_number(beat, "w", 40, 220)
    height = _quad_number(beat, "h", 40, 220)
    angle = _quad_number(beat, "a", 20, 160)
    if width is None or height is None or angle is None:
        return ["flat_shape sides, check, and model need w, h, and a in range."]
    turn = _as_int(beat.get("turn")) if beat.get("turn") not in (None, "") else 0
    if turn is None or not -180 <= turn <= 180:
        return ["flat_shape turn must be a whole number from -180 to 180."]
    if part == "model":
        if beat.get("repair") not in (None, True, False):
            return ["flat_shape repair must be true or false."]
        if beat.get("push") not in (None, True, False):
            return ["flat_shape push must be true or false."]
        if beat.get("push") is True:
            if beat.get("repair") is True:
                return ["flat_shape push does not repair in the same picture."]
            if angle != 90:
                return ["flat_shape push starts from a right angle."]
            return []
        if angle == 90 and beat.get("repair") is True:
            return ["flat_shape model repair starts from a corner that is not a right angle."]
        return []
    highlight, message = _quad_sides(beat.get("highlight"), "highlight")
    if message:
        return [message]
    also, message = _quad_sides(beat.get("also"), "also")
    if message:
        return [message]
    if part == "sides" and not highlight:
        return ["flat_shape sides needs highlight."]
    if highlight and also and set(highlight) & set(also):
        return ["flat_shape also must not repeat a highlighted side."]
    if "labels" in beat and beat.get("labels") not in (True, False):
        return ["flat_shape labels must be true or false."]
    if "checks" in beat and beat.get("checks") not in (True, False):
        return ["flat_shape checks must be true or false."]
    return []


def _flat_quad_face(beat: dict, part: str) -> dict:
    turn = _as_int(beat.get("turn")) if beat.get("turn") not in (None, "") else 0
    face = {
        "part": part,
        "w": _quad_number(beat, "w", 40, 220) or 0,
        "h": _quad_number(beat, "h", 40, 220) or 0,
        "a": _quad_number(beat, "a", 20, 160) or 0,
        "turn": 0 if turn is None else turn,
    }
    if part == "sides":
        highlight, _message = _quad_sides(beat.get("highlight"), "highlight")
        face["highlight"] = highlight or []
        also, _message = _quad_sides(beat.get("also"), "also")
        if also:
            face["also"] = also
        face["labels"] = beat.get("labels") is not False
    elif part == "check":
        face["labels"] = beat.get("labels") is not False
        face["checks"] = beat.get("checks") is not False
    elif part == "model":
        face["push"] = beat.get("push") is True
        face["repair"] = beat.get("repair") is not False and not face["push"]
    return face


class FlatShape(SceneKind):
    """A flat shape, a row of up to three, or the same shape turned.

    ``part`` is ``one``, ``row``, or ``turn``. ``one`` counts the straight
    sides on the second line. A circle has no straight sides. ``row`` uses
    ``items``. ``turn`` is degrees, default 20.

    Opt-in parts, ignored by every earlier lesson: ``outline`` is the indented
    four-side close; ``sides`` is labelled ABCD with ``highlight`` and optional
    ``also``; ``check`` marks equal sides and right angles; ``model`` is a
    strip frame that can repair its corners. ``build`` is the dot-grid
    construction (``stage`` 1, 2, or 3). ``push: true`` on ``model`` slants a
    right angle and then turns the model. ``w``, ``h``, ``a``, and ``turn``
    are drawing sizes, not spoken degrees.
    """

    name = "flat_shape"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        part = str(beat.get("part") or "one").strip()
        if part in {"outline", "sides", "check", "model", "build"}:
            return _flat_quad_problems(beat, part)
        if part not in _FLAT_PARTS:
            return ["flat_shape part must be one, row, or turn."]
        if part == "row":
            items = beat.get("items")
            if not isinstance(items, list) or not 1 <= len(items) <= 3:
                return ["flat_shape row needs one to three items."]
            if any(str(item) not in _FLAT_KINDS for item in items):
                return ["flat_shape items must be triangle, quad, pentagon, hexagon, or circle."]
            return []
        kind = str(beat.get("kind") or "").strip()
        if kind not in _FLAT_KINDS:
            return ["flat_shape kind must be triangle, quad, pentagon, hexagon, or circle."]
        if part == "turn":
            turn = _as_int(beat.get("turn")) or 20
            if not -180 <= turn <= 180:
                return ["flat_shape turn must be from -180 to 180."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        part = str(beat.get("part") or "one").strip()
        if part in {"outline", "sides", "check", "model", "build"}:
            titles = {
                "outline": {"en": "Four sides", "zh": "四条边", "zh_hk": "四條邊"},
                "sides": {"en": "Adjacent and opposite", "zh": "邻边和对边", "zh_hk": "鄰邊同對邊"},
                "check": {"en": "Check the shape", "zh": "检查图形", "zh_hk": "檢查圖形"},
                "model": {"en": "Fix the corners", "zh": "改好四角", "zh_hk": "改好四角"},
                "build": {"en": "Draw the shape", "zh": "画出图形", "zh_hk": "畫出圖形"},
            }
            face = {"title": _shape_heading(beat, lang, titles[part])}
            if part == "outline":
                face["part"] = "outline"
                return face
            if part == "build":
                face["part"] = "build"
                face["stage"] = _as_int(beat.get("stage")) or 0
                return face
            face.update(_flat_quad_face(beat, part))
            if not face.get("push"):
                face.pop("push", None)
            return face
        kind = str(beat.get("kind") or "").strip()
        items = [str(item) for item in (beat.get("items") or [])]
        return {
            "title": _shape_heading(beat, lang, {
                "en": "Name the shape",
                "zh": "认识这个图形",
                "zh_hk": "認識呢個圖形",
            }),
            "part": part,
            "kind": kind,
            "items": items,
            "name": _named(_FLAT_NAMES, kind, lang),
            "names": [_named(_FLAT_NAMES, item, lang) for item in items],
            "turn": _as_int(beat.get("turn")) or 20,
        }

    def parameters(self, beat: dict) -> dict:
        part = str(beat.get("part") or "one").strip()
        if part == "outline":
            return {"part": "outline"}
        if part == "build":
            return {"part": "build", "stage": _as_int(beat.get("stage")) or 0}
        if part in {"sides", "check", "model"}:
            face = _flat_quad_face(beat, part)
            kept = {
                "part": part,
                "w": face["w"],
                "h": face["h"],
                "a": face["a"],
                "turn": face["turn"],
            }
            if part == "sides":
                kept["highlight"] = list(face["highlight"])
                if face.get("also"):
                    kept["also"] = list(face["also"])
                if face.get("labels"):
                    kept["labels"] = True
            elif part == "check":
                if face.get("labels"):
                    kept["labels"] = True
                if face.get("checks"):
                    kept["checks"] = True
            elif face.get("push"):
                kept["push"] = True
            elif face.get("repair"):
                kept["repair"] = True
            return kept
        return {
            "part": part,
            "kind": str(beat.get("kind") or "").strip(),
            "items": [str(item) for item in (beat.get("items") or [])],
            "turn": _as_int(beat.get("turn")) or 20,
        }


class ShapeJoin(SceneKind):
    """Two pieces meet. The last line shows only the outside sides.

    ``result`` is ``quad``, ``triangle``, ``pentagon``, or ``hexagon``.
    """

    name = "shape_join"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        result = str(beat.get("result") or "").strip()
        if result not in _JOIN_RESULTS:
            return ["shape_join result must be quad, triangle, pentagon, or hexagon."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        result = str(beat.get("result") or "").strip()
        return {
            "title": _shape_heading(beat, lang, {
                "en": "Put shapes together",
                "zh": "拼在一起",
                "zh_hk": "拼埋一齊",
            }),
            "result": result,
            "name": _named(_FLAT_NAMES, result if result != "quad" else "quad", lang),
        }

    def parameters(self, beat: dict) -> dict:
        return {"result": str(beat.get("result") or "").strip()}


class SolidShape(SceneKind):
    """One solid, two solids, or the same solid turned. Three spoken lines.

    ``items`` lists one or two of prism, cylinder, pyramid, cone, sphere.
    ``part`` ``turn`` rotates a single solid. ``part`` ``stack`` sets the
    second solid down on the first. Optional ``turns`` is one angle per item,
    so a pair can show a can standing and the same can lying on its side.
    """

    name = "solid_shape"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        items = beat.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 2:
            return ["solid_shape needs one or two items."]
        if any(str(item) not in _SOLID_KINDS for item in items):
            return ["solid_shape items must be prism, cylinder, pyramid, cone, or sphere."]
        part = str(beat.get("part") or "pair").strip()
        if part not in {"pair", "turn", "stack"}:
            return ["solid_shape part must be pair, turn, or stack."]
        if part == "turn" and len(items) != 1:
            return ["solid_shape turn uses one item."]
        if part == "stack" and len(items) != 2:
            return ["solid_shape stack uses two items."]
        turns = beat.get("turns")
        if turns is not None:
            if not isinstance(turns, list) or len(turns) != len(items):
                return ["solid_shape turns must be one angle per item."]
            for angle in turns:
                value = _as_int(angle)
                if value is None or not -180 <= value <= 180:
                    return ["solid_shape turns must be from -180 to 180."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        items = [str(item) for item in beat.get("items") or []]
        out = {
            "title": _shape_heading(beat, lang, {
                "en": "Solid shapes",
                "zh": "认识立体",
                "zh_hk": "認識立體",
            }),
            "part": str(beat.get("part") or "pair").strip(),
            "items": items,
            "names": [_named(_SOLID_NAMES, item, lang) for item in items],
            "turn": _as_int(beat.get("turn")) or 25,
        }
        if beat.get("turns") is not None:
            out["turns"] = [_as_int(angle) or 0 for angle in beat.get("turns") or []]
        return out

    def parameters(self, beat: dict) -> dict:
        params = {
            "part": str(beat.get("part") or "pair").strip(),
            "items": [str(item) for item in (beat.get("items") or [])],
            "turn": _as_int(beat.get("turn")) or 25,
        }
        if beat.get("turns") is not None:
            params["turns"] = [_as_int(angle) or 0 for angle in beat.get("turns") or []]
        return params


_FACE_FAMILIES = ("prism", "pyramid", "cylinder", "cone", "sphere")
_FACE_BASE = {
    3: {"en": "Triangular", "zh": "三角", "zh_hk": "三角"},
    4: {"en": "Quadrilateral", "zh": "四角", "zh_hk": "四角"},
    5: {"en": "Pentagonal", "zh": "五角", "zh_hk": "五角"},
    6: {"en": "Hexagonal", "zh": "六角", "zh_hk": "六角"},
}
_FACE_NOUN = {
    "prism": {"en": "prism", "zh": "柱体", "zh_hk": "柱體"},
    "pyramid": {"en": "pyramid", "zh": "锥体", "zh_hk": "錐體"},
}
_FACE_ROUND = {
    "cylinder": {"en": "Cylinder", "zh": "圆柱体", "zh_hk": "圓柱體"},
    "cone": {"en": "Cone", "zh": "圆锥体", "zh_hk": "圓錐體"},
    "sphere": {"en": "Sphere", "zh": "球体", "zh_hk": "球體"},
}
_FACE_VIEW = {"en": "View", "zh": "图", "zh_hk": "圖"}
_FACE_TAGS = {"B": "B", "Bp": "B′", "L": "L", "C": "C"}


def _face_flag(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return False


def _face_part(value) -> str:
    text = str(value or "").strip()
    if text in {"B'", "B′", "B’", "Bp"}:
        return "Bp"
    if text in {"B", "L", "C"}:
        return text
    return ""


def _face_name(family: str, n: int, lang: str) -> str:
    code = label_lang(lang)
    if family in _FACE_ROUND:
        return _named(_FACE_ROUND, family, code)
    base = _named(_FACE_BASE, n, code)
    noun = _named(_FACE_NOUN, family, code)
    if code == "en":
        return f"{base} {noun}"
    return f"{base}{noun}"


def _face_show(family: str, part: str) -> list[str]:
    keys = []
    if family != "sphere":
        keys.append("B")
    if family in {"prism", "cylinder"}:
        keys.append("Bp")
    if part == "L":
        keys.append("L")
    if family in {"cylinder", "cone", "sphere"}:
        keys.append("C")
    return keys


def _face_cards(beat: dict) -> list[dict]:
    items = beat.get("items")
    if isinstance(items, list) and items:
        return [item for item in items if isinstance(item, dict)]
    return [beat]


def _face_card_problems(card: dict, where: str) -> list[str]:
    family = str(card.get("family") or "").strip()
    if family not in _FACE_FAMILIES:
        return [f"solid_faces {where} family must be prism, pyramid, cylinder, cone, or sphere."]
    count = card.get("n")
    number = _as_int(count)
    if family in {"prism", "pyramid"}:
        if number is None or not 3 <= number <= 6:
            return [f"solid_faces {where} n must be from 3 to 6."]
    elif count is not None:
        return [f"solid_faces {where} does not take n."]
    if card.get("turn") is not None and _as_int(card.get("turn")) is None:
        return [f"solid_faces {where} turn must be a whole number of degrees."]
    turn = _as_int(card.get("turn")) or 0
    if not -180 <= turn <= 180:
        return [f"solid_faces {where} turn must be from -180 to 180."]
    raw = str(card.get("part") or "").strip()
    if raw and not _face_part(raw):
        return [f"solid_faces {where} part must be B, Bp, L, or C."]
    part = _face_part(raw)
    if part == "L" and family not in {"prism", "pyramid"}:
        return [f"solid_faces {where} marks L on a prism or a pyramid."]
    if part == "Bp" and family not in {"prism", "cylinder"}:
        return [f"solid_faces {where} marks B′ on a prism or a cylinder."]
    if part == "B" and family == "sphere":
        return ["solid_faces sphere has no flat base B."]
    if part == "C" and family not in {"cylinder", "cone", "sphere"}:
        return [f"solid_faces {where} marks C on a cylinder, a cone, or a sphere."]
    return []


def _face_card_spec(card: dict, lang: str) -> dict:
    family = str(card.get("family") or "").strip()
    number = _as_int(card.get("n")) or 0
    part = _face_part(card.get("part"))
    return {
        "family": family,
        "n": number,
        "turn": _as_int(card.get("turn")) or 0,
        "outline": _face_flag(card.get("outline")),
        "part": part,
        "view": _face_flag(card.get("view")),
        "named": _face_flag(card.get("named")),
        "name": _face_name(family, number, lang) if _face_flag(card.get("named")) else "",
        "show": _face_show(family, part),
        "tags": dict(_FACE_TAGS),
        "view_word": _named({"view": _FACE_VIEW}, "view", lang),
    }


class SolidFaces(SceneKind):
    """Right solids, their faces, and a paper trace of a marked base.

    One solid uses ``family``. A prism or a pyramid also takes ``n`` (3–6).
    ``turn`` lays that same solid on its side. B stays on the same base.
    ``outline`` draws the base trace on a separate sheet. ``part`` is
    ``B``, ``Bp``, ``L``, or ``C``. ``items`` is two solids, each with the
    same fields. ``view`` adds the word for a drawing. ``named`` writes the
    base name. Three spoken lines. Omitting the scene leaves every other
    scene on its own drawing path.
    """

    name = "solid_faces"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        items = beat.get("items")
        if items is not None:
            if beat.get("family") or beat.get("n") is not None or beat.get("part") or beat.get("outline") or beat.get("view") or beat.get("named") or beat.get("turn") is not None:
                return ["solid_faces items replace family, n, turn, outline, part, view, and named."]
            if not isinstance(items, list) or len(items) != 2 or any(not isinstance(item, dict) for item in items):
                return ["solid_faces items must be two solids."]
            found = []
            for index, item in enumerate(items, start=1):
                found.extend(_face_card_problems(item, f"item {index}"))
                if _face_flag(item.get("view")):
                    found.append("solid_faces view is for one solid, not a pair.")
            return found
        if _face_flag(beat.get("view")) and _face_flag(beat.get("named")):
            # Both can sit under one solid: the trace is the view, the name is the solid.
            pass
        return _face_card_problems(beat, "solid")

    def labels(self, beat: dict, lang: str) -> dict:
        cards = [_face_card_spec(card, lang) for card in _face_cards(beat)]
        return {
            "title": _shape_heading(beat, lang, {
                "en": "Faces and bases",
                "zh": "面和底",
                "zh_hk": "面同底",
            }),
            "cards": cards,
        }

    def parameters(self, beat: dict) -> dict:
        cards = []
        for card in _face_cards(beat):
            family = str(card.get("family") or "").strip()
            item = {
                "family": family,
                "turn": _as_int(card.get("turn")) or 0,
                "outline": _face_flag(card.get("outline")),
                "part": _face_part(card.get("part")),
                "view": _face_flag(card.get("view")),
                "named": _face_flag(card.get("named")),
            }
            if family in {"prism", "pyramid"}:
                item["n"] = _as_int(card.get("n")) or 0
            cards.append(item)
        return {"cards": cards}


_OBJECT_KINDS = ("ball", "book", "cup")
_PLACE_LAYOUTS = ("row", "column", "depth")
_OBJECT_NAMES = {
    "ball": {"en": "Ball", "zh": "球", "zh_hk": "波"},
    "book": {"en": "Book", "zh": "书", "zh_hk": "書"},
    "cup": {"en": "Cup", "zh": "杯", "zh_hk": "杯"},
}


class ObjectPlace(SceneKind):
    """Where two or three objects are, from the child's own view.

    ``layout`` is ``row`` (left to right), ``column`` (over, then under),
    or ``depth`` (the first object is nearer, with an arrow for the child).
    ``items`` are ``ball``, ``book``, or ``cup``. A row may hold three,
    so the middle one is between the other two. ``focus`` is the item
    that receives a ring on the second line.
    """

    name = "object_place"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        layout = str(beat.get("layout") or "").strip()
        if layout not in _PLACE_LAYOUTS:
            return ["object_place layout must be row, column, or depth."]
        items = beat.get("items")
        if not isinstance(items, list) or any(str(item) not in _OBJECT_KINDS for item in items):
            return ["object_place items must be ball, book, or cup."]
        if layout == "row":
            if not 2 <= len(items) <= 3:
                return ["object_place row needs two or three items."]
        elif len(items) != 2:
            return ["object_place column and depth need two items."]
        focus = _as_int(beat.get("focus"))
        if focus is None:
            focus = 0
        if not 0 <= focus < len(items):
            return ["object_place focus must point at one item."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        items = [str(item) for item in beat.get("items") or []]
        focus = _as_int(beat.get("focus"))
        if focus is None:
            focus = 0
        return {
            "title": _shape_heading(beat, lang, {
                "en": "Where is it?",
                "zh": "它在哪里？",
                "zh_hk": "佢喺邊呀？",
            }),
            "layout": str(beat.get("layout") or "").strip(),
            "items": items,
            "names": [_named(_OBJECT_NAMES, item, lang) for item in items],
            "focus": focus,
        }

    def parameters(self, beat: dict) -> dict:
        focus = _as_int(beat.get("focus"))
        if focus is None:
            focus = 0
        return {
            "layout": str(beat.get("layout") or "").strip(),
            "items": [str(item) for item in (beat.get("items") or [])],
            "focus": focus,
        }


_LENGTH_ACTIONS = {"look", "align", "match", "width", "ends"}
_DISTANCE_ACTIONS = {"straight", "nearer", "route"}
_WEEKDAY_NAMES = {
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    "zh": ["一", "二", "三", "四", "五", "六", "日"],
    "zh_hk": ["一", "二", "三", "四", "五", "六", "日"],
}


def _unit_word(lang: str) -> str:
    return "cm" if label_lang(lang) == "en" else "厘米"


def _copy_ints(beat: dict, params: dict, keys: tuple[str, ...]) -> None:
    for key in keys:
        value = _as_int(beat.get(key))
        if value is not None:
            params[key] = value


def _metre_problems(beat: dict, action: str) -> list[str]:
    """Opt-in metre pictures. Other measure modes never reach this."""
    if action not in {"strips", "joins", "scale", "parts", "records", "tools", "choices", "readings", "copies", "targets"}:
        return ["measure_line metre action must be strips, joins, scale, parts, records, tools, choices, readings, copies, or targets."]
    if beat.get("route") and action != "scale":
        return ["measure_line route is only for a metre scale."]
    if action == "strips" and _span(beat.get("n"), 1, 10) is None:
        return ["measure_line strips n must be an integer from 1 to 10."]
    if action == "scale":
        if _span(beat.get("m"), 1, 8) is None:
            return ["measure_line metre scale m must be an integer from 1 to 8."]
        context = str(beat.get("context") or "object").strip()
        if context not in {"object", "distance"}:
            return ["measure_line metre scale context must be object or distance."]
    if action == "parts":
        if _span(beat.get("m"), 1, 9) is None or _span(beat.get("cm"), 0, 99) is None:
            return ["measure_line parts need m from 1 to 9 and cm from 0 to 99."]
    if action == "records":
        bounds = (("am", 0, 9), ("ac", 0, 99), ("bm", 0, 9), ("bc", 0, 99))
        if any(_span(beat.get(key), low, high) is None for key, low, high in bounds):
            return ["measure_line records need am and bm from 0 to 9, and ac and bc from 0 to 99."]
    if action == "readings":
        left, right = _span(beat.get("a"), 1, 200), _span(beat.get("b"), 1, 200)
        if left is None or right is None or left == right:
            return ["measure_line readings need two different centimetre values from 1 to 200."]
    if action == "copies":
        unit, repeats = _span(beat.get("cm"), 10, 100), _span(beat.get("n"), 2, 6)
        if unit is None or repeats is None or unit * repeats > 600:
            return ["measure_line copies need cm from 10 to 100, repeated 2 to 6 times, totalling at most 600."]
    return []


class MeasureLine(SceneKind):
    """Lengths, straight distances, equal units, and a centimetre scale.

    Counters and shapes do not show a longer strip, a gap, or a scale.
    ``mode`` is ``length``, ``distance``, ``units``, ``scale``, ``reference``,
    ``tools``, or the opt-in ``metre``. Three spoken lines. ``metre`` is
    omitted from the cache key unless a lesson sets it. Further metre actions
    ``choices``, ``readings``, ``copies``, and ``targets`` are opt-in body
    references. Omitting them leaves the other metre pictures unchanged.
    """

    name = "measure_line"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        action = str(beat.get("action") or "").strip()
        if mode == "length":
            if action not in _LENGTH_ACTIONS:
                return ["measure_line length action must be look, align, match, width, or ends."]
            left, right = _span(beat.get("a"), 1, 10), _span(beat.get("b"), 1, 10)
            if left is None or right is None:
                return ["measure_line length a and b must be integers from 1 to 10."]
            if action == "match" and left != right:
                return ["measure_line match needs two equal lengths."]
            if action != "match" and left == right:
                return ["measure_line needs two different lengths, except match."]
            return []
        if mode == "distance":
            if action not in _DISTANCE_ACTIONS:
                return ["measure_line distance action must be straight, nearer, or route."]
            left, right = _span(beat.get("a"), 1, 10), _span(beat.get("b"), 1, 10)
            if left is None or right is None or left == right:
                return ["measure_line distance a and b must be different integers from 1 to 10."]
            return []
        if mode == "units":
            if action not in {"cover", "more", "size"}:
                return ["measure_line units action must be cover, more, or size."]
            if action == "cover":
                if _span(beat.get("count"), 1, 8) is None:
                    return ["measure_line cover count must be an integer from 1 to 8."]
                size = str(beat.get("size") or "small").strip()
                if size not in {"small", "large"}:
                    return ["measure_line cover size must be small or large."]
            if action == "more":
                low, high = _span(beat.get("low"), 1, 8), _span(beat.get("high"), 1, 8)
                if low is None or high is None or low == high:
                    return ["measure_line more needs two different counts from 1 to 8."]
            return []
        if mode == "scale":
            if action not in {"one", "place", "spaces"}:
                return ["measure_line scale action must be one, place, or spaces."]
            if action == "place" and _span(beat.get("cm"), 1, 10) is None:
                return ["measure_line place cm must be an integer from 1 to 10."]
            if action == "spaces" and _span(beat.get("cm"), 2, 6) is None:
                return ["measure_line spaces cm must be an integer from 2 to 6."]
            return []
        if mode == "reference":
            if action not in {"span", "copies", "record"}:
                return ["measure_line reference action must be span, copies, or record."]
            if action == "span" and _span(beat.get("cm"), 1, 20) is None:
                return ["measure_line span cm must be an integer from 1 to 20."]
            if action in {"copies", "record"}:
                unit, repeats = _span(beat.get("unit"), 1, 5), _span(beat.get("repeats"), 2, 5)
                if unit is None or repeats is None or unit * repeats > 12:
                    return ["measure_line copies need a unit of 1 to 5, repeated 2 to 5 times, totalling at most 12."]
            return []
        if mode == "tools":
            return []
        if mode == "metre":
            return _metre_problems(beat, action)
        return ["measure_line mode must be length, distance, units, scale, reference, tools, or metre."]

    def labels(self, beat: dict, lang: str) -> dict:
        out = {
            "title": _shape_heading(beat, lang, {
                "en": "How long?",
                "zh": "有多长？",
                "zh_hk": "有幾長呀？",
            }),
            "mode": str(beat.get("mode") or "").strip(),
            "action": str(beat.get("action") or "").strip(),
            "lang": label_lang(lang),
            "unit_word": _unit_word(lang),
            "units": bool(beat.get("units")),
        }
        _copy_ints(beat, out, ("a", "b", "count", "low", "high", "cm", "unit", "repeats"))
        size = str(beat.get("size") or "").strip()
        if size:
            out["size"] = size
        if out["mode"] == "metre":
            _copy_ints(beat, out, ("n", "m", "am", "ac", "bm", "bc"))
            context = str(beat.get("context") or "").strip()
            if out["action"] == "scale":
                out["context"] = context or "object"
            elif context:
                out["context"] = context
            if beat.get("route"):
                out["route"] = True
            if out["action"] == "readings":
                out["example"] = True
            if out["action"] == "copies" and beat.get("about"):
                out["about"] = True
        return out

    def parameters(self, beat: dict) -> dict:
        params = {
            "mode": str(beat.get("mode") or "").strip(),
            "action": str(beat.get("action") or "").strip(),
        }
        _copy_ints(beat, params, ("a", "b", "count", "low", "high", "cm", "unit", "repeats"))
        size = str(beat.get("size") or "").strip()
        if size:
            params["size"] = size
        if beat.get("units"):
            params["units"] = True
        if params["mode"] == "metre":
            _copy_ints(beat, params, ("n", "m", "am", "ac", "bm", "bc"))
            context = str(beat.get("context") or "").strip()
            if params["action"] == "scale":
                params["context"] = context or "object"
            elif context:
                params["context"] = context
            if beat.get("route"):
                params["route"] = True
            if params["action"] == "readings":
                params["example"] = True
            if params["action"] == "copies" and beat.get("about"):
                params["about"] = True
        return params


class CoinRow(SceneKind):
    """Labelled Hong Kong coin tokens, a price, or an exchange.

    The tokens are circles with a value printed on them. They are not
    drawings of real coins. Three spoken lines.
    """

    name = "coin_row"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        part = str(beat.get("part") or "").strip()
        if part not in {"show", "pair", "price", "total", "swap", "cent"}:
            return ["coin_row part must be show, pair, price, total, swap, or cent."]
        if part == "price":
            prices = beat.get("prices")
            if not isinstance(prices, list) or not 1 <= len(prices) <= 2:
                return ["coin_row price needs one or two prices."]
            if any(_span(item, 1, 10000) is None for item in prices):
                return ["coin_row prices must be whole cents from 1 to 10000."]
            return []
        coins = _coin_values(beat.get("coins"))
        if part == "show":
            if coins is None or not 1 <= len(coins) <= 8:
                return ["coin_row show needs one to eight Hong Kong coin values."]
        elif part == "pair":
            if coins is None or len(coins) != 2:
                return ["coin_row pair needs two Hong Kong coin values."]
        elif part == "total":
            if coins is None or not 1 <= len(coins) <= 6:
                return ["coin_row total needs one to six Hong Kong coin values."]
        elif part == "cent":
            if coins is None or len(coins) != 1:
                return ["coin_row cent needs one Hong Kong coin value."]
        elif part == "swap":
            into = _coin_values(beat.get("into"))
            if coins is None or into is None or len(coins) > 4 or len(into) > 6:
                return ["coin_row swap needs a short row of coins and the coins they make."]
        if part in {"show", "pair"}:
            focus = _as_int(beat.get("focus"))
            if focus is None:
                focus = 0
            count = len(beat.get("coins") or [])
            if not 0 <= focus < count:
                return ["coin_row focus must point at one coin."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        part = str(beat.get("part") or "").strip()
        focus = _as_int(beat.get("focus"))
        if focus is None:
            focus = 0
        out = {
            "title": _shape_heading(beat, lang, {
                "en": "How much?",
                "zh": "是多少？",
                "zh_hk": "係幾多呀？",
            }),
            "part": part,
            "lang": label_lang(lang),
            "focus": focus,
            "coins": [int(item) for item in (beat.get("coins") or [])],
        }
        if part == "price":
            out["prices"] = [int(item) for item in beat.get("prices") or []]
        if part == "swap":
            out["into"] = [int(item) for item in beat.get("into") or []]
        return out

    def parameters(self, beat: dict) -> dict:
        part = str(beat.get("part") or "").strip()
        params = {"part": part}
        if beat.get("coins") is not None:
            params["coins"] = [int(item) for item in beat.get("coins") or []]
        if part == "price":
            params["prices"] = [int(item) for item in beat.get("prices") or []]
        if part == "swap":
            params["into"] = [int(item) for item in beat.get("into") or []]
        if part in {"show", "pair"}:
            focus = _as_int(beat.get("focus"))
            params["focus"] = 0 if focus is None else focus
        return params


class DayTime(SceneKind):
    """A clock, hour hops, a week, the twelve months, or one calendar month.

    The number track does not draw hands, and it does not continue from 12
    back to 1. Three spoken lines. ``ticks: true`` on a clock allows minute
    0 to 59 and draws sixty ticks. Omitting it keeps minute 0 or 30.

    ``digital``, ``order``, ``records``, and ``forward`` are opt-in. They are
    not drawn for a clock, a hop, a week, the months, or a calendar.

    ``halves``, ``period``, ``boundary``, and ``length`` are further opt-in.
    They stay out of the cache key until a lesson sets them. The minute-hand
    angle is the same formula as every earlier clock.
    """

    name = "day_time"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        # Opt-in every-minute face. Hops stay on minute 0 or 30.
        if beat.get("ticks") and mode != "clock":
            return ["day_time ticks is only for a clock."]
        if beat.get("blanks") and mode != "length":
            return ["day_time blanks is only for a length grid."]
        if _event_opted(beat) and mode != "length":
            return ["day_time event marks are only for a length grid."]
        if beat.get("fives") and not beat.get("ticks"):
            return ["day_time fives is only for a ticks clock."]
        if mode == "digital":
            return _digital_time_problems(beat)
        if mode == "order":
            return _order_time_problems(beat)
        if mode == "records":
            return _records_time_problems(beat)
        if mode == "forward":
            return _forward_time_problems(beat)
        if mode == "halves":
            return _halves_time_problems(beat)
        if mode == "period":
            return _period_time_problems(beat)
        if mode == "boundary":
            return _boundary_time_problems(beat)
        if mode == "length":
            return _length_time_problems(beat)
        if beat.get("period") or beat.get("face"):
            return ["day_time period labels are only for mode period."]
        if beat.get("months") not in (None, ""):
            return ["day_time months list is only for a length calendar."]
        if mode == "clock":
            minute = _as_int(beat.get("minute"))
            if beat.get("ticks"):
                if _span(beat.get("hour"), 1, 12) is None or minute is None or not 0 <= minute <= 59:
                    return ["day_time ticks clock needs an hour from 1 to 12 and a minute from 0 to 59."]
            elif _span(beat.get("hour"), 1, 12) is None or minute not in {0, 30}:
                return ["day_time clock needs an hour from 1 to 12 and minute 0 or 30."]
            hand = str(beat.get("hand") or "hour").strip()
            if hand not in {"hour", "minute"}:
                return ["day_time hand must be hour or minute."]
            return []
        if mode == "hops":
            minute = _as_int(beat.get("minute")) or 0
            if _span(beat.get("start"), 1, 12) is None or _span(beat.get("steps"), 1, 4) is None:
                return ["day_time hops need a start from 1 to 12 and 1 to 4 steps."]
            if minute not in {0, 30}:
                return ["day_time hops minute must be 0 or 30."]
            return []
        if mode in {"week", "months"}:
            return []
        if mode == "calendar":
            import calendar as calendar_mod

            year, month, day = _span(beat.get("year"), 2000, 2100), _span(beat.get("month"), 1, 12), _as_int(beat.get("day"))
            if year is None or month is None or day is None:
                return ["day_time calendar needs a year, a month, and a day."]
            last = calendar_mod.monthrange(year, month)[1]
            if not 1 <= day <= last:
                return [f"day_time calendar day must be a real day of that month (1 to {last})."]
            return []
        return ["day_time mode must be clock, hops, week, months, calendar, halves, period, boundary, or length."]

    def labels(self, beat: dict, lang: str) -> dict:
        import calendar as calendar_mod

        code = label_lang(lang)
        mode = str(beat.get("mode") or "").strip()
        out = {
            "title": _shape_heading(beat, lang, {
                "en": "What time?",
                "zh": "几点了？",
                "zh_hk": "幾點呀？",
            }),
            "mode": mode,
            "lang": code,
            "days": list(_WEEKDAY_NAMES[code]),
        }
        _copy_ints(beat, out, ("hour", "minute", "start", "steps", "year", "month", "day"))
        hand = str(beat.get("hand") or "").strip()
        if hand:
            out["hand"] = hand
        if mode == "clock" and beat.get("ticks"):
            out["ticks"] = True
        if mode == "clock" and beat.get("fives"):
            out["fives"] = True
        if mode == "calendar":
            year = int(out.get("year") or 0)
            month = int(out.get("month") or 0)
            if code == "en":
                out["month_name"] = f"{calendar_mod.month_name[month]} {year}"
            else:
                out["month_name"] = f"{year}年{month}月"
        if mode in {"digital", "order", "records", "forward"}:
            out.update(minute_face_words(code))
            if mode == "digital" and beat.get("pad"):
                out["pad"] = True
            if mode == "order":
                out["part"] = str(beat.get("part") or "").strip()
                _copy_ints(beat, out, ("a_hour", "a_minute", "b_hour", "b_minute", "mid_hour", "mid_minute"))
            if mode == "records":
                _copy_ints(beat, out, ("a", "b"))
            if mode == "forward":
                out["ask"] = str(beat.get("ask") or "").strip()
                _copy_ints(beat, out, ("duration",))
        if mode in {"halves", "period", "boundary", "length"}:
            out.update(day_part_words(code))
            if mode == "period":
                out["period"] = str(beat.get("period") or "").strip()
                out["face"] = str(beat.get("face") or "").strip()
            if mode == "boundary":
                out["part"] = str(beat.get("part") or "").strip()
            if mode == "length":
                out["part"] = str(beat.get("part") or "").strip()
                if out["part"] == "grid":
                    out["months"] = [[year, month] for year, month in (_length_months(beat) or [])]
                    if beat.get("blanks"):
                        out["blanks"] = True
                    plan, _message = _event_mark_plan(beat)
                    if plan:
                        # ``day_one`` in the plan is a flag. The on-screen words stay a string.
                        show_day_one = plan.get("day_one") is True
                        out.update(plan)
                        out["day_one"] = day_part_words(code)["day_one"]
                        if show_day_one:
                            out["show_day_one"] = True
                else:
                    _copy_ints(beat, out, ("year",))
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        if mode in {"digital", "order", "records", "forward", "halves", "period", "boundary", "length"}:
            return _opt_in_time_parameters(beat, mode)
        params = {"mode": mode}
        _copy_ints(beat, params, ("hour", "minute", "start", "steps", "year", "month", "day"))
        hand = str(beat.get("hand") or "").strip()
        if hand:
            params["hand"] = hand
        if mode == "hops" and "minute" not in params:
            params["minute"] = 0
        if mode == "clock" and "hand" not in params:
            params["hand"] = "hour"
        if mode == "clock" and beat.get("ticks"):
            params["ticks"] = True
        if mode == "clock" and beat.get("fives"):
            params["fives"] = True
        return params


def _angle_int(beat: dict, key: str, default: int | None = None) -> int | None:
    if key not in beat or beat.get(key) in (None, ""):
        return default
    return _as_int(beat.get(key))


def _angle_opening(value, name: str) -> tuple[int | None, str]:
    number = _as_int(value)
    if number is None or not 15 <= number <= 170:
        return None, f"shape_angle {name} must be a whole number from 15 to 170."
    return number, ""


class ShapeAngle(SceneKind):
    """One opening, a hinge, two openings, or acute / right / obtuse.

    The opening is a drawing size. It is not spoken as degrees. ``shape_line``
    does not read these fields.
    """

    name = "shape_angle"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode not in {"one", "hinge", "pair", "kinds"}:
            return ["shape_angle mode must be one, hinge, pair, or kinds."]
        turn = _angle_int(beat, "turn", 0)
        if turn is None or not -180 <= turn <= 180:
            return ["shape_angle turn must be a whole number from -180 to 180."]
        if mode == "kinds":
            openings = beat.get("openings")
            if not isinstance(openings, list) or len(openings) != 3:
                return ["shape_angle kinds needs three openings."]
            found = []
            for index, opening in enumerate(openings, start=1):
                _number, message = _angle_opening(opening, f"opening {index}")
                if message:
                    found.append(message)
            lengths = beat.get("lengths")
            if lengths is not None:
                if not isinstance(lengths, list) or len(lengths) != 3:
                    return found + ["shape_angle kinds lengths must be three side lengths."]
                for index, length in enumerate(lengths, start=1):
                    number = _as_int(length)
                    if number is None or not 40 <= number <= 160:
                        found.append(f"shape_angle side length {index} must be from 40 to 160.")
            if beat.get("overlay"):
                found.append("shape_angle overlay is for a pair.")
            return found
        opening, message = _angle_opening(beat.get("a"), "a")
        if message:
            return [message]
        length = _angle_int(beat, "len", 95)
        if length is None or not 40 <= length <= 160:
            return ["shape_angle len must be a whole number from 40 to 160."]
        if mode == "pair":
            _other, message = _angle_opening(beat.get("b"), "b")
            if message:
                return [message]
            lengths = beat.get("lengths")
            if lengths is not None:
                if not isinstance(lengths, list) or len(lengths) != 2:
                    return ["shape_angle pair lengths must be two side lengths."]
                for index, item in enumerate(lengths, start=1):
                    number = _as_int(item)
                    if number is None or not 40 <= number <= 160:
                        return [f"shape_angle side length {index} must be from 40 to 160."]
            return []
        if beat.get("overlay"):
            return ["shape_angle overlay is for a pair."]
        if beat.get("b") is not None:
            return ["shape_angle b is for a pair."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        mode = str(beat.get("mode") or "").strip()
        titles = {
            "hinge": {"en": "The opening", "zh": "张口", "zh_hk": "張口"},
            "one": {"en": "The opening", "zh": "张口", "zh_hk": "張口"},
            "pair": {"en": "Compare the openings", "zh": "比较张口", "zh_hk": "比較張口"},
            "kinds": {"en": "Three kinds", "zh": "三种角", "zh_hk": "三種角"},
        }
        words = {
            "a": "A",
            "b": "B",
            "acute": {"en": "Acute", "zh": "锐角", "zh_hk": "銳角"}[label_lang(lang)],
            "right": {"en": "Right", "zh": "直角", "zh_hk": "直角"}[label_lang(lang)],
            "obtuse": {"en": "Obtuse", "zh": "钝角", "zh_hk": "鈍角"}[label_lang(lang)],
        }
        out = {
            "title": _shape_heading(beat, lang, titles.get(mode) or titles["one"]),
            "mode": mode,
            "a": _angle_int(beat, "a", 60) or 60,
            "turn": _angle_int(beat, "turn", 0) or 0,
            "length": _angle_int(beat, "len", 95) or 95,
            "reference": bool(beat.get("reference")),
            "overlay": bool(beat.get("overlay")),
            "words": words,
        }
        if mode == "pair":
            out["b"] = _angle_int(beat, "b", out["a"]) or out["a"]
            lengths = beat.get("lengths")
            if isinstance(lengths, list) and len(lengths) == 2:
                out["lengths"] = [int(_as_int(item) or out["length"]) for item in lengths]
            else:
                out["lengths"] = [out["length"], out["length"]]
        if mode == "kinds":
            openings = [int(_as_int(item) or 0) for item in (beat.get("openings") or [])]
            out["openings"] = openings
            lengths = beat.get("lengths")
            if isinstance(lengths, list) and len(lengths) == 3:
                out["lengths"] = [int(_as_int(item) or 95) for item in lengths]
            else:
                out["lengths"] = [80, 120, 70]
            def _kind_word(opening: int) -> str:
                if abs(opening - 90) < 1:
                    return words["right"]
                if opening < 90:
                    return words["acute"]
                return words["obtuse"]

            out["kind_names"] = [_kind_word(opening) for opening in openings]
        return out

    def parameters(self, beat: dict) -> dict:
        face = self.labels(beat, "en")
        kept = {
            "mode": face["mode"],
            "a": face["a"],
            "turn": face["turn"],
            "length": face["length"],
            "reference": face["reference"],
            "overlay": face["overlay"],
        }
        if face["mode"] == "pair":
            kept["b"] = face["b"]
            kept["lengths"] = list(face["lengths"])
        if face["mode"] == "kinds":
            kept["openings"] = list(face["openings"])
            kept["lengths"] = list(face["lengths"])
        return kept


_ROSE_NAMES = {
    "en": ["North", "East", "South", "West"],
    "zh": ["北", "东", "南", "西"],
    "zh_hk": ["北", "東", "南", "西"],
}
_ROSE_LETTERS = ["N", "E", "S", "W"]


def _quarter(beat: dict, key: str = "turn", default: int = 0) -> int | None:
    if key not in beat or beat.get(key) in (None, ""):
        number = default
    else:
        number = _as_int(beat.get(key))
    if number is None or number not in {0, 1, 2, 3}:
        return None
    return number


class ShapePerp(SceneKind):
    """Perpendicular lines, or a set square through a point on or off the line.

    ``turn`` is a drawing rotation, the same kind of number ``shape_angle``
    uses. It is not spoken and it is not written on the picture. ``shape_angle``
    and ``shape_line`` do not read these fields.
    """

    name = "shape_perp"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode not in {"cross", "on", "off"}:
            return ["shape_perp mode must be cross, on, or off."]
        if mode != "cross":
            if beat.get("turn") not in (None, "", 0):
                return ["shape_perp turn is only for a cross."]
            if beat.get("reference"):
                return ["shape_perp reference is only for a cross."]
            return []
        turn = _angle_int(beat, "turn", 0)
        if turn is None or not -180 <= turn <= 180:
            return ["shape_perp turn must be a whole number from -180 to 180."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        mode = str(beat.get("mode") or "").strip()
        titles = {
            "cross": {"en": "Perpendicular lines", "zh": "互相垂直", "zh_hk": "互相垂直"},
            "on": {"en": "Point on the line", "zh": "点在线上", "zh_hk": "點喺線上"},
            "off": {"en": "Point off the line", "zh": "点在线外", "zh_hk": "點喺線外"},
        }
        return {
            "title": _shape_heading(beat, lang, titles.get(mode) or titles["cross"]),
            "mode": mode,
            "turn": _angle_int(beat, "turn", 0) or 0,
            "reference": bool(beat.get("reference")),
        }

    def parameters(self, beat: dict) -> dict:
        face = self.labels(beat, "en")
        kept = {"mode": face["mode"], "reference": face["reference"]}
        if face["mode"] == "cross":
            kept["turn"] = face["turn"]
        return kept


class ShapeDistance(SceneKind):
    """The perpendicular connection from a point to a line, and two longer ones.

    ``foot`` picks which endpoint the perpendicular meets. ``turn`` rotates the
    whole drawing. ``part`` is ``compare``, ``shortest``, or ``spin``. Leaving
    the scene off leaves ``shape_angle`` unchanged.
    """

    name = "shape_distance"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        foot = _as_int(beat.get("foot"))
        if foot not in {0, 1, 2}:
            return ["shape_distance foot must be 0, 1, or 2."]
        turn = _angle_int(beat, "turn", 0)
        if turn is None or not -180 <= turn <= 180:
            return ["shape_distance turn must be a whole number from -180 to 180."]
        part = str(beat.get("part") or "compare").strip()
        if part not in {"compare", "shortest", "spin"}:
            return ["shape_distance part must be compare, shortest, or spin."]
        if part == "spin" and turn == 0:
            return ["shape_distance spin needs a turn."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        part = str(beat.get("part") or "compare").strip()
        titles = {
            "compare": {"en": "Compare the lines", "zh": "比较连线", "zh_hk": "比較連線"},
            "shortest": {"en": "The shortest line", "zh": "最短的连线", "zh_hk": "最短嘅連線"},
            "spin": {"en": "Turn and check", "zh": "转一转再检查", "zh_hk": "轉一轉再檢查"},
        }
        return {
            "title": _shape_heading(beat, lang, titles.get(part) or titles["compare"]),
            "part": part,
            "foot": _as_int(beat.get("foot")) or 0,
            "turn": _angle_int(beat, "turn", 0) or 0,
            "reference": bool(beat.get("reference")),
        }

    def parameters(self, beat: dict) -> dict:
        face = self.labels(beat, "en")
        return {
            "part": face["part"],
            "foot": face["foot"],
            "turn": face["turn"],
            "reference": face["reference"],
        }


def _opt_flag(beat: dict, key: str) -> bool:
    """True only for a real yes. A missing field stays off."""
    return (beat or {}).get(key) is True


class ShapeCompass(SceneKind):
    """A compass rose, a map with an N arrow, or a short route.

    ``turn`` is a quarter-turn of the model: 0 keeps north at the top of the
    page, 1 points the north arrow to the right. It is not a degree measure.
    ``direction`` on a map is 0 north, 1 east, 2 south, 3 west, counted
    clockwise from the N arrow.

    Opt-in, and ignored by every other scene: ``part: start`` rings the
    object you start from, ``reverse`` rings P instead of O, ``part: face``
    adds a facing arrow, and ``mode: route`` draws O, A, and B. Leaving
    those fields off keeps the earlier rose and map.
    """

    name = "shape_compass"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode not in {"rose", "map", "route"}:
            return ["shape_compass mode must be rose, map, or route."]
        if "reverse" in beat and beat.get("reverse") not in (True, False):
            return ["shape_compass reverse must be true or false."]
        if mode == "route":
            part = str(beat.get("part") or "").strip()
            if part not in {"out", "back"}:
                return ["shape_compass route part must be out or back."]
            if beat.get("direction") not in (None, ""):
                return ["shape_compass direction is only for a map."]
            if beat.get("facing") not in (None, ""):
                return ["shape_compass facing is only for a rose face."]
            if "reverse" in beat:
                return ["shape_compass reverse is only for a map start."]
            if "turn" in beat and beat.get("turn") not in (None, "", 0):
                return ["shape_compass route keeps north at the top of the page."]
            return []
        if _quarter(beat) is None:
            return ["shape_compass turn must be a whole number from 0 to 3."]
        if mode == "rose":
            part = str(beat.get("part") or "names").strip()
            if part not in {"names", "order", "turn", "face"}:
                return ["shape_compass rose part must be names, order, turn, or face."]
            if part == "turn" and (_quarter(beat) or 0) == 0:
                return ["shape_compass rose turn needs a quarter-turn."]
            if beat.get("direction") not in (None, ""):
                return ["shape_compass direction is only for a map."]
            if "facing" in beat and part != "face":
                return ["shape_compass facing is only for a rose face."]
            if part == "face" and _quarter(beat, "facing", 0) is None:
                return ["shape_compass facing must be a whole number from 0 to 3."]
            if "reverse" in beat:
                return ["shape_compass reverse is only for a map start."]
            return []
        part = str(beat.get("part") or "look").strip()
        if part not in {"look", "turn", "model", "start"}:
            return ["shape_compass map part must be look, turn, model, or start."]
        if _quarter(beat, "direction", 0) is None:
            return ["shape_compass direction must be a whole number from 0 to 3."]
        if part == "turn" and (_quarter(beat) or 0) == 0:
            return ["shape_compass map turn needs a quarter-turn."]
        if "reverse" in beat and part != "start":
            return ["shape_compass reverse is only for a map start."]
        if beat.get("facing") not in (None, ""):
            return ["shape_compass facing is only for a rose face."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        mode = str(beat.get("mode") or "").strip()
        code = label_lang(lang)
        if mode == "rose":
            part = str(beat.get("part") or "names").strip()
            titles = {
                "names": {"en": "Four directions", "zh": "四个方位", "zh_hk": "四個方位"},
                "order": {"en": "Around the rose", "zh": "沿方位转", "zh_hk": "沿方位轉"},
                "turn": {"en": "Turn the paper", "zh": "转动纸张", "zh_hk": "轉用紙張"},
                "face": {"en": "Quarter-turn right", "zh": "向右转一转", "zh_hk": "向右轉一轉"},
            }
        elif mode == "route":
            part = str(beat.get("part") or "out").strip()
            titles = {
                "out": {"en": "North, then east", "zh": "先北，再东", "zh_hk": "先北，再東"},
                "back": {"en": "The way back", "zh": "沿原路回来", "zh_hk": "沿原路返嚟"},
            }
        else:
            part = str(beat.get("part") or "look").strip()
            titles = {
                "look": {"en": "Find the N arrow", "zh": "先看N箭", "zh_hk": "先睇N箭"},
                "turn": {"en": "The map is turned", "zh": "图转了", "zh_hk": "圖轉咗"},
                "model": {"en": "Use the N arrow", "zh": "用N找方位", "zh_hk": "用N搵方位"},
                "start": {"en": "Where you start", "zh": "从哪里看起", "zh_hk": "由邊度睇起"},
            }
        out = {
            "title": _shape_heading(beat, lang, titles.get(part) or titles[next(iter(titles))]),
            "mode": mode,
            "part": part,
            "turn": 0 if mode == "route" else (_quarter(beat) or 0),
            "letters": list(_ROSE_LETTERS),
            "names": list(_ROSE_NAMES[code]),
        }
        if mode == "map":
            out["direction"] = _quarter(beat, "direction", 0) or 0
            if part == "start":
                out["reverse"] = _opt_flag(beat, "reverse")
        if mode == "rose" and part == "face":
            out["facing"] = _quarter(beat, "facing", 0) or 0
        return out

    def parameters(self, beat: dict) -> dict:
        face = self.labels(beat, "en")
        if face["mode"] == "route":
            return {"mode": "route", "part": face["part"]}
        kept = {"mode": face["mode"], "part": face["part"], "turn": face["turn"]}
        if face["mode"] == "map":
            kept["direction"] = face["direction"]
            if face["part"] == "start":
                kept["reverse"] = bool(face.get("reverse"))
        if face["mode"] == "rose" and face["part"] == "face":
            kept["facing"] = face["facing"]
        return kept


_NOTE_VALUES = (10, 20, 50, 100, 500, 1000)
_NOTE_ITEMS = ("book", "bag", "desk")
_NOTE_PRICES = {(23, 50), (205, 0), (1000, 0)}


def note_words(lang: str) -> dict:
    """On-screen words for labelled note tokens and price tags. Not banknote art."""
    code = label_lang(lang)
    table = {
        "en": {
            "note": "Note",
            "not_real": "Not a real note",
            "same": "Same value",
            "adult": "Ask an adult",
            "book": "Book",
            "bag": "Bag",
            "desk": "Desk",
            "give": "Give",
            "receive": "Receive",
            "dollars_box": "Dollars",
            "cents_box": "Cents",
            "one_way": "One way",
            "cent_word": "cents",
            "dollar_one": "1 dollar",
            "not_pay": "Not payment",
            "dollars": {
                (23, 50): "twenty-three dollars",
                (205, 0): "two hundred and five dollars",
                (1000, 0): "one thousand dollars",
            },
            "cents": {
                (23, 50): "fifty cents",
                (205, 0): "no cents",
                (1000, 0): "no cents",
            },
        },
        "zh": {
            "note": "纸币",
            "not_real": "不是真纸币",
            "same": "同值",
            "adult": "问成人看",
            "book": "书",
            "bag": "书包",
            "desk": "书桌",
            "give": "付出",
            "receive": "接收",
            "dollars_box": "元",
            "cents_box": "分",
            "one_way": "一种",
            "cent_word": "分",
            "dollar_one": "1元",
            "not_pay": "不是付款",
            "dollars": {
                (23, 50): "二十三元",
                (205, 0): "二百零五元",
                (1000, 0): "一千元",
            },
            "cents": {
                (23, 50): "五十分",
                (205, 0): "没有分",
                (1000, 0): "没有分",
            },
        },
        "zh_hk": {
            "note": "紙幣",
            "not_real": "唔係真紙幣",
            "same": "同值",
            "adult": "問大人睇",
            "book": "書",
            "bag": "書包",
            "desk": "書桌",
            "give": "付出",
            "receive": "接收",
            "dollars_box": "蚊",
            "cents_box": "分",
            "one_way": "其中一種",
            "cent_word": "分",
            "dollar_one": "1蚊",
            "not_pay": "唔係付款",
            "dollars": {
                (23, 50): "二十三蚊",
                (205, 0): "二百零五蚊",
                (1000, 0): "一千蚊",
            },
            "cents": {
                (23, 50): "五毫",
                (205, 0): "冇毫",
                (1000, 0): "冇毫",
            },
        },
    }
    return dict(table.get(code) or table["en"])


def _note_values(raw) -> tuple[int, ...] | None:
    if not isinstance(raw, (list, tuple)) or not 1 <= len(raw) <= 6:
        return None
    found = []
    for item in raw:
        number = _as_int(item)
        if number not in _NOTE_VALUES:
            return None
        found.append(number)
    return tuple(found)


_NOTE_CENTS = (1000, 2000, 5000, 10000, 50000, 100000)


def _note_dollars(raw, low: int, high: int) -> tuple[int, ...] | None:
    """Dollar values of labelled notes. An empty list is allowed when low is 0."""
    if raw is None:
        raw = []
    if not isinstance(raw, (list, tuple)) or not low <= len(raw) <= high:
        return None
    found = []
    for item in raw:
        number = _as_int(item)
        if number not in _NOTE_VALUES:
            return None
        found.append(number)
    return tuple(found)


def _money_pieces(raw, limit: int = 8) -> tuple[tuple[str, int], ...] | None:
    """Source pieces are [kind, cents]. Notes and coins stay labelled tokens."""
    if not isinstance(raw, (list, tuple)) or not 1 <= len(raw) <= limit:
        return None
    found = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        kind = str(item[0] or "").strip()
        cents = _as_int(item[1])
        if kind == "note" and cents in _NOTE_CENTS:
            found.append(("note", cents))
        elif kind == "coin" and cents in _COIN_VALUES:
            found.append(("coin", cents))
        else:
            return None
    return tuple(found)


def _piece_cents(pieces: tuple[tuple[str, int], ...]) -> int:
    return sum(cents for _kind, cents in pieces)


class NoteValue(SceneKind):
    """Labelled Hong Kong note-value tokens, or a price tag.

    The tokens are plain cards with a value printed on them. They are not
    drawings of real banknotes. ``coin_row`` stays coins. ``money_change``
    stays dollars and cents. This scene is opt-in.

    ``tray``, ``cents``, ``record``, ``exchange``, and ``pay`` are a further
    opt-in. Omitting them leaves ``row``, ``same``, and ``tag`` unchanged.
    """

    name = "note_value"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        part = str(beat.get("part") or "").strip()
        if part == "row":
            if _note_values(beat.get("values")) is None:
                return ["note_value row needs one to six of $10, $20, $50, $100, $500, and $1000."]
            return []
        if part == "same":
            if _as_int(beat.get("value")) not in _NOTE_VALUES:
                return ["note_value same needs one note value: 10, 20, 50, 100, 500, or 1000."]
            if beat.get("coin") not in (None, True, False):
                return ["note_value coin must be true or omitted."]
            return []
        if part == "tag":
            item = str(beat.get("item") or "").strip()
            pair = (_as_int(beat.get("dollars")), _as_int(beat.get("cents")))
            if item not in _NOTE_ITEMS or pair not in _NOTE_PRICES:
                return ["note_value tag is the book at 23.50, the bag at 205.00, or the desk at 1000.00."]
            if beat.get("whole") not in (None, True, False):
                return ["note_value whole must be true or omitted."]
            return []
        if part == "tray":
            pieces = _money_pieces(beat.get("pieces"), 8)
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            if pieces is None or dollars is None or cents is None:
                return ["note_value tray needs one to eight notes or coins and a dollar-and-cent total."]
            if not 0 <= dollars <= 1000 or not 0 <= cents <= 99:
                return ["note_value tray total is 0 to 1000 dollars and 0 to 99 cents."]
            if _piece_cents(pieces) != dollars * 100 + cents:
                return ["note_value tray total must equal the notes and coins."]
            return []
        if part == "cents":
            coins = _coin_values(beat.get("coins"))
            if coins is None or not 3 <= len(coins) <= 6:
                return ["note_value cents needs three to six coin values, with no total."]
            if any(key in beat for key in ("dollars", "cents", "pieces", "total")):
                return ["note_value cents does not write a total."]
            return []
        if part == "record":
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            value = _as_int(beat.get("value"))
            if (
                dollars is None or cents != 0 or value not in _NOTE_VALUES
                or dollars != value or not 0 <= dollars <= 1000
            ):
                return ["note_value record is one note, that many dollars, and 0 cents."]
            return []
        if part == "exchange":
            give = _note_dollars(beat.get("give"), 1, 6)
            if give is None:
                return ["note_value exchange needs one to six notes in the giving tray."]
            has_receive = "receive" in beat
            has_gap = "gap" in beat or "fixed" in beat
            if has_receive == has_gap:
                return ["note_value exchange uses receive, or fixed and gap, not both."]
            if has_receive:
                receive = _note_dollars(beat.get("receive"), 1, 6)
                if receive is None or sum(receive) != sum(give):
                    return ["note_value exchange receive notes must match the giving total."]
                return []
            fixed = _note_dollars(beat.get("fixed"), 0, 6)
            gap = _note_dollars(beat.get("gap"), 1, 6)
            if fixed is None or gap is None or sum(fixed) + sum(gap) != sum(give):
                return ["note_value exchange gap must make the receiving tray match the giving total."]
            return []
        if part == "pay":
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            pieces = _money_pieces(beat.get("pieces"), 6)
            item = str(beat.get("item") or "book").strip()
            if item not in _NOTE_ITEMS or dollars is None or cents is None or pieces is None:
                return ["note_value pay needs a price and notes or coins that make that price."]
            if not 0 <= dollars <= 1000 or not 0 <= cents <= 99:
                return ["note_value pay price is 0 to 1000 dollars and 0 to 99 cents."]
            if _piece_cents(pieces) != dollars * 100 + cents:
                return ["note_value pay pieces must add up to the price."]
            return []
        return ["note_value part must be row, same, tag, tray, cents, record, exchange, or pay."]

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        words = note_words(code)
        part = str(beat.get("part") or "").strip()
        out = {
            "title": _shape_heading(beat, lang, {
                "en": "Notes and prices",
                "zh": "纸币和标价",
                "zh_hk": "紙幣同標價",
            }),
            "part": part,
            "lang": code,
            "note": words["note"],
            "not_real": words["not_real"],
            "same": words["same"],
            "adult": words["adult"],
        }
        if part == "row":
            out["values"] = list(_note_values(beat.get("values")) or [])
        elif part == "same":
            out["value"] = int(beat.get("value") or 0)
            if beat.get("coin"):
                out["coin"] = True
        elif part == "tag":
            dollars, cents = int(beat.get("dollars") or 0), int(beat.get("cents") or 0)
            item = str(beat.get("item") or "").strip()
            out["item"] = item
            out["item_name"] = words[item]
            out["dollars"] = dollars
            out["cents"] = cents
            out["dollar_words"] = words["dollars"][(dollars, cents)]
            out["cent_words"] = words["cents"][(dollars, cents)]
            if beat.get("whole"):
                out["whole"] = True
        elif part == "tray":
            dollars, cents = int(beat.get("dollars") or 0), int(beat.get("cents") or 0)
            out["pieces"] = [list(piece) for piece in (_money_pieces(beat.get("pieces")) or ())]
            out["dollars"] = dollars
            out["cents"] = cents
            out["total"] = f"${dollars}.{cents:02d}"
        elif part == "cents":
            coins = list(_coin_values(beat.get("coins")) or [])
            out["coins"] = coins
            suffix = words["cent_word"]
            out["first"] = f"{coins[0]} {suffix}" if suffix == "cents" else f"{coins[0]}{suffix}"
            if len(coins) >= 2 and coins[0] + coins[1] == 100:
                out["hundred"] = f"100 {suffix}" if suffix == "cents" else f"100{suffix}"
                out["dollar_one"] = words["dollar_one"]
            else:
                second = coins[1]
                out["hundred"] = f"{second} {suffix}" if suffix == "cents" else f"{second}{suffix}"
            out["rest"] = [
                f"{value} {suffix}" if suffix == "cents" else f"{value}{suffix}"
                for value in coins[2:]
            ]
        elif part == "record":
            out["dollars"] = int(beat.get("dollars") or 0)
            out["cents"] = int(beat.get("cents") or 0)
            out["value"] = int(beat.get("value") or 0)
            out["dollars_box"] = words["dollars_box"]
            out["cents_box"] = words["cents_box"]
        elif part == "exchange":
            give = list(_note_dollars(beat.get("give"), 1, 6) or [])
            out["give"] = give
            out["give_name"] = words["give"]
            out["receive_name"] = words["receive"]
            out["same"] = words["same"]
            if "receive" in beat:
                out["receive"] = list(_note_dollars(beat.get("receive"), 1, 6) or [])
            else:
                fixed = list(_note_dollars(beat.get("fixed"), 0, 6) or [])
                gap = list(_note_dollars(beat.get("gap"), 1, 6) or [])
                out["fixed"] = fixed
                out["gap"] = gap
                out["count"] = str(len(gap))
                shown = fixed + gap
                out["sum_line"] = " + ".join(f"${value}" for value in shown) + f" = ${sum(shown)}"
            if beat.get("aside") == "pay":
                out["not_pay"] = words["not_pay"]
        elif part == "pay":
            dollars, cents = int(beat.get("dollars") or 0), int(beat.get("cents") or 0)
            item = str(beat.get("item") or "book").strip()
            out["item"] = item
            out["item_name"] = words.get(item, item)
            out["dollars"] = dollars
            out["cents"] = cents
            out["price"] = f"${dollars}.{cents:02d}"
            out["pieces"] = [list(piece) for piece in (_money_pieces(beat.get("pieces")) or ())]
            out["one_way"] = words["one_way"]
        return out

    def parameters(self, beat: dict) -> dict:
        part = str(beat.get("part") or "").strip()
        params: dict = {"part": part}
        if part == "row":
            params["values"] = list(_note_values(beat.get("values")) or [])
        elif part == "same":
            value = _as_int(beat.get("value"))
            if value is not None:
                params["value"] = value
            if beat.get("coin"):
                params["coin"] = True
        elif part == "tag":
            params["item"] = str(beat.get("item") or "").strip()
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            if dollars is not None:
                params["dollars"] = dollars
            if cents is not None:
                params["cents"] = cents
            if beat.get("whole"):
                params["whole"] = True
        elif part == "tray":
            params["pieces"] = [list(piece) for piece in (_money_pieces(beat.get("pieces")) or ())]
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            if dollars is not None:
                params["dollars"] = dollars
            if cents is not None:
                params["cents"] = cents
        elif part == "cents":
            params["coins"] = list(_coin_values(beat.get("coins")) or [])
        elif part == "record":
            for key in ("dollars", "cents", "value"):
                number = _as_int(beat.get(key))
                if number is not None:
                    params[key] = number
        elif part == "exchange":
            params["give"] = list(_note_dollars(beat.get("give"), 1, 6) or [])
            if "receive" in beat:
                params["receive"] = list(_note_dollars(beat.get("receive"), 1, 6) or [])
            else:
                params["fixed"] = list(_note_dollars(beat.get("fixed"), 0, 6) or [])
                params["gap"] = list(_note_dollars(beat.get("gap"), 1, 6) or [])
            if beat.get("aside") == "pay":
                params["aside"] = "pay"
        elif part == "pay":
            params["item"] = str(beat.get("item") or "book").strip()
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            if dollars is not None:
                params["dollars"] = dollars
            if cents is not None:
                params["cents"] = cents
            params["pieces"] = [list(piece) for piece in (_money_pieces(beat.get("pieces")) or ())]
        return params


def _note_cue(spec: dict) -> tuple | None:
    """A takeaway picture of note tokens or one price. None when it is not that picture."""
    if not isinstance(spec, dict):
        return None
    part = str(spec.get("part") or "token").strip()
    if part == "token":
        value = _as_int(spec.get("value"))
        if value not in _NOTE_VALUES:
            return None
        return ("note", "token", value)
    if NoteValue().problems(spec):
        return None
    if part == "row":
        return ("note", "row", tuple(int(value) for value in spec.get("values") or []))
    if part == "same":
        if spec.get("coin"):
            return ("note", "same", int(spec["value"]), True)
        return ("note", "same", int(spec["value"]))
    if part == "tag":
        picture = (
            "note", "tag", str(spec.get("item") or ""),
            int(spec["dollars"]), int(spec["cents"]),
        )
        if spec.get("whole"):
            return picture + (True,)
        return picture
    if part == "tray":
        pieces = _money_pieces(spec.get("pieces"))
        if pieces is None:
            return None
        return ("note", "tray", pieces, int(spec["dollars"]), int(spec["cents"]))
    if part == "cents":
        coins = _coin_values(spec.get("coins"))
        if coins is None:
            return None
        return ("note", "cents", coins)
    if part == "record":
        return (
            "note", "record",
            int(spec["dollars"]), int(spec["cents"]), int(spec["value"]),
        )
    if part == "exchange":
        give = _note_dollars(spec.get("give"), 1, 6)
        if give is None:
            return None
        if "receive" in spec:
            receive = _note_dollars(spec.get("receive"), 1, 6)
            if receive is None:
                return None
            return ("note", "exchange", give, receive)
        fixed = _note_dollars(spec.get("fixed"), 0, 6)
        gap = _note_dollars(spec.get("gap"), 1, 6)
        if fixed is None or gap is None:
            return None
        return ("note", "gap", give, fixed, gap)
    if part == "pay":
        pieces = _money_pieces(spec.get("pieces"), 6)
        if pieces is None:
            return None
        return (
            "note", "pay",
            int(spec["dollars"]), int(spec["cents"]), pieces,
            str(spec.get("item") or "book"),
        )
    return None


_CHART_PARTS = (
    "mixed", "sort", "rows", "title", "labels", "key", "read", "match",
    "tie", "columns", "stack", "both", "sources", "build", "check",
)
_CHART_ALSO = {"sources", "build", "check"}
_CHART_CUE_PARTS = {
    "mixed", "groups", "rows", "columns", "key", "match", "tie", "both", "sources", "title",
}


def _chart_counts(raw):
    """Three category counts, each from 0 to 6. None when the field is not that."""
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        return None
    values = []
    for item in raw:
        number = _as_int(item)
        if number is None or not 0 <= number <= 6:
            return None
        values.append(number)
    return tuple(values)


def _chart_tie(counts) -> bool:
    if counts.count(0) < 1:
        return False
    positive = [count for count in counts if count > 0]
    return len(positive) >= 2 and len(set(positive)) == 1


def _chart_cue_picture(spec: dict) -> tuple | None:
    """A takeaway picture of cards or a pictogram. None when it is not that picture."""
    if not isinstance(spec, dict):
        return None
    part = str(spec.get("part") or "").strip()
    if part not in _CHART_CUE_PARTS:
        return None
    counts = _chart_counts(spec.get("counts"))
    if counts is None:
        return None
    also = ()
    if part == "sources":
        also = _chart_counts(spec.get("also"))
        if also is None or also == counts:
            return None
    elif "also" in spec:
        return None
    if part == "key" and 0 not in counts:
        return None
    if part == "match" and not (counts[0] > counts[1] >= 1):
        return None
    if part == "tie" and not _chart_tie(counts):
        return None
    focus = _as_int(spec.get("focus")) or 0
    if focus not in {0, 1, 2}:
        return None
    if focus:
        return ("chart", part, counts, also, focus)
    return ("chart", part, counts, also)


class Pictogram(SceneKind):
    """Object cards and a one-to-one pictogram. Opt-in.

    Symbols are equal circles. Category labels stay even when a count is 0.
    The key's example circle is not a data item. ``note_value`` and
    ``money_change`` are not used here.
    """

    name = "pictogram"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        part = str(beat.get("part") or "").strip()
        if part not in _CHART_PARTS:
            names = ", ".join(_CHART_PARTS)
            return [f"pictogram part must be one of {names}."]
        counts = _chart_counts(beat.get("counts"))
        if counts is None:
            return ["pictogram counts must be three integers from 0 to 6."]
        focus = _as_int(beat.get("focus")) if "focus" in beat else 0
        if focus is None or focus not in {0, 1, 2}:
            return ["pictogram focus must be 0, 1, or 2."]
        if part == "key" and 0 not in counts:
            return ["pictogram key includes one empty category."]
        if part == "match" and not (counts[0] > counts[1] >= 1):
            return ["pictogram match needs more in the first category than the second."]
        if part == "tie" and not _chart_tie(counts):
            return ["pictogram tie needs two equal categories and one empty category."]
        if part in _CHART_ALSO:
            also = _chart_counts(beat.get("also"))
            if also is None or also == counts:
                return ["pictogram also must be a different triple of counts."]
        elif "also" in beat:
            return ["pictogram also is only for sources, build, and check."]
        if sum(counts) == 0 and part not in _CHART_ALSO:
            return ["pictogram needs at least one card."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        part = str(beat.get("part") or "").strip()
        out = {
            "title": _shape_heading(beat, lang, {
                "en": "Pictogram",
                "zh": "象形图",
                "zh_hk": "象形圖",
            }),
            "part": part,
            "lang": label_lang(lang),
            "counts": list(_chart_counts(beat.get("counts")) or []),
            "focus": _as_int(beat.get("focus")) or 0,
        }
        if part in _CHART_ALSO:
            out["also"] = list(_chart_counts(beat.get("also")) or [])
        return out

    def parameters(self, beat: dict) -> dict:
        part = str(beat.get("part") or "").strip()
        params = {
            "part": part,
            "counts": list(_chart_counts(beat.get("counts")) or []),
        }
        if part in _CHART_ALSO:
            params["also"] = list(_chart_counts(beat.get("also")) or [])
        focus = _as_int(beat.get("focus"))
        if focus:
            params["focus"] = focus
        return params


register(ShapeLine())
register(FlatShape())
register(ShapeJoin())
register(SolidShape())
register(SolidFaces())
register(ShapeAngle())
register(ShapePerp())
register(ShapeDistance())
register(ShapeCompass())
register(ObjectPlace())
register(MeasureLine())
register(CoinRow())
register(MoneyChange())
register(NoteValue())
register(DayTime())
register(Pictogram())
register(LessonHook())
register(LessonTakeaway())

SCENES = tuple(REGISTRY)
STEP_COUNTS = {name: kind.steps for name, kind in REGISTRY.items()}


def step_count(beat: dict) -> int:
    scene = str((beat or {}).get("scene") or "").strip()
    kind = REGISTRY.get(scene)
    if kind is None:
        return 3
    return kind.step_count(beat or {})


def labels_for(beat: dict, lang: str) -> dict:
    """On-screen strings for one language. Digits stay in the equation."""
    scene = str((beat or {}).get("scene") or "").strip()
    kind = REGISTRY.get(scene)
    if kind is None:
        return {}
    return kind.labels(beat, lang)


def scene_spec(beat: dict, lang: str) -> dict:
    scene = str(beat.get("scene") or "").strip()
    spec: dict = {"scene": scene, "lang": label_lang(lang)}
    kind = REGISTRY.get(scene)
    if kind is not None:
        spec.update(kind.parameters(beat))
        spec["labels"] = kind.labels(beat, lang)
    else:
        spec["labels"] = {}
    return spec


def scene_problems(beat: dict) -> list[str]:
    """Schema errors for one animated beat. Does not import Manim."""
    if str(beat.get("visual") or "") != "animated":
        return []
    problems: list[str] = []
    scene = str(beat.get("scene") or "").strip()
    kind = REGISTRY.get(scene)
    if kind is None:
        names = ", ".join(SCENES)
        problems.append(f"animated scene must be one of {names}, not {scene!r}.")
        return problems
    n = kind.step_count(beat)
    for suffix, name in (("en", "English"), ("zh", "简体")):
        missing = _filled(beat, suffix, n)
        if missing:
            problems.append(f"animated {scene} needs {name} lines {', '.join(missing)} (one per step).")
    hk_keys = [k for k in beat if "zh_hk" in str(k) and str(beat.get(k) or "").strip()]
    if hk_keys:
        missing = _filled(beat, "zh_hk", n)
        if missing:
            problems.append(f"animated {scene} needs Cantonese lines {', '.join(missing)} (one per step).")
    problems.extend(kind.problems(beat))
    return problems
