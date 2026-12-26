"""Resume, module discovery, schema v2 sidecars, and --strict-sidecars.

Fast and deterministic: no network or live TTS. File handles are closed
before temporary files are removed.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build
import catalog
import ff
from build_report import BuildReport, load_report


def _release_build_logs() -> None:
    build._detach_log()


def _tiny_lesson(lesson_id: str) -> dict:
    return {
        "id": lesson_id,
        "title_en": "Resume",
        "title_zh": "续跑",
        "title_zh_hk": "續跑",
        "duration_target_s": 2,
        "beats": [{
            "id": "opening",
            "visual": "title_card",
            "seconds": 2,
            "title_en": "Resume",
            "title_zh": "续跑",
            "title_zh_hk": "續跑",
            "en": "Keep the report.",
            "zh": "留下报告。",
            "zh_hk": "留低報告。",
        }],
    }


def _write_yaml(path: Path, payload: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(payload, allow_unicode=True), encoding="utf-8")
    return path


def _write_tone(path: Path, seconds: float = 0.45, freq: int = 440) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ff.check_call([
        "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds:.3f}",
        "-c:a", "libmp3lame", str(path),
    ])


def _job_env(**extra: str) -> dict[str, str]:
    env = {
        "VF_CLIP_JOBS": "1",
        "VF_BEAT_FADE": "0",
        "VF_PAD_CAP": "",
        "VF_PAD_JOBS": "1",
        "VF_CELL_JOBS": "1",
        "VF_LESSON_JOBS": "1",
        "PYTHONUTF8": "1",
    }
    env.update(extra)
    return env


def _prior_report(path: Path, rows: list[tuple[str, str]]) -> Path:
    report = {
        "schema_version": 2,
        "run_id": "prior-run",
        "started_at": "2026-01-01T00:00:00+00:00",
        "mode": "video",
        "settings": {},
        "items": [],
        "status": "failed",
        "failed_sources": [name for name, status in rows if status != "complete"],
    }
    for name, status in rows:
        item = {
            "source": name,
            "source_sha256": "a" * 64,
            "parent": None,
            "warnings": [],
            "phases": [],
            "cuts": {"en": {"voice": "en", "captions": "en", "slides": "en", "status": "built" if status == "complete" else "failed"}},
            "artifacts": [],
            "sidecars": [],
            "beats": {},
            "diagnostics": {},
            "status": status,
        }
        if status != "complete":
            item["error"] = "first pass failed"
        report["items"].append(item)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return path


def _batch_report_path(out_root: Path, log: str) -> Path:
    lines = [line for line in log.splitlines() if line.startswith("build-report: ")]
    if not lines:
        raise AssertionError(f"missing build-report line in:\n{log}")
    relative = json.loads(lines[-1].removeprefix("build-report: "))
    return out_root / relative


class ResumeCliTests(unittest.TestCase):
    def tearDown(self) -> None:
        _release_build_logs()

    def test_resume_runs_only_failed_lessons_and_merges_results(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            keep = _write_yaml(root / "keep.yaml", _tiny_lesson("KEEP"))
            retry = _write_yaml(root / "retry.yaml", _tiny_lesson("RETRY"))
            prior = _prior_report(root / "prior.json", [("keep.yaml", "complete"), ("retry.yaml", "failed")])
            out_root = root / "out"
            seen: list[str] = []

            def fake_build(source: Path, *_args, **_kwargs):
                seen.append(Path(source).name)
                return []

            try:
                with (
                    patch.object(build, "build", side_effect=fake_build),
                    patch.object(build, "resolve_resume_source", side_effect=lambda name, search=None: {
                        "keep.yaml": keep, "retry.yaml": retry,
                    }.get(Path(name).name)),
                    patch.object(sys, "argv", [
                        "build.py", "--out", str(out_root), "--resume", str(prior),
                        "--only-failed", "--slides-only",
                    ]),
                    redirect_stdout(StringIO()) as log,
                ):
                    build.main()
            finally:
                _release_build_logs()
            self.assertEqual(seen, ["retry.yaml"])
            self.assertIn("resume: retry.yaml", log.getvalue())
            merged = load_report(_batch_report_path(out_root, log.getvalue()))
            by_source = {item["source"]: item for item in merged["items"]}
            self.assertEqual(by_source["keep.yaml"]["status"], "complete")
            self.assertEqual(by_source["retry.yaml"]["status"], "complete")
            self.assertEqual(merged["status"], "complete")
            self.assertEqual(merged["failed_sources"], [])
            self.assertEqual(merged["schema_version"], 2)
            self.assertTrue(merged.get("resume_run_id"))

    def test_resume_with_zero_failed_lessons_exits_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            prior = _prior_report(root / "ok.json", [("keep.yaml", "complete")])
            prior_data = json.loads(prior.read_text(encoding="utf-8"))
            prior_data["status"] = "complete"
            prior_data["failed_sources"] = []
            prior.write_text(json.dumps(prior_data, indent=2) + "\n", encoding="utf-8")
            out_root = root / "out"
            with (
                patch.object(build, "build", side_effect=AssertionError("rebuilt")) as render,
                patch.object(sys, "argv", [
                    "build.py", "--out", str(out_root), "--resume", str(prior), "--slides-only",
                ]),
                redirect_stdout(StringIO()) as log,
            ):
                build.main()
            render.assert_not_called()
            self.assertIn("resume: no failed lessons remain", log.getvalue())
            self.assertFalse((out_root / "reports").exists())


class ModuleDiscoveryTests(unittest.TestCase):
    def tearDown(self) -> None:
        _release_build_logs()

    def test_all_modules_discovers_modules_and_minicourses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            module = _write_yaml(root / "MOD-DEMO.yaml", {
                "id": "MOD-DEMO", "kind": "module", "title_en": "Demo",
                "lessons": ["A", "B"],
            })
            course = _write_yaml(root / "MINI-DEMO.yaml", {
                "id": "MINI-DEMO", "kind": "minicourse", "title_en": "Mini",
                "lessons": ["A", "B"],
            })
            seen: list[str] = []

            def fake_module(source: Path, *_args, **_kwargs):
                seen.append(Path(source).name)
                return []

            def fake_minicourse(source: Path, *_args, **_kwargs):
                seen.append(Path(source).name)
                return []

            out_root = root / "out"
            try:
                with (
                    patch.object(catalog, "iter_module_paths", return_value=[module]),
                    patch.object(catalog, "iter_minicourse_paths", return_value=[course]),
                    patch.object(catalog, "iter_lesson_paths", return_value=[]),
                    patch.object(build, "build_module", side_effect=fake_module),
                    patch.object(build, "build_minicourse", side_effect=fake_minicourse),
                    patch.object(sys, "argv", [
                        "build.py", "--out", str(out_root), "--all-modules", "--slides-only",
                    ]),
                    redirect_stdout(StringIO()) as log,
                ):
                    build.main()
            finally:
                _release_build_logs()
            self.assertEqual(seen, ["MOD-DEMO.yaml", "MINI-DEMO.yaml"])
            self.assertIn("batch: finished 2 lessons", log.getvalue())
            report = load_report(_batch_report_path(out_root, log.getvalue()))
            self.assertEqual([item["source"] for item in report["items"]], ["MOD-DEMO.yaml", "MINI-DEMO.yaml"])
            self.assertEqual(report["status"], "complete")

    def test_all_include_modules_keeps_lessons_and_adds_collections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            lesson = _write_yaml(root / "LESSON.yaml", _tiny_lesson("LESSON"))
            module = _write_yaml(root / "MOD-DEMO.yaml", {
                "id": "MOD-DEMO", "kind": "module", "title_en": "Demo",
                "lessons": ["A", "B"],
            })
            course = _write_yaml(root / "MINI-DEMO.yaml", {
                "id": "MINI-DEMO", "kind": "minicourse", "title_en": "Mini",
                "lessons": ["A", "B"],
            })
            seen: list[str] = []

            def fake_build(source: Path, *_args, **_kwargs):
                seen.append(Path(source).name)
                return []

            def fake_module(source: Path, *_args, **_kwargs):
                seen.append(Path(source).name)
                return []

            def fake_minicourse(source: Path, *_args, **_kwargs):
                seen.append(Path(source).name)
                return []

            out_root = root / "out"
            try:
                with (
                    patch.object(catalog, "iter_lesson_paths", return_value=[lesson]),
                    patch.object(catalog, "iter_module_paths", return_value=[module]),
                    patch.object(catalog, "iter_minicourse_paths", return_value=[course]),
                    patch.object(build, "build", side_effect=fake_build),
                    patch.object(build, "build_module", side_effect=fake_module),
                    patch.object(build, "build_minicourse", side_effect=fake_minicourse),
                    patch.object(sys, "argv", [
                        "build.py", "--out", str(out_root), "--all", "--include-modules",
                        "--slides-only",
                    ]),
                    redirect_stdout(StringIO()),
                ):
                    build.main()
            finally:
                _release_build_logs()
            self.assertEqual(seen, ["LESSON.yaml", "MOD-DEMO.yaml", "MINI-DEMO.yaml"])

    def test_plain_all_still_builds_only_lessons(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            lesson = _write_yaml(root / "LESSON.yaml", _tiny_lesson("LESSON"))
            seen: list[str] = []

            def fake_build(source: Path, *_args, **_kwargs):
                seen.append(Path(source).name)
                return []

            out_root = root / "out"
            try:
                with (
                    patch.object(catalog, "iter_lesson_paths", return_value=[lesson]),
                    patch.object(catalog, "iter_module_paths", side_effect=AssertionError("modules")),
                    patch.object(build, "build", side_effect=fake_build),
                    patch.object(sys, "argv", [
                        "build.py", "--out", str(out_root), "--all", "--slides-only",
                    ]),
                    redirect_stdout(StringIO()),
                ):
                    build.main()
            finally:
                _release_build_logs()
            self.assertEqual(seen, ["LESSON.yaml"])


class SidecarReportTests(unittest.TestCase):
    def tearDown(self) -> None:
        _release_build_logs()

    def test_schema_v2_report_lists_sidecars_and_beat_diagnostics(self) -> None:
        lesson = _tiny_lesson("SIDECAR-REPORT")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write_yaml(root / f"{lesson['id']}.yaml", lesson)
            out_root = root / "out"
            _write_tone(out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3")
            env = _job_env()
            try:
                with (
                    patch.dict(os.environ, env),
                    patch.object(sys, "argv", [
                        "build.py", str(source), "--out", str(out_root), "--no-tts",
                        "--cells", "en", "--match-titles", "--no-progress-bar",
                    ]),
                    redirect_stdout(StringIO()) as log,
                ):
                    build.main()
            finally:
                _release_build_logs()
            report = load_report(_batch_report_path(out_root, log.getvalue()))
            self.assertEqual(report["schema_version"], 2)
            item, = report["items"]
            kinds = {row["kind"] for row in item["sidecars"]}
            paths = {row["path"] for row in item["sidecars"]}
            self.assertIn("srt", kinds)
            self.assertIn("quiz", kinds)
            self.assertIn("cover", kinds)
            self.assertIn("manifest", kinds)
            self.assertTrue(any(path.endswith("en.srt") for path in paths))
            self.assertTrue(any(path.endswith("build_manifest.json") for path in paths))
            self.assertTrue(all("\\" not in row["path"] for row in item["sidecars"]))
            beat = item["beats"]["en/opening"]
            self.assertEqual(beat["status"], "ok")
            self.assertIn("tts_sidecar", beat)
            self.assertIn("loudness", beat)
            self.assertIn("diagnostics", beat)
            self.assertIn("silence", beat["diagnostics"])
            self.assertIn("en/opening", item["diagnostics"]["beats"])
            lesson_report = out_root / "lessons" / lesson["id"] / "build_report.json"
            lesson_data = json.loads(lesson_report.read_text(encoding="utf-8"))
            self.assertEqual(lesson_data["schema_version"], 2)
            self.assertTrue(lesson_data["items"][0]["sidecars"])

    def test_strict_sidecars_passes_when_expected_files_exist(self) -> None:
        lesson = _tiny_lesson("SIDECAR-STRICT-OK")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write_yaml(root / f"{lesson['id']}.yaml", lesson)
            out_root = root / "out"
            _write_tone(out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3")
            env = _job_env()
            try:
                with (
                    patch.dict(os.environ, env),
                    patch.object(sys, "argv", [
                        "build.py", str(source), "--out", str(out_root), "--no-tts",
                        "--cells", "en", "--match-titles", "--no-progress-bar",
                        "--strict-sidecars",
                    ]),
                    redirect_stdout(StringIO()),
                ):
                    build.main()
            finally:
                _release_build_logs()
            lesson_out = out_root / "lessons" / lesson["id"]
            self.assertTrue((lesson_out / "srt" / "en.srt").is_file())
            self.assertTrue((lesson_out / "build_manifest.json").is_file())
            self.assertEqual(
                build.missing_required_sidecars(
                    lesson, lesson_out, {"en": ("en", "en", "en")},
                ),
                [],
            )

    def test_strict_sidecars_fails_when_required_sidecar_missing(self) -> None:
        lesson = _tiny_lesson("SIDECAR-STRICT-MISS")
        cells = {"en": ("en", "en", "en")}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            lesson_out = root / "lessons" / lesson["id"]
            quiz = lesson_out / "quiz"
            quiz.mkdir(parents=True)
            (quiz / f"{lesson['id']}_quiz.csv").write_text("id\n", encoding="utf-8")
            (quiz / f"{lesson['id']}_quiz.html").write_text("<html></html>", encoding="utf-8")
            (quiz / f"{lesson['id']}_quiz_key.html").write_text("<html></html>", encoding="utf-8")
            covers = lesson_out / "covers"
            covers.mkdir()
            (covers / f"{lesson['id']}_en.png").write_bytes(b"cover")
            srt_dir = lesson_out / "srt"
            srt_dir.mkdir()
            (lesson_out / "build_manifest.json").write_text("{}\n", encoding="utf-8")
            missing = build.missing_required_sidecars(lesson, lesson_out, cells)
            self.assertTrue(any("srt" in row for row in missing), missing)
            with self.assertRaisesRegex(RuntimeError, "strict-sidecars"):
                build.verify_required_sidecars(lesson, lesson_out, cells)

            source = _write_yaml(root / f"{lesson['id']}.yaml", lesson)
            out_root = root / "out"
            _write_tone(out_root / "lessons" / lesson["id"] / "audio" / "en" / "opening.mp3")
            env = _job_env()
            original = build.write_srt

            def drop_srt(cues, dest):
                original(cues, dest)
                Path(dest).unlink()

            try:
                with (
                    patch.dict(os.environ, env),
                    patch.object(build, "write_srt", side_effect=drop_srt),
                    patch.object(sys, "argv", [
                        "build.py", str(source), "--out", str(out_root), "--no-tts",
                        "--cells", "en", "--match-titles", "--no-progress-bar",
                        "--strict-sidecars",
                    ]),
                    redirect_stdout(StringIO()) as log,
                ):
                    with self.assertRaises(SystemExit) as raised:
                        build.main()
            finally:
                _release_build_logs()
            self.assertIn("failed", str(raised.exception).lower())
            self.assertIn("SIDECAR-STRICT-MISS.yaml", str(raised.exception))
            self.assertIn("strict-sidecars", log.getvalue())

    def test_strict_sidecars_uses_9x16_anim_cache_for_portrait_lessons(self) -> None:
        lesson = {
            "id": "PORTRAIT-ANIM-SC",
            "format": "9:16",
            "title_en": "Portrait",
            "title_zh": "竖屏",
            "title_zh_hk": "直屏",
            "duration_target_s": 8,
            "beats": [{"id": "a1", "visual": "animated", "scene": "one_ten", "seconds": 8, "en": "Ten."}],
        }
        cells = {"en": ("en", "en", "en")}
        with tempfile.TemporaryDirectory() as tmp:
            lesson_out = Path(tmp) / "lessons" / lesson["id"]
            for rel in (
                "quiz/PORTRAIT-ANIM-SC_quiz.csv",
                "quiz/PORTRAIT-ANIM-SC_quiz.html",
                "quiz/PORTRAIT-ANIM-SC_quiz_key.html",
                "covers/PORTRAIT-ANIM-SC_en.png",
                "srt/en.srt",
                "build_manifest.json",
            ):
                p = lesson_out / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"ok")
            missing = build.missing_required_sidecars(lesson, lesson_out, cells)
            self.assertTrue(any("silent_movie" in row for row in missing), missing)
            anim_movie = lesson_out / "9x16" / "anim" / "en" / "a1.mp4"
            anim_movie.parent.mkdir(parents=True, exist_ok=True)
            anim_movie.write_bytes(b"mp4-data")
            self.assertEqual(build.missing_required_sidecars(lesson, lesson_out, cells), [])
            self.assertEqual(
                build.missing_required_sidecars(
                    lesson, lesson_out, cells, slides_only=True, write_pdfs=True,
                ),
                [],
            )


class HelperUnitTests(unittest.TestCase):
    def test_discover_batch_paths_reads_catalog_helpers(self) -> None:
        lesson = Path("lesson.yaml")
        module = Path("module.yaml")
        course = Path("course.yaml")
        with (
            patch.object(catalog, "iter_lesson_paths", return_value=[lesson]),
            patch.object(catalog, "iter_module_paths", return_value=[module]),
            patch.object(catalog, "iter_minicourse_paths", return_value=[course]),
        ):
            self.assertEqual(build.discover_batch_paths(lessons=True, collections=False), [lesson])
            self.assertEqual(
                build.discover_batch_paths(lessons=True, collections=True),
                [lesson, module, course],
            )
            self.assertEqual(
                build.discover_batch_paths(lessons=False, collections=True),
                [module, course],
            )

    def test_record_diagnostics_is_noop_without_active_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = BuildReport(Path(tmp), "video", {})
            build.record_lesson_build_diagnostics(
                report,
                lesson=_tiny_lesson("NO-ACTIVE"),
                out_dir=Path(tmp),
                cells={"en": ("en", "en", "en")},
            )
            self.assertEqual(report.items, [])

    def test_build_report_write_is_atomic_and_leaves_no_tmp_files(self) -> None:
        import cache

        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp)
            report = BuildReport(out_root, "video", {})
            dest = report.write([])
            self.assertTrue(dest.is_file())
            first = dest.read_bytes()
            self.assertEqual(json.loads(first.decode("utf-8"))["status"], "complete")
            leftovers = [p for p in (out_root / "reports").iterdir() if p.name.endswith(".tmp")]
            self.assertEqual(leftovers, [])
            with patch.object(cache.os, "replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    report.write(["broken.yaml"])
            self.assertEqual(dest.read_bytes(), first)
            leftovers = [p for p in (out_root / "reports").iterdir() if p.name.endswith(".tmp")]
            self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
