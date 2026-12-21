#!/usr/bin/env python3
"""Registry of parameterised animated scenes.

Drawing stays in the ``anim`` package and imports Manim only when a lesson renders.
This module checks the YAML and builds the on-screen label table. Importing
it does not import Manim, so slide lessons never need the optional install.

Add a scene in four steps:

1. Subclass :class:`SceneKind`. Set ``name`` and ``steps``. Implement
   ``problems`` (parameter errors), ``labels`` (per-language on-screen
   strings), and ``parameters`` (values stored in the cache key).
2. ``register`` an instance. Order in :data:`REGISTRY` is the documented order.
3. Draw the scene in ``anim._scene_types`` under the same ``name``. One
   narration line (``s1``, ``s2``, …) is one motion. ``steps`` is how many.
4. Add the YAML fields and an example to ``docs/ANIMATED_SCENES.md``.

``title_card`` and ``takeaway`` are slide visuals. They are not in this
registry. A beat chooses one or the other with ``visual``.
"""

from __future__ import annotations


def label_lang(lang: str) -> str:
    """On-screen language: en, zh (简体), or zh_hk (繁體)."""
    key = str(lang or "en").strip().lower().replace("-", "_")
    if key in {"zh_hk", "hk", "yue", "zh_yue"}:
        return "zh_hk"
    if key in {"zh", "zh_cn", "zhcn", "zh_hans", "cmn"}:
        return "zh"
    return "en"


def _as_int(value):
    """YAML integer, or None when the field is missing or not a whole number."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if text.startswith(("+", "-")):
            rest = text[1:]
            if rest.isdigit():
                return int(text)
            return None
        if text.isdigit():
            return int(text)
    return None


def en_ordinal(n: int) -> str:
    """1st, 2nd, 3rd, 4th, including the teens."""
    n = int(n)
    if 10 <= (n % 100) <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def zh_cardinal(n: int) -> str:
    """一 … 二十. Used inside 第一, 第二, and the spoken count labels."""
    n = int(n)
    digits = "零一二三四五六七八九"
    if n < 10:
        return digits[n]
    if n == 10:
        return "十"
    if n < 20:
        return "十" + digits[n - 10]
    if n == 20:
        return "二十"
    return str(n)


def zh_ordinal(n: int) -> str:
    return "第" + zh_cardinal(n)


def ordinal_word(lang: str, n: int) -> str:
    if label_lang(lang) == "en":
        return en_ordinal(n)
    return zh_ordinal(n)


def ordinal_visits(n: int, mark: int, direction: str, mode: str) -> list[int]:
    """0-based token indexes in the order they are counted.

    ``mark`` is 1-based from the left, so the same token stays put when the
    count starts at the other end. ``mode`` ``total`` visits every token.
    ``ordinal`` stops on the marked token.
    """
    order = list(range(int(n)))
    if str(direction) == "right":
        order.reverse()
    if str(mode) == "total":
        return order
    return order[: order.index(int(mark) - 1) + 1]


def crosses_ten(start: int, end: int) -> bool:
    """True when a hop from start to end passes the 10 boundary."""
    lo, hi = (start, end) if start <= end else (end, start)
    return lo < 10 < hi


def _copy(lang: str) -> dict[str, str]:
    """On-screen phrases. zh is 简体. zh_hk is 繁體, including spoken Cantonese."""
    table = {
        "en": {
            "ten_title": "A ten and some ones",
            "one_ten": "one ten",
            "two_tens": "two tens",
            "ones": "{n} ones",
            "make_title": "Make ten",
            "full_frame": "A full frame is one ten",
            "count_title": "Count each one",
            "touch_once": "Touch once",
            "how_many": "How many?",
            "last_number": "The last number",
            "still": "Still {n}",
            "moved": "Same counters",
            "empty_tray": "Empty tray",
            "zero_word": "zero",
            "on_title": "Count on",
            "back_title": "Count back",
            "one_more": "One more",
            "one_less": "One less",
            "cross_ten": "Cross ten",
            "start_at": "Start at {n}",
            "grade": "P1",
            "place_title": "Which place?",
            "how_many_title": "How many?",
            "from_left": "From the left",
            "from_right": "From the right",
            "pair_title": "Make pairs",
            "none_left": "All in pairs",
            "one_left": "One left over",
            "even_word": "Even",
            "odd_word": "Odd",
            "part_title": "Two parts",
        },
        "zh": {
            "ten_title": "一个十和一些一",
            "one_ten": "一个十",
            "two_tens": "两个十",
            "ones": "{n}个一",
            "make_title": "凑成十",
            "full_frame": "满框就是一个十",
            "count_title": "逐个点清楚",
            "touch_once": "每个只点一次",
            "how_many": "有几个？",
            "last_number": "最后的数",
            "still": "还是{n}个",
            "moved": "还是这些",
            "empty_tray": "空盘",
            "zero_word": "零",
            "on_title": "接着数",
            "back_title": "倒着数",
            "one_more": "多一个",
            "one_less": "少一个",
            "cross_ten": "跨过十",
            "start_at": "从{n}开始",
            "grade": "小一",
            "place_title": "第几个？",
            "how_many_title": "有多少个？",
            "from_left": "从左边",
            "from_right": "从右边",
            "pair_title": "两个配成一对",
            "none_left": "全部配成对",
            "one_left": "剩下一个",
            "even_word": "双数",
            "odd_word": "单数",
            "part_title": "两部分",
        },
        "zh_hk": {
            "ten_title": "一個十和一些一",
            "one_ten": "一個十",
            "two_tens": "兩個十",
            "ones": "{n}個一",
            "make_title": "湊成十",
            "full_frame": "滿框就係一個十",
            "count_title": "逐個指清楚",
            "touch_once": "每個只指一次",
            "how_many": "有幾多個？",
            "last_number": "最後嘅數",
            "still": "仲係{n}個",
            "moved": "仲係呢啲",
            "empty_tray": "空盤",
            "zero_word": "零",
            "on_title": "順住數",
            "back_title": "倒轉數",
            "one_more": "多一個",
            "one_less": "少一個",
            "cross_ten": "跨過十",
            "start_at": "由{n}開始",
            "grade": "小一",
            "place_title": "第幾個？",
            "how_many_title": "有幾多個？",
            "from_left": "由左邊",
            "from_right": "由右邊",
            "pair_title": "兩個配成一對",
            "none_left": "全部配成對",
            "one_left": "剩低一個",
            "even_word": "雙數",
            "odd_word": "單數",
            "part_title": "兩部分",
        },
    }
    return table[label_lang(lang)]


class SceneKind:
    """One parameterised scene. Subclasses validate, label, and name parameters."""

    name = ""
    steps = 3

    def step_count(self, beat: dict) -> int:
        return self.steps

    def problems(self, beat: dict) -> list[str]:
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        return {}

    def parameters(self, beat: dict) -> dict:
        """JSON-friendly values that change the picture. Included in the cache key."""
        return {}


REGISTRY: dict[str, SceneKind] = {}
# Filled by scene_registry.__init__ after every kind is registered.
SCENES: tuple[str, ...] = ()
STEP_COUNTS: dict[str, int] = {}


def register(kind: SceneKind) -> SceneKind:
    REGISTRY[kind.name] = kind
    return kind


def _filled(beat: dict, suffix: str, n: int) -> list[str]:
    missing = []
    for i in range(1, n + 1):
        key = f"s{i}_{suffix}"
        if not str(beat.get(key) or "").strip():
            missing.append(key)
    return missing

