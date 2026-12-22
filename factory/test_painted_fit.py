"""Painted-layout QA: chart roles, bilingual fit-check, overflow, and captions."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides import (
    LANDSCAPE_FLOORS,
    capture_landscape_fit_warnings,
    fit_font,
    render_beat,
)
from slides.fit import fit_paint_targets
from slides.typography import _center
from theme import load_theme
from validate import fit_check_warnings, load_lesson


ROOT = Path(__file__).resolve().parents[1]
FREQ_YAML = ROOT / "factory" / "fixtures" / "freq_bars.yaml"
LONG_LABEL = "W" * 48
LONG_TOKEN = "W" * 80


def _close(image) -> None:
    closer = getattr(image, "close", None)
    if callable(closer):
        closer()


def _lesson(**extra) -> dict:
    lesson = {
        "id": "PAINT-FIT",
        "title_en": "Fit",
        "title_zh": "适配",
        "title_zh_hk": "適配",
        "duration_target_s": 12,
        "beats": [{
            "id": "define",
            "visual": "definition_card",
            "seconds": 12,
            "title_en": "Mean",
            "title_zh": "均值",
            "formula_en": "n = 1",
            "formula_zh": "n = 1",
            "en": "One line.",
            "zh": "一行。",
        }],
    }
    lesson.update(extra)
    return lesson


class FitPaintTargets(unittest.TestCase):
    def test_dual_script_lesson_includes_bilingual_cells(self):
        targets = fit_paint_targets(_lesson())
        self.assertEqual(targets[:2], [("en", None), ("zh", None)])
        self.assertIn(("zh", "en"), targets)
        self.assertIn(("en", "zh"), targets)

    def test_tri_script_lesson_includes_hk_pairs(self):
        lesson = _lesson()
        lesson["beats"][0]["zh_hk"] = "一行。"
        targets = fit_paint_targets(lesson)
        self.assertIn(("zh_hk", None), targets)
        self.assertIn(("zh_hk", "en"), targets)
        self.assertIn(("en", "zh_hk"), targets)


class ChartRoleRecording(unittest.TestCase):
    def test_chart_label_shrink_records_an_identifying_role(self):
        lesson = load_lesson(FREQ_YAML)
        beat = dict(lesson["beats"][0])
        beat["labels_en"] = f"{LONG_LABEL};Mid;Large"
        beat["labels_zh"] = "小杯;中杯;大杯"
        lesson = dict(lesson)
        lesson["beats"] = [beat]
        image = None
        try:
            with capture_landscape_fit_warnings() as warnings:
                image = render_beat(beat, lesson, 1, 1, "en", load_theme(None))
                self.assertEqual(image.size, (1920, 1080))
            rows = [
                row for row in warnings
                if ("overflow:" in row or " fit:" in row) and "role=body" in row
            ]
            self.assertTrue(rows, warnings)
            floor = LANDSCAPE_FLOORS["body"]
            for row in rows:
                drawn = int(row.split("size=", 1)[1].split(" ", 1)[0])
                self.assertGreaterEqual(drawn, floor)
                self.assertIn("beat=winner", row)
            self.assertFalse(
                any(row.startswith("landscape fit:") and "role=body" in row for row in warnings),
                warnings,
            )
        finally:
            _close(image)

    def test_chart_role_does_not_change_the_painted_face(self):
        lesson = load_lesson(FREQ_YAML)
        beat = lesson["beats"][0]
        first = second = None
        try:
            first = render_beat(beat, lesson, 1, 1, "en", load_theme(None))
            second = render_beat(beat, lesson, 1, 1, "en", load_theme(None))
            self.assertEqual(first.tobytes(), second.tobytes())
        finally:
            _close(first)
            _close(second)


class BilingualFitCheck(unittest.TestCase):
    def test_fit_check_paints_bilingual_cells(self):
        lesson = _lesson(beats=[{
            "id": "define",
            "visual": "definition_card",
            "seconds": 12,
            "title_en": "Mean",
            "title_zh": LONG_TOKEN,
            "formula_en": "n = 1",
            "formula_zh": "n = 1",
            "en": "One line.",
            "zh": "一行。",
        }])
        warnings = fit_check_warnings(lesson)
        bilingual = [
            row for row in warnings
            if "role=title_sub" in row and "lang=zh" in row
        ]
        self.assertTrue(bilingual, warnings)
        floor = LANDSCAPE_FLOORS["title_sub"]
        for row in bilingual:
            drawn = int(row.split("size=", 1)[1].split(" ", 1)[0])
            self.assertGreaterEqual(drawn, floor)

    def test_fit_check_stays_offline(self):
        lesson = _lesson()
        with patch("tts.synthesize_lesson") as tts, patch("ff.check_call") as ffmpeg:
            fit_check_warnings(lesson)
        tts.assert_not_called()
        ffmpeg.assert_not_called()


class OverflowWarnings(unittest.TestCase):
    def test_fit_font_warns_when_the_smallest_face_still_overflows(self):
        image = Image.new("RGB", (200, 80), "white")
        try:
            draw = ImageDraw.Draw(image)
            with capture_landscape_fit_warnings() as warnings:
                font = fit_font(
                    draw, LONG_TOKEN, 32, 40, bold=True,
                    min_size=28, max_lines=1, role="claim",
                )
            self.assertEqual(int(font.size), LANDSCAPE_FLOORS["claim"])
            rows = [row for row in warnings if "overflow:" in row]
            self.assertTrue(rows, warnings)
            self.assertTrue(any("role=claim" in row and "reason=" in row for row in rows), rows)
        finally:
            image.close()

    def test_center_warns_when_lines_are_dropped(self):
        image = Image.new("RGB", (400, 80), "white")
        try:
            draw = ImageDraw.Draw(image)
            font = fit_font(draw, "Mean", 32, 360, bold=True, min_size=28, max_lines=3)
            text = "one two three four five six seven eight nine ten eleven twelve"
            with capture_landscape_fit_warnings() as warnings:
                _center(draw, (10, 10, 390, 50), text, font, (0, 0, 0), role="claim")
            rows = [row for row in warnings if "overflow:" in row]
            self.assertTrue(rows, warnings)
            self.assertTrue(any("role=claim" in row for row in rows), rows)
            self.assertFalse(any("clipped" in row for row in rows), rows)
        finally:
            image.close()


class CaptionSafeBottom(unittest.TestCase):
    def test_default_captions_do_not_collide_with_teaching_area(self):
        lesson = _lesson()
        image = None
        env = {k: v for k, v in os.environ.items() if k not in {"VF_CAPTION_SIZE", "VF_CAPTION_LINES"}}
        try:
            with patch.dict(os.environ, env, clear=True):
                with capture_landscape_fit_warnings() as warnings:
                    image = render_beat(
                        lesson["beats"][0], lesson, 1, 1, "en", load_theme(None),
                    )
            self.assertFalse(
                any("collides with caption area" in row for row in warnings),
                warnings,
            )
        finally:
            _close(image)

    def test_raised_caption_lines_warn_when_content_enters_the_chip(self):
        lesson = _lesson()
        image = None
        try:
            with patch.dict(os.environ, {"VF_CAPTION_SIZE": "42", "VF_CAPTION_LINES": "3"}):
                with capture_landscape_fit_warnings() as warnings:
                    image = render_beat(
                        lesson["beats"][0], lesson, 1, 1, "en", load_theme(None),
                    )
            rows = [row for row in warnings if "collides with caption area" in row]
            self.assertTrue(rows, warnings)
            self.assertTrue(any("role=caption" in row for row in rows), rows)
        finally:
            _close(image)


if __name__ == "__main__":
    unittest.main()
