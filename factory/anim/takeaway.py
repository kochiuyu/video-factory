"""Takeaway text breaks and the shared takeaway grid."""

from __future__ import annotations

# Chinese takeaway lines break only on these marks. The mark stays with the
# left piece, so a word such as 剩下 or 一個 is never cut in half.
_CLAUSE_MARKS = set("，。！？、；：")


def takeaway_pieces(text: str) -> list[str]:
    """Pieces a takeaway line may break between.

    Chinese breaks only at punctuation. English breaks only at spaces.
    """
    raw = (text or "").strip()
    if not raw:
        return [" "]
    if any("\u4e00" <= ch <= "\u9fff" for ch in raw):
        parts: list[str] = []
        buf = ""
        for ch in raw:
            buf += ch
            if ch in _CLAUSE_MARKS:
                piece = buf.strip()
                if piece:
                    parts.append(piece)
                buf = ""
        if buf.strip():
            parts.append(buf.strip())
        return parts or [raw]
    import re

    # A month and its day stay one piece: "January 12", "February 2".
    # A year such as "January 2027" is four digits, so earlier lessons
    # still break between the month and the year.
    glued = re.sub(
        r"\b(January|February|March|April|May|June|July|August|September|October|November|December) (\d{1,2})\b",
        lambda match: match.group(1) + "\uE000" + match.group(2),
        raw,
    )
    return [word.replace("\uE000", " ") for word in glued.split() if word]


def takeaway_sentences(text: str) -> list[str]:
    """English sentence breaks. A decimal point inside $23.50 is not one.

    Chinese is returned whole. The caller breaks Chinese only at punctuation.
    """
    from mux import restore_clock_abbr, shield_clock_abbr

    raw = (text or "").strip()
    if not raw or any("\u4e00" <= ch <= "\u9fff" for ch in raw):
        return [raw] if raw else []
    shielded = shield_clock_abbr(raw)
    sentences: list[str] = []
    buf = ""
    for index, ch in enumerate(shielded):
        buf += ch
        nxt = shielded[index + 1] if index + 1 < len(shielded) else ""
        if ch in ".!?" and len(buf.strip()) > 1 and not (ch == "." and nxt.isdigit()):
            sentences.append(restore_clock_abbr(buf.strip()))
            buf = ""
    if buf.strip():
        sentences.append(restore_clock_abbr(buf.strip()))
    return sentences or [raw]


# Takeaway cards use one grid. The numbers are fractions of the frame, not
# positions picked per lesson. A row gap of 25% of the row height wins over
# the 80% visual fit, so neighbouring pictures cannot touch.
TAKEAWAY_SIDE = 0.08
TAKEAWAY_HEADING_BAND = 0.12
TAKEAWAY_VISUAL_SHARE = 0.40
TAKEAWAY_TEXT_SHARE = 0.60
TAKEAWAY_VISUAL_FIT = 0.80
TAKEAWAY_ROW_GAP = 0.25
TAKEAWAY_FONT_OF_ROW = 0.42
TAKEAWAY_MIN_PX_LANDSCAPE = 44  # at 1080p
TAKEAWAY_MIN_PX_PORTRAIT = 52  # at 1920 tall
TAKEAWAY_PORTRAIT_VISUAL = 0.45
# Gap between a landscape picture (labels included) and the text column, at 1080p.
TAKEAWAY_COLUMN_GAP_PX = 40
# Width budget for the shared body size. The longest spoken line in these
# lessons. Every language uses the size this line allows, so English is not
# a smaller face than Chinese.
TAKEAWAY_WIDTH_PROBE = "Touch each one once. One, two, three, four, five."
TAKEAWAY_HEADING_PROBE = "Find the ten first"


def takeaway_caption_px(pixel_width: int, pixel_height: int) -> int:
    """Pixels reserved under the card for a one-line caption chip.

    Landscape scales the 1080p chip. Portrait matches the pill that is actually
    drawn (size 42, a 3% bottom margin), so the rows are not stranded above a
    band the caption does not use.
    """
    from mux import CAPTION_BOTTOM_PAD, CAPTION_SIZE_MAX, CAPTION_VERTICAL_PAD

    pw = max(1, int(pixel_width))
    ph = max(1, int(pixel_height))
    if ph > pw:
        size = 42
        bottom = max(36, int(ph * 0.03))
        line_h = max(22, int(size * 1.28))
        pill = bottom + 2 * CAPTION_VERTICAL_PAD + line_h
        return pill + max(16, int(ph * 0.015))
    line_h = max(30, int(CAPTION_SIZE_MAX * 1.28))
    chip = CAPTION_BOTTOM_PAD + 2 * CAPTION_VERTICAL_PAD + line_h + 10
    return max(48, int(round(chip * ph / 1080)))


def takeaway_grid(pixel_width: int, pixel_height: int, n: int) -> dict:
    """Equal row cells for a takeaway, in Manim units and reference pixels.

    The safe box is the frame minus 8% on the left and right, minus a heading
    band, minus the caption band. The rows tile the band between those two,
    so the card fills that height. Landscape is a 40/60 column split. Portrait
    stacks the picture over the sentence inside each cell.
    """
    pw = max(1, int(pixel_width))
    ph = max(1, int(pixel_height))
    count = max(1, int(n))
    portrait = ph > pw
    fw = 8.0 * pw / float(ph)
    fh = 8.0
    side = TAKEAWAY_SIDE * fw
    left = -fw / 2 + side
    right = fw / 2 - side
    safe_w = right - left
    top = fh / 2
    heading_h = TAKEAWAY_HEADING_BAND * fh
    cap_px = takeaway_caption_px(pw, ph)
    cap_h = cap_px / float(ph) * fh
    bottom = -fh / 2 + cap_h
    rows_top = top - heading_h
    rows_h = rows_top - bottom
    cell_h = rows_h / count
    # Centred pictures with height <= 75% of the cell leave a 25% gap.
    visual_of_cell = min(TAKEAWAY_VISUAL_FIT, 1.0 - TAKEAWAY_ROW_GAP)
    if portrait:
        vis_w = safe_w
        text_w = safe_w
        vis_left = left
        text_left = left
    else:
        vis_w = TAKEAWAY_VISUAL_SHARE * safe_w
        text_w = TAKEAWAY_TEXT_SHARE * safe_w
        vis_left = left
        text_left = right - text_w
    cells = []
    for i in range(count):
        cell_top = rows_top - i * cell_h
        cell_bottom = cell_top - cell_h
        cells.append(
            {
                "left": left,
                "right": right,
                "top": cell_top,
                "bottom": cell_bottom,
                "cy": (cell_top + cell_bottom) / 2.0,
            }
        )
    unit = ph / fh
    row_px = cell_h * unit
    ref = 1920.0 if portrait else 1080.0
    floor_px = (TAKEAWAY_MIN_PX_PORTRAIT if portrait else TAKEAWAY_MIN_PX_LANDSCAPE) * (ph / ref)
    preferred_px = max(floor_px, TAKEAWAY_FONT_OF_ROW * row_px)
    return {
        "portrait": portrait,
        "left": left,
        "right": right,
        "top": top,
        "bottom": bottom,
        "heading_h": heading_h,
        "rows_top": rows_top,
        "rows_bottom": bottom,
        "cell_h": cell_h,
        "visual_of_cell": visual_of_cell,
        "vis_left": vis_left,
        "vis_w": vis_w,
        "text_left": text_left,
        "text_w": text_w,
        "cells": cells,
        "floor_px": floor_px,
        "preferred_px": preferred_px,
        "row_px": row_px,
        "pw": pw,
        "ph": ph,
        "fw": fw,
        "fh": fh,
        "unit": unit,
    }


