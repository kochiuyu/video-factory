"""Measure, coins, and day-time scenes."""

from __future__ import annotations

from typing import Any

# Static imports for names ruff cannot see through _pull.
from .core import (
    SceneKind,
    _as_int,
    label_lang,
)
from .scenes_lesson import (
    _boundary_time_problems,
    _coin_values,
    _digital_time_problems,
    _event_mark_plan,
    _event_opted,
    _forward_time_problems,
    _halves_time_problems,
    _seconds_time_problems,
    _clock24_time_problems,
    _timing_time_problems,
    _hours_time_problems,
    _length_months,
    _length_time_problems,
    _opt_in_time_parameters,
    _order_time_problems,
    _period_time_problems,
    _records_time_problems,
    _span,
    day_part_words,
    minute_face_words,
)
from .scenes_shapes import _shape_heading


from . import core as _core
from . import scenes_count as _scenes_count
from . import scenes_lesson as _scenes_lesson
from . import layout as _layout
from . import scenes_groups as _scenes_groups
from . import scenes_place as _scenes_place
from . import scenes_share as _scenes_share
from . import scenes_shapes as _scenes_shapes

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
_pull(_scenes_place)
_pull(_scenes_share)
_pull(_scenes_shapes)


_LENGTH_ACTIONS = {"look", "align", "match", "width", "ends"}
_DISTANCE_ACTIONS = {"straight", "nearer", "route"}
_WEEKDAY_NAMES = {
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    "zh": ["一", "二", "三", "四", "五", "六", "日"],
    "zh_hk": ["一", "二", "三", "四", "五", "六", "日"],
}


def _unit_word(lang: str) -> str:
    return "cm" if label_lang(lang) == "en" else "厘米"


def _copy_ints(beat: dict, params: dict[str, Any], keys: tuple[str, ...]) -> None:
    for key in keys:
        value = _as_int(beat.get(key))
        if value is not None:
            params[key] = value


_KM_ACTIONS = {"sections", "convert", "compare"}
_MM_ACTIONS = {"zoom", "strip", "dots", "compound", "units"}
_KM_KINDS = {"tunnel", "bridge", "route"}
_MM_ITEMS = {"screw", "book", "room", "route"}
_MM_UNITS = {"mm", "cm", "m", "km"}


def _kilometre_problems(beat: dict, action: str) -> list[str]:
    """Opt-in kilometre pictures. Other measure modes never reach this."""
    if action not in _KM_ACTIONS:
        return ["measure_line kilometre action must be sections, convert, or compare."]
    if action == "sections" and beat.get("n") not in (None, "") and _span(beat.get("n"), 10, 10) is None:
        return ["measure_line kilometre sections n must be 10."]
    if action == "convert" and _span(beat.get("k"), 1, 9) is None:
        return ["measure_line kilometre convert k must be an integer from 1 to 9."]
    if action == "compare":
        left, right = _span(beat.get("a"), 1, 40), _span(beat.get("b"), 1, 40)
        if left is None or right is None:
            return ["measure_line kilometre compare a and b must be integers from 1 to 40."]
        context = str(beat.get("context") or "length").strip()
        if context not in {"length", "distance"}:
            return ["measure_line kilometre compare context must be length or distance."]
        kind = str(beat.get("kind") or "").strip()
        if kind and kind not in _KM_KINDS:
            return ["measure_line kilometre compare kind must be tunnel, bridge, or route."]
    return []


def _millimetre_problems(beat: dict, action: str) -> list[str]:
    """Opt-in millimetre pictures. Other measure modes never reach this."""
    if action not in _MM_ACTIONS:
        return ["measure_line millimetre action must be zoom, strip, dots, compound, or units."]
    if action == "zoom" and _span(beat.get("cm"), 1, 2) is None:
        return ["measure_line millimetre zoom cm must be 1 or 2."]
    if action in {"strip", "dots"}:
        start, end = _as_int(beat.get("a")), _span(beat.get("b"), 1, 40)
        if start is None or end is None or start < 0 or start >= end:
            return ["measure_line millimetre marks need a from 0 and b up to 40, with a before b."]
    if action == "compound":
        if _span(beat.get("cm"), 0, 9) is None or _span(beat.get("mm"), 0, 9) is None:
            return ["measure_line compound needs cm and mm from 0 to 9."]
        if int(beat.get("cm") or 0) == 0 and int(beat.get("mm") or 0) == 0:
            return ["measure_line compound needs a length greater than 0."]
    if action == "units":
        if _span(beat.get("n"), 1, 99) is None:
            return ["measure_line units n must be an integer from 1 to 99."]
        item = str(beat.get("item") or "").strip()
        unit = str(beat.get("unit") or "").strip()
        if item not in _MM_ITEMS:
            return ["measure_line units item must be screw, book, room, or route."]
        if unit not in _MM_UNITS:
            return ["measure_line units unit must be mm, cm, m, or km."]
    return []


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
    ``kilometre`` and ``millimetre`` are further opt-in modes. They stay out
    of the cache key until a lesson sets them.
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
        if mode == "kilometre":
            return _kilometre_problems(beat, action)
        if mode == "millimetre":
            return _millimetre_problems(beat, action)
        return ["measure_line mode must be length, distance, units, scale, reference, tools, metre, kilometre, or millimetre."]

    def labels(self, beat: dict, lang: str) -> dict:
        out: dict[str, Any] = {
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
        if out["mode"] == "kilometre":
            _copy_ints(beat, out, ("n", "k", "a", "b"))
            context = str(beat.get("context") or "").strip()
            if out["action"] == "compare":
                out["context"] = context or "length"
            elif context:
                out["context"] = context
            kind = str(beat.get("kind") or "").strip()
            if kind:
                out["kind"] = kind
        if out["mode"] == "millimetre":
            _copy_ints(beat, out, ("a", "b", "cm", "mm", "n"))
            item = str(beat.get("item") or "").strip()
            unit = str(beat.get("unit") or "").strip()
            if item:
                out["item"] = item
            if unit:
                out["unit"] = unit
        return out

    def parameters(self, beat: dict) -> dict:
        params: dict[str, Any] = {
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
        if params["mode"] == "kilometre":
            _copy_ints(beat, params, ("n", "k", "a", "b"))
            context = str(beat.get("context") or "").strip()
            if params["action"] == "compare":
                params["context"] = context or "length"
            elif context:
                params["context"] = context
            kind = str(beat.get("kind") or "").strip()
            if kind:
                params["kind"] = kind
        if params["mode"] == "millimetre":
            _copy_ints(beat, params, ("a", "b", "cm", "mm", "n"))
            item = str(beat.get("item") or "").strip()
            unit = str(beat.get("unit") or "").strip()
            if item:
                params["item"] = item
            if unit:
                params["unit"] = unit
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
        out: dict[str, Any] = {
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
        params: dict[str, Any] = {"part": part}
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

    ``seconds`` and ``timing`` are further opt-in modes. ``meridiem`` and
    ``bridge`` on ``forward`` stay out of the cache key unless a lesson sets
    them. ``ask: start`` on ``forward`` and ``mode: hours`` are further
    opt-ins. Existing clock, hop, week, month, calendar, digital, order,
    records, and forward pictures stay unchanged.

    ``clock24`` is a further opt-in mode. Batch 18 parts are ``context``,
    ``pairs``, and ``to24``. Batch 19 parts ``to12`` and ``dayends`` stay
    out of those earlier cache keys.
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
        if beat.get("meridiem") not in (None, "") and mode != "forward":
            return ["day_time meridiem is only for mode forward."]
        if beat.get("bridge") and mode != "forward":
            return ["day_time bridge is only for mode forward."]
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
        if mode == "seconds":
            return _seconds_time_problems(beat)
        if mode == "timing":
            return _timing_time_problems(beat)
        if mode == "hours":
            return _hours_time_problems(beat)
        if mode == "clock24":
            return _clock24_time_problems(beat)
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
        return ["day_time mode must be clock, hops, week, months, calendar, halves, period, boundary, length, seconds, timing, hours, or clock24."]

    def labels(self, beat: dict, lang: str) -> dict:
        import calendar as calendar_mod

        code = label_lang(lang)
        mode = str(beat.get("mode") or "").strip()
        out: dict[str, Any] = {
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
            year_raw: Any = out.get("year") or 0
            month_raw: Any = out.get("month") or 0
            year = int(year_raw)
            month = int(month_raw)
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
                meridiem = str(beat.get("meridiem") or "").strip()
                if meridiem:
                    out["meridiem"] = meridiem
                    if beat.get("bridge"):
                        out["bridge"] = True
        if mode in {"seconds", "timing"}:
            out["part"] = str(beat.get("part") or "").strip()
            if mode == "timing" and out["part"] == "compare":
                _copy_ints(beat, out, ("a", "b"))
        if mode == "hours":
            out.update(minute_face_words(code))
            out["ask"] = str(beat.get("ask") or "").strip()
            out["period"] = str(beat.get("period") or "").strip()
            out["end_period"] = str(beat.get("end_period") or "").strip()
            _copy_ints(beat, out, ("hour", "minute", "end_hour", "end_minute", "duration"))
        if mode == "clock24":
            out["part"] = str(beat.get("part") or "").strip()
            stage = str(beat.get("stage") or "").strip()
            if stage:
                out["stage"] = stage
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
        if mode in {"digital", "order", "records", "forward", "halves", "period", "boundary", "length", "seconds", "timing", "hours", "clock24"}:
            return _opt_in_time_parameters(beat, mode)
        params: dict[str, Any] = {"mode": mode}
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


_CAPACITY_MODES = {"meaning", "pour", "cups"}
_CAPACITY_PARTS = {"full", "shape"}
_CAPACITY_OUTCOMES = {"space", "equal", "leftover", "unfair"}
_LITRE_PARTS = {"symbol", "portions", "convert"}
_SCALE_PARTS = {"eye", "read", "capacity"}
_RECORD_PARTS = {"unit", "mixed"}


def _capacity_bool(value: Any) -> bool | None:
    if value is True or value is False:
        return bool(value)
    if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
        return value.strip().lower() == "true"
    return None


class CapacityJug(SceneKind):
    """Capacity meaning, fair pouring, or equal cupfuls.

    ``mode`` is ``meaning``, ``pour``, or ``cups``. Leaving this scene off
    leaves ``measure_line``, ``day_time``, and every earlier scene unchanged.
    ``litres``, ``scale``, and ``records`` are further opt-in modes. They
    stay out of the Batch 16 cache keys unless a lesson sets them.
    """

    name = "capacity_jug"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode == "litres":
            return _litres_capacity_problems(beat)
        if mode == "scale":
            return _scale_capacity_problems(beat)
        if mode == "records":
            return _records_capacity_problems(beat)
        if mode not in _CAPACITY_MODES:
            return ["capacity_jug mode must be meaning, pour, cups, litres, scale, or records."]
        if mode == "meaning":
            part = str(beat.get("part") or "").strip()
            if part not in _CAPACITY_PARTS:
                return ["capacity_jug meaning part must be full or shape."]
            if part == "full":
                full_ml = _as_int(beat.get("full_ml"))
                now_ml = _as_int(beat.get("now_ml"))
                if full_ml is None or now_ml is None or not 1 <= full_ml <= 2000:
                    return ["capacity_jug full needs full_ml from 1 to 2000 and now_ml below that."]
                if not 0 <= now_ml < full_ml:
                    return ["capacity_jug now_ml must be from 0 up to, but not including, full_ml."]
            return []
        if mode == "pour":
            outcome = str(beat.get("outcome") or "").strip()
            if outcome not in _CAPACITY_OUTCOMES:
                return ["capacity_jug pour outcome must be space, equal, leftover, or unfair."]
            return []
        a_cups = _as_int(beat.get("a_cups"))
        b_cups = _as_int(beat.get("b_cups"))
        same = _capacity_bool(beat.get("same"))
        if a_cups is None or b_cups is None or not 1 <= a_cups <= 8 or not 1 <= b_cups <= 8:
            return ["capacity_jug cups need a_cups and b_cups from 1 to 8."]
        if same is None:
            return ["capacity_jug cups need same: true or false."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        mode = str(beat.get("mode") or "").strip()
        titles = {
            "meaning": {"en": "How much can it hold?", "zh": "最多可盛多少？", "zh_hk": "最多可盛幾多呀？"},
            "pour": {"en": "Compare by pouring", "zh": "倒水直接比较", "zh_hk": "倒水直接比較"},
            "cups": {"en": "Measure with equal cupfuls", "zh": "用相同杯量度", "zh_hk": "用相同杯量度"},
            "litres": {"en": "Litres and millilitres", "zh": "升与毫升", "zh_hk": "升與毫升"},
            "scale": {"en": "Read, measure and compare", "zh": "读刻度、量度及比较", "zh_hk": "讀刻度、量度及比較"},
            "records": {"en": "Estimate, measure and record", "zh": "估计、量度及记录", "zh_hk": "估計、量度及記錄"},
        }
        out: dict[str, Any] = {
            "title": _shape_heading(beat, lang, titles.get(mode) or titles["meaning"]),
            "mode": mode,
            "lang": code,
        }
        if mode == "meaning":
            part = str(beat.get("part") or "").strip()
            out["part"] = part
            if part == "full":
                out["full_ml"] = _as_int(beat.get("full_ml")) or 400
                out["now_ml"] = _as_int(beat.get("now_ml")) or 0
        elif mode == "pour":
            out["outcome"] = str(beat.get("outcome") or "").strip()
        elif mode == "litres":
            part = str(beat.get("part") or "").strip()
            out["part"] = part
            if part == "convert":
                out["litres"] = _as_int(beat.get("litres")) or 1
        elif mode == "scale":
            part = str(beat.get("part") or "").strip()
            if part:
                out["part"] = part
            out["max_ml"] = _as_int(beat.get("max_ml")) or 200
            out["step_ml"] = _as_int(beat.get("step_ml")) or 20
            out["water_ml"] = _as_int(beat.get("water_ml")) or 0
        elif mode == "records":
            part = str(beat.get("part") or "").strip()
            out["part"] = part
            if part == "mixed":
                out["litres"] = _as_int(beat.get("litres")) or 0
                out["ml"] = _as_int(beat.get("ml")) or 0
        else:
            out["a_cups"] = _as_int(beat.get("a_cups")) or 0
            out["b_cups"] = _as_int(beat.get("b_cups")) or 0
            out["same"] = bool(_capacity_bool(beat.get("same")))
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        kept: dict[str, Any] = {"mode": mode}
        if mode == "meaning":
            part = str(beat.get("part") or "").strip()
            kept["part"] = part
            if part == "full":
                kept["full_ml"] = _as_int(beat.get("full_ml"))
                kept["now_ml"] = _as_int(beat.get("now_ml"))
            return kept
        if mode == "pour":
            kept["outcome"] = str(beat.get("outcome") or "").strip()
            return kept
        if mode == "cups":
            kept["a_cups"] = _as_int(beat.get("a_cups"))
            kept["b_cups"] = _as_int(beat.get("b_cups"))
            kept["same"] = bool(_capacity_bool(beat.get("same")))
            return kept
        if mode == "litres":
            part = str(beat.get("part") or "").strip()
            kept["part"] = part
            if part == "convert":
                kept["litres"] = _as_int(beat.get("litres"))
            return kept
        if mode == "scale":
            part = str(beat.get("part") or "").strip()
            if part:
                kept["part"] = part
            kept["max_ml"] = _as_int(beat.get("max_ml"))
            kept["step_ml"] = _as_int(beat.get("step_ml"))
            kept["water_ml"] = _as_int(beat.get("water_ml"))
            return kept
        if mode == "records":
            part = str(beat.get("part") or "").strip()
            kept["part"] = part
            if part == "mixed":
                kept["litres"] = _as_int(beat.get("litres"))
                kept["ml"] = _as_int(beat.get("ml"))
            return kept
        return kept


def _litres_capacity_problems(beat: dict) -> list[str]:
    """Opt-in litre pictures. Meaning, pour, and cups never reach this."""
    part = str(beat.get("part") or "").strip()
    if part not in _LITRE_PARTS:
        return ["capacity_jug litres part must be symbol, portions, or convert."]
    if part == "convert" and _span(beat.get("litres"), 1, 9) is None:
        return ["capacity_jug litres convert litres must be an integer from 1 to 9."]
    return []


def _scale_capacity_problems(beat: dict) -> list[str]:
    """Opt-in measuring-cup pictures. Meaning, pour, and cups never reach this."""
    part = str(beat.get("part") or "").strip()
    if part and part not in _SCALE_PARTS:
        return ["capacity_jug scale part must be eye, read, or capacity."]
    max_ml = _as_int(beat.get("max_ml"))
    step_ml = _as_int(beat.get("step_ml"))
    water_ml = _as_int(beat.get("water_ml"))
    if max_ml is None or step_ml is None or water_ml is None:
        return ["capacity_jug scale needs max_ml, step_ml, and water_ml."]
    if not 50 <= max_ml <= 2000 or step_ml < 1 or max_ml % step_ml != 0:
        return ["capacity_jug scale max_ml must be 50 to 2000 and divisible by step_ml."]
    steps = max_ml // step_ml
    if not 2 <= steps <= 20:
        return ["capacity_jug scale needs 2 to 20 equal intervals."]
    if not 0 <= water_ml <= max_ml or water_ml % step_ml != 0:
        return ["capacity_jug scale water_ml must sit on a mark from 0 to max_ml."]
    return []


def _records_capacity_problems(beat: dict) -> list[str]:
    """Opt-in estimate and record pictures. Meaning, pour, and cups never reach this."""
    part = str(beat.get("part") or "").strip()
    if part not in _RECORD_PARTS:
        return ["capacity_jug records part must be unit or mixed."]
    if part == "mixed":
        litres, ml = _as_int(beat.get("litres")), _as_int(beat.get("ml"))
        if litres is None or ml is None or not 0 <= litres <= 9 or not 0 <= ml <= 999:
            return ["capacity_jug mixed needs litres from 0 to 9 and ml from 0 to 999."]
        if litres == 0 and ml == 0:
            return ["capacity_jug mixed needs a capacity greater than 0."]
    return []


_WEIGHT_MODES = {"meaning", "balance", "units"}
_WEIGHT_MEANING_PARTS = {"hands", "size", "look", "compare"}
_WEIGHT_BALANCE_PARTS = {"empty", "ready", "tilt", "equal", "swap", "invalid"}
_WEIGHT_UNIT_PARTS = {"choose", "same", "diff", "range", "note"}
_WEIGHT_GRAM_PARTS = {"symbol", "equal", "tens", "examples", "compare", "convert"}
_WEIGHT_SCALES_PARTS = {"choose", "zero", "ready", "interval", "read", "units", "picture"}
_WEIGHT_RECORD_PARTS = {"reference", "estimate", "unit", "mixed"}


def _weight_bool(value: Any) -> bool | None:
    if value is True or value is False:
        return bool(value)
    if isinstance(value, str) and value.strip().lower() in {"true", "false"}:
        return value.strip().lower() == "true"
    return None


def _grams_weight_problems(beat: dict) -> list[str]:
    """Opt-in gram and kilogram pictures. Meaning, balance, and units never reach this."""
    part = str(beat.get("part") or "").strip()
    if part not in _WEIGHT_GRAM_PARTS:
        return ["weight_scale grams part must be symbol, equal, tens, examples, compare, or convert."]
    if part == "compare":
        a_kg = _as_int(beat.get("a_kg"))
        b_g = _as_int(beat.get("b_g"))
        if a_kg is None or b_g is None or not 1 <= a_kg <= 9 or not 1 <= b_g <= 999:
            return ["weight_scale grams compare needs a_kg from 1 to 9 and b_g from 1 to 999."]
    if part == "convert" and _span(beat.get("kg"), 1, 9) is None:
        return ["weight_scale grams convert kg must be an integer from 1 to 9."]
    return []


def _scales_weight_problems(beat: dict) -> list[str]:
    """Opt-in weighing-scale dial pictures. Earlier weight modes never reach this."""
    part = str(beat.get("part") or "").strip()
    if part not in _WEIGHT_SCALES_PARTS:
        return ["weight_scale scales part must be choose, zero, ready, interval, read, units, or picture."]
    if part in {"interval", "read"}:
        step = _as_int(beat.get("step"))
        index = _as_int(beat.get("index"))
        maximum = _as_int(beat.get("max"))
        if step is None or index is None or maximum is None:
            return ["weight_scale scales read needs step, index, and max."]
        if step < 1 or maximum != step * 10:
            return ["weight_scale scales max must equal ten equal intervals of step."]
        if not 0 <= index <= 10:
            return ["weight_scale scales index must be from 0 to 10."]
    return []


def _records_weight_problems(beat: dict) -> list[str]:
    """Opt-in estimate and record pictures. Earlier weight modes never reach this."""
    part = str(beat.get("part") or "").strip()
    if part not in _WEIGHT_RECORD_PARTS:
        return ["weight_scale records part must be reference, estimate, unit, or mixed."]
    if part == "mixed":
        kg, grams = _as_int(beat.get("kg")), _as_int(beat.get("g"))
        if kg is None or grams is None or not 0 <= kg <= 9 or not 0 <= grams <= 999:
            return ["weight_scale mixed needs kg from 0 to 9 and g from 0 to 999."]
        if kg == 0 and grams == 0:
            return ["weight_scale mixed needs a weight greater than 0."]
    return []


class WeightScale(SceneKind):
    """Weight meaning, beam-balance comparison, or equal-weight units.

    ``mode`` is ``meaning``, ``balance``, or ``units``. Leaving this scene off
    leaves ``capacity_jug``, ``measure_line``, and every earlier scene
    unchanged. Later grams, scales, and records modes can opt in without
    changing these cache keys.
    """

    name = "weight_scale"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode == "grams":
            return _grams_weight_problems(beat)
        if mode == "scales":
            return _scales_weight_problems(beat)
        if mode == "records":
            return _records_weight_problems(beat)
        if mode not in _WEIGHT_MODES:
            return ["weight_scale mode must be meaning, balance, units, grams, scales, or records."]
        part = str(beat.get("part") or "").strip()
        if mode == "meaning":
            if part not in _WEIGHT_MEANING_PARTS:
                return ["weight_scale meaning part must be hands, size, look, or compare."]
            if part == "compare":
                a_g = _as_int(beat.get("a_g"))
                b_g = _as_int(beat.get("b_g"))
                if a_g is None or b_g is None or not 1 <= a_g <= 999 or not 1 <= b_g <= 999:
                    return ["weight_scale compare needs a_g and b_g from 1 to 999."]
            return []
        if mode == "balance":
            if part not in _WEIGHT_BALANCE_PARTS:
                return ["weight_scale balance part must be empty, ready, tilt, equal, swap, or invalid."]
            if part in {"tilt", "equal", "swap"}:
                a = _as_int(beat.get("a"))
                b = _as_int(beat.get("b"))
                swapped = _weight_bool(beat.get("swapped"))
                if a is None or b is None or not 1 <= a <= 999 or not 1 <= b <= 999:
                    return ["weight_scale balance needs a and b from 1 to 999."]
                if part == "equal" and a != b:
                    return ["weight_scale equal needs a equal to b."]
                if part in {"tilt", "swap"} and a == b:
                    return ["weight_scale tilt and swap need a different from b."]
                if part == "swap" and swapped is not True:
                    return ["weight_scale swap needs swapped: true."]
                if part == "tilt" and swapped is True:
                    return ["weight_scale tilt needs swapped omitted or false."]
            return []
        if part not in _WEIGHT_UNIT_PARTS:
            return ["weight_scale units part must be choose, same, diff, range, or note."]
        if part in {"same", "diff"}:
            a_units = _as_int(beat.get("a_units"))
            b_units = _as_int(beat.get("b_units"))
            if a_units is None or b_units is None or not 1 <= a_units <= 8 or not 1 <= b_units <= 8:
                return ["weight_scale units need a_units and b_units from 1 to 8."]
        if part == "range":
            low = _as_int(beat.get("low"))
            high = _as_int(beat.get("high"))
            if low is None or high is None or not 1 <= low <= 8 or high != low + 1:
                return ["weight_scale range needs low from 1 to 8 and high one more than low."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        mode = str(beat.get("mode") or "").strip()
        titles = {
            "meaning": {"en": "Heavier and lighter", "zh": "较重与较轻", "zh_hk": "較重與較輕"},
            "balance": {"en": "Compare on a beam balance", "zh": "用天平直接比较", "zh_hk": "用天平直接比較"},
            "units": {"en": "Compare with equal-weight units", "zh": "用等重单位比较", "zh_hk": "用等重單位比較"},
            "grams": {"en": "Grams and kilograms", "zh": "克与公斤", "zh_hk": "克與公斤"},
            "scales": {"en": "Choose and read weighing scales", "zh": "选秤及读刻度", "zh_hk": "選秤及讀刻度"},
            "records": {"en": "Estimate, weigh and record", "zh": "估计、秤量及记录", "zh_hk": "估計、秤量及記錄"},
        }
        out: dict[str, Any] = {
            "title": _shape_heading(beat, lang, titles.get(mode) or titles["meaning"]),
            "mode": mode,
            "lang": code,
            "part": str(beat.get("part") or "").strip(),
        }
        if mode == "meaning" and out["part"] == "compare":
            out["a_g"] = _as_int(beat.get("a_g")) or 62
            out["b_g"] = _as_int(beat.get("b_g")) or 53
        elif mode == "balance" and out["part"] in {"tilt", "equal", "swap"}:
            out["a"] = _as_int(beat.get("a")) or 0
            out["b"] = _as_int(beat.get("b")) or 0
            out["swapped"] = bool(_weight_bool(beat.get("swapped")))
        elif mode == "units" and out["part"] in {"same", "diff"}:
            out["a_units"] = _as_int(beat.get("a_units")) or 0
            out["b_units"] = _as_int(beat.get("b_units")) or 0
        elif mode == "units" and out["part"] == "range":
            out["low"] = _as_int(beat.get("low")) or 4
            out["high"] = _as_int(beat.get("high")) or 5
        elif mode == "grams" and out["part"] == "compare":
            out["a_kg"] = _as_int(beat.get("a_kg")) or 2
            out["b_g"] = _as_int(beat.get("b_g")) or 900
        elif mode == "grams" and out["part"] == "convert":
            out["kg"] = _as_int(beat.get("kg")) or 2
        elif mode == "scales" and out["part"] in {"interval", "read"}:
            out["step"] = _as_int(beat.get("step")) or 20
            out["index"] = _as_int(beat.get("index")) or 1
            out["max"] = _as_int(beat.get("max")) or 200
        elif mode == "records" and out["part"] == "mixed":
            out["kg"] = _as_int(beat.get("kg")) or 0
            out["g"] = _as_int(beat.get("g")) or 0
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        kept: dict[str, Any] = {"mode": mode, "part": str(beat.get("part") or "").strip()}
        if mode == "meaning" and kept["part"] == "compare":
            kept["a_g"] = _as_int(beat.get("a_g"))
            kept["b_g"] = _as_int(beat.get("b_g"))
            return kept
        if mode == "balance" and kept["part"] in {"tilt", "equal", "swap"}:
            kept["a"] = _as_int(beat.get("a"))
            kept["b"] = _as_int(beat.get("b"))
            kept["swapped"] = bool(_weight_bool(beat.get("swapped")))
            return kept
        if mode == "units" and kept["part"] in {"same", "diff"}:
            kept["a_units"] = _as_int(beat.get("a_units"))
            kept["b_units"] = _as_int(beat.get("b_units"))
            return kept
        if mode == "units" and kept["part"] == "range":
            kept["low"] = _as_int(beat.get("low"))
            kept["high"] = _as_int(beat.get("high"))
            return kept
        if mode == "grams" and kept["part"] == "compare":
            kept["a_kg"] = _as_int(beat.get("a_kg"))
            kept["b_g"] = _as_int(beat.get("b_g"))
            return kept
        if mode == "grams" and kept["part"] == "convert":
            kept["kg"] = _as_int(beat.get("kg"))
            return kept
        if mode == "scales" and kept["part"] in {"interval", "read"}:
            kept["step"] = _as_int(beat.get("step"))
            kept["index"] = _as_int(beat.get("index"))
            kept["max"] = _as_int(beat.get("max"))
            return kept
        if mode == "records" and kept["part"] == "mixed":
            kept["kg"] = _as_int(beat.get("kg"))
            kept["g"] = _as_int(beat.get("g"))
            return kept
        return kept

