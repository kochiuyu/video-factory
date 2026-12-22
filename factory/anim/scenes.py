"""Lazy Manim scene table. Importing this module does not import Manim."""

from __future__ import annotations


def _scene_types() -> dict:
    cached = getattr(_scene_types, "_cache", None)
    if cached:
        return cached
    from . import primitives as _primitives  # noqa: F401  loads Manim helpers
    from . import scenes_count
    from . import scenes_everyday
    from . import scenes_groups
    from . import scenes_lesson
    from . import scenes_place
    from . import scenes_shapes

    _scene_types._cache = {
        "one_ten": scenes_count.OneTen,
        "ten_and_ones": scenes_count.TenAndOnes,
        "make_ten": scenes_count.MakeTen,
        "count_objects": scenes_count.CountObjects,
        "number_track": scenes_count.NumberTrack,
        "ordinal_row": scenes_count.OrdinalRow,
        "pair_counters": scenes_count.PairCounters,
        "part_whole": scenes_count.PartWhole,
        "number_blocks": scenes_place.NumberBlocks,
        "estimate_group": scenes_place.EstimateGroup,
        "row_match": scenes_place.RowMatch,
        "place_sum": scenes_place.PlaceSum,
        "column_calc": scenes_place.ColumnCalc,
        "column_mul": scenes_place.ColumnMul,
        "column_div": scenes_place.ColumnDiv,
        "equal_groups": scenes_groups.EqualGroups,
        "share_groups": scenes_groups.ShareGroups,
        "shape_line": scenes_shapes.ShapeLine,
        "shape_angle": scenes_shapes.ShapeAngle,
        "flat_shape": scenes_shapes.FlatShape,
        "shape_join": scenes_shapes.ShapeJoin,
        "solid_shape": scenes_shapes.SolidShape,
        "solid_faces": scenes_shapes.SolidFaces,
        "object_place": scenes_shapes.ObjectPlace,
        "measure_line": scenes_everyday.MeasureLine,
        "coin_row": scenes_everyday.CoinRow,
        "money_change": scenes_groups.MoneyChange,
        "note_value": scenes_everyday.NoteValue,
        "day_time": scenes_everyday.DayTime,
        "pictogram": scenes_everyday.Pictogram,
        "shape_perp": scenes_shapes.ShapePerp,
        "shape_distance": scenes_shapes.ShapeDistance,
        "shape_compass": scenes_shapes.ShapeCompass,
        "lesson_hook": scenes_lesson.LessonHook,
        "lesson_takeaway": scenes_lesson.LessonTakeaway,
    }
    return _scene_types._cache
