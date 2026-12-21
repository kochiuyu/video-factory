"""Immutable landscape frame defaults for slide painting."""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass

# Set only while painting a lesson with slide_style: focus. Default renders
# never set it, so content still ends at CONTENT_BOTTOM.
_FOCUS: ContextVar[bool] = ContextVar("vf_focus_layout", default=False)
_SLIDE_BEAT: ContextVar[str] = ContextVar("vf_slide_beat", default="")
_SLIDE_LANG: ContextVar[str] = ContextVar("vf_slide_lang", default="")
_SLIDE_SECOND: ContextVar[str] = ContextVar("vf_slide_second", default="")

SCALE = {
    "kicker": 28, "footer": 22, "title": 96, "hook": 160, "subtitle": 44,
    "chip": 26, "tag": 26, "index": 28, "body": 56, "claim": 64,
    "formula": 72, "number": 160, "unit": 44, "caption": 44,
}
DUAL = {
    "title": (72, 38), "hook": (100, 50), "claim": (46, 30),
    "body": (44, 32), "caption": (34, 26), "formula": (60, 34), "unit": (36, 26),
}
# Readable floors on a 1920×1080 slide. Each value is an existing landscape
# type size. The fitter still returns the smaller face it returns today.
# A warning is recorded only when that face is under the floor for the role.
LANDSCAPE_FLOORS = {
    "title": 64,            # SCALE["claim"]; section titles target 96/84 and may draw at 48
    "title_sub": 32,        # DUAL["body"][1]; a dual title's second line targets 38 and may draw at 22
    "hook": 88,             # single-language title card minimum; target SCALE["hook"] 160
    "hook_bilingual": 64,   # two-line bilingual hook primary minimum
    "hook_sub": 32,         # two-line bilingual hook secondary minimum
    "claim": 32,            # DUAL["body"][1]; steps and takeaways target 64 and may draw at 24
    "body": 32,             # DUAL["body"][1]; columns and examples target 84/72 and may draw at 26
    "formula": 48,          # section-title minimum; a formula panel targets 84 and may draw at 36
    "number": 96,           # SCALE["title"]; a key number targets 160 and may draw at 64
    "unit": 28,             # SCALE["kicker"]; units target 44 and stop at 28
    "caption": 28,          # SCALE["kicker"]; captions target 44 and may draw at 24
    "still_title": 32,      # compact still-title minimum, also DUAL["body"][1]
}


@dataclass(frozen=True)
class FrameSpec:
    """Immutable slide frame. Landscape defaults stay 1920x1080."""

    width: int
    height: int
    content_bottom: int
    scale: dict
    dual: dict
    floors: dict


# Default landscape frame. SCALE / DUAL / LANDSCAPE_FLOORS stay the live objects
# renderers already read. content_bottom remains H - 156 so existing slides keep
# the same teaching-area floor; focus layout still consults caption_safe_top.
LANDSCAPE_SPEC = FrameSpec(
    width=1920,
    height=1080,
    content_bottom=1080 - 156,
    scale=SCALE,
    dual=DUAL,
    floors=LANDSCAPE_FLOORS,
)
W, H = LANDSCAPE_SPEC.width, LANDSCAPE_SPEC.height
CONTENT_BOTTOM = LANDSCAPE_SPEC.content_bottom
