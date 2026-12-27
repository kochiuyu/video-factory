"""Lines, flat shapes, joins, solids, faces, and object place."""

from __future__ import annotations

from typing import Any

# Static imports for names ruff cannot see through _pull.
from .core import (
    SceneKind,
    _as_int,
    label_lang,
)


from . import core as _core
from . import scenes_count as _scenes_count
from . import scenes_lesson as _scenes_lesson
from . import layout as _layout
from . import scenes_groups as _scenes_groups
from . import scenes_place as _scenes_place
from . import scenes_share as _scenes_share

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


def _named(table: dict, key: Any, lang: str) -> str:
    code = label_lang(lang)
    row = table.get(key) or {}
    return row.get(code, row.get("en", ""))


def _quad_number(beat: dict, key: str, low: int, high: int) -> int | None:
    number = _as_int((beat or {}).get(key))
    if number is None or not low <= number <= high:
        return None
    return number


def _quad_sides(value: Any, name: str) -> tuple[list[int] | None, str]:
    if value is None:
        return [], ""
    if not isinstance(value, list):
        return None, f"flat_shape {name} must be a list of sides."
    found: list[int] = []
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


def _flat_quad_face(beat: dict, part: str) -> dict[str, Any]:
    turn = _as_int(beat.get("turn")) if beat.get("turn") not in (None, "") else 0
    face: dict[str, Any] = {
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
            face: dict[str, Any] = {"title": _shape_heading(beat, lang, titles[part])}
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
            kept: dict[str, Any] = {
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
        out: dict[str, Any] = {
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
        params: dict[str, Any] = {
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


def _face_flag(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes"}
    return False


def _face_part(value: Any) -> str:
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
    keys: list[str] = []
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
            found: list[str] = []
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
        cards: list[dict[str, Any]] = []
        for card in _face_cards(beat):
            family = str(card.get("family") or "").strip()
            item: dict[str, Any] = {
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


def _triangle_flag(beat: dict, key: str, default: bool) -> bool:
    if key not in (beat or {}) or beat.get(key) in (None, ""):
        return default
    return bool(beat.get(key))


class TriangleCheck(SceneKind):
    """Triangle inspection, three-strip closing, or a collinear lift.

    ``mode`` is ``check``, ``strips``, or ``collinear``. Leaving this scene
    off leaves ``parallel_quad``, ``flat_shape``, and every earlier scene
    unchanged.
    """

    name = "triangle_check"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        from triangle_draw import parse_kind, parse_lengths, parse_turn, resolve_check, lengths_feasible

        mode = str(beat.get("mode") or "").strip()
        if mode not in {"check", "strips", "collinear"}:
            return ["triangle_check mode must be check, strips, or collinear."]
        if mode == "check":
            kind = parse_kind(beat.get("kind"))
            lengths = parse_lengths(beat.get("lengths"))
            if kind is None and lengths is None:
                return ["triangle_check check needs a named kind or three feasible lengths."]
            if beat.get("kind") not in (None, "") and kind is None:
                return ["triangle_check kind must be equilateral, iso_right, right, isosceles, or scalene."]
            if beat.get("lengths") not in (None, "") and lengths is None:
                return ["triangle_check lengths must be three positive numbers."]
            if lengths is not None and not lengths_feasible(lengths):
                return ["triangle_check lengths must close a triangle."]
            if parse_turn(beat.get("turn")) is None:
                return ["triangle_check turn must be a quarter-turn 0 to 3, or a drawing angle."]
            if resolve_check(beat) is None:
                return ["triangle_check check could not place that triangle."]
            ask = str(beat.get("ask") or "").strip()
            if ask and ask not in {
                "iso", "isosceles", "equilateral", "scalene", "right",
                "iso_right", "isoRight", "any",
            }:
                return ["triangle_check ask must be isosceles, equilateral, scalene, right, iso_right, or any."]
            return []
        if mode == "strips":
            lengths = parse_lengths(beat.get("lengths"))
            if lengths is None:
                return ["triangle_check strips need three positive lengths."]
            return []
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        from triangle_draw import (
            NAME_WORDS,
            YES_WORDS,
            NO_WORDS,
            parse_lengths,
            resolve_check,
            strip_check_text,
            strip_plan,
        )

        code = label_lang(lang)
        mode = str(beat.get("mode") or "").strip()
        titles = {
            "check": {"en": "Check the triangle", "zh": "检查三角形", "zh_hk": "檢查三角形"},
            "strips": {"en": "Can the strips close?", "zh": "纸条能否围合？", "zh_hk": "紙條能否圍合？"},
            "collinear": {"en": "Three corners", "zh": "三个顶点", "zh_hk": "三個頂點"},
        }
        out: dict[str, Any] = {
            "title": _shape_heading(beat, lang, titles.get(mode) or titles["check"]),
            "mode": mode,
            "lang": code,
            "yes": YES_WORDS[code],
            "no": NO_WORDS[code],
        }
        if mode == "check":
            resolved = resolve_check(beat) or {}
            out["kind"] = resolved.get("kind") or str(beat.get("kind") or "")
            out["lengths"] = list(resolved.get("lengths") or [])
            out["turn"] = beat.get("turn") if beat.get("turn") not in (None, "") else 0
            out["reflect"] = bool(beat.get("reflect"))
            out["ticks"] = _triangle_flag(beat, "ticks", True)
            out["right_angle"] = _triangle_flag(beat, "right_angle", True)
            out["vertices"] = bool(beat.get("vertices"))
            out["reveal"] = bool(beat.get("reveal") or beat.get("badges") or beat.get("verdict") or beat.get("ask"))
            out["badges"] = bool(beat.get("badges") or beat.get("reveal"))
            out["verdict"] = bool(beat.get("verdict") or beat.get("ask"))
            out["ask"] = str(beat.get("ask") or "").strip()
            out["names"] = list(resolved.get("names") or [])
            out["name_words"] = [NAME_WORDS[name][code] for name in out["names"]]
            out["holds"] = resolved.get("holds")
        elif mode == "strips":
            lengths = parse_lengths(beat.get("lengths")) or (0.0, 0.0, 0.0)
            plan = strip_plan(lengths)
            out["lengths"] = list(lengths)
            out["outcome"] = plan["outcome"]
            out["check"] = strip_check_text(plan)
        return out

    def parameters(self, beat: dict) -> dict:
        face = self.labels(beat, "en")
        kept: dict[str, Any] = {"mode": face["mode"]}
        if face["mode"] == "check":
            if face.get("kind"):
                kept["kind"] = face["kind"]
            if face.get("lengths") and not face.get("kind"):
                kept["lengths"] = face["lengths"]
            turn = face.get("turn")
            if turn not in (None, "", 0, 0.0):
                kept["turn"] = turn
            if face.get("reflect"):
                kept["reflect"] = True
            if not face.get("ticks"):
                kept["ticks"] = False
            if not face.get("right_angle"):
                kept["right_angle"] = False
            if face.get("vertices"):
                kept["vertices"] = True
            if face.get("reveal"):
                kept["reveal"] = True
            if face.get("badges"):
                kept["badges"] = True
            if face.get("verdict"):
                kept["verdict"] = True
            if face.get("ask"):
                kept["ask"] = face["ask"]
        elif face["mode"] == "strips":
            kept["lengths"] = face.get("lengths")
        return kept

