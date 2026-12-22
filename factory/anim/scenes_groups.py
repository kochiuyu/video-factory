"""Manim drawings for equal groups, change, and sharing."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .manim_bind import bind_manim

if TYPE_CHECKING:
    from manim import (
        AnimationGroup,
        Circle,
        DOWN,
        DashedLine,
        FadeOut,
        LEFT,
        Line,
        RIGHT,
        RoundedRectangle,
        SurroundingRectangle,
        Text,
        UP,
        VGroup,
        config,
    )
from .primitives import (
    _ordinal_label_height,
    _safe_limits,
    counter,
    equation,
    equation_line,
    styled,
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
    'DOWN',
    'DashedLine',
    'FadeOut',
    'LEFT',
    'Line',
    'RIGHT',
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
