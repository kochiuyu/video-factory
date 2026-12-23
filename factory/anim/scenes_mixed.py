"""Manim drawing for mixed calculations with brackets and multiply-first order."""

from __future__ import annotations

from manim import (
    DOWN,
    RIGHT,
    SurroundingRectangle,
    UP,
    VGroup,
    config,
)
from scene_registry import mixed_calc_plan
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
)


class MixedCalc(_Board):
    """Highlight the part that is calculated first, then collapse it."""

    def construct(self):
        labels = self.vf_labels
        mode = str(labels.get("mode") or "priority")
        plan = mixed_calc_plan(labels) or labels
        if mode == "compare":
            self._construct_compare(labels, plan)
            return
        self._construct_steps(labels, plan)

    def _glyph(self, text, step, scale=1.0, color=NAVY):
        latin, cjk = self.vf_fonts
        shown = "−" if str(text) == "-" else str(text)
        mob = styled(shown, latin, cjk, 64)
        target = step * scale
        if float(mob.height) > 0 and target > 0:
            mob.scale(target / float(mob.height))
        mob.set_color(color)
        return mob

    def _operator(self, text, step, scale=1.0, color=NAVY):
        latin, cjk = self.vf_fonts
        probe = styled("0", latin, cjk, 64)
        shown = "−" if str(text) == "-" else str(text)
        mob = styled(shown, latin, cjk, 64)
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

    def _row(self, tokens, step, accent=None):
        accent = accent or set()
        mobs = []
        for index, token in enumerate(tokens):
            color = GREEN if index in accent else NAVY
            text = str(token)
            if text in {"=", "+", "-", "−", "×", "(", ")"}:
                mobs.append(self._operator(text, step, 1.0, color))
            else:
                mobs.append(self._glyph(text, step, 1.08, color))
        row = VGroup(*mobs)
        row.arrange(RIGHT, buff=step * 0.22)
        row.vf_mobs = mobs
        return row

    def _box(self, mobs, step):
        box = SurroundingRectangle(VGroup(*mobs), color=GOLD, buff=step * 0.08, stroke_width=6)
        box.set_fill(opacity=0)
        return box

    def _construct_steps(self, labels, plan):
        step = _ordinal_label_height()
        tokens = list(plan.get("tokens") or [])
        collapsed = list(plan.get("collapsed") or [])
        total = plan.get("total")
        start = self._row(tokens, step)
        if plan.get("mode") == "brackets":
            mid = self._row(collapsed, step, {0 if plan.get("group") == "left" else 2})
            finish = self._row(collapsed + ["=", str(total)], step, {len(collapsed) + 1})
            if plan.get("group") == "left":
                focus = start.vf_mobs[0:5]
            else:
                focus = start.vf_mobs[2:7]
        elif plan.get("mode") == "twins":
            mid = self._row(collapsed, step, {0, 2})
            finish = self._row(collapsed + ["=", str(total)], step, {3})
            focus = start.vf_mobs[0:5] + start.vf_mobs[6:11]
        elif plan.get("mode") == "priority":
            mid = self._row(collapsed, step, {2})
            finish = self._row(collapsed + ["=", str(total)], step, {3})
            focus = start.vf_mobs[2:5]
        else:
            mid = self._row(collapsed, step, {0, 2})
            finish = self._row(collapsed + ["=", str(total)], step, {3})
            focus = start.vf_mobs[0:3] + start.vf_mobs[4:7]
        box = self._box(focus, step)
        body = VGroup(start, mid, finish)
        body.arrange(DOWN, buff=step * 0.42)
        title = self._glyph(str(labels.get("title") or " "), step, 1.0)
        title.next_to(body, UP, buff=0.26)
        group = VGroup(title, body, box)
        self._fit(group)
        box.set_stroke(opacity=0)
        mid.set_opacity(0)
        finish.set_opacity(0)
        self.add(group)
        self.vf_title = title
        self.vf_grid = group
        self.vf_start = start
        self.vf_mid = mid
        self.vf_finish = finish
        self.vf_box = box
        self.vf_total = int(total or 0)
        self.spend(0)
        self.spend(1, box.animate.set_stroke(opacity=1), mid.animate.set_opacity(1))
        self.spend(2, finish.animate.set_opacity(1), box.animate.set_stroke(opacity=0))

    def _construct_compare(self, labels, plan):
        step = _ordinal_label_height()
        portrait = int(getattr(config, "pixel_height", 0) or 0) > int(getattr(config, "pixel_width", 0) or 0)

        def stack(expr, mid_tokens, total, accent_mid):
            top = self._row(expr, step)
            mid = self._row(list(mid_tokens) + ["=", str(total)], step, {len(mid_tokens) + 1})
            block = VGroup(top, mid)
            block.arrange(DOWN, buff=step * 0.28)
            block.vf_top = top
            block.vf_mid = mid
            block.vf_focus = top.vf_mobs[accent_mid[0]:accent_mid[1]]
            return block

        plain = stack(plan["plain"], plan["plain_mid"], plan["plain_total"], (2, 5))
        grouped = stack(plan["grouped"], plan["grouped_mid"], plan["grouped_total"], (0, 5))
        pair = VGroup(plain, grouped)
        if portrait:
            pair.arrange(DOWN, buff=step * 0.55)
        else:
            pair.arrange(RIGHT, buff=step * 0.7)
        title = self._glyph(str(labels.get("title") or " "), step, 1.0)
        title.next_to(pair, UP, buff=0.26)
        plain_box = self._box(plain.vf_focus, step)
        grouped_box = self._box(grouped.vf_focus, step)
        group = VGroup(title, pair, plain_box, grouped_box)
        self._fit(group)
        plain.vf_mid.set_opacity(0)
        grouped.vf_mid.set_opacity(0)
        plain_box.set_stroke(opacity=0)
        grouped_box.set_stroke(opacity=0)
        self.add(group)
        self.vf_title = title
        self.vf_grid = pair
        self.vf_plain = plain
        self.vf_grouped = grouped
        self.vf_total = int(plan.get("grouped_total") or 0)
        self.spend(0)
        self.spend(
            1,
            plain_box.animate.set_stroke(opacity=1),
            plain.vf_mid.animate.set_opacity(1),
        )
        self.spend(
            2,
            grouped_box.animate.set_stroke(opacity=1),
            grouped.vf_mid.animate.set_opacity(1),
            plain_box.animate.set_stroke(opacity=0.35),
        )
