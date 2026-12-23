"""Fit-check throughput: worker parity, warning order, and a small timing sample."""

from __future__ import annotations

import io
import os
import sys
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fit_check_pool import resolve_validate_jobs
from validate import fit_check_warnings, load_lesson, main as validate_main


ROOT = Path(__file__).resolve().parents[1]
FACTORY = Path(__file__).resolve().parent

# Representative mix: STAT overflow, ACC tables, LAE module cards, MathQuiz stills.
PARITY_LESSONS = (
    ROOT / "lessons" / "STAT" / "STAT-M01-T01-INTRO.yaml",
    ROOT / "lessons" / "ACC" / "ACC-01.yaml",
    ROOT / "lessons" / "LAE" / "LAE-M01-IN.yaml",
    ROOT / "lessons" / "LAE-W" / "LAE-W-T02-BAND.yaml",
    ROOT / "lessons" / "P2" / "P2-EVY-01.yaml",
)
API_LESSONS = PARITY_LESSONS + (
    ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml",
    ROOT / "lessons" / "P1" / "P1-EVY-01.yaml",
    ROOT / "lessons" / "P3" / "P3-NUM-01.yaml",
)


def _run_main(argv: list[str]) -> tuple[int, str]:
    stdout = io.StringIO()
    with redirect_stdout(stdout):
        code = validate_main(argv)
    return code, stdout.getvalue()


def _lesson_warnings(path: Path, *, portrait: bool = False) -> list[str]:
    lesson = load_lesson(path)
    if portrait:
        lesson = dict(lesson)
        lesson["format"] = "9:16"
    return fit_check_warnings(lesson)


class FitCheckJobDefaults(unittest.TestCase):
    def test_plain_batch_stays_sequential_by_default(self):
        env = {key: value for key, value in os.environ.items() if key != "VF_VALIDATE_JOBS"}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(resolve_validate_jobs(None, fit_check=False, file_count=12), 1)

    def test_windows_fit_check_defaults_to_one_worker(self):
        env = {key: value for key, value in os.environ.items() if key != "VF_VALIDATE_JOBS"}
        with patch.dict(os.environ, env, clear=True), patch("fit_check_pool.os.name", "nt"), patch(
            "paths.os.name", "nt",
        ), patch("os.cpu_count", return_value=8):
            self.assertEqual(resolve_validate_jobs(None, fit_check=True, file_count=12), 1)

    def test_explicit_jobs_and_env_override_defaults(self):
        with patch("os.cpu_count", return_value=8):
            self.assertEqual(resolve_validate_jobs(3, fit_check=True, file_count=12), 3)
            self.assertEqual(resolve_validate_jobs(1, fit_check=True, file_count=12), 1)
        env = {**os.environ, "VF_VALIDATE_JOBS": "2"}
        with patch.dict(os.environ, env, clear=True), patch("os.cpu_count", return_value=8):
            self.assertEqual(resolve_validate_jobs(None, fit_check=False, file_count=12), 2)
            self.assertEqual(resolve_validate_jobs(4, fit_check=True, file_count=12), 4)


class FitCheckParity(unittest.TestCase):
    def test_api_warnings_match_for_landscape_and_portrait(self):
        for path in API_LESSONS:
            with self.subTest(path=path.name, frame="16:9"):
                first = _lesson_warnings(path)
                second = _lesson_warnings(path)
                self.assertEqual(first, second)
            with self.subTest(path=path.name, frame="9:16"):
                first = _lesson_warnings(path, portrait=True)
                second = _lesson_warnings(path, portrait=True)
                self.assertEqual(first, second)

    def test_single_worker_and_multi_worker_cli_match(self):
        paths = [str(path) for path in PARITY_LESSONS]
        serial_code, serial_out = _run_main(["--fit-check", "--jobs", "1", *paths])
        parallel_code, parallel_out = _run_main(["--fit-check", "--jobs", "2", *paths])
        self.assertEqual(serial_code, parallel_code, serial_out + parallel_out)
        self.assertEqual(serial_out, parallel_out)

    def test_quiet_fit_check_and_strict_fit_match_across_jobs(self):
        paths = [str(path) for path in PARITY_LESSONS]
        for flags in (["--quiet", "--fit-check"], ["--quiet", "--fit-check", "--strict-fit"]):
            with self.subTest(flags=flags):
                serial_code, serial_out = _run_main([*flags, "--jobs", "1", *paths])
                parallel_code, parallel_out = _run_main([*flags, "--jobs", "2", *paths])
                self.assertEqual(serial_code, parallel_code, serial_out + parallel_out)
                self.assertEqual(serial_out, parallel_out)

    def test_warning_order_follows_input_path_order(self):
        paths = [str(path) for path in PARITY_LESSONS]
        _code, out = _run_main(["--fit-check", "--jobs", "2", *paths])
        positions = []
        for path in PARITY_LESSONS:
            lesson_id = load_lesson(path)["id"]
            marker = f"OK {lesson_id} "
            self.assertIn(marker, out)
            positions.append(out.index(marker))
        self.assertEqual(positions, sorted(positions))


class FitCheckTimingSample(unittest.TestCase):
    def test_multi_lesson_subset_reports_elapsed_time(self):
        paths = [str(path) for path in PARITY_LESSONS]
        started = time.perf_counter()
        serial_code, serial_out = _run_main(["--quiet", "--fit-check", "--jobs", "1", *paths])
        serial_s = time.perf_counter() - started
        started = time.perf_counter()
        parallel_code, parallel_out = _run_main(["--quiet", "--fit-check", "--jobs", "2", *paths])
        parallel_s = time.perf_counter() - started
        self.assertEqual(serial_code, parallel_code, serial_out + parallel_out)
        self.assertEqual(serial_out, parallel_out)
        # Timing is recorded for the PR notes; CI machines vary, so parity is the gate.
        print(
            f"fit-check timing sample: jobs=1 {serial_s:.3f}s, jobs=2 {parallel_s:.3f}s, "
            f"lessons={len(paths)}"
        )


if __name__ == "__main__":
    unittest.main()
