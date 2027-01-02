"""Lesson hook, takeaway cues, and the takeaway scene."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

# Static imports for names ruff cannot see through _pull.
from .core import (
    SceneKind,
    _as_int,
    _copy,
    label_lang,
    ordinal_word,
    zh_cardinal,
)
from .scenes_count import (
    _part_bond_problems,
    _part_bonds,
    _part_pair,
    _part_pair_problems,
)

from . import core as _core
from . import scenes_count as _scenes_count

def _pull(mod: Any) -> None:
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith('__') or value is None:
            continue
        dest.setdefault(key, value)

_pull(_core)
_pull(_scenes_count)

# Bound by the package facade after every registry module is loaded.
_chart_counts: Callable[[Any], tuple[int, ...] | None] | None = None
_chart_cue_picture: Callable[[dict], tuple | None] | None = None
_copy_ints: Callable[[dict, dict[str, Any], tuple[str, ...]], None] | None = None
_note_cue: Callable[[dict], tuple | None] | None = None
_quad_number: Callable[[dict, str, int, int], int | None] | None = None
_quad_sides: Callable[[Any, str], tuple[list[int] | None, str]] | None = None


def _bound(fn: Any) -> Any:
    if fn is None:
        raise TypeError("'NoneType' object is not callable")
    return fn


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
    """P1 / 小一 unless the beat opts into P2 / 小二 or P3 / 小三.

    Omitting ``grade`` keeps the P1 tag, so existing lessons do not change.
    """
    grade = str((beat or {}).get("grade") or "").strip()
    if grade == "P3":
        return {"en": "P3", "zh": "小三", "zh_hk": "小三"}[label_lang(lang)]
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
        if grade and grade not in {"P1", "P2", "P3"}:
            return [f"lesson_hook grade must be P1, P2, or P3, not {grade!r}."]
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
            if _motif(beat) == "charts" and "counts" in beat and _bound(_chart_counts)(beat.get("counts")) is None:
                found.append("charts hook counts must be three integers from 0 to 6.")
            return found
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        out: dict[str, Any] = {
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
                counts = _bound(_chart_counts)(beat.get("counts"))
                if counts:
                    out["counts"] = list(counts)
        if beat.get("shown"):
            out["shown"] = True
        return out

    def parameters(self, beat: dict) -> dict:
        params: dict[str, Any] = {"motif": _motif(beat), "title": _title_line(beat, "en")}
        grade = str(beat.get("grade") or "").strip()
        # P1 stays out of the cache key. P2 and P3 opt in, so an older hook
        # keeps the key it already had.
        if grade in {"P2", "P3"}:
            params["grade"] = grade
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
                counts = _bound(_chart_counts)(beat.get("counts"))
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


def _span(value: Any, low: int, high: int) -> int | None:
    number = _as_int(value)
    if number is None or not low <= number <= high:
        return None
    return number


def _coin_values(raw: Any) -> tuple[int, ...] | None:
    if not isinstance(raw, list) or not raw:
        return None
    values: list[int] = []
    for item in raw:
        number = _as_int(item)
        if number is None or number not in _COIN_VALUES:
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
    if mode == "kmsections":
        count = _span(spec.get("n"), 10, 10)
        if spec.get("n") in (None, ""):
            return ("measure", "kmsections", 10)
        if count is None:
            return None
        return ("measure", "kmsections", count)
    if mode == "kmconvert":
        kilometres = _span(spec.get("k"), 1, 9)
        if kilometres is None:
            return None
        return ("measure", "kmconvert", kilometres)
    if mode == "kmcompare":
        left, right = _span(spec.get("a"), 1, 40), _span(spec.get("b"), 1, 40)
        context = str(spec.get("context") or "length").strip()
        # The cue itself uses kind: measure. tunnel, bridge, or route is optional.
        kind = str(spec.get("compare_kind") or "").strip()
        if left is None or right is None or context not in {"length", "distance"}:
            return None
        if kind and kind not in {"tunnel", "bridge", "route"}:
            return None
        if kind:
            return ("measure", "kmcompare", left, right, context, kind)
        return ("measure", "kmcompare", left, right, context)
    if mode == "mmzoom":
        centimetres = _span(spec.get("cm"), 1, 2)
        if centimetres is None:
            return None
        return ("measure", "mmzoom", centimetres)
    if mode == "mmstrip":
        start, end = spec.get("a"), _span(spec.get("b"), 1, 40)
        start_n = _as_int(start)
        if start_n is None or end is None or start_n < 0 or start_n >= end:
            return None
        return ("measure", "mmstrip", start_n, end)
    if mode == "mmdots":
        start, end = spec.get("a"), _span(spec.get("b"), 1, 40)
        start_n = _as_int(start)
        if start_n is None or end is None or start_n < 0 or start_n >= end:
            return None
        return ("measure", "mmdots", start_n, end)
    if mode == "mmcompound":
        centimetres, millimetres = _span(spec.get("cm"), 0, 9), _span(spec.get("mm"), 0, 9)
        if centimetres is None or millimetres is None or (centimetres == 0 and millimetres == 0):
            return None
        return ("measure", "mmcompound", centimetres, millimetres)
    if mode == "mmunits":
        number = _span(spec.get("n"), 1, 99)
        item = str(spec.get("item") or "").strip()
        unit_name = str(spec.get("unit") or "").strip()
        if number is None or item not in {"screw", "book", "room", "route"} or unit_name not in {"mm", "cm", "m", "km"}:
            return None
        return ("measure", "mmunits", number, item, unit_name)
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


def _day_pair(beat: dict, hour_key: str, minute_key: str) -> tuple[int, int] | None:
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
    if ask not in {"finish", "elapsed", "start"}:
        return ["day_time forward ask must be finish, elapsed, or start."]
    # Opt-in a.m./p.m. Omitting meridiem keeps every earlier forward lesson.
    if beat.get("meridiem") not in (None, ""):
        meridiem = str(beat.get("meridiem") or "").strip()
        if meridiem not in {"am", "pm"}:
            return ["day_time forward meridiem must be am or pm."]
    if beat.get("bridge") not in (None, "", False, True):
        return ["day_time forward bridge must be true or omitted."]
    if beat.get("bridge") and beat.get("meridiem") in (None, ""):
        return ["day_time forward bridge needs meridiem am or pm."]
    # Opt-in missing start. hour/minute are the finish. Earlier asks stay unchanged.
    if ask == "start":
        if beat.get("meridiem") in (None, ""):
            return ["day_time forward start needs meridiem am or pm."]
        finish_total = ((int(beat["hour"]) % 12) * 60) + int(minute)
        if int(beat["duration"]) > finish_total:
            return ["day_time forward start must stay on the same 12-hour face."]
    return []


_HOUR_PERIODS = {"am", "pm", "noon", "midnight"}


def _hour_period_ok(hour: Any, minute: Any, period: Any) -> bool:
    shown_hour = _span(hour, 1, 12)
    shown_minute = _as_int(minute)
    tag = str(period or "").strip()
    if shown_hour is None or shown_minute != 0 or tag not in _HOUR_PERIODS:
        return False
    if tag in {"noon", "midnight"}:
        return shown_hour == 12
    return True


def _hours_stamp_minutes(hour: int, minute: int, period: str) -> int:
    tag = str(period or "").strip()
    if tag == "midnight":
        return int(minute)
    if tag == "noon":
        return 12 * 60 + int(minute)
    if tag == "am":
        base = 0 if int(hour) == 12 else int(hour)
        return base * 60 + int(minute)
    base = 12 if int(hour) == 12 else int(hour) + 12
    return base * 60 + int(minute)


def _hours_time_problems(beat: dict) -> list[str]:
    """Opt-in whole-hour stories. Other day_time modes never reach this."""
    ask = str(beat.get("ask") or "").strip()
    if ask not in {"elapsed", "start", "finish"}:
        return ["day_time hours ask must be elapsed, start, or finish."]
    if not _hour_period_ok(beat.get("hour"), beat.get("minute"), beat.get("period")):
        return ["day_time hours needs a whole-hour start with period am, pm, noon, or midnight."]
    if not _hour_period_ok(beat.get("end_hour"), beat.get("end_minute"), beat.get("end_period")):
        return ["day_time hours needs a whole-hour finish with period am, pm, noon, or midnight."]
    duration = _span(beat.get("duration"), 1, 12)
    if duration is None:
        return ["day_time hours duration must be a whole number of hours from 1 to 12."]
    start_m = _hours_stamp_minutes(int(beat["hour"]), int(beat["minute"]), str(beat.get("period") or ""))
    end_m = _hours_stamp_minutes(int(beat["end_hour"]), int(beat["end_minute"]), str(beat.get("end_period") or ""))
    if end_m <= start_m:
        return ["day_time hours finish must be later than the start on the same day."]
    gap = end_m - start_m
    if gap % 60 != 0 or gap // 60 != duration:
        return ["day_time hours duration must match the whole hours from start to finish."]
    if beat.get("meridiem") not in (None, ""):
        return ["day_time hours uses period, not meridiem."]
    return []


def _seconds_time_problems(beat: dict) -> list[str]:
    """Opt-in second pictures. Other day_time modes never reach this."""
    part = str(beat.get("part") or "").strip()
    if part not in {"zero", "symbol", "minute"}:
        return ["day_time seconds part must be zero, symbol, or minute."]
    if beat.get("ticks") or beat.get("hour") not in (None, "") or beat.get("minute") not in (None, ""):
        return ["day_time seconds does not take a clock time."]
    return []


def _clock24_time_problems(beat: dict) -> list[str]:
    """Opt-in 24-hour pictures. Other day_time modes never reach this.

    Batch 18 parts are context, pairs, and to24. Batch 19 adds to12 and
    dayends. Cache keys stay ``{mode, part}`` unless a lesson also sets
    ``stage``.
    """
    part = str(beat.get("part") or "").strip()
    if part not in {"context", "pairs", "to24", "to12", "dayends"}:
        return ["day_time clock24 part must be context, pairs, to24, to12, or dayends."]
    stage = str(beat.get("stage") or "").strip()
    allowed = {
        "context": {"bare", "notice", "named", "ask", "compare"},
        "pairs": {"anatomy", "zeros", "midnight", "write05", "write07"},
        "to24": {"morning", "afternoon", "twelve", "writeam", "writepm"},
        "to12": {"afternoon", "morning", "twelve", "readam", "readpm"},
        "dayends": {"start", "end", "only2400", "writeend", "writestart"},
    }
    if stage and stage not in allowed[part]:
        return [f"day_time clock24 stage {stage} is not used by part {part}."]
    extra = (
        "ticks", "hour", "minute", "hand", "start", "steps", "year", "month", "day",
        "period", "face", "ask", "duration", "meridiem", "bridge", "a", "b",
    )
    for key in extra:
        if beat.get(key) not in (None, ""):
            return ["day_time clock24 does not take a clock time or another mode field."]
    return []


def _timing_time_problems(beat: dict) -> list[str]:
    """Opt-in real-timing pictures. Other day_time modes never reach this."""
    part = str(beat.get("part") or "").strip()
    if part not in {"fair", "estimate", "compare"}:
        return ["day_time timing part must be fair, estimate, or compare."]
    if part == "compare":
        if _span(beat.get("a"), 1, 999) is None or _span(beat.get("b"), 1, 999) is None:
            return ["day_time timing compare needs two recorded seconds from 1 to 999."]
        if int(beat["a"]) == int(beat["b"]):
            return ["day_time timing compare needs two different recorded seconds."]
        return []
    if beat.get("a") not in (None, "") or beat.get("b") not in (None, ""):
        return ["day_time timing a and b are only for compare."]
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


def _event_date_list(raw: Any, months: list[tuple[int, int]]) -> list[tuple[int, int, int]] | None:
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
    plan: dict[str, Any] = {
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
    params: dict[str, Any] = {"mode": mode}
    if mode == "digital":
        _bound(_copy_ints)(beat, params, ("hour", "minute"))
        if beat.get("pad"):
            params["pad"] = True
    elif mode == "order":
        params["part"] = str(beat.get("part") or "").strip()
        _bound(_copy_ints)(beat, params, ("a_hour", "a_minute", "b_hour", "b_minute", "mid_hour", "mid_minute"))
    elif mode == "records":
        _bound(_copy_ints)(beat, params, ("a", "b"))
    elif mode == "forward":
        params["ask"] = str(beat.get("ask") or "").strip()
        _bound(_copy_ints)(beat, params, ("hour", "minute", "duration"))
        meridiem = str(beat.get("meridiem") or "").strip()
        if meridiem:
            params["meridiem"] = meridiem
        if beat.get("bridge"):
            params["bridge"] = True
    elif mode == "hours":
        params["ask"] = str(beat.get("ask") or "").strip()
        params["period"] = str(beat.get("period") or "").strip()
        params["end_period"] = str(beat.get("end_period") or "").strip()
        _bound(_copy_ints)(beat, params, ("hour", "minute", "end_hour", "end_minute", "duration"))
    elif mode == "seconds":
        params["part"] = str(beat.get("part") or "").strip()
    elif mode == "clock24":
        params["part"] = str(beat.get("part") or "").strip()
        stage = str(beat.get("stage") or "").strip()
        if stage:
            params["stage"] = stage
    elif mode == "timing":
        params["part"] = str(beat.get("part") or "").strip()
        if params["part"] == "compare":
            _bound(_copy_ints)(beat, params, ("a", "b"))
    elif mode == "period":
        params["period"] = str(beat.get("period") or "").strip()
        params["face"] = str(beat.get("face") or "").strip()
        _bound(_copy_ints)(beat, params, ("hour", "minute"))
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
            _bound(_copy_ints)(beat, params, ("year",))
    return params


def _order_cue(spec: dict) -> tuple | None:
    part = str(spec.get("part") or "").strip()
    if _order_time_problems(spec):
        return None
    if part not in {"minutes", "hours"}:
        return None
    picture: tuple[Any, ...] = (
        "time", "order", part,
        int(spec["a_hour"]), int(spec["a_minute"]),
        int(spec["b_hour"]), int(spec["b_minute"]),
    )
    if spec.get("mid_hour") not in (None, "") or spec.get("mid_minute") not in (None, ""):
        picture = picture + (int(spec["mid_hour"]), int(spec["mid_minute"]))
    return picture


def _capacity_cue(spec: dict) -> tuple | None:
    """Opt-in takeaway picture for capacity_jug. Existing cues stay unchanged."""
    mode = str(spec.get("mode") or "").strip()
    if mode == "meaning":
        part = str(spec.get("part") or "").strip()
        if part == "shape":
            return ("capacity", "meaning", "shape")
        if part != "full":
            return None
        full_ml = _as_int(spec.get("full_ml"))
        now_ml = _as_int(spec.get("now_ml"))
        if full_ml is None or now_ml is None or not 1 <= full_ml <= 2000 or not 0 <= now_ml < full_ml:
            return None
        return ("capacity", "meaning", "full", full_ml, now_ml)
    if mode == "pour":
        outcome = str(spec.get("outcome") or "").strip()
        if outcome not in {"space", "equal", "leftover", "unfair"}:
            return None
        return ("capacity", "pour", outcome)
    if mode == "cups":
        a_cups = _as_int(spec.get("a_cups"))
        b_cups = _as_int(spec.get("b_cups"))
        same = spec.get("same")
        if a_cups is None or b_cups is None or not 1 <= a_cups <= 8 or not 1 <= b_cups <= 8:
            return None
        if same is not True and same is not False:
            return None
        return ("capacity", "cups", a_cups, b_cups, bool(same))
    if mode == "litres":
        part = str(spec.get("part") or "").strip()
        if part in {"symbol", "portions"}:
            return ("capacity", "litres", part)
        if part != "convert":
            return None
        litres = _as_int(spec.get("litres"))
        if litres is None or not 1 <= litres <= 9:
            return None
        return ("capacity", "litres", "convert", litres)
    if mode == "scale":
        part = str(spec.get("part") or "read").strip() or "read"
        if part not in {"eye", "read", "capacity"}:
            return None
        max_ml = _as_int(spec.get("max_ml"))
        step_ml = _as_int(spec.get("step_ml"))
        water_ml = _as_int(spec.get("water_ml"))
        if max_ml is None or step_ml is None or water_ml is None:
            return None
        if not 50 <= max_ml <= 2000 or step_ml < 1 or max_ml % step_ml != 0:
            return None
        steps = max_ml // step_ml
        if not 2 <= steps <= 20 or not 0 <= water_ml <= max_ml or water_ml % step_ml != 0:
            return None
        return ("capacity", "scale", part, max_ml, step_ml, water_ml)
    if mode == "records":
        part = str(spec.get("part") or "").strip()
        if part == "unit":
            return ("capacity", "records", "unit")
        if part != "mixed":
            return None
        litres = _as_int(spec.get("litres"))
        ml = _as_int(spec.get("ml"))
        if litres is None or ml is None or not 0 <= litres <= 9 or not 0 <= ml <= 999:
            return None
        if litres == 0 and ml == 0:
            return None
        return ("capacity", "records", "mixed", litres, ml)
    return None


def _weight_cue(spec: dict) -> tuple | None:
    """Opt-in takeaway picture for weight_scale. Existing cues stay unchanged."""
    mode = str(spec.get("mode") or "").strip()
    part = str(spec.get("part") or "").strip()
    if mode == "meaning":
        if part in {"hands", "size", "look"}:
            return ("weight", "meaning", part)
        if part != "compare":
            return None
        a_g = _as_int(spec.get("a_g"))
        b_g = _as_int(spec.get("b_g"))
        if a_g is None or b_g is None or not 1 <= a_g <= 999 or not 1 <= b_g <= 999:
            return None
        return ("weight", "meaning", "compare", a_g, b_g)
    if mode == "balance":
        if part in {"empty", "ready", "invalid"}:
            return ("weight", "balance", part)
        if part not in {"tilt", "equal", "swap"}:
            return None
        a = _as_int(spec.get("a"))
        b = _as_int(spec.get("b"))
        swapped = spec.get("swapped")
        if a is None or b is None or not 1 <= a <= 999 or not 1 <= b <= 999:
            return None
        if part == "equal" and a != b:
            return None
        if part in {"tilt", "swap"} and a == b:
            return None
        if swapped is not True and swapped is not False and swapped is not None:
            return None
        return ("weight", "balance", part, a, b, bool(swapped))
    if mode == "units":
        if part in {"choose", "note"}:
            return ("weight", "units", part)
        if part == "range":
            low = _as_int(spec.get("low"))
            high = _as_int(spec.get("high"))
            if low is None or high is None or not 1 <= low <= 8 or high != low + 1:
                return None
            return ("weight", "units", "range", low, high)
        if part not in {"same", "diff"}:
            return None
        a_units = _as_int(spec.get("a_units"))
        b_units = _as_int(spec.get("b_units"))
        if a_units is None or b_units is None or not 1 <= a_units <= 8 or not 1 <= b_units <= 8:
            return None
        return ("weight", "units", part, a_units, b_units, part == "same")
    if mode == "grams":
        if part in {"symbol", "equal", "tens", "examples"}:
            return ("weight", "grams", part)
        if part == "compare":
            a_kg = _as_int(spec.get("a_kg"))
            b_g = _as_int(spec.get("b_g"))
            if a_kg is None or b_g is None or not 1 <= a_kg <= 9 or not 1 <= b_g <= 999:
                return None
            return ("weight", "grams", "compare", a_kg, b_g)
        if part != "convert":
            return None
        kg = _as_int(spec.get("kg"))
        if kg is None or not 1 <= kg <= 9:
            return None
        return ("weight", "grams", "convert", kg)
    if mode == "scales":
        if part in {"choose", "zero", "ready", "units", "picture"}:
            return ("weight", "scales", part)
        if part not in {"interval", "read"}:
            return None
        step = _as_int(spec.get("step"))
        index = _as_int(spec.get("index"))
        maximum = _as_int(spec.get("max"))
        if step is None or index is None or maximum is None:
            return None
        if step < 1 or maximum != step * 10 or not 0 <= index <= 10:
            return None
        return ("weight", "scales", part, step, index, maximum)
    if mode == "records":
        if part in {"reference", "estimate", "unit"}:
            return ("weight", "records", part)
        if part != "mixed":
            return None
        kg = _as_int(spec.get("kg"))
        grams = _as_int(spec.get("g"))
        if kg is None or grams is None or not 0 <= kg <= 9 or not 0 <= grams <= 999:
            return None
        if kg == 0 and grams == 0:
            return None
        return ("weight", "records", "mixed", kg, grams)
    return None


def _bars_cue(spec: dict) -> tuple | None:
    """Opt-in takeaway picture for bar_chart. Pictogram chart cues stay unchanged."""
    from .scenes_notes import _BAR_MODES, _BAR_ORIENTS, _BAR_PARTS, _BAR_SCALES, _bar_values

    mode = str(spec.get("mode") or "").strip()
    part = str(spec.get("part") or "").strip()
    if mode not in _BAR_MODES or part not in _BAR_PARTS.get(mode, ()):
        return None
    if mode == "tally":
        from .scenes_notes import _bar_cards

        cards = _bar_cards(spec.get("cards"))
        if cards is None:
            return None
        return ("bars", mode, part, 1, "v", cards, 0)
    scale = _as_int(spec.get("scale"))
    orientation = str(spec.get("orientation") or "").strip()
    if scale not in _BAR_SCALES or orientation not in _BAR_ORIENTS:
        return None
    if mode == "one" and scale != 1:
        return None
    if mode == "scales" and scale not in {2, 5}:
        return None
    values = _bar_values(spec.get("values"), scale, multiples=mode not in {"compare", "build"})
    if values is None:
        return None
    focus = _as_int(spec.get("focus")) if "focus" in spec else 0
    if focus is None or focus not in {0, 1, 2}:
        return None
    cue: tuple = ("bars", mode, part, scale, orientation, values, focus)
    if mode == "compare" and "compare_to" in spec:
        other = _as_int(spec.get("compare_to"))
        if other is None or other not in {0, 1, 2}:
            return None
        cue = cue + (other,)
    if mode == "build" and part == "fit":
        largest = _as_int(spec.get("largest")) if "largest" in spec else max(values)
        cue = cue + (largest,)
    return cue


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
        picture: tuple[Any, ...] = (
            "time", "forward",
            int(spec["hour"]), int(spec["minute"]), int(spec["duration"]),
            str(spec.get("ask") or "").strip(),
        )
        meridiem = str(spec.get("meridiem") or "").strip()
        if meridiem:
            picture = picture + (meridiem,)
            if spec.get("bridge"):
                picture = picture + (True,)
        return picture
    if mode == "hours":
        if _hours_time_problems(spec):
            return None
        return (
            "time", "hours",
            str(spec.get("ask") or "").strip(),
            int(spec["hour"]), int(spec["minute"]), str(spec.get("period") or "").strip(),
            int(spec["end_hour"]), int(spec["end_minute"]), str(spec.get("end_period") or "").strip(),
            int(spec["duration"]),
        )
    if mode == "seconds":
        if _seconds_time_problems(spec):
            return None
        return ("time", "seconds", str(spec.get("part") or "").strip())
    if mode == "clock24":
        if _clock24_time_problems(spec):
            return None
        return ("time", "clock24", str(spec.get("part") or "").strip())
    if mode == "timing":
        if _timing_time_problems(spec):
            return None
        part = str(spec.get("part") or "").strip()
        if part == "compare":
            return ("time", "timing", "compare", int(spec["a"]), int(spec["b"]))
        return ("time", "timing", part)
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


def _five_parts(count: int) -> tuple[int, int, int, int, int]:
    """Ten-thousands, thousands, hundreds, tens, and ones of a number up to 99999."""
    ten_thousands, rem = divmod(int(count), 10000)
    thousands, rem = divmod(rem, 1000)
    hundreds, rem = divmod(rem, 100)
    tens, ones = divmod(rem, 10)
    return ten_thousands, thousands, hundreds, tens, ones


def _hop_step(beat: dict) -> int | None:
    """Ones hop when ``step`` is omitted. Hundreds hop when ``step`` is 100.

    Thousands hop when ``step`` is 1000. That step stays out of older hops.
    """
    raw = (beat or {}).get("step")
    if raw is None or raw == "":
        return 1
    return _as_int(raw)


def takeaway_cue_picture(spec: Any) -> tuple | None:
    """What one takeaway line draws. None means the cue is not a real picture.

    Callers must not substitute the track placeholder when this returns None.
    """
    if not isinstance(spec, dict):
        return None
    kind = str(spec.get("kind") or "").strip()
    if kind == "tens":
        count = _as_int(spec.get("count"))
        if count is None or not 0 <= count <= 99999:
            return None
        if count > 9999:
            # A five-digit cue is the five-place picture. The ten-thousand
            # exchange stays a full scene, so it is not a takeaway line.
            if spec.get("rows") or spec.get("exchange"):
                return None
            return ("five", *_five_parts(count))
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
        if not 0 <= left <= 99999 or not 0 <= right <= 99999:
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
            if number is None or not 0 <= number <= 99999:
                return None
            numbers.append(number)
        # Six chips on one row shrink to fit. split draws two rows of three
        # at the same chip size. Omit it and the row stays one line.
        if spec.get("split"):
            if len(numbers) != 6:
                return None
            return ("tiles", tuple(numbers), "split")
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
        return _bound(_note_cue)(spec)
    if kind == "time":
        return _time_cue(spec)
    if kind == "capacity":
        return _capacity_cue(spec)
    if kind == "weight":
        return _weight_cue(spec)
    if kind == "bars":
        return _bars_cue(spec)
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
        width = _bound(_quad_number)(spec, "w", 40, 220)
        height = _bound(_quad_number)(spec, "h", 40, 220)
        angle = _bound(_quad_number)(spec, "a", 20, 160)
        turn = _as_int(spec.get("turn")) if spec.get("turn") not in (None, "") else 0
        if width is None or height is None or angle is None or turn is None or not -180 <= turn <= 180:
            return None
        highlight, message = _bound(_quad_sides)(spec.get("highlight"), "highlight")
        if message:
            return None
        pair, message = _bound(_quad_sides)(spec.get("pair"), "pair")
        if message:
            return None
        mark = spec.get("mark", None)
        if mark not in (None, True, False):
            return None
        picture: tuple[Any, ...] = (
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
        return _bound(_chart_cue_picture)(spec)
    return None


def takeaway_cue_problems(beat: dict) -> list[str]:
    """Reject a cue list that is missing, the wrong length, or not a real picture."""
    raw = (beat or {}).get("cues")
    if raw is None:
        return []
    lines = 4 if str((beat or {}).get("s4_en") or "").strip() else 3
    if not isinstance(raw, list) or len(raw) != lines:
        return [f"lesson_takeaway cues must be one picture per spoken line ({lines})."]
    problems: list[str] = []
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
    pictures: list[tuple] = []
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
        out: dict[str, Any] = {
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
        params: dict[str, Any] = {"motif": _motif(beat)}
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

