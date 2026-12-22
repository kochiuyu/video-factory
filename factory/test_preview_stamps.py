"""Content-addressed preview stamps for PDFs, contact sheets, and caption previews."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

import yaml
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cache import (
    atomic_write_text,
    folder_stamp_ok,
    read_stamp_text,
    stamp_ok,
    write_folder_stamp,
    write_mark,
)
from contact_sheet import SUMMARY_NAME, main as contact_main, write_lesson_sheets
from pdfexport import export_preview_pdfs, pdf_readable
from preview import render_caption_previews


FROZEN = 1_700_000_000


def _close(*images: Image.Image | None) -> None:
    for image in images:
        if image is None:
            continue
        try:
            image.close()
        except Exception:
            pass


def _save_png(path: Path, size: tuple[int, int] = (64, 36), color: tuple[int, int, int] = (12, 34, 56)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", size, color)
    try:
        image.save(path)
    finally:
        _close(image)


def _freeze(path: Path) -> None:
    os.utime(path, (FROZEN, FROZEN))


def _mtime(path: Path) -> int:
    return int(path.stat().st_mtime)


def _capture(fn, *args, **kwargs) -> tuple[object, str]:
    buf = StringIO()
    with redirect_stdout(buf):
        result = fn(*args, **kwargs)
    return result, buf.getvalue()


def _lesson(lid: str = "STAMP-PREVIEW") -> dict:
    return {
        "id": lid,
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


def _write_yaml(path: Path, lesson: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(lesson, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


class CacheStampHelpers(unittest.TestCase):
    def test_atomic_write_and_corrupt_or_missing_stamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "artifact.bin"
            dest.write_bytes(b"payload")
            write_mark(dest, "abc123")
            self.assertTrue(stamp_ok(dest, "abc123"))
            leftovers = list(Path(tmp).glob("*.tmp"))
            self.assertEqual(leftovers, [])

            mark = dest.with_name(dest.name + ".stamp")
            mark.write_bytes(b"\xff\xfe not-a-stamp")
            self.assertEqual(read_stamp_text(mark), "")
            self.assertFalse(stamp_ok(dest, "abc123"))

            mark.unlink()
            self.assertFalse(stamp_ok(dest, "abc123"))

            folder = Path(tmp) / "sheet"
            write_folder_stamp(folder, "folder-key")
            self.assertTrue(folder_stamp_ok(folder, "folder-key"))
            atomic_write_text(folder / ".stamp", "other\n")
            self.assertFalse(folder_stamp_ok(folder, "folder-key"))


class PdfPreviewStamps(unittest.TestCase):
    lid = "PDF-STAMP"

    def _tree(self, root: Path) -> Path:
        slide = root / "lessons" / self.lid / "slides" / "en" / "01_hook.png"
        _save_png(slide)
        return slide

    def _export(self, root: Path, **kwargs):
        return _capture(export_preview_pdfs, self.lid, root, ("slides",), **kwargs)

    def test_first_run_writes_pdf_and_sha256_stamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._tree(root)
            written, log = self._export(root, lesson=_lesson(self.lid))
            self.assertEqual(len(written), 1)
            dest = written[0]
            mark = dest.with_name(dest.name + ".stamp")
            self.assertTrue(dest.is_file())
            self.assertTrue(pdf_readable(dest))
            self.assertTrue(mark.is_file())
            stamp = mark.read_text(encoding="utf-8").strip()
            self.assertEqual(len(stamp), 64)
            self.assertRegex(stamp, r"^[0-9a-f]{64}$")
            self.assertIn(f"pdf: {dest.name}", log)
            self.assertNotIn("pdf: reuse", log)

    def test_second_identical_run_skips_regeneration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._tree(root)
            written, _ = self._export(root, lesson=_lesson(self.lid))
            dest = written[0]
            before = dest.read_bytes()
            _freeze(dest)
            with mock.patch("pdfexport._write_pdf", wraps=__import__("pdfexport")._write_pdf) as spy:
                reused, log = self._export(root, lesson=_lesson(self.lid))
            self.assertEqual(reused, [dest])
            self.assertIn(f"pdf: reuse {dest.name}", log)
            self.assertEqual(_mtime(dest), FROZEN)
            self.assertEqual(dest.read_bytes(), before)
            spy.assert_not_called()

    def test_changed_png_lesson_theme_format_or_layout_regenerates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slide = self._tree(root)
            lesson = _lesson(self.lid)
            written, _ = self._export(root, lesson=lesson)
            dest = written[0]
            stamp_path = dest.with_name(dest.name + ".stamp")
            original = stamp_path.read_text(encoding="utf-8")

            _save_png(slide, color=(90, 10, 10))
            rewritten, log = self._export(root, lesson=lesson)
            self.assertEqual(rewritten, [dest])
            self.assertNotIn("pdf: reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            changed = dict(lesson)
            changed["title_en"] = "Median"
            _, log = self._export(root, lesson=changed)
            self.assertNotIn("pdf: reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            _, log = self._export(root, lesson=changed, theme="high-contrast")
            self.assertNotIn("pdf: reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            _, log = self._export(root, lesson=changed, theme="high-contrast", size=(1080, 1920))
            self.assertNotIn("pdf: reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            with mock.patch("pdfexport.LAYOUT_VERSION", "layout-changed"):
                _, log = self._export(root, lesson=changed, theme="high-contrast", size=(1080, 1920))
            self.assertNotIn("pdf: reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

    def test_force_missing_output_and_corrupt_stamp_regenerate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._tree(root)
            written, _ = self._export(root, lesson=_lesson(self.lid))
            dest = written[0]
            mark = dest.with_name(dest.name + ".stamp")
            _freeze(dest)
            _, log = self._export(root, lesson=_lesson(self.lid), force=True)
            self.assertNotIn("pdf: reuse", log)
            self.assertNotEqual(_mtime(dest), FROZEN)
            self.assertTrue(pdf_readable(dest))

            dest.unlink()
            self.assertTrue(mark.is_file())
            rewritten, log = self._export(root, lesson=_lesson(self.lid))
            self.assertEqual(rewritten, [dest])
            self.assertTrue(dest.is_file())
            self.assertNotIn("pdf: reuse", log)

            mark.write_bytes(b"\xff\xfe corrupt")
            _freeze(dest)
            _, log = self._export(root, lesson=_lesson(self.lid))
            self.assertNotIn("pdf: reuse", log)
            self.assertNotEqual(_mtime(dest), FROZEN)
            self.assertTrue(pdf_readable(dest))
            self.assertEqual(len(mark.read_text(encoding="utf-8").strip()), 64)


class ContactSheetStamps(unittest.TestCase):
    def _setup(self, root: Path) -> tuple[dict, Path, Path]:
        lesson = _lesson("SHEET-STAMP")
        yaml_path = _write_yaml(root / "SHEET-STAMP.yaml", lesson)
        out_dir = root / "out" / "SHEET-STAMP"
        _save_png(out_dir / "slides" / "en" / "01_hook.png", size=(320, 180))
        return lesson, yaml_path, out_dir

    def _write(self, lesson: dict, out_dir: Path, yaml_path: Path, **kwargs):
        opts = dict(
            yaml_path=yaml_path,
            wanted_cells=["en"],
            theme_name="cuhk-navy",
            render=False,
        )
        opts.update(kwargs)
        return _capture(write_lesson_sheets, lesson, out_dir, **opts)

    def test_first_run_writes_sheet_manifest_and_stamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson, yaml_path, out_dir = self._setup(root)
            manifest, log = self._write(lesson, out_dir, yaml_path)
            dest = out_dir / "contact-sheets"
            sheet = dest / "en.png"
            self.assertTrue(sheet.is_file())
            self.assertTrue((dest / "manifest.json").is_file())
            stamp = (dest / ".stamp").read_text(encoding="utf-8").strip()
            self.assertEqual(len(stamp), 64)
            self.assertIn(str(sheet), manifest["written"])
            self.assertIn("contact-sheet:", log)
            image = None
            try:
                image = Image.open(sheet)
                image.load()
                self.assertEqual(image.format, "PNG")
            finally:
                _close(image)

    def test_second_identical_run_skips_and_summary_json_stays_accurate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson, yaml_path, out_dir = self._setup(root)
            first, _ = self._write(lesson, out_dir, yaml_path, summary_json=True)
            sheet = out_dir / "contact-sheets" / "en.png"
            summary = out_dir / "contact-sheets" / SUMMARY_NAME
            self.assertTrue(summary.is_file())
            first_summary = json.loads(summary.read_text(encoding="utf-8"))
            _freeze(sheet)
            with mock.patch("contact_sheet.compose_sheet", wraps=__import__("contact_sheet").compose_sheet) as spy:
                second, log = self._write(lesson, out_dir, yaml_path, summary_json=True)
            spy.assert_not_called()
            self.assertIn("contact-sheet: reuse", log)
            self.assertEqual(_mtime(sheet), FROZEN)
            self.assertEqual(second["lesson_id"], first["lesson_id"])
            self.assertEqual(second["sheets"], first["sheets"])
            self.assertTrue(summary.is_file())
            second_summary = json.loads(summary.read_text(encoding="utf-8"))
            self.assertEqual(second_summary["lesson_id"], first_summary["lesson_id"])
            self.assertEqual(second_summary["sheets"], first_summary["sheets"])
            self.assertEqual(second_summary["kind"], "contact-sheet-summary")
            self.assertEqual(second.get("summary"), str(summary))

    def test_changed_input_option_or_layout_regenerates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson, yaml_path, out_dir = self._setup(root)
            self._write(lesson, out_dir, yaml_path)
            sheet = out_dir / "contact-sheets" / "en.png"
            stamp_path = out_dir / "contact-sheets" / ".stamp"
            original = stamp_path.read_text(encoding="utf-8")

            _save_png(out_dir / "slides" / "en" / "01_hook.png", size=(320, 180), color=(1, 2, 3))
            _, log = self._write(lesson, out_dir, yaml_path)
            self.assertNotIn("reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            _, log = self._write(lesson, out_dir, yaml_path, captions=True)
            self.assertNotIn("reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            _, log = self._write(lesson, out_dir, yaml_path, captions=True, format_override="9:16")
            self.assertNotIn("reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            _, log = self._write(
                lesson, out_dir, yaml_path, captions=True, format_override="9:16", measure_fit=True,
            )
            self.assertNotIn("reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            _, log = self._write(
                lesson, out_dir, yaml_path,
                captions=True, format_override="9:16", measure_fit=True, summary_json=True,
            )
            self.assertNotIn("reuse", log)
            self.assertTrue((out_dir / "contact-sheets" / SUMMARY_NAME).is_file())
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            _, log = self._write(
                lesson, out_dir, yaml_path,
                captions=True, format_override="9:16", measure_fit=True, summary_json=True,
                theme_name="high-contrast",
            )
            self.assertNotIn("reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            with mock.patch("contact_sheet.LAYOUT_VERSION", "layout-changed"):
                _, log = self._write(
                    lesson, out_dir, yaml_path,
                    captions=True, format_override="9:16", measure_fit=True, summary_json=True,
                    theme_name="high-contrast",
                )
            self.assertNotIn("reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)
            self.assertTrue(sheet.is_file())

    def test_force_missing_output_and_corrupt_stamp_regenerate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson, yaml_path, out_dir = self._setup(root)
            self._write(lesson, out_dir, yaml_path, summary_json=True)
            sheet = out_dir / "contact-sheets" / "en.png"
            stamp_path = out_dir / "contact-sheets" / ".stamp"
            _freeze(sheet)
            _, log = self._write(lesson, out_dir, yaml_path, summary_json=True, force=True)
            self.assertNotIn("reuse", log)
            self.assertNotEqual(_mtime(sheet), FROZEN)

            sheet.unlink()
            _, log = self._write(lesson, out_dir, yaml_path, summary_json=True)
            self.assertTrue(sheet.is_file())
            self.assertNotIn("reuse", log)
            summary = json.loads((out_dir / "contact-sheets" / SUMMARY_NAME).read_text(encoding="utf-8"))
            self.assertEqual(summary["lesson_id"], "SHEET-STAMP")

            stamp_path.write_bytes(b"\xff\xfe corrupt")
            _freeze(sheet)
            manifest, log = self._write(lesson, out_dir, yaml_path, summary_json=True)
            self.assertNotIn("reuse", log)
            self.assertNotEqual(_mtime(sheet), FROZEN)
            self.assertEqual(len(stamp_path.read_text(encoding="utf-8").strip()), 64)
            self.assertEqual(manifest["lesson_id"], "SHEET-STAMP")
            self.assertTrue((out_dir / "contact-sheets" / SUMMARY_NAME).is_file())

    def test_cli_force_and_fit_check_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson, yaml_path, _out_dir = self._setup(root)
            cli_root = root / "cli-out"
            out_dir = cli_root / "lessons" / "SHEET-STAMP"
            _save_png(out_dir / "slides" / "en" / "01_hook.png", size=(320, 180))
            self._write(lesson, out_dir, yaml_path)
            sheet = out_dir / "contact-sheets" / "en.png"
            _freeze(sheet)
            buf = StringIO()
            with redirect_stdout(buf):
                code = contact_main([
                    str(yaml_path), "--out", str(cli_root), "--cells", "en", "--force",
                ])
            self.assertEqual(code, 0)
            self.assertNotEqual(_mtime(sheet), FROZEN)
            parser_help = StringIO()
            with redirect_stdout(parser_help):
                with self.assertRaises(SystemExit):
                    contact_main(["--help"])
            help_text = parser_help.getvalue()
            self.assertIn("--force", help_text)
            self.assertIn("--fit-check", help_text)
            self.assertIn("--summary-json", help_text)


class CaptionPreviewStamps(unittest.TestCase):
    def _render(self, lesson: dict, out_dir: Path, **kwargs):
        opts = dict(langs=["en"], match_titles=True, stage_cards=True)
        opts.update(kwargs)
        return _capture(render_caption_previews, lesson, [], out_dir, **opts)

    def test_first_run_writes_frames_and_stamp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            paths, log = self._render(_lesson("CAP-STAMP"), out_dir)
            self.assertTrue(paths)
            dest = out_dir / "preview" / "en"
            stamp = (dest / ".stamp").read_text(encoding="utf-8").strip()
            self.assertEqual(len(stamp), 64)
            self.assertIn("preview stamp en:", log)
            for path in paths:
                image = None
                try:
                    image = Image.open(path)
                    image.load()
                    self.assertEqual(image.format, "PNG")
                finally:
                    _close(image)

    def test_second_identical_run_skips_regeneration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            first, _ = self._render(_lesson("CAP-STAMP"), out_dir)
            frames = list(first)
            for path in frames:
                _freeze(path)
            with mock.patch(
                "preview._stamp_caption_frame",
                wraps=__import__("preview")._stamp_caption_frame,
            ) as spy:
                second, log = self._render(_lesson("CAP-STAMP"), out_dir)
            spy.assert_not_called()
            self.assertEqual(sorted(p.name for p in second), sorted(p.name for p in first))
            self.assertIn("preview reuse en", log)
            for path in frames:
                self.assertEqual(_mtime(path), FROZEN)

    def test_changed_caption_theme_or_layout_regenerates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            lesson = _lesson("CAP-STAMP")
            self._render(lesson, out_dir)
            dest = out_dir / "preview" / "en"
            stamp_path = dest / ".stamp"
            original = stamp_path.read_text(encoding="utf-8")

            changed = _lesson("CAP-STAMP")
            changed["beats"][0]["en"] = "The median ignores the outlier."
            _, log = self._render(changed, out_dir)
            self.assertNotIn("preview reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            from theme import load_theme

            theme_log = StringIO()
            with redirect_stdout(theme_log):
                theme = load_theme("high-contrast")
            _, log = self._render(changed, out_dir, theme=theme)
            self.assertNotIn("preview reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

            original = stamp_path.read_text(encoding="utf-8")
            with mock.patch("preview.LAYOUT_VERSION", "layout-changed"):
                _, log = self._render(changed, out_dir, theme=theme)
            self.assertNotIn("preview reuse", log)
            self.assertNotEqual(stamp_path.read_text(encoding="utf-8"), original)

    def test_force_missing_output_and_corrupt_stamp_regenerate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            lesson = _lesson("CAP-STAMP")
            first, _ = self._render(lesson, out_dir)
            dest = out_dir / "preview" / "en"
            frame = first[0]
            _freeze(frame)
            _, log = self._render(lesson, out_dir, force=True)
            self.assertNotIn("preview reuse", log)
            self.assertTrue(frame.is_file())
            self.assertNotEqual(_mtime(frame), FROZEN)

            frame.unlink()
            rewritten, log = self._render(lesson, out_dir)
            self.assertTrue(frame.is_file())
            self.assertNotIn("preview reuse", log)
            self.assertEqual(sorted(p.name for p in rewritten), sorted(p.name for p in first))

            stamp_path = dest / ".stamp"
            stamp_path.write_bytes(b"\xff\xfe corrupt")
            _freeze(frame)
            _, log = self._render(lesson, out_dir)
            self.assertNotIn("preview reuse", log)
            self.assertNotEqual(_mtime(frame), FROZEN)
            self.assertEqual(len(stamp_path.read_text(encoding="utf-8").strip()), 64)

    def test_build_cli_force_and_bundle_help(self) -> None:
        import build

        help_buf = StringIO()
        with mock.patch.object(sys, "argv", ["build.py", "--help"]):
            with redirect_stdout(help_buf):
                with self.assertRaises(SystemExit) as raised:
                    build.main()
        self.assertEqual(raised.exception.code, 0)
        help_text = help_buf.getvalue()
        self.assertIn("--force", help_text)
        self.assertIn("--caption-preview", help_text)
        self.assertIn("LAE", help_text)
        self.assertIn("GAME", help_text)
        self.assertIn("_packs", help_text)
        self.assertNotIn("CUHK-VF-<ECON|ACC|GBA>.zip from existing out/ files", help_text)


if __name__ == "__main__":
    unittest.main()
