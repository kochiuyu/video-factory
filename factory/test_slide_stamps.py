"""Staged beat stamps follow theme pixels and slide_style.

The default cuhk-navy digest stays the historical payload so cached lessons
are not repainted when nothing visual changed.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from cache import digest_obj
from slides import LAYOUT_VERSION, beat_stamp, layout_flags, stage_plan, write_stage_slides
from theme import DEFAULTS, load_theme, resolve


def _beat() -> dict:
    return {
        "id": "vs",
        "visual": "two_column",
        "seconds": 12,
        "kicker_en": "COMPARE",
        "title_en": "Two views",
        "title_zh": "两种看法",
        "left_en": "The mean uses every value.",
        "left_zh": "均值用到每一个数。",
        "right_en": "The median ignores the gap.",
        "right_zh": "中位数不管差距。",
        "en": "Mean versus median.",
        "zh": "均值对中位数。",
    }


def _lesson() -> dict:
    return {
        "id": "STAMP-STAGE",
        "title_en": "Stages",
        "title_zh": "阶段",
        "beats": [_beat()],
    }


def _legacy_beat_digest(beat, code, second, theme, stage, fmt=None) -> str:
    """Digest beat_stamp produced before theme pixels and slide_style."""
    payload = {
        "v": LAYOUT_VERSION,
        "beat": beat,
        "code": code,
        "second": second,
        "stage": stage,
        "flags": layout_flags(theme),
    }
    text = str(fmt or "").strip()
    if text and text not in {"16:9", "landscape"}:
        payload["format"] = text
    return digest_obj(payload)


class BeatStampLegacyDigest(unittest.TestCase):
    def test_default_cuhk_navy_and_empty_style_match_legacy_digest(self):
        beat = _beat()
        loaded = load_theme("cuhk-navy")
        themes = (
            None,
            {},
            "cuhk-navy",
            loaded,
            resolve(None),
            resolve(dict(DEFAULTS)),
            {
                "id": "renamed-but-same-pixels",
                "label": "same paint",
                "bg": "#F7F4EE",
                "ink": "#141C28",
                "muted": "#5A6473",
                "white": "#FFFFFF",
                "navy": "#0B1F3A",
                "gold": "#C4A35A",
                "emerald": "#1F6F5B",
                "wash": "#ECE4D2",
                "wash2": "#E8E0CE",
                "blobs": True,
                "corner": "yes",
            },
        )
        styles = (None, "", "   ", "\n")
        for theme in themes:
            legacy = _legacy_beat_digest(beat, "en", None, theme, 1)
            for style in styles:
                with self.subTest(theme=type(theme).__name__, style=style):
                    got = beat_stamp(beat, "en", None, theme, 1, slide_style=style)
                    self.assertEqual(got, legacy)
                    self.assertEqual(got, beat_stamp(beat, "en", None, theme, 1, format="16:9", slide_style=style))
                    self.assertEqual(got, beat_stamp(beat, "en", None, theme, 1, format="landscape"))

    def test_portrait_format_still_changes_the_digest(self):
        beat = _beat()
        theme = load_theme("cuhk-navy")
        land = beat_stamp(beat, "en", None, theme, 0)
        self.assertEqual(land, _legacy_beat_digest(beat, "en", None, theme, 0))
        self.assertNotEqual(land, beat_stamp(beat, "en", None, theme, 0, format="9:16"))


class BeatStampThemePixels(unittest.TestCase):
    def test_each_non_default_pixel_or_decoration_changes_the_digest(self):
        beat = _beat()
        theme = resolve(None)
        base = beat_stamp(beat, "en", None, theme, 2)
        self.assertEqual(base, _legacy_beat_digest(beat, "en", None, theme, 2))
        colours = ("bg", "ink", "muted", "white", "navy", "gold", "emerald", "wash", "wash2")
        for key in colours:
            custom = dict(theme)
            custom[key] = (1, 2, 3)
            with self.subTest(field=key):
                stamped = beat_stamp(beat, "en", None, custom, 2)
                self.assertNotEqual(stamped, base)
                again = dict(theme)
                again[key] = (4, 5, 6)
                self.assertNotEqual(stamped, beat_stamp(beat, "en", None, again, 2))
        for key in ("blobs", "corner"):
            custom = dict(theme)
            custom[key] = False
            with self.subTest(field=key):
                self.assertNotEqual(beat_stamp(beat, "en", None, custom, 2), base)
                text = dict(theme)
                text[key] = "off"
                self.assertNotEqual(beat_stamp(beat, "en", None, text, 2), base)

    def test_same_pixel_value_in_hex_or_tuple_keeps_the_digest(self):
        beat = _beat()
        theme = resolve(None)
        base = beat_stamp(beat, "en", None, theme, 1)
        same = dict(theme)
        same["gold"] = "#C4A35A"
        same["blobs"] = "true"
        self.assertEqual(base, beat_stamp(beat, "en", None, same, 1))

    def test_shipped_custom_themes_do_not_share_the_default_digest(self):
        beat = _beat()
        default = beat_stamp(beat, "en", None, load_theme("cuhk-navy"), 1)
        contrast = beat_stamp(beat, "en", None, load_theme("high-contrast"), 1)
        slate = beat_stamp(beat, "en", None, load_theme("slate-minimal"), 1)
        self.assertNotEqual(default, contrast)
        self.assertNotEqual(default, slate)
        self.assertNotEqual(contrast, slate)


class BeatStampSlideStyle(unittest.TestCase):
    def test_setting_or_changing_slide_style_changes_the_digest(self):
        beat = _beat()
        theme = load_theme("cuhk-navy")
        base = beat_stamp(beat, "en", None, theme, 1)
        focus = beat_stamp(beat, "en", None, theme, 1, slide_style="focus")
        folded = beat_stamp(beat, "en", None, theme, 1, slide_style=" Focus ")
        other = beat_stamp(beat, "en", None, theme, 1, slide_style="compact")
        self.assertNotEqual(base, focus)
        self.assertEqual(focus, folded)
        self.assertNotEqual(focus, other)
        portrait = beat_stamp(beat, "en", None, theme, 1, format="9:16", slide_style="focus")
        self.assertNotEqual(portrait, focus)
        self.assertNotEqual(portrait, beat_stamp(beat, "en", None, theme, 1, format="9:16"))


class StageSlideRepaint(unittest.TestCase):
    def test_slide_style_and_theme_pixels_repaint_staged_pngs(self):
        lesson = _lesson()
        beat = lesson["beats"][0]
        theme = load_theme("cuhk-navy")
        plan = stage_plan(beat, 12.0)
        self.assertEqual(plan, [1, 2, 3])
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "slides"
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            staged = [dest / f"01_vs_s{stage}.png" for stage in plan]
            self._expect(staged, beat, theme, plan, None, fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme, slide_style="")
            self._expect(staged, beat, theme, plan, None, fresh=False)

            lesson["slide_style"] = "focus"
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            self._expect(staged, beat, theme, plan, "focus", fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme, slide_style=" Focus ")
            self._expect(staged, beat, theme, plan, "focus", fresh=False)

            write_stage_slides(lesson, dest, "en", [12.0], theme=theme, slide_style="compact")
            self._expect(staged, beat, theme, plan, "compact", fresh=True)

            tinted = dict(theme)
            tinted["gold"] = (9, 8, 7)
            tinted["blobs"] = False
            write_stage_slides(lesson, dest, "en", [12.0], theme=tinted, slide_style="compact")
            self._expect(staged, beat, tinted, plan, "compact", fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=tinted, slide_style="compact")
            self._expect(staged, beat, tinted, plan, "compact", fresh=False)

    def _freeze(self, paths) -> None:
        for path in paths:
            os.utime(path, (1_700_000_000, 1_700_000_000))

    def _expect(self, paths, beat, theme, plan, style, fresh: bool) -> None:
        for path, stage in zip(paths, plan):
            self.assertTrue(path.is_file(), path)
            mark = path.with_name(path.name + ".stamp")
            expected = beat_stamp(beat, "en", None, theme, stage, slide_style=style)
            self.assertEqual(mark.read_text(encoding="utf-8").strip(), expected, path.name)
            stamped_at = int(path.stat().st_mtime)
            if fresh:
                self.assertNotEqual(stamped_at, 1_700_000_000, path.name)
            else:
                self.assertEqual(stamped_at, 1_700_000_000, path.name)


if __name__ == "__main__":
    unittest.main()
