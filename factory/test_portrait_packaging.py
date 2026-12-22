"""Portrait packaging: covers, preview PDFs, and focus-preview caption cards."""

from __future__ import annotations

import re
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from PIL import Image

from cover import paint
from focus_preview import stamp_caption
from mux import _caption_card, caption_pages
from pdfexport import _banner, export_preview_pdfs


LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)
LONG_CAPTION = "Head office wants one number for four coffee shops."
NAVY = (11, 31, 58)


def _close(*images: Image.Image | None) -> None:
    for image in images:
        if image is not None:
            image.close()


def _lesson(fmt: str | None = None) -> dict:
    lesson = {
        "id": "PACK-FRAME",
        "course_en": "Business Statistics",
        "course_zh": "商务统计",
        "course_zh_hk": "商務統計",
        "title_en": "What is the mean?",
        "title_zh": "什么是平均数？",
        "title_zh_hk": "咩係平均數？",
    }
    if fmt:
        lesson["format"] = fmt
    return lesson


def _save_png(path: Path, size: tuple[int, int], color: tuple[int, int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", size, color)
    try:
        image.save(path)
    finally:
        image.close()


def _pdf_page_points(path: Path) -> list[tuple[float, float]]:
    data = path.read_bytes()
    pages: list[tuple[float, float]] = []
    for match in re.finditer(
        rb"/MediaBox\s*\[\s*([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s*\]",
        data,
    ):
        x0, y0, x1, y1 = (float(match.group(i)) for i in range(1, 5))
        pages.append((x1 - x0, y1 - y0))
    return pages


def _content_bbox(image: Image.Image, background: tuple[int, int, int]) -> tuple[int, int, int, int]:
    rgb = image.convert("RGB")
    try:
        px = rgb.load()
        width, height = rgb.size
        min_x, min_y, max_x, max_y = width, height, -1, -1
        for y in range(height):
            for x in range(24, width):
                if px[x, y] != background:
                    min_x = min(min_x, x)
                    min_y = min(min_y, y)
                    max_x = max(max_x, x)
                    max_y = max(max_y, y)
        return min_x, min_y, max_x, max_y
    finally:
        if rgb is not image:
            rgb.close()


class PortraitPackagingTests(unittest.TestCase):
    def test_landscape_lesson_keeps_1920x1080_packaging(self) -> None:
        lesson = _lesson()
        cover = banner = source = stamped = None
        try:
            cover = paint(lesson, "en", "en")
            self.assertEqual(cover.size, LANDSCAPE)

            banner = _banner("PACK-FRAME  ·  EN", "Slides")
            self.assertEqual(banner.size, LANDSCAPE)

            source = Image.new("RGB", LANDSCAPE, (247, 244, 238))
            stamped = stamp_caption(source, "Mean")
            self.assertEqual(stamped.size, LANDSCAPE)

            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                slide = root / "lessons" / lesson["id"] / "slides" / "en" / "01_hook.png"
                _save_png(slide, LANDSCAPE, (12, 34, 56))
                buf = StringIO()
                with redirect_stdout(buf):
                    written = export_preview_pdfs(lesson["id"], root, ("slides",), lesson=lesson)
                self.assertEqual(len(written), 1)
                pages = _pdf_page_points(written[0])
                self.assertGreaterEqual(len(pages), 2)
                expected = (LANDSCAPE[0] * 72 / 120, LANDSCAPE[1] * 72 / 120)
                for width, height in pages:
                    self.assertAlmostEqual(width, expected[0], places=2)
                    self.assertAlmostEqual(height, expected[1], places=2)
                written[0].unlink()
                stamp = written[0].with_name(written[0].name + ".stamp")
                if stamp.is_file():
                    stamp.unlink()
                slide.unlink()
        finally:
            _close(cover, banner, source, stamped)

    def test_portrait_format_uses_1080x1920_packaging(self) -> None:
        lesson = _lesson("9:16")
        cover = banner = source = stamped = land_bar = port_bar = None
        opened_land = opened_port = None
        try:
            cover = paint(lesson, "en+zh", "en")
            self.assertEqual(cover.size, PORTRAIT)
            bbox = _content_bbox(cover, NAVY)
            self.assertGreaterEqual(bbox[0], 0)
            self.assertLess(bbox[2], PORTRAIT[0] - 8)
            self.assertGreaterEqual(bbox[1], 24)
            self.assertLess(bbox[3], PORTRAIT[1] - 24)

            banner = _banner("PACK-FRAME  ·  EN", "Slides", PORTRAIT)
            self.assertEqual(banner.size, PORTRAIT)

            source = Image.new("RGB", PORTRAIT, (247, 244, 238))
            stamped = stamp_caption(source, LONG_CAPTION)
            self.assertEqual(stamped.size, PORTRAIT)
            self.assertEqual(len(caption_pages(LONG_CAPTION, frame_size=LANDSCAPE)), 1)
            port_pages = caption_pages(LONG_CAPTION, frame_size=PORTRAIT)
            self.assertGreaterEqual(len(port_pages), 2)

            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                land_bar = root / "land-bar.png"
                port_bar = root / "port-bar.png"
                _caption_card("Mean", land_bar)
                _caption_card(port_pages[0], port_bar, PORTRAIT[0], PORTRAIT[1])
                opened_land = Image.open(land_bar)
                opened_port = Image.open(port_bar)
                try:
                    self.assertEqual(opened_land.size, LANDSCAPE)
                    self.assertEqual(opened_port.size, PORTRAIT)
                finally:
                    _close(opened_land, opened_port)
                    opened_land = opened_port = None
                land_bar.unlink()
                port_bar.unlink()

                slide = root / "lessons" / lesson["id"] / "slides" / "en" / "01_hook.png"
                _save_png(slide, PORTRAIT, (12, 34, 56))
                buf = StringIO()
                with redirect_stdout(buf):
                    written = export_preview_pdfs(lesson["id"], root, ("slides",), lesson=lesson)
                self.assertEqual(len(written), 1)
                pages = _pdf_page_points(written[0])
                self.assertGreaterEqual(len(pages), 2)
                expected = (PORTRAIT[0] * 72 / 120, PORTRAIT[1] * 72 / 120)
                for width, height in pages:
                    self.assertAlmostEqual(width, expected[0], places=2)
                    self.assertAlmostEqual(height, expected[1], places=2)
                    self.assertGreater(height, width)
                written[0].unlink()
                stamp = written[0].with_name(written[0].name + ".stamp")
                if stamp.is_file():
                    stamp.unlink()
                slide.unlink()
        finally:
            _close(cover, banner, source, stamped, opened_land, opened_port)

    def test_portrait_aliases_and_explicit_size_match_frame_spec(self) -> None:
        from slides.spec import PORTRAIT_SPEC

        lesson = _lesson()
        images = []
        try:
            for fmt in ("portrait", "PORTRAIT", " 9:16 "):
                images.append(paint(_lesson(fmt), "en", "en"))
                self.assertEqual(images[-1].size, PORTRAIT)
            images.append(paint(lesson, "en", "en", size=PORTRAIT))
            self.assertEqual(images[-1].size, PORTRAIT)
            images.append(paint(lesson, "en", "en", frame_spec=PORTRAIT_SPEC))
            self.assertEqual(images[-1].size, PORTRAIT)
            images.append(paint(_lesson("16:9"), "en", "en"))
            self.assertEqual(images[-1].size, LANDSCAPE)
        finally:
            _close(*images)

    def test_pdf_infers_portrait_from_slide_png_when_lesson_is_absent(self) -> None:
        lid = "PACK-INFER"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slide = root / "lessons" / lid / "slides" / "en" / "01_hook.png"
            _save_png(slide, PORTRAIT, (20, 40, 60))
            buf = StringIO()
            with redirect_stdout(buf):
                written = export_preview_pdfs(lid, root, ("slides",))
            self.assertEqual(len(written), 1)
            pages = _pdf_page_points(written[0])
            expected = (PORTRAIT[0] * 72 / 120, PORTRAIT[1] * 72 / 120)
            self.assertTrue(pages)
            for width, height in pages:
                self.assertAlmostEqual(width, expected[0], places=2)
                self.assertAlmostEqual(height, expected[1], places=2)
            written[0].unlink()
            stamp = written[0].with_name(written[0].name + ".stamp")
            if stamp.is_file():
                stamp.unlink()
            slide.unlink()


if __name__ == "__main__":
    unittest.main()
