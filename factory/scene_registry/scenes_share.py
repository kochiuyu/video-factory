"""Equal groups, money change, and share groups."""

from __future__ import annotations

from typing import Any

# Static imports for names ruff cannot see through _pull.
from .core import (
    SceneKind,
    _as_int,
    label_lang,
)
from .scenes_lesson import _span
from .scenes_groups import (
    _sum_tokens,
    _times_tokens,
    equal_groups_plan,
    equal_groups_problems,
)


from . import core as _core
from . import scenes_count as _scenes_count
from . import scenes_lesson as _scenes_lesson
from . import layout as _layout
from . import scenes_groups as _scenes_groups
from . import scenes_place as _scenes_place

def _pull(mod: Any) -> None:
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


def _field_int(beat: dict, key: str) -> int:
    raw: Any = beat.get(key)
    return int(raw)


def _equal_phrase(lang: str) -> dict[str, str]:
    """On-screen words for ``equal_groups``. zh is 简体. zh_hk is 繁體."""
    table = {
        "en": {
            "groups": "Equal groups",
            "unequal": "Not equal",
            "rearrange": "Same counters",
            "write": "Multiply",
            "contrast": "Not this sum",
            "count": "Rows and columns",
            "turn": "Turn the array",
            "pair": "Same product",
            "facts": "Build the fact",
            "n_groups": "{n} groups",
            "n_each": "{n} in each",
            "not_equal": "Not equal",
            "still": "Still {n}",
            "equal_now": "Equal now",
            "product": "product",
            "multiply": "× sign",
            "not_this": "Not this",
            "same": "Same product",
            "n_rows": "{n} rows",
            "n_cols": "{n} columns",
            "in_row": "{n} in each row",
            "in_col": "{n} in each column",
            "same_counters": "Same counters",
            "add_group": "Add one group",
            "parts": "Two parts",
            "story": "The story",
            "split": "Two parts",
            "double": "Double",
            "remove": "Take away",
            "remove_group": "Take away one group",
            "remove_groups": "Take away {n} groups",
            "not_one": "Not one counter",
            "add_n": "Add {n}",
            "whole": "Whole group",
            "fact": "The fact",
            "one_group": "1 group",
            "one_row": "1 row",
            "one_col": "1 column",
            "empty_groups": "Empty groups",
            "no_groups": "No groups",
            "zero_contrast": "Not adding zero",
            "empty": "Empty",
            "none": "No trays taken",
            "would": "Each would hold {n}",
            "not_same": "Not the same",
            "known": "Known facts",
            "table": "One row",
            "blank_title": "Blank products",
            "counted": "Counted",
            "derived": "Derived",
            "recalled": "Recalled",
            "looked": "Looked up",
            "same_marks": "Same marks",
            "range": "2 × 2 to 10 × 10",
            "sections": "A small part",
        },
        "zh": {
            "groups": "等量分组",
            "unequal": "各组不同",
            "rearrange": "还是这些",
            "write": "乘法",
            "contrast": "不是相加",
            "count": "行和列",
            "turn": "转动排列",
            "pair": "积相同",
            "facts": "建立算式",
            "n_groups": "{n}组",
            "n_each": "每组{n}个",
            "not_equal": "不相等",
            "still": "还是{n}",
            "equal_now": "现在相等",
            "product": "积",
            "multiply": "乘号",
            "not_this": "不是相加",
            "same": "积相同",
            "n_rows": "{n}行",
            "n_cols": "{n}列",
            "in_row": "每行{n}个",
            "in_col": "每列{n}个",
            "same_counters": "还是这些",
            "add_group": "再加一组",
            "parts": "分成两部分",
            "story": "这个情境",
            "split": "分成两部分",
            "double": "加倍",
            "remove": "拿走",
            "remove_group": "拿走整组",
            "remove_groups": "拿走{n}组",
            "not_one": "不是一个",
            "add_n": "加{n}",
            "whole": "整组",
            "fact": "这条算式",
            "one_group": "1组",
            "one_row": "1行",
            "one_col": "1列",
            "empty_groups": "空组",
            "no_groups": "没有组",
            "zero_contrast": "不是加零",
            "empty": "空",
            "none": "没有取盘",
            "would": "每盘原定{n}个",
            "not_same": "不一样",
            "known": "已知算式",
            "table": "一行",
            "blank_title": "积先留空",
            "counted": "点算",
            "derived": "推算",
            "recalled": "记得",
            "looked": "查表",
            "same_marks": "分数不变",
            "range": "2 × 2到10 × 10",
            "sections": "一小部分",
        },
        "zh_hk": {
            "groups": "等量分組",
            "unequal": "各組唔同",
            "rearrange": "仲係呢啲",
            "write": "乘法",
            "contrast": "唔係相加",
            "count": "行同列",
            "turn": "轉動排列",
            "pair": "積相同",
            "facts": "建立算式",
            "n_groups": "{n}組",
            "n_each": "每組{n}個",
            "not_equal": "唔相等",
            "still": "仲係{n}",
            "equal_now": "而家相等",
            "product": "積",
            "multiply": "乘號",
            "not_this": "唔係相加",
            "same": "積相同",
            "n_rows": "{n}行",
            "n_cols": "{n}列",
            "in_row": "每行{n}個",
            "in_col": "每列{n}個",
            "same_counters": "仲係呢啲",
            "add_group": "再加一組",
            "parts": "分成兩部分",
            "story": "呢個情境",
            "split": "分成兩部分",
            "double": "加倍",
            "remove": "攞走",
            "remove_group": "攞走成組",
            "remove_groups": "攞走{n}組",
            "not_one": "唔係一個",
            "add_n": "加{n}",
            "whole": "成組",
            "fact": "呢條算式",
            "one_group": "1組",
            "one_row": "1行",
            "one_col": "1列",
            "empty_groups": "空組",
            "no_groups": "冇組",
            "zero_contrast": "唔係加零",
            "empty": "空",
            "none": "沒有取盤",
            "would": "每盤原定{n}個",
            "not_same": "唔同",
            "known": "已知算式",
            "table": "一行",
            "blank_title": "積先留空",
            "counted": "點算",
            "derived": "推算",
            "recalled": "記得",
            "looked": "查表",
            "same_marks": "分數不變",
            "range": "2 × 2到10 × 10",
            "sections": "一小部分",
        },
    }
    return table[label_lang(lang)]


def _count_word(copy: dict, n: int, many: str, one: str) -> str:
    """Plural label for 2–10. The singular form is only used when the count is 1."""
    if int(n) == 1:
        return copy[one]
    return copy[many].format(n=int(n))


def _equal_text(beat: dict, stem: str, lang: str) -> str:
    """A lesson-authored line for one language. Empty when that field is omitted."""
    code = label_lang(lang)
    return str((beat or {}).get(f"{stem}_{code}") or "").strip()


class EqualGroups(SceneKind):
    """Equal groups, a story, a fact split, a multiplication sentence, an array, or a fact family.

    ``number_blocks`` mode ``groups`` is unchanged. Pictures for P2-NUM-12 to
    P2-NUM-15 keep the same fields and the same limits they already use.

    ``mode`` ``groups`` takes ``groups`` (1–10) and ``each`` (1–10), at most 40
    counters. A 1 is one tray, or one counter in a tray. Counts from 2 to 10
    draw the same picture as before. ``unequal`` takes ``counts`` (2–5 trays,
    1–10 each, not all equal, total at most 20). ``rearrange`` takes those
    counts and ``each``, which must divide the total and make a different
    grouping. ``sentence`` takes ``groups`` (2–6), ``each`` (1–10), and
    ``action`` ``write``, ``contrast``, or ``story``. ``story`` may set
    ``left_*``, ``right_*``, and ``unit_*`` so the two factors and the total
    carry a unit. ``array`` takes ``rows`` (1–10), ``cols`` (1–10), at most 80
    counters, and ``action`` ``count``, ``turn``, ``pair``, ``parts``,
    ``fact``, or ``story``. A row or column of 1 is legal, including a turn
    that connects 1 × n with n × 1. ``fact`` writes one product. ``story``
    uses the same unit labels as a sentence story. ``parts`` also takes
    ``k``, the first part's row count. ``facts`` takes ``each`` (1–10),
    ``groups`` (1–10), and ``more`` (0 or 1). The finished set stays within
    10 groups and 100 counters. ``action: neighbour`` adds one group and
    writes the bridge sum instead of skip-counting. ``split`` takes ``a``
    groups of ``b``, ``k``, and ``op`` ``+`` or ``-``. ``+`` builds ``k``
    groups and ``a - k`` groups. ``-`` starts from ``k`` groups and removes
    ``k - a`` whole groups. A double is a ``+`` split whose two parts are
    equal. ``zero`` draws n empty trays (``each: 0``) or no trays
    (``groups: 0``), including 0 × 0. ``action: contrast`` puts n × 0 = 0
    beside n + 0 = n. ``table`` draws 1 to 4 cells, with blank products,
    a swapped pair, or method labels. Three spoken lines.
    """

    name = "equal_groups"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        return equal_groups_problems(beat)

    def labels(self, beat: dict, lang: str) -> dict:
        if equal_groups_problems(beat):
            return {"title": "", "mode": str(beat.get("mode") or "").strip()}
        plan = equal_groups_plan(beat)
        copy = _equal_phrase(lang)
        mode = plan["mode"]
        action = str(plan.get("action") or "")
        title_key = action if mode in {"sentence", "array"} else mode
        out: dict[str, Any] = dict(plan)
        out["title"] = copy[title_key] if title_key in copy else copy["groups"]
        group_n = plan.get("groups")
        if not group_n:
            group_n = len(plan.get("counts") or [])
        out["groups_label"] = _count_word(copy, int(group_n or 0), "n_groups", "one_group")
        out["each_label"] = copy["n_each"].format(n=plan.get("each") or 0)
        out["not_equal"] = copy["not_equal"]
        out["still"] = copy["still"].format(n=plan.get("total") or 0)
        out["equal_now"] = copy["equal_now"]
        out["product"] = copy["product"]
        out["multiply"] = copy["multiply"]
        out["not_this"] = copy["not_this"]
        out["same"] = copy["same"]
        out["same_counters"] = copy["same_counters"]
        out["add_group"] = copy["add_group"]
        if mode == "array":
            out["rows_label"] = _count_word(copy, plan["rows"], "n_rows", "one_row")
            out["cols_label"] = _count_word(copy, plan["cols"], "n_cols", "one_col")
            out["in_row"] = copy["in_row"].format(n=plan["cols"])
            out["in_col"] = copy["in_col"].format(n=plan["rows"])
            out["turned_rows_label"] = _count_word(copy, plan["turned_rows"], "n_rows", "one_row")
            out["turned_in_row"] = copy["in_row"].format(n=plan["turned_cols"])
        if mode == "sentence":
            out["add_tokens"] = _sum_tokens(plan["addends"], plan["total"])
            out["times_tokens"] = _times_tokens(plan["times"])
            out["swap_tokens"] = _times_tokens(plan["swapped"])
            out["plus_tokens"] = _sum_tokens(plan["plus"][:2], plan["plus"][2])
        if mode == "array" and action in {"turn", "pair", "parts", "fact", "story"}:
            out["times_tokens"] = _times_tokens([plan["rows"], plan["cols"], plan["total"]])
        if mode == "array" and action in {"turn", "pair", "parts", "story"}:
            out["swap_tokens"] = _times_tokens([plan["cols"], plan["rows"], plan["total"]])
        if mode == "array" and action == "parts":
            out["sum_tokens"] = _sum_tokens(plan["sum"][:2], plan["sum"][2])
            out["part1_label"] = str(plan["part1"])
            out["part2_label"] = str(plan["part2"])
        if mode == "sentence" and action == "story":
            left = _equal_text(beat, "left", lang)
            right = _equal_text(beat, "right", lang)
            unit = _equal_text(beat, "unit", lang)
            if left:
                out["groups_label"] = left
            if right:
                out["each_label"] = right
            out["unit_label"] = unit or str(plan.get("total") or "")
            out["title"] = copy["story"]
        if mode == "array" and action == "story":
            left = _equal_text(beat, "left", lang)
            right = _equal_text(beat, "right", lang)
            unit = _equal_text(beat, "unit", lang)
            if left:
                out["groups_label"] = left
            else:
                out["groups_label"] = out.get("rows_label") or ""
            if right:
                out["each_label"] = right
            else:
                out["each_label"] = out.get("in_row") or ""
            out["unit_label"] = unit or str(plan.get("total") or "")
            out["title"] = copy["story"]
        if mode == "facts":
            out["fact_tokens"] = _times_tokens(plan["fact"])
            out["next_tokens"] = _times_tokens(plan["next_fact"])
            if plan.get("action") == "neighbour":
                out["bridge_tokens"] = _sum_tokens(plan["bridge"][:2], plan["bridge"][2])
                out["add_n"] = copy["add_n"].format(n=plan["each"])
        if mode == "split":
            if plan["op"] == "-":
                out["title"] = copy["remove"]
            else:
                out["title"] = copy["double"] if plan.get("double") else copy["split"]
            out["part1_label"] = str(plan["part1"])
            out["part2_label"] = str(plan["part2"])
            out["fact_tokens"] = _times_tokens(plan["fact"])
            out["double_label"] = copy["double"]
            out["whole"] = copy["whole"]
            out["not_one"] = copy["not_one"]
            if plan["op"] == "+":
                out["sum_tokens"] = _sum_tokens(plan["sum"][:2], plan["sum"][2])
            else:
                out["start_tokens"] = _times_tokens(plan["start_fact"])
                out["minus_tokens"] = [str(plan["minus"][0]), "−", str(plan["minus"][1]), "=", str(plan["minus"][2])]
                drop = int(plan["drop"])
                out["remove_label"] = copy["remove_group"] if drop == 1 else copy["remove_groups"].format(n=drop)
        if mode == "zero":
            if action == "contrast":
                out["title"] = copy["zero_contrast"]
            elif int(plan.get("groups") or 0) == 0:
                out["title"] = copy["no_groups"]
            else:
                out["title"] = copy["empty_groups"]
            out["empty"] = copy["empty"]
            out["none"] = copy["none"]
            out["not_same"] = copy["not_same"]
            out["times_tokens"] = _times_tokens(plan["times"])
            if plan.get("plus"):
                out["plus_tokens"] = _sum_tokens(plan["plus"][:2], plan["plus"][2])
            if int(plan.get("groups") or 0) == 0:
                if int(plan.get("each") or 0) == 0:
                    out["would"] = copy["n_each"].format(n=0)
                else:
                    out["would"] = copy["would"].format(n=plan["each"])
            else:
                out["groups_label"] = _count_word(copy, int(plan["groups"]), "n_groups", "one_group")
                out["each_label"] = copy["n_each"].format(n=0)
        if mode == "table":
            if action == "blank":
                out["title"] = copy["blank_title"]
            elif action == "pairs":
                out["title"] = copy["sections"]
            elif action == "track":
                out["title"] = copy["known"]
            else:
                out["title"] = copy["table"]
            out["methods_labels"] = [copy["counted"], copy["derived"], copy["recalled"], copy["looked"]]
            out["same_marks"] = copy["same_marks"]
            out["range"] = copy["range"]
            out["sections"] = copy["sections"]
        if mode == "unequal":
            out["groups_label"] = copy["n_groups"].format(n=len(plan["counts"]))
        if mode == "rearrange":
            out["groups_label"] = copy["n_groups"].format(n=plan["groups"])
            out["each_label"] = copy["n_each"].format(n=plan["each"])
        return out

    def parameters(self, beat: dict) -> dict:
        if equal_groups_problems(beat):
            return {"mode": str(beat.get("mode") or "").strip()}
        plan = equal_groups_plan(beat)
        kept = (
            "mode", "action", "groups", "each", "counts", "rows", "cols",
            "more", "total", "a", "b", "k", "op", "kinds", "round", "square",
        )
        return {key: plan[key] for key in kept if key in plan}


def _money_pair(raw: Any, cents_max: int) -> tuple[int, int] | None:
    """Dollars and cents. Cents may pass 99 only when one dollar was renamed."""
    if isinstance(raw, bool) or not isinstance(raw, (list, tuple)) or len(raw) != 2:
        return None
    dollars, cents = _as_int(raw[0]), _as_int(raw[1])
    if dollars is None or cents is None:
        return None
    if not 0 <= dollars <= 999 or not 0 <= cents <= cents_max:
        return None
    return dollars, cents


def _money_value(pair: tuple[int, int]) -> int:
    return pair[0] * 100 + pair[1]


def _money_add(left: tuple[int, int], right: tuple[int, int]) -> tuple[int, int]:
    total = _money_value(left) + _money_value(right)
    return total // 100, total % 100


def _one_dollar_rename(before: tuple[int, int], after: tuple[int, int]) -> bool:
    """1 dollar becomes 100 cents. The amount of money stays the same."""
    return after[0] == before[0] - 1 and after[1] == before[1] + 100


def money_change_plan(beat: dict) -> dict[str, Any]:
    """Numbers ``money_change`` draws. The beat must already be valid."""
    part = str(beat.get("part") or "").strip()
    if part == "change":
        paid = _money_pair(beat.get("paid"), 99)
        price = _money_pair(beat.get("price"), 99)
        regroup = _money_pair(beat.get("regroup"), 199)
        left = _money_pair(beat.get("left"), 99)
        assert paid and price and regroup and left
        return {"part": part, "paid": paid, "price": price, "regroup": regroup, "left": left}
    if part == "count":
        price = _money_pair(beat.get("price"), 99)
        paid = _money_pair(beat.get("paid"), 99)
        hops_raw = beat.get("hops") or []
        hops = [_money_pair(item, 99) for item in hops_raw]
        assert price and paid and len(hops) == 2 and all(hops)
        hop0, hop1 = hops[0], hops[1]
        assert hop0 is not None and hop1 is not None
        first = _money_add(price, hop0)
        change = _money_add(hop0, hop1)
        return {
            "part": part,
            "price": price,
            "hops": [hop0, hop1],
            "paid": paid,
            "reach": [first, paid],
            "change": change,
        }
    start = _money_pair(beat.get("start"), 99)
    first_spend = _money_pair(beat.get("first"), 99)
    after = _money_pair(beat.get("after"), 99)
    regroup = _money_pair(beat.get("regroup"), 199)
    second = _money_pair(beat.get("second"), 99)
    left = _money_pair(beat.get("left"), 99)
    assert start and first_spend and after and regroup and second and left
    return {
        "part": "spend",
        "start": start,
        "first": first_spend,
        "after": after,
        "regroup": regroup,
        "second": second,
        "left": left,
    }


_MONEY_PARTS = ("change", "count", "spend")
_MONEY_UNIT = {
    "en": ("dollars", "cents"),
    "zh": ("元", "分"),
    "zh_hk": ("元", "分"),
}
_MONEY_ROLE = {
    "paid": {"en": "Paid", "zh": "付款", "zh_hk": "付款"},
    "price": {"en": "Price", "zh": "价钱", "zh_hk": "價錢"},
    "same": {"en": "Same", "zh": "同值", "zh_hk": "同值"},
    "change": {"en": "Change", "zh": "找赎", "zh_hk": "找贖"},
    "left": {"en": "Left", "zh": "余下", "zh_hk": "餘低"},
    "start": {"en": "Start", "zh": "原有", "zh_hk": "原有"},
    "spent": {"en": "Spend", "zh": "花去", "zh_hk": "花咗"},
    "now": {"en": "Now", "zh": "现在", "zh_hk": "而家"},
}
_MONEY_EXCHANGE = {
    "en": "1 dollar = 100 cents",
    "zh": "1元 = 100分",
    "zh_hk": "1元 = 100分",
}
_MONEY_TITLES = {
    "change": {"en": "Give change", "zh": "找赎", "zh_hk": "找贖"},
    "count": {"en": "Count on", "zh": "数上去", "zh_hk": "數上去"},
    "spend": {"en": "Two spends", "zh": "买两件", "zh_hk": "買兩件"},
}


def _money_hop_tag(hop: tuple[int, int], code: str) -> str:
    dollars, cents = hop
    unit_d, unit_c = _MONEY_UNIT[code]
    if code == "en":
        if dollars and cents:
            phrase = f"+ {dollars} {unit_d} {cents} {unit_c}"
        elif dollars:
            phrase = f"+ {dollars} {unit_d}"
        else:
            phrase = f"+ {cents} {unit_c}"
        return phrase + "."
    if dollars and cents:
        return f"+ {dollars}{unit_d}{cents}{unit_c}"
    if dollars:
        return f"+ {dollars}{unit_d}"
    return f"+ {cents}{unit_c}"


def _money_line(role: str, pair: tuple[int, int], code: str, *, sign: str = "", note: str = "") -> dict[str, Any]:
    line: dict[str, Any] = {
        "role": _MONEY_ROLE[role][code],
        "sign": sign,
        "dollars": pair[0],
        "cents": pair[1],
        "unit_d": _MONEY_UNIT[code][0],
        "unit_c": _MONEY_UNIT[code][1],
        "gold": pair[1] >= 100,
        "note": note,
    }
    # Latin words need a real gap. 元 and 分 already sit against the digits.
    if code == "en":
        line["unit_gap"] = "word"
    return line


class MoneyChange(SceneKind):
    """Dollars and cents, one renamed dollar, and the change.

    ``part`` is ``change``, ``count``, or ``spend``. Amounts are
    ``[dollars, cents]``. A renamed dollar is written as 100 cents, so
    10 dollars 0 cents becomes 9 dollars 100 cents. Three spoken lines.
    ``coin_row`` is unchanged: this scene is opt-in.
    """

    name = "money_change"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        part = str(beat.get("part") or "").strip()
        if part not in _MONEY_PARTS:
            return ["money_change part must be change, count, or spend."]
        if part == "change":
            paid = _money_pair(beat.get("paid"), 99)
            price = _money_pair(beat.get("price"), 99)
            regroup = _money_pair(beat.get("regroup"), 199)
            left = _money_pair(beat.get("left"), 99)
            if paid is None or price is None or left is None:
                return ["money_change change needs paid, price, and left as dollars and cents, cents 0 to 99."]
            if regroup is None or not _one_dollar_rename(paid, regroup):
                return ["money_change regroup renames 1 dollar as 100 cents, and the money stays the same."]
            if _money_value(price) > _money_value(paid):
                return ["money_change price cannot be more than the payment."]
            if _money_value(paid) - _money_value(price) != _money_value(left):
                return ["money_change left must be the payment take away the price."]
            return []
        if part == "count":
            price = _money_pair(beat.get("price"), 99)
            paid = _money_pair(beat.get("paid"), 99)
            hops_raw = beat.get("hops")
            if not isinstance(hops_raw, list) or len(hops_raw) != 2:
                return ["money_change count needs two hops."]
            hops = [_money_pair(item, 99) for item in hops_raw]
            if price is None or paid is None or any(hop is None or _money_value(hop) <= 0 for hop in hops):
                return ["money_change count needs a price, a payment, and two hops of dollars and cents."]
            hop0, hop1 = hops[0], hops[1]
            if hop0 is None or hop1 is None:
                return ["money_change count needs a price, a payment, and two hops of dollars and cents."]
            if _money_add(_money_add(price, hop0), hop1) != paid:
                return ["money_change count must reach the payment."]
            return []
        start = _money_pair(beat.get("start"), 99)
        first = _money_pair(beat.get("first"), 99)
        after = _money_pair(beat.get("after"), 99)
        regroup = _money_pair(beat.get("regroup"), 199)
        second = _money_pair(beat.get("second"), 99)
        left = _money_pair(beat.get("left"), 99)
        if start is None or first is None or after is None or second is None or left is None:
            return ["money_change spend needs start, first, after, second, and left as dollars and cents."]
        if _money_value(start) - _money_value(first) != _money_value(after):
            return ["money_change after must be the start take away the first spend."]
        if regroup is None or not _one_dollar_rename(after, regroup):
            return ["money_change regroup renames 1 dollar as 100 cents, and the money stays the same."]
        if _money_value(regroup) - _money_value(second) != _money_value(left):
            return ["money_change left must be the regrouped money take away the second spend."]
        return []

    def labels(self, beat: dict, lang: str) -> dict:
        code = label_lang(lang)
        part = str(beat.get("part") or "").strip()
        title = _MONEY_TITLES.get(part, _MONEY_TITLES["change"])
        out: dict[str, Any] = {
            "title": title.get(code, title["en"]),
            "part": part,
            "lang": code,
            "rows": [],
        }
        if self.problems(beat):
            return out
        plan = money_change_plan(beat)
        note = _MONEY_EXCHANGE.get(code, _MONEY_EXCHANGE["en"])
        if part == "change":
            out["rows"] = [
                {"lines": [
                    _money_line("paid", plan["paid"], code),
                    _money_line("price", plan["price"], code),
                ]},
                {"lines": [_money_line("same", plan["regroup"], code, note=note)]},
                {"lines": [_money_line("change", plan["left"], code)]},
            ]
        elif part == "count":
            out["rows"] = [
                {"lines": [_money_line("price", plan["price"], code)]},
                {"lines": [_money_line("now", plan["reach"][0], code, sign=_money_hop_tag(plan["hops"][0], code))]},
                {"lines": [
                    _money_line("paid", plan["paid"], code, sign=_money_hop_tag(plan["hops"][1], code)),
                    _money_line("change", plan["change"], code),
                ]},
            ]
        else:
            out["rows"] = [
                {"lines": [
                    _money_line("start", plan["start"], code),
                    _money_line("spent", plan["first"], code, sign="−"),
                    _money_line("left", plan["after"], code, sign="="),
                ]},
                {"lines": [_money_line("same", plan["regroup"], code, sign="=", note=note)]},
                {"lines": [
                    _money_line("spent", plan["second"], code, sign="−"),
                    _money_line("left", plan["left"], code, sign="="),
                ]},
            ]
        return out

    def parameters(self, beat: dict) -> dict:
        part = str(beat.get("part") or "").strip()
        if self.problems(beat):
            return {"part": part}
        plan = money_change_plan(beat)
        params: dict[str, Any] = {"part": part}
        for key, value in plan.items():
            if key == "part":
                continue
            if isinstance(value, tuple):
                params[key] = [value[0], value[1]]
            elif isinstance(value, list) and value and isinstance(value[0], tuple):
                params[key] = [[item[0], item[1]] for item in value]
            else:
                params[key] = value
        return params


def share_groups_plan(beat: dict) -> dict[str, Any]:
    """Counters, trays or groups, and any leftover. The beat must already be valid."""
    mode = str(beat.get("mode") or "").strip()
    part = str(beat.get("part") or "").strip()
    total = _field_int(beat, "n")
    size = _field_int(beat, "d")
    full, left = divmod(total, size)
    if mode == "share":
        return {"mode": mode, "part": part, "n": total, "d": size, "each": full, "groups": size, "left": left}
    return {"mode": mode, "part": part, "n": total, "d": size, "each": size, "groups": full, "left": left}


_SHARE_MODES = ("share", "group")
_SHARE_PARTS = ("fair", "left")
_SHARE_TITLES = {
    "share": {"en": "Share equally", "zh": "平均分", "zh_hk": "平均分"},
    "group": {"en": "Make groups", "zh": "分组", "zh_hk": "分組"},
}


def _share_count_label(n: int, kind: str, code: str) -> str:
    """Short on-screen words. ``kind`` is trays, each, groups, size, or left."""
    if code == "en":
        if kind == "trays":
            return "1 tray" if n == 1 else f"{n} trays"
        if kind == "each":
            return f"{n} in each"
        if kind == "groups":
            return "1 group" if n == 1 else f"{n} groups"
        if kind == "size":
            return f"{n} in a group"
        return f"{n} left"
    if code == "zh":
        if kind == "trays":
            return f"{n}盘"
        if kind == "each":
            return f"每盘{n}个"
        if kind == "groups":
            return f"{n}组"
        if kind == "size":
            return f"每组{n}个"
        return f"剩{n}个"
    if kind == "trays":
        return f"{n}盤"
    if kind == "each":
        return f"每盤{n}個"
    if kind == "groups":
        return f"{n}組"
    if kind == "size":
        return f"每組{n}個"
    return f"剩{n}個"


_SHARE_ASIDE = {
    "share": {"en": "Not one more", "zh": "不够再分", "zh_hk": "唔夠再分"},
    "group": {"en": "Not a full group", "zh": "不够一组", "zh_hk": "唔夠一組"},
}

# Opt-in pictures for naming a remainder, checking, and comparing two divisions.
# Omitted ``read`` never consults these tables.
_SHARE_READS = ("names", "open", "check", "array", "pair", "story", "seats")
_SHARE_STORIES = ("stickers", "packs")
_SHARE_REM = {"en": "remainder", "zh": "余", "zh_hk": "餘"}
_SHARE_ROLES = {
    "en": ("dividend", "divisor", "quotient", "remainder"),
    "zh": ("被除数", "除数", "商", "余数"),
    "zh_hk": ("被除數", "除數", "商", "餘數"),
}


def _share_plain_problems(beat: dict) -> list[str]:
    """The batch-9 checks. Callers use this only when ``read`` is omitted."""
    mode = str(beat.get("mode") or "").strip()
    part = str(beat.get("part") or "").strip()
    if mode not in _SHARE_MODES:
        return ["share_groups mode must be share or group."]
    if part not in _SHARE_PARTS:
        return ["share_groups part must be fair or left."]
    total, size = _span(beat.get("n"), 1, 24), _span(beat.get("d"), 2, 6)
    if total is None or size is None:
        return ["share_groups needs n from 1 to 24 and d from 2 to 6."]
    full, left = divmod(total, size)
    if full < 1 or full > 8:
        return ["share_groups makes 1 to 8 full shares or full groups."]
    if mode == "share" and full > 8:
        return ["share_groups keeps at most 8 counters in a tray."]
    if part == "fair" and left != 0:
        return ["share_groups fair uses every counter."]
    if part == "left" and not 0 < left < size:
        return ["share_groups left keeps a leftover smaller than one more share or group."]
    return []


def _share_quot(n_raw: Any, d_raw: Any) -> tuple[str, int, int]:
    """Quotient and remainder for an opt-in division. Zero is never the divisor."""
    total, size = _as_int(n_raw), _as_int(d_raw)
    if size == 0:
        return "share_groups does not divide by zero.", 0, 0
    if total is None or size is None or not 0 <= total <= 24 or not 1 <= size <= 8:
        return "share_groups read needs n from 0 to 24 and d from 1 to 8.", 0, 0
    quotient, remainder = divmod(total, size)
    if quotient > 8:
        return "share_groups read makes at most 8 full shares or full groups.", quotient, remainder
    return "", quotient, remainder


def _share_part_fit(part: str, remainder: int) -> str:
    if part not in _SHARE_PARTS:
        return "share_groups part must be fair or left."
    if remainder == 0 and part != "fair":
        return "share_groups remainder 0 uses part fair."
    if remainder > 0 and part != "left":
        return "share_groups with a remainder uses part left."
    return ""


def _share_read_problems(beat: dict) -> list[str]:
    read = str(beat.get("read") or "").strip()
    if read not in _SHARE_READS:
        return [f"share_groups read must be one of {', '.join(_SHARE_READS)}."]
    mode = str(beat.get("mode") or "").strip()
    part = str(beat.get("part") or "").strip()
    if read == "pair":
        if mode != "group":
            return ["share_groups pair uses mode group."]
        if part:
            return ["share_groups pair does not take part."]
        err, _q, _r = _share_quot(beat.get("n"), beat.get("d"))
        if err:
            return [err]
        other = beat.get("also")
        if not isinstance(other, (list, tuple)) or len(other) != 2:
            return ["share_groups pair needs also: [n, d] for the second division."]
        err, _q2, _r2 = _share_quot(other[0], other[1])
        return [err] if err else []
    if mode not in _SHARE_MODES:
        return ["share_groups mode must be share or group."]
    err, quotient, remainder = _share_quot(beat.get("n"), beat.get("d"))
    if err:
        return [err]
    total = int(_as_int(beat.get("n")) or 0)
    fit = _share_part_fit(part, remainder)
    if read == "names":
        if total == 0 and mode != "share":
            return ["share_groups shows 0 counters as empty trays, so use mode share."]
        if mode == "share" and quotient == 0 and total != 0:
            return ["share_groups share with quotient 0 is only a total of 0. Use mode group for a quotient of 0."]
        return [fit] if fit else []
    if read == "open":
        if mode != "group":
            return ["share_groups open uses mode group."]
        if quotient < 2:
            return ["share_groups open holds back one full group, so the quotient is at least 2."]
        return [fit] if fit else []
    if read == "check":
        if mode != "group":
            return ["share_groups check uses mode group."]
        if quotient < 1:
            return ["share_groups check needs at least one full group."]
        return [fit] if fit else []
    if read == "array":
        if mode != "group" or part != "fair" or remainder != 0 or quotient < 1:
            return ["share_groups array uses mode group and part fair, with at least one row."]
        return []
    if read == "story":
        story = str(beat.get("story") or "").strip()
        if story not in _SHARE_STORIES:
            return ["share_groups story must be stickers or packs."]
        if story == "stickers" and mode != "share":
            return ["share_groups stickers uses mode share."]
        if story == "packs" and mode != "group":
            return ["share_groups packs uses mode group."]
        if quotient < 1 or remainder <= 0:
            return ["share_groups story keeps a remainder and at least one full share or pack."]
        return [fit] if fit else []
    if mode != "group":
        return ["share_groups seats uses mode group."]
    if quotient < 1 or remainder <= 0:
        return ["share_groups seats needs full tables and children still standing."]
    return [fit] if fit else []


def _share_sentence(n: int, d: int, q: int, r: int, code: str) -> str:
    """One remainder fact. The quotient stays with the remainder."""
    if code == "en":
        return f"{n} ÷ {d} = {q} remainder {r}"
    word = "余" if code == "zh" else "餘"
    return f"{n}÷{d}={q}{word}{r}"


def _share_eq_lines(n: int, d: int, q: int, r: int, code: str) -> list[str]:
    return [_share_sentence(n, d, q, r, code)]


def _share_motion(read: str, mode: str, n: int, d: int, q: int) -> str:
    if read == "open":
        return "open"
    if read == "check":
        return "check"
    if read == "array":
        return "array"
    if read == "pair":
        return "pair"
    if read == "seats":
        return "seats"
    if mode == "share" and n == 0:
        return "empty"
    if mode == "group" and d == 1 and q >= 1:
        return "ones"
    if mode == "group" and q == 0:
        return "none"
    if mode == "share":
        return "share"
    return "group"


def _share_read_labels(beat: dict, code: str) -> dict[str, Any]:
    """On-screen words for one opt-in division picture. The beat is already valid."""
    read = str(beat.get("read") or "").strip()
    mode = str(beat.get("mode") or "").strip()
    part = str(beat.get("part") or "").strip()
    _err, quotient, remainder = _share_quot(beat.get("n"), beat.get("d"))
    total, size = _field_int(beat, "n"), _field_int(beat, "d")
    if mode == "share":
        each, groups = quotient, size
    else:
        each, groups = size, quotient
    motion = _share_motion(read, mode, total, size, quotient)
    sentence = _share_sentence(total, size, quotient, remainder, code)
    steps: list[list[str]] = [[], [], []]
    title = ""
    extra: dict[str, Any] = {}
    if read == "names":
        dividend, divisor, quo_word = _SHARE_ROLES[code][:3]
        if total == 0:
            title = {"en": "Share zero", "zh": "分0个", "zh_hk": "分0個"}[code]
        elif quotient == 0:
            title = {"en": "Quotient 0", "zh": "商是0", "zh_hk": "商係0"}[code]
        elif remainder == 0 and size == 1 and mode == "share":
            title = {"en": "One tray", "zh": "一个盘", "zh_hk": "一個盤"}[code]
        elif remainder == 0 and size == 1 and mode == "group":
            title = {"en": "Groups of 1", "zh": "每组1个", "zh_hk": "每組1個"}[code]
        elif remainder == 0 and total == size and mode == "share":
            title = {"en": "One in each", "zh": "每盘1个", "zh_hk": "每盤1個"}[code]
        elif remainder == 0:
            title = {"en": "Remainder 0", "zh": "余数是0", "zh_hk": "餘數係0"}[code]
        else:
            title = {"en": "Quotient and remainder", "zh": "商和余数", "zh_hk": "商同餘數"}[code]
        steps = [
            [f"{total} {dividend}"],
            [f"{size} {divisor}", f"{quotient} {quo_word}"],
            _share_eq_lines(total, size, quotient, remainder, code),
        ]
    elif read == "open":
        title = {"en": "Not finished yet", "zh": "还没分完", "zh_hk": "未分完"}[code]
        held, loose = quotient - 1, remainder + size
        note = {
            "en": "Not finished",
            "zh": "还没分完",
            "zh_hk": "未分完",
        }[code]
        smaller = {
            "en": f"{remainder} is smaller than {size}",
            "zh": f"{remainder}比{size}小",
            "zh_hk": f"{remainder}比{size}細",
        }[code]
        steps = [
            [*_share_eq_lines(total, size, held, loose, code), note],
            [],
            [*_share_eq_lines(total, size, quotient, remainder, code), smaller],
        ]
        extra = {"open_groups": held, "open_left": loose, "open_equation": _share_sentence(total, size, held, loose, code)}
    elif read == "check":
        title = {"en": f"Check {total} ÷ {size}", "zh": f"验算{total}÷{size}", "zh_hk": f"驗算{total}÷{size}"}[code]
        product = size * quotient
        steps = [
            [f"{size} × {quotient} = {product}"],
            [f"{quotient} × {size} = {product}"],
            [f"{product} + {remainder} = {total}", f"{_SHARE_REM[code]} {remainder}"],
        ]
        sentence = f"{size} × {quotient} + {remainder} = {total}"
        extra = {"product": product}
    elif read == "array":
        title = {"en": "Two division facts", "zh": "两条除法", "zh_hk": "兩條除法"}[code]
        steps = [
            [f"{quotient} × {size} = {total}"],
            [f"{total} ÷ {quotient} = {size}"],
            [f"{total} ÷ {size} = {quotient}"],
        ]
        sentence = f"{total} ÷ {quotient} = {size}"
        extra = {"rows": quotient, "cols": size, "equation_2": f"{total} ÷ {size} = {quotient}"}
    elif read == "pair":
        title = {"en": "Two questions", "zh": "两条题目", "zh_hk": "兩條題目"}[code]
        other = beat.get("also")
        if not isinstance(other, (list, tuple)) or len(other) != 2:
            raise TypeError("share_groups pair needs also: [n, d] for the second division.")
        n2_raw: Any = other[0]
        d2_raw: Any = other[1]
        n2, d2 = int(n2_raw), int(d2_raw)
        q2, r2 = divmod(n2, d2)
        steps = [
            _share_eq_lines(total, size, quotient, remainder, code),
            _share_eq_lines(n2, d2, q2, r2, code),
            [{"en": "Not the same", "zh": "结果不同", "zh_hk": "結果唔同"}[code]],
        ]
        extra = {
            "also": [n2, d2],
            "also_q": q2,
            "also_r": r2,
            "equation_2": _share_sentence(n2, d2, q2, r2, code),
        }
    elif read == "story":
        story = str(beat.get("story") or "").strip()
        if story == "stickers":
            title = {"en": "Share the stickers", "zh": "分贴纸", "zh_hk": "分貼紙"}[code]
            each_line = {"en": f"{quotient} each", "zh": f"每人{quotient}张", "zh_hk": f"每人{quotient}張"}[code]
            left_line = {"en": f"{remainder} kept", "zh": f"老师留{remainder}张", "zh_hk": f"老師留{remainder}張"}[code]
        else:
            title = {"en": "Full packs", "zh": "完整包装", "zh_hk": "完整包裝"}[code]
            each_line = {"en": f"{quotient} full packs", "zh": f"{quotient}个完整包", "zh_hk": f"{quotient}個完整包"}[code]
            left_line = {"en": f"{remainder} loose", "zh": f"{remainder}枝未包", "zh_hk": f"{remainder}枝未包"}[code]
        steps = [[], [each_line], [*_share_eq_lines(total, size, quotient, remainder, code), left_line]]
        extra = {"story": story, "line_a": each_line, "line_b": left_line}
    else:
        tables = quotient + 1
        title = {"en": "How many tables?", "zh": "要多少桌？", "zh_hk": "要幾多桌？"}[code]
        count = {"en": f"{tables} tables", "zh": f"{tables}桌", "zh_hk": f"{tables}桌"}[code]
        steps = [[], _share_eq_lines(total, size, quotient, remainder, code), [count]]
        extra = {"tables": tables, "line_a": count}
    out: dict[str, Any] = {
        "title": title,
        "mode": mode,
        "part": part,
        "lang": code,
        "read": read,
        "motion": motion,
        "n": total,
        "d": size,
        "each": each,
        "groups": groups,
        "left": remainder,
        "quotient": quotient,
        "remainder": remainder,
        "line_a": extra.pop("line_a", ""),
        "line_b": extra.pop("line_b", ""),
        "aside": "",
        "equation": sentence,
        "steps": steps,
    }
    out.update(extra)
    return out


class ShareGroups(SceneKind):
    """Share counters into equal trays, or make groups of a fixed size.

    ``mode`` is ``share`` or ``group``. ``part`` is ``fair`` or ``left``.
    ``n`` is the counters and ``d`` is the trays, or the size of one group.
    A leftover is shown aside. It is not named as a remainder. Three spoken
    lines. ``equal_groups`` and ``number_blocks`` are unchanged.

    ``read`` is opt-in. When it is omitted, the checks and the labels above
    are the whole picture. ``names``, ``open``, ``check``, ``array``,
    ``pair``, ``story``, and ``seats`` add the division pictures used once
    remainders are named. Those beats may use n 0–24 and d 1–8. Zero is
    never the divisor.
    """

    name = "share_groups"
    steps = 3

    def problems(self, beat: dict) -> list[str]:
        read = str(beat.get("read") or "").strip()
        if not read:
            if beat.get("also") is not None or str(beat.get("story") or "").strip():
                return ["share_groups also and story need an opt-in read."]
            return _share_plain_problems(beat)
        return _share_read_problems(beat)

    def labels(self, beat: dict, lang: str) -> dict:
        if str(beat.get("read") or "").strip():
            code = label_lang(lang)
            mode = str(beat.get("mode") or "").strip()
            part = str(beat.get("part") or "").strip()
            if self.problems(beat):
                return {
                    "title": "",
                    "mode": mode,
                    "part": part,
                    "lang": code,
                    "read": str(beat.get("read") or "").strip(),
                    "n": 0,
                    "d": 0,
                    "each": 0,
                    "groups": 0,
                    "left": 0,
                    "line_a": "",
                    "line_b": "",
                    "aside": "",
                    "equation": "",
                    "steps": [[], [], []],
                }
            return _share_read_labels(beat, code)
        code = label_lang(lang)
        mode = str(beat.get("mode") or "").strip()
        part = str(beat.get("part") or "").strip()
        title = _SHARE_TITLES.get(mode, _SHARE_TITLES["share"])
        out: dict[str, Any] = {
            "title": title.get(code, title["en"]),
            "mode": mode,
            "part": part,
            "lang": code,
            "n": 0,
            "d": 0,
            "each": 0,
            "groups": 0,
            "left": 0,
            "line_a": "",
            "line_b": "",
            "aside": "",
            "equation": "",
        }
        if self.problems(beat):
            return out
        plan = share_groups_plan(beat)
        out.update({key: plan[key] for key in ("n", "d", "each", "groups", "left")})
        if mode == "share":
            out["line_a"] = _share_count_label(plan["groups"], "trays", code)
            out["line_b"] = _share_count_label(plan["each"], "each", code)
        else:
            out["line_a"] = _share_count_label(plan["each"], "size", code)
            out["line_b"] = _share_count_label(plan["groups"], "groups", code)
        if part == "left":
            out["line_b"] = _share_count_label(plan["left"], "left", code)
            out["aside"] = _SHARE_ASIDE[mode].get(code, _SHARE_ASIDE[mode]["en"])
        else:
            out["equation"] = f"{plan['n']} ÷ {plan['d']} = {plan['groups'] if mode == 'group' else plan['each']}"
        return out

    def parameters(self, beat: dict) -> dict:
        mode = str(beat.get("mode") or "").strip()
        part = str(beat.get("part") or "").strip()
        read = str(beat.get("read") or "").strip()
        if not read:
            if self.problems(beat):
                return {"mode": mode, "part": part}
            return share_groups_plan(beat)
        if self.problems(beat):
            return {"mode": mode, "part": part, "read": read}
        face = _share_read_labels(beat, "en")
        kept: dict[str, Any] = {
            "read": read,
            "mode": mode,
            "part": part,
            "motion": face.get("motion"),
            "n": face["n"],
            "d": face["d"],
            "each": face["each"],
            "groups": face["groups"],
            "left": face["left"],
            "quotient": face["quotient"],
            "remainder": face["remainder"],
        }
        for key in ("open_groups", "open_left", "product", "rows", "cols", "also", "also_q", "also_r", "tables", "story"):
            if key in face:
                kept[key] = face[key]
        return kept


