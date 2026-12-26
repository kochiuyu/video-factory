#!/usr/bin/env python3
"""YouTube covers. Topic, slide language, speech language.

Default landscape stays 1920×1080. A lesson ``format`` of ``9:16`` or
``portrait`` paints a 1080×1920 cover.
"""

from __future__ import annotations

import argparse
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, ImageDraw, ImageFont

_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)

ROOT = Path(__file__).resolve().parents[1]
W, H = 1920, 1080
PORTRAIT_W, PORTRAIT_H = 1080, 1920

NAVY = "#0B1F3A"
GOLD = "#C4A35A"
CREAM = "#F7F4EE"
INK = "#141C28"
WHITE = "#FFFFFF"

LATIN = ROOT / "fonts" / "LatinFallback-Bold.ttf"
CJK = ROOT / "fonts" / "CJKFallback.ttf"

SPEECH = {
    "en": ("SPEECH", "English"),
    "zh": ("语音", "普通话"),
    "zh_cn": ("语音", "普通话"),
    "hk": ("語音", "粵語"),
    "zh_hk": ("語音", "粵語"),
}
SLIDES = {
    "en": ("English", "English"),
    "zh": ("Simplified Chinese", "简体中文"),
    "zh_cn": ("Simplified Chinese", "简体中文"),
    "hk": ("Traditional Chinese", "繁體中文"),
    "zh_hk": ("Traditional Chinese", "繁體中文"),
    "en+zh": ("English + Simplified", "English + 简体"),
    "zh+en": ("Simplified + English", "简体 + English"),
    "en+hk": ("English + Traditional", "English + 繁體"),
    "hk+en": ("Traditional + English", "繁體 + English"),
    "zh+hk": ("Simplified + Traditional", "简体 + 繁體"),
    "hk+zh": ("Traditional + Simplified", "繁體 + 简体"),
    "en+zh_hk": ("English + Traditional", "English + 繁體"),
    "zh_hk+en": ("Traditional + English", "繁體 + English"),
    "zh+zh_hk": ("Simplified + Traditional", "简体 + 繁體"),
    "zh_hk+zh": ("Traditional + Simplified", "繁體 + 简体"),
}


@lru_cache(maxsize=128)
def _load_font(path_str: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path_str, size)


def font(size: int, cjk: bool = False) -> ImageFont.FreeTypeFont:
    path = CJK if cjk else LATIN
    return _load_font(str(path), int(size))


def is_cjk(ch: str) -> bool:
    return "\u4e00" <= ch <= "\u9fff" or ch in "，。？！、；：「」『』（）"


def has_cjk(text: str) -> bool:
    return any(is_cjk(ch) for ch in text)


def draw_mixed(draw, xy, text, size, fill):
    """Latin glyphs from the Latin face, CJK glyphs from the CJK face."""
    x, y = xy
    run, cjk = "", None
    line_cjk = has_cjk(text)
    def flush():
        nonlocal x, run, cjk
        if not run:
            return
        face = font(size, cjk=bool(cjk))
        dy = 0
        if not cjk and line_cjk:
            # Put Latin / digits on the CJK baseline instead of their own ascent.
            dy = font(size, cjk=True).getmetrics()[0] - face.getmetrics()[0]
        draw.text((x, y + dy), run, font=face, fill=fill)
        x += draw.textlength(run, font=face)
        run = ""
    for ch in text:
        this = is_cjk(ch)
        if cjk is None:
            cjk = this
        if this != cjk:
            flush()
            cjk = this
        run += ch
    flush()


def mixed_textlength(draw, text: str, size: int) -> float:
    """Width of text using the same face-per-run rules as draw_mixed."""
    total = 0.0
    run, cjk = "", None

    def flush():
        nonlocal total, run, cjk
        if not run:
            return
        face = font(size, cjk=bool(cjk))
        total += draw.textlength(run, font=face)
        run = ""

    for ch in text:
        this = is_cjk(ch)
        if cjk is None:
            cjk = this
        if this != cjk:
            flush()
            cjk = this
        run += ch
    flush()
    return total


# Closing marks stay with the previous unit; opening marks stay with the next.
_NO_LINE_START = set("，。？！、；：」』）〕〉》］｝,.!?;:%)]}…")
_NO_LINE_END = set("「『（〔〈《［｛([{")
_BREAK_AFTER = set("，。？！、；：,.!?;:)]}」』）")


def _face_size(face: ImageFont.FreeTypeFont) -> int:
    return int(getattr(face, "size", 32) or 32)


def _breakable_cjk(ch: str) -> bool:
    """True for characters that may wrap individually, including fullwidth marks."""
    if is_cjk(ch):
        return True
    code = ord(ch)
    return (
        0x3000 <= code <= 0x303F
        or 0xFF00 <= code <= 0xFFEF
        or ch in "—–…·•"
    )


def _wrap_units(text: str) -> list[str]:
    """Split mixed-script text into wrap units.

    Latin / digit runs stay together, each CJK-like character is its own unit,
    and kinsoku glue keeps closing punctuation off the start of a line.
    """
    raw: list[str] = []
    buf = ""
    for ch in text:
        if ch.isspace() or _breakable_cjk(ch):
            if buf:
                raw.append(buf)
                buf = ""
            raw.append(ch)
        else:
            buf += ch
    if buf:
        raw.append(buf)

    units: list[str] = []
    pending_open = ""
    for unit in raw:
        if pending_open:
            unit = pending_open + unit
            pending_open = ""
        if unit in _NO_LINE_END:
            pending_open = unit
            continue
        if units and unit and unit[0] in _NO_LINE_START:
            units[-1] += unit
            continue
        units.append(unit)
    if pending_open:
        if units:
            units[-1] += pending_open
        else:
            units.append(pending_open)
    return units


def _break_long_token(
    draw: ImageDraw.ImageDraw,
    token: str,
    size: int,
    width: int,
) -> list[str]:
    """Hard-wrap a token that is wider than the safe title width."""
    if not token:
        return []
    if mixed_textlength(draw, token, size) <= width:
        return [token]
    lines: list[str] = []
    cur = ""
    for ch in token:
        trial = cur + ch
        if cur and mixed_textlength(draw, trial, size) > width:
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def wrap(draw: ImageDraw.ImageDraw, text: str, face: ImageFont.FreeTypeFont, width: int) -> list[str]:
    """Wrap text to ``width`` using the same mixed-script measure as painting."""
    size = _face_size(face)
    if not text:
        return [text]
    if mixed_textlength(draw, text, size) <= width:
        return [text]

    # Latin titles keep word wrapping so existing covers stay on the same breaks.
    if not has_cjk(text) and not any(_breakable_cjk(ch) for ch in text):
        lines: list[str] = []
        cur = ""
        for word in text.split():
            trial = word if not cur else f"{cur} {word}"
            if mixed_textlength(draw, trial, size) <= width:
                cur = trial
                continue
            if cur:
                lines.append(cur)
            if mixed_textlength(draw, word, size) <= width:
                cur = word
            else:
                pieces = _break_long_token(draw, word, size, width)
                lines.extend(pieces[:-1])
                cur = pieces[-1] if pieces else word
        if cur:
            lines.append(cur)
        return lines or [text]

    lines = []
    cur_units: list[str] = []
    cur = ""
    for unit in _wrap_units(text):
        if unit.isspace() and not cur:
            continue
        trial = f"{cur}{unit}"
        measure = trial.rstrip()
        if not cur:
            if unit.isspace():
                continue
            if mixed_textlength(draw, unit, size) <= width:
                cur_units = [unit]
                cur = unit
            else:
                pieces = _break_long_token(draw, unit, size, width)
                lines.extend(pieces[:-1])
                cur = pieces[-1] if pieces else unit
                cur_units = [cur] if cur else []
            continue
        if mixed_textlength(draw, measure, size) <= width:
            cur_units.append(unit)
            cur = trial
            continue
        cut = len(cur_units)
        for k in range(len(cur_units) - 1, 0, -1):
            prev = cur_units[k - 1]
            if prev[-1:] in _BREAK_AFTER or prev[-1:].isspace():
                cut = k
                break
        head = "".join(cur_units[:cut]).rstrip()
        tail_units = cur_units[cut:]
        if head:
            lines.append(head)
        cur_units = tail_units + ([] if unit.isspace() else [unit])
        while cur_units and cur_units[0].isspace():
            cur_units = cur_units[1:]
        cur = "".join(cur_units)
        while cur_units and mixed_textlength(draw, cur.rstrip(), size) > width:
            if len(cur_units) == 1:
                pieces = _break_long_token(draw, cur_units[0], size, width)
                lines.extend(pieces[:-1])
                cur = pieces[-1] if pieces else cur_units[0]
                cur_units = [cur] if cur else []
                break
            lines.append("".join(cur_units[:-1]).rstrip())
            cur_units = cur_units[-1:]
            cur = cur_units[0]
        if cur_units and mixed_textlength(draw, cur.rstrip(), size) > width:
            pieces = _break_long_token(draw, cur.rstrip(), size, width)
            lines.extend(piece for piece in pieces[:-1] if piece)
            cur = pieces[-1] if pieces else ""
            cur_units = [cur] if cur else []
    if cur.strip():
        lines.append(cur.rstrip())
    return lines or [text]


def _legacy_lang_tag() -> bool:
    return os.environ.get("VF_LEGACY_LANG_TAG", "").strip().lower() in {"1", "true", "yes", "on"}


def _langs(slide: str) -> list[str]:
    """Ordered slide languages. First is the speech language, second sits below."""
    parts = [p for p in (slide or "en").split("+") if p]
    return parts or ["en"]


def _text(lesson: dict, stem: str, code: str) -> str:
    if code in {"zh", "zh_cn"}:
        return lesson.get(f"{stem}_zh") or ""
    if code in {"hk", "zh_hk"}:
        return lesson.get(f"{stem}_zh_hk") or lesson.get(f"{stem}_zh") or ""
    return lesson.get(f"{stem}_en") or ""


def title_for(lesson: dict, slide: str) -> str:
    """Speech language on top, secondary language underneath, as on the slides."""
    lines = [_text(lesson, "title", code) for code in _langs(slide)]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines) or lesson.get("id") or ""


def cover_size(
    lesson: dict | None = None,
    size: tuple[int, int] | None = None,
    frame_spec: Any = None,
) -> tuple[int, int]:
    """Pixel size for a cover.

    Explicit ``size`` or ``frame_spec`` wins. Otherwise the lesson format
    selects 1080×1920 for ``9:16`` / ``portrait`` and 1920×1080 otherwise.
    """
    if size is not None:
        return int(size[0]), int(size[1])
    if frame_spec is not None:
        return int(frame_spec.width), int(frame_spec.height)
    from slides.spec import frame_spec_for_lesson

    spec = frame_spec_for_lesson(lesson if isinstance(lesson, dict) else {})
    return int(spec.width), int(spec.height)


def title_wrap_width(width: int, height: int) -> int:
    """Safe title width: 1680 on 16:9, canvas minus 64 px margins on 9:16."""
    if height > width:
        return max(1, width - 128)
    return 1680


def _lines_fit_width(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    size: int,
    wrap_w: int,
) -> bool:
    return all(mixed_textlength(draw, line, size) <= wrap_w + 1e-6 for line in lines)


def _orphan_last_line(lines: list[str]) -> bool:
    """True when a wrap leaves a tiny trailing fragment such as ``吗？``."""
    if len(lines) < 2:
        return False
    last = lines[-1].strip()
    if not last:
        return True
    if len(last) <= 2:
        return True
    return all(ch in _NO_LINE_START or ch.isspace() for ch in last)


def _rows_height(rows: list[tuple[str, int]], gap: int) -> int:
    if not rows:
        return 0
    return sum(size + gap for _, size in rows) - gap


def _blocks_height(
    blocks: list[list[tuple[str, int]]],
    gap: int,
    rule_gap: int,
) -> int:
    if not blocks:
        return 0
    total = sum(_rows_height(rows, gap) for rows in blocks)
    if len(blocks) > 1:
        total += rule_gap
    return total


def _wrap_title_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    size: int,
    wrap_w: int,
) -> list[str]:
    face = font(size, cjk=has_cjk(text))
    lines = wrap(draw, text, face, wrap_w)
    fitted: list[str] = []
    for line in lines:
        if mixed_textlength(draw, line, size) <= wrap_w + 1e-6:
            fitted.append(line)
        else:
            fitted.extend(_break_long_token(draw, line, size, wrap_w))
    return fitted or [text]


def _title_blocks(
    draw: ImageDraw.ImageDraw,
    raw: str,
    wrap_w: int = 1680,
    start_cjk: int = 112,
    start_latin: int = 132,
    min_fit: int = 64,
    floor: int = 64,
    max_lines: int = 2,
    overflow_lines: int = 3,
    floor_size: int = 120,
    max_height: int | None = None,
    gap: int = 16,
    rule_gap: int = 28,
) -> list[list[tuple[str, int]]]:
    """Fit every title line inside the safe width, then the vertical band."""
    blocks: list[list[tuple[str, int]]] = []
    hard_floor = max(28, min(floor, min_fit) - 16)
    for block in [ln for ln in raw.split("\n") if ln.strip()]:
        start = start_cjk if has_cjk(block) else start_latin
        chosen: list[tuple[str, int]] | None = None
        for size in range(start, min_fit - 1, -4):
            lines = _wrap_title_lines(draw, block, size, wrap_w)
            rows = [(line, size) for line in lines]
            height_ok = max_height is None or _rows_height(rows, gap) <= max_height
            if (
                len(lines) <= max_lines
                and _lines_fit_width(draw, lines, size, wrap_w)
                and height_ok
                and not _orphan_last_line(lines)
            ):
                chosen = rows
                break
        if chosen is None:
            for size in range(min_fit, hard_floor - 1, -2):
                lines = _wrap_title_lines(draw, block, size, wrap_w)
                rows = [(line, size) for line in lines]
                height_ok = max_height is None or _rows_height(rows, gap) <= max_height
                if _lines_fit_width(draw, lines, size, wrap_w) and height_ok:
                    chosen = rows
                    break
        if chosen is None:
            size = hard_floor
            lines = _wrap_title_lines(draw, block, size, wrap_w)
            chosen = [(line, size) for line in lines]
        if chosen:
            blocks.append(chosen)
    if not blocks:
        return [[(raw, floor_size)]]

    if max_height is not None:
        raw_blocks = [ln for ln in raw.split("\n") if ln.strip()]
        guard = 0
        while _blocks_height(blocks, gap, rule_gap) > max_height and guard < 40:
            rebuilt: list[list[tuple[str, int]]] = []
            changed = False
            for block, rows in zip(raw_blocks, blocks):
                size = rows[0][1]
                if size <= hard_floor:
                    rebuilt.append(rows)
                    continue
                new_size = max(hard_floor, size - 2)
                lines = _wrap_title_lines(draw, block, new_size, wrap_w)
                rebuilt.append([(line, new_size) for line in lines])
                changed = True
            if not changed:
                break
            blocks = rebuilt
            guard += 1
    return blocks


def _portrait_header_bottom(
    draw: ImageDraw.ImageDraw,
    lesson: dict,
    slide: str,
    width: int,
) -> int:
    """Y just below the portrait kicker and lesson id, matching ``_paint_portrait``."""
    margin_x = 64
    wrap_w = width - 2 * margin_x
    lines = _course_lines(lesson, slide)
    kicker_size = 32 if len(lines) > 1 else 40
    y_kicker = 80
    for line in lines:
        face = font(kicker_size, cjk=has_cjk(line))
        y_kicker += (kicker_size + 10) * max(1, len(wrap(draw, line, face, wrap_w)))
    kicker_bottom = y_kicker + 8
    short = lesson.get("id", "")
    from youtube import legacy_series, series_number

    number = "" if legacy_series() else series_number(short)
    if number:
        short = f"{number} · {short}"
    id_size = 28
    while id_size > 20 and mixed_textlength(draw, short, id_size) > wrap_w:
        id_size -= 2
    id_y = kicker_bottom + 8
    return id_y + id_size + 36


def cover_title_layout(
    lesson: dict,
    slide: str,
    size: tuple[int, int] | None = None,
    frame_spec: Any = None,
) -> dict[str, Any]:
    """Measure the title lines that ``paint`` will draw for this cover."""
    width, height = cover_size(lesson, size=size, frame_spec=frame_spec)
    portrait = height > width
    wrap_w = title_wrap_width(width, height)
    # Measurement only needs a draw target; a tiny probe keeps corpus sweeps cheap.
    img = Image.new("RGB", (8, 8), NAVY)
    draw = ImageDraw.Draw(img)
    try:
        if portrait:
            header_bottom = _portrait_header_bottom(draw, lesson, slide, width)
            speech_kind, speech_name = _speech_chip(slide, _langs(slide)[0])
            chip_h = 112
            need = (
                mixed_textlength(draw, speech_kind, 26)
                + 24
                + mixed_textlength(draw, speech_name, 36)
                + 80
            )
            if need > wrap_w:
                chip_h = 148
            title_budget = max(1, (height - 96) - header_bottom - 40 - chip_h)
            blocks = _title_blocks(
                draw,
                title_for(lesson, slide),
                wrap_w=wrap_w,
                start_cjk=80,
                start_latin=88,
                min_fit=52,
                floor=48,
                max_lines=3,
                overflow_lines=4,
                floor_size=72,
                max_height=title_budget,
                gap=18,
                rule_gap=32,
            )
        else:
            title_budget = max(1, (height - 36 - 32 - 96) - 160)
            blocks = _title_blocks(
                draw,
                title_for(lesson, slide),
                wrap_w=wrap_w,
                max_height=title_budget,
            )
        lines: list[dict[str, Any]] = []
        overflow = 0
        for rows in blocks:
            for line, font_size in rows:
                painted = mixed_textlength(draw, line, font_size)
                left = (width - painted) / 2
                right = left + painted
                too_wide = painted > wrap_w + 1e-6 or left < -1e-6 or right > width + 1e-6
                if too_wide:
                    overflow += 1
                lines.append(
                    {
                        "text": line,
                        "size": font_size,
                        "width": painted,
                        "wrap_w": wrap_w,
                        "left": left,
                        "right": right,
                        "overflow": too_wide,
                    }
                )
        return {
            "width": width,
            "height": height,
            "wrap_w": wrap_w,
            "blocks": blocks,
            "lines": lines,
            "overflow_lines": overflow,
        }
    finally:
        img.close()


def paint(
    lesson: dict,
    slide: str,
    speech: str,
    size: tuple[int, int] | None = None,
    frame_spec: Any = None,
) -> Image.Image:
    width, height = cover_size(lesson, size=size, frame_spec=frame_spec)
    if height > width:
        return _paint_portrait(lesson, slide, speech, width, height)
    return _paint_landscape(lesson, slide, speech)


def _paint_landscape(lesson: dict, slide: str, speech: str) -> Image.Image:
    img = Image.new("RGB", (W, H), NAVY)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 22, H), fill=GOLD)

    def course_lines(slide_key: str) -> list[str]:
        lines = []
        for code in _langs(slide_key):
            if code in {"zh", "zh_cn"}:
                lines.append(lesson.get("course_zh") or "商务统计")
            elif code in {"hk", "zh_hk"}:
                lines.append(lesson.get("course_zh_hk") or "商務統計")
            else:
                lines.append((lesson.get("course_en") or "Business Statistics").upper())
        return lines or [(lesson.get("course_en") or "Business Statistics").upper()]

    lines = course_lines(slide)
    size = 36 if len(lines) > 1 else 44
    y0 = 36
    for i, line in enumerate(lines):
        draw_mixed(draw, (80, y0 + i * (size + 8)), line, size, GOLD)
    short = lesson.get("id", "")
    from youtube import legacy_series, series_number

    number = "" if legacy_series() else series_number(short)
    if number:
        # Same corner, same size: "1.09 · STAT-M01-T09-CV". Layout unchanged.
        short = f"{number} · {short}"
    short_w = draw.textlength(short, font=font(32))
    draw.text((W - 80 - short_w, 48), short, font=font(32), fill=GOLD)

    gap, rule_gap = 16, 28
    chip_h = 96
    title_top = 160
    title_bottom = H - 36 - 32 - chip_h
    blocks = _title_blocks(
        draw,
        title_for(lesson, slide),
        wrap_w=title_wrap_width(W, H),
        max_height=max(1, title_bottom - title_top),
        gap=gap,
        rule_gap=rule_gap,
    )
    mixed = len(blocks) > 1
    heights = [sum(size + gap for _, size in rows) - gap for rows in blocks]
    block_h = sum(heights) + (rule_gap if mixed else 0)
    y = max(160, (H - block_h) // 2 - 40)
    for bi, rows in enumerate(blocks):
        for line, size in rows:
            width = mixed_textlength(draw, line, size)
            draw_mixed(draw, ((W - width) / 2, y), line, size, WHITE)
            y += size + gap
        if mixed and bi == 0:
            rule_w = 1280
            draw.rectangle(((W - rule_w) / 2, y + 2, (W + rule_w) / 2, y + 8), fill=GOLD)
            y += rule_gap
    speech_kind, speech_name = SPEECH.get(speech, ("SPEECH", speech))
    parts = _langs(slide)
    if len(parts) == 2 and not _legacy_lang_tag():
        from langs import language_label

        label = language_label(parts[0], parts[1], "chip")
        if label and "：" not in label and not label.startswith("Speech:"):
            # Bilingual cells: the chip names narration and slides in one phrase.
            speech_kind = {"en": "LANGUAGE", "zh": "语言", "zh_cn": "语言"}.get(parts[0], "語言")
            speech_name = label
    chip_w = 720
    need = mixed_textlength(draw, speech_kind, 28) + 28 + mixed_textlength(draw, speech_name, 40) + 120
    chip_w = int(min(1500, max(chip_w, need)))
    x = (W - chip_w) / 2
    chip_y = y + 32
    draw.rounded_rectangle((x, chip_y, x + chip_w, chip_y + chip_h), radius=14, fill=CREAM)
    kind_w = mixed_textlength(draw, speech_kind, 28)
    name_size = 46
    while name_size > 30 and mixed_textlength(draw, speech_name, name_size) > chip_w - kind_w - 120:
        name_size -= 2
    name_w = mixed_textlength(draw, speech_name, name_size)
    row_w = kind_w + 28 + name_w
    left = x + (chip_w - row_w) / 2
    draw_mixed(draw, (left, chip_y + 28), speech_kind, 28, GOLD)
    draw_mixed(draw, (left + kind_w + 28, chip_y + 22), speech_name, name_size, INK)
    return img


def _course_lines(lesson: dict, slide_key: str) -> list[str]:
    lines = []
    for code in _langs(slide_key):
        if code in {"zh", "zh_cn"}:
            lines.append(lesson.get("course_zh") or "商务统计")
        elif code in {"hk", "zh_hk"}:
            lines.append(lesson.get("course_zh_hk") or "商務統計")
        else:
            lines.append((lesson.get("course_en") or "Business Statistics").upper())
    return lines or [(lesson.get("course_en") or "Business Statistics").upper()]


def _speech_chip(slide: str, speech: str) -> tuple[str, str]:
    speech_kind, speech_name = SPEECH.get(speech, ("SPEECH", speech))
    parts = _langs(slide)
    if len(parts) == 2 and not _legacy_lang_tag():
        from langs import language_label

        label = language_label(parts[0], parts[1], "chip")
        if label and "：" not in label and not label.startswith("Speech:"):
            speech_kind = {"en": "LANGUAGE", "zh": "语言", "zh_cn": "语言"}.get(parts[0], "語言")
            speech_name = label
    return speech_kind, speech_name


def _paint_portrait(
    lesson: dict,
    slide: str,
    speech: str,
    width: int,
    height: int,
) -> Image.Image:
    """Vertical 1080×1920 cover: stacked kicker, title, and language chip."""
    img = Image.new("RGB", (width, height), NAVY)
    draw = ImageDraw.Draw(img)
    rail = 16
    margin_x = 64
    draw.rectangle((0, 0, rail, height), fill=GOLD)

    lines = _course_lines(lesson, slide)
    kicker_size = 32 if len(lines) > 1 else 40
    y_kicker = 80
    wrap_w = width - 2 * margin_x
    for line in lines:
        face = font(kicker_size, cjk=has_cjk(line))
        for piece in wrap(draw, line, face, wrap_w):
            draw_mixed(draw, (margin_x, y_kicker), piece, kicker_size, GOLD)
            y_kicker += kicker_size + 10
    kicker_bottom = y_kicker + 8

    short = lesson.get("id", "")
    from youtube import legacy_series, series_number

    number = "" if legacy_series() else series_number(short)
    if number:
        short = f"{number} · {short}"
    id_size = 28
    while id_size > 20 and mixed_textlength(draw, short, id_size) > wrap_w:
        id_size -= 2
    short_w = mixed_textlength(draw, short, id_size)
    id_y = kicker_bottom + 8
    draw_mixed(draw, (width - margin_x - short_w, id_y), short, id_size, GOLD)
    header_bottom = id_y + id_size + 36

    speech_kind, speech_name = _speech_chip(slide, speech)
    chip_h = 112
    chip_max = wrap_w
    need = mixed_textlength(draw, speech_kind, 26) + 24 + mixed_textlength(draw, speech_name, 36) + 80
    chip_w = int(min(chip_max, max(min(640, chip_max), need)))
    stacked_chip = need > chip_max
    if stacked_chip:
        chip_h = 148
        chip_w = chip_max

    footer_reserve = 96
    gap, rule_gap = 18, 32
    title_budget = max(1, (height - footer_reserve) - header_bottom - 40 - chip_h)
    blocks = _title_blocks(
        draw,
        title_for(lesson, slide),
        wrap_w=wrap_w,
        start_cjk=80,
        start_latin=88,
        min_fit=52,
        floor=48,
        max_lines=3,
        overflow_lines=4,
        floor_size=72,
        max_height=title_budget,
        gap=gap,
        rule_gap=rule_gap,
    )
    mixed = len(blocks) > 1
    heights = [sum(size + gap for _, size in rows) - gap for rows in blocks]
    block_h = sum(heights) + (rule_gap if mixed else 0)

    stack_h = block_h + 40 + chip_h
    available_top = header_bottom
    available_bottom = height - footer_reserve
    y = available_top + max(0, (available_bottom - available_top - stack_h) // 2)
    if y + stack_h > available_bottom:
        y = max(available_top, available_bottom - stack_h)

    for bi, rows in enumerate(blocks):
        for line, size in rows:
            line_w = mixed_textlength(draw, line, size)
            draw_mixed(draw, ((width - line_w) / 2, y), line, size, WHITE)
            y += size + gap
        if mixed and bi == 0:
            rule_w = min(640, wrap_w)
            draw.rectangle(((width - rule_w) / 2, y + 2, (width + rule_w) / 2, y + 8), fill=GOLD)
            y += rule_gap

    chip_y = min(y + 40, height - footer_reserve - chip_h)
    x = (width - chip_w) / 2
    draw.rounded_rectangle((x, chip_y, x + chip_w, chip_y + chip_h), radius=16, fill=CREAM)
    if stacked_chip:
        kind_w = mixed_textlength(draw, speech_kind, 26)
        draw_mixed(draw, (x + (chip_w - kind_w) / 2, chip_y + 22), speech_kind, 26, GOLD)
        name_size = 40
        while name_size > 26 and mixed_textlength(draw, speech_name, name_size) > chip_w - 48:
            name_size -= 2
        name_w = mixed_textlength(draw, speech_name, name_size)
        draw_mixed(draw, (x + (chip_w - name_w) / 2, chip_y + 70), speech_name, name_size, INK)
    else:
        kind_w = mixed_textlength(draw, speech_kind, 26)
        name_size = 40
        while name_size > 26 and mixed_textlength(draw, speech_name, name_size) > chip_w - kind_w - 80:
            name_size -= 2
        name_w = mixed_textlength(draw, speech_name, name_size)
        row_w = kind_w + 24 + name_w
        left = x + (chip_w - row_w) / 2
        draw_mixed(draw, (left, chip_y + 36), speech_kind, 26, GOLD)
        draw_mixed(draw, (left + kind_w + 24, chip_y + 30), speech_name, name_size, INK)
    return img


def write_cover(
    lesson_path: Path,
    slide: str,
    speech: str,
    dest: Path,
    size: tuple[int, int] | None = None,
    frame_spec: Any = None,
    lesson: dict | None = None,
) -> Path:
    if lesson is None:
        lesson = yaml.load(lesson_path.read_text(encoding="utf-8"), Loader=_YAML_LOADER)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img = paint(lesson, slide, speech, size=size, frame_spec=frame_spec)
    try:
        img.save(dest, "PNG")
    finally:
        img.close()
    return dest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("lesson")
    parser.add_argument("--slide", default="en")
    parser.add_argument("--speech", default="en")
    parser.add_argument(
        "--out",
        default="",
        help="PNG file path. Default: <output root>/lessons/<id>/covers/<name>.png.",
    )
    args = parser.parse_args()
    lesson_path = Path(args.lesson)
    lesson = yaml.load(lesson_path.read_text(encoding="utf-8"), Loader=_YAML_LOADER)
    name = f"{lesson['id']}_slides-{args.slide}_speech-{args.speech}.png"
    if args.out:
        dest = Path(args.out)
    else:
        from catalog import out_root

        dest = out_root() / "lessons" / lesson["id"] / "covers" / name
    print(write_cover(lesson_path, args.slide, args.speech, dest, lesson=lesson))


if __name__ == "__main__":
    main()
