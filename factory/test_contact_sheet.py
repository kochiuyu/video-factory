"""Opt-in contact sheets: grids from slide stills, labels, fit badges, animated placeholders."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from PIL import Image

from build import build
from build_report import BuildReport
from contact_sheet import (
    FIT_BORDER,
    compose_sheet,
    main as contact_main,
    parse_landscape_fit_warning,
    planned_tiles,
    write_lesson_sheets,
)
from slides import LANDSCAPE_FLOORS, render_lesson_slides, write_stage_slides
from theme import load_theme
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "lessons" / "P1" / "P1-EVY-01.yaml"
LONG_TITLE = "W" * 80


def _release_build_logs(previous):
    stdout, stderr = previous
    for stream in (sys.stdout, sys.stderr):
        if stream is stdout or stream is stderr:
            continue
        for handle in getattr(stream, "streams", [])[1:]:
            handle.close()
    sys.stdout, sys.stderr = stdout, stderr


def _lesson(**extra) -> dict:
    lesson = {
        "id": "SHEET-DEMO",
        "title_en": "Sheet demo",
        "title_zh": "对照表",
        "title_zh_hk": "對照表",
        "beats": [
            {
                "id": "hook",
                "visual": "title_card",
                "seconds": 12,
                "title_en": "Mean",
                "title_zh": "平均数",
                "en": "What is the mean?",
                "zh": "什么是平均数？",
            },
            {
                "id": "define",
                "visual": "definition_card",
                "seconds": 12,
                "title_en": "Equal share",
                "title_zh": "平均份额",
                "formula_en": "mean = total / n",
                "formula_zh": "平均数 = 总数 / n",
                "en": "The mean is the equal share.",
                "zh": "平均数是平均份额。",
            },
        ],
    }
    lesson.update(extra)
    return lesson


def _write_yaml(folder: Path, lesson: dict) -> Path:
    path = folder / f"{lesson['id']}.yaml"
    path.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
    return path


def _paint(lesson: dict, slide_dir: Path, code: str = "en", second: str | None = None) -> None:
    theme = load_theme(None)
    render_lesson_slides(lesson, slide_dir, label_lang=code, theme=theme, second_lang=second)
    durations = [float(beat.get("seconds") or 12) for beat in lesson["beats"]]
    write_stage_slides(lesson, slide_dir, code, durations, theme=theme, force=True, second_lang=second)


def _open_copy(path: Path) -> Image.Image:
    with Image.open(path) as image:
        copied = image.convert("RGB")
        copied.load()
        return copied


class ContactSheetHelpers(unittest.TestCase):
    def test_parse_landscape_fit_warning(self):
        row = parse_landscape_fit_warning(
            "landscape fit: beat=wide-title lang=en role=title size=48 below readable floor 64"
        )
        self.assertIsNotNone(row)
        self.assertEqual(row["beat"], "wide-title")
        self.assertEqual(row["lang"], "en")
        self.assertEqual(row["role"], "title")
        self.assertEqual(row["size"], 48)
        self.assertEqual(row["floor"], 64)
        self.assertIsNone(parse_landscape_fit_warning("caption timing: fallback"))


class ContactSheetGeneration(unittest.TestCase):
    def test_sheet_from_rendered_slides_labels_beats_and_stages(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            manifest = write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
            )
            sheet = out_dir / "contact-sheets" / "en.png"
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            tiles = payload["cells"]["en"]["tiles"]
            labels = [tile["label"] for tile in tiles]
            self.assertTrue(sheet.is_file())
            self.assertEqual(payload["lesson_id"], "SHEET-DEMO")
            self.assertIn("01  hook", labels)
            self.assertTrue(any(label.startswith("02  define  s") for label in labels), labels)
            self.assertEqual({tile["beat"] for tile in tiles}, {"hook", "define"})
            self.assertGreaterEqual(sum(1 for tile in tiles if tile["beat"] == "define" and tile["stage"]), 2)
            self.assertFalse(any(tile["placeholder"] for tile in tiles))
            image = _open_copy(sheet)
            try:
                self.assertGreater(image.width, 400)
                self.assertGreater(image.height, 200)
            finally:
                image.close()
            self.assertEqual(manifest["cells"]["en"]["sheet"], "en.png")
            self.assertFalse((ROOT / "factory" / "fixtures" / "contact-sheets").exists())

    def test_multi_cell_output_and_cell_filter(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            _paint(lesson, out_dir / "slides" / "zh", code="zh")
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en", "zh"], match_titles=True, out_root=root,
            )
            dest = out_dir / "contact-sheets"
            self.assertTrue((dest / "en.png").is_file())
            self.assertTrue((dest / "zh.png").is_file())
            payload = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(set(payload["cells"]), {"en", "zh"})
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["zh"], match_titles=True, out_root=root,
            )
            filtered = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(set(filtered["cells"]), {"zh"})

    def test_fit_warning_highlights_tile_and_records_manifest(self):
        lesson = _lesson()
        lesson["beats"][1]["title_en"] = LONG_TITLE
        warning = (
            f"landscape fit: beat=define lang=en role=title size=48 "
            f"below readable floor {LANDSCAPE_FLOORS['title']}"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            reports = root / "reports"
            reports.mkdir()
            (reports / "run.json").write_text(json.dumps({
                "items": [{
                    "lesson_id": lesson["id"],
                    "source": f"{lesson['id']}.yaml",
                    "warnings": [warning],
                }],
            }), encoding="utf-8")
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
            )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            flagged = [tile for tile in payload["cells"]["en"]["tiles"] if tile["landscape_fit"]]
            self.assertTrue(flagged, payload)
            self.assertTrue(all(tile["beat"] == "define" for tile in flagged))
            self.assertEqual(payload["landscape_fit_warnings"][0]["beat"], "define")
            image = _open_copy(out_dir / "contact-sheets" / "en.png")
            try:
                box = flagged[0]["box"]
                pixel = image.getpixel((box[0] + 1, box[1] + 1))
                self.assertEqual(pixel, FIT_BORDER)
            finally:
                image.close()

    def test_measure_fit_records_warning_without_a_prior_report(self):
        lesson = {
            "id": "FIT-WARN",
            "title_en": "Fit",
            "title_zh": "适配",
            "beats": [{
                "id": "wide-title",
                "visual": "definition_card",
                "seconds": 12,
                "title_en": LONG_TITLE,
                "title_zh": "均值",
                "formula_en": "n = 1",
                "formula_zh": "n = 1",
                "en": "One line.",
                "zh": "一行。",
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True,
                render=True, measure_fit=True, out_root=root,
            )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            messages = [row["message"] for row in payload["landscape_fit_warnings"]]
            self.assertTrue(any("beat=wide-title" in message and "role=title" in message for message in messages), messages)
            flagged = [tile for tile in payload["cells"]["en"]["tiles"] if tile["landscape_fit"]]
            self.assertTrue(flagged)

    def test_animated_beat_uses_still_or_placeholder(self):
        lesson = _lesson()
        lesson["beats"].append({
            "id": "move",
            "visual": "animated",
            "scene": "ten_and_ones",
            "count": 13,
            "seconds": 8,
            "s1_en": "Thirteen counters.",
            "s1_zh": "十三个圆片。",
        })
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
            )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            animated = [tile for tile in payload["cells"]["en"]["tiles"] if tile["beat"] == "move"]
            self.assertEqual(len(animated), 1)
            self.assertTrue(animated[0]["placeholder"])
            self.assertTrue(animated[0]["animated"])
            still = out_dir / "slides" / "en" / "03_move.png"
            Image.new("RGB", (1920, 1080), (20, 80, 40)).save(still)
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
            )
            reused = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            tile = next(item for item in reused["cells"]["en"]["tiles"] if item["beat"] == "move")
            self.assertFalse(tile["placeholder"])
            self.assertTrue(str(tile["source"]).endswith("03_move.png"))

    def test_p1_animated_lesson_does_not_crash(self):
        lesson = load_lesson(P1)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
            )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            tiles = payload["cells"]["en"]["tiles"]
            self.assertTrue(tiles)
            self.assertTrue(all(tile["animated"] for tile in tiles))
            self.assertTrue(all(tile["placeholder"] for tile in tiles))
            self.assertTrue((out_dir / "contact-sheets" / "en.png").is_file())

    def test_cli_accepts_yaml_series_and_output_folder(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series = root / "series"
            series.mkdir()
            yaml_path = _write_yaml(series, lesson)
            out_dir = root / "out" / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            contact_main([str(yaml_path), "--out", str(root / "out"), "--cells", "en", "--match-titles"])
            self.assertTrue((out_dir / "contact-sheets" / "en.png").is_file())
            contact_main([str(series), "--out", str(root / "out"), "--cells", "en", "--match-titles"])
            p1 = load_lesson(P1)
            p1_out = root / "out" / "lessons" / p1["id"]
            write_lesson_sheets(p1, p1_out, wanted_cells=["en"], match_titles=True, out_root=root / "out")
            contact_main([str(p1_out), "--out", str(root / "out"), "--cells", "en", "--match-titles"])
            self.assertTrue((p1_out / "contact-sheets" / "manifest.json").is_file())

    def test_build_contact_sheet_flag_is_opt_in(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write_yaml(root, lesson)
            previous = sys.stdout, sys.stderr
            try:
                report = BuildReport(root, "slides", {})
                report.run(
                    source, build, root, "en",
                    tts=False, slides_only=True, wanted_cells=["en"],
                    match_titles=True, theme_name="cuhk-navy",
                    progress_bar=False, stage_cards=True, write_pdfs=False,
                )
            finally:
                _release_build_logs(previous)
            out_dir = root / "lessons" / lesson["id"]
            self.assertFalse((out_dir / "contact-sheets").exists())
            previous = sys.stdout, sys.stderr
            try:
                report = BuildReport(root, "slides", {})
                report.run(
                    source, build, root, "en",
                    tts=False, slides_only=True, wanted_cells=["en"],
                    match_titles=True, theme_name="cuhk-navy",
                    progress_bar=False, stage_cards=True, write_pdfs=False,
                    contact_sheet=True,
                )
            finally:
                _release_build_logs(previous)
            self.assertTrue((out_dir / "contact-sheets" / "en.png").is_file())
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertIn("en", payload["cells"])


class ContactSheetLayout(unittest.TestCase):
    def test_compose_sheet_closes_cleanly(self):
        tile = {
            "index": 1,
            "beat": "hook",
            "stage": None,
            "animated": False,
            "image": Image.new("RGB", (1920, 1080), (247, 244, 238)),
            "placeholder": False,
            "landscape_fit": [],
            "label": "01  hook",
        }
        sheet, boxes = compose_sheet("SHEET-DEMO   en   en", [tile], cols=2)
        try:
            self.assertEqual(len(boxes), 1)
            self.assertGreater(sheet.size[0], 100)
        finally:
            sheet.close()
            tile["image"].close()

    def test_planned_tiles_keep_beat_order(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            slide_dir = Path(tmp)
            _paint(lesson, slide_dir)
            tiles = planned_tiles(lesson, slide_dir)
            self.assertEqual(tiles[0]["beat"], "hook")
            stages = [tile["stage"] for tile in tiles if tile["beat"] == "define"]
            self.assertEqual(stages, sorted(stages))
            self.assertTrue(all(stage is not None for stage in stages))


if __name__ == "__main__":
    unittest.main()
