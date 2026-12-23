"""Portrait-native (9:16) chart layouts.

Landscape chart renderers keep their historical coordinates. These functions
run only when the active frame is portrait and read geometry from
``slides.chart_geom``.
"""

from __future__ import annotations

from typing import Any
import math
import random as _rnd

from slides.canvas import _blend, _panel, _show
from slides.chart_geom import (
    balance_layout,
    box_line_x,
    chart_frame,
    chip_grid,
    coin_layout,
    dag_plot,
    dag_radius,
    dev_bars_layout,
    footer_band,
    freq_bar_layout,
    pair_box_layout,
    pair_boxes,
    quad_ruler_layout,
    quad_scatter_layout,
    rank_chip_boxes,
    ratio_bar_layout,
    turns_boxes,
)
from slides.renderers_charts import (
    _BOX_FENCE_TAG,
    _BOX_TAG,
    _DEV_MEAN,
    _DEV_TAG,
    _QUAD_RULER_TAG,
    _QUAD_TAG,
    _RATIO_AVG,
    _RATIO_TAG,
    _axes,
    _block_layout,
    _box_fmt,
    _box_scalar,
    _center,
    _chart_kind,
    _dag_edges,
    _dag_layout,
    _dag_nodes,
    _dev_fmt,
    _dev_list,
    _dev_pair_text,
    _dev_sigma,
    _fmt_pull,
    _mini_hist,
    _mini_table,
    _minus_sign,
    _num,
    _num_list,
    _one_box,
    _pair_cloud,
    _quad_fmt,
    _ratio_pct,
    _shared_layouts,
    balance_cells,
    balance_deviations,
    balance_labels,
    balance_mean,
    balance_numbers,
    balance_pulls,
    box_cells,
    box_fences,
    box_numbers,
    box_quartiles,
    dev_deviations,
    dev_marked,
    dev_power,
    dev_standardize,
    fit_font,
    freq_counts,
    freq_labels,
    freq_marked_indices,
    quad_marked,
    quad_mean_x,
    quad_mean_y,
    quad_products,
    quad_r_value,
    quad_xs,
    quad_ys,
    rank_cells,
    rank_labels,
    rank_marked,
    rank_order_mode,
    rank_sorted_order,
    rank_span,
    ratio_cvs,
    ratio_marked,
    ratio_means,
    ratio_sds,
)
from slides.renderers_core import _matrix_highlight
from slides.spec import W, readable_floor
from slides.typography import (
    _split_pair,
    draw_mixed,
    field2,
    mixed_length,
    paint_pair,
)


def _tag(draw: Any, frame: Any, text: str, theme: dict[str, Any]) -> None:
    """Paint a chart tag with mixed Latin/CJK so bilingual tags stay readable."""
    if not text:
        return
    from slides.spec import LIVE_SCALE as SCALE

    draw_mixed(draw, (frame.tag_x, frame.tag_y), text, int(SCALE["tag"]), theme["gold"], True)


def _footer(draw: Any, frame: Any, footer: str | None, theme: dict[str, Any], stage: int | None, fill: Any = None, sub: Any = None) -> None:
    if not footer or not _show(stage, 3):
        return
    band = footer_band(footer)
    fl = _block_layout(
        draw, footer, frame.inner_r - frame.inner_l, band - 20,
        36, readable_floor("caption"), 0.72, 2, 2, role="caption",
    )
    paint_pair(
        draw,
        (frame.inner_l, frame.panel[3] - band + 8, frame.inner_r, frame.panel[3] - 12),
        fl,
        fill or theme["gold"],
        sub or theme["bg"],
    )


def _panel_open(draw: Any, y: int, theme: dict[str, Any]) -> Any:
    frame = chart_frame(y)
    _panel(draw, frame.panel, theme["navy"], theme)
    return frame


def _pair_tag_text(table: dict[str, Any], code: str, second: str | None, fallback: str) -> str:
    tag = table.get(code, fallback)
    if second:
        other = table.get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    return tag


def render_schematic_chart_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    kind = _chart_kind(beat)
    frame = _panel_open(draw, y, theme)
    tag = {
        "histogram": {"en": "HISTOGRAM", "zh": "直方图", "zh_hk": "直方圖"},
        "scatter": {"en": "SCATTER", "zh": "散点", "zh_hk": "散點"},
        "boxplot": {"en": "BOXPLOT", "zh": "箱线图", "zh_hk": "箱線圖"},
        "two_line": {"en": "TRENDS", "zh": "趋势", "zh_hk": "趨勢"},
        "residual": {"en": "RESIDUALS", "zh": "残差", "zh_hk": "殘差"},
        "guesses": {"en": "GUESSES", "zh": "多次猜测", "zh_hk": "多次猜測"},
    }[kind].get(code, kind.upper())
    if second:
        other = {
            "histogram": {"en": "HISTOGRAM", "zh": "直方图", "zh_hk": "直方圖"},
            "scatter": {"en": "SCATTER", "zh": "散点", "zh_hk": "散點"},
            "boxplot": {"en": "BOXPLOT", "zh": "箱线图", "zh_hk": "箱線圖"},
            "two_line": {"en": "TRENDS", "zh": "趋势", "zh_hk": "趨勢"},
            "residual": {"en": "RESIDUALS", "zh": "残差", "zh_hk": "殘差"},
            "guesses": {"en": "GUESSES", "zh": "多次猜测", "zh_hk": "多次猜測"},
        }[kind].get(second)
        if other and other != tag:
            tag = f"{tag}  {other}"
    _tag(draw, frame, tag, theme)
    xlab = field2(beat, "x", code, second) or field2(beat, "xlab", code, second)
    ylab = field2(beat, "y", code, second) or field2(beat, "ylab", code, second)
    note = field2(beat, "note", code, second) or field2(beat, "mark", code, second)
    ax0, ay1, ax1, ay0 = _axes(
        draw,
        (frame.inner_l, frame.header_bottom, frame.inner_r, frame.panel[3] - 20),
        theme,
        xlab if _show(stage, 1) else "",
        ylab if _show(stage, 1) else "",
    )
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
            from slides.renderers_charts import _paint_chart_text
            _paint_chart_text(draw, (ax0 + 16, ay1 + 12), note, max(240, aw - 32), 32, gold, gold, True)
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
            from slides.renderers_charts import _paint_chart_text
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
            from slides.renderers_charts import _paint_chart_text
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
                from slides.renderers_charts import _paint_chart_text
                _paint_chart_text(draw, (ox + 16, oy - 12), note, min(360, ax1 - ox - 16), 32, gold, gold, True)
    elif kind == "two_line" and _show(stage, 2):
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
                    draw.line(
                        [(xA + (xB - xA) * t0, yA + (yB - yA) * t0),
                         (xA + (xB - xA) * t1, yA + (yB - yA) * t1)],
                        fill=color, width=width,
                    )

        _poly([(0.06, 0.28), (0.55, 0.40), (0.94, 0.52)], em)
        _poly([(0.06, 0.48), (0.55, 0.60)], bg)
        if _show(stage, 3):
            _poly([(0.55, 0.60), (0.94, 0.72)], gold, dash=True)
            _poly([(0.55, 0.60), (0.94, 0.88)], bg)
            x = ax0 + int(aw * 0.90)
            y_obs = ay0 - int(ah * 0.88)
            y_cf = ay0 - int(ah * 0.72)
            draw.line([(x, y_obs), (x, y_cf)], fill=gold, width=4)
            dash = field2(beat, "dash", code, second)
            from slides.renderers_charts import _paint_chart_text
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
            from slides.renderers_charts import _paint_chart_text
            _paint_chart_text(draw, (ax0 + 16, ay1 + 12), note, max(240, aw - 32), 32, gold, gold, True)


def render_dag_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "DAG", "zh": "因果图", "zh_hk": "因果圖"}, code, second, "DAG")
    _tag(draw, frame, tag, theme)
    nodes = _dag_nodes(beat, code, second)
    edges = _dag_edges(beat)
    role = field2(beat, "role", code, second)
    hi_raw = str(beat.get("highlight") or beat.get("highlight_edge") or "").replace("→", "->")
    hi = tuple(p.strip() for p in hi_raw.split("->", 1)) if "->" in hi_raw else ()
    ax0, ay1, ax1, ay0 = dag_plot(frame, role)
    pts = _dag_layout(len(nodes), ax0, ay1, ax1, ay0)
    pos = {nodes[i][0]: pts[i] for i in range(len(nodes))}
    for nid, lab in nodes:
        pos.setdefault(lab, pos[nid])
    r = dag_radius(frame)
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
            lf = fit_font(draw, lab, 32, 2 * r - 16, True, readable_floor("body"), 3, 2 * r - 20, role="body")
            _center(draw, (cx - r + 8, cy - r + 10, cx + r - 8, cy + r - 10), lab, lf, theme["navy"], role="body")
    if role and _show(stage, 3):
        _footer(draw, frame, role, theme, stage)


def render_pair_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "PAIR", "zh": "对照", "zh_hk": "對照"}, code, second, "PAIR")
    _tag(draw, frame, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    highlight = str(_matrix_highlight(beat, stage) or "").strip().lower()
    left_box, right_box = pair_boxes(frame, footer=footer, gap=20, top_pad=56, foot_pad=footer_band(footer, default=20) + 8)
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
    _footer(draw, frame, footer, theme, stage)


def render_pair_chart_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "TWO WIDTHS", "zh": "两种组距", "zh_hk": "兩種組距"}, code, second, "TWO WIDTHS")
    _tag(draw, frame, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    left_box, right_box = pair_boxes(
        frame, footer=footer, gap=20, top_pad=56,
        foot_pad=footer_band(footer, default=20) + 8,
    )
    left_bars = _num_list(beat, "left_bars", (0.22, 0.58, 0.30, 0.74, 0.36, 0.62, 0.24, 0.18, 0.42))
    right_bars = _num_list(beat, "right_bars", (0.34, 0.82, 0.48, 0.16))
    panels = ((left_box, "left", left_bars, 1), (right_box, "right", right_bars, 2))
    for box, stem, heights, show_from in panels:
        x0, y0, x1, y1 = box
        title = field2(beat, stem, code, second) or ""
        show = stage in (None, 0) or int(stage) >= show_from
        if title and show:
            from slides.renderers_charts import _paint_chart_text
            _paint_chart_text(draw, (x0, y0), title, x1 - x0 - 8, 32, theme["gold"], theme["bg"], True)
        if show:
            _mini_hist(draw, (x0, y0 + 48, x1, y1 - 56), heights, theme, mark_last=True)
        cap = field2(beat, f"{stem}_note", code, second) or ""
        if cap and _show(stage, 3):
            from slides.renderers_charts import _paint_chart_text
            _paint_chart_text(draw, (x0, y1 - 48), cap, x1 - x0 - 8, 28, theme["gold"], theme["bg"], False)
    _footer(draw, frame, footer, theme, stage)


def render_pair_slope_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "TWO MONDAYS", "zh": "两个周一", "zh_hk": "兩個周一"}, code, second, "TWO MONDAYS")
    _tag(draw, frame, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    left_box, right_box = pair_boxes(
        frame, footer=footer, gap=20, top_pad=56,
        foot_pad=footer_band(footer, default=20) + 8,
    )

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
        (left_box, "left", pairs("left_points"), pairs("left_fit"), 1),
        (right_box, "right", pairs("right_points"), pairs("right_fit"), 2),
    )
    for box, stem, points, fit, show_from in panels:
        x0, y0, x1, y1 = box
        title = field2(beat, stem, code, second) or ""
        show = stage in (None, 0) or int(stage) >= show_from
        if title and show:
            from slides.renderers_charts import _paint_chart_text
            _paint_chart_text(draw, (x0, y0), title, x1 - x0, 32, theme["gold"], theme["bg"], True)
        if show and points:
            _pair_cloud(draw, (x0, y0 + 44, x1, y1 - 8), points, fit, theme, _show(stage, 3) or stage in (None, 0))
    _footer(draw, frame, footer, theme, stage)


def render_pair_box_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "SAME SCALE", "zh": "同一尺度", "zh_hk": "同一尺度"}, code, second, "SAME SCALE")
    _tag(draw, frame, tag, theme)
    footer = field2(beat, "footer", code, second)
    lay = pair_box_layout(frame, footer)
    top, bottom = lay["top"], lay["bottom"]
    ax = lay["ax"]
    draw.line([(ax, top + 70), (ax, bottom)], fill=theme["bg"], width=3)
    draw.line([(ax, top), (ax, top + 36)], fill=theme["bg"], width=3)
    draw_mixed(draw, (ax - 10, top + 40), "//", 22, theme["gold"], True)
    for cups, label, yy in (
        (_num(beat, "tick_lo", 0), str(beat.get("tick_lo") or "0"), bottom),
        (_num(beat, "tick_mid", 400), str(beat.get("tick_mid") or "400"), bottom - (bottom - top - 90) * 0.72),
        (_num(beat, "tick_hi", 4200), str(beat.get("tick_hi") or "4200"), top + 8),
    ):
        draw.line([(ax - 8, yy), (ax + 8, yy)], fill=theme["bg"], width=2)
        tick_w = max(40, ax - 12 - lay["tick_x"])
        tf = fit_font(draw, label, 32, tick_w, True, 28, 1, role="caption")
        _center(draw, (lay["tick_x"], yy - 22, ax - 12, yy + 22), label, tf, theme["bg"], role="caption")
    crowd_top = lay["crowd_top"]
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
    half = 120
    if show_left:
        _one_box(
            draw, lay["left_cx"], scale, theme,
            _num(beat, "left_lo", 280), _num(beat, "left_q1", 360), _num(beat, "left_med", 390),
            _num(beat, "left_q3", 420), _num(beat, "left_hi", 500),
            left_flag if _show(stage, 3) else None,
        )
        from slides.renderers_charts import _paint_chart_text
        _paint_chart_text(
            draw, (lay["left_cx"] - half, bottom + 8), left, half * 2, 32,
            theme["gold"], theme["bg"], True, align="center",
        )
    if show_right:
        _one_box(
            draw, lay["right_cx"], scale, theme,
            _num(beat, "right_lo", 250), _num(beat, "right_q1", 280), _num(beat, "right_med", 310),
            _num(beat, "right_q3", 340), _num(beat, "right_hi", 360),
            right_flag if _show(stage, 3) else None,
        )
        from slides.renderers_charts import _paint_chart_text
        _paint_chart_text(
            draw, (lay["right_cx"] - half, bottom + 8), right, half * 2, 32,
            theme["gold"], theme["bg"], True, align="center",
        )
    _footer(draw, frame, footer, theme, stage)


def render_coin_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "COIN", "zh": "硬币", "zh_hk": "硬幣"}, code, second, "COIN")
    _tag(draw, frame, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    lay = coin_layout(frame, footer)
    faces = (
        (field2(beat, "left", code, second) or "Chosen", 1, theme["gold"]),
        (field2(beat, "right", code, second) or "Drawn", 2, theme["emerald"]),
    )
    x = lay["x"]
    for label, show_from, ink in faces:
        if stage in (None, 0) or int(stage) >= show_from:
            box = (x, lay["cy"] - lay["d"] // 2, x + lay["d"], lay["cy"] + lay["d"] // 2)
            draw.ellipse(box, outline=ink, width=8)
            lf = fit_font(draw, label, 40, lay["d"] - 48, True, 28, 2, role="body")
            _center(draw, box, label, lf, ink, role="body")
        x += lay["d"] + lay["gap"]
    _footer(draw, frame, footer, theme, stage)


def render_mix_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "MIXED", "zh": "混着", "zh_hk": "混住"}, code, second, "MIXED")
    _tag(draw, frame, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    left = field2(beat, "left", code, second) or "Rent"
    right = field2(beat, "right", code, second) or "Already"
    ax0, ax1 = frame.inner_l + 24, frame.inner_r - 24
    cy = frame.header_bottom + 80
    draw.rounded_rectangle([ax0, cy - 28, ax1, cy + 28], radius=12, fill=theme["gold"])
    gap = field2(beat, "gap", code, second) or "420 − 310"
    draw_mixed(draw, (ax0, cy - 72), gap, 32, theme["gold"], True)
    if _show(stage, 2):
        boxes = chip_grid(
            2, frame, top=cy + 56, bottom=cy + 280, cols=1,
            gap_y=16, max_chip_w=frame.inner_r - frame.inner_l, max_chip_h=88,
        )
        colors = (theme["emerald"], theme["bg"])
        labels = (left, right)
        for box, lab, ink in zip(boxes, labels, colors):
            draw.rounded_rectangle(box, radius=12, outline=ink, width=3)
            lf = fit_font(draw, lab, 32, box[2] - box[0] - 24, True, 28, 2, role="body")
            _center(draw, box, lab, lf, ink, role="body")
    _footer(draw, frame, footer, theme, stage)


def render_shrink_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "PULL", "zh": "拉", "zh_hk": "拉"}, code, second, "PULL")
    _tag(draw, frame, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    full = _num(beat, "full", 80)
    pulled = _num(beat, "pulled", 25)
    ax0, ax1 = frame.inner_l + 48, frame.inner_r - 48
    cy = frame.box_y + (frame.box_h - footer_band(footer, default=20)) // 2
    span = full or 1

    def end(v: float) -> int:
        return ax0 + int((ax1 - ax0) * max(v, 0) / span)

    draw.line([(ax0, cy), (ax1, cy)], fill=theme["bg"], width=3)
    draw.line([(ax0, cy - 18), (ax0, cy + 18)], fill=theme["bg"], width=3)
    draw_mixed(draw, (ax0 - 28, cy + 28), "0", 32, theme["bg"], True)
    unit = field2(beat, "unit", code, second)
    if unit and _show(stage, 2):
        from slides.renderers_charts import _paint_chart_text
        _paint_chart_text(draw, (ax0 - 8, cy - 88), unit, 280, 32, theme["gold"], theme["bg"], True)
    if stage in (None, 0) or int(stage) >= 1:
        draw.rectangle([ax0, cy - 28, end(full), cy + 28], fill=theme["gold"])
        draw_mixed(draw, (min(end(full) + 12, ax1 - 40), cy - 56), str(beat.get("full") or int(full)), 32, theme["gold"], True)
    if _show(stage, 2):
        draw.rectangle([ax0, cy - 14, end(pulled), cy + 14], fill=theme["emerald"])
        draw_mixed(draw, (end(pulled) + 12, cy + 24), str(beat.get("pulled") or int(pulled)), 32, theme["emerald"], True)
    _footer(draw, frame, footer, theme, stage)


def render_turns_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "TURNS", "zh": "轮流", "zh_hk": "輪流"}, code, second, "TURNS")
    _tag(draw, frame, tag, theme)
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    days = [p.strip() for p in str(beat.get("days") or "Mon;Tue;Wed;Thu").replace(",", ";").split(";") if p.strip()]
    hold = int(_num(beat, "hold", 2)) - 1
    n = max(1, min(len(days), 5))
    days = days[:n]
    boxes = turns_boxes(n, frame, footer)
    white = theme.get("white") or (247, 244, 238)
    for i, (day, box) in enumerate(zip(days, boxes)):
        show = stage in (None, 0) or int(stage) >= 1
        grey = i == hold and _show(stage, 2)
        if not show:
            continue
        draw.rounded_rectangle(box, radius=18, fill=theme["muted"] if grey else white)
        ink = theme["bg"] if grey else theme["navy"]
        lf = fit_font(draw, day, 36, box[2] - box[0] - 24, True, 28, 2, role="body")
        _center(draw, box, day, lf, ink, role="body")
    _footer(draw, frame, footer, theme, stage)


def render_rank_line_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "RANK", "zh": "排序", "zh_hk": "排序"}, code, second, "RANK")
    _tag(draw, frame, tag, theme)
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
    boxes = rank_chip_boxes(n, frame, footer=footer, span=bool(span), has_labels=bool(labs))
    white = theme.get("white") or (247, 244, 238)
    for i, (val, box) in enumerate(zip(cells, boxes)):
        x0, y0, x1, y1 = box
        lit = i in marked
        draw.rounded_rectangle(box, radius=18, fill=theme["gold"] if lit else white)
        if show_ordered:
            r = 22
            cx = (x0 + x1) / 2
            cy = y0 - 8
            draw.ellipse([cx - r, cy - r - 20, cx + r, cy + r - 20], fill=theme["gold"] if lit else theme["bg"])
            _center(
                draw, (cx - r, cy - r - 20, cx + r, cy + r - 20), str(i + 1),
                fit_font(draw, str(i + 1), 28, 40, True, 22, 1, role="caption"),
                theme["navy"], role="caption",
            )
        vy0 = y0 + 12
        if labs and i < len(labs) and labs[i]:
            ll = _block_layout(draw, labs[i], x1 - x0 - 24, 88, 32, 28, 0.72, 2, 2, role="caption")
            paint_pair(draw, (x0 + 10, y0 + 12, x1 - 10, y0 + 12 + ll["h"]), ll, theme["navy"] if lit else theme["muted"], theme["navy"] if lit else theme["muted"])
            vy0 = y0 + 16 + ll["h"]
        if val:
            vl = _block_layout(draw, val, x1 - x0 - 24, y1 - vy0 - 10, 64, 28, 0.6, 2, role="body")
            paint_pair(draw, (x0 + 10, vy0, x1 - 10, y1 - 8), vl, theme["navy"], theme["muted"])
    if span and lit_on and boxes:
        foot = footer_band(footer, default=28)
        span_band = 112 if span_text and "\n" in span_text else 80
        by = frame.box_y + frame.box_h - foot - span_band - 28
        bx0 = min(b[0] for b in boxes) + 8
        bx1 = max(b[2] for b in boxes) - 8
        tick = 16
        draw.line([(bx0, by), (bx0, by + tick)], fill=white, width=4)
        draw.line([(bx1, by), (bx1, by + tick)], fill=white, width=4)
        draw.line([(bx0, by + tick), (bx1, by + tick)], fill=white, width=4)
        if span_text:
            sl = _block_layout(draw, span_text, bx1 - bx0, span_band - 8, 40, 28, 0.66, 2, 2, role="caption")
            paint_pair(draw, (bx0, by + tick + 8, bx1, by + tick + span_band), sl, theme["gold"], theme["bg"])
    _footer(draw, frame, footer, theme, stage)


def render_redraw_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "REDRAW", "zh": "重抽", "zh_hk": "重抽"}, code, second, "REDRAW")
    _tag(draw, frame, tag, theme)
    footer = field2(beat, "footer", code, second)
    left_box, right_box = pair_boxes(
        frame, footer=footer, gap=20, top_pad=56,
        foot_pad=footer_band(footer, default=20) + 8,
    )
    white = theme.get("white") or (247, 244, 238)
    for box, stem, show_from in ((left_box, "l", 1), (right_box, "r", 2)):
        x0, y0, x1, y1 = box
        title = field2(beat, "left" if stem == "l" else "right", code, second) or ""
        show = stage in (None, 0) or int(stage) >= show_from
        if title and show:
            from slides.renderers_charts import _paint_chart_text
            _paint_chart_text(draw, (x0, y0), title, x1 - x0, 32, theme["gold"], theme["bg"], True)
        chips = []
        for i in range(1, 4):
            lab = field2(beat, f"{stem}{i}", code, second)
            if lab:
                chips.append(lab)
        if not show:
            continue
        ch = 88
        for i, lab in enumerate(chips):
            ry = y0 + 48 + i * (ch + 12)
            if ry + ch > y1:
                break
            repeated = stem == "r" and i == 1 and _show(stage, 3)
            fill = theme["gold"] if repeated else white
            draw.rounded_rectangle([x0, ry, x1, ry + ch], radius=16, fill=fill)
            lf = fit_font(draw, lab, 32, x1 - x0 - 36, True, 28, 2, role="body")
            _center(draw, (x0 + 12, ry, x1 - 12, ry + ch), lab, lf, theme["navy"], role="body")
    _footer(draw, frame, footer, theme, stage)


def render_freq_bars_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "COUNT", "zh": "清点", "zh_hk": "清點"}, code, second, "COUNT")
    _tag(draw, frame, tag, theme)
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
    dual = any(_split_pair(l)[1] for l in labels)
    lay = freq_bar_layout(n, frame, footer, dual)
    axis_y = lay["axis_y"]
    max_c = max(counts) if counts else 1.0
    if max_c <= 0:
        max_c = 1.0
    draw.line([(lay["x0"] - 12, axis_y), (lay["x0"] + lay["row_w"] + 12, axis_y)], fill=theme["bg"], width=4)
    white = theme.get("white") or (247, 244, 238)
    ink = theme["bg"]
    x = lay["x0"]
    for i, (lab, count) in enumerate(zip(labels, counts)):
        if _show(stage, 1) and lab:
            ll = _block_layout(draw, lab, lay["bar_w"] + 8, lay["label_band"] - 12, 36, 32, 0.7, 2, 2, role="body")
            paint_pair(draw, (x - 4, axis_y + 10, x + lay["bar_w"] + 4, axis_y + lay["label_band"] - 2), ll, theme["bg"], theme["gold"], valign="top")
        if show_bars:
            h = int(lay["chart_h"] * (count / max_c)) if max_c else 0
            h = max(h, 8 if count > 0 else 4)
            top_y = axis_y - h
            lit = i in marked
            fill = theme["gold"] if lit else white
            draw.rounded_rectangle([x, top_y, x + lay["bar_w"], axis_y - 2], radius=14, fill=fill)
            count_txt = str(int(count)) if float(count).is_integer() else str(count)
            cf = fit_font(draw, count_txt, 46, lay["bar_w"], True, 28, 1, role="body")
            _center(draw, (x, top_y - lay["count_band"], x + lay["bar_w"], top_y - 4), count_txt, cf, theme["gold"] if lit else theme["bg"], role="body")
        else:
            draw.rounded_rectangle([x + 8, axis_y - 10, x + lay["bar_w"] - 8, axis_y - 2], radius=6, fill=ink)
        x += lay["bar_w"] + lay["gap"]
    _footer(draw, frame, footer, theme, stage)


def render_balance_line_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    tag = _pair_tag_text({"en": "BALANCE", "zh": "平衡", "zh_hk": "平衡"}, code, second, "BALANCE")
    _tag(draw, frame, tag, theme)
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
    has_labels = any(labels)
    dual_labels = any(_split_pair(l)[1] for l in labels)
    lay = balance_layout(frame, footer, has_labels, dual_labels)
    lo = min(min(nums), mean)
    hi = max(max(nums), mean)
    span = hi - lo if hi > lo else 1.0
    pad = span * 0.12
    lo_s, hi_s = lo - pad, hi + pad
    span_s = hi_s - lo_s if hi_s > lo_s else 1.0
    x_left, x_right = lay["x_left"], lay["x_right"]

    def x_at(val: float) -> int:
        return int(x_left + (val - lo_s) / span_s * (x_right - x_left))

    xs = sorted(x_at(v) for v in nums)
    min_gap = min([b - a for a, b in zip(xs, xs[1:]) if b - a > 0] or [400])
    chip_w = int(max(100, min(lay["chip_max"], min_gap - 14)))
    chip_h = 96 if chip_w >= 120 else 84
    lab_w = int(max(chip_w + 8, min(chip_w + 60, min_gap - 10)))
    # Portrait pull labels are equation lines. Side-by-side panels cannot hold
    # them at the body floor, so reserve two full-width panels and lift the line.
    panel_h = 108
    panel_gap = 12
    stack_h = panel_h * 2 + panel_gap
    panel_top = frame.box_y + frame.box_h - lay["foot"] - stack_h - 10
    plot_bottom = min(lay["bottom"], panel_top - 16)
    line_y = max(lay["top"] + lay["label_band"] + chip_h + 26, lay["top"] + (plot_bottom - lay["top"]) // 2)
    white = theme.get("white") or (247, 244, 238)
    draw.line([(x_left - 12, line_y), (x_right + 12, line_y)], fill=theme["bg"], width=5)
    if _show(stage, 1):
        for i, (val, num) in enumerate(zip(cells, nums)):
            cx = x_at(num)
            lab = labels[i] if i < len(labels) else ""
            if lab:
                ll = _block_layout(draw, lab, lab_w, lay["label_band"] - 6, 32, 28, 0.72, 2, 2, role="caption")
                paint_pair(draw, (cx - lab_w // 2, line_y - chip_h - 12 - lay["label_band"], cx + lab_w // 2, line_y - chip_h - 12), ll, theme["bg"], theme["gold"])
            box = (cx - chip_w // 2, line_y - chip_h - 6, cx + chip_w // 2, line_y - 6)
            draw.rounded_rectangle(box, radius=16, fill=white)
            vl = _block_layout(draw, val, chip_w - 16, chip_h - 12, 46, 28, 0.6, 2, role="body")
            paint_pair(draw, (box[0] + 6, box[1] + 4, box[2] - 6, box[3] - 4), vl, theme["navy"], theme["muted"])
            if _show(stage, 2) and mean is not None and abs(num - mean) < 1e-9:
                continue
            draw.line([(cx, line_y), (cx, line_y + 14)], fill=theme["bg"], width=4)
            draw.ellipse([cx - 7, line_y + 10, cx + 7, line_y + 24], fill=theme["bg"])
    if _show(stage, 2):
        mx = x_at(mean)
        tip = line_y + 4
        base = tip + 32
        draw.polygon([(mx, tip), (mx - 26, base), (mx + 26, base)], fill=theme["gold"])
        mean_txt = _fmt_pull(mean)
        mean_lab = {"en": f"mean = {mean_txt}", "zh": f"平均数 = {mean_txt}", "zh_hk": f"平均數 = {mean_txt}"}.get(code, f"mean = {mean_txt}")
        if second and second != code:
            other = {"en": f"mean = {mean_txt}", "zh": f"平均数 = {mean_txt}", "zh_hk": f"平均數 = {mean_txt}"}.get(second)
            if other and other != mean_lab:
                mean_lab = f"{mean_lab}\n{other}"
        ml = _block_layout(draw, mean_lab, 280, 88, 32, 28, 0.72, 2, 2, role="caption")
        paint_pair(draw, (min(mx + 36, frame.inner_r - 280), line_y + 36, frame.inner_r, line_y + 124), ml, theme["gold"], theme["bg"], align="left", valign="top")
    if _show(stage, 3):
        for num, d in zip(nums, balance_deviations(beat)):
            cx = x_at(num)
            if d == 0:
                dtxt = "0"
            elif d > 0:
                dtxt = f"+{_fmt_pull(d)}"
            else:
                dtxt = f"−{_fmt_pull(-d)}"
            df = fit_font(draw, dtxt, 32, max(80, min_gap - 10), True, 28, 1, role="caption")
            _center(draw, (cx - 64, line_y + 42, cx + 64, line_y + 84), dtxt, df, theme["gold"], role="caption")
        left_pull, right_pull = balance_pulls(beat)
        left = field2(beat, "left", code, second)
        right = field2(beat, "right", code, second)
        if not left:
            lp = _fmt_pull(left_pull)
            left = {"en": f"{lp} below", "zh": f"偏低 {lp}", "zh_hk": f"偏低 {lp}"}.get(code, f"{lp} below")
            if second and second != code:
                other = {"en": f"{lp} below", "zh": f"偏低 {lp}", "zh_hk": f"偏低 {lp}"}.get(second)
                if other and other != left:
                    left = f"{left}\n{other}"
        if not right:
            rp = _fmt_pull(right_pull)
            right = {"en": f"{rp} above", "zh": f"偏高 {rp}", "zh_hk": f"偏高 {rp}"}.get(code, f"{rp} above")
            if second and second != code:
                other = {"en": f"{rp} above", "zh": f"偏高 {rp}", "zh_hk": f"偏高 {rp}"}.get(second)
                if other and other != right:
                    right = f"{right}\n{other}"
        inset = lay["panel_inset"]
        left_box = (inset, panel_top, int(W) - inset, panel_top + panel_h)
        right_box = (inset, panel_top + panel_h + panel_gap, int(W) - inset, panel_top + stack_h)
        draw.rounded_rectangle(left_box, radius=16, fill=theme["gold"])
        draw.rounded_rectangle(right_box, radius=16, fill=theme["gold"])
        lw = left_box[2] - left_box[0] - 32
        pl, _h = _shared_layouts(draw, [left, right], lw, panel_h - 14, 36, 28, 0.66, 2, 2, role="body")
        paint_pair(draw, (left_box[0] + 16, left_box[1], left_box[2] - 16, left_box[3]), pl[0], theme["navy"], theme["navy"])
        paint_pair(draw, (right_box[0] + 16, right_box[1], right_box[2] - 16, right_box[3]), pl[1], theme["navy"], theme["navy"])
    _footer(draw, frame, footer, theme, stage)


def render_box_line_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    fences = box_fences(beat)
    if fences == "bad":
        fences = None
    table = _BOX_FENCE_TAG if fences else _BOX_TAG
    tag = field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        tag = _pair_tag_text(table, code, second, table["en"])
    _tag(draw, frame, tag, theme)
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
            span_text = f"1.5 × {_box_fmt(q3 - q1)} = {_box_fmt(1.5 * (q3 - q1))}"
        else:
            span_text = f"Q3 − Q1 = {_box_fmt(q3 - q1)}"
    order = sorted(range(len(nums)), key=lambda i: (nums[i], i))
    s_nums = [nums[i] for i in order]
    s_cells = [cells[i] for i in order]
    use_break = str(beat.get("break") or "").strip().lower() in ("last", "top", "high") and len(s_nums) >= 3
    white = theme.get("white") or "#FFFFFF"
    xs_lay = box_line_x(frame, use_break)
    x_left, x_right = xs_lay["x_left"], xs_lay["x_right"]
    main = s_nums[:-1] if use_break else s_nums
    lo, hi = min(main), max(main)
    if fences:
        lo = min(lo, fences[0])
        hi = max(hi, fences[1])
    span = (hi - lo) or max(1.0, abs(hi) * 0.2)
    pad = span * 0.06
    lo_s, hi_s = lo - pad, hi + pad
    main_right = xs_lay["main_right"]
    far_x = xs_lay["far_x"]

    def x_at(v: float) -> float:
        if use_break and v > hi:
            return far_x
        return x_left + (v - lo_s) / (hi_s - lo_s) * (main_right - x_left)

    xs = [x_at(v) for v in s_nums]
    brk_x0, brk_x1 = main_right + 36, far_x - 50
    foot = footer_band(footer, default=20)
    span_lines = 2 if "\n" in span_text else 1
    q_band = 72
    box_half = 78
    num_band = 68
    stagger = False
    floor_w = 0
    for cell in s_cells:
        floor_w = max(floor_w, int(mixed_length(draw, cell, readable_floor("body"), True) + 16))
    if fences:
        _g = [b - a for a, b in zip(xs, xs[1:]) if b - a > 0]
        if _g and min(_g) < max(90, floor_w):
            stagger = True
            num_band = 108
    bracket = 30
    span_band = 56 * span_lines + 8
    block = q_band + 2 * box_half + 14 + num_band + bracket + span_band
    top_limit = frame.header_bottom + 8
    bottom_limit = frame.box_y + frame.box_h - foot
    spare = max(0, (bottom_limit - top_limit) - block)
    top = top_limit + spare // 2
    line_y = top + q_band + box_half
    axis_fill = _blend(theme["navy"], white, 0.45)
    if use_break:
        draw.line([(x_left - 24, line_y), (brk_x0, line_y)], fill=axis_fill, width=3)
        draw.line([(brk_x1, line_y), (x_right + 16, line_y)], fill=axis_fill, width=3)
    else:
        draw.line([(x_left - 24, line_y), (x_right + 24, line_y)], fill=axis_fill, width=3)
    gold = theme["gold"]
    lit2 = _show(stage, 2)
    lit3 = _show(stage, 3)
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
        inside = [x for i, x in enumerate(xs) if i not in outside] or xs
        wx0, wx1 = inside[0], inside[-1]
        draw.line([(wx0, line_y), (xq1, line_y)], fill=white, width=6)
        draw.line([(xq3, line_y), (wx1, line_y)], fill=white, width=6)
        for wx in (wx0, wx1):
            draw.line([(wx, line_y - 34), (wx, line_y + 34)], fill=white, width=6)
        draw.rounded_rectangle(
            [xq1, line_y - box_half, xq3, line_y + box_half],
            radius=14, fill=_blend(theme["navy"], white, 0.16), outline=gold, width=6,
        )
        if med is not None and q1 <= med <= q3:
            mx = x_at(med)
            draw.line([(mx, line_y - box_half + 6), (mx, line_y + box_half - 6)], fill=white, width=5)
    if use_break:
        draw.rectangle([brk_x0 + 8, line_y - 10, brk_x1 - 8, line_y + 10], fill=theme["navy"])
        for cxb in (brk_x0 + 14, brk_x1 - 14):
            draw.line([(cxb - 10, line_y + 18), (cxb + 10, line_y - 18)], fill=gold, width=5)
    gaps = [b - a for a, b in zip(xs, xs[1:]) if b - a > 0]
    if stagger:
        gaps = [b - a for a, b in zip(xs, xs[2:]) if b - a > 0]
    min_gap = min(gaps or [400])
    num_w = int(max(70, min(200, max(min_gap - 10, floor_w))))
    longest = max(s_cells, key=len)
    nf = fit_font(draw, longest, 40, num_w, True, 28, 1, role="body")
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
        nyy = ny0 + (40 if stagger and i % 2 else 0)
        _center(draw, (x - num_w / 2, nyy, x + num_w / 2, nyy + (60 if stagger else num_band)), cell, nf, gold if (is_q or is_out) else white, role="body")
    if fences and lit2:
        ff = fit_font(draw, _box_fmt(fences[1]), 36, 180, True, 28, 1, role="body")
        for fv, fx in ((fences[0], xf0), (fences[1], xf1)):
            _center(draw, (fx - 90, top, fx + 90, top + q_band - 10), _box_fmt(fv), ff, _blend(gold, theme["navy"], 0.15), role="body")
    if q_on:
        qf = fit_font(draw, f"Q3 = {_box_fmt(q3)}", 36, 240, True, 28, 1, role="body")
        half = xs_lay["q_label_half"]
        for name, val, qx in (("Q1", q1, xq1), ("Q3", q3, xq3)):
            if not any(abs(val - v) < 1e-9 for v in s_nums):
                draw.ellipse([qx - 9, line_y - 9, qx + 9, line_y + 9], fill=gold)
            lab = f"{name} = {_box_fmt(val)}"
            _center(draw, (qx - half, top, qx + half, top + q_band - 10), lab, qf, gold, role="body")
            draw.line([(qx, top + q_band - 8), (qx, line_y - box_half - 2)], fill=gold, width=3)
    if (lit2 if fences else lit3):
        by = ny0 + num_band + 4
        tick = 18
        bx0, bx1 = (xq3, xf1) if fences else (xq1, xq3)
        draw.line([(bx0, by), (bx0, by + tick)], fill=white, width=4)
        draw.line([(bx1, by), (bx1, by + tick)], fill=white, width=4)
        draw.line([(bx0, by + tick), (bx1, by + tick)], fill=white, width=4)
        mid = (bx0 + bx1) / 2
        tw = max(xs_lay["span_min_w"], int(bx1 - bx0) + 80)
        tx0 = max(frame.inner_l, min(frame.inner_r - tw, mid - tw / 2))
        sl = _block_layout(draw, span_text, tw, span_band, 40, 28, 0.66, 2, 2, role="caption")
        paint_pair(draw, (tx0, by + tick + 10, tx0 + tw, by + tick + 10 + span_band), sl, gold, theme["bg"])
    _footer(draw, frame, footer, theme, stage, fill=gold, sub=theme["bg"])


def render_dev_bars_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    p = dev_power(beat)
    if p not in (1, 2, 3, 4):
        p = 1
    tag = field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        tag = _pair_tag_text(_DEV_TAG[p], code, second, _DEV_TAG[p]["en"])
    _tag(draw, frame, tag, theme)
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
    dual_labels = any(_split_pair(l)[1] for l in labels)
    has_labels = any(labels)
    lay = dev_bars_layout(
        frame, footer, dual_labels=dual_labels, has_labels=has_labels,
        two_shops=bool(db), power=p,
    )
    if db:
        def _leg(stem: str, default: str) -> str:
            txt = field2(beat, stem, code, second) or default
            a, b = _split_pair(txt)
            return f"{a}  {b}" if b else a
        items = [(_leg("name_a", "A"), white), (_leg("name_b", "B"), b_fill)]
        x = frame.inner_r
        for txt, col in reversed(items):
            tw = mixed_length(draw, txt, 28, bold=True)
            x -= tw
            draw_mixed(draw, (x, frame.box_y + 16), txt, 28, theme["bg"], bold=True)
            x -= 36
            draw.rounded_rectangle([x, frame.box_y + 18, x + 24, frame.box_y + 42], radius=6, fill=col)
            x -= 28
    signed_first = p > 1 and str(beat.get("signed_first", "")).strip().lower() in ("1", "true", "yes", "on")
    top, bottom = lay["top"], lay["bottom"]
    mtxt = _dev_pair_text(_DEV_MEAN, code, second, "{} = " + _box_fmt(mean))
    mean_h = 128 if "\n" in mtxt else 56
    ml = _block_layout(draw, mtxt, frame.inner_r - frame.inner_l, mean_h, 32, 28, 0.8, 2, 2, role="caption")
    paint_pair(
        draw,
        (frame.inner_l, frame.header_bottom + 4, frame.inner_r, frame.header_bottom + 4 + mean_h),
        ml, gold, gold, align="left", valign="top",
    )
    top = max(top, frame.header_bottom + mean_h + 16)
    lab = lay["lab"]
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
            down = max(down, 0.22)
    if down <= 0:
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
    x_left, x_right = lay["x_left"], lay["x_right"]
    slot = (x_right - x_left) / n
    offs: tuple[float, ...]
    if db:
        bw = int(max(36, min(88, slot * 0.34)))
        offs = (-bw / 2 - 4, bw / 2 + 4)
    else:
        bw = int(max(44, min(120, slot * 0.5)))
        offs = (0.0,)
    centers = [x_left + slot * (i + 0.5) for i in range(n)]
    draw.line([(x_left - 16, zero_y), (x_right + 8, zero_y)], fill=gold, width=4)
    power_stage = p > 1 and (_show(stage, 2) or not signed_first)
    ghost = p > 1 and not signed_first and not _show(stage, 2)
    dots_only = p == 1 and not _show(stage, 2)
    lit = set(dev_marked(beat)) if _show(stage, 3) else set()
    longest = max([_dev_fmt(v, True) for v in all_d] + ([_dev_fmt(v) for v in all_f] if p > 1 else []), key=len)
    half_w = int(slot / 2 - 8)
    # Cube totals such as +216,000 need the slot, not slot-12, at the body floor.
    label_w = max(40, int(slot) - 4)
    stack_shop_nums = bool(db) and mixed_length(draw, longest, readable_floor("body"), True) > half_w
    nf = fit_font(draw, longest, 36 if not db else 30, label_w if stack_shop_nums else (half_w if db else label_w), True, 28, 1, role="body")
    pending = []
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
            lw = int(max(bw + 24, min(label_w, max(bw * 2, int(mixed_length(draw, txt, readable_floor("body"), True)) + 8))))
            if stack_shop_nums:
                hx0 = int(round(centers[i] - slot / 2 + 2))
                hx1 = hx0 + label_w
            elif db:
                hx0 = centers[i] + 4 if is_b else centers[i] - slot / 2 + 4
                hx1 = centers[i] + slot / 2 - 4 if is_b else centers[i] - 4
            else:
                hx0 = int(round(cx - lw / 2))
                hx1 = hx0 + lw
            if h >= 0:
                lift = 14 if abs(val) == 0 else 4
                pending.append(((hx0, y0 - lab - lift + 4, hx1, y0 - lift), txt, txt_fill))
            else:
                pending.append(((hx0, y1 + 4, hx1, y1 + lab), txt, txt_fill))
    for box_, txt, col in pending:
        _center(draw, box_, txt, nf, col, role="body")
    ly = bottom + 10
    for i, cx in enumerate(centers):
        if labels[i]:
            ll = _block_layout(draw, labels[i], int(slot - 12), lay["label_band"] - 6, 32, 28, 0.72, 2, 2, role="caption")
            paint_pair(draw, (cx - slot / 2 + 6, ly, cx + slot / 2 - 6, ly + lay["label_band"]), ll, theme["bg"], gold, valign="top")
        if lay["sub_band"]:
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
                sf = fit_font(draw, sub, 28, int(slot - 16), True, 22, 1, role="caption")
                _center(draw, (cx - slot / 2 + 8, ly + lay["label_band"], cx + slot / 2 - 8, ly + lay["label_band"] + lay["sub_band"]), sub, sf, muted, role="caption")
    _footer(draw, frame, footer, theme, stage, fill=gold, sub=theme["bg"])


def render_ratio_bars_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    st = 3 if stage in (None, 0) else max(1, min(3, int(stage)))
    tag = field2(beat, f"tag{st}", code, second) or field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        tag = _pair_tag_text(_RATIO_TAG[st], code, second, _RATIO_TAG[st]["en"])
    _tag(draw, frame, tag, theme)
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
    dual = any("\n" in l for l in labels)
    lay = ratio_bar_layout(n, frame, footer, dual)
    if not any(labels):
        # keep the reserved label band even when empty so bars stay pinned
        pass
    base = lay["base"]
    full = lay["full"]
    max_sd = max(sds) or 1.0
    draw.line([(frame.inner_l, base), (frame.inner_r, base)], fill=muted, width=3)
    big = 64 if n <= 2 else 52
    for i in range(n):
        x0 = lay["xs"][i]
        x1 = x0 + lay["bw"]
        cx = (x0 + x1) / 2
        hot = i in lit
        sd_txt = _box_fmt(sds[i]) + (f" {unit}" if unit else "")
        if not _show(stage, 2):
            h = max(8, full * sds[i] / max_sd)
            draw.rounded_rectangle([x0, base - h, x1, base], radius=12, fill=white)
            vf = fit_font(draw, sd_txt, 40, int(lay["slot"] * 0.9), True, 28, 1, role="body")
            _center(draw, (cx - lay["slot"] * 0.45, base - h - lay["val_band"], cx + lay["slot"] * 0.45, base - h - 6), sd_txt, vf, theme["bg"], role="body")
        else:
            slice_h = max(10, full * sds[i] / means[i])
            draw.rounded_rectangle([x0, base - full, x1, base], radius=12, fill=body)
            draw.rounded_rectangle([x0, base - full, x1, base - full + slice_h], radius=min(12, int(slice_h // 2)), fill=gold if hot else white)
            avg_txt = _RATIO_AVG.get(code, "average") + " " + _box_fmt(means[i])
            af = fit_font(draw, avg_txt, 36, int(lay["slot"] - 12), True, 28, 2, role="body")
            _center(draw, (cx - lay["slot"] * 0.48, base - full - lay["val_band"], cx + lay["slot"] * 0.48, base - full - 6), avg_txt, af, theme["bg"], role="body")
            if _show(stage, 3):
                pct = _ratio_pct(cvs[i])
                pf = fit_font(draw, pct, big, lay["bw"] - 12, True, readable_floor("number"), 1, role="number")
                mid = (base - full + slice_h + base) / 2
                _center(draw, (x0 + 4, mid - big * 0.7, x1 - 4, mid + big * 0.7), pct, pf, gold if hot else white, role="number")
            note = sd_txt
            if _show(stage, 3):
                note = f"{sd_txt}  {_box_fmt(sds[i])} / {_box_fmt(means[i])}"
            nf = fit_font(draw, note, 28, lay["note_w"], True, readable_floor("caption"), 2, role="caption")
            _center(draw, (cx - lay["slot"] * 0.45, base + 8, cx + lay["slot"] * 0.45, base + 8 + lay["note_band"] - 8), note, nf, gold if hot else theme["bg"], role="caption")
        if labels[i]:
            ll = _block_layout(draw, labels[i], int(lay["slot"] * 0.9), lay["label_band"] - 6, 34, 28, 0.7, 2, 2, role="caption")
            paint_pair(
                draw,
                (cx - lay["slot"] * 0.45, base + lay["note_band"] + 4, cx + lay["slot"] * 0.45, base + lay["note_band"] + lay["label_band"]),
                ll, theme["bg"], gold, valign="top",
            )
    _footer(draw, frame, footer, theme, stage, fill=gold, sub=theme["bg"])


def render_quad_ruler_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    st = 3 if stage in (None, 0) else max(1, min(3, int(stage)))
    tag = field2(beat, f"tag{st}", code, second) or field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        tag = _pair_tag_text(_QUAD_RULER_TAG[st], code, second, _QUAD_RULER_TAG[st]["en"])
    _tag(draw, frame, tag, theme)
    white = theme.get("white") or (247, 244, 238)
    gold = theme["gold"]
    muted = _blend(theme["navy"], white, 0.62)
    ink = theme["bg"]
    footer = field2(beat, "footer", code, second) or field2(beat, "note", code, second)
    r_val = quad_r_value(beat)
    lay = quad_ruler_layout(frame, footer, bilingual=bool(second))
    rail_y, rail_l, rail_r = lay["rail_y"], lay["rail_l"], lay["rail_r"]

    def rx(v: float) -> float:
        return rail_l + (rail_r - rail_l) * (v + 1) / 2

    draw.line([(rail_l, rail_y), (rail_r, rail_y)], fill=white, width=4)
    ticks = [-1.0, -0.5, 0.0, 0.5, 1.0]
    labels = ["−1", "−0.5", "0", "+0.5", "+1"]
    for tv, lab in zip(ticks, labels):
        xx = rx(tv)
        draw.line([(xx, rail_y - 10), (xx, rail_y + 10)], fill=white, width=3)
        tf = fit_font(draw, lab, 32, 100, True, 28, 1, role="caption")
        _center(draw, (xx - 50, rail_y + 14, xx + 50, rail_y + 50), lab, tf, white, role="caption")
    if _show(stage, 2):
        specs = [
            (-0.85, "neg", field2(beat, "left", code, second) or {"en": "Near −1", "zh": "接近−1", "zh_hk": "接近−1"}.get(code, "Near −1")),
            (0.0, "loose", field2(beat, "mid", code, second) or field2(beat, "center", code, second) or {"en": "Near 0", "zh": "接近0", "zh_hk": "接近0"}.get(code, "Near 0")),
            (0.85, "pos", field2(beat, "right", code, second) or {"en": "Near +1", "zh": "接近+1", "zh_hk": "接近+1"}.get(code, "Near +1")),
        ]
        box_w = lay["cloud_w"]
        for center, kind, caption in specs:
            cx = rx(center)
            x0 = max(frame.inner_l, min(frame.inner_r - box_w, cx - box_w / 2))
            x1 = x0 + box_w
            y0, y1 = lay["cloud_top"], lay["cloud_top"] + lay["cloud_h"]
            draw.rounded_rectangle([x0, y0, x1, y1], radius=14, outline=muted, width=2)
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
                draw.ellipse([px - 7, py - 7, px + 7, py + 7], fill=white, outline=ink, width=1)
            cap = caption if isinstance(caption, str) else str(caption)
            cf = fit_font(draw, cap, 30, box_w - 8, True, 28, 2, role="caption")
            _center(draw, (x0, y1 + 6, x1, rail_y - 48), cap, cf, gold, role="caption")
    if _show(stage, 3) and r_val is not None:
        rv = max(-1.0, min(1.0, float(r_val)))
        xx = rx(rv)
        draw.polygon([(xx, rail_y - 28), (xx - 12, rail_y - 8), (xx + 12, rail_y - 8)], fill=gold)
        draw.ellipse([xx - 8, rail_y - 8, xx + 8, rail_y + 8], fill=gold, outline=ink, width=2)
        if abs(rv) >= 0.995:
            lab = "+1.00" if rv > 0 else "−1.00"
        else:
            lab = f"{rv:+.2f}".replace("-", "−")
        lf = fit_font(draw, lab, 32, 140, True, 28, 1, role="body")
        chip_y1 = rail_y - 36
        chip_y0 = chip_y1 - 40
        _center(draw, (xx - 70, chip_y0, xx + 70, chip_y1), lab, lf, gold, role="body")
    _footer(draw, frame, footer, theme, stage, fill=gold, sub=theme["bg"])


def render_quad_scatter_portrait(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    frame = _panel_open(draw, y, theme)
    st = 3 if stage in (None, 0) else max(1, min(3, int(stage)))
    tag = field2(beat, f"tag{st}", code, second) or field2(beat, "tag", code, second)
    if tag:
        a, b = _split_pair(tag)
        tag = f"{a}  {b}" if b else a
    else:
        tag = _pair_tag_text(_QUAD_TAG[st], code, second, _QUAD_TAG[st]["en"])
    _tag(draw, frame, tag, theme)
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
    dual = any("\n" in (l or "") for l in labels) or ("\n" in (x_axis or "")) or ("\n" in (y_axis or ""))
    lay = quad_scatter_layout(frame, footer, y_axis=bool(y_axis), x_axis=bool(x_axis), dual=dual)
    plot_l, plot_t, plot_r, plot_b = lay["plot"]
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

    draw.line([(plot_l, plot_b), (plot_r, plot_b)], fill=muted, width=3)
    draw.line([(plot_l, plot_t), (plot_l, plot_b)], fill=muted, width=3)
    for xv in sorted({min(xs), max(xs), mx}):
        xx = px(xv)
        draw.line([(xx, plot_b - 8), (xx, plot_b)], fill=muted, width=2)
        t = _box_fmt(xv)
        tf = fit_font(draw, t, 28, 120, True, 28, 1, role="caption")
        _center(draw, (xx - 60, plot_b - 40, xx + 60, plot_b - 8), t, tf, white, role="caption")
    for yv in sorted({min(ys), max(ys), my}):
        yy = py(yv)
        draw.line([(plot_l, yy), (plot_l + 8, yy)], fill=muted, width=2)
        t = _box_fmt(yv)
        tf = fit_font(draw, t, 28, lay["left_pad"] - 24, True, 28, 1, role="caption")
        _center(draw, (frame.inner_l, yy - 20, plot_l - 8, yy + 20), t, tf, white, role="caption")
    if y_axis:
        yl = _block_layout(draw, y_axis, lay["left_pad"] - 20, 108, 32, 28, 0.7, 2, 2, role="caption")
        paint_pair(draw, (frame.inner_l, plot_t - 2, plot_l - 8, plot_t + 106), yl, white, gold, valign="top")
    if x_axis:
        xl = _block_layout(draw, x_axis, plot_r - plot_l, lay["axis_band"] - 6, 32, 28, 0.7, 2, 2, role="caption")
        paint_pair(draw, (plot_l, plot_b + 10, plot_r, plot_b + 10 + lay["axis_band"] - 6), xl, white, gold)
    if _show(stage, 2):
        cx, cy = px(mx), py(my)
        x = plot_l
        while x < plot_r:
            draw.line([(x, cy), (min(x + 14, plot_r), cy)], fill=gold, width=3)
            x += 22
        yy = plot_t
        while yy < plot_b:
            draw.line([(cx, yy), (cx, min(yy + 14, plot_b))], fill=gold, width=3)
            yy += 22
        mx_txt = _box_fmt(mx)
        my_txt = _box_fmt(my)
        mf = fit_font(draw, mx_txt, 28, 140, True, 28, 1, role="caption")
        _center(draw, (cx - 70, plot_b - 40, cx + 70, plot_b - 6), mx_txt, mf, gold, role="caption")
        _center(draw, (frame.inner_l, cy - 22, plot_l - 8, cy + 22), my_txt, mf, gold, role="caption")
        sign_sz = 52
        pads = 28
        quads = [
            (cx + pads, cy - pads - sign_sz, "+"),
            (cx - pads - sign_sz, cy - pads - sign_sz, "−"),
            (cx - pads - sign_sz, cy + pads, "+"),
            (cx + pads, cy + pads, "−"),
        ]
        sf = fit_font(draw, "+", sign_sz, sign_sz + 8, True, 28, 1, role="body")
        for qx, qy, s in quads:
            if qx < plot_l + 4 or qx + sign_sz > plot_r - 4 or qy < plot_t + 4 or qy + sign_sz > plot_b - 4:
                continue
            _center(draw, (qx, qy, qx + sign_sz, qy + sign_sz), s, sf, white, role="body")
    r = 12
    placed: list[tuple[float, float, float, float]] = []
    for i, (xv, yv) in enumerate(zip(xs, ys)):
        xx, yy = px(xv), py(yv)
        hot = i in lit
        fill = gold if hot else white
        draw.ellipse([xx - r, yy - r, xx + r, yy + r], fill=fill, outline=ink, width=2)
        lab = labels[i]
        lab_box = None
        if lab:
            lab_h = lay["lab_h"]
            lab_w = lay["lab_w"]
            ll = _block_layout(draw, lab, lab_w, lab_h, 30, 28, 0.7, 2, 2, role="caption")
            candidates = [
                (xx - lab_w / 2, yy - r - 8 - lab_h, xx + lab_w / 2, yy - r - 8),
                (xx - lab_w / 2, yy + r + 6, xx + lab_w / 2, yy + r + 6 + lab_h),
                (xx + r + 8, yy - lab_h / 2, xx + r + 8 + lab_w, yy + lab_h / 2),
                (xx - r - 8 - lab_w, yy - lab_h / 2, xx - r - 8, yy + lab_h / 2),
            ]
            for cand in candidates:
                x0, y0, x1, y1 = cand
                if x0 < plot_l or x1 > plot_r or y0 < plot_t or y1 > plot_b:
                    continue
                if any(not (x1 <= p[0] or x0 >= p[2] or y1 <= p[1] or y0 >= p[3]) for p in placed):
                    continue
                lab_box = (x0, y0, x1, y1)
                break
            if lab_box is None:
                lab_box = candidates[0]
            paint_pair(draw, lab_box, ll, gold if hot else white, gold)
            placed.append(lab_box)
        if _show(stage, 3) and prods:
            pt = _quad_fmt(prods[i])
            pf = fit_font(draw, pt, 28, 160, True, 28, 1, role="caption")
            tw, th = 160, 36
            candidates = [
                (xx - tw / 2, yy + r + 4, xx + tw / 2, yy + r + 4 + th),
                (xx - tw / 2, yy - r - 4 - th, xx + tw / 2, yy - r - 4),
            ]
            box = candidates[0]
            for cand in candidates:
                x0, y0, x1, y1 = cand
                if y0 < plot_t or y1 > plot_b:
                    continue
                if lab_box and not (x1 <= lab_box[0] or x0 >= lab_box[2] or y1 <= lab_box[1] or y0 >= lab_box[3]):
                    continue
                box = cand
                break
            x0 = max(plot_l + 2, min(plot_r - tw - 2, box[0]))
            _center(draw, (x0, box[1], x0 + tw, box[3]), pt, pf, gold if hot else white, role="caption")
            placed.append((x0, box[1], x0 + tw, box[3]))
    _footer(draw, frame, footer, theme, stage, fill=gold, sub=theme["bg"])
