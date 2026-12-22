"""Shared bilingual pair measure/paint: equation-once, baseline, and wrap."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides.typography import (
    _mixed_face,
    _split_pair,
    draw_mixed,
    field2,
    font_for,
    latin_baseline_dy,
    measure_pair,
    paint_pair,
    wrap,
)
from slides.fit import capture_landscape_fit_warnings


def _close(image) -> None:
    closer = getattr(image, "close", None)
    if callable(closer):
        closer()


class _MetricsFont:
    """Tiny stand-in whose ascent is independent of the installed faces."""

    def __init__(self, ascent: int, descent: int = 8) -> None:
        self._ascent = ascent
        self._descent = descent

    def getmetrics(self) -> tuple[int, int]:
        return self._ascent, self._descent


def _ink_box(image: Image.Image, fill_max: int = 240) -> tuple[int, int, int, int] | None:
    pix = image.load()
    width, height = image.size
    xs: list[int] = []
    ys: list[int] = []
    for y in range(height):
        for x in range(width):
            if pix[x, y][0] < fill_max:
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


class EquationOnce(unittest.TestCase):
    def test_zh_en_shared_equation_prints_once(self):
        pair = field2(
            {
                "formula_zh": "1,400 / 4 = 350 杯",
                "formula_en": "1,400 / 4 = 350 cups",
            },
            "formula",
            "zh",
            "en",
        )
        self.assertEqual(pair, "1,400 / 4 = 350 杯")
        primary, secondary = _split_pair("1,400 / 4 = 350 杯\n1,400 / 4 = 350 cups")
        self.assertEqual(primary, "1,400 / 4 = 350 杯")
        self.assertEqual(secondary, "")

    def test_hk_en_shared_equation_prints_once(self):
        pair = field2(
            {
                "formula_zh_hk": "1,825 / 5 = 365 杯",
                "formula_en": "1,825 / 5 = 365 cups",
            },
            "formula",
            "zh_hk",
            "en",
        )
        self.assertEqual(pair, "1,825 / 5 = 365 杯")
        primary, secondary = _split_pair("1,825 / 5 = 365 杯\n1,825 / 5 = 365 cups")
        self.assertEqual(primary, "1,825 / 5 = 365 杯")
        self.assertEqual(secondary, "")

    def test_measure_pair_drops_repeated_equation_line(self):
        image = Image.new("RGB", (640, 200), "white")
        try:
            draw = ImageDraw.Draw(image)
            layout = measure_pair(
                draw,
                "1,825 / 5 = 365 杯\n1,825 / 5 = 365 cups",
                560,
                180,
                36,
                24,
                role="body",
            )
            self.assertTrue(layout["equation_once"])
            self.assertEqual(layout["secondary"], "")
            self.assertEqual(layout["s"], [])
            paint_pair(draw, (20, 20, 620, 180), layout, (20, 20, 20), (80, 80, 80))
        finally:
            _close(image)

    def test_translated_words_stay_bilingual(self):
        primary, secondary = _split_pair("平均数\nMean")
        self.assertEqual((primary, secondary), ("平均数", "Mean"))


class LatinOnCjkBaseline(unittest.TestCase):
    def test_latin_shift_matches_cjk_ascent_delta(self):
        size = 40
        font, dy = _mixed_face("3", size, True, True, True, False)
        cjk_font, cjk_dy = _mixed_face("均", size, True, True, True, False)
        expected = max(0.0, float(cjk_font.getmetrics()[0] - font.getmetrics()[0]))
        self.assertGreaterEqual(dy, 0.0)
        self.assertEqual(cjk_dy, 0.0)
        self.assertEqual(dy, latin_baseline_dy("3", size, True, True, True, False))
        self.assertAlmostEqual(dy, expected, places=5)

    def test_positive_shift_from_distinct_fake_ascents(self):
        latin = _MetricsFont(36)
        cjk = _MetricsFont(48)
        with mock.patch("slides.typography._cjk_face_has", return_value=False), mock.patch(
            "slides.typography._latin_k", return_value=1.0
        ), mock.patch("slides.typography.font_for_char", return_value=latin), mock.patch(
            "slides.typography._font", return_value=cjk
        ):
            font, dy = _mixed_face("3", 40, True, True, True, False)
            self.assertIs(font, latin)
            self.assertEqual(dy, 12.0)
            self.assertEqual(latin_baseline_dy("3", 40, True, True, True, False), 12.0)

        taller_latin = _MetricsFont(52)
        with mock.patch("slides.typography._cjk_face_has", return_value=False), mock.patch(
            "slides.typography._latin_k", return_value=1.0
        ), mock.patch("slides.typography.font_for_char", return_value=taller_latin), mock.patch(
            "slides.typography._font", return_value=cjk
        ):
            _font_used, dy = _mixed_face("3", 40, True, True, True, False)
            self.assertEqual(dy, 0.0)

    def test_painted_latin_sits_on_the_cjk_baseline(self):
        image = Image.new("RGB", (360, 90), "white")
        cjk = Image.new("RGB", (120, 90), "white")
        latin = Image.new("RGB", (120, 90), "white")
        try:
            draw = ImageDraw.Draw(image)
            draw_mixed(draw, (12, 18), "均A3", 40, (0, 0, 0), True)
            ImageDraw.Draw(cjk).text((10, 18), "均", font=font_for("均", 40, True), fill=(0, 0, 0))
            latin_font, dy = _mixed_face("A", 40, True, True, True, False)
            ImageDraw.Draw(latin).text((10, 18 + dy), "A", font=latin_font, fill=(0, 0, 0))
            mixed_box = _ink_box(image)
            cjk_box = _ink_box(cjk)
            latin_box = _ink_box(latin)
            self.assertIsNotNone(mixed_box)
            self.assertIsNotNone(cjk_box)
            self.assertIsNotNone(latin_box)
            assert mixed_box and cjk_box and latin_box
            # Latin on a CJK line is shifted down onto the CJK baseline, so its
            # ink top sits below the ideograph top instead of floating there.
            self.assertGreater(latin_box[1], cjk_box[1])
            self.assertLessEqual(abs(mixed_box[3] - cjk_box[3]), 2)
        finally:
            _close(image)
            _close(cjk)
            _close(latin)


class WrapGuards(unittest.TestCase):
    def _wrap(self, text: str, size: int, max_w: int, bold: bool = True) -> list[str]:
        image = Image.new("RGB", (800, 120), "white")
        try:
            draw = ImageDraw.Draw(image)
            return wrap(draw, text, font_for(text, size, bold), max_w, bold=bold)
        finally:
            _close(image)

    def test_short_equation_does_not_split_mid_formula(self):
        lines = self._wrap("1,400 / 4 = 350 cups", 32, 180)
        self.assertEqual(lines, ["1,400 / 4 = 350 cups"])
        zh_lines = self._wrap("平方之和 = 10,900", 32, 160)
        self.assertEqual(zh_lines, ["平方之和 = 10,900"])
        hk_lines = self._wrap("每天平均 = 365 杯", 28, 140)
        self.assertEqual(hk_lines, ["每天平均 = 365 杯"])

    def test_wrap_does_not_start_a_line_with_a_bare_number(self):
        latin = self._wrap("The mean of 4,000 cups", 28, 220, bold=False)
        self.assertFalse(any(line[:1].isdigit() for line in latin[1:]), latin)
        self.assertTrue(any("4,000" in line for line in latin), latin)
        cjk = self._wrap("样本量是 12", 28, 80, bold=True)
        self.assertFalse(any(line.strip()[:1].isdigit() for line in cjk[1:]), cjk)
        mixed = self._wrap("平均数是 4,000 杯", 28, 160, bold=True)
        self.assertFalse(any(line.strip()[:1].isdigit() for line in mixed[1:]), mixed)


class PairRoleTracking(unittest.TestCase):
    def test_measure_pair_records_secondary_role(self):
        image = Image.new("RGB", (400, 160), "white")
        try:
            draw = ImageDraw.Draw(image)
            with capture_landscape_fit_warnings() as warnings:
                layout = measure_pair(
                    draw, "平均数\nMean", 360, 140, 36, 24, role="body",
                )
            self.assertEqual(layout["role"], "body")
            self.assertEqual(layout["secondary"], "Mean")
            self.assertFalse(any("below readable floor" in row for row in warnings), warnings)
        finally:
            _close(image)


class WindowsSafeTempPaint(unittest.TestCase):
    def test_painted_pair_png_closes_before_unlink(self):
        image = Image.new("RGB", (480, 160), "white")
        path = None
        try:
            draw = ImageDraw.Draw(image)
            layout = measure_pair(draw, "均值\nMean", 400, 120, 32, 24, role="claim")
            paint_pair(draw, (16, 16, 464, 144), layout, (10, 10, 10), (90, 70, 20))
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "pair.png"
                image.save(path)
                _close(image)
                image = None
                self.assertTrue(path.is_file())
                path.unlink()
                self.assertFalse(path.exists())
        finally:
            _close(image)


if __name__ == "__main__":
    unittest.main()
