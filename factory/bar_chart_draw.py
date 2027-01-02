"""Bar-chart pictures for the opt-in bar_chart scene.

Manim is imported only when a picture is built. Lessons that never name
``bar_chart`` do not call this module, so pictogram and every earlier scene
keep their drawing. Later compare, tally, and build modes can opt in without
changing these pictures. Diagrams are classroom charts, not printed counts
above the bars.
"""

from __future__ import annotations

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
            "same_turn": "资料不变",
            "check_ticks": "先读数轴刻度",
            "scale_two": "每格2",
            "scale_five": "每格5",
            "equal_steps": "每格数值差和距离都相等",
            "not_one": "一格不一定是1",
            "answer": "答案",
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
            "same_turn": "資料不變",
            "check_ticks": "先讀數軸刻度",
            "scale_two": "每格2",
            "scale_five": "每格5",
            "equal_steps": "每格數值差同距離都相等",
            "not_one": "一格唔一定係1",
            "answer": "答案",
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
        "same_turn": "Same data",
        "check_ticks": "Check the numbered ticks",
        "scale_two": "2 per interval",
        "scale_five": "5 per interval",
        "equal_steps": "Equal steps and equal spaces",
        "not_one": "One square is not always 1",
        "answer": "Answer",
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



def _chip(text: str, write: Any, fill: str, size: int | None = None) -> Any:
    from manim import RoundedRectangle, VGroup

    use = _note_font() if size is None else size
    label = _wrap_lines(text, write, use, _note_width())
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


def _tick_count(values: tuple[int, int, int], scale: int, minimum: int = 1) -> int:
    top = max(values) if values else 0
    count = max(minimum, intervals_for(top, scale) if scale else 1)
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
) -> tuple[float, float, int]:
    size = _chart_font() if size is None else size
    ticks = _tick_count(values, scale, minimum=4 if max(values) >= 4 * scale else 1)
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
) -> int:
    """Keep portrait charts inside the caption-safe width without shrinking labels later."""
    for size in range(_chart_font(), 23, -1):
        plot_w, _plot_h, ticks = _plot_dims(values, scale, orientation, write, words, compact, size)
        tick_texts = [str(reading(step, scale)) for step in range(ticks + 1)]
        tick_w, _tick_h = _widest(tick_texts, write, size)
        cat_w, _cat_h = _widest([str(name) for name in words["cats"]], write, size)
        if orientation == "v":
            width = tick_w + 0.18 + plot_w
        else:
            width = cat_w + 0.16 + plot_w + tick_w * 0.55
        interval = plot_w / max(ticks, 1) if orientation == "h" else 1.0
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
) -> Any:
    """Draw a zero-origin bar chart. Endpoints land on interval × scale."""
    from manim import Line, Rectangle, VGroup

    _bind()
    size = _chart_font()
    if _portrait():
        size = _portrait_chart_font(values, scale, orientation, write, words, compact)
    plot_w, plot_h, ticks = _plot_dims(values, scale, orientation, write, words, compact, size)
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
            length = intervals_for(value, scale) * interval
            lengths.append(length)
            drawn = length if value > 0 else 0.02
            bar = Rectangle(
                width=bar_w,
                height=max(drawn, 0.02),
                stroke_color=NAVY,
                stroke_width=2 if value > 0 else 0,
                fill_color=GOLD if highlight and focus == index else BAR,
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
            length = intervals_for(value, scale) * interval
            lengths.append(length)
            drawn = length if value > 0 else 0.02
            bar = Rectangle(
                width=max(drawn, 0.02),
                height=bar_h,
                stroke_color=NAVY,
                stroke_width=2 if value > 0 else 0,
                fill_color=GOLD if highlight and focus == index else BAR,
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
    return board


def _chart_from(labels: dict[str, Any], write: Any, **extra: Any) -> Any:
    words = _words(labels)
    values = _as_values(labels.get("values"))
    scale = _scale_of(labels)
    orientation = extra.pop("orientation", _orient_of(labels))
    focus = extra.pop("focus", _focus_of(labels) if "focus" in labels else None)
    return draw_chart(values, scale, orientation, write, words, focus=focus, **extra)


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
