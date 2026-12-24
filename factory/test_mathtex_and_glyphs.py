#!/usr/bin/env python3
"""Glyph cmap coverage QA and mathtex cache / handle hygiene."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

FACTORY = Path(__file__).resolve().parent
ROOT = FACTORY.parent
sys.path.insert(0, str(FACTORY))

import glyphs  # noqa: E402
import mathtex  # noqa: E402
from paths import bundled_cjk, bundled_latin, cjk_regular, latin_regular  # noqa: E402
from validate import load_lesson  # noqa: E402

MEAN = ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml"
EQUATION = ROOT / "lessons" / "ACC" / "ACC-M01-EQ.yaml"

EN_SAMPLE = "What is the mean? Assets = Liabilities + Equity"
ZH_SAMPLE = "什么是平均数？激励，沉没。"
ZH_HK_SAMPLE = "咩係平均數？假設你管緊四間咖啡店。"
CANTONESE_SAMPLE = "嘅咗喺冇啲嚟畀睇吓噉咩唔係嘢"
MATH_SAMPLE = "×÷≤≥∑∫√παβ≈≠∞±"
MISSING_SAMPLE = "Hold \U0001F4A1 the total"


def _closed(image: Image.Image) -> bool:
    try:
        image.load()
    except ValueError:
        return True
    return False


class GlyphCoverageTests(unittest.TestCase):
    def setUp(self) -> None:
        glyphs._cmap_codepoints.cache_clear()
        self.latin = latin_regular() or bundled_latin()
        self.cjk = cjk_regular() or bundled_cjk()
        self.assertTrue(self.latin)
        self.assertTrue(self.cjk)

    def test_existing_exports_stay_available(self) -> None:
        for name in (
            "is_cjk",
            "face_paths",
            "paints",
            "font_path_for_char",
            "char_ok",
            "sanitize",
            "missing_chars",
            "on_screen_strings",
            "scan_lesson",
            "SAFE_AFTER_SANITIZE",
            "ON_SCREEN_STEMS",
        ):
            self.assertTrue(hasattr(glyphs, name), name)

    def test_english_latin_font_covers_ascii(self) -> None:
        self.assertEqual(glyphs.find_missing_glyphs(EN_SAMPLE, self.latin), [])

    def test_simplified_chinese_needs_cjk_face(self) -> None:
        latin_missing = glyphs.find_missing_glyphs(ZH_SAMPLE, self.latin)
        self.assertTrue(latin_missing)
        self.assertIn("平", latin_missing)
        self.assertEqual(glyphs.find_missing_glyphs(ZH_SAMPLE, self.cjk), [])
        self.assertEqual(glyphs.stack_missing_glyphs(ZH_SAMPLE), [])

    def test_traditional_and_cantonese_coverage(self) -> None:
        self.assertTrue(glyphs.find_missing_glyphs(ZH_HK_SAMPLE, self.latin))
        self.assertEqual(glyphs.find_missing_glyphs(ZH_HK_SAMPLE, self.cjk), [])
        self.assertEqual(glyphs.find_missing_glyphs(CANTONESE_SAMPLE, self.cjk), [])
        self.assertEqual(glyphs.stack_missing_glyphs(ZH_HK_SAMPLE + CANTONESE_SAMPLE), [])

    def test_math_symbols_live_on_the_latin_face(self) -> None:
        self.assertEqual(glyphs.find_missing_glyphs(MATH_SAMPLE, self.latin), [])
        cjk_missing = glyphs.find_missing_glyphs(MATH_SAMPLE, self.cjk)
        self.assertTrue(cjk_missing)
        self.assertEqual(glyphs.stack_missing_glyphs(MATH_SAMPLE), [])

    def test_synthetic_missing_glyph_is_reported_once(self) -> None:
        missing = glyphs.find_missing_glyphs(MISSING_SAMPLE, self.latin)
        self.assertEqual(missing, ["\U0001F4A1"])
        stacked = glyphs.stack_missing_glyphs(MISSING_SAMPLE)
        self.assertEqual(stacked, ["\U0001F4A1"])
        again = glyphs.find_missing_glyphs("💡 and 💡", self.latin)
        self.assertEqual(again, ["💡"])

    def test_unreadable_font_reports_every_unique_character(self) -> None:
        missing = glyphs.find_missing_glyphs("AbA", str(ROOT / "fonts" / "no-such-font.ttf"))
        self.assertEqual(missing, ["A", "b"])

    def test_whitespace_and_empty_text_are_ignored(self) -> None:
        self.assertEqual(glyphs.find_missing_glyphs("  \n\t", self.latin), [])
        self.assertEqual(glyphs.find_missing_glyphs("", self.latin), [])
        self.assertEqual(glyphs.stack_missing_glyphs(""), [])

    def test_cmap_fallback_matches_fonttools_on_bundled_fonts(self) -> None:
        for path in (self.latin, self.cjk, bundled_latin(), bundled_cjk()):
            if not path:
                continue
            tables = glyphs._cmap_from_tables(path)
            tools = glyphs._cmap_from_fonttools(path)
            self.assertIsNotNone(tables, path)
            if tools is not None:
                self.assertEqual(tables, tools, path)

    def test_cmap_reader_works_when_fonttools_is_absent(self) -> None:
        glyphs._cmap_codepoints.cache_clear()
        with patch.object(glyphs, "_cmap_from_fonttools", return_value=None):
            glyphs._cmap_codepoints.cache_clear()
            self.assertEqual(glyphs.find_missing_glyphs("Mean", self.latin), [])
            self.assertIn("平", glyphs.find_missing_glyphs("平均", self.latin))
            self.assertEqual(glyphs.find_missing_glyphs("平均", self.cjk), [])

    def test_representative_lessons_cover_slide_and_caption_text(self) -> None:
        for path in (MEAN, EQUATION):
            lesson = load_lesson(path)
            self.assertEqual(glyphs.scan_lesson(lesson), [], path.name)
            self.assertEqual(glyphs.check_lesson_glyphs(lesson), [], path.name)
            captions = glyphs.caption_strings(lesson)
            self.assertTrue(any(loc.endswith("caption_en") or ".caption_en" in loc for loc, _ in captions), captions[:4])
            self.assertTrue(any("caption_zh_hk" in loc for loc, _ in captions), captions[:8])

    def test_check_lesson_glyphs_flags_caption_and_slide_gaps(self) -> None:
        lesson = {
            "id": "GLYPH-GAP",
            "title_en": "Mean",
            "title_zh": "平均数",
            "title_zh_hk": "平均數",
            "beats": [{
                "id": "hook",
                "visual": "title_card",
                "seconds": 8,
                "title_en": "Hold \U0001F4A1",
                "title_zh": "留下💡",
                "title_zh_hk": "留低💡",
                "en": "Spoken 💡 caption.",
                "zh": "旁白💡。",
                "zh_hk": "旁白💡。",
            }],
        }
        errors = glyphs.check_lesson_glyphs(lesson)
        joined = "\n".join(errors)
        self.assertTrue(any("title_en" in row for row in errors), errors)
        self.assertTrue(any("caption_en" in row for row in errors), errors)
        self.assertTrue(any("caption_zh" in row for row in errors), errors)
        self.assertTrue(any("caption_zh_hk" in row for row in errors), errors)
        self.assertIn("U+1F4A1", joined)

    def test_cli_reports_text_and_lesson_coverage(self) -> None:
        script = FACTORY / "glyphs.py"
        ok = subprocess.run(
            [sys.executable, str(script), "--text", EN_SAMPLE, "--font", self.latin, "--quiet"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        bad = subprocess.run(
            [sys.executable, str(script), "--text", MISSING_SAMPLE, "--quiet"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
        self.assertIn("U+1F4A1", bad.stdout)
        lesson = subprocess.run(
            [sys.executable, str(script), str(MEAN), "--quiet"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(lesson.returncode, 0, lesson.stdout + lesson.stderr)


class MathtexCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        mathtex.clear_render_cache()

    def tearDown(self) -> None:
        mathtex.clear_render_cache()

    def test_cache_key_is_deterministic_and_input_sensitive(self) -> None:
        first = mathtex.cache_key(r"\frac{1}{2}", color="#F7F1E3", fontsize=36, dpi=160)
        second = mathtex.cache_key(r"$\frac{1}{2}$", color="#F7F1E3", fontsize=36, dpi=160)
        self.assertEqual(first, second)
        self.assertEqual(first, mathtex.cache_key(r"\frac{1}{2}", color="#F7F1E3", fontsize=36, dpi=160))
        self.assertNotEqual(first, mathtex.cache_key(r"\frac{1}{2}", color="#112233", fontsize=36, dpi=160))
        self.assertNotEqual(first, mathtex.cache_key(r"\frac{1}{2}", color="#F7F1E3", fontsize=48, dpi=160))
        self.assertNotEqual(first, mathtex.cache_key(r"\frac{1}{2}", color="#F7F1E3", fontsize=36, dpi=120))
        self.assertNotEqual(first, mathtex.cache_key(r"\frac{1}{3}", color="#F7F1E3", fontsize=36, dpi=160))
        with patch.object(mathtex, "RENDERER_VERSION", "other"):
            self.assertNotEqual(first, mathtex.cache_key(r"\frac{1}{2}", color="#F7F1E3", fontsize=36, dpi=160))

    def test_empty_and_malformed_expressions_return_none(self) -> None:
        self.assertIsNone(mathtex.render_math(""))
        self.assertIsNone(mathtex.render_math("   "))
        self.assertIsNone(mathtex.render_math(r"\frac{"))
        self.assertIsNone(mathtex.render_math("{" + "x" * 2100 + "}"))
        self.assertEqual(mathtex.wrap_tex(""), "")

    def test_render_reuse_and_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"VF_OUT": tmp}):
                mathtex.clear_render_cache()
                image = mathtex.render_math(r"A = L + E", color="#F7F4EE", fontsize=36, max_w=1600, max_h=280)
                self.assertIsNotNone(image)
                assert image is not None
                try:
                    self.assertEqual(image.mode, "RGBA")
                    self.assertGreater(image.width, 8)
                    self.assertLessEqual(image.width, 1600)
                    self.assertLessEqual(image.height, 280)
                finally:
                    image.close()
                key = mathtex.cache_key(r"A = L + E", color="#F7F4EE", fontsize=36, max_w=1600, max_h=280)
                cached = Path(tmp) / "_mathtex" / f"{key}.png"
                self.assertTrue(cached.is_file(), cached)
                mathtex.clear_render_cache()
                again = mathtex.render_math(r"A = L + E", color="#F7F4EE", fontsize=36, max_w=1600, max_h=280)
                self.assertIsNotNone(again)
                assert again is not None
                try:
                    self.assertEqual(again.mode, "RGBA")
                finally:
                    again.close()
                tight = mathtex.render_math(r"\frac{Q_d}{P}", max_w=80, max_h=40)
                self.assertIsNotNone(tight)
                assert tight is not None
                try:
                    self.assertLessEqual(tight.width, 80)
                    self.assertLessEqual(tight.height, 40)
                finally:
                    tight.close()

    def test_dpi_changes_cached_png(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"VF_OUT": tmp}):
                mathtex.clear_render_cache()
                low = mathtex.render_math(r"x^2", fontsize=36, dpi=80)
                high = mathtex.render_math(r"x^2", fontsize=36, dpi=160)
                self.assertIsNotNone(low)
                self.assertIsNotNone(high)
                assert low is not None and high is not None
                try:
                    self.assertNotEqual(low.size, high.size)
                finally:
                    low.close()
                    high.close()

    def test_concurrent_atomic_cache_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"VF_OUT": tmp}):
                mathtex.clear_render_cache()
                errors: list[str] = []

                def worker() -> None:
                    image = mathtex.render_math(r"\sum_{i=1}^{n} x_i", color="#F7F1E3", fontsize=40)
                    if image is None:
                        errors.append("render failed")
                        return
                    try:
                        if image.width < 8:
                            errors.append("too small")
                    finally:
                        image.close()

                with ThreadPoolExecutor(max_workers=4) as pool:
                    list(pool.map(lambda _: worker(), range(8)))
                self.assertEqual(errors, [])
                folder = Path(tmp) / "_mathtex"
                pngs = sorted(folder.glob("*.png"))
                self.assertEqual(len(pngs), 1, pngs)
                leftovers = [path for path in folder.iterdir() if path.suffix != ".png" or path.name.startswith(".")]
                self.assertEqual(leftovers, [])
                with Image.open(pngs[0]) as cached:
                    cached.load()
                    self.assertEqual(cached.mode, "RGBA")

    def test_render_and_paste_close_intermediate_handles(self) -> None:
        opened: list[Image.Image] = []
        real_open = Image.open
        real_new = Image.new

        def track_open(*args, **kwargs):
            image = real_open(*args, **kwargs)
            opened.append(image)
            return image

        def track_new(*args, **kwargs):
            image = real_new(*args, **kwargs)
            opened.append(image)
            return image

        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"VF_OUT": tmp}):
                mathtex.clear_render_cache()
                canvas = Image.new("RGBA", (400, 160), (11, 31, 58, 255))
                draw = ImageDraw.Draw(canvas)
                draw._vf_img = canvas  # type: ignore[attr-defined]
                try:
                    with patch("PIL.Image.open", side_effect=track_open), patch("PIL.Image.new", side_effect=track_new):
                        image = mathtex.render_math(r"\frac{a}{b}", fontsize=32)
                        self.assertIsNotNone(image)
                        assert image is not None
                        image.close()
                        painted = mathtex.paste_math(draw, (20, 20, 380, 140), r"\frac{a}{b}", "#F7F1E3", 32)
                        self.assertTrue(painted)
                    # Pillow fromarray/frombuffer keeps a 0x0 placeholder; ignore those internals.
                    leaked = [
                        item for item in opened
                        if item is not canvas and item.size != (0, 0) and not _closed(item)
                    ]
                    self.assertEqual(leaked, [], f"{len(leaked)} PIL image(s) stayed open")
                finally:
                    canvas.close()

    def test_invalid_bounds_are_clamped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"VF_OUT": tmp}):
                mathtex.clear_render_cache()
                image = mathtex.render_math("n=1", fontsize=0, max_w=0, max_h=-4, dpi=1)
                self.assertIsNotNone(image)
                assert image is not None
                try:
                    self.assertGreaterEqual(image.width, 1)
                    self.assertLessEqual(image.width, 8)
                    self.assertLessEqual(image.height, 8)
                finally:
                    image.close()


class MathtexCallerContractTests(unittest.TestCase):
    def test_tex_helpers_keep_language_aliases(self) -> None:
        beat = {
            "formula_tex": "A = L + E",
            "formula_tex_zh": r"A = L + E",
            "formula_tex_zh_hk": r"A = L + E",
        }
        self.assertEqual(mathtex.tex_field(beat, "en"), "A = L + E")
        self.assertEqual(mathtex.tex_field(beat, "zh_hk"), "A = L + E")
        self.assertTrue(mathtex.looks_like_tex(r"\frac{1}{2}"))
        self.assertFalse(mathtex.looks_like_tex("平均数"))
        self.assertEqual(mathtex.wrap_tex("x^2"), "$x^2$")
        self.assertEqual(mathtex.cache_dir().name, "_mathtex")


FORMULA_TEX_KEYS = (
    "formula_tex",
    "formula_tex_en",
    "formula_tex_zh",
    "formula_tex_zh_cn",
    "formula_tex_zh_hk",
)
PROSE_SET_DESCRIPTION = "S = {All atomic outcomes}; P(S) = 1.0"
LESSONS = ROOT / "lessons"


def _unique_formula_tex() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for path in sorted(LESSONS.rglob("*.yaml")):
        lesson = load_lesson(path)
        beats = lesson.get("beats") or []
        if not isinstance(beats, list):
            continue
        for index, beat in enumerate(beats):
            if not isinstance(beat, dict):
                continue
            beat_id = beat.get("id") or index
            for key in FORMULA_TEX_KEYS:
                value = beat.get(key)
                if isinstance(value, str) and value.strip():
                    found.setdefault(value.strip(), []).append(f"{path.relative_to(ROOT)}:{beat_id}:{key}")
    return found


class MathtexNormalizeTests(unittest.TestCase):
    def test_looks_like_tex_rejects_prose_set_descriptions(self) -> None:
        self.assertFalse(mathtex.looks_like_tex(PROSE_SET_DESCRIPTION))
        self.assertFalse(mathtex.looks_like_tex("Review set = {estimand and design, coefficients}"))
        self.assertFalse(mathtex.looks_like_tex("A = L + E"))
        self.assertFalse(mathtex.looks_like_tex(""))
        self.assertTrue(mathtex.looks_like_tex(r"\frac{1}{2}"))
        self.assertTrue(mathtex.looks_like_tex(r"$x \leq y$"))
        self.assertTrue(mathtex.looks_like_tex(r"\(a+b\)"))
        self.assertTrue(mathtex.looks_like_tex("x^2"))
        self.assertTrue(mathtex.looks_like_tex("S_i"))
        self.assertTrue(mathtex.looks_like_tex(r"P(X \le x)"))

    def test_normalize_rewrites_unsupported_macros(self) -> None:
        cases = {
            r"$X \le x$": r"$X \leq x$",
            r"$t \ge 0$": r"$t \geq 0$",
            r"$a \leq b$": r"$a \leq b$",
            r"$\left(x\right)$": r"$\left(x\right)$",
            r"$a \implies b$": r"$a \Rightarrow b$",
            r"$\underbrace{a+b}_{c}$": r"${a+b}_{c}$",
            r"$\big(c^{*}\big)$": r"$(c^{*})$",
            r"$\Big[x\Big]$": r"$[x]$",
            r"$\bigg|x\bigg|$": r"$|x|$",
            r"$\Bigg\{x\Bigg\}$": r"$\{x\}$",
            r"$\frac1n$": r"$\frac{1}{n}$",
            r"$\frac{1}n$": r"$\frac{1}{n}$",
            r"$\frac1{n}$": r"$\frac{1}{n}$",
            r"$\hat\beta\ \&\ CI$": r"$\hat\beta\ \text{\&}\ CI$",
            r"$H\bmod K$": r"$H\operatorname{mod} K$",
        }
        for source, expected in cases.items():
            self.assertEqual(mathtex.normalize_mathtext(source), expected, source)

    def test_normalized_macros_render_to_rgba(self) -> None:
        samples = (
            r"F(x) = P(X \le x)",
            r"t \ge 0",
            r"a \implies b",
            r"\underbrace{\sum_i x_i}_{SST}",
            r"\mathrm{CI}=\widehat{\theta}\pm\big(c^{*}\big)",
            r"\sqrt{\frac1n+D_0}",
            r"\hat\beta\ \&\ CI",
            r"H(u)\bmod K",
        )
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"VF_OUT": tmp}):
                mathtex.clear_render_cache()
                for tex in samples:
                    image = mathtex.render_math(tex)
                    self.assertIsNotNone(image, tex)
                    assert image is not None
                    try:
                        self.assertEqual(image.mode, "RGBA")
                        self.assertGreater(image.width, 8)
                        self.assertGreater(image.height, 8)
                    finally:
                        image.close()


class MathtexCorpusRegressionTests(unittest.TestCase):
    def test_every_unique_corpus_formula_tex_renders(self) -> None:
        formulas = _unique_formula_tex()
        yaml_count = sum(1 for _ in LESSONS.rglob("*.yaml"))
        self.assertEqual(yaml_count, 655)
        self.assertGreaterEqual(len(formulas), 140)
        failures: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"VF_OUT": tmp}):
                mathtex.clear_render_cache()
                for tex, locations in formulas.items():
                    image = mathtex.render_math(tex)
                    if image is None:
                        failures.append(f"{locations[0]}: {tex}")
                        continue
                    try:
                        if image.mode != "RGBA" or image.width <= 2 or image.height <= 2:
                            failures.append(f"{locations[0]}: empty raster for {tex}")
                    finally:
                        image.close()
        self.assertEqual(failures, [], "\n".join(failures))

    def test_closing_cached_image_does_not_break_later_hits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"VF_OUT": tmp}):
                mathtex.clear_render_cache()
                first = mathtex.render_math(r"A = L + E", color="#F7F4EE", fontsize=36)
                self.assertIsNotNone(first)
                assert first is not None
                first_size = first.size
                first.close()
                self.assertTrue(_closed(first))
                second = mathtex.render_math(r"A = L + E", color="#F7F4EE", fontsize=36)
                self.assertIsNotNone(second)
                assert second is not None
                try:
                    self.assertEqual(second.mode, "RGBA")
                    self.assertEqual(second.size, first_size)
                    self.assertFalse(_closed(second))
                    pixel = second.getpixel((0, 0))
                    self.assertEqual(len(pixel), 4)
                finally:
                    second.close()
                mathtex.clear_render_cache()
                third = mathtex.render_math(r"A = L + E", color="#F7F4EE", fontsize=36)
                self.assertIsNotNone(third)
                assert third is not None
                try:
                    self.assertEqual(third.size, first_size)
                    self.assertFalse(_closed(third))
                finally:
                    third.close()


if __name__ == "__main__":
    unittest.main()
