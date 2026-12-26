"""Serial vs parallel pad, cell, and --all lesson builds."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import threading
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
from mux import probe_duration


def _release_build_logs() -> None:
    build._detach_log()


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(64 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _write_tone(path: Path, seconds: float = 0.45, freq: int = 440) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ff.check_call([
        "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds:.3f}",
        "-c:a", "libmp3lame", str(path),
    ])


def _tiny_lesson(lesson_id: str, *, beats: int = 2) -> dict:
    rows = []
    for index in range(beats):
        beat_id = "opening" if index == 0 else f"beat{index + 1}"
        rows.append({
            "id": beat_id,
            "visual": "title_card",
            "seconds": 2,
            "title_en": f"Parallel {index + 1}",
            "title_zh": f"并行{index + 1}",
            "title_zh_hk": f"並行{index + 1}",
            "en": "Keep the clip.",
            "zh": "留下片段。",
        })
    return {
        "id": lesson_id,
        "title_en": "Parallel",
        "title_zh": "并行",
        "title_zh_hk": "並行",
        "duration_target_s": 2,
        "beats": rows,
    }


def _job_env(**extra: str) -> dict[str, str]:
    env = {
        "VF_CLIP_JOBS": "1",
        "VF_BEAT_FADE": "0",
        "VF_PAD_CAP": "",
        "VF_PAD_JOBS": "1",
        "VF_CELL_JOBS": "1",
        "VF_LESSON_JOBS": "1",
        "VF_TTS_JOBS": "3",
    }
    env.update(extra)
    return env


def _seed_audio(out_root: Path, lesson: dict) -> None:
    audio_root = out_root / "lessons" / lesson["id"] / "audio"
    for lang, freq in (("en", 440), ("zh", 550)):
        for index, beat in enumerate(lesson["beats"]):
            _write_tone(audio_root / lang / f"{beat['id']}.mp3", 0.40 + 0.05 * index, freq=freq)


def _build_lesson(source: Path, out_root: Path, env: dict[str, str]) -> Path:
    with patch.dict(os.environ, env), redirect_stdout(StringIO()):
        build.build(
            source, out_root, "en",
            tts=False, match_titles=True,
            progress_bar=False, write_pdfs=False,
        )
    return out_root / "lessons" / yaml.safe_load(source.read_text(encoding="utf-8"))["id"]


def _collect_outputs(lesson_out: Path) -> dict[str, object]:
    cells = {
        path.name: _sha256(path)
        for path in sorted((lesson_out / "cells").glob("*.mp4"))
    }
    srts = {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted((lesson_out / "srt").glob("*.srt"))
    }
    pads = {}
    padded_root = lesson_out / "audio" / "padded"
    if padded_root.is_dir():
        for path in sorted(padded_root.rglob("*.wav")):
            pads[path.relative_to(lesson_out).as_posix()] = round(probe_duration(path), 3)
    stamps = {
        path.relative_to(lesson_out).as_posix(): path.read_text(encoding="utf-8").strip()
        for path in sorted(lesson_out.rglob("*.stamp"))
    }
    return {"cells": cells, "srts": srts, "pads": pads, "stamps": stamps}


class WorkerControlTests(unittest.TestCase):
    def _cleared(self) -> dict[str, str]:
        skip = {
            "VF_PAD_JOBS", "VF_CELL_JOBS", "VF_LESSON_JOBS",
            "VF_CLIP_JOBS", "VF_TTS_JOBS",
        }
        return {key: value for key, value in os.environ.items() if key not in skip}

    def test_windows_defaults_stay_serial_and_honor_override(self) -> None:
        with patch.dict(os.environ, self._cleared(), clear=True), patch.object(
            build.os, "name", "nt",
        ), patch("os.cpu_count", return_value=8):
            self.assertEqual(build._pad_workers(), 1)
            self.assertEqual(build._cell_workers(), 1)
            self.assertEqual(build._lesson_workers(), 1)
        with patch.dict(os.environ, {**self._cleared(), "VF_PAD_JOBS": "3", "VF_CELL_JOBS": "2", "VF_LESSON_JOBS": "2"}, clear=True), patch.object(
            build.os, "name", "nt",
        ), patch("os.cpu_count", return_value=8):
            self.assertEqual(build._pad_workers(), 3)
            self.assertEqual(build._cell_workers(), 2)
            self.assertEqual(build._lesson_workers(), 2)

    def test_invalid_and_oversized_values_are_bounded(self) -> None:
        with patch.dict(os.environ, {**self._cleared(), "VF_PAD_JOBS": "nope", "VF_CELL_JOBS": "99", "VF_LESSON_JOBS": "0"}, clear=True), patch.object(
            build.os, "name", "posix",
        ), patch("os.cpu_count", return_value=8):
            self.assertEqual(build._pad_workers(), 3)
            self.assertEqual(build._cell_workers(), 4)
            self.assertEqual(build._lesson_workers(), 1)

    def test_clip_and_tts_caps_stay_intact(self) -> None:
        from tts import tts_jobs

        with patch.dict(os.environ, {**self._cleared(), "VF_CLIP_JOBS": "9", "VF_TTS_JOBS": "9"}, clear=True), patch(
            "os.cpu_count", return_value=8,
        ):
            self.assertEqual(build._clip_workers(), 4)
            self.assertEqual(tts_jobs(), 4)

    def test_parallel_cells_do_not_nest_clip_pools(self) -> None:
        with patch.dict(os.environ, {**self._cleared(), "VF_CLIP_JOBS": "3", "VF_CELL_JOBS": "2"}, clear=True), patch(
            "os.cpu_count", return_value=8,
        ):
            self.assertEqual(build._clip_workers(), 3)
            self.assertEqual(build._cell_clip_workers(2), 1)
            self.assertEqual(build._cell_clip_workers(1), 3)

    def test_posix_defaults_are_memory_safe(self) -> None:
        with patch.dict(os.environ, self._cleared(), clear=True), patch.object(
            build.os, "name", "posix",
        ), patch("os.cpu_count", return_value=8):
            self.assertEqual(build._pad_workers(), 3)
            self.assertEqual(build._cell_workers(), 2)
            self.assertEqual(build._lesson_workers(), 1)
            self.assertLessEqual(build._pad_workers(), 4)
            self.assertLessEqual(build._cell_workers(), 4)
            self.assertLessEqual(build._lesson_workers(), 2)


class SerialParallelOutputTests(unittest.TestCase):
    def tearDown(self) -> None:
        _release_build_logs()

    def test_serial_and_parallel_hashes_match(self) -> None:
        lesson = _tiny_lesson("PAR-HASH", beats=2)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            serial_out = root / "serial"
            parallel_out = root / "parallel"
            _seed_audio(serial_out, lesson)
            _seed_audio(parallel_out, lesson)
            serial_lesson = _build_lesson(source, serial_out, _job_env())
            parallel_lesson = _build_lesson(
                source, parallel_out, _job_env(VF_PAD_JOBS="2", VF_CELL_JOBS="2"),
            )
            serial = _collect_outputs(serial_lesson)
            parallel = _collect_outputs(parallel_lesson)
            self.assertEqual(serial["srts"], parallel["srts"])
            self.assertEqual(serial["pads"], parallel["pads"])
            self.assertEqual(serial["cells"], parallel["cells"])
            self.assertEqual(set(serial["cells"]), {f"{lesson['id']}_en.mp4", f"{lesson['id']}_zh.mp4"})
            self.assertTrue(serial["stamps"])
            self.assertEqual(serial["stamps"], parallel["stamps"])

    def test_parallel_pad_masters_each_language_after_its_beats(self) -> None:
        lesson = _tiny_lesson("PAR-MASTER", beats=2)
        mastered: list[str] = []
        real_master = build.master_language_pads

        def tracking_master(sources, pads, lang):
            for pad in pads:
                self.assertTrue(Path(pad).is_file(), pad)
            mastered.append(lang)
            return real_master(sources, pads, lang)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_root = root / "out"
            _seed_audio(out_root, lesson)
            try:
                with patch.object(build, "master_language_pads", tracking_master):
                    _build_lesson(source, out_root, _job_env(VF_PAD_JOBS="3"))
            finally:
                _release_build_logs()
            self.assertEqual(sorted(mastered), ["en", "zh"])

    def test_incremental_rebuild_skips_unpaid_work_in_both_modes(self) -> None:
        lesson = _tiny_lesson("PAR-INCR", beats=2)
        pad_encodes = {"n": 0}
        real_check = build.check_call

        def counting_check(args, timeout=180):
            if any(str(item).startswith("apad=") for item in args):
                pad_encodes["n"] += 1
            return real_check(args, timeout)

        for label, extra in (("serial", {}), ("parallel", {"VF_PAD_JOBS": "2", "VF_CELL_JOBS": "2"})):
            with self.subTest(mode=label):
                pad_encodes["n"] = 0
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp).resolve()
                    source = root / f"{lesson['id']}.yaml"
                    source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
                    out_root = root / "out"
                    for index, beat in enumerate(lesson["beats"]):
                        _write_tone(out_root / "lessons" / lesson["id"] / "audio" / "en" / f"{beat['id']}.mp3", 0.40 + 0.05 * index)
                    env = _job_env(**extra)
                    try:
                        with patch.dict(os.environ, env), patch.object(build, "check_call", counting_check):
                            with redirect_stdout(StringIO()):
                                build.build(
                                    source, out_root, "en",
                                    tts=False, wanted_cells=["en"], match_titles=True,
                                    progress_bar=False, write_pdfs=False,
                                )
                            first_pads = pad_encodes["n"]
                            self.assertGreaterEqual(first_pads, 1)
                            lesson_out = out_root / "lessons" / lesson["id"]
                            padded = lesson_out / "audio" / "padded" / "en" / "opening.wav"
                            clip = lesson_out / "clips" / "en" / "01_opening.mp4"
                            padded_bytes = padded.read_bytes()
                            clip_bytes = clip.read_bytes()
                            with redirect_stdout(StringIO()) as log:
                                build.build(
                                    source, out_root, "en",
                                    tts=False, wanted_cells=["en"], match_titles=True,
                                    progress_bar=False, write_pdfs=False,
                                )
                            self.assertEqual(pad_encodes["n"], first_pads)
                            self.assertEqual(padded.read_bytes(), padded_bytes)
                            self.assertEqual(clip.read_bytes(), clip_bytes)
                            self.assertIn("clip: reuse", log.getvalue())
                            self.assertFalse((lesson_out / "audio" / "zh").exists())
                    finally:
                        _release_build_logs()

    def test_parallel_cells_keep_frame_context_isolated(self) -> None:
        from slides.spec import LANDSCAPE_SPEC, PORTRAIT_SPEC, active_frame, use_frame

        seen: dict[str, tuple[int, int]] = {}
        barrier = threading.Barrier(2)

        def paint(name: str, spec) -> None:
            with use_frame(spec):
                barrier.wait(timeout=5)
                frame = active_frame()
                seen[name] = (int(frame.width), int(frame.height))

        with use_frame(LANDSCAPE_SPEC):
            threads = [
                threading.Thread(target=paint, args=("land", LANDSCAPE_SPEC)),
                threading.Thread(target=paint, args=("port", PORTRAIT_SPEC)),
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=5)
            self.assertEqual(seen["land"], (1920, 1080))
            self.assertEqual(seen["port"], (1080, 1920))
            self.assertEqual((active_frame().width, active_frame().height), (1920, 1080))


class AllBatchReportTests(unittest.TestCase):
    def tearDown(self) -> None:
        _release_build_logs()

    def _write_fixture(self, folder: Path, lesson: dict) -> Path:
        path = folder / f"{lesson['id']}.yaml"
        path.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
        return path

    def test_all_writes_both_lesson_reports_and_fails_the_batch(self) -> None:
        good = _tiny_lesson("PAR-ALL-OK", beats=1)
        bad = _tiny_lesson("PAR-ALL-BAD", beats=1)
        bad["beats"][0]["visual"] = "not_a_visual"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            fixtures = root / "fixtures"
            fixtures.mkdir()
            good_path = self._write_fixture(fixtures, good)
            bad_path = self._write_fixture(fixtures, bad)
            out_root = root / "out"
            _seed_audio(out_root, good)
            env = _job_env(VF_LESSON_JOBS="2", VF_PAD_JOBS="2", VF_CELL_JOBS="2")
            try:
                with patch.dict(os.environ, env), patch.object(
                    catalog, "iter_lesson_paths", return_value=[good_path, bad_path],
                ), patch.object(sys, "argv", [
                    "build.py", "--out", str(out_root), "--all", "--no-tts", "--match-titles",
                    "--no-progress-bar",
                ]), redirect_stdout(StringIO()) as log:
                    with self.assertRaises(SystemExit) as raised:
                        build.main()
                self.assertIn("failed", str(raised.exception).lower())
                self.assertIn("PAR-ALL-BAD.yaml", str(raised.exception))
                good_report = out_root / "lessons" / good["id"] / "build_report.json"
                bad_report = out_root / "reports" / "lessons" / f"{bad_path.stem}.json"
                self.assertTrue(good_report.is_file(), log.getvalue())
                self.assertTrue((out_root / "reports" / "lessons" / f"{good_path.stem}.json").is_file())
                self.assertTrue(bad_report.is_file(), log.getvalue())
                good_data = json.loads(good_report.read_text(encoding="utf-8"))
                bad_data = json.loads(bad_report.read_text(encoding="utf-8"))
                self.assertEqual(good_data["status"], "complete")
                self.assertEqual(bad_data["status"], "failed")
                self.assertTrue((out_root / "lessons" / good["id"] / "cells" / f"{good['id']}_en.mp4").is_file())
                batch_reports = list((out_root / "reports").glob("*.json"))
                self.assertEqual(len(batch_reports), 1)
                batch = json.loads(batch_reports[0].read_text(encoding="utf-8"))
                self.assertEqual(batch["status"], "failed")
                self.assertIn("PAR-ALL-BAD.yaml", batch["failed_sources"])
            finally:
                _release_build_logs()

    def test_all_serial_and_parallel_write_both_reports(self) -> None:
        first = _tiny_lesson("PAR-ALL-A", beats=1)
        second = _tiny_lesson("PAR-ALL-B", beats=1)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            fixtures = root / "fixtures"
            fixtures.mkdir()
            paths = [self._write_fixture(fixtures, first), self._write_fixture(fixtures, second)]
            for jobs in ("1", "2"):
                out_root = root / f"out-{jobs}"
                _seed_audio(out_root, first)
                _seed_audio(out_root, second)
                env = _job_env(VF_LESSON_JOBS=jobs, VF_PAD_JOBS=jobs, VF_CELL_JOBS=jobs)
                try:
                    with patch.dict(os.environ, env), patch.object(
                        catalog, "iter_lesson_paths", return_value=paths,
                    ), patch.object(sys, "argv", [
                        "build.py", "--out", str(out_root), "--all", "--no-tts", "--match-titles",
                        "--no-progress-bar",
                    ]), redirect_stdout(StringIO()):
                        build.main()
                    for lesson in (first, second):
                        report = out_root / "lessons" / lesson["id"] / "build_report.json"
                        sidecar = out_root / "reports" / "lessons" / f"{lesson['id']}.json"
                        self.assertTrue(report.is_file(), report)
                        self.assertTrue(sidecar.is_file(), sidecar)
                        data = json.loads(report.read_text(encoding="utf-8"))
                        self.assertEqual(data["status"], "complete")
                        self.assertTrue((out_root / "lessons" / lesson["id"] / "srt" / "en.srt").is_file())
                finally:
                    _release_build_logs()


class ContextVarAndCacheConcurrencyTests(unittest.TestCase):
    def test_caption_lines_for_isolated_across_threads_without_env_mutation(self) -> None:
        from mux import caption_line_count, caption_lines_env_value, caption_lines_for

        original_fn = caption_line_count
        env_before = os.environ.get("VF_CAPTION_LINES")
        barrier = threading.Barrier(2)
        seen: dict[str, tuple[int, str, str | None]] = {}
        errors: list[BaseException] = []

        def worker(name: str, count: int) -> None:
            try:
                with caption_lines_for({"caption_lines": count}):
                    barrier.wait(timeout=5)
                    seen[name] = (
                        caption_line_count(),
                        caption_lines_env_value(),
                        os.environ.get("VF_CAPTION_LINES"),
                    )
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        t1 = threading.Thread(target=worker, args=("one", 1))
        t2 = threading.Thread(target=worker, args=("three", 3))
        t1.start()
        t2.start()
        t1.join(timeout=5)
        t2.join(timeout=5)
        self.assertEqual(errors, [])
        self.assertEqual(seen["one"], (1, "1", env_before))
        self.assertEqual(seen["three"], (3, "3", env_before))
        self.assertIs(caption_line_count, original_fn)

    def test_typography_caches_thread_safe_under_contention(self) -> None:
        from slides import typography

        errors: list[BaseException] = []
        samples = [
            "Demand curves slope downward when prices rise.",
            "需求曲线在价格上升时向右下方倾斜 1,234。",
            "邊際收益等於邊際成本 MC = MR (2026)。",
            "Nash equilibrium (A, B) = (3, 3) with mixed strategies.",
        ]

        def worker(tid: int) -> None:
            try:
                for i in range(40):
                    text = samples[(tid + i) % len(samples)]
                    font = typography.font_for(text, 32 + (i % 4) * 4, bold=bool(i % 2))
                    typography.mixed_length(None, text, 32 + (i % 4) * 4, bold=bool(i % 2))
                    typography.wrap(None, text, font, 420)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)
        self.assertEqual(errors, [])

    def test_slide_pipeline_propagates_fit_warning_sink_per_thread(self) -> None:
        from slides import pipeline
        from slides.fit import _append_fit_warning, capture_landscape_fit_warnings

        barrier = threading.Barrier(2)
        results: dict[str, list[str]] = {}
        errors: list[BaseException] = []

        def fake_paint(job):
            label = job[0]["id"]
            _append_fit_warning(f"warn:{label}")
            return job[6], None

        def run_sink(name: str) -> None:
            try:
                with capture_landscape_fit_warnings() as warnings:
                    barrier.wait(timeout=5)
                    jobs = [
                        ({"id": f"{name}-{i}"}, {}, i, 2, "en", {}, Path(f"{name}-{i}.png"), None, None)
                        for i in range(1, 3)
                    ]
                    pipeline._paint_jobs(jobs, "paint")
                    results[name] = sorted(warnings)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        with (
            patch.dict(os.environ, {"VF_SLIDE_JOBS": "2"}),
            patch.object(pipeline, "_paint_one", side_effect=fake_paint),
            redirect_stdout(StringIO()),
        ):
            t1 = threading.Thread(target=run_sink, args=("alpha",))
            t2 = threading.Thread(target=run_sink, args=("beta",))
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)
        self.assertEqual(errors, [])
        self.assertEqual(results["alpha"], ["warn:alpha-1", "warn:alpha-2"])
        self.assertEqual(results["beta"], ["warn:beta-1", "warn:beta-2"])


class Batch3BuildWiringTests(unittest.TestCase):
    def test_assemble_dedups_word_times_and_passes_concat_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_root = root / "out"
            lesson = _tiny_lesson("BATCH3-DEDUP", beats=1)
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            _seed_audio(out_root, lesson)

            word_calls: list[str] = []
            real_load_word_times = build.load_word_times

            def spy_load_word_times(path: Path):
                word_calls.append(Path(path).name)
                return real_load_word_times(path)

            concat_keys: list[str | None] = []
            real_concat = build._default_concat_clips

            def spy_concat(clips: list[Path], out_path: Path, *, key: str | None = None) -> Path:
                concat_keys.append(key)
                return real_concat(clips, out_path, key=key)

            try:
                with (
                    patch.dict(os.environ, _job_env()),
                    patch.object(build, "load_word_times", side_effect=spy_load_word_times),
                    patch.object(build, "concat_clips", spy_concat),
                    patch.object(build, "_default_concat_clips", spy_concat),
                    redirect_stdout(StringIO()),
                ):
                    build.build(
                        source,
                        out_root,
                        "en",
                        tts=False,
                        wanted_cells=["en", "en+zh"],
                        match_titles=True,
                        progress_bar=False,
                        write_pdfs=False,
                    )
            finally:
                _release_build_logs()
            self.assertEqual(word_calls, ["opening.mp3"])
            self.assertTrue(concat_keys)
            self.assertTrue(all(isinstance(k, str) and len(k) > 0 for k in concat_keys))

    def test_strict_sidecars_error_records_diagnostics_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_root = root / "out"
            lesson = _tiny_lesson("BATCH3-STRICT", beats=1)
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")

            diag_calls = 0
            real_diag = build.record_lesson_build_diagnostics

            def spy_diag(*args, **kwargs) -> None:
                nonlocal diag_calls
                diag_calls += 1
                real_diag(*args, **kwargs)

            try:
                with (
                    patch.dict(os.environ, _job_env()),
                    patch.object(build, "verify_required_sidecars", side_effect=RuntimeError("missing sidecar")),
                    patch.object(build, "record_lesson_build_diagnostics", side_effect=spy_diag),
                    redirect_stdout(StringIO()),
                ):
                    with self.assertRaisesRegex(RuntimeError, "missing sidecar"):
                        build.build(
                            source,
                            out_root,
                            "en",
                            tts=False,
                            slides_only=True,
                            strict_sidecars=True,
                            wanted_cells=["en"],
                            match_titles=True,
                            progress_bar=False,
                            write_pdfs=False,
                        )
            finally:
                _release_build_logs()
            self.assertEqual(diag_calls, 1)


if __name__ == "__main__":
    unittest.main()
