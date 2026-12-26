"""Manim drawing for the file-driven ``svg_reveal`` scene."""

from __future__ import annotations

from pathlib import Path

from manim import (
    CapStyleType,
    DrawBorderThenFill,
    FadeIn,
    LineJointType,
    SVGMobject,
    VGroup,
    config,
)
from scene_registry.scenes_svg import (
    parse_svg_document,
    resolve_svg_path,
    stage_indexes_for_beat,
)

from .primitives import _Board, _safe_limits, _shape_title
from .spec import NAVY


_CAP = {
    "round": CapStyleType.ROUND,
    "butt": CapStyleType.BUTT,
    "square": CapStyleType.SQUARE,
}
_JOIN = {
    "round": LineJointType.ROUND,
    "miter": LineJointType.MITER,
    "bevel": LineJointType.BEVEL,
}


def _leaf_mobjects(picture) -> list:
    return [mob for mob in picture.get_family() if not mob.submobjects]


def restore_svg_display_style(picture, svg_path: Path, display_scale: float) -> None:
    """Rescale imported strokes and restore SVG caps/joins.

    Manim reads ``stroke-width`` unscaled and resets caps/joins to AUTO.
    Scale each leaf stroke by the SVG's rendered display scale. Never call
    ``picture.scale(..., scale_stroke=True)``: the parent ``SVGMobject`` has
    ``stroke_width=0`` and would wipe child strokes.
    """
    _root, _problems, _ids, drawables = parse_svg_document(Path(svg_path))
    leaves = _leaf_mobjects(picture)
    scale = float(display_scale) if display_scale > 0 else 1.0
    for index, leaf in enumerate(leaves):
        try:
            current = float(leaf.get_stroke_width())
        except Exception:
            current = 0.0
        style = drawables[index] if index < len(drawables) else {}
        if current > 0:
            leaf.set_stroke(width=current * scale)
        cap = _CAP.get(str(style.get("linecap") or ""), None)
        join = _JOIN.get(str(style.get("linejoin") or ""), None)
        if cap is not None:
            try:
                leaf.set_cap_style(cap)
            except Exception:
                leaf.cap_style = cap
        if join is not None:
            leaf.joint_type = join


def _fit_picture(picture, title, has_title: bool):
    left, right, bot, top = _safe_limits()
    room_top = top
    if has_title and title is not None:
        cap = (right - left) * 0.92
        if float(title.width) > cap > 0:
            title.scale(cap / float(title.width))
        title.move_to([(left + right) / 2.0, top - float(title.height) / 2.0 - 0.04, 0])
        room_top = float(title.get_bottom()[1]) - 0.28
    room_w = (right - left) * 0.92
    room_h = max(0.4, room_top - bot)
    imported_h = float(picture.height) if float(picture.height) > 0 else 1.0
    factor = 1.0
    if float(picture.width) > room_w > 0:
        factor = min(factor, room_w / float(picture.width))
    if float(picture.height) > room_h > 0:
        factor = min(factor, room_h / float(picture.height))
    # Grow a small import so the illustration fills the teaching box.
    grow = min(
        room_w / float(picture.width) if float(picture.width) > 0 else 1.0,
        room_h / float(picture.height) if float(picture.height) > 0 else 1.0,
    )
    if grow > 1.01:
        factor = grow * 0.92
    if abs(factor - 1.0) > 0.001:
        picture.scale(factor)
    picture.move_to([(left + right) / 2.0, (bot + room_top) / 2.0, 0])
    display_scale = float(picture.height) / imported_h if imported_h else 1.0
    return display_scale


def _stage_groups(picture, labels: dict) -> list:
    svg_path = Path(str(labels.get("svg_path") or ""))
    root, _problems, _ids, drawables = parse_svg_document(svg_path)
    buckets = labels.get("stage_indexes")
    if not isinstance(buckets, list) or not buckets:
        buckets = stage_indexes_for_beat({"s1_en": "x", "stages": labels.get("stages")}, root, drawables)
    leaves = _leaf_mobjects(picture)
    groups = []
    for indexes in buckets:
        members = [leaves[i] for i in indexes if isinstance(i, int) and 0 <= i < len(leaves)]
        groups.append(VGroup(*members) if members else VGroup())
    if not any(len(group) for group in groups) and leaves:
        groups = [VGroup(*leaves)]
    return groups


def _group_stroke_width(group) -> float:
    widths = []
    for mob in group.get_family():
        if mob.submobjects:
            continue
        try:
            width = float(mob.get_stroke_width())
        except Exception:
            continue
        if width > 0:
            widths.append(width)
    if not widths:
        return 2.0
    return max(widths)


def _reveal_anims(group, mode: str):
    if not len(group):
        return []
    if mode == "fade":
        return [FadeIn(group)]
    return [DrawBorderThenFill(group, stroke_width=_group_stroke_width(group))]


class SvgReveal(_Board):
    """Reveal an SVG one narration stage at a time, then hold."""

    def construct(self):
        labels = self.vf_labels or {}
        latin, cjk = self.vf_fonts
        title_text = str(labels.get("title") or "").strip()
        title = _shape_title(title_text or " ", latin, cjk)
        resolved, _normalized, problems = resolve_svg_path(labels.get("svg") or labels.get("svg_path"))
        if resolved is None:
            raise FileNotFoundError(problems[0] if problems else "svg_reveal svg is missing.")
        picture = SVGMobject(
            str(resolved),
            should_center=True,
            use_svg_cache=False,
        )
        display_scale = _fit_picture(picture, title, bool(title_text))
        restore_svg_display_style(picture, resolved, display_scale)
        stages = _stage_groups(picture, labels)
        mode = str(labels.get("reveal") or "write")
        self.vf_title = title
        self.vf_picture = picture
        self.vf_stages = stages
        steps = max(1, int(labels.get("steps") or len(self.vf_durations) or 1))
        if len(stages) < steps:
            stages = stages + [VGroup() for _ in range(steps - len(stages))]
        for index in range(steps):
            anims = []
            if index == 0 and title_text:
                anims.append(FadeIn(title))
            bucket = stages[index] if index < len(stages) else VGroup()
            anims.extend(_reveal_anims(bucket, mode))
            self.spend(index, *anims)
        _ = (NAVY, config)
