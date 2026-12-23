"""Portrait title-band fitting, landscape two-line lock, and handle hygiene."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides import capture_landscape_fit_warnings, render_beat
from slides.canvas import _title_max_lines, draw_title, new_canvas
from slides.spec import (
    LANDSCAPE_SPEC,
    PORTRAIT_SPEC,
    SCALE,
    W,
    readable_floor,
    use_frame,
)
from slides.typography import field2, fit_font, mixed_length, wrap
from theme import load_theme
from validate import fit_check_warnings, load_lesson, painted_fit_failures


ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "lessons"
THEME_NAME = "cuhk-navy"
LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)
LANGS = (("en", None), ("zh", None), ("zh_hk", None), ("zh", "en"), ("zh_hk", "en"))
LONG_TOKEN = "W" * 80

# Named long-title lessons plus representative STAT titles longer than 70 chars.
CORPUS_LESSONS = (
    LESSONS / "STAT" / "STAT-M10-T01-COUNT.yaml",
    LESSONS / "STAT" / "STAT-M06-T08-STDER.yaml",
    LESSONS / "STAT" / "STAT-M06-T01-SCATT.yaml",
    LESSONS / "STAT" / "STAT-M09-T01-TIMED.yaml",
    LESSONS / "STAT" / "STAT-M09-T06-SPURG.yaml",
    LESSONS / "STAT" / "STAT-M09-T12-ARDLM.yaml",
)
LANDSCAPE_TITLE_Y = {
    "Mean": 281,
    "The Counterfactual Ideal: Why Randomization Defeats Observational Bias": 328,
}


def _close(*images) -> None:
    for image in images:
        closer = getattr(image, "close", None)
        if callable(closer):
            closer()


def _theme():
    return load_theme(THEME_NAME)


def _portrait_lesson(lesson: dict) -> dict:
    painted = dict(lesson)
    painted["format"] = "9:16"
    return painted


def _title_line_warnings(warnings) -> list[str]:
    return [
        row for row in warnings
        if "role=title " in row and "reason=lines" in row
    ]


def _layout_failures(warnings) -> list[str]:
    return [row for row in warnings if "overflow:" in row or "collision:" in row]


def _beat_title(beat, lesson, code="en", second=None) -> str:
    return field2(beat, "title", code, second) or field2(lesson, "title", code, second) or ""


def _fitted_title(draw, title: str, max_lines: int):
    primary = title.split("\n", 1)[0]
    cap = int(SCALE["title"])
    max_w = int(W) - 200
    floor = readable_floor("title")
    font = fit_font(
        draw, primary, cap, max_w, bold=True, min_size=floor,
        max_lines=max_lines, role="title",
    )
    lines = wrap(draw, primary, font, max_w, bold=True) or [primary]
    return int(font.size), lines


class TitleLineBudget(unittest.TestCase):
    def test_landscape_titles_stay_at_two_lines(self):
        with use_frame(LANDSCAPE_SPEC):
            self.assertEqual(_title_max_lines(), 2)
            img, draw = new_canvas(_theme())
            try:
                for title, expected_y in LANDSCAPE_TITLE_Y.items():
                    with self.subTest(title=title):
                        self.assertEqual(draw_title(draw, title, _theme()), expected_y)
                        size, lines = _fitted_title(draw, title, 2)
                        self.assertGreaterEqual(size, readable_floor("title"))
                        self.assertLessEqual(len(lines), 2, lines)
            finally:
                _close(img)

    def test_portrait_prefers_three_lines_and_falls_back_to_four(self):
        three_line = "The Counterfactual Ideal: Why Randomization Defeats Observational Bias"
        four_line = "Autoregressive Distributed Lag Models: Internal Persistence and External Drivers"
        with use_frame(PORTRAIT_SPEC):
            img, draw = new_canvas(_theme())
            try:
                max_w = int(W) - 200
                cap = int(SCALE["title"])
                self.assertEqual(
                    _title_max_lines(draw, three_line, cap, max_w, True, "title"),
                    3,
                )
                size, lines = _fitted_title(draw, three_line, 3)
                self.assertGreaterEqual(size, readable_floor("title"))
                self.assertEqual(len(lines), 3, lines)
                self.assertEqual(
                    _title_max_lines(draw, four_line, cap, max_w, True, "title"),
                    4,
                )
                size, lines = _fitted_title(draw, four_line, 4)
                self.assertGreaterEqual(size, readable_floor("title"))
                self.assertEqual(len(lines), 4, lines)
                short_y = draw_title(draw, "Mean", _theme())
                long_y = draw_title(draw, three_line, _theme())
                self.assertGreater(long_y, short_y)
            finally:
                _close(img)


class CorpusTitleFit(unittest.TestCase):
    def _paint_lesson(self, path: Path, portrait: bool):
        lesson = load_lesson(path)
        painted = _portrait_lesson(lesson) if portrait else dict(lesson)
        expected = PORTRAIT if portrait else LANDSCAPE
        n = len(painted["beats"])
        failures = []
        checked = 0
        for index, beat in enumerate(painted["beats"], start=1):
            if str(beat.get("visual") or "") == "animated":
                continue
            title = _beat_title(beat, painted)
            for code, second in LANGS:
                checked += 1
                image = None
                try:
                    with capture_landscape_fit_warnings() as warnings:
                        image = render_beat(
                            beat, painted, index, n, code, _theme(), second_lang=second,
                        )
                    bad = _title_line_warnings(warnings) or _layout_failures(warnings)
                    if image.size != expected or bad:
                        failures.append(
                            f"{path.name}:{beat.get('id')} {code}+{second or '-'} "
                            f"title={title!r} size={image.size} {bad[:3]}"
                        )
                finally:
                    _close(image)
        return checked, failures

    def test_named_and_long_title_lessons_fit_portrait_and_landscape(self):
        failures = []
        checked = 0
        for path in CORPUS_LESSONS:
            self.assertTrue(path.is_file(), path)
            lesson = load_lesson(path)
            titles = [
                _beat_title(beat, lesson)
                for beat in lesson.get("beats") or []
                if str(beat.get("visual") or "") not in {"title_card", "animated"}
            ]
            self.assertTrue(
                any(len(title) >= 70 for title in titles) or len(str(lesson.get("title_en") or "")) >= 70,
                path.name,
            )
            for portrait in (True, False):
                count, bad = self._paint_lesson(path, portrait)
                checked += count
                failures.extend(bad)
        self.assertGreater(checked, 0)
        self.assertEqual(failures, [])

    def test_landscape_long_corpus_titles_still_wrap_to_two_lines(self):
        path = LESSONS / "STAT" / "STAT-M10-T01-COUNT.yaml"
        lesson = load_lesson(path)
        title = str(lesson.get("title_en") or "")
        self.assertGreaterEqual(len(title), 70)
        with use_frame(LANDSCAPE_SPEC):
            img, draw = new_canvas(_theme())
            try:
                size, lines = _fitted_title(draw, title, 2)
                self.assertGreaterEqual(size, readable_floor("title"))
                self.assertLessEqual(len(lines), 2, lines)
                self.assertEqual(draw_title(draw, title, _theme()), 328)
            finally:
                _close(img)

    def test_unbreakable_title_still_overflows_on_both_frames(self):
        lesson = {
            "id": "TITLE-FIT-LONG",
            "title_en": "Fit",
            "title_zh": "适配",
            "beats": [{
                "id": "wide-title",
                "visual": "definition_card",
                "seconds": 12,
                "title_en": LONG_TOKEN,
                "title_zh": "均值",
                "formula_en": "n = 1",
                "formula_zh": "n = 1",
                "en": "One line.",
                "zh": "一行。",
            }],
        }
        for portrait, frame in ((False, LANDSCAPE), (True, PORTRAIT)):
            painted = _portrait_lesson(lesson) if portrait else lesson
            image = None
            try:
                with capture_landscape_fit_warnings() as warnings:
                    image = render_beat(
                        painted["beats"][0], painted, 1, 1, "en", _theme(),
                    )
                self.assertEqual(image.size, frame)
                rows = [row for row in warnings if "role=title" in row]
                self.assertTrue(rows, warnings)
            finally:
                _close(image)


class EmbeddedEquationTitleFit(unittest.TestCase):
    ABTEST = LESSONS / "STAT" / "STAT-M05-T14-ABTEST.yaml"
    LEDGER_TITLE = "Ten headlines, one raw p = 0.035"

    def test_abtest_ledger_title_wraps_in_portrait_and_landscape(self):
        self.assertTrue(self.ABTEST.is_file(), self.ABTEST)
        lesson = load_lesson(self.ABTEST)
        beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
        self.assertEqual(beat.get("title_en"), self.LEDGER_TITLE)
        for spec, frame, max_lines in (
            (PORTRAIT_SPEC, PORTRAIT, 3),
            (LANDSCAPE_SPEC, LANDSCAPE, 2),
        ):
            with self.subTest(frame=frame):
                with use_frame(spec):
                    img, draw = new_canvas(_theme())
                    try:
                        max_w = int(W) - 200
                        size, lines = _fitted_title(draw, self.LEDGER_TITLE, max_lines)
                        self.assertGreaterEqual(size, readable_floor("title"))
                        self.assertLessEqual(len(lines), max_lines, lines)
                        self.assertGreater(len(lines), 1, lines)
                        self.assertEqual(" ".join(lines), self.LEDGER_TITLE)
                        self.assertTrue(
                            any("p = 0.035" in line for line in lines),
                            lines,
                        )
                        self.assertFalse(any(line.startswith("=") for line in lines), lines)
                        for line in lines:
                            self.assertLessEqual(
                                mixed_length(draw, line, size, True), max_w, line,
                            )
                    finally:
                        _close(img)

    def test_abtest_synthetic_portrait_fit_has_zero_warnings(self):
        lesson = _portrait_lesson(load_lesson(self.ABTEST))
        warnings = painted_fit_failures(fit_check_warnings(lesson))
        self.assertEqual(warnings, [])
        landscape = painted_fit_failures(fit_check_warnings(load_lesson(self.ABTEST)))
        self.assertEqual(landscape, [])

    def test_loglg_multi_equation_claim_keeps_portrait_line_budget(self):
        path = LESSONS / "STAT" / "STAT-M06-T13-LOGLG.yaml"
        self.assertTrue(path.is_file(), path)
        warnings = painted_fit_failures(fit_check_warnings(_portrait_lesson(load_lesson(path))))
        self.assertEqual(warnings, [])

    def test_mkt20_and_ops07_embedded_equation_cells_fit_portrait(self):
        for name in ("MKT/MKT-20.yaml", "OPS/OPS-07.yaml"):
            path = LESSONS / name
            self.assertTrue(path.is_file(), path)
            lesson = load_lesson(path)
            portrait = painted_fit_failures(fit_check_warnings(_portrait_lesson(lesson)))
            landscape = painted_fit_failures(fit_check_warnings(lesson))
            self.assertEqual(portrait, [], name)
            self.assertEqual(landscape, [], name)

    def test_abtest_portrait_png_closes_before_unlink(self):
        lesson = _portrait_lesson(load_lesson(self.ABTEST))
        beat = next(item for item in lesson["beats"] if item.get("id") == "ledger")
        image = None
        try:
            with capture_landscape_fit_warnings() as warnings:
                image = render_beat(
                    beat, lesson, lesson["beats"].index(beat) + 1, len(lesson["beats"]),
                    "en", _theme(),
                )
            self.assertEqual(image.size, PORTRAIT)
            self.assertEqual(_layout_failures(warnings), [])
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "abtest-ledger.png"
                image.save(dest)
                _close(image)
                image = None
                self.assertTrue(dest.is_file())
                with Image.open(dest) as saved:
                    saved.load()
                    self.assertEqual(saved.size, PORTRAIT)
                dest.unlink()
                self.assertFalse(dest.exists())
        finally:
            _close(image)


class TitleFitHandleHygiene(unittest.TestCase):
    def test_portrait_png_closes_before_unlink(self):
        path = LESSONS / "STAT" / "STAT-M10-T01-COUNT.yaml"
        lesson = _portrait_lesson(load_lesson(path))
        beat = next(item for item in lesson["beats"] if item.get("id") == "define")
        image = None
        try:
            image = render_beat(
                beat, lesson, lesson["beats"].index(beat) + 1, len(lesson["beats"]),
                "en", _theme(),
            )
            self.assertEqual(image.size, PORTRAIT)
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "count-define.png"
                image.save(dest)
                _close(image)
                image = None
                self.assertTrue(dest.is_file())
                with Image.open(dest) as saved:
                    saved.load()
                    self.assertEqual(saved.size, PORTRAIT)
                dest.unlink()
                self.assertFalse(dest.exists())
        finally:
            _close(image)


if __name__ == "__main__":
    unittest.main()
