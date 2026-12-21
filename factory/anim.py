#!/usr/bin/env python3
"""Opt-in animated scenes (Manim). Importing this module does not import Manim.

A lesson with no ``visual: animated`` beat never reaches this renderer.
Manim is an optional install (``requirements-manim.txt``).
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from cache import digest_obj, file_fingerprint
from scene_registry import (
    column_calc_plan,
    column_hop_script,
    label_lang,
    labels_for,  # noqa: F401  re-exported for tests and callers
    messy_spots,
    scene_problems,  # noqa: F401  re-exported for validate.py and tests
    scene_spec,
    ordinal_visits,
    schedule_marks,
    step_count,
    ordinal_columns,
    group_columns,
    track_columns,
    track_slots,
)

CREAM = "#F7F4EE"
NAVY = "#0B1F3A"
GREEN = "#1F8A4C"
GOLD = "#E0A83A"
WHITE = "#FFFFFF"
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


_FONTS: tuple[str, str] | None = None


class ManimNotInstalled(RuntimeError):
    """Raised only when a lesson actually asks for an animated scene."""


def frame_size(lesson: dict | None) -> tuple[int, int]:
    """Pixel size from the lesson. 16:9 unless the lesson opts into 9:16.

    PR 23 owns phone slide layout. This only reads ``format`` when it is
    already ``9:16`` and otherwise stays on the factory's 1920×1080 frame.
    """
    fmt = ""
    if isinstance(lesson, dict):
        fmt = str(lesson.get("format") or "").strip()
    if fmt == "9:16":
        return 1080, 1920
    return 1920, 1080


def anim_cache_dir(out_dir: Path, lesson: dict | None) -> Path:
    root = Path(out_dir)
    if frame_size(lesson) == (1080, 1920):
        return root / "9x16" / "anim"
    return root / "anim"


def step_durations(holds: list[float], still_idx: list[int], n: int) -> list[float]:
    """Seconds each animation step stays up. The sum equals the beat audio.

    ``still_idx`` is the stage index ``pages_for_stages`` already assigned to
    each caption card. The last step absorbs any rounding residual, which is
    where the breath and trailing silence sit. Audio is never shortened.
    """
    n = max(1, int(n))
    totals = [0.0] * n
    for idx, hold in zip(still_idx, holds):
        try:
            i = int(idx)
        except (TypeError, ValueError):
            i = 0
        if i < 0:
            i = 0
        if i >= n:
            i = n - 1
        totals[i] += float(hold)
    target = sum(float(h) for h in holds)
    if totals:
        totals[-1] += target - sum(totals)
        if totals[-1] < 0:
            totals[-1] = 0.0
    return totals


def cache_key(
    spec: dict,
    durations: list[float],
    lang: str,
    frame: tuple[int, int],
    manim_version: str,
    marks: list | None = None,
) -> str:
    return digest_obj(
        {
            "spec": spec,
            "durations": [round(float(d), 3) for d in durations],
            "marks": marks or [],
            # Bump when a scene's motion changes but the spec does not, so a
            # cached silent clip cannot keep an old hop.
            "motion": 9,
            "lang": label_lang(lang),
            "frame": [int(frame[0]), int(frame[1])],
            "manim": str(manim_version),
        }
    )


def pages_for_animated(beat, text, dur, sub_lang, words, keep_units):
    """Caption cards for an animated beat, one stage per authored step.

    This does not use ``stage_plan``. A short line still keeps every step,
    and the holds are the same ones the caption chip uses.
    """
    from mux import pages_for_stages, stage_scripts

    n = step_count(beat)
    chunks = stage_scripts(beat, sub_lang, n)
    pages, holds, still_idx, how = pages_for_stages(
        text, dur, n, chunks=chunks, words=words, keep_units=keep_units
    )
    plan = list(range(1, n + 1))
    return pages, holds, plan, still_idx, how


def require_manim():
    try:
        import manim  # noqa: F401
    except ImportError as exc:
        raise ManimNotInstalled(
            "This lesson has an animated scene (visual: animated), and Manim is not installed. "
            "Install the optional extra with: python -m pip install -r requirements-manim.txt "
            "Lessons without an animated scene do not need Manim."
        ) from exc
    prepare_fonts()
    return manim


def prepare_fonts() -> tuple[str, str]:
    """Register the factory CJK file and pick Noto Sans CJK when it is installed.

    Returns ``(latin_family, cjk_family)`` for the last language asked. Call
    :func:`cjk_family` for a specific language.
    """
    global _FONTS
    import manimpango

    from paths import bundled_cjk, bundled_latin

    for path in (bundled_cjk(), bundled_latin()):
        if path and Path(path).is_file():
            try:
                manimpango.register_font(path)
            except Exception:
                pass
    families = set(manimpango.list_fonts())
    latin = "DejaVu Sans" if "DejaVu Sans" in families else "Sans"
    _FONTS = (latin, "Droid Sans Fallback" if "Droid Sans Fallback" in families else latin)
    return _FONTS


def cjk_family(lang: str) -> str:
    prepare_fonts()
    import manimpango

    families = set(manimpango.list_fonts())
    if label_lang(lang) == "zh_hk":
        order = ["Noto Sans CJK HK", "Noto Sans CJK TC", "Noto Sans CJK SC", "Droid Sans Fallback"]
    else:
        order = ["Noto Sans CJK SC", "Noto Sans CJK TC", "Noto Sans CJK HK", "Droid Sans Fallback"]
    for name in order:
        if name in families:
            return name
    return _FONTS[1] if _FONTS else "Droid Sans Fallback"


def latin_family() -> str:
    prepare_fonts()
    return _FONTS[0] if _FONTS else "DejaVu Sans"


def _manim_version() -> str:
    manim = require_manim()
    return str(getattr(manim, "__version__", "unknown"))


def _silent_path(cache_dir: Path, lang: str, beat_id: str, key: str) -> Path:
    return Path(cache_dir) / label_lang(lang) / f"{beat_id}-{key}.mp4"


def animated_clip_key(
    beat: dict,
    lesson: dict,
    label: str,
    holds: list[float],
    still_idx: list[int],
    pages: list[str],
    audio: Path,
    *,
    captions: bool,
    progress_bar: bool,
    frame: tuple[int, int] | None = None,
    fps: int | None = None,
    words: list | None = None,
) -> str:
    from mux import clip_fps

    frame = frame or frame_size(lesson)
    durs = step_durations(holds, still_idx, step_count(beat))
    marks = schedule_marks(beat, durs, words)
    return digest_obj(
        {
            "silent": cache_key(scene_spec(beat, label), durs, label, frame, _manim_version(), marks),
            "pages": list(pages),
            "holds": [round(float(h), 3) for h in holds],
            "audio": file_fingerprint(Path(audio)),
            "captions": bool(captions),
            "bar": bool(progress_bar),
            "fps": int(fps if fps is not None else clip_fps()),
            "frame": [int(frame[0]), int(frame[1])],
        }
    )


def render_animated_clip(
    beat: dict,
    lesson: dict,
    *,
    label_lang_code: str,
    holds: list[float],
    still_idx: list[int],
    pages: list[str],
    audio: Path,
    dest: Path,
    cache_dir: Path,
    captions: bool = True,
    progress_bar: bool = True,
    frame: tuple[int, int] | None = None,
    fps: int | None = None,
    words: list | None = None,
) -> Path:
    """Render one language's moving scene and mux that language's audio onto it.

    The silent movie is cached by spec, step durations, language, frame size,
    and Manim version. Caption cards are overlaid afterwards, using the same
    holds as the slide pipeline. The output is at least as long as the audio.
    """
    from ff import probe_duration
    from mux import clip_fps

    require_manim()
    frame = frame or frame_size(lesson)
    fps = int(fps if fps is not None else clip_fps())
    n = step_count(beat)
    durs = step_durations(holds, still_idx, n)
    marks = schedule_marks(beat, durs, words)
    spec = scene_spec(beat, label_lang_code)
    key = cache_key(spec, durs, label_lang_code, frame, _manim_version(), marks)
    silent = _silent_path(cache_dir, label_lang_code, str(beat.get("id") or "beat"), key)
    if not silent.is_file() or silent.stat().st_size < 256:
        silent.parent.mkdir(parents=True, exist_ok=True)
        print(
            f"anim: render {beat.get('id')} {label_lang(label_lang_code)} "
            f"{frame[0]}x{frame[1]} steps {', '.join(f'{d:.2f}s' for d in durs)}",
            flush=True,
        )
        _render_silent(beat, spec, durs, marks, frame, fps, silent)
        silent.with_suffix(".json").write_text(
            json.dumps(
                {"steps": durs, "frame": list(frame), "scene": spec.get("scene"), "lang": spec.get("lang")},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    else:
        print(f"anim: reuse {silent.name}", flush=True)
    audio_len = probe_duration(Path(audio))
    total = max(audio_len, sum(durs), 0.05)
    _mux(silent, Path(audio), pages if captions else [], holds if captions else [], dest, frame, fps, total, progress_bar)
    return dest


def _render_silent(beat, spec, durs, marks, frame, fps, dest: Path) -> None:
    import logging

    from manim import tempconfig

    logging.getLogger("manim").setLevel(logging.ERROR)
    w, h = frame
    # Manim's frame is 8 units tall. Width follows the pixel aspect.
    frame_h = 8.0
    frame_w = 8.0 * (w / h)
    with tempfile.TemporaryDirectory(prefix="vf-manim-") as tmp:
        with tempconfig(
            {
                "pixel_width": int(w),
                "pixel_height": int(h),
                "frame_width": frame_w,
                "frame_height": frame_h,
                "frame_rate": int(fps),
                "background_color": CREAM,
                "media_dir": tmp,
                "output_file": "scene",
                "format": "mp4",
                "write_to_movie": True,
                "save_last_frame": False,
                "disable_caching": True,
                "preview": False,
                "progress_bar": "none",
            }
        ):
            scene = _make_scene(spec, durs, marks)
            scene.render(preview=False)
            movie = Path(scene.renderer.file_writer.movie_file_path)
        if not movie.is_file():
            found = list(Path(tmp).rglob("*.mp4"))
            if not found:
                raise RuntimeError(f"Manim did not write a movie for {beat.get('id')}")
            movie = found[0]
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(movie, dest)


def _make_scene(spec: dict, durs: list[float], marks: list | None = None):
    classes = _scene_types()
    scene_name = spec.get("scene")
    cls = classes[scene_name]
    scene = cls()
    scene.vf_durations = list(durs)
    scene.vf_marks = [list(row) for row in (marks or [])]
    scene.vf_labels = spec.get("labels") or {}
    scene.vf_fonts = (latin_family(), cjk_family(str(spec.get("lang") or "en")))
    scene.vf_lang = label_lang(str(spec.get("lang") or "en"))
    raw_count = spec.get("count", None)
    scene.vf_count = int(raw_count) if raw_count is not None else 13
    scene.vf_a = int(spec.get("a") or 9)
    scene.vf_b = int(spec.get("b") or 8)
    scene.vf_mode = str(spec.get("mode") or "")
    scene.vf_n = spec.get("n")
    scene.vf_mark = spec.get("mark")
    scene.vf_direction = str(spec.get("direction") or "")
    scene.vf_low = spec.get("low")
    scene.vf_high = spec.get("high")
    scene.vf_start = spec.get("start")
    scene.vf_end = spec.get("end")
    return scene


def _scene_types() -> dict:
    cached = getattr(_scene_types, "_cache", None)
    if cached:
        return cached
    from manim import (
        DOWN,
        LEFT,
        RIGHT,
        UP,
        AnimationGroup,
        Create,
        FadeIn,
        FadeOut,
        LaggedStart,
        Circle,
        DashedLine,
        Line,
        Rectangle,
        RoundedRectangle,
        Scene,
        Star,
        SurroundingRectangle,
        Text,
        VGroup,
        config,
    )

    def _ordinal_label_height() -> float:
        """Place and count labels, in Manim units.

        48px at 1080p and 56px on a 1920-tall 9:16 frame, which is past the
        44px and 52px floors. A short 一 stays a character at that size.
        """
        pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
        ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
        portrait = ph > pw
        ref = 1920.0 if portrait else 1080.0
        base = 56.0 if portrait else 48.0
        unit = ph / float(config.frame_height or 8.0)
        return (base * (ph / ref)) / unit

    def _count_label(word, latin, cjk, scale, *, size=48, color=None, max_width=None):
        """One count word at the shared scale.

        Callers seat it with ``_seat_count_label``. A thin 一 must not be placed
        from its own ink height, or it leaves the line shared with 二 and 三.
        """
        glyph = styled(str(word), latin, cjk, size)
        if color is not None:
            glyph.set_color(color)
        glyph.scale(scale)
        if max_width is not None and float(glyph.width) > max_width > 0:
            glyph.scale(max_width / float(glyph.width))
        return glyph

    def _seat_count_label(glyph, x: float, centre_y: float):
        """Put the ink centre on a fixed line. The line comes from a reference glyph."""
        glyph.move_to([x, centre_y, 0])

    def font_for(text: str, latin: str, cjk: str) -> str:
        if any("\u4e00" <= ch <= "\u9fff" for ch in text or ""):
            return cjk
        return latin

    def styled(text: str, latin: str, cjk: str, size: int):
        return Text(text or " ", font=font_for(text, latin, cjk), font_size=size, color=NAVY)

    def counter(color: str, radius: float = 0.28):
        from manim import Circle

        dot = Circle(radius=radius, stroke_color=NAVY, stroke_width=2.5, fill_color=color, fill_opacity=1)
        dot.set_z_index(2)
        return dot

    def _token_row(n: int, mark: int, cell: float = 0.46, one_row: bool = False):
        """Left-to-right tokens. The marked one holds a star. Returns the row group and the token list."""
        tokens = []
        for i in range(max(1, int(n))):
            box = RoundedRectangle(
                width=cell, height=cell, corner_radius=max(0.06, cell * 0.16),
                stroke_color=NAVY, stroke_width=2.5, fill_color=WHITE, fill_opacity=1,
            )
            if i + 1 == int(mark):
                star = Star(
                    n=5,
                    outer_radius=cell * 0.36,
                    inner_radius=cell * 0.15,
                    color=GOLD,
                    fill_opacity=1,
                    stroke_color=NAVY,
                    stroke_width=1.5,
                )
                star.move_to(box)
                star.set_z_index(4)
                piece = VGroup(box, star)
            else:
                dot = counter(GREEN, cell * 0.24)
                dot.move_to(box)
                piece = VGroup(box, dot)
            piece.set_z_index(3)
            tokens.append(piece)
        cols = n if one_row or n <= 6 else (6 if n <= 12 else 5)
        if n <= cols:
            row = VGroup(*tokens)
            row.arrange(RIGHT, buff=max(0.06, cell * 0.16))
            return row, tokens
        lines = VGroup()
        for start in range(0, n, cols):
            line = VGroup(*tokens[start:start + cols])
            line.arrange(RIGHT, buff=max(0.06, cell * 0.16))
            lines.add(line)
        lines.arrange(DOWN, buff=max(0.12, cell * 0.28))
        return lines, tokens

    def _ordinal_cue(n: int, mark: int, kind: str, latin: str, cjk: str, word: str = "", total: str = "", label_frac: float = 0.85, one_row: bool = False):
        """A takeaway or hook picture of the same row. ``kind`` is hook, total, left, right, or both."""
        token_cell = 0.42
        board, tokens = _token_row(n, mark, token_cell, one_row=one_row)
        dim = "#D5D0C6"
        if kind in {"left", "right"}:
            visits = set(ordinal_visits(n, mark, kind, "ordinal"))
            for i, piece in enumerate(tokens):
                if i in visits or i + 1 == mark:
                    continue
                inner = piece[1]
                if hasattr(inner, "set_fill"):
                    inner.set_fill(dim, opacity=1)
        extras = [board]
        if kind in {"left", "right", "both"}:
            ring = SurroundingRectangle(tokens[mark - 1], color=GOLD, buff=0.05, stroke_width=5)
            ring.set_z_index(5)
            extras.append(ring)
        group = VGroup(*extras)
        if word and kind in {"left", "right"}:
            tag = styled(word, latin, cjk, 36)
            # Nearly as tall as a token, then centred on the marked one.
            target = token_cell * label_frac
            if float(tag.height) > 0 and target > 0:
                tag.scale(target / float(tag.height))
            if float(tag.width) > token_cell * 1.35:
                tag.scale(token_cell * 1.35 / float(tag.width))
            tag.next_to(tokens[mark - 1], UP, buff=0.06)
            group.add(tag)
        if total and kind in {"total", "both"}:
            num = Text(str(total), font=latin, font_size=48, color=NAVY)
            target = float(board.height) * 0.92
            if float(num.height) > target > 0:
                num.scale(target / float(num.height))
            num.next_to(board, RIGHT, buff=0.16)
            group.add(num)
        return group

    def _pair_columns(slots: int, portrait: bool) -> int:
        slots = max(1, int(slots))
        if portrait:
            return min(3, slots)
        return min(5, slots)

    def _pair_static(n: int, radius: float = 0.15, ring: bool = False):
        """Paired counters for a hook or a takeaway cue.

        A leftover counter sits on the same row, with a gold ring when ``ring`` is set.
        """
        count = max(0, int(n))
        pairs, leftover = divmod(count, 2)
        slots = pairs + leftover
        if slots <= 0:
            empty = counter("#D5D0C6", radius)
            return VGroup(empty)
        portrait = False
        cols = _pair_columns(slots, portrait)
        # A takeaway cue stays one row through nine counters (four pairs and one left).
        if slots <= 5:
            cols = slots
        dot_r = radius
        inner = max(0.04, dot_r * 0.35)
        pitch = dot_r * 4 + inner + max(0.12, dot_r * 1.15)
        row_pitch = dot_r * 2 + max(0.16, dot_r * 1.5)
        rows = (slots + cols - 1) // cols
        dots = VGroup()
        lone = None
        for slot in range(slots):
            r, c = divmod(slot, cols)
            in_row = min(cols, slots - r * cols)
            cx = (c - (in_row - 1) / 2.0) * pitch
            cy = ((rows - 1) / 2.0 - r) * row_pitch
            if slot < pairs:
                left = counter(GREEN, dot_r)
                right = counter(GREEN, dot_r)
                left.move_to([cx - (dot_r + inner / 2.0), cy, 0])
                right.move_to([cx + (dot_r + inner / 2.0), cy, 0])
                dots.add(left, right)
            else:
                lone = counter(GREEN, dot_r)
                lone.move_to([cx, cy, 0])
                dots.add(lone)
        extras = []
        if ring and lone is not None:
            halo = SurroundingRectangle(lone, color=GOLD, buff=0.04, stroke_width=4)
            halo.set_z_index(5)
            extras.append(halo)
        group = VGroup(dots, *extras)
        group.move_to(UP * 0)
        return group

    def _part_columns(count: int, portrait: bool) -> int:
        count = max(1, int(count))
        # Five beside two (7 = 5 + 2) stays on one row in both aspects.
        # A longer part, such as eight, may wrap in portrait.
        if portrait and count > 5:
            return min(4, count)
        return count

    def _zero_mat(radius: float):
        """An empty mat: a place with nothing on it, not a counter taken away."""
        from manim import RoundedRectangle

        mat = RoundedRectangle(
            width=max(0.72, float(radius) * 3.4),
            height=max(0.48, float(radius) * 2.2),
            corner_radius=0.08,
            stroke_color=NAVY,
            stroke_width=3,
            fill_color=WHITE,
            fill_opacity=1,
        )
        mat.set_z_index(1)
        return mat

    def _part_dots(left_n: int, right_n: int, radius: float = 0.16, gone: int = 0, zero_mat: bool = False):
        """Two coloured parts, or one green whole when the right part is omitted.

        ``gone`` draws that many empty circles beside the left part: counters
        that have been taken away. ``zero_mat`` draws an empty mat for a part
        of 0, so zero stays visible and is not an empty circle.
        """
        left_n = max(0, int(left_n))
        right_n = max(0, int(right_n))
        gone = max(0, int(gone))
        gap = max(0.05, radius * 0.4)
        group_gap = max(0.2, radius * 1.5)
        mat_w = max(0.72, float(radius) * 3.4)

        def width_of(count: int) -> float:
            if count <= 0:
                return 0.0
            cols = _part_columns(count, False)
            return cols * (2 * radius) + (cols - 1) * gap

        def place(count: int, cx: float, color: str):
            made = []
            if count <= 0:
                return made
            cols = _part_columns(count, False)
            row_w = width_of(count)
            for i in range(count):
                r, c = divmod(i, cols)
                in_row = min(cols, count - r * cols)
                this_w = in_row * (2 * radius) + (in_row - 1) * gap
                left = cx - this_w / 2 + radius
                y = -r * (2 * radius + gap)
                dot = counter(color, radius)
                dot.move_to([left + c * (2 * radius + gap), y, 0])
                made.append(dot)
            return made

        show_left_mat = bool(zero_mat) and left_n == 0 and right_n > 0 and not gone
        show_right_mat = bool(zero_mat) and right_n == 0 and left_n > 0 and not gone
        right_count = gone if gone else right_n
        left_present = left_n > 0 or show_left_mat
        right_present = right_count > 0 or show_right_mat
        lw = width_of(left_n) if left_n else (mat_w if show_left_mat else 0.0)
        rw = width_of(right_count) if right_count else (mat_w if show_right_mat else 0.0)
        total = lw + (group_gap if left_present and right_present else 0.0) + rw
        lcx = (-total / 2 + lw / 2) if left_present else 0.0
        rcx = (total / 2 - rw / 2) if right_present else 0.0
        if left_present and not right_present:
            lcx = 0.0
        if right_present and not left_present:
            rcx = 0.0
        mats = []
        if show_left_mat:
            mat = _zero_mat(radius)
            mat.move_to([lcx, 0, 0])
            mats.append(mat)
        if show_right_mat:
            mat = _zero_mat(radius)
            mat.move_to([rcx, 0, 0])
            mats.append(mat)
        if gone:
            empties = []
            cols = _part_columns(gone, False)
            row_w = width_of(gone)
            for i in range(gone):
                r, c = divmod(i, cols)
                in_row = min(cols, gone - r * cols)
                this_w = in_row * (2 * radius) + (in_row - 1) * gap
                left = rcx - this_w / 2 + radius
                y = -r * (2 * radius + gap)
                ring = Circle(
                    radius=radius,
                    stroke_color=NAVY,
                    stroke_width=2.5,
                    fill_color=CREAM,
                    fill_opacity=1,
                )
                ring.move_to([left + c * (2 * radius + gap), y, 0])
                empties.append(ring)
            dots = mats + place(left_n, lcx, GREEN) + empties
        else:
            dots = mats + place(left_n, lcx, GREEN) + place(right_n, rcx, GOLD)
        group = VGroup(*dots) if dots else VGroup(counter("#D5D0C6", radius))
        group.move_to(UP * 0)
        return group

    def ten_cells():
        cells = VGroup()
        for _ in range(10):
            cell = RoundedRectangle(
                width=0.78,
                height=0.78,
                corner_radius=0.08,
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=WHITE,
                fill_opacity=1,
            )
            cells.add(cell)
        cells.arrange_in_grid(rows=2, cols=5, buff=0.1)
        return cells

    def equation(tokens: list[str], latin: str, size: int = 56):
        """Digits and operators on one line. A hyphen token is drawn as a minus.

        U+2212 is the same width as ``=`` and ``+`` in DejaVu, and the same
        stroke weight as one bar of ``=``. The short hyphen is not.
        """
        minus = {"-", "−", "–"}
        glyphs = []
        for tok in tokens:
            shown = "−" if tok in minus else tok
            glyphs.append(Text(shown, font=latin, font_size=size, color=NAVY))
        equals = next((glyph for tok, glyph in zip(tokens, glyphs) if tok == "="), None)
        plus = next((glyph for tok, glyph in zip(tokens, glyphs) if tok == "+"), None)
        target = equals or plus
        if target is not None and float(target.width) > 0:
            for tok, glyph in zip(tokens, glyphs):
                if tok in minus and float(glyph.width) > 0:
                    glyph.scale_to_fit_width(float(target.width))
        parts = VGroup(*glyphs)
        parts.arrange(RIGHT, buff=0.22)
        return parts

    def _safe_limits():
        """Caption-safe box in Manim units, matching the slide chip.

        The bottom is the top of the largest caption the mux can draw, plus a
        small gap. The picture is centred in the frame and only lifted if it
        would cross that line.
        """
        from mux import caption_safe_top

        fh = float(config.frame_height)
        fw = float(config.frame_width)
        ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
        safe_px = caption_safe_top(ph)
        bottom = fh / 2 - (safe_px / float(ph)) * fh + 0.12
        top = fh / 2 - 0.28
        side = 0.4
        return -fw / 2 + side, fw / 2 - side, bottom, top

    def _span_x(*mobs) -> float:
        left = min(float(m.get_left()[0]) for m in mobs)
        right = max(float(m.get_right()[0]) for m in mobs)
        return (left + right) / 2

    def settle(group):
        left_lim, right_lim, bot_lim, top_lim = _safe_limits()
        max_w = right_lim - left_lim
        max_h = top_lim - bot_lim
        if group.width > max_w and group.width > 0:
            group.scale(max_w / group.width)
        if group.height > max_h and group.height > 0:
            group.scale(max_h / group.height)
        # Same centre as a slide title: the middle of the frame, not the
        # upper band. Lift only when the caption chip would cover the bottom.
        group.move_to(UP * 0)
        if group.get_bottom()[1] < bot_lim:
            group.shift(UP * (bot_lim - float(group.get_bottom()[1])))
        if group.get_top()[1] > top_lim:
            group.shift(DOWN * (float(group.get_top()[1]) - top_lim))
        if group.get_bottom()[1] < bot_lim and group.height > 0:
            group.scale(0.92)
            group.shift(UP * (bot_lim - float(group.get_bottom()[1])))

    class _Board(Scene):
        def spend(self, index: int, *anims) -> None:
            total = 0.0
            durs = getattr(self, "vf_durations", []) or []
            if 0 <= index < len(durs):
                total = float(durs[index])
            fps = max(float(config.frame_rate or 15), 1.0)
            frame = 1.0 / fps
            if total <= frame / 2:
                return
            if not anims:
                self.wait(total)
                return
            move = min(total * 0.72, total)
            if total - move < frame:
                move = total
            move = max(move, frame)
            if move > total:
                move = total
            self.play(*anims, run_time=move)
            rest = total - move
            if rest > frame / 2:
                self.wait(rest)

        def spend_each(self, index: int, moves: list) -> None:
            """Play motions one by one inside this step. The step still lasts its full hold."""
            total = 0.0
            durs = getattr(self, "vf_durations", []) or []
            if 0 <= index < len(durs):
                total = float(durs[index])
            fps = max(float(config.frame_rate or 15), 1.0)
            frame = 1.0 / fps
            if total <= frame / 2 or not moves:
                self.spend(index)
                return
            move = min(total * 0.82, total)
            each = move / len(moves)
            if each < frame:
                # A function is called now, the same way the one-by-one path does.
                built = [
                    item() if callable(item) and not hasattr(item, "build") else item
                    for item in moves
                ]
                self.spend(index, LaggedStart(*built, lag_ratio=0.85))
                return
            for item in moves:
                built = item() if callable(item) and not hasattr(item, "build") else item
                self.play(built, run_time=each)
            rest = total - each * len(moves)
            if rest > frame / 2:
                self.wait(rest)

        def marks_for(self, index: int) -> list:
            rows = getattr(self, "vf_marks", None) or []
            if 0 <= index < len(rows):
                return list(rows[index])
            return []

        def spend_marked(self, index: int, anims: list, marks: list, intro=None) -> None:
            """Land each motion as its count word is spoken. The step still lasts its full hold."""
            total = 0.0
            durs = getattr(self, "vf_durations", []) or []
            if 0 <= index < len(durs):
                total = float(durs[index])
            fps = max(float(config.frame_rate or 15), 1.0)
            frame = 1.0 / fps
            if not marks or len(marks) != len(anims) or total <= frame / 2:
                # A function has to run at play time. Building every .animate
                # first makes one mobject share a single target.
                if any(callable(item) and not hasattr(item, "build") for item in anims):
                    sequence = ([intro] if intro is not None else []) + list(anims)
                    self.spend_each(index, sequence)
                    return
                if intro is not None and anims:
                    self.spend(index, intro, LaggedStart(*anims, lag_ratio=0.12))
                else:
                    self.spend_each(index, anims)
                return
            t = 0.0
            if intro is not None:
                intro_t = min(0.45, max(frame, total * 0.18), total)
                self.play(intro, run_time=intro_t)
                t = intro_t
            for i, anim in enumerate(anims):
                land = min(total, max(0.0, float(marks[i])))
                nxt = float(marks[i + 1]) if i + 1 < len(marks) else total
                gap = max(frame, nxt - land)
                hop = min(0.34, max(frame, gap * 0.5))
                start = min(total, max(t, land - hop))
                if start - t > frame / 2:
                    self.wait(start - t)
                    t = start
                run = min(hop, max(0.0, total - t))
                if run <= frame / 2:
                    break
                # A function is called now, so .animate reads the mobject where it
                # actually is. Building several .animate hops up front makes them
                # share one target, and the marker jumps to the last number.
                built = anim() if callable(anim) and not hasattr(anim, "build") else anim
                self.play(built, run_time=run)
                t += run
            if total - t > frame / 2:
                self.wait(total - t)

    class TenAndOnes(_Board):
        def construct(self):
            count = max(10, min(20, int(self.vf_count)))
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            frames_n = 2 if count >= 20 else 1
            ones_n = 0 if count >= 20 else count - 10
            # Two full frames stay side by side in 16:9. In 9:16 they stack so
            # both tens stay readable. One frame is unchanged.
            portrait = config.frame_width < config.frame_height
            frames = VGroup(*[ten_cells() for _ in range(frames_n)])
            if frames_n == 2 and portrait:
                frames.arrange(DOWN, buff=0.4)
            else:
                frames.arrange(RIGHT, buff=0.4)
            cells = [cell for frame in frames for cell in frame]
            dots = VGroup(*[counter(GREEN) for _ in range(count)])
            for i, dot in enumerate(dots):
                if i < len(cells):
                    dot.move_to(cells[i].get_center())
            extras = [dots[i] for i in range(len(cells), len(dots))]
            gap = 0.72
            title = styled(labels.get("title") or "", latin, cjk, 40)
            ten_label = styled(labels.get("one_ten") or "", latin, cjk, 34)
            ones_label = styled(labels.get("ones") or " ", latin, cjk, 34) if ones_n else None
            if extras and portrait:
                ten_label.next_to(frames, DOWN, buff=0.16)
                span = (len(extras) - 1) * gap
                y = float(ten_label.get_bottom()[1]) - 0.36 - 0.28
                x0 = float(frames.get_center()[0])
                for i, dot in enumerate(extras):
                    dot.move_to([x0 + i * gap - span / 2, y, 0])
                if ones_label is not None:
                    ones_label.next_to(VGroup(*extras), DOWN, buff=0.2)
            elif extras:
                origin = frames.get_right() + RIGHT * 0.75
                span = (len(extras) - 1) * gap
                for i, dot in enumerate(extras):
                    dot.move_to(origin + DOWN * (i * gap - span / 2))
                ten_label.next_to(frames, DOWN, buff=0.22)
                if ones_label is not None:
                    lowest = min(extras, key=lambda dot: float(dot.get_center()[1]))
                    ones_label.next_to(lowest, DOWN, buff=0.36)
            else:
                ten_label.next_to(frames, DOWN, buff=0.22)
            eq = equation(list(labels.get("equation") or [str(count)]), latin)
            anchor = VGroup(ten_label, ones_label) if ones_label is not None else ten_label
            eq.next_to(anchor, DOWN, buff=0.32)
            span = [frames, *extras] if extras else [frames]
            title.move_to([_span_x(*span), float(frames.get_top()[1]) + 0.35 + float(title.height) / 2, 0])
            from manim import Circle

            # Invisible discs the size of a counter, so the starting group
            # cannot overlap and settle() keeps every disc inside the frame.
            anchors = VGroup(*[
                Circle(radius=0.28, stroke_opacity=0, fill_opacity=0) for _ in range(count)
            ])
            cols = 4 if count >= 8 else max(1, count)
            anchors.arrange_in_grid(rows=(count + cols - 1) // cols, cols=cols, buff=0.2)
            if portrait:
                anchors.next_to(frames, UP, buff=0.32)
                title.next_to(anchors, UP, buff=0.22)
            else:
                anchors.next_to(frames, LEFT, buff=0.4)
                span = [anchors, frames, *extras] if extras else [anchors, frames]
                top = max(float(m.get_top()[1]) for m in span)
                title.move_to([_span_x(*span), top + 0.28 + float(title.height) / 2, 0])
            board = VGroup(title, frames, dots, anchors, ten_label, eq)
            if ones_label is not None:
                board.add(ones_label)
            settle(board)
            targets = [dot.get_center().copy() for dot in dots]
            for dot, pin in zip(dots, anchors):
                dot.move_to(pin.get_center())
            self.add(frames, dots)
            moves = [dot.animate.move_to(target) for dot, target in zip(dots, targets)]
            counted = self.marks_for(0)
            if counted and len(counted) == len(moves):
                self.spend_marked(0, moves, counted, intro=FadeIn(title))
            else:
                self.spend(0, FadeIn(title), LaggedStart(*moves, lag_ratio=0.08))
            ring = SurroundingRectangle(frames, color=GOLD, buff=0.12, stroke_width=6)
            step2 = [FadeIn(ten_label), Create(ring)]
            if ones_label is not None:
                step2.append(FadeIn(ones_label))
            self.spend(1, *step2)
            self.spend(2, LaggedStart(*[FadeIn(piece) for piece in eq], lag_ratio=0.18))

    class OneTen(_Board):
        """Ten loose counters gather into one frame, then ones sit beside it."""

        def construct(self):
            count = max(10, min(20, int(self.vf_count)))
            ones_n = 0 if count >= 20 else count - 10
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            cells = ten_cells()
            ten_dots = VGroup(*[counter(GREEN) for _ in range(10)])
            extra_dots = VGroup(*[counter(GREEN) for _ in range(ones_n)])
            for dot, cell in zip(ten_dots, cells):
                dot.move_to(cell.get_center())
            portrait = config.frame_width < config.frame_height
            gap = 0.72
            extras = list(extra_dots)
            title = styled(labels.get("title") or "", latin, cjk, 40)
            ten_label = styled(labels.get("one_ten") or "", latin, cjk, 34)
            ones_label = styled(labels.get("ones") or " ", latin, cjk, 34) if ones_n else None
            if extras and portrait:
                # The label sits between the frame and the ones, with a gap
                # taller than the counters, so it cannot cover them.
                ten_label.next_to(cells, DOWN, buff=0.16)
                span = (len(extras) - 1) * gap
                y = float(ten_label.get_bottom()[1]) - 0.36 - 0.28
                x0 = float(cells.get_center()[0])
                for i, dot in enumerate(extras):
                    dot.move_to([x0 + i * gap - span / 2, y, 0])
                if ones_label is not None:
                    ones_label.next_to(VGroup(*extras), DOWN, buff=0.2)
            elif extras:
                origin = cells.get_right() + RIGHT * 0.75
                span = (len(extras) - 1) * gap
                for i, dot in enumerate(extras):
                    dot.move_to(origin + DOWN * (i * gap - span / 2))
                ten_label.next_to(cells, DOWN, buff=0.22)
                if ones_label is not None:
                    ones_label.next_to(min(extras, key=lambda dot: float(dot.get_center()[1])), DOWN, buff=0.36)
            else:
                ten_label.next_to(cells, DOWN, buff=0.22)
            from manim import Circle

            anchors = VGroup(*[
                Circle(radius=0.28, stroke_opacity=0, fill_opacity=0) for _ in range(10)
            ])
            anchors.arrange_in_grid(rows=5, cols=2, buff=0.16)
            if portrait:
                anchors.next_to(cells, UP, buff=0.28)
                title.next_to(anchors, UP, buff=0.2)
            else:
                anchors.next_to(cells, LEFT, buff=0.36)
                span_mobs = [anchors, cells, *extras] if extras else [anchors, cells]
                title.move_to([_span_x(*span_mobs), float(cells.get_top()[1]) + 0.35 + float(title.height) / 2, 0])
            board = VGroup(title, cells, ten_dots, anchors, ten_label)
            if ones_n:
                board.add(extra_dots)
            if ones_label is not None:
                board.add(ones_label)
            settle(board)
            ten_targets = [dot.get_center().copy() for dot in ten_dots]
            extra_targets = [dot.get_center().copy() for dot in extra_dots]
            for dot, pin in zip(ten_dots, anchors):
                dot.move_to(pin.get_center())
            self.spend(
                0,
                FadeIn(title),
                FadeIn(cells),
                LaggedStart(*[FadeIn(dot) for dot in ten_dots], lag_ratio=0.05),
            )
            moves = [dot.animate.move_to(target) for dot, target in zip(ten_dots, ten_targets)]
            ring = SurroundingRectangle(cells, color=GOLD, buff=0.12, stroke_width=6)
            self.spend(1, LaggedStart(*moves, lag_ratio=0.08), FadeIn(ten_label), Create(ring))
            if ones_n and ones_label is not None:
                for dot, target in zip(extra_dots, extra_targets):
                    dot.move_to(target)
                self.spend(2, LaggedStart(*[FadeIn(dot) for dot in extra_dots], lag_ratio=0.12))
                self.spend(3, FadeIn(ones_label))
            else:
                self.spend(2)
                self.spend(3)

    class MakeTen(_Board):
        def construct(self):
            a = max(1, min(9, int(self.vf_a)))
            b = max(10 - a, int(self.vf_b))
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            move_n = 10 - a
            cells = ten_cells()
            greens = VGroup(*[counter(GREEN) for _ in range(a)])
            golds = VGroup(*[counter(GOLD) for _ in range(b)])
            for dot, cell in zip(greens, cells):
                dot.move_to(cell.get_center())
            empty_centers = [cells[a + i].get_center().copy() for i in range(move_n)]
            portrait = config.frame_width < config.frame_height
            cols = 4 if b > 4 else b
            rows = max(1, (b + cols - 1) // cols)
            golds.arrange_in_grid(rows=rows, cols=cols, buff=0.12)
            if portrait:
                golds.next_to(cells, DOWN, buff=0.45)
            else:
                golds.next_to(cells, RIGHT, buff=0.5)
            title = styled(labels.get("title") or "", latin, cjk, 40)
            title.move_to([
                _span_x(cells, golds),
                float(cells.get_top()[1]) + 0.35 + float(title.height) / 2,
                0,
            ])
            eq1 = equation(list(labels.get("equation1") or []), latin)
            eq2 = equation(list(labels.get("equation2") or []), latin)
            eq1.next_to(VGroup(cells, golds), DOWN, buff=0.4)
            eq2.move_to(eq1)
            board = VGroup(title, cells, greens, golds, eq1)
            settle(board)
            eq2.move_to(eq1)
            green_targets = [dot.get_center().copy() for dot in greens]
            gold_targets = [dot.get_center().copy() for dot in golds]
            empty_centers = [cells[a + i].get_center().copy() for i in range(move_n)]
            for i, dot in enumerate(greens):
                dot.move_to(cells.get_left() + LEFT * 1.15 + DOWN * ((i % 5) - 2) * 0.34)
            for i, dot in enumerate(golds):
                dot.shift(RIGHT * (config.frame_width * 0.35) + UP * 0.4)
            self.add(cells, greens, golds)
            moves = [dot.animate.move_to(t) for dot, t in zip(greens, green_targets)]
            moves += [dot.animate.move_to(t) for dot, t in zip(golds, gold_targets)]
            self.spend(0, FadeIn(title), LaggedStart(*moves, lag_ratio=0.06))
            into = [golds[i].animate.move_to(empty_centers[i]) for i in range(move_n)]
            ring = SurroundingRectangle(cells, color=GOLD, buff=0.1, stroke_width=6)
            self.spend(1, LaggedStart(*into, lag_ratio=0.15), FadeIn(eq1), Create(ring))
            self.spend(2, FadeOut(eq1), FadeIn(eq2))

    class CountObjects(_Board):
        """Light each counter once, move them, or show an empty tray as 0."""

        def construct(self):
            import math

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            mode = str(self.vf_mode or labels.get("mode") or "count")
            count = max(0, int(self.vf_count))
            title = styled(labels.get("title") or "", latin, cjk, 40)
            question = styled(labels.get("question") or "", latin, cjk, 36)
            note = styled(labels.get("note") or "", latin, cjk, 34)
            answer = Text(str(labels.get("answer") or "0"), font=latin, font_size=78, color=NAVY)
            if mode == "rearrange":
                footer = VGroup(answer, note).arrange(RIGHT, buff=0.28)
            else:
                footer = VGroup(question, answer, note).arrange(RIGHT, buff=0.28)

            if mode == "zero" or count == 0:
                tray = RoundedRectangle(
                    width=5.4,
                    height=2.3,
                    corner_radius=0.18,
                    stroke_color=NAVY,
                    stroke_width=4,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                title.next_to(tray, UP, buff=0.32)
                footer.next_to(tray, DOWN, buff=0.32)
                settle(VGroup(title, tray, footer))
                self.spend(0, FadeIn(title), FadeIn(tray))
                self.spend(1, FadeIn(question))
                self.spend(2, FadeIn(answer), FadeIn(note))
                return

            radius = 0.34 if count >= 10 else 0.30
            dx = dy = radius * 2 + 0.24
            cols = min(5, count)
            rows_n = math.ceil(count / cols)
            starts = []
            for i in range(count):
                row, col = divmod(i, cols)
                row_n = cols if row < rows_n - 1 else count - row * cols
                starts.append((
                    (col - (row_n - 1) / 2) * dx,
                    ((rows_n - 1) / 2 - row) * dy,
                ))
            cx = sum(p[0] for p in starts) / count
            cy = sum(p[1] for p in starts) / count
            ring = min(dx * max(cols - 1, 1) / 2, 0.48 + 0.16 * count)
            ends = []
            for i in range(count):
                ang = math.pi / 2 - i * 2 * math.pi / count
                ends.append((cx + ring * math.cos(ang), cy + ring * math.sin(ang)))
            xs = [p[0] for p in starts] + ([p[0] for p in ends] if mode == "rearrange" else [])
            ys = [p[1] for p in starts] + ([p[1] for p in ends] if mode == "rearrange" else [])
            tray = RoundedRectangle(
                width=max(xs) - min(xs) + radius * 2 + 0.9,
                height=max(ys) - min(ys) + radius * 2 + 0.85,
                corner_radius=0.18,
                stroke_color=NAVY,
                stroke_width=4,
                fill_color=WHITE,
                fill_opacity=1,
            )
            tray.move_to([(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, 0])
            dim = "#D5D0C6"
            fill = GREEN if mode == "rearrange" else dim
            from manim import Dot

            pieces = []
            numbers = []
            anchors_end = VGroup()
            for i in range(count):
                dot = counter(fill, radius)
                num = _count_label(
                    str(i + 1), latin, cjk, 1.0,
                    size=28, color=WHITE, max_width=radius * 1.35,
                )
                num.set_z_index(4)
                if mode != "rearrange":
                    num.set_opacity(0)
                dot.move_to([starts[i][0], starts[i][1], 0])
                _seat_count_label(num, starts[i][0], starts[i][1])
                pieces.append(dot)
                numbers.append(num)
                pin = Dot([ends[i][0], ends[i][1], 0], radius=0.01, fill_opacity=0, stroke_opacity=0)
                anchors_end.add(pin)
            group = VGroup(tray, *pieces, *numbers, anchors_end)
            title.next_to(group, UP, buff=0.28)
            footer.next_to(group, DOWN, buff=0.28)
            settle(VGroup(title, group, footer))
            targets = [pin.get_center().copy() for pin in anchors_end]
            if mode == "rearrange":
                self.spend(0, FadeIn(title), FadeIn(tray), FadeIn(VGroup(*pieces)), FadeIn(VGroup(*numbers)))
            else:
                for num in numbers:
                    self.add(num)
                self.spend(0, FadeIn(title), FadeIn(tray), FadeIn(VGroup(*pieces)))
            if mode == "rearrange":
                moves = []
                for dot, num, target in zip(pieces, numbers, targets):
                    moves.append(AnimationGroup(dot.animate.move_to(target), num.animate.move_to(target)))
                self.spend_each(1, moves)
                self.spend(2, FadeIn(answer), FadeIn(note))
            else:
                lights = []
                for dot, num in zip(pieces, numbers):
                    lights.append(AnimationGroup(
                        dot.animate.set_fill(GREEN, opacity=1),
                        num.animate.set_opacity(1),
                    ))
                counted = self.marks_for(1)
                if counted and len(counted) == len(lights):
                    self.spend_marked(1, lights, counted)
                else:
                    self.spend_each(1, lights)
                self.spend(2, FadeIn(question), FadeIn(answer), FadeIn(note))

    class NumberTrack(_Board):
        """A 0–20 track (range is configurable) and a marker that hops on or back."""

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            low = int(self.vf_low if self.vf_low is not None else 0)
            high = int(self.vf_high if self.vf_high is not None else 20)
            start = int(self.vf_start if self.vf_start is not None else low)
            end = int(self.vf_end if self.vf_end is not None else high)
            low, high = min(low, high), max(low, high)
            start = min(high, max(low, start))
            end = min(high, max(low, end))
            values = list(range(low, high + 1))
            crosses = min(start, end) < 10 < max(start, end)
            # One row whenever the cells stay readable, so a hop across 10 is
            # a sideways move. A narrow frame wraps. Portrait rows read left
            # to right, and the next row starts at the left. Landscape keeps
            # the snake; a 16:9 track is one row, so it never turns.
            pw = int(getattr(config, "pixel_width", 0) or 1920)
            ph = int(getattr(config, "pixel_height", 0) or 1080)
            cols = track_columns(len(values), pw, ph)
            gap = 0.08
            usable = float(config.frame_width) - 1.15
            cell = min(0.82, max(0.34, (usable - gap * (cols - 1)) / cols))
            row_gap = cell * 0.34
            portrait = ph > pw
            if portrait:
                slots = track_slots(values, cols, left_to_right=True)
            else:
                slots = {}
                row_i, col_i, direction = 0, 0, 1
                for i, value in enumerate(values):
                    slots[value] = (row_i, col_i)
                    if i == len(values) - 1:
                        break
                    nxt = col_i + direction
                    if nxt < 0 or nxt >= cols:
                        row_i += 1
                        direction *= -1
                    else:
                        col_i = nxt
            cells = {}
            numerals = VGroup()
            grid = VGroup()
            for value, (r, c) in slots.items():
                x = (c - (cols - 1) / 2) * (cell + gap)
                y = -r * (cell + row_gap)
                box = RoundedRectangle(
                    width=cell,
                    height=cell * 0.86,
                    corner_radius=0.08,
                    stroke_color=NAVY,
                    stroke_width=4 if value == 10 else 2.5,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                box.move_to([x, y, 0])
                num = Text(str(value), font=latin, font_size=36, color=NAVY)
                if num.height > cell * 0.52:
                    num.scale(cell * 0.52 / num.height)
                if num.width > cell * 0.78:
                    num.scale(cell * 0.78 / num.width)
                num.move_to(box)
                num.set_z_index(4)
                cells[value] = box
                numerals.add(num)
                grid.add(box)
            shift = grid.get_center()
            grid.shift(-shift)
            numerals.shift(-shift)
            marker = RoundedRectangle(
                width=cell * 0.92,
                height=cell * 0.76,
                corner_radius=0.1,
                stroke_color=GOLD,
                stroke_width=7,
                fill_color=GOLD,
                fill_opacity=0.42,
            )
            marker.set_z_index(1)
            marker.move_to(cells[start])
            title = styled(labels.get("title") or "", latin, cjk, 40)
            start_line = styled(labels.get("start_at") or "", latin, cjk, 32)
            step = styled(labels.get("step") or "", latin, cjk, 34)
            answer = Text(str(labels.get("answer") or end), font=latin, font_size=72, color=NAVY)
            cross_text = labels.get("cross") or ""
            cross = styled(cross_text, latin, cjk, 34) if cross_text else None
            # The result stands alone. The short labels stack under it, one
            # line each, at the size they already use, so they do not sit
            # beside the number.
            notes = [step]
            if cross is not None and crosses:
                notes.append(cross)
            note_stack = VGroup(*notes).arrange(DOWN, buff=0.08)
            foot = VGroup(answer, note_stack).arrange(DOWN, buff=0.14)
            title.next_to(grid, UP, buff=0.28)
            start_line.next_to(grid, DOWN, buff=0.24)
            foot.next_to(start_line, DOWN, buff=0.2)
            board = VGroup(title, grid, numerals, marker, start_line, foot)
            settle(board)
            step_by = 1 if end >= start else -1
            visits = list(range(start, end + step_by, step_by)) if start != end else [start]
            counted = self.marks_for(1)
            if counted and len(counted) == len(visits):
                marker.set_opacity(0)
                marker.move_to(cells[start].get_center())
                # Each hop is built at the moment it plays. See spend_marked.
                hops = [lambda: marker.animate.set_opacity(1)]
                for n in visits[1:]:
                    if n not in cells:
                        continue
                    dest = cells[n].get_center().copy()
                    hops.append(lambda dest=dest: marker.animate.move_to(dest))
                self.spend(0, FadeIn(title), FadeIn(grid), FadeIn(numerals), FadeIn(start_line))
                self.spend_marked(1, hops, counted)
            else:
                hops = []
                for n in visits[1:]:
                    if n not in cells:
                        continue
                    dest = cells[n].get_center().copy()
                    hops.append(lambda dest=dest: marker.animate.move_to(dest))
                self.spend(0, FadeIn(title), FadeIn(grid), FadeIn(numerals), FadeIn(marker), FadeIn(start_line))
                self.spend_each(1, hops)
            shown = [FadeIn(answer), FadeIn(step)]
            if cross is not None and crosses:
                shown.append(FadeIn(cross))
            self.spend(2, *shown)

    class OrdinalRow(_Board):
        """Tokens in a row. Place labels, or a how-many count, land on the spoken words."""

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            n = int(self.vf_n if self.vf_n is not None else labels.get("n") or 6)
            mark = int(self.vf_mark if self.vf_mark is not None else labels.get("mark") or 1)
            direction = str(self.vf_direction or labels.get("direction") or "left")
            mode = str(self.vf_mode or labels.get("mode") or "ordinal")
            n = max(1, min(20, n))
            mark = max(1, min(n, mark))
            visits = ordinal_visits(n, mark, direction, mode)
            words = [str(item) for item in (labels.get("ordinals") or [])]
            if len(words) < len(visits):
                words = words + [str(i + 1) for i in range(len(words), len(visits))]
            words = words[: len(visits)]
            pw = int(getattr(config, "pixel_width", 0) or 1920)
            ph = int(getattr(config, "pixel_height", 0) or 1080)
            # 0.46 keeps six tokens on one row in 9:16. A higher floor would snake them.
            cols = ordinal_columns(n, pw, ph, one_row=bool(labels.get("one_row")))
            label_h = _ordinal_label_height()
            # Scale from a full character, not each glyph's ink. 一 is a flat stroke;
            # matching its ink height turns it into a bar and shrinks the row.
            cjk_labels = any("\u4e00" <= ch <= "\u9fff" for word in words for ch in word)
            ref = styled("三" if cjk_labels else "8", latin, cjk, 48)
            label_scale = (label_h / float(ref.height)) if float(ref.height) else 1.0
            widest = label_h
            for word in words:
                probe = styled(word, latin, cjk, 48)
                widest = max(widest, float(probe.width) * label_scale)
            left_lim, right_lim, bot_lim, top_lim = _safe_limits()
            portrait = ph > pw
            if portrait:
                # Labels set the width. A row of six uses the safe width, and
                # the centre spacing is at least the label plus 16px. A uniform
                # shrink holds the 44px floor.
                unit = ph / float(config.frame_height or 8.0)
                min_gap = 16.0 / unit
                floor_h = (44.0 * (ph / 1920.0)) / unit
                max_w = (right_lim - left_lim) * 0.98
                fit_w = (max_w - max(cols - 1, 0) * min_gap) / max(cols, 1)
                if widest > fit_w > 0:
                    shrink = fit_w / widest
                    if label_h > 0 and label_h * shrink < floor_h:
                        shrink = floor_h / label_h
                    label_scale *= shrink
                    widest *= shrink
                if cols > 1:
                    fill_pitch = (max_w - widest) / (cols - 1)
                else:
                    fill_pitch = widest + min_gap
                pitch = max(fill_pitch, widest + min_gap)
                if (cols - 1) * pitch + widest > max_w and cols > 1:
                    slack = (max_w - cols * widest) / (cols - 1)
                    pitch = widest + max(slack, 12.0 / unit)
                box = min(pitch * 0.62, max(0.12, pitch - min_gap))
                cell = max(0.2, box / 0.92)
                gap = max(0.02, pitch - cell)
            else:
                max_w = (right_lim - left_lim) * 0.96
                # About twice the old 0.78 cap. 9:16 clamps this to the safe width.
                gap = max(0.14, widest * 0.1)
                cell = min(1.56, (max_w - gap * (max(cols, 1) - 1)) / max(cols, 1))
                if cell + gap < widest * 1.06:
                    gap = max(0.1, widest * 1.06 - cell)
                    cell = min(cell, (max_w - gap * (max(cols, 1) - 1)) / max(cols, 1))
                cell = max(0.46, cell)
            # The next row's label has to clear the token above it.
            row_gap = label_h + 0.28
            slots: dict[int, tuple[int, int]] = {}
            row_i, col_i, step_dir = 0, 0, 1
            for i in range(n):
                slots[i] = (row_i, col_i)
                if i == n - 1:
                    break
                nxt = col_i + step_dir
                if nxt < 0 or nxt >= cols:
                    row_i += 1
                    step_dir *= -1
                else:
                    col_i = nxt
            tokens = VGroup()
            grid = VGroup()
            centers = {}
            for i, (r, c) in slots.items():
                x = (c - (cols - 1) / 2) * (cell + gap)
                y = -r * (cell + row_gap)
                box = RoundedRectangle(
                    width=cell * 0.92,
                    height=cell * 0.92,
                    corner_radius=cell * 0.14,
                    stroke_color=NAVY,
                    stroke_width=3,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                box.move_to([x, y, 0])
                if i + 1 == mark:
                    star = Star(
                        n=5,
                        outer_radius=cell * 0.32,
                        inner_radius=cell * 0.13,
                        color=GOLD,
                        fill_opacity=1,
                        stroke_color=NAVY,
                        stroke_width=1.5,
                    )
                    star.move_to(box)
                    star.set_z_index(4)
                    piece = VGroup(box, star)
                else:
                    dot = counter(GREEN, cell * 0.22)
                    dot.move_to(box)
                    piece = VGroup(box, dot)
                piece.set_z_index(3)
                tokens.add(piece)
                grid.add(box)
                centers[i] = box.get_center().copy()
            shift = grid.get_center()
            tokens.shift(-shift)
            for i in centers:
                centers[i] = centers[i] - shift
            tags = VGroup()
            pitch = cell + gap
            box_h = float(ref.height) * label_scale
            for word, index in zip(words, visits):
                # Landscape only. Portrait already reserved 16px between labels.
                cap = pitch * 0.96 if ph <= pw else None
                tag = _count_label(word, latin, cjk, label_scale, max_width=cap)
                token = tokens[index]
                # The reference box, not this glyph, sets the centre line.
                centre_y = float(token.get_top()[1]) + 0.12 + box_h / 2.0
                _seat_count_label(tag, float(token.get_center()[0]), centre_y)
                tag.set_opacity(0)
                tag.set_z_index(6)
                tags.add(tag)
            marker = RoundedRectangle(
                width=cell * 1.02,
                height=cell * 1.02,
                corner_radius=cell * 0.16,
                stroke_color=GOLD,
                stroke_width=7,
                fill_color=GOLD,
                fill_opacity=0.28,
            )
            marker.set_z_index(1)
            marker.set_opacity(0)
            marker.move_to(centers[visits[0]])
            title = styled(labels.get("title") or "", latin, cjk, 40)
            answer = styled(str(labels.get("answer") or ""), latin, cjk, 54)
            note = styled(labels.get("note") or "", latin, cjk, 32)
            foot = VGroup(answer, note).arrange(RIGHT, buff=0.28)
            if ph > pw:
                # A wide answer must not shrink the row, or the label gap collapses.
                limit = max(float(tokens.width), 0.2)
                if float(title.width) > limit:
                    title.scale(limit / float(title.width))
                if float(foot.width) > limit:
                    foot.scale(limit / float(foot.width))
            title.next_to(VGroup(tokens, tags), UP, buff=0.28)
            foot.next_to(tokens, DOWN, buff=0.28)
            board = VGroup(title, tokens, tags, marker, foot)
            settle(board)
            # settle moves the group. Read centres after that, then park the box.
            centres = [tokens[i].get_center().copy() for i in visits]
            marker.move_to(centres[0])
            self.add(tags)
            self.spend(0, FadeIn(title), FadeIn(tokens))
            hops = []
            for i, dest in enumerate(centres):
                tag = tags[i]
                if i == 0:
                    hops.append(lambda dest=dest, tag=tag: AnimationGroup(
                        marker.animate.move_to(dest).set_opacity(1),
                        tag.animate.set_opacity(1),
                    ))
                else:
                    hops.append(lambda dest=dest, tag=tag: AnimationGroup(
                        marker.animate.move_to(dest),
                        tag.animate.set_opacity(1),
                    ))
            counted = self.marks_for(1)
            if counted and len(counted) == len(hops):
                self.spend_marked(1, hops, counted)
            else:
                self.spend_each(1, hops)
            self.spend(2, FadeIn(answer), FadeIn(note))

    class PairCounters(_Board):
        """Counters slide into pairs. A leftover one gets a ring. Pair labels land on the count."""

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            n = int(self.vf_n if self.vf_n is not None else labels.get("n") or 0)
            n = max(0, min(20, n))
            pairs, leftover = divmod(n, 2)
            words = [str(w) for w in (labels.get("pairs") or [])]
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            portrait = ph > pw
            unit = ph / float(config.frame_height or 8.0)
            left_lim, right_lim, _, _ = _safe_limits()
            # Leave a margin so the open pairs, before they slide together, stay inside the safe box.
            max_w = (right_lim - left_lim) * (0.86 if portrait else 0.84)
            slots = max(1, pairs + leftover)
            cols = _pair_columns(slots, portrait)
            pitch = max_w / cols
            label_h = _ordinal_label_height()
            # Scale from a full character. Matching 一's own ink height turns it into a bar.
            cjk_labels = any("\u4e00" <= ch <= "\u9fff" for word in words for ch in word)
            ref = styled("三" if cjk_labels else "8", latin, cjk, 48)
            label_scale = (label_h / float(ref.height)) if float(ref.height) else 1.0
            label_w = 0.0
            for word in words or ["8"]:
                probe = styled(word, latin, cjk, 48)
                label_w = max(label_w, float(probe.width) * label_scale)
            floor_h = (44.0 * (ph / (1920.0 if portrait else 1080.0))) / unit
            room = pitch - (16.0 / unit)
            if pairs and label_w > room > 0 and label_h > 0:
                fitted = room / label_w
                if label_h * fitted < floor_h:
                    fitted = floor_h / label_h
                fitted = min(1.0, fitted)
                label_scale *= fitted
                label_w *= fitted
                label_h *= fitted
            dot_r = min(0.32, max(0.10, pitch * 0.16))
            inner = max(0.03, dot_r * 0.28)
            pair_w = dot_r * 4 + inner
            if pair_w > pitch * 0.78:
                shrink = (pitch * 0.78) / pair_w
                dot_r *= shrink
                inner *= shrink
                pair_w = dot_r * 4 + inner
            row_pitch = label_h + dot_r * 2 + (0.28 if portrait else 0.34)
            rows_n = (slots + cols - 1) // cols
            centres = []
            lone_at = None
            for slot in range(slots):
                r, c = divmod(slot, cols)
                in_row = min(cols, slots - r * cols)
                cx = (c - (in_row - 1) / 2.0) * pitch
                cy = ((rows_n - 1) / 2.0 - r) * row_pitch
                centres.append((cx, cy))
                if slot >= pairs:
                    lone_at = (cx, cy)
            dots = VGroup()
            ends = []
            for i in range(pairs):
                cx, cy = centres[i]
                left = counter(GREEN, dot_r)
                right = counter(GREEN, dot_r)
                left.move_to([cx - (dot_r + inner / 2.0), cy, 0])
                right.move_to([cx + (dot_r + inner / 2.0), cy, 0])
                dots.add(left, right)
                ends.append(left.get_center().copy())
                ends.append(right.get_center().copy())
            lone = None
            if leftover and lone_at is not None:
                lone = counter(GREEN, dot_r)
                lone.move_to([lone_at[0], lone_at[1], 0])
                dots.add(lone)
            tags = VGroup()
            box_h = float(ref.height) * label_scale
            label_cap = max(0.05, pitch - 16.0 / unit)
            for i in range(pairs):
                word = words[i] if i < len(words) else str(i + 1)
                tag = _count_label(word, latin, cjk, label_scale, max_width=label_cap)
                cx, cy = centres[i]
                _seat_count_label(tag, cx, cy + dot_r + 0.08 + box_h / 2.0)
                tag.set_opacity(0)
                tag.set_z_index(6)
                tags.add(tag)
            title = styled(labels.get("title") or "", latin, cjk, 42)
            answer = styled(str(labels.get("answer") or ""), latin, cjk, 54)
            note = styled(labels.get("note") or "", latin, cjk, 32)
            foot = VGroup(answer, note).arrange(RIGHT, buff=0.24)
            marker = RoundedRectangle(
                width=pair_w + 0.16,
                height=dot_r * 2 + 0.16,
                corner_radius=0.08,
                stroke_color=GOLD,
                stroke_width=6,
                fill_color=GOLD,
                fill_opacity=0.18,
            )
            marker.set_z_index(1)
            marker.set_opacity(0)
            if pairs:
                marker.move_to([centres[0][0], centres[0][1], 0])
            ring = None
            if lone is not None:
                ring = Circle(
                    radius=dot_r + 0.07,
                    stroke_color=GOLD,
                    stroke_width=5,
                    fill_opacity=0,
                )
                ring.move_to(lone)
                ring.set_stroke(opacity=0)
                ring.set_z_index(5)
            if n == 0:
                # A ones digit of 0 has no counters to pair. Show the 0, then Even.
                glyph = styled("0", latin, cjk, 64)
                target = _ordinal_label_height() * 1.8
                if float(glyph.height) > 0:
                    glyph.scale(target / float(glyph.height))
                mat = RoundedRectangle(
                    width=float(glyph.width) + 0.55,
                    height=float(glyph.height) + 0.42,
                    corner_radius=0.12,
                    stroke_color=NAVY,
                    stroke_width=4,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                glyph.move_to(mat)
                dots = VGroup(mat, glyph)
            anchor = dots if len(dots) else marker
            if portrait and len(dots):
                limit = max(float(dots.width), 0.2)
                if float(title.width) > limit:
                    title.scale(limit / float(title.width))
                if float(foot.width) > limit:
                    foot.scale(limit / float(foot.width))
            title.next_to(VGroup(anchor, tags) if len(tags) else anchor, UP, buff=0.26)
            foot.next_to(anchor, DOWN, buff=0.26)
            parts = [title, dots, tags, marker, foot]
            if ring is not None:
                parts.append(ring)
            board = VGroup(*parts)
            settle(board)
            # settle moves the group. Read the closed-pair centres after that.
            closed = [dot.get_center().copy() for dot in dots]
            pair_centres = []
            for i in range(pairs):
                pair_centres.append((closed[2 * i] + closed[2 * i + 1]) / 2)
                tags[i].move_to([
                    float(pair_centres[i][0]),
                    float(tags[i].get_center()[1]),
                    0,
                ])
            if pairs:
                marker.move_to(pair_centres[0])
            # The open pair is what has to stay inside the safe box. Closed
            # pairs sit inside that, so the slide inward cannot leave the margin.
            left_lim, right_lim, _, _ = _safe_limits()
            room = 0.2
            if len(dots):
                room = min(
                    float(dots.get_left()[0]) - left_lim,
                    right_lim - float(dots.get_right()[0]),
                )
            spread = min(0.28, max(0.0, (pitch - pair_w) / 2.0 - 0.04), max(0.0, room - 0.06))
            for i in range(pairs):
                dots[2 * i].shift(LEFT * spread)
                dots[2 * i + 1].shift(RIGHT * spread)
            self.add(tags)
            if ring is not None:
                self.add(ring)
            self.spend(0, FadeIn(title), FadeIn(dots))
            hops = []
            for i in range(pairs):
                dest_l = closed[2 * i]
                dest_r = closed[2 * i + 1]
                dest_m = pair_centres[i]
                tag = tags[i]

                def hop(dest_l=dest_l, dest_r=dest_r, dest_m=dest_m, tag=tag, i=i):
                    left_dot = dots[2 * i]
                    right_dot = dots[2 * i + 1]
                    return AnimationGroup(
                        left_dot.animate.move_to(dest_l),
                        right_dot.animate.move_to(dest_r),
                        marker.animate.move_to(dest_m).set_opacity(1),
                        tag.animate.set_opacity(1),
                    )

                hops.append(hop)
            counted = self.marks_for(1)
            if hops and counted and len(counted) == len(hops):
                self.spend_marked(1, hops, counted)
            else:
                self.spend_each(1, hops)
            closing = [FadeIn(answer), FadeIn(note)]
            if ring is not None:
                closing.append(ring.animate.set_stroke(opacity=1))
            self.spend(2, *closing)

    class PartWhole(_Board):
        """A whole splits into two coloured parts, then the parts join again.

        ``also`` moves the counters to a second split of the same whole.
        ``cover`` hides one part and reads the bond as a subtraction.
        ``leave`` moves that part away: the counters go on the spoken
        number for the part that leaves, and the difference lands on the
        spoken number that stays. An empty circle remains in each spot.
        The two part labels land on the spoken words, and the highlight
        box moves with them. Label centres share one reference glyph.
        """

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            raw_a = labels.get("a")
            raw_b = labels.get("b")
            a = 3 if raw_a is None else int(raw_a)
            b = 4 if raw_b is None else int(raw_b)
            whole = a + b
            also = labels.get("also")
            also = int(also) if also is not None else None
            cover = str(labels.get("cover") or "")
            leave = str(labels.get("leave") or "")
            departing = leave in {"a", "b"} and not cover
            if departing:
                cover = leave
            # Zero is an empty mat. When every counter leaves, the zero is only
            # the amount left, so the mat stays off and empty circles remain.
            take_all = departing and (
                (cover == "a" and a > 0 and b == 0) or (cover == "b" and b > 0 and a == 0)
            )
            show_zero_mat = (a == 0 or b == 0) and not take_all
            end_left = also if also is not None else a
            end_right = whole - end_left
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            portrait = ph > pw
            unit = ph / float(config.frame_height or 8.0)
            left_lim, right_lim, bot_lim, top_lim = _safe_limits()
            max_w = (right_lim - left_lim) * (0.92 if portrait else 0.86)
            max_h = (top_lim - bot_lim) * 0.94

            left_word = str(labels.get("also_left") if also is not None else labels.get("left") or a)
            right_word = str(labels.get("also_right") if also is not None else labels.get("right") or b)
            whole_word = str(labels.get("whole_word") or whole)
            cjk_labels = any(
                "\u4e00" <= ch <= "\u9fff"
                for word in (left_word, right_word, whole_word)
                for ch in word
            )
            label_h = _ordinal_label_height()
            ref = styled("三" if cjk_labels else "8", latin, cjk, 48)
            label_scale = (label_h / float(ref.height)) if float(ref.height) else 1.0
            box_h = float(ref.height) * label_scale
            # The centre test reads a band of about half a unit above the dots.
            # Part labels sit inside it. The bond sits above it.
            label_gap = 16.0 / unit
            window = 46.0 / 720.0 * 8.0

            def label_of(word: str):
                glyph = _count_label(word, latin, cjk, label_scale)
                glyph.set_z_index(6)
                return glyph

            left_label = label_of(left_word)
            right_label = label_of(right_word)
            whole_label = label_of(whole_word)
            half_l = float(left_label.width) / 2
            half_r = float(right_label.width) / 2
            min_dx = half_l + half_r + label_gap

            def cols_for(count: int) -> int:
                return _part_columns(count, portrait)

            def group_width(count: int, radius: float, gap: float) -> float:
                if count <= 0:
                    return max(0.72, radius * 3.4) if show_zero_mat else 0.0
                cols = min(cols_for(count), count)
                return cols * (2 * radius) + (cols - 1) * gap

            def group_height(count: int, radius: float, gap: float) -> float:
                if count <= 0:
                    return max(0.48, radius * 2.2) if show_zero_mat else 0.0
                cols = min(cols_for(count), count)
                rows = (count + cols - 1) // cols
                return rows * (2 * radius) + (rows - 1) * gap

            def slots(count: int, radius: float, gap: float, cx: float, top: float):
                if count <= 0:
                    return []
                cols = min(cols_for(count), count)
                out = []
                for i in range(count):
                    r, c = divmod(i, cols)
                    in_row = min(cols, count - r * cols)
                    row_w = in_row * (2 * radius) + (in_row - 1) * gap
                    left = cx - row_w / 2 + radius
                    y = top - radius - r * (2 * radius + gap)
                    out.append((left + c * (2 * radius + gap), y))
                return out

            def split_at(left_n: int, right_n: int, radius: float, gap: float, group_gap: float, top: float):
                lw = group_width(left_n, radius, gap)
                rw = group_width(right_n, radius, gap)
                # Centres have to clear the two labels, not only the dots.
                group_gap = max(group_gap, min_dx - lw / 2 - rw / 2)
                total = lw + group_gap + rw
                lcx = -total / 2 + lw / 2
                rcx = total / 2 - rw / 2
                left_slots = slots(left_n, radius, gap, lcx, top)
                right_slots = slots(right_n, radius, gap, rcx, top)
                ordered = left_slots + right_slots
                height = max(group_height(left_n, radius, gap), group_height(right_n, radius, gap))
                return ordered, lcx, rcx, total, height

            title = styled(labels.get("title") or "", latin, cjk, 40)
            eq_tokens = list(labels.get("also_equation") if also is not None else labels.get("equation") or [])
            first_tokens = list(labels.get("equation") or eq_tokens)
            bond_eq = equation(eq_tokens or ["0"], latin, 46)
            first_eq = equation(first_tokens or ["0"], latin, 46)
            covered_tokens = list(labels.get("covered_equation") or [])
            covered_eq = equation(covered_tokens, latin, 46) if covered_tokens else None

            # Size the dots so the open split, the labels, and the bond fit.
            chrome = float(title.height) + box_h * 2 + float(bond_eq.height) + 1.15
            best = None
            for radius in (0.26, 0.22, 0.18, 0.15, 0.12, 0.10):
                gap = max(0.05, radius * 0.42)
                joined_gap = max(0.24, radius * 1.15)
                apart_gap = joined_gap + (0.42 if not portrait else 0.22)
                top = 0.0
                start, *_rest = split_at(a, b, radius, gap, apart_gap if not cover else joined_gap, top)
                mid, *_rest = split_at(end_left, end_right, radius, gap, apart_gap, top)
                end, *_rest = split_at(end_left, end_right, radius, gap, joined_gap, top)
                widths = []
                heights = []
                for spec in (
                    split_at(a, b, radius, gap, apart_gap if not cover else joined_gap, top),
                    split_at(end_left, end_right, radius, gap, apart_gap if also is not None else joined_gap, top),
                    split_at(end_left, end_right, radius, gap, joined_gap, top),
                ):
                    widths.append(spec[3])
                    heights.append(spec[4])
                if max(widths) <= max_w and max(heights) + chrome <= max_h:
                    best = (radius, gap, joined_gap, apart_gap, start, mid, end)
                    break
            if best is None:
                radius, gap = 0.09, 0.05
                joined_gap, apart_gap = 0.24, 0.4
                top = 0.0
                start = split_at(a, b, radius, gap, joined_gap if cover else apart_gap, top)[0]
                mid = split_at(end_left, end_right, radius, gap, apart_gap, top)[0]
                end = split_at(end_left, end_right, radius, gap, joined_gap, top)[0]
            else:
                radius, gap, joined_gap, apart_gap, start, mid, end = best

            # Labels sit just above the dot tops. The bond clears the label window.
            label_y = window * 0.55
            if label_y - box_h / 2 < 0.06:
                label_y = box_h / 2 + 0.06
            if label_y + box_h / 2 > window - 0.04:
                label_y = window - 0.04 - box_h / 2
            foot_y = window + 0.08
            apex_y = foot_y + 0.24
            whole_y = apex_y + 0.08 + box_h / 2

            start_pts, start_lcx, start_rcx, _, _ = split_at(
                a, b, radius, gap, joined_gap if cover else apart_gap, 0.0,
            )
            mid_pts, mid_lcx, mid_rcx, _, _ = split_at(
                end_left, end_right, radius, gap, apart_gap, 0.0,
            )
            end_pts, end_lcx, end_rcx, _, end_h = split_at(
                end_left, end_right, radius, gap, joined_gap, 0.0,
            )
            # Index i is one counter. It starts in the first split and ends in the last.
            def assign(points, left_n):
                # points are already left-then-right for that split.
                return list(points)

            start_pos = assign(start_pts, a)
            # Mid and end are grouped by the final split, so remap onto stable indices.
            # Stable index: counters 0..whole-1. Start groups them as a | b.
            # End groups them as end_left | end_right, which is a reordering of the same counters
            # only when also moves the boundary. Counters keep their index: the first
            # end_left counters are the new left part.
            mid_pos = list(mid_pts)
            end_pos = list(end_pts)

            def colour_for(index: int, left_n: int) -> str:
                return GREEN if index < left_n else GOLD

            dots = VGroup()
            for i in range(whole):
                dot = counter(colour_for(i, a), radius)
                x, y = end_pos[i]
                dot.move_to([x, y, 0])
                dots.add(dot)
            mats = VGroup()
            mat_plan = []
            if show_zero_mat and a == 0:
                mat = _zero_mat(radius)
                mat.move_to([end_lcx, -radius, 0])
                mats.add(mat)
                mat_plan.append((mat, (start_lcx, -radius)))
            if show_zero_mat and b == 0:
                mat = _zero_mat(radius)
                mat.move_to([end_rcx, -radius, 0])
                mats.add(mat)
                mat_plan.append((mat, (start_rcx, -radius)))

            _seat_count_label(left_label, end_lcx, label_y)
            _seat_count_label(right_label, end_rcx, label_y)
            _seat_count_label(whole_label, 0.0, whole_y)
            # Where the labels stand while the parts are still apart.
            show_lcx = start_lcx if also is None else mid_lcx
            show_rcx = start_rcx if also is None else mid_rcx
            if cover:
                show_lcx, show_rcx = end_lcx, end_rcx

            reach = max(0.32, min(1.15, abs(float(end_lcx)) * 0.55))
            bracket = VGroup(
                Line([-reach, foot_y, 0], [0.0, apex_y, 0], color=NAVY, stroke_width=5),
                Line([reach, foot_y, 0], [0.0, apex_y, 0], color=NAVY, stroke_width=5),
            )
            bracket.set_z_index(5)
            title.next_to(whole_label, UP, buff=0.16)
            eq_y = -end_h - 0.16 - float(bond_eq.height) / 2
            bond_eq.move_to([0, eq_y, 0])
            first_eq.move_to(bond_eq)
            if covered_eq is not None:
                covered_eq.move_to(bond_eq)

            # The cover is built after the counters are in place, so it matches them.
            card = None

            marker = RoundedRectangle(
                width=max(float(left_label.width), float(right_label.width)) + 0.12,
                height=box_h + 0.06,
                corner_radius=0.08,
                stroke_color=GOLD,
                stroke_width=5,
                fill_color=GOLD,
                fill_opacity=0.16,
            )
            # Behind the glyphs, so a thin 一 stays readable on the gold box.
            marker.set_z_index(5)
            marker.move_to(left_label)
            marker.set_opacity(0)

            left_label.set_opacity(0)
            right_label.set_opacity(0)
            show_bond = bool(cover) or also is not None
            if not show_bond:
                whole_label.set_opacity(0)
                bracket.set_opacity(0)
                bond_eq.set_opacity(0)
            if also is not None:
                # Step 0 shows the first split's bond. Step 1 swaps in the second.
                bond_eq.set_opacity(0)
                first_eq.set_opacity(1)
            if covered_eq is not None:
                covered_eq.set_opacity(0)

            pieces = [title, whole_label, bracket, dots, left_label, right_label, marker, bond_eq]
            if len(mats):
                pieces.append(mats)
            if also is not None:
                pieces.append(first_eq)
            if covered_eq is not None:
                pieces.append(covered_eq)
            # A clear pad as wide as the open split, so settle keeps that spread inside the frame.
            open_pts = start_pos if cover else (mid_pos if also is not None else start_pos)
            xs = [p[0] for p in open_pts + end_pos]
            pad_w = (max(xs) - min(xs)) + radius * 2 + 0.3
            pad = Rectangle(
                width=max(pad_w, float(title.width) + 0.2),
                height=max_h,
                stroke_opacity=0,
                fill_opacity=0,
            )
            pad.move_to(UP * 0)
            board = VGroup(*pieces, pad)
            old_center = board.get_center().copy()
            old_width = max(float(board.width), 1e-6)
            settle(board)
            scale = float(board.width) / old_width
            new_center = board.get_center()

            def mapped(point):
                import numpy as np

                src = np.array([point[0], point[1], 0.0])
                return (src - old_center) * scale + new_center

            board.remove(pad)
            end_centres = [dot.get_center().copy() for dot in dots]
            # Labels and the bond were seated at the joined x. Read them after settle,
            # then park the moving ones on the open split.
            end_left_at = left_label.get_center().copy()
            end_right_at = right_label.get_center().copy()
            whole_at = whole_label.get_center().copy()
            open_left = mapped((show_lcx, label_y, 0))
            open_right = mapped((show_rcx, label_y, 0))
            if not cover:
                left_label.move_to([float(open_left[0]), float(end_left_at[1]), 0])
                right_label.move_to([float(open_right[0]), float(end_right_at[1]), 0])
            marker.move_to(left_label)
            start_centres = [mapped((p[0], p[1], 0)) for p in start_pos]
            mid_centres = [mapped((p[0], p[1], 0)) for p in mid_pos]
            for i, dot in enumerate(dots):
                dot.move_to(start_centres[i])
            mat_ends = []
            for mat, start_xy in mat_plan:
                mat_ends.append(mat.get_center().copy())
                mat.move_to(mapped((start_xy[0], start_xy[1], 0)))
            covered_dots = []
            ghosts = VGroup()
            if cover in {"a", "b"}:
                covered_dots = list(dots[:a] if cover == "a" else dots[a:])
            if departing and covered_dots:
                for dot in covered_dots:
                    ghost = Circle(
                        radius=max(0.04, float(dot.width) / 2.0),
                        stroke_color=NAVY,
                        stroke_width=2.5,
                        fill_color=CREAM,
                        fill_opacity=1,
                    )
                    ghost.move_to(dot.get_center())
                    ghost.set_z_index(1)
                    ghost.set_opacity(0)
                    ghosts.add(ghost)
            elif cover in {"a", "b"} and covered_dots:
                covered_group = VGroup(*covered_dots)
                card = RoundedRectangle(
                    width=float(covered_group.width) + 0.18,
                    height=float(covered_group.height) + 0.16,
                    corner_radius=0.1,
                    stroke_color=NAVY,
                    stroke_width=3,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                card.move_to(covered_group)
                card.set_z_index(4)
                card.set_opacity(0)

            # Hidden pieces are already on the scene so a later opacity change can find them.
            # Pieces that fade in on the first line are not added twice.
            hidden = [left_label, right_label, marker]
            opening = [FadeIn(title), FadeIn(dots)]
            if len(mats):
                opening.append(FadeIn(mats))
            if show_bond:
                opening.append(FadeIn(bracket))
                opening.append(FadeIn(whole_label))
            else:
                hidden.extend([whole_label, bracket])
            if also is not None:
                opening.append(FadeIn(first_eq))
                hidden.append(bond_eq)
            elif show_bond:
                opening.append(FadeIn(bond_eq))
            else:
                hidden.append(bond_eq)
            if covered_eq is not None:
                hidden.append(covered_eq)
            if card is not None:
                hidden.append(card)
            if len(ghosts):
                hidden.extend(list(ghosts))
            self.add(*hidden)
            self.spend(0, *opening)

            def hop_left():
                return AnimationGroup(
                    left_label.animate.set_opacity(1),
                    marker.animate.move_to(left_label.get_center()).set_opacity(1),
                )

            def hop_right():
                return AnimationGroup(
                    right_label.animate.set_opacity(1),
                    marker.animate.move_to(right_label.get_center()),
                )

            intro = None
            if also is not None:
                moves = []
                for i, dot in enumerate(dots):
                    nxt = colour_for(i, end_left)
                    move = dot.animate.move_to(mid_centres[i])
                    if nxt != colour_for(i, a):
                        move = move.set_fill(nxt)
                    moves.append(move)
                intro = AnimationGroup(
                    *moves,
                    first_eq.animate.set_opacity(0),
                    bond_eq.animate.set_opacity(1),
                )
            self.spend_marked(1, [hop_left, hop_right], self.marks_for(1), intro=intro)

            kept = right_label if cover == "a" else left_label
            if departing:
                outward = LEFT if cover == "a" else RIGHT

                def leave_hop():
                    moves = []
                    for dot in covered_dots:
                        dest = (
                            dot.get_center()
                            + UP * float(dot.height) * 0.85
                            + outward * float(dot.width) * 0.45
                        )
                        moves.append(
                            dot.animate.move_to(dest).set_fill(opacity=0).set_stroke(opacity=0)
                        )
                    for ghost in ghosts:
                        moves.append(ghost.animate.set_opacity(1))
                    if not moves:
                        # Nothing leaves. A part of zero stays an empty mat.
                        return title.animate.set_opacity(1)
                    return AnimationGroup(*moves)

                def reveal_difference():
                    shown = [marker.animate.move_to(kept.get_center())]
                    if covered_eq is not None:
                        shown.extend([
                            bond_eq.animate.set_opacity(0),
                            covered_eq.animate.set_opacity(1),
                        ])
                    return AnimationGroup(*shown)

                self.spend_marked(2, [leave_hop, reveal_difference], self.marks_for(2))
            else:
                closing = [
                    left_label.animate.move_to(end_left_at),
                    right_label.animate.move_to(end_right_at),
                ]
                if also is not None or not cover:
                    for i, dot in enumerate(dots):
                        closing.append(dot.animate.move_to(end_centres[i]).set_fill(colour_for(i, end_left)))
                    for mat, end_at in zip(mats, mat_ends):
                        closing.append(mat.animate.move_to(end_at))
                if not show_bond:
                    closing.extend([
                        bracket.animate.set_opacity(1),
                        whole_label.animate.set_opacity(1),
                        bond_eq.animate.set_opacity(1),
                    ])
                if covered_eq is not None and card is not None:
                    closing.extend([
                        card.animate.set_opacity(1),
                        bond_eq.animate.set_opacity(0),
                        covered_eq.animate.set_opacity(1),
                    ])
                if cover:
                    closing.append(marker.animate.move_to(kept.get_center()))
                else:
                    closing.append(marker.animate.move_to(whole_at))
                self.spend(2, AnimationGroup(*closing))

    class LessonHook(_Board):
        """The title arrives, then the lesson's objects, with the opening question."""

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            motif = str(labels.get("motif") or "counters")
            grade = str(labels.get("grade") or "")
            if len(grade) <= 3 and any(ord(ch) > 127 for ch in grade):
                kicker = VGroup(*[
                    Text(ch, font=cjk, font_size=52, color="#5C6B7A") for ch in grade
                ]).arrange(RIGHT, buff=0.2)
            else:
                kicker = Text(grade or " ", font=latin, font_size=40, color="#5C6B7A")
            self.vf_kicker = kicker
            self.vf_grade = grade
            title = styled(labels.get("title") or "", latin, cjk, 54)
            cue = self._hook_cue(motif, latin, cjk, labels)
            portrait = int(getattr(config, "pixel_height", 0) or 0) > int(getattr(config, "pixel_width", 0) or 0)
            if motif == "money":
                # Coin, price, and swap cues are drawn at icon size. Grow the
                # cue into the band under the title. The title is not scaled
                # with it, in either format.
                kicker, title, cue = self._layout_money_hook(kicker, title, cue, labels, latin, cjk)
            elif portrait and motif == "parts":
                # A long English title wraps onto two centred lines at the
                # takeaway floor, and the grade tag is not shrunk with it.
                kicker, title, cue = self._layout_parts_hook(kicker, title, cue, grade, latin, cjk)
            elif portrait and motif in {"ordinal", "pairs"}:
                # Title and tokens each fill the safe width. A long English
                # title must not shrink the row.
                left_lim, right_lim, bot_lim, top_lim = _safe_limits()
                cap = (right_lim - left_lim) * 0.96
                title.next_to(kicker, DOWN, buff=0.22)
                word_w = max(float(title.width), float(kicker.width), 0.01)
                fitted = cap / word_w
                kicker.scale(fitted)
                title.scale(fitted)
                title.next_to(kicker, DOWN, buff=0.22)
                if float(cue.width) > 0:
                    cue.scale(cap / float(cue.width))
                cue.next_to(title, DOWN, buff=0.28)
                group = VGroup(kicker, title, cue)
                max_h = top_lim - bot_lim
                if float(group.height) > max_h > 0:
                    group.scale(max_h / float(group.height))
                group.move_to(UP * 0)
                if float(group.get_bottom()[1]) < bot_lim:
                    group.shift(UP * (bot_lim - float(group.get_bottom()[1])))
            elif portrait:
                # A one-line English title wider than the frame would shrink
                # the picture with it. Wrap that title onto two centred lines
                # and leave the picture at the size a short title keeps.
                # 16:9 stays on the settle path below.
                raw = str(labels.get("title") or "")
                left_lim, right_lim, _, _ = _safe_limits()
                cap = (right_lim - left_lim) * 0.96
                if " " in raw and float(title.width) > cap:
                    ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
                    unit = ph / float(config.frame_height)
                    floor_h = (52.0 * (ph / 1920.0)) / unit
                    title = self._parts_hook_title(raw, latin, cjk, cap, floor_h, force_wrap=True)
                title.next_to(kicker, DOWN, buff=0.28)
                cue.next_to(title, DOWN, buff=0.4)
                settle(VGroup(kicker, title, cue))
            else:
                if motif == "ordinal":
                    # Twice the old token row. A wide title is what the frame scales to,
                    # so the row stays at 2× under that same scale. A short title keeps
                    # the row inside the title width.
                    cue.scale(2)
                    left_lim, right_lim, _, _ = _safe_limits()
                    cap = (right_lim - left_lim) * 0.98
                    limit = max(float(title.width), float(kicker.width), cap)
                    if float(cue.width) > limit:
                        cue.scale(limit / float(cue.width))
                elif motif == "pairs":
                    left_lim, right_lim, _, _ = _safe_limits()
                    cap = (right_lim - left_lim) * 0.78
                    if float(cue.width) > 0:
                        cue.scale(cap / float(cue.width))
                elif motif == "parts":
                    # Same safe-width fill as the 9:16 parts hook.
                    left_lim, right_lim, _, _ = _safe_limits()
                    cap = (right_lim - left_lim) * 0.96
                    if float(cue.width) > 0:
                        cue.scale(cap / float(cue.width))
                title.next_to(kicker, DOWN, buff=0.28)
                cue.next_to(title, DOWN, buff=0.4)
                settle(VGroup(kicker, title, cue))
            total = float((self.vf_durations or [2.0])[0] or 0)
            fps = max(float(config.frame_rate or 15), 1.0)
            frame = 1.0 / fps
            if bool(labels.get("shown")):
                # The caption starts at once. The motif has to be there with it.
                self.add(kicker, title, cue)
                if total > frame / 2:
                    self.wait(total)
                return
            if total <= frame:
                self.add(kicker, title, cue)
                return
            a = max(frame, total * 0.22)
            b = max(frame, total * 0.24)
            c = max(frame, total * 0.36)
            used = a + b + c
            if used > total:
                scale = total / used
                a, b, c = a * scale, b * scale, c * scale
            self.play(FadeIn(kicker), run_time=a)
            self.play(FadeIn(title), run_time=b)
            bits = list(cue) if len(cue) > 1 else [cue]
            self.play(LaggedStart(*[FadeIn(bit) for bit in bits], lag_ratio=0.18), run_time=c)
            rest = total - (a + b + c)
            if rest > frame / 2:
                self.wait(rest)

        def _fit_hook_title(self, title, raw: str, latin: str, cjk: str, cap: float):
            """Keep a money-hook title at its type size, wrapping English that is wider than the frame."""
            if cap <= 0 or float(title.width) <= cap:
                return title
            words = [word for word in str(raw or "").split() if word]
            if len(words) >= 2:
                best = None
                for cut in range(1, len(words)):
                    left = styled(" ".join(words[:cut]), latin, cjk, 54)
                    right = styled(" ".join(words[cut:]), latin, cjk, 54)
                    block = VGroup(left, right).arrange(DOWN, buff=0.08)
                    if best is None or float(block.width) < best[0]:
                        best = (float(block.width), block)
                title = best[1]
            # A Chinese note title such as 兑换$10、$20、$50及$100纸币 has no spaces.
            # Break after a comma so each amount stays on one line. Titles that
            # already fit, including every earlier money hook, never reach this.
            text = str(raw or "")
            if len(words) < 2 and "$" in text and any(mark in text for mark in "、，"):
                marks = [index for index, ch in enumerate(text) if ch in "、，"]
                cut = min(marks, key=lambda index: abs(index - len(text) / 2))
                left = styled(text[:cut + 1], latin, cjk, 54)
                right = styled(text[cut + 1:], latin, cjk, 54)
                if str(text[cut + 1:]).strip():
                    title = VGroup(left, right).arrange(DOWN, buff=0.08)
            if float(title.width) > cap > 0:
                title.scale(cap / float(title.width))
            return title

        def _layout_money_hook(self, kicker, title, cue, labels, latin: str, cjk: str):
            """Pin the grade and title, then grow the coin picture into the open band."""
            left, right, bot, top = _safe_limits()
            cap = (right - left) * 0.92
            title = self._fit_hook_title(title, str((labels or {}).get("title") or ""), latin, cjk, cap)
            if float(kicker.width) > cap > 0:
                kicker.scale(cap / float(kicker.width))
            kicker.move_to([(left + right) / 2.0, top - float(kicker.height) / 2.0 - 0.02, 0])
            title.next_to(kicker, DOWN, buff=0.14)
            room_top = float(title.get_bottom()[1]) - 0.22
            room_h = room_top - bot
            _grow_money_cue(cue, cap, room_h)
            if float(cue.width) > cap > 0:
                cue.scale(cap / float(cue.width))
            if float(cue.height) > room_h > 0:
                cue.scale(room_h / float(cue.height))
            cue.move_to([(left + right) / 2.0, (bot + room_top) / 2.0, 0])
            self.vf_title = title
            self.vf_cue = cue
            return kicker, title, cue

        def _layout_parts_hook(self, kicker, title, cue, grade: str, latin: str, cjk: str):
            """Portrait parts hook. Title stays at least the takeaway floor.

            One line is used when it can fill the safe width and still clear
            1.5× the floor (52px at 1920 tall). A longer title wraps onto two
            centred lines, then the longer line fills the width. The grade tag
            keeps the size of 小一, and the counters fill the safe width.
            """
            left_lim, right_lim, bot_lim, top_lim = _safe_limits()
            cap = (right_lim - left_lim) * 0.96
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1920
            unit = ph / float(config.frame_height or 8.0)
            floor_h = (52.0 * (ph / 1920.0)) / unit
            if not any(ord(ch) > 127 for ch in (grade or "")):
                ref = Text("小", font=cjk, font_size=52, color="#5C6B7A")
                if float(kicker.height) > 0 and float(ref.height) > 0:
                    kicker.scale(float(ref.height) / float(kicker.height))
            title = self._parts_hook_title(str(self.vf_labels.get("title") or ""), latin, cjk, cap, floor_h)
            if float(cue.width) > 0:
                cue.scale(cap / float(cue.width))
            title.next_to(kicker, DOWN, buff=0.2)
            cue.next_to(title, DOWN, buff=0.26)
            group = VGroup(kicker, title, cue)
            max_h = top_lim - bot_lim
            if float(group.height) > max_h > 0 and float(cue.height) > 0.5:
                overflow = float(group.height) - max_h
                spare = float(cue.height) - 0.45
                if spare > 0.05:
                    keep = max(0.45, float(cue.height) - min(overflow, spare))
                    cue.scale(keep / float(cue.height))
                    title.next_to(kicker, DOWN, buff=0.2)
                    cue.next_to(title, DOWN, buff=0.26)
                    group = VGroup(kicker, title, cue)
            if float(group.height) > max_h > 0:
                group.scale(max_h / float(group.height))
            group.move_to(UP * 0)
            if float(group.get_bottom()[1]) < bot_lim:
                group.shift(UP * (bot_lim - float(group.get_bottom()[1])))
            if float(group.get_top()[1]) > top_lim:
                group.shift(DOWN * (float(group.get_top()[1]) - top_lim))
            return kicker, title, cue

        def _parts_hook_title(self, text: str, latin: str, cjk: str, cap: float, floor_h: float, force_wrap: bool = False):
            raw = (text or "").strip() or " "
            one = styled(raw, latin, cjk, 54)
            if float(one.width) <= 0:
                return one
            fill = cap / float(one.width)
            words = raw.split()
            # Two centred lines when one full-width line would sit near the floor.
            # force_wrap is the counters / ten-frame / track case: any English
            # title wider than the frame wraps, so the picture is not scaled down.
            if len(words) >= 2 and (force_wrap or float(one.height) * fill < floor_h * 1.5):
                best = None
                for cut in range(1, len(words)):
                    left = styled(" ".join(words[:cut]), latin, cjk, 54)
                    right = styled(" ".join(words[cut:]), latin, cjk, 54)
                    wider = max(float(left.width), float(right.width))
                    if best is None or wider < best[0]:
                        best = (wider, left, right)
                _wider, left, right = best
                block = VGroup(left, right).arrange(DOWN, buff=0.1)
                line_h = max(float(left.height), float(right.height), 0.01)
                wider = max(float(left.width), float(right.width), 0.01)
                scale = cap / wider
                if line_h * scale < floor_h:
                    scale = floor_h / line_h
                block.scale(scale)
                if float(block.width) > cap > 0:
                    block.scale(cap / float(block.width))
                return block
            scale = fill
            if float(one.height) * scale < floor_h:
                scale = floor_h / float(one.height)
            one.scale(scale)
            if float(one.width) > cap > 0:
                one.scale(cap / float(one.width))
            return one

        def _hook_cue(self, motif: str, latin: str, cjk: str, labels: dict | None = None):
            if motif == "ordinal":
                info = labels or {}
                n = max(1, int(info.get("n") or 6))
                mark = max(1, min(n, int(info.get("mark") or 3)))
                return _ordinal_cue(n, mark, "hook", latin, cjk, one_row=bool(info.get("one_row")))
            if motif == "pairs":
                info = labels or {}
                count = max(0, min(20, int(info.get("n") or 8)))
                return _pair_static(count, 0.18, ring=bool(count % 2))
            if motif == "parts":
                info = labels or {}
                raw_a = info.get("a")
                raw_b = info.get("b")
                part_a = 3 if raw_a is None else int(raw_a)
                part_b = 4 if raw_b is None else int(raw_b)
                return _part_dots(part_a, part_b, 0.2, zero_mat=(part_a == 0 or part_b == 0))
            if motif == "ten_frame":
                frame = ten_cells()
                frame.scale(0.85)
                dots = VGroup(*[counter(GREEN, 0.22) for _ in range(10)])
                for dot, cell in zip(dots, frame):
                    dot.move_to(cell)
                return VGroup(frame, dots)
            if motif == "track":
                return _mini_track(range(8, 13), 12, latin)
            if motif in {"measure", "money", "time"}:
                from everyday_draw import everyday_icon

                kind = str((labels or {}).get("kind") or "")
                lang = str((labels or {}).get("lang") or "en")
                icons = {
                    ("measure", "length"): ("measure", "length", 4, 8),
                    ("measure", "distance"): ("measure", "distance", 8, 5),
                    ("measure", "ribbon"): ("measure", "metres", 3, "object"),
                    ("measure", "units"): ("measure", "units", 6),
                    ("measure", "ruler"): ("measure", "ruler", 4),
                    ("money", "coin"): ("coin", 100),
                    ("money", "price"): ("coin", "price", 420),
                    ("money", "swap"): ("coin", "swap", (100,), (50, 50)),
                    ("money", "note"): ("note", "token", 10),
                    ("money", "tag"): ("note", "price", 23, 50),
                    ("time", "clock"): ("time", "clock", 3, 0),
                    ("time", "hops"): ("time", "hops", 2, 1, 0),
                    ("time", "week"): ("time", "week"),
                }
                picture = icons.get((motif, kind), icons[(motif, "length" if motif == "measure" else "coin" if motif == "money" else "clock")])

                def write(text, size=28, latin=latin, cjk=cjk):
                    return styled(str(text), latin, cjk, size)

                # A tall frame cannot grow three coins in a row. Stack the
                # exchange so each coin fills the band. Teaching rows stay horizontal.
                if motif == "money" and kind == "swap" and float(config.frame_width) < float(config.frame_height):
                    import math

                    from everyday_draw import _coin, _pointer

                    gave = VGroup(*[_coin(100, write)])
                    got = VGroup(*[_coin(50, write), _coin(50, write)]).arrange(RIGHT, buff=0.12)
                    arrow = _pointer()
                    arrow.rotate(-math.pi / 2)
                    return VGroup(gave, arrow, got).arrange(DOWN, buff=0.16)
                return everyday_icon(picture, write, lang)
            if motif == "charts":
                from pictogram_draw import hook_icon

                def write(text, size=32, latin=latin, cjk=cjk):
                    return styled(str(text), latin, cjk, size)

                return hook_icon(labels or {}, write)
            if motif == "shapes":
                from shape_draw import flat_picture, solid_picture
                info = labels or {}
                kind = str(info.get("kind") or "triangle")
                if kind in {"prism", "cylinder", "pyramid", "cone", "sphere"}:
                    return solid_picture(kind)
                if kind == "line":
                    # A filled bar plus the mark. FadeIn does not show a stroke-only line.
                    from manim import Rectangle
                    bar = Rectangle(
                        width=3.4, height=0.1, stroke_width=0,
                        fill_color=NAVY, fill_opacity=1,
                    )
                    mark = Circle(
                        radius=0.16, stroke_color=NAVY, stroke_width=3,
                        fill_color=GREEN, fill_opacity=1,
                    )
                    mark.move_to(bar.get_center())
                    return VGroup(bar, mark)
                if kind in {"triangle", "quad", "pentagon", "hexagon", "circle"}:
                    return flat_picture(kind)
                if kind == "angle":
                    from angle_draw import angle_icon

                    return angle_icon()
                if kind == "rose":
                    from compass_draw import rose_icon

                    def write(text, size=36, latin=latin, cjk=cjk):
                        return styled(str(text), latin, cjk, size)

                    return rose_icon(write)
                return flat_picture("triangle")
            dots = VGroup(*[counter(GREEN, 0.26) for _ in range(5)])
            dots.arrange(RIGHT, buff=0.18)
            return dots

    class LessonTakeaway(_Board):
        """Each spoken line fades in beside a small cue. Earlier lines stay."""

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            motif = str(labels.get("motif") or "counters")
            lines = list(labels.get("lines") or ["", "", ""])
            title = styled(labels.get("title") or "", latin, cjk, 48)
            pictures = labels.get("cues")
            if pictures:
                # Named cues replace the motif. The track motif's pictures are
                # a fixed row (9–12, 17–20, 12–9) and must not stand in for a
                # line that named its own picture.
                if len(pictures) != len(lines):
                    raise ValueError("takeaway cue fell back to the default")
                cues = [self._line_cue(picture, latin, cjk) for picture in pictures]
                rows = self._layout_takeaway(
                    title, cues, [str(line) for line in lines], latin, cjk, fit_heading=True,
                )
                title = getattr(self, "_placed_heading", title)
                self.vf_takeaway_rows = rows
                self.vf_takeaway_heading = title
                self._open_takeaway(title, rows[0], labels)
                for index in range(1, len(rows)):
                    self.spend(index, FadeIn(rows[index]))
                return
            if len(lines) >= 4 and motif == "counters":
                self._counted_recap(title, lines, latin, cjk)
                return
            if len(lines) >= 4 and motif == "ten_frame":
                self._ten_recap(title, lines, latin, cjk)
                return
            if motif == "ordinal":
                self._ordinal_recap(title, lines, latin, cjk)
                return
            if motif == "pairs":
                self._pair_recap(title, lines, latin, cjk)
                return
            if motif == "parts":
                self._part_recap(title, lines, latin, cjk)
                return
            cues = [_takeaway_cue(motif, i, latin) for i in range(len(lines))]
            rows = self._layout_takeaway(title, cues, [str(line) for line in lines], latin, cjk)
            self._open_takeaway(title, rows[0], labels)
            for index in range(1, len(rows)):
                self.spend(index, FadeIn(rows[index]))

        def _open_takeaway(self, title, row, labels):
            """Fade the first row, unless this takeaway asks to be there at once."""
            if labels.get("shown"):
                self.add(title, row)
                self.spend(0)
                return
            self.spend(0, FadeIn(title), FadeIn(row))

        def _body_font(self, latin: str, grid: dict) -> int:
            """One face size for every row and every language.

            The preferred size is 0.42× the row height, and never under the
            pixel floor. If the longest lesson line would overflow the text
            column at that size, every row uses the floor instead of a
            per-language shrink.
            """
            probe = Text(TAKEAWAY_WIDTH_PROBE, font=latin, font_size=48, color=NAVY)
            unit = float(grid["unit"])
            floor_size = 48.0 * (float(grid["floor_px"]) / unit) / float(probe.height)
            preferred_size = 48.0 * (float(grid["preferred_px"]) / unit) / float(probe.height)
            column = float(grid["text_w"]) * (0.96 if grid["portrait"] else 1.0)
            if float(probe.width) * (preferred_size / 48.0) <= column:
                size = preferred_size
            else:
                size = floor_size
            return max(12, int(round(size)))

        def _place_heading(self, heading, grid: dict, fit: bool = False) -> None:
            """Same heading size in every language: the probe title sets the scale."""
            latin = self.vf_fonts[0]
            ref = Text(TAKEAWAY_HEADING_PROBE, font=latin, font_size=48, color=NAVY)
            band = float(grid["heading_h"])
            safe_w = float(grid["right"] - grid["left"])
            scale = (band * 0.52) / float(ref.height) if float(ref.height) else 1.0
            if float(ref.width) * scale > safe_w * 0.92:
                scale = (safe_w * 0.92) / float(ref.width)
            heading.scale(scale)
            # A named-cue heading longer than the probe wraps onto two lines
            # once a single line would fall under the font floor. Headings that
            # already fit stay on one line at the probe size.
            if fit and float(heading.width) > safe_w * 0.92:
                factor = (safe_w * 0.92) / float(heading.width)
                ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
                pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
                portrait = ph > pw
                ref = 1920.0 if portrait else 1080.0
                floor_px = (52.0 if portrait else 44.0) * (ph / ref)
                unit = ph / float(grid["fh"])
                floor_h = floor_px / unit
                # A small extra squeeze stays one line. A long title wraps so
                # the words stay at the font floor.
                words = str(getattr(heading, "original_text", "") or getattr(heading, "text", "") or "")
                if factor < 0.75 and " " in words:
                    heading = self._wrap_heading(words, latin, safe_w * 0.92, band * 0.9, floor_h)
                elif factor < 0.75 and " " not in words and "$" in words and any(mark in words for mark in "、，"):
                    heading = self._wrap_money_heading(
                        words, getattr(heading, "font", latin),
                        safe_w * 0.92, band * 0.9, floor_h,
                    )
                else:
                    heading.scale(factor)
            cx = (float(grid["left"]) + float(grid["right"])) / 2.0
            cy = float(grid["top"]) - band / 2.0
            heading.move_to([cx, cy, 0])
            self._clear_heading_bar(heading, grid)
            self._placed_heading = heading

        def _clear_heading_bar(self, heading, grid: dict) -> None:
            """In 9:16, keep a two-line heading under the gold progress bar.

            The bar is 8px at the top of the frame. A heading that already
            clears it, including a one-line title, stays where it is. A heading
            that would touch the bar is lowered, and scaled only if it would
            otherwise cover the first row.
            """
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            if ph <= pw:
                return
            inset_px = 36.0
            unit = ph / float(grid["fh"])
            top_limit = float(grid["top"]) - inset_px / unit
            if float(heading.get_top()[1]) <= top_limit + 0.01:
                return
            floor = float(grid["rows_top"])
            room = top_limit - floor
            if room > 0 and float(heading.height) > room:
                heading.scale(room / float(heading.height))
            drop = float(heading.get_top()[1]) - top_limit
            if drop > 0:
                heading.shift(DOWN * drop)

        def _wrap_heading(self, text: str, latin: str, width: float, height: float, floor_h: float):
            words = text.split()
            best = None
            for cut in range(1, len(words)):
                top = Text(" ".join(words[:cut]), font=latin, font_size=48, color=NAVY)
                bot = Text(" ".join(words[cut:]), font=latin, font_size=48, color=NAVY)
                wide = max(float(top.width), float(bot.width))
                if best is None or wide < best[0]:
                    best = (wide, top, bot)
            group = VGroup(best[1], best[2]).arrange(DOWN, buff=0.08)
            fit = min(width / float(group.width), height / float(group.height))
            line_h = float(best[1].height) * fit
            if line_h < floor_h and float(best[1].height) > 0:
                fit = max(fit, floor_h / float(best[1].height))
                if float(group.width) * fit > width:
                    fit = width / float(group.width)
            group.scale(fit)
            return group

        def _wrap_money_heading(self, text: str, font: str, width: float, height: float, floor_h: float):
            """Break a long note title after a comma. Titles without $ and 、 never call this."""
            marks = [index for index, ch in enumerate(text) if ch in "、，"]
            cut = min(marks, key=lambda index: abs(index - len(text) / 2))
            top = Text(text[:cut + 1], font=font, font_size=48, color=NAVY)
            bot = Text(text[cut + 1:], font=font, font_size=48, color=NAVY)
            group = VGroup(top, bot).arrange(DOWN, buff=0.08)
            fit = min(width / float(group.width), height / float(group.height))
            line_h = float(top.height) * fit
            if line_h < floor_h and float(top.height) > 0:
                fit = max(fit, floor_h / float(top.height))
                if float(group.width) * fit > width:
                    fit = width / float(group.width)
            group.scale(fit)
            return group

        def _cue_rod(self, width: float, height: float):
            return RoundedRectangle(
                width=width, height=height,
                corner_radius=min(0.08, height * 0.16),
                stroke_color=NAVY, stroke_width=3,
                fill_color=GREEN, fill_opacity=1,
            )

        def _cue_cube(self, side: float):
            return RoundedRectangle(
                width=side, height=side,
                corner_radius=side * 0.18,
                stroke_color=NAVY, stroke_width=3,
                fill_color=GOLD, fill_opacity=1,
            )

        def _cue_bundles(self, rods: int, ones: int):
            """Green ten-rods and gold one-cubes at one size.

            A rod is tall. A cube is a small square, much smaller than a rod.
            Ten rods are two rows of that same rod, not a shorter rod.
            Six rods stay one row, with the ones under them.
            """
            rod_w, rod_h, side, buff = 0.30, 0.70, 0.28, 0.05
            rod_mobs = []
            for _ in range(int(rods)):
                rod = self._cue_rod(rod_w, rod_h)
                rod.vf_block = "rod"
                rod_mobs.append(rod)
            cube_mobs = []
            for _ in range(int(ones)):
                cube = self._cue_cube(side)
                cube.vf_block = "cube"
                cube_mobs.append(cube)
            rods_g = None
            cubes_g = None
            parts = []
            if rod_mobs:
                rods_g = VGroup(*rod_mobs)
                # Six rods stay one row so the ones sit under them. Ten rods
                # stay two rows of five.
                cols = len(rod_mobs) if len(rod_mobs) <= 6 else 5
                rods_g.arrange_in_grid(rows=(len(rod_mobs) + cols - 1) // cols, cols=cols, buff=buff)
                parts.append(rods_g)
            if cube_mobs:
                cubes_g = VGroup(*cube_mobs)
                cols = 5 if len(cube_mobs) > 5 else len(cube_mobs)
                cubes_g.arrange_in_grid(rows=(len(cube_mobs) + cols - 1) // cols, cols=cols, buff=buff)
                parts.append(cubes_g)
            group = VGroup(*parts).arrange(DOWN, buff=buff) if len(parts) > 1 else parts[0]
            group.vf_share = "tens"
            group.vf_rods = rod_mobs
            group.vf_cubes = cube_mobs
            group.vf_rod_group = rods_g
            return group

        def _cue_rows(self):
            cell = 0.07
            rows = []
            for _r in range(10):
                row = VGroup(*[
                    Rectangle(
                        width=cell, height=cell,
                        stroke_color=NAVY, stroke_width=0.8,
                        fill_color=GREEN, fill_opacity=1,
                    )
                    for _c in range(10)
                ]).arrange(RIGHT, buff=0.008)
                rows.append(row)
            return VGroup(*rows).arrange(DOWN, buff=0.008)

        def _cue_places(self, hundreds: int, tens: int, ones: int, latin: str, cjk: str):
            side = 0.32
            flats = VGroup(*[
                RoundedRectangle(
                    width=side, height=side, corner_radius=0.04,
                    stroke_color=NAVY, stroke_width=2,
                    fill_color=GREEN, fill_opacity=1,
                )
                for _ in range(int(hundreds))
            ])
            if hundreds:
                cols = min(3, int(hundreds))
                flats.arrange_in_grid(rows=(int(hundreds) + cols - 1) // cols, cols=cols, buff=0.04)
            rods = VGroup(*[self._cue_rod(0.11, 0.28) for _ in range(int(tens))])
            if tens:
                rods.arrange(RIGHT, buff=0.03)
            cubes = VGroup(*[self._cue_cube(0.11) for _ in range(int(ones))])
            if ones:
                cubes.arrange(RIGHT, buff=0.03)

            def zero():
                glyph = Text("0", font=latin, font_size=28, color=NAVY)
                mat = RoundedRectangle(
                    width=float(glyph.width) + 0.12,
                    height=float(glyph.height) + 0.1,
                    corner_radius=0.04,
                    stroke_color=NAVY, stroke_width=2,
                    fill_color=WHITE, fill_opacity=1,
                )
                glyph.move_to(mat)
                return VGroup(mat, glyph)

            row_parts = []
            if tens:
                row_parts.append(rods)
            elif hundreds:
                row_parts.append(zero())
            if ones:
                row_parts.append(cubes)
            elif hundreds or tens:
                row_parts.append(zero())
            parts = []
            if hundreds:
                parts.append(flats)
            if row_parts:
                parts.append(VGroup(*row_parts).arrange(RIGHT, buff=0.06))
            group = VGroup(*parts).arrange(DOWN, buff=0.05) if len(parts) > 1 else parts[0]
            group.vf_rods = []
            group.vf_cubes = []
            group.vf_rod_group = None
            return group

        def _cue_place_compare(self, left: int, right: int, larger, latin: str, cjk: str):
            def card(number: int):
                if int(number) >= 1000:
                    thousands, rem = divmod(int(number), 1000)
                    hundreds, rem = divmod(rem, 100)
                    tens, ones = divmod(rem, 10)
                    blocks = self._cue_four(thousands, hundreds, tens, ones, latin, cjk)
                elif int(number) > 100:
                    hundreds, rem = divmod(int(number), 100)
                    tens, ones = divmod(rem, 10)
                    blocks = self._cue_places(hundreds, tens, ones, latin, cjk)
                else:
                    tens, ones = divmod(int(number), 10)
                    blocks = self._cue_bundles(tens, ones)
                    blocks.vf_share = None
                num = styled(str(number), latin, cjk, 42)
                body = VGroup(num, blocks).arrange(DOWN, buff=0.06)
                body.vf_number = num
                body.vf_bundles = blocks
                body.vf_rods = list(getattr(blocks, "vf_rods", []) or [])
                body.vf_cubes = list(getattr(blocks, "vf_cubes", []) or [])
                body.vf_rod_group = getattr(blocks, "vf_rod_group", None)
                body.vf_value = int(number)
                body.vf_wants_ring = larger is not None and int(number) == int(larger)
                body.vf_mark_target = body
                body.vf_highlight = None
                return body

            pair = VGroup(card(int(left)), card(int(right))).arrange(RIGHT, buff=0.16)
            pair.vf_compare_cards = (pair[0], pair[1])
            pair.vf_share = None
            return pair

        def _line_cue(self, picture, latin: str, cjk: str):
            """Draw one named takeaway picture. An unknown picture is an error."""
            kind = picture[0] if picture else ""
            if kind == "rows":
                return self._cue_rows()
            if kind == "four":
                parts = (
                    int(picture[1]), int(picture[2]), int(picture[3]), int(picture[4]),
                )
                # 1000 as a place picture is one block beside three big 0 tiles.
                # Draw ten hundreds and the digits instead.
                if parts == (1, 0, 0, 0):
                    return self._cue_labelled_thousand(latin, cjk)
                return self._cue_four(*parts, latin, cjk)
            if kind == "places":
                return self._cue_places(int(picture[1]), int(picture[2]), int(picture[3]), latin, cjk)
            if kind == "tens":
                return self._cue_bundles(int(picture[1]), int(picture[2]))
            if kind == "tens_mark" and len(picture) >= 3:
                return self._cue_pair(int(picture[1]), int(picture[2]), "tens", None, latin, cjk)
            if kind == "tens_mark":
                return self._cue_bundles(int(picture[1]), 0)
            if kind == "compare":
                left, right = int(picture[1]), int(picture[2])
                larger = picture[3]
                if larger is None or left > 100 or right > 100:
                    return self._cue_place_compare(left, right, larger, latin, cjk)
                return self._cue_pair(left, right, "larger", int(larger), latin, cjk)
            if kind == "tiles":
                return self._cue_tiles(picture[1], latin)
            if kind == "pairs":
                return self._cue_pairs(int(picture[1]), int(picture[2]))
            if kind == "groups":
                return self._cue_groups(int(picture[1]), int(picture[2]), int(picture[3]))
            if kind == "counters":
                return self._cue_dots(int(picture[1]))
            if kind in {"line", "flat", "solid", "join", "place"}:
                return _shape_takeaway_cue(picture)
            if kind in {"links", "outline", "quad", "grid"}:
                from quad_draw import quad_takeaway

                def write(text, size=28, latin=latin, cjk=cjk):
                    return styled(str(text), latin, cjk, size)

                return quad_takeaway(picture, write, _ordinal_label_height() * 0.72)
            if kind == "angle":
                from angle_draw import angle_cue

                return angle_cue(int(picture[1]), int(picture[2]), int(picture[3]), bool(picture[4]))
            if kind in {"cross", "construct", "constructs", "distance", "rose", "map", "face", "route"}:
                lang = getattr(self, "vf_lang", "en")

                def write(text, size=28, latin=latin, cjk=cjk):
                    return styled(str(text), latin, cjk, size)

                return _direction_takeaway_cue(picture, write, lang)
            if kind in {"measure", "coin", "note", "time"}:
                from everyday_draw import everyday_icon

                lang = getattr(self, "vf_lang", "en")

                def write(text, size=28, latin=latin, cjk=cjk):
                    return styled(str(text), latin, cjk, size)

                return everyday_icon(picture, write, lang)
            if kind == "chart":
                from pictogram_draw import chart_cue

                lang = getattr(self, "vf_lang", "en")

                def write(text, size=28, latin=latin, cjk=cjk):
                    return styled(str(text), latin, cjk, size)

                return chart_cue(picture, write, lang)
            raise ValueError(f"takeaway cue fell back to the default: {picture!r}")

        def _compare_card(self, number: int, latin: str, cjk: str, mark: str, larger):
            """One number, every ten-rod and every one-cube, at the shared unit size."""
            tens, ones = divmod(int(number), 10)
            bundles = self._cue_bundles(tens, ones)
            bundles.vf_share = None
            # Ones sit beside the rods, so a hundred still fits a takeaway row
            # and the cubes stay large enough to count.
            if bundles.vf_rod_group is not None and bundles.vf_cubes:
                bundles.arrange(RIGHT, buff=0.10)
            num = styled(str(number), latin, cjk, 42)
            if float(bundles.height) > 0 and float(num.height) > float(bundles.height) * 0.55:
                num.scale((float(bundles.height) * 0.55) / float(num.height))
            body = VGroup(num, bundles).arrange(DOWN, buff=0.08)
            body.vf_number = num
            body.vf_bundles = bundles
            body.vf_rods = bundles.vf_rods
            body.vf_cubes = bundles.vf_cubes
            body.vf_rod_group = bundles.vf_rod_group
            body.vf_value = int(number)
            body.vf_wants_ring = False
            body.vf_mark_target = None
            body.vf_highlight = None
            if mark == "larger" and int(number) == int(larger):
                body.vf_wants_ring = True
                body.vf_mark_target = body
            elif mark == "tens" and bundles.vf_rod_group is not None:
                body.vf_wants_ring = True
                body.vf_mark_target = bundles.vf_rod_group
            return body

        def _cue_pair(self, left: int, right: int, mark: str, larger, latin: str, cjk: str):
            pair = VGroup(
                self._compare_card(left, latin, cjk, mark, larger),
                self._compare_card(right, latin, cjk, mark, larger),
            ).arrange(RIGHT, buff=0.3)
            pair.vf_compare_cards = (pair[0], pair[1])
            pair.vf_share = None
            return pair

        def _open_rod_ring_gap(self, card, need: float) -> None:
            """Keep the ten-rod outline off the digits and off the one-cubes."""
            number = card.vf_number
            rods = card.vf_rod_group
            if rods is None:
                return
            gap = float(number.get_bottom()[1] - rods.get_top()[1])
            if gap < need:
                number.shift(UP * (need - gap))
            if not card.vf_cubes:
                return
            rod_right = float(rods.get_right()[0])
            cube_left = min(float(cube.get_left()[0]) for cube in card.vf_cubes)
            if cube_left - rod_right < need:
                shift = need - (cube_left - rod_right)
                for cube in card.vf_cubes:
                    cube.shift(RIGHT * shift)

        def _fit_compare_cards(self, group, vis_w: float, vis_h: float) -> None:
            """Same block size on both numbers, then a gap that stays 40px at 1080p.

            The gold ring is added after that scale, so its padding is in final
            units and surrounds the number and the blocks.
            """
            gap = 44.0 * 8.0 / 1080.0
            pad = 18.0 * 8.0 / 1080.0
            air = 8.0 * 8.0 / 1080.0
            left, right = group.vf_compare_cards
            tens = left.vf_mark_target is left.vf_rod_group

            def _opened(card) -> tuple[float, float]:
                """Extra width and height inserted after the scale, in final units."""
                if not tens:
                    return 0.0, 0.0
                extra_w = (pad + air) if card.vf_cubes else 0.0
                return extra_w, pad + air

            extra_w = _opened(left)[0] + _opened(right)[0]
            extra_h = max(_opened(left)[1], _opened(right)[1])
            pair_w = float(left.width) + float(right.width)
            pair_h = max(float(left.height), float(right.height))
            room_w = max(0.2, vis_w - gap - 2.0 * pad - extra_w)
            room_h = max(0.2, vis_h - 2.0 * pad - extra_h)
            scale = min(room_w / pair_w, room_h / pair_h) if pair_w > 0 and pair_h > 0 else 1.0
            left.scale(scale)
            right.scale(scale)
            if tens:
                self._open_rod_ring_gap(left, pad + air)
                self._open_rod_ring_gap(right, pad + air)
            right.next_to(left, RIGHT, buff=gap)
            for card in (left, right):
                if card.vf_wants_ring and card.vf_mark_target is not None:
                    ring = SurroundingRectangle(card.vf_mark_target, color=GOLD, buff=pad, stroke_width=5)
                    ring.set_fill(opacity=0)
                    card.add(ring)
                    card.vf_highlight = ring

        def _cue_tiles(self, values, latin: str):
            tiles = VGroup()
            for value in values:
                num = Text(str(value), font=latin, font_size=48, color=NAVY)
                box = RoundedRectangle(
                    width=max(float(num.width) + 0.18, 0.7),
                    height=float(num.height) + 0.2,
                    corner_radius=0.08,
                    stroke_color=NAVY, stroke_width=3,
                    fill_color=WHITE, fill_opacity=1,
                )
                num.move_to(box)
                tiles.add(VGroup(box, num))
            tiles.arrange(RIGHT, buff=0.08)
            return tiles

        def _cue_pair_box(self):
            dots = VGroup(counter(GREEN, 0.1), counter(GREEN, 0.1)).arrange(RIGHT, buff=0.05)
            frame = RoundedRectangle(
                width=float(dots.width) + 0.16,
                height=float(dots.height) + 0.14,
                corner_radius=0.08,
                stroke_color=NAVY, stroke_width=3,
                fill_color=WHITE, fill_opacity=1,
            )
            dots.move_to(frame)
            return VGroup(frame, dots)

        def _cue_pairs(self, boxes: int, extra: int):
            group = VGroup(*[self._cue_pair_box() for _ in range(boxes)])
            if boxes > 4:
                group.arrange_in_grid(rows=2, cols=3, buff=0.1)
            else:
                group.arrange(RIGHT, buff=0.1)
            if not extra:
                return group
            dot = counter(GOLD, 0.12)
            ring = SurroundingRectangle(dot, color=GOLD, buff=0.06, stroke_width=4)
            ring.set_fill(opacity=0)
            loose = VGroup(dot, ring)
            return VGroup(group, loose).arrange(RIGHT, buff=0.14)

        def _cue_labelled_thousand(self, latin: str, cjk: str):
            """Ten hundred-squares equal one thousand, with the digits 1000.

            A four-place cue of 1000 is one block beside three large 0 tiles,
            which reads as 000. This cue does not draw those tiles.
            """

            def flat():
                return RoundedRectangle(
                    width=0.12, height=0.12, corner_radius=0.02,
                    stroke_color=NAVY, stroke_width=1.2,
                    fill_color=GREEN, fill_opacity=1,
                )

            grids = VGroup(*[flat() for _ in range(10)])
            grids.arrange_in_grid(rows=2, cols=5, buff=0.02)
            eq = styled("=", latin, cjk, 36)
            front = RoundedRectangle(
                width=0.36, height=0.36, corner_radius=0.04,
                stroke_color=NAVY, stroke_width=1.6,
                fill_color=GREEN, fill_opacity=1,
            )
            back = front.copy().shift(RIGHT * 0.05 + UP * 0.05)
            stack = VGroup(back, front)
            top = VGroup(grids, eq, stack).arrange(RIGHT, buff=0.08)
            num = styled("1000", latin, cjk, 42)
            group = VGroup(top, num).arrange(DOWN, buff=0.06)
            group.vf_share = None
            group.vf_labelled_thousand = True
            return group

        def _cue_four(self, thousands: int, hundreds: int, tens: int, ones: int, latin: str, cjk: str):
            """A small four-place cue. An empty place is a 0, not a missing column."""

            def mini_thousand():
                front = RoundedRectangle(
                    width=0.2, height=0.2, corner_radius=0.03,
                    stroke_color=NAVY, stroke_width=1.4,
                    fill_color=GREEN, fill_opacity=1,
                )
                back = front.copy().shift(RIGHT * 0.035 + UP * 0.035)
                return VGroup(back, front)

            def mini_flat():
                return RoundedRectangle(
                    width=0.16, height=0.16, corner_radius=0.03,
                    stroke_color=NAVY, stroke_width=1.3,
                    fill_color=GREEN, fill_opacity=1,
                )

            def zero():
                glyph = Text("0", font=latin, font_size=22, color=NAVY)
                mat = RoundedRectangle(
                    width=float(glyph.width) + 0.08,
                    height=float(glyph.height) + 0.06,
                    corner_radius=0.03,
                    stroke_color=NAVY, stroke_width=1.3,
                    fill_color=WHITE, fill_opacity=1,
                )
                glyph.move_to(mat)
                return VGroup(mat, glyph)

            specs = (
                (thousands, mini_thousand),
                (hundreds, mini_flat),
                (tens, lambda: self._cue_rod(0.07, 0.16)),
                (ones, lambda: self._cue_cube(0.08)),
            )
            cols = []
            for n, make in specs:
                if int(n) <= 0:
                    cols.append(zero())
                    continue
                bits = VGroup(*[make() for _ in range(int(n))])
                used = min(3, int(n))
                bits.arrange_in_grid(rows=(int(n) + used - 1) // used, cols=used, buff=0.02)
                cols.append(bits)
            group = VGroup(*cols).arrange(RIGHT, buff=0.05)
            group.vf_share = None
            return group

        def _cue_place_tray(self, size: int):
            def flat():
                return RoundedRectangle(
                    width=0.11, height=0.11, corner_radius=0.02,
                    stroke_color=NAVY, stroke_width=1,
                    fill_color=GREEN, fill_opacity=1,
                )

            if size == 1000:
                front = flat()
                back = flat().shift(RIGHT * 0.03 + UP * 0.03)
                models = VGroup(back, front)
            elif size == 500:
                models = VGroup(*[flat() for _ in range(5)])
                models.arrange_in_grid(rows=2, cols=3, buff=0.015)
            elif size == 200:
                models = VGroup(flat(), flat()).arrange(RIGHT, buff=0.02)
            else:
                half = RoundedRectangle(
                    width=0.16, height=0.07, corner_radius=0.02,
                    stroke_color=NAVY, stroke_width=1,
                    fill_color="#7EAF6A", fill_opacity=1,
                )
                models = VGroup(
                    VGroup(flat(), flat()).arrange(RIGHT, buff=0.02),
                    half,
                ).arrange(DOWN, buff=0.02)
            pad = RoundedRectangle(
                width=float(models.width) + 0.06,
                height=float(models.height) + 0.06,
                corner_radius=0.04,
                stroke_color=NAVY, stroke_width=1.4,
                fill_color=WHITE, fill_opacity=1,
            )
            models.move_to(pad)
            return VGroup(pad, models)

        def _cue_group_box(self, size: int):
            """One box of equal counters. Five sit as three and two."""
            if int(size) in {200, 250, 500, 1000}:
                return self._cue_place_tray(int(size))
            if int(size) > 5:
                dot_cols, dot_rows = {20: (5, 4), 25: (5, 5), 50: (10, 5), 100: (10, 10)}[int(size)]
                dots = VGroup(*[counter(GREEN, 0.028) for _ in range(int(size))])
                dots.arrange_in_grid(rows=dot_rows, cols=dot_cols, buff=0.01)
                frame = RoundedRectangle(
                    width=float(dots.width) + 0.08,
                    height=float(dots.height) + 0.08,
                    corner_radius=0.06,
                    stroke_color=NAVY, stroke_width=2,
                    fill_color=WHITE, fill_opacity=1,
                )
                dots.move_to(frame)
                return VGroup(frame, dots)
            cols = size if size <= 3 else 3
            dots = VGroup(*[counter(GREEN, 0.08) for _ in range(size)])
            dots.arrange_in_grid(rows=(size + cols - 1) // cols, cols=cols, buff=0.04)
            frame = RoundedRectangle(
                width=float(dots.width) + 0.14,
                height=float(dots.height) + 0.12,
                corner_radius=0.08,
                stroke_color=NAVY, stroke_width=3,
                fill_color=WHITE, fill_opacity=1,
            )
            dots.move_to(frame)
            return VGroup(frame, dots)

        def _cue_groups(self, size: int, boxes: int, extra: int):
            """Boxes of the same size, plus any loose counters beside them."""
            group = VGroup(*[self._cue_group_box(size) for _ in range(boxes)])
            group.arrange(RIGHT, buff=0.08)
            if not extra:
                return group
            loose_dots = VGroup(*[counter(GOLD, 0.08) for _ in range(extra)])
            loose_dots.arrange(RIGHT, buff=0.04)
            ring = SurroundingRectangle(loose_dots, color=GOLD, buff=0.06, stroke_width=4)
            ring.set_fill(opacity=0)
            return VGroup(group, VGroup(loose_dots, ring)).arrange(RIGHT, buff=0.12)

        def _cue_dots(self, count: int):
            dots = VGroup(*[counter(GREEN, 0.12) for _ in range(count)])
            cols = 6 if count > 6 else count
            dots.arrange_in_grid(rows=(count + cols - 1) // cols, cols=cols, buff=0.08)
            return dots

        def _cue_vis(self, grid: dict, portrait: bool, compared: bool):
            """The picture box for one takeaway row.

            A comparison uses more of a portrait cell so the blocks stay
            readable. Every other cue keeps the original box.
            """
            if portrait:
                portion = 0.74 if compared else TAKEAWAY_PORTRAIT_VISUAL
                fit = 0.94 if compared else 0.88
                vis_h = float(grid["cell_h"]) * portion * fit
                vis_w = float(grid["vis_w"]) * 0.92
                return vis_w, vis_h, portion
            vis_h = float(grid["cell_h"]) * float(grid["visual_of_cell"])
            gutter = (TAKEAWAY_COLUMN_GAP_PX + 6) * 8.0 / 1080.0
            vis_w = max(0.4, float(grid["vis_w"]) - 2.0 * gutter)
            return vis_w, vis_h, TAKEAWAY_PORTRAIT_VISUAL

        def _layout_takeaway(self, heading, cues, lines, latin: str, cjk: str, text_fit: float = 0.96, fit_heading: bool = False) -> list:
            """Put each cue and its sentence into an equal row cell."""
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            grid = takeaway_grid(pw, ph, len(lines))
            self._place_heading(heading, grid, fit=fit_heading)
            font = self._body_font(latin, grid)
            portrait = bool(grid["portrait"])
            words = [
                self._line_group(text, latin, cjk, font, float(grid["text_w"]) * text_fit, portrait)
                for text in lines
            ]
            if portrait:
                zone = float(grid["cell_h"]) * (1.0 - TAKEAWAY_PORTRAIT_VISUAL) * 0.92
                plain = []
                compared_words = []
                for word, cue in zip(words, cues):
                    if getattr(cue, "vf_compare_cards", None):
                        compared_words.append(word)
                    else:
                        plain.append(word)
                if plain:
                    tallest = max(float(word.height) for word in plain)
                    if tallest > zone > 0:
                        shrink = zone / tallest
                        for word in plain:
                            word.scale(shrink)
                if compared_words:
                    _vw, _vh, portion = self._cue_vis(grid, True, True)
                    band = float(grid["cell_h"]) * (1.0 - portion) * 0.90
                    tallest = max(float(word.height) for word in compared_words)
                    if tallest > band > 0:
                        shrink = band / tallest
                        for word in compared_words:
                            word.scale(shrink)
            rows = []
            # Tens rows share one scale, so a cube stays smaller than a rod and
            # ten rods are the same rod as four rods. Angle rows share one
            # scale too, so a longer side stays longer than a shorter side.
            # Other cues still fill their own cell.
            shared_scale = None
            if cues and all(getattr(cue, "vf_share", None) in {"tens", "angle", "quad", "links"} for cue in cues):
                kind = getattr(cues[0], "vf_share", None)
                if all(getattr(cue, "vf_share", None) == kind for cue in cues):
                    fits = []
                    for cue in cues:
                        vis_w, vis_h, _portion = self._cue_vis(grid, portrait, False)
                        if float(cue.width) > 0 and float(cue.height) > 0:
                            fits.append(min(vis_w / float(cue.width), vis_h / float(cue.height)))
                    shared_scale = min(fits) if fits else 1.0
            for cue, word, cell in zip(cues, words, grid["cells"]):
                compared = bool(getattr(cue, "vf_compare_cards", None))
                vis_w, vis_h, portion = self._cue_vis(grid, portrait, compared)
                if compared:
                    self._fit_compare_cards(cue, vis_w, vis_h)
                elif shared_scale is not None:
                    cue.scale(shared_scale)
                elif float(cue.width) > 0 and float(cue.height) > 0:
                    cue.scale(min(vis_w / float(cue.width), vis_h / float(cue.height)))
                if portrait:
                    zone_top = float(cell["top"])
                    zone_bot = zone_top - float(grid["cell_h"]) * portion
                    cue.move_to([(float(grid["left"]) + float(grid["right"])) / 2.0, (zone_top + zone_bot) / 2.0, 0])
                    text_top = zone_bot
                    text_bot = float(cell["bottom"])
                    word.move_to([(float(grid["left"]) + float(grid["right"])) / 2.0, (text_top + text_bot) / 2.0, 0])
                else:
                    cue.move_to([float(grid["vis_left"]) + float(grid["vis_w"]) / 2.0, float(cell["cy"]), 0])
                    word.move_to([float(grid["text_left"]) + float(word.width) / 2.0, float(cell["cy"]), 0])
                rows.append(VGroup(cue, word))
            if portrait and rows:
                block = VGroup(*rows)
                mid = (float(grid["rows_top"]) + float(grid["rows_bottom"])) / 2.0
                delta = mid - float(block.get_center()[1])
                top = float(block.get_top()[1]) + delta
                bot = float(block.get_bottom()[1]) + delta
                if top > float(grid["rows_top"]):
                    delta -= top - float(grid["rows_top"])
                bot = float(block.get_bottom()[1]) + delta
                if bot < float(grid["rows_bottom"]):
                    delta += float(grid["rows_bottom"]) - bot
                if abs(delta) > 1e-4:
                    block.shift(UP * delta)
                self._drop_rows_below_title(getattr(self, "_placed_heading", None), rows, grid)
            return rows

        def _drop_rows_below_title(self, heading, rows, grid) -> None:
            """Portrait only, and only a cue that opts in with ``vf_title_clearance``.

            A two-line title can sit on that picture. The cue moves down until a
            clear gap shows, and it stops short of its own sentence. Every other
            picture, including earlier lessons, stays where the row layout put it.
            """
            if heading is None or not rows:
                return
            cue = rows[0][0]
            if not getattr(cue, "vf_title_clearance", False):
                return
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            unit = ph / float(grid["fh"])
            wanted = 36.0 / unit
            mark = cue
            bars = getattr(cue, "vf_bars", None)
            if bars:
                mark = bars[0]
            short = float(mark.get_top()[1]) - (float(heading.get_bottom()[1]) - wanted)
            if short <= 0.01:
                return
            word = rows[0][1] if len(rows[0]) > 1 else None
            room = short
            if word is not None:
                room = float(cue.get_bottom()[1]) - float(word.get_top()[1]) - (18.0 / unit)
            move = min(short, max(0.0, room))
            if move > 0.005:
                cue.shift(DOWN * move)

        def _balanced_pieces(self, text: str, latin: str, cjk: str, size: int, width: float) -> list[str]:
            """Fewest lines that fit, with the most even split. Pieces stay whole."""
            pieces = takeaway_pieces(text)
            cjk_text = any("\u4e00" <= ch <= "\u9fff" for ch in text)
            joiner = "" if cjk_text else " "

            def width_of(sample: str) -> float:
                return float(styled(sample, latin, cjk, size).width)

            def join(parts: list[str]) -> str:
                return joiner.join(parts)

            if width_of(text) <= width or len(pieces) <= 1:
                return [text]
            for count in range(2, len(pieces) + 1):
                fits: list[list[str]] = []

                def walk(start: int, left: int, acc: list[str]) -> None:
                    if left == 1:
                        fits.append(acc + [join(pieces[start:])])
                        return
                    for cut in range(start + 1, len(pieces) - left + 2):
                        walk(cut, left - 1, acc + [join(pieces[start:cut])])

                walk(0, count, [])
                ok = []
                for lines in fits:
                    widths = [width_of(line) for line in lines]
                    if max(widths) <= width + 0.02:
                        ok.append((max(widths) - min(widths), max(widths), lines))
                if ok:
                    ok.sort(key=lambda item: (item[0], item[1]))
                    return ok[0][2]
            return pieces

        def _line_group(self, text: str, latin: str, cjk: str, size: int, width: float, portrait: bool):
            """Keep a line whole when it fits. Otherwise break on a sentence or a word.

            Chinese breaks only at punctuation. English breaks at a sentence
            first, then at a balanced word boundary. The face size is not
            changed here, so every row stays on the shared size.
            """
            raw = (text or "").strip() or " "
            whole = styled(raw, latin, cjk, size)
            if float(whole.width) <= width:
                return whole
            # Two short sentences that are only slightly wider than the column
            # stay one line. "Take away six ones. Fifty-two." is about 1% over
            # the 9:16 column, and splitting it would put the answer on its own line.
            if (
                "." in raw
                and raw.count(".") >= 2
                and not any("\u4e00" <= ch <= "\u9fff" for ch in raw)
                and float(whole.width) <= width * 1.04
                and float(whole.width) > 0
            ):
                whole.scale(width / float(whole.width))
                return whole
            # A sentence break beats a word break: "Find the ten first. Then…"
            # stays two sentences when each one fits the column.
            if not any("\u4e00" <= ch <= "\u9fff" for ch in raw):
                # The period inside a.m., p.m., and $23.50 is not a sentence break.
                sentences = takeaway_sentences(raw)
                if len(sentences) > 1 and float(styled(raw, latin, cjk, size).width) > width:
                    lines: list[str] = []
                    for sentence in sentences:
                        if float(styled(sentence, latin, cjk, size).width) <= width:
                            lines.append(sentence)
                        else:
                            lines.extend(self._balanced_pieces(sentence, latin, cjk, size, width))
                    group = VGroup(*[styled(line, latin, cjk, size) for line in lines])
                    self._stack_lines(group, portrait)
                    return group
            chosen = self._balanced_pieces(raw, latin, cjk, size, width)
            group = VGroup(*[styled(line, latin, cjk, size) for line in chosen])
            self._stack_lines(group, portrait)
            return group

        def _stack_lines(self, group, portrait: bool) -> None:
            """Portrait centres each line. Landscape keeps a left edge."""
            if portrait:
                group.arrange(DOWN, buff=0.06)
            else:
                group.arrange(DOWN, buff=0.06, aligned_edge=LEFT)

        def _counted_recap(self, title, lines, latin: str, cjk: str) -> None:
            """Four ideas: light five, a big 5, move into a circle, an empty tray."""
            import math

            from manim import Circle

            dim = "#D5D0C6"
            count = max(1, int(self.vf_labels.get("count") or 5))
            radius = 0.30
            dots = VGroup(*[counter(dim, radius) for _ in range(count)])
            dots.arrange(RIGHT, buff=0.14)
            numbers = VGroup()
            for i, dot in enumerate(dots):
                num = _count_label(
                    str(i + 1), latin, cjk, 1.0,
                    size=28, color=WHITE, max_width=float(dot.width) * 0.72,
                )
                _seat_count_label(num, float(dot.get_center()[0]), float(dot.get_center()[1]))
                num.set_z_index(4)
                num.set_opacity(0)
                numbers.add(num)
            cue0 = VGroup(dots, numbers)

            big = Text("5", font=latin, font_size=78, color=NAVY)
            cue1 = VGroup(big)

            ring = 0.58
            anchors = VGroup(*[
                Circle(radius=0.01, stroke_opacity=0, fill_opacity=0)
                for _ in range(count)
            ])
            for i, pin in enumerate(anchors):
                ang = math.pi / 2 - i * 2 * math.pi / count
                pin.move_to([ring * math.cos(ang), ring * math.sin(ang), 0])
            movers = VGroup(*[counter(GREEN, 0.20) for _ in range(count)])
            for dot, pin in zip(movers, anchors):
                dot.move_to(pin)
            still = Text("5", font=latin, font_size=42, color=NAVY)
            # The pins are tiny. Measure the counters themselves, or the 5 lands on a dot.
            cluster_right = max(float(dot.get_right()[0]) for dot in movers)
            still.move_to([
                cluster_right + 0.36 + float(still.width) / 2.0,
                float(anchors.get_center()[1]),
                0,
            ])
            cue2 = VGroup(anchors, movers, still)

            tray = RoundedRectangle(
                width=2.70, height=1.15, corner_radius=0.14,
                stroke_color=NAVY, stroke_width=4, fill_color=WHITE, fill_opacity=1,
            )
            zero = Text("0", font=latin, font_size=54, color=NAVY)
            zero.move_to(tray)
            cue3 = VGroup(tray, zero)
            cues = [cue0, cue1, cue2, cue3]
            line_strings = [str(line) for line in list(lines)[:4]]
            rows = self._layout_takeaway(title, cues, line_strings, latin, cjk)
            words = [row[1] for row in rows]
            targets = [dot.get_center().copy() for dot in movers]
            home = anchors.get_center()
            for dot in movers:
                dot.move_to(home)
            self.add(numbers)

            lights = []
            for dot, num in zip(dots, numbers):
                lights.append(lambda dot=dot, num=num: AnimationGroup(
                    dot.animate.set_fill(GREEN, opacity=1),
                    num.animate.set_opacity(1),
                ))
            counted = self.marks_for(0)
            total = float((self.vf_durations or [0])[0] or 0)
            if len(counted) != count and total > 0:
                gap = total / (count + 1)
                counted = [gap * (i + 1) for i in range(count)]
            intro = AnimationGroup(FadeIn(title), FadeIn(words[0]), FadeIn(dots))
            self.spend_marked(0, lights, counted, intro=intro)
            self.spend(1, FadeIn(rows[1]))
            self._move_into_circle(2, words[2], still, movers, targets)
            self.spend(3, FadeIn(rows[3]))

        def _move_into_circle(self, index: int, words, still, movers, targets) -> None:
            total = 0.0
            durs = getattr(self, "vf_durations", []) or []
            if 0 <= index < len(durs):
                total = float(durs[index])
            fps = max(float(config.frame_rate or 15), 1.0)
            frame = 1.0 / fps
            if total <= frame:
                self.add(words, still, movers)
                for dot, dest in zip(movers, targets):
                    dot.move_to(dest)
                return
            intro_t = min(0.6, max(frame, total * 0.28))
            self.play(FadeIn(words), FadeIn(still), FadeIn(movers), run_time=intro_t)
            move_t = min(1.15, max(frame, (total - intro_t) * 0.62))
            self.play(
                *[dot.animate.move_to(dest) for dot, dest in zip(movers, targets)],
                run_time=move_t,
            )
            rest = total - intro_t - move_t
            if rest > frame / 2:
                self.wait(rest)

        def _ten_recap(self, title, lines, latin: str, cjk: str) -> None:
            """Four ideas, one frame size: one ten, thirteen, twenty, then the ones."""
            dim = "#D5D0C6"
            line_strings = [str(line) for line in list(lines)[:4]]

            def filled():
                frame = ten_cells()
                cell = frame[0]
                radius = min(float(cell.width), float(cell.height)) * 0.30
                dots = VGroup(*[counter(GREEN, radius) for _ in range(10)])
                for dot, box in zip(dots, frame):
                    dot.move_to(box)
                return frame, dots

            def beside(frame, color: str):
                cell = frame[0]
                radius = min(float(cell.width), float(cell.height)) * 0.30
                dots = VGroup(*[counter(color, radius) for _ in range(3)])
                dots.arrange(RIGHT, buff=max(0.06, radius * 0.55))
                dots.next_to(frame, RIGHT, buff=0.18)
                return dots

            def number(label: str, anchor):
                num = Text(str(label), font=latin, font_size=54, color=NAVY)
                num.next_to(anchor, RIGHT, buff=0.14)
                num.set_y(float(anchor.get_y()))
                return num

            frame0, dots0 = filled()
            cue0 = VGroup(frame0, dots0)
            frame1, dots1 = filled()
            ones1 = beside(frame1, GREEN)
            cue1 = VGroup(frame1, dots1, ones1, number("13", ones1))
            frame_a, dots_a = filled()
            frame_b, dots_b = filled()
            pair = VGroup(VGroup(frame_a, dots_a), VGroup(frame_b, dots_b))
            pair.arrange(RIGHT, buff=0.16)
            cue2 = VGroup(pair, number("20", pair))
            frame3, dots3 = filled()
            ones3 = beside(frame3, dim)
            cue3 = VGroup(frame3, dots3, ones3)
            cues = [cue0, cue1, cue2, cue3]
            rows = self._layout_takeaway(title, cues, line_strings, latin, cjk)
            words = [row[1] for row in rows]
            ring = SurroundingRectangle(frame3, color=GOLD, buff=0.07, stroke_width=5)
            ring.set_z_index(5)

            self.spend(0, FadeIn(title), FadeIn(rows[0]))
            self.spend(1, FadeIn(rows[1]))
            self.spend(2, FadeIn(rows[2]))
            lights = [lambda dot=dot: dot.animate.set_fill(GREEN, opacity=1) for dot in ones3]
            counted = self.marks_for(3)
            total = float((self.vf_durations or [0, 0, 0, 0])[3] or 0)
            if len(counted) != 3 and total > 0:
                start = total * 0.42
                span = total * 0.5
                counted = [start + span * (i + 0.5) / 3 for i in range(3)]
            intro = AnimationGroup(
                FadeIn(words[3]), FadeIn(frame3), FadeIn(dots3), FadeIn(ones3), FadeIn(ring),
            )
            self.spend_marked(3, lights, counted, intro=intro)

        def _ordinal_recap(self, title, lines, latin: str, cjk: str) -> None:
            """How many, the place from the left, the place from the right, then both."""
            info = self.vf_labels
            n = max(1, int(info.get("n") or 6))
            mark = max(1, min(n, int(info.get("mark") or 3)))
            left = str(info.get("left") or "")
            right = str(info.get("right") or "")
            total = str(info.get("total") or n)
            portrait = int(getattr(config, "pixel_height", 0) or 0) > int(getattr(config, "pixel_width", 0) or 0)
            # A short place label keeps an 80%-wide portrait row inside the picture band.
            label_frac = 0.38 if portrait else 0.85
            one_row = bool(info.get("one_row"))
            cues = [
                _ordinal_cue(n, mark, "total", latin, cjk, total=total, label_frac=label_frac, one_row=one_row),
                _ordinal_cue(n, mark, "left", latin, cjk, word=left, label_frac=label_frac, one_row=one_row),
                _ordinal_cue(n, mark, "right", latin, cjk, word=right, label_frac=label_frac, one_row=one_row),
                _ordinal_cue(n, mark, "both", latin, cjk, total=total, label_frac=label_frac, one_row=one_row),
            ]
            # One token size and one left edge. The place label sits in the
            # shared height, so label-plus-row is centred as one picture.
            boards = [cue[0] for cue in cues]
            for cue, board in zip(cues, boards):
                cue.shift(LEFT * float(board.get_left()[0]))
                cue.shift(DOWN * float(board.get_center()[1]))
            pad_left = min(float(cue.get_left()[0]) for cue in cues)
            pad_right = max(float(cue.get_right()[0]) for cue in cues)
            pad_top = max(float(cue.get_top()[1]) for cue in cues)
            pad_bottom = min(float(cue.get_bottom()[1]) for cue in cues)
            for cue in cues:
                pad = Rectangle(
                    width=max(0.01, pad_right - pad_left),
                    height=max(0.01, pad_top - pad_bottom),
                    stroke_opacity=0,
                    fill_opacity=0,
                )
                pad.move_to([(pad_left + pad_right) / 2.0, (pad_top + pad_bottom) / 2.0, 0])
                cue.add(pad)
            shown = [str(line) for line in list(lines)[:4]]
            while len(shown) < 4:
                shown.append(" ")
            if portrait:
                rows = self._layout_ordinal_portrait(
                    title, cues[: len(lines)], boards[: len(lines)], shown[: len(lines)], latin, cjk,
                )
            else:
                rows = self._layout_takeaway(title, cues[: len(lines)], shown[: len(lines)], latin, cjk)
            self.spend(0, FadeIn(title), FadeIn(rows[0]))
            for index in range(1, len(rows)):
                self.spend(index, FadeIn(rows[index]))

        def _pair_recap(self, title, lines, latin: str, cjk: str) -> None:
            """Even, odd, a pair of two, and — when set — that count in two rows of pairs."""
            info = self.vf_labels
            even = int(info.get("n") or 8)
            odd = int(info.get("odd") if info.get("odd") is not None else min(20, even + 1))
            radius = 0.16
            built = [
                _pair_static(even, radius, ring=False),
                _pair_static(odd, radius, ring=True),
                _pair_static(2, radius, ring=False),
            ]
            if info.get("also") is not None:
                also_n = int(info.get("also"))
                # Same counter size as the odd row. Ten slots wrap to two rows of five,
                # so nine pairs and the ringed leftover stay countable inside the picture column.
                built.append(_pair_static(also_n, radius, ring=bool(also_n % 2)))
            shown = [str(line) for line in list(lines)]
            cues = []
            boards = []
            for i, board in enumerate(built):
                if i == 3:
                    cues.append(board)
                    boards.append(board[0])
                else:
                    cues.append(board)
                    boards.append(board[0] if len(board) else board)
            for cue, board in zip(cues, boards):
                cue.shift(LEFT * float(board.get_left()[0]))
                cue.shift(DOWN * float(board.get_center()[1]))
            pad_left = min(float(cue.get_left()[0]) for cue in cues)
            pad_right = max(float(cue.get_right()[0]) for cue in cues)
            pad_top = max(float(cue.get_top()[1]) for cue in cues)
            pad_bottom = min(float(cue.get_bottom()[1]) for cue in cues)
            for cue in cues:
                pad = Rectangle(
                    width=max(0.01, pad_right - pad_left),
                    height=max(0.01, pad_top - pad_bottom),
                    stroke_opacity=0,
                    fill_opacity=0,
                )
                pad.move_to([(pad_left + pad_right) / 2.0, (pad_top + pad_bottom) / 2.0, 0])
                cue.add(pad)
            while len(shown) < len(cues):
                shown.append(" ")
            use = min(len(shown), len(cues))
            portrait = int(getattr(config, "pixel_height", 0) or 0) > int(getattr(config, "pixel_width", 0) or 0)
            if portrait:
                rows = self._layout_ordinal_portrait(
                    title, cues[:use], boards[:use], shown[:use], latin, cjk,
                )
            else:
                # The full text column, so "Eight makes four pairs. Eight is even."
                # stays one line at the floor size. Other motifs keep the 4% inset.
                rows = self._layout_takeaway(title, cues[:use], shown[:use], latin, cjk, text_fit=1.0)
            self.spend(0, FadeIn(title), FadeIn(rows[0]))
            for index in range(1, len(rows)):
                self.spend(index, FadeIn(rows[index]))

        def _heading_that_fits(self, heading, latin: str, cjk: str, n: int):
            """Keep a parts heading inside the safe width at the shared size.

            English wraps onto two centred lines when one line would cross the
            margin. A heading with no break shrinks only enough to fit.
            """
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            grid = takeaway_grid(pw, ph, max(1, int(n)))
            ref = Text(TAKEAWAY_HEADING_PROBE, font=latin, font_size=48, color=NAVY)
            band = float(grid["heading_h"])
            safe_w = float(grid["right"] - grid["left"])
            scale = (band * 0.52) / float(ref.height) if float(ref.height) else 1.0
            if float(ref.width) * scale > safe_w * 0.92:
                scale = (safe_w * 0.92) / float(ref.width)
            limit = safe_w * 0.96
            text = str(self.vf_labels.get("title") or "")
            words = text.split()

            def too_wide(mob) -> bool:
                return float(mob.width) * scale > limit

            if len(words) >= 2 and too_wide(heading):
                best = None
                for cut in range(1, len(words)):
                    left = styled(" ".join(words[:cut]), latin, cjk, 48)
                    right = styled(" ".join(words[cut:]), latin, cjk, 48)
                    wider = max(float(left.width), float(right.width))
                    if best is None or wider < best[0]:
                        best = (wider, left, right)
                block = VGroup(best[1], best[2]).arrange(DOWN, buff=0.06)
                if not too_wide(block) and float(block.height) * scale <= band * 0.92:
                    return block
                heading = block
            if too_wide(heading) and float(heading.width) > 0:
                heading.scale(limit / (float(heading.width) * scale))
            if float(heading.height) * scale > band * 0.92 > 0:
                heading.scale((band * 0.92) / (float(heading.height) * scale))
            return heading

        def _part_recap(self, title, lines, latin: str, cjk: str) -> None:
            """Each bond is two coloured parts, or one green whole."""
            title = self._heading_that_fits(title, latin, cjk, len(lines))
            info = self.vf_labels
            bonds = list(info.get("bonds") or [[3, 4], [5, 2], [7], [4, 8]])
            cues = []
            boards = []
            for bond in bonds:
                nums = [int(n) for n in bond]
                if len(nums) == 1:
                    cue = _part_dots(nums[0], 0, 0.15)
                elif len(nums) == 2 and nums[1] < 0:
                    cue = _part_dots(nums[0], 0, 0.15, gone=-nums[1])
                else:
                    cue = _part_dots(nums[0], nums[1], 0.15, zero_mat=True)
                cues.append(cue)
                boards.append(cue)
            for cue in cues:
                cue.shift(LEFT * float(cue.get_left()[0]))
                cue.shift(DOWN * float(cue.get_center()[1]))
            pad_left = min(float(cue.get_left()[0]) for cue in cues)
            pad_right = max(float(cue.get_right()[0]) for cue in cues)
            pad_top = max(float(cue.get_top()[1]) for cue in cues)
            pad_bottom = min(float(cue.get_bottom()[1]) for cue in cues)
            for cue in cues:
                pad = Rectangle(
                    width=max(0.01, pad_right - pad_left),
                    height=max(0.01, pad_top - pad_bottom),
                    stroke_opacity=0,
                    fill_opacity=0,
                )
                pad.move_to([(pad_left + pad_right) / 2.0, (pad_top + pad_bottom) / 2.0, 0])
                cue.add(pad)
            shown = [str(line) for line in list(lines)]
            while len(shown) < len(cues):
                shown.append(" ")
            use = min(len(shown), len(cues))
            portrait = int(getattr(config, "pixel_height", 0) or 0) > int(getattr(config, "pixel_width", 0) or 0)
            if portrait:
                rows = self._layout_ordinal_portrait(
                    title, cues[:use], boards[:use], shown[:use], latin, cjk,
                )
            else:
                rows = self._layout_takeaway(title, cues[:use], shown[:use], latin, cjk, text_fit=1.0)
            self.spend(0, FadeIn(title), FadeIn(rows[0]))
            for index in range(1, len(rows)):
                self.spend(index, FadeIn(rows[index]))

        def _layout_ordinal_portrait(self, heading, cues, boards, lines, latin: str, cjk: str) -> list:
            """Portrait ordinal rows share one size, about 80% of the safe width."""
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1080
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1920
            grid = takeaway_grid(pw, ph, len(lines))
            self._place_heading(heading, grid)
            font = self._body_font(latin, grid)
            words = [
                self._line_group(text, latin, cjk, font, float(grid["text_w"]) * 0.96, True)
                for text in lines
            ]
            zone = float(grid["cell_h"]) * (1.0 - TAKEAWAY_PORTRAIT_VISUAL) * 0.92
            tallest = max((float(word.height) for word in words), default=0.0)
            if tallest > zone > 0:
                shrink = zone / tallest
                for word in words:
                    word.scale(shrink)
            safe_w = float(grid["right"] - grid["left"])
            board_w = max((float(board.width) for board in boards), default=1.0) or 1.0
            scale = (0.80 * safe_w) / board_w
            for cue in cues:
                cue.scale(scale)
            # Stay in the top half of the cell so the sentence underneath still fits.
            vis_h = float(grid["cell_h"]) * 0.50
            tall = max((float(cue.height) for cue in cues), default=0.0)
            if tall > vis_h > 0:
                fit = vis_h / tall
                for cue in cues:
                    cue.scale(fit)
            rows = []
            for cue, word, cell in zip(cues, words, grid["cells"]):
                zone_top = float(cell["top"])
                half = zone_top - float(grid["cell_h"]) * 0.50
                cx = (float(grid["left"]) + float(grid["right"])) / 2.0
                cue.move_to([cx, (zone_top + half) / 2.0, 0])
                if float(cue.get_top()[1]) > zone_top:
                    cue.shift(DOWN * (float(cue.get_top()[1]) - zone_top))
                text_top = min(half, float(cue.get_bottom()[1]) - 0.04)
                text_bot = float(cell["bottom"])
                word.move_to([cx, (text_top + text_bot) / 2.0, 0])
                rows.append(VGroup(cue, word))
            return rows

    def _wrapped(text: str, latin: str, cjk: str, size: int):
        raw = (text or "").strip() or " "
        parts: list[str] = []
        buf = ""
        limit = 18 if any("\u4e00" <= ch <= "\u9fff" for ch in raw) else 32
        for ch in raw:
            buf += ch
            if ch in ".!?。！？" and len(buf.strip()) > 6:
                parts.append(buf.strip())
                buf = ""
            elif ch == " " and len(buf) >= limit:
                parts.append(buf.strip())
                buf = ""
        if buf.strip():
            parts.append(buf.strip())
        lines = VGroup(*[styled(part, latin, cjk, size) for part in (parts or [raw])])
        lines.arrange(DOWN, buff=0.06, aligned_edge=LEFT)
        return lines

    def _mini_track(values, marked, latin: str):
        cells = VGroup()
        nums = VGroup()
        for value in values:
            box = RoundedRectangle(
                width=0.46, height=0.4, corner_radius=0.06,
                stroke_color=NAVY, stroke_width=2.5, fill_color=WHITE, fill_opacity=1,
            )
            num = Text(str(value), font=latin, font_size=18, color=NAVY)
            num.move_to(box)
            cells.add(box)
            nums.add(num)
        cells.arrange(RIGHT, buff=0.05)
        for num, box in zip(nums, cells):
            num.move_to(box)
        marker = RoundedRectangle(
            width=0.42, height=0.34, corner_radius=0.05,
            stroke_color=GOLD, stroke_width=4, fill_color=GOLD, fill_opacity=0.4,
        )
        marker.set_z_index(1)
        marker.move_to(cells[list(values).index(marked)])
        return VGroup(cells, nums, marker)

    def _takeaway_cue(motif: str, index: int, latin: str):
        if motif == "ten_frame":
            if index == 1:
                frames = VGroup(ten_cells(), ten_cells()).arrange(RIGHT, buff=0.12)
                frames.scale(0.28)
                return frames
            frame = ten_cells()
            frame.scale(0.32)
            return frame
        if motif == "track":
            if index == 0:
                return _mini_track(range(9, 13), 12, latin)
            if index == 1:
                return _mini_track(range(17, 21), 17, latin)
            return _mini_track([12, 11, 10, 9], 9, latin)
        if index == 2:
            tray = RoundedRectangle(
                width=1.3, height=0.7, corner_radius=0.1,
                stroke_color=NAVY, stroke_width=3, fill_color=WHITE, fill_opacity=1,
            )
            return tray
        n = 5 if index == 1 else 3
        dots = VGroup(*[counter(GREEN, 0.12) for _ in range(n)])
        dots.arrange(RIGHT, buff=0.08)
        return dots

    class NumberBlocks(_Board):
        """Tens up to 100, hundred-squares above 100, a comparison, an order, a hop, or groups."""

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            mode = str(labels.get("mode") or self.vf_mode or "tens")
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            title = self._label(labels.get("title") or "", latin, cjk)
            if mode == "compare":
                self._compare(labels, latin, cjk, portrait, title)
            elif mode == "order":
                self._order(labels, latin, cjk, portrait, title)
            elif mode == "hop":
                self._hop(labels, latin, cjk, title)
            elif mode == "groups":
                self._groups(labels, latin, cjk, portrait, title)
            elif mode == "numeral":
                self._numeral(labels, latin, cjk, portrait, title)
            else:
                self._tens(labels, latin, cjk, title)

        def _label(self, text, latin, cjk, scale=1.0):
            glyph = styled(str(text) if str(text).strip() else " ", latin, cjk, 64)
            target = _ordinal_label_height() * scale
            if float(glyph.height) > 0:
                glyph.scale(target / float(glyph.height))
            return glyph

        def _limits(self):
            left, right, bot, top = _safe_limits()
            return left, right, bot, top, right - left, top - bot

        def _fit_width(self, mob, max_w):
            if float(mob.width) > max_w > 0:
                mob.scale(max_w / float(mob.width))
            return mob

        def _seat(self, stack):
            left, right, bot, top, max_w, max_h = self._limits()
            self._fit_width(stack, max_w * 0.98)
            if float(stack.height) > max_h and float(stack.height) > 0:
                stack.scale(max_h / float(stack.height))
            stack.move_to([(left + right) / 2.0, (bot + top) / 2.0, 0])
            return stack

        def _rod(self, w, h):
            return RoundedRectangle(
                width=w,
                height=h,
                corner_radius=min(0.08, h * 0.12),
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=GREEN,
                fill_opacity=1,
            )

        def _bundles(self, count, latin, cjk, *, rod_w, rod_h, cols, pair_ones=False, show_zero=True):
            tens, ones = divmod(int(count), 10)
            rods = VGroup(*[self._rod(rod_w, rod_h) for _ in range(tens)])
            if tens:
                used = min(cols, tens)
                rods.arrange_in_grid(rows=(tens + used - 1) // used, cols=used, buff=0.1)
            if ones:
                cube_r = _ordinal_label_height() * 0.62 if pair_ones else min(0.15, rod_h * 0.2)
                cubes = [counter(GOLD, cube_r) for _ in range(ones)]
                if pair_ones and ones >= 2:
                    bits = []
                    i = 0
                    while i + 1 < ones:
                        pair = VGroup(cubes[i], cubes[i + 1]).arrange(RIGHT, buff=0.12)
                        frame = RoundedRectangle(
                            width=float(pair.width) + 0.36,
                            height=float(pair.height) + 0.32,
                            corner_radius=0.1,
                            stroke_color=NAVY,
                            stroke_width=4,
                            fill_color=WHITE,
                            fill_opacity=1,
                        )
                        pair.move_to(frame)
                        bits.append(VGroup(frame, pair))
                        i += 2
                    if i < ones:
                        lone = cubes[i]
                        ring = SurroundingRectangle(lone, color=GOLD, buff=0.2, stroke_width=8)
                        ring.set_fill(opacity=0)
                        bits.append(VGroup(lone, ring))
                    loose = VGroup(*bits).arrange(RIGHT, buff=0.28)
                else:
                    loose = VGroup(*cubes).arrange(RIGHT, buff=0.08)
            elif show_zero:
                zero = self._label("0", latin, cjk)
                mat = RoundedRectangle(
                    width=max(float(zero.width) + 0.42, rod_w * 2.4),
                    height=float(zero.height) + 0.34,
                    corner_radius=0.1,
                    stroke_color=NAVY,
                    stroke_width=3,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                zero.move_to(mat)
                loose = VGroup(mat, zero)
            else:
                loose = VGroup()
            if tens and len(loose):
                pic = VGroup(rods, loose).arrange(DOWN, buff=0.16)
            elif tens:
                pic = rods
            else:
                pic = loose
            return pic, rods, loose

        def _show(self, index, *mobs):
            chosen = [mob for mob in mobs if mob is not None]
            if not chosen:
                self.spend(index)
                return
            self.spend_each(index, [lambda chosen=chosen: AnimationGroup(*[mob.animate.set_opacity(1) for mob in chosen])])

        def _different_place(self, a: int, b: int) -> str:
            for name, unit in (("thousands", 1000), ("hundreds", 100), ("tens", 10), ("ones", 1)):
                if (int(a) // unit) % 10 != (int(b) // unit) % 10:
                    return name
            return ""

        def _fifty(self, side: float):
            """A half hundred-grid: five rows of ten. It is the fifty in 250."""
            side = max(0.16, float(side))
            width, height = side, side * 0.5
            body = RoundedRectangle(
                width=width,
                height=height,
                corner_radius=min(0.06, height * 0.12),
                stroke_color=NAVY,
                stroke_width=2.5,
                fill_color="#7EAF6A",
                fill_opacity=1,
            )
            lines = VGroup()
            for i in range(1, 10):
                x = -width / 2.0 + i * width / 10.0
                lines.add(Line([x, -height / 2.0, 0], [x, height / 2.0, 0], stroke_color=WHITE, stroke_width=1.1))
            for i in range(1, 5):
                y = -height / 2.0 + i * height / 5.0
                lines.add(Line([-width / 2.0, y, 0], [width / 2.0, y, 0], stroke_color=WHITE, stroke_width=1.1))
            lines.move_to(body)
            return VGroup(body, lines)

        def _thousand(self, side: float, *, floor: float = 0.36):
            """One thousand: a short stack of hundred-grids, not ten separate squares."""
            side = max(float(floor), float(side))
            shift = side * 0.07
            faces = VGroup()
            for i in range(3, -1, -1):
                face = self._flat(side * 0.9, floor=floor * 0.9)
                face.shift(RIGHT * shift * i + UP * shift * i)
                faces.add(face)
            return faces

        def _models(self, kind: str, count: int, unit: float):
            count = max(1, int(count))
            unit = max(0.2, float(unit))
            if kind == "thousands":
                mobs = [self._thousand(unit) for _ in range(count)]
                cols = 2 if count > 2 else count
                buff = unit * 0.1
            elif kind == "hundreds":
                mobs = [self._flat(unit) for _ in range(count)]
                cols = 3 if count > 3 else count
                buff = unit * 0.08
            elif kind == "tens":
                mobs = [self._rod(unit * 0.34, unit * 0.92) for _ in range(count)]
                cols = min(5, count)
                buff = unit * 0.08
            else:
                radius = min(0.14, max(0.07, unit * 0.18))
                mobs = [counter(GOLD, radius) for _ in range(count)]
                cols = min(5, count)
                buff = 0.06
            group = VGroup(*mobs)
            group.arrange_in_grid(rows=(count + cols - 1) // cols, cols=cols, buff=buff)
            return group

        def _cjk_heading(self, name: str) -> bool:
            return any("\u4e00" <= ch <= "\u9fff" for ch in str(name))

        def _four_picture(self, count, latin, cjk, places, *, unit, portrait):
            """Place models only. Headings are mounted after the models are fitted."""
            thousands, rem = divmod(int(count), 1000)
            hundreds, rem = divmod(rem, 100)
            tens, ones = divmod(rem, 10)
            counts = (thousands, hundreds, tens, ones)
            kinds = ("thousands", "hundreds", "tens", "ones")
            names = [str(item) for item in (places or [])][:4]
            while len(names) < 4:
                names.append(" ")
            columns = []
            column_map = {}
            zeros = []
            for kind, n in zip(kinds, counts):
                if n <= 0:
                    models = self._zero_mat(latin, cjk, max(unit * 1.35, 0.62))
                    zeros.append(models)
                else:
                    models = self._models(kind, n, unit)
                columns.append(models)
                column_map[kind] = models
            if portrait:
                # The lower headings, including 十位, sit in the gap under the top row.
                gap = _ordinal_label_height() + 0.18
                grid = VGroup(
                    VGroup(columns[0], columns[1]).arrange(RIGHT, buff=0.28),
                    VGroup(columns[2], columns[3]).arrange(RIGHT, buff=0.28),
                ).arrange(DOWN, buff=gap)
            else:
                grid = VGroup(*columns).arrange(RIGHT, buff=0.18)
            grid.vf_columns = column_map
            grid.vf_zeros = zeros
            grid.vf_counts = counts
            grid.vf_names = names
            grid.vf_heads = []
            return grid

        def _mount_place_heads(self, pic, latin, cjk):
            """Put place names above the fitted models.

            Chinese names stay at the label floor. Scaling them with the
            blocks turns 十 into a plus. English names may shrink to the
            column, which already keeps 10 readable.
            """
            names = list(getattr(pic, "vf_names", []) or [])
            if len(names) < 4:
                return []
            for old in list(getattr(pic, "vf_heads", []) or []):
                if old in pic.submobjects:
                    pic.remove(old)
            kinds = ("thousands", "hundreds", "tens", "ones")
            floor = _ordinal_label_height()
            heads = []
            for kind, name in zip(kinds, names):
                models = pic.vf_columns[kind]
                # Noto's 十 is a symmetric cross and reads as a plus above the
                # blocks. 十位 keeps the same place and shows the vertical stroke.
                shown = "十位" if str(name) == "十" else str(name)
                head = self._label(shown, latin, cjk, 1.0 if self._cjk_heading(shown) else 0.85)
                head.vf_text = shown
                head.vf_place_head = True
                if not self._cjk_heading(name):
                    cap = max(float(models.width), floor * 1.15)
                    if float(head.width) > cap > 0:
                        head.scale(cap / float(head.width))
                head.next_to(models, UP, buff=0.06)
                pic.add(head)
                models.vf_head = head
                heads.append(head)
            pic.vf_heads = heads
            self._uncollide_cjk_heads(heads)
            self._keep_heads_off_models(pic)
            return heads

        def _overlaps(self, a, b, pad: float = 0.02) -> bool:
            return (
                float(a.get_right()[0]) > float(b.get_left()[0]) + pad
                and float(a.get_left()[0]) < float(b.get_right()[0]) - pad
                and float(a.get_top()[1]) > float(b.get_bottom()[1]) + pad
                and float(a.get_bottom()[1]) < float(b.get_top()[1]) - pad
            )

        def _keep_heads_off_models(self, pic):
            """A wide 十位 must not cover another column's blocks."""
            floor = _ordinal_label_height() * 0.78
            columns = list(pic.vf_columns.values())
            for head in pic.vf_heads:
                own = next((col for col in columns if getattr(col, "vf_head", None) is head), None)
                anchor = own.get_top() if own is not None else head.get_bottom()
                for _ in range(8):
                    hit = any(
                        col is not own and self._overlaps(head, col)
                        for col in columns
                    )
                    if not hit or float(head.height) <= floor:
                        break
                    head.scale(0.88, about_point=anchor)

        def _remember_place_heads(self, *pics):
            held = []
            for pic in pics:
                held.extend(getattr(pic, "vf_heads", []) or [])
            self.vf_place_heads = held

        def _bound_ring(self, mobs, stroke_width=7):
            mobs = [mob for mob in mobs if mob is not None]
            left = min(float(mob.get_left()[0]) for mob in mobs) - 0.06
            right = max(float(mob.get_right()[0]) for mob in mobs) + 0.06
            bottom = min(float(mob.get_bottom()[1]) for mob in mobs) - 0.06
            top = max(float(mob.get_top()[1]) for mob in mobs) + 0.06
            rect = Rectangle(
                width=max(0.12, right - left),
                height=max(0.12, top - bottom),
                stroke_color=GOLD,
                stroke_width=stroke_width,
                fill_opacity=0,
            )
            rect.move_to([(left + right) / 2.0, (bottom + top) / 2.0, 0])
            rect.set_fill(opacity=0)
            return rect

        def _uncollide_cjk_heads(self, heads):
            """Shrink Chinese headings together if a fitted row would overlap."""
            cjk = [head for head in heads if self._cjk_heading(getattr(head, "vf_text", ""))]
            if len(cjk) < 2:
                return
            floor = _ordinal_label_height() * 0.92

            def rows_of():
                pending = sorted(cjk, key=lambda mob: float(mob.get_center()[1]), reverse=True)
                grouped = []
                while pending:
                    top = float(pending[0].get_center()[1])
                    band = [mob for mob in pending if abs(float(mob.get_center()[1]) - top) < 0.2]
                    pending = [mob for mob in pending if mob not in band]
                    grouped.append(sorted(band, key=lambda mob: float(mob.get_center()[0])))
                return grouped

            for _ in range(8):
                crowded = False
                for row in rows_of():
                    for left, right in zip(row, row[1:]):
                        if float(left.get_right()[0]) + 0.03 > float(right.get_left()[0]):
                            crowded = True
                            break
                if not crowded:
                    return
                if min(float(head.height) for head in cjk) <= floor:
                    return
                for head in cjk:
                    head.scale(0.92, about_point=head.get_bottom())

        def _restore_cjk_place_heads(self, *pics):
            """Seat can scale a stack. Put Chinese headings back on the floor."""
            target = _ordinal_label_height()
            for pic in pics:
                heads = [
                    head for head in (getattr(pic, "vf_heads", []) or [])
                    if self._cjk_heading(getattr(head, "vf_text", ""))
                ]
                for head in heads:
                    height = float(head.height)
                    if target * 0.98 > height > 0:
                        head.scale(target / height, about_point=head.get_bottom())
                self._uncollide_cjk_heads(heads)
                self._keep_heads_off_models(pic)

        def _fit_models(self, pic, max_w: float, max_h: float):
            if float(pic.height) > max_h > 0.3:
                pic.scale(max_h / float(pic.height))
            self._fit_width(pic, max_w)
            return pic

        def _with_head(self, mob):
            head = getattr(mob, "vf_head", None)
            if head is None:
                return [mob]
            return [mob, head]

        def _four_digits(self, labels, latin, cjk, title):
            count = int(labels.get("count") or 0)
            also = labels.get("also")
            places = labels.get("places") or ["1000", "100", "10", "1"]
            focus = str(labels.get("focus") or "")
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            unit = 0.48 if portrait else 0.62
            if also is not None:
                unit = 0.34 if portrait else 0.4
            pic = self._four_picture(count, latin, cjk, places, unit=unit, portrait=portrait)
            number = self._label(str(count), latin, cjk, 1.45)
            head_h = _ordinal_label_height()
            if also is None:
                room = max_h - float(title.height) - float(number.height) - head_h - 0.55
                self._fit_models(pic, max_w * 0.96, room)
                self._mount_place_heads(pic, latin, cjk)
                stack = self._seat(VGroup(title, pic, number).arrange(DOWN, buff=0.16))
                self._restore_cjk_place_heads(pic)
                focus_ring = None
                if focus in getattr(pic, "vf_columns", {}):
                    column = pic.vf_columns[focus]
                    focus_ring = self._bound_ring(self._with_head(column), stroke_width=7)
                    focus_ring.set_stroke(opacity=0)
                title.set_opacity(0)
                number.set_opacity(0)
                for col in pic.vf_columns.values():
                    for mob in self._with_head(col):
                        mob.set_opacity(0)
                self.add(stack)
                if focus_ring is not None:
                    self.add(focus_ring)
                self.vf_picture = pic
                self.vf_number = number
                self.vf_title = title
                self.vf_focus = focus_ring
                thousands = self._with_head(pic.vf_columns["thousands"])
                rest = []
                for name in ("hundreds", "tens", "ones"):
                    rest.extend(self._with_head(pic.vf_columns[name]))

                def reveal(mobs, ring=None):
                    def play(mobs=mobs, ring=ring):
                        if ring is not None:
                            ring.set_fill(opacity=0)
                            ring.set_stroke(opacity=1)
                        return AnimationGroup(*[mob.animate.set_opacity(1) for mob in mobs])
                    return play

                if focus == "thousands":
                    self.spend_each(0, [reveal([title, *thousands], focus_ring)])
                    self.spend_each(1, [reveal(rest)])
                elif focus_ring is not None:
                    self.spend_each(0, [reveal([title, *thousands])])
                    self.spend_each(1, [reveal(rest, focus_ring)])
                else:
                    self._show(0, title, *thousands)
                    self._show(1, *rest)
                self._show(2, number)
                self._remember_place_heads(pic)
                return

            other = self._four_picture(int(also), latin, cjk, places, unit=unit, portrait=portrait)
            other_num = self._label(str(int(also)), latin, cjk, 1.35)
            note = self._label(str(labels.get("zero_note") or "0"), latin, cjk, 1.0)
            head_rows = 2 if portrait else 1
            room = max_h - float(title.height) - float(note.height) - head_h * head_rows - 0.6
            model_cap = max_w * (0.96 if portrait else 0.46)
            self._fit_models(pic, model_cap, room / (2 if portrait else 1))
            self._fit_models(other, model_cap, room / (2 if portrait else 1))
            self._mount_place_heads(pic, latin, cjk)
            self._mount_place_heads(other, latin, cjk)
            left = VGroup(pic, number)
            right = VGroup(other, other_num)
            pair = VGroup(left, right)
            across = DOWN if portrait else RIGHT

            def pack():
                left.arrange(DOWN, buff=0.1)
                right.arrange(DOWN, buff=0.1)
                pair.arrange(across, buff=0.16 if portrait else 0.28)

            pack()
            stack = self._seat(VGroup(title, pair, note).arrange(DOWN, buff=0.14))
            self._restore_cjk_place_heads(pic, other)
            zero_rings = []
            for board in (pic, other):
                for mat in getattr(board, "vf_zeros", []):
                    box = SurroundingRectangle(mat, color=GOLD, buff=0.04, stroke_width=5)
                    box.set_fill(opacity=0)
                    zero_rings.append(box)
            for mob in (title, left, right, note):
                mob.set_opacity(0)
            self.add(stack)
            self.vf_picture = pic
            self.vf_other = other
            self.vf_number = number
            self.vf_title = title
            self._show(0, title, left)
            self._show(1, right)
            if zero_rings:
                self.spend(2, AnimationGroup(note.animate.set_opacity(1), *[Create(box) for box in zero_rings]))
            else:
                self._show(2, note)
            self._remember_place_heads(pic, other)

        def _exchange(self, labels, latin, cjk, title):
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            one = self._flat(1.35 if portrait else 1.65)
            small = 0.36 if portrait else 0.42
            grids = VGroup(*[self._flat(small) for _ in range(10)])
            grids.arrange_in_grid(rows=2, cols=5, buff=0.05)
            block = self._thousand(0.95 if portrait else 1.15)
            eq = self._label("=", latin, cjk, 1.6)
            number = self._label("1000", latin, cjk, 1.5)
            if portrait:
                top = VGroup(one, grids).arrange(DOWN, buff=0.12)
                low = VGroup(eq, block).arrange(RIGHT, buff=0.18)
                body = VGroup(top, low, number)
            else:
                row = VGroup(one, grids, eq, block)
                body = VGroup(row, number)
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            room = max_h - float(title.height) - 0.4

            def pack():
                if portrait:
                    top.arrange(DOWN, buff=0.12)
                    low.arrange(RIGHT, buff=0.18)
                    body.arrange(DOWN, buff=0.12)
                else:
                    row.arrange(RIGHT, buff=0.18)
                    body.arrange(DOWN, buff=0.14)

            pack()
            for _ in range(8):
                if float(body.width) <= max_w * 0.96 and float(body.height) <= room:
                    break
                for mob in (one, grids, block):
                    mob.scale(0.88)
                pack()
            stack = self._seat(VGroup(title, body).arrange(DOWN, buff=0.16))
            for mob in (title, one, grids, eq, block, number):
                mob.set_opacity(0)
            self.add(stack)
            self.vf_sign = eq
            self.vf_number = number
            self.vf_title = title
            self.vf_grids = grids
            self._show(0, title, one)
            self._show(1, grids)
            self._show(2, eq, block, number)

        def _digit_board(self, number, latin, cjk, places):
            text = f"{int(number):04d}"
            names = [str(item) for item in (places or [])][:4]
            while len(names) < 4:
                names.append(" ")
            cells = []
            zeros = []
            for ch, name in zip(text, names):
                glyph = self._label(ch, latin, cjk, 1.65)
                head = self._label(name, latin, cjk, 0.78)
                box = RoundedRectangle(
                    width=max(float(glyph.width), min(float(head.width), float(glyph.width) * 1.8)) + 0.32,
                    height=float(glyph.height) + 0.3,
                    corner_radius=0.1,
                    stroke_color=NAVY,
                    stroke_width=4,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                glyph.move_to(box)
                if float(head.width) > float(box.width) * 0.92:
                    head.scale(float(box.width) * 0.92 / float(head.width))
                cell = VGroup(VGroup(box, glyph), head).arrange(DOWN, buff=0.08)
                cell.vf_digit = glyph
                cell.vf_head = head
                cell.vf_box = box
                cells.append(cell)
                if ch == "0":
                    zeros.append(cell)
            row = VGroup(*cells).arrange(RIGHT, buff=0.12)
            row.vf_cells = cells
            row.vf_zeros = zeros
            return row

        def _numeral(self, labels, latin, cjk, portrait, title):
            number = int(labels.get("n") or 0)
            also = labels.get("also")
            places = labels.get("places") or ["1000", "100", "10", "1"]
            primary = self._digit_board(number, latin, cjk, places)
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            if also is not None:
                secondary = self._digit_board(int(also), latin, cjk, places)
                pair = VGroup(primary, secondary)
                pair.arrange(DOWN if portrait else RIGHT, buff=0.28 if portrait else 0.4)
                self._fit_width(pair, max_w * 0.96)
                room = max_h - float(title.height) - 0.4
                if float(pair.height) > room > 0.4:
                    pair.scale(room / float(pair.height))
                stack = self._seat(VGroup(title, pair).arrange(DOWN, buff=0.22))
                frames = []
                for board in (primary, secondary):
                    frame = SurroundingRectangle(board, color=GOLD, buff=0.08, stroke_width=6)
                    frame.set_fill(opacity=0)
                    frames.append(frame)
                for mob in (title, primary, secondary):
                    mob.set_opacity(0)
                self.add(stack)
                self.vf_number = primary
                self.vf_title = title
                self._show(0, title, primary)
                self._show(1, secondary)
                self.spend(2, AnimationGroup(*[Create(frame) for frame in frames]))
                return
            self._fit_width(primary, max_w * 0.96)
            room = max_h - float(title.height) - 0.45
            if float(primary.height) > room > 0.4:
                primary.scale(room / float(primary.height))
            stack = self._seat(VGroup(title, primary).arrange(DOWN, buff=0.24))
            frame = SurroundingRectangle(primary, color=GOLD, buff=0.1, stroke_width=7)
            frame.set_fill(opacity=0)
            title.set_opacity(0)
            zeros = list(primary.vf_zeros)
            nonzero = [cell for cell in primary.vf_cells if cell not in zeros]
            for cell in primary.vf_cells:
                cell.set_opacity(0)
            self.add(stack)
            self.vf_number = primary
            self.vf_title = title
            if zeros:
                self._show(0, title, *nonzero)
                rings = []
                for cell in zeros:
                    ring = SurroundingRectangle(cell.vf_box, color=GOLD, buff=0.05, stroke_width=6)
                    ring.set_fill(opacity=0)
                    rings.append(ring)

                def reveal_zeros(zeros=zeros, rings=rings):
                    for cell in zeros:
                        cell.set_opacity(1)
                    return AnimationGroup(*[Create(ring) for ring in rings])

                self.spend_each(1, [reveal_zeros])
            else:
                # No empty place: digits first, place names on the next line.
                for cell in primary.vf_cells:
                    cell.vf_head.set_opacity(0)

                def reveal_digits(title=title, cells=primary.vf_cells):
                    for cell in cells:
                        cell.set_opacity(1)
                        cell.vf_head.set_opacity(0)
                    return title.animate.set_opacity(1)

                self.spend_each(0, [reveal_digits])
                self._show(1, *[cell.vf_head for cell in primary.vf_cells])
            self.spend(2, Create(frame))

        def _hop_wide(self, labels, latin, cjk, title, start, end, hop_step):
            step_by = hop_step if end >= start else -hop_step
            values = list(range(int(start), int(end) + step_by, step_by))
            sample = self._label(str(max(values, key=lambda n: len(str(n)))), latin, cjk, 1.0)
            answer = self._label(str(end), latin, cjk, 1.4)
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            # The track uses the safe width. The title and the landing number stay full size.
            budget = max_w * 0.96
            room = max_h - float(title.height) - float(answer.height) - 0.7
            gap = 0.1
            glyph_w = max(float(sample.width), 0.2)
            glyph_h = max(float(sample.height), 0.2)

            def fit(cols: int):
                rows = (len(values) + cols - 1) // cols
                cell_w = (budget - gap * (cols - 1)) / cols
                scale = 1.0 if glyph_w <= cell_w * 0.86 else (cell_w * 0.86) / glyph_w
                row_h = glyph_h * scale + 0.2
                total_h = rows * row_h + gap * (rows - 1)
                return scale, total_h, cell_w

            chosen = None
            for cols in range(len(values), 0, -1):
                scale, total_h, cell_w = fit(cols)
                if total_h <= max(room, 0.4) and scale >= 0.92:
                    chosen = (cols, scale, cell_w)
                    break
            if chosen is None:
                best = None
                for cols in range(1, len(values) + 1):
                    scale, total_h, cell_w = fit(cols)
                    if total_h <= max(room, 0.4) and (best is None or scale > best[1]):
                        best = (cols, scale, cell_w)
                chosen = best or (min(2, len(values)), 0.75, budget)
            cols, scale, cell_w = chosen
            pad_w = min(cell_w, glyph_w * scale + 0.22)
            pad_h = glyph_h * scale + 0.2
            rows_n = (len(values) + cols - 1) // cols
            boxes = {}
            grid = VGroup()
            for i, value in enumerate(values):
                num = self._label(str(value), latin, cjk, 1.0)
                if scale < 0.999:
                    num.scale(scale)
                box = RoundedRectangle(
                    width=pad_w,
                    height=pad_h,
                    corner_radius=0.1,
                    stroke_color=NAVY,
                    stroke_width=3,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                num.move_to(box)
                card = VGroup(box, num)
                r, c = divmod(i, cols)
                in_row = min(cols, len(values) - r * cols)
                card.move_to([
                    (c - (in_row - 1) / 2.0) * (pad_w + gap),
                    ((rows_n - 1) / 2.0 - r) * (pad_h + gap),
                    0,
                ])
                boxes[value] = card
                grid.add(card)
            marker = RoundedRectangle(
                width=pad_w * 1.08,
                height=pad_h * 1.12,
                corner_radius=0.12,
                stroke_color=GOLD,
                stroke_width=8,
                fill_opacity=0,
            )
            marker.set_fill(opacity=0)
            body = VGroup(title, grid, answer).arrange(DOWN, buff=0.22)
            # A wide track shrinks on its own. The title and the landing number stay large.
            for _ in range(6):
                if float(body.width) <= budget and float(body.height) <= max_h * 0.98:
                    break
                if float(grid.width) > 0.3:
                    grid.scale(0.9)
                body.arrange(DOWN, buff=0.22)
            stack = self._seat(body)
            home = boxes[start]
            marker.stretch_to_fit_width(max(0.2, float(home.width) * 1.04))
            marker.stretch_to_fit_height(max(0.2, float(home.height) * 1.06))
            marker.move_to(home)
            answer.set_opacity(0)
            marker.set_stroke(opacity=0)
            title.set_opacity(0)
            self.add(stack, marker)
            self.vf_title = title
            self.vf_number = answer
            self._show(0, title, grid)
            hops = [lambda: marker.animate.set_stroke(opacity=1)]
            for value in values[1:]:
                dest = boxes[value].get_center().copy()
                hops.append(lambda dest=dest: marker.animate.move_to(dest))
            counted = self.marks_for(1)
            if counted and len(counted) == len(hops):
                self.spend_marked(1, hops, counted)
            else:
                self.spend_each(1, hops)
            self._show(2, answer)

        def _group_models(self, size: int, unit: float):
            floor = min(0.36, max(0.16, float(unit) * 0.85))
            if size == 1000:
                return self._thousand(unit, floor=floor)
            if size == 500:
                flats = VGroup(*[self._flat(unit, floor=floor) for _ in range(5)])
                flats.arrange_in_grid(rows=2, cols=3, buff=unit * 0.1)
                return flats
            if size == 200:
                pair = VGroup(
                    self._flat(unit, floor=floor),
                    self._flat(unit, floor=floor),
                ).arrange(RIGHT, buff=max(0.04, unit * 0.12))
                return pair
            flats = VGroup(
                self._flat(unit, floor=floor),
                self._flat(unit, floor=floor),
            ).arrange(RIGHT, buff=max(0.04, unit * 0.1))
            return VGroup(flats, self._fifty(unit)).arrange(DOWN, buff=max(0.04, unit * 0.08))

        def _place_groups(self, labels, latin, cjk, portrait, title):
            """Trays of 200, 250, 500, or 1000. Running totals stay at the label size."""
            size = int(labels.get("a") or 200)
            boxes_n = int(labels.get("n") or 1)
            if portrait or boxes_n == 4:
                cols = 2 if boxes_n >= 4 else boxes_n
            else:
                cols = 3 if boxes_n >= 4 else boxes_n
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            total = self._label(str(size * boxes_n), latin, cjk, 1.35)
            room = max_h - float(title.height) - float(total.height) - 0.7
            unit = 0.52
            columns = []
            tags = []
            row = VGroup()
            for _attempt in range(7):
                columns = []
                tags = []
                for i in range(boxes_n):
                    models = self._group_models(size, unit)
                    pad = RoundedRectangle(
                        width=float(models.width) + 0.16,
                        height=float(models.height) + 0.16,
                        corner_radius=0.08,
                        stroke_color=NAVY,
                        stroke_width=3,
                        fill_color=WHITE,
                        fill_opacity=1,
                    )
                    models.move_to(pad)
                    tag = self._label(str((i + 1) * size), latin, cjk)
                    columns.append(VGroup(VGroup(pad, models), tag).arrange(DOWN, buff=0.08))
                    tags.append(tag)
                used = min(cols, boxes_n)
                row = VGroup(*columns)
                row.arrange_in_grid(rows=(boxes_n + used - 1) // used, cols=used, buff=0.14)
                if float(row.width) <= max_w * 0.96 and float(row.height) <= max(room, 0.5):
                    break
                unit *= 0.82
            stack = self._seat(VGroup(title, row, total).arrange(DOWN, buff=0.16))
            for mob in (title, total, *tags):
                mob.set_opacity(0)
            self.add(stack)
            pads = [column[0] for column in columns]
            self.vf_tags = tags
            self.vf_pads = pads
            self.vf_number = total
            self.vf_title = title
            self._show(0, title, *pads)
            marks = self.marks_for(1)
            reveals = [lambda tag=tag: tag.animate.set_opacity(1) for tag in tags]
            if marks and len(marks) == len(reveals):
                self.spend_marked(1, reveals, marks)
            else:
                self.spend_each(1, reveals)
            self._show(2, total)

        def _tens(self, labels, latin, cjk, title):
            count = int(labels.get("count") or 0)
            if labels.get("exchange"):
                self._exchange(labels, latin, cjk, title)
                return
            if labels.get("rows") and count == 100:
                self._hundred_rows(labels, latin, cjk, title)
                return
            if count >= 1000:
                self._four_digits(labels, latin, cjk, title)
                return
            if count > 100:
                self._places(labels, latin, cjk, title)
                return
            rods_only = bool(labels.get("rods_only")) and count % 10 == 0
            pair_ones = bool(labels.get("pair_ones"))
            pic, rods, loose = self._bundles(
                count, latin, cjk, rod_w=0.46, rod_h=1.02, cols=5,
                pair_ones=pair_ones, show_zero=not rods_only,
            )
            number = self._label(str(count), latin, cjk, 1.4)
            left, right, bot, top, max_w, max_h = self._limits()
            room = max_h - float(title.height if not rods_only else 0) - float(number.height) - 0.7
            # A paired leftover has to stay at the label floor. Shorten the
            # rods instead of shrinking the pair and its ring.
            if pair_ones and len(rods) and len(loose) and room > float(loose.height) + 0.2:
                spare = room - float(loose.height) - 0.16
                if float(rods.height) > spare > 0.2:
                    rods.scale(spare / float(rods.height))
                    pic = VGroup(rods, loose).arrange(DOWN, buff=0.16)
            elif float(pic.height) > room > 0.4:
                pic.scale(room / float(pic.height))
            self._fit_width(pic, max_w * 0.96)
            shown = VGroup(pic, number) if rods_only else VGroup(title, pic, number)
            stack = self._seat(shown.arrange(DOWN, buff=0.2))
            rod_list = list(rods)
            fading = [loose, number, *rod_list] if rods_only else [title, loose, number, *rod_list]
            for mob in fading:
                mob.set_opacity(0)
            self.add(stack)
            marks = self.marks_for(0)
            if rod_list and marks and len(marks) == len(rod_list):
                hops = [lambda rod=rod: rod.animate.set_opacity(1) for rod in rod_list]
                intro = None if rods_only else title.animate.set_opacity(1)
                self.spend_marked(0, hops, marks, intro=intro)
            elif rods_only:
                self._show(0, *rod_list)
            else:
                self._show(0, title, *rod_list)
            if pair_ones and len(loose):
                def reveal_pairs(loose=loose, title=title):
                    # set_opacity would fill the leftover ring. Keep it a stroke.
                    loose.set_opacity(1)
                    for part in loose:
                        ring = part[-1] if len(part) else None
                        if isinstance(ring, SurroundingRectangle):
                            ring.set_fill(opacity=0)
                            ring.set_stroke(opacity=1)
                    return title.animate.set_opacity(1)

                self.spend_each(1, [reveal_pairs])
            elif len(loose):
                self._show(1, loose)
            else:
                self.spend(1)
            self._show(2, number)

        def _flat(self, side: float, *, floor: float = 0.36):
            # The default floor is the hundred-square used by 101–999 pictures.
            # A four-digit tray may pass a lower floor so the label can stay large.
            side = max(float(floor), float(side))
            body = RoundedRectangle(
                width=side,
                height=side,
                corner_radius=min(0.08, side * 0.08),
                stroke_color=NAVY,
                stroke_width=2.5,
                fill_color=GREEN,
                fill_opacity=1,
            )
            lines = VGroup()
            step = side / 10.0
            for i in range(1, 10):
                offset = -side / 2.0 + i * step
                lines.add(Line(
                    [offset, -side / 2.0, 0], [offset, side / 2.0, 0],
                    stroke_color=WHITE, stroke_width=1.2,
                ))
                lines.add(Line(
                    [-side / 2.0, offset, 0], [side / 2.0, offset, 0],
                    stroke_color=WHITE, stroke_width=1.2,
                ))
            lines.move_to(body)
            return VGroup(body, lines)

        def _zero_mat(self, latin, cjk, width: float):
            zero = self._label("0", latin, cjk, 0.9)
            mat = RoundedRectangle(
                width=max(float(zero.width) + 0.36, float(width)),
                height=float(zero.height) + 0.28,
                corner_radius=0.1,
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=WHITE,
                fill_opacity=1,
            )
            zero.move_to(mat)
            group = VGroup(mat, zero)
            group.vf_zero = True
            return group

        def _place_picture(self, count, latin, cjk, *, compact=False):
            """Hundred-squares, ten-rods, and ones. An empty place is a 0 mat."""
            hundreds, rem = divmod(int(count), 100)
            tens, ones = divmod(rem, 10)
            if compact:
                side = 0.58 if hundreds <= 3 else 0.42 if hundreds <= 6 else 0.34
                rod_w, rod_h = 0.16, 0.42
            else:
                side = 0.92 if hundreds <= 3 else 0.62 if hundreds <= 6 else 0.46
                rod_w, rod_h = 0.32, 0.72
            flat_mobs = [self._flat(side) for _ in range(hundreds)]
            flats = VGroup(*flat_mobs)
            if hundreds:
                cols = min(3 if compact else 5, hundreds)
                flats.arrange_in_grid(rows=(hundreds + cols - 1) // cols, cols=cols, buff=0.08)
            rod_mobs = [self._rod(rod_w, rod_h) for _ in range(tens)]
            rods = VGroup(*rod_mobs)
            if tens:
                cols = min(5, tens)
                rods.arrange_in_grid(rows=(tens + cols - 1) // cols, cols=cols, buff=0.08)
            cube_mobs = []
            if ones:
                cube_r = min(0.12, rod_h * 0.2)
                cube_mobs = [counter(GOLD, cube_r) for _ in range(ones)]
                cubes = VGroup(*cube_mobs).arrange(RIGHT, buff=0.06)
            else:
                cubes = VGroup()
            lower_parts = []
            if tens:
                lower_parts.append(rods)
            elif hundreds:
                lower_parts.append(self._zero_mat(latin, cjk, max(rod_w * 2.4, 0.7)))
            if ones:
                lower_parts.append(cubes)
            elif hundreds or tens:
                lower_parts.append(self._zero_mat(latin, cjk, max(rod_w * 2.4, 0.7)))
            lower = VGroup(*lower_parts).arrange(RIGHT, buff=0.16) if lower_parts else VGroup()
            if hundreds and len(lower_parts):
                pic = VGroup(flats, lower).arrange(DOWN, buff=0.14)
            elif hundreds:
                pic = flats
            else:
                pic = lower
            pic.vf_flats = flat_mobs
            pic.vf_rods = rod_mobs
            pic.vf_cubes = cube_mobs
            pic.vf_lower = lower if lower_parts else None
            pic.vf_zero = any(getattr(part, "vf_zero", False) for part in lower_parts)
            return pic

        def _fit_picture(self, pic, title, number, max_w, max_h):
            room = max_h - float(title.height) - float(number.height) - 0.7
            if float(pic.height) > room > 0.4:
                pic.scale(room / float(pic.height))
            self._fit_width(pic, max_w * 0.96)
            return pic

        def _hundred_rows(self, labels, latin, cjk, title):
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            cell = min(0.42, (max_w * 0.9) / 10.4)
            rows = []
            for _r in range(10):
                squares = VGroup(*[
                    Rectangle(
                        width=cell,
                        height=cell,
                        stroke_color=NAVY,
                        stroke_width=1.5,
                        fill_color=GREEN,
                        fill_opacity=1,
                    )
                    for _c in range(10)
                ]).arrange(RIGHT, buff=0.02)
                rows.append(squares)
            grid = VGroup(*rows).arrange(DOWN, buff=0.02)
            number = self._label("100", latin, cjk, 1.4)
            self._fit_picture(grid, title, number, max_w, max_h)
            stack = self._seat(VGroup(title, grid, number).arrange(DOWN, buff=0.18))
            for row in rows:
                row.set_opacity(0)
            number.set_opacity(0)
            title.set_opacity(0)
            self.add(stack)
            self.vf_rows = rows
            self.vf_number = number
            self.vf_title = title
            self._show(0, title, rows[0])
            self._show(1, *rows[1:])
            self._show(2, number)

        def _places(self, labels, latin, cjk, title):
            count = int(labels.get("count") or 0)
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            pic = self._place_picture(count, latin, cjk, compact=False)
            number = self._label(str(count), latin, cjk, 1.4)
            self._fit_picture(pic, title, number, max_w, max_h)
            stack = self._seat(VGroup(title, pic, number).arrange(DOWN, buff=0.18))
            title.set_opacity(0)
            number.set_opacity(0)
            for flat in pic.vf_flats:
                flat.set_opacity(0)
            if pic.vf_lower is not None:
                pic.vf_lower.set_opacity(0)
            self.add(stack)
            self.vf_picture = pic
            self.vf_number = number
            self.vf_title = title
            marks = self.marks_for(0)
            hops = [lambda flat=flat: flat.animate.set_opacity(1) for flat in pic.vf_flats]
            if pic.vf_flats and marks and len(marks) == len(pic.vf_flats):
                self.spend_marked(0, hops, marks, intro=title.animate.set_opacity(1))
            else:
                self._show(0, title, *pic.vf_flats)
            if pic.vf_lower is not None:
                self._show(1, pic.vf_lower)
            else:
                self.spend(1)
            self._show(2, number)

        def _card(self, count, latin, cjk):
            if int(count) >= 1000:
                ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
                pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
                places = self.vf_labels.get("places") or ["1000", "100", "10", "1"]
                pic = self._four_picture(
                    int(count), latin, cjk, places,
                    unit=0.36 if ph > pw else 0.46,
                    portrait=ph > pw,
                )
            elif int(count) > 100:
                pic = self._place_picture(int(count), latin, cjk, compact=True)
            else:
                pic, _rods, _loose = self._bundles(count, latin, cjk, rod_w=0.3, rod_h=0.58, cols=5)
            num = self._label(str(count), latin, cjk, 1.25)
            return VGroup(num, pic).arrange(DOWN, buff=0.12), num

        def _compare(self, labels, latin, cjk, portrait, title):
            a, b = int(labels.get("a") or 0), int(labels.get("b") or 0)
            symbol = bool(labels.get("symbol"))
            left_card, left_num = self._card(a, latin, cjk)
            right_card, right_num = self._card(b, latin, cjk)
            sign = None
            across = DOWN if portrait else RIGHT
            pair_buff = (0.18 if portrait else 0.22) if symbol else (0.36 if portrait else 0.7)

            def _arrange_pair():
                for card in (left_card, right_card):
                    card.arrange(DOWN, buff=0.12)
                pair.arrange(across, buff=pair_buff)

            if symbol:
                mark = "<" if a < b else ">" if a > b else "="
                sign = self._label(mark, latin, cjk, 1.6)
                pair = VGroup(left_card, sign, right_card)
            else:
                pair = VGroup(left_card, right_card)
            _arrange_pair()
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            four_cards = [card for card in (left_card, right_card) if getattr(card[1], "vf_names", None)]
            head_h = _ordinal_label_height() if four_cards else 0.0
            extra = head_h * (len(four_cards) if portrait else (1 if four_cards else 0))
            room = max_h - float(title.height) - extra - 0.45
            # Three-digit place pictures shrink on their own. The numerals
            # stay at the label floor. Smaller compares keep the old scale.
            if a > 100 or b > 100:
                for _ in range(8):
                    if float(pair.height) <= room and float(pair.width) <= max_w * 0.96:
                        break
                    for card in (left_card, right_card):
                        pic = card[1]
                        if float(pic.height) > 0.15:
                            pic.scale(0.82)
                    _arrange_pair()
            elif float(pair.height) > room > 0.4:
                pair.scale(room / float(pair.height))
            for card in four_cards:
                self._mount_place_heads(card[1], latin, cjk)
            _arrange_pair()
            self._fit_width(pair, max_w * 0.96)
            stack = self._seat(VGroup(title, pair).arrange(DOWN, buff=0.24))
            self._restore_cjk_place_heads(*(card[1] for card in four_cards))
            self._remember_place_heads(*(card[1] for card in four_cards))
            ring = None
            if a != b:
                winner = left_num if a > b else right_num
                ring = SurroundingRectangle(winner, color=GOLD, buff=0.12, stroke_width=7)
            place_rings = []
            if a >= 1000 and b >= 1000 and a != b:
                place = self._different_place(a, b)
                for card in (left_card, right_card):
                    column = getattr(card[1], "vf_columns", {}).get(place)
                    if column is None:
                        continue
                    box = self._bound_ring(self._with_head(column), stroke_width=6)
                    place_rings.append(box)
            fading = [title, left_card, right_card]
            if sign is not None:
                fading.append(sign)
            for mob in fading:
                mob.set_opacity(0)
            self.add(stack)
            self.vf_sign = sign
            self.vf_place_rings = place_rings
            self.vf_numbers = (left_num, right_num)
            self.vf_title = title
            self._show(0, title, left_card)
            self._show(1, right_card)
            closing = []
            if ring is not None:
                closing.append(Create(ring))
            closing.extend(Create(box) for box in place_rings)
            if sign is not None:
                closing.append(sign.animate.set_opacity(1))
            if len(closing) > 1:
                self.spend(2, AnimationGroup(*closing))
            elif closing:
                self.spend(2, closing[0])
            else:
                self.spend(2)

        def _order(self, labels, latin, cjk, portrait, title):
            values = [int(v) for v in (labels.get("values") or [])]
            cards = []
            for value in values:
                num = self._label(str(value), latin, cjk, 1.45)
                box = RoundedRectangle(
                    width=float(num.width) + 0.46,
                    height=float(num.height) + 0.38,
                    corner_radius=0.12,
                    stroke_color=NAVY,
                    stroke_width=4,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                num.move_to(box)
                cards.append(VGroup(box, num))
            row = VGroup(*cards)
            if portrait and len(cards) >= 4:
                row.arrange_in_grid(rows=2, cols=2, buff=0.24)
            else:
                row.arrange(RIGHT, buff=0.3)
            stack = self._seat(VGroup(title, row).arrange(DOWN, buff=0.36))
            for mob in (title, *cards):
                mob.set_opacity(0)
            self.add(stack)
            self._show(0, title, cards[0])
            middle = cards[1:-1]
            self._show(1, *middle)
            self._show(2, cards[-1])

        def _hop(self, labels, latin, cjk, title):
            start = int(labels.get("start") or 0)
            end = int(labels.get("end") or start)
            hop_step = int(labels.get("step") or 1)
            # Ones hops inside 0–999 keep the single row. A four-digit value
            # or a hundreds step uses the wrapping track.
            if hop_step != 1 or start > 999 or end > 999:
                self._hop_wide(labels, latin, cjk, title, start, end, hop_step)
                return
            lo, hi = min(start, end), max(start, end)
            values = list(range(lo, hi + 1))
            sample = self._label(str(max(values, key=lambda n: len(str(n)))), latin, cjk)
            _left, _right, _bot, _top, max_w, _max_h = self._limits()
            gap = 0.12
            cell = max(float(sample.width) + 0.36, float(sample.height) + 0.32)
            row_w = cell * len(values) + gap * (len(values) - 1)
            if row_w > max_w * 0.96 and row_w > 0:
                # Drop the padding before the glyphs. A row that already fits
                # keeps the old cell, so shorter numbers do not move.
                tight_gap = 0.06
                tight = max(float(sample.width) * 1.08, float(sample.height) * 1.2)
                tight_w = tight * len(values) + tight_gap * (len(values) - 1)
                if tight_w <= max_w * 0.96:
                    cell, gap = tight, tight_gap
                else:
                    cell *= (max_w * 0.96) / row_w
            boxes = {}
            grid = VGroup()
            for i, value in enumerate(values):
                box = RoundedRectangle(
                    width=cell,
                    height=cell * 0.86,
                    corner_radius=0.1,
                    stroke_color=NAVY,
                    stroke_width=3,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                num = self._label(str(value), latin, cjk)
                if float(num.width) > cell * 0.82:
                    num.scale(cell * 0.82 / float(num.width))
                if float(num.height) > cell * 0.62:
                    num.scale(cell * 0.62 / float(num.height))
                num.set_z_index(12)
                num.move_to(box)
                card = VGroup(box, num)
                card.move_to([(i - (len(values) - 1) / 2.0) * (cell + gap), 0, 0])
                boxes[value] = card
                grid.add(card)
            marker = RoundedRectangle(
                width=cell * 1.14,
                height=cell * 1.02,
                corner_radius=0.14,
                stroke_color=GOLD,
                stroke_width=8,
                fill_opacity=0,
            )
            marker.set_z_index(4)
            marker.set_fill(opacity=0)
            answer = self._label(str(end), latin, cjk, 1.4)
            body = VGroup(title, grid, answer).arrange(DOWN, buff=0.28)
            stack = self._seat(body)
            marker.move_to(boxes[start])
            answer.set_opacity(0)
            marker.set_stroke(opacity=0)
            title.set_opacity(0)
            self.add(stack, marker)
            self._show(0, title, grid)
            step_by = 1 if end >= start else -1
            visits = list(range(start, end + step_by, step_by))
            counted = self.marks_for(1)
            hops = [lambda: marker.animate.set_stroke(opacity=1)]
            for value in visits[1:]:
                dest = boxes[value].get_center().copy()
                hops.append(lambda dest=dest: marker.animate.move_to(dest))
            if counted and len(counted) == len(hops):
                self.spend_marked(1, hops, counted)
            else:
                self.spend_each(1, hops)
            self._show(2, answer)

        def _large_groups(self, labels, latin, cjk, portrait, title):
            """Trays of 20, 25, 50, or 100. The running total stays at the label size."""
            size = int(labels.get("a") or 20)
            boxes_n = int(labels.get("n") or 1)
            dot_cols, dot_rows = {20: (5, 4), 25: (5, 5), 50: (10, 5), 100: (10, 10)}[size]
            # Four trays sit as two and two. Six stay three across in landscape.
            if portrait or boxes_n == 4:
                cols = 2 if boxes_n >= 4 else boxes_n
            else:
                cols = 3 if boxes_n >= 4 else boxes_n
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            total = self._label(str(size * boxes_n), latin, cjk, 1.35)
            room = max_h - float(title.height) - float(total.height) - 0.85
            radius = 0.11
            row = VGroup()
            columns = []
            tags = []
            for _attempt in range(6):
                columns = []
                tags = []
                for i in range(boxes_n):
                    dots = VGroup(*[counter(GREEN, radius) for _ in range(size)])
                    dots.arrange_in_grid(rows=dot_rows, cols=dot_cols, buff=max(0.012, radius * 0.35))
                    pad = RoundedRectangle(
                        width=float(dots.width) + radius * 1.6,
                        height=float(dots.height) + radius * 1.6,
                        corner_radius=0.08,
                        stroke_color=NAVY,
                        stroke_width=3,
                        fill_color=WHITE,
                        fill_opacity=1,
                    )
                    dots.move_to(pad)
                    tag = self._label(str((i + 1) * size), latin, cjk)
                    columns.append(VGroup(VGroup(pad, dots), tag).arrange(DOWN, buff=0.08))
                    tags.append(tag)
                used = min(cols, boxes_n)
                row = VGroup(*columns)
                row.arrange_in_grid(rows=(boxes_n + used - 1) // used, cols=used, buff=0.18)
                if float(row.width) <= max_w * 0.96 and float(row.height) <= max(room, 0.6):
                    break
                radius *= 0.8
            stack = self._seat(VGroup(title, row, total).arrange(DOWN, buff=0.2))
            for mob in (title, total, *tags):
                mob.set_opacity(0)
            self.add(stack)
            pads = [column[0] for column in columns]
            self.vf_tags = tags
            self.vf_pads = pads
            self.vf_number = total
            self.vf_title = title
            self._show(0, title, *pads)
            marks = self.marks_for(1)
            reveals = [lambda tag=tag: tag.animate.set_opacity(1) for tag in tags]
            if marks and len(marks) == len(reveals):
                self.spend_marked(1, reveals, marks)
            else:
                self.spend_each(1, reveals)
            self._show(2, total)

        def _groups(self, labels, latin, cjk, portrait, title):
            raw_size = int(labels.get("a") or 2)
            if raw_size in {200, 250, 500, 1000}:
                self._place_groups(labels, latin, cjk, portrait, title)
                return
            size = max(2, raw_size)
            boxes_n = max(1, int(labels.get("n") or 1))
            extra = max(0, int(labels.get("extra") or 0))
            if size > 5:
                self._large_groups(labels, latin, cjk, portrait, title)
                return
            cols = group_columns(boxes_n, size, portrait)
            columns = []
            tags = []
            for i in range(boxes_n):
                dots = VGroup(*[counter(GREEN, 0.13) for _ in range(size)])
                dots.arrange(RIGHT, buff=0.07)
                pad = RoundedRectangle(
                    width=float(dots.width) + 0.32,
                    height=float(dots.height) + 0.3,
                    corner_radius=0.1,
                    stroke_color=NAVY,
                    stroke_width=3,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                dots.move_to(pad)
                tag = self._label(str((i + 1) * size), latin, cjk)
                columns.append(VGroup(VGroup(pad, dots), tag).arrange(DOWN, buff=0.1))
                tags.append(tag)
            used = min(cols, boxes_n)
            row = VGroup(*columns)
            row.arrange_in_grid(rows=(boxes_n + used - 1) // used, cols=used, buff=0.22)
            loose = None
            if extra:
                loose_dots = VGroup(*[counter(GOLD, 0.18) for _ in range(extra)])
                loose_dots.arrange(RIGHT, buff=0.16)
                ring = SurroundingRectangle(loose_dots, color=GOLD, buff=0.1, stroke_width=5)
                ring.set_fill(opacity=0)
                loose = VGroup(loose_dots, ring)
                loose.next_to(row, RIGHT if not portrait else DOWN, buff=0.28)
            total = self._label(str(size * boxes_n + extra), latin, cjk, 1.35)
            parts = [title, VGroup(row, loose) if loose is not None else row, total]
            stack = self._seat(VGroup(*parts).arrange(DOWN, buff=0.24))
            for mob in (title, total, *tags):
                mob.set_opacity(0)
            if loose is not None:
                loose[0].set_opacity(0)
                loose[1].set_fill(opacity=0)
                loose[1].set_stroke(opacity=0)
            self.add(stack)
            pads = [column[0] for column in columns]
            self._show(0, title, *pads)
            marks = self.marks_for(1)
            reveals = [lambda tag=tag: tag.animate.set_opacity(1) for tag in tags]
            if marks and len(marks) == len(reveals):
                self.spend_marked(1, reveals, marks)
            else:
                self.spend_each(1, reveals)
            if loose is None:
                self._show(2, total)
            else:
                dot, ring = loose[0], loose[1]

                def reveal_loose(dot=dot, ring=ring, total=total):
                    # The ring and the loose counter pop on this line. A
                    # grouped .animate would share one target and stay hidden.
                    dot.set_opacity(1)
                    ring.set_fill(opacity=0)
                    ring.set_stroke(opacity=1)
                    return total.animate.set_opacity(1)

                self.spend_each(2, [reveal_loose])

    class EstimateGroup(_Board):
        """One paced step. The ten-frame never sits on top of the pile.

        A reference of 50 or 100 draws counted trays. Counts 11–29 stay on
        the ten-frame path below.
        """

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            part = str(labels.get("part") or "pile")
            if labels.get("reference") and part not in {"pile", "ten", "guess", "count", "close"}:
                self._reference_estimate()
                return
            count = int(labels.get("count") or 23)
            tens, ones = divmod(count, 10)
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            left, right, bot, top = _safe_limits()
            cx = (left + right) / 2.0
            # Diameter matches the shared label floor, so a counter stays readable.
            radius = _ordinal_label_height() * 0.5
            cell = radius * 2.0 + 0.14

            def number(text):
                glyph = styled(str(text), latin, cjk, 64)
                target = _ordinal_label_height()
                if float(glyph.height) > 0:
                    glyph.scale(target / float(glyph.height))
                return glyph

            def make_frame():
                group = VGroup()
                for _ in range(10):
                    box = RoundedRectangle(
                        width=cell, height=cell, corner_radius=0.08,
                        stroke_color=NAVY, stroke_width=3, fill_color=WHITE, fill_opacity=1,
                    )
                    box.set_z_index(1)
                    group.add(box)
                group.arrange_in_grid(rows=2, cols=5, buff=0.07)
                return group

            title = number(labels.get("title") or "")
            max_w = (right - left) * 0.92
            if float(title.width) > max_w:
                title.scale(max_w / float(title.width))
            title.move_to([cx, top - float(title.height) / 2.0 - 0.06, 0])
            guide_num = number("10")
            guess_num = number(str(tens * 10))
            final_num = number(str(count))
            self.vf_title = title
            self.vf_answer = final_num
            self.vf_guess = guess_num

            frame1 = make_frame()
            frame2 = make_frame()
            if portrait:
                frames = VGroup(frame1, frame2).arrange(DOWN, buff=0.32)
            else:
                frames = VGroup(frame1, frame2).arrange(RIGHT, buff=0.4)
            body_top = float(title.get_bottom()[1]) - 0.2
            body_h = body_top - bot
            if portrait:
                frames.move_to([cx, body_top - float(frames.height) / 2.0, 0])
            else:
                frames.move_to([
                    left + float(frames.width) / 2.0 + 0.08,
                    bot + body_h * 0.58,
                    0,
                ])
            if float(frames.get_top()[1]) > body_top:
                frames.shift(DOWN * (float(frames.get_top()[1]) - body_top))
            if portrait:
                # The second frame is under the first, so "10" sits beside
                # its frame, clear of the gold outline, instead of on the next frame.
                guide_num.next_to(frame1, RIGHT, buff=0.34)
                over = float(guide_num.get_right()[0]) - (right - 0.04)
                if over > 0:
                    frames.shift(LEFT * over)
                    guide_num.shift(LEFT * over)
                guess_num.next_to(frame2, DOWN, buff=0.14)
            else:
                guide_num.next_to(frame1, DOWN, buff=0.12)
                guess_num.next_to(frame2, DOWN, buff=0.12)
            if float(guess_num.get_bottom()[1]) < bot + 0.02:
                guess_num.next_to(guide_num, RIGHT, buff=0.28)
            if float(guess_num.get_right()[0]) > right:
                guess_num.next_to(guide_num, DOWN, buff=0.08)

            ones_row = VGroup(*[counter(GREEN, radius) for _ in range(ones)])
            for dot in ones_row:
                dot.set_z_index(4)
            ones_row.arrange(RIGHT, buff=0.16)
            final_num.next_to(ones_row, DOWN, buff=0.12)
            block = VGroup(ones_row, final_num)
            block.move_to([cx, bot + float(block.height) / 2.0 + 0.04, 0])
            one_at = [dot.get_center().copy() for dot in ones_row]

            def zone_beside_frames():
                gap = 0.42
                if portrait:
                    zone_top = min(float(guide_num.get_bottom()[1]), float(guess_num.get_bottom()[1])) - gap
                    zone_bot = float(block.get_top()[1]) + gap
                    return left + 0.05, right - 0.05, zone_bot, zone_top
                zone_left = float(frames.get_right()[0]) + gap
                zone_top = body_top - 0.05
                zone_bot = float(block.get_top()[1]) + gap
                return zone_left, right - 0.05, zone_bot, zone_top

            zx0, zx1, zy0, zy1 = zone_beside_frames()
            pile_w = max(radius * 4, zx1 - zx0)
            pile_h = max(radius * 4, zy1 - zy0)
            # Spots are centred, then shifted into the zone that is not the frames.
            cloud = messy_spots(count, pile_w * 0.92, pile_h * 0.9, radius * 2.35)
            anchor_x = (zx0 + zx1) / 2.0
            anchor_y = (zy0 + zy1) / 2.0
            pile_at = [(anchor_x + x, anchor_y + y) for x, y in cloud]
            if pile_at:
                low = min(y for _x, y in pile_at)
                high = max(y for _x, y in pile_at)
                west = min(x for x, _y in pile_at)
                east = max(x for x, _y in pile_at)
                shift_x = 0.0
                shift_y = 0.0
                if west < zx0 + radius:
                    shift_x = zx0 + radius - west
                if east + shift_x > zx1 - radius:
                    shift_x -= (east + shift_x) - (zx1 - radius)
                if low < zy0 + radius:
                    shift_y = zy0 + radius - low
                if high + shift_y > zy1 - radius:
                    shift_y -= (high + shift_y) - (zy1 - radius)
                pile_at = [(x + shift_x, y + shift_y) for x, y in pile_at]

            dots = VGroup(*[counter(GREEN, radius) for _ in range(count)])
            for dot in dots:
                dot.set_z_index(4)
            self.vf_dots = dots
            self.vf_frame = frame1
            self.vf_frame2 = frame2
            cell1 = [box.get_center().copy() for box in frame1]
            cell2 = [box.get_center().copy() for box in frame2]

            # The opening pile uses the middle of the safe area, with no frame.
            open_w = (right - left) * (0.78 if portrait else 0.62)
            open_h = max(radius * 4, (body_top - bot) * (0.62 if portrait else 0.7))
            open_cloud = messy_spots(count, open_w, open_h, radius * 2.4)
            open_at = [(cx + x, (bot + body_top) / 2.0 + y) for x, y in open_cloud]

            def put(dot, spot):
                dot.move_to([spot[0], spot[1], 0])

            halo = SurroundingRectangle(frame1, color=GOLD, buff=0.1, stroke_width=6)
            halo.set_fill(opacity=0)
            halo.set_stroke(opacity=0)
            halo.set_z_index(3)

            show_frames = part != "pile"
            grouped = part in {"guess", "count", "close"}
            second = part == "close"
            for i, dot in enumerate(dots):
                if part == "pile":
                    put(dot, open_at[i])
                elif i < 10 and grouped:
                    put(dot, (cell1[i][0], cell1[i][1]))
                elif i < 20 and second:
                    put(dot, (cell2[i - 10][0], cell2[i - 10][1]))
                elif i >= 20 and second:
                    put(dot, (one_at[i - 20][0], one_at[i - 20][1]))
                else:
                    put(dot, pile_at[i])

            hidden = []
            if not show_frames:
                hidden.extend([frame1, frame2, guide_num, guess_num, final_num, halo])
            else:
                if not second:
                    hidden.append(frame2)
                if part == "ten":
                    hidden.extend([guess_num, final_num, halo])
                elif part == "guess":
                    hidden.extend([guess_num, final_num, halo])
                elif part == "count":
                    hidden.extend([final_num, halo])
            for mob in hidden:
                mob.set_opacity(0)
            self.add(title, dots, frame1, frame2, guide_num, guess_num, final_num, halo)
            # Ones-row placeholders are the same counters, already in `dots`.
            # Drop the extra row so it cannot sit under the picture.
            title.set_opacity(0 if part == "pile" else 1)
            if part != "pile":
                dots.set_opacity(1)
                if show_frames:
                    frame1.set_opacity(1)
                    if part != "ten":
                        guide_num.set_opacity(1)
                if part in {"count", "close"}:
                    guess_num.set_opacity(1)
                if part == "close":
                    frame2.set_opacity(1)
                    final_num.set_opacity(1)

            if part == "pile":
                total = float((self.vf_durations or [1.0])[0] or 0)
                fps = max(float(config.frame_rate or 15), 1.0)
                frame_t = 1.0 / fps
                fade = min(0.5, max(frame_t, total * 0.28))
                if total <= frame_t:
                    title.set_opacity(1)
                    dots.set_opacity(1)
                    return
                self.play(
                    title.animate.set_opacity(1),
                    dots.animate.set_opacity(1),
                    run_time=min(fade, total),
                )
                rest = total - min(fade, total)
                if rest > frame_t / 2:
                    self.wait(rest)
                return

            if part == "ten":
                guide_num.set_opacity(0)
                moves = [dots[i].animate.move_to(cell1[i]) for i in range(min(10, count))]
                self.spend(0, AnimationGroup(*moves), guide_num.animate.set_opacity(1))
                return

            if part == "guess":
                self.spend(0, guess_num.animate.set_opacity(1))
                return

            if part == "close":
                self.spend(0)
                return

            def hop_ten():
                return halo.animate.set_stroke(opacity=1)

            def hop_twenty():
                moves = [dots[10 + k].animate.move_to(cell2[k]) for k in range(min(10, count - 10))]
                return AnimationGroup(frame2.animate.set_opacity(1), *moves)

            def hop_one(j):
                def play(j=j):
                    shown = [dots[20 + j].animate.move_to(one_at[j])]
                    if j == ones - 1:
                        shown.append(final_num.animate.set_opacity(1))
                    return AnimationGroup(*shown)
                return play

            hops = [hop_ten, hop_twenty] + [hop_one(j) for j in range(ones)]
            self.spend_marked(0, hops, self.marks_for(0))

        def _reference_estimate(self):
            """Counted trays of 50 or 100. The true total stays hidden until the check."""
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            part = str(labels.get("part") or "ref")
            reference = int(labels.get("reference") or 50)
            count = int(labels.get("count") or reference * 2)
            times = max(2, int(labels.get("times") or 2))
            totals = [int(n) for n in (labels.get("totals") or [])]
            full = len([n for n in totals if n % reference == 0 and n != count]) if count % reference else len(totals)
            if count % reference:
                full = max(0, len(totals) - 1)
            else:
                full = len(totals)
            spread = bool(labels.get("spread")) or part == "spread"
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            left, right, bot, top = _safe_limits()
            frame_w = float(config.frame_width)
            inset = frame_w * 0.08
            left = max(left, -frame_w / 2 + inset)
            right = min(right, frame_w / 2 - inset)
            max_w = right - left
            max_h = top - bot

            def glyph(text, scale=1.0):
                mob = styled(str(text) if str(text).strip() else " ", latin, cjk, 64)
                target = _ordinal_label_height() * scale
                if float(mob.height) > 0:
                    mob.scale(target / float(mob.height))
                return mob

            def make_tray(filled, radius, color):
                cols = 10
                n = max(1, int(filled))
                rows = (n + cols - 1) // cols
                dots = VGroup(*[counter(color, radius) for _ in range(n)])
                dots.arrange_in_grid(rows=rows, cols=min(cols, n), buff=max(0.012, radius * 0.45))
                pad = RoundedRectangle(
                    width=float(dots.width) + radius * 2.4,
                    height=float(dots.height) + radius * 2.4,
                    corner_radius=max(0.04, radius * 0.8),
                    stroke_color=NAVY if color == GREEN else GOLD,
                    stroke_width=3,
                    fill_color=WHITE,
                    fill_opacity=1,
                )
                dots.move_to(pad)
                for dot in dots:
                    dot.set_z_index(4)
                pad.set_z_index(1)
                tray = VGroup(pad, dots)
                tray.vf_filled = n
                return tray

            title = glyph(labels.get("title") or "", 1.05)
            if float(title.width) > max_w * 0.96:
                title.scale((max_w * 0.96) / float(title.width))
            body_h = max_h - float(title.height) - 0.46
            ref_num = glyph(str(reference))
            about = glyph(labels.get("estimate") or str(labels.get("guess") or ""))
            times_label = glyph(f"{times} × {reference}")
            tags = [glyph(str(n)) for n in totals]

            def column_count(n_trays, radius):
                if n_trays <= 1:
                    return 1
                if portrait and reference >= 100 and n_trays >= 3:
                    return 1
                if portrait and n_trays >= 4:
                    return 2
                return min(3 if not portrait else n_trays, n_trays)

            def build(radius):
                ref_tray = make_tray(reference, radius, GREEN)
                ref_block = VGroup(ref_tray, ref_num).arrange(DOWN, buff=0.16)
                ghosts = VGroup(*[make_tray(reference, radius * 0.92, GOLD) for _ in range(times)])
                used = column_count(times, radius)
                ghosts.arrange_in_grid(rows=(times + used - 1) // used, cols=used, buff=0.18)
                ghost_block = VGroup(ghosts, times_label).arrange(DOWN, buff=0.16)
                counted = []
                for index, _total in enumerate(totals):
                    filled = reference if index < full else max(1, count - full * reference)
                    counted.append(make_tray(filled, radius, GREEN))
                count_cols = column_count(max(1, len(counted)), radius)
                pairs = [VGroup(tray, tag).arrange(DOWN, buff=0.2) for tray, tag in zip(counted, tags)]
                count_row = VGroup(*pairs)
                if counted:
                    count_row.arrange_in_grid(
                        rows=(len(counted) + count_cols - 1) // count_cols,
                        cols=count_cols,
                        buff=0.22,
                    )
                    # One row shares a label line, so a shorter remainder tray
                    # does not pull its number up into the tray above it.
                    if count_cols == len(counted) and len(tags) > 1:
                        line = min(float(tag.get_center()[1]) for tag in tags)
                        for tag in tags:
                            tag.set_y(line)
                return ref_tray, ref_block, ghosts, ghost_block, counted, count_row

            def too_big(mob):
                return float(mob.width) > max_w * 0.98 or float(mob.height) > body_h

            radius = 0.07 if reference >= 100 else 0.09
            picture = None
            pieces = None
            for _attempt in range(12):
                pieces = build(radius)
                ref_tray, ref_block, ghosts, ghost_block, counted, count_row = pieces
                if part == "ref":
                    picture = ref_block
                elif part == "compare":
                    across = DOWN if portrait else RIGHT
                    picture = VGroup(ref_block, ghost_block).arrange(across, buff=0.28)
                    picture = VGroup(picture, about).arrange(DOWN, buff=0.2)
                else:
                    # The estimate sits under the reference, in both aspects,
                    # so it cannot cover the reference number.
                    header = VGroup(ref_block, about).arrange(DOWN, buff=0.16)
                    if counted:
                        picture = VGroup(header, count_row).arrange(DOWN, buff=0.18)
                    else:
                        picture = header
                if not too_big(picture):
                    break
                radius *= 0.78
            ref_tray, ref_block, ghosts, ghost_block, counted, count_row = pieces
            # Labels stay at the shared floor. Only the trays shrank in the loop above.
            stack = VGroup(title, picture).arrange(DOWN, buff=0.32)
            if float(stack.width) > max_w * 0.98 and float(stack.width) > 0:
                # A wide title may shrink. Number labels are shorter than the title.
                stack.scale((max_w * 0.98) / float(stack.width))
            stack.move_to([(left + right) / 2.0, (bot + top) / 2.0, 0])
            if float(stack.get_bottom()[1]) < bot:
                stack.shift(UP * (bot - float(stack.get_bottom()[1])))
            if float(stack.get_top()[1]) > top:
                over = float(stack.get_top()[1]) - top
                if float(stack.height) > max_h > 0:
                    stack.scale(max_h / float(stack.height))
                    stack.move_to([(left + right) / 2.0, (bot + top) / 2.0, 0])
                else:
                    stack.shift(DOWN * over)

            ring_target = tags[-1] if tags and part in {"check", "spread"} else (about if part == "compare" else ref_tray)
            ring = SurroundingRectangle(ring_target, color=GOLD, buff=0.06, stroke_width=5)
            ring.set_fill(opacity=0)
            ring.set_stroke(opacity=0)
            ring.set_z_index(5)

            homes = []
            spread_to = []
            if spread and len(counted) > 1:
                # The count is drawn at the readable spacing. The last line
                # eases the same groups further apart. The numbers travel with them.
                centres = [tray.get_center() for tray in counted]
                pivot = sum((centre for centre in centres), centres[0] * 0) / len(centres)
                for tray, tag in zip(counted, tags):
                    homes.append((tray.get_center().copy(), tag.get_center().copy()))

                def fits(factor):
                    boxes = []
                    for tray, tag, (home_tray, home_tag) in zip(counted, tags, homes):
                        delta = (home_tray - pivot) * factor
                        for mob, home in ((tray, home_tray), (tag, home_tag)):
                            centre = home + delta
                            half_w = float(mob.width) / 2 + 0.02
                            half_h = float(mob.height) / 2 + 0.02
                            cx, cy = float(centre[0]), float(centre[1])
                            if cx - half_w < left + 0.02 or cx + half_w > right - 0.02:
                                return False
                            if cy - half_h < bot + 0.02 or cy + half_h > top - 0.02:
                                return False
                        tag_c = home_tag + delta
                        half_w = float(tag.width) / 2 + 0.05
                        half_h = float(tag.height) / 2 + 0.04
                        boxes.append((
                            float(tag_c[0]) - half_w, float(tag_c[0]) + half_w,
                            float(tag_c[1]) - half_h, float(tag_c[1]) + half_h,
                        ))
                    for i, box in enumerate(boxes):
                        for other in boxes[i + 1:]:
                            if box[0] < other[1] and other[0] < box[1] and box[2] < other[3] and other[2] < box[3]:
                                return False
                    return True

                factor = 0.0
                for guess in (0.22, 0.14, 0.08):
                    if fits(guess):
                        factor = guess
                        break
                if factor:
                    for home_tray, home_tag in homes:
                        delta = (home_tray - pivot) * factor
                        spread_to.append((home_tray + delta, home_tag + delta))

            self.vf_title = title
            self.vf_ref_tray = ref_tray
            self.vf_ref_number = ref_num
            self.vf_guess = about
            self.vf_times = times_label
            self.vf_trays = list(ghosts) if part == "compare" else list(counted)
            self.vf_tags = tags
            self.vf_answer = ref_num if part == "ref" else (about if part == "compare" else (tags[-1] if tags else about))
            self.vf_ring = ring
            self.add(stack, ring)

            def hide(*mobs):
                for mob in mobs:
                    if mob is None:
                        continue
                    mob.set_opacity(0)

            if part == "ref":
                hide(title, ref_block, ref_num)
                self.spend(0, title.animate.set_opacity(1), ref_tray.animate.set_opacity(1))
                self.spend(1, ref_num.animate.set_opacity(1))
                self.spend(2, ring.animate.set_stroke(opacity=1))
                return

            if part == "compare":
                hide(title, ref_block, ghost_block, about)
                self.spend(0, title.animate.set_opacity(1), ref_block.animate.set_opacity(1))
                self.spend(1, ghost_block.animate.set_opacity(1))
                self.spend(2, about.animate.set_opacity(1), ring.animate.set_stroke(opacity=1))
                return

            hide(title, ref_block, about, count_row)

            def spread_anims():
                anims = []
                for tray, tag, (dest_tray, dest_tag) in zip(counted, tags, spread_to):
                    anims.append(tray.animate.move_to(dest_tray))
                    anims.append(tag.animate.move_to(dest_tag))
                anims.append(ring.animate.set_stroke(opacity=1).move_to(spread_to[-1][1]))
                return anims

            if part == "spread":
                title.set_opacity(1)
                ref_block.set_opacity(1)
                about.set_opacity(1)
                count_row.set_opacity(1)
                self.spend(0)
                self.spend(1)
                if spread_to:
                    self.spend(2, *spread_anims())
                else:
                    self.spend(2, ring.animate.set_stroke(opacity=1))
                return

            self.spend(0, title.animate.set_opacity(1), ref_block.animate.set_opacity(1), about.animate.set_opacity(1))

            def reveal(index):
                def play(index=index):
                    return AnimationGroup(
                        counted[index].animate.set_opacity(1),
                        tags[index].animate.set_opacity(1),
                    )
                return play

            if counted:
                self.spend_marked(1, [reveal(i) for i in range(len(counted))], self.marks_for(1))
            else:
                self.spend(1)
            if spread_to:
                self.spend(2, *spread_anims())
            else:
                self.spend(2, ring.animate.set_stroke(opacity=1))

    class RowMatch(_Board):
        """Two rows, matched one to one, then the unmatched counters."""

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            part = str(labels.get("part") or "rows")
            a = int(labels.get("a") or 0)
            b = int(labels.get("b") or 0)
            left, right, bot_lim, top_lim = _safe_limits()
            radius = _ordinal_label_height() * 0.5
            gap = radius * 1.45

            def glyph(text, scale=1.0):
                mob = styled(str(text), latin, cjk, 64)
                target = _ordinal_label_height() * scale
                if float(mob.height) > 0:
                    mob.scale(target / float(mob.height))
                return mob

            def make_row(n, color):
                dots = VGroup(*[counter(color, radius) for _ in range(n)])
                if n > 1:
                    dots.arrange(RIGHT, buff=gap)
                return dots

            top = make_row(a, GREEN)
            bottom = make_row(b, GOLD)
            if a and b:
                bottom.next_to(top, DOWN, buff=radius * 2.4)
                bottom.align_to(top, LEFT)
            lines = VGroup()
            for i in range(min(a, b)):
                line = Line(
                    top[i].get_center(), bottom[i].get_center(),
                    color=GOLD, stroke_width=6,
                )
                lines.add(line)
            longer = top if a >= b else bottom
            rings = VGroup()
            for i in range(min(a, b), max(a, b)):
                ring = Circle(radius=radius * 1.18, color=GOLD, stroke_width=6)
                ring.set_fill(opacity=0)
                ring.move_to(longer[i].get_center())
                rings.add(ring)
            rows = VGroup(top, bottom)
            answer = glyph(str(abs(a - b)), 1.45)
            anchor = rows if len(rows) else answer
            answer.next_to(anchor, DOWN, buff=0.32)
            title = glyph(str(labels.get("title") or " "), 1.05)
            picture = VGroup(rows, lines, rings, answer)
            title.next_to(picture, UP, buff=0.28)
            group = VGroup(title, picture)
            max_w = (right - left) * 0.96
            max_h = (top_lim - bot_lim) * 0.96
            if float(group.width) > max_w > 0:
                group.scale(max_w / float(group.width))
            if float(group.height) > max_h > 0:
                group.scale(max_h / float(group.height))
            group.move_to([(left + right) / 2.0, (bot_lim + top_lim) / 2.0, 0])
            self.vf_title = title
            self.vf_top = top
            self.vf_bottom = bottom
            self.vf_lines = lines
            self.vf_rings = rings
            self.vf_answer = answer
            show_rings = part in {"gap", "hold"} and len(rings)
            show_number = part in {"hold", "equal"} or (part == "gap" and abs(a - b) == 0)
            title.set_opacity(0)
            for dot in list(top) + list(bottom):
                dot.set_opacity(0)
            for line in lines:
                line.set_stroke(opacity=0)
            for ring in rings:
                ring.set_stroke(opacity=0)
            answer.set_opacity(0)
            self.add(group)
            if part == "rows":
                title.set_opacity(1)
                for dot in list(top) + list(bottom):
                    dot.set_opacity(1)
                self.spend(0)
                return
            for dot in list(top) + list(bottom):
                dot.set_opacity(1)
            title.set_opacity(1)
            if part == "match":
                self.spend(0, *[line.animate.set_stroke(opacity=1) for line in lines])
                return
            for line in lines:
                line.set_stroke(opacity=1)
            if part == "gap" and len(rings):
                def reveal(i):
                    def play(i=i):
                        shown = [rings[i].animate.set_stroke(opacity=1)]
                        if i == len(rings) - 1:
                            shown.append(answer.animate.set_opacity(1))
                        return AnimationGroup(*shown)
                    return play
                self.spend_marked(0, [reveal(i) for i in range(len(rings))], self.marks_for(0))
                return
            if show_rings:
                for ring in rings:
                    ring.set_stroke(opacity=1)
            if part in {"hold", "equal"} or show_number:
                answer.set_opacity(1)
            self.spend(0)


    class PlaceSum(_Board):
        """Ones under ones, then tens. Two or three numbers, no borrowing."""

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            values = [int(v) for v in labels.get("values") or []]
            op = str(labels.get("op") or "add")
            left, right, bot_lim, top_lim = _safe_limits()
            step = _ordinal_label_height()

            def glyph(text, scale=1.0, color=NAVY):
                mob = styled(str(text), latin, cjk, 64)
                target = step * scale
                if float(mob.height) > 0:
                    mob.scale(target / float(mob.height))
                mob.set_color(color)
                return mob

            if op == "sub":
                ones_total = values[0] % 10 - values[1] % 10
                carry = 0
                tens_total = values[0] // 10 - values[1] // 10
            else:
                ones_total = sum(v % 10 for v in values)
                carry = ones_total // 10
                ones_total = ones_total % 10
                tens_total = sum(v // 10 for v in values) + carry
            col = step * 1.85
            row = step * 1.95
            ones_x = col * 0.5
            tens_x = -col * 0.5
            sign_x = tens_x - col * 0.95
            y = step * 0.2
            carry_mob = glyph(str(carry), 1.0, GOLD) if carry else None
            if carry_mob is not None:
                carry_mob.move_to([tens_x, y, 0])
                y -= row
            addend_digits = []
            ones_digits = []
            tens_digits = []
            signs = []
            tagged = {}
            for i, value in enumerate(values):
                tens_d, ones_d = divmod(value, 10)
                ones_g = glyph(str(ones_d))
                ones_g.move_to([ones_x, y, 0])
                ones_digits.append(ones_g)
                addend_digits.append(ones_g)
                tagged[(i, "ones")] = ones_g
                if tens_d or i == 0:
                    tens_g = glyph(str(tens_d))
                    tens_g.move_to([tens_x, y, 0])
                    tens_digits.append(tens_g)
                    addend_digits.append(tens_g)
                    tagged[(i, "tens")] = tens_g
                if i:
                    if op == "sub":
                        sign = Line(
                            [-step * 0.32, 0, 0], [step * 0.32, 0, 0],
                            color=NAVY, stroke_width=6,
                        )
                    else:
                        sign = glyph("+")
                    sign.move_to([sign_x, y, 0])
                    signs.append(sign)
                y -= row
            rule = Line(
                [sign_x - step * 0.4, y + row * 0.45, 0],
                [ones_x + step * 0.7, y + row * 0.45, 0],
                color=NAVY, stroke_width=4,
            )
            answer_tens = glyph(str(tens_total))
            answer_ones = glyph(str(ones_total))
            answer_tens.move_to([tens_x, y, 0])
            answer_ones.move_to([ones_x, y, 0])
            ones_box = SurroundingRectangle(VGroup(*ones_digits), color=GOLD, buff=step * 0.06, stroke_width=6)
            ones_box.set_fill(opacity=0)
            tens_targets = tens_digits or ones_digits
            tens_box = SurroundingRectangle(VGroup(*tens_targets), color=GOLD, buff=step * 0.06, stroke_width=6)
            tens_box.set_fill(opacity=0)
            bits = [rule, *addend_digits, *signs, answer_tens, answer_ones, ones_box, tens_box]
            if carry_mob is not None:
                bits.append(carry_mob)
            grid = VGroup(*bits)
            title = glyph(str(labels.get("title") or " "), 1.05)
            title.next_to(grid, UP, buff=0.32)
            group = VGroup(title, grid)
            max_w = (right - left) * 0.96
            max_h = (top_lim - bot_lim) * 0.96
            if float(group.width) > max_w > 0:
                group.scale(max_w / float(group.width))
            if float(group.height) > max_h > 0:
                group.scale(max_h / float(group.height))
            group.move_to([(left + right) / 2.0, (bot_lim + top_lim) / 2.0, 0])
            self.vf_title = title
            self.vf_grid = grid
            self.vf_answer_tens = answer_tens
            self.vf_answer_ones = answer_ones
            self.vf_carry = carry_mob
            self.vf_digits = tagged
            for mob in addend_digits + signs + [title, answer_tens, answer_ones, rule]:
                mob.set_opacity(0)
            if carry_mob is not None:
                carry_mob.set_opacity(0)
            ones_box.set_stroke(opacity=0)
            tens_box.set_stroke(opacity=0)
            self.add(group)
            title.set_opacity(1)
            rule.set_opacity(1)
            for mob in addend_digits + signs:
                mob.set_opacity(1)
            self.spend(0)
            ones_anims = [
                ones_box.animate.set_stroke(opacity=1),
                answer_ones.animate.set_opacity(1),
            ]
            if carry_mob is not None:
                ones_anims.append(carry_mob.animate.set_opacity(1))
            self.spend(1, *ones_anims)
            self.spend(
                2,
                ones_box.animate.set_stroke(opacity=0),
                tens_box.animate.set_stroke(opacity=1),
                answer_tens.animate.set_opacity(1),
            )


    class ColumnCalc(_Board):
        """Columns with a moving carry, a visible exchange, or a helpful pair."""

        _STRIKE = "#C2452D"
        _HEADER = "#5C6B7A"

        def construct(self):
            labels = self.vf_labels
            op = str(labels.get("op") or "add")
            values = [int(value) for value in (labels.get("values") or [])]
            if op == "pair":
                self._construct_pair(labels, values)
                return
            if op == "chain":
                self._construct_chain(labels, values)
                return
            if str(labels.get("pace") or "") == "hops":
                self._construct_hops(labels, values)
                return
            self._construct_columns(labels, op, values)

        def _glyph(self, text, step, scale=1.0, color=NAVY):
            latin, cjk = self.vf_fonts
            mob = styled(str(text), latin, cjk, 64)
            target = step * scale
            if float(mob.height) > 0 and target > 0:
                mob.scale(target / float(mob.height))
            mob.set_color(color)
            return mob

        def _operator(self, text, step, scale=1.0, color=NAVY):
            """Same font size as a digit. Do not fit '=' to the digit height.

            '=' is only two thin strokes, so scaling it to a digit's height
            stretches it into a wide black bar.
            """
            latin, cjk = self.vf_fonts
            probe = styled("0", latin, cjk, 64)
            mob = styled(str(text), latin, cjk, 64)
            target = step * scale
            if float(probe.height) > 0 and target > 0:
                mob.scale(target / float(probe.height))
            mob.set_color(color)
            return mob

        def _fit(self, group):
            left, right, bot_lim, top_lim = _safe_limits()
            max_w = (right - left) * 0.96
            max_h = (top_lim - bot_lim) * 0.96
            if float(group.width) > max_w > 0:
                group.scale(max_w / float(group.width))
            if float(group.height) > max_h > 0:
                group.scale(max_h / float(group.height))
            group.move_to([(left + right) / 2.0, (bot_lim + top_lim) / 2.0, 0])
            return left, right, bot_lim, top_lim

        def _construct_pair(self, labels, values):
            step = _ordinal_label_height()
            plan = column_calc_plan("pair", values)
            join = [int(index) for index in plan["join"]]
            rest_index = int(plan["rest_index"])
            numbers = [self._glyph(str(value), step, 1.12) for value in values]
            parts = []
            pluses = []
            for index, number in enumerate(numbers):
                if index:
                    plus = self._glyph("+", step, 1.0)
                    pluses.append(plus)
                    parts.append(plus)
                parts.append(number)
            top = VGroup(*parts)
            top.arrange(RIGHT, buff=step * 0.38)
            rings = []
            for index in join:
                ring = SurroundingRectangle(numbers[index], color=GOLD, buff=step * 0.1, stroke_width=6)
                ring.set_fill(opacity=0)
                rings.append(ring)
            rest_ring = SurroundingRectangle(numbers[rest_index], color=GREEN, buff=step * 0.1, stroke_width=6)
            rest_ring.set_fill(opacity=0)
            # A first guess. The real gap is set after _fit, because scaling
            # the group shrinks this distance and leaves the stroke at 8px.
            lowest_box = min(float(ring.get_bottom()[1]) for ring in rings + [rest_ring])
            line_y = lowest_box - step * 0.55
            line = Line(
                [float(numbers[join[0]].get_center()[0]), line_y, 0],
                [float(numbers[join[1]].get_center()[0]), line_y, 0],
                color=GOLD,
                stroke_width=8,
            )

            def equation(tokens, accent_at):
                mobs = []
                for index, token in enumerate(tokens):
                    color = GREEN if index in accent_at else NAVY
                    if token == "=":
                        mobs.append(self._operator(token, step, 1.0, color))
                    else:
                        mobs.append(self._glyph(token, step, 1.0, color))
                row = VGroup(*mobs)
                row.arrange(RIGHT, buff=step * 0.28)
                return row, mobs

            eq1, eq1_mobs = equation(
                [str(plan["pair"][0]), "+", str(plan["pair"][1]), "=", str(plan["pair_sum"])],
                {4},
            )
            eq2, eq2_mobs = equation(
                [str(plan["pair_sum"]), "+", str(plan["rest"]), "=", str(plan["total"])],
                {0, 4},
            )
            eq1.next_to(line, DOWN, buff=step * 0.46)
            eq2.next_to(eq1, DOWN, buff=step * 0.4)
            body = VGroup(top, line, eq1, eq2, *rings, rest_ring)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(body, UP, buff=0.28)
            group = VGroup(title, body)
            self._fit(group)
            # Stroke stays in pixels when the group scales, so measure the gap
            # afterwards. 14px of cream sits between the boxes and the bar.
            unit = float(config.pixel_height or 1080) / 8.0
            lowest_box = min(float(ring.get_bottom()[1]) for ring in rings + [rest_ring])
            box_bottom = lowest_box - 3.0 / unit
            line_top = float(line.get_center()[1]) + 4.0 / unit
            short = (14.0 / unit) - (box_bottom - line_top)
            if short > 0:
                drop = DOWN * short
                line.shift(drop)
                eq1.shift(drop)
                eq2.shift(drop)
            line.set_stroke(opacity=0)
            eq1.set_opacity(0)
            eq2.set_opacity(0)
            for ring in rings:
                ring.set_stroke(opacity=0)
            rest_ring.set_stroke(opacity=0)
            self.add(group)
            self.vf_title = title
            self.vf_op = "pair"
            self.vf_numbers = numbers
            self.vf_pluses = pluses
            self.vf_pair_rings = rings
            self.vf_rest_ring = rest_ring
            self.vf_join_line = line
            self.vf_pair_eq = eq1_mobs
            self.vf_total_eq = eq2_mobs
            self.vf_pair_sum = eq1_mobs[-1]
            self.vf_total_text = eq2_mobs[-1]
            self.vf_join = join
            self.vf_total = int(plan["total"])
            self.vf_grid = body
            self.spend(0)
            self.spend(
                1,
                line.animate.set_stroke(opacity=1),
                eq1.animate.set_opacity(1),
                *[ring.animate.set_stroke(opacity=1) for ring in rings],
            )
            self.spend(
                2,
                eq2.animate.set_opacity(1),
                rest_ring.animate.set_stroke(opacity=1),
            )

        def _construct_columns(self, labels, op, values):
            step = _ordinal_label_height()
            plan = column_calc_plan(op, values)
            width = int(plan["width"])
            places = list(plan["places"])
            widest = step * 0.7
            for text in ("12", "11", "10", "8", *(labels.get("headers") or [])):
                widest = max(widest, float(self._glyph(text, step, 1.0).width))
            col = widest + step * 0.8
            pitch = step * 1.64

            def x_of(place):
                return ((width - 1) / 2.0 - place) * col

            header_names = list(labels.get("headers") or [])
            by_place = {}
            for index, place in enumerate(range(width - 1, -1, -1)):
                by_place[place] = header_names[index] if index < len(header_names) else " "

            header_y = 0.0
            rewrite_y = -pitch
            addend_ys = [-(2 + index) * pitch for index in range(len(values))]
            answer_y = addend_ys[-1] - pitch
            headers = {}
            for place in range(width):
                mob = self._glyph(by_place[place], step, 1.0, self._HEADER)
                mob.move_to([x_of(place), header_y, 0])
                headers[place] = mob

            def shown(row_index, place, value):
                if op == "sub" and row_index == 0:
                    return (int(value) // 10 ** place) % 10
                if place == 0 or int(value) >= 10 ** place:
                    return (int(value) // 10 ** place) % 10
                return None

            operand = {}
            for row, value in enumerate(values):
                for place in range(width):
                    digit = shown(row, place, value)
                    if digit is None:
                        continue
                    mob = self._glyph(str(digit), step, 1.0)
                    mob.move_to([x_of(place), addend_ys[row], 0])
                    operand[(row, place)] = mob

            answers = {}
            for info in places:
                mob = self._glyph(str(info["write"]), step, 1.0)
                mob.move_to([x_of(info["place"]), answer_y, 0])
                answers[info["place"]] = mob

            rewrite_lists = {place: [] for place in range(width)}
            for info in places:
                for change in info["exchange"]:
                    mob = self._glyph(str(change["new"]), step, 1.0, GREEN)
                    mob.move_to([x_of(change["place"]), rewrite_y, 0])
                    rewrite_lists[change["place"]].append(mob)
            rewrites = [mob for group in rewrite_lists.values() for mob in group]

            strikes = {}
            for place, group in rewrite_lists.items():
                digit = operand.get((0, place))
                if not group or digit is None:
                    continue
                start = digit.get_corner(DOWN + LEFT)
                end = digit.get_corner(UP + RIGHT)
                strike = Line(
                    start + RIGHT * step * 0.04 + UP * step * 0.06,
                    end + LEFT * step * 0.04 + DOWN * step * 0.06,
                    color=self._STRIKE,
                    stroke_width=7,
                )
                strike.set_z_index(6)
                strikes[place] = strike

            carries = {}
            for info in places:
                if not info["carry"]:
                    continue
                dest = info["place"] + 1
                mob = self._glyph(str(info["carry"]), step, 0.78, GOLD)
                mob.move_to([x_of(dest), rewrite_y, 0])
                mob.set_z_index(5)
                carries[dest] = mob

            anchors = {}
            for place in range(width):
                dot = Circle(radius=0.012, stroke_width=0, fill_opacity=0, color=NAVY)
                dot.set_opacity(0)
                dot.move_to([x_of(place), rewrite_y, 0])
                anchors[place] = dot

            plus = self._glyph("+", step, 1.0)
            sign_x = x_of(width - 1) - widest / 2.0 - float(plus.width) / 2.0 - step * 0.5
            signs = []
            for row in range(1, len(values)):
                if op == "sub":
                    sign = Line(
                        [-step * 0.34, 0, 0],
                        [step * 0.34, 0, 0],
                        color=NAVY,
                        stroke_width=7,
                    )
                else:
                    sign = self._glyph("+", step, 1.0)
                sign.move_to([sign_x, addend_ys[row], 0])
                signs.append(sign)

            rule_y = (addend_ys[-1] + answer_y) / 2.0
            rule = Line(
                [sign_x - step * 0.46, rule_y, 0],
                [x_of(0) + widest / 2.0 + step * 0.22, rule_y, 0],
                color=NAVY,
                stroke_width=5,
            )
            boxes = {}
            for place in range(width):
                members = [operand[(row, place)] for row in range(len(values)) if (row, place) in operand]
                members.append(answers[place])
                box = SurroundingRectangle(VGroup(*members), color=GOLD, buff=step * 0.07, stroke_width=6)
                box.set_fill(opacity=0)
                boxes[place] = box

            still = None
            if op == "sub":
                import re

                raw = str(labels.get("still") or "")
                match = re.search(r"(\d+)$", raw)
                if match and match.start():
                    parts = [
                        self._glyph(raw[:match.start()].strip(), step, 0.84, GREEN),
                        self._glyph(match.group(1), step, 0.84, GREEN),
                    ]
                    still = VGroup(*parts).arrange(RIGHT, buff=step * 0.9)
                    still.vf_parts = parts
                else:
                    still = self._glyph(raw, step, 0.84, GREEN)
                    still.vf_parts = [still]
                still.vf_source = raw
                right_edge = x_of(0) + widest / 2.0
                for mob in [operand.get((0, 0)), answers.get(0), *rewrite_lists.get(0, [])]:
                    if mob is not None:
                        right_edge = max(right_edge, float(mob.get_right()[0]))
                still.move_to([
                    right_edge + step * 0.46 + float(still.width) / 2.0,
                    addend_ys[0],
                    0,
                ])

            bits = (
                list(headers.values())
                + list(operand.values())
                + list(answers.values())
                + rewrites
                + list(strikes.values())
                + list(carries.values())
                + list(anchors.values())
                + signs
                + [rule]
                + list(boxes.values())
            )
            if still is not None:
                bits.append(still)
            grid = VGroup(*bits)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(grid, UP, buff=0.26)
            group = VGroup(title, grid)
            self._fit(group)

            homes = {}
            for dest, carry in carries.items():
                home = carry.get_center().copy()
                homes[dest] = home
                start = (anchors[dest - 1].get_center() + home) / 2.0
                carry.move_to(start)

            for mob in list(answers.values()) + rewrites + list(carries.values()):
                mob.set_opacity(0)
            if still is not None:
                still.set_opacity(0)
            for strike in strikes.values():
                strike.set_stroke(opacity=0)
            for box in boxes.values():
                box.set_stroke(opacity=0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = grid
            self.vf_headers = headers
            self.vf_digits = operand
            self.vf_answers = answers
            self.vf_rewrites = rewrite_lists
            self.vf_strikes = strikes
            self.vf_carries = carries
            self.vf_boxes = boxes
            self.vf_still = still
            self.vf_signs = signs
            self.vf_rule = rule
            self.vf_op = op
            self.vf_total = int(plan["total"])
            self.vf_width = width
            self.vf_anchors = anchors
            self.spend(0)

            prev = None
            cursor = {place: 0 for place in range(width)}
            still_shown = False
            for info in places:
                place = info["place"]
                box = boxes[place]
                moves = []

                def highlight(box=box, prev=prev):
                    anims = [box.animate.set_stroke(opacity=1)]
                    if prev is not None:
                        anims.append(prev.animate.set_stroke(opacity=0))
                    return AnimationGroup(*anims)

                moves.append(highlight)
                for change in info["exchange"]:
                    dest = change["place"]
                    mob = rewrite_lists[dest][cursor[dest]]
                    earlier = rewrite_lists[dest][cursor[dest] - 1] if cursor[dest] else None
                    cursor[dest] += 1
                    strike = strikes.get(dest)

                    def apply(mob=mob, earlier=earlier, strike=strike):
                        anims = [mob.animate.set_opacity(1)]
                        if earlier is not None:
                            anims.append(earlier.animate.set_opacity(0))
                        if strike is not None:
                            anims.append(strike.animate.set_stroke(opacity=1))
                        return AnimationGroup(*anims)

                    moves.append(apply)
                if still is not None and info["exchange"] and not still_shown:
                    still_shown = True

                    def show_still(still=still):
                        return still.animate.set_opacity(1)

                    moves.append(show_still)
                answer = answers[place]

                def write(answer=answer):
                    return answer.animate.set_opacity(1)

                moves.append(write)
                if info["carry"]:
                    carry = carries[place + 1]
                    home = homes[place + 1]

                    def fly(carry=carry, home=home):
                        return carry.animate.move_to(home).set_opacity(1)

                    moves.append(fly)
                self.spend_each(1 + place, moves)
                prev = box
            if labels.get("hold") == "rest":
                # The sum stays on screen for one more spoken line.
                self.spend(1 + width)

        def _construct_hops(self, labels, values):
            """Cross-zero exchange, one hop at a time, then the digits.

            A skipped zero becomes 10 before it becomes 9. The starting
            total stays on screen. Borrowing from the next column still
            happens on the step that writes that digit.
            """
            step = _ordinal_label_height()
            script = column_hop_script(values)
            plan = column_calc_plan("sub", values)
            width = int(plan["width"])
            widest = step * 0.7
            for text in ("12", "11", "10", "8", *(labels.get("headers") or [])):
                widest = max(widest, float(self._glyph(text, step, 1.0).width))
            col = widest + step * 0.8
            pitch = step * 1.64

            def x_of(place):
                return ((width - 1) / 2.0 - place) * col

            header_names = list(labels.get("headers") or [])
            by_place = {}
            for index, place in enumerate(range(width - 1, -1, -1)):
                by_place[place] = header_names[index] if index < len(header_names) else " "

            header_y = 0.0
            rewrite_y = -pitch
            addend_ys = [-(2 + index) * pitch for index in range(len(values))]
            answer_y = addend_ys[-1] - pitch
            headers = {}
            for place in range(width):
                mob = self._glyph(by_place[place], step, 1.0, self._HEADER)
                mob.move_to([x_of(place), header_y, 0])
                headers[place] = mob

            operand = {}
            for row, value in enumerate(values):
                for place in range(width):
                    digit = (int(value) // 10 ** place) % 10
                    if row > 0 and place > 0 and int(value) < 10 ** place:
                        continue
                    mob = self._glyph(str(digit), step, 1.0)
                    mob.move_to([x_of(place), addend_ys[row], 0])
                    operand[(row, place)] = mob

            answers = {}
            for info in script:
                if info.get("kind") != "write":
                    continue
                mob = self._glyph(str(info["write"]), step, 1.0)
                mob.move_to([x_of(info["place"]), answer_y, 0])
                answers[info["place"]] = mob

            rewrite_lists = {place: [] for place in range(width)}
            for info in script:
                for change in info.get("exchange") or []:
                    mob = self._glyph(str(change["new"]), step, 1.0, GREEN)
                    mob.move_to([x_of(change["place"]), rewrite_y, 0])
                    rewrite_lists[change["place"]].append(mob)
            rewrites = [mob for group in rewrite_lists.values() for mob in group]

            strikes = {}
            for place, group in rewrite_lists.items():
                digit = operand.get((0, place))
                if not group or digit is None:
                    continue
                start = digit.get_corner(DOWN + LEFT)
                end = digit.get_corner(UP + RIGHT)
                strike = Line(
                    start + RIGHT * step * 0.04 + UP * step * 0.06,
                    end + LEFT * step * 0.04 + DOWN * step * 0.06,
                    color=self._STRIKE,
                    stroke_width=7,
                )
                strike.set_z_index(6)
                strikes[place] = strike

            plus = self._glyph("+", step, 1.0)
            sign_x = x_of(width - 1) - widest / 2.0 - float(plus.width) / 2.0 - step * 0.5
            sign = Line(
                [-step * 0.34, 0, 0],
                [step * 0.34, 0, 0],
                color=NAVY,
                stroke_width=7,
            )
            sign.move_to([sign_x, addend_ys[1], 0])
            rule_y = (addend_ys[-1] + answer_y) / 2.0
            rule = Line(
                [sign_x - step * 0.46, rule_y, 0],
                [x_of(0) + widest / 2.0 + step * 0.22, rule_y, 0],
                color=NAVY,
                stroke_width=5,
            )
            boxes = {}
            for place in range(width):
                members = [operand[(row, place)] for row in range(len(values)) if (row, place) in operand]
                if place in answers:
                    members.append(answers[place])
                box = SurroundingRectangle(VGroup(*members), color=GOLD, buff=step * 0.07, stroke_width=6)
                box.set_fill(opacity=0)
                boxes[place] = box

            import re

            raw = str(labels.get("still") or "")
            match = re.search(r"(\d+)$", raw)
            if match and match.start():
                parts = [
                    self._glyph(raw[:match.start()].strip(), step, 0.84, GREEN),
                    self._glyph(match.group(1), step, 0.84, GREEN),
                ]
                still = VGroup(*parts).arrange(RIGHT, buff=step * 0.9)
                still.vf_parts = parts
            else:
                still = self._glyph(raw, step, 0.84, GREEN)
                still.vf_parts = [still]
            still.vf_source = raw
            right_edge = x_of(0) + widest / 2.0
            for mob in [operand.get((0, 0)), answers.get(0), *rewrite_lists.get(0, [])]:
                if mob is not None:
                    right_edge = max(right_edge, float(mob.get_right()[0]))
            still.move_to([
                right_edge + step * 0.46 + float(still.width) / 2.0,
                addend_ys[0],
                0,
            ])

            bits = (
                list(headers.values())
                + list(operand.values())
                + list(answers.values())
                + rewrites
                + list(strikes.values())
                + [sign, rule, still]
                + list(boxes.values())
            )
            grid = VGroup(*bits)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(grid, UP, buff=0.26)
            group = VGroup(title, grid)
            self._fit(group)

            for mob in list(answers.values()) + rewrites:
                mob.set_opacity(0)
            still.set_opacity(0)
            for strike in strikes.values():
                strike.set_stroke(opacity=0)
            for box in boxes.values():
                box.set_stroke(opacity=0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = grid
            self.vf_headers = headers
            self.vf_digits = operand
            self.vf_answers = answers
            self.vf_rewrites = rewrite_lists
            self.vf_strikes = strikes
            self.vf_carries = {}
            self.vf_boxes = boxes
            self.vf_still = still
            self.vf_signs = [sign]
            self.vf_rule = rule
            self.vf_op = "sub"
            self.vf_pace = "hops"
            self.vf_script = script
            self.vf_total = int(plan["total"])
            self.vf_width = width
            self.spend(0)

            prev = None
            cursor = {place: 0 for place in range(width)}
            still_shown = False
            for index, info in enumerate(script[1:], start=1):
                moves = []
                focus = info.get("place")
                if focus is None and info.get("exchange"):
                    focus = info["exchange"][-1]["place"]
                box = boxes.get(focus) if focus is not None else None
                if box is not None:
                    def highlight(box=box, prev=prev):
                        anims = [box.animate.set_stroke(opacity=1)]
                        if prev is not None and prev is not box:
                            anims.append(prev.animate.set_stroke(opacity=0))
                        return AnimationGroup(*anims)

                    moves.append(highlight)
                    prev = box
                for change in info.get("exchange") or []:
                    dest = change["place"]
                    mob = rewrite_lists[dest][cursor[dest]]
                    earlier = rewrite_lists[dest][cursor[dest] - 1] if cursor[dest] else None
                    cursor[dest] += 1
                    strike = strikes.get(dest)

                    def apply(mob=mob, earlier=earlier, strike=strike):
                        anims = [mob.animate.set_opacity(1)]
                        if earlier is not None:
                            anims.append(earlier.animate.set_opacity(0))
                        if strike is not None:
                            anims.append(strike.animate.set_stroke(opacity=1))
                        return AnimationGroup(*anims)

                    moves.append(apply)
                if info.get("exchange") and not still_shown:
                    still_shown = True

                    def show_still(still=still):
                        return still.animate.set_opacity(1)

                    moves.append(show_still)
                if info.get("kind") == "write":
                    answer = answers[info["place"]]

                    def write(answer=answer):
                        return answer.animate.set_opacity(1)

                    moves.append(write)
                self.spend_each(index, moves)

        def _construct_chain(self, labels, values):
            """Two steps from the left. The right-hand pair is not grouped."""
            step = _ordinal_label_height()
            signs = str(labels.get("signs") or "+-")
            first = labels.get("first")
            final = labels.get("final")
            if first is None or final is None or len(values) != 3 or len(signs) != 2:
                title = self._glyph(str(labels.get("title") or " "), step, 1.0)
                self.add(title)
                self.vf_title = title
                self.vf_op = "chain"
                self.vf_grid = title
                self.spend(0)
                self.spend(1)
                self.spend(2)
                return
            latin, _cjk = self.vf_fonts

            def signed(mark):
                return "−" if mark == "-" else "+"

            def line(tokens):
                row = equation([str(token) for token in tokens], latin, 64)
                digit = next(
                    (mob for mob in row if str(getattr(mob, "text", ""))[:1].isdigit()),
                    row[0],
                )
                if float(digit.height) > 0:
                    row.scale(step / float(digit.height))
                return row

            def paint(row, indexes):
                for index, mob in enumerate(row):
                    if index in indexes:
                        mob.set_color(GREEN)

            a, b, c = values
            expr = line([a, signed(signs[0]), b, signed(signs[1]), c])
            # The gold box is only the left operation. 265 + 147 stays outside it.
            left_box = SurroundingRectangle(
                VGroup(expr[0], expr[1], expr[2]),
                color=GOLD,
                buff=step * 0.08,
                stroke_width=6,
            )
            left_box.set_fill(opacity=0)
            first_eq = line([a, signed(signs[0]), b, "=", first])
            paint(first_eq, {4})
            final_eq = line([first, signed(signs[1]), c, "=", final])
            paint(final_eq, {0, 4})

            def block(tag, eq):
                label = self._glyph(str(tag or " "), step, 0.84, self._HEADER)
                unit = str(labels.get("unit") or "").strip()
                pieces = [eq]
                unit_mob = None
                if unit:
                    unit_mob = self._glyph(unit, step, 0.84, GREEN)
                    pieces.append(unit_mob)
                # Latin words such as "books" need a real word space. 本 / 張
                # already clear the digits at the smaller gap.
                gap = step * (0.62 if labels.get("unit_gap") == "word" else 0.28)
                math = VGroup(*pieces).arrange(RIGHT, buff=gap)
                # The tag sits above the line so a long Chinese label does not
                # squeeze the minus into the digits.
                row = VGroup(label, math).arrange(DOWN, buff=step * 0.16)
                row.vf_tag = label
                row.vf_unit = unit_mob
                row.vf_unit_anchor = eq[-1]
                return row

            first_row = block(labels.get("tag1"), first_eq)
            final_row = block(labels.get("tag2"), final_eq)
            # The box stays glued to the left operation. It is not its own row.
            cluster = VGroup(expr, left_box)
            body = VGroup(cluster, first_row, final_row)
            body.arrange(DOWN, buff=step * 0.36)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(body, UP, buff=0.22)
            group = VGroup(title, body)
            self._fit(group)
            first_row.set_opacity(0)
            final_row.set_opacity(0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = body
            self.vf_op = "chain"
            self.vf_expr = expr
            self.vf_left_box = left_box
            self.vf_third = expr[4]
            self.vf_second_sign = expr[3]
            self.vf_first_eq = first_eq
            self.vf_final_eq = final_eq
            self.vf_first_result = first_eq[-1]
            self.vf_final_result = final_eq[-1]
            self.vf_first_row = first_row
            self.vf_final_row = final_row
            self.vf_tag1 = first_row.vf_tag
            self.vf_tag2 = final_row.vf_tag
            self.vf_total = int(final)
            self.vf_signs = signs
            self.spend(0)
            self.spend(1, first_row.animate.set_opacity(1))
            self.spend(2, final_row.animate.set_opacity(1))


    def _shape_title(text, latin, cjk):
        title = styled(str(text or " "), latin, cjk, 54)
        floor = _ordinal_label_height()
        if float(title.height) > 0 and float(title.height) < floor:
            title.scale(floor / float(title.height))
        return title

    def _shape_name(text, latin, cjk):
        label = styled(str(text or " "), latin, cjk, 48)
        floor = _ordinal_label_height()
        if float(label.height) > 0 and float(label.height) < floor:
            label.scale(floor / float(label.height))
        return label

    def _thicken_strokes(body, factor):
        """Manim scale grows points and leaves stroke widths in pixels."""
        if factor <= 1.01:
            return
        for sub in body.get_family():
            if sub.submobjects:
                continue
            try:
                width = float(sub.get_stroke_width())
            except Exception:
                continue
            if width > 0:
                sub.set_stroke(width=width * factor)

    def _grow_money_cue(cue, cap, room_h):
        """Grow a money hook until it fills the band under the title.

        The cue is an icon at native size. The longer side reaches about 70%
        of its span, and neither side passes 90% of the room.
        """
        width = float(cue.width)
        height = float(cue.height)
        if width <= 0 or height <= 0 or cap <= 0 or room_h <= 0:
            return
        larger = max(width / cap, height / room_h)
        if larger <= 0:
            return
        factor = min(0.72 / larger, 0.90 * cap / width, 0.90 * room_h / height)
        if factor <= 1.01:
            return
        cue.scale(factor)
        _thicken_strokes(cue, factor)

    def _grow_everyday(body, cap, room_h):
        """Grow a teaching diagram until it fills the room between title and caption.

        The larger side reaches about 58% of the usable span. If the other side
        is still under half, keep growing until one side reaches 85% or the
        smaller side reaches half, and never past 92% of the room.
        """
        width = float(body.width)
        height = float(body.height)
        if width <= 0 or height <= 0 or cap <= 0 or room_h <= 0:
            return
        frac_w = width / cap
        frac_h = height / room_h
        larger = max(frac_w, frac_h)
        smaller = min(frac_w, frac_h)
        if larger <= 0 or smaller <= 0:
            return
        # A half-span stop leaves a four-across coin row small. Those pictures
        # grow until they meet the room, which is how a two-coin pair already looks.
        if getattr(body, "vf_fill", "") == "coins":
            factor = min(0.90 * cap / width, 0.90 * room_h / height)
            factor = max(1.0, min(factor, 0.92 * cap / width, 0.92 * room_h / height))
        else:
            reach = 0.58 / larger
            lift = 0.50 / smaller
            ceiling = 0.85 / larger
            limit = min(0.92 * cap / width, 0.92 * room_h / height)
            factor = max(1.0, min(max(reach, min(lift, ceiling)), limit))
        if factor <= 1.01:
            return
        body.scale(factor)
        _thicken_strokes(body, factor)
        body.vf_grow = factor

    def _place_shape(board, title, body, grow=False):
        left, right, bot, top = _safe_limits()
        cap = (right - left) * 0.92
        if float(title.width) > cap > 0:
            title.scale(cap / float(title.width))
        title.move_to([(left + right) / 2.0, top - float(title.height) / 2.0 - 0.04, 0])
        room_top = float(title.get_bottom()[1]) - 0.28
        room_h = room_top - bot
        # A locked picture already shares one scale with the other beats.
        # Growing or shrinking it here would make a turn, or a larger square,
        # change the side lengths.
        locked = bool(getattr(body, "vf_scale_lock", False))
        if grow and not locked:
            _grow_everyday(body, cap, room_h)
        if not locked:
            if float(body.width) > cap > 0:
                body.scale(cap / float(body.width))
            if float(body.height) > room_h > 0:
                body.scale(room_h / float(body.height))
        body.move_to([(left + right) / 2.0, (bot + room_top) / 2.0, 0])
        # Opt-in. An event blank note sits beside the ring. The calendars
        # keep the width that is left after that label. Other pictures omit this.
        note = getattr(body, "vf_margin_note", None)
        blank = getattr(body, "vf_margin_blank", None)
        if note is not None and blank is not None:
            from manim import LEFT, RIGHT

            on_left = bool(getattr(body, "vf_margin_on_left", True))
            side = LEFT if on_left else RIGHT
            unit = float(config.pixel_height) / float(config.frame_height)
            # A seven-column month already fills a tall frame. The label matches
            # the 48px floor and sits beside the ring in both frames.
            # Portrait only: navy on black cannot be read, and the words need
            # a clear gap from the ring. Landscape keeps the existing place.
            portrait_frame = float(config.frame_height) > float(config.frame_width)
            note_buff = 0.32 if portrait_frame else 0.16
            if portrait_frame:
                note.set_color(CREAM)
            floor_px = 48.0
            need_h = floor_px / unit
            line_h = min(
                [float(piece.height) for piece in note.get_family()
                 if isinstance(getattr(piece, "text", None), str) and piece.text.strip()]
                or [float(note.height)]
            )
            if line_h > 0 and abs(need_h - line_h) / line_h > 0.02:
                note.scale(need_h / line_h)
            reserve = float(note.width) + 0.22
            span = max(1.0, (right - left) - reserve)
            if float(body.width) > 0 and float(body.height) > 0:
                factor = min(span / float(body.width), room_h / float(body.height))
                if factor > 1.01:
                    body.scale(factor)
                    _thicken_strokes(body, factor)
                elif factor < 0.995:
                    body.scale(factor)
            if on_left:
                body.shift(RIGHT * ((right - 0.04) - float(body.get_right()[0])))
            else:
                body.shift(LEFT * (float(body.get_left()[0]) - (left + 0.04)))
            body.shift(UP * (((bot + room_top) / 2.0) - float(body.get_center()[1])))
            if float(body.get_bottom()[1]) < bot:
                body.shift(UP * (bot - float(body.get_bottom()[1])))
            if float(body.get_top()[1]) > room_top:
                body.shift(DOWN * (float(body.get_top()[1]) - room_top))
            note.next_to(blank, side, buff=note_buff)
            edge = left + 0.04 if on_left else right - 0.04
            if on_left and float(note.get_left()[0]) < edge and float(note.width) > 0:
                room = max(0.3, float(blank.get_left()[0]) - edge - note_buff)
                if float(note.width) > room:
                    note.scale(room / float(note.width))
                    note.next_to(blank, LEFT, buff=note_buff)
            elif (not on_left) and float(note.get_right()[0]) > edge and float(note.width) > 0:
                room = max(0.3, edge - float(blank.get_right()[0]) - note_buff)
                if float(note.width) > room:
                    note.scale(room / float(note.width))
                    note.next_to(blank, RIGHT, buff=note_buff)
            body.add(note)
        board.add(title, body)
        board.vf_title = title
        return title, body

    def _orbit_point(point, pivot, theta: float):
        import math

        import numpy as np

        rel = np.array(point, dtype=float) - np.array(pivot, dtype=float)
        c, s = math.cos(theta), math.sin(theta)
        turned = np.array([rel[0] * c - rel[1] * s, rel[0] * s + rel[1] * c, 0.0])
        return np.array(pivot, dtype=float) + turned

    def _upright_orbit(mob, pivot_mob, theta):
        """Move a letter around the turn and leave it upright."""
        from manim import Animation

        import numpy as np

        class _Upright(Animation):
            def begin(self):
                self.start = np.array(self.mobject.get_center(), dtype=float)
                self.pivot = np.array(pivot_mob.get_center(), dtype=float)
                super().begin()

            def interpolate_mobject(self, alpha):
                self.mobject.become(self.starting_mobject)
                self.mobject.move_to(_orbit_point(self.start, self.pivot, theta * alpha))

        return _Upright(mob)

    def _spin_anims(picture):
        theta = float(getattr(picture, "vf_spin", 0) or 0)
        anims = []
        if abs(theta) < 1e-6:
            return anims
        for group, pivot in list(getattr(picture, "vf_pivots", []) or []):
            anims.append(group.animate.rotate(theta, about_point=pivot.get_center()))
        for mob, pivot in list(getattr(picture, "vf_orbits", []) or []):
            anims.append(mob.animate.move_to(_orbit_point(mob.get_center(), pivot.get_center(), theta)))
        for mob, pivot in list(getattr(picture, "vf_upright", []) or []):
            anims.append(_upright_orbit(mob, pivot, theta))
        for mob, target in list(getattr(picture, "vf_moves", []) or []):
            anims.append(mob.animate.move_to(target.get_center()))
        return anims

    def _shift_anims(picture, step: int):
        """Slides that are not a turn. Empty unless a lesson opts in."""
        anims = []
        for item in list(getattr(picture, "vf_shift", []) or []):
            when, mob, target = item
            if int(when) != int(step):
                continue
            # Fade and move together. A second animation on this dot is dropped.
            anims.append(mob.animate.set_opacity(1).move_to(target.get_center()))
        return anims

    def _stroke_anims(picture, step: int):
        """Show a stroke without turning its fill on. Empty unless opted in."""
        anims = []
        for item in list(getattr(picture, "vf_stroke_in", []) or []):
            when, mob = item
            if int(when) != int(step):
                continue
            anims.append(mob.animate.set_stroke(opacity=1))
        return anims

    def _play_geometry(board, title, picture, grow=True):
        """Three spoken lines. Hidden parts, a slide, a turn, then the last mark.

        ``grow`` stays on for every earlier picture. A locked quadrilateral
        passes False so a turn does not change its size.
        """
        _place_shape(board, title, picture, grow=grow)
        if picture.vf_slide is not None and picture.vf_slide_frac and picture.vf_line is not None:
            mob = picture.vf_slide
            mob.vf_home = mob.get_center()
            span = float(picture.vf_line.get_length())
            mob.shift(RIGHT * span * float(picture.vf_slide_frac))
        for mob in list(picture.vf_mid) + list(picture.vf_later):
            mob.set_opacity(0)
        opening = _spin_anims(picture) if int(getattr(picture, "vf_spin_step", 2)) == 0 else []
        opening = list(opening)
        opening.extend(_shift_anims(picture, 0))
        opening.extend(_stroke_anims(picture, 0))
        if opening:
            board.spend(0, *opening)
        else:
            board.spend(0)
        step1 = [mob.animate.set_opacity(1) for mob in picture.vf_mid]
        if picture.vf_slide is not None and getattr(picture.vf_slide, "vf_home", None) is not None:
            step1.append(picture.vf_slide.animate.move_to(picture.vf_slide.vf_home))
        if int(getattr(picture, "vf_color_step", 1)) == 1:
            for mob, color in picture.vf_colors:
                step1.append(mob.animate.set_color(color))
        if int(getattr(picture, "vf_spin_step", 2)) == 1:
            step1.extend(_spin_anims(picture))
        step1.extend(_shift_anims(picture, 1))
        step1.extend(_stroke_anims(picture, 1))
        if step1:
            board.spend(1, *step1)
        else:
            board.spend(1)
        if picture.vf_walk is not None:
            walker, marks = picture.vf_walk
            hub = picture.vf_hub

            def _to(point, show: bool):
                def build(point=point, show=show):
                    anim = walker.animate.set_opacity(1 if show else 0)
                    return anim.move_to(point)

                return build

            moves = [_to(mark.get_center(), True) for mark in marks]
            centre = hub.get_center() if hub is not None else walker.get_center()
            moves.append(_to(centre, False))
            board.spend_each(2, moves)
            return
        step2 = [mob.animate.set_opacity(1) for mob in picture.vf_later]
        step2 += [mob.animate.set_opacity(0) for mob in picture.vf_fade]
        if int(getattr(picture, "vf_color_step", 1)) == 2:
            for mob, color in picture.vf_colors:
                step2.append(mob.animate.set_color(color))
        if int(getattr(picture, "vf_spin_step", 2)) == 2:
            step2.extend(_spin_anims(picture))
        if picture.vf_mark is not None:
            step2.append(picture.vf_mark.animate.set_stroke(color=GREEN, width=10))
        step2.extend(_shift_anims(picture, 2))
        step2.extend(_stroke_anims(picture, 2))
        if step2:
            board.spend(2, *step2)
        else:
            board.spend(2)

    def _keep_geometry(board, picture):
        """Leave the finished picture where tests can measure it."""
        for name in (
            "vf_lines", "vf_labels", "vf_reference", "vf_perp", "vf_slopes",
            "vf_points", "vf_hub", "vf_tool", "vf_page", "vf_page_top",
            "vf_north", "vf_north_label", "vf_o", "vf_p", "vf_pairs",
            "vf_facing", "vf_ring", "vf_finger", "vf_return", "vf_outbound",
            "vf_a", "vf_b", "vf_checks", "vf_letters", "vf_paths", "vf_bars",
            "vf_straight", "vf_corners", "vf_ticks", "vf_highlight", "vf_misfit",
            "vf_polylines", "vf_lengths", "vf_angles", "vf_which",
            "vf_dots", "vf_tool", "vf_ab", "vf_bc", "vf_cd", "vf_da", "vf_stage",
            "vf_push",
        ):
            if hasattr(picture, name):
                setattr(board, name, getattr(picture, name))

    def _reveal_everyday(board, title, picture):
        """First line holds. Second line fades in the new part, or moves it."""
        for mob in picture.vf_later:
            if getattr(mob, "vf_stroke_only", False):
                mob.set_stroke(opacity=0)
            else:
                mob.set_opacity(0)
        # Opt-in third step. Pictures that never set vf_last keep the old hold.
        last = list(getattr(picture, "vf_last", None) or [])
        for mob in last:
            if mob is None:
                continue
            if getattr(mob, "vf_stroke_only", False):
                mob.set_stroke(opacity=0)
            else:
                mob.set_opacity(0)
        _place_shape(board, title, picture, grow=True)
        board.vf_title = title
        board.vf_picture = picture
        board.spend(0)
        anims = []
        for mob in picture.vf_later:
            if getattr(mob, "vf_stroke_only", False):
                anims.append(mob.animate.set_stroke(opacity=1))
            else:
                anims.append(mob.animate.set_opacity(1))
        edge = 8 * float(getattr(picture, "vf_grow", 1) or 1)
        for mob in picture.vf_strokes:
            anims.append(mob.animate.set_stroke(color=GREEN, width=edge))
        if picture.vf_align is not None:
            moving, target = picture.vf_align
            delta = target.get_left()[0] - moving.vf_bar.get_left()[0]
            anims.append(moving.animate.shift(RIGHT * delta))
        if anims:
            board.spend(1, *anims)
        else:
            board.spend(1)
        last_anims = []
        for mob in last:
            if mob is None:
                continue
            if getattr(mob, "vf_stroke_only", False):
                last_anims.append(mob.animate.set_stroke(opacity=1))
            else:
                last_anims.append(mob.animate.set_opacity(1))
        if last_anims:
            board.spend(2, *last_anims)
        else:
            board.spend(2)

    def _reveal_money(board, title, picture):
        """Same three holds as a note card, with a ring that points along a tray.

        New money parts set the ring. ``row``, ``same``, and ``tag`` do not
        call this, so their motion stays on ``_reveal_everyday``.
        """
        for mob in picture.vf_later:
            if getattr(mob, "vf_stroke_only", False):
                mob.set_stroke(opacity=0)
            else:
                mob.set_opacity(0)
        last = list(getattr(picture, "vf_last", None) or [])
        for mob in last:
            if mob is None:
                continue
            if getattr(mob, "vf_stroke_only", False):
                mob.set_stroke(opacity=0)
            else:
                mob.set_opacity(0)
        ring = getattr(picture, "vf_ring", None)
        if ring is not None:
            ring.set_stroke(opacity=0)
        # A cents picture settles this ring on the two coins that make a dollar.
        # It replaces the walking ring, which would finish on the last coin.
        settle = getattr(picture, "vf_ring_settle", None)
        if settle is not None:
            if getattr(settle, "vf_stroke_only", False):
                settle.set_stroke(opacity=0)
            else:
                settle.set_opacity(0)
        _place_shape(board, title, picture, grow=True)
        board.vf_title = title
        board.vf_picture = picture
        visits = [
            list(getattr(picture, "vf_visit", None) or []),
            list(getattr(picture, "vf_visit_next", None) or []),
            list(getattr(picture, "vf_visit_last", None) or []),
        ]
        fades = [[], list(picture.vf_later), [mob for mob in last if mob is not None]]
        if ring is not None and visits[0]:
            ring.move_to(visits[0][0])

        def fade_of(group):
            bits = []
            for mob in group:
                if getattr(mob, "vf_stroke_only", False):
                    bits.append(mob.animate.set_stroke(opacity=1))
                else:
                    bits.append(mob.animate.set_opacity(1))
            if not bits:
                return None
            if len(bits) == 1:
                return bits[0]
            return AnimationGroup(*bits)

        for index in range(3):
            moves = []
            if ring is not None and index == 0 and visits[0]:
                moves.append(lambda ring=ring: ring.animate.set_stroke(opacity=1))
            group = fades[index]
            if group:
                moves.append(lambda group=list(group): fade_of(group))
            if settle is not None and index == 1:
                if ring is not None:
                    moves.append(lambda ring=ring: ring.animate.set_stroke(opacity=0))
                moves.append(lambda settle=settle: settle.animate.set_stroke(opacity=1))
            start = 1 if index == 0 and visits[0] else 0
            # Once the pair ring takes over, the walking ring does not move on.
            if ring is not None and settle is None:
                for item in visits[index][start:]:
                    moves.append(lambda item=item, ring=ring: ring.animate.move_to(item))
            if moves:
                board.spend_each(index, [move for move in moves if move is not None])
            else:
                board.spend(index)

    def _shape_takeaway_cue(picture):
        from shape_draw import curved_line, flat_picture, join_picture, solid_picture, straight_line

        kind = picture[0]
        if kind == "line":
            mode = picture[1]
            if mode == "marks":
                count = int(picture[2])
                dots = VGroup(*[
                    Circle(radius=0.16, stroke_color=NAVY, stroke_width=3, fill_color=GREEN, fill_opacity=1)
                    for _ in range(count)
                ]).arrange(RIGHT, buff=0.28)
                return dots
            if mode == "curve":
                return curved_line()
            if mode == "routes":
                dots = VGroup(*[
                    Circle(radius=0.14, stroke_color=NAVY, stroke_width=3, fill_color=GREEN, fill_opacity=1)
                    for _ in range(2)
                ]).arrange(RIGHT, buff=1.6)
                line = Line(dots[0].get_center(), dots[1].get_center(), color=NAVY, stroke_width=6)
                return VGroup(line, dots)
            return straight_line()
        if kind == "flat":
            if picture[1] == "row":
                return VGroup(*[flat_picture(str(item)) for item in picture[2]]).arrange(RIGHT, buff=0.2)
            turn = float(picture[2]) if len(picture) > 2 else 0.0
            return flat_picture(str(picture[1]), turn)
        if kind == "solid":
            if picture[1] == "pair":
                return VGroup(*[solid_picture(str(item)) for item in picture[2]]).arrange(RIGHT, buff=0.28)
            if picture[1] == "stack":
                return VGroup(*[solid_picture(str(item)) for item in picture[2]]).arrange(DOWN, buff=0.08)
            picture_mob = solid_picture(str(picture[1]))
            if len(picture) > 2 and picture[2]:
                import math
                picture_mob.rotate(math.radians(float(picture[2])))
            return picture_mob
        if kind == "place":
            from shape_draw import place_arrangement

            return place_arrangement(str(picture[1]), list(picture[2]))
        pic = join_picture(str(picture[1]))
        for edge in pic.vf_edges:
            edge.set_stroke(opacity=1)
        return pic

    class ShapeAngle(_Board):
        """An opening, a hinge, two openings, or three kinds. Three spoken lines."""

        def construct(self):
            from angle_draw import align_animation, angle_board, hinge_close

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            title = _shape_title(labels.get("title") or "", latin, cjk)

            def write(text, size=48, latin=latin, cjk=cjk):
                return styled(str(text) if str(text).strip() else " ", latin, cjk, size)

            picture = angle_board(labels, write, portrait, _ordinal_label_height())
            _place_shape(self, title, picture, grow=True)
            hinge_close(picture)
            for mob in picture.vf_mid:
                mob.set_opacity(0)
            for mob in picture.vf_later:
                if getattr(mob, "vf_stroke_only", False):
                    mob.set_stroke(opacity=0)
                else:
                    mob.set_fill(opacity=0)
                    mob.set_stroke(opacity=0)
            for mob in picture.vf_stretch_in:
                mob.set_stroke(opacity=0)
            self.vf_angles = picture.vf_angles
            self.vf_labels = picture.vf_labels
            self.vf_divider = picture.vf_divider
            self.vf_title = title
            self.spend(0)
            step = [mob.animate.set_opacity(1) for mob in picture.vf_mid]
            if picture.vf_moving is not None and picture.vf_hinge_sweep:
                dot = picture.vf_angles[0].vf_dot.get_center()
                step.append(picture.vf_moving.animate.rotate(picture.vf_hinge_sweep, about_point=dot))
            if picture.vf_align is not None:
                moving, target = picture.vf_align
                step.append(align_animation(moving, target))
                if picture.vf_divider is not None and picture.vf_fade_divider:
                    step.append(picture.vf_divider.animate.set_opacity(0))
            if picture.vf_spin_step == 2:
                for visual, dot, angle in picture.vf_spins:
                    step.append(visual.animate.rotate(angle, about_point=dot.get_center()))
            if step:
                self.spend(1, *step)
            else:
                self.spend(1)
            later = []
            arc = picture.vf_angles[0].vf_arc if picture.vf_angles else None
            for mob in picture.vf_later:
                if mob is arc:
                    later.append(mob.animate.set_stroke(opacity=1))
                else:
                    later.append(mob.animate.set_fill(opacity=0.55))
            for mob in picture.vf_stretch_in:
                later.append(mob.animate.set_stroke(opacity=1))
            for mob in picture.vf_stretch_out:
                later.append(mob.animate.set_stroke(opacity=0))
            if picture.vf_spin_step == 3:
                for visual, dot, angle in picture.vf_spins:
                    later.append(visual.animate.rotate(angle, about_point=dot.get_center()))
            if picture.vf_mark_fit is not None:
                later.append(picture.vf_mark_fit.animate.set_stroke(color=GREEN, width=8))
            if later:
                self.spend(2, *later)
            else:
                self.spend(2)

    class ShapeLine(_Board):
        """Points, a straight line, or a curve. Three spoken lines."""

        def construct(self):
            from shape_draw import curved_line, straight_line

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            part = str(labels.get("part") or "marks")
            title = _shape_title(labels.get("title") or "", latin, cjk)
            if part == "links":
                from quad_draw import links_picture

                def write(text, size=48, latin=latin, cjk=cjk):
                    return styled(str(text), latin, cjk, size)

                picture = links_picture(labels, write, _ordinal_label_height())
                _play_geometry(self, title, picture, grow=False)
                _keep_geometry(self, picture)
                return
            if part == "marks":
                count = int(labels.get("n") or 3)
                dots = VGroup(*[
                    Circle(radius=0.22, stroke_color=NAVY, stroke_width=4, fill_color=GREEN, fill_opacity=1)
                    for _ in range(count)
                ]).arrange(RIGHT, buff=0.55)
                for dot in dots:
                    dot.set_opacity(0)
                number = _shape_name(str(count), latin, cjk)
                number.set_opacity(0)
                body = VGroup(dots, number).arrange(DOWN, buff=0.45)
                _place_shape(self, title, body)
                dots[0].set_opacity(1)
                self.vf_dots = dots
                self.vf_count = number

                def reveal(index):
                    return dots[index].animate.set_opacity(1)

                self.spend(0)
                self.spend_marked(1, [reveal(i) for i in range(count)], self.marks_for(1))
                self.spend(2, number.animate.set_opacity(1))
                return
            if part == "lines":
                straight = straight_line()
                curve = curved_line()
                left = VGroup(straight, _shape_name(labels.get("straight") or "", latin, cjk)).arrange(DOWN, buff=0.22)
                right = VGroup(curve, _shape_name(labels.get("curve") or "", latin, cjk)).arrange(DOWN, buff=0.22)
                right.set_opacity(0)
                body = VGroup(left, right).arrange(RIGHT, buff=0.9)
                _place_shape(self, title, body)
                self.vf_straight = straight
                self.vf_curve = curve
                self.spend(0)
                self.spend(1, right.animate.set_opacity(1))
                self.spend(2)
                return
            from shape_draw import arc_stroke

            dots = VGroup(*[
                Circle(radius=0.18, stroke_color=NAVY, stroke_width=4, fill_color=GREEN, fill_opacity=1)
                for _ in range(2)
            ]).arrange(RIGHT, buff=2.2)
            line = Line(dots[0].get_center(), dots[1].get_center(), color=NAVY, stroke_width=8)
            curve = arc_stroke(dots[0].get_center(), dots[1].get_center(), angle=1.05)
            line.set_opacity(0)
            curve.set_opacity(0)
            body = VGroup(curve, line, dots)
            _place_shape(self, title, body)
            self.vf_dots = dots
            self.vf_straight = line
            self.vf_curve = curve
            self.spend(0)
            self.spend(1, line.animate.set_opacity(1))
            self.spend(2, curve.animate.set_opacity(1))

    class FlatShape(_Board):
        """One flat shape, a row of shapes, or the same shape turned. Three spoken lines."""

        def construct(self):
            import math

            from shape_draw import flat_picture

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            part = str(labels.get("part") or "one")
            title = _shape_title(labels.get("title") or "", latin, cjk)
            if part in {"outline", "sides", "check", "model", "build"}:
                self._quad(title, labels, latin, cjk, part)
                return
            if part == "row":
                cards = []
                for kind, name in zip(labels.get("items") or [], labels.get("names") or []):
                    card = VGroup(
                        flat_picture(str(kind)),
                        _shape_name(name, latin, cjk),
                    ).arrange(DOWN, buff=0.16)
                    card.set_opacity(0)
                    cards.append(card)
                body = VGroup(*cards).arrange(RIGHT, buff=0.4)
                _place_shape(self, title, body)
                self.vf_cards = cards
                self.vf_sides = [int(card[0].vf_sides) for card in cards]
                if cards:
                    cards[0].set_opacity(1)
                self.spend(0)
                if len(cards) > 1:
                    self.spend(1, cards[1].animate.set_opacity(1))
                else:
                    self.spend(1)
                if len(cards) > 2:
                    self.spend(2, cards[2].animate.set_opacity(1))
                else:
                    self.spend(2)
                return
            kind = str(labels.get("kind") or "triangle")
            if part == "turn":
                picture = flat_picture(kind, 0)
                name = _shape_name(labels.get("name") or "", latin, cjk)
                name.set_opacity(0)
                body = VGroup(picture, name).arrange(DOWN, buff=0.22)
                _place_shape(self, title, body)
                self.vf_shape = picture
                self.vf_sides = int(picture.vf_sides)
                self.spend(0)
                self.spend(1, picture.animate.rotate(math.radians(float(labels.get("turn") or 20))))
                self.spend(2, name.animate.set_opacity(1))
                return
            picture = flat_picture(kind)
            name = _shape_name(labels.get("name") or "", latin, cjk)
            name.set_opacity(0)
            for edge in picture.vf_edges:
                edge.set_stroke(opacity=0.2)
            body = VGroup(picture, name).arrange(DOWN, buff=0.22)
            _place_shape(self, title, body)
            self.vf_shape = picture
            self.vf_edges = picture.vf_edges
            self.vf_sides = int(picture.vf_sides)

            def light(index):
                return picture.vf_edges[index].animate.set_stroke(opacity=1)

            self.spend(0)
            if picture.vf_edges:
                self.spend_marked(1, [light(i) for i in range(len(picture.vf_edges))], self.marks_for(1))
            else:
                self.spend(1)
            self.spend(2, name.animate.set_opacity(1))

        def _quad(self, title, labels, latin, cjk, part: str) -> None:
            """Opt-in quadrilateral. Earlier flat shapes never take this path."""
            from quad_draw import (
                GOLD,
                check_picture,
                construct_picture,
                model_picture,
                model_turn_animation,
                outline_picture,
                push_animation,
                repair_animation,
                sides_picture,
            )

            def write(text, size=48, latin=latin, cjk=cjk):
                return styled(str(text), latin, cjk, size)

            floor = _ordinal_label_height()
            if part == "build":
                picture = construct_picture(labels, write, floor)
                _place_shape(self, title, picture, grow=False)
                self.vf_title = title
                _keep_geometry(self, picture)
                stage = int(picture.vf_stage)
                if stage == 1:
                    self.spend(0)
                    self.spend(
                        1,
                        picture.vf_ab.animate.set_opacity(1),
                        picture.vf_letters["A"].animate.set_opacity(1),
                        picture.vf_letters["B"].animate.set_opacity(1),
                    )
                    self.spend(2, picture.vf_ab.animate.set_color(GOLD))
                elif stage == 2:
                    self.spend(0, picture.vf_tool.animate.set_opacity(1))
                    self.spend(
                        1,
                        picture.vf_da.animate.set_opacity(1),
                        picture.vf_bc.animate.set_opacity(1),
                        picture.vf_letters["D"].animate.set_opacity(1),
                        picture.vf_letters["C"].animate.set_opacity(1),
                    )
                    self.spend(2, picture.vf_checks[1].animate.set_opacity(1))
                else:
                    self.spend(0, picture.vf_cd.animate.set_opacity(1))
                    self.spend(
                        1,
                        picture.vf_tool.animate.set_opacity(0),
                        picture.vf_checks[0].animate.set_opacity(1),
                        picture.vf_checks[2].animate.set_opacity(1),
                        picture.vf_checks[3].animate.set_opacity(1),
                        *[group.animate.set_opacity(1) for group in picture.vf_ticks],
                    )
                    self.spend(2)
                return
            if part == "model":
                picture = model_picture(labels, write, floor)
                _place_shape(self, title, picture, grow=False)
                self.vf_title = title
                _keep_geometry(self, picture)
                # The repair redraws from the origin. Keep the centred picture.
                joint = picture.vf_joints[0].get_center()
                origin = picture.vf_corners[0]
                picture.vf_place = (
                    float(joint[0]) - float(origin[0]),
                    float(joint[1]) - float(origin[1]),
                )
                self.spend(0)
                if picture.vf_push:
                    self.spend(1, push_animation(picture))
                    self.spend(2, model_turn_animation(picture))
                    return
                self.spend(1, picture.vf_misfit.animate.set_opacity(1))
                if picture.vf_repair:
                    from manim import AnimationGroup, Succession

                    self.spend_each(2, [
                        Succession(
                            picture.vf_misfit.animate.set_opacity(0),
                            repair_animation(picture),
                        ),
                        AnimationGroup(*[
                            mark.animate.set_opacity(1) for mark in picture.vf_checks
                        ]),
                    ])
                else:
                    self.spend(2)
                return
            picture = {
                "outline": outline_picture,
                "sides": sides_picture,
                "check": check_picture,
            }[part](labels, write, floor)
            _play_geometry(self, title, picture, grow=False)
            _keep_geometry(self, picture)

    class ShapeJoin(_Board):
        """Two pieces slide together. The last line traces only the outside."""

        def construct(self):
            from shape_draw import join_picture

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)
            picture = join_picture(str(labels.get("result") or "quad"))
            for edge in picture.vf_edges:
                edge.set_stroke(opacity=0)
            picture.vf_seam.set_stroke(opacity=0)
            _place_shape(self, title, picture)
            first, second = picture.vf_pieces
            first.vf_home = first.get_center()
            second.vf_home = second.get_center()
            first.shift(LEFT * 0.85)
            second.shift(RIGHT * 0.85)
            self.vf_pieces = picture.vf_pieces
            self.vf_edges = picture.vf_edges
            self.vf_sides = int(picture.vf_sides)
            self.spend(0)
            self.spend(
                1,
                first.animate.move_to(first.vf_home),
                second.animate.move_to(second.vf_home),
                picture.vf_seam.animate.set_stroke(opacity=0.4),
            )
            self.spend(2, *[edge.animate.set_stroke(opacity=1) for edge in picture.vf_edges])

    class SolidShape(_Board):
        """One solid, a pair of solids, or the same solid turned. Three spoken lines."""

        def construct(self):
            import math

            from shape_draw import solid_picture

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)
            kinds = list(labels.get("items") or [])
            names = list(labels.get("names") or [])
            part = str(labels.get("part") or "pair")
            if part == "stack" and len(kinds) == 2:
                bottom = solid_picture(str(kinds[0]))
                top = solid_picture(str(kinds[1]))
                pair = VGroup(bottom, top).arrange(DOWN, buff=0.08)
                if kinds[0] == kinds[1]:
                    label = _shape_name(names[0] if names else "", latin, cjk)
                else:
                    label = VGroup(
                        _shape_name(names[0] if names else "", latin, cjk),
                        _shape_name(names[1] if len(names) > 1 else "", latin, cjk),
                    ).arrange(RIGHT, buff=0.35)
                body = VGroup(pair, label).arrange(DOWN, buff=0.2)
                _place_shape(self, title, body)
                home = top.get_center()
                top.shift(UP * 0.95)
                self.vf_kinds = kinds
                self.vf_cards = [bottom, top]
                self.spend(0)
                self.spend(1, top.animate.move_to(home))
                self.spend(2)
                return
            cards = []
            turns = list(labels.get("turns") or [])
            for index, (kind, name) in enumerate(zip(kinds, names)):
                picture = solid_picture(str(kind))
                if index < len(turns) and turns[index]:
                    picture.rotate(math.radians(float(turns[index])))
                card = VGroup(
                    picture,
                    _shape_name(name, latin, cjk),
                ).arrange(DOWN, buff=0.16)
                cards.append(card)
            if part == "turn" and len(cards) == 1:
                body = cards[0]
                _place_shape(self, title, body)
                self.vf_kinds = kinds
                self.vf_cards = cards
                self.spend(0)
                self.spend(1, body[0].animate.rotate(math.radians(float(labels.get("turn") or 25))))
                self.spend(2)
                return
            for card in cards[1:]:
                card.set_opacity(0)
            body = VGroup(*cards).arrange(RIGHT, buff=0.7)
            _place_shape(self, title, body)
            self.vf_kinds = kinds
            self.vf_cards = cards
            self.spend(0)
            if len(cards) > 1:
                self.spend(1, cards[1].animate.set_opacity(1))
            else:
                self.spend(1)
            self.spend(2)

    class ObjectPlace(_Board):
        """Two or three objects, from the child's view. Three spoken lines."""

        def construct(self):
            from shape_draw import _viewer_arrow, object_picture

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)
            layout = str(labels.get("layout") or "row")
            items = list(labels.get("items") or [])
            names = list(labels.get("names") or [])
            cards = []
            for kind, name in zip(items, names):
                picture = object_picture(str(kind))
                label = _shape_name(name, latin, cjk)
                if layout == "depth":
                    # The ring is a circle around the picture. A tight gap
                    # lets that circle cover the first letters of the name.
                    card = VGroup(picture, label).arrange(RIGHT, buff=0.42)
                else:
                    card = VGroup(picture, label).arrange(DOWN, buff=0.18)
                cards.append(card)
            if layout == "column":
                row = VGroup(*cards).arrange(DOWN, buff=0.28)
                body = row
            elif layout == "depth":
                cards[0].move_to((0, -1.05, 0))
                cards[1].move_to((0, 1.2, 0))
                arrow = _viewer_arrow()
                arrow.next_to(cards[0], DOWN, buff=0.16)
                body = VGroup(*cards, arrow)
                self.vf_arrow = arrow
            else:
                body = VGroup(*cards).arrange(RIGHT, buff=0.42)
            focus = int(labels.get("focus") or 0)
            target = cards[focus][0]
            ring = Circle(
                radius=max(float(target.width), float(target.height)) / 2 + 0.08,
                color=GREEN,
                stroke_width=6,
            )
            ring.set_fill(opacity=0)
            ring.move_to(target)
            ring.set_stroke(opacity=0)
            placed = VGroup(body, ring)
            _place_shape(self, title, placed)
            self.vf_objects = cards
            self.vf_ring = ring
            self.vf_layout = layout
            self.spend(0)
            self.spend(1, ring.animate.set_stroke(opacity=1))
            self.spend(2)

    class MeasureLine(_Board):
        """Strips, gaps, tiles, or a centimetre scale. Three spoken lines."""

        def construct(self):
            from everyday_draw import measure_board

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)

            def write(text, size=32, latin=latin, cjk=cjk):
                return styled(str(text), latin, cjk, size)

            _reveal_everyday(self, title, measure_board(labels, write))

    class CoinRow(_Board):
        """Coin tokens, a price, or an exchange. Three spoken lines."""

        def construct(self):
            from everyday_draw import coin_board

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)

            def write(text, size=32, latin=latin, cjk=cjk):
                return styled(str(text), latin, cjk, size)

            _reveal_everyday(self, title, coin_board(labels, write))

    class Pictogram(_Board):
        """Object cards or a one-to-one pictogram. Three spoken lines.

        Existing money scenes are not drawn here.
        """

        def construct(self):
            from pictogram_draw import pictogram_board, play_pictogram

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)

            def write(text, size=32, latin=latin, cjk=cjk):
                return styled(str(text), latin, cjk, size)

            picture = pictogram_board(labels, write)
            play_pictogram(self, title, picture, _place_shape)

    class NoteValue(_Board):
        """Labelled note-value tokens or one price tag. Three spoken lines.

        The cards are not drawings of real banknotes. ``coin_row`` stays coins.
        ``money_change`` stays dollars and cents.
        """

        def construct(self):
            from everyday_draw import note_board

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)

            def write(text, size=32, latin=latin, cjk=cjk):
                return styled(str(text), latin, cjk, size)

            picture = note_board(labels, write)
            part = str(labels.get("part") or "")
            if part in {"tray", "cents", "record", "exchange", "pay"}:
                _reveal_money(self, title, picture)
            else:
                _reveal_everyday(self, title, picture)

    class DayTime(_Board):
        """A clock, hour hops, a week, the months, or a calendar. Three spoken lines."""

        def construct(self):
            from everyday_draw import day_board

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)

            def write(text, size=32, latin=latin, cjk=cjk):
                return styled(str(text), latin, cjk, size)

            picture = day_board(labels, write)
            _reveal_everyday(self, title, picture)
            self.vf_hour = getattr(picture, "vf_hour", None)
            self.vf_minute = getattr(picture, "vf_minute", None)
            self.vf_face = getattr(picture, "vf_face", None)
            self.vf_day = getattr(picture, "vf_day", None)
            self.vf_column = getattr(picture, "vf_column", None)

    class EqualGroups(_Board):
        """Equal groups, the × sentence, a turned array, or a 2, 5, or 10 fact.

        Operators stay the font's own × and =. A later scale is uniform, so
        those glyphs are not stretched into bars.
        """

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            mode = str(labels.get("mode") or "")
            self.vf_mode = mode
            self.vf_action = str(labels.get("action") or "")
            self.vf_equations = []
            self.vf_track = None
            self.vf_dots = []
            if mode == "groups":
                self._labelled(labels, latin, cjk, portrait)
            elif mode == "unequal":
                self._unequal(labels, latin, cjk, portrait)
            elif mode == "rearrange":
                self._rearrange(labels, latin, cjk, portrait)
            elif mode == "sentence":
                self._sentence(labels, latin, cjk, portrait)
            elif mode == "array":
                self._array(labels, latin, cjk, portrait)
            elif mode == "split":
                self._split(labels, latin, cjk, portrait)
            elif mode == "zero":
                self._zero(labels, latin, cjk, portrait)
            elif mode == "table":
                self._table(labels, latin, cjk, portrait)
            elif str(labels.get("action") or "") == "neighbour":
                self._neighbour(labels, latin, cjk, portrait)
            else:
                self._facts(labels, latin, cjk, portrait)

        def _label(self, text, latin, cjk, scale=1.0):
            glyph = styled(str(text) if str(text).strip() else " ", latin, cjk, 64)
            target = _ordinal_label_height() * scale
            if float(glyph.height) > 0:
                glyph.scale(target / float(glyph.height))
            return glyph

        def _limits(self):
            left, right, bot, top = _safe_limits()
            return left, right, bot, top, right - left, top - bot

        def _fit_width(self, mob, max_w):
            if float(mob.width) > max_w > 0 and float(mob.width) > 0:
                mob.scale(max_w / float(mob.width))
            return mob

        def _equation(self, tokens, latin):
            line = equation([str(tok) for tok in tokens], latin, 48)
            digit = next((glyph for glyph in line if str(getattr(glyph, "text", "")).isdigit()), None)
            target = _ordinal_label_height()
            if digit is not None and float(digit.height) > 0:
                line.scale(target / float(digit.height))
            self.vf_equations.append(line)
            return line

        def _seat(self, title, picture, footer):
            left, right, bot, top, max_w, _max_h = self._limits()
            cx = (left + right) / 2.0
            self._fit_width(title, max_w * 0.96)
            if len(footer):
                self._fit_width(footer, max_w * 0.96)
            title.move_to([cx, top - float(title.height) / 2.0 - 0.04, 0])
            if len(footer):
                footer.move_to([cx, bot + float(footer.height) / 2.0 + 0.04, 0])
                room_bot = float(footer.get_top()[1]) + 0.12
            else:
                room_bot = bot + 0.08
            room_top = float(title.get_bottom()[1]) - 0.1
            if room_bot > room_top - 0.3 and len(footer) and float(footer.height) > 0:
                spare = max(0.4, room_top - bot - 0.2)
                factor = min(1.0, spare / float(footer.height))
                factor = max(0.7, factor)
                footer.scale(factor)
                footer.move_to([cx, bot + float(footer.height) / 2.0 + 0.04, 0])
                room_bot = float(footer.get_top()[1]) + 0.1
            room_h = max(0.35, room_top - room_bot)
            room_w = max_w * 0.96
            if float(picture.height) > room_h > 0:
                picture.scale(room_h / float(picture.height))
            if float(picture.width) > room_w > 0:
                picture.scale(room_w / float(picture.width))
            picture.move_to([cx, (room_top + room_bot) / 2.0, 0])
            self.vf_title = title
            self.vf_picture = picture
            self.vf_footer = footer
            return picture

        def _dot_radius(self, portrait: bool) -> float:
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            unit = ph / float(config.frame_height or 8.0)
            px = 46 if portrait else 40
            return max(0.07, min(0.16, (px / unit) / 2.0))

        def _tray(self, count: int, radius: float):
            cols = count if count <= 5 else 5
            rows = (count + cols - 1) // cols
            dots = [counter(GREEN, radius) for _ in range(count)]
            for dot in dots:
                dot.set_z_index(3)
            group = VGroup(*dots)
            if count > 1:
                group.arrange_in_grid(rows=rows, cols=cols, buff=max(0.05, radius * 0.7))
            pad = RoundedRectangle(
                width=max(float(group.width), radius * 2) + radius * 1.5,
                height=max(float(group.height), radius * 2) + radius * 1.35,
                corner_radius=0.1,
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=WHITE,
                fill_opacity=1,
            )
            pad.set_z_index(1)
            group.move_to(pad)
            return pad, dots

        def _tray_row(self, counts, radius: float, portrait: bool):
            blocks = []
            dots = []
            pads = []
            for count in counts:
                pad, tray_dots = self._tray(int(count), radius)
                blocks.append(VGroup(pad, *tray_dots))
                pads.append(pad)
                dots.extend(tray_dots)
            cols = len(blocks)
            if portrait and len(blocks) >= 4:
                cols = 2
            elif portrait and len(blocks) == 3 and max(counts) >= 8:
                cols = 2
            row = VGroup(*blocks)
            if cols >= len(blocks):
                row.arrange(RIGHT, buff=0.22)
            else:
                row.arrange_in_grid(
                    rows=(len(blocks) + cols - 1) // cols,
                    cols=cols,
                    buff=0.18,
                )
            return row, dots, pads, blocks

        def _ring(self, mob, color=GOLD):
            ring = SurroundingRectangle(mob, color=color, buff=0.08, stroke_width=5)
            ring.set_fill(opacity=0)
            ring.set_stroke(opacity=0)
            ring.set_z_index(4)
            return ring

        def _hide(self, *mobs):
            for mob in mobs:
                if mob is None:
                    continue
                mob.set_opacity(0)

        def _on(self, mob):
            # FadeIn keeps a hidden mobject hidden: its target is the current opacity.
            return mob.animate.set_opacity(1)

        def _labelled(self, labels, latin, cjk, portrait):
            counts = [int(n) for n in labels.get("counts") or []]
            title = self._label(labels.get("title") or "", latin, cjk)
            groups_label = self._label(labels.get("groups_label") or "", latin, cjk)
            each_label = self._label(labels.get("each_label") or "", latin, cjk)
            row, dots, _pads, blocks = self._tray_row(counts, self._dot_radius(portrait), portrait)
            groups_ring = self._ring(row)
            each_ring = self._ring(blocks[0])
            footer = VGroup(groups_label, each_label).arrange(DOWN, buff=0.08)
            picture = VGroup(row, groups_ring, each_ring)
            self._seat(title, picture, footer)
            self._hide(title, groups_label, each_label)
            self.add(title, picture, footer)
            self.vf_dots = dots
            self.vf_groups_label = groups_label
            self.vf_each_label = each_label
            self.spend(0, self._on(title), self._on(row))

            def show_groups(groups_ring=groups_ring, groups_label=groups_label):
                groups_ring.set_stroke(opacity=1)
                groups_ring.set_fill(opacity=0)
                return groups_label.animate.set_opacity(1)

            self.spend(1, show_groups())

            def show_each(groups_ring=groups_ring, each_ring=each_ring, each_label=each_label):
                groups_ring.set_stroke(opacity=0.35)
                each_ring.set_stroke(opacity=1)
                each_ring.set_fill(opacity=0)
                return each_label.animate.set_opacity(1)

            self.spend(2, show_each())

        def _unequal(self, labels, latin, cjk, portrait):
            counts = [int(n) for n in labels.get("counts") or []]
            title = self._label(labels.get("title") or "", latin, cjk)
            total = self._label(str(labels.get("total") or ""), latin, cjk)
            note = self._label(labels.get("not_equal") or "", latin, cjk)
            radius = self._dot_radius(portrait)
            blocks = []
            dots = []
            tags = []
            for count in counts:
                pad, tray_dots = self._tray(count, radius)
                tag = self._label(str(count), latin, cjk)
                blocks.append(VGroup(VGroup(pad, *tray_dots), tag).arrange(DOWN, buff=0.06))
                dots.extend(tray_dots)
                tags.append(tag)
            row = VGroup(*blocks).arrange(RIGHT, buff=0.2)
            footer = VGroup(total, note).arrange(DOWN, buff=0.08)
            self._seat(title, row, footer)
            self._hide(title, total, note)
            self.add(title, row, footer)
            self.vf_dots = dots
            self.vf_tags = tags
            self.vf_total = total
            self.vf_note = note
            self.spend(0, self._on(title), self._on(row))
            self.spend(1, self._on(total))
            self.spend(2, self._on(note))

        def _rearrange(self, labels, latin, cjk, portrait):
            counts = [int(n) for n in labels.get("counts") or []]
            target = [int(n) for n in labels.get("target") or []]
            moves = [int(n) for n in labels.get("moves") or []]
            title = self._label(labels.get("title") or "", latin, cjk)
            total = self._label(labels.get("still") or "", latin, cjk)
            done = self._label(labels.get("equal_now") or "", latin, cjk)
            radius = self._dot_radius(portrait)
            start_row, dots, _start_pads, _start_blocks = self._tray_row(counts, radius, portrait)
            end_row, end_dots, _end_pads, end_blocks = self._tray_row(target, radius, portrait)
            start_row.move_to([0, 0, 0])
            end_row.move_to([0, 0, 0])
            start_at = [dot.get_center().copy() for dot in dots]
            slots = []
            cursor = 0
            for count in target:
                slots.append([end_dots[cursor + i].get_center().copy() for i in range(count)])
                cursor += count
            used = [0] * len(target)
            end_at = []
            for group in moves:
                end_at.append(slots[group][used[group]])
                used[group] += 1
            for dot, at in zip(dots, start_at):
                dot.move_to(at)
            markers = VGroup()
            for at in end_at:
                mark = counter(GREEN, 0.04)
                mark.move_to(at)
                mark.set_opacity(0)
                markers.add(mark)
            for dot in end_dots:
                dot.set_opacity(0)
            for block in end_blocks:
                block[0].set_opacity(0)
            footer = VGroup(total, done).arrange(DOWN, buff=0.08)
            picture = VGroup(start_row, end_row, markers)
            self._seat(title, picture, footer)
            targets = [mark.get_center().copy() for mark in markers]
            self._hide(title, total, done)
            self.add(title, picture, footer)
            self.vf_dots = dots
            self.vf_targets = targets
            self.vf_total = total
            self.vf_done = done
            self.spend(0, self._on(title), self._on(start_row), self._on(total))
            # Fade the trays only. The counters are the same objects, so they stay put and then move.
            anims = [dot.animate.move_to(targets[i]) for i, dot in enumerate(dots)]
            anims.extend(block[0].animate.set_opacity(0) for block in _start_blocks)
            anims.extend(block[0].animate.set_opacity(1) for block in end_blocks)
            self.spend(1, AnimationGroup(*anims))
            self.spend(2, self._on(done))

        def _sentence(self, labels, latin, cjk, portrait):
            counts = [int(n) for n in labels.get("counts") or []]
            title = self._label(labels.get("title") or "", latin, cjk)
            row, dots, _pads, _blocks = self._tray_row(counts, self._dot_radius(portrait), portrait)
            ring = self._ring(row)
            action = str(labels.get("action") or "write")
            if action == "story":
                self._story(labels, latin, cjk, title, row, dots, ring)
                return
            if action == "contrast":
                wrong = self._equation(labels.get("plus_tokens") or [], latin)
                note = self._label(labels.get("not_this") or "", latin, cjk)
                times = self._equation(labels.get("times_tokens") or [], latin)
                swap = self._equation(labels.get("swap_tokens") or [], latin)
                same = self._label(labels.get("same") or "", latin, cjk)
                # The callout sits under the equation. Beside it, "Not this"
                # reads as part of 6 + 1 = 7.
                footer = VGroup(wrong, note, times, swap, same).arrange(DOWN, buff=0.08)
                picture = VGroup(row, ring)
                self._seat(title, picture, footer)
                self._hide(title, wrong, note, times, swap, same)
                self.add(title, picture, footer)
                self.vf_dots = dots
                self.vf_plus = wrong
                self.vf_note = note
                self.vf_swap_line = swap
                self.vf_same_label = same
                self.spend(0, self._on(title), self._on(row), self._on(wrong), self._on(note))
                self.spend(1, self._on(times))
                self.spend(2, self._on(swap), self._on(same))
                return
            added = self._equation(labels.get("add_tokens") or [], latin)
            times = self._equation(labels.get("times_tokens") or [], latin)
            word = self._label(labels.get("multiply") or "", latin, cjk)
            product = self._label(labels.get("product") or "", latin, cjk)
            product_num = self._label(str(labels.get("total") or ""), latin, cjk)
            # A wide gap keeps "× sign" from reading as one phrase with "product 12".
            callout = VGroup(product, product_num).arrange(RIGHT, buff=0.12)
            product_row = VGroup(word, callout).arrange(RIGHT, buff=0.62)
            footer = VGroup(added, times, product_row).arrange(DOWN, buff=0.1)
            picture = VGroup(row, ring)
            self._seat(title, picture, footer)
            self._hide(title, times, word, product, product_num)
            self.add(title, picture, footer)
            self.vf_dots = dots
            self.vf_sign = word
            self.vf_product = product
            self.vf_product_num = product_num
            self.spend(0, self._on(title), self._on(row), self._on(added))

            def show_times(ring=ring, times=times, word=word):
                ring.set_stroke(opacity=1)
                ring.set_fill(opacity=0)
                return AnimationGroup(self._on(times), self._on(word))

            self.spend(1, show_times())
            self.spend(2, self._on(product), self._on(product_num))

        def _array_metrics(self, rows, cols, portrait):
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            span = max(int(rows), int(cols))
            room = min(max_w * 0.72, max_h * 0.42)
            dx = room / max(span, 1)
            dx = min(0.58, max(0.28, dx))
            if portrait:
                dx = min(dx, max_w * 0.78 / max(span, 1))
            return dx

        def _grid_spots(self, rows, cols, dx, mapping=None):
            width = (cols - 1) * dx
            height = (rows - 1) * dx
            spots = []
            for r in range(rows):
                for c in range(cols):
                    rr, cc = (r, c) if mapping is None else mapping(r, c)
                    spots.append((cc * dx - width / 2.0, -(rr * dx - height / 2.0)))
            return spots

        def _array(self, labels, latin, cjk, portrait):
            rows = int(labels.get("rows") or 2)
            cols = int(labels.get("cols") or 2)
            action = str(labels.get("action") or "count")
            dx = self._array_metrics(rows, cols, portrait)
            radius = min(0.16, dx * 0.28)
            radius = max(0.07, radius)
            start = self._grid_spots(rows, cols, dx)
            dots = []
            for spot in start:
                dot = counter(GREEN, radius)
                dot.move_to([spot[0], spot[1], 0])
                dot.set_z_index(3)
                dots.append(dot)
            title = self._label(labels.get("title") or "", latin, cjk)
            self.vf_dots = dots
            if action == "turn":
                self._array_turn(labels, latin, cjk, rows, cols, dx, dots, title, radius)
            elif action == "pair":
                self._array_pair(labels, latin, cjk, rows, cols, dots, title)
            elif action == "parts":
                self._array_parts(labels, latin, cjk, rows, cols, dx, dots, title, radius)
            elif action == "fact":
                self._array_fact(labels, latin, cjk, dots, title)
            elif action == "story":
                self._array_story(labels, latin, cjk, dots, title)
            else:
                self._array_count(labels, latin, cjk, rows, cols, dots, title)

        def _array_count(self, labels, latin, cjk, rows, cols, dots, title):
            row_bands = []
            for r in range(rows):
                band = self._ring(VGroup(*dots[r * cols:(r + 1) * cols]))
                row_bands.append(band)
            col_bands = []
            for c in range(cols):
                band = self._ring(VGroup(*[dots[r * cols + c] for r in range(rows)]))
                col_bands.append(band)
            picture = VGroup(*dots, *row_bands, *col_bands)
            rows_label = self._label(labels.get("rows_label") or "", latin, cjk)
            in_row = self._label(labels.get("in_row") or "", latin, cjk)
            cols_label = self._label(labels.get("cols_label") or "", latin, cjk)
            in_col = self._label(labels.get("in_col") or "", latin, cjk)
            row_totals = [self._label(str(n), latin, cjk) for n in labels.get("row_totals") or []]
            col_totals = [self._label(str(n), latin, cjk) for n in labels.get("col_totals") or []]
            row_line = VGroup(rows_label, in_row).arrange(RIGHT, buff=0.16)
            col_line = VGroup(cols_label, in_col).arrange(RIGHT, buff=0.16)
            # One slot for the running total. Later numbers sit on the first.
            total_slot = VGroup(*row_totals, *col_totals)
            if row_totals:
                anchor = row_totals[0]
                for glyph in row_totals[1:] + col_totals:
                    glyph.move_to(anchor)
            footer = VGroup(row_line, total_slot, col_line).arrange(DOWN, buff=0.08)
            self._seat(title, picture, footer)
            self._hide(title, rows_label, in_row, cols_label, in_col, *row_totals, *col_totals)
            self.add(title, picture, footer)
            self.vf_row_bands = row_bands
            self.vf_col_bands = col_bands
            self.spend(0, self._on(title), self._on(VGroup(*dots)), self._on(rows_label), self._on(in_row))

            def light_rows(band):
                def go(band=band):
                    band.set_stroke(opacity=1)
                    band.set_fill(opacity=0)
                    return band.animate.set_stroke(opacity=1)
                return go

            row_moves = []
            for index, band in enumerate(row_bands):
                glyph = row_totals[index] if index < len(row_totals) else None

                def go(band=band, glyph=glyph, prior=row_totals[:index]):
                    band.set_stroke(opacity=1)
                    band.set_fill(opacity=0)
                    anims = []
                    if glyph is not None:
                        anims.append(self._on(glyph))
                    for old in prior:
                        anims.append(FadeOut(old))
                    return AnimationGroup(*anims) if anims else band.animate.set_stroke(opacity=1)

                row_moves.append(go)
            marks = self.marks_for(1)
            if marks and len(marks) == len(row_moves):
                self.spend_marked(1, row_moves, marks)
            else:
                self.spend_each(1, row_moves)

            def light_cols():
                for band in row_bands:
                    band.set_stroke(opacity=0.2)

            col_moves = []
            for index, band in enumerate(col_bands):
                glyph = col_totals[index] if index < len(col_totals) else None

                def go(band=band, glyph=glyph, prior=col_totals[:index], index=index):
                    if index == 0:
                        for old in row_bands:
                            old.set_stroke(opacity=0.15)
                        for old in row_totals:
                            old.set_opacity(0)
                    band.set_stroke(opacity=1)
                    band.set_fill(opacity=0)
                    anims = []
                    if glyph is not None:
                        anims.append(self._on(glyph))
                    for old in prior:
                        anims.append(FadeOut(old))
                    return AnimationGroup(*anims) if anims else band.animate.set_stroke(opacity=1)

                col_moves.append(go)
            marks = self.marks_for(2)
            intro = [self._on(cols_label), self._on(in_col)]
            if marks and len(marks) == len(col_moves):
                self.spend_marked(2, col_moves, marks, intro=AnimationGroup(*intro))
            else:
                self.spend_each(2, intro + col_moves)

        def _array_turn(self, labels, latin, cjk, rows, cols, dx, dots, title, radius):
            def mapping(r, c, rows=rows):
                return c, rows - 1 - r

            turned = self._grid_spots(cols, rows, dx, mapping)
            # _grid_spots with mapping still uses the destination rows/cols for the span.
            # Rebuild from the turned index directly so the bounding box is the turned array.
            width = (rows - 1) * dx
            height = (cols - 1) * dx
            turned = []
            for r in range(rows):
                for c in range(cols):
                    rr, cc = c, rows - 1 - r
                    turned.append((cc * dx - width / 2.0, -(rr * dx - height / 2.0)))
            markers = []
            for spot in turned:
                mark = counter(GREEN, 0.04)
                mark.move_to([spot[0], spot[1], 0])
                mark.set_opacity(0)
                markers.append(mark)
            ring = Circle(
                radius=radius + 0.06,
                stroke_color=NAVY,
                stroke_width=4,
                fill_opacity=0,
            )
            ring.set_fill(opacity=0)
            ring.move_to(dots[0])
            ring.set_z_index(5)
            rows_label = self._label(labels.get("rows_label") or "", latin, cjk)
            in_row = self._label(labels.get("in_row") or "", latin, cjk)
            turned_rows = self._label(labels.get("turned_rows_label") or "", latin, cjk)
            turned_each = self._label(labels.get("turned_in_row") or "", latin, cjk)
            times = self._equation(labels.get("times_tokens") or [], latin)
            swap = self._equation(labels.get("swap_tokens") or [], latin)
            same = self._label(labels.get("same_counters") or "", latin, cjk)
            now = VGroup(rows_label, in_row).arrange(RIGHT, buff=0.16)
            later = VGroup(turned_rows, turned_each).arrange(RIGHT, buff=0.16)
            later.move_to(now)
            fact = VGroup(times, swap, same).arrange(DOWN, buff=0.08)
            footer = VGroup(VGroup(now, later), fact).arrange(DOWN, buff=0.1)
            picture = VGroup(*dots, *markers, ring)
            self._seat(title, picture, footer)
            targets = [mark.get_center().copy() for mark in markers]
            self._hide(title, rows_label, in_row, turned_rows, turned_each, times, swap, same)
            self.add(title, picture, footer)
            self.vf_track = dots[0]
            self.vf_ring = ring
            self.vf_targets = targets
            self.spend(0, self._on(title), self._on(VGroup(*dots)), self._on(rows_label), self._on(in_row))
            anims = [dot.animate.move_to(targets[i]) for i, dot in enumerate(dots)]
            anims.append(ring.animate.move_to(targets[0]))
            anims.append(FadeOut(rows_label))
            anims.append(FadeOut(in_row))
            anims.append(self._on(turned_rows))
            anims.append(self._on(turned_each))
            self.spend(1, AnimationGroup(*anims))
            self.spend(2, self._on(times), self._on(swap), self._on(same))

        def _array_pair(self, labels, latin, cjk, rows, cols, dots, title):
            row_band = self._ring(VGroup(*dots[:cols]))
            picture = VGroup(*dots, row_band)
            rows_label = self._label(labels.get("rows_label") or "", latin, cjk)
            in_row = self._label(labels.get("in_row") or "", latin, cjk)
            times = self._equation(labels.get("times_tokens") or [], latin)
            swap = self._equation(labels.get("swap_tokens") or [], latin)
            same = self._label(labels.get("same") or "", latin, cjk)
            line = VGroup(rows_label, in_row).arrange(RIGHT, buff=0.16)
            footer = VGroup(line, times, VGroup(swap, same).arrange(RIGHT, buff=0.14)).arrange(DOWN, buff=0.08)
            self._seat(title, picture, footer)
            self._hide(title, rows_label, in_row, times, swap, same)
            self.add(title, picture, footer)
            self.spend(0, self._on(title), self._on(VGroup(*dots)))

            def show_labels(row_band=row_band, rows_label=rows_label, in_row=in_row):
                row_band.set_stroke(opacity=1)
                row_band.set_fill(opacity=0)
                return AnimationGroup(self._on(rows_label), self._on(in_row))

            self.spend(1, show_labels())
            self.spend(2, self._on(times), self._on(swap), self._on(same))

        def _story(self, labels, latin, cjk, title, row, dots, ring):
            groups_label = self._label(labels.get("groups_label") or "", latin, cjk)
            each_label = self._label(labels.get("each_label") or "", latin, cjk)
            times = self._equation(labels.get("times_tokens") or [], latin)
            swap = self._equation(labels.get("swap_tokens") or [], latin)
            unit = self._label(labels.get("unit_label") or "", latin, cjk)
            # A wide gap keeps the two factor labels from reading as one phrase.
            roles = VGroup(groups_label, each_label).arrange(RIGHT, buff=0.42)
            orders = VGroup(times, swap).arrange(DOWN, buff=0.08)
            footer = VGroup(roles, orders, unit).arrange(DOWN, buff=0.1)
            picture = VGroup(row, ring)
            self._seat(title, picture, footer)
            self._hide(title, groups_label, each_label, times, swap, unit)
            self.add(title, picture, footer)
            self.vf_dots = dots
            self.vf_part1 = groups_label
            self.vf_part2 = each_label
            self.spend(0, self._on(title), self._on(row), self._on(groups_label), self._on(each_label))

            def show_times(ring=ring, times=times):
                ring.set_stroke(opacity=1)
                ring.set_fill(opacity=0)
                return times.animate.set_opacity(1)

            self.spend(1, show_times())
            self.spend(2, self._on(swap), self._on(unit))

        def _array_parts(self, labels, latin, cjk, rows, cols, dx, dots, title, radius):
            k = int(labels.get("k") or 1)
            for r in range(k, rows):
                for c in range(cols):
                    dots[r * cols + c].set_fill(GOLD)
            height = (rows - 1) * dx
            width = (cols - 1) * dx
            y_cut = height / 2.0 - (k - 0.5) * dx
            dash = DashedLine(
                [-width / 2.0 - radius * 1.4, y_cut, 0],
                [width / 2.0 + radius * 1.4, y_cut, 0],
                color=NAVY,
                stroke_width=3,
                dash_length=0.09,
            )
            dash.set_z_index(4)
            turned_w = (rows - 1) * dx
            turned_h = (cols - 1) * dx
            turned = []
            for r in range(rows):
                for c in range(cols):
                    rr, cc = c, rows - 1 - r
                    turned.append((cc * dx - turned_w / 2.0, -(rr * dx - turned_h / 2.0)))
            markers = []
            for spot in turned:
                mark = counter(GREEN, 0.04)
                mark.move_to([spot[0], spot[1], 0])
                mark.set_opacity(0)
                markers.append(mark)
            ring = Circle(radius=radius + 0.05, stroke_color=NAVY, stroke_width=4, fill_opacity=0)
            ring.set_fill(opacity=0)
            ring.move_to(dots[0])
            ring.set_z_index(5)
            part1 = self._label(str(labels.get("part1_label") or ""), latin, cjk)
            part2 = self._label(str(labels.get("part2_label") or ""), latin, cjk)
            parts = VGroup(part1, part2).arrange(RIGHT, buff=0.62)
            added = self._equation(labels.get("sum_tokens") or [], latin)
            times = self._equation(labels.get("times_tokens") or [], latin)
            swap = self._equation(labels.get("swap_tokens") or [], latin)
            footer = VGroup(parts, added, times, swap).arrange(DOWN, buff=0.08)
            picture = VGroup(*dots, dash, *markers, ring)
            self._seat(title, picture, footer)
            targets = [mark.get_center().copy() for mark in markers]
            self._hide(title, part1, part2, added, times, swap)
            self.add(title, picture, footer)
            self.vf_dots = dots
            self.vf_part1 = part1
            self.vf_part2 = part2
            self.vf_targets = targets
            self.vf_track = dots[0]
            self.vf_ring = ring
            self.spend(0, self._on(title), self._on(VGroup(*dots)), self._on(dash), self._on(part1))
            self.spend(1, self._on(part2), self._on(added))
            anims = [dot.animate.move_to(targets[i]) for i, dot in enumerate(dots)]
            anims.append(ring.animate.move_to(targets[0]))
            anims.append(dash.animate.set_opacity(0))
            anims.append(self._on(times))
            anims.append(self._on(swap))
            self.spend(2, AnimationGroup(*anims))

        def _split_dx(self, rows, cols, portrait):
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            room_w = max_w * (0.78 if portrait else 0.42)
            room_h = max_h * (0.50 if portrait else 0.46)
            dx = min(room_w / max(int(cols), 1), room_h / max(int(rows), 1))
            return min(0.46, max(0.20, dx))

        def _cross_over(self, mob):
            cx, cy, _cz = [float(v) for v in mob.get_center()]
            w = max(float(mob.width) * 0.42, 0.16)
            h = max(float(mob.height) * 0.55, 0.12)
            a = Line([cx - w, cy + h, 0], [cx + w, cy - h, 0], color=NAVY, stroke_width=5)
            b = Line([cx + w, cy + h, 0], [cx - w, cy - h, 0], color=NAVY, stroke_width=5)
            mark = VGroup(a, b)
            mark.set_z_index(6)
            return mark

        def _split(self, labels, latin, cjk, portrait):
            rows = int(labels.get("rows") or 2)
            cols = int(labels.get("cols") or 2)
            keep = int(labels.get("keep") or 1)
            op = str(labels.get("op") or "+")
            dx = self._split_dx(rows, cols, portrait)
            radius = min(0.14, max(0.05, dx * 0.32))
            height = (rows - 1) * dx
            width = (cols - 1) * dx
            first_dots = []
            second_dots = []
            for r in range(rows):
                for c in range(cols):
                    color = GOLD if op == "+" and r >= keep else GREEN
                    dot = counter(color, radius)
                    dot.move_to([c * dx - width / 2.0, height / 2.0 - r * dx, 0])
                    dot.set_z_index(3)
                    if r < keep:
                        first_dots.append(dot)
                    else:
                        second_dots.append(dot)
            dots = first_dots + second_dots
            y_cut = height / 2.0 - (keep - 0.5) * dx
            dash = DashedLine(
                [-width / 2.0 - radius * 1.6, y_cut, 0],
                [width / 2.0 + radius * 1.6, y_cut, 0],
                color=NAVY,
                stroke_width=3,
                dash_length=0.09,
            )
            dash.set_z_index(4)
            first = VGroup(*first_dots)
            second = VGroup(*second_dots)
            title = self._label(labels.get("title") or "", latin, cjk)
            fact = self._equation(labels.get("fact_tokens") or [], latin)
            if op == "-":
                cross = self._cross_over(second)
                start = self._equation(labels.get("start_tokens") or [], latin)
                minus = self._equation(labels.get("minus_tokens") or [], latin)
                note = self._label(labels.get("remove_label") or "", latin, cjk)
                whole = self._label(labels.get("not_one") or "", latin, cjk)
                # Stack the words. A side-by-side pair is wider than a 9:16 frame
                # and would shrink every equation below the label floor.
                footer = VGroup(start, note, whole, minus, fact).arrange(DOWN, buff=0.06)
                picture = VGroup(first, second, dash, cross)
                self._seat(title, picture, footer)
                self._hide(title, note, whole, minus, fact, cross, dash)
                self.add(title, picture, footer)
                self.vf_dots = dots
                self.vf_part1 = start
                self.vf_part2 = minus
                self.vf_cross = cross
                self.spend(0, self._on(title), self._on(first), self._on(second), self._on(start))

                def take_away(cross=cross, dash=dash, second=second, note=note, whole=whole):
                    for dot in second:
                        dot.set_opacity(0.38)
                    cross.set_opacity(1)
                    dash.set_opacity(1)
                    return AnimationGroup(self._on(note), self._on(whole))

                self.spend(1, take_away())
                self.spend(2, self._on(minus), self._on(fact))
                return
            part1 = self._label(str(labels.get("part1_label") or ""), latin, cjk)
            part2 = self._label(str(labels.get("part2_label") or ""), latin, cjk)
            # The gap stays wider than a digit so 12 and 12 do not become 1212.
            parts = VGroup(part1, part2).arrange(RIGHT, buff=0.62)
            added = self._equation(labels.get("sum_tokens") or [], latin)
            doubled = bool(labels.get("double"))
            lines = [parts, added, fact]
            double = None
            if doubled:
                double = self._label(labels.get("double_label") or "", latin, cjk)
                lines.append(double)
            footer = VGroup(*lines).arrange(DOWN, buff=0.08)
            picture = VGroup(first, second, dash)
            self._seat(title, picture, footer)
            hidden = [title, part1, part2, added, fact, second, dash]
            if double is not None:
                hidden.append(double)
            self._hide(*hidden)
            self.add(title, picture, footer)
            self.vf_dots = dots
            self.vf_part1 = part1
            self.vf_part2 = part2
            self.spend(0, self._on(title), self._on(first), self._on(part1))
            show = [self._on(second), self._on(dash), self._on(part2), self._on(added)]
            if double is not None:
                show.append(self._on(double))
            self.spend(1, AnimationGroup(*show))
            self.spend(2, self._on(fact))

        def _neighbour(self, labels, latin, cjk, portrait):
            groups = int(labels.get("groups") or 2)
            more = int(labels.get("more") or 1)
            each = int(labels.get("each") or 2)
            counts = [each] * (groups + more)
            title = self._label(labels.get("title") or "", latin, cjk)
            radius = self._dot_radius(portrait)
            if len(counts) >= 7:
                radius = min(radius, 0.09 if portrait else 0.1)
            blocks = []
            dots = []
            for index, count in enumerate(counts):
                pad, tray_dots = self._tray(count, radius)
                if index >= groups:
                    for dot in tray_dots:
                        dot.set_fill(GOLD)
                blocks.append(VGroup(pad, *tray_dots))
                dots.extend(tray_dots)
            cols = len(blocks)
            if portrait and len(blocks) >= 4:
                cols = 2
            elif len(blocks) >= 7:
                cols = 4
            row = VGroup(*blocks)
            if cols >= len(blocks):
                row.arrange(RIGHT, buff=0.16)
            else:
                row.arrange_in_grid(rows=(len(blocks) + cols - 1) // cols, cols=cols, buff=0.14)
            fact = self._equation(labels.get("fact_tokens") or [], latin)
            bridge = self._equation(labels.get("bridge_tokens") or [], latin)
            nxt = self._equation(labels.get("next_tokens") or [], latin)
            added = self._label(labels.get("add_n") or "", latin, cjk)
            # Keep "Add 4" on its own line so it does not read as part of 24 + 4.
            footer = VGroup(fact, added, bridge, nxt).arrange(DOWN, buff=0.08)
            self._seat(title, row, footer)
            extra = blocks[groups:]
            self._hide(title, bridge, nxt, added, *extra)
            self.add(title, row, footer)
            self.vf_dots = dots
            self.vf_blocks = blocks
            self.spend(0, self._on(title), self._on(VGroup(*blocks[:groups])), self._on(fact))
            show = [self._on(block) for block in extra]
            show.extend([self._on(added), self._on(bridge)])
            self.spend(1, AnimationGroup(*show))
            self.spend(2, self._on(nxt))

        def _facts(self, labels, latin, cjk, portrait):
            groups = int(labels.get("groups") or 2)
            more = int(labels.get("more") or 0)
            each = int(labels.get("each") or 2)
            counts = [each] * (groups + more)
            title = self._label(labels.get("title") or "", latin, cjk)
            radius = self._dot_radius(portrait)
            if each >= 8:
                radius = min(radius, 0.09 if portrait else 0.11)
            blocks = []
            dots = []
            skip_labels = []
            skip_values = [int(n) for n in labels.get("next_skip") or []]
            for index, count in enumerate(counts):
                pad, tray_dots = self._tray(count, radius)
                blocks.append(VGroup(pad, *tray_dots))
                dots.extend(tray_dots)
                word = str(skip_values[index] if index < len(skip_values) else count * (index + 1))
                skip_labels.append(self._label(word, latin, cjk))
            cols = len(blocks)
            if portrait and len(blocks) >= 4:
                cols = 2
            row = VGroup(*blocks)
            if cols >= len(blocks):
                row.arrange(RIGHT, buff=0.16)
            else:
                row.arrange_in_grid(rows=(len(blocks) + cols - 1) // cols, cols=cols, buff=0.14)
            fact = self._equation(labels.get("fact_tokens") or [], latin)
            nxt = self._equation(labels.get("next_tokens") or [], latin)
            added = self._label(labels.get("add_group") or "", latin, cjk)
            # Skip labels stay in the footer so a scaled tray cannot shrink them.
            # A wide gap keeps 10 20 30 from reading as one number.
            skip_row = VGroup(*skip_labels).arrange(RIGHT, buff=0.42)
            footer = VGroup(skip_row, fact, nxt, added).arrange(DOWN, buff=0.08)
            self._seat(title, row, footer)
            self._hide(title, fact, nxt, added, *blocks, *skip_labels)
            self.add(title, row, footer)
            self.vf_dots = dots
            self.vf_blocks = blocks
            self.vf_skip = skip_labels
            first = list(zip(blocks[:groups], skip_labels[:groups]))
            extra = list(zip(blocks[groups:], skip_labels[groups:]))
            moves = [
                (lambda block=block, tag=tag: AnimationGroup(self._on(block), self._on(tag)))
                for block, tag in first
            ]
            marks = self.marks_for(0)
            if marks and len(marks) == len(moves):
                self.spend_marked(0, moves, marks, intro=self._on(title))
            else:
                self.spend_each(0, [self._on(title), *moves])
            self.spend(1, self._on(fact))
            show = [self._on(nxt), self._on(added)]
            for block, tag in extra:
                show.append(self._on(block))
                show.append(self._on(tag))
            self.spend(2, AnimationGroup(*show))

        def _array_fact(self, labels, latin, cjk, dots, title):
            """One array and one product. The swapped order stays on a later beat."""
            row_band = self._ring(VGroup(*dots))
            picture = VGroup(*dots, row_band)
            rows_label = self._label(labels.get("rows_label") or "", latin, cjk)
            in_row = self._label(labels.get("in_row") or "", latin, cjk)
            times = self._equation(labels.get("times_tokens") or [], latin)
            line = VGroup(rows_label, in_row).arrange(RIGHT, buff=0.2)
            footer = VGroup(line, times).arrange(DOWN, buff=0.1)
            self._seat(title, picture, footer)
            self._hide(title, rows_label, in_row, times)
            self.add(title, picture, footer)
            self.spend(0, self._on(title), self._on(VGroup(*dots)))

            def show_labels(row_band=row_band, rows_label=rows_label, in_row=in_row):
                row_band.set_stroke(opacity=1)
                row_band.set_fill(opacity=0)
                return AnimationGroup(self._on(rows_label), self._on(in_row))

            self.spend(1, show_labels())
            self.spend(2, self._on(times))

        def _array_story(self, labels, latin, cjk, dots, title):
            """The array, what each factor counts, both orders, and the unit."""
            groups_label = self._label(labels.get("groups_label") or "", latin, cjk)
            each_label = self._label(labels.get("each_label") or "", latin, cjk)
            times = self._equation(labels.get("times_tokens") or [], latin)
            swap = self._equation(labels.get("swap_tokens") or [], latin)
            unit = self._label(labels.get("unit_label") or "", latin, cjk)
            roles = VGroup(groups_label, each_label).arrange(DOWN, buff=0.06)
            orders = VGroup(times, swap).arrange(DOWN, buff=0.06)
            footer = VGroup(roles, orders, unit).arrange(DOWN, buff=0.08)
            picture = VGroup(*dots)
            self._seat(title, picture, footer)
            self._hide(title, groups_label, each_label, times, swap, unit)
            self.add(title, picture, footer)
            self.vf_part1 = groups_label
            self.vf_part2 = each_label
            self.spend(0, self._on(title), self._on(picture), self._on(groups_label), self._on(each_label))
            self.spend(1, self._on(times))
            self.spend(2, self._on(swap), self._on(unit))

        def _empty_tray(self, word, latin, cjk):
            label = self._label(word, latin, cjk)
            pad = RoundedRectangle(
                width=max(float(label.width) + 0.4, 1.15),
                height=max(float(label.height) + 0.46, 0.9),
                corner_radius=0.1,
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=WHITE,
                fill_opacity=1,
            )
            pad.set_z_index(1)
            # The fill sits above a default label, which would hide the word Empty.
            label.set_z_index(4)
            label.move_to(pad)
            return VGroup(pad, label), label

        def _block_row(self, blocks, portrait: bool):
            cols = len(blocks)
            if portrait and len(blocks) >= 4:
                cols = 2
            row = VGroup(*blocks)
            if cols >= len(blocks):
                row.arrange(RIGHT, buff=0.2)
            else:
                row.arrange_in_grid(
                    rows=(len(blocks) + cols - 1) // cols,
                    cols=cols,
                    buff=0.16,
                )
            return row

        def _zero(self, labels, latin, cjk, portrait):
            """n empty trays, or a clear empty stage when no trays are taken."""
            groups = int(labels.get("groups") or 0)
            action = str(labels.get("action") or "")
            title = self._label(labels.get("title") or "", latin, cjk)
            times = self._equation(labels.get("times_tokens") or [], latin)
            self.vf_trays = 0
            self.vf_dots = []
            if groups > 0:
                blocks = []
                words = []
                for _ in range(groups):
                    block, word = self._empty_tray(labels.get("empty") or "Empty", latin, cjk)
                    blocks.append(block)
                    words.append(word)
                row = self._block_row(blocks, portrait)
                self.vf_trays = groups
                self.vf_empty = words[0]
                if action == "contrast":
                    plus = self._equation(labels.get("plus_tokens") or [], latin)
                    note = self._label(labels.get("not_same") or "", latin, cjk)
                    plus_row = VGroup(plus, note).arrange(DOWN, buff=0.06)
                    footer = VGroup(times, plus_row).arrange(DOWN, buff=0.1)
                    self._seat(title, row, footer)
                    self._hide(title, times, plus, note)
                    self.add(title, row, footer)
                    self.spend(0, self._on(title), self._on(row))
                    self.spend(1, self._on(times))
                    self.spend(2, self._on(plus), self._on(note))
                    return
                groups_label = self._label(labels.get("groups_label") or "", latin, cjk)
                each_label = self._label(labels.get("each_label") or "", latin, cjk)
                footer = VGroup(groups_label, each_label, times).arrange(DOWN, buff=0.08)
                self._seat(title, row, footer)
                self._hide(title, groups_label, each_label, times)
                self.add(title, row, footer)
                self.spend(0, self._on(title), self._on(row), self._on(groups_label))
                self.spend(1, self._on(each_label))
                self.spend(2, self._on(times))
                return
            none = self._label(labels.get("none") or "", latin, cjk, scale=1.15)
            would = self._label(labels.get("would") or "", latin, cjk)
            picture = VGroup(none)
            footer = VGroup(would, times).arrange(DOWN, buff=0.1)
            self._seat(title, picture, footer)
            self._hide(title, none, would, times)
            self.add(title, picture, footer)
            self.vf_none = none
            self.spend(0, self._on(title), self._on(none))
            self.spend(1, self._on(would))
            self.spend(2, self._on(times))

        def _table_grid(self, cells, portrait: bool):
            n = len(cells)
            if portrait or n >= 4:
                return VGroup(*cells).arrange(DOWN, buff=0.16)
            # A wide gap keeps 6 × 7 from running into 7 × 6.
            return VGroup(*cells).arrange(RIGHT, buff=0.72)

        def _table(self, labels, latin, cjk, portrait):
            """A few fact cells: blank products, a swapped pair, or a short track."""
            title = self._label(labels.get("title") or "", latin, cjk)
            action = str(labels.get("action") or "track")
            raw = list(labels.get("cells") or [])
            cell_mobs = []
            for cell in raw:
                times = self._equation(cell.get("times") or [], latin)
                if cell.get("blank"):
                    height = _ordinal_label_height()
                    box = RoundedRectangle(
                        width=height * 1.7,
                        height=height * 0.72,
                        corner_radius=0.06,
                        stroke_color=NAVY,
                        stroke_width=3,
                        fill_color=WHITE,
                        fill_opacity=1,
                    )
                    product = box
                else:
                    product = self._equation(cell.get("product") or [], latin)
                cell_mobs.append(VGroup(times, product).arrange(DOWN, buff=0.06))
            grid = self._table_grid(cell_mobs, portrait)
            show_methods = bool(labels.get("methods"))
            methods = [
                self._label(word, latin, cjk, scale=0.92)
                for word in (labels.get("methods_labels") or [])
            ] if show_methods else []
            # Two explicit rows. arrange_in_grid can report a zero height, which
            # drops the marks line onto the words.
            if len(methods) == 4:
                method_row = VGroup(
                    VGroup(methods[0], methods[1]).arrange(RIGHT, buff=0.28),
                    VGroup(methods[2], methods[3]).arrange(RIGHT, buff=0.28),
                ).arrange(DOWN, buff=0.14)
            elif methods:
                method_row = VGroup(*methods).arrange(DOWN, buff=0.12)
            else:
                method_row = VGroup()
            marks = self._label(labels.get("same_marks") or "", latin, cjk, scale=0.92) if show_methods else None
            span = self._label(labels.get("range") or "", latin, cjk)
            sections = self._label(labels.get("sections") or "", latin, cjk)
            same = self._label(labels.get("same") or "", latin, cjk)
            if action == "blank":
                bits = [same, span]
                if show_methods and marks is not None:
                    bits.extend([method_row, marks])
                footer = VGroup(*bits).arrange(DOWN, buff=0.08)
                hidden = [title, grid, same, span]
                if show_methods and marks is not None:
                    hidden.extend([marks, *methods])
            elif action == "pairs":
                footer = VGroup(sections)
                hidden = [title, sections, *cell_mobs]
            else:
                bits = []
                if show_methods and marks is not None:
                    bits.extend([method_row, marks])
                footer = VGroup(*bits).arrange(DOWN, buff=0.16) if bits else VGroup()
                hidden = [title, *cell_mobs]
                if show_methods and marks is not None:
                    hidden.extend([marks, *methods])
            self._seat(title, grid, footer)
            self._hide(*hidden)
            self.add(title, grid, footer)
            self.vf_cells = cell_mobs
            if action == "blank":
                self.spend(0, self._on(title), self._on(grid))
                ring = self._ring(VGroup(*cell_mobs[:2])) if len(cell_mobs) >= 2 else self._ring(grid)
                self.add(ring)

                def show_pair(ring=ring, same=same):
                    ring.set_stroke(opacity=1)
                    ring.set_fill(opacity=0)
                    return same.animate.set_opacity(1)

                self.spend(1, show_pair())
                show = [self._on(span)]
                if labels.get("methods"):
                    show.extend(self._on(mob) for mob in (*methods, marks))
                self.spend(2, AnimationGroup(*show) if show else self._on(span))
                return
            if action == "pairs":
                first = cell_mobs[:2]
                second = cell_mobs[2:]
                self.spend(0, self._on(title), *[self._on(mob) for mob in first])
                self.spend(1, *[self._on(mob) for mob in second])
                self.spend(2, self._on(sections))
                return
            reveal = [self._on(title)]
            if cell_mobs:
                reveal.append(self._on(cell_mobs[0]))
            self.spend(0, *reveal)
            if len(cell_mobs) > 1:
                self.spend(1, self._on(cell_mobs[1]))
            else:
                self.spend(1, self._on(title))
            last = [self._on(cell_mobs[2])] if len(cell_mobs) > 2 else []
            if labels.get("methods"):
                last.extend(self._on(mob) for mob in (*methods, marks))
            self.spend(2, AnimationGroup(*last) if last else self._on(title))

    class MoneyChange(_Board):
        """Dollars and cents, with one dollar renamed as 100 cents."""

        def construct(self):
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            self.vf_part = str(labels.get("part") or "")
            self.vf_rows = []
            title = self._money_text(labels.get("title") or "", latin, cjk)
            rows = []
            for spec in labels.get("rows") or []:
                lines = []
                notes = []
                for line in spec.get("lines") or []:
                    built = self._money_amount(line, latin, cjk)
                    lines.append(built)
                    note = str(line.get("note") or "").strip()
                    if note:
                        notes.append(self._money_text(note, latin, cjk))
                block = VGroup(*lines, *notes)
                block.arrange(DOWN, buff=0.08, aligned_edge=LEFT)
                block.vf_lines = lines
                block.vf_notes = notes
                rows.append(block)
            if not rows:
                rows = [VGroup(self._money_text(" ", latin, cjk))]
            picture = VGroup(*rows)
            picture.arrange(DOWN, buff=0.16, aligned_edge=LEFT)
            self._money_seat(title, picture)
            self.add(title, picture)
            self.vf_title = title
            self.vf_picture = picture
            self.vf_rows = rows
            hidden = []
            for row in rows[1:]:
                row.set_opacity(0)
                hidden.append(row)
            self.spend(0, title.animate.set_opacity(1), rows[0].animate.set_opacity(1))
            if len(rows) > 1:
                self.spend(1, rows[1].animate.set_opacity(1))
            else:
                self.spend(1)
            if len(rows) > 2:
                self.spend(2, rows[2].animate.set_opacity(1))
            else:
                self.spend(2)

        def _money_text(self, text, latin, cjk):
            glyph = styled(str(text) if str(text).strip() else " ", latin, cjk, 48)
            target = _ordinal_label_height()
            if float(glyph.height) > 0:
                glyph.scale(target / float(glyph.height))
            return glyph

        def _money_gap(self, line) -> float:
            """English words take a real space. Chinese units stay close to the digits."""
            step = _ordinal_label_height()
            if str(line.get("unit_gap") or "") == "word":
                return step * 0.62
            return 0.08

        def _money_operator(self, sign, latin):
            """A minus or equals at the digit size. Do not stretch a thin bar up to the cap height."""
            step = _ordinal_label_height()
            mark = "−" if sign in {"-", "−", "–"} else sign
            glyph = Text(mark, font=latin, font_size=64, color=NAVY)
            digit = Text("0", font=latin, font_size=64, color=NAVY)
            equals = Text("=", font=latin, font_size=64, color=NAVY)
            if float(digit.height) > 0:
                scale = step / float(digit.height)
                glyph.scale(scale)
                equals.scale(scale)
            if mark == "−" and float(equals.width) > 0 and float(glyph.width) > 0:
                glyph.scale_to_fit_width(float(equals.width))
            return glyph

        def _money_amount(self, line, latin, cjk):
            """One line when it fits. Otherwise dollars, then cents, so the floor holds."""
            gap = self._money_gap(line)
            sign = str(line.get("sign") or "").strip()
            role = str(line.get("role") or "").strip()
            dollars = self._money_text(str(line.get("dollars") if line.get("dollars") is not None else ""), latin, cjk)
            cents = self._money_text(str(line.get("cents") if line.get("cents") is not None else ""), latin, cjk)
            unit_d = self._money_text(str(line.get("unit_d") or ""), latin, cjk)
            unit_c = self._money_text(str(line.get("unit_c") or ""), latin, cjk)
            cent_box = self._money_chip(cents, gold=bool(line.get("gold")))
            operator = sign in {"-", "−", "–", "=", "+"}

            def sign_mob():
                if operator:
                    return self._money_operator(sign, latin)
                return self._money_text(sign, latin, cjk)

            bits = []
            sign_piece = None
            if sign:
                sign_piece = sign_mob()
                bits.append(sign_piece)
            if role:
                bits.append(self._money_text(role, latin, cjk))
            bits.extend([dollars, unit_d, cent_box, unit_c])
            wide = VGroup(*bits)
            wide.arrange(RIGHT, buff=gap)
            left, right, _bot, _top = _safe_limits()
            max_w = (right - left) * 0.96
            if float(wide.width) <= max_w:
                row = wide
                row.vf_role = bits[0] if role or sign else None
            else:
                # A hop such as "+ 20 cents." is its own line. A bare − or = stays with the dollars.
                long_sign = bool(sign) and not operator
                index = 1 if sign else 0
                top_bits = []
                if sign and not long_sign:
                    top_bits.append(bits[0])
                if role:
                    top_bits.append(bits[index])
                    index += 1
                top_bits.extend(bits[index:index + 2])
                bottom_bits = bits[index + 2:]
                top = VGroup(*top_bits)
                top.arrange(RIGHT, buff=gap)
                bottom = VGroup(*bottom_bits)
                bottom.arrange(RIGHT, buff=gap)
                parts = []
                if long_sign:
                    parts.append(bits[0])
                parts.extend([top, bottom])
                row = VGroup(*parts)
                row.arrange(DOWN, buff=0.04, aligned_edge=LEFT)
                row.vf_role = top_bits[0] if role or (sign and not long_sign) else None
            row.vf_dollars = dollars
            row.vf_cents = cents
            row.vf_gold = bool(line.get("gold"))
            row.vf_gap = gap
            row.vf_sign = sign_piece if operator else None
            return row

        def _money_chip(self, glyph, gold: bool):
            if not gold:
                return glyph
            pad = RoundedRectangle(
                width=max(float(glyph.width) + 0.16, float(glyph.height) + 0.12),
                height=float(glyph.height) + 0.12,
                corner_radius=0.06,
                stroke_color=NAVY,
                stroke_width=2,
                fill_color=GOLD,
                fill_opacity=1,
            )
            glyph.move_to(pad)
            chip = VGroup(pad, glyph)
            chip.vf_cents = glyph
            return chip

        def _money_seat(self, title, picture):
            left, right, bot, top = _safe_limits()
            max_w = (right - left) * 0.96
            max_h = (top - bot) * 0.96
            title.move_to([(left + right) / 2, top - float(title.height) / 2, 0])
            picture.next_to(title, DOWN, buff=0.16)
            block = VGroup(title, picture)
            if float(block.width) > max_w > 0:
                block.scale(max_w / float(block.width))
            room = top - bot
            if float(block.height) > room > 0:
                block.scale(room / float(block.height))
            block.move_to([(left + right) / 2, (top + bot) / 2, 0])
            # The title leads. Keep it under the top edge after the fit.
            if float(title.get_top()[1]) > top:
                block.shift(DOWN * (float(title.get_top()[1]) - top))

    class ShareGroups(_Board):
        """Equal trays, or groups of a fixed size, with a leftover set aside.

        ``read`` is opt-in. With it omitted, this is the batch-9 drawing.
        """

        def construct(self):
            if str((self.vf_labels or {}).get("read") or "").strip():
                self._construct_read()
                return
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            mode = str(labels.get("mode") or "")
            part = str(labels.get("part") or "")
            self.vf_mode = mode
            self.vf_part = part
            total = int(labels.get("n") or 0)
            each = int(labels.get("each") or 0)
            groups = int(labels.get("groups") or 0)
            left = int(labels.get("left") or 0)
            portrait = int(getattr(config, "pixel_height", 0) or 0) > int(getattr(config, "pixel_width", 0) or 0)
            title = self._share_text(labels.get("title") or "", latin, cjk)
            radius = 0.11 if portrait else 0.14
            if mode == "share":
                picture = self._share_picture(total, groups, each, left, radius, portrait)
            else:
                picture = self._group_picture(total, groups, each, left, radius, portrait)
            footer_bits = []
            line_a = self._share_text(labels.get("line_a") or " ", latin, cjk)
            line_b = self._share_text(labels.get("line_b") or " ", latin, cjk)
            footer_bits.extend([line_a, line_b])
            aside_text = str(labels.get("aside") or "").strip()
            aside = None
            if aside_text:
                aside = self._share_text(aside_text, latin, cjk)
                footer_bits.append(aside)
            equation = None
            raw_eq = str(labels.get("equation") or "").strip()
            if raw_eq:
                equation = equation_line(raw_eq, latin)
                target = _ordinal_label_height()
                digit = next((glyph for glyph in equation if str(getattr(glyph, "text", "")).isdigit()), None)
                if digit is not None and float(digit.height) > 0:
                    equation.scale(target / float(digit.height))
                footer_bits.append(equation)
            footer = VGroup(*footer_bits)
            footer.arrange(DOWN, buff=0.06)
            self._share_seat(title, picture, footer)
            self.add(title, picture, footer)
            self.vf_title = title
            self.vf_picture = picture
            self.vf_footer = footer
            self.vf_equation = equation
            self.vf_aside = aside
            self.vf_line_a = line_a
            self.vf_line_b = line_b
            for mob in (line_a, line_b, aside, equation):
                if mob is not None:
                    mob.set_opacity(0)
            # Anchors were scaled with the picture. Read them after the seat.
            first = [
                self.vf_dots[index].animate.move_to(anchor.get_center())
                for index, anchor in self.vf_round
            ]
            second = [
                self.vf_dots[index].animate.move_to(anchor.get_center())
                for index, anchor in self.vf_rest
            ]
            second.extend(mob.animate.set_stroke(opacity=1) for mob in self.vf_late)
            if first:
                self.spend(0, *first)
            else:
                self.spend(0)
            if second:
                self.spend(1, *second)
            else:
                self.spend(1)
            reveal = [line_a.animate.set_opacity(1), line_b.animate.set_opacity(1)]
            if aside is not None:
                reveal.append(aside.animate.set_opacity(1))
            if equation is not None:
                reveal.append(equation.animate.set_opacity(1))
            self.spend(2, *reveal)

        def _share_text(self, text, latin, cjk):
            glyph = styled(str(text) if str(text).strip() else " ", latin, cjk, 48)
            target = _ordinal_label_height()
            if float(glyph.height) > 0:
                glyph.scale(target / float(glyph.height))
            return glyph

        def _share_seat(self, title, picture, footer):
            left, right, bot, top = _safe_limits()
            cx = (left + right) / 2
            max_w = (right - left) * 0.96
            for mob in (title, footer):
                if float(mob.width) > max_w > 0:
                    mob.scale(max_w / float(mob.width))
            title.move_to([cx, top - float(title.height) / 2 - 0.02, 0])
            footer.move_to([cx, bot + float(footer.height) / 2 + 0.02, 0])
            room_top = float(title.get_bottom()[1]) - 0.1
            room_bot = float(footer.get_top()[1]) + 0.1
            room_h = max(0.4, room_top - room_bot)
            if float(picture.height) > room_h > 0:
                picture.scale(room_h / float(picture.height))
            if float(picture.width) > max_w > 0:
                picture.scale(max_w / float(picture.width))
            picture.move_to([cx, (room_top + room_bot) / 2, 0])

        def _dot(self, radius):
            return counter(GREEN, radius)

        def _tray_box(self, width, height):
            box = RoundedRectangle(
                width=width,
                height=height,
                corner_radius=0.08,
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=WHITE,
                fill_opacity=1,
            )
            box.set_z_index(1)
            return box

        def _ring_at(self, points, radius, color=GOLD):
            xs = [point[0] for point in points]
            ys = [point[1] for point in points]
            pad = radius * 0.9
            rect = RoundedRectangle(
                width=max(xs) - min(xs) + radius * 2 + pad,
                height=max(ys) - min(ys) + radius * 2 + pad,
                corner_radius=0.08,
                stroke_color=color,
                stroke_width=4,
                fill_opacity=0,
            )
            rect.move_to([(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, 0])
            rect.set_z_index(4)
            return rect

        def _slots(self, count, radius):
            cols = 2 if count >= 4 else count
            if count == 3:
                cols = 3
            rows = (count + cols - 1) // cols
            gap = radius * 2.5
            spots = []
            for index in range(count):
                row, col = divmod(index, cols)
                spots.append([
                    (col - (cols - 1) / 2) * gap,
                    ((rows - 1) / 2 - row) * gap,
                    0,
                ])
            width = (cols - 1) * gap + radius * 2 + radius * 1.4
            height = (rows - 1) * gap + radius * 2 + radius * 1.4
            return spots, width, height

        def _pile(self, dots, radius, portrait):
            cols = 4 if portrait else 6
            if len(dots) < cols:
                cols = max(1, len(dots))
            rows = (len(dots) + cols - 1) // cols
            gap = radius * 2.6
            for index, dot in enumerate(dots):
                row, col = divmod(index, cols)
                dot.move_to([
                    (col - (cols - 1) / 2) * gap,
                    ((rows - 1) / 2 - row) * gap,
                    0,
                ])

        def _shift_pair(self, upper, lower, portrait):
            if portrait:
                lower.next_to(upper, DOWN, buff=0.2)
            else:
                lower.next_to(upper, RIGHT, buff=0.28)
            return VGroup(upper, lower)

        def _anchor(self):
            mark = Circle(radius=0.001, stroke_width=0, stroke_opacity=0, fill_opacity=0)
            return mark

        def _share_picture(self, total, trays, each, left, radius, portrait):
            """Empty trays, a pile, and anchors the counters move onto."""
            boxes = []
            homes = []
            inners = []
            for _tray in range(trays):
                spots, width, height = self._slots(each, radius)
                box = self._tray_box(width, height)
                marks = []
                for spot in spots:
                    mark = self._anchor()
                    mark.move_to(spot)
                    marks.append(mark)
                inners.append(VGroup(box, *marks))
                boxes.append(box)
                homes.extend(marks)
            tray_row = VGroup(*inners)
            if portrait and trays >= 4:
                tray_row.arrange_in_grid(rows=(trays + 1) // 2, cols=2, buff=0.14)
            else:
                tray_row.arrange(RIGHT, buff=0.16)
            loose_ring = None
            holder = None
            if left:
                spots, _, _ = self._slots(left, radius)
                marks = []
                for spot in spots:
                    mark = self._anchor()
                    mark.move_to(spot)
                    marks.append(mark)
                holder = VGroup(*marks)
                holder.next_to(tray_row, DOWN if portrait else RIGHT, buff=0.22)
                loose_ring = self._ring_at([mark.get_center() for mark in marks], radius, GOLD)
                loose_ring.set_stroke(opacity=0)
                homes.extend(marks)
            pile_marks = [self._anchor() for _ in range(total)]
            self._pile(pile_marks, radius, portrait)
            pile = VGroup(*pile_marks)
            pile.next_to(tray_row, UP if portrait else LEFT, buff=0.24)
            dots = [self._dot(radius) for _ in range(total)]
            for dot, mark in zip(dots, pile_marks):
                dot.move_to(mark)
            pieces = [tray_row, pile, *dots]
            if holder is not None:
                pieces.append(holder)
            if loose_ring is not None:
                pieces.append(loose_ring)
            picture = VGroup(*pieces)
            round_homes = [homes[index * each] for index in range(trays)]
            used = {id(mark) for mark in round_homes}
            rest_homes = [mark for mark in homes if id(mark) not in used]
            self.vf_dots = dots
            self.vf_trays = boxes
            self.vf_loose = dots[trays * each:]
            self.vf_rings = []
            self.vf_loose_box = loose_ring
            self.vf_late = [loose_ring] if loose_ring is not None else []
            self.vf_round = list(enumerate(round_homes))
            self.vf_rest = [(trays + index, mark) for index, mark in enumerate(rest_homes)]
            return picture

        def _group_picture(self, total, groups, size, left, radius, portrait, columns=None, loose_buff=None, cluster_buff=None):
            """A pile, then rings around full groups. Loose counters stay outside.

            The extra arguments are for an opt-in remainder picture. Omit them
            and the groups, the gaps, and the leftover stay on the batch-9 path.
            """
            homes = []
            clusters = []
            for _group in range(groups):
                spots, _, _ = self._slots(size, radius)
                marks = []
                for spot in spots:
                    mark = self._anchor()
                    mark.move_to(spot)
                    marks.append(mark)
                clusters.append(VGroup(*marks))
                homes.extend(marks)
            row = VGroup(*clusters)
            if columns is None:
                cols = 2 if (portrait or groups >= 4) and groups >= 4 else groups
            else:
                cols = max(1, min(int(columns), max(1, groups)))
            side = radius * (3.2 if cols >= groups else 2.4) if cluster_buff is None else float(cluster_buff)
            below = 0.22 if loose_buff is None else float(loose_buff)
            if cols >= groups:
                row.arrange(RIGHT, buff=side)
            else:
                row.arrange_in_grid(rows=(groups + cols - 1) // cols, cols=cols, buff=side)
            rings = []
            for cluster in clusters:
                ring = self._ring_at([mark.get_center() for mark in cluster], radius, GOLD)
                ring.set_stroke(opacity=0)
                rings.append(ring)
            holder = None
            if left:
                spots, _, _ = self._slots(left, radius)
                marks = []
                for spot in spots:
                    mark = self._anchor()
                    mark.move_to(spot)
                    marks.append(mark)
                holder = VGroup(*marks)
                holder.next_to(row, DOWN, buff=below)
                homes.extend(marks)
            pile_marks = [self._anchor() for _ in range(total)]
            self._pile(pile_marks, radius, portrait)
            pile = VGroup(*pile_marks)
            pile.next_to(row, UP, buff=0.22)
            dots = [self._dot(radius) for _ in range(total)]
            for dot, mark in zip(dots, pile_marks):
                dot.move_to(mark)
            pieces = [row, pile, *rings, *dots]
            if holder is not None:
                pieces.append(holder)
            picture = VGroup(*pieces)
            self.vf_dots = dots
            self.vf_trays = []
            self.vf_loose = dots[groups * size:]
            self.vf_rings = rings
            self.vf_loose_box = None
            self.vf_late = list(rings)
            self.vf_round = []
            self.vf_rest = list(enumerate(homes))
            return picture

        def _construct_read(self):
            """Opt-in division pictures. The batch-9 path does not call this."""
            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            motion = str(labels.get("motion") or "")
            portrait = int(getattr(config, "pixel_height", 0) or 0) > int(getattr(config, "pixel_width", 0) or 0)
            radius = 0.11 if portrait else 0.14
            total = int(labels.get("n") or 0)
            each = int(labels.get("each") or 0)
            groups = int(labels.get("groups") or 0)
            left = int(labels.get("left") or 0)
            left_lim, right_lim, _bot, _top = _safe_limits()
            max_w = (right_lim - left_lim) * 0.96
            title = self._read_block(str(labels.get("title") or " "), latin, cjk, max_w)
            footer, reveals = self._read_footer(labels, latin, cjk, max_w)
            if motion == "pair" and portrait:
                self._construct_pair_portrait(labels, radius, title, footer, reveals, max_w)
                return
            if motion == "share":
                picture = self._share_picture(total, groups, each, left, radius, portrait)
            elif motion in ("group", "check"):
                picture = self._read_groups(total, groups, each, left, radius, portrait)
            elif motion == "empty":
                picture = self._empty_share(int(labels.get("d") or 0), radius, portrait)
            elif motion == "none":
                picture = self._none_group(total, radius, portrait)
            elif motion == "ones":
                picture = self._ones_picture(total, radius, portrait)
            elif motion == "open":
                picture = self._open_picture(total, groups, each, left, radius, portrait)
            elif motion == "array":
                picture = self._array_picture(
                    int(labels.get("rows") or groups),
                    int(labels.get("cols") or each),
                    radius,
                    portrait,
                )
            elif motion == "pair":
                picture = self._pair_picture(labels, radius, portrait)
            elif motion == "seats":
                picture = self._seats_picture(total, int(labels.get("d") or 1), radius, portrait)
            else:
                picture = self._group_picture(max(total, 1), max(groups, 1), max(each, 1), left, radius, portrait)
            self._read_seat(title, picture, footer)
            self.add(title, picture, footer)
            self.vf_title = title
            self.vf_picture = picture
            self.vf_footer = footer
            self.vf_read = str(labels.get("read") or "")
            self.vf_motion = motion
            self.vf_reveals = reveals
            packs = self._read_motions(motion)
            for index in range(3):
                anims = list(packs[index])
                anims.extend(mob.animate.set_opacity(1) for mob in reveals[index])
                if anims:
                    self.spend(index, *anims)
                else:
                    self.spend(index)

        def _read_line(self, text, latin, cjk):
            """One label at the floor height.

            A Chinese line that also contains ÷, ×, or = keeps those signs in
            the latin font, so they stay the same weight as a digit.
            """
            raw = str(text).strip() or " "
            cjk_text = any("\u4e00" <= ch <= "\u9fff" for ch in raw)
            if not cjk_text or not any(ch in "÷×=+−" for ch in raw):
                return self._share_text(raw, latin, cjk)
            runs = []
            buf = []
            op_run = None

            def flush():
                nonlocal buf, op_run
                if not buf:
                    return
                piece = "".join(buf)
                if op_run:
                    glyph = Text(piece, font=latin, font_size=48, color=NAVY)
                else:
                    glyph = styled(piece, latin, cjk, 48)
                runs.append(glyph)
                buf = []

            for ch in raw:
                is_op = ch in "÷×=+−"
                if op_run is None:
                    op_run = is_op
                elif is_op != op_run:
                    flush()
                    op_run = is_op
                buf.append(ch)
            flush()
            row = VGroup(*runs)
            target = _ordinal_label_height()
            ops = set("÷×=+−")

            def _is_op(glyph):
                face = str(getattr(glyph, "text", "") or "")
                return bool(face) and set(face) <= ops

            digits = [glyph for glyph in runs if not _is_op(glyph)]
            base = None
            for glyph in digits:
                sample = str(getattr(glyph, "original_text", "") or glyph.text or "")
                if not any("\u4e00" <= ch <= "\u9fff" for ch in sample):
                    base = glyph
                    break
            if base is None and digits:
                base = digits[0]
            factor = target / float(base.height) if base is not None and float(base.height) > 0 else 1.0
            for glyph in runs:
                if _is_op(glyph):
                    glyph.scale(factor)
                elif float(glyph.height) > 0:
                    glyph.scale(target / float(glyph.height))
            row.arrange(RIGHT, buff=0.05)
            return row

        def _read_block(self, text, latin, cjk, max_w):
            """One label at the floor height.

            A remainder fact stays one line when it fits. If it must wrap, the
            quotient stays with the remainder, so the line does not end at `= 4`.
            """
            raw = str(text).strip() or " "
            line = self._read_line(raw, latin, cjk)
            if max_w <= 0 or float(line.width) <= max_w or " " not in raw:
                return line
            words = raw.split(" ")

            def stacked(cut):
                top = self._read_line(" ".join(words[:cut]), latin, cjk)
                bot = self._read_line(" ".join(words[cut:]), latin, cjk)
                if float(top.width) <= max_w and float(bot.width) <= max_w:
                    block = VGroup(top, bot)
                    block.arrange(DOWN, buff=0.06)
                    return block
                return None

            if "remainder" in words:
                index = words.index("remainder")
                tail = index - 1 if index > 0 else index
                if 0 < tail < len(words):
                    block = stacked(tail)
                    if block is not None:
                        return block
                    for cut in range(tail - 1, 0, -1):
                        block = stacked(cut)
                        if block is not None:
                            return block
                    top = self._read_line(" ".join(words[:tail]), latin, cjk)
                    bot = self._read_line(" ".join(words[tail:]), latin, cjk)
                    block = VGroup(top, bot)
                    block.arrange(DOWN, buff=0.06)
                    return block
            best = None
            mid = max(1, len(words) // 2)
            for cut in range(1, len(words)):
                top = self._read_line(" ".join(words[:cut]), latin, cjk)
                bot = self._read_line(" ".join(words[cut:]), latin, cjk)
                if float(top.width) <= max_w and float(bot.width) <= max_w:
                    if best is None or abs(cut - mid) < abs(best[0] - mid):
                        best = (cut, top, bot)
            if best is None:
                return line
            block = VGroup(best[1], best[2])
            block.arrange(DOWN, buff=0.06)
            return block

        def _read_footer(self, labels, latin, cjk, max_w):
            steps = list(labels.get("steps") or [[], [], []])
            while len(steps) < 3:
                steps.append([])
            reveals = []
            lines = []
            for step in steps[:3]:
                mobs = []
                for text in step:
                    mob = self._read_block(text, latin, cjk, max_w)
                    mobs.append(mob)
                    lines.append(mob)
                reveals.append(mobs)
            if not lines:
                lines = [self._share_text(" ", latin, cjk)]
            footer = VGroup(*lines)
            footer.arrange(DOWN, buff=0.05)
            for mob in lines:
                mob.set_opacity(0)
            return footer, reveals

        def _read_seat(self, title, picture, footer):
            """Seat the picture between the title and the footer. Do not shrink the words."""
            left, right, bot, top = _safe_limits()
            cx = (left + right) / 2
            max_w = (right - left) * 0.96
            title.move_to([cx, top - float(title.height) / 2 - 0.02, 0])
            footer.move_to([cx, bot + float(footer.height) / 2 + 0.02, 0])
            room_top = float(title.get_bottom()[1]) - 0.08
            room_bot = float(footer.get_top()[1]) + 0.08
            room_h = max(0.35, room_top - room_bot)
            if float(picture.height) > room_h > 0:
                picture.scale(room_h / float(picture.height))
            if float(picture.width) > max_w > 0:
                picture.scale(max_w / float(picture.width))
            picture.move_to([cx, (room_top + room_bot) / 2, 0])

        def _read_motions(self, motion):
            packs = [[], [], []]
            if motion == "share":
                packs[0] = [
                    self.vf_dots[index].animate.move_to(mark.get_center())
                    for index, mark in self.vf_round
                ]
                packs[1] = [
                    self.vf_dots[index].animate.move_to(mark.get_center())
                    for index, mark in self.vf_rest
                ]
                packs[1].extend(mob.animate.set_stroke(opacity=1) for mob in self.vf_late)
            elif motion == "group":
                packs[1] = [
                    self.vf_dots[index].animate.move_to(mark.get_center())
                    for index, mark in self.vf_rest
                ]
                packs[1].extend(mob.animate.set_stroke(opacity=1) for mob in self.vf_late)
            elif motion == "check":
                packs[0] = [
                    self.vf_dots[index].animate.move_to(mark.get_center())
                    for index, mark in self.vf_rest
                ]
                packs[0].extend(mob.animate.set_stroke(opacity=1) for mob in self.vf_late)
            elif motion == "ones":
                packs[0] = [
                    dot.animate.move_to(mark.get_center())
                    for dot, mark in zip(self.vf_dots, self.vf_ones_homes)
                ]
                packs[0].extend(ring.animate.set_stroke(opacity=1) for ring in self.vf_rings)
            elif motion == "open":
                size = int(self.vf_labels.get("each") or 0)
                held = int(self.vf_labels.get("open_groups") or 0)
                left = int(self.vf_labels.get("left") or 0)
                homes = [mark for _index, mark in self.vf_rest]
                early = held * size
                packs[0] = [
                    self.vf_dots[index].animate.move_to(homes[index].get_center())
                    for index in range(early)
                ]
                packs[0].extend(
                    self.vf_dots[early + index].animate.move_to(mark.get_center())
                    for index, mark in enumerate(self.vf_open_marks)
                )
                packs[0].extend(ring.animate.set_stroke(opacity=1) for ring in self.vf_rings[:held])
                packs[1] = [
                    self.vf_dots[early + index].animate.move_to(homes[early + index].get_center())
                    for index in range(size)
                ]
                packs[1].extend(
                    self.vf_dots[early + size + index].animate.move_to(homes[early + size + index].get_center())
                    for index in range(left)
                )
                if self.vf_rings:
                    packs[1].append(self.vf_rings[-1].animate.set_stroke(opacity=1))
            elif motion == "array":
                packs[0] = [
                    dot.animate.move_to(mark.get_center())
                    for dot, mark in zip(self.vf_dots, self.vf_array_homes)
                ]
                packs[1] = [ring.animate.set_stroke(opacity=1) for ring in self.vf_row_rings]
                packs[2] = [ring.animate.set_stroke(opacity=1) for ring in self.vf_col_rings]
            elif motion == "pair":
                packs[0] = [
                    dot.animate.move_to(mark.get_center())
                    for dot, mark in zip(self.vf_left_dots, self.vf_left_homes)
                ]
                packs[0].extend(ring.animate.set_stroke(opacity=1) for ring in self.vf_left_rings)
                packs[1] = [
                    dot.animate.move_to(mark.get_center())
                    for dot, mark in zip(self.vf_right_dots, self.vf_right_homes)
                ]
                packs[1].extend(ring.animate.set_stroke(opacity=1) for ring in self.vf_right_rings)
            elif motion == "seats":
                seated = len(self.vf_seat_homes)
                packs[0] = [
                    self.vf_dots[index].animate.move_to(self.vf_seat_homes[index].get_center())
                    for index in range(seated)
                ]
                packs[1] = [
                    self.vf_dots[seated + index].animate.move_to(mark.get_center())
                    for index, mark in enumerate(self.vf_stand)
                ]
                packs[2] = [self.vf_extra_box.animate.set_opacity(1)]
                packs[2].extend(
                    self.vf_dots[seated + index].animate.move_to(mark.get_center())
                    for index, mark in enumerate(self.vf_extra_homes)
                )
            return packs

        def _empty_share(self, trays, radius, portrait):
            boxes = [self._tray_box(radius * 5.2, radius * 4.2) for _ in range(max(0, trays))]
            row = VGroup(*boxes) if boxes else VGroup(self._anchor())
            if portrait and trays >= 4:
                row.arrange_in_grid(rows=(trays + 1) // 2, cols=2, buff=0.16)
            elif boxes:
                row.arrange(RIGHT, buff=0.16)
            self.vf_dots = []
            self.vf_trays = boxes
            self.vf_rings = []
            self.vf_loose = []
            self.vf_late = []
            self.vf_round = []
            self.vf_rest = []
            self.vf_loose_box = None
            return row

        def _none_group(self, total, radius, portrait):
            dots = [self._dot(radius) for _ in range(max(0, total))]
            if dots:
                self._pile(dots, radius, portrait)
            else:
                dots = []
            self.vf_dots = dots
            self.vf_trays = []
            self.vf_rings = []
            self.vf_loose = list(dots)
            self.vf_late = []
            self.vf_round = []
            self.vf_rest = []
            self.vf_loose_box = None
            return VGroup(*dots) if dots else VGroup(self._anchor())

        def _ones_picture(self, count, radius, portrait):
            cols = 3 if portrait else 4
            cols = max(1, min(cols, max(1, count)))
            rows = (count + cols - 1) // cols
            gap = radius * 4.6
            homes = []
            for index in range(count):
                row, col = divmod(index, cols)
                mark = self._anchor()
                mark.move_to([
                    (col - (cols - 1) / 2.0) * gap,
                    ((rows - 1) / 2.0 - row) * gap,
                    0,
                ])
                homes.append(mark)
            rings = []
            for mark in homes:
                ring = self._ring_at([mark.get_center()], radius, GOLD)
                ring.set_stroke(opacity=0)
                rings.append(ring)
            pile_marks = [self._anchor() for _ in range(count)]
            self._pile(pile_marks, radius, portrait)
            pile = VGroup(*pile_marks)
            grid = VGroup(*homes)
            pile.next_to(grid, UP, buff=0.2)
            dots = [self._dot(radius) for _ in range(count)]
            for dot, mark in zip(dots, pile_marks):
                dot.move_to(mark)
            self.vf_dots = dots
            self.vf_ones_homes = homes
            self.vf_rings = rings
            self.vf_trays = []
            self.vf_loose = []
            self.vf_late = []
            self.vf_round = []
            self.vf_rest = []
            self.vf_loose_box = None
            return VGroup(grid, pile, *rings, *dots)

        def _read_groups(self, total, groups, size, left, radius, portrait):
            """Named groups in one row on 16:9. The batch-9 picture is not this path."""
            columns = groups if groups <= 4 or not portrait else 2
            if portrait and groups >= 4:
                columns = 2
            return self._group_picture(
                total, groups, size, left, radius, portrait,
                columns=columns,
                loose_buff=radius * 6.2,
                cluster_buff=radius * 4.6,
            )

        def _open_picture(self, total, groups, size, left, radius, portrait):
            picture = self._read_groups(total, groups, size, left, radius, portrait)
            loose = left + size
            spots, _width, _height = self._slots(loose, radius)
            marks = []
            for spot in spots:
                mark = self._anchor()
                mark.move_to(spot)
                marks.append(mark)
            cluster = VGroup(*marks)
            cluster.next_to(picture, DOWN, buff=0.18)
            picture.add(cluster)
            self.vf_open_marks = marks
            return picture

        def _array_picture(self, rows, cols, radius, portrait):
            rows = max(1, int(rows))
            cols = max(1, int(cols))
            gap = radius * 2.8
            homes = []
            for row in range(rows):
                for col in range(cols):
                    mark = self._anchor()
                    mark.move_to([
                        (col - (cols - 1) / 2.0) * gap,
                        ((rows - 1) / 2.0 - row) * gap,
                        0,
                    ])
                    homes.append(mark)
            row_rings = []
            for row in range(rows):
                pts = homes[row * cols:(row + 1) * cols]
                ring = self._ring_at([mark.get_center() for mark in pts], radius, GOLD)
                ring.set_stroke(opacity=0)
                row_rings.append(ring)
            col_rings = []
            for col in range(cols):
                pts = [homes[row * cols + col] for row in range(rows)]
                ring = self._ring_at([mark.get_center() for mark in pts], radius, NAVY)
                ring.set_stroke(opacity=0)
                col_rings.append(ring)
            count = rows * cols
            pile_marks = [self._anchor() for _ in range(count)]
            self._pile(pile_marks, radius, portrait)
            pile = VGroup(*pile_marks)
            grid = VGroup(*homes)
            pile.next_to(grid, UP, buff=0.2)
            dots = [self._dot(radius) for _ in range(count)]
            for dot, mark in zip(dots, pile_marks):
                dot.move_to(mark)
            self.vf_dots = dots
            self.vf_array_homes = homes
            self.vf_row_rings = row_rings
            self.vf_col_rings = col_rings
            self.vf_rings = list(row_rings) + list(col_rings)
            self.vf_trays = []
            self.vf_loose = []
            self.vf_late = []
            self.vf_round = []
            self.vf_rest = []
            self.vf_loose_box = None
            return VGroup(grid, pile, *row_rings, *col_rings, *dots)

        def _mini_groups(self, total, size, radius, portrait):
            if total <= 0 or size <= 0:
                mark = self._anchor()
                return VGroup(mark), [], [], []
            quotient, remainder = divmod(total, size)
            homes = []
            rings = []
            row = None
            if quotient:
                clusters = []
                for _group in range(quotient):
                    spots, _width, _height = self._slots(size, radius)
                    marks = []
                    for spot in spots:
                        mark = self._anchor()
                        mark.move_to(spot)
                        marks.append(mark)
                    clusters.append(VGroup(*marks))
                    homes.extend(marks)
                row = VGroup(*clusters)
                cols = quotient
                if portrait and quotient >= 4:
                    cols = 2
                elif quotient >= 5:
                    cols = 4
                if cols >= quotient:
                    row.arrange(RIGHT, buff=radius * 3.4)
                else:
                    row.arrange_in_grid(rows=(quotient + cols - 1) // cols, cols=cols, buff=radius * 3.2)
                for cluster in clusters:
                    ring = self._ring_at([mark.get_center() for mark in cluster], radius, GOLD)
                    ring.set_stroke(opacity=0)
                    rings.append(ring)
            holder = None
            if remainder:
                spots, _width, _height = self._slots(remainder, radius)
                marks = []
                for spot in spots:
                    mark = self._anchor()
                    mark.move_to(spot)
                    marks.append(mark)
                holder = VGroup(*marks)
                if row is not None:
                    holder.next_to(row, DOWN, buff=0.16)
                homes.extend(marks)
            pile_marks = [self._anchor() for _ in range(total)]
            self._pile(pile_marks, radius, True)
            pile = VGroup(*pile_marks)
            anchor = row if row is not None else holder
            pile.next_to(anchor, UP, buff=0.16)
            dots = [self._dot(radius) for _ in range(total)]
            for dot, mark in zip(dots, pile_marks):
                dot.move_to(mark)
            pieces = []
            if row is not None:
                pieces.append(row)
                pieces.extend(rings)
            if holder is not None:
                pieces.append(holder)
            pieces.extend([pile, *dots])
            return VGroup(*pieces), dots, homes, rings

        def _pair_sides(self, labels, radius, portrait):
            total = int(labels.get("n") or 0)
            size = int(labels.get("d") or 1)
            other = labels.get("also") or [0, 1]
            left, ldots, lhomes, lrings = self._mini_groups(total, size, radius, portrait)
            right, rdots, rhomes, rrings = self._mini_groups(int(other[0]), int(other[1]), radius, portrait)
            self.vf_left_dots = ldots
            self.vf_left_homes = lhomes
            self.vf_left_rings = lrings
            self.vf_right_dots = rdots
            self.vf_right_homes = rhomes
            self.vf_right_rings = rrings
            self.vf_dots = list(ldots) + list(rdots)
            self.vf_rings = list(lrings) + list(rrings)
            self.vf_trays = []
            self.vf_loose = []
            self.vf_late = []
            self.vf_round = []
            self.vf_rest = []
            self.vf_loose_box = None
            return left, right

        def _pair_picture(self, labels, radius, portrait):
            """16:9 keeps the two questions side by side. 9:16 is seated apart."""
            left, right = self._pair_sides(labels, radius, portrait)
            right.next_to(left, RIGHT, buff=1.15)
            return VGroup(left, right)

        def _reserve_homes(self, group, homes, radius):
            for mark in homes:
                pin = Circle(radius=radius, color=CREAM, stroke_width=0, fill_opacity=0)
                pin.set_stroke(opacity=0)
                pin.move_to(mark.get_center())
                group.add(pin)

        def _fit_slot(self, mob, slot_h, max_w):
            if slot_h > 0 and float(mob.height) > slot_h:
                mob.scale(slot_h / float(mob.height))
            if max_w > 0 and float(mob.width) > max_w:
                mob.scale(max_w / float(mob.width))

        def _construct_pair_portrait(self, labels, radius, title, footer, reveals, max_w):
            """Each question gets its own picture and fact, with a divider between them.

            The two loose counters must not read as a remainder of the first question.
            Facts stay at the label floor; only the pictures scale.
            """
            left, right = self._pair_sides(labels, radius, True)
            # Homes are empty anchors. Without a pin, the box stops at the pile
            # and the counters land on the fact underneath.
            self._reserve_homes(left, self.vf_left_homes, radius)
            self._reserve_homes(right, self.vf_right_homes, radius)
            left_lim, _right_lim, bot, top = _safe_limits()
            cx = (left_lim + _right_lim) / 2
            title.move_to([cx, top - float(title.height) / 2 - 0.02, 0])
            fact_a = reveals[0][0]
            fact_b = reveals[1][0]
            note = reveals[2][0]
            half = max_w * 0.31
            rule = Line([-half, 0, 0], [half, 0, 0], color=NAVY, stroke_width=8)
            gap = 0.18
            pieces_h = (
                float(fact_a.height) + float(fact_b.height) + float(note.height)
                + float(rule.height) + gap * 5
            )
            room_top = float(title.get_bottom()[1]) - gap
            room_bot = bot + 0.04
            room = max(0.8, room_top - room_bot - pieces_h)
            self._fit_slot(left, room * 0.62, max_w)
            self._fit_slot(right, room * 0.38, max_w)
            y = room_top

            def drop(mob):
                nonlocal y
                mob.move_to([cx, y - float(mob.height) / 2, 0])
                y = float(mob.get_bottom()[1]) - gap

            drop(left)
            drop(fact_a)
            drop(rule)
            drop(right)
            drop(fact_b)
            drop(note)
            picture = VGroup(left, right, rule)
            self.add(title, picture, footer)
            self.vf_title = title
            self.vf_picture = picture
            self.vf_footer = footer
            self.vf_divider = rule
            self.vf_read = str(labels.get("read") or "")
            self.vf_motion = "pair"
            self.vf_reveals = reveals
            packs = self._read_motions("pair")
            for index in range(3):
                anims = list(packs[index])
                anims.extend(mob.animate.set_opacity(1) for mob in reveals[index])
                if anims:
                    self.spend(index, *anims)
                else:
                    self.spend(index)

        def _seats_picture(self, total, size, radius, portrait):
            quotient, remainder = divmod(int(total), int(size))
            tables = []
            homes = []
            boxes = []
            for _table in range(quotient):
                spots, width, height = self._slots(size, radius)
                box = self._tray_box(width, height)
                marks = []
                for spot in spots:
                    mark = self._anchor()
                    mark.move_to(spot)
                    marks.append(mark)
                tables.append(VGroup(box, *marks))
                boxes.append(box)
                homes.extend(marks)
            row = VGroup(*tables) if tables else VGroup(self._anchor())
            if portrait and quotient >= 3:
                row.arrange_in_grid(rows=2, cols=2, buff=0.14)
            elif tables:
                row.arrange(RIGHT, buff=0.16)
            spots, width, height = self._slots(max(1, remainder), radius)
            extra_box = self._tray_box(width, height)
            extra_box.set_opacity(0)
            extra_marks = []
            stand = []
            for spot in spots[:remainder]:
                mark = self._anchor()
                mark.move_to(spot)
                extra_marks.append(mark)
                aside = self._anchor()
                aside.move_to(spot)
                stand.append(aside)
            extra = VGroup(extra_box, *extra_marks)
            stand_g = VGroup(*stand) if stand else VGroup(self._anchor())
            if stand:
                stand_g.arrange(RIGHT, buff=radius * 2.4)
            stand_g.next_to(row, DOWN, buff=0.28)
            if portrait:
                extra.next_to(stand_g, DOWN, buff=0.24)
            else:
                extra.next_to(row, RIGHT, buff=0.46)
            pile_marks = [self._anchor() for _ in range(total)]
            self._pile(pile_marks, radius, portrait)
            pile = VGroup(*pile_marks)
            pile.next_to(row, UP, buff=0.18)
            dots = [self._dot(radius) for _ in range(total)]
            for dot, mark in zip(dots, pile_marks):
                dot.move_to(mark)
            self.vf_dots = dots
            self.vf_trays = boxes
            self.vf_seat_homes = homes
            self.vf_stand = stand
            self.vf_extra_homes = extra_marks
            self.vf_extra_box = extra_box
            self.vf_rings = []
            self.vf_loose = dots[quotient * size:]
            self.vf_late = []
            self.vf_round = []
            self.vf_rest = []
            self.vf_loose_box = None
            return VGroup(row, extra, stand_g, pile, *dots)

    class SolidFaces(_Board):
        """Right solids, marked faces, and a paper trace. Three spoken lines."""

        def construct(self):
            from faces_draw import faces_board

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            title = _shape_title(labels.get("title") or "", latin, cjk)

            def write(text, size=48, latin=latin, cjk=cjk):
                return styled(str(text) if str(text).strip() else " ", latin, cjk, size)

            picture = faces_board(labels, write, portrait, _ordinal_label_height())
            _place_shape(self, title, picture, grow=True)
            for mob in picture.vf_mid:
                mob.set_opacity(0)
            for mob in picture.vf_later:
                mob.set_opacity(0)
            self.vf_cards = picture.vf_cards
            self.vf_tags = picture.vf_tags
            self.vf_solids = picture.vf_solids
            self.vf_outlines = picture.vf_outlines
            self.vf_divider = picture.vf_divider
            self.vf_turn = float(getattr(picture, "vf_turn", 0) or 0)
            self.spend(0)
            step = [mob.animate.set_opacity(1) for mob in picture.vf_mid]
            step += [mob.animate.set_opacity(0) for mob in picture.vf_hide]
            if step:
                self.spend(1, *step)
            else:
                self.spend(1)
            later = [mob.animate.set_opacity(1) for mob in picture.vf_later]
            if later:
                self.spend(2, *later)
            else:
                self.spend(2)

    class ShapePerp(_Board):
        """Perpendicular lines, or the set square through a point. Three spoken lines."""

        def construct(self):
            from perp_draw import construct_picture, cross_picture

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)
            mode = str(labels.get("mode") or "cross")

            def write(text, size=48, latin=latin, cjk=cjk):
                return styled(str(text), latin, cjk, size)

            if mode == "cross":
                picture = cross_picture(float(labels.get("turn") or 0), bool(labels.get("reference")))
            else:
                picture = construct_picture(mode == "off", write, _ordinal_label_height())
            _play_geometry(self, title, picture)
            _keep_geometry(self, picture)

    class ShapeDistance(_Board):
        """Connections from a point to a line. Three spoken lines."""

        def construct(self):
            from perp_draw import distance_picture

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)

            def write(text, size=48, latin=latin, cjk=cjk):
                return styled(str(text), latin, cjk, size)

            picture = distance_picture(labels, write, _ordinal_label_height())
            _play_geometry(self, title, picture)
            _keep_geometry(self, picture)

    def _play_face(board, title, picture):
        """The facing arrow quarter-turns. Compass labels stay where they are."""
        import math

        _place_shape(board, title, picture, grow=True)
        arrow = picture.vf_facing
        hub = picture.vf_hub

        def about():
            return hub.get_center()

        board.spend(0, arrow.animate.rotate(-math.pi / 2, about_point=about()))

        def hide():
            return arrow.animate.set_opacity(0)

        def show_south():
            # The second example starts facing south, not one more step on
            # from east. Hide the arrow, sit it on south, then show it.
            current = (int(picture.vf_face_dir) + 1) % 4
            south = (2 + int(picture.vf_rose_turn)) % 4
            delta = (south - current) % 4
            if delta:
                arrow.rotate(-math.pi / 2 * delta, about_point=about())
            return arrow.animate.set_opacity(1)

        def to_west():
            return arrow.animate.rotate(-math.pi / 2, about_point=about())

        board.spend_each(1, [hide, show_south, to_west])
        board.spend(2)

    def _play_route(board, title, picture):
        """Reveal each leg on its own spoken line. North on the page stays up."""
        steps = list(getattr(picture, "vf_route_steps", None) or [[], [], []])
        while len(steps) < 3:
            steps.append([])
        for group in steps:
            for mob in group:
                mob.set_opacity(0)
        _place_shape(board, title, picture, grow=True)
        gold = getattr(picture, "vf_route_gold", None)
        for index, group in enumerate(steps):
            anims = [mob.animate.set_opacity(1) for mob in group]
            if gold is not None and int(gold[0]) == index:
                anims.append(gold[1].animate.set_color(GOLD))
            if anims:
                board.spend(index, *anims)
            else:
                board.spend(index)

    class ShapeCompass(_Board):
        """A four-direction rose, a map with an N arrow, or a short route.

        Facing, the start ring, and the route are opt-in. Leaving those
        fields off keeps the earlier rose and map.
        """

        def construct(self):
            from compass_draw import face_picture, map_picture, rose_picture, route_picture

            labels = self.vf_labels
            latin, cjk = self.vf_fonts
            title = _shape_title(labels.get("title") or "", latin, cjk)

            def write(text, size=48, latin=latin, cjk=cjk):
                return styled(str(text), latin, cjk, size)

            floor = _ordinal_label_height()
            mode = str(labels.get("mode") or "rose")
            part = str(labels.get("part") or "")
            if mode == "map":
                picture = map_picture(labels, write, floor)
                _play_geometry(self, title, picture)
            elif mode == "route":
                picture = route_picture(labels, write, floor)
                _play_route(self, title, picture)
            elif part == "face":
                picture = face_picture(labels, write, floor)
                _play_face(self, title, picture)
            else:
                picture = rose_picture(labels, write, floor)
                _play_geometry(self, title, picture)
            _keep_geometry(self, picture)

    def equation_line(raw: str, latin: str):
        tokens = [piece for piece in str(raw).split(" ") if piece]
        return equation(tokens, latin, 48)

    _scene_types._cache = {
        "one_ten": OneTen,
        "ten_and_ones": TenAndOnes,
        "make_ten": MakeTen,
        "count_objects": CountObjects,
        "number_track": NumberTrack,
        "ordinal_row": OrdinalRow,
        "pair_counters": PairCounters,
        "part_whole": PartWhole,
        "number_blocks": NumberBlocks,
        "estimate_group": EstimateGroup,
        "row_match": RowMatch,
        "place_sum": PlaceSum,
        "column_calc": ColumnCalc,
        "equal_groups": EqualGroups,
        "share_groups": ShareGroups,
        "shape_line": ShapeLine,
        "shape_angle": ShapeAngle,
        "flat_shape": FlatShape,
        "shape_join": ShapeJoin,
        "solid_shape": SolidShape,
        "solid_faces": SolidFaces,
        "object_place": ObjectPlace,
        "measure_line": MeasureLine,
        "coin_row": CoinRow,
        "money_change": MoneyChange,
        "note_value": NoteValue,
        "day_time": DayTime,
        "pictogram": Pictogram,
        "shape_perp": ShapePerp,
        "shape_distance": ShapeDistance,
        "shape_compass": ShapeCompass,
        "lesson_hook": LessonHook,
        "lesson_takeaway": LessonTakeaway,
    }
    return _scene_types._cache


def _direction_takeaway_cue(picture, write, lang: str):
    """A small perpendicular, distance, rose, or map cue. Unknown kinds error."""
    kind = picture[0]
    if kind == "cross":
        from perp_draw import cross_cue

        return cross_cue(int(picture[1]), bool(picture[2]))
    if kind == "construct":
        from perp_draw import _cue_still, construct_picture

        return _cue_still(construct_picture(bool(picture[1]), write, 0.22))
    if kind == "constructs":
        from perp_draw import construct_pair

        return construct_pair(write, 0.22)
    if kind == "distance":
        from perp_draw import distance_cue

        return distance_cue(int(picture[1]), int(picture[2]), bool(picture[3]), write, 0.2)
    if kind == "rose":
        from compass_draw import rose_cue

        names = {
            "zh": ["北", "东", "南", "西"],
            "zh_hk": ["北", "東", "南", "西"],
        }.get(lang, ["North", "East", "South", "West"])
        return rose_cue(int(picture[1]), write, 0.2, names)
    if kind == "map":
        from compass_draw import map_cue

        reverse = bool(picture[3]) if len(picture) > 3 else False
        start = len(picture) > 4 and picture[4] == "start"
        return map_cue(int(picture[1]), int(picture[2]), write, 0.2, reverse, start)
    if kind == "face":
        from compass_draw import face_cue

        names = {
            "zh": ["北", "东", "南", "西"],
            "zh_hk": ["北", "東", "南", "西"],
        }.get(lang, ["North", "East", "South", "West"])
        return face_cue(int(picture[1]), int(picture[2]), write, 0.2, names)
    if kind == "route":
        from compass_draw import route_cue

        return route_cue(str(picture[1]), write, 0.2)
    raise ValueError(f"takeaway cue fell back to the default: {picture!r}")



def _write_caption_overlay(text: str, dest: Path, frame: tuple[int, int]) -> Path:
    w, h = int(frame[0]), int(frame[1])
    if (w, h) == (1920, 1080):
        from mux import _caption_card

        return _caption_card(text, dest)
    from PIL import Image, ImageDraw

    from mux import CAPTION_PAD_X, CAPTION_VERTICAL_PAD
    from slides import draw_mixed, mixed_length

    portrait = h > w
    size = 42 if portrait or h >= 720 else max(18, int(42 * h / 1080))
    if portrait:
        pill_max = int(w * 0.86)
        bottom = max(36, int(h * 0.03))
    else:
        pill_max = min(int(1180 * w / 1920), int(w * 0.86))
        bottom = max(12, int(28 * h / 1080))
    pad_x, pad_y = CAPTION_PAD_X, CAPTION_VERTICAL_PAD
    max_w = max(80, pill_max - 2 * pad_x)
    raw = (text or "").strip() or " "
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()] or [" "]
    probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    while size > 16 and any(mixed_length(probe, ln, size) > max_w for ln in lines):
        size -= 2
    line_h = max(22, int(size * 1.28))
    text_w = max(mixed_length(probe, ln, size) for ln in lines)
    pill_w = int(min(pill_max, max(160, text_w + 2 * pad_x)))
    pill_h = int(2 * pad_y + line_h * len(lines))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    x0 = (w - pill_w) // 2
    y0 = h - pill_h - bottom
    draw.rounded_rectangle([x0, y0, x0 + pill_w, y0 + pill_h], radius=18, fill=(16, 15, 10, 184))
    y = y0 + pad_y
    for ln in lines:
        tw = mixed_length(draw, ln, size)
        draw_mixed(draw, (x0 + (pill_w - tw) / 2, y), ln, size, (255, 255, 255, 255), False)
        y += line_h
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest)
    return dest


def _mux(video, audio, pages, holds, dest, frame, fps, total, progress_bar: bool) -> None:
    from ff import atomic_replace, check_call
    from mux import CLIP_A, clip_v_args

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    w, h = int(frame[0]), int(frame[1])
    overlay_dir = dest.parent / f".cap-{dest.stem}"
    if overlay_dir.exists():
        shutil.rmtree(overlay_dir, ignore_errors=True)
    overlay_dir.mkdir(parents=True, exist_ok=True)
    overlays: list[Path] = []
    spans: list[tuple[float, float]] = []
    t = 0.0
    for i, (page, hold) in enumerate(zip(pages, holds)):
        hold = max(float(hold), 0.0)
        start, end = t, t + hold
        t = end
        if hold <= 0:
            continue
        png = overlay_dir / f"{i:02d}.png"
        _write_caption_overlay(page, png, (w, h))
        overlays.append(png)
        spans.append((start, end))
    cmd: list[str] = ["-y", "-i", str(video), "-i", str(audio)]
    for png in overlays:
        cmd += ["-loop", "1", "-i", str(png)]
    pad = max(total, 0.05) + 1.0
    parts = [
        f"[0:v]scale={w}:{h}:flags=bicubic,fps={int(fps)},setsar=1,format=yuv420p,"
        f"tpad=stop_mode=clone:stop_duration={pad:.3f}[base]"
    ]
    current = "base"
    for i, (start, end) in enumerate(spans):
        parts.append(f"[{i + 2}:v]format=rgba[ov{i}]")
        nxt = f"c{i}"
        parts.append(
            f"[{current}][ov{i}]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'[{nxt}]"
        )
        current = nxt
    if progress_bar and total > 0:
        parts.append(f"color=c=0xC4A35A@0.28:s={w}x8:d={total + 1:.3f},format=rgba[rail]")
        parts.append(f"color=c=0xC4A35A:s={w}x8:d={total + 1:.3f},format=rgba[gold]")
        parts.append(f"[{current}][rail]overlay=0:0[vrail]")
        parts.append(f"[vrail][gold]overlay=x='-{w}+{w}*t/{total:.3f}':y=0[vout]")
        vout = "vout"
    else:
        parts.append(f"[{current}]format=yuv420p[vout]")
        vout = "vout"
    tmp = dest.with_suffix(".tmp.mp4")
    cmd += [
        "-filter_complex",
        ";".join(parts),
        "-map",
        f"[{vout}]",
        "-map",
        "1:a:0",
        "-af",
        f"aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur={total:.3f}",
        *clip_v_args(),
        *CLIP_A,
        "-t",
        f"{total:.3f}",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    try:
        check_call(cmd, timeout=300)
    finally:
        shutil.rmtree(overlay_dir, ignore_errors=True)
    atomic_replace(tmp, dest)

