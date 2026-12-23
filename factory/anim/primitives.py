"""Shared Manim helpers. Importing this module does not import Manim."""

from __future__ import annotations

from functools import wraps
from typing import Any, TYPE_CHECKING

from scene_registry import ordinal_visits

from .manim_bind import bind_manim
from .spec import CREAM, GOLD, GREEN, NAVY, WHITE

if TYPE_CHECKING:
    from manim import (
        DOWN,
        LEFT,
        RIGHT,
        UP,
        AnimationGroup,
        LaggedStart,
        Circle,
        Line,
        RoundedRectangle,
        Scene,
        Star,
        SurroundingRectangle,
        Text,
        VGroup,
        config,
    )

_MANIM_NAMES = (
    "DOWN",
    "LEFT",
    "RIGHT",
    "UP",
    "Animation",
    "AnimationGroup",
    "LaggedStart",
    "Circle",
    "Line",
    "RoundedRectangle",
    "Scene",
    "Star",
    "SurroundingRectangle",
    "Text",
    "VGroup",
    "config",
)


def _bind_manim() -> None:
    bind_manim(globals(), _MANIM_NAMES)


def _needs_manim(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        _bind_manim()
        return fn(*args, **kwargs)

    return wrapped


@_needs_manim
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


@_needs_manim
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


@_needs_manim
def _seat_count_label(glyph, x: float, centre_y: float):
    """Put the ink centre on a fixed line. The line comes from a reference glyph."""
    glyph.move_to([x, centre_y, 0])


@_needs_manim
def font_for(text: str, latin: str, cjk: str) -> str:
    if any("\u4e00" <= ch <= "\u9fff" for ch in text or ""):
        return cjk
    return latin


@_needs_manim
def styled(text: str, latin: str, cjk: str, size: int):
    return Text(text or " ", font=font_for(text, latin, cjk), font_size=size, color=NAVY)


@_needs_manim
def counter(color: str, radius: float = 0.28):
    from manim import Circle

    dot = Circle(radius=radius, stroke_color=NAVY, stroke_width=2.5, fill_color=color, fill_opacity=1)
    dot.set_z_index(2)
    return dot


@_needs_manim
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


@_needs_manim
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


@_needs_manim
def _pair_columns(slots: int, portrait: bool) -> int:
    slots = max(1, int(slots))
    if portrait:
        return min(3, slots)
    return min(5, slots)


@_needs_manim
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


@_needs_manim
def _part_columns(count: int, portrait: bool) -> int:
    count = max(1, int(count))
    # Five beside two (7 = 5 + 2) stays on one row in both aspects.
    # A longer part, such as eight, may wrap in portrait.
    if portrait and count > 5:
        return min(4, count)
    return count


@_needs_manim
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


@_needs_manim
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
        made: list[Any] = []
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



_BOARD_CLS = None


def _board_class():
    global _BOARD_CLS
    if _BOARD_CLS is not None:
        return _BOARD_CLS
    _bind_manim()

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
    _BOARD_CLS = _Board
    return _Board


@_needs_manim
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


@_needs_manim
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


@_needs_manim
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


@_needs_manim
def _span_x(*mobs) -> float:
    left = min(float(m.get_left()[0]) for m in mobs)
    right = max(float(m.get_right()[0]) for m in mobs)
    return (left + right) / 2


@_needs_manim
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


@_needs_manim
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


@_needs_manim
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


@_needs_manim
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


@_needs_manim
def _shape_title(text, latin, cjk):
    title = styled(str(text or " "), latin, cjk, 54)
    floor = _ordinal_label_height()
    if float(title.height) > 0 and float(title.height) < floor:
        title.scale(floor / float(title.height))
    return title


@_needs_manim
def _shape_name(text, latin, cjk):
    label = styled(str(text or " "), latin, cjk, 48)
    floor = _ordinal_label_height()
    if float(label.height) > 0 and float(label.height) < floor:
        label.scale(floor / float(label.height))
    return label


@_needs_manim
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


@_needs_manim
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


@_needs_manim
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


@_needs_manim
def _clamp_in_room(body, left, right, bot, top):
    """Keep a placed picture inside the caption-safe teaching box.

    Shift first. Scale only when the picture is still larger than the box,
    so a 16:9 picture that already fits stays the same size.
    """
    if float(body.width) <= 0 or float(body.height) <= 0:
        return
    box_w = right - left
    box_h = top - bot
    factor = 1.0
    if float(body.width) > box_w > 0:
        factor = min(factor, box_w / float(body.width))
    if float(body.height) > box_h > 0:
        factor = min(factor, box_h / float(body.height))
    if factor < 0.999:
        body.scale(factor)
        body.move_to([(left + right) / 2.0, (bot + top) / 2.0, 0])
    if float(body.get_left()[0]) < left:
        body.shift(RIGHT * (left - float(body.get_left()[0])))
    if float(body.get_right()[0]) > right:
        body.shift(LEFT * (float(body.get_right()[0]) - right))
    if float(body.get_bottom()[1]) < bot:
        body.shift(UP * (bot - float(body.get_bottom()[1])))
    if float(body.get_top()[1]) > top:
        body.shift(DOWN * (float(body.get_top()[1]) - top))


@_needs_manim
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
    # Locked pictures skip the grow/scale above. A turn or a tray ring can
    # still sit a little past the caption line, so clamp every picture.
    _clamp_in_room(body, left, right, bot, room_top)
    board.add(title, body)
    board.vf_title = title
    return title, body


@_needs_manim
def _orbit_point(point, pivot, theta: float):
    import math

    import numpy as np

    rel = np.array(point, dtype=float) - np.array(pivot, dtype=float)
    c, s = math.cos(theta), math.sin(theta)
    turned = np.array([rel[0] * c - rel[1] * s, rel[0] * s + rel[1] * c, 0.0])
    return np.array(pivot, dtype=float) + turned


@_needs_manim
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


@_needs_manim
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


@_needs_manim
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


@_needs_manim
def _stroke_anims(picture, step: int):
    """Show a stroke without turning its fill on. Empty unless opted in."""
    anims = []
    for item in list(getattr(picture, "vf_stroke_in", []) or []):
        when, mob = item
        if int(when) != int(step):
            continue
        anims.append(mob.animate.set_stroke(opacity=1))
    return anims


@_needs_manim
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


@_needs_manim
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


@_needs_manim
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


@_needs_manim
def _keep_ring_visits_in_box(picture):
    """Shift a money picture so the walking ring stays caption-safe.

    ``_place_shape`` fits the ring on its first token. Later visits can sit
    lower, and the ring around that token can cross the caption line.
    """
    ring = getattr(picture, "vf_ring", None)
    if ring is None or float(getattr(ring, "height", 0) or 0) <= 0:
        return
    left, right, bot, top = _safe_limits()
    home = ring.get_center().copy()
    min_l = float(picture.get_left()[0])
    max_r = float(picture.get_right()[0])
    min_b = float(picture.get_bottom()[1])
    max_t = float(picture.get_top()[1])
    visits = []
    for key in ("vf_visit", "vf_visit_next", "vf_visit_last"):
        visits.extend(item for item in (getattr(picture, key, None) or []) if item is not None)
    for item in visits:
        ring.move_to(item)
        min_l = min(min_l, float(ring.get_left()[0]))
        max_r = max(max_r, float(ring.get_right()[0]))
        min_b = min(min_b, float(ring.get_bottom()[1]))
        max_t = max(max_t, float(ring.get_top()[1]))
    settle = getattr(picture, "vf_ring_settle", None)
    if settle is not None:
        min_l = min(min_l, float(settle.get_left()[0]))
        max_r = max(max_r, float(settle.get_right()[0]))
        min_b = min(min_b, float(settle.get_bottom()[1]))
        max_t = max(max_t, float(settle.get_top()[1]))
    ring.move_to(home)
    dx = 0.0
    dy = 0.0
    if min_l < left:
        dx += left - min_l
    if max_r + dx > right:
        dx -= (max_r + dx - right)
    if min_b < bot:
        dy += bot - min_b
    if max_t + dy > top:
        dy -= (max_t + dy - top)
    if abs(dx) > 1e-4 or abs(dy) > 1e-4:
        picture.shift([dx, dy, 0])
        home = ring.get_center().copy()
    # If a shift cannot clear both edges, scale into the box.
    min_l = float(picture.get_left()[0])
    max_r = float(picture.get_right()[0])
    min_b = float(picture.get_bottom()[1])
    max_t = float(picture.get_top()[1])
    for item in visits:
        ring.move_to(item)
        min_l = min(min_l, float(ring.get_left()[0]))
        max_r = max(max_r, float(ring.get_right()[0]))
        min_b = min(min_b, float(ring.get_bottom()[1]))
        max_t = max(max_t, float(ring.get_top()[1]))
    ring.move_to(home)
    span_w = max_r - min_l
    span_h = max_t - min_b
    box_w = right - left
    box_h = top - bot
    factor = 1.0
    if span_w > box_w > 0:
        factor = min(factor, box_w / span_w)
    if span_h > box_h > 0:
        factor = min(factor, box_h / span_h)
    if factor < 0.999:
        picture.scale(factor)
        picture.move_to([(left + right) / 2.0, (bot + top) / 2.0, 0])
        _clamp_in_room(picture, left, right, bot, top)


@_needs_manim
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
    _keep_ring_visits_in_box(picture)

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


@_needs_manim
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


@_needs_manim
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


@_needs_manim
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


@_needs_manim
def equation_line(raw: str, latin: str):
    tokens = [piece for piece in str(raw).split(" ") if piece]
    return equation(tokens, latin, 48)


def __getattr__(name: str):
    if name == "_Board":
        cls = _board_class()
        globals()["_Board"] = cls
        return cls
    if name in _MANIM_NAMES:
        _bind_manim()
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
