"""Caption-preview reuse keeps staged _sN and multi-page _cN frames."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from preview import list_preview_pngs, render_caption_previews
from slides import list_slide_pngs


LONG_CAPTION = (
    "The mean is a balance point that uses every value in the list, "
    "including the far outlier that pulls the average away from the middle. "
    "A long caption like this should wrap onto several cards so the bar stays readable. "
    "Keep reading until the last sentence lands on its own page."
)


def _close(*images: Image.Image | None) -> None:
    for image in images:
        if image is not None:
            image.close()


def _names(paths: list[Path]) -> list[str]:
    return sorted(path.name for path in paths)


def _assert_pngs_readable(test: unittest.TestCase, paths: list[Path]) -> None:
    for path in paths:
        image = None
        try:
            image = Image.open(path)
            image.load()
            test.assertEqual(image.format, "PNG", path.name)
            test.assertGreater(image.size[0], 0)
        finally:
            _close(image)


def _staged_lesson() -> dict:
    return {
        "id": "PREVIEW-STAGE",
        "title_en": "Mean",
        "title_zh": "均值",
        "beats": [{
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
        }],
    }


def _short_lesson() -> dict:
    return {
        "id": "PREVIEW-SHORT",
        "title_en": "Mean",
        "title_zh": "均值",
        "beats": [{
            "id": "hook",
            "visual": "title_card",
            "seconds": 8,
            "kicker_en": "STAT",
            "title_en": "What the mean keeps",
            "title_zh": "平均数留下什么",
            "en": "The mean is a balance point.",
            "zh": "平均数是平衡点。",
        }],
    }


def _long_lesson() -> dict:
    lesson = _short_lesson()
    lesson["id"] = "PREVIEW-LONG"
    lesson["beats"][0]["en"] = LONG_CAPTION
    return lesson


def _mixed_lesson() -> dict:
    return {
        "id": "PREVIEW-MIXED",
        "title_en": "Mean",
        "title_zh": "均值",
        "beats": [
            {
                "id": "hook",
                "visual": "title_card",
                "seconds": 8,
                "kicker_en": "STAT",
                "title_en": "What the mean keeps",
                "title_zh": "平均数留下什么",
                "en": "The mean is a balance point.",
                "zh": "平均数是平衡点。",
            },
            {
                "id": "why",
                "visual": "title_card",
                "seconds": 8,
                "kicker_en": "WHY",
                "title_en": "Why the mean moves",
                "title_zh": "均值为什么会动",
                "en": LONG_CAPTION,
                "zh": "平均数是平衡点。",
            },
        ],
    }


def _render(lesson: dict, out_dir: Path) -> tuple[list[Path], str]:
    log = StringIO()
    with redirect_stdout(log):
        paths = render_caption_previews(
            lesson, [], out_dir, langs=["en"], match_titles=True, stage_cards=True,
        )
    return paths, log.getvalue()


class PreviewListingKeepsSuffixes(unittest.TestCase):
    def test_list_slide_pngs_still_drops_staged_and_caption_pages(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("01_hook.png", "01_vs_s1.png", "02_why_c1.png", "notes.txt"):
                (folder / name).write_bytes(b"x")
            self.assertEqual(_names(list_slide_pngs(folder)), ["01_hook.png"])
            self.assertEqual(
                _names(list_preview_pngs(folder)),
                ["01_hook.png", "01_vs_s1.png", "02_why_c1.png"],
            )


class CaptionPreviewReuse(unittest.TestCase):
    def test_staged_second_run_returns_the_same_stage_frames(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            first, _ = _render(_staged_lesson(), out_dir)
            first_names = _names(first)
            self.assertEqual(first_names, ["01_vs_s1.png", "01_vs_s2.png", "01_vs_s3.png"])
            _assert_pngs_readable(self, first)
            second, log = _render(_staged_lesson(), out_dir)
            self.assertEqual(_names(second), first_names)
            self.assertIn("preview reuse en (3 png)", log)
            _assert_pngs_readable(self, second)

    def test_long_caption_second_run_returns_the_same_page_frames(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            first, _ = _render(_long_lesson(), out_dir)
            first_names = _names(first)
            self.assertGreaterEqual(len(first_names), 2)
            self.assertTrue(all(name.startswith("01_hook_c") for name in first_names))
            _assert_pngs_readable(self, first)
            second, log = _render(_long_lesson(), out_dir)
            self.assertEqual(_names(second), first_names)
            self.assertIn(f"preview reuse en ({len(first_names)} png)", log)
            _assert_pngs_readable(self, second)

    def test_mixed_short_and_long_second_run_returns_every_first_frame(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            first, _ = _render(_mixed_lesson(), out_dir)
            first_names = _names(first)
            self.assertIn("01_hook.png", first_names)
            page_names = [name for name in first_names if name.startswith("02_why_c")]
            self.assertGreaterEqual(len(page_names), 2)
            self.assertEqual(len(first_names), 1 + len(page_names))
            _assert_pngs_readable(self, first)
            second, log = _render(_mixed_lesson(), out_dir)
            self.assertEqual(_names(second), first_names)
            self.assertIn(f"preview reuse en ({len(first_names)} png)", log)
            _assert_pngs_readable(self, second)

    def test_short_unstaged_reuse_still_returns_the_base_png(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            first, _ = _render(_short_lesson(), out_dir)
            self.assertEqual(_names(first), ["01_hook.png"])
            _assert_pngs_readable(self, first)
            second, log = _render(_short_lesson(), out_dir)
            self.assertEqual(_names(second), ["01_hook.png"])
            self.assertIn("preview reuse en (1 png)", log)
            _assert_pngs_readable(self, second)

    def test_junk_preview_frame_renders_again_and_intact_reuse_keeps_mtimes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            first, _ = _render(_mixed_lesson(), out_dir)
            first_names = _names(first)
            dest = out_dir / "preview" / "en"
            frames = [dest / name for name in first_names]
            _assert_pngs_readable(self, frames)
            frozen = 1_700_000_000
            for path in frames:
                os.utime(path, (frozen, frozen))
            second, reuse_log = _render(_mixed_lesson(), out_dir)
            self.assertEqual(_names(second), first_names)
            self.assertIn(f"preview reuse en ({len(first_names)} png)", reuse_log)
            for path in frames:
                self.assertEqual(int(path.stat().st_mtime), frozen, path.name)

            junk = dest / first_names[-1]
            stamp_before = (dest / ".stamp").read_text(encoding="utf-8")
            junk.write_bytes(b"not-a-png")
            self.assertEqual((dest / ".stamp").read_text(encoding="utf-8"), stamp_before)
            third, log = _render(_mixed_lesson(), out_dir)
            self.assertEqual(_names(third), first_names)
            self.assertNotIn("preview reuse", log)
            self.assertIn("preview stamp en:", log)
            self.assertTrue(junk.is_file())
            self.assertEqual((dest / ".stamp").read_text(encoding="utf-8"), stamp_before)
            _assert_pngs_readable(self, third)

    def test_incomplete_preview_set_renders_again_and_rewrites_the_stamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            first, _ = _render(_mixed_lesson(), out_dir)
            first_names = _names(first)
            dest = out_dir / "preview" / "en"
            missing = dest / first_names[-1]
            missing.unlink()
            stamp_before = (dest / ".stamp").read_text(encoding="utf-8")
            second, log = _render(_mixed_lesson(), out_dir)
            self.assertEqual(_names(second), first_names)
            self.assertNotIn("preview reuse", log)
            self.assertIn("preview stamp en:", log)
            self.assertTrue(missing.is_file())
            self.assertEqual((dest / ".stamp").read_text(encoding="utf-8"), stamp_before)
            _assert_pngs_readable(self, second)

    def test_deleted_base_png_is_restored_when_another_beat_png_remains(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            first, _ = _render(_mixed_lesson(), out_dir)
            _assert_pngs_readable(self, first)
            slide_dir = out_dir / "slides" / "en"
            missing = slide_dir / "01_hook.png"
            remaining = slide_dir / "02_why.png"
            self.assertTrue(missing.is_file())
            self.assertTrue(remaining.is_file())
            missing.unlink()
            second, log = _render(_mixed_lesson(), out_dir)
            self.assertTrue(missing.is_file())
            self.assertTrue(remaining.is_file())
            self.assertIn("preview slides rebuilt en", log)
            self.assertIn("01_hook.png", _names(second))
            _assert_pngs_readable(self, [missing, remaining])
            _assert_pngs_readable(self, second)

    def test_complete_slide_folder_skips_base_rebuild(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            first, _ = _render(_mixed_lesson(), out_dir)
            first_names = _names(first)
            slide_dir = out_dir / "slides" / "en"
            pngs = sorted(slide_dir.glob("*.png"))
            self.assertTrue(pngs)
            frozen = 1_700_000_000
            for path in pngs:
                os.utime(path, (frozen, frozen))
            second, log = _render(_mixed_lesson(), out_dir)
            self.assertEqual(_names(second), first_names)
            self.assertNotIn("preview slides rebuilt", log)
            self.assertIn(f"preview reuse en ({len(first_names)} png)", log)
            for path in pngs:
                self.assertEqual(int(path.stat().st_mtime), frozen, path.name)
            _assert_pngs_readable(self, second)


if __name__ == "__main__":
    unittest.main()
