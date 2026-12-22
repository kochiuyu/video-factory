"""Manim drawings for lesson hook and takeaway cards."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .manim_bind import bind_manim

if TYPE_CHECKING:
    from manim import (
        AnimationGroup,
        Circle,
        DOWN,
        FadeIn,
        LEFT,
        LaggedStart,
        RIGHT,
        Rectangle,
        RoundedRectangle,
        SurroundingRectangle,
        Text,
        UP,
        VGroup,
        config,
    )
from .cues import _direction_takeaway_cue
from .primitives import (
    _count_label,
    _grow_money_cue,
    _mini_track,
    _ordinal_cue,
    _ordinal_label_height,
    _pair_static,
    _part_dots,
    _safe_limits,
    _seat_count_label,
    _shape_takeaway_cue,
    _takeaway_cue,
    counter,
    settle,
    styled,
    ten_cells,
)
from .spec import (
    GOLD,
    GREEN,
    NAVY,
    WHITE,
)
from .takeaway import (
    TAKEAWAY_COLUMN_GAP_PX,
    TAKEAWAY_HEADING_PROBE,
    TAKEAWAY_PORTRAIT_VISUAL,
    TAKEAWAY_WIDTH_PROBE,
    takeaway_grid,
    takeaway_pieces,
    takeaway_sentences,
)



def _pull(mod):
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith("__") or key == "_pull":
            continue
        dest.setdefault(key, value)

_MANIM_NAMES = (
    'AnimationGroup',
    'Circle',
    'DOWN',
    'FadeIn',
    'LEFT',
    'LaggedStart',
    'RIGHT',
    'Rectangle',
    'RoundedRectangle',
    'SurroundingRectangle',
    'Text',
    'UP',
    'VGroup',
    'config',
)


def _ensure_scenes() -> None:
    """Import Manim and define scene classes. Called at render time."""
    g = globals()
    if g.get("_SCENES_READY"):
        return
    if _MANIM_NAMES:
        bind_manim(g, _MANIM_NAMES)
    from .primitives import _Board
    g["_Board"] = _Board
    from . import primitives as _primitives
    _pull(_primitives)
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
                if int(number) >= 10000:
                    ten_thousands, rem = divmod(int(number), 10000)
                    thousands, rem = divmod(rem, 1000)
                    hundreds, rem = divmod(rem, 100)
                    tens, ones = divmod(rem, 10)
                    # The cue already prints the number under a tens picture.
                    # A compare card keeps one numeral, above the blocks.
                    blocks = self._cue_five(
                        ten_thousands, thousands, hundreds, tens, ones, latin, cjk, labelled=False,
                    )
                elif int(number) >= 1000:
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
            if kind == "five":
                parts = (
                    int(picture[1]), int(picture[2]), int(picture[3]),
                    int(picture[4]), int(picture[5]),
                )
                # 10000 as a place picture is one card beside four 0 tiles.
                # Draw ten thousand-cards and the digits instead.
                if parts == (1, 0, 0, 0, 0):
                    return self._cue_labelled_ten_thousand(latin, cjk)
                return self._cue_five(*parts, latin, cjk)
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
                split = len(picture) > 2 and picture[2] == "split"
                return self._cue_tiles(picture[1], latin, split=split)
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

        def _cue_tiles(self, values, latin: str, split: bool = False):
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
            # A five-digit chip row needs air between the boxes. Shorter
            # chips, including every P1 and P2 takeaway, keep the old gap.
            wide = len(values) > 1 and any(int(value) >= 10000 for value in values)
            gap = 0.36 if wide else 0.08
            # Opt-in only. Two calculations, three chips each, same chip size
            # as a three-chip row. Earlier six-chip rows stay one line.
            if split and len(tiles) == 6:
                top = VGroup(*list(tiles)[:3]).arrange(RIGHT, buff=gap)
                bottom = VGroup(*list(tiles)[3:]).arrange(RIGHT, buff=gap)
                stacked = VGroup(top, bottom).arrange(DOWN, buff=0.10)
                stacked.vf_match_chips = True
                return stacked
            tiles.arrange(RIGHT, buff=gap)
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

        def _cue_labelled_ten_thousand(self, latin: str, cjk: str):
            """Ten thousand-cards equal one ten-thousand, with the digits 10000."""

            def card():
                return RoundedRectangle(
                    width=0.16, height=0.12, corner_radius=0.02,
                    stroke_color=NAVY, stroke_width=1.2,
                    fill_color=GOLD, fill_opacity=1,
                )

            cards = VGroup(*[card() for _ in range(10)])
            cards.arrange_in_grid(rows=2, cols=5, buff=0.02)
            eq = styled("=", latin, cjk, 36)
            one = RoundedRectangle(
                width=0.42, height=0.28, corner_radius=0.04,
                stroke_color=NAVY, stroke_width=1.6,
                fill_color=GOLD, fill_opacity=1,
            )
            top = VGroup(cards, eq, one).arrange(RIGHT, buff=0.08)
            num = styled("10000", latin, cjk, 42)
            group = VGroup(top, num).arrange(DOWN, buff=0.06)
            group.vf_share = None
            group.vf_labelled_ten_thousand = True
            return group


        def _cue_five(
            self,
            ten_thousands: int,
            thousands: int,
            hundreds: int,
            tens: int,
            ones: int,
            latin: str,
            cjk: str,
            labelled: bool = True,
        ):
            """A small five-place cue. An empty place is a 0, not a missing column."""

            def mini_ten_thousand():
                return RoundedRectangle(
                    width=0.2, height=0.14, corner_radius=0.03,
                    stroke_color=NAVY, stroke_width=1.4,
                    fill_color=GOLD, fill_opacity=1,
                )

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
                (ten_thousands, mini_ten_thousand),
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
            places = VGroup(*cols).arrange(RIGHT, buff=0.04)
            places.vf_share = None
            if not labelled:
                return places
            number = (
                int(ten_thousands) * 10000
                + int(thousands) * 1000
                + int(hundreds) * 100
                + int(tens) * 10
                + int(ones)
            )
            num = styled(str(number), latin, cjk, 42)
            group = VGroup(places, num).arrange(DOWN, buff=0.06)
            group.vf_share = None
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
            self._match_split_chips(rows, grid, lines, latin, cjk)
            return rows

        def _one_line_takeaway(self, text: str, word, latin: str, cjk: str, grid: dict):
            """One line of the spoken sentence, no smaller than the laid-out line.

            Returns None when that line would be shorter than the sentence already
            drawn, or when it cannot fit the text column at that size.
            """
            sample = word
            while getattr(sample, "submobjects", None):
                nxt = next((kid for kid in sample.submobjects if getattr(kid, "text", None)), None)
                if nxt is None:
                    sample = sample.submobjects[0]
                    continue
                sample = nxt
                break
            line_h = float(getattr(sample, "height", 0) or 0)
            if line_h <= 0:
                return None
            drawn = styled(text, latin, cjk, 48)
            if float(drawn.height) <= 0:
                return None
            drawn.scale(line_h / float(drawn.height))
            width = float(grid["text_w"])
            if float(drawn.width) > width:
                drawn.scale(width / float(drawn.width))
            # Keep the line close to the sentence already drawn. A smaller line
            # is only used when the two-line sentence would shrink the chips.
            if float(drawn.height) < line_h * 0.72:
                return None
            return drawn

        def _first_chip_height(self, cue) -> float:
            """Height of the first numeral chip under a tiles cue, or 0."""
            stack = [cue]
            while stack:
                mob = stack.pop(0)
                kids = list(getattr(mob, "submobjects", []) or [])
                if len(kids) == 2 and any(getattr(kid, "text", None) for kid in kids):
                    return float(mob.height)
                stack[0:0] = kids
            return 0.0

        def _match_split_chips(self, rows, grid, lines, latin: str, cjk: str) -> None:
            """Keep an opt-in split chip row at the size of the other tile rows.

            A six-chip line is scaled down to fit its cell. Two lines of three
            chips are taller, so the ordinary fit shrinks them again. This pass
            grows those chips back to the other rows, and stops at the cell.
            Cues that did not opt in are left where the row layout put them.
            """
            if not rows or not any(getattr(row[0], "vf_match_chips", False) for row in rows):
                return
            others = [
                self._first_chip_height(row[0])
                for row in rows
                if not getattr(row[0], "vf_match_chips", False)
            ]
            others = [height for height in others if height > 0]
            if not others:
                return
            target = sorted(others)[len(others) // 2]
            portrait = bool(grid["portrait"])
            mid_x = (float(grid["left"]) + float(grid["right"])) / 2.0
            vis_x = float(grid["vis_left"]) + float(grid["vis_w"]) / 2.0
            width_cap = (float(grid["right"]) - float(grid["left"])) if portrait else float(grid["vis_w"])
            for index, row in enumerate(rows):
                cue, word = row[0], row[1]
                if not getattr(cue, "vf_match_chips", False):
                    continue
                current = self._first_chip_height(cue)
                if current <= 0 or float(cue.height) <= 0:
                    continue
                scale = target / current
                if float(cue.width) * scale > width_cap:
                    scale = width_cap / float(cue.width)
                cell = grid["cells"][index]
                if portrait:
                    top_limit = float(cell["top"]) - 0.03
                    if index:
                        top_limit = min(top_limit, float(rows[index - 1].get_bottom()[1]) - 0.05)
                    room = top_limit - float(cell["bottom"]) - float(word.height) - 0.10
                    # Two sentence lines can leave too little room for chips the
                    # same size as the rows above. One line, scaled only to the
                    # text column and not below the current sentence, frees that
                    # room. The words stay the spoken line.
                    if float(cue.height) * scale > room > 0 and index < len(lines):
                        one = self._one_line_takeaway(str(lines[index]), word, latin, cjk, grid)
                        if one is not None:
                            grown = top_limit - float(cell["bottom"]) - float(one.height) - 0.10
                            if grown > room:
                                word.become(one)
                                room = grown
                else:
                    room = float(cell["top"]) - float(cell["bottom"]) - 0.04
                if float(cue.height) * scale > room > 0:
                    scale = room / float(cue.height)
                if scale > 0 and abs(scale - 1.0) > 0.01:
                    cue.scale(scale)
                if portrait:
                    top_limit = float(cell["top"]) - 0.03
                    if index:
                        top_limit = min(top_limit, float(rows[index - 1].get_bottom()[1]) - 0.05)
                    cue.move_to([mid_x, top_limit - float(cue.height) / 2.0, 0])
                    word.move_to([
                        mid_x,
                        float(cue.get_bottom()[1]) - 0.06 - float(word.height) / 2.0,
                        0,
                    ])
                    overflow = float(cell["bottom"]) + 0.02 - float(word.get_bottom()[1])
                    if overflow > 0:
                        cue.shift(UP * overflow)
                        word.shift(UP * overflow)
                else:
                    cue.move_to([vis_x, float(cell["cy"]), 0])
                    if float(cue.get_top()[1]) > float(cell["top"]) - 0.02:
                        cue.shift(DOWN * (float(cue.get_top()[1]) - (float(cell["top"]) - 0.02)))
                    if float(cue.get_bottom()[1]) < float(cell["bottom"]) + 0.02:
                        cue.shift(UP * ((float(cell["bottom"]) + 0.02) - float(cue.get_bottom()[1])))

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
    for _name, _value in list(locals().items()):
        if isinstance(_value, type):
            g[_name] = _value
    g["_SCENES_READY"] = True


def __getattr__(name: str):
    _ensure_scenes()
    try:
        return globals()[name]
    except KeyError as exc:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from exc
