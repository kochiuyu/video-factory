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
from typing import Any

from scene_manifest import SCENE_NAMES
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
from . import scenes_svg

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
    scenes_svg,
    api,
)

# Late helpers such as note and chart cues are defined after takeaway pictures.
# Bind every registry name onto every submodule so those runtime lookups match
# the old single-module globals.
_NS: dict[str, Any] = {}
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
    "ColumnMul",
    "ColumnDiv",
    "MixedCalc",
    "FractionModel",
    "EqualGroups",
    "ShareGroups",
    "ShapeLine",
    "FlatShape",
    "ShapeJoin",
    "SolidShape",
    "SolidFaces",
    "ShapeAngle",
    "ShapePerp",
    "ParallelQuad",
    "TriangleCheck",
    "ShapeDistance",
    "ShapeCompass",
    "ObjectPlace",
    "MeasureLine",
    "CoinRow",
    "MoneyChange",
    "NoteValue",
    "DayTime",
    "CapacityJug",
    "WeightScale",
    "Pictogram",
    "BarChart",
    "LessonHook",
    "LessonTakeaway",
    "SvgReveal",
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
    "ColumnMul",
    "ColumnDiv",
    "MixedCalc",
    "FractionModel",
    "EqualGroups",
    "ShareGroups",
    "ShapeLine",
    "FlatShape",
    "ShapeJoin",
    "SolidShape",
    "SolidFaces",
    "ShapeAngle",
    "ShapePerp",
    "ParallelQuad",
    "TriangleCheck",
    "ShapeDistance",
    "ShapeCompass",
    "ObjectPlace",
    "MeasureLine",
    "CoinRow",
    "MoneyChange",
    "NoteValue",
    "DayTime",
    "CapacityJug",
    "WeightScale",
    "Pictogram",
    "BarChart",
    "LessonHook",
    "LessonTakeaway",
    "SvgReveal",
):
    core.register(_REGISTER[_name]())

api.SCENES = tuple(core.REGISTRY)
api.STEP_COUNTS = {name: kind.steps for name, kind in core.REGISTRY.items()}
core.SCENES = api.SCENES
core.STEP_COUNTS = api.STEP_COUNTS

if api.SCENES != SCENE_NAMES:
    raise RuntimeError(
        "scene_registry names drifted from scene_manifest.SCENE_NAMES: "
        f"{api.SCENES!r} != {SCENE_NAMES!r}"
    )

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
# Explicit assignments make the public surface visible to mypy. Runtime
# objects, REGISTRY / SCENES order, keys, and labels stay unchanged.
CoinRow = scenes_measure.CoinRow
ColumnCalc = scenes_place.ColumnCalc
ColumnDiv = scenes_place.ColumnDiv
ColumnMul = scenes_place.ColumnMul
MixedCalc = scenes_place.MixedCalc
FractionModel = scenes_count.FractionModel
CountObjects = scenes_count.CountObjects
DEFAULT_TRACK_CUES = scenes_lesson.DEFAULT_TRACK_CUES
CapacityJug = scenes_measure.CapacityJug
WeightScale = scenes_measure.WeightScale
DayTime = scenes_measure.DayTime
EqualGroups = scenes_share.EqualGroups
EstimateGroup = scenes_place.EstimateGroup
FlatShape = scenes_shapes.FlatShape
LessonHook = scenes_lesson.LessonHook
LessonTakeaway = scenes_lesson.LessonTakeaway
MakeTen = scenes_count.MakeTen
MeasureLine = scenes_measure.MeasureLine
MoneyChange = scenes_share.MoneyChange
NoteValue = scenes_notes.NoteValue
NumberBlocks = scenes_place.NumberBlocks
NumberTrack = scenes_count.NumberTrack
ObjectPlace = scenes_shapes.ObjectPlace
OneTen = scenes_count.OneTen
OrdinalRow = scenes_count.OrdinalRow
PairCounters = scenes_count.PairCounters
PartWhole = scenes_count.PartWhole
Pictogram = scenes_notes.Pictogram
BarChart = scenes_notes.BarChart
PlaceSum = scenes_place.PlaceSum
REGISTRY = api.REGISTRY
RowMatch = scenes_place.RowMatch
SCENES = api.SCENES
STEP_COUNTS = api.STEP_COUNTS
SceneKind = scenes_notes.SceneKind
ShapeAngle = scenes_direction.ShapeAngle
ShapeCompass = scenes_direction.ShapeCompass
ShapeDistance = scenes_direction.ShapeDistance
ShapeJoin = scenes_shapes.ShapeJoin
ShapeLine = scenes_shapes.ShapeLine
ShapePerp = scenes_direction.ShapePerp
ParallelQuad = scenes_direction.ParallelQuad
TriangleCheck = scenes_shapes.TriangleCheck
ShareGroups = scenes_share.ShareGroups
SolidFaces = scenes_shapes.SolidFaces
SolidShape = scenes_shapes.SolidShape
SvgReveal = scenes_svg.SvgReveal
TenAndOnes = scenes_count.TenAndOnes
_ARRAY_ACTIONS = scenes_groups._ARRAY_ACTIONS
_CHAIN_SIGNS = scenes_place._CHAIN_SIGNS
_CHAIN_TAGS = scenes_place._CHAIN_TAGS
_CHART_ALSO = scenes_notes._CHART_ALSO
_CHART_CUE_PARTS = scenes_notes._CHART_CUE_PARTS
_CHART_PARTS = scenes_notes._CHART_PARTS
_CJK_NUMBER = layout._CJK_NUMBER
_COIN_VALUES = scenes_notes._COIN_VALUES
_COLUMN_HEADERS = scenes_place._COLUMN_HEADERS
_COLUMN_LEADS = scenes_place._COLUMN_LEADS
_COLUMN_OPS = scenes_place._COLUMN_OPS
_COLUMN_PLACE_HEADERS = scenes_place._COLUMN_PLACE_HEADERS
_COLUMN_STILL = scenes_place._COLUMN_STILL
_COLUMN_TITLES = scenes_place._COLUMN_TITLES
_DISTANCE_ACTIONS = scenes_measure._DISTANCE_ACTIONS
_EN_NUMBER = layout._EN_NUMBER
_EQUAL_MODES = scenes_groups._EQUAL_MODES
_ESTIMATE_PARTS = scenes_place._ESTIMATE_PARTS
_ESTIMATE_REFERENCES = scenes_place._ESTIMATE_REFERENCES
_ESTIMATE_REF_PARTS = scenes_place._ESTIMATE_REF_PARTS
_EVENT_ANSWERS = scenes_lesson._EVENT_ANSWERS
_EVENT_KEYS = scenes_lesson._EVENT_KEYS
_FACE_BASE = scenes_shapes._FACE_BASE
_FACE_FAMILIES = scenes_shapes._FACE_FAMILIES
_FACE_NOUN = scenes_shapes._FACE_NOUN
_FACE_ROUND = scenes_shapes._FACE_ROUND
_FACE_TAGS = scenes_shapes._FACE_TAGS
_FACE_VIEW = scenes_shapes._FACE_VIEW
_FACT_ACTIONS = scenes_groups._FACT_ACTIONS
_FLAT_KINDS = scenes_shapes._FLAT_KINDS
_FLAT_NAMES = scenes_shapes._FLAT_NAMES
_FLAT_PARTS = scenes_shapes._FLAT_PARTS
_FOCUS_TITLES = scenes_place._FOCUS_TITLES
_HOOK_DEFAULT = scenes_lesson._HOOK_DEFAULT
_HOOK_KINDS = scenes_lesson._HOOK_KINDS
_JOIN_RESULTS = scenes_shapes._JOIN_RESULTS
_LENGTH_ACTIONS = scenes_measure._LENGTH_ACTIONS
_LINE_PARTS = scenes_shapes._LINE_PARTS
_LINE_WORDS = scenes_shapes._LINE_WORDS
_LINK_STORIES = scenes_shapes._LINK_STORIES
_MEASURE_MODES = scenes_lesson._MEASURE_MODES
_MONEY_EXCHANGE = scenes_share._MONEY_EXCHANGE
_MONEY_PARTS = scenes_share._MONEY_PARTS
_MONEY_ROLE = scenes_share._MONEY_ROLE
_MONEY_TITLES = scenes_share._MONEY_TITLES
_MONEY_UNIT = scenes_share._MONEY_UNIT
_MOTIFS = scenes_lesson._MOTIFS
_NOTE_CENTS = scenes_notes._NOTE_CENTS
_NOTE_ITEMS = scenes_notes._NOTE_ITEMS
_NOTE_PRICES = scenes_notes._NOTE_PRICES
_NOTE_VALUES = scenes_notes._NOTE_VALUES
_OBJECT_KINDS = scenes_shapes._OBJECT_KINDS
_OBJECT_NAMES = scenes_shapes._OBJECT_NAMES
_PLACE_GROUP_SIZES = scenes_place._PLACE_GROUP_SIZES
_PLACE_LAYOUTS = scenes_shapes._PLACE_LAYOUTS
_PLACE_NAMES = scenes_place._PLACE_NAMES
_ROSE_LETTERS = scenes_direction._ROSE_LETTERS
_ROSE_NAMES = scenes_direction._ROSE_NAMES
_ROW_PARTS = scenes_place._ROW_PARTS
_SENTENCE_ACTIONS = scenes_groups._SENTENCE_ACTIONS
_SHARE_ASIDE = scenes_share._SHARE_ASIDE
_SHARE_MODES = scenes_share._SHARE_MODES
_SHARE_PARTS = scenes_share._SHARE_PARTS
_SHARE_READS = scenes_share._SHARE_READS
_SHARE_REM = scenes_share._SHARE_REM
_SHARE_ROLES = scenes_share._SHARE_ROLES
_SHARE_STORIES = scenes_share._SHARE_STORIES
_SHARE_TITLES = scenes_share._SHARE_TITLES
_SOLID_KINDS = scenes_shapes._SOLID_KINDS
_SOLID_NAMES = scenes_shapes._SOLID_NAMES
_SPLIT_OPS = scenes_groups._SPLIT_OPS
_TABLE_ACTIONS = scenes_groups._TABLE_ACTIONS
_WEEKDAY_NAMES = scenes_measure._WEEKDAY_NAMES
_ZERO_ACTIONS = scenes_groups._ZERO_ACTIONS
_ZERO_NOTE = scenes_place._ZERO_NOTE
_angle_int = scenes_direction._angle_int
_angle_opening = scenes_direction._angle_opening
_as_int = scenes_notes._as_int
_beat_line = scenes_lesson._beat_line
_block_values = scenes_place._block_values
_boundary_time_problems = scenes_measure._boundary_time_problems
_chain_signs = scenes_place._chain_signs
_chart_counts = scenes_notes._chart_counts
_chart_cue_picture = scenes_notes._chart_cue_picture
_chart_tie = scenes_notes._chart_tie
_coin_cue = scenes_lesson._coin_cue
_coin_values = scenes_notes._coin_values
_column_heads = scenes_place._column_heads
_column_hold = scenes_place._column_hold
_column_lead = scenes_place._column_lead
_column_pace = scenes_place._column_pace
_column_trio = scenes_place._column_trio
_column_values = scenes_place._column_values
_column_width = scenes_place._column_width
_copy = scenes_place._copy
_copy_ints = scenes_measure._copy_ints
_count_word = scenes_share._count_word
_day_minutes = scenes_lesson._day_minutes
_day_pair = scenes_lesson._day_pair
_digital_time_problems = scenes_measure._digital_time_problems
_equal_counts = scenes_groups._equal_counts
_equal_phrase = scenes_share._equal_phrase
_equal_text = scenes_share._equal_text
_estimate_totals = scenes_place._estimate_totals
_event_consecutive = scenes_lesson._event_consecutive
_event_date_list = scenes_lesson._event_date_list
_event_mark_plan = scenes_measure._event_mark_plan
_event_opted = scenes_measure._event_opted
_face_card_problems = scenes_shapes._face_card_problems
_face_card_spec = scenes_shapes._face_card_spec
_face_cards = scenes_shapes._face_cards
_face_flag = scenes_shapes._face_flag
_face_name = scenes_shapes._face_name
_face_part = scenes_shapes._face_part
_face_show = scenes_shapes._face_show
_filled = api._filled
_flat_quad_face = scenes_shapes._flat_quad_face
_flat_quad_problems = scenes_shapes._flat_quad_problems
_forward_time_problems = scenes_measure._forward_time_problems
_four_also = scenes_place._four_also
_four_parts = scenes_lesson._four_parts
_halves_time_problems = scenes_measure._halves_time_problems
_helpful_join = scenes_place._helpful_join
_hook_grade = scenes_lesson._hook_grade
_hook_kind = scenes_lesson._hook_kind
_hook_kind_problems = scenes_lesson._hook_kind_problems
_hop_step = scenes_place._hop_step
_length_months = scenes_measure._length_months
_length_time_problems = scenes_measure._length_time_problems
_measure_cue = scenes_lesson._measure_cue
_metre_problems = scenes_measure._metre_problems
_kilometre_problems = scenes_measure._kilometre_problems
_millimetre_problems = scenes_measure._millimetre_problems
_money_add = scenes_share._money_add
_money_hop_tag = scenes_share._money_hop_tag
_money_line = scenes_share._money_line
_money_pair = scenes_share._money_pair
_money_pieces = scenes_notes._money_pieces
_money_value = scenes_share._money_value
_motif = layout._motif
_named = scenes_shapes._named
_note_cue = scenes_notes._note_cue
_note_dollars = scenes_notes._note_dollars
_note_values = scenes_notes._note_values
_one_dollar_rename = scenes_share._one_dollar_rename
_opt_flag = scenes_direction._opt_flag
_opt_in_time_parameters = scenes_measure._opt_in_time_parameters
_order_cue = scenes_lesson._order_cue
_order_time_problems = scenes_measure._order_time_problems
_ordinal_pair = scenes_lesson._ordinal_pair
_ordinal_pair_problems = scenes_lesson._ordinal_pair_problems
_pair_also = scenes_lesson._pair_also
_pair_also_problems = scenes_lesson._pair_also_problems
_pair_n = scenes_lesson._pair_n
_pair_n_problems = scenes_lesson._pair_n_problems
_part_bond_problems = scenes_lesson._part_bond_problems
_part_bonds = scenes_lesson._part_bonds
_part_pair = scenes_groups._part_pair
_part_pair_problems = layout._part_pair_problems
_part_word = scenes_count._part_word
_period_time_problems = scenes_measure._period_time_problems
_piece_cents = scenes_notes._piece_cents
_place_values = scenes_place._place_values
_product_tokens = scenes_groups._product_tokens
_quad_number = scenes_shapes._quad_number
_quad_sides = scenes_shapes._quad_sides
_quarter = scenes_direction._quarter
_records_time_problems = scenes_measure._records_time_problems
_round_power = scenes_place._round_power
_shape_heading = scenes_notes._shape_heading
_share_count_label = scenes_share._share_count_label
_share_eq_lines = scenes_share._share_eq_lines
_share_motion = scenes_share._share_motion
_share_part_fit = scenes_share._share_part_fit
_share_plain_problems = scenes_share._share_plain_problems
_share_quot = scenes_share._share_quot
_share_read_labels = scenes_share._share_read_labels
_share_read_problems = scenes_share._share_read_problems
_share_sentence = scenes_share._share_sentence
_span = scenes_measure._span
_split_plan = scenes_groups._split_plan
_split_problems = scenes_groups._split_problems
_spoken_number = layout._spoken_number
_sum_tokens = scenes_share._sum_tokens
_table_cells = scenes_groups._table_cells
_table_problems = scenes_groups._table_problems
_time_cue = scenes_lesson._time_cue
_times_tokens = scenes_share._times_tokens
_title_line = scenes_lesson._title_line
_unit_word = scenes_measure._unit_word
_zero_problems = scenes_groups._zero_problems
chain_plan = scenes_place.chain_plan
column_calc_plan = scenes_place.column_calc_plan
column_div_plan = scenes_place.column_div_plan
column_mul_plan = scenes_place.column_mul_plan
column_hop_script = scenes_place.column_hop_script
mixed_calc_plan = scenes_place.mixed_calc_plan
fraction_model_plan = scenes_count.fraction_model_plan
count_event = scenes_groups.count_event
count_marks = scenes_groups.count_marks
crosses_ten = scenes_count.crosses_ten
day_part_words = scenes_measure.day_part_words
en_ordinal = core.en_ordinal
equal_groups_counts = scenes_groups.equal_groups_counts
equal_groups_moves = scenes_groups.equal_groups_moves
equal_groups_plan = scenes_share.equal_groups_plan
equal_groups_problems = scenes_share.equal_groups_problems
group_columns = layout.group_columns
label_lang = api.label_lang
labels_for = api.labels_for
messy_spots = scenes_place.messy_spots
minute_face_words = scenes_measure.minute_face_words
money_change_plan = scenes_share.money_change_plan
note_words = scenes_notes.note_words
ordinal_columns = layout.ordinal_columns
ordinal_visits = layout.ordinal_visits
ordinal_word = scenes_lesson.ordinal_word
register = core.register
removal_marks = scenes_groups.removal_marks
scene_problems = api.scene_problems
scene_spec = api.scene_spec
schedule_marks = scenes_groups.schedule_marks
share_groups_plan = scenes_share.share_groups_plan
step_count = api.step_count
takeaway_cue_list = scenes_lesson.takeaway_cue_list
takeaway_cue_picture = scenes_lesson.takeaway_cue_picture
takeaway_cue_problems = scenes_lesson.takeaway_cue_problems
track_columns = layout.track_columns
track_slots = layout.track_slots
zh_cardinal = scenes_lesson.zh_cardinal
zh_ordinal = core.zh_ordinal

__all__ = [
    "CoinRow",
    "ColumnCalc",
    "ColumnMul",
    "CountObjects",
    "DEFAULT_TRACK_CUES",
    "DayTime",
    "EqualGroups",
    "EstimateGroup",
    "FlatShape",
    "LessonHook",
    "LessonTakeaway",
    "MakeTen",
    "MeasureLine",
    "MoneyChange",
    "NoteValue",
    "NumberBlocks",
    "NumberTrack",
    "ObjectPlace",
    "OneTen",
    "OrdinalRow",
    "PairCounters",
    "ParallelQuad",
    "TriangleCheck",
    "PartWhole",
    "BarChart",
    "Pictogram",
    "PlaceSum",
    "REGISTRY",
    "RowMatch",
    "SCENES",
    "STEP_COUNTS",
    "SceneKind",
    "ShapeAngle",
    "ShapeCompass",
    "ShapeDistance",
    "ShapeJoin",
    "ShapeLine",
    "ShapePerp",
    "ShareGroups",
    "SolidFaces",
    "SolidShape",
    "SvgReveal",
    "TenAndOnes",
    "_ARRAY_ACTIONS",
    "_CHAIN_SIGNS",
    "_CHAIN_TAGS",
    "_CHART_ALSO",
    "_CHART_CUE_PARTS",
    "_CHART_PARTS",
    "_CJK_NUMBER",
    "_COIN_VALUES",
    "_COLUMN_HEADERS",
    "_COLUMN_LEADS",
    "_COLUMN_OPS",
    "_COLUMN_PLACE_HEADERS",
    "_COLUMN_STILL",
    "_COLUMN_TITLES",
    "_DISTANCE_ACTIONS",
    "_EN_NUMBER",
    "_EQUAL_MODES",
    "_ESTIMATE_PARTS",
    "_ESTIMATE_REFERENCES",
    "_ESTIMATE_REF_PARTS",
    "_EVENT_ANSWERS",
    "_EVENT_KEYS",
    "_FACE_BASE",
    "_FACE_FAMILIES",
    "_FACE_NOUN",
    "_FACE_ROUND",
    "_FACE_TAGS",
    "_FACE_VIEW",
    "_FACT_ACTIONS",
    "_FLAT_KINDS",
    "_FLAT_NAMES",
    "_FLAT_PARTS",
    "_FOCUS_TITLES",
    "_HOOK_DEFAULT",
    "_HOOK_KINDS",
    "_JOIN_RESULTS",
    "_LENGTH_ACTIONS",
    "_LINE_PARTS",
    "_LINE_WORDS",
    "_LINK_STORIES",
    "_MEASURE_MODES",
    "_MONEY_EXCHANGE",
    "_MONEY_PARTS",
    "_MONEY_ROLE",
    "_MONEY_TITLES",
    "_MONEY_UNIT",
    "_MOTIFS",
    "_NOTE_CENTS",
    "_NOTE_ITEMS",
    "_NOTE_PRICES",
    "_NOTE_VALUES",
    "_OBJECT_KINDS",
    "_OBJECT_NAMES",
    "_PLACE_GROUP_SIZES",
    "_PLACE_LAYOUTS",
    "_PLACE_NAMES",
    "_ROSE_LETTERS",
    "_ROSE_NAMES",
    "_ROW_PARTS",
    "_SENTENCE_ACTIONS",
    "_SHARE_ASIDE",
    "_SHARE_MODES",
    "_SHARE_PARTS",
    "_SHARE_READS",
    "_SHARE_REM",
    "_SHARE_ROLES",
    "_SHARE_STORIES",
    "_SHARE_TITLES",
    "_SOLID_KINDS",
    "_SOLID_NAMES",
    "_SPLIT_OPS",
    "_TABLE_ACTIONS",
    "_WEEKDAY_NAMES",
    "_ZERO_ACTIONS",
    "_ZERO_NOTE",
    "_angle_int",
    "_angle_opening",
    "_as_int",
    "_beat_line",
    "_block_values",
    "_boundary_time_problems",
    "_chain_signs",
    "_chart_counts",
    "_chart_cue_picture",
    "_chart_tie",
    "_coin_cue",
    "_coin_values",
    "_column_heads",
    "_column_hold",
    "_column_lead",
    "_column_pace",
    "_column_trio",
    "_column_values",
    "_column_width",
    "_copy",
    "_copy_ints",
    "_count_word",
    "_day_minutes",
    "_day_pair",
    "_digital_time_problems",
    "_equal_counts",
    "_equal_phrase",
    "_equal_text",
    "_estimate_totals",
    "_event_consecutive",
    "_event_date_list",
    "_event_mark_plan",
    "_event_opted",
    "_face_card_problems",
    "_face_card_spec",
    "_face_cards",
    "_face_flag",
    "_face_name",
    "_face_part",
    "_face_show",
    "_filled",
    "_flat_quad_face",
    "_flat_quad_problems",
    "_forward_time_problems",
    "_four_also",
    "_four_parts",
    "_halves_time_problems",
    "_helpful_join",
    "_hook_grade",
    "_hook_kind",
    "_hook_kind_problems",
    "_hop_step",
    "_length_months",
    "_length_time_problems",
    "_measure_cue",
    "_metre_problems",
    "_kilometre_problems",
    "_millimetre_problems",
    "_money_add",
    "_money_hop_tag",
    "_money_line",
    "_money_pair",
    "_money_pieces",
    "_money_value",
    "_motif",
    "_named",
    "_note_cue",
    "_note_dollars",
    "_note_values",
    "_one_dollar_rename",
    "_opt_flag",
    "_opt_in_time_parameters",
    "_order_cue",
    "_order_time_problems",
    "_ordinal_pair",
    "_ordinal_pair_problems",
    "_pair_also",
    "_pair_also_problems",
    "_pair_n",
    "_pair_n_problems",
    "_part_bond_problems",
    "_part_bonds",
    "_part_pair",
    "_part_pair_problems",
    "_part_word",
    "_period_time_problems",
    "_piece_cents",
    "_place_values",
    "_product_tokens",
    "_quad_number",
    "_quad_sides",
    "_quarter",
    "_records_time_problems",
    "_round_power",
    "_shape_heading",
    "_share_count_label",
    "_share_eq_lines",
    "_share_motion",
    "_share_part_fit",
    "_share_plain_problems",
    "_share_quot",
    "_share_read_labels",
    "_share_read_problems",
    "_share_sentence",
    "_span",
    "_split_plan",
    "_split_problems",
    "_spoken_number",
    "_sum_tokens",
    "_table_cells",
    "_table_problems",
    "_time_cue",
    "_times_tokens",
    "_title_line",
    "_unit_word",
    "_zero_problems",
    "chain_plan",
    "column_calc_plan",
    "column_div_plan",
    "column_mul_plan",
    "column_hop_script",
    "mixed_calc_plan",
    "fraction_model_plan",
    "count_event",
    "count_marks",
    "crosses_ten",
    "day_part_words",
    "en_ordinal",
    "equal_groups_counts",
    "equal_groups_moves",
    "equal_groups_plan",
    "equal_groups_problems",
    "group_columns",
    "label_lang",
    "labels_for",
    "messy_spots",
    "minute_face_words",
    "money_change_plan",
    "note_words",
    "ordinal_columns",
    "ordinal_visits",
    "ordinal_word",
    "register",
    "removal_marks",
    "scene_problems",
    "scene_spec",
    "schedule_marks",
    "share_groups_plan",
    "step_count",
    "takeaway_cue_list",
    "takeaway_cue_picture",
    "takeaway_cue_problems",
    "track_columns",
    "track_slots",
    "zh_cardinal",
    "zh_ordinal",
]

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
    "scenes_svg",
    "SCENE_NAMES",
):
    globals().pop(_name, None)
globals().pop("_name", None)
