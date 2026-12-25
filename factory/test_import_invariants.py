"""Deck-import invariants for empty notes, overlay grouping, and languages.

Imported decks default to a single declared language, keep POSIX image paths,
and expose empty overlay stages so Author can fill narration later.
"""

from __future__ import annotations

import io
import os
import random
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import yaml

import app
import import_deck
from test_import_deck import make_pdf, make_slides


SEED = 20261225
REPO_ROOT = Path(__file__).resolve().parents[1]


class ParseLanguagesInvariant(unittest.TestCase):
    def test_language_lists_are_canonical_distinct_and_nonempty_when_valid(self) -> None:
        rng = random.Random(SEED)
        allowed = list(import_deck.LANGUAGES)
        self.assertEqual(import_deck.parse_languages("en"), ["en"])
        self.assertEqual(import_deck.parse_languages("zh,en"), ["en", "zh"])
        self.assertEqual(import_deck.parse_languages("zh_hk,zh,en"), ["en", "zh", "zh_hk"])
        for _ in range(12):
            picked = [code for code in allowed if rng.random() < 0.6] or ["en"]
            raw = ",".join(rng.sample(picked, k=len(picked)))
            parsed = import_deck.parse_languages(raw)
            self.assertEqual(parsed, [code for code in allowed if code in picked])
            self.assertEqual(len(parsed), len(set(parsed)))
        for bad in ("", "fr", "en,en,fr", "EN"):
            with self.subTest(bad=bad):
                with self.assertRaises(import_deck.ImportDeckError):
                    import_deck.parse_languages(bad)


class DeckImportLessonInvariant(unittest.TestCase):
    def setUp(self) -> None:
        overrides = patch.dict(os.environ, {"VF_LATEX": "", "VF_SOFFICE": "", "VF_PDFTOPPM": ""})
        overrides.start()
        self.addCleanup(overrides.stop)
        temporary = tempfile.TemporaryDirectory(dir=REPO_ROOT)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.pdf = self.root / "lecture.pdf"
        self.slides = self.root / "exported"
        self.out = self.root / "lesson"
        make_pdf(self.pdf, 3)

    def run_cli(self, *args: str | Path) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = import_deck.main([str(arg) for arg in args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_empty_notes_leave_blank_speech_posix_paths_and_declared_english(self) -> None:
        make_slides(self.slides, count=3)
        code, _stdout, stderr = self.run_cli(
            self.pdf, "--out", self.out, "--slides-dir", self.slides, "--languages", "en",
        )
        self.assertEqual(code, 0, stderr)
        lesson = yaml.safe_load((self.out / "LECTURE.yaml").read_text(encoding="utf-8"))
        self.assertEqual(lesson["languages"], ["en"])
        self.assertNotIn("title_zh", lesson)
        for beat in lesson["beats"]:
            self.assertEqual(beat["visual"], "deck_slide")
            self.assertEqual(beat["en"], "")
            self.assertNotIn("\\", beat["image"])
            self.assertTrue(beat["image"].startswith("slides/"))
            self.assertTrue((self.out / beat["image"]).is_file())
        self.assertIn("Missing narration", stderr)

    def test_grouped_overlays_keep_stage_images_when_notes_are_empty(self) -> None:
        make_pdf(self.pdf, count=4, labels=["1", "1", "1", "2"])
        make_slides(self.slides, count=4)
        code, _stdout, stderr = self.run_cli(
            self.pdf,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
            "--group-overlays",
        )
        self.assertEqual(code, 0, stderr)
        lesson = yaml.safe_load((self.out / "LECTURE.yaml").read_text(encoding="utf-8"))
        self.assertEqual(lesson["languages"], ["en"])
        self.assertEqual(len(lesson["beats"]), 2)
        first, second = lesson["beats"]
        self.assertEqual(app._overlay_stages(first), ["s1", "s2", "s3"])
        for index in range(1, 4):
            self.assertEqual(first[f"s{index}_image"], f"slides/slide-{index:03d}.png")
            self.assertNotIn("\\", first[f"s{index}_image"])
        self.assertEqual(second["image"], "slides/slide-004.png")
        self.assertEqual(second["visual"], "deck_slide")

    def test_seeded_language_flags_write_only_declared_titles(self) -> None:
        make_slides(self.slides, count=3)
        flags = ("en", "zh,en", "zh_hk", "zh_hk,en")
        for flag in flags:
            with self.subTest(flag=flag):
                out = self.root / f"lesson-{flag.replace(',', '-')}"
                code, _stdout, stderr = self.run_cli(
                    self.pdf, "--out", out, "--slides-dir", self.slides, "--languages", flag,
                )
                self.assertEqual(code, 0, stderr)
                lesson = yaml.safe_load((out / "LECTURE.yaml").read_text(encoding="utf-8"))
                expected = import_deck.parse_languages(flag)
                self.assertEqual(lesson["languages"], expected)
                for code_name in ("en", "zh", "zh_hk"):
                    key = f"title_{code_name}"
                    if code_name in expected:
                        self.assertIn(key, lesson)
                    else:
                        self.assertNotIn(key, lesson)


if __name__ == "__main__":
    unittest.main()
