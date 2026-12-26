"""svg_reveal path, XML, cache, layout QA, and optional Manim smoke tests.

Importing this module does not import Manim. The render smoke test skips
cleanly when Manim is not installed.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

FACTORY = Path(__file__).resolve().parent
ROOT = FACTORY.parent
if str(FACTORY) not in sys.path:
    sys.path.insert(0, str(FACTORY))

from anim.cache import cache_key  # noqa: E402
from anim.layout_qa import (  # noqa: E402
    LANDSCAPE_FRAME,
    PORTRAIT_FRAME,
    estimate_scene_extent,
    frame_geometry,
    probe_beat,
)
from cache import digest_obj, file_fingerprint  # noqa: E402
from scene_manifest import SCENE_NAMES, drawing_scene_names  # noqa: E402
from scene_registry import SCENES, scene_problems, scene_spec, step_count  # noqa: E402
from scene_registry.scenes_svg import (  # noqa: E402
    parse_svg_document,
    resolve_svg_path,
    stage_indexes_for_beat,
)
from validate import load_lesson  # noqa: E402

DEMO_SVG = ROOT / "examples" / "assets" / "brewing-portrait.svg"
DEMO_YAML = ROOT / "examples" / "demo-svg-reveal.yaml"

SAFE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40" width="40" height="40">
<g id="left"><rect x="2" y="2" width="16" height="16" fill="#faf5e8" stroke="#466356" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>
<g id="right"><circle cx="28" cy="28" r="8" fill="#faf5e8" stroke="#466356" stroke-width="2"/></g>
</svg>
"""


def _beat(**extra):
    beat = {
        "id": "svg",
        "visual": "animated",
        "scene": "svg_reveal",
        "svg": "examples/assets/brewing-portrait.svg",
        "stages": ["thermometer", "timer", "cup"],
        "s1_en": "Thermometer.",
        "s1_zh": "温度计。",
        "s2_en": "Timer.",
        "s2_zh": "计时器。",
        "s3_en": "Cup.",
        "s3_zh": "杯子。",
    }
    beat.update(extra)
    return beat


class SvgRevealRegistryTest(unittest.TestCase):
    def test_scene_count_is_thirty_nine(self):
        self.assertEqual(len(SCENE_NAMES), 39)
        self.assertEqual(SCENE_NAMES[-1], "svg_reveal")
        self.assertEqual(tuple(SCENES), SCENE_NAMES)
        self.assertEqual(drawing_scene_names(), SCENE_NAMES)
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import scene_registry; import anim.layout_qa; "
                "raise SystemExit(0 if 'manim' not in sys.modules else 1)",
            ],
            cwd=FACTORY,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_demo_fixture_validates(self):
        self.assertTrue(DEMO_SVG.is_file())
        lesson = load_lesson(DEMO_YAML)
        beat = lesson["beats"][0]
        self.assertEqual(scene_problems(beat), [])
        self.assertEqual(step_count(beat), 3)
        spec = scene_spec(beat, "en")
        self.assertEqual(spec["svg"], "examples/assets/brewing-portrait.svg")
        self.assertEqual(spec["svg_fingerprint"]["sha256"], file_fingerprint(DEMO_SVG)["sha256"])
        self.assertEqual(spec["labels"]["title"], "Brewing tools")
        self.assertEqual(scene_spec(beat, "zh")["labels"]["title"], "冲泡工具")
        self.assertEqual(scene_spec(beat, "zh_hk")["labels"]["title"], "沖泡工具")

    def test_path_traversal_and_absolute_paths_are_rejected(self):
        for raw in (
            "../secrets.svg",
            "examples/../../etc/passwd.svg",
            "/tmp/outside.svg",
            "C:/Windows/x.svg",
            "examples\\assets\\brewing-portrait.svg",
        ):
            with self.subTest(raw=raw):
                problems = scene_problems(_beat(svg=raw))
                self.assertTrue(problems, raw)

    def test_escaping_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "outside.svg"
            outside.write_text(SAFE_SVG, encoding="utf-8")
            link = ROOT / "examples" / "assets" / "_escape_svg_reveal.svg"
            try:
                if link.exists() or link.is_symlink():
                    link.unlink()
                try:
                    os.symlink(outside, link)
                except OSError as exc:
                    self.skipTest(f"symlink not available: {exc}")
                resolved, _normalized, problems = resolve_svg_path(
                    "examples/assets/_escape_svg_reveal.svg"
                )
                self.assertIsNone(resolved)
                self.assertTrue(problems)
                beat_problems = scene_problems(_beat(svg="examples/assets/_escape_svg_reveal.svg"))
                self.assertTrue(beat_problems)
            finally:
                if link.exists() or link.is_symlink():
                    link.unlink()

    def test_xxe_and_unsafe_xml_are_rejected(self):
        cases = {
            "doctype": '<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><svg xmlns="http://www.w3.org/2000/svg"></svg>',
            "script": '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "foreign": '<svg xmlns="http://www.w3.org/2000/svg"><foreignObject></foreignObject></svg>',
            "image": '<svg xmlns="http://www.w3.org/2000/svg"><image href="https://example.com/x.png"/></svg>',
            "filter": '<svg xmlns="http://www.w3.org/2000/svg"><filter id="f"></filter></svg>',
            "mask": '<svg xmlns="http://www.w3.org/2000/svg"><mask id="m"></mask></svg>',
            "clip": '<svg xmlns="http://www.w3.org/2000/svg"><clipPath id="c"></clipPath></svg>',
            "text": '<svg xmlns="http://www.w3.org/2000/svg"><text x="0" y="0">Hi</text></svg>',
            "href": '<svg xmlns="http://www.w3.org/2000/svg"><use href="https://example.com/x.svg#a"/></svg>',
        }
        assets = ROOT / "examples" / "assets"
        for name, payload in cases.items():
            path = assets / f"_unsafe_{name}.svg"
            try:
                path.write_text(payload, encoding="utf-8")
                _root, problems, _ids, _draw = parse_svg_document(path)
                self.assertTrue(problems, name)
                beat = _beat(svg=f"examples/assets/_unsafe_{name}.svg")
                beat.pop("stages")
                beat_problems = scene_problems(beat)
                self.assertTrue(beat_problems, name)
            finally:
                if path.exists():
                    path.unlink()

    def test_missing_stage_id_is_rejected(self):
        problems = scene_problems(_beat(stages=["thermometer", "missing", "cup"]))
        self.assertTrue(any("missing" in row for row in problems), problems)

    def test_fingerprint_busts_cache_when_svg_bytes_change(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "examples") as tmp:
            folder = Path(tmp)
            svg = folder / "clip.svg"
            svg.write_text(SAFE_SVG, encoding="utf-8")
            rel = svg.relative_to(ROOT).as_posix()
            beat = _beat(svg=rel, stages=["left", "right"], s3_en="", s3_zh="")
            beat.pop("s3_en")
            beat.pop("s3_zh")
            self.assertEqual(scene_problems(beat), [])
            first = scene_spec(beat, "en")
            key_a = cache_key(first, [1.0, 1.0], "en", (1920, 1080), "0.19.2")
            other = scene_spec(_beat(), "en")
            key_other = cache_key(other, [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2")
            svg.write_text(SAFE_SVG.replace("#466356", "#112233"), encoding="utf-8")
            second = scene_spec(beat, "en")
            key_b = cache_key(second, [1.0, 1.0], "en", (1920, 1080), "0.19.2")
            self.assertNotEqual(first["svg_fingerprint"]["sha256"], second["svg_fingerprint"]["sha256"])
            self.assertNotEqual(key_a, key_b)
            self.assertEqual(other["svg"], "examples/assets/brewing-portrait.svg")
            self.assertEqual(
                cache_key(scene_spec(_beat(), "en"), [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2"),
                key_other,
            )
            self.assertEqual(digest_obj(first["svg_fingerprint"]) != digest_obj(second["svg_fingerprint"]), True)

    def test_stage_indexes_follow_group_ids(self):
        root, problems, ids, drawables = parse_svg_document(DEMO_SVG)
        self.assertEqual(problems, [])
        self.assertEqual(ids, {"thermometer", "timer", "cup"})
        indexes = stage_indexes_for_beat(_beat(), root, drawables)
        self.assertEqual(len(indexes), 3)
        self.assertEqual(sum(len(row) for row in indexes), len(drawables))
        self.assertTrue(all(indexes))

    def test_layout_qa_landscape_and_portrait(self):
        beat = _beat(title="Brewing tools", title_zh="冲泡工具", title_hk="沖泡工具")
        self.assertEqual(scene_problems(beat), [])
        for frame in (LANDSCAPE_FRAME, PORTRAIT_FRAME):
            with self.subTest(frame=frame):
                found = probe_beat(beat, "en", frame)
                self.assertEqual(found, [], found)
                spec = scene_spec(beat, "en")
                width, height = estimate_scene_extent(spec, frame)
                box = frame_geometry(frame)
                self.assertLessEqual(width, box["safe_width"] + 0.02)
                self.assertLessEqual(height, box["safe_height"] + 0.02)
                self.assertGreater(box["caption_band"], 48)

    def test_layout_qa_import_stays_manim_free(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; from anim.layout_qa import probe_beat; "
                "probe_beat({'id':'svg','visual':'animated','scene':'svg_reveal',"
                "'svg':'examples/assets/brewing-portrait.svg',"
                "'stages':['thermometer','timer','cup'],"
                "'s1_en':'Thermometer.','s1_zh':'温度计。',"
                "'s2_en':'Timer.','s2_zh':'计时器。',"
                "'s3_en':'Cup.','s3_zh':'杯子。'}, 'zh', (1080, 1920)); "
                "raise SystemExit(0 if 'manim' not in sys.modules else 1)",
            ],
            cwd=FACTORY,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(probe_beat(_beat(), "zh", PORTRAIT_FRAME), [])


@unittest.skipUnless(importlib.util.find_spec("manim") is not None, "Manim is optional")
class SvgRevealRenderSmokeTest(unittest.TestCase):
    def test_write_reveal_renders_both_frames(self):
        from manim import tempconfig
        from anim.scenes_svg import SvgReveal, restore_svg_display_style
        from manim import SVGMobject

        beat = load_lesson(DEMO_YAML)["beats"][0]
        spec = scene_spec(beat, "en")
        picture = SVGMobject(str(DEMO_SVG), use_svg_cache=False)
        before = [
            float(mob.get_stroke_width())
            for mob in picture.get_family()
            if not mob.submobjects
        ]
        picture.scale(2.0)
        restore_svg_display_style(picture, DEMO_SVG, 2.0)
        after = [
            float(mob.get_stroke_width())
            for mob in picture.get_family()
            if not mob.submobjects
        ]
        self.assertTrue(before)
        self.assertGreater(max(after), max(before) * 1.5)

        for frame in ((640, 360), (360, 640)):
            with self.subTest(frame=frame):
                with tempfile.TemporaryDirectory(prefix="vf-svg-") as tmp:
                    media = Path(tmp)
                    with tempconfig(
                        {
                            "pixel_width": frame[0],
                            "pixel_height": frame[1],
                            "frame_height": 8.0,
                            "frame_width": 8.0 * frame[0] / frame[1],
                            "frame_rate": 8,
                            "media_dir": str(media),
                            "disable_caching": True,
                            "write_to_movie": True,
                            "save_last_frame": True,
                            "verbosity": "ERROR",
                            "progress_bar": "none",
                        }
                    ):
                        scene = SvgReveal()
                        scene.vf_durations = [0.4, 0.4, 0.4]
                        scene.vf_marks = [[], [], []]
                        scene.vf_labels = spec["labels"]
                        scene.vf_fonts = ("DejaVu Sans", "Noto Sans CJK SC")
                        scene.vf_lang = "en"
                        scene.render()
                    movies = list(media.rglob("*.mp4"))
                    stills = list(media.rglob("*.png"))
                    self.assertTrue(movies or stills, list(media.rglob("*")))


if __name__ == "__main__":
    unittest.main()
