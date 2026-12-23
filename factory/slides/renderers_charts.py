"""Chart and data-visualisation renderers."""

from __future__ import annotations

from typing import Any, Literal
import math
import re

from slides.spec import W, frame_is_portrait, readable_floor
from slides.chart_geom import axes_pads
from slides.typography import (
    _center as _center_raw,
    _shared_layouts as _shared_layouts_raw,
    _split_pair,
    draw_mixed,
    field2,
    fit_font as _fit_font_raw,
    font_for,
    measure_pair as _measure_pair_raw,
    mixed_length,
    paint_pair,
    paint_pair_at,
)
from slides.canvas import (
    _blend,
    _fill_h,
    _panel,
    _show,
    _tag,
)
from slides.renderers_core import (
    _cell_fmt,
    _matrix_highlight,
    _paint_cell,
)


def fit_font(draw: Any, text: str, size: int, max_w: int, bold: bool = True, min_size: int = 28, max_lines: int = 3, max_h: int | None = None, *, role: str | None = 'body') -> Any:
    """Chart faces default to the body role so unroled shrinks stay measurable."""
    floor = max(int(min_size), readable_floor(role, min_size))
    return _fit_font_raw(
        draw, text, size, max_w, bold, floor, max(max_lines, 2) if max_lines == 1 else max_lines, max_h, role=role,
    )


def _center(draw: Any, box: Any, text: str, font: Any, fill: Any, bold: bool = True, *, role: str = 'body') -> Any:
    return _center_raw(draw, box, text, font, fill, bold, role=role)


def _block_layout(draw: Any, text: str, max_w: int, max_h: int | None, cap: int, floor: int = 24, sub_ratio: float = 0.66, max_lines: int = 3, sub_max_lines: int = 2, bold: bool = True, _shrinking: bool = False, *, role: str = 'body') -> Any:
    floor = max(int(floor), readable_floor(role, floor))
    return _measure_pair_raw(
        draw, text, max_w, max_h, cap, floor, sub_ratio, max(max_lines, 2),
        max(sub_max_lines, 2), bold, _shrinking, role=role,
    )


def _shared_layouts(draw: Any, texts: Any, max_w: int, max_h: int | None, cap: int, floor: int, sub_ratio: float, max_lines: int, sub_max_lines: int = 2, bold: bool = True, role: str = 'body') -> Any:
    floor = max(int(floor), readable_floor(role, floor))
    return _shared_layouts_raw(
        draw, texts, max_w, max_h, cap, floor, sub_ratio, max(max_lines, 2),
        max(sub_max_lines, 2), bold, role=role,
    )


def _paint_chart_text(draw: Any, xy: Any, text: str, max_w: int, size: int, fill: Any, sub_fill: Any = None, bold: bool = True, align: str = 'left', role: str = 'caption', max_h: int = 88) -> int:
    """Paint a chart label through the shared bilingual pair path."""
    if not text:
        return 0
    return paint_pair_at(
        draw, xy, text, max_w, size, fill, sub_fill or fill,
        bold=bold, align=align, role=role, max_h=max_h,
        floor=readable_floor(role, 18),
    )



def _chart_kind(beat: dict[str, Any]) -> str:
    raw = str(beat.get("chart") or beat.get("kind") or "scatter").strip().lower().replace("-", "_")
    aliases = {"hist": "histogram", "event_study": "two_line", "event": "two_line", "did": "two_line", "resid": "residual", "box": "boxplot", "means": "guesses", "strip": "guesses"}
    raw = aliases.get(raw, raw)
    if raw not in {"histogram", "scatter", "boxplot", "two_line", "residual", "guesses"}:
        return "scatter"
    return raw


def _axes(draw: Any, box: Any, theme: dict[str, Any], xlab: str, ylab: str) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    pad_l, pad_b, pad_t, pad_r = axes_pads()
    ax0, ay0 = x0 + pad_l, y1 - pad_b
    ax1, ay1 = x1 - pad_r, y0 + pad_t
    ink = theme["bg"]
    draw.line([(ax0, ay0), (ax1, ay0)], fill=ink, width=3)
    draw.line([(ax0, ay0), (ax0, ay1)], fill=ink, width=3)
    if xlab:
        xf = fit_font(draw, xlab, 28, ax1 - ax0, False, 28, 2, role="caption")
        xlab_bottom = ay0 + (80 if frame_is_portrait() else 64)
        _center(draw, (ax0, ay0 + 8, ax1, xlab_bottom), xlab, xf, theme["gold"], bold=False, role="caption")
    if ylab:
        ylab_w = 200 if frame_is_portrait() else 220
        yf = fit_font(draw, ylab, 28, ylab_w, False, 28, 2, role="caption")
        # vertical-ish label sitting left of the axis
        _center(draw, (x0 + 8, ay1, ax0 - 8, ay0), ylab, yf, theme["gold"], bold=False, role="caption")
    return ax0, ay1, ax1, ay0


def render_schematic_chart(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Named schematic only. No live data. Stages: axes, marks, annotation."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_schematic_chart_portrait
        return render_schematic_chart_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    kind = _chart_kind(beat)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {
        "histogram": {"en": "HISTOGRAM", "zh": "直方图", "zh_hk": "直方圖"},
        "scatter": {"en": "SCATTER", "zh": "散点", "zh_hk": "散點"},
        "boxplot": {"en": "BOXPLOT", "zh": "箱线图", "zh_hk": "箱線圖"},
        "two_line": {"en": "TRENDS", "zh": "趋势", "zh_hk": "趨勢"},
        "residual": {"en": "RESIDUALS", "zh": "残差", "zh_hk": "殘差"},
        "guesses": {"en": "GUESSES", "zh": "多次猜测", "zh_hk": "多次猜測"},
    }[kind].get(code, kind.upper())
    _tag(draw, 108, box_y + 16, tag, theme)
    xlab = field2(beat, "x", code, second) or field2(beat, "xlab", code, second)
    ylab = field2(beat, "y", code, second) or field2(beat, "ylab", code, second)
    note = field2(beat, "note", code, second) or field2(beat, "mark", code, second)
    ax0, ay1, ax1, ay0 = _axes(draw, (88, box_y + 56, W - 88, box_y + box_h - 18), theme, xlab if _show(stage, 1) else "", ylab if _show(stage, 1) else "")
    aw, ah = ax1 - ax0, ay0 - ay1
    gold, em, bg = theme["gold"], theme["emerald"], theme["bg"]
    if kind == "histogram" and _show(stage, 2):
        heights = (0.28, 0.46, 0.78, 0.62, 0.34, 0.16, 0.08)
        n = len(heights)
        gap = 8
        bw = max(18, (aw - gap * (n + 1)) // n)
        for i, h in enumerate(heights):
            x = ax0 + gap + i * (bw + gap)
            top = ay0 - int(ah * h)
            fill = gold if i == n - 1 else bg
            draw.rectangle([x, top, x + bw, ay0 - 1], fill=fill)
        if note and _show(stage, 3):
            _paint_chart_text(draw, (ax0 + aw - 280, ay1 + 12), note, 280, 32, gold, gold, True)
    elif kind == "scatter" and _show(stage, 2):
        raw = beat.get("points") or ""
        parsed = []
        for part in str(raw).replace("|", ";").split(";"):
            bits = [b.strip() for b in part.split(",") if b.strip()]
            if len(bits) < 2:
                continue
            try:
                parsed.append((float(bits[0]), float(bits[1])))
            except ValueError:
                continue
        flag = None
        flag_raw = str(beat.get("flag") or "")
        if "," in flag_raw:
            a, b = flag_raw.split(",", 1)
            try:
                flag = (float(a), float(b))
            except ValueError:
                flag = None
        if not parsed:
            parsed = [(9400, 310), (18600, 420)]
        xs = [p[0] for p in parsed] + ([flag[0]] if flag else [])
        xmax = max(xs) * 1.15 or 1
        crowd = _num(beat, "crowd_max", 520)
        flag_from = _num(beat, "flag_from", 4000)
        def px(v: float) -> int:
            return ax0 + int(aw * min(v, xmax) / xmax)
        def py(v: float) -> int:
            if v >= flag_from:
                return ay1 + 18
            return ay0 - int((ay0 - ay1 - 70) * min(v, crowd) / crowd)
        for xv, yv in parsed:
            if flag and abs(xv - flag[0]) < 1 and abs(yv - flag[1]) < 1 and not _show(stage, 3):
                continue
            marked = flag and abs(xv - flag[0]) < 1 and abs(yv - flag[1]) < 1
            r = 10 if marked else 8
            cx, cy = px(xv), py(yv)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=gold if marked else bg)
        bins = []
        for part in str(beat.get("bins") or "").replace("|", ";").split(";"):
            bits = [b.strip() for b in part.split(",") if b.strip()]
            if len(bits) < 2:
                continue
            try:
                bins.append((float(bits[0]), float(bits[1])))
            except ValueError:
                continue
        if bins and _show(stage, 3):
            pix = [(px(x), py(yv)) for x, yv in bins]
            if len(pix) > 1:
                draw.line(pix, fill=gold, width=4)
            for cx, cy in pix:
                draw.rectangle([cx - 9, cy - 9, cx + 9, cy + 9], fill=gold)
        fit = []
        for part in str(beat.get("fit") or "").replace("|", ";").split(";"):
            bits = [b.strip() for b in part.split(",") if b.strip()]
            if len(bits) < 2:
                continue
            try:
                fit.append((float(bits[0]), float(bits[1])))
            except ValueError:
                continue
        if len(fit) >= 2 and _show(stage, 3):
            band = _num(beat, "band", 0) if beat.get("band") not in (None, "") else None
            wide = _num(beat, "wide", 0) if beat.get("wide") not in (None, "") else None
            def _ribbon(offset: Any, fill: Any, outline: bool = False) -> None:
                if not offset:
                    return
                upper = [(px(x), py(yv + offset)) for x, yv in fit]
                lower = [(px(x), py(yv - offset)) for x, yv in reversed(fit)]
                if outline:
                    draw.line(upper, fill=fill, width=3)
                    draw.line([(px(x), py(yv - offset)) for x, yv in fit], fill=fill, width=3)
                    return
                draw.polygon(upper + lower, fill=fill)
            _ribbon(wide, gold, outline=True)
            _ribbon(band, theme["emerald"])
            draw.line([(px(x), py(yv)) for x, yv in fit], fill=theme["emerald"], width=4)
        curve = []
        for part in str(beat.get("curve") or "").replace("|", ";").split(";"):
            bits = [b.strip() for b in part.split(",") if b.strip()]
            if len(bits) < 2:
                continue
            try:
                curve.append((float(bits[0]), float(bits[1])))
            except ValueError:
                continue
        if len(curve) >= 2 and _show(stage, 3):
            draw.line([(px(x), py(yv)) for x, yv in curve], fill=gold, width=4)
        kink = []
        for part in str(beat.get("kink") or "").replace("|", ";").split(";"):
            bits = [b.strip() for b in part.split(",") if b.strip()]
            if len(bits) < 2:
                continue
            try:
                kink.append((float(bits[0]), float(bits[1])))
            except ValueError:
                continue
        if len(kink) >= 3 and _show(stage, 3):
            draw.line([(px(x), py(yv)) for x, yv in kink], fill=theme["emerald"], width=4)
            kx, ky = px(kink[1][0]), py(kink[1][1])
            draw.ellipse([kx - 8, ky - 8, kx + 8, ky + 8], fill=gold)
        if note and _show(stage, 3):
            _paint_chart_text(draw, (ax0 + 16, ay1 + 12), note, max(240, aw - 32), 32, gold, gold, True)
    elif kind == "guesses" and _show(stage, 2):
        vals = _num_list(beat, "guesses", (340, 348, 352, 358, 365, 372, 378, 386, 390))
        mark = _num(beat, "mark", 365)
        claim = _num(beat, "claim", 0) if beat.get("claim") not in (None, "") else None
        line = _num(beat, "line", 0) if beat.get("line") not in (None, "") else None
        band_lo = _num(beat, "band_lo", 0) if beat.get("band_lo") not in (None, "") else None
        band_hi = _num(beat, "band_hi", 0) if beat.get("band_hi") not in (None, "") else None
        extras = [mark] + ([claim] if claim is not None else []) + ([line] if line is not None else [])
        extras += [band_lo] if band_lo is not None else []
        extras += [band_hi] if band_hi is not None else []
        lo = min(vals + extras) - 20
        hi = max(vals + extras) + 20
        span = hi - lo or 1
        cy = (ay0 + ay1) // 2
        def gx(v: float) -> int:
            return ax0 + int(aw * (v - lo) / span)
        draw.line([(ax0, cy), (ax1, cy)], fill=bg, width=3)
        if band_lo is not None and band_hi is not None and _show(stage, 3):
            x0, x1 = gx(band_lo), gx(band_hi)
            draw.rectangle([x0, cy - 18, x1, cy + 18], fill=theme["emerald"])
        if claim is not None:
            cx = gx(claim)
            draw.line([(cx, cy - 28), (cx, cy + 28)], fill=theme["muted"], width=3)
            draw_mixed(draw, (cx - 18, cy + 36), str(beat.get("claim")), 32, theme["muted"], True)
        if line is not None and _show(stage, 3):
            lx = gx(line)
            draw.line([(lx, ay1 + 24), (lx, ay0 - 8)], fill=gold, width=3)
        for v in vals:
            cx = gx(v)
            past = line is not None and v >= line and _show(stage, 3)
            marked = abs(v - mark) < 0.5 and _show(stage, 3)
            r = 12 if marked else 8
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=gold if past or marked else bg)
        if _show(stage, 3):
            label = str(beat.get("mark") or int(mark))
            draw_mixed(draw, (gx(mark) - 18, cy - 42), label, 32, gold, True)
        if note and _show(stage, 3):
            _paint_chart_text(draw, (ax0 + 16, ay1 + 12), note, max(240, aw - 32), 32, gold, gold, True)
    elif kind == "boxplot" and _show(stage, 2):
        mid = (ax0 + ax1) // 2
        box_w = 90
        q1, med, q3 = ay0 - int(ah * 0.32), ay0 - int(ah * 0.48), ay0 - int(ah * 0.64)
        whisk_lo, whisk_hi = ay0 - int(ah * 0.18), ay0 - int(ah * 0.78)
        draw.line([(mid, whisk_lo), (mid, whisk_hi)], fill=bg, width=3)
        draw.line([(mid - 28, whisk_lo), (mid + 28, whisk_lo)], fill=bg, width=3)
        draw.line([(mid - 28, whisk_hi), (mid + 28, whisk_hi)], fill=bg, width=3)
        draw.rectangle([mid - box_w, q3, mid + box_w, q1], outline=bg, width=3)
        draw.line([(mid - box_w, med), (mid + box_w, med)], fill=gold, width=4)
        if _show(stage, 3):
            ox, oy = mid + 130, ay0 - int(ah * 0.90)
            draw.ellipse([ox - 8, oy - 8, ox + 8, oy + 8], fill=gold)
            if note:
                _paint_chart_text(draw, (ox + 16, oy - 12), note, 360, 32, gold, gold, True)
    elif kind == "two_line" and _show(stage, 2):
        # comparison (emerald) and treated (bg), event at 0.55
        ev = ax0 + int(aw * 0.55)
        draw.line([(ev, ay1 + 8), (ev, ay0)], fill=theme["muted"], width=2)
        event_mark = field2(beat, "event", code, second) or "T"
        tw = mixed_length(draw, event_mark, 32, True)
        draw_mixed(draw, (ev - tw / 2, ay1 + 10), event_mark, 32, theme["gold"], True)
        def _poly(pts: Any, color: Any, width: int = 4, dash: bool = False) -> None:
            pix = [(ax0 + int(aw * a), ay0 - int(ah * b)) for a, b in pts]
            if not dash:
                draw.line(pix, fill=color, width=width)
                return
            for i in range(len(pix) - 1):
                xA, yA = pix[i]
                xB, yB = pix[i + 1]
                segs = 8
                for k in range(segs):
                    if k % 2:
                        continue
                    t0, t1 = k / segs, (k + 1) / segs
                    draw.line([(xA + (xB - xA) * t0, yA + (yB - yA) * t0),
                               (xA + (xB - xA) * t1, yA + (yB - yA) * t1)], fill=color, width=width)
        _poly([(0.06, 0.28), (0.55, 0.40), (0.94, 0.52)], em)
        _poly([(0.06, 0.48), (0.55, 0.60)], bg)
        if _show(stage, 3):
            _poly([(0.55, 0.60), (0.94, 0.72)], gold, dash=True)
            _poly([(0.55, 0.60), (0.94, 0.88)], bg)
            # vertical DiD tick near the end
            x = ax0 + int(aw * 0.90)
            y_obs = ay0 - int(ah * 0.88)
            y_cf = ay0 - int(ah * 0.72)
            draw.line([(x, y_obs), (x, y_cf)], fill=gold, width=4)
            dash = field2(beat, "dash", code, second)
            if dash:
                _paint_chart_text(draw, (ev + 18, y_cf - 28), dash, 280, 32, gold, gold, True)
            if note:
                _paint_chart_text(draw, (ax0 + 16, ay1 + 36), note, max(240, aw - 32), 32, gold, gold, True)
    elif kind == "residual" and _show(stage, 2):
        raw = beat.get("points") or ""
        parsed = []
        for part in str(raw).replace("|", ";").split(";"):
            bits = [b.strip() for b in part.split(",") if b.strip()]
            if len(bits) < 2:
                continue
            try:
                parsed.append((float(bits[0]), float(bits[1])))
            except ValueError:
                continue
        fit = []
        for part in str(beat.get("fit") or "").replace("|", ";").split(";"):
            bits = [b.strip() for b in part.split(",") if b.strip()]
            if len(bits) < 2:
                continue
            try:
                fit.append((float(bits[0]), float(bits[1])))
            except ValueError:
                continue
        flag_y = None
        flag_raw = str(beat.get("flag") or "")
        if "," in flag_raw:
            try:
                flag_y = float(flag_raw.split(",", 1)[1])
            except ValueError:
                flag_y = None
        mid = (ay0 + ay1) // 2
        draw.line([(ax0, mid), (ax1, mid)], fill=theme["muted"], width=2)
        if parsed and len(fit) >= 2:
            fx0, fy0 = fit[0]
            fx1, fy1 = fit[1]
            slope = (fy1 - fy0) / (fx1 - fx0) if fx1 != fx0 else 0
            rows = []
            for xv, yv in parsed:
                pred = fy0 + slope * (xv - fx0)
                rows.append((xv, yv - pred, flag_y is not None and abs(yv - flag_y) < 1))
            xs = [r[0] for r in rows]
            xmin, xmax = min(xs), max(xs)
            span = (xmax - xmin) or 1
            crowd = _num(beat, "crowd_max", 80)
            for xv, resid, marked in rows:
                cx = ax0 + int(aw * (xv - xmin) / span)
                if marked and _show(stage, 3):
                    cy = ay1 + 18
                    draw.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=gold)
                    continue
                if marked:
                    continue
                cy = mid - int((mid - ay1 - 70) * max(-crowd, min(crowd, resid)) / crowd)
                draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=bg)
        else:
            pts = [(0.10, 8), (0.18, -14), (0.26, 6), (0.34, -10), (0.42, 16),
                   (0.50, -6), (0.58, 22), (0.66, -18), (0.74, 28), (0.82, -24), (0.90, 34)]
            for frac, dy in pts:
                cx = ax0 + int(aw * frac)
                cy = mid - dy
                draw.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=bg)
            if _show(stage, 3):
                draw.line([(ax0 + int(aw * 0.12), mid - 6), (ax0 + int(aw * 0.92), mid - 40)], fill=gold, width=3)
        if note and _show(stage, 3):
            _paint_chart_text(draw, (ax0 + 16, ay1 + 12), note, max(240, aw - 32), 32, gold, gold, True)


def _dag_nodes(beat: dict[str, Any], code: str, second: str | None = None) -> list[tuple[str, str]]:
    nodes = []
    for i in range(1, 6):
        nid = str(beat.get(f"n{i}_id") or beat.get(f"n{i}") or "").strip()
        lab = field2(beat, f"n{i}_label", code, second) or field2(beat, f"n{i}", code, second) or nid
        if nid or lab:
            nodes.append((nid or f"N{i}", lab or nid))
    if nodes:
        return nodes
    # compact fallback: nodes_en: "X, T, Y"
    raw = field2(beat, "nodes", code, second) or beat.get("nodes") or ""
    parts = [p.strip() for p in str(raw).replace(";", ",").split(",") if p.strip()]
    return [(p, p) for p in parts[:5]]


def _dag_edges(beat: dict[str, Any]) -> list[tuple[str, str]]:
    edges = []
    raw_list = beat.get("edges")
    if isinstance(raw_list, list):
        seq = raw_list
    else:
        seq = [beat.get(f"e{i}") for i in range(1, 8)]
        extra = beat.get("edges")
        if extra:
            seq.append(extra)
    for item in seq:
        if not item:
            continue
        if isinstance(item, dict):
            a, b = item.get("from") or item.get("a"), item.get("to") or item.get("b")
        else:
            text = str(item).replace("→", "->").replace("=>", "->")
            if "->" not in text:
                continue
            a, b = text.split("->", 1)
        a, b = str(a).strip(), str(b).strip()
        if a and b:
            edges.append((a, b))
    return edges


def _dag_layout(n: int, ax0: int, ay1: int, ax1: int, ay0: int) -> list[tuple[int, int]]:
    cx, cy = (ax0 + ax1) // 2, (ay1 + ay0) // 2
    dx, dy = (ax1 - ax0) // 3, (ay0 - ay1) // 3
    if n <= 1:
        return [(cx, cy)]
    if n == 2:
        return [(cx - dx, cy), (cx + dx, cy)]
    if n == 3:
        return [(cx, cy - dy), (cx - dx, cy + dy // 2), (cx + dx, cy + dy // 2)]
    if n == 4:
        return [(cx, cy - dy), (cx + dx, cy), (cx, cy + dy), (cx - dx, cy)]
    return [(cx - dx, cy - dy), (cx + dx, cy - dy), (cx - dx, cy + dy), (cx, cy + dy // 6), (cx + dx, cy + dy)]


def render_dag(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Nodes, then edges, then one highlighted path plus a role tag."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_dag_portrait
        return render_dag_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "DAG", "zh": "因果图", "zh_hk": "因果圖"}.get(code, "DAG")
    _tag(draw, 108, box_y + 16, tag, theme)
    nodes = _dag_nodes(beat, code, second)
    edges = _dag_edges(beat)
    role = field2(beat, "role", code, second)
    hi_raw = str(beat.get("highlight") or beat.get("highlight_edge") or "").replace("→", "->")
    hi = tuple(p.strip() for p in hi_raw.split("->", 1)) if "->" in hi_raw else ()
    ax0, ay1, ax1, ay0 = 120, box_y + 70, W - 120, box_y + box_h - 70
    pts = _dag_layout(len(nodes), ax0, ay1, ax1, ay0)
    pos = {nodes[i][0]: pts[i] for i in range(len(nodes))}
    # also index by label
    for nid, lab in nodes:
        pos.setdefault(lab, pos[nid])
    r = 96
    if _show(stage, 2):
        for a, b in edges:
            if a not in pos or b not in pos:
                continue
            x0, y0 = pos[a]
            x1, y1 = pos[b]
            lit = hi == (a, b) and _show(stage, 3)
            color = theme["gold"] if lit else theme["bg"]
            width = 6 if lit else 3
            dx, dy = x1 - x0, y1 - y0
            dist = math.hypot(dx, dy) or 1
            ux, uy = dx / dist, dy / dist
            sx, sy = x0 + ux * (r + 4), y0 + uy * (r + 4)
            ex, ey = x1 - ux * (r + 4), y1 - uy * (r + 4)
            draw.line([(sx, sy), (ex, ey)], fill=color, width=width)
            hx, hy = -uy, ux
            draw.polygon(
                [
                    (ex, ey),
                    (ex - ux * 16 + hx * 8, ey - uy * 16 + hy * 8),
                    (ex - ux * 16 - hx * 8, ey - uy * 16 - hy * 8),
                ],
                fill=color,
            )
    if _show(stage, 1):
        for (nid, lab), (cx, cy) in zip(nodes, pts):
            lit = bool(hi) and nid in hi and _show(stage, 3)
            fill = theme["gold"] if lit else theme.get("white") or (247, 244, 238)
            draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)
            lf = fit_font(draw, lab, 32, 2 * r - 16, True, 32, 3, 2 * r - 20)
            _center(draw, (cx - r + 8, cy - r + 10, cx + r - 8, cy + r - 10), lab, lf, theme["navy"])
    if role and _show(stage, 3):
        rf = fit_font(draw, role, 28, W - 220, True, 28, 2, role="caption")
        role_h = 78 if "\n" in role else 48
        _center(draw, (100, box_y + box_h - role_h - 12, W - 100, box_y + box_h - 12), role, rf, theme["gold"], role="caption")


def _mini_table(draw: Any, beat: dict[str, Any], code: str, second: str | None, box: Any, prefix: str, title_stem: str, rows: int, cols: Any, stage: int | None, show_from: int, highlight: Any, theme: dict[str, Any]) -> None:
    x0, y0, x1, y1 = box
    title = field2(beat, title_stem, code, second) or ""
    if title:
        tf = fit_font(draw, title, 32, x1 - x0 - 24, True, 32, 2)
        _paint_chart_text(
            draw, (x0 + 12, y0 + 10), title, x1 - x0 - 24,
            int(getattr(tf, "size", 32) or 32), theme["gold"], theme["bg"], True,
        )
    label_w = 188
    head_h = 48
    grid_top = y0 + 48
    grid_left = x0 + label_w
    grid_right = x1 - 12
    grid_bottom = y1 - 12
    gutter = 8
    cw = max(70, (grid_right - grid_left - gutter * (cols - 1)) // max(cols, 1))
    avail = grid_bottom - grid_top - head_h - gutter * (rows - 1)
    ch = max(44, avail // max(rows, 1))
    white = theme.get("white") or (247, 244, 238)
    show = stage in (None, 0) or int(stage) >= show_from
    for j in range(cols):
        lab = field2(beat, f"{prefix}col{j + 1}", code, second) or ""
        cx = grid_left + j * (cw + gutter)
        if lab and show:
            lf = fit_font(draw, lab, 32, cw - 8, True, 32, 2)
            lsz = int(getattr(lf, "size", 32) or 32)
            _paint_chart_text(
                draw, (cx, grid_top), lab, cw, lsz, theme["bg"], theme["gold"], True, align="center",
            )
    for i in range(rows):
        lab = field2(beat, f"{prefix}row{i + 1}", code, second) or ""
        ry = grid_top + head_h + i * (ch + gutter)
        if lab and show:
            lf = fit_font(draw, lab, 32, label_w - 16, True, 32, 2, ch - 8)
            _center(draw, (x0 + 8, ry, x0 + label_w - 8, ry + ch), lab, lf, theme["bg"])
        for j in range(cols):
            cx = grid_left + j * (cw + gutter)
            key = f"{prefix}c{i + 1}{j + 1}"
            val = field2(beat, key, code, second) or beat.get(key) or ""
            val = str(val).strip()
            lit = highlight in {key, f"{prefix}row{i + 1}", title_stem, prefix} and (stage in (None, 0) or int(stage) >= 3)
            _paint_cell(draw, (cx, ry, cx + cw, ry + ch), val, theme, lit=lit, fmt=_cell_fmt(beat, key), show=show)


def render_pair(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Two small tables. Stage 1 fills the left, stage 2 the right, stage 3 the mark."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_pair_portrait
        return render_pair_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "PAIR", "zh": "对照", "zh_hk": "對照"}.get(code, "PAIR")
    if second:
        other = {"en": "PAIR", "zh": "对照", "zh_hk": "對照"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    highlight = str(_matrix_highlight(beat, stage) or "").strip().lower()
    gap = 18
    inner_top = box_y + 52
    inner_bottom = box_y + box_h - (52 if footer else 16)
    mid = 64 + (W - 128 - gap) // 2
    left_box = (84, inner_top, mid, inner_bottom)
    right_box = (mid + gap, inner_top, W - 84, inner_bottom)
    def dims(prefix: str, default_rows: int) -> tuple[int, int]:
        try:
            rows = int(beat.get(f"{prefix}rows") or default_rows)
        except (TypeError, ValueError):
            rows = default_rows
        try:
            cols = int(beat.get(f"{prefix}cols") or 2)
        except (TypeError, ValueError):
            cols = 2
        return max(1, min(rows, 3)), max(1, min(cols, 2))
    lrows, lcols = dims("l", 3)
    rrows, rcols = dims("r", 3)
    _mini_table(draw, beat, code, second, left_box, "l", "left", lrows, lcols, stage, 1, highlight, theme)
    _mini_table(draw, beat, code, second, right_box, "r", "right", rrows, rcols, stage, 2, highlight, theme)
    if footer and _show(stage, 3):
        ff = fit_font(draw, footer, 26, W - 220, True, 18, 1, role="caption")
        _center(draw, (100, box_y + box_h - 46, W - 100, box_y + box_h - 12), footer, ff, theme["gold"], role="caption")


def _num_list(beat: dict[str, Any], key: str, default: Any) -> list[float]:
    raw = beat.get(key)
    if raw is None or raw == "":
        return list(default)
    if isinstance(raw, (list, tuple)):
        parts = raw
    else:
        parts = str(raw).replace(";", ",").split(",")
    out = []
    for part in parts:
        try:
            out.append(float(str(part).strip()))
        except ValueError:
            continue
    return out or list(default)


def _num(beat: dict[str, Any], key: str, default: Any) -> float:
    raw = beat.get(key)
    if raw is None or raw == "":
        return default
    try:
        return float(str(raw).strip())
    except ValueError:
        return default


def _mini_hist(draw: Any, box: Any, heights: Any, theme: dict[str, Any], mark_last: bool = True) -> None:
    x0, y0, x1, y1 = box
    ax0, ay0 = x0 + 36, y1 - 28
    ax1, ay1 = x1 - 12, y0 + 8
    ink = theme["bg"]
    draw.line([(ax0, ay0), (ax1, ay0)], fill=ink, width=3)
    draw.line([(ax0, ay0), (ax0, ay1)], fill=ink, width=3)
    aw, ah = ax1 - ax0, ay0 - ay1
    n = len(heights)
    gap = 6
    bw = max(10, (aw - gap * (n + 1)) // n)
    for i, h in enumerate(heights):
        x = ax0 + gap + i * (bw + gap)
        top = ay0 - int(ah * h)
        fill = theme["gold"] if mark_last and i == n - 1 else ink
        draw.rectangle([x, top, x + bw, ay0 - 1], fill=fill)


def render_pair_chart(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Two schematic histograms. Stage 1 draws the left, stage 2 the right, stage 3 the notes."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_pair_chart_portrait
        return render_pair_chart_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "TWO WIDTHS", "zh": "两种组距", "zh_hk": "兩種組距"}.get(code, "TWO WIDTHS")
    if second:
        other = {"en": "TWO WIDTHS", "zh": "两种组距", "zh_hk": "兩種組距"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    gap = 28
    inner_top = box_y + 58
    inner_bottom = box_y + box_h - (58 if footer else 20)
    mid = 64 + (W - 128 - gap) // 2
    left_bars = _num_list(beat, "left_bars", (0.22, 0.58, 0.30, 0.74, 0.36, 0.62, 0.24, 0.18, 0.42))
    right_bars = _num_list(beat, "right_bars", (0.34, 0.82, 0.48, 0.16))
    panels = ((88, mid, "left", left_bars), (mid + gap, W - 88, "right", right_bars))
    for x0, x1, stem, heights in panels:
        title = field2(beat, stem, code, second) or ""
        show = stage in (None, 0) or int(stage) >= (1 if stem == "left" else 2)
        if title and show:
            tf = fit_font(draw, title, 26, x1 - x0 - 16, True, 18, 1)
            _paint_chart_text(
                draw, (x0, inner_top), title, x1 - x0 - 16,
                int(getattr(tf, "size", 24) or 24), theme["gold"], theme["bg"], True,
            )
        if show:
            _mini_hist(draw, (x0, inner_top + 40, x1, inner_bottom - 28), heights, theme, mark_last=True)
        cap = field2(beat, f"{stem}_note", code, second) or ""
        if cap and _show(stage, 3):
            cf = fit_font(draw, cap, 22, x1 - x0 - 8, False, 16, 1)
            _paint_chart_text(
                draw, (x0, inner_bottom - 24), cap, x1 - x0 - 8,
                int(getattr(cf, "size", 20) or 20), theme["gold"], theme["bg"], False,
            )
    if footer and _show(stage, 3):
        ff = fit_font(draw, footer, 26, W - 220, True, 18, 1, role="caption")
        _center(draw, (100, box_y + box_h - 48, W - 100, box_y + box_h - 12), footer, ff, theme["gold"], role="caption")


def _pair_cloud(draw: Any, box: Any, points: Any, fit: Any, theme: dict[str, Any], show_line: bool) -> None:
    x0, y0, x1, y1 = box
    xs = [p[0] for p in points] or [0, 1]
    ys = [p[1] for p in points] + [p[1] for p in fit]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    spanx = (xmax - xmin) or 1
    spany = (ymax - ymin) or 1
    def px(x: float) -> int:
        return x0 + 16 + int((x1 - x0 - 32) * (x - xmin) / spanx)
    def py(yv: float) -> int:
        return y1 - 16 - int((y1 - y0 - 32) * (yv - ymin) / spany)
    for x, yv in points:
        cx, cy = px(x), py(yv)
        draw.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=theme["bg"])
    if show_line and len(fit) >= 2:
        draw.line([(px(a), py(b)) for a, b in fit], fill=theme["emerald"], width=4)


def render_pair_slope(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Two Mondays, two clouds, two green lines. Stage 1 left, stage 2 right, stage 3 the tilt."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_pair_slope_portrait
        return render_pair_slope_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "TWO MONDAYS", "zh": "两个周一", "zh_hk": "兩個周一"}.get(code, "TWO MONDAYS")
    if second:
        other = {"en": "TWO MONDAYS", "zh": "两个周一", "zh_hk": "兩個周一"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    gap = 28
    inner_top = box_y + 58
    inner_bottom = box_y + box_h - (58 if footer else 20)
    mid = 64 + (W - 128 - gap) // 2

    def pairs(key: str) -> list[tuple[float, float]]:
        out = []
        for part in str(beat.get(key) or "").replace("|", ";").split(";"):
            bits = [b.strip() for b in part.split(",") if b.strip()]
            if len(bits) < 2:
                continue
            try:
                out.append((float(bits[0]), float(bits[1])))
            except ValueError:
                continue
        return out

    panels = (
        (88, mid, "left", pairs("left_points"), pairs("left_fit")),
        (mid + gap, W - 88, "right", pairs("right_points"), pairs("right_fit")),
    )
    for x0, x1, stem, points, fit in panels:
        title = field2(beat, stem, code, second) or ""
        show = stage in (None, 0) or int(stage) >= (1 if stem == "left" else 2)
        if title and show:
            _paint_chart_text(draw, (x0, inner_top), title, x1 - x0, 32, theme["gold"], theme["bg"], True)
        if show and points:
            _pair_cloud(draw, (x0, inner_top + 40, x1, inner_bottom - 8), points, fit, theme, _show(stage, 3) or stage in (None, 0))
    if footer and _show(stage, 3):
        ff = fit_font(draw, footer, 26, W - 220, True, 18, 1, role="caption")
        _center(draw, (100, box_y + box_h - 48, W - 100, box_y + box_h - 12), footer, ff, theme["gold"], role="caption")


def _one_box(draw: Any, cx: float, scale: Any, theme: dict[str, Any], lo: float, q1: float, med: float, q3: float, hi: float, flag: Any = None) -> None:
    def y(v: float) -> Any:
        return scale(v)
    ink = theme["bg"]
    draw.line([(cx, y(lo)), (cx, y(hi))], fill=ink, width=4)
    draw.line([(cx - 28, y(lo)), (cx + 28, y(lo))], fill=ink, width=3)
    draw.line([(cx - 28, y(hi)), (cx + 28, y(hi))], fill=ink, width=3)
    draw.rectangle([cx - 54, y(q3), cx + 54, y(q1)], outline=ink, width=4)
    draw.line([(cx - 54, y(med)), (cx + 54, y(med))], fill=theme["gold"], width=5)
    if flag is not None:
        fy = y(flag)
        draw.ellipse([cx - 10, fy - 10, cx + 10, fy + 10], fill=theme["gold"])


def render_pair_box(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Two boxplots on one cup scale. Stage 1 left, stage 2 right, stage 3 the far shop."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_pair_box_portrait
        return render_pair_box_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "SAME SCALE", "zh": "同一尺度", "zh_hk": "同一尺度"}.get(code, "SAME SCALE")
    if second:
        other = {"en": "SAME SCALE", "zh": "同一尺度", "zh_hk": "同一尺度"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second)
    bilingual = "\n" in (footer or "")
    top = box_y + 64
    label_band = 36
    foot_band = (78 if bilingual else 44) if footer else 8
    bottom = box_y + box_h - label_band - foot_band - 8
    ax = 150
    draw.line([(ax, top + 70), (ax, bottom)], fill=theme["bg"], width=3)
    draw.line([(ax, top), (ax, top + 36)], fill=theme["bg"], width=3)
    draw_mixed(draw, (ax - 10, top + 40), "//", 22, theme["gold"], True)
    for cups, label, yy in (
        (_num(beat, "tick_lo", 0), str(beat.get("tick_lo") or "0"), bottom),
        (_num(beat, "tick_mid", 400), str(beat.get("tick_mid") or "400"), bottom - (bottom - top - 90) * 0.72),
        (_num(beat, "tick_hi", 4200), str(beat.get("tick_hi") or "4200"), top + 8),
    ):
        draw.line([(ax - 8, yy), (ax + 8, yy)], fill=theme["bg"], width=2)
        draw_mixed(draw, (70, yy - 12), label, 32, theme["bg"], True)
    crowd_top = top + 90
    crowd = _num(beat, "crowd_max", 520)
    flag_from = _num(beat, "flag_from", 4000)
    def scale(v: float) -> float:
        if v >= flag_from:
            return top + 18
        return bottom - (bottom - crowd_top) * (min(v, crowd) / crowd)
    left = field2(beat, "left", code, second) or "Left"
    right = field2(beat, "right", code, second) or "Right"
    show_left = stage in (None, 0) or int(stage) >= 1
    show_right = stage in (None, 0) or int(stage) >= 2
    left_flag = _num(beat, "left_flag", None)
    right_flag = _num(beat, "right_flag", None)
    if show_left:
        _one_box(
            draw, 620, scale, theme,
            _num(beat, "left_lo", 280), _num(beat, "left_q1", 360), _num(beat, "left_med", 390),
            _num(beat, "left_q3", 420), _num(beat, "left_hi", 500),
            left_flag if _show(stage, 3) else None,
        )
        _paint_chart_text(draw, (500, bottom + 8), left, 240, 32, theme["gold"], theme["bg"], True, align="center")
    if show_right:
        _one_box(
            draw, 1180, scale, theme,
            _num(beat, "right_lo", 250), _num(beat, "right_q1", 280), _num(beat, "right_med", 310),
            _num(beat, "right_q3", 340), _num(beat, "right_hi", 360),
            right_flag if _show(stage, 3) else None,
        )
        _paint_chart_text(draw, (1060, bottom + 8), right, 240, 32, theme["gold"], theme["bg"], True, align="center")
    if footer and _show(stage, 3):
        ff = fit_font(draw, footer, 24, W - 280, True, 18, 2, role="caption")
        _center(draw, (140, box_y + box_h - foot_band - 4, W - 140, box_y + box_h - 10), footer, ff, theme["gold"], role="caption")


def render_coin(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Two faces. Stage 1 chosen, stage 2 drawn, stage 3 the note."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_coin_portrait
        return render_coin_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "COIN", "zh": "硬币", "zh_hk": "硬幣"}.get(code, "COIN")
    if second:
        other = {"en": "COIN", "zh": "硬币", "zh_hk": "硬幣"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    faces = (
        (field2(beat, "left", code, second) or "Chosen", 1, theme["gold"]),
        (field2(beat, "right", code, second) or "Drawn", 2, theme["emerald"]),
    )
    gap = 80
    d = 280
    x = (W - (d * 2 + gap)) // 2
    cy = box_y + box_h // 2 - 16
    for label, show_from, ink in faces:
        if stage in (None, 0) or int(stage) >= show_from:
            box = (x, cy - d // 2, x + d, cy + d // 2)
            draw.ellipse(box, outline=ink, width=8)
            _center(draw, box, label, fit_font(draw, label, 40, d - 48, True, 22, 2), ink)
        x += d + gap
    if footer and _show(stage, 3):
        ff = fit_font(draw, footer, 26, W - 220, True, 18, 1, role="caption")
        _center(draw, (100, box_y + box_h - 48, W - 100, box_y + box_h - 12), footer, ff, theme["gold"], role="caption")


def render_mix(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """One gap, two unnamed stories. Stage 1 the gap, stage 2 the split, stage 3 the note. No shares."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_mix_portrait
        return render_mix_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "MIXED", "zh": "混着", "zh_hk": "混住"}.get(code, "MIXED")
    if second:
        other = {"en": "MIXED", "zh": "混着", "zh_hk": "混住"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    left = field2(beat, "left", code, second) or "Rent"
    right = field2(beat, "right", code, second) or "Already"
    ax0, ax1 = 280, W - 280
    cy = box_y + 150
    draw.rounded_rectangle([ax0, cy - 28, ax1, cy + 28], radius=12, fill=theme["gold"])
    gap = field2(beat, "gap", code, second) or "420 − 310"
    draw_mixed(draw, (ax0, cy - 68), gap, 32, theme["gold"], True)
    if _show(stage, 2):
        mid = (ax0 + ax1) // 2
        draw.line([(mid, cy + 48), (mid, cy + 130)], fill=theme["bg"], width=3)
        draw.rounded_rectangle([ax0, cy + 130, mid - 16, cy + 186], radius=12, outline=theme["emerald"], width=3)
        draw.rounded_rectangle([mid + 16, cy + 130, ax1, cy + 186], radius=12, outline=theme["bg"], width=3)
        _center(draw, (ax0, cy + 130, mid - 16, cy + 186), left, fit_font(draw, left, 28, mid - ax0 - 40, True, 18, 1), theme["emerald"])
        _center(draw, (mid + 16, cy + 130, ax1, cy + 186), right, fit_font(draw, right, 28, ax1 - mid - 40, True, 18, 1), theme["bg"])
    if footer and _show(stage, 3):
        ff = fit_font(draw, footer, 26, W - 220, True, 18, 1, role="caption")
        _center(draw, (100, box_y + box_h - 48, W - 100, box_y + box_h - 12), footer, ff, theme["gold"], role="caption")


def render_shrink(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """A step pulled toward zero. Stage 1 the copy, stage 2 the pull, stage 3 the note."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_shrink_portrait
        return render_shrink_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "PULL", "zh": "拉", "zh_hk": "拉"}.get(code, "PULL")
    if second:
        other = {"en": "PULL", "zh": "拉", "zh_hk": "拉"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    full = _num(beat, "full", 80)
    pulled = _num(beat, "pulled", 25)
    ax0, ax1 = 220, W - 180
    cy = box_y + box_h // 2 - 8
    span = full or 1
    def end(v: float) -> int:
        return ax0 + int((ax1 - ax0) * max(v, 0) / span)
    draw.line([(ax0, cy), (ax1, cy)], fill=theme["bg"], width=3)
    draw.line([(ax0, cy - 18), (ax0, cy + 18)], fill=theme["bg"], width=3)
    draw_mixed(draw, (ax0 - 36, cy + 28), "0", 32, theme["bg"], True)
    unit = field2(beat, "unit", code, second)
    if unit and _show(stage, 2):
        draw_mixed(draw, (ax0 - 8, cy - 78), unit, 32, theme["gold"], True)
    if stage in (None, 0) or int(stage) >= 1:
        draw.rectangle([ax0, cy - 28, end(full), cy + 28], fill=theme["gold"])
        draw_mixed(draw, (end(full) + 12, cy - 48), str(beat.get("full") or int(full)), 32, theme["gold"], True)
    if _show(stage, 2):
        draw.rectangle([ax0, cy - 14, end(pulled), cy + 14], fill=theme["emerald"])
        draw_mixed(draw, (end(pulled) + 12, cy + 20), str(beat.get("pulled") or int(pulled)), 32, theme["emerald"], True)
    if footer and _show(stage, 3):
        ff = fit_font(draw, footer, 26, W - 220, True, 18, 1, role="caption")
        _center(draw, (100, box_y + box_h - 48, W - 100, box_y + box_h - 12), footer, ff, theme["gold"], role="caption")


def render_turns(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """A row of Mondays. One is grey, in turn. Stage 1 the row, stage 2 the grey day, stage 3 the note."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_turns_portrait
        return render_turns_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "TURNS", "zh": "轮流", "zh_hk": "輪流"}.get(code, "TURNS")
    if second:
        other = {"en": "TURNS", "zh": "轮流", "zh_hk": "輪流"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    days = [p.strip() for p in str(beat.get("days") or "Mon;Tue;Wed;Thu").replace(",", ";").split(";") if p.strip()]
    hold = int(_num(beat, "hold", 2)) - 1
    n = max(1, min(len(days), 5))
    days = days[:n]
    gap = 28
    chip_w = min(280, (W - 220 - gap * (n - 1)) // n)
    row_w = n * chip_w + (n - 1) * gap
    x = (W - row_w) // 2
    cy = box_y + box_h // 2 - 10
    white = theme.get("white") or (247, 244, 238)
    for i, day in enumerate(days):
        show = stage in (None, 0) or int(stage) >= 1
        grey = i == hold and _show(stage, 2)
        if not show:
            continue
        box = (x, cy - 70, x + chip_w, cy + 70)
        draw.rounded_rectangle(box, radius=18, fill=theme["muted"] if grey else white)
        ink = theme["bg"] if grey else theme["navy"]
        _center(draw, box, day, fit_font(draw, day, 36, chip_w - 24, True, 20, 1), ink)
        x += chip_w + gap
    if footer and _show(stage, 3):
        ff = fit_font(draw, footer, 26, W - 220, True, 18, 1, role="caption")
        _center(draw, (100, box_y + box_h - 48, W - 100, box_y + box_h - 12), footer, ff, theme["gold"], role="caption")


_RANK_SORTED = {"sorted", "sort", "asc", "ascending"}
_RANK_GIVEN = {"as_given", "given", "raw", "unsorted", "written"}
_RANK_MARK_OFF = {"none", "off", "no", "0"}
_RANK_MARK_ON = {"middle", "mid", "center", "centre"}
_RANK_MARK_ENDS = {"ends", "end", "extremes", "minmax", "min_max"}
_RANK_SPAN_ALL = {"ends", "all", "full", "extremes", "minmax", "min_max"}


def _split_rank_list(raw: Any) -> list[str]:
    """Semicolon list, or a YAML list. Commas stay inside a value (4,200)."""
    if raw is None or raw is False:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(part).strip() for part in raw if str(part).strip()]
    text = str(raw).strip()
    if not text:
        return []
    return [part.strip() for part in text.replace("；", ";").split(";") if part.strip()]


def _rank_value_keys(code: str) -> tuple[str, ...]:
    if code == "zh_hk":
        return ("values_zh_hk", "values_zh", "values")
    if code == "zh":
        return ("values_zh_cn", "values_zh", "values")
    return ("values_en", "values")


def _values_for(beat: dict[str, Any], code: str) -> list[str]:
    for key in _rank_value_keys(code):
        if key in beat and beat.get(key) not in (None, ""):
            return _split_rank_list(beat.get(key))
    return []


def _vstem_count(beat: dict[str, Any]) -> int:
    n = 0
    for i in range(1, 7):
        if not any(str(beat.get(f"v{i}{suf}") or "").strip() for suf in ("", "_en", "_zh", "_zh_cn", "_zh_hk")):
            break
        n += 1
    return n


def rank_value_count(beat: dict[str, Any]) -> int:
    """How many chips this beat names, before the 6-chip paint cap."""
    lists = [row for row in (_values_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if lists:
        return max(len(row) for row in lists)
    return _vstem_count(beat)


def _order_token(beat: dict[str, Any]) -> str:
    return str(beat.get("order") or "").strip().lower().replace("-", "_").replace(" ", "_")


def rank_order_mode(beat: dict[str, Any]) -> str:
    """sorted rearranges; as_given keeps the written order."""
    if _order_token(beat) in _RANK_GIVEN:
        return "as_given"
    return "sorted"


def _rank_number(text: str) -> float | None:
    primary = str(text or "").split("\n", 1)[0].strip()
    token = (
        primary.replace(",", "")
        .replace(" ", "")
        .replace("−", "-")
        .replace("–", "-")
        .replace("—", "-")
    )
    if not token:
        return None
    try:
        return float(token)
    except ValueError:
        return None


def rank_sorted(cells: list[str]) -> list[str]:
    """Low to high when every value is a number. Otherwise A–Z on the primary label."""
    nums = [_rank_number(cell) for cell in cells]
    if nums and all(num is not None for num in nums):
        order = sorted(range(len(cells)), key=lambda i: (nums[i], i))
    else:
        order = sorted(range(len(cells)), key=lambda i: (cells[i].split("\n", 1)[0].casefold(), i))
    return [cells[i] for i in order]


def rank_middles(n: int) -> list[int]:
    """0-based. Odd n: the one middle. Even n: the two middle positions."""
    if n <= 0:
        return []
    if n % 2:
        return [n // 2]
    return [n // 2 - 1, n // 2]


def rank_marks_middle(beat: dict[str, Any]) -> bool:
    raw = str(beat.get("mark") or "").strip().lower()
    return raw not in _RANK_MARK_OFF and raw not in _RANK_MARK_ENDS and not _rank_index_token(raw)


def _rank_index_token(raw: str) -> bool:
    raw = str(raw or "").strip()
    return bool(raw) and bool(re.fullmatch(r"\d+(\s*[;,]\s*\d+)*", raw)) and raw != "0"


def _rank_indices(raw: str, n: int) -> list[int]:
    out = []
    for part in re.split(r"[;,]", str(raw or "")):
        part = part.strip()
        if part.isdigit() and 1 <= int(part) <= n:
            out.append(int(part) - 1)
    return sorted(set(out))


def rank_marked(beat: dict[str, Any], n: int) -> list[int]:
    """0-based ordered positions to gold on stage 3.

    mark: middle (default) -> one middle (odd) or two middles (even);
    mark: ends -> first and last; mark: 2;4 -> 1-based positions; mark: none -> nothing.
    """
    raw = str(beat.get("mark") or "").strip().lower()
    if raw in _RANK_MARK_OFF or n <= 0:
        return []
    if raw in _RANK_MARK_ENDS:
        return sorted({0, n - 1})
    if _rank_index_token(raw):
        return _rank_indices(raw, n)
    return rank_middles(n)


def rank_span(beat: dict[str, Any], n: int) -> tuple[int, int] | None:
    """(lo, hi) 0-based ordered positions for the stage-3 bracket, or None.

    span: ends (or all) -> whole line; span: 2-4 -> positions 2 to 4 (1-based).
    """
    raw = beat.get("span")
    if raw is None or raw is False or n < 2:
        return None
    token = str(raw).strip().lower().replace("–", "-").replace("—", "-").replace(" ", "")
    if not token or token in _RANK_MARK_OFF:
        return None
    if token in _RANK_SPAN_ALL:
        return (0, n - 1)
    m = re.fullmatch(r"(\d+)-(\d+)", token)
    if m:
        lo, hi = int(m.group(1)) - 1, int(m.group(2)) - 1
        if 0 <= lo < hi < n:
            return (lo, hi)
    return None


def rank_break(beat: dict[str, Any], n: int) -> int | None:
    """0-based ordered position that sits after an axis break, or None.

    break: 5 puts a gap with // marks before the 5th place (one far value).
    """
    raw = beat.get("break")
    if raw is None or raw is False or n < 3:
        return None
    token = str(raw).strip().lower()
    if token in ("last", "top", "high"):
        return n - 1
    if token in ("first", "low"):
        return 1
    if token.isdigit() and 2 <= int(token) <= n:
        return int(token) - 1
    return None


def _rank_label_keys(code: str) -> tuple[str, ...]:
    if code == "zh_hk":
        return ("labels_zh_hk", "labels_zh", "labels")
    if code == "zh":
        return ("labels_zh_cn", "labels_zh", "labels")
    return ("labels_en", "labels")


def _rank_labels_for(beat: dict[str, Any], code: str) -> list[str]:
    for key in _rank_label_keys(code):
        if key in beat and beat.get(key) not in (None, ""):
            return _split_rank_list(beat.get(key))
    return []


def _rank_lstem_count(beat: dict[str, Any]) -> int:
    n = 0
    for i in range(1, 7):
        if not any(str(beat.get(f"l{i}{suf}") or "").strip() for suf in ("", "_en", "_zh", "_zh_cn", "_zh_hk")):
            break
        n += 1
    return n


def rank_labels(beat: dict[str, Any], code: str = 'en', second: str | None = None) -> list[str]:
    """Optional small caption per chip (Shop A). Travels with its value when sorted."""
    primary = _rank_labels_for(beat, code)
    if primary:
        cells = primary[:6]
        if second and second != code:
            other = _rank_labels_for(beat, second)[:6]
            if other and other != cells:
                cells = [
                    left if i >= len(other) or not other[i] or other[i] == left else f"{left}\n{other[i]}"
                    for i, left in enumerate(cells)
                ]
        return cells
    n = _rank_lstem_count(beat)
    return [field2(beat, f"l{i}", code, second) for i in range(1, n + 1)][:6]


def rank_sorted_order(cells: list[str]) -> list[int]:
    """Index permutation that rank_sorted applies."""
    nums = [_rank_number(cell) for cell in cells]
    if nums and all(num is not None for num in nums):
        return sorted(range(len(cells)), key=lambda i: (nums[i], i))
    return sorted(range(len(cells)), key=lambda i: (cells[i].split("\n", 1)[0].casefold(), i))


def rank_cells(beat: dict[str, Any], code: str = 'en', second: str | None = None) -> list[str]:
    """Up to six chips. `values` wins; otherwise v1..v6. Second language sits under the first."""
    primary = _values_for(beat, code)
    if primary:
        cells = primary[:6]
        if second and second != code:
            other = _values_for(beat, second)[:6]
            if other and other != cells:
                paired = []
                for i, left in enumerate(cells):
                    right = other[i] if i < len(other) else ""
                    paired.append(left if not right or right == left else f"{left}\n{right}")
                cells = paired
        return cells
    n = _vstem_count(beat)
    return [field2(beat, f"v{i}", code, second) for i in range(1, n + 1)][:6]


def rank_line_problems(beat: dict[str, Any]) -> list[str]:
    problems = []
    n = rank_value_count(beat)
    if n < 3 or n > 6:
        problems.append(f"rank_line needs 3 to 6 values, found {n}.")
    lengths = [len(row) for row in (_values_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if len(set(lengths)) > 1:
        problems.append("rank_line value lists differ in length across languages.")
    order = _order_token(beat)
    if order and order not in _RANK_SORTED and order not in _RANK_GIVEN:
        problems.append("rank_line order must be sorted or as_given.")
    mark = str(beat.get("mark") or "").strip().lower()
    if mark and mark not in _RANK_MARK_ON and mark not in _RANK_MARK_OFF and mark not in _RANK_MARK_ENDS:
        if not _rank_index_token(mark) or len(_rank_indices(mark, n)) != len(re.split(r"[;,]", mark)):
            problems.append("rank_line mark must be middle, ends, none, or 1-based positions such as 2;4.")
    raw_span = beat.get("span")
    if raw_span not in (None, False, "") and str(raw_span).strip().lower() not in _RANK_MARK_OFF:
        if rank_span(beat, n) is None:
            problems.append("rank_line span must be ends (or all) or a 1-based range such as 2-4 inside the line.")
    raw_break = beat.get("break")
    if raw_break not in (None, False, "") and rank_break(beat, n) is None:
        problems.append("rank_line break must be a 1-based place from 2 to the count (e.g. break: 5), or last.")
    lab_lengths = [len(row) for row in (_rank_labels_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if not lab_lengths and _rank_lstem_count(beat):
        lab_lengths = [_rank_lstem_count(beat)]
    if lab_lengths and n and any(ln != n for ln in lab_lengths):
        problems.append("rank_line labels length must match the value count.")
    return problems


def render_rank_line(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """An ordered value line. Stage 1 as written, stage 2 ordered, stage 3 gold mark(s),
    optional span bracket + span text, and footer.

    mark: middle (default) golds the middle (two middles when even); ends golds the
    first and last; 2;4 golds positions; none leaves the chips plain. Optional
    labels (Shop A) sit small above each value and travel with it when sorted.
    The layout reserves the bracket and footer rows from stage 1, so nothing jumps.
    """
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_rank_line_portrait
        return render_rank_line_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "RANK", "zh": "排序", "zh_hk": "排序"}.get(code, "RANK")
    if second:
        other = {"en": "RANK", "zh": "排序", "zh_hk": "排序"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    span_text = _minus_sign(field2(beat, "span", code, second) or "")
    given = rank_cells(beat, code, second)
    labels = rank_labels(beat, code, second)
    if len(labels) != len(given):
        labels = []
    if rank_order_mode(beat) == "as_given":
        perm = list(range(len(given)))
    else:
        perm = rank_sorted_order(given)
    show_ordered = _show(stage, 2)
    idx = perm if show_ordered else list(range(len(given)))
    cells = [given[i] for i in idx]
    labs = [labels[i] for i in idx] if labels else []
    n = len(cells)
    lit_on = show_ordered and _show(stage, 3)
    marked = set(rank_marked(beat, n)) if lit_on else set()
    span = rank_span(beat, n)
    footer_two = "\n" in (footer or "")
    foot = (112 if footer_two else 88) if footer else 28
    # span row: bracket + text (bilingual text takes two lines)
    span_h = 0
    if span:
        span_h = 34 + ((108 if "\n" in span_text else 72) if span_text else 0)
    badge = 56
    rule = 28
    top_limit = box_y + 72
    bottom_limit = box_y + box_h - foot
    avail = bottom_limit - top_limit - badge - rule - span_h
    has_labels = len(rank_labels(beat, code, second)) == len(given) and bool(given)
    chip_cap = 270 if has_labels else 220
    chip_h = max(140, min(chip_cap, int(avail * (0.72 if (span or has_labels) else 0.55))))
    block = badge + chip_h + rule + span_h
    chip_top = top_limit + badge + max(0, (bottom_limit - top_limit - block) // 2)
    white = theme.get("white") or (247, 244, 238)
    if n:
        gap = 18 if n >= 5 else 28
        brk = rank_break(beat, n)
        extra = 96 if brk is not None else 0
        max_w = W - 192
        chip_w = max(96, (max_w - gap * (n - 1) - extra) // n)
        chip_w = min(chip_w, 320)
        use_break = brk is not None and show_ordered
        row_w = n * chip_w + (n - 1) * gap + (extra if use_break else 0)
        x0 = (W - row_w) // 2
        y_line = chip_top + chip_h + 16
        lefts = []
        xx = x0
        for i in range(n):
            if use_break and i == brk:
                xx += extra
            lefts.append(xx)
            xx += chip_w + gap
        if show_ordered and n >= 2:
            if use_break and brk is not None:
                gx0 = lefts[brk - 1] + chip_w + gap // 2
                gx1 = lefts[brk] - gap // 2
                draw.line([(x0, y_line), (gx0 + 10, y_line)], fill=theme["gold"], width=5)
                draw.line([(gx1 - 10, y_line), (x0 + row_w, y_line)], fill=theme["gold"], width=5)
                for cxb in (gx0 + 22, gx1 - 22):
                    draw.line([(cxb - 10, y_line + 16), (cxb + 10, y_line - 16)], fill=theme["gold"], width=5)
                dots_y = y_line
                for k in range(3):
                    dx = (gx0 + gx1) / 2 + (k - 1) * 14
                    draw.ellipse([dx - 3, dots_y - 3, dx + 3, dots_y + 3], fill=theme["gold"])
            else:
                draw.line([(x0, y_line), (x0 + row_w, y_line)], fill=theme["gold"], width=5)
        lab_lays = []
        if labs:
            lab_lays = [
                _block_layout(draw, lab, chip_w - 24, 112, 36, 32, 0.72, 2, 2) if lab else None for lab in labs
            ]
            common = min([l["size"] for l in lab_lays if l] or [32])
            lab_lays = [
                _block_layout(draw, lab, chip_w - 24, 112, common, 32, 0.72, 2, 2) if lab else None for lab in labs
            ]
        lab_h = max([l["h"] for l in lab_lays if l] or [0])
        val_lays = []
        for val in cells:
            vh = chip_h - 24 - (lab_h + 6 if lab_h else 0)
            val_lays.append(_block_layout(draw, val, chip_w - 28, vh, 80 if lab_h else 68, 22, 0.6, 2) if val else None)
        centers = []
        for i, val in enumerate(cells):
            x = lefts[i]
            lit = i in marked
            box = (x, chip_top, x + chip_w, chip_top + chip_h)
            draw.rounded_rectangle(box, radius=18, fill=theme["gold"] if lit else white)
            cx = x + chip_w / 2
            centers.append((x, x + chip_w))
            if show_ordered:
                r = 24
                cy = chip_top - 36
                if n >= 2:
                    draw.line([(cx, chip_top + chip_h), (cx, chip_top + chip_h + 16)], fill=theme["gold"], width=4)
                draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=theme["gold"] if lit else theme["bg"])
                _center(
                    draw,
                    (cx - r, cy - r, cx + r, cy + r),
                    str(i + 1),
                    fit_font(draw, str(i + 1), 30, 40, True, 18, 1),
                    theme["navy"],
                )
            vy0 = chip_top + 8
            if lab_h and i < len(lab_lays) and lab_lays[i]:
                paint_pair(
                    draw,
                    (x + 10, chip_top + 14, x + chip_w - 10, chip_top + 14 + lab_h),
                    lab_lays[i],
                    theme["navy"] if lit else theme["muted"],
                    theme["navy"] if lit else theme["muted"],
                )
            if lab_h:
                vy0 = chip_top + 14 + lab_h
            if val_lays[i]:
                paint_pair(draw, (x + 10, vy0, x + chip_w - 10, chip_top + chip_h - 8), val_lays[i], theme["navy"], theme["muted"])
        if span and lit_on:
            lo, hi = span
            bx0 = centers[lo][0] + 6
            bx1 = centers[hi][1] - 6
            by = y_line + 22
            tick = 18
            draw.line([(bx0, by), (bx0, by + tick)], fill=white, width=4)
            draw.line([(bx1, by), (bx1, by + tick)], fill=white, width=4)
            draw.line([(bx0, by + tick), (bx1, by + tick)], fill=white, width=4)
            mid = (bx0 + bx1) / 2
            draw.line([(mid, by + tick), (mid, by + tick + 10)], fill=white, width=4)
            if span_text:
                th = span_h - 34
                sl = _block_layout(draw, span_text, max(360, int(bx1 - bx0) - 20), th, 48, 22, 0.66, 1, 1)
                paint_pair(draw, (bx0, by + tick + 12, bx1, by + tick + 12 + th), sl, theme["gold"], theme["bg"])
    if footer and _show(stage, 3):
        fl = _block_layout(draw, footer, W - 240, foot - 24, 36, 20, 0.72, 1, 1, role="caption")
        paint_pair(draw, (100, box_y + box_h - foot + 8, W - 100, box_y + box_h - 16), fl, theme["gold"], theme["bg"])


def render_redraw(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Two redraws. Stage 1 left handful, stage 2 right, stage 3 the repeated row."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_redraw_portrait
        return render_redraw_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "REDRAW", "zh": "重抽", "zh_hk": "重抽"}.get(code, "REDRAW")
    if second:
        other = {"en": "REDRAW", "zh": "重抽", "zh_hk": "重抽"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second)
    gap = 28
    inner_top = box_y + 58
    inner_bottom = box_y + box_h - (58 if footer else 20)
    mid = 64 + (W - 128 - gap) // 2
    panels = ((88, mid, "l", 1), (mid + gap, W - 88, "r", 2))
    white = theme.get("white") or (247, 244, 238)
    for x0, x1, stem, show_from in panels:
        title = field2(beat, "left" if stem == "l" else "right", code, second) or ""
        show = stage in (None, 0) or int(stage) >= show_from
        if title and show:
            _paint_chart_text(draw, (x0, inner_top), title, x1 - x0, 32, theme["gold"], theme["bg"], True)
        chips = []
        for i in range(1, 4):
            lab = field2(beat, f"{stem}{i}", code, second)
            if lab:
                chips.append(lab)
        if not show:
            continue
        ch = 78
        for i, lab in enumerate(chips):
            ry = inner_top + 48 + i * (ch + 14)
            repeated = stem == "r" and i == 1 and _show(stage, 3)
            fill = theme["gold"] if repeated else white
            draw.rounded_rectangle([x0, ry, x1 - 8, ry + ch], radius=16, fill=fill)
            ink = theme["navy"]
            lf = fit_font(draw, lab, 28, x1 - x0 - 36, True, 18, 1)
            _center(draw, (x0 + 12, ry, x1 - 20, ry + ch), lab, lf, ink)
    if footer and _show(stage, 3):
        ff = fit_font(draw, footer, 26, W - 220, True, 18, 1, role="caption")
        _center(draw, (100, box_y + box_h - 46, W - 100, box_y + box_h - 12), footer, ff, theme["gold"], role="caption")



_FREQ_MARK_OFF = {"none", "off", "no", "0"}
_FREQ_MARK_ALL = {"all", "every", "each"}
_FREQ_MARK_TALL = {"tallest", "max", "mode", "highest", ""}


def _split_freq_list(raw: Any) -> list[str]:
    """Semicolon list, or a YAML list. Commas stay inside a label."""
    if raw is None or raw is False:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(part).strip() for part in raw if str(part).strip()]
    text = str(raw).strip()
    if not text:
        return []
    return [part.strip() for part in text.replace("；", ";").split(";") if part.strip()]


def _freq_label_keys(code: str) -> tuple[str, ...]:
    if code == "zh_hk":
        return ("labels_zh_hk", "labels_zh", "labels")
    if code == "zh":
        return ("labels_zh_cn", "labels_zh", "labels")
    return ("labels_en", "labels")


def _freq_labels_for(beat: dict[str, Any], code: str) -> list[str]:
    for key in _freq_label_keys(code):
        if key in beat and beat.get(key) not in (None, ""):
            return _split_freq_list(beat.get(key))
    return []


def _freq_lstem_count(beat: dict[str, Any]) -> int:
    n = 0
    for i in range(1, 7):
        if not any(str(beat.get(f"l{i}{suf}") or "").strip() for suf in ("", "_en", "_zh", "_zh_cn", "_zh_hk")):
            break
        n += 1
    return n


def freq_counts(beat: dict[str, Any]) -> list[float]:
    raw = beat.get("counts")
    if raw is None or raw == "":
        return []
    if isinstance(raw, (list, tuple)):
        parts = raw
    else:
        parts = str(raw).replace("；", ";").replace(",", ";").split(";")
    out = []
    for part in parts:
        token = str(part).strip().replace(",", "")
        if not token:
            continue
        try:
            out.append(float(token))
        except ValueError:
            continue
    return out


def freq_bar_count(beat: dict[str, Any]) -> int:
    counts = freq_counts(beat)
    if counts:
        return len(counts)
    lists = [row for row in (_freq_labels_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if lists:
        return max(len(row) for row in lists)
    return _freq_lstem_count(beat)


def freq_labels(beat: dict[str, Any], code: str = 'en', second: str | None = None) -> list[str]:
    """Category labels under the bars. labels wins; otherwise l1..l6."""
    primary = _freq_labels_for(beat, code)
    if primary:
        cells = primary[:6]
        if second and second != code:
            other = _freq_labels_for(beat, second)[:6]
            if other and other != cells:
                paired = []
                for i, left in enumerate(cells):
                    right = other[i] if i < len(other) else ""
                    paired.append(left if not right or right == left else f"{left}\n{right}")
                cells = paired
        return cells
    n = _freq_lstem_count(beat)
    return [field2(beat, f"l{i}", code, second) for i in range(1, n + 1)][:6]


def _freq_mark_token(beat: dict[str, Any]) -> str:
    return str(beat.get("mark") or "").strip().lower().replace("-", "_").replace(" ", "_")


def freq_marked_indices(beat: dict[str, Any]) -> list[int]:
    """0-based bars to gold on stage 3. Default: every bar that ties for the maximum count."""
    counts = freq_counts(beat)
    n = len(counts) or freq_bar_count(beat)
    token = _freq_mark_token(beat)
    if token in _FREQ_MARK_OFF:
        return []
    if token in _FREQ_MARK_ALL:
        return list(range(n))
    # explicit 1-based indices: "2" or "2;3"
    if token and token not in _FREQ_MARK_TALL:
        picked = []
        for part in token.replace(",", ";").split(";"):
            part = part.strip()
            if not part:
                continue
            try:
                idx = int(part) - 1
            except ValueError:
                continue
            if 0 <= idx < n:
                picked.append(idx)
        if picked:
            return sorted(set(picked))
    if not counts:
        return []
    top = max(counts)
    return [i for i, c in enumerate(counts) if c == top]


def freq_bars_problems(beat: dict[str, Any]) -> list[str]:
    problems = []
    n = freq_bar_count(beat)
    if n < 2 or n > 6:
        problems.append(f"freq_bars needs 2 to 6 bars, found {n}.")
    counts = freq_counts(beat)
    if not counts:
        problems.append("freq_bars needs counts (e.g. 40;280;100).")
    elif n and len(counts) != n and _freq_lstem_count(beat):
        problems.append("freq_bars counts length must match the label count.")
    lengths = [len(row) for row in (_freq_labels_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if len(set(lengths)) > 1:
        problems.append("freq_bars label lists differ in length across languages.")
    if counts and lengths and any(len(row) != len(counts) for row in (_freq_labels_for(beat, code) for code in ("en", "zh", "zh_hk")) if row):
        problems.append("freq_bars labels and counts differ in length.")
    return problems


def render_freq_bars(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Frequency bars for mode. Stage 1 labels, stage 2 bars+counts, stage 3 gold tallest + footer."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_freq_bars_portrait
        return render_freq_bars_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "COUNT", "zh": "清点", "zh_hk": "清點"}.get(code, "COUNT")
    if second:
        other = {"en": "COUNT", "zh": "清点", "zh_hk": "清點"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    labels = freq_labels(beat, code, second)
    counts = freq_counts(beat)
    n = max(len(labels), len(counts), 1)
    while len(labels) < n:
        labels.append("")
    while len(counts) < n:
        counts.append(0.0)
    labels = labels[:n]
    counts = counts[:n]
    marked = set(freq_marked_indices(beat)) if _show(stage, 3) else set()
    show_bars = _show(stage, 2)
    foot = (112 if "\n" in (footer or "") else 88) if footer else 28
    label_band = 128 if any(_split_pair(l)[1] for l in labels) else 96
    count_band = 58
    top = box_y + 64
    bottom = box_y + box_h - foot - label_band
    axis_y = bottom
    max_c = max(counts) if counts else 1.0
    if max_c <= 0:
        max_c = 1.0
    chart_h = max(40, axis_y - top - count_band)
    gap = 28 if n <= 3 else 18
    max_w = W - 220
    bar_w = max(72, (max_w - gap * (n - 1)) // n)
    bar_w = min(bar_w, 380 if n <= 3 else 320)
    row_w = n * bar_w + (n - 1) * gap
    x0 = (W - row_w) // 2
    # baseline
    draw.line([(x0 - 12, axis_y), (x0 + row_w + 12, axis_y)], fill=theme["bg"], width=4)
    white = theme.get("white") or (247, 244, 238)
    ink = theme["bg"]
    x = x0
    for i, (lab, count) in enumerate(zip(labels, counts)):
        # label under axis always from stage 1
        if _show(stage, 1) and lab:
            ll = _block_layout(draw, lab, bar_w + 8, label_band - 12, 36, 32, 0.7, 2, 2)
            paint_pair(draw, (x - 4, axis_y + 10, x + bar_w + 4, axis_y + label_band - 2), ll, theme["bg"], theme["gold"], valign="top")
        if show_bars:
            h = int(chart_h * (count / max_c)) if max_c else 0
            h = max(h, 8 if count > 0 else 4)
            top_y = axis_y - h
            lit = i in marked
            fill = theme["gold"] if lit else white
            draw.rounded_rectangle([x, top_y, x + bar_w, axis_y - 2], radius=14, fill=fill)
            # count above bar
            count_txt = str(int(count)) if float(count).is_integer() else str(count)
            cf = fit_font(draw, count_txt, 46, bar_w, True, 20, 1)
            _center(draw, (x, top_y - count_band, x + bar_w, top_y - 4), count_txt, cf, theme["gold"] if lit else theme["bg"])
        else:
            # stage 1 stub so the axis reads as a chart before the bars grow
            draw.rounded_rectangle([x + 8, axis_y - 10, x + bar_w - 8, axis_y - 2], radius=6, fill=ink)
        x += bar_w + gap
    if footer and _show(stage, 3):
        fl = _block_layout(draw, footer, W - 240, foot - 24, 36, 20, 0.72, 1, 1, role="caption")
        paint_pair(draw, (100, box_y + box_h - foot + 8, W - 100, box_y + box_h - 16), fl, theme["gold"], theme["bg"])





def _split_balance_list(raw: Any) -> list[str]:
    """Semicolon list, or a YAML list. Commas stay inside a value (1,200)."""
    if raw is None or raw is False:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(part).strip() for part in raw if str(part).strip()]
    text = str(raw).strip()
    if not text:
        return []
    return [part.strip() for part in text.replace("；", ";").split(";") if part.strip()]


def _balance_value_keys(code: str) -> tuple[str, ...]:
    if code == "zh_hk":
        return ("values_zh_hk", "values_zh", "values")
    if code == "zh":
        return ("values_zh_cn", "values_zh", "values")
    return ("values_en", "values")


def _balance_values_for(beat: dict[str, Any], code: str) -> list[str]:
    for key in _balance_value_keys(code):
        if key in beat and beat.get(key) not in (None, ""):
            return _split_balance_list(beat.get(key))
    return []


def _balance_vstem_count(beat: dict[str, Any]) -> int:
    n = 0
    for i in range(1, 7):
        if not any(str(beat.get(f"v{i}{suf}") or "").strip() for suf in ("", "_en", "_zh", "_zh_cn", "_zh_hk")):
            break
        n += 1
    return n


def balance_value_count(beat: dict[str, Any]) -> int:
    lists = [row for row in (_balance_values_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if lists:
        return max(len(row) for row in lists)
    return _balance_vstem_count(beat)


def balance_cells(beat: dict[str, Any], code: str = 'en', second: str | None = None) -> list[str]:
    """Up to six chips. `values` wins; otherwise v1..v6."""
    primary = _balance_values_for(beat, code)
    if primary:
        cells = primary[:6]
        if second and second != code:
            other = _balance_values_for(beat, second)[:6]
            if other and other != cells:
                paired = []
                for i, left in enumerate(cells):
                    right = other[i] if i < len(other) else ""
                    paired.append(left if not right or right == left else f"{left}\n{right}")
                cells = paired
        return cells
    n = _balance_vstem_count(beat)
    return [field2(beat, f"v{i}", code, second) for i in range(1, n + 1)][:6]


def _balance_label_keys(code: str) -> tuple[str, ...]:
    if code == "zh_hk":
        return ("labels_zh_hk", "labels_zh", "labels")
    if code == "zh":
        return ("labels_zh_cn", "labels_zh", "labels")
    return ("labels_en", "labels")


def _balance_labels_for(beat: dict[str, Any], code: str) -> list[str]:
    for key in _balance_label_keys(code):
        if key in beat and beat.get(key) not in (None, ""):
            return _split_balance_list(beat.get(key))
    return []


def _balance_lstem_count(beat: dict[str, Any]) -> int:
    n = 0
    for i in range(1, 7):
        if not any(str(beat.get(f"l{i}{suf}") or "").strip() for suf in ("", "_en", "_zh", "_zh_cn", "_zh_hk")):
            break
        n += 1
    return n


def balance_labels(beat: dict[str, Any], code: str = 'en', second: str | None = None) -> list[str]:
    """Optional shop/category labels above the chips. labels wins; otherwise l1..l6."""
    primary = _balance_labels_for(beat, code)
    if primary:
        cells = primary[:6]
        if second and second != code:
            other = _balance_labels_for(beat, second)[:6]
            if other and other != cells:
                paired = []
                for i, left in enumerate(cells):
                    right = other[i] if i < len(other) else ""
                    paired.append(left if not right or right == left else f"{left}\n{right}")
                cells = paired
        return cells
    n = _balance_lstem_count(beat)
    return [field2(beat, f"l{i}", code, second) for i in range(1, n + 1)][:6]


def balance_mean(beat: dict[str, Any]) -> float | None:
    """Fulcrum. `mean` wins; `center` is an alias."""
    for key in ("mean", "center", "fulcrum"):
        raw = beat.get(key)
        if raw is None or raw == "":
            continue
        num = _rank_number(str(raw))
        if num is not None:
            return num
    return None


def balance_numbers(beat: dict[str, Any]) -> list[float]:
    cells = balance_cells(beat, "en")
    nums = []
    for cell in cells:
        num = _rank_number(cell)
        if num is None:
            return []
        nums.append(num)
    return nums


def balance_deviations(beat: dict[str, Any]) -> list[float]:
    nums = balance_numbers(beat)
    mean = balance_mean(beat)
    if mean is None or not nums:
        return []
    return [n - mean for n in nums]


def balance_pulls(beat: dict[str, Any]) -> tuple[float, float]:
    """Absolute left pull and right pull from the mean."""
    left = right = 0.0
    for d in balance_deviations(beat):
        if d < 0:
            left += -d
        elif d > 0:
            right += d
    return left, right


def _fmt_pull(n: float) -> str:
    if float(n).is_integer():
        return str(int(n))
    return str(n)


def balance_problems(beat: dict[str, Any]) -> list[str]:
    problems = []
    n = balance_value_count(beat)
    if n < 3 or n > 6:
        problems.append(f"balance_line needs 3 to 6 values, found {n}.")
    nums = balance_numbers(beat)
    if n and not nums:
        problems.append("balance_line values must be numbers (e.g. 250;300;350;500).")
    if balance_mean(beat) is None:
        problems.append("balance_line needs mean (e.g. mean: 350).")
    lengths = [len(row) for row in (_balance_values_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if len(set(lengths)) > 1:
        problems.append("balance_line value lists differ in length across languages.")
    lab_lengths = [len(row) for row in (_balance_labels_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if lab_lengths and nums and any(ln != len(nums) for ln in lab_lengths):
        problems.append("balance_line labels length must match the value count.")
    if lab_lengths and len(set(lab_lengths)) > 1:
        problems.append("balance_line label lists differ in length across languages.")
    return problems


def _minus_sign(text: str) -> str:
    """ASCII hyphen used as a minus (-100, a - b) becomes U+2212."""
    if not text:
        return text
    text = re.sub(r"(?<![\w])-(?=\d)", "\u2212", text)
    text = re.sub(r"(?<=\s)-(?=\s)", "\u2212", text)
    return text


def render_balance_line(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Seesaw / mean balance line. Stage 1 values, stage 2 mean fulcrum, stage 3 left=right pulls + footer."""
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_balance_line_portrait
        return render_balance_line_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    tag = {"en": "BALANCE", "zh": "平衡", "zh_hk": "平衡"}.get(code, "BALANCE")
    if second:
        other = {"en": "BALANCE", "zh": "平衡", "zh_hk": "平衡"}.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    footer = _minus_sign(field2(beat, "footer", code, second) or field2(beat, "note", code, second))
    cells = balance_cells(beat, code, second)
    labels = balance_labels(beat, code, second)
    nums = balance_numbers(beat)
    mean = balance_mean(beat)
    if not nums or mean is None:
        return
    while len(labels) < len(nums):
        labels.append("")
    labels = labels[: len(nums)]
    foot = (112 if "\n" in (footer or "") else 88) if footer else 28
    pull_band = 124  # reserved on every stage so the line never moves
    top = box_y + 58
    bottom = box_y + box_h - foot - pull_band
    has_labels = any(labels)
    dual_labels = any(_split_pair(l)[1] for l in labels)
    label_band = (120 if dual_labels else 88) if has_labels else 0
    # scale: pad so extremes are not on the edge
    lo = min(min(nums), mean)
    hi = max(max(nums), mean)
    span = hi - lo if hi > lo else 1.0
    pad = span * 0.12
    lo_s, hi_s = lo - pad, hi + pad
    span_s = hi_s - lo_s if hi_s > lo_s else 1.0
    x_left, x_right = 130, W - 130

    def x_at(val: float) -> int:
        return int(x_left + (val - lo_s) / span_s * (x_right - x_left))

    xs = sorted(x_at(v) for v in nums)
    min_gap = min([b - a for a, b in zip(xs, xs[1:]) if b - a > 0] or [400])
    chip_w = int(max(110, min(156, min_gap - 14)))
    chip_h = 96 if chip_w >= 130 else 84
    lab_w = int(max(chip_w + 8, min(chip_w + 60, min_gap - 10)))
    line_y = max(top + label_band + chip_h + 26, top + (bottom - top) // 2)
    white = theme.get("white") or (247, 244, 238)
    # baseline always
    draw.line([(x_left - 20, line_y), (x_right + 20, line_y)], fill=theme["bg"], width=5)
    # stage 1+: value chips on the line
    if _show(stage, 1):
        for i, (val, num) in enumerate(zip(cells, nums)):
            cx = x_at(num)
            # optional label above
            lab = labels[i] if i < len(labels) else ""
            if lab:
                ll = _block_layout(draw, lab, lab_w, label_band - 6, 32, 32, 0.72, 2, 2)
                paint_pair(draw, (cx - lab_w // 2, line_y - chip_h - 12 - label_band, cx + lab_w // 2, line_y - chip_h - 12), ll, theme["bg"], theme["gold"])
            box = (cx - chip_w // 2, line_y - chip_h - 6, cx + chip_w // 2, line_y - 6)
            draw.rounded_rectangle(box, radius=16, fill=white)
            vl = _block_layout(draw, val, chip_w - 16, chip_h - 12, 46, 18, 0.6, 2)
            paint_pair(draw, (box[0] + 6, box[1] + 4, box[2] - 6, box[3] - 4), vl, theme["navy"], theme["muted"])
            # tick (the fulcrum replaces it at the mean from stage 2)
            if _show(stage, 2) and mean is not None and abs(num - mean) < 1e-9:
                continue
            draw.line([(cx, line_y), (cx, line_y + 14)], fill=theme["bg"], width=4)
            draw.ellipse([cx - 7, line_y + 10, cx + 7, line_y + 24], fill=theme["bg"])

    # stage 2+: mean fulcrum
    if _show(stage, 2):
        mx = x_at(mean)
        # triangle fulcrum under the line
        tip = line_y + 4
        base = tip + 32
        draw.polygon([(mx, tip), (mx - 26, base), (mx + 26, base)], fill=theme["gold"])
        mean_txt = _fmt_pull(mean)
        mean_lab = {
            "en": f"mean = {mean_txt}",
            "zh": f"平均数 = {mean_txt}",
            "zh_hk": f"平均數 = {mean_txt}",
        }.get(code, f"mean = {mean_txt}")
        if second and second != code:
            other = {
                "en": f"mean = {mean_txt}",
                "zh": f"平均数 = {mean_txt}",
                "zh_hk": f"平均數 = {mean_txt}",
            }.get(second)
            if other and other != mean_lab:
                mean_lab = f"{mean_lab}\n{other}"
        # Mean label beside the fulcrum, pinned on stages 2 and 3 (no jump).
        # Side = the one with more free room before the next value's tick /
        # deviation number; falls back under the fulcrum (stage 2) if both are tight.
        def _dev_half(num: float) -> float:
            d = num - mean
            t = "0" if d == 0 else (f"+{_fmt_pull(d)}" if d > 0 else f"\u2212{_fmt_pull(-d)}")
            return mixed_length(draw, t, 34, True) / 2 + 18
        others = [x_at(v) for v in nums if abs(v - mean) > 1e-9]
        r_lim = min([x - _dev_half(v) for v, x in zip([v for v in nums if abs(v - mean) > 1e-9], others) if x > mx] + [W - 100])
        l_lim = max([x + _dev_half(v) for v, x in zip([v for v in nums if abs(v - mean) > 1e-9], others) if x < mx] + [100])
        r_room = int(r_lim - (mx + 38))
        l_room = int((mx - 38) - l_lim)
        lab_top, lab_h = line_y + 8, 84
        room = max(r_room, l_room)
        if room >= 170:
            ml = _block_layout(draw, mean_lab, min(room, 360), lab_h, 38, 20, 0.72, 1, 1)
            bw = max([mixed_length(draw, ln, ml["size"], ml["bold"]) for ln in ml["p"]] + [mixed_length(draw, ln, ml["ssz"], False) for ln in ml["s"]] + [1])
            x0 = mx + 38 if r_room >= l_room else int(mx - 38 - bw)
            paint_pair(draw, (x0, lab_top, x0 + int(bw) + 2, lab_top + lab_h), ml, theme["gold"], theme["bg"], align="left", valign="top")
        elif not _show(stage, 3):
            ml = _block_layout(draw, mean_lab, 320, 84, 38, 18, 0.72, 1, 1)
            paint_pair(draw, (mx - 160, base + 6, mx + 160, base + 90), ml, theme["gold"], theme["bg"], valign="top")
        else:
            ml = _block_layout(draw, mean_lab, max(120, room), lab_h, 30, 14, 0.72, 1, 1)
            paint_pair(draw, (mx + 38, lab_top, mx + 38 + max(120, room), lab_top + lab_h), ml, theme["gold"], theme["bg"], align="left", valign="top")

    # stage 3: deviation chips + left/right pull panels
    if _show(stage, 3):
        devs = balance_deviations(beat)
        for i, (num, d) in enumerate(zip(nums, devs)):
            cx = x_at(num)
            if d == 0:
                dtxt = "0"
            elif d > 0:
                dtxt = f"+{_fmt_pull(d)}"
            else:
                dtxt = f"−{_fmt_pull(-d)}"
            df = fit_font(draw, dtxt, 34, max(90, min_gap - 10), True, 16, 1)
            # under the ticks, clear of the fulcrum tip
            _center(draw, (cx - 70, line_y + 42, cx + 70, line_y + 84), dtxt, df, theme["gold"])
        left_pull, right_pull = balance_pulls(beat)
        left = field2(beat, "left", code, second)
        right = field2(beat, "right", code, second)
        if not left:
            lp = _fmt_pull(left_pull)
            left = {
                "en": f"{lp} below",
                "zh": f"偏低 {lp}",
                "zh_hk": f"偏低 {lp}",
            }.get(code, f"{lp} below")
            if second and second != code:
                other = {
                    "en": f"{lp} below",
                    "zh": f"偏低 {lp}",
                    "zh_hk": f"偏低 {lp}",
                }.get(second)
                if other and other != left:
                    left = f"{left}\n{other}"
        if not right:
            rp = _fmt_pull(right_pull)
            right = {
                "en": f"{rp} above",
                "zh": f"偏高 {rp}",
                "zh_hk": f"偏高 {rp}",
            }.get(code, f"{rp} above")
            if second and second != code:
                other = {
                    "en": f"{rp} above",
                    "zh": f"偏高 {rp}",
                    "zh_hk": f"偏高 {rp}",
                }.get(second)
                if other and other != right:
                    right = f"{right}\n{other}"
        panel_h = 100
        py = box_y + box_h - foot - panel_h - 10
        gap = 36
        mid = W // 2
        left_box = (100, py, mid - gap // 2, py + panel_h)
        right_box = (mid + gap // 2, py, W - 100, py + panel_h)
        draw.rounded_rectangle(left_box, radius=16, fill=theme["gold"])
        draw.rounded_rectangle(right_box, radius=16, fill=theme["gold"])
        lw = left_box[2] - left_box[0] - 32
        pl, _h = _shared_layouts(draw, [left, right], lw, panel_h - 14, 40, 16, 0.66, 1, 1)
        paint_pair(draw, (left_box[0] + 16, left_box[1], left_box[2] - 16, left_box[3]), pl[0], theme["navy"], theme["navy"])
        paint_pair(draw, (right_box[0] + 16, right_box[1], right_box[2] - 16, right_box[3]), pl[1], theme["navy"], theme["navy"])
        # equals hint between panels
        eq = "="
        ef = fit_font(draw, eq, 36, 40, True, 24, 1)
        _center(draw, (mid - 20, py, mid + 20, py + panel_h), eq, ef, theme["bg"])

    if footer and _show(stage, 3):
        fl = _block_layout(draw, footer, W - 240, foot - 24, 36, 20, 0.72, 1, 1, role="caption")
        paint_pair(draw, (100, box_y + box_h - foot + 8, W - 100, box_y + box_h - 16), fl, theme["gold"], theme["bg"])


# ---------------------------------------------------------------- box_line
_BOX_TAG = {"en": "MIDDLE HALF", "zh": "中间一半", "zh_hk": "中間一半"}
_BOX_FENCE_TAG = {"en": "FENCES", "zh": "围栏", "zh_hk": "圍欄"}


def box_numbers(beat: dict[str, Any]) -> list[float]:
    """Numeric values, in the order written (box_line sorts them on the axis)."""
    raw = beat.get("values")
    if raw in (None, ""):
        raw = beat.get("values_en")
    nums = []
    for cell in _split_balance_list(raw):
        num = _rank_number(cell)
        if num is None:
            return []
        nums.append(num)
    return nums


def box_cells(beat: dict[str, Any]) -> list[str]:
    raw = beat.get("values")
    if raw in (None, ""):
        raw = beat.get("values_en")
    return _split_balance_list(raw)


def _box_scalar(beat: dict[str, Any], key: str) -> float | None:
    raw = beat.get(key)
    if raw is None or raw == "":
        return None
    return _rank_number(str(raw))


def _nearest_rank(sorted_nums: list[float], p: float) -> float:
    n = len(sorted_nums)
    place = max(1, min(n, math.ceil(p * n - 1e-9)))
    return sorted_nums[place - 1]


def box_quartiles(beat: dict[str, Any]) -> tuple[float | None, float | None]:
    """(q1, q3). Given `q1` / `q3` win; otherwise nearest rank: place = p × n, rounded up."""
    nums = sorted(box_numbers(beat))
    if not nums:
        return None, None
    q1 = _box_scalar(beat, "q1")
    q3 = _box_scalar(beat, "q3")
    if q1 is None:
        q1 = _nearest_rank(nums, 0.25)
    if q3 is None:
        q3 = _nearest_rank(nums, 0.75)
    return q1, q3


def box_fences(beat: dict[str, Any]) -> tuple[float, float] | Literal["bad"] | None:
    """(lower, upper) fences, None when off, or "bad" when unreadable.

    `fences: on` (or true / 1.5) gives Q1 − 1.5 × IQR and Q3 + 1.5 × IQR;
    `fences: 190;510` gives them directly.
    """
    raw = beat.get("fences")
    if raw is None or raw is False or str(raw).strip().lower() in ("", "off", "no", "none", "false"):
        return None
    q1, q3 = box_quartiles(beat)
    if q1 is None or q3 is None:
        return "bad"
    if raw is True or str(raw).strip().lower() in ("on", "yes", "true", "1.5", "tukey"):
        iqr = q3 - q1
        return (q1 - 1.5 * iqr, q3 + 1.5 * iqr)
    parts = _split_balance_list(raw)
    nums = [_rank_number(p) for p in parts]
    if len(nums) != 2 or nums[0] is None or nums[1] is None:
        return "bad"
    lo_f, hi_f = nums[0], nums[1]
    return (min(lo_f, hi_f), max(lo_f, hi_f))


def box_line_problems(beat: dict[str, Any]) -> list[str]:
    problems = []
    cells = box_cells(beat)
    n = len(cells)
    if n < 3 or n > 8:
        problems.append(f"box_line needs 3 to 8 values, found {n}.")
    nums = box_numbers(beat)
    if n and not nums:
        problems.append("box_line values must be numbers (e.g. 280;310;360;390;420).")
    for key in ("q1", "q3", "median"):
        if beat.get(key) not in (None, "") and _box_scalar(beat, key) is None:
            problems.append(f"box_line {key} must be a number.")
    q1, q3 = box_quartiles(beat)
    if nums and q1 is not None and q3 is not None:
        if q1 > q3:
            problems.append("box_line q1 must not be above q3.")
        if q1 < min(nums) or q3 > max(nums):
            problems.append("box_line q1 and q3 must sit inside the values.")
    raw_break = beat.get("break")
    if raw_break not in (None, False, "") and str(raw_break).strip().lower() not in ("last", "top", "high"):
        problems.append("box_line break must be last (one far value at the top).")
    if raw_break not in (None, False, "") and len(nums) >= 2:
        s = sorted(nums)
        if s[-2] < (q3 if q3 is not None else s[-2]):
            problems.append("box_line break: last needs the far value above Q3.")
    fences = box_fences(beat)
    if fences == "bad":
        problems.append("box_line fences must be on, or two numbers (e.g. 190;510).")
    elif fences and q1 is not None and q3 is not None:
        if fences[0] > q1 or fences[1] < q3:
            problems.append("box_line fences must sit outside the box (lower <= Q1, upper >= Q3).")
        if raw_break not in (None, False, "") and len(nums) >= 2 and sorted(nums)[-1] <= fences[1]:
            problems.append("box_line fences with break: last need the far value above the upper fence.")
    return problems


def _box_fmt(v: float) -> str:
    if float(v).is_integer():
        return f"{int(v):,}"
    return f"{v:g}"


def render_box_line(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """One horizontal box on a number line.

    Stage 1 the values as dots on the line, stage 2 Q1 and Q3 marked gold,
    stage 3 the box from Q1 to Q3, whiskers to the lowest and highest value,
    a bracket under the box with `span_*` (default "Q3 − Q1 = …"), and the footer.
    Optional `break: last` puts an axis break before one far value; optional
    `median` draws a line inside the box. The layout is pinned from stage 1.
    """
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_box_line_portrait
        return render_box_line_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    fences = box_fences(beat)
    if fences == "bad":
        fences = None
    table = _BOX_FENCE_TAG if fences else _BOX_TAG
    tag = field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        tag = table.get(code, table["en"])
        if second:
            other = table.get(second)
            if other and other != tag:
                tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    cells = box_cells(beat)
    nums = box_numbers(beat)
    if not nums or len(cells) != len(nums):
        return
    q1, q3 = box_quartiles(beat)
    if q1 is None or q3 is None:
        return
    med = _box_scalar(beat, "median")
    footer = _minus_sign(field2(beat, "footer", code, second) or field2(beat, "note", code, second))
    span_text = _minus_sign(field2(beat, "span", code, second) or "")
    if not span_text:
        if fences:
            span_text = f"1.5 \u00d7 {_box_fmt(q3 - q1)} = {_box_fmt(1.5 * (q3 - q1))}"
        else:
            span_text = f"Q3 \u2212 Q1 = {_box_fmt(q3 - q1)}"
    order = sorted(range(len(nums)), key=lambda i: (nums[i], i))
    s_nums = [nums[i] for i in order]
    s_cells = [cells[i] for i in order]
    use_break = str(beat.get("break") or "").strip().lower() in ("last", "top", "high") and len(s_nums) >= 3
    white = theme.get("white") or "#FFFFFF"
    # ---- horizontal scale
    x_left, x_right = 190, W - 190
    main = s_nums[:-1] if use_break else s_nums
    lo, hi = min(main), max(main)
    if fences:
        lo = min(lo, fences[0])
        hi = max(hi, fences[1])
    span = (hi - lo) or max(1.0, abs(hi) * 0.2)
    pad = span * 0.06
    lo_s, hi_s = lo - pad, hi + pad
    main_right = x_right - 260 if use_break else x_right
    far_x = x_right - 40

    def x_at(v: float) -> float:
        if use_break and v > hi:
            return far_x
        return x_left + (v - lo_s) / (hi_s - lo_s) * (main_right - x_left)

    xs = [x_at(v) for v in s_nums]
    brk_x0, brk_x1 = main_right + 50, far_x - 70
    # ---- vertical plan (pinned on every stage)
    foot = (112 if "\n" in (footer or "") else 84) if footer else 20
    span_lines = 2 if "\n" in span_text else 1
    q_band = 64
    box_half = 70
    num_band = 60
    # fences widen the scale: numbers that crowd go on two staggered rows
    stagger = False
    floor_w = 0
    for cell in s_cells:
        floor_w = max(floor_w, int(mixed_length(draw, cell, readable_floor("body"), True) + 16))
    if fences:
        _g = [b - a for a, b in zip(xs, xs[1:]) if b - a > 0]
        if _g and min(_g) < max(90, floor_w):
            stagger = True
            num_band = 100
    bracket = 30
    span_band = 52 * span_lines + 8
    block = q_band + 2 * box_half + 14 + num_band + bracket + span_band
    top_limit = box_y + 64
    bottom_limit = box_y + box_h - foot
    spare = max(0, (bottom_limit - top_limit) - block)
    top = top_limit + spare // 2
    line_y = top + q_band + box_half
    # axis (always)
    axis_fill = _blend(theme["navy"], white, 0.45)
    if use_break:
        draw.line([(x_left - 40, line_y), (brk_x0, line_y)], fill=axis_fill, width=3)
        draw.line([(brk_x1, line_y), (x_right + 30, line_y)], fill=axis_fill, width=3)
    else:
        draw.line([(x_left - 40, line_y), (x_right + 40, line_y)], fill=axis_fill, width=3)
    gold = theme["gold"]
    lit2 = _show(stage, 2)
    lit3 = _show(stage, 3)
    # fences plan: s1 box + whiskers, s2 fences + bracket Q3 -> upper fence, s3 values outside gold
    box_on = _show(stage, 1) if fences else lit3
    q_on = _show(stage, 1) if fences else lit2
    xq1, xq3 = x_at(q1), x_at(q3)
    outside = set()
    if fences:
        outside = {i for i, v in enumerate(s_nums) if v < fences[0] - 1e-9 or v > fences[1] + 1e-9}
        xf0, xf1 = x_at(fences[0]), x_at(fences[1])
        if lit2:
            fence_fill = _blend(gold, theme["navy"], 0.15)
            for fx in (xf0, xf1):
                yy = top + q_band - 8
                while yy < line_y + box_half:
                    draw.line([(fx, yy), (fx, min(yy + 16, line_y + box_half))], fill=fence_fill, width=5)
                    yy += 28
    if box_on:
        # whiskers: lowest -> Q1 and Q3 -> highest (inside the fences when drawn), with end caps
        inside = [x for i, x in enumerate(xs) if i not in outside] or xs
        wx0, wx1 = inside[0], inside[-1]
        draw.line([(wx0, line_y), (xq1, line_y)], fill=white, width=6)
        draw.line([(xq3, line_y), (wx1, line_y)], fill=white, width=6)
        for wx in (wx0, wx1):
            draw.line([(wx, line_y - 34), (wx, line_y + 34)], fill=white, width=6)
        # box
        draw.rounded_rectangle(
            [xq1, line_y - box_half, xq3, line_y + box_half],
            radius=14,
            fill=_blend(theme["navy"], white, 0.16),
            outline=gold,
            width=6,
        )
        if med is not None and q1 <= med <= q3:
            mx = x_at(med)
            draw.line([(mx, line_y - box_half + 6), (mx, line_y + box_half - 6)], fill=white, width=5)
    if use_break:
        # break marks over the axis / whisker
        cut_fill = theme["navy"]
        draw.rectangle([brk_x0 + 8, line_y - 10, brk_x1 - 8, line_y + 10], fill=cut_fill)
        for cxb in (brk_x0 + 14, brk_x1 - 14):
            draw.line([(cxb - 10, line_y + 18), (cxb + 10, line_y - 18)], fill=gold, width=5)
        for k in range(3):
            dx = (brk_x0 + brk_x1) / 2 + (k - 1) * 14
            draw.ellipse([dx - 3, line_y - 3, dx + 3, line_y + 3], fill=gold)
    # value dots and numbers (always)
    gaps = [b - a for a, b in zip(xs, xs[1:]) if b - a > 0]
    if stagger:
        gaps = [b - a for a, b in zip(xs, xs[2:]) if b - a > 0]
    min_gap = min(gaps or [400])
    num_w = int(max(70, min(240, max(min_gap - 10, floor_w))))
    longest = max(s_cells, key=len)
    nf = fit_font(draw, longest, 44, num_w, True, 20, 1)
    q_places = set()
    if q_on:
        for target in (q1, q3):
            for i, v in enumerate(s_nums):
                if abs(v - target) < 1e-9 and i not in q_places:
                    q_places.add(i)
                    break
    ny0 = line_y + box_half + 14
    for i, (x, cell) in enumerate(zip(xs, s_cells)):
        is_q = i in q_places
        is_out = lit3 and i in outside
        r = 15 if (is_q or is_out) else 12
        if is_out:
            draw.ellipse([x - 30, line_y - 30, x + 30, line_y + 30], outline=gold, width=5)
        draw.ellipse([x - r, line_y - r, x + r, line_y + r], fill=gold if (is_q or is_out) else white)
        if stagger:
            nyy = ny0 + (40 if i % 2 else 0)
            _center(draw, (x - num_w / 2, nyy, x + num_w / 2, nyy + 60), cell, nf, gold if (is_q or is_out) else white)
        else:
            _center(draw, (x - num_w / 2, ny0, x + num_w / 2, ny0 + num_band), cell, nf, gold if (is_q or is_out) else white)
    # fence numbers above the dashed lines (language-neutral)
    if fences and lit2:
        ff = fit_font(draw, _box_fmt(fences[1]), 40, 220, True, 22, 1)
        for fv, fx in ((fences[0], xf0), (fences[1], xf1)):
            _center(draw, (fx - 110, top, fx + 110, top + q_band - 10), _box_fmt(fv), ff, _blend(gold, theme["navy"], 0.15))
    # Q1 / Q3 labels above the box (language-neutral)
    if q_on:
        qf = fit_font(draw, f"Q3 = {_box_fmt(q3)}", 40, 300, True, 22, 1)
        for name, val, qx in (("Q1", q1, xq1), ("Q3", q3, xq3)):
            if not any(abs(val - v) < 1e-9 for v in s_nums):
                draw.ellipse([qx - 9, line_y - 9, qx + 9, line_y + 9], fill=gold)
            lab = f"{name} = {_box_fmt(val)}"
            _center(draw, (qx - 150, top, qx + 150, top + q_band - 10), lab, qf, gold)
            draw.line([(qx, top + q_band - 8), (qx, line_y - box_half - 2)], fill=gold, width=3)
    # bracket under the box (fences: from Q3 out to the upper fence, on stage 2) + span text
    if (lit2 if fences else lit3):
        by = ny0 + num_band + 4
        tick = 18
        bx0, bx1 = (xq3, xf1) if fences else (xq1, xq3)
        draw.line([(bx0, by), (bx0, by + tick)], fill=white, width=4)
        draw.line([(bx1, by), (bx1, by + tick)], fill=white, width=4)
        draw.line([(bx0, by + tick), (bx1, by + tick)], fill=white, width=4)
        mid = (bx0 + bx1) / 2
        draw.line([(mid, by + tick), (mid, by + tick + 8)], fill=white, width=4)
        tw = max(520, int(bx1 - bx0) + 120)
        tx0 = max(100, min(W - 100 - tw, mid - tw / 2))
        sl = _block_layout(draw, span_text, tw, span_band, 46, 22, 0.66, 1, 1)
        paint_pair(draw, (tx0, by + tick + 10, tx0 + tw, by + tick + 10 + span_band), sl, gold, theme["bg"])
    if footer and lit3:
        fl = _block_layout(draw, footer, W - 240, foot - 24, 36, 20, 0.72, 1, 1, role="caption")
        paint_pair(draw, (100, box_y + box_h - foot + 8, W - 100, box_y + box_h - 16), fl, gold, theme["bg"])


# ---------------------------------------------------------------- dev_bars
_DEV_TAG = {
    1: {"en": "DISTANCE FROM THE MEAN", "zh": "离平均数的距离", "zh_hk": "離平均數嘅距離"},
    2: {"en": "TIMES ITSELF", "zh": "自己乘自己", "zh_hk": "自己乘自己"},
    3: {"en": "CUBED", "zh": "立方", "zh_hk": "立方"},
    4: {"en": "FOURTH POWER", "zh": "四次方", "zh_hk": "四次方"},
}
_DEV_MEAN = {"en": "mean", "zh": "平均数", "zh_hk": "平均數"}


def _dev_list(beat: dict[str, Any], key: str) -> list[float]:
    raw = beat.get(key)
    if raw in (None, ""):
        raw = beat.get(f"{key}_en")
    nums = []
    for cell in _split_balance_list(raw):
        num = _rank_number(cell)
        if num is None:
            return []
        nums.append(num)
    return nums


def _dev_count(beat: dict[str, Any], key: str) -> int:
    raw = beat.get(key)
    if raw in (None, ""):
        raw = beat.get(f"{key}_en")
    return len(_split_balance_list(raw))


def dev_power(beat: dict[str, Any]) -> int:
    raw = beat.get("power")
    if raw in (None, ""):
        return 1
    try:
        return int(str(raw).strip())
    except ValueError:
        return 0


def dev_deviations(beat: dict[str, Any], key: str = 'values') -> list[float]:
    nums = _dev_list(beat, key)
    mean = balance_mean(beat)
    if mean is None:
        return []
    return [v - mean for v in nums]


def dev_standardize(beat: dict[str, Any]) -> bool:
    return str(beat.get("standardize", "")).strip().lower() in ("1", "true", "yes", "on")


def _dev_sigma(devs: list[float]) -> float:
    """Population SD of one row of deviations (divide by n, as in M01)."""
    if not devs:
        return 0.0
    return (sum(d * d for d in devs) / len(devs)) ** 0.5


def _dev_mark_token(beat: dict[str, Any]) -> str:
    return str(beat.get("mark") if beat.get("mark") is not None else "far").strip().lower()


def dev_marked(beat: dict[str, Any]) -> list[int]:
    """0-based bars lit gold on stage 3. far (default) = the largest distance(s)."""
    devs = dev_deviations(beat)
    n = len(devs)
    tok = _dev_mark_token(beat)
    if not n or tok in ("none", "", "false", "0"):
        return []
    if tok == "all":
        return list(range(n))
    if tok in ("far", "largest", "max"):
        top = max(abs(d) for d in devs)
        if top <= 0:
            return []
        return [i for i, d in enumerate(devs) if abs(abs(d) - top) < 1e-9]
    return [i - 1 for i in _rank_indices(tok, n)]


def dev_bars_problems(beat: dict[str, Any]) -> list[str]:
    problems = []
    n = _dev_count(beat, "values")
    if n < 3 or n > 6:
        problems.append(f"dev_bars needs 3 to 6 values, found {n}.")
    nums = _dev_list(beat, "values")
    if n and not nums:
        problems.append("dev_bars values must be numbers (e.g. 300;330;365;400;430).")
    if balance_mean(beat) is None:
        problems.append("dev_bars needs mean (e.g. mean: 365).")
    if beat.get("values_b") not in (None, ""):
        b = _dev_list(beat, "values_b")
        if not b or len(b) != len(nums):
            problems.append("dev_bars values_b must be numbers, as many as values.")
    if dev_power(beat) not in (1, 2, 3, 4):
        problems.append("dev_bars power must be 1, 2, 3, or 4.")
    if dev_standardize(beat):
        if dev_power(beat) < 2:
            problems.append("dev_bars standardize needs power 2, 3, or 4.")
        if nums and _dev_sigma(dev_deviations(beat)) <= 0:
            problems.append("dev_bars standardize needs values that are not all equal to the mean.")
    tok = _dev_mark_token(beat)
    if tok not in ("none", "", "false", "0", "all", "far", "largest", "max"):
        if not _rank_index_token(tok) or len(_rank_indices(tok, max(n, 1))) == 0:
            problems.append("dev_bars mark must be far, none, all, or 1-based places such as 1;5.")
    lab_lengths = [len(row) for row in (_balance_labels_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if lab_lengths and nums and any(ln != len(nums) for ln in lab_lengths):
        problems.append("dev_bars labels length must match the value count.")
    return problems


def _dev_fmt(v: float, signed: bool = False) -> str:
    if abs(v) < 1e-9:
        return "0"
    body = _box_fmt(abs(v))
    if v < 0:
        return f"\u2212{body}"
    return f"+{body}" if signed else body


def _dev_pair_text(table: dict, code: str, second: Any, fmt: str) -> str:
    one = fmt.format(table.get(code, table["en"]))
    if second and second != code:
        other = fmt.format(table.get(second, table["en"]))
        if other != one:
            return f"{one}\n{other}"
    return one


def render_dev_bars(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Signed distance bars around a mean line.

    power 1 (default): stage 1 the days as dots above or below the mean line,
    stage 2 signed bars with their distance (−65 … +65), stage 3 the far bars
    gold + footer.
    power 2/3/4: stage 1 the products row under each day (−65 × −65) with the
    powered bars drawn muted and unlabelled, stage 2 the bars in full with their
    values (squares tower, odd powers keep the sign), stage 3 the far bars gold
    + footer. Even powers reserve no room below the mean line, so the bars fill
    the card. `signed_first: true` restores the older plan (stage 1 = the signed
    distance bars, which then keeps room below the line). Optional `values_b` draws a second shop
    beside each bar on the same scale. The mean line is pinned on every stage.
    `standardize: true` (power 2-4) divides each powered distance by sigma to
    the same power (sigma from that shop's own days, divide by n), so the bars
    read as small plain numbers (60^4 / 1,440^2 = 6.25); the mean of those is
    the variance ratio (power 2, = 1), skewness (3) or kurtosis (4).
    """
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_dev_bars_portrait
        return render_dev_bars_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    p = dev_power(beat)
    if p not in (1, 2, 3, 4):
        p = 1
    tag = field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        table = _DEV_TAG[p]
        tag = table.get(code, table["en"])
        if second:
            other = table.get(second)
            if other and other != tag:
                tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    mean = balance_mean(beat)
    da = dev_deviations(beat, "values")
    if not da or mean is None:
        return
    db = dev_deviations(beat, "values_b") if beat.get("values_b") not in (None, "") else []
    if db and len(db) != len(da):
        db = []
    n = len(da)
    raw_a = _dev_list(beat, "values")
    labels = balance_labels(beat, code, second)
    while len(labels) < n:
        labels.append("")
    labels = labels[:n]
    footer = _minus_sign(field2(beat, "footer", code, second) or field2(beat, "note", code, second))
    white = theme.get("white") or (247, 244, 238)
    gold = theme["gold"]
    b_fill = _blend(theme["navy"], white, 0.5)
    muted = _blend(theme["navy"], white, 0.62)
    # ---- legend for two shops (tag row, right side)
    if db:
        def _leg(stem: str, default: str) -> str:
            txt = field2(beat, stem, code, second) or default
            a, b = _split_pair(txt)
            return f"{a}  {b}" if b else a
        items = [(_leg("name_a", "A"), white), (_leg("name_b", "B"), b_fill)]
        lf = font_for("A店 Shop A", 32, bold=True)
        x = W - 104
        for txt, col in reversed(items):
            tw = mixed_length(draw, txt, 32, bold=True)
            x -= tw
            draw_mixed(draw, (x, box_y + 12), txt, 32, theme["bg"], bold=True)
            x -= 40
            draw.rounded_rectangle([x, box_y + 16, x + 28, box_y + 44], radius=6, fill=col)
            x -= 44
    # ---- vertical plan (pinned)
    dual_labels = any(_split_pair(l)[1] for l in labels)
    has_labels = any(labels)
    label_band = (116 if dual_labels else 88) if has_labels else 0
    sub_band = 0 if db else 44
    foot = (104 if "\n" in (footer or "") else 80) if footer else 20
    lab = 84 if db else 48  # two-shop powered numbers can stack at the body floor
    signed_first = p > 1 and str(beat.get("signed_first", "")).strip().lower() in ("1", "true", "yes", "on")
    top = box_y + 58
    bottom = box_y + box_h - foot - label_band - sub_band - 10
    H_ = max(120, bottom - top - 2 * lab)
    all_d = da + db
    fin_a = [d ** p for d in da]
    fin_b = [d ** p for d in db]
    std = p > 1 and dev_standardize(beat)
    if std:
        sa, sb = _dev_sigma(da), _dev_sigma(db)
        fin_a = [round(f / sa ** p, 2) for f in fin_a] if sa > 0 else fin_a
        fin_b = [round(f / sb ** p, 2) for f in fin_b] if sb > 0 else fin_b
    all_f = fin_a + fin_b
    pos_d, neg_d = max([0.0] + [d for d in all_d]), max([0.0] + [-d for d in all_d])
    pos_f, neg_f = max([0.0] + all_f), max([0.0] + [-f for f in all_f])
    if p == 1:
        down = neg_d / (pos_d + neg_d) if pos_d + neg_d > 0 else 0.5
    else:
        down = neg_f / (pos_f + neg_f) if pos_f + neg_f > 0 else 0.0
        if neg_d > 0 and signed_first:
            # room for the signed bars of stage 1; even powers then grow upward only
            down = max(down, 0.22)
    if down <= 0:
        # nothing is ever drawn below the line: give that label room to the bars
        H_ += lab - 14
    zero_y = int(top + lab + H_ * (1 - down))
    up_room = zero_y - (top + lab)
    down_room = top + lab + H_ - zero_y

    def _scale(pos: float, neg: float) -> float:
        cands = []
        if pos > 0:
            cands.append(up_room / pos)
        if neg > 0:
            cands.append(down_room / neg)
        return min(cands) if cands else 1.0

    s_d = _scale(pos_d, neg_d)
    s_f = _scale(pos_f, neg_f)
    # ---- horizontal plan
    gut = 268  # mean label gutter on the left; bilingual "mean = n" stays one line at 32
    x_left, x_right = 100 + gut, W - 110
    slot = (x_right - x_left) / n
    offs: tuple[float, ...]
    if db:
        bw = int(max(44, min(120, slot * 0.34)))
        offs = (-bw / 2 - 6, bw / 2 + 6)
    else:
        bw = int(max(56, min(168, slot * 0.5)))
        offs = (0.0,)
    centers = [x_left + slot * (i + 0.5) for i in range(n)]
    # mean line (always) + label in the gutter
    draw.line([(x_left - 24, zero_y), (x_right + 10, zero_y)], fill=gold, width=4)
    mtxt = _dev_pair_text(_DEV_MEAN, code, second, "{} = " + _box_fmt(mean))
    mean_h = 128 if "\n" in mtxt else 96
    ml = _block_layout(draw, mtxt, gut - 16, mean_h, 32, 32, 0.8, 2, 2)
    paint_pair(draw, (96, zero_y - mean_h // 2, 96 + gut - 24, zero_y + mean_h // 2), ml, gold, gold, align="left")
    # stage plan
    power_stage = p > 1 and (_show(stage, 2) or not signed_first)
    ghost = p > 1 and not signed_first and not _show(stage, 2)  # muted, unlabelled
    dots_only = p == 1 and not _show(stage, 2)
    lit = set(dev_marked(beat)) if _show(stage, 3) else set()
    longest = max([_dev_fmt(v, True) for v in all_d] + ([_dev_fmt(v) for v in all_f] if p > 1 else []), key=len)
    # two shops: each number owns its half of the day slot, so it never runs into the twin bar
    half_w = int(slot / 2 - 8)
    label_w = int(slot - 12) if db else int(max(bw + 24, min(slot - 12, bw * 2)))
    stack_shop_nums = bool(db) and mixed_length(draw, longest, readable_floor("body"), True) > half_w
    nf = fit_font(draw, longest, 40 if not db else 34, label_w if stack_shop_nums else (half_w if db else label_w), True, 18, 1)
    pending = []  # numbers are painted after every bar, so no bar covers a number
    for i in range(n):
        series = [(da[i], fin_a[i] if p > 1 else da[i], False)]
        if db:
            series.append((db[i], fin_b[i] if p > 1 else db[i], True))
        for (d, f, is_b), off in zip(series, offs):
            cx = centers[i] + off
            fill = b_fill if is_b else (gold if i in lit else white)
            if ghost:
                fill = _blend(theme["navy"], white, 0.32) if not is_b else _blend(theme["navy"], white, 0.2)
            txt_fill = b_fill if is_b else (gold if i in lit else theme["bg"])
            if dots_only:
                yy = zero_y - d * s_d
                r = 14 if not is_b else 11
                draw.line([(cx, zero_y), (cx, yy)], fill=muted, width=2)
                draw.ellipse([cx - r, yy - r, cx + r, yy + r], fill=fill)
                continue
            val, sc = (f, s_f) if power_stage else (d, s_d)
            h = val * sc
            if abs(h) < 6 and abs(val) > 0:
                h = 6 if h > 0 else -6
            y0, y1 = (zero_y - h, zero_y) if h >= 0 else (zero_y, zero_y - h)
            if abs(val) > 0:
                draw.rounded_rectangle([cx - bw / 2, y0, cx + bw / 2, y1], radius=min(12, max(2, int(abs(h) // 2))), fill=fill)
            else:
                draw.ellipse([cx - 9, zero_y - 9, cx + 9, zero_y + 9], fill=fill)
            if ghost:
                continue
            txt = _dev_fmt(val, signed=not power_stage or p % 2 == 1)
            lw = int(max(bw + 24, min(slot - 12, bw * 2)))
            if stack_shop_nums:
                hx0, hx1 = centers[i] - slot / 2 + 6, centers[i] + slot / 2 - 6
            elif db:
                hx0 = centers[i] + 4 if is_b else centers[i] - slot / 2 + 4
                hx1 = centers[i] + slot / 2 - 4 if is_b else centers[i] - 4
            else:
                hx0, hx1 = cx - lw / 2, cx + lw / 2
            if h >= 0:
                lift = 14 if abs(val) == 0 else 4  # clear the zero dot
                if stack_shop_nums:
                    row_h = lab / 2
                    top_n = y0 - lab - lift + 4 + (row_h if is_b else 0)
                    pending.append(((hx0, top_n, hx1, top_n + row_h - 2), txt, txt_fill))
                else:
                    pending.append(((hx0, y0 - lab - lift + 4, hx1, y0 - lift), txt, txt_fill))
            else:
                if stack_shop_nums:
                    row_h = lab / 2
                    top_n = y1 + 4 + (row_h if is_b else 0)
                    pending.append(((hx0, top_n, hx1, top_n + row_h - 2), txt, txt_fill))
                else:
                    pending.append(((hx0, y1 + 4, hx1, y1 + lab), txt, txt_fill))
    for box_, txt, col in pending:
        _center(draw, box_, txt, nf, col)
    # day labels + sub row
    ly = bottom + 10
    for i, cx in enumerate(centers):
        if labels[i]:
            ll = _block_layout(draw, labels[i], int(slot - 12), label_band - 6, 34, 32, 0.72, 2, 2)
            paint_pair(draw, (cx - slot / 2 + 6, ly, cx + slot / 2 - 6, ly + label_band), ll, theme["bg"], gold, valign="top")
        if sub_band:
            if p == 1:
                sub = _box_fmt(raw_a[i])
            elif power_stage:
                d_txt = _dev_fmt(da[i], True)
                sub = f"{d_txt} × {d_txt}" if p == 2 else f"({d_txt})" + {3: "³", 4: "⁴"}[p]
                if std:
                    sub = f"({d_txt})" + {2: "²", 3: "³", 4: "⁴"}[p] + " / σ" + {2: "²", 3: "³", 4: "⁴"}[p]
            else:
                sub = ""
            if sub:
                sf = fit_font(draw, sub, 30, int(slot - 16), True, 16, 1)
                _center(draw, (cx - slot / 2 + 8, ly + label_band, cx + slot / 2 - 8, ly + label_band + sub_band), sub, sf, muted)
    if footer and _show(stage, 3):
        fl = _block_layout(draw, footer, W - 240, foot - 24, 36, 20, 0.72, 1, 1, role="caption")
        paint_pair(draw, (100, box_y + box_h - foot + 8, W - 100, box_y + box_h - 16), fl, gold, theme["bg"])


# ---------------------------------------------------------------- ratio_bars
_RATIO_TAG = {
    1: {"en": "SWING IN CUPS", "zh": "晃动（杯）", "zh_hk": "搖動（杯）"},
    2: {"en": "AGAINST ITS OWN AVERAGE", "zh": "跟自己的平均数比", "zh_hk": "同自己嘅平均數比"},
    3: {"en": "SWING AS A SHARE", "zh": "晃动占多少", "zh_hk": "搖動佔幾多"},
}
_RATIO_AVG = {"en": "average", "zh": "平均", "zh_hk": "平均"}


def ratio_means(beat: dict[str, Any]) -> list[float]:
    return _dev_list(beat, "means")


def ratio_sds(beat: dict[str, Any]) -> list[float]:
    return _dev_list(beat, "sds")


def ratio_cvs(beat: dict[str, Any]) -> list[float]:
    """Coefficient of variation in percent, one per bar (SD / mean × 100)."""
    m, s = ratio_means(beat), ratio_sds(beat)
    if not m or len(m) != len(s) or any(v <= 0 for v in m):
        return []
    return [100.0 * sd / mu for sd, mu in zip(s, m)]


def _ratio_pct(v: float) -> str:
    r = round(v, 1)
    return f"{int(r)}%" if float(r).is_integer() else f"{r:g}%"


def ratio_marked(beat: dict[str, Any]) -> list[int]:
    """0-based bars lit gold on stage 3. highest (default) = the largest CV."""
    cvs = ratio_cvs(beat)
    n = len(cvs)
    tok = str(beat.get("mark") if beat.get("mark") is not None else "highest").strip().lower()
    if not n or tok in ("none", "", "false", "0"):
        return []
    if tok == "all":
        return list(range(n))
    if tok in ("highest", "max", "largest"):
        top = max(cvs)
        return [i for i, c in enumerate(cvs) if abs(c - top) < 1e-9]
    if tok in ("lowest", "min", "smallest"):
        low = min(cvs)
        return [i for i, c in enumerate(cvs) if abs(c - low) < 1e-9]
    return [i - 1 for i in _rank_indices(tok, n)]


def ratio_bars_problems(beat: dict[str, Any]) -> list[str]:
    problems = []
    n = _dev_count(beat, "means")
    if n < 2 or n > 4:
        problems.append(f"ratio_bars needs 2 to 4 means, found {n}.")
    m = _dev_list(beat, "means")
    s = _dev_list(beat, "sds")
    if n and not m:
        problems.append("ratio_bars means must be numbers (e.g. 300;3000).")
    elif m and any(v <= 0 for v in m):
        problems.append("ratio_bars means must be above zero (the CV divides by them).")
    if not s or len(s) != len(m):
        problems.append("ratio_bars sds must be numbers, as many as means (e.g. 30;150).")
    elif any(v < 0 for v in s):
        problems.append("ratio_bars sds must not be negative.")
    elif m and any(sd > mu for sd, mu in zip(s, m)):
        problems.append("ratio_bars expects each sd to be at most its mean (the slice sits inside the bar).")
    tok = str(beat.get("mark") if beat.get("mark") is not None else "highest").strip().lower()
    if tok not in ("none", "", "false", "0", "all", "highest", "max", "largest", "lowest", "min", "smallest"):
        if not _rank_index_token(tok) or len(_rank_indices(tok, max(n, 1))) == 0:
            problems.append("ratio_bars mark must be highest, lowest, none, all, or 1-based places such as 2.")
    lab_lengths = [len(row) for row in (_balance_labels_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if lab_lengths and m and any(ln != len(m) for ln in lab_lengths):
        problems.append("ratio_bars labels length must match the number of means.")
    return problems


def render_ratio_bars(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Coefficient of variation as a slice of each shop's own average.

    Stage 1: the standard deviations as bars on one shared scale (30 vs 150 —
    the big shop looks jumpier). Stage 2: every bar becomes its own average at
    full height, with the standard deviation as the white slice on top (30 of
    300, 150 of 3,000). Stage 3: the share is written large in each bar (10%,
    5%), the `mark` bar(s) turn gold, and the footer shows. Bar slots, the
    baseline and the full height are pinned on every stage.
    """
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_ratio_bars_portrait
        return render_ratio_bars_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    st = 3 if stage in (None, 0) else max(1, min(3, int(stage)))
    tag = field2(beat, f"tag{st}", code, second) or field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        table = _RATIO_TAG[st]
        tag = table.get(code, table["en"])
        if second:
            other = table.get(second)
            if other and other != tag:
                tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    means, sds = ratio_means(beat), ratio_sds(beat)
    if not means or len(sds) != len(means):
        return
    n = len(means)
    cvs = ratio_cvs(beat) or [0.0] * n
    labels = balance_labels(beat, code, second)
    while len(labels) < n:
        labels.append("")
    labels = labels[:n]
    unit = _split_pair(field2(beat, "unit", code, None) or "")[0]
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    white = theme.get("white") or (247, 244, 238)
    gold = theme["gold"]
    body = _blend(theme["navy"], white, 0.26)
    muted = _blend(theme["navy"], white, 0.62)
    lit = set(ratio_marked(beat)) if _show(stage, 3) else set()
    # ---- vertical plan (pinned)
    dual = any("\n" in l for l in labels)
    label_band = (120 if dual else 88) if any(labels) else 0
    foot = (104 if "\n" in (footer or "") else 80) if footer else 16
    val_band = 60
    top = box_y + 66
    base = box_y + box_h - foot - label_band - 14
    full = max(140, base - top - val_band)
    # ---- horizontal plan: bar on the left of each slot, notes on its right
    slot = (W - 200) / n
    bw = int(max(120, min(300, slot * 0.34)))
    xs = [100 + slot * i + max(40, slot * 0.16) for i in range(n)]
    note_w = int(slot - (xs[0] - 100) - bw - 48)
    max_sd = max(sds) or 1.0
    draw.line([(96, base), (W - 96, base)], fill=muted, width=3)
    big = 76 if n <= 2 else 60
    for i in range(n):
        x0 = xs[i]
        x1 = x0 + bw
        cx = (x0 + x1) / 2
        hot = i in lit
        sd_txt = _box_fmt(sds[i]) + (f" {unit}" if unit else "")
        if not _show(stage, 2):
            h = max(8, full * sds[i] / max_sd)
            draw.rounded_rectangle([x0, base - h, x1, base], radius=12, fill=white)
            vf = fit_font(draw, sd_txt, 44, int(slot * 0.9), True, 20, 1)
            _center(draw, (cx - slot * 0.45, base - h - val_band, cx + slot * 0.45, base - h - 6), sd_txt, vf, theme["bg"])
        else:
            slice_h = max(10, full * sds[i] / means[i])
            draw.rounded_rectangle([x0, base - full, x1, base], radius=12, fill=body)
            draw.rounded_rectangle([x0, base - full, x1, base - full + slice_h], radius=min(12, int(slice_h // 2)), fill=gold if hot else white)
            avg_txt = _RATIO_AVG.get(code, "average") + " " + _box_fmt(means[i])
            af = fit_font(draw, avg_txt, 40, int(slot * 0.9), True, 20, 1)
            _center(draw, (cx - slot * 0.45, base - full - val_band, cx + slot * 0.45, base - full - 6), avg_txt, af, theme["bg"])
            # bracket + SD note beside the slice
            bx = x1 + 16
            sy0, sy1 = base - full, base - full + slice_h
            draw.line([(bx, sy0), (bx + 12, sy0), (bx + 12, sy1), (bx, sy1)], fill=gold if hot else white, width=3)
            nsz = int(getattr(fit_font(draw, sd_txt, 42, note_w, True, 20, 1), "size", 42))
            draw_mixed(draw, (bx + 26, (sy0 + sy1) / 2 - nsz * 0.62), sd_txt, nsz, gold if hot else theme["bg"], True)
            if _show(stage, 3):
                pct = _ratio_pct(cvs[i])
                pf = fit_font(draw, pct, big, bw - 16, True, 28, 1)
                mid = (sy1 + base) / 2
                _center(draw, (x0 + 4, mid - big * 0.7, x1 - 4, mid + big * 0.7), pct, pf, gold if hot else white)
                eq = f"{_box_fmt(sds[i])} / {_box_fmt(means[i])}"
                esz = int(getattr(fit_font(draw, eq, 38, note_w, True, 20, 1), "size", 38))
                draw_mixed(draw, (bx + 26, mid - esz * 0.62), eq, esz, muted, True)
        if labels[i]:
            ll = _block_layout(draw, labels[i], int(slot * 0.9), label_band - 6, 36, 32, 0.7, 2, 2)
            paint_pair(draw, (cx - slot * 0.45, base + 10, cx + slot * 0.45, base + 10 + label_band), ll, theme["bg"], gold, valign="top")
    if footer and _show(stage, 3):
        fl = _block_layout(draw, footer, W - 240, foot - 24, 36, 20, 0.72, 1, 1, role="caption")
        paint_pair(draw, (100, box_y + box_h - foot + 8, W - 100, box_y + box_h - 16), fl, gold, theme["bg"])


# ---------------------------------------------------------------- quad_scatter
_QUAD_TAG = {
    1: {"en": "FIVE SHOPS", "zh": "五家店", "zh_hk": "五間店"},
    2: {"en": "MEANS AND QUADRANTS", "zh": "平均数与象限", "zh_hk": "平均數同象限"},
    3: {"en": "PAIRED PRODUCTS", "zh": "成对乘积", "zh_hk": "成對乘積"},
}


def quad_xs(beat: dict[str, Any]) -> list[float]:
    return _dev_list(beat, "xs")


def quad_ys(beat: dict[str, Any]) -> list[float]:
    return _dev_list(beat, "ys")


def quad_mean_x(beat: dict[str, Any]) -> float | None:
    raw = beat.get("mean_x")
    if raw not in (None, ""):
        num = _rank_number(str(raw))
        if num is not None:
            return num
    xs = quad_xs(beat)
    return (sum(xs) / len(xs)) if xs else None


def quad_mean_y(beat: dict[str, Any]) -> float | None:
    raw = beat.get("mean_y")
    if raw not in (None, ""):
        num = _rank_number(str(raw))
        if num is not None:
            return num
    ys = quad_ys(beat)
    return (sum(ys) / len(ys)) if ys else None


def quad_products(beat: dict[str, Any]) -> list[float]:
    xs, ys = quad_xs(beat), quad_ys(beat)
    mx, my = quad_mean_x(beat), quad_mean_y(beat)
    if not xs or len(xs) != len(ys) or mx is None or my is None:
        return []
    return [(x - mx) * (y - my) for x, y in zip(xs, ys)]


def _quad_fmt(v: float) -> str:
    if abs(v) >= 1000 and float(v).is_integer():
        body = f"{int(abs(v)):,}"
    elif float(v).is_integer():
        body = str(int(abs(v)))
    else:
        body = f"{abs(v):g}"
    if v < 0:
        return f"−{body}"
    if v > 0:
        return f"+{body}"
    return "0"


def quad_marked(beat: dict[str, Any]) -> list[int]:
    """0-based points lit gold on stage 3. same (default) = same-sign products."""
    prods = quad_products(beat)
    n = len(prods)
    tok = str(beat.get("mark") if beat.get("mark") is not None else "same").strip().lower()
    if not n or tok in ("none", "", "false", "0"):
        return []
    if tok == "all":
        return list(range(n))
    if tok in ("same", "positive", "plus"):
        # light points whose product sign matches the sum (or + if sum is 0)
        total = sum(prods)
        want = 1 if total >= 0 else -1
        return [i for i, p in enumerate(prods) if (p > 0 and want > 0) or (p < 0 and want < 0)]
    if tok in ("opposite", "negative", "minus"):
        total = sum(prods)
        want = -1 if total >= 0 else 1
        return [i for i, p in enumerate(prods) if (p > 0 and want > 0) or (p < 0 and want < 0)]
    return [i - 1 for i in _rank_indices(tok, n)]


def quad_scatter_problems(beat: dict[str, Any]) -> list[str]:
    problems = []
    mode = str(beat.get("mode") or "scatter").strip().lower()
    if mode in ("ruler", "scale", "r_scale"):
        raw_r = beat.get("r") if beat.get("r") is not None else beat.get("value")
        if raw_r in (None, ""):
            problems.append("quad_scatter mode:ruler needs r (e.g. 0.99 or -0.4).")
        else:
            num = _rank_number(str(raw_r))
            if num is None:
                problems.append("quad_scatter r must be a number between -1 and +1.")
            elif num < -1.05 or num > 1.05:
                problems.append("quad_scatter r must sit near -1 to +1.")
        return problems
    xs, ys = quad_xs(beat), quad_ys(beat)
    n = len(xs)
    if n < 3 or n > 8:
        problems.append(f"quad_scatter needs 3 to 8 xs, found {n}.")
    if not xs:
        problems.append("quad_scatter xs must be numbers (e.g. 10000;12000;14000;16000;18000).")
    if not ys or len(ys) != n:
        problems.append("quad_scatter ys must be numbers, as many as xs (e.g. 300;330;360;400;450).")
    for key in ("mean_x", "mean_y"):
        if beat.get(key) not in (None, "") and _rank_number(str(beat.get(key))) is None:
            problems.append(f"quad_scatter {key} must be a number.")
    tok = str(beat.get("mark") if beat.get("mark") is not None else "same").strip().lower()
    ok = ("none", "", "false", "0", "all", "same", "positive", "plus", "opposite", "negative", "minus")
    if tok not in ok:
        if not _rank_index_token(tok) or len(_rank_indices(tok, max(n, 1))) == 0:
            problems.append("quad_scatter mark must be same, opposite, none, all, or 1-based places such as 1;5.")
    lab_lengths = [len(row) for row in (_balance_labels_for(beat, code) for code in ("en", "zh", "zh_hk")) if row]
    if lab_lengths and xs and any(ln != len(xs) for ln in lab_lengths):
        problems.append("quad_scatter labels length must match the number of points.")
    if mode not in ("scatter", "quad", "points", ""):
        problems.append("quad_scatter mode must be scatter or ruler.")
    return problems



_QUAD_RULER_TAG = {
    1: {"en": "THE RULER", "zh": "标尺", "zh_hk": "標尺"},
    2: {"en": "THREE PATTERNS", "zh": "三种形态", "zh_hk": "三種形態"},
    3: {"en": "OUR FILE", "zh": "这份数据", "zh_hk": "呢份數據"},
}


def quad_r_value(beat: dict[str, Any]) -> float | None:
    raw = beat.get("r") if beat.get("r") is not None else beat.get("value")
    if raw in (None, ""):
        return None
    return _rank_number(str(raw))


def render_quad_ruler(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Unit-free r scale from -1 to +1 with three mini clouds and a gold pin.

    Stage 1: the ruler. Stage 2: tight-up / loose / tight-down clouds.
    Stage 3: gold pin at `r` + footer. Layout is pinned from stage 1.
    """
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_quad_ruler_portrait
        return render_quad_ruler_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    st = 3 if stage in (None, 0) else max(1, min(3, int(stage)))
    tag = field2(beat, f"tag{st}", code, second) or field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        table = _QUAD_RULER_TAG[st]
        tag = table.get(code, table["en"])
        if second:
            other = table.get(second)
            if other and other != tag:
                tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    white = theme.get("white") or (247, 244, 238)
    gold = theme["gold"]
    muted = _blend(theme["navy"], white, 0.62)
    ink = theme["bg"]
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    r_val = quad_r_value(beat)
    foot = (104 if "\n" in (footer or "") else 80) if footer else 20
    # pinned geometry
    rail_y = box_y + box_h - foot - 56
    rail_l, rail_r = 140, W - 140
    cloud_top = box_y + 78
    cap_band = 96 if second else 64
    cloud_bot = rail_y - cap_band
    cloud_h = max(110, cloud_bot - cloud_top)

    def rx(v: float) -> float:
        # map [-1,1] -> rail
        return rail_l + (rail_r - rail_l) * (v + 1) / 2

    # ---- stage 1+: ruler
    draw.line([(rail_l, rail_y), (rail_r, rail_y)], fill=white, width=4)
    ticks = [-1.0, -0.5, 0.0, 0.5, 1.0]
    labels = ["−1", "−0.5", "0", "+0.5", "+1"]
    for tv, lab in zip(ticks, labels):
        xx = rx(tv)
        draw.line([(xx, rail_y - 10), (xx, rail_y + 10)], fill=white, width=3)
        tf = fit_font(draw, lab, 32, 110, True, 32, 1)
        _center(draw, (xx - 55, rail_y + 14, xx + 55, rail_y + 50), lab, tf, white)

    # ---- stage 2+: three mini clouds
    if _show(stage, 2):
        # centers on the ruler: -0.85, 0, +0.85
        specs = [
            (-0.85, "neg", field2(beat, "left", code, second) or {"en": "Near −1", "zh": "接近−1", "zh_hk": "接近−1"}.get(code, "Near −1")),
            (0.0, "loose", field2(beat, "mid", code, second) or field2(beat, "center", code, second) or {"en": "Near 0", "zh": "接近0", "zh_hk": "接近0"}.get(code, "Near 0")),
            (0.85, "pos", field2(beat, "right", code, second) or {"en": "Near +1", "zh": "接近+1", "zh_hk": "接近+1"}.get(code, "Near +1")),
        ]
        # if left/mid/right returned a dict somehow — already resolved to str above
        box_w = 240
        for center, kind, caption in specs:
            cx = rx(center)
            x0, x1 = cx - box_w / 2, cx + box_w / 2
            y0, y1 = cloud_top, cloud_top + cloud_h
            # frame
            draw.rounded_rectangle([x0, y0, x1, y1], radius=14, outline=muted, width=2)
            # synthetic points in local 0..1 coords
            import random as _rnd
            rng = _rnd.Random(41 if kind == "neg" else (42 if kind == "loose" else 43))
            pts = []
            if kind == "pos":
                for i in range(7):
                    u = 0.12 + 0.76 * i / 6
                    v = u + rng.uniform(-0.06, 0.06)
                    pts.append((u, max(0.08, min(0.92, v))))
            elif kind == "neg":
                for i in range(7):
                    u = 0.12 + 0.76 * i / 6
                    v = 1 - u + rng.uniform(-0.06, 0.06)
                    pts.append((u, max(0.08, min(0.92, v))))
            else:
                for _i in range(9):
                    pts.append((rng.uniform(0.15, 0.85), rng.uniform(0.15, 0.85)))
            pad = 18
            for u, v in pts:
                px = x0 + pad + (x1 - x0 - 2 * pad) * u
                py = y1 - pad - (y1 - y0 - 2 * pad) * v
                rr = 7
                draw.ellipse([px - rr, py - rr, px + rr, py + rr], fill=white, outline=ink, width=1)
            # caption under cloud, above rail
            cap = caption if isinstance(caption, str) else str(caption)
            cf = fit_font(draw, cap, 32, box_w - 8, True, 32, 2)
            _center(draw, (x0, y1 + 6, x1, rail_y - 10), cap, cf, gold)

    # ---- stage 3: gold pin at r
    if _show(stage, 3) and r_val is not None:
        rv = max(-1.0, min(1.0, float(r_val)))
        xx = rx(rv)
        # needle
        draw.polygon(
            [(xx, rail_y - 28), (xx - 12, rail_y - 8), (xx + 12, rail_y - 8)],
            fill=gold,
        )
        draw.ellipse([xx - 8, rail_y - 8, xx + 8, rail_y + 8], fill=gold, outline=ink, width=2)
        # value chip
        if abs(rv) >= 0.995:
            lab = "+1.00" if rv > 0 else "−1.00"
        else:
            lab = f"{rv:+.2f}".replace("+", "+").replace("-", "−")
        lf = fit_font(draw, lab, 32, 140, True, 32, 1)
        _center(draw, (xx - 70, rail_y - 70, xx + 70, rail_y - 32), lab, lf, gold)

    if footer and _show(stage, 3):
        fl = _block_layout(draw, footer, W - 240, foot - 24, 36, 20, 0.72, 1, 1, role="caption")
        paint_pair(draw, (100, box_y + box_h - foot + 8, W - 100, box_y + box_h - 16), fl, gold, theme["bg"])



def render_quad_scatter(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    """Scatter with mean cross-hairs and quadrant product signs.

    Stage 1: the points on the axes. Stage 2: mean lines and + / − quadrant
    signs. Stage 3: golds the `mark` points, writes each paired product beside
    its point, and shows the footer. The plot box is pinned from stage 1.

    Set `mode: ruler` for the −1…+1 scale with three mini clouds and a gold pin
    at `r` (see render_quad_ruler).
    """
    mode = str(beat.get("mode") or "scatter").strip().lower()
    if mode in ("ruler", "scale", "r_scale"):
        return render_quad_ruler(draw, beat, code, y, theme, stage=stage, second=second)
    if frame_is_portrait():
        from slides.renderers_charts_portrait import render_quad_scatter_portrait
        return render_quad_scatter_portrait(draw, beat, code, y, theme, stage=stage, second=second)
    box_y = y + 8
    box_h = _fill_h(box_y, 360)
    _panel(draw, (64, box_y, W - 64, box_y + box_h), theme["navy"], theme)
    st = 3 if stage in (None, 0) else max(1, min(3, int(stage)))
    tag = field2(beat, f"tag{st}", code, second) or field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        table = _QUAD_TAG[st]
        tag = table.get(code, table["en"])
        if second:
            other = table.get(second)
            if other and other != tag:
                tag = f"{tag}  {other}"
    _tag(draw, 108, box_y + 16, tag, theme)
    xs, ys = quad_xs(beat), quad_ys(beat)
    if not xs or len(xs) != len(ys):
        return
    n = len(xs)
    mx, my = quad_mean_x(beat), quad_mean_y(beat)
    if mx is None or my is None:
        return
    prods = quad_products(beat)
    labels = balance_labels(beat, code, second)
    while len(labels) < n:
        labels.append("")
    labels = labels[:n]
    x_axis = field2(beat, "x_axis", code, second) or field2(beat, "xlabel", code, second) or ""
    y_axis = field2(beat, "y_axis", code, second) or field2(beat, "ylabel", code, second) or ""
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    white = theme.get("white") or (247, 244, 238)
    gold = theme["gold"]
    muted = _blend(theme["navy"], white, 0.62)
    ink = theme["bg"]
    lit = set(quad_marked(beat)) if _show(stage, 3) else set()
    # ---- pinned layout
    dual = any("\n" in (l or "") for l in labels) or ("\n" in (x_axis or "")) or ("\n" in (y_axis or ""))
    foot = (104 if "\n" in (footer or "") else 80) if footer else 16
    axis_band = 88 if x_axis else 28
    left_pad = 196 if y_axis else 96
    plot_l = 64 + left_pad
    plot_r = W - 96
    plot_t = box_y + 70
    plot_b = box_y + box_h - foot - axis_band - 8
    # scale: pad 8% beyond data (and means)
    x_lo, x_hi = min(xs + [mx]), max(xs + [mx])
    y_lo, y_hi = min(ys + [my]), max(ys + [my])
    x_pad = max((x_hi - x_lo) * 0.12, abs(x_hi) * 0.02, 1.0)
    y_pad = max((y_hi - y_lo) * 0.14, abs(y_hi) * 0.02, 1.0)
    x_lo, x_hi = x_lo - x_pad, x_hi + x_pad
    y_lo, y_hi = y_lo - y_pad, y_hi + y_pad

    def px(v: float) -> float:
        return plot_l + (plot_r - plot_l) * (v - x_lo) / (x_hi - x_lo)

    def py(v: float) -> float:
        return plot_b - (plot_b - plot_t) * (v - y_lo) / (y_hi - y_lo)

    # axes
    draw.line([(plot_l, plot_b), (plot_r, plot_b)], fill=muted, width=3)
    draw.line([(plot_l, plot_t), (plot_l, plot_b)], fill=muted, width=3)
    # sparse ticks inside the plot so they never collide with axis titles
    for xv in sorted({min(xs), max(xs), mx}):
        xx = px(xv)
        draw.line([(xx, plot_b - 8), (xx, plot_b)], fill=muted, width=2)
        t = _box_fmt(xv)
        tf = fit_font(draw, t, 32, 140, True, 32, 1)
        _center(draw, (xx - 70, plot_b - 42, xx + 70, plot_b - 8), t, tf, white)
    for yv in sorted({min(ys), max(ys), my}):
        yy = py(yv)
        draw.line([(plot_l, yy), (plot_l + 8, yy)], fill=muted, width=2)
        t = _box_fmt(yv)
        tf = fit_font(draw, t, 32, left_pad - 28, True, 32, 1)
        _center(draw, (72, yy - 20, plot_l - 10, yy + 20), t, tf, white)
    if y_axis:
        yl = _block_layout(draw, y_axis, left_pad - 24, 108, 32, 32, 0.7, 2, 2)
        paint_pair(draw, (72, plot_t - 2, plot_l - 10, plot_t + 106), yl, white, gold, valign="top")
    if x_axis:
        xl = _block_layout(draw, x_axis, plot_r - plot_l, axis_band - 6, 32, 28, 0.7, 2, 2, role="caption")
        paint_pair(draw, (plot_l, plot_b + 10, plot_r, plot_b + 10 + axis_band - 6), xl, white, gold)

    # stage 2: mean cross-hairs + quadrant signs
    if _show(stage, 2):
        cx, cy = px(mx), py(my)
        # dashed mean lines (horizontal, then vertical)
        x = plot_l
        while x < plot_r:
            draw.line([(x, cy), (min(x + 14, plot_r), cy)], fill=gold, width=3)
            x += 22
        yy = plot_t
        while yy < plot_b:
            draw.line([(cx, yy), (cx, min(yy + 14, plot_b))], fill=gold, width=3)
            yy += 22
        # mean chips sit on the tick numbers (gold over muted)
        mx_txt = _box_fmt(mx)
        my_txt = _box_fmt(my)
        mf = fit_font(draw, mx_txt, 32, 150, True, 32, 1)
        _center(draw, (cx - 75, plot_b - 40, cx + 75, plot_b - 6), mx_txt, mf, gold)
        _center(draw, (72, cy - 22, plot_l - 10, cy + 22), my_txt, mf, gold)
        # quadrant signs: + in Q1/QIII, − in QII/QIV (x right, y up)
        sign_sz = 64
        pads = 36
        quads = [
            (cx + pads, cy - pads - sign_sz, "+"),
            (cx - pads - sign_sz, cy - pads - sign_sz, "−"),
            (cx - pads - sign_sz, cy + pads, "+"),
            (cx + pads, cy + pads, "−"),
        ]
        sf = fit_font(draw, "+", sign_sz, sign_sz + 8, True, 32, 1)
        for qx, qy, s in quads:
            if qx < plot_l + 4 or qx + sign_sz > plot_r - 4 or qy < plot_t + 4 or qy + sign_sz > plot_b - 4:
                continue
            _center(draw, (qx, qy, qx + sign_sz, qy + sign_sz), s, sf, white)

    # points (always from stage 1)
    r = 14
    for i, (xv, yv) in enumerate(zip(xs, ys)):
        xx, yy = px(xv), py(yv)
        hot = i in lit
        fill = gold if hot else white
        draw.ellipse([xx - r, yy - r, xx + r, yy + r], fill=fill, outline=ink, width=2)
        lab = labels[i]
        if lab:
            lab_h = 96 if dual else 64
            ll = _block_layout(draw, lab, 168, lab_h, 32, 32, 0.7, 2, 2)
            # place label above point, nudge if near top
            ly1 = yy - r - 8
            ly0 = ly1 - lab_h
            if ly0 < plot_t:
                ly0 = yy + r + 6
                ly1 = ly0 + lab_h
            paint_pair(draw, (xx - 84, ly0, xx + 84, ly1), ll, gold if hot else white, gold)
        if _show(stage, 3) and prods:
            pt = _quad_fmt(prods[i])
            pf = fit_font(draw, pt, 32, 190, True, 32, 1)
            above = (i % 2 == 0)
            ty0 = (yy - r - 42) if above else (yy + r + 4)
            ty1 = ty0 + 40
            if ty0 < plot_t + 2:
                ty0, ty1 = yy + r + 4, yy + r + 44
            if ty1 > plot_b - 2:
                ty0, ty1 = yy - r - 42, yy - r - 2
            tx0 = xx - 95
            if xx + 95 > plot_r - 4:
                tx0 = plot_r - 194
            if xx - 95 < plot_l + 4:
                tx0 = plot_l + 4
            _center(draw, (tx0, ty0, tx0 + 190, ty1), pt, pf, gold if hot else white)
    if footer and _show(stage, 3):
        fl = _block_layout(draw, footer, W - 240, foot - 24, 36, 20, 0.72, 1, 1, role="caption")
        paint_pair(draw, (100, box_y + box_h - foot + 8, W - 100, box_y + box_h - 16), fl, gold, theme["bg"])
