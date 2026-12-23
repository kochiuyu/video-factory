"""Manim drawing for fraction strips, marked parts, and outlined sets."""

from __future__ import annotations

from manim import (
    DOWN,
    LEFT,
    RIGHT,
    UP,
    Circle,
    Line,
    Rectangle,
    RoundedRectangle,
    SurroundingRectangle,
    VGroup,
    config,
)
from scene_registry import fraction_model_plan
from .primitives import (
    _Board,
    _ordinal_label_height,
    _safe_limits,
    styled,
)
from .spec import (
    GOLD,
    GREEN,
    NAVY,
    WHITE,
)


class FractionModel(_Board):
    """Draw one fraction picture and reveal the count or the comparison."""

    def construct(self):
        labels = self.vf_labels
        plan = fraction_model_plan(labels) or labels
        mode = str(plan.get("mode") or labels.get("mode") or "mark")
        if mode == "set" or (mode in {"mark", "bounds"} and plan.get("kind") == "set"):
            self._construct_set(labels, plan)
            return
        if mode in {"overlay", "compare"}:
            self._construct_pair(labels, plan)
            return
        if mode == "join":
            self._construct_join(labels, plan)
            return
        if mode == "remove":
            self._construct_remove(labels, plan)
            return
        self._construct_strip(labels, plan)

    def _glyph(self, text, step, scale=1.0, color=NAVY):
        latin, cjk = self.vf_fonts
        mob = styled(str(text) or " ", latin, cjk, 64)
        target = step * scale
        if float(mob.height) > 0 and target > 0:
            mob.scale(target / float(mob.height))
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

    def _portrait(self):
        return int(getattr(config, "pixel_height", 0) or 0) > int(getattr(config, "pixel_width", 0) or 0)

    def _gold_frame(self, picture):
        return getattr(picture, "vf_outline", None) or getattr(picture, "vf_box", None)

    def _keep_gold_open(self, picture):
        outline = self._gold_frame(picture)
        if outline is not None:
            outline.set_fill(GOLD, opacity=0)

    def _set_picture_opacity(self, picture, opacity):
        outline = self._gold_frame(picture)
        for mob in picture.family_members_with_points():
            if mob is outline:
                mob.set_stroke(opacity=opacity)
                mob.set_fill(GOLD, opacity=0)
            else:
                mob.set_opacity(opacity)

    def _picture_opacity(self, picture, opacity):
        outline = self._gold_frame(picture)
        anims = []
        for mob in picture.family_members_with_points():
            if mob is outline:
                anims.append(mob.animate.set_stroke(opacity=opacity).set_fill(GOLD, opacity=0))
            else:
                anims.append(mob.animate.set_opacity(opacity))
        return anims

    def _strip(self, widths, marked, step, span, marks=True, letters=None):
        widths = [max(1, int(value)) for value in (widths or [1, 1])]
        total = sum(widths) or 1
        height = step * 1.35
        parts = VGroup()
        crosses = VGroup()
        x = 0.0
        for index, width in enumerate(widths):
            piece_w = span * width / total
            selected = index < int(marked or 0)
            rect = Rectangle(
                width=max(piece_w, 0.04),
                height=height,
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=GREEN if selected else WHITE,
                fill_opacity=0.92 if selected else 1,
            )
            rect.move_to([x + piece_w / 2.0, 0, 0])
            parts.add(rect)
            if selected and marks:
                cross = self._glyph("X", step, 0.72, NAVY)
                if float(cross.width) > piece_w * 0.7 > 0:
                    cross.scale((piece_w * 0.7) / float(cross.width))
                cross.move_to(rect.get_center())
                crosses.add(cross)
            if letters and index < len(letters) and letters[index]:
                tag = self._glyph(letters[index], step, 0.62, NAVY)
                tag.next_to(rect, UP, buff=step * 0.08)
                crosses.add(tag)
            x += piece_w
        body = VGroup(parts, crosses)
        outline = SurroundingRectangle(parts, color=GOLD, buff=step * 0.08, stroke_width=6)
        outline.set_fill(GOLD, opacity=0)
        group = VGroup(body, outline)
        group.vf_parts = parts
        group.vf_marks = crosses
        group.vf_outline = outline
        return group

    def _fraction(self, marked, parts, step):
        top = self._glyph(str(marked), step, 0.95, GREEN)
        bar = Line(LEFT * step * 0.55, RIGHT * step * 0.55, color=NAVY, stroke_width=6)
        bot = self._glyph(str(parts), step, 0.95, NAVY)
        stack = VGroup(top, bar, bot)
        stack.arrange(DOWN, buff=step * 0.08)
        return stack

    def _set_picture(self, total, marked, step, mix=False):
        total = max(0, int(total))
        marked = max(0, min(int(marked), total))
        cols = 4 if total > 6 else min(4, max(total, 1))
        radius = step * 0.28
        order = list(range(total))
        if mix:
            order.sort(key=lambda ident: (ident % 2, -ident))
        dots = VGroup()
        crosses = VGroup()
        chosen = []
        for slot, ident in enumerate(order):
            row, col = divmod(slot, cols)
            selected = ident < marked
            dot = Circle(
                radius=radius,
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=GREEN if selected else WHITE,
                fill_opacity=0.92 if selected else 1,
            )
            x = col * radius * 2.7
            y = -row * radius * 2.7
            dot.move_to([x, y, 0])
            dots.add(dot)
            if selected:
                cross = self._glyph("X", step, 0.55, NAVY)
                if float(cross.width) > radius * 1.3 > 0:
                    cross.scale((radius * 1.3) / float(cross.width))
                cross.move_to(dot.get_center())
                crosses.add(cross)
                chosen.append(dot)
        if total:
            dots.center()
            for cross, dot in zip(crosses, chosen):
                cross.move_to(dot.get_center())
        box = RoundedRectangle(
            width=max(float(dots.width) + step * 0.7, step * 2.2),
            height=max(float(dots.height) + step * 0.7, step * 1.8),
            corner_radius=step * 0.18,
            stroke_color=GOLD,
            stroke_width=6,
            fill_color=GOLD,
            fill_opacity=0,
        )
        box.move_to(dots.get_center() if total else [0, 0, 0])
        group = VGroup(box, dots, crosses)
        group.vf_box = box
        group.vf_dots = dots
        group.vf_marks = crosses
        return group

    def _scale_set(self, picture, span):
        if float(picture.width) > 0 and span > 0:
            picture.scale(span / float(picture.width))
        return picture

    def _construct_strip(self, labels, plan):
        step = _ordinal_label_height()
        portrait = self._portrait()
        span = 3.2 if portrait else 6.2
        mode = str(plan.get("mode") or "mark")
        widths = list(plan.get("widths") or [1, 1])
        marked = int(plan.get("marked") or 0)
        numerals = bool(plan.get("numerals", mode != "equal"))
        first = self._strip(widths, marked if mode != "equal" else marked, step, span)
        pictures = [first]
        also = plan.get("also_widths")
        if also:
            second = self._strip(also, marked, step, span * 0.62)
            pictures.append(second)
        also_parts = plan.get("also_parts")
        if also_parts:
            if str(plan.get("also_kind") or "bar") == "set":
                extra = self._set_picture(also_parts, plan.get("also_marked") or 0, step)
                pictures.append(self._scale_set(extra, 2.6 if portrait else 3.2))
            else:
                pictures.append(self._strip([1] * int(also_parts), plan.get("also_marked") or 0, step, span))
        stack = VGroup(*pictures)
        stack.arrange(DOWN, buff=step * 0.42)
        title = self._glyph(str(labels.get("title") or " "), step, 1.0)
        title.next_to(stack, UP, buff=0.26)
        answer = self._glyph(str(labels.get("answer") or " "), step, 1.05, GREEN)
        answer.next_to(stack, DOWN, buff=0.26)
        extras = VGroup()
        if numerals and mode in {"mark", "bounds"}:
            extras.add(self._fraction(marked, plan.get("parts") or len(widths), step))
            extras.next_to(answer, DOWN, buff=0.18)
        group = VGroup(title, stack, answer)
        if extras:
            group.add(extras)
        self._fit(group)
        answer.set_opacity(0)
        for mob in extras:
            mob.set_opacity(0)
        if also or also_parts:
            self._set_picture_opacity(pictures[1], 0)
        self.add(group)
        self.vf_title = title
        self.vf_grid = stack
        self.vf_answer = answer
        self.vf_first = first
        self.spend(0)
        mid = []
        if also or also_parts:
            mid.extend(self._picture_opacity(pictures[1], 1))
        elif mode == "equal":
            mid.append(first.vf_outline.animate.set_stroke(color=GREEN if plan.get("equal") else GOLD, width=8))
        else:
            mid.append(first.vf_outline.animate.set_stroke(width=8))
        self.spend(1, *mid)
        last = [answer.animate.set_opacity(1)]
        last += [mob.animate.set_opacity(1) for mob in extras]
        self.spend(2, *last)
        for picture in pictures:
            self._keep_gold_open(picture)

    def _construct_set(self, labels, plan):
        step = _ordinal_label_height()
        portrait = self._portrait()
        total = int(plan.get("total") or plan.get("parts") or 0)
        marked = int(plan.get("marked") or 0)
        mix = bool(plan.get("mix"))
        first = self._set_picture(total, marked, step, mix=mix)
        pictures = [first]
        also_total = plan.get("also_total") or plan.get("also_parts")
        if also_total:
            pictures.append(self._set_picture(also_total, plan.get("also_marked") or marked, step))
        span = (2.8 if also_total else 3.5) if portrait else (3.0 if also_total else 5.4)
        for picture in pictures:
            self._scale_set(picture, span)
        stack = VGroup(*pictures)
        if self._portrait() or len(pictures) == 1:
            stack.arrange(DOWN, buff=step * 0.4)
        else:
            stack.arrange(RIGHT, buff=step * 0.55)
        title = self._glyph(str(labels.get("title") or " "), step, 1.0)
        title.next_to(stack, UP, buff=0.26)
        answer_text = str(labels.get("answer") or " ")
        if plan.get("numerals", True) and plan.get("mode") in {"set", "mark"}:
            shown_total = int(also_total or total)
            shown_marked = int(plan.get("also_marked") or marked)
            answer_text = f"{shown_marked}/{shown_total}" if also_total else f"{marked}/{total}"
        if plan.get("mode") == "bounds":
            answer_text = str(labels.get("answer") or " ")
        answer = self._glyph(answer_text, step, 1.05, GREEN)
        answer.next_to(stack, DOWN, buff=0.26)
        group = VGroup(title, stack, answer)
        self._fit(group)
        answer.set_opacity(0)
        if also_total:
            self._set_picture_opacity(pictures[1], 0)
        self.add(group)
        self.vf_title = title
        self.vf_grid = stack
        self.vf_answer = answer
        self.spend(0)
        if also_total:
            self.spend(1, *self._picture_opacity(pictures[1], 1), *self._picture_opacity(first, 0.35))
        else:
            self.spend(1, first.vf_box.animate.set_stroke(width=8))
        self.spend(2, answer.animate.set_opacity(1))
        for picture in pictures:
            self._keep_gold_open(picture)

    def _construct_pair(self, labels, plan):
        step = _ordinal_label_height()
        portrait = self._portrait()
        span = 3.2 if portrait else 6.0
        strips = [
            self._strip([1] * int(plan["a_parts"]), plan["a_marked"], step, span),
            self._strip([1] * int(plan["b_parts"]), plan["b_marked"], step, span),
        ]
        if plan.get("c_parts"):
            strips.append(self._strip([1] * int(plan["c_parts"]), plan["c_marked"], step, span))
        stack = VGroup(*strips)
        stack.arrange(DOWN, buff=step * 0.38)
        title = self._glyph(str(labels.get("title") or " "), step, 1.0)
        title.next_to(stack, UP, buff=0.26)
        notes = VGroup()
        if plan.get("numerals", True):
            notes.add(self._glyph(f"{plan['a_marked']}/{plan['a_parts']}", step, 1.0, GREEN))
            notes.add(self._glyph(f"{plan['b_marked']}/{plan['b_parts']}", step, 1.0, GREEN))
            if plan.get("c_parts"):
                notes.add(self._glyph(f"{plan['c_marked']}/{plan['c_parts']}", step, 1.0, GREEN))
            notes.arrange(RIGHT, buff=step * 0.7)
        answer = self._glyph(str(labels.get("answer") or " "), step, 1.05, GREEN)
        body = VGroup(stack)
        if notes:
            notes.next_to(stack, DOWN, buff=0.22)
            body.add(notes)
        answer.next_to(body, DOWN, buff=0.22)
        group = VGroup(title, body, answer)
        self._fit(group)
        answer.set_opacity(0)
        for mob in notes:
            mob.set_opacity(0)
        self.add(group)
        self.vf_title = title
        self.vf_grid = stack
        self.vf_answer = answer
        self.spend(0)
        align = [strip.animate.align_to(strips[0], LEFT) for strip in strips]
        self.spend(1, *align)
        last = [answer.animate.set_opacity(1)]
        last += [mob.animate.set_opacity(1) for mob in notes]
        self.spend(2, *last)

    def _construct_join(self, labels, plan):
        step = _ordinal_label_height()
        span = 3.2 if self._portrait() else 6.2
        parts = int(plan["parts"])
        a = int(plan["a"])
        b = int(plan["b"])
        letters = ["A"] * a + ["B"] * b + [""] * (parts - a - b)
        start = self._strip([1] * parts, a, step, span, letters=letters)
        joined = self._strip([1] * parts, a + b, step, span, letters=letters)
        title = self._glyph(str(labels.get("title") or " "), step, 1.0)
        title.next_to(start, UP, buff=0.26)
        answer = self._glyph(str(labels.get("answer") or plan.get("joined") or " "), step, 1.05, GREEN)
        answer.next_to(start, DOWN, buff=0.26)
        group = VGroup(title, start, joined, answer)
        joined.move_to(start.get_center())
        self._fit(group)
        self._set_picture_opacity(joined, 0)
        answer.set_opacity(0)
        self.add(group)
        self.vf_title = title
        self.vf_answer = answer
        self.spend(0)
        self.spend(1, *self._picture_opacity(start, 0.25), *self._picture_opacity(joined, 1))
        self.spend(2, answer.animate.set_opacity(1))
        self._keep_gold_open(start)
        self._keep_gold_open(joined)

    def _construct_remove(self, labels, plan):
        step = _ordinal_label_height()
        span = 3.2 if self._portrait() else 6.2
        parts = int(plan["parts"])
        marked = int(plan["marked"])
        left = int(plan["left"])
        start = self._strip([1] * parts, marked, step, span)
        remain = self._strip([1] * parts, left, step, span)
        title = self._glyph(str(labels.get("title") or " "), step, 1.0)
        title.next_to(start, UP, buff=0.26)
        answer = self._glyph(str(labels.get("answer") or left), step, 1.05, GREEN)
        answer.next_to(start, DOWN, buff=0.26)
        group = VGroup(title, start, remain, answer)
        remain.move_to(start.get_center())
        self._fit(group)
        self._set_picture_opacity(remain, 0)
        answer.set_opacity(0)
        self.add(group)
        self.vf_title = title
        self.vf_answer = answer
        self.spend(0)
        self.spend(1, *self._picture_opacity(start, 0.25), *self._picture_opacity(remain, 1))
        self.spend(2, answer.animate.set_opacity(1))
        self._keep_gold_open(start)
        self._keep_gold_open(remain)
