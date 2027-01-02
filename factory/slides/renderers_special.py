"""What-is, focus, module, still-image, and special renderers."""

from __future__ import annotations

from typing import Any
import re
import unicodedata
from contextlib import closing, contextmanager

from pathlib import Path
from PIL import (
    Image,
    ImageDraw,
)
from glyphs import (
    is_cjk,
    sanitize,
)
from langs import (
    field,
    field_native,
    label_code,
)
from theme import load_theme
from slides.spec import (
    H,
    LIVE_SCALE as SCALE,
    W,
    _FOCUS,
    _SLIDE_BEAT,
    _SLIDE_CLEAR_CAPTION,
    _SLIDE_LANG,
    _SLIDE_LESSON,
    _SLIDE_SECOND,
    frame_is_portrait,
    frame_spec_for_lesson,
    readable_floor,
    use_frame,
)
from slides.typography import (
    _BREAK_AFTER,
    _center,
    _cjk_tokens,
    _line_factor,
    _split_pair,
    draw_mixed,
    field2,
    fit_font,
    fitted_pair_layout,
    font_for,
    font_for_char,
    mixed_length,
    paint_pair,
    wrap,
)
from slides.canvas import (
    _content_bottom,
    _panel,
    _title_card_top,
    draw_focus_title,
    draw_footer,
    draw_kicker,
    draw_title,
    new_canvas,
    resolve_kicker,
)
from slides.staging import _whatis_contrast_stages, deck_images
from slides import renderers_core
from slides.renderers_core import (
    render_big_number,
    render_definition,
    render_example,
    render_formula,
    render_payoff_matrix,
    render_series,
    render_steps,
    render_table_grid,
    render_takeaway,
    render_three_column,
    render_title_card,
    render_two_column,
)
from slides.renderers_charts import (
    render_balance_line,
    render_box_line,
    render_coin,
    render_dag,
    render_dev_bars,
    render_freq_bars,
    render_mix,
    render_pair,
    render_pair_box,
    render_pair_chart,
    render_pair_slope,
    render_quad_scatter,
    render_rank_line,
    render_ratio_bars,
    render_redraw,
    render_schematic_chart,
    render_shrink,
    render_turns,
)

_STILL_SUFFIXES = {".jpg", ".jpeg", ".png"}
_STAGED_SPEECH = re.compile(r"^(?:s|stage)[1-9](?:_|$)")


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _inside_repo(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except (ValueError, OSError):
        return False
    return True


def lesson_yaml(lesson: Any, source: Any = None) -> Path | None:
    """Lesson file used to resolve a still_image path.

    `source` is the YAML a caller already has. `_yaml` is an in-memory hint
    only — it is not a lesson field and is never written back. Otherwise the
    id is looked up under lessons/.
    """
    if source:
        path = Path(source)
        if path.is_file():
            return path.resolve()
    if isinstance(lesson, dict):
        raw = lesson.get("_yaml")
        if raw:
            path = Path(str(raw))
            if path.is_file():
                return path.resolve()
        lid = str(lesson.get("id") or "").strip()
        if lid:
            from catalog import lesson_path

            found = lesson_path(lid)
            if found is not None and found.is_file():
                return found.resolve()
    return None


def _still_url(text: str) -> bool:
    raw = text.strip().lower()
    return "://" in raw or raw.startswith("//")


def _still_parent_ref(text: str) -> bool:
    return any(part == ".." for part in Path(text).parts)


def resolve_still_image(raw: Any, yaml_path: Path | None = None, root: Path | None = None) -> tuple[Path | None, str]:
    """Resolve `image` inside the repo.

    A relative path is tried beside the lesson YAML, then from the repo root.
    `..`, URLs, and anything that lands outside the repo are rejected.
    """
    root = (root or _repo_root()).resolve()
    if not isinstance(raw, str):
        return None, "still_image image must be a repo-local path."
    text = raw.strip()
    if not text:
        return None, "still_image missing image."
    if any(ch in text for ch in "\n\r\t\x00"):
        return None, "still_image image must be a repo-local path."
    if _still_url(text):
        return None, "still_image image must be a repo-local path, not a URL."
    if _still_parent_ref(text):
        return None, "still_image image must stay inside the repo."
    suffix = Path(text).suffix.lower()
    if suffix not in _STILL_SUFFIXES:
        return None, "still_image image must be a .jpg, .jpeg, or .png file."

    candidate = Path(text)
    if candidate.is_absolute():
        try:
            resolved = candidate.resolve()
        except OSError:
            return None, "still_image image must be a repo-local path."
        if not _inside_repo(resolved, root):
            return None, "still_image image must stay inside the repo."
        if not resolved.is_file():
            return None, "still_image image file was not found."
        return resolved, ""

    bases: list[Path] = []
    if yaml_path is not None:
        yaml = Path(yaml_path)
        bases.append(yaml if yaml.is_dir() else yaml.resolve().parent)
    bases.append(root)
    saw_outside = False
    saw_inside = False
    for base in bases:
        try:
            resolved = (base / candidate).resolve()
        except OSError:
            return None, "still_image image must be a repo-local path."
        if not _inside_repo(resolved, root):
            saw_outside = True
            continue
        saw_inside = True
        if resolved.is_file():
            return resolved, ""
    if saw_outside and not saw_inside:
        return None, "still_image image must stay inside the repo."
    return None, "still_image image file was not found."


def _still_image_opens(path: Path) -> bool:
    """True when Pillow can open and decode ``path``.

    Existence is not enough: a truncated PNG or JPEG can resolve and still
    fail later when the slide is painted. The handle is closed before return,
    including on Windows, so a temp file can be removed afterwards.
    """
    try:
        with Image.open(path) as image:
            image.load()
        return True
    except Exception:
        return False


def still_image_problems(beat: dict[str, Any], yaml_path: Path | None = None) -> list[str]:
    """Authoring errors for one still_image beat. Empty when the beat is another visual."""
    if beat.get("visual") != "still_image":
        return []
    problems: list[str] = []
    if any(
        isinstance(key, str) and _STAGED_SPEECH.match(key) and str(val or "").strip()
        for key, val in beat.items()
    ):
        problems.append("still_image uses unstaged speech (en / zh / zh_hk), not s1_*.")
    if "image" not in beat or beat.get("image") is None or (isinstance(beat.get("image"), str) and not str(beat.get("image")).strip()):
        problems.append("still_image missing image.")
        return problems
    path, err = resolve_still_image(beat.get("image"), yaml_path)
    if err:
        problems.append(err)
    elif path is not None and not _still_image_opens(path):
        problems.append(f"still_image image could not be read ({path.name}).")
    return problems


def _contain_size(src_w: int, src_h: int, box_w: int, box_h: int) -> tuple[int, int]:
    """One scale that fits the whole picture in the box. Nothing is cropped or stretched."""
    src_w = max(1, int(src_w))
    src_h = max(1, int(src_h))
    box_w = max(1, int(box_w))
    box_h = max(1, int(box_h))
    scale = min(box_w / src_w, box_h / src_h)
    dst_w = max(1, min(box_w, int(src_w * scale + 1e-6)))
    dst_h = max(1, min(box_h, int(src_h * scale + 1e-6)))
    return dst_w, dst_h


def _agenda_items(beat: dict[str, Any], code: str, second: str | None = None) -> list[str]:
    items = []
    for i in range(1, 6):
        line = field2(beat, f"item{i}", code, second)
        if line:
            items.append(line)
    return items


def _big_title_block(draw: Any, primary: str, secondary: str, theme: dict[str, Any], top: int) -> int:
    """Left-aligned unit title with its second language below. Returns the next y."""
    font = fit_font(draw, primary, 92, W - 200, True, 64 if not frame_is_portrait() else 52, 2, role="title")
    size = int(getattr(font, "size", 92) or 92)
    line_h = int(size * _line_factor(primary))
    p_lines = wrap(draw, primary, font, int(W) - 200, True) or [primary]
    s_lines: list[str] = []
    ssz = 0
    s_lh = 0
    gap = 0
    if secondary:
        sub = secondary.split("\n", 1)[0]
        sf = fit_font(draw, sub, 40, W - 200, False, 32 if not frame_is_portrait() else 28, 2, role="title_sub")
        ssz = int(getattr(sf, "size", 40) or 40)
        s_lines = wrap(draw, sub, sf, int(W) - 200, False) or [sub]
        s_lh = int(ssz * _line_factor(sub))
        gap = 10
    block = line_h * len(p_lines) + ((gap + s_lh * len(s_lines) + 6) if s_lines else 0)
    layout = fitted_pair_layout(
        p_lines, s_lines, size, ssz, line_h, s_lh, gap, True,
        role="title", primary=primary, secondary=secondary,
    )
    layout["h"] = int(block)
    paint_pair(
        draw, (80, top, W - 80, top + block), layout,
        theme["navy"], theme["muted"], align="left", valign="top",
    )
    return top + block


def _module_open_floor() -> int:
    """Agenda floor: stay above the teaching bottom and the live caption chip."""
    from slides.fit import _caption_metrics

    _size, _lines, safe = _caption_metrics()
    return min(int(_content_bottom()), max(0, int(safe) - 4))


def _agenda_row(draw: Any, item: str, index: int, main_sz: int, sub_sz: int) -> dict:
    main, sub = _split_pair(item)
    label = f"{index:02d}  "
    indent = 80 + mixed_length(draw, label, main_sz, True)
    max_w = int(int(W) - indent - 80)
    main_lines = wrap(draw, main, font_for(main, main_sz, True), max_w, True) or [main]
    p_lh = int(main_sz * _line_factor(main)) + 4
    s_lh = int(sub_sz * _line_factor(sub)) if sub else 0
    sub_lines = wrap(draw, sub, font_for(sub, sub_sz, False), max_w, False) or ([sub] if sub else [])
    pair_h = p_lh * len(main_lines) + (s_lh * len(sub_lines) if sub else 0)
    return {
        "main": main,
        "sub": sub,
        "label": label,
        "indent": indent,
        "main_lines": main_lines,
        "sub_lines": sub_lines,
        "p_lh": p_lh,
        "s_lh": s_lh,
        "pair_h": int(pair_h),
    }


def _agenda_needed(rows: list[dict], gap: int, lead: int) -> int:
    if not rows:
        return 0
    return lead + sum(int(row["pair_h"]) for row in rows) + (len(rows) - 1) * (gap + lead)


def render_module_open(draw: Any, beat: dict[str, Any], lesson: dict[str, Any], code: str, theme: dict[str, Any], second: str | None = None) -> None:
    title = field2(beat, "title", code, second) or field2(lesson, "title", code, second)
    primary, secondary = _split_pair(title)
    kicker = field2(beat, "kicker", code, second) or {"en": "OPEN", "zh": "开场", "zh_hk": "開場"}.get(code, "OPEN")
    draw_mixed(draw, (80, 80), kicker, SCALE["kicker"], theme["gold"], True)
    title_end = _big_title_block(draw, primary, secondary, theme, 160)
    items = _agenda_items(beat, code, second)
    dual = any(_split_pair(it)[1] for it in items)
    floor = _module_open_floor()
    room = max(0, floor - title_end)
    per = room // max(1, len(items))
    body_floor = readable_floor("body")
    start_sz = max(body_floor, min(40, int(per * (0.42 if dual else 0.62))))
    chosen = None
    lead = 16
    for main_sz in range(start_sz, body_floor - 1, -1):
        sub_sz = max(readable_floor("caption"), int(main_sz * 0.72))
        gap = max(10, int(main_sz * 0.45))
        rows = [_agenda_row(draw, item, i, main_sz, sub_sz) for i, item in enumerate(items, start=1)]
        if _agenda_needed(rows, gap, lead) <= room:
            chosen = (main_sz, sub_sz, gap, lead, rows)
            break
    if chosen is None:
        main_sz = body_floor
        sub_sz = max(readable_floor("caption"), int(main_sz * 0.72))
        gap = 8
        lead = 8
        rows = [_agenda_row(draw, item, i, main_sz, sub_sz) for i, item in enumerate(items, start=1)]
        if _agenda_needed(rows, gap, lead) > room:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("body", "height", main_sz)
        chosen = (main_sz, sub_sz, gap, lead, rows)
    main_sz, sub_sz, gap, lead, rows = chosen
    top = title_end
    for row in rows:
        yy = top + lead
        pair_h = int(row["pair_h"])
        if yy + pair_h > floor:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("body", "height", main_sz)
            break
        draw_mixed(draw, (80, yy), row["label"], main_sz, theme["navy"], True)
        layout = fitted_pair_layout(
            row["main_lines"], row["sub_lines"], main_sz, sub_sz if row["sub"] else 0,
            row["p_lh"], row["s_lh"], 0, True,
            role="body", primary=row["main"], secondary=row["sub"],
        )
        layout["h"] = pair_h
        paint_pair(
            draw, (row["indent"], yy, W - 80, yy + pair_h), layout,
            theme["navy"], theme["muted"], align="left", valign="top",
        )
        top = yy + pair_h + gap


@contextmanager
def _portrait_table_label_fit() -> Any:
    """Give 9:16 table cells the width short row labels do not need."""
    if not frame_is_portrait():
        yield
        return
    original = renderers_core._table_label_width

    def fitted(draw: Any, row_labs: Any, rows: int, cols: int) -> int:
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
        max_label = 640 if cols <= 2 else 520
        # Core keeps a 260/280px label column. On 1080-wide cards that squeezes
        # claim-floor cell words such as "Association" below their painted width.
        return int(min(max_label, max(need + 56, 96)))

    renderers_core._table_label_width = fitted
    try:
        yield
    finally:
        renderers_core._table_label_width = original


def render_table_grid_fitted(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None) -> None:
    with _portrait_table_label_fit():
        render_table_grid(draw, beat, code, y, theme, stage=stage, second=second)


def _close_next_label(text: str) -> str:
    return "" if not text else (f"{text}：" if any(is_cjk(c) for c in text) else f"{text}: ")


def _close_next_layout(draw: Any, beat: dict[str, Any], code: str, second: str | None) -> tuple[int, list, list, int, int]:
    """Measure wrapped NEXT lines. Returns height, primary lines, secondary lines, sizes."""
    nxt = field2(beat, "next", code, second)
    if not nxt:
        return 0, [], [], 0, 0
    label = field2(beat, "next_label", code, second) or {"en": "NEXT", "zh": "下一讲", "zh_hk": "下一講"}.get(code, "NEXT")
    lab_main, lab_sub = _split_pair(label)
    main, sub = _split_pair(nxt)
    max_w = int(W) - 144
    floor = readable_floor("caption")
    body = _close_next_label(lab_main) + main
    nf = fit_font(draw, body, 32, max_w, False, floor, 5, role="caption")
    nsz = int(getattr(nf, "size", 32) or 32)
    lines = wrap(draw, body, nf, max_w, False) or [body]
    line_h = int(nsz * max(1.12, _line_factor(main or body)))
    height = line_h * max(1, len(lines))
    sub_lines: list[str] = []
    ssz = 0
    if sub:
        sub_body = _close_next_label(lab_sub) + sub
        sf = fit_font(draw, sub_body, 28, max_w, False, floor, 5, role="caption")
        ssz = int(getattr(sf, "size", 28) or 28)
        sub_lines = wrap(draw, sub_body, sf, max_w, False) or [sub_body]
        height += 10 + int(ssz * max(1.12, _line_factor(sub))) * max(1, len(sub_lines))
    return height, lines, sub_lines, nsz, ssz


def _paint_close_next_portrait(draw: Any, beat: dict[str, Any], code: str, theme: dict[str, Any], second: str | None, top: int, safe: int) -> None:
    """Wrapped NEXT line stacked above the portrait caption-safe floor."""
    height, lines, sub_lines, nsz, ssz = _close_next_layout(draw, beat, code, second)
    if not lines:
        return
    left = 72
    yy = int(top) + 28
    if yy + height > safe:
        yy = max(int(top) + 12, safe - height)
    line_h = int(nsz * max(1.12, _line_factor(lines[0])))
    for ln in lines:
        if yy + line_h > safe + 2:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("caption", "height", nsz)
            break
        draw_mixed(draw, (left, yy), ln, nsz, theme["muted"], False)
        yy += line_h
    if not sub_lines:
        return
    yy += 10
    sub_h = int(ssz * max(1.12, _line_factor(sub_lines[0])))
    for ln in sub_lines:
        if yy + sub_h > safe + 2:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("caption", "height", ssz)
            break
        draw_mixed(draw, (left, yy), ln, ssz, theme["muted"], False)
        yy += sub_h


def _render_module_close_portrait(draw: Any, beat: dict[str, Any], lesson: dict[str, Any], code: str, theme: dict[str, Any], second: str | None = None) -> None:
    """Portrait close card: title, claim panel, then NEXT, all above caption-safe."""
    title = field2(beat, "title", code, second) or field2(lesson, "title", code, second)
    claim = field2(beat, "claim", code, second)
    nxt = field2(beat, "next", code, second)
    kicker = field2(beat, "kicker", code, second) or {"en": "CLOSE", "zh": "收束", "zh_hk": "收束"}.get(code, "CLOSE")
    left = 72
    draw_mixed(draw, (left, 88), kicker, SCALE["kicker"], theme["gold"], True)
    primary, secondary = _split_pair(title)
    top = _big_title_block(draw, primary, secondary, theme, 168)
    safe = int(_content_bottom())
    next_h = 0
    if nxt:
        next_h = _close_next_layout(draw, beat, code, second)[0] + 36
    if claim:
        claim_top = top + 36
        claim_limit = safe - next_h
        room = claim_limit - claim_top
        claim_h = room if room >= 220 else max(160, room)
        _panel(draw, (56, claim_top, int(W) - 56, claim_top + claim_h), theme["navy"], theme)
        cf = fit_font(
            draw, claim, 48, int(W) - 200, True, readable_floor("claim"), 8, claim_h - 48, role="claim",
        )
        _center(
            draw, (88, claim_top + 24, int(W) - 88, claim_top + claim_h - 24),
            claim, cf, theme["white"], role="claim",
        )
        top = claim_top + claim_h
    if nxt:
        _paint_close_next_portrait(draw, beat, code, theme, second, top, safe)


def render_module_close(draw: Any, beat: dict[str, Any], lesson: dict[str, Any], code: str, theme: dict[str, Any], second: str | None = None) -> None:
    if frame_is_portrait():
        _render_module_close_portrait(draw, beat, lesson, code, theme, second)
        return
    title = field2(beat, "title", code, second) or field2(lesson, "title", code, second)
    claim = field2(beat, "claim", code, second)
    nxt = field2(beat, "next", code, second)
    kicker = field2(beat, "kicker", code, second) or {"en": "CLOSE", "zh": "收束", "zh_hk": "收束"}.get(code, "CLOSE")
    draw_mixed(draw, (80, 80), kicker, SCALE["kicker"], theme["gold"], True)
    primary, secondary = _split_pair(title)
    top = _big_title_block(draw, primary, secondary, theme, 160)
    if claim:
        claim_bottom = min(_content_bottom() - (88 if nxt else 24), top + 360)
        claim_h = max(200, claim_bottom - (top + 30))
        _panel(draw, (64, top + 30, W - 64, top + 30 + claim_h), theme["navy"], theme)
        cf = fit_font(draw, claim, 52, W - 180, True, readable_floor("claim"), 6, claim_h - 40, role="claim")
        _center(draw, (100, top + 50, W - 100, top + 10 + claim_h), claim, cf, theme["white"], role="claim")
        top += 50 + claim_h
    if nxt:
        label = field2(beat, "next_label", code, second) or {"en": "NEXT", "zh": "下一讲", "zh_hk": "下一講"}.get(code, "NEXT")
        lab_main, lab_sub = _split_pair(label)
        main, sub = _split_pair(nxt)
        yy = min(top + 20, 900)
        def _lab(t: str) -> str:
            return "" if not t else (f"{t}：" if any(is_cjk(c) for c in t) else f"{t}: ")
        head = _lab(lab_main)
        nf = fit_font(draw, head + main, 32, W - 180, False, 28, 2, role="caption")
        nsz = int(getattr(nf, "size", 32) or 32)
        draw_mixed(draw, (80, yy), head + main, nsz, theme["muted"], False)
        if sub:
            sub_head = _lab(lab_sub)
            sf = fit_font(draw, sub_head + sub, 28, W - 180, False, 28, 2, role="caption")
            ssz = int(getattr(sf, "size", 26) or 26)
            draw_mixed(draw, (80, yy + int(nsz * _line_factor(main)) + 8), sub_head + sub, ssz, theme["muted"], False)


WHATIS_VISUALS = {
    "whatis_title",
    "whatis_definition",
    "whatis_example",
    "whatis_contrast",
    "whatis_takeaway",
}

_WHATIS_ROLE = {
    "whatis_definition": {"en": "DEFINITION", "zh": "定义", "zh_hk": "定義"},
    "whatis_example": {"en": "EXAMPLE", "zh": "例子", "zh_hk": "例子"},
    "whatis_takeaway": {"en": "TAKEAWAY", "zh": "要点", "zh_hk": "要點"},
}

_WHATIS_CONTRAST = {
    "en": ("What it is", "What it is not"),
    "zh": ("它是什么", "它不是什么"),
    "zh_hk": ("佢係咩", "佢唔係咩"),
}


def _whatis_role(beat: dict[str, Any], visual: str, code: str, second: str | None) -> str:
    """Small role label. A beat kicker replaces the default. Title has none."""
    custom = resolve_kicker(beat, code)
    other = resolve_kicker(beat, second) if second else ""
    if custom or other:
        if custom and custom.isascii():
            custom = custom.upper()
        if other and other.isascii():
            other = other.upper()
        if other and other != custom:
            return f"{custom}\n{other}" if custom else other
        return custom or other
    table = _WHATIS_ROLE.get(visual) or {}
    primary = table.get(code) or table.get("en") or ""
    if not second:
        return primary
    extra = table.get(second) or ""
    if extra and extra != primary:
        return f"{primary}\n{extra}" if primary else extra
    return primary


def _whatis_source(beat: dict[str, Any], lesson: dict[str, Any], code: str, second: str | None) -> str:
    return field2(beat, "source", code, second) or field2(lesson, "source", code, second)


def _whatis_footer_text(beat: dict[str, Any], lesson: dict[str, Any], code: str, second: str | None) -> str:
    """Mixed cards keep the primary source line. Both languages together do not fit."""
    if second:
        return field_native(beat, "source", code) or field_native(lesson, "source", code)
    return _whatis_source(beat, lesson, code, second)


def _draw_whatis_footer(draw: Any, beat: dict[str, Any], lesson: dict[str, Any], code: str, theme: dict[str, Any], second: str | None, index: int, n: int) -> None:
    if _FOCUS.get():
        return
    draw_footer(draw, _whatis_footer_text(beat, lesson, code, second), index, n, theme)


def _contrast_head(code: str, second: str | None, which: int) -> str:
    primary = (_WHATIS_CONTRAST.get(code) or _WHATIS_CONTRAST["en"])[which]
    if not second:
        return primary
    extra = (_WHATIS_CONTRAST.get(second) or _WHATIS_CONTRAST["en"])[which]
    if extra and extra != primary:
        return f"{primary}\n{extra}"
    return primary


def _whatis_clear_field(draw: Any, theme: dict[str, Any]) -> None:
    """Cream inside the navy rails. Body cards drop the blobs and the gold corner."""
    draw.rectangle([18, 0, W - 18, H], fill=theme["bg"])


def _whatis_split(text: str) -> tuple[str, str]:
    primary, secondary = _split_pair(sanitize(text or ""))
    return primary, secondary


def _whatis_line_step(size: int, text: str) -> int:
    return int(size * max(1.12, _line_factor(text)))


def _whatis_block_h(lines: Any, size: int) -> int:
    return sum(_whatis_line_step(size, ln) for ln in (lines or []))


def _whatis_frame() -> tuple[int, int, int]:
    """Left inset, wrap width, and caption-safe teaching floor."""
    if frame_is_portrait():
        return 72, int(W) - 144, int(_content_bottom()) - 24
    return 96, int(W) - 192, int(_content_bottom())


def _fit_whatis_lines(draw: Any, text: str, max_w: int, cap: int, floor: int, max_lines: int, bold: bool, *, role: str | None = None, max_h: int | None = None) -> tuple[int, list[str]]:
    """Largest size at or under cap. Does not shrink to reserve a second language."""
    from slides.fit import _record_landscape_fit, _record_layout_overflow

    if not text:
        return cap, []
    size = int(cap)
    floor = min(int(floor), size)
    while size >= floor:
        lines = _whatis_wrap(draw, text, size, max_w, bold) or [text]
        widest = max((_whatis_length(draw, ln, size, bold) for ln in lines), default=0)
        tall = _whatis_block_h(lines, size)
        if len(lines) <= max_lines and widest <= max_w and (max_h is None or tall <= max_h):
            _record_landscape_fit(role, size)
            return size, lines
        size -= 2
    lines = _whatis_wrap(draw, text, floor, max_w, bold) or [text]
    widest = max((_whatis_length(draw, ln, floor, bold) for ln in lines), default=0)
    tall = _whatis_block_h(lines, floor)
    _record_landscape_fit(role, floor)
    reasons = []
    if widest > max_w:
        reasons.append("width")
    if len(lines) > max_lines:
        reasons.append("lines")
    if max_h is not None and tall > max_h:
        reasons.append("height")
    if reasons:
        _record_layout_overflow(role, "+".join(reasons), floor)
    return floor, lines


def _whatis_punct(ch: str) -> bool:
    """Full-width punctuation. The bundled CJK face leaves a hole inside the em."""
    if not ch or len(ch) != 1:
        return False
    code = ord(ch)
    if not (0x3000 <= code <= 0x303F or 0xFF00 <= code <= 0xFF60):
        return False
    return unicodedata.category(ch).startswith("P")


_PUNCT_FRAC: dict[str, tuple[float, float]] = {}


def _punct_frac(ch: str) -> tuple[float, float]:
    """Ink left and right edges as a fraction of the em, for the face that paints it."""
    hit = _PUNCT_FRAC.get(ch)
    if hit is not None:
        return hit
    size = 200
    font = font_for_char(ch, size, True)
    img = Image.new("L", (size + 24, size + 48), 255)
    try:
        ImageDraw.Draw(img).text((8, 8), ch, font=font, fill=0)
        px = img.load()
        cols: list[int] = []
        if px is not None:
            for x in range(size + 24):
                for y in range(size + 48):
                    val = px[x, y]
                    ink = val[0] if isinstance(val, tuple) else val
                    if ink is not None and float(ink) < 180:
                        cols.append(x)
                        break
        frac = (0.0, 1.0) if not cols else ((cols[0] - 8) / size, (cols[-1] - 8) / size)
    finally:
        img.close()
    _PUNCT_FRAC[ch] = frac
    return frac


def _whatis_pieces(text: str) -> list[tuple[str, bool]]:
    out: list[tuple[str, bool]] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            out.append(("".join(buf), False))
            buf.clear()

    raw = sanitize(text or "")
    hang_dash = any(is_cjk(ch) for ch in raw)
    i = 0
    while i < len(raw):
        ch = raw[i]
        if hang_dash and ch in "—–":
            flush()
            j = i + 1
            while j < len(raw) and raw[j] in "—–":
                j += 1
            out.append((raw[i:j], True))
            i = j
            continue
        if _whatis_punct(ch):
            flush()
            out.append((ch, True))
        else:
            buf.append(ch)
        i += 1
    flush()
    return out


def _punct_shift_advance(ch: str, size: int) -> tuple[float, float]:
    """Pull the ink toward the preceding character and do not keep the empty em."""
    left, right = _punct_frac(ch[0])
    # Leave a visible gap. 0.08em jammed the comma into the neighbouring character.
    pad = 0.16 * size
    ink = max(0.22 * size, (right - left) * size)
    shift = max(0.0, left * size - pad)
    if len(ch) > 1:
        # A double dash is one rule, not two marks with a gap between them.
        advance = -shift + ink * len(ch) + pad
    else:
        advance = pad + ink + pad
    return shift, advance


def _whatis_length(draw: Any, text: str, size: int, bold: bool) -> float:
    width = 0.0
    for piece, punct in _whatis_pieces(text):
        if punct:
            _, advance = _punct_shift_advance(piece, size)
            width += advance
        else:
            width += mixed_length(draw, piece, size, bold)
    return width


def _draw_whatis_text(draw: Any, xy: Any, text: str, size: int, fill: Any, bold: bool = False) -> None:
    x, y = xy
    for piece, punct in _whatis_pieces(text):
        if punct:
            shift, advance = _punct_shift_advance(piece, size)
            if len(piece) > 1:
                ink = (advance + shift - 0.16 * size) / len(piece)
                for i, ch in enumerate(piece):
                    draw_mixed(draw, (x - shift + i * ink, y), ch, size, fill, bold)
            else:
                draw_mixed(draw, (x - shift, y), piece, size, fill, bold)
            x += advance
        else:
            draw_mixed(draw, (x, y), piece, size, fill, bold)
            x += mixed_length(draw, piece, size, bold)


def _whatis_latin_units(text: str) -> list[str]:
    """Words for a What-is line. A no-break space keeps a phrase in one unit.

    The unit is painted with an ordinary space. Other visuals never call this.
    """
    units: list[str] = []
    buf: list[str] = []
    for ch in text:
        if ch == "\u00a0":
            buf.append(" ")
        elif ch.isspace():
            if buf:
                units.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    if buf:
        units.append("".join(buf))
    return units


def _whatis_wrap_latin(draw: Any, text: str, size: int, max_w: int, bold: bool) -> list[str]:
    words = _whatis_latin_units(text)
    lines: list[str] = []
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if cur and mixed_length(draw, trial, size, bold) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines or [text]


def _whatis_wrap(draw: Any, text: str, size: int, max_w: int, bold: bool) -> list[str]:
    text = sanitize(text or "")
    if not text:
        return []
    if "\n" in text:
        lines: list[str] = []
        for part in text.split("\n"):
            lines.extend(_whatis_wrap(draw, part, size, max_w, bold) or ([part] if part else []))
        return lines
    if not any(is_cjk(ch) for ch in text):
        # No-break spaces are opt-in. Plain text still uses the shared wrapper,
        # so existing cards keep their line breaks.
        if "\u00a0" in text:
            return _whatis_wrap_latin(draw, text, size, max_w, bold) or [text]
        return wrap(draw, text, font_for(text, size, bold), max_w, bold) or [text]
    tokens = _cjk_tokens(text)
    wrapped: list[str] = []
    cur: list[str] = []
    for tok in tokens:
        trial = "".join(cur + [tok])
        if cur and _whatis_length(draw, trial.rstrip(), size, bold) > max_w:
            cut = len(cur)
            floor = max(1, int(len(cur) * 0.55))
            for k in range(len(cur) - 1, floor - 1, -1):
                if cur[k - 1][-1:] in _BREAK_AFTER or cur[k - 1][-1:].isspace():
                    cut = k
                    break
            wrapped.append("".join(cur[:cut]).strip())
            cur = cur[cut:] + [tok]
            while len(cur) > 1 and _whatis_length(draw, "".join(cur).rstrip(), size, bold) > max_w:
                wrapped.append("".join(cur[:-1]).strip())
                cur = cur[-1:]
        else:
            cur.append(tok)
    if cur:
        wrapped.append("".join(cur).strip())
    return [ln for ln in wrapped if ln]


def _paint_whatis_lines(draw: Any, lines: Any, x: Any, y: Any, size: int, fill: Any, bold: bool) -> int:
    for ln in lines:
        _draw_whatis_text(draw, (x, y), ln, size, fill, bold)
        y += int(size * max(1.12, _line_factor(ln)))
    return y


def _paint_whatis_label(draw: Any, label: str, theme: dict[str, Any], x: int, y: int) -> int:
    primary, secondary = _whatis_split(label)
    if not primary and not secondary:
        return y
    if primary:
        _draw_whatis_text(draw, (x, y), primary, readable_floor("body"), theme["gold"], True)
        y += int(readable_floor("body") * _line_factor(primary))
    if secondary:
        _draw_whatis_text(draw, (x, y), secondary, readable_floor("caption"), theme["gold"], False)
        y += int(readable_floor("caption") * _line_factor(secondary))
    y += 10
    draw.rectangle([x, y, x + 84, y + 6], fill=theme["gold"])
    return y + 28


def _whatis_teaching_bottom() -> int:
    """Lowest y a What-is prose band may occupy."""
    if frame_is_portrait():
        return int(_content_bottom()) - 24
    return int(_content_bottom())


def _whatis_room_below(y: int) -> int:
    """Vertical room from `y` to the teaching floor, with a small footer gap."""
    gap = 8 if frame_is_portrait() else 12
    return max(80, _whatis_teaching_bottom() - int(y) - gap)


def _whatis_floor_lines(draw: Any, text: str, size: int, max_w: int, bold: bool) -> int:
    if not text:
        return 0
    return len(_whatis_wrap(draw, text, int(size), max_w, bold) or [text])


def _whatis_grow_line_budget(draw: Any, text: str, max_w: int, floor: int, max_lines: int, bold: bool, avail_h: int) -> int:
    """Keep the authored line cap when the floor wrap already fits.

    Long takeaways and bilingual bands spend leftover vertical room on extra
    wraps so type can stay large instead of overflowing the line budget.
    """
    primary, secondary = _whatis_split(text)
    sub_floor = readable_floor("caption") if frame_is_portrait() else 28
    need = _whatis_floor_lines(draw, primary, floor, max_w, bold)
    sub_need = _whatis_floor_lines(draw, secondary, sub_floor, max_w, False) if secondary else 0
    if need <= max_lines and (not secondary or sub_need <= max_lines + 1):
        return int(max_lines)
    step = max(1, _whatis_line_step(int(floor), primary or "Ag"))
    reserve = 0
    if secondary:
        sub_step = max(1, _whatis_line_step(int(sub_floor), secondary))
        reserve = 16 + sub_step * max(1, sub_need)
    usable = max(step, int(avail_h) - reserve)
    height_lines = max(int(max_lines), usable // step)
    return max(int(max_lines), height_lines)


def _paint_whatis_prose(draw: Any, text: str, x: Any, y: Any, max_w: Any, theme: dict[str, Any], cap: int, floor: int, max_lines: int, bold: bool = True, max_h: int | None = None) -> int:
    """Navy prose. A second language, when present, sits under the primary at a smaller size."""
    primary, secondary = _whatis_split(text)
    room = int(max_h) if max_h is not None else _whatis_room_below(y)
    grown = _whatis_grow_line_budget(draw, text, max_w, floor, max_lines, bold, room)
    overflow_path = grown > int(max_lines)
    max_lines = grown
    fit_h = max_h
    # Landscape cards that already fit keep the old unconstrained paint.
    # A grown line budget, or a portrait band, also honours the vertical room.
    if overflow_path and fit_h is None:
        fit_h = room
    if not frame_is_portrait() and not overflow_path:
        fit_h = None
    fit_floor = int(floor)
    if overflow_path and fit_h is not None and primary:
        # If even the grown wrap cannot sit in the band, shrink toward the
        # readable floor rather than colliding with the footer or the next card.
        min_floor = min(fit_floor, readable_floor("body"))
        while fit_floor > min_floor:
            trial = _whatis_wrap(draw, primary, fit_floor, max_w, bold) or [primary]
            if _whatis_block_h(trial, fit_floor) <= int(fit_h) and len(trial) <= max_lines:
                break
            fit_floor -= 2
    primary_h = fit_h
    if fit_h is not None and secondary:
        primary_h = max(48, int(fit_h * 0.62))
    size, lines = _fit_whatis_lines(
        draw, primary, max_w, cap, fit_floor, max_lines, bold, role="body", max_h=primary_h,
    )
    y = _paint_whatis_lines(draw, lines, x, y, size, theme["navy"], bold)
    if secondary:
        y += max(16, int(size * 0.28))
        sub = max(32, int(size * 0.62))
        sub_floor = readable_floor("caption") if frame_is_portrait() else 28
        sub_h = None if fit_h is None else max(40, int(fit_h) - _whatis_block_h(lines, size) - 16)
        sub_lines_cap = max_lines + 1
        if overflow_path:
            sub_need = _whatis_floor_lines(draw, secondary, sub_floor, max_w, False)
            sub_lines_cap = max(sub_lines_cap, sub_need)
        sub_size, sub_lines = _fit_whatis_lines(
            draw, secondary, max_w, sub, sub_floor, sub_lines_cap, False, role="caption", max_h=sub_h,
        )
        y = _paint_whatis_lines(draw, sub_lines, x, y, sub_size, theme["navy"], False)
    safe = _whatis_teaching_bottom()
    if y > safe:
        from slides.fit import _record_layout_overflow
        _record_layout_overflow("body", "height", size)
    return y


def _portrait_whatis_lines(avail: int, floor: int, minimum: int) -> int:
    step = max(1, _whatis_line_step(floor, "Ag"))
    return max(int(minimum), int(avail) // step)


def _render_whatis_statement(draw: Any, theme: dict[str, Any], role: str, text: str, cap: int, floor: int, max_lines: int) -> None:
    _whatis_clear_field(draw, theme)
    if frame_is_portrait():
        x, max_w, safe = _whatis_frame()
        y = _paint_whatis_label(draw, role, theme, x, 96)
        avail = max(80, safe - (y + 8))
        port_floor = max(readable_floor("body"), min(int(floor), 44))
        port_cap = min(int(cap), 64)
        lines = _portrait_whatis_lines(avail, port_floor, max_lines)
        _paint_whatis_prose(
            draw, text, x, y + 8, max_w, theme, port_cap, port_floor, lines, bold=True, max_h=avail,
        )
        return
    x = 96
    max_w = W - 192
    y = _paint_whatis_label(draw, role, theme, x, 80)
    _paint_whatis_prose(draw, text, x, y + 8, max_w, theme, cap, floor, max_lines, bold=True)


def _render_whatis_contrast(draw: Any, beat: dict[str, Any], code: str, theme: dict[str, Any], second: str | None, stage: int | None = None) -> None:
    """What it is, then What it is not. Same navy type on cream. No VS badge.

    An authored stage sequence reveals that pair. The finished card (no stage)
    still paints both lines, so an unstaged lesson does not change.
    """
    _whatis_clear_field(draw, theme)
    portrait = frame_is_portrait()
    if portrait:
        x, max_w, safe = _whatis_frame()
        cap, floor = 52, max(readable_floor("body"), 40)
        y = 72
        gap = 36
    else:
        x = 96
        max_w = W - 192
        cap, floor = 58, 48
        y = 56
        gap = 28
        safe = int(_content_bottom())
    show_what, show_not = _whatis_contrast_visible(beat, stage)
    blocks = []
    if show_what:
        blocks.append((0, "what"))
    if show_not:
        blocks.append((1, "not"))
    for index, (which, stem) in enumerate(blocks):
        y = _paint_whatis_label(draw, _contrast_head(code, second, which), theme, x, y)
        remain = max(1, len(blocks) - index)
        avail = max(80, (safe - y - 4 - gap * (remain - 1)) // remain)
        max_h = avail
        max_lines = 4
        if portrait:
            max_lines = _portrait_whatis_lines(avail, floor, 4)
        y = _paint_whatis_prose(
            draw, field2(beat, stem, code, second), x, y + 4, max_w, theme, cap, floor, max_lines, bold=True, max_h=max_h,
        )
        y += gap


def _whatis_stamp_block(draw: Any, stamp: str, max_w: int) -> int:
    primary, secondary = _whatis_split(stamp)
    size, lines = _fit_whatis_lines(draw, primary, max_w, 36, 28, 2 if not frame_is_portrait() else 3, False, role="caption")
    block = int(size * 1.2) * max(1, len(lines))
    if secondary:
        block += int(size * 0.7) * 2
    return block


def _render_whatis_example(draw: Any, beat: dict[str, Any], code: str, theme: dict[str, Any], second: str | None) -> None:
    """Large example sentence. The classroom stamp is a short line, not a filled bar."""
    _whatis_clear_field(draw, theme)
    portrait = frame_is_portrait()
    if portrait:
        x, max_w, safe = _whatis_frame()
        label_y = 96
        cap, floor, max_lines = 60, max(readable_floor("body"), 40), 8
    else:
        x = 96
        max_w = W - 192
        label_y = 80
        cap, floor, max_lines = 68, 56, 4
        safe = int(_content_bottom())
    role = _whatis_role(beat, "whatis_example", code, second)
    y = _paint_whatis_label(draw, role, theme, x, label_y)
    stamp = field2(beat, "stamp", code, second)
    stamp_reserve = 0
    if stamp:
        stamp_reserve = _whatis_stamp_block(draw, stamp, max_w) + (56 if portrait else 48)
    max_h = max(80, safe - stamp_reserve - (y + 8))
    if portrait:
        max_lines = _portrait_whatis_lines(max_h, floor, 4)
    _paint_whatis_prose(
        draw, field2(beat, "body", code, second), x, y + 8, max_w, theme, cap, floor, max_lines, bold=True, max_h=max_h,
    )
    if not stamp:
        return
    primary, secondary = _whatis_split(stamp)
    stamp_floor = readable_floor("caption") if portrait else 28
    stamp_lines = 3 if portrait else 2
    size, lines = _fit_whatis_lines(draw, primary, max_w, 36, stamp_floor, stamp_lines, False, role="caption")
    block = int(size * 1.2) * max(1, len(lines))
    if secondary:
        block += int(size * 0.7) * 2
    y = (safe if portrait else _content_bottom()) - (24 if portrait else 28) - block
    draw.rectangle([x, y - 18, x + 84, y - 12], fill=theme["gold"])
    _paint_whatis_prose(
        draw, stamp, x, y, max_w, theme, 36, stamp_floor, stamp_lines, bold=False,
        max_h=(block + 8) if portrait else None,
    )


def _gold_rule_bottom(draw: Any, theme: dict[str, Any]) -> int:
    img = getattr(draw, "_vf_img", None)
    if img is None:
        return 640
    gold = theme["gold"]
    px = img.load()
    last = 0
    x = W // 2
    for y in range(160, H - 140):
        if px[x, y] == gold:
            last = y
    return last or 640


def _paint_centered_whatis(draw: Any, text: str, theme: dict[str, Any], y: int, size: int) -> int:
    lh = int(size * max(1.12, _line_factor(text)))
    max_w = int(W) - (160 if frame_is_portrait() else 240)
    safe = int(_content_bottom()) - 24 if frame_is_portrait() else None
    for ln in _whatis_wrap(draw, text, size, max_w, True) or [text]:
        if safe is not None and y + lh > safe:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("hook", "height", size)
            break
        tw = _whatis_length(draw, ln, size, True)
        _draw_whatis_text(draw, ((W - tw) / 2, y), ln, size, theme["navy"], True)
        y += lh
    return y


def _render_whatis_title(draw: Any, beat: dict[str, Any], lesson: dict[str, Any], code: str, theme: dict[str, Any], second: str | None) -> None:
    """Title card. English stays on the shared card. Chinese sits under it in navy."""
    title = field_native(beat, "title", code) or field_native(lesson, "title", code) or ""
    if not second and not any(_whatis_punct(ch) for ch in title):
        render_title_card(draw, beat, lesson, code, theme, second=None)
        return
    if second and code == "en":
        render_title_card(draw, beat, lesson, code, theme, second=None)
        other = field_native(beat, "title", second) or field_native(lesson, "title", second)
        if other:
            sub = 56 if frame_is_portrait() else 64
            _paint_centered_whatis(draw, other, theme, _gold_rule_bottom(draw, theme) + 36, sub)
        return
    portrait = frame_is_portrait()
    max_w = int(W) - (160 if portrait else 200)
    hook_floor = readable_floor("hook") if portrait else 88
    max_lines = 4 if portrait else 3
    max_h = (int(_content_bottom()) - 220) if portrait else None
    size, lines = _fit_whatis_lines(
        draw, title, max_w, SCALE["hook"], hook_floor, max_lines, True, role="hook", max_h=max_h,
    )
    top = _title_card_top(int(size * 1.08) * max(1, len(lines)) + 36)
    for ln in lines:
        tw = _whatis_length(draw, ln, size, True)
        _draw_whatis_text(draw, ((W - tw) / 2, top), ln, size, theme["navy"], True)
        top += int(size * 1.08)
    draw.rectangle([(W - 140) / 2, top + 18, (W + 140) / 2, top + 26], fill=theme["gold"])
    if not second:
        return
    other = field_native(beat, "title", second) or field_native(lesson, "title", second)
    if other:
        sub = 56 if portrait else 64
        _paint_centered_whatis(draw, other, theme, top + 26 + 36, sub)


def render_whatis(draw: Any, beat: dict[str, Any], lesson: dict[str, Any], visual: str, code: str, theme: dict[str, Any], second: str | None, index: int, n: int, stage: int | None = None) -> None:
    """Opt-in What-is cards. Existing visuals never enter this function."""
    if visual == "whatis_title":
        _render_whatis_title(draw, beat, lesson, code, theme, second)
    elif visual == "whatis_definition":
        _render_whatis_statement(
            draw, theme, _whatis_role(beat, visual, code, second),
            field2(beat, "sentence", code, second), 72, 60, 5,
        )
    elif visual == "whatis_example":
        _render_whatis_example(draw, beat, code, theme, second)
    elif visual == "whatis_contrast":
        _render_whatis_contrast(draw, beat, code, theme, second, stage)
    elif visual == "whatis_takeaway":
        _render_whatis_statement(
            draw, theme, _whatis_role(beat, visual, code, second),
            field2(beat, "rule", code, second), 72, 56, 4,
        )
    _draw_whatis_footer(draw, beat, lesson, code, theme, second, index, n)


def _close_image(image: Image.Image | None) -> None:
    if image is not None:
        image.close()


def _open_still(path: Path, bg: tuple) -> Image.Image:
    from PIL import ImageOps

    raw = art = rgba = plate = composed = None
    rgb = None
    try:
        raw = Image.open(path)
        try:
            art = ImageOps.exif_transpose(raw)
        except Exception:
            art = raw.copy()
        art.load()
        rgba = art.convert("RGBA")
        plate = Image.new("RGBA", rgba.size, (int(bg[0]), int(bg[1]), int(bg[2]), 255))
        composed = Image.alpha_composite(plate, rgba)
        rgb = composed.convert("RGB")
        rgb.load()
        return rgb
    except Exception:
        _close_image(rgb)
        raise
    finally:
        for handle in (raw, art, rgba, plate, composed):
            if handle is not None and handle is not rgb:
                _close_image(handle)


def _still_title_top(beat: dict[str, Any], code: str, second: str | None) -> int:
    """Title sits under the kicker chip. Focus has no chip, so the title starts higher."""
    if _FOCUS.get():
        return 48
    kicker = resolve_kicker(beat, code)
    if second:
        other = resolve_kicker(beat, second)
        if other and other != kicker:
            kicker = f"{kicker}  {other}" if kicker else other
    return 112 if kicker else 64


def _paint_compact_title(draw: Any, title: str, theme: dict[str, Any], top: int) -> int:
    """Navy title on the cream field, then a short gold underline.

    Returns the y where the picture may start. No full-width band.
    """
    left = 64
    max_w = W - 160
    primary, secondary = _split_pair(title)
    if not primary and not secondary:
        return top
    y = top
    p_lines: list[str] = []
    s_lines: list[str] = []
    size = 0
    sub_size = 0
    line_h = 0
    sub_h = 0
    if primary:
        if frame_is_portrait():
            cap = 56 if any(is_cjk(ch) for ch in primary) else 64
            still_min = 36
        else:
            cap = 50 if any(is_cjk(ch) for ch in primary) else 56
            still_min = 32
        font = fit_font(draw, primary, cap, max_w, bold=True, min_size=still_min, max_lines=2, role="still_title")
        size = int(getattr(font, "size", cap) or cap)
        p_lines = wrap(draw, primary, font, max_w, True) or [sanitize(primary)]
        if len(p_lines) > 2:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("still_title", "lines", size)
        line_h = int(size * _line_factor(primary))
    if secondary:
        cap = 30 if any(is_cjk(ch) for ch in secondary) else 34
        font = fit_font(draw, secondary, cap, max_w, bold=False, min_size=32 if not frame_is_portrait() else 28, max_lines=2, role="title_sub")
        sub_size = int(getattr(font, "size", cap) or cap)
        s_lines = wrap(draw, secondary, font, max_w, False) or [sanitize(secondary)]
        if len(s_lines) > 2:
            from slides.fit import _record_layout_overflow
            _record_layout_overflow("title_sub", "lines", sub_size)
        sub_h = int(sub_size * _line_factor(secondary))
    gap = 6 if s_lines else 0
    block = line_h * len(p_lines) + gap + sub_h * len(s_lines)
    layout = fitted_pair_layout(
        p_lines, s_lines, size or sub_size, sub_size, line_h or sub_h, sub_h, gap, True,
        role="still_title", primary=primary, secondary=secondary,
    )
    layout["h"] = int(block)
    paint_pair(
        draw, (left, y, left + max_w, y + max(block, 1)), layout,
        theme["navy"], theme["navy"], align="left", valign="top",
    )
    y += block
    y += 12
    draw.rectangle([left, y, left + 168, y + 6], fill=theme["gold"])
    return y + 6 + 18


def _paint_muted_line(draw: Any, text: str, x: int, y: int, max_w: int, theme: dict[str, Any]) -> None:
    label = sanitize(text or "").strip()
    if not label or max_w < 40:
        return
    floor = readable_floor("caption")
    font = fit_font(draw, label, 28, max_w, False, floor, 2, role="caption")
    size = int(getattr(font, "size", floor) or floor)
    lines = wrap(draw, label, font, max_w, False) or [label]
    yy = y
    for ln in lines:
        draw_mixed(draw, (x, yy), ln, size, theme["muted"], bold=False)
        yy += int(size * 1.18)


def _still_note(beat: dict[str, Any], code: str, second: str | None) -> str:
    """One muted line. caption_* wins; footer_* is the fallback."""
    caption = field2(beat, "caption", code, second)
    if caption:
        return caption
    return field2(beat, "footer", code, second)


def _paste_contained(base: Image.Image, draw: Any, art: Image.Image, box: Any, theme: dict[str, Any]) -> Any:
    """Contain-fit art in box (x, y, w, h). The rounded frame hugs the picture."""
    x0, y0, box_w, box_h = box
    if box_w < 8 or box_h < 8 or art.width < 1 or art.height < 1:
        return None
    dst_w, dst_h = _contain_size(art.width, art.height, box_w, box_h)
    x = int(x0 + (box_w - dst_w) // 2)
    y = int(y0 + (box_h - dst_h) // 2)
    resample = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
    resized = frame = mask = None
    try:
        resized = art.resize((dst_w, dst_h), resample)
        frame = resized.convert("RGBA")
        radius = min(22, max(4, min(dst_w, dst_h) // 10))
        mask = Image.new("L", (dst_w, dst_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, dst_w - 1, dst_h - 1], radius=radius, fill=255)
        base.paste(frame, (x, y), mask)
        draw.rounded_rectangle(
            [x, y, x + dst_w - 1, y + dst_h - 1],
            radius=radius,
            outline=theme["navy"],
            width=4,
        )
        return x, y, dst_w, dst_h
    finally:
        closed: list[Image.Image] = []
        for handle in (frame, resized, mask):
            if handle is not None and all(handle is not seen for seen in closed):
                closed.append(handle)
                _close_image(handle)


def render_still_image(draw: Any, beat: dict[str, Any], code: str, y: int, theme: dict[str, Any], stage: int | None = None, second: str | None = None, lesson: dict[str, Any] | None=None) -> None:
    """Official still art. Compact navy title on cream, then the picture.

    There is no navy title band, so the art stays large. The picture uses one
    scale, stays centered, and is not cropped or stretched. `stage` is ignored.
    """
    del stage, y
    holder = lesson or {}
    title = field2(beat, "title", code, second) or field2(holder, "title", code, second)
    top = _paint_compact_title(draw, title, theme, _still_title_top(beat, code, second))
    note = _still_note(beat, code, second)
    # Half the frame stroke stays inside the teaching area.
    bottom = _content_bottom() - 2
    reserve = 46 if note else 0
    if reserve and bottom - top - reserve < 160:
        reserve = 0
        note = ""
    left, right = 64, W - 64
    box_h = bottom - reserve - top
    path, err = resolve_still_image(beat.get("image"), lesson_yaml(holder))
    if path is None:
        raise ValueError(err or "still_image image file was not found.")
    art = None
    try:
        try:
            art = _open_still(path, theme["bg"])
        except OSError as exc:
            raise ValueError(f"still_image image could not be read ({path.name}).") from exc
        base = getattr(draw, "_vf_img", None)
        placed = None
        if base is not None and box_h >= 8:
            placed = _paste_contained(base, draw, art, (left, top, right - left, box_h), theme)
        if note and placed is not None:
            frame_x, frame_y, _frame_w, frame_h = placed
            cap_y = frame_y + frame_h + 12
            if cap_y + 36 <= _content_bottom():
                _paint_muted_line(draw, note, frame_x, cap_y, max(40, right - frame_x), theme)
    finally:
        _close_image(art)


def render_video_clip(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None,
    code: str,
    theme: dict[str, Any],
    second: str | None = None,
    index: int = 1,
    n: int = 1,
) -> Image.Image:
    """Static backdrop for a video_clip beat. The movie is composited later."""
    from video_clip import paint_video_clip_backdrop

    image, _box = paint_video_clip_backdrop(
        beat, lesson, code=code, second=second, theme=theme, index=index, n=n,
    )
    return image


def render_deck_slide(canvas: Image.Image, beat: dict[str, Any], lesson: dict[str, Any],
                      theme: dict[str, Any], stage: int | None = None) -> None:
    """Paint an imported slide, using the last reveal for the finished still."""
    images = deck_images(beat)
    base = next(iter(images.values()), None)
    raw = images.get(stage or max(images, default=0), base)
    path, err = resolve_still_image(raw, lesson_yaml(lesson))
    if path is None:
        raise ValueError(err.replace("still_image", "deck_slide", 1))
    _paste_deck_slide(canvas, path, theme)


def deck_slide_problems(beat: dict[str, Any], yaml_path: Path | None = None) -> list[str]:
    """Check every imported picture, including overlays not selected for painting."""
    if beat.get("visual") != "deck_slide":
        return []
    images = deck_images(beat)
    problems: list[str] = []
    if not images:
        problems.append("deck_slide missing image.")
    for key in beat:
        if isinstance(key, str) and re.fullmatch(r"s\d+_image", key) and not re.fullmatch(r"s[1-8]_image", key):
            problems.append(f"deck_slide {key} is outside the supported range s1_image..s8_image.")
    for stage, raw in images.items():
        name = f"s{stage}_image" if stage else "image"
        path, err = resolve_still_image(raw, yaml_path)
        if err:
            problems.append(err.replace("still_image image", f"deck_slide {name}", 1))
        elif path is not None and not _still_image_opens(path):
            problems.append(f"deck_slide {name} could not be read ({path.name}).")
    return problems


def _paste_deck_slide(canvas: Image.Image, path: Path, theme: dict[str, Any]) -> None:
    from mux import caption_safe_top

    margin = 24
    safe = caption_safe_top(canvas.height)
    try:
        art = _open_still(path, theme["bg"])
    except OSError as exc:
        raise ValueError(f"deck_slide image could not be read ({path.name}).") from exc
    with closing(art):
        w, h = _contain_size(art.width, art.height, canvas.width - 2 * margin, safe - 2 * margin)
        x = (canvas.width - w) // 2
        y = (safe - h) // 2
        with closing(art.resize((w, h), Image.Resampling.LANCZOS)) as resized:
            canvas.paste(resized, (x, y))
    ImageDraw.Draw(canvas).rectangle((x - 1, y - 1, x + w, y + h), outline=theme["muted"])


RENDERERS: dict[str, Any] = {
    "title_card": render_title_card,
    "definition_card": render_definition,
    "two_column": render_two_column,
    "takeaway": render_takeaway,
    "formula": render_formula,
    "example": render_example,
    "three_column": render_three_column,
    "big_number": render_big_number,
    "steps": render_steps,
    "module_open": render_module_open,
    "module_close": render_module_close,
    "payoff_matrix": render_payoff_matrix,
    "table_grid": render_table_grid_fitted,
    "series": render_series,
    "rank_line": render_rank_line,
    "freq_bars": render_freq_bars,
    "balance_line": render_balance_line,
    "box_line": render_box_line,
    "dev_bars": render_dev_bars,
    "ratio_bars": render_ratio_bars,
    "quad_scatter": render_quad_scatter,
    "pair": render_pair,
    "pair_chart": render_pair_chart,
    "pair_box": render_pair_box,
    "pair_slope": render_pair_slope,
    "redraw": render_redraw,
    "turns": render_turns,
    "shrink": render_shrink,
    "mix": render_mix,
    "coin": render_coin,
    "schematic_chart": render_schematic_chart,
    "dag": render_dag,
    "still_image": render_still_image,
}


def _whatis_contrast_visible(beat: dict[str, Any], stage: int | None) -> tuple[bool, bool]:
    """(show what, show not). An unstaged card shows the finished pair."""
    n = _whatis_contrast_stages(beat)
    if stage in (None, 0) or n < 2:
        return True, True
    st = int(stage)
    if n == 2:
        return True, st >= 2
    if st <= 1:
        return True, False
    if st == 2:
        return True, True
    return False, True


def render_beat(
    beat: dict[str, Any],
    lesson: dict[str, Any] | None,
    index: int,
    n: int,
    lang_labels: str = "en",
    theme: dict[str, Any] | None = None,
    stage: int | None = None,
    second_lang: str | None = None,
) -> Image.Image:
    theme = theme or load_theme(None)
    lesson = lesson or {}
    focus = str((lesson or {}).get("slide_style") or "").strip().lower() == "focus"
    token = _FOCUS.set(focus)
    beat_token = lang_token = second_token = lesson_token = clear_token = None
    frame_cm = use_frame(frame_spec_for_lesson(lesson))
    frame_cm.__enter__()
    img = None
    try:
        if focus:
            theme = {**theme, "focus_layout": True, "blobs": False, "corner": False}
        visual = beat.get("visual", "definition_card")
        code = label_code(lang_labels)
        second = label_code(second_lang) if second_lang else None
        if second == code:
            second = None
        beat_token = _SLIDE_BEAT.set(str(beat.get("id") or ""))
        lang_token = _SLIDE_LANG.set(code or "")
        second_token = _SLIDE_SECOND.set(second or "")
        lesson_token = _SLIDE_LESSON.set(str((lesson or {}).get("id") or ""))
        clear_token = _SLIDE_CLEAR_CAPTION.set(bool(beat.get("clear_caption")))
        if visual == "deck_slide":
            img = Image.new("RGB", (int(W), int(H)), theme["bg"])
            render_deck_slide(img, beat, lesson, theme, stage)
            return img
        if visual == "video_clip":
            img = render_video_clip(beat, lesson, code, theme, second, index, n)
            return img
        img, draw = new_canvas(theme)
        if visual in WHATIS_VISUALS:
            render_whatis(draw, beat, lesson, visual, code, theme, second, index, n, stage)
            return img
        foot = field_native(lesson, "title", code) or field(lesson, "title", code) or lesson.get("id") or ""
        if not focus:
            draw_footer(draw, foot, index, n, theme)
        if visual == "title_card":
            render_title_card(draw, beat, lesson, code, theme, second=second)
            return img
        if visual == "module_open":
            render_module_open(draw, beat, lesson, code, theme, second=second)
            return img
        if visual == "module_close":
            render_module_close(draw, beat, lesson, code, theme, second=second)
            return img
        kicker = resolve_kicker(beat, code)
        if second:
            other_k = resolve_kicker(beat, second)
            if other_k and other_k != kicker:
                kicker = f"{kicker}  {other_k}" if kicker else other_k
        if not focus:
            draw_kicker(draw, kicker, theme)
        if visual == "still_image":
            # Compact title on the cream field. The navy title band would shrink the art.
            renderer = RENDERERS.get(visual)
            if renderer:
                renderer(
                    draw, beat, code, 0, theme,
                    stage=None if not stage else stage,
                    second=second,
                    lesson=lesson,
                )
            return img
        title = field2(beat, "title", code, second) or field2(lesson, "title", code, second)
        y = draw_focus_title(draw, title, theme) if focus else draw_title(draw, title, theme)
        renderer = RENDERERS.get(visual)
        if renderer and renderer is not render_title_card:
            renderer(draw, beat, code, y, theme, stage=None if not stage else stage, second=second)
        elif beat.get("formula"):
            render_formula(draw, beat, code, y, theme, stage=None if not stage else stage, second=second)
        return img
    finally:
        if img is not None:
            from slides.fit import record_caption_collision, record_painted_collision
            record_caption_collision(img)
            record_painted_collision(img, theme)
        if second_token is not None:
            _SLIDE_SECOND.reset(second_token)
        if lang_token is not None:
            _SLIDE_LANG.reset(lang_token)
        if beat_token is not None:
            _SLIDE_BEAT.reset(beat_token)
        if lesson_token is not None:
            _SLIDE_LESSON.reset(lesson_token)
        if clear_token is not None:
            _SLIDE_CLEAR_CAPTION.reset(clear_token)
        _FOCUS.reset(token)
        frame_cm.__exit__(None, None, None)
