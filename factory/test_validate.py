"""Deterministic lesson checks and the opt-in slide fit preflight."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml

from glyphs import on_screen_strings, scan_lesson
from validate import (
    beat_seconds_sum,
    duration_sum_errors,
    fit_check_warnings,
    load_lesson,
    main as validate_main,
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
        "title_zh_hk": "適配",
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
    def test_missing_title_zh_hk_is_an_error(self):
        lesson = _lesson()
        lesson.pop("title_zh_hk")
        errors = validate(lesson, glyphs=False)
        self.assertIn("Missing field: title_zh_hk", errors)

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

    def test_omitted_seconds_are_errors(self):
        beat = _beat()
        beat.pop("seconds")
        lesson = _lesson(beats=[beat])
        errors = validate(lesson, glyphs=False)
        self.assertTrue(
            any("seconds must be a positive number" in row for row in errors),
            errors,
        )
        zero = _lesson(beats=[_beat(seconds=0)])
        zero_errors = validate(zero, glyphs=False)
        self.assertTrue(
            any("seconds must be a positive number" in row for row in zero_errors),
            zero_errors,
        )


class FitCheck(unittest.TestCase):
    def test_clean_landscape_lesson_has_no_fit_warnings(self):
        warnings = fit_check_warnings(_lesson())
        self.assertEqual(warnings, [])

    def test_overflowing_landscape_lesson_reports_fit_warnings(self):
        lesson = _lesson(beats=[_beat(title_en=LONG_TITLE)])
        warnings = fit_check_warnings(lesson)
        rows = [row for row in warnings if row.startswith("landscape overflow:") or row.startswith("landscape fit:")]
        self.assertTrue(rows, warnings)
        self.assertTrue(any("role=title" in row for row in rows), rows)
        self.assertFalse(any(row.startswith("landscape fit:") for row in warnings), warnings)
        self.assertFalse(any(row.startswith("portrait fit:") for row in warnings), warnings)
        self.assertFalse(any(row.startswith("portrait overflow:") for row in warnings), warnings)

    def test_clean_and_overflowing_portrait_lessons(self):
        clean = _lesson(format="9:16")
        clean_warnings = fit_check_warnings(clean)
        self.assertEqual(clean_warnings, [])
        overflow = _lesson(format="9:16", beats=[_beat(title_en=LONG_TITLE)])
        warnings = fit_check_warnings(overflow)
        rows = [row for row in warnings if row.startswith("portrait overflow:") or row.startswith("portrait fit:")]
        self.assertTrue(rows, warnings)
        self.assertTrue(any("role=title" in row for row in rows), rows)
        self.assertFalse(any(row.startswith("portrait fit:") for row in warnings), warnings)
        self.assertFalse(any(row.startswith("landscape fit:") for row in warnings), warnings)
        self.assertFalse(any(row.startswith("landscape overflow:") for row in warnings), warnings)

    def test_portrait_alias_uses_portrait_fit_warnings(self):
        lesson = _lesson(format="portrait", beats=[_beat(title_en=LONG_TITLE)])
        warnings = fit_check_warnings(lesson)
        self.assertTrue(
            any(row.startswith("portrait overflow:") or row.startswith("portrait fit:") for row in warnings),
            warnings,
        )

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
            self.assertIn("landscape overflow:", overflow_proc.stdout)
            self.assertIn("fit-check:", overflow_proc.stdout)
            self.assertNotIn("landscape fit:", overflow_proc.stdout)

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
            self.assertIn("portrait overflow:", proc.stdout)
            self.assertNotIn("portrait fit:", proc.stdout)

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

    def test_strict_fit_fails_overflow_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_lesson(Path(tmp), _lesson(id="VAL-STRICT", beats=[_beat(title_en=LONG_TITLE)]))
            env = {**os.environ, "PYTHONUTF8": "1"}
            env.pop("VF_STRICT_FIT", None)
            warned = subprocess.run(
                [sys.executable, str(FACTORY / "validate.py"), str(path), "--fit-check"],
                capture_output=True, encoding="utf-8", env=env, timeout=60,
            )
            self.assertEqual(warned.returncode, 0, warned.stdout + warned.stderr)
            strict = subprocess.run(
                [sys.executable, str(FACTORY / "validate.py"), str(path), "--strict-fit"],
                capture_output=True, encoding="utf-8", env=env, timeout=60,
            )
            self.assertNotEqual(strict.returncode, 0, strict.stdout + strict.stderr)
            self.assertIn("landscape overflow:", strict.stdout)
            self.assertIn("strict-fit:", strict.stdout)

    def test_strict_fit_env_implies_fit_check_and_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_lesson(Path(tmp), _lesson(id="VAL-STRICT-ENV", beats=[_beat(title_en=LONG_TITLE)]))
            env = {**os.environ, "PYTHONUTF8": "1", "VF_STRICT_FIT": "1"}
            proc = subprocess.run(
                [sys.executable, str(FACTORY / "validate.py"), str(path)],
                capture_output=True, encoding="utf-8", env=env, timeout=60,
            )
            self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("fit-check:", proc.stdout)
            self.assertIn("strict-fit:", proc.stdout)

    def test_strict_fit_clean_lesson_still_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_lesson(Path(tmp), _lesson(id="VAL-STRICT-OK"))
            env = {**os.environ, "PYTHONUTF8": "1"}
            env.pop("VF_STRICT_FIT", None)
            proc = subprocess.run(
                [sys.executable, str(FACTORY / "validate.py"), str(path), "--fit-check", "--strict-fit"],
                capture_output=True, encoding="utf-8", env=env, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("fit-check: 0 warning(s)", proc.stdout)

    def test_default_validate_ignores_strict_fit_env_when_unset_path_stays_quiet(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_lesson(Path(tmp), _lesson(beats=[_beat(title_en=LONG_TITLE)]))
            env = {**os.environ, "PYTHONUTF8": "1"}
            env.pop("VF_STRICT_FIT", None)
            proc = subprocess.run(
                [sys.executable, str(FACTORY / "validate.py"), str(path)],
                capture_output=True, encoding="utf-8", env=env, timeout=60,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertNotIn("fit-check:", proc.stdout)
            self.assertNotIn("strict-fit:", proc.stdout)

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


def _mc_item(**extra):
    item = {
        "id": "Q1",
        "type": "multiple_choice",
        "question_en": "Why is the mean 350?",
        "question_zh": "为什么平均数是350？",
        "question_zh_hk": "點解平均數係350？",
        "options_en": ["A: zeros", "B: midpoint", "C: every shop", "D: busiest"],
        "options_zh": ["A: 零", "B: 中点", "C: 每家", "D: 最忙"],
        "options_zh_hk": ["A: 零", "B: 中點", "C: 每間", "D: 最忙"],
        "answer": "A",
        "explanation_en": "Signed deviations add to zero.",
        "explanation_zh": "带符号离差加起来等于零。",
        "explanation_zh_hk": "帶符號離差加埋等於零。",
    }
    item.update(extra)
    return item


def _open_item(**extra):
    item = {
        "id": "Q1",
        "type": "comprehension",
        "en": "When does accrual record revenue?",
        "zh": "权责发生制何时记录收入？",
        "zh_hk": "權責發生制何時記錄收入？",
        "answer_en": "When it is earned.",
        "answer_zh": "在赚得时。",
        "answer_zh_hk": "在賺得時。",
    }
    item.update(extra)
    return item


class HardenedStructure(unittest.TestCase):
    def test_absent_quiz_stays_valid(self):
        self.assertEqual(validate(_lesson(), glyphs=False), [])

    def test_empty_quiz_list_stays_valid(self):
        self.assertEqual(validate(_lesson(quiz=[]), glyphs=False), [])

    def test_existing_quiz_shapes_are_accepted(self):
        open_lesson = _lesson(quiz=[_open_item(), _open_item(id="Q2", type="transfer")])
        mc_lesson = _lesson(quiz=[_mc_item()])
        self.assertEqual(validate(open_lesson, glyphs=False), [])
        self.assertEqual(validate(mc_lesson, glyphs=False), [])

    def test_legacy_prompt_aliases_are_accepted(self):
        lesson = _lesson(quiz=[{
            "id": "Q1",
            "type": "comprehension",
            "prompt_en": "What is the mean?",
            "prompt_zh": "什么是平均数？",
        }])
        self.assertEqual(validate(lesson, glyphs=False), [])

    def test_invalid_quiz_shapes_are_errors(self):
        cases = (
            {"quiz": "Q1"},
            {"quiz": {"id": "Q1"}},
            {"quiz": ["Q1"]},
            {"quiz": [_open_item(type="essay")]},
            {"quiz": [_open_item(en="", zh="", zh_hk="")]},
            {"quiz": [_mc_item(options_en="A")]},
            {"quiz": [_mc_item(answer="")]},
        )
        for extra in cases:
            errors = validate(_lesson(**extra), glyphs=False)
            self.assertTrue(errors, extra)
            self.assertTrue(any("quiz" in row for row in errors), (extra, errors))

    def test_caption_lines_bounds(self):
        for value in (1, 2, 3):
            self.assertEqual(validate(_lesson(caption_lines=value), glyphs=False), [], value)
        for value in (0, 4, True, False, 2.0, "2", "three"):
            errors = validate(_lesson(caption_lines=value), glyphs=False)
            self.assertTrue(
                any("caption_lines must be an integer in 1..3" in row for row in errors),
                (value, errors),
            )

    def test_caption_lines_omitted_or_blank_stays_valid(self):
        self.assertEqual(validate(_lesson(), glyphs=False), [])
        self.assertEqual(validate(_lesson(caption_lines=None), glyphs=False), [])
        self.assertEqual(validate(_lesson(caption_lines=""), glyphs=False), [])

    def test_filesystem_safe_beat_ids_are_accepted(self):
        for bid in ("define", "A1", "hook.v2", "step_3", "Q-1"):
            lesson = _lesson(beats=[_beat(id=bid)])
            self.assertEqual(validate(lesson, glyphs=False), [], bid)

    def test_unsafe_beat_ids_are_errors(self):
        for bid in ("../etc", "foo/bar", "foo\\bar", "has space", ".hidden", "-lead", "", 12):
            errors = validate(_lesson(beats=[_beat(id=bid)]), glyphs=False)
            self.assertTrue(
                any("filesystem-safe" in row for row in errors),
                (bid, errors),
            )

    def test_duplicate_beat_ids_remain_warnings(self):
        lesson = _lesson(beats=[_beat(id="invoice"), _beat(id="invoice")])
        lesson["duration_target_s"] = 24
        self.assertEqual(validate(lesson, glyphs=False), [])
        warns = structure_warnings(lesson)
        self.assertTrue(any("invoice" in row and "duplicated" in row for row in warns), warns)

    def test_duration_sum_matches_prepare_short_tolerance(self):
        close = _lesson(duration_target_s=20)
        self.assertEqual(beat_seconds_sum(close), 12.0)
        self.assertEqual(duration_sum_errors(close), [])
        self.assertEqual(validate(close, glyphs=False), [])

        edge = _lesson(duration_target_s=32)
        self.assertEqual(duration_sum_errors(edge), [])
        self.assertEqual(validate(edge, glyphs=False), [])

        far = _lesson(duration_target_s=40)
        errors = validate(far, glyphs=False)
        self.assertTrue(any(row.startswith("Beat seconds") for row in errors), errors)
        fatal = [row for row in errors if not row.startswith("Beat seconds")]
        self.assertEqual(fatal, [])

    def test_omitted_duration_target_s_is_an_error(self):
        missing = _lesson()
        missing.pop("duration_target_s")
        blank = _lesson(duration_target_s="")
        null = _lesson(duration_target_s=None)
        for lesson in (missing, blank, null):
            errors = validate(lesson, glyphs=False)
            self.assertEqual(duration_sum_errors(lesson), ["Missing field: duration_target_s"])
            self.assertTrue(any(row == "Missing field: duration_target_s" for row in errors), errors)
            self.assertFalse(any(row.startswith("Beat seconds") for row in errors), errors)

    def test_prepare_short_treats_duration_gap_as_a_note(self):
        import build

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            lesson = _lesson(id="VAL-DUR", duration_target_s=40)
            source = _write_lesson(root, lesson)
            out = root / "out"
            out.mkdir()
            prepared, _out_dir, _cells, _theme, _tracks = build.prepare_short(
                source,
                out,
                label_lang="en",
                tts=False,
                slides_only=True,
                caption_preview=False,
                wanted_cells=None,
                match_titles=False,
                theme_name=None,
                report=None,
            )
            self.assertEqual(prepared["id"], "VAL-DUR")

    def test_existing_lessons_and_quizzes_still_validate(self):
        paths = sorted((ROOT / "lessons").rglob("*.yaml"))
        self.assertGreaterEqual(len(paths), 619)
        invalid = []
        quiz_seen = 0
        for path in paths:
            lesson = load_lesson(path)
            if lesson.get("quiz") is not None:
                quiz_seen += 1
            errors = validate(lesson, source=path)
            if errors:
                invalid.append((str(path.relative_to(ROOT)), errors[:4]))
        self.assertGreater(quiz_seen, 0)
        self.assertEqual(invalid, [])


class ExpandedGlyphScan(unittest.TestCase):
    def test_expanded_stems_and_table_cells_are_collected(self):
        lesson = _lesson(beats=[_beat(
            footer_en="Hold the total",
            row3_en="Wednesday",
            formula_tex=r"\bar{x} = 350",
            step4_en="Divide by n",
            claim_en="Use the equal share",
            next_en="Read the spread next",
            item1_en="Date the journal",
            labels=["Shop A", "Shop B"],
            span_en="420 - 310 = 110 cups",
            c32_en="0.12",
            c32_zh="联合",
            lc11="left cell",
            rc22_zh="右格",
        )])
        found = {loc for loc, _text in on_screen_strings(lesson)}
        for loc in (
            "define.footer_en",
            "define.row3_en",
            "define.formula_tex",
            "define.step4_en",
            "define.claim_en",
            "define.next_en",
            "define.item1_en",
            "define.labels",
            "define.span_en",
            "define.c32_en",
            "define.c32_zh",
            "define.lc11",
            "define.rc22_zh",
        ):
            self.assertIn(loc, found, found)

    def test_unpaintable_glyph_in_expanded_field_is_an_error(self):
        lesson = _lesson(beats=[_beat(footer_en="Hold \U0001F4A1 the total")])
        errors = scan_lesson(lesson)
        self.assertTrue(any("footer_en" in row and "glyphs" in row for row in errors), errors)

    def test_table_cell_format_keys_are_not_scanned_as_text(self):
        lesson = _lesson(beats=[_beat(c21_fmt="blank")])
        found = {loc for loc, _text in on_screen_strings(lesson)}
        self.assertNotIn("define.c21_fmt", found)

    def test_existing_lessons_have_no_glyph_errors(self):
        bad = []
        for path in sorted((ROOT / "lessons").rglob("*.yaml")):
            errors = scan_lesson(load_lesson(path))
            if errors:
                bad.append((str(path.relative_to(ROOT)), errors[:3]))
        self.assertEqual(bad, [])


def _run_main(argv: list[str]) -> tuple[int, str]:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = validate_main(argv)
    return code, buffer.getvalue()


class BatchCli(unittest.TestCase):
    def test_two_yaml_files_in_one_main_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = _write_lesson(root, _lesson(id="BATCH-ONE"))
            second = _write_lesson(root, _lesson(id="BATCH-TWO"))
            code, out = _run_main([str(first), str(second)])
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("OK BATCH-ONE 1 beats"), out.index("OK BATCH-TWO 1 beats"))
        self.assertIn("validated 2 lesson YAML file(s), 0 INVALID", out)
        self.assertNotIn("INVALID", out.split("validated", 1)[0])

    def test_directory_walk_is_recursive_and_sorted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = [
                root / "sub" / "nested" / "walk-c.yaml",
                root / "sub" / "walk-a.yaml",
                root / "walk-b.yaml",
            ]
            for path in nested:
                path.parent.mkdir(parents=True, exist_ok=True)
                lesson = _lesson(id=path.stem)
                path.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            code, out = _run_main([str(root)])
        self.assertEqual(code, 0, out)
        order = [out.index(f"OK {stem} 1 beats") for stem in ("walk-c", "walk-a", "walk-b")]
        self.assertEqual(order, sorted(order), out)
        self.assertIn("validated 3 lesson YAML file(s), 0 INVALID", out)

    def test_directory_walk_skips_youtube_titles_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_lesson(root, _lesson(id="KEEP-LESSON"))
            skipped = root / "youtube_titles.yaml"
            skipped.write_text(
                "id: YT-TITLE-FIXTURE\ntitle_en: Mean\ntitle_zh: mean\n",
                encoding="utf-8",
            )
            nested = root / "nested"
            nested.mkdir()
            (nested / "youtube_titles.yaml").write_text(
                "id: NESTED-YT\ntitle_en: Mean\ntitle_zh: mean\n",
                encoding="utf-8",
            )
            code, out = _run_main([str(root)])
            explicit, explicit_out = _run_main([str(skipped)])
        self.assertEqual(code, 0, out)
        self.assertIn("OK KEEP-LESSON 1 beats", out)
        self.assertNotIn("YT-TITLE-FIXTURE", out)
        self.assertNotIn("NESTED-YT", out)
        self.assertIn("validated 1 lesson YAML file(s), 0 INVALID", out)
        self.assertEqual(explicit, 1, explicit_out)
        self.assertTrue(explicit_out.startswith("INVALID\n"), explicit_out)
        self.assertNotIn("validated ", explicit_out)

    def test_batch_failure_reports_invalid_and_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = _write_lesson(root, _lesson(id="BAD-ONE", beats=[_beat(visual="not_a_visual")]))
            good = _write_lesson(root, _lesson(id="GOOD-TWO"))
            later = _write_lesson(root, _lesson(id="GOOD-THREE"))
            code, out = _run_main([str(bad), str(good), str(later)])
            quiet_code, quiet_out = _run_main(["--quiet", str(bad), str(good), str(later)])
        self.assertEqual(code, 1, out)
        self.assertIn(f"INVALID {bad}", out)
        self.assertIn("unknown visual", out)
        self.assertLess(out.index(f"INVALID {bad}"), out.index("OK GOOD-TWO 1 beats"))
        self.assertLess(out.index("OK GOOD-TWO 1 beats"), out.index("OK GOOD-THREE 1 beats"))
        self.assertIn("validated 3 lesson YAML file(s), 1 INVALID", out)
        self.assertEqual(quiet_code, 1, quiet_out)
        self.assertIn(f"INVALID {bad}", quiet_out)
        self.assertIn("unknown visual", quiet_out)
        self.assertNotIn("OK GOOD-TWO", quiet_out)
        self.assertNotIn("OK GOOD-THREE", quiet_out)
        self.assertIn("validated 3 lesson YAML file(s), 1 INVALID", quiet_out)

    def test_single_file_stdout_stays_ok_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = _write_lesson(Path(tmp), _lesson())
            code, out = _run_main([str(path)])
        self.assertEqual(code, 0, out)
        self.assertEqual(out, "OK VAL-CHECK 1 beats\n")

    def test_quiet_prints_warning_totals_and_hides_individual_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            warned = _write_lesson(
                root,
                _lesson(id="WARN-ONE", beats=[_beat(title_en=LONG_TITLE)]),
            )
            clean = _write_lesson(root, _lesson(id="CLEAN-TWO"))
            code, out = _run_main(["--quiet", str(warned), str(clean)])
        self.assertEqual(code, 0, out)
        self.assertEqual(
            out,
            "validated 2 lesson YAML file(s), 0 INVALID\n"
            "warnings: 1 in 1 lesson(s)\n",
        )
        self.assertNotIn(" ~ WARN", out)
        self.assertNotIn("OK WARN-ONE", out)
        self.assertNotIn("OK CLEAN-TWO", out)
        self.assertNotIn("bilingual budget", out)

    def test_quiet_clean_lessons_print_zero_warning_totals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = _write_lesson(root, _lesson(id="CLEAN-ONE"))
            second = _write_lesson(root, _lesson(id="CLEAN-TWO"))
            code, out = _run_main(["--quiet", str(first), str(second)])
        self.assertEqual(code, 0, out)
        self.assertEqual(
            out,
            "validated 2 lesson YAML file(s), 0 INVALID\n"
            "warnings: 0 in 0 lesson(s)\n",
        )
        self.assertNotIn(" ~ WARN", out)
        self.assertNotIn("OK CLEAN-ONE", out)
        self.assertNotIn("OK CLEAN-TWO", out)


class VideoClipOrderTests(unittest.TestCase):
    def test_video_clip_before_still_image_and_deck_slide_does_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            yaml_path = root / "ORDER.yaml"
            lesson = _lesson(
                id="ORDER",
                duration_target_s=36,
                beats=[
                    _beat(id="clip", visual="video_clip", video="missing.mp4"),
                    _beat(id="still", visual="still_image", image="missing.png"),
                    _beat(id="deck", visual="deck_slide", image="missing-deck.png"),
                ],
            )
            yaml_path.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            errors = validate(lesson, glyphs=False, source=yaml_path)
            self.assertTrue(any("clip" in e for e in errors), errors)
            self.assertTrue(any("still" in e for e in errors), errors)
            self.assertTrue(any("deck" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
