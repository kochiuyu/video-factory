"""Manim drawings for counting scenes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .manim_bind import bind_manim

if TYPE_CHECKING:
    from manim import (
        AnimationGroup,
        Circle,
        Create,
        DOWN,
        FadeIn,
        FadeOut,
        LEFT,
        LaggedStart,
        Line,
        RIGHT,
        Rectangle,
        RoundedRectangle,
        Star,
        SurroundingRectangle,
        Text,
        UP,
        VGroup,
        config,
    )
from scene_registry import (
    ordinal_columns,
    ordinal_visits,
    track_columns,
    track_slots,
)
from .primitives import (
    _count_label,
    _ordinal_label_height,
    _pair_columns,
    _part_columns,
    _safe_limits,
    _seat_count_label,
    _span_x,
    _zero_mat,
    counter,
    equation,
    settle,
    styled,
    ten_cells,
)
from .spec import (
    CREAM,
    GOLD,
    GREEN,
    NAVY,
    WHITE,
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
    'Create',
    'DOWN',
    'FadeIn',
    'FadeOut',
    'LEFT',
    'LaggedStart',
    'Line',
    'RIGHT',
    'Rectangle',
    'RoundedRectangle',
    'Star',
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
