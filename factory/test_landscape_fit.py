"""Landscape text that shrinks under its readable floor warns. The face stays."""

import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

from build import build
from build_report import BuildReport
from slides import LANDSCAPE_FLOORS, SCALE, W, capture_landscape_fit_warnings, fit_font, render_beat
from theme import load_theme


LONG_TITLE = "W" * 80
SHORT_TITLE = "Mean"


def _lesson(title_en: str) -> dict:
    return {
        "id": "FIT-WARN",
        "title_en": "Fit",
        "title_zh": "适配",
        "beats": [{
            "id": "wide-title",
            "visual": "definition_card",
            "seconds": 12,
            "title_en": title_en,
            "title_zh": "均值",
            "formula_en": "n = 1",
            "formula_zh": "n = 1",
            "en": "One line.",
            "zh": "一行。",
        }],
    }


def _title_warnings(warnings):
    return [row for row in warnings if row.startswith("landscape fit:") and "role=title " in row]


def _release_build_logs(previous):
    """Close build.log handles before a temp directory is removed.

    ``build`` tees stdout onto that file and leaves it open. Windows will not
    delete a file another handle still has open.
    """
    stdout, stderr = previous
    for stream in (sys.stdout, sys.stderr):
        if stream is stdout or stream is stderr:
            continue
        for handle in getattr(stream, "streams", [])[1:]:
            handle.close()
    sys.stdout, sys.stderr = stdout, stderr


def _fitted_title_size(title: str) -> int:
    draw = ImageDraw.Draw(Image.new("RGB", (W, 200), "white"))
    plain = fit_font(draw, title, SCALE["title"], W - 200, bold=True, min_size=48, max_lines=1)
    marked = fit_font(draw, title, SCALE["title"], W - 200, bold=True, min_size=48, max_lines=1, role="title")
    if plain.size != marked.size:
        raise AssertionError(f"role changed the title face from {plain.size} to {marked.size}")
    return int(plain.size)


class LandscapeFitWarning(unittest.TestCase):
    def test_title_under_the_floor_warns_and_keeps_today_size(self):
        floor = LANDSCAPE_FLOORS["title"]
        size = _fitted_title_size(LONG_TITLE)
        self.assertLess(size, floor)
        lesson = _lesson(LONG_TITLE)
        theme = load_theme(None)
        with capture_landscape_fit_warnings() as warnings:
            first = render_beat(lesson["beats"][0], lesson, 1, 1, "en", theme)
            second = render_beat(lesson["beats"][0], lesson, 1, 1, "en", theme)
        self.assertEqual(first.size, (1920, 1080))
        self.assertEqual(first.tobytes(), second.tobytes())
        rows = _title_warnings(warnings)
        self.assertTrue(rows, warnings)
        for row in rows:
            self.assertIn("beat=wide-title", row)
            self.assertIn("lang=en", row)
            self.assertIn("role=title", row)
            self.assertIn(f"size={size}", row)
            self.assertIn(f"below readable floor {floor}", row)

    def test_title_at_or_above_the_floor_does_not_warn(self):
        floor = LANDSCAPE_FLOORS["title"]
        size = _fitted_title_size(SHORT_TITLE)
        self.assertGreaterEqual(size, floor)
        lesson = _lesson(SHORT_TITLE)
        with capture_landscape_fit_warnings() as warnings:
            image = render_beat(lesson["beats"][0], lesson, 1, 1, "en", load_theme(None))
        self.assertEqual(image.size, (1920, 1080))
        self.assertEqual(_title_warnings(warnings), [])
        self.assertFalse(any(row.startswith("landscape fit:") for row in warnings), warnings)

    def test_build_records_the_warning_on_a_fresh_paint_and_a_reuse(self):
        lesson = _lesson(LONG_TITLE)
        size = _fitted_title_size(LONG_TITLE)
        floor = LANDSCAPE_FLOORS["title"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "FIT-WARN.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")

            def run_once():
                previous = sys.stdout, sys.stderr
                try:
                    report = BuildReport(root, "slides", {})
                    report.run(
                        source, build, root, "en",
                        tts=False, slides_only=True, wanted_cells=["en"],
                        match_titles=True, theme_name="cuhk-navy",
                        progress_bar=False, stage_cards=False, write_pdfs=False,
                    )
                    report.write([])
                    return report.items[-1]["warnings"]
                finally:
                    _release_build_logs(previous)

            first = run_once()
            second = run_once()
            log = (root / "lessons" / "FIT-WARN" / "build.log").read_text(encoding="utf-8")
        needle = f"landscape fit: beat=wide-title lang=en role=title size={size} below readable floor {floor}"
        self.assertIn(needle, first)
        self.assertIn(needle, second)
        self.assertEqual(log.count("slides: reuse"), 1)
