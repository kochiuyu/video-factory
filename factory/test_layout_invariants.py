"""Caption-safe geometry, deck_slide contain-fit, and wrap-width invariants.

Recent layout fixes kept painted content above the caption band and wrapped
mixed-script lines to the safe width. These properties check the whole class
instead of one named lesson or one source-image size.
"""

from __future__ import annotations

import random
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from mux import (
    CAPTION_LINES_MAX,
    CAPTION_SIZE_MAX,
    CAPTION_SIZE_MIN,
    caption_safe_top,
)
from slides import render_beat
from slides.typography import font_for, mixed_length, wrap
from theme import load_theme


ROOT = Path(__file__).resolve().parents[1]
SEED = 20261225
FRAMES = (("16:9", (1920, 1080), {}), ("9:16", (1080, 1920), {"format": "9:16"}))


class CaptionSafeTopInvariant(unittest.TestCase):
    def test_default_chip_is_the_highest_and_stays_inside_the_frame(self) -> None:
        rng = random.Random(SEED)
        heights = [720, 1080, 1280, 1920] + [rng.randint(480, 2160) for _ in range(12)]
        for height in heights:
            default_top = caption_safe_top(height)
            self.assertGreater(default_top, 0, height)
            self.assertLess(default_top, height, height)
            for size in range(CAPTION_SIZE_MIN, CAPTION_SIZE_MAX + 1, 4):
                for lines in range(1, CAPTION_LINES_MAX + 1):
                    top = caption_safe_top(height, size=size, lines=lines)
                    self.assertGreaterEqual(top, default_top, (height, size, lines))
                    self.assertLess(top, height)
            shorter = caption_safe_top(height, size=CAPTION_SIZE_MIN, lines=1)
            taller = caption_safe_top(height, size=CAPTION_SIZE_MAX, lines=CAPTION_LINES_MAX)
            self.assertGreater(shorter, taller)

    def test_safe_top_scales_with_frame_height(self) -> None:
        previous = None
        for height in range(640, 2000, 80):
            top = caption_safe_top(height)
            if previous is not None:
                self.assertGreater(top, previous)
            previous = top


class DeckSlideCaptionClearance(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(prefix="vf-deck-geom-", dir=ROOT)
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.source = self.folder / "draft.yaml"
        self.source.touch()
        self.theme = load_theme("cuhk-navy")
        self.base = (201, 16, 137)
        self.strip = (247, 101, 21)

    def _write(self, size: tuple[int, int]) -> None:
        with closing(Image.new("RGB", size, self.base)) as picture:
            picture.paste(self.strip, (0, size[1] - max(2, size[1] // 12), size[0], size[1]))
            picture.save(self.folder / "base.png")

    def _paint(self, fmt_extra: dict) -> Image.Image:
        beat = {
            "id": "page",
            "visual": "deck_slide",
            "seconds": 12,
            "en": "An imported slide.",
            "image": "base.png",
        }
        lesson = {
            "_yaml": str(self.source),
            "id": "DECK-GEOM",
            "languages": ["en"],
            "title_en": "Imported slides",
            "beats": [beat],
            **fmt_extra,
        }
        return render_beat(beat, lesson, 1, 1, "en", self.theme)

    def test_seeded_source_sizes_stay_above_the_caption_band(self) -> None:
        rng = random.Random(SEED)
        sizes = [(320, 180), (320, 240), (640, 360), (180, 320), (400, 400)]
        sizes.extend((rng.randint(80, 720), rng.randint(60, 720)) for _ in range(10))
        for size in sizes:
            self._write(size)
            for fmt, frame, extra in FRAMES:
                with self.subTest(size=size, fmt=fmt), closing(self._paint(extra)) as slide:
                    self.assertEqual(slide.size, frame)
                    width, height = frame
                    safe = caption_safe_top(height)
                    bg = self.theme["bg"]
                    with closing(slide.crop((0, safe, width, height))) as band:
                        colours = band.getcolors(1)
                        self.assertIsNotNone(colours, (size, fmt))
                        self.assertEqual(colours, [(width * (height - safe), bg)])
                    with closing(Image.new("RGB", frame, bg)) as plain:
                        with closing(ImageChops.difference(slide, plain)) as diff:
                            box = diff.getbbox()
                    self.assertIsNotNone(box, (size, fmt))
                    left, top, right, bottom = box
                    self.assertGreaterEqual(left, 23)
                    self.assertGreaterEqual(top, 23)
                    self.assertLessEqual(right, width - 23)
                    self.assertLessEqual(bottom, safe)
                    self.assertGreaterEqual(safe - bottom, 23)
                    painted_w = right - left - 2
                    painted_h = bottom - top - 2
                    self.assertGreater(painted_w, 0)
                    self.assertGreater(painted_h, 0)
                    self.assertAlmostEqual(painted_w / painted_h, size[0] / size[1], delta=0.03)
                    sample_y = min(bottom - 3, safe - 1)
                    self.assertEqual(slide.getpixel((width // 2, sample_y)), self.strip)


class WrapWidthInvariant(unittest.TestCase):
    def setUp(self) -> None:
        self.image = Image.new("RGB", (900, 200), "white")
        self.draw = ImageDraw.Draw(self.image)

    def tearDown(self) -> None:
        self.image.close()

    def test_seeded_wrap_lines_fit_the_requested_width(self) -> None:
        rng = random.Random(SEED)
        alphabet = (
            "Mean variance p = 0.035 HK$1 = 1 point 均值 平均數 "
            "The Counterfactual Ideal Why Randomization Defeats Bias "
            "超長標題需要在安全寬度內換行而不裁切 "
        )
        samples = [
            "Ten headlines, one raw p = 0.035",
            "STAT-M07 portrait title 多元線性回歸與偏斜率",
            "W" * 48,
        ]
        for _ in range(16):
            length = rng.randint(8, 80)
            samples.append("".join(rng.choice(alphabet) for _ in range(length)).strip() or "Mean")
        for text in samples:
            for size, max_w, bold in ((28, 180, True), (32, 260, False), (36, 420, True), (42, 952, True)):
                font = font_for(text or "A", size, bold)
                lines = wrap(self.draw, text, font, max_w, bold=bold)
                self.assertTrue(lines, text)
                for line in lines:
                    width = mixed_length(self.draw, line, size, bold)
                    if mixed_length(self.draw, line, size, bold) > max_w + 1:
                        # A single unbreakable token may still overflow; wrapping
                        # must not emit a breakable line that is wider than max_w.
                        self.assertNotIn(" ", line.strip(), (text, line, width, max_w))
                    else:
                        self.assertLessEqual(width, max_w + 1, (text, line, max_w))


if __name__ == "__main__":
    unittest.main()
