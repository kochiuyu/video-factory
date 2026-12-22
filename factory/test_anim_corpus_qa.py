"""Corpus regression for offline animated layout QA.

These tests sweep every animated lesson for 16:9 and 9:16 caption-safe
bounds. Importing this module does not import Manim.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
import time
import unittest
from pathlib import Path

FACTORY = Path(__file__).resolve().parent
ROOT = FACTORY.parent
if str(FACTORY) not in sys.path:
    sys.path.insert(0, str(FACTORY))

from anim.layout_qa import (  # noqa: E402
    DEFAULT_FRAMES,
    DEFAULT_LANGS,
    LANDSCAPE_FRAME,
    PORTRAIT_FRAME,
    animated_lesson_paths,
    corpus_inventory,
    covered_scenes,
    estimate_scene_extent,
    frame_geometry,
    probe_paths,
)
from scene_manifest import SCENE_NAMES  # noqa: E402
from scene_registry import scene_spec  # noqa: E402


class AnimCorpusLayoutQaTest(unittest.TestCase):
    def test_probe_covers_every_registered_scene(self):
        covered = covered_scenes()
        self.assertEqual(covered, frozenset(SCENE_NAMES))
        dummy = {
            "scene": "lesson_hook",
            "labels": {"title": "Look"},
        }
        for scene in SCENE_NAMES:
            spec = dict(dummy)
            spec["scene"] = scene
            spec["labels"] = {"title": "Look", "cues": ["a", "b", "c"]}
            for frame in DEFAULT_FRAMES:
                width, height = estimate_scene_extent(spec, frame)
                self.assertGreater(width, 0.2, (scene, frame))
                self.assertGreater(height, 0.2, (scene, frame))
                box = frame_geometry(frame)
                scale = 1.0
                if width > box["safe_width"] > 0:
                    scale = min(scale, box["safe_width"] / width)
                if height > box["safe_height"] > 0:
                    scale = min(scale, box["safe_height"] / height)
                self.assertGreaterEqual(
                    scale,
                    0.55,
                    f"{scene} {frame} estimate {width:.2f}x{height:.2f} scale {scale:.2f}",
                )

    def test_portrait_shape_rows_stack_instead_of_shrinking(self):
        cases = (
            {
                "visual": "animated",
                "scene": "flat_shape",
                "part": "row",
                "items": ["pentagon", "hexagon", "circle"],
                "s1_en": "Five sides.",
                "s2_en": "Six sides.",
                "s3_en": "A circle.",
            },
            {
                "visual": "animated",
                "scene": "solid_shape",
                "part": "pair",
                "items": ["prism", "cylinder"],
                "s1_en": "A prism.",
                "s2_en": "A cylinder.",
                "s3_en": "Two solids.",
            },
            {
                "visual": "animated",
                "scene": "object_place",
                "layout": "row",
                "items": ["ball", "book", "cup"],
                "focus": 0,
                "s1_en": "Three things.",
                "s2_en": "The ball.",
                "s3_en": "On the left.",
            },
        )
        land = frame_geometry(LANDSCAPE_FRAME)
        port = frame_geometry(PORTRAIT_FRAME)
        for beat in cases:
            spec = scene_spec(beat, "en")
            land_w, land_h = estimate_scene_extent(spec, LANDSCAPE_FRAME)
            port_w, port_h = estimate_scene_extent(spec, PORTRAIT_FRAME)
            self.assertLessEqual(land_w, land["safe_width"] + 0.2, beat["scene"])
            self.assertLessEqual(port_w, port["safe_width"] + 0.2, beat["scene"])
            self.assertGreater(land_w, port_w, beat["scene"])
            self.assertGreater(port_h, land_h, beat["scene"])

    def test_all_animated_lessons_pass_offline_layout_qa(self):
        started = time.perf_counter()
        paths = animated_lesson_paths(ROOT / "lessons")
        inventory = corpus_inventory(ROOT / "lessons")
        self.assertGreaterEqual(inventory["lessons"], 152)
        self.assertGreaterEqual(inventory["beats"], 781)
        self.assertGreaterEqual(len(inventory["scenes"]), 34)
        self.assertEqual(len(paths), inventory["lessons"])
        animated, problems = probe_paths(
            paths,
            frames=DEFAULT_FRAMES,
            langs=DEFAULT_LANGS,
        )
        elapsed = time.perf_counter() - started
        self.assertEqual(animated, inventory["lessons"])
        self.assertEqual(problems, [], "\n".join(problems[:12]))
        self.assertLess(elapsed, 60.0, f"corpus probe took {elapsed:.1f}s")

    def test_cli_all_without_manim(self):
        script = textwrap.dedent(
            """
            import sys
            from pathlib import Path
            root = Path(sys.argv[1])
            sys.path.insert(0, str(root))
            sys.path.insert(0, str(root / "factory"))
            from factory.anim.layout_qa import main
            code = main(["--all", "--quiet"])
            if code != 0:
                raise SystemExit("layout_qa --all failed")
            if "manim" in sys.modules:
                raise SystemExit("corpus layout QA imported Manim")
            """
        )
        proc = subprocess.run(
            [sys.executable, "-c", script, str(ROOT)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)
        self.assertIn("animated lessons, 0 layout QA violations", proc.stdout)
        missing = subprocess.run(
            [sys.executable, "-m", "factory.anim.layout_qa"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(missing.returncode, 0)


if __name__ == "__main__":
    unittest.main()
