"""stills_for_beat lists staged stills only when every planned _sN file exists."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from slides.staging import stills_for_beat


def _tiny(path: Path) -> None:
    path.write_bytes(b"png")


class StillsForBeat(unittest.TestCase):
    def test_complete_staged_plan_returns_three_staged_paths(self) -> None:
        beat = {"id": "why"}
        with tempfile.TemporaryDirectory() as tmp:
            slide_dir = Path(tmp)
            staged = [
                slide_dir / "01_why_s1.png",
                slide_dir / "01_why_s2.png",
                slide_dir / "01_why_s3.png",
            ]
            _tiny(slide_dir / "01_why.png")
            for path in staged:
                _tiny(path)
            self.assertEqual(
                stills_for_beat(slide_dir, 1, beat, [1, 2, 3]),
                staged,
            )

    def test_missing_middle_stage_returns_empty(self) -> None:
        beat = {"id": "why"}
        with tempfile.TemporaryDirectory() as tmp:
            slide_dir = Path(tmp)
            _tiny(slide_dir / "01_why.png")
            _tiny(slide_dir / "01_why_s1.png")
            missing = slide_dir / "01_why_s2.png"
            _tiny(missing)
            _tiny(slide_dir / "01_why_s3.png")
            missing.unlink()
            self.assertEqual(stills_for_beat(slide_dir, 1, beat, [1, 2, 3]), [])

    def test_unstaged_plan_returns_base_png(self) -> None:
        beat = {"id": "why"}
        with tempfile.TemporaryDirectory() as tmp:
            slide_dir = Path(tmp)
            base = slide_dir / "01_why.png"
            _tiny(base)
            self.assertEqual(stills_for_beat(slide_dir, 1, beat, [0]), [base])


if __name__ == "__main__":
    unittest.main()
