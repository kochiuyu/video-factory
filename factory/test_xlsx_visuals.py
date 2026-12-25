"""Faculty xlsx must list every validate visual and round-trip those beats."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

import app
import xlsx_lesson
from validate import ALLOWED_VISUALS, load_lesson


ROOT = Path(__file__).resolve().parents[1]
P3 = ROOT / "lessons" / "P3" / "P3-NUM-01.yaml"
P2 = ROOT / "lessons" / "P2" / "P2-NUM-01.yaml"
ACC = ROOT / "lessons" / "ACC" / "ACC-01.yaml"
LAE = ROOT / "lessons" / "LAE-W" / "LAE-W-T01-LAE.yaml"
LAE_CONTRAST = ROOT / "lessons" / "LAE-W" / "LAE-W-T02-BAND.yaml"
STAT_SERIES = ROOT / "lessons" / "STAT" / "STAT-M01-T13-COV.yaml"
STAT_MEAN = ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml"

LEGACY_VISUALS = (
    "title_card", "definition_card", "two_column", "formula", "takeaway",
    "example", "three_column", "big_number", "steps", "module_open",
    "module_close", "payoff_matrix", "table_grid", "schematic_chart", "dag",
    "rank_line", "freq_bars", "balance_line", "box_line", "dev_bars",
    "ratio_bars", "quad_scatter",
)


def _copy_lesson(src: Path, root: Path) -> Path:
    dest = root / src.name
    shutil.copyfile(src, dest)
    art = src.parent / "art"
    if art.is_dir():
        shutil.copytree(art, root / "art")
    return dest


def _headers(book: Path) -> list[str]:
    workbook = xlsx_lesson.load_workbook(book)
    try:
        return [cell.value for cell in workbook["Beats"][1]]
    finally:
        workbook.close()


class VisualCatalogTests(unittest.TestCase):
    def test_xlsx_visuals_match_validate_allowed_visuals(self):
        self.assertEqual(set(xlsx_lesson.VISUALS), set(ALLOWED_VISUALS))
        self.assertEqual(list(xlsx_lesson.VISUALS), sorted(ALLOWED_VISUALS))
        self.assertEqual(len(xlsx_lesson.VISUALS), 40)
        for name in ("animated", "still_image", "series", "whatis_title", "whatis_contrast"):
            self.assertIn(name, xlsx_lesson.VISUALS)

    def test_export_dropdown_lists_every_allowed_visual(self):
        original = load_lesson(P3)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            workbook = xlsx_lesson.load_workbook(book)
            try:
                self.assertIn(xlsx_lesson.VISUALS_SHEET, workbook.sheetnames)
                listed = [
                    workbook[xlsx_lesson.VISUALS_SHEET].cell(i, 1).value
                    for i in range(1, len(ALLOWED_VISUALS) + 1)
                ]
                self.assertEqual(listed, list(xlsx_lesson.VISUALS))
                formula = workbook["Beats"].data_validations.dataValidation[0].formula1
                self.assertIn(xlsx_lesson.VISUALS_SHEET, formula)
                visuals = [
                    workbook["Beats"].cell(row, 2).value
                    for row in range(2, workbook["Beats"].max_row + 1)
                ]
                self.assertIn("animated", visuals)
            finally:
                workbook.close()
            book.unlink()
            self.assertFalse(book.exists())


class VisualRoundTripTests(unittest.TestCase):
    def _assert_round_trip(self, src: Path, visual: str, fields: tuple[str, ...]) -> dict:
        original = load_lesson(src)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(src, root)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            headers = _headers(book)
            self.assertIn("visual", headers)
            for field in fields:
                self.assertIn(field, headers, f"{src.name} export missing {field}")
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(lesson)
            self.assertEqual(
                [beat.get("visual") for beat in after["beats"]],
                [beat.get("visual") for beat in original["beats"]],
            )
            before_beats = {beat["id"]: beat for beat in original["beats"]}
            after_beats = {beat["id"]: beat for beat in after["beats"]}
            matched = [beat for beat in original["beats"] if beat.get("visual") == visual or str(beat.get("visual") or "").startswith(visual)]
            self.assertTrue(matched, f"{src.name} has no {visual} beats")
            for beat in matched:
                got = after_beats[beat["id"]]
                self.assertEqual(got.get("visual"), beat.get("visual"))
                for field in fields:
                    if field in beat:
                        self.assertEqual(got.get(field), beat.get(field), f"{src.name} {beat['id']} lost {field}")
            for beat_id, beat in before_beats.items():
                self.assertEqual(after_beats[beat_id].get("visual"), beat.get("visual"))
            book.unlink()
            self.assertFalse(book.exists())
            return after

    def test_p3_animated_round_trip_keeps_scene_fields(self):
        self._assert_round_trip(
            P3,
            "animated",
            ("scene", "motif", "grade", "mode", "count", "exchange", "focus", "cues", "s4_en", "s4_zh", "s4_zh_hk"),
        )
        original = load_lesson(P3)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(P3, root)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            self.assertTrue(xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)["ok"])
            after = load_lesson(lesson)
            exchange = next(beat for beat in after["beats"] if beat["id"] == "exchange")
            self.assertIs(exchange["exchange"], True)
            self.assertEqual(exchange["count"], 10000)
            takeaway = next(beat for beat in after["beats"] if beat["id"] == "takeaway")
            self.assertIsInstance(takeaway["cues"], list)
            self.assertEqual(takeaway["cues"][0]["kind"], "tens")
            book.unlink()

    def test_p2_animated_round_trip_keeps_boolean_rows(self):
        original = load_lesson(P2)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(P2, root)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(lesson)
            rows_beat = next(beat for beat in after["beats"] if beat["id"] == "rows")
            self.assertIs(rows_beat["rows"], True)
            takeaway = next(beat for beat in after["beats"] if beat["id"] == "takeaway")
            self.assertIs(takeaway["cues"][0]["rows"], True)
            book.unlink()
            self.assertFalse(book.exists())

    def test_acc_still_image_round_trip_keeps_image_and_caption(self):
        self._assert_round_trip(
            ACC,
            "still_image",
            ("image", "caption_en", "caption_zh", "caption_zh_hk", "title_en", "kicker_en"),
        )

    def test_lae_whatis_round_trip_keeps_card_stems(self):
        self._assert_round_trip(
            LAE,
            "whatis_",
            ("sentence_en", "sentence_zh", "body_en", "stamp_en", "rule_en", "title_en"),
        )
        self._assert_round_trip(
            LAE_CONTRAST,
            "whatis_contrast",
            ("what_en", "what_zh", "not_en", "not_zh_hk"),
        )

    def test_stat_series_round_trip_keeps_grid_fields(self):
        self._assert_round_trip(
            STAT_SERIES,
            "series",
            ("rows", "cols", "col4_en", "col5_en", "c14", "c15", "c24", "c25", "row1_en", "row2_zh"),
        )
        self._assert_round_trip(
            STAT_MEAN,
            "series",
            ("reveal", "cols", "col4_en", "c14", "c24", "tag_en"),
        )


class LegacyWorkbookTests(unittest.TestCase):
    def _legacy_book(self, dest: Path, lesson: dict) -> Path:
        workbook = Workbook()
        try:
            sheet = workbook.active
            sheet.title = "Beats"
            headers = ["beat_id", "visual", "seconds", "title_en", "title_zh", "title_zh_hk", "en", "zh", "zh_hk"]
            for col, name in enumerate(headers, start=1):
                sheet.cell(1, col, name)
            for row, beat in enumerate(lesson.get("beats") or [], start=2):
                values = [
                    beat.get("id"),
                    beat.get("visual"),
                    beat.get("seconds"),
                    beat.get("title_en") or "",
                    beat.get("title_zh") or "",
                    beat.get("title_zh_hk") or "",
                    beat.get("en") or beat.get("s1_en") or "",
                    beat.get("zh") or beat.get("s1_zh") or "",
                    beat.get("zh_hk") or beat.get("s1_zh_hk") or "",
                ]
                for col, value in enumerate(values, start=1):
                    sheet.cell(row, col, value)
            workbook.save(dest)
            return dest
        finally:
            workbook.close()

    def test_legacy_workbook_keeps_unlisted_visuals_and_fields(self):
        original = load_lesson(ACC)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(ACC, root)
            book = self._legacy_book(root / "legacy.xlsx", original)
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(lesson)
            hook = next(beat for beat in after["beats"] if beat["id"] == "hook")
            before = next(beat for beat in original["beats"] if beat["id"] == "hook")
            self.assertEqual(hook["visual"], "still_image")
            self.assertEqual(hook["image"], before["image"])
            self.assertEqual(hook["caption_en"], before["caption_en"])
            book.unlink()
            self.assertFalse(book.exists())

    def test_legacy_series_visual_still_imports(self):
        original = load_lesson(STAT_MEAN)
        self.assertNotIn("series", LEGACY_VISUALS)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(STAT_MEAN, root)
            book = self._legacy_book(root / "legacy.xlsx", original)
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(lesson)
            data = next(beat for beat in after["beats"] if beat["id"] == "data")
            before = next(beat for beat in original["beats"] if beat["id"] == "data")
            self.assertEqual(data["visual"], "series")
            self.assertEqual(data["reveal"], before["reveal"])
            self.assertEqual(data["c14"], before["c14"])
            book.unlink()
            self.assertFalse(book.exists())

    def test_legacy_inline_visual_list_workbook_imports(self):
        original = load_lesson(STAT_MEAN)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            lesson = _copy_lesson(STAT_MEAN, root)
            book = root / "legacy-inline.xlsx"
            xlsx_lesson.export_lesson(original, book)
            workbook = xlsx_lesson.load_workbook(book)
            try:
                workbook["Beats"].data_validations.dataValidation[0].formula1 = (
                    '"' + ",".join(LEGACY_VISUALS) + '"'
                )
                if xlsx_lesson.VISUALS_SHEET in workbook.sheetnames:
                    del workbook[xlsx_lesson.VISUALS_SHEET]
                workbook.save(book)
            finally:
                workbook.close()
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(lesson)
            self.assertEqual(after["beats"][1]["visual"], "series")
            book.unlink()
            self.assertFalse(book.exists())
