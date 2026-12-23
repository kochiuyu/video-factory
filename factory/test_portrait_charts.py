"""Portrait-native 9:16 chart layouts, geometry invariants, and 16:9 regression."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from contact_sheet import PORTRAIT_TILE_W, sheet_layout_for_lesson, write_lesson_sheets
from slides import (
    PORTRAIT_FLOORS,
    PORTRAIT_SPEC,
    beat_stamp,
    capture_landscape_fit_warnings,
    render_beat,
)
from slides.chart_geom import (
    LANDSCAPE_AXES_PADS,
    LANDSCAPE_BALANCE_INSET,
    LANDSCAPE_BOX_LINE_INSET,
    LANDSCAPE_DAG_RADIUS,
    LANDSCAPE_DEV_GUTTER,
    LANDSCAPE_MARGIN,
    LANDSCAPE_PAIR_BOX_AXIS_X,
    LANDSCAPE_PAIR_BOX_CENTERS,
    LANDSCAPE_QUAD_LEFT_PAD,
    LANDSCAPE_QUAD_LEFT_PAD_AXIS,
    LANDSCAPE_RATIO_INSET,
    LANDSCAPE_RULER_CLOUD_W,
    LANDSCAPE_RULER_INSET,
    any_overlap,
    axes_pads,
    balance_layout,
    box_line_x,
    chart_frame,
    chip_grid,
    coin_layout,
    dag_plot,
    dag_radius,
    dev_bars_layout,
    freq_bar_layout,
    pair_box_layout,
    pair_boxes,
    plot_box_for,
    quad_ruler_layout,
    quad_scatter_layout,
    rank_chip_boxes,
    ratio_bar_layout,
    turns_boxes,
)
from slides.spec import LANDSCAPE_SPEC, use_frame
from slides.stamps import LAYOUT_VERSION
from theme import load_theme
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
THEME_NAME = "cuhk-navy"
CHART_VISUALS = (
    "rank_line",
    "freq_bars",
    "balance_line",
    "box_line",
    "dev_bars",
    "ratio_bars",
    "quad_scatter",
    "pair",
    "pair_chart",
    "pair_box",
    "pair_slope",
    "redraw",
    "turns",
    "shrink",
    "mix",
    "coin",
    "schematic_chart",
    "dag",
)
FIXTURES = (
    ROOT / "factory" / "fixtures" / "freq_bars.yaml",
    ROOT / "factory" / "fixtures" / "quad_scatter.yaml",
    ROOT / "factory" / "fixtures" / "rank_line.yaml",
    ROOT / "factory" / "fixtures" / "box_line.yaml",
    ROOT / "factory" / "fixtures" / "dev_bars.yaml",
    ROOT / "factory" / "fixtures" / "ratio_bars.yaml",
    ROOT / "factory" / "fixtures" / "quad_ruler.yaml",
    ROOT / "factory" / "fixtures" / "balance_line.yaml",
)
TITLE_Y = 280


def _close(*images) -> None:
    for image in images:
        if image is not None:
            image.close()


def _theme():
    return load_theme(THEME_NAME)


def _portrait_lesson(lesson: dict) -> dict:
    out = dict(lesson)
    out["format"] = "9:16"
    return out


def _beat(visual: str, **extra) -> dict:
    beat = {
        "id": visual,
        "visual": visual,
        "seconds": 10,
        "title_en": visual.replace("_", " "),
        "title_zh": visual,
        "en": "Chart.",
        "zh": "图。",
    }
    beat.update(extra)
    return beat


def _synthetic_beats() -> dict[str, dict]:
    return {
        "pair": _beat(
            "pair",
            left_en="Shop A", left_zh="A店", right_en="Shop B", right_zh="B店",
            lrows=2, lcols=2, rrows=2, rcols=2,
            lcol1_en="Cups", lcol2_en="Rent", lrow1_en="Mon", lrow2_en="Tue",
            lc11="12", lc12="8", lc21="9", lc22="7",
            rcol1_en="Cups", rcol2_en="Rent", rrow1_en="Mon", rrow2_en="Tue",
            rc11="20", rc12="11", rc21="18", rc22="10",
            footer_en="Same days", footer_zh="同一天",
        ),
        "pair_chart": _beat(
            "pair_chart",
            left_en="Narrow", left_zh="窄", right_en="Wide", right_zh="宽",
            left_note_en="Many bins", left_note_zh="多组",
            right_note_en="Few bins", right_note_zh="少组",
            footer_en="Width changes", footer_zh="组距改变",
        ),
        "pair_box": _beat(
            "pair_box",
            left_en="Left shop", left_zh="左店", right_en="Right shop", right_zh="右店",
            footer_en="Same cups", footer_zh="同样杯数",
        ),
        "pair_slope": _beat(
            "pair_slope",
            left_en="Monday A", left_zh="周一A", right_en="Monday B", right_zh="周一B",
            left_points="1,2;2,3;3,5", right_points="1,4;2,3;3,2",
            left_fit="1,2;3,5", right_fit="1,4;3,2",
            footer_en="Tilt flipped", footer_zh="斜率反了",
        ),
        "redraw": _beat(
            "redraw",
            left_en="First", left_zh="第一次", right_en="Second", right_zh="第二次",
            l1_en="Shop A", l2_en="Shop B", l3_en="Shop C",
            r1_en="Shop D", r2_en="Shop B", r3_en="Shop E",
            footer_en="Repeats", footer_zh="重复",
        ),
        "turns": _beat(
            "turns",
            days="Mon;Tue;Wed;Thu;Fri", hold=3,
            footer_en="Wednesday sits out", footer_zh="周三轮空",
        ),
        "shrink": _beat(
            "shrink",
            full=80, pulled=25, unit_en="cups", unit_zh="杯",
            footer_en="Toward zero", footer_zh="拉向零",
        ),
        "mix": _beat(
            "mix",
            left_en="Rent story", left_zh="租金故事",
            right_en="Already story", right_zh="原本故事",
            gap_en="420 − 310",
            footer_en="Two stories", footer_zh="两个故事",
        ),
        "coin": _beat(
            "coin",
            left_en="Chosen", left_zh="选定", right_en="Drawn", right_zh="抽出",
            footer_en="Two faces", footer_zh="两面",
        ),
        "dag": _beat(
            "dag",
            n1_id="Price", n1_label_en="Price", n1_label_zh="价格",
            n2_id="Demand", n2_label_en="Demand", n2_label_zh="需求",
            n3_id="Sales", n3_label_en="Sales", n3_label_zh="销量",
            n4_id="Cost", n4_label_en="Cost", n4_label_zh="成本",
            n5_id="Profit", n5_label_en="Profit", n5_label_zh="利润",
            edges="Price->Demand; Demand->Sales; Cost->Profit; Sales->Profit",
            highlight="Demand->Sales",
            role_en="Demand is the mediator", role_zh="需求是中介",
        ),
        "schematic_chart": _beat(
            "schematic_chart",
            chart="scatter",
            x_en="Rent", x_zh="租金", y_en="Cups", y_zh="杯数",
            note_en="Far shop", note_zh="远处的店",
            points="9400,310;18600,420",
            fit="9400,310;18600,420",
        ),
        "rank_line": _beat(
            "rank_line",
            values="80;200;120", order="sorted", mark="middle",
            footer_en="Middle = 120", footer_zh="中间 = 120",
        ),
        "freq_bars": _beat(
            "freq_bars",
            labels_en="Small;Medium;Large", labels_zh="小杯;中杯;大杯",
            counts="40;280;100", mark="tallest",
            footer_en="Mode = Medium", footer_zh="众数 = 中杯",
        ),
        "balance_line": _beat(
            "balance_line",
            values="250;300;350;500",
            labels_en="A;B;C;D", labels_zh="A;B;C;D",
            footer_en="Left equals right", footer_zh="左右相等",
        ),
        "box_line": _beat(
            "box_line",
            values="280;310;360;390;420",
            footer_en="The box holds the middle shops", footer_zh="箱子框住中间的店",
        ),
        "dev_bars": _beat(
            "dev_bars",
            values="300;330;365;400;430", mean=365,
            labels_en="Day 1;Day 2;Day 3;Day 4;Day 5",
            labels_zh="第1天;第2天;第3天;第4天;第5天",
            footer_en="Minus below, plus above", footer_zh="负号在下，正号在上",
        ),
        "ratio_bars": _beat(
            "ratio_bars",
            means="300;3000", sds="30;150",
            labels_en="Shop A;Shop B", labels_zh="A店;B店",
            unit_en="cups", unit_zh="杯",
            footer_en="A is 10 percent", footer_zh="A店是百分之十",
        ),
        "quad_scatter": _beat(
            "quad_scatter",
            xs="10000;12000;14000;16000;19000",
            ys="300;330;360;400;450",
            labels_en="Shop A;Shop B;Shop C;Shop D;Shop E",
            labels_zh="A店;B店;C店;D店;E店",
            x_en="Rent", x_zh="租金", y_en="Cups", y_zh="杯数",
            footer_en="Products stay positive", footer_zh="乘积保持为正",
        ),
    }


def _paint(beat, lesson, code="en", second=None):
    image = None
    try:
        with capture_landscape_fit_warnings() as warnings:
            image = render_beat(
                beat, lesson, 1, 1, code, _theme(), second_lang=second,
            )
        return image, list(warnings)
    except Exception:
        _close(image)
        raise


class LandscapeChartGeometryLock(unittest.TestCase):
    def test_landscape_helpers_keep_historical_constants(self):
        with use_frame(LANDSCAPE_SPEC):
            self.assertEqual(axes_pads(), LANDSCAPE_AXES_PADS)
            self.assertEqual(LANDSCAPE_AXES_PADS, (96, 72, 18, 24))
            self.assertEqual(LANDSCAPE_MARGIN, 64)
            self.assertEqual(LANDSCAPE_PAIR_BOX_CENTERS, (620, 1180))
            self.assertEqual(LANDSCAPE_PAIR_BOX_AXIS_X, 150)
            self.assertEqual(LANDSCAPE_DEV_GUTTER, 268)
            self.assertEqual(LANDSCAPE_QUAD_LEFT_PAD_AXIS, 196)
            self.assertEqual(LANDSCAPE_QUAD_LEFT_PAD, 96)
            self.assertEqual(LANDSCAPE_BOX_LINE_INSET, 190)
            self.assertEqual(LANDSCAPE_BALANCE_INSET, 130)
            self.assertEqual(LANDSCAPE_RATIO_INSET, 100)
            self.assertEqual(LANDSCAPE_RULER_INSET, 140)
            self.assertEqual(LANDSCAPE_RULER_CLOUD_W, 240)
            self.assertEqual(LANDSCAPE_DAG_RADIUS, 96)
            frame = chart_frame(TITLE_Y)
            self.assertFalse(frame.portrait)
            self.assertEqual(frame.margin, 64)
            lay = pair_box_layout(frame, "Same cups")
            self.assertEqual((lay["left_cx"], lay["right_cx"]), (620, 1180))
            self.assertEqual(lay["ax"], 150)
            self.assertEqual(dag_radius(frame), 96)
            self.assertEqual(box_line_x(frame, False)["x_left"], 190)
            self.assertEqual(balance_layout(frame, None, False, False)["x_left"], 130)
            self.assertEqual(dev_bars_layout(
                frame, None, dual_labels=False, has_labels=True, two_shops=False, power=1,
            )["gut"], 268)

    def test_layout_version_stays_on_the_table_grid_fit_stamp(self):
        self.assertEqual(LAYOUT_VERSION, "2026-12-23-wave7-full-portrait-fit-v1")

    def test_landscape_chart_fixtures_stay_warning_free(self):
        theme_stamp_checked = False
        for path in FIXTURES:
            lesson = load_lesson(path)
            for beat in lesson["beats"]:
                for code, second in (("en", None), ("zh", None), ("en", "zh")):
                    with self.subTest(path=path.name, beat=beat["id"], code=code, second=second):
                        image, warnings = _paint(beat, lesson, code, second)
                        try:
                            self.assertEqual(image.size, (1920, 1080))
                            self.assertEqual(warnings, [])
                        finally:
                            _close(image)
            if not theme_stamp_checked:
                land = beat_stamp(lesson["beats"][0], "en", None, _theme(), None, format=None, lesson=lesson)
                port_lesson = _portrait_lesson(lesson)
                port = beat_stamp(
                    port_lesson["beats"][0], "en", None, _theme(), None,
                    format="9:16", lesson=port_lesson,
                )
                self.assertNotEqual(land, port)
                theme_stamp_checked = True


class PortraitChartGeometry(unittest.TestCase):
    def test_portrait_frame_plot_and_caption_clearance(self):
        with use_frame(PORTRAIT_SPEC):
            self.assertEqual(axes_pads(), (112, 96, 28, 28))
            frame = chart_frame(TITLE_Y)
            self.assertTrue(frame.portrait)
            self.assertEqual((frame.width, frame.height), (1080, 1920))
            self.assertLess(frame.panel[3], frame.caption_safe)
            self.assertLessEqual(frame.panel[3], frame.content_bottom)
            self.assertGreater(frame.box_h, 900)
            footer = "Same cups\n同样杯数"
            for kind in ("quad_scatter", "quad_ruler", "schematic_chart", "freq_bars"):
                plot = plot_box_for(kind, frame, footer)
                self.assertGreaterEqual(plot[0], 0, kind)
                self.assertLessEqual(plot[2], 1080, kind)
                self.assertGreater(plot[1], frame.header_bottom - 4, kind)
                self.assertLess(plot[3], frame.caption_safe, kind)
                self.assertGreater(plot[3] - plot[1], 360, kind)
            pair = pair_box_layout(frame, footer)
            self.assertGreater(pair["left_cx"], pair["ax"])
            self.assertLess(pair["right_cx"] + pair["box_half"], 1080)
            self.assertGreater(pair["tick_x"], 0)
            self.assertGreaterEqual(pair["ax"] - pair["tick_x"], 96)
            self.assertLess(pair["bottom"], frame.caption_safe)
            self.assertEqual(dag_radius(frame), 92)
            plot = dag_plot(frame, footer)
            self.assertLess(plot[3], frame.caption_safe)
            scatter = quad_scatter_layout(frame, footer, y_axis=True, x_axis=True, dual=True)
            self.assertLess(scatter["plot"][3], frame.caption_safe)
            ruler = quad_ruler_layout(frame, footer, bilingual=True)
            self.assertLess(ruler["rail_y"], frame.caption_safe)
            bars = freq_bar_layout(3, frame, footer, True)
            self.assertLess(bars["axis_y"] + bars["label_band"], frame.caption_safe)
            ratio = ratio_bar_layout(4, frame, footer, True)
            self.assertGreaterEqual(ratio["bw"], 184)
            self.assertTrue(ratio["stack_notes"])
            dev = dev_bars_layout(
                frame, footer, dual_labels=True, has_labels=True, two_shops=False, power=3,
            )
            slot = (dev["x_right"] - dev["x_left"]) / 5
            self.assertGreaterEqual(slot, 160)
            self.assertLess(dev["bottom"], frame.caption_safe)
            coin = coin_layout(frame, footer)
            self.assertLess(coin["x"] + coin["d"] * 2 + coin["gap"], 1080)
            line = box_line_x(frame, False)
            self.assertGreater(line["x_left"], frame.inner_l - 1)
            self.assertLess(line["x_right"], frame.inner_r + 1)

    def test_portrait_chips_and_pairs_do_not_overlap(self):
        with use_frame(PORTRAIT_SPEC):
            frame = chart_frame(TITLE_Y)
            footer = "Share 30 and 40\n平分 30 和 40"
            six = rank_chip_boxes(6, frame, footer=footer, span=False, has_labels=False)
            self.assertEqual(len(six), 6)
            self.assertFalse(any_overlap(six, pad=4))
            lefts = sorted({box[0] for box in six})
            self.assertEqual(len(lefts), 2)
            for box in six:
                self.assertGreaterEqual(box[0], frame.inner_l)
                self.assertLessEqual(box[2], frame.inner_r)
                self.assertLess(box[3], frame.caption_safe)
            three = rank_chip_boxes(3, frame, footer=footer, span=False, has_labels=True)
            self.assertEqual(len({box[0] for box in three}), 1)
            self.assertFalse(any_overlap(three, pad=4))
            turns = turns_boxes(5, frame, footer)
            self.assertEqual(len(turns), 5)
            self.assertFalse(any_overlap(turns, pad=4))
            self.assertEqual(len({box[0] for box in turns}), 2)
            left, right = pair_boxes(frame, footer=footer, gap=20, top_pad=56, foot_pad=80)
            self.assertFalse(any_overlap([left, right], pad=4))
            self.assertGreaterEqual(left[0], frame.inner_l)
            self.assertLessEqual(right[2], frame.inner_r)
            self.assertLess(right[3], frame.caption_safe)
            self.assertGreater(left[3] - left[1], 200)
            mix = chip_grid(
                2, frame, top=frame.header_bottom + 80, bottom=frame.header_bottom + 320,
                cols=1, max_chip_w=frame.inner_r - frame.inner_l, max_chip_h=88,
            )
            self.assertEqual(len(mix), 2)
            self.assertFalse(any_overlap(mix, pad=4))


class PortraitChartPaint(unittest.TestCase):
    def _assert_clean(self, beat, lesson, code, second, size):
        image, warnings = _paint(beat, lesson, code, second)
        try:
            self.assertEqual(image.size, size)
            self.assertEqual(warnings, [], warnings)
        finally:
            _close(image)

    def test_every_chart_renderer_paints_portrait_mono_and_bilingual(self):
        covered = set()
        fixtures_by_visual = {}
        for path in FIXTURES:
            lesson = _portrait_lesson(load_lesson(path))
            for beat in lesson["beats"]:
                fixtures_by_visual.setdefault(beat["visual"], []).append((lesson, beat))
                covered.add(beat["visual"])
        synthetics = _synthetic_beats()
        for visual in CHART_VISUALS:
            covered.add(visual)
            if visual in fixtures_by_visual:
                cases = fixtures_by_visual[visual]
            else:
                beat = synthetics[visual]
                lesson = {
                    "id": f"PORT-{visual}",
                    "format": "9:16",
                    "title_en": visual,
                    "title_zh": visual,
                    "beats": [beat],
                }
                cases = [(lesson, beat)]
            for lesson, beat in cases:
                for code, second in (("en", None), ("zh", None), ("en", "zh")):
                    with self.subTest(visual=visual, beat=beat["id"], code=code, second=second):
                        self._assert_clean(beat, lesson, code, second, (1080, 1920))
        self.assertEqual(covered, set(CHART_VISUALS))
        ruler = _portrait_lesson(load_lesson(ROOT / "factory" / "fixtures" / "quad_ruler.yaml"))
        self.assertEqual(ruler["beats"][0].get("mode"), "ruler")
        for code, second in (("en", None), ("en", "zh")):
            with self.subTest(visual="quad_ruler", code=code, second=second):
                self._assert_clean(ruler["beats"][0], ruler, code, second, (1080, 1920))

    def test_portrait_floors_stay_at_or_above_readable_minima(self):
        self.assertEqual(PORTRAIT_FLOORS["caption"], 28)
        self.assertEqual(PORTRAIT_FLOORS["body"], 32)
        self.assertEqual(PORTRAIT_FLOORS["number"], 72)
        lesson = _portrait_lesson(load_lesson(FIXTURES[0]))
        image, warnings = _paint(lesson["beats"][0], lesson, "en", "zh")
        try:
            self.assertEqual(warnings, [])
            self.assertFalse(any("below readable floor" in item for item in warnings))
        finally:
            _close(image)

    def test_freq_bars_and_quad_scatter_fixtures_paint_in_portrait(self):
        for path in (
            ROOT / "factory" / "fixtures" / "freq_bars.yaml",
            ROOT / "factory" / "fixtures" / "quad_scatter.yaml",
        ):
            lesson = _portrait_lesson(load_lesson(path))
            for beat in lesson["beats"]:
                for code, second in (("en", None), ("en", "zh")):
                    with self.subTest(path=path.name, beat=beat["id"], code=code, second=second):
                        self._assert_clean(beat, lesson, code, second, (1080, 1920))


class PortraitStatCubeAndDialFit(unittest.TestCase):
    CASES = (
        ("STAT/STAT-M01-T11-SKEW.yaml", "shape", "balance_line"),
        ("STAT/STAT-M01-T11-SKEW.yaml", "cubes_a", "dev_bars"),
        ("STAT/STAT-M01-T11-SKEW.yaml", "cubes_b", "dev_bars"),
        ("STAT/STAT-M01-T12-KURT.yaml", "cubes", "dev_bars"),
        ("STAT/STAT-M01-T15-RECAP.yaml", "dials", "table_grid"),
        ("STAT/STAT-M01-T15-RECAP.yaml", "picture", "rank_line"),
        ("STAT/STAT-M01-T15-RECAP.yaml", "assoc", "dag"),
    )
    LANGS = (
        ("en", None),
        ("zh", None),
        ("zh_hk", None),
        ("en", "zh"),
        ("en", "zh_hk"),
    )

    def test_stat_m01_t11_t12_t15_portrait_charts_clear_body_width(self):
        failures = []
        checked = 0
        for rel, beat_id, visual in self.CASES:
            path = ROOT / "lessons" / rel
            lesson = _portrait_lesson(load_lesson(path))
            beat = next(item for item in lesson["beats"] if item.get("id") == beat_id)
            self.assertEqual(beat.get("visual"), visual, f"{rel}:{beat_id}")
            index = lesson["beats"].index(beat) + 1
            n = len(lesson["beats"])
            for code, second in self.LANGS:
                checked += 1
                image = None
                try:
                    with capture_landscape_fit_warnings() as warnings:
                        image = render_beat(
                            beat, lesson, index, n, code, _theme(), second_lang=second,
                        )
                    bad = [
                        row for row in warnings
                        if "overflow:" in row or "collision:" in row
                    ]
                    if image.size != (1080, 1920):
                        failures.append(f"{path.name}:{beat_id} {code}+{second or '-'} size={image.size}")
                    if bad:
                        failures.append(f"{path.name}:{beat_id} {code}+{second or '-'} {bad}")
                finally:
                    _close(image)
        self.assertEqual(checked, len(self.CASES) * len(self.LANGS))
        self.assertEqual(failures, [])

    def test_stat_m01_t11_t12_t15_landscape_charts_stay_clean(self):
        failures = []
        for rel, beat_id, visual in self.CASES:
            path = ROOT / "lessons" / rel
            lesson = load_lesson(path)
            beat = next(item for item in lesson["beats"] if item.get("id") == beat_id)
            self.assertEqual(beat.get("visual"), visual, f"{rel}:{beat_id}")
            index = lesson["beats"].index(beat) + 1
            n = len(lesson["beats"])
            for code, second in (("en", None), ("en", "zh")):
                image = None
                try:
                    with capture_landscape_fit_warnings() as warnings:
                        image = render_beat(
                            beat, lesson, index, n, code, _theme(), second_lang=second,
                        )
                    bad = [
                        row for row in warnings
                        if "overflow:" in row or "collision:" in row
                    ]
                    if image.size != (1920, 1080):
                        failures.append(f"{path.name}:{beat_id} {code}+{second or '-'} size={image.size}")
                    if bad:
                        failures.append(f"{path.name}:{beat_id} landscape {code}+{second or '-'} {bad}")
                finally:
                    _close(image)
        self.assertEqual(failures, [])


class PortraitChartContactSheet(unittest.TestCase):
    def test_portrait_chart_lesson_uses_tall_contact_tiles(self):
        lesson = _portrait_lesson(load_lesson(ROOT / "factory" / "fixtures" / "freq_bars.yaml"))
        layout = sheet_layout_for_lesson(lesson)
        self.assertTrue(layout.portrait)
        self.assertEqual(layout.tile_w, PORTRAIT_TILE_W)
        self.assertEqual((layout.frame_w, layout.frame_h), (1080, 1920))
        self.assertGreater(layout.sample_h, layout.tile_w)
        self.assertEqual(layout.sample_h, round(1920 * PORTRAIT_TILE_W / 1080))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True,
                render=True, stage_cards=False, measure_fit=True, out_root=root,
            )
            manifest_path = out_dir / "contact-sheets" / "manifest.json"
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["format"], "9:16")
            self.assertEqual(payload["tile_w"], PORTRAIT_TILE_W)
            tiles = payload["cells"]["en"]["tiles"]
            self.assertTrue(tiles)
            box = tiles[0]["box"]
            self.assertEqual(box[2] - box[0], PORTRAIT_TILE_W)
            self.assertEqual(box[3] - box[1], layout.sample_h)
            self.assertGreater(box[3] - box[1], box[2] - box[0])
            sheet = None
            try:
                with Image.open(out_dir / "contact-sheets" / "en.png") as opened:
                    sheet = opened.convert("RGB")
                    sheet.load()
                self.assertGreater(box[3] - box[1], box[2] - box[0])
                self.assertGreater(sheet.width, PORTRAIT_TILE_W)
            finally:
                _close(sheet)
            fit_msgs = payload.get("landscape_fit_warnings") or []
            self.assertEqual(fit_msgs, [])


class PortraitChartTitleClearance(unittest.TestCase):
    def test_painted_chart_keeps_teaching_pixels_above_caption_safe(self):
        lesson = _portrait_lesson(load_lesson(ROOT / "factory" / "fixtures" / "quad_scatter.yaml"))
        image, warnings = _paint(lesson["beats"][0], lesson, "en", "zh")
        probe = None
        try:
            self.assertEqual(warnings, [])
            probe = image.convert("RGB")
            # Caption-safe band starts at 1655. Teaching chrome may use the
            # cream footer, but the navy plot must end above that floor.
            navy = (11, 31, 58)
            from mux import caption_safe_top
            safe = caption_safe_top(1920)
            hits = 0
            pix = probe.load()
            for y in range(safe, 1920):
                for x in range(80, 1000, 8):
                    if pix[x, y] == navy:
                        hits += 1
            self.assertEqual(hits, 0)
        finally:
            _close(image, probe)


if __name__ == "__main__":
    unittest.main()
