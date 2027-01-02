"""Bar-chart pictures for the opt-in bar_chart scene.

Manim is imported only when a picture is built. Lessons that never name
``bar_chart`` do not call this module, so pictogram and every earlier scene
keep their drawing. Compare, tally, and build modes opt in without changing
the parts, one, and scales pictures. Diagrams are classroom charts, not
printed counts above the bars.
"""

from __future__ import annotations

import math
from typing import Any

from shape_draw import CREAM, GOLD, NAVY

BAR = "#3D6F99"
GRID = "#C5D0DC"
AXIS = "#0B1F3A"
SPAN = "#D7E8DC"
CARD = "#F7F1DE"

MAX_INTERVALS = 6
SCALES = (1, 2, 5)
ORIENTS = ("v", "h")
# Neighbouring tick numbers need a visible gap. Portrait scale-of-five charts
# cannot keep that gap on one row, so those labels use two rows.
TICK_CLEAR = 0.12

DOWN: Any
LEFT: Any
RIGHT: Any
UP: Any


def _bind() -> None:
    global DOWN, LEFT, RIGHT, UP
    import manim

    DOWN = manim.DOWN
    LEFT = manim.LEFT
    RIGHT = manim.RIGHT
    UP = manim.UP


def _portrait() -> bool:
    from manim import config

    return float(config.frame_width) < float(config.frame_height)


def _fresh(group: Any) -> Any:
    group.vf_later = []
    group.vf_last = []
    group.vf_hide = []
    group.vf_labels = []
    group.vf_bars = []
    group.vf_bar_lengths = []
    group.vf_interval = 0.0
    group.vf_scale = 1
    group.vf_values = (0, 0, 0)
    group.vf_orientation = "v"
    return group


def reading(intervals: int, scale: int) -> int:
    """Frequency at a bar endpoint: interval count times the scale."""
    return int(intervals) * int(scale)


def intervals_for(value: int, scale: int) -> int:
    scale = max(1, int(scale))
    return int(value) // scale


def bar_length(value: int | float, scale: int, interval: float) -> float:
    """Drawn bar length. Multiples of the scale match interval count times interval."""
    scale = max(1, int(scale))
    return (float(value) / float(scale)) * float(interval)


def _copy(lang: str) -> dict[str, Any]:
    code = str(lang or "en")
    if code == "zh":
        return {
            "cats": ["步行", "巴士", "铁路"],
            "unit": "人",
            "chart_title": "交通选择",
            "pictogram": "象形图",
            "bars": "棒形图",
            "one_each": "一个图案代表一人",
            "same_data": "两种图表示相同资料",
            "read_first": "先读标题、类别和单位",
            "from_zero": "棒形由零开始",
            "start_zero": "由零开始",
            "equal": "同宽、间距相等",
            "length": "长度表示数量",
            "not_width": "不是宽度",
            "not_colour": "不是颜色",
            "zero_label": "零也要保留类别",
            "find": "先找类别",
            "follow": "沿棒形末端读数轴",
            "count_spaces": "由零数间隔，不数格线",
            "up": "向上延伸",
            "right": "向右延伸",
            "both_dirs": "直向和横向",
            "same_turn": "资料不变",
            "check_ticks": "先读数轴刻度",
            "scale_two": "每格2",
            "scale_five": "每格5",
            "equal_steps": "每格数值差和距离都相等",
            "not_one": "一格不一定是1",
            "answer": "答案",
            "shared": "用相同刻度比较",
            "same_len": "同长表示同次数",
            "how_many_more": "先读两个数值，再以大减小",
            "diff_zero": "相差可以是零",
            "add_all": "每项只属一类，再把各类相加",
            "this_class": "只说这张班图显示的内容",
            "not_everyone": "小班图表不能代表所有人",
            "cards_once": "每张卡只数一次",
            "no_names": "不记姓名",
            "no_overlap": "类别不重叠",
            "zheng_five": "正代表五个",
            "stroke_one": "一笔代表一个",
            "table_heads": "类别、画记、次数",
            "check_total": "各类次数之和等于卡的张数",
            "keep_data": "资料不要改",
            "scale_one_short": "每格1只到6",
            "both_fit": "每格2和5都可以",
            "between_ticks": "末端可以在两刻度之间",
            "need_title": "写标题、类别和单位",
            "check_table": "逐棒与原表核对",
            "simulated": "模拟回应卡",
            "category": "类别",
            "tally": "画记",
            "frequency": "次数",
            "will_not_fit": "放不下",
            "fits": "放得下",
            "reach": "最多到",
        }
    if code == "zh_hk":
        return {
            "cats": ["步行", "巴士", "鐵路"],
            "unit": "人",
            "chart_title": "交通選擇",
            "pictogram": "象形圖",
            "bars": "棒形圖",
            "one_each": "一個圖案代表一人",
            "same_data": "兩種圖表示相同資料",
            "read_first": "先讀標題、類別同單位",
            "from_zero": "棒形由零開始",
            "start_zero": "由零開始",
            "equal": "同寬、間距相等",
            "length": "長度表示數量",
            "not_width": "唔係闊度",
            "not_colour": "唔係顏色",
            "zero_label": "零都要保留類別",
            "find": "先搵類別",
            "follow": "沿棒形末端讀數軸",
            "count_spaces": "由零數間隔，唔數格線",
            "up": "向上延伸",
            "right": "向右延伸",
            "both_dirs": "直向同橫向",
            "same_turn": "資料不變",
            "check_ticks": "先讀數軸刻度",
            "scale_two": "每格2",
            "scale_five": "每格5",
            "equal_steps": "每格數值差同距離都相等",
            "not_one": "一格唔一定係1",
            "answer": "答案",
            "shared": "用相同刻度比較",
            "same_len": "同長表示同次數",
            "how_many_more": "先讀兩個數值，再以大減小",
            "diff_zero": "相差可以係零",
            "add_all": "每項只屬一類，再將各類相加",
            "this_class": "只講呢張班圖顯示嘅內容",
            "not_everyone": "小班圖表唔能夠代表所有人",
            "cards_once": "每張卡只數一次",
            "no_names": "唔記姓名",
            "no_overlap": "類別唔重疊",
            "zheng_five": "正代表五個",
            "stroke_one": "一筆代表一個",
            "table_heads": "類別、畫記、次數",
            "check_total": "各類次數之和等於卡嘅張數",
            "keep_data": "資料唔好改",
            "scale_one_short": "每格1只到6",
            "both_fit": "每格2同5都可以",
            "between_ticks": "末端可以喺兩刻度之間",
            "need_title": "寫標題、類別同單位",
            "check_table": "逐棒同原表核對",
            "simulated": "模擬回應卡",
            "category": "類別",
            "tally": "畫記",
            "frequency": "次數",
            "will_not_fit": "放唔落",
            "fits": "放得落",
            "reach": "最多到",
        }
    return {
        "cats": ["Walk", "Bus", "Train"],
        "unit": "pupils",
        "chart_title": "Travel choices",
        "pictogram": "Pictogram",
        "bars": "Bar chart",
        "one_each": "One picture, one pupil",
        "same_data": "Both show the same data",
        "read_first": "Read title, labels, and unit",
        "from_zero": "Bars begin at zero",
        "start_zero": "Start at zero",
        "equal": "Equal widths and gaps",
        "length": "Length shows the number",
        "not_width": "Not the width",
        "not_colour": "Not the colour",
        "zero_label": "A zero still keeps its label",
        "find": "Find the category",
        "follow": "Follow the bar to the axis",
        "count_spaces": "Count intervals from zero",
        "up": "Grow upward",
        "right": "Grow right",
        "both_dirs": "Vertical and horizontal",
        "same_turn": "Same data",
        "check_ticks": "Check the numbered ticks",
        "scale_two": "2 per interval",
        "scale_five": "5 per interval",
        "equal_steps": "Equal steps and equal spaces",
        "not_one": "One square is not always 1",
        "answer": "Answer",
        "shared": "Compare on a shared scale",
        "same_len": "Equal lengths mean equal counts",
        "how_many_more": "Read both values, then subtract",
        "diff_zero": "A difference may be zero",
        "add_all": "Add the categories when each choice is one",
        "this_class": "Say only what this class chart shows",
        "not_everyone": "A small class chart is not everyone",
        "cards_once": "Count each card once",
        "no_names": "Do not write names",
        "no_overlap": "Categories do not overlap",
        "zheng_five": "One 正 stands for five",
        "stroke_one": "One stroke stands for one",
        "table_heads": "Category, tally, frequency",
        "check_total": "The frequencies add to the card count",
        "keep_data": "Keep the data",
        "scale_one_short": "Scale 1 stops at 6",
        "both_fit": "Scales 2 and 5 fit",
        "between_ticks": "An end may sit between labelled ticks",
        "need_title": "Write a title, labels, and unit",
        "check_table": "Check every bar against the table",
        "simulated": "Simulated response cards",
        "category": "Category",
        "tally": "Tally",
        "frequency": "Frequency",
        "will_not_fit": "Will not fit",
        "fits": "Fits",
        "reach": "Reaches",
    }


def _words(labels: dict[str, Any]) -> dict[str, Any]:
    return _copy(str(labels.get("lang") or "en"))


def _chart_font() -> int:
    return 28 if _portrait() else 40


def _note_font() -> int:
    return 28 if _portrait() else 44


def _note_width() -> float:
    return 2.95 if _portrait() else 4.20


def _label(text: str, write: Any, size: int | None = None) -> Any:
    mob = write(str(text), _chart_font() if size is None else size)
    mob.set_color(NAVY)
    return mob


_WRAP_PUNCT = "，。！？、；：,.!?;:"
_WRAP_WORDS = (
    "读数轴", "讀數軸", "相同资料", "相同資料", "代表一人",
    "棒形", "末端", "读数", "讀數", "数轴", "數軸", "间隔", "間隔", "格线", "格線",
    "数值", "數值", "距离", "距離", "相等", "标题", "標題", "类别", "類別",
    "单位", "單位", "图案", "圖案", "资料", "資料", "刻度", "一个", "一個",
    "两种", "兩種", "相同", "表示", "开始", "開始", "保留", "必须", "必須",
    "不一定", "唔一定", "每格", "由零", "先读", "先讀", "先找", "先搵",
    "次数", "次數", "画记", "畫記", "比较", "比較", "相同", "刻度",
    "相差", "可以", "是零", "係零", "各类", "各類", "相加", "这张",
    "呢張", "班图", "班圖", "显示", "顯示", "所有人", "不能", "唔能夠",
    "代表", "回应", "回應", "姓名", "重叠", "重疊", "五个", "五個",
    "一个", "一個", "等于", "等於", "张数", "張數", "配合", "最多",
    "放得下", "放得落", "放不下", "放唔落", "之间", "之間", "核对",
    "两刻度", "兩刻度", "两个刻度", "兩個刻度",
    "核對", "原表", "标题", "標題", "模拟", "模擬", "类别", "類別",
    "以大减小", "以大減小", "两个", "兩個", "数值", "數值",
)


def _is_cjk(char: str) -> bool:
    return "\u4e00" <= char <= "\u9fff"


def _cjk_units(text: str) -> list[str]:
    """Split a Chinese chip into words and punctuation that should stay together."""
    raw = str(text)
    units: list[str] = []
    index = 0
    words = sorted(_WRAP_WORDS, key=len, reverse=True)
    pending = ""

    def flush_pending() -> None:
        nonlocal pending
        while len(pending) >= 2:
            units.append(pending[:2])
            pending = pending[2:]
        if pending:
            units.append(pending)
            pending = ""

    while index < len(raw):
        char = raw[index]
        if char in _WRAP_PUNCT:
            flush_pending()
            if units:
                units[-1] += char
            else:
                units.append(char)
            index += 1
            continue
        matched = next((word for word in words if raw.startswith(word, index)), "")
        if matched:
            flush_pending()
            units.append(matched)
            index += len(matched)
            continue
        if _is_cjk(char):
            pending += char
            index += 1
            continue
        flush_pending()
        units.append(char)
        index += 1
    flush_pending()
    return units


def _line_width(text: str, write: Any, size: int) -> float:
    return float(_label(text, write, size).width)


def _wrap_cjk(text: str, write: Any, size: int, max_w: float) -> list[str]:
    """Wrap a Chinese chip at a comma or phrase boundary, without a one-character line."""
    units = _cjk_units(text)
    if not units:
        return [text]
    packed: list[list[str]] = []
    current: list[str] = []
    for unit in units:
        trial = "".join(current) + unit
        if current and _line_width(trial, write, size) > max_w:
            # Do not leave a line ending on 不 / 唔.
            if current[-1] in {"不", "唔"} and len(current) > 1:
                carry = current.pop()
                packed.append(current)
                current = [carry, unit]
            else:
                packed.append(current)
                current = [unit]
        else:
            current.append(unit)
    if current:
        packed.append(current)
    # A comma or pause mark is a clean break when both sides fit.
    for mark in ("，", "、"):
        if mark not in text:
            continue
        left, right = text.split(mark, 1)
        left = left + mark
        if right and len(left) > 1 and len(right) > 1:
            if _line_width(left, write, size) <= max_w and _line_width(right, write, size) <= max_w:
                return [left, right]
    # Keep a lone character with the phrase beside it.
    index = 0
    while index < len(packed):
        line = "".join(packed[index])
        if len(line) != 1 or len(packed) == 1:
            index += 1
            continue
        if index > 0 and len(packed[index - 1]) > 1:
            moved = packed[index - 1][-1]
            kept = "".join(packed[index - 1][:-1])
            joined = moved + line
            if len(kept) > 1 and _line_width(joined, write, size) <= max_w:
                packed[index - 1] = packed[index - 1][:-1]
                packed[index] = [moved, *packed[index]]
                continue
        if index + 1 < len(packed):
            joined = line + "".join(packed[index + 1])
            if _line_width(joined, write, size) <= max_w:
                packed[index] = [*packed[index], *packed[index + 1]]
                del packed[index + 1]
                continue
        if index > 0:
            joined = "".join(packed[index - 1]) + line
            if _line_width(joined, write, size) <= max_w:
                packed[index - 1] = [*packed[index - 1], *packed[index]]
                del packed[index]
                continue
        index += 1
    return ["".join(line) for line in packed if line]


def _wrap_lines(text: str, write: Any, size: int, max_w: float) -> Any:
    from manim import DOWN, VGroup

    raw = str(text)
    single = _label(raw, write, size)
    if float(single.width) <= max_w:
        return single
    parts: list[str] = []
    if " " in raw.strip():
        current = ""
        for word in raw.split():
            trial = word if not current else f"{current} {word}"
            if current and float(_label(trial, write, size).width) > max_w:
                parts.append(current)
                current = word
            else:
                current = trial
        if current:
            parts.append(current)
    else:
        parts = _wrap_cjk(raw, write, size, max_w)
    if len(parts) <= 1:
        return single
    return VGroup(*[_label(part, write, size) for part in parts]).arrange(DOWN, buff=0.06)



def _chip(text: str, write: Any, fill: str, size: int | None = None, max_w: float | None = None) -> Any:
    from manim import RoundedRectangle, VGroup

    use = _note_font() if size is None else size
    label = _wrap_lines(text, write, use, _note_width() if max_w is None else max_w)
    pad_x, pad_y = 0.14, 0.08
    box = RoundedRectangle(
        width=float(label.width) + pad_x * 2,
        height=float(label.height) + pad_y * 2,
        corner_radius=0.08,
        stroke_color=NAVY,
        stroke_width=2,
        fill_color=fill,
        fill_opacity=1,
    )
    group = VGroup(box, label)
    label.move_to(box.get_center())
    group.vf_label = label
    return group


def _as_values(raw: Any) -> tuple[int, int, int]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 3:
        return (1, 2, 3)
    out = []
    for item in raw:
        try:
            out.append(int(item))
        except (TypeError, ValueError):
            out.append(0)
    return (out[0], out[1], out[2])


def _scale_of(labels: dict[str, Any]) -> int:
    try:
        scale = int(labels.get("scale") or 1)
    except (TypeError, ValueError):
        scale = 1
    return scale if scale in SCALES else 1


def _orient_of(labels: dict[str, Any]) -> str:
    orient = str(labels.get("orientation") or "v").strip()
    return orient if orient in ORIENTS else "v"


def _focus_of(labels: dict[str, Any]) -> int:
    try:
        focus = int(labels.get("focus") or 0)
    except (TypeError, ValueError):
        focus = 0
    return focus if focus in {0, 1, 2} else 0


def _ticks_of(labels: dict[str, Any]) -> int | None:
    if "ticks" not in labels:
        return None
    raw = labels.get("ticks")
    if raw is None:
        return None
    try:
        ticks = int(raw)
    except (TypeError, ValueError):
        return None
    return ticks if 1 <= ticks <= MAX_INTERVALS else None


def _tick_count(
    values: tuple[int, int, int],
    scale: int,
    minimum: int = 1,
    ticks: int | None = None,
) -> int:
    if ticks is not None:
        try:
            forced = int(ticks)
        except (TypeError, ValueError):
            forced = 0
        if 1 <= forced <= MAX_INTERVALS:
            return forced
    top = max(values) if values else 0
    needed = math.ceil(float(top) / float(scale)) if scale else 1
    count = max(minimum, int(needed) if needed else 1)
    return min(MAX_INTERVALS, max(1, count))


def _widest(texts: list[str], write: Any, size: int) -> tuple[float, float]:
    width = 0.0
    height = 0.0
    for text in texts:
        mob = _label(text, write, size)
        width = max(width, float(mob.width))
        height = max(height, float(mob.height))
    return width, height


def _plot_dims(
    values: tuple[int, int, int],
    scale: int,
    orientation: str,
    write: Any,
    words: dict[str, Any],
    compact: bool,
    size: int | None = None,
    ticks: int | None = None,
) -> tuple[float, float, int]:
    size = _chart_font() if size is None else size
    ticks = _tick_count(
        values,
        scale,
        minimum=4 if max(values) >= 4 * scale else 1,
        ticks=ticks,
    )
    tick_texts = [str(reading(step, scale)) for step in range(ticks + 1)]
    tick_w, tick_h = _widest(tick_texts, write, size)
    cat_w, cat_h = _widest([str(name) for name in words["cats"]], write, size)
    if orientation == "v":
        plot_w = max(3.0 * (cat_w + 0.10), 2.40 if _portrait() else 4.80)
        if _portrait():
            room = 3.28 - tick_w - 0.18
            plot_w = min(max(3.0 * (cat_w + 0.05), 2.20), room)
        elif compact:
            plot_w = min(plot_w, 4.20)
        plot_h = (0.98 if compact else 1.72) if _portrait() else (1.55 if compact else 2.05)
        plot_h = max(plot_h, ticks * (tick_h + (0.08 if _portrait() else 0.12)))
    else:
        need_w = ticks * (tick_w + (TICK_CLEAR if _portrait() else 0.06))
        if _portrait():
            room = 3.28 - cat_w - 0.16 - tick_w * 0.55
            floor_w = 1.90 if compact else 2.05
            # Keep one row when the numbered ticks fit. Otherwise use the
            # caption-safe width and let the labels take a second row.
            if need_w > room:
                plot_w = max(floor_w, room)
            else:
                plot_w = max(need_w, floor_w)
            plot_h = 0.96 if compact else 1.36
        else:
            plot_w = max(ticks * (tick_w + 0.06), 4.00 if compact else 5.00)
            plot_h = 1.40 if compact else 1.85
        plot_h = max(plot_h, 3.0 * (cat_h + (0.08 if _portrait() else 0.12)))
    return plot_w, plot_h, ticks


def _pictogram(values: tuple[int, int, int], write: Any, words: dict[str, Any], compact: bool) -> Any:
    from manim import Circle, VGroup

    rows = []
    radius = 0.08 if compact or _portrait() else 0.11
    gap = 0.05 if compact or _portrait() else 0.08
    cats = words["cats"]
    size = _chart_font()
    for index, value in enumerate(values):
        name = _label(str(cats[index]), write, size)
        dots = VGroup()
        for _ in range(int(value)):
            dots.add(
                Circle(
                    radius=radius,
                    stroke_color=NAVY,
                    stroke_width=2,
                    fill_color=CREAM,
                    fill_opacity=1,
                )
            )
        if int(value):
            dots.arrange(RIGHT, buff=gap)
        row = VGroup(name, dots).arrange(RIGHT, buff=0.12)
        rows.append(row)
    board = VGroup(*rows).arrange(DOWN, buff=0.12, aligned_edge=LEFT)
    heading = _label(str(words["pictogram"]), write, size)
    heading.next_to(board, UP, buff=0.10)
    group = VGroup(heading, board)
    group.vf_labels = [heading] + [row[0] for row in rows]
    return group


def _portrait_chart_font(
    values: tuple[int, int, int],
    scale: int,
    orientation: str,
    write: Any,
    words: dict[str, Any],
    compact: bool,
    ticks: int | None = None,
) -> int:
    """Keep portrait charts inside the caption-safe width without shrinking labels later."""
    for size in range(_chart_font(), 23, -1):
        plot_w, _plot_h, ticks_used = _plot_dims(
            values, scale, orientation, write, words, compact, size, ticks,
        )
        tick_texts = [str(reading(step, scale)) for step in range(ticks_used + 1)]
        tick_w, _tick_h = _widest(tick_texts, write, size)
        cat_w, _cat_h = _widest([str(name) for name in words["cats"]], write, size)
        if orientation == "v":
            width = tick_w + 0.18 + plot_w
        else:
            width = cat_w + 0.16 + plot_w + tick_w * 0.55
        interval = plot_w / max(ticks_used, 1) if orientation == "h" else 1.0
        one_row = orientation == "v" or interval >= tick_w + TICK_CLEAR
        # Portrait may stagger a crowded horizontal scale onto two rows.
        ticks_clear = one_row or (_portrait() and orientation == "h")
        if width <= 3.30 and ticks_clear:
            return size
    return 24


def draw_chart(
    values: tuple[int, int, int],
    scale: int,
    orientation: str,
    write: Any,
    words: dict[str, Any],
    focus: int | None = None,
    show_bars: bool = True,
    highlight: bool = False,
    compact: bool = False,
    ticks: int | None = None,
    compare_to: int | None = None,
) -> Any:
    """Draw a zero-origin bar chart. Endpoints follow value / scale."""
    from manim import Line, Rectangle, VGroup

    _bind()
    size = _chart_font()
    if _portrait():
        size = _portrait_chart_font(values, scale, orientation, write, words, compact, ticks)
    plot_w, plot_h, ticks = _plot_dims(
        values, scale, orientation, write, words, compact, size, ticks,
    )
    interval = (plot_h / ticks) if orientation == "v" else (plot_w / ticks)
    cats = list(words["cats"])
    unit = str(words["unit"])
    axis_nums = []
    grid = VGroup()
    labels = []

    if orientation == "v":
        origin_x = -plot_w / 2
        origin_y = -plot_h / 2
        y_axis = Line(
            [origin_x, origin_y, 0],
            [origin_x, origin_y + plot_h, 0],
            color=AXIS,
            stroke_width=4,
        )
        x_axis = Line(
            [origin_x, origin_y, 0],
            [origin_x + plot_w, origin_y, 0],
            color=AXIS,
            stroke_width=4,
        )
        for step in range(ticks + 1):
            y = origin_y + step * interval
            mark = Line([origin_x - 0.08, y, 0], [origin_x, y, 0], color=AXIS, stroke_width=3)
            grid.add(Line([origin_x, y, 0], [origin_x + plot_w, y, 0], color=GRID, stroke_width=1.5))
            number = _label(str(reading(step, scale)), write, size)
            number.next_to(mark, LEFT, buff=0.08)
            axis_nums.extend([mark, number])
            labels.append(number)
        unit_label = _label(unit, write, size)
        if _portrait():
            unit_label.next_to(y_axis, UP, buff=0.10)
            unit_label.align_to(y_axis, LEFT)
        else:
            top_number = labels[-1]
            unit_label.next_to(top_number, UP, buff=0.12)
            if float(unit_label.get_right()[0]) > origin_x - 0.06:
                unit_label.shift(LEFT * (float(unit_label.get_right()[0]) - (origin_x - 0.06)))
        labels.append(unit_label)
        slot = plot_w / 3.0
        bar_w = slot * 0.46
        bars = []
        cat_labels = []
        lengths = []
        for index, value in enumerate(values):
            cx = origin_x + slot * (index + 0.5)
            length = bar_length(value, scale, interval)
            lengths.append(length)
            drawn = length if value > 0 else 0.02
            marked = highlight and (
                focus == index or (compare_to is not None and compare_to == index)
            )
            bar = Rectangle(
                width=bar_w,
                height=max(drawn, 0.02),
                stroke_color=NAVY,
                stroke_width=2 if value > 0 else 0,
                fill_color=GOLD if marked else BAR,
                fill_opacity=1 if value > 0 else 0,
                stroke_opacity=1 if value > 0 else 0,
            )
            bar.move_to([cx, origin_y + drawn / 2.0, 0])
            if not show_bars:
                bar.set_opacity(0)
            bars.append(bar)
            name = _label(str(cats[index]), write, size)
            name.next_to([cx, origin_y, 0], DOWN, buff=0.14)
            cat_labels.append(name)
            labels.append(name)
        chart = VGroup(grid, y_axis, x_axis, *axis_nums, unit_label, *bars, *cat_labels)
    else:
        origin_x = -plot_w / 2
        origin_y = plot_h / 2
        x_axis = Line(
            [origin_x, origin_y - plot_h, 0],
            [origin_x + plot_w, origin_y - plot_h, 0],
            color=AXIS,
            stroke_width=4,
        )
        y_axis = Line(
            [origin_x, origin_y, 0],
            [origin_x, origin_y - plot_h, 0],
            color=AXIS,
            stroke_width=4,
        )
        tick_w, tick_h = _widest(
            [str(reading(step, scale)) for step in range(ticks + 1)],
            write,
            size,
        )
        stagger = _portrait() and interval < tick_w + TICK_CLEAR
        lower_drop = 0.08 + tick_h + 0.10
        for step in range(ticks + 1):
            x = origin_x + step * interval
            lower = stagger and step % 2 == 1
            mark = Line(
                [x, origin_y - plot_h, 0],
                [x, origin_y - plot_h - (lower_drop if lower else 0.08), 0],
                color=AXIS,
                stroke_width=3,
            )
            grid.add(
                Line(
                    [x, origin_y, 0],
                    [x, origin_y - plot_h, 0],
                    color=GRID,
                    stroke_width=1.5,
                )
            )
            number = _label(str(reading(step, scale)), write, size)
            number.next_to(mark, DOWN, buff=0.10)
            axis_nums.extend([mark, number])
            labels.append(number)
        unit_label = _label(unit, write, size)
        unit_label.next_to(y_axis, UP, buff=0.14)
        unit_label.align_to(x_axis, RIGHT)
        labels.append(unit_label)
        slot = plot_h / 3.0
        bar_h = slot * 0.46
        bars = []
        cat_labels = []
        lengths = []
        for index, value in enumerate(values):
            cy = origin_y - slot * (index + 0.5)
            length = bar_length(value, scale, interval)
            lengths.append(length)
            drawn = length if value > 0 else 0.02
            marked = highlight and (
                focus == index or (compare_to is not None and compare_to == index)
            )
            bar = Rectangle(
                width=max(drawn, 0.02),
                height=bar_h,
                stroke_color=NAVY,
                stroke_width=2 if value > 0 else 0,
                fill_color=GOLD if marked else BAR,
                fill_opacity=1 if value > 0 else 0,
                stroke_opacity=1 if value > 0 else 0,
            )
            bar.move_to([origin_x + drawn / 2.0, cy, 0])
            if not show_bars:
                bar.set_opacity(0)
            bars.append(bar)
            name = _label(str(cats[index]), write, size)
            name.next_to([origin_x, cy, 0], LEFT, buff=0.12)
            cat_labels.append(name)
            labels.append(name)
        chart = VGroup(grid, y_axis, x_axis, *axis_nums, unit_label, *bars, *cat_labels)

    chart.vf_bars = bars
    chart.vf_bar_lengths = lengths
    chart.vf_interval = interval
    chart.vf_scale = scale
    chart.vf_values = values
    chart.vf_orientation = orientation
    chart.vf_labels = labels
    chart.vf_cats = cat_labels
    return chart


def _note_row(texts: list[str], write: Any, fill: str = CARD) -> Any:
    from manim import VGroup

    chips = [_chip(text, write, fill) for text in texts]
    row = VGroup(*chips)
    width = sum(float(chip.width) for chip in chips) + 0.12 * max(0, len(chips) - 1)
    limit = 3.28 if _portrait() else 11.6
    if _portrait() or width > limit:
        row.arrange(DOWN, buff=0.08)
    else:
        row.arrange(RIGHT, buff=0.12)
    row.vf_labels = [chip.vf_label for chip in chips]
    return row


def _restack(notes: Any) -> Any:
    if getattr(notes, "vf_label", None) is not None:
        return notes
    for sub in list(getattr(notes, "submobjects", []) or []):
        _restack(sub)
    if hasattr(notes, "arrange") and len(getattr(notes, "submobjects", []) or []) > 1:
        notes.arrange(DOWN, buff=0.08)
    return notes


def _place_notes(chart: Any, notes: Any) -> Any:
    if not _portrait():
        room = 11.8 - float(chart.width) - 0.24
        if float(notes.width) > room:
            _restack(notes)
        if float(chart.width) + float(notes.width) + 0.24 <= 11.8:
            notes.next_to(chart, RIGHT, buff=0.18)
            return notes
    notes.next_to(chart, DOWN, buff=0.12)
    return notes


def _stack(chart: Any, notes: Any) -> Any:
    from manim import VGroup

    _place_notes(chart, notes)
    return VGroup(chart, notes)


def _finish(group: Any, later: list[Any], last: list[Any], hide: list[Any] | None = None) -> Any:
    board = _fresh(group)
    board.vf_later = later
    board.vf_last = last
    board.vf_hide = list(hide or [])
    labels = []
    for mob in group.get_family():
        text = getattr(mob, "text", None)
        if isinstance(text, str) and text.strip():
            labels.append(mob)
    board.vf_labels = labels
    chart = getattr(group, "vf_chart", None)
    if chart is not None:
        board.vf_bars = list(getattr(chart, "vf_bars", []) or [])
        board.vf_bar_lengths = list(getattr(chart, "vf_bar_lengths", []) or [])
        board.vf_interval = float(getattr(chart, "vf_interval", 0.0) or 0.0)
        board.vf_scale = int(getattr(chart, "vf_scale", 1) or 1)
        board.vf_values = tuple(getattr(chart, "vf_values", (0, 0, 0)))
        board.vf_orientation = str(getattr(chart, "vf_orientation", "v"))
    for mob in group.get_family():
        rule = getattr(mob, "vf_rule", None)
        if rule is None:
            continue
        board.vf_header = mob.vf_header
        board.vf_rule = rule
        board.vf_first_row = mob.vf_first_row
        break
    return board


def _chart_from(labels: dict[str, Any], write: Any, **extra: Any) -> Any:
    words = _words(labels)
    values = _as_values(labels.get("values"))
    scale = _scale_of(labels)
    orientation = extra.pop("orientation", _orient_of(labels))
    focus = extra.pop("focus", _focus_of(labels) if "focus" in labels else None)
    ticks = extra.pop("ticks", _ticks_of(labels))
    compare_to = extra.pop("compare_to", _compare_to_of(labels))
    return draw_chart(
        values, scale, orientation, write, words,
        focus=focus, ticks=ticks, compare_to=compare_to, **extra
    )


def _compare_to_of(labels: dict[str, Any]) -> int | None:
    if "compare_to" not in labels:
        return None
    raw = labels.get("compare_to")
    if raw is None:
        return None
    try:
        other = int(raw)
    except (TypeError, ValueError):
        return None
    return other if other in {0, 1, 2} else None


def _cards_of(labels: dict[str, Any]) -> list[int]:
    raw = labels.get("cards")
    if not isinstance(raw, (list, tuple)) or not raw:
        return [0, 1, 1, 0, 1, 2]
    out = []
    for item in raw:
        try:
            value = int(item)
        except (TypeError, ValueError):
            continue
        if value in {0, 1, 2}:
            out.append(value)
    return out or [0, 1, 1, 0, 1, 2]


def _counts_from_cards(cards: list[int]) -> tuple[int, int, int]:
    return (
        sum(1 for item in cards if item == 0),
        sum(1 for item in cards if item == 1),
        sum(1 for item in cards if item == 2),
    )


def _tally_text(count: int) -> str:
    count = max(0, int(count))
    groups = "正 " * (count // 5)
    rest = "|" * (count % 5)
    text = (groups + rest).strip()
    return text or "0"


def _largest_of(labels: dict[str, Any], values: tuple[int, int, int]) -> int:
    raw = labels.get("largest")
    try:
        largest = int(raw) if raw is not None else 0
    except (TypeError, ValueError):
        largest = max(values) if values else 0
    return largest if largest > 0 else max(values)


def parts_bridge_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    values = _as_values(labels.get("values"))
    pictures = _pictogram(values, write, words, compact=True)
    chart = _chart_from(labels, write, show_bars=True, compact=True)
    note = _chip(str(words["same_data"]), write, GOLD)
    if _portrait():
        pair = VGroup(pictures, chart).arrange(DOWN, buff=0.12)
    else:
        pair = VGroup(pictures, chart).arrange(RIGHT, buff=0.42)
    note.next_to(pair, DOWN, buff=0.12)
    group = VGroup(pair, note)
    group.vf_chart = chart
    later = list(chart.vf_bars)
    return _finish(group, later, [note])


def parts_labels_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    chart = _chart_from(labels, write)
    title = _chip(str(words["chart_title"]), write, CARD)
    note = _chip(str(words["read_first"]), write, GOLD)
    title.next_to(chart, UP, buff=0.10)
    _place_notes(chart, note)
    group = VGroup(title, chart, note)
    group.vf_chart = chart
    return _finish(group, [title], [note])


def parts_rules_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    words = _words(labels)
    chart = _chart_from(labels, write, highlight=True)
    notes = _note_row(
        [str(words["from_zero"]), str(words["equal"]), str(words["length"])],
        write,
        SPAN,
    )
    group = _stack(chart, notes)
    group.vf_chart = chart
    return _finish(group, [notes[0], notes[1]], [notes[2]])


def parts_zero_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    words = _words(labels)
    chart = _chart_from(labels, write)
    note = _chip(str(words["zero_label"]), write, GOLD)
    group = _stack(chart, note)
    group.vf_chart = chart
    empty = [name for name, value in zip(chart.vf_cats, chart.vf_values) if int(value) == 0]
    return _finish(group, empty, [note])


def parts_feature_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    chart = _chart_from(labels, write, highlight=True)
    wrong = _note_row([str(words["not_width"]), str(words["not_colour"])], write, CARD)
    answer = _chip(str(words["length"]), write, GOLD)
    block = VGroup(wrong, answer).arrange(DOWN, buff=0.10)
    _place_notes(chart, block)
    group = VGroup(chart, block)
    group.vf_chart = chart
    return _finish(group, [wrong], [answer])


def parts_pictures_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    values = _as_values(labels.get("values"))
    focus = _focus_of(labels)
    chart = _chart_from(labels, write, highlight=True)
    pictures = _pictogram(values, write, words, compact=_portrait())
    count = int(values[focus])
    answer = _chip(f"{words['cats'][focus]}  {count}", write, GOLD)
    if _portrait():
        pair = VGroup(chart, pictures).arrange(DOWN, buff=0.10)
    else:
        pair = VGroup(chart, pictures).arrange(RIGHT, buff=0.20)
    answer.next_to(pair, DOWN, buff=0.10)
    group = VGroup(pair, answer)
    group.vf_chart = chart
    return _finish(group, [pictures], [answer])


def one_find_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    words = _words(labels)
    chart = _chart_from(labels, write, highlight=True)
    notes = _note_row([str(words["find"]), str(words["follow"])], write, SPAN)
    group = _stack(chart, notes)
    group.vf_chart = chart
    return _finish(group, [notes[0]], [notes[1]])


def one_intervals_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    values = _as_values(labels.get("values"))
    scale = _scale_of(labels)
    focus = _focus_of(labels)
    chart = _chart_from(labels, write, highlight=True)
    spaces = intervals_for(values[focus], scale)
    note = _chip(str(words["count_spaces"]), write, CARD)
    answer = _chip(f"{spaces} × {scale} = {reading(spaces, scale)}", write, GOLD)
    block = VGroup(note, answer).arrange(DOWN, buff=0.10)
    _place_notes(chart, block)
    group = VGroup(chart, block)
    group.vf_chart = chart
    return _finish(group, [note], [answer])


def one_grow_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    vertical = _chart_from(labels, write, orientation="v", compact=True)
    horizontal = _chart_from(labels, write, orientation="h", compact=True)
    if _portrait():
        notes = VGroup(
            _wrap_lines(str(words["up"]), write, _chart_font(), 3.10),
            _wrap_lines(str(words["right"]), write, _chart_font(), 3.10),
            _wrap_lines(str(words["same_turn"]), write, _chart_font(), 3.10),
        ).arrange(DOWN, buff=0.04)
        pair = VGroup(vertical, horizontal).arrange(DOWN, buff=0.04)
    else:
        chips = [
            _chip(str(words["up"]), write, SPAN),
            _chip(str(words["right"]), write, SPAN),
            _chip(str(words["same_turn"]), write, SPAN),
        ]
        notes = VGroup(*chips).arrange(RIGHT, buff=0.10)
        if float(notes.width) > 11.6:
            notes.arrange(DOWN, buff=0.08)
        pair = VGroup(vertical, horizontal).arrange(RIGHT, buff=0.18)
    notes.next_to(pair, DOWN, buff=0.06 if _portrait() else 0.10)
    group = VGroup(pair, notes)
    group.vf_chart = vertical
    return _finish(group, [horizontal, notes[0], notes[1]], [notes[2]])


def one_read_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    values = _as_values(labels.get("values"))
    focus = _focus_of(labels)
    chart = _chart_from(labels, write, highlight=True)
    follow = _chip(str(words["follow"]), write, CARD)
    answer = _chip(f"{words['cats'][focus]}  {values[focus]}", write, GOLD)
    block = VGroup(follow, answer).arrange(DOWN, buff=0.10)
    _place_notes(chart, block)
    group = VGroup(chart, block)
    group.vf_chart = chart
    return _finish(group, [follow], [answer])


def scales_ticks_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    words = _words(labels)
    scale = _scale_of(labels)
    chart = _chart_from(labels, write)
    scale_word = words["scale_two"] if scale == 2 else words["scale_five"] if scale == 5 else f"{scale}"
    notes = _note_row([str(words["check_ticks"]), str(scale_word)], write, SPAN)
    group = _stack(chart, notes)
    group.vf_chart = chart
    return _finish(group, [notes[0]], [notes[1]])


def scales_four_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    scale = _scale_of(labels)
    chart = _chart_from(labels, write, highlight=True)
    total = reading(4, scale)
    note = _chip(str(words["check_ticks"]), write, CARD)
    answer = _chip(f"4 × {scale} = {total}", write, GOLD)
    block = VGroup(note, answer).arrange(DOWN, buff=0.10)
    _place_notes(chart, block)
    group = VGroup(chart, block)
    group.vf_chart = chart
    return _finish(group, [note], [answer])


def scales_equal_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    words = _words(labels)
    chart = _chart_from(labels, write)
    notes = _note_row([str(words["equal_steps"]), str(words["not_one"])], write, SPAN)
    group = _stack(chart, notes)
    group.vf_chart = chart
    return _finish(group, [notes[0]], [notes[1]])


def scales_read_board(labels: dict[str, Any], write: Any) -> Any:
    return one_read_board(labels, write)


def _pair_chart(labels: dict[str, Any], write: Any) -> Any:
    focus = _focus_of(labels)
    other = _compare_to_of(labels)
    if other is None:
        other = 2 if focus != 2 else 1
    return _chart_from(labels, write, highlight=True, focus=focus, compare_to=other)


def compare_shared_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    words = _words(labels)
    chart = _pair_chart(labels, write)
    notes = _note_row([str(words["shared"]), str(words["same_len"])], write, SPAN)
    group = _stack(chart, notes)
    group.vf_chart = chart
    return _finish(group, [notes[0]], [notes[1]])


def compare_equal_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    values = _as_values(labels.get("values"))
    focus = _focus_of(labels)
    other = _compare_to_of(labels)
    if other is None:
        other = 2 if focus != 2 else 1
    chart = _pair_chart(labels, write)
    left = int(values[focus])
    right = int(values[other])
    note = _chip(str(words["same_len"]), write, CARD)
    answer = _chip(f"{left} − {right} = {abs(left - right)}", write, GOLD)
    block = VGroup(note, answer).arrange(DOWN, buff=0.10)
    _place_notes(chart, block)
    group = VGroup(chart, block)
    group.vf_chart = chart
    return _finish(group, [note], [answer])


def compare_diff_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    values = _as_values(labels.get("values"))
    focus = _focus_of(labels)
    other = _compare_to_of(labels)
    if other is None:
        other = 2 if focus != 2 else 1
    chart = _pair_chart(labels, write)
    larger = max(int(values[focus]), int(values[other]))
    smaller = min(int(values[focus]), int(values[other]))
    note = _chip(str(words["how_many_more"]), write, CARD)
    answer = _chip(f"{larger} − {smaller} = {larger - smaller}", write, GOLD)
    block = VGroup(note, answer).arrange(DOWN, buff=0.10)
    _place_notes(chart, block)
    group = VGroup(chart, block)
    group.vf_chart = chart
    return _finish(group, [note], [answer])


def compare_total_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    values = _as_values(labels.get("values"))
    chart = _chart_from(labels, write)
    total = sum(int(item) for item in values)
    note = _chip(str(words["add_all"]), write, CARD)
    answer = _chip(f"{values[0]} + {values[1]} + {values[2]} = {total}", write, GOLD)
    block = VGroup(note, answer).arrange(DOWN, buff=0.10)
    _place_notes(chart, block)
    group = VGroup(chart, block)
    group.vf_chart = chart
    return _finish(group, [note], [answer])


def compare_scope_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    words = _words(labels)
    chart = _chart_from(labels, write)
    notes = _note_row([str(words["this_class"]), str(words["not_everyone"])], write, SPAN)
    group = _stack(chart, notes)
    group.vf_chart = chart
    return _finish(group, [notes[0]], [notes[1]])


def _board_limit() -> float:
    return 3.20 if _portrait() else 11.4


def _card_board(cards: list[int], write: Any, words: dict[str, Any], focus: int | None = None) -> Any:
    from manim import RoundedRectangle, VGroup

    size = _chart_font()
    chips = []
    cats = words["cats"]
    for item in cards:
        name = _label(str(cats[item]), write, size)
        fill = GOLD if focus is not None and item == focus else CARD
        pad_x, pad_y = 0.10, 0.06
        box = RoundedRectangle(
            width=float(name.width) + pad_x * 2,
            height=float(name.height) + pad_y * 2,
            corner_radius=0.06,
            stroke_color=NAVY,
            stroke_width=2,
            fill_color=fill,
            fill_opacity=1,
        )
        chip = VGroup(box, name)
        name.move_to(box.get_center())
        chips.append(chip)
    limit = _board_limit()
    lines: list[Any] = []
    current: list[Any] = []
    current_w = 0.0
    gap = 0.08
    for chip in chips:
        need = float(chip.width) + (gap if current else 0.0)
        if current and current_w + need > limit:
            lines.append(VGroup(*current).arrange(RIGHT, buff=gap))
            current = [chip]
            current_w = float(chip.width)
        else:
            current.append(chip)
            current_w += need
    if current:
        lines.append(VGroup(*current).arrange(RIGHT, buff=gap))
    row = VGroup(*lines).arrange(DOWN, buff=0.06) if lines else VGroup()
    heading = _wrap_lines(str(words["simulated"]), write, size, limit)
    heading.next_to(row, UP, buff=0.10)
    group = VGroup(heading, row)
    group.vf_labels = [heading] + [
        piece for chip in chips for piece in chip if getattr(piece, "text", None)
    ]
    return group


def _tally_table(counts: tuple[int, int, int], write: Any, words: dict[str, Any]) -> Any:
    from manim import Line, VGroup

    size = _chart_font()
    heads = [
        _label(str(words["category"]), write, size),
        _label(str(words["tally"]), write, size),
        _label(str(words["frequency"]), write, size),
    ]
    body = []
    for index, count in enumerate(counts):
        body.append([
            _label(str(words["cats"][index]), write, size),
            _label(_tally_text(count), write, size),
            _label(str(count), write, size),
        ])
    gap_x, gap_y = (0.12, 0.10) if _portrait() else (0.14, 0.10)
    col_w = [0.0, 0.0, 0.0]
    row_h = 0.0
    for row in [heads, *body]:
        for index, cell in enumerate(row):
            col_w[index] = max(col_w[index], float(cell.width))
            row_h = max(row_h, float(cell.height))
    limit = _board_limit()
    if _portrait() and sum(col_w) + gap_x * 2 > limit:
        header = VGroup(*heads).arrange(DOWN, buff=0.04, aligned_edge=LEFT)
        blocks = [header]
        labels = list(heads)
        for name, tally, freq in body:
            line = VGroup(name, tally, freq).arrange(RIGHT, buff=0.14)
            if float(line.width) > limit:
                pair = VGroup(tally, freq).arrange(RIGHT, buff=0.16)
                line = VGroup(name, pair).arrange(DOWN, buff=0.04, aligned_edge=LEFT)
            blocks.append(line)
            labels.extend([name, tally, freq])
        table = VGroup(*blocks).arrange(DOWN, buff=0.10, aligned_edge=LEFT)
        header = blocks[0]
        first = blocks[1]
        rule_y = (float(header.get_bottom()[1]) + float(first.get_top()[1])) / 2.0
        rule = Line(
            [float(table.get_left()[0]), rule_y, 0],
            [float(table.get_right()[0]), rule_y, 0],
            color=NAVY,
            stroke_width=2,
        )
        group = VGroup(table, rule)
        group.vf_labels = labels
        group.vf_header = header
        group.vf_rule = rule
        group.vf_first_row = first
        return group
    rows = [heads, *body]
    table = VGroup()
    labels = []
    y = 0.0
    for row in rows:
        x = 0.0
        line = VGroup()
        for index, cell in enumerate(row):
            cell.move_to([x + col_w[index] / 2.0, y, 0])
            line.add(cell)
            labels.append(cell)
            x += col_w[index] + gap_x
        table.add(line)
        y -= row_h + gap_y
    header = table[0]
    first = table[1]
    rule_y = (float(header.get_bottom()[1]) + float(first.get_top()[1])) / 2.0
    rule = Line(
        [float(table.get_left()[0]), rule_y, 0],
        [float(table.get_right()[0]), rule_y, 0],
        color=NAVY,
        stroke_width=2,
    )
    group = VGroup(table, rule)
    group.vf_labels = labels
    group.vf_header = header
    group.vf_rule = rule
    group.vf_first_row = first
    return group


def tally_cards_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    words = _words(labels)
    cards = _cards_of(labels)
    board = _card_board(cards, write, words)
    notes = _note_row(
        [str(words["cards_once"]), str(words["no_names"]), str(words["no_overlap"])],
        write,
        SPAN,
    )
    notes.next_to(board, DOWN, buff=0.12)
    from manim import VGroup

    group = VGroup(board, notes)
    return _finish(group, [notes[0], notes[1]], [notes[2]])


def tally_fives_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    cards = _cards_of(labels)
    counts = _counts_from_cards(cards)
    marks = VGroup(*[
        _label(f"{words['cats'][index]}  {_tally_text(count)}", write, _chart_font())
        for index, count in enumerate(counts)
    ]).arrange(DOWN, buff=0.10, aligned_edge=LEFT)
    notes = _note_row([str(words["zheng_five"]), str(words["stroke_one"])], write, SPAN)
    notes.next_to(marks, DOWN, buff=0.12)
    group = VGroup(marks, notes)
    return _finish(group, [notes[0]], [notes[1]])


def tally_table_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    counts = _counts_from_cards(_cards_of(labels))
    table = _tally_table(counts, write, words)
    note = _chip(str(words["table_heads"]), write, GOLD)
    note.next_to(table, DOWN, buff=0.12)
    group = VGroup(table, note)
    if float(group.width) > _board_limit():
        note.next_to(table, DOWN, buff=0.10)
    return _finish(group, [table], [note])


def tally_count_board(labels: dict[str, Any], write: Any, focus: int) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    cards = _cards_of(labels)
    counts = _counts_from_cards(cards)
    board = _card_board(cards, write, words, focus=focus)
    answer = _chip(f"{words['cats'][focus]}  {counts[focus]}", write, GOLD)
    answer.next_to(board, DOWN, buff=0.12)
    group = VGroup(board, answer)
    return _finish(group, [board], [answer])


def tally_check_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    cards = _cards_of(labels)
    counts = _counts_from_cards(cards)
    table = _tally_table(counts, write, words)
    total = sum(counts)
    note = _chip(str(words["check_total"]), write, CARD)
    answer = _chip(f"{counts[0]} + {counts[1]} + {counts[2]} = {total}", write, GOLD)
    block = VGroup(note, answer).arrange(DOWN, buff=0.10)
    if _portrait():
        block.next_to(table, DOWN, buff=0.12)
        group = VGroup(table, block)
    else:
        block.next_to(table, RIGHT, buff=0.18)
        group = VGroup(table, block)
    return _finish(group, [note], [answer])


def _scale_fit_row(largest: int, write: Any, words: dict[str, Any]) -> Any:
    from manim import VGroup

    _bind()
    chips = []
    for scale in SCALES:
        reach = scale * MAX_INTERVALS
        fits = largest <= reach
        status = str(words["fits"] if fits else words["will_not_fit"])
        fill = GOLD if not fits else SPAN
        if _portrait():
            # One pill per scale keeps reach and status together. Allow the
            # portrait safe width so English "Will not fit" stays on one line.
            chips.append(_chip(
                f"{scale} → {reach} · {status}", write, fill, max_w=3.40,
            ))
        else:
            reach_chip = _chip(f"{scale} → {reach}", write, fill)
            status_chip = _chip(status, write, fill)
            chips.append(VGroup(reach_chip, status_chip).arrange(RIGHT, buff=0.08))
    row = VGroup(*chips)
    limit = 3.20 if _portrait() else 11.6
    if _portrait():
        row.arrange(DOWN, buff=0.06)
    else:
        row.arrange(RIGHT, buff=0.12)
        if float(row.width) > limit:
            row.arrange(DOWN, buff=0.08)
    row.vf_labels = [
        mob for chip in chips for mob in chip.get_family()
        if isinstance(getattr(mob, "text", None), str) and str(mob.text).strip()
    ]
    return row


def build_fit_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    values = _as_values(labels.get("values"))
    largest = _largest_of(labels, values)
    row = _scale_fit_row(largest, write, words)
    notes = _note_row(
        [str(words["scale_one_short"]), str(words["both_fit"]), str(words["keep_data"])],
        write,
        CARD,
    )
    # Six-interval charts plus the scale chips overflow the caption-safe
    # board, so this beat keeps the fit decision on the chips. Later
    # construct beats draw the grid.
    stack = VGroup(row, notes).arrange(DOWN, buff=0.10)
    return _finish(stack, [notes[0], notes[1]], [notes[2]])


def build_endpoint_board(labels: dict[str, Any], write: Any) -> Any:
    _bind()
    words = _words(labels)
    chart = _chart_from(labels, write, highlight=True)
    notes = _note_row([str(words["between_ticks"]), str(words["keep_data"])], write, SPAN)
    group = _stack(chart, notes)
    group.vf_chart = chart
    return _finish(group, [notes[0]], [notes[1]])


def build_chart_board(labels: dict[str, Any], write: Any, orientation: str) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    chart = _chart_from(labels, write, orientation=orientation)
    title = _chip(str(words["chart_title"]), write, CARD)
    note = _chip(str(words["need_title"]), write, GOLD)
    notes = VGroup(title, note).arrange(DOWN, buff=0.10)
    _place_notes(chart, notes)
    group = VGroup(chart, notes)
    group.vf_chart = chart
    return _finish(group, [title], [note])


def build_both_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    vertical = _chart_from(labels, write, orientation="v", compact=True)
    horizontal = _chart_from(labels, write, orientation="h", compact=True)
    notes = _note_row([str(words["need_title"]), str(words["equal"]), str(words["from_zero"])], write, SPAN)
    if _portrait():
        pair = VGroup(vertical, horizontal).arrange(DOWN, buff=0.08)
    else:
        pair = VGroup(vertical, horizontal).arrange(RIGHT, buff=0.16)
    notes.next_to(pair, DOWN, buff=0.10)
    group = VGroup(pair, notes)
    group.vf_chart = vertical
    return _finish(group, [horizontal, notes[0], notes[1]], [notes[2]])


def build_check_board(labels: dict[str, Any], write: Any) -> Any:
    from manim import VGroup

    _bind()
    words = _words(labels)
    values = _as_values(labels.get("values"))
    chart = _chart_from(labels, write, compact=True)
    table = _tally_table(values, write, words)
    note = _chip(str(words["check_table"]), write, GOLD)
    if _portrait():
        pair = VGroup(chart, table).arrange(DOWN, buff=0.08)
        if float(pair.height) + float(note.height) + 0.08 <= 5.70:
            note.next_to(pair, DOWN, buff=0.08)
            group = VGroup(pair, note)
        else:
            group = VGroup(pair)
            note = table
        group.vf_chart = chart
        return _finish(group, [table], [note])
    pair = VGroup(chart, table).arrange(RIGHT, buff=0.16)
    note.next_to(table, DOWN, buff=0.10)
    group = VGroup(chart, table, note)
    group.vf_chart = chart
    return _finish(group, [table], [note])


def bar_board(labels: dict[str, Any], write: Any) -> Any:
    """Finished picture for one bar_chart beat. Later parts start hidden."""
    _bind()
    mode = str(labels.get("mode") or "").strip()
    part = str(labels.get("part") or "").strip()
    if mode == "parts":
        if part == "labels":
            return parts_labels_board(labels, write)
        if part == "rules":
            return parts_rules_board(labels, write)
        if part == "zero":
            return parts_zero_board(labels, write)
        if part == "feature":
            return parts_feature_board(labels, write)
        if part == "pictures":
            return parts_pictures_board(labels, write)
        return parts_bridge_board(labels, write)
    if mode == "one":
        if part == "intervals":
            return one_intervals_board(labels, write)
        if part == "grow":
            return one_grow_board(labels, write)
        if part == "read":
            return one_read_board(labels, write)
        return one_find_board(labels, write)
    if mode == "compare":
        if part == "equal":
            return compare_equal_board(labels, write)
        if part == "diff":
            return compare_diff_board(labels, write)
        if part == "total":
            return compare_total_board(labels, write)
        if part == "scope":
            return compare_scope_board(labels, write)
        return compare_shared_board(labels, write)
    if mode == "tally":
        if part == "fives":
            return tally_fives_board(labels, write)
        if part == "table":
            return tally_table_board(labels, write)
        if part == "walk":
            return tally_count_board(labels, write, 0)
        if part == "bus":
            return tally_count_board(labels, write, 1)
        if part == "check":
            return tally_check_board(labels, write)
        return tally_cards_board(labels, write)
    if mode == "build":
        if part == "endpoint":
            return build_endpoint_board(labels, write)
        if part == "vertical":
            return build_chart_board(labels, write, "v")
        if part == "horizontal":
            return build_chart_board(labels, write, "h")
        if part == "both":
            return build_both_board(labels, write)
        if part == "check":
            return build_check_board(labels, write)
        return build_fit_board(labels, write)
    if part == "four":
        return scales_four_board(labels, write)
    if part == "equal":
        return scales_equal_board(labels, write)
    if part == "read":
        return scales_read_board(labels, write)
    return scales_ticks_board(labels, write)


def bar_cue(picture: tuple, write: Any, lang: str = "en") -> Any:
    """Small takeaway picture. Existing chart cues stay on the pictogram path."""
    from manim import VGroup

    _bind()
    words = _copy(lang)
    mode = picture[1] if len(picture) > 1 else "parts"
    part = picture[2] if len(picture) > 2 else "bridge"
    if mode == "compare":
        values = tuple(int(item) for item in picture[5]) if len(picture) > 5 else (1, 2, 3)
        focus = int(picture[6]) if len(picture) > 6 else 0
        other = int(picture[7]) if len(picture) > 7 else (2 if focus != 2 else 1)
        if part == "equal":
            return _chip(f"{values[focus]} − {values[other]} = {abs(values[focus] - values[other])}", write, GOLD, 26)
        if part == "diff":
            larger = max(values[focus], values[other])
            smaller = min(values[focus], values[other])
            return _chip(f"{larger} − {smaller} = {larger - smaller}", write, GOLD, 26)
        if part == "total":
            total = sum(values)
            return _chip(f"{values[0]} + {values[1]} + {values[2]} = {total}", write, GOLD, 26)
        if part == "scope":
            return _chip(str(words["this_class"]), write, GOLD, 24)
        return _chip(str(words["shared"]), write, GOLD, 24)
    if mode == "tally":
        cards = list(picture[5]) if len(picture) > 5 else [0, 1, 1, 0, 1, 2]
        counts = _counts_from_cards([int(item) for item in cards])
        if part == "fives":
            return _chip(str(words["zheng_five"]), write, GOLD, 24)
        if part == "table":
            return _chip(str(words["table_heads"]), write, GOLD, 24)
        if part == "walk":
            return _chip(f"{words['cats'][0]}  {counts[0]}", write, GOLD, 26)
        if part == "bus":
            return _chip(f"{words['cats'][1]}  {counts[1]}", write, GOLD, 26)
        if part == "check":
            total = sum(counts)
            return _chip(f"{counts[0]} + {counts[1]} + {counts[2]} = {total}", write, GOLD, 26)
        return _chip(str(words["cards_once"]), write, GOLD, 24)
    if mode == "build":
        if part == "endpoint":
            return _chip(str(words["between_ticks"]), write, GOLD, 24)
        if part == "vertical":
            return _chip(str(words["both_dirs"]), write, GOLD, 24)
        if part == "horizontal":
            return _chip(str(words["right"]), write, GOLD, 24)
        if part == "both":
            return _chip(str(words["need_title"]), write, GOLD, 24)
        if part == "check":
            return _chip(str(words["check_table"]), write, GOLD, 24)
        largest = int(picture[7]) if len(picture) > 7 else 7
        return _chip(f"{words['will_not_fit']}  {largest}", write, GOLD, 24)
    if part in {"read", "pictures", "feature", "intervals", "four"} and len(picture) >= 7:
        values = tuple(int(item) for item in picture[5])
        scale = int(picture[3])
        focus = int(picture[6])
        if part == "feature":
            return _chip(str(words["length"]), write, GOLD, 26)
        if part == "four":
            return _chip(f"4 × {scale} = {reading(4, scale)}", write, GOLD, 26)
        if part == "intervals":
            spaces = intervals_for(values[focus], scale)
            return _chip(f"{spaces} × {scale} = {reading(spaces, scale)}", write, GOLD, 26)
        return _chip(f"{words['cats'][focus]}  {values[focus]}", write, GOLD, 26)
    if mode == "parts" and part == "bridge":
        left = _chip(str(words["pictogram"]), write, CARD, 24)
        right = _chip(str(words["bars"]), write, GOLD, 24)
        return VGroup(left, right).arrange(RIGHT, buff=0.10)
    if part == "zero":
        return _chip(str(words["zero_label"]), write, GOLD, 24)
    if part == "rules":
        return _chip(str(words["start_zero"]), write, GOLD, 24)
    if part == "grow":
        return _chip(str(words["same_turn"]), write, GOLD, 24)
    if part == "equal":
        return _chip(str(words["not_one"]), write, GOLD, 24)
    if part == "ticks":
        return _chip(str(words["check_ticks"]), write, GOLD, 24)
    if part == "labels":
        return _chip(str(words["read_first"]), write, GOLD, 24)
    return _chip(str(words["bars"]), write, GOLD, 26)
