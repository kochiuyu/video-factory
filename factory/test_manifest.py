"""Deterministic content-addressed build manifests and corpus diffs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cache import file_fingerprint, file_sha256
from factory.manifest import (
    SCHEMA_VERSION,
    build_lesson_manifest,
    canonical_dumps,
    classify_artifact,
    diff_manifest_maps,
    load_manifest_source,
    posix_relpath,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
LESSON_ID = "STAT-M01-T02-MEAN"


def _write(path: Path, payload: bytes | str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_bytes(payload)
    return path


def _synthetic_lesson(root: Path, lesson_id: str = LESSON_ID) -> tuple[Path, Path]:
    lesson_dir = root / "lessons" / lesson_id
    yaml_path = root / "src" / f"{lesson_id}.yaml"
    _write(yaml_path, f"id: {lesson_id}\ntitle_en: Mean\nbeats: []\n")
    _write(lesson_dir / "slides" / "en" / "01_hook.png", b"slide-en-hook")
    _write(lesson_dir / "slides" / "zh" / "01_hook.png", b"slide-zh-hook")
    _write(lesson_dir / "audio" / "en" / "hook.mp3", b"speech-en-hook")
    _write(
        lesson_dir / "audio" / "en" / "hook.mp3.words.json",
        json.dumps({"words": [{"w": "mean", "start": 0.0, "end": 0.4}]}, sort_keys=True)
        + "\n",
    )
    _write(lesson_dir / "audio" / "padded" / "en" / "hook.wav", b"padded-en-hook-wav")
    _write(
        lesson_dir / "audio" / "padded" / "en" / "hook.wav.src",
        json.dumps(
            {
                "loudness_enabled": True,
                "loudness_gain_db": -1.25,
                "loudness_limited": False,
                "loudness_skipped": False,
                "loudness_version": 1,
                "seconds": 4.0,
                "sha256": "abc",
                "size": 12,
                "target_lufs": -16.0,
                "true_peak_dbtp": -1.5,
            },
            sort_keys=True,
        )
        + "\n",
    )
    _write(lesson_dir / "audio" / "en.wav", b"concat-en-wav")
    _write(lesson_dir / "clips" / "en" / "01_hook.mp4", b"clip-en-hook")
    _write(lesson_dir / "cells" / f"{lesson_id}_en.mp4", b"cell-en-mp4")
    _write(lesson_dir / "srt" / "en.srt", "1\n00:00:00,000 --> 00:00:01,000\nMean\n")
    _write(lesson_dir / "pdf" / f"{lesson_id}_en_slides.pdf", b"%PDF-synthetic")
    _write(lesson_dir / "covers" / f"{lesson_id}_en.png", b"cover-en")
    _write(lesson_dir / "captions" / "en" / "01_hook_01.png", b"caption-stamp")
    _write(lesson_dir / "slides" / "en" / "01_hook.png.stamp", "ignore-me\n")
    _write(lesson_dir / "build.log", "ephemeral log\n")
    return lesson_dir, yaml_path


def _run_cli(args: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "factory.manifest", *args],
        cwd=str(cwd or REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class ManifestBuildTests(unittest.TestCase):
    def test_build_records_schema_yaml_engine_and_artifact_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lesson_dir, yaml_path = _synthetic_lesson(Path(tmp))
            manifest = build_lesson_manifest(lesson_dir, yaml_path=yaml_path)
            self.assertEqual(manifest["schema_version"], SCHEMA_VERSION)
            self.assertEqual(manifest["kind"], "lesson")
            self.assertEqual(manifest["lesson_id"], LESSON_ID)
            yaml_fp = file_fingerprint(yaml_path)
            self.assertEqual(manifest["yaml"]["path"], yaml_path.name)
            self.assertEqual(manifest["yaml"]["sha256"], yaml_fp["sha256"])
            self.assertEqual(manifest["yaml"]["sha256"], file_sha256(yaml_path))
            self.assertEqual(manifest["yaml"]["size"], yaml_fp["size"])
            self.assertNotIn("mtime_ns", manifest["yaml"])
            self.assertTrue(manifest["engine"]["layout_version"])
            self.assertTrue(manifest["engine"]["digest"])
            self.assertTrue(manifest["engine"]["drawing_digest"])
            kinds = {item["kind"] for item in manifest["artifacts"]}
            self.assertEqual(
                kinds,
                {"slide", "audio", "sidecar", "clip", "video", "caption", "pdf", "cover"},
            )
            by_path = {item["path"]: item for item in manifest["artifacts"]}
            slide = by_path["slides/en/01_hook.png"]
            slide_path = lesson_dir / "slides" / "en" / "01_hook.png"
            self.assertEqual(slide["sha256"], file_sha256(slide_path))
            self.assertEqual(slide["size"], slide_path.stat().st_size)
            self.assertIn("audio/padded/en/hook.wav", by_path)
            self.assertIn("audio/en/hook.mp3.words.json", by_path)
            self.assertIn("cells/STAT-M01-T02-MEAN_en.mp4", by_path)
            self.assertNotIn("slides/en/01_hook.png.stamp", by_path)
            self.assertNotIn("build.log", by_path)
            loudness = manifest["loudness"]["audio/padded/en/hook.wav.src"]
            self.assertEqual(loudness["loudness_gain_db"], -1.25)
            self.assertEqual(loudness["target_lufs"], -16.0)
            self.assertEqual(len(manifest["content_digest"]), 64)
            for item in manifest["artifacts"]:
                self.assertNotIn("\\", item["path"])
                self.assertFalse(Path(item["path"]).is_absolute())

    def test_repeated_builds_are_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lesson_dir, yaml_path = _synthetic_lesson(Path(tmp))
            first = canonical_dumps(build_lesson_manifest(lesson_dir, yaml_path=yaml_path))
            second = canonical_dumps(build_lesson_manifest(lesson_dir, yaml_path=yaml_path))
            self.assertEqual(first, second)
            parsed = json.loads(first)
            self.assertEqual(list(parsed), sorted(parsed))
            paths = [item["path"] for item in parsed["artifacts"]]
            self.assertEqual(paths, sorted(paths))

    def test_posix_paths_ignore_separator_style(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "slides" / "en" / "01_hook.png"
            _write(nested, b"png")
            self.assertEqual(posix_relpath(nested, root), "slides/en/01_hook.png")
            mixed = "slides\\en\\01_hook.png"
            self.assertEqual(classify_artifact(mixed), "slide")
            self.assertEqual(classify_artifact("audio/en/hook.mp3.words.json"), "sidecar")
            self.assertEqual(classify_artifact("srt/en.srt"), "caption")
            self.assertIsNone(classify_artifact("preview/en/01.png"))

    def test_mtime_does_not_change_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lesson_dir, yaml_path = _synthetic_lesson(Path(tmp))
            before = build_lesson_manifest(lesson_dir, yaml_path=yaml_path)
            slide = lesson_dir / "slides" / "en" / "01_hook.png"
            os.utime(slide, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
            after = build_lesson_manifest(lesson_dir, yaml_path=yaml_path)
            self.assertEqual(before["content_digest"], after["content_digest"])
            self.assertEqual(canonical_dumps(before), canonical_dumps(after))


class ManifestDiffTests(unittest.TestCase):
    def test_identical_manifests_have_zero_diff_and_exit_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson_dir, yaml_path = _synthetic_lesson(root)
            left = root / "left.json"
            right = root / "right.json"
            built = _run_cli(["build", str(lesson_dir), "--yaml", str(yaml_path), "-o", str(left)])
            self.assertEqual(built.returncode, 0, built.stderr)
            built_again = _run_cli(
                ["build", str(lesson_dir), "--yaml", str(yaml_path), "-o", str(right)]
            )
            self.assertEqual(built_again.returncode, 0, built_again.stderr)
            diffed = _run_cli(["diff", str(left), str(right), "--fail-on-diff"])
            self.assertEqual(diffed.returncode, 0, diffed.stderr + diffed.stdout)
            self.assertIn("identical", diffed.stdout)
            self.assertIn("reasons: (none)", diffed.stdout)
            payload = json.loads(
                _run_cli(["diff", str(left), str(right), "--json"]).stdout
            )
            self.assertTrue(payload["identical"])
            self.assertEqual(payload["reasons"], [])
            self.assertEqual(payload["lessons"]["unchanged"], [LESSON_ID])

    def test_changed_yaml_slide_audio_caption_video_sidecar_are_categorized(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson_dir, yaml_path = _synthetic_lesson(root)
            baseline = root / "baseline.json"
            self.assertEqual(
                _run_cli(
                    ["build", str(lesson_dir), "--yaml", str(yaml_path), "-o", str(baseline)]
                ).returncode,
                0,
            )

            cases = [
                ("yaml", yaml_path, "id: CHANGED\n", "yaml_changed"),
                ("slide", lesson_dir / "slides" / "en" / "01_hook.png", b"slide-changed", "slide_changed"),
                ("audio", lesson_dir / "audio" / "padded" / "en" / "hook.wav", b"wav-changed", "audio_changed"),
                ("caption", lesson_dir / "srt" / "en.srt", "1\n00:00:00,000 --> 00:00:02,000\nChanged\n", "caption_changed"),
                ("video", lesson_dir / "cells" / f"{LESSON_ID}_en.mp4", b"cell-changed", "video_changed"),
                (
                    "sidecar",
                    lesson_dir / "audio" / "en" / "hook.mp3.words.json",
                    json.dumps({"words": [{"w": "mean", "start": 0.1, "end": 0.5}]}) + "\n",
                    "sidecar_changed",
                ),
            ]
            for label, path, payload, reason in cases:
                original = path.read_bytes()
                _write(path, payload)
                current = root / f"{label}.json"
                built = _run_cli(
                    ["build", str(lesson_dir), "--yaml", str(yaml_path), "-o", str(current)]
                )
                self.assertEqual(built.returncode, 0, built.stderr)
                human = _run_cli(["diff", str(baseline), str(current)])
                self.assertEqual(human.returncode, 0, human.stderr)
                self.assertIn("differs", human.stdout)
                self.assertIn(reason, human.stdout)
                machine = _run_cli(["diff", str(baseline), str(current), "--json", "--fail-on-diff"])
                self.assertEqual(machine.returncode, 1, machine.stdout)
                report = json.loads(machine.stdout)
                self.assertFalse(report["identical"])
                self.assertIn(reason, report["reasons"])
                self.assertEqual(report["lessons"]["changed"], [LESSON_ID])
                path.write_bytes(original)

    def test_cli_build_stdout_is_canonical_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lesson_dir, yaml_path = _synthetic_lesson(Path(tmp))
            result = _run_cli(["build", str(lesson_dir), "--yaml", str(yaml_path)])
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(result.stdout, canonical_dumps(payload))
            self.assertEqual(payload["lesson_id"], LESSON_ID)


class CorpusDiffTests(unittest.TestCase):
    def test_directory_corpus_diff_reports_added_removed_changed_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            left_root = root / "left"
            right_root = root / "right"
            unchanged_id = "LESSON-UNCHANGED"
            changed_id = "LESSON-CHANGED"
            removed_id = "LESSON-REMOVED"
            added_id = "LESSON-ADDED"

            left_unchanged, left_unchanged_yaml = _synthetic_lesson(left_root, unchanged_id)
            right_unchanged, right_unchanged_yaml = _synthetic_lesson(right_root, unchanged_id)
            left_changed, left_changed_yaml = _synthetic_lesson(left_root, changed_id)
            right_changed, right_changed_yaml = _synthetic_lesson(right_root, changed_id)
            _synthetic_lesson(left_root, removed_id)
            _synthetic_lesson(right_root, added_id)
            _write(right_changed / "slides" / "en" / "01_hook.png", b"changed-slide")
            self.assertEqual(left_unchanged_yaml.read_bytes(), right_unchanged_yaml.read_bytes())
            self.assertEqual(left_changed_yaml.read_bytes(), right_changed_yaml.read_bytes())
            self.assertTrue(left_unchanged.is_dir() and right_unchanged.is_dir())
            self.assertTrue(left_changed.is_dir())

            left_manifests = root / "left-manifests"
            right_manifests = root / "right-manifests"
            left_build = _run_cli(
                [
                    "build",
                    str(left_root / "lessons"),
                    "--lessons-root",
                    str(left_root / "src"),
                    "--out-dir",
                    str(left_manifests),
                ]
            )
            right_build = _run_cli(
                [
                    "build",
                    str(right_root / "lessons"),
                    "--lessons-root",
                    str(right_root / "src"),
                    "--out-dir",
                    str(right_manifests),
                ]
            )
            self.assertEqual(left_build.returncode, 0, left_build.stderr)
            self.assertEqual(right_build.returncode, 0, right_build.stderr)
            self.assertTrue((left_manifests / f"{unchanged_id}.json").is_file())

            human = _run_cli(["diff", str(left_manifests), str(right_manifests)])
            self.assertEqual(human.returncode, 0, human.stderr)
            self.assertIn("added=1", human.stdout)
            self.assertIn("removed=1", human.stdout)
            self.assertIn("changed=1", human.stdout)
            self.assertIn("unchanged=1", human.stdout)
            self.assertIn(f"+ {added_id}", human.stdout)
            self.assertIn(f"- {removed_id}", human.stdout)
            self.assertIn(f"~ {changed_id}", human.stdout)
            self.assertIn("slide_changed", human.stdout)
            self.assertIn(f"= {unchanged_id}", human.stdout)

            machine = _run_cli(
                ["diff", str(left_manifests), str(right_manifests), "--json", "--fail-on-diff"]
            )
            self.assertEqual(machine.returncode, 1)
            report = json.loads(machine.stdout)
            self.assertEqual(report["lessons"]["added"], [added_id])
            self.assertEqual(report["lessons"]["removed"], [removed_id])
            self.assertEqual(report["lessons"]["changed"], [changed_id])
            self.assertEqual(report["lessons"]["unchanged"], [unchanged_id])
            self.assertIn("slide_changed", report["reasons"])
            self.assertIn("lesson_added", report["reasons"])
            self.assertIn("lesson_removed", report["reasons"])

            tree_diff = diff_manifest_maps(
                load_manifest_source(left_root / "lessons", lessons_root=left_root / "src"),
                load_manifest_source(right_root / "lessons", lessons_root=right_root / "src"),
            )
            self.assertEqual(tree_diff["lessons"], report["lessons"])


if __name__ == "__main__":
    unittest.main()
