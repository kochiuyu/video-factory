"""Portrait 9:16 layouts for whatis_* prose bands and module_close."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mux import caption_safe_top
from slides import WHATIS_VISUALS, capture_landscape_fit_warnings, render_beat
from theme import load_theme
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
THEME_NAME = "cuhk-navy"
LANGS = (("en", None), ("zh", None), ("zh_hk", None))
FIT_MARKERS = ("overflow", "collision", "fit:")

# Real corpus beats covering every whatis_* renderer plus module_close.
CASES = (
    ("lessons/LAE-W/LAE-W-T01-LAE.yaml", "hook", "whatis_title"),
    ("lessons/LAE-W/LAE-W-T01-LAE.yaml", "define", "whatis_definition"),
    ("lessons/LAE-W/LAE-W-T01-LAE.yaml", "example", "whatis_example"),
    ("lessons/LAE-W/LAE-W-T01-LAE.yaml", "rule", "whatis_takeaway"),
    ("lessons/LAE-W/LAE-W-T02-BAND.yaml", "contrast", "whatis_contrast"),
    ("lessons/LAE-W/LAE-W-T04-SUA.yaml", "contrast", "whatis_contrast"),
    ("lessons/LAE-W/LAE-W-T24-CONTAIN.yaml", "define", "whatis_definition"),
    ("lessons/LAE-W/LAE-W-T24-CONTAIN.yaml", "rule", "whatis_takeaway"),
    ("lessons/FIN/FIN-01.yaml", "b3firstvote", "whatis_definition"),
    ("lessons/LAE/LAE-M01-OUT.yaml", "hook", "module_close"),
    ("lessons/GBA/GBA-M02-OUT.yaml", "hook", "module_close"),
    ("lessons/GBA/GBA-M03-OUT.yaml", "hook", "module_close"),
    ("lessons/STAT/STAT-M02-T15-RECAP.yaml", "matrix", "module_close"),
    ("lessons/ACC/ACC-M01-OUT.yaml", "takeaway", "module_close"),
)


def _close(*images) -> None:
    for image in images:
        if image is not None:
            image.close()


def _theme():
    return load_theme(THEME_NAME)


def _lesson(path: str, portrait: bool) -> dict:
    lesson = load_lesson(ROOT / path)
    if portrait:
        lesson = dict(lesson)
        lesson["format"] = "9:16"
    return lesson


def _beat(lesson: dict, beat_id: str) -> dict:
    return next(beat for beat in lesson["beats"] if beat.get("id") == beat_id)


def _fit_warnings(warnings) -> list[str]:
    return [
        row for row in warnings
        if any(marker in row for marker in FIT_MARKERS)
    ]


def _paint(beat, lesson, code, second=None):
    image = None
    try:
        with capture_landscape_fit_warnings() as warnings:
            image = render_beat(
                beat, lesson, 1, len(lesson["beats"]), code, _theme(), second_lang=second,
            )
        return image, list(warnings)
    except Exception:
        _close(image)
        raise


def _navy_bottom(image, navy) -> int:
    px = image.load()
    width, height = image.size
    last = 0
    for y in range(height):
        if any(px[x, y] == navy for x in range(24, width - 24, 3)):
            last = y
    return last


class PortraitSpecialCoverage(unittest.TestCase):
    def test_cases_cover_every_whatis_variant_and_module_close(self):
        visuals = {visual for _path, _beat, visual in CASES}
        self.assertTrue(WHATIS_VISUALS.issubset(visuals), visuals)
        self.assertIn("module_close", visuals)


class LandscapeSpecialRegression(unittest.TestCase):
    def test_representative_beats_stay_1920x1080(self):
        for path, beat_id, visual in CASES:
            lesson = _lesson(path, portrait=False)
            beat = _beat(lesson, beat_id)
            self.assertEqual(beat.get("visual"), visual)
            for code, second in LANGS:
                with self.subTest(path=path, beat=beat_id, code=code):
                    image, warnings = _paint(beat, lesson, code, second)
                    try:
                        self.assertEqual(image.size, (1920, 1080), visual)
                        bad = _fit_warnings(warnings)
                        self.assertEqual(bad, [], bad)
                    finally:
                        _close(image)


class PortraitSpecialPaint(unittest.TestCase):
    def test_representative_beats_are_1080x1920_and_fit_clean(self):
        theme = _theme()
        safe = caption_safe_top(1920)
        for path, beat_id, visual in CASES:
            lesson = _lesson(path, portrait=True)
            beat = _beat(lesson, beat_id)
            self.assertEqual(beat.get("visual"), visual)
            for code, second in LANGS:
                with self.subTest(path=path, beat=beat_id, code=code):
                    image, warnings = _paint(beat, lesson, code, second)
                    probe = None
                    try:
                        self.assertEqual(image.size, (1080, 1920), visual)
                        bad = _fit_warnings(warnings)
                        self.assertEqual(bad, [], bad)
                        probe = image.convert("RGB")
                        last = _navy_bottom(probe, theme["navy"])
                        if visual != "whatis_title":
                            self.assertLess(last, safe, (visual, last, safe))
                    finally:
                        _close(image, probe)

    def test_staged_contrast_portrait_stays_clean(self):
        lesson = _lesson("lessons/LAE-W/LAE-W-T04-SUA.yaml", portrait=True)
        beat = _beat(lesson, "contrast")
        for stage in (1, 2):
            for code, second in LANGS:
                image = None
                try:
                    with self.subTest(stage=stage, code=code):
                        with capture_landscape_fit_warnings() as warnings:
                            image = render_beat(
                                beat, lesson, 1, len(lesson["beats"]),
                                code, _theme(), stage=stage, second_lang=second,
                            )
                        self.assertEqual(image.size, (1080, 1920))
                        bad = _fit_warnings(warnings)
                        self.assertEqual(bad, [], bad)
                finally:
                    _close(image)


if __name__ == "__main__":
    unittest.main()
