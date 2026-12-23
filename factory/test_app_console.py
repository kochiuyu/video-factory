"""Operator-console speech, cache, collection YAML, and quiet theme loading."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app
import catalog
from theme import load_theme
from validate import validate


def _write_yaml(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class SpeechErrorFilter(unittest.TestCase):
    def test_current_validate_speech_errors_drop_when_staged_speech_exists(self) -> None:
        lesson = {
            "beats": [
                {
                    "id": "define",
                    "s1_en": "The mean is the balance point.",
                    "s1_zh": "均值是平衡点。",
                }
            ]
        }
        errors = [
            "Beat define missing English speech (en or s1_en).",
            "Beat define missing 简体 speech (zh or s1_zh).",
            "Beat define has unknown visual 'card'.",
        ]
        self.assertEqual(
            app._speech_errors(errors, lesson),
            ["Beat define has unknown visual 'card'."],
        )

    def test_legacy_narration_wording_still_drops_when_speech_exists(self) -> None:
        lesson = {"beats": [{"id": "hook", "en": "Start here.", "zh": "从这里开始。"}]}
        errors = [
            "Beat hook missing en narration",
            "Beat hook missing zh / zh_cn narration",
        ]
        self.assertEqual(app._speech_errors(errors, lesson), [])

    def test_current_speech_errors_stay_when_speech_is_still_missing(self) -> None:
        lesson = {"beats": [{"id": "define", "visual": "definition_card"}]}
        errors = [
            "Beat define missing English speech (en or s1_en).",
            "Beat define missing 简体 speech (zh or s1_zh).",
        ]
        self.assertEqual(app._speech_errors(errors, lesson), errors)

    def test_validate_emits_the_speech_strings_the_console_filters(self) -> None:
        lesson = {
            "id": "SPEECH-FILTER",
            "title_en": "Speech",
            "title_zh": "语音",
            "beats": [
                {
                    "id": "define",
                    "visual": "definition_card",
                    "seconds": 8,
                    "title_en": "Mean",
                    "title_zh": "均值",
                    "s1_en": "The mean is the balance point.",
                    "s1_zh": "均值是平衡点。",
                }
            ],
        }
        raw = validate(lesson, glyphs=False)
        self.assertFalse(any("missing English speech" in err for err in raw), raw)
        stale = [
            "Beat define missing English speech (en or s1_en).",
            "Beat define missing 简体 speech (zh or s1_zh).",
        ]
        self.assertEqual(app._speech_errors(stale, lesson), [])


class ListCacheKey(unittest.TestCase):
    def tearDown(self) -> None:
        app.invalidate_list_cache()

    def test_minicourse_yaml_paths_are_part_of_the_cache_key(self) -> None:
        wanted = {str(path) for path in catalog.iter_minicourse_paths()}
        self.assertTrue(wanted, "expected at least one minicourse YAML")
        keyed = {part[0] for part in app._list_cache_key()}
        self.assertTrue(wanted <= keyed)

    def test_minicourse_edit_busts_the_console_list_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "minicourses"
            path = folder / "W5-CACHE.yaml"
            _write_yaml(
                path,
                "id: W5-CACHE\nkind: minicourse\ntitle_en: Before\nlessons:\n- A\n- B\n",
            )
            with (
                patch.object(catalog, "iter_lesson_paths", return_value=[]),
                patch.object(catalog, "iter_module_paths", return_value=[]),
                patch.object(catalog, "iter_minicourse_paths", return_value=[path]),
                patch.dict(os.environ, {"VF_OUT": tmp}),
            ):
                app.invalidate_list_cache()
                first = app.list_lessons()
                self.assertEqual(first[0]["title_en"], "Before")
                before_key = app._list_cache_key()
                _write_yaml(
                    path,
                    "id: W5-CACHE\nkind: minicourse\ntitle_en: After edit\nlessons:\n- A\n- B\n",
                )
                after_key = app._list_cache_key()
                self.assertNotEqual(before_key, after_key)
                second = app.list_lessons()
                self.assertEqual(second[0]["title_en"], "After edit")


class CollectionYamlLoading(unittest.TestCase):
    def test_load_console_yaml_uses_load_module_for_collections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module_path = root / "modules" / "W5-MOD.yaml"
            mini_path = root / "minicourses" / "W5-MINI.yaml"
            lesson_path = root / "lessons" / "W5-LESSON.yaml"
            _write_yaml(
                module_path,
                "id: W5-MOD\nkind: module\ntitle_en: Module\nlessons:\n- A\n- B\n",
            )
            _write_yaml(
                mini_path,
                "id: W5-MINI\nkind: minicourse\ntitle_en: Mini\nlessons:\n- A\n- B\n",
            )
            _write_yaml(lesson_path, "id: W5-LESSON\ntitle_en: Lesson\nbeats: []\n")

            with (
                patch.object(app, "load_module", wraps=app.load_module) as load_mod,
                patch.object(app, "load_lesson", wraps=app.load_lesson) as load_les,
            ):
                module = app._load_console_yaml(module_path)
                mini = app._load_console_yaml(mini_path)
                lesson = app._load_console_yaml(lesson_path)

            self.assertEqual(module["id"], "W5-MOD")
            self.assertEqual(module.get("_path"), module_path)
            self.assertEqual(mini["id"], "W5-MINI")
            self.assertEqual(lesson["id"], "W5-LESSON")
            loaded_collections = {call.args[0] for call in load_mod.call_args_list}
            self.assertEqual(loaded_collections, {module_path, mini_path})
            loaded_lessons = {call.args[0] for call in load_les.call_args_list}
            self.assertEqual(loaded_lessons, {lesson_path})

    def test_module_build_postamble_reads_module_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            module_path = root / "modules" / "W5-MOD.yaml"
            _write_yaml(
                module_path,
                "id: W5-MOD-ID\nkind: module\ntitle_en: Module build\nlessons:\n- CHILD-A\n- CHILD-B\n",
            )
            proc = MagicMock()
            proc.stdout = []
            proc.returncode = 1
            seen: list[Path] = []

            def guarded_load_lesson(path: Path) -> dict:
                seen.append(Path(path))
                if Path(path).parent.name in {"modules", "minicourses"}:
                    raise AssertionError(f"load_lesson read collection YAML {path}")
                return {"id": Path(path).stem}

            with (
                patch.dict(os.environ, {"VF_OUT": str(root / "out")}),
                patch.object(app, "resolve_yaml", return_value=module_path),
                patch.object(app, "_job", dict(app._job)),
                patch.object(app, "load_lesson", side_effect=guarded_load_lesson),
                patch.object(app.subprocess, "Popen", return_value=proc),
            ):
                app.run_build(module_path.name, False, "en")
                job = dict(app._job)

            self.assertEqual(seen, [])
            self.assertEqual(job["lesson"], module_path.name)
            self.assertIn("W5-MOD-ID", job.get("log_path") or "")
            self.assertTrue((root / "out" / "last_build.log").is_file())

    def test_minicourse_build_postamble_reads_collection_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            mini_path = root / "minicourses" / "W5-MINI.yaml"
            _write_yaml(
                mini_path,
                "id: W5-MINI-ID\nkind: minicourse\ntitle_en: Mini build\nlessons:\n- CHILD-A\n- CHILD-B\n",
            )
            proc = MagicMock()
            proc.stdout = ["build-video: " + json.dumps("lessons/CHILD-A/cells/en.mp4") + "\n"]
            proc.returncode = 0
            video = root / "out" / "lessons" / "CHILD-A" / "cells" / "en.mp4"
            video.parent.mkdir(parents=True)
            video.write_bytes(b"fake")

            def guarded_load_lesson(path: Path) -> dict:
                if Path(path).parent.name in {"modules", "minicourses"}:
                    raise AssertionError(f"load_lesson read collection YAML {path}")
                return {"id": Path(path).stem}

            with (
                patch.dict(os.environ, {"VF_OUT": str(root / "out")}),
                patch.object(app, "resolve_yaml", return_value=mini_path),
                patch.object(app, "_job", dict(app._job)),
                patch.object(app, "load_lesson", side_effect=guarded_load_lesson),
                patch.object(app.subprocess, "Popen", return_value=proc),
            ):
                app.run_build(mini_path.name, False, "en")
                job = dict(app._job)

            self.assertEqual(job["lesson"], mini_path.name)
            self.assertIn("W5-MINI-ID", job.get("log_path") or "")


class QuietThemeLoad(unittest.TestCase):
    def test_load_theme_is_quiet_by_default(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            theme = load_theme("cuhk-navy")
            missing = load_theme("definitely-missing-theme")
        self.assertEqual(buf.getvalue(), "")
        self.assertEqual(theme["id"], "cuhk-navy")
        self.assertEqual(missing["id"], "cuhk-navy")

    def test_load_theme_verbose_keeps_legacy_stdout(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            theme = load_theme("cuhk-navy", verbose=True)
        text = buf.getvalue()
        self.assertEqual(theme["id"], "cuhk-navy")
        self.assertIn("theme:", text)
        self.assertIn("cuhk-navy", text)

        missing_buf = io.StringIO()
        with redirect_stdout(missing_buf):
            load_theme("definitely-missing-theme", verbose=True)
        self.assertIn("not found", missing_buf.getvalue())
        self.assertIn("cuhk-navy", missing_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
