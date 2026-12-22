"""Lazy Manim scene table. Importing this module does not import Manim."""

from __future__ import annotations

import importlib

from scene_manifest import DRAWING_SCENES, drawing_scene_names

__all__ = ["drawing_scene_names", "_scene_types"]

_SCENE_TYPES: dict | None = None


def _scene_types() -> dict:
    """Load drawing classes. Called at render time, when Manim is installed."""
    global _SCENE_TYPES
    if _SCENE_TYPES:
        return _SCENE_TYPES
    # scenes_*.py copy primitives with vars(), which does not use __getattr__.
    # Bind Manim names first so that pull sees them. Importing _Board then
    # materializes the Scene subclass before the drawing modules load.
    from . import primitives as _primitives

    _primitives._bind_manim()
    if _primitives._Board is None:
        raise RuntimeError("animated scene board class failed to load")
    table = {}
    for name, module_name, class_name in DRAWING_SCENES:
        module = importlib.import_module(f".{module_name}", __package__)
        table[name] = getattr(module, class_name)
    _SCENE_TYPES = table
    return table
