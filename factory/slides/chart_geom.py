"""Portrait-aware chart geometry keyed off the active FrameSpec.

Landscape helpers return the historical 16:9 constants. Chart renderers keep
their landscape branches on those numbers so 16:9 pixels stay put. Portrait
helpers size margins, the plot box above the caption-safe floor, chip grids,
and footer bands from the 1080×1920 frame.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from mux import caption_safe_top
from slides.canvas import _content_bottom, _fill_h
from slides.spec import H, W, active_frame, frame_is_portrait


# Historical landscape constants. Portrait branches must not reuse these
# blindly; they exist so tests can lock 16:9 geometry.
LANDSCAPE_MARGIN = 64
LANDSCAPE_AXES_PADS = (96, 72, 18, 24)
LANDSCAPE_PAIR_BOX_CENTERS = (620, 1180)
LANDSCAPE_PAIR_BOX_AXIS_X = 150
LANDSCAPE_DEV_GUTTER = 268
LANDSCAPE_QUAD_LEFT_PAD_AXIS = 196
LANDSCAPE_QUAD_LEFT_PAD = 96
LANDSCAPE_BOX_LINE_INSET = 190
LANDSCAPE_BALANCE_INSET = 130
LANDSCAPE_RATIO_INSET = 100
LANDSCAPE_RULER_INSET = 140
LANDSCAPE_RULER_CLOUD_W = 240
LANDSCAPE_DAG_RADIUS = 96


@dataclass(frozen=True)
class ChartFrame:
    """Teaching panel for one chart card on the active frame."""

    portrait: bool
    width: int
    height: int
    box_y: int
    box_h: int
    panel: tuple[int, int, int, int]
    margin: int
    inner_l: int
    inner_r: int
    tag_x: int
    tag_y: int
    content_bottom: int
    caption_safe: int
    header_bottom: int


def chart_frame(y: int, min_h: int = 360) -> ChartFrame:
    """Panel under the title. Portrait keeps a taller plot above the caption floor."""
    portrait = frame_is_portrait()
    spec = active_frame()
    box_y = int(y) + 8
    box_h = _fill_h(box_y, min_h)
    margin = 48 if portrait else LANDSCAPE_MARGIN
    panel = (margin, box_y, int(W) - margin, box_y + box_h)
    inner_l = margin + (28 if portrait else 36)
    inner_r = int(W) - margin - (28 if portrait else 36)
    return ChartFrame(
        portrait=portrait,
        width=int(spec.width),
        height=int(spec.height),
        box_y=box_y,
        box_h=box_h,
        panel=panel,
        margin=margin,
        inner_l=inner_l,
        inner_r=inner_r,
        tag_x=margin + 44,
        tag_y=box_y + 16,
        content_bottom=int(_content_bottom()),
        caption_safe=int(caption_safe_top(int(H))),
        header_bottom=box_y + (64 if portrait else 56),
    )


def axes_pads() -> tuple[int, int, int, int]:
    """Left, bottom, top, right pads inside a schematic axes box."""
    if frame_is_portrait():
        return (112, 96, 28, 28)
    return LANDSCAPE_AXES_PADS


def footer_band(text: str | None, *, default: int = 28) -> int:
    """Reserved footer height. Portrait bilingual pairs need two readable lines."""
    if not text:
        return default
    dual = "\n" in str(text)
    if frame_is_portrait():
        return 128 if dual else 96
    return (112 if dual else 88) if text else default


def boxes_overlap(a: Sequence[float], b: Sequence[float], pad: int = 0) -> bool:
    """True when axis-aligned boxes share interior pixels."""
    ax0, ay0, ax1, ay1 = (int(v) for v in a)
    bx0, by0, bx1, by1 = (int(v) for v in b)
    return not (
        ax1 + pad <= bx0
        or bx1 + pad <= ax0
        or ay1 + pad <= by0
        or by1 + pad <= ay0
    )


def any_overlap(boxes: Iterable[Sequence[float] | None], pad: int = 0) -> bool:
    items = [box for box in boxes if box]
    for i, left in enumerate(items):
        for right in items[i + 1 :]:
            if boxes_overlap(left, right, pad=pad):
                return True
    return False


def pair_boxes(
    frame: ChartFrame,
    *,
    footer: str | None,
    gap: int = 18,
    top_pad: int = 52,
    foot_pad: int = 52,
    empty_foot: int = 16,
) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    """Two comparison panels. Portrait stacks them; landscape keeps side-by-side."""
    inner_top = frame.box_y + top_pad
    inner_bottom = frame.box_y + frame.box_h - (foot_pad if footer else empty_foot)
    if frame.portrait:
        mid = inner_top + max(80, (inner_bottom - inner_top - gap) // 2)
        left = (frame.inner_l, inner_top, frame.inner_r, mid)
        right = (frame.inner_l, mid + gap, frame.inner_r, inner_bottom)
        return left, right
    mid = LANDSCAPE_MARGIN + (int(W) - 2 * LANDSCAPE_MARGIN - gap) // 2
    left = (84, inner_top, mid, inner_bottom)
    right = (mid + gap, inner_top, int(W) - 84, inner_bottom)
    return left, right


def chip_grid(
    n: int,
    frame: ChartFrame,
    *,
    top: int,
    bottom: int,
    cols: int | None = None,
    gap_x: int = 16,
    gap_y: int = 16,
    max_chip_w: int = 420,
    max_chip_h: int = 220,
) -> list[tuple[int, int, int, int]]:
    """Chip boxes in 1–2 columns on portrait, one row on landscape."""
    n = max(0, int(n))
    if n <= 0:
        return []
    if cols is None:
        if frame.portrait:
            cols = 1 if n <= 3 else 2
        else:
            cols = n
    cols = max(1, min(int(cols), n))
    rows = (n + cols - 1) // cols
    avail_w = max(40, frame.inner_r - frame.inner_l)
    avail_h = max(40, int(bottom) - int(top))
    chip_w = min(max_chip_w, (avail_w - gap_x * (cols - 1)) // cols)
    chip_h = min(max_chip_h, (avail_h - gap_y * (rows - 1)) // rows)
    grid_w = cols * chip_w + (cols - 1) * gap_x
    grid_h = rows * chip_h + (rows - 1) * gap_y
    x0 = frame.inner_l + max(0, (avail_w - grid_w) // 2)
    y0 = int(top) + max(0, (avail_h - grid_h) // 2)
    boxes = []
    for i in range(n):
        r, c = divmod(i, cols)
        x = x0 + c * (chip_w + gap_x)
        y = y0 + r * (chip_h + gap_y)
        boxes.append((x, y, x + chip_w, y + chip_h))
    return boxes


def rank_chip_boxes(
    n: int,
    frame: ChartFrame,
    *,
    footer: str | None,
    span: bool,
    has_labels: bool,
) -> list[tuple[int, int, int, int]]:
    """Rank-line chips. Portrait wraps 4–6 values into two columns."""
    foot = footer_band(footer, default=28)
    span_h = (156 if frame.portrait else 120) if span else 0
    top = frame.header_bottom + (36 if frame.portrait else 16)
    bottom = frame.box_y + frame.box_h - foot - span_h
    if frame.portrait:
        cols = 1 if n <= 3 else 2
        return chip_grid(
            n, frame, top=top, bottom=bottom, cols=cols,
            gap_x=20, gap_y=28, max_chip_w=440, max_chip_h=200 if has_labels else 168,
        )
    # Landscape callers keep the historical one-row arithmetic in the renderer.
    return chip_grid(n, frame, top=top, bottom=bottom, cols=n)


def pair_box_layout(frame: ChartFrame, footer: str | None) -> dict[str, Any]:
    """Two boxplots on one scale. Portrait places both boxes inside 1080px."""
    bilingual = bool(footer) and "\n" in str(footer)
    top = frame.box_y + (72 if frame.portrait else 64)
    label_band = 56 if frame.portrait else 36
    foot_band = footer_band(footer, default=8) if footer else 8
    if not frame.portrait:
        foot_band = (78 if bilingual else 44) if footer else 8
    bottom = frame.box_y + frame.box_h - label_band - foot_band - 8
    if frame.portrait:
        ax = frame.inner_l + 112
        left_cx = frame.inner_l + (frame.inner_r - frame.inner_l) * 40 // 100
        right_cx = frame.inner_l + (frame.inner_r - frame.inner_l) * 76 // 100
        tick_x = frame.inner_l
        box_half = 48
    else:
        ax = LANDSCAPE_PAIR_BOX_AXIS_X
        left_cx, right_cx = LANDSCAPE_PAIR_BOX_CENTERS
        tick_x = 70
        box_half = 54
    return {
        "top": top,
        "bottom": bottom,
        "label_band": label_band,
        "foot_band": foot_band,
        "ax": ax,
        "left_cx": int(left_cx),
        "right_cx": int(right_cx),
        "tick_x": tick_x,
        "box_half": box_half,
        "crowd_top": top + 90,
    }


def freq_bar_layout(n: int, frame: ChartFrame, footer: str | None, dual_labels: bool) -> dict[str, Any]:
    foot = footer_band(footer, default=28)
    label_band = (140 if dual_labels else 104) if frame.portrait else (128 if dual_labels else 96)
    count_band = 64 if frame.portrait else 58
    top = frame.box_y + (72 if frame.portrait else 64)
    axis_y = frame.box_y + frame.box_h - foot - label_band
    gap = 20 if n <= 3 else 14
    if frame.portrait:
        max_w = frame.inner_r - frame.inner_l
        bar_w = max(64, (max_w - gap * (n - 1)) // max(n, 1))
        bar_w = min(bar_w, 280 if n <= 3 else 160)
    else:
        gap = 28 if n <= 3 else 18
        max_w = int(W) - 220
        bar_w = max(72, (max_w - gap * (n - 1)) // max(n, 1))
        bar_w = min(bar_w, 380 if n <= 3 else 320)
    row_w = n * bar_w + (n - 1) * gap
    x0 = (int(W) - row_w) // 2
    return {
        "foot": foot,
        "label_band": label_band,
        "count_band": count_band,
        "top": top,
        "axis_y": axis_y,
        "gap": gap,
        "bar_w": bar_w,
        "row_w": row_w,
        "x0": x0,
        "chart_h": max(40, axis_y - top - count_band),
    }


def ratio_bar_layout(n: int, frame: ChartFrame, footer: str | None, dual_labels: bool) -> dict[str, Any]:
    """Portrait stacks the SD note under each bar instead of beside it."""
    foot = footer_band(footer, default=16)
    label_band = (128 if dual_labels else 96) if frame.portrait else (120 if dual_labels else 88)
    val_band = 68 if frame.portrait else 60
    note_band = 88 if frame.portrait else 0
    top = frame.box_y + (74 if frame.portrait else 66)
    base = frame.box_y + frame.box_h - foot - label_band - note_band - 14
    full = max(140, base - top - val_band)
    if frame.portrait:
        slot = (frame.inner_r - frame.inner_l) / max(n, 1)
        # Portrait percents stay on the number floor (72), so bars keep ~184px.
        bw = int(max(120, min(220, slot - 24)))
        xs: list[float] | list[int] = [int(frame.inner_l + slot * i + (slot - bw) / 2) for i in range(n)]
        note_w = int(slot - 16)
    else:
        slot = (int(W) - 200) / max(n, 1)
        bw = int(max(120, min(300, slot * 0.34)))
        xs = [100 + slot * i + max(40, slot * 0.16) for i in range(n)]
        note_w = int(slot - (xs[0] - 100) - bw - 48) if n else 40
    return {
        "foot": foot,
        "label_band": label_band,
        "val_band": val_band,
        "note_band": note_band,
        "top": top,
        "base": base,
        "full": full,
        "slot": slot,
        "bw": bw,
        "xs": xs,
        "note_w": max(40, note_w),
        "stack_notes": frame.portrait,
    }


def quad_scatter_layout(frame: ChartFrame, footer: str | None, *, y_axis: bool, x_axis: bool, dual: bool) -> dict[str, Any]:
    foot = footer_band(footer, default=16)
    axis_band = (108 if dual else 96) if (frame.portrait and x_axis) else (88 if x_axis else 28)
    if frame.portrait:
        left_pad = 168 if y_axis else 88
        plot_l = frame.margin + left_pad
        plot_r = frame.inner_r - 8
        plot_t = frame.header_bottom + 12
        plot_b = frame.box_y + frame.box_h - foot - axis_band - 8
        lab_w = 148
        lab_h = 88 if dual else 56
    else:
        left_pad = LANDSCAPE_QUAD_LEFT_PAD_AXIS if y_axis else LANDSCAPE_QUAD_LEFT_PAD
        plot_l = 64 + left_pad
        plot_r = int(W) - 96
        plot_t = frame.box_y + 70
        plot_b = frame.box_y + frame.box_h - foot - axis_band - 8
        lab_w = 168
        lab_h = 96 if dual else 64
    return {
        "foot": foot,
        "axis_band": axis_band,
        "left_pad": left_pad,
        "plot": (plot_l, plot_t, plot_r, plot_b),
        "lab_w": lab_w,
        "lab_h": lab_h,
    }


def quad_ruler_layout(frame: ChartFrame, footer: str | None, bilingual: bool) -> dict[str, Any]:
    foot = footer_band(footer, default=20)
    if frame.portrait:
        rail_y = frame.box_y + frame.box_h - foot - 64
        rail_l, rail_r = frame.inner_l + 24, frame.inner_r - 24
        cloud_top = frame.header_bottom + 8
        cap_band = 108 if bilingual else 72
        cloud_bot = rail_y - cap_band - 36
        cloud_h = max(140, cloud_bot - cloud_top)
        cloud_w = min(280, (rail_r - rail_l - 32) // 3)
    else:
        rail_y = frame.box_y + frame.box_h - foot - 56
        rail_l, rail_r = LANDSCAPE_RULER_INSET, int(W) - LANDSCAPE_RULER_INSET
        cloud_top = frame.box_y + 78
        cap_band = 96 if bilingual else 64
        cloud_bot = rail_y - cap_band
        cloud_h = max(110, cloud_bot - cloud_top)
        cloud_w = LANDSCAPE_RULER_CLOUD_W
    return {
        "foot": foot,
        "rail_y": rail_y,
        "rail_l": rail_l,
        "rail_r": rail_r,
        "cloud_top": cloud_top,
        "cloud_bot": cloud_bot,
        "cloud_h": cloud_h,
        "cloud_w": cloud_w,
        "cap_band": cap_band,
        "pin_above": 78 if frame.portrait else 70,
    }


def dag_radius(frame: ChartFrame) -> int:
    return 92 if frame.portrait else LANDSCAPE_DAG_RADIUS


def dag_plot(frame: ChartFrame, footer: str | None) -> tuple[int, int, int, int]:
    role_h = footer_band(footer, default=24) if footer else 24
    if frame.portrait:
        return (
            frame.inner_l + 12,
            frame.header_bottom + 8,
            frame.inner_r - 12,
            frame.box_y + frame.box_h - role_h - 16,
        )
    return (120, frame.box_y + 70, int(W) - 120, frame.box_y + frame.box_h - 70)


def turns_boxes(n: int, frame: ChartFrame, footer: str | None) -> list[tuple[int, int, int, int]]:
    foot = footer_band(footer, default=20)
    top = frame.header_bottom + 24
    bottom = frame.box_y + frame.box_h - foot - 16
    if frame.portrait:
        cols = 1 if n <= 3 else 2
        return chip_grid(
            n, frame, top=top, bottom=bottom, cols=cols,
            gap_x=20, gap_y=20, max_chip_w=420, max_chip_h=140,
        )
    gap = 28
    chip_w = min(280, (int(W) - 220 - gap * (n - 1)) // max(n, 1))
    row_w = n * chip_w + (n - 1) * gap
    x = (int(W) - row_w) // 2
    cy = frame.box_y + frame.box_h // 2 - 10
    boxes = []
    for _i in range(n):
        boxes.append((x, cy - 70, x + chip_w, cy + 70))
        x += chip_w + gap
    return boxes


def coin_layout(frame: ChartFrame, footer: str | None) -> dict[str, Any]:
    foot = footer_band(footer, default=20)
    if frame.portrait:
        d = 240
        gap = 48
        cy = frame.box_y + (frame.box_h - foot) // 2
        total = d * 2 + gap
        x = (int(W) - total) // 2
        return {"d": d, "gap": gap, "cy": cy, "x": x, "stack": False, "foot": foot}
    d = 280
    gap = 80
    x = (int(W) - (d * 2 + gap)) // 2
    cy = frame.box_y + frame.box_h // 2 - 16
    return {"d": d, "gap": gap, "cy": cy, "x": x, "stack": False, "foot": foot}


def balance_layout(frame: ChartFrame, footer: str | None, has_labels: bool, dual_labels: bool) -> dict[str, Any]:
    foot = footer_band(footer, default=28)
    pull_band = 140 if frame.portrait else 124
    top = frame.box_y + (68 if frame.portrait else 58)
    bottom = frame.box_y + frame.box_h - foot - pull_band
    label_band = ((128 if dual_labels else 96) if has_labels else 0) if frame.portrait else ((120 if dual_labels else 88) if has_labels else 0)
    if frame.portrait:
        x_left, x_right = frame.inner_l + 16, frame.inner_r - 16
        chip_max = 148
    else:
        x_left, x_right = LANDSCAPE_BALANCE_INSET, int(W) - LANDSCAPE_BALANCE_INSET
        chip_max = 156
    return {
        "foot": foot,
        "pull_band": pull_band,
        "top": top,
        "bottom": bottom,
        "label_band": label_band,
        "x_left": x_left,
        "x_right": x_right,
        "chip_max": chip_max,
        "panel_inset": frame.inner_l if frame.portrait else 100,
    }


def box_line_x(frame: ChartFrame, use_break: bool) -> dict[str, Any]:
    if frame.portrait:
        x_left = frame.inner_l + 36
        x_right = frame.inner_r - 24
        inset_break = 180
    else:
        x_left, x_right = LANDSCAPE_BOX_LINE_INSET, int(W) - LANDSCAPE_BOX_LINE_INSET
        inset_break = 260
    main_right = x_right - inset_break if use_break else x_right
    far_x = x_right - 40
    return {
        "x_left": x_left,
        "x_right": x_right,
        "main_right": main_right,
        "far_x": far_x,
        "q_label_half": 120 if frame.portrait else 150,
        "span_min_w": 360 if frame.portrait else 520,
    }


def dev_bars_layout(frame: ChartFrame, footer: str | None, *, dual_labels: bool, has_labels: bool, two_shops: bool, power: int) -> dict[str, Any]:
    foot = footer_band(footer, default=20)
    label_band = ((124 if dual_labels else 96) if has_labels else 0) if frame.portrait else ((116 if dual_labels else 88) if has_labels else 0)
    sub_band = 0 if two_shops else (52 if frame.portrait else 44)
    lab = 92 if two_shops and frame.portrait else (84 if two_shops else (56 if frame.portrait else 48))
    top = frame.box_y + (68 if frame.portrait else 58)
    bottom = frame.box_y + frame.box_h - foot - label_band - sub_band - 10
    if frame.portrait:
        # Mean sits above the plot so cube labels such as +39,304 keep a full slot.
        gut = 28
        x_left = frame.inner_l + gut
        x_right = frame.inner_r - 8
        mean_x = frame.inner_l
    else:
        gut = LANDSCAPE_DEV_GUTTER
        x_left, x_right = 100 + gut, int(W) - 110
        mean_x = 96
    return {
        "foot": foot,
        "label_band": label_band,
        "sub_band": sub_band,
        "lab": lab,
        "top": top,
        "bottom": bottom,
        "gut": gut,
        "x_left": x_left,
        "x_right": x_right,
        "mean_x": mean_x,
        "power": power,
    }


def plot_box_for(kind: str, frame: ChartFrame, footer: str | None = None) -> tuple[int, int, int, int]:
    """Representative plot box used by portrait layout tests."""
    foot = footer_band(footer, default=28)
    top = frame.header_bottom + 8
    bottom = frame.box_y + frame.box_h - foot - 8
    if kind == "quad_scatter":
        lay = quad_scatter_layout(frame, footer, y_axis=True, x_axis=True, dual=bool(footer and "\n" in footer))
        return lay["plot"]
    if kind == "quad_ruler":
        lay = quad_ruler_layout(frame, footer, bilingual=bool(footer and "\n" in str(footer)))
        return (lay["rail_l"], lay["cloud_top"], lay["rail_r"], lay["rail_y"])
    if kind == "schematic_chart":
        pads = axes_pads()
        return (
            frame.inner_l + pads[0],
            top + pads[2],
            frame.inner_r - pads[3],
            bottom - pads[1],
        )
    return (frame.inner_l, top, frame.inner_r, bottom)
