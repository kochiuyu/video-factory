"""Angles, perpendiculars, distance, and the compass."""

from __future__ import annotations

from typing import Any

# Static imports for names ruff cannot see through _pull.
from .core import (
    SceneKind,
    _as_int,
    label_lang,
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
from . import scenes_measure as _scenes_measure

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
_pull(_scenes_measure)


def _angle_int(beat: dict, key: str, default: int | None = None) -> int | None:
    if key not in beat or beat.get(key) in (None, ""):
        return default
    return _as_int(beat.get(key))


def _angle_opening(value: Any, name: str) -> tuple[int | None, str]:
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
            found: list[str] = []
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
        out: dict[str, Any] = {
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
                length_raw: Any = out["length"]
                out["lengths"] = [int(_as_int(item) or length_raw) for item in lengths]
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
        kept: dict[str, Any] = {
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
        kept: dict[str, Any] = {"mode": face["mode"], "reference": face["reference"]}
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
        out: dict[str, Any] = {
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
        kept: dict[str, Any] = {"mode": face["mode"], "part": face["part"], "turn": face["turn"]}
        if face["mode"] == "map":
            kept["direction"] = face["direction"]
            if face["part"] == "start":
                kept["reverse"] = bool(face.get("reverse"))
        if face["mode"] == "rose" and face["part"] == "face":
            kept["facing"] = face["facing"]
        return kept


def _line_pair(beat: dict):
    from parallel_draw import parse_line_pair

    return parse_line_pair(beat or {})


def _quad_points(beat: dict):
    from parallel_draw import parse_quad

    return parse_quad((beat or {}).get("points"))


def _label_map(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    kept: dict[str, str] = {}
    for key, text in value.items():
        name = str(key or "").strip().upper()
        if name in {"AB", "BC", "CD", "DA"} and str(text or "").strip():
            kept[name] = str(text).strip()
    return kept


class ParallelQuad(SceneKind):
    """Parallel lines, a sliding set square, or a labelled quadrilateral.

    ``mode`` is ``lines``, ``slide``, or ``quad``. Leaving this scene off
    leaves ``shape_perp``, ``flat_shape``, and every earlier scene unchanged.
    """

    name = "parallel_quad"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode not in {"lines", "slide", "quad"}:
            return ["parallel_quad mode must be lines, slide, or quad."]
        if mode == "lines":
            if _line_pair(beat) is None:
                return ["parallel_quad lines need two segments of two endpoints."]
            return []
        if mode == "slide":
            slope = beat.get("slope")
            if slope not in (None, "", 0, 1, False, True):
                return ["parallel_quad slide slope must be 0 or 1."]
            return []
        if _quad_points(beat) is None:
            return ["parallel_quad quad needs four distinct vertex coordinates."]
        parallel = beat.get("parallel")
        if parallel not in (None, "", False, True, "both", "AB-CD", "BC-DA", "ab-cd", "bc-da"):
            if not (isinstance(parallel, list) and parallel):
                return ["parallel_quad parallel must be both, AB-CD, BC-DA, or a list of those pairs."]
        highlight = beat.get("highlight_pair")
        if highlight not in (None, "", "AB-CD", "BC-DA", "ab-cd", "bc-da"):
            return ["parallel_quad highlight_pair must be AB-CD or BC-DA."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        mode = str(beat.get("mode") or "").strip()
        titles = {
            "lines": {"en": "Parallel lines", "zh": "平行线", "zh_hk": "平行線"},
            "slide": {"en": "Draw a parallel line", "zh": "画平行线", "zh_hk": "畫平行線"},
            "quad": {"en": "Quadrilateral ABCD", "zh": "四边形ABCD", "zh_hk": "四邊形ABCD"},
        }
        notes = {
            "same_gap": {"en": "Same gap", "zh": "间距相同", "zh_hk": "間距相同"},
            "meet": {"en": "Meet", "zh": "相交", "zh_hk": "相交"},
            "fixed": {"en": "Fixed ruler", "zh": "固定直尺", "zh_hk": "固定直尺"},
        }
        out: dict[str, Any] = {
            "title": _shape_heading(beat, lang, titles.get(mode) or titles["lines"]),
            "mode": mode,
            "same_gap": notes["same_gap"][code],
            "meet": notes["meet"][code],
            "fixed": notes["fixed"][code],
        }
        if mode == "lines":
            pair = _line_pair(beat)
            if pair is not None:
                out["first"] = [list(pair[0][0]), list(pair[0][1])]
                out["second"] = [list(pair[1][0]), list(pair[1][1])]
            out["short"] = bool(beat.get("short", True))
        elif mode == "slide":
            out["slope"] = 1 if beat.get("slope") in (1, True, "1") else 0
        else:
            points = _quad_points(beat) or []
            out["points"] = [list(point) for point in points]
            out["parallel"] = beat.get("parallel") or ""
            out["ticks"] = bool(beat.get("ticks"))
            out["lengths"] = _label_map(beat.get("lengths"))
            out["reveal"] = _label_map(beat.get("reveal"))
            out["right_angles"] = bool(beat.get("right_angles"))
            out["highlight_pair"] = str(beat.get("highlight_pair") or "").strip()
        return out

    def parameters(self, beat: dict) -> dict:
        face = self.labels(beat, "en")
        kept: dict[str, Any] = {"mode": face["mode"]}
        if face["mode"] == "lines":
            kept["first"] = face.get("first")
            kept["second"] = face.get("second")
            kept["short"] = face.get("short")
        elif face["mode"] == "slide":
            kept["slope"] = face.get("slope")
        else:
            kept["points"] = face.get("points")
            if face.get("parallel"):
                kept["parallel"] = face["parallel"]
            if face.get("ticks"):
                kept["ticks"] = True
            if face.get("lengths"):
                kept["lengths"] = face["lengths"]
            if face.get("reveal"):
                kept["reveal"] = face["reveal"]
            if face.get("right_angles"):
                kept["right_angles"] = True
            if face.get("highlight_pair"):
                kept["highlight_pair"] = face["highlight_pair"]
        return kept

