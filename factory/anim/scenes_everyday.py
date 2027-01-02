"""Manim drawings for measure, money, time, and pictograms."""

from __future__ import annotations

from .primitives import (
    _Board,
    _place_shape,
    _reveal_everyday,
    _reveal_money,
    _shape_title,
    styled,
)


from . import primitives as _primitives

def _pull(mod):
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith("__") or key == "_pull":
            continue
        dest.setdefault(key, value)

_pull(_primitives)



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


class BarChart(_Board):
    """Numbered-scale bar chart. Three spoken lines.

    Existing pictogram lessons are not drawn here. Compare, tally, and
    build modes share this board and leave earlier cache keys unchanged.
    """

    def construct(self):
        from bar_chart_draw import bar_board

        labels = self.vf_labels
        latin, cjk = self.vf_fonts
        title = _shape_title(labels.get("title") or "", latin, cjk)

        def write(text, size=32, latin=latin, cjk=cjk):
            return styled(str(text), latin, cjk, size)

        picture = bar_board(labels, write)
        for mob in list(picture.vf_later) + list(picture.vf_last):
            mob.set_opacity(0)
        _place_shape(self, title, picture, grow=False)
        self.spend(0)
        hidden = [mob.animate.set_opacity(0) for mob in list(getattr(picture, "vf_hide", []) or [])]
        later = hidden + [mob.animate.set_opacity(1) for mob in picture.vf_later]
        if later:
            self.spend(1, *later)
        else:
            self.spend(1)
        last = [mob.animate.set_opacity(1) for mob in picture.vf_last]
        if last:
            self.spend(2, *last)
        else:
            self.spend(2)
        self.vf_title = title
        self.vf_picture = picture
        self.vf_labels = list(getattr(picture, "vf_labels", []) or [])
        self.vf_mode = str(labels.get("mode") or "")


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


class CapacityJug(_Board):
    """Capacity meaning, pouring, cupfuls, litres, scales, or records. Three spoken lines."""

    def construct(self):
        from capacity_draw import capacity_board, set_water_fill

        labels = self.vf_labels
        latin, cjk = self.vf_fonts
        title = _shape_title(labels.get("title") or "", latin, cjk)

        def write(text, size=32, latin=latin, cjk=cjk):
            return styled(str(text), latin, cjk, size)

        picture = capacity_board(labels, write)
        for jug, fill in list(getattr(picture, "vf_start_fills", []) or []):
            set_water_fill(jug, fill)
        for mob in list(picture.vf_later) + list(picture.vf_last):
            mob.set_opacity(0)
        _place_shape(self, title, picture, grow=False)
        self.spend(0)
        water_anims = []
        for jug, fill in list(getattr(picture, "vf_fills", []) or []):
            target = jug.copy()
            set_water_fill(target, fill)
            water_anims.append(jug.vf_water.animate.become(target.vf_water))
        hidden = [mob.animate.set_opacity(0) for mob in list(getattr(picture, "vf_hide", []) or [])]
        later = hidden + [mob.animate.set_opacity(1) for mob in picture.vf_later]
        step1 = water_anims + later
        if step1:
            self.spend(1, *step1)
        else:
            self.spend(1)
        last = [mob.animate.set_opacity(1) for mob in picture.vf_last]
        if last:
            self.spend(2, *last)
        else:
            self.spend(2)
        self.vf_title = title
        self.vf_picture = picture
        self.vf_labels = list(getattr(picture, "vf_labels", []) or [])
        self.vf_mode = str(labels.get("mode") or "")


class WeightScale(_Board):
    """Weight meaning, a beam balance, equal-weight units, grams, scales, or records. Three spoken lines."""

    def construct(self):
        from weight_scale_draw import weight_board

        labels = self.vf_labels
        latin, cjk = self.vf_fonts
        title = _shape_title(labels.get("title") or "", latin, cjk)

        def write(text, size=32, latin=latin, cjk=cjk):
            return styled(str(text), latin, cjk, size)

        picture = weight_board(labels, write)
        for mob in list(picture.vf_later) + list(picture.vf_last):
            mob.set_opacity(0)
        _place_shape(self, title, picture, grow=False)
        self.spend(0)
        hidden = [mob.animate.set_opacity(0) for mob in list(getattr(picture, "vf_hide", []) or [])]
        later = hidden + [mob.animate.set_opacity(1) for mob in picture.vf_later]
        if later:
            self.spend(1, *later)
        else:
            self.spend(1)
        last = [mob.animate.set_opacity(1) for mob in picture.vf_last]
        if last:
            self.spend(2, *last)
        else:
            self.spend(2)
        self.vf_title = title
        self.vf_picture = picture
        self.vf_labels = list(getattr(picture, "vf_labels", []) or [])
        self.vf_mode = str(labels.get("mode") or "")
