"""Opt-in contact sheets: grids from slide stills, labels, fit badges, animated placeholders."""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

import yaml
from PIL import Image

from build import build
from build_report import BuildReport
from contact_sheet import (
    BATCH_SUMMARY_NAME,
    CLEAN_BORDER,
    COLS_DEFAULT,
    COLLISION_BORDER,
    FIT_BORDER,
    OVERFLOW_BORDER,
    PORTRAIT_COLS_DEFAULT,
    PORTRAIT_TILE_W,
    SHRINK_BORDER,
    SUMMARY_NAME,
    TILE_W,
    _ensure_slides,
    badge_for_warnings,
    collect_report_warnings,
    compose_sheet,
    extract_video_keyframe,
    find_cached_animated_mp4,
    main as contact_main,
    parse_landscape_fit_warning,
    planned_tiles,
    sheet_layout_for_lesson,
    write_lesson_sheets,
)
from slides import (
    LANDSCAPE_FLOORS,
    PORTRAIT_FLOORS,
    lesson_stamp,
    read_stamp,
    render_lesson_slides,
    write_stage_slides,
)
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
        "duration_target_s": 24,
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


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _write_color_mp4(path: Path, color: str = "0xC82828", size: str = "320x180", seconds: float = 1.0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c={color}:s={size}:d={seconds}",
        "-pix_fmt", "yuv420p", str(path),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return path


def _forbid_engine_imports():
    """Fail if contact-sheet work tries to import Manim, anim, or TTS."""
    blocked = {"manim", "anim"}
    preexisting = {name for name in ("manim", "anim", "tts") if name in sys.modules}
    real_import = __import__

    def guarded(name, globals=None, locals=None, fromlist=(), level=0):
        root = str(name).split(".", 1)[0]
        if root in blocked or str(name).startswith("manim."):
            raise AssertionError(f"contact sheet imported {name}")
        if root == "tts" and "tts" not in preexisting:
            raise AssertionError(f"contact sheet imported {name}")
        return real_import(name, globals, locals, fromlist, level)

    return mock.patch("builtins.__import__", side_effect=guarded)


def _assert_no_engine_side_effects(test: unittest.TestCase, before: set[str]) -> None:
    if "manim" not in before:
        test.assertNotIn("manim", sys.modules)
        test.assertFalse(any(name.startswith("manim.") for name in sys.modules))
    if "anim" not in before:
        test.assertNotIn("anim", sys.modules)
    if "tts" not in before:
        test.assertNotIn("tts", sys.modules)


def _engine_guard():
    stack = ExitStack()
    stack.enter_context(mock.patch("tts.synthesize", side_effect=AssertionError("TTS invoked")))
    stack.enter_context(mock.patch("tts.synthesize_lesson", side_effect=AssertionError("TTS invoked")))
    stack.enter_context(_forbid_engine_imports())
    if "anim" in sys.modules:
        stack.enter_context(mock.patch("anim.render_animated_clip", side_effect=AssertionError("Manim invoked")))
    return stack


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

    def test_parse_overflow_collision_and_caption_warnings(self):
        overflow = parse_landscape_fit_warning(
            "landscape overflow: beat=define lang=en role=title size=48 reason=clipped"
        )
        self.assertIsNotNone(overflow)
        self.assertEqual(overflow["kind"], "overflow")
        self.assertEqual(overflow["beat"], "define")
        collision = parse_landscape_fit_warning(
            "portrait collision: beat=define lang=en role=table_grid reason=painted_caption_bleed"
        )
        self.assertIsNotNone(collision)
        self.assertEqual(collision["kind"], "collision")
        caption = parse_landscape_fit_warning(
            "landscape caption: beat=hook lang=en role=caption content_bottom=900 "
            "caption_safe_top=880 size=42 lines=1 style=default collides with caption area"
        )
        self.assertIsNotNone(caption)
        self.assertEqual(caption["kind"], "caption")
        self.assertEqual(badge_for_warnings([overflow]), "OVERFLOW")
        self.assertEqual(badge_for_warnings([collision]), "COLLISION")
        self.assertEqual(badge_for_warnings([caption]), "CAPTION")
        shrink = parse_landscape_fit_warning(
            "landscape fit: beat=define lang=en role=title size=48 below readable floor 64"
        )
        self.assertEqual(badge_for_warnings([shrink]), "SHRINK")
        self.assertIsNone(badge_for_warnings([]))

    def test_parse_portrait_fit_warning(self):
        row = parse_landscape_fit_warning(
            "portrait fit: beat=wide-title lang=en role=title size=40 below readable floor 52"
        )
        self.assertIsNotNone(row)
        self.assertEqual(row["beat"], "wide-title")
        self.assertEqual(row["lang"], "en")
        self.assertEqual(row["role"], "title")
        self.assertEqual(row["size"], 40)
        self.assertEqual(row["floor"], 52)
        self.assertEqual(
            row["message"],
            "portrait fit: beat=wide-title lang=en role=title size=40 below readable floor 52",
        )

    def test_collect_report_warnings_keeps_portrait_and_landscape(self):
        landscape = "landscape fit: beat=define lang=en role=title size=48 below readable floor 64"
        portrait = "portrait fit: beat=define lang=en role=title size=40 below readable floor 52"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = root / "reports"
            reports.mkdir()
            (reports / "run.json").write_text(json.dumps({
                "items": [{
                    "lesson_id": "SHEET-PORT",
                    "source": "SHEET-PORT.yaml",
                    "warnings": [portrait, landscape, "caption timing: fallback"],
                }],
            }), encoding="utf-8")
            found = collect_report_warnings(root, "SHEET-PORT", "SHEET-PORT.yaml")
            self.assertEqual(found, [portrait, landscape])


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
                self.assertEqual(pixel, SHRINK_BORDER)
                self.assertEqual(flagged[0].get("badge"), "SHRINK")
            finally:
                image.close()

    def test_portrait_fit_warning_highlights_tile_and_records_manifest(self):
        lesson = _lesson()
        lesson["id"] = "SHEET-PORT-FIT"
        lesson["format"] = "9:16"
        lesson["beats"][1]["title_en"] = LONG_TITLE
        warning = (
            f"portrait fit: beat=define lang=en role=title size=40 "
            f"below readable floor {PORTRAIT_FLOORS['title']}"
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
            self.assertTrue(payload["landscape_fit_warnings"][0]["message"].startswith("portrait fit:"))
            self.assertIn(warning, payload["cells"]["en"]["landscape_fit_warnings"])
            image = _open_copy(out_dir / "contact-sheets" / "en.png")
            try:
                box = flagged[0]["box"]
                pixel = image.getpixel((box[0] + 1, box[1] + 1))
                self.assertEqual(pixel, SHRINK_BORDER)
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

    def test_measure_fit_records_portrait_warning_without_a_prior_report(self):
        lesson = {
            "id": "FIT-PORT",
            "format": "9:16",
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
            self.assertTrue(
                any(
                    (message.startswith("portrait overflow:") or message.startswith("portrait fit:"))
                    and "beat=wide-title" in message
                    and "role=title" in message
                    for message in messages
                ),
                messages,
            )
            self.assertFalse(any(message.startswith("landscape fit:") for message in messages), messages)
            self.assertFalse(any(message.startswith("landscape overflow:") for message in messages), messages)
            flagged = [tile for tile in payload["cells"]["en"]["tiles"] if tile["landscape_fit"]]
            self.assertTrue(flagged)
            image = _open_copy(out_dir / "contact-sheets" / "en.png")
            try:
                box = flagged[0]["box"]
                pixel = image.getpixel((box[0] + 1, box[1] + 1))
                self.assertIn(pixel, {FIT_BORDER, OVERFLOW_BORDER, SHRINK_BORDER, COLLISION_BORDER})
            finally:
                image.close()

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


def _png_bytes(slide_dir: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(slide_dir.glob("*.png"))}


def _fit_sidecar(slide_dir: Path) -> dict:
    path = slide_dir / ".fit-warnings.json"
    return json.loads(path.read_text(encoding="utf-8"))


class ContactSheetRenderStamp(unittest.TestCase):
    def _paint(self, lesson: dict, slide_dir: Path, theme: dict, *, stage_cards: bool) -> None:
        _ensure_slides(
            lesson, slide_dir, "en", None, theme, render=True, stage_cards=stage_cards,
        )

    def test_render_reuses_slides_when_pngs_and_stamp_match(self):
        lesson = _lesson()
        theme = load_theme(None)
        with tempfile.TemporaryDirectory() as tmp:
            slide_dir = Path(tmp)
            self._paint(lesson, slide_dir, theme, stage_cards=True)
            expected = lesson_stamp(lesson, theme, "en", None, True)
            self.assertEqual(read_stamp(slide_dir), expected)
            before = _png_bytes(slide_dir)
            sidecar = _fit_sidecar(slide_dir)
            with mock.patch("contact_sheet.render_lesson_slides") as paint, mock.patch(
                "contact_sheet.write_stage_slides",
            ) as stage:
                warnings = _ensure_slides(
                    lesson, slide_dir, "en", None, theme, render=True, stage_cards=True,
                )
            paint.assert_not_called()
            stage.assert_not_called()
            self.assertEqual(warnings, [])
            self.assertEqual(read_stamp(slide_dir), expected)
            self.assertEqual(_png_bytes(slide_dir), before)
            self.assertEqual(_fit_sidecar(slide_dir), sidecar)

    def test_render_restores_a_deleted_staged_png(self):
        lesson = _lesson()
        theme = load_theme(None)
        with tempfile.TemporaryDirectory() as tmp:
            slide_dir = Path(tmp)
            self._paint(lesson, slide_dir, theme, stage_cards=True)
            missing = slide_dir / "02_define_s2.png"
            remaining = slide_dir / "02_define_s1.png"
            self.assertTrue(missing.is_file())
            self.assertTrue(remaining.is_file())
            missing.unlink()
            with mock.patch("contact_sheet.render_lesson_slides", wraps=render_lesson_slides) as paint, mock.patch(
                "contact_sheet.write_stage_slides", wraps=write_stage_slides,
            ) as stage:
                _ensure_slides(
                    lesson, slide_dir, "en", None, theme, render=True, stage_cards=True,
                )
            paint.assert_called_once()
            stage.assert_called_once()
            self.assertTrue(missing.is_file())
            self.assertTrue(remaining.is_file())
            image = _open_copy(missing)
            try:
                self.assertGreater(image.size[0], 0)
                self.assertGreater(image.size[1], 0)
            finally:
                image.close()
            expected = lesson_stamp(lesson, theme, "en", None, True)
            self.assertEqual(read_stamp(slide_dir), expected)

    def test_render_repaints_stale_pngs_and_updates_stamp(self):
        lesson = _lesson()
        theme = load_theme(None)
        with tempfile.TemporaryDirectory() as tmp:
            slide_dir = Path(tmp)
            self._paint(lesson, slide_dir, theme, stage_cards=False)
            original_pngs = _png_bytes(slide_dir)

            changed = copy.deepcopy(lesson)
            changed["beats"][0]["title_en"] = "Median"
            with mock.patch("contact_sheet.render_lesson_slides", wraps=render_lesson_slides) as paint, mock.patch(
                "contact_sheet.write_stage_slides", wraps=write_stage_slides,
            ) as stage:
                _ensure_slides(
                    changed, slide_dir, "en", None, theme, render=True, stage_cards=False,
                )
            paint.assert_called_once()
            stage.assert_not_called()
            text_stamp = lesson_stamp(changed, theme, "en", None, False)
            self.assertEqual(read_stamp(slide_dir), text_stamp)
            self.assertEqual(_fit_sidecar(slide_dir)["stamp"], text_stamp)
            self.assertNotEqual(_png_bytes(slide_dir), original_pngs)

            other_theme = dict(theme)
            other_theme["id"] = "sheet-alt"
            with mock.patch("contact_sheet.render_lesson_slides", wraps=render_lesson_slides) as paint:
                _ensure_slides(
                    changed, slide_dir, "en", None, other_theme, render=True, stage_cards=False,
                )
            paint.assert_called_once()
            theme_stamp = lesson_stamp(changed, other_theme, "en", None, False)
            self.assertEqual(read_stamp(slide_dir), theme_stamp)
            self.assertNotEqual(theme_stamp, text_stamp)

            styled = copy.deepcopy(changed)
            styled["slide_style"] = "focus"
            with mock.patch("contact_sheet.render_lesson_slides", wraps=render_lesson_slides) as paint:
                _ensure_slides(
                    styled, slide_dir, "en", None, other_theme, render=True, stage_cards=False,
                )
            paint.assert_called_once()
            style_stamp = lesson_stamp(styled, other_theme, "en", None, False)
            self.assertEqual(read_stamp(slide_dir), style_stamp)
            self.assertNotEqual(style_stamp, theme_stamp)

            (slide_dir / ".stamp").write_text("stale-stamp\n", encoding="utf-8")
            with mock.patch("contact_sheet.render_lesson_slides", wraps=render_lesson_slides) as paint:
                _ensure_slides(
                    styled, slide_dir, "en", None, other_theme, render=True, stage_cards=False,
                )
            paint.assert_called_once()
            self.assertEqual(read_stamp(slide_dir), style_stamp)

            (slide_dir / ".stamp").unlink()
            with mock.patch("contact_sheet.render_lesson_slides", wraps=render_lesson_slides) as paint:
                _ensure_slides(
                    styled, slide_dir, "en", None, other_theme, render=True, stage_cards=False,
                )
            paint.assert_called_once()
            self.assertEqual(read_stamp(slide_dir), style_stamp)
            self.assertEqual(_fit_sidecar(slide_dir)["stamp"], style_stamp)

    def test_render_repaints_stage_slides_when_stamp_is_stale(self):
        lesson = _lesson()
        theme = load_theme(None)
        with tempfile.TemporaryDirectory() as tmp:
            slide_dir = Path(tmp)
            self._paint(lesson, slide_dir, theme, stage_cards=True)
            (slide_dir / ".stamp").write_text("stale-stamp\n", encoding="utf-8")
            with mock.patch("contact_sheet.render_lesson_slides", wraps=render_lesson_slides) as paint, mock.patch(
                "contact_sheet.write_stage_slides", wraps=write_stage_slides,
            ) as stage:
                _ensure_slides(
                    lesson, slide_dir, "en", None, theme, render=True, stage_cards=True,
                )
            paint.assert_called_once()
            stage.assert_called_once()
            expected = lesson_stamp(lesson, theme, "en", None, True)
            self.assertEqual(read_stamp(slide_dir), expected)
            self.assertTrue(list(slide_dir.glob("02_define_s*.png")))

    def test_render_false_does_not_repaint_stale_pngs(self):
        lesson = _lesson()
        theme = load_theme(None)
        with tempfile.TemporaryDirectory() as tmp:
            slide_dir = Path(tmp)
            self._paint(lesson, slide_dir, theme, stage_cards=True)
            before = _png_bytes(slide_dir)
            stamp_before = (slide_dir / ".stamp").read_text(encoding="utf-8")
            sidecar_before = _fit_sidecar(slide_dir)
            changed = copy.deepcopy(lesson)
            changed["beats"][0]["title_en"] = "Median"
            (slide_dir / ".stamp").write_text("stale-stamp\n", encoding="utf-8")
            with mock.patch("contact_sheet.render_lesson_slides") as paint, mock.patch(
                "contact_sheet.write_stage_slides",
            ) as stage:
                warnings = _ensure_slides(
                    changed, slide_dir, "en", None, theme, render=False, stage_cards=True,
                )
            paint.assert_not_called()
            stage.assert_not_called()
            self.assertEqual(warnings, [])
            self.assertEqual(_png_bytes(slide_dir), before)
            self.assertEqual((slide_dir / ".stamp").read_text(encoding="utf-8"), "stale-stamp\n")
            self.assertEqual(_fit_sidecar(slide_dir), sidecar_before)
            self.assertNotEqual(stamp_before, "stale-stamp\n")

            (slide_dir / ".stamp").unlink()
            with mock.patch("contact_sheet.render_lesson_slides") as paint, mock.patch(
                "contact_sheet.write_stage_slides",
            ) as stage:
                _ensure_slides(
                    changed, slide_dir, "en", None, theme, render=False, stage_cards=True,
                )
            paint.assert_not_called()
            stage.assert_not_called()
            self.assertFalse((slide_dir / ".stamp").exists())
            self.assertEqual(_png_bytes(slide_dir), before)

    def test_cli_render_repaints_when_same_id_theme_colour_changes(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            themes = root / "themes"
            shutil.copytree(ROOT / "themes", themes)
            series = root / "series"
            series.mkdir()
            yaml_path = _write_yaml(series, lesson)
            out_root = root / "out"
            slide_dir = out_root / "lessons" / lesson["id"] / "slides" / "en"
            with mock.patch("theme.THEMES", themes):
                contact_main([
                    str(yaml_path), "--out", str(out_root), "--cells", "en",
                    "--match-titles", "--theme", "cuhk-navy", "--render",
                    "--no-stage-cards",
                ])
                theme = load_theme("cuhk-navy")
                stamp = lesson_stamp(lesson, theme, "en", None, False)
                self.assertEqual(read_stamp(slide_dir), stamp)
                before = _png_bytes(slide_dir)
                self.assertTrue(before)
                for path in slide_dir.glob("*.png"):
                    os.utime(path, (1_700_000_000, 1_700_000_000))

                contact_main([
                    str(yaml_path), "--out", str(out_root), "--cells", "en",
                    "--match-titles", "--theme", "cuhk-navy", "--render",
                    "--no-stage-cards",
                ])
                self.assertEqual(read_stamp(slide_dir), stamp)
                self.assertEqual(_png_bytes(slide_dir), before)
                for path in slide_dir.glob("*.png"):
                    self.assertEqual(int(path.stat().st_mtime), 1_700_000_000, path.name)

                tinted_yaml = yaml.safe_load((themes / "cuhk-navy.yaml").read_text(encoding="utf-8")) or {}
                tinted_yaml["gold"] = "#1A2B3C"
                (themes / "cuhk-navy.yaml").write_text(
                    yaml.safe_dump(tinted_yaml, allow_unicode=True), encoding="utf-8",
                )
                tinted = load_theme("cuhk-navy")
                self.assertEqual(tinted["id"], "cuhk-navy")
                tinted_stamp = lesson_stamp(lesson, tinted, "en", None, False)
                self.assertNotEqual(tinted_stamp, stamp)

                contact_main([
                    str(yaml_path), "--out", str(out_root), "--cells", "en",
                    "--match-titles", "--theme", "cuhk-navy", "--render",
                    "--no-stage-cards",
                ])
                self.assertEqual(read_stamp(slide_dir), tinted_stamp)
                self.assertNotEqual(_png_bytes(slide_dir), before)
                for path in slide_dir.glob("*.png"):
                    self.assertNotEqual(int(path.stat().st_mtime), 1_700_000_000, path.name)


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


class ContactSheetAnimatedKeyframes(unittest.TestCase):
    def _animated_lesson(self) -> dict:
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
        return lesson

    def test_cached_mp4_keyframe_replaces_placeholder(self):
        if not _ffmpeg_available():
            self.skipTest("ffmpeg is required to synthesize a cached animated MP4")
        lesson = self._animated_lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            cache = out_dir / "anim" / "en" / "move-deadbeef.mp4"
            _write_color_mp4(cache)
            before = set(sys.modules)
            with _engine_guard():
                write_lesson_sheets(
                    lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
                )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            tile = next(item for item in payload["cells"]["en"]["tiles"] if item["beat"] == "move")
            self.assertFalse(tile["placeholder"])
            self.assertTrue(str(tile["source"]).endswith("move-deadbeef.mp4"))
            image = _open_copy(out_dir / "contact-sheets" / "en.png")
            try:
                box = tile["box"]
                pixel = image.getpixel((box[0] + 20, box[1] + 20))
                self.assertGreater(pixel[0], 140)
                self.assertLess(pixel[1], 90)
            finally:
                image.close()
            _assert_no_engine_side_effects(self, before)

    def test_portrait_cache_path_is_used_for_9x16_lessons(self):
        if not _ffmpeg_available():
            self.skipTest("ffmpeg is required to synthesize a cached animated MP4")
        lesson = self._animated_lesson()
        lesson["format"] = "9:16"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            cache = out_dir / "9x16" / "anim" / "en" / "move-cafebabe.mp4"
            _write_color_mp4(cache, size="180x320")
            found = find_cached_animated_mp4(
                out_dir, lesson, beat_id="move", index=3, cell_name="en", lang_names=["en"],
            )
            self.assertEqual(found, cache)
            with _engine_guard():
                write_lesson_sheets(
                    lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
                )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            tile = next(item for item in payload["cells"]["en"]["tiles"] if item["beat"] == "move")
            self.assertFalse(tile["placeholder"])
            self.assertIn("9x16", str(tile["source"]))

    def test_missing_or_broken_mp4_falls_back_to_placeholder(self):
        lesson = self._animated_lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            with _engine_guard():
                write_lesson_sheets(
                    lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
                )
            missing = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            tile = next(item for item in missing["cells"]["en"]["tiles"] if item["beat"] == "move")
            self.assertTrue(tile["placeholder"])
            broken = out_dir / "anim" / "en" / "move-broken.mp4"
            broken.parent.mkdir(parents=True, exist_ok=True)
            broken.write_bytes(b"not-an-mp4" * 40)
            with mock.patch("contact_sheet.extract_video_keyframe", return_value=None):
                with _engine_guard():
                    write_lesson_sheets(
                        lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
                    )
            failed = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            tile = next(item for item in failed["cells"]["en"]["tiles"] if item["beat"] == "move")
            self.assertTrue(tile["placeholder"])
            self.assertIsNone(tile["source"])

    def test_ffmpeg_unavailable_falls_back_without_raising(self):
        lesson = self._animated_lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            cache = out_dir / "anim" / "en" / "move-deadbeef.mp4"
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(b"fake-mp4-bytes" * 40)
            before = set(sys.modules)
            with mock.patch("contact_sheet._ffmpeg_available", return_value=False):
                frame = extract_video_keyframe(cache)
                self.assertIsNone(frame)
                with _engine_guard():
                    write_lesson_sheets(
                        lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
                    )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            tile = next(item for item in payload["cells"]["en"]["tiles"] if item["beat"] == "move")
            self.assertTrue(tile["placeholder"])
            _assert_no_engine_side_effects(self, before)


class ContactSheetPortraitLayout(unittest.TestCase):
    def _portrait_lesson(self) -> dict:
        lesson = _lesson()
        lesson["id"] = "SHEET-PORT"
        lesson["format"] = "9:16"
        for index in range(3, 8):
            lesson["beats"].append({
                "id": f"card{index}",
                "visual": "title_card",
                "seconds": 8,
                "title_en": f"Card {index}",
                "title_zh": f"卡片{index}",
                "en": "Portrait tile.",
                "zh": "竖屏格子。",
            })
        return lesson

    def test_portrait_tiles_defaults_and_cols_override(self):
        lesson = self._portrait_lesson()
        layout = sheet_layout_for_lesson(lesson)
        self.assertTrue(layout.portrait)
        self.assertEqual(layout.tile_w, PORTRAIT_TILE_W)
        self.assertEqual(layout.cols, PORTRAIT_COLS_DEFAULT)
        self.assertEqual((layout.frame_w, layout.frame_h), (1080, 1920))
        self.assertGreater(layout.sample_h, layout.tile_w)
        landscape = sheet_layout_for_lesson(_lesson())
        self.assertFalse(landscape.portrait)
        self.assertEqual(landscape.tile_w, TILE_W)
        self.assertEqual(landscape.cols, COLS_DEFAULT)
        self.assertEqual((landscape.frame_w, landscape.frame_h), (1920, 1080))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True,
                render=True, stage_cards=False, out_root=root,
            )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["cols"], PORTRAIT_COLS_DEFAULT)
            self.assertEqual(payload["tile_w"], PORTRAIT_TILE_W)
            box = payload["cells"]["en"]["tiles"][0]["box"]
            self.assertEqual(box[2] - box[0], PORTRAIT_TILE_W)
            self.assertEqual(box[3] - box[1], layout.sample_h)
            image = _open_copy(out_dir / "contact-sheets" / "en.png")
            try:
                expected_w = 16 * 2 + PORTRAIT_COLS_DEFAULT * PORTRAIT_TILE_W + (PORTRAIT_COLS_DEFAULT - 1) * 12
                self.assertEqual(image.width, expected_w)
            finally:
                image.close()
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True,
                render=False, stage_cards=False, cols=2, out_root=root,
            )
            overridden = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(overridden["cols"], 2)
            series = root / "series"
            series.mkdir()
            yaml_path = _write_yaml(series, lesson)
            contact_main([
                str(yaml_path), "--out", str(root / "cli"), "--cells", "en",
                "--match-titles", "--cols", "3",
            ])
            cli_manifest = json.loads(
                (root / "cli" / "lessons" / lesson["id"] / "contact-sheets" / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(cli_manifest["cols"], 3)
            self.assertFalse((root / "cli" / "index.json").exists())

    def test_landscape_geometry_stays_backward_compatible(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
            )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["cols"], COLS_DEFAULT)
            self.assertEqual(payload["tile_w"], TILE_W)
            box = payload["cells"]["en"]["tiles"][0]["box"]
            self.assertEqual(box[2] - box[0], TILE_W)
            self.assertEqual(box[3] - box[1], round(1080 * TILE_W / 1920))
            image = _open_copy(out_dir / "contact-sheets" / "en.png")
            try:
                expected_w = 16 * 2 + COLS_DEFAULT * TILE_W + (COLS_DEFAULT - 1) * 12
                self.assertEqual(image.width, expected_w)
            finally:
                image.close()


class ContactSheetSeriesIndex(unittest.TestCase):
    def test_series_directory_writes_index_json(self):
        first = _lesson()
        second = _lesson()
        second["id"] = "SHEET-TWO"
        second["format"] = "portrait"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series = root / "series"
            series.mkdir()
            _write_yaml(series, first)
            _write_yaml(series, second)
            out_root = root / "out"
            for lesson in (first, second):
                out_dir = out_root / "lessons" / lesson["id"]
                _paint(lesson, out_dir / "slides" / "en")
            contact_main([str(series), "--out", str(out_root), "--cells", "en", "--match-titles"])
            index_path = out_root / "index.json"
            self.assertTrue(index_path.is_file())
            payload = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["kind"], "contact-sheet-index")
            self.assertEqual(payload["lesson_count"], 2)
            by_id = {row["lesson_id"]: row for row in payload["lessons"]}
            self.assertEqual(set(by_id), {"SHEET-DEMO", "SHEET-TWO"})
            demo = by_id["SHEET-DEMO"]
            self.assertTrue(str(demo["source"]).endswith("SHEET-DEMO.yaml"))
            self.assertEqual(demo["format"], "16:9")
            self.assertEqual(demo["langs"], ["en"])
            self.assertEqual(demo["beat_count"], 2)
            self.assertEqual(demo["fit_warning_count"], 0)
            self.assertTrue(demo["sheets"])
            self.assertTrue(Path(demo["sheets"][0]).is_file())
            portrait = by_id["SHEET-TWO"]
            self.assertEqual(portrait["format"], "portrait")
            self.assertEqual(portrait["beat_count"], 2)
            yaml_only = root / "single"
            yaml_only.mkdir()
            yaml_path = _write_yaml(yaml_only, first)
            contact_main([str(yaml_path), "--out", str(root / "single-out"), "--cells", "en", "--match-titles"])
            self.assertFalse((root / "single-out" / "index.json").exists())

    def test_series_index_records_portrait_fit_warnings(self):
        lesson = _lesson()
        lesson["id"] = "SHEET-PORT-INDEX"
        lesson["format"] = "9:16"
        lesson["beats"][1]["title_en"] = LONG_TITLE
        warning = (
            f"portrait fit: beat=define lang=en role=title size=40 "
            f"below readable floor {PORTRAIT_FLOORS['title']}"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series = root / "series"
            series.mkdir()
            _write_yaml(series, lesson)
            out_root = root / "out"
            out_dir = out_root / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            reports = out_root / "reports"
            reports.mkdir(parents=True)
            (reports / "run.json").write_text(json.dumps({
                "items": [{
                    "lesson_id": lesson["id"],
                    "source": f"{lesson['id']}.yaml",
                    "warnings": [warning],
                }],
            }), encoding="utf-8")
            contact_main([str(series), "--out", str(out_root), "--cells", "en", "--match-titles"])
            payload = json.loads((out_root / "index.json").read_text(encoding="utf-8"))
            row = payload["lessons"][0]
            self.assertEqual(row["lesson_id"], lesson["id"])
            self.assertEqual(row["fit_warnings"], [warning])
            self.assertEqual(row["fit_warning_count"], 1)


class ContactSheetCaptions(unittest.TestCase):
    def test_default_sheets_stay_uncaptioned(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True, out_root=root,
            )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertFalse(payload.get("captions"))
            self.assertTrue(all(not tile.get("caption") for tile in payload["cells"]["en"]["tiles"]))

    def test_captions_stamp_bars_and_safe_overlay(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plain_dir = root / "plain" / "lessons" / lesson["id"]
            cap_dir = root / "caps" / "lessons" / lesson["id"]
            _paint(lesson, plain_dir / "slides" / "en")
            _paint(lesson, cap_dir / "slides" / "en")
            write_lesson_sheets(
                lesson, plain_dir, wanted_cells=["en"], match_titles=True, out_root=root / "plain",
            )
            with _engine_guard():
                write_lesson_sheets(
                    lesson, cap_dir, wanted_cells=["en"], match_titles=True,
                    captions=True, out_root=root / "caps",
                )
            plain = json.loads((plain_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            captioned = json.loads((cap_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(captioned["captions"])
            tiles = captioned["cells"]["en"]["tiles"]
            self.assertTrue(any(tile.get("caption") for tile in tiles), tiles)
            box = plain["cells"]["en"]["tiles"][0]["box"]
            plain_image = _open_copy(plain_dir / "contact-sheets" / "en.png")
            cap_image = _open_copy(cap_dir / "contact-sheets" / "en.png")
            try:
                self.assertEqual(plain_image.size, cap_image.size)
                y = box[3] - 8
                changed = False
                for x in range(box[0] + 8, box[2] - 8, 4):
                    if plain_image.getpixel((x, y)) != cap_image.getpixel((x, y)):
                        changed = True
                        break
                self.assertTrue(changed, "captioned tiles should paint a caption bar or safe overlay")
            finally:
                plain_image.close()
                cap_image.close()

    def test_cli_captions_and_with_captions_flags(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            yaml_path = _write_yaml(root, lesson)
            out_dir = root / "out" / "lessons" / lesson["id"]
            _paint(lesson, out_dir / "slides" / "en")
            contact_main([
                str(yaml_path), "--out", str(root / "out"), "--cells", "en",
                "--match-titles", "--captions",
            ])
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(payload["captions"])
            contact_main([
                str(yaml_path), "--out", str(root / "out"), "--cells", "en",
                "--match-titles", "--with-captions",
            ])
            again = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(again["captions"])
            self.assertTrue((out_dir / "contact-sheets" / "en.png").is_file())


def _tile_aspect(box: list[int]) -> float:
    width = max(1, box[2] - box[0])
    height = max(1, box[3] - box[1])
    return width / height


class ContactSheetWave5QA(unittest.TestCase):
    def test_landscape_sheets_with_and_without_captions(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plain_dir = root / "plain" / "lessons" / lesson["id"]
            cap_dir = root / "caps" / "lessons" / lesson["id"]
            _paint(lesson, plain_dir / "slides" / "en")
            _paint(lesson, cap_dir / "slides" / "en")
            write_lesson_sheets(
                lesson, plain_dir, wanted_cells=["en"], match_titles=True, out_root=root / "plain",
            )
            write_lesson_sheets(
                lesson, cap_dir, wanted_cells=["en"], match_titles=True,
                captions=True, out_root=root / "caps",
            )
            plain = json.loads((plain_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            captioned = json.loads((cap_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(plain["format"], "16:9")
            self.assertFalse(plain.get("portrait"))
            self.assertFalse(plain.get("captions"))
            self.assertTrue(captioned["captions"])
            box = plain["cells"]["en"]["tiles"][0]["box"]
            self.assertAlmostEqual(_tile_aspect(box), 16 / 9, places=2)
            self.assertGreater(box[2] - box[0], box[3] - box[1])
            plain_image = _open_copy(plain_dir / "contact-sheets" / "en.png")
            cap_image = _open_copy(cap_dir / "contact-sheets" / "en.png")
            try:
                self.assertGreater(plain_image.size[0], 400)
                self.assertGreater(plain_image.size[1], 200)
                self.assertEqual(plain_image.size, cap_image.size)
                self.assertTrue(any(tile.get("caption") for tile in captioned["cells"]["en"]["tiles"]))
            finally:
                plain_image.close()
                cap_image.close()

    def test_portrait_contact_sheet_keeps_tile_aspect_and_nonempty_output(self):
        lesson = _lesson()
        lesson["id"] = "SHEET-PORT-QA"
        lesson["format"] = "9:16"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "lessons" / lesson["id"]
            write_lesson_sheets(
                lesson, out_dir, wanted_cells=["en"], match_titles=True,
                render=True, stage_cards=False, captions=True, out_root=root,
            )
            payload = json.loads((out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(payload["portrait"])
            self.assertEqual(payload["tile_w"], PORTRAIT_TILE_W)
            self.assertEqual(payload["cols"], PORTRAIT_COLS_DEFAULT)
            tiles = payload["cells"]["en"]["tiles"]
            self.assertTrue(tiles)
            for tile in tiles:
                box = tile["box"]
                self.assertEqual(box[2] - box[0], PORTRAIT_TILE_W)
                self.assertGreater(box[3] - box[1], box[2] - box[0])
                self.assertAlmostEqual(_tile_aspect(box), 9 / 16, places=2)
            image = _open_copy(out_dir / "contact-sheets" / "en.png")
            try:
                extrema = image.getextrema()
                self.assertTrue(any(lo != hi for lo, hi in extrema), extrema)
                self.assertGreater(image.size[1], PORTRAIT_TILE_W)
            finally:
                image.close()
            slide = _open_copy(out_dir / "slides" / "en" / "01_hook.png")
            try:
                self.assertEqual(slide.size, (1080, 1920))
            finally:
                slide.close()

    def test_cli_format_flag_selects_portrait_layout(self):
        lesson = _lesson()
        lesson["id"] = "SHEET-FORMAT"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            yaml_path = _write_yaml(root, lesson)
            contact_main([
                str(yaml_path), "--out-dir", str(root / "out"), "--cells", "en",
                "--match-titles", "--render", "--no-stage-cards", "--format", "9:16",
            ])
            payload = json.loads(
                (root / "out" / "lessons" / lesson["id"] / "contact-sheets" / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertTrue(payload["portrait"])
            self.assertEqual(payload["format"], "9:16")
            box = payload["cells"]["en"]["tiles"][0]["box"]
            self.assertGreater(box[3] - box[1], box[2] - box[0])

    def test_warning_badges_and_summary_json_for_overflow_and_clean_beats(self):
        clean = _lesson()
        clean["id"] = "SHEET-CLEAN"
        dirty = _lesson()
        dirty["id"] = "SHEET-DIRTY"
        overflow = "landscape overflow: beat=define lang=en role=title size=48 reason=clipped"
        collision = "landscape collision: beat=hook lang=en role=table_grid reason=overlap"
        shrink = (
            f"landscape fit: beat=define lang=en role=title size=48 "
            f"below readable floor {LANDSCAPE_FLOORS['title']}"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = root / "reports"
            reports.mkdir()
            clean_dir = root / "lessons" / clean["id"]
            dirty_dir = root / "lessons" / dirty["id"]
            _paint(clean, clean_dir / "slides" / "en")
            _paint(dirty, dirty_dir / "slides" / "en")
            (reports / "run.json").write_text(json.dumps({
                "items": [{
                    "lesson_id": dirty["id"],
                    "source": f"{dirty['id']}.yaml",
                    "warnings": [overflow, collision, shrink],
                }],
            }), encoding="utf-8")
            write_lesson_sheets(
                clean, clean_dir, wanted_cells=["en"], match_titles=True,
                out_root=root, summary_json=True,
            )
            write_lesson_sheets(
                dirty, dirty_dir, wanted_cells=["en"], match_titles=True,
                out_root=root, summary_json=True,
            )
            clean_summary = json.loads((clean_dir / "contact-sheets" / SUMMARY_NAME).read_text(encoding="utf-8"))
            dirty_summary = json.loads((dirty_dir / "contact-sheets" / SUMMARY_NAME).read_text(encoding="utf-8"))
            self.assertEqual(clean_summary["kind"], "contact-sheet-summary")
            self.assertEqual(clean_summary["warning_count"], 0)
            self.assertEqual(clean_summary["flagged_tiles"], 0)
            self.assertTrue(all(tile["badge"] is None for tile in clean_summary["tiles"]))
            dirty_manifest = json.loads((dirty_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8"))
            badges = {tile["beat"]: tile.get("badge") for tile in dirty_manifest["cells"]["en"]["tiles"]}
            self.assertEqual(badges.get("hook"), "COLLISION")
            self.assertIn(badges.get("define"), {"OVERFLOW", "COLLISION", "SHRINK"})
            self.assertGreater(dirty_summary["flagged_tiles"], 0)
            self.assertGreater(dirty_summary["warning_count"], 0)
            clean_image = _open_copy(clean_dir / "contact-sheets" / "en.png")
            dirty_image = _open_copy(dirty_dir / "contact-sheets" / "en.png")
            try:
                clean_box = json.loads(
                    (clean_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8")
                )["cells"]["en"]["tiles"][0]["box"]
                dirty_tiles = dirty_manifest["cells"]["en"]["tiles"]
                hook = next(tile for tile in dirty_tiles if tile["beat"] == "hook")
                define = next(tile for tile in dirty_tiles if tile["beat"] == "define")
                self.assertEqual(clean_image.getpixel((clean_box[0] + 1, clean_box[1] + 1)), CLEAN_BORDER)
                self.assertEqual(dirty_image.getpixel((hook["box"][0] + 1, hook["box"][1] + 1)), COLLISION_BORDER)
                self.assertIn(
                    dirty_image.getpixel((define["box"][0] + 1, define["box"][1] + 1)),
                    {OVERFLOW_BORDER, COLLISION_BORDER, SHRINK_BORDER},
                )
            finally:
                clean_image.close()
                dirty_image.close()

    def test_multi_lesson_batch_out_dir_and_cli_backward_compatible_flags(self):
        first = _lesson()
        second = _lesson()
        second["id"] = "SHEET-BATCH-TWO"
        second["format"] = "9:16"
        fixture = ROOT / "factory" / "fixtures" / "freq_bars.yaml"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series = root / "series"
            series.mkdir()
            first_yaml = _write_yaml(series, first)
            second_yaml = _write_yaml(root, second)
            out_root = root / "out"
            for lesson in (first, second):
                _paint(lesson, out_root / "lessons" / lesson["id"] / "slides" / "en")
            contact_main([
                str(first_yaml), str(second_yaml),
                "--out-dir", str(out_root), "--cells", "en", "--match-titles",
                "--summary-json",
            ])
            self.assertTrue((out_root / "lessons" / first["id"] / "contact-sheets" / "en.png").is_file())
            self.assertTrue((out_root / "lessons" / second["id"] / "contact-sheets" / "en.png").is_file())
            self.assertTrue((out_root / "index.json").is_file())
            batch = json.loads((out_root / BATCH_SUMMARY_NAME).read_text(encoding="utf-8"))
            self.assertEqual(batch["kind"], "contact-sheet-batch-summary")
            self.assertEqual(batch["lesson_count"], 2)
            index = json.loads((out_root / "index.json").read_text(encoding="utf-8"))
            self.assertEqual({row["lesson_id"] for row in index["lessons"]}, {first["id"], second["id"]})
            portrait_manifest = json.loads(
                (out_root / "lessons" / second["id"] / "contact-sheets" / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertTrue(portrait_manifest["portrait"])
            contact_main([
                str(series), "--out", str(root / "series-out"), "--cells", "en", "--match-titles",
            ])
            self.assertTrue((root / "series-out" / "index.json").is_file())
            smoke_out = root / "smoke"
            contact_main([
                str(fixture), "--out", str(smoke_out), "--cells", "en", "--match-titles",
                "--render", "--captions", "--no-stage-cards",
            ])
            smoke_root = smoke_out / "lessons" / "FREQ-BARS-FIXTURE" / "contact-sheets"
            smoke = json.loads((smoke_root / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(smoke.get("captions"))
            self.assertTrue((smoke_root / "en.png").is_file())
            self.assertTrue(any(tile.get("caption") for tile in smoke["cells"]["en"]["tiles"]))
            image = _open_copy(smoke_root / "en.png")
            try:
                self.assertGreater(image.size[0], 400)
                self.assertGreater(image.size[1], 200)
            finally:
                image.close()
            self.assertFalse((smoke_out / BATCH_SUMMARY_NAME).exists())
            self.assertFalse((smoke_out / "index.json").exists())


if __name__ == "__main__":
    unittest.main()
