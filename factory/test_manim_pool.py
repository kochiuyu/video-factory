"""Bounded Manim silent-movie pool. These tests do not import Manim."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

FACTORY = Path(__file__).resolve().parent
if str(FACTORY) not in sys.path:
    sys.path.insert(0, str(FACTORY))
_MOD = __name__ if __name__ != "__main__" else "test_manim_pool"
RENDERER = f"{_MOD}:fake_silent_render"
FAIL_RENDERER = f"{_MOD}:fake_silent_render_fail"
SHORT_RENDERER = f"{_MOD}:fake_silent_render_short"
SLOW_RENDERER = f"{_MOD}:fake_silent_render_slow"


def fake_silent_render(beat, spec, durs, marks, frame, fps, dest, media_dir=None) -> None:
    """Write a dummy movie and record the isolated media dir for this process."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = f"silent:{beat.get('id')}:{spec.get('scene')}:{media_dir}:{os.getpid()}".encode()
    dest.write_bytes(payload + b"\0" * max(0, 300 - len(payload)))
    record_dir = beat.get("record_dir")
    if record_dir:
        Path(record_dir).mkdir(parents=True, exist_ok=True)
        marker = Path(record_dir) / f"{beat.get('id')}-{os.getpid()}-{Path(media_dir).name}.txt"
        marker.write_text(
            f"{media_dir}\n{os.getpid()}\n{dest}\n",
            encoding="utf-8",
        )


def fake_silent_render_slow(beat, spec, durs, marks, frame, fps, dest, media_dir=None) -> None:
    time.sleep(0.15)
    fake_silent_render(beat, spec, durs, marks, frame, fps, dest, media_dir=media_dir)


def fake_silent_render_fail(beat, spec, durs, marks, frame, fps, dest, media_dir=None) -> None:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(b"partial-bytes-that-must-not-land-in-cache" + b"x" * 300)
    raise RuntimeError(f"forced silent render failure for {beat.get('id')}")


def fake_silent_render_short(beat, spec, durs, marks, frame, fps, dest, media_dir=None) -> None:
    Path(dest).write_bytes(b"tiny")


def _job(root: Path, beat_id: str, key: str, *, record_dir: Path | None = None) -> dict:
    dest = root / "anim" / "en" / f"{beat_id}-{key}.mp4"
    beat = {"id": beat_id, "scene": "ten_and_ones"}
    if record_dir is not None:
        beat["record_dir"] = str(record_dir)
    return {
        "beat": beat,
        "spec": {"scene": "ten_and_ones", "count": 13, "lang": "en"},
        "durs": [0.4, 0.4, 0.4],
        "marks": [],
        "frame": (320, 180),
        "fps": 10,
        "dest": dest,
        "key": key,
    }


def _leftovers(root: Path) -> list[Path]:
    hits = []
    for path in root.rglob("*"):
        name = path.name
        if name.endswith(".partial") or name.endswith(".copy") or name.startswith(".vf-manim-"):
            hits.append(path)
        if path.is_dir() and name.startswith("vf-manim-"):
            hits.append(path)
    return hits


class ManimWorkersTest(unittest.TestCase):
    def _cleared(self) -> dict[str, str]:
        return {key: value for key, value in os.environ.items() if key != "VF_MANIM_JOBS"}

    def test_windows_defaults_to_one_worker(self) -> None:
        from anim.pool import manim_workers

        with patch.dict(os.environ, self._cleared(), clear=True), patch(
            "anim.pool.os.name", "nt",
        ), patch("anim.pool.os.cpu_count", return_value=8):
            self.assertEqual(manim_workers(), 1)

    def test_posix_defaults_to_two_workers(self) -> None:
        from anim.pool import manim_workers

        with patch.dict(os.environ, self._cleared(), clear=True), patch(
            "anim.pool.os.name", "posix",
        ), patch("anim.pool.os.cpu_count", return_value=8):
            self.assertEqual(manim_workers(), 2)

    def test_env_override_is_honored_and_capped(self) -> None:
        from anim.pool import MANIM_JOBS_CAP, manim_workers

        with patch.dict(os.environ, {**self._cleared(), "VF_MANIM_JOBS": "3"}, clear=True), patch(
            "anim.pool.os.name", "nt",
        ), patch("anim.pool.os.cpu_count", return_value=8):
            self.assertEqual(manim_workers(), 3)
        with patch.dict(os.environ, {**self._cleared(), "VF_MANIM_JOBS": "99"}, clear=True), patch(
            "anim.pool.os.name", "posix",
        ), patch("anim.pool.os.cpu_count", return_value=16):
            self.assertEqual(manim_workers(), MANIM_JOBS_CAP)
        with patch.dict(os.environ, {**self._cleared(), "VF_MANIM_JOBS": "3"}, clear=True), patch(
            "anim.pool.os.name", "posix",
        ), patch("anim.pool.os.cpu_count", return_value=2):
            self.assertEqual(manim_workers(), 2)

    def test_invalid_or_nonpositive_env_falls_back_safely(self) -> None:
        from anim.pool import manim_workers

        with patch.dict(os.environ, {**self._cleared(), "VF_MANIM_JOBS": "nope"}, clear=True), patch(
            "anim.pool.os.name", "posix",
        ), patch("anim.pool.os.cpu_count", return_value=8):
            self.assertEqual(manim_workers(), 2)
        with patch.dict(os.environ, {**self._cleared(), "VF_MANIM_JOBS": "0"}, clear=True), patch(
            "anim.pool.os.name", "posix",
        ), patch("anim.pool.os.cpu_count", return_value=8):
            self.assertEqual(manim_workers(), 1)
        with patch.dict(os.environ, {**self._cleared(), "VF_MANIM_JOBS": "  "}, clear=True), patch(
            "anim.pool.os.name", "nt",
        ), patch("anim.pool.os.cpu_count", return_value=8):
            self.assertEqual(manim_workers(), 1)


class SilentMoviePoolTest(unittest.TestCase):
    def test_import_does_not_load_manim(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import anim.pool; import anim; "
                "raise SystemExit(0 if 'manim' not in sys.modules else 1)",
            ],
            cwd=FACTORY,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_batch_dedupes_cache_keys_and_places_movies_atomically(self) -> None:
        from anim.pool import render_silent_movies_batch

        with tempfile.TemporaryDirectory(prefix="vf-manim-pool-") as tmp:
            root = Path(tmp)
            records = root / "records"
            shared = _job(root, "thirteen", "same-key", record_dir=records)
            twin = dict(shared)
            twin["dest"] = root / "anim" / "zh" / "thirteen-same-key.mp4"
            twin["beat"] = dict(shared["beat"])
            other = _job(root, "hook", "other-key", record_dir=records)
            dests = render_silent_movies_batch(
                [shared, twin, other],
                workers=2,
                renderer=RENDERER,
            )
            self.assertEqual(dests, [shared["dest"], twin["dest"], other["dest"]])
            self.assertTrue(shared["dest"].is_file())
            self.assertEqual(shared["dest"].read_bytes(), twin["dest"].read_bytes())
            self.assertNotEqual(shared["dest"].read_bytes(), other["dest"].read_bytes())
            rendered = sorted(path.name.split("-")[0] for path in records.glob("*.txt"))
            self.assertEqual(rendered, ["hook", "thirteen"])
            self.assertEqual(_leftovers(root), [])
            self.assertGreaterEqual(shared["dest"].stat().st_size, 256)

    def test_process_pool_uses_isolated_media_dirs(self) -> None:
        from anim.pool import render_silent_movies_batch

        with tempfile.TemporaryDirectory(prefix="vf-manim-iso-") as tmp:
            root = Path(tmp)
            records = root / "records"
            jobs = [
                _job(root, "alpha", "key-a", record_dir=records),
                _job(root, "beta", "key-b", record_dir=records),
            ]
            render_silent_movies_batch(jobs, workers=2, renderer=SLOW_RENDERER)
            markers = list(records.glob("*.txt"))
            self.assertEqual(len(markers), 2)
            media_dirs = []
            pids = []
            for marker in markers:
                media, pid, _dest = marker.read_text(encoding="utf-8").splitlines()
                media_dirs.append(media)
                pids.append(pid)
                self.assertIn("vf-manim-", Path(media).name)
                self.assertFalse(Path(media).exists(), media)
            self.assertEqual(len(set(media_dirs)), 2)
            self.assertEqual(_leftovers(root), [])

    def test_failure_propagates_and_leaves_no_corrupt_cache(self) -> None:
        from anim.pool import render_silent_movies_batch

        with tempfile.TemporaryDirectory(prefix="vf-manim-fail-") as tmp:
            root = Path(tmp)
            job = _job(root, "thirteen", "fail-key")
            other = _job(root, "hook", "ok-key")
            with self.assertRaises(RuntimeError) as caught:
                render_silent_movies_batch(
                    [job, other],
                    workers=2,
                    renderer=FAIL_RENDERER,
                )
            self.assertIn("forced silent render failure", str(caught.exception))
            self.assertFalse(job["dest"].exists())
            self.assertFalse(other["dest"].exists())
            self.assertEqual(_leftovers(root), [])

    def test_short_movie_is_rejected_without_writing_cache(self) -> None:
        from anim.pool import render_silent_movies_batch

        with tempfile.TemporaryDirectory(prefix="vf-manim-short-") as tmp:
            root = Path(tmp)
            job = _job(root, "thirteen", "short-key")
            with self.assertRaises(RuntimeError) as caught:
                render_silent_movies_batch([job], workers=1, renderer=SHORT_RENDERER)
            self.assertIn("Manim did not write a movie for thirteen", str(caught.exception))
            self.assertFalse(job["dest"].exists())
            self.assertEqual(_leftovers(root), [])

    def test_readable_cache_is_reused_without_rendering(self) -> None:
        from anim.pool import render_silent_movies_batch
        from ff import check_call

        with tempfile.TemporaryDirectory(prefix="vf-manim-reuse-") as tmp:
            root = Path(tmp)
            job = _job(root, "thirteen", "reuse-key")
            job["dest"].parent.mkdir(parents=True, exist_ok=True)
            check_call(
                [
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=black:s=320x180:d=0.4",
                    "-pix_fmt",
                    "yuv420p",
                    str(job["dest"]),
                ],
                timeout=60,
            )
            before = job["dest"].read_bytes()
            twin = dict(job)
            twin["dest"] = root / "anim" / "zh" / "thirteen-reuse-key.mp4"
            dests = render_silent_movies_batch(
                [job, twin],
                workers=2,
                renderer=FAIL_RENDERER,
            )
            self.assertEqual(dests[0], job["dest"])
            self.assertEqual(job["dest"].read_bytes(), before)
            self.assertEqual(twin["dest"].read_bytes(), before)

    def test_empty_batch_returns_empty_list(self) -> None:
        from anim.pool import render_silent_movies_batch

        self.assertEqual(render_silent_movies_batch([]), [])

    def test_missing_job_fields_raise(self) -> None:
        from anim.pool import render_silent_movies_batch

        with self.assertRaises(ValueError):
            render_silent_movies_batch([{"beat": {"id": "x"}}])

    def test_single_clip_render_animated_clip_still_uses_render_silent(self) -> None:
        from anim.runner import render_animated_clip
        from ff import check_call

        beat = {
            "id": "thirteen",
            "visual": "animated",
            "scene": "ten_and_ones",
            "count": 13,
        }

        def fake_render(_beat, _spec, _durs, _marks, frame_px, _fps, dest, media_dir=None):
            dest = Path(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            check_call(
                [
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c=black:s={frame_px[0]}x{frame_px[1]}:d=0.4",
                    "-pix_fmt",
                    "yuv420p",
                    str(dest),
                ],
                timeout=60,
            )

        with tempfile.TemporaryDirectory(prefix="vf-manim-clip-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            dest = root / "clip.mp4"
            cache = root / "anim"
            check_call(
                [
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=48000:cl=stereo",
                    "-t",
                    "0.4",
                    "-c:a",
                    "pcm_s16le",
                    str(audio),
                ],
                timeout=60,
            )
            pages = ["Thirteen counters."]
            holds = [0.4]
            with (
                patch("anim.runner.require_manim"),
                patch("anim.runner._manim_version", return_value="0.0-test"),
                patch("anim.runner._render_silent", side_effect=fake_render) as render,
            ):
                render_animated_clip(
                    beat,
                    {},
                    label_lang_code="en",
                    holds=holds,
                    still_idx=[0],
                    pages=pages,
                    audio=audio,
                    dest=dest,
                    cache_dir=cache,
                    captions=False,
                    progress_bar=False,
                    frame=(320, 180),
                    fps=10,
                )
            self.assertEqual(render.call_count, 1)
            self.assertTrue(dest.is_file())


if __name__ == "__main__":
    unittest.main()
