"""Excel import/export must release workbook handles in the same process."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import xlsx_lesson
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
MEAN = ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml"


def _track_close(workbook):
    state = {"closed": False}
    original = workbook.close

    def close():
        state["closed"] = True
        return original()

    workbook.close = close
    return state


class WorkbookHandleTests(unittest.TestCase):
    def _copy_lesson(self, root: Path) -> Path:
        lesson = root / MEAN.name
        shutil.copyfile(MEAN, lesson)
        return lesson

    def test_import_then_unlink_xlsx(self):
        original = load_lesson(MEAN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = self._copy_lesson(root)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            opened = []
            real_load = xlsx_lesson.load_workbook

            def tracking_load(*args, **kwargs):
                workbook = real_load(*args, **kwargs)
                opened.append((workbook, _track_close(workbook)))
                return workbook

            with patch.object(xlsx_lesson, "load_workbook", side_effect=tracking_load):
                result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            self.assertEqual(load_lesson(lesson)["quiz"], original["quiz"])
            self.assertEqual(len(opened), 1)
            self.assertTrue(opened[0][1]["closed"])
            book.unlink()
            self.assertFalse(book.exists())

    def test_import_then_replace_xlsx(self):
        original = load_lesson(MEAN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = self._copy_lesson(root)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            replacement = root / "replacement.xlsx"
            xlsx_lesson.export_lesson(original, replacement)
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            replacement.replace(book)
            self.assertTrue(book.is_file())
            again = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(again["ok"], again)
            book.unlink()
            self.assertFalse(book.exists())

    def test_merge_error_still_closes_and_unlinks(self):
        original = load_lesson(MEAN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            workbook = xlsx_lesson.load_workbook(book)
            try:
                sheet = workbook["Lesson"]
                for row in range(2, sheet.max_row + 1):
                    if sheet.cell(row, 1).value == "duration_target_s":
                        sheet.cell(row, 2).value = "not-a-number"
                        break
                else:
                    self.fail("Lesson sheet is missing duration_target_s")
                workbook.save(book)
            finally:
                workbook.close()

            opened = []
            real_load = xlsx_lesson.load_workbook

            def tracking_load(*args, **kwargs):
                loaded = real_load(*args, **kwargs)
                opened.append((loaded, _track_close(loaded)))
                return loaded

            with patch.object(xlsx_lesson, "load_workbook", side_effect=tracking_load):
                with self.assertRaises(ValueError):
                    xlsx_lesson.merge_lesson(dict(original), book)
            self.assertEqual(len(opened), 1)
            self.assertTrue(opened[0][1]["closed"])
            book.unlink()
            self.assertFalse(book.exists())

    def test_refused_import_keeps_yaml_and_releases_xlsx(self):
        original = load_lesson(MEAN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = self._copy_lesson(root)
            before = lesson.read_bytes()
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            workbook = xlsx_lesson.load_workbook(book)
            try:
                workbook["Beats"].cell(2, 2).value = "not_a_visual"
                workbook.save(book)
            finally:
                workbook.close()
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertFalse(result["ok"], result)
            self.assertEqual(result["error"], "Import refused. The sheet no longer validates.")
            self.assertEqual(lesson.read_bytes(), before)
            self.assertFalse(lesson.with_suffix(lesson.suffix + ".bak").exists())
            book.unlink()
            self.assertFalse(book.exists())

    def test_successful_import_writes_bak_once(self):
        original = load_lesson(MEAN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = self._copy_lesson(root)
            source = lesson.read_text(encoding="utf-8")
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            first = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(first["ok"], first)
            bak = lesson.with_suffix(lesson.suffix + ".bak")
            self.assertEqual(bak.read_text(encoding="utf-8"), source)
            lesson.write_text(source + "# edited\n", encoding="utf-8")
            second = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(second["ok"], second)
            self.assertEqual(bak.read_text(encoding="utf-8"), source)
            book.unlink()
            self.assertFalse(book.exists())

    def test_export_then_unlink_and_replace_xlsx(self):
        original = load_lesson(MEAN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / "lesson.xlsx"
            opened = []
            real_workbook = xlsx_lesson.Workbook

            def tracking_workbook(*args, **kwargs):
                workbook = real_workbook(*args, **kwargs)
                opened.append((workbook, _track_close(workbook)))
                return workbook

            with patch.object(xlsx_lesson, "Workbook", side_effect=tracking_workbook):
                book = xlsx_lesson.export_lesson(original, dest)
            self.assertEqual(book, dest)
            self.assertTrue(dest.is_file())
            self.assertEqual(len(opened), 1)
            self.assertTrue(opened[0][1]["closed"])
            replacement = root / "replacement.xlsx"
            xlsx_lesson.export_lesson(original, replacement)
            replacement.replace(dest)
            dest.unlink()
            self.assertFalse(dest.exists())
