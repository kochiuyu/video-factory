"""Immutable slide frames: landscape defaults and the 9:16 portrait spec."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

# Set only while painting a lesson with slide_style: focus. Default renders
# never set it, so content still ends at CONTENT_BOTTOM.
_FOCUS: ContextVar[bool] = ContextVar("vf_focus_layout", default=False)
_SLIDE_BEAT: ContextVar[str] = ContextVar("vf_slide_beat", default="")
_SLIDE_LANG: ContextVar[str] = ContextVar("vf_slide_lang", default="")
_SLIDE_SECOND: ContextVar[str] = ContextVar("vf_slide_second", default="")
_SLIDE_LESSON: ContextVar[str] = ContextVar("vf_slide_lesson", default="")
_SLIDE_CLEAR_CAPTION: ContextVar[bool] = ContextVar("vf_slide_clear_caption", default=False)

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
# type size. Chart and core renderers keep painted faces at or above the floor
# by wrapping, tightening spacing, or using more of the box. A warning is
# recorded only when a face still lands under the floor, or when text overflows.
LANDSCAPE_FLOORS = {
    "title": 64,            # SCALE["claim"]; section titles target 96/84 and wrap at 64
    "title_sub": 32,        # DUAL["body"][1]; a dual title's second line targets 38 and wraps at 32
    "hook": 88,             # single-language title card minimum; target SCALE["hook"] 160
    "hook_bilingual": 64,   # two-line bilingual hook primary minimum
    "hook_sub": 32,         # two-line bilingual hook secondary minimum
    "claim": 32,            # DUAL["body"][1]; steps and takeaways target 64 and wrap at 32
    "body": 32,             # DUAL["body"][1]; columns and examples target 84/72 and wrap at 32
    "formula": 48,          # section-title minimum; a formula panel targets 84 and wraps at 48
    "number": 96,           # SCALE["title"]; a key number targets 160 and wraps at 96
    "unit": 28,             # SCALE["kicker"]; units target 44 and stop at 28
    "caption": 28,          # SCALE["kicker"]; captions target 44 and wrap at 28
    "still_title": 32,      # compact still-title minimum, also DUAL["body"][1]
}

# Phone-readable type on a 1080×1920 card. Targets stay large; floors sit
# above the landscape minima so a shrink that is still readable on a monitor
# can still warn on a phone.
PORTRAIT_SCALE = {
    "kicker": 32, "footer": 26, "title": 72, "hook": 96, "subtitle": 40,
    "chip": 28, "tag": 28, "index": 32, "body": 48, "claim": 52,
    "formula": 56, "number": 120, "unit": 40, "caption": 40,
}
PORTRAIT_DUAL = {
    "title": (56, 32), "hook": (72, 40), "claim": (42, 30),
    "body": (40, 30), "caption": (32, 26), "formula": (48, 32), "unit": (34, 26),
}
PORTRAIT_FLOORS = {
    "title": 52,
    "title_sub": 28,
    "hook": 64,
    "hook_bilingual": 48,
    "hook_sub": 28,
    "claim": 36,
    "body": 32,
    "formula": 40,
    "number": 72,
    "unit": 28,
    "caption": 28,
    "still_title": 36,
}

_PORTRAIT_FORMATS = {"9:16", "portrait"}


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
# 1080×1920 phone frame. content_bottom leaves the footer and the tallest
# caption chip (caption_safe_top(1920) is 1655) clear of the teaching area.
PORTRAIT_SPEC = FrameSpec(
    width=1080,
    height=1920,
    content_bottom=1920 - 280,
    scale=PORTRAIT_SCALE,
    dual=PORTRAIT_DUAL,
    floors=PORTRAIT_FLOORS,
)

_FRAME: ContextVar[FrameSpec] = ContextVar("vf_frame_spec", default=LANDSCAPE_SPEC)


def active_frame() -> FrameSpec:
    """Frame currently being painted. Landscape unless render_beat set portrait."""
    return _FRAME.get()


def frame_is_portrait(spec: FrameSpec | None = None) -> bool:
    frame = spec or active_frame()
    return int(frame.height) > int(frame.width)


def readable_floor(role: str | None, default: int | None = None) -> int:
    """Readable minimum for `role` on the active frame.

    Unknown roles keep `default` so unroled paints stay on the caller's minimum.
    """
    if role:
        floor = active_frame().floors.get(role)
        if floor is not None:
            return int(floor)
    if default is None:
        return 18
    return int(default)


def frame_scale() -> dict:
    return active_frame().scale


def frame_dual() -> dict:
    return active_frame().dual


def frame_spec_for_lesson(lesson) -> FrameSpec:
    """Pick the slide frame from the lesson format.

    ``9:16`` and ``portrait`` select 1080×1920. Anything else, including a
    missing format, stays on the 1920×1080 landscape frame.
    """
    fmt = ""
    if isinstance(lesson, dict):
        fmt = str(lesson.get("format") or "").strip()
    if fmt in _PORTRAIT_FORMATS or fmt.lower() == "portrait":
        return PORTRAIT_SPEC
    return LANDSCAPE_SPEC


@contextmanager
def use_frame(spec: FrameSpec):
    token = _FRAME.set(spec)
    try:
        yield spec
    finally:
        _FRAME.reset(token)


class _LiveInt:
    """Integer that reads the active frame. Landscape stays 1920×1080."""

    __slots__ = ("_read",)

    def __init__(self, read):
        self._read = read

    def _v(self) -> int:
        return int(self._read())

    def __int__(self) -> int:
        return self._v()

    def __index__(self) -> int:
        return self._v()

    def __float__(self) -> float:
        return float(self._v())

    def __repr__(self) -> str:
        return repr(self._v())

    def __str__(self) -> str:
        return str(self._v())

    def __hash__(self) -> int:
        return hash(self._v())

    def __bool__(self) -> bool:
        return bool(self._v())

    def __eq__(self, other) -> bool:
        try:
            return self._v() == int(other)
        except (TypeError, ValueError):
            return NotImplemented

    def __ne__(self, other) -> bool:
        eq = self.__eq__(other)
        return NotImplemented if eq is NotImplemented else (not eq)

    def __lt__(self, other) -> bool:
        return self._v() < other

    def __le__(self, other) -> bool:
        return self._v() <= other

    def __gt__(self, other) -> bool:
        return self._v() > other

    def __ge__(self, other) -> bool:
        return self._v() >= other

    def __add__(self, other):
        return self._v() + other

    def __radd__(self, other):
        return other + self._v()

    def __sub__(self, other):
        return self._v() - other

    def __rsub__(self, other):
        return other - self._v()

    def __mul__(self, other):
        return self._v() * other

    def __rmul__(self, other):
        return other * self._v()

    def __floordiv__(self, other):
        return self._v() // other

    def __rfloordiv__(self, other):
        return other // self._v()

    def __truediv__(self, other):
        return self._v() / other

    def __rtruediv__(self, other):
        return other / self._v()

    def __mod__(self, other):
        return self._v() % other

    def __neg__(self):
        return -self._v()

    def __abs__(self):
        return abs(self._v())

    def __format__(self, spec: str) -> str:
        return format(self._v(), spec)


class _LiveMap:
    """Mapping that reads the active frame's scale, dual, or floors."""

    __slots__ = ("_read",)

    def __init__(self, read):
        self._read = read

    def _m(self) -> dict:
        return self._read()

    def __getitem__(self, key):
        return self._m()[key]

    def get(self, key, default=None):
        return self._m().get(key, default)

    def __contains__(self, key) -> bool:
        return key in self._m()

    def __iter__(self):
        return iter(self._m())

    def items(self):
        return self._m().items()

    def keys(self):
        return self._m().keys()

    def values(self):
        return self._m().values()


# Public landscape names stay comparable to 1920 / 1080. During a portrait
# paint they follow PORTRAIT_SPEC so existing W/H arithmetic lays out natively.
W = _LiveInt(lambda: active_frame().width)
H = _LiveInt(lambda: active_frame().height)
CONTENT_BOTTOM = _LiveInt(lambda: active_frame().content_bottom)
LIVE_SCALE = _LiveMap(frame_scale)
LIVE_DUAL = _LiveMap(frame_dual)
