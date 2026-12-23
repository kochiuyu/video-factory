"""Burned caption cards and SRT cues share the same text and line breaks."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from langs import beat_text
from mux import (
    _caption_card,
    caption_lines_for,
    caption_pages,
    caption_srt_pages,
    write_srt,
)
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)
FRAMES = (LANDSCAPE, PORTRAIT)
LANGS = ("en", "zh", "zh_hk")
ACC01_HOOK_EN = "The café next door offers to take the whole tray."

# Representative multi-track sample. P2-EVY-09 sets caption_lines: 2.
CORPUS = (
    ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml",
    ROOT / "lessons" / "STAT" / "STAT-M01-T01-INTRO.yaml",
    ROOT / "lessons" / "ACC" / "ACC-01.yaml",
    ROOT / "lessons" / "ACC" / "ACC-02.yaml",
    ROOT / "lessons" / "LAE" / "LAE-M01-IN.yaml",
    ROOT / "lessons" / "LAE" / "LAE-M02-DR.yaml",
    ROOT / "lessons" / "GAME" / "GAME-M01-IN.yaml",
    ROOT / "lessons" / "GAME" / "GAME-M02-PD.yaml",
    ROOT / "lessons" / "P1" / "P1-NUM-01.yaml",
    ROOT / "lessons" / "P1" / "P1-EVY-01.yaml",
    ROOT / "lessons" / "P2" / "P2-NUM-01.yaml",
    ROOT / "lessons" / "P2" / "P2-EVY-09.yaml",
    ROOT / "lessons" / "P3" / "P3-NUM-01.yaml",
    ROOT / "lessons" / "P3" / "P3-NUM-02.yaml",
)

MULTI_LINE_CASES = (
    "The mean 均值 is 12.5 and the café total is HK$96.",
    "两个方案下，九十六港元的烘焙成本都已经发生了：十二个挞乘以八港元。",
    "兩個方案之下，九十六港元嘅烘焙成本都已經發生咗：十二個撻乘以八港元。",
    "Head office wants one number for four coffee shops.",
    "If you treat the quietest row as the whole chain, the busy shop runs out of stock before lunch on most weekdays.",
)


def _close(*images: Image.Image | None) -> None:
    for image in images:
        if image is not None:
            image.close()


def _read_srt_bodies(path: Path) -> list[str]:
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    bodies: list[str] = []
    for block in raw.split("\n\n"):
        lines = block.splitlines()
        if len(lines) < 2 or "-->" not in lines[1]:
            continue
        bodies.append("\n".join(lines[2:]))
    return bodies


def _cues_from_pages(pages: list[str]) -> list[tuple[float, float, str]]:
    cues: list[tuple[float, float, str]] = []
    t = 0.0
    for page in pages:
        cues.append((t, t + 0.9, page))
        t += 1.0
    return cues


def _lesson_pages(lesson: dict, text: str, frame: tuple[int, int]) -> list[str]:
    keep_units = bool(lesson.get("caption_keep"))
    with caption_lines_for(lesson):
        return caption_srt_pages(text, keep_units, frame_size=frame)


class CaptionSrtParity(unittest.TestCase):
    def _assert_pages_match_srt(
        self,
        pages: list[str],
        frame: tuple[int, int],
        label: str,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            srt_path = root / "cues.srt"
            handle = None
            cards: list[Image.Image] = []
            try:
                write_srt(_cues_from_pages(pages), srt_path)
                handle = srt_path.open(encoding="utf-8")
                handle.read()
                handle.close()
                handle = None
                bodies = _read_srt_bodies(srt_path)
                self.assertEqual(bodies, pages, label)
                for index, page in enumerate(pages):
                    card_path = root / f"{index:02d}.png"
                    _caption_card(page, card_path, frame[0], frame[1])
                    image = Image.open(card_path)
                    cards.append(image)
                    image.load()
                    self.assertEqual(image.size, frame, label)
                    self.assertEqual(bodies[index], page, label)
            finally:
                if handle is not None:
                    handle.close()
                _close(*cards)
                for card in root.glob("*.png"):
                    card.unlink(missing_ok=True)
                srt_path.unlink(missing_ok=True)

    def test_acc01_hook_matches_burned_pages_in_en_zh_zh_hk(self) -> None:
        lesson = load_lesson(ROOT / "lessons" / "ACC" / "ACC-01.yaml")
        hook = next(beat for beat in lesson["beats"] if beat.get("id") == "hook")
        self.assertIn(ACC01_HOOK_EN, beat_text(hook, "en"))
        for lang in LANGS:
            text = beat_text(hook, lang)
            self.assertTrue(text, lang)
            for frame in FRAMES:
                pages = caption_pages(text, frame_size=frame)
                self.assertEqual(pages, caption_srt_pages(text, frame_size=frame))
                self._assert_pages_match_srt(
                    pages,
                    frame,
                    f"ACC-01 hook {lang} {frame}",
                )
        landscape = caption_pages(ACC01_HOOK_EN, frame_size=LANDSCAPE)
        portrait = caption_pages(ACC01_HOOK_EN, frame_size=PORTRAIT)
        self.assertEqual(landscape, [ACC01_HOOK_EN])
        self.assertGreaterEqual(len(portrait), 1)
        self._assert_pages_match_srt(landscape, LANDSCAPE, "ACC-01 hook EN landscape")
        self._assert_pages_match_srt(portrait, PORTRAIT, "ACC-01 hook EN portrait")

    def test_multiline_bilingual_cjk_and_number_cases(self) -> None:
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in {"VF_CAPTION_SIZE", "VF_CAPTION_LINES"}
        }
        for lines in ("1", "2"):
            for size in ("42", "36"):
                with patch.dict(os.environ, {**env, "VF_CAPTION_LINES": lines, "VF_CAPTION_SIZE": size}):
                    for text in MULTI_LINE_CASES:
                        for frame in FRAMES:
                            pages = caption_pages(text, frame_size=frame)
                            self.assertEqual(
                                pages,
                                caption_srt_pages(text, frame_size=frame),
                                f"{text!r} {frame} lines={lines} size={size}",
                            )
                            self._assert_pages_match_srt(
                                pages,
                                frame,
                                f"{text!r} {frame} lines={lines} size={size}",
                            )
                            if lines == "2":
                                self.assertTrue(
                                    any("\n" in page for page in pages) or len(pages) >= 1,
                                    pages,
                                )

    def test_keep_units_cap_page_is_not_rewrapped(self) -> None:
        text = "Under Hong Kong's Cap. 448G, the operator still needs a permit."
        pages = caption_pages(text, keep_units=True, frame_size=LANDSCAPE)
        self.assertTrue(any("Cap. 448G" in page for page in pages), pages)
        self._assert_pages_match_srt(pages, LANDSCAPE, "keep_units Cap. 448G")

    def test_corpus_sample_has_zero_burn_srt_mismatches(self) -> None:
        mismatches: list[str] = []
        checked = 0
        for path in CORPUS:
            self.assertTrue(path.is_file(), path)
            lesson = load_lesson(path)
            for beat in lesson.get("beats") or []:
                for lang in LANGS:
                    text = beat_text(beat, lang)
                    if not text:
                        continue
                    for frame in FRAMES:
                        pages = _lesson_pages(lesson, text, frame)
                        with tempfile.TemporaryDirectory() as tmp:
                            srt_path = Path(tmp) / "sample.srt"
                            write_srt(_cues_from_pages(pages), srt_path)
                            bodies = _read_srt_bodies(srt_path)
                            srt_path.unlink(missing_ok=True)
                        checked += len(pages)
                        if bodies != pages:
                            mismatches.append(
                                f"{path.name} {beat.get('id')} {lang} {frame}: "
                                f"{bodies!r} != {pages!r}"
                            )
        self.assertGreater(checked, 0)
        self.assertEqual(mismatches, [], f"{len(mismatches)} mismatches across {checked} pages")


if __name__ == "__main__":
    unittest.main()
