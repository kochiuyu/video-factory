"""Manim drawings for measure, money, time, and pictograms."""

from __future__ import annotations

from .primitives import (
    _place_shape,
    _reveal_everyday,
    _reveal_money,
    _shape_title,
    styled,
)



def _pull(mod):
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith("__") or key == "_pull":
            continue
        dest.setdefault(key, value)


def _ensure_scenes() -> None:
    """Import Manim and define scene classes. Called at render time."""
    g = globals()
    if g.get("_SCENES_READY"):
        return
    from .primitives import _Board
    g["_Board"] = _Board
    from . import primitives as _primitives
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
