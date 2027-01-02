"""Pure-Python animated-scene tests. These do not import Manim."""

import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from anim import (
    ManimNotInstalled,
    anim_cache_dir,
    cache_key,
    frame_size,
    pages_for_animated,
    require_manim,
    step_durations,
)
from scene_registry import (
    REGISTRY,
    LessonHook,
    NumberBlocks,
    CoinRow,
    CapacityJug,
    WeightScale,
    BarChart,
    DayTime,
    MeasureLine,
    NoteValue,
    DEFAULT_TRACK_CUES,
    count_event,
    count_marks,
    crosses_ten,
    labels_for,
    messy_spots,
    ordinal_visits,
    scene_problems,
    removal_marks,
    schedule_marks,
    step_count,
    takeaway_cue_picture,
    minute_face_words,
    day_part_words,
    column_hop_script,
    column_calc_plan,
    column_div_plan,
    column_mul_plan,
    fraction_model_plan,
    scene_spec,
    ordinal_columns,
    group_columns,
    track_columns,
    track_slots,
)
from mux import CAP_TIME_WORDS
from slides import LAYOUT_VERSION, STAGEABLE, lesson_stamp, stage_plan
from theme import load_theme
from validate import load_lesson, validate


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "lessons" / "P1"
P2 = ROOT / "lessons" / "P2"
P3 = ROOT / "lessons" / "P3"
# Simplified forms whose traditional counterparts differ. Shared glyphs are omitted.
LEAK = set(
    "凑个两还满这们边进绿圆东国学时间说话语对发经过门问为会后云块体从来里"
    "数点几盘顺转开现样长头关动电车无万么着贝风鱼鸟页观"
)
FIXTURE = ROOT / "factory" / "fixtures" / "still_image.yaml"
DEMO = ROOT / "examples" / "demo-ten-and-ones.yaml"
MUX = ROOT / "factory" / "mux.py"
FIXTURE_STAMP = "593c6d63d25c87c4a748"

THIRTEEN = {
    "id": "thirteen",
    "visual": "animated",
    "scene": "ten_and_ones",
    "count": 13,
    "s1_en": "Thirteen counters.",
    "s2_en": "One ten.",
    "s3_en": "Ten plus three.",
    "s1_zh": "十三个圆片。",
    "s2_zh": "一个十。",
    "s3_zh": "十加三。",
    "s1_zh_hk": "十三個圓片。",
    "s2_zh_hk": "一個十。",
    "s3_zh_hk": "十加三。",
}

MAKE = {
    "id": "make-ten",
    "visual": "animated",
    "scene": "make_ten",
    "a": 9,
    "b": 8,
    "s1_en": "Nine and eight.",
    "s2_en": "Nine plus one equals ten.",
    "s3_en": "Ten plus seven equals seventeen.",
    "s1_zh": "九和八。",
    "s2_zh": "九加一等于十。",
    "s3_zh": "十加七等于十七。",
    "s1_zh_hk": "九同八。",
    "s2_zh_hk": "九加一等於十。",
    "s3_zh_hk": "十加七等於十七。",
}


# Simplified forms whose traditional counterparts differ. Shared characters
# such as 十 and 一 are not in this set.
SIMPLIFIED_ONLY = set("凑个两还满这们边进绿圆东国学时间说话语对发经过门问为会后云块体只从来里")


def _label_text(labels) -> str:
    parts: list[str] = []

    def walk(value) -> None:
        if isinstance(value, str):
            parts.append(value)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)

    walk(labels)
    return "".join(parts)


def _label_row_centres(path, clearance: int = 6) -> list[list[float]]:
    """Vertical ink centre of each count label, grouped by the row it sits on.

    The centre is the middle of the ink, so a thin 一 is measured the same way as 三.
    """
    from PIL import Image

    img = Image.open(path).convert("RGB")
    w, h = img.size
    px = img.load()

    def dark(x, y):
        r, g, b = px[x, y]
        return r < 90 and g < 110 and b < 130 and (r + g + b) < 280

    def green(x, y):
        r, g, b = px[x, y]
        return g > 120 and g > r + 40 and g > b + 20

    rows = []
    y = 0
    while y < h:
        if sum(1 for x in range(0, w, 3) if green(x, y)) < 4:
            y += 1
            continue
        y0 = y
        while y < h and sum(1 for x in range(0, w, 3) if green(x, y)) >= 3:
            y += 1
        rows.append((y0, y - 1))
        y += 1
    centres = []
    # The labels sit in the gap above each counter row. Stop at the previous
    # row so its outline is not read as another numeral.
    window = max(24, int(46 * h / 720))
    prev_bottom = 0
    for y0, y1 in rows:
        band_bot = max(0, y0 - clearance)
        band_top = max(prev_bottom + 3, y0 - window)
        prev_bottom = y1
        if band_bot <= band_top:
            continue
        runs = []
        x = 0
        while x < w:
            if not any(dark(x, yy) for yy in range(band_top, band_bot + 1)):
                x += 1
                continue
            x0 = x
            while x < w and any(dark(x, yy) for yy in range(band_top, band_bot + 1)):
                x += 1
            runs.append((x0, x - 1))
        merged = []
        for run in runs:
            # One glyph can be two strokes with a gap, as in 八.
            if merged and run[0] - merged[-1][1] <= 16:
                merged[-1] = (merged[-1][0], run[1])
            else:
                merged.append(run)
        row = []
        for x0, x1 in merged:
            ys = [
                yy for yy in range(band_top, band_bot + 1)
                for xx in range(x0, x1 + 1)
                if dark(xx, yy)
            ]
            if len(ys) < 8:
                continue
            row.append((min(ys) + max(ys)) / 2.0)
        if len(row) >= 2:
            centres.append(row)
    return centres


class AnimatedSchemaTest(unittest.TestCase):
    def test_demo_numbers_and_valid_lesson(self):
        self.assertEqual(labels_for(THIRTEEN, "en")["equation"], ["13", "=", "10", "+", "3"])
        self.assertEqual(labels_for(THIRTEEN, "zh_hk")["one_ten"], "一個十")
        self.assertEqual(labels_for(THIRTEEN, "zh")["ones"], "3个一")
        made = labels_for(MAKE, "zh_hk")
        self.assertEqual(made["equation1"], ["9", "+", "1", "=", "10"])
        self.assertEqual(made["equation2"], ["10", "+", "7", "=", "17"])
        self.assertEqual(scene_problems(THIRTEEN), [])
        self.assertEqual(scene_problems(MAKE), [])
        lesson = load_lesson(DEMO)
        self.assertEqual(validate(lesson, source=DEMO), [])
        self.assertEqual(
            [beat["visual"] for beat in lesson["beats"]],
            ["title_card", "animated", "animated", "animated", "takeaway"],
        )
        by_id = {beat["id"]: beat for beat in lesson["beats"]}
        self.assertEqual(by_id["hook"]["visual"], "title_card")
        self.assertEqual(by_id["takeaway"]["visual"], "takeaway")
        self.assertEqual(by_id["define"]["scene"], "one_ten")
        self.assertEqual(by_id["define"]["count"], 13)
        self.assertEqual(labels_for(by_id["define"], "en")["one_ten"], "one ten")
        self.assertEqual(labels_for(by_id["define"], "zh_hk")["ones"], "3個一")
        self.assertEqual(labels_for(by_id["define"], "zh")["title"], "满框就是一个十")
        self.assertEqual(by_id["define"]["s4_en"], "Three.")
        self.assertEqual(by_id["define"]["s4_zh"], "三个。")
        self.assertEqual(by_id["define"]["s4_zh_hk"], "三個。")
        self.assertEqual(by_id["takeaway"]["title_zh_hk"], "先搵十")
        self.assertEqual(by_id["thirteen"]["count"], 13)
        self.assertEqual((by_id["make-ten"]["a"], by_id["make-ten"]["b"]), (9, 8))
        self.assertIn("q1_en", by_id["takeaway"])
        self.assertIn("q2_zh_hk", by_id["takeaway"])

    def test_zh_hk_demo_labels_have_no_simplified_only_characters(self):
        lesson = load_lesson(DEMO)
        animated = [beat for beat in lesson["beats"] if beat.get("visual") == "animated"]
        self.assertEqual(len(animated), 3)
        for beat in animated:
            traditional = _label_text(labels_for(beat, "zh_hk"))
            simplified = _label_text(labels_for(beat, "zh"))
            found = sorted({ch for ch in traditional if ch in SIMPLIFIED_ONLY})
            self.assertEqual(found, [], traditional)
            self.assertNotEqual(traditional, simplified)
            self.assertTrue(simplified)
        make = next(beat for beat in animated if beat["id"] == "make-ten")
        self.assertEqual(labels_for(make, "zh_hk")["title"], "湊成十")
        self.assertEqual(labels_for(make, "zh")["title"], "凑成十")
        self.assertEqual(make["s1_zh_hk"], "九個喺框入面。八個喺隔籬等緊。")
        self.assertNotIn("放進", make["s1_zh_hk"])

    def test_rejects_bad_scene_and_missing_cantonese(self):
        bad = dict(THIRTEEN, scene="graph")
        self.assertTrue(scene_problems(bad))
        short = dict(THIRTEEN, count=9)
        self.assertTrue(any("10 to 20" in msg for msg in scene_problems(short)))
        overflow = dict(MAKE, b=20)
        self.assertTrue(scene_problems(overflow))
        dropped = {key: value for key, value in THIRTEEN.items() if key != "s2_zh_hk"}
        self.assertTrue(any("Cantonese" in msg for msg in scene_problems(dropped)))
        no_hk = {key: value for key, value in THIRTEEN.items() if "zh_hk" not in key}
        self.assertEqual(scene_problems(no_hk), [])

    def test_animated_is_not_a_slide_stage(self):
        self.assertNotIn("animated", STAGEABLE)
        self.assertEqual(LAYOUT_VERSION, "2026-12-23-wave7-full-portrait-fit-v1")
        self.assertIn("scale=1920:1080", MUX.read_text(encoding="utf-8"))
        from mux import slide_frame_filter

        self.assertEqual(slide_frame_filter(1920, 1080), "scale=1920:1080,format=yuv420p,setsar=1")
        portrait = slide_frame_filter(1080, 1920)
        self.assertIn("force_original_aspect_ratio=decrease", portrait)
        self.assertIn("pad=1080:1920", portrait)
        self.assertIn("setsar=1", portrait)
        self.assertEqual(stage_plan(THIRTEEN, 12), [0])


class AnimatedTimingTest(unittest.TestCase):
    def test_short_beat_keeps_three_steps(self):
        pages, holds, _plan, still_idx, _how = pages_for_animated(
            THIRTEEN, "Thirteen counters. One ten. Ten plus three.", 2.5, "en", None, False
        )
        self.assertGreaterEqual(len(pages), 3)
        self.assertEqual(sorted(set(still_idx)), [0, 1, 2])
        durs = step_durations(holds, still_idx, 3)
        self.assertEqual(len(durs), 3)
        self.assertAlmostEqual(sum(durs), 2.5, places=6)
        self.assertTrue(all(d > 0 for d in durs))

    def test_language_durations_and_trailing_silence(self):
        en_pages, en_holds, _p, en_idx, _h = pages_for_animated(
            THIRTEEN, "Thirteen counters. One ten. Ten plus three.", 4.0, "en", None, False
        )
        hk_pages, hk_holds, _p2, hk_idx, _h2 = pages_for_animated(
            THIRTEEN, "十三個圓片。一個十。十加三。", 8.4, "zh_hk", None, False
        )
        en_steps = step_durations(en_holds, en_idx, 3)
        hk_steps = step_durations(hk_holds, hk_idx, 3)
        self.assertAlmostEqual(sum(en_steps), 4.0, places=6)
        self.assertAlmostEqual(sum(hk_steps), 8.4, places=6)
        self.assertNotEqual([round(x, 3) for x in en_steps], [round(x, 3) for x in hk_steps])
        self.assertTrue(en_pages and hk_pages)
        words = [
            {"text": "Thirteen", "start": 0.10, "end": 0.50},
            {"text": "counters", "start": 0.50, "end": 0.90},
            {"text": "One", "start": 1.20, "end": 1.50},
            {"text": "ten", "start": 1.50, "end": 1.90},
            {"text": "Ten", "start": 2.40, "end": 2.70},
            {"text": "plus", "start": 2.70, "end": 3.00},
            {"text": "three", "start": 3.00, "end": 3.40},
        ]
        _pages, holds, _plan, still_idx, how = pages_for_animated(
            THIRTEEN, "Thirteen counters. One ten. Ten plus three.", 4.0, "en", words, False
        )
        self.assertEqual(how, CAP_TIME_WORDS)
        timed = step_durations(holds, still_idx, 3)
        self.assertAlmostEqual(sum(timed), 4.0, places=6)
        self.assertGreater(timed[-1], 4.0 - 3.40)

    def test_frame_and_cache_key(self):
        from slides import frame_spec_for_lesson

        self.assertEqual(frame_size({}), (1920, 1080))
        self.assertEqual(frame_size({"format": "16:9"}), (1920, 1080))
        self.assertEqual(frame_size({"format": "9:16"}), (1080, 1920))
        self.assertEqual(frame_size({"format": "portrait"}), (1080, 1920))
        self.assertEqual(frame_size({"format": "PORTRAIT"}), (1080, 1920))
        self.assertEqual(frame_size({"format": " Portrait "}), (1080, 1920))
        self.assertEqual(frame_size({"format": " 9:16 "}), (1080, 1920))
        for lesson in (
            {},
            {"format": "16:9"},
            {"format": "landscape"},
            {"format": "9:16"},
            {"format": "portrait"},
            {"format": "PORTRAIT"},
            {"format": " 9:16 "},
        ):
            spec = frame_spec_for_lesson(lesson)
            self.assertEqual(frame_size(lesson), (spec.width, spec.height), lesson)
        self.assertEqual(anim_cache_dir(Path("out"), {}), Path("out") / "anim")
        self.assertEqual(anim_cache_dir(Path("out"), {"format": "9:16"}), Path("out") / "9x16" / "anim")
        self.assertEqual(anim_cache_dir(Path("out"), {"format": "portrait"}), Path("out") / "9x16" / "anim")
        spec = {"scene": "ten_and_ones", "count": 13, "lang": "en"}
        base = cache_key(spec, [1, 1, 1], "en", (1920, 1080), "0.19.2")
        self.assertNotEqual(base, cache_key(spec, [1, 1, 2], "en", (1920, 1080), "0.19.2"))
        self.assertNotEqual(base, cache_key(spec, [1, 1, 1], "zh_hk", (1920, 1080), "0.19.2"))
        self.assertNotEqual(base, cache_key(spec, [1, 1, 1], "en", (1080, 1920), "0.19.2"))
        self.assertNotEqual(base, cache_key(spec, [1, 1, 1], "en", (1920, 1080), "0.18.1"))
        other = dict(spec, count=14)
        self.assertNotEqual(base, cache_key(other, [1, 1, 1], "en", (1920, 1080), "0.19.2"))
        column = {"scene": "column_mul", "mode": "column", "a": 18, "b": 4, "lang": "en"}
        column_key = cache_key(column, [1, 1, 1], "en", (1920, 1080), "0.19.2")
        self.assertNotEqual(column_key, cache_key(dict(column, a=24), [1, 1, 1], "en", (1920, 1080), "0.19.2"))
        self.assertEqual(
            cache_key(spec, [1, 1, 1], "en", (1920, 1080), "0.19.2"),
            base,
        )
        div = {"scene": "column_div", "mode": "column", "a": 156, "b": 3, "lang": "en"}
        self.assertNotEqual(
            cache_key(div, [1, 1, 1], "en", (1920, 1080), "0.19.2"),
            cache_key(dict(div, a=72), [1, 1, 1], "en", (1920, 1080), "0.19.2"),
        )
        self.assertEqual(
            cache_key(column, [1, 1, 1], "en", (1920, 1080), "0.19.2"),
            column_key,
        )

    def test_takeaway_breaks_only_at_punctuation_or_spaces(self):
        from anim import takeaway_pieces

        self.assertEqual(takeaway_pieces("先找十，再数剩下的。"), ["先找十，", "再数剩下的。"])
        self.assertEqual(takeaway_pieces("一個滿框，就係一個十。"), ["一個滿框，", "就係一個十。"])
        self.assertEqual(takeaway_pieces("再数剩下的"), ["再数剩下的"])
        self.assertEqual(takeaway_pieces("就係一個十"), ["就係一個十"])
        self.assertEqual(
            takeaway_pieces("Ten and three more make thirteen."),
            ["Ten", "and", "three", "more", "make", "thirteen."],
        )
        self.assertEqual(
            takeaway_pieces("January 10 to January 12 is three days."),
            ["January 10", "to", "January 12", "is", "three", "days."],
        )
        self.assertEqual(
            takeaway_pieces("January 30 to February 2 is four days."),
            ["January 30", "to", "February 2", "is", "four", "days."],
        )
        self.assertEqual(
            takeaway_pieces("January 2027 ends on 31."),
            ["January", "2027", "ends", "on", "31."],
        )
        from anim import takeaway_sentences

        self.assertEqual(
            takeaway_sentences("$23.50 is twenty-three dollars and fifty cents."),
            ["$23.50 is twenty-three dollars and fifty cents."],
        )
        self.assertEqual(
            takeaway_sentences("$205.00 is two hundred and five dollars, and no cents."),
            ["$205.00 is two hundred and five dollars, and no cents."],
        )
        self.assertEqual(
            takeaway_sentences("$1000.00 is one thousand dollars."),
            ["$1000.00 is one thousand dollars."],
        )
        self.assertEqual(
            takeaway_sentences("Say 8:05 a.m. Then stop."),
            ["Say 8:05 a.m.", "Then stop."],
        )
        self.assertEqual(
            takeaway_sentences("$23.50是二十三元五十分。"),
            ["$23.50是二十三元五十分。"],
        )

    def test_takeaway_grid_is_equal_cells(self):
        from anim import (
            TAKEAWAY_ROW_GAP,
            TAKEAWAY_SIDE,
            TAKEAWAY_TEXT_SHARE,
            TAKEAWAY_VISUAL_FIT,
            TAKEAWAY_VISUAL_SHARE,
            takeaway_grid,
        )

        for pw, ph, n in ((1920, 1080, 4), (1920, 1080, 3), (1080, 1920, 4), (1080, 1920, 3)):
            grid = takeaway_grid(pw, ph, n)
            cells = grid["cells"]
            self.assertEqual(len(cells), n)
            heights = [cell["top"] - cell["bottom"] for cell in cells]
            self.assertTrue(all(abs(height - heights[0]) < 1e-9 for height in heights))
            for earlier, later in zip(cells, cells[1:]):
                self.assertAlmostEqual(earlier["bottom"], later["top"], places=6)
                self.assertGreater(earlier["bottom"], later["bottom"])
            self.assertAlmostEqual(grid["left"], -grid["fw"] / 2 + TAKEAWAY_SIDE * grid["fw"], places=6)
            self.assertAlmostEqual(grid["visual_of_cell"], min(TAKEAWAY_VISUAL_FIT, 1.0 - TAKEAWAY_ROW_GAP), places=6)
            self.assertLessEqual(grid["visual_of_cell"], 1.0 - TAKEAWAY_ROW_GAP)
            span = grid["rows_top"] - grid["rows_bottom"]
            self.assertAlmostEqual(sum(heights), span, places=6)
            self.assertGreaterEqual(span / grid["fh"], 0.75)
            if grid["portrait"]:
                self.assertAlmostEqual(grid["floor_px"], 52 * ph / 1920, places=4)
                self.assertAlmostEqual(grid["vis_w"], grid["text_w"], places=6)
            else:
                self.assertAlmostEqual(grid["floor_px"], 44 * ph / 1080, places=4)
                safe = grid["right"] - grid["left"]
                self.assertAlmostEqual(grid["vis_w"], TAKEAWAY_VISUAL_SHARE * safe, places=6)
                self.assertAlmostEqual(grid["text_w"], TAKEAWAY_TEXT_SHARE * safe, places=6)
            self.assertGreaterEqual(grid["preferred_px"], grid["floor_px"])

    def test_import_does_not_load_manim(self):
        proc = subprocess.run(
            [sys.executable, "-c", "import sys; import anim; raise SystemExit(0 if 'manim' not in sys.modules else 1)"],
            cwd=ROOT / "factory",
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_missing_manim_names_the_optional_file(self):
        saved = sys.modules.get("manim")
        sys.modules["manim"] = None
        try:
            with self.assertRaises(ManimNotInstalled) as caught:
                require_manim()
            self.assertIn("requirements-manim.txt", str(caught.exception))
        finally:
            if saved is None:
                sys.modules.pop("manim", None)
            else:
                sys.modules["manim"] = saved


class StillLessonUnchangedTest(unittest.TestCase):
    def test_fixture_stamp_is_unchanged(self):
        os.environ.pop("VF_LEGACY_REVEAL", None)
        os.environ.pop("VF_TYPOGRAPHY", None)
        lesson = load_lesson(FIXTURE)
        lesson["_yaml"] = str(FIXTURE)
        theme = load_theme("cuhk-navy")
        self.assertEqual(lesson_stamp(lesson, theme, "en", None, True), FIXTURE_STAMP)

    def test_slides_only_build_does_not_import_manim(self):
        script = textwrap.dedent(
            """
            import sys
            from pathlib import Path
            root = Path(sys.argv[1])
            sys.path.insert(0, str(root / "factory"))
            from build import build
            out = Path(sys.argv[2])
            build(
                root / "factory" / "fixtures" / "still_image.yaml",
                out,
                "en",
                tts=False,
                slides_only=True,
                write_pdfs=False,
                theme_name="cuhk-navy",
            )
            if "manim" in sys.modules or "anim" in sys.modules:
                raise SystemExit("animated renderer was imported for a still lesson")
            from PIL import Image
            pngs = list((out).rglob("*.png"))
            slides = [p for p in pngs if "slides" in p.parts]
            if not slides:
                raise SystemExit("no slide pngs")
            for path in slides:
                if Image.open(path).size != (1920, 1080):
                    raise SystemExit(f"unexpected size {path}")
            if (out / "anim").exists() or (out / "9x16").exists():
                raise SystemExit("animated cache was created")
            """
        )
        with tempfile.TemporaryDirectory(prefix="vf-still-") as tmp:
            proc = subprocess.run(
                [sys.executable, "-c", script, str(ROOT), tmp],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(proc.returncode, 0, proc.stdout + "\n" + proc.stderr)


class SceneRegistryTest(unittest.TestCase):
    def test_registry_order_and_step_counts(self):
        self.assertEqual(
            list(REGISTRY),
            [
                "one_ten", "ten_and_ones", "make_ten", "count_objects", "number_track",
                "ordinal_row", "pair_counters", "part_whole", "number_blocks",
                "estimate_group", "row_match", "place_sum", "column_calc", "column_mul", "column_div", "mixed_calc", "fraction_model", "equal_groups",
                "share_groups",
                "shape_line", "flat_shape", "shape_join", "solid_shape", "solid_faces", "shape_angle",
                "shape_perp", "parallel_quad", "triangle_check", "shape_distance", "shape_compass", "object_place",
                "measure_line", "coin_row", "money_change", "note_value", "day_time",
                "capacity_jug",
                "weight_scale",
                "pictogram",
                "bar_chart",
                "lesson_hook", "lesson_takeaway", "svg_reveal",
            ],
        )
        self.assertEqual(REGISTRY["one_ten"].steps, 4)
        self.assertEqual(REGISTRY["count_objects"].steps, 3)
        self.assertEqual(REGISTRY["number_track"].steps, 3)
        self.assertEqual(REGISTRY["share_groups"].steps, 3)
        self.assertEqual(REGISTRY["solid_faces"].steps, 3)
        self.assertEqual(REGISTRY["money_change"].steps, 3)
        self.assertEqual(scene_problems({"visual": "title_card", "scene": "nope"}), [])

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.",
            "s2_en": "Two.",
            "s3_en": "Three.",
            "s1_zh": "一。",
            "s2_zh": "二。",
            "s3_zh": "三。",
            "s1_zh_hk": "一。",
            "s2_zh_hk": "二。",
            "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_everyday_scene_bounds(self):
        self.assertEqual(scene_problems(self._spoken(scene="measure_line", mode="length", action="align", a=4, b=8)), [])
        self.assertTrue(scene_problems(self._spoken(scene="measure_line", mode="length", action="match", a=4, b=8)))
        self.assertTrue(scene_problems(self._spoken(scene="measure_line", mode="nope")))
        self.assertEqual(scene_problems(self._spoken(
            scene="coin_row", part="show", coins=[10, 20, 50, 100, 200, 500, 1000], focus=3,
        )), [])
        self.assertTrue(scene_problems(self._spoken(scene="coin_row", part="show", coins=[3])))
        self.assertEqual(scene_problems(self._spoken(scene="day_time", mode="clock", hour=3, minute=0)), [])
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="clock", hour=3, minute=15)))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="clock", hour=3, minute=7, ticks=True, hand="minute",
        )), [])
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="clock", hour=3, minute=60, ticks=True,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="hops", start=3, steps=1, minute=7, ticks=True,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="clock", hour=3, minute=0, fives=True,
        )))
        plain_clock = self._spoken(scene="day_time", mode="clock", hour=3, minute=0)
        self.assertEqual(
            DayTime().parameters(plain_clock),
            {"mode": "clock", "hour": 3, "minute": 0, "hand": "hour"},
        )
        self.assertNotIn("ticks", DayTime().labels(plain_clock, "en"))
        ticked = self._spoken(
            scene="day_time", mode="clock", hour=11, minute=58, ticks=True, fives=True, hand="hour",
        )
        self.assertEqual(
            DayTime().parameters(ticked),
            {"mode": "clock", "hour": 11, "minute": 58, "hand": "hour", "ticks": True, "fives": True},
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "clock", "hour": 3, "minute": 0}),
            ("time", "clock", 3, 0),
        )
        self.assertIsNone(takeaway_cue_picture({"kind": "time", "mode": "clock", "hour": 3, "minute": 7}))
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "clock", "hour": 3, "minute": 7, "ticks": True}),
            ("time", "clock", 3, 7, True),
        )
        # Opt-in digital, order, records, and forward. A plain clock stays the same.
        self.assertNotIn("hour_word", DayTime().labels(plain_clock, "en"))
        self.assertNotIn("pad", DayTime().parameters(plain_clock))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="digital", hour=9, minute=6, pad=True,
        )), [])
        self.assertEqual(
            DayTime().parameters(self._spoken(
                scene="day_time", mode="digital", hour=9, minute=6, pad=True,
            )),
            {"mode": "digital", "hour": 9, "minute": 6, "pad": True},
        )
        self.assertEqual(
            DayTime().parameters(self._spoken(scene="day_time", mode="digital", hour=9, minute=45)),
            {"mode": "digital", "hour": 9, "minute": 45},
        )
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="digital", hour=9, minute=60)))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="digital", hour=9, minute=6, ticks=True,
        )))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="order", part="minutes",
            a_hour=9, a_minute=6, b_hour=9, b_minute=16, mid_hour=9, mid_minute=11,
        )), [])
        self.assertEqual(
            DayTime().parameters(self._spoken(
                scene="day_time", mode="order", part="hours",
                a_hour=9, a_minute=45, b_hour=10, b_minute=5,
            )),
            {
                "mode": "order", "part": "hours",
                "a_hour": 9, "a_minute": 45, "b_hour": 10, "b_minute": 5,
            },
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="order", part="minutes",
            a_hour=9, a_minute=16, b_hour=9, b_minute=6,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="order", part="hours",
            a_hour=9, a_minute=45, b_hour=10, b_minute=5, mid_hour=9, mid_minute=50,
        )))
        self.assertEqual(scene_problems(self._spoken(scene="day_time", mode="records", a=2, b=3)), [])
        self.assertEqual(scene_problems(self._spoken(scene="day_time", mode="records", a=4, b=4)), [])
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="records", a=0, b=3)))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="forward", hour=3, minute=50, duration=20, ask="finish",
        )), [])
        self.assertEqual(
            DayTime().parameters(self._spoken(
                scene="day_time", mode="forward", hour=2, minute=15, duration=60, ask="elapsed",
            )),
            {"mode": "forward", "ask": "elapsed", "hour": 2, "minute": 15, "duration": 60},
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="forward", hour=3, minute=20, duration=15,
        )))
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "digital", "hour": 9, "minute": 6, "pad": True}),
            ("time", "digital", 9, 6, True),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "digital", "hour": 9, "minute": 45}),
            ("time", "digital", 9, 45),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "order", "part": "minutes",
                "a_hour": 9, "a_minute": 6, "b_hour": 9, "b_minute": 16,
                "mid_hour": 9, "mid_minute": 11,
            }),
            ("time", "order", "minutes", 9, 6, 9, 16, 9, 11),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "order", "part": "hours",
                "a_hour": 9, "a_minute": 45, "b_hour": 10, "b_minute": 5,
            }),
            ("time", "order", "hours", 9, 45, 10, 5),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "records", "a": 2, "b": 3}),
            ("time", "records", 2, 3),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "forward", "hour": 3, "minute": 50, "duration": 20, "ask": "finish",
            }),
            ("time", "forward", 3, 50, 20, "finish"),
        )
        # Opt-in halves, period, boundary, and length. A plain clock stays the same.
        self.assertNotIn("sleep", DayTime().labels(plain_clock, "en"))
        self.assertNotIn("period", DayTime().parameters(plain_clock))
        kept_calendar = self._spoken(scene="day_time", mode="calendar", year=2026, month=11, day=18)
        self.assertEqual(
            DayTime().parameters(kept_calendar),
            {"mode": "calendar", "year": 2026, "month": 11, "day": 18},
        )
        self.assertEqual(scene_problems(self._spoken(scene="day_time", mode="halves")), [])
        self.assertEqual(DayTime().parameters(self._spoken(scene="day_time", mode="halves")), {"mode": "halves"})
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="halves", hour=8, minute=5)))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="period", face="analogue", period="am", hour=8, minute=5,
        )), [])
        self.assertEqual(
            DayTime().parameters(self._spoken(
                scene="day_time", mode="period", face="digital", period="pm", hour=3, minute=20,
            )),
            {"mode": "period", "face": "digital", "period": "pm", "hour": 3, "minute": 20},
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="period", face="analogue", period="am", hour=8, minute=5, ticks=True,
        )))
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="clock", hour=3, minute=0, period="am")))
        self.assertEqual(scene_problems(self._spoken(scene="day_time", mode="boundary", part="noon")), [])
        self.assertEqual(scene_problems(self._spoken(scene="day_time", mode="boundary", part="cards")), [])
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="boundary", part="midnight", period="am",
        )))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="length", part="grid", months=[[2027, 1], [2027, 4]],
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="length", part="grid", months=[[2028, 2]],
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="length", part="list", year=2027,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="length", part="total", year=2028,
        )), [])
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="length", part="grid", months=[[2027, 13]],
        )))
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "halves"}),
            ("time", "halves"),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "period", "hour": 8, "minute": 5, "period": "am", "face": "analogue",
            }),
            ("time", "period", 8, 5, "am", "analogue"),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "length", "part": "grid", "months": [[2026, 2], [2028, 2]],
            }),
            ("time", "length", "grid", 2026, 2, 2028, 2),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "length", "part": "total", "year": 2028}),
            ("time", "length", "total", 2028),
        )
        canto_days = "".join(day_part_words("zh_hk").values())
        self.assertEqual(sorted({ch for ch in canto_days if ch in LEAK}), [])
        self.assertNotIn("是", canto_days)
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "clock", "hour": 12, "minute": 0, "ticks": True, "clear": True,
            }),
            ("time", "clock", 12, 0, True, "clear"),
        )
        canto = "".join(minute_face_words("zh_hk").values())
        self.assertEqual(sorted({ch for ch in canto if ch in LEAK}), [])
        self.assertNotIn("是", canto)
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="choices",
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="readings", a=58, b=60,
        )), [])
        self.assertTrue(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="readings", a=58, b=58,
        )))
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="copies", cm=50, n=4, about=True,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="targets",
        )), [])
        self.assertEqual(
            MeasureLine().parameters(self._spoken(
                scene="measure_line", mode="metre", action="strips", n=10,
            )),
            {"mode": "metre", "action": "strips", "n": 10},
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "readings", "a": 58, "b": 60}),
            ("measure", "readings", 58, 60),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "copies", "cm": 50, "n": 4, "about": True}),
            ("measure", "copies", 50, 4, True),
        )
        self.assertEqual(takeaway_cue_picture({"kind": "measure", "mode": "choices"}), ("measure", "choices"))
        self.assertEqual(takeaway_cue_picture({"kind": "measure", "mode": "targets"}), ("measure", "targets"))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="calendar", year=2026, month=11, day=18,
        )), [])
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="calendar", year=2026, month=11, day=31,
        )))
        # Opt-in seconds, timing, and forward meridiem. Earlier modes stay the same.
        self.assertEqual(
            DayTime().parameters(self._spoken(
                scene="day_time", mode="forward", hour=3, minute=50, duration=20, ask="finish",
            )),
            {"mode": "forward", "ask": "finish", "hour": 3, "minute": 50, "duration": 20},
        )
        self.assertNotIn("meridiem", DayTime().parameters(self._spoken(
            scene="day_time", mode="forward", hour=3, minute=50, duration=20, ask="finish",
        )))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="seconds", part="zero",
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="seconds", part="symbol",
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="seconds", part="minute",
        )), [])
        self.assertEqual(
            DayTime().parameters(self._spoken(scene="day_time", mode="seconds", part="zero")),
            {"mode": "seconds", "part": "zero"},
        )
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="seconds", part="clock")))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="seconds", part="zero", hour=3, minute=0,
        )))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="timing", part="fair",
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="timing", part="estimate",
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="timing", part="compare", a=27, b=26,
        )), [])
        self.assertEqual(
            DayTime().parameters(self._spoken(
                scene="day_time", mode="timing", part="compare", a=27, b=26,
            )),
            {"mode": "timing", "part": "compare", "a": 27, "b": 26},
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="timing", part="compare", a=27, b=27,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="timing", part="fair", a=27, b=26,
        )))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="forward", hour=8, minute=45, duration=30, ask="finish",
            meridiem="am", bridge=True,
        )), [])
        self.assertEqual(
            DayTime().parameters(self._spoken(
                scene="day_time", mode="forward", hour=8, minute=45, duration=30, ask="finish",
                meridiem="am", bridge=True,
            )),
            {
                "mode": "forward", "ask": "finish", "hour": 8, "minute": 45,
                "duration": 30, "meridiem": "am", "bridge": True,
            },
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="forward", hour=8, minute=45, duration=30, ask="finish",
            meridiem="noon",
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="clock", hour=3, minute=0, meridiem="am",
        )))
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "seconds", "part": "minute"}),
            ("time", "seconds", "minute"),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "timing", "part": "compare", "a": 27, "b": 26,
            }),
            ("time", "timing", "compare", 27, 26),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "forward", "hour": 8, "minute": 45,
                "duration": 30, "ask": "finish",
            }),
            ("time", "forward", 8, 45, 30, "finish"),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "forward", "hour": 8, "minute": 45,
                "duration": 30, "ask": "finish", "meridiem": "am", "bridge": True,
            }),
            ("time", "forward", 8, 45, 30, "finish", "am", True),
        )
        from anim.layout_qa import probe_beat

        for lang in ("en", "zh", "zh_hk"):
            for frame in ((1920, 1080), (1080, 1920)):
                for beat in (
                    self._spoken(scene="day_time", mode="seconds", part="zero", title_en="Zero"),
                    self._spoken(scene="day_time", mode="seconds", part="symbol", title_en="Symbol"),
                    self._spoken(scene="day_time", mode="seconds", part="minute", title_en="Minute"),
                    self._spoken(scene="day_time", mode="timing", part="fair", title_en="Fair"),
                    self._spoken(scene="day_time", mode="timing", part="estimate", title_en="Estimate"),
                    self._spoken(
                        scene="day_time", mode="timing", part="compare", a=27, b=26, title_en="Compare",
                    ),
                    self._spoken(
                        scene="day_time", mode="forward", hour=8, minute=45, duration=30,
                        ask="finish", meridiem="am", bridge=True, title_en="Bridge",
                    ),
                    self._spoken(
                        scene="day_time", mode="forward", hour=8, minute=0, duration=5,
                        ask="finish", meridiem="am", title_en="Same hour",
                    ),
                ):
                    self.assertEqual(probe_beat(beat, lang, frame), [], (beat.get("mode"), lang, frame))
        self.assertEqual(takeaway_cue_picture({"kind": "measure", "mode": "length", "a": 4, "b": 8}), ("measure", "length", 4, 8))
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="strips", n=10,
        )), [])
        self.assertTrue(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="strips", n=11,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="joins", route=True,
        )))
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="scale", m=4, context="distance", route=True,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="parts", m=2, cm=5,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="metre", action="records", am=2, ac=30, bm=2, bc=5,
        )), [])
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "strips", "n": 10}),
            ("measure", "strips", 10),
        )
        self.assertEqual(takeaway_cue_picture({"kind": "measure", "mode": "joins"}), ("measure", "joins"))
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "metres", "m": 4, "context": "distance"}),
            ("measure", "metres", 4, "distance"),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "measure", "mode": "metres", "m": 4, "context": "distance", "route": True,
            }),
            ("measure", "metres", 4, "distance", True),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "parts", "m": 2, "cm": 5}),
            ("measure", "parts", 2, 5),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "measure", "mode": "records", "am": 2, "ac": 30, "bm": 2, "bc": 5,
            }),
            ("measure", "records", 2, 30, 2, 5),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "metretools"}),
            ("measure", "metretools"),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "ruler", "cm": 1}),
            ("measure", "ruler", 1),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "ruler", "cm": 1, "unit": True}),
            ("measure", "ruler", 1, True),
        )
        self.assertEqual(scene_problems(self._spoken(
            scene="lesson_hook", motif="measure", kind="ribbon", grade="P2",
            title_en="Ribbon", title_zh="丝带", title_zh_hk="絲帶",
            s1_en="How long?", s1_zh="多长？", s1_zh_hk="幾長呀？",
        )), [])
        plain = self._spoken(scene="measure_line", mode="length", action="align", a=4, b=8)
        self.assertEqual(
            MeasureLine().parameters(plain),
            {"mode": "length", "action": "align", "a": 4, "b": 8},
        )
        plain_labels = MeasureLine().labels(plain, "en")
        for extra in ("n", "m", "context", "route", "am", "ac", "bm", "bc"):
            self.assertNotIn(extra, plain_labels)
        kept = load_lesson(P1 / "P1-EVY-01.yaml")
        kept_beat = next(beat for beat in kept["beats"] if beat.get("action") == "align")
        self.assertEqual(
            MeasureLine().parameters(kept_beat),
            {"mode": "length", "action": "align", "a": 4, "b": 8},
        )
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="kilometre", action="sections", n=10,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="kilometre", action="convert", k=2,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="kilometre", action="compare", a=2, b=5,
            context="length", kind="tunnel",
        )), [])
        self.assertTrue(scene_problems(self._spoken(
            scene="measure_line", mode="kilometre", action="sections", n=9,
        )))
        self.assertEqual(
            MeasureLine().parameters(self._spoken(
                scene="measure_line", mode="kilometre", action="compare", a=7, b=4,
                context="distance", kind="route",
            )),
            {"mode": "kilometre", "action": "compare", "a": 7, "b": 4, "context": "distance", "kind": "route"},
        )
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="millimetre", action="zoom", cm=1,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="millimetre", action="strip", a=6, b=23,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="millimetre", action="dots", a=5, b=22,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="millimetre", action="compound", cm=2, mm=7,
        )), [])
        self.assertEqual(scene_problems(self._spoken(
            scene="measure_line", mode="millimetre", action="units", n=3, item="screw", unit="mm",
        )), [])
        self.assertTrue(scene_problems(self._spoken(
            scene="measure_line", mode="millimetre", action="strip", a=18, b=0,
        )))
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "kmsections", "n": 10}),
            ("measure", "kmsections", 10),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "kmcompare", "a": 2, "b": 5, "context": "length"}),
            ("measure", "kmcompare", 2, 5, "length"),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "measure", "mode": "mmstrip", "a": 0, "b": 18}),
            ("measure", "mmstrip", 0, 18),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "measure", "mode": "mmunits", "n": 24, "item": "book", "unit": "cm",
            }),
            ("measure", "mmunits", 24, "book", "cm"),
        )
        self.assertNotIn("kilometre", MeasureLine().parameters(plain))
        self.assertNotIn("millimetre", MeasureLine().parameters(plain))
        self.assertEqual(takeaway_cue_picture({"kind": "coin", "coin": 100}), ("coin", 100))
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "hops", "start": 11, "steps": 2}),
            ("time", "hops", 11, 2, 0),
        )
        self.assertIsNone(takeaway_cue_picture({"kind": "coin", "coin": 3}))
        # A hook has one spoken line. Extra lines are ignored by step count, but
        # scene_problems only requires the lines for that step.
        self.assertEqual(scene_problems({
            "visual": "animated",
            "scene": "lesson_hook",
            "motif": "time",
            "kind": "clock",
            "title_en": "Clock",
            "title_zh": "时钟",
            "title_zh_hk": "時鐘",
            "s1_en": "What time?",
            "s1_zh": "几点？",
            "s1_zh_hk": "幾點？",
        }), [])


    def test_number_blocks_bounds(self):
        def beat(**extra):
            row = {
                "visual": "animated",
                "scene": "number_blocks",
                "s1_en": "Tens.",
                "s2_en": "Ones.",
                "s3_en": "The number.",
                "s1_zh": "十。",
                "s2_zh": "个。",
                "s3_zh": "这个数。",
                "s1_zh_hk": "十。",
                "s2_zh_hk": "個。",
                "s3_zh_hk": "呢個數。",
            }
            row.update(extra)
            return row

        tens = beat(mode="tens", count=24)
        self.assertEqual(scene_problems(tens), [])
        self.assertEqual(count_event(tens), (0, 2))
        self.assertEqual(count_event(beat(mode="tens", count=40)), (0, 4))
        self.assertEqual(count_event(beat(mode="tens", count=100)), (0, 10))
        self.assertEqual(labels_for(tens, "zh")["title"], "十和个")
        self.assertEqual(labels_for(tens, "zh_hk")["title"], "十同個")
        self.assertEqual(scene_problems(beat(mode="tens", count=101)), [])
        self.assertEqual(count_event(beat(mode="tens", count=243)), (0, 2))
        self.assertEqual(labels_for(beat(mode="tens", count=304), "zh_hk")["title"], "百、十同個")
        self.assertIsNone(count_event(beat(mode="tens", count=100, rows=True)))
        self.assertEqual(labels_for(beat(mode="tens", count=100, rows=True), "en")["title"], "One hundred")
        self.assertTrue(scene_problems(beat(mode="tens", count=24, rows=True)))
        self.assertEqual(scene_problems(beat(mode="tens", count=1000)), [])
        self.assertEqual(count_event(beat(mode="tens", count=2034)), (0, 2))
        self.assertIsNone(count_event(beat(mode="tens", count=1000, exchange=True)))
        self.assertIsNone(count_event(beat(mode="tens", count=2034, focus="thousands")))
        self.assertEqual(labels_for(beat(mode="tens", count=1000, exchange=True), "en")["title"], "Ten hundreds")
        self.assertEqual(labels_for(beat(mode="tens", count=1000, exchange=True), "zh")["title"], "十个百")
        self.assertEqual(labels_for(beat(mode="tens", count=1000, exchange=True), "zh_hk")["title"], "十個百")
        self.assertEqual(labels_for(beat(mode="tens", count=2034, focus="thousands"), "en")["title"], "Thousands place")
        self.assertEqual(labels_for(beat(mode="tens", count=3204, focus="hundreds"), "zh_hk")["title"], "百位")
        self.assertEqual(labels_for(beat(mode="tens", count=2040, also=3006), "en")["also"], 3006)
        self.assertEqual(labels_for(beat(mode="tens", count=2040, also=3006), "zh_hk")["zero_note"], "0留喺空位")
        self.assertEqual(scene_problems(beat(mode="tens", count=10000)), [])
        self.assertTrue(scene_problems(beat(mode="tens", count=100000)))
        self.assertTrue(scene_problems(beat(mode="tens", count=999, exchange=True)))
        self.assertTrue(scene_problems(beat(mode="tens", count=2034, focus="millions")))
        self.assertTrue(scene_problems(beat(mode="tens", count=243, focus="hundreds")))
        self.assertTrue(scene_problems(beat(mode="tens", count=243, also=3006)))
        self.assertEqual(scene_problems(beat(mode="numeral", n=1008)), [])
        self.assertEqual(scene_problems(beat(mode="numeral", n=9000, also=9999)), [])
        self.assertEqual(labels_for(beat(mode="numeral", n=1008), "zh_hk")["title"], "讀出呢個數")
        self.assertTrue(scene_problems(beat(mode="numeral", n=999)))
        self.assertTrue(scene_problems(beat(mode="numeral", n=1008, also=1008)))
        wider = beat(mode="compare", a=305, b=350, symbol=True)
        self.assertEqual(scene_problems(wider), [])
        self.assertTrue(labels_for(wider, "en")["symbol"])
        self.assertEqual(labels_for(wider, "en")["title"], "Which is larger?")
        self.assertEqual(labels_for(wider, "zh")["title"], "哪个大？")
        self.assertEqual(labels_for(wider, "zh_hk")["title"], "邊個大呀？")
        self.assertNotIn("heading", scene_spec(wider, "en"))
        near = beat(mode="compare", a=198, b=200, symbol=True, heading="near")
        self.assertEqual(scene_problems(near), [])
        self.assertEqual(labels_for(near, "en")["title"], "Nearby numbers")
        self.assertEqual(labels_for(near, "zh")["title"], "接近的数")
        self.assertEqual(labels_for(near, "zh_hk")["title"], "接近嘅數")
        self.assertEqual(scene_spec(near, "en")["heading"], "near")
        self.assertEqual(labels_for(near, "en")["a"], 198)
        self.assertEqual(labels_for(near, "en")["b"], 200)
        self.assertTrue(scene_problems(beat(mode="compare", a=198, b=200, heading="larger")))
        same = beat(mode="compare", a=628, b=628, symbol=True)
        self.assertEqual(scene_problems(same), [])
        self.assertEqual(scene_problems(beat(mode="order", a=340, b=403, n=430)), [])
        self.assertEqual(scene_problems(beat(mode="hop", start=198, end=201)), [])
        self.assertEqual(count_event(beat(mode="hop", start=302, end=299)), (1, 4))
        self.assertEqual(labels_for(beat(mode="hop", start=198, end=201), "en")["title"], "Count on")
        self.assertEqual(labels_for(beat(mode="hop", start=302, end=299), "en")["title"], "Count back")
        self.assertEqual(labels_for(beat(mode="hop", start=302, end=299), "zh")["title"], "倒着数")
        self.assertEqual(labels_for(beat(mode="hop", start=302, end=299), "zh_hk")["title"], "倒轉數")
        self.assertTrue(scene_problems(beat(mode="hop", start=198, end=210)))
        self.assertNotIn("step", labels_for(beat(mode="hop", start=198, end=201), "en"))
        self.assertEqual(scene_problems(beat(mode="hop", start=998, end=1001)), [])
        self.assertEqual(count_event(beat(mode="hop", start=998, end=1001)), (1, 4))
        back_hundreds = beat(mode="hop", start=1240, end=540, step=100)
        self.assertEqual(scene_problems(back_hundreds), [])
        self.assertEqual(count_event(back_hundreds), (1, 8))
        self.assertEqual(labels_for(back_hundreds, "en")["title"], "Count back")
        self.assertEqual(labels_for(back_hundreds, "zh")["title"], "倒着数")
        self.assertEqual(labels_for(back_hundreds, "zh_hk")["title"], "倒轉數")
        self.assertEqual(labels_for(back_hundreds, "en")["step"], 100)
        self.assertTrue(scene_problems(beat(mode="hop", start=1240, end=540, step=50)))
        self.assertTrue(scene_problems(beat(mode="hop", start=1340, end=540, step=100)))
        self.assertEqual(scene_problems(beat(mode="groups", a=20, n=6)), [])
        self.assertEqual(count_event(beat(mode="groups", a=25, n=4)), (1, 4))
        self.assertTrue(scene_problems(beat(mode="groups", a=20, n=6, b=1)))
        self.assertTrue(scene_problems(beat(mode="groups", a=6, n=2)))
        self.assertEqual(takeaway_cue_picture({"kind": "tens", "count": 243}), ("places", 2, 4, 3))
        self.assertEqual(takeaway_cue_picture({"kind": "tens", "count": 304}), ("places", 3, 0, 4))
        self.assertEqual(takeaway_cue_picture({"kind": "tens", "count": 100, "rows": True}), ("rows",))
        self.assertEqual(takeaway_cue_picture({"kind": "tens", "count": 24}), ("tens", 2, 4))
        self.assertEqual(takeaway_cue_picture({"kind": "compare", "a": 305, "b": 350}), ("compare", 305, 350, 350))
        self.assertEqual(takeaway_cue_picture({"kind": "compare", "a": 628, "b": 628}), ("compare", 628, 628, None))
        self.assertEqual(takeaway_cue_picture({"kind": "groups", "a": 20, "n": 6}), ("groups", 20, 6, 0))
        self.assertEqual(takeaway_cue_picture({"kind": "tens", "count": 2034}), ("four", 2, 0, 3, 4))
        self.assertEqual(takeaway_cue_picture({"kind": "tens", "count": 1000}), ("four", 1, 0, 0, 0))
        self.assertIsNone(takeaway_cue_picture({"kind": "tens", "count": 1000, "exchange": True}))
        self.assertEqual(takeaway_cue_picture({"kind": "compare", "a": 1000, "b": 999}), ("compare", 1000, 999, 1000))
        self.assertEqual(takeaway_cue_picture({"kind": "compare", "a": 4072, "b": 4090}), ("compare", 4072, 4090, 4090))
        self.assertEqual(takeaway_cue_picture({"kind": "tiles", "values": [1000]}), ("tiles", (1000,)))
        self.assertEqual(takeaway_cue_picture({"kind": "tiles", "values": [2040, 2400, 4002]}), ("tiles", (2040, 2400, 4002)))
        self.assertEqual(takeaway_cue_picture({"kind": "tiles", "values": [10000]}), ("tiles", (10000,)))
        self.assertIsNone(takeaway_cue_picture({"kind": "tiles", "values": [100000]}))
        six = [213, 3, 639, 305, 5, 1525]
        self.assertEqual(takeaway_cue_picture({"kind": "tiles", "values": six}), ("tiles", tuple(six)))
        self.assertEqual(
            takeaway_cue_picture({"kind": "tiles", "values": six, "split": True}),
            ("tiles", tuple(six), "split"),
        )
        self.assertIsNone(takeaway_cue_picture({"kind": "tiles", "values": [213, 3, 639], "split": True}))
        self.assertEqual(takeaway_cue_picture({"kind": "groups", "a": 250, "n": 3}), ("groups", 250, 3, 0))
        self.assertEqual(takeaway_cue_picture({"kind": "groups", "a": 500, "n": 6}), ("groups", 500, 6, 0))
        self.assertEqual(takeaway_cue_picture({"kind": "groups", "a": 1000, "n": 3}), ("groups", 1000, 3, 0))
        self.assertEqual(scene_problems(beat(mode="groups", a=200, n=1)), [])
        self.assertEqual(scene_problems(beat(mode="compare", a=1000, b=999, symbol=True)), [])
        self.assertEqual(scene_problems(beat(mode="compare", a=4072, b=4090, symbol=True)), [])
        self.assertEqual(scene_problems(beat(mode="order", a=2040, b=2400, n=4002)), [])
        self.assertEqual(labels_for(beat(mode="groups", a=500, n=6), "zh_hk")["title"], "每組都數")
        self.assertTrue(scene_problems(beat(mode="groups", a=200, n=1, b=1)))
        compared = beat(mode="compare", a=24, b=42)
        self.assertEqual(scene_problems(compared), [])
        self.assertIsNone(count_event(compared))
        self.assertTrue(scene_problems(beat(mode="compare", a=24, b=24)))
        ordered = beat(mode="order", a=24, b=40, n=42)
        self.assertEqual(scene_problems(ordered), [])
        self.assertEqual(labels_for(ordered, "en")["values"], [24, 40, 42])
        self.assertTrue(scene_problems(beat(mode="order", a=24)))
        hop = beat(mode="hop", start=38, end=41)
        self.assertEqual(scene_problems(hop), [])
        self.assertEqual(count_event(hop), (1, 4))
        self.assertEqual(count_event(beat(mode="hop", start=41, end=38)), (1, 4))
        self.assertTrue(scene_problems(beat(mode="hop", start=38, end=50)))
        groups = beat(mode="groups", a=2, n=4)
        self.assertEqual(scene_problems(groups), [])
        self.assertEqual(count_event(groups), (1, 4))
        self.assertEqual(labels_for(groups, "en")["extra"], 0)
        loose = beat(mode="groups", a=2, n=5, b=1)
        self.assertEqual(scene_problems(loose), [])
        self.assertEqual(labels_for(loose, "zh_hk")["title"], "一組一組數")
        self.assertTrue(scene_problems(beat(mode="groups", a=2, n=6, b=2)))
        self.assertTrue(scene_problems(beat(mode="nope")))

    def test_p2_lessons_keep_the_official_examples(self):
        expected = {
            "P2-NUM-01": ["lesson_hook", "number_blocks", "number_blocks", "number_blocks", "lesson_takeaway"],
            "P2-NUM-02": [
                "lesson_hook", "number_blocks", "number_blocks", "number_blocks", "number_blocks", "lesson_takeaway",
            ],
            "P2-NUM-03": ["lesson_hook", "number_blocks", "number_blocks", "number_blocks", "lesson_takeaway"],
            "P2-NUM-04": [
                "lesson_hook", "number_blocks", "number_blocks", "number_blocks", "number_blocks", "lesson_takeaway",
            ],
            "P2-NUM-05": [
                "lesson_hook", "estimate_group", "estimate_group", "estimate_group", "estimate_group", "lesson_takeaway",
            ],
            "P2-NUM-06": ["lesson_hook", "column_calc", "column_calc", "lesson_takeaway"],
            "P2-NUM-07": ["lesson_hook", "column_calc", "column_calc", "column_calc", "lesson_takeaway"],
            "P2-NUM-08": ["lesson_hook", "column_calc", "column_calc", "column_calc", "lesson_takeaway"],
            "P2-NUM-09": ["lesson_hook", "column_calc", "column_calc", "steps", "lesson_takeaway"],
            "P2-NUM-10": [
                "lesson_hook", "column_calc", "column_calc", "column_calc", "column_calc", "lesson_takeaway",
            ],
            "P2-NUM-11": ["lesson_hook", "steps", "column_calc", "steps", "column_calc", "lesson_takeaway"],
        }
        titles = {
            "P2-NUM-01": ("Build a hundred", "建立一百的概念", "建立一百的概念"),
            "P2-NUM-02": ("Read, count and notice", "读数、数数与观察", "讀數、數數與觀察"),
            "P2-NUM-03": ("Compare and order", "比较与排列", "比較與排列"),
            "P2-NUM-04": ("Count bigger groups", "以较大的组数数", "以較大的組數數"),
            "P2-NUM-05": ("Estimate then check", "先估计，再验证", "先估計，再驗證"),
            "P2-NUM-06": ("Add with exchanges", "进位加法", "進位加法"),
            "P2-NUM-07": ("Choose helpful addition pairs", "选择方便计算的加数", "選擇方便計算的加數"),
            "P2-NUM-08": ("Exchange a ten to subtract", "退位减法", "退位減法"),
            "P2-NUM-09": ("Subtract in the stated order", "按次序减去", "按次序減去"),
            "P2-NUM-10": ("Choose a calculation and explain", "选择算式并解释", "選擇算式並解釋"),
            "P2-NUM-11": ("Estimate and check results", "估算与验算", "估算與驗算"),
        }
        for name, scenes in expected.items():
            lesson = load_lesson(P2 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P2 / f"{name}.yaml"), [], name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            hook = lesson["beats"][0]
            self.assertEqual(hook.get("grade"), "P2")
            self.assertEqual(labels_for(hook, "en")["grade"], "P2")
            self.assertEqual(labels_for(hook, "zh")["grade"], "小二")
            self.assertEqual(labels_for(hook, "zh_hk")["grade"], "小二")
            cantonese = _beat_lines(lesson, "zh_hk")
            self.assertNotIn("嗎", cantonese, name)
            self.assertNotIn("吗", cantonese, name)
            self.assertNotIn("是", cantonese, name)
            self.assertNotIn("这", cantonese, name)
            self.assertNotIn("没有", cantonese, name)
        one = load_lesson(P1 / "P1-NUM-01.yaml")
        self.assertNotIn("grade", one["beats"][0])
        self.assertEqual(labels_for(one["beats"][0], "en")["grade"], "P1")
        self.assertEqual(labels_for(one["beats"][0], "zh")["grade"], "小一")
        self.assertEqual(labels_for(one["beats"][0], "zh_hk")["grade"], "小一")
        built = load_lesson(P2 / "P2-NUM-01.yaml")
        rows = next(beat for beat in built["beats"] if beat["id"] == "rows")
        self.assertEqual(takeaway_cue_picture({"kind": "tens", "count": 100, "rows": True}), ("rows",))
        self.assertEqual(rows["count"], 100)
        read = load_lesson(P2 / "P2-NUM-02.yaml")
        hops = [beat for beat in read["beats"] if beat.get("mode") == "hop"]
        self.assertEqual([(beat["start"], beat["end"]) for beat in hops], [(198, 201), (302, 299), (304, 305)])
        compared = load_lesson(P2 / "P2-NUM-03.yaml")
        self.assertEqual(
            [(beat.get("a"), beat.get("b")) for beat in compared["beats"] if beat.get("mode") == "compare"],
            [(305, 350), (628, 628)],
        )
        groups = load_lesson(P2 / "P2-NUM-04.yaml")
        self.assertEqual(
            [(beat.get("a"), beat.get("n")) for beat in groups["beats"] if beat.get("mode") == "groups"],
            [(20, 6), (25, 4), (50, 4), (100, 4)],
        )
        estimate = load_lesson(P2 / "P2-NUM-05.yaml")
        beats = [beat for beat in estimate["beats"] if beat.get("scene") == "estimate_group"]
        self.assertEqual(
            [(beat["part"], beat["reference"], beat["count"], beat["times"]) for beat in beats],
            [("ref", 50, 138, 3), ("compare", 50, 138, 3), ("check", 50, 138, 3), ("check", 100, 275, 3)],
        )
        self.assertTrue(beats[2].get("spread"))
        self.assertEqual(labels_for(beats[1], "en")["guess"], 150)
        self.assertEqual(labels_for(beats[1], "en")["estimate"], "about 150")
        self.assertEqual(labels_for(beats[1], "zh")["estimate"], "大约150")
        self.assertEqual(labels_for(beats[1], "zh_hk")["estimate"], "大約150")
        self.assertEqual(labels_for(beats[3], "en")["guess"], 300)
        self.assertEqual(labels_for(beats[2], "en")["totals"], [50, 100, 138])
        self.assertEqual(labels_for(beats[3], "en")["totals"], [100, 200, 275])
        self.assertEqual(count_event(beats[2]), (1, 3))
        self.assertEqual(count_event(beats[3]), (1, 3))
        self.assertIsNone(count_event(beats[0]))
        recap = next(beat for beat in estimate["beats"] if beat["id"] == "takeaway")
        self.assertEqual(
            labels_for(recap, "en")["cues"],
            [("groups", 50, 1, 0), ("groups", 50, 3, 0), ("tiles", (150, 138)), ("tiles", (300, 275))],
        )
        carry = load_lesson(P2 / "P2-NUM-06.yaml")
        added = [beat for beat in carry["beats"] if beat.get("scene") == "column_calc"]
        self.assertEqual(
            [(beat["op"], beat["a"], beat["b"], beat.get("c")) for beat in added],
            [("add", 248, 176, None), ("add", 126, 237, 148)],
        )
        self.assertEqual(step_count(added[0]), 4)
        self.assertEqual(labels_for(added[0], "en")["places"][0]["carry"], 1)
        self.assertEqual(labels_for(added[0], "en")["total"], 424)
        self.assertEqual(labels_for(added[1], "en")["places"][0]["carry"], 2)
        self.assertEqual(labels_for(added[1], "en")["places"][1]["carry"], 1)
        self.assertEqual(labels_for(added[1], "en")["total"], 511)
        self.assertEqual(labels_for(added[0], "zh_hk")["headers"], ["百", "十", "個"])
        self.assertEqual(labels_for(added[0], "zh")["headers"], ["百", "十", "个"])
        self.assertNotIn("個", labels_for(added[0], "zh")["title"])
        paired = load_lesson(P2 / "P2-NUM-07.yaml")
        pairs = [beat for beat in paired["beats"] if beat.get("op") == "pair"]
        self.assertEqual(
            [(beat["a"], beat["b"], beat["c"]) for beat in pairs],
            [(198, 37, 2), (49, 126, 51)],
        )
        self.assertEqual(labels_for(pairs[0], "en")["join"], [0, 2])
        self.assertEqual(labels_for(pairs[0], "en")["pair_sum"], 200)
        self.assertEqual(labels_for(pairs[0], "en")["rest"], 37)
        self.assertEqual(labels_for(pairs[0], "en")["total"], 237)
        self.assertEqual(labels_for(pairs[1], "en")["pair"], [49, 51])
        self.assertEqual(labels_for(pairs[1], "en")["pair_sum"], 100)
        self.assertEqual(labels_for(pairs[1], "en")["total"], 226)
        checked = next(beat for beat in paired["beats"] if beat["id"] == "same-order")
        self.assertEqual((checked["a"], checked["b"]), (235, 2))
        self.assertEqual(labels_for(checked, "en")["total"], 237)
        borrowed = load_lesson(P2 / "P2-NUM-08.yaml")
        taken = [beat for beat in borrowed["beats"] if beat.get("op") == "sub"]
        self.assertEqual([(beat["a"], beat["b"]) for beat in taken], [(52, 27), (80, 46)])
        ones = labels_for(taken[0], "en")["places"][0]
        self.assertEqual([(row["place"], row["new"]) for row in ones["exchange"]], [(1, 4), (0, 12)])
        self.assertEqual(ones["write"], 5)
        self.assertEqual(labels_for(taken[0], "en")["total"], 25)
        self.assertEqual(labels_for(taken[0], "zh_hk")["still"], "仲係52")
        self.assertEqual(labels_for(taken[0], "zh")["still"], "还是52")
        zero = labels_for(taken[1], "en")["places"][0]
        self.assertEqual([(row["place"], row["new"]) for row in zero["exchange"]], [(1, 7), (0, 10)])
        self.assertEqual(labels_for(taken[1], "en")["total"], 34)
        back = next(beat for beat in borrowed["beats"] if beat["id"] == "check")
        self.assertEqual((back["op"], back["a"], back["b"]), ("add", 46, 34))
        self.assertEqual(labels_for(back, "en")["total"], 80)
        ordered = load_lesson(P2 / "P2-NUM-09.yaml")
        chain = [beat for beat in ordered["beats"] if beat.get("op") == "sub"]
        self.assertEqual([(beat["a"], beat["b"]) for beat in chain], [(82, 37), (45, 18)])
        self.assertEqual(labels_for(chain[0], "en")["total"], 45)
        self.assertEqual(labels_for(chain[1], "en")["total"], 27)
        contrast = next(beat for beat in ordered["beats"] if beat["id"] == "contrast")
        self.assertEqual(contrast["layout"], "rows")
        self.assertEqual(
            (contrast["step1_en"], contrast["step2_en"], contrast["step3_en"]),
            ("12 - 5 - 3 = 4", "5 - 3 = 2", "12 - 2 = 10"),
        )
        self.assertNotIn("estimate_group", [beat.get("scene") for beat in ordered["beats"]])
        stories = load_lesson(P2 / "P2-NUM-10.yaml")
        told = [beat for beat in stories["beats"] if beat.get("scene") == "column_calc"]
        self.assertEqual(
            [(beat["op"], beat["a"], beat["b"], beat.get("c")) for beat in told],
            [("add", 125, 236, 147), ("sub", 72, 28, None), ("sub", 44, 19, None), ("sub", 63, 38, None)],
        )
        self.assertEqual(
            [labels_for(beat, "en")["total"] for beat in told],
            [508, 44, 25, 25],
        )
        rough = load_lesson(P2 / "P2-NUM-11.yaml")
        self.assertFalse(any(beat.get("scene") == "estimate_group" for beat in rough["beats"]))
        checked_sum = [beat for beat in rough["beats"] if beat.get("scene") == "column_calc"]
        self.assertEqual(
            [(beat["op"], beat["a"], beat["b"]) for beat in checked_sum],
            [("add", 287, 196), ("sub", 81, 39)],
        )
        self.assertEqual(labels_for(checked_sum[0], "en")["total"], 483)
        self.assertEqual(labels_for(checked_sum[1], "en")["total"], 42)
        bound = next(beat for beat in rough["beats"] if beat["id"] == "bound")
        self.assertEqual(bound["step1_en"], "300 + 200 = 500")
        about = next(beat for beat in rough["beats"] if beat["id"] == "about-forty")
        self.assertEqual(about["step1_en"], "80 - 40 = 40")
        for name in ("P2-NUM-06", "P2-NUM-07", "P2-NUM-08", "P2-NUM-09", "P2-NUM-10", "P2-NUM-11"):
            lesson = load_lesson(P2 / f"{name}.yaml")
            trad = _beat_lines(lesson, "zh_hk")
            leaked = sorted({ch for ch in trad if ch in LEAK})
            self.assertEqual(leaked, [], f"{name} {trad}")
            for beat in lesson["beats"]:
                if beat.get("visual") != "animated":
                    continue
                traditional = _label_text(labels_for(beat, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)






    def test_thousands_lessons_keep_the_official_examples(self):
        titles = {
            "P2-NUM-24": ("Ten hundreds make a thousand", "十个百是一千", "十個百是一千"),
            "P2-NUM-25": ("Read and write four-digit numbers", "读写四位数", "讀寫四位數"),
            "P2-NUM-26": ("Cross 1000 and notice odd or even", "跨越1000及分辨单双数", "跨越1000及分辨單雙數"),
            "P2-NUM-27": ("Count in larger groups", "以较大组别数数", "以較大組別數數"),
            "P2-NUM-28": ("Compare and order four-digit numbers", "比较及排列四位数", "比較及排列四位數"),
        }
        for name, title in titles.items():
            lesson = load_lesson(P2 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P2 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertEqual(lesson["beats"][0].get("grade"), "P2")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(beat.get(key) or "")
                for beat in lesson["beats"]
                for key in beat
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        thousand = load_lesson(P2 / "P2-NUM-24.yaml")
        self.assertEqual(
            [(beat.get("mode"), beat.get("count"), beat.get("exchange"), beat.get("focus"))
             for beat in thousand["beats"] if beat.get("scene") == "number_blocks"],
            [("tens", 1000, True, None), ("tens", 2034, None, "thousands"), ("tens", 3204, None, "hundreds")],
        )
        read = load_lesson(P2 / "P2-NUM-25.yaml")
        self.assertEqual(
            [(beat.get("mode"), beat.get("n"), beat.get("count"), beat.get("also"))
             for beat in read["beats"] if beat.get("scene") == "number_blocks"],
            [("numeral", 1008, None, None), ("tens", None, 2040, 3006), ("numeral", 9000, None, 9999)],
        )
        cross = load_lesson(P2 / "P2-NUM-26.yaml")
        hops = [beat for beat in cross["beats"] if beat.get("mode") == "hop"]
        self.assertEqual(
            [(beat["start"], beat["end"], beat.get("step")) for beat in hops],
            [(998, 1001, None), (1001, 998, None), (1240, 540, 100)],
        )
        pairs = [beat["n"] for beat in cross["beats"] if beat.get("scene") == "pair_counters"]
        self.assertEqual(pairs, [2, 5, 0])
        groups = load_lesson(P2 / "P2-NUM-27.yaml")
        self.assertEqual(
            [(beat.get("a"), beat.get("n")) for beat in groups["beats"] if beat.get("mode") == "groups"],
            [(250, 3), (500, 6), (1000, 3)],
        )
        compared = load_lesson(P2 / "P2-NUM-28.yaml")
        self.assertEqual(
            [(beat.get("a"), beat.get("b"), beat.get("symbol"))
             for beat in compared["beats"] if beat.get("mode") == "compare"],
            [(1000, 999, True), (4072, 4090, True)],
        )
        ordered = next(beat for beat in compared["beats"] if beat.get("mode") == "order")
        self.assertEqual((ordered["a"], ordered["b"], ordered["n"]), (2040, 2400, 4002))

    def test_twenty_is_two_full_frames(self):
        beat = dict(THIRTEEN, count=20)
        labels = labels_for(beat, "zh_hk")
        self.assertEqual(labels["equation"], ["20", "=", "10", "+", "10"])
        self.assertEqual(labels["one_ten"], "兩個十")
        self.assertEqual(labels_for(beat, "zh")["one_ten"], "两个十")
        self.assertEqual(scene_problems(beat), [])

    def test_five_digit_lessons_keep_the_official_examples(self):
        titles = {
            "P3-NUM-01": ("Build ten thousand", "组成一万", "組成一萬"),
            "P3-NUM-02": ("Read, write and keep zero places", "读写五位数与零占位", "讀寫五位數與零佔位"),
            "P3-NUM-03": ("Count across ten thousand", "跨过一万顺数与倒数", "跨過一萬順數與倒數"),
            "P3-NUM-04": ("Use ones to decide odd or even", "用个位判断单双数", "用個位判斷單雙數"),
            "P3-NUM-05": ("Compare from the highest place", "从最高位比较", "從最高位比較"),
        }
        for name, title in titles.items():
            lesson = load_lesson(P3 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P3 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(beat.get(key) or "")
                for beat in lesson["beats"]
                for key in beat
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        built = load_lesson(P3 / "P3-NUM-01.yaml")
        self.assertEqual(
            [(beat.get("mode"), beat.get("count"), beat.get("exchange"), beat.get("focus"))
             for beat in built["beats"] if beat.get("scene") == "number_blocks"],
            [("tens", 10000, True, None), ("tens", 42613, None, "ten_thousands"),
             ("tens", 23418, None, "ten_thousands"), ("tens", 76125, None, "ten_thousands")],
        )
        read = load_lesson(P3 / "P3-NUM-02.yaml")
        self.assertEqual(
            [(beat.get("mode"), beat.get("n"), beat.get("count"), beat.get("also"))
             for beat in read["beats"] if beat.get("scene") == "number_blocks"],
            [("numeral", 50206, None, None), ("numeral", 50206, None, 5026),
             ("tens", None, 61042, None), ("numeral", 40509, None, 4509)],
        )
        cross = load_lesson(P3 / "P3-NUM-03.yaml")
        hops = [beat for beat in cross["beats"] if beat.get("mode") == "hop"]
        self.assertEqual(
            [(beat["start"], beat["end"], beat.get("step")) for beat in hops],
            [(9997, 10001, None), (13250, 9250, 1000), (9996, 10000, None), (12620, 8620, 1000)],
        )
        odd = load_lesson(P3 / "P3-NUM-04.yaml")
        self.assertEqual(
            [beat["n"] for beat in odd["beats"] if beat.get("scene") == "number_blocks"],
            [51024, 68031, 31042],
        )
        self.assertEqual(
            [beat["n"] for beat in odd["beats"] if beat.get("scene") == "pair_counters"],
            [4, 1, 7],
        )
        compared = load_lesson(P3 / "P3-NUM-05.yaml")
        self.assertEqual(
            [(beat.get("a"), beat.get("b"), beat.get("symbol"))
             for beat in compared["beats"] if beat.get("mode") == "compare"],
            [(46152, 46812, True), (42617, 46217, True)],
        )
        ordered = next(beat for beat in compared["beats"] if beat.get("mode") == "order")
        self.assertEqual((ordered["a"], ordered["b"], ordered["n"]), (52170, 52701, 52710))
        repair = next(beat for beat in read["beats"] if beat.get("id") == "takeaway")
        chips = [cue.get("values") for cue in repair["cues"] if cue.get("kind") == "tiles"]
        self.assertEqual(chips, [[5026], [4509, 40509]])

        self.assertEqual(NumberBlocks().problems({
            "mode": "tens", "count": 10000, "exchange": True,
        }), [])
        self.assertEqual(labels_for({
            "visual": "animated", "scene": "number_blocks", "mode": "tens", "count": 10000, "exchange": True,
        }, "en")["title"], "Ten thousands")
        self.assertEqual(labels_for({
            "visual": "animated", "scene": "number_blocks", "mode": "tens", "count": 42613, "focus": "ten_thousands",
        }, "zh")["places"], ["万", "千", "百", "十", "个"])
        self.assertEqual(labels_for({
            "visual": "animated", "scene": "number_blocks", "mode": "tens", "count": 42613,
        }, "zh_hk")["places"], ["萬", "千", "百", "十", "個"])
        self.assertEqual(count_event({
            "visual": "animated", "scene": "number_blocks", "mode": "tens", "count": 42613,
        }), (0, 4))
        self.assertEqual(count_event({
            "visual": "animated", "scene": "number_blocks", "mode": "hop", "start": 13250, "end": 9250, "step": 1000,
        }), (1, 5))
        self.assertEqual(takeaway_cue_picture({"kind": "tens", "count": 42613}), ("five", 4, 2, 6, 1, 3))
        self.assertEqual(takeaway_cue_picture({"kind": "tens", "count": 10000}), ("five", 1, 0, 0, 0, 0))
        self.assertIsNone(takeaway_cue_picture({"kind": "tens", "count": 10000, "exchange": True}))
        self.assertEqual(takeaway_cue_picture({"kind": "compare", "a": 46152, "b": 46812}), ("compare", 46152, 46812, 46812))
        self.assertTrue(NumberBlocks().problems({
            "mode": "tens", "count": 4261, "focus": "ten_thousands",
        }))
        self.assertTrue(LessonHook().problems({
            "motif": "ten_frame", "grade": "P4",
            "title_en": "Tens", "title_zh": "十", "title_zh_hk": "十",
        }))
        self.assertEqual(labels_for({
            "visual": "animated", "scene": "lesson_hook", "motif": "ten_frame", "grade": "P3",
            "title_en": "Build ten thousand", "title_zh": "组成一万", "title_zh_hk": "組成一萬",
        }, "en")["grade"], "P3")
        self.assertEqual(labels_for({
            "visual": "animated", "scene": "lesson_hook", "motif": "ten_frame",
            "title_en": "Tens", "title_zh": "十", "title_zh_hk": "十",
        }, "zh")["grade"], "小一")
        self.assertNotIn("grade", LessonHook().parameters({
            "visual": "animated", "scene": "lesson_hook", "motif": "ten_frame",
            "title_en": "Tens",
        }))
        self.assertEqual(LessonHook().parameters({
            "visual": "animated", "scene": "lesson_hook", "motif": "ten_frame", "grade": "P2",
            "title_en": "Build a hundred",
        })["grade"], "P2")
        self.assertEqual(LessonHook().parameters({
            "visual": "animated", "scene": "lesson_hook", "motif": "ten_frame", "grade": "P3",
            "title_en": "Build ten thousand",
        })["grade"], "P3")
        # A four-digit count keeps the older four place headings.
        self.assertEqual(labels_for({
            "visual": "animated", "scene": "number_blocks", "mode": "tens", "count": 2034,
        }, "en")["places"], ["1000", "100", "10", "1"])

    def test_column_mul_and_p3_multiply_lessons(self):
        split = column_mul_plan(32, 3)
        self.assertEqual(split["product"], 96)
        self.assertEqual(split["tens"], 30)
        self.assertEqual(split["ones"], 2)
        self.assertEqual(split["tens_product"], 90)
        self.assertEqual(split["ones_product"], 6)
        self.assertEqual([row["write"] for row in split["places"]], [6, 9])
        carry = column_mul_plan(28, 4)
        self.assertEqual(carry["product"], 112)
        self.assertEqual(carry["places"][0]["raw"], 32)
        self.assertEqual(carry["places"][0]["write"], 2)
        self.assertEqual(carry["places"][0]["carry"], 3)
        self.assertEqual(carry["places"][1]["raw"], 11)
        self.assertEqual(carry["extra"], [1])
        zero = column_mul_plan(206, 4)
        self.assertEqual(zero["product"], 824)
        self.assertEqual(zero["places"][1]["digit"], 0)
        self.assertEqual(zero["places"][1]["write"], 2)
        four = column_mul_plan(364, 4)
        self.assertEqual(four["product"], 1456)
        self.assertEqual(four["width"], 4)
        self.assertEqual(four["extra"], [1])
        self.assertEqual(column_mul_plan(37, 4)["ones_tens"], 2)
        self.assertEqual(column_mul_plan(26, 3)["product"], 78)
        self.assertEqual(column_mul_plan(21, 4)["product"], 84)
        self.assertEqual(column_mul_plan(42, 2)["product"], 84)
        self.assertEqual(column_mul_plan(213, 3)["product"], 639)
        self.assertEqual(column_mul_plan(305, 5)["product"], 1525)

        spoken = {
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.", "s4_en": "Four.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。", "s4_zh": "四。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。", "s4_zh_hk": "四。",
        }

        def beat(**extra):
            row = {"visual": "animated", "scene": "column_mul"}
            row.update(extra)
            n = step_count(row)
            for key, value in spoken.items():
                if int(key[1]) <= n:
                    row[key] = value
            return row

        self.assertEqual(scene_problems(beat(mode="split", a=32, b=3)), [])
        self.assertEqual(step_count(beat(mode="split", a=32, b=3)), 3)
        self.assertEqual(step_count(beat(mode="column", a=32, b=3)), 3)
        self.assertEqual(step_count(beat(mode="column", a=206, b=4)), 4)
        self.assertEqual(step_count(beat(mode="column", a=364, b=4)), 4)
        self.assertEqual(labels_for(beat(mode="column", a=364, b=4), "en")["headers"], ["Th", "H", "T", "O"])
        self.assertEqual(labels_for(beat(mode="column", a=206, b=4), "zh")["headers"], ["百", "十", "个"])
        self.assertEqual(labels_for(beat(mode="split", a=32, b=3), "zh_hk")["title"], "分成十和個")
        self.assertIn("column_mul mode must be split, column, swap, or ones.", scene_problems(beat(mode="times", a=32, b=3)))
        self.assertIn("column_mul needs a from 10 to 999.", scene_problems(beat(mode="column", a=4, b=3)))
        self.assertIn("column_mul needs b from 1 to 9.", scene_problems(beat(mode="column", a=32, b=12)))
        self.assertIn("column_mul split is for a two-digit number.", scene_problems(beat(mode="split", a=206, b=4)))
        self.assertEqual(scene_problems({
            "visual": "animated", "scene": "column_calc", "op": "add", "a": 23, "b": 14,
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
        }), [])
        self.assertNotIn("column_mul", str(REGISTRY["column_calc"].problems({
            "op": "mul", "a": 32, "b": 3,
        })))

        titles = {
            "P3-NUM-06": ("Split into tens and ones", "分成十和个", "分成十和個"),
            "P3-NUM-07": ("Exchange while multiplying", "乘法中的进位交换", "乘法中的進位交換"),
            "P3-NUM-08": ("Three digits, zeros and new places", "三位数、零与新的数位", "三位數、零與新的數位"),
        }
        scenes = {
            "P3-NUM-06": [
                "lesson_hook", "column_mul", "column_mul", "column_mul",
                "column_mul", "column_mul", "steps", "lesson_takeaway",
            ],
            "P3-NUM-07": [
                "lesson_hook", "column_mul", "column_mul", "column_mul",
                "column_mul", "steps", "lesson_takeaway",
            ],
            "P3-NUM-08": [
                "lesson_hook", "column_mul", "column_mul", "column_mul",
                "column_mul", "steps", "lesson_takeaway",
            ],
        }
        for name, title in titles.items():
            lesson = load_lesson(P3 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P3 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes[name], name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        split_lesson = load_lesson(P3 / "P3-NUM-06.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("a"), item.get("b"))
             for item in split_lesson["beats"] if item.get("scene") == "column_mul"],
            [("split", 32, 3), ("column", 32, 3), ("swap", 32, 3), ("split", 21, 4), ("split", 42, 2)],
        )
        carry_lesson = load_lesson(P3 / "P3-NUM-07.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("a"), item.get("b"))
             for item in carry_lesson["beats"] if item.get("scene") == "column_mul"],
            [("column", 28, 4), ("ones", 28, 4), ("column", 26, 3), ("ones", 37, 4)],
        )
        three_lesson = load_lesson(P3 / "P3-NUM-08.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("a"), item.get("b"))
             for item in three_lesson["beats"] if item.get("scene") == "column_mul"],
            [("column", 206, 4), ("column", 364, 4), ("column", 213, 3), ("column", 305, 5)],
        )

    def test_p3_grouping_story_and_estimate_lessons(self):
        titles = {
            "P3-NUM-09": ("Choose a helpful grouping", "选择方便的分组", "選擇方便的分組"),
            "P3-NUM-10": ("Choose a calculation for the story", "为情境选择算式", "為情境選擇算式"),
            "P3-NUM-11": ("Estimate, calculate and explain", "先估计，再计算和解释", "先估計，再計算和解釋"),
        }
        scenes = {
            "P3-NUM-09": [
                "lesson_hook", "equal_groups", "equal_groups", "steps", "steps",
                "steps", "steps", "steps", "lesson_takeaway",
            ],
            "P3-NUM-10": [
                "lesson_hook", "steps", "column_mul", "steps", "steps",
                "column_mul", "column_mul", "steps", "lesson_takeaway",
            ],
            "P3-NUM-11": [
                "lesson_hook", "number_blocks", "column_mul", "column_mul", "steps",
                "steps", "steps", "steps", "column_mul", "lesson_takeaway",
            ],
        }
        for name, title in titles.items():
            lesson = load_lesson(P3 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P3 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes[name], name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        grouping = load_lesson(P3 / "P3-NUM-09.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("groups"), item.get("each"), item.get("action"))
             for item in grouping["beats"] if item.get("scene") == "equal_groups"],
            [("groups", 2, 3, None), ("sentence", 6, 5, "story")],
        )
        story = load_lesson(P3 / "P3-NUM-10.yaml")
        packs = next(item for item in story["beats"] if item.get("id") == "five-packs")
        self.assertEqual(packs.get("step1_en"), "Pack 24")
        self.assertEqual(packs.get("step5_en"), "Pack 24")
        self.assertEqual(
            [(item.get("mode"), item.get("a"), item.get("b"))
             for item in story["beats"] if item.get("scene") == "column_mul"],
            [("column", 24, 5), ("column", 18, 4), ("column", 23, 5)],
        )
        estimate = load_lesson(P3 / "P3-NUM-11.yaml")
        compared = next(item for item in estimate["beats"] if item.get("scene") == "number_blocks")
        self.assertEqual((compared.get("mode"), compared.get("a"), compared.get("b"), compared.get("symbol")),
                         ("compare", 297, 300, True))
        self.assertEqual(
            [(item.get("mode"), item.get("a"), item.get("b"))
             for item in estimate["beats"] if item.get("scene") == "column_mul"],
            [("column", 300, 3), ("column", 297, 3), ("column", 412, 2)],
        )
        self.assertEqual(column_mul_plan(24, 5)["product"], 120)
        self.assertEqual(column_mul_plan(18, 4)["product"], 72)
        self.assertEqual(column_mul_plan(23, 5)["product"], 115)
        self.assertEqual(column_mul_plan(300, 3)["product"], 900)
        self.assertEqual(column_mul_plan(297, 3)["product"], 891)
        self.assertEqual(column_mul_plan(412, 2)["product"], 824)

    def test_column_div_and_p3_division_lessons(self):
        share = column_div_plan(68, 2)
        self.assertEqual(share["quotient"], 34)
        self.assertEqual(share["remainder"], 0)
        self.assertTrue(share["share_ok"])
        self.assertEqual([row["write"] for row in share["steps"]], [3, 4])
        exchange = column_div_plan(72, 3)
        self.assertEqual(exchange["quotient"], 24)
        self.assertEqual(exchange["steps"][0]["left"], 1)
        self.assertEqual(exchange["steps"][1]["current"], 12)
        zero = column_div_plan(432, 4)
        self.assertEqual(zero["quotient"], 108)
        self.assertEqual(zero["written"][1], 0)
        self.assertEqual(zero["quot_digits"], 3)
        lead = column_div_plan(156, 3)
        self.assertEqual(lead["quotient"], 52)
        self.assertIsNone(lead["written"][2])
        rem = column_div_plan(257, 6)
        self.assertEqual(rem["quotient"], 42)
        self.assertEqual(rem["remainder"], 5)
        self.assertEqual(rem["product"], 252)
        self.assertEqual(rem["check"], 257)
        self.assertEqual(column_div_plan(84, 2)["quotient"], 42)
        self.assertEqual(column_div_plan(96, 3)["quotient"], 32)
        self.assertEqual(column_div_plan(78, 3)["quotient"], 26)
        self.assertEqual(column_div_plan(615, 3)["quotient"], 205)
        self.assertEqual(column_div_plan(615, 3)["written"][1], 0)
        self.assertEqual(column_div_plan(79, 3)["remainder"], 1)
        self.assertEqual(column_div_plan(326, 4)["quotient"], 81)
        self.assertEqual(column_div_plan(326, 4)["remainder"], 2)

        spoken = {
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.", "s4_en": "Four.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。", "s4_zh": "四。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。", "s4_zh_hk": "四。",
        }

        def beat(**extra):
            row = {"visual": "animated", "scene": "column_div"}
            row.update(extra)
            n = step_count(row)
            for key, value in spoken.items():
                if int(key[1]) <= n:
                    row[key] = value
            return row

        self.assertEqual(scene_problems(beat(mode="share", a=68, b=2)), [])
        self.assertEqual(step_count(beat(mode="share", a=68, b=2)), 3)
        self.assertEqual(step_count(beat(mode="column", a=72, b=3)), 3)
        self.assertEqual(step_count(beat(mode="column", a=432, b=4)), 4)
        self.assertEqual(step_count(beat(mode="column", a=156, b=3)), 3)
        self.assertEqual(step_count(beat(mode="column", a=257, b=6)), 3)
        self.assertEqual(labels_for(beat(mode="column", a=432, b=4), "en")["headers"], ["H", "T", "O"])
        self.assertEqual(labels_for(beat(mode="column", a=68, b=2), "zh")["headers"], ["十", "个"])
        self.assertEqual(labels_for(beat(mode="share", a=68, b=2), "zh_hk")["title"], "平分十和個")
        self.assertIn("column_div mode must be share, column, check, or unfinished.", scene_problems(beat(mode="times", a=68, b=2)))
        self.assertIn("column_div needs a from 10 to 999.", scene_problems(beat(mode="column", a=4, b=3)))
        self.assertIn("column_div needs b from 1 to 9.", scene_problems(beat(mode="column", a=68, b=12)))
        self.assertIn("column_div share needs every place to divide with no leftover.", scene_problems(beat(mode="share", a=72, b=3)))
        self.assertIn("column_div unfinished needs a remainder that is not smaller than b.", scene_problems(beat(mode="unfinished", a=257, b=6, q=42, r=5)))
        self.assertEqual(scene_problems(beat(mode="unfinished", a=257, b=6, q=41, r=11)), [])
        self.assertEqual(scene_problems({
            "visual": "animated", "scene": "share_groups", "mode": "share", "part": "fair",
            "n": 12, "d": 3,
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
        }), [])
        self.assertNotIn("column_div", str(REGISTRY["column_mul"].problems({
            "mode": "column", "a": 32, "b": 3,
        })))

        titles = {
            "P3-NUM-12": ("Share tens and ones", "平分十和个", "平分十和個"),
            "P3-NUM-13": ("Exchange and keep zero places", "交换并保留商的零位", "交換並保留商的零位"),
            "P3-NUM-14": ("Remainders and a check", "余数与验算", "餘數與驗算"),
        }
        scenes = {
            "P3-NUM-12": [
                "lesson_hook", "column_div", "column_div", "steps",
                "column_div", "column_div", "steps", "lesson_takeaway",
            ],
            "P3-NUM-13": [
                "lesson_hook", "column_div", "column_div", "column_div",
                "column_div", "column_div", "steps", "lesson_takeaway",
            ],
            "P3-NUM-14": [
                "lesson_hook", "column_div", "column_div", "column_div",
                "column_div", "column_div", "steps", "lesson_takeaway",
            ],
        }
        for name, title in titles.items():
            lesson = load_lesson(P3 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P3 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes[name], name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        share_lesson = load_lesson(P3 / "P3-NUM-12.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("a"), item.get("b"))
             for item in share_lesson["beats"] if item.get("scene") == "column_div"],
            [("share", 68, 2), ("column", 68, 2), ("column", 84, 2), ("column", 96, 3)],
        )
        hands_on = next(item for item in share_lesson["beats"] if item["id"] == "hands-on")
        self.assertEqual(hands_on["step1_zh_hk"], "用十同一擺出68")
        self.assertEqual(hands_on["s1_zh_hk"], "用十同一擺出68。")
        self.assertNotIn("一般", hands_on["step1_zh_hk"] + hands_on["s1_zh_hk"])
        exchange_lesson = load_lesson(P3 / "P3-NUM-13.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("a"), item.get("b"))
             for item in exchange_lesson["beats"] if item.get("scene") == "column_div"],
            [("column", 72, 3), ("column", 432, 4), ("column", 156, 3), ("column", 78, 3), ("column", 615, 3)],
        )
        rem_lesson = load_lesson(P3 / "P3-NUM-14.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("a"), item.get("b"), item.get("q"), item.get("r"))
             for item in rem_lesson["beats"] if item.get("scene") == "column_div"],
            [
                ("column", 257, 6, None, None),
                ("check", 257, 6, None, None),
                ("unfinished", 257, 6, 41, 11),
                ("column", 79, 3, None, None),
                ("column", 326, 4, None, None),
            ],
        )
        rem_takeaway = next(item for item in rem_lesson["beats"] if item["id"] == "takeaway")
        self.assertEqual(
            takeaway_cue_picture(rem_takeaway["cues"][-1]),
            ("tiles", (79, 26, 1, 326, 81, 2), "split"),
        )

    def test_column_calc_wide_is_opt_in_and_mixed_calc_orders_the_steps(self):
        spoken = {
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s4_en": "Four.", "s5_en": "Five.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s4_zh": "四。", "s5_zh": "五。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
            "s4_zh_hk": "四。", "s5_zh_hk": "五。",
        }

        def column(**extra):
            row = {"visual": "animated", "scene": "column_calc"}
            row.update(extra)
            n = step_count(row)
            for key, value in spoken.items():
                if int(key[1]) <= n:
                    row[key] = value
            return row

        plain = column(op="add", a=248, b=176)
        self.assertEqual(scene_problems(plain), [])
        self.assertNotIn("wide", scene_spec(plain, "en"))
        self.assertEqual(labels_for(plain, "en")["headers"], ["H", "T", "O"])
        self.assertIn(
            "column_calc addition stays within 999.",
            scene_problems(column(op="add", a=600, b=600)),
        )
        self.assertIn(
            "column_calc subtraction needs 0 <= b <= a <= 999.",
            scene_problems(column(op="sub", a=4052, b=1768)),
        )
        wide_add = column(op="add", a=1256, b=2341, wide=True)
        self.assertEqual(scene_problems(wide_add), [])
        self.assertEqual(step_count(wide_add), 5)
        self.assertEqual(labels_for(wide_add, "en")["headers"], ["Th", "H", "T", "O"])
        self.assertEqual(labels_for(wide_add, "zh")["headers"], ["千", "百", "十", "个"])
        self.assertEqual(labels_for(wide_add, "zh_hk")["headers"], ["千", "百", "十", "個"])
        self.assertEqual(scene_spec(wide_add, "en")["wide"], True)
        across = column_calc_plan("sub", [4052, 1768], True)
        self.assertEqual(across["width"], 4)
        self.assertEqual(across["total"], 2284)
        self.assertEqual(
            [(row["place"], row["new"]) for row in across["places"][1]["exchange"]],
            [(3, 3), (2, 9), (1, 14)],
        )
        chained = column(op="chain", a=4052, b=1768, c=839, signs="-+", wide=True)
        self.assertEqual(scene_problems(chained), [])
        self.assertEqual(labels_for(chained, "en")["first"], 2284)
        self.assertEqual(labels_for(chained, "en")["final"], 3123)

        def mixed(**extra):
            row = {
                "visual": "animated", "scene": "mixed_calc",
                "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
                "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
                "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
            }
            row.update(extra)
            return row

        grouped = mixed(mode="brackets", a=18, b=6, c=3, inner="+", outer="×", group="left")
        self.assertEqual(scene_problems(grouped), [])
        self.assertEqual(labels_for(grouped, "en")["mid"], 24)
        self.assertEqual(labels_for(grouped, "en")["total"], 72)
        right = mixed(mode="brackets", a=48, b=16, c=8, inner="+", outer="-", group="right")
        self.assertEqual(labels_for(right, "zh_hk")["total"], 24)
        twins = mixed(mode="twins", a=2, b=3, c=4, d=2, left="+", right="+", join="×")
        self.assertEqual(labels_for(twins, "en")["total"], 30)
        compare = mixed(mode="compare", a=18, b=6, c=3)
        self.assertEqual(labels_for(compare, "en")["plain_total"], 36)
        self.assertEqual(labels_for(compare, "en")["grouped_total"], 72)
        priority = mixed(mode="priority", a=45, b=12, c=3, op="+")
        self.assertEqual(labels_for(priority, "zh")["product"], 36)
        self.assertEqual(labels_for(priority, "zh")["total"], 81)
        products = mixed(mode="products", a=24, b=3, c=16, d=2, op="-")
        self.assertEqual(labels_for(products, "en")["total"], 40)
        self.assertIn(
            "mixed_calc mode must be brackets, twins, compare, priority, or products.",
            scene_problems(mixed(mode="divide", a=8, b=2, c=2)),
        )

        titles = {
            "P3-NUM-18": ("Add and subtract through four digits", "四位数加减", "四位數加減"),
            "P3-NUM-19": ("Use brackets to say what comes first", "用括号表示先算什么", "用括號表示先算甚麼"),
            "P3-NUM-20": ("Multiply before adding or subtracting", "先乘后加减", "先乘後加減"),
        }
        for name, title in titles.items():
            lesson = load_lesson(P3 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P3 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            self.assertIn("什么", lesson["title_zh"] if name == "P3-NUM-19" else "什么")
            if name == "P3-NUM-19":
                self.assertNotIn("甚么", lesson["title_zh"])
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
            takeaway = next(item for item in lesson["beats"] if item["id"] == "takeaway")
            for cue in takeaway.get("cues") or []:
                values = cue.get("values") or []
                self.assertLessEqual(len(values), 4, name)

    def test_fraction_model_is_opt_in_and_p3_fraction_lessons(self):
        spoken = {
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }

        def fraction(**extra):
            row = {"visual": "animated", "scene": "fraction_model"}
            row.update(spoken)
            row.update(extra)
            return row

        equal = fraction(mode="equal", widths=[1, 1], marked=1, numerals=False)
        self.assertEqual(scene_problems(equal), [])
        self.assertEqual(step_count(equal), 3)
        self.assertEqual(labels_for(equal, "en")["answer"], "")
        self.assertFalse(labels_for(equal, "en")["numerals"])
        asked = fraction(mode="equal", widths=[1, 1], marked=1, numerals=False, ask=True)
        self.assertEqual(labels_for(asked, "en")["answer"], "Yes")
        self.assertEqual(labels_for(asked, "zh")["answer"], "是")
        self.assertEqual(labels_for(asked, "zh_hk")["answer"], "係")
        unequal = fraction(mode="equal", widths=[1, 3], marked=1, numerals=False, ask=True)
        self.assertEqual(labels_for(unequal, "en")["answer"], "No")
        self.assertEqual(labels_for(unequal, "zh_hk")["answer"], "唔係")
        sheets = fraction(mode="equal", widths=[1, 1], also_widths=[1, 1], marked=1, numerals=False)
        self.assertEqual(scene_problems(sheets), [])
        marked = fraction(mode="mark", parts=4, marked=3)
        self.assertEqual(scene_problems(marked), [])
        self.assertEqual(labels_for(marked, "en")["answer"], "3/4")
        self.assertEqual(labels_for(fraction(mode="mark", parts=3, marked=1), "en")["answer"], "1/3")
        whole_set = fraction(mode="set", total=12, marked=3)
        self.assertEqual(scene_problems(whole_set), [])
        self.assertEqual(labels_for(whole_set, "en")["answer"], "3/12")
        smaller = fraction(mode="set", total=12, marked=3, also_total=6)
        self.assertEqual(scene_problems(smaller), [])
        self.assertEqual(fraction_model_plan(smaller)["also_total"], 6)
        none = fraction(mode="bounds", parts=5, marked=0, kind="bar")
        self.assertEqual(labels_for(none, "en")["answer"], "Zero")
        self.assertEqual(labels_for(none, "zh_hk")["answer"], "零")
        full = fraction(mode="bounds", parts=5, marked=5, kind="set")
        self.assertEqual(labels_for(full, "en")["answer"], "One whole")
        self.assertEqual(labels_for(full, "zh_hk")["answer"], "一個整體")
        overlay = fraction(mode="overlay", a_marked=1, a_parts=2, b_marked=2, b_parts=4, c_marked=3, c_parts=6)
        self.assertEqual(scene_problems(overlay), [])
        self.assertTrue(fraction_model_plan(overlay)["triple"])
        self.assertEqual(labels_for(overlay, "en")["answer"], "")
        asked_overlay = fraction(
            mode="overlay", a_marked=1, a_parts=2, b_marked=2, b_parts=4, c_marked=3, c_parts=6, ask=True,
        )
        self.assertEqual(labels_for(asked_overlay, "en")["answer"], "Yes")
        mismatch = fraction(mode="overlay", a_marked=1, a_parts=3, b_marked=3, b_parts=6, ask=True)
        self.assertEqual(labels_for(mismatch, "en")["answer"], "No")
        mixed = fraction(mode="set", total=12, marked=3, mix=True)
        self.assertEqual(scene_problems(mixed), [])
        self.assertTrue(fraction_model_plan(mixed)["mix"])
        compare = fraction(mode="compare", a_marked=1, a_parts=5, b_marked=3, b_parts=5)
        self.assertEqual(scene_problems(compare), [])
        self.assertFalse(fraction_model_plan(compare)["equivalent"])
        joined = fraction(mode="join", parts=8, a=2, b=3)
        self.assertEqual(scene_problems(joined), [])
        self.assertEqual(labels_for(joined, "en")["answer"], "5")
        self.assertNotIn("c", fraction_model_plan(joined))
        self.assertNotIn("c", REGISTRY["fraction_model"].parameters(joined))
        triple = fraction(mode="join", parts=6, a=1, b=2, c=2)
        self.assertEqual(scene_problems(triple), [])
        self.assertEqual(fraction_model_plan(triple)["joined"], 5)
        self.assertEqual(labels_for(triple, "en")["answer"], "5")
        self.assertIn(
            "fraction_model mode join has a missing or out-of-range picture.",
            scene_problems(fraction(mode="join", parts=6, a=1, b=2, c=4)),
        )
        removed = fraction(mode="remove", parts=8, marked=5, removed=2)
        self.assertEqual(scene_problems(removed), [])
        self.assertEqual(labels_for(removed, "en")["answer"], "3")
        self.assertNotIn("removed_b", fraction_model_plan(removed))
        self.assertNotIn("removed_b", REGISTRY["fraction_model"].parameters(removed))
        two_groups = fraction(mode="remove", parts=8, marked=7, removed=2, removed_b=3)
        self.assertEqual(scene_problems(two_groups), [])
        self.assertEqual(fraction_model_plan(two_groups)["left"], 2)
        self.assertEqual(labels_for(two_groups, "en")["answer"], "2")
        self.assertIn(
            "fraction_model mode remove has a missing or out-of-range picture.",
            scene_problems(fraction(mode="remove", parts=8, marked=7, removed=2, removed_b=6)),
        )
        self.assertIn(
            "fraction_model mode must be equal, mark, set, bounds, overlay, compare, join, or remove.",
            scene_problems(fraction(mode="shade", parts=4, marked=1)),
        )
        self.assertIn(
            "fraction_model mode equal has a missing or out-of-range picture.",
            scene_problems(fraction(mode="equal", widths=[1], marked=1)),
        )
        self.assertIn(
            "fraction_model mode bounds has a missing or out-of-range picture.",
            scene_problems(fraction(mode="bounds", parts=5, marked=2, kind="bar")),
        )
        self.assertNotIn("fraction_model", str(REGISTRY["part_whole"].problems({"a": 3, "b": 2})))
        kept = REGISTRY["part_whole"].parameters({"a": 3, "b": 2})
        self.assertEqual(kept, {"a": 3, "b": 2})
        self.assertNotIn("mode", kept)
        self.assertEqual(
            REGISTRY["fraction_model"].parameters(equal)["widths"],
            [1, 1],
        )
        self.assertNotIn("also_widths", REGISTRY["fraction_model"].parameters(equal))

        titles = {
            "P3-NUM-24": ("Name the whole and equal parts", "指出整体与相等部分", "指出整體與相等部分"),
            "P3-NUM-25": ("Read and write parts of one object", "读写一个物件的分数", "讀寫一個物件的分數"),
            "P3-NUM-26": ("One whole can be a set", "一组物件也可作整体", "一組物件也可作整體"),
            "P3-NUM-27": ("None and all: zero and one", "没有与全部：零和一", "沒有與全部：零和一"),
            "P3-NUM-28": ("Different partitions, same fraction", "不同等分，相同分数", "不同等分，相同分數"),
        }
        scenes = {
            "P3-NUM-24": [
                "lesson_hook", "fraction_model", "fraction_model", "fraction_model",
                "fraction_model", "fraction_model", "fraction_model", "fraction_model",
                "steps", "lesson_takeaway",
            ],
            "P3-NUM-25": [
                "lesson_hook", "fraction_model", "fraction_model", "steps",
                "fraction_model", "fraction_model", "steps", "lesson_takeaway",
            ],
            "P3-NUM-26": [
                "lesson_hook", "fraction_model", "fraction_model", "fraction_model",
                "fraction_model", "fraction_model", "steps", "lesson_takeaway",
            ],
            "P3-NUM-27": [
                "lesson_hook", "fraction_model", "fraction_model", "fraction_model",
                "fraction_model", "fraction_model", "fraction_model", "steps",
                "lesson_takeaway",
            ],
            "P3-NUM-28": [
                "lesson_hook", "fraction_model", "fraction_model", "fraction_model",
                "steps", "fraction_model", "fraction_model", "steps", "lesson_takeaway",
            ],
        }
        for name, title in titles.items():
            lesson = load_lesson(P3 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P3 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes[name], name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
            takeaway = next(item for item in lesson["beats"] if item["id"] == "takeaway")
            for cue in takeaway.get("cues") or []:
                values = cue.get("values") or []
                self.assertLessEqual(len(values), 4, name)
        halves = load_lesson(P3 / "P3-NUM-24.yaml")
        spoken_halves = "".join(
            str(item.get(key) or "")
            for item in halves["beats"]
            for key in item
            if str(key).startswith("s")
        )
        self.assertNotIn("/", spoken_halves)
        self.assertEqual(
            [(item.get("mode"), item.get("widths"), item.get("marked"), item.get("numerals"))
             for item in halves["beats"] if item.get("scene") == "fraction_model"],
            [
                ("equal", [1, 1], 0, False),
                ("equal", [1, 1], 1, False),
                ("equal", [1, 3], 1, False),
                ("equal", [1, 1], 1, False),
                ("equal", [1, 1], 1, False),
                ("equal", [1, 1], 1, False),
                ("equal", [1, 3], 1, False),
            ],
        )
        objects = load_lesson(P3 / "P3-NUM-25.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("parts"), item.get("marked"))
             for item in objects["beats"] if item.get("scene") == "fraction_model"],
            [("mark", 4, 3), ("mark", 4, 2), ("mark", 4, 3), ("mark", 3, 1)],
        )
        sets = load_lesson(P3 / "P3-NUM-26.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("total"), item.get("marked"), item.get("also_total"))
             for item in sets["beats"] if item.get("scene") == "fraction_model"],
            [("set", 12, 3, None), ("set", 12, 3, None), ("set", 12, 3, 6), ("set", 12, 3, None), ("set", 6, 2, None)],
        )
        bounds = load_lesson(P3 / "P3-NUM-27.yaml")
        self.assertEqual(
            [(item.get("mode"), item.get("parts"), item.get("marked"), item.get("kind"))
             for item in bounds["beats"] if item.get("scene") == "fraction_model"],
            [
                ("bounds", 5, 0, "bar"),
                ("bounds", 5, 5, "bar"),
                ("bounds", 8, 0, "set"),
                ("bounds", 8, 8, "set"),
                ("bounds", 5, 0, "bar"),
                ("bounds", 5, 5, "set"),
            ],
        )
        same = load_lesson(P3 / "P3-NUM-28.yaml")
        self.assertEqual(
            [(item.get("a_marked"), item.get("a_parts"), item.get("b_marked"), item.get("b_parts"),
              item.get("c_marked"), item.get("c_parts"))
             for item in same["beats"] if item.get("scene") == "fraction_model"],
            [
                (1, 2, 2, 4, None, None),
                (1, 2, 2, 4, 3, 6),
                (1, 2, 1, 4, None, None),
                (1, 2, 2, 4, None, None),
                (1, 3, 3, 6, None, None),
            ],
        )

    def test_count_objects_validation_and_timing(self):
        good = {
            "visual": "animated",
            "scene": "count_objects",
            "mode": "count",
            "count": 5,
            "s1_en": "Point once.",
            "s2_en": "One. Two. Three. Four. Five.",
            "s3_en": "Five.",
            "s1_zh": "点一次。",
            "s2_zh": "一。",
            "s3_zh": "五个。",
            "s1_zh_hk": "指一次。",
            "s2_zh_hk": "一。",
            "s3_zh_hk": "五個。",
        }
        self.assertEqual(scene_problems(good), [])
        self.assertEqual(labels_for(good, "en")["answer"], "5")
        self.assertEqual(labels_for(good, "zh_hk")["note"], "最後嘅數")
        self.assertIn("mode", scene_problems(dict(good, mode="scatter"))[0])
        self.assertTrue(scene_problems(dict(good, mode="zero", count=5)))
        empty = dict(good, mode="zero", count=0)
        self.assertEqual(scene_problems(empty), [])
        self.assertEqual(labels_for(empty, "zh_hk")["answer"], "0")
        self.assertEqual(labels_for(empty, "zh_hk")["title"], "空盤")
        _pages, holds, _plan, still_idx, _how = pages_for_animated(
            good, "Point once. One. Two. Three. Four. Five. Five.", 6.0, "en", None, False
        )
        durs = step_durations(holds, still_idx, 3)
        self.assertEqual(len(durs), 3)
        self.assertAlmostEqual(sum(durs), 6.0, places=6)

    def test_number_track_validation_crossing_and_timing(self):
        beat = {
            "visual": "animated",
            "scene": "number_track",
            "low": 0,
            "high": 20,
            "start": 12,
            "end": 9,
            "s1_en": "Can we cross ten?",
            "s2_en": "Twelve. Eleven. Ten. Nine.",
            "s3_en": "Yes. Nine.",
            "s1_zh": "能跨过十吗？",
            "s2_zh": "十二。",
            "s3_zh": "可以。",
            "s1_zh_hk": "可唔可以跨過十呀？",
            "s2_zh_hk": "十二。",
            "s3_zh_hk": "可以。",
        }
        self.assertEqual(scene_problems(beat), [])
        self.assertTrue(crosses_ten(12, 9))
        self.assertTrue(crosses_ten(9, 12))
        self.assertFalse(crosses_ten(20, 17))
        labels = labels_for(beat, "zh_hk")
        self.assertEqual(labels["title"], "倒轉數")
        self.assertEqual(labels["cross"], "跨過十")
        self.assertEqual(labels["answer"], "9")
        onward = dict(beat, start=9, end=12)
        self.assertEqual(labels_for(onward, "en")["title"], "Count on")
        self.assertEqual(labels_for(onward, "zh")["step"], "多一个")
        self.assertFalse(labels_for(dict(beat, start=20, end=17), "en")["cross"])
        self.assertTrue(any("different" in msg for msg in scene_problems(dict(beat, end=12))))
        self.assertTrue(scene_problems(dict(beat, start=21)))
        self.assertTrue(scene_problems(dict(beat, high=80)))
        _pages, holds, _plan, still_idx, _how = pages_for_animated(
            beat, "Can we cross ten? Twelve. Eleven. Ten. Nine. Yes. Nine.", 7.5, "en", None, False
        )
        durs = step_durations(holds, still_idx, 3)
        self.assertEqual(len(durs), 3)
        self.assertAlmostEqual(sum(durs), 7.5, places=6)
        self.assertTrue(all(d > 0 for d in durs))

    def test_takeaway_cues_do_not_fall_back_to_the_default_track(self):
        """A named line picture is never the track placeholder, and an unknown one is an error."""
        self.assertEqual(DEFAULT_TRACK_CUES[0], (9, 10, 11, 12))
        self.assertEqual(DEFAULT_TRACK_CUES[2], DEFAULT_TRACK_CUES[3])
        pictures = [
            takeaway_cue_picture({"kind": "tens", "count": 24}),
            takeaway_cue_picture({"kind": "compare", "a": 24, "b": 42}),
            takeaway_cue_picture({"kind": "tens_mark", "rods": 4}),
            takeaway_cue_picture({"kind": "tiles", "values": [39, 40]}),
            takeaway_cue_picture({"kind": "pairs", "n": 5, "extra": 1}),
            takeaway_cue_picture({"kind": "counters", "n": 12}),
        ]
        self.assertEqual(pictures[0], ("tens", 2, 4))
        self.assertEqual(pictures[1], ("compare", 24, 42, 42))
        for picture in pictures:
            self.assertIsNotNone(picture)
            self.assertNotIn(picture, DEFAULT_TRACK_CUES)
            if picture[0] == "tiles":
                self.assertNotIn(picture[1], DEFAULT_TRACK_CUES)
        self.assertIsNone(takeaway_cue_picture({"kind": "track"}))
        self.assertIsNone(takeaway_cue_picture({"kind": "placeholder"}))
        plain = {
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "track",
            "s1_en": "One.",
            "s2_en": "Two.",
            "s3_en": "Three.",
            "s4_en": "Four.",
            "s1_zh": "一。",
            "s2_zh": "二。",
            "s3_zh": "三。",
            "s4_zh": "四。",
            "s1_zh_hk": "一。",
            "s2_zh_hk": "二。",
            "s3_zh_hk": "三。",
            "s4_zh_hk": "四。",
        }
        self.assertEqual(scene_problems(plain), [])
        self.assertNotIn("cues", labels_for(plain, "en"))
        bad = dict(plain, cues=[{"kind": "placeholder"}, {"kind": "tens", "count": 24}, {"kind": "tens", "count": 40}, {"kind": "tens", "count": 4}])
        messages = scene_problems(bad)
        self.assertTrue(any("must not fall back to the default track" in msg for msg in messages))
        self.assertNotIn("cues", labels_for(bad, "en"))


    def test_estimate_group_keeps_the_tens_path_and_opens_a_reference_path(self):
        """11–29 still guesses by tens. A reference of 50 or 100 counts trays."""
        from scene_registry import scene_spec

        def spoken(**extra):
            row = {
                "visual": "animated",
                "scene": "estimate_group",
                "s1_en": "One.",
                "s1_zh": "一。",
                "s1_zh_hk": "一。",
            }
            row.update(extra)
            return row

        pile = spoken(part="pile", count=23)
        self.assertEqual(step_count(pile), 1)
        self.assertEqual(scene_problems(pile), [])
        self.assertEqual(
            labels_for(pile, "en"),
            {"title": "About how many?", "count": 23, "tens": 2, "ones": 3, "guess": 20, "part": "pile"},
        )
        self.assertEqual(labels_for(pile, "zh")["title"], "大约有多少个？")
        self.assertEqual(labels_for(pile, "zh_hk")["title"], "大約有幾多個呀？")
        spec = scene_spec(spoken(part="count", count=23), "en")
        self.assertEqual(
            {key: spec[key] for key in ("count", "tens", "ones", "guess", "part")},
            {"count": 23, "tens": 2, "ones": 3, "guess": 20, "part": "count"},
        )
        self.assertNotIn("reference", spec)
        self.assertNotIn("reference", spec["labels"])
        self.assertEqual(count_event(spoken(part="count", count=11)), (0, 2))
        self.assertEqual(count_event(spoken(part="count", count=29)), (0, 11))
        self.assertIsNone(count_event(spoken(part="guess", count=23)))
        for bad in (10, 20, 30, 50, 138):
            self.assertTrue(scene_problems(spoken(part="count", count=bad)), bad)
        self.assertTrue(scene_problems(spoken(part="rods", count=23)))
        self.assertTrue(any(
            "11 to 29" in msg for msg in scene_problems(spoken(part="count", count=20))
        ))

        def larger(**extra):
            row = spoken(
                s2_en="Two.", s3_en="Three.",
                s2_zh="二。", s3_zh="三。",
                s2_zh_hk="二。", s3_zh_hk="三。",
                reference=50, count=138, times=3, part="check",
            )
            row.update(extra)
            return row

        check = larger()
        self.assertEqual(step_count(check), 3)
        self.assertEqual(scene_problems(check), [])
        self.assertEqual(labels_for(check, "en")["guess"], 150)
        self.assertEqual(labels_for(check, "en")["totals"], [50, 100, 138])
        self.assertEqual(labels_for(check, "zh")["title"], "分组来数")
        self.assertEqual(labels_for(check, "zh_hk")["title"], "分組嚟數")
        self.assertEqual(count_event(check), (1, 3))
        self.assertEqual(scene_problems(larger(part="ref")), [])
        self.assertEqual(scene_problems(larger(part="compare")), [])
        self.assertEqual(scene_problems(larger(part="spread")), [])
        self.assertIsNone(count_event(larger(part="compare")))
        wide = larger(reference=100, count=275)
        self.assertEqual(labels_for(wide, "en")["guess"], 300)
        self.assertEqual(labels_for(wide, "en")["totals"], [100, 200, 275])
        self.assertEqual(scene_problems(larger(reference=100, count=548, times=5)), [])
        self.assertTrue(scene_problems(larger(reference=40)))
        self.assertTrue(scene_problems(larger(reference=50, count=23)))
        self.assertTrue(scene_problems(larger(reference=50, count=1000)))
        self.assertTrue(scene_problems(larger(reference=100, count=601)))
        self.assertTrue(scene_problems(larger(times=1)))
        self.assertTrue(scene_problems(larger(times=7)))
        self.assertTrue(scene_problems(larger(part="pile")))
        self.assertTrue(scene_problems(larger(part="ref", spread=True)))
        spec = scene_spec(larger(spread=True), "en")
        self.assertEqual(spec["reference"], 50)
        self.assertEqual(spec["guess"], 150)
        self.assertTrue(spec["spread"])
        self.assertTrue(spec["labels"]["spread"])









    def test_money_change_and_share_groups_keep_the_official_numbers(self):
        change = self._spoken(
            scene="money_change", part="change",
            paid=[10, 0], price=[3, 80], regroup=[9, 100], left=[6, 20],
        )
        self.assertEqual(scene_problems(change), [])
        rows = labels_for(change, "en")["rows"]
        self.assertEqual(rows[2]["lines"][0]["dollars"], 6)
        self.assertEqual(rows[2]["lines"][0]["cents"], 20)
        self.assertTrue(rows[1]["lines"][0]["gold"])
        self.assertEqual(rows[1]["lines"][0]["note"], "1 dollar = 100 cents")
        self.assertEqual(labels_for(change, "zh_hk")["rows"][1]["lines"][0]["note"], "1元 = 100分")
        for row in rows:
            for line in row["lines"]:
                self.assertEqual(line["unit_gap"], "word", line)
        self.assertNotIn("unit_gap", labels_for(change, "zh")["rows"][0]["lines"][0])
        self.assertTrue(scene_problems(self._spoken(
            scene="money_change", part="change",
            paid=[10, 0], price=[3, 80], regroup=[8, 200], left=[6, 20],
        )))
        count = self._spoken(
            scene="money_change", part="count",
            price=[3, 80], hops=[[0, 20], [6, 0]], paid=[10, 0],
        )
        self.assertEqual(scene_problems(count), [])
        paid = labels_for(count, "zh")["rows"][2]["lines"][0]
        self.assertEqual((paid["dollars"], paid["cents"]), (10, 0))
        self.assertEqual(paid["sign"], "+ 6元")
        hop = labels_for(count, "en")["rows"][1]["lines"][0]
        self.assertEqual(hop["sign"], "+ 20 cents.")
        self.assertEqual(hop["unit_gap"], "word")
        self.assertEqual(labels_for(count, "en")["rows"][2]["lines"][0]["sign"], "+ 6 dollars.")
        spend = self._spoken(
            scene="money_change", part="spend",
            start=[20, 0], first=[6, 70], after=[13, 30],
            regroup=[12, 130], second=[4, 50], left=[8, 80],
        )
        self.assertEqual(scene_problems(spend), [])
        left = labels_for(spend, "en")["rows"][2]["lines"][1]
        self.assertEqual((left["dollars"], left["cents"]), (8, 80))
        self.assertTrue(labels_for(spend, "zh_hk")["rows"][1]["lines"][0]["gold"])
        self.assertTrue(scene_problems(self._spoken(
            scene="money_change", part="spend",
            start=[20, 0], first=[6, 70], after=[13, 30],
            regroup=[12, 130], second=[4, 50], left=[8, 70],
        )))
        fair = self._spoken(scene="share_groups", mode="share", part="fair", n=12, d=3)
        self.assertEqual(scene_problems(fair), [])
        shared = labels_for(fair, "en")
        self.assertEqual((shared["each"], shared["groups"], shared["left"]), (4, 3, 0))
        self.assertEqual(shared["equation"], "12 ÷ 3 = 4")
        left_share = self._spoken(scene="share_groups", mode="share", part="left", n=14, d=3)
        self.assertEqual(scene_problems(left_share), [])
        aside = labels_for(left_share, "zh_hk")
        self.assertEqual((aside["each"], aside["left"]), (4, 2))
        self.assertEqual(aside["equation"], "")
        self.assertEqual(aside["aside"], "唔夠再分")
        grouped = self._spoken(scene="share_groups", mode="group", part="fair", n=12, d=3)
        self.assertEqual(labels_for(grouped, "zh")["equation"], "12 ÷ 3 = 4")
        self.assertEqual(labels_for(grouped, "en")["groups"], 4)
        loose = self._spoken(scene="share_groups", mode="group", part="left", n=14, d=3)
        self.assertEqual(scene_problems(loose), [])
        self.assertEqual(labels_for(loose, "en")["aside"], "Not a full group")
        self.assertEqual(labels_for(loose, "zh_hk")["line_b"], "剩2個")
        self.assertTrue(scene_problems(self._spoken(
            scene="share_groups", mode="share", part="fair", n=14, d=3,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="share_groups", mode="group", part="left", n=12, d=3,
        )))
        self.assertEqual(scene_problems(self._spoken(
            scene="coin_row", part="show", coins=[10, 20, 50], focus=0,
        )), [])

    def test_p2_num_33_to_36_change_and_share_lessons(self):
        titles = {
            "P2-NUM-33": ("Give change in dollars and cents", "用元和分找赎", "用元和分找贖"),
            "P2-NUM-34": ("Estimate, calculate and compare", "估算、计算及比较", "估算、計算及比較"),
            "P2-NUM-35": ("Share equally: how many in each?", "平均分配：每份多少？", "平均分配：每份多少？"),
            "P2-NUM-36": ("Make groups: how many groups?", "按每组数分组：有多少组？", "按每組數分組：有多少組？"),
        }
        scenes = {
            "P2-NUM-33": ["lesson_hook", "money_change", "money_change", "money_change", "steps", "lesson_takeaway"],
            "P2-NUM-34": [
                "lesson_hook", "steps", "column_calc", "steps", "column_calc", "steps", "steps", "lesson_takeaway",
            ],
            "P2-NUM-35": ["lesson_hook", "share_groups", "share_groups", "steps", "lesson_takeaway"],
            "P2-NUM-36": ["lesson_hook", "share_groups", "share_groups", "steps", "lesson_takeaway"],
        }
        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "是", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
        money = load_lesson(P2 / "P2-NUM-33.yaml")
        ruler = next(beat for beat in money["beats"] if beat["id"] == "ruler")
        self.assertEqual(labels_for(ruler, "en")["rows"][2]["lines"][0]["cents"], 20)
        buys = next(beat for beat in money["beats"] if beat["id"] == "two-buys")
        self.assertEqual(labels_for(buys, "en")["rows"][2]["lines"][1]["dollars"], 8)
        self.assertTrue(labels_for(buys, "zh")["rows"][1]["lines"][0]["gold"])
        estimate = load_lesson(P2 / "P2-NUM-34.yaml")
        exact = next(beat for beat in estimate["beats"] if beat["id"] == "exact")
        self.assertNotIn("heads", exact)
        self.assertNotIn("pace", exact)
        self.assertEqual(exact.get("lead"), "columns")
        self.assertEqual(labels_for(exact, "en")["total"], 502)
        self.assertEqual(labels_for(exact, "en")["title"], "Write the columns")
        self.assertEqual(labels_for(exact, "zh")["title"], "写成竖式")
        self.assertEqual(labels_for(exact, "zh_hk")["title"], "寫成直式")
        self.assertNotIn("Exchange", labels_for(exact, "en")["title"])
        plain = self._spoken(scene="column_calc", op="sub", a=798, b=296)
        self.assertEqual(labels_for(plain, "en")["title"], "Exchange first")
        self.assertEqual(labels_for(plain, "zh")["title"], "先退位")
        borrowed = self._spoken(scene="column_calc", op="sub", a=52, b=27, lead="columns")
        self.assertTrue(scene_problems(borrowed))
        self.assertEqual(
            labels_for(self._spoken(scene="column_calc", op="sub", a=52, b=27), "en")["title"],
            "Exchange first",
        )
        mixed = next(beat for beat in estimate["beats"] if beat["id"] == "mixed")
        self.assertEqual((labels_for(mixed, "en")["first"], labels_for(mixed, "en")["final"]), (404, 501))
        order = next(beat for beat in estimate["beats"] if beat["id"] == "same-order")
        self.assertIn("198", order["s3_en"])
        self.assertIn("97", order["s3_zh_hk"])
        share = load_lesson(P2 / "P2-NUM-35.yaml")
        twelve = next(beat for beat in share["beats"] if beat["id"] == "twelve")
        fourteen = next(beat for beat in share["beats"] if beat["id"] == "fourteen")
        self.assertEqual(labels_for(twelve, "en")["each"], 4)
        self.assertEqual(labels_for(fourteen, "en")["left"], 2)
        self.assertNotIn("remainder", _beat_lines(share, "en").lower())
        self.assertNotIn("餘數", _beat_lines(share, "zh_hk"))
        group = load_lesson(P2 / "P2-NUM-36.yaml")
        made = next(beat for beat in group["beats"] if beat["id"] == "twelve")
        loose = next(beat for beat in group["beats"] if beat["id"] == "fourteen")
        self.assertEqual(labels_for(made, "en")["groups"], 4)
        self.assertEqual(labels_for(loose, "zh_hk")["aside"], "唔夠一組")
        self.assertNotIn("餘數", _beat_lines(group, "zh_hk"))


    def test_p2_num_29_to_32_follow_the_change_lessons(self):
        titles = {
            "P2-NUM-29": ("Exchange hundreds, tens and ones", "百、十、个的交换", "百、十、個的交換"),
            "P2-NUM-30": ("Exchange across a zero", "跨过零来交换", "跨過零來交換"),
            "P2-NUM-31": ("Work from left to right", "由左至右运算", "由左至右運算"),
            "P2-NUM-32": ("Explain two changes", "解释两次变化", "解釋兩次變化"),
        }
        scenes = {
            "P2-NUM-29": ["lesson_hook", "column_calc", "column_calc", "steps", "lesson_takeaway"],
            "P2-NUM-30": ["lesson_hook", "column_calc", "column_calc", "column_calc", "steps", "lesson_takeaway"],
            "P2-NUM-31": [
                "lesson_hook", "column_calc", "column_calc", "column_calc", "column_calc", "steps", "lesson_takeaway",
            ],
            "P2-NUM-32": ["lesson_hook", "column_calc", "column_calc", "steps", "steps", "lesson_takeaway"],
        }
        for name, expected in scenes.items():
            lesson = load_lesson(P2 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P2 / f"{name}.yaml"), [], name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            hook = lesson["beats"][0]
            self.assertEqual(hook.get("grade"), "P2", name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "是", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
        borrow = load_lesson(P2 / "P2-NUM-29.yaml")
        column = next(beat for beat in borrow["beats"] if beat["id"] == "four-three-two")
        self.assertEqual((column["a"], column["b"], column.get("pace")), (432, 187, None))
        self.assertEqual(column["heads"], "places")
        self.assertEqual(labels_for(column, "en")["total"], 245)
        self.assertEqual(labels_for(column, "zh")["headers"][1], "十位")
        check = next(beat for beat in borrow["beats"] if beat["id"] == "check")
        self.assertEqual(labels_for(check, "en")["total"], 432)
        self.assertEqual(check.get("hold"), "rest")
        self.assertEqual(step_count(check), 5)
        self.assertIn("432", check["s4_en"])
        self.assertIn("187", check["s5_en"])
        self.assertTrue(check["s5_zh"].startswith("差加上187"))
        self.assertIn("187", check["s5_zh_hk"])
        zeros = load_lesson(P2 / "P2-NUM-30.yaml")
        five = next(beat for beat in zeros["beats"] if beat["id"] == "five-hundred")
        six = next(beat for beat in zeros["beats"] if beat["id"] == "six-hundred")
        self.assertEqual(five["pace"], "hops")
        self.assertEqual(column_hop_script([five["a"], five["b"]])[1]["digits"], [0, 10, 4])
        self.assertEqual(column_hop_script([six["a"], six["b"]])[2]["digits"], [12, 9, 5])
        self.assertEqual(labels_for(six, "en")["total"], 424)
        back = next(beat for beat in zeros["beats"] if beat["id"] == "check")
        self.assertEqual(labels_for(back, "en")["total"], 602)
        mixed = load_lesson(P2 / "P2-NUM-31.yaml")
        chains = [beat for beat in mixed["beats"] if beat.get("op") == "chain"]
        self.assertEqual(
            [(beat["signs"], beat["a"], beat["b"], beat["c"]) for beat in chains],
            [("+-", 256, 167, 196), ("-+", 600, 265, 147), ("++", 120, 130, 110), ("--", 800, 226, 185)],
        )
        self.assertEqual(
            [(labels_for(beat, "en")["first"], labels_for(beat, "en")["final"]) for beat in chains],
            [(423, 227), (335, 482), (250, 360), (574, 389)],
        )
        stories = load_lesson(P2 / "P2-NUM-32.yaml")
        told = [beat for beat in stories["beats"] if beat.get("op") == "chain"]
        self.assertEqual(labels_for(told[0], "zh")["tag1"], "借走")
        self.assertEqual(labels_for(told[0], "zh_hk")["tag2"], "還返")
        self.assertEqual(labels_for(told[0], "en")["final"], 543)
        self.assertEqual(labels_for(told[1], "zh_hk")["unit"], "張")
        self.assertEqual((labels_for(told[1], "en")["first"], labels_for(told[1], "en")["final"]), (431, 164))
        earlier = load_lesson(P2 / "P2-NUM-06.yaml")
        added = next(beat for beat in earlier["beats"] if beat.get("scene") == "column_calc")
        self.assertNotIn("heads", added)
        self.assertEqual(labels_for(added, "zh")["headers"], ["百", "十", "个"])


    def test_p1_lessons_validate_and_keep_traditional_labels(self):
        expected = {
            "P1-NUM-01": ["lesson_hook", "count_objects", "count_objects", "count_objects", "lesson_takeaway"],
            "P1-NUM-02": ["lesson_hook", "one_ten", "ten_and_ones", "ten_and_ones", "lesson_takeaway"],
            "P1-NUM-03": ["lesson_hook", "number_track", "number_track", "number_track", "lesson_takeaway"],
            "P1-NUM-04": ["lesson_hook", "ordinal_row", "ordinal_row", "ordinal_row", "lesson_takeaway"],
            "P1-NUM-05": ["lesson_hook", "pair_counters", "pair_counters", "pair_counters", "lesson_takeaway"],
            "P1-NUM-06": ["lesson_hook", "part_whole", "part_whole", "part_whole", "lesson_takeaway"],
            "P1-NUM-07": ["lesson_hook", "part_whole", "part_whole", "part_whole", "lesson_takeaway"],
            "P1-NUM-08": [
                "lesson_hook", "part_whole", "part_whole", "part_whole", "part_whole", "lesson_takeaway",
            ],
            "P1-NUM-09": [
                "lesson_hook", "part_whole", "number_track", "number_track", "lesson_takeaway",
            ],
            "P1-NUM-10": [
                "lesson_hook", "part_whole", "part_whole", "part_whole", "lesson_takeaway",
            ],
            "P1-NUM-11": [
                "lesson_hook", "part_whole", "part_whole", "part_whole", "lesson_takeaway",
            ],
            "P1-NUM-12": [
                "lesson_hook",
                "part_whole", "part_whole", "part_whole", "part_whole", "part_whole", "part_whole",
                "lesson_takeaway",
            ],
            "P1-NUM-13": [
                "lesson_hook", "number_blocks", "number_blocks", "number_blocks", "lesson_takeaway",
            ],
            "P1-NUM-14": [
                "lesson_hook", "number_blocks", "number_blocks", "number_blocks", "lesson_takeaway",
            ],
            "P1-NUM-15": [
                "lesson_hook", "number_blocks", "number_blocks", "number_blocks", "lesson_takeaway",
            ],
            "P1-NUM-16": [
                "lesson_hook", "number_blocks", "number_blocks", "number_blocks", "lesson_takeaway",
            ],
            "P1-NUM-17": [
                "lesson_hook", "number_blocks", "number_blocks", "number_blocks", "lesson_takeaway",
            ],
            "P1-NUM-18": [
                "lesson_hook",
                "estimate_group", "estimate_group", "estimate_group", "estimate_group", "estimate_group",
                "lesson_takeaway",
            ],
            "P1-NUM-19": [
                "lesson_hook", "ordinal_row", "ordinal_row", "ordinal_row", "lesson_takeaway",
            ],
            "P1-NUM-20": [
                "lesson_hook", "pair_counters", "pair_counters", "number_blocks", "lesson_takeaway",
            ],
            "P1-NUM-21": [
                "lesson_hook", "row_match", "row_match", "row_match", "row_match",
                "row_match", "row_match", "lesson_takeaway",
            ],
            "P1-NUM-22": [
                "lesson_hook", "place_sum", "place_sum", "lesson_takeaway",
            ],
            "P1-NUM-23": [
                "lesson_hook", "place_sum", "place_sum", "place_sum", "lesson_takeaway",
            ],
            "P1-NUM-24": [
                "lesson_hook", "place_sum", "place_sum", "place_sum", "lesson_takeaway",
            ],
            "P1-SHP-01": [
                "lesson_hook", "shape_line", "shape_line", "shape_line", "lesson_takeaway",
            ],
            "P1-SHP-02": [
                "lesson_hook", "flat_shape", "flat_shape", "flat_shape", "flat_shape", "lesson_takeaway",
            ],
            "P1-SHP-03": [
                "lesson_hook", "shape_join", "shape_join", "shape_join", "lesson_takeaway",
            ],
            "P1-SHP-04": [
                "lesson_hook", "solid_shape", "solid_shape", "solid_shape", "lesson_takeaway",
            ],
            "P1-SHP-05": [
                "lesson_hook", "solid_shape", "solid_shape", "solid_shape", "solid_shape", "lesson_takeaway",
            ],
            "P1-SHP-06": [
                "lesson_hook", "solid_shape", "solid_shape", "solid_shape", "solid_shape", "lesson_takeaway",
            ],
            "P1-SHP-07": [
                "lesson_hook", "object_place", "object_place", "object_place", "object_place", "lesson_takeaway",
            ],
            "P1-SHP-08": [
                "lesson_hook", "object_place", "object_place", "object_place", "object_place", "lesson_takeaway",
            ],
            "P1-SHP-09": [
                "lesson_hook", "object_place", "object_place", "object_place", "object_place", "lesson_takeaway",
            ],
            "P1-EVY-01": [
                "lesson_hook", "measure_line", "measure_line", "measure_line", "lesson_takeaway",
            ],
            "P1-EVY-02": [
                "lesson_hook", "measure_line", "measure_line", "measure_line", "lesson_takeaway",
            ],
            "P1-EVY-03": [
                "lesson_hook", "measure_line", "measure_line", "measure_line", "lesson_takeaway",
            ],
            "P1-EVY-04": [
                "lesson_hook", "measure_line", "measure_line", "measure_line", "lesson_takeaway",
            ],
            "P1-EVY-05": [
                "lesson_hook", "measure_line", "measure_line", "measure_line", "lesson_takeaway",
            ],
            "P1-EVY-06": [
                "lesson_hook", "measure_line", "measure_line", "measure_line", "lesson_takeaway",
            ],
            "P1-EVY-07": [
                "lesson_hook", "coin_row", "coin_row", "coin_row", "lesson_takeaway",
            ],
            "P1-EVY-08": [
                "lesson_hook", "coin_row", "coin_row", "coin_row", "lesson_takeaway",
            ],
            "P1-EVY-09": [
                "lesson_hook", "coin_row", "coin_row", "coin_row", "lesson_takeaway",
            ],
            "P1-EVY-10": [
                "lesson_hook", "day_time", "day_time", "day_time", "lesson_takeaway",
            ],
            "P1-EVY-11": [
                "lesson_hook", "day_time", "day_time", "day_time", "lesson_takeaway",
            ],
            "P1-EVY-12": [
                "lesson_hook", "day_time", "day_time", "day_time", "lesson_takeaway",
            ],
        }
        for name, visuals in expected.items():
            path = P1 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, source=path), [], name)
            got = []
            for beat in lesson["beats"]:
                got.append(beat["scene"] if beat.get("visual") == "animated" else beat.get("visual"))
            self.assertEqual(got, visuals, name)
            trad_yaml = _beat_lines(lesson, "_zh_hk") + _beat_lines(lesson, "zh_hk")
            # title_zh_hk is caught by endswith zh_hk; speech keys end with _zh_hk.
            found = sorted({ch for ch in trad_yaml if ch in LEAK})
            self.assertEqual(found, [], f"{name} yaml {trad_yaml}")
            for beat in lesson["beats"]:
                if beat.get("visual") != "animated":
                    continue
                traditional = _label_text(labels_for(beat, "zh_hk"))
                leaked = sorted({ch for ch in traditional if ch in LEAK})
                self.assertEqual(leaked, [], traditional)
                self.assertNotEqual(traditional, _label_text(labels_for(beat, "zh")))
        answers = {
            "P1-EVY-01": ("Strip 2 is longer.", "第二条更长。", "第二條長啲。"),
            "P1-EVY-02": ("Point 2 is nearer.", "点2更近。", "點2近啲。"),
            "P1-EVY-03": ("Six tiles cover the strip.", "六块砖盖满纸条。", "六塊磚蓋滿紙條。"),
            "P1-EVY-04": ("That space is one centimetre.", "这一格是一厘米。", "呢一格係一厘米。"),
            "P1-EVY-05": ("7 centimetres is longer.", "7厘米更长。", "7厘米長啲。"),
            "P1-EVY-06": ("That is about 6 centimetres.", "大约是6厘米。", "大約係6厘米。"),
            "P1-EVY-07": ("This coin says one dollar.", "这枚写着一元。", "呢枚寫住一元。"),
            "P1-EVY-08": ("It says 4 dollars and 20 cents.", "它是四元两角。", "佢係四元兩毫。"),
            "P1-EVY-09": ("Two 50 cent coins make one dollar.", "两个五角就是一元。", "兩個五毫就係一元。"),
            "P1-EVY-10": ("It is three o'clock.", "现在是三点。", "而家係三點。"),
            "P1-EVY-11": ("That is one hour.", "这是一个小时。", "呢個係一個小時。"),
            "P1-EVY-12": ("A week has seven days.", "一星期有七天。", "一個星期有七日。"),
        }
        for name, phrases in answers.items():
            lesson = load_lesson(P1 / f"{name}.yaml")
            first = lesson["beats"][1]
            spoken = " ".join(str(first.get(key) or "") for key in ("s1_en", "s2_en", "s3_en", "s1_zh", "s2_zh", "s3_zh", "s1_zh_hk", "s2_zh_hk", "s3_zh_hk"))
            for phrase in phrases:
                self.assertIn(phrase, spoken, name)
            self.assertNotIn("嗎", _beat_lines(lesson, "zh_hk"))
        two = load_lesson(P1 / "P1-NUM-02.yaml")
        twenty = next(beat for beat in two["beats"] if beat["id"] == "twenty")
        self.assertEqual(twenty["count"], 20)
        self.assertNotIn("make_ten", [beat.get("scene") for beat in two["beats"]])
        track = load_lesson(P1 / "P1-NUM-03.yaml")
        hops = [beat for beat in track["beats"] if beat.get("scene") == "number_track"]
        self.assertEqual([(b["start"], b["end"]) for b in hops], [(9, 12), (20, 17), (12, 9)])
        one = load_lesson(P1 / "P1-NUM-01.yaml")
        recap = next(beat for beat in one["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap), 4)
        self.assertEqual(count_event(recap), (0, 5))
        self.assertEqual(labels_for(recap, "en")["title"], "Count carefully")
        self.assertEqual(labels_for(recap, "zh")["title"], "逐个数清楚")
        self.assertEqual(labels_for(recap, "zh_hk")["title"], "逐個數清楚")
        self.assertEqual(
            labels_for(recap, "en")["lines"],
            [
                "Touch each one once. One, two, three, four, five.",
                "The last number tells how many. Five.",
                "Move them around. Still five.",
                "Nothing there? That is zero.",
            ],
        )
        self.assertEqual(
            labels_for(recap, "zh_hk")["lines"][0],
            "每個只係指一次。一，二，三，四，五。",
        )
        kept = next(beat for beat in two["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(kept), 4)
        self.assertEqual(count_event(kept), (3, 3))
        self.assertEqual(kept["title_en"], "Find the ten first")
        self.assertEqual(kept["title_zh"], "先找十")
        self.assertEqual(kept["title_zh_hk"], "先搵十")
        self.assertEqual(
            labels_for(kept, "en")["lines"],
            [
                "One full frame is one ten.",
                "Ten and three more make thirteen.",
                "Two full frames make twenty.",
                "Find the ten first. Then count the rest.",
            ],
        )
        self.assertEqual(labels_for(kept, "zh_hk")["lines"][3], "先搵十，再數剩低嘅。")
        three = load_lesson(P1 / "P1-NUM-03.yaml")
        still3 = next(beat for beat in three["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(still3), 3)
        self.assertEqual(still3["s1_en"], "Count on means one more each time.")
        four = load_lesson(P1 / "P1-NUM-04.yaml")
        places = [beat for beat in four["beats"] if beat.get("scene") == "ordinal_row"]
        self.assertEqual(
            [(b["mode"], b["direction"], b["n"], b["mark"]) for b in places],
            [("total", "left", 6, 3), ("ordinal", "left", 6, 3), ("ordinal", "right", 6, 3)],
        )
        self.assertEqual(count_event(places[1]), (1, 3))
        self.assertEqual(count_event(places[2]), (1, 4))
        recap = next(beat for beat in four["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap), 4)
        self.assertEqual(labels_for(recap, "en")["left"], "3rd")
        self.assertEqual(labels_for(recap, "zh_hk")["right"], "第四")
        self.assertEqual(labels_for(recap, "zh")["total"], "六")
        five = load_lesson(P1 / "P1-NUM-05.yaml")
        paired = [beat for beat in five["beats"] if beat.get("scene") == "pair_counters"]
        self.assertEqual([b["n"] for b in paired], [8, 9, 19])
        self.assertEqual(count_event(paired[0]), (1, 4))
        self.assertEqual(count_event(paired[1]), (1, 4))
        self.assertEqual(count_event(paired[2]), (1, 9))
        self.assertEqual(labels_for(paired[0], "en")["answer"], "Even")
        self.assertEqual(labels_for(paired[1], "zh")["answer"], "单数")
        self.assertEqual(labels_for(paired[1], "zh_hk")["note"], "剩低一個")
        self.assertEqual(labels_for(paired[2], "zh_hk")["pairs"][-1], "九")
        recap5 = next(beat for beat in five["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap5), 4)
        self.assertEqual(labels_for(recap5, "en")["examples"], [8, 9, 2])
        self.assertEqual(labels_for(recap5, "zh_hk")["also_word"], "十九")
        self.assertIn("?", five["beats"][0]["s1_en"])
        self.assertIn("even", paired[0]["s3_en"].lower())
        self.assertIn("odd", paired[1]["s3_en"].lower())
        six = load_lesson(P1 / "P1-NUM-06.yaml")
        parts = [beat for beat in six["beats"] if beat.get("scene") == "part_whole"]
        self.assertEqual(
            [(b.get("a"), b.get("b"), b.get("also"), b.get("cover")) for b in parts],
            [(3, 4, None, None), (3, 4, 5, None), (4, 8, None, "b")],
        )
        self.assertEqual(count_event(parts[0]), (1, 2))
        self.assertEqual(count_event(parts[1]), (1, 2))
        self.assertEqual(labels_for(parts[0], "zh")["left"], "三")
        self.assertEqual(labels_for(parts[0], "zh")["right"], "四")
        self.assertEqual(labels_for(parts[0], "en")["equation"], ["7", "=", "3", "+", "4"])
        self.assertEqual(labels_for(parts[1], "zh_hk")["also_left"], "五")
        self.assertEqual(labels_for(parts[1], "zh_hk")["also_right"], "二")
        self.assertEqual(labels_for(parts[1], "en")["also_equation"], ["7", "=", "5", "+", "2"])
        self.assertEqual(labels_for(parts[2], "en")["covered_equation"], ["12", "-", "8", "=", "4"])
        self.assertEqual(labels_for(parts[0], "zh")["title"], "两部分")
        self.assertEqual(labels_for(parts[0], "zh_hk")["title"], "兩部分")
        recap6 = next(beat for beat in six["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap6), 4)
        self.assertEqual(
            labels_for(recap6, "en")["lines"],
            [
                "Three and four make seven.",
                "Five and two make seven too.",
                "Seven stays seven.",
                "Four and eight make twelve.",
            ],
        )
        self.assertEqual(labels_for(recap6, "zh")["lines"][0], "三和四合成七。")
        self.assertEqual(labels_for(recap6, "zh_hk")["lines"][3], "四同八合成十二。")
        self.assertEqual(labels_for(recap6, "en")["title"], "Two parts make a whole")
        self.assertEqual(labels_for(recap6, "zh")["title"], "两部分合成一个整体")
        self.assertEqual(labels_for(recap6, "zh_hk")["title"], "兩部分合埋做一個")
        self.assertEqual(labels_for(recap6, "en")["bonds"], [[3, 4], [5, 2], [7], [4, 8]])
        self.assertIn("seven", parts[0]["s3_en"].lower())
        self.assertIn("four", parts[2]["s3_en"].lower())
        seven = load_lesson(P1 / "P1-NUM-07.yaml")
        swapped = [beat for beat in seven["beats"] if beat.get("scene") == "part_whole"]
        self.assertEqual(
            [(b.get("a"), b.get("b"), b.get("leave")) for b in swapped],
            [(3, 2, None), (2, 3, None), (3, 2, "b")],
        )
        self.assertEqual(count_event(swapped[0]), (1, 2))
        self.assertEqual(labels_for(swapped[0], "en")["equation"], ["5", "=", "3", "+", "2"])
        self.assertEqual(labels_for(swapped[1], "en")["equation"], ["5", "=", "2", "+", "3"])
        self.assertEqual(labels_for(swapped[1], "zh")["left"], "二")
        self.assertEqual(labels_for(swapped[1], "zh_hk")["right"], "三")
        self.assertEqual(labels_for(swapped[2], "en")["covered_equation"], ["5", "-", "2", "=", "3"])
        self.assertEqual(swapped[0]["s3_en"], "Bring the two parts together. Three and two make five. Together they make five.")
        self.assertEqual(swapped[2]["s3_en"], "Take two away, three are left.")
        self.assertEqual(swapped[2]["s3_zh"], "拿走两个，剩下三个。")
        self.assertEqual(swapped[2]["s3_zh_hk"], "拿走兩個，剩低三個。")
        recap7 = next(beat for beat in seven["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap7), 4)
        self.assertEqual(labels_for(recap7, "en")["title"], "Five stays five?")
        self.assertEqual(labels_for(recap7, "zh")["title"], "五还是五吗？")
        self.assertEqual(labels_for(recap7, "zh_hk")["title"], "五係咪仲係五？")
        self.assertEqual(
            labels_for(recap7, "en")["lines"],
            [
                "Three and two make five.",
                "Two and three make five too.",
                "Yes. Five stays five.",
                "Five minus two is three.",
            ],
        )
        self.assertEqual(labels_for(recap7, "zh")["lines"][2], "是的。五还是五。")
        self.assertEqual(labels_for(recap7, "zh_hk")["lines"][3], "五減二係三。")
        self.assertEqual(labels_for(recap7, "en")["bonds"], [[3, 2], [2, 3], [5], [3, -2]])
        self.assertEqual(labels_for(recap7, "zh_hk")["lines"][2], "係。五仲係五。")
        eight = load_lesson(P1 / "P1-NUM-08.yaml")
        zeros = [beat for beat in eight["beats"] if beat.get("scene") == "part_whole"]
        self.assertEqual(
            [(b.get("a"), b.get("b"), b.get("leave")) for b in zeros],
            [(0, 4, None), (4, 0, None), (4, 0, "b"), (4, 0, "a")],
        )
        self.assertEqual(count_event(zeros[0]), (1, 2))
        self.assertEqual(labels_for(zeros[0], "en")["equation"], ["4", "=", "0", "+", "4"])
        self.assertEqual(labels_for(zeros[1], "en")["equation"], ["4", "=", "4", "+", "0"])
        self.assertEqual(labels_for(zeros[0], "zh")["left"], "零")
        self.assertEqual(labels_for(zeros[0], "zh_hk")["right"], "四")
        self.assertEqual(labels_for(zeros[2], "en")["covered_equation"], ["4", "-", "0", "=", "4"])
        self.assertEqual(labels_for(zeros[3], "en")["covered_equation"], ["4", "-", "4", "=", "0"])
        self.assertEqual(zeros[0]["s3_en"], "Bring them together. Zero and four make four. Together they make four.")
        self.assertEqual(zeros[2]["s3_en"], "Take away zero. Four are left.")
        self.assertEqual(zeros[2]["s3_zh"], "拿走零个，剩下四个。")
        self.assertEqual(zeros[2]["s3_zh_hk"], "攞走零個，剩返四個。")
        self.assertEqual(zeros[3]["s3_en"], "Take all four away. None are left.")
        self.assertEqual(zeros[3]["s3_zh_hk"], "攞走四個，剩返零個。")
        self.assertNotIn("sum", zeros[0]["s3_en"].lower())
        self.assertNotIn("difference", zeros[3]["s3_en"].lower())
        recap8 = next(beat for beat in eight["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap8), 4)
        self.assertEqual(labels_for(recap8, "en")["title"], "What does zero change?")
        self.assertEqual(labels_for(recap8, "zh")["title"], "零改变什么？")
        self.assertEqual(labels_for(recap8, "zh_hk")["title"], "零改變咗咩？")
        self.assertEqual(
            labels_for(recap8, "en")["lines"],
            [
                "Zero and four make four.",
                "Four and zero make four too.",
                "Take zero away. Nothing changes.",
                "Take all four away. None are left.",
            ],
        )
        self.assertEqual(labels_for(recap8, "zh")["lines"][2], "拿走零个，没有改变。")
        self.assertEqual(labels_for(recap8, "zh_hk")["lines"][2], "攞走零個，冇改變。")
        self.assertEqual(labels_for(recap8, "zh_hk")["lines"][3], "攞走四個，剩返零個。")
        self.assertEqual(labels_for(recap8, "en")["bonds"], [[0, 4], [4, 0], [4], [0, -4]])
        twelve = load_lesson(P1 / "P1-NUM-12.yaml")
        parts = [beat for beat in twelve["beats"] if beat.get("scene") == "part_whole"]
        self.assertEqual(
            [(b.get("a"), b.get("b"), b.get("leave")) for b in parts],
            [(3, 2, "b"), (3, 2, None), (4, 6, "b"), (4, 6, "a"), (5, 4, "b"), (5, 4, None)],
        )
        self.assertEqual(labels_for(parts[0], "en")["covered_equation"], ["5", "-", "2", "=", "3"])
        self.assertEqual(labels_for(parts[1], "en")["equation"], ["5", "=", "3", "+", "2"])
        self.assertEqual(labels_for(parts[2], "en")["covered_equation"], ["10", "-", "6", "=", "4"])
        self.assertEqual(labels_for(parts[3], "en")["covered_equation"], ["10", "-", "4", "=", "6"])
        self.assertEqual(labels_for(parts[4], "en")["covered_equation"], ["9", "-", "4", "=", "5"])
        self.assertEqual(labels_for(parts[5], "en")["equation"], ["9", "=", "5", "+", "4"])
        self.assertEqual(parts[0]["s3_en"], "Take two away. Three are left.")
        self.assertEqual(parts[0]["s3_zh_hk"], "攞走兩個，剩返三個。")
        self.assertEqual(parts[3]["s3_zh"], "拿走四个，剩下六个。")
        self.assertEqual(parts[4]["s3_en"], "Take four away. Five are left.")
        self.assertEqual(parts[5]["s3_zh_hk"], "五加四係九。合埋係九。")
        self.assertNotIn("difference", " ".join(str(b.get("s3_en") or "") for b in twelve["beats"]).lower())
        self.assertNotIn("cannot", " ".join(str(b.get("s1_en") or "") for b in twelve["beats"]).lower())
        self.assertNotIn("嗎", _beat_lines(twelve, "zh_hk"))
        self.assertNotIn("拿走", _beat_lines(twelve, "zh_hk"))
        self.assertNotIn("剩低", _beat_lines(twelve, "zh_hk"))
        recap = next(beat for beat in twelve["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap), 4)
        self.assertEqual(labels_for(recap, "en")["title"], "Can we put the parts back?")
        self.assertEqual(labels_for(recap, "zh")["title"], "两部分可以放回去吗？")
        self.assertEqual(labels_for(recap, "zh_hk")["title"], "兩部分可唔可以放返去？")
        self.assertEqual(
            labels_for(recap, "en")["lines"],
            [
                "Take two away. Three stay.",
                "Put two back with three. They make five.",
                "Take six away. Four stay.",
                "Put six back with four. They make ten.",
            ],
        )
        self.assertEqual(labels_for(recap, "zh")["lines"][1], "把两个放回三个旁边，是五。")
        self.assertEqual(labels_for(recap, "zh")["lines"][3], "把六个放回四个旁边，是十。")
        self.assertEqual(labels_for(recap, "zh_hk")["lines"][1], "將兩個放返三個旁邊，係五。")
        self.assertEqual(labels_for(recap, "zh_hk")["lines"][3], "將六個放返四個旁邊，係十。")
        self.assertEqual(labels_for(recap, "en")["bonds"], [[3, -2], [3, 2], [4, -6], [4, 6]])
        eleven = load_lesson(P1 / "P1-NUM-11.yaml")
        parts = [beat for beat in eleven["beats"] if beat.get("scene") == "part_whole"]
        self.assertEqual(
            [(b.get("a"), b.get("b"), b.get("leave")) for b in parts],
            [(5, 3, "b"), (6, 0, "a"), (7, 0, "b")],
        )
        self.assertEqual(labels_for(parts[0], "en")["covered_equation"], ["8", "-", "3", "=", "5"])
        self.assertEqual(labels_for(parts[1], "en")["covered_equation"], ["6", "-", "6", "=", "0"])
        self.assertEqual(labels_for(parts[2], "en")["covered_equation"], ["7", "-", "0", "=", "7"])
        self.assertEqual(parts[0]["s3_en"], "Take three away. Five are left.")
        self.assertEqual(parts[1]["s3_en"], "Take all six away. None are left.")
        self.assertEqual(parts[1]["s3_zh_hk"], "攞走六個，剩返零個。")
        self.assertEqual(parts[2]["s3_zh"], "拿走零个，剩下七个。")
        self.assertEqual(parts[2]["s3_zh_hk"], "攞走零個，剩返七個。")
        self.assertNotIn("difference", " ".join(b.get("s3_en", "") for b in eleven["beats"]).lower())
        self.assertNotIn("嗎", _beat_lines(eleven, "zh_hk"))
        self.assertNotIn("拿走", _beat_lines(eleven, "zh_hk"))
        self.assertNotIn("剩低", _beat_lines(eleven, "zh_hk"))
        recap = next(beat for beat in eleven["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap), 4)
        self.assertEqual(labels_for(recap, "en")["title"], "How many stay?")
        self.assertEqual(labels_for(recap, "zh")["title"], "还剩下多少个？")
        self.assertEqual(labels_for(recap, "zh_hk")["title"], "仲剩返幾多個呀？")
        self.assertEqual(
            labels_for(recap, "en")["lines"],
            [
                "Take three away. Five stay.",
                "Take all six away. None stay.",
                "Take zero away. Seven stay.",
                "Count the five that stay.",
            ],
        )
        self.assertEqual(labels_for(recap, "zh_hk")["lines"][0], "攞走三個，剩返五個。")
        self.assertEqual(labels_for(recap, "zh_hk")["lines"][3], "數一數剩返嘅五個。")
        self.assertEqual(labels_for(recap, "en")["bonds"], [[5, -3], [0, -6], [7, 0], [5]])
        ten = load_lesson(P1 / "P1-NUM-10.yaml")
        parts = [beat for beat in ten["beats"] if beat.get("scene") == "part_whole"]
        self.assertEqual(
            [(b.get("a"), b.get("b"), b.get("also"), b.get("cover")) for b in parts],
            [(3, 4, None, None), (3, 4, 5, None), (5, 7, None, "a")],
        )
        self.assertEqual(labels_for(parts[0], "en")["equation"], ["7", "=", "3", "+", "4"])
        self.assertEqual(labels_for(parts[1], "en")["also_equation"], ["7", "=", "5", "+", "2"])
        self.assertEqual(parts[1]["s1_en"], "Seven can be three and four. We can see both parts.")
        self.assertEqual(parts[1]["s1_zh"], "七可以是三和四。两部分都看得到。")
        self.assertEqual(parts[1]["s1_zh_hk"], "七可以係三同四。兩部分都睇到。")
        self.assertEqual(parts[1]["s3_en"], "Move two over. Now it is five and two. Seven stays seven.")
        self.assertEqual(parts[1]["s3_zh"], "移两个过去。现在是五和二。七还是七。")
        self.assertEqual(parts[1]["s3_zh_hk"], "搬兩個過去。而家係五同二。七仲係七。")
        self.assertEqual(labels_for(parts[2], "en")["covered_equation"], ["12", "-", "5", "=", "7"])
        self.assertEqual(parts[2]["s3_en"], "Twelve minus five is seven. The other part is seven.")
        self.assertEqual(parts[2]["s3_zh"], "十二减五是七。另一部分是七。")
        self.assertEqual(parts[2]["s3_zh_hk"], "十二減五係七。另一部分係七。")
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in ten["beats"]).lower())
        self.assertNotIn("嗎", _beat_lines(ten, "zh_hk"))
        self.assertNotIn("拿走", _beat_lines(ten, "zh_hk"))
        recap = next(beat for beat in ten["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap), 4)
        self.assertEqual(labels_for(recap, "en")["title"], "Two parts, one whole")
        self.assertEqual(labels_for(recap, "zh")["title"], "两部分，一个整体")
        self.assertEqual(labels_for(recap, "zh_hk")["title"], "兩部分，一個整體")
        self.assertEqual(
            labels_for(recap, "en")["lines"],
            [
                "Three and four make seven.",
                "Five and two make seven too.",
                "Five and seven make twelve.",
                "Take five away. Seven are left.",
            ],
        )
        self.assertEqual(labels_for(recap, "zh")["lines"][3], "拿走五个，剩下七个。")
        self.assertEqual(labels_for(recap, "zh_hk")["lines"][3], "攞走五個，剩返七個。")
        self.assertEqual(labels_for(recap, "en")["bonds"], [[3, 4], [5, 2], [5, 7], [7, -5]])
        nine = load_lesson(P1 / "P1-NUM-09.yaml")
        joined = [beat for beat in nine["beats"] if beat.get("scene") == "part_whole"]
        hops = [beat for beat in nine["beats"] if beat.get("scene") == "number_track"]
        self.assertEqual([(b.get("a"), b.get("b")) for b in joined], [(3, 2)])
        self.assertEqual([(b["start"], b["end"]) for b in hops], [(8, 11), (6, 10)])
        self.assertEqual(count_event(hops[0]), (1, 4))
        self.assertEqual(count_event(hops[1]), (1, 5))
        self.assertEqual(labels_for(joined[0], "en")["equation"], ["5", "=", "3", "+", "2"])
        self.assertEqual(joined[0]["s3_en"], "Put them together. Three and two make five. Together they make five.")
        self.assertEqual(hops[0]["s2_en"], "Eight. Nine. Ten. Eleven.")
        self.assertEqual(hops[0]["s3_zh"], "八加三是十一。合起来是十一。")
        self.assertEqual(hops[1]["s3_zh_hk"], "再加四個。六加四係十。合埋係十。")
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in nine["beats"]).lower())
        self.assertNotIn("嗎", _beat_lines(nine, "zh_hk"))
        recap9 = next(beat for beat in nine["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap9), 4)
        self.assertEqual(labels_for(recap9, "en")["title"], "What do the groups make?")
        self.assertEqual(labels_for(recap9, "zh")["title"], "合起来是多少？")
        self.assertEqual(labels_for(recap9, "zh_hk")["title"], "合埋係幾多呀？")
        self.assertEqual(
            labels_for(recap9, "en")["lines"],
            [
                "Three and two make five.",
                "Eight and three make eleven.",
                "Six and four make ten.",
                "Six needs four more to make ten.",
            ],
        )
        self.assertEqual(labels_for(recap9, "zh")["lines"][3], "六再加四个，就是十。")
        self.assertEqual(labels_for(recap9, "zh_hk")["lines"][3], "六再加四個，就係十。")
        self.assertEqual(nine["title_zh_hk"], "將兩組合埋")
        self.assertEqual(labels_for(recap9, "en")["bonds"], [[3, 2], [8, 3], [6, 4], [6, 4]])
        fifteen = load_lesson(P1 / "P1-NUM-15.yaml")
        blocks = [beat for beat in fifteen["beats"] if beat.get("scene") == "number_blocks"]
        self.assertEqual([b["mode"] for b in blocks], ["order", "order", "hop"])
        self.assertEqual(labels_for(blocks[0], "en")["values"], [24, 40, 42])
        self.assertEqual(labels_for(blocks[1], "en")["values"], [61, 60, 16])
        self.assertEqual((blocks[2]["start"], blocks[2]["end"]), (38, 41))
        self.assertEqual(count_event(blocks[2]), (1, 4))
        self.assertEqual(blocks[2]["s2_en"], "38. 39. 40. 41.")
        self.assertEqual(blocks[2]["s3_zh_hk"], "三十九後面係四十。")
        self.assertNotIn("嗎", _beat_lines(fifteen, "zh_hk"))
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in fifteen["beats"]).lower())
        recap = next(beat for beat in fifteen["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap), 4)
        self.assertEqual(labels_for(recap, "en")["title"], "How do we put numbers in order?")
        self.assertEqual(labels_for(recap, "zh")["title"], "怎样排好这些数？")
        self.assertEqual(labels_for(recap, "zh_hk")["title"], "點樣排好呢啲數？")
        self.assertEqual(
            labels_for(recap, "en")["lines"],
            [
                "24, 40, 42. Smallest first.",
                "61, 60, 16. Largest first.",
                "After 39 comes 40.",
                "Count back: 41, 40, 39, 38.",
            ],
        )
        self.assertEqual(labels_for(recap, "zh")["lines"][3], "倒着数，四十一，四十，三十九，三十八。")
        self.assertEqual(labels_for(recap, "zh_hk")["lines"][3], "倒返數，四十一，四十，三十九，三十八。")
        self.assertEqual(
            labels_for(recap, "en")["cues"],
            [
                ("tiles", (24, 40, 42)),
                ("tiles", (61, 60, 16)),
                ("tiles", (39, 40)),
                ("tiles", (41, 40, 39, 38)),
            ],
        )
        for picture in labels_for(recap, "en")["cues"]:
            self.assertNotIn(picture, DEFAULT_TRACK_CUES)
            self.assertNotIn(picture[1], DEFAULT_TRACK_CUES)
        self.assertIn("？", labels_for(recap, "zh")["title"])
        self.assertNotIn("?", labels_for(recap, "zh")["title"])
        self.assertNotIn("?", labels_for(recap, "zh_hk")["title"])
        sixteen = load_lesson(P1 / "P1-NUM-16.yaml")
        blocks = [beat for beat in sixteen["beats"] if beat.get("scene") == "number_blocks"]
        self.assertEqual([b["mode"] for b in blocks], ["groups", "groups", "groups"])
        self.assertEqual([(b["a"], b["n"], b.get("b")) for b in blocks], [(2, 4, None), (2, 6, None), (2, 5, 1)])
        self.assertEqual(count_event(blocks[0]), (1, 4))
        self.assertEqual(count_event(blocks[1]), (1, 6))
        self.assertEqual(count_event(blocks[2]), (1, 5))
        self.assertEqual(blocks[0]["s3_zh_hk"], "四對係八個。")
        self.assertEqual(blocks[2]["s3_en"], "One more makes eleven. One is left over.")
        self.assertEqual(blocks[2]["s3_zh"], "再加一个是十一。多了一个。")
        self.assertEqual(blocks[2]["s3_zh_hk"], "再加一個係十一。多咗一個。")
        self.assertNotIn("嗎", _beat_lines(sixteen, "zh_hk"))
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in sixteen["beats"]).lower())
        recap = next(beat for beat in sixteen["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap), 4)
        self.assertEqual(labels_for(recap, "en")["title"], "How many counters?")
        self.assertEqual(labels_for(recap, "zh")["title"], "有多少个圆片？")
        self.assertEqual(labels_for(recap, "zh_hk")["title"], "有幾多個圓片呀？")
        self.assertEqual(
            labels_for(recap, "en")["lines"],
            [
                "Four pairs make eight.",
                "Six pairs make twelve.",
                "There are twelve counters.",
                "Five pairs and one more is eleven.",
            ],
        )
        self.assertEqual(labels_for(recap, "zh")["lines"][2], "一共有十二个圆片。")
        self.assertEqual(labels_for(recap, "zh_hk")["lines"][2], "一共有十二個圓片。")
        self.assertEqual(
            labels_for(recap, "en")["cues"],
            [("pairs", 4, 0), ("pairs", 6, 0), ("counters", 12), ("pairs", 5, 1)],
        )
        for picture in labels_for(recap, "en")["cues"]:
            self.assertNotIn(picture, DEFAULT_TRACK_CUES)
        self.assertIn("？", labels_for(recap, "zh")["title"])
        self.assertNotIn("?", labels_for(recap, "zh")["title"])
        self.assertNotIn("?", labels_for(recap, "zh_hk")["title"])
        seventeen = load_lesson(P1 / "P1-NUM-17.yaml")
        blocks = [beat for beat in seventeen["beats"] if beat.get("scene") == "number_blocks"]
        self.assertEqual([b["mode"] for b in blocks], ["groups", "tens", "hop"])
        self.assertEqual((blocks[0]["a"], blocks[0]["n"]), (5, 4))
        self.assertEqual(blocks[1]["count"], 50)
        self.assertTrue(blocks[1].get("rods_only"))
        self.assertTrue(labels_for(blocks[1], "en").get("rods_only"))
        self.assertEqual(labels_for(blocks[1], "en")["title"], "Tens and ones")
        self.assertEqual(group_columns(4, 5, True), 2)
        self.assertEqual(group_columns(4, 2, True), 3)
        self.assertEqual((blocks[2]["start"], blocks[2]["end"]), (30, 33))
        self.assertEqual(count_event(blocks[0]), (1, 4))
        self.assertEqual(count_event(blocks[1]), (0, 5))
        self.assertEqual(count_event(blocks[2]), (1, 4))
        self.assertEqual(blocks[0]["s2_zh_hk"], "五，十，十五，二十。")
        self.assertNotIn("嗎", _beat_lines(seventeen, "zh_hk"))
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in seventeen["beats"]).lower())
        recap17 = next(beat for beat in seventeen["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap17), 4)
        self.assertEqual(labels_for(recap17, "en")["title"], "How do we count in groups?")
        self.assertEqual(labels_for(recap17, "zh")["title"], "怎样按组数？")
        self.assertEqual(labels_for(recap17, "zh_hk")["title"], "點樣按組數呀？")
        self.assertEqual(
            labels_for(recap17, "en")["lines"],
            [
                "Four groups of five make twenty.",
                "Five tens make fifty.",
                "Thirty is three tens.",
                "Count on, 31, 32, 33.",
            ],
        )
        self.assertEqual(labels_for(recap17, "zh")["lines"][0], "四组五个是二十。")
        self.assertEqual(labels_for(recap17, "zh_hk")["lines"][0], "四組五個係二十。")
        self.assertEqual(
            labels_for(recap17, "en")["cues"],
            [("groups", 5, 4, 0), ("tens", 5, 0), ("tens", 3, 0), ("tiles", (30, 31, 32, 33))],
        )
        self.assertEqual(takeaway_cue_picture({"kind": "groups", "a": 5, "n": 4}), ("groups", 5, 4, 0))
        self.assertIsNone(takeaway_cue_picture({"kind": "groups", "a": 6, "n": 4}))
        self.assertIsNone(takeaway_cue_picture({"kind": "groups", "a": 5, "n": 4, "extra": 1}))
        for picture in labels_for(recap17, "en")["cues"]:
            self.assertNotIn(picture, DEFAULT_TRACK_CUES)
        self.assertIn("？", labels_for(recap17, "zh")["title"])
        self.assertNotIn("?", labels_for(recap17, "zh")["title"])
        self.assertNotIn("?", labels_for(recap17, "zh_hk")["title"])
        rods = {"scene": "number_blocks", "mode": "tens", "count": 10, "rods_only": True}
        self.assertTrue(labels_for(rods, "en").get("rods_only"))
        self.assertEqual(labels_for(rods, "en")["title"], "Tens and ones")
        self.assertFalse(labels_for({"scene": "number_blocks", "mode": "tens", "count": 23}, "en").get("rods_only"))
        eighteen = load_lesson(P1 / "P1-NUM-18.yaml")
        hook = next(beat for beat in eighteen["beats"] if beat.get("scene") == "lesson_hook")
        self.assertTrue(labels_for(hook, "en").get("shown"))
        parts = [beat for beat in eighteen["beats"] if beat.get("scene") == "estimate_group"]
        self.assertEqual([beat["part"] for beat in parts], ["pile", "ten", "guess", "count", "close"])
        estimate = parts[0]
        self.assertEqual(estimate["count"], 23)
        self.assertEqual(labels_for(estimate, "en")["guess"], 20)
        self.assertEqual(labels_for(estimate, "en")["title"], "About how many?")
        self.assertEqual(labels_for(estimate, "zh")["title"], "大约有多少个？")
        self.assertEqual(labels_for(estimate, "zh_hk")["title"], "大約有幾多個呀？")
        self.assertIsNone(count_event(estimate))
        self.assertEqual(count_event(parts[3]), (0, 5))
        self.assertEqual(scene_problems(estimate), [])
        self.assertTrue(scene_problems(dict(estimate, count=20)))
        self.assertTrue(scene_problems(dict(estimate, count=10)))
        self.assertTrue(scene_problems(dict(estimate, part="rods")))
        spots = messy_spots(23, 4.0, 3.0, 0.3)
        self.assertEqual(len(spots), 23)
        self.assertEqual(spots, messy_spots(23, 4.0, 3.0, 0.3))
        for i, (x, y) in enumerate(spots):
            self.assertLessEqual(abs(x), 2.01)
            self.assertLessEqual(abs(y), 1.51)
            for other in spots[i + 1:]:
                self.assertGreaterEqual((x - other[0]) ** 2 + (y - other[1]) ** 2, 0.3 ** 2 - 1e-6)
        self.assertEqual(parts[3]["s1_zh_hk"], "十。二十。二十一。二十二。二十三。")
        self.assertEqual(parts[1]["s1_en"], "This is one ten.")
        self.assertNotIn("嗎", _beat_lines(eighteen, "zh_hk"))
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in eighteen["beats"]).lower())
        recap18 = next(beat for beat in eighteen["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap18), 4)
        self.assertEqual(labels_for(recap18, "en")["title"], "About how many?")
        self.assertEqual(labels_for(recap18, "zh")["title"], "大约有多少个？")
        self.assertEqual(labels_for(recap18, "zh_hk")["title"], "大約有幾多個呀？")
        self.assertEqual(
            labels_for(recap18, "en")["lines"],
            [
                "A group of ten helps us guess.",
                "Two groups of ten. About twenty.",
                "We count and find twenty-three.",
                "Twenty-three is about twenty.",
            ],
        )
        self.assertEqual(labels_for(recap18, "zh")["lines"][3], "二十三大约是二十。")
        self.assertEqual(labels_for(recap18, "zh_hk")["lines"][3], "二十三大約係二十。")
        self.assertEqual(
            labels_for(recap18, "en")["cues"],
            [("tens", 1, 0), ("tens", 2, 0), ("tens", 2, 3), ("tiles", (20, 23))],
        )
        for picture in labels_for(recap18, "en")["cues"]:
            self.assertNotIn(picture, DEFAULT_TRACK_CUES)
        self.assertIn("？", labels_for(recap18, "zh")["title"])
        self.assertNotIn("?", labels_for(recap18, "zh")["title"])
        self.assertNotIn("?", labels_for(recap18, "zh_hk")["title"])

        nineteen = load_lesson(P1 / "P1-NUM-19.yaml")
        rows = [beat for beat in nineteen["beats"] if beat.get("scene") == "ordinal_row"]
        self.assertEqual([(b["mode"], b["direction"], b["n"], b["mark"]) for b in rows], [
            ("total", "left", 8, 2),
            ("ordinal", "left", 8, 2),
            ("ordinal", "right", 8, 2),
        ])
        self.assertEqual(ordinal_visits(8, 2, "left", "total"), [0, 1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(ordinal_visits(8, 2, "left", "ordinal"), [0, 1])
        self.assertEqual(ordinal_visits(8, 2, "right", "ordinal"), [7, 6, 5, 4, 3, 2, 1])
        self.assertTrue(all(b.get("one_row") for b in rows))
        self.assertEqual(ordinal_columns(8, 1080, 1920, one_row=True), 8)
        self.assertLess(ordinal_columns(8, 1080, 1920), 8)
        self.assertEqual(rows[1]["s3_zh_hk"], "星星係第二。第二係星星嘅位置。")
        self.assertNotIn("嗎", _beat_lines(nineteen, "zh_hk"))
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in nineteen["beats"]).lower())
        recap19 = next(beat for beat in nineteen["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap19), 4)
        self.assertEqual(labels_for(recap19, "en")["title"], "Where is the star?")
        self.assertEqual(labels_for(recap19, "zh")["title"], "星星在第几？")
        self.assertEqual(labels_for(recap19, "zh_hk")["title"], "星星喺第幾呀？")
        self.assertEqual(labels_for(recap19, "en")["n"], 8)
        self.assertEqual(labels_for(recap19, "en")["mark"], 2)
        self.assertEqual(
            labels_for(recap19, "en")["lines"],
            [
                "There are eight tokens.",
                "From the left, the star is second.",
                "From the right, the same star is seventh.",
                "Eight is how many. Second is the star's place.",
            ],
        )
        self.assertEqual(labels_for(recap19, "zh")["lines"][3], "八是有多少个。第二是星星的位置。")
        self.assertEqual(labels_for(recap19, "zh_hk")["lines"][3], "八係有幾多個。第二係星星嘅位置。")
        self.assertTrue(labels_for(recap19, "en").get("one_row"))
        self.assertEqual(labels_for(recap19, "zh")["lines"][1], "从左边数，星星是第二。")
        self.assertEqual(labels_for(recap19, "zh_hk")["lines"][1], "由左邊數，星星係第二。")
        self.assertNotIn("cues", labels_for(recap19, "en"))
        self.assertIn("？", labels_for(recap19, "zh")["title"])
        self.assertNotIn("?", labels_for(recap19, "zh")["title"])
        self.assertNotIn("?", labels_for(recap19, "zh_hk")["title"])

        twenty = load_lesson(P1 / "P1-NUM-20.yaml")
        pairs = [beat for beat in twenty["beats"] if beat.get("scene") == "pair_counters"]
        self.assertEqual([b["n"] for b in pairs], [8, 9])
        self.assertEqual(count_event(pairs[0]), (1, 4))
        self.assertEqual(count_event(pairs[1]), (1, 4))
        blocks = [beat for beat in twenty["beats"] if beat.get("scene") == "number_blocks"]
        self.assertEqual(blocks[0]["count"], 23)
        self.assertEqual(count_event(blocks[0]), (0, 2))
        self.assertEqual(pairs[1]["s3_zh_hk"], "四對再加一個。九係單數。")
        self.assertNotIn("嗎", _beat_lines(twenty, "zh_hk"))
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in twenty["beats"]).lower())
        recap20 = next(beat for beat in twenty["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap20), 4)
        self.assertEqual(labels_for(recap20, "en")["title"], "Odd or even?")
        self.assertEqual(labels_for(recap20, "zh")["title"], "单数还是双数？")
        self.assertEqual(labels_for(recap20, "zh_hk")["title"], "單數定雙數呀？")
        self.assertTrue(blocks[0].get("pair_ones"))
        self.assertEqual(
            labels_for(recap20, "en")["lines"],
            [
                "Four pairs. Eight is even.",
                "Four pairs and one more. Nine is odd.",
                "Zero counters. Zero is even.",
                "Look at the ones. Two ones make a pair. Thirty-two is even.",
            ],
        )
        self.assertEqual(labels_for(recap20, "zh")["lines"][3], "看一看个位上的数。两个一配成一对。三十二是双数。")
        self.assertEqual(labels_for(recap20, "zh_hk")["lines"][3], "睇下個位上嘅數。兩個一配成一對。三十二係雙數。")
        self.assertEqual(labels_for(recap20, "zh")["lines"][2], "零个圆片。零是双数。")
        self.assertEqual(labels_for(recap20, "zh_hk")["lines"][2], "零個圓片。零係雙數。")
        self.assertEqual(
            labels_for(recap20, "en")["cues"],
            [("pairs", 4, 0), ("pairs", 4, 1), ("tiles", (0,)), ("tens", 3, 2)],
        )
        for picture in labels_for(recap20, "en")["cues"]:
            self.assertNotIn(picture, DEFAULT_TRACK_CUES)
        self.assertIn("？", labels_for(recap20, "zh")["title"])
        self.assertNotIn("?", labels_for(recap20, "zh")["title"])
        self.assertNotIn("?", labels_for(recap20, "zh_hk")["title"])

        twentyone = load_lesson(P1 / "P1-NUM-21.yaml")
        matched = [beat for beat in twentyone["beats"] if beat.get("scene") == "row_match"]
        self.assertEqual([b["part"] for b in matched], ["rows", "match", "gap", "hold", "hold", "equal"])
        self.assertEqual([b["a"] for b in matched], [8, 8, 8, 8, 8, 6])
        self.assertEqual(count_event(matched[2]), (0, 3))
        self.assertIsNone(count_event(matched[0]))
        self.assertEqual(matched[2]["s1_en"], "One. Two. Three.")
        self.assertEqual(matched[2]["s1_zh_hk"], "一。二。三。")
        self.assertEqual(labels_for(matched[3], "zh_hk")["title"], "多幾多呀？")
        recap21 = twentyone["beats"][-1]
        self.assertEqual(
            labels_for(recap21, "en")["cues"],
            [("tiles", (8, 5)), ("counters", 3), ("tiles", (3,)), ("tiles", (6, 6))],
        )
        self.assertEqual(len(labels_for(recap21, "en")["lines"]), 4)
        self.assertNotIn("sum", recap21["s3_en"].lower())
        self.assertIn("？", twentyone["title_zh"])
        self.assertNotIn("?", twentyone["title_zh_hk"])
        twentytwo = load_lesson(P1 / "P1-NUM-22.yaml")
        added = [beat for beat in twentytwo["beats"] if beat.get("scene") == "place_sum"]
        self.assertEqual([(b["a"], b["b"]) for b in added], [(23, 14), (27, 15)])
        self.assertEqual(labels_for(added[0], "en")["values"], [23, 14])
        self.assertEqual(labels_for(added[1], "zh_hk")["title"], "先個位，再十位")
        self.assertIn(
            "place_sum subtraction stays inside each column.",
            scene_problems({
                "visual": "animated", "scene": "place_sum", "op": "sub", "a": 21, "b": 15,
                "s1_en": "a", "s2_en": "b", "s3_en": "c",
                "s1_zh": "甲", "s2_zh": "乙", "s3_zh": "丙",
            }),
        )
        recap22 = twentytwo["beats"][-1]
        self.assertEqual(
            labels_for(recap22, "en")["cues"],
            [("tiles", (23, 14)), ("tens", 3, 7), ("tens", 1, 0), ("tens", 4, 2)],
        )
        self.assertNotIn("sum", " ".join(beat.get("s3_en", "") for beat in twentytwo["beats"]).lower())
        twentythree = load_lesson(P1 / "P1-NUM-23.yaml")
        trios = [beat for beat in twentythree["beats"] if beat.get("scene") == "place_sum"]
        self.assertEqual(
            [(b["a"], b["b"], b["c"]) for b in trios],
            [(12, 4, 3), (24, 6, 4), (18, 7, 5)],
        )
        self.assertEqual(labels_for(trios[2], "en")["values"], [18, 7, 5])
        self.assertEqual(labels_for(trios[0], "zh")["title"], "先个位，再十位")
        recap23 = twentythree["beats"][-1]
        self.assertEqual(
            labels_for(recap23, "en")["cues"],
            [("tiles", (12, 4, 3)), ("tens", 1, 9), ("tiles", (6, 4, 10)), ("tens", 3, 0)],
        )
        self.assertNotIn("sum", recap23["s3_en"].lower())
        twentyfour = load_lesson(P1 / "P1-NUM-24.yaml")
        taken = [beat for beat in twentyfour["beats"] if beat.get("scene") == "place_sum"]
        self.assertEqual(
            [(b["op"], b["a"], b["b"]) for b in taken],
            [("sub", 47, 23), ("sub", 58, 6), ("add", 32, 32)],
        )
        self.assertEqual(labels_for(taken[0], "zh_hk")["title"], "先個位，再十位")
        self.assertNotIn("拿走", "\n".join(b.get("s1_zh_hk", "") + b.get("s2_zh_hk", "") + b.get("s3_zh_hk", "") for b in twentyfour["beats"]))
        self.assertNotIn("剩低", twentyfour["beats"][2]["s2_zh_hk"])
        self.assertIn("攞走", twentyfour["beats"][1]["s1_zh_hk"])
        self.assertIn("剩返", twentyfour["beats"][1]["s2_zh_hk"])
        recap24 = twentyfour["beats"][-1]
        self.assertEqual(
            labels_for(recap24, "en")["lines"][1],
            "Take away six ones. Fifty-two.",
        )
        self.assertEqual(labels_for(recap24, "zh")["lines"][1], "拿走六个一。五十二。")
        self.assertEqual(labels_for(recap24, "zh_hk")["lines"][1], "攞走六個一。五十二。")
        self.assertEqual(
            labels_for(recap24, "en")["cues"],
            [("tens", 2, 4), ("tens", 5, 2), ("tiles", (32, 32)), ("tens", 6, 4)],
        )
        self.assertNotIn("sum", recap24["s3_en"].lower())
        shapes = load_lesson(P1 / "P1-SHP-01.yaml")
        lines = [beat for beat in shapes["beats"] if beat.get("scene") == "shape_line"]
        self.assertEqual([b["part"] for b in lines], ["marks", "lines", "routes"])
        self.assertEqual(count_event(lines[0]), (1, 3))
        self.assertIsNone(count_event(lines[1]))
        self.assertEqual(lines[0]["s2_en"], "One. Two. Three.")
        self.assertEqual(lines[0]["s2_zh_hk"], "一。二。三。")
        self.assertEqual(labels_for(lines[1], "zh_hk")["title"], "直嘅，定係彎嘅")
        self.assertEqual(labels_for(lines[1], "zh_hk")["curve"], "彎嘅")
        recap_s = shapes["beats"][-1]
        self.assertEqual(
            labels_for(recap_s, "en")["cues"],
            [("line", "marks", 3), ("line", "straight"), ("line", "curve"), ("line", "routes")],
        )
        self.assertNotIn("嗎", _beat_lines(shapes, "zh_hk"))
        self.assertEqual(
            takeaway_cue_picture({"kind": "flat", "items": ["pentagon", "hexagon", "circle"]}),
            ("flat", "row", ("pentagon", "hexagon", "circle")),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "solid", "items": ["pyramid", "cone"]}),
            ("solid", "pair", ("pyramid", "cone")),
        )
        names = load_lesson(P1 / "P1-SHP-02.yaml")
        flats = [beat for beat in names["beats"] if beat.get("scene") == "flat_shape"]
        self.assertEqual([b["part"] for b in flats], ["one", "one", "row", "turn"])
        self.assertEqual(count_event(flats[0]), (1, 3))
        self.assertEqual(count_event(flats[1]), (1, 4))
        self.assertIsNone(count_event(flats[2]))
        self.assertEqual(flats[0]["s2_zh_hk"], "一。二。三。")
        self.assertEqual(flats[3]["s3_zh_hk"], "仲係五條邊。")
        self.assertEqual(labels_for(flats[2], "zh_hk")["title"], "五邊、六邊，或者圓")
        recap = names["beats"][-1]
        self.assertEqual(
            labels_for(recap, "en")["cues"][2],
            ("flat", "row", ("pentagon", "hexagon", "circle")),
        )
        self.assertEqual(labels_for(recap, "en")["cues"][3], ("flat", "pentagon", 20))
        self.assertNotIn("嗎", _beat_lines(names, "zh_hk"))
        joins = load_lesson(P1 / "P1-SHP-03.yaml")
        pieces = [beat for beat in joins["beats"] if beat.get("scene") == "shape_join"]
        self.assertEqual([b["result"] for b in pieces], ["quad", "pentagon", "hexagon"])
        self.assertIsNone(count_event(pieces[0]))
        self.assertEqual(pieces[1]["s3_en"], "Count only the outside. Five sides.")
        self.assertEqual(pieces[1]["s3_zh_hk"], "只數外邊。五條邊。")
        self.assertEqual(
            labels_for(joins["beats"][-1], "en")["cues"],
            [("join", "quad"), ("join", "pentagon"), ("join", "hexagon")],
        )
        self.assertNotIn("嗎", _beat_lines(joins, "zh_hk"))
        solids = load_lesson(P1 / "P1-SHP-04.yaml")
        models = [beat for beat in solids["beats"] if beat.get("scene") == "solid_shape"]
        self.assertEqual([b["part"] for b in models], ["pair", "pair", "turn"])
        self.assertEqual(models[0]["items"], ["prism", "cylinder"])
        self.assertEqual(models[2]["items"], ["sphere"])
        self.assertIsNone(count_event(models[0]))
        self.assertEqual(models[0]["s1_zh_hk"], "盒係柱體。")
        self.assertEqual(models[2]["s3_zh_hk"], "仲係球體。")
        self.assertEqual(
            labels_for(solids["beats"][-1], "en")["cues"][2],
            ("solid", "pair", ("pyramid", "cone")),
        )
        self.assertNotIn("嗎", _beat_lines(solids, "zh_hk"))
        around = load_lesson(P1 / "P1-SHP-05.yaml")
        matched = [beat for beat in around["beats"] if beat.get("scene") == "solid_shape"]
        self.assertEqual([b["part"] for b in matched], ["pair", "pair", "turn", "turn"])
        self.assertEqual(matched[0]["items"], ["prism", "cylinder"])
        self.assertEqual(matched[1]["items"], ["sphere", "cone"])
        self.assertEqual(matched[3]["items"], ["pyramid"])
        self.assertEqual(matched[0]["s1_zh"], "密封的盒子是柱体。")
        self.assertEqual(matched[0]["s1_zh_hk"], "密封嘅盒係柱體。")
        self.assertEqual(matched[2]["s3_zh_hk"], "仲係圓柱體。")
        self.assertEqual(around["beats"][0]["s1_en"], "What shape is a closed box?")
        self.assertIn("柱体", matched[0]["s1_zh"])
        self.assertEqual(
            labels_for(around["beats"][-1], "en")["lines"][0],
            "A closed box is a prism.",
        )
        self.assertEqual(labels_for(around["beats"][-1], "zh_hk")["lines"][3], "轉一轉，仲係同一種。")
        self.assertNotIn("嗎", _beat_lines(around, "zh_hk"))
        explore = load_lesson(P1 / "P1-SHP-06.yaml")
        tried = [beat for beat in explore["beats"] if beat.get("scene") == "solid_shape"]
        self.assertEqual([b["part"] for b in tried], ["pair", "pair", "stack", "pair"])
        self.assertEqual(tried[0]["turns"], [0, 90])
        self.assertEqual(tried[1]["items"], ["cylinder", "cylinder"])
        self.assertEqual(tried[2]["items"], ["prism", "prism"])
        self.assertIsNone(count_event(tried[0]))
        self.assertEqual(tried[0]["s1_zh_hk"], "光滑嘅波可以碌。")
        self.assertEqual(tried[2]["s3_zh"], "平的一面可以叠稳。")
        self.assertEqual(explore["beats"][0]["s1_en"], "Which shapes can roll?")
        self.assertEqual(
            labels_for(explore["beats"][-1], "en")["cues"],
            [
                ("solid", "sphere"),
                ("solid", "cylinder", 90),
                ("solid", "cylinder"),
                ("solid", "stack", ("prism", "prism")),
            ],
        )
        self.assertEqual(
            labels_for(tried[0], "en")["turns"],
            [0, 90],
        )
        self.assertNotIn("turns", labels_for(matched[0], "en"))
        self.assertTrue(scene_problems({
            "visual": "animated",
            "scene": "solid_shape",
            "part": "stack",
            "items": ["prism"],
        }))
        self.assertNotIn("嗎", _beat_lines(explore, "zh_hk"))
        sides = load_lesson(P1 / "P1-SHP-07.yaml")
        places = [beat for beat in sides["beats"] if beat.get("scene") == "object_place"]
        self.assertEqual([b["layout"] for b in places], ["row", "row", "row", "row"])
        self.assertEqual(places[0]["items"], ["ball", "book"])
        self.assertEqual(places[2]["items"], ["book", "ball"])
        self.assertEqual(places[0]["focus"], 0)
        self.assertEqual(places[1]["focus"], 1)
        self.assertEqual(places[0]["s1_zh_hk"], "波喺左邊。")
        self.assertEqual(places[3]["s2_zh"], "书在左边。")
        self.assertEqual(sides["beats"][0]["s1_en"], "Where is the ball?")
        self.assertEqual(labels_for(places[0], "zh_hk")["names"], ["波", "書"])
        self.assertEqual(labels_for(places[0], "zh")["names"], ["球", "书"])
        self.assertEqual(
            labels_for(sides["beats"][-1], "en")["cues"][0],
            ("place", "row", ("ball", "book")),
        )
        self.assertEqual(
            labels_for(sides["beats"][-1], "en")["cues"][3],
            ("place", "row", ("book", "ball")),
        )
        self.assertIsNone(count_event(places[0]))
        self.assertNotIn("嗎", _beat_lines(sides, "zh_hk"))
        above = load_lesson(P1 / "P1-SHP-08.yaml")
        heights = [beat for beat in above["beats"] if beat.get("scene") == "object_place"]
        self.assertEqual([b["layout"] for b in heights], ["column", "column", "column", "column"])
        self.assertEqual(heights[0]["items"], ["ball", "book"])
        self.assertEqual(heights[2]["items"], ["book", "ball"])
        self.assertEqual(heights[0]["s1_zh_hk"], "波喺書上面。")
        self.assertEqual(heights[2]["s3_zh"], "球在书的下面。")
        self.assertEqual(above["beats"][0]["s1_en"], "Where is the ball?")
        self.assertEqual(
            labels_for(above["beats"][-1], "en")["cues"][0],
            ("place", "column", ("ball", "book")),
        )
        self.assertEqual(
            labels_for(above["beats"][-1], "zh_hk")["lines"][3],
            "而家書喺波上面。",
        )
        self.assertNotIn("嗎", _beat_lines(above, "zh_hk"))
        front = load_lesson(P1 / "P1-SHP-09.yaml")
        spots = [beat for beat in front["beats"] if beat.get("scene") == "object_place"]
        self.assertEqual([b["layout"] for b in spots], ["depth", "depth", "depth", "row"])
        self.assertEqual(spots[0]["items"], ["book", "ball"])
        self.assertEqual(spots[2]["items"], ["ball", "book"])
        self.assertEqual(spots[3]["items"], ["book", "ball", "cup"])
        self.assertEqual(spots[3]["focus"], 1)
        self.assertEqual(spots[0]["s1_zh_hk"], "你喺箭嘴呢度。")
        self.assertEqual(spots[2]["s3_zh_hk"], "呢個係遠近，唔係高低。")
        self.assertEqual(spots[3]["s3_en"], "The ball is between the book and the cup.")
        self.assertEqual(front["beats"][0]["s1_en"], "Which one is nearer?")
        self.assertEqual(
            labels_for(front["beats"][-1], "en")["cues"][3],
            ("place", "row", ("book", "ball", "cup")),
        )
        self.assertEqual(labels_for(front["beats"][-1], "zh_hk")["lines"][1], "波喺後面。")
        self.assertNotIn("嗎", _beat_lines(front, "zh_hk"))
        thirteen = load_lesson(P1 / "P1-NUM-13.yaml")
        blocks = [beat for beat in thirteen["beats"] if beat.get("scene") == "number_blocks"]
        self.assertEqual([b["mode"] for b in blocks], ["tens", "tens", "tens"])
        self.assertEqual([b["count"] for b in blocks], [24, 40, 100])
        self.assertEqual(count_event(blocks[0]), (0, 2))
        self.assertEqual(count_event(blocks[1]), (0, 4))
        self.assertEqual(count_event(blocks[2]), (0, 10))
        self.assertEqual(blocks[0]["s3_en"], "Two tens and four ones make twenty-four.")
        self.assertEqual(blocks[0]["s3_zh"], "两个十和四个一，是二十四。")
        self.assertEqual(blocks[1]["s3_zh_hk"], "四個十係四十。我哋可以數一數。")
        self.assertNotIn("嗎", _beat_lines(thirteen, "zh_hk"))
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in thirteen["beats"]).lower())
        recap13 = next(beat for beat in thirteen["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap13), 4)
        self.assertEqual(labels_for(recap13, "en")["title"], "Tens and ones")
        self.assertEqual(labels_for(recap13, "zh")["title"], "十、个和一百")
        self.assertEqual(labels_for(recap13, "zh_hk")["title"], "十、個同一百")
        self.assertEqual(
            labels_for(recap13, "en")["lines"],
            [
                "Two tens and four ones make 24.",
                "Four tens make forty.",
                "Four ones make four.",
                "Ten tens make one hundred.",
            ],
        )
        self.assertEqual(labels_for(recap13, "zh")["lines"][3], "十个十是一百。")
        self.assertEqual(labels_for(recap13, "zh_hk")["lines"][3], "十個十係一百。")
        self.assertEqual(
            labels_for(recap13, "en")["cues"],
            [("tens", 2, 4), ("tens", 4, 0), ("tens", 0, 4), ("tens", 10, 0)],
        )
        for picture in labels_for(recap13, "en")["cues"]:
            self.assertNotIn(picture, DEFAULT_TRACK_CUES)
        fourteen = load_lesson(P1 / "P1-NUM-14.yaml")
        blocks = [beat for beat in fourteen["beats"] if beat.get("scene") == "number_blocks"]
        self.assertEqual([b["mode"] for b in blocks], ["compare", "compare", "compare"])
        self.assertEqual([(b["a"], b["b"]) for b in blocks], [(24, 42), (47, 43), (100, 99)])
        self.assertIsNone(count_event(blocks[0]))
        self.assertEqual(blocks[0]["s3_en"], "Four tens is more. 42 is larger.")
        self.assertEqual(blocks[0]["s3_zh"], "四个十更多。四十二比较大。")
        self.assertEqual(blocks[2]["s3_zh_hk"], "一百比九十九大。")
        self.assertNotIn("嗎", _beat_lines(fourteen, "zh_hk"))
        self.assertNotIn("sum", " ".join(b.get("s3_en", "") for b in fourteen["beats"]).lower())
        recap = next(beat for beat in fourteen["beats"] if beat["id"] == "takeaway")
        self.assertEqual(step_count(recap), 4)
        self.assertEqual(labels_for(recap, "en")["title"], "Which is larger?")
        self.assertEqual(labels_for(recap, "zh")["title"], "哪个数比较大？")
        self.assertEqual(labels_for(recap, "zh_hk")["title"], "邊個數大啲呀？")
        self.assertEqual(
            labels_for(recap, "en")["lines"],
            [
                "42 is larger than 24.",
                "Look at the tens first.",
                "47 is larger than 43.",
                "100 is larger than 99.",
            ],
        )
        self.assertEqual(labels_for(recap, "zh")["lines"][1], "先看有几个十。")
        self.assertEqual(labels_for(recap, "zh_hk")["lines"][1], "先睇有幾個十。")
        self.assertEqual(
            labels_for(recap, "en")["cues"],
            [
                ("compare", 24, 42, 42),
                ("tens_mark", 24, 42),
                ("compare", 47, 43, 47),
                ("compare", 100, 99, 100),
            ],
        )
        for picture in labels_for(recap, "en")["cues"]:
            self.assertNotIn(picture, DEFAULT_TRACK_CUES)
        self.assertIn("？", fourteen["title_zh"])
        self.assertNotIn("?", fourteen["title_zh"])
        self.assertNotIn("?", fourteen["title_zh_hk"])
        for beat in fourteen["beats"]:
            self.assertNotIn("?", beat.get("title_zh") or "")
            self.assertNotIn("?", beat.get("title_zh_hk") or "")

    def test_part_whole_bounds(self):
        good = {
            "visual": "animated",
            "scene": "part_whole",
            "a": 3,
            "b": 4,
            "s1_en": "Mats.",
            "s2_en": "Three. Four.",
            "s3_en": "Seven.",
            "s1_zh": "圆片。",
            "s2_zh": "三，四。",
            "s3_zh": "七。",
            "s1_zh_hk": "圓片。",
            "s2_zh_hk": "三，四。",
            "s3_zh_hk": "七。",
        }
        self.assertEqual(scene_problems(good), [])
        self.assertEqual(count_event(good), (1, 2))
        self.assertEqual(labels_for(good, "zh")["whole_word"], "七")
        self.assertTrue(scene_problems(dict(good, a=0, b=0)))
        self.assertEqual(scene_problems(dict(good, a=0, b=4)), [])
        self.assertEqual(count_event(dict(good, a=0, b=4)), (1, 2))
        self.assertEqual(labels_for(dict(good, a=0, b=4), "en")["equation"], ["4", "=", "0", "+", "4"])
        self.assertEqual(labels_for(dict(good, a=0, b=4), "zh")["left"], "零")
        self.assertEqual(
            labels_for(dict(good, a=4, b=0, leave="b"), "en")["covered_equation"],
            ["4", "-", "0", "=", "4"],
        )
        self.assertEqual(
            labels_for(dict(good, a=4, b=0, leave="a"), "en")["covered_equation"],
            ["4", "-", "4", "=", "0"],
        )
        self.assertTrue(scene_problems(dict(good, b=10)))
        self.assertTrue(scene_problems(dict(good, a=9, b=9, whole=19)))
        self.assertTrue(scene_problems(dict(good, also=3)))
        self.assertTrue(scene_problems(dict(good, also=5, cover="b")))
        self.assertTrue(scene_problems(dict(good, cover="c")))
        self.assertTrue(scene_problems(dict(good, leave="c")))
        self.assertTrue(scene_problems(dict(good, leave="b", cover="b")))
        self.assertEqual(scene_problems(dict(good, a=3, b=2, leave="b")), [])
        self.assertEqual(
            labels_for(dict(good, a=3, b=2, leave="b"), "en")["covered_equation"],
            ["5", "-", "2", "=", "3"],
        )
        moved = dict(good, also=5)
        self.assertEqual(scene_problems(moved), [])
        self.assertEqual(labels_for(moved, "zh")["also_equation"], ["7", "=", "5", "+", "2"])
        covered = dict(good, a=4, b=8, cover="a")
        self.assertEqual(labels_for(covered, "en")["covered_equation"], ["12", "-", "4", "=", "8"])
        hook = {
            "visual": "animated",
            "scene": "lesson_hook",
            "motif": "parts",
            "title_en": "Make parts before adding",
            "title_zh": "先分开，再加",
            "title_zh_hk": "先分開，再加",
            "s1_en": "What parts make seven?",
            "s1_zh": "七可以分成哪两部分？",
            "s1_zh_hk": "七可以分成邊兩部分？",
        }
        self.assertEqual(scene_problems(hook), [])
        self.assertEqual(labels_for(hook, "en")["a"], 3)
        self.assertEqual(labels_for(dict(hook, a=4, b=8), "zh")["b"], 8)
        self.assertEqual(scene_problems(dict(hook, a=0, b=4)), [])
        self.assertEqual(labels_for(dict(hook, a=0, b=4), "en")["a"], 0)
        self.assertTrue(scene_problems(dict(hook, a=0, b=0)))
        recap = {
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "parts",
            "bonds": [[3, 4], [5, 2], [7], [4, 8]],
            "s1_en": "Three and four make seven.",
            "s2_en": "Five and two make seven too.",
            "s3_en": "Seven stays seven.",
            "s4_en": "Four and eight make twelve.",
            "s1_zh": "三和四合成七。",
            "s2_zh": "五和二也合成七。",
            "s3_zh": "七还是七。",
            "s4_zh": "四和八合成十二。",
            "s1_zh_hk": "三同四合成七。",
            "s2_zh_hk": "五同二都合成七。",
            "s3_zh_hk": "七仲係七。",
            "s4_zh_hk": "四同八合成十二。",
        }
        self.assertEqual(scene_problems(recap), [])
        self.assertEqual(step_count(recap), 4)
        self.assertTrue(scene_problems(dict(recap, bonds=[])))
        self.assertTrue(scene_problems(dict(recap, bonds=[[3, 4], [1], [2], [3], [4]])))
        self.assertEqual(scene_problems(dict(recap, bonds=[[7, 0]])), [])
        self.assertEqual(scene_problems(dict(recap, bonds=[[0, 4], [4, 0], [4], [0, -4]])), [])
        self.assertTrue(scene_problems(dict(recap, bonds=[[0, 0]])))
        self.assertEqual(scene_problems(dict(recap, bonds=[[3, -2]])), [])
        self.assertTrue(scene_problems(dict(recap, bonds=[[3, -10]])))
        self.assertTrue(scene_problems(dict(recap, bonds=[[0, -10]])))

    def test_ordinal_row_counts_a_place_or_a_total(self):
        left = {
            "visual": "animated",
            "scene": "ordinal_row",
            "mode": "ordinal",
            "direction": "left",
            "n": 6,
            "mark": 3,
            "s1_en": "Start at the left.",
            "s2_en": "First. Second. Third.",
            "s3_en": "The star is third.",
            "s1_zh": "从左边数。",
            "s2_zh": "第一，第二，第三。",
            "s3_zh": "星星是第三。",
            "s1_zh_hk": "由左邊數。",
            "s2_zh_hk": "第一，第二，第三。",
            "s3_zh_hk": "星星係第三。",
        }
        self.assertEqual(scene_problems(left), [])
        self.assertEqual(ordinal_visits(6, 3, "left", "ordinal"), [0, 1, 2])
        self.assertEqual(ordinal_visits(6, 3, "right", "ordinal"), [5, 4, 3, 2])
        self.assertEqual(ordinal_visits(6, 3, "left", "total"), [0, 1, 2, 3, 4, 5])
        self.assertEqual(count_event(left), (1, 3))
        right = dict(left, direction="right")
        self.assertEqual(count_event(right), (1, 4))
        self.assertEqual(count_event(dict(left, mode="total")), (1, 6))
        self.assertEqual(labels_for(left, "en")["ordinals"], ["1st", "2nd", "3rd"])
        self.assertEqual(labels_for(left, "zh")["ordinals"], ["第一", "第二", "第三"])
        self.assertEqual(labels_for(left, "zh")["title"], "第几个？")
        self.assertEqual(labels_for(right, "zh_hk")["ordinals"], ["第一", "第二", "第三", "第四"])
        self.assertEqual(labels_for(right, "zh_hk")["answer"], "第四")
        self.assertEqual(labels_for(right, "zh_hk")["note"], "由右邊")
        self.assertEqual(labels_for(right, "en")["answer"], "4th")
        self.assertNotEqual(labels_for(left, "zh")["title"], labels_for(left, "zh_hk")["title"])
        self.assertTrue(scene_problems(dict(left, n=0)))
        self.assertTrue(scene_problems(dict(left, mark=7)))
        self.assertTrue(scene_problems(dict(left, direction="up")))
        self.assertTrue(scene_problems(dict(left, mode="place")))
        words = [
            {"text": "Start", "start": 0.1},
            {"text": "First", "start": 1.2},
            {"text": "Second", "start": 1.8},
            {"text": "Third", "start": 2.4},
            {"text": "The", "start": 3.2},
        ]
        scheduled = schedule_marks(left, [1.0, 2.0, 1.2], words)
        self.assertEqual(len(scheduled[1]), 3)
        self.assertAlmostEqual(scheduled[1][0], 0.2, places=2)

    def test_track_stays_one_row_in_landscape_and_reads_left_to_right_in_portrait(self):
        values = list(range(21))
        self.assertEqual(track_columns(21, 1920, 1080), 21)
        land = track_slots(values, 21, left_to_right=False)
        self.assertEqual([land[n] for n in values], [(0, n) for n in values])
        cols = track_columns(21, 1080, 1920)
        self.assertEqual(cols, 6)
        rows = {}
        for n, (row, col) in track_slots(values, cols, left_to_right=True).items():
            rows.setdefault(row, []).append((col, n))
        laid = [[n for _col, n in sorted(rows[row])] for row in sorted(rows)]
        self.assertEqual(laid, [
            [0, 1, 2, 3, 4, 5],
            [6, 7, 8, 9, 10, 11],
            [12, 13, 14, 15, 16, 17],
            [18, 19, 20],
        ])

    def test_count_marks_follow_the_spoken_numbers(self):
        words = [
            {"text": "Start", "start": 0.05},
            {"text": "nine", "start": 0.62},
            {"text": "one", "start": 3.01},
            {"text": "Nine", "start": 4.237},
            {"text": "Ten", "start": 5.612},
            {"text": "Eleven", "start": 7.0},
            {"text": "Twelve", "start": 8.588},
            {"text": "Twelve", "start": 10.062},
        ]
        marks = count_marks(words, 4.24, 5.82, 4)
        self.assertIsNotNone(marks)
        self.assertAlmostEqual(marks[0], 0.0, places=2)
        self.assertAlmostEqual(marks[1], 5.612 - 4.24, places=2)
        self.assertAlmostEqual(marks[2], 7.0 - 4.24, places=2)
        self.assertAlmostEqual(marks[3], 8.588 - 4.24, places=2)
        beat = {
            "visual": "animated",
            "scene": "number_track",
            "low": 0,
            "high": 20,
            "start": 9,
            "end": 12,
        }
        scheduled = schedule_marks(beat, [4.24, 5.82, 4.31], words)
        self.assertEqual(scheduled[0], [])
        self.assertEqual(len(scheduled[1]), 4)
        # Not enough words for a 1..13 count: leave the step evenly spaced.
        few = count_marks(words, 0.0, 4.0, 13)
        self.assertIsNone(few)

    def test_leaving_part_lands_on_the_spoken_numbers(self):
        words = [
            {"text": "Three", "start": 2.3},
            {"text": "Two", "start": 3.0},
            {"text": "Take", "start": 3.8},
            {"text": "two", "start": 4.2},
            {"text": "away", "start": 4.6},
            {"text": "three", "start": 5.1},
            {"text": "are", "start": 5.4},
            {"text": "left", "start": 5.7},
        ]
        beat = {
            "visual": "animated",
            "scene": "part_whole",
            "a": 3,
            "b": 2,
            "leave": "b",
            "s1_en": "Five is three and two.",
            "s2_en": "Three. Two.",
            "s3_en": "Take two away, three are left.",
            "s1_zh": "五是三加二。",
            "s2_zh": "三，二。",
            "s3_zh": "拿走两个，剩下三个。",
            "s1_zh_hk": "五係三加二。",
            "s2_zh_hk": "三，二。",
            "s3_zh_hk": "拿走兩個，剩低三個。",
        }
        durs = [2.0, 1.6, 2.4]
        scheduled = schedule_marks(beat, durs, words)
        self.assertEqual(len(scheduled[1]), 2)
        self.assertAlmostEqual(scheduled[1][1], 3.0 - 2.0, places=2)
        self.assertEqual(len(scheduled[2]), 2)
        self.assertAlmostEqual(scheduled[2][0], 4.2 - 3.6, places=2)
        self.assertAlmostEqual(scheduled[2][1], 5.1 - 3.6, places=2)
        zh = [
            {"text": "拿走", "start": 3.7},
            {"text": "两个", "start": 4.1},
            {"text": "剩下", "start": 4.6},
            {"text": "三个", "start": 5.0},
        ]
        found = removal_marks(zh, 3.6, 2.4, 2, 3)
        self.assertIsNotNone(found)
        self.assertAlmostEqual(found[0], 0.5, places=2)
        self.assertAlmostEqual(found[1], 1.4, places=2)
        yue = [
            {"text": "拿走", "start": 3.7},
            {"text": "兩", "start": 4.05},
            {"text": "個", "start": 4.3},
            {"text": "剩", "start": 4.6},
            {"text": "低", "start": 4.8},
            {"text": "三", "start": 5.05},
            {"text": "個", "start": 5.3},
        ]
        found = removal_marks(yue, 3.6, 2.4, 2, 3)
        self.assertAlmostEqual(found[0], 0.45, places=2)
        self.assertAlmostEqual(found[1], 1.45, places=2)
        take_none = [
            {"text": "Take", "start": 3.7},
            {"text": "zero", "start": 4.15},
            {"text": "away", "start": 4.5},
            {"text": "Four", "start": 5.05},
        ]
        found = removal_marks(take_none, 3.6, 2.4, 0, 4)
        self.assertIsNotNone(found)
        self.assertAlmostEqual(found[0], 0.55, places=2)
        self.assertAlmostEqual(found[1], 1.45, places=2)
        take_all = [
            {"text": "拿走", "start": 3.7},
            {"text": "四个", "start": 4.1},
            {"text": "剩下", "start": 4.6},
            {"text": "零个", "start": 5.05},
        ]
        found = removal_marks(take_all, 3.6, 2.4, 4, 0)
        self.assertAlmostEqual(found[0], 0.5, places=2)
        self.assertAlmostEqual(found[1], 1.45, places=2)
        none_left = [
            {"text": "Take", "start": 3.7},
            {"text": "all", "start": 3.95},
            {"text": "four", "start": 4.2},
            {"text": "away", "start": 4.5},
            {"text": "None", "start": 5.05},
            {"text": "are", "start": 5.3},
            {"text": "left", "start": 5.55},
        ]
        found = removal_marks(none_left, 3.6, 2.4, 4, 0)
        self.assertAlmostEqual(found[0], 0.6, places=2)
        self.assertAlmostEqual(found[1], 1.45, places=2)

    def test_xiao_yi_kicker_is_two_separated_marks(self):
        from PIL import Image, ImageDraw

        from slides import _paint_title_kicker

        image = Image.new("RGB", (1920, 200), (247, 244, 238))
        _paint_title_kicker(ImageDraw.Draw(image), "小一", 32, 30, (92, 107, 122))
        pix = image.load()
        cols = []
        for x in range(image.width):
            ink = any(pix[x, y][0] < 180 for y in range(image.height))
            cols.append(ink)
        runs = []
        on = False
        for x, ink in enumerate(cols):
            if ink and not on:
                start = x
                on = True
            elif on and not ink:
                runs.append((start, x - 1))
                on = False
        if on:
            runs.append((start, len(cols) - 1))
        # 小's own strokes leave a narrow hole. Merge those, and keep the gap before 一.
        merged = [runs[0]]
        for start, end in runs[1:]:
            if start - merged[-1][1] <= 10:
                merged[-1] = (merged[-1][0], end)
            else:
                merged.append((start, end))
        self.assertEqual(len(merged), 2, runs)
        gap = merged[1][0] - merged[0][1] - 1
        self.assertGreaterEqual(gap, 12, merged)



class PairCountersTest(unittest.TestCase):
    def _beat(self, n: int) -> dict:
        return {
            "visual": "animated",
            "scene": "pair_counters",
            "n": n,
            "s1_en": "Count.",
            "s2_en": "One.",
            "s3_en": "Done.",
            "s1_zh": "数。",
            "s2_zh": "一。",
            "s3_zh": "好。",
            "s1_zh_hk": "數。",
            "s2_zh_hk": "一。",
            "s3_zh_hk": "好。",
        }

    def test_pair_counters_bounds_and_labels(self):
        eight = self._beat(8)
        self.assertEqual(scene_problems(eight), [])
        self.assertEqual(scene_problems(self._beat(0)), [])
        self.assertEqual(scene_problems(self._beat(20)), [])
        self.assertTrue(scene_problems(self._beat(21)))
        self.assertTrue(scene_problems(self._beat(-1)))
        self.assertTrue(scene_problems({"visual": "animated", "scene": "pair_counters"}))
        self.assertTrue(scene_problems(self._beat(1.5)))
        self.assertEqual(count_event(eight), (1, 4))
        self.assertEqual(count_event(self._beat(9)), (1, 4))
        self.assertEqual(count_event(self._beat(19)), (1, 9))
        self.assertIsNone(count_event(self._beat(0)))
        self.assertIsNone(count_event(self._beat(1)))
        self.assertEqual(labels_for(eight, "en")["pairs"], ["1", "2", "3", "4"])
        self.assertEqual(labels_for(eight, "zh")["pairs"], ["一", "二", "三", "四"])
        self.assertEqual(labels_for(eight, "zh_hk")["pairs"], ["一", "二", "三", "四"])
        self.assertEqual(labels_for(eight, "en")["answer"], "Even")
        self.assertEqual(labels_for(eight, "en")["note"], "All in pairs")
        self.assertEqual(labels_for(eight, "zh")["note"], "全部配成对")
        self.assertEqual(labels_for(eight, "zh_hk")["note"], "全部配成對")
        self.assertEqual(labels_for(self._beat(9), "en")["note"], "One left over")
        self.assertEqual(labels_for(eight, "zh")["answer"], "双数")
        self.assertEqual(labels_for(self._beat(9), "zh_hk")["answer"], "單數")
        self.assertEqual(labels_for(self._beat(9), "zh_hk")["note"], "剩低一個")
        self.assertEqual(labels_for(self._beat(9), "en")["leftover"], 1)
        self.assertEqual(labels_for(self._beat(20), "en")["pair_count"], 10)
        trad = _label_text(labels_for(self._beat(19), "zh_hk"))
        self.assertEqual(sorted({ch for ch in trad if ch in LEAK}), [])
        self.assertNotEqual(
            labels_for(eight, "zh")["title"],
            labels_for(eight, "zh_hk")["title"],
        )
        hook = {
            "visual": "animated",
            "scene": "lesson_hook",
            "motif": "pairs",
            "title_en": "Make pairs",
            "s1_en": "Can every counter find a partner?",
            "s1_zh": "每个圆片都能找到伙伴吗？",
            "s1_zh_hk": "每個圓片都搵到伙伴嗎？",
        }
        self.assertEqual(scene_problems(hook), [])
        self.assertEqual(labels_for(hook, "en")["n"], 8)
        self.assertTrue(scene_problems(dict(hook, n=21)))
        recap = {
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "pairs",
            "n": 8,
            "also": 19,
            "s1_en": "Eight.",
            "s2_en": "Nine.",
            "s3_en": "Two.",
            "s4_en": "Nineteen.",
            "s1_zh": "八。",
            "s2_zh": "九。",
            "s3_zh": "二。",
            "s4_zh": "十九。",
            "s1_zh_hk": "八。",
            "s2_zh_hk": "九。",
            "s3_zh_hk": "二。",
            "s4_zh_hk": "十九。",
        }
        self.assertEqual(scene_problems(recap), [])
        self.assertEqual(labels_for(recap, "zh")["also_word"], "十九")
        self.assertTrue(scene_problems(dict(recap, also=21)))
        words = [
            {"text": "Eight", "start": 0.2},
            {"text": "One", "start": 1.4},
            {"text": "Two", "start": 1.9},
            {"text": "Three", "start": 2.4},
            {"text": "Four", "start": 2.9},
            {"text": "Four", "start": 3.6},
        ]
        scheduled = schedule_marks(eight, [1.2, 2.2, 1.4], words)
        self.assertEqual(len(scheduled[1]), 4)
        self.assertAlmostEqual(scheduled[1][0], 0.2, places=2)


    def _pair_label_gaps(self, path, pairs: int) -> list[float]:
        """Horizontal gaps between pair-count labels that share a row.

        The labels sit in the band just above each row of green counters.
        Strokes inside one glyph are merged, so the hole in a 4 is not a gap.
        """
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()

        def dark(x, y):
            r, g, b = px[x, y]
            return r < 90 and g < 110 and b < 130 and (r + g + b) < 280

        def green(x, y):
            r, g, b = px[x, y]
            return g > 120 and g > r + 40 and g > b + 20

        rows = []
        y = 0
        while y < h:
            if sum(1 for x in range(0, w, 3) if green(x, y)) < 4:
                y += 1
                continue
            y0 = y
            while y < h and sum(1 for x in range(0, w, 3) if green(x, y)) >= 3:
                y += 1
            rows.append((y0, y - 1))
            y += 1
        gaps = []
        window = max(18, int(56 * h / 720))
        for y0, _y1 in rows:
            band_top = max(0, y0 - window)
            band_bot = max(0, y0 - 2)
            if band_bot <= band_top:
                continue
            runs = []
            x = 0
            while x < w:
                if not any(dark(x, yy) for yy in range(band_top, band_bot + 1)):
                    x += 1
                    continue
                x0 = x
                while x < w and any(dark(x, yy) for yy in range(band_top, band_bot + 1)):
                    x += 1
                runs.append((x0, x - 1))
            merged = []
            for run in runs:
                if merged and run[0] - merged[-1][1] <= 10:
                    merged[-1] = (merged[-1][0], run[1])
                else:
                    merged.append(run)
            for (_a0, a1), (b0, _b1) in zip(merged, merged[1:]):
                gaps.append(b0 - a1 - 1)
        self.assertGreaterEqual(len(gaps), 1, f"{path.name} rows {rows}")
        return gaps

    def _gold_x(self, path):
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        pts = []
        px = img.load()
        for y in range(0, h, 2):
            for x in range(0, w, 2):
                r, g, b = px[x, y]
                if r > 190 and r > g + 12 and g > b + 30:
                    pts.append(x)
        self.assertGreater(len(pts), 8, path.name)
        return sum(pts) / len(pts)



class SolidFacesTest(unittest.TestCase):
    """Right solids, faces, and base traces. Other scenes ignore these fields."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_names_tags_and_rejected_fields(self):
        prism = self._spoken(scene="solid_faces", family="prism", n=3, outline=True, part="L", turn=90, view=True, named=True)
        self.assertEqual(scene_problems(prism), [])
        self.assertEqual(labels_for(prism, "en")["cards"][0]["name"], "Triangular prism")
        self.assertEqual(labels_for(prism, "zh")["cards"][0]["name"], "三角柱体")
        self.assertEqual(labels_for(prism, "zh_hk")["cards"][0]["name"], "三角柱體")
        self.assertEqual(labels_for(prism, "en")["cards"][0]["tags"]["Bp"], "B′")
        self.assertEqual(labels_for(prism, "en")["cards"][0]["show"], ["B", "Bp", "L"])
        pair = self._spoken(scene="solid_faces", items=[
            {"family": "cylinder"},
            {"family": "cone", "outline": True},
        ])
        self.assertEqual(scene_problems(pair), [])
        self.assertEqual(labels_for(pair, "en")["cards"][0]["show"], ["B", "Bp", "C"])
        self.assertEqual(labels_for(pair, "en")["cards"][1]["show"], ["B", "C"])
        self.assertTrue(scene_problems(self._spoken(scene="solid_faces", family="box")))
        self.assertTrue(scene_problems(self._spoken(scene="solid_faces", family="cylinder", n=4)))
        self.assertTrue(scene_problems(self._spoken(scene="solid_faces", family="sphere", part="B")))
        self.assertTrue(scene_problems(self._spoken(scene="solid_faces", family="cone", part="L")))
        self.assertTrue(scene_problems(self._spoken(scene="solid_faces", items=[{"family": "prism", "n": 3}])))
        self.assertTrue(scene_problems(self._spoken(
            scene="solid_faces",
            items=[{"family": "prism", "n": 4, "view": True}, {"family": "pyramid", "n": 4}],
        )))

    def test_omitted_scene_keeps_existing_parameters(self):
        from scene_registry import share_groups_plan

        fair = self._spoken(scene="share_groups", mode="share", part="fair", n=12, d=3)
        self.assertEqual(
            REGISTRY["share_groups"].parameters(fair),
            {"mode": "share", "part": "fair", "n": 12, "d": 3, "each": 4, "groups": 3, "left": 0},
        )
        self.assertEqual(REGISTRY["share_groups"].parameters(fair), share_groups_plan(fair))
        solid = self._spoken(scene="solid_shape", part="pair", items=["prism", "cylinder"])
        self.assertEqual(
            REGISTRY["solid_shape"].parameters(solid),
            {"part": "pair", "items": ["prism", "cylinder"], "turn": 25},
        )
        self.assertNotIn("cards", REGISTRY["solid_shape"].parameters(solid))
        untouched = {
            "money_change": self._spoken(scene="money_change", part="pay", start=20, cost=8),
            "coin_row": self._spoken(scene="coin_row", part="show", coins=[10, 5]),
            "equal_groups": self._spoken(scene="equal_groups", mode="rows", groups=2, each=4),
            "number_blocks": self._spoken(scene="number_blocks", mode="tens", count=40),
            "column_calc": self._spoken(scene="column_calc", op="add", values=[23, 14]),
            "estimate_group": self._spoken(scene="estimate_group", count=32, part="ref"),
            "place_sum": self._spoken(scene="place_sum", mode="split", n=46),
        }
        for name, beat in untouched.items():
            params = REGISTRY[name].parameters(beat)
            self.assertNotIn("cards", params, name)
            self.assertNotIn("family", params, name)


    def test_p2_shp_01_to_05_follow_the_official_face_lessons(self):
        titles = {
            "P2-SHP-01": ("Touch flat and curved surfaces", "触摸平面与曲面", "觸摸平面與曲面"),
            "P2-SHP-02": ("Find a prism's bases and lateral faces", "找出柱体的底与侧面", "找出柱體的底與側面"),
            "P2-SHP-03": ("Find a pyramid's base and lateral faces", "找出锥体的底与侧面", "找出錐體的底與側面"),
            "P2-SHP-04": ("Name solids from their bases", "按底的形状命名", "按底的形狀命名"),
            "P2-SHP-05": ("Turn, compare and explain", "转动、比较与解释", "轉動、比較與解釋"),
        }
        scenes = {
            "P2-SHP-01": ["lesson_hook", "solid_faces", "solid_faces", "solid_faces", "steps", "lesson_takeaway"],
            "P2-SHP-02": ["lesson_hook", "solid_faces", "solid_faces", "solid_faces", "steps", "lesson_takeaway"],
            "P2-SHP-03": ["lesson_hook", "solid_faces", "solid_faces", "solid_faces", "steps", "lesson_takeaway"],
            "P2-SHP-04": ["lesson_hook", "solid_faces", "solid_faces", "solid_faces", "steps", "lesson_takeaway"],
            "P2-SHP-05": ["lesson_hook", "solid_faces", "solid_faces", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "是", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
        named = load_lesson(P2 / "P2-SHP-04.yaml")
        triangle = next(beat for beat in named["beats"] if beat["id"] == "triangle")
        self.assertEqual(labels_for(triangle, "en")["cards"][0]["name"], "Triangular prism")
        self.assertEqual(labels_for(triangle, "zh")["cards"][1]["name"], "三角锥体")
        self.assertEqual(labels_for(triangle, "zh_hk")["cards"][0]["name"], "三角柱體")
        five = next(beat for beat in named["beats"] if beat["id"] == "five")
        self.assertEqual(labels_for(five, "en")["cards"][0]["name"], "Pentagonal prism")
        self.assertEqual(labels_for(five, "en")["cards"][1]["name"], "Pentagonal pyramid")
        turned = load_lesson(P2 / "P2-SHP-05.yaml")
        same = next(beat for beat in turned["beats"] if beat["id"] == "same")
        self.assertEqual(labels_for(same, "en")["cards"][0]["view_word"], "View")
        self.assertTrue(labels_for(same, "en")["cards"][0]["outline"])
        check = next(beat for beat in turned["beats"] if beat["id"] == "check")
        self.assertEqual(check.get("visual"), "steps")
        surfaces = load_lesson(P2 / "P2-SHP-01.yaml")
        self.assertEqual(
            [beat["id"] for beat in surfaces["beats"] if beat.get("scene") == "solid_faces"],
            ["trace", "round", "ball"],
        )
        touch = next(beat for beat in surfaces["beats"] if beat["id"] == "touch")
        self.assertEqual(touch.get("visual"), "steps")
        ball = next(beat for beat in surfaces["beats"] if beat["id"] == "ball")
        self.assertEqual(ball.get("family"), "sphere")
        self.assertTrue(ball.get("outline"))
        from mux import caption_lines_for, caption_pages

        sentence = "The flat trace and the whole solid are different things."
        self.assertEqual(
            caption_pages(sentence),
            ["The flat trace and the whole", "solid are different things."],
        )
        with caption_lines_for(surfaces):
            page = caption_pages(sentence)
            self.assertEqual(len(page), 1)
            self.assertIn("The flat trace and the whole", page[0])
            self.assertIn("solid are different things.", page[0])
            names = caption_pages(
                "A five-sided base has two names. A pentagonal prism, or a pentagonal pyramid."
            )
            self.assertFalse(any("pentagonal\nprism" in page.lower() for page in names))
        self.assertIsNone(os.environ.get("VF_CAPTION_LINES"))



class ShareGroupsReadTest(unittest.TestCase):
    """Opt-in remainder pictures. Omitting read keeps the batch-9 drawing."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_omitted_read_keeps_the_batch9_labels(self):
        from scene_registry import share_groups_plan

        plain_keys = {
            "aside", "d", "each", "equation", "groups", "lang", "left",
            "line_a", "line_b", "mode", "n", "part", "title",
        }
        fair = self._spoken(scene="share_groups", mode="share", part="fair", n=12, d=3)
        self.assertEqual(scene_problems(fair), [])
        self.assertEqual(REGISTRY["share_groups"].parameters(fair), share_groups_plan(fair))
        self.assertNotIn("read", REGISTRY["share_groups"].parameters(fair))
        shared = labels_for(fair, "en")
        self.assertEqual(set(shared), plain_keys)
        self.assertEqual(shared["title"], "Share equally")
        self.assertEqual(shared["equation"], "12 ÷ 3 = 4")
        self.assertEqual((shared["each"], shared["groups"], shared["left"]), (4, 3, 0))
        self.assertEqual(labels_for(fair, "zh")["line_a"], "3盘")
        self.assertEqual(labels_for(fair, "zh")["line_b"], "每盘4个")
        self.assertEqual(labels_for(fair, "zh_hk")["line_a"], "3盤")
        self.assertEqual(labels_for(fair, "zh_hk")["line_b"], "每盤4個")
        left = self._spoken(scene="share_groups", mode="share", part="left", n=14, d=3)
        aside = labels_for(left, "en")
        self.assertEqual(set(aside), plain_keys)
        self.assertEqual(aside["aside"], "Not one more")
        self.assertEqual(aside["equation"], "")
        self.assertEqual(labels_for(left, "zh")["aside"], "不够再分")
        self.assertEqual(labels_for(left, "zh_hk")["aside"], "唔夠再分")
        grouped = self._spoken(scene="share_groups", mode="group", part="fair", n=12, d=3)
        self.assertEqual(labels_for(grouped, "en")["line_a"], "3 in a group")
        self.assertEqual(labels_for(grouped, "en")["line_b"], "4 groups")
        self.assertEqual(labels_for(grouped, "zh")["title"], "分组")
        self.assertEqual(labels_for(grouped, "zh_hk")["title"], "分組")
        loose = self._spoken(scene="share_groups", mode="group", part="left", n=14, d=3)
        self.assertEqual(labels_for(loose, "en")["aside"], "Not a full group")
        self.assertEqual(labels_for(loose, "zh")["aside"], "不够一组")
        self.assertEqual(labels_for(loose, "zh_hk")["aside"], "唔夠一組")
        for spec in (
            self._spoken(scene="share_groups", mode="share", part="fair", n=0, d=4),
            self._spoken(scene="share_groups", mode="share", part="fair", n=7, d=1),
            self._spoken(scene="share_groups", mode="share", part="fair", n=7, d=7),
            self._spoken(scene="share_groups", mode="group", part="left", n=3, d=5),
            self._spoken(scene="share_groups", mode="group", part="left", n=8, d=2, also=[2, 8]),
            self._spoken(scene="share_groups", mode="share", part="left", n=17, d=5, story="stickers"),
        ):
            self.assertTrue(scene_problems(spec), spec)
        self.assertIn("does not divide by zero", scene_problems(self._spoken(
            scene="share_groups", read="names", mode="group", part="left", n=8, d=0,
        ))[0])

    def test_other_scenes_ignore_the_read_field(self):
        samples = []
        for name in ("P2-NUM-01", "P2-NUM-05", "P2-NUM-12", "P2-NUM-33", "P2-NUM-34"):
            lesson = load_lesson(P2 / f"{name}.yaml")
            for beat in lesson["beats"]:
                if beat.get("visual") == "animated" and beat.get("scene") not in ("lesson_hook", "lesson_takeaway"):
                    samples.append(beat)
                    break
        names = {beat["scene"] for beat in samples}
        self.assertTrue({"number_blocks", "estimate_group", "equal_groups", "money_change", "column_calc"} <= names)
        for beat in samples:
            face = labels_for(beat, "en")
            self.assertNotIn("read", face, beat["scene"])
            self.assertNotIn("read", REGISTRY[beat["scene"]].parameters(beat), beat["scene"])
        coin = self._spoken(scene="coin_row", part="show", coins=[10, 20, 50], focus=0)
        self.assertEqual(scene_problems(coin), [])
        self.assertNotIn("read", labels_for(coin, "en"))
        placed = next(
            beat for beat in load_lesson(ROOT / "lessons" / "P1" / "P1-NUM-22.yaml")["beats"]
            if beat.get("scene") == "place_sum"
        )
        self.assertEqual(scene_problems(placed), [])
        placed_labels = labels_for(placed, "en")
        self.assertNotIn("read", placed_labels)
        self.assertEqual(placed_labels["values"], [23, 14])

    def test_read_names_the_official_division_facts(self):
        named = self._spoken(scene="share_groups", read="names", mode="group", part="left", n=14, d=3)
        self.assertEqual(scene_problems(named), [])
        en = labels_for(named, "en")
        self.assertEqual(en["title"], "Quotient and remainder")
        self.assertEqual((en["quotient"], en["remainder"], en["motion"]), (4, 2, "group"))
        self.assertEqual(en["equation"], "14 ÷ 3 = 4 remainder 2")
        self.assertEqual(en["steps"][0], ["14 dividend"])
        self.assertEqual(en["steps"][2], ["14 ÷ 3 = 4 remainder 2"])
        self.assertNotIn("2 remainder", [line for step in en["steps"] for line in step])
        zh_named = labels_for(named, "zh")
        self.assertEqual(zh_named["equation"], "14÷3=4余2")
        self.assertEqual(zh_named["steps"][2], ["14÷3=4余2"])
        self.assertNotIn("2余数", [line for step in zh_named["steps"] for line in step])
        hk_named = labels_for(named, "zh_hk")
        self.assertEqual(hk_named["steps"][0], ["14 被除數"])
        self.assertEqual(hk_named["equation"], "14÷3=4餘2")
        self.assertEqual(hk_named["steps"][2], ["14÷3=4餘2"])
        self.assertNotIn("2餘數", [line for step in hk_named["steps"] for line in step])
        opened = self._spoken(scene="share_groups", read="open", mode="group", part="left", n=14, d=3)
        face = labels_for(opened, "en")
        self.assertEqual((face["open_groups"], face["open_left"], face["remainder"]), (3, 5, 2))
        self.assertEqual(face["open_equation"], "14 ÷ 3 = 3 remainder 5")
        self.assertEqual(face["steps"][0], ["14 ÷ 3 = 3 remainder 5", "Not finished"])
        self.assertEqual(face["steps"][2][0], "14 ÷ 3 = 4 remainder 2")
        self.assertEqual(face["steps"][2][1], "2 is smaller than 3")
        self.assertEqual(labels_for(opened, "zh")["steps"][2][0], "14÷3=4余2")
        self.assertEqual(labels_for(opened, "zh_hk")["open_equation"], "14÷3=3餘5")
        self.assertEqual(face["motion"], "open")
        zero_q = self._spoken(scene="share_groups", read="names", mode="group", part="left", n=3, d=5)
        self.assertEqual(labels_for(zero_q, "en")["title"], "Quotient 0")
        self.assertEqual(labels_for(zero_q, "en")["motion"], "none")
        self.assertEqual((labels_for(zero_q, "en")["quotient"], labels_for(zero_q, "en")["remainder"]), (0, 3))
        self.assertEqual(labels_for(zero_q, "en")["steps"][2], ["3 ÷ 5 = 0 remainder 3"])
        self.assertEqual(labels_for(zero_q, "zh")["steps"][2], ["3÷5=0余3"])
        exact = self._spoken(scene="share_groups", read="names", mode="group", part="fair", n=24, d=6)
        self.assertEqual(labels_for(exact, "en")["title"], "Remainder 0")
        self.assertEqual(labels_for(exact, "en")["steps"][2], ["24 ÷ 6 = 4 remainder 0"])
        self.assertNotIn("0 remainder", [line for step in labels_for(exact, "en")["steps"] for line in step])
        self.assertEqual(labels_for(exact, "zh_hk")["equation"], "24÷6=4餘0")
        empty = self._spoken(scene="share_groups", read="names", mode="share", part="fair", n=0, d=4)
        self.assertEqual(labels_for(empty, "en")["motion"], "empty")
        one = self._spoken(scene="share_groups", read="names", mode="share", part="fair", n=7, d=1)
        self.assertEqual(labels_for(one, "en")["title"], "One tray")
        ones = self._spoken(scene="share_groups", read="names", mode="group", part="fair", n=7, d=1)
        self.assertEqual(labels_for(ones, "en")["motion"], "ones")
        self.assertEqual(labels_for(ones, "en")["title"], "Groups of 1")
        each = self._spoken(scene="share_groups", read="names", mode="share", part="fair", n=7, d=7)
        self.assertEqual(labels_for(each, "en")["title"], "One in each")
        checked = self._spoken(scene="share_groups", read="check", mode="group", part="left", n=17, d=5)
        check = labels_for(checked, "en")
        self.assertEqual(check["product"], 15)
        self.assertEqual(check["equation"], "5 × 3 + 2 = 17")
        self.assertEqual(check["steps"][1], ["3 × 5 = 15"])
        self.assertEqual(check["steps"][2][0], "15 + 2 = 17")
        array = labels_for(self._spoken(
            scene="share_groups", read="array", mode="group", part="fair", n=12, d=4,
        ), "en")
        self.assertEqual((array["rows"], array["cols"]), (3, 4))
        self.assertEqual(array["steps"], [["3 × 4 = 12"], ["12 ÷ 3 = 4"], ["12 ÷ 4 = 3"]])
        paired = self._spoken(scene="share_groups", read="pair", mode="group", n=8, d=2, also=[2, 8])
        self.assertEqual(scene_problems(paired), [])
        pair = labels_for(paired, "en")
        self.assertEqual((pair["also_q"], pair["also_r"]), (0, 2))
        self.assertEqual(pair["steps"][0], ["8 ÷ 2 = 4 remainder 0"])
        self.assertEqual(pair["steps"][1], ["2 ÷ 8 = 0 remainder 2"])
        self.assertEqual(labels_for(paired, "zh")["steps"][0], ["8÷2=4余0"])
        self.assertEqual(labels_for(paired, "zh_hk")["steps"][1], ["2÷8=0餘2"])
        self.assertTrue(scene_problems(self._spoken(
            scene="share_groups", read="pair", mode="group", part="fair", n=8, d=2, also=[2, 8],
        )))
        stickers = labels_for(self._spoken(
            scene="share_groups", read="story", story="stickers", mode="share", part="left", n=17, d=5,
        ), "en")
        self.assertEqual(stickers["line_a"], "3 each")
        self.assertEqual(stickers["line_b"], "2 kept")
        self.assertEqual(stickers["steps"][2], ["17 ÷ 5 = 3 remainder 2", "2 kept"])
        self.assertEqual(labels_for(self._spoken(
            scene="share_groups", read="story", story="stickers", mode="share", part="left", n=17, d=5,
        ), "zh")["steps"][2][0], "17÷5=3余2")
        packs = labels_for(self._spoken(
            scene="share_groups", read="story", story="packs", mode="group", part="left", n=17, d=5,
        ), "en")
        self.assertIn("full", packs["line_a"])
        self.assertEqual(packs["steps"][2], ["17 ÷ 5 = 3 remainder 2", "2 loose"])
        self.assertIn("完整", labels_for(self._spoken(
            scene="share_groups", read="story", story="packs", mode="group", part="left", n=17, d=5,
        ), "zh")["line_a"])
        seats = labels_for(self._spoken(
            scene="share_groups", read="seats", mode="group", part="left", n=17, d=5,
        ), "en")
        self.assertEqual(seats["tables"], 4)
        self.assertEqual(seats["line_a"], "4 tables")
        self.assertEqual(seats["steps"][1], ["17 ÷ 5 = 3 remainder 2"])
        self.assertEqual(seats["steps"][2], ["4 tables"])
        self.assertEqual(labels_for(self._spoken(
            scene="share_groups", read="seats", mode="group", part="left", n=17, d=5,
        ), "zh_hk")["steps"][1], ["17÷5=3餘2"])

    def test_p2_num_37_to_40_follow_the_official_division_lessons(self):
        titles = {
            "P2-NUM-37": ("Name the quotient and remainder", "认识商与余数", "認識商與餘數"),
            "P2-NUM-38": ("Use multiplication to check", "用乘法验算", "用乘法驗算"),
            "P2-NUM-39": ("Divide with zero and one", "除法中的零与一", "除法中的零與一"),
            "P2-NUM-40": ("What do the leftovers mean?", "余下的怎样处理？", "餘下的怎樣處理？"),
        }
        scenes = {
            "P2-NUM-37": ["lesson_hook", "share_groups", "share_groups", "share_groups", "share_groups", "steps", "lesson_takeaway"],
            "P2-NUM-38": ["lesson_hook", "share_groups", "share_groups", "share_groups", "steps", "lesson_takeaway"],
            "P2-NUM-39": ["lesson_hook", "share_groups", "share_groups", "share_groups", "share_groups", "steps", "lesson_takeaway"],
            "P2-NUM-40": ["lesson_hook", "share_groups", "share_groups", "share_groups", "steps", "lesson_takeaway"],
        }
        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "是", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
        named = load_lesson(P2 / "P2-NUM-37.yaml")
        fourteen = next(beat for beat in named["beats"] if beat["id"] == "fourteen")
        self.assertEqual(labels_for(fourteen, "en")["equation"], "14 ÷ 3 = 4 remainder 2")
        self.assertEqual(labels_for(fourteen, "zh")["equation"], "14÷3=4余2")
        self.assertEqual(labels_for(fourteen, "zh_hk")["steps"][2], ["14÷3=4餘2"])
        opened = next(beat for beat in named["beats"] if beat["id"] == "unfinished")
        self.assertEqual(labels_for(opened, "en")["open_left"], 5)
        zero = next(beat for beat in named["beats"] if beat["id"] == "three-five")
        self.assertEqual(labels_for(zero, "en")["quotient"], 0)
        exact = next(beat for beat in named["beats"] if beat["id"] == "twenty-four")
        self.assertEqual(labels_for(exact, "en")["remainder"], 0)
        self.assertEqual(len(named["beats"][-1]["cues"]), 4)
        checked = load_lesson(P2 / "P2-NUM-38.yaml")
        array = next(beat for beat in checked["beats"] if beat["id"] == "array")
        self.assertEqual(labels_for(array, "en")["steps"][2], ["12 ÷ 4 = 3"])
        pair = next(beat for beat in checked["beats"] if beat["id"] == "swap")
        self.assertNotIn("part", pair)
        self.assertEqual(labels_for(pair, "en")["also"], [2, 8])
        zero_one = load_lesson(P2 / "P2-NUM-39.yaml")
        self.assertEqual(labels_for(next(beat for beat in zero_one["beats"] if beat["id"] == "zero"), "en")["n"], 0)
        self.assertEqual(labels_for(next(beat for beat in zero_one["beats"] if beat["id"] == "groups-of-one"), "en")["motion"], "ones")
        self.assertIn("0", next(beat for beat in zero_one["beats"] if beat["id"] == "zero")["s3_en"])
        stories = load_lesson(P2 / "P2-NUM-40.yaml")
        seats = next(beat for beat in stories["beats"] if beat["id"] == "tables")
        self.assertEqual(labels_for(seats, "en")["tables"], 4)
        self.assertIn("full", labels_for(next(beat for beat in stories["beats"] if beat["id"] == "packs"), "en")["line_a"])



class ShapeAngleTest(unittest.TestCase):
    """Openings. shape_line stays on its own path when these fields are absent."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_parameters_and_rejected_openings(self):
        hinge = self._spoken(scene="shape_angle", mode="hinge", a=60, len=95)
        self.assertEqual(scene_problems(hinge), [])
        pair = self._spoken(
            scene="shape_angle", mode="pair", a=125, b=55, turn=30,
            lengths=[70, 110], overlay=True,
        )
        self.assertEqual(scene_problems(pair), [])
        self.assertEqual(labels_for(pair, "zh")["words"]["a"], "A")
        self.assertEqual(labels_for(hinge, "zh_hk")["title"], "張口")
        kinds = self._spoken(scene="shape_angle", mode="kinds", openings=[45, 90, 130])
        self.assertEqual(labels_for(kinds, "zh")["kind_names"], ["锐角", "直角", "钝角"])
        self.assertEqual(labels_for(kinds, "zh_hk")["kind_names"], ["銳角", "直角", "鈍角"])
        self.assertTrue(scene_problems(self._spoken(scene="shape_angle", mode="one", a=180)))
        self.assertTrue(scene_problems(self._spoken(scene="shape_angle", mode="pair", a=60)))
        self.assertTrue(scene_problems(self._spoken(scene="shape_angle", mode="kinds", openings=[45, 90])))
        self.assertTrue(scene_problems(self._spoken(scene="shape_angle", mode="one", a=60, overlay=True)))
        line = self._spoken(scene="shape_line", part="marks", n=3)
        self.assertEqual(REGISTRY["shape_line"].parameters(line), {"part": "marks", "n": 3})
        self.assertNotIn("mode", REGISTRY["shape_line"].parameters(line))
        self.assertNotIn("reference", REGISTRY["shape_line"].parameters(line))

    def test_lessons_follow_the_official_angle_lessons(self):
        titles = {
            "P2-SHP-06": ("An angle is an opening", "角是两边的张口", "角是兩邊的張口"),
            "P2-SHP-07": ("Compare openings, not side lengths", "比较张口，不比较边长", "比較張口，不比較邊長"),
            "P2-SHP-08": ("Check a right angle", "检查直角", "檢查直角"),
            "P2-SHP-09": ("Make acute, right and obtuse angles", "制作锐角、直角及钝角", "製作銳角、直角及鈍角"),
        }
        scenes = {
            "P2-SHP-06": ["lesson_hook", "shape_angle", "shape_angle", "steps", "steps", "lesson_takeaway"],
            "P2-SHP-07": ["lesson_hook", "shape_angle", "shape_angle", "shape_angle", "steps", "lesson_takeaway"],
            "P2-SHP-08": ["lesson_hook", "shape_angle", "shape_angle", "shape_angle", "steps", "lesson_takeaway"],
            "P2-SHP-09": ["lesson_hook", "shape_angle", "shape_angle", "shape_angle", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages

        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            blob = putonghua + cantonese + _beat_lines(lesson, "en")
            for banned in ("degree", "degrees", "perpendicular", "垂直", "°"):
                self.assertNotIn(banned, blob.lower() if banned.isascii() else blob, name)
            from mux import _sentences

            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                self.assertEqual(
                                    len(caption_pages(sentence)),
                                    1,
                                    (name, key, sentence),
                                )



class ShapeDirectionTest(unittest.TestCase):
    """Perpendicular lines, the shortest connection, and the compass.

    New fields are opt-in. shape_line and shape_angle keep their own parameters
    when those fields are absent, and they ignore them when they are present.
    """

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_parameters_stay_on_their_own_scenes(self):
        cross = self._spoken(scene="shape_perp", mode="cross", turn=35, reference=True)
        self.assertEqual(scene_problems(cross), [])
        self.assertEqual(
            REGISTRY["shape_perp"].parameters(cross),
            {"mode": "cross", "turn": 35, "reference": True},
        )
        self.assertEqual(scene_problems(self._spoken(scene="shape_perp", mode="on")), [])
        self.assertEqual(scene_problems(self._spoken(scene="shape_perp", mode="off")), [])
        self.assertTrue(scene_problems(self._spoken(scene="shape_perp", mode="on", turn=20)))
        self.assertTrue(scene_problems(self._spoken(scene="shape_perp", mode="off", reference=True)))
        self.assertTrue(scene_problems(self._spoken(scene="shape_perp", mode="cross", turn=200)))
        compare = self._spoken(scene="shape_distance", part="compare", foot=1, turn=0)
        self.assertEqual(scene_problems(compare), [])
        shortest = self._spoken(scene="shape_distance", part="shortest", foot=0, reference=True)
        self.assertEqual(scene_problems(shortest), [])
        spin = self._spoken(scene="shape_distance", part="spin", foot=2, turn=90, reference=True)
        self.assertEqual(scene_problems(spin), [])
        self.assertTrue(scene_problems(self._spoken(scene="shape_distance", part="spin", foot=2, turn=0)))
        self.assertTrue(scene_problems(self._spoken(scene="shape_distance", foot=3)))
        rose = self._spoken(scene="shape_compass", mode="rose", part="names", turn=0)
        self.assertEqual(scene_problems(rose), [])
        self.assertEqual(labels_for(rose, "zh")["names"], ["北", "东", "南", "西"])
        self.assertEqual(labels_for(rose, "zh_hk")["names"], ["北", "東", "南", "西"])
        self.assertEqual(labels_for(rose, "en")["letters"], ["N", "E", "S", "W"])
        self.assertTrue(scene_problems(self._spoken(
            scene="shape_compass", mode="rose", part="turn", turn=0,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="shape_compass", mode="rose", part="names", direction=1,
        )))
        turned = self._spoken(scene="shape_compass", mode="rose", part="turn", turn=1)
        self.assertEqual(scene_problems(turned), [])
        looking = self._spoken(scene="shape_compass", mode="map", part="look", direction=0, turn=0)
        self.assertEqual(scene_problems(looking), [])
        mapped = self._spoken(scene="shape_compass", mode="map", part="model", direction=1, turn=1)
        self.assertEqual(
            REGISTRY["shape_compass"].parameters(mapped),
            {"mode": "map", "part": "model", "turn": 1, "direction": 1},
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="shape_compass", mode="map", part="turn", direction=0, turn=0,
        )))
        self.assertEqual(
            takeaway_cue_picture({"kind": "cross", "turn": 35, "reference": True}),
            ("cross", 35, True),
        )
        self.assertEqual(takeaway_cue_picture({"kind": "construct", "off": True}), ("construct", True))
        self.assertEqual(takeaway_cue_picture({"kind": "construct", "both": True}), ("constructs",))
        self.assertEqual(
            takeaway_cue_picture({"kind": "distance", "foot": 2, "turn": 90, "reference": True}),
            ("distance", 2, 90, True),
        )
        self.assertEqual(takeaway_cue_picture({"kind": "rose", "turn": 1}), ("rose", 1))
        self.assertEqual(
            takeaway_cue_picture({"kind": "map", "direction": 1, "turn": 1}),
            ("map", 1, 1),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "map", "direction": 1, "turn": 3, "reverse": True}),
            ("map", 1, 3, True),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "map", "direction": 1, "turn": 0, "start": True}),
            ("map", 1, 0, False, "start"),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "face", "facing": 1, "turn": 0}),
            ("face", 1, 0),
        )
        self.assertEqual(takeaway_cue_picture({"kind": "route", "part": "back"}), ("route", "back"))
        self.assertIsNone(takeaway_cue_picture({"kind": "route", "part": "diagonal"}))
        started = self._spoken(
            scene="shape_compass", mode="map", part="start", direction=1, turn=0,
        )
        self.assertEqual(scene_problems(started), [])
        self.assertEqual(
            REGISTRY["shape_compass"].parameters(started),
            {"mode": "map", "part": "start", "turn": 0, "direction": 1, "reverse": False},
        )
        swapped = self._spoken(
            scene="shape_compass", mode="map", part="start", direction=1, turn=0, reverse=True,
        )
        self.assertEqual(REGISTRY["shape_compass"].parameters(swapped)["reverse"], True)
        self.assertTrue(scene_problems(self._spoken(
            scene="shape_compass", mode="map", part="look", direction=1, reverse=True,
        )))
        facing = self._spoken(
            scene="shape_compass", mode="rose", part="face", facing=0, turn=0,
        )
        self.assertEqual(scene_problems(facing), [])
        self.assertEqual(
            REGISTRY["shape_compass"].parameters(facing),
            {"mode": "rose", "part": "face", "turn": 0, "facing": 0},
        )
        self.assertNotIn("facing", REGISTRY["shape_compass"].parameters(rose))
        self.assertTrue(scene_problems(self._spoken(
            scene="shape_compass", mode="rose", part="names", facing=1,
        )))
        outward = self._spoken(scene="shape_compass", mode="route", part="out")
        self.assertEqual(scene_problems(outward), [])
        self.assertEqual(
            REGISTRY["shape_compass"].parameters(outward),
            {"mode": "route", "part": "out"},
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="shape_compass", mode="route", part="out", direction=1,
        )))
        untouched = self._spoken(
            scene="shape_angle", mode="one", a=90, facing=1, reverse=True, part="out",
        )
        angle_params = REGISTRY["shape_angle"].parameters(untouched)
        self.assertEqual(angle_params["mode"], "one")
        self.assertNotIn("facing", angle_params)
        self.assertNotIn("reverse", angle_params)
        self.assertIsNone(takeaway_cue_picture({"kind": "rose", "turn": 4}))
        angle = self._spoken(scene="shape_angle", mode="one", a=90, foot=1, direction=1, off=True)
        angle_params = REGISTRY["shape_angle"].parameters(angle)
        self.assertEqual(angle_params["mode"], "one")
        self.assertEqual(angle_params["a"], 90)
        self.assertNotIn("foot", angle_params)
        self.assertNotIn("direction", angle_params)
        self.assertNotIn("off", angle_params)
        line = self._spoken(scene="shape_line", part="marks", n=3, foot=2, mode="cross", turn=35)
        self.assertEqual(REGISTRY["shape_line"].parameters(line), {"part": "marks", "n": 3})
        self.assertNotIn("foot", REGISTRY["shape_line"].parameters(line))

    def test_lessons_follow_the_official_direction_batch(self):
        titles = {
            "P2-SHP-10": ("Make and draw perpendicular lines", "制作及画垂直线", "製作及畫垂直線"),
            "P2-SHP-11": ("The shortest connection to a line", "到直线的最短连线", "到直線的最短連線"),
            "P2-SHP-12": ("Four directions and their short forms", "四个方位与简写", "四個方位與簡寫"),
            "P2-SHP-13": ("Find north before reading a map", "先找北，再看图", "先找北，再看圖"),
            "P2-SHP-14": ("Say where one object is from another", "说出两物件的相对方位", "說出兩物件的相對方位"),
            "P2-SHP-15": ("Measure with a real compass", "用真指南针量方位", "用真指南針量方位"),
            "P2-SHP-16": ("Turn, check and follow a direction", "转身、确认及沿方位走", "轉身、確認及沿方位走"),
        }
        scenes = {
            "P2-SHP-10": ["lesson_hook", "shape_perp", "shape_perp", "shape_perp", "steps", "lesson_takeaway"],
            "P2-SHP-11": ["lesson_hook", "shape_distance", "shape_distance", "shape_distance", "steps", "lesson_takeaway"],
            "P2-SHP-12": ["lesson_hook", "shape_compass", "shape_compass", "shape_compass", "steps", "lesson_takeaway"],
            "P2-SHP-13": ["lesson_hook", "shape_compass", "shape_compass", "shape_compass", "steps", "lesson_takeaway"],
            "P2-SHP-14": ["lesson_hook", "shape_compass", "shape_compass", "shape_compass", "steps", "lesson_takeaway"],
            "P2-SHP-15": ["lesson_hook", "steps", "shape_compass", "steps", "steps", "lesson_takeaway"],
            "P2-SHP-16": ["lesson_hook", "shape_compass", "shape_compass", "shape_compass", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            self.assertEqual(lesson["beats"][0].get("kind") in {"angle", "line", "rose"}, True, name)
            for cue in lesson["beats"][-1].get("cues") or []:
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
                self.assertTrue(all(isinstance(key, str) for key in cue), (name, list(cue)))
            if name == "P2-SHP-10":
                shown = [takeaway_cue_picture(cue) for cue in lesson["beats"][-1]["cues"]]
                self.assertEqual(shown[0], ("cross", 0, True))
                self.assertEqual(shown[1][0], "cross")
                self.assertGreaterEqual(abs(shown[1][1]), 20)
                self.assertTrue(shown[1][2])
                self.assertEqual(shown[2], ("constructs",))
            if name == "P2-SHP-14":
                shown = [takeaway_cue_picture(cue) for cue in lesson["beats"][-1]["cues"]]
                self.assertEqual(shown[2], ("map", 1, 3, False, "start"))
                self.assertTrue(lesson["beats"][3].get("reverse"))
            if name == "P2-SHP-16":
                self.assertEqual(
                    lesson["beats"][-1]["s3_en"],
                    "Come back west from B to A. Then go south to O.",
                )
                self.assertNotIn("from B", lesson["beats"][-1]["s3_zh"])
            if name == "P2-SHP-11":
                distance = [beat for beat in lesson["beats"] if beat.get("scene") == "shape_distance"]
                self.assertEqual([beat.get("foot") for beat in distance], [1, 1, 1])
                self.assertEqual([beat.get("turn") for beat in distance], [0, 0, 90])
                shown = [takeaway_cue_picture(cue) for cue in lesson["beats"][-1]["cues"]]
                self.assertEqual([cue[1] for cue in shown], [1, 1, 1])
                self.assertEqual([cue[2] for cue in shown], [0, 0, 90])
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            blob = putonghua + cantonese + _beat_lines(lesson, "en")
            for banned in ("degree", "degrees", "°"):
                self.assertNotIn(banned, blob.lower() if banned.isascii() else blob, name)
            self.assertFalse(any(ch.isdigit() for ch in blob), name)
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                self.assertEqual(
                                    len(caption_pages(sentence)),
                                    1,
                                    (name, key, sentence, caption_pages(sentence)),
                                )



class ParallelQuadLessonTest(unittest.TestCase):
    """parallel_quad is opt-in. Earlier shape scenes keep their own parameters."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_parallel_quad_modes_and_opt_in_cache(self):
        lines = self._spoken(
            scene="parallel_quad",
            mode="lines",
            points=[[[0, 0], [10, -2]], [[0, 3], [10, 1]]],
            short=True,
        )
        self.assertEqual(scene_problems(lines), [])
        self.assertEqual(step_count(lines), 3)
        kept = REGISTRY["parallel_quad"].parameters(lines)
        self.assertEqual(kept["mode"], "lines")
        self.assertEqual(kept["first"], [[0.0, 0.0], [10.0, -2.0]])
        self.assertTrue(kept["short"])
        self.assertEqual(labels_for(lines, "zh")["same_gap"], "间距相同")
        self.assertEqual(labels_for(lines, "zh_hk")["same_gap"], "間距相同")
        slide = self._spoken(scene="parallel_quad", mode="slide", slope=1)
        self.assertEqual(scene_problems(slide), [])
        self.assertEqual(REGISTRY["parallel_quad"].parameters(slide), {"mode": "slide", "slope": 1})
        quad = self._spoken(
            scene="parallel_quad",
            mode="quad",
            points=[[0, 0], [5, 0], [7, 3], [2, 3]],
            parallel="both",
            ticks=True,
            lengths={"AB": "7 cm", "BC": "3 cm", "CD": "?"},
            reveal={"CD": "7 cm"},
            right_angles=True,
            highlight_pair="AB-CD",
        )
        self.assertEqual(scene_problems(quad), [])
        params = REGISTRY["parallel_quad"].parameters(quad)
        self.assertEqual(params["mode"], "quad")
        self.assertEqual(params["highlight_pair"], "AB-CD")
        self.assertTrue(params["right_angles"])
        self.assertEqual(params["reveal"]["CD"], "7 cm")
        self.assertTrue(scene_problems(self._spoken(scene="parallel_quad", mode="lines")))
        self.assertTrue(scene_problems(self._spoken(scene="parallel_quad", mode="quad", points=[[0, 0], [1, 0]])))
        self.assertTrue(scene_problems(self._spoken(scene="parallel_quad")))
        cross = self._spoken(scene="shape_perp", mode="cross", turn=35, reference=True)
        self.assertEqual(
            REGISTRY["shape_perp"].parameters(cross),
            {"mode": "cross", "turn": 35, "reference": True},
        )
        flat = self._spoken(scene="flat_shape", part="one", kind="quad")
        self.assertEqual(scene_problems(flat), [])
        self.assertNotIn("parallel", REGISTRY["flat_shape"].parameters(flat))
        self.assertNotIn("mode", REGISTRY["flat_shape"].parameters(flat))

    def test_p3_shp_01_to_03_follow_the_official_batch(self):
        titles = {
            "P3-SHP-01": (
                "Parallel lines keep the same distance",
                "平行线的距离保持相同",
                "平行線的距離保持相同",
            ),
            "P3-SHP-02": (
                "Draw and make parallel lines",
                "绘画及制作平行线",
                "繪畫及製作平行線",
            ),
            "P3-SHP-03": (
                "Two parallel pairs and equal opposite sides",
                "两组对边平行且相等",
                "兩組對邊平行且相等",
            ),
        }
        scenes = {
            "P3-SHP-01": [
                "lesson_hook", "parallel_quad", "parallel_quad", "parallel_quad",
                "parallel_quad", "steps", "lesson_takeaway",
            ],
            "P3-SHP-02": [
                "lesson_hook", "parallel_quad", "parallel_quad", "parallel_quad",
                "parallel_quad", "parallel_quad", "steps", "lesson_takeaway",
            ],
            "P3-SHP-03": [
                "lesson_hook", "parallel_quad", "parallel_quad", "parallel_quad",
                "parallel_quad", "steps", "lesson_takeaway",
            ],
        }
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes[name], name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        first = load_lesson(P3 / "P3-SHP-01.yaml")
        pairs = [
            (item.get("points"), item.get("short"))
            for item in first["beats"] if item.get("scene") == "parallel_quad"
        ]
        self.assertEqual(
            pairs,
            [
                ([[[0, 0], [10, -2]], [[0, 3], [10, 1]]], True),
                ([[[0, 0], [10, 0]], [[0, 4], [10, -2]]], True),
                ([[[0, 0], [10, -2]], [[0, 3], [10, 1]]], True),
                ([[[0, 0], [10, 0]], [[0, 4], [10, -2]]], True),
            ],
        )
        third = load_lesson(P3 / "P3-SHP-03.yaml")
        quads = [item for item in third["beats"] if item.get("scene") == "parallel_quad"]
        self.assertEqual(quads[2]["points"], [[0, 0], [5, 0], [7, 3], [2, 3]])
        self.assertEqual(quads[2]["lengths"]["AB"], "7 cm")
        self.assertEqual(quads[2]["reveal"]["CD"], "7 cm")
        self.assertEqual(quads[3]["points"], [[0, 6], [-4, 6], [-4, 0], [0, 0]])
        self.assertEqual(quads[3].get("parallel"), "both")
        self.assertTrue(quads[3].get("right_angles"))

    def test_p3_shp_04_to_06_follow_the_official_batch(self):
        titles = {
            "P3-SHP-04": (
                "Squares and rectangles are parallelograms",
                "正方形和长方形都是平行四边形",
                "正方形和長方形都是平行四邊形",
            ),
            "P3-SHP-05": (
                "Exactly one parallel pair: trapeziums",
                "只有一组对边平行：梯形",
                "只有一組對邊平行：梯形",
            ),
            "P3-SHP-06": (
                "Draw, make and check quadrilaterals",
                "绘画、制作及检查四边形",
                "繪畫、製作及檢查四邊形",
            ),
        }
        scenes = [
            "lesson_hook", "parallel_quad", "parallel_quad", "parallel_quad",
            "parallel_quad", "steps", "lesson_takeaway",
        ]
        sloping = [[0, 0], [5, 0], [7, 3], [2, 3]]
        rectangle = [[0, 6], [-4, 6], [-4, 0], [0, 0]]
        turned = [[0, 5], [-4, 7], [-4, 0], [0, 1]]
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes, name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        fourth = load_lesson(P3 / "P3-SHP-04.yaml")
        quads = [item for item in fourth["beats"] if item.get("scene") == "parallel_quad"]
        self.assertEqual(quads[2]["points"], sloping)
        self.assertEqual(quads[2].get("parallel"), "both")
        self.assertEqual(quads[3]["points"], rectangle)
        self.assertEqual(quads[3].get("parallel"), "both")
        self.assertTrue(quads[3].get("right_angles"))
        fifth = load_lesson(P3 / "P3-SHP-05.yaml")
        quads = [item for item in fifth["beats"] if item.get("scene") == "parallel_quad"]
        self.assertEqual(quads[2]["points"], sloping)
        self.assertEqual(quads[2].get("parallel"), "both")
        self.assertEqual(quads[3]["points"], turned)
        self.assertEqual(quads[3].get("parallel"), "BC-DA")
        sixth = load_lesson(P3 / "P3-SHP-06.yaml")
        quads = [item for item in sixth["beats"] if item.get("scene") == "parallel_quad"]
        self.assertEqual(quads[2]["points"], sloping)
        self.assertEqual(quads[2].get("parallel"), "both")
        self.assertEqual(quads[3]["points"], rectangle)
        self.assertEqual(quads[3].get("parallel"), "both")
        self.assertTrue(quads[3].get("right_angles"))


class TriangleCheckLessonTest(unittest.TestCase):
    """triangle_check is opt-in. Earlier shape scenes keep their own parameters."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_triangle_helpers_classify_and_close(self):
        from triangle_draw import (
            applicable_names,
            classify_lengths,
            lengths_feasible,
            parse_kind,
            resolve_check,
            strip_check_text,
            strip_plan,
            triangle_from_lengths,
        )

        self.assertEqual(parse_kind("isoRight"), "iso_right")
        self.assertEqual(parse_kind("iso"), "isosceles")
        equilateral = resolve_check({"kind": "equilateral", "turn": 0, "reflect": False})
        self.assertIsNotNone(equilateral)
        self.assertEqual(equilateral["names"], ["isosceles", "equilateral"])
        iso_right = resolve_check({"kind": "iso_right", "turn": 1, "reflect": True})
        self.assertEqual(iso_right["names"], ["isosceles", "right", "iso_right"])
        self.assertTrue(lengths_feasible((3, 4, 5)))
        self.assertFalse(lengths_feasible((2, 3, 5)))
        self.assertEqual(strip_plan((3, 4, 5))["outcome"], "close")
        self.assertEqual(strip_plan((2, 3, 5))["outcome"], "flat")
        self.assertEqual(strip_plan((2, 3, 6))["outcome"], "gap")
        self.assertEqual(strip_check_text(strip_plan((3, 4, 5))), "3 + 4 = 7 > 5")
        self.assertEqual(strip_check_text(strip_plan((2, 3, 5))), "2 + 3 = 5")
        self.assertEqual(strip_check_text(strip_plan((2, 3, 6))), "2 + 3 = 5 < 6")
        points = triangle_from_lengths(3, 5, 4)
        flags = classify_lengths((3, 5, 4), points)
        self.assertTrue(flags["right"])
        self.assertTrue(flags["scalene"])
        self.assertEqual(applicable_names(flags), ["scalene", "right"])

    def test_triangle_check_modes_and_opt_in_cache(self):
        check = self._spoken(scene="triangle_check", mode="check", kind="equilateral", ask="iso", verdict=True)
        self.assertEqual(scene_problems(check), [])
        self.assertEqual(step_count(check), 3)
        kept = REGISTRY["triangle_check"].parameters(check)
        self.assertEqual(kept["mode"], "check")
        self.assertEqual(kept["kind"], "equilateral")
        self.assertEqual(kept["ask"], "iso")
        self.assertEqual(labels_for(check, "zh")["yes"], "是")
        self.assertEqual(labels_for(check, "zh_hk")["yes"], "係")
        self.assertEqual(labels_for(check, "zh")["name_words"], ["等腰、", "等边"])
        self.assertEqual(labels_for(check, "en")["name_words"], ["isosceles, ", "equilateral"])
        iso_right_names = self._spoken(
            scene="triangle_check", mode="check", kind="iso_right",
            turn=1, reflect=True, ticks=True, right_angle=True, badges=True,
        )
        self.assertEqual(
            labels_for(iso_right_names, "en")["name_words"],
            ["isosceles, ", "right-angled, ", "isosceles right-angled"],
        )
        self.assertEqual(
            labels_for(iso_right_names, "zh_hk")["name_words"],
            ["等腰、", "直角、", "等腰直角"],
        )
        strips = self._spoken(scene="triangle_check", mode="strips", lengths=[2, 3, 4])
        self.assertEqual(scene_problems(strips), [])
        self.assertEqual(REGISTRY["triangle_check"].parameters(strips), {"mode": "strips", "lengths": [2.0, 3.0, 4.0]})
        self.assertEqual(labels_for(strips, "en")["outcome"], "close")
        collinear = self._spoken(scene="triangle_check", mode="collinear")
        self.assertEqual(scene_problems(collinear), [])
        self.assertEqual(REGISTRY["triangle_check"].parameters(collinear), {"mode": "collinear"})
        self.assertTrue(scene_problems(self._spoken(scene="triangle_check")))
        self.assertTrue(scene_problems(self._spoken(scene="triangle_check", mode="check")))
        self.assertTrue(scene_problems(self._spoken(scene="triangle_check", mode="strips", lengths=[2, 3])))
        self.assertTrue(scene_problems(self._spoken(scene="triangle_check", mode="check", lengths=[2, 3, 6])))
        quad = self._spoken(scene="parallel_quad", mode="slide", slope=0)
        self.assertEqual(REGISTRY["parallel_quad"].parameters(quad), {"mode": "slide", "slope": 0})
        self.assertNotIn("triangle_check", REGISTRY["parallel_quad"].parameters(quad))

    def test_p3_shp_07_to_11_follow_the_official_batch(self):
        titles = {
            "P3-SHP-07": (
                "Equal sides and different sides",
                "相等与不同的边",
                "相等與不同的邊",
            ),
            "P3-SHP-08": (
                "Right angles and equal sides together",
                "同时检查直角及等边",
                "同時檢查直角及等邊",
            ),
            "P3-SHP-09": (
                "Keep every applicable name",
                "保留所有合适名称",
                "保留所有合適名稱",
            ),
            "P3-SHP-10": (
                "Can three lengths close?",
                "三个长度能否围合？",
                "三個長度能否圍合？",
            ),
            "P3-SHP-11": (
                "Draw, make and check triangles",
                "绘画、制作及检查三角形",
                "繪畫、製作及檢查三角形",
            ),
        }
        quoted_claim = "「每個等腰三角形都是等邊三角形」"
        scenes = {
            "P3-SHP-07": [
                "lesson_hook", "triangle_check", "triangle_check", "triangle_check",
                "triangle_check", "steps", "lesson_takeaway",
            ],
            "P3-SHP-08": [
                "lesson_hook", "triangle_check", "triangle_check", "triangle_check",
                "triangle_check", "steps", "lesson_takeaway",
            ],
            "P3-SHP-09": [
                "lesson_hook", "triangle_check", "triangle_check", "triangle_check",
                "triangle_check", "steps", "lesson_takeaway",
            ],
            "P3-SHP-10": [
                "lesson_hook", "triangle_check", "triangle_check", "triangle_check",
                "triangle_check", "triangle_check", "steps", "lesson_takeaway",
            ],
            "P3-SHP-11": [
                "lesson_hook", "triangle_check", "triangle_check", "triangle_check",
                "triangle_check", "steps", "lesson_takeaway",
            ],
        }
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes[name], name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            # The quoted claim may keep written 是; the surrounding Cantonese stays spoken.
            speech = speech.replace(quoted_claim, "")
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        seventh = load_lesson(P3 / "P3-SHP-07.yaml")
        checks = [item for item in seventh["beats"] if item.get("scene") == "triangle_check"]
        self.assertEqual(checks[2]["kind"], "equilateral")
        self.assertEqual(checks[2].get("ask"), "iso")
        self.assertEqual(checks[3]["kind"], "iso_right")
        self.assertEqual(checks[3].get("turn"), 1)
        self.assertTrue(checks[3].get("reflect"))
        eighth = load_lesson(P3 / "P3-SHP-08.yaml")
        checks = [item for item in eighth["beats"] if item.get("scene") == "triangle_check"]
        self.assertEqual(checks[2].get("ask"), "right")
        self.assertEqual(checks[3].get("ask"), "iso_right")
        ninth = load_lesson(P3 / "P3-SHP-09.yaml")
        checks = [item for item in ninth["beats"] if item.get("scene") == "triangle_check"]
        self.assertTrue(checks[2].get("badges"))
        self.assertEqual(checks[3]["kind"], "iso_right")
        tenth = load_lesson(P3 / "P3-SHP-10.yaml")
        strips = [item for item in tenth["beats"] if item.get("mode") == "strips"]
        self.assertEqual([item["lengths"] for item in strips], [[3, 4, 5], [2, 3, 5], [2, 3, 6], [2, 3, 4], [3, 4, 7]])
        eleventh = load_lesson(P3 / "P3-SHP-11.yaml")
        modes = [item.get("mode") for item in eleventh["beats"] if item.get("scene") == "triangle_check"]
        self.assertEqual(modes, ["collinear", "strips", "check", "check"])
        checks = [item for item in eleventh["beats"] if item.get("mode") == "check"]
        self.assertEqual(checks[0].get("ask"), "any")
        self.assertEqual(checks[1].get("ask"), "iso")

    def test_p3_evy_01_to_05_follow_the_official_batch(self):
        titles = {
            "P3-EVY-01": (
                "Kilometres: a longer unit",
                "公里：较大的单位",
                "公里：較大的單位",
            ),
            "P3-EVY-02": (
                "Compare lengths and distances",
                "比较长度及距离",
                "比較長度及距離",
            ),
            "P3-EVY-03": (
                "Meet the millimetre",
                "认识毫米",
                "認識毫米",
            ),
            "P3-EVY-04": (
                "Measure from the starting mark",
                "从起点刻度量度",
                "從起點刻度量度",
            ),
            "P3-EVY-05": (
                "Choose units, estimate, then check",
                "选单位、估计、再检查",
                "選單位、估計、再檢查",
            ),
        }
        scenes = [
            "lesson_hook", "measure_line", "measure_line", "measure_line",
            "measure_line", "steps", "lesson_takeaway",
        ]
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes, name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            # 公里 is the official unit name in both scripts. 里 here is not the simplified 裏.
            checked = cantonese.replace("公里", "")
            self.assertEqual(sorted({ch for ch in checked if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk")).replace("公里", "")
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        first = load_lesson(P3 / "P3-EVY-01.yaml")
        converts = [item for item in first["beats"] if item.get("action") == "convert"]
        self.assertEqual([item["k"] for item in converts], [2, 1, 2])
        second = load_lesson(P3 / "P3-EVY-02.yaml")
        compares = [item for item in second["beats"] if item.get("action") == "compare"]
        self.assertEqual([(item["a"], item["b"]) for item in compares], [(4, 3), (4, 3), (2, 5), (7, 4)])
        third = load_lesson(P3 / "P3-EVY-03.yaml")
        zooms = [item for item in third["beats"] if item.get("action") == "zoom"]
        self.assertEqual([item["cm"] for item in zooms], [1, 2, 1, 2])
        fourth = load_lesson(P3 / "P3-EVY-04.yaml")
        marks = [(item.get("action"), item.get("a"), item.get("b")) for item in fourth["beats"] if item.get("mode") == "millimetre"]
        self.assertEqual(marks, [("strip", 0, 18), ("strip", 6, 23), ("strip", 0, 18), ("dots", 5, 22)])
        fifth = load_lesson(P3 / "P3-EVY-05.yaml")
        units = [item for item in fifth["beats"] if item.get("action") == "units"]
        self.assertEqual([(item["n"], item["unit"]) for item in units], [(3, "mm"), (3, "mm"), (24, "cm")])

    def test_p3_evy_06_to_08_follow_the_official_batch(self):
        titles = {
            "P3-EVY-06": ("Feel a second", "感受一秒", "感受一秒"),
            "P3-EVY-07": (
                "Estimate and time real activities",
                "估计及量度真实活动",
                "估計及量度真實活動",
            ),
            "P3-EVY-08": ("Find the finishing time", "找结束时间", "找結束時間"),
        }
        scenes = [
            "lesson_hook", "day_time", "day_time", "day_time",
            "day_time", "day_time", "steps", "lesson_takeaway",
        ]
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes, name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        sixth = load_lesson(P3 / "P3-EVY-06.yaml")
        parts = [item.get("part") for item in sixth["beats"] if item.get("mode") == "seconds"]
        self.assertEqual(parts, ["zero", "symbol", "minute", "symbol", "minute"])
        seventh = load_lesson(P3 / "P3-EVY-07.yaml")
        timing = [
            (item.get("part"), item.get("a"), item.get("b"))
            for item in seventh["beats"] if item.get("mode") == "timing"
        ]
        self.assertEqual(timing, [("fair", None, None), ("estimate", None, None), ("estimate", None, None), ("fair", None, None), ("compare", 27, 26)])
        eighth = load_lesson(P3 / "P3-EVY-08.yaml")
        forwards = [
            (item.get("hour"), item.get("minute"), item.get("duration"), item.get("meridiem"), item.get("bridge"))
            for item in eighth["beats"] if item.get("mode") == "forward"
        ]
        self.assertEqual(
            forwards,
            [
                (8, 0, 5, "am", None),
                (8, 45, 30, "am", True),
                (8, 45, 30, "am", True),
                (8, 0, 5, "am", None),
                (8, 17, 12, "am", None),
            ],
        )
        kept = []
        for path in sorted((ROOT / "lessons").rglob("*.yaml")):
            if path.name in {
                "P3-EVY-06.yaml", "P3-EVY-07.yaml", "P3-EVY-08.yaml",
                "P3-EVY-09.yaml", "P3-EVY-10.yaml", "P3-EVY-11.yaml",
                "youtube_titles.yaml",
            }:
                continue
            lesson = load_lesson(path)
            for beat in lesson.get("beats") or []:
                if beat.get("scene") != "day_time":
                    continue
                params = DayTime().parameters(beat)
                self.assertNotIn("meridiem", params, path.name)
                self.assertNotIn("bridge", params, path.name)
                self.assertNotIn(params.get("mode"), {"seconds", "timing"}, path.name)
                kept.append(params)
        self.assertTrue(kept)
        plain_forward = next(item for item in kept if item.get("mode") == "forward")
        self.assertEqual(set(plain_forward), {"mode", "ask", "hour", "minute", "duration"})

    def test_p3_evy_09_to_11_follow_the_official_batch(self):
        titles = {
            "P3-EVY-09": ("Find the elapsed minutes", "找经过分钟", "找經過分鐘"),
            "P3-EVY-10": ("Work back to the starting time", "倒数找开始时间", "倒數找開始時間"),
            "P3-EVY-11": (
                "Choose the unknown: whole hours",
                "选择未知量：整小时",
                "選擇未知量：整小時",
            ),
        }
        scenes = [
            "lesson_hook", "day_time", "day_time", "day_time",
            "day_time", "day_time", "steps", "lesson_takeaway",
        ]
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes, name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有", "也有", "是否", "甚麼", "哪個", "哪一"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            putonghua = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("_zh")
            )
            for particle in ("唔", "嘅", "啲", "係", "喺", "咗"):
                self.assertNotIn(particle, putonghua, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        ninth = load_lesson(P3 / "P3-EVY-09.yaml")
        elapsed = [
            (item.get("hour"), item.get("minute"), item.get("duration"), item.get("ask"), item.get("bridge"))
            for item in ninth["beats"] if item.get("mode") == "forward"
        ]
        self.assertEqual(
            elapsed,
            [
                (10, 45, 35, "elapsed", True),
                (10, 45, 35, "elapsed", True),
                (10, 45, 35, "elapsed", True),
                (8, 0, 5, "elapsed", None),
                (8, 17, 12, "elapsed", None),
            ],
        )
        tenth = load_lesson(P3 / "P3-EVY-10.yaml")
        starts = [
            (item.get("hour"), item.get("minute"), item.get("duration"), item.get("ask"), item.get("bridge"))
            for item in tenth["beats"] if item.get("mode") == "forward"
        ]
        self.assertEqual(
            starts,
            [
                (8, 5, 5, "start", None),
                (9, 10, 35, "start", True),
                (9, 10, 35, "start", True),
                (8, 5, 5, "start", None),
                (8, 29, 12, "start", None),
            ],
        )
        eleventh = load_lesson(P3 / "P3-EVY-11.yaml")
        hours = [
            (
                item.get("ask"), item.get("hour"), item.get("period"),
                item.get("end_hour"), item.get("end_period"), item.get("duration"),
            )
            for item in eleventh["beats"] if item.get("mode") == "hours"
        ]
        self.assertEqual(
            hours,
            [
                ("elapsed", 8, "am", 1, "pm", 5),
                ("elapsed", 8, "am", 1, "pm", 5),
                ("elapsed", 12, "midnight", 12, "noon", 12),
                ("start", 12, "midnight", 1, "am", 1),
                ("finish", 5, "am", 7, "am", 2),
            ],
        )
        before = json.loads((ROOT / "factory" / "fixtures" / "day_time_parameters_batch15.json").read_text())
        kept = []
        for path in sorted((ROOT / "lessons").rglob("*.yaml")):
            if path.name in {
                "P3-EVY-09.yaml", "P3-EVY-10.yaml", "P3-EVY-11.yaml",
                "P3-EVY-18.yaml", "P3-EVY-19.yaml", "P3-EVY-20.yaml",
                "P3-EVY-21.yaml", "P3-EVY-22.yaml",
                "youtube_titles.yaml",
            }:
                continue
            lesson = load_lesson(path)
            for beat in lesson.get("beats") or []:
                if beat.get("scene") != "day_time":
                    continue
                params = DayTime().parameters(beat)
                self.assertNotIn(params.get("mode"), {"hours"}, path.name)
                self.assertNotEqual(params.get("ask"), "start", path.name)
                kept.append({"file": path.name, "id": beat.get("id"), "params": params})
        self.assertTrue(kept)
        self.assertEqual(kept, before)
        plain_forward = next(item["params"] for item in kept if item["params"].get("mode") == "forward")
        self.assertEqual(set(plain_forward), {"mode", "ask", "hour", "minute", "duration"})
        # New start and hours fields validate, and reject bad inputs.
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="forward", hour=9, minute=10, duration=35,
            ask="start", meridiem="am", bridge=True,
        )), [])
        self.assertEqual(
            DayTime().parameters(self._spoken(
                scene="day_time", mode="forward", hour=9, minute=10, duration=35,
                ask="start", meridiem="am", bridge=True,
            )),
            {
                "mode": "forward", "ask": "start", "hour": 9, "minute": 10,
                "duration": 35, "meridiem": "am", "bridge": True,
            },
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="forward", hour=9, minute=10, duration=35, ask="start",
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="forward", hour=12, minute=5, duration=12, ask="start", meridiem="am",
        )))
        self.assertEqual(scene_problems(self._spoken(
            scene="day_time", mode="hours", ask="elapsed",
            hour=8, minute=0, period="am", end_hour=1, end_minute=0, end_period="pm", duration=5,
        )), [])
        self.assertEqual(
            DayTime().parameters(self._spoken(
                scene="day_time", mode="hours", ask="start",
                hour=12, minute=0, period="midnight",
                end_hour=1, end_minute=0, end_period="am", duration=1,
            )),
            {
                "mode": "hours", "ask": "start", "hour": 12, "minute": 0, "period": "midnight",
                "end_hour": 1, "end_minute": 0, "end_period": "am", "duration": 1,
            },
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="hours", ask="elapsed",
            hour=8, minute=0, period="am", end_hour=1, end_minute=0, end_period="pm", duration=4,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="hours", ask="elapsed",
            hour=8, minute=15, period="am", end_hour=1, end_minute=0, end_period="pm", duration=5,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="hours", ask="elapsed",
            hour=12, minute=0, period="noon", end_hour=12, end_minute=0, end_period="midnight", duration=12,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="day_time", mode="clock", hour=3, minute=0, period="noon",
        )))
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "forward", "hour": 9, "minute": 10,
                "duration": 35, "ask": "start", "meridiem": "am", "bridge": True,
            }),
            ("time", "forward", 9, 10, 35, "start", "am", True),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "time", "mode": "hours", "ask": "elapsed",
                "hour": 8, "minute": 0, "period": "am",
                "end_hour": 1, "end_minute": 0, "end_period": "pm", "duration": 5,
            }),
            ("time", "hours", "elapsed", 8, 0, "am", 1, 0, "pm", 5),
        )
        from anim.layout_qa import probe_beat

        for lang in ("en", "zh", "zh_hk"):
            for frame in ((1920, 1080), (1080, 1920)):
                for beat in (
                    self._spoken(
                        scene="day_time", mode="forward", hour=10, minute=45, duration=35,
                        ask="elapsed", meridiem="am", bridge=True, title_en="Elapsed",
                    ),
                    self._spoken(
                        scene="day_time", mode="forward", hour=8, minute=0, duration=5,
                        ask="elapsed", meridiem="am", title_en="Same hour gap",
                    ),
                    self._spoken(
                        scene="day_time", mode="forward", hour=9, minute=10, duration=35,
                        ask="start", meridiem="am", bridge=True, title_en="Start",
                    ),
                    self._spoken(
                        scene="day_time", mode="forward", hour=8, minute=5, duration=5,
                        ask="start", meridiem="am", title_en="Same hour start",
                    ),
                    self._spoken(
                        scene="day_time", mode="hours", ask="elapsed",
                        hour=8, minute=0, period="am", end_hour=1, end_minute=0,
                        end_period="pm", duration=5, title_en="Hours",
                    ),
                    self._spoken(
                        scene="day_time", mode="hours", ask="elapsed",
                        hour=12, minute=0, period="midnight", end_hour=12, end_minute=0,
                        end_period="noon", duration=12, title_en="Midnight",
                    ),
                    self._spoken(
                        scene="day_time", mode="hours", ask="start",
                        hour=12, minute=0, period="midnight", end_hour=1, end_minute=0,
                        end_period="am", duration=1, title_en="Back to midnight",
                    ),
                    self._spoken(
                        scene="day_time", mode="hours", ask="finish",
                        hour=5, minute=0, period="am", end_hour=7, end_minute=0,
                        end_period="am", duration=2, title_en="Finish hours",
                    ),
                ):
                    self.assertEqual(probe_beat(beat, lang, frame), [], (beat.get("mode"), beat.get("ask"), lang, frame))

    def test_p3_evy_12_to_14_follow_the_official_capacity_batch(self):
        titles = {
            "P3-EVY-12": ("Capacity: how much can it hold?", "容量：最多可盛多少？", "容量：最多可盛多少？"),
            "P3-EVY-13": ("Compare by pouring", "倒水直接比较", "倒水直接比較"),
            "P3-EVY-14": ("Measure with equal cupfuls", "用相同杯量度", "用相同杯量度"),
        }
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有", "也有", "是否", "甚麼", "哪個", "哪一"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            putonghua = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("_zh")
            )
            for particle in ("唔", "嘅", "啲", "係", "喺", "咗", "咩", "呀"):
                self.assertNotIn(particle, putonghua, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        meaning = load_lesson(P3 / "P3-EVY-12.yaml")
        full = next(beat for beat in meaning["beats"] if beat.get("part") == "full")
        self.assertEqual(CapacityJug().parameters(full), {"mode": "meaning", "part": "full", "full_ml": 400, "now_ml": 50})
        self.assertIn("否", meaning["beats"][4]["s3_zh"])
        self.assertIn("唔一定", meaning["beats"][4]["s3_zh_hk"])
        pour = load_lesson(P3 / "P3-EVY-13.yaml")
        outcomes = [beat.get("outcome") for beat in pour["beats"] if beat.get("scene") == "capacity_jug"]
        self.assertEqual(outcomes, ["space", "space", "equal", "leftover", "unfair"])
        cups = load_lesson(P3 / "P3-EVY-14.yaml")
        counts = [
            (beat.get("a_cups"), beat.get("b_cups"), beat.get("same"))
            for beat in cups["beats"] if beat.get("scene") == "capacity_jug"
        ]
        self.assertEqual(counts, [(4, 6, True), (3, 5, False), (4, 6, True), (4, 6, True)])
        kept = []
        for path in sorted((ROOT / "lessons").rglob("*.yaml")):
            if path.name in {
                "P3-EVY-12.yaml", "P3-EVY-13.yaml", "P3-EVY-14.yaml",
                "P3-EVY-15.yaml", "P3-EVY-16.yaml", "P3-EVY-17.yaml",
                "youtube_titles.yaml",
            }:
                continue
            lesson = load_lesson(path)
            for beat in lesson.get("beats") or []:
                self.assertNotEqual(beat.get("scene"), "capacity_jug", path.name)
                if beat.get("scene") == "lesson_takeaway":
                    for cue in beat.get("cues") or []:
                        self.assertNotEqual(cue.get("kind"), "capacity", path.name)
                kept.append(path.name)
        self.assertTrue(kept)

    def test_capacity_jug_modes_reject_bad_input_and_keep_mode_scoped_keys(self):
        full = self._spoken(scene="capacity_jug", mode="meaning", part="full", full_ml=400, now_ml=50)
        shape = self._spoken(scene="capacity_jug", mode="meaning", part="shape")
        pour = self._spoken(scene="capacity_jug", mode="pour", outcome="space")
        cups = self._spoken(scene="capacity_jug", mode="cups", a_cups=3, b_cups=5, same=False)
        same = self._spoken(scene="capacity_jug", mode="cups", a_cups=4, b_cups=6, same=True)
        for beat in (full, shape, pour, cups, same):
            self.assertEqual(scene_problems(beat), [], beat)
        self.assertEqual(CapacityJug().parameters(full), {"mode": "meaning", "part": "full", "full_ml": 400, "now_ml": 50})
        self.assertEqual(CapacityJug().parameters(shape), {"mode": "meaning", "part": "shape"})
        self.assertEqual(CapacityJug().parameters(pour), {"mode": "pour", "outcome": "space"})
        self.assertEqual(CapacityJug().parameters(cups), {"mode": "cups", "a_cups": 3, "b_cups": 5, "same": False})
        self.assertEqual(CapacityJug().parameters(same), {"mode": "cups", "a_cups": 4, "b_cups": 6, "same": True})
        self.assertEqual(CapacityJug().parameters(full), CapacityJug().parameters(dict(full)))
        self.assertNotIn("full_ml", CapacityJug().parameters(shape))
        self.assertNotIn("outcome", CapacityJug().parameters(full))
        self.assertNotIn("a_cups", CapacityJug().parameters(pour))
        self.assertEqual(labels_for(full, "zh")["now_ml"], 50)
        self.assertEqual(labels_for(shape, "zh_hk")["part"], "shape")
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="litres")))
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="meaning", part="wide")))
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="meaning", part="full", full_ml=400, now_ml=400)))
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="pour", outcome="spill")))
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="cups", a_cups=0, b_cups=5, same=True)))
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="cups", a_cups=3, b_cups=5)))
        self.assertEqual(
            takeaway_cue_picture({"kind": "capacity", "mode": "meaning", "part": "full", "full_ml": 400, "now_ml": 50}),
            ("capacity", "meaning", "full", 400, 50),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "capacity", "mode": "pour", "outcome": "equal"}),
            ("capacity", "pour", "equal"),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "capacity", "mode": "cups", "a_cups": 3, "b_cups": 5, "same": False}),
            ("capacity", "cups", 3, 5, False),
        )
        from anim.layout_qa import probe_beat

        for lang in ("en", "zh", "zh_hk"):
            for frame in ((1920, 1080), (1080, 1920)):
                for beat in (full, shape, pour, cups, same):
                    self.assertEqual(probe_beat(beat, lang, frame), [], (beat.get("mode"), lang, frame))

    def test_capacity_jug_batch16_parameters_stay_byte_identical(self):
        full = self._spoken(scene="capacity_jug", mode="meaning", part="full", full_ml=400, now_ml=50)
        shape = self._spoken(scene="capacity_jug", mode="meaning", part="shape")
        pour = self._spoken(scene="capacity_jug", mode="pour", outcome="space")
        cups = self._spoken(scene="capacity_jug", mode="cups", a_cups=3, b_cups=5, same=False)
        same = self._spoken(scene="capacity_jug", mode="cups", a_cups=4, b_cups=6, same=True)
        expected = {
            "full": '{"full_ml": 400, "mode": "meaning", "now_ml": 50, "part": "full"}',
            "shape": '{"mode": "meaning", "part": "shape"}',
            "pour": '{"mode": "pour", "outcome": "space"}',
            "cups": '{"a_cups": 3, "b_cups": 5, "mode": "cups", "same": false}',
            "same": '{"a_cups": 4, "b_cups": 6, "mode": "cups", "same": true}',
        }
        self.assertEqual(json.dumps(CapacityJug().parameters(full), sort_keys=True), expected["full"])
        self.assertEqual(json.dumps(CapacityJug().parameters(shape), sort_keys=True), expected["shape"])
        self.assertEqual(json.dumps(CapacityJug().parameters(pour), sort_keys=True), expected["pour"])
        self.assertEqual(json.dumps(CapacityJug().parameters(cups), sort_keys=True), expected["cups"])
        self.assertEqual(json.dumps(CapacityJug().parameters(same), sort_keys=True), expected["same"])
        meaning = load_lesson(P3 / "P3-EVY-12.yaml")
        live_full = next(beat for beat in meaning["beats"] if beat.get("part") == "full")
        self.assertEqual(json.dumps(CapacityJug().parameters(live_full), sort_keys=True), expected["full"])

    def test_p3_evy_15_to_17_follow_the_official_capacity_batch(self):
        titles = {
            "P3-EVY-15": ("Litres and millilitres", "升与毫升", "升與毫升"),
            "P3-EVY-16": ("Read, measure and compare", "读刻度、量度及比较", "讀刻度、量度及比較"),
            "P3-EVY-17": ("Estimate, measure and record", "估计、量度及记录", "估計、量度及記錄"),
        }
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有", "也有", "是否", "甚麼", "哪個", "哪一"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            putonghua = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("_zh")
            )
            for particle in ("唔", "嘅", "啲", "係", "喺", "咗", "咩", "呀"):
                self.assertNotIn(particle, putonghua, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        litres = load_lesson(P3 / "P3-EVY-15.yaml")
        litre_parts = [beat.get("part") for beat in litres["beats"] if beat.get("scene") == "capacity_jug"]
        self.assertEqual(litre_parts, ["symbol", "symbol", "portions", "portions", "symbol", "convert"])
        convert = next(beat for beat in litres["beats"] if beat.get("part") == "convert")
        self.assertEqual(CapacityJug().parameters(convert), {"mode": "litres", "part": "convert", "litres": 2})
        scales = load_lesson(P3 / "P3-EVY-16.yaml")
        reads = [
            (beat.get("part"), beat.get("max_ml"), beat.get("step_ml"), beat.get("water_ml"))
            for beat in scales["beats"] if beat.get("scene") == "capacity_jug"
        ]
        self.assertEqual(
            reads,
            [
                ("eye", 200, 20, 20),
                ("eye", 200, 20, 20),
                ("eye", 200, 20, 20),
                ("read", 200, 20, 20),
                ("read", 500, 50, 100),
                ("capacity", 200, 20, 20),
            ],
        )
        records = load_lesson(P3 / "P3-EVY-17.yaml")
        record_parts = [
            (beat.get("part"), beat.get("litres"), beat.get("ml"))
            for beat in records["beats"] if beat.get("scene") == "capacity_jug"
        ]
        self.assertEqual(
            record_parts,
            [("unit", None, None), ("unit", None, None), ("unit", None, None), ("unit", None, None), ("mixed", 1, 30), ("mixed", 2, 52)],
        )
        mixed = next(beat for beat in records["beats"] if beat.get("ml") == 52)
        self.assertEqual(CapacityJug().parameters(mixed), {"mode": "records", "part": "mixed", "litres": 2, "ml": 52})
        symbol = self._spoken(scene="capacity_jug", mode="litres", part="symbol")
        portions = self._spoken(scene="capacity_jug", mode="litres", part="portions")
        scale = self._spoken(scene="capacity_jug", mode="scale", part="read", max_ml=200, step_ml=20, water_ml=20)
        unit = self._spoken(scene="capacity_jug", mode="records", part="unit")
        for beat in (symbol, portions, convert, scale, unit, mixed):
            self.assertEqual(scene_problems(beat), [], beat)
        self.assertEqual(CapacityJug().parameters(symbol), {"mode": "litres", "part": "symbol"})
        self.assertNotIn("litres", CapacityJug().parameters(symbol))
        self.assertNotIn("max_ml", CapacityJug().parameters(symbol))
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="litres", part="wide")))
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="litres", part="convert", litres=0)))
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="scale", max_ml=200, step_ml=30, water_ml=20)))
        self.assertTrue(scene_problems(self._spoken(scene="capacity_jug", mode="records", part="mixed", litres=0, ml=0)))
        self.assertEqual(
            takeaway_cue_picture({"kind": "capacity", "mode": "litres", "part": "convert", "litres": 2}),
            ("capacity", "litres", "convert", 2),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "capacity", "mode": "scale", "part": "read",
                "max_ml": 200, "step_ml": 20, "water_ml": 20,
            }),
            ("capacity", "scale", "read", 200, 20, 20),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "capacity", "mode": "records", "part": "mixed", "litres": 2, "ml": 52}),
            ("capacity", "records", "mixed", 2, 52),
        )
        from anim.layout_qa import probe_beat

        for lang in ("en", "zh", "zh_hk"):
            for frame in ((1920, 1080), (1080, 1920)):
                for beat in (symbol, portions, convert, scale, unit, mixed):
                    self.assertEqual(probe_beat(beat, lang, frame), [], (beat.get("mode"), beat.get("part"), lang, frame))

    def test_p3_evy_18_to_20_follow_the_official_clock24_batch(self):
        titles = {
            "P3-EVY-18": ("Why name the part of the day?", "为何说明一天的时段？", "為何說明一天的時段？"),
            "P3-EVY-19": ("Read and write the digit pairs", "读写时数与分钟数", "讀寫時數與分鐘數"),
            "P3-EVY-20": ("From day parts to 24-hour time", "由时段写24小时时刻", "由時段寫24小時時刻"),
        }
        scenes = [
            "lesson_hook", "day_time", "day_time", "day_time",
            "day_time", "day_time", "steps", "lesson_takeaway",
        ]
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes, name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有", "也有", "是否", "甚麼", "哪個", "哪一"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            putonghua = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("_zh")
            )
            for particle in ("唔", "嘅", "啲", "係", "喺", "咗", "咩", "呀"):
                self.assertNotIn(particle, putonghua, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        context = load_lesson(P3 / "P3-EVY-18.yaml")
        context_parts = [beat.get("part") for beat in context["beats"] if beat.get("mode") == "clock24"]
        self.assertEqual(context_parts, ["context", "context", "context", "context", "context"])
        self.assertIn("Unclear", context["beats"][4]["s3_en"])
        self.assertIn("无法确定", context["beats"][4]["s3_zh"])
        self.assertIn("唔清楚", context["beats"][4]["s3_zh_hk"])
        self.assertIn("Different", context["beats"][5]["s3_en"])
        self.assertIn("不同", context["beats"][5]["s3_zh"])
        self.assertIn("唔同", context["beats"][5]["s3_zh_hk"])
        pairs = load_lesson(P3 / "P3-EVY-19.yaml")
        pair_parts = [beat.get("part") for beat in pairs["beats"] if beat.get("mode") == "clock24"]
        self.assertEqual(pair_parts, ["pairs", "pairs", "pairs", "pairs", "pairs"])
        self.assertIn("07:05", pairs["beats"][4]["s3_en"])
        self.assertIn("16:07", pairs["beats"][5]["s3_en"])
        convert = load_lesson(P3 / "P3-EVY-20.yaml")
        convert_parts = [beat.get("part") for beat in convert["beats"] if beat.get("mode") == "clock24"]
        self.assertEqual(convert_parts, ["to24", "to24", "to24", "to24", "to24"])
        self.assertIn("07:05", convert["beats"][4]["s3_en"])
        self.assertIn("16:07", convert["beats"][5]["s3_en"])
        live = next(beat for beat in context["beats"] if beat.get("part") == "context")
        self.assertEqual(DayTime().parameters(live), {"mode": "clock24", "part": "context", "stage": "bare"})
        self.assertEqual(
            json.dumps(DayTime().parameters(live), sort_keys=True),
            '{"mode": "clock24", "part": "context", "stage": "bare"}',
        )
        self.assertEqual(
            [beat.get("stage") for beat in context["beats"] if beat.get("mode") == "clock24"],
            ["bare", "notice", "named", "ask", "compare"],
        )
        self.assertEqual(
            [beat.get("stage") for beat in pairs["beats"] if beat.get("mode") == "clock24"],
            ["anatomy", "zeros", "midnight", "write05", "write07"],
        )
        self.assertEqual(
            [beat.get("stage") for beat in convert["beats"] if beat.get("mode") == "clock24"],
            ["morning", "afternoon", "twelve", "writeam", "writepm"],
        )

    def test_p3_evy_21_and_22_follow_the_official_clock24_batch(self):
        titles = {
            "P3-EVY-21": ("Read 24-hour times aloud", "读出24小时时刻", "讀出24小時時刻"),
            "P3-EVY-22": ("Noon and named-day boundaries", "中午与指定一天的边界", "中午與指定一天的邊界"),
        }
        scenes = [
            "lesson_hook", "day_time", "day_time", "day_time",
            "day_time", "day_time", "steps", "lesson_takeaway",
        ]
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            kinds = [
                item["scene"] if item.get("visual") == "animated" else item.get("visual")
                for item in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes, name)
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有", "也有", "是否", "甚麼", "哪個", "哪一", "把", "也有"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            putonghua = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("_zh")
            )
            for particle in ("唔", "嘅", "啲", "係", "喺", "咗", "咩", "呀"):
                self.assertNotIn(particle, putonghua, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        reading = load_lesson(P3 / "P3-EVY-21.yaml")
        read_parts = [beat.get("part") for beat in reading["beats"] if beat.get("mode") == "clock24"]
        self.assertEqual(read_parts, ["to12", "to12", "to12", "to12", "to12"])
        self.assertIn("7:05 a.m.", reading["beats"][4]["s3_en"])
        self.assertIn("上午7时05分", reading["beats"][4]["s3_zh"])
        self.assertIn("上午7時05分", reading["beats"][4]["s3_zh_hk"])
        self.assertIn("4:07 p.m.", reading["beats"][5]["s3_en"])
        self.assertIn("下午4时07分", reading["beats"][5]["s3_zh"])
        self.assertIn("下午4時07分", reading["beats"][5]["s3_zh_hk"])
        bounds = load_lesson(P3 / "P3-EVY-22.yaml")
        bound_parts = [beat.get("part") for beat in bounds["beats"] if beat.get("mode") == "clock24"]
        self.assertEqual(bound_parts, ["dayends", "dayends", "dayends", "dayends", "dayends"])
        self.assertIn("24:00", bounds["beats"][4]["s3_en"])
        self.assertIn("00:00", bounds["beats"][5]["s3_en"])
        live = next(beat for beat in reading["beats"] if beat.get("part") == "to12")
        self.assertEqual(DayTime().parameters(live), {"mode": "clock24", "part": "to12", "stage": "afternoon"})
        self.assertEqual(
            json.dumps(DayTime().parameters(live), sort_keys=True),
            '{"mode": "clock24", "part": "to12", "stage": "afternoon"}',
        )
        self.assertEqual(
            [beat.get("stage") for beat in reading["beats"] if beat.get("mode") == "clock24"],
            ["afternoon", "morning", "twelve", "readam", "readpm"],
        )
        self.assertEqual(
            [beat.get("stage") for beat in bounds["beats"] if beat.get("mode") == "clock24"],
            ["start", "end", "only2400", "writeend", "writestart"],
        )

    def test_day_time_clock24_stays_opt_in_and_keeps_existing_cache_keys(self):
        before = json.loads((ROOT / "factory" / "fixtures" / "day_time_parameters_batch18.json").read_text())
        kept = []
        for path in sorted((ROOT / "lessons").rglob("*.yaml")):
            if path.name in {
                "P3-EVY-18.yaml", "P3-EVY-19.yaml", "P3-EVY-20.yaml",
                "P3-EVY-21.yaml", "P3-EVY-22.yaml", "youtube_titles.yaml",
            }:
                continue
            lesson = load_lesson(path)
            for beat in lesson.get("beats") or []:
                if beat.get("scene") != "day_time":
                    continue
                params = DayTime().parameters(beat)
                self.assertNotEqual(params.get("mode"), "clock24", path.name)
                kept.append({"file": path.name, "id": beat.get("id"), "params": params})
        self.assertTrue(kept)
        self.assertEqual(kept, before)
        for live, frozen in zip(kept, before):
            self.assertEqual(
                json.dumps(live["params"], sort_keys=True),
                json.dumps(frozen["params"], sort_keys=True),
            )
        context = self._spoken(scene="day_time", mode="clock24", part="context")
        pairs = self._spoken(scene="day_time", mode="clock24", part="pairs")
        to24 = self._spoken(scene="day_time", mode="clock24", part="to24")
        for beat, part in ((context, "context"), (pairs, "pairs"), (to24, "to24")):
            self.assertEqual(scene_problems(beat), [], part)
            self.assertEqual(DayTime().parameters(beat), {"mode": "clock24", "part": part})
            self.assertEqual(
                json.dumps(DayTime().parameters(beat), sort_keys=True),
                json.dumps({"mode": "clock24", "part": part}, sort_keys=True),
            )
            self.assertEqual(labels_for(beat, "zh_hk")["part"], part)
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="clock24")))
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="clock24", part="later")))
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="clock24", part="context", hour=7)))
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="clock24", part="context", stage="morning")))
        staged = self._spoken(scene="day_time", mode="clock24", part="to24", stage="morning")
        self.assertEqual(scene_problems(staged), [])
        self.assertEqual(
            json.dumps(DayTime().parameters(staged), sort_keys=True),
            '{"mode": "clock24", "part": "to24", "stage": "morning"}',
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "clock24", "part": "context"}),
            ("time", "clock24", "context"),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "clock24", "part": "pairs"}),
            ("time", "clock24", "pairs"),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "clock24", "part": "to24"}),
            ("time", "clock24", "to24"),
        )
        from clock24_draw import _day_clock

        self.assertEqual(_day_clock("7:05", "上午", "zh"), "上午7:05")
        self.assertEqual(_day_clock("4:08", "下午", "zh_hk"), "下午4:08")
        self.assertEqual(_day_clock("4:07", "下午", "zh"), "下午4:07")
        self.assertEqual(_day_clock("8:09", "晚上", "zh"), "晚上8:09")
        self.assertEqual(_day_clock("8:09", "晚上", "zh_hk"), "晚上8:09")
        self.assertEqual(_day_clock("12:15", "上午", "zh_hk"), "上午12:15")
        self.assertEqual(_day_clock("12:15", "下午", "zh"), "下午12:15")
        self.assertEqual(_day_clock("4:08", "p.m.", "en"), "4:08 p.m.")
        plain_clock = self._spoken(scene="day_time", mode="clock", hour=3, minute=0, hand="hour")
        self.assertEqual(
            json.dumps(DayTime().parameters(plain_clock), sort_keys=True),
            '{"hand": "hour", "hour": 3, "minute": 0, "mode": "clock"}',
        )
        from anim.layout_qa import probe_beat

        for lang in ("en", "zh", "zh_hk"):
            for frame in ((1920, 1080), (1080, 1920)):
                for beat in (context, pairs, to24):
                    self.assertEqual(probe_beat(beat, lang, frame), [], (beat.get("part"), lang, frame))

        after = json.loads((ROOT / "factory" / "fixtures" / "day_time_parameters_batch19.json").read_text())
        kept19 = []
        for path in sorted((ROOT / "lessons").rglob("*.yaml")):
            if path.name in {"P3-EVY-21.yaml", "P3-EVY-22.yaml", "youtube_titles.yaml"}:
                continue
            lesson = load_lesson(path)
            for beat in lesson.get("beats") or []:
                if beat.get("scene") != "day_time":
                    continue
                params = DayTime().parameters(beat)
                kept19.append({"file": path.name, "id": beat.get("id"), "params": params})
        self.assertTrue(kept19)
        self.assertEqual(kept19, after)
        for live, frozen in zip(kept19, after):
            self.assertEqual(
                json.dumps(live["params"], sort_keys=True),
                json.dumps(frozen["params"], sort_keys=True),
            )
        to12 = self._spoken(scene="day_time", mode="clock24", part="to12")
        dayends = self._spoken(scene="day_time", mode="clock24", part="dayends")
        for beat, part in ((to12, "to12"), (dayends, "dayends")):
            self.assertEqual(scene_problems(beat), [], part)
            self.assertEqual(DayTime().parameters(beat), {"mode": "clock24", "part": part})
            self.assertEqual(
                json.dumps(DayTime().parameters(beat), sort_keys=True),
                json.dumps({"mode": "clock24", "part": part}, sort_keys=True),
            )
            self.assertEqual(labels_for(beat, "zh_hk")["part"], part)
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="clock24", part="to12", stage="writeam")))
        self.assertTrue(scene_problems(self._spoken(scene="day_time", mode="clock24", part="dayends", hour=7)))
        staged12 = self._spoken(scene="day_time", mode="clock24", part="to12", stage="readam")
        self.assertEqual(scene_problems(staged12), [])
        self.assertEqual(
            json.dumps(DayTime().parameters(staged12), sort_keys=True),
            '{"mode": "clock24", "part": "to12", "stage": "readam"}',
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "clock24", "part": "to12"}),
            ("time", "clock24", "to12"),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "clock24", "part": "dayends"}),
            ("time", "clock24", "dayends"),
        )
        for lang in ("en", "zh", "zh_hk"):
            for frame in ((1920, 1080), (1080, 1920)):
                for beat in (to12, dayends, staged12):
                    self.assertEqual(probe_beat(beat, lang, frame), [], (beat.get("part"), beat.get("stage"), lang, frame))
        reading = load_lesson(P3 / "P3-EVY-21.yaml")
        bounds = load_lesson(P3 / "P3-EVY-22.yaml")
        for lang in ("en", "zh", "zh_hk"):
            for frame in ((1920, 1080), (1080, 1920)):
                for lesson in (reading, bounds):
                    for beat in lesson["beats"]:
                        if beat.get("visual") != "animated":
                            continue
                        self.assertEqual(probe_beat(beat, lang, frame), [], (beat.get("id"), lang, frame))

    def test_p3_evy_23_to_25_follow_the_official_weight_batch(self):
        titles = {
            "P3-EVY-23": ("Heavier and lighter", "较重与较轻", "較重與較輕"),
            "P3-EVY-24": ("Compare on a beam balance", "用天平直接比较", "用天平直接比較"),
            "P3-EVY-25": ("Compare with equal-weight units", "用等重单位比较", "用等重單位比較"),
        }
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有", "也有", "是否", "甚麼", "哪個", "哪一", "把"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            putonghua = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("_zh")
            )
            for particle in ("唔", "嘅", "啲", "係", "喺", "咗", "咩", "呀"):
                self.assertNotIn(particle, putonghua, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        meaning = load_lesson(P3 / "P3-EVY-23.yaml")
        meaning_parts = [beat.get("part") for beat in meaning["beats"] if beat.get("scene") == "weight_scale"]
        self.assertEqual(meaning_parts, ["hands", "size", "look", "compare", "hands"])
        compare = next(beat for beat in meaning["beats"] if beat.get("part") == "compare")
        self.assertEqual(WeightScale().parameters(compare), {"mode": "meaning", "part": "compare", "a_g": 62, "b_g": 53})
        self.assertIn("否", meaning["beats"][2]["s3_zh"])
        self.assertIn("唔一定", meaning["beats"][2]["s3_zh_hk"])
        balance = load_lesson(P3 / "P3-EVY-24.yaml")
        balance_parts = [beat.get("part") for beat in balance["beats"] if beat.get("scene") == "weight_scale"]
        self.assertEqual(balance_parts, ["empty", "ready", "tilt", "equal", "swap", "invalid"])
        tilt = next(beat for beat in balance["beats"] if beat.get("part") == "tilt")
        swap = next(beat for beat in balance["beats"] if beat.get("part") == "swap")
        self.assertEqual(WeightScale().parameters(tilt), {"mode": "balance", "part": "tilt", "a": 300, "b": 100, "swapped": False})
        self.assertEqual(WeightScale().parameters(swap), {"mode": "balance", "part": "swap", "a": 100, "b": 300, "swapped": True})
        units = load_lesson(P3 / "P3-EVY-25.yaml")
        unit_parts = [beat.get("part") for beat in units["beats"] if beat.get("scene") == "weight_scale"]
        self.assertEqual(unit_parts, ["choose", "same", "diff", "range", "note"])
        same = next(beat for beat in units["beats"] if beat.get("part") == "same")
        diff = next(beat for beat in units["beats"] if beat.get("part") == "diff")
        span = next(beat for beat in units["beats"] if beat.get("part") == "range")
        self.assertEqual(WeightScale().parameters(same), {"mode": "units", "part": "same", "a_units": 4, "b_units": 6})
        self.assertEqual(WeightScale().parameters(diff), {"mode": "units", "part": "diff", "a_units": 3, "b_units": 5})
        self.assertEqual(WeightScale().parameters(span), {"mode": "units", "part": "range", "low": 4, "high": 5})
        kept = []
        for path in sorted((ROOT / "lessons").rglob("*.yaml")):
            if path.name in {
                "P3-EVY-23.yaml", "P3-EVY-24.yaml", "P3-EVY-25.yaml",
                "P3-EVY-26.yaml", "P3-EVY-27.yaml", "P3-EVY-28.yaml",
                "youtube_titles.yaml",
            }:
                continue
            lesson = load_lesson(path)
            for beat in lesson.get("beats") or []:
                self.assertNotEqual(beat.get("scene"), "weight_scale", path.name)
                if beat.get("scene") == "lesson_takeaway":
                    for cue in beat.get("cues") or []:
                        self.assertNotEqual(cue.get("kind"), "weight", path.name)
                kept.append(path.name)
        self.assertTrue(kept)

    def test_weight_scale_modes_reject_bad_input_and_keep_mode_scoped_keys(self):
        hands = self._spoken(scene="weight_scale", mode="meaning", part="hands")
        size = self._spoken(scene="weight_scale", mode="meaning", part="size")
        look = self._spoken(scene="weight_scale", mode="meaning", part="look")
        compare = self._spoken(scene="weight_scale", mode="meaning", part="compare", a_g=62, b_g=53)
        empty = self._spoken(scene="weight_scale", mode="balance", part="empty")
        ready = self._spoken(scene="weight_scale", mode="balance", part="ready")
        tilt = self._spoken(scene="weight_scale", mode="balance", part="tilt", a=300, b=100, swapped=False)
        equal = self._spoken(scene="weight_scale", mode="balance", part="equal", a=200, b=200, swapped=False)
        swap = self._spoken(scene="weight_scale", mode="balance", part="swap", a=100, b=300, swapped=True)
        invalid = self._spoken(scene="weight_scale", mode="balance", part="invalid")
        choose = self._spoken(scene="weight_scale", mode="units", part="choose")
        same = self._spoken(scene="weight_scale", mode="units", part="same", a_units=4, b_units=6)
        diff = self._spoken(scene="weight_scale", mode="units", part="diff", a_units=3, b_units=5)
        span = self._spoken(scene="weight_scale", mode="units", part="range", low=4, high=5)
        note = self._spoken(scene="weight_scale", mode="units", part="note")
        live = (hands, size, look, compare, empty, ready, tilt, equal, swap, invalid, choose, same, diff, span, note)
        for beat in live:
            self.assertEqual(scene_problems(beat), [], beat)
        self.assertEqual(WeightScale().parameters(hands), {"mode": "meaning", "part": "hands"})
        self.assertEqual(WeightScale().parameters(compare), {"mode": "meaning", "part": "compare", "a_g": 62, "b_g": 53})
        self.assertEqual(WeightScale().parameters(empty), {"mode": "balance", "part": "empty"})
        self.assertEqual(WeightScale().parameters(tilt), {"mode": "balance", "part": "tilt", "a": 300, "b": 100, "swapped": False})
        self.assertEqual(WeightScale().parameters(swap), {"mode": "balance", "part": "swap", "a": 100, "b": 300, "swapped": True})
        self.assertEqual(WeightScale().parameters(same), {"mode": "units", "part": "same", "a_units": 4, "b_units": 6})
        self.assertEqual(WeightScale().parameters(diff), {"mode": "units", "part": "diff", "a_units": 3, "b_units": 5})
        self.assertEqual(WeightScale().parameters(span), {"mode": "units", "part": "range", "low": 4, "high": 5})
        self.assertEqual(WeightScale().parameters(hands), WeightScale().parameters(dict(hands)))
        self.assertNotIn("a_g", WeightScale().parameters(hands))
        self.assertNotIn("a", WeightScale().parameters(empty))
        self.assertNotIn("a_units", WeightScale().parameters(choose))
        self.assertEqual(labels_for(compare, "zh")["a_g"], 62)
        self.assertEqual(labels_for(size, "zh_hk")["part"], "size")
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="grams")))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="scale")))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="scales")))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="records")))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="meaning", part="wide")))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="meaning", part="compare", a_g=0, b_g=53)))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="balance", part="tilt", a=100, b=100)))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="balance", part="equal", a=100, b=200)))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="balance", part="swap", a=100, b=300, swapped=False)))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="units", part="same", a_units=0, b_units=6)))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="units", part="range", low=4, high=6)))
        self.assertEqual(
            takeaway_cue_picture({"kind": "weight", "mode": "meaning", "part": "compare", "a_g": 62, "b_g": 53}),
            ("weight", "meaning", "compare", 62, 53),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "weight", "mode": "balance", "part": "tilt", "a": 300, "b": 100, "swapped": False}),
            ("weight", "balance", "tilt", 300, 100, False),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "weight", "mode": "units", "part": "same", "a_units": 4, "b_units": 6}),
            ("weight", "units", "same", 4, 6, True),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "weight", "mode": "units", "part": "diff", "a_units": 3, "b_units": 5}),
            ("weight", "units", "diff", 3, 5, False),
        )
        self.assertEqual(
            json.dumps(WeightScale().parameters(hands), sort_keys=True),
            '{"mode": "meaning", "part": "hands"}',
        )
        self.assertEqual(
            json.dumps(WeightScale().parameters(compare), sort_keys=True),
            '{"a_g": 62, "b_g": 53, "mode": "meaning", "part": "compare"}',
        )
        from anim.layout_qa import probe_beat

        for lang in ("en", "zh", "zh_hk"):
            for frame in ((1920, 1080), (1080, 1920)):
                for beat in live:
                    self.assertEqual(probe_beat(beat, lang, frame), [], (beat.get("mode"), beat.get("part"), lang, frame))
        meaning = load_lesson(P3 / "P3-EVY-23.yaml")
        live_compare = next(beat for beat in meaning["beats"] if beat.get("part") == "compare")
        self.assertEqual(
            json.dumps(WeightScale().parameters(live_compare), sort_keys=True),
            '{"a_g": 62, "b_g": 53, "mode": "meaning", "part": "compare"}',
        )

    def test_weight_scale_balance_lowers_the_heavier_pan_and_keeps_colours(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim.fonts import prepare_fonts
        from anim.primitives import styled
        import weight_scale_draw as draw

        latin, cjk = prepare_fonts()

        def write(text, size=42, latin=latin, cjk=cjk):
            return styled(str(text), latin, cjk, size)

        def picture(a, b, swapped):
            words = draw._copy("en")
            left_name = words["b"] if swapped else words["a"]
            right_name = words["a"] if swapped else words["b"]
            tilt = draw._heavier_side(a, b, swapped)
            return draw._balance(write, words, left_name, right_name, tilt)

        def fill_hex(mob):
            colour = mob.get_fill_color()
            return str(colour).lower()

        cfg = {
            "pixel_width": 1920,
            "pixel_height": 1080,
            "frame_width": 8.0 * 1920 / 1080,
            "frame_height": 8.0,
            "frame_rate": 8,
            "disable_caching": True,
            "write_to_movie": False,
        }
        with tempconfig(cfg):
            draw._bind()
            heavier_left = picture(300, 100, False)
            self.assertEqual(heavier_left.vf_left_name, "A")
            self.assertEqual(heavier_left.vf_right_name, "B")
            self.assertLess(
                float(heavier_left.vf_left_pan.get_center()[1]),
                float(heavier_left.vf_right_pan.get_center()[1]),
            )
            swapped = picture(100, 300, True)
            self.assertEqual(swapped.vf_left_name, "B")
            self.assertEqual(swapped.vf_right_name, "A")
            self.assertLess(
                float(swapped.vf_left_pan.get_center()[1]),
                float(swapped.vf_right_pan.get_center()[1]),
            )
            self.assertEqual(fill_hex(swapped.vf_left_obj.vf_body), draw.BLOCK_B.lower())
            self.assertEqual(fill_hex(swapped.vf_right_obj.vf_body), draw.BLOCK.lower())
            equal = picture(200, 200, False)
            self.assertLess(
                abs(
                    float(equal.vf_left_pan.get_center()[1])
                    - float(equal.vf_right_pan.get_center()[1])
                ),
                1e-6,
            )
            for pan in (heavier_left.vf_left_pan, heavier_left.vf_right_pan, swapped.vf_left_pan, swapped.vf_right_pan):
                rim = pan.vf_rim
                self.assertAlmostEqual(float(rim.get_start()[1]), float(rim.get_end()[1]), places=5)

    def test_p3_evy_26_to_28_follow_the_official_weight_batch(self):
        titles = {
            "P3-EVY-26": ("Grams and kilograms", "克与公斤", "克與公斤"),
            "P3-EVY-27": ("Choose and read weighing scales", "选秤及读刻度", "選秤及讀刻度"),
            "P3-EVY-28": ("Estimate, weigh and record", "估计、秤量及记录", "估計、秤量及記錄"),
        }
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有", "也有", "是否", "甚麼", "哪個", "哪一", "把", "使用", "作出預測"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("zh_hk")
            )
            self.assertNotIn("是", speech, name)
            putonghua = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("_zh")
            )
            for particle in ("唔", "嘅", "啲", "係", "喺", "咗", "咩", "呀"):
                self.assertNotIn(particle, putonghua, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        grams = load_lesson(P3 / "P3-EVY-26.yaml")
        gram_parts = [beat.get("part") for beat in grams["beats"] if beat.get("scene") == "weight_scale"]
        self.assertEqual(gram_parts, ["symbol", "equal", "tens", "examples", "compare", "convert"])
        compare = next(beat for beat in grams["beats"] if beat.get("part") == "compare")
        convert = next(beat for beat in grams["beats"] if beat.get("part") == "convert")
        self.assertEqual(WeightScale().parameters(compare), {"mode": "grams", "part": "compare", "a_kg": 2, "b_g": 900})
        self.assertEqual(WeightScale().parameters(convert), {"mode": "grams", "part": "convert", "kg": 2})
        scales = load_lesson(P3 / "P3-EVY-27.yaml")
        reads = [
            (beat.get("part"), beat.get("step"), beat.get("index"), beat.get("max"))
            for beat in scales["beats"] if beat.get("scene") == "weight_scale"
        ]
        self.assertEqual(
            reads,
            [
                ("choose", None, None, None),
                ("zero", None, None, None),
                ("ready", None, None, None),
                ("interval", 20, 1, 200),
                ("read", 20, 1, 200),
                ("read", 50, 2, 500),
                ("units", None, None, None),
                ("picture", None, None, None),
            ],
        )
        records = load_lesson(P3 / "P3-EVY-28.yaml")
        record_parts = [
            (beat.get("part"), beat.get("kg"), beat.get("g"))
            for beat in records["beats"] if beat.get("scene") == "weight_scale"
        ]
        self.assertEqual(
            record_parts,
            [("reference", None, None), ("estimate", None, None), ("unit", None, None), ("mixed", 1, 30), ("mixed", 2, 52)],
        )
        mixed = next(beat for beat in records["beats"] if beat.get("g") == 52)
        self.assertEqual(WeightScale().parameters(mixed), {"mode": "records", "part": "mixed", "kg": 2, "g": 52})
        symbol = self._spoken(scene="weight_scale", mode="grams", part="symbol")
        equal = self._spoken(scene="weight_scale", mode="grams", part="equal")
        tens = self._spoken(scene="weight_scale", mode="grams", part="tens")
        examples = self._spoken(scene="weight_scale", mode="grams", part="examples")
        choose = self._spoken(scene="weight_scale", mode="scales", part="choose")
        zero = self._spoken(scene="weight_scale", mode="scales", part="zero")
        ready = self._spoken(scene="weight_scale", mode="scales", part="ready")
        interval = self._spoken(scene="weight_scale", mode="scales", part="interval", step=20, index=1, max=200)
        read20 = self._spoken(scene="weight_scale", mode="scales", part="read", step=20, index=1, max=200)
        read50 = self._spoken(scene="weight_scale", mode="scales", part="read", step=50, index=2, max=500)
        units = self._spoken(scene="weight_scale", mode="scales", part="units")
        picture = self._spoken(scene="weight_scale", mode="scales", part="picture")
        reference = self._spoken(scene="weight_scale", mode="records", part="reference")
        estimate = self._spoken(scene="weight_scale", mode="records", part="estimate")
        unit = self._spoken(scene="weight_scale", mode="records", part="unit")
        mixed30 = self._spoken(scene="weight_scale", mode="records", part="mixed", kg=1, g=30)
        live = (
            symbol, equal, tens, examples, compare, convert, choose, zero, ready, interval,
            read20, read50, units, picture, reference, estimate, unit, mixed30, mixed,
        )
        for beat in live:
            self.assertEqual(scene_problems(beat), [], beat)
        self.assertEqual(WeightScale().parameters(symbol), {"mode": "grams", "part": "symbol"})
        self.assertNotIn("kg", WeightScale().parameters(symbol))
        self.assertNotIn("step", WeightScale().parameters(choose))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="grams", part="wide")))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="grams", part="convert", kg=0)))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="scales", part="read", step=20, index=1, max=100)))
        self.assertTrue(scene_problems(self._spoken(scene="weight_scale", mode="records", part="mixed", kg=0, g=0)))
        self.assertEqual(
            takeaway_cue_picture({"kind": "weight", "mode": "grams", "part": "convert", "kg": 2}),
            ("weight", "grams", "convert", 2),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "weight", "mode": "scales", "part": "read", "step": 20, "index": 1, "max": 200}),
            ("weight", "scales", "read", 20, 1, 200),
        )
        self.assertEqual(
            takeaway_cue_picture({"kind": "weight", "mode": "records", "part": "mixed", "kg": 2, "g": 52}),
            ("weight", "records", "mixed", 2, 52),
        )
        from anim.layout_qa import probe_beat

        for lang in ("en", "zh", "zh_hk"):
            for frame in ((1920, 1080), (1080, 1920)):
                for beat in live:
                    self.assertEqual(probe_beat(beat, lang, frame), [], (beat.get("mode"), beat.get("part"), lang, frame))

    def test_weight_scale_earlier_mode_cache_keys_stay_unchanged(self):
        locked = {
            ("meaning", "hands"): '{"mode": "meaning", "part": "hands"}',
            ("meaning", "compare"): '{"a_g": 62, "b_g": 53, "mode": "meaning", "part": "compare"}',
            ("balance", "empty"): '{"mode": "balance", "part": "empty"}',
            ("balance", "tilt"): '{"a": 300, "b": 100, "mode": "balance", "part": "tilt", "swapped": false}',
            ("balance", "swap"): '{"a": 100, "b": 300, "mode": "balance", "part": "swap", "swapped": true}',
            ("units", "choose"): '{"mode": "units", "part": "choose"}',
            ("units", "same"): '{"a_units": 4, "b_units": 6, "mode": "units", "part": "same"}',
            ("units", "range"): '{"high": 5, "low": 4, "mode": "units", "part": "range"}',
        }
        beats = {
            ("meaning", "hands"): self._spoken(scene="weight_scale", mode="meaning", part="hands"),
            ("meaning", "compare"): self._spoken(scene="weight_scale", mode="meaning", part="compare", a_g=62, b_g=53),
            ("balance", "empty"): self._spoken(scene="weight_scale", mode="balance", part="empty"),
            ("balance", "tilt"): self._spoken(scene="weight_scale", mode="balance", part="tilt", a=300, b=100, swapped=False),
            ("balance", "swap"): self._spoken(scene="weight_scale", mode="balance", part="swap", a=100, b=300, swapped=True),
            ("units", "choose"): self._spoken(scene="weight_scale", mode="units", part="choose"),
            ("units", "same"): self._spoken(scene="weight_scale", mode="units", part="same", a_units=4, b_units=6),
            ("units", "range"): self._spoken(scene="weight_scale", mode="units", part="range", low=4, high=5),
        }
        for key, beat in beats.items():
            self.assertEqual(json.dumps(WeightScale().parameters(beat), sort_keys=True), locked[key], key)
            self.assertNotIn("a_kg", WeightScale().parameters(beat))
            self.assertNotIn("step", WeightScale().parameters(beat))
            self.assertNotIn("kg", WeightScale().parameters(beat))
        for name in ("P3-EVY-23.yaml", "P3-EVY-24.yaml", "P3-EVY-25.yaml"):
            lesson = load_lesson(P3 / name)
            for beat in lesson["beats"]:
                if beat.get("scene") != "weight_scale":
                    continue
                params = WeightScale().parameters(beat)
                self.assertIn(params.get("mode"), {"meaning", "balance", "units"}, name)
                self.assertNotIn("a_kg", params)
                self.assertNotIn("step", params)

    def test_evy28_cantonese_try_step_does_not_leave_a_single_character(self):
        from slides.renderers_special import render_beat
        import slides.renderers_core as renderers_core

        lesson = load_lesson(P3 / "P3-EVY-28.yaml")
        lesson = dict(lesson)
        lesson["format"] = "9:16"
        beat = next(item for item in lesson["beats"] if item.get("id") == "try")
        self.assertTrue(beat.get("clear_caption"))
        self.assertEqual(beat.get("step3_zh_hk"), "秤量之後，將數字同單位一齊寫低")

        captured = {}
        original = renderers_core._portrait_shared_layouts

        def spy(*args, **kwargs):
            lays, block = original(*args, **kwargs)
            captured["lays"] = lays
            captured["floor"] = args[5]
            return lays, block

        renderers_core._portrait_shared_layouts = spy
        try:
            render_beat(beat, lesson, 7, 8, "zh_hk", theme=load_theme(None), stage=3)
        finally:
            renderers_core._portrait_shared_layouts = original

        step3 = captured["lays"][2]
        lines = step3["p"]
        self.assertGreaterEqual(step3["size"], captured["floor"])
        self.assertEqual("".join(lines), "秤量之後，將數字同單位一齊寫低")
        if len(lines) == 1:
            self.assertEqual(lines[0], "秤量之後，將數字同單位一齊寫低")
        else:
            self.assertGreater(sum(1 for ch in lines[-1] if "\u4e00" <= ch <= "\u9fff"), 1)
            self.assertNotEqual(lines[-1].strip(), "低")

    def test_grams_compare_conclusion_uses_chinese_unit_names(self):
        import weight_scale_draw as draw

        zh = draw._later_copy("zh")["two_heavier"]
        hk = draw._later_copy("zh_hk")["two_heavier"]
        en = draw._later_copy("en")["two_heavier"]
        self.assertEqual(zh, "2公斤比900克重")
        self.assertEqual(hk, "2公斤比900克重")
        self.assertIn("公斤", zh)
        self.assertIn("克", zh)
        self.assertIn("公斤", hk)
        self.assertIn("克", hk)
        self.assertNotIn("kg", zh)
        self.assertNotIn(" g", zh)
        self.assertNotIn("kg", hk)
        self.assertNotIn(" g", hk)
        self.assertEqual(en, "2 kg is heavier than 900 g")
        self.assertIn("kg", en)
        self.assertIn("g", en)
        self.assertIn("900克", draw._later_tokens(zh))
        self.assertIn("2公斤", draw._later_tokens(zh))

    def test_weight_scale_dial_pointer_lands_on_the_stated_index(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim.fonts import prepare_fonts
        from anim.primitives import styled
        import weight_scale_draw as draw

        latin, cjk = prepare_fonts()

        def write(text, size=42, latin=latin, cjk=cjk):
            return styled(str(text), latin, cjk, size)

        cfg = {
            "pixel_width": 1920,
            "pixel_height": 1080,
            "frame_width": 8.0 * 1920 / 1080,
            "frame_height": 8.0,
            "frame_rate": 8,
            "disable_caching": True,
            "write_to_movie": False,
        }
        cases = ((20, 1, 200, 20), (50, 2, 500, 100), (20, 0, 200, 0), (50, 10, 500, 500))
        with tempconfig(cfg):
            draw._bind()
            for step, index, maximum, reading in cases:
                dial = draw._dial(step, index, maximum, write, "g")
                self.assertEqual(dial.vf_index, index)
                self.assertEqual(dial.vf_step, step)
                self.assertEqual(dial.vf_reading, reading)
                self.assertEqual(draw.dial_reading(index, step), reading)
                self.assertEqual(len(dial.vf_ticks), 11)
                tick = dial.vf_ticks[index]
                pointer_end = dial.vf_pointer.get_end()
                hub = dial.vf_hub.get_center()
                tick_vec = (float(tick[0]) - float(hub[0]), float(tick[1]) - float(hub[1]))
                point_vec = (float(pointer_end[0]) - float(hub[0]), float(pointer_end[1]) - float(hub[1]))
                cross = tick_vec[0] * point_vec[1] - tick_vec[1] * point_vec[0]
                self.assertAlmostEqual(cross, 0.0, places=5, msg=(step, index))
                self.assertGreater(point_vec[0] * tick_vec[0] + point_vec[1] * tick_vec[1], 0.0)
                expected = draw.dial_point(index, 1.18 * 0.78)
                self.assertAlmostEqual(float(pointer_end[0]), expected[0], places=5)
                self.assertAlmostEqual(float(pointer_end[1]), expected[1], places=5)
                arc_top = float(dial.vf_arc.get_top()[1])
                arc_bottom = float(dial.vf_arc.get_bottom()[1])
                self.assertGreater(arc_top, float(hub[1]) + 0.4)
                self.assertGreater(arc_bottom, float(hub[1]) - 0.08)
                radius = 1.18
                zero_label, _mid_label, max_label = dial.vf_labels[:3]
                self.assertLess(float(zero_label.get_right()[0]), -radius - 0.12)
                self.assertGreater(float(max_label.get_left()[0]), radius + 0.12)
            equal_lines = draw._later_lines("1000 g = 1 kg", write, 42, 3.70)
            self.assertEqual(equal_lines, ["1000 g", "= 1 kg"])
            sum_lines = draw._later_lines("1000 + 30 = 1030", write, 42, 3.70)
            self.assertEqual(sum_lines, ["1000 + 30", "= 1030"])
            self.assertFalse(any(line.endswith("=") for line in equal_lines + sum_lines))
            self.assertIn("100 g", draw._later_tokens("十个100 g合共1 kg"))
            self.assertIn("1 kg", draw._later_tokens("十个100 g合共1 kg"))
            self.assertIn("900 g", draw._later_tokens("2 kg比900 g重"))
            lines = draw._later_lines("2 kg比900 g重", write, 42, 3.20)
            self.assertFalse(any(line.startswith("g") for line in lines), lines)
            self.assertTrue(any("900 g" in line for line in lines), lines)
            self.assertFalse(any(len(line) == 1 for line in lines), lines)
            english = draw._later_lines("Examples, not your measurements", write, 42, 3.70)
            self.assertIn("measurements", english)
            self.assertFalse(any(line in {"nts", "measureme"} for line in english), english)


class ShapeQuadTest(unittest.TestCase):
    """Line segments, adjacent and opposite sides, squares, and rectangles.

    The new pictures are opt-in. shape_line marks and flat_shape one/row/turn
    keep their parameters when the new fields are absent, and they ignore
    those fields when a lesson sets them on the old part.
    """

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_old_parts_ignore_the_new_fields(self):
        plain = self._spoken(scene="shape_line", part="marks", n=3)
        extra = self._spoken(
            scene="shape_line", part="marks", n=3, straight=1, turn=45, story="short",
        )
        self.assertEqual(REGISTRY["shape_line"].parameters(plain), {"part": "marks", "n": 3})
        self.assertEqual(REGISTRY["shape_line"].parameters(extra), {"part": "marks", "n": 3})
        self.assertEqual(
            REGISTRY["shape_line"].labels(plain, "en"),
            REGISTRY["shape_line"].labels(extra, "en"),
        )
        self.assertEqual(scene_spec(plain, "en"), scene_spec(extra, "en"))
        self.assertNotIn("which", REGISTRY["shape_line"].labels(plain, "zh"))
        links = self._spoken(scene="shape_line", part="links", straight=1, turn=45, story="short")
        self.assertEqual(scene_problems(links), [])
        self.assertEqual(
            REGISTRY["shape_line"].parameters(links),
            {"part": "links", "straight": 1, "turn": 45, "story": "short"},
        )
        self.assertEqual(REGISTRY["shape_line"].labels(links, "en")["which"], 1)
        self.assertNotIn("n", REGISTRY["shape_line"].parameters(links))
        self.assertTrue(scene_problems(self._spoken(
            scene="shape_line", part="links", straight=3, turn=0, story="join",
        )))
        flat = self._spoken(scene="flat_shape", part="one", kind="triangle", w=140, h=90, a=65, highlight=[0])
        self.assertEqual(
            REGISTRY["flat_shape"].parameters(flat),
            {"part": "one", "kind": "triangle", "items": [], "turn": 20},
        )
        self.assertNotIn("w", REGISTRY["flat_shape"].labels(flat, "en"))
        turned = self._spoken(scene="flat_shape", part="turn", kind="quad", turn=0, w=110, checks=True)
        self.assertEqual(REGISTRY["flat_shape"].parameters(turned)["turn"], 20)
        self.assertNotIn("checks", REGISTRY["flat_shape"].parameters(turned))
        sides = self._spoken(
            scene="flat_shape", part="sides", w=140, h=90, a=65, highlight=[0, 1], also=[3], labels=True,
        )
        self.assertEqual(scene_problems(sides), [])
        self.assertEqual(
            REGISTRY["flat_shape"].parameters(sides)["highlight"],
            [0, 1],
        )
        self.assertEqual(REGISTRY["flat_shape"].parameters(sides)["also"], [3])
        self.assertEqual(REGISTRY["flat_shape"].parameters(sides)["turn"], 0)
        self.assertEqual(REGISTRY["flat_shape"].parameters(self._spoken(
            scene="flat_shape", part="outline", w=140,
        )), {"part": "outline"})
        self.assertTrue(scene_problems(self._spoken(
            scene="flat_shape", part="sides", w=140, h=90, a=65, highlight=[0, 0],
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="flat_shape", part="model", w=110, h=110, a=90, repair=True,
        )))
        self.assertEqual(
            takeaway_cue_picture({"kind": "links", "straight": 1, "turn": 45, "short": True}),
            ("links", 1, 45, True),
        )
        self.assertEqual(takeaway_cue_picture({"kind": "outline"}), ("outline",))
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "quad", "w": 110, "h": 110, "a": 90, "checks": True, "labels": True,
            }),
            ("quad", 110, 110, 90, 0, (), (), True, False, True),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "quad", "w": 150, "h": 75, "a": 60, "model": True, "mark": True,
            }),
            ("quad", 150, 75, 60, 0, (), (), False, True, False),
        )
        self.assertEqual(
            takeaway_cue_picture({
                "kind": "quad", "w": 150, "h": 75, "a": 60, "model": True, "mark": False,
            }),
            ("quad", 150, 75, 60, 0, (), (), False, True, False, False),
        )
        self.assertIsNone(takeaway_cue_picture({
            "kind": "quad", "w": 150, "h": 75, "a": 60, "model": True, "mark": "no",
        }))
        quiet = self._spoken(
            scene="lesson_takeaway", motif="shapes",
            s1_en="One.", s2_en="Two.", s3_en="Three.",
        )
        shown = self._spoken(
            scene="lesson_takeaway", motif="shapes", shown=True,
            s1_en="One.", s2_en="Two.", s3_en="Three.",
        )
        self.assertNotIn("shown", REGISTRY["lesson_takeaway"].parameters(quiet))
        self.assertNotIn("shown", REGISTRY["lesson_takeaway"].labels(quiet, "en"))
        self.assertEqual(REGISTRY["lesson_takeaway"].parameters(shown)["shown"], True)
        self.assertEqual(REGISTRY["lesson_takeaway"].labels(shown, "en")["shown"], True)
        self.assertNotEqual(scene_spec(quiet, "en"), scene_spec(shown, "en"))
        self.assertIsNone(takeaway_cue_picture({"kind": "links", "straight": 4, "turn": 0}))
        self.assertIsNone(takeaway_cue_picture({"kind": "quad", "w": 10, "h": 110, "a": 90}))
        plain_model = self._spoken(
            scene="flat_shape", part="model", w=110, h=110, a=60, repair=True,
        )
        tagged = self._spoken(
            scene="flat_shape", part="model", w=110, h=110, a=60, repair=True,
            push=False, stage=1,
        )
        self.assertEqual(
            REGISTRY["flat_shape"].parameters(plain_model),
            REGISTRY["flat_shape"].parameters(tagged),
        )
        self.assertNotIn("push", REGISTRY["flat_shape"].parameters(plain_model))
        self.assertNotIn("stage", REGISTRY["flat_shape"].parameters(plain_model))
        self.assertNotIn("push", REGISTRY["flat_shape"].labels(plain_model, "en"))
        self.assertEqual(scene_spec(plain_model, "en"), scene_spec(tagged, "en"))
        build = self._spoken(scene="flat_shape", part="build", stage=2)
        self.assertEqual(scene_problems(build), [])
        self.assertEqual(
            REGISTRY["flat_shape"].parameters(build),
            {"part": "build", "stage": 2},
        )
        self.assertTrue(scene_problems(self._spoken(scene="flat_shape", part="build", stage=4)))
        pushed = self._spoken(
            scene="flat_shape", part="model", w=150, h=75, a=90, push=True, repair=False,
        )
        self.assertEqual(scene_problems(pushed), [])
        self.assertEqual(
            REGISTRY["flat_shape"].parameters(pushed),
            {"part": "model", "w": 150, "h": 75, "a": 90, "turn": 0, "push": True},
        )
        self.assertNotIn("repair", REGISTRY["flat_shape"].parameters(pushed))
        self.assertTrue(scene_problems(self._spoken(
            scene="flat_shape", part="model", w=150, h=75, a=90, push=True, repair=True,
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="flat_shape", part="model", w=150, h=75, a=60, push=True, repair=False,
        )))
        checked = self._spoken(
            scene="flat_shape", part="check", w=145, h=80, a=90, turn=30,
            labels=True, checks=True, push=True, stage=3,
        )
        self.assertNotIn("push", REGISTRY["flat_shape"].parameters(checked))
        self.assertNotIn("stage", REGISTRY["flat_shape"].parameters(checked))
        self.assertEqual(
            takeaway_cue_picture({"kind": "grid", "stage": 2}),
            ("grid", 2),
        )
        self.assertIsNone(takeaway_cue_picture({"kind": "grid", "stage": 4}))

    def test_geometry_matches_the_official_drawings(self):
        from quad_draw import (
            construct_layout,
            corner_degrees,
            letter_route,
            link_routes,
            outline_is_indented,
            outline_points,
            parallelogram,
            shares_vertex,
            side_lengths,
            straight_letter,
        )

        for turn in (0, 45, 90):
            lengths = link_routes(turn)["lengths"]
            self.assertEqual(lengths[0], min(lengths))
            self.assertLess(lengths[0], lengths[1] - 1)
            self.assertLess(lengths[0], lengths[2] - 1)
            self.assertAlmostEqual(lengths[0], link_routes(0)["lengths"][0], delta=0.01)
        for straight in (0, 1, 2):
            self.assertEqual(letter_route(straight, straight), 0)
            self.assertEqual(straight_letter(straight), "ABC"[straight])
        self.assertTrue(shares_vertex(0, 1))
        self.assertTrue(shares_vertex(0, 3))
        self.assertFalse(shares_vertex(0, 2))
        self.assertFalse(shares_vertex(1, 3))
        outline = outline_points()
        self.assertEqual(len(outline), 4)
        self.assertTrue(outline_is_indented(outline))
        lengths = side_lengths(outline)
        self.assertGreater(max(lengths) - min(lengths), 5)
        self.assertFalse(_quad_edges_cross(outline))

        def angles_near(points, expected):
            for found in corner_degrees(points):
                self.assertAlmostEqual(found, expected, delta=1.5)

        square = parallelogram(110, 110, 90, 0)
        self.assertLess(max(side_lengths(square)) - min(side_lengths(square)), 0.01)
        angles_near(square, 90)
        larger = parallelogram(130, 130, 90, 45)
        self.assertAlmostEqual(
            side_lengths(larger)[0] / side_lengths(square)[0], 130 / 110, delta=0.01,
        )
        bare = parallelogram(130, 130, 90, 0)
        turned = parallelogram(130, 130, 90, 45)
        self.assertTrue(_same_turn(bare, turned, 45))
        rect = parallelogram(150, 75, 90, 0)
        sides = side_lengths(rect)
        self.assertAlmostEqual(sides[0], sides[2], delta=0.01)
        self.assertAlmostEqual(sides[1], sides[3], delta=0.01)
        self.assertGreater(abs(sides[0] - sides[1]), 10)
        angles_near(rect, 90)
        spun = parallelogram(150, 75, 90, 110)
        self.assertTrue(_same_turn(rect, spun, 110))
        pushed = parallelogram(110, 110, 60, 0)
        self.assertLess(max(side_lengths(pushed)) - min(side_lengths(pushed)), 0.01)
        self.assertTrue(any(abs(a - 90) > 20 for a in corner_degrees(pushed)))
        repaired = parallelogram(110, 110, 90, 0)
        self.assertAlmostEqual(side_lengths(pushed)[0], side_lengths(repaired)[0], delta=0.01)
        rhomb = parallelogram(150, 75, 60, 0)
        rhomb_sides = side_lengths(rhomb)
        self.assertAlmostEqual(rhomb_sides[0], rhomb_sides[2], delta=0.01)
        self.assertAlmostEqual(rhomb_sides[1], rhomb_sides[3], delta=0.01)
        self.assertTrue(any(abs(a - 90) > 20 for a in corner_degrees(rhomb)))
        self.assertAlmostEqual(rhomb_sides[0], side_lengths(rect)[0], delta=0.01)
        self.assertAlmostEqual(rhomb_sides[1], side_lengths(rect)[1], delta=0.01)
        grid = construct_layout()
        self.assertEqual(len(grid["dots"]), 63)
        self.assertAlmostEqual(grid["ab"] / grid["ad"], 2.0, delta=0.01)
        self.assertAlmostEqual(grid["tool_leg"] / grid["ad"], 2.5 / 3.0, delta=0.01)
        built = grid["corners"]
        angles_near(built, 90)
        self.assertAlmostEqual(built[0][1], built[1][1], delta=0.01)
        self.assertAlmostEqual(built[0][0], built[3][0], delta=0.01)
        self.assertGreater(built[1][0], built[0][0])
        self.assertGreater(built[3][1], built[0][1])

    def test_lessons_follow_the_official_quad_batch(self):
        titles = {
            "P2-SHP-17": ("Line segments join two points", "线段连接两点", "線段連接兩點"),
            "P2-SHP-18": ("Four sides: adjacent and opposite", "四条边：邻边与对边", "四條邊：鄰邊與對邊"),
            "P2-SHP-19": ("Check square properties", "检查正方形性质", "檢查正方形性質"),
            "P2-SHP-20": ("Check rectangle properties", "检查长方形性质", "檢查長方形性質"),
        }
        scenes = {
            "P2-SHP-17": ["lesson_hook", "shape_line", "shape_line", "shape_line", "steps", "lesson_takeaway"],
            "P2-SHP-18": ["lesson_hook", "flat_shape", "flat_shape", "flat_shape", "steps", "lesson_takeaway"],
            "P2-SHP-19": ["lesson_hook", "flat_shape", "flat_shape", "flat_shape", "steps", "lesson_takeaway"],
            "P2-SHP-20": ["lesson_hook", "flat_shape", "flat_shape", "flat_shape", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson["beats"][0].get("motif"), "shapes", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            self.assertIn(lesson["beats"][0].get("kind"), {"line", "quad"}, name)
            for cue in lesson["beats"][-1].get("cues") or []:
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            blob = putonghua + cantonese + _beat_lines(lesson, "en")
            for banned in ("degree", "degrees", "°"):
                self.assertNotIn(banned, blob.lower() if banned.isascii() else blob, name)
            self.assertFalse(any(ch.isdigit() for ch in blob), name)
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                pages = caption_pages(sentence)
                                self.assertEqual(len(pages), 1, (name, key, sentence, pages))
                                for page in pages:
                                    flat = page.replace("\n", "")
                                    for token in ("AB", "BC", "CD", "DA"):
                                        if token in flat:
                                            self.assertTrue(
                                                any(token in line for line in page.split("\n")),
                                                (name, key, page),
                                            )


    def test_draw_and_repair_lessons_follow_the_official_batch(self):
        titles = {
            "P2-SHP-21": ("Draw with a ruler and set square", "用间尺及三角尺作图", "用間尺及三角尺作圖"),
            "P2-SHP-22": ("Make, test and repair shapes", "制作、检查及修正图形", "製作、檢查及修正圖形"),
        }
        scenes = {
            "P2-SHP-21": ["lesson_hook", "flat_shape", "flat_shape", "flat_shape", "steps", "lesson_takeaway"],
            "P2-SHP-22": ["lesson_hook", "flat_shape", "flat_shape", "flat_shape", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson["beats"][0].get("motif"), "shapes", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            takeaway = lesson["beats"][-1]
            self.assertTrue(takeaway.get("shown"), name)
            for cue in takeaway.get("cues") or []:
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
            if name == "P2-SHP-21":
                self.assertEqual(takeaway["s2_en"], "Draw the next sides at right angles to AB.")
                self.assertEqual(takeaway["s2_zh"], "旁边两条边要和AB成直角。")
                self.assertEqual(takeaway["s2_zh_hk"], "隔離兩條邊要同AB成直角。")
            else:
                self.assertIs(takeaway["cues"][1].get("mark"), False)
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            blob = putonghua + cantonese + _beat_lines(lesson, "en")
            for banned in ("degree", "degrees", "°"):
                self.assertNotIn(banned, blob.lower() if banned.isascii() else blob, name)
            digits = {ch for ch in blob if ch.isdigit()}
            if name == "P2-SHP-21":
                self.assertEqual(digits, {"3", "6"}, name)
                self.assertIn("尺子", spoken_zh(lesson))
                self.assertNotIn("间尺", spoken_zh(lesson))
                self.assertIn("間尺", spoken)
            else:
                self.assertEqual(digits, set(), name)
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                pages = caption_pages(sentence)
                                self.assertEqual(len(pages), 1, (name, key, sentence, pages))
                                for page in pages:
                                    flat = page.replace("\n", "")
                                    for token in ("AB", "BC", "CD", "DA"):
                                        if token in flat:
                                            self.assertTrue(
                                                any(token in line for line in page.split("\n")),
                                                (name, key, page),
                                            )

    def test_metre_lessons_follow_the_official_batch(self):
        titles = {
            "P2-EVY-01": ("Build and recognise one metre", "制作及认识一米", "製作及認識一米"),
            "P2-EVY-02": ("Choose tools and measure carefully", "选量具及小心量度", "選量具及小心量度"),
            "P2-EVY-03": ("Read and compare lengths and distances", "读取及比较长度与距离", "讀取及比較長度與距離"),
            "P2-EVY-04": ("Record metres and centimetres", "记录米与厘米", "記錄米與厘米"),
        }
        scenes = {
            "P2-EVY-01": ["lesson_hook", "measure_line", "measure_line", "steps", "lesson_takeaway"],
            "P2-EVY-02": ["lesson_hook", "measure_line", "measure_line", "measure_line", "steps", "lesson_takeaway"],
            "P2-EVY-03": ["lesson_hook", "measure_line", "measure_line", "measure_line", "steps", "lesson_takeaway"],
            "P2-EVY-04": ["lesson_hook", "measure_line", "measure_line", "measure_line", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(sum(int(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"], name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson["beats"][0].get("motif"), "measure", name)
        if name == "P2-EVY-03":
            self.assertEqual(lesson["beats"][0].get("kind"), "ribbon", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            takeaway = lesson["beats"][-1]
            self.assertTrue(takeaway.get("shown"), name)
            self.assertLessEqual(len(takeaway.get("cues") or []), 4, name)
            for cue in takeaway.get("cues") or []:
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            blob = putonghua + cantonese + _beat_lines(lesson, "en") + lesson["title_en"]
            self.assertIsNone(__import__("re").search(r"\d+\.\d+", blob), name)
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                pages = caption_pages(sentence)
                                self.assertEqual(len(pages), 1, (name, key, sentence, pages))
        first = load_lesson(P2 / "P2-EVY-01.yaml")["beats"][-1]
        self.assertEqual(first["s3_en"], "1 m = 100 cm.")
        self.assertEqual(
            [cue.get("mode") for cue in first["cues"]],
            ["ruler", "strips", "parts", "joins"],
        )
        self.assertTrue(first["cues"][0].get("unit"))
        third = load_lesson(P2 / "P2-EVY-03.yaml")["beats"][-1]
        self.assertIn("walk around", third["s3_en"])
        self.assertTrue(third["cues"][2].get("route"))
        self.assertNotIn("route", third["cues"][1])
        fourth = load_lesson(P2 / "P2-EVY-04.yaml")["beats"][-1]
        self.assertIn("205", fourth["s2_en"])
        self.assertIn("not 25", fourth["s2_en"])
        self.assertIn("300", fourth["s3_en"])

    def test_reference_and_minute_lessons_follow_the_official_batch(self):
        titles = {
            "P2-EVY-05": ("Measure a personal reference", "量度个人参考长度", "量度個人參考長度"),
            "P2-EVY-06": ("Estimate first, then measure", "先估计，再量度", "先估計，再量度"),
            "P2-EVY-07": ("Experience a minute", "体验1分钟", "體驗1分鐘"),
            "P2-EVY-08": ("Read every minute on a clock", "读钟面每一分钟", "讀鐘面每一分鐘"),
        }
        scenes = {
            "P2-EVY-05": ["lesson_hook", "measure_line", "measure_line", "steps", "lesson_takeaway"],
            "P2-EVY-06": ["lesson_hook", "measure_line", "measure_line", "steps", "lesson_takeaway"],
            "P2-EVY-07": ["lesson_hook", "steps", "day_time", "steps", "lesson_takeaway"],
            "P2-EVY-08": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(sum(int(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"], name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            takeaway = lesson["beats"][-1]
            self.assertTrue(takeaway.get("shown"), name)
            self.assertLessEqual(len(takeaway.get("cues") or []), 4, name)
            for cue in takeaway.get("cues") or []:
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            texts = [lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]]
            for beat in lesson["beats"]:
                texts.extend(value for value in beat.values() if isinstance(value, str))
            for text in texts:
                self.assertIsNone(__import__("re").search(r"\d+\.\d+", text), (name, text))
            blob = putonghua + cantonese + _beat_lines(lesson, "en")
            self.assertNotIn("digital", blob.lower(), name)
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                pages = caption_pages(sentence)
                                self.assertEqual(len(pages), 1, (name, key, sentence, pages))
        five = load_lesson(P2 / "P2-EVY-05.yaml")
        readings = next(beat for beat in five["beats"] if beat["id"] == "readings")
        self.assertEqual((readings["a"], readings["b"]), (58, 60))
        self.assertIn("example pupil", readings["s3_en"])
        self.assertIn("not you", readings["s3_en"])
        six = load_lesson(P2 / "P2-EVY-06.yaml")
        copies = next(beat for beat in six["beats"] if beat["id"] == "copies")
        self.assertEqual((copies["cm"], copies["n"]), (50, 4))
        self.assertTrue(copies.get("about"))
        self.assertIn("about 200 cm", copies["s3_en"])
        self.assertIn("invent", six["beats"][-1]["s4_en"])
        seven = load_lesson(P2 / "P2-EVY-07.yaml")
        face = next(beat for beat in seven["beats"] if beat["id"] == "ticks")
        self.assertTrue(face.get("ticks"))
        self.assertTrue(face.get("fives"))
        self.assertEqual(face["minute"], 0)
        self.assertIn("not a timer", seven["beats"][1]["s3_en"])
        self.assertIn("real minute", seven["beats"][1]["s3_en"])
        self.assertEqual(seven["beats"][1]["step3_en"], "Not a timer")
        self.assertEqual(seven["beats"][1]["step3_zh"], "不是计时器")
        self.assertEqual(seven["beats"][1]["step3_zh_hk"], "唔係計時器")
        eight = load_lesson(P2 / "P2-EVY-08.yaml")
        times = [
            (beat["hour"], beat["minute"])
            for beat in eight["beats"]
            if beat.get("scene") == "day_time"
        ]
        self.assertEqual(times, [(3, 7), (8, 42), (11, 58)])
        for beat in eight["beats"]:
            if beat.get("scene") == "day_time":
                self.assertTrue(beat.get("ticks"), beat["id"])
                self.assertNotIn("fives", beat)
        kept = load_lesson(P1 / "P1-EVY-10.yaml")
        old = next(beat for beat in kept["beats"] if beat.get("minute") == 30)
        self.assertNotIn("ticks", DayTime().parameters(old))
        self.assertEqual(DayTime().parameters(old)["minute"], 30)

    def test_digital_compare_and_elapsed_lessons_follow_the_official_batch(self):
        titles = {
            "P2-EVY-09": ("Digital clocks, earlier and later", "电子钟、较早与较迟", "電子鐘、較早與較遲"),
            "P2-EVY-10": ("Measure and compare minutes", "量度及比较分钟", "量度及比較分鐘"),
            "P2-EVY-11": ("Find the finishing time", "找结束时刻", "找結束時刻"),
            "P2-EVY-12": ("Find how many minutes passed", "找经过多少分钟", "找經過多少分鐘"),
        }
        scenes = {
            "P2-EVY-09": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
            "P2-EVY-10": ["lesson_hook", "steps", "day_time", "day_time", "lesson_takeaway"],
            "P2-EVY-11": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
            "P2-EVY-12": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(sum(int(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"], name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            self.assertEqual(lesson.get("clock"), "own", name)
            takeaway = lesson["beats"][-1]
            self.assertTrue(takeaway.get("shown"), name)
            self.assertLessEqual(len(takeaway.get("cues") or []), 4, name)
            for cue in takeaway.get("cues") or []:
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            texts = [lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]]
            for beat in lesson["beats"]:
                texts.extend(value for value in beat.values() if isinstance(value, str))
            for text in texts:
                self.assertIsNone(__import__("re").search(r"\d+\.\d+", text), (name, text))
            blob = putonghua + cantonese + _beat_lines(lesson, "en")
            self.assertNotIn("Not this film", blob, name)
            self.assertNotIn("不是这部", blob, name)
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                pages = caption_pages(sentence)
                                self.assertEqual(len(pages), 1, (name, key, sentence, pages))

        nine = load_lesson(P2 / "P2-EVY-09.yaml")
        read = next(beat for beat in nine["beats"] if beat["id"] == "read")
        self.assertTrue(read.get("pad"))
        self.assertEqual((read["hour"], read["minute"]), (9, 6))
        minutes = next(beat for beat in nine["beats"] if beat["id"] == "minutes")
        self.assertEqual(
            (minutes["a_hour"], minutes["a_minute"], minutes["b_hour"], minutes["b_minute"], minutes["mid_minute"]),
            (9, 6, 9, 16, 11),
        )
        hours = next(beat for beat in nine["beats"] if beat["id"] == "hours")
        self.assertEqual((hours["a_hour"], hours["a_minute"], hours["b_hour"], hours["b_minute"]), (9, 45, 10, 5))
        self.assertNotIn("mid_hour", hours)

        ten = load_lesson(P2 / "P2-EVY-10.yaml")
        real = next(beat for beat in ten["beats"] if beat["id"] == "real")
        self.assertEqual(real["step3_en"], "Not a timer")
        self.assertEqual(real["step3_zh"], "不是计时器")
        self.assertEqual(real["step3_zh_hk"], "唔係計時器")
        self.assertIn("did not measure", real["s3_en"])
        example = next(beat for beat in ten["beats"] if beat["id"] == "example")
        equal = next(beat for beat in ten["beats"] if beat["id"] == "equal")
        self.assertEqual((example["a"], example["b"]), (2, 3))
        self.assertEqual((equal["a"], equal["b"]), (4, 4))
        self.assertIn("example records", example["s1_en"])

        eleven = load_lesson(P2 / "P2-EVY-11.yaml")
        finishes = [
            (beat["hour"], beat["minute"], beat["duration"], beat["ask"])
            for beat in eleven["beats"]
            if beat.get("scene") == "day_time"
        ]
        self.assertEqual(finishes, [(3, 20, 15, "finish"), (3, 50, 20, "finish"), (2, 15, 60, "finish")])
        self.assertIn("3:70", next(beat for beat in eleven["beats"] if beat["id"] == "cross")["s3_en"])

        twelve = load_lesson(P2 / "P2-EVY-12.yaml")
        elapsed = [
            (beat["hour"], beat["minute"], beat["duration"], beat["ask"])
            for beat in twelve["beats"]
            if beat.get("scene") == "day_time"
        ]
        self.assertEqual(elapsed, [(4, 5, 20, "elapsed"), (4, 35, 35, "elapsed"), (2, 15, 60, "elapsed")])
        self.assertIn("not zero", next(beat for beat in twelve["beats"] if beat["id"] == "sixty")["s3_en"].lower())
        last = twelve["beats"][-1]["cues"][-1]
        self.assertEqual(last["mode"], "forward")
        self.assertEqual(last["ask"], "elapsed")
        self.assertEqual((last["hour"], last["minute"], last["duration"]), (4, 5, 20))

    def test_calendar_day_lessons_follow_the_official_batch(self):
        titles = {
            "P2-EVY-13": ("A whole day, morning and afternoon", "一天、上午与下午", "一天、上午與下午"),
            "P2-EVY-14": ("Noon, midnight and the next day", "中午、午夜与下一天", "中午、午夜與下一天"),
            "P2-EVY-15": ("Read all twelve month lengths", "读十二个月的日数", "讀十二個月的日數"),
            "P2-EVY-16": ("Common years and leap years", "平年与闰年", "平年與閏年"),
        }
        scenes = {
            "P2-EVY-13": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
            "P2-EVY-14": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
            "P2-EVY-15": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
            "P2-EVY-16": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertNotIn("format", lesson, name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(sum(int(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"], name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            self.assertEqual(lesson.get("clock"), "own", name)
            takeaway = lesson["beats"][-1]
            self.assertTrue(takeaway.get("shown"), name)
            self.assertLessEqual(len(takeaway.get("cues") or []), 4, name)
            self.assertEqual(len(takeaway.get("cues") or []), 4, name)
            for cue in takeaway.get("cues") or []:
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            texts = [lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]]
            for beat in lesson["beats"]:
                texts.extend(value for value in beat.values() if isinstance(value, str))
            for text in texts:
                self.assertIsNone(__import__("re").search(r"\d+\.\d+", text), (name, text))
            blob = putonghua + cantonese + _beat_lines(lesson, "en")
            self.assertNotIn("24:00", blob, name)
            self.assertNotIn("12 a.m.", blob.lower(), name)
            self.assertNotIn("12 p.m.", blob.lower(), name)
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                pages = caption_pages(sentence)
                                self.assertEqual(len(pages), 1, (name, key, sentence, pages))

        thirteen = load_lesson(P2 / "P2-EVY-13.yaml")
        self.assertEqual(
            [beat.get("mode") for beat in thirteen["beats"] if beat.get("scene") == "day_time"],
            ["halves", "period", "period"],
        )
        morning = next(beat for beat in thirteen["beats"] if beat["id"] == "morning")
        self.assertEqual((morning["hour"], morning["minute"], morning["period"], morning["face"]), (8, 5, "am", "analogue"))
        afternoon = next(beat for beat in thirteen["beats"] if beat["id"] == "afternoon")
        self.assertEqual((afternoon["hour"], afternoon["minute"], afternoon["period"], afternoon["face"]), (3, 20, "pm", "digital"))
        self.assertIn("not that clock", thirteen["beats"][4]["s3_en"])

        fourteen = load_lesson(P2 / "P2-EVY-14.yaml")
        self.assertEqual(
            [beat.get("part") for beat in fourteen["beats"] if beat.get("mode") == "boundary"],
            ["noon", "midnight", "cards"],
        )
        self.assertEqual(fourteen["beats"][-1]["cues"][-1]["mode"], "halves")

        fifteen = load_lesson(P2 / "P2-EVY-15.yaml")
        january = next(beat for beat in fifteen["beats"] if beat["id"] == "last")
        self.assertEqual(january["months"], [[2027, 1], [2027, 4]])
        self.assertEqual(next(beat for beat in fifteen["beats"] if beat["id"] == "check")["months"], [[2027, 2]])
        self.assertIn("did not read", next(beat for beat in fifteen["beats"] if beat["id"] == "try")["s3_en"])

        sixteen = load_lesson(P2 / "P2-EVY-16.yaml")
        compared = next(beat for beat in sixteen["beats"] if beat["id"] == "compare")
        self.assertEqual(compared["months"], [[2026, 2], [2027, 2], [2028, 2]])
        self.assertNotIn("blanks", compared)
        self.assertNotIn("blanks", DayTime().parameters(compared))
        marked = next(beat for beat in fifteen["beats"] if beat["id"] == "last")
        self.assertTrue(marked.get("blanks"))
        self.assertEqual(DayTime().parameters(marked).get("blanks"), True)
        self.assertEqual(next(beat for beat in sixteen["beats"] if beat["id"] == "common")["year"], 2027)
        self.assertEqual(next(beat for beat in sixteen["beats"] if beat["id"] == "leap")["year"], 2028)
        self.assertNotIn("divisib", _beat_lines(sixteen, "en").lower())
        for beat in list(fifteen["beats"]) + list(sixteen["beats"]):
            if beat.get("scene") != "day_time":
                continue
            self.assertNotIn("marks", DayTime().parameters(beat), beat.get("id"))

    def test_event_and_note_lessons_follow_the_official_batch(self):
        titles = {
            "P2-EVY-17": ("Count the days of an event", "计算活动日数", "計算活動日數"),
            "P2-EVY-18": ("Find the first or last date", "找开始或结束日期", "找開始或結束日期"),
            "P2-EVY-19": ("Meet Hong Kong notes", "认识香港纸币", "認識香港紙幣"),
            "P2-EVY-20": ("Read higher prices", "读较大的标价", "讀較大的標價"),
        }
        scenes = {
            "P2-EVY-17": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
            "P2-EVY-18": ["lesson_hook", "day_time", "day_time", "day_time", "steps", "lesson_takeaway"],
            "P2-EVY-19": ["lesson_hook", "note_value", "note_value", "note_value", "steps", "lesson_takeaway"],
            "P2-EVY-20": ["lesson_hook", "note_value", "note_value", "note_value", "steps", "lesson_takeaway"],
        }
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in scenes.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, expected, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                titles[name],
                name,
            )
            self.assertEqual(sum(int(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"], name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            takeaway = lesson["beats"][-1]
            self.assertEqual(len(takeaway.get("cues") or []), 4, name)
            for cue in takeaway["cues"]:
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            if name in {"P2-EVY-17", "P2-EVY-18"}:
                texts = [lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]]
                for beat in lesson["beats"]:
                    texts.extend(value for value in beat.values() if isinstance(value, str))
                for text in texts:
                    self.assertIsNone(__import__("re").search(r"\d+\.\d+", text), (name, text))
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                pages = caption_pages(sentence)
                                self.assertEqual(len(pages), 1, (name, key, sentence, pages))

        seventeen = load_lesson(P2 / "P2-EVY-17.yaml")
        both = next(beat for beat in seventeen["beats"] if beat["id"] == "both")
        self.assertEqual(both["marks"], [[1, 10], [1, 11], [1, 12]])
        self.assertEqual(DayTime().parameters(both)["answer"], "count")
        self.assertNotIn("marks", DayTime().parameters(load_lesson(P2 / "P2-EVY-15.yaml")["beats"][1]))
        across = next(beat for beat in seventeen["beats"] if beat["id"] == "across")
        self.assertEqual(across["months"], [[2027, 1], [2027, 2]])
        self.assertEqual(len(across["marks"]), 4)
        self.assertTrue(across.get("blanks"))
        self.assertIn("did not save", next(beat for beat in seventeen["beats"] if beat["id"] == "try")["s3_en"])
        third = next(beat for beat in seventeen["beats"] if beat["id"] == "takeaway")["cues"][2]
        self.assertTrue(third.get("blanks"))
        self.assertNotIn("marks", third)
        self.assertNotIn("answer", third)

        eighteen = load_lesson(P2 / "P2-EVY-18.yaml")
        last = next(beat for beat in eighteen["beats"] if beat["id"] == "last")
        self.assertEqual(last["marks"], [[4, 29], [4, 30], [5, 1], [5, 2]])
        self.assertEqual(last["answer"], "last")
        back = next(beat for beat in eighteen["beats"] if beat["id"] == "back")
        self.assertEqual(back["marks"][0], [2, 28])
        self.assertEqual(back["answer"], "first")
        year = next(beat for beat in eighteen["beats"] if beat["id"] == "year")
        self.assertEqual(year["months"], [[2028, 2], [2028, 3]])
        self.assertEqual(year["marks"][0], [2, 29])
        self.assertIn("did not read", next(beat for beat in eighteen["beats"] if beat["id"] == "try")["s3_en"])

        nineteen = load_lesson(P2 / "P2-EVY-19.yaml")
        values = next(beat for beat in nineteen["beats"] if beat["id"] == "values")
        self.assertEqual(values["values"], [10, 20, 50, 100, 500, 1000])
        equal = next(beat for beat in nineteen["beats"] if beat["id"] == "equal")
        self.assertTrue(equal.get("coin"))
        self.assertIn("not real notes", next(beat for beat in nineteen["beats"] if beat["id"] == "try")["s3_en"])
        self.assertEqual(NoteValue().parameters(values)["part"], "row")
        self.assertNotIn("values", CoinRow().parameters({"part": "show", "coins": [100], "visual": "animated", "scene": "coin_row"}))

        twenty = load_lesson(P2 / "P2-EVY-20.yaml")
        book = next(beat for beat in twenty["beats"] if beat["id"] == "book")
        bag = next(beat for beat in twenty["beats"] if beat["id"] == "bag")
        desk = next(beat for beat in twenty["beats"] if beat["id"] == "desk")
        self.assertEqual((book["dollars"], book["cents"]), (23, 50))
        self.assertEqual((bag["dollars"], bag["cents"]), (205, 0))
        self.assertEqual((desk["dollars"], desk["cents"]), (1000, 0))
        self.assertTrue(desk.get("whole"))
        self.assertFalse(bag.get("whole"))
        self.assertIn("$23.50", book["s1_en"])
        self.assertIn("$1000.00", desk["s1_en"])
        self.assertIn("not that price tag", next(beat for beat in twenty["beats"] if beat["id"] == "try")["s3_en"])


    def test_count_exchange_payment_lessons_follow_the_official_batch(self):
        titles = {
            "P2-EVY-21": ("Count notes and coins", "点算纸币与硬币", "點算紙幣與硬幣"),
            "P2-EVY-22": (
                "Exchange $10, $20, $50 and $100 notes",
                "兑换$10、$20、$50及$100纸币",
                "兌換$10、$20、$50及$100紙幣",
            ),
            "P2-EVY-23": (
                "Larger exchanges and exact payment",
                "较大面值兑换及刚好付款",
                "較大面值兌換及剛好付款",
            ),
        }
        scenes = ["lesson_hook", "note_value", "note_value", "note_value", "steps", "lesson_takeaway"]
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in titles.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                expected,
                name,
            )
            self.assertEqual(sum(int(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"], name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            takeaway = lesson["beats"][-1]
            self.assertEqual(len(takeaway.get("cues") or []), 4, name)
            for cue in takeaway["cues"]:
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                pages = caption_pages(sentence)
                                self.assertEqual(len(pages), 1, (name, key, sentence, pages))

        nineteen = load_lesson(P2 / "P2-EVY-19.yaml")
        values = next(beat for beat in nineteen["beats"] if beat["id"] == "values")
        equal = next(beat for beat in nineteen["beats"] if beat["id"] == "equal")
        self.assertEqual(
            NoteValue().parameters(values),
            {"part": "row", "values": [10, 20, 50, 100, 500, 1000]},
        )
        self.assertEqual(NoteValue().parameters(equal), {"part": "same", "value": 10, "coin": True})
        twenty = load_lesson(P2 / "P2-EVY-20.yaml")
        book = next(beat for beat in twenty["beats"] if beat["id"] == "book")
        desk = next(beat for beat in twenty["beats"] if beat["id"] == "desk")
        self.assertEqual(
            NoteValue().parameters(book),
            {"part": "tag", "item": "book", "dollars": 23, "cents": 50},
        )
        self.assertEqual(
            NoteValue().parameters(desk),
            {"part": "tag", "item": "desk", "dollars": 1000, "cents": 0, "whole": True},
        )
        self.assertNotIn(
            "pieces",
            CoinRow().parameters({"part": "show", "coins": [100], "visual": "animated", "scene": "coin_row"}),
        )

        twenty_one = load_lesson(P2 / "P2-EVY-21.yaml")
        tray = next(beat for beat in twenty_one["beats"] if beat["id"] == "tray")
        cents = next(beat for beat in twenty_one["beats"] if beat["id"] == "cents")
        self.assertEqual(sum(piece[1] for piece in tray["pieces"]), 13380)
        self.assertNotIn("dollars", NoteValue().parameters(cents))
        self.assertNotIn("total", NoteValue().parameters(cents))
        self.assertEqual(cents["coins"], [50, 50, 20, 20, 10])
        twenty_two = load_lesson(P2 / "P2-EVY-22.yaml")
        gap = next(beat for beat in twenty_two["beats"] if beat["id"] == "gap")
        reverse = next(beat for beat in twenty_two["beats"] if beat["id"] == "reverse")
        self.assertEqual(reverse["title_zh_hk"], "反方向換")
        self.assertEqual(reverse["title_en"], "The other way")
        self.assertEqual(reverse["title_zh"], "反过来换")
        self.assertEqual(sum(gap["fixed"]) + sum(gap["gap"]), sum(gap["give"]))
        self.assertEqual(gap["gap"], [20, 20])
        twenty_three = load_lesson(P2 / "P2-EVY-23.yaml")
        pay = next(beat for beat in twenty_three["beats"] if beat["id"] == "book")
        self.assertEqual(sum(piece[1] for piece in pay["pieces"]), 2350)
        self.assertIn("one way", pay["s3_en"].lower())



class PictogramLessonTest(unittest.TestCase):
    """Official pictogram batch. Opt-in, so earlier money lessons stay put."""

    def test_pictogram_lessons_follow_the_official_batch(self):
        titles = {
            "P2-EVY-24": ("Organise a collection", "整理资料集", "整理資料集"),
            "P2-EVY-25": ("Title, categories and key", "标题、类别与图例", "標題、類別與圖例"),
            "P2-EVY-26": ("Read horizontal pictograms", "读横向象形图", "讀橫向象形圖"),
            "P2-EVY-27": ("Read vertical pictograms", "读纵向象形图", "讀縱向象形圖"),
            "P2-EVY-28": ("Build and check both forms", "制作及核对两种图", "製作及核對兩種圖"),
        }
        counts = {
            "P2-EVY-24": {
                "mixed": [3, 2, 4],
                "sort": [3, 2, 4],
                "rows": [3, 2, 4],
            },
            "P2-EVY-25": {
                "title": [4, 2, 3],
                "labels": [4, 2, 3],
                "key": [2, 0, 3],
            },
            "P2-EVY-26": {
                "read": [4, 2, 3],
                "match": [4, 2, 3],
                "tie": [3, 3, 0],
            },
            "P2-EVY-27": {
                "columns": [4, 2, 3],
                "stack": [4, 2, 3],
                "both": [4, 2, 3],
            },
            "P2-EVY-28": {
                "sources": ([3, 1, 4], [2, 4, 0]),
                "build": ([3, 1, 4], [2, 4, 0]),
                "check": ([3, 1, 4], [2, 4, 0]),
            },
        }
        scenes = ["lesson_hook", "pictogram", "pictogram", "pictogram", "steps", "lesson_takeaway"]
        cantonese_bits = set("嘅唔喺佢哋嚟咗")
        from mux import caption_lines_for, caption_pages, _sentences

        for name, expected in titles.items():
            path = P2 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            kinds = [
                beat["scene"] if beat.get("visual") == "animated" else beat.get("visual")
                for beat in lesson["beats"]
            ]
            self.assertEqual(kinds, scenes, name)
            self.assertEqual(
                (lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]),
                expected,
                name,
            )
            self.assertEqual(sum(int(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"], name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P2", name)
            self.assertEqual(lesson["beats"][0].get("motif"), "charts", name)
            self.assertEqual(lesson.get("caption_lines"), 2, name)
            for beat_id, spec in counts[name].items():
                beat = next(item for item in lesson["beats"] if item["id"] == beat_id)
                if isinstance(spec, tuple):
                    self.assertEqual(beat["counts"], spec[0], name)
                    self.assertEqual(beat["also"], spec[1], name)
                else:
                    self.assertEqual(beat["counts"], spec, name)
                    self.assertNotIn("also", beat, name)
            takeaway = lesson["beats"][-1]
            self.assertEqual(len(takeaway.get("cues") or []), 4, name)
            for cue in takeaway["cues"]:
                self.assertEqual(cue.get("kind"), "chart", name)
                self.assertIsNotNone(takeaway_cue_picture(cue), (name, cue))
            cantonese = _beat_lines(lesson, "zh_hk") + lesson["title_zh_hk"]
            for banned in ("嗎", "吗", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            spoken = "".join(
                value
                for beat in lesson["beats"]
                for key, value in beat.items()
                if isinstance(value, str) and key.endswith("zh_hk") and not key.startswith("title")
            )
            self.assertNotIn("是", spoken, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            putonghua = _beat_lines(lesson, "zh") + lesson["title_zh"]
            self.assertEqual(sorted({ch for ch in putonghua if ch in cantonese_bits}), [], name)
            with caption_lines_for(lesson):
                for beat in lesson["beats"]:
                    for suffix in ("en", "zh", "zh_hk"):
                        for key, value in beat.items():
                            if not (str(key).startswith("s") and str(key).endswith("_" + suffix)):
                                continue
                            if not isinstance(value, str):
                                continue
                            for sentence in _sentences(value):
                                pages = caption_pages(sentence)
                                self.assertEqual(len(pages), 1, (name, key, sentence, pages))

        twenty_three = load_lesson(P2 / "P2-EVY-23.yaml")
        book = next(beat for beat in twenty_three["beats"] if beat["id"] == "book")
        self.assertEqual(
            NoteValue().parameters(book),
            {
                "part": "pay",
                "item": "book",
                "dollars": 23,
                "cents": 50,
                "pieces": [["note", 2000], ["coin", 200], ["coin", 100], ["coin", 50]],
            },
        )



def _segment_hits_box(ax, ay, bx, by, left, right, bottom, top) -> bool:
    """True when the segment meets the closed rectangle."""
    def inside(x, y):
        return left <= x <= right and bottom <= y <= top

    if inside(ax, ay) or inside(bx, by):
        return True

    def crosses(x3, y3, x4, y4):
        den = (ax - bx) * (y3 - y4) - (ay - by) * (x3 - x4)
        if abs(den) < 1e-9:
            return False
        t = ((ax - x3) * (y3 - y4) - (ay - y3) * (x3 - x4)) / den
        u = ((ax - x3) * (ay - by) - (ay - y3) * (ax - bx)) / den
        return 0 <= t <= 1 and 0 <= u <= 1

    return any((
        crosses(left, bottom, right, bottom),
        crosses(right, bottom, right, top),
        crosses(right, top, left, top),
        crosses(left, top, left, bottom),
    ))


def _ticks_miss_the_numerals(picture, pad: float = 0.04) -> bool:
    """Hour ticks and both hands stay off every digit."""
    lines = list(picture.vf_ticks) + [picture.vf_minute, picture.vf_hour]
    for label in picture.vf_numbers:
        left = float(label.get_left()[0]) - pad
        right = float(label.get_right()[0]) + pad
        bottom = float(label.get_bottom()[1]) - pad
        top = float(label.get_top()[1]) + pad
        for line in lines:
            if _segment_hits_box(
                float(line.get_start()[0]), float(line.get_start()[1]),
                float(line.get_end()[0]), float(line.get_end()[1]),
                left, right, bottom, top,
            ):
                return False
    return True


def _beat_lines(lesson, suffix: str) -> str:
    parts = []
    for beat in lesson["beats"]:
        for key, value in beat.items():
            if str(key).endswith(suffix) and isinstance(value, str):
                parts.append(value)
    return "".join(parts)


def spoken_zh(lesson) -> str:
    return "".join(
        value
        for beat in lesson["beats"]
        for key, value in beat.items()
        if isinstance(value, str) and key.endswith("_zh") and not key.startswith("title")
    )


def _stroke_rgb(mob):
    color = mob.get_color()
    rgb = color.to_rgb() if hasattr(color, "to_rgb") else color
    return tuple(round(float(channel), 2) for channel in rgb)


def _quad_edges_cross(points) -> bool:
    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def apart(a, b, c, d):
        ab, cd = cross(a, b, c) * cross(a, b, d), cross(c, d, a) * cross(c, d, b)
        return ab < 0 and cd < 0

    pts = list(points)
    n = len(pts)
    for i in range(n):
        for j in range(i + 1, n):
            if abs(i - j) % n in {0, 1, n - 1}:
                continue
            if apart(pts[i], pts[(i + 1) % n], pts[j], pts[(j + 1) % n]):
                return True
    return False


def _same_turn(before, after, degrees: float, tol: float = 0.05) -> bool:
    import math

    left = [(float(p[0]), float(p[1])) for p in before]
    right = [(float(p[0]), float(p[1])) for p in after]
    if len(left) != len(right) or not left:
        return False
    cx = sum(p[0] for p in left) / len(left)
    cy = sum(p[1] for p in left) / len(left)
    dx = sum(p[0] for p in right) / len(right)
    dy = sum(p[1] for p in right) / len(right)
    t = math.radians(degrees)
    c, s = math.cos(t), math.sin(t)
    for (x, y), (u, v) in zip(left, right):
        rx = cx + (x - cx) * c - (y - cy) * s
        ry = cy + (x - cx) * s + (y - cy) * c
        if math.hypot(rx - (u - dx + cx), ry - (v - dy + cy)) > tol:
            # Compare shape, not the room centre. Shift both onto one origin.
            pass
    origin_left = [(x - cx, y - cy) for x, y in left]
    origin_right = [(x - dx, y - dy) for x, y in right]
    for (x, y), (u, v) in zip(origin_left, origin_right):
        rx = x * c - y * s
        ry = x * s + y * c
        if math.hypot(rx - u, ry - v) > tol:
            return False
    return True


class PackageFacadeTest(unittest.TestCase):
    """The anim and scene_registry packages keep the old import surface."""

    def test_anim_and_registry_keep_scene_names(self):
        import anim
        import scene_registry

        self.assertEqual(
            list(scene_registry.SCENES),
            [
                "one_ten", "ten_and_ones", "make_ten", "count_objects", "number_track",
                "ordinal_row", "pair_counters", "part_whole", "number_blocks",
                "estimate_group", "row_match", "place_sum", "column_calc", "column_mul", "column_div", "mixed_calc", "fraction_model", "equal_groups",
                "share_groups",
                "shape_line", "flat_shape", "shape_join", "solid_shape", "solid_faces", "shape_angle",
                "shape_perp", "parallel_quad", "triangle_check", "shape_distance", "shape_compass", "object_place",
                "measure_line", "coin_row", "money_change", "note_value", "day_time",
                "capacity_jug",
                "weight_scale",
                "pictogram",
                "bar_chart",
                "lesson_hook", "lesson_takeaway", "svg_reveal",
            ],
        )
        self.assertEqual(list(scene_registry.REGISTRY), list(scene_registry.SCENES))
        self.assertTrue(hasattr(anim, "render_animated_clip"))
        self.assertTrue(hasattr(anim, "_scene_types"))
        self.assertTrue(hasattr(anim, "_make_scene"))
        self.assertTrue(callable(scene_registry.scene_problems))
        self.assertTrue(callable(scene_registry.labels_for))

    def test_scene_registry_public_exports_and_order(self):
        import scene_registry
        from scene_registry import REGISTRY, SCENES

        expected = (
            "one_ten", "ten_and_ones", "make_ten", "count_objects", "number_track",
            "ordinal_row", "pair_counters", "part_whole", "number_blocks",
            "estimate_group", "row_match", "place_sum", "column_calc", "column_mul", "column_div", "mixed_calc", "fraction_model", "equal_groups",
            "share_groups",
            "shape_line", "flat_shape", "shape_join", "solid_shape", "solid_faces", "shape_angle",
            "shape_perp", "parallel_quad", "triangle_check", "shape_distance", "shape_compass", "object_place",
            "measure_line", "coin_row", "money_change", "note_value", "day_time",
            "capacity_jug",
            "weight_scale",
            "pictogram",
            "bar_chart",
            "lesson_hook", "lesson_takeaway", "svg_reveal",
        )
        self.assertEqual(SCENES, expected)
        self.assertEqual(tuple(REGISTRY), expected)
        self.assertEqual(tuple(REGISTRY), SCENES)
        self.assertEqual(
            tuple(REGISTRY[name].name for name in SCENES),
            expected,
        )
        for name in (
            "REGISTRY",
            "SCENES",
            "STEP_COUNTS",
            "register",
            "step_count",
            "labels_for",
            "scene_spec",
            "scene_problems",
            "label_lang",
            "schedule_marks",
        ):
            self.assertIn(name, scene_registry.__all__)
            self.assertTrue(hasattr(scene_registry, name), name)
        self.assertIs(REGISTRY, scene_registry.REGISTRY)
        self.assertIs(SCENES, scene_registry.SCENES)


def _close_images(*images) -> None:
    for image in images:
        if image is not None:
            image.close()


def _caption_text_width(text: str, size: int = 42) -> float:
    from PIL import Image, ImageDraw

    from mux import _caption_font

    font = _caption_font(text, size)
    probe = Image.new("RGB", (8, 8))
    try:
        return float(ImageDraw.Draw(probe).textlength(text, font=font))
    finally:
        probe.close()


class PortraitFrameAndCaptionWrap(unittest.TestCase):
    """Portrait aliases, frame-aware caption wrap, and shared overlay paint."""

    LINE = "Head office wants one number for four coffee shops."

    def test_caption_wrap_width_defaults_stay_landscape(self):
        from mux import CAPTION_PAD_X, CAPTION_PILL_MAX, caption_wrap_width

        landscape = CAPTION_PILL_MAX - 2 * CAPTION_PAD_X
        self.assertEqual(landscape, 1124)
        self.assertEqual(caption_wrap_width(), 1124)
        self.assertEqual(caption_wrap_width((1920, 1080)), 1124)
        self.assertEqual(caption_wrap_width((1080, 1920)), 960)

    def test_mid_width_line_wraps_only_on_portrait(self):
        from mux import caption_pages

        width = _caption_text_width(self.LINE)
        self.assertGreater(width, 960)
        self.assertLessEqual(width, 1124)
        landscape = caption_pages(self.LINE)
        explicit = caption_pages(self.LINE, frame_size=(1920, 1080))
        portrait = caption_pages(self.LINE, frame_size=(1080, 1920))
        self.assertEqual(landscape, explicit)
        self.assertEqual(len(landscape), 1)
        self.assertEqual(len(portrait), 2)
        self.assertEqual("".join(portrait).replace(" ", ""), self.LINE.replace(" ", ""))

    def test_stat_m01_landscape_caption_pages_stay_unchanged(self):
        from langs import beat_text
        from mux import caption_pages
        from validate import load_lesson

        lessons = sorted((ROOT / "lessons" / "STAT").glob("STAT-M01-*.yaml"))
        self.assertTrue(lessons)
        for path in lessons:
            lesson = load_lesson(path)
            self.assertNotIn(str(lesson.get("format") or "").strip().lower(), {"9:16", "portrait"})
            for beat in lesson["beats"]:
                for lang in ("en", "zh", "zh_hk"):
                    text = beat_text(beat, lang)
                    if not text:
                        continue
                    default_pages = caption_pages(text)
                    landscape_pages = caption_pages(text, frame_size=(1920, 1080))
                    self.assertEqual(default_pages, landscape_pages, f"{path.name} {beat.get('id')} {lang}")

    def test_portrait_clip_key_and_caption_stamp_use_phone_frame(self):
        from anim import frame_size
        from build import _clip_key
        from cache import digest_obj, file_fingerprint
        from mux import CAPTION_PILL_MAX, CAPTION_SIZE_DEFAULT, caption_line_count, stamp_caption

        lesson = {"format": "portrait"}
        frame = frame_size(lesson)
        self.assertEqual(frame, (1080, 1920))
        audio = Path("missing.mp3")
        holds = [1.0]
        landscape = _clip_key([], holds, audio, True, "on", size=(1920, 1080))
        portrait = _clip_key([], holds, audio, True, "on", size=frame)
        self.assertNotEqual(landscape, portrait)
        self.assertEqual(portrait, _clip_key([], holds, audio, True, "on", size=(1080, 1920)))

        land_slide = port_slide = None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                land_path = root / "land-slide.png"
                port_path = root / "port-slide.png"
                dest_l = root / "land.png"
                dest_p = root / "port.png"
                land_slide = Image.new("RGB", (1920, 1080), (247, 244, 238))
                port_slide = Image.new("RGB", frame, (247, 244, 238))
                land_slide.save(land_path)
                port_slide.save(port_path)
                stamp_caption(land_path, "Mean", dest_l, 1920, 1080)
                stamp_caption(port_path, "Mean", dest_p, frame[0], frame[1])
                with Image.open(dest_l) as land_img:
                    self.assertEqual(land_img.size, (1920, 1080))
                with Image.open(dest_p) as port_img:
                    self.assertEqual(port_img.size, (1080, 1920))
                land_payload = {
                    "slide": file_fingerprint(land_path),
                    "text": "Mean",
                    "size": os.environ.get("VF_CAPTION_SIZE", CAPTION_SIZE_DEFAULT),
                    "align": os.environ.get("VF_CAPTION_ALIGN", "center"),
                    "lines": str(caption_line_count()),
                    "pill": CAPTION_PILL_MAX,
                    "opacity": os.environ.get("VF_CAPTION_OPACITY", "72"),
                    "bar": os.environ.get("VF_CAPTION_BAR", ""),
                    "v": "2026-09-19-mixed-caption",
                }
                self.assertNotIn("frame", land_payload)
                self.assertEqual(
                    (root / "land.png.stamp").read_text(encoding="utf-8").strip(),
                    digest_obj(land_payload),
                )
                port_payload = dict(land_payload)
                port_payload["slide"] = file_fingerprint(port_path)
                port_payload["frame"] = [1080, 1920]
                self.assertEqual(
                    (root / "port.png.stamp").read_text(encoding="utf-8").strip(),
                    digest_obj(port_payload),
                )
        finally:
            _close_images(land_slide, port_slide)

    def test_animated_caption_overlay_matches_shared_card(self):
        from anim import _write_caption_overlay
        from mux import _caption_card

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            land_overlay = _write_caption_overlay("Mean", root / "anim-land.png", (1920, 1080))
            port_overlay = _write_caption_overlay("Mean", root / "anim-port.png", (1080, 1920))
            land_card = _caption_card("Mean", root / "card-land.png", 1920, 1080)
            port_card = _caption_card("Mean", root / "card-port.png", 1080, 1920)
            self.assertEqual(Path(land_overlay).read_bytes(), Path(land_card).read_bytes())
            self.assertEqual(Path(port_overlay).read_bytes(), Path(port_card).read_bytes())
            with Image.open(land_overlay) as land_img:
                self.assertEqual(land_img.size, (1920, 1080))
            with Image.open(port_overlay) as port_img:
                self.assertEqual(port_img.size, (1080, 1920))


class SilentCacheReuseTest(unittest.TestCase):
    """Silent Manim cache reuse must reject unreadable files without importing Manim."""

    def _write_movie(self, dest: Path, frame: tuple[int, int], seconds: float = 0.4) -> None:
        from ff import check_call

        dest.parent.mkdir(parents=True, exist_ok=True)
        w, h = int(frame[0]), int(frame[1])
        check_call(
            [
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c=black:s={w}x{h}:d={seconds:.3f}",
                "-pix_fmt",
                "yuv420p",
                str(dest),
            ],
            timeout=60,
        )

    def _write_audio(self, dest: Path, seconds: float = 0.4) -> None:
        from ff import check_call

        check_call(
            [
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=stereo",
                "-t",
                f"{seconds:.3f}",
                "-c:a",
                "pcm_s16le",
                str(dest),
            ],
            timeout=60,
        )

    def _render(self, beat, audio, dest, cache, frame):
        from anim import render_animated_clip

        pages = ["Thirteen counters.", "One ten.", "Ten plus three."]
        holds = [0.4 / len(pages)] * len(pages)
        return render_animated_clip(
            beat,
            {},
            label_lang_code="en",
            holds=holds,
            still_idx=list(range(len(pages))),
            pages=pages,
            audio=audio,
            dest=dest,
            cache_dir=cache,
            captions=False,
            progress_bar=False,
            frame=frame,
            fps=10,
        )

    def test_unreadable_silent_cache_rerenders_and_valid_movie_reuses(self):
        from ff import probe_duration

        beat = dict(THIRTEEN)
        frame = (320, 180)
        manim_version = "0.0-test"

        def fake_render(_beat, _spec, _durs, _marks, frame_px, _fps, dest):
            self._write_movie(Path(dest), frame_px)

        with tempfile.TemporaryDirectory(prefix="vf-silent-cache-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            cache = root / "anim"
            dest = root / "clip.mp4"
            self._write_audio(audio)
            with (
                patch("anim.runner.require_manim"),
                patch("anim.runner._manim_version", return_value=manim_version),
                patch("anim.runner._render_silent", side_effect=fake_render) as render,
            ):
                first_log = StringIO()
                with redirect_stdout(first_log):
                    self._render(beat, audio, dest, cache, frame)
                self.assertEqual(render.call_count, 1)
                self.assertIn("anim: render thirteen", first_log.getvalue())
                silent = next((cache / "en").glob("thirteen-*.mp4"))
                self.assertGreaterEqual(silent.stat().st_size, 256)
                self.assertGreater(probe_duration(silent), 0)
                first_mtime = silent.stat().st_mtime_ns

                reuse_log = StringIO()
                with redirect_stdout(reuse_log):
                    self._render(beat, audio, dest, cache, frame)
                self.assertEqual(render.call_count, 1)
                self.assertIn(f"anim: reuse {silent.name}", reuse_log.getvalue())
                self.assertNotIn("anim: render thirteen", reuse_log.getvalue())
                self.assertEqual(silent.stat().st_mtime_ns, first_mtime)

                silent.write_bytes(b"not-a-movie-" + b"x" * 256)
                self.assertGreaterEqual(silent.stat().st_size, 256)
                junk_log = StringIO()
                with redirect_stdout(junk_log):
                    self._render(beat, audio, dest, cache, frame)
                self.assertEqual(render.call_count, 2)
                self.assertIn("anim: render thirteen", junk_log.getvalue())
                self.assertNotIn("anim: reuse", junk_log.getvalue())
                self.assertGreater(probe_duration(silent), 0)
                self.assertNotEqual(silent.read_bytes()[:12], b"not-a-movie-")


class SceneManifestAndPreflightTest(unittest.TestCase):
    """Name equality, Manim preflight, and drawing-digest cache keys. No Manim."""

    def test_registry_and_drawing_scene_names_match_without_manim(self):
        script = textwrap.dedent(
            """
            import sys
            from pathlib import Path
            root = Path(sys.argv[1])
            sys.path.insert(0, str(root / "factory"))
            from scene_manifest import SCENE_NAMES, drawing_scene_names
            from scene_registry import SCENES
            import anim.scenes as anim_scenes
            anim_names = anim_scenes.drawing_scene_names
            if tuple(SCENES) != SCENE_NAMES:
                raise SystemExit(f"registry {tuple(SCENES)!r} != manifest {SCENE_NAMES!r}")
            if drawing_scene_names() != SCENE_NAMES:
                raise SystemExit(f"drawing {drawing_scene_names()!r} != manifest {SCENE_NAMES!r}")
            if anim_names() != SCENE_NAMES:
                raise SystemExit(f"anim.scenes {anim_names()!r} != manifest {SCENE_NAMES!r}")
            if "manim" in sys.modules:
                raise SystemExit("scene-name check imported Manim")
            import anim.primitives as primitives
            import anim.cache as cache
            if "manim" in sys.modules:
                raise SystemExit("primitives or cache imported Manim")
            cache.drawing_digest()
            if "manim" in sys.modules:
                raise SystemExit("drawing digest imported Manim")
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

    def test_animated_preflight_fails_before_tts_when_manim_is_missing(self):
        import build
        from anim.fonts import ManimNotInstalled

        saved = sys.modules.get("manim")
        sys.modules["manim"] = None
        try:
            with tempfile.TemporaryDirectory(prefix="vf-anim-preflight-") as tmp:
                out = Path(tmp)
                with patch.object(build, "synthesize_lesson") as synth, patch.object(
                    build, "require_ffmpeg"
                ):
                    with self.assertRaises(ManimNotInstalled) as caught:
                        build.build(
                            DEMO,
                            out,
                            "en",
                            tts=True,
                            write_pdfs=False,
                            theme_name="cuhk-navy",
                        )
                    synth.assert_not_called()
                self.assertIn("requirements-manim.txt", str(caught.exception))
                leftover = [path for path in out.rglob("*") if path.is_file()]
                self.assertEqual(leftover, [])
        finally:
            if saved is None:
                sys.modules.pop("manim", None)
            else:
                sys.modules["manim"] = saved

    def test_non_animated_preflight_runs_without_manim(self):
        import build

        saved = sys.modules.get("manim")
        sys.modules["manim"] = None
        try:
            with tempfile.TemporaryDirectory(prefix="vf-still-preflight-") as tmp:
                prepared, _out_dir, _cells, _theme, _tracks = build.prepare_short(
                    FIXTURE,
                    Path(tmp),
                    label_lang="en",
                    tts=True,
                    slides_only=False,
                    caption_preview=False,
                    wanted_cells=None,
                    match_titles=False,
                    theme_name="cuhk-navy",
                    report=None,
                )
                self.assertEqual(prepared.get("id"), "STILL-IMAGE-FIXTURE")
        finally:
            if saved is None:
                sys.modules.pop("manim", None)
            else:
                sys.modules["manim"] = saved

    def test_cache_key_hits_when_drawing_digest_is_unchanged(self):
        spec = {"scene": "ten_and_ones", "count": 13, "lang": "en"}
        first = cache_key(spec, [1, 1, 1], "en", (1920, 1080), "0.19.2")
        second = cache_key(spec, [1, 1, 1], "en", (1920, 1080), "0.19.2")
        self.assertEqual(first, second)

    def test_cache_key_invalidates_when_drawing_digest_changes(self):
        spec = {"scene": "ten_and_ones", "count": 13, "lang": "en"}
        with patch("anim.cache.drawing_digest", return_value="aaaaaaaaaaaaaaaaaaaa"):
            before = cache_key(spec, [1, 1, 1], "en", (1920, 1080), "0.19.2")
        with patch("anim.cache.drawing_digest", return_value="bbbbbbbbbbbbbbbbbbbb"):
            after = cache_key(spec, [1, 1, 1], "en", (1920, 1080), "0.19.2")
        self.assertNotEqual(before, after)


class BarChartBatchTest(unittest.TestCase):
    """Official bar-chart batch. Opt-in, so pictogram lessons stay put."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_bar_chart_lessons_follow_the_official_batch(self):
        titles = {
            "P3-EVY-29": ("From pictures to bars", "由象形图到棒形图", "由象形圖到棒形圖"),
            "P3-EVY-30": ("Read one unit per interval", "每格一个单位", "每格一個單位"),
            "P3-EVY-31": ("Read scales of two and five", "读每格二或五的刻度", "讀每格二或五的刻度"),
            "P3-EVY-32": ("Compare the data", "比较资料", "比較資料"),
            "P3-EVY-33": ("Collect, tally and make a table", "收集、画记及制表", "收集、畫記及製表"),
            "P3-EVY-34": ("Choose a scale and construct", "选刻度并制图", "選刻度並製圖"),
        }
        for name, title in titles.items():
            path = P3 / f"{name}.yaml"
            lesson = load_lesson(path)
            self.assertEqual(validate(lesson, glyphs=False, source=path), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertNotIn("format", lesson, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P3")
            self.assertEqual(sum(float(beat["seconds"]) for beat in lesson["beats"]), lesson["duration_target_s"])
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "这", "没有", "也有", "是否", "甚麼", "哪個", "哪一", "把"):
                self.assertNotIn(banned, cantonese, name)
            speech = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("_zh_hk")
            )
            self.assertNotIn("是", speech, name)
            putonghua = "".join(
                str(item.get(key) or "")
                for item in lesson["beats"]
                for key in item
                if str(key).startswith("s") and str(key).endswith("_zh")
            )
            for particle in ("唔", "嘅", "啲", "係", "喺", "咗", "咩", "呀"):
                self.assertNotIn(particle, putonghua, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                self.assertEqual(scene_problems(item), [], item.get("id"))
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        parts = load_lesson(P3 / "P3-EVY-29.yaml")
        part_names = [beat.get("part") for beat in parts["beats"] if beat.get("scene") == "bar_chart"]
        self.assertEqual(part_names, ["bridge", "labels", "rules", "zero", "feature", "pictures"])
        pictures = next(beat for beat in parts["beats"] if beat.get("part") == "pictures")
        self.assertEqual(pictures["values"], [3, 5, 1])
        self.assertEqual(pictures["focus"], 1)
        self.assertIn("5", pictures["s3_en"])
        one = load_lesson(P3 / "P3-EVY-30.yaml")
        one_parts = [beat.get("part") for beat in one["beats"] if beat.get("scene") == "bar_chart"]
        self.assertEqual(one_parts, ["find", "intervals", "grow", "read", "read"])
        walk = next(beat for beat in one["beats"] if beat.get("id") == "read-walk")
        bus = next(beat for beat in one["beats"] if beat.get("id") == "read-bus")
        self.assertEqual(BarChart().parameters(walk), {
            "mode": "one", "part": "read", "scale": 1, "orientation": "v", "values": [1, 2, 3],
        })
        self.assertEqual(BarChart().parameters(bus), {
            "mode": "one", "part": "read", "scale": 1, "orientation": "h", "values": [3, 5, 1], "focus": 1,
        })
        scales = load_lesson(P3 / "P3-EVY-31.yaml")
        scale_parts = [beat.get("part") for beat in scales["beats"] if beat.get("scene") == "bar_chart"]
        self.assertEqual(scale_parts, ["ticks", "four", "four", "equal", "read", "read"])
        four_two = next(beat for beat in scales["beats"] if beat.get("id") == "four-by-two")
        four_five = next(beat for beat in scales["beats"] if beat.get("id") == "four-by-five")
        self.assertEqual(four_two["title_zh_hk"], "每格二嘅四格")
        self.assertEqual(four_five["title_zh_hk"], "每格五嘅四格")
        self.assertEqual(scales["title_zh_hk"], "讀每格二或五的刻度")
        for name in ("P3-EVY-29", "P3-EVY-30", "P3-EVY-31", "P3-EVY-32", "P3-EVY-33", "P3-EVY-34"):
            lesson = load_lesson(P3 / f"{name}.yaml")
            trial = next(beat for beat in lesson["beats"] if beat.get("id") == "try")
            self.assertTrue(trial.get("clear_caption"), name)
        walk2 = next(beat for beat in scales["beats"] if beat.get("id") == "read-walk")
        bus5 = next(beat for beat in scales["beats"] if beat.get("id") == "read-bus")
        self.assertEqual(walk2["values"], [2, 4, 6])
        self.assertEqual(bus5["values"], [15, 25, 5])
        self.assertIn("25", bus5["s3_en"])
        kept = []
        for path in sorted((ROOT / "lessons").rglob("*.yaml")):
            if path.name in {
                "P3-EVY-29.yaml", "P3-EVY-30.yaml", "P3-EVY-31.yaml",
                "P3-EVY-32.yaml", "P3-EVY-33.yaml", "P3-EVY-34.yaml",
                "youtube_titles.yaml",
            }:
                continue
            lesson = load_lesson(path)
            for beat in lesson.get("beats") or []:
                self.assertNotEqual(beat.get("scene"), "bar_chart", path.name)
                if beat.get("scene") == "lesson_takeaway":
                    for cue in beat.get("cues") or []:
                        self.assertNotEqual(cue.get("kind"), "bars", path.name)
            kept.append(path.name)
        self.assertTrue(kept)
        pictogram = load_lesson(P2 / "P2-EVY-26.yaml")
        self.assertTrue(any(beat.get("scene") == "pictogram" for beat in pictogram["beats"]))
        self.assertFalse(any(beat.get("scene") == "bar_chart" for beat in pictogram["beats"]))

    def test_bar_chart_modes_reject_bad_input_and_keep_mode_scoped_keys(self):
        bridge = self._spoken(scene="bar_chart", mode="parts", part="bridge", scale=1, orientation="v", values=[1, 2, 3])
        zero = self._spoken(scene="bar_chart", mode="parts", part="zero", scale=1, orientation="v", values=[2, 0, 2])
        find = self._spoken(scene="bar_chart", mode="one", part="find", scale=1, orientation="v", values=[1, 2, 3], focus=0)
        ticks = self._spoken(scene="bar_chart", mode="scales", part="ticks", scale=2, orientation="v", values=[2, 4, 6])
        four = self._spoken(scene="bar_chart", mode="scales", part="four", scale=5, orientation="h", values=[20, 10, 5], focus=0)
        for beat in (bridge, zero, find, ticks, four):
            self.assertEqual(scene_problems(beat), [], beat)
        self.assertEqual(
            BarChart().parameters(bridge),
            {"mode": "parts", "part": "bridge", "scale": 1, "orientation": "v", "values": [1, 2, 3]},
        )
        self.assertEqual(
            BarChart().parameters(find),
            {"mode": "one", "part": "find", "scale": 1, "orientation": "v", "values": [1, 2, 3]},
        )
        bad = (
            self._spoken(scene="bar_chart", mode="compare", part="bridge", scale=1, orientation="v", values=[1, 2, 3]),
            self._spoken(scene="bar_chart", mode="one", part="find", scale=2, orientation="v", values=[2, 4, 6]),
            self._spoken(scene="bar_chart", mode="scales", part="ticks", scale=1, orientation="v", values=[1, 2, 3]),
            self._spoken(scene="bar_chart", mode="parts", part="zero", scale=1, orientation="v", values=[1, 2, 3]),
            self._spoken(scene="bar_chart", mode="scales", part="four", scale=2, orientation="v", values=[2, 4, 6]),
            self._spoken(scene="bar_chart", mode="parts", part="bridge", scale=1, orientation="v", values=[1, 2, 8]),
        )
        for beat in bad:
            self.assertTrue(scene_problems(beat), beat)
        from anim.cache import drawing_source_rels
        from bar_chart_draw import bar_length, intervals_for, reading, _tick_count

        self.assertIn("bar_chart_draw.py", drawing_source_rels())
        self.assertEqual(reading(4, 1), 4)
        self.assertEqual(reading(4, 2), 8)
        self.assertEqual(reading(4, 5), 20)
        self.assertEqual(reading(intervals_for(25, 5), 5), 25)
        self.assertEqual(intervals_for(15, 5) * 5, 15)
        self.assertEqual(bar_length(8, 2, 1.5), intervals_for(8, 2) * 1.5)
        self.assertAlmostEqual(bar_length(7, 2, 1.5), 3.5 * 1.5)
        self.assertEqual(_tick_count((7, 4, 2), 2), 4)
        self.assertEqual(_tick_count((7, 4, 2), 2, ticks=6), 6)
        compare = self._spoken(
            scene="bar_chart", mode="compare", part="diff", scale=2, orientation="h",
            values=[6, 10, 2], focus=1, compare_to=2,
        )
        tally = self._spoken(scene="bar_chart", mode="tally", part="walk", cards=[0, 1, 1, 0, 1, 2])
        build = self._spoken(
            scene="bar_chart", mode="build", part="endpoint", scale=2, orientation="v",
            values=[7, 4, 2], ticks=6, focus=0,
        )
        for beat in (compare, tally, build):
            self.assertEqual(scene_problems(beat), [], beat)
        self.assertEqual(
            BarChart().parameters(bridge),
            {"mode": "parts", "part": "bridge", "scale": 1, "orientation": "v", "values": [1, 2, 3]},
        )
        self.assertEqual(
            BarChart().parameters(compare),
            {
                "mode": "compare", "part": "diff", "scale": 2, "orientation": "h",
                "values": [6, 10, 2], "focus": 1, "compare_to": 2,
            },
        )
        self.assertEqual(
            BarChart().parameters(tally),
            {"mode": "tally", "part": "walk", "cards": [0, 1, 1, 0, 1, 2]},
        )
        self.assertEqual(
            BarChart().parameters(build),
            {
                "mode": "build", "part": "endpoint", "scale": 2, "orientation": "v",
                "values": [7, 4, 2], "ticks": 6,
            },
        )
        self.assertTrue(scene_problems(self._spoken(
            scene="bar_chart", mode="tally", part="walk", cards=[0, 1, 3],
        )))
        self.assertTrue(scene_problems(self._spoken(
            scene="bar_chart", mode="build", part="endpoint", scale=2, orientation="v",
            values=[7, 4, 2], ticks=7,
        )))

    def test_bar_chart_compare_tally_build_lessons_keep_together_facts(self):
        compare = load_lesson(P3 / "P3-EVY-32.yaml")
        compare_parts = [beat.get("part") for beat in compare["beats"] if beat.get("scene") == "bar_chart"]
        self.assertEqual(compare_parts, ["shared", "equal", "diff", "total", "scope"])
        total = next(beat for beat in compare["beats"] if beat.get("id") == "altogether")
        diff = next(beat for beat in compare["beats"] if beat.get("id") == "how-many-more")
        tie = next(beat for beat in compare["beats"] if beat.get("id") == "equal-tie")
        self.assertEqual(total["values"], [1, 2, 3])
        self.assertIn("6", total["s3_en"])
        self.assertEqual(diff["values"], [6, 10, 2])
        self.assertIn("8", diff["s3_en"])
        self.assertEqual(tie["values"], [0, 4, 4])
        self.assertIn("0", tie["s3_en"])
        tally = load_lesson(P3 / "P3-EVY-33.yaml")
        tally_parts = [beat.get("part") for beat in tally["beats"] if beat.get("scene") == "bar_chart"]
        self.assertEqual(tally_parts, ["cards", "fives", "table", "walk", "bus", "check"])
        walk = next(beat for beat in tally["beats"] if beat.get("id") == "walk-count")
        bus = next(beat for beat in tally["beats"] if beat.get("id") == "bus-count")
        check = next(beat for beat in tally["beats"] if beat.get("id") == "check-total")
        self.assertEqual(walk["cards"], [0, 1, 1, 0, 1, 2])
        self.assertIn("2", walk["s3_en"])
        self.assertEqual(bus["cards"].count(1), 5)
        self.assertIn("5", bus["s3_en"])
        self.assertEqual(len(check["cards"]), 22)
        self.assertIn("22", check["s3_en"])
        build = load_lesson(P3 / "P3-EVY-34.yaml")
        build_parts = [beat.get("part") for beat in build["beats"] if beat.get("scene") == "bar_chart"]
        self.assertEqual(build_parts, ["fit", "fit", "endpoint", "endpoint", "vertical", "horizontal", "check"])
        seven = next(beat for beat in build["beats"] if beat.get("id") == "fit-seven")
        eight = next(beat for beat in build["beats"] if beat.get("id") == "fit-eight")
        endpoint = next(beat for beat in build["beats"] if beat.get("id") == "between-ticks")
        odds = next(beat for beat in build["beats"] if beat.get("id") == "odd-counts")
        self.assertEqual(seven["largest"], 7)
        self.assertEqual(eight["largest"], 8)
        self.assertEqual(seven["ticks"], 6)
        self.assertEqual(endpoint["values"], [7, 4, 2])
        self.assertEqual(odds["values"], [1, 3, 5])
        try_beat = next(beat for beat in build["beats"] if beat.get("id") == "try")
        self.assertEqual(try_beat["step1_zh_hk"], "揀放得落六格嘅刻度")
        from bar_chart_draw import _copy

        self.assertEqual(_copy("en")["both_dirs"], "Vertical and horizontal")
        self.assertEqual(_copy("zh")["both_dirs"], "直向和横向")
        self.assertEqual(_copy("zh_hk")["both_dirs"], "直向同橫向")
        for lesson in (compare, tally, build):
            takeaway = next(beat for beat in lesson["beats"] if beat.get("id") == "takeaway")
            badges = []
            for cue in takeaway["cues"]:
                self.assertEqual(cue.get("kind"), "bars")
                badges.append((cue.get("mode"), cue.get("part"), tuple(cue.get("values") or cue.get("cards") or ())))
            self.assertEqual(len(badges), len(set(badges)), lesson["id"])
            self.assertEqual(len(takeaway["cues"]), 4)

    def test_pictogram_and_weight_lessons_stay_off_the_bar_chart_scene(self):
        for name in ("P2-EVY-26.yaml", "P2-EVY-27.yaml", "P3-EVY-28.yaml"):
            folder = P2 if name.startswith("P2") else P3
            lesson = load_lesson(folder / name)
            scenes = [beat.get("scene") for beat in lesson["beats"]]
            self.assertNotIn("bar_chart", scenes, name)
            self.assertEqual(validate(lesson, glyphs=False, source=folder / name), [], name)


if __name__ == "__main__":
    unittest.main()
