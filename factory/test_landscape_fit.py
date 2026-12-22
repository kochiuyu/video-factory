"""Landscape text stays at its readable floor. Overflow still warns."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
from PIL import Image, ImageDraw

from build import build
from build_report import BuildReport
from contact_sheet import write_lesson_sheets
from slides import (
    LANDSCAPE_FLOORS,
    SCALE,
    W,
    capture_landscape_fit_warnings,
    fit_font,
    lesson_stamp,
    render_beat,
    render_lesson_slides,
    write_stage_slides,
)
from theme import load_theme


LONG_TITLE = "W" * 80
SHORT_TITLE = "Mean"
LONG_TEXT = "W" * 200
LONG_WORDS = ("word " * 80).strip()
LONG_DIGITS = "9" * 160
ROOT = Path(__file__).resolve().parents[1]
STILL_YAML = ROOT / "factory" / "fixtures" / "still_image.yaml"

# Roles whose fitter minimum equals the readable floor cannot shrink under it.
FLOOR_LOCKED_ROLES = {
    "hook": (SCALE["hook"], W - 200, 88, 3, True),
    "hook_bilingual": (100, W - 200, 64, 2, True),
    "hook_sub": (50, W - 200, 32, 2, False),
    "still_title": (56, W - 160, 32, 2, True),
}


def _lesson(title_en: str) -> dict:
    return {
        "id": "FIT-WARN",
        "title_en": "Fit",
        "title_zh": "适配",
        "title_zh_hk": "適配",
        "duration_target_s": 12,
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


def _title_overflow(warnings):
    return [row for row in warnings if row.startswith("landscape overflow:") and "role=title " in row]


def _role_warnings(warnings, role):
    needle = f"role={role} "
    return [row for row in warnings if row.startswith("landscape fit:") and needle in row]


def _role_overflow(warnings, role):
    needle = f"role={role} "
    return [row for row in warnings if row.startswith("landscape overflow:") and needle in row]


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
    image = Image.new("RGB", (W, 200), "white")
    try:
        draw = ImageDraw.Draw(image)
        floor = LANDSCAPE_FLOORS["title"]
        font = fit_font(draw, title, SCALE["title"], W - 200, bold=True, min_size=floor, max_lines=2, role="title")
        return int(font.size)
    finally:
        image.close()


def _render_warnings(lesson, code="en", second=None):
    theme = load_theme(None)
    beat = lesson["beats"][0]
    with capture_landscape_fit_warnings() as warnings:
        image = render_beat(beat, lesson, 1, 1, code, theme, second_lang=second)
        try:
            size = image.size
        finally:
            image.close()
    return size, list(warnings)


def _base_lesson(beat: dict, **extra) -> dict:
    lesson = {
        "id": "FIT-ROLE",
        "title_en": "Fit",
        "title_zh": "适配",
        "title_zh_hk": "適配",
        "beats": [beat],
    }
    lesson.update(extra)
    return lesson


class LandscapeFitWarning(unittest.TestCase):
    def test_long_title_stays_at_the_floor_and_overflow_warns(self):
        floor = LANDSCAPE_FLOORS["title"]
        size = _fitted_title_size(LONG_TITLE)
        self.assertGreaterEqual(size, floor)
        lesson = _lesson(LONG_TITLE)
        theme = load_theme(None)
        with capture_landscape_fit_warnings() as warnings:
            first = render_beat(lesson["beats"][0], lesson, 1, 1, "en", theme)
            second = render_beat(lesson["beats"][0], lesson, 1, 1, "en", theme)
            try:
                self.assertEqual(first.size, (1920, 1080))
                self.assertEqual(first.tobytes(), second.tobytes())
            finally:
                first.close()
                second.close()
        self.assertEqual(_title_warnings(warnings), [])
        rows = _title_overflow(warnings)
        self.assertTrue(rows, warnings)
        for row in rows:
            self.assertIn("beat=wide-title", row)
            self.assertIn("lang=en", row)
            self.assertIn("role=title", row)
            drawn = int(row.split("size=", 1)[1].split(" ", 1)[0])
            self.assertGreaterEqual(drawn, floor)

    def test_title_at_or_above_the_floor_does_not_warn(self):
        floor = LANDSCAPE_FLOORS["title"]
        size = _fitted_title_size(SHORT_TITLE)
        self.assertGreaterEqual(size, floor)
        lesson = _lesson(SHORT_TITLE)
        with capture_landscape_fit_warnings() as warnings:
            image = render_beat(lesson["beats"][0], lesson, 1, 1, "en", load_theme(None))
            try:
                self.assertEqual(image.size, (1920, 1080))
            finally:
                image.close()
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
            sidecar = root / "lessons" / "FIT-WARN" / "slides" / "en" / ".fit-warnings.json"
            payload = json.loads(sidecar.read_text(encoding="utf-8"))
        overflow = [row for row in first if row.startswith("landscape overflow:") and "role=title" in row]
        self.assertTrue(overflow, first)
        needle = overflow[0]
        self.assertIn(needle, first)
        self.assertIn(needle, second)
        self.assertEqual(log.count("slides: reuse"), 1)
        self.assertIn(needle, payload["warnings"])
        self.assertGreaterEqual(size, floor)


class LandscapeFitRoles(unittest.TestCase):
    def test_landscape_floors_lists_twelve_roles(self):
        self.assertEqual(
            set(LANDSCAPE_FLOORS),
            {
                "title", "title_sub", "hook", "hook_bilingual", "hook_sub",
                "claim", "body", "formula", "number", "unit", "caption",
                "still_title",
            },
        )
        self.assertEqual(len(LANDSCAPE_FLOORS), 12)

    def test_roles_stay_at_the_floor_and_overflow_warns(self):
        cases = [
            (
                "title",
                _base_lesson({
                    "id": "role-title", "visual": "definition_card", "seconds": 12,
                    "title_en": LONG_TITLE, "title_zh": "均值",
                    "formula_en": "n = 1", "formula_zh": "n = 1",
                    "en": "One line.", "zh": "一行。",
                }),
                "en", None,
            ),
            (
                "title_sub",
                _base_lesson({
                    "id": "role-title-sub", "visual": "definition_card", "seconds": 12,
                    "title_en": "Mean", "title_zh": LONG_TEXT,
                    "formula_en": "n = 1", "formula_zh": "n = 1",
                    "en": "One line.", "zh": "一行。",
                }),
                "en", "zh",
            ),
            (
                "claim",
                _base_lesson({
                    "id": "role-claim", "visual": "steps", "seconds": 12,
                    "title_en": "Steps", "title_zh": "步骤",
                    "step1_en": LONG_WORDS, "step1_zh": "一",
                    "step2_en": "Two", "step2_zh": "二",
                    "step3_en": "Three", "step3_zh": "三",
                    "en": "x", "zh": "x",
                }),
                "en", None,
            ),
            (
                "body",
                _base_lesson({
                    "id": "role-body", "visual": "example", "seconds": 12,
                    "title_en": "Example", "title_zh": "例子",
                    "setup_en": LONG_WORDS, "setup_zh": "设定",
                    "result_en": "Done.", "result_zh": "完成。",
                    "en": "x", "zh": "x",
                }),
                "en", None,
            ),
            (
                "formula",
                _base_lesson({
                    "id": "role-formula", "visual": "formula", "seconds": 12,
                    "title_en": "Formula", "title_zh": "公式",
                    "formula_en": LONG_TEXT, "formula_zh": "n = 1",
                    "en": "x", "zh": "x",
                }),
                "en", None,
            ),
            (
                "number",
                _base_lesson({
                    "id": "role-number", "visual": "big_number", "seconds": 12,
                    "title_en": "Number", "title_zh": "数字",
                    "number_en": LONG_DIGITS, "number_zh": "1",
                    "unit_en": "kg", "unit_zh": "千克",
                    "caption_en": "ok", "caption_zh": "好",
                    "en": "x", "zh": "x",
                }),
                "en", None,
            ),
            (
                "unit",
                _base_lesson({
                    "id": "role-unit", "visual": "big_number", "seconds": 12,
                    "title_en": "Number", "title_zh": "数字",
                    "number_en": "12", "number_zh": "12",
                    "unit_en": LONG_DIGITS, "unit_zh": "千克",
                    "caption_en": "ok", "caption_zh": "好",
                    "en": "x", "zh": "x",
                }),
                "en", None,
            ),
            (
                "caption",
                _base_lesson({
                    "id": "role-caption", "visual": "big_number", "seconds": 12,
                    "title_en": "Number", "title_zh": "数字",
                    "number_en": "12", "number_zh": "12",
                    "unit_en": "kg", "unit_zh": "千克",
                    "caption_en": LONG_TEXT, "caption_zh": "好",
                    "en": "x", "zh": "x",
                }),
                "en", None,
            ),
        ]
        for role, lesson, code, second in cases:
            with self.subTest(role=role):
                size, warnings = _render_warnings(lesson, code, second)
                self.assertEqual(size, (1920, 1080))
                self.assertEqual(_role_warnings(warnings, role), [], warnings)
                rows = _role_overflow(warnings, role)
                self.assertTrue(rows, warnings)
                floor = LANDSCAPE_FLOORS[role]
                for row in rows:
                    self.assertIn(f"role={role}", row)
                    drawn = int(row.split("size=", 1)[1].split(" ", 1)[0])
                    self.assertGreaterEqual(drawn, floor)

    def test_floor_locked_roles_cannot_shrink_under_the_floor(self):
        image = Image.new("RGB", (W, 200), "white")
        try:
            draw = ImageDraw.Draw(image)
            for role, (cap, max_w, min_size, max_lines, bold) in FLOOR_LOCKED_ROLES.items():
                with self.subTest(role=role):
                    floor = LANDSCAPE_FLOORS[role]
                    self.assertEqual(min_size, floor)
                    font = fit_font(
                        draw, LONG_TEXT, cap, max_w, bold=bold,
                        min_size=min_size, max_lines=max_lines, role=role,
                    )
                    self.assertGreaterEqual(int(font.size), floor)
        finally:
            image.close()

        overflow = [
            (
                "hook",
                _base_lesson({
                    "id": "role-hook", "visual": "title_card", "seconds": 12,
                    "title_en": LONG_TEXT, "title_zh": "均值",
                    "en": "Hi", "zh": "嗨",
                }),
                "en", None,
            ),
            (
                "hook_bilingual",
                _base_lesson({
                    "id": "role-hook-bi", "visual": "title_card", "seconds": 12,
                    "title_en": LONG_TEXT, "title_zh": LONG_TEXT,
                    "en": "Hi", "zh": "嗨",
                }),
                "en", "zh",
            ),
            (
                "hook_sub",
                _base_lesson({
                    "id": "role-hook-sub", "visual": "title_card", "seconds": 12,
                    "title_en": "Mean", "title_zh": LONG_TEXT,
                    "en": "Hi", "zh": "嗨",
                }),
                "en", "zh",
            ),
            (
                "still_title",
                _base_lesson(
                    {
                        "id": "role-still", "visual": "still_image", "seconds": 12,
                        "title_en": LONG_TEXT, "title_zh": "图",
                        "image": "still_image.png",
                        "en": "x", "zh": "x",
                    },
                    _yaml=str(STILL_YAML),
                ),
                "en", None,
            ),
        ]
        for role, lesson, code, second in overflow:
            with self.subTest(render=role):
                size, warnings = _render_warnings(lesson, code, second)
                self.assertEqual(size, (1920, 1080))
                self.assertEqual(_role_warnings(warnings, role), [], warnings)


class SlidePaintFailFast(unittest.TestCase):
    def test_render_lesson_slides_raises_and_names_the_beat(self):
        lesson = _lesson(SHORT_TITLE)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "slides"
            with patch("slides.render_beat", side_effect=ValueError("paint exploded")):
                with self.assertRaises(RuntimeError) as caught:
                    render_lesson_slides(lesson, dest, label_lang="en", theme=load_theme(None))
            message = str(caught.exception)
            self.assertIn("beat=wide-title", message)
            self.assertIn("paint exploded", message)
            self.assertFalse((dest / ".stamp").exists())

    def test_write_stage_slides_raises_and_names_the_stage(self):
        lesson = _lesson(SHORT_TITLE)
        theme = load_theme(None)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "slides"
            render_lesson_slides(lesson, dest, label_lang="en", theme=theme)
            with patch("slides.render_beat", side_effect=ValueError("stage exploded")):
                with self.assertRaises(RuntimeError) as caught:
                    write_stage_slides(
                        lesson, dest, "en", [12], theme=theme, force=True,
                    )
            message = str(caught.exception)
            self.assertIn("beat=wide-title", message)
            self.assertIn("stage=", message)
            self.assertIn("stage exploded", message)
            self.assertFalse((dest / ".stamp").exists())

    def test_build_does_not_write_stamp_when_paint_fails(self):
        lesson = _lesson(SHORT_TITLE)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "FIT-WARN.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            previous = sys.stdout, sys.stderr
            try:
                with patch("slides.render_beat", side_effect=ValueError("paint exploded")):
                    with self.assertRaises(RuntimeError) as caught:
                        build(
                            source, root, "en",
                            tts=False, slides_only=True, wanted_cells=["en"],
                            match_titles=True, theme_name="cuhk-navy",
                            progress_bar=False, stage_cards=False, write_pdfs=False,
                        )
            finally:
                _release_build_logs(previous)
            slide_dir = root / "lessons" / "FIT-WARN" / "slides" / "en"
            self.assertIn("beat=wide-title", str(caught.exception))
            self.assertFalse((slide_dir / ".stamp").exists())
            self.assertFalse((slide_dir / ".fit-warnings.json").exists())


class CachedFitWarnings(unittest.TestCase):
    def _build_once(self, source, root):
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

    def test_warm_reuse_replays_sidecar_without_remeasuring(self):
        lesson = _lesson(LONG_TITLE)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "FIT-WARN.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            first = self._build_once(source, root)
            slide_dir = root / "lessons" / "FIT-WARN" / "slides" / "en"
            sidecar = json.loads((slide_dir / ".fit-warnings.json").read_text(encoding="utf-8"))
            stamp = (slide_dir / ".stamp").read_text(encoding="utf-8").strip()
            self.assertEqual(sidecar["stamp"], stamp)
            with patch("slides.measure_landscape_fit") as measure, patch("slides.render_beat") as paint:
                second = self._build_once(source, root)
            measure.assert_not_called()
            paint.assert_not_called()
            self.assertEqual(
                [row for row in first if "overflow:" in row or " fit:" in row],
                [row for row in second if "overflow:" in row or " fit:" in row],
            )
            self.assertTrue(any("role=title" in row for row in second), second)

    def test_missing_or_stale_sidecar_falls_back_to_measure(self):
        lesson = _lesson(LONG_TITLE)
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "FIT-WARN.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            first = self._build_once(source, root)
            slide_dir = root / "lessons" / "FIT-WARN" / "slides" / "en"
            sidecar_path = slide_dir / ".fit-warnings.json"
            stamp = lesson_stamp(lesson, theme, "en", None, False)

            sidecar_path.unlink()
            with patch("slides.measure_landscape_fit", wraps=__import__("slides").measure_landscape_fit) as measure:
                missing = self._build_once(source, root)
            self.assertTrue(measure.called)
            self.assertEqual(
                [row for row in first if "overflow:" in row or " fit:" in row],
                [row for row in missing if "overflow:" in row or " fit:" in row],
            )
            refreshed = json.loads(sidecar_path.read_text(encoding="utf-8"))
            self.assertEqual(refreshed["stamp"], stamp)

            sidecar_path.write_text(
                json.dumps({"stamp": "stale-stamp", "warnings": ["landscape fit: stale"]}) + "\n",
                encoding="utf-8",
            )
            with patch("slides.measure_landscape_fit", wraps=__import__("slides").measure_landscape_fit) as measure:
                stale = self._build_once(source, root)
            self.assertTrue(measure.called)
            self.assertEqual(
                [row for row in first if "overflow:" in row or " fit:" in row],
                [row for row in stale if "overflow:" in row or " fit:" in row],
            )
            repaired = json.loads(sidecar_path.read_text(encoding="utf-8"))
            self.assertEqual(repaired["stamp"], stamp)
            self.assertNotIn("landscape fit: stale", repaired["warnings"])

            with patch("slides.measure_landscape_fit") as measure, patch("slides.render_beat") as paint:
                warm = self._build_once(source, root)
            measure.assert_not_called()
            paint.assert_not_called()
            self.assertEqual(
                [row for row in first if "overflow:" in row or " fit:" in row],
                [row for row in warm if "overflow:" in row or " fit:" in row],
            )

    def test_contact_sheet_reuses_cached_fit_warnings(self):
        lesson = _lesson(LONG_TITLE)
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "FIT-WARN.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            self._build_once(source, root)
            out_dir = root / "lessons" / "FIT-WARN"
            slide_dir = out_dir / "slides" / "en"
            stamp = lesson_stamp(lesson, theme, "en", None, False)
            self.assertEqual((slide_dir / ".stamp").read_text(encoding="utf-8").strip(), stamp)
            with patch("slides.measure_landscape_fit") as measure, patch("slides.render_beat") as paint:
                write_lesson_sheets(
                    lesson, out_dir, wanted_cells=["en"], match_titles=True,
                    theme_name="cuhk-navy", render=False, measure_fit=True,
                    stage_cards=False, out_root=root,
                )
            measure.assert_not_called()
            paint.assert_not_called()
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            messages = [row["message"] for row in payload["landscape_fit_warnings"]]
            self.assertTrue(any("beat=wide-title" in message and "role=title" in message for message in messages), messages)

            (slide_dir / ".fit-warnings.json").unlink()
            with patch("slides.measure_landscape_fit", wraps=__import__("slides").measure_landscape_fit) as measure:
                write_lesson_sheets(
                    lesson, out_dir, wanted_cells=["en"], match_titles=True,
                    theme_name="cuhk-navy", render=False, measure_fit=True,
                    stage_cards=False, out_root=root,
                )
            self.assertTrue(measure.called)
            refreshed = json.loads((slide_dir / ".fit-warnings.json").read_text(encoding="utf-8"))
            self.assertEqual(refreshed["stamp"], stamp)


if __name__ == "__main__":
    unittest.main()
