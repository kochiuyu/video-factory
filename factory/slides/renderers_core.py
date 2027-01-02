"""Core text, card, step, formula, example, and takeaway renderers."""

from __future__ import annotations

from typing import Any
import re
from dataclasses import dataclass

from glyphs import (
    is_cjk,
    sanitize,
)
from langs import field_native
from slides import typography

from slides.spec import (
    LIVE_DUAL as DUAL,
    LIVE_SCALE as SCALE,
    W,
    _FOCUS,
    _SLIDE_CLEAR_CAPTION,
    frame_is_portrait,
    readable_floor,
)
from slides.fit import _record_landscape_fit, _record_layout_overflow, record_table_collision, record_table_paint_collision
from slides.typography import (
    _body_bold,
    _body_cap,
    _center,
    _font,
    _line_factor,
    _split_pair,
    _tight_height,
    draw_mixed,
    field2,
    fit_font,
    fitted_pair_layout,
    font_for,
    measure_pair,
    mixed_length,
    paint_pair,
    paint_pair_at,
    same_math,
    wrap,
    _BREAK_AFTER,
    _cjk_tokens,
    _shared_layouts,
)
from slides.canvas import (
    _active_outline,
    _blend,
    _content_bottom,
    _dim_ink,
    _fill_h,
    _legacy_reveal,
    _paint_title_kicker,
    _pair_reveal,
    _panel,
    _show,
    _tag,
    _title_card_top,
    resolve_kicker,
)


def _portrait_force_wrap(draw: Any, text: str, size: int, max_w: int, bold: bool) -> list[str]:
    """Wrap portrait copy, including equation lines that landscape keeps intact."""
    raw = sanitize(text or "")
    if not raw:
        return []
    font = font_for(raw, size, bold)
    lines = wrap(draw, raw, font, max_w, bold=bold) or [raw]
    out: list[str] = []
    for line in lines:
        if mixed_length(draw, line, size, bold) <= max_w:
            out.append(line)
            continue
        words = line.split()
        if len(words) <= 1:
            out.append(line)
            continue
        cur = ""
        for word in words:
            trial = word if not cur else f"{cur} {word}"
            if cur and mixed_length(draw, trial, size, bold) > max_w:
                out.append(cur)
                cur = word
            else:
                cur = trial
        if cur:
            out.append(cur)
    return out or [raw]


def _portrait_pair_layout(draw: Any, text: str, max_w: int, max_h: int, cap: int, floor: int, *, sub_ratio: float = 0.66, max_lines: int = 4, sub_max_lines: int = 3, bold: bool = True, role: str = 'body', record: bool = True) -> Any:
    """Fit a bilingual pair into a portrait box, wrapping overflow equations."""
    primary, secondary = _split_pair(text)
    if not primary and not secondary:
        return None
    max_w = max(40, int(max_w))
    max_h = max(24, int(max_h))
    floor = max(int(floor), readable_floor(role, floor))
    size = max(floor, int(cap))
    second_role = {"claim": "caption", "body": "caption", "formula": "caption", "title": "title_sub"}.get(role, role)
    s_floor = readable_floor(second_role, 16) if secondary else 0

    def build(sz: int, sub_sz: int | None = None) -> tuple[Any, ...]:
        ssz = 0
        if secondary:
            ssz = max(s_floor, int(sub_sz if sub_sz is not None else sz * sub_ratio))
        p_lines = _portrait_force_wrap(draw, primary, sz, max_w, bold) if primary else []
        s_lines = _portrait_force_wrap(draw, secondary, ssz, max_w, False) if secondary else []
        p_lh = int(sz * (1.24 if any(is_cjk(ch) for ch in primary) else 1.12))
        s_lh = int(ssz * (1.24 if any(is_cjk(ch) for ch in secondary) else 1.14)) if secondary else 0
        gap = max(8, int(sz * 0.2)) if (secondary and p_lines) else 0
        height = p_lh * max(1, len(p_lines) or 1) + gap + s_lh * len(s_lines)
        widest = max(
            [mixed_length(draw, ln, sz, bold) for ln in p_lines]
            + [mixed_length(draw, ln, ssz, False) for ln in s_lines]
            + [0]
        )
        return ssz, p_lines, s_lines, p_lh, s_lh, gap, height, widest

    ssz = 0
    p_lines: list[str] = []
    s_lines: list[str] = []
    p_lh = s_lh = gap = height = 0
    widest = 0.0
    while True:
        ssz, p_lines, s_lines, p_lh, s_lh, gap, height, widest = build(size)
        ok = (
            widest <= max_w
            and len(p_lines) <= max_lines
            and len(s_lines) <= sub_max_lines
            and height <= max_h
        )
        if ok or size <= floor:
            break
        size -= 2
    if secondary and ssz > s_floor:
        while ssz > s_floor and (
            any(mixed_length(draw, ln, ssz, False) > max_w for ln in s_lines)
            or len(s_lines) > sub_max_lines
            or height > max_h
        ):
            ssz -= 2
            ssz, p_lines, s_lines, p_lh, s_lh, gap, height, widest = build(size, ssz)
    if record:
        _record_landscape_fit(role, size)
        if secondary:
            from slides.spec import _SLIDE_LANG, _SLIDE_SECOND

            _record_landscape_fit(second_role, ssz, lang=_SLIDE_SECOND.get() or _SLIDE_LANG.get() or "?")
        reasons = []
        if widest > max_w:
            reasons.append("width")
        if len(p_lines) > max_lines or len(s_lines) > sub_max_lines:
            reasons.append("lines")
        if height > max_h:
            reasons.append("height")
        if reasons:
            _record_layout_overflow(role, "+".join(reasons), size)
    layout = fitted_pair_layout(
        p_lines, s_lines, size, ssz if secondary else 0,
        p_lh, s_lh if secondary else 0, gap, bold,
        role=role, primary=primary, secondary=secondary, width=widest,
    )
    layout["h"] = int(height)
    layout["w"] = widest
    return layout


def _portrait_shared_layouts(draw: Any, texts: Any, max_w: int, max_h: int, cap: int, floor: int, sub_ratio: float, max_lines: int, sub_max_lines: int = 3, bold: bool = True, role: str = 'body') -> Any:
    lays = [
        _portrait_pair_layout(
            draw, text, max_w, max_h, cap, floor,
            sub_ratio=sub_ratio, max_lines=max_lines, sub_max_lines=sub_max_lines,
            bold=bold, role=role, record=False,
        ) if text else None
        for text in texts
    ]
    sizes = [lay["size"] for lay in lays if lay]
    if not sizes:
        return lays, 0
    common = min(sizes)
    lays = [
        _portrait_pair_layout(
            draw, text, max_w, max_h, common, floor,
            sub_ratio=sub_ratio, max_lines=max_lines, sub_max_lines=sub_max_lines,
            bold=bold, role=role,
        ) if text else None
        for text in texts
    ]
    return lays, max(lay["h"] for lay in lays if lay)


def render_title_card(draw: Any, beat: dict[str, Any], lesson: dict[str, Any], code: str, theme: dict[str, Any], second: str | None = None) -> None:
    title = field2(beat, "title", code, second) or field2(lesson, "title", code, second)
    primary, secondary = _split_pair(title)
    max_w = W - 200
    kicker = resolve_kicker(beat, code)
    if second:
        other = resolve_kicker(beat, second)
        if other and other != kicker:
            kicker = f"{kicker}  {other}" if kicker else other
    kicker_label = ""
    ksize = 0
    if kicker:
        kicker_label = kicker.upper() if kicker.isascii() else kicker
        ksize = 26 if len(kicker_label) > 16 else 32
    # Measure the block, then center it vertically on the slide.
    if secondary:
        # One line as large as 140 / 64 when it fits; otherwise the old two-line fit.
        hook_one = 96 if frame_is_portrait() else 140
        hook_one_min = 64 if frame_is_portrait() else 100
        hook_two_min = 48 if frame_is_portrait() else 64
        hook_sub_min = 28 if frame_is_portrait() else 40
        hook_sub_floor = readable_floor("hook_sub") if frame_is_portrait() else 32
        hook_two_lines = 4 if frame_is_portrait() else 2
        hook_sub_lines = 3 if frame_is_portrait() else 2
        if mixed_length(draw, primary, hook_one, True) <= max_w:
            pf = fit_font(draw, primary, hook_one, max_w, True, hook_one_min, 1, role="hook_bilingual")
        else:
            pf = fit_font(draw, primary, DUAL["hook"][0], max_w, True, hook_two_min, hook_two_lines, role="hook_bilingual")
        main = int(getattr(pf, "size", hook_one_min) or hook_one_min)
        p_lines = wrap(draw, primary, pf, max_w, True) or [primary]
        sub_cap = max(DUAL["hook"][1], min(64, int(main * 0.46)))
        if mixed_length(draw, secondary, sub_cap, False) <= max_w:
            sf = fit_font(draw, secondary, sub_cap, max_w, False, hook_sub_min, 1, role="hook_sub")
        else:
            sf = fit_font(draw, secondary, DUAL["hook"][1], max_w, False, hook_sub_floor, hook_sub_lines, role="hook_sub")
        sub = int(getattr(sf, "size", 40) or 40)
        s_lines = wrap(draw, secondary, sf, max_w, False) or [secondary]
        block = 0
        kicker_gap = 78 if kicker_label == "小一" else 56
        if kicker_label:
            block += kicker_gap
        block += int(main * max(1.08, _line_factor(primary) - 0.08)) * len(p_lines) + 16
        block += int(sub * 1.06) * len(s_lines)
        block += 36  # gold bar
        top = _title_card_top(block)
        if kicker_label:
            _paint_title_kicker(draw, kicker_label, ksize, top, theme["muted"])
            top += kicker_gap
        p_lh = int(main * max(1.08, _line_factor(primary) - 0.08))
        s_lh = int(sub * 1.06)
        pair_h = p_lh * len(p_lines) + 16 + s_lh * len(s_lines)
        layout = fitted_pair_layout(
            p_lines, s_lines, main, sub, p_lh, s_lh, 16, True,
            role="hook_bilingual", primary=primary, secondary=secondary,
        )
        layout["h"] = int(pair_h)
        paint_pair(
            draw, (100, top, W - 100, top + pair_h), layout,
            theme["navy"], theme["muted"], align="center", valign="top",
        )
        top += pair_h
    else:
        hook_min = readable_floor("hook") if frame_is_portrait() else 88
        hook_lines = 5 if frame_is_portrait() else 3
        font = fit_font(draw, primary, SCALE["hook"], max_w, True, hook_min, hook_lines, role="hook")
        size = int(getattr(font, "size", SCALE["hook"]) or SCALE["hook"])
        lines = wrap(draw, primary, font, max_w, True) or [primary]
        block = 0
        kicker_gap = 78 if kicker_label == "小一" else 56
        if kicker_label:
            block += kicker_gap
        block += int(size * 1.08) * len(lines)
        block += 36  # gold bar
        top = _title_card_top(block)
        if kicker_label:
            _paint_title_kicker(draw, kicker_label, ksize, top, theme["muted"])
            top += kicker_gap
        line_h = int(size * 1.08)
        pair_h = line_h * len(lines)
        layout = fitted_pair_layout(
            lines, [], size, 0, line_h, 0, 0, True,
            role="hook", primary=primary, secondary="",
        )
        layout["h"] = int(pair_h)
        paint_pair(
            draw, (100, top, W - 100, top + pair_h), layout,
            theme["navy"], theme["navy"], align="center", valign="top",
        )
        top += pair_h
    draw.rectangle([(W - 140) / 2, top + 18, (W + 140) / 2, top + 26], fill=theme["gold"])



def _formula_lines(text: str) -> list[str]:
    """Stack a pair of equations. Do not wrap one fence onto the next."""
    raw = sanitize(text or "").strip()
    if not raw:
        return []
    if "\n" in raw:
        return [ln.strip() for ln in raw.splitlines() if ln.strip()]
    for sep in ("；", ";"):
        if sep not in raw:
            continue
        parts = [part.strip(" ;；") for part in raw.split(sep)]
        parts = [part for part in parts if part]
        if len(parts) >= 2 and all("=" in part for part in parts):
            return parts
    return [raw]


def _paint_formula_lines(draw: Any, box: Any, lines: list[str], fill: Any, sub_lines: list[str] | None = None, sub_fill: Any = None) -> None:
    """Stack equation lines, wrapped to the panel. Optional second-language lines sit
    below in a smaller face, so a bilingual card never runs off the panel."""
    x0, y0, x1, y1 = box
    max_w = max(40, int(x1 - x0))
    box_h = max(40, int(y1 - y0))
    sub_lines = [ln for ln in (sub_lines or []) if ln]
    sub_fill = sub_fill or fill
    gap = 18
    if frame_is_portrait():
        size = 56 if not sub_lines else 48
    else:
        size = 80 if not sub_lines else 68
    floor = readable_floor("formula")

    def _formula_block(sz: int) -> tuple[Any, ...]:
        ssz = max(20, int(sz * 0.62))
        if frame_is_portrait():
            pw = [_portrait_force_wrap(draw, ln, sz, max_w, True) or [ln] for ln in lines]
            sw = [_portrait_force_wrap(draw, ln, ssz, max_w, False) or [ln] for ln in sub_lines]
        else:
            pw = [wrap(draw, ln, font_for(ln, sz, True), max_w, True) or [ln] for ln in lines]
            sw = [wrap(draw, ln, font_for(ln, ssz, False), max_w, False) or [ln] for ln in sub_lines]
        p_rows = [r for grp in pw for r in grp]
        s_rows = [r for grp in sw for r in grp]
        widest = max([mixed_length(draw, r, sz, True) for r in p_rows] + [mixed_length(draw, r, ssz, False) for r in s_rows] + [0])
        h = int(sz * 1.22) * len(p_rows) + gap * max(0, len(lines) - 1)
        if s_rows:
            h += 20 + int(ssz * 1.25) * len(s_rows) + gap // 2 * max(0, len(sub_lines) - 1)
        return ssz, p_rows, s_rows, h, widest

    while True:
        ssz, p_rows, s_rows, total, widest = _formula_block(size)
        if (total <= box_h and widest <= max_w) or size <= floor:
            break
        size -= 2
    _record_landscape_fit("formula", size)
    if frame_is_portrait() and (total > box_h or widest > max_w):
        reasons = []
        if widest > max_w:
            reasons.append("width")
        if total > box_h:
            reasons.append("height")
        _record_layout_overflow("formula", "+".join(reasons) or "box", size)
    layout = fitted_pair_layout(
        p_rows, s_rows, size, ssz if s_rows else 0,
        int(size * 1.22), int(ssz * 1.25) if s_rows else 0,
        20 if s_rows else 0, True, role="formula",
    )
    layout["h"] = int(total)
    paint_pair(draw, box, layout, fill, sub_fill, align="center", valign="center")


def _render_definition_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    body = field_native(beat, "formula", code) or beat.get("formula") or field_native(beat, "title", code) or ""
    gloss = field_native(beat, "gloss", code) or ""
    other = field_native(beat, "formula", second) if second else ""
    if other == body or (other and same_math(body, other)):
        other = ""
    gloss_other = field_native(beat, "gloss", second) if second else ""
    if gloss_other == gloss or (gloss_other and same_math(gloss, gloss_other)):
        gloss_other = ""
    box_y = y + 12
    box_h = max(0, _content_bottom() - box_y)
    panel_bottom = min(box_y + box_h, _content_bottom())
    _panel(draw, (64, box_y, W - 64, panel_bottom), theme["navy"], theme)
    tag = {"en": "DEFINITION", "zh": "定义", "zh_hk": "定義"}.get(code, "DEFINITION")
    if second:
        ot = {"en": "DEFINITION", "zh": "定义", "zh_hk": "定義"}.get(second)
        if ot and ot != tag:
            tag = f"{tag}  {ot}"
    _tag(draw, 108, box_y + 28, tag, theme)
    reveal = bool(gloss) and (second or _show(stage, 2))
    gtxt = (gloss if not (second and gloss_other) else gloss + "\n" + gloss_other) if gloss else ""
    g_lay = _portrait_pair_layout(
        draw, gtxt, W - 240, 240, 40 if gloss_other else 44, readable_floor("caption"),
        sub_ratio=0.7, max_lines=3, sub_max_lines=3, bold=False, role="caption",
    ) if gtxt else None
    gloss_band = (g_lay["h"] + 56) if (reveal and g_lay) else 36
    inner_bottom = panel_bottom - gloss_band
    tex, tex2 = localized_tex(beat, code, second)
    try:
        from mathtex import looks_like_tex
    except Exception:
        def looks_like_tex(text: str) -> bool:
            return False
    if not tex and looks_like_tex(body):
        tex = body
    if not tex2 and second and other and looks_like_tex(other):
        tex2 = other
    painted = False
    if len(_formula_lines(body)) >= 2:
        tex, tex2 = "", ""
    box = (100, box_y + 84, W - 100, inner_bottom)
    if _show(stage, 1) and (tex or tex2):
        try:
            from mathtex import paste_math

            if tex and tex2:
                mid = (box[1] + box[3]) // 2
                painted = paste_math(draw, (box[0], box[1], box[2], mid - 6), tex, theme["bg"], 52)
                painted = paste_math(draw, (box[0], mid + 6, box[2], box[3]), tex2, theme["bg"], 40) or painted
            elif tex:
                painted = paste_math(draw, box, tex, theme["bg"], 56)
        except Exception:
            painted = False
    if _show(stage, 1) and body and not painted:
        lines = _formula_lines(body)
        sub = _formula_lines(other) if (second and other) else []
        if lines and sub:
            while sub and (sub[-1].strip() == lines[-1].strip() or same_math(sub[-1], lines[-1])):
                sub = sub[:-1]
                break
        if len(lines) >= 2 or sub:
            _paint_formula_lines(draw, box, lines, theme["bg"], sub_lines=sub, sub_fill=theme["gold"])
        else:
            lay = _portrait_pair_layout(
                draw, body if not (second and other) else body + "\n" + other,
                W - 220, max(80, inner_bottom - box_y - 96),
                72, readable_floor("formula"), sub_ratio=0.62, max_lines=6, sub_max_lines=4,
                bold=True, role="formula",
            )
            if lay:
                paint_pair(draw, box, lay, theme["bg"], theme["gold"])
    if reveal and g_lay:
        draw.line([(160, inner_bottom), (W - 160, inner_bottom)], fill=theme["gold"], width=2)
        paint_pair(draw, (120, inner_bottom + 10, W - 120, panel_bottom - 18), g_lay, theme["gold"], theme["bg"])


def render_definition(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    if frame_is_portrait():
        _render_definition_portrait(draw, beat, code, y, theme, stage=stage, second=second)
        return
    body = field_native(beat, "formula", code) or beat.get("formula") or field_native(beat, "title", code) or ""
    gloss = field_native(beat, "gloss", code) or ""
    other = field_native(beat, "formula", second) if second else ""
    if other == body or (other and same_math(body, other)):
        other = ""
    gloss_other = field_native(beat, "gloss", second) if second else ""
    if gloss_other == gloss or (gloss_other and same_math(gloss, gloss_other)):
        gloss_other = ""
    box_y = y + 12
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "DEFINITION", "zh": "定义", "zh_hk": "定義"}.get(code, "DEFINITION")
    if second:
        ot = {"en": "DEFINITION", "zh": "定义", "zh_hk": "定義"}.get(second)
        if ot and ot != tag:
            tag = f"{tag}  {ot}"
    _tag(draw, 108, box_y + 28, tag, theme)
    reveal = bool(gloss) and (second or _show(stage, 2))
    gtxt = (gloss if not (second and gloss_other) else gloss + "\n" + gloss_other) if gloss else ""
    g_lay = measure_pair(draw, gtxt, W - 240, 168, 40 if gloss_other else 44, readable_floor("caption"), 0.7, 2, role="caption") if gtxt else None
    gloss_band = (g_lay["h"] + 48) if (reveal and g_lay) else 28
    inner_bottom = box_y + box_h - gloss_band
    tex, tex2 = localized_tex(beat, code, second)
    try:
        from mathtex import looks_like_tex
    except Exception:
        def looks_like_tex(text: str) -> bool:
            return False
    if not tex and looks_like_tex(body):
        tex = body
    if not tex2 and second and other and looks_like_tex(other):
        tex2 = other
    painted = False
    # A two-equation card should stack. One formula_tex line would wrap the pair again.
    # Judge that on the primary body only: a bilingual pair is not two equations.
    if len(_formula_lines(body)) >= 2:
        tex, tex2 = "", ""
    box = (100, box_y + 70, W - 100, inner_bottom)
    if _show(stage, 1) and (tex or tex2):
        try:
            from mathtex import paste_math

            if tex and tex2:
                mid = (box[1] + box[3]) // 2
                painted = paste_math(draw, (box[0], box[1], box[2], mid - 6), tex, theme["bg"], 56)
                painted = paste_math(draw, (box[0], mid + 6, box[2], box[3]), tex2, theme["bg"], 44) or painted
            elif tex:
                # formula_tex is language-neutral; the bilingual card shows it once, as mono does.
                painted = paste_math(draw, box, tex, theme["bg"], 64)
        except Exception:
            painted = False
    if _show(stage, 1) and body and not painted:
        lines = _formula_lines(body)
        sub = _formula_lines(other) if (second and other) else []
        # Shared trailing arithmetic (e.g. "1,825 / 5 = 365") once on primary;
        # secondary keeps the word-formula only, in the smaller gold face.
        if lines and sub:
            while sub and (sub[-1].strip() == lines[-1].strip() or same_math(sub[-1], lines[-1])):
                sub = sub[:-1]
                break
        if len(lines) >= 2 or sub:
            _paint_formula_lines(draw, box, lines, theme["bg"], sub_lines=sub, sub_fill=theme["gold"])
        else:
            ff = fit_font(draw, body, 84, W - 220, True, readable_floor("formula"), 4, max(80, inner_bottom - box_y - 80), role="formula")
            _center(draw, box, body, ff, theme["bg"], role="formula")
    if reveal and g_lay:
        draw.line([(160, inner_bottom), (W - 160, inner_bottom)], fill=theme["gold"], width=2)
        paint_pair(draw, (120, inner_bottom + 8, W - 120, box_y + box_h - 16), g_lay, theme["gold"], theme["bg"])


def _render_two_column_portrait(draw: Any, left_full: str, right_full: str, y: int, theme: dict[str, Any], stage: int | None, dual: bool) -> None:
    """Stack the two panels. A 1080-wide phone cannot hold them side by side."""
    box_y = y + 8
    avail = max(480, _content_bottom() - box_y)
    pad_x = 48
    gap = 72
    inner_w = (W - 128) - 2 * pad_x
    cap, floor = (56, readable_floor("body")) if dual else (64, readable_floor("body"))
    cap = _body_cap(theme, cap, dual)
    panel_budget = max(180, (avail - gap) // 2)
    lays, block = _portrait_shared_layouts(
        draw, [left_full, right_full], inner_w, int(panel_budget * 0.72),
        cap, floor, 0.62, 5, sub_max_lines=4, bold=_body_bold(theme), role="body",
    )
    panel_h = _tight_height(block, panel_budget, 220, 0.56)
    total = panel_h * 2 + gap
    top = box_y + int((avail - total) * 0.35)
    if top + total > _content_bottom() - 8:
        top = max(box_y, _content_bottom() - 8 - total)
    mid_y = top + panel_h + gap // 2
    bot_top = top + panel_h + gap
    left_on, right_on, vs_on, active = _pair_reveal(stage)
    legacy = _legacy_reveal()
    left_box = (64, top, W - 64, top + panel_h)
    right_box = (64, bot_top, W - 64, bot_top + panel_h)
    if active == 1 and lays[1]:
        _active_outline(draw, left_box, theme)
    elif active == 2:
        _active_outline(draw, right_box, theme)
    draw.rounded_rectangle(list(left_box), radius=24, fill=theme["navy"])
    draw.rounded_rectangle(list(right_box), radius=24, fill=theme["emerald"])
    if vs_on or (not legacy and right_on):
        cx = W // 2
        draw.ellipse([cx - 44, mid_y - 44, cx + 44, mid_y + 44], fill=theme["gold"])
        vf = _font(typography.active_font_latin_bold(), 28)
        tw = draw.textlength("VS", font=vf)
        draw.text((cx - tw / 2, mid_y - 16), "VS", font=vf, fill=theme["navy"])
    if lays[0] and left_on:
        paint_pair(draw, (64 + pad_x, top, W - 64 - pad_x, top + panel_h), lays[0], theme["bg"], theme["gold"])
    if lays[1] and right_on:
        paint_pair(draw, (64 + pad_x, bot_top, W - 64 - pad_x, bot_top + panel_h), lays[1], theme["white"], theme["bg"])
    elif lays[1] and not legacy:
        quiet = _dim_ink(theme["emerald"], theme["white"])
        paint_pair(draw, (64 + pad_x, bot_top, W - 64 - pad_x, bot_top + panel_h), lays[1], quiet, quiet)


def render_two_column(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    left_full = field2(beat, "left", code, second)
    right_full = field2(beat, "right", code, second)
    if frame_is_portrait():
        _render_two_column_portrait(draw, left_full, right_full, y, theme, stage, bool(second))
        return
    box_y = y + 8
    avail = max(360, _content_bottom() - box_y)
    mid = W // 2
    pad_x = 56
    inner_w = (mid - 40 - 64) - 2 * pad_x
    dual = bool(second)
    cap, floor = (72, readable_floor("body")) if dual else (84, readable_floor("body"))
    cap = _body_cap(theme, cap, dual)
    lays, block = _shared_layouts(draw, [left_full, right_full], inner_w, int((avail - 72) * 0.72), cap, floor, 0.62, 3, bold=_body_bold(theme), role="body")
    panel_h = _tight_height(block, avail, 380, 0.56)
    top = box_y + int((avail - panel_h) * 0.4)
    bot = top + panel_h
    left_on, right_on, vs_on, active = _pair_reveal(stage)
    legacy = _legacy_reveal()
    if active == 1 and lays[1]:
        _active_outline(draw, (64, top, mid - 40, bot), theme)
    elif active == 2:
        _active_outline(draw, (mid + 40, top, W - 64, bot), theme)
    draw.rounded_rectangle([64, top, mid - 40, bot], radius=24, fill=theme["navy"])
    draw.rounded_rectangle([mid + 40, top, W - 64, bot], radius=24, fill=theme["emerald"])
    if vs_on or (not legacy and right_on):
        cy = top + panel_h // 2
        draw.ellipse([mid - 44, cy - 44, mid + 44, cy + 44], fill=theme["gold"])
        vf = _font(typography.active_font_latin_bold(), 28)
        tw = draw.textlength("VS", font=vf)
        draw.text((mid - tw / 2, cy - 16), "VS", font=vf, fill=theme["navy"])
    if lays[0] and left_on:
        paint_pair(draw, (64 + pad_x, top, mid - 40 - pad_x, bot), lays[0], theme["bg"], theme["gold"])
    if lays[1] and right_on:
        paint_pair(draw, (mid + 40 + pad_x, top, W - 64 - pad_x, bot), lays[1], theme["white"], theme["bg"])
    elif lays[1] and not legacy:
        quiet = _dim_ink(theme["emerald"], theme["white"])
        paint_pair(draw, (mid + 40 + pad_x, top, W - 64 - pad_x, bot), lays[1], quiet, quiet)


def _render_takeaway_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    q1 = field2(beat, "q1", code, second)
    q2 = field2(beat, "q2", code, second)
    questions = [q for q in (q1, q2) if q]
    box_y = y + 8
    gap = 28
    avail = max(240, _content_bottom() - box_y)
    k = max(1, len(questions))
    full = (avail - gap * (k - 1)) // k
    text_l, text_r = 200, W - 88
    dual = bool(second)
    cap, floor = (52, readable_floor("claim")) if dual else (60, readable_floor("claim"))
    cap = _body_cap(theme, cap, dual)
    lays, block = _portrait_shared_layouts(
        draw, questions, text_r - text_l, full - 48, cap, floor, 0.66, 4,
        sub_max_lines=3, bold=_body_bold(theme), role="claim",
    )
    hbox = _tight_height(block, full, 220, 0.58)
    total = hbox * k + gap * (k - 1)
    start = box_y + int((avail - total) * 0.38)
    if start + total > _content_bottom():
        start = max(box_y, _content_bottom() - total)
    fills = (theme["navy"], theme["emerald"])
    for i, q in enumerate(questions):
        top = start + i * (hbox + gap)
        bot = min(top + hbox, _content_bottom())
        draw.rounded_rectangle([64, top, W - 64, bot], radius=22, fill=fills[i % 2])
        cy = top + (bot - top) // 2
        draw.ellipse([96, cy - 40, 176, cy + 40], fill=theme["gold"])
        nf = _font(typography.active_font_latin_bold(), 34)
        tw = draw.textlength(str(i + 1), font=nf)
        draw.text((136 - tw / 2, cy - 20), str(i + 1), font=nf, fill=theme["navy"])
        first_on, second_on, _verdict, _active = _pair_reveal(stage)
        on = first_on if i == 0 else second_on
        if lays[i] and on:
            paint_pair(draw, (text_l, top, text_r, bot), lays[i], theme["white"], theme["gold"] if i % 2 == 0 else theme["bg"])
        elif lays[i] and not _legacy_reveal():
            quiet = _dim_ink(fills[i % 2], theme["white"])
            paint_pair(draw, (text_l, top, text_r, bot), lays[i], quiet, quiet)


def render_takeaway(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    if frame_is_portrait():
        _render_takeaway_portrait(draw, beat, code, y, theme, stage=stage, second=second)
        return
    q1 = field2(beat, "q1", code, second)
    q2 = field2(beat, "q2", code, second)
    questions = [q for q in (q1, q2) if q]
    box_y = y + 8
    gap = 22
    avail = max(200, _content_bottom() - box_y)
    k = max(1, len(questions))
    full = (avail - gap * (k - 1)) // k
    text_l, text_r = 212, W - 104
    dual = bool(second)
    cap, floor = (60, readable_floor("claim")) if dual else (68, readable_floor("claim"))
    cap = _body_cap(theme, cap, dual)
    lays, block = _shared_layouts(draw, questions, text_r - text_l, full - 40, cap, floor, 0.66, 2, bold=_body_bold(theme), role="claim")
    hbox = _tight_height(block, full, 200, 0.6)
    total = hbox * k + gap * (k - 1)
    start = box_y + int((avail - total) * 0.4)
    fills = (theme["navy"], theme["emerald"])
    for i, q in enumerate(questions):
        top = start + i * (hbox + gap)
        draw.rounded_rectangle([64, top, W - 64, top + hbox], radius=22, fill=fills[i % 2])
        cy = top + hbox // 2
        draw.ellipse([100, cy - 44, 188, cy + 44], fill=theme["gold"])
        nf = _font(typography.active_font_latin_bold(), 36)
        tw = draw.textlength(str(i + 1), font=nf)
        draw.text((144 - tw / 2, cy - 22), str(i + 1), font=nf, fill=theme["navy"])
        first_on, second_on, _verdict, _active = _pair_reveal(stage)
        on = first_on if i == 0 else second_on
        if lays[i] and on:
            paint_pair(draw, (text_l, top, text_r, top + hbox), lays[i], theme["white"], theme["gold"] if i % 2 == 0 else theme["bg"])
        elif lays[i] and not _legacy_reveal():
            quiet = _dim_ink(fills[i % 2], theme["white"])
            paint_pair(draw, (text_l, top, text_r, top + hbox), lays[i], quiet, quiet)


def localized_tex(beat: dict[str, Any], code: str, second: str | None = None) -> tuple[str, str]:
    try:
        from mathtex import tex_field
        main = tex_field(beat, code)
        other = tex_field(beat, second) if second else ""
        if other == main:
            other = ""
        return main, other
    except Exception:
        return "", ""


def render_formula(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    render_definition(draw, beat, code, y, theme, stage=stage, second=second)


def _split_dual(text: str) -> tuple[str, str]:
    return _split_pair(text)


def _pair_tag(primary: str, second: str | None, other: str) -> str:
    if second and other and other != primary:
        return f"{primary}  {other}"
    return primary


def _paint_example_card(draw: Any, box: Any, fill: Any, tag: Any, lay: Any, theme: dict[str, Any], show_body: bool, dim_hidden: bool = False) -> None:
    x0, y0, x1, y1 = box
    _panel(draw, box, fill, theme)
    _tag(draw, x0 + 44, y0 + 20, tag, theme)
    if not lay:
        return
    if not show_body:
        if dim_hidden:
            quiet = _dim_ink(fill, theme["bg"])
            paint_pair(draw, (x0 + 44, y0 + 62, x1 - 40, y1 - 22), lay, quiet, quiet, align="left")
        return
    paint_pair(draw, (x0 + 44, y0 + 62, x1 - 40, y1 - 22), lay, theme["bg"], theme["gold"], align="left")


def _render_example_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    setup = field2(beat, "setup", code, second) or field2(beat, "left", code, second)
    result = field2(beat, "result", code, second) or field2(beat, "right", code, second)
    tags = {"en": ("SETUP", "RESULT"), "zh": ("设定", "结果"), "zh_hk": ("設定", "結果")}
    lab_s, lab_r = tags.get(code, tags["en"])
    other_s, other_r = tags.get(second or "", ("", ""))
    box_y = y + 8
    gap = 24
    avail = max(420, _content_bottom() - box_y)
    half = max(200, (avail - gap) // 2)
    inner_w = W - 64 - 40 - (64 + 44)
    dual = bool(second)
    cap, floor = (48, readable_floor("body")) if dual else (56, readable_floor("body"))
    cap = _body_cap(theme, cap, dual)
    lays, block = _portrait_shared_layouts(
        draw, [setup, result], inner_w, half - 70 - 28, cap, floor, 0.64, 5,
        sub_max_lines=4, bold=_body_bold(theme), role="body",
    )
    card_h = _tight_height(block, half, 230, 0.60, 70)
    total = 2 * card_h + gap
    start = box_y + int((avail - total) * 0.36)
    if start + total > _content_bottom():
        start = max(box_y, _content_bottom() - total)
    setup_on, result_on, _verdict, _active = _pair_reveal(stage)
    dim = not _legacy_reveal()
    _paint_example_card(draw, (64, start, W - 64, start + card_h), theme["navy"], _pair_tag(lab_s, second, other_s), lays[0], theme, setup_on, dim)
    top = start + card_h + gap
    _paint_example_card(draw, (64, top, W - 64, min(top + card_h, _content_bottom())), theme["emerald"], _pair_tag(lab_r, second, other_r), lays[1], theme, result_on, dim)


def render_example(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    if frame_is_portrait():
        _render_example_portrait(draw, beat, code, y, theme, stage=stage, second=second)
        return
    setup = field2(beat, "setup", code, second) or field2(beat, "left", code, second)
    result = field2(beat, "result", code, second) or field2(beat, "right", code, second)
    tags = {"en": ("SETUP", "RESULT"), "zh": ("设定", "结果"), "zh_hk": ("設定", "結果")}
    lab_s, lab_r = tags.get(code, tags["en"])
    other_s, other_r = tags.get(second or "", ("", ""))
    box_y = y + 8
    gap = 20
    avail = max(380, _content_bottom() - box_y)
    half = max(176, (avail - gap) // 2)
    inner_w = W - 64 - 40 - (64 + 44)
    dual = bool(second)
    cap, floor = (56, readable_floor("body")) if dual else (64, readable_floor("body"))
    cap = _body_cap(theme, cap, dual)
    lays, block = _shared_layouts(draw, [setup, result], inner_w, half - 62 - 26, cap, floor, 0.64, 4, bold=_body_bold(theme), role="body")
    card_h = _tight_height(block, half, 210, 0.62, 62)
    total = 2 * card_h + gap
    start = box_y + int((avail - total) * 0.4)
    setup_on, result_on, _verdict, _active = _pair_reveal(stage)
    dim = not _legacy_reveal()
    _paint_example_card(draw, (64, start, W - 64, start + card_h), theme["navy"], _pair_tag(lab_s, second, other_s), lays[0], theme, setup_on, dim)
    top = start + card_h + gap
    _paint_example_card(draw, (64, top, W - 64, top + card_h), theme["emerald"], _pair_tag(lab_r, second, other_r), lays[1], theme, result_on, dim)


def render_three_column(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    cols = [field2(beat, f"col{i}", code, second) for i in (1, 2, 3)]
    if not any(cols):
        cols = [field2(beat, "left", code, second), field2(beat, "mid", code, second), field2(beat, "right", code, second)]
    if frame_is_portrait():
        _render_three_column_portrait(draw, cols, y, theme, stage, bool(second))
        return
    box_y = y + 8
    avail = max(360, _content_bottom() - box_y)
    gap = 28
    width = (W - 128 - 2 * gap) // 3
    inner_w = width - 64
    dual = bool(second)
    cap, floor = (56, readable_floor("body")) if dual else (64, readable_floor("body"))
    cap = _body_cap(theme, cap, dual)
    lays, block = _shared_layouts(draw, cols, inner_w, avail - 100 - 40, cap, floor, 0.66, 5, bold=_body_bold(theme), role="body")
    panel_h = _tight_height(block, avail, 400, 0.62, 100)
    top = box_y + int((avail - panel_h) * 0.4)
    fills = (theme["navy"], theme["ink"], theme["emerald"])
    for i, text in enumerate(cols):
        x0 = 64 + i * (width + gap)
        draw.rounded_rectangle([x0, top, x0 + width, top + panel_h], radius=20, fill=fills[i % 3])
        draw.ellipse([x0 + width / 2 - 28, top + 24, x0 + width / 2 + 28, top + 80], fill=theme["gold"])
        nf = _font(typography.active_font_latin_bold(), SCALE["index"])
        tw = draw.textlength(str(i + 1), font=nf)
        draw.text((x0 + width / 2 - tw / 2, top + 38), str(i + 1), font=nf, fill=theme["navy"])
        if lays[i] and _show(stage, i + 1):
            paint_pair(draw, (x0 + 32, top + 96, x0 + width - 32, top + panel_h - 28), lays[i], theme["white"], theme["gold"])


def _render_three_column_portrait(draw: Any, cols: Any, y: int, theme: dict[str, Any], stage: int | None, dual: bool) -> None:
    box_y = y + 8
    avail = max(480, _content_bottom() - box_y)
    gap = 20
    n = max(1, len(cols))
    inner_w = W - 128 - 64
    cap, floor = (48, readable_floor("body")) if dual else (56, readable_floor("body"))
    cap = _body_cap(theme, cap, dual)
    panel_budget = max(140, (avail - gap * (n - 1)) // n)
    lays, block = _portrait_shared_layouts(
        draw, cols, inner_w, max(80, panel_budget - 88), cap, floor, 0.66, 5,
        sub_max_lines=4, bold=_body_bold(theme), role="body",
    )
    panel_h = _tight_height(block, panel_budget, 160, 0.62, 88)
    total = panel_h * n + gap * (n - 1)
    top = box_y + int((avail - total) * 0.35)
    if top + total > _content_bottom() - 8:
        top = max(box_y, _content_bottom() - 8 - total)
    fills = (theme["navy"], theme["ink"], theme["emerald"])
    for i, text in enumerate(cols):
        y0 = top + i * (panel_h + gap)
        draw.rounded_rectangle([64, y0, W - 64, y0 + panel_h], radius=20, fill=fills[i % 3])
        draw.ellipse([88, y0 + 20, 144, y0 + 76], fill=theme["gold"])
        nf = _font(typography.active_font_latin_bold(), SCALE["index"])
        tw = draw.textlength(str(i + 1), font=nf)
        draw.text((116 - tw / 2, y0 + 34), str(i + 1), font=nf, fill=theme["navy"])
        if lays[i] and _show(stage, i + 1):
            paint_pair(draw, (160, y0 + 16, W - 88, y0 + panel_h - 16), lays[i], theme["white"], theme["gold"])


def _render_big_number_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    number = field2(beat, "number", code, second) or field2(beat, "formula", code, second)
    unit = field2(beat, "unit", code, second)
    cap = field2(beat, "caption", code, second) or field2(beat, "gloss", code, second)
    box_y = y + 8
    box_h = max(0, _content_bottom() - box_y)
    panel_bottom = min(box_y + box_h, _content_bottom())
    _panel(draw, (64, box_y, W - 64, panel_bottom), theme["navy"], theme)
    tag = {"en": "KEY NUMBER", "zh": "关键数字", "zh_hk": "關鍵數字"}.get(code, "KEY NUMBER")
    _tag(draw, 108, box_y + 28, tag, theme)
    inner_top = box_y + 88
    inner_bot = panel_bottom - 28
    unit_lay = _portrait_pair_layout(
        draw, unit, W - 240, 120, SCALE["unit"], readable_floor("unit"),
        sub_ratio=0.72, max_lines=2, sub_max_lines=2, bold=True, role="unit",
    ) if unit else None
    cap_lay = _portrait_pair_layout(
        draw, cap, W - 240, 160, SCALE["caption"], readable_floor("caption"),
        sub_ratio=0.72, max_lines=3, sub_max_lines=3, bold=False, role="caption",
    ) if cap else None
    unit_h = (unit_lay["h"] + 18) if unit_lay else 0
    cap_h = (cap_lay["h"] + 18) if cap_lay else 0
    number_box = (100, inner_top, W - 100, inner_bot - unit_h - cap_h)
    num_lay = _portrait_pair_layout(
        draw, number or "", W - 240, max(80, number_box[3] - number_box[1]),
        SCALE["number"], readable_floor("number"), sub_ratio=0.7, max_lines=2, sub_max_lines=2,
        bold=True, role="number",
    )
    group_h = (num_lay["h"] if num_lay else 0) + unit_h + cap_h
    group_top = inner_top + max(0, (inner_bot - inner_top - group_h) // 2)
    if num_lay:
        paint_pair(draw, (100, group_top, W - 100, group_top + num_lay["h"]), num_lay, theme["bg"], theme["gold"])
        group_top += num_lay["h"] + 18
    if unit_lay:
        paint_pair(draw, (100, group_top, W - 100, group_top + unit_lay["h"]), unit_lay, theme["gold"], theme["bg"])
        group_top += unit_lay["h"] + 18
    if cap_lay:
        paint_pair(draw, (100, group_top, W - 100, min(group_top + cap_lay["h"], panel_bottom - 16)), cap_lay, theme["white"], theme["bg"])


def render_big_number(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    if frame_is_portrait():
        _render_big_number_portrait(draw, beat, code, y, theme, stage=stage, second=second)
        return
    number = field2(beat, "number", code, second) or field2(beat, "formula", code, second)
    unit = field2(beat, "unit", code, second)
    cap = field2(beat, "caption", code, second) or field2(beat, "gloss", code, second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "KEY NUMBER", "zh": "关键数字", "zh_hk": "關鍵數字"}.get(code, "KEY NUMBER")
    _tag(draw, 108, box_y + 28, tag, theme)
    nf = fit_font(draw, number or "", SCALE["number"], W - 240, True, readable_floor("number"), 2, role="number")
    _center(draw, (100, box_y + 80, W - 100, box_y + box_h - 248), number or "", nf, theme["bg"], role="number")
    if unit:
        uf = fit_font(draw, unit, SCALE["unit"], W - 240, True, readable_floor("unit"), 2, role="unit")
        _center(draw, (100, box_y + box_h - 236, W - 100, box_y + box_h - 124), unit, uf, theme["gold"], role="unit")
    if cap:
        cf = fit_font(draw, cap, SCALE["caption"], W - 240, False, readable_floor("caption"), 2, role="caption")
        _center(draw, (100, box_y + box_h - 116, W - 100, box_y + box_h - 16), cap, cf, theme["white"], bold=False, role="caption")


STEP_NUM_RE = re.compile(r"^\s*\d{1,2}\s*[.、)）．](?!\d)\s*")
_EQ_MARKS = set("=≤≥<>÷×√∑∫≈≠±$\\^_")


def strip_step_number(text: str) -> str:
    """Drop a typed '1. ' / '2、' / '3) ' prefix from each language line, since the
    row badge already shows the number. '0.80 × 5' is left alone."""
    if not text:
        return text
    return "\n".join(STEP_NUM_RE.sub("", ln, count=1) if STEP_NUM_RE.match(ln) and STEP_NUM_RE.sub("", ln, count=1).strip() else ln for ln in str(text).split("\n"))


def _looks_equation(text: str) -> bool:
    return any(ch in _EQ_MARKS for ch in (text or ""))


def _render_calculation_portrait(draw: Any, items: Any, y: int, theme: dict[str, Any], stage: int | None) -> None:
    left, right = 80, W - 80
    top = y + 12
    gap = 16
    weights = (1.0, 1.0, 1.55, 1.0)
    room = _content_bottom() - top
    space = room - gap * (len(items) - 1)
    if space < 56 * len(items):
        gap = 10
        space = max(56 * len(items), room - gap * (len(items) - 1))
    total_w = sum(weights)
    heights = [int(space * weight / total_w) for weight in weights]
    heights[2] += space - sum(heights)
    for i, ((text, _), row_h) in enumerate(zip(items, heights)):
        box = (left, top, right, min(top + row_h, _content_bottom()))
        result = i == 2
        if not _show(stage, i + 1):
            draw.rounded_rectangle(box, radius=18, outline=theme["wash2"], width=3)
        else:
            fill = theme["navy"] if result else theme["wash"]
            ink = theme["white"] if result else theme["navy"]
            draw.rounded_rectangle(box, radius=18, fill=fill)
            if result:
                draw.rounded_rectangle(
                    (left + 14, top + 14, left + 24, box[3] - 14),
                    radius=4,
                    fill=theme["gold"],
                )
            shown = strip_step_number(text)
            layout = _portrait_pair_layout(
                draw, shown, right - left - 88, max(36, box[3] - top - 20),
                56 if result else 44, readable_floor("body"),
                sub_ratio=0.68, max_lines=4, sub_max_lines=3, role="body",
            )
            if layout:
                paint_pair(
                    draw, (left + 40, top + 8, right - 28, box[3] - 8),
                    layout, ink, theme["gold"] if result else theme["ink"],
                )
        top += row_h + gap


def render_calculation(draw: Any, items: Any, y: int, theme: dict[str, Any], stage: int | None) -> None:
    """Four reserved rows. The third row is the result and stays visually stronger.

    Row heights sum to the content area, including leftover pixels on the result,
    so a later row cannot cross the caption line.
    """
    if frame_is_portrait():
        _render_calculation_portrait(draw, items, y, theme, stage)
        return
    left, right = 96, W - 96
    top = y + 12
    gap = 14
    weights = (1.0, 1.0, 1.55, 1.0)
    room = _content_bottom() - top
    space = room - gap * (len(items) - 1)
    if space < 48 * len(items):
        gap = 8
        space = max(48 * len(items), room - gap * (len(items) - 1))
    total_w = sum(weights)
    heights = [int(space * weight / total_w) for weight in weights]
    heights[2] += space - sum(heights)
    for i, ((text, _), row_h) in enumerate(zip(items, heights)):
        box = (left, top, right, top + row_h)
        result = i == 2
        if not _show(stage, i + 1):
            draw.rounded_rectangle(box, radius=18, outline=theme["wash2"], width=3)
        else:
            fill = theme["navy"] if result else theme["wash"]
            ink = theme["white"] if result else theme["navy"]
            draw.rounded_rectangle(box, radius=18, fill=fill)
            if result:
                draw.rounded_rectangle(
                    (left + 14, top + 14, left + 24, top + row_h - 14),
                    radius=4,
                    fill=theme["gold"],
                )
            shown = strip_step_number(text)
            layout = measure_pair(
                draw, shown, right - left - 88, max(36, row_h - 20),
                64 if result else 46, readable_floor("body"), 0.68, 3, 2, role="body",
            )
            if layout:
                paint_pair(
                    draw, (left + 40, top + 6, right - 28, top + row_h - 6),
                    layout, ink, theme["gold"] if result else theme["ink"],
                )
        top += row_h + gap


def _cjk_core_count(line: str) -> int:
    return sum(1 for ch in (line or "") if is_cjk(ch))


def _single_cjk_last_line(lines: list[str] | None) -> bool:
    """True when a wrap leaves one CJK character alone on the last line."""
    if not lines or len(lines) < 2:
        return False
    return _cjk_core_count(lines[-1]) == 1


def _phrase_rebreak_cjk(draw: Any, text: str, size: int, max_w: int, bold: bool) -> list[str] | None:
    """Split a CJK step at a phrase boundary so the last line is not one character."""
    raw = sanitize(text or "")
    tokens = [tok for tok in _cjk_tokens(raw) if tok]
    if len(tokens) < 3:
        return None

    def fits(left: str, right: str) -> bool:
        return (
            bool(left)
            and _cjk_core_count(right) >= 2
            and mixed_length(draw, left, size, bold) <= max_w
            and mixed_length(draw, right, size, bold) <= max_w
        )

    punct: list[tuple[int, str, str]] = []
    for i in range(1, len(tokens)):
        prev = tokens[i - 1]
        if prev[-1:] in _BREAK_AFTER or prev[-1:].isspace():
            left = "".join(tokens[:i]).strip()
            right = "".join(tokens[i:]).strip()
            if fits(left, right):
                punct.append((i, left, right))
    if punct:
        _i, left, right = punct[-1]
        return [left, right]
    for n in range(2, min(7, len(tokens))):
        left = "".join(tokens[:-n]).strip()
        right = "".join(tokens[-n:]).strip()
        if fits(left, right):
            return [left, right]
    return None


def _clear_caption_step_cap(
    draw: Any,
    texts: list[str],
    max_w: int,
    max_h: int,
    cap: int,
    floor: int,
    bold: bool,
) -> int:
    """Largest size at or above the floor that keeps a marked step off a one-character last line."""
    size = int(cap)
    floor = int(floor)
    while size >= floor:
        lays = [
            _portrait_pair_layout(
                draw, text, max_w, max_h, size, floor,
                sub_ratio=0.70, max_lines=4, sub_max_lines=4,
                bold=bold, role="claim", record=False,
            ) if text else None
            for text in texts
        ]
        if not any(lay and _single_cjk_last_line(lay.get("p")) for lay in lays):
            return size
        if size <= floor:
            break
        size -= 2
    return floor


def _avoid_single_cjk_orphan(draw: Any, lay: dict[str, Any] | None, max_w: int, bold: bool) -> dict[str, Any] | None:
    if not lay or not _single_cjk_last_line(lay.get("p")):
        return lay
    primary = str(lay.get("primary") or "")
    broken = _phrase_rebreak_cjk(draw, primary, int(lay["size"]), max_w, bold)
    if not broken:
        return lay
    lay = dict(lay)
    lay["p"] = broken
    lay["w"] = max(mixed_length(draw, line, int(lay["size"]), bold) for line in broken)
    lay["h"] = int(lay["p_lh"]) * len(broken)
    return lay


def _render_steps_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    items = []
    for i in range(1, 7):
        text = field2(beat, f"step{i}", code, second)
        ex = field2(beat, f"ex{i}", code, second)
        if text:
            items.append((text, ex))
    layout_name = str(beat.get("layout") or "").strip().lower()
    if layout_name == "calculation" and len(items) == 4:
        render_calculation(draw, items, y, theme, stage)
        return
    if not items:
        return
    box_y = y + 8
    box_h = max(0, _content_bottom() - box_y)
    panel_bottom = min(box_y + box_h, _content_bottom())
    _panel(draw, (64, box_y, W - 64, panel_bottom), theme["navy"], theme)
    items = [(strip_step_number(text), strip_step_number(ex) if ex else ex) for text, ex in items]
    gap = 14
    n = len(items)
    row_h = max(72, (panel_bottom - box_y - 28 - gap * (n - 1)) // n)
    bd = max(22, min(28, row_h // 5))
    text_x = 96 + 2 * bd + 24
    max_w = W - 96 - text_x
    dual = bool(second) or any(_split_pair(t)[1] for t, _e in items)
    cap = 56 if not dual else 48
    cap = _body_cap(theme, cap, dual)
    step_texts = [t for t, _e in items]
    step_h = max(48, row_h - 20)
    step_floor = readable_floor("claim")
    step_bold = _body_bold(theme)
    # Marked try cards keep a CJK step together when a size at or above the
    # claim floor fits. A wrap that would leave one character alone shrinks
    # first, and only then breaks at a phrase boundary.
    if _SLIDE_CLEAR_CAPTION.get():
        cap = _clear_caption_step_cap(
            draw, step_texts, max_w, step_h, cap, step_floor, step_bold,
        )
    lays, _block = _portrait_shared_layouts(
        draw, step_texts, max_w, step_h, cap, step_floor,
        0.70, 4, sub_max_lines=4, bold=step_bold, role="claim",
    )
    if _SLIDE_CLEAR_CAPTION.get():
        lays = [_avoid_single_cjk_orphan(draw, lay, max_w, step_bold) for lay in lays]
    for i, ((text, ex), lay) in enumerate(zip(items, lays)):
        y0 = box_y + 14 + i * (row_h + gap)
        y1 = min(y0 + row_h, panel_bottom - 10)
        show = _show(stage, i + 1)
        fill = theme["gold"] if show and stage not in (None, 0) and int(stage) == i + 1 else theme.get("panel") or theme["navy"]
        ink = theme["navy"] if fill == theme["gold"] else theme["white"]
        draw.rounded_rectangle([88, y0, W - 88, y1], radius=16, fill=fill)
        badge = str(i + 1)
        cy = (y0 + y1) / 2
        draw.ellipse([100, cy - bd, 100 + 2 * bd, cy + bd], fill=theme["gold"] if fill != theme["gold"] else theme["navy"])
        bf = fit_font(draw, badge, int(bd * 1.25), int(bd * 1.6), True, readable_floor("caption"), 1, role="caption")
        _center(draw, (100, cy - bd, 100 + 2 * bd, cy + bd), badge, bf, theme["navy"] if fill != theme["gold"] else theme["gold"], role="caption")
        if show and lay:
            second_ink = theme["gold"] if fill != theme["gold"] else theme["white"]
            paint_pair(draw, (text_x, y0 + 8, W - 96, y1 - 8), lay, ink, second_ink, align="left")
            if ex:
                ep, es = _split_pair(ex)
                line = ep if not es else f"{ep}  ·  {es}"
                e_sz = max(readable_floor("caption"), int(lay["size"] * 0.55))
                if mixed_length(draw, line, e_sz, False) <= max_w and lay["h"] + int(e_sz * 1.2) + 10 <= (y1 - y0 - 16):
                    draw_mixed(draw, (text_x, y0 + 8 + lay["h"] + 6), line, e_sz, second_ink, False)


def render_steps(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    if frame_is_portrait():
        _render_steps_portrait(draw, beat, code, y, theme, stage=stage, second=second)
        return
    items = []
    for i in range(1, 7):
        text = field2(beat, f"step{i}", code, second)
        ex = field2(beat, f"ex{i}", code, second)
        if text:
            items.append((text, ex))
    layout_name = str(beat.get("layout") or "").strip().lower()
    if layout_name == "calculation" and len(items) == 4:
        render_calculation(draw, items, y, theme, stage)
        return
    as_rows = layout_name in ("rows", "stack") or frame_is_portrait()
    if len(items) <= 3 and not as_rows:
        steps = [text for text, _ex in items] + [""] * (3 - len(items))
        box_y = y + 8
        box_h = _fill_h(box_y, 360)
        gap = 28
        width = (W - 128 - 2 * gap) // 3
        # Unbreakable equations such as "Add margins: 0.40 + 0.30 = 0.70"
        # cannot shrink into a three-column card at the claim floor.
        if _steps_columns_fit(draw, items, width, box_h):
            fills = (theme["navy"], theme.get("panel") or theme["navy"], theme["emerald"])
            fonts = [
                fit_font(
                    draw, t, SCALE["claim"], width - 48, True,
                    readable_floor("claim"), 12, box_h - 60, role="claim",
                ) if t and not _split_pair(t)[1] else None
                for t in steps
            ]
            for i, text in enumerate(steps):
                x0 = 64 + i * (width + gap)
                draw.rounded_rectangle([x0, box_y, x0 + width, box_y + box_h], radius=20, fill=fills[i % 3])
                draw.rectangle([x0, box_y, x0 + 14, box_y + box_h], fill=theme["gold"])
                if text and _show(stage, i + 1):
                    box = (x0 + 28, box_y + 36, x0 + width - 20, box_y + box_h - 24)
                    _primary, secondary = _split_pair(text)
                    if secondary:
                        # Shared pair fitting shrinks both languages until the
                        # wrapped block stays inside the three-column card.
                        lay = measure_pair(
                            draw, text, width - 48, box_h - 60,
                            int(DUAL["claim"][0]), readable_floor("claim"), 0.72, 8, 8,
                            True, role="claim",
                        )
                        paint_pair(draw, box, lay, theme["white"], theme["white"])
                    else:
                        _center(draw, box, text, fonts[i], theme["white"], role="claim")
            return
        as_rows = True
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    # Each row has a number badge: a typed "1." in the text would repeat it.
    items = [(strip_step_number(text), strip_step_number(ex) if ex else ex) for text, ex in items]
    # Rows of equations stay centred; rows of sentences read from the left.
    centre_rows = as_rows and all(_looks_equation(_split_pair(t)[0]) for t, _e in items if t)
    gap = 12
    row_h = (box_h - 28 - gap * (len(items) - 1)) // len(items)
    bd = max(22, min(30, row_h // 4))
    text_x = 100 + 2 * bd + 28
    max_w = W - 88 - text_x - 28
    any_second = any(_split_pair(t)[1] for t, _e in items)
    any_ex = any(e for _t, e in items)
    # Size the text to the row, not a fixed 28 px: about 48/34 px on a five-row bilingual stack.
    budget = row_h - 16
    if any_second:
        base = int((budget - 4) / (1.18 + 0.72 * 1.08 + (0.62 * 1.1 if any_ex else 0)))
    else:
        base = int(budget / (1.08 + (0.62 * 1.1 if any_ex else 0)))
    base = max(24, min(60 if not any_second else 56, base)) if not as_rows else max(24, min(80 if not any_second else 70, base))
    base = max(24, min(base, _body_cap(theme, base, any_second)))
    body_bold = _body_bold(theme)
    for i, (text, ex) in enumerate(items):
        y0 = box_y + 14 + i * (row_h + gap)
        show = _show(stage, i + 1)
        fill = theme["gold"] if show and stage not in (None, 0) and int(stage) == i + 1 else theme.get("panel") or theme["navy"]
        ink = theme["navy"] if fill == theme["gold"] else theme["white"]
        draw.rounded_rectangle([88, y0, W - 88, y0 + row_h], radius=16, fill=fill)
        badge = str(i + 1)
        draw.ellipse([100, y0 + row_h / 2 - bd, 100 + 2 * bd, y0 + row_h / 2 + bd], fill=theme["gold"] if fill != theme["gold"] else theme["navy"])
        bf = fit_font(draw, badge, int(bd * 1.25), int(bd * 1.6), True, readable_floor("caption"), 1, role="caption")
        _center(draw, (100, y0 + row_h / 2 - bd, 100 + 2 * bd, y0 + row_h / 2 + bd), badge, bf, theme["navy"] if fill != theme["gold"] else theme["gold"], role="caption")
        if show and text:
            primary, secondary = _split_pair(text)
            ex_primary, ex_secondary = _split_pair(ex or "")
            second_ink = theme["gold"] if fill != theme["gold"] else theme["white"]
            p_sz = max(base, readable_floor("claim"))
            p_lines = wrap(draw, primary, font_for(primary, p_sz, body_bold), max_w, bold=body_bold) or [primary]
            while p_sz > readable_floor("claim") and (len(p_lines) > 2 or mixed_length(draw, p_lines[0], p_sz, body_bold) > max_w):
                p_sz -= 2
                p_lines = wrap(draw, primary, font_for(primary, p_sz, body_bold), max_w, bold=body_bold) or [primary]
            # Keep a marked step on one line when a size at or above the floor fits.
            if _SLIDE_CLEAR_CAPTION.get() and not frame_is_portrait():
                while p_sz > readable_floor("claim") and len(p_lines) > 1:
                    p_sz -= 2
                    p_lines = wrap(draw, primary, font_for(primary, p_sz, body_bold), max_w, bold=body_bold) or [primary]
            _record_landscape_fit("claim", p_sz)
            s_sz = max(readable_floor("caption"), int(base * 0.72))
            s_lines = wrap(draw, secondary, font_for(secondary, s_sz, False), max_w, bold=False) or ([secondary] if secondary else [])
            while secondary and s_sz > readable_floor("caption") and mixed_length(draw, secondary, s_sz, False) > max_w and len(s_lines) <= 1:
                s_sz -= 2
                s_lines = wrap(draw, secondary, font_for(secondary, s_sz, False), max_w, bold=False) or [secondary]
            if secondary:
                from slides.spec import _SLIDE_SECOND, _SLIDE_LANG
                _record_landscape_fit("caption", s_sz, lang=_SLIDE_SECOND.get() or _SLIDE_LANG.get() or "?")
                if mixed_length(draw, secondary, s_sz, False) > max_w:
                    from slides.fit import _record_layout_overflow
                    _record_layout_overflow("caption", "width", s_sz, lang=_SLIDE_SECOND.get() or _SLIDE_LANG.get() or "?")
            if any(mixed_length(draw, ln, p_sz, body_bold) > max_w for ln in p_lines):
                from slides.fit import _record_layout_overflow
                _record_layout_overflow("claim", "width", p_sz)
            e_sz = max(readable_floor("caption"), int(base * 0.55))
            p_lh = int(p_sz * (1.18 if any(is_cjk(c) for c in primary) else 1.06))
            s_lh = int(s_sz * 1.08)
            block = p_lh * max(1, len(p_lines))
            if secondary:
                block += 4 + s_lh * max(1, len(s_lines))
            if ex_primary:
                block += 6 + int(e_sz * 1.1)
            ty = y0 + max(6, (row_h - block) / 2)
            tx = text_x
            if centre_rows:
                # short rows (an equation each): centre the block in the row
                bw_ = max(mixed_length(draw, primary, p_sz, body_bold), mixed_length(draw, secondary, s_sz, False) if secondary else 0)
                tx = max(text_x, (text_x + max_w + text_x) / 2 - bw_ / 2 - (text_x - 100) / 2)
            pair_h = p_lh * max(1, len(p_lines)) + ((4 + s_lh * max(1, len(s_lines))) if secondary else 0)
            layout = fitted_pair_layout(
                p_lines, s_lines if secondary else [], p_sz, s_sz if secondary else 0,
                p_lh, s_lh if secondary else 0, 4 if secondary else 0, body_bold,
                role="claim", primary=primary, secondary=secondary,
            )
            layout["h"] = int(pair_h)
            paint_pair(
                draw, (tx, ty, tx + max_w, ty + pair_h), layout,
                ink, second_ink, align="left", valign="top",
            )
            ty += pair_h
            if ex_primary:
                ty += 6
                line = ex_primary if not ex_secondary else f"{ex_primary}  ·  {ex_secondary}"
                draw_mixed(draw, (text_x, ty), line, e_sz, second_ink, False)


def _claim_lines_fit(draw: Any, text: str, size: int, max_w: int, bold: bool) -> bool:
    """True when every wrapped line of `text` stays inside `max_w` at `size`."""
    if not text:
        return True
    lines = wrap(draw, text, font_for(text, size, bold), max_w, bold=bold) or [text]
    return all(mixed_length(draw, line, size, bold) <= max_w for line in lines)


def _steps_columns_fit(draw: Any, items: Any, width: int, box_h: int) -> bool:
    """Keep the three-column steps card only when each claim fits at the floor."""
    max_w = max(40, int(width) - 48)
    max_h = max(40, int(box_h) - 60)
    floor = readable_floor("claim")
    s_floor = readable_floor("caption")
    for text, _ex in items:
        primary, secondary = _split_pair(text)
        if primary and not _claim_lines_fit(draw, primary, floor, max_w, True):
            return False
        if secondary and not _claim_lines_fit(draw, secondary, s_floor, max_w, False):
            return False
        need: float = 0
        if primary:
            p_lines = wrap(draw, primary, font_for(primary, floor, True), max_w, bold=True) or [primary]
            p_lh = int(floor * (1.24 if any(is_cjk(ch) for ch in primary) else 1.12))
            need += p_lh * max(1, len(p_lines))
        if secondary:
            s_lines = wrap(draw, secondary, font_for(secondary, s_floor, False), max_w, bold=False) or [secondary]
            s_lh = int(s_floor * (1.24 if any(is_cjk(ch) for ch in secondary) else 1.14))
            need += 10 + s_lh * max(1, len(s_lines))
        if need > max_h:
            return False
    return True


def _draw_pair_line(draw: Any, xy: Any, text: str, size: int, fill: Any, second_fill: Any, bold: bool = True, max_w: int = 900) -> int:
    """Draw a bilingual field. Second language sits under the first, in its own colour."""
    x, y = xy
    primary, secondary = _split_pair(text)
    if not primary and not secondary:
        return y
    painted = paint_pair_at(
        draw, (x, y), text, max_w, size, fill, second_fill, bold=bold,
        align="left", role="body", max_h=max(80, int(size * 3.2)), floor=16,
    )
    return y + max(painted, int(size * 1.05))


def _cell_lit(highlight: str, key: str, row: int, col: int) -> bool:
    """Gold a cell, a whole row (row1), a whole column (col2), or the grid (all)."""
    h = (highlight or "").strip().lower()
    if not h:
        return False
    if h in {"all", "*"}:
        return True
    if h == key:
        return True
    if h == f"row{row}":
        return True
    if h == f"col{col}":
        return True
    return False


def _matrix_highlight(beat: dict[str, Any], stage: int | None) -> str:
    """Gold cell for this still. highlight_sN wins; else list; else single key."""
    if stage not in (None, 0):
        raw = beat.get(f"highlight_s{int(stage)}") or beat.get(f"highlight{int(stage)}")
        if raw:
            return str(raw).strip().lower()
    if stage in (None, 0):
        for n in (3, 2, 1):
            raw = beat.get(f"highlight_s{n}") or beat.get(f"highlight{n}")
            if raw:
                return str(raw).strip().lower()
    raw = beat.get("highlight")
    if isinstance(raw, (list, tuple)):
        keys = [str(x).strip().lower() for x in raw if x]
        if not keys:
            return ""
        if stage in (None, 0):
            return keys[-1]
        return keys[min(max(int(stage) - 1, 0), len(keys) - 1)]
    key = str(raw or "").strip().lower()
    if not key:
        return ""
    if stage in (None, 0) or int(stage) >= 4:
        return key
    return ""


def _quiet_pair_layout(draw: Any, text: str, max_w: int, max_h: int, cap: int, floor: int, role: str, sub_ratio: float = 0.72, max_lines: int = 3, sub_max_lines: int = 2) -> Any:
    """Measure a pair without recording fit or overflow. Geometry uses this."""
    if not text:
        return None
    return measure_pair(
        draw, text, max(40, int(max_w)), max(24, int(max_h)),
        int(cap), int(floor), sub_ratio, max_lines, sub_max_lines,
        True, True, role=role,
    )


def _quiet_pair_h(draw: Any, text: str, max_w: int, max_h: int, cap: int, floor: int, role: str, sub_ratio: float = 0.72, max_lines: int = 3, sub_max_lines: int = 2) -> int:
    lay = _quiet_pair_layout(draw, text, max_w, max_h, cap, floor, role, sub_ratio, max_lines, sub_max_lines)
    return int(lay["h"]) if lay else 0


def _quiet_pair_w(draw: Any, text: str, max_w: int, max_h: int, cap: int, floor: int, role: str, sub_ratio: float = 0.72, max_lines: int = 3, sub_max_lines: int = 2) -> int:
    lay = _quiet_pair_layout(draw, text, max_w, max_h, cap, floor, role, sub_ratio, max_lines, sub_max_lines)
    return int(lay["w"]) if lay else 0


def _paint_measured_pair(draw: Any, box: Any, text: str, cap: int, floor: int, role: str, fill: Any, sub_fill: Any, *, bold: bool = True, align: str = 'center', valign: str = 'center', sub_ratio: float = 0.72, max_lines: int = 3, sub_max_lines: int = 2) -> None:
    if not text:
        return
    x0, y0, x1, y1 = box
    lay = measure_pair(
        draw, text, max(40, int(x1 - x0)), max(24, int(y1 - y0)),
        int(cap), int(floor), sub_ratio, max_lines, sub_max_lines, bold, role=role,
    )
    paint_pair(draw, box, lay, fill, sub_fill, align=align, valign=valign)


@dataclass(frozen=True)
class PayoffMatrixGeometry:
    """Shared player, strategy, cell, and panel coordinates for payoff_matrix."""

    box_y: int
    box_h: int
    panel: tuple[int, int, int, int]
    panel_bottom: int
    content_bottom: int
    grid_top: int
    grid_bottom: int
    grid_left: int
    grid_right: int
    label_w: int
    player_h: int
    head_h: int
    gutter: int
    ch: int
    cw: int
    foot: int
    footer_top: int
    footer_bottom: int
    last_row_bottom: int
    dual_player: bool
    dual_head: bool
    dual_row: bool
    tag_box: tuple[int, int, int, int]
    row_player_box: tuple[int, int, int, int]
    col_player_box: tuple[int, int, int, int]
    header_boxes: tuple[tuple[int, int, int, int], ...]
    cell_boxes: tuple[tuple[tuple[int, int, int, int], ...], ...]
    label_boxes: tuple[tuple[int, int, int, int], ...]
    row_tops: tuple[int, ...]


def _payoff_label_width(draw: Any, row_labs: Any, row_player: str) -> int:
    body_floor = readable_floor("body")
    cap_floor = readable_floor("caption")
    need: float = 0
    for lab in row_labs:
        primary, secondary = _split_pair(lab)
        if primary:
            need = max(need, mixed_length(draw, primary, body_floor, True))
        if secondary:
            need = max(need, mixed_length(draw, secondary, readable_floor("caption"), False))
        need = max(need, _quiet_pair_w(draw, lab, 420, 200, 32, body_floor, "body"))
    primary, secondary = _split_pair(row_player)
    if primary:
        need = max(need, mixed_length(draw, primary, cap_floor, True))
    if secondary:
        need = max(need, mixed_length(draw, secondary, readable_floor("caption"), False))
    need = max(need, _quiet_pair_w(draw, row_player, 420, 200, 28, cap_floor, "caption"))
    if frame_is_portrait():
        return int(max(168, min(280, need + 48)))
    # Landscape mono cards already fit with the old 200 px label column.
    return int(max(200, min(360, need + 48)))


def _payoff_matrix_geometry(draw: Any, beat: dict[str, Any], code: str, y: int, second: str | None = None) -> PayoffMatrixGeometry:
    """Collision-safe payoff_matrix boxes. Header pairs stay above the cells."""
    box_y = int(y) + 8
    content_bottom = int(_content_bottom())
    box_h = _fill_h(box_y, 360)
    if box_y + box_h > content_bottom:
        box_h = max(0, content_bottom - box_y)
    panel_bottom = box_y + box_h
    row_p = field2(beat, "row_player", code, second) or "Row"
    col_p = field2(beat, "col_player", code, second) or "Col"
    row_labs = [
        field2(beat, "row1", code, second) or "High",
        field2(beat, "row2", code, second) or "Low",
    ]
    col_labs = [
        field2(beat, "col1", code, second) or "High",
        field2(beat, "col2", code, second) or "Low",
    ]
    dual_player = bool(_split_pair(row_p)[1] or _split_pair(col_p)[1])
    dual_row = any(_split_pair(lab)[1] for lab in row_labs)
    dual_head = any(_split_pair(lab)[1] for lab in col_labs)
    label_w = _payoff_label_width(draw, row_labs, row_p)
    grid_left = 64 + label_w
    grid_right = int(W) - (88 if frame_is_portrait() else 100)
    gutter = 12 if frame_is_portrait() else 18
    cw = max(80, (grid_right - grid_left - gutter) // 2)
    cap_floor = readable_floor("caption")
    body_floor = readable_floor("body")
    player_need = max(
        _quiet_pair_h(draw, row_p, max(40, label_w - 28), 200, 28, cap_floor, "caption"),
        _quiet_pair_h(draw, col_p, max(40, grid_right - grid_left), 200, 28, cap_floor, "caption"),
        36 if not dual_player else 76,
    )
    head_need = 40 if not dual_head else 80
    for lab in col_labs:
        head_need = max(head_need, _quiet_pair_h(draw, lab, max(40, cw - 8), 200, 32, body_floor, "body") + 4)
    row_need = 40 if not dual_row else 80
    for lab in row_labs:
        row_need = max(row_need, _quiet_pair_h(draw, lab, max(40, label_w - 28), 200, 32, body_floor, "body") + 8)
    tag_h = 64
    gap = 10
    foot = 24
    player_h = player_need
    head_h = head_need
    top_pad = tag_h + 8

    def room() -> tuple[int, int, int]:
        grid_top = box_y + top_pad + player_h + gap + head_h + gap
        grid_bottom = panel_bottom - foot
        avail = grid_bottom - grid_top - gutter
        return grid_top, grid_bottom, avail

    grid_top, grid_bottom, avail = room()
    target_ch = max(108, row_need)
    while avail // 2 < target_ch:
        changed = False
        if gap > 4:
            gap -= 2
            changed = True
        elif gutter > 8:
            gutter -= 2
            cw = max(80, (grid_right - grid_left - gutter) // 2)
            changed = True
        elif foot > 16:
            foot -= 2
            changed = True
        elif top_pad > 40:
            top_pad -= 2
            changed = True
        elif player_h > player_need:
            player_h -= 2
            changed = True
        elif head_h > head_need:
            head_h -= 2
            changed = True
        if not changed:
            break
        grid_top, grid_bottom, avail = room()

    ch = max(1, avail // 2)
    if ch > 240 and not (dual_row or dual_head or dual_player):
        ch = 240
        block = 2 * ch + gutter
        grid_top += max(0, (grid_bottom - grid_top - block) // 2)
    row_tops = (grid_top, grid_top + ch + gutter)
    last_row_bottom = row_tops[-1] + ch
    if last_row_bottom > grid_bottom or ch < 1:
        _record_layout_overflow("claim", "height", readable_floor("claim"))
        gutter = max(0, min(gutter, 8))
        grid_top, grid_bottom, avail = room()
        ch = max(1, avail // 2)
        row_tops = (grid_top, grid_top + ch + gutter)
        last_row_bottom = min(grid_bottom, row_tops[-1] + ch)
    if grid_right - grid_left < 160:
        _record_layout_overflow("body", "width", body_floor)
    player_top = box_y + top_pad
    header_top = player_top + player_h + gap
    header_boxes = tuple(
        (grid_left + j * (cw + gutter), header_top, grid_left + j * (cw + gutter) + cw, header_top + head_h)
        for j in range(2)
    )
    cell_boxes = tuple(
        tuple(
            (
                grid_left + j * (cw + gutter),
                row_tops[i],
                grid_left + j * (cw + gutter) + cw,
                row_tops[i] + ch,
            )
            for j in range(2)
        )
        for i in range(2)
    )
    label_boxes = tuple((80, row_tops[i] + 4, 64 + label_w - 16, row_tops[i] + ch - 4) for i in range(2))
    footer_top = last_row_bottom + 8
    footer_bottom = panel_bottom - 12
    return PayoffMatrixGeometry(
        box_y=box_y,
        box_h=box_h,
        panel=(64, box_y, int(W) - 64, panel_bottom),
        panel_bottom=panel_bottom,
        content_bottom=content_bottom,
        grid_top=grid_top,
        grid_bottom=grid_bottom,
        grid_left=grid_left,
        grid_right=grid_right,
        label_w=label_w,
        player_h=player_h,
        head_h=head_h,
        gutter=gutter,
        ch=ch,
        cw=cw,
        foot=foot,
        footer_top=footer_top,
        footer_bottom=footer_bottom,
        last_row_bottom=last_row_bottom,
        dual_player=dual_player,
        dual_head=dual_head,
        dual_row=dual_row,
        tag_box=(108, box_y + 18, int(W) - 108, box_y + top_pad),
        row_player_box=(80, player_top, 64 + label_w - 16, player_top + player_h),
        col_player_box=(grid_left, player_top, grid_right, player_top + player_h),
        header_boxes=header_boxes,
        cell_boxes=cell_boxes,
        label_boxes=label_boxes,
        row_tops=row_tops,
    )


def render_payoff_matrix(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    geom = _payoff_matrix_geometry(draw, beat, code, y, second)
    _panel(draw, geom.panel, theme["navy"], theme)
    tag = {"en": "PAYOFFS", "zh": "报酬", "zh_hk": "報酬"}.get(code, "PAYOFFS")
    if second:
        other = {"en": "PAYOFFS", "zh": "报酬", "zh_hk": "報酬"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    if tag:
        draw_mixed(draw, (108, geom.box_y + 22), tag, int(SCALE["tag"]), theme["gold"], True)
    row_p = field2(beat, "row_player", code, second) or "Row"
    col_p = field2(beat, "col_player", code, second) or "Col"
    row_labs = [
        field2(beat, "row1", code, second) or "High",
        field2(beat, "row2", code, second) or "Low",
    ]
    col_labs = [
        field2(beat, "col1", code, second) or "High",
        field2(beat, "col2", code, second) or "Low",
    ]
    cells = [
        [field2(beat, "c11", code, second), field2(beat, "c12", code, second)],
        [field2(beat, "c21", code, second), field2(beat, "c22", code, second)],
    ]
    highlight = _matrix_highlight(beat, stage)
    cap_floor = readable_floor("caption")
    body_floor = readable_floor("body")
    _paint_measured_pair(
        draw, geom.col_player_box, col_p, 28, cap_floor, "caption",
        theme["gold"], theme["bg"], align="center",
    )
    _paint_measured_pair(
        draw, geom.row_player_box, row_p, 28, cap_floor, "caption",
        theme["gold"], theme["bg"], align="center",
    )
    for j, lab in enumerate(col_labs):
        _paint_measured_pair(
            draw, geom.header_boxes[j], lab, 32, body_floor, "body",
            theme["bg"], theme["gold"], align="center",
        )
    for i, lab in enumerate(row_labs):
        _paint_measured_pair(
            draw, geom.label_boxes[i], lab, 32, body_floor, "body",
            theme["bg"], theme["gold"], align="center",
        )
    white = theme.get("white") or (247, 244, 238)
    for i in range(2):
        for j in range(2):
            x0, y0, x1, y1 = geom.cell_boxes[i][j]
            key = f"c{i + 1}{j + 1}"
            fill = theme["gold"] if highlight == key else white
            ink = theme["navy"]
            draw.rounded_rectangle([x0, y0, x1, y1], radius=18, fill=fill)
            show = True
            if stage not in (None, 0):
                if stage <= 2:
                    show = False
                elif stage == 3:
                    show = i == 0 and j == 0
            val = cells[i][j] or ""
            if show and val:
                vf = fit_font(draw, val, 56, (x1 - x0) - 40, True, readable_floor("claim"), 2, (y1 - y0) - 36, role="claim")
                _center(draw, (x0 + 16, y0 + 12, x1 - 16, y1 - 12), val, vf, ink, role="claim")


def _grid_dims(beat: dict[str, Any]) -> tuple[int, int]:
    try:
        rows = int(beat.get("rows") or 2)
    except (TypeError, ValueError):
        rows = 2
    try:
        cols = int(beat.get("cols") or 2)
    except (TypeError, ValueError):
        cols = 2
    return max(2, min(rows, 4)), max(2, min(cols, 3))


def _grid_band_text(beat: dict[str, Any], code: str, second: str | None) -> list[str]:
    """Footer, stamp, and staged captions. The grid must clear the tallest one."""
    texts = []
    for stem in ("footer", "note", "stamp"):
        text = field2(beat, stem, code, second)
        if text:
            texts.append(text)
    for n in (1, 2, 3):
        for stem in (f"caption_s{n}", f"footer_s{n}"):
            text = field2(beat, stem, code, second)
            if text:
                texts.append(text)
    return texts


def _grid_foot(beat: dict[str, Any], code: str, second: str | None, rows: int, cols: int) -> int:
    texts = _grid_band_text(beat, code, second)
    cells = rows * cols
    if not texts:
        return 36 if cells >= 6 else 20
    bilingual = any("\n" in text for text in texts)
    foot = 128 if bilingual else 88
    if cells >= 6:
        foot += 20
    return foot


@dataclass(frozen=True)
class TableGridGeometry:
    """Shared row, header, footer, and panel coordinates for table_grid."""

    rows: int
    cols: int
    box_y: int
    box_h: int
    panel: tuple[int, int, int, int]
    panel_bottom: int
    content_bottom: int
    grid_top: int
    grid_bottom: int
    grid_left: int
    grid_right: int
    label_w: int
    head_h: int
    gutter: int
    ch: int
    cw: int
    foot: int
    footer_top: int
    footer_bottom: int
    last_row_bottom: int
    dual_head: bool
    dual_row: bool
    row_tops: tuple[int, ...]
    header_boxes: tuple[tuple[int, int, int, int], ...]
    cell_boxes: tuple[tuple[tuple[int, int, int, int], ...], ...]
    label_boxes: tuple[tuple[int, int, int, int], ...]


def _pair_block_h(draw: Any, text: str, max_w: int, max_h: int, cap: int, floor: int, role: str, sub_ratio: float = 0.72, max_lines: int = 3, sub_max_lines: int = 2) -> int:
    if not text:
        return 0
    lay = measure_pair(
        draw, text, max(40, int(max_w)), max(24, int(max_h)),
        int(cap), int(floor), sub_ratio, max_lines, sub_max_lines,
        True, True, role=role,
    )
    return int(lay["h"])


def _table_cell_values(beat: dict[str, Any], code: str, second: str | None, rows: int, cols: int) -> list[str]:
    values = []
    for i in range(rows):
        for j in range(cols):
            key = f"c{i + 1}{j + 1}"
            val = str(field2(beat, key, code, second) or beat.get(key) or "").strip()
            if val:
                values.append(val)
    return values


def _table_dual_cells(beat: dict[str, Any], code: str, second: str | None, rows: int, cols: int) -> bool:
    return any(_split_pair(val)[1] for val in _table_cell_values(beat, code, second, rows, cols))


def _table_arrow_pieces(token: str) -> list[str]:
    """Keep an arrow with the run before it so portrait cells can break there."""
    raw = token or ""
    if "→" not in raw:
        return [raw] if raw else []
    parts: list[str] = []
    buf = ""
    for ch in raw:
        buf += ch
        if ch == "→":
            parts.append(buf)
            buf = ""
    if buf:
        parts.append(buf)
    return parts or [raw]


def _table_hard_wrap_token(draw: Any, token: str, size: int, max_w: int, bold: bool) -> list[str]:
    """Break an overflowing portrait token at arrows, then by character."""
    raw = token or ""
    if not raw:
        return []
    if mixed_length(draw, raw, size, bold) <= max_w:
        return [raw]
    pieces = _table_arrow_pieces(raw)
    if len(pieces) > 1:
        lines: list[str] = []
        cur = ""
        for piece in pieces:
            trial = f"{cur}{piece}"
            if cur and mixed_length(draw, trial, size, bold) > max_w:
                lines.extend(_table_hard_wrap_token(draw, cur, size, max_w, bold))
                cur = piece
            else:
                cur = trial
        if cur:
            lines.extend(_table_hard_wrap_token(draw, cur, size, max_w, bold))
        return lines or [raw]
    lines = []
    cur = ""
    for ch in raw:
        trial = f"{cur}{ch}"
        if cur and mixed_length(draw, trial, size, bold) > max_w:
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines or [raw]


def _table_pack_tokens(draw: Any, tokens: list[str], size: int, max_w: int, bold: bool, joiner: str) -> list[str]:
    lines: list[str] = []
    cur = ""
    for token in tokens:
        if not token:
            continue
        trial = token if not cur else f"{cur}{joiner}{token}"
        if mixed_length(draw, trial, size, bold) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        if mixed_length(draw, token, size, bold) <= max_w:
            cur = token
        else:
            wrapped = _table_hard_wrap_token(draw, token, size, max_w, bold)
            lines.extend(wrapped[:-1])
            cur = wrapped[-1] if wrapped else ""
    if cur:
        lines.append(cur)
    return lines


def _table_wrap_lines(draw: Any, text: str, size: int, max_w: int, bold: bool) -> list[str]:
    """Portrait table wrap: equations, arrows, and long tokens may break."""
    raw = sanitize(text or "")
    if not raw:
        return []
    max_w = max(40, int(max_w))
    if "\n" in raw:
        lines: list[str] = []
        for part in raw.split("\n"):
            lines.extend(_table_wrap_lines(draw, part, size, max_w, bold) or ([part] if part else []))
        return lines
    if any(is_cjk(ch) for ch in raw):
        tokens = [tok for tok in _cjk_tokens(raw) if tok]
        packed = _table_pack_tokens(draw, tokens, size, max_w, bold, "")
        out: list[str] = []
        for line in packed or [raw]:
            if mixed_length(draw, line, size, bold) <= max_w:
                out.append(line)
            else:
                out.extend(_table_hard_wrap_token(draw, line, size, max_w, bold))
        return out or [raw]
    words = raw.split() or [raw]
    return _table_pack_tokens(draw, words, size, max_w, bold, " ") or [raw]


def _table_portrait_pair_layout(
    draw: Any,
    text: str,
    max_w: int,
    max_h: int,
    cap: int,
    floor: int,
    *,
    sub_ratio: float = 0.72,
    max_lines: int = 6,
    sub_max_lines: int = 4,
    bold: bool = True,
    role: str = "claim",
    record: bool = True,
) -> Any:
    """Fit a portrait table pair, wrapping equations and unbreakable tokens."""
    primary, secondary = _split_pair(text)
    if not primary and not secondary:
        return None
    max_w = max(40, int(max_w))
    max_h = max(24, int(max_h))
    floor = max(int(floor), readable_floor(role, floor))
    size = max(floor, int(cap))
    second_role = {"claim": "caption", "body": "caption", "formula": "caption", "title": "title_sub"}.get(role, role)
    s_floor = readable_floor(second_role, 16) if secondary else 0

    def build(sz: int, sub_sz: int | None = None) -> tuple[Any, ...]:
        ssz = 0
        if secondary:
            ssz = max(s_floor, int(sub_sz if sub_sz is not None else sz * sub_ratio))
        p_lines = _table_wrap_lines(draw, primary, sz, max_w, bold) if primary else []
        s_lines = _table_wrap_lines(draw, secondary, ssz, max_w, False) if secondary else []
        p_lh = int(sz * (1.24 if any(is_cjk(ch) for ch in primary) else 1.12))
        s_lh = int(ssz * (1.24 if any(is_cjk(ch) for ch in secondary) else 1.14)) if secondary else 0
        gap = max(8, int(sz * 0.2)) if (secondary and p_lines) else 0
        height = p_lh * len(p_lines) + gap + s_lh * len(s_lines)
        widest = max(
            [mixed_length(draw, ln, sz, bold) for ln in p_lines]
            + [mixed_length(draw, ln, ssz, False) for ln in s_lines]
            + [0]
        )
        return ssz, p_lines, s_lines, p_lh, s_lh, gap, height, widest

    ssz = 0
    p_lines: list[str] = []
    s_lines: list[str] = []
    p_lh = s_lh = gap = height = 0
    widest = 0.0
    while True:
        ssz, p_lines, s_lines, p_lh, s_lh, gap, height, widest = build(size)
        ok = (
            widest <= max_w
            and len(p_lines) <= max_lines
            and len(s_lines) <= sub_max_lines
            and height <= max_h
        )
        if ok or size <= floor:
            break
        size -= 2
    if secondary and ssz > s_floor:
        while ssz > s_floor and (
            any(mixed_length(draw, ln, ssz, False) > max_w for ln in s_lines)
            or len(s_lines) > sub_max_lines
            or height > max_h
        ):
            ssz -= 2
            ssz, p_lines, s_lines, p_lh, s_lh, gap, height, widest = build(size, ssz)
    if record:
        _record_landscape_fit(role, size)
        if secondary:
            from slides.spec import _SLIDE_LANG, _SLIDE_SECOND

            _record_landscape_fit(second_role, ssz, lang=_SLIDE_SECOND.get() or _SLIDE_LANG.get() or "?")
        reasons = []
        if widest > max_w:
            reasons.append("width")
        if len(p_lines) > max_lines or len(s_lines) > sub_max_lines:
            reasons.append("lines")
        if height > max_h:
            reasons.append("height")
        if reasons:
            _record_layout_overflow(role, "+".join(reasons), size)
    layout = fitted_pair_layout(
        p_lines, s_lines, size, ssz if secondary else 0,
        p_lh, s_lh if secondary else 0, gap, bold,
        role=role, primary=primary, secondary=secondary, width=widest,
    )
    layout["h"] = int(height)
    layout["w"] = widest
    return layout


def _table_measure_pair(
    draw: Any,
    text: str,
    max_w: int,
    max_h: int,
    cap: int,
    floor: int,
    sub_ratio: float,
    max_lines: int,
    sub_max_lines: int,
    bold: bool = True,
    role: str = "claim",
    record: bool = True,
) -> Any:
    if frame_is_portrait():
        return _table_portrait_pair_layout(
            draw, text, max_w, max_h, cap, floor,
            sub_ratio=sub_ratio, max_lines=max_lines, sub_max_lines=sub_max_lines,
            bold=bold, role=role, record=record,
        )
    if not record:
        return measure_pair(
            draw, text, max_w, max_h, cap, floor, sub_ratio, max_lines, sub_max_lines,
            bold, True, role=role,
        )
    return measure_pair(
        draw, text, max_w, max_h, cap, floor, sub_ratio, max_lines, sub_max_lines,
        bold, role=role,
    )


def _table_token_width(draw: Any, text: str, size: int, bold: bool, cols: int = 2) -> int:
    need: float = 0
    primary, secondary = _split_pair(text)
    if frame_is_portrait():
        # Three portrait columns cannot keep every short phrase on one line
        # without crushing bilingual row labels into extra wrap lines.
        one_line_cap = 280 if cols <= 2 else 168
    else:
        one_line_cap = 640
    for chunk, chunk_size, chunk_bold in (
        (primary, size, bold),
        (secondary, readable_floor("caption"), False),
    ):
        if not chunk:
            continue
        if frame_is_portrait():
            if any(is_cjk(ch) for ch in chunk):
                tokens = [tok.strip() for tok in _cjk_tokens(chunk) if tok.strip()]
            else:
                tokens = chunk.split() or [chunk]
            for token in tokens:
                for piece in _table_arrow_pieces(token) or [token]:
                    need = max(need, mixed_length(draw, piece, chunk_size, chunk_bold) if piece else 0)
        else:
            tokens = chunk.split() or [chunk]
            for token in tokens:
                need = max(need, mixed_length(draw, token, chunk_size, chunk_bold) if token else 0)
        # Short claims such as "HK$60m" or "Company-wide" stay on one line.
        if mixed_length(draw, chunk, chunk_size, chunk_bold) <= one_line_cap:
            need = max(need, mixed_length(draw, chunk, chunk_size, chunk_bold))
    return int(need)


def _table_claim_min_width(draw: Any, beat: dict[str, Any], code: str, second: str | None, rows: int, cols: int) -> int:
    floor = readable_floor("claim")
    need: float = 0
    for val in _table_cell_values(beat, code, second, rows, cols):
        need = max(need, _table_token_width(draw, val, floor, True, cols))
    pad = 10
    return int(need + pad)


def _table_head_min_width(draw: Any, heads: Any, cols: int) -> int:
    """Keep each header token inside the column at the caption floor."""
    floor = readable_floor("caption")
    need: float = 0
    for lab in heads:
        if lab:
            need = max(need, _table_token_width(draw, lab, floor, True, cols))
    return int(need + 10) if need else 0


def _table_claim_min_height(draw: Any, beat: dict[str, Any], code: str, second: str | None, rows: int, cols: int, inner_w: int) -> int:
    floor = readable_floor("claim")
    max_lines = 6 if frame_is_portrait() else 4
    sub_lines = 4 if frame_is_portrait() else 2
    need: float = 0
    for val in _table_cell_values(beat, code, second, rows, cols):
        if frame_is_portrait():
            lay = _table_measure_pair(
                draw, val, max(40, int(inner_w)), 240, 48, floor, 0.72, max_lines, sub_lines,
                True, "claim", False,
            )
            need = max(need, int(lay["h"]) if lay else 0)
        else:
            need = max(
                need,
                _quiet_pair_h(
                    draw, val, max(40, int(inner_w)), 240, 48, floor, "claim", 0.72, max_lines, sub_lines,
                ),
            )
    return int(need)


def _table_label_floor_width(draw: Any, row_labs: Any) -> int:
    body_floor = readable_floor("body")
    cap_floor = readable_floor("caption")
    need: float = 0
    for lab in row_labs:
        primary, secondary = _split_pair(lab)
        if primary:
            font = font_for(primary, body_floor, True)
            lines = wrap(draw, primary, font, 88, True) or [primary]
            for line in lines:
                need = max(need, mixed_length(draw, line, body_floor, True))
        if secondary:
            font = font_for(secondary, cap_floor, False)
            lines = wrap(draw, secondary, font, 88, False) or [secondary]
            for line in lines:
                need = max(need, mixed_length(draw, line, cap_floor, False))
    return int(need)


def _table_label_width(draw: Any, row_labs: Any, rows: int, cols: int) -> int:
    body_floor = readable_floor("body")
    need: float = 0
    for lab in row_labs:
        primary, secondary = _split_pair(lab)
        for token in (primary or "").split() or [primary]:
            need = max(need, mixed_length(draw, token, body_floor, True) if token else 0)
        if primary:
            need = max(need, mixed_length(draw, primary, body_floor, True))
        if secondary:
            need = max(need, mixed_length(draw, secondary, readable_floor("caption"), False))
    if frame_is_portrait():
        # Portrait cards are 1080 wide. A 640 px label column leaves cells
        # too narrow for floor-size claims such as "Company-wide".
        max_label = 360 if cols <= 2 else 280
        min_label = 168 if cols <= 2 else 140
    else:
        # Long bilingual row labels such as "Contribution toward common costs"
        # stay one line at the body floor when the label column can hold them.
        max_label = 760 if cols <= 2 else 560
        min_label = 280 if rows >= 4 else 260
    return int(max(min_label, min(max_label, need + 56)))


def _table_head_heights(draw: Any, heads: Any, cw: int, dual_head: bool, rows: int) -> tuple[int, int]:
    preferred = 120 if dual_head else (80 if rows >= 4 else 72)
    floor = readable_floor("caption")
    max_lines = 4 if frame_is_portrait() else 2
    sub_lines = 3 if frame_is_portrait() else 2
    need = 0
    for lab in heads:
        if frame_is_portrait():
            lay = _table_measure_pair(
                draw, lab, max(40, cw - 8), 240, 28, floor, 0.78, max_lines, sub_lines,
                True, "caption", False,
            )
            need = max(need, int(lay["h"]) if lay else 0)
        else:
            need = max(
                need,
                _quiet_pair_h(draw, lab, max(40, cw - 8), 240, 28, floor, "caption", 0.78, max_lines, sub_lines),
            )
    measured = max(56 if not dual_head else 76, need + 8) if need else (64 if rows >= 4 else 56)
    if frame_is_portrait():
        preferred = max(preferred, measured)
    return preferred, min(preferred, measured) if need else preferred


def _table_foot_need(draw: Any, beat: dict[str, Any], code: str, second: str | None) -> int:
    texts = _grid_band_text(beat, code, second)
    if not texts:
        return 20
    floor = readable_floor("caption")
    stamp = field2(beat, "stamp", code, second)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    need = 20
    cap_lines = 2
    cap_sub = 2

    def block_h(text: str) -> int:
        if frame_is_portrait():
            lay = _table_measure_pair(
                draw, text, int(W) - 220, 160, 28, floor, 0.72, cap_lines, cap_sub,
                True, "caption", False,
            )
            return int(lay["h"]) if lay else 0
        return _pair_block_h(draw, text, int(W) - 220, 160, 28, floor, "caption", 0.72, 2, 2)

    if stamp:
        need += block_h(stamp) + 4
    captions = [footer] if footer else []
    for n in (1, 2, 3):
        cap = field2(beat, f"caption_s{n}", code, second) or field2(beat, f"footer_s{n}", code, second)
        if cap:
            captions.append(cap)
    tallest = 0
    for text in captions:
        tallest = max(tallest, block_h(text))
    if not captions and not stamp:
        tallest = max(block_h(text) for text in texts)
    return max(need + tallest, 72 if any("\n" in text for text in texts) else 56)


def _table_grid_geometry(draw: Any, beat: dict[str, Any], code: str, y: int, second: str | None = None) -> TableGridGeometry:
    """Collision-safe table_grid boxes. Row bottoms never enter the footer band."""
    rows, cols = _grid_dims(beat)
    box_y = int(y) + 8
    content_bottom = int(_content_bottom())
    box_h = _fill_h(box_y, 360)
    if box_y + box_h > content_bottom:
        box_h = max(0, content_bottom - box_y)
    panel_bottom = box_y + box_h
    heads = [field2(beat, f"col{j + 1}", code, second) or "" for j in range(cols)]
    row_labs = [field2(beat, f"row{i + 1}", code, second) or "" for i in range(rows)]
    label_w = _table_label_width(draw, row_labs, rows, cols)
    dual_head = any(_split_pair(h)[1] for h in heads)
    dual_row = any(_split_pair(lab)[1] for lab in row_labs)
    dual_cell = _table_dual_cells(beat, code, second, rows, cols)
    dual_claim = dual_row or dual_cell
    grid_right = int(W) - 72
    gutter = 10 if rows >= 4 else 14
    min_cw = max(
        120 if not frame_is_portrait() else 96,
        _table_claim_min_width(draw, beat, code, second, rows, cols),
        _table_head_min_width(draw, heads, cols),
    )
    label_token: float = 0
    body_floor = readable_floor("body")
    cap_floor = readable_floor("caption")
    portrait_wrap = 160 if cols <= 2 else 140
    for lab in row_labs:
        primary, secondary = _split_pair(lab)
        if primary:
            if frame_is_portrait():
                # Portrait CJK labels have no spaces, so the floor is the
                # longest wrapped line rather than the unspaced full string.
                font = font_for(primary, body_floor, True)
                for line in wrap(draw, primary, font, portrait_wrap, True) or [primary]:
                    label_token = max(label_token, mixed_length(draw, line, body_floor, True))
            else:
                for token in primary.split() or [primary]:
                    label_token = max(label_token, mixed_length(draw, token, body_floor, True) if token else 0)
                if mixed_length(draw, primary, body_floor, True) <= 640:
                    label_token = max(label_token, mixed_length(draw, primary, body_floor, True))
        if secondary:
            if frame_is_portrait():
                font = font_for(secondary, cap_floor, False)
                for line in wrap(draw, secondary, font, portrait_wrap, False) or [secondary]:
                    label_token = max(label_token, mixed_length(draw, line, cap_floor, False))
            else:
                for token in secondary.split() or [secondary]:
                    label_token = max(label_token, mixed_length(draw, token, cap_floor, False) if token else 0)
    min_label = (168 if cols <= 2 else 140) if frame_is_portrait() else (220 if rows >= 4 else 200)
    label_pad = 12 if frame_is_portrait() else 40
    label_floor = max(
        min_label,
        _table_label_floor_width(draw, row_labs) + label_pad,
        int(label_token + 6),
    )
    if frame_is_portrait():
        # A wrap-floor pad must not pin the column wider than the starting
        # width; cells still need room for unbreakable claims.
        label_floor = min(label_floor, max(min_label, label_w))

    def raw_cw() -> int:
        return max(1, (grid_right - (64 + label_w) - gutter * (cols - 1)) // cols)

    while raw_cw() < min_cw and gutter > 4:
        gutter -= 2
    while raw_cw() < min_cw and label_w > label_floor:
        label_w = max(label_floor, label_w - 8)
    if raw_cw() < min_cw and gutter > 2:
        gutter = 2
    while raw_cw() < min_cw and label_w > label_floor:
        label_w = max(label_floor, label_w - 4)
    grid_left = 64 + label_w
    cw = max(120 if not frame_is_portrait() else 80, raw_cw())
    preferred_head, tight_head = _table_head_heights(draw, heads, cw, dual_head, rows)
    preferred_foot = _grid_foot(beat, code, second, rows, cols)
    measured_foot = _table_foot_need(draw, beat, code, second)
    if frame_is_portrait():
        # Wrapped bilingual captions can exceed the default footer stamp.
        preferred_foot = max(preferred_foot, measured_foot)
    tight_foot = min(preferred_foot, measured_foot)
    top_pad = 64
    head_h = preferred_head
    foot = preferred_foot
    claim_pad_y = 4
    claim_inner_w = max(40, cw - (4 if frame_is_portrait() else 20))
    claim_need_h = _table_claim_min_height(
        draw, beat, code, second, rows, cols, claim_inner_w,
    )
    target_ch = max(90 if dual_claim else 72, claim_need_h + 2 * claim_pad_y)
    preferred_min = 168 if dual_claim else 108

    def room() -> tuple[int, int, int]:
        grid_top = box_y + top_pad
        grid_bottom = panel_bottom - foot
        avail = grid_bottom - grid_top - head_h - gutter * (rows - 1)
        return grid_top, grid_bottom, avail

    grid_top, grid_bottom, avail = room()
    if avail // max(1, rows) < preferred_min:
        if rows >= 4 and gutter > 6:
            gutter = 6
            cw = max(80 if frame_is_portrait() else 120, (grid_right - grid_left - gutter * (cols - 1)) // cols)
        elif gutter > 8:
            gutter = 8
            cw = max(80 if frame_is_portrait() else 120, (grid_right - grid_left - gutter * (cols - 1)) // cols)
        if top_pad > 50:
            top_pad = 50
        if head_h > tight_head:
            head_h = tight_head
        if foot > tight_foot:
            foot = tight_foot
        grid_top, grid_bottom, avail = room()
        # Keep shrinking the header and footer toward the measured floors
        # until each row can hold readable bilingual type, or nothing remains.
        while avail // max(1, rows) < target_ch:
            changed = False
            if head_h > tight_head:
                head_h -= 2
                changed = True
            elif foot > tight_foot:
                foot -= 2
                changed = True
            elif top_pad > 46:
                top_pad -= 2
                changed = True
            elif gutter > 4:
                gutter -= 2
                cw = max(80 if frame_is_portrait() else 120, (grid_right - grid_left - gutter * (cols - 1)) // cols)
                changed = True
            elif claim_pad_y > 2:
                claim_pad_y = 2
                target_ch = max(target_ch - 4, claim_need_h + 2 * claim_pad_y)
                changed = True
            if not changed:
                break
            grid_top, grid_bottom, avail = room()

    span = max(0, grid_bottom - (grid_top + head_h) - gutter * (rows - 1))
    ch = span // max(1, rows)
    if ch > 240 and not dual_claim and not frame_is_portrait():
        ch = 240
        block = head_h + rows * ch + gutter * (rows - 1)
        grid_top += max(0, (grid_bottom - grid_top - block) // 2)
    # Recompute the claim block against the laid-out cell width, then give
    # leftover chrome to the rows when a wrapped bilingual pair still needs it.
    claim_inner_w = max(40, cw - (4 if frame_is_portrait() else 20))
    claim_need_h = _table_claim_min_height(
        draw, beat, code, second, rows, cols, claim_inner_w,
    )
    if ch < claim_need_h + 2 * claim_pad_y:
        while ch < claim_need_h + 2 * claim_pad_y:
            changed = False
            if head_h > tight_head:
                head_h -= 2
                changed = True
            elif foot > tight_foot:
                foot -= 2
                changed = True
            elif top_pad > 42:
                top_pad -= 2
                changed = True
            elif claim_pad_y > 2:
                claim_pad_y = 2
                changed = True
            if not changed:
                break
            grid_top, grid_bottom, avail = room()
            span = max(0, grid_bottom - (grid_top + head_h) - gutter * (rows - 1))
            ch = span // max(1, rows)
    if ch < 1:
        _record_layout_overflow("claim", "height", readable_floor("claim"))
        ch = 1
        # Keep the painted block inside the reserved grid even if a row is thin.
        gutter = 0
        head_h = max(24, min(head_h, max(24, grid_bottom - grid_top - rows)))
        span = max(0, grid_bottom - (grid_top + head_h))
        ch = max(1, span // max(1, rows))
        if grid_top + head_h + rows * ch > grid_bottom:
            ch = max(1, (grid_bottom - grid_top - head_h) // max(1, rows))
    row_tops = tuple(grid_top + head_h + i * (ch + gutter) for i in range(rows))
    last_row_bottom = row_tops[-1] + ch if row_tops else grid_top + head_h
    if last_row_bottom > grid_bottom:
        _record_layout_overflow("claim", "height", readable_floor("claim"))
        ch = max(1, (grid_bottom - grid_top - head_h - gutter * (rows - 1)) // max(1, rows))
        row_tops = tuple(grid_top + head_h + i * (ch + gutter) for i in range(rows))
        last_row_bottom = min(grid_bottom, row_tops[-1] + ch if row_tops else grid_bottom)
    header_boxes = tuple(
        (grid_left + j * (cw + gutter), grid_top, grid_left + j * (cw + gutter) + cw, grid_top + head_h)
        for j in range(cols)
    )
    cell_boxes = tuple(
        tuple(
            (
                grid_left + j * (cw + gutter),
                row_tops[i],
                grid_left + j * (cw + gutter) + cw,
                row_tops[i] + ch,
            )
            for j in range(cols)
        )
        for i in range(rows)
    )
    label_boxes = tuple((64, row_tops[i] + 4, 64 + label_w - 4, row_tops[i] + ch - 4) for i in range(rows))
    footer_top = grid_bottom + 8
    footer_bottom = panel_bottom - 12
    return TableGridGeometry(
        rows=rows,
        cols=cols,
        box_y=box_y,
        box_h=box_h,
        panel=(64, box_y, int(W) - 64, panel_bottom),
        panel_bottom=panel_bottom,
        content_bottom=content_bottom,
        grid_top=grid_top,
        grid_bottom=grid_bottom,
        grid_left=grid_left,
        grid_right=grid_right,
        label_w=label_w,
        head_h=head_h,
        gutter=gutter,
        ch=ch,
        cw=cw,
        foot=foot,
        footer_top=footer_top,
        footer_bottom=footer_bottom,
        last_row_bottom=row_tops[-1] + ch if row_tops else last_row_bottom,
        dual_head=dual_head,
        dual_row=dual_row,
        row_tops=row_tops,
        header_boxes=header_boxes,
        cell_boxes=cell_boxes,
        label_boxes=label_boxes,
    )


def _paint_table_cell(draw: Any, box: Any, val: Any, theme: dict[str, Any], lit: bool = False, fmt: str = '', show: bool = True) -> None:
    """Paint one table_grid cell. Bilingual values use the shared pair path."""
    x0, y0, x1, y1 = box
    white = theme.get("white") or (247, 244, 238)
    fill = theme["gold"] if lit else white
    if fmt == "blank" and not lit:
        fill = theme.get("wash") or (232, 226, 214)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=fill)
    if fmt == "mark" and not lit:
        draw.rounded_rectangle([x0 + 4, y0 + 4, x1 - 4, y1 - 4], radius=12, outline=theme["gold"], width=4)
    if fmt == "quiet" and not lit:
        draw.rounded_rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], radius=12, outline=theme["muted"], width=2)
    if not (val and show):
        return
    ink = theme["navy"]
    if fmt == "blank" and not lit:
        ink = theme["muted"]
    if fmt == "quiet" and not lit:
        ink = theme["muted"]
    pad_x = 2 if frame_is_portrait() else 4
    # Tight 4-row bilingual cells need the inner box, not extra padding.
    if frame_is_portrait():
        pad_y = 4 if (y1 - y0) >= 92 else 2
    elif (y1 - y0) >= 110:
        pad_y = 6
    elif (y1 - y0) >= 92:
        pad_y = 4
    else:
        pad_y = 2
    max_lines = 6 if frame_is_portrait() else 4
    sub_lines = 4 if frame_is_portrait() else 2
    lay = _table_measure_pair(
        draw, val, max(40, (x1 - x0) - 2 * pad_x), max(24, (y1 - y0) - 2 * pad_y),
        48, readable_floor("claim"), 0.72, max_lines, sub_lines, fmt != "quiet", "claim",
    )
    paint_pair(
        draw, (x0 + pad_x, y0 + pad_y, x1 - pad_x, y1 - pad_y),
        lay, ink, ink,
    )


def render_table_grid(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """2x2 or 2x3 labeled grid. Stages: labels, cells, highlight+footer."""
    geom = _table_grid_geometry(draw, beat, code, y, second)
    record_table_collision(geom)
    _panel(draw, geom.panel, theme["navy"], theme)
    tag = {"en": "TABLE", "zh": "对照表", "zh_hk": "對照表"}.get(code, "TABLE")
    if second:
        other = {"en": "TABLE", "zh": "对照表", "zh_hk": "對照表"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, geom.box_y + 18, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    stamp = field2(beat, "stamp", code, second)
    highlight = _matrix_highlight(beat, stage)
    heads = [field2(beat, f"col{j + 1}", code, second) or "" for j in range(geom.cols)]
    for j, lab in enumerate(heads):
        x0, y0, x1, y1 = geom.header_boxes[j]
        if lab:
            head_lines = 4 if frame_is_portrait() else 2
            head_sub = 3 if frame_is_portrait() else 2
            hl = _table_measure_pair(
                draw, lab, max(40, (x1 - x0) - 8), max(geom.head_h - 8, 56), 28,
                readable_floor("caption"), 0.78, head_lines, head_sub, True, "caption",
            )
            paint_pair(draw, (x0, y0 + 4, x1, y1 - 4), hl, theme["gold"], theme["bg"], valign="top")
    for i in range(geom.rows):
        lab = field2(beat, f"row{i + 1}", code, second) or ""
        y0 = geom.row_tops[i]
        if lab:
            lab_lines = 6 if frame_is_portrait() else 3
            lab_sub = 4 if frame_is_portrait() else 2
            lx0, ly0, lx1, ly1 = geom.label_boxes[i]
            ll = _table_measure_pair(
                draw, lab, max(40, lx1 - lx0), max(24, ly1 - ly0), 32,
                readable_floor("body"), 0.72, lab_lines, lab_sub, True, "body",
            )
            paint_pair(draw, geom.label_boxes[i], ll, theme["bg"], theme["gold"])
        for j in range(geom.cols):
            key = f"c{i + 1}{j + 1}"
            val = field2(beat, key, code, second) or beat.get(key) or ""
            val = str(val).strip()
            lit = bool(highlight) and _cell_lit(highlight, key, i + 1, j + 1)
            reveal = str(beat.get("reveal") or "").strip().lower()
            show_val = _show(stage, 2)
            if reveal in {"cols", "col", "columns"} and stage not in (None, 0):
                show_val = int(stage) >= j + 2
            _paint_table_cell(
                draw, geom.cell_boxes[i][j], val, theme,
                lit=lit, fmt=_cell_fmt(beat, key), show=show_val,
            )
    caption = footer
    if stage not in (None, 0):
        caption = field2(beat, f"caption_s{int(stage)}", code, second) or field2(beat, f"footer_s{int(stage)}", code, second) or footer
    band_top = geom.footer_top
    band_bottom = geom.footer_bottom
    cap_floor = readable_floor("caption")
    if stamp and (stage in (None, 0) or _show(stage, 3)):
        cap_lines = 2
        stamp_lay = _table_measure_pair(
            draw, stamp, int(W) - 220, max(40, band_bottom - band_top), 28, cap_floor, 0.72, cap_lines, cap_lines,
            True, "caption", False,
        )
        stamp_h = max(40, int(stamp_lay["h"]) if stamp_lay else 40)
        sl = _table_measure_pair(
            draw, stamp, int(W) - 220, max(24, min(stamp_h, band_bottom - band_top)),
            28, cap_floor, 0.72, cap_lines, cap_lines, True, "caption",
        )
        paint_pair(draw, (100, band_top, int(W) - 100, band_top + stamp_h), sl, theme["gold"], theme["bg"])
        band_top += stamp_h + 4
    if caption and (stage in (None, 0) or _show(stage, 1)):
        cap_lines = 2
        fl = _table_measure_pair(
            draw, caption, int(W) - 220, max(24, band_bottom - band_top),
            28, cap_floor, 0.72, cap_lines, cap_lines, True, "caption",
        )
        paint_pair(draw, (100, band_top, int(W) - 100, band_bottom), fl, theme["gold"], theme["bg"])
    record_table_paint_collision(getattr(draw, "_vf_img", None), geom, theme)



def _series_tag(beat: dict[str, Any], code: str, second: str | None) -> str:
    """Panel tag from tag_* only. The kicker pill already names the card, so no
    default tag is painted (the old fixed FIVE DAYS / 五日 is gone)."""
    tag = field2(beat, "tag", code, second)
    if not tag:
        return ""
    p, s2 = _split_pair(tag)
    p = p.upper() if p.isascii() else p
    s2 = s2.upper() if s2 and s2.isascii() else s2
    return f"{p}  {s2}" if s2 else p


def _series_rows(beat: dict[str, Any], code: str, second: str | None, cols: int) -> int:
    """Hide row 2 when it has no label and no values."""
    if str(beat.get("rows") or "").strip() == "1":
        return 1
    if field2(beat, "row2", code, second):
        return 2
    for j in range(cols):
        key = f"c2{j + 1}"
        if str(field2(beat, key, code, second) or beat.get(key) or "").strip():
            return 2
    return 1


@dataclass(frozen=True)
class SeriesGeometry:
    """Frame-aware row, header, footer, and panel coordinates for series."""

    rows: int
    cols: int
    box_y: int
    box_h: int
    panel: tuple[int, int, int, int]
    panel_bottom: int
    content_bottom: int
    grid_top: int
    grid_bottom: int
    grid_left: int
    grid_right: int
    label_w: int
    head_h: int
    gutter: int
    ch: int
    cw: int
    foot: int
    footer_top: int
    footer_bottom: int
    last_row_bottom: int
    dual_head: bool
    dual_row: bool
    claim_pad: int
    row_tops: tuple[int, ...]
    header_boxes: tuple[tuple[int, int, int, int], ...]
    cell_boxes: tuple[tuple[tuple[int, int, int, int], ...], ...]
    label_boxes: tuple[tuple[int, int, int, int], ...]


def _series_cols(beat: dict[str, Any]) -> int:
    try:
        cols = int(beat.get("cols") or 5)
    except (TypeError, ValueError):
        cols = 5
    return max(2, min(cols, 6))


def _series_label_need(draw: Any, row_labels: Any) -> int:
    body_floor = readable_floor("body")
    need: float = 0
    for lab in row_labels:
        primary, secondary = _split_pair(lab)
        if primary:
            need = max(need, mixed_length(draw, primary, body_floor, True))
            for token in primary.split() or [primary]:
                need = max(need, mixed_length(draw, token, body_floor, True))
        if secondary:
            need = max(need, mixed_length(draw, secondary, readable_floor("caption"), False))
            for token in secondary.split() or [secondary]:
                need = max(need, mixed_length(draw, token, readable_floor("caption"), False))
        need = max(need, _quiet_pair_w(draw, lab, 420, 200, 36, body_floor, "body"))
    return int(need)


def _series_label_floor_width(draw: Any, row_labels: Any) -> int:
    """Narrowest label column that still holds wrapped row labels."""
    body_floor = readable_floor("body")
    cap_floor = readable_floor("caption")
    need: float = 0
    for lab in row_labels:
        primary, secondary = _split_pair(lab)
        if primary:
            font = font_for(primary, body_floor, True)
            lines = wrap(draw, primary, font, 88, True) or [primary]
            for line in lines:
                need = max(need, mixed_length(draw, line, body_floor, True))
        if secondary:
            font = font_for(secondary, cap_floor, False)
            lines = wrap(draw, secondary, font, 88, False) or [secondary]
            for line in lines:
                need = max(need, mixed_length(draw, line, cap_floor, False))
        need = max(need, _quiet_pair_w(draw, lab, 96, 200, 36, body_floor, "body"))
    return int(need)


def _series_claim_need(draw: Any, beat: dict[str, Any], code: str, second: str | None, rows: int, cols: int) -> int:
    floor = readable_floor("claim")
    need: float = 0
    for i in range(rows):
        for j in range(cols):
            key = f"c{i + 1}{j + 1}"
            val = str(field2(beat, key, code, second) or beat.get(key) or "").strip()
            if not val:
                continue
            primary, secondary = _split_pair(val)
            if primary:
                need = max(need, mixed_length(draw, primary, floor, True))
            if secondary:
                need = max(need, mixed_length(draw, secondary, readable_floor("caption"), False))
    return int(need)


def _series_wrap_claim_need(draw: Any, beat: dict[str, Any], code: str, second: str | None, rows: int, cols: int, max_w: int) -> int:
    floor = readable_floor("claim")
    need: float = 0
    for i in range(rows):
        for j in range(cols):
            key = f"c{i + 1}{j + 1}"
            val = str(field2(beat, key, code, second) or beat.get(key) or "").strip()
            if not val:
                continue
            primary, secondary = _split_pair(val)
            font = font_for(primary or val, floor, True)
            lines = wrap(draw, primary or val, font, max(24, int(max_w)), True) or [primary or val]
            for line in lines:
                need = max(need, mixed_length(draw, line, floor, True))
            if mixed_length(draw, primary or val, floor, True) > max_w and "," in (primary or val):
                for part in (primary or val).split(","):
                    piece = part.strip()
                    if piece:
                        need = max(need, mixed_length(draw, piece, floor, True))
            if secondary:
                s_floor = readable_floor("caption")
                s_font = font_for(secondary, s_floor, False)
                s_lines = wrap(draw, secondary, s_font, max(24, int(max_w)), False) or [secondary]
                for line in s_lines:
                    need = max(need, mixed_length(draw, line, s_floor, False))
    return int(need)


def _series_geometry(draw: Any, beat: dict[str, Any], code: str, y: int, second: str | None = None) -> SeriesGeometry:
    """Collision-safe series boxes for 16:9 landscape and 9:16 portrait."""
    cols = _series_cols(beat)
    rows = _series_rows(beat, code, second, cols)
    box_y = int(y) + 8
    content_bottom = int(_content_bottom())
    box_h = _fill_h(box_y, 360)
    if box_y + box_h > content_bottom:
        box_h = max(0, content_bottom - box_y)
    panel_bottom = box_y + box_h
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    heads = [field2(beat, f"col{j + 1}", code, second) or f"{j + 1}" for j in range(cols)]
    dual_head = any(_split_pair(h)[1] for h in heads)
    row_labels = [field2(beat, f"row{i + 1}", code, second) or "" for i in range(rows)]
    dual_row = any(_split_pair(lab)[1] for lab in row_labels)
    portrait = frame_is_portrait()
    label_need = _series_label_need(draw, row_labels)
    label_floor = _series_label_floor_width(draw, row_labels)
    if portrait:
        preferred_label = int(max(128, min(240, label_need + 40)))
        min_label = max(112, min(preferred_label, label_floor + 32))
        grid_right = int(W) - 76
        gutter = 8 if cols <= 5 else 6
        claim_pad = 10
        min_gutter = 4
        min_pad = 4
    else:
        preferred_label = int(max(170, min(360, label_need + 44)))
        min_label = max(140, min(preferred_label, label_floor + 32))
        grid_right = int(W) - 88
        gutter = 12
        claim_pad = 14
        min_gutter = 8
        min_pad = 10
    claim_need = _series_claim_need(draw, beat, code, second, rows, cols)
    label_w = preferred_label
    wrap_claims = False

    def raw_cw() -> int:
        grid_left = 64 + label_w
        return (grid_right - grid_left - gutter * (cols - 1)) // max(1, cols)

    def min_cw() -> int:
        inner = claim_need if not wrap_claims else _series_wrap_claim_need(
            draw, beat, code, second, rows, cols, max(40, raw_cw() - 2 * claim_pad),
        )
        return max(48, int(inner + 0.999) + 2 * claim_pad + 2)

    while raw_cw() < min_cw():
        changed = False
        if gutter > min_gutter:
            gutter -= 2
            changed = True
        elif claim_pad > min_pad:
            claim_pad -= 2
            changed = True
        elif label_w > min_label:
            label_w = max(min_label, label_w - 8)
            changed = True
        elif not wrap_claims:
            wrap_claims = True
            changed = True
        if not changed:
            break
    cw = raw_cw()
    if cw < 1:
        _record_layout_overflow("claim", "width", readable_floor("claim"))
        cw = 1
        gutter = 0
        label_w = max(72, min(label_w, grid_right - 64 - cols))
        cw = max(1, (grid_right - (64 + label_w)) // max(1, cols))
    elif cw < min_cw():
        _record_layout_overflow("claim", "width", readable_floor("claim"))
    grid_left = 64 + label_w
    last_right = grid_left + cols * cw + gutter * (cols - 1)
    if last_right > grid_right:
        _record_layout_overflow("claim", "width", readable_floor("claim"))
        cw = max(1, (grid_right - grid_left - gutter * (cols - 1)) // max(1, cols))
        last_right = grid_left + cols * cw + gutter * (cols - 1)
        if last_right > int(W) - 64:
            gutter = 0
            cw = max(1, (int(W) - 64 - grid_left) // max(1, cols))

    cap_floor = readable_floor("caption")
    preferred_head = 96 if dual_head else 64
    head_need = 56 if not dual_head else 76
    for lab, j in zip(heads, range(cols)):
        head_need = max(
            head_need,
            _quiet_pair_h(draw, lab, max(40, cw - 8), 200, 32, cap_floor, "caption", 0.78, 2, 2) + 8,
        )
    preferred_foot = (112 if "\n" in (footer or "") else 84) if footer else 36
    if footer:
        foot_need = _quiet_pair_h(
            draw, footer, int(W) - 220, 200, 38, cap_floor, "caption", 0.66, 2, 2,
        ) + 20
        tight_foot = max(48, min(preferred_foot, foot_need))
    else:
        tight_foot = 28
        preferred_foot = 36
    top_pad = 66 if _series_tag(beat, code, second) else 48
    head_h = max(preferred_head, head_need) if dual_head else max(preferred_head, min(preferred_head + 8, head_need))
    if not dual_head:
        head_h = preferred_head if head_need <= preferred_head else head_need
    foot = preferred_foot
    target_ch = 90 if dual_row else 72

    def vroom() -> tuple[int, int, int]:
        grid_top = box_y + top_pad
        grid_bottom = panel_bottom - foot
        gap = gutter if rows > 1 else 0
        avail = grid_bottom - grid_top - head_h - gap
        return grid_top, grid_bottom, avail

    grid_top, grid_bottom, avail = vroom()
    while avail // max(1, rows) < target_ch:
        changed = False
        if head_h > head_need:
            head_h -= 2
            changed = True
        elif foot > tight_foot:
            foot -= 2
            changed = True
        elif top_pad > 42:
            top_pad -= 2
            changed = True
        if not changed:
            break
        grid_top, grid_bottom, avail = vroom()

    if rows == 1:
        ch = min(max(target_ch, int((avail - 40) * 0.72) if avail > 40 else avail), max(target_ch, avail - 8))
        ch = max(1, min(ch, avail))
        grid_top = grid_top + max(0, (grid_bottom - grid_top - head_h - ch) // 2)
    else:
        ch = max(1, (avail - gutter) // 2)
    row_tops = tuple(grid_top + head_h + i * (ch + gutter) for i in range(rows))
    last_row_bottom = row_tops[-1] + ch if row_tops else grid_top + head_h
    if last_row_bottom > grid_bottom or ch < 1:
        _record_layout_overflow("claim", "height", readable_floor("claim"))
        grid_top, grid_bottom, avail = vroom()
        if rows == 1:
            ch = max(1, avail)
        else:
            ch = max(1, (avail - gutter) // 2)
        row_tops = tuple(grid_top + head_h + i * (ch + gutter) for i in range(rows))
        last_row_bottom = min(grid_bottom, row_tops[-1] + ch if row_tops else grid_bottom)
    header_boxes = tuple(
        (grid_left + j * (cw + gutter), grid_top, grid_left + j * (cw + gutter) + cw, grid_top + head_h)
        for j in range(cols)
    )
    cell_boxes = tuple(
        tuple(
            (
                grid_left + j * (cw + gutter),
                row_tops[i],
                grid_left + j * (cw + gutter) + cw,
                row_tops[i] + ch,
            )
            for j in range(cols)
        )
        for i in range(rows)
    )
    label_boxes = tuple((80, row_tops[i] + 4, 64 + label_w - 12, row_tops[i] + ch - 4) for i in range(rows))
    footer_top = grid_bottom + 8
    footer_bottom = panel_bottom - 12
    return SeriesGeometry(
        rows=rows,
        cols=cols,
        box_y=box_y,
        box_h=box_h,
        panel=(64, box_y, int(W) - 64, panel_bottom),
        panel_bottom=panel_bottom,
        content_bottom=content_bottom,
        grid_top=grid_top,
        grid_bottom=grid_bottom,
        grid_left=grid_left,
        grid_right=grid_right,
        label_w=label_w,
        head_h=head_h,
        gutter=gutter,
        ch=ch,
        cw=cw,
        foot=foot,
        footer_top=footer_top,
        footer_bottom=footer_bottom,
        last_row_bottom=last_row_bottom,
        dual_head=dual_head,
        dual_row=dual_row,
        claim_pad=claim_pad,
        row_tops=row_tops,
        header_boxes=header_boxes,
        cell_boxes=cell_boxes,
        label_boxes=label_boxes,
    )


def _paint_series_cell(draw: Any, box: Any, val: Any, theme: dict[str, Any], show: bool = True, pad: int = 10) -> None:
    """Paint one series value. Narrow portrait cells wrap the claim."""
    x0, y0, x1, y1 = box
    white = theme.get("white") or (247, 244, 238)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=white)
    if not (val and show):
        return
    ink = theme["navy"]
    pad = max(4, int(pad))
    inner_w = max(24, (x1 - x0) - 2 * pad)
    inner_h = max(20, (y1 - y0) - 12)
    if "\n" in val:
        lay = measure_pair(
            draw, val, inner_w, inner_h, 48, readable_floor("claim"),
            0.72, 3, 2, True, role="claim",
        )
        paint_pair(draw, (x0 + pad, y0 + 6, x1 - pad, y1 - 6), lay, ink, ink)
        return
    floor = readable_floor("claim")
    if mixed_length(draw, val, floor, True) > inner_w and "," in val:
        parts = [part.strip() for part in val.split(",") if part.strip()]
        if len(parts) >= 2:
            lines = [parts[0] + ","] + parts[1:]
            size = floor
            line_h = int(size * 1.18)
            total_h = line_h * len(lines)
            ty = y0 + max(6, ((y1 - y0) - total_h) / 2)
            for line in lines:
                tw = mixed_length(draw, line, size, True)
                if tw > inner_w:
                    _record_layout_overflow("claim", "width", size)
                tx = x0 + pad + max(0, (inner_w - tw) / 2)
                draw_mixed(draw, (tx, ty), line, size, ink, True)
                ty += line_h
            return
    vf = fit_font(
        draw, val, 48, inner_w, True, floor, 4, inner_h, role="claim",
    )
    _center(draw, (x0 + pad, y0 + 6, x1 - pad, y1 - 6), val, vf, ink, role="claim")


def render_series(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Up to two rows across up to six days.

    Default: stage 2 fills row 1, stage 3 fills row 2 and the footer.
    reveal: cells fills row 1 one cell at a time during stage 1, so a
    spoken count is on the card while it is being named.
    """
    geom = _series_geometry(draw, beat, code, y, second)
    cols = geom.cols
    rows = geom.rows
    reveal_mode = str(beat.get("reveal") or "").strip().lower()
    reveal = reveal_mode == "cells"
    row_cells = reveal_mode == "row_cells"
    first_row = reveal_mode == "first_row"
    shown = cols
    if (reveal or row_cells) and stage not in (None, 0):
        shown = min(cols, max(1, int(stage)))
    _panel(draw, geom.panel, theme["navy"], theme)
    tag = _series_tag(beat, code, second)
    if tag:
        _tag(draw, 108, geom.box_y + 18, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    heads = [field2(beat, f"col{j + 1}", code, second) or f"{j + 1}" for j in range(cols)]
    row_labels = [field2(beat, f"row{i + 1}", code, second) or "" for i in range(rows)]
    for j, lab in enumerate(heads):
        if lab:
            hl = measure_pair(
                draw, lab, geom.cw - 8, max(geom.head_h - 8, 56), 32, readable_floor("caption"),
                0.78, 2, 2, role="caption",
            )
            paint_pair(
                draw, geom.header_boxes[j],
                hl, theme["gold"], theme["bg"], valign="top",
            )
    for i in range(rows):
        lab = row_labels[i]
        if lab:
            x0, y0, x1, y1 = geom.label_boxes[i]
            ll = measure_pair(
                draw, lab, max(40, x1 - x0), max(24, y1 - y0 - 8), 36,
                readable_floor("body"), 0.72, 3, 2, role="body",
            )
            paint_pair(draw, geom.label_boxes[i], ll, theme["bg"], theme["gold"])
        for j in range(cols):
            key = f"c{i + 1}{j + 1}"
            val = str(field2(beat, key, code, second) or beat.get(key) or "").strip()
            if row_cells:
                show_val = i == 0 and (stage in (None, 0) or j < shown)
            elif first_row and stage not in (None, 0):
                show_val = i == 0 or _show(stage, 3)
            elif reveal and stage not in (None, 0):
                if i == 0:
                    show_val = j < shown or int(stage) > cols
                else:
                    show_val = int(stage) > cols + 1
            else:
                show_val = stage in (None, 0) or _show(stage, i + 2)
            box = geom.cell_boxes[i][j]
            if not show_val and (row_cells or first_row or _FOCUS.get()):
                _dim_series_cell(draw, box, theme)
            else:
                _paint_series_cell(draw, box, val, theme, show=show_val, pad=geom.claim_pad)
    if row_cells:
        foot_on = False
    elif first_row:
        foot_on = stage in (None, 0) or _show(stage, 2)
    else:
        foot_on = stage in (None, 0) or (reveal and stage not in (None, 0) and int(stage) > cols + 1) or (not reveal and _show(stage, 3))
    if footer and foot_on:
        fl = measure_pair(
            draw, footer, int(W) - 240, max(24, geom.footer_bottom - geom.footer_top),
            38, readable_floor("caption"), 0.66, 2, 2, role="caption",
        )
        paint_pair(
            draw, (100, geom.footer_top, int(W) - 100, geom.footer_bottom),
            fl, theme["gold"], theme["bg"],
        )


def _cell_fmt(beat: dict[str, Any], key: str) -> str:
    """blank, mark, or quiet. Per-cell c11_fmt wins; else fmts: c21=blank, c13=mark."""
    direct = str(beat.get(f"{key}_fmt") or "").strip().lower()
    if direct:
        return direct
    raw = str(beat.get("fmts") or beat.get("cell_fmt") or "")
    for part in raw.replace(";", ",").split(","):
        if "=" not in part:
            continue
        name, kind = part.split("=", 1)
        if name.strip().lower() == key:
            return kind.strip().lower()
    return ""


def _dim_series_cell(draw: Any, box: Any, theme: dict[str, Any]) -> None:
    """Placeholder for a value that this stage has not spoken yet."""
    x0, y0, x1, y1 = box
    fill = _blend(theme["navy"], theme.get("white") or (247, 244, 238), 0.12)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=fill)


def _paint_cell(draw: Any, box: Any, val: Any, theme: dict[str, Any], lit: bool = False, fmt: str = '', show: bool = True) -> None:
    x0, y0, x1, y1 = box
    white = theme.get("white") or (247, 244, 238)
    fill = theme["gold"] if lit else white
    if fmt == "blank" and not lit:
        fill = theme.get("wash") or (232, 226, 214)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=fill)
    if fmt == "mark" and not lit:
        draw.rounded_rectangle([x0 + 4, y0 + 4, x1 - 4, y1 - 4], radius=12, outline=theme["gold"], width=4)
    if fmt == "quiet" and not lit:
        draw.rounded_rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], radius=12, outline=theme["muted"], width=2)
    if not (val and show):
        return
    ink = theme["navy"]
    if fmt == "blank" and not lit:
        ink = theme["muted"]
    if fmt == "quiet" and not lit:
        ink = theme["muted"]
    vf = fit_font(draw, val, 48, (x1 - x0) - 28, fmt != "quiet", readable_floor("claim"), 4, (y1 - y0) - 16, role="claim")
    _center(draw, (x0 + 10, y0 + 8, x1 - 10, y1 - 8), val, vf, ink, role="claim")
