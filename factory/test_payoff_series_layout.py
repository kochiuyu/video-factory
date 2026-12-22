"""Collision-safe payoff_matrix and series geometry, painted fit, and corpus QA."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides import capture_landscape_fit_warnings, render_beat
from slides.canvas import draw_kicker, draw_title, new_canvas, resolve_kicker
from slides.renderers_core import _payoff_matrix_geometry, _series_geometry
from slides.spec import LANDSCAPE_SPEC, PORTRAIT_SPEC, use_frame
from slides.typography import field2
from theme import load_theme
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "lessons"
THEME_NAME = "cuhk-navy"
LANGS = (("en", None), ("zh", None), ("zh_hk", None), ("zh", "en"), ("zh_hk", "en"))
FRAMES = ((LANDSCAPE_SPEC, None, (1920, 1080)), (PORTRAIT_SPEC, "9:16", (1080, 1920)))
PAYOFF_STAGES = (None, 1, 2, 3, 4, 5)
SERIES_STAGES = (None, 1, 2, 3)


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


def _geom(fn, beat, lesson, code, second, theme, frame):
    with use_frame(frame):
        y = _title_y(beat, lesson, code, second, theme)
        img, draw = new_canvas(theme)
        try:
            return fn(draw, beat, code, y, second)
        finally:
            _close(img)


def _lesson_for_frame(lesson: dict, fmt: str | None) -> dict:
    painted = dict(lesson)
    if fmt:
        painted["format"] = fmt
    elif "format" in painted:
        painted = dict(painted)
        painted.pop("format", None)
    return painted


def _visual_beats(visual: str) -> list[tuple[Path, dict, dict]]:
    found = []
    for path in sorted(LESSONS.rglob("*.yaml")):
        try:
            lesson = load_lesson(path)
        except Exception:
            continue
        if not isinstance(lesson, dict):
            continue
        for beat in lesson.get("beats") or []:
            if str((beat or {}).get("visual") or "") == visual:
                found.append((path, lesson, beat))
    return found


def _warn_rows(warnings, needle: str) -> list[str]:
    return [row for row in warnings if needle in row]


def _assert_payoff_clear(test, geom) -> None:
    test.assertLessEqual(geom.last_row_bottom, geom.grid_bottom)
    test.assertLessEqual(geom.grid_bottom, geom.panel_bottom)
    test.assertLessEqual(geom.panel_bottom, geom.content_bottom)
    test.assertGreaterEqual(geom.footer_top, geom.last_row_bottom)
    test.assertLessEqual(geom.footer_bottom, geom.panel_bottom)
    test.assertGreater(geom.cw, 0)
    test.assertGreater(geom.ch, 0)
    for box in geom.header_boxes:
        test.assertLessEqual(box[3], geom.grid_top)
        test.assertGreaterEqual(box[0], geom.panel[0])
        test.assertLessEqual(box[2], geom.panel[2])
    for row in geom.cell_boxes:
        for box in row:
            test.assertGreaterEqual(box[0], geom.panel[0])
            test.assertLessEqual(box[2], geom.panel[2])
            test.assertLessEqual(box[3], geom.panel_bottom)
            test.assertLessEqual(box[3], geom.content_bottom)
    for box in geom.label_boxes:
        test.assertLessEqual(box[3], geom.panel_bottom)


def _assert_series_clear(test, geom) -> None:
    test.assertLessEqual(geom.last_row_bottom, geom.grid_bottom)
    test.assertLessEqual(geom.grid_bottom, geom.panel_bottom)
    test.assertLessEqual(geom.panel_bottom, geom.content_bottom)
    test.assertGreaterEqual(geom.footer_top, geom.last_row_bottom)
    test.assertLessEqual(geom.footer_bottom, geom.panel_bottom)
    test.assertGreater(geom.cw, 0)
    test.assertGreater(geom.ch, 0)
    last = geom.cell_boxes[-1][-1]
    test.assertLessEqual(last[2], geom.panel[2])
    test.assertLessEqual(last[2], geom.grid_right + 1)
    test.assertGreaterEqual(geom.cell_boxes[0][0][0], geom.panel[0])
    for box in geom.header_boxes:
        test.assertLessEqual(box[2], geom.panel[2])
        test.assertLessEqual(box[3], geom.grid_bottom)
    for row in geom.cell_boxes:
        for box in row:
            test.assertGreaterEqual(box[0], geom.panel[0])
            test.assertLessEqual(box[2], geom.panel[2])
            test.assertLessEqual(box[3], geom.panel_bottom)
            test.assertLessEqual(box[3], geom.content_bottom)


def _paint_beat(beat, lesson, code, second, theme, stages):
    index = lesson["beats"].index(beat) + 1
    n = len(lesson["beats"])
    images = []
    try:
        with capture_landscape_fit_warnings() as warnings:
            image = render_beat(beat, lesson, index, n, code, theme, second_lang=second)
            images.append(image)
            for stage in stages:
                if stage is None:
                    continue
                staged = render_beat(
                    beat, lesson, index, n, code, theme, stage=stage, second_lang=second,
                )
                images.append(staged)
        return list(warnings), images[0].size if images else None
    finally:
        _close(*images)


class PayoffMatrixGeometryUnits(unittest.TestCase):
    def test_game_payoff_boxes_stay_inside_panel_on_both_frames(self):
        theme = _theme()
        beats = _visual_beats("payoff_matrix")
        self.assertEqual(len(beats), 12)
        for path, lesson, beat in beats:
            for frame, fmt, _size in FRAMES:
                painted = _lesson_for_frame(lesson, fmt)
                for code, second in LANGS:
                    with self.subTest(lesson=path.name, frame=fmt or "16:9", code=code, second=second):
                        geom = _geom(_payoff_matrix_geometry, beat, painted, code, second, theme, frame)
                        _assert_payoff_clear(self, geom)
                        if second:
                            self.assertTrue(geom.dual_player or geom.dual_head or geom.dual_row)


class SeriesGeometryUnits(unittest.TestCase):
    def test_series_boxes_stay_inside_panel_on_both_frames(self):
        theme = _theme()
        beats = _visual_beats("series")
        self.assertEqual(len(beats), 10)
        for path, lesson, beat in beats:
            for frame, fmt, _size in FRAMES:
                painted = _lesson_for_frame(lesson, fmt)
                for code, second in LANGS:
                    with self.subTest(lesson=path.name, beat=beat.get("id"), frame=fmt or "16:9", code=code, second=second):
                        geom = _geom(_series_geometry, beat, painted, code, second, theme, frame)
                        _assert_series_clear(self, geom)

    def test_portrait_five_and_six_columns_stay_inside_1080_panel(self):
        theme = _theme()
        beat = {
            "id": "six",
            "visual": "series",
            "seconds": 12,
            "cols": 6,
            "rows": 2,
            "title_en": "Six shops",
            "title_zh": "六家店",
            "title_zh_hk": "六間店",
            "row1_en": "Rent ($)",
            "row1_zh": "租金（元）",
            "row1_zh_hk": "租金（蚊）",
            "row2_en": "Cups",
            "row2_zh": "杯数",
            "row2_zh_hk": "杯數",
            "c11": "10,000",
            "c12": "12,000",
            "c13": "13,000",
            "c14": "16,000",
            "c15": "19,000",
            "c16": "21,000",
            "c21": "300",
            "c22": "330",
            "c23": "360",
            "c24": "390",
            "c25": "420",
            "c26": "450",
            "en": "Read the shops.",
            "zh": "看各店。",
            "zh_hk": "睇各店。",
        }
        lesson = {
            "id": "SERIES-SIX",
            "title_en": "Six shops",
            "title_zh": "六家店",
            "title_zh_hk": "六間店",
            "duration_target_s": 12,
            "format": "9:16",
            "beats": [beat],
        }
        geom = _geom(_series_geometry, beat, lesson, "zh", "en", theme, PORTRAIT_SPEC)
        _assert_series_clear(self, geom)
        self.assertEqual(geom.cols, 6)
        five = dict(beat)
        five["cols"] = 5
        five.pop("c16")
        five.pop("c26")
        geom5 = _geom(_series_geometry, five, {**lesson, "beats": [five]}, "en", None, theme, PORTRAIT_SPEC)
        _assert_series_clear(self, geom5)
        self.assertEqual(geom5.cols, 5)
        self.assertGreaterEqual(geom5.cw, 140)


class CorpusPayoffSeriesPaint(unittest.TestCase):
    def test_game_payoff_lessons_paint_clean_on_both_frames(self):
        theme = _theme()
        beats = _visual_beats("payoff_matrix")
        self.assertEqual(len(beats), 12)
        failures = []
        checked = 0
        for path, lesson, beat in beats:
            for frame, fmt, size in FRAMES:
                painted = _lesson_for_frame(lesson, fmt)
                for code, second in LANGS:
                    checked += 1
                    with use_frame(frame):
                        warnings, painted_size = _paint_beat(
                            beat, painted, code, second, theme, PAYOFF_STAGES,
                        )
                    overflow = _warn_rows(warnings, "overflow:")
                    collision = _warn_rows(warnings, "collision:")
                    if overflow or collision or painted_size != size:
                        failures.append(
                            f"{path.name}:{beat.get('id')} {fmt or '16:9'} {code}+{second or '-'} "
                            f"size={painted_size} overflow={overflow} collision={collision}"
                        )
        self.assertEqual(checked, 12 * len(FRAMES) * len(LANGS))
        self.assertEqual(failures, [])

    def test_series_beats_paint_clean_on_both_frames(self):
        theme = _theme()
        beats = _visual_beats("series")
        self.assertEqual(len(beats), 10)
        ids = {path.stem for path, _lesson, _beat in beats}
        self.assertIn("STAT-M01-T13-COV", ids)
        self.assertIn("STAT-M01-T14-CORR", ids)
        failures = []
        checked = 0
        for path, lesson, beat in beats:
            for frame, fmt, size in FRAMES:
                painted = _lesson_for_frame(lesson, fmt)
                for code, second in LANGS:
                    checked += 1
                    with use_frame(frame):
                        warnings, painted_size = _paint_beat(
                            beat, painted, code, second, theme, SERIES_STAGES,
                        )
                    overflow = _warn_rows(warnings, "overflow:")
                    collision = _warn_rows(warnings, "collision:")
                    if overflow or collision or painted_size != size:
                        failures.append(
                            f"{path.name}:{beat.get('id')} {fmt or '16:9'} {code}+{second or '-'} "
                            f"size={painted_size} overflow={overflow} collision={collision}"
                        )
        self.assertEqual(checked, 10 * len(FRAMES) * len(LANGS))
        self.assertEqual(failures, [])

    def test_painted_png_closes_before_unlink(self):
        theme = _theme()
        path = next(LESSONS.rglob("GAME-M01-PO.yaml"))
        lesson = load_lesson(path)
        beat = next(item for item in lesson["beats"] if item.get("visual") == "payoff_matrix")
        image = None
        try:
            image = render_beat(beat, lesson, lesson["beats"].index(beat) + 1, len(lesson["beats"]), "zh", theme, second_lang="en")
            self.assertEqual(image.size, (1920, 1080))
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "game-m01-po.png"
                image.save(dest)
                _close(image)
                image = None
                self.assertTrue(dest.is_file())
                with Image.open(dest) as saved:
                    saved.load()
                    self.assertEqual(saved.size, (1920, 1080))
                dest.unlink()
                self.assertFalse(dest.exists())
        finally:
            _close(image)


if __name__ == "__main__":
    unittest.main()
