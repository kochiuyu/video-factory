"""Native 9:16 portrait layouts for core slide cards, plus landscape regression."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides import capture_landscape_fit_warnings, render_beat
from theme import load_theme
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "lessons"
THEME_NAME = "cuhk-navy"
LANGS = (("en", None), ("zh", None), ("zh_hk", None), ("zh", "en"), ("zh_hk", "en"))
FRAMES = ((None, (1920, 1080)), ("9:16", (1080, 1920)))

# Representative corpus beats covering every core card visual in renderers_core.py.
# Titles on these beats fit the portrait title band; card bodies exercise wrapping,
# bilingual pairs, stacked panels, and long step rows.
CORE_CASES = (
    ("ACC/ACC-M02-DP.yaml", "hook", "title_card"),
    ("STAT/STAT-M09-T07-STATN.yaml", "hook", "title_card"),
    ("ACC/ACC-M02-DP.yaml", "define", "definition_card"),
    ("ACC/ACC-M02-DP.yaml", "formula", "formula"),
    ("ACC/ACC-M02-DP.yaml", "example", "two_column"),
    ("ACC/ACC-M01-AC.yaml", "example", "two_column"),
    ("ACC/ACC-M02-DP.yaml", "takeaway", "takeaway"),
    ("ACC/ACC-48.yaml", "takeaway", "takeaway"),
    ("STAT/STAT-M01-T15-RECAP.yaml", "answer", "takeaway"),
    ("ACC/ACC-M02-DP.yaml", "van", "example"),
    ("ACC/ACC-M02-DP.yaml", "views", "three_column"),
    ("GAME/GAME-M01-PL.yaml", "roster", "three_column"),
    ("ACC/ACC-M02-DP.yaml", "life", "big_number"),
    ("ECON/ECON-CH-QA.yaml", "number", "big_number"),
    ("ACC/ACC-03.yaml", "reveal", "steps"),
    ("ACC/ACC-09.yaml", "bridge", "steps"),
    ("ACC/ACC-06.yaml", "reveal", "steps"),
    ("P3/P3-NUM-10.yaml", "five-packs", "steps"),
    ("STAT/STAT-M01-T08-VARSTD.yaml", "variance", "steps"),
    ("GAME/GAME-M01-PO.yaml", "matrix", "payoff_matrix"),
    ("ACC/ACC-01.yaml", "ledger", "table_grid"),
    ("STAT/STAT-M01-T02-MEAN.yaml", "data", "series"),
    ("STAT/STAT-M01-T02-MEAN.yaml", "arithmetic", "steps"),
)


def _close(*images) -> None:
    for image in images:
        closer = getattr(image, "close", None)
        if callable(closer):
            closer()


def _theme():
    return load_theme(THEME_NAME)


def _load_case(rel: str, beat_id: str, visual: str):
    path = LESSONS / rel
    lesson = load_lesson(path)
    beat = next(item for item in lesson["beats"] if item.get("id") == beat_id)
    if str(beat.get("visual") or "") != visual:
        raise AssertionError(f"{rel}:{beat_id} visual {beat.get('visual')!r} != {visual!r}")
    return path, lesson, beat


def _lesson_for_frame(lesson: dict, fmt: str | None) -> dict:
    painted = dict(lesson)
    if fmt:
        painted["format"] = fmt
    elif "format" in painted:
        painted = dict(painted)
        painted.pop("format", None)
    return painted


def _bad_warnings(warnings) -> list[str]:
    return [row for row in warnings if "overflow:" in row or "collision:" in row]


class PortraitCoreCards(unittest.TestCase):
    def test_representative_core_cards_fit_portrait_and_keep_landscape_size(self):
        theme = _theme()
        seen = set()
        failures = []
        checked = 0
        for rel, beat_id, visual in CORE_CASES:
            path, lesson, beat = _load_case(rel, beat_id, visual)
            seen.add(visual)
            index = lesson["beats"].index(beat) + 1
            n = len(lesson["beats"])
            for fmt, size in FRAMES:
                painted = _lesson_for_frame(lesson, fmt)
                for code, second in LANGS:
                    checked += 1
                    image = None
                    try:
                        with capture_landscape_fit_warnings() as warnings:
                            image = render_beat(
                                beat, painted, index, n, code, theme, second_lang=second,
                            )
                        bad = _bad_warnings(warnings)
                        if image.size != size:
                            failures.append(
                                f"{path.name}:{beat_id} {fmt or '16:9'} {code}+{second or '-'} "
                                f"size={image.size}"
                            )
                        if fmt == "9:16" and bad:
                            failures.append(
                                f"{path.name}:{beat_id} portrait {code}+{second or '-'} {bad}"
                            )
                    finally:
                        _close(image)
        self.assertEqual(
            seen,
            {
                "title_card", "definition_card", "formula", "two_column", "takeaway",
                "example", "three_column", "big_number", "steps", "payoff_matrix",
                "table_grid", "series",
            },
        )
        self.assertEqual(checked, len(CORE_CASES) * len(FRAMES) * len(LANGS))
        self.assertEqual(failures, [])

    def test_calculation_layout_fits_portrait_and_keeps_landscape_size(self):
        theme = _theme()
        _path, lesson, beat = _load_case("STAT/STAT-M01-T02-MEAN.yaml", "arithmetic", "steps")
        painted_beat = dict(beat)
        painted_beat["layout"] = "calculation"
        index = lesson["beats"].index(beat) + 1
        n = len(lesson["beats"])
        failures = []
        for fmt, size in FRAMES:
            painted = _lesson_for_frame(lesson, fmt)
            for code, second in LANGS:
                image = None
                try:
                    with capture_landscape_fit_warnings() as warnings:
                        image = render_beat(
                            painted_beat, painted, index, n, code, theme, second_lang=second,
                        )
                    bad = _bad_warnings(warnings)
                    if image.size != size:
                        failures.append(
                            f"arithmetic calculation {fmt or '16:9'} {code}+{second or '-'} "
                            f"size={image.size}"
                        )
                    if fmt == "9:16" and bad:
                        failures.append(
                            f"arithmetic calculation portrait {code}+{second or '-'} {bad}"
                        )
                finally:
                    _close(image)
        self.assertEqual(failures, [])

    def test_portrait_png_closes_before_unlink(self):
        theme = _theme()
        _path, lesson, beat = _load_case("ACC/ACC-M02-DP.yaml", "define", "definition_card")
        painted = _lesson_for_frame(lesson, "9:16")
        image = None
        try:
            image = render_beat(
                beat, painted, lesson["beats"].index(beat) + 1, len(lesson["beats"]),
                "zh", theme, second_lang="en",
            )
            self.assertEqual(image.size, (1080, 1920))
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "portrait-define.png"
                image.save(dest)
                _close(image)
                image = None
                self.assertTrue(dest.is_file())
                with Image.open(dest) as saved:
                    saved.load()
                    self.assertEqual(saved.size, (1080, 1920))
                dest.unlink()
                self.assertFalse(dest.exists())
        finally:
            _close(image)


if __name__ == "__main__":
    unittest.main()
