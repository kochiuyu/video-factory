"""Opt-in animated scenes (Manim). Importing this module does not import Manim.

A lesson with no ``visual: animated`` beat never reaches this renderer.
Manim is an optional install (``requirements-manim.txt``).
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

# ``python -m factory.anim.layout_qa`` loads this package first. Factory
# modules such as ``cache`` live on ``factory/``, not the repo root.
_FACTORY_DIR = Path(__file__).resolve().parent.parent
if str(_FACTORY_DIR) not in sys.path:
    sys.path.insert(0, str(_FACTORY_DIR))

from cache import digest_obj, file_fingerprint  # noqa: E402
from scene_registry import (  # noqa: E402
    column_calc_plan,
    column_hop_script,
    column_div_plan,
    column_mul_plan,
    group_columns,
    label_lang,
    labels_for,  # noqa: F401  re-exported for tests and callers
    messy_spots,
    ordinal_columns,
    ordinal_visits,
    scene_problems,  # noqa: F401  re-exported for validate.py and tests
    scene_spec,
    schedule_marks,
    step_count,
    track_columns,
    track_slots,
)

from .cache import (  # noqa: E402
    _silent_path,
    animated_clip_key,
    cache_key,
    pages_for_animated,
    step_durations,
)
from .cues import _direction_takeaway_cue  # noqa: E402
from .fonts import (  # noqa: E402
    ManimNotInstalled,
    _FONTS,
    _manim_version,
    cjk_family,
    latin_family,
    prepare_fonts,
    require_manim,
)
from .pool import manim_workers, render_silent_movies_batch  # noqa: E402
from .runner import (  # noqa: E402
    _make_scene,
    _mux,
    _render_silent,
    _write_caption_overlay,
    render_animated_clip,
)
from .scenes import _scene_types  # noqa: E402
from .spec import CREAM, GOLD, GREEN, NAVY, WHITE, anim_cache_dir, frame_size  # noqa: E402
from .takeaway import (  # noqa: E402
    TAKEAWAY_COLUMN_GAP_PX,
    TAKEAWAY_FONT_OF_ROW,
    TAKEAWAY_HEADING_BAND,
    TAKEAWAY_HEADING_PROBE,
    TAKEAWAY_MIN_PX_LANDSCAPE,
    TAKEAWAY_MIN_PX_PORTRAIT,
    TAKEAWAY_PORTRAIT_VISUAL,
    TAKEAWAY_ROW_GAP,
    TAKEAWAY_SIDE,
    TAKEAWAY_TEXT_SHARE,
    TAKEAWAY_VISUAL_FIT,
    TAKEAWAY_VISUAL_SHARE,
    TAKEAWAY_WIDTH_PROBE,
    _CLAUSE_MARKS,
    takeaway_caption_px,
    takeaway_grid,
    takeaway_pieces,
    takeaway_sentences,
)

__all__ = [
    "CREAM",
    "GOLD",
    "GREEN",
    "ManimNotInstalled",
    "NAVY",
    "Path",
    "TAKEAWAY_COLUMN_GAP_PX",
    "TAKEAWAY_FONT_OF_ROW",
    "TAKEAWAY_HEADING_BAND",
    "TAKEAWAY_HEADING_PROBE",
    "TAKEAWAY_MIN_PX_LANDSCAPE",
    "TAKEAWAY_MIN_PX_PORTRAIT",
    "TAKEAWAY_PORTRAIT_VISUAL",
    "TAKEAWAY_ROW_GAP",
    "TAKEAWAY_SIDE",
    "TAKEAWAY_TEXT_SHARE",
    "TAKEAWAY_VISUAL_FIT",
    "TAKEAWAY_VISUAL_SHARE",
    "TAKEAWAY_WIDTH_PROBE",
    "WHITE",
    "_CLAUSE_MARKS",
    "_FONTS",
    "_direction_takeaway_cue",
    "_make_scene",
    "_manim_version",
    "_mux",
    "_render_silent",
    "_scene_types",
    "_silent_path",
    "_write_caption_overlay",
    "anim_cache_dir",
    "animated_clip_key",
    "cache_key",
    "cjk_family",
    "column_calc_plan",
    "column_hop_script",
    "column_div_plan",
    "column_mul_plan",
    "digest_obj",
    "file_fingerprint",
    "frame_size",
    "group_columns",
    "json",
    "label_lang",
    "labels_for",
    "latin_family",
    "manim_workers",
    "messy_spots",
    "ordinal_columns",
    "ordinal_visits",
    "pages_for_animated",
    "prepare_fonts",
    "render_animated_clip",
    "render_silent_movies_batch",
    "require_manim",
    "scene_problems",
    "scene_spec",
    "schedule_marks",
    "shutil",
    "step_count",
    "step_durations",
    "takeaway_caption_px",
    "takeaway_grid",
    "takeaway_pieces",
    "takeaway_sentences",
    "tempfile",
    "track_columns",
    "track_slots",
]

# Submodule objects stay importable as ``anim.spec`` via the package machinery
# only if bound; drop the bindings so the public surface matches the old module.
for _name in ("cache", "cues", "fonts", "pool", "runner", "scenes", "spec", "takeaway"):
    globals().pop(_name, None)
globals().pop("_name", None)
