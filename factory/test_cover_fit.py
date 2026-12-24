"""Cover title wrapping, mixed-script measurement, and corpus-wide fit."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cover
from catalog import iter_lesson_paths
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "lessons"
LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)
LANGS = ("en", "zh", "zh_hk")
ASPECTS = (LANDSCAPE, PORTRAIT)
WHITE = (255, 255, 255)
NAMED = (
    LESSONS / "STAT" / "STAT-M07-T12-DIDGR.yaml",
    LESSONS / "ACC" / "ACC-46.yaml",
    LESSONS / "STAT" / "STAT-M02-T04-TABLE.yaml",
    LESSONS / "LAE-W" / "LAE-W-T24-CONTAIN.yaml",
    LESSONS / "MKT" / "MKT-43.yaml",
)


def _close(*images: Image.Image | None) -> None:
    for image in images:
        if image is not None:
            image.close()


def _white_bbox(image: Image.Image) -> tuple[int, int, int, int] | None:
    px = image.load()
    width, height = image.size
    min_x, min_y, max_x, max_y = width, height, -1, -1
    found = False
    for y in range(height):
        for x in range(width):
            if px[x, y] == WHITE:
                found = True
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)
    if not found:
        return None
    return min_x, min_y, max_x, max_y


def _assert_layout_fits(test: unittest.TestCase, lesson: dict, slide: str, size: tuple[int, int]) -> None:
    layout = cover.cover_title_layout(lesson, slide, size=size)
    wrap_w = layout["wrap_w"]
    canvas_w = size[0]
    margin = 64 if size[1] > size[0] else 80
    test.assertEqual(layout["overflow_lines"], 0, (lesson.get("id"), slide, size, layout["lines"]))
    test.assertTrue(layout["lines"], (lesson.get("id"), slide, size))
    for row in layout["lines"]:
        test.assertLessEqual(row["width"], wrap_w + 1e-6, row)
        test.assertGreaterEqual(row["left"], margin - 1.0, row)
        test.assertLessEqual(row["right"], canvas_w - margin + 1.0, row)
        test.assertGreaterEqual(row["left"], 0.0, row)
        test.assertLessEqual(row["right"], canvas_w, row)


class CoverWrapMeasureTests(unittest.TestCase):
    def test_mixed_wrap_matches_painted_width_and_breaks_cjk(self) -> None:
        img = Image.new("RGB", (8, 8), cover.NAVY)
        draw = ImageDraw.Draw(img)
        try:
            text = "2x2 双重差分矩阵：剥离自动填压机升级效应"
            face = cover.font(80, cjk=True)
            lines = cover.wrap(draw, text, face, 952)
            self.assertGreaterEqual(len(lines), 2)
            for line in lines:
                self.assertLessEqual(cover.mixed_textlength(draw, line, 80), 952)
            joined = "".join(lines).replace(" ", "")
            self.assertEqual(joined, text.replace(" ", ""))
        finally:
            img.close()

    def test_long_latin_token_falls_back_to_character_wrap(self) -> None:
        img = Image.new("RGB", (8, 8), cover.NAVY)
        draw = ImageDraw.Draw(img)
        try:
            token = "W" * 80
            face = cover.font(64, cjk=False)
            lines = cover.wrap(draw, token, face, 400)
            self.assertGreater(len(lines), 1)
            for line in lines:
                self.assertLessEqual(cover.mixed_textlength(draw, line, 64), 400)
            self.assertEqual("".join(lines), token)
        finally:
            img.close()

    def test_short_titles_keep_original_start_sizes(self) -> None:
        lesson = {
            "id": "COVER-FIT-SHORT",
            "title_en": "What is the mean?",
            "title_zh": "什么是平均数？",
            "title_zh_hk": "咩係平均數？",
        }
        land_en = cover.cover_title_layout(lesson, "en", size=LANDSCAPE)
        land_zh = cover.cover_title_layout(lesson, "zh", size=LANDSCAPE)
        port_en = cover.cover_title_layout(lesson, "en", size=PORTRAIT)
        port_zh = cover.cover_title_layout(lesson, "zh", size=PORTRAIT)
        self.assertEqual([(row["text"], row["size"]) for row in land_en["lines"]], [("What is the mean?", 132)])
        self.assertEqual([(row["text"], row["size"]) for row in land_zh["lines"]], [("什么是平均数？", 112)])
        self.assertEqual([(row["text"], row["size"]) for row in port_en["lines"]], [("What is the mean?", 88)])
        self.assertEqual([(row["text"], row["size"]) for row in port_zh["lines"]], [("什么是平均数？", 80)])


class NamedCoverFitTests(unittest.TestCase):
    def test_previously_clipping_lessons_fit_landscape_and_portrait(self) -> None:
        for path in NAMED:
            lesson = load_lesson(path)
            for slide in LANGS:
                for size in ASPECTS:
                    with self.subTest(lesson=path.name, slide=slide, size=size):
                        _assert_layout_fits(self, lesson, slide, size)

    def test_painted_named_covers_keep_title_ink_inside_safe_box(self) -> None:
        cases = (
            (LESSONS / "STAT" / "STAT-M07-T12-DIDGR.yaml", "zh", PORTRAIT, 64),
            (LESSONS / "STAT" / "STAT-M07-T12-DIDGR.yaml", "zh_hk", LANDSCAPE, 80),
            (LESSONS / "ACC" / "ACC-46.yaml", "zh", PORTRAIT, 64),
            (LESSONS / "ACC" / "ACC-46.yaml", "zh", LANDSCAPE, 80),
            (LESSONS / "ACC" / "ACC-46.yaml", "zh_hk", PORTRAIT, 64),
        )
        for path, slide, size, margin in cases:
            lesson = load_lesson(path)
            image = None
            try:
                image = cover.paint(lesson, slide, slide, size=size)
                self.assertEqual(image.size, size)
                bbox = _white_bbox(image)
                self.assertIsNotNone(bbox)
                assert bbox is not None
                min_x, min_y, max_x, max_y = bbox
                self.assertGreaterEqual(min_x, margin, (path.name, slide, size, bbox))
                self.assertLess(max_x, size[0] - margin, (path.name, slide, size, bbox))
                self.assertGreaterEqual(min_y, 24)
                self.assertLess(max_y, size[1] - 24)
            finally:
                _close(image)

    def test_write_cover_closes_png_before_temp_cleanup(self) -> None:
        lesson = load_lesson(LESSONS / "ACC" / "ACC-46.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "ACC-46.yaml"
            dest = root / "cover.png"
            src.write_text(
                "id: ACC-46\n"
                f"title_en: {lesson['title_en']}\n"
                f"title_zh: {lesson['title_zh']}\n"
                f"title_zh_hk: {lesson['title_zh_hk']}\n",
                encoding="utf-8",
            )
            written = cover.write_cover(src, "zh", "zh", dest, size=PORTRAIT)
            self.assertEqual(written, dest)
            opened = Image.open(dest)
            try:
                opened.load()
                self.assertEqual(opened.size, PORTRAIT)
            finally:
                opened.close()
            dest.unlink()
            src.unlink()


class CorpusCoverFitTests(unittest.TestCase):
    def test_all_lessons_titles_fit_three_languages_and_both_aspects(self) -> None:
        paths = iter_lesson_paths()
        self.assertEqual(len(paths), 655)
        overflow: list[str] = []
        checked = 0
        for path in paths:
            lesson = load_lesson(path)
            for slide in LANGS:
                for size in ASPECTS:
                    layout = cover.cover_title_layout(lesson, slide, size=size)
                    checked += 1
                    if layout["overflow_lines"]:
                        overflow.append(
                            f"{lesson.get('id') or path.stem} {slide} {size[0]}x{size[1]} "
                            f"{layout['overflow_lines']}"
                        )
                    for row in layout["lines"]:
                        if row["width"] > layout["wrap_w"] + 1e-6:
                            overflow.append(
                                f"{lesson.get('id') or path.stem} {slide} {row['text']!r} "
                                f"{row['width']:.1f}>{layout['wrap_w']}"
                            )
        self.assertEqual(checked, 655 * 3 * 2)
        self.assertEqual(overflow, [])


if __name__ == "__main__":
    unittest.main()
