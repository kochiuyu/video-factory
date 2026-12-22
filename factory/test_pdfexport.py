"""Preview PDF reuse requires a matching stamp and a readable destination."""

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

from pdfexport import export_preview_pdfs, pdf_readable


LID = "PDF-REUSE"


def _save_png(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (64, 36), (12, 34, 56))
    try:
        image.save(path)
    finally:
        image.close()


def _freeze(path: Path) -> None:
    os.utime(path, (1_700_000_000, 1_700_000_000))


def _export(out_root: Path) -> tuple[list[Path], str]:
    buf = StringIO()
    with redirect_stdout(buf):
        written = export_preview_pdfs(LID, out_root, ("slides",))
    return written, buf.getvalue()


class PreviewPdfReuseTests(unittest.TestCase):
    def _lesson_tree(self, root: Path) -> Path:
        slide = root / "lessons" / LID / "slides" / "en" / "01_hook.png"
        _save_png(slide)
        return slide

    def test_pdf_readable_accepts_intact_and_rejects_truncated_or_junk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._lesson_tree(root)
            written, _ = _export(root)
            dest = written[0]
            intact = dest.read_bytes()
            self.assertTrue(pdf_readable(dest))

            dest.write_bytes(intact[: max(32, len(intact) // 3)])
            self.assertFalse(pdf_readable(dest))

            dest.write_bytes(b"not-a-pdf")
            self.assertFalse(pdf_readable(dest))

            dest.write_bytes(b"%PDF-1.4\ntruncated")
            self.assertFalse(pdf_readable(dest))

            missing = root / "gone.pdf"
            self.assertFalse(pdf_readable(missing))

    def test_intact_destination_with_matching_stamp_still_reuses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._lesson_tree(root)
            written, first_log = _export(root)
            self.assertEqual(len(written), 1)
            dest = written[0]
            self.assertTrue(dest.is_file())
            self.assertTrue(pdf_readable(dest))
            self.assertIn(f"pdf: {dest.name}", first_log)
            before = dest.read_bytes()
            _freeze(dest)

            reused, second_log = _export(root)
            self.assertEqual(reused, [dest])
            self.assertIn(f"pdf: reuse {dest.name}", second_log)
            self.assertEqual(int(dest.stat().st_mtime), 1_700_000_000)
            self.assertEqual(dest.read_bytes(), before)
            self.assertTrue(pdf_readable(dest))

    def test_truncated_destination_with_matching_stamp_is_rewritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._lesson_tree(root)
            written, _ = _export(root)
            dest = written[0]
            mark = dest.with_name(dest.name + ".stamp")
            stamp_before = mark.read_text(encoding="utf-8")
            intact = dest.read_bytes()
            dest.write_bytes(intact[: max(32, len(intact) // 3)])
            self.assertEqual(mark.read_text(encoding="utf-8"), stamp_before)
            self.assertFalse(pdf_readable(dest))
            _freeze(dest)

            rewritten, log = _export(root)
            self.assertEqual(rewritten, [dest])
            self.assertNotIn(f"pdf: reuse {dest.name}", log)
            self.assertIn(f"pdf: {dest.name}", log)
            self.assertNotEqual(int(dest.stat().st_mtime), 1_700_000_000)
            self.assertGreater(dest.stat().st_size, len(intact) // 3)
            self.assertTrue(pdf_readable(dest))
            self.assertEqual(mark.read_text(encoding="utf-8"), stamp_before)

    def test_junk_destination_with_matching_stamp_is_rewritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._lesson_tree(root)
            written, _ = _export(root)
            dest = written[0]
            mark = dest.with_name(dest.name + ".stamp")
            stamp_before = mark.read_text(encoding="utf-8")
            dest.write_bytes(b"not-a-pdf")
            self.assertEqual(mark.read_text(encoding="utf-8"), stamp_before)
            _freeze(dest)

            rewritten, log = _export(root)
            self.assertEqual(rewritten, [dest])
            self.assertNotIn(f"pdf: reuse {dest.name}", log)
            self.assertTrue(pdf_readable(dest))
            self.assertNotEqual(int(dest.stat().st_mtime), 1_700_000_000)
            self.assertEqual(mark.read_text(encoding="utf-8"), stamp_before)
