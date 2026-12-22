"""Manim drawings for place value, estimates, and columns."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .manim_bind import bind_manim

if TYPE_CHECKING:
    from manim import (
        AnimationGroup,
        Circle,
        Create,
        DOWN,
        LEFT,
        Line,
        RIGHT,
        Rectangle,
        RoundedRectangle,
        SurroundingRectangle,
        UP,
        VGroup,
        config,
    )
from scene_registry import (
    column_calc_plan,
    column_hop_script,
    column_div_plan,
    column_mul_plan,
    group_columns,
    messy_spots,
)
from .primitives import (
    _ordinal_label_height,
    _safe_limits,
    counter,
    equation,
    styled,
)
from .spec import (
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
    'LEFT',
    'Line',
    'RIGHT',
    'Rectangle',
    'RoundedRectangle',
    'SurroundingRectangle',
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
            places: tuple[tuple[str, int], ...] = (("thousands", 1000), ("hundreds", 100), ("tens", 10), ("ones", 1))
            if int(a) >= 10000 or int(b) >= 10000:
                places = (("ten_thousands", 10000),) + places
            for name, unit in places:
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

        def _ten_thousand(self, side: float, *, floor: float = 0.36):
            """One ten-thousand: a gold card, distinct from a thousand stack."""
            side = max(float(floor), float(side))
            return RoundedRectangle(
                width=side * 1.15,
                height=side * 0.78,
                corner_radius=min(0.08, side * 0.12),
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=GOLD,
                fill_opacity=1,
            )


        def _models(self, kind: str, count: int, unit: float):
            count = max(1, int(count))
            unit = max(0.2, float(unit))
            if kind == "ten_thousands":
                mobs = [self._ten_thousand(unit) for _ in range(count)]
                cols = 2 if count > 2 else count
                buff = unit * 0.1
            elif kind == "thousands":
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

        def _five_picture(self, count, latin, cjk, places, *, unit, portrait):
            """Five place models. Headings are mounted after the models are fitted."""
            ten_thousands, rem = divmod(int(count), 10000)
            thousands, rem = divmod(rem, 1000)
            hundreds, rem = divmod(rem, 100)
            tens, ones = divmod(rem, 10)
            counts = (ten_thousands, thousands, hundreds, tens, ones)
            kinds = ("ten_thousands", "thousands", "hundreds", "tens", "ones")
            names = [str(item) for item in (places or [])][:5]
            while len(names) < 5:
                names.append(" ")
            columns = []
            column_map = {}
            zeros = []
            for kind, n in zip(kinds, counts):
                if n <= 0:
                    models = self._zero_mat(latin, cjk, max(unit * 1.2, 0.56))
                    zeros.append(models)
                else:
                    models = self._models(kind, n, unit)
                columns.append(models)
                column_map[kind] = models
            if portrait:
                gap = _ordinal_label_height() + 0.16
                grid = VGroup(
                    VGroup(columns[0], columns[1], columns[2]).arrange(RIGHT, buff=0.22),
                    VGroup(columns[3], columns[4]).arrange(RIGHT, buff=0.22),
                ).arrange(DOWN, buff=gap)
            else:
                grid = VGroup(*columns).arrange(RIGHT, buff=0.22)
            grid.vf_columns = column_map
            grid.vf_zeros = zeros
            grid.vf_counts = counts
            grid.vf_names = names
            grid.vf_kinds = kinds
            grid.vf_heads = []
            return grid


        def _mount_place_heads(self, pic, latin, cjk):
            """Put place names above the fitted models.

            Chinese names stay at the label floor. Scaling them with the
            blocks turns 十 into a plus. English names may shrink to the
            column, which already keeps 10 readable.
            """
            names = list(getattr(pic, "vf_names", []) or [])
            kinds = tuple(getattr(pic, "vf_kinds", None) or ("thousands", "hundreds", "tens", "ones"))
            if len(names) < len(kinds):
                return []
            for old in list(getattr(pic, "vf_heads", []) or []):
                if old in pic.submobjects:
                    pic.remove(old)
            floor = _ordinal_label_height()
            heads = []
            for kind, name in zip(kinds, names):
                models = pic.vf_columns[kind]
                # A four-digit 十 is a symmetric cross and reads as a plus.
                # 十位 keeps that place and shows the vertical stroke.
                # Five-digit headings stay the single characters
                # 万 千 百 十 个, or 萬 千 百 十 個.
                shown = "十位" if str(name) == "十" and len(kinds) < 5 else str(name)
                head = self._label(shown, latin, cjk, 1.0 if self._cjk_heading(shown) else 0.85)
                head.vf_text = shown
                head.vf_place_head = True
                if not self._cjk_heading(name):
                    cap = max(float(models.width), floor * 1.15)
                    if float(head.width) > cap > 0:
                        head.scale(cap / float(head.width))
                # Five place headings sit a little higher so a compare ring
                # around the models does not cut the heading.
                head.next_to(models, UP, buff=0.12 if len(kinds) >= 5 else 0.06)
                pic.add(head)
                models.vf_head = head
                heads.append(head)
            pic.vf_heads = heads
            self._uncollide_cjk_heads(heads)
            self._keep_heads_off_models(pic)
            if len(kinds) >= 5:
                self._align_five_heads(pic)
                self._space_five_heads(pic)
            return heads

        def _align_five_heads(self, pic):
            """Put each five-digit heading row on one line above the tallest model.

            A short gold card sits lower than a thousand stack. A heading
            placed only above its own card then reads as if it belongs to
            the taller neighbour.
            """
            kinds = tuple(getattr(pic, "vf_kinds", None) or ())
            if len(kinds) < 5:
                return
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            rows = (kinds[:3], kinds[3:]) if ph > pw else (kinds,)
            for row in rows:
                columns = [pic.vf_columns[kind] for kind in row if kind in pic.vf_columns]
                heads = [getattr(column, "vf_head", None) for column in columns]
                if not columns or any(head is None for head in heads):
                    continue
                line = max(float(column.get_top()[1]) for column in columns) + 0.1
                for head in heads:
                    head.shift(UP * (line - float(head.get_bottom()[1])))


        def _space_five_heads(self, pic):
            """Slide later columns right when neighbouring headings would touch.

            A narrow place, such as one ten-rod, still carries a heading wider
            than the rod. The gap is measured between the headings themselves,
            and it stays wide enough that 100 and 10 do not read as 10010.
            Four-digit pictures do not call this.
            """
            kinds = tuple(getattr(pic, "vf_kinds", None) or ())
            if len(kinds) < 5:
                return
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            rows = (kinds[:3], kinds[3:]) if ph > pw else (kinds,)
            # 0.22 matches the column gap and stays above 24px after a 1080p seat.
            gap = 0.22
            for row in rows:
                for index in range(1, len(row)):
                    left = pic.vf_columns.get(row[index - 1])
                    right = pic.vf_columns.get(row[index])
                    if left is None or right is None:
                        continue
                    left_head = getattr(left, "vf_head", None)
                    right_head = getattr(right, "vf_head", None)
                    left_edge = max(
                        float(left.get_right()[0]),
                        float(left_head.get_right()[0]) if left_head is not None else float(left.get_right()[0]),
                    )
                    right_edge = min(
                        float(right.get_left()[0]),
                        float(right_head.get_left()[0]) if right_head is not None else float(right.get_left()[0]),
                    )
                    if right_edge >= left_edge + gap:
                        continue
                    shift = left_edge + gap - right_edge
                    for kind in row[index:]:
                        column = pic.vf_columns.get(kind)
                        if column is None:
                            continue
                        column.shift(RIGHT * shift)
                        head = getattr(column, "vf_head", None)
                        if head is not None:
                            head.shift(RIGHT * shift)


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

        def _drop_place_heads(self, pic):
            """Remove mounted headings so the models can be scaled on their own."""
            for head in list(getattr(pic, "vf_heads", []) or []):
                if head in pic.submobjects:
                    pic.remove(head)
            pic.vf_heads = []
            for column in (getattr(pic, "vf_columns", {}) or {}).values():
                column.vf_head = None


        def _open_five_rows(self, pic):
            """Keep the lower five-digit headings below the upper models.

            Portrait stacks ten-thousands to hundreds above tens and ones.
            Scaling the models shrinks that gap, and the headings stay at the
            label floor, so the lower headings can cover the upper blocks.
            """
            if len(getattr(pic, "vf_names", []) or []) < 5:
                return
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            if ph <= pw:
                return
            columns = getattr(pic, "vf_columns", {}) or {}
            upper = [columns.get(name) for name in ("ten_thousands", "thousands", "hundreds")]
            lower = [columns.get(name) for name in ("tens", "ones")]
            if any(item is None for item in upper + lower):
                return
            upper_bottom = min(float(column.get_bottom()[1]) for column in upper)
            lower_top = max(
                float((getattr(column, "vf_head", None) or column).get_top()[1])
                for column in lower
            )
            gap = 0.1
            if lower_top <= upper_bottom - gap:
                return
            shift = lower_top - (upper_bottom - gap)
            for column in lower:
                column.shift(DOWN * shift)
                head = getattr(column, "vf_head", None)
                if head is not None:
                    head.shift(DOWN * shift)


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
                if len(getattr(pic, "vf_names", []) or []) >= 5:
                    self._align_five_heads(pic)
                    self._space_five_heads(pic)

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

        def _five_digits(self, labels, latin, cjk, title):
            count = int(labels.get("count") or 0)
            also = labels.get("also")
            places = labels.get("places") or ["10000", "1000", "100", "10", "1"]
            focus = str(labels.get("focus") or "")
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            unit = 0.36 if portrait else 0.46
            if also is not None:
                unit = 0.28 if portrait else 0.32
            pic = self._five_picture(count, latin, cjk, places, unit=unit, portrait=portrait)
            number = self._label(str(count), latin, cjk, 1.45)
            head_h = _ordinal_label_height()
            if also is None:
                # Portrait stacks ten-thousands to hundreds above tens and ones,
                # so two heading rows sit in the picture.
                head_rows = 2 if portrait else 1
                room = max_h - float(title.height) - float(number.height) - head_h * head_rows - 0.55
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
                lead = self._with_head(pic.vf_columns["ten_thousands"])
                rest = []
                for name in ("thousands", "hundreds", "tens", "ones"):
                    rest.extend(self._with_head(pic.vf_columns[name]))

                def reveal(mobs, ring=None):
                    def play(mobs=mobs, ring=ring):
                        if ring is not None:
                            ring.set_fill(opacity=0)
                            ring.set_stroke(opacity=1)
                        return AnimationGroup(*[mob.animate.set_opacity(1) for mob in mobs])
                    return play

                if focus == "ten_thousands":
                    self.spend_each(0, [reveal([title, *lead], focus_ring)])
                    self.spend_each(1, [reveal(rest)])
                elif focus_ring is not None:
                    self.spend_each(0, [reveal([title, *lead])])
                    self.spend_each(1, [reveal(rest, focus_ring)])
                else:
                    self._show(0, title, *lead)
                    self._show(1, *rest)
                self._show(2, number)
                self._remember_place_heads(pic)
                return

            if int(also) >= 10000:
                other_places = places
            elif len(places) >= 5:
                other_places = list(places)[1:]
            else:
                other_places = ["1000", "100", "10", "1"]
            if int(also) >= 10000:
                other = self._five_picture(int(also), latin, cjk, other_places, unit=unit, portrait=portrait)
            else:
                other = self._four_picture(int(also), latin, cjk, other_places, unit=unit, portrait=portrait)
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
            if int(labels.get("count") or 0) == 10000:
                self._exchange_ten_thousand(labels, latin, cjk, title)
                return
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

        def _value_card(self, text, latin, cjk, width, height):
            card = RoundedRectangle(
                width=width,
                height=height,
                corner_radius=min(0.1, height * 0.18),
                stroke_color=NAVY,
                stroke_width=3,
                fill_color=GOLD,
                fill_opacity=1,
            )
            glyph = self._label(str(text), latin, cjk, 0.72)
            if float(glyph.width) > width * 0.82:
                glyph.scale((width * 0.82) / float(glyph.width))
            glyph.move_to(card)
            return VGroup(card, glyph)


        def _exchange_ten_thousand(self, labels, latin, cjk, title):
            ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
            pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
            portrait = ph > pw
            one = self._value_card("1000", latin, cjk, 1.15 if portrait else 1.35, 0.62 if portrait else 0.72)
            small_w, small_h = (0.52, 0.32) if portrait else (0.62, 0.36)
            cards = VGroup(*[self._value_card("1000", latin, cjk, small_w, small_h) for _ in range(10)])
            cards.arrange_in_grid(rows=2, cols=5, buff=0.06)
            block = self._value_card("10000", latin, cjk, 1.35 if portrait else 1.55, 0.72 if portrait else 0.82)
            eq = self._label("=", latin, cjk, 1.6)
            number = self._label("10000", latin, cjk, 1.5)
            if portrait:
                top = VGroup(one, cards).arrange(DOWN, buff=0.12)
                low = VGroup(eq, block).arrange(RIGHT, buff=0.18)
                body = VGroup(top, low, number)
            else:
                row = VGroup(one, cards, eq, block)
                body = VGroup(row, number)
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            room = max_h - float(title.height) - 0.4

            def pack():
                if portrait:
                    top.arrange(DOWN, buff=0.12)
                    low.arrange(RIGHT, buff=0.18)
                    body.arrange(DOWN, buff=0.12)
                else:
                    row.arrange(RIGHT, buff=0.14)
                    body.arrange(DOWN, buff=0.14)

            pack()
            for _ in range(8):
                if float(body.width) <= max_w * 0.96 and float(body.height) <= room:
                    break
                for mob in (one, cards, block):
                    mob.scale(0.88)
                pack()
            stack = self._seat(VGroup(title, body).arrange(DOWN, buff=0.16))
            for mob in (title, one, cards, eq, block, number):
                mob.set_opacity(0)
            self.add(stack)
            self.vf_sign = eq
            self.vf_number = number
            self.vf_title = title
            self.vf_grids = cards
            self._show(0, title, one)
            self._show(1, cards)
            self._show(2, eq, block, number)


        def _digit_board(self, number, latin, cjk, places):
            names = [str(item) for item in (places or [])]
            width = 5 if int(number) >= 10000 or len(names) >= 5 else 4
            text = f"{int(number):0{width}d}"
            names = names[:width]
            while len(names) < width:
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
            places = labels.get("places") or (
                ["10000", "1000", "100", "10", "1"] if number >= 10000 else ["1000", "100", "10", "1"]
            )
            primary = self._digit_board(number, latin, cjk, places)
            _left, _right, _bot, _top, max_w, max_h = self._limits()
            if also is not None:
                also_places = places
                if int(also) < 10000 <= number:
                    also_places = list(places)[1:] if len(places) >= 5 else ["1000", "100", "10", "1"]
                elif int(also) >= 10000 > number:
                    also_places = ["10000", "1000", "100", "10", "1"]
                secondary = self._digit_board(int(also), latin, cjk, also_places)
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
            if count >= 10000:
                self._five_digits(labels, latin, cjk, title)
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
            if int(count) >= 10000:
                ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
                pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
                places = self.vf_labels.get("places") or ["10000", "1000", "100", "10", "1"]
                pic = self._five_picture(
                    int(count), latin, cjk, places,
                    unit=0.28 if ph > pw else 0.36,
                    portrait=ph > pw,
                )
            elif int(count) >= 1000:
                ph = int(getattr(config, "pixel_height", 0) or 0) or 1080
                pw = int(getattr(config, "pixel_width", 0) or 0) or 1920
                places = list(self.vf_labels.get("places") or ["1000", "100", "10", "1"])
                # A five-digit compare stores five headings. A four-digit
                # partner keeps the last four, so 9999 is not labelled 10000.
                if len(places) >= 5:
                    places = places[-4:]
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

            # Set after the cards exist. A five-digit winner ring needs more
            # room above the place headings. Four-digit compares keep 0.12.
            card_buff = 0.12
            # Five-digit 16:9 compares share one heading line. A taller
            # thousand stack must not lift its numeral above the other card.
            # Four-digit compares stay centre-aligned.
            share_top = {"on": False}

            def _arrange_pair():
                for card in (left_card, right_card):
                    card.arrange(DOWN, buff=card_buff)
                if share_top["on"]:
                    pair.arrange(RIGHT, buff=pair_buff, aligned_edge=UP)
                    if sign is not None:
                        mid = (float(left_card.get_center()[1]) + float(right_card.get_center()[1])) / 2.0
                        sign.shift(UP * (mid - float(sign.get_center()[1])))
                else:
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
            five_digit = any(len(getattr(card[1], "vf_names", []) or []) >= 5 for card in four_cards)
            if five_digit and not portrait:
                share_top["on"] = True
            if five_digit:
                card_buff = 0.32
                _arrange_pair()
            head_h = _ordinal_label_height() if four_cards else 0.0
            extra = head_h * (len(four_cards) if portrait else (1 if four_cards else 0))
            if five_digit:
                extra += head_h * (1 if portrait else 0)
            room = max_h - float(title.height) - extra - 0.45
            if five_digit:
                # Heads stay at the label floor. Shrink the models, then put
                # the headings back, so a wide five-place row does not crush
                # 万 or 10000 into the blocks. Four-digit compares keep the
                # older fit, which scales the finished pair.
                room = max_h - float(title.height) - 0.4

                def remount_five():
                    for card in four_cards:
                        self._mount_place_heads(card[1], latin, cjk)
                        self._open_five_rows(card[1])
                    _arrange_pair()

                remount_five()
                for _ in range(14):
                    if float(pair.height) <= room and float(pair.width) <= max_w * 0.96:
                        break
                    for card in four_cards:
                        pic = card[1]
                        self._drop_place_heads(pic)
                        if float(pic.height) > 0.15:
                            pic.scale(0.9)
                    remount_five()
                stack = self._seat(VGroup(title, pair).arrange(DOWN, buff=0.24))
                self._restore_cjk_place_heads(*(card[1] for card in four_cards))
                for card in four_cards:
                    self._open_five_rows(card[1])
                _arrange_pair()
                # Restored headings can grow the pair. Seat the finished stack
                # once more so the numerals and the sign stay inside the frame.
                stack = self._seat(VGroup(title, pair).arrange(DOWN, buff=0.24))
                self._restore_cjk_place_heads(*(card[1] for card in four_cards))
                for card in four_cards:
                    self._open_five_rows(card[1])
                _arrange_pair()
                stack.move_to(stack.get_center())
                left, right, bot, top, _max_w, _max_h = self._limits()
                stack.move_to([(left + right) / 2.0, (bot + top) / 2.0, 0])
            else:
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
                    # Five place headings sit close to the models. Ring the
                    # models only, so the heading stays readable. Four-digit
                    # compares keep the ring around the heading as well.
                    marked = [column] if len(getattr(card[1], "vf_names", []) or []) >= 5 else self._with_head(column)
                    box = self._bound_ring(marked, stroke_width=6)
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


    class ColumnMul(ColumnCalc):
        """Split a two-digit factor, write a column product, swap the factors, or exchange the ones."""

        def construct(self):
            labels = self.vf_labels
            mode = str(labels.get("mode") or "column")
            if mode == "split":
                self._construct_split(labels)
                return
            if mode == "swap":
                self._construct_swap(labels)
                return
            if mode == "ones":
                self._construct_ones(labels)
                return
            self._construct_mul_columns(labels)

        def _eq_row(self, tokens, step, accent=None):
            accent = accent or set()
            mobs = []
            for index, token in enumerate(tokens):
                color = GREEN if index in accent else NAVY
                if token in {"=", "+", "×"}:
                    mobs.append(self._operator(token, step, 1.0, color))
                else:
                    mobs.append(self._glyph(token, step, 1.0, color))
            row = VGroup(*mobs)
            row.arrange(RIGHT, buff=step * 0.28)
            row.vf_mobs = mobs
            return row

        def _construct_split(self, labels):
            step = _ordinal_label_height()
            a = int(labels.get("a") or 0)
            b = int(labels.get("b") or 0)
            plan = column_mul_plan(a, b)
            top = self._eq_row([str(a), "×", str(b)], step)
            split = self._eq_row(
                [str(a), "=", str(plan["tens"]), "+", str(plan["ones"])],
                step,
                {2, 4},
            )
            tens_eq = self._eq_row(
                [str(b), "×", str(plan["tens"]), "=", str(plan["tens_product"])],
                step,
                {4},
            )
            ones_eq = self._eq_row(
                [str(b), "×", str(plan["ones"]), "=", str(plan["ones_product"])],
                step,
                {4},
            )
            total = self._eq_row(
                [str(plan["tens_product"]), "+", str(plan["ones_product"]), "=", str(plan["product"])],
                step,
                {4},
            )
            body = VGroup(top, split, tens_eq, ones_eq, total)
            body.arrange(DOWN, buff=step * 0.34)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(body, UP, buff=0.26)
            group = VGroup(title, body)
            self._fit(group)
            split.set_opacity(0)
            tens_eq.set_opacity(0)
            ones_eq.set_opacity(0)
            total.set_opacity(0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = body
            self.vf_top = top
            self.vf_split = split
            self.vf_tens_eq = tens_eq
            self.vf_ones_eq = ones_eq
            self.vf_total_eq = total
            self.vf_product = total.vf_mobs[-1]
            self.vf_total = int(plan["product"])
            self.spend(0)
            self.spend(1, split.animate.set_opacity(1))
            self.spend(
                2,
                tens_eq.animate.set_opacity(1),
                ones_eq.animate.set_opacity(1),
                total.animate.set_opacity(1),
            )

        def _construct_swap(self, labels):
            step = _ordinal_label_height()
            a = int(labels.get("a") or 0)
            b = int(labels.get("b") or 0)
            plan = column_mul_plan(a, b)
            first = self._eq_row(
                [str(a), "×", str(b), "=", str(plan["product"])],
                step,
                {4},
            )
            second = self._eq_row(
                [str(b), "×", str(a), "=", str(plan["product"])],
                step,
                {4},
            )
            same = self._glyph(str(labels.get("title") or " "), step, 0.92, GREEN)
            body = VGroup(first, second, same)
            body.arrange(DOWN, buff=step * 0.42)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(body, UP, buff=0.26)
            group = VGroup(title, body)
            self._fit(group)
            second.set_opacity(0)
            same.set_opacity(0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = body
            self.vf_first = first
            self.vf_second = second
            self.vf_same = same
            self.vf_product = first.vf_mobs[-1]
            self.vf_total = int(plan["product"])
            self.spend(0)
            self.spend(1, second.animate.set_opacity(1))
            self.spend(2, same.animate.set_opacity(1))

        def _construct_ones(self, labels):
            step = _ordinal_label_height()
            a = int(labels.get("a") or 0)
            b = int(labels.get("b") or 0)
            plan = column_mul_plan(a, b)
            top = self._eq_row([str(a), "×", str(b)], step)
            ones = self._eq_row(
                [str(plan["ones"]), "×", str(b), "=", str(plan["ones_product"])],
                step,
                {4},
            )
            exchange = self._eq_row(
                [
                    str(plan["ones_product"]),
                    "=",
                    str(plan["ones_tens"]),
                    "×",
                    "10",
                    "+",
                    str(plan["ones_keep"]),
                ],
                step,
                {2, 6},
            )
            body = VGroup(top, ones, exchange)
            body.arrange(DOWN, buff=step * 0.4)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(body, UP, buff=0.26)
            group = VGroup(title, body)
            self._fit(group)
            ones.set_opacity(0)
            exchange.set_opacity(0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = body
            self.vf_top = top
            self.vf_ones = ones
            self.vf_exchange = exchange
            self.vf_ones_tens = exchange.vf_mobs[2]
            self.vf_ones_keep = exchange.vf_mobs[6]
            self.vf_total = int(plan["ones_tens"])
            self.spend(0)
            self.spend(1, ones.animate.set_opacity(1))
            self.spend(2, exchange.animate.set_opacity(1))

        def _construct_mul_columns(self, labels):
            step = _ordinal_label_height()
            a = int(labels.get("a") or 0)
            b = int(labels.get("b") or 0)
            plan = column_mul_plan(a, b)
            width = int(plan["width"])
            places = list(plan["places"])
            extra = list(plan.get("extra") or [])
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
            carry_y = -pitch
            top_y = -2 * pitch
            mul_y = -3 * pitch
            answer_y = -4 * pitch
            headers = {}
            for place in range(width):
                mob = self._glyph(by_place[place], step, 1.0, self._HEADER)
                mob.move_to([x_of(place), header_y, 0])
                headers[place] = mob

            top_digits = {}
            for place in range(width):
                if place == 0 or a >= 10 ** place:
                    digit = (a // 10 ** place) % 10
                    mob = self._glyph(str(digit), step, 1.0)
                    mob.move_to([x_of(place), top_y, 0])
                    top_digits[place] = mob

            mul_digit = self._glyph(str(b), step, 1.0)
            mul_digit.move_to([x_of(0), mul_y, 0])
            times = self._operator("×", step, 1.0)
            times.move_to([x_of(width - 1) - widest / 2.0 - float(times.width) / 2.0 - step * 0.5, mul_y, 0])

            answers = {}
            written = list(plan.get("written") or [])
            for place, digit in enumerate(written):
                mob = self._glyph(str(digit), step, 1.0, GREEN)
                mob.move_to([x_of(place), answer_y, 0])
                answers[place] = mob

            carries = {}
            for info in places:
                if not info["carry"]:
                    continue
                dest = info["place"] + 1
                if dest >= width:
                    continue
                mob = self._glyph(str(info["carry"]), step, 0.78, GOLD)
                mob.move_to([x_of(dest), carry_y, 0])
                mob.set_z_index(5)
                carries[dest] = mob

            rule_y = (mul_y + answer_y) / 2.0
            rule = Line(
                [float(times.get_left()[0]) - step * 0.1, rule_y, 0],
                [x_of(0) + widest / 2.0 + step * 0.22, rule_y, 0],
                color=NAVY,
                stroke_width=5,
            )
            boxes = {}
            for info in places:
                members = []
                if info["place"] in top_digits:
                    members.append(top_digits[info["place"]])
                members.append(mul_digit)
                if info["place"] in answers:
                    members.append(answers[info["place"]])
                box = SurroundingRectangle(VGroup(*members), color=GOLD, buff=step * 0.07, stroke_width=6)
                box.set_fill(opacity=0)
                boxes[info["place"]] = box

            # The last place box can still be fading in when the product sentence
            # starts, and it is a place box rather than the finished highlight.
            # One box around every product digit is the finished highlight, both
            # when the product stays inside the places of a and when a leftover
            # carry writes a new leading digit.
            product_members = list(top_digits.values()) + [mul_digit] + list(answers.values())
            product_box = SurroundingRectangle(
                VGroup(*product_members), color=GOLD, buff=step * 0.07, stroke_width=6,
            )
            product_box.set_fill(opacity=0)

            bits = (
                list(headers.values())
                + list(top_digits.values())
                + [mul_digit, times, rule]
                + list(answers.values())
                + list(carries.values())
                + list(boxes.values())
                + [product_box]
            )
            grid = VGroup(*bits)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(grid, UP, buff=0.26)
            group = VGroup(title, grid)
            self._fit(group)

            homes = {}
            for dest, carry in carries.items():
                home = carry.get_center().copy()
                homes[dest] = home
                start_place = dest - 1
                start = [
                    (x_of(start_place) + float(home[0])) / 2.0,
                    (answer_y + float(home[1])) / 2.0,
                    0,
                ]
                # After _fit, recompute from the fitted centres.
                start = (answers.get(start_place, mul_digit).get_center() + home) / 2.0
                carry.move_to(start)

            for mob in list(answers.values()) + list(carries.values()):
                mob.set_opacity(0)
            for box in boxes.values():
                box.set_stroke(opacity=0)
            product_box.set_stroke(opacity=0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = grid
            self.vf_headers = headers
            self.vf_digits = top_digits
            self.vf_answers = answers
            self.vf_carries = carries
            self.vf_boxes = boxes
            self.vf_product_box = product_box
            self.vf_mul = mul_digit
            self.vf_times = times
            self.vf_rule = rule
            self.vf_total = int(plan["product"])
            self.vf_width = width
            self.vf_extra = extra
            self.spend(0)

            prev = None
            last_place = places[-1]["place"] if places else 0
            for info in places:
                place = info["place"]
                box = boxes[place]
                moves = []
                # The last spoken line ends by naming the product. Show the
                # finished box at the start of that step, and hide the place
                # box in the same instant, so the product caption never sits
                # over an unfinished digit or a box that leaves a digit outside.
                finishing = place == last_place

                def highlight(box=box, prev=prev, finishing=finishing, done=product_box):
                    if finishing:
                        if prev is not None:
                            prev.set_stroke(opacity=0)
                        box.set_stroke(opacity=0)
                        done.set_stroke(opacity=1)
                        return done.animate.set_stroke(opacity=1)
                    anims = [box.animate.set_stroke(opacity=1)]
                    if prev is not None:
                        anims.append(prev.animate.set_stroke(opacity=0))
                    return AnimationGroup(*anims)

                moves.append(highlight)
                answer = answers[place]

                if finishing:
                    # The product sentence can start just after halfway through
                    # this step. Write the last place, any carried digit, and any
                    # new leading digit together in the second move, then hold.
                    # Four equal moves put that write inside the first 41% of the
                    # step, before the product caption. This runs for every last
                    # place, including a product that stays inside the places of a.
                    extras = []
                    for extra_place in range(len(places), width):
                        extra_mob = answers.get(extra_place)
                        if extra_mob is not None:
                            extras.append(extra_mob)
                    carry = None
                    home = None
                    if info["carry"] and (place + 1) in carries:
                        carry = carries[place + 1]
                        home = homes[place + 1]

                    def write_finished(answer=answer, extras=tuple(extras), carry=carry, home=home):
                        anims = [answer.animate.set_opacity(1)]
                        if carry is not None:
                            anims.append(carry.animate.move_to(home).set_opacity(1))
                        for extra_mob in extras:
                            anims.append(extra_mob.animate.set_opacity(1))
                        return AnimationGroup(*anims)

                    def hold_finished(done=product_box):
                        return done.animate.set_stroke(opacity=1)

                    moves.append(write_finished)
                    moves.append(hold_finished)
                    moves.append(hold_finished)
                else:
                    def write(answer=answer):
                        return answer.animate.set_opacity(1)

                    moves.append(write)
                    if info["carry"] and (place + 1) in carries:
                        carry = carries[place + 1]
                        home = homes[place + 1]

                        def fly(carry=carry, home=home):
                            return carry.animate.move_to(home).set_opacity(1)

                        moves.append(fly)
                    if place == last_place:
                        for extra_place in range(len(places), width):
                            extra_mob = answers.get(extra_place)
                            if extra_mob is None:
                                continue

                            def write_extra(extra_mob=extra_mob):
                                return extra_mob.animate.set_opacity(1)

                            moves.append(write_extra)
                self.spend_each(1 + place, moves)
                prev = product_box if place == last_place else box


    class ColumnDiv(ColumnCalc):
        """Share by place, write a short-division quotient, check, or show an unfinished remainder."""

        def construct(self):
            labels = self.vf_labels
            mode = str(labels.get("mode") or "column")
            if mode == "check":
                self._construct_check(labels)
                return
            if mode == "unfinished":
                self._construct_unfinished(labels)
                return
            self._construct_div_columns(labels)

        def _eq_row(self, tokens, step, accent=None):
            accent = accent or set()
            mobs = []
            for index, token in enumerate(tokens):
                color = GREEN if index in accent else NAVY
                text = str(token)
                if text in {"=", "+", "×", "÷", "−"}:
                    mobs.append(self._operator(text, step, 1.0, color))
                else:
                    mobs.append(self._glyph(text, step, 1.0, color))
            row = VGroup(*mobs)
            ops = {"=", "+", "×", "÷", "−", ">"}
            cursor = 0.0
            for index, mob in enumerate(mobs):
                if index:
                    prev = str(tokens[index - 1])
                    cur = str(tokens[index])
                    wordish = (prev not in ops and not prev.isdigit()) or (cur not in ops and not cur.isdigit())
                    cursor += step * (0.42 if wordish else 0.22)
                mob.move_to([cursor + float(mob.width) / 2.0, 0, 0])
                cursor += float(mob.width)
            row.move_to([0, 0, 0])
            row.vf_mobs = mobs
            return row

        def _wrap_label(self, text, step, scale, color, max_w):
            text = str(text or "").strip()
            if not text:
                return self._glyph(" ", step, scale, color)
            words = text.split()
            if not words:
                return self._glyph(text, step, scale, color)
            lines = []
            current = ""
            for word in words:
                trial = word if not current else current + " " + word
                wide = float(self._glyph(trial, step, scale, color).width) > max_w
                if wide and current:
                    lines.append(current)
                    current = word
                else:
                    current = trial
            if current:
                lines.append(current)
            if len(lines) == 1 and float(self._glyph(lines[0], step, scale, color).width) <= max_w:
                return self._glyph(lines[0], step, scale, color)
            mobs = [self._glyph(line, step, scale, color) for line in lines]
            return VGroup(*mobs).arrange(DOWN, buff=step * 0.08)

        def _div_fact(self, a, b, quotient, word, remainder, step, max_w):
            tokens = [str(a), "÷", str(b), "=", str(quotient), word, str(remainder)]
            row = self._eq_row(tokens, step, {4, 6})
            if float(row.width) <= max_w:
                row.vf_remainder = row.vf_mobs[6]
                return row
            top = self._eq_row([str(a), "÷", str(b), "=", str(quotient)], step, {4})
            rem_word = self._glyph(str(word), step, 1.0, GREEN)
            rem_digit = self._glyph(str(remainder), step, 1.0, GREEN)
            bot = VGroup(rem_word, rem_digit).arrange(RIGHT, buff=step * 0.42)
            block = VGroup(top, bot).arrange(DOWN, buff=step * 0.16)
            block.vf_mobs = list(top.vf_mobs) + [rem_word, rem_digit]
            block.vf_remainder = rem_digit
            return block

        def _construct_check(self, labels):
            step = _ordinal_label_height()
            a = int(labels.get("a") or 0)
            b = int(labels.get("b") or 0)
            plan = column_div_plan(a, b)
            word = str(labels.get("remainder_word") or "remainder")
            left, right, _bot, _top = _safe_limits()
            max_w = (right - left) * 0.96
            fact = self._div_fact(a, b, plan["quotient"], word, plan["remainder"], step, max_w)
            times = self._eq_row(
                [str(b), "×", str(plan["quotient"]), "=", str(plan["product"])],
                step,
                {4},
            )
            total = self._eq_row(
                [str(plan["product"]), "+", str(plan["remainder"]), "=", str(plan["check"])],
                step,
                {4},
            )
            body = VGroup(fact, times, total)
            body.arrange(DOWN, buff=step * 0.4)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(body, UP, buff=0.26)
            group = VGroup(title, body)
            self._fit(group)
            times.set_opacity(0)
            total.set_opacity(0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = body
            self.vf_fact = fact
            self.vf_times = times
            self.vf_total_eq = total
            self.vf_total = int(plan["check"])
            self.vf_answers = {0: fact.vf_mobs[4]}
            self.vf_remainder = fact.vf_remainder
            self.spend(0)
            self.spend(1, times.animate.set_opacity(1))
            self.spend_each(
                2,
                [
                    lambda: total.animate.set_opacity(1),
                    lambda: total.animate.set_opacity(1),
                    lambda: total.animate.set_opacity(1),
                    lambda: total.animate.set_opacity(1),
                ],
            )

        def _construct_unfinished(self, labels):
            step = _ordinal_label_height()
            a = int(labels.get("a") or 0)
            b = int(labels.get("b") or 0)
            q = int(labels.get("q") or 0)
            r = int(labels.get("r") or 0)
            plan = column_div_plan(a, b)
            word = str(labels.get("remainder_word") or "remainder")
            claimed = self._eq_row(
                [str(b), "×", str(q), "+", str(r), "=", str(a)],
                step,
                {6},
            )
            too_big = self._eq_row(
                [str(r), ">", str(b)],
                step,
                {0},
            )
            left, right, _bot, _top = _safe_limits()
            max_w = (right - left) * 0.96
            finished = self._div_fact(a, b, plan["quotient"], word, plan["remainder"], step, max_w)
            body = VGroup(claimed, too_big, finished)
            body.arrange(DOWN, buff=step * 0.4)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(body, UP, buff=0.26)
            group = VGroup(title, body)
            self._fit(group)
            too_big.set_opacity(0)
            finished.set_opacity(0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = body
            self.vf_claimed = claimed
            self.vf_too_big = too_big
            self.vf_finished = finished
            self.vf_total = int(plan["quotient"])
            self.vf_answers = {0: finished.vf_mobs[4]}
            self.vf_remainder = finished.vf_remainder
            self.spend(0)
            self.spend(1, too_big.animate.set_opacity(1))
            # The finished quotient sentence is the last line. Write it at the
            # start of that step, then hold, so the caption never sits over a
            # pale or missing digit.
            self.spend_each(
                2,
                [
                    lambda: finished.animate.set_opacity(1),
                    lambda: finished.animate.set_opacity(1),
                    lambda: finished.animate.set_opacity(1),
                    lambda: finished.animate.set_opacity(1),
                ],
            )

        def _construct_div_columns(self, labels):
            step = _ordinal_label_height()
            a = int(labels.get("a") or 0)
            b = int(labels.get("b") or 0)
            plan = column_div_plan(a, b)
            width = int(plan["width"])
            mode = str(labels.get("mode") or "column")
            widest = step * 0.7
            for text in ("8", "0", *(labels.get("headers") or []), str(b), str(plan["remainder"])):
                widest = max(widest, float(self._glyph(str(text), step, 1.0).width))
            col = widest + step * 0.85
            pitch = step * 1.58

            def x_of(place):
                return ((width - 1) / 2.0 - place) * col

            header_names = list(labels.get("headers") or [])
            by_place = {}
            for index, place in enumerate(range(width - 1, -1, -1)):
                by_place[place] = header_names[index] if index < len(header_names) else " "

            header_y = 0.0
            quot_y = -pitch
            bar_y = -1.72 * pitch
            top_y = -2.55 * pitch
            left, right, _bot, _top = _safe_limits()
            max_w = (right - left) * 0.96

            headers = {}
            for place in range(width):
                mob = self._glyph(by_place[place], step, 1.0, self._HEADER)
                mob.move_to([x_of(place), header_y, 0])
                headers[place] = mob

            top_digits = {}
            for place in range(width):
                digit = (a // 10 ** place) % 10
                mob = self._glyph(str(digit), step, 1.0)
                mob.move_to([x_of(place), top_y, 0])
                top_digits[place] = mob

            answers = {}
            written = plan.get("written") or {}
            for place in range(width):
                digit = written.get(place)
                if digit is None:
                    continue
                mob = self._glyph(str(digit), step, 1.0, GREEN)
                mob.move_to([x_of(place), quot_y, 0])
                answers[place] = mob

            divisor = self._glyph(str(b), step, 1.0)
            left_x = x_of(width - 1) - widest / 2.0 - step * 1.15
            divisor.move_to([left_x - step * 0.7, top_y, 0])
            wall = Line(
                [left_x, top_y + step * 0.72, 0],
                [left_x, top_y - step * 0.72, 0],
                color=NAVY,
                stroke_width=5,
            )
            rule = Line(
                [left_x, bar_y, 0],
                [x_of(0) + widest / 2.0 + step * 0.22, bar_y, 0],
                color=NAVY,
                stroke_width=5,
            )

            word = str(labels.get("remainder_word") or "remainder")
            rem_word = self._glyph(word, step, 0.92, GREEN)
            rem_digit = self._glyph(str(plan["remainder"]), step, 1.0, GREEN)
            rem_row = VGroup(rem_word, rem_digit).arrange(RIGHT, buff=step * 0.42)

            notes = []
            note_texts = list(labels.get("notes") or [])
            written_steps = [step_info for step_info in plan["steps"] if step_info.get("write") is not None]
            # Notes follow the written quotient places. A skipped leading place
            # is folded into the first written place.
            folded = []
            pending = ""
            note_i = 0
            for step_info in plan["steps"]:
                text = note_texts[note_i] if note_i < len(note_texts) else ""
                note_i += 1
                if step_info.get("write") is None:
                    pending = text
                    continue
                if pending and text:
                    joiner = ". " if str(labels.get("remainder_word") or "") == "remainder" else "，"
                    if pending.endswith((".", "。", "，")):
                        folded.append(pending + " " + text)
                    else:
                        folded.append(pending + joiner + text)
                else:
                    folded.append(text or pending)
                pending = ""
            if pending:
                folded.append(pending)
            for text in folded:
                if str(text or "").strip():
                    notes.append(self._wrap_label(text, step, 0.92, GOLD, max_w))
                else:
                    notes.append(None)

            fact = self._div_fact(a, b, plan["quotient"], word, plan["remainder"], step, max_w)

            columns = VGroup(
                *headers.values(),
                *answers.values(),
                rule,
                wall,
                divisor,
                *top_digits.values(),
            )
            rem_row.next_to(columns, DOWN, buff=step * 0.32)
            rem_row.set_x(float(columns.get_center()[0]))

            shown_notes = [note for note in notes if note is not None]
            note_group = VGroup(*shown_notes) if shown_notes else None
            if note_group is not None:
                note_group.arrange(DOWN, buff=step * 0.12)
                note_group.next_to(rem_row, DOWN, buff=step * 0.28)
                note_group.set_x(0)
                fact.next_to(note_group, DOWN, buff=step * 0.32)
            else:
                fact.next_to(rem_row, DOWN, buff=step * 0.32)
            fact.set_x(0)

            boxes = {}
            for place, answer in answers.items():
                members = [top_digits[place], answer]
                box = SurroundingRectangle(VGroup(*members), color=GOLD, buff=step * 0.07, stroke_width=6)
                box.set_fill(opacity=0)
                boxes[place] = box

            quot_box = SurroundingRectangle(VGroup(*answers.values()), color=GOLD, buff=step * 0.08, stroke_width=6)
            quot_box.set_fill(opacity=0)

            bits = (
                list(headers.values())
                + list(answers.values())
                + [rule, wall, divisor, rem_row, fact, quot_box]
                + ([note_group] if note_group is not None else [])
                + list(top_digits.values())
                + list(boxes.values())
            )
            grid = VGroup(*bits)
            title = self._glyph(str(labels.get("title") or " "), step, 1.0)
            title.next_to(grid, UP, buff=0.24)
            group = VGroup(title, grid)
            self._fit(group)

            for mob in list(answers.values()) + [rem_row, fact]:
                mob.set_opacity(0)
            for note in notes:
                if note is not None:
                    note.set_opacity(0)
            for box in boxes.values():
                box.set_stroke(opacity=0)
            quot_box.set_stroke(opacity=0)
            self.add(group)
            self.vf_title = title
            self.vf_grid = grid
            self.vf_headers = headers
            self.vf_digits = top_digits
            self.vf_answers = answers
            self.vf_boxes = boxes
            self.vf_quot_box = quot_box
            self.vf_remainder = rem_digit
            self.vf_rem_row = rem_row
            self.vf_notes = notes
            self.vf_fact = fact
            self.vf_divisor = divisor
            self.vf_total = int(plan["quotient"])
            self.vf_width = width
            self.vf_plan = plan
            self.spend(0)

            written_places = [step_info["place"] for step_info in written_steps]
            last_place = written_places[-1] if written_places else 0
            prev = None
            for index, place in enumerate(written_places):
                box = boxes[place]
                answer = answers[place]
                note = notes[index] if index < len(notes) else None
                finishing = place == last_place
                moves = []

                def highlight(box=box, prev=prev):
                    anims = [box.animate.set_stroke(opacity=1)]
                    if prev is not None:
                        anims.append(prev.animate.set_stroke(opacity=0))
                    return AnimationGroup(*anims)

                if finishing:
                    # The finished-quotient sentence can start early in this step.
                    # Write the gold box, the last quotient digit, the remainder,
                    # the note, and the fact in the first move, then hold. Four
                    # equal moves put that write inside the first 25% of the step,
                    # before the caption names the finished quotient.
                    def highlight_and_write_finished(
                        box=box, prev=prev, done=quot_box, answer=answer,
                        rem=rem_row, fact=fact, note=note,
                    ):
                        if prev is not None:
                            prev.set_stroke(opacity=0)
                        box.set_stroke(opacity=0)
                        done.set_stroke(opacity=1)
                        anims = [
                            done.animate.set_stroke(opacity=1),
                            answer.animate.set_opacity(1),
                            rem.animate.set_opacity(1),
                            fact.animate.set_opacity(1),
                        ]
                        if note is not None:
                            anims.append(note.animate.set_opacity(1))
                        return AnimationGroup(*anims)

                    def hold_finished(done=quot_box):
                        return done.animate.set_stroke(opacity=1)

                    moves.append(highlight_and_write_finished)
                    moves.append(hold_finished)
                    moves.append(hold_finished)
                    moves.append(hold_finished)
                else:
                    moves.append(highlight)

                    def write(answer=answer, note=note):
                        anims = [answer.animate.set_opacity(1)]
                        if note is not None:
                            anims.append(note.animate.set_opacity(1))
                        return AnimationGroup(*anims)

                    moves.append(write)
                self.spend_each(1 + index, moves)
                prev = quot_box if finishing else box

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
