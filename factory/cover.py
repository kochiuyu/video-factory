#!/usr/bin/env python3
"""YouTube covers. Topic, slide language, speech language.

Default landscape stays 1920×1080. A lesson ``format`` of ``9:16`` or
``portrait`` paints a 1080×1920 cover.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, ImageDraw, ImageFont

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


def font(size: int, cjk: bool = False) -> ImageFont.FreeTypeFont:
    path = CJK if cjk else LATIN
    return ImageFont.truetype(str(path), size)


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


def wrap(draw: ImageDraw.ImageDraw, text: str, face: ImageFont.FreeTypeFont, width: int) -> list[str]:
    words = text.split()
    if has_cjk(text) and len(words) == 1:
        lines, cur = [], ""
        for ch in text:
            trial = cur + ch
            if draw.textlength(trial, font=face) <= width:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
        return lines or [text]
    lines, cur = [], ""
    for word in words:
        trial = word if not cur else f"{cur} {word}"
        if draw.textlength(trial, font=face) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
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


def _title_blocks(
    draw,
    raw: str,
    wrap_w: int = 1680,
    start_cjk: int = 112,
    start_latin: int = 132,
    min_fit: int = 64,
    floor: int = 64,
    max_lines: int = 2,
    overflow_lines: int = 3,
    floor_size: int = 120,
) -> list[list[tuple[str, int]]]:
    """Fit every word, including the question mark, into two lines."""
    blocks: list[list[tuple[str, int]]] = []
    for block in [ln for ln in raw.split("\n") if ln.strip()]:
        start = start_cjk if has_cjk(block) else start_latin
        chosen = None
        for size in range(start, min_fit - 1, -4):
            face = font(size, cjk=has_cjk(block))
            lines = wrap(draw, block, face, wrap_w)
            if len(lines) <= max_lines:
                chosen = [(line, size) for line in lines]
                break
        if chosen is None:
            size = floor
            face = font(size, cjk=has_cjk(block))
            chosen = [(line, size) for line in wrap(draw, block, face, wrap_w)[:overflow_lines]]
        if chosen:
            blocks.append(chosen)
    return blocks or [[(raw, floor_size)]]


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

    blocks = _title_blocks(draw, title_for(lesson, slide))
    mixed = len(blocks) > 1
    gap, rule_gap = 16, 28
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
    chip_w, chip_h = 720, 96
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
    )
    mixed = len(blocks) > 1
    gap, rule_gap = 18, 32
    heights = [sum(size + gap for _, size in rows) - gap for rows in blocks]
    block_h = sum(heights) + (rule_gap if mixed else 0)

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
) -> Path:
    lesson = yaml.safe_load(lesson_path.read_text(encoding="utf-8"))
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
    lesson = yaml.safe_load(lesson_path.read_text(encoding="utf-8"))
    name = f"{lesson['id']}_slides-{args.slide}_speech-{args.speech}.png"
    if args.out:
        dest = Path(args.out)
    else:
        from catalog import out_root

        dest = out_root() / "lessons" / lesson["id"] / "covers" / name
    print(write_cover(lesson_path, args.slide, args.speech, dest))


if __name__ == "__main__":
    main()
