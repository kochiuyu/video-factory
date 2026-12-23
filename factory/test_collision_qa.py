"""Painted collision QA: footer, panel, caption, and strict-fit gate."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides import CONTENT_BOTTOM, capture_landscape_fit_warnings, render_beat
from slides.canvas import draw_kicker, draw_title, new_canvas, resolve_kicker
from slides.fit import (
    record_painted_collision,
    record_table_collision,
    record_table_paint_collision,
)
from slides.renderers_core import _table_grid_geometry
from slides.spec import LANDSCAPE_SPEC, use_frame
from slides.stamps import LAYOUT_VERSION
from slides.typography import field2
from theme import load_theme
from validate import fit_check_warnings, load_lesson, main as validate_main


ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "lessons"
FACTORY = Path(__file__).resolve().parent
THEME_NAME = "cuhk-navy"
LANGS = (("en", None), ("zh", None), ("zh_hk", None), ("zh", "en"), ("zh_hk", "en"))
POSITIVE_IDS = ("ACC-01", "ACC-02", "OPS-50")


def _close(*images) -> None:
    for image in images:
        closer = getattr(image, "close", None)
        if callable(closer):
            closer()


def _theme():
    return load_theme(THEME_NAME)


def _collision_rows(warnings) -> list[str]:
    return [row for row in warnings if " collision:" in row]


def _lesson_path(lesson_id: str) -> Path:
    return next(LESSONS.rglob(f"{lesson_id}.yaml"))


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


def _geom(beat, lesson, code, second, theme):
    with use_frame(LANDSCAPE_SPEC):
        y = _title_y(beat, lesson, code, second, theme)
        img, draw = new_canvas(theme)
        try:
            return _table_grid_geometry(draw, beat, code, y, second)
        finally:
            _close(img)


def _grid_beat() -> dict:
    return {
        "id": "ledger",
        "visual": "table_grid",
        "seconds": 12,
        "rows": 4,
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
        "row1_en": "Sales",
        "row1_zh": "销售额",
        "row1_zh_hk": "銷售額",
        "row2_en": "Costs",
        "row2_zh": "成本",
        "row2_zh_hk": "成本",
        "row3_en": "Rent",
        "row3_zh": "租金",
        "row3_zh_hk": "租金",
        "row4_en": "Allocated costs",
        "row4_zh": "分摊成本",
        "row4_zh_hk": "分攤成本",
        "c11": "1000",
        "c12": "1100",
        "c21": "2000",
        "c22": "2100",
        "c31": "3000",
        "c32": "3100",
        "c41": "4000",
        "c42": "4100",
        "s1_en": "Read the labels.",
        "s1_zh": "先看标签。",
        "s1_zh_hk": "先睇標籤。",
        "s2_en": "Read the cells.",
        "s2_zh": "再看格子。",
        "s2_zh_hk": "再睇格子。",
        "s3_en": "Read the footer.",
        "s3_zh": "最后看脚注。",
        "s3_zh_hk": "最後睇腳註。",
    }


def _grid_lesson() -> dict:
    return {
        "id": "COLLIDE-GRID",
        "title_en": "Collision grid",
        "title_zh": "碰撞表格",
        "title_zh_hk": "碰撞表格",
        "duration_target_s": 12,
        "beats": [_grid_beat()],
    }


def _write_lesson(folder: Path, lesson: dict) -> Path:
    path = folder / f"{lesson['id']}.yaml"
    path.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
    return path


def _overlap_footer(geom):
    """Push the last row and its cell boxes into the reserved footer band."""
    forced_bottom = int(geom.footer_top) + 18
    cells = []
    for index, row in enumerate(geom.cell_boxes):
        painted = []
        for box in row:
            if index == len(geom.cell_boxes) - 1:
                painted.append((box[0], box[1], box[2], forced_bottom))
            else:
                painted.append(box)
        cells.append(tuple(painted))
    labels = []
    for index, box in enumerate(geom.label_boxes):
        if index == len(geom.label_boxes) - 1:
            labels.append((box[0], box[1], box[2], forced_bottom))
        else:
            labels.append(box)
    return replace(
        geom,
        last_row_bottom=forced_bottom,
        cell_boxes=tuple(cells),
        label_boxes=tuple(labels),
    )


class CollisionDetectorUnits(unittest.TestCase):
    def test_layout_version_stays_on_the_table_grid_fit_stamp(self):
        self.assertEqual(LAYOUT_VERSION, "2026-12-23-wave7-full-portrait-fit-v1")

    def test_overlapping_row_box_records_a_footer_collision(self):
        theme = _theme()
        lesson = _grid_lesson()
        beat = lesson["beats"][0]
        geom = _overlap_footer(_geom(beat, lesson, "zh", "en", theme))
        with capture_landscape_fit_warnings() as warnings:
            record_table_collision(geom)
        rows = _collision_rows(warnings)
        self.assertTrue(rows, warnings)
        self.assertTrue(any("reason=footer_overlap" in row for row in rows), rows)
        self.assertTrue(any("reason=box_overlaps_footer" in row for row in rows), rows)

    def test_panel_past_content_bottom_records_a_collision(self):
        theme = _theme()
        lesson = _grid_lesson()
        beat = lesson["beats"][0]
        geom = _geom(beat, lesson, "en", None, theme)
        forced = replace(geom, panel_bottom=int(geom.content_bottom) + 16)
        with capture_landscape_fit_warnings() as warnings:
            record_table_collision(forced)
        rows = _collision_rows(warnings)
        self.assertTrue(any("reason=panel_exceeds_content" in row for row in rows), rows)

    def test_clean_geometry_records_no_collision(self):
        theme = _theme()
        lesson = _grid_lesson()
        beat = lesson["beats"][0]
        geom = _geom(beat, lesson, "zh", "en", theme)
        image = None
        try:
            with capture_landscape_fit_warnings() as warnings:
                record_table_collision(geom)
                image = render_beat(beat, lesson, 1, 1, "zh", theme, second_lang="en")
                record_table_paint_collision(image, geom, theme)
                record_painted_collision(image, theme)
            self.assertEqual(_collision_rows(warnings), [])
            self.assertLessEqual(geom.panel_bottom, int(CONTENT_BOTTOM))
        finally:
            _close(image)


class NegativeStrictFit(unittest.TestCase):
    def test_forced_footer_overlap_fails_strict_fit(self):
        import slides.renderers_core as core

        real = core._table_grid_geometry

        def forced(draw, beat, code, y, second=None):
            return _overlap_footer(real(draw, beat, code, y, second))

        with tempfile.TemporaryDirectory() as tmp:
            path = _write_lesson(Path(tmp), _grid_lesson())
            env = {k: v for k, v in os.environ.items() if k != "VF_STRICT_FIT"}
            stdout = io.StringIO()
            with patch.dict(os.environ, env, clear=True), patch.object(
                core, "_table_grid_geometry", side_effect=forced
            ), redirect_stdout(stdout):
                warned = validate_main([str(path), "--fit-check"])
                strict = validate_main([str(path), "--fit-check", "--strict-fit"])
            text = stdout.getvalue()
            self.assertEqual(warned, 0, text)
            self.assertNotEqual(strict, 0, text)
            self.assertIn("collision:", text)
            self.assertIn("strict-fit:", text)
            path.unlink()
            self.assertFalse(path.exists())


class PositiveLessonCollision(unittest.TestCase):
    def test_acc_and_ops_pass_strict_fit_with_zero_collisions(self):
        theme = _theme()
        for lesson_id in POSITIVE_IDS:
            path = _lesson_path(lesson_id)
            lesson = load_lesson(path)
            with self.subTest(lesson=lesson_id):
                warnings = fit_check_warnings(lesson, theme=theme)
                self.assertEqual(_collision_rows(warnings), [], warnings)
                stdout = io.StringIO()
                with redirect_stdout(stdout):
                    code = validate_main([str(path), "--quiet", "--fit-check", "--strict-fit"])
                self.assertEqual(code, 0, stdout.getvalue())
                self.assertIn("strict-fit: 0 lesson(s) failed", stdout.getvalue())

    def test_positive_lessons_are_clean_in_mono_and_bilingual_paints(self):
        theme = _theme()
        for lesson_id in POSITIVE_IDS:
            lesson = load_lesson(_lesson_path(lesson_id))
            n = len(lesson["beats"])
            for code, second in (("en", None), ("zh", None), ("zh", "en")):
                for index, beat in enumerate(lesson["beats"], start=1):
                    if str(beat.get("visual") or "") != "table_grid":
                        continue
                    image = None
                    try:
                        with self.subTest(lesson=lesson_id, beat=beat.get("id"), code=code, second=second):
                            with capture_landscape_fit_warnings() as warnings:
                                image = render_beat(
                                    beat, lesson, index, n, code, theme, second_lang=second,
                                )
                            self.assertEqual(_collision_rows(warnings), [], warnings)
                    finally:
                        _close(image)


class CorpusTableGridCollision(unittest.TestCase):
    def test_every_table_grid_beat_records_zero_collisions(self):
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
            n = len(lesson.get("beats") or [])
            for index, beat in enumerate(lesson.get("beats") or [], start=1):
                if str((beat or {}).get("visual") or "") != "table_grid":
                    continue
                beats += 1
                for code, second in LANGS:
                    image = None
                    try:
                        with capture_landscape_fit_warnings() as warnings:
                            image = render_beat(
                                beat, lesson, index, n, code, theme, second_lang=second,
                            )
                        checked += 1
                        rows = _collision_rows(warnings)
                        if rows:
                            failures.append(
                                f"{path.name}:{beat.get('id')} {code}+{second or '-'} {rows[0]}"
                            )
                    finally:
                        _close(image)
        self.assertEqual(beats, 271)
        self.assertEqual(checked, 271 * len(LANGS))
        self.assertEqual(failures, [])


class DefaultValidateStaysFast(unittest.TestCase):
    def test_default_validate_does_not_run_collision_paint(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_lesson(Path(tmp), _grid_lesson())
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                code = validate_main([str(path)])
            text = stdout.getvalue()
            self.assertEqual(code, 0, text)
            self.assertNotIn("fit-check:", text)
            self.assertNotIn("collision:", text)
            path.unlink()
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
