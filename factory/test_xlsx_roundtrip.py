"""Lossless Excel roundtrip for glossary extras, exact strings, and legacy sheets."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

import app
import xlsx_lesson
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
STAT_M07 = ROOT / "lessons" / "STAT" / "STAT-M07-T01-TWOVR.yaml"
DAA = ROOT / "lessons" / "LAE-W" / "LAE-W-T21-DAA.yaml"
MEAN = ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml"
STAT_M07_IDS = tuple(
    ROOT / "lessons" / "STAT" / f"STAT-M07-T{index:02d}-{suffix}.yaml"
    for index, suffix in (
        (1, "TWOVR"),
        (2, "PARTO"),
        (3, "ADJR2"),
        (4, "MCVIF"),
        (5, "DUMMY"),
        (6, "DTRAP"),
        (7, "MDIST"),
        (8, "CCINT"),
        (9, "DCINT"),
        (10, "FTEST"),
        (11, "LEVRG"),
        (12, "DIDGR"),
        (13, "DIDRG"),
        (14, "PARAL"),
        (15, "RECAP"),
    )
)


def _copy_lesson(src: Path, root: Path) -> Path:
    dest = root / src.name
    shutil.copyfile(src, dest)
    art = src.parent / "art"
    if art.is_dir():
        shutil.copytree(art, root / "art")
    return dest


def _headers(book: Path, sheet: str) -> list[str]:
    workbook = xlsx_lesson.load_workbook(book)
    try:
        return [cell.value for cell in workbook[sheet][1]]
    finally:
        workbook.close()


def _drop_glossary_column(book: Path, name: str) -> None:
    workbook = xlsx_lesson.load_workbook(book)
    try:
        sheet = workbook["Glossary"]
        headers = [cell.value for cell in sheet[1]]
        if name not in headers:
            raise AssertionError(f"Glossary sheet is missing {name}")
        sheet.delete_cols(headers.index(name) + 1)
        workbook.save(book)
    finally:
        workbook.close()


class GlossaryRoundTripTests(unittest.TestCase):
    def test_stat_m07_zh_zh_hk_survives_export_and_import(self):
        for src in STAT_M07_IDS:
            with self.subTest(lesson=src.name):
                original = load_lesson(src)
                extras = [row.get("zh_zh_hk") for row in original["glossary"]]
                self.assertTrue(all(extras), src.name)
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    lesson = _copy_lesson(src, root)
                    book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
                    headers = _headers(book, "Glossary")
                    self.assertEqual(headers[:4], ["en", "zh", "zh_hk", "lock"])
                    self.assertIn("zh_zh_hk", headers)
                    result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
                    self.assertTrue(result["ok"], result)
                    after = load_lesson(lesson)
                    self.assertEqual(after["glossary"], original["glossary"])
                    book.unlink()
                    self.assertFalse(book.exists())

    def test_legacy_glossary_without_extra_column_still_imports(self):
        original = load_lesson(STAT_M07)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(STAT_M07, root)
            book = root / "legacy.xlsx"
            workbook = Workbook()
            try:
                sheet = workbook.active
                sheet.title = "Glossary"
                headers = ["en", "zh", "zh_hk", "lock"]
                for col, name in enumerate(headers, start=1):
                    sheet.cell(1, col, name)
                for row, item in enumerate(original["glossary"], start=2):
                    values = [item.get("en"), item.get("zh"), item.get("zh_hk"), "yes" if item.get("lock") else ""]
                    for col, value in enumerate(values, start=1):
                        sheet.cell(row, col, value)
                workbook.save(book)
            finally:
                workbook.close()
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(lesson)
            self.assertEqual(len(after["glossary"]), len(original["glossary"]))
            for before, got in zip(original["glossary"], after["glossary"]):
                self.assertEqual(got["en"], before["en"])
                self.assertEqual(got["zh"], before["zh"])
                self.assertEqual(got["zh_hk"], before["zh_hk"])
                self.assertEqual(got["lock"], before["lock"])
                self.assertEqual(got.get("zh_zh_hk"), before.get("zh_zh_hk"))
            book.unlink()
            self.assertFalse(book.exists())

    def test_exported_workbook_missing_extra_column_keeps_yaml_extras(self):
        original = load_lesson(STAT_M07)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(STAT_M07, root)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            _drop_glossary_column(book, "zh_zh_hk")
            self.assertNotIn("zh_zh_hk", _headers(book, "Glossary"))
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(lesson)
            self.assertEqual(
                [row.get("zh_zh_hk") for row in after["glossary"]],
                [row.get("zh_zh_hk") for row in original["glossary"]],
            )
            book.unlink()
            self.assertFalse(book.exists())


class ExactStringRoundTripTests(unittest.TestCase):
    def test_daa_s2_en_keeps_trailing_space(self):
        original = load_lesson(DAA)
        contrast = next(beat for beat in original["beats"] if beat["id"] == "contrast")
        self.assertTrue(contrast["s2_en"].endswith(" "))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(DAA, root)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            workbook = xlsx_lesson.load_workbook(book)
            try:
                headers = [cell.value for cell in workbook["Beats"][1]]
                col = headers.index("s2_en") + 1
                exported = None
                for row in range(2, workbook["Beats"].max_row + 1):
                    if workbook["Beats"].cell(row, 1).value == "contrast":
                        exported = workbook["Beats"].cell(row, col).value
                        break
                self.assertEqual(exported, contrast["s2_en"])
            finally:
                workbook.close()
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(lesson)
            got = next(beat for beat in after["beats"] if beat["id"] == "contrast")
            self.assertEqual(got["s2_en"], contrast["s2_en"])
            self.assertEqual(after, original)
            book.unlink()
            self.assertFalse(book.exists())

    def test_blank_beat_cell_still_clears_the_field(self):
        original = load_lesson(MEAN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(MEAN, root)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            workbook = xlsx_lesson.load_workbook(book)
            try:
                headers = [cell.value for cell in workbook["Beats"][1]]
                self.assertIn("title_en", headers)
                col = headers.index("title_en") + 1
                workbook["Beats"].cell(2, col).value = None
                workbook.save(book)
            finally:
                workbook.close()
            merged, _notes = xlsx_lesson.merge_lesson(load_lesson(lesson), book)
            self.assertNotIn("title_en", merged["beats"][0])
            book.unlink()
            self.assertFalse(book.exists())
