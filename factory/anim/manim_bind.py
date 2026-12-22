"""Bind Manim names into a module namespace at render time.

Importing this module does not import Manim.
"""

from __future__ import annotations


def bind_manim(namespace: dict, names: tuple[str, ...]) -> None:
    """Copy ``names`` from Manim into ``namespace``. Safe to call more than once."""
    if namespace.get("_MANIM_BOUND"):
        return
    import manim

    for name in names:
        namespace[name] = getattr(manim, name)
    namespace["_MANIM_BOUND"] = True
