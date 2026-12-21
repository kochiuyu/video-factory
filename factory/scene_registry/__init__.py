"""Registry of parameterised animated scenes.

Drawing stays in the ``anim`` package and imports Manim only when a lesson renders.
This package checks the YAML and builds the on-screen label table. Importing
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

import types

from . import api
from . import core
from . import layout
from . import scenes_count
from . import scenes_direction
from . import scenes_groups
from . import scenes_lesson
from . import scenes_measure
from . import scenes_notes
from . import scenes_place
from . import scenes_shapes
from . import scenes_share

_MODULES = (
    core,
    scenes_count,
    scenes_lesson,
    layout,
    scenes_groups,
    scenes_place,
    scenes_share,
    scenes_shapes,
    scenes_measure,
    scenes_direction,
    scenes_notes,
    api,
)

# Late helpers such as note and chart cues are defined after takeaway pictures.
# Bind every registry name onto every submodule so those runtime lookups match
# the old single-module globals.
_NS = {}
# Reverse order so a later defining module wins over an earlier forward stub.
for _mod in reversed(_MODULES):
    for _key, _value in vars(_mod).items():
        if _key.startswith("__") or _key == "_pull" or _value is None or isinstance(_value, types.ModuleType):
            continue
        _NS.setdefault(_key, _value)
for _mod in _MODULES:
    for _key, _value in _NS.items():
        setattr(_mod, _key, _value)

_REGISTER = {name: _NS[name] for name in (
    "OneTen",
    "TenAndOnes",
    "MakeTen",
    "CountObjects",
    "NumberTrack",
    "OrdinalRow",
    "PairCounters",
    "PartWhole",
    "NumberBlocks",
    "EstimateGroup",
    "RowMatch",
    "PlaceSum",
    "ColumnCalc",
    "EqualGroups",
    "ShareGroups",
    "ShapeLine",
    "FlatShape",
    "ShapeJoin",
    "SolidShape",
    "SolidFaces",
    "ShapeAngle",
    "ShapePerp",
    "ShapeDistance",
    "ShapeCompass",
    "ObjectPlace",
    "MeasureLine",
    "CoinRow",
    "MoneyChange",
    "NoteValue",
    "DayTime",
    "Pictogram",
    "LessonHook",
    "LessonTakeaway",
)}

for _name in (
    "OneTen",
    "TenAndOnes",
    "MakeTen",
    "CountObjects",
    "NumberTrack",
    "OrdinalRow",
    "PairCounters",
    "PartWhole",
    "NumberBlocks",
    "EstimateGroup",
    "RowMatch",
    "PlaceSum",
    "ColumnCalc",
    "EqualGroups",
    "ShareGroups",
    "ShapeLine",
    "FlatShape",
    "ShapeJoin",
    "SolidShape",
    "SolidFaces",
    "ShapeAngle",
    "ShapePerp",
    "ShapeDistance",
    "ShapeCompass",
    "ObjectPlace",
    "MeasureLine",
    "CoinRow",
    "MoneyChange",
    "NoteValue",
    "DayTime",
    "Pictogram",
    "LessonHook",
    "LessonTakeaway",
):
    core.register(_REGISTER[_name]())

api.SCENES = tuple(core.REGISTRY)
api.STEP_COUNTS = {name: kind.steps for name, kind in core.REGISTRY.items()}
core.SCENES = api.SCENES
core.STEP_COUNTS = api.STEP_COUNTS

# Re-export the original module surface, including helpers imported by anim.
for _key, _value in _NS.items():
    globals()[_key] = _value
globals()["SCENES"] = api.SCENES
globals()["STEP_COUNTS"] = api.STEP_COUNTS
globals()["REGISTRY"] = core.REGISTRY
globals()["register"] = core.register
globals()["step_count"] = api.step_count
globals()["labels_for"] = api.labels_for
globals()["scene_spec"] = api.scene_spec
globals()["scene_problems"] = api.scene_problems

# Keep ``from scene_registry import REGISTRY`` bound to the live table.
REGISTRY = core.REGISTRY
SCENES = api.SCENES
STEP_COUNTS = api.STEP_COUNTS

# Drop loader internals so ``dir(scene_registry)`` stays the original surface.
for _name in (
    "_MODULES",
    "_NS",
    "_REGISTER",
    "_key",
    "_mod",
    "_name",
    "_value",
    "api",
    "types",
    "core",
    "layout",
    "scenes_count",
    "scenes_direction",
    "scenes_groups",
    "scenes_lesson",
    "scenes_measure",
    "scenes_notes",
    "scenes_place",
    "scenes_shapes",
    "scenes_share",
):
    globals().pop(_name, None)
globals().pop("_name", None)
