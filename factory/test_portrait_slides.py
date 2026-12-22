"""Native 1080x1920 portrait slides, captions, fit warnings, and stamps."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from mux import _caption_card
from preview import _stamp_caption_frame
from slides import (
    LANDSCAPE_SPEC,
    PORTRAIT_FLOORS,
    PORTRAIT_SPEC,
    beat_stamp,
    frame_spec_for_lesson,
    lesson_stamp,
    render_beat,
    render_lesson_slides,
    write_stage_slides,
)
from theme import load_theme


ROOT = Path(__file__).resolve().parents[1]
STILL_YAML = ROOT / "factory" / "fixtures" / "still_image.yaml"
LONG_TITLE = "W" * 80
THEME_NAME = "cuhk-navy"


def _close(*images) -> None:
    for image in images:
        if image is not None:
            image.close()


def _core_lesson(fmt: str | None = None) -> dict:
    lesson = {
        "id": "PORTRAIT-CORE",
        "title_en": "Mean",
        "title_zh": "均值",
        "beats": [
            {
                "id": "hook",
                "visual": "title_card",
                "seconds": 8,
                "kicker_en": "STAT",
                "kicker_zh": "统计",
                "title_en": "What the mean keeps",
                "title_zh": "平均数留下什么",
                "en": "The mean is a balance point.",
                "zh": "平均数是平衡点。",
            },
            {
                "id": "define",
                "visual": "definition_card",
                "seconds": 10,
                "kicker_en": "DEFINITION",
                "title_en": "Mean",
                "title_zh": "均值",
                "formula_en": "mean = sum / n",
                "formula_zh": "均值 = 总和 / n",
                "gloss_en": "A balance point.",
                "gloss_zh": "一个平衡点。",
                "en": "The mean is the sum divided by n.",
                "zh": "均值是总和除以个数。",
            },
            {
                "id": "keep",
                "visual": "takeaway",
                "seconds": 10,
                "kicker_en": "TAKEAWAY",
                "title_en": "Keep two facts",
                "title_zh": "记住两点",
                "q1_en": "The mean uses every value.",
                "q1_zh": "均值用到每一个数。",
                "q2_en": "One outlier can pull it.",
                "q2_zh": "一个极端值就能拉动它。",
                "en": "Keep both facts.",
                "zh": "两点都要记住。",
            },
            {
                "id": "n",
                "visual": "big_number",
                "seconds": 8,
                "kicker_en": "FACT",
                "title_en": "Count",
                "title_zh": "个数",
                "number_en": "12",
                "number_zh": "12",
                "unit_en": "values",
                "unit_zh": "个数",
                "caption_en": "n is twelve.",
                "caption_zh": "n 是十二。",
                "en": "There are twelve values.",
                "zh": "一共有十二个数。",
            },
            {
                "id": "how",
                "visual": "steps",
                "seconds": 12,
                "kicker_en": "STEPS",
                "title_en": "Find the mean",
                "title_zh": "求平均数",
                "step1_en": "Add the values.",
                "step1_zh": "把数值加起来。",
                "step2_en": "Count the values.",
                "step2_zh": "数一数有几个。",
                "step3_en": "Divide the sum by the count.",
                "step3_zh": "用总和除以个数。",
                "en": "Three short steps.",
                "zh": "三个短步骤。",
            },
            {
                "id": "eq",
                "visual": "formula",
                "seconds": 10,
                "kicker_en": "FORMULA",
                "title_en": "The formula",
                "title_zh": "公式",
                "formula_en": "x-bar = sum x / n",
                "formula_zh": "均值 = 总和 / n",
                "en": "Write the formula.",
                "zh": "写下公式。",
            },
            {
                "id": "case",
                "visual": "example",
                "seconds": 10,
                "kicker_en": "EXAMPLE",
                "title_en": "A short list",
                "title_zh": "一组小数",
                "setup_en": "The values are 2, 4, and 6.",
                "setup_zh": "数值是 2、4、6。",
                "result_en": "The mean is 4.",
                "result_zh": "均值是 4。",
                "en": "Two plus four plus six is twelve.",
                "zh": "二加四加六等于十二。",
            },
            {
                "id": "tray",
                "visual": "still_image",
                "seconds": 8,
                "kicker_en": "STILL",
                "title_en": "The last tray of egg tarts",
                "title_zh": "最后一盘蛋挞",
                "image": "still_image.png",
                "en": "The last tray is still on the counter.",
                "zh": "最后一盘还在柜上。",
            },
            {
                "id": "vs",
                "visual": "two_column",
                "seconds": 10,
                "kicker_en": "COMPARE",
                "title_en": "Two views",
                "title_zh": "两种看法",
                "left_en": "The mean uses every value.",
                "left_zh": "均值用到每一个数。",
                "right_en": "The median ignores the size of the gap.",
                "right_zh": "中位数不管差距有多大。",
                "en": "Mean versus median.",
                "zh": "均值对中位数。",
            },
        ],
    }
    if fmt:
        lesson["format"] = fmt
    lesson["_yaml"] = str(STILL_YAML)
    return lesson


def _chart_lesson() -> dict:
    lesson = {
        "id": "PORTRAIT-CHART",
        "title_en": "Bars",
        "title_zh": "条形",
        "format": "9:16",
        "beats": [{
            "id": "bars",
            "visual": "dev_bars",
            "seconds": 10,
            "kicker_en": "FACT",
            "title_en": "Distance from the mean",
            "title_zh": "离均值的距离",
            "values": [2, 4, 6],
            "en": "Each bar is a deviation.",
            "zh": "每根条是一个偏差。",
        }],
    }
    return lesson


class FrameSpecPortrait(unittest.TestCase):
    def test_frame_spec_for_lesson_matches_portrait_aliases(self):
        self.assertIs(frame_spec_for_lesson({}), LANDSCAPE_SPEC)
        self.assertIs(frame_spec_for_lesson({"format": "16:9"}), LANDSCAPE_SPEC)
        self.assertIs(frame_spec_for_lesson({"format": "9:16"}), PORTRAIT_SPEC)
        self.assertIs(frame_spec_for_lesson({"format": "portrait"}), PORTRAIT_SPEC)
        self.assertIs(frame_spec_for_lesson({"format": "PORTRAIT"}), PORTRAIT_SPEC)
        self.assertIs(frame_spec_for_lesson({"format": " 9:16 "}), PORTRAIT_SPEC)
        self.assertEqual((PORTRAIT_SPEC.width, PORTRAIT_SPEC.height), (1080, 1920))
        from anim import frame_size

        self.assertEqual(frame_size({"format": "portrait"}), (1080, 1920))
        self.assertEqual(frame_size({"format": "PORTRAIT"}), (1080, 1920))
        self.assertEqual(frame_size({"format": "9:16"}), (1080, 1920))
        self.assertEqual(
            frame_size({"format": "portrait"}),
            (frame_spec_for_lesson({"format": "portrait"}).width,
             frame_spec_for_lesson({"format": "portrait"}).height),
        )
        self.assertLess(PORTRAIT_SPEC.content_bottom, 1655)
        self.assertEqual(PORTRAIT_FLOORS["hook"], 64)
        self.assertIs(PORTRAIT_SPEC.floors, PORTRAIT_FLOORS)


class PortraitCoreVisuals(unittest.TestCase):
    def _render_all(self, lesson, code, second=None):
        theme = load_theme(THEME_NAME)
        images = []
        try:
            for index, beat in enumerate(lesson["beats"], start=1):
                image = render_beat(
                    beat, lesson, index, len(lesson["beats"]),
                    lang_labels=code, theme=theme, second_lang=second,
                )
                images.append(image)
                self.assertEqual(image.size, (1080, 1920), beat["visual"])
            return images
        except Exception:
            _close(*images)
            raise

    def test_core_visuals_render_en_zh_and_bilingual(self):
        lesson = _core_lesson("9:16")
        expected = {
            "title_card", "definition_card", "takeaway", "big_number",
            "steps", "formula", "example", "still_image", "two_column",
        }
        self.assertEqual({beat["visual"] for beat in lesson["beats"]}, expected)
        for code, second in (("en", None), ("zh", None), ("en", "zh")):
            with self.subTest(code=code, second=second):
                images = self._render_all(lesson, code, second)
                try:
                    self.assertEqual(len(images), 9)
                finally:
                    _close(*images)

    def test_render_lesson_slides_and_stage_slides_are_portrait(self):
        lesson = _core_lesson("9:16")
        theme = load_theme(THEME_NAME)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "slides"
            paths = render_lesson_slides(lesson, dest, label_lang="en", theme=theme)
            self.assertTrue(paths)
            for path in paths:
                image = None
                try:
                    image = Image.open(path)
                    self.assertEqual(image.size, (1080, 1920), path.name)
                finally:
                    _close(image)
            staged, _holds = write_stage_slides(
                lesson, dest, "en", [float(beat["seconds"]) for beat in lesson["beats"]],
                theme=theme, force=True,
            )
            for path in staged:
                image = None
                try:
                    image = Image.open(path)
                    self.assertEqual(image.size, (1080, 1920), path.name)
                finally:
                    _close(image)

    def test_other_renderer_stays_on_portrait_canvas(self):
        lesson = _chart_lesson()
        image = None
        try:
            image = render_beat(lesson["beats"][0], lesson, 1, 1, "en", load_theme(THEME_NAME))
            self.assertEqual(image.size, (1080, 1920))
        finally:
            _close(image)


class PortraitCaptions(unittest.TestCase):
    def test_portrait_caption_wrap_uses_phone_inner_width(self):
        from PIL import ImageDraw

        from mux import _caption_font, caption_pages, caption_wrap_width

        line = "Head office wants one number for four coffee shops."
        font = _caption_font(line, 42)
        probe = Image.new("RGB", (8, 8))
        try:
            width = ImageDraw.Draw(probe).textlength(line, font=font)
        finally:
            _close(probe)
        self.assertEqual(caption_wrap_width((1920, 1080)), 1124)
        self.assertEqual(caption_wrap_width((1080, 1920)), 960)
        self.assertGreater(width, 960)
        self.assertLessEqual(width, 1124)
        self.assertEqual(caption_pages(line), caption_pages(line, frame_size=(1920, 1080)))
        self.assertEqual(len(caption_pages(line, frame_size=(1920, 1080))), 1)
        self.assertEqual(len(caption_pages(line, frame_size=(1080, 1920))), 2)

    def test_caption_card_and_preview_stamp_follow_the_frame(self):
        landscape_slide = portrait_slide = None
        stamped_land = stamped_port = None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                land_bar = _caption_card("Mean", root / "land-bar.png")
                port_bar = _caption_card("Mean", root / "port-bar.png", 1080, 1920)
                land_img = Image.open(land_bar)
                port_img = Image.open(port_bar)
                try:
                    self.assertEqual(land_img.size, (1920, 1080))
                    self.assertEqual(port_img.size, (1080, 1920))
                finally:
                    _close(land_img, port_img)

                landscape_slide = Image.new("RGB", (1920, 1080), (247, 244, 238))
                portrait_slide = Image.new("RGB", (1080, 1920), (247, 244, 238))
                land_path = root / "land.png"
                port_path = root / "port.png"
                landscape_slide.save(land_path)
                portrait_slide.save(port_path)
                dest_l, err_l = _stamp_caption_frame(
                    land_path, "Mean", root / "land-stamp-bar.png", root / "land-stamp.png",
                )
                dest_p, err_p = _stamp_caption_frame(
                    port_path, "Mean", root / "port-stamp-bar.png", root / "port-stamp.png",
                    1080, 1920,
                )
                self.assertIsNone(err_l)
                self.assertIsNone(err_p)
                stamped_land = Image.open(dest_l)
                stamped_port = Image.open(dest_p)
                try:
                    self.assertEqual(stamped_land.size, (1920, 1080))
                    self.assertEqual(stamped_port.size, (1080, 1920))
                finally:
                    _close(stamped_land, stamped_port)
                    stamped_land = stamped_port = None
        finally:
            _close(landscape_slide, portrait_slide, stamped_land, stamped_port)


class PortraitFitWarnings(unittest.TestCase):
    def test_portrait_fit_warns_below_portrait_floors(self):
        from slides import capture_landscape_fit_warnings

        lesson = {
            "id": "PORTRAIT-FIT",
            "format": "9:16",
            "title_en": "Fit",
            "title_zh": "适配",
            "beats": [{
                "id": "wide-title",
                "visual": "definition_card",
                "seconds": 12,
                "title_en": LONG_TITLE,
                "title_zh": "均值",
                "formula_en": "n = 1",
                "formula_zh": "n = 1",
                "en": "One line.",
                "zh": "一行。",
            }],
        }
        image = None
        try:
            with capture_landscape_fit_warnings() as warnings:
                image = render_beat(lesson["beats"][0], lesson, 1, 1, "en", load_theme(THEME_NAME))
                self.assertEqual(image.size, (1080, 1920))
            rows = [row for row in warnings if row.startswith("portrait overflow:") or row.startswith("portrait fit:")]
            self.assertTrue(rows, warnings)
            self.assertTrue(any("role=title" in row for row in rows), rows)
            self.assertFalse(any(row.startswith("portrait fit:") for row in warnings), warnings)
            floor = PORTRAIT_FLOORS["title"]
            for row in rows:
                drawn = int(row.split("size=", 1)[1].split(" ", 1)[0])
                self.assertGreaterEqual(drawn, floor)
            self.assertFalse(any(row.startswith("landscape fit:") for row in warnings), warnings)
            self.assertFalse(any(row.startswith("landscape overflow:") for row in warnings), warnings)
        finally:
            _close(image)


class PortraitStamps(unittest.TestCase):
    def test_landscape_stamp_ignores_default_format_and_portrait_differs(self):
        theme = load_theme(THEME_NAME)
        base = _core_lesson()
        explicit = _core_lesson("16:9")
        portrait = _core_lesson("9:16")
        alias = _core_lesson("portrait")
        plain = lesson_stamp(base, theme, "en", None, False)
        self.assertEqual(plain, lesson_stamp(explicit, theme, "en", None, False))
        self.assertNotEqual(plain, lesson_stamp(portrait, theme, "en", None, False))
        self.assertNotEqual(plain, lesson_stamp(alias, theme, "en", None, False))
        beat = base["beats"][0]
        land_beat = beat_stamp(beat, "en", None, theme, 0)
        self.assertEqual(land_beat, beat_stamp(beat, "en", None, theme, 0, format="16:9"))
        self.assertNotEqual(land_beat, beat_stamp(beat, "en", None, theme, 0, format="9:16"))


class LandscapeNonRegression(unittest.TestCase):
    def test_default_lesson_still_renders_1920x1080(self):
        lesson = _core_lesson()
        theme = load_theme(THEME_NAME)
        image = None
        try:
            image = render_beat(lesson["beats"][0], lesson, 1, 1, "en", theme)
            self.assertEqual(image.size, (1920, 1080))
        finally:
            _close(image)

        image = None
        try:
            image = render_beat(lesson["beats"][-1], lesson, 9, 9, "en", theme)
            self.assertEqual(image.size, (1920, 1080))
        finally:
            _close(image)


if __name__ == "__main__":
    unittest.main()
