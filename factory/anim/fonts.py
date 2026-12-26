"""Optional Manim import and factory font registration."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, cast

from scene_registry import label_lang

_FONTS: tuple[str, str] | None = None
_FONT_FAMILIES: set[str] | None = None
_MANIM_VERSION: str | None = None


class ManimNotInstalled(RuntimeError):
    """Raised only when a lesson actually asks for an animated scene."""


def require_manim():
    try:
        import manim  # noqa: F401
    except ImportError as exc:
        raise ManimNotInstalled(
            "This lesson has an animated scene (visual: animated), and Manim is not installed. "
            "Install the optional extra with: python -m pip install -r requirements-manim.txt "
            "Lessons without an animated scene do not need Manim."
        ) from exc
    try:
        import cairo  # noqa: F401
        import manimpango  # noqa: F401
    except ImportError as exc:
        raise ManimNotInstalled(
            "This lesson has an animated scene (visual: animated), and a Manim render "
            "dependency (Cairo or Pango) is missing. On Debian or Ubuntu install "
            "pkg-config, libcairo2-dev, libpango1.0-dev, and python3-dev, then "
            "python -m pip install -r requirements-manim.txt. "
            "Lessons without an animated scene do not need Manim."
        ) from exc
    prepare_fonts()
    return manim


def prepare_fonts() -> tuple[str, str]:
    """Register the factory CJK file and pick Noto Sans CJK when it is installed.

    Returns ``(latin_family, cjk_family)`` for the last language asked. Call
    :func:`cjk_family` for a specific language.
    """
    global _FONTS, _FONT_FAMILIES
    if _FONTS is not None and _FONT_FAMILIES is not None:
        return _FONTS
    import manimpango

    from paths import bundled_cjk, bundled_latin

    for path in (bundled_cjk(), bundled_latin()):
        if path and Path(path).is_file():
            try:
                manimpango.register_font(path)
            except Exception:
                pass
    families = set(manimpango.list_fonts())
    _FONT_FAMILIES = families
    latin = "DejaVu Sans" if "DejaVu Sans" in families else "Sans"
    _FONTS = (latin, "Droid Sans Fallback" if "Droid Sans Fallback" in families else latin)
    package = sys.modules.get("anim")
    if package is not None:
        cast(Any, package)._FONTS = _FONTS
    return _FONTS


def cjk_family(lang: str) -> str:
    prepare_fonts()
    families = _FONT_FAMILIES or set()
    if label_lang(lang) == "zh_hk":
        order = ["Noto Sans CJK HK", "Noto Sans CJK TC", "Noto Sans CJK SC", "Droid Sans Fallback"]
    else:
        order = ["Noto Sans CJK SC", "Noto Sans CJK TC", "Noto Sans CJK HK", "Droid Sans Fallback"]
    for name in order:
        if name in families:
            return name
    return _FONTS[1] if _FONTS else "Droid Sans Fallback"


def latin_family() -> str:
    prepare_fonts()
    return _FONTS[0] if _FONTS else "DejaVu Sans"


def _manim_version() -> str:
    global _MANIM_VERSION
    if _MANIM_VERSION is not None:
        return _MANIM_VERSION
    manim = require_manim()
    _MANIM_VERSION = str(getattr(manim, "__version__", "unknown"))
    return _MANIM_VERSION

