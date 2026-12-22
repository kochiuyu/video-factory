"""Canvas creation, chrome, palette helpers, and theme fonts."""

from __future__ import annotations

import os

from pathlib import Path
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
    cjk_bold,
    cjk_regular,
    latin_bold,
    latin_regular,
)
from mux import caption_safe_top

from slides.spec import (
    CONTENT_BOTTOM,
    H,
    LIVE_DUAL as DUAL,
    LIVE_SCALE as SCALE,
    W,
    _FOCUS,
    frame_is_portrait,
)
from slides.typography import (
    _block_layout,
    _line_factor,
    _paint_block,
    _split_pair,
    draw_mixed,
    fit_font,
    font_covers,
    font_for,
    font_for_char,
    mixed_length,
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


def resolve_kicker(beat: dict, code: str) -> str:
    raw = field_native(beat, "kicker", code) or beat.get("kicker") or ""
    raw = sanitize(raw or "")
    if raw in KICKER_I18N:
        return KICKER_I18N[raw].get(code, raw)
    return raw


def new_canvas(theme: dict):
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
        draw.polygon([(W - 220, 0), (W, 0), (W, 220)], fill=theme["gold"])
    draw.rectangle([0, 0, 18, H], fill=theme["navy"])
    draw.rectangle([W - 18, 0, W, H], fill=theme["navy"])
    draw._vf_img = img
    return img, draw


def draw_kicker(draw, kicker: str, theme: dict) -> None:
    if not kicker:
        return
    label = kicker.upper() if kicker.isascii() else kicker
    size = 22 if len(label) > 18 else SCALE["kicker"]
    tw = mixed_length(draw, label, size, bold=True)
    left, top, h = 64, 40, 56
    dot, gap, pad_l, pad_r = 18, 12, 16, 22
    text_x = left + pad_l + dot + gap
    right = min(W - 80, text_x + tw + pad_r)
    draw.rounded_rectangle([left, top, right, top + h], radius=h // 2, fill=theme["navy"])
    cy = top + h / 2
    draw.ellipse([left + pad_l, cy - dot / 2, left + pad_l + dot, cy + dot / 2], fill=theme["gold"])
    draw_mixed(draw, (text_x, top + 14), label, size, theme["bg"], bold=True)


def draw_footer(draw, title: str, index: int, n: int, theme: dict) -> None:
    label = sanitize(title or "")
    gap, r = 18, 8
    total = n * (2 * r) + max(0, n - 1) * gap
    dots_left = W - 64 - total
    y_dots = H - 118
    max_w = max(200, dots_left - 80)
    size = SCALE["footer"]
    while size >= 16 and mixed_length(draw, label, size, False) > max_w:
        size -= 1
    if mixed_length(draw, label, size, False) > max_w:
        while label and mixed_length(draw, label + "…", size, False) > max_w:
            label = label[:-1]
        label = (label + "…") if label else ""
    if label:
        draw_mixed(draw, (64, H - 128), label, size, theme["muted"], bold=False)
    x = dots_left
    for i in range(1, n + 1):
        box = [x, y_dots - r, x + 2 * r, y_dots + r]
        if i == index:
            draw.ellipse(box, fill=theme["gold"])
        else:
            draw.ellipse(box, outline=theme["muted"], width=2)
        x += 2 * r + gap


def draw_title(draw, title: str, theme: dict, y: int = 112) -> int:
    max_w = W - 200
    primary, secondary = _split_pair(title)
    bar_gap = 22
    if not secondary:
        if frame_is_portrait():
            cap = SCALE["title"]
        else:
            cap = 84 if any(is_cjk(ch) for ch in primary) else SCALE["title"]
        f = fit_font(draw, primary, cap, max_w, bold=True, min_size=48, max_lines=1, role="title")
        size = int(getattr(f, "size", cap) or cap)
        wrapped = wrap(draw, primary, f, max_w, bold=True) or [sanitize(primary)]
        lines = wrapped[:1]
        if len(wrapped) > 1:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("title", "clipped", size)
        line_h = int(size * _line_factor(primary))
        band_h = max(132, 24 + line_h + bar_gap)
        sub_lines, sub_size = [], 0
    else:
        main, sub = DUAL["title"]
        pf = fit_font(draw, primary, main, max_w, bold=True, min_size=40, max_lines=1, role="title")
        main = int(getattr(pf, "size", main) or main)
        wrapped = wrap(draw, primary, pf, max_w, bold=True) or [sanitize(primary)]
        lines = wrapped[:1]
        if len(wrapped) > 1:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("title", "clipped", main)
        sub_cap = min(sub, int(main * 0.48))
        sf = fit_font(draw, secondary, sub_cap, max_w, bold=False, min_size=22, max_lines=1, role="title_sub")
        sub_size = int(getattr(sf, "size", sub_cap) or sub_cap)
        sub_wrapped = wrap(draw, secondary, sf, max_w, bold=False) or [sanitize(secondary)]
        sub_lines = sub_wrapped[:1]
        if len(sub_wrapped) > 1:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("title_sub", "clipped", sub_size)
        size = main
        line_h = int(main * _line_factor(primary))
        sub_h = int(sub_size * _line_factor(secondary))
        band_h = max(168, 20 + line_h + 8 + sub_h + bar_gap)
    draw.rectangle([0, y, W, y + band_h], fill=theme["navy"])
    draw.rectangle([0, y, 14, y + band_h], fill=theme["gold"])
    draw.rectangle([64, y + band_h - 14, 280, y + band_h - 8], fill=theme["gold"])
    if secondary:
        block = line_h + 8 + int(sub_size * _line_factor(secondary))
        yy = y + max(16, (band_h - bar_gap - block) // 2)
        for ln in lines:
            draw_mixed(draw, (64, yy), ln, size, theme["bg"], bold=True)
            yy += line_h
        yy += 8
        for ln in sub_lines:
            draw_mixed(draw, (64, yy), ln, sub_size, theme["gold"], bold=False)
    else:
        yy = y + max(16, (band_h - bar_gap - line_h) // 2)
        for ln in lines:
            draw_mixed(draw, (64, yy), ln, size, theme["bg"], bold=True)
    return y + band_h + 20


def _tag(draw, x, y, text, theme) -> None:
    draw.text((x, y), text, font=font_for(text, SCALE["tag"], bold=True), fill=theme["gold"])


def _content_bottom() -> int:
    """Lower edge of the teaching area. Focus keeps a gap above the caption chip."""
    if _FOCUS.get():
        return caption_safe_top(H) - 16
    return CONTENT_BOTTOM


def _fill_h(top: int, floor: int = 280) -> int:
    room = _content_bottom() - top
    if _FOCUS.get():
        # The old floor can push a panel through the caption. Focus never does.
        return max(0, room)
    return max(floor, room)


def _title_card_top(block: int) -> int:
    if _FOCUS.get():
        limit = caption_safe_top(H) - 36
        return max(72, (limit - block) // 2)
    return max(160, (H - block) // 2 - 20)


def draw_focus_title(draw, title: str, theme: dict) -> int:
    """Compact heading. The accent stays above the teaching area."""
    left, top, right = 64, 48, W - 64
    layout = _block_layout(draw, title, right - left, 148, 68, 38, 0.62, 2, 1, role="title")
    bottom = top + 144
    if layout:
        _paint_block(draw, (left, top, right, bottom), layout, theme["navy"], theme["muted"], align="left")
    draw.line((left, bottom + 8, right, bottom + 8), fill=theme["wash2"], width=3)
    return bottom + 22


def _panel(draw, box, fill, theme, accent: bool = True) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle([x0, y0, x1, y1], radius=22, fill=fill)
    if accent:
        draw.rectangle([x0, y0, x0 + 14, y1], fill=theme["gold"])


def _show(stage, need: int) -> bool:
    return stage is None or stage == 0 or stage >= need


def _legacy_reveal() -> bool:
    """VF_LEGACY_REVEAL=1 restores the old two_column / takeaway / example reveal
    (left at stage 2, right at stage 3), only to reproduce already-published stills."""
    return os.environ.get("VF_LEGACY_REVEAL", "").strip().lower() in {"1", "true", "yes", "on"}


def _pair_reveal(stage) -> tuple[bool, bool, bool, int]:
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


def _blend(c1, c2, t: float):
    a = ImageColor.getrgb(c1) if isinstance(c1, str) else tuple(c1)
    b = ImageColor.getrgb(c2) if isinstance(c2, str) else tuple(c2)
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _dim_ink(fill, ink, t: float = 0.36):
    """Text colour for a panel that is not active yet: readable but quiet."""
    return _blend(fill, ink, t)


def _active_outline(draw, box, theme, radius=24, width=6) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle([x0 - width, y0 - width, x1 + width, y1 + width], radius=radius + width, outline=theme["gold"], width=width)


def _paint_title_kicker(draw, label: str, size: int, top: float, fill) -> None:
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
        x = (W - total) / 2
        for ch, font, tw in zip(label, fonts, widths):
            draw.text((x, top), ch, font=font, fill=fill)
            x += tw + gap
        return
    tw = mixed_length(draw, label, size, True)
    draw_mixed(draw, ((W - tw) / 2, top), label, size, fill, True)


def _theme_font_path(raw: str) -> str:
    p = Path(str(raw)).expanduser()
    if p.is_file():
        return str(p)
    root = Path(__file__).resolve().parents[2]
    for base in (root / "fonts", root / "themes", root):
        if (base / raw).is_file():
            return str(base / raw)
    return ""


def apply_theme_fonts(theme) -> list[str]:
    """Optional theme keys: title_font replaces the bold face (titles), body_font
    the regular face (body under typography 2, second-language lines, captions).
    A font is used only when it paints both CJK and Latin samples; otherwise the
    current faces stay and a warning is returned."""
    from slides import typography
    notes: list[str] = []
    if not isinstance(theme, dict):
        return notes
    changed = False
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
            os.environ[env] = path
        changed = True
        notes.append(f"theme {key}: {path}")
    if changed:
        import glyphs

        for fn in (glyphs.font_path_for_char, glyphs.char_ok):
            fn.cache_clear()
        typography._LATIN_K.clear()
        typography.FONT_LATIN, typography.FONT_LATIN_B, typography.FONT_CJK, typography.FONT_CJK_B = latin_regular(), latin_bold(), cjk_regular(), cjk_bold()
    return notes
