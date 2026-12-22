"""Landscape steps cards stay inside the claim floor with zero fit warnings."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides import capture_landscape_fit_warnings, render_beat
from theme import load_theme
from validate import fit_check_warnings, load_lesson, painted_fit_failures


ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "lessons"
THEME_NAME = "cuhk-navy"
LANGS = (("en", None), ("zh", None), ("zh_hk", None), ("zh", "en"), ("zh_hk", "en"))
LESSON_NAME = "STAT-M02-T05-ADDIT.yaml"


def _close(*images) -> None:
    for image in images:
        closer = getattr(image, "close", None)
        if callable(closer):
            closer()


def _theme():
    return load_theme(THEME_NAME)


def _lesson_path() -> Path:
    return next(LESSONS.rglob(LESSON_NAME))


class LandscapeStepsFit(unittest.TestCase):
    def test_stat_m02_t05_addit_landscape_paints_with_zero_fit_warnings(self):
        theme = _theme()
        path = _lesson_path()
        lesson = load_lesson(path)
        warnings = fit_check_warnings(lesson, theme=theme)
        self.assertEqual(painted_fit_failures(warnings), [], warnings)

        beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
        self.assertEqual(beat.get("visual"), "steps")
        index = lesson["beats"].index(beat) + 1
        n = len(lesson["beats"])
        for code, second in LANGS:
            image = None
            try:
                with self.subTest(code=code, second=second):
                    with capture_landscape_fit_warnings() as captured:
                        image = render_beat(
                            beat, lesson, index, n, code, theme, second_lang=second,
                        )
                    self.assertEqual(image.size, (1920, 1080))
                    self.assertEqual(painted_fit_failures(list(captured)), [], captured)
            finally:
                _close(image)

    def test_steps_png_closes_before_unlink(self):
        theme = _theme()
        lesson = load_lesson(_lesson_path())
        beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
        image = None
        try:
            image = render_beat(
                beat, lesson, lesson["beats"].index(beat) + 1, len(lesson["beats"]),
                "en", theme,
            )
            self.assertEqual(image.size, (1920, 1080))
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "addit-steps.png"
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
