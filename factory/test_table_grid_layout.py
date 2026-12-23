"""Collision-safe table_grid geometry, painted separation, and corpus fit."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides import CONTENT_BOTTOM, capture_landscape_fit_warnings, render_beat
from slides.canvas import draw_kicker, draw_title, new_canvas, resolve_kicker
from slides.renderers_core import _table_grid_geometry, _table_measure_pair, _table_wrap_lines
from slides.spec import LANDSCAPE_SPEC, PORTRAIT_SPEC, readable_floor, use_frame
from slides.typography import field2, mixed_length
from theme import load_theme
from validate import fit_check_warnings, load_lesson, painted_fit_failures


ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "lessons"
THEME_NAME = "cuhk-navy"
WHITE = (255, 255, 255)
GOLD = (196, 163, 90)
LANGS = (("en", None), ("zh", None), ("zh_hk", None), ("zh", "en"), ("zh_hk", "en"))


def _close(*images) -> None:
    for image in images:
        closer = getattr(image, "close", None)
        if callable(closer):
            closer()


def _theme():
    return load_theme(THEME_NAME)


def _title_y(beat, lesson, code, second, theme) -> int:
    img, draw = new_canvas(theme)
    try:
        kicker = resolve_kicker(beat, code)
        if second:
            other = resolve_kicker(beat, second)
            if other and other != kicker:
                kicker = f"{kicker}  {other}" if kicker else other
        draw_kicker(draw, kicker, theme)
        title = field2(beat, "title", code, second) or field2(lesson, "title", code, second)
        return int(draw_title(draw, title, theme))
    finally:
        _close(img)


def _geom(beat, lesson, code, second, theme, frame):
    with use_frame(frame):
        y = _title_y(beat, lesson, code, second, theme)
        img, draw = new_canvas(theme)
        try:
            return _table_grid_geometry(draw, beat, code, y, second)
        finally:
            _close(img)


def _grid_beat(rows: int, *, bilingual: bool) -> dict:
    beat = {
        "id": f"grid{rows}",
        "visual": "table_grid",
        "seconds": 12,
        "rows": rows,
        "cols": 2,
        "kicker_en": "Figures",
        "kicker_zh": "资料",
        "kicker_zh_hk": "資料",
        "title_en": "Ledger figures",
        "title_zh": "对照资料",
        "title_zh_hk": "對照資料",
        "col1_en": "Old rule",
        "col1_zh": "原方法",
        "col1_zh_hk": "舊方法",
        "col2_en": "New rule",
        "col2_zh": "新方法",
        "col2_zh_hk": "新方法",
        "footer_en": "Reported result stays readable",
        "footer_zh": "报告业绩保持可读",
        "footer_zh_hk": "呈報業績保持可讀",
        "en": "Read the ledger.",
        "zh": "看对照表。",
        "zh_hk": "睇對照表。",
    }
    labels = (
        ("Sales", "销售额", "銷售額"),
        ("Branch operating costs", "门店运营成本", "分店營運成本"),
        ("Branch rent", "门店租金", "分店租金"),
        ("Allocated head-office costs", "分摊的总部成本", "分攤的總部成本"),
    )
    for i in range(rows):
        en, zh, hk = labels[i]
        beat[f"row{i + 1}_en"] = en
        beat[f"row{i + 1}_zh"] = zh
        beat[f"row{i + 1}_zh_hk"] = hk
        beat[f"c{i + 1}1"] = str(1000 * (i + 1))
        beat[f"c{i + 1}2"] = str(1100 * (i + 1))
        if bilingual:
            beat[f"c{i + 1}1_en"] = f"Value {i + 1}"
            beat[f"c{i + 1}1_zh"] = f"数值{i + 1}"
            beat[f"c{i + 1}1_zh_hk"] = f"數值{i + 1}"
    return beat


def _lesson_for(beat: dict, fmt: str | None = None) -> dict:
    lesson = {
        "id": "GRID-FIT",
        "title_en": "Grid fit",
        "title_zh": "表格适配",
        "title_zh_hk": "表格適配",
        "duration_target_s": 12,
        "beats": [beat],
    }
    if fmt:
        lesson["format"] = fmt
    return lesson


def _assert_clear(test, geom) -> None:
    test.assertLessEqual(geom.last_row_bottom, geom.grid_bottom)
    test.assertLessEqual(geom.grid_bottom, geom.panel_bottom)
    test.assertLessEqual(geom.panel_bottom, geom.content_bottom)
    test.assertGreaterEqual(geom.footer_top, geom.last_row_bottom)
    test.assertLessEqual(geom.footer_bottom, geom.panel_bottom)
    test.assertGreater(geom.footer_bottom, geom.footer_top)
    test.assertGreaterEqual(geom.grid_bottom, geom.last_row_bottom)
    for box in geom.cell_boxes[-1]:
        test.assertLessEqual(box[3], geom.grid_bottom)
        test.assertLess(box[3], geom.footer_top)


def _row_white_bottom(image: Image.Image, geom) -> int | None:
    pix = image.load()
    last = None
    x0 = geom.grid_left
    x1 = min(image.size[0] - 1, geom.grid_right)
    y0 = geom.grid_top
    y1 = min(image.size[1] - 1, geom.panel_bottom)
    for y in range(y0, y1 + 1):
        hits = 0
        for x in range(x0, x1):
            if pix[x, y][:3] == WHITE:
                hits += 1
                if hits >= 12:
                    last = y
                    break
    return last


def _gold_footer_top(image: Image.Image, geom) -> int | None:
    pix = image.load()
    y0 = geom.last_row_bottom + 1
    y1 = min(image.size[1] - 1, geom.panel_bottom - 1)
    for y in range(y0, y1 + 1):
        hits = 0
        for x in range(120, image.size[0] - 120):
            if pix[x, y][:3] == GOLD:
                hits += 1
                if hits >= 8:
                    return y
    return None


def _white_in_band(image: Image.Image, y0: int, y1: int) -> int:
    pix = image.load()
    hits = 0
    top = max(0, y0)
    bot = min(image.size[1], y1)
    for y in range(top, bot):
        for x in range(80, image.size[0] - 80):
            if pix[x, y][:3] == WHITE:
                hits += 1
    return hits


class TableGridGeometryUnits(unittest.TestCase):
    def test_three_and_four_row_mono_and_bilingual_stay_clear(self):
        theme = _theme()
        for rows in (3, 4):
            for bilingual in (False, True):
                beat = _grid_beat(rows, bilingual=bilingual)
                lesson = _lesson_for(beat)
                langs = (("en", None), ("zh", None), ("zh_hk", None))
                if bilingual:
                    langs = langs + (("zh", "en"), ("zh_hk", "en"))
                for code, second in langs:
                    with self.subTest(rows=rows, bilingual=bilingual, code=code, second=second):
                        geom = _geom(beat, lesson, code, second, theme, LANDSCAPE_SPEC)
                        _assert_clear(self, geom)
                        self.assertEqual(geom.rows, rows)
                        self.assertGreaterEqual(geom.ch, 1)

    def test_footer_band_sits_below_the_last_row(self):
        theme = _theme()
        beat = _grid_beat(4, bilingual=True)
        lesson = _lesson_for(beat)
        geom = _geom(beat, lesson, "zh", "en", theme, LANDSCAPE_SPEC)
        _assert_clear(self, geom)
        self.assertGreaterEqual(geom.footer_top, geom.grid_bottom)
        self.assertLessEqual(geom.grid_bottom, geom.footer_top)
        self.assertLess(geom.last_row_bottom, geom.footer_top)
        self.assertLessEqual(geom.footer_bottom, geom.panel_bottom)
        self.assertLessEqual(geom.panel_bottom, int(CONTENT_BOTTOM))


class PaintedLedgerSeparation(unittest.TestCase):
    def _paint(self, lesson, beat, code, second, theme):
        index = lesson["beats"].index(beat) + 1
        return render_beat(
            beat, lesson, index, len(lesson["beats"]),
            code, theme, second_lang=second,
        )

    def test_acc_01_and_acc_02_landscape_zh_en_keep_footer_clear(self):
        theme = _theme()
        for lesson_id in ("ACC-01", "ACC-02"):
            path = next(LESSONS.rglob(f"{lesson_id}.yaml"))
            lesson = load_lesson(path)
            beat = next(item for item in lesson["beats"] if item.get("visual") == "table_grid")
            geom = _geom(beat, lesson, "zh", "en", theme, LANDSCAPE_SPEC)
            image = None
            tmp = None
            try:
                image = self._paint(lesson, beat, "zh", "en", theme)
                self.assertEqual(image.size, (1920, 1080))
                _assert_clear(self, geom)
                last_white = _row_white_bottom(image, geom)
                gold_top = _gold_footer_top(image, geom)
                self.assertIsNotNone(last_white, lesson_id)
                self.assertIsNotNone(gold_top, lesson_id)
                assert last_white is not None and gold_top is not None
                self.assertLessEqual(last_white, geom.last_row_bottom)
                self.assertGreaterEqual(gold_top, geom.footer_top)
                self.assertGreater(gold_top, last_white)
                self.assertGreaterEqual(gold_top - last_white, 4)
                self.assertEqual(_white_in_band(image, geom.footer_top, geom.panel_bottom), 0)
                self.assertEqual(_white_in_band(image, int(CONTENT_BOTTOM), image.size[1]), 0)
                with tempfile.TemporaryDirectory() as folder:
                    tmp = Path(folder) / f"{lesson_id}.png"
                    image.save(tmp)
                    _close(image)
                    image = None
                    self.assertTrue(tmp.is_file())
                    with Image.open(tmp) as saved:
                        saved.load()
                        self.assertEqual(saved.size, (1920, 1080))
                    tmp.unlink()
                    self.assertFalse(tmp.exists())
            finally:
                _close(image)

    def test_portrait_acc_02_stays_1080x1920_and_clear(self):
        theme = _theme()
        path = next(LESSONS.rglob("ACC-02.yaml"))
        lesson = dict(load_lesson(path))
        lesson["format"] = "9:16"
        beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
        geom = _geom(beat, lesson, "zh", "en", theme, PORTRAIT_SPEC)
        image = None
        try:
            image = self._paint(lesson, beat, "zh", "en", theme)
            self.assertEqual(image.size, (1080, 1920))
            _assert_clear(self, geom)
            last_white = _row_white_bottom(image, geom)
            gold_top = _gold_footer_top(image, geom)
            self.assertIsNotNone(last_white)
            self.assertIsNotNone(gold_top)
            assert last_white is not None and gold_top is not None
            self.assertLessEqual(last_white, geom.last_row_bottom)
            self.assertGreater(gold_top, last_white)
            self.assertEqual(_white_in_band(image, geom.footer_top, geom.panel_bottom), 0)
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "acc02-portrait.png"
                image.save(dest)
                _close(image)
                image = None
                with Image.open(dest) as saved:
                    saved.load()
                    self.assertEqual(saved.size, (1080, 1920))
                dest.unlink()
        finally:
            _close(image)


class CorpusTableGridGeometry(unittest.TestCase):
    def test_every_table_grid_beat_clears_footer_and_panel(self):
        theme = _theme()
        beats = 0
        checked = 0
        failures = []
        for path in sorted(LESSONS.rglob("*.yaml")):
            try:
                lesson = load_lesson(path)
            except Exception:
                continue
            if not isinstance(lesson, dict):
                continue
            for beat in lesson.get("beats") or []:
                if str((beat or {}).get("visual") or "") != "table_grid":
                    continue
                beats += 1
                for code, second in LANGS:
                    geom = _geom(beat, lesson, code, second, theme, LANDSCAPE_SPEC)
                    checked += 1
                    clear = (
                        geom.last_row_bottom <= geom.grid_bottom <= geom.panel_bottom <= geom.content_bottom
                        and geom.footer_top >= geom.last_row_bottom
                        and geom.footer_bottom <= geom.panel_bottom
                    )
                    if not clear:
                        failures.append(
                            f"{path.name}:{beat.get('id')} {code}+{second or '-'} "
                            f"last={geom.last_row_bottom} grid={geom.grid_bottom} "
                            f"panel={geom.panel_bottom} floor={geom.content_bottom}"
                        )
        self.assertEqual(beats, 271)
        self.assertEqual(checked, 271 * len(LANGS))
        self.assertEqual(failures, [])


LANDSCAPE_FIT_LESSONS = (
    "ACC-45.yaml",
    "OPS-22.yaml",
    "OPS-24.yaml",
    "OPS-48.yaml",
    "STAT-M01-T01-INTRO.yaml",
)
PORTRAIT_LEDGER_LESSONS = (
    "ACC-04.yaml",
    "ACC-45.yaml",
    "ACC-47.yaml",
)
REMAINING_PORTRAIT_TABLE_LESSONS = (
    "FIN-21.yaml",
    "FIN-25.yaml",
    "FIN-32.yaml",
    "MKT-20.yaml",
    "OPS-04.yaml",
    "OPS-07.yaml",
    "OPS-22.yaml",
    "OPS-26.yaml",
    "OPS-33.yaml",
    "OPS-49.yaml",
)
PORTRAIT_WRAP_CASES = (
    ("HK$243,330.58", 250, True),
    ("HK$1,000,000", 250, True),
    ("nonconforming", 240, True),
    ("A100→B100→A100→B100", 250, True),
    ("240 points; HK$1 = 1 point", 310, True),
    ("19; mean ≈ 3.17", 280, True),
    ("Complying documents by day 10", 220, True),
)


def _lesson_path(name: str) -> Path:
    return next(LESSONS.rglob(name))


def _portrait_lesson(lesson: dict) -> dict:
    painted = dict(lesson)
    painted["format"] = "9:16"
    return painted


class NamedTableGridFit(unittest.TestCase):
    def test_landscape_named_lessons_paint_with_zero_fit_warnings(self):
        theme = _theme()
        for name in LANDSCAPE_FIT_LESSONS:
            path = _lesson_path(name)
            lesson = load_lesson(path)
            with self.subTest(lesson=name, frame="16:9"):
                warnings = fit_check_warnings(lesson, theme=theme)
                self.assertEqual(painted_fit_failures(warnings), [], warnings)

    def test_portrait_named_ledgers_paint_with_zero_fit_warnings(self):
        theme = _theme()
        for name in PORTRAIT_LEDGER_LESSONS:
            path = _lesson_path(name)
            lesson = _portrait_lesson(load_lesson(path))
            beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
            self.assertEqual(beat.get("visual"), "table_grid")
            index = lesson["beats"].index(beat) + 1
            n = len(lesson["beats"])
            with self.subTest(lesson=name, frame="9:16", check="fit"):
                warnings = fit_check_warnings(lesson, theme=theme)
                self.assertEqual(painted_fit_failures(warnings), [], warnings)
            for code, second in LANGS:
                image = None
                try:
                    with self.subTest(lesson=name, frame="9:16", code=code, second=second):
                        with capture_landscape_fit_warnings() as captured:
                            image = render_beat(
                                beat, lesson, index, n, code, theme, second_lang=second,
                            )
                        self.assertEqual(image.size, (1080, 1920))
                        self.assertEqual(painted_fit_failures(list(captured)), [], captured)
                finally:
                    _close(image)

    def test_portrait_wrap_breaks_currency_arrows_equations_and_long_tokens(self):
        theme = _theme()
        with use_frame(PORTRAIT_SPEC):
            img, draw = new_canvas(theme)
            try:
                for text, max_w, bold in PORTRAIT_WRAP_CASES:
                    with self.subTest(text=text, max_w=max_w):
                        lines = _table_wrap_lines(draw, text, 36, max_w, bold)
                        self.assertTrue(lines, text)
                        for line in lines:
                            self.assertLessEqual(
                                mixed_length(draw, line, 36, bold), max_w, (text, line, lines),
                            )
                        if "→" in text:
                            self.assertGreater(len(lines), 1)
                        if text in {"HK$243,330.58", "HK$1,000,000", "nonconforming"}:
                            self.assertGreater(len(lines), 1)
                        if "=" in text or "≈" in text:
                            self.assertGreater(len(lines), 1)
            finally:
                _close(img)

    def test_remaining_series_portrait_table_lessons_paint_with_zero_fit_warnings(self):
        theme = _theme()
        for name in REMAINING_PORTRAIT_TABLE_LESSONS:
            path = _lesson_path(name)
            lesson = _portrait_lesson(load_lesson(path))
            with self.subTest(lesson=name, frame="9:16", check="fit"):
                warnings = fit_check_warnings(lesson, theme=theme)
                self.assertEqual(painted_fit_failures(warnings), [], warnings)

    def test_ops22_portrait_bilingual_labels_keep_row_height(self):
        theme = _theme()
        path = _lesson_path("OPS-22.yaml")
        lesson = _portrait_lesson(load_lesson(path))
        beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
        geom = _geom(beat, lesson, "zh", "en", theme, PORTRAIT_SPEC)
        _assert_clear(self, geom)
        self.assertGreaterEqual(geom.label_w, 168)
        self.assertGreaterEqual(geom.ch, 180)

    def test_ops49_portrait_footer_budget_covers_wrapped_caption(self):
        theme = _theme()
        path = _lesson_path("OPS-49.yaml")
        lesson = _portrait_lesson(load_lesson(path))
        beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
        geom = _geom(beat, lesson, "zh", "en", theme, PORTRAIT_SPEC)
        _assert_clear(self, geom)
        footer = field2(beat, "footer", "zh", "en")
        with use_frame(PORTRAIT_SPEC):
            img, draw = new_canvas(theme)
            try:
                lay = _table_measure_pair(
                    draw, footer, 1080 - 220, 200, 28, readable_floor("caption"),
                    0.72, 2, 2, True, "caption", False,
                )
                need_h = int(lay["h"]) if lay else 0
            finally:
                _close(img)
        self.assertGreater(need_h, 0)
        self.assertGreaterEqual(geom.footer_bottom - geom.footer_top, need_h)
        self.assertGreaterEqual(geom.foot, need_h + 20)

    def test_remaining_portrait_png_closes_before_unlink(self):
        theme = _theme()
        path = _lesson_path("FIN-21.yaml")
        lesson = _portrait_lesson(load_lesson(path))
        beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
        image = None
        try:
            image = render_beat(
                beat, lesson, lesson["beats"].index(beat) + 1, len(lesson["beats"]),
                "zh", theme, second_lang="en",
            )
            self.assertEqual(image.size, (1080, 1920))
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "fin21-ledger-portrait.png"
                image.save(dest)
                _close(image)
                image = None
                self.assertTrue(dest.is_file())
                with Image.open(dest) as saved:
                    saved.load()
                    self.assertEqual(saved.size, (1080, 1920))
                dest.unlink()
                self.assertFalse(dest.exists())
        finally:
            _close(image)

    def test_named_fit_png_closes_before_unlink(self):
        theme = _theme()
        path = _lesson_path("ACC-45.yaml")
        lesson = _portrait_lesson(load_lesson(path))
        beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
        image = None
        try:
            image = render_beat(
                beat, lesson, lesson["beats"].index(beat) + 1, len(lesson["beats"]),
                "zh", theme, second_lang="en",
            )
            self.assertEqual(image.size, (1080, 1920))
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "acc45-ledger-portrait.png"
                image.save(dest)
                _close(image)
                image = None
                self.assertTrue(dest.is_file())
                with Image.open(dest) as saved:
                    saved.load()
                    self.assertEqual(saved.size, (1080, 1920))
                dest.unlink()
                self.assertFalse(dest.exists())
        finally:
            _close(image)


if __name__ == "__main__":
    unittest.main()
