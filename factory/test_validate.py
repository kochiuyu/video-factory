"""Deterministic lesson checks and the opt-in slide fit preflight."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml

from validate import (
    fit_check_warnings,
    load_lesson,
    structure_warnings,
    validate,
)


ROOT = Path(__file__).resolve().parents[1]
FACTORY = Path(__file__).resolve().parent
LONG_TITLE = "W" * 80
SHORT_TITLE = "Mean"


def _beat(**extra):
    beat = {
        "id": "define",
        "visual": "definition_card",
        "seconds": 12,
        "title_en": SHORT_TITLE,
        "title_zh": "均值",
        "formula_en": "n = 1",
        "formula_zh": "n = 1",
        "en": "One line.",
        "zh": "一行。",
    }
    beat.update(extra)
    return beat


def _lesson(**extra):
    lesson = {
        "id": "VAL-CHECK",
        "title_en": "Fit",
        "title_zh": "适配",
        "duration_target_s": 12,
        "beats": [_beat()],
    }
    lesson.update(extra)
    return lesson


def _write_lesson(folder: Path, lesson: dict) -> Path:
    path = folder / f"{lesson['id']}.yaml"
    path.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
    return path


class StructureChecks(unittest.TestCase):
    def test_unique_beat_ids_are_accepted(self):
        lesson = _lesson(beats=[_beat(id="one"), _beat(id="two")])
        lesson["duration_target_s"] = 24
        self.assertEqual(validate(lesson, glyphs=False), [])
        self.assertEqual(structure_warnings(lesson), [])

    def test_duplicate_beat_ids_warn_without_failing_legacy_lessons(self):
        lesson = _lesson(beats=[_beat(id="invoice"), _beat(id="invoice")])
        lesson["duration_target_s"] = 24
        self.assertEqual(validate(lesson, glyphs=False), [])
        warns = structure_warnings(lesson)
        self.assertTrue(any("invoice" in row and "duplicated" in row for row in warns), warns)

    def test_legacy_duplicate_id_yaml_still_validates(self):
        path = ROOT / "lessons" / "AUD" / "AUD-M02-SK.yaml"
        lesson = load_lesson(path)
        self.assertEqual(validate(lesson, source=path), [])
        warns = structure_warnings(lesson)
        self.assertTrue(any("invoice" in row for row in warns), warns)

    def test_valid_formats_are_accepted(self):
        for fmt in (None, "", "16:9", "9:16", "landscape", "portrait", "LANDSCAPE", "Portrait"):
            lesson = _lesson()
            if fmt is None:
                lesson.pop("format", None)
            else:
                lesson["format"] = fmt
            self.assertEqual(validate(lesson, glyphs=False), [], fmt)

    def test_unknown_format_is_an_error(self):
        lesson = _lesson(format="4:3")
        errors = validate(lesson, glyphs=False)
        self.assertTrue(any("format must be" in row for row in errors), errors)

    def test_valid_slide_styles_are_accepted(self):
        for style in (None, "", "focus", "FOCUS"):
            lesson = _lesson()
            if style is None:
                lesson.pop("slide_style", None)
            else:
                lesson["slide_style"] = style
            self.assertEqual(validate(lesson, glyphs=False), [], style)

    def test_unknown_slide_style_is_an_error(self):
        lesson = _lesson(slide_style="compact")
        errors = validate(lesson, glyphs=False)
        self.assertTrue(any("slide_style must be" in row for row in errors), errors)

    def test_positive_seconds_are_accepted(self):
        for seconds in (1, 12, 0.5, 12.0):
            lesson = _lesson(beats=[_beat(seconds=seconds)], duration_target_s=seconds)
            self.assertEqual(validate(lesson, glyphs=False), [], seconds)

    def test_invalid_seconds_are_errors(self):
        for seconds in (0, -3, True, False, "12", "fast", None):
            lesson = _lesson(beats=[_beat(seconds=seconds)])
            errors = validate(lesson, glyphs=False)
            self.assertTrue(
                any("seconds must be a positive number" in row for row in errors),
                (seconds, errors),
            )


class FitCheck(unittest.TestCase):
    def test_clean_landscape_lesson_has_no_fit_warnings(self):
        warnings = fit_check_warnings(_lesson())
        self.assertEqual(warnings, [])

    def test_overflowing_landscape_lesson_reports_fit_warnings(self):
        lesson = _lesson(beats=[_beat(title_en=LONG_TITLE)])
        warnings = fit_check_warnings(lesson)
        rows = [row for row in warnings if row.startswith("landscape fit:")]
        self.assertTrue(rows, warnings)
        self.assertTrue(any("role=title" in row for row in rows), rows)
        self.assertFalse(any(row.startswith("portrait fit:") for row in warnings), warnings)

    def test_clean_and_overflowing_portrait_lessons(self):
        clean = _lesson(format="9:16")
        self.assertEqual(fit_check_warnings(clean), [])
        overflow = _lesson(format="9:16", beats=[_beat(title_en=LONG_TITLE)])
        warnings = fit_check_warnings(overflow)
        rows = [row for row in warnings if row.startswith("portrait fit:")]
        self.assertTrue(rows, warnings)
        self.assertTrue(any("role=title" in row for row in rows), rows)
        self.assertFalse(any(row.startswith("landscape fit:") for row in warnings), warnings)

    def test_portrait_alias_uses_portrait_fit_warnings(self):
        lesson = _lesson(format="portrait", beats=[_beat(title_en=LONG_TITLE)])
        warnings = fit_check_warnings(lesson)
        self.assertTrue(any(row.startswith("portrait fit:") for row in warnings), warnings)

    def test_fit_check_does_not_call_tts_or_ffmpeg(self):
        lesson = _lesson(beats=[_beat(title_en=LONG_TITLE)])
        with patch("tts.synthesize_lesson") as tts, patch("ff.check_call") as ffmpeg:
            warnings = fit_check_warnings(lesson)
        self.assertTrue(warnings)
        tts.assert_not_called()
        ffmpeg.assert_not_called()

    def test_validate_cli_fit_check_reports_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = _write_lesson(root, _lesson())
            overflow_lesson = _lesson(id="VAL-OVERFLOW", beats=[_beat(title_en=LONG_TITLE)])
            overflow = _write_lesson(root, overflow_lesson)
            env = {**os.environ, "PYTHONUTF8": "1"}
            clean_proc = subprocess.run(
                [sys.executable, str(FACTORY / "validate.py"), str(clean), "--fit-check"],
                capture_output=True, encoding="utf-8", env=env, timeout=60,
            )
            self.assertEqual(clean_proc.returncode, 0, clean_proc.stdout + clean_proc.stderr)
            self.assertIn("fit-check: 0 warning(s)", clean_proc.stdout)
            overflow_proc = subprocess.run(
                [sys.executable, str(FACTORY / "validate.py"), str(overflow), "--fit-check"],
                capture_output=True, encoding="utf-8", env=env, timeout=60,
            )
            self.assertEqual(overflow_proc.returncode, 0, overflow_proc.stdout + overflow_proc.stderr)
            self.assertIn("landscape fit:", overflow_proc.stdout)
            self.assertIn("fit-check:", overflow_proc.stdout)

    def test_validate_cli_portrait_fit_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            lesson = _lesson(id="VAL-PORT", format="9:16", beats=[_beat(title_en=LONG_TITLE)])
            path = _write_lesson(Path(tmp), lesson)
            proc = subprocess.run(
                [sys.executable, str(FACTORY / "validate.py"), str(path), "--fit-check"],
                capture_output=True, encoding="utf-8",
                env={**os.environ, "PYTHONUTF8": "1"}, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("portrait fit:", proc.stdout)

    def test_default_validate_does_not_run_fit_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_lesson(Path(tmp), _lesson(beats=[_beat(title_en=LONG_TITLE)]))
            proc = subprocess.run(
                [sys.executable, str(FACTORY / "validate.py"), str(path)],
                capture_output=True, encoding="utf-8",
                env={**os.environ, "PYTHONUTF8": "1"}, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertNotIn("fit-check:", proc.stdout)
            self.assertNotIn("landscape fit:", proc.stdout)

    def test_build_preflight_fit_check_does_not_write_output_or_call_ffmpeg(self):
        import build

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            lesson = _lesson(id="VAL-PRE", beats=[_beat(title_en=LONG_TITLE)])
            source = _write_lesson(root, lesson)
            out = root / "out"
            out.mkdir()
            with patch.object(build, "require_ffmpeg") as ffmpeg, patch(
                "validate.fit_check_warnings", wraps=fit_check_warnings
            ) as fitted:
                build.check_short(
                    source,
                    out,
                    report=None,
                    label_lang="en",
                    tts=False,
                    slides_only=True,
                    caption_preview=False,
                    wanted_cells=None,
                    match_titles=False,
                    theme_name=None,
                    fit_check=True,
                )
            fitted.assert_called_once()
            ffmpeg.assert_not_called()
            self.assertFalse((out / "lessons").exists())
            leftover = [path for path in out.rglob("*") if path.is_file()]
            self.assertEqual(leftover, [])


if __name__ == "__main__":
    unittest.main()
