"""Package split keeps FrameSpec, the slides facade, and landscape pixels."""

from __future__ import annotations

import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

import yaml
from PIL import Image

import slides
from mux import caption_safe_top
from slides import (
    DUAL,
    H,
    LANDSCAPE_FLOORS,
    LANDSCAPE_SPEC,
    RENDERERS,
    SCALE,
    W,
    FrameSpec,
    render_beat,
)
from theme import load_theme


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "factory" / "fixtures"

# fixtures/*.yaml have no title_card or steps beats. These compact cards
# exercise those renderers the same way a lesson would.
TITLE_CARD_LESSON = {
    "id": "HASH-TITLE",
    "title_en": "Mean",
    "title_zh": "均值",
    "beats": [{
        "id": "hook",
        "visual": "title_card",
        "seconds": 8,
        "kicker_en": "STAT",
        "title_en": "What the mean keeps",
        "title_zh": "平均数留下什么",
        "subtitle_en": "A balance point",
        "en": "The mean is a balance point.",
        "zh": "平均数是平衡点。",
    }],
}
STEPS_LESSON = {
    "id": "HASH-STEPS",
    "title_en": "Mean",
    "title_zh": "均值",
    "beats": [{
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
    }],
}

FIXTURE_VISUALS = (
    ("dev_bars.yaml", "dev_bars"),
    ("rank_line.yaml", "rank_line"),
    ("box_line.yaml", "box_line"),
    ("quad_scatter.yaml", "quad_scatter"),
    ("still_image.yaml", "still_image"),
)

# Visuals that lived on the old slides module and must stay importable.
REQUIRED_RENDERERS = {
    "title_card", "definition_card", "two_column", "takeaway", "formula",
    "example", "three_column", "big_number", "steps", "module_open",
    "module_close", "payoff_matrix", "table_grid", "series", "rank_line",
    "freq_bars", "balance_line", "box_line", "dev_bars", "ratio_bars",
    "quad_scatter", "pair", "pair_chart", "pair_box", "pair_slope", "redraw",
    "turns", "shrink", "mix", "coin", "schematic_chart", "dag", "still_image",
}


def _load_fixture(name: str) -> dict:
    path = FIXTURES / name
    lesson = yaml.safe_load(path.read_text(encoding="utf-8"))
    lesson["_yaml"] = str(path)
    return lesson


def _close(image: Image.Image | None) -> None:
    if image is not None:
        image.close()


class FrameSpecDefaults(unittest.TestCase):
    def test_framespec_is_frozen(self):
        spec = FrameSpec(
            width=1920,
            height=1080,
            content_bottom=924,
            scale=SCALE,
            dual=DUAL,
            floors=LANDSCAPE_FLOORS,
        )
        with self.assertRaises(FrozenInstanceError):
            spec.width = 1080  # type: ignore[misc]

    def test_landscape_spec_matches_legacy_globals(self):
        self.assertEqual(LANDSCAPE_SPEC.width, 1920)
        self.assertEqual(LANDSCAPE_SPEC.height, 1080)
        self.assertEqual(LANDSCAPE_SPEC.content_bottom, 1080 - 156)
        self.assertIs(LANDSCAPE_SPEC.scale, SCALE)
        self.assertIs(LANDSCAPE_SPEC.dual, DUAL)
        self.assertIs(LANDSCAPE_SPEC.floors, LANDSCAPE_FLOORS)
        self.assertEqual((W, H), (LANDSCAPE_SPEC.width, LANDSCAPE_SPEC.height))
        self.assertEqual(W, 1920)
        self.assertEqual(H, 1080)
        self.assertEqual(SCALE["title"], 96)
        self.assertEqual(DUAL["title"], (72, 38))
        self.assertEqual(LANDSCAPE_FLOORS["title"], 64)
        # Focus layout still consults caption_safe_top; landscape content_bottom stays H-156.
        self.assertLess(caption_safe_top(H), LANDSCAPE_SPEC.content_bottom)


class SlidesFacade(unittest.TestCase):
    def test_import_slides_and_from_slides_are_the_package(self):
        import slides as again
        from slides import CONTENT_BOTTOM, fit_font, render_lesson_slides

        self.assertIs(again, slides)
        self.assertTrue(hasattr(slides, "__path__"))
        self.assertEqual(CONTENT_BOTTOM, LANDSCAPE_SPEC.content_bottom)
        self.assertTrue(callable(fit_font))
        self.assertTrue(callable(render_lesson_slides))
        self.assertTrue(callable(slides.render_beat))
        self.assertTrue(callable(slides.measure_landscape_fit))

    def test_renderers_registry_is_complete(self):
        self.assertEqual(set(RENDERERS), REQUIRED_RENDERERS)
        self.assertEqual(len(RENDERERS), 33)
        for name, renderer in RENDERERS.items():
            self.assertTrue(callable(renderer), name)
            self.assertIs(slides.RENDERERS[name], renderer)


class DeterministicLandscapeRender(unittest.TestCase):
    def _assert_identical(self, lesson: dict, beat: dict, index: int = 1) -> None:
        theme = load_theme("cuhk-navy")
        first = second = None
        try:
            first = render_beat(beat, lesson, index, len(lesson["beats"]), "en", theme)
            second = render_beat(beat, lesson, index, len(lesson["beats"]), "en", theme)
            self.assertEqual(first.size, (1920, 1080))
            self.assertEqual(second.size, (1920, 1080))
            self.assertEqual(first.tobytes(), second.tobytes())
        finally:
            _close(first)
            _close(second)

    def test_title_card_and_steps_are_byte_identical(self):
        self._assert_identical(TITLE_CARD_LESSON, TITLE_CARD_LESSON["beats"][0])
        self._assert_identical(STEPS_LESSON, STEPS_LESSON["beats"][0])

    def test_fixture_visuals_are_byte_identical(self):
        for filename, visual in FIXTURE_VISUALS:
            with self.subTest(visual=visual, fixture=filename):
                lesson = _load_fixture(filename)
                index, beat = next(
                    (i, item)
                    for i, item in enumerate(lesson["beats"], start=1)
                    if item.get("visual") == visual
                )
                self._assert_identical(lesson, beat, index)


if __name__ == "__main__":
    unittest.main()
