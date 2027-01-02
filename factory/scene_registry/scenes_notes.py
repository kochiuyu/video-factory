"""Banknote values, pictograms, and opt-in bar charts."""

from __future__ import annotations

# Static imports for names ruff cannot see through _pull.
from .core import (
    SceneKind,
    _as_int,
    label_lang,
)
from .scenes_lesson import (
    _COIN_VALUES,
    _coin_values,
)
from .scenes_shapes import _shape_heading


from . import core as _core
from . import scenes_count as _scenes_count
from . import scenes_lesson as _scenes_lesson
from . import layout as _layout
from . import scenes_groups as _scenes_groups
from . import scenes_place as _scenes_place
from . import scenes_share as _scenes_share
from . import scenes_shapes as _scenes_shapes
from . import scenes_measure as _scenes_measure
from . import scenes_direction as _scenes_direction

def _pull(mod):
    dest = globals()
    for key, value in vars(mod).items():
        if key.startswith('__') or value is None:
            continue
        dest.setdefault(key, value)

_pull(_core)
_pull(_scenes_count)
_pull(_scenes_lesson)
_pull(_layout)
_pull(_scenes_groups)
_pull(_scenes_place)
_pull(_scenes_share)
_pull(_scenes_shapes)
_pull(_scenes_measure)
_pull(_scenes_direction)


_NOTE_VALUES = (10, 20, 50, 100, 500, 1000)
_NOTE_ITEMS = ("book", "bag", "desk")
_NOTE_PRICES = {(23, 50), (205, 0), (1000, 0)}


def note_words(lang: str) -> dict:
    """On-screen words for labelled note tokens and price tags. Not banknote art."""
    code = label_lang(lang)
    table = {
        "en": {
            "note": "Note",
            "not_real": "Not a real note",
            "same": "Same value",
            "adult": "Ask an adult",
            "book": "Book",
            "bag": "Bag",
            "desk": "Desk",
            "give": "Give",
            "receive": "Receive",
            "dollars_box": "Dollars",
            "cents_box": "Cents",
            "one_way": "One way",
            "cent_word": "cents",
            "dollar_one": "1 dollar",
            "not_pay": "Not payment",
            "dollars": {
                (23, 50): "twenty-three dollars",
                (205, 0): "two hundred and five dollars",
                (1000, 0): "one thousand dollars",
            },
            "cents": {
                (23, 50): "fifty cents",
                (205, 0): "no cents",
                (1000, 0): "no cents",
            },
        },
        "zh": {
            "note": "纸币",
            "not_real": "不是真纸币",
            "same": "同值",
            "adult": "问成人看",
            "book": "书",
            "bag": "书包",
            "desk": "书桌",
            "give": "付出",
            "receive": "接收",
            "dollars_box": "元",
            "cents_box": "分",
            "one_way": "一种",
            "cent_word": "分",
            "dollar_one": "1元",
            "not_pay": "不是付款",
            "dollars": {
                (23, 50): "二十三元",
                (205, 0): "二百零五元",
                (1000, 0): "一千元",
            },
            "cents": {
                (23, 50): "五十分",
                (205, 0): "没有分",
                (1000, 0): "没有分",
            },
        },
        "zh_hk": {
            "note": "紙幣",
            "not_real": "唔係真紙幣",
            "same": "同值",
            "adult": "問大人睇",
            "book": "書",
            "bag": "書包",
            "desk": "書桌",
            "give": "付出",
            "receive": "接收",
            "dollars_box": "蚊",
            "cents_box": "分",
            "one_way": "其中一種",
            "cent_word": "分",
            "dollar_one": "1蚊",
            "not_pay": "唔係付款",
            "dollars": {
                (23, 50): "二十三蚊",
                (205, 0): "二百零五蚊",
                (1000, 0): "一千蚊",
            },
            "cents": {
                (23, 50): "五毫",
                (205, 0): "冇毫",
                (1000, 0): "冇毫",
            },
        },
    }
    return dict(table.get(code) or table["en"])


def _note_values(raw) -> tuple[int, ...] | None:
    if not isinstance(raw, (list, tuple)) or not 1 <= len(raw) <= 6:
        return None
    found = []
    for item in raw:
        number = _as_int(item)
        if number not in _NOTE_VALUES:
            return None
        found.append(number)
    return tuple(found)


_NOTE_CENTS = (1000, 2000, 5000, 10000, 50000, 100000)


def _note_dollars(raw, low: int, high: int) -> tuple[int, ...] | None:
    """Dollar values of labelled notes. An empty list is allowed when low is 0."""
    if raw is None:
        raw = []
    if not isinstance(raw, (list, tuple)) or not low <= len(raw) <= high:
        return None
    found = []
    for item in raw:
        number = _as_int(item)
        if number not in _NOTE_VALUES:
            return None
        found.append(number)
    return tuple(found)


def _money_pieces(raw, limit: int = 8) -> tuple[tuple[str, int], ...] | None:
    """Source pieces are [kind, cents]. Notes and coins stay labelled tokens."""
    if not isinstance(raw, (list, tuple)) or not 1 <= len(raw) <= limit:
        return None
    found = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        kind = str(item[0] or "").strip()
        cents = _as_int(item[1])
        if kind == "note" and cents in _NOTE_CENTS:
            found.append(("note", cents))
        elif kind == "coin" and cents in _COIN_VALUES:
            found.append(("coin", cents))
        else:
            return None
    return tuple(found)


def _piece_cents(pieces: tuple[tuple[str, int], ...]) -> int:
    return sum(cents for _kind, cents in pieces)


class NoteValue(SceneKind):
    """Labelled Hong Kong note-value tokens, or a price tag.

    The tokens are plain cards with a value printed on them. They are not
    drawings of real banknotes. ``coin_row`` stays coins. ``money_change``
    stays dollars and cents. This scene is opt-in.

    ``tray``, ``cents``, ``record``, ``exchange``, and ``pay`` are a further
    opt-in. Omitting them leaves ``row``, ``same``, and ``tag`` unchanged.
    """

    name = "note_value"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        part = str(beat.get("part") or "").strip()
        if part == "row":
            if _note_values(beat.get("values")) is None:
                return ["note_value row needs one to six of $10, $20, $50, $100, $500, and $1000."]
            return []
        if part == "same":
            if _as_int(beat.get("value")) not in _NOTE_VALUES:
                return ["note_value same needs one note value: 10, 20, 50, 100, 500, or 1000."]
            if beat.get("coin") not in (None, True, False):
                return ["note_value coin must be true or omitted."]
            return []
        if part == "tag":
            item = str(beat.get("item") or "").strip()
            pair = (_as_int(beat.get("dollars")), _as_int(beat.get("cents")))
            if item not in _NOTE_ITEMS or pair not in _NOTE_PRICES:
                return ["note_value tag is the book at 23.50, the bag at 205.00, or the desk at 1000.00."]
            if beat.get("whole") not in (None, True, False):
                return ["note_value whole must be true or omitted."]
            return []
        if part == "tray":
            pieces = _money_pieces(beat.get("pieces"), 8)
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            if pieces is None or dollars is None or cents is None:
                return ["note_value tray needs one to eight notes or coins and a dollar-and-cent total."]
            if not 0 <= dollars <= 1000 or not 0 <= cents <= 99:
                return ["note_value tray total is 0 to 1000 dollars and 0 to 99 cents."]
            if _piece_cents(pieces) != dollars * 100 + cents:
                return ["note_value tray total must equal the notes and coins."]
            return []
        if part == "cents":
            coins = _coin_values(beat.get("coins"))
            if coins is None or not 3 <= len(coins) <= 6:
                return ["note_value cents needs three to six coin values, with no total."]
            if any(key in beat for key in ("dollars", "cents", "pieces", "total")):
                return ["note_value cents does not write a total."]
            return []
        if part == "record":
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            value = _as_int(beat.get("value"))
            if (
                dollars is None or cents != 0 or value not in _NOTE_VALUES
                or dollars != value or not 0 <= dollars <= 1000
            ):
                return ["note_value record is one note, that many dollars, and 0 cents."]
            return []
        if part == "exchange":
            give = _note_dollars(beat.get("give"), 1, 6)
            if give is None:
                return ["note_value exchange needs one to six notes in the giving tray."]
            has_receive = "receive" in beat
            has_gap = "gap" in beat or "fixed" in beat
            if has_receive == has_gap:
                return ["note_value exchange uses receive, or fixed and gap, not both."]
            if has_receive:
                receive = _note_dollars(beat.get("receive"), 1, 6)
                if receive is None or sum(receive) != sum(give):
                    return ["note_value exchange receive notes must match the giving total."]
                return []
            fixed = _note_dollars(beat.get("fixed"), 0, 6)
            gap = _note_dollars(beat.get("gap"), 1, 6)
            if fixed is None or gap is None or sum(fixed) + sum(gap) != sum(give):
                return ["note_value exchange gap must make the receiving tray match the giving total."]
            return []
        if part == "pay":
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            pieces = _money_pieces(beat.get("pieces"), 6)
            item = str(beat.get("item") or "book").strip()
            if item not in _NOTE_ITEMS or dollars is None or cents is None or pieces is None:
                return ["note_value pay needs a price and notes or coins that make that price."]
            if not 0 <= dollars <= 1000 or not 0 <= cents <= 99:
                return ["note_value pay price is 0 to 1000 dollars and 0 to 99 cents."]
            if _piece_cents(pieces) != dollars * 100 + cents:
                return ["note_value pay pieces must add up to the price."]
            return []
        return ["note_value part must be row, same, tag, tray, cents, record, exchange, or pay."]

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        words = note_words(code)
        part = str(beat.get("part") or "").strip()
        out = {
            "title": _shape_heading(beat, lang, {
                "en": "Notes and prices",
                "zh": "纸币和标价",
                "zh_hk": "紙幣同標價",
            }),
            "part": part,
            "lang": code,
            "note": words["note"],
            "not_real": words["not_real"],
            "same": words["same"],
            "adult": words["adult"],
        }
        if part == "row":
            out["values"] = list(_note_values(beat.get("values")) or [])
        elif part == "same":
            out["value"] = int(beat.get("value") or 0)
            if beat.get("coin"):
                out["coin"] = True
        elif part == "tag":
            dollars, cents = int(beat.get("dollars") or 0), int(beat.get("cents") or 0)
            item = str(beat.get("item") or "").strip()
            out["item"] = item
            out["item_name"] = words[item]
            out["dollars"] = dollars
            out["cents"] = cents
            out["dollar_words"] = words["dollars"][(dollars, cents)]
            out["cent_words"] = words["cents"][(dollars, cents)]
            if beat.get("whole"):
                out["whole"] = True
        elif part == "tray":
            dollars, cents = int(beat.get("dollars") or 0), int(beat.get("cents") or 0)
            out["pieces"] = [list(piece) for piece in (_money_pieces(beat.get("pieces")) or ())]
            out["dollars"] = dollars
            out["cents"] = cents
            out["total"] = f"${dollars}.{cents:02d}"
        elif part == "cents":
            coins = list(_coin_values(beat.get("coins")) or [])
            out["coins"] = coins
            suffix = words["cent_word"]
            out["first"] = f"{coins[0]} {suffix}" if suffix == "cents" else f"{coins[0]}{suffix}"
            if len(coins) >= 2 and coins[0] + coins[1] == 100:
                out["hundred"] = f"100 {suffix}" if suffix == "cents" else f"100{suffix}"
                out["dollar_one"] = words["dollar_one"]
            else:
                second = coins[1]
                out["hundred"] = f"{second} {suffix}" if suffix == "cents" else f"{second}{suffix}"
            out["rest"] = [
                f"{value} {suffix}" if suffix == "cents" else f"{value}{suffix}"
                for value in coins[2:]
            ]
        elif part == "record":
            out["dollars"] = int(beat.get("dollars") or 0)
            out["cents"] = int(beat.get("cents") or 0)
            out["value"] = int(beat.get("value") or 0)
            out["dollars_box"] = words["dollars_box"]
            out["cents_box"] = words["cents_box"]
        elif part == "exchange":
            give = list(_note_dollars(beat.get("give"), 1, 6) or [])
            out["give"] = give
            out["give_name"] = words["give"]
            out["receive_name"] = words["receive"]
            out["same"] = words["same"]
            if "receive" in beat:
                out["receive"] = list(_note_dollars(beat.get("receive"), 1, 6) or [])
            else:
                fixed = list(_note_dollars(beat.get("fixed"), 0, 6) or [])
                gap = list(_note_dollars(beat.get("gap"), 1, 6) or [])
                out["fixed"] = fixed
                out["gap"] = gap
                out["count"] = str(len(gap))
                shown = fixed + gap
                out["sum_line"] = " + ".join(f"${value}" for value in shown) + f" = ${sum(shown)}"
            if beat.get("aside") == "pay":
                out["not_pay"] = words["not_pay"]
        elif part == "pay":
            dollars, cents = int(beat.get("dollars") or 0), int(beat.get("cents") or 0)
            item = str(beat.get("item") or "book").strip()
            out["item"] = item
            out["item_name"] = words.get(item, item)
            out["dollars"] = dollars
            out["cents"] = cents
            out["price"] = f"${dollars}.{cents:02d}"
            out["pieces"] = [list(piece) for piece in (_money_pieces(beat.get("pieces")) or ())]
            out["one_way"] = words["one_way"]
        return out

    def parameters(self, beat: dict) -> dict:
        part = str(beat.get("part") or "").strip()
        params: dict = {"part": part}
        if part == "row":
            params["values"] = list(_note_values(beat.get("values")) or [])
        elif part == "same":
            value = _as_int(beat.get("value"))
            if value is not None:
                params["value"] = value
            if beat.get("coin"):
                params["coin"] = True
        elif part == "tag":
            params["item"] = str(beat.get("item") or "").strip()
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            if dollars is not None:
                params["dollars"] = dollars
            if cents is not None:
                params["cents"] = cents
            if beat.get("whole"):
                params["whole"] = True
        elif part == "tray":
            params["pieces"] = [list(piece) for piece in (_money_pieces(beat.get("pieces")) or ())]
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            if dollars is not None:
                params["dollars"] = dollars
            if cents is not None:
                params["cents"] = cents
        elif part == "cents":
            params["coins"] = list(_coin_values(beat.get("coins")) or [])
        elif part == "record":
            for key in ("dollars", "cents", "value"):
                number = _as_int(beat.get(key))
                if number is not None:
                    params[key] = number
        elif part == "exchange":
            params["give"] = list(_note_dollars(beat.get("give"), 1, 6) or [])
            if "receive" in beat:
                params["receive"] = list(_note_dollars(beat.get("receive"), 1, 6) or [])
            else:
                params["fixed"] = list(_note_dollars(beat.get("fixed"), 0, 6) or [])
                params["gap"] = list(_note_dollars(beat.get("gap"), 1, 6) or [])
            if beat.get("aside") == "pay":
                params["aside"] = "pay"
        elif part == "pay":
            params["item"] = str(beat.get("item") or "book").strip()
            dollars, cents = _as_int(beat.get("dollars")), _as_int(beat.get("cents"))
            if dollars is not None:
                params["dollars"] = dollars
            if cents is not None:
                params["cents"] = cents
            params["pieces"] = [list(piece) for piece in (_money_pieces(beat.get("pieces")) or ())]
        return params


def _note_cue(spec: dict) -> tuple | None:
    """A takeaway picture of note tokens or one price. None when it is not that picture."""
    if not isinstance(spec, dict):
        return None
    part = str(spec.get("part") or "token").strip()
    if part == "token":
        value = _as_int(spec.get("value"))
        if value not in _NOTE_VALUES:
            return None
        return ("note", "token", value)
    if NoteValue().problems(spec):
        return None
    if part == "row":
        return ("note", "row", tuple(int(value) for value in spec.get("values") or []))
    if part == "same":
        if spec.get("coin"):
            return ("note", "same", int(spec["value"]), True)
        return ("note", "same", int(spec["value"]))
    if part == "tag":
        picture = (
            "note", "tag", str(spec.get("item") or ""),
            int(spec["dollars"]), int(spec["cents"]),
        )
        if spec.get("whole"):
            return picture + (True,)
        return picture
    if part == "tray":
        pieces = _money_pieces(spec.get("pieces"))
        if pieces is None:
            return None
        return ("note", "tray", pieces, int(spec["dollars"]), int(spec["cents"]))
    if part == "cents":
        coins = _coin_values(spec.get("coins"))
        if coins is None:
            return None
        return ("note", "cents", coins)
    if part == "record":
        return (
            "note", "record",
            int(spec["dollars"]), int(spec["cents"]), int(spec["value"]),
        )
    if part == "exchange":
        give = _note_dollars(spec.get("give"), 1, 6)
        if give is None:
            return None
        if "receive" in spec:
            receive = _note_dollars(spec.get("receive"), 1, 6)
            if receive is None:
                return None
            return ("note", "exchange", give, receive)
        fixed = _note_dollars(spec.get("fixed"), 0, 6)
        gap = _note_dollars(spec.get("gap"), 1, 6)
        if fixed is None or gap is None:
            return None
        return ("note", "gap", give, fixed, gap)
    if part == "pay":
        pieces = _money_pieces(spec.get("pieces"), 6)
        if pieces is None:
            return None
        return (
            "note", "pay",
            int(spec["dollars"]), int(spec["cents"]), pieces,
            str(spec.get("item") or "book"),
        )
    return None


_CHART_PARTS = (
    "mixed", "sort", "rows", "title", "labels", "key", "read", "match",
    "tie", "columns", "stack", "both", "sources", "build", "check",
)
_CHART_ALSO = {"sources", "build", "check"}
_CHART_CUE_PARTS = {
    "mixed", "groups", "rows", "columns", "key", "match", "tie", "both", "sources", "title",
}


def _chart_counts(raw):
    """Three category counts, each from 0 to 6. None when the field is not that."""
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        return None
    values = []
    for item in raw:
        number = _as_int(item)
        if number is None or not 0 <= number <= 6:
            return None
        values.append(number)
    return tuple(values)


def _chart_tie(counts) -> bool:
    if counts.count(0) < 1:
        return False
    positive = [count for count in counts if count > 0]
    return len(positive) >= 2 and len(set(positive)) == 1


def _chart_cue_picture(spec: dict) -> tuple | None:
    """A takeaway picture of cards or a pictogram. None when it is not that picture."""
    if not isinstance(spec, dict):
        return None
    part = str(spec.get("part") or "").strip()
    if part not in _CHART_CUE_PARTS:
        return None
    counts = _chart_counts(spec.get("counts"))
    if counts is None:
        return None
    also = ()
    if part == "sources":
        also = _chart_counts(spec.get("also"))
        if also is None or also == counts:
            return None
    elif "also" in spec:
        return None
    if part == "key" and 0 not in counts:
        return None
    if part == "match" and not (counts[0] > counts[1] >= 1):
        return None
    if part == "tie" and not _chart_tie(counts):
        return None
    focus = _as_int(spec.get("focus")) or 0
    if focus not in {0, 1, 2}:
        return None
    if focus:
        return ("chart", part, counts, also, focus)
    return ("chart", part, counts, also)


class Pictogram(SceneKind):
    """Object cards and a one-to-one pictogram. Opt-in.

    Symbols are equal circles. Category labels stay even when a count is 0.
    The key's example circle is not a data item. ``note_value`` and
    ``money_change`` are not used here.
    """

    name = "pictogram"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        part = str(beat.get("part") or "").strip()
        if part not in _CHART_PARTS:
            names = ", ".join(_CHART_PARTS)
            return [f"pictogram part must be one of {names}."]
        counts = _chart_counts(beat.get("counts"))
        if counts is None:
            return ["pictogram counts must be three integers from 0 to 6."]
        focus = _as_int(beat.get("focus")) if "focus" in beat else 0
        if focus is None or focus not in {0, 1, 2}:
            return ["pictogram focus must be 0, 1, or 2."]
        if part == "key" and 0 not in counts:
            return ["pictogram key includes one empty category."]
        if part == "match" and not (counts[0] > counts[1] >= 1):
            return ["pictogram match needs more in the first category than the second."]
        if part == "tie" and not _chart_tie(counts):
            return ["pictogram tie needs two equal categories and one empty category."]
        if part in _CHART_ALSO:
            also = _chart_counts(beat.get("also"))
            if also is None or also == counts:
                return ["pictogram also must be a different triple of counts."]
        elif "also" in beat:
            return ["pictogram also is only for sources, build, and check."]
        if sum(counts) == 0 and part not in _CHART_ALSO:
            return ["pictogram needs at least one card."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        part = str(beat.get("part") or "").strip()
        out = {
            "title": _shape_heading(beat, lang, {
                "en": "Pictogram",
                "zh": "象形图",
                "zh_hk": "象形圖",
            }),
            "part": part,
            "lang": label_lang(lang),
            "counts": list(_chart_counts(beat.get("counts")) or []),
            "focus": _as_int(beat.get("focus")) or 0,
        }
        if part in _CHART_ALSO:
            out["also"] = list(_chart_counts(beat.get("also")) or [])
        return out

    def parameters(self, beat: dict) -> dict:
        part = str(beat.get("part") or "").strip()
        params = {
            "part": part,
            "counts": list(_chart_counts(beat.get("counts")) or []),
        }
        if part in _CHART_ALSO:
            params["also"] = list(_chart_counts(beat.get("also")) or [])
        focus = _as_int(beat.get("focus"))
        if focus:
            params["focus"] = focus
        return params


_BAR_MODES = ("parts", "one", "scales", "compare", "tally", "build")
_BAR_PARTS = {
    "parts": ("bridge", "labels", "rules", "zero", "feature", "pictures"),
    "one": ("find", "intervals", "grow", "read"),
    "scales": ("ticks", "four", "equal", "read"),
    "compare": ("shared", "equal", "diff", "total", "scope"),
    "tally": ("cards", "fives", "table", "walk", "bus", "check"),
    "build": ("fit", "endpoint", "vertical", "horizontal", "both", "check"),
}
_BAR_SCALES = (1, 2, 5)
_BAR_ORIENTS = ("v", "h")
_BAR_MAX_INTERVALS = 6
_BAR_OPEN_MODES = {"compare", "build"}


def _bar_values(raw, scale: int, *, multiples: bool = True):
    """Three frequencies from 0 to six intervals. Old modes keep scale multiples."""
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        return None
    if scale not in _BAR_SCALES:
        return None
    values = []
    for item in raw:
        number = _as_int(item)
        if number is None or number < 0 or number > scale * _BAR_MAX_INTERVALS:
            return None
        if multiples and number % scale:
            return None
        values.append(number)
    return tuple(values)


def _bar_cards(raw):
    if not isinstance(raw, (list, tuple)) or not 1 <= len(raw) <= 24:
        return None
    cards = []
    for item in raw:
        number = _as_int(item)
        if number is None or number not in {0, 1, 2}:
            return None
        cards.append(number)
    return tuple(cards)


def _bar_ticks(raw):
    if raw is None:
        return None
    ticks = _as_int(raw)
    if ticks is None or not 1 <= ticks <= _BAR_MAX_INTERVALS:
        return None
    return ticks


class BarChart(SceneKind):
    """Numbered-scale bar charts. Opt-in.

    ``pictogram`` stays the one-to-one picture chart. This scene draws bars
    against a labelled value axis. Compare, tally, and build modes opt in
    without changing the parts, one, and scales cache keys.
    """

    name = "bar_chart"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        mode = str(beat.get("mode") or "").strip()
        if mode not in _BAR_MODES:
            return ["bar_chart mode must be parts, one, scales, compare, tally, or build."]
        part = str(beat.get("part") or "").strip()
        if part not in _BAR_PARTS[mode]:
            names = ", ".join(_BAR_PARTS[mode])
            return [f"bar_chart {mode} part must be one of {names}."]
        if mode == "tally":
            if _bar_cards(beat.get("cards")) is None:
                return ["bar_chart tally cards must be 1 to 24 category indexes 0, 1, or 2."]
            return []
        scale = _as_int(beat.get("scale"))
        if scale not in _BAR_SCALES:
            return ["bar_chart scale must be 1, 2, or 5."]
        if mode == "one" and scale != 1:
            return ["bar_chart one mode uses scale 1."]
        if mode == "scales" and scale not in {2, 5}:
            return ["bar_chart scales mode uses scale 2 or 5."]
        orientation = str(beat.get("orientation") or "").strip()
        if orientation not in _BAR_ORIENTS:
            return ["bar_chart orientation must be v or h."]
        values = _bar_values(
            beat.get("values"),
            scale,
            multiples=mode not in _BAR_OPEN_MODES,
        )
        if values is None:
            if mode in _BAR_OPEN_MODES:
                return ["bar_chart values must be three frequencies from 0 to six intervals."]
            return ["bar_chart values must be three multiples of the scale, from 0 to six intervals."]
        focus = _as_int(beat.get("focus")) if "focus" in beat else 0
        if focus is None or focus not in {0, 1, 2}:
            return ["bar_chart focus must be 0, 1, or 2."]
        if "compare_to" in beat:
            other = _as_int(beat.get("compare_to"))
            if other is None or other not in {0, 1, 2}:
                return ["bar_chart compare_to must be 0, 1, or 2."]
        if "ticks" in beat and _bar_ticks(beat.get("ticks")) is None:
            return ["bar_chart ticks must be 1 to 6."]
        if part == "zero" and 0 not in values:
            return ["bar_chart zero includes one empty category."]
        if part == "four" and 4 * scale not in values:
            return ["bar_chart four needs one bar of four intervals."]
        if mode == "build" and part == "fit":
            largest = _as_int(beat.get("largest")) if "largest" in beat else max(values)
            if largest is None or largest < 1:
                return ["bar_chart fit needs a largest frequency."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        mode = str(beat.get("mode") or "").strip()
        scale = _as_int(beat.get("scale")) or 1
        titles = {
            "parts": {"en": "From pictures to bars", "zh": "由象形图到棒形图", "zh_hk": "由象形圖到棒形圖"},
            "one": {"en": "Read one unit per interval", "zh": "每格一个单位", "zh_hk": "每格一個單位"},
            "scales": {"en": "Read scales of two and five", "zh": "读每格二或五的刻度", "zh_hk": "讀每格二或五的刻度"},
            "compare": {"en": "Compare the data", "zh": "比较资料", "zh_hk": "比較資料"},
            "tally": {"en": "Collect, tally and make a table", "zh": "收集、画记及制表", "zh_hk": "收集、畫記及製表"},
            "build": {"en": "Choose a scale and construct", "zh": "选刻度并制图", "zh_hk": "選刻度並製圖"},
        }
        out = {
            "title": _shape_heading(beat, lang, titles.get(mode) or titles["parts"]),
            "mode": mode,
            "part": str(beat.get("part") or "").strip(),
            "lang": label_lang(lang),
            "scale": scale,
            "orientation": str(beat.get("orientation") or "v").strip(),
            "values": list(
                _bar_values(
                    beat.get("values"),
                    scale,
                    multiples=mode not in _BAR_OPEN_MODES,
                )
                or []
            ),
            "focus": _as_int(beat.get("focus")) or 0,
        }
        if mode == "tally":
            cards = list(_bar_cards(beat.get("cards")) or [])
            out["cards"] = cards
            counts = [0, 0, 0]
            for item in cards:
                counts[item] += 1
            out["values"] = counts
        if "compare_to" in beat:
            out["compare_to"] = _as_int(beat.get("compare_to")) or 0
        ticks = _bar_ticks(beat.get("ticks")) if "ticks" in beat else None
        if ticks is not None:
            out["ticks"] = ticks
        if "largest" in beat:
            out["largest"] = _as_int(beat.get("largest")) or 0
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        part = str(beat.get("part") or "").strip()
        if mode == "tally":
            return {
                "mode": mode,
                "part": part,
                "cards": list(_bar_cards(beat.get("cards")) or []),
            }
        scale = _as_int(beat.get("scale")) or 1
        kept = {
            "mode": mode,
            "part": part,
            "scale": scale,
            "orientation": str(beat.get("orientation") or "").strip(),
            "values": list(
                _bar_values(
                    beat.get("values"),
                    scale,
                    multiples=mode not in _BAR_OPEN_MODES,
                )
                or []
            ),
        }
        focus = _as_int(beat.get("focus"))
        if focus:
            kept["focus"] = focus
        if mode in _BAR_OPEN_MODES or mode == "compare":
            other = _as_int(beat.get("compare_to")) if "compare_to" in beat else None
            if other is not None:
                kept["compare_to"] = other
            ticks = _bar_ticks(beat.get("ticks")) if "ticks" in beat else None
            if ticks is not None:
                kept["ticks"] = ticks
            if "largest" in beat:
                kept["largest"] = _as_int(beat.get("largest")) or 0
        return kept

