"""Lookup helpers that read the populated registry."""

from __future__ import annotations

# Static imports for names ruff cannot see through _pull.
from .core import (
    REGISTRY,
    _filled,
    label_lang,
)


from . import core as _core

def _pull(mod):
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith('__') or value is None:
            continue
        dest.setdefault(key, value)

_pull(_core)


SCENES: tuple[str, ...] = ()
STEP_COUNTS: dict[str, int] = {}


def step_count(beat: dict) -> int:
    scene = str((beat or {}).get("scene") or "").strip()
    kind = REGISTRY.get(scene)
    if kind is None:
        return 3
    return kind.step_count(beat or {})


def labels_for(beat: dict, lang: str) -> dict:
    """On-screen strings for one language. Digits stay in the equation."""
    scene = str((beat or {}).get("scene") or "").strip()
    kind = REGISTRY.get(scene)
    if kind is None:
        return {}
    return kind.labels(beat, lang)


def scene_spec(beat: dict, lang: str) -> dict:
    scene = str(beat.get("scene") or "").strip()
    spec: dict = {"scene": scene, "lang": label_lang(lang)}
    kind = REGISTRY.get(scene)
    if kind is not None:
        spec.update(kind.parameters(beat))
        spec["labels"] = kind.labels(beat, lang)
    else:
        spec["labels"] = {}
    return spec


def scene_problems(beat: dict) -> list[str]:
    """Schema errors for one animated beat. Does not import Manim."""
    if str(beat.get("visual") or "") != "animated":
        return []
    problems: list[str] = []
    scene = str(beat.get("scene") or "").strip()
    kind = REGISTRY.get(scene)
    if kind is None:
        names = ", ".join(SCENES)
        problems.append(f"animated scene must be one of {names}, not {scene!r}.")
        return problems
    n = kind.step_count(beat)
    for suffix, name in (("en", "English"), ("zh", "简体")):
        missing = _filled(beat, suffix, n)
        if missing:
            problems.append(f"animated {scene} needs {name} lines {', '.join(missing)} (one per step).")
    hk_keys = [k for k in beat if "zh_hk" in str(k) and str(beat.get(k) or "").strip()]
    if hk_keys:
        missing = _filled(beat, "zh_hk", n)
        if missing:
            problems.append(f"animated {scene} needs Cantonese lines {', '.join(missing)} (one per step).")
    problems.extend(kind.problems(beat))
    return problems
