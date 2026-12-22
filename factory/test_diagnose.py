"""Diagnose walks nested lesson YAML and writes a closed probe PNG."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import diagnose


LESSON = {
    "id": "ONE",
    "title_en": "Mean",
    "title_zh": "均值",
    "beats": [{
        "id": "hook",
        "visual": "title_card",
        "seconds": 8,
        "title_en": "Mean",
        "title_zh": "均值",
        "en": "A balance point.",
        "zh": "平衡点。",
    }],
}


def _run_diagnose(lessons: Path, out_dir: Path) -> str:
    buf = io.StringIO()
    with patch.object(diagnose, "LESSONS", lessons), patch.dict(
        os.environ, {"VF_OUT": str(out_dir)},
    ), redirect_stdout(buf):
        diagnose.main()
    return buf.getvalue()


class NestedLessonWalkTests(unittest.TestCase):
    def test_nested_stat_lesson_is_scanned_when_top_level_glob_misses_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lessons = root / "lessons"
            nested = lessons / "STAT" / "ONE.yaml"
            nested.parent.mkdir(parents=True)
            nested.write_text(yaml.safe_dump(LESSON, allow_unicode=True), encoding="utf-8")
            (lessons / "youtube_titles.yaml").write_text(
                "id: YT-TITLE-FIXTURE\ntitle_en: Mean\n", encoding="utf-8",
            )
            (lessons / "STAT" / "youtube_titles.yaml").write_text(
                "id: NESTED-YT\ntitle_en: Mean\n", encoding="utf-8",
            )
            self.assertEqual(list(lessons.glob("ONE.yaml")), [])
            self.assertEqual([path.name for path in lessons.glob("*.yaml")], ["youtube_titles.yaml"])
            out_dir = root / "out"
            text = _run_diagnose(lessons, out_dir)
            probe = out_dir / "cjk_probe.png"
            self.assertTrue(probe.is_file())
            probe.unlink()
        self.assertIn("platform:", text)
        self.assertIn("latin   :", text)
        self.assertIn("cjk     :", text)
        self.assertIn("probe   :", text)
        self.assertIn("glyphs  : mixed Latin/CJK sample ok after sanitize", text)
        self.assertIn("glyphs  : ONE.yaml ok", text)
        self.assertNotIn("youtube_titles.yaml", text)
        self.assertNotIn("YT-TITLE-FIXTURE", text)
        self.assertNotIn("NESTED-YT", text)

    def test_lesson_yaml_paths_match_validate_directory_walk(self) -> None:
        from validate import collect_yaml_targets

        with tempfile.TemporaryDirectory() as tmp:
            lessons = Path(tmp) / "lessons"
            nested = lessons / "STAT" / "ONE.yaml"
            nested.parent.mkdir(parents=True)
            nested.write_text(yaml.safe_dump(LESSON, allow_unicode=True), encoding="utf-8")
            (lessons / "youtube_titles.yaml").write_text("id: SKIP\n", encoding="utf-8")
            walked = diagnose.lesson_yaml_paths(lessons)
            expected = [
                path for kind, path in collect_yaml_targets([lessons]) if kind == "file"
            ]
        self.assertEqual(walked, expected)
        self.assertEqual([path.name for path in walked], ["ONE.yaml"])
