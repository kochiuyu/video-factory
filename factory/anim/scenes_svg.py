"""Manim drawing for the file-driven ``svg_reveal`` scene."""

from __future__ import annotations

from pathlib import Path

from manim import (
    BOLD,
    DOWN,
    NORMAL,
    CapStyleType,
    DrawBorderThenFill,
    FadeIn,
    FadeOut,
    LineJointType,
    SVGMobject,
    Text,
    VGroup,
    config,
)
from scene_registry.scenes_svg import (
    card_text_is_cjk_heavy,
    parse_svg_document,
    resolve_svg_path,
    stage_indexes_for_beat,
    wrap_svg_card_lines,
)

from .primitives import _Board, _ordinal_label_height, _safe_limits, _shape_title, font_for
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
):
    glyphs = [_card_glyph(line, latin, cjk, size, bold=bold, color=color) for line in lines]
    block = VGroup(*glyphs) if glyphs else VGroup(_card_glyph(" ", latin, cjk, size, bold=bold, color=color))
    if len(glyphs) > 1:
        block.arrange(DOWN, buff=0.08, center=True)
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


def _body_block(text: str, latin: str, cjk: str, size: int, cap: float, floor: float):
    raw = str(text or "").strip()
    if not raw:
        return None
    lines = _wrap_card_lines(raw, latin, cjk, size, cap, bold=False, color=_CARD_SLATE)
    if not lines:
        return None
    block = _line_block(lines, latin, cjk, size, floor * 0.92, cap, bold=False, color=_CARD_SLATE)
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


def _choose_portrait_card_size(cards: list, latin: str, cjk: str, cap: float) -> tuple[int, int]:
    """Largest headline/body sizes that stay above the title floor and leave a middle plate."""
    floor = _ordinal_label_height()
    _left, _right, bot, top = _safe_limits()
    safe_h = max(0.8, top - bot)
    min_plate = 1.0
    size = _CARD_HEAD_SIZE
    chosen = (size, max(16, size - _CARD_BODY_DELTA))
    floor_ok = None
    while size >= 16:
        body_size = max(16, size - _CARD_BODY_DELTA)
        worst_head = 0.0
        worst_body = 0.0
        heads_ok = True
        for card in cards:
            if not isinstance(card, dict):
                continue
            headline = str(card.get("headline") or "").strip() or " "
            body = str(card.get("body") or "").strip()
            head = _headline_block(headline, latin, cjk, size, cap, floor)
            line_h = float(head.height) / max(1, int(getattr(head, "vf_line_count", 1) or 1))
            if line_h + 1e-3 < floor or float(head.width) > cap + 0.02:
                heads_ok = False
                break
            worst_head = max(worst_head, float(head.height))
            if body:
                body_mob = _body_block(body, latin, cjk, body_size, cap, floor)
                if body_mob is None:
                    continue
                body_line = float(body_mob.height) / max(1, int(getattr(body_mob, "vf_line_count", 1) or 1))
                if body_line + 1e-3 < floor * 0.92 or float(body_mob.width) > cap + 0.02:
                    heads_ok = False
                    break
                worst_body = max(worst_body, float(body_mob.height))
        chosen = (size, body_size)
        if heads_ok and floor_ok is None:
            floor_ok = chosen
        budget = worst_head + worst_body + (2.0 * _CARD_BAND_GAP) + min_plate + (2.0 * _CARD_EDGE_PAD)
        if heads_ok and budget <= safe_h + 0.02:
            return size, body_size
        if not heads_ok and floor_ok is not None:
            break
        size -= 2
    return floor_ok or chosen


def _place_card(block, top: float, left: float, right: float):
    block.move_to([(left + right) / 2.0, top - float(block.height) / 2.0 - _CARD_EDGE_PAD, 0])
    return block


def _place_body(block, bot: float, left: float, right: float):
    if block is None:
        return None
    block.move_to([(left + right) / 2.0, bot + float(block.height) / 2.0 + _CARD_EDGE_PAD, 0])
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
                headlines.append(_place_card(head, top, left, right))
                bodies.append(_place_body(body_mob, bot, left, right) if body_mob is not None else None)
            tallest_head_bottom = min(float(mob.get_bottom()[1]) for mob in headlines)
            body_tops = [float(mob.get_top()[1]) for mob in bodies if mob is not None]
            band_top = tallest_head_bottom - _CARD_BAND_GAP
            band_bot = (max(body_tops) + _CARD_BAND_GAP) if body_tops else (bot + _CARD_BAND_GAP)
            if band_top - band_bot < 0.4:
                band_top = tallest_head_bottom - 0.08
                band_bot = (max(body_tops) + 0.08) if body_tops else (bot + 0.08)
            display_scale = _fit_picture_in_band(picture, band_top, band_bot)
            restore_svg_display_style(picture, resolved, display_scale)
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
        stages = _stage_groups(picture, labels)
        mode = str(labels.get("reveal") or "write")
        self.vf_title = placed[0]
        self.vf_picture = picture
        self.vf_stages = stages
        self.vf_cards = placed
        self.vf_headlines = headlines
        self.vf_bodies = bodies
        self.vf_card_events = []
        steps = max(1, int(labels.get("steps") or len(self.vf_durations) or 1))
        if len(stages) < steps:
            stages = stages + [VGroup() for _ in range(steps - len(stages))]
        current_head = None
        current_body = None
        current = None
        self.vf_card_timing = []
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
                card_anims.append(FadeOut(current_head))
                card_anims.append(FadeIn(head))
                if current_body is not None:
                    card_anims.append(FadeOut(current_body))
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
            reveal_anims = _reveal_anims(bucket, mode)
            self.vf_card_timing.append(
                self._spend_card_stage(index, card_anims, reveal_anims)
            )
        self.vf_card = current
        _ = (NAVY, config)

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
        for anim in card_anims:
            anim.set_run_time(swap)
            plays.append(anim)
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
