"""Drawing-digest coverage and the offline animated layout probe.

These tests do not import Manim. File handles are closed before temp paths
are removed, so the same cases run on Ubuntu and Windows.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from anim.cache import drawing_digest, drawing_source_rels
from anim.layout_qa import (
    LANDSCAPE_FRAME,
    PORTRAIT_FRAME,
    frame_geometry,
    probe_lesson,
    probe_lesson_path,
)
from validate import load_lesson

FACTORY = Path(__file__).resolve().parent
ROOT = FACTORY.parent


P1_NUM_01 = ROOT / "lessons" / "P1" / "P1-NUM-01.yaml"
P3_NUM_01 = ROOT / "lessons" / "P3" / "P3-NUM-01.yaml"
DRAW_HELPERS = (
    "everyday_draw.py",
    "pictogram_draw.py",
    "quad_draw.py",
    "compass_draw.py",
    "shape_draw.py",
    "angle_draw.py",
    "faces_draw.py",
    "perp_draw.py",
)


def _write_tree(root: Path) -> None:
    (root / "anim").mkdir()
    (root / "scene_registry").mkdir()
    (root / "anim" / "cache.py").write_text("CACHE = 1\n", encoding="utf-8")
    (root / "anim" / "scenes_shapes.py").write_text("SHAPE = 1\n", encoding="utf-8")
    (root / "scene_registry" / "__init__.py").write_text("REG = 1\n", encoding="utf-8")
    (root / "scene_registry" / "scenes_shapes.py").write_text("LINE = 1\n", encoding="utf-8")
    (root / "scene_manifest.py").write_text("NAMES = ()\n", encoding="utf-8")
    (root / "everyday_draw.py").write_text("DRAW = 1\n", encoding="utf-8")
    (root / "pictogram_draw.py").write_text("PIC = 1\n", encoding="utf-8")


class DrawingDigestTest(unittest.TestCase):
    def test_digest_includes_draw_helpers_registry_and_anim(self):
        rels = drawing_source_rels()
        for name in DRAW_HELPERS:
            self.assertIn(name, rels, name)
            self.assertTrue((FACTORY / name).is_file(), name)
        registry = [rel for rel in rels if rel.startswith("scene_registry/")]
        self.assertTrue(registry)
        self.assertIn("scene_registry/__init__.py", rels)
        self.assertIn("scene_registry/scenes_shapes.py", rels)
        self.assertIn("scene_manifest.py", rels)
        anim_files = sorted(path.name for path in (FACTORY / "anim").glob("*.py"))
        self.assertTrue(anim_files)
        for name in anim_files:
            self.assertIn(f"anim/{name}", rels, name)
        self.assertEqual(rels, sorted(rels))
        digest = drawing_digest()
        self.assertEqual(len(digest), 20)
        self.assertEqual(digest, drawing_digest())

    def test_modifying_a_temporary_helper_changes_the_digest(self):
        with tempfile.TemporaryDirectory(prefix="vf-digest-") as tmp:
            root = Path(tmp)
            _write_tree(root)
            before = drawing_digest(root)
            helper = root / "everyday_draw.py"
            helper.write_text("DRAW = 2\n", encoding="utf-8")
            after = drawing_digest(root)
            self.assertNotEqual(before, after)
            helper.write_text("DRAW = 1\n", encoding="utf-8")
            self.assertEqual(drawing_digest(root), before)
            registry = root / "scene_registry" / "scenes_shapes.py"
            registry.write_text("LINE = 2\n", encoding="utf-8")
            self.assertNotEqual(drawing_digest(root), before)

    def test_crlf_and_lf_helpers_hash_the_same(self):
        with tempfile.TemporaryDirectory(prefix="vf-digest-nl-") as tmp:
            root = Path(tmp)
            _write_tree(root)
            lf = drawing_digest(root)
            helper = root / "everyday_draw.py"
            helper.write_bytes(b"DRAW = 1\r\n")
            self.assertEqual(drawing_digest(root), lf)

    def test_digest_and_probe_do_not_import_manim(self):
        script = textwrap.dedent(
            """
            import sys
            from pathlib import Path
            root = Path(sys.argv[1])
            sys.path.insert(0, str(root / "factory"))
            from anim.cache import drawing_digest, drawing_source_rels
            from anim.layout_qa import probe_lesson_path
            drawing_digest()
            drawing_source_rels()
            problems = probe_lesson_path(root / "lessons" / "P1" / "P1-NUM-01.yaml")
            if problems:
                raise SystemExit("probe failed: " + "; ".join(problems[:4]))
            if "manim" in sys.modules:
                raise SystemExit("digest or layout probe imported Manim")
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


class AnimatedLayoutProbeTest(unittest.TestCase):
    def test_caption_safe_box_leaves_a_teaching_band_in_both_frames(self):
        for frame in (LANDSCAPE_FRAME, PORTRAIT_FRAME):
            box = frame_geometry(frame)
            self.assertGreater(box["safe_width"], 1.0, frame)
            self.assertGreater(box["safe_height"], 1.0, frame)
            self.assertLess(box["caption_safe_top"], frame[1], frame)
            self.assertGreater(box["caption_band"], 48, frame)
            self.assertEqual(box["portrait"], frame[1] > frame[0])

    def test_p1_num_01_and_p3_num_01_are_caption_safe_without_manim(self):
        # The manim workflow also runs test_anim.py, which may already have
        # imported Manim. The subprocess test above is the import check.
        loaded_before = "manim" in sys.modules
        for path in (P1_NUM_01, P3_NUM_01):
            lesson = load_lesson(path)
            problems = probe_lesson(
                lesson,
                frames=(LANDSCAPE_FRAME, PORTRAIT_FRAME),
                langs=("en", "zh", "zh_hk"),
            )
            self.assertEqual(problems, [], path.name)
            path_problems = probe_lesson_path(path)
            self.assertEqual(path_problems, [], path.name)
        if not loaded_before:
            self.assertNotIn("manim", sys.modules)

    def test_shape_line_portrait_estimate_stacks_instead_of_shrinking(self):
        from anim.layout_qa import estimate_scene_extent
        from scene_registry import scene_spec

        beat = {
            "visual": "animated",
            "scene": "shape_line",
            "part": "lines",
            "s1_en": "A straight line.",
            "s2_en": "A curved line.",
            "s3_en": "Straight or curved.",
            "s1_zh": "直线。",
            "s2_zh": "曲线。",
            "s3_zh": "直的或弯的。",
        }
        spec = scene_spec(beat, "en")
        land_w, land_h = estimate_scene_extent(spec, LANDSCAPE_FRAME)
        port_w, port_h = estimate_scene_extent(spec, PORTRAIT_FRAME)
        land = frame_geometry(LANDSCAPE_FRAME)
        port = frame_geometry(PORTRAIT_FRAME)
        self.assertLessEqual(land_w, land["safe_width"] + 0.2)
        self.assertLessEqual(port_w, port["safe_width"] + 0.2)
        self.assertGreater(land_w, port_w)
        self.assertGreater(port_h, land_h)


if __name__ == "__main__":
    unittest.main()
