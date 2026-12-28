"""Manim drawings for lines, shapes, solids, and directions."""

from __future__ import annotations

from manim import (
    Circle,
    DOWN,
    LEFT,
    Line,
    RIGHT,
    UP,
    VGroup,
    config,
)
from .primitives import (
    _Board,
    _keep_geometry,
    _ordinal_label_height,
    _place_shape,
    _play_face,
    _play_geometry,
    _play_route,
    _safe_limits,
    _shape_name,
    _shape_title,
    styled,
)
from .spec import (
    GREEN,
    NAVY,
)


from . import primitives as _primitives

def _pull(mod):
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith("__") or key == "_pull":
            continue
        dest.setdefault(key, value)

_pull(_primitives)


def _strip_hit(left, right, len_left, len_right):
    import math

    dx, dy = right[0] - left[0], right[1] - left[1]
    dist = math.hypot(dx, dy) or 1.0
    a = (len_left * len_left - len_right * len_right + dist * dist) / (2.0 * dist)
    h = math.sqrt(max(0.0, len_left * len_left - a * a))
    mx = left[0] + a * dx / dist
    my = left[1] + a * dy / dist
    return (mx - h * dy / dist, my + h * dx / dist)


def _tall_frame() -> bool:
    ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
    pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
    return ph > pw


def _fit_portrait_cards(cards, *, card_buff: float = 0.16, stack_buff: float = 0.28):
    """Stack named cards in a tall frame. Shrink pictures and keep labels at the floor."""
    left, right, bot, top = _safe_limits()
    max_w = (right - left) * 0.92
    max_h = max(1.6, (top - bot) - 0.95)
    floor = _ordinal_label_height()
    for card in cards:
        picture = card[0]
        label = card[1] if len(card) > 1 else None
        if label is not None and float(label.height) > 0 and float(label.height) < floor:
            label.scale(floor / float(label.height))
        if float(card.width) > max_w > 0 and float(picture.width) > 0:
            picture.scale(max_w / float(card.width))
        if label is not None:
            card.arrange(DOWN, buff=card_buff)
    body = VGroup(*cards).arrange(DOWN, buff=stack_buff)
    if float(body.height) > max_h > 0:
        pic_h = 0.0
        label_h = stack_buff * max(len(cards) - 1, 0)
        for card in cards:
            pic_h += float(card[0].height)
            if len(card) > 1:
                label_h += float(card[1].height) + card_buff
        room_pics = max_h - label_h
        if pic_h > 0 and room_pics > 0.35:
            factor = min(1.0, room_pics / pic_h)
            if factor < 0.995:
                for card in cards:
                    card[0].scale(factor)
                    if len(card) > 1:
                        card.arrange(DOWN, buff=card_buff)
                body = VGroup(*cards).arrange(DOWN, buff=stack_buff)
    return body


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
        ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
        pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
        portrait = ph > pw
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
            ])
            # Landscape keeps the original left-to-right row. A tall frame
            # stacks the places so four marks stay readable.
            if portrait:
                dots.arrange(DOWN, buff=0.42)
            else:
                dots.arrange(RIGHT, buff=0.55)
            for dot in dots:
                dot.set_opacity(0)
            number = _shape_name(str(count), latin, cjk)
            number.set_opacity(0)
            if portrait:
                body = VGroup(dots, number).arrange(DOWN, buff=0.36)
            else:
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
            # Two 3.2-unit strokes sit side by side in 16:9. 9:16 stacks them.
            if portrait:
                body = VGroup(left, right).arrange(DOWN, buff=0.45)
            else:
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
        ])
        if portrait:
            dots.arrange(DOWN, buff=1.35)
        else:
            dots.arrange(RIGHT, buff=2.2)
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
            if _tall_frame():
                body = _fit_portrait_cards(cards, card_buff=0.16, stack_buff=0.28)
            else:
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
        # Landscape keeps the original left/right apart. A tall frame
        # separates the pieces vertically so the pair stays inside the cap.
        if _tall_frame():
            first.shift(UP * 0.55)
            second.shift(DOWN * 0.55)
        else:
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
        if _tall_frame():
            body = _fit_portrait_cards(cards, card_buff=0.16, stack_buff=0.28)
        else:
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
        elif _tall_frame():
            body = _fit_portrait_cards(cards, card_buff=0.18, stack_buff=0.28)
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


class ParallelQuad(_Board):
    """Parallel lines, a sliding set square, or labelled ABCD. Three spoken lines."""

    def construct(self):
        from parallel_draw import parallel_picture

        labels = self.vf_labels
        latin, cjk = self.vf_fonts
        title = _shape_title(labels.get("title") or "", latin, cjk)

        def write(text, size=48, latin=latin, cjk=cjk):
            return styled(str(text), latin, cjk, size)

        picture = parallel_picture(labels, write, _ordinal_label_height())
        picture.vf_scale_lock = True
        _place_shape(self, title, picture, grow=False)
        mode = str(labels.get("mode") or "lines")
        for mob in list(picture.vf_mid) + list(picture.vf_later):
            mob.set_opacity(0)
        self.spend(0)
        if mode == "slide" and picture.vf_tool is not None and picture.vf_line is not None:
            tool = picture.vf_tool
            line = picture.vf_line
            dx = float(line.get_end()[0] - line.get_start()[0])
            dy = float(line.get_end()[1] - line.get_start()[1])
            home = tool.get_center()
            tool.shift((-dx * 0.18, -dy * 0.18, 0))
            step1 = [tool.animate.move_to(home)]
            step1.extend(mob.animate.set_opacity(1) for mob in picture.vf_mid)
            self.spend(1, *step1)
        else:
            step1 = [mob.animate.set_opacity(1) for mob in picture.vf_mid]
            fade = list(picture.vf_fade)
            if fade:
                # Keep the second line's hold, then swap "?" for the length
                # just before the answer is spoken.
                self._show_then_reveal(step1, picture)
            elif step1:
                self.spend(1, *step1)
            else:
                self.spend(1)
        fade = list(picture.vf_fade)
        if fade:
            # The length is already on the side when the answer line starts.
            self.spend(2)
        else:
            step2 = [mob.animate.set_opacity(1) for mob in picture.vf_later]
            if step2:
                self.spend(2, *step2)
            else:
                self.spend(2)
        self.vf_mode = mode
        self.vf_lines = picture.vf_lines
        self.vf_labels = picture.vf_labels
        self.vf_letters = picture.vf_letters
        self.vf_gaps = picture.vf_gaps
        self.vf_meet = picture.vf_meet
        self.vf_tool = picture.vf_tool
        self.vf_ruler = picture.vf_ruler
        self.vf_marks = picture.vf_marks
        self.vf_arrows = picture.vf_arrows
        self.vf_ticks = picture.vf_ticks
        self.vf_sides = picture.vf_sides
        self.vf_parallel = picture.vf_parallel
        self.vf_title = title

    def _show_then_reveal(self, step1, picture) -> None:
        """Show the second-line marks, then swap the side answer before line three."""
        from manim import config

        durs = getattr(self, "vf_durations", []) or []
        total = float(durs[1]) if len(durs) > 1 else 0.0
        fps = max(float(config.frame_rate or 15), 1.0)
        frame = 1.0 / fps
        if total <= frame / 2:
            return
        reveal = [mob.animate.set_opacity(1) for mob in picture.vf_later]
        reveal += [mob.animate.set_opacity(0) for mob in picture.vf_fade]
        run = min(0.28, max(frame, total * 0.18))
        used = 0.0
        if step1:
            mid_run = min(max(frame, total * 0.40), max(frame, total - run))
            self.play(*step1, run_time=mid_run)
            used = mid_run
        remain = max(0.0, total - used)
        run = min(run, remain) if remain > 0 else 0.0
        hold = remain - run
        if hold > frame / 2:
            self.wait(hold)
            used += hold
        if reveal and run > frame / 2:
            self.play(*reveal, run_time=run)
            used += run
        elif reveal:
            for mob in picture.vf_later:
                mob.set_opacity(1)
            for mob in picture.vf_fade:
                mob.set_opacity(0)
        leftover = total - used
        if leftover > frame / 2:
            self.wait(leftover)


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


class TriangleCheck(_Board):
    """Triangle marks, three-strip closing, or a collinear lift. Three spoken lines."""

    def construct(self):
        from triangle_draw import attach_collinear_sides, triangle_picture

        labels = self.vf_labels
        latin, cjk = self.vf_fonts
        title = _shape_title(labels.get("title") or "", latin, cjk)

        def write(text, size=48, latin=latin, cjk=cjk):
            return styled(str(text), latin, cjk, size)

        picture = triangle_picture(labels, write, _ordinal_label_height())
        picture.vf_scale_lock = True
        _place_shape(self, title, picture, grow=False)
        mode = str(labels.get("mode") or "check")
        for mob in list(picture.vf_mid) + list(picture.vf_later):
            mob.set_opacity(0)
        if mode == "collinear":
            attach_collinear_sides(picture)
        self.spend(0)
        if mode == "strips":
            self.spend(1, *self._strip_swings(picture), *self._strip_label_moves(picture))
            later = [mob.animate.set_opacity(1) for mob in picture.vf_later]
            if later:
                self.spend(2, *later)
            else:
                self.spend(2)
        elif mode == "collinear":
            lift = picture.vf_lift
            mark = getattr(picture, "vf_lift_mark", None)
            letter = getattr(picture, "vf_lift_letter", None)
            letter_mark = getattr(picture, "vf_lift_letter_mark", None)
            step1 = []
            if lift is not None and mark is not None:
                step1.append(lift.animate.move_to(mark.get_center()))
            if letter is not None and letter_mark is not None:
                step1.append(letter.animate.move_to(letter_mark.get_center()))
            if picture.vf_lines:
                step1.append(picture.vf_lines[0].animate.set_opacity(0.25))
            if step1:
                self.spend(1, *step1)
            else:
                self.spend(1)
            later = [mob.animate.set_opacity(1) for mob in picture.vf_later]
            if later:
                self.spend(2, *later)
            else:
                self.spend(2)
        else:
            step1 = [mob.animate.set_opacity(1) for mob in picture.vf_mid]
            if picture.vf_later:
                self._show_then_reveal(step1, picture)
                self.spend(2)
            elif step1:
                self.spend(1, *step1)
                self.spend(2)
            else:
                self.spend(1)
                self.spend(2)
        self.vf_mode = mode
        self.vf_lines = picture.vf_lines
        self.vf_labels = picture.vf_labels
        self.vf_letters = picture.vf_letters
        self.vf_ticks = picture.vf_ticks
        self.vf_marks = picture.vf_marks
        self.vf_square = picture.vf_square
        self.vf_badges = picture.vf_badges
        self.vf_verdict = picture.vf_verdict
        self.vf_strips = picture.vf_strips
        self.vf_check = picture.vf_check
        self.vf_outcome = picture.vf_outcome
        self.vf_lift = picture.vf_lift
        self.vf_sides = list(getattr(picture, "vf_sides", []) or [])
        self.vf_dots = list(getattr(picture, "vf_dots", []) or [])
        self.vf_title = title

    def _strip_swings(self, picture):
        from manim import Line

        anims = []
        base = picture.vf_lines[0]
        left_h = (float(base.get_start()[0]), float(base.get_start()[1]))
        right_h = (float(base.get_end()[0]), float(base.get_end()[1]))
        left_strip, right_strip = picture.vf_strips
        left_len = float(left_strip.get_length())
        right_len = float(right_strip.get_length())
        outcome = str(picture.vf_outcome or "")
        if outcome == "close":
            hit = _strip_hit(left_h, right_h, left_len, right_len)
            left_end = right_end = hit
        elif outcome == "flat":
            left_end = (left_h[0] + left_len, left_h[1])
            right_end = (right_h[0] - right_len, right_h[1])
        else:
            gap = max(0.22, (right_h[0] - left_h[0]) - left_len - right_len)
            left_end = (left_h[0] + left_len, left_h[1])
            right_end = (right_h[0] - right_len, right_h[1])
            if right_end[0] - left_end[0] < 0.18:
                mid = (left_end[0] + right_end[0]) / 2.0
                left_end = (mid - gap / 2.0, left_h[1])
                right_end = (mid + gap / 2.0, right_h[1])
        for strip, hinge, end in (
            (left_strip, left_h, left_end),
            (right_strip, right_h, right_end),
        ):
            target = Line(
                (hinge[0], hinge[1], 0),
                (float(end[0]), float(end[1]), 0),
                color=strip.get_color(),
                stroke_width=strip.get_stroke_width(),
            )
            anims.append(strip.animate.become(target))
        picture.vf_swing_ends = (left_end, right_end)
        return anims

    def _strip_label_moves(self, picture):
        labels = list(getattr(picture, "vf_strip_labels", []) or [])
        ends = getattr(picture, "vf_swing_ends", None)
        if len(labels) < 3 or not ends or not picture.vf_lines:
            return []
        base = picture.vf_lines[0]
        left_h = (float(base.get_start()[0]), float(base.get_start()[1]))
        right_h = (float(base.get_end()[0]), float(base.get_end()[1]))
        left_end, right_end = ends
        left_mid = ((left_h[0] + float(left_end[0])) / 2.0, (left_h[1] + float(left_end[1])) / 2.0)
        right_mid = ((right_h[0] + float(right_end[0])) / 2.0, (right_h[1] + float(right_end[1])) / 2.0)
        outcome = str(picture.vf_outcome or "")
        if outcome == "close":
            left_pos = (left_mid[0] - 0.42, left_mid[1] + 0.08)
            right_pos = (right_mid[0] + 0.42, right_mid[1] + 0.08)
        else:
            left_pos = (left_mid[0], left_mid[1] + 0.38)
            right_pos = (right_mid[0], right_mid[1] + 0.38)
        moves = []
        for mob, pos in ((labels[1], left_pos), (labels[2], right_pos)):
            moves.append(mob.animate.move_to((pos[0], pos[1], 0)))
        return moves

    def _show_then_reveal(self, step1, picture) -> None:
        """Show the second-line marks, then the names or verdict before line three."""
        from manim import config

        durs = getattr(self, "vf_durations", []) or []
        total = float(durs[1]) if len(durs) > 1 else 0.0
        fps = max(float(config.frame_rate or 15), 1.0)
        frame = 1.0 / fps
        if total <= frame / 2:
            return
        reveal = [mob.animate.set_opacity(1) for mob in picture.vf_later]
        reveal += [mob.animate.set_opacity(0) for mob in picture.vf_fade]
        run = min(0.28, max(frame, total * 0.18))
        used = 0.0
        if step1:
            mid_run = min(max(frame, total * 0.40), max(frame, total - run))
            self.play(*step1, run_time=mid_run)
            used = mid_run
        remain = max(0.0, total - used)
        run = min(run, remain) if remain > 0 else 0.0
        hold = remain - run
        if hold > frame / 2:
            self.wait(hold)
            used += hold
        if reveal and run > frame / 2:
            self.play(*reveal, run_time=run)
            used += run
        elif reveal:
            for mob in picture.vf_later:
                mob.set_opacity(1)
            for mob in picture.vf_fade:
                mob.set_opacity(0)
        leftover = total - used
        if leftover > frame / 2:
            self.wait(leftover)
