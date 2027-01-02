"""Canonical animated-scene names shared by validation and drawing.

Importing this module does not import Manim. ``scene_registry`` validates YAML
against these names, and ``anim.scenes`` draws the same names. A unit test
asserts the two sides stay equal.
"""

from __future__ import annotations

# Documented registry order. Keep scene names unchanged.
SCENE_NAMES: tuple[str, ...] = (
    "one_ten",
    "ten_and_ones",
    "make_ten",
    "count_objects",
    "number_track",
    "ordinal_row",
    "pair_counters",
    "part_whole",
    "number_blocks",
    "estimate_group",
    "row_match",
    "place_sum",
    "column_calc",
    "column_mul",
    "column_div",
    "mixed_calc",
    "fraction_model",
    "equal_groups",
    "share_groups",
    "shape_line",
    "flat_shape",
    "shape_join",
    "solid_shape",
    "solid_faces",
    "shape_angle",
    "shape_perp",
    "parallel_quad",
    "triangle_check",
    "shape_distance",
    "shape_compass",
    "object_place",
    "measure_line",
    "coin_row",
    "money_change",
    "note_value",
    "day_time",
    "capacity_jug",
    "weight_scale",
    "pictogram",
    "bar_chart",
    "lesson_hook",
    "lesson_takeaway",
    "svg_reveal",
)

# Drawing class for each name: (scene name, anim module, class name).
DRAWING_SCENES: tuple[tuple[str, str, str], ...] = (
    ("one_ten", "scenes_count", "OneTen"),
    ("ten_and_ones", "scenes_count", "TenAndOnes"),
    ("make_ten", "scenes_count", "MakeTen"),
    ("count_objects", "scenes_count", "CountObjects"),
    ("number_track", "scenes_count", "NumberTrack"),
    ("ordinal_row", "scenes_count", "OrdinalRow"),
    ("pair_counters", "scenes_count", "PairCounters"),
    ("part_whole", "scenes_count", "PartWhole"),
    ("number_blocks", "scenes_place", "NumberBlocks"),
    ("estimate_group", "scenes_place", "EstimateGroup"),
    ("row_match", "scenes_place", "RowMatch"),
    ("place_sum", "scenes_place", "PlaceSum"),
    ("column_calc", "scenes_place", "ColumnCalc"),
    ("column_mul", "scenes_place", "ColumnMul"),
    ("column_div", "scenes_place", "ColumnDiv"),
    ("mixed_calc", "scenes_mixed", "MixedCalc"),
    ("fraction_model", "scenes_fractions", "FractionModel"),
    ("equal_groups", "scenes_groups", "EqualGroups"),
    ("share_groups", "scenes_groups", "ShareGroups"),
    ("shape_line", "scenes_shapes", "ShapeLine"),
    ("flat_shape", "scenes_shapes", "FlatShape"),
    ("shape_join", "scenes_shapes", "ShapeJoin"),
    ("solid_shape", "scenes_shapes", "SolidShape"),
    ("solid_faces", "scenes_shapes", "SolidFaces"),
    ("shape_angle", "scenes_shapes", "ShapeAngle"),
    ("shape_perp", "scenes_shapes", "ShapePerp"),
    ("parallel_quad", "scenes_shapes", "ParallelQuad"),
    ("triangle_check", "scenes_shapes", "TriangleCheck"),
    ("shape_distance", "scenes_shapes", "ShapeDistance"),
    ("shape_compass", "scenes_shapes", "ShapeCompass"),
    ("object_place", "scenes_shapes", "ObjectPlace"),
    ("measure_line", "scenes_everyday", "MeasureLine"),
    ("coin_row", "scenes_everyday", "CoinRow"),
    ("money_change", "scenes_groups", "MoneyChange"),
    ("note_value", "scenes_everyday", "NoteValue"),
    ("day_time", "scenes_everyday", "DayTime"),
    ("capacity_jug", "scenes_everyday", "CapacityJug"),
    ("weight_scale", "scenes_everyday", "WeightScale"),
    ("pictogram", "scenes_everyday", "Pictogram"),
    ("bar_chart", "scenes_everyday", "BarChart"),
    ("lesson_hook", "scenes_lesson", "LessonHook"),
    ("lesson_takeaway", "scenes_lesson", "LessonTakeaway"),
    ("svg_reveal", "scenes_svg", "SvgReveal"),
)


def drawing_scene_names() -> tuple[str, ...]:
    """Scene names the drawing table will load. Does not import Manim."""
    return tuple(name for name, _module, _cls in DRAWING_SCENES)
