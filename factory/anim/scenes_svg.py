"""Manim drawing for the file-driven ``svg_reveal`` scene."""

from __future__ import annotations

from pathlib import Path

from manim import (
    BOLD,
    DOWN,
    LEFT,
    NORMAL,
    RIGHT,
    UP,
    AnimationGroup,
    CapStyleType,
    Create,
    DrawBorderThenFill,
    FadeIn,
    FadeOut,
    GrowFromCenter,
    Indicate,
    LineJointType,
    ReplacementTransform,
    Succession,
    SVGMobject,
    Text,
    UpdateFromAlphaFunc,
    VGroup,
    config,
)
from scene_registry.scenes_svg import (
    apply_focus_zoom_box,
    box_inside,
    boxes_overlap_area,
    card_body_source_lines,
    card_bullet_glyph,
    card_text_is_cjk_heavy,
    float_shift_limit,
    focus_zoom_plan,
    parse_svg_document,
    pulse_scale_cap,
    resolve_svg_path,
    stage_indexes_for_beat,
    wrap_svg_card_body_lines,
    wrap_svg_card_lines,
)

from .primitives import _Board, _ordinal_label_height, _safe_limits, _shape_title, font_for
from .spec import GOLD, NAVY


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


def _fit_picture_in_room(picture, room_top: float):
    """Contain-fit the SVG into the caption-safe box under ``room_top``."""
    left, right, bot, _top = _safe_limits()
    room_w = (right - left) * 0.92
    room_h = max(0.4, room_top - bot)
    imported_h = float(picture.height) if float(picture.height) > 0 else 1.0
    factor = 1.0
    if float(picture.width) > room_w > 0:
        factor = min(factor, room_w / float(picture.width))
    if float(picture.height) > room_h > 0:
        factor = min(factor, room_h / float(picture.height))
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


_CARD_SWAP_S = 0.30
_CARD_SLATE = "#3E4C59"
_CARD_HEAD_SIZE = 54
_CARD_BODY_DELTA = 6
_CARD_BAND_GAP = 0.16
_CARD_EDGE_PAD = 0.04
# 9:16 cards keep the headline the previous budget allowed, then use a smaller
# body and tighter band padding so the saved height goes to the SVG stage.
_PORTRAIT_BODY_MIN = 20
_PORTRAIT_BAND_GAP = 0.06
_PORTRAIT_EDGE_PAD = 0.01
_PORTRAIT_BODY_BUFF = 0.04
_PORTRAIT_HEAD_FLOOR = 32
_PORTRAIT_BULLET_SCALE = 0.46
_PORTRAIT_BULLET_GAP = 0.42
_PORTRAIT_LEGACY_BODY_DELTA = 6
_PORTRAIT_LEGACY_BAND_GAP = 0.16
_PORTRAIT_LEGACY_EDGE_PAD = 0.04


def _is_portrait_frame() -> bool:
    pw = int(getattr(config, "pixel_width", 0) or 0)
    ph = int(getattr(config, "pixel_height", 0) or 0)
    return ph > pw > 0


def _card_glyph(text: str, latin: str, cjk: str, size: int, *, bold: bool, color: str):
    shown = text or " "
    return Text(
        shown,
        font=font_for(shown, latin, cjk),
        font_size=size,
        color=color,
        weight=BOLD if bold else NORMAL,
    )


def _wrap_card_lines(
    text: str,
    latin: str,
    cjk: str,
    size: int,
    cap: float,
    *,
    bold: bool = False,
    color: str = NAVY,
) -> list[str]:
    cache: dict[str, float] = {}

    def width_of(sample: str) -> float:
        if sample not in cache:
            cache[sample] = float(_card_glyph(sample, latin, cjk, size, bold=bold, color=color).width)
        return cache[sample]

    return wrap_svg_card_lines(text, cap, width_of, cjk_heavy=card_text_is_cjk_heavy(text))


def _line_block(
    lines: list[str],
    latin: str,
    cjk: str,
    size: int,
    floor: float,
    cap: float | None = None,
    *,
    bold: bool = False,
    color: str = NAVY,
    buff: float = 0.08,
    align_left: bool = False,
):
    glyphs = [_card_glyph(line, latin, cjk, size, bold=bold, color=color) for line in lines]
    block = VGroup(*glyphs) if glyphs else VGroup(_card_glyph(" ", latin, cjk, size, bold=bold, color=color))
    if len(glyphs) > 1:
        if align_left:
            block.arrange(DOWN, buff=buff, aligned_edge=LEFT)
        else:
            block.arrange(DOWN, buff=buff, center=True)
    elif glyphs:
        block = glyphs[0]
    if float(block.height) > 0 and glyphs:
        line_h = min(float(glyph.height) for glyph in glyphs if float(glyph.height) > 0)
        if line_h < floor:
            scale = floor / line_h
            if cap is None or float(block.width) * scale <= cap + 0.02:
                block.scale(scale)
    block.vf_card_size = size
    block.vf_card_bold = bold
    block.vf_card_color = color
    block.vf_line_count = max(1, len(lines))
    return block


def _fit_block_width(block, cap: float, floor: float) -> float:
    line_count = max(1, int(getattr(block, "vf_line_count", 1) or 1))
    line_h = float(block.height) / float(line_count)
    if float(block.width) > cap > 0 and line_h > 0:
        scale = cap / float(block.width)
        if line_h * scale + 1e-3 >= floor:
            block.scale(scale)
            line_h *= scale
    return line_h


def _headline_block(text: str, latin: str, cjk: str, size: int, cap: float, floor: float):
    lines = _wrap_card_lines(text, latin, cjk, size, cap, bold=True, color=NAVY) or [" "]
    block = _line_block(lines, latin, cjk, size, floor, cap, bold=True, color=NAVY)
    _fit_block_width(block, cap, floor)
    return block


def _body_row(
    marker: str,
    text: str,
    continuation: bool,
    latin: str,
    cjk: str,
    size: int,
    line_h: float | None = None,
):
    glyph = _card_glyph(text, latin, cjk, size, bold=False, color=_CARD_SLATE)
    if not marker:
        return glyph
    lead = _card_glyph(card_bullet_glyph(marker) or "•", latin, cjk, size, bold=False, color=_CARD_SLATE)
    # Use one shared line height so a descender cannot widen the bullet gap
    # on only one row and break the hanging indent.
    ref_h = float(line_h) if line_h and line_h > 0 else float(glyph.height)
    target_h = max(0.05, ref_h * _PORTRAIT_BULLET_SCALE)
    if float(lead.height) > 0:
        lead.scale(target_h / float(lead.height))
    gap = max(0.08, ref_h * _PORTRAIT_BULLET_GAP)
    if continuation:
        lead.set_opacity(0.0)
    row = VGroup(lead, glyph)
    # Center the dot on the word midline and keep a visible gap after it.
    row.arrange(RIGHT, buff=gap)
    lead.set_y(float(glyph.get_center()[1]))
    row.vf_bullet_text = glyph
    row.vf_bullet_mark = lead
    row.vf_bullet_gap = gap
    return row


def _body_block(text: str, latin: str, cjk: str, size: int, cap: float, floor: float):
    raw = str(text or "").strip()
    if not raw:
        return None
    cache: dict[str, float] = {}

    def width_of(sample: str) -> float:
        if sample not in cache:
            cache[sample] = float(
                _card_glyph(sample, latin, cjk, size, bold=False, color=_CARD_SLATE).width
            )
        return cache[sample]

    rows = wrap_svg_card_body_lines(raw, cap, width_of)
    if not rows:
        return None
    structured = any(marker or continuation for marker, _piece, continuation in rows) or len(
        card_body_source_lines(raw)
    ) > 1
    if structured:
        ref_h = float(_card_glyph("Mg", latin, cjk, size, bold=False, color=_CARD_SLATE).height)
        glyphs = [
            _body_row(marker, piece, continuation, latin, cjk, size, line_h=ref_h)
            for marker, piece, continuation in rows
        ]
        block = VGroup(*glyphs)
        if len(glyphs) > 1:
            block.arrange(DOWN, buff=_PORTRAIT_BODY_BUFF, aligned_edge=LEFT)
        else:
            block = glyphs[0]
        block.vf_card_size = size
        block.vf_card_bold = False
        block.vf_card_color = _CARD_SLATE
        block.vf_line_count = max(1, len(rows))
        block.vf_point_form = True
        # Measure the words, not the bullet or a short mark. A tiny marker
        # would otherwise scale the whole point-form block far past the floor.
        text_heights = [
            float(getattr(row, "vf_bullet_text", row).height)
            for row in glyphs
            if float(getattr(row, "vf_bullet_text", row).height) > 0
        ]
        line_h = min(text_heights) if text_heights else float(block.height)
        if line_h < floor * 0.92:
            scale = (floor * 0.92) / line_h
            if float(block.width) * scale <= cap + 0.02:
                block.scale(scale)
    else:
        lines = [piece for _marker, piece, _cont in rows]
        block = _line_block(lines, latin, cjk, size, floor * 0.92, cap, bold=False, color=_CARD_SLATE)
        block.vf_point_form = False
    _fit_block_width(block, cap, floor * 0.92)
    return block


def _card_mobject(card: dict, latin: str, cjk: str, cap: float, max_h: float):
    """Stacked landscape card: bold headline over muted body, never below the title floor."""
    headline = str((card or {}).get("headline") or "").strip() or " "
    body = str((card or {}).get("body") or "").strip()
    floor = _ordinal_label_height()
    size = _CARD_HEAD_SIZE
    chosen = None
    while size >= 16:
        body_size = max(16, size - _CARD_BODY_DELTA) if body else size
        head = _headline_block(headline, latin, cjk, size, cap, floor)
        parts = [head]
        body_mob = _body_block(body, latin, cjk, body_size, cap, floor) if body else None
        if body_mob is not None:
            parts.append(body_mob)
        block = VGroup(*parts)
        if len(parts) > 1:
            block.arrange(DOWN, buff=0.12, center=True)
        line_h = float(head.height) / max(1, int(getattr(head, "vf_line_count", 1) or 1))
        if float(block.width) > cap > 0 and line_h > 0:
            scale = cap / float(block.width)
            if line_h * scale + 1e-3 >= floor:
                block.scale(scale)
                line_h *= scale
        fits = float(block.width) <= cap + 0.02 and float(block.height) <= max_h + 0.02
        above_floor = line_h + 1e-3 >= floor
        block.vf_headline = head
        block.vf_body = body_mob
        if above_floor:
            chosen = block
            if fits:
                return block
        else:
            break
        size -= 2
    if chosen is None:
        head = _headline_block(headline, latin, cjk, _CARD_HEAD_SIZE, cap, floor)
        chosen = VGroup(head)
        chosen.vf_headline = head
        chosen.vf_body = None
    return chosen


def _portrait_card_metrics(
    cards: list,
    latin: str,
    cjk: str,
    cap: float,
    size: int,
    body_size: int,
    floor: float,
) -> tuple[bool, float, float]:
    worst_head = 0.0
    worst_body = 0.0
    for card in cards:
        if not isinstance(card, dict):
            continue
        headline = str(card.get("headline") or "").strip() or " "
        body = str(card.get("body") or "").strip()
        head = _headline_block(headline, latin, cjk, size, cap, floor)
        line_h = float(head.height) / max(1, int(getattr(head, "vf_line_count", 1) or 1))
        if line_h + 1e-3 < floor or float(head.width) > cap + 0.02:
            return False, worst_head, worst_body
        worst_head = max(worst_head, float(head.height))
        if body:
            body_mob = _body_block(body, latin, cjk, body_size, cap, floor)
            if body_mob is None:
                continue
            body_line = float(body_mob.height) / max(1, int(getattr(body_mob, "vf_line_count", 1) or 1))
            if body_line + 1e-3 < floor * 0.92 or float(body_mob.width) > cap + 0.02:
                return False, worst_head, worst_body
            worst_body = max(worst_body, float(body_mob.height))
    return True, worst_head, worst_body


def _choose_portrait_card_size(cards: list, latin: str, cjk: str, cap: float) -> tuple[int, int]:
    """Largest headline that leaves a middle plate, then a smaller portrait body."""
    floor = _ordinal_label_height()
    _left, _right, bot, top = _safe_limits()
    safe_h = max(0.8, top - bot)
    min_plate = 1.0
    size = _CARD_HEAD_SIZE
    chosen = size
    floor_ok = None
    # Choose the headline with the previous body and padding budget. A smaller
    # body must not buy a larger headline, or the SVG stage would shrink.
    while size >= 16:
        legacy_body = max(16, size - _PORTRAIT_LEGACY_BODY_DELTA)
        heads_ok, worst_head, worst_body = _portrait_card_metrics(
            cards, latin, cjk, cap, size, legacy_body, floor
        )
        # Short keyword bodies must not buy a larger headline. Keep the
        # previous two-line body allowance so the saved height stays in the stage.
        reserved = _body_block("Mg\nMg", latin, cjk, legacy_body, cap, floor)
        if reserved is not None:
            worst_body = max(worst_body, float(reserved.height))
        chosen = size
        if heads_ok and floor_ok is None:
            floor_ok = size
        budget = (
            worst_head
            + worst_body
            + (2.0 * _PORTRAIT_LEGACY_BAND_GAP)
            + min_plate
            + (2.0 * _PORTRAIT_LEGACY_EDGE_PAD)
        )
        if heads_ok and budget <= safe_h + 0.02:
            break
        if not heads_ok and floor_ok is not None:
            chosen = floor_ok
            break
        size -= 2
    else:
        chosen = floor_ok or chosen
    if floor_ok is not None and chosen < 16:
        chosen = floor_ok
    body_size = _portrait_body_size(cards, latin, cjk, cap, chosen, floor)
    # Short cards can still pick a huge headline. Step down, but not below the
    # portrait headline floor, until the smaller body leaves a taller SVG band.
    target_band = max(1.0, safe_h * 0.52)
    while chosen > 32:
        body_size = _portrait_body_size(cards, latin, cjk, cap, chosen, floor)
        body_ok, worst_head, worst_body = _portrait_card_metrics(
            cards, latin, cjk, cap, chosen, body_size, floor
        )
        band = safe_h - worst_head - worst_body - (2.0 * _PORTRAIT_BAND_GAP) - (2.0 * _PORTRAIT_EDGE_PAD)
        if body_ok and band + 1e-3 >= target_band:
            break
        chosen -= 2
    # Short 9:16 headlines should stay on one line when a modest step-down
    # lets them fit. Long headlines that still wrap at the floor keep wrapping.
    while chosen > _PORTRAIT_HEAD_FLOOR:
        if _portrait_short_headlines_fit_one_line(cards, latin, cjk, cap, chosen):
            break
        chosen -= 2
    body_size = _portrait_body_size(cards, latin, cjk, cap, chosen, floor)
    return chosen, body_size


def _portrait_short_headlines_fit_one_line(
    cards: list,
    latin: str,
    cjk: str,
    cap: float,
    size: int,
) -> bool:
    """True when every headline that can be one line at the floor is one line now."""
    for card in cards:
        if not isinstance(card, dict):
            continue
        headline = str(card.get("headline") or "").strip() or " "
        floor_lines = _wrap_card_lines(
            headline, latin, cjk, _PORTRAIT_HEAD_FLOOR, cap, bold=True, color=NAVY
        ) or [" "]
        if len(floor_lines) > 1:
            continue
        lines = _wrap_card_lines(headline, latin, cjk, size, cap, bold=True, color=NAVY) or [" "]
        if len(lines) > 1:
            return False
    return True


def _portrait_body_size(cards: list, latin: str, cjk: str, cap: float, head_size: int, floor: float) -> int:
    """Smallest portrait body that stays above the phone floor."""
    body_size = _PORTRAIT_BODY_MIN
    while body_size + 2 < head_size:
        body_ok, _head_h, _body_h = _portrait_card_metrics(
            cards, latin, cjk, cap, head_size, body_size, floor
        )
        if body_ok:
            return body_size
        body_size += 2
    return max(16, head_size - 2)


def _place_card(block, top: float, left: float, right: float, pad: float = _CARD_EDGE_PAD):
    block.move_to([(left + right) / 2.0, top - float(block.height) / 2.0 - pad, 0])
    return block


def _place_body(block, bot: float, left: float, right: float, pad: float = _CARD_EDGE_PAD):
    if block is None:
        return None
    block.move_to([(left + right) / 2.0, bot + float(block.height) / 2.0 + pad, 0])
    return block


def _fit_picture_in_band(picture, band_top: float, band_bot: float):
    """Contain-fit the SVG into a vertical band. Does not crop or stretch."""
    left, right, _bot, _top = _safe_limits()
    room_w = (right - left) * 0.92
    room_h = max(0.4, band_top - band_bot)
    imported_h = float(picture.height) if float(picture.height) > 0 else 1.0
    factor = 1.0
    if float(picture.width) > room_w > 0:
        factor = min(factor, room_w / float(picture.width))
    if float(picture.height) > room_h > 0:
        factor = min(factor, room_h / float(picture.height))
    grow = min(
        room_w / float(picture.width) if float(picture.width) > 0 else 1.0,
        room_h / float(picture.height) if float(picture.height) > 0 else 1.0,
    )
    if grow > 1.01:
        factor = grow * 0.92
    if abs(factor - 1.0) > 0.001:
        picture.scale(factor)
    picture.move_to([(left + right) / 2.0, (band_bot + band_top) / 2.0, 0])
    display_scale = float(picture.height) / imported_h if imported_h else 1.0
    return display_scale


def _boxes_overlap(a, b, gap: float = 0.06) -> bool:
    return not (
        float(a.get_right()[0]) + gap <= float(b.get_left()[0])
        or float(b.get_right()[0]) + gap <= float(a.get_left()[0])
        or float(a.get_top()[1]) + gap <= float(b.get_bottom()[1])
        or float(b.get_top()[1]) + gap <= float(a.get_bottom()[1])
    )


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


_DIM_OPACITY = 0.25
_SLIDE_SHIFT = 0.28
_HOLD_MIN_S = 0.42
_INDICATE_SCALE = 1.08


def _choreography_active(labels: dict) -> bool:
    labels = labels or {}
    return any(key in labels for key in ("focus", "restore_all_on_last", "stage_moves"))


def _stage_move_entry(labels: dict, index: int) -> dict:
    default_move = str((labels or {}).get("reveal") or "write")
    rows = (labels or {}).get("stage_moves")
    entry = rows[index] if isinstance(rows, list) and index < len(rows) and isinstance(rows[index], dict) else {}
    move = str(entry.get("move") or default_move)
    zoom = str(entry.get("zoom") or "none")
    hold = str(entry.get("hold") or "none")
    found = {"move": move, "zoom": zoom, "hold": hold}
    morph = str(entry.get("morph_from") or "").strip()
    if morph:
        found["morph_from"] = morph
    return found


def _mob_box(mob) -> tuple[float, float, float, float]:
    if mob is None or not len(mob):
        return (0.0, 0.0, 0.0, 0.0)
    return (
        float(mob.get_left()[0]),
        float(mob.get_right()[0]),
        float(mob.get_bottom()[1]),
        float(mob.get_top()[1]),
    )


def _band_box(scene) -> tuple[float, float, float, float]:
    band = getattr(scene, "vf_band", None)
    if isinstance(band, (list, tuple)) and len(band) == 4:
        return (float(band[0]), float(band[1]), float(band[2]), float(band[3]))
    left, right, bot, top = _safe_limits()
    return (left, right, bot, top)


def _entrance_anims(group, mode: str, band: tuple[float, float, float, float]):
    if not len(group):
        return []
    if mode == "fade":
        return [FadeIn(group)]
    if mode == "grow":
        try:
            group.set_opacity(1.0)
        except Exception:
            pass
        return [GrowFromCenter(group)]
    if mode in {"slide_up", "slide_left", "slide_right"}:
        left, right, bot, top = band
        room = min(max(right - left, 0.2), max(top - bot, 0.2))
        shift = min(_SLIDE_SHIFT, room * 0.12)
        direction = UP if mode == "slide_up" else (LEFT if mode == "slide_left" else RIGHT)
        return [FadeIn(group, shift=direction * shift)]
    if mode == "trace":
        for mob in group.get_family():
            if mob.submobjects:
                continue
            try:
                mob.set_fill(opacity=0.0)
            except Exception:
                pass
            try:
                mob.set_stroke(opacity=1.0)
            except Exception:
                pass
        return [Create(group)]
    for mob in group.get_family():
        if mob.submobjects:
            continue
        try:
            mob.set_stroke(opacity=1.0)
        except Exception:
            pass
    return [DrawBorderThenFill(group, stroke_width=_group_stroke_width(group))]


def _picture_home(picture) -> dict:
    return {
        "center": picture.get_center().copy(),
        "height": float(picture.height) if float(picture.height) > 0 else 1.0,
        "width": float(picture.width) if float(picture.width) > 0 else 1.0,
    }


def _leaf_opacity_rows(group) -> list[tuple]:
    rows = []
    for mob in group.get_family():
        if mob.submobjects:
            continue
        try:
            fill = float(mob.get_fill_opacity())
        except Exception:
            fill = 1.0
        try:
            stroke = float(mob.get_stroke_opacity())
        except Exception:
            stroke = 1.0
        rows.append((mob, fill, stroke))
    return rows


def _apply_opacity_factor(rows: list[tuple], factor: float) -> None:
    scale = max(0.0, min(1.0, float(factor)))
    for mob, fill, stroke in rows:
        try:
            mob.set_fill(opacity=float(fill) * scale)
        except Exception:
            pass
        try:
            mob.set_stroke(opacity=float(stroke) * scale)
        except Exception:
            pass


def _with_run_time(anim, seconds: float):
    """Apply a run time to both Animation objects and ``.animate`` builders."""
    from manim.animation.animation import prepare_animation

    built = prepare_animation(anim)
    built.set_run_time(float(seconds))
    return built


def _card_swap_animation(card_anims: list, swap: float):
    """Fade outgoing card text out before the incoming card text fades in.

    A beat switch used to play FadeOut and FadeIn together, so both headlines
    occupied the same band. Keep the whole swap inside ``swap`` seconds.
    """
    anims = list(card_anims or [])
    if not anims:
        return None
    outs = [anim for anim in anims if isinstance(anim, FadeOut)]
    ins = [anim for anim in anims if isinstance(anim, FadeIn)]
    other = [anim for anim in anims if not isinstance(anim, (FadeOut, FadeIn))]
    if outs and ins and not other:
        half = max(float(swap) / 2.0, 1e-3)
        return Succession(
            AnimationGroup(*[_with_run_time(anim, half) for anim in outs]),
            AnimationGroup(*[_with_run_time(anim, half) for anim in ins]),
        )
    if len(anims) == 1:
        return _with_run_time(anims[0], swap)
    return AnimationGroup(*[_with_run_time(anim, swap) for anim in anims])


def _opacity_factor_anim(group, rows: list[tuple], start: float, target: float):
    """Fade a stage by scaling its current fill and stroke, without moving points."""
    start_f = max(0.0, min(1.0, float(start)))
    target_f = max(0.0, min(1.0, float(target)))

    def update(mob, alpha):
        _apply_opacity_factor(rows, start_f + (target_f - start_f) * float(alpha))
        _ = mob

    return UpdateFromAlphaFunc(group, update)


def _snapshot_stage_opacity(stages) -> list[list[tuple]]:
    saved: list[list[tuple]] = []
    for group in stages:
        rows = []
        for mob in group.get_family():
            if mob.submobjects:
                continue
            try:
                fill = float(mob.get_fill_opacity())
            except Exception:
                fill = 1.0
            try:
                stroke = float(mob.get_stroke_opacity())
            except Exception:
                stroke = 1.0
            rows.append((mob, fill, stroke))
        saved.append(rows)
    return saved


def _restore_stage_opacity(saved: list[tuple]) -> None:
    for mob, fill, stroke in saved:
        try:
            mob.set_fill(opacity=fill)
        except Exception:
            pass
        try:
            mob.set_stroke(opacity=stroke)
        except Exception:
            pass


def _hide_stage_groups(stages) -> None:
    """Keep unrevealed SVG leaves invisible so a picture zoom cannot leak them."""
    for group in stages:
        if not len(group):
            continue
        try:
            group.set_opacity(0.0)
        except Exception:
            for mob in group.get_family():
                if mob.submobjects:
                    continue
                try:
                    mob.set_opacity(0.0)
                except Exception:
                    pass


class SvgReveal(_Board):
    """Reveal an SVG one narration stage at a time, then hold."""

    def construct(self):
        labels = self.vf_labels or {}
        cards = labels.get("cards")
        if isinstance(cards, list) and cards:
            self._construct_cards(labels, cards)
            return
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
        left, right, bot, top = _safe_limits()
        room_top = top
        if title_text:
            room_top = float(title.get_bottom()[1]) - 0.28
        self.vf_title = title
        self.vf_picture = picture
        self.vf_stages = stages
        self.vf_band = (left, right, bot, room_top)
        self.vf_picture_home = _picture_home(picture)
        steps = max(1, int(labels.get("steps") or len(self.vf_durations) or 1))
        if len(stages) < steps:
            stages = stages + [VGroup() for _ in range(steps - len(stages))]
        if _choreography_active(labels):
            self.vf_stage_timing = []
            self.vf_layout_log = []
            self.add(picture)
            self.vf_stage_opacity = _snapshot_stage_opacity(stages)
            _hide_stage_groups(stages)
            self._play_choreographed_stages(
                labels,
                stages,
                steps,
                extra_first=[FadeIn(title)] if title_text else [],
            )
            _ = (NAVY, config)
            return
        for index in range(steps):
            anims = []
            if index == 0 and title_text:
                anims.append(FadeIn(title))
            bucket = stages[index] if index < len(stages) else VGroup()
            anims.extend(_reveal_anims(bucket, mode))
            self.spend(index, *anims)
        _ = (NAVY, config)

    def _construct_cards(self, labels: dict, cards: list):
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
        left, right, bot, top = _safe_limits()
        cap = (right - left) * 0.92
        portrait = _is_portrait_frame()
        headlines: list = []
        bodies: list = []
        placed = []
        if portrait:
            head_size, body_size = _choose_portrait_card_size(cards, latin, cjk, cap)
            floor = _ordinal_label_height()
            for card in cards:
                headline = str((card or {}).get("headline") or "").strip() or " "
                body = str((card or {}).get("body") or "").strip()
                head = _headline_block(headline, latin, cjk, head_size, cap, floor)
                body_mob = _body_block(body, latin, cjk, body_size, cap, floor)
                headlines.append(_place_card(head, top, left, right, _PORTRAIT_EDGE_PAD))
                bodies.append(
                    _place_body(body_mob, bot, left, right, _PORTRAIT_EDGE_PAD) if body_mob is not None else None
                )
            tallest_head_bottom = min(float(mob.get_bottom()[1]) for mob in headlines)
            body_tops = [float(mob.get_top()[1]) for mob in bodies if mob is not None]
            band_top = tallest_head_bottom - _PORTRAIT_BAND_GAP
            band_bot = (max(body_tops) + _PORTRAIT_BAND_GAP) if body_tops else (bot + _PORTRAIT_BAND_GAP)
            if band_top - band_bot < 0.4:
                band_top = tallest_head_bottom - 0.08
                band_bot = (max(body_tops) + 0.08) if body_tops else (bot + 0.08)
            display_scale = _fit_picture_in_band(picture, band_top, band_bot)
            restore_svg_display_style(picture, resolved, display_scale)
            self.vf_band = (left, right, band_bot, band_top)
            for head, body_mob in zip(headlines, bodies):
                card = VGroup(head, body_mob) if body_mob is not None else VGroup(head)
                card.vf_headline = head
                card.vf_body = body_mob
                placed.append(card)
        else:
            # Keep the contain-fit plate a titled beat would use, then place cards
            # in leftover caption-safe space. Refit only when a card would collide.
            display_scale = _fit_picture(picture, title, True)
            restore_svg_display_style(picture, resolved, display_scale)
            plate_top = float(picture.get_top()[1])
            room_above = max(0.4, top - plate_top - 0.10)
            built = [_card_mobject(card, latin, cjk, cap, room_above) for card in cards]
            tallest = max(built, key=lambda mob: float(mob.height))
            _place_card(tallest, top, left, right)
            collide = _boxes_overlap(tallest, picture) or float(tallest.get_bottom()[1]) < bot
            if collide:
                picture = SVGMobject(
                    str(resolved),
                    should_center=True,
                    use_svg_cache=False,
                )
                card_h = max(float(mob.height) for mob in built)
                room_top = top - card_h - 0.28
                display_scale = _fit_picture_in_room(picture, room_top)
                restore_svg_display_style(picture, resolved, display_scale)
                room_above = max(0.4, top - float(picture.get_top()[1]) - 0.10)
                built = [_card_mobject(card, latin, cjk, cap, max(room_above, card_h)) for card in cards]
            for mob in built:
                placed.append(_place_card(mob, top, left, right))
                headlines.append(getattr(mob, "vf_headline", mob))
                bodies.append(getattr(mob, "vf_body", None))
            plate_top = float(picture.get_top()[1])
            self.vf_band = (left, right, bot, min(top, plate_top + 0.02))
        stages = _stage_groups(picture, labels)
        mode = str(labels.get("reveal") or "write")
        self.vf_title = placed[0]
        self.vf_picture = picture
        self.vf_stages = stages
        self.vf_cards = placed
        self.vf_headlines = headlines
        self.vf_bodies = bodies
        self.vf_card_events = []
        self.vf_picture_home = _picture_home(picture)
        if not hasattr(self, "vf_band"):
            self.vf_band = (left, right, bot, top)
        steps = max(1, int(labels.get("steps") or len(self.vf_durations) or 1))
        if len(stages) < steps:
            stages = stages + [VGroup() for _ in range(steps - len(stages))]
        current_head = None
        current_body = None
        current = None
        self.vf_card_timing = []
        choreographed = _choreography_active(labels)
        if choreographed:
            self.vf_stage_timing = []
            self.vf_layout_log = []
            self.add(picture)
            self.vf_stage_opacity = _snapshot_stage_opacity(stages)
            self.vf_opacity_base = dict[int, list[tuple]]()
            self.vf_opacity_factor = dict[int, float]()
            self.vf_consumed = set[int]()
            self.vf_revealed = list[int]()
            _hide_stage_groups(stages)
        for index in range(steps):
            card = placed[index] if index < len(placed) else placed[-1]
            head = headlines[index] if index < len(headlines) else headlines[-1]
            body_mob = bodies[index] if index < len(bodies) else bodies[-1]
            card_anims = []
            if current_head is None:
                card_anims.append(FadeIn(head))
                if body_mob is not None:
                    card_anims.append(FadeIn(body_mob))
            elif head is not current_head or body_mob is not current_body:
                # Outgoing text is listed first so the swap helper can fade it
                # out completely before the next headline and body fade in.
                card_anims.append(FadeOut(current_head))
                if current_body is not None:
                    card_anims.append(FadeOut(current_body))
                card_anims.append(FadeIn(head))
                if body_mob is not None:
                    card_anims.append(FadeIn(body_mob))
            current_head = head
            current_body = body_mob
            current = card
            headline = ""
            body_text = ""
            if index < len(cards) and isinstance(cards[index], dict):
                headline = str(cards[index].get("headline") or "")
                body_text = str(cards[index].get("body") or "")
            self.vf_card_events.append({"stage": index, "headline": headline, "body": body_text})
            bucket = stages[index] if index < len(stages) else VGroup()
            if choreographed:
                timing = self._spend_choreographed_card_stage(
                    labels, stages, index, steps, card_anims
                )
                self.vf_card_timing.append(timing)
                self.vf_stage_timing.append(timing)
            else:
                reveal_anims = _reveal_anims(bucket, mode)
                self.vf_card_timing.append(
                    self._spend_card_stage(index, card_anims, reveal_anims)
                )
        self.vf_card = current
        _ = (NAVY, config)

    def _play_choreographed_stages(self, labels, stages, steps, extra_first=None):
        extra_first = list(extra_first or [])
        self.vf_consumed = set[int]()
        self.vf_revealed = list[int]()
        self.vf_opacity_base = dict[int, list[tuple]]()
        self.vf_opacity_factor = dict[int, float]()
        ids = [str(item) for item in (labels.get("stages") or [])]
        for index in range(steps):
            extra = extra_first if index == 0 else []
            timing = self._spend_choreographed_stage(labels, stages, ids, index, steps, extra, card_anims=None)
            self.vf_stage_timing.append(timing)

    def _stage_id_map(self, labels, stages) -> dict:
        ids = [str(item) for item in (labels.get("stages") or [])]
        found = {}
        for index, group in enumerate(stages):
            if index < len(ids) and ids[index]:
                found[ids[index]] = group
        return found

    def _visible_stage_indexes(self, index: int) -> list[int]:
        consumed: set[int] = set(getattr(self, "vf_consumed", set()) or set())
        revealed: list[int] = list(getattr(self, "vf_revealed", []) or [])
        return [item for item in revealed if item not in consumed and item != index]

    def _picture_at_home(self) -> bool:
        picture = self.vf_picture
        home = getattr(self, "vf_picture_home", None) or _picture_home(picture)
        return (
            abs(float(picture.width) - float(home.get("width") or picture.width)) < 0.02
            and abs(float(picture.height) - float(home.get("height") or picture.height)) < 0.02
            and abs(float(picture.get_center()[0]) - float(home["center"][0])) < 0.02
            and abs(float(picture.get_center()[1]) - float(home["center"][1])) < 0.02
        )

    def _picture_reset_anims(self) -> list:
        if self._picture_at_home():
            return []
        picture = self.vf_picture
        home = getattr(self, "vf_picture_home", None) or _picture_home(picture)
        target_h = float(home.get("height") or picture.height or 1.0)
        current_h = float(picture.height) if float(picture.height) > 0 else 1.0
        factor = target_h / current_h if current_h else 1.0
        home_center = home["center"]
        return [
            picture.animate.scale(
                factor,
                about_point=picture.get_center(),
            ).move_to(home_center)
        ]

    def _snap_picture_home(self) -> None:
        if self._picture_at_home():
            return
        picture = self.vf_picture
        home = getattr(self, "vf_picture_home", None) or _picture_home(picture)
        saved = _snapshot_stage_opacity(getattr(self, "vf_stages", []) or [])
        current_h = float(picture.height) if float(picture.height) > 0 else 1.0
        target_h = float(home.get("height") or current_h)
        if current_h > 0 and abs(target_h / current_h - 1.0) > 0.001:
            picture.scale(target_h / current_h)
        picture.move_to(home["center"])
        for rows in saved:
            _restore_stage_opacity(rows)

    def _stage_base_rows(self, stages, index) -> list[tuple]:
        base = getattr(self, "vf_opacity_base", None)
        if not isinstance(base, dict):
            fresh: dict[int, list[tuple]] = {}
            self.vf_opacity_base = fresh
            base = fresh
        if index not in base and 0 <= index < len(stages) and len(stages[index]):
            base[index] = _leaf_opacity_rows(stages[index])
        return list(base.get(index) or [])

    def _opacity_factor(self, index: int) -> float:
        factors = getattr(self, "vf_opacity_factor", None)
        if not isinstance(factors, dict):
            fresh: dict[int, float] = {}
            self.vf_opacity_factor = fresh
            factors = fresh
        return float(factors.get(index, 1.0))

    def _set_opacity_factor(self, index: int, factor: float) -> None:
        factors = getattr(self, "vf_opacity_factor", None)
        if not isinstance(factors, dict):
            fresh: dict[int, float] = {}
            self.vf_opacity_factor = fresh
            factors = fresh
        factors[index] = max(0.0, min(1.0, float(factor)))

    def _opacity_to_anims(self, stages, indexes, target: float) -> list:
        anims = []
        for item in indexes:
            if not (0 <= item < len(stages) and len(stages[item])):
                continue
            start = self._opacity_factor(item)
            if abs(start - float(target)) < 1e-3:
                continue
            rows = self._stage_base_rows(stages, item)
            if not rows:
                continue
            anims.append(_opacity_factor_anim(stages[item], rows, start, target))
            self._set_opacity_factor(item, target)
        return anims

    def _text_boxes(self, index: int) -> list[tuple[float, float, float, float]]:
        boxes = []
        headlines = getattr(self, "vf_headlines", None) or []
        bodies = getattr(self, "vf_bodies", None) or []
        if headlines:
            head = headlines[index] if index < len(headlines) else headlines[-1]
            if head is not None:
                boxes.append(_mob_box(head))
        if bodies:
            body = bodies[index] if index < len(bodies) else bodies[-1]
            if body is not None:
                boxes.append(_mob_box(body))
        title = getattr(self, "vf_title", None)
        if title is not None and not headlines:
            boxes.append(_mob_box(title))
        return boxes

    def _needs_picture_reset(self, stages, index, entry) -> bool:
        zoom = str(entry.get("zoom") or "none")
        if zoom == "reset":
            return not self._picture_at_home()
        if zoom == "focus":
            return False
        bucket = stages[index] if index < len(stages) else VGroup()
        if not len(bucket) or self._picture_at_home():
            return False
        return not box_inside(_mob_box(bucket), _band_box(self), pad=-0.02)

    def _focus_zoom_anims(self, stages, index) -> list:
        picture = self.vf_picture
        bucket = stages[index] if index < len(stages) else VGroup()
        if not len(bucket):
            return []
        plan = focus_zoom_plan(
            _mob_box(bucket),
            (float(picture.get_center()[0]), float(picture.get_center()[1])),
            _band_box(self),
        )
        self.vf_zoom_plan = plan
        return [
            picture.animate.scale(
                plan["scale"],
                about_point=picture.get_center(),
            ).shift([plan["dx"], plan["dy"], 0.0])
        ]

    def _zoom_overflow_indexes(self, stages, index) -> list[int]:
        plan = getattr(self, "vf_zoom_plan", None)
        if not isinstance(plan, dict):
            return []
        picture = self.vf_picture
        center = (float(picture.get_center()[0]), float(picture.get_center()[1]))
        band = _band_box(self)
        text_boxes = self._text_boxes(index)
        overflow = []
        for item in self._visible_stage_indexes(index):
            if not (0 <= item < len(stages) and len(stages[item])):
                continue
            projected = apply_focus_zoom_box(_mob_box(stages[item]), center, plan)
            bleeds = (not box_inside(projected, band, pad=-0.02)) or any(
                boxes_overlap_area(projected, text, gap=0.02) for text in text_boxes
            )
            if bleeds:
                overflow.append(item)
        return overflow

    def _focus_anims(self, labels, stages, index, steps, skip=None) -> list:
        focus = str((labels or {}).get("focus") or "none")
        restore = bool((labels or {}).get("restore_all_on_last"))
        skipped = set(skip or [])
        previous = [item for item in self._visible_stage_indexes(index) if item not in skipped]
        anims = []
        if restore and index == steps - 1:
            remaining = [
                item
                for item in (getattr(self, "vf_revealed", []) or [])
                if item not in (getattr(self, "vf_consumed", set()) or set())
            ]
            anims.extend(self._opacity_to_anims(stages, remaining, 1.0))
        elif focus == "dim_previous" and previous:
            anims.extend(self._opacity_to_anims(stages, previous, _DIM_OPACITY))
        return anims

    def _entrance_for_stage(self, labels, stages, ids, index) -> list:
        entry = _stage_move_entry(labels, index)
        bucket = stages[index] if index < len(stages) else VGroup()
        saved = getattr(self, "vf_stage_opacity", None) or []
        if index < len(saved):
            _restore_stage_opacity(saved[index])
        morph = str(entry.get("morph_from") or "").strip()
        id_map = self._stage_id_map(labels, stages)
        if morph and morph in id_map and len(id_map[morph]) and len(bucket):
            prev = id_map[morph]
            try:
                consumed_index = ids.index(morph)
            except ValueError:
                consumed_index = None
            if consumed_index is not None:
                self.vf_consumed.add(consumed_index)
            return self._begin_morph(prev, bucket, index)
        return _entrance_anims(bucket, str(entry.get("move") or "write"), _band_box(self))

    def _begin_morph(self, prev, bucket, index: int) -> list:
        """Morph detached copies so shared SVG leaves in other stages stay still."""
        source = prev.copy()
        target = bucket.copy()
        try:
            prev.set_opacity(0.0)
        except Exception:
            pass
        try:
            bucket.set_opacity(0.0)
        except Exception:
            pass
        self.add(source)
        self.vf_morph_live = {
            "source": source,
            "target": target,
            "prev": prev,
            "bucket": bucket,
            "index": index,
        }
        return [ReplacementTransform(source, target)]

    def _finish_morph(self) -> None:
        live = getattr(self, "vf_morph_live", None)
        if not isinstance(live, dict):
            return
        for key in ("source", "target"):
            mob = live.get(key)
            if mob is None:
                continue
            # ReplacementTransform can leave the copy's leaves on the scene.
            # Those leaves paint under the plate, so the finished stage vanishes.
            for leaf in list(mob.get_family()):
                try:
                    self.remove(leaf)
                except Exception:
                    pass
            try:
                self.remove(mob)
            except Exception:
                pass
        prev = live.get("prev")
        if prev is not None:
            try:
                prev.set_opacity(0.0)
            except Exception:
                pass
        index = int(live.get("index") or 0)
        saved = getattr(self, "vf_stage_opacity", None) or []
        if 0 <= index < len(saved):
            _restore_stage_opacity(saved[index])
        bucket = live.get("bucket")
        if bucket is not None and len(bucket):
            # Put the finished stage back above the plate. Morph can leave its
            # leaves under the opaque SVG background, which hides the cup.
            self.add(bucket)
        self.vf_morph_live = {}

    def _record_layout(self, labels, stages, index, phase: str) -> None:
        picture = getattr(self, "vf_picture", None)
        bucket = stages[index] if index < len(stages) else VGroup()
        band = _band_box(self)
        active = _mob_box(bucket) if len(bucket) else (0.0, 0.0, 0.0, 0.0)
        headlines = getattr(self, "vf_headlines", None) or []
        bodies = getattr(self, "vf_bodies", None) or []
        head = headlines[index] if index < len(headlines) else (headlines[-1] if headlines else None)
        body = bodies[index] if index < len(bodies) else (bodies[-1] if bodies else None)
        title = getattr(self, "vf_title", None)
        row = {
            "stage": index,
            "phase": phase,
            "band": band,
            "active": active,
            "active_inside_band": box_inside(active, band, pad=0.0) if len(bucket) else True,
            "picture_center": (
                float(picture.get_center()[0]),
                float(picture.get_center()[1]),
            ) if picture is not None else (0.0, 0.0),
            "picture_height": float(picture.height) if picture is not None else 0.0,
        }
        if head is not None:
            head_box = _mob_box(head)
            row["headline"] = head_box
            row["active_overlaps_headline"] = boxes_overlap_area(active, head_box, gap=0.02) if len(bucket) else False
        if body is not None:
            body_box = _mob_box(body)
            row["body"] = body_box
            row["active_overlaps_body"] = boxes_overlap_area(active, body_box, gap=0.02) if len(bucket) else False
        if title is not None and not headlines:
            title_box = _mob_box(title)
            row["title"] = title_box
            row["active_overlaps_title"] = boxes_overlap_area(active, title_box, gap=0.02) if len(bucket) else False
        log = getattr(self, "vf_layout_log", None)
        if isinstance(log, list):
            log.append(row)
        _ = labels

    def _play_hold(self, stages, index, hold: str, rest: float) -> None:
        fps = max(float(config.frame_rate or 15), 1.0)
        frame = 1.0 / fps
        if rest <= 1e-3:
            return
        bucket = stages[index] if index < len(stages) else VGroup()
        if hold in {"", "none"} or not len(bucket) or rest < _HOLD_MIN_S:
            self.wait(rest)
            return
        band = _band_box(self)
        started = float(getattr(getattr(self, "renderer", None), "time", 0.0) or 0.0)
        if hold == "pulse":
            factor = pulse_scale_cap(_mob_box(bucket), band)
            half = min(0.36, rest / 2.0)
            if factor <= 1.001 or half < frame:
                self.wait(rest)
                return
            self.play(bucket.animate.scale(factor), run_time=half)
            self.play(bucket.animate.scale(1.0 / factor), run_time=half)
        elif hold == "float":
            amp = float_shift_limit(_mob_box(bucket), band)
            half = min(0.40, rest / 2.0)
            if amp <= 1e-3 or half < frame:
                self.wait(rest)
                return
            self.play(bucket.animate.shift(UP * amp), run_time=half)
            self._record_layout({}, stages, index, "float_peak")
            self.play(bucket.animate.shift(DOWN * amp), run_time=half)
        elif hold == "indicate":
            run = min(0.55, rest)
            if run < frame:
                self.wait(rest)
                return
            self.play(Indicate(bucket, scale_factor=_INDICATE_SCALE, color=GOLD), run_time=run)
        else:
            self.wait(rest)
            return
        elapsed = float(getattr(getattr(self, "renderer", None), "time", 0.0) or 0.0) - started
        leftover = rest - elapsed
        if leftover > 1e-3:
            self.wait(leftover)

    def _spend_choreographed_stage(
        self,
        labels,
        stages,
        ids,
        index: int,
        steps: int,
        extra_anims: list,
        card_anims: list | None,
    ) -> dict:
        total = self._stage_seconds(index)
        fps = max(float(config.frame_rate or 15), 1.0)
        frame = 1.0 / fps
        started = float(getattr(getattr(self, "renderer", None), "time", 0.0) or 0.0)
        entry = _stage_move_entry(labels, index)
        if total <= frame / 2:
            return {"stage": index, "swap_s": 0.0, "total_s": 0.0, "budget_s": total, "hold": entry.get("hold")}
        swap = 0.0
        card_anims = list(card_anims or [])
        if card_anims:
            swap = min(_CARD_SWAP_S, total)
            if swap < frame:
                swap = min(total, frame)
        move = min(total * 0.72, total)
        if total - move < frame:
            move = total
        move = max(move, frame)
        if move > total:
            move = total
        reset_first = self._needs_picture_reset(stages, index, entry)
        focus_zoom = str(entry.get("zoom") or "none") == "focus"
        split = reset_first or focus_zoom
        first_motion = (move * 0.5) if split else move
        second_motion = (move - first_motion) if split else 0.0
        if split and first_motion < frame:
            first_motion = min(move, frame)
            second_motion = max(0.0, move - first_motion)
        overflow: list[int] = []
        if focus_zoom:
            bucket = stages[index] if index < len(stages) else VGroup()
            if len(bucket):
                picture = self.vf_picture
                self.vf_zoom_plan = focus_zoom_plan(
                    _mob_box(bucket),
                    (float(picture.get_center()[0]), float(picture.get_center()[1])),
                    _band_box(self),
                )
                overflow = self._zoom_overflow_indexes(stages, index)
        entrance_anims = []
        entrance_anims.extend(extra_anims or [])
        entrance_anims.extend(self._focus_anims(labels, stages, index, steps, skip=overflow))
        # Fade stages that would leave the band before the picture scales, so a
        # growing plate cannot cross the headline or body during the zoom.
        entrance_anims.extend(self._opacity_to_anims(stages, overflow, 0.0))
        picture_anims = self._picture_reset_anims() if reset_first else []
        # Reset before the new stage draws, so a later entrance is not traced
        # off-screen. Focus zoom waits until the entrance has settled.
        first_anims = list(picture_anims) if reset_first else []
        if not reset_first:
            first_anims.extend(entrance_anims)
            first_anims.extend(self._entrance_for_stage(labels, stages, ids, index))
        plays = []
        swap_anim = _card_swap_animation(card_anims, swap)
        if swap_anim is not None:
            plays.append(swap_anim)
        for anim in first_anims:
            plays.append(_with_run_time(anim, first_motion if first_anims else move))
        if not plays:
            self.wait(total)
            played = total
        else:
            self.play(*plays)
            self._finish_morph()
            played = max(swap if card_anims else 0.0, first_motion if first_anims else 0.0)
            if reset_first:
                self._snap_picture_home()
                second_anims = list(entrance_anims)
                second_anims.extend(self._entrance_for_stage(labels, stages, ids, index))
                if second_anims and second_motion >= frame and played + second_motion <= total + 1e-6:
                    self.play(*[_with_run_time(anim, second_motion) for anim in second_anims])
                    played += second_motion
                elif second_anims:
                    brief = min(frame, max(0.0, total - played))
                    if brief > 0:
                        self.play(*[_with_run_time(anim, brief) for anim in second_anims])
                        played = min(total, played + brief)
                self._finish_morph()
            elif focus_zoom:
                zoom_anims = self._focus_zoom_anims(stages, index)
                if zoom_anims and second_motion >= frame and played + second_motion <= total + 1e-6:
                    self.play(*[_with_run_time(anim, second_motion) for anim in zoom_anims])
                    played += second_motion
                elif zoom_anims:
                    remain = max(0.0, total - played)
                    if remain >= frame:
                        self.play(*[_with_run_time(anim, remain) for anim in zoom_anims])
                        played += remain
                    else:
                        picture = self.vf_picture
                        plan = getattr(self, "vf_zoom_plan", None) or {"scale": 1.0, "dx": 0.0, "dy": 0.0}
                        picture.scale(float(plan.get("scale") or 1.0))
                        picture.shift([float(plan.get("dx") or 0.0), float(plan.get("dy") or 0.0), 0.0])
                        for item in overflow:
                            rows = self._stage_base_rows(stages, item)
                            _apply_opacity_factor(rows, 0.0)
                            self._set_opacity_factor(item, 0.0)
            if index not in self.vf_revealed:
                self.vf_revealed.append(index)
            if 0 <= index < len(stages) and len(stages[index]):
                self.vf_opacity_base[index] = _leaf_opacity_rows(stages[index])
                self._set_opacity_factor(index, 1.0)
            self._record_layout(labels, stages, index, "after_entrance")
            rest = total - played
            if rest > 1e-3:
                self._play_hold(stages, index, str(entry.get("hold") or "none"), rest)
            self._record_layout(labels, stages, index, "after_hold")
        ended = float(getattr(getattr(self, "renderer", None), "time", 0.0) or 0.0)
        # Keep the renderer clock locked to the authored stage budget.
        drift = total - max(0.0, ended - started)
        if drift > 1e-3:
            self.wait(drift)
            ended = float(getattr(getattr(self, "renderer", None), "time", 0.0) or 0.0)
        return {
            "stage": index,
            "swap_s": swap,
            "total_s": max(0.0, ended - started),
            "budget_s": total,
            "hold": entry.get("hold"),
            "zoom": entry.get("zoom"),
            "move": entry.get("move"),
        }

    def _spend_choreographed_card_stage(self, labels, stages, index, steps, card_anims) -> dict:
        ids = [str(item) for item in (labels.get("stages") or [])]
        if not hasattr(self, "vf_consumed"):
            self.vf_consumed = set[int]()
            self.vf_revealed = list[int]()
        return self._spend_choreographed_stage(
            labels, stages, ids, index, steps, extra_anims=[], card_anims=card_anims
        )

    def _stage_seconds(self, index: int) -> float:
        durs = getattr(self, "vf_durations", []) or []
        if 0 <= index < len(durs):
            return float(durs[index])
        return 0.0

    def _spend_card_stage(self, index: int, card_anims: list, reveal_anims: list) -> dict:
        """Swap cards in a short window, then keep the stage locked to vf_durations."""
        total = self._stage_seconds(index)
        fps = max(float(config.frame_rate or 15), 1.0)
        frame = 1.0 / fps
        started = float(getattr(getattr(self, "renderer", None), "time", 0.0) or 0.0)
        if total <= frame / 2:
            return {"stage": index, "swap_s": 0.0, "total_s": 0.0, "budget_s": total}
        swap = 0.0
        if card_anims:
            swap = min(_CARD_SWAP_S, total)
            if swap < frame:
                swap = min(total, frame)
        # Match _Board.spend pacing for the SVG reveal, using the full stage hold.
        move = min(total * 0.72, total)
        if total - move < frame:
            move = total
        move = max(move, frame)
        if move > total:
            move = total
        plays = []
        swap_anim = _card_swap_animation(card_anims, swap)
        if swap_anim is not None:
            plays.append(swap_anim)
        for anim in reveal_anims:
            anim.set_run_time(move)
            plays.append(anim)
        if not plays:
            self.wait(total)
        else:
            self.play(*plays)
            played = max(swap if card_anims else 0.0, move if reveal_anims else 0.0)
            rest = total - played
            if rest > 1e-3:
                self.wait(rest)
        ended = float(getattr(getattr(self, "renderer", None), "time", 0.0) or 0.0)
        return {
            "stage": index,
            "swap_s": swap,
            "total_s": max(0.0, ended - started),
            "budget_s": total,
        }
