"""Wrap, measurement, and cache parity for EN / ZH / ZH_HK typography."""

from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides.typography import (
    _BREAK_AFTER,
    _CJK_NO_END,
    _CJK_NO_START,
    _MATH_KEEP,
    _cjk_tokens,
    clear_measure_caches,
    fit_font,
    font_for,
    measure_cache_limits,
    measure_cache_sizes,
    measure_pair,
    mixed_length,
    wrap,
)


def _close(image) -> None:
    closer = getattr(image, "close", None)
    if callable(closer):
        closer()


# Captured from the pre-optimization wrap/measure path. These lines, widths,
# sizes, and PairLayout fields must stay bit-identical.
WRAP_GOLDENS = (
    (
        "The mean is a balance point that stays put when every value shifts.",
        32,
        260,
        False,
        ["The mean is a", "balance point", "that stays put", "when every", "value shifts."],
        [225.953125, 217.765625, 222.90625, 187.0, 194.078125],
    ),
    (
        "平均数是平衡点，每个数值都加上同一个量时，平均数也会跟着移动。",
        32,
        260,
        False,
        ["平均数是平衡点，", "每个数值都加上同", "一个量时，", "平均数也会跟着移", "动。"],
        [256.0, 256.0, 160.0, 256.0, 64.0],
    ),
    (
        "平均數是平衡點，每個數值都加上同一個量時，平均數也會跟著移動。",
        32,
        260,
        False,
        ["平均數是平衡點，", "每個數值都加上同", "一個量時，", "平均數也會跟著移", "動。"],
        [256.0, 256.0, 160.0, 256.0, 64.0],
    ),
    (
        "门店每天卖出 4,000 杯，均值为 365.5 杯。",
        36,
        400,
        True,
        ["门店每天卖", "出4,000 杯，", "均值为 365.5 杯。"],
        [180.0, 230.921875, 315.109375],
    ),
    (
        "門店每天賣出 4,000 杯，均值為 365.5 杯。",
        36,
        400,
        True,
        ["門店每天賣", "出4,000 杯，", "均值為 365.5 杯。"],
        [180.0, 230.921875, 315.109375],
    ),
    (
        "「平均数」是平衡点，对吗？不是——它会跟着极端值移动。",
        28,
        180,
        True,
        ["「平均数」", "是平衡点，", "对吗？", "不是——", "它会跟着极端", "值移动。"],
        [140.0, 140.0, 84.0, 110.0, 168.0, 112.0],
    ),
    (
        "Shop A keeps 12.5% of 1,825 cups (about 228).",
        32,
        260,
        False,
        ["Shop A keeps", "12.5% of 1,825", "cups", "(about 228)."],
        [217.609375, 244.453125, 74.859375, 198.71875],
    ),
    (
        "hello  world   again",
        36,
        400,
        True,
        ["hello world again"],
        [350.71875],
    ),
    (
        "  leading and trailing  ",
        36,
        400,
        True,
        ["leading and trailing"],
        [398.984375],
    ),
)

PAIR_GOLDENS = (
    (
        "The mean is a balance point that stays put when every value shifts.\nMean",
        {
            "size": 32,
            "ssz": 28,
            "p": ["The mean is a", "balance point that", "stays put when", "every value shifts."],
            "s": ["Mean"],
            "p_lh": 35,
            "s_lh": 31,
            "gap": 8,
            "h": 179,
            "w": 334.3125,
            "primary": "The mean is a balance point that stays put when every value shifts.",
            "secondary": "Mean",
            "equation_once": False,
        },
    ),
    (
        "平均数是平衡点，每个数值都加上同一个量时，平均数也会跟着移动。\nMean",
        {
            "size": 32,
            "ssz": 28,
            "p": ["平均数是平衡点，", "每个数值都加上同一个量", "时，平均数也会跟着移", "动。"],
            "s": ["Mean"],
            "primary": "平均数是平衡点，每个数值都加上同一个量时，平均数也会跟着移动。",
            "secondary": "Mean",
            "equation_once": False,
        },
    ),
    (
        "平均數是平衡點，每個數值都加上同一個量時，平均數也會跟著移動。\nMean",
        {
            "size": 32,
            "ssz": 28,
            "p": ["平均數是平衡點，", "每個數值都加上同一個量", "時，平均數也會跟著移", "動。"],
            "s": ["Mean"],
            "p_lh": 39,
            "s_lh": 31,
            "gap": 8,
            "h": 195,
            "w": 352.0,
            "primary": "平均數是平衡點，每個數值都加上同一個量時，平均數也會跟著移動。",
            "secondary": "Mean",
            "equation_once": False,
        },
    ),
    (
        "1,825 / 5 = 365 杯\n1,825 / 5 = 365 cups",
        {
            "primary": "1,825 / 5 = 365 杯",
            "secondary": "",
            "equation_once": True,
            "s": [],
        },
    ),
)


class _DrawCase(unittest.TestCase):
    def setUp(self) -> None:
        clear_measure_caches()
        self.image = Image.new("RGB", (800, 160), "white")
        self.draw = ImageDraw.Draw(self.image)

    def tearDown(self) -> None:
        _close(self.image)
        self.image = None
        clear_measure_caches()

    def wrap_text(self, text: str, size: int, max_w: int, bold: bool = True) -> list[str]:
        return wrap(self.draw, text, font_for(text or "A", size, bold), max_w, bold=bold)


class WrapParity(_DrawCase):
    def test_golden_wrap_lines_and_widths_stay_identical(self):
        for text, size, max_w, bold, lines, widths in WRAP_GOLDENS:
            got = self.wrap_text(text, size, max_w, bold)
            got_w = [mixed_length(self.draw, line, size, bold) for line in got]
            self.assertEqual(got, lines, text)
            self.assertEqual(got_w, widths, text)

    def test_golden_pair_layouts_stay_identical(self):
        keys_skip = {"bold", "role"}
        for text, expected in PAIR_GOLDENS:
            layout = measure_pair(self.draw, text, 360, 160, 36, 24, role="body")
            for key, value in expected.items():
                if key in keys_skip:
                    continue
                self.assertEqual(layout[key], value, f"{text!r} {key}")

    def test_en_zh_zh_hk_fit_font_sizes_are_stable(self):
        samples = (
            ("The mean stays put when every value shifts by the same amount.", 28),
            ("平均数在每个数值加上同一个量时也会移动同样的距离。", 28),
            ("平均數在每個數值加上同一個量時也會移動同樣的距離。", 28),
        )
        for text, floor in samples:
            first = fit_font(self.draw, text, 40, 280, bold=True, min_size=floor, max_lines=3)
            clear_measure_caches()
            second = fit_font(self.draw, text, 40, 280, bold=True, min_size=floor, max_lines=3)
            self.assertEqual(int(first.size), int(second.size), text)
            self.assertEqual(
                self.wrap_text(text, int(first.size), 280, True),
                wrap(self.draw, text, second, 280, bold=True),
            )


class KinsokuAndTokens(_DrawCase):
    def test_punctuation_sets_are_frozen(self):
        self.assertIsInstance(_CJK_NO_START, frozenset)
        self.assertIsInstance(_CJK_NO_END, frozenset)
        self.assertIsInstance(_BREAK_AFTER, frozenset)
        self.assertIsInstance(_MATH_KEEP, frozenset)

    def test_closing_punctuation_does_not_start_a_line(self):
        lines = self.wrap_text("「平均数」是平衡点，对吗？不是——它会跟着极端值移动。", 28, 180, True)
        self.assertGreater(len(lines), 1, lines)
        for line in lines:
            self.assertFalse(line[:1] in _CJK_NO_START, lines)
        for left, right in zip(lines, lines[1:]):
            self.assertFalse(left[-1:] in _CJK_NO_END, lines)
            self.assertTrue(right)

    def test_hk_opening_brackets_stay_with_the_following_word(self):
        lines = self.wrap_text("「平均數」是平衡點，對嗎？不是——它會跟著極端值移動。", 28, 180, True)
        joined = "".join(lines)
        self.assertIn("「平均數」", joined)
        self.assertFalse(any(line.endswith("「") for line in lines), lines)
        self.assertFalse(any(line.startswith("」") for line in lines), lines)

    def test_compounds_and_numeric_units_stay_one_token(self):
        self.assertIn("门店", _cjk_tokens("先从门店开始"))
        self.assertIn("門店", _cjk_tokens("先從門店開始"))
        self.assertIn("相关系数", _cjk_tokens("相关系数没有单位"))
        tokens = _cjk_tokens("均值为 365.5 杯")
        self.assertTrue(any("365.5" in tok for tok in tokens), tokens)
        glued = _cjk_tokens("均值为365.5杯")
        self.assertTrue(any(tok.endswith("杯") and "365.5" in tok for tok in glued), glued)

    def test_mixed_latin_numbers_do_not_split_inside_a_figure(self):
        lines = self.wrap_text("Shop A keeps 12.5% of 1,825 cups (about 228).", 28, 200, False)
        blob = " | ".join(lines)
        self.assertIn("12.5%", blob)
        self.assertIn("1,825", blob)
        self.assertFalse(any(line.endswith("12.") or line.startswith("5%") for line in lines), lines)
        self.assertFalse(any(line.endswith("1,") or line.startswith("825") for line in lines), lines)


class CacheSafety(_DrawCase):
    def test_repeat_measure_and_wrap_match_uncached(self):
        text = "门店每天卖出 4,000 杯，Shop A keeps 12.5% of sales."
        first_w = mixed_length(self.draw, text, 32, True)
        first_lines = self.wrap_text(text, 32, 280, True)
        second_w = mixed_length(self.draw, text, 32, True)
        second_lines = self.wrap_text(text, 32, 280, True)
        clear_measure_caches()
        third_w = mixed_length(self.draw, text, 32, True)
        third_lines = self.wrap_text(text, 32, 280, True)
        self.assertEqual(first_w, second_w)
        self.assertEqual(first_w, third_w)
        self.assertEqual(first_lines, second_lines)
        self.assertEqual(first_lines, third_lines)

    def test_wrap_cache_returns_a_copy(self):
        text = "The mean of 4,000 cups"
        lines = self.wrap_text(text, 28, 180, True)
        original = list(lines)
        lines.append("mutated")
        again = self.wrap_text(text, 28, 180, True)
        self.assertNotIn("mutated", again)
        self.assertEqual(again, original)
        self.assertEqual(again, ["The mean", "of 4,000", "cups"])

    def test_caches_stay_bounded(self):
        limits = measure_cache_limits()
        for i in range(limits["wrap"] + 40):
            text = f"Sample line {i} 平均数 {i} 平均數"
            mixed_length(self.draw, text, 24 + (i % 5) * 2, bool(i % 2))
            self.wrap_text(text, 28, 220, True)
        sizes = measure_cache_sizes()
        for name, limit in limits.items():
            self.assertLessEqual(sizes[name], limit, (name, sizes[name], limit))

    def test_size_and_bold_are_part_of_the_measure_key(self):
        text = "平均数 Mean 12.5%"
        regular = mixed_length(self.draw, text, 28, False)
        bold = mixed_length(self.draw, text, 28, True)
        larger = mixed_length(self.draw, text, 36, False)
        self.assertNotEqual(regular, larger)
        self.assertGreater(larger, regular)
        self.assertGreater(bold, 0.0)
        self.assertEqual(mixed_length(self.draw, text, 28, False), regular)
        self.assertEqual(mixed_length(self.draw, text, 28, True), bold)

    def test_windows_safe_temp_image_closes_before_unlink(self):
        import tempfile

        layout = measure_pair(self.draw, "均值\nMean", 400, 120, 32, 24, role="claim")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wrap.png"
            self.image.save(path)
            _close(self.image)
            self.image = None
            self.assertTrue(path.is_file())
            path.unlink()
            self.assertFalse(path.exists())
        self.assertEqual(layout["secondary"], "Mean")


class MicroBenchmark(_DrawCase):
    def test_repeatable_wrap_measure_workload(self):
        samples = (
            "The mean is a balance point that stays put when every value shifts by the same amount.",
            "平均数是平衡点，每个数值都加上同一个量时，平均数也会跟着移动同样的距离。",
            "平均數是平衡點，每個數值都加上同一個量時，平均數也會跟著移動同樣的距離。",
            "门店每天卖出 4,000 杯，均值为 365.5 杯，Shop A keeps 12.5% of sales.",
            "「平均数」是平衡点，对吗？不是——它会跟着极端值移动。",
        )

        def workload() -> None:
            for text in samples:
                for size in (28, 32, 36):
                    mixed_length(self.draw, text, size, True)
                    wrap(self.draw, text, font_for(text, size, True), 420, bold=True)
                fit_font(self.draw, text, 40, 420, bold=True, min_size=24, max_lines=3)
                measure_pair(self.draw, text + "\nMean of the shop sales", 420, 180, 36, 24, role="body")

        for text in samples:
            mixed_length(self.draw, text, 32, True)
        clear_measure_caches()
        t0 = time.perf_counter()
        workload()
        cold = time.perf_counter() - t0
        t1 = time.perf_counter()
        workload()
        warm = time.perf_counter() - t1
        self.assertGreater(cold, 0.0)
        self.assertGreater(warm, 0.0)
        # Printed so a local or CI run can copy the numbers; not a speed gate.
        print(f"typography_wrap_bench cold_s={cold:.4f} warm_s={warm:.4f}")


if __name__ == "__main__":
    unittest.main()
