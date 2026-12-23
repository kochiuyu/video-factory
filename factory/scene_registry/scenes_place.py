"""Place-value, estimate, row-match, and column scenes."""

from __future__ import annotations

from typing import Any

# Static imports for names ruff cannot see through _pull.
from .core import (
    SceneKind,
    _as_int,
    _copy,
    label_lang,
)
from .scenes_lesson import _hop_step


from . import core as _core
from . import scenes_count as _scenes_count
from . import scenes_lesson as _scenes_lesson
from . import layout as _layout
from . import scenes_groups as _scenes_groups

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
_pull(_scenes_groups)


def _field_int(beat: dict, key: str) -> int:
    raw: Any = beat.get(key)
    return int(raw)


_PLACE_GROUP_SIZES = {200, 250, 500, 1000}
_PLACE_NAMES = {
    "en": ["1000", "100", "10", "1"],
    "zh": ["千", "百", "十", "个"],
    "zh_hk": ["千", "百", "十", "個"],
}
_FIVE_PLACE_NAMES = {
    "en": ["10000", "1000", "100", "10", "1"],
    "zh": ["万", "千", "百", "十", "个"],
    "zh_hk": ["萬", "千", "百", "十", "個"],
}
_FOCUS_TITLES = {
    "ten_thousands": {"en": "Ten-thousands place", "zh": "万位", "zh_hk": "萬位"},
    "thousands": {"en": "Thousands place", "zh": "千位", "zh_hk": "千位"},
    "hundreds": {"en": "Hundreds place", "zh": "百位", "zh_hk": "百位"},
    "tens": {"en": "Tens place", "zh": "十位", "zh_hk": "十位"},
    "ones": {"en": "Ones place", "zh": "个位", "zh_hk": "個位"},
}
_FOUR_FOCUS = {"thousands", "hundreds", "tens", "ones"}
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
    ``groups``. ``tens`` draws ``count`` (0–99999). Up to 100 it is bundles of
    ten and the leftover ones, unchanged. From 101 to 999 it is
    hundred-squares, ten-rods, and ones, with a 0 mat for an empty place.
    From 1000 it is thousands, hundreds, tens, and ones. From 10000 it is
    ten-thousands, thousands, hundreds, tens, and ones. ``rows: true`` with
    ``count: 100`` draws ten rows of ten squares instead of ten rods.
    ``exchange: true`` with ``count: 1000`` brings ten hundred-squares together
    into one thousand. ``exchange: true`` with ``count: 10000`` brings ten
    thousand-cards together into one ten-thousand. ``compare`` shows ``a`` and
    ``b`` from 0 to 99999. ``symbol: true`` may set ``a == b`` and writes <, >,
    or =. ``order`` shows ``a``, ``b``, and optional ``n`` and ``mark``, left
    to right, each from 0 to 99999. ``hop`` runs from ``start`` to ``end``. A
    step of 1 stays within five steps. ``step: 100`` stays within seven steps.
    ``step: 1000`` stays within seven thousands. ``groups`` draws ``n``
    boxes of ``a``. ``a`` is 2–5 with the total at most 20, or 20, 25, 50, or
    100 with no loose counters, or 200, 250, 500, or 1000 with no loose counters.
    """

    name = "number_blocks"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode == "tens":
            count = _as_int(beat.get("count"))
            if count is None or not 0 <= count <= 99999:
                return ["number_blocks mode tens needs a count from 0 to 99999."]
            if beat.get("rows") and count != 100:
                return ["number_blocks rows draws ten rows of ten, so count must be 100."]
            if beat.get("exchange"):
                if beat.get("rows") or "also" in beat or beat.get("focus"):
                    return ["number_blocks exchange is ten hundreds making 1000, or ten thousands making 10000."]
                if count == 1000:
                    return []
                if count == 10000:
                    return []
                return ["number_blocks exchange is ten hundreds making 1000, or ten thousands making 10000."]
            focus = str(beat.get("focus") or "").strip()
            if focus and focus not in _FOCUS_TITLES:
                return ["number_blocks focus must be ten_thousands, thousands, hundreds, tens, or ones."]
            if focus and count < 1000:
                return ["number_blocks focus is for a four-digit number."]
            if focus == "ten_thousands" and count < 10000:
                return ["number_blocks focus ten_thousands is for a five-digit number."]
            if focus and count < 10000 and focus not in _FOUR_FOCUS:
                return ["number_blocks focus is for a four-digit number."]
            also = _four_also(beat)
            if count >= 10000:
                if "also" in beat and (also is None or not 1000 <= also <= 99999):
                    return ["number_blocks also must be a four-digit or five-digit number."]
            else:
                if "also" in beat and (also is None or not 1000 <= also <= 9999):
                    return ["number_blocks also must be a four-digit number."]
                if also is not None and count < 1000:
                    return ["number_blocks also sits beside a four-digit count."]
            return []
        if mode == "numeral":
            number = _as_int(beat.get("n"))
            if number is None or not 1000 <= number <= 99999:
                return ["number_blocks mode numeral needs n from 1000 to 99999."]
            also = _four_also(beat)
            if number >= 10000:
                if "also" in beat and (also is None or not 1000 <= also <= 99999 or also == number):
                    return ["number_blocks numeral also must be a different four-digit or five-digit number."]
            elif "also" in beat and (also is None or not 1000 <= also <= 9999 or also == number):
                return ["number_blocks numeral also must be a different four-digit number."]
            return []
        if mode == "compare":
            a, b = _as_int(beat.get("a")), _as_int(beat.get("b"))
            if a is None or b is None or not (0 <= a <= 99999 and 0 <= b <= 99999):
                return ["number_blocks mode compare needs a and b from 0 to 99999."]
            if a == b and not beat.get("symbol"):
                return ["number_blocks mode compare needs two different numbers."]
            heading = str(beat.get("heading") or "").strip()
            if heading and heading != "near":
                return ["number_blocks compare heading must be near, or omitted."]
            return []
        if mode == "order":
            values = _block_values(beat)
            if len(values) < 2:
                return ["number_blocks mode order needs a and b, and may add n and mark."]
            if any(v is None or not 0 <= v <= 99999 for v in values):
                return ["number_blocks mode order needs values from 0 to 99999."]
            return []
        if mode == "hop":
            start, end = _as_int(beat.get("start")), _as_int(beat.get("end"))
            step = _hop_step(beat)
            if start is None or end is None:
                return ["number_blocks mode hop needs integer start and end."]
            if step is None or step not in {1, 100, 1000}:
                return ["number_blocks hop step must be 1, 100, or 1000."]
            if not (0 <= start <= 99999 and 0 <= end <= 99999):
                return ["number_blocks mode hop needs start and end from 0 to 99999."]
            if start == end:
                return ["number_blocks mode hop needs a different start and end."]
            span = abs(end - start)
            if step == 1 and span > 5:
                return ["number_blocks mode hop stays within five steps, so the row stays readable."]
            if step == 100 and (span % 100 != 0 or not 1 <= span // 100 <= 7):
                return ["number_blocks hop by 100 stays within seven steps."]
            if step == 1000 and (span % 1000 != 0 or not 1 <= span // 1000 <= 7):
                return ["number_blocks hop by 1000 stays within seven steps."]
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
        # Omitting heading keeps Which is larger? / 哪个大？ / 邊個大呀？.
        if mode == "compare" and str(beat.get("heading") or "").strip() == "near":
            title = {"en": "Nearby numbers", "zh": "接近的数", "zh_hk": "接近嘅數"}[code]
        if mode == "hop" and int(beat.get("end") or 0) < int(beat.get("start") or 0):
            # Forward hops keep "Count on". Only a downward hop changes the title,
            # so an existing forward hop draws the same heading.
            title = _copy(lang)["back_title"]
        if mode == "numeral":
            title = {"en": "Read the number", "zh": "读出这个数", "zh_hk": "讀出呢個數"}[code]
        if mode == "groups" and _as_int(beat.get("a")) in _PLACE_GROUP_SIZES:
            title = {"en": "Count each group", "zh": "每组都数", "zh_hk": "每組都數"}[code]
        if mode == "tens":
            count = _field_int(beat, "count")
            focus = str(beat.get("focus") or "").strip()
            if beat.get("rows"):
                title = {"en": "One hundred", "zh": "一百", "zh_hk": "一百"}[code]
            elif beat.get("exchange") and count == 10000:
                title = {"en": "Ten thousands", "zh": "十个千", "zh_hk": "十個千"}[code]
            elif beat.get("exchange"):
                title = {"en": "Ten hundreds", "zh": "十个百", "zh_hk": "十個百"}[code]
            elif count > 9999:
                title = _FOCUS_TITLES.get(focus, {}).get(code) or {
                    "en": "Five places", "zh": "五个数位", "zh_hk": "五個數位",
                }[code]
            elif count > 999:
                title = _FOCUS_TITLES.get(focus, {}).get(code) or {
                    "en": "Four places", "zh": "四个数位", "zh_hk": "四個數位",
                }[code]
            elif count > 100:
                title = {"en": "Hundreds", "zh": "百、十和个", "zh_hk": "百、十同個"}[code]
        out: dict[str, Any] = {"title": title, "mode": mode}
        if mode == "tens":
            out["count"] = _field_int(beat, "count")
            if beat.get("pair_ones"):
                out["pair_ones"] = True
            if beat.get("rods_only"):
                out["rods_only"] = True
            if beat.get("rows"):
                out["rows"] = True
            if beat.get("exchange"):
                out["exchange"] = True
            count_now = int(beat.get("count") or 0)
            if count_now > 9999 or (beat.get("exchange") and count_now == 10000):
                out["places"] = list(_FIVE_PLACE_NAMES.get(code, _FIVE_PLACE_NAMES["en"]))
                out["zero_note"] = _ZERO_NOTE.get(code, _ZERO_NOTE["en"])
            elif count_now > 999 or beat.get("exchange"):
                out["places"] = list(_PLACE_NAMES.get(code, _PLACE_NAMES["en"]))
                out["zero_note"] = _ZERO_NOTE.get(code, _ZERO_NOTE["en"])
            focus = str(beat.get("focus") or "").strip()
            if focus:
                out["focus"] = focus
            also = _four_also(beat)
            if also is not None:
                out["also"] = also
        elif mode == "numeral":
            out["n"] = _field_int(beat, "n")
            if int(beat.get("n") or 0) >= 10000:
                out["places"] = list(_FIVE_PLACE_NAMES.get(code, _FIVE_PLACE_NAMES["en"]))
            else:
                out["places"] = list(_PLACE_NAMES.get(code, _PLACE_NAMES["en"]))
            also = _four_also(beat)
            if also is not None:
                out["also"] = also
        elif mode == "compare":
            out["a"] = _field_int(beat, "a")
            out["b"] = _field_int(beat, "b")
            if beat.get("symbol"):
                out["symbol"] = True
            if int(beat.get("a") or 0) >= 10000 or int(beat.get("b") or 0) >= 10000:
                out["places"] = list(_FIVE_PLACE_NAMES.get(code, _FIVE_PLACE_NAMES["en"]))
            elif int(beat.get("a") or 0) >= 1000 or int(beat.get("b") or 0) >= 1000:
                out["places"] = list(_PLACE_NAMES.get(code, _PLACE_NAMES["en"]))
        elif mode == "order":
            out["values"] = _block_values(beat)
        elif mode == "hop":
            out["start"] = _field_int(beat, "start")
            out["end"] = _field_int(beat, "end")
            step = _hop_step(beat) or 1
            # A ones hop omits step, so an existing 0–999 hop keeps its labels.
            if step != 1:
                out["step"] = step
        elif mode == "groups":
            extra = _as_int(beat.get("b"))
            out["a"] = _field_int(beat, "a")
            out["n"] = _field_int(beat, "n")
            out["extra"] = 0 if extra is None else extra
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        out: dict[str, Any] = {"mode": mode}
        if mode == "tens":
            out["count"] = _field_int(beat, "count")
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
            out["n"] = _field_int(beat, "n")
            also = _four_also(beat)
            if also is not None:
                out["also"] = also
        elif mode == "compare":
            out["a"] = _field_int(beat, "a")
            out["b"] = _field_int(beat, "b")
            if beat.get("symbol"):
                out["symbol"] = True
            if str(beat.get("heading") or "").strip() == "near":
                out["heading"] = "near"
        elif mode == "order":
            out["values"] = _block_values(beat)
        elif mode == "hop":
            out["start"] = _field_int(beat, "start")
            out["end"] = _field_int(beat, "end")
            step = _hop_step(beat) or 1
            # Omit the default so an existing ones hop keeps its cache key.
            if step != 1:
                out["step"] = step
        elif mode == "groups":
            extra = _as_int(beat.get("b"))
            out["a"] = _field_int(beat, "a")
            out["n"] = _field_int(beat, "n")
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
        found: list[str] = []
        count = _as_int(beat.get("count"))
        if count is None or not 11 <= count <= 29 or count % 10 == 0:
            found.append("estimate_group count must be an integer from 11 to 29 with some ones left.")
        part = str(beat.get("part") or "").strip()
        if part not in _ESTIMATE_PARTS:
            found.append("estimate_group part must be pile, ten, guess, count, or close.")
        return found

    def _reference_problems(self, beat: dict) -> list[str]:
        found: list[str] = []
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
        count = _field_int(beat, "count")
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
        reference = _field_int(beat, "reference")
        count = _field_int(beat, "count")
        times = _field_int(beat, "times")
        guess = times * reference
        estimate = f"{about.get(code, about['en'])} {guess}" if code == "en" else f"{about.get(code, about['en'])}{guess}"
        out: dict[str, Any] = {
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
            reference = _field_int(beat, "reference")
            count = _field_int(beat, "count")
            times = _field_int(beat, "times")
            out: dict[str, Any] = {
                "reference": reference,
                "count": count,
                "times": times,
                "guess": times * reference,
                "part": str(beat.get("part") or "").strip(),
            }
            if beat.get("spread"):
                out["spread"] = True
            return out
        count = _field_int(beat, "count")
        tens, ones = divmod(count, 10)
        return {
            "count": count,
            "tens": tens,
            "ones": ones,
            "guess": tens * 10,
            "part": str(beat.get("part") or "").strip(),
        }


def _block_values(beat: dict) -> list[int]:
    values: list[int] = []
    for key in ("a", "b", "n", "mark"):
        number = _as_int(beat.get(key))
        if number is None:
            if key in {"a", "b"}:
                return []
            break
        values.append(number)
    return values


def _place_values(beat: dict) -> list[int]:
    values: list[int] = []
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
# Opt-in four-digit columns. Omitting wide keeps the three-place headers.
_COLUMN_WIDE_HEADERS = {
    "en": ("O", "T", "H", "Th"),
    "zh": ("个", "十", "百", "千"),
    "zh_hk": ("個", "十", "百", "千"),
}
# Opt-in. A lone 十 is a symmetric cross in Noto and reads as a plus.
_COLUMN_PLACE_HEADERS = {
    "en": ("O", "T", "H"),
    "zh": ("个位", "十位", "百位"),
    "zh_hk": ("個位", "十位", "百位"),
}
_COLUMN_WIDE_PLACE_HEADERS = {
    "en": ("O", "T", "H", "Th"),
    "zh": ("个位", "十位", "百位", "千位"),
    "zh_hk": ("個位", "十位", "百位", "千位"),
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
    values: list[int] = []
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


def _column_wide(beat: dict) -> bool:
    """Four-digit columns. Absent or false keeps the 0–999 path."""
    raw = (beat or {}).get("wide")
    if raw is True:
        return True
    if isinstance(raw, str) and raw.strip().lower() in {"true", "yes", "1"}:
        return True
    return False


def _column_cap(beat: dict) -> int:
    return 9999 if _column_wide(beat) else 999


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


def chain_plan(values: list[int], signs: str) -> dict[str, Any]:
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


def column_hop_script(values: list[int], wide: bool = False) -> list[dict[str, Any]]:
    """Spoken steps when subtraction uses ``pace: hops``.

    The first step only shows the columns. A borrow that skips a zero is
    one hop per column: a hundred becomes 10 tens before one of those tens
    becomes 10 ones. Each hop keeps the starting total. A borrow from the
    next column stays on the step that writes that digit.
    """
    a, b = int(values[0]), int(values[1])
    width = _column_width("sub", [a, b], wide)
    working = [(a // 10 ** place) % 10 for place in range(width)]
    taken = [(b // 10 ** place) % 10 for place in range(width)]
    steps: list[dict[str, Any]] = [{"kind": "show", "digits": list(working), "kept": a}]

    def snapshot(kind: str, exchange: list[dict[str, Any]], place: int | None, write: int | None) -> dict[str, Any]:
        kept = sum(working[index] * 10 ** index for index in range(width))
        row: dict[str, Any] = {"kind": kind, "exchange": exchange, "digits": list(working), "kept": kept}
        if place is not None:
            row["place"] = place
        if write is not None:
            row["write"] = write
        return row

    for place in range(width):
        exchange: list[dict[str, Any]] = []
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


def _column_width(op: str, values: list[int], wide: bool = False) -> int:
    if wide:
        return 4
    if op == "sub":
        return 3 if values[0] >= 100 else 2
    biggest = max(list(values) + [sum(values)])
    return 3 if biggest >= 100 else 2


def column_calc_plan(op: str, values: list[int], wide: bool = False) -> dict[str, Any]:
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
    width = _column_width(op, values, wide)
    if op == "sub":
        a, b = values[0], values[1]
        working = [(a // 10 ** place) % 10 for place in range(width)]
        taken = [(b // 10 ** place) % 10 for place in range(width)]
        places: list[dict[str, Any]] = []
        for place in range(width):
            exchange: list[dict[str, Any]] = []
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
    subtraction that does not borrow. ``wide: true`` opts into four-digit
    columns up to 9999, with headers Th / H / T / O. Omitting these keeps
    the earlier column drawing.
    """

    name = "column_calc"
    steps = 4

    def step_count(self, beat: dict) -> int:
        op = str((beat or {}).get("op") or "").strip()
        if op in {"pair", "chain"}:
            return 3
        values = _column_values(beat or {})
        wide = _column_wide(beat or {})
        cap = 9999 if wide else 999
        if (
            op == "sub"
            and _column_pace(beat) == "hops"
            and len(values) == 2
            and 0 <= values[1] <= values[0] <= cap
        ):
            return len(column_hop_script(values, wide))
        if op == "sub":
            top = values[0] if values else 0
            places = 4 if wide else (3 if top >= 100 else 2)
            return 1 + places + self._extra_hold(beat, op)
        if op == "add" and values:
            return 1 + _column_width("add", values, wide) + self._extra_hold(beat, op)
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
        wide = _column_wide(beat)
        cap = 9999 if wide else 999
        if "wide" in beat and beat.get("wide") not in (True, False, None) and not (
            isinstance(beat.get("wide"), str) and str(beat.get("wide")).strip().lower() in {"true", "false", "yes", "no", "1", "0", ""}
        ):
            found.append("column_calc wide must be true.")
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
            and 0 <= values[1] <= values[0] <= cap
        ):
            plan = column_calc_plan("sub", values, wide)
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
            if wide:
                if len(values) != 3 or any(not 0 <= value <= 9999 for value in values):
                    found.append("column_calc chain needs three numbers from 0 to 9999.")
                signs = _chain_signs(beat)
                if signs not in _CHAIN_SIGNS:
                    found.append("column_calc chain signs must be +-, -+, ++, or --.")
                elif len(values) == 3 and all(0 <= value <= 9999 for value in values):
                    plan = chain_plan(values, signs)
                    if not (0 <= plan["first"] <= 9999 and 0 <= plan["final"] <= 9999):
                        found.append("column_calc chain keeps both results within 0 to 9999.")
                return found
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
            if wide:
                if len(values) < 2 or any(not 0 <= value <= 9999 for value in values):
                    found.append("column_calc addition needs two or three numbers from 0 to 9999.")
                elif sum(values) > 9999:
                    found.append("column_calc addition stays within 9999.")
                return found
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
                if wide:
                    if not (0 <= second <= first <= 9999):
                        found.append("column_calc subtraction needs 0 <= b <= a <= 9999.")
                elif not (0 <= second <= first <= 999):
                    found.append("column_calc subtraction needs 0 <= b <= a <= 999.")
            return found
        if wide:
            if len(values) != 3 or any(not 0 <= value <= 9999 for value in values):
                found.append("column_calc pair needs three numbers from 0 to 9999.")
            elif sum(values) > 9999:
                found.append("column_calc pair stays within 9999.")
            elif _helpful_join(values) is None:
                found.append("column_calc pair needs two numbers that make a ten.")
            return found
        if len(values) != 3 or any(not 0 <= value <= 999 for value in values):
            found.append("column_calc pair needs three numbers from 0 to 999.")
        elif sum(values) > 999:
            found.append("column_calc pair stays within 999.")
        elif _helpful_join(values) is None:
            found.append("column_calc pair needs two numbers that make a ten.")
        return found

    def _ready_plan(self, beat: dict, op: str, values: list[int]) -> dict[str, Any] | None:
        if op == "chain":
            return None
        if self.problems(dict(beat, op=op)):
            return None
        return column_calc_plan(op, values, _column_wide(beat))

    def _chain_labels(self, beat: dict, code: str, values: list[int], signs: str) -> dict[str, Any]:
        title = _COLUMN_TITLES["chain"].get(code, _COLUMN_TITLES["chain"]["en"])
        out: dict[str, Any] = {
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
        cap = _column_cap(beat)
        if len(values) == 3 and signs in _CHAIN_SIGNS:
            plan = chain_plan(values, signs)
            if 0 <= plan["first"] <= cap and 0 <= plan["final"] <= cap:
                out["first"] = plan["first"]
                out["final"] = plan["final"]
                out["total"] = plan["final"]
        if _column_wide(beat):
            out["wide"] = True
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
        out: dict[str, Any] = {"title": title, "op": op, "values": values, "headers": [], "width": 0, "total": 0, "places": [], "join": []}
        plan = self._ready_plan(beat, op, values)
        if plan is None:
            return out
        width = int(plan.get("width") or 0)
        wide = _column_wide(beat)
        names: tuple[str, ...]
        if wide:
            wide_table = _COLUMN_WIDE_PLACE_HEADERS if _column_heads(beat) == "places" else _COLUMN_WIDE_HEADERS
            names = wide_table.get(code, wide_table["en"])
        else:
            table = _COLUMN_PLACE_HEADERS if _column_heads(beat) == "places" else _COLUMN_HEADERS
            names = table.get(code, table["en"])
        out["headers"] = [names[place] for place in range(width - 1, -1, -1)]
        out["width"] = width
        out["total"] = int(plan.get("total") or 0)
        out["places"] = plan.get("places") or []
        out["join"] = list(plan.get("join") or [])
        if op == "sub" and values:
            out["still"] = _COLUMN_STILL.get(code, _COLUMN_STILL["en"]).format(n=values[0])
            cap = 9999 if wide else 999
            if _column_pace(beat) == "hops" and len(values) == 2 and 0 <= values[1] <= values[0] <= cap:
                out["pace"] = "hops"
                out["script"] = column_hop_script(values, wide)
        if op == "pair":
            out["pair"] = list(plan["pair"])
            out["pair_sum"] = int(plan["pair_sum"])
            out["rest"] = int(plan["rest"])
            out["rest_index"] = int(plan["rest_index"])
        if _column_heads(beat) == "places":
            out["heads"] = "places"
        if self._extra_hold(beat, op):
            out["hold"] = "rest"
        if wide:
            out["wide"] = True
        return out

    def parameters(self, beat: dict) -> dict:
        op = str(beat.get("op") or "").strip()
        values = _column_values(beat)
        params: dict[str, Any] = {"op": op, "values": values}
        if op == "chain":
            params["signs"] = _chain_signs(beat)
        elif op == "pair" and len(values) == 3:
            join = _helpful_join(values)
            if join is not None:
                params["join"] = [join[0], join[1]]
        elif op in {"add", "sub"} and values and not self.problems(beat):
            params["width"] = column_calc_plan(op, values, _column_wide(beat))["width"]
        if _column_pace(beat) == "hops" and op == "sub":
            params["pace"] = "hops"
        if _column_heads(beat) == "places":
            params["heads"] = "places"
        if self._extra_hold(beat, op):
            params["hold"] = "rest"
        if _column_lead(beat) == "columns" and op == "sub":
            params["lead"] = "columns"
        if _column_wide(beat):
            params["wide"] = True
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
        found: list[str] = []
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
            "a": _field_int(beat, "a"),
            "b": _field_int(beat, "b"),
            "part": str(beat.get("part") or "").strip(),
        }

    def parameters(self, beat: dict) -> dict:
        return {
            "a": _field_int(beat, "a"),
            "b": _field_int(beat, "b"),
            "part": str(beat.get("part") or "").strip(),
        }


_MUL_MODES = ("split", "column", "swap", "ones")
_MUL_HEADERS = {
    "en": ("O", "T", "H", "Th"),
    "zh": ("个", "十", "百", "千"),
    "zh_hk": ("個", "十", "百", "千"),
}
_MUL_TITLES = {
    "split": {"en": "Tens and ones", "zh": "分成十和个", "zh_hk": "分成十和個"},
    "column": {"en": "From the ones", "zh": "从个位乘起", "zh_hk": "由個位乘起"},
    "swap": {"en": "Same product", "zh": "积相同", "zh_hk": "積相同"},
    "ones": {"en": "Exchange the ones", "zh": "交换个位", "zh_hk": "交換個位"},
}


def _mul_digits(n: int) -> list[int]:
    n = abs(int(n))
    if n == 0:
        return [0]
    digits: list[int] = []
    while n:
        digits.append(n % 10)
        n //= 10
    return digits


def column_mul_plan(a: int, b: int) -> dict[str, Any]:
    """Place-by-place product of ``a`` (10–999) and ``b`` (1–9). Place 0 is the ones.

    Each place records the digit, the incoming carry, the raw product plus
    that carry, the digit to write, and the carry sent on. A leftover carry
    after the highest place of ``a`` becomes the new leading digit or digits.
    """
    a = int(a)
    b = int(b)
    digits = _mul_digits(a)
    carry = 0
    places: list[dict[str, Any]] = []
    written: list[int] = []
    for place, digit in enumerate(digits):
        incoming = carry
        raw = digit * b + incoming
        write = raw % 10
        carry = raw // 10
        places.append({
            "place": place,
            "digit": digit,
            "incoming": incoming,
            "raw": raw,
            "write": write,
            "carry": carry,
        })
        written.append(write)
    extra: list[int] = []
    while carry:
        extra.append(carry % 10)
        written.append(carry % 10)
        carry //= 10
    product = a * b
    width = max(len(digits), len(written), len(str(product)))
    tens = (a // 10 % 10) * 10 if a >= 10 else 0
    ones = a % 10
    hundreds = (a // 100) * 100 if a >= 100 else 0
    ones_raw = ones * b
    return {
        "a": a,
        "b": b,
        "product": product,
        "width": width,
        "places": places,
        "extra": extra,
        "written": written,
        "tens": tens,
        "ones": ones,
        "hundreds": hundreds,
        "tens_product": tens * b,
        "ones_product": ones_raw,
        "hundreds_product": hundreds * b,
        "ones_tens": ones_raw // 10,
        "ones_keep": ones_raw % 10,
        "swap_a": b,
        "swap_b": a,
    }


class ColumnMul(SceneKind):
    """Opt-in column multiplication. ``column_calc`` stays add, subtract, pair, and chain.

    ``a`` is 10 to 999. ``b`` is 1 to 9. ``mode`` is ``split``, ``column``,
    ``swap``, or ``ones``. ``split`` shows ``a`` as tens and ones, then the
    two place products and their sum. ``column`` writes the product from the
    ones, carrying when a place is 10 or more, including a zero tens digit
    and a four-digit product. ``swap`` shows ``a × b`` and ``b × a``.
    ``ones`` multiplies only the ones digit and names the tens exchanged.
    Spoken lines are three for ``split``, ``swap``, and ``ones``. ``column``
    is the setup plus one line per place of ``a``.
    """

    name = "column_mul"
    steps = 3

    def step_count(self, beat: dict) -> int:
        mode = str((beat or {}).get("mode") or "").strip()
        if mode == "column":
            a = _as_int((beat or {}).get("a"))
            if a is not None and 10 <= a <= 999:
                return 1 + len(str(a))
            return 3
        return 3

    def problems(self, beat: dict) -> list[str]:
        found: list[str] = []
        mode = str(beat.get("mode") or "").strip()
        a = _as_int(beat.get("a"))
        b = _as_int(beat.get("b"))
        if mode not in _MUL_MODES:
            found.append("column_mul mode must be split, column, swap, or ones.")
        if a is None or not 10 <= a <= 999:
            found.append("column_mul needs a from 10 to 999.")
        if b is None or not 1 <= b <= 9:
            found.append("column_mul needs b from 1 to 9.")
        if mode == "split" and a is not None and a > 99:
            found.append("column_mul split is for a two-digit number.")
        if mode == "ones" and a is not None and not 10 <= a <= 99:
            found.append("column_mul ones is for a two-digit number.")
        return found

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        mode = str(beat.get("mode") or "column").strip()
        if mode not in _MUL_MODES:
            mode = "column"
        title = _MUL_TITLES[mode].get(code, _MUL_TITLES[mode]["en"])
        a = _as_int(beat.get("a")) or 0
        b = _as_int(beat.get("b")) or 0
        out: dict[str, Any] = {
            "title": title,
            "mode": mode,
            "a": a,
            "b": b,
            "product": 0,
            "headers": [],
            "width": 0,
            "places": [],
            "extra": [],
        }
        if self.problems(dict(beat, mode=mode, a=a, b=b)):
            return out
        plan = column_mul_plan(a, b)
        width = int(plan["width"])
        names = _MUL_HEADERS.get(code, _MUL_HEADERS["en"])
        out.update(plan)
        out["title"] = title
        out["mode"] = mode
        out["headers"] = [names[place] for place in range(width - 1, -1, -1)]
        return out

    def parameters(self, beat: dict) -> dict:
        return {
            "mode": str(beat.get("mode") or "").strip(),
            "a": _field_int(beat, "a"),
            "b": _field_int(beat, "b"),
        }


_DIV_MODES = ("share", "column", "check", "unfinished")
_DIV_HEADERS = {
    "en": ("O", "T", "H"),
    "zh": ("个", "十", "百"),
    "zh_hk": ("個", "十", "百"),
}
_DIV_TITLES = {
    "share": {"en": "Share tens and ones", "zh": "平分十和个", "zh_hk": "平分十和個"},
    "column": {"en": "From the highest place", "zh": "从最高位除起", "zh_hk": "由最高位除起"},
    "check": {"en": "Check the division", "zh": "验算", "zh_hk": "驗算"},
    "unfinished": {"en": "Not finished", "zh": "还没分完", "zh_hk": "未分完"},
}
_DIV_REMAINDER = {"en": "remainder", "zh": "余", "zh_hk": "餘"}
_DIV_LEFT = {
    "en": "{n} left",
    "zh": "剩{n}",
    "zh_hk": "剩{n}",
}
_DIV_EXCHANGE = {
    "en": "{n} become {m}",
    "zh": "{n}换成{m}",
    "zh_hk": "{n}換成{m}",
}
_DIV_ZERO = {
    "en": "Write 0",
    "zh": "写0",
    "zh_hk": "寫0",
}
_DIV_SHORT = {
    "en": "Not enough yet",
    "zh": "还不够分",
    "zh_hk": "仲未夠分",
}


def _div_place_digits(n: int) -> list[int]:
    text = str(int(n))
    return [int(ch) for ch in text]


def column_div_plan(a: int, b: int) -> dict[str, Any]:
    """Short division of ``a`` (10–999) by ``b`` (1–9), from the highest place.

    Each step is one dividend place, highest first. A leading place that is
    still smaller than the divisor writes no quotient digit. An interior
    place that cannot give one whole unit writes 0. A leftover at a place
    is exchanged into the next smaller place.
    """
    a = int(a)
    b = int(b)
    digits = _div_place_digits(a)
    width = len(digits)
    current = 0
    started = False
    steps: list[dict[str, Any]] = []
    written: dict[int, int | None] = {}
    for offset, digit in enumerate(digits):
        place = width - 1 - offset
        incoming = current
        current = current * 10 + digit
        if not started and current < b and place > 0:
            written[place] = None
            steps.append({
                "place": place,
                "digit": digit,
                "incoming": incoming,
                "current": current,
                "write": None,
                "share": 0,
                "left": current,
                "started": False,
            })
            continue
        started = True
        write = current // b
        left = current % b
        written[place] = write
        steps.append({
            "place": place,
            "digit": digit,
            "incoming": incoming,
            "current": current,
            "write": write,
            "share": write * b,
            "left": left,
            "started": True,
        })
        current = left
    quotient = a // b
    remainder = a % b
    share_ok = all(((a // 10 ** place) % 10) % b == 0 for place in range(width))
    return {
        "a": a,
        "b": b,
        "quotient": quotient,
        "remainder": remainder,
        "width": width,
        "steps": steps,
        "written": written,
        "product": b * quotient,
        "check": b * quotient + remainder,
        "share_ok": share_ok,
        "quot_digits": len(str(quotient)),
    }


def _div_share_ok(a: int, b: int) -> bool:
    width = len(str(int(a)))
    return all(((int(a) // 10 ** place) % 10) % int(b) == 0 for place in range(width))


class ColumnDiv(SceneKind):
    """Opt-in column division. ``share_groups`` stays the small counter picture.

    ``a`` is 10 to 999. ``b`` is 1 to 9. ``mode`` is ``share``, ``column``,
    ``check``, or ``unfinished``. ``share`` shares each place with no leftover
    and is a two-digit ``a``. ``column`` writes the quotient from the highest
    place, including an exchange, a zero place, and a remainder. ``check``
    multiplies the divisor by the quotient and adds the remainder.
    ``unfinished`` needs ``q`` and ``r`` whose total matches but whose
    remainder is not smaller than the divisor. Spoken lines are three for
    ``share``, ``check``, and ``unfinished``. ``column`` is the setup plus
    one line per written quotient digit.
    """

    name = "column_div"
    steps = 3

    def step_count(self, beat: dict) -> int:
        mode = str((beat or {}).get("mode") or "").strip()
        if mode == "column":
            a = _as_int((beat or {}).get("a"))
            b = _as_int((beat or {}).get("b"))
            if a is not None and b is not None and 10 <= a <= 999 and 1 <= b <= 9:
                return 1 + len(str(a // b))
            return 3
        return 3

    def problems(self, beat: dict) -> list[str]:
        found: list[str] = []
        mode = str(beat.get("mode") or "").strip()
        a = _as_int(beat.get("a"))
        b = _as_int(beat.get("b"))
        if mode not in _DIV_MODES:
            found.append("column_div mode must be share, column, check, or unfinished.")
        if a is None or not 10 <= a <= 999:
            found.append("column_div needs a from 10 to 999.")
        if b is None or not 1 <= b <= 9:
            found.append("column_div needs b from 1 to 9.")
        if mode == "share" and a is not None and not 10 <= a <= 99:
            found.append("column_div share is for a two-digit number.")
        if mode == "share" and a is not None and b is not None and 1 <= b <= 9 and not _div_share_ok(a, b):
            found.append("column_div share needs every place to divide with no leftover.")
        if mode == "unfinished":
            q = _as_int(beat.get("q"))
            r = _as_int(beat.get("r"))
            if q is None or q < 0 or r is None or r < 0:
                found.append("column_div unfinished needs q and r.")
            elif a is not None and b is not None and 1 <= b <= 9:
                if b * q + r != a:
                    found.append("column_div unfinished needs b times q plus r to equal a.")
                if r < b:
                    found.append("column_div unfinished needs a remainder that is not smaller than b.")
        return found

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        mode = str(beat.get("mode") or "column").strip()
        if mode not in _DIV_MODES:
            mode = "column"
        title = _DIV_TITLES[mode].get(code, _DIV_TITLES[mode]["en"])
        a = _as_int(beat.get("a")) or 0
        b = _as_int(beat.get("b")) or 0
        q = _as_int(beat.get("q"))
        r = _as_int(beat.get("r"))
        out: dict[str, Any] = {
            "title": title,
            "mode": mode,
            "a": a,
            "b": b,
            "q": 0 if q is None else q,
            "r": 0 if r is None else r,
            "quotient": 0,
            "remainder": 0,
            "headers": [],
            "width": 0,
            "steps": [],
            "notes": [],
            "remainder_word": _DIV_REMAINDER.get(code, _DIV_REMAINDER["en"]),
        }
        probe = dict(beat, mode=mode, a=a, b=b)
        if q is not None:
            probe["q"] = q
        if r is not None:
            probe["r"] = r
        if self.problems(probe):
            return out
        plan = column_div_plan(a, b)
        width = int(plan["width"])
        names = _DIV_HEADERS.get(code, _DIV_HEADERS["en"])
        notes: list[str] = []
        place_name = {
            2: {"en": "hundred", "zh": "百", "zh_hk": "百"},
            1: {"en": "ten", "zh": "十", "zh_hk": "十"},
            0: {"en": "one", "zh": "一", "zh_hk": "一"},
        }
        for step in plan["steps"]:
            if not step["started"]:
                notes.append(_DIV_SHORT.get(code, _DIV_SHORT["en"]))
                continue
            bits: list[str] = []
            if step["incoming"]:
                unit = place_name[step["place"] + 1][code]
                now = step["current"]
                incoming = int(step["incoming"])
                if code == "en":
                    unit_word = unit if incoming == 1 else unit + "s"
                    verb = "becomes" if incoming == 1 else "become"
                    bits.append(f"{incoming} {unit_word} {verb} {now}")
                else:
                    bits.append(_DIV_EXCHANGE[code].format(n=f"{incoming}{unit}", m=str(now)))
            if step["write"] == 0:
                bits.append(_DIV_ZERO.get(code, _DIV_ZERO["en"]))
            if step["left"] and step["place"] > 0:
                bits.append(_DIV_LEFT.get(code, _DIV_LEFT["en"]).format(n=step["left"]))
            joiner = ". " if code == "en" else "，"
            note = joiner.join(bits)
            if note and code == "en" and not note.endswith("."):
                note += "."
            notes.append(note)
        out.update(plan)
        out["title"] = title
        out["mode"] = mode
        out["q"] = 0 if q is None else q
        out["r"] = 0 if r is None else r
        out["headers"] = [names[place] for place in range(width - 1, -1, -1)]
        out["notes"] = notes
        out["remainder_word"] = _DIV_REMAINDER.get(code, _DIV_REMAINDER["en"])
        return out

    def parameters(self, beat: dict) -> dict:
        params: dict[str, Any] = {
            "mode": str(beat.get("mode") or "").strip(),
            "a": _field_int(beat, "a"),
            "b": _field_int(beat, "b"),
        }
        if params["mode"] == "unfinished":
            params["q"] = _field_int(beat, "q")
            params["r"] = _field_int(beat, "r")
        return params


_MIXED_MODES = ("brackets", "twins", "compare", "priority", "products")
_MIXED_TITLES = {
    "brackets": {"en": "Brackets first", "zh": "先算括号", "zh_hk": "先計括號"},
    "twins": {"en": "Two pairs of brackets", "zh": "两对括号", "zh_hk": "兩對括號"},
    "compare": {"en": "Brackets change the answer", "zh": "括号改变答案", "zh_hk": "括號改變答案"},
    "priority": {"en": "Multiply first", "zh": "先乘", "zh_hk": "先乘"},
    "products": {"en": "Both products first", "zh": "先求两个积", "zh_hk": "先求兩個積"},
}


def _mixed_op(raw) -> str:
    text = str(raw or "").strip().replace("−", "-").replace("–", "-").replace("*", "×").replace("x", "×")
    if text in {"+", "-", "×"}:
        return text
    return ""


def _mixed_apply(left: int, op: str, right: int) -> int | None:
    if op == "+":
        return left + right
    if op == "-":
        return left - right
    if op == "×":
        return left * right
    return None


def mixed_calc_plan(beat: dict) -> dict | None:
    """Evaluate one mixed calculation. None when the beat is not ready."""
    mode = str((beat or {}).get("mode") or "").strip()
    a = _as_int((beat or {}).get("a"))
    b = _as_int((beat or {}).get("b"))
    c = _as_int((beat or {}).get("c"))
    d = _as_int((beat or {}).get("d"))
    if mode == "brackets":
        inner = _mixed_op((beat or {}).get("inner") or "+")
        outer = _mixed_op((beat or {}).get("outer") or "×")
        group = str((beat or {}).get("group") or "left").strip() or "left"
        if None in (a, b, c) or inner not in {"+", "-"} or outer not in {"+", "-", "×"}:
            return None
        if group not in {"left", "right"}:
            return None
        if group == "left":
            mid = _mixed_apply(a, inner, b)
            if mid is None or mid < 0:
                return None
            total = _mixed_apply(mid, outer, c)
            tokens = ["(", str(a), inner, str(b), ")", outer, str(c)]
            collapsed = [str(mid), outer, str(c)]
        else:
            mid = _mixed_apply(b, inner, c)
            if mid is None or mid < 0:
                return None
            total = _mixed_apply(a, outer, mid)
            tokens = [str(a), outer, "(", str(b), inner, str(c), ")"]
            collapsed = [str(a), outer, str(mid)]
        if total is None or total < 0:
            return None
        return {
            "mode": mode,
            "tokens": tokens,
            "collapsed": collapsed,
            "mid": mid,
            "total": total,
            "group": group,
        }
    if mode == "twins":
        left = _mixed_op((beat or {}).get("left") or "+")
        right = _mixed_op((beat or {}).get("right") or "+")
        join = _mixed_op((beat or {}).get("join") or "×")
        if None in (a, b, c, d) or left not in {"+", "-"} or right not in {"+", "-"} or join not in {"+", "-", "×"}:
            return None
        first = _mixed_apply(a, left, b)
        second = _mixed_apply(c, right, d)
        if first is None or second is None or first < 0 or second < 0:
            return None
        total = _mixed_apply(first, join, second)
        if total is None or total < 0:
            return None
        return {
            "mode": mode,
            "tokens": ["(", str(a), left, str(b), ")", join, "(", str(c), right, str(d), ")"],
            "collapsed": [str(first), join, str(second)],
            "first": first,
            "second": second,
            "total": total,
        }
    if mode == "compare":
        if None in (a, b, c):
            return None
        product = b * c
        plain = a + product
        grouped_mid = a + b
        grouped = grouped_mid * c
        if min(a, b, c, product, plain, grouped_mid, grouped) < 0:
            return None
        return {
            "mode": mode,
            "plain": [str(a), "+", str(b), "×", str(c)],
            "plain_mid": [str(a), "+", str(product)],
            "plain_total": plain,
            "grouped": ["(", str(a), "+", str(b), ")", "×", str(c)],
            "grouped_mid": [str(grouped_mid), "×", str(c)],
            "grouped_total": grouped,
            "product": product,
            "sum": grouped_mid,
        }
    if mode == "priority":
        op = _mixed_op((beat or {}).get("op") or "+")
        if None in (a, b, c) or op not in {"+", "-"}:
            return None
        product = b * c
        total = _mixed_apply(a, op, product)
        if total is None or total < 0 or product < 0:
            return None
        return {
            "mode": mode,
            "tokens": [str(a), op, str(b), "×", str(c)],
            "collapsed": [str(a), op, str(product)],
            "product": product,
            "total": total,
            "op": op,
        }
    if mode == "products":
        op = _mixed_op((beat or {}).get("op") or "-")
        if None in (a, b, c, d) or op not in {"+", "-"}:
            return None
        first = a * b
        second = c * d
        total = _mixed_apply(first, op, second)
        if total is None or total < 0:
            return None
        return {
            "mode": mode,
            "tokens": [str(a), "×", str(b), op, str(c), "×", str(d)],
            "collapsed": [str(first), op, str(second)],
            "first": first,
            "second": second,
            "total": total,
            "op": op,
        }
    return None


class MixedCalc(SceneKind):
    """Step-by-step mixed calculations with brackets and multiply-first order.

    ``mode`` is ``brackets``, ``twins``, ``compare``, ``priority``, or
    ``products``. Three spoken lines. Brackets collapse the grouped amount
    first. Compare shows the same numbers with and without brackets.
    Priority multiplies before adding or subtracting, even when the product
    is on the right. Products finds both products before combining them.
    """

    name = "mixed_calc"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        found: list[str] = []
        mode = str(beat.get("mode") or "").strip()
        if mode not in _MIXED_MODES:
            found.append("mixed_calc mode must be brackets, twins, compare, priority, or products.")
            return found
        numbers = []
        keys = ("a", "b", "c", "d") if mode in {"twins", "products"} else ("a", "b", "c")
        for key in keys:
            number = _as_int(beat.get(key))
            if number is None or not 0 <= number <= 999:
                found.append(f"mixed_calc needs {key} from 0 to 999.")
            else:
                numbers.append(number)
        if mode == "brackets":
            inner = _mixed_op(beat.get("inner") or "+")
            outer = _mixed_op(beat.get("outer") or "×")
            group = str(beat.get("group") or "left").strip() or "left"
            if inner not in {"+", "-"}:
                found.append("mixed_calc brackets inner must be + or -.")
            if outer not in {"+", "-", "×"}:
                found.append("mixed_calc brackets outer must be +, -, or ×.")
            if group not in {"left", "right"}:
                found.append("mixed_calc brackets group must be left or right.")
        elif mode == "twins":
            if _mixed_op(beat.get("left") or "+") not in {"+", "-"}:
                found.append("mixed_calc twins left must be + or -.")
            if _mixed_op(beat.get("right") or "+") not in {"+", "-"}:
                found.append("mixed_calc twins right must be + or -.")
            if _mixed_op(beat.get("join") or "×") not in {"+", "-", "×"}:
                found.append("mixed_calc twins join must be +, -, or ×.")
        elif mode == "priority":
            if _mixed_op(beat.get("op") or "+") not in {"+", "-"}:
                found.append("mixed_calc priority op must be + or -.")
        elif mode == "products":
            if _mixed_op(beat.get("op") or "-") not in {"+", "-"}:
                found.append("mixed_calc products op must be + or -.")
        if found:
            return found
        plan = mixed_calc_plan(beat)
        if plan is None:
            found.append("mixed_calc keeps every intermediate result at 0 or more.")
            return found
        totals = [plan.get("total"), plan.get("plain_total"), plan.get("grouped_total"), plan.get("product"), plan.get("mid")]
        if any(value is not None and int(value) > 9999 for value in totals):
            found.append("mixed_calc keeps every result within 9999.")
        return found

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        mode = str(beat.get("mode") or "priority").strip()
        if mode not in _MIXED_MODES:
            mode = "priority"
        title = _MIXED_TITLES[mode].get(code, _MIXED_TITLES[mode]["en"])
        out = {"title": title, "mode": mode}
        for key in ("a", "b", "c", "d"):
            number = _as_int(beat.get(key))
            if number is not None:
                out[key] = number
        for key in ("inner", "outer", "group", "left", "right", "join", "op"):
            text = str(beat.get(key) or "").strip()
            if text:
                out[key] = _mixed_op(text) or text
        plan = mixed_calc_plan(beat) if not self.problems(beat) else None
        if plan is None:
            return out
        out.update(plan)
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        params: dict = {"mode": mode}
        for key in ("a", "b", "c", "d"):
            number = _as_int(beat.get(key))
            if number is not None:
                params[key] = number
        for key in ("inner", "outer", "group", "left", "right", "join", "op"):
            text = str(beat.get(key) or "").strip()
            if text:
                params[key] = _mixed_op(text) or text
        return params


