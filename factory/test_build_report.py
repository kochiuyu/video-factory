"""Build report schema v2, sidecar discovery, beat diagnostics, and resume helpers."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_report import (
    SCHEMA_VERSION,
    BuildReport,
    discover_lesson_sidecars,
    failed_lesson_paths,
    load_report,
    merge_resumed_report,
    normalize_posix_path,
)


def _write(path: Path, payload: bytes | str = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_bytes(payload)
    return path


def _legacy_v1_report() -> dict:
    return {
        "schema_version": 1,
        "run_id": "legacy-run",
        "started_at": "2026-01-01T00:00:00+00:00",
        "mode": "video",
        "settings": {"pad_cap": 1},
        "items": [
            {
                "source": "ok.yaml",
                "source_sha256": "a" * 64,
                "parent": None,
                "warnings": [],
                "phases": [],
                "cuts": {
                    "en": {
                        "voice": "en",
                        "captions": "en",
                        "slides": "en",
                        "status": "built",
                        "path": "lessons/OK/cells/OK_en.mp4",
                        "duration_s": 12.0,
                    }
                },
                "artifacts": [{"kind": "video", "path": "lessons/OK/cells/OK_en.mp4"}],
                "status": "complete",
                "elapsed_s": 1.25,
            },
            {
                "source": "bad.yaml",
                "source_sha256": "b" * 64,
                "parent": None,
                "warnings": ["note"],
                "phases": [{"phase": "preflight", "elapsed_s": 0.1}],
                "cuts": {
                    "en": {
                        "voice": "en",
                        "captions": "en",
                        "slides": "en",
                        "status": "failed",
                    }
                },
                "artifacts": [],
                "status": "failed",
                "error": "render interrupted",
                "elapsed_s": 0.4,
            },
        ],
        "status": "failed",
        "failed_sources": ["bad.yaml"],
        "elapsed_s": 1.7,
    }


class BuildReportCompatibilityTests(unittest.TestCase):
    def test_existing_constructor_methods_and_json_fields_stay_intact(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write(root / "lesson.yaml", "id: LESSON\n")
            video = _write(root / "lessons" / "LESSON" / "cells" / "LESSON_en.mp4")
            report = BuildReport(root, "video", {"cells": "en"})
            self.assertEqual(report.root, root)
            self.assertEqual(report.items, [])
            self.assertEqual(report.active, [])
            self.assertEqual(report.data["mode"], "video")
            self.assertEqual(report.data["settings"], {"cells": "en"})
            self.assertEqual(report.data["run_id"], report.run_id)
            self.assertIn("started_at", report.data)

            def runner(_source, *, report):
                report.cuts({"en": ("en", "en", "en")})
                report.phase("mux", 0.25)
                report.warn("caption hold")
                relative = report.artifact(video, "video")
                self.assertEqual(relative, "lessons/LESSON/cells/LESSON_en.mp4")
                with redirect_stdout(StringIO()):
                    report.video("en", video, 9.5, reused=True)
                self.assertEqual(report.item["source"], "lesson.yaml")
                return ["ok"]

            result = report.run(source, runner)
            self.assertEqual(result, ["ok"])
            path = report.write([])
            data = json.loads(path.read_text(encoding="utf-8"))
            item, = data["items"]
            self.assertEqual(item["status"], "complete")
            self.assertEqual(item["cuts"]["en"]["status"], "reused")
            self.assertEqual(item["cuts"]["en"]["duration_s"], 9.5)
            self.assertEqual(item["warnings"], ["caption hold"])
            self.assertEqual(item["phases"], [{"phase": "mux", "elapsed_s": 0.25}])
            self.assertEqual(len(item["source_sha256"]), 64)
            self.assertEqual(data["status"], "complete")
            self.assertEqual(data["failed_sources"], [])
            self.assertIn("elapsed_s", data)
            self.assertEqual(path.parent, root / "reports")

    def test_failed_run_still_marks_pending_cuts_failed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write(root / "bad.yaml", "id: BAD\n")
            report = BuildReport(root, "video", {})

            def boom(_source, *, report):
                report.cuts({"en": ("en", "en", "en"), "zh": ("zh", "zh", "zh")})
                raise ValueError("interrupted")

            with self.assertRaisesRegex(ValueError, "interrupted"):
                report.run(source, boom)
            path = report.write(["bad.yaml"])
            data = json.loads(path.read_text(encoding="utf-8"))
            item, = data["items"]
            self.assertEqual(item["status"], "failed")
            self.assertEqual(item["error"], "interrupted")
            self.assertEqual(item["cuts"]["en"]["status"], "failed")
            self.assertEqual(item["cuts"]["zh"]["status"], "failed")
            self.assertEqual(data["failed_sources"], ["bad.yaml"])

    def test_preflight_success_status_remains_passed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write(root / "ok.yaml", "id: OK\n")
            report = BuildReport(root, "preflight", {})

            def check(_source, *, report):
                report.cuts({"en": ("en", "en", "en")})
                return None

            report.run(source, check)
            self.assertEqual(report.items[0]["status"], "passed")
            self.assertEqual(report.items[0]["cuts"]["en"]["status"], "checked")


class LegacyReportLoadTests(unittest.TestCase):
    def test_load_report_reads_legacy_v1_without_dropping_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.json"
            path.write_text(json.dumps(_legacy_v1_report(), indent=2) + "\n", encoding="utf-8")
            loaded = load_report(path)
            self.assertEqual(loaded["schema_version"], 1)
            self.assertEqual(loaded["run_id"], "legacy-run")
            self.assertEqual(loaded["mode"], "video")
            self.assertEqual(loaded["failed_sources"], ["bad.yaml"])
            ok, bad = loaded["items"]
            self.assertEqual(ok["status"], "complete")
            self.assertEqual(ok["artifacts"][0]["kind"], "video")
            self.assertEqual(bad["error"], "render interrupted")
            self.assertEqual(ok["sidecars"], [])
            self.assertEqual(ok["beats"], {})
            self.assertEqual(ok["diagnostics"], {})
            self.assertEqual(failed_lesson_paths(loaded), ["bad.yaml"])


class SchemaV2RoundTripTests(unittest.TestCase):
    def test_new_reports_write_schema_v2_and_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write(root / "lesson.yaml", "id: LESSON\n")
            lesson_dir = root / "lessons" / "LESSON"
            srt = _write(lesson_dir / "srt" / "en.srt", "1\n")
            report = BuildReport(root, "video", {"theme": "navy"})

            def runner(_source, *, report):
                report.cuts({"en": ("en", "en", "en")})
                report.record_sidecars(lesson_dir)
                report.record_beat_status(
                    "hook",
                    "ok",
                    lang="en",
                    tts_backend="edge",
                    tts_sidecar="present",
                    loudness={"integrated_lufs": -16.1, "true_peak_dbtp": -1.4},
                    diagnostics={"cache": "hit"},
                )
                return None

            report.run(source, runner)
            path = report.write([])
            written = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(written["schema_version"], SCHEMA_VERSION)
            self.assertEqual(written["schema_version"], 2)
            loaded = load_report(path)
            self.assertEqual(loaded["schema_version"], 2)
            self.assertEqual(loaded["settings"], {"theme": "navy"})
            item, = loaded["items"]
            self.assertEqual(item["status"], "complete")
            self.assertEqual(item["sidecars"], [{"kind": "srt", "path": "lessons/LESSON/srt/en.srt"}])
            beat = item["beats"]["en/hook"]
            self.assertEqual(beat["status"], "ok")
            self.assertEqual(beat["tts_backend"], "edge")
            self.assertEqual(beat["tts_sidecar"], "present")
            self.assertEqual(beat["loudness"]["integrated_lufs"], -16.1)
            self.assertEqual(beat["diagnostics"], {"cache": "hit"})
            self.assertTrue(srt.is_file())
            self.assertEqual(failed_lesson_paths(loaded), [])


class SidecarDiscoveryTests(unittest.TestCase):
    def test_discover_covers_expected_sidecar_kinds_and_skips_noise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lesson_dir = Path(tmp) / "lessons" / "LESSON"
            _write(lesson_dir / "srt" / "en.srt", "srt")
            _write(lesson_dir / "pdf" / "LESSON_en_slides.pdf", b"%PDF")
            _write(lesson_dir / "quiz" / "LESSON_quiz.csv", "id,prompt\n")
            _write(lesson_dir / "quiz" / "LESSON_quiz.html", "<html></html>")
            _write(lesson_dir / "quiz" / "LESSON_quiz_key.html", "<html>key</html>")
            _write(lesson_dir / "covers" / "LESSON_en.png", b"cover")
            _write(lesson_dir / "contact-sheets" / "manifest.json", "{}\n")
            _write(lesson_dir / "audio" / "en" / "hook.mp3.words.json", "{}\n")
            _write(lesson_dir / "anim" / "en" / "hook-abc.mp4", b"silent")
            _write(lesson_dir / "9x16" / "anim" / "zh" / "hook-def.mp4", b"silent-p")
            _write(lesson_dir / "cells" / "LESSON_en.mp4", b"cell")
            _write(lesson_dir / "clips" / "en" / "01_hook.mp4", b"clip")
            _write(lesson_dir / "slides" / "en" / "01_hook.png.stamp", "stamp")
            _write(lesson_dir / "audio" / "en" / "hook.mp3", b"speech")
            found = discover_lesson_sidecars(lesson_dir)
            kinds = {row["kind"] for row in found}
            paths = {row["path"] for row in found}
            self.assertEqual(
                kinds,
                {"srt", "pdf", "quiz", "cover", "manifest", "words", "silent_movie"},
            )
            self.assertIn("srt/en.srt", paths)
            self.assertIn("pdf/LESSON_en_slides.pdf", paths)
            self.assertIn("quiz/LESSON_quiz.csv", paths)
            self.assertIn("covers/LESSON_en.png", paths)
            self.assertIn("contact-sheets/manifest.json", paths)
            self.assertIn("audio/en/hook.mp3.words.json", paths)
            self.assertIn("anim/en/hook-abc.mp4", paths)
            self.assertIn("9x16/anim/zh/hook-def.mp4", paths)
            self.assertNotIn("cells/LESSON_en.mp4", paths)
            self.assertNotIn("clips/en/01_hook.mp4", paths)
            self.assertTrue(all("\\" not in row["path"] for row in found))
            self.assertEqual(found, sorted(found, key=lambda row: (row["path"], row["kind"])))

    def test_posix_path_normalization_converts_windows_separators(self) -> None:
        self.assertEqual(
            normalize_posix_path(r"lessons\LESSON\srt\en.srt"),
            "lessons/LESSON/srt/en.srt",
        )
        self.assertEqual(
            normalize_posix_path("lessons\\LESSON\\quiz\\LESSON_quiz.csv"),
            "lessons/LESSON/quiz/LESSON_quiz.csv",
        )
        self.assertEqual(normalize_posix_path("./anim/en/hook.mp4"), "anim/en/hook.mp4")

    def test_record_sidecars_stores_root_relative_posix_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write(root / "lesson.yaml", "id: LESSON\n")
            lesson_dir = root / "lessons" / "LESSON"
            _write(lesson_dir / "srt" / "zh.srt", "srt")
            _write(lesson_dir / "covers" / "LESSON_zh.png", b"cover")
            report = BuildReport(root, "video", {})

            def runner(_source, *, report):
                recorded = report.record_sidecars(lesson_dir)
                again = report.record_sidecars(lesson_dir)
                self.assertEqual(recorded, again)
                return recorded

            recorded = report.run(source, runner)
            self.assertEqual(
                recorded,
                [
                    {"kind": "cover", "path": "lessons/LESSON/covers/LESSON_zh.png"},
                    {"kind": "srt", "path": "lessons/LESSON/srt/zh.srt"},
                ],
            )
            item = report.items[0]
            self.assertEqual(item["sidecars"], recorded)
            sidecar_artifacts = [row for row in item["artifacts"] if row["kind"] != "video"]
            self.assertEqual(sidecar_artifacts, recorded)
            self.assertTrue(all("/" in row["path"] and "\\" not in row["path"] for row in recorded))

    def test_missing_lesson_dir_discovers_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "gone"
            self.assertEqual(discover_lesson_sidecars(missing), [])


class BeatStatusTests(unittest.TestCase):
    def test_record_beat_status_supports_ok_failed_skipped_and_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write(root / "lesson.yaml", "id: LESSON\n")
            report = BuildReport(root, "video", {})

            def runner(_source, *, report):
                report.record_beat_status("hook", "ok", lang="en", tts_backend="google")
                report.record_beat_status(
                    "idea",
                    "failed",
                    lang="zh",
                    error="tts timeout",
                    tts_backend="edge",
                    tts_sidecar="missing_on_cache_hit",
                    loudness={"integrated_lufs": -18.0, "gain_db": 1.5},
                )
                report.record_beat_status("close", "skipped", diagnostics={"reason": "slides-only"})
                with self.assertRaisesRegex(ValueError, "beat status"):
                    report.record_beat_status("hook", "pending")
                return None

            report.run(source, runner)
            beats = report.items[0]["beats"]
            self.assertEqual(beats["en/hook"]["status"], "ok")
            self.assertEqual(beats["zh/idea"]["status"], "failed")
            self.assertEqual(beats["zh/idea"]["error"], "tts timeout")
            self.assertEqual(beats["zh/idea"]["tts_sidecar"], "missing_on_cache_hit")
            self.assertEqual(beats["zh/idea"]["loudness"]["gain_db"], 1.5)
            self.assertEqual(beats["close"]["status"], "skipped")
            self.assertEqual(beats["close"]["diagnostics"], {"reason": "slides-only"})
            diagnostics = report.items[0]["diagnostics"]["beats"]
            self.assertEqual(diagnostics["zh/idea"]["tts_backend"], "edge")
            self.assertEqual(failed_lesson_paths(report), ["lesson.yaml"])

    def test_updating_a_beat_replaces_the_previous_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = _write(root / "lesson.yaml", "id: LESSON\n")
            report = BuildReport(root, "video", {})

            def runner(_source, *, report):
                report.record_beat_status("hook", "failed", lang="en", error="first")
                report.record_beat_status("hook", "ok", lang="en", tts_sidecar="present")
                return None

            report.run(source, runner)
            beat = report.items[0]["beats"]["en/hook"]
            self.assertEqual(beat["status"], "ok")
            self.assertNotIn("error", beat)
            self.assertEqual(beat["tts_sidecar"], "present")
            self.assertEqual(failed_lesson_paths(report), [])


class ResumeHelperTests(unittest.TestCase):
    def _write_batch(self, root: Path, rows: list[tuple[str, str, str | None]]) -> Path:
        report = BuildReport(root, "video", {})
        for name, outcome, error in rows:
            source = _write(root / name, f"id: {name}\n")

            def runner(_source, *, report, outcome=outcome, error=error):
                if outcome == "failed":
                    raise ValueError(error or "failed")
                report.cuts({"en": ("en", "en", "en")})
                return None

            if outcome == "failed":
                with self.assertRaises(ValueError):
                    report.run(source, runner)
            else:
                report.run(source, runner)
        failures = [name for name, outcome, _error in rows if outcome == "failed"]
        return report.write(failures)

    def test_failed_lesson_paths_are_deduplicated_in_report_order(self) -> None:
        report = {
            "schema_version": 2,
            "items": [
                {"source": "b.yaml", "status": "complete", "cuts": {}, "beats": {}},
                {"source": "a.yaml", "status": "failed", "error": "boom", "cuts": {}},
                {"source": "c.yaml", "status": "complete", "cuts": {"en": {"status": "failed"}}},
                {"source": "a.yaml", "status": "failed", "error": "again", "cuts": {}},
                {"source": "d.yaml", "cuts": {}},
            ],
            "failed_sources": ["a.yaml", "e.yaml"],
        }
        self.assertEqual(failed_lesson_paths(report), ["a.yaml", "c.yaml", "d.yaml", "e.yaml"])

    def test_merge_resumed_report_flips_retried_failure_and_keeps_passed_lessons(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            prior_path = self._write_batch(
                root / "prior",
                [("keep.yaml", "complete", None), ("retry.yaml", "failed", "first pass")],
            )
            prior = load_report(prior_path)
            self.assertEqual(failed_lesson_paths(prior), ["retry.yaml"])

            rerun_root = root / "rerun"
            rerun_path = self._write_batch(rerun_root, [("retry.yaml", "complete", None)])
            rerun = load_report(rerun_path)
            merged = merge_resumed_report(prior, rerun)

            sources = [item["source"] for item in merged["items"]]
            self.assertEqual(sources, ["keep.yaml", "retry.yaml"])
            by_source = {item["source"]: item for item in merged["items"]}
            self.assertEqual(by_source["keep.yaml"]["status"], "complete")
            self.assertEqual(by_source["retry.yaml"]["status"], "complete")
            self.assertNotIn("error", by_source["retry.yaml"])
            self.assertEqual(merged["status"], "complete")
            self.assertEqual(merged["failed_sources"], [])
            self.assertEqual(failed_lesson_paths(merged), [])
            self.assertEqual(merged["schema_version"], 2)
            self.assertEqual(prior["items"][1]["status"], "failed")

    def test_merge_keeps_retry_failure_and_does_not_drop_unrelated_passes(self) -> None:
        prior = {
            "schema_version": 1,
            "run_id": "prior",
            "items": [
                {"source": "keep.yaml", "status": "complete", "cuts": {}, "artifacts": []},
                {
                    "source": "retry.yaml",
                    "status": "failed",
                    "error": "old",
                    "cuts": {},
                    "artifacts": [],
                },
            ],
            "status": "failed",
            "failed_sources": ["retry.yaml"],
        }
        rerun = {
            "schema_version": 2,
            "run_id": "rerun",
            "items": [
                {
                    "source": "retry.yaml",
                    "status": "failed",
                    "error": "still broken",
                    "cuts": {},
                    "artifacts": [],
                    "sidecars": [],
                    "beats": {"hook": {"beat_id": "hook", "status": "failed"}},
                    "diagnostics": {},
                }
            ],
            "status": "failed",
            "failed_sources": ["retry.yaml"],
        }
        merged = merge_resumed_report(prior, rerun)
        by_source = {item["source"]: item for item in merged["items"]}
        self.assertEqual(by_source["keep.yaml"]["status"], "complete")
        self.assertEqual(by_source["retry.yaml"]["error"], "still broken")
        self.assertEqual(failed_lesson_paths(merged), ["retry.yaml"])
        self.assertEqual(merged["status"], "failed")
        self.assertEqual(merged["resume_run_id"], "rerun")


if __name__ == "__main__":
    unittest.main()
