"""Canvas creation, chrome, palette helpers, and theme fonts."""

from __future__ import annotations

import os

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from PIL import (
    Image,
    ImageColor,
    ImageDraw,
)
from glyphs import (
    is_cjk,
    sanitize,
)
from langs import field_native
from paths import (
    active_font_overrides,
    reset_font_overrides,
    set_font_overrides,
)
from mux import caption_safe_top

from slides.spec import (
    CONTENT_BOTTOM,
    H,
    LIVE_DUAL as DUAL,
    LIVE_SCALE as SCALE,
    W,
    _FOCUS,
    _SLIDE_CLEAR_CAPTION,
    frame_is_portrait,
    readable_floor,
)
from slides.typography import (
    _line_factor,
    _split_pair,
    draw_mixed,
    fit_font,
    fitted_pair_layout,
    font_covers,
    font_for,
    font_for_char,
    measure_pair,
    mixed_length,
    paint_pair,
    wrap,
)


KICKER_I18N = {
    "CONCEPT": {"zh": "概念", "zh_hk": "概念"},
    "DEFINITION": {"zh": "定义", "zh_hk": "定義"},
    "EXAMPLE": {"zh": "例子", "zh_hk": "例子"},
    "TAKEAWAY": {"zh": "要点", "zh_hk": "要點"},
    "PREDICT": {"zh": "预测", "zh_hk": "預測"},
    "RULE": {"zh": "规则", "zh_hk": "規則"},
    "FORMULA": {"zh": "公式", "zh_hk": "公式"},
    "OPEN": {"zh": "开场", "zh_hk": "開場"},
    "CLOSE": {"zh": "收束", "zh_hk": "收束"},
    "FACT": {"zh": "数据", "zh_hk": "數據"},
    "MECHANISM": {"zh": "机制", "zh_hk": "機制"},
    "COMPARE": {"zh": "比较", "zh_hk": "比較"},
    "BUSINESS": {"zh": "企业", "zh_hk": "企業"},
}


def resolve_kicker(beat: dict[str, Any], code: str) -> str:
    raw = field_native(beat, "kicker", code) or beat.get("kicker") or ""
    raw = sanitize(raw or "")
    if raw in KICKER_I18N:
        return KICKER_I18N[raw].get(code, raw)
    return raw


def new_canvas(theme: dict[str, Any]) -> tuple[Image.Image, Any]:
    img = Image.new("RGB", (int(W), int(H)), theme["bg"])
    draw = ImageDraw.Draw(img)
    if theme.get("blobs"):
        if frame_is_portrait():
            draw.ellipse([-80, int(H) - 500, 420, int(H) + 80], fill=theme["wash"])
            draw.ellipse([int(W) - 440, -180, int(W) + 180, 460], fill=theme["wash2"])
        else:
            draw.ellipse([-80, 720, 420, 1220], fill=theme["wash"])
            draw.ellipse([1480, -180, 2100, 460], fill=theme["wash2"])
    if theme.get("corner"):
        draw.polygon([(int(W) - 220, 0), (int(W), 0), (int(W), 220)], fill=theme["gold"])
    draw.rectangle([0, 0, 18, int(H)], fill=theme["navy"])
    draw.rectangle([int(W) - 18, 0, int(W), int(H)], fill=theme["navy"])
    setattr(draw, "_vf_img", img)  # noqa: B010 — runtime attach; ImageDraw stubs omit _vf_img
    return img, draw


def draw_kicker(draw: Any, kicker: str, theme: dict[str, Any]) -> None:
    if not kicker:
        return
    label = kicker.upper() if kicker.isascii() else kicker
    size = 22 if len(label) > 18 else int(SCALE["kicker"])
    tw = mixed_length(draw, label, size, bold=True)
    left, top, h = 64, 40, 56
    dot, gap, pad_l, pad_r = 18, 12, 16, 22
    text_x = left + pad_l + dot + gap
    right = min(int(W) - 80, text_x + tw + pad_r)
    draw.rounded_rectangle([left, top, right, top + h], radius=h // 2, fill=theme["navy"])
    cy = top + h / 2
    draw.ellipse([left + pad_l, cy - dot / 2, left + pad_l + dot, cy + dot / 2], fill=theme["gold"])
    draw_mixed(draw, (text_x, top + 14), label, size, theme["bg"], bold=True)


def draw_footer(draw: Any, title: str, index: int, n: int, theme: dict[str, Any]) -> None:
    label = sanitize(title or "")
    gap, r = 18, 8
    total = n * (2 * r) + max(0, n - 1) * gap
    dots_left = int(W) - 64 - total
    y_dots = int(H) - 118
    text_y = int(H) - 128
    # A 9:16 try card can ask to keep the lesson footer above the caption pill.
    # Two caption lines start higher than the usual footer, so the label and
    # the progress dots move up together and stay clear of that pill.
    if frame_is_portrait() and _SLIDE_CLEAR_CAPTION.get():
        cap_top = caption_safe_top(int(H), size=42, lines=2)
        size_guess = int(SCALE["footer"])
        text_y = cap_top - 18 - (size_guess + 8)
        y_dots = text_y + 10
    max_w = max(200, dots_left - 80)
    size = int(SCALE["footer"])
    while size >= 16 and mixed_length(draw, label, size, False) > max_w:
        size -= 1
    if mixed_length(draw, label, size, False) > max_w:
        while label and mixed_length(draw, label + "…", size, False) > max_w:
            label = label[:-1]
        label = (label + "…") if label else ""
    if label:
        draw_mixed(draw, (64, text_y), label, size, theme["muted"], bold=False)
    x = dots_left
    for i in range(1, n + 1):
        box = [x, y_dots - r, x + 2 * r, y_dots + r]
        if i == index:
            draw.ellipse(box, fill=theme["gold"])
        else:
            draw.ellipse(box, outline=theme["muted"], width=2)
        x += 2 * r + gap


def _title_fits_lines(draw: Any, text: str, cap: int, max_w: int, bold: bool, role: str, max_lines: int) -> bool:
    """True when some size at or above the floor wraps within max_lines."""
    floor = readable_floor(role)
    size = max(12, int(cap))
    while size >= floor:
        font = font_for(text, size, bold=bold)
        lines = wrap(draw, text, font, max_w, bold=bold) or [sanitize(text)]
        widest = max((mixed_length(draw, ln, size, bold) for ln in lines), default=0)
        if widest <= max_w and len(lines) <= max_lines:
            return True
        size -= 2
    return False


def _title_max_lines(draw: Any = None, text: str = "", cap: int = 0, max_w: int = 0, bold: bool = True, role: str = "title") -> int:
    """Portrait titles prefer 3 lines and may use 4. Landscape titles stay at 2."""
    if not frame_is_portrait():
        return 2
    if draw is None or not text:
        return 3
    cap_size = max(12, int(cap))
    cap_font = font_for(text, cap_size, bold=bold)
    cap_lines = wrap(draw, text, cap_font, max_w, bold=bold) or [sanitize(text)]
    if len(cap_lines) <= 3 and max((mixed_length(draw, ln, cap_size, bold) for ln in cap_lines), default=0) <= max_w:
        return 3
    if _title_fits_lines(draw, text, cap, max_w, bold, role, 3):
        return 3
    return 4


def _fit_title_lines(draw: Any, text: str, cap: int, max_w: int, bold: bool, role: str, max_lines: int = 2) -> tuple[int, list[str]]:
    """Fit a title at or above its floor. Wrap before shrinking under the floor."""
    floor = readable_floor(role)
    font = fit_font(draw, text, cap, max_w, bold=bold, min_size=floor, max_lines=max_lines, role=role)
    size = int(getattr(font, "size", floor) or floor)
    lines = wrap(draw, text, font, max_w, bold=bold) or [sanitize(text)]
    if len(lines) > max_lines:
        from slides.fit import _record_layout_overflow
        _record_layout_overflow(role, "lines", size)
    return size, lines


def _title_band_metrics(block: int, bar_gap: int, secondary: bool, portrait: bool, line_count: int) -> tuple[int, int, int]:
    """Return (band_h, text_top_pad, below_gap) so wrapped titles clear the gold bar.

    Landscape keeps the historical 132 / 168 minima and the 20px teaching gap.
    Portrait grows with the painted block; a third or fourth title line also
    gets extra clearance above the gold underline and below the band.
    """
    pad = 20 if secondary else 24
    min_h = 168 if secondary else 132
    band_h = max(min_h, pad + block + bar_gap)
    below = 20
    if portrait and line_count >= 3:
        # Keep the last title line off the gold bar and the teaching card.
        band_h = max(band_h, pad + block + bar_gap + 8)
        below = 28
    text_top = max(16, (band_h - bar_gap - block) // 2)
    return band_h, text_top, below


def draw_title(draw: Any, title: str, theme: dict[str, Any], y: int = 112) -> int:
    max_w = int(W) - 200
    primary, secondary = _split_pair(title)
    bar_gap = 22
    portrait = frame_is_portrait()
    if not secondary:
        if portrait:
            cap = int(SCALE["title"])
        else:
            cap = 84 if any(is_cjk(ch) for ch in primary) else int(SCALE["title"])
        max_lines = _title_max_lines(draw, primary, cap, max_w, True, "title")
        size, lines = _fit_title_lines(draw, primary, cap, max_w, True, "title", max_lines)
        line_h = int(size * _line_factor(primary))
        block = line_h * max(1, len(lines))
        band_h, text_top, below = _title_band_metrics(block, bar_gap, False, portrait, len(lines))
        sub_lines: list[str] = []
        sub_size, sub_h = 0, 0
    else:
        main, sub = int(DUAL["title"][0]), int(DUAL["title"][1])
        max_lines = _title_max_lines(draw, primary, main, max_w, True, "title")
        size, lines = _fit_title_lines(draw, primary, main, max_w, True, "title", max_lines)
        sub_cap = max(readable_floor("title_sub"), min(sub, int(size * 0.48)))
        sub_size, sub_lines = _fit_title_lines(draw, secondary, sub_cap, max_w, False, "title_sub", 2)
        line_h = int(size * _line_factor(primary))
        sub_h = int(sub_size * _line_factor(secondary))
        block = line_h * max(1, len(lines)) + 8 + sub_h * max(1, len(sub_lines))
        band_h, text_top, below = _title_band_metrics(
            block, bar_gap, True, portrait, len(lines),
        )
    draw.rectangle([0, y, int(W), y + band_h], fill=theme["navy"])
    draw.rectangle([0, y, 14, y + band_h], fill=theme["gold"])
    draw.rectangle([64, y + band_h - 14, 280, y + band_h - 8], fill=theme["gold"])
    yy = y + text_top
    layout = fitted_pair_layout(
        lines,
        sub_lines,
        size,
        sub_size,
        line_h,
        sub_h if secondary else 0,
        8 if secondary else 0,
        True,
        role="title",
        primary=primary,
        secondary=secondary,
    )
    layout["h"] = int(block)
    paint_pair(
        draw,
        (64, yy, 64 + max_w, yy + block),
        layout,
        theme["bg"],
        theme["gold"],
        align="left",
        valign="top",
    )
    return y + band_h + below


def _tag(draw: Any, x: float, y: float, text: str, theme: dict[str, Any]) -> None:
    draw.text((x, y), text, font=font_for(text, int(SCALE["tag"]), bold=True), fill=theme["gold"])


def _content_bottom() -> int:
    """Lower edge of the teaching area. Focus keeps a gap above the caption chip."""
    if _FOCUS.get():
        return int(caption_safe_top(int(H)) - 16)
    return int(CONTENT_BOTTOM)


def _fill_h(top: int, floor: int = 280) -> int:
    room = _content_bottom() - top
    if _FOCUS.get():
        # The old floor can push a panel through the caption. Focus never does.
        return max(0, room)
    return max(floor, room)


def _title_card_top(block: int) -> int:
    if _FOCUS.get():
        limit = caption_safe_top(int(H)) - 36
        return max(72, (limit - block) // 2)
    return max(160, (int(H) - block) // 2 - 20)


def draw_focus_title(draw: Any, title: str, theme: dict[str, Any]) -> int:
    """Compact heading. The accent stays above the teaching area."""
    left, top, right = 64, 48, int(W) - 64
    title_floor = readable_floor("title")
    layout = measure_pair(draw, title, right - left, 188, 68, title_floor, 0.62, 2, 2, role="title")
    bottom = top + 184
    if layout:
        paint_pair(draw, (left, top, right, bottom), layout, theme["navy"], theme["muted"], align="left")
    draw.line((left, bottom + 8, right, bottom + 8), fill=theme["wash2"], width=3)
    return bottom + 22


def _panel(draw: Any, box: Any, fill: Any, theme: dict[str, Any], accent: bool = True) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle([x0, y0, x1, y1], radius=22, fill=fill)
    if accent:
        draw.rectangle([x0, y0, x0 + 14, y1], fill=theme["gold"])


def _show(stage: int | None, need: int) -> bool:
    return stage is None or stage == 0 or stage >= need


def _legacy_reveal() -> bool:
    """VF_LEGACY_REVEAL=1 restores the old two_column / takeaway / example reveal
    (left at stage 2, right at stage 3), only to reproduce already-published stills."""
    return os.environ.get("VF_LEGACY_REVEAL", "").strip().lower() in {"1", "true", "yes", "on"}


def _pair_reveal(stage: int | None) -> tuple[bool, bool, bool, int]:
    """(first_on, second_on, verdict_on, active) for a two-panel staged card.

    Speech chunk i is shown on still i, so the first panel is on from stage 1,
    the second from stage 2 and the VS / verdict from stage 3. A panel that is
    not yet active is drawn dimmed instead of blank. active is 1 or 2 for the
    panel to outline, 0 for none."""
    if stage in (None, 0):
        return True, True, True, 0
    st = int(stage)
    if _legacy_reveal():
        return st >= 2, st >= 3, st >= 3, 0
    return True, st >= 2, st >= 3, st if st in (1, 2) else 0


def _blend(c1: Any, c2: Any, t: float) -> tuple[int, int, int]:
    a = ImageColor.getrgb(c1) if isinstance(c1, str) else tuple(c1)
    b = ImageColor.getrgb(c2) if isinstance(c2, str) else tuple(c2)
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def _dim_ink(fill: Any, ink: Any, t: float = 0.36) -> tuple[int, int, int]:
    """Text colour for a panel that is not active yet: readable but quiet."""
    return _blend(fill, ink, t)


def _active_outline(draw: Any, box: Any, theme: dict[str, Any], radius: int = 24, width: int = 6) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle([x0 - width, y0 - width, x1 + width, y1 + width], radius=radius + width, outline=theme["gold"], width=width)


def _paint_title_kicker(draw: Any, label: str, size: int, top: float, fill: Any) -> None:
    """Small tag above a title.

    ``小一`` at the shared 32px size reads as a left arrow: the horizontal
    stroke of 一 continues the midline of 小. Those two marks are drawn
    larger and apart. Every other kicker stays on the shared path.
    """
    if label == "小一":
        size = 54
        gap = 18
        fonts = [font_for_char(ch, size, True) for ch in label]
        widths = [draw.textlength(ch, font=font) for ch, font in zip(label, fonts)]
        total = sum(widths) + gap * (len(label) - 1)
        x = (int(W) - total) / 2
        for ch, font, tw in zip(label, fonts, widths):
            draw.text((x, top), ch, font=font, fill=fill)
            x += tw + gap
        return
    tw = mixed_length(draw, label, size, True)
    draw_mixed(draw, ((int(W) - tw) / 2, top), label, size, fill, True)


def _theme_font_path(raw: str) -> str:
    p = Path(str(raw)).expanduser()
    if p.is_file():
        return str(p)
    root = Path(__file__).resolve().parents[2]
    for base in (root / "fonts", root / "themes", root):
        if (base / raw).is_file():
            return str(base / raw)
    return ""


_THEME_FONT_ENV_KEYS = ("VF_FONT_CJK_BOLD", "VF_FONT_LATIN_BOLD", "VF_FONT_CJK", "VF_FONT_LATIN")


def _resolve_theme_font_overrides(theme: Any) -> tuple[dict[str, str], list[str]]:
    notes: list[str] = []
    overrides: dict[str, str] = {}
    if not isinstance(theme, dict):
        return overrides, notes
    for key, envs in (("title_font", ("VF_FONT_CJK_BOLD", "VF_FONT_LATIN_BOLD")), ("body_font", ("VF_FONT_CJK", "VF_FONT_LATIN"))):
        raw = str(theme.get(key) or "").strip()
        if not raw:
            continue
        path = _theme_font_path(raw)
        missing = font_covers(path)
        if missing:
            notes.append(f"theme {key} {raw!r} ignored: cannot paint {''.join(missing[:12])!r}")
            continue
        for env in envs:
            overrides[env] = path
        notes.append(f"theme {key}: {path}")
    return overrides, notes


@contextmanager
def use_theme_fonts(theme: Any) -> Iterator[list[str]]:
    """Temporarily apply a theme's title_font/body_font overrides via ContextVar."""
    overrides, notes = _resolve_theme_font_overrides(theme)
    merged = active_font_overrides()
    for key in _THEME_FONT_ENV_KEYS:
        merged.pop(key, None)
    merged.update(overrides)
    token = set_font_overrides(merged or None)
    try:
        yield notes
    finally:
        reset_font_overrides(token)


def apply_theme_fonts(theme: Any) -> list[str]:
    """Optional theme keys: title_font replaces the bold face (titles), body_font
    the regular face (body under typography 2, second-language lines, captions).
    A font is used only when it paints both CJK and Latin samples; otherwise the
    current faces stay and a warning is returned."""
    overrides, notes = _resolve_theme_font_overrides(theme)
    merged = active_font_overrides()
    for key in _THEME_FONT_ENV_KEYS:
        merged.pop(key, None)
    merged.update(overrides)
    set_font_overrides(merged or None)
    return notes
