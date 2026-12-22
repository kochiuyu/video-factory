"""Lazy Manim scene table. Importing this module does not import Manim."""

from __future__ import annotations

import importlib

from scene_manifest import DRAWING_SCENES, drawing_scene_names

__all__ = ["drawing_scene_names", "_scene_types"]

_SCENE_TYPES: dict | None = None


def _scene_types() -> dict:
    global _SCENE_TYPES
    if _SCENE_TYPES:
        return _SCENE_TYPES
    table = {}
    for name, module_name, class_name in DRAWING_SCENES:
        module = importlib.import_module(f".{module_name}", __package__)
        table[name] = getattr(module, class_name)
    _SCENE_TYPES = table
    return table
