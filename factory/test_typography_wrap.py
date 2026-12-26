"""Wrap, measurement, and cache parity for EN / ZH / ZH_HK typography."""

from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

import slides.typography as typography
from glyphs import is_cjk, sanitize
from slides.typography import (
    _BREAK_AFTER,
    _CJK_NO_END,
    _CJK_NO_START,
    _MATH_KEEP,
    _cjk_pieces,
    _cjk_tokens,
    _clusters,
    _equation_line,
    _equation_piece,
    _join_wrap_token,
    _match_cjk_digit,
    _mixed_face,
    _one_line,
    _runs,
    _starts_with_number,
    clear_measure_caches,
    fit_font,
    font_for,
    font_for_char,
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


SAMPLES = (
    "The mean is a balance point that stays put when every value shifts.",
    "平均数是平衡点，每个数值都加上同一个量时，平均数也会跟着移动。",
    "平均數是平衡點，每個數值都加上同一個量時，平均數也會跟著移動。",
    "门店每天卖出 4,000 杯，均值为 365.5 杯。",
    "門店每天賣出 4,000 杯，均值為 365.5 杯。",
    "「平均数」是平衡点，对吗？不是——它会跟着极端值移动。",
    "「平均數」是平衡點，對嗎？不是——它會跟著極端值移動。",
    "Shop A keeps 12.5% of 1,825 cups (about 228).",
    "hello  world   again",
    "  leading and trailing  ",
    "The mean of 4,000 cups",
    "样本量是 12",
    "平均数是 4,000 杯",
    "先从门店开始给每个杯数一个标签",
    "相关系数没有单位，协方差看同向。",
)

PAIR_SAMPLES = (
    "The mean is a balance point that stays put when every value shifts.\nMean",
    "平均数是平衡点，每个数值都加上同一个量时，平均数也会跟着移动。\nMean",
    "平均數是平衡點，每個數值都加上同一個量時，平均數也會跟著移動。\nMean",
    "门店每天卖出 4,000 杯，均值为 365.5 杯。\nShop A sold 4,000 cups.",
    "1,825 / 5 = 365 杯\n1,825 / 5 = 365 cups",
    "「平均数」是平衡点，对吗？\nIs the mean a balance point?",
)


def reference_mixed_length(draw, text: str, size: int, bold: bool = False) -> float:
    """Pre-optimization mixed_length: uncached per-cluster textlength."""
    width = 0.0
    text = _one_line(text)
    line_cjk = any(is_cjk(c) for c in text)
    for piece, piece_cjk in _cjk_pieces(text):
        eq = _equation_piece(piece)
        for kind, chunk in _runs(piece):
            sub = max(10, int(size * 0.62)) if kind == "sub" else size
            for cl in _clusters(chunk):
                shown = _match_cjk_digit(cl, text)
                if kind == "sub":
                    font = font_for_char(shown[0], sub, bold)
                else:
                    font, _ = _mixed_face(shown, size, bold, line_cjk, piece_cjk, eq)
                width += draw.textlength(shown, font=font)
    return width


def reference_wrap(draw, text: str, font, max_w: int, bold: bool = False) -> list[str]:
    """Pre-optimization wrap: same breaks, no single-line fast-path or wrap cache."""
    text = sanitize(text or "")
    if not text:
        return []
    if "\n" in text:
        lines: list[str] = []
        for part in text.split("\n"):
            lines.extend(reference_wrap(draw, part, font, max_w, bold=bold) or ([part] if part else []))
        return lines
    size = int(getattr(font, "size", 32) or 32)
    if _equation_line(text):
        return [text]
    if any(is_cjk(ch) for ch in text):
        lines = _reference_wrap_tokens(draw, _cjk_tokens(text), size, max_w, bold) or [text]
    else:
        words = text.split()
        lines, cur = [], ""
        for word in words:
            trial = word if not cur else cur + " " + word
            if cur and reference_mixed_length(draw, trial, size, bold) > max_w:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        if cur:
            lines.append(cur)
        lines = lines or [text]
    return _reference_keep_number(draw, lines, size, max_w, bold) or [text]


def _reference_wrap_tokens(draw, tokens: list[str], size: int, max_w: int, bold: bool) -> list[str]:
    lines: list[str] = []
    cur: list[str] = []
    for tok in tokens:
        trial = "".join(cur + [tok])
        if cur and reference_mixed_length(draw, trial.rstrip(), size, bold) > max_w:
            cut = len(cur)
            floor = max(1, int(len(cur) * 0.55))
            for k in range(len(cur) - 1, floor - 1, -1):
                if cur[k - 1][-1:] in _BREAK_AFTER or cur[k - 1][-1:].isspace():
                    cut = k
                    break
            lines.append("".join(cur[:cut]).strip())
            cur = cur[cut:] + [tok]
            while len(cur) > 1 and reference_mixed_length(draw, "".join(cur).rstrip(), size, bold) > max_w:
                lines.append("".join(cur[:-1]).strip())
                cur = cur[-1:]
        else:
            cur.append(tok)
    if cur:
        lines.append("".join(cur).strip())
    return [ln for ln in lines if ln]


def _reference_keep_number(draw, lines: list[str], size: int, max_w: int, bold: bool) -> list[str]:
    if len(lines) < 2:
        return lines
    out = [lines[0]]
    for line in lines[1:]:
        prev = out[-1]
        if prev and _starts_with_number(line):
            if any(is_cjk(ch) for ch in prev):
                tokens = _cjk_tokens(prev)
                lead = "".join(tokens[:-1]).strip() if len(tokens) >= 2 else ""
                moved = tokens[-1] if tokens else ""
            else:
                words = prev.split()
                lead = " ".join(words[:-1]).strip() if len(words) >= 2 else ""
                moved = words[-1] if words else ""
            joined = _join_wrap_token(moved, line).strip()
            if lead and joined and reference_mixed_length(draw, joined, size, bold) <= max_w:
                out[-1] = lead
                out.append(joined)
                continue
        out.append(line)
    return [ln for ln in out if ln]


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
    def test_mixed_length_matches_uncached_reference(self):
        for text in SAMPLES:
            for size, bold in ((28, True), (32, False), (36, True)):
                got = mixed_length(self.draw, text, size, bold)
                expected = reference_mixed_length(self.draw, text, size, bold)
                self.assertEqual(got, expected, text)

    def test_wrap_matches_pre_optimization_breaks(self):
        for text in SAMPLES:
            for size, max_w, bold in ((28, 180, True), (32, 260, False), (36, 400, True)):
                font = font_for(text or "A", size, bold)
                got = wrap(self.draw, text, font, max_w, bold=bold)
                expected = reference_wrap(self.draw, text, font, max_w, bold=bold)
                self.assertEqual(got, expected, f"{text!r} size={size} max_w={max_w}")
                for line in got:
                    self.assertEqual(
                        mixed_length(self.draw, line, size, bold),
                        reference_mixed_length(self.draw, line, size, bold),
                        line,
                    )

    def test_pair_layout_matches_reference_measure_path(self):
        fields = (
            "size",
            "ssz",
            "p",
            "s",
            "p_lh",
            "s_lh",
            "gap",
            "h",
            "w",
            "bold",
            "primary",
            "secondary",
            "equation_once",
        )
        for text in PAIR_SAMPLES:
            with patch.object(typography, "mixed_length", reference_mixed_length), patch.object(
                typography, "wrap", reference_wrap
            ):
                expected = measure_pair(self.draw, text, 360, 160, 36, 24, role="body")
            clear_measure_caches()
            got = measure_pair(self.draw, text, 360, 160, 36, 24, role="body")
            for key in fields:
                self.assertEqual(got[key], expected[key], f"{text!r} {key}")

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


class EmbeddedEquationWrap(_DrawCase):
    STANDALONE = (
        "1,400 / 4 = 350 cups",
        "1,400 / 4 = 350 杯",
        "平方之和 = 10,900",
        "每天平均 = 365 杯",
        "Bonferroni: 0.05 / 10 = 0.005",
        "Sum of squares = 10,900",
        "n = 1",
        "p = 0.035",
        "FWER = 1 − (1 − α)^k",
        "CI = [19.04%, 20.56%]",
        "n=(Z* σ / E)^2",
        "准时送达|过关=0.90",
    )
    PROSE = (
        "Ten headlines, one raw p = 0.035",
        "240 points; HK$1 = 1 point",
        "Order at t=0: P1, Q1, P2, Q2, P3",
        "19; mean ≈ 3.17",
        "20; mean ≈ 3.33",
        "p = 0.035 真係贏家咩？",
        "Shop A, n = 400",
    )

    def test_standalone_equations_stay_classified_and_unbroken(self):
        for text in self.STANDALONE:
            with self.subTest(text=text):
                self.assertTrue(_equation_line(text), text)
                lines = self.wrap_text(text, 32, 160, True)
                self.assertEqual(lines, [text], lines)

    def test_prose_with_embedded_equation_is_not_a_standalone_formula(self):
        for text in self.PROSE:
            with self.subTest(text=text):
                self.assertFalse(_equation_line(text), text)

    def test_prose_title_wraps_around_the_embedded_equation(self):
        title = "Ten headlines, one raw p = 0.035"
        lines = self.wrap_text(title, 52, 880, True)
        self.assertGreater(len(lines), 1, lines)
        self.assertEqual(" ".join(lines), title)
        self.assertTrue(any(line.endswith("p = 0.035") or line == "p = 0.035" for line in lines), lines)
        self.assertFalse(any(line.startswith("=") for line in lines), lines)
        for line in lines:
            self.assertLessEqual(mixed_length(self.draw, line, 52, True), 880, line)

    def test_prose_table_cells_wrap_at_word_boundaries(self):
        cell = "240 points; HK$1 = 1 point"
        wide = self.wrap_text(cell, 36, 320, True)
        self.assertEqual(wide, ["240 points;", "HK$1 = 1 point"], wide)
        narrow = self.wrap_text(cell, 36, 220, True)
        self.assertGreater(len(narrow), 1, narrow)
        self.assertEqual(" ".join(narrow), cell)
        for line in narrow:
            self.assertLessEqual(mixed_length(self.draw, line, 36, True), 220, line)
        claim = self.wrap_text("19; mean ≈ 3.17", 36, 280, True)
        self.assertEqual(claim, ["19;", "mean ≈ 3.17"], claim)
        footer = self.wrap_text("Order at t=0: P1, Q1, P2, Q2, P3", 22, 280, True)
        self.assertGreater(len(footer), 1, footer)
        self.assertEqual(" ".join(footer), "Order at t=0: P1, Q1, P2, Q2, P3")
        for line in footer:
            self.assertLessEqual(mixed_length(self.draw, line, 22, True), 280, line)

    def test_cjk_question_title_keeps_space_before_wrapped_clause(self):
        title = "p = 0.035 真係贏家咩？"
        fitted = self.wrap_text(title, 52, 880, True)
        self.assertEqual(fitted, [title], fitted)
        wrapped = self.wrap_text(title, 52, 400, True)
        self.assertGreater(len(wrapped), 1, wrapped)
        self.assertEqual("".join(wrapped).replace(" ", ""), title.replace(" ", ""))
        self.assertTrue(wrapped[0].startswith("p = 0.035"), wrapped)
        self.assertFalse(any("0.035真" in line for line in wrapped), wrapped)

    def test_windows_safe_embedded_equation_png_closes_before_unlink(self):
        import tempfile

        lines = self.wrap_text("Ten headlines, one raw p = 0.035", 52, 880, True)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "embedded-eq.png"
            self.image.save(path)
            _close(self.image)
            self.image = None
            self.assertTrue(path.is_file())
            path.unlink()
            self.assertFalse(path.exists())
        self.assertGreater(len(lines), 1, lines)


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


class Batch3CacheAndFitSinkTests(_DrawCase):
    def test_font_override_and_theme_fonts_avoid_stale_measure_caches(self) -> None:
        import os

        from slides import canvas

        latin_reg = typography.active_font_latin()
        latin_bold = typography.active_font_latin_bold()
        alt_font = latin_bold if str(latin_bold) != str(latin_reg) else ""
        if not alt_font:
            self.skipTest("distinct latin regular/bold fonts not available")

        sample = "Marginal benefit equals marginal cost."
        clear_measure_caches()
        env_clean = {k: v for k, v in os.environ.items() if k != "VF_FONT_LATIN"}
        with patch.dict(os.environ, env_clean, clear=True):
            mixed_length(self.draw, sample, 32, False)
            wrap(self.draw, sample, font_for(sample, 32, False), 300, bold=False)
            before = measure_cache_sizes()
            self.assertGreaterEqual(before["mixed_length"], 1)
            self.assertEqual(before["wrap"], 1)

            with patch.dict(os.environ, {"VF_FONT_LATIN": str(alt_font)}):
                mixed_length(self.draw, sample, 32, False)
                wrap(self.draw, sample, font_for(sample, 32, False), 300, bold=False)
                after_env = measure_cache_sizes()
            self.assertEqual(after_env["mixed_length"], before["mixed_length"] * 2)
            self.assertEqual(after_env["wrap"], 2)

            clear_measure_caches()
            mixed_length(self.draw, sample, 32, False)
            wrap(self.draw, sample, font_for(sample, 32, False), 300, bold=False)
            before_theme = measure_cache_sizes()
            self.assertGreaterEqual(before_theme["mixed_length"], 1)
            self.assertEqual(before_theme["wrap"], 1)
            with (
                patch.object(
                    canvas,
                    "_resolve_theme_font_overrides",
                    return_value=({"VF_FONT_LATIN": str(alt_font)}, []),
                ),
                canvas.use_theme_fonts({"id": "alt", "body_font": str(alt_font)}),
            ):
                mixed_length(self.draw, sample, 32, False)
                wrap(self.draw, sample, font_for(sample, 32, False), 300, bold=False)
                after_theme = measure_cache_sizes()
            self.assertEqual(after_theme["mixed_length"], before_theme["mixed_length"] * 2)
            self.assertEqual(after_theme["wrap"], 2)

    def test_capture_landscape_fit_warnings_nested_cleanup(self) -> None:
        from slides import fit

        with fit.capture_landscape_fit_warnings() as outer:
            fit._append_fit_warning("outer-1")
            with fit.capture_landscape_fit_warnings() as inner:
                fit._append_fit_warning("inner-1")
            fit._append_fit_warning("outer-2")
        self.assertEqual(inner, ["inner-1"])
        self.assertEqual(outer, ["outer-1", "outer-2"])
        self.assertIsNone(fit._FIT_SINK.get())
        with fit._FIT_LOCK:
            self.assertEqual(fit._FIT_SINK_STACK, [])


if __name__ == "__main__":
    unittest.main()
