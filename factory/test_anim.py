"""Opt-in animated scenes. Slide lessons do not import Manim."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from anim import (
    ManimNotInstalled,
    anim_cache_dir,
    cache_key,
    frame_size,
    labels_for,
    pages_for_animated,
    require_manim,
    scene_problems,
    step_durations,
)
from scene_registry import (
    REGISTRY,
    CoinRow,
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
    column_calc_plan,
    column_hop_script,
    chain_plan,
    scene_spec,
    equal_groups_counts,
    equal_groups_moves,
    equal_groups_plan,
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
FIXTURE = ROOT / "factory" / "fixtures" / "still_image.yaml"
DEMO = ROOT / "examples" / "demo-ten-and-ones.yaml"
MUX = ROOT / "factory" / "mux.py"
FIXTURE_STAMP = "b3001b527aa6d8d5f62f"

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
        self.assertEqual(LAYOUT_VERSION, "2026-11-04-reveal-steps-type-v1")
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
        self.assertEqual(frame_size({}), (1920, 1080))
        self.assertEqual(frame_size({"format": "16:9"}), (1920, 1080))
        self.assertEqual(frame_size({"format": "9:16"}), (1080, 1920))
        self.assertEqual(anim_cache_dir(Path("out"), {}), Path("out") / "anim")
        self.assertEqual(anim_cache_dir(Path("out"), {"format": "9:16"}), Path("out") / "9x16" / "anim")
        spec = {"scene": "ten_and_ones", "count": 13, "lang": "en"}
        base = cache_key(spec, [1, 1, 1], "en", (1920, 1080), "0.19.2")
        self.assertNotEqual(base, cache_key(spec, [1, 1, 2], "en", (1920, 1080), "0.19.2"))
        self.assertNotEqual(base, cache_key(spec, [1, 1, 1], "zh_hk", (1920, 1080), "0.19.2"))
        self.assertNotEqual(base, cache_key(spec, [1, 1, 1], "en", (1080, 1920), "0.19.2"))
        self.assertNotEqual(base, cache_key(spec, [1, 1, 1], "en", (1920, 1080), "0.18.1"))
        other = dict(spec, count=14)
        self.assertNotEqual(base, cache_key(other, [1, 1, 1], "en", (1920, 1080), "0.19.2"))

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


@unittest.skipUnless(importlib.util.find_spec("manim") is not None, "Manim is optional")
class AnimatedRenderTest(unittest.TestCase):
    def test_tiny_scenes_match_the_frame_and_reuse_the_cache(self):
        from ff import check_call, probe_duration
        from anim import render_animated_clip

        with tempfile.TemporaryDirectory(prefix="vf-anim-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            check_call(
                [
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=48000:cl=stereo",
                    "-t",
                    "1.2",
                    "-c:a",
                    "pcm_s16le",
                    str(audio),
                ],
                timeout=60,
            )
            self.assertGreater(probe_duration(audio), 1.0)
            frame = (640, 360)
            cache = root / "anim"
            define = {
                "id": "define",
                "visual": "animated",
                "scene": "one_ten",
                "count": 13,
                "s1_en": "Ten single counters.",
                "s2_en": "A full frame is one ten.",
                "s3_en": "How many are outside?",
                "s4_en": "Three.",
                "s1_zh": "十个圆片。",
                "s2_zh": "满框就是一个十。",
                "s3_zh": "外面有几个？",
                "s4_zh": "三个。",
                "s1_zh_hk": "十個圓片。",
                "s2_zh_hk": "滿框就係一個十。",
                "s3_zh_hk": "出面有幾多個？",
                "s4_zh_hk": "三個。",
            }
            jobs = (
                (define, "zh_hk", ["十個圓片。", "滿框就係一個十。", "出面有幾多個？", "三個。"]),
                (THIRTEEN, "zh_hk", ["十三個圓片。", "一個十。", "十加三。"]),
                (MAKE, "en", ["Nine and eight.", "Nine plus one equals ten.", "Ten plus seven equals seventeen."]),
                (
                    {
                        "id": "count",
                        "visual": "animated",
                        "scene": "count_objects",
                        "mode": "count",
                        "count": 5,
                        "s1_en": "Point once.",
                        "s2_en": "One two three four five.",
                        "s3_en": "Five.",
                        "s1_zh": "点一次。",
                        "s2_zh": "一二三四五。",
                        "s3_zh": "五个。",
                        "s1_zh_hk": "指一次。",
                        "s2_zh_hk": "一二三四五。",
                        "s3_zh_hk": "五個。",
                    },
                    "zh_hk",
                    ["指一次。", "一二三四五。", "五個。"],
                ),
                (
                    {
                        "id": "empty",
                        "visual": "animated",
                        "scene": "count_objects",
                        "mode": "zero",
                        "count": 0,
                        "s1_en": "Empty.",
                        "s2_en": "How many?",
                        "s3_en": "Zero.",
                        "s1_zh": "空的。",
                        "s2_zh": "几个？",
                        "s3_zh": "零。",
                        "s1_zh_hk": "空嘅。",
                        "s2_zh_hk": "幾多個？",
                        "s3_zh_hk": "零。",
                    },
                    "en",
                    ["Empty.", "How many?", "Zero."],
                ),
                (
                    {
                        "id": "track",
                        "visual": "animated",
                        "scene": "number_track",
                        "low": 0,
                        "high": 20,
                        "start": 12,
                        "end": 9,
                        "s1_en": "Start at twelve.",
                        "s2_en": "Eleven ten nine.",
                        "s3_en": "Nine.",
                        "s1_zh": "由十二。",
                        "s2_zh": "十一十。",
                        "s3_zh": "九。",
                        "s1_zh_hk": "由十二。",
                        "s2_zh_hk": "十一十。",
                        "s3_zh_hk": "九。",
                    },
                    "zh_hk",
                    ["由十二。", "十一十。", "九。"],
                ),
                (
                    dict(THIRTEEN, id="twenty", count=20),
                    "en",
                    ["Two frames.", "Two tens.", "Twenty."],
                ),
            )
            for beat, lang, pages in jobs:
                n = len(pages)
                holds = [1.2 / n] * n
                still_idx = list(range(n))
                dest = root / f"{beat['id']}-{lang}.mp4"
                render_animated_clip(
                    beat,
                    {},
                    label_lang_code=lang,
                    holds=holds,
                    still_idx=still_idx,
                    pages=pages,
                    audio=audio,
                    dest=dest,
                    cache_dir=cache,
                    captions=True,
                    progress_bar=False,
                    frame=frame,
                    fps=10,
                )
                silent = next((cache / lang).glob(f"{beat['id']}-*.mp4"))
                first = silent.stat().st_mtime_ns
                render_animated_clip(
                    beat,
                    {},
                    label_lang_code=lang,
                    holds=holds,
                    still_idx=still_idx,
                    pages=pages,
                    audio=audio,
                    dest=dest,
                    cache_dir=cache,
                    captions=True,
                    progress_bar=False,
                    frame=frame,
                    fps=10,
                )
                self.assertEqual(silent.stat().st_mtime_ns, first)
                probe = subprocess.run(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-select_streams",
                        "v:0",
                        "-show_entries",
                        "stream=width,height",
                        "-of",
                        "csv=p=0",
                        str(dest),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(probe.stdout.strip(), "640,360", probe.stderr)
                shot = root / f"{beat['id']}-{lang}.png"
                check_call(["-y", "-ss", "0.2", "-i", str(dest), "-frames:v", "1", str(shot)], timeout=60)
                from PIL import Image

                colors = Image.open(shot).convert("RGB").getcolors(maxcolors=200000)
                self.assertNotEqual(colors, [(shot.stat().st_size, (247, 244, 238))])
                self.assertTrue(colors is None or len(colors) > 1)
                if beat.get("scene") in {"count_objects", "number_track"}:
                    img = Image.open(shot).convert("RGB")
                    cream = (247, 244, 238)

                    def near(px):
                        return all(abs(px[i] - cream[i]) <= 10 for i in range(3))

                    width, height = img.size
                    top = [img.getpixel((x, 1)) for x in range(0, width, 4)]
                    side = [img.getpixel((1, y)) for y in range(0, int(height * 0.7), 4)]
                    self.assertGreater(sum(map(near, top)) / len(top), 0.85, beat["id"])
                    self.assertGreater(sum(map(near, side)) / len(side), 0.85, beat["id"])
            tall = {
                "id": "track-tall",
                "visual": "animated",
                "scene": "number_track",
                "low": 0,
                "high": 20,
                "start": 9,
                "end": 12,
                "s1_en": "Start at nine.",
                "s2_en": "Ten eleven twelve.",
                "s3_en": "Twelve.",
                "s1_zh": "从九开始。",
                "s2_zh": "十十一十二。",
                "s3_zh": "十二。",
                "s1_zh_hk": "由九開始。",
                "s2_zh_hk": "十十一十二。",
                "s3_zh_hk": "十二。",
            }
            tall_pages = ["由九開始。", "十十一十二。", "十二。"]
            tall_dest = root / "track-tall.mp4"
            render_animated_clip(
                tall,
                {"format": "9:16"},
                label_lang_code="zh_hk",
                holds=[0.4, 0.4, 0.4],
                still_idx=[0, 1, 2],
                pages=tall_pages,
                audio=audio,
                dest=tall_dest,
                cache_dir=cache,
                captions=True,
                progress_bar=False,
                frame=(360, 640),
                fps=10,
            )
            tall_probe = subprocess.run(
                [
                    "ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height", "-of", "csv=p=0", str(tall_dest),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(tall_probe.stdout.strip(), "360,640", tall_probe.stderr)
            self._frames_inside(root / "define-zh_hk.mp4")
            self._frames_inside(root / "thirteen-zh_hk.mp4")
            for beat, frame_px, name, pages in (
                (define, (360, 640), "define-tall", ["Ten.", "One ten.", "Outside?", "Three."]),
                (THIRTEEN, (360, 640), "thirteen-tall", ["Count.", "Ten.", "Thirteen."]),
            ):
                dest = root / f"{name}.mp4"
                holds = [1.2 / len(pages)] * len(pages)
                render_animated_clip(
                    beat, {"format": "9:16"}, label_lang_code="en",
                    holds=holds, still_idx=list(range(len(pages))), pages=pages,
                    audio=audio, dest=dest, cache_dir=cache, captions=False,
                    progress_bar=False, frame=frame_px, fps=10,
                )
                probe = subprocess.run(
                    ["ffprobe", "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=width,height", "-of", "csv=p=0", str(dest)],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(probe.stdout.strip(), f"{frame_px[0]},{frame_px[1]}", probe.stderr)
                self._frames_inside(dest)

    def _frames_inside(self, video, frac=0.025):
        """Every decoded frame keeps the outer margin cream. Counters must not enter it."""
        from PIL import Image

        from ff import check_call

        folder = Path(str(video) + "-frames")
        folder.mkdir(exist_ok=True)
        check_call(["-y", "-i", str(video), str(folder / "f%03d.png")], timeout=60)
        cream = (247, 244, 238)
        frames = sorted(folder.glob("f*.png"))
        self.assertGreaterEqual(len(frames), 4, video.name)

        def near(px):
            return all(abs(px[i] - cream[i]) <= 14 for i in range(3))

        for path in frames:
            img = Image.open(path).convert("RGB")
            w, h = img.size
            mx = max(2, int(round(w * frac)))
            my = max(2, int(round(h * frac)))
            samples = [img.getpixel((x, y)) for y in range(my) for x in range(0, w, 3)]
            samples += [img.getpixel((x, y)) for x in range(mx) for y in range(0, h, 5)]
            samples += [img.getpixel((w - 1 - x, y)) for x in range(mx) for y in range(0, h, 5)]
            ratio = sum(map(near, samples)) / len(samples)
            self.assertGreater(ratio, 0.90, f"{video.name} {path.name} margin {ratio:.2f}")

    def test_track_hops_land_on_each_spoken_number(self):
        """The gold box sits on 9, then 10, then 11, then 12 as those words are spoken."""
        import subprocess
        import tempfile

        from PIL import Image

        from anim import render_animated_clip

        beat = {
            "id": "hop",
            "visual": "animated",
            "scene": "number_track",
            "low": 0,
            "high": 20,
            "start": 9,
            "end": 12,
            "s1_en": "Start at nine.",
            "s2_en": "Nine. Ten. Eleven. Twelve.",
            "s3_en": "Twelve.",
            "s1_zh": "从九开始。",
            "s2_zh": "九。十。十一。十二。",
            "s3_zh": "十二。",
            "s1_zh_hk": "由九開始。",
            "s2_zh_hk": "九。十。十一。十二。",
            "s3_zh_hk": "十二。",
        }
        words = [
            {"text": "Start", "start": 0.1, "end": 0.4},
            {"text": "Nine", "start": 1.15, "end": 1.5},
            {"text": "Ten", "start": 2.05, "end": 2.4},
            {"text": "Eleven", "start": 2.95, "end": 3.3},
            {"text": "Twelve", "start": 3.85, "end": 4.2},
            {"text": "Twelve", "start": 5.1, "end": 5.4},
        ]
        with tempfile.TemporaryDirectory(prefix="vf-hop-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "6", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            dest = root / "hop.mp4"
            render_animated_clip(
                beat, {}, label_lang_code="en",
                holds=[1.0, 4.0, 1.0], still_idx=[0, 1, 2],
                pages=["Start at nine.", "Nine. Ten. Eleven. Twelve.", "Twelve."],
                audio=audio, dest=dest, cache_dir=root / "cache",
                captions=False, progress_bar=False, frame=(640, 360), fps=10,
                words=words,
            )
            silent = next((root / "cache" / "en").glob("hop-*.mp4"))
            xs = []
            for n, t in enumerate((1.35, 2.25, 3.15, 4.05)):
                shot = root / f"hop-{n}.png"
                subprocess.check_call(
                    ["ffmpeg", "-y", "-i", str(silent), "-vf", f"select=eq(n\\,{int(t * 10)})",
                     "-frames:v", "1", str(shot)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                xs.append(self._gold_x(shot))
            self.assertTrue(all(xs[i] < xs[i + 1] - 4 for i in range(3)), xs)

    def test_ordinal_box_moves_with_the_spoken_place(self):
        import subprocess
        import tempfile

        from anim import render_animated_clip

        beat = {
            "id": "from-left",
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
        }
        words = [
            {"text": "Start", "start": 0.1, "end": 0.4},
            {"text": "First", "start": 1.15, "end": 1.5},
            {"text": "Second", "start": 1.85, "end": 2.2},
            {"text": "Third", "start": 2.55, "end": 2.9},
            {"text": "The", "start": 3.4, "end": 3.6},
        ]
        with tempfile.TemporaryDirectory(prefix="vf-ord-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "5", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            dest = root / "ord.mp4"
            render_animated_clip(
                beat, {}, label_lang_code="en",
                holds=[0.8, 2.4, 1.0], still_idx=[0, 1, 2],
                pages=["Start at the left.", "First. Second. Third.", "The star is third."],
                audio=audio, dest=dest, cache_dir=root / "cache",
                captions=False, progress_bar=False, frame=(640, 360), fps=10,
                words=words,
            )
            silent = next((root / "cache" / "en").glob("from-left-*.mp4"))
            xs = []
            for n, t in enumerate((1.2, 1.9, 2.6)):
                shot = root / f"ord-{n}.png"
                subprocess.check_call(
                    ["ffmpeg", "-y", "-i", str(silent), "-vf", f"select=eq(n\\,{int(t * 10)})",
                     "-frames:v", "1", str(shot)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                xs.append(self._gold_x(shot))
            self.assertTrue(all(xs[i] < xs[i + 1] - 2 for i in range(2)), xs)
            back = dict(beat, id="from-right", direction="right")
            back["s2_en"] = "First. Second. Third. Fourth."
            back_words = [
                {"text": "Now", "start": 0.1, "end": 0.3},
                {"text": "First", "start": 1.1, "end": 1.3},
                {"text": "Second", "start": 1.6, "end": 1.8},
                {"text": "Third", "start": 2.1, "end": 2.3},
                {"text": "Fourth", "start": 2.6, "end": 2.8},
                {"text": "Same", "start": 3.4, "end": 3.6},
            ]
            dest2 = root / "back.mp4"
            render_animated_clip(
                back, {}, label_lang_code="en",
                holds=[0.8, 2.6, 1.0], still_idx=[0, 1, 2],
                pages=["Now.", "First. Second. Third. Fourth.", "Fourth."],
                audio=audio, dest=dest2, cache_dir=root / "cache",
                captions=False, progress_bar=False, frame=(640, 360), fps=10,
                words=back_words,
            )
            silent2 = next((root / "cache" / "en").glob("from-right-*.mp4"))
            back_xs = []
            for n, t in enumerate((1.15, 1.65, 2.15, 2.65)):
                shot = root / f"back-{n}.png"
                subprocess.check_call(
                    ["ffmpeg", "-y", "-i", str(silent2), "-vf", f"select=eq(n\\,{int(t * 10)})",
                     "-frames:v", "1", str(shot)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                back_xs.append(self._gold_x(shot))
            self.assertTrue(all(back_xs[i] > back_xs[i + 1] + 2 for i in range(3)), back_xs)

    def test_ordinal_labels_and_hook_read_at_phone_size(self):
        """Count labels clear the pixel floor, the hook row is about twice as tall, and takeaway rows share a left edge."""
        import subprocess
        import tempfile

        from PIL import Image

        from anim import render_animated_clip

        how = {
            "id": "how-many",
            "visual": "animated",
            "scene": "ordinal_row",
            "mode": "total",
            "direction": "left",
            "n": 6,
            "mark": 3,
            "s1_zh": "六个图案排成一行。",
            "s2_zh": "一，二，三，四，五，六。",
            "s3_zh": "六个。",
        }
        hook = {
            "id": "hook",
            "visual": "animated",
            "scene": "lesson_hook",
            "motif": "ordinal",
            "n": 6,
            "mark": 3,
            "title_en": "Which place? How many?",
            "s1_en": "Which place is the star?",
        }
        takeaway = {
            "id": "takeaway",
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "ordinal",
            "n": 6,
            "mark": 3,
            "title_zh": "从哪头数？",
            "s1_en": "How many stays six.",
            "s2_en": "From the left, the star is third.",
            "s3_en": "From the right, the same star is fourth.",
            "s4_en": "Which place depends on the end you start from.",
            "s1_zh": "有多少个，还是六个。",
            "s2_zh": "从左边数，星星是第三。",
            "s3_zh": "从右边数，同一颗星星是第四。",
            "s4_zh": "第几个，要看从哪一头数。",
        }
        with tempfile.TemporaryDirectory(prefix="vf-ord-size-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "4", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            render_animated_clip(
                how, {"format": "16:9"}, label_lang_code="zh",
                holds=[0.4, 1.6, 0.5], still_idx=[0, 1, 2],
                pages=["六个。", "一，二，三，四，五，六。", "六个。"],
                audio=audio, dest=root / "how.mp4", cache_dir=root / "cache",
                captions=False, progress_bar=False, frame=(1280, 720), fps=8,
            )
            how_png = root / "how.png"
            subprocess.check_call(
                ["ffmpeg", "-y", "-i", str(next((root / "cache" / "zh").glob("how-many-*.mp4"))),
                 "-vf", "select=eq(n\\,14)", "-frames:v", "1", str(how_png)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            # 48px at 1080p, scaled to 720. The old cap sat near 25px.
            self.assertGreaterEqual(self._label_band_height(how_png), 48 * 720 / 1080 * 0.9)
            for row in _label_row_centres(how_png):
                self.assertGreaterEqual(len(row), 2, how_png.name)
                self.assertLessEqual(max(row) - min(row), 1.0, f"how-many centres {row}")

            render_animated_clip(
                hook, {"format": "16:9"}, label_lang_code="en",
                holds=[1.2], still_idx=[0], pages=["Which place is the star?"],
                audio=audio, dest=root / "hook.mp4", cache_dir=root / "cache",
                captions=False, progress_bar=False, frame=(1280, 720), fps=8,
            )
            hook_png = root / "hook.png"
            subprocess.check_call(
                ["ffmpeg", "-y", "-i", str(next((root / "cache" / "en").glob("hook-*.mp4"))),
                 "-vf", "select=eq(n\\,8)", "-frames:v", "1", str(hook_png)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            # The old hook row was about 40px tall at 1280x720. Twice that is 80.
            self.assertGreaterEqual(self._token_box_height(hook_png), 70)

            render_animated_clip(
                takeaway, {"format": "16:9"}, label_lang_code="zh",
                holds=[0.3, 0.3, 0.3, 0.5], still_idx=[0, 1, 2, 3],
                pages=["a", "b", "c", "d"],
                audio=audio, dest=root / "take.mp4", cache_dir=root / "cache",
                captions=False, progress_bar=False, frame=(1280, 720), fps=8,
            )
            take_png = root / "take.png"
            duration = float(subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", str(root / "take.mp4")],
                text=True,
            ))
            last = max(0, int(duration * 8) - 1)
            subprocess.check_call(
                ["ffmpeg", "-y", "-i", str(root / "take.mp4"),
                 "-vf", f"select=eq(n\\,{last})", "-frames:v", "1", str(take_png)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            lefts, heights = self._token_row_edges(take_png)
            self.assertEqual(len(lefts), 4, lefts)
            self.assertLessEqual(max(lefts) - min(lefts), 4, lefts)
            self.assertLessEqual(max(heights) - min(heights), 8, heights)

    def test_ordinal_labels_keep_a_gap(self):
        """Adjacent place labels stay at least 12px apart, in every language and aspect."""
        import subprocess
        import tempfile

        from anim import render_animated_clip

        speech = {
            "en": ("Start at the left.", "First. Second. Third.", "The star is third.",
                   "First. Second. Third. Fourth."),
            "zh": ("从左边数。", "第一，第二，第三。", "星星是第三。", "第一，第二，第三，第四。"),
            "zh_hk": ("由左邊數。", "第一，第二，第三。", "星星係第三。", "第一，第二，第三，第四。"),
        }
        frames = ((1280, 720), (720, 1280))
        with tempfile.TemporaryDirectory(prefix="vf-ord-gap-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "4", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for lang, lines in speech.items():
                for direction, spoken in (("left", lines[1]), ("right", lines[3])):
                    beat = {
                        "id": f"from-{direction}",
                        "visual": "animated",
                        "scene": "ordinal_row",
                        "mode": "ordinal",
                        "direction": direction,
                        "n": 6,
                        "mark": 3,
                        "s1_en": lines[0], "s2_en": spoken, "s3_en": lines[2],
                        "s1_zh": lines[0], "s2_zh": spoken, "s3_zh": lines[2],
                        "s1_zh_hk": lines[0], "s2_zh_hk": spoken, "s3_zh_hk": lines[2],
                    }
                    for frame in frames:
                        dest = root / f"{lang}-{direction}-{frame[0]}.mp4"
                        render_animated_clip(
                            beat, {"format": "9:16" if frame[1] > frame[0] else "16:9"},
                            label_lang_code=lang,
                            holds=[0.4, 1.6, 0.6], still_idx=[0, 1, 2],
                            pages=["a", "b", "c"],
                            audio=audio, dest=dest, cache_dir=root / "cache",
                            captions=False, progress_bar=False, frame=frame, fps=8,
                        )
                        silent = max((root / "cache" / lang).glob(f"from-{direction}-*.mp4"), key=lambda p: p.stat().st_mtime)
                        shot = root / f"{lang}-{direction}-{frame[0]}.png"
                        duration = float(subprocess.check_output(
                            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                             "-of", "csv=p=0", str(silent)],
                            text=True,
                        ))
                        last = max(0, int(duration * 8) - 1)
                        subprocess.check_call(
                            ["ffmpeg", "-y", "-i", str(silent),
                             "-vf", f"select=eq(n\\,{last})", "-frames:v", "1", str(shot)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        )
                        gaps = self._ordinal_label_gaps(shot)
                        portrait = frame[1] > frame[0]
                        need = 12.0 * frame[0] / (1080.0 if portrait else 1920.0)
                        self.assertGreaterEqual(len(gaps), 2, f"{shot.name} {gaps}")
                        self.assertTrue(
                            all(gap + 0.5 >= need for gap in gaps),
                            f"{shot.name} gaps {gaps} need {need:.1f}",
                        )

    def _ordinal_label_gaps(self, path) -> list[float]:
        """Pixel gaps between adjacent place labels sitting above the token row."""
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()

        def white_runs(y, min_w):
            runs = []
            x = 0
            while x < w:
                r, g, b = px[x, y]
                if r > 245 and g > 245 and b > 245:
                    x1 = x
                    while x1 + 1 < w and px[x1 + 1, y][0] > 245 and px[x1 + 1, y][1] > 245 and px[x1 + 1, y][2] > 245:
                        x1 += 1
                    if x1 - x >= min_w:
                        runs.append((x, x1))
                    x = x1 + 1
                else:
                    x += 1
            return runs

        candidates = []
        for y in range(int(h * 0.12), int(h * 0.8)):
            runs = white_runs(y, max(8, w // 90))
            # Six tokens. A dot can split one box into two runs, so ignore those rows.
            if not 4 <= len(runs) <= 8:
                continue
            widths = [b - a for a, b in runs]
            centres_y = [(a + b) / 2.0 for a, b in runs]
            pitches = [centres_y[i + 1] - centres_y[i] for i in range(len(centres_y) - 1)]
            if min(pitches) <= 0 or max(pitches) / min(pitches) > 1.2:
                continue
            if max(widths) / max(1, min(widths)) > 1.35:
                continue
            if min(widths) < min(pitches) * 0.45:
                continue
            below = white_runs(min(h - 1, y + 3), max(8, w // 90))
            if not 4 <= len(below) <= 8:
                continue
            candidates.append((min(widths), y, runs))
        self.assertTrue(candidates, path.name)
        widest = max(item[0] for item in candidates)
        # The top edge of the tokens: wide runs, and the highest such row.
        _width, box_top, boxes = min(
            (item for item in candidates if item[0] >= widest * 0.9),
            key=lambda item: item[1],
        )
        centres = [(a + b) / 2.0 for a, b in boxes]
        pitch = centres[1] - centres[0]

        def dark(x, y):
            r, g, b = px[x, y]
            return r < 80 and g < 90 and b < 120 and max(r, g, b) > 12

        rows = []
        for y in range(box_top - 8, max(0, box_top - int(pitch * 1.6)), -1):
            if any(dark(x, y) for x in range(0, w, 2)):
                rows.append(y)
        self.assertTrue(rows, path.name)
        # The place labels are the first tall dark band above the tokens. The
        # box stroke is only a few pixels, and the title sits higher.
        bands = []
        start = prev = rows[0]
        for y in rows[1:]:
            if prev - y > 6:
                bands.append((min(start, prev), max(start, prev)))
                start = y
            prev = y
        bands.append((min(start, prev), max(start, prev)))
        tall = [band for band in bands if band[1] - band[0] >= 8]
        self.assertTrue(tall, bands)
        label_lo, label_hi = tall[0]
        spans = []
        for centre in centres:
            xs = [
                x for y in range(label_lo, label_hi + 1)
                for x in range(max(0, int(centre - pitch * 0.49)), min(w, int(centre + pitch * 0.49)))
                if dark(x, y)
            ]
            spans.append((min(xs), max(xs)) if xs else None)
        gaps = []
        for i in range(len(spans) - 1):
            if spans[i] is None or spans[i + 1] is None:
                continue
            gaps.append(spans[i + 1][0] - spans[i][1])
        return gaps

    def _label_band_height(self, path) -> int:
        """Height of the dark text band that sits above the token row."""
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()
        rows = []
        for y in range(int(h * 0.2), int(h * 0.75)):
            dark = 0
            for x in range(w):
                r, g, b = px[x, y]
                if r < 70 and g < 80 and b < 110 and max(r, g, b) > 15:
                    dark += 1
            if dark > 12:
                rows.append(y)
        self.assertTrue(rows, path.name)
        # Split into bands and take the one just above the boxes (not the title).
        bands = []
        start = prev = rows[0]
        for y in rows[1:]:
            if y - prev > 4:
                bands.append((start, prev))
                start = y
            prev = y
        bands.append((start, prev))
        tall = [b for b in bands if b[1] - b[0] >= 8]
        self.assertGreaterEqual(len(tall), 1, bands)
        # The labels are the band closest above the token boxes, so the lower one
        # when a title is also in range. A lone count line is the only band.
        label = tall[-1] if len(tall) > 1 else tall[0]
        return label[1] - label[0] + 1

    def _token_box_height(self, path) -> int:
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()
        rows = []
        for y in range(h):
            boxes = 0
            for x in range(w):
                r, g, b = px[x, y]
                if r > 245 and g > 245 and b > 245:
                    boxes += 1
            if boxes > 30:
                rows.append(y)
        self.assertTrue(rows, path.name)
        start = prev = rows[0]
        best = (rows[0], rows[0])
        for y in rows[1:]:
            if y - prev > 3:
                if prev - start > best[1] - best[0]:
                    best = (start, prev)
                start = y
            prev = y
        if prev - start > best[1] - best[0]:
            best = (start, prev)
        return best[1] - best[0] + 1

    def _token_row_edges(self, path):
        """Left edge and height of each token row, from the white boxes."""
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()
        bands = []
        y = 0
        while y < h:
            xs = [
                x for x in range(w)
                if px[x, y][0] > 245 and px[x, y][1] > 245 and px[x, y][2] > 245
            ]
            if len(xs) > 20:
                y1 = y
                acc = list(xs)
                while y1 + 1 < h:
                    nxt = [
                        x for x in range(w)
                        if px[x, y1 + 1][0] > 245 and px[x, y1 + 1][1] > 245 and px[x, y1 + 1][2] > 245
                    ]
                    if len(nxt) < 20:
                        break
                    y1 += 1
                    acc.extend(nxt)
                if y1 - y > 8:
                    bands.append((min(acc), y1 - y + 1))
                y = y1 + 1
            else:
                y += 1
        lefts = [left for left, _ in bands]
        heights = [height for _, height in bands]
        return lefts, heights

    def test_takeaway_grid_fills_cells_in_both_aspects(self):
        """Each takeaway row stays in its cell, pictures stay apart, and the type meets the floor.

        Checked for the ten-frame recap, the counters recap, and the three-line
        track recap, in English, 简体, and Cantonese, at 16:9 and 9:16.
        """
        import subprocess
        import tempfile

        from PIL import Image

        from anim import render_animated_clip, takeaway_grid

        beat = {
            "id": "takeaway",
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "ten_frame",
            "title_en": "Find the ten first",
            "s1_en": "One full frame is one ten.",
            "s2_en": "Ten and three more make thirteen.",
            "s3_en": "Two full frames make twenty.",
            "s4_en": "Find the ten first. Then count the rest.",
            "title_zh": "先找十",
            "s1_zh": "一个满框，就是一个十。",
            "s2_zh": "十再多三个，就是十三。",
            "s3_zh": "两个满框，就是二十。",
            "s4_zh": "先找十，再数剩下的。",
            "title_zh_hk": "先搵十",
            "s1_zh_hk": "一個滿框，就係一個十。",
            "s2_zh_hk": "十再多三個，就係十三。",
            "s3_zh_hk": "兩個滿框，就係二十。",
            "s4_zh_hk": "先搵十，再數剩低嘅。",
        }
        counted = {
            "id": "takeaway",
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "counters",
            "count": 5,
            "title_en": "Count carefully",
            "s1_en": "Touch each one once. One, two, three, four, five.",
            "s2_en": "The last number tells how many. Five.",
            "s3_en": "Move them around. Still five.",
            "s4_en": "Nothing there? That is zero.",
            "title_zh": "逐个数清楚",
            "s1_zh": "每个只点一次。一，二，三，四，五。",
            "s2_zh": "最后说的数，就是有多少。五个。",
            "s3_zh": "搬一搬，还是五个。",
            "s4_zh": "什么都没有？就是零。",
            "title_zh_hk": "逐個數清楚",
            "s1_zh_hk": "每個只係指一次。一，二，三，四，五。",
            "s2_zh_hk": "最後講嘅數，就係有幾多。五個。",
            "s3_zh_hk": "搬吓佢哋，都係五個。",
            "s4_zh_hk": "乜都冇？就係零。",
        }
        track = {
            "id": "takeaway",
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "track",
            "title_en": "One at a time",
            "s1_en": "Count on means one more each time.",
            "s2_en": "Count back means one less each time.",
            "s3_en": "You can count back across ten.",
            "title_zh": "一次一个",
            "s1_zh": "顺着数，就是每次多一个。",
            "s2_zh": "倒着数，就是每次少一个。",
            "s3_zh": "倒着数，也可以跨过十。",
            "title_zh_hk": "一次一個",
            "s1_zh_hk": "順住數，就係每次多一個。",
            "s2_zh_hk": "倒轉數，就係每次少一個。",
            "s3_zh_hk": "倒轉數，都可以跨過十。",
        }
        ordinal = {
            "id": "takeaway",
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "ordinal",
            "n": 6,
            "mark": 3,
            "title_en": "Which end?",
            "s1_en": "How many stays six.",
            "s2_en": "From the left, the star is third.",
            "s3_en": "From the right, the same star is fourth.",
            "s4_en": "Which place depends on the end you start from.",
            "title_zh": "从哪头数？",
            "s1_zh": "有多少个，还是六个。",
            "s2_zh": "从左边数，星星是第三。",
            "s3_zh": "从右边数，同一颗星星是第四。",
            "s4_zh": "第几个，要看从哪一头数。",
            "title_zh_hk": "由邊頭數？",
            "s1_zh_hk": "有幾多個，都係六個。",
            "s2_zh_hk": "由左邊數，星星係第三。",
            "s3_zh_hk": "由右邊數，同一粒星星係第四。",
            "s4_zh_hk": "第幾個，要睇由邊一頭數。",
        }
        pairs = {
            "id": "takeaway",
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "pairs",
            "n": 8,
            "also": 19,
            "title_en": "Even or odd?",
            "s1_en": "Eight makes four pairs. Eight is even.",
            "s2_en": "Nine leaves one. Nine is odd.",
            "s3_en": "A pair holds two, not three.",
            "s4_en": "Nineteen makes nine pairs, one left.",
            "title_zh": "单数还是双数？",
            "s1_zh": "八个配成四对，八是双数。",
            "s2_zh": "九个剩下一个，九是单数。",
            "s3_zh": "一对只放两个，不放三个。",
            "s4_zh": "十九个配成九对，单独剩一个。",
            "title_zh_hk": "單數定雙數？",
            "s1_zh_hk": "八個配成四對，八係雙數。",
            "s2_zh_hk": "九個剩低一個，九係單數。",
            "s3_zh_hk": "一對只放兩個，唔放三個。",
            "s4_zh_hk": "十九個配成九對，單獨剩一個。",
        }
        cards = (
            ("ten", beat, 4),
            ("count", counted, 4),
            ("track", track, 3),
            ("ordinal", ordinal, 4),
            ("pairs", pairs, 4),
        )

        def pix_y(grid, manim_y):
            return (grid["fh"] / 2 - manim_y) / grid["fh"] * grid["ph"]

        def pix_x(grid, manim_x):
            return (manim_x + grid["fw"] / 2) / grid["fw"] * grid["pw"]

        with tempfile.TemporaryDirectory(prefix="vf-recap-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "3", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for motif, card, steps in cards:
                holds = [0.3] * (steps - 1) + [0.5]
                for lang, frame in (
                    ("en", (1280, 720)),
                    ("zh", (1280, 720)),
                    ("zh_hk", (1280, 720)),
                    ("en", (720, 1280)),
                    ("zh", (720, 1280)),
                    ("zh_hk", (720, 1280)),
                ):
                    dest = root / f"{motif}-{lang}-{frame[0]}x{frame[1]}.mp4"
                    render_animated_clip(
                        card, {"format": "9:16" if frame[1] > frame[0] else "16:9"},
                        label_lang_code=lang, holds=holds, still_idx=list(range(steps)),
                        pages=["a"] * steps, audio=audio, dest=dest,
                        cache_dir=root / "cache", captions=False, progress_bar=False,
                        frame=frame, fps=8,
                    )
                    shot = root / f"{motif}-{lang}-{frame[0]}x{frame[1]}.png"
                    duration = float(subprocess.check_output(
                        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                         "-of", "csv=p=0", str(dest)],
                        text=True,
                    ))
                    last = max(0, int(duration * 8) - 1)
                    subprocess.check_call(
                        ["ffmpeg", "-y", "-i", str(dest), "-vf", f"select=eq(n\\,{last})",
                         "-frames:v", "1", str(shot)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    self._takeaway_frame_matches_grid(shot, steps)

    def _takeaway_frame_matches_grid(self, path, steps: int):
        """Ink sits in its cell, pictures do not meet, and the body type meets the floor."""
        from PIL import Image

        from anim import TAKEAWAY_COLUMN_GAP_PX, takeaway_grid

        img = Image.open(path).convert("RGB")
        px = img.load()
        w, h = img.size
        grid = takeaway_grid(w, h, steps)

        def ink(x, y):
            r, g, b = px[x, y]
            return not (r > 232 and g > 226 and b > 216)

        def py(manim_y):
            return (grid["fh"] / 2 - manim_y) / grid["fh"] * h

        def px_of(manim_x):
            return (manim_x + grid["fw"] / 2) / grid["fw"] * w

        left = int(px_of(grid["left"]))
        right = int(px_of(grid["right"]))
        top = int(py(grid["top"]))
        bottom = int(py(grid["rows_bottom"]))
        outside = 0
        ys = []
        for y in range(h):
            for x in range(0, w, 2):
                if not ink(x, y):
                    continue
                ys.append(y)
                if x < left - 3 or x > right + 3 or y < top - 3 or y > bottom + 3:
                    outside += 1
        self.assertEqual(outside, 0, f"{path.name} outside {outside}")
        self.assertTrue(ys, path.name)
        safe_span = bottom - top
        self.assertGreaterEqual(max(ys) - min(ys), int(safe_span * 0.75), path.name)

        cell_px = []
        for cell in grid["cells"]:
            cell_px.append((int(py(cell["top"])), int(py(cell["bottom"]))))
        for index, (cell_top, cell_bottom) in enumerate(cell_px):
            if index + 1 < len(cell_px):
                self.assertLessEqual(cell_bottom, cell_px[index + 1][0] + 1, path.name)
            stray = 0
            for y in range(max(0, cell_top), min(h, cell_bottom)):
                for x in range(0, w, 3):
                    if ink(x, y) and (x < left - 2 or x > right + 2):
                        stray += 1
            self.assertEqual(stray, 0, f"{path.name} row {index} outside")

        # Pictures live in the visual slot. The empty band between those slots
        # is at least a quarter of the row, so two pictures cannot touch.
        vis_left = int(px_of(grid["vis_left"]))
        vis_right = int(px_of(grid["vis_left"] + grid["vis_w"]))
        cell_h = cell_px[0][1] - cell_px[0][0]
        visual_rows = []
        for cell_top, cell_bottom in cell_px:
            zone_bottom = cell_bottom
            if grid["portrait"]:
                zone_bottom = cell_top + int(0.50 * (cell_bottom - cell_top))
            found = [
                y for y in range(max(0, cell_top), min(h, zone_bottom))
                if sum(1 for x in range(max(0, vis_left), min(w, vis_right), 3) if ink(x, y)) > 1
            ]
            self.assertTrue(found, f"{path.name} empty visual {cell_top}-{cell_bottom}")
            visual_rows.append((min(found), max(found)))
        for earlier, later in zip(visual_rows, visual_rows[1:]):
            gap = later[0] - earlier[1]
            # The picture is fitted to 75% of the cell, so the layout gap is 25%.
            # Strokes sit a few pixels outside that box; 22% still rejects frames that touch.
            self.assertGreaterEqual(gap, int(cell_h * 0.22), f"{path.name} gap {gap} cell {cell_h} {visual_rows}")

        if not grid["portrait"]:
            # The picture, including a 13 or a 20, stays about 40px (at 1080p) clear of the text column.
            # Measure the first ink run that begins in the picture column, so the sentence itself does not count.
            need = TAKEAWAY_COLUMN_GAP_PX * h / 1080.0 - 2
            text_edge = int(px_of(grid["text_left"]))
            visual_right = left
            for y in range(max(0, cell_px[0][0]), min(h, cell_px[-1][1]), 2):
                seen = False
                last = None
                for x in range(max(0, left), min(w, text_edge + 40)):
                    if ink(x, y):
                        if not seen and x >= text_edge - 4:
                            break
                        seen = True
                        last = x
                    elif seen and last is not None and x > last + 6:
                        break
                if last is not None:
                    visual_right = max(visual_right, last)
            self.assertGreaterEqual(
                text_edge - visual_right, need,
                f"{path.name} column gap {text_edge - visual_right:.0f} vs {need:.0f}",
            )
        else:
            # Wrapped lines are centred, and the row block sits in the middle of the safe band.
            centre = w / 2.0
            for cell_top, cell_bottom in cell_px:
                zone = cell_top + int(0.58 * (cell_bottom - cell_top))
                rows_y = [
                    y for y in range(max(0, zone), min(h, cell_bottom))
                    if sum(1 for x in range(left, right, 3) if ink(x, y)) > 2
                ]
                start = prev = None
                for y in rows_y:
                    if start is None:
                        start = prev = y
                    elif y - prev > 4:
                        xs = [x for x in range(left, right) if any(ink(x, yy) for yy in range(start, prev + 1))]
                        if xs:
                            mid = (min(xs) + max(xs)) / 2.0
                            self.assertLess(abs(mid - centre), w * 0.08, f"{path.name} line at {start} mid {mid:.0f}")
                        start = prev = y
                    else:
                        prev = y
                if start is not None and prev is not None:
                    xs = [x for x in range(left, right) if any(ink(x, yy) for yy in range(start, prev + 1))]
                    if xs:
                        mid = (min(xs) + max(xs)) / 2.0
                        self.assertLess(abs(mid - centre), w * 0.08, f"{path.name} line at {start} mid {mid:.0f}")
            content = [
                y for y in range(max(0, cell_px[0][0]), min(h, cell_px[-1][1]))
                if sum(1 for x in range(left, right, 4) if ink(x, y)) > 2
            ]
            self.assertTrue(content, path.name)
            above = content[0] - cell_px[0][0]
            below = cell_px[-1][1] - content[-1]
            band = cell_px[-1][1] - cell_px[0][0]
            self.assertLess(abs(above - below), max(16, int(band * 0.12)), f"{path.name} above {above} below {below}")

        floor = float(grid["floor_px"])
        text_left = int(px_of(grid["text_left"]))
        text_bands = []
        if grid["portrait"]:
            for cell_top, cell_bottom in cell_px:
                zone = cell_top + int((1.0 - 0.55) * (cell_bottom - cell_top))
                rows = [y for y in range(zone, cell_bottom) if sum(1 for x in range(left, right, 3) if ink(x, y)) > 2]
                if not rows:
                    continue
                text_bands.append(max(rows) - min(rows) + 1)
        else:
            rows = [
                y for y in range(cell_px[0][0], cell_px[-1][1])
                if sum(1 for x in range(text_left, right, 3) if ink(x, y)) > 2
            ]
            start = prev = None
            for y in rows:
                if start is None:
                    start = prev = y
                elif y - prev > 3:
                    if prev - start >= 8:
                        text_bands.append(prev - start + 1)
                    start = prev = y
                else:
                    prev = y
            if start is not None and prev - start >= 8:
                text_bands.append(prev - start + 1)
        self.assertTrue(text_bands, path.name)
        for band in text_bands:
            line_h = band / max(1, round(band / max(floor, 1)))
            self.assertGreaterEqual(line_h, floor * 0.78, f"{path.name} font {line_h:.1f} vs {floor:.1f}")

    def _gold_x(self, path):
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        pts = []
        for y in range(h):
            for x in range(w):
                r, g, b = img.getpixel((x, y))
                if r > 190 and r > g + 12 and g > b + 30:
                    pts.append(x)
        self.assertGreater(len(pts), 8, path.name)
        return sum(pts) / len(pts)


P1 = ROOT / "lessons" / "P1"
P2 = ROOT / "lessons" / "P2"
# Simplified forms whose traditional counterparts differ. Shared glyphs are omitted.
LEAK = set(
    "凑个两还满这们边进绿圆东国学时间说话语对发经过门问为会后云块体从来里"
    "数点几盘顺转开现样长头关动电车无万么着贝风鱼鸟页观"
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


class SceneRegistryTest(unittest.TestCase):
    def test_registry_order_and_step_counts(self):
        self.assertEqual(
            list(REGISTRY),
            [
                "one_ten", "ten_and_ones", "make_ten", "count_objects", "number_track",
                "ordinal_row", "pair_counters", "part_whole", "number_blocks",
                "estimate_group", "row_match", "place_sum", "column_calc", "equal_groups",
                "share_groups",
                "shape_line", "flat_shape", "shape_join", "solid_shape", "solid_faces", "shape_angle",
                "shape_perp", "shape_distance", "shape_compass", "object_place",
                "measure_line", "coin_row", "money_change", "note_value", "day_time",
                "pictogram",
                "lesson_hook", "lesson_takeaway",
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
        self.assertEqual(takeaway_cue_picture({"kind": "coin", "coin": 100}), ("coin", 100))
        self.assertEqual(
            takeaway_cue_picture({"kind": "time", "mode": "hops", "start": 11, "steps": 2}),
            ("time", "hops", 11, 2, 0),
        )
        self.assertIsNone(takeaway_cue_picture({"kind": "coin", "coin": 3}))
        hook = self._spoken(scene="lesson_hook", motif="measure", kind="ruler", title_en="Length", title_zh="长度", title_zh_hk="長度", s1_en="Which?", s1_zh="哪条？", s1_zh_hk="邊條？")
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

    def test_everyday_scenes_draw_length_coins_and_clocks(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from scene_registry import scene_spec

        prepare_fonts()
        wide = {
            "pixel_width": 1920, "pixel_height": 1080,
            "frame_width": 8 * 16 / 9, "frame_height": 8, "frame_rate": 15,
        }

        def render(beat):
            spec = scene_spec(beat, "en")
            scene = _make_scene(spec, [0.45, 0.6, 0.45])
            with tempconfig(wide):
                scene.render(preview=False)
            return scene

        with tempconfig(wide):
            aligned = render(self._spoken(
                scene="measure_line", mode="length", action="align", a=4, b=8,
                title_en="Line up the ends",
            ))
            picture = aligned.vf_picture
            unit = 1080 / 8
            self.assertGreaterEqual(float(aligned.vf_title.height) * unit, 47)
            self.assertLess(abs(picture.vf_bars[0].get_left()[0] - picture.vf_bars[1].get_left()[0]), 0.05)
            self.assertGreater(float(picture.vf_bars[1].width), float(picture.vf_bars[0].width) + 0.4)
            # The teaching picture fills the room between the title and the caption.
            self.assertGreater(max(float(picture.width) / (8 * 16 / 9), float(picture.height) / 8), 0.40)
            self.assertLess(float(picture.get_top()[1]), float(aligned.vf_title.get_bottom()[1]) - 0.2)
            wider = render(self._spoken(
                scene="measure_line", mode="length", action="width", a=8, b=4,
                title_en="Wider is not longer",
            ))
            bars = wider.vf_picture.vf_bars
            self.assertGreater(float(bars[0].width), float(bars[1].width))
            self.assertIs(wider.vf_picture.vf_marked, bars[0])
            self.assertNotEqual(
                bars[1].get_stroke_color().to_hex().lower(),
                wider.vf_picture.vf_marked.get_stroke_color().to_hex().lower(),
            )
            three = render(self._spoken(
                scene="day_time", mode="clock", hour=3, minute=0, hand="hour",
                title_en="Three o'clock",
            ))
            centre = three.vf_face.get_center()
            self.assertGreater(three.vf_minute.get_end()[1], centre[1] + 0.35)
            self.assertGreater(three.vf_hour.get_end()[0], centre[0] + 0.25)
            half = render(self._spoken(
                scene="day_time", mode="clock", hour=7, minute=30, hand="minute",
                title_en="Half past seven",
            ))
            centre = half.vf_face.get_center()
            self.assertLess(half.vf_minute.get_end()[1], centre[1] - 0.35)
            self.assertLess(half.vf_hour.get_end()[0], centre[0] - 0.15)
            self.assertLess(half.vf_hour.get_end()[1], centre[1] - 0.15)
            noon = render(self._spoken(
                scene="day_time", mode="clock", hour=12, minute=30, hand="hour",
                title_en="Half past twelve",
            ))
            centre = noon.vf_face.get_center()
            self.assertGreater(noon.vf_hour.get_end()[1], centre[1] + 0.2)
            self.assertGreater(noon.vf_hour.get_end()[0], centre[0] + 0.05)
            for clock in (three, half, noon):
                self.assertTrue(_ticks_miss_the_numerals(clock.vf_picture))
                self.assertEqual(len(clock.vf_picture.vf_ticks), 12)
            from manim import Text

            from everyday_draw import _clock

            latin, cjk = prepare_fonts()

            def write(text, size=28, latin=latin, cjk=cjk):
                font = cjk if any("\u4e00" <= ch <= "\u9fff" for ch in str(text)) else latin
                return Text(str(text), font=font, font_size=size, color="#0B1F3A")

            # Hook and takeaway clocks use the smaller face.
            self.assertTrue(_ticks_miss_the_numerals(_clock(7, 30, write, radius=1.15)))
            coins = render(self._spoken(
                scene="coin_row", part="show",
                coins=[10, 20, 50, 100, 200, 500, 1000], focus=3,
                title_en="One dollar",
            ))
            self.assertEqual(len(coins.vf_picture.vf_coins), 7)
            self.assertGreater(float(coins.vf_picture.vf_ring.get_stroke_opacity()), 0.9)
            frame_w = 8 * 16 / 9
            coin_w = max(float(token.width) for token in coins.vf_picture.vf_coins)
            # A four-across row used to stop near 8% of the frame. It now fills the band.
            self.assertGreater(coin_w / frame_w, 0.11)
            self.assertGreater(float(coins.vf_picture.width) / frame_w, 0.50)
            self.assertGreater(float(coins.vf_picture.height) / 8, 0.40)
            self.assertLess(
                float(coins.vf_picture.get_top()[1]),
                float(coins.vf_title.get_bottom()[1]) - 0.15,
            )
            pair = render(self._spoken(
                scene="coin_row", part="pair", coins=[20, 200], focus=1,
                title_en="Cents are not dollars",
            ))
            pair_w = max(float(token.width) for token in pair.vf_picture.vf_coins)
            self.assertGreater(pair_w / frame_w, 0.15)
            swap = render(self._spoken(
                scene="coin_row", part="swap", coins=[500], into=[100, 100, 100, 100, 100],
                title_en="Five one-dollar coins",
            ))
            ys = [float(token.get_center()[1]) for token in swap.vf_picture.vf_coins]
            self.assertLess(max(ys) - min(ys), 0.25)
            hook = render(self._spoken(
                scene="lesson_hook", motif="money", kind="coin",
                title_en="Hong Kong coins", title_zh="香港的硬币", title_zh_hk="香港嘅硬幣",
            ))
            self.assertGreater(float(hook.vf_cue.width) / frame_w, 0.15)
            self.assertLess(float(hook.vf_cue.get_top()[1]), float(hook.vf_title.get_bottom()[1]) - 0.12)
            from everyday_draw import _row_counts

            self.assertEqual(_row_counts(7), [4, 3])
            with tempconfig({
                "pixel_width": 1080, "pixel_height": 1920,
                "frame_width": 8.0 * 1080 / 1920, "frame_height": 8.0,
            }):
                self.assertEqual(_row_counts(7), [2, 2, 3])
            month = render(self._spoken(
                scene="day_time", mode="calendar", year=2026, month=11, day=18,
                title_en="18 November",
            ))
            self.assertEqual(month.vf_day, 18)
            self.assertEqual(month.vf_column, 2)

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
        self.assertTrue(scene_problems(beat(mode="tens", count=10000)))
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
        self.assertIsNone(takeaway_cue_picture({"kind": "tiles", "values": [10000]}))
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

    def test_equal_groups_keeps_official_multiply_pictures(self):
        """P2-NUM-12 to 15 use the MathQuiz 2N3 examples, not number_blocks groups."""
        spoken = {
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }

        def beat(**extra):
            row = {"visual": "animated", "scene": "equal_groups"}
            row.update(spoken)
            row.update(extra)
            return row

        self.assertEqual(scene_problems(beat(mode="groups", groups=3, each=4)), [])
        self.assertEqual(scene_problems(beat(mode="unequal", counts=[2, 3, 4])), [])
        self.assertEqual(scene_problems(beat(mode="rearrange", counts=[2, 3, 4], each=3)), [])
        self.assertEqual(scene_problems(beat(mode="sentence", action="write", groups=3, each=4)), [])
        self.assertEqual(scene_problems(beat(mode="sentence", action="contrast", groups=3, each=4)), [])
        self.assertEqual(scene_problems(beat(mode="array", action="count", rows=3, cols=4)), [])
        self.assertEqual(scene_problems(beat(mode="array", action="turn", rows=3, cols=4)), [])
        self.assertEqual(scene_problems(beat(mode="array", action="pair", rows=2, cols=5)), [])
        self.assertEqual(scene_problems(beat(mode="facts", each=2, groups=4, more=1)), [])
        self.assertEqual(scene_problems(beat(mode="facts", each=5, groups=3, more=1)), [])
        self.assertEqual(scene_problems(beat(mode="facts", each=10, groups=4, more=1)), [])
        self.assertEqual(scene_problems(beat(mode="groups", groups=1, each=7)), [])
        self.assertEqual(scene_problems(beat(mode="groups", groups=7, each=1)), [])
        self.assertIn(
            "equal_groups mode groups needs groups from 1 to 10 and each from 1 to 10.",
            scene_problems(beat(mode="groups", groups=3, each=0)),
        )
        self.assertIn(
            "equal_groups mode groups stays within 40 counters.",
            scene_problems(beat(mode="groups", groups=10, each=5)),
        )
        self.assertIn(
            "equal_groups mode unequal needs groups that are not all the same size.",
            scene_problems(beat(mode="unequal", counts=[3, 3, 3])),
        )
        self.assertIn(
            "equal_groups mode sentence does not use 2 × 2, because 2 + 2 equals the product.",
            scene_problems(beat(mode="sentence", action="contrast", groups=2, each=2)),
        )
        self.assertIn(
            "number_blocks mode groups needs a from 2 to 5 and n from 1 to 6.",
            scene_problems(self._spoken(scene="number_blocks", mode="groups", a=10, n=4)),
        )
        labelled = equal_groups_plan(beat(mode="groups", groups=3, each=4))
        self.assertEqual(labelled["counts"], [4, 4, 4])
        self.assertEqual(labelled["total"], 12)
        uneven = equal_groups_plan(beat(mode="unequal", counts=[2, 3, 4]))
        self.assertEqual(uneven["total"], 9)
        self.assertFalse(uneven["equal"])
        moved = equal_groups_plan(beat(mode="rearrange", counts=[2, 3, 4], each=3))
        self.assertEqual(moved["target"], [3, 3, 3])
        self.assertEqual(moved["moves"], [0, 0, 1, 1, 1, 2, 2, 2, 0])
        self.assertEqual(equal_groups_moves([2, 3, 4], 3), [0, 0, 1, 1, 1, 2, 2, 2, 0])
        self.assertEqual(moved["moves"].count(0), 3)
        written = equal_groups_plan(beat(mode="sentence", action="write", groups=3, each=4))
        self.assertEqual(written["addends"], [4, 4, 4])
        self.assertEqual(written["times"], [3, 4, 12])
        self.assertEqual(written["plus"], [3, 4, 7])
        self.assertEqual(written["swapped"], [4, 3, 12])
        counted = equal_groups_plan(beat(mode="array", action="count", rows=3, cols=4))
        self.assertEqual(counted["row_totals"], [4, 8, 12])
        self.assertEqual(counted["col_totals"], [3, 6, 9, 12])
        self.assertEqual(counted["turned_rows"], 4)
        self.assertEqual(counted["turned_cols"], 3)
        twos = equal_groups_plan(beat(mode="facts", each=2, groups=4, more=1))
        self.assertEqual(twos["skip"], [2, 4, 6, 8])
        self.assertEqual(twos["next_skip"], [2, 4, 6, 8, 10])
        self.assertEqual(twos["fact"], [4, 2, 8])
        self.assertEqual(twos["next_fact"], [5, 2, 10])
        fives = equal_groups_plan(beat(mode="facts", each=5, groups=3, more=1))
        self.assertEqual(fives["skip"], [5, 10, 15])
        self.assertEqual(fives["next_fact"], [4, 5, 20])
        tens = equal_groups_plan(beat(mode="facts", each=10, groups=4, more=1))
        self.assertEqual(tens["skip"], [10, 20, 30, 40])
        self.assertEqual(tens["next_fact"], [5, 10, 50])
        self.assertEqual(equal_groups_counts(beat(mode="facts", each=2, groups=4, more=1)), [(0, 4)])
        self.assertEqual(
            equal_groups_counts(beat(mode="array", action="count", rows=3, cols=4)),
            [(1, 3), (2, 4)],
        )
        written_labels = beat(mode="sentence", action="write", groups=3, each=4)
        en = labels_for(written_labels, "en")
        zh = labels_for(written_labels, "zh")
        hk = labels_for(written_labels, "zh_hk")
        self.assertEqual(en["multiply"], "× sign")
        self.assertEqual(zh["add_tokens"], ["4", "+", "4", "+", "4", "=", "12"])
        self.assertEqual(zh["times_tokens"], ["3", "×", "4", "=", "12"])
        self.assertEqual(zh["multiply"], "乘号")
        self.assertEqual(hk["multiply"], "乘號")
        self.assertEqual(hk["product"], "積")
        contrast = beat(mode="sentence", action="contrast", groups=3, each=4)
        self.assertEqual(labels_for(contrast, "zh")["title"], "不是相加")
        self.assertEqual(labels_for(contrast, "zh_hk")["title"], "唔係相加")
        self.assertNotIn("個", _label_text(zh))
        self.assertEqual(sorted({ch for ch in _label_text(hk) if ch in LEAK}), [])
        turn = labels_for(beat(mode="array", action="turn", rows=3, cols=4), "zh_hk")
        self.assertEqual(turn["times_tokens"], ["3", "×", "4", "=", "12"])
        self.assertEqual(turn["swap_tokens"], ["4", "×", "3", "=", "12"])
        self.assertEqual(turn["title"], "轉動排列")
        self.assertEqual(labels_for(beat(mode="unequal", counts=[2, 3, 4]), "zh")["not_equal"], "不相等")
        self.assertEqual(labels_for(beat(mode="unequal", counts=[2, 3, 4]), "zh_hk")["not_equal"], "唔相等")

        titles = {
            "P2-NUM-12": ("Look for equal groups", "找出等量的组", "找出等量的組"),
            "P2-NUM-13": ("From repeated addition to ×", "从连加到乘法", "從連加到乘法"),
            "P2-NUM-14": ("Turn rows and columns", "转动行与列", "轉動行與列"),
            "P2-NUM-15": ("Build facts with 2, 5 and 10", "用2、5和10建立乘法算式", "用2、5和10建立乘法算式"),
        }
        for name, title in titles.items():
            lesson = load_lesson(P2 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P2 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["beats"][0].get("grade"), "P2")
            self.assertEqual(labels_for(lesson["beats"][0], "zh_hk")["grade"], "小二")
            cantonese = _beat_lines(lesson, "zh_hk")
            self.assertNotIn("嗎", cantonese, name)
            self.assertNotIn("吗", cantonese, name)
            self.assertNotIn("是", cantonese, name)
            self.assertNotIn("这", cantonese, name)
            self.assertNotIn("没有", cantonese, name)
            leaked = sorted({ch for ch in cantonese if ch in LEAK})
            self.assertEqual(leaked, [], f"{name} {cantonese}")
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)
        twelve = load_lesson(P2 / "P2-NUM-12.yaml")
        by_id = {item["id"]: item for item in twelve["beats"]}
        self.assertEqual(by_id["not-equal"]["s2_zh_hk"], "一共係九個。")
        self.assertEqual(by_id["takeaway"]["s3_zh_hk"], "一共係九個。")
        self.assertEqual(
            [(item.get("mode"), item.get("counts"), item.get("groups"), item.get("each")) for item in twelve["beats"] if item.get("scene") == "equal_groups"],
            [("groups", None, 3, 4), ("unequal", [2, 3, 4], None, None), ("rearrange", [2, 3, 4], None, 3)],
        )
        thirteen = load_lesson(P2 / "P2-NUM-13.yaml")
        sentence = [item for item in thirteen["beats"] if item.get("mode") == "sentence"]
        self.assertEqual(labels_for(sentence[0], "en")["times"], [3, 4, 12])
        self.assertEqual(labels_for(sentence[1], "en")["plus"], [3, 4, 7])
        fourteen = load_lesson(P2 / "P2-NUM-14.yaml")
        arrays = [item for item in fourteen["beats"] if item.get("mode") == "array"]
        self.assertEqual([(item["action"], item["rows"], item["cols"]) for item in arrays], [("count", 3, 4), ("turn", 3, 4), ("pair", 2, 5)])
        fifteen = load_lesson(P2 / "P2-NUM-15.yaml")
        facts = [item for item in fifteen["beats"] if item.get("mode") == "facts"]
        self.assertEqual(
            [(item["each"], item["groups"], item["more"]) for item in facts],
            [(2, 4, 1), (5, 3, 1), (10, 4, 1)],
        )
        self.assertEqual(labels_for(facts[2], "en")["next_fact"], [5, 10, 50])

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from mux import caption_safe_top
        from scene_registry import scene_spec

        prepare_fonts()

        def render(row, w, h):
            spec = scene_spec(row, "en")
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 15,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene = _make_scene(spec, [0.45, 0.45, 0.45])
                scene.render(preview=False)
            return scene

        def walk(mob):
            yield mob
            for child in getattr(mob, "submobjects", []):
                yield from walk(child)

        def glyph_text(mob):
            return str(getattr(mob, "text", "") or "")

        def assert_clear(scene, w, h):
            fh = 8.0
            fw = 8.0 * w / h
            safe_px = caption_safe_top(h)
            bottom = fh / 2 - (safe_px / float(h)) * fh + 0.12
            top = fh / 2 - 0.28
            side = 0.4
            unit = h / 8.0
            floor = 46 if w > h else 52
            self.assertGreaterEqual(float(scene.vf_title.height) * unit, floor - 1, scene.vf_mode)
            for mob in scene.mobjects:
                self.assertGreaterEqual(float(mob.get_left()[0]), -fw / 2 + side - 0.08, scene.vf_mode)
                self.assertLessEqual(float(mob.get_right()[0]), fw / 2 - side + 0.08, scene.vf_mode)
                self.assertGreaterEqual(float(mob.get_bottom()[1]), bottom - 0.08, scene.vf_mode)
                self.assertLessEqual(float(mob.get_top()[1]), top + 0.08, scene.vf_mode)
            for line in scene.vf_equations:
                glyphs = list(line)
                digit = next(glyph for glyph in glyphs if glyph_text(glyph).isdigit())
                for glyph in glyphs:
                    token = glyph_text(glyph)
                    if token not in {"×", "=", "+"}:
                        continue
                    ratio = float(glyph.width) / max(float(glyph.height), 1e-6)
                    if token == "=":
                        # '=' stays a short pair of strokes, not a digit-tall bar.
                        self.assertLess(float(glyph.height), float(digit.height) * 0.55, token)
                        self.assertGreater(ratio, 1.3, token)
                    elif token == "×":
                        self.assertLess(float(glyph.height), float(digit.height) * 0.95, token)
                        self.assertGreater(ratio, 0.7, token)
                        self.assertLess(ratio, 1.35, token)
                    else:
                        self.assertGreater(ratio, 0.6, token)
                        self.assertLess(ratio, 1.4, token)

        pictures = [
            beat(mode="groups", groups=3, each=4),
            beat(mode="unequal", counts=[2, 3, 4]),
            beat(mode="rearrange", counts=[2, 3, 4], each=3),
            beat(mode="sentence", action="write", groups=3, each=4),
            beat(mode="sentence", action="contrast", groups=3, each=4),
            beat(mode="array", action="count", rows=3, cols=4),
            beat(mode="array", action="turn", rows=3, cols=4),
            beat(mode="array", action="pair", rows=2, cols=5),
            beat(mode="facts", each=2, groups=4, more=1),
            beat(mode="facts", each=10, groups=4, more=1),
        ]
        for row in pictures:
            drawn = render(row, 1920, 1080)
            assert_clear(drawn, 1920, 1080)
            if row.get("action") == "write":
                sign_gap = float(drawn.vf_product.get_left()[0] - drawn.vf_sign.get_right()[0])
                number_gap = float(drawn.vf_product_num.get_left()[0] - drawn.vf_product.get_right()[0])
                self.assertGreater(sign_gap, number_gap * 2, "the × sign callout needs a clear gap before the product")
        for row in (
            beat(mode="unequal", counts=[2, 3, 4]),
            beat(mode="array", action="turn", rows=3, cols=4),
            beat(mode="facts", each=10, groups=4, more=1),
            beat(mode="sentence", action="contrast", groups=3, each=4),
        ):
            tall = render(row, 1080, 1920)
            assert_clear(tall, 1080, 1920)

        groups = render(beat(mode="groups", groups=3, each=4), 1920, 1080)
        self.assertEqual(len(groups.vf_dots), 12)
        uneven_scene = render(beat(mode="unequal", counts=[2, 3, 4]), 1920, 1080)
        self.assertEqual(len(uneven_scene.vf_dots), 9)
        note_ink = [
            mob for mob in walk(uneven_scene.vf_note)
            if float(getattr(mob, "get_fill_opacity", lambda: 0)() or 0) > 0.4
        ]
        self.assertTrue(note_ink, "the not-equal label should be on screen")
        shifted = render(beat(mode="rearrange", counts=[2, 3, 4], each=3), 1920, 1080)
        self.assertEqual(len(shifted.vf_dots), 9)
        self.assertEqual(len(shifted.vf_targets), 9)
        # The counter that left the tray of 4 now shares a group with the tray of 2.
        self.assertEqual(
            [round(float(dot.get_center()[0]), 2) for dot in shifted.vf_dots],
            [round(float(point[0]), 2) for point in shifted.vf_targets],
        )
        turned = render(beat(mode="array", action="turn", rows=3, cols=4), 1920, 1080)
        self.assertEqual(len(turned.vf_dots), 12)
        self.assertEqual(len(turned.vf_equations), 2)
        self.assertAlmostEqual(float(turned.vf_track.get_center()[0]), float(turned.vf_targets[0][0]), places=2)
        self.assertAlmostEqual(float(turned.vf_ring.get_center()[0]), float(turned.vf_targets[0][0]), places=2)
        tens_scene = render(beat(mode="facts", each=10, groups=4, more=1), 1920, 1080)
        self.assertEqual(len(tens_scene.vf_dots), 50)
        self.assertEqual(len(tens_scene.vf_blocks), 5)
        tokens = []
        for line in tens_scene.vf_equations:
            tokens.append("".join(glyph_text(glyph) for glyph in line))
        self.assertIn("4×10=40", tokens)
        self.assertIn("5×10=50", tokens)

    def test_equal_groups_story_split_and_wider_facts(self):
        """P2-NUM-16 to 19: story unit, fact splits, neighbour trays, and wider arrays."""
        spoken = {
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }

        def beat(**extra):
            row = {"visual": "animated", "scene": "equal_groups"}
            row.update(spoken)
            row.update(extra)
            return row

        self.assertEqual(scene_problems(beat(mode="split", op="+", a=3, b=6, k=2)), [])
        self.assertEqual(scene_problems(beat(mode="split", op="+", a=4, b=6, k=2)), [])
        self.assertEqual(scene_problems(beat(mode="split", op="+", a=6, b=7, k=3)), [])
        self.assertEqual(scene_problems(beat(mode="split", op="+", a=8, b=6, k=4)), [])
        self.assertEqual(scene_problems(beat(mode="split", op="+", a=7, b=6, k=5)), [])
        self.assertEqual(scene_problems(beat(mode="split", op="-", a=9, b=7, k=10)), [])
        self.assertEqual(scene_problems(beat(mode="array", action="turn", rows=4, cols=7)), [])
        self.assertEqual(scene_problems(beat(mode="array", action="turn", rows=3, cols=7)), [])
        self.assertEqual(scene_problems(beat(mode="array", action="parts", rows=7, cols=8, k=5)), [])
        self.assertEqual(scene_problems(beat(mode="facts", action="neighbour", each=4, groups=6, more=1)), [])
        self.assertEqual(scene_problems(beat(mode="facts", each=7, groups=10, more=0)), [])
        self.assertEqual(scene_problems(beat(mode="sentence", action="story", groups=4, each=5)), [])
        self.assertIn(
            "equal_groups mode array stays within 80 counters.",
            scene_problems(beat(mode="array", action="count", rows=10, cols=10)),
        )
        self.assertIn(
            "equal_groups mode facts stays within 10 groups.",
            scene_problems(beat(mode="facts", each=2, groups=10, more=1)),
        )
        self.assertIn(
            "equal_groups mode split with - starts from k groups",
            scene_problems(beat(mode="split", op="-", a=9, b=7, k=9))[0],
        )
        three = equal_groups_plan(beat(mode="split", op="+", a=3, b=6, k=2))
        self.assertEqual(three["sum"], [12, 6, 18])
        self.assertEqual(three["fact"], [3, 6, 18])
        self.assertFalse(three["double"])
        doubled = equal_groups_plan(beat(mode="split", op="+", a=8, b=6, k=4))
        self.assertTrue(doubled["double"])
        self.assertEqual(doubled["sum"], [24, 24, 48])
        self.assertEqual(equal_groups_plan(beat(mode="split", op="+", a=6, b=7, k=3))["sum"], [21, 21, 42])
        self.assertEqual(equal_groups_plan(beat(mode="split", op="+", a=4, b=6, k=2))["sum"], [12, 12, 24])
        seven = equal_groups_plan(beat(mode="split", op="+", a=7, b=6, k=5))
        self.assertEqual(seven["sum"], [30, 12, 42])
        nine = equal_groups_plan(beat(mode="split", op="-", a=9, b=7, k=10))
        self.assertEqual(nine["rows"], 10)
        self.assertEqual(nine["start_fact"], [10, 7, 70])
        self.assertEqual(nine["minus"], [70, 7, 63])
        self.assertEqual(nine["fact"], [9, 7, 63])
        wide = equal_groups_plan(beat(mode="array", action="parts", rows=7, cols=8, k=5))
        self.assertEqual(wide["sum"], [40, 16, 56])
        self.assertEqual(wide["total"], 56)
        self.assertEqual(wide["turned_rows"], 8)
        neighbour = equal_groups_plan(beat(mode="facts", action="neighbour", each=4, groups=6, more=1))
        self.assertEqual(neighbour["fact"], [6, 4, 24])
        self.assertEqual(neighbour["bridge"], [24, 4, 28])
        self.assertEqual(neighbour["next_fact"], [7, 4, 28])
        self.assertNotIn("action", equal_groups_plan(beat(mode="facts", each=2, groups=4, more=1)))
        removed = labels_for(beat(mode="split", op="-", a=9, b=7, k=10), "zh_hk")
        self.assertEqual(removed["title"], "攞走")
        self.assertEqual(removed["remove_label"], "攞走成組")
        self.assertEqual(removed["not_one"], "唔係一個")
        self.assertEqual(labels_for(beat(mode="split", op="-", a=9, b=7, k=10), "en")["title"], "Take away")
        self.assertEqual(labels_for(beat(mode="split", op="-", a=9, b=7, k=10), "zh")["title"], "拿走")
        self.assertEqual(removed["minus_tokens"], ["70", "−", "7", "=", "63"])
        self.assertEqual(labels_for(beat(mode="split", op="+", a=8, b=6, k=4), "zh")["title"], "加倍")
        self.assertEqual(labels_for(beat(mode="facts", action="neighbour", each=4, groups=6, more=1), "en")["add_n"], "Add 4")
        story = beat(
            mode="sentence", action="story", groups=4, each=5,
            left_en="4 bags", left_zh="4袋", left_zh_hk="4袋",
            right_en="5 shells each", right_zh="每袋5个", right_zh_hk="每袋5個",
            unit_en="20 shells", unit_zh="20个贝壳", unit_zh_hk="20個貝殼",
        )
        self.assertEqual(labels_for(story, "en")["groups_label"], "4 bags")
        self.assertEqual(labels_for(story, "zh_hk")["unit_label"], "20個貝殼")
        self.assertEqual(labels_for(story, "en")["times_tokens"], ["4", "×", "5", "=", "20"])
        self.assertEqual(labels_for(story, "en")["swap_tokens"], ["5", "×", "4", "=", "20"])
        self.assertEqual(sorted({ch for ch in _label_text(labels_for(story, "zh_hk")) if ch in LEAK}), [])

        titles = {
            "P2-NUM-16": ("Explain equal-group stories", "解释等量分组情境", "解釋等量分組情境"),
            "P2-NUM-17": ("Build the 3 and 4 facts", "建立3和4的算式", "建立3和4的算式"),
            "P2-NUM-18": ("Double to build 6 and 8 facts", "用加倍建立6和8的算式", "用加倍建立6和8的算式"),
            "P2-NUM-19": ("Use nearby facts for 7 and 9", "用邻近算式建立7和9", "用鄰近算式建立7和9"),
        }
        for name, title in titles.items():
            lesson = load_lesson(P2 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P2 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertEqual(lesson["beats"][0].get("grade"), "P2")
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "是", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)

        sixteen = load_lesson(P2 / "P2-NUM-16.yaml")
        bags = next(item for item in sixteen["beats"] if item["id"] == "bags")
        self.assertEqual(labels_for(bags, "en")["unit_label"], "20 shells")
        self.assertEqual(
            [item["id"] for item in sixteen["beats"] if item.get("scene") == "equal_groups"],
            ["bags", "boundary"],
        )
        self.assertEqual(next(item for item in sixteen["beats"] if item["id"] == "boundary")["counts"], [2, 3, 4])
        seventeen = load_lesson(P2 / "P2-NUM-17.yaml")
        splits = [item for item in seventeen["beats"] if item.get("mode") == "split"]
        self.assertEqual([(item["a"], item["b"], item["k"]) for item in splits], [(3, 6, 2), (4, 6, 2)])
        arrays = [item for item in seventeen["beats"] if item.get("mode") == "array"]
        self.assertEqual([(item["rows"], item["cols"]) for item in arrays], [(4, 7), (3, 7)])
        eighteen = load_lesson(P2 / "P2-NUM-18.yaml")
        self.assertEqual(labels_for(next(item for item in eighteen["beats"] if item["id"] == "one-more-tray"), "en")["bridge"], [24, 4, 28])
        self.assertEqual(
            next(item for item in eighteen["beats"] if item["id"] == "takeaway")["cues"][-1]["values"],
            [7, 4, 28],
        )
        nineteen = load_lesson(P2 / "P2-NUM-19.yaml")
        gone = next(item for item in nineteen["beats"] if item["id"] == "nine-sevens")
        self.assertEqual((gone["op"], gone["a"], gone["b"], gone["k"]), ("-", 9, 7, 10))
        parts = next(item for item in nineteen["beats"] if item["id"] == "seven-eights")
        self.assertEqual(labels_for(parts, "en")["sum"], [40, 16, 56])

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from mux import caption_safe_top
        from scene_registry import scene_spec

        prepare_fonts()

        def render(row, w, h):
            spec = scene_spec(row, "en")
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 15,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene = _make_scene(spec, [0.4, 0.4, 0.4])
                scene.render(preview=False)
            return scene

        def glyph_text(mob):
            return str(getattr(mob, "text", "") or "")

        def walk(mob):
            yield mob
            for child in getattr(mob, "submobjects", []):
                yield from walk(child)

        def assert_clear(scene, w, h):
            fh = 8.0
            fw = 8.0 * w / h
            safe_px = caption_safe_top(h)
            bottom = fh / 2 - (safe_px / float(h)) * fh + 0.12
            top = fh / 2 - 0.28
            side = 0.4
            unit = h / 8.0
            floor = 46 if w > h else 52
            self.assertGreaterEqual(float(scene.vf_title.height) * unit, floor - 1, scene.vf_mode)
            for mob in scene.mobjects:
                self.assertGreaterEqual(float(mob.get_left()[0]), -fw / 2 + side - 0.08, scene.vf_mode)
                self.assertLessEqual(float(mob.get_right()[0]), fw / 2 - side + 0.08, scene.vf_mode)
                self.assertGreaterEqual(float(mob.get_bottom()[1]), bottom - 0.08, scene.vf_mode)
                self.assertLessEqual(float(mob.get_top()[1]), top + 0.08, scene.vf_mode)
            for line in scene.vf_equations:
                glyphs = list(line)
                digit = next(glyph for glyph in glyphs if glyph_text(glyph).isdigit())
                self.assertGreaterEqual(float(digit.height) * unit, floor - 1, scene.vf_mode)
                for glyph in glyphs:
                    token = glyph_text(glyph)
                    if token not in {"×", "=", "+"}:
                        continue
                    ratio = float(glyph.width) / max(float(glyph.height), 1e-6)
                    if token == "=":
                        self.assertLess(float(glyph.height), float(digit.height) * 0.55, token)
                        self.assertGreater(ratio, 1.3, token)
                    elif token == "×":
                        self.assertLess(float(glyph.height), float(digit.height) * 0.95, token)
                        self.assertGreater(ratio, 0.7, token)
                        self.assertLess(ratio, 1.35, token)

        pictures = [
            beat(mode="split", op="+", a=3, b=6, k=2),
            beat(mode="split", op="+", a=8, b=6, k=4),
            beat(mode="split", op="-", a=9, b=7, k=10),
            beat(mode="array", action="turn", rows=4, cols=7),
            beat(mode="array", action="parts", rows=7, cols=8, k=5),
            beat(mode="facts", action="neighbour", each=4, groups=6, more=1),
            beat(mode="sentence", action="story", groups=4, each=5, left_en="4 bags", right_en="5 shells each", unit_en="20 shells"),
        ]
        for row in pictures:
            for w, h in ((1920, 1080), (1080, 1920)):
                assert_clear(render(row, w, h), w, h)

        doubled = render(beat(mode="split", op="+", a=8, b=6, k=4), 1920, 1080)
        self.assertEqual(len(doubled.vf_dots), 48)
        gap = float(doubled.vf_part2.get_left()[0] - doubled.vf_part1.get_right()[0])
        self.assertGreater(gap, float(doubled.vf_part1.width), "part totals need a gap")
        removed_scene = render(beat(mode="split", op="-", a=9, b=7, k=10), 1080, 1920)
        self.assertEqual(len(removed_scene.vf_dots), 70)
        cross_ink = [
            mob for mob in walk(removed_scene.vf_cross)
            if float(getattr(mob, "get_stroke_opacity", lambda: 0)() or 0) > 0.4
        ]
        self.assertTrue(cross_ink, "the removed group keeps a cross")
        tokens = ["".join(glyph_text(glyph) for glyph in line) for line in removed_scene.vf_equations]
        self.assertIn("10×7=70", tokens)
        self.assertIn("70−7=63", tokens)
        self.assertIn("9×7=63", tokens)
        wide_scene = render(beat(mode="array", action="parts", rows=7, cols=8, k=5), 1920, 1080)
        self.assertEqual(len(wide_scene.vf_dots), 56)
        self.assertEqual(len(wide_scene.vf_targets), 56)
        fours = render(beat(mode="array", action="turn", rows=4, cols=7), 1920, 1080)
        self.assertEqual(len(fours.vf_dots), 28)
        trays = render(beat(mode="facts", action="neighbour", each=4, groups=6, more=1), 1920, 1080)
        self.assertEqual(len(trays.vf_dots), 28)
        self.assertEqual(len(trays.vf_blocks), 7)
        told = render(beat(mode="sentence", action="story", groups=4, each=5), 1920, 1080)
        self.assertEqual(len(told.vf_dots), 20)

    def test_equal_groups_one_zero_and_table(self):
        """P2-NUM-20 to 23: one group, empty trays, no trays, and a short table.

        The official 2–10 pictures from P2-NUM-12 to 19 still validate.
        """
        spoken = {
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }

        def beat(**extra):
            row = {"visual": "animated", "scene": "equal_groups"}
            row.update(spoken)
            row.update(extra)
            return row

        pictures = [
            beat(mode="array", action="fact", rows=1, cols=7),
            beat(mode="array", action="turn", rows=1, cols=7),
            beat(mode="array", action="count", rows=1, cols=7),
            beat(mode="groups", groups=1, each=7),
            beat(mode="groups", groups=7, each=1),
            beat(mode="facts", each=1, groups=7, more=0),
            beat(mode="facts", each=7, groups=1, more=0),
            beat(mode="zero", groups=4, each=0),
            beat(mode="zero", groups=0, each=4),
            beat(mode="zero", groups=0, each=0),
            beat(mode="zero", action="contrast", groups=6, each=0),
            beat(mode="table", action="track", methods=True, cells=[[6, 7, 42], [7, 6, 42], [7, 7, "42+7"]]),
            beat(mode="table", action="blank", cells=[[2, 5], [5, 2], [10, 10]]),
            beat(mode="table", action="pairs", cells=[[0, 10], [1, 10], [9, 7], [10, 10]]),
            beat(mode="sentence", action="contrast", groups=6, each=1),
            beat(mode="array", action="story", rows=7, cols=8, left_en="7 boxes", right_en="8 pencils each", unit_en="56 pencils"),
        ]
        for row in pictures:
            self.assertEqual(scene_problems(row), [], row)

        one = equal_groups_plan(beat(mode="array", action="turn", rows=1, cols=7))
        self.assertEqual(one["total"], 7)
        self.assertEqual(one["turned_rows"], 7)
        self.assertEqual(one["turned_cols"], 1)
        self.assertEqual(equal_groups_plan(beat(mode="zero", groups=4, each=0))["times"], [4, 0, 0])
        self.assertEqual(equal_groups_plan(beat(mode="zero", groups=0, each=4))["times"], [0, 4, 0])
        self.assertEqual(equal_groups_plan(beat(mode="zero", groups=0, each=0))["times"], [0, 0, 0])
        self.assertEqual(equal_groups_plan(beat(mode="zero", action="contrast", groups=6, each=0))["plus"], [6, 0, 6])
        track = equal_groups_plan(beat(mode="table", action="track", cells=[[6, 7, 42], [7, 6, 42], [7, 7, "42+7"]]))
        self.assertEqual(track["cells"][2]["product"], ["=", "42", "+", "7"])
        story = equal_groups_plan(beat(mode="array", action="story", rows=7, cols=8))
        self.assertEqual(story["total"], 56)
        fact = labels_for(beat(mode="array", action="fact", rows=1, cols=7), "en")
        self.assertEqual(fact["rows_label"], "1 row")
        self.assertEqual(fact["times_tokens"], ["1", "×", "7", "=", "7"])
        self.assertNotIn("swap_tokens", fact)
        self.assertEqual(labels_for(beat(mode="array", action="fact", rows=1, cols=7), "zh")["rows_label"], "1行")
        self.assertEqual(labels_for(beat(mode="zero", groups=4, each=0), "en")["empty"], "Empty")
        self.assertEqual(labels_for(beat(mode="zero", groups=0, each=4), "en")["none"], "No trays taken")
        self.assertEqual(labels_for(beat(mode="zero", groups=0, each=4), "zh")["none"], "没有取盘")
        self.assertEqual(labels_for(beat(mode="zero", groups=0, each=4), "zh_hk")["none"], "沒有取盤")
        self.assertEqual(labels_for(beat(mode="zero", groups=4, each=0), "zh_hk")["empty"], "空")
        self.assertEqual(labels_for(beat(mode="zero", action="contrast", groups=6, each=0), "zh_hk")["title"], "唔係加零")
        self.assertEqual(labels_for(beat(mode="array", action="story", rows=7, cols=8), "en")["times_tokens"], ["7", "×", "8", "=", "56"])
        self.assertEqual(labels_for(beat(mode="array", action="story", rows=7, cols=8), "en")["swap_tokens"], ["8", "×", "7", "=", "56"])
        self.assertEqual(sorted({ch for ch in _label_text(labels_for(beat(mode="zero", groups=0, each=4), "zh_hk")) if ch in LEAK}), [])

        older = {
            "P2-NUM-12": ("Look for equal groups", "找出等量的组", "找出等量的組"),
            "P2-NUM-13": ("From repeated addition to ×", "从连加到乘法", "從連加到乘法"),
            "P2-NUM-14": ("Turn rows and columns", "转动行与列", "轉動行與列"),
            "P2-NUM-15": ("Build facts with 2, 5 and 10", "用2、5和10建立乘法算式", "用2、5和10建立乘法算式"),
            "P2-NUM-16": ("Explain equal-group stories", "解释等量分组情境", "解釋等量分組情境"),
            "P2-NUM-17": ("Build the 3 and 4 facts", "建立3和4的算式", "建立3和4的算式"),
            "P2-NUM-18": ("Double to build 6 and 8 facts", "用加倍建立6和8的算式", "用加倍建立6和8的算式"),
            "P2-NUM-19": ("Use nearby facts for 7 and 9", "用邻近算式建立7和9", "用鄰近算式建立7和9"),
        }
        fresh = {
            "P2-NUM-20": ("Build the 2–10 table in sessions", "分节建立2至10乘法表", "分節建立2至10乘法表"),
            "P2-NUM-21": ("One group and one in each", "一组与每组一个", "一組與每組一個"),
            "P2-NUM-22": ("Empty groups and no groups", "空组与没有组", "空組與沒有組"),
            "P2-NUM-23": ("Choose, explain and revisit facts", "选方法、解释及重温", "選方法、解釋及重溫"),
        }
        for name, title in {**older, **fresh}.items():
            lesson = load_lesson(P2 / f"{name}.yaml")
            self.assertEqual(validate(lesson, glyphs=False, source=P2 / f"{name}.yaml"), [], name)
            self.assertEqual((lesson["title_en"], lesson["title_zh"], lesson["title_zh_hk"]), title, name)
            self.assertEqual(lesson["clock"], "own")
            self.assertEqual(lesson["beats"][0].get("grade"), "P2")
            cantonese = _beat_lines(lesson, "zh_hk")
            for banned in ("嗎", "吗", "是", "这", "没有"):
                self.assertNotIn(banned, cantonese, name)
            self.assertEqual(sorted({ch for ch in cantonese if ch in LEAK}), [], name)
            for item in lesson["beats"]:
                if item.get("visual") != "animated":
                    continue
                traditional = _label_text(labels_for(item, "zh_hk"))
                self.assertEqual(sorted({ch for ch in traditional if ch in LEAK}), [], traditional)

        twenty = load_lesson(P2 / "P2-NUM-20.yaml")
        methods = next(item for item in twenty["beats"] if item["id"] == "methods")
        self.assertEqual(labels_for(methods, "en")["cells"][2]["product"], ["=", "42", "+", "7"])
        self.assertEqual(labels_for(methods, "en")["title"], "Known facts")
        self.assertEqual(labels_for(methods, "zh")["title"], "已知算式")
        self.assertEqual(labels_for(methods, "zh_hk")["title"], "已知算式")
        blank = next(item for item in twenty["beats"] if item["id"] == "blank-row")
        self.assertEqual(labels_for(blank, "en")["title"], "Blank products")
        twenty_one = load_lesson(P2 / "P2-NUM-21.yaml")
        self.assertEqual(
            [(item["rows"], item["cols"], item["action"]) for item in twenty_one["beats"] if item.get("mode") == "array"],
            [(1, 7, "fact"), (1, 7, "turn")],
        )
        keeps = next(item for item in twenty_one["beats"] if item["id"] == "keeps")
        self.assertEqual(labels_for(keeps, "en")["not_this"], "Not this")
        self.assertEqual(labels_for(keeps, "zh")["not_this"], "不是相加")
        self.assertEqual(labels_for(keeps, "zh_hk")["not_this"], "唔係相加")
        recap = next(item for item in twenty_one["beats"] if item["id"] == "takeaway")
        self.assertEqual([cue["values"] for cue in recap["cues"]], [[1, 7, 7], [7, 1, 7], [6, 1, 6]])
        self.assertFalse(str(recap.get("s4_en") or "").strip())
        twenty_two = load_lesson(P2 / "P2-NUM-22.yaml")
        zeros = [item for item in twenty_two["beats"] if item.get("mode") == "zero"]
        self.assertEqual([(item["groups"], item["each"]) for item in zeros], [(4, 0), (0, 4)])
        self.assertIn("一共", _beat_lines(twenty_two, "zh_hk"))
        self.assertEqual(
            next(item for item in twenty_two["beats"] if item["id"] == "takeaway")["cues"][-1]["values"],
            [6, 0, 0],
        )
        twenty_three = load_lesson(P2 / "P2-NUM-23.yaml")
        pencils = next(item for item in twenty_three["beats"] if item["id"] == "pencils")
        self.assertEqual(labels_for(pencils, "zh_hk")["unit_label"], "56枝鉛筆")
        self.assertEqual(labels_for(pencils, "en")["times_tokens"], ["7", "×", "8", "=", "56"])
        parts = next(item for item in twenty_three["beats"] if item["id"] == "small-parts")
        self.assertEqual(labels_for(parts, "en")["title"], "A small part")
        self.assertEqual(labels_for(parts, "zh")["title"], "一小部分")
        self.assertEqual(labels_for(parts, "zh_hk")["title"], "一小部分")

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import RoundedRectangle, tempconfig

        from anim import _make_scene, prepare_fonts
        from mux import caption_safe_top
        from scene_registry import scene_spec

        prepare_fonts()

        def render(row, w, h):
            spec = scene_spec(row, "en")
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 15,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene = _make_scene(spec, [0.4, 0.4, 0.4])
                scene.render(preview=False)
            return scene

        def glyph_text(mob):
            return str(getattr(mob, "text", "") or "")

        def walk(mob):
            yield mob
            for child in getattr(mob, "submobjects", []):
                yield from walk(child)

        def assert_clear(scene, w, h):
            fh = 8.0
            fw = 8.0 * w / h
            safe_px = caption_safe_top(h)
            bottom = fh / 2 - (safe_px / float(h)) * fh + 0.12
            top = fh / 2 - 0.28
            side = 0.4
            unit = h / 8.0
            floor = 46 if w > h else 52
            self.assertGreaterEqual(float(scene.vf_title.height) * unit, floor - 1, scene.vf_mode)
            for mob in scene.mobjects:
                self.assertGreaterEqual(float(mob.get_left()[0]), -fw / 2 + side - 0.08, scene.vf_mode)
                self.assertLessEqual(float(mob.get_right()[0]), fw / 2 - side + 0.08, scene.vf_mode)
                self.assertGreaterEqual(float(mob.get_bottom()[1]), bottom - 0.08, scene.vf_mode)
                self.assertLessEqual(float(mob.get_top()[1]), top + 0.08, scene.vf_mode)
            for line in scene.vf_equations:
                glyphs = list(line)
                digit = next(glyph for glyph in glyphs if glyph_text(glyph).isdigit())
                self.assertGreaterEqual(float(digit.height) * unit, floor - 1, scene.vf_mode)
                for glyph in glyphs:
                    token = glyph_text(glyph)
                    if token not in {"×", "=", "+"}:
                        continue
                    ratio = float(glyph.width) / max(float(glyph.height), 1e-6)
                    if token == "=":
                        self.assertLess(float(glyph.height), float(digit.height) * 0.55, token)
                        self.assertGreater(ratio, 1.3, token)
                    elif token == "×":
                        self.assertLess(float(glyph.height), float(digit.height) * 0.95, token)
                        self.assertGreater(ratio, 0.7, token)
                        self.assertLess(ratio, 1.35, token)

        frames = {
            "turn": ((1920, 1080), (1080, 1920)),
            "fact": ((1080, 1920),),
            "one": ((1080, 1920),),
            "seven": ((1080, 1920),),
            "empty": ((1920, 1080), (1080, 1920)),
            "none": ((1920, 1080), (1080, 1920)),
            "double": ((1080, 1920),),
            "contrast": ((1080, 1920),),
            "table": ((1080, 1920),),
            "story": ((1080, 1920),),
            "keeps": ((1920, 1080), (1080, 1920)),
        }
        rows = {
            "turn": beat(mode="array", action="turn", rows=1, cols=7),
            "fact": beat(mode="array", action="fact", rows=1, cols=7),
            "one": beat(mode="groups", groups=1, each=7),
            "seven": beat(mode="groups", groups=7, each=1),
            "empty": beat(mode="zero", groups=4, each=0),
            "none": beat(mode="zero", groups=0, each=4),
            "double": beat(mode="zero", groups=0, each=0),
            "contrast": beat(mode="zero", action="contrast", groups=6, each=0),
            "table": beat(mode="table", action="track", methods=True, cells=[[6, 7, 42], [7, 6, 42], [7, 7, "42+7"]]),
            "story": beat(mode="array", action="story", rows=7, cols=8, left_en="7 boxes", right_en="8 pencils each", unit_en="56 pencils"),
            "keeps": beat(mode="sentence", action="contrast", groups=6, each=1),
        }
        rendered = {}
        for name, row in rows.items():
            for w, h in frames[name]:
                scene = render(row, w, h)
                assert_clear(scene, w, h)
                rendered[(name, w, h)] = scene

        empty = rendered[("empty", 1080, 1920)]
        self.assertEqual(empty.vf_trays, 4)
        self.assertEqual(empty.vf_dots, [])
        self.assertGreaterEqual(int(empty.vf_empty.z_index), int(empty.vf_picture[0][0].z_index))
        self.assertGreaterEqual(float(empty.vf_empty.height) * (1920 / 8.0), 40)
        none = rendered[("none", 1080, 1920)]
        self.assertEqual(none.vf_trays, 0)
        # Manim drops the space glyphs from Text.text. The words stay in order.
        self.assertEqual(glyph_text(none.vf_none), "Notraystaken")
        trays = [mob for mob in walk(none) if isinstance(mob, RoundedRectangle)]
        self.assertEqual(trays, [])
        contrast = rendered[("contrast", 1080, 1920)]
        tokens = ["".join(glyph_text(glyph) for glyph in line) for line in contrast.vf_equations]
        self.assertIn("6×0=0", tokens)
        self.assertIn("6+0=6", tokens)
        for w, h in ((1920, 1080), (1080, 1920)):
            kept = rendered[("keeps", w, h)]
            self.assertLess(float(kept.vf_note.get_top()[1]), float(kept.vf_plus.get_bottom()[1]) - 0.04)
            self.assertLess(float(kept.vf_same_label.get_top()[1]), float(kept.vf_swap_line.get_bottom()[1]) - 0.04)
        self.assertEqual(rendered[("one", 1080, 1920)].vf_mode, "groups")
        self.assertEqual(len(rendered[("turn", 1080, 1920)].vf_dots), 7)

    def test_three_digit_blocks_stay_in_frame(self):
        """Hundred rows, place value, a symbol, and large trays stay inside both frames."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from scene_registry import scene_spec

        prepare_fonts()

        def spoken(**extra):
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

        def render(beat, w, h, lang="en"):
            spec = scene_spec(beat, lang)
            n = step_count(beat)
            scene = _make_scene(spec, [0.3] * n)
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 15,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene.render(preview=False)
            return scene

        def inside(scene, w, h):
            fw = 8.0 * w / h
            fh = 8.0
            for mob in scene.mobjects:
                self.assertGreaterEqual(float(mob.get_left()[0]), -fw / 2 - 0.2, mob)
                self.assertLessEqual(float(mob.get_right()[0]), fw / 2 + 0.2, mob)
                self.assertGreaterEqual(float(mob.get_bottom()[1]), -fh / 2 - 0.2, mob)
                self.assertLessEqual(float(mob.get_top()[1]), fh / 2 + 0.2, mob)

        samples = [
            spoken(scene="number_blocks", mode="tens", count=100, rows=True),
            spoken(scene="number_blocks", mode="tens", count=243),
            spoken(scene="number_blocks", mode="tens", count=304),
            spoken(scene="number_blocks", mode="compare", a=305, b=350, symbol=True),
            spoken(scene="number_blocks", mode="compare", a=628, b=628, symbol=True),
            spoken(scene="number_blocks", mode="hop", start=198, end=201),
            spoken(scene="number_blocks", mode="groups", a=20, n=6),
            spoken(
                scene="lesson_hook", motif="ten_frame", grade="P2",
                title_en="Build a hundred", title_zh="建立一百的概念", title_zh_hk="建立一百的概念",
                s1_en="How many?", s1_zh="多少？", s1_zh_hk="幾多呀？",
            ),
        ]
        for w, h in ((1920, 1080), (1080, 1920)):
            hundred = render(samples[0], w, h)
            inside(hundred, w, h)
            self.assertEqual(len(hundred.vf_rows), 10)
            self.assertEqual(len(hundred.vf_rows[0]), 10)
            placed = render(samples[2], w, h)
            inside(placed, w, h)
            self.assertEqual(len(placed.vf_picture.vf_flats), 3)
            self.assertTrue(placed.vf_picture.vf_zero)
            self.assertGreaterEqual(float(placed.vf_number.height) * (h / 8.0), 36)
            signed = render(samples[3], w, h)
            inside(signed, w, h)
            self.assertIsNotNone(signed.vf_sign)
            self.assertGreater(float(signed.vf_sign.get_fill_opacity()), 0.9)
        trays = render(samples[6], 1080, 1920)
        inside(trays, 1080, 1920)
        self.assertEqual(len(trays.vf_tags), 6)
        hook = render(samples[7], 1920, 1080, lang="zh")
        self.assertEqual(hook.vf_grade, "小二")
        kept = render(
            spoken(scene="lesson_hook", motif="ten_frame", title_en="Tens", title_zh="十", title_zh_hk="十",
                   s1_en="How many?", s1_zh="多少？", s1_zh_hk="幾多呀？"),
            1920, 1080, lang="zh",
        )
        self.assertEqual(kept.vf_grade, "小一")

    def test_four_digit_blocks_stay_in_frame(self):
        """Thousand exchange, four places, wide hops, and large trays stay readable."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from scene_registry import scene_spec

        prepare_fonts()

        def spoken(**extra):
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

        def render(beat, w, h, lang="en"):
            spec = scene_spec(beat, lang)
            scene = _make_scene(spec, [0.3] * step_count(beat))
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 15,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene.render(preview=False)
            return scene

        def inside(scene, w, h, label):
            fw = 8.0 * w / h
            fh = 8.0
            unit = h / 8.0
            floor = 46 if w > h else 52
            for mob in scene.mobjects:
                self.assertGreaterEqual(float(mob.get_left()[0]), -fw / 2 - 0.05, label)
                self.assertLessEqual(float(mob.get_right()[0]), fw / 2 + 0.05, label)
                self.assertGreaterEqual(float(mob.get_bottom()[1]), -fh / 2 - 0.05, label)
                self.assertLessEqual(float(mob.get_top()[1]), fh / 2 + 0.05, label)
            if getattr(scene, "vf_title", None) is not None:
                self.assertGreaterEqual(float(scene.vf_title.height) * unit, floor - 1, label)
            if getattr(scene, "vf_number", None) is not None:
                self.assertGreaterEqual(float(scene.vf_number.height) * unit, floor - 1, label)

        samples = [
            ("exchange", spoken(scene="number_blocks", mode="tens", count=1000, exchange=True)),
            ("2034", spoken(scene="number_blocks", mode="tens", count=2034, focus="thousands")),
            ("3204", spoken(scene="number_blocks", mode="tens", count=3204, focus="hundreds")),
            ("2040", spoken(scene="number_blocks", mode="tens", count=2040, also=3006)),
            ("1008", spoken(scene="number_blocks", mode="numeral", n=1008)),
            ("9999", spoken(scene="number_blocks", mode="numeral", n=9000, also=9999)),
            ("ones", spoken(scene="number_blocks", mode="hop", start=998, end=1001)),
            ("hundreds", spoken(scene="number_blocks", mode="hop", start=1240, end=540, step=100)),
            ("250", spoken(scene="number_blocks", mode="groups", a=250, n=3)),
            ("500", spoken(scene="number_blocks", mode="groups", a=500, n=6)),
            ("1000", spoken(scene="number_blocks", mode="groups", a=1000, n=3)),
            ("gt", spoken(scene="number_blocks", mode="compare", a=1000, b=999, symbol=True)),
            ("lt", spoken(scene="number_blocks", mode="compare", a=4072, b=4090, symbol=True)),
            ("order", spoken(scene="number_blocks", mode="order", a=2040, b=2400, n=4002)),
            ("zero", spoken(scene="pair_counters", n=0)),
        ]
        for w, h in ((1920, 1080), (1080, 1920)):
            for name, beat in samples:
                scene = render(beat, w, h)
                inside(scene, w, h, f"{name} {w}x{h}")
                if name == "exchange":
                    self.assertEqual(getattr(scene.vf_sign, "text", "").replace(" ", ""), "=")
                if name == "3204":
                    self.assertIsNotNone(scene.vf_focus)
                    self.assertGreater(float(scene.vf_focus.get_stroke_opacity()), 0.9)
                if name == "500":
                    self.assertEqual(len(scene.vf_tags), 6)
                if name == "lt":
                    self.assertEqual(len(scene.vf_place_rings), 2)
                    self.assertEqual(getattr(scene.vf_sign, "text", "").replace(" ", ""), "<")
                if name == "gt":
                    self.assertEqual(getattr(scene.vf_sign, "text", "").replace(" ", ""), ">")

        def texts_under(mob, found):
            written = getattr(mob, "text", None)
            if written:
                found.append(str(written))
            for sub in getattr(mob, "submobjects", []) or []:
                texts_under(sub, found)

        def labelled_thousand(mob):
            if getattr(mob, "vf_labelled_thousand", False):
                return mob
            children = list(getattr(mob, "mobjects", []) or []) + list(getattr(mob, "submobjects", []) or [])
            for sub in children:
                found = labelled_thousand(sub)
                if found is not None:
                    return found
            return None

        # Chinese tens headings stay at the label floor, so 十 is not a plus.
        cjk_beats = [
            ("2034", samples[1][1]),
            ("3204", samples[2][1]),
            ("2040", samples[3][1]),
            ("lt", samples[12][1]),
            ("gt", samples[11][1]),
        ]
        for lang in ("zh", "zh_hk"):
            for w, h in ((1920, 1080), (1080, 1920)):
                unit = h / 8.0
                floor = 46 if w > h else 52
                for name, beat in cjk_beats:
                    scene = render(beat, w, h, lang)
                    inside(scene, w, h, f"{name} {lang} {w}x{h}")
                    tens = [
                        head for head in (getattr(scene, "vf_place_heads", []) or [])
                        if getattr(head, "text", "") == "十位"
                    ]
                    self.assertTrue(tens, f"{name} {lang} {w}x{h}")
                    for head in tens:
                        self.assertGreaterEqual(
                            float(head.height) * unit, floor - 1, f"{name} {lang} {w}x{h}",
                        )

        takeaway = spoken(
            scene="lesson_takeaway",
            motif="ten_frame",
            title_en="Ten hundreds",
            title_zh="十个百",
            title_zh_hk="十個百",
            cues=[
                {"kind": "tens", "count": 1000},
                {"kind": "tiles", "values": [200]},
                {"kind": "tens", "count": 2034},
            ],
            s1_en="Ten hundreds make one thousand.",
            s2_en="It means 200.",
            s3_en="In 2034, the 2 means 2000.",
            s1_zh="十个百是一千。",
            s2_zh="它表示200。",
            s3_zh="2034的2是2000。",
            s1_zh_hk="十個百係一千。",
            s2_zh_hk="佢表示200。",
            s3_zh_hk="2034嘅2係2000。",
        )
        for w, h in ((1920, 1080), (1080, 1920)):
            scene = render(takeaway, w, h, "zh")
            inside(scene, w, h, f"takeaway {w}x{h}")
            cue = labelled_thousand(scene)
            self.assertIsNotNone(cue, f"takeaway {w}x{h}")
            written = []
            texts_under(cue, written)
            self.assertIn("1000", written, f"takeaway {w}x{h}")
            self.assertNotIn("0", written, f"takeaway {w}x{h}")
            tile = []
            for mob in scene.mobjects:
                texts_under(mob, tile)
            self.assertIn("200", tile)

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

    def test_estimate_group_renders_the_pile_and_keeps_the_number_large(self):
        """The ten leaves the pile, and 23 stays at the shared label floor."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def spec(part):
            return {
                "scene": "estimate_group",
                "lang": "en",
                "part": part,
                "labels": {
                    "title": "About how many?",
                    "count": 23,
                    "tens": 2,
                    "ones": 3,
                    "guess": 20,
                    "part": part,
                },
            }

        def inside(dot, frame):
            x, y = float(dot.get_center()[0]), float(dot.get_center()[1])
            return (
                float(frame.get_left()[0]) - 0.05 <= x <= float(frame.get_right()[0]) + 0.05
                and float(frame.get_bottom()[1]) - 0.05 <= y <= float(frame.get_top()[1]) + 0.05
            )

        with tempconfig({
            "pixel_width": 1920,
            "pixel_height": 1080,
            "frame_width": 8.0 * 16 / 9,
            "frame_height": 8.0,
            "frame_rate": 15,
            "disable_caching": True,
            "preview": False,
        }):
            pile = _make_scene(spec("pile"), [0.6], [[]])
            pile.render(preview=False)
            unit = 1080 / 8.0
            self.assertGreaterEqual(float(pile.vf_title.height) * unit, 47)
            self.assertGreaterEqual(float(pile.vf_title.get_fill_opacity()), 0.9)
            self.assertLess(float(pile.vf_frame.get_fill_opacity()), 0.05)
            ten = _make_scene(spec("ten"), [1.0], [[]])
            ten.render(preview=False)
            filled = [dot for dot in ten.vf_dots if inside(dot, ten.vf_frame)]
            self.assertEqual(len(filled), 10)
            for dot in ten.vf_dots:
                if dot in filled:
                    continue
                self.assertGreater(
                    float(dot.get_center()[0]),
                    float(ten.vf_frame.get_right()[0]) + 0.15,
                )
            count = _make_scene(spec("count"), [2.4], [[]])
            count.render(preview=False)
            self.assertGreaterEqual(float(count.vf_answer.height) * unit, 47)
            self.assertGreaterEqual(float(count.vf_answer.get_fill_opacity()), 0.9)
            self.assertEqual(len([dot for dot in count.vf_dots if inside(dot, count.vf_frame)]), 10)
            self.assertEqual(len([dot for dot in count.vf_dots if inside(dot, count.vf_frame2)]), 10)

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

    def test_reference_estimate_draws_trays_inside_both_frames(self):
        """A reference tray, the recorded estimate, and the group count stay readable."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from scene_registry import scene_spec

        prepare_fonts()

        def beat(**extra):
            row = {
                "visual": "animated",
                "scene": "estimate_group",
                "reference": 50,
                "count": 138,
                "times": 3,
                "part": "ref",
                "s1_en": "Count this group.",
                "s2_en": "We find 50.",
                "s3_en": "This 50 is our reference.",
                "s1_zh": "先数这一组。",
                "s2_zh": "数出来是50。",
                "s3_zh": "这个50，拿来做参考。",
                "s1_zh_hk": "先數呢一組。",
                "s2_zh_hk": "數出嚟係50。",
                "s3_zh_hk": "呢個50，用嚟做參考。",
            }
            row.update(extra)
            return row

        def render(row, w, h):
            spec = scene_spec(row, "en")
            scene = _make_scene(spec, [0.35, 0.35, 0.35])
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 8,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene.render(preview=False)
            return scene

        def inside(scene, w, h):
            fw = 8.0 * w / h
            fh = 8.0
            for mob in scene.mobjects:
                self.assertGreaterEqual(float(mob.get_left()[0]), -fw / 2 - 0.05, mob)
                self.assertLessEqual(float(mob.get_right()[0]), fw / 2 + 0.05, mob)
                self.assertGreaterEqual(float(mob.get_bottom()[1]), -fh / 2 - 0.05, mob)
                self.assertLessEqual(float(mob.get_top()[1]), fh / 2 + 0.05, mob)

        for w, h in ((1920, 1080), (1080, 1920)):
            ref = render(beat(), w, h)
            inside(ref, w, h)
            unit = h / 8.0
            self.assertEqual(ref.vf_ref_tray.vf_filled, 50)
            self.assertGreaterEqual(float(ref.vf_answer.height) * unit, 47)
            self.assertGreaterEqual(float(ref.vf_ring.get_stroke_opacity()), 0.9)
            compared = render(beat(part="compare"), w, h)
            inside(compared, w, h)
            self.assertEqual(len(compared.vf_trays), 3)
            self.assertGreaterEqual(float(compared.vf_guess.height) * unit, 47)
            self.assertGreaterEqual(float(compared.vf_guess.get_fill_opacity()), 0.9)
            checked = render(beat(part="check", spread=True), w, h)
            inside(checked, w, h)
            self.assertEqual([tag.text for tag in checked.vf_tags], ["50", "100", "138"])
            self.assertEqual(checked.vf_trays[-1].vf_filled, 38)
            self.assertGreaterEqual(float(checked.vf_answer.height) * unit, 47)
            self.assertGreaterEqual(float(checked.vf_ring.get_stroke_opacity()), 0.9)
        hundred = render(beat(
            part="check", reference=100, count=275,
            s1_en="Reference 100.", s2_en="100, 200, 275.", s3_en="275.",
        ), 1080, 1920)
        inside(hundred, 1080, 1920)
        self.assertEqual(hundred.vf_ref_tray.vf_filled, 100)
        self.assertEqual([tag.text for tag in hundred.vf_tags], ["100", "200", "275"])
        self.assertEqual(hundred.vf_trays[-1].vf_filled, 75)

    def test_groups_takeaway_picture_draws_each_counter(self):
        """A groups cue draws one counter per place, and skips when Manim is missing."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()
        with tempconfig({"pixel_width": 1920, "pixel_height": 1080, "frame_width": 8 * 16 / 9, "frame_height": 8}):
            scene = _make_scene(
                {"scene": "lesson_takeaway", "lang": "en", "labels": {"title": "Groups", "lines": ["a"]}},
                [0.4],
            )
            group = scene._line_cue(("groups", 5, 4, 0), "Latin Modern Roman", "Noto Sans CJK SC")
        circles = [mob for mob in group.get_family() if mob.__class__.__name__ == "Circle"]
        self.assertEqual(len(circles), 20)

    def test_takeaway_blocks_share_a_scale_and_comparisons_stay_apart(self):
        """Rods keep one size, a comparison's blocks match the number, and the ring clears both digits."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import Text, tempconfig

        from anim import _scene_types, cjk_family, latin_family, prepare_fonts

        prepare_fonts()
        cls = _scene_types()["lesson_takeaway"]

        def content_edges(card):
            mobs = [card.vf_number, card.vf_bundles]
            return (
                min(mob.get_left()[0] for mob in mobs),
                max(mob.get_right()[0] for mob in mobs),
                min(mob.get_bottom()[1] for mob in mobs),
                max(mob.get_top()[1] for mob in mobs),
            )

        def lay_out(pictures, w, h):
            lines = ["Line one.", "Line two.", "Line three.", "Line four."]
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 8,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene = cls()
                scene.vf_fonts = (latin_family(), cjk_family("en"))
                latin, cjk = scene.vf_fonts
                title = Text("Tens and ones", font=latin, font_size=48)
                cues = [scene._line_cue(picture, latin, cjk) for picture in pictures]
                scene._layout_takeaway(title, cues, lines, latin, cjk, fit_heading=True)
            return cues

        tens = lay_out([("tens", 2, 4), ("tens", 4, 0), ("tens", 0, 4), ("tens", 10, 0)], 1920, 1080)
        rod_h = [cue.vf_rods[0].height for cue in tens if cue.vf_rods]
        self.assertEqual(len(rod_h), 3)
        self.assertLess(max(rod_h) - min(rod_h), 1e-6)
        self.assertLess(tens[2].vf_cubes[0].height, rod_h[0] * 0.45)
        self.assertEqual((len(tens[0].vf_rods), len(tens[0].vf_cubes)), (2, 4))
        self.assertEqual(len(tens[1].vf_rods), 4)
        self.assertEqual(len(tens[2].vf_cubes), 4)
        self.assertEqual((len(tens[3].vf_rods), len(tens[3].vf_cubes)), (10, 0))
        self.assertLess(abs(tens[3].vf_rods[0].height - rod_h[0]), 1e-6)
        ten_ys = {round(float(rod.get_center()[1]), 3) for rod in tens[3].vf_rods}
        self.assertEqual(len(ten_ys), 2)
        six = lay_out([("tens", 6, 4), ("tens", 5, 2), ("tens", 2, 4), ("tens", 6, 4)], 1080, 1920)
        six_ys = {round(float(rod.get_center()[1]), 3) for rod in six[0].vf_rods}
        self.assertEqual(len(six_ys), 1)
        self.assertEqual(len(six[0].vf_cubes), 4)
        self.assertTrue(all(float(cube.get_center()[1]) < min(six_ys) for cube in six[0].vf_cubes))

        compared = [
            ("compare", 24, 42, 42),
            ("tens_mark", 24, 42),
            ("compare", 47, 43, 47),
            ("compare", 100, 99, 100),
        ]
        self.assertEqual(takeaway_cue_picture({"kind": "tens_mark", "a": 24, "b": 42}), ("tens_mark", 24, 42))
        for w, h in ((1920, 1080), (1080, 1920)):
            cues = lay_out(compared, w, h)
            for cue, picture in zip(cues, compared):
                left, right = cue.vf_compare_cards
                for card, number in ((left, picture[1]), (right, picture[2])):
                    self.assertEqual(len(card.vf_rods) * 10 + len(card.vf_cubes), number)
                _l0, r0, _b0, _t0 = content_edges(left)
                l1, _r1, _b1, _t1 = content_edges(right)
                self.assertLess(r0, l1)
                gap_px = (l1 - r0) / 8.0 * h
                self.assertGreaterEqual(gap_px, 40.0 * h / 1080.0 - 0.5)
                for card in (left, right):
                    ring = card.vf_highlight
                    if picture[0] == "compare":
                        if card.vf_value != picture[3]:
                            self.assertIsNone(ring)
                            continue
                        self.assertIsNotNone(ring)
                        cl, cr, cb, ct = content_edges(card)
                        self.assertLess(ring.get_left()[0], cl)
                        self.assertGreater(ring.get_right()[0], cr)
                        self.assertGreater(ring.get_top()[1], ct)
                        self.assertLess(ring.get_bottom()[1], cb)
                    else:
                        self.assertIsNotNone(ring)
                        for rod in card.vf_rods:
                            self.assertLessEqual(ring.get_left()[0], rod.get_left()[0] + 1e-6)
                            self.assertGreaterEqual(ring.get_right()[0], rod.get_right()[0] - 1e-6)
                            self.assertGreaterEqual(ring.get_top()[1], rod.get_top()[1] - 1e-6)
                            self.assertLessEqual(ring.get_bottom()[1], rod.get_bottom()[1] + 1e-6)
                        self.assertLess(ring.get_top()[1], card.vf_number.get_bottom()[1])
                        for cube in card.vf_cubes:
                            self.assertLessEqual(ring.get_right()[0], cube.get_left()[0] + 1e-4)


    def test_row_match_rings_the_unmatched_counters(self):
        """The gap rings only the extra counters, and equal rows show 0."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def spec(part, a, b):
            return {
                "scene": "row_match",
                "lang": "en",
                "a": a,
                "b": b,
                "part": part,
                "labels": {"title": "How many more?", "part": part, "a": a, "b": b},
            }

        with tempconfig({
            "pixel_width": 1920, "pixel_height": 1080,
            "frame_width": 8 * 16 / 9, "frame_height": 8, "frame_rate": 15,
        }):
            gap = _make_scene(spec("gap", 8, 5), [2.4], [[0.2, 0.9, 1.6]])
            gap.render(preview=False)
            unit = 1080 / 8
            self.assertGreaterEqual(float(gap.vf_title.height) * unit, 47)
            self.assertEqual(len(gap.vf_top), 8)
            self.assertEqual(len(gap.vf_bottom), 5)
            self.assertEqual(len(gap.vf_rings), 3)
            self.assertGreaterEqual(float(gap.vf_answer.get_fill_opacity()), 0.9)
            self.assertGreater(float(gap.vf_top.get_bottom()[1]), float(gap.vf_bottom.get_top()[1]))
            same = _make_scene(spec("equal", 6, 6), [1.2], [[]])
            same.render(preview=False)
            self.assertEqual(len(same.vf_rings), 0)
            self.assertEqual(same.vf_answer.text, "0")
            self.assertGreaterEqual(float(same.vf_answer.get_fill_opacity()), 0.9)
        with tempconfig({
            "pixel_width": 1080, "pixel_height": 1920,
            "frame_width": 8, "frame_height": 8 * 16 / 9, "frame_rate": 15,
        }):
            tall = _make_scene(spec("gap", 8, 5), [1.2], [[]])
            tall.render(preview=False)
            unit = 1920 / (8 * 16 / 9)
            self.assertGreaterEqual(float(tall.vf_title.height) * unit, 47)
            self.assertGreater(float(tall.vf_top.get_bottom()[1]), float(tall.vf_bottom.get_top()[1]))

    def test_place_sum_lines_up_ones_and_tens(self):
        """Ones stay in the ones column, and a new ten is a full-size digit."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def spec(op, values, title):
            return {
                "scene": "place_sum",
                "lang": "en",
                "op": op,
                "values": values,
                "labels": {"title": title, "op": op, "values": values},
            }

        with tempconfig({
            "pixel_width": 1920, "pixel_height": 1080,
            "frame_width": 8 * 16 / 9, "frame_height": 8, "frame_rate": 15,
        }):
            carry = _make_scene(spec("add", [27, 15], "Add the ones"), [0.6, 0.6, 0.6])
            carry.render(preview=False)
            unit = 1080 / 8
            self.assertGreaterEqual(float(carry.vf_title.height) * unit, 47)
            self.assertGreater(float(carry.vf_title.get_bottom()[1]), float(carry.vf_grid.get_top()[1]) - 0.05)
            self.assertEqual(carry.vf_carry.text, "1")
            self.assertGreaterEqual(float(carry.vf_carry.get_fill_opacity()), 0.9)
            self.assertGreaterEqual(float(carry.vf_answer_ones.get_fill_opacity()), 0.9)
            self.assertGreaterEqual(float(carry.vf_answer_tens.get_fill_opacity()), 0.9)
            self.assertEqual(carry.vf_answer_ones.text, "2")
            self.assertEqual(carry.vf_answer_tens.text, "4")
            six = _make_scene(spec("sub", [58, 6], "Take away"), [0.6, 0.6, 0.6])
            six.render(preview=False)
            self.assertNotIn((1, "tens"), six.vf_digits)
            self.assertGreater(
                float(six.vf_digits[(1, "ones")].get_center()[0]),
                float(six.vf_digits[(0, "tens")].get_center()[0]),
            )
            self.assertEqual(six.vf_answer_ones.text, "2")
            self.assertEqual(six.vf_answer_tens.text, "5")
            self.assertIsNone(six.vf_carry)
            trio = _make_scene(spec("add", [18, 7, 5], "Add the ones"), [0.6, 0.6, 0.6])
            trio.render(preview=False)
            self.assertEqual(trio.vf_carry.text, "2")
            self.assertEqual(trio.vf_answer_ones.text, "0")
            self.assertEqual(trio.vf_answer_tens.text, "3")
        with tempconfig({
            "pixel_width": 1080, "pixel_height": 1920,
            "frame_width": 8, "frame_height": 8 * 16 / 9, "frame_rate": 15,
        }):
            tall = _make_scene(spec("add", [18, 7, 5], "Add the ones"), [0.5, 0.5, 0.5])
            tall.render(preview=False)
            unit = 1920 / (8 * 16 / 9)
            self.assertGreaterEqual(float(tall.vf_title.height) * unit, 47)
            self.assertGreater(float(tall.vf_title.get_bottom()[1]), float(tall.vf_grid.get_top()[1]) - 0.05)

    def test_column_calc_exchanges_carries_and_pairs(self):
        """Addition carries, a borrow from zero, and a helpful pair stay readable."""
        spoken = {
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.", "s4_en": "Four.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。", "s4_zh": "四。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。", "s4_zh_hk": "四。",
        }

        def beat(op, a, b, c=None, n=4):
            row = {"visual": "animated", "scene": "column_calc", "op": op, "a": a, "b": b}
            if c is not None:
                row["c"] = c
            for key, value in spoken.items():
                step = int(key[1])
                if step <= n:
                    row[key] = value
            return row

        self.assertEqual(scene_problems(beat("add", 248, 176)), [])
        self.assertEqual(step_count(beat("add", 248, 176)), 4)
        self.assertEqual(step_count(beat("add", 46, 34, n=3)), 3)
        self.assertEqual(step_count(beat("sub", 52, 27, n=3)), 3)
        self.assertEqual(step_count(beat("sub", 200, 46)), 4)
        self.assertEqual(step_count(beat("pair", 198, 37, 2, n=3)), 3)
        self.assertIn(
            "column_calc addition stays within 999.",
            scene_problems(beat("add", 600, 600)),
        )
        self.assertIn(
            "column_calc subtraction needs 0 <= b <= a <= 999.",
            scene_problems(beat("sub", 27, 52, n=3)),
        )
        self.assertIn(
            "column_calc subtraction uses two numbers.",
            scene_problems(beat("sub", 80, 46, 1)),
        )
        self.assertIn(
            "column_calc pair needs two numbers that make a ten.",
            scene_problems(beat("pair", 1, 2, 4, n=3)),
        )
        self.assertIn(
            "column_calc op must be add, sub, pair, or chain.",
            scene_problems(beat("times", 2, 3, n=3)),
        )
        short = beat("add", 248, 176)
        del short["s4_en"]
        del short["s4_zh"]
        self.assertTrue(any("s4_en" in msg for msg in scene_problems(short)))
        plan = column_calc_plan("add", [126, 237, 148])
        self.assertEqual([row["carry"] for row in plan["places"]], [2, 1, 0])
        self.assertEqual([row["write"] for row in plan["places"]], [1, 1, 5])
        self.assertEqual(plan["total"], 511)
        fifty = column_calc_plan("sub", [52, 27])
        self.assertEqual(fifty["places"][0]["exchange"], [
            {"place": 1, "old": 5, "new": 4},
            {"place": 0, "old": 2, "new": 12},
        ])
        self.assertEqual([row["write"] for row in fifty["places"]], [5, 2])
        eighty = column_calc_plan("sub", [80, 46])
        self.assertEqual(eighty["places"][0]["exchange"][0]["new"], 7)
        self.assertEqual(eighty["places"][0]["exchange"][1]["new"], 10)
        self.assertEqual(eighty["total"], 34)
        across = column_calc_plan("sub", [200, 46])
        self.assertEqual(
            [(row["place"], row["new"]) for row in across["places"][0]["exchange"]],
            [(2, 1), (1, 9), (0, 10)],
        )
        self.assertEqual(across["total"], 154)
        again = column_calc_plan("sub", [321, 159])
        self.assertEqual([row["new"] for row in again["places"][0]["exchange"]], [1, 11])
        self.assertEqual([row["new"] for row in again["places"][1]["exchange"]], [2, 11])
        self.assertEqual(again["total"], 162)
        friendly = column_calc_plan("pair", [198, 37, 2])
        self.assertEqual(friendly["join"], [0, 2])
        self.assertEqual(friendly["pair_sum"], 200)
        self.assertEqual(friendly["rest"], 37)
        self.assertEqual(column_calc_plan("pair", [49, 126, 51])["total"], 226)
        self.assertEqual(column_calc_plan("add", [99, 1])["width"], 3)
        self.assertEqual(column_calc_plan("add", [50, 40])["width"], 2)
        blank = column_calc_plan("sub", [58, 6])
        self.assertEqual(blank["total"], 52)
        self.assertEqual(blank["places"][0]["exchange"], [])

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from mux import caption_safe_top
        from scene_registry import scene_spec

        prepare_fonts()

        def render(row, w, h, durs):
            spec = scene_spec(row, "en")
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 15,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene = _make_scene(spec, durs)
                scene.render(preview=False)
            return scene

        def overlaps(a, b, slop=0.02):
            return (
                float(a.get_left()[0]) < float(b.get_right()[0]) - slop
                and float(b.get_left()[0]) < float(a.get_right()[0]) - slop
                and float(a.get_bottom()[1]) < float(b.get_top()[1]) - slop
                and float(b.get_bottom()[1]) < float(a.get_top()[1]) - slop
            )

        def shown(mob):
            try:
                fill = float(mob.get_fill_opacity())
            except Exception:
                fill = 0.0
            try:
                stroke = float(mob.get_stroke_opacity())
            except Exception:
                stroke = 0.0
            return fill >= 0.4 or stroke >= 0.4

        def assert_clear(scene, w, h):
            fh = 8.0
            fw = 8.0 * w / h
            safe_px = caption_safe_top(h)
            bottom = fh / 2 - (safe_px / float(h)) * fh + 0.12
            top = fh / 2 - 0.28
            side = 0.4
            group = scene.mobjects[0]
            self.assertGreaterEqual(float(group.get_left()[0]), -fw / 2 + side - 0.06, scene.vf_op)
            self.assertLessEqual(float(group.get_right()[0]), fw / 2 - side + 0.06, scene.vf_op)
            self.assertGreaterEqual(float(group.get_bottom()[1]), bottom - 0.06, scene.vf_op)
            self.assertLessEqual(float(group.get_top()[1]), top + 0.06, scene.vf_op)
            unit = h / 8.0
            floor = 46 if w > h else 52
            carry_floor = 34 if w > h else 40
            self.assertGreaterEqual(float(scene.vf_title.height) * unit, floor - 1)
            if scene.vf_op == "pair":
                ink = list(scene.vf_numbers) + list(scene.vf_pluses)
                ink += list(scene.vf_pair_eq) + list(scene.vf_total_eq) + [scene.vf_title, scene.vf_join_line]
                for mob in scene.vf_numbers:
                    self.assertGreaterEqual(float(mob.height) * unit, floor)
                self.assertGreater(float(scene.vf_join_line.get_stroke_opacity()), 0.8)
                self.assertGreater(float(scene.vf_numbers[0].get_bottom()[1]), float(scene.vf_join_line.get_top()[1]) - 0.02)
                self.assertGreater(float(scene.vf_join_line.get_bottom()[1]), float(scene.vf_pair_eq[0].get_top()[1]) - 0.02)
                boxes = list(scene.vf_pair_rings) + [scene.vf_rest_ring]
                lowest_box = min(float(box.get_bottom()[1]) for box in boxes)
                # The gold bar stays a clear gap under the highlight boxes.
                # 18px covers the box stroke, the bar stroke, and air between them.
                self.assertLess(
                    float(scene.vf_join_line.get_center()[1]),
                    lowest_box - 18.0 / unit,
                )
                for row in (scene.vf_pair_eq, scene.vf_total_eq):
                    equals = next(mob for mob in row if getattr(mob, "text", "") == "=")
                    number = row[0]
                    # '=' keeps the digit font. Fitting it to a digit's height
                    # stretches the two strokes into a wide bar.
                    self.assertLess(float(equals.height), float(number.height) * 0.55, equals.text)
                    self.assertLess(float(equals.width), float(number.width) * 0.75, number.text)
                self.assertGreater(float(scene.vf_pair_eq[0].get_bottom()[1]), float(scene.vf_total_eq[0].get_top()[1]) - 0.02)
            else:
                ink = list(scene.vf_headers.values()) + list(scene.vf_digits.values())
                ink += [mob for mob in scene.vf_answers.values() if shown(mob)]
                ink += [mob for group in scene.vf_rewrites.values() for mob in group if shown(mob)]
                ink += [mob for mob in scene.vf_carries.values() if shown(mob)]
                ink += list(scene.vf_signs) + [scene.vf_rule, scene.vf_title]
                if scene.vf_still is not None:
                    ink.extend(getattr(scene.vf_still, "vf_parts", None) or [scene.vf_still])
                for mob in list(scene.vf_digits.values()) + list(scene.vf_answers.values()) + list(scene.vf_headers.values()):
                    if shown(mob):
                        self.assertGreaterEqual(float(mob.height) * unit, floor, getattr(mob, "text", mob))
                for carry in scene.vf_carries.values():
                    if shown(carry):
                        self.assertGreaterEqual(float(carry.height) * unit, carry_floor, carry.text)
                for place, strike in scene.vf_strikes.items():
                    if not shown(strike):
                        continue
                    own = scene.vf_digits[(0, place)]
                    self.assertTrue(overlaps(strike, own, slop=0.0) or overlaps(strike, own, slop=-0.2))
                    for mob in ink:
                        if mob is own:
                            continue
                        self.assertFalse(overlaps(strike, mob), (place, getattr(mob, "text", mob)))
                for box in scene.vf_boxes.values():
                    if not shown(box):
                        continue
                    for mob in list(scene.vf_headers.values()) + [c for c in scene.vf_carries.values() if shown(c)]:
                        self.assertFalse(overlaps(box, mob, slop=0.01), getattr(mob, "text", mob))
                    for group in scene.vf_rewrites.values():
                        for mob in group:
                            if shown(mob):
                                self.assertFalse(overlaps(box, mob, slop=0.01), getattr(mob, "text", ""))
            named = [(getattr(mob, "text", type(mob).__name__), mob) for mob in ink if shown(mob)]
            for i, (aname, a) in enumerate(named):
                for bname, b in named[i + 1:]:
                    self.assertFalse(overlaps(a, b), f"{aname} overlaps {bname}")

        samples = [
            (beat("add", 126, 237, 148), [0.45, 0.45, 0.45, 0.45]),
            (beat("add", 248, 176), [0.4, 0.4, 0.4, 0.4]),
            (beat("add", 46, 34, n=3), [0.4, 0.4, 0.4]),
            (beat("sub", 52, 27, n=3), [0.45, 0.9, 0.45]),
            (beat("sub", 80, 46, n=3), [0.45, 0.9, 0.45]),
            (beat("sub", 200, 46), [0.4, 0.9, 0.45, 0.4]),
            (beat("sub", 321, 159), [0.4, 0.8, 0.8, 0.4]),
            (beat("sub", 58, 6, n=3), [0.35, 0.35, 0.35]),
            (beat("pair", 198, 37, 2, n=3), [0.4, 0.45, 0.45]),
            (beat("pair", 49, 126, 51, n=3), [0.4, 0.45, 0.45]),
        ]
        for w, h in ((1920, 1080), (1080, 1920)):
            for row, durs in samples:
                scene = render(row, w, h, durs)
                assert_clear(scene, w, h)
        carry = render(samples[0][0], 1920, 1080, samples[0][1])
        self.assertEqual(carry.vf_carries[1].text, "2")
        self.assertEqual(carry.vf_carries[2].text, "1")
        self.assertEqual([carry.vf_answers[i].text for i in range(3)], ["1", "1", "5"])
        self.assertGreaterEqual(float(carry.vf_carries[1].get_fill_opacity()), 0.9)
        self.assertGreater(float(carry.vf_headers[1].get_bottom()[1]), float(carry.vf_carries[1].get_top()[1]))
        self.assertGreater(float(carry.vf_carries[1].get_bottom()[1]), float(carry.vf_digits[(0, 1)].get_top()[1]))
        fifty = render(samples[3][0], 1920, 1080, [0.4, 0.9, 0.0])
        self.assertEqual(fifty.vf_answers[0].text, "5")
        self.assertGreaterEqual(float(fifty.vf_answers[0].get_fill_opacity()), 0.9)
        self.assertLess(float(fifty.vf_answers[1].get_fill_opacity()), 0.1)
        self.assertEqual(fifty.vf_rewrites[1][-1].text, "4")
        self.assertEqual(fifty.vf_rewrites[0][-1].text, "12")
        self.assertGreaterEqual(float(fifty.vf_strikes[1].get_stroke_opacity()), 0.9)
        self.assertEqual(fifty.vf_still.vf_source, "still 52")
        self.assertGreaterEqual(float(fifty.vf_still.get_fill_opacity()), 0.9)
        eighty = render(samples[4][0], 1080, 1920, samples[4][1])
        self.assertEqual(eighty.vf_rewrites[0][-1].text, "10")
        self.assertEqual(eighty.vf_rewrites[1][-1].text, "7")
        self.assertEqual([eighty.vf_answers[i].text for i in range(2)], ["4", "3"])
        self.assertEqual(eighty.vf_still.vf_source, "still 80")
        blank = render(samples[7][0], 1920, 1080, samples[7][1])
        self.assertNotIn((1, 1), blank.vf_digits)
        self.assertEqual(blank.vf_answers[0].text, "2")
        self.assertEqual(blank.vf_answers[1].text, "5")
        self.assertFalse(blank.vf_strikes)
        twice = render(samples[6][0], 1920, 1080, samples[6][1])
        self.assertEqual([mob.text for mob in twice.vf_rewrites[1]], ["1", "11"])
        self.assertLess(float(twice.vf_rewrites[1][0].get_fill_opacity()), 0.1)
        self.assertGreaterEqual(float(twice.vf_rewrites[1][1].get_fill_opacity()), 0.9)
        self.assertEqual(twice.vf_total, 162)
        friendly = render(samples[8][0], 1080, 1920, samples[8][1])
        self.assertEqual([mob.text for mob in friendly.vf_numbers], ["198", "37", "2"])
        self.assertEqual(friendly.vf_pair_sum.text, "200")
        self.assertEqual(friendly.vf_total_text.text, "237")
        self.assertGreaterEqual(float(friendly.vf_rest_ring.get_stroke_opacity()), 0.9)
        for mob in friendly.vf_numbers:
            self.assertGreaterEqual(float(mob.get_fill_opacity()), 0.9)

    def test_column_calc_hops_and_chain_keep_the_old_columns(self):
        """Cross-zero hops and left-to-right chains are opt-in.

        A plain subtraction still collapses a skipped zero in one exchange
        list, which is the drawing the earlier lessons use. hops shows 10
        before 9. A chain marks only the left-hand operation.
        """
        spoken = {
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s4_en": "Four.", "s5_en": "Five.", "s6_en": "Six.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s4_zh": "四。", "s5_zh": "五。", "s6_zh": "六。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
            "s4_zh_hk": "四。", "s5_zh_hk": "五。", "s6_zh_hk": "六。",
        }

        def beat(**extra):
            row = {"visual": "animated", "scene": "column_calc"}
            row.update(extra)
            n = step_count(row)
            for key, value in spoken.items():
                if int(key[1]) <= n:
                    row[key] = value
            return row

        plain = column_calc_plan("sub", [500, 268])
        self.assertEqual(
            [(row["place"], row["new"]) for row in plain["places"][0]["exchange"]],
            [(2, 4), (1, 9), (0, 10)],
        )
        self.assertEqual(plain["total"], 232)
        again = column_calc_plan("sub", [432, 187])
        self.assertEqual(
            [(row["place"], row["new"]) for row in again["places"][0]["exchange"]],
            [(1, 2), (0, 12)],
        )
        self.assertEqual(
            [(row["place"], row["new"]) for row in again["places"][1]["exchange"]],
            [(2, 3), (1, 12)],
        )
        self.assertEqual([row["write"] for row in again["places"]], [5, 4, 2])
        self.assertEqual(again["total"], 245)
        old = beat(op="sub", a=52, b=27)
        self.assertNotIn("pace", old)
        self.assertEqual(labels_for(old, "zh")["headers"], ["十", "个"])
        self.assertNotIn("heads", labels_for(old, "zh"))
        five = column_hop_script([500, 268])
        self.assertEqual([row["kind"] for row in five], ["show", "hop", "hop", "write", "write", "write"])
        self.assertEqual(five[1]["digits"], [0, 10, 4])
        self.assertEqual(five[1]["kept"], 500)
        self.assertEqual(five[2]["digits"], [10, 9, 4])
        self.assertEqual(five[2]["kept"], 500)
        six = column_hop_script([602, 178])
        self.assertEqual(six[1]["digits"], [2, 10, 5])
        self.assertEqual(six[1]["kept"], 602)
        self.assertEqual(six[2]["digits"], [12, 9, 5])
        ones = next(change for change in six[2]["exchange"] if change["place"] == 0)
        self.assertEqual((ones["old"], ones["new"]), (2, 12))
        self.assertEqual(step_count(beat(op="sub", a=500, b=268, pace="hops")), 6)
        self.assertEqual(step_count(beat(op="sub", a=432, b=187)), 4)
        plain_add = beat(op="add", a=245, b=187)
        self.assertEqual(step_count(plain_add), 4)
        self.assertNotIn("hold", labels_for(plain_add, "en"))
        self.assertNotIn("hold", scene_spec(plain_add, "en"))
        held = beat(op="add", a=245, b=187, heads="places", hold="rest")
        self.assertEqual(step_count(held), 5)
        self.assertEqual(labels_for(held, "en")["hold"], "rest")
        self.assertEqual(scene_spec(held, "en")["hold"], "rest")
        self.assertIn(
            "column_calc hold rest is an extra line after an addition or a subtraction.",
            scene_problems(beat(op="chain", a=20, b=10, c=5, signs="++", hold="rest")),
        )
        self.assertEqual(labels_for(beat(op="sub", a=432, b=187, heads="places"), "zh")["headers"], ["百位", "十位", "个位"])
        self.assertEqual(labels_for(beat(op="sub", a=432, b=187, heads="places"), "zh_hk")["headers"], ["百位", "十位", "個位"])
        self.assertEqual(labels_for(beat(op="sub", a=432, b=187, heads="places"), "en")["headers"], ["H", "T", "O"])
        order = chain_plan([600, 265, 147], "-+")
        self.assertEqual((order["first"], order["final"]), (335, 482))
        self.assertEqual(chain_plan([256, 167, 196], "+-")["final"], 227)
        self.assertEqual(chain_plan([800, 226, 185], "--")["first"], 574)
        self.assertEqual(chain_plan([800, 226, 185], "--")["final"], 389)
        self.assertEqual(chain_plan([120, 130, 110], "++")["first"], 250)
        self.assertEqual(chain_plan([625, 178, 96], "-+")["final"], 543)
        self.assertEqual(chain_plan([246, 185, 267], "+-")["final"], 164)
        chained = beat(op="chain", a=600, b=265, c=147, signs="-+")
        self.assertEqual(scene_problems(chained), [])
        self.assertEqual(labels_for(chained, "zh")["tag1"], "第一次")
        self.assertEqual(labels_for(chained, "zh_hk")["tag2"], "最後")
        self.assertIn(
            "column_calc chain keeps both results within 0 to 999.",
            scene_problems(beat(op="chain", a=100, b=50, c=80, signs="--")),
        )
        self.assertIn(
            "column_calc pace hops is for subtraction.",
            scene_problems(beat(op="add", a=20, b=30, pace="hops")),
        )
        story = beat(
            op="chain", a=625, b=178, c=96, signs="-+",
            unit_en="books", unit_zh="本", unit_zh_hk="本",
            tag1_en="Borrow", tag1_zh="借走", tag1_zh_hk="借走",
            tag2_en="Return", tag2_zh="还回", tag2_zh_hk="還返",
        )
        self.assertEqual(labels_for(story, "zh")["tag1"], "借走")
        self.assertEqual(labels_for(story, "zh")["unit"], "本")
        self.assertEqual(labels_for(story, "en")["first"], 447)
        self.assertEqual(labels_for(story, "en")["final"], 543)

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from mux import caption_safe_top

        prepare_fonts()

        def render(row, lang, w, h, durs):
            spec = scene_spec(row, lang)
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 15,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene = _make_scene(spec, durs)
                scene.render(preview=False)
            return scene

        def shown(mob):
            try:
                fill = float(mob.get_fill_opacity())
            except Exception:
                fill = 0.0
            try:
                stroke = float(mob.get_stroke_opacity())
            except Exception:
                stroke = 0.0
            return fill >= 0.4 or stroke >= 0.4

        def overlaps(a, b, slop=0.02):
            return (
                float(a.get_left()[0]) < float(b.get_right()[0]) - slop
                and float(b.get_left()[0]) < float(a.get_right()[0]) - slop
                and float(a.get_bottom()[1]) < float(b.get_top()[1]) - slop
                and float(b.get_bottom()[1]) < float(a.get_top()[1]) - slop
            )

        def inside(scene, w, h):
            fh = 8.0
            fw = 8.0 * w / h
            safe_px = caption_safe_top(h)
            bottom = fh / 2 - (safe_px / float(h)) * fh + 0.08
            top = fh / 2 - 0.2
            group = scene.mobjects[0]
            self.assertGreaterEqual(float(group.get_left()[0]), -fw / 2 + 0.2)
            self.assertLessEqual(float(group.get_right()[0]), fw / 2 - 0.2)
            self.assertGreaterEqual(float(group.get_bottom()[1]), bottom - 0.08)
            self.assertLessEqual(float(group.get_top()[1]), top + 0.08)

        wide = (1920, 1080)
        tall = (1080, 1920)
        borrow = beat(op="sub", a=432, b=187, heads="places")
        first = render(borrow, "en", *wide, [0.35, 0.9, 0.0, 0.0])
        self.assertEqual(first.vf_still.vf_source, "still 432")
        self.assertGreaterEqual(float(first.vf_still.get_fill_opacity()), 0.9)
        self.assertEqual(first.vf_rewrites[1][0].text, "2")
        self.assertEqual(first.vf_rewrites[0][0].text, "12")
        self.assertGreaterEqual(float(first.vf_rewrites[1][0].get_fill_opacity()), 0.9)
        self.assertLess(float(first.vf_rewrites[1][-1].get_fill_opacity()), 0.1)
        self.assertLess(float(first.vf_answers[1].get_fill_opacity()), 0.1)
        self.assertEqual(first.vf_answers[0].text, "5")
        done = render(borrow, "zh", *wide, [0.3, 0.45, 0.6, 0.4])
        self.assertEqual([done.vf_headers[i].text for i in (2, 1, 0)], ["百位", "十位", "个位"])
        self.assertGreater(float(done.vf_headers[1].width), float(done.vf_headers[1].height) * 1.2)
        self.assertEqual(done.vf_rewrites[2][-1].text, "3")
        self.assertEqual(done.vf_rewrites[1][-1].text, "12")
        self.assertLess(float(done.vf_rewrites[1][0].get_fill_opacity()), 0.1)
        self.assertEqual([done.vf_answers[i].text for i in range(3)], ["5", "4", "2"])
        self.assertEqual(done.vf_total, 245)
        hop = beat(op="sub", a=500, b=268, pace="hops", heads="places")
        ten = render(hop, "en", *tall, [0.3, 0.85, 0.0, 0.0, 0.0, 0.0])
        self.assertEqual(ten.vf_pace, "hops")
        self.assertEqual(ten.vf_rewrites[2][-1].text, "4")
        self.assertEqual(ten.vf_rewrites[1][0].text, "10")
        self.assertGreaterEqual(float(ten.vf_rewrites[1][0].get_fill_opacity()), 0.9)
        self.assertLess(float(ten.vf_rewrites[1][1].get_fill_opacity()), 0.1)
        self.assertLess(float(ten.vf_rewrites[0][0].get_fill_opacity()), 0.1)
        self.assertEqual(ten.vf_still.vf_source, "still 500")
        self.assertGreaterEqual(float(ten.vf_still.get_fill_opacity()), 0.9)
        nine = render(hop, "zh_hk", *wide, [0.25, 0.4, 0.85, 0.0, 0.0, 0.0])
        self.assertEqual(nine.vf_headers[1].text, "十位")
        self.assertEqual(nine.vf_rewrites[1][-1].text, "9")
        self.assertGreaterEqual(float(nine.vf_rewrites[1][-1].get_fill_opacity()), 0.9)
        self.assertLess(float(nine.vf_rewrites[1][0].get_fill_opacity()), 0.1)
        self.assertEqual(nine.vf_rewrites[0][-1].text, "10")
        self.assertGreaterEqual(float(nine.vf_rewrites[0][-1].get_fill_opacity()), 0.9)
        self.assertEqual(nine.vf_still.vf_source, "仲係500")
        ended = render(hop, "en", *wide, [0.2, 0.3, 0.3, 0.3, 0.3, 0.3])
        self.assertEqual([ended.vf_answers[i].text for i in range(3)], ["2", "3", "2"])
        self.assertGreaterEqual(float(ended.vf_answers[2].get_fill_opacity()), 0.9)
        chain = beat(op="chain", a=600, b=265, c=147, signs="-+")
        marked = render(chain, "en", *wide, [0.45, 0.0, 0.0])
        self.assertGreaterEqual(float(marked.vf_left_box.get_stroke_opacity()), 0.9)
        self.assertLess(float(marked.vf_first_result.get_fill_opacity()), 0.1)
        self.assertLess(float(marked.vf_final_result.get_fill_opacity()), 0.1)
        self.assertLess(float(marked.vf_left_box.get_right()[0]), float(marked.vf_second_sign.get_left()[0]) - 0.02)
        self.assertFalse(overlaps(marked.vf_left_box, marked.vf_third))
        mid = render(chain, "zh", *tall, [0.3, 0.6, 0.0])
        self.assertEqual(mid.vf_first_result.text, "335")
        self.assertGreaterEqual(float(mid.vf_first_result.get_fill_opacity()), 0.9)
        self.assertLess(float(mid.vf_final_result.get_fill_opacity()), 0.1)
        self.assertEqual(mid.vf_first_eq[0].text, "600")
        self.assertNotEqual(mid.vf_first_eq[0].text, "265")
        both = render(chain, "en", *wide, [0.25, 0.35, 0.55])
        self.assertEqual(both.vf_final_eq[0].text, "335")
        self.assertEqual(both.vf_final_result.text, "482")
        self.assertGreaterEqual(float(both.vf_final_result.get_fill_opacity()), 0.9)
        self.assertNotEqual(both.vf_final_eq[0].text, "265")
        equals = next(mob for mob in both.vf_final_eq if getattr(mob, "text", "") == "=")
        minus = next(mob for mob in both.vf_expr if getattr(mob, "text", "") == "−")
        number = both.vf_expr[0]
        self.assertLess(float(equals.height), float(number.height) * 0.7)
        self.assertLess(float(minus.width), float(number.width) * 0.8)
        told = render(story, "zh", *tall, [0.25, 0.35, 0.5])
        self.assertEqual(told.vf_tag1.text, "借走")
        self.assertEqual(told.vf_tag2.text, "还回")
        self.assertEqual(told.vf_final_result.text, "543")
        self.assertEqual(told.vf_first_row.vf_unit.text, "本")
        def unit_gap(row):
            gap = float(row.vf_unit.get_left()[0]) - float(row.vf_unit_anchor.get_right()[0])
            return gap / float(row.vf_unit_anchor.height)

        books = render(story, "en", *tall, [0.25, 0.35, 0.5])
        books_wide = render(story, "en", *wide, [0.25, 0.35, 0.5])
        self.assertEqual(books.vf_final_row.vf_unit.text, "books")
        for row in (books.vf_first_row, books.vf_final_row, books_wide.vf_final_row):
            self.assertGreater(unit_gap(row), 0.45)
        self.assertLess(unit_gap(told.vf_final_row), unit_gap(books.vf_final_row))
        rest = render(held, "en", *wide, [0.2, 0.25, 0.25, 0.3, 0.35])
        self.assertEqual([rest.vf_answers[i].text for i in range(3)], ["2", "3", "4"])
        self.assertGreaterEqual(float(rest.vf_answers[2].get_fill_opacity()), 0.9)
        for scene, w, h in (
            (done, *wide),
            (nine, *wide),
            (ten, *tall),
            (both, *wide),
            (told, *tall),
            (books, *tall),
            (mid, *tall),
        ):
            inside(scene, w, h)
            unit = h / 8.0
            floor = 46 if w > h else 52
            heads = list(getattr(scene, "vf_headers", {}).values())
            for head in heads:
                if shown(head):
                    self.assertGreaterEqual(float(head.height) * unit, floor - 1, head.text)
            ink = [mob for mob in scene.mobjects[0].get_family() if getattr(mob, "text", "") and shown(mob)]
            for i, a in enumerate(ink):
                for b in ink[i + 1:]:
                    self.assertFalse(overlaps(a, b), f"{a.text} overlaps {b.text}")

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

    def test_money_change_and_share_groups_draw_in_both_frames(self):
        """Dollars stay readable, trays fill evenly, and a leftover stays outside."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def beat(**extra):
            row = {
                "visual": "animated",
                "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
                "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
                "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
            }
            row.update(extra)
            return row

        def limits():
            from manim import config
            from mux import caption_safe_top

            ph = int(config.pixel_height)
            pw = int(config.pixel_width)
            portrait = ph > pw
            floor = ((56.0 if portrait else 48.0) * (ph / (1920.0 if portrait else 1080.0))) / (
                ph / float(config.frame_height)
            )
            fh = float(config.frame_height)
            fw = float(config.frame_width)
            safe_px = caption_safe_top(ph)
            bottom = fh / 2 - (safe_px / float(ph)) * fh + 0.12
            top = fh / 2 - 0.28
            return floor, (-fw / 2 + 0.4, fw / 2 - 0.4, bottom, top)

        def render(spec, w, h, durs, lang="en"):
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 8,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                floor, box = limits()
                scene = _make_scene({"scene": spec["scene"], "lang": lang, "labels": labels_for(spec, lang)}, durs)
                scene.render(preview=False)
            return scene, floor, box

        def inside(mob, box):
            left, right, bot, top = box
            return (
                float(mob.get_left()[0]) >= left - 0.08
                and float(mob.get_right()[0]) <= right + 0.08
                and float(mob.get_bottom()[1]) >= bot - 0.08
                and float(mob.get_top()[1]) <= top + 0.08
            )

        def in_box(dot, tray):
            return (
                float(tray.get_left()[0]) - 0.02 <= float(dot.get_center()[0]) <= float(tray.get_right()[0]) + 0.02
                and float(tray.get_bottom()[1]) - 0.02 <= float(dot.get_center()[1]) <= float(tray.get_top()[1]) + 0.02
            )

        change = beat(
            scene="money_change", part="change",
            paid=[10, 0], price=[3, 80], regroup=[9, 100], left=[6, 20],
        )
        spend = beat(
            scene="money_change", part="spend",
            start=[20, 0], first=[6, 70], after=[13, 30],
            regroup=[12, 130], second=[4, 50], left=[8, 80],
        )
        counted = beat(
            scene="money_change", part="count",
            price=[3, 80], hops=[[0, 20], [6, 0]], paid=[10, 0],
        )
        shared = beat(scene="share_groups", mode="share", part="left", n=14, d=3)
        grouped = beat(scene="share_groups", mode="group", part="left", n=14, d=3)
        for frame in ((1920, 1080), (1080, 1920)):
            opened, _floor, _box = render(change, *frame, [0.4, 0, 0])
            self.assertEqual(
                [round(float(next(m for m in row.get_family() if hasattr(m, "text")).fill_opacity), 2) for row in opened.vf_rows],
                [1.0, 0.0, 0.0],
                frame,
            )
            scene, floor, box = render(spend, *frame, [0.4, 0.4, 0.4])
            texts = [
                m for row in scene.vf_rows for m in row.get_family()
                if hasattr(m, "text") and str(m.text) not in {"−", "=", "+", "-"}
            ]
            self.assertGreaterEqual(min(float(m.height) for m in texts), floor - 0.01, frame)
            self.assertGreaterEqual(float(scene.vf_title.height), floor - 0.01, frame)
            self.assertTrue(inside(scene.vf_picture, box), frame)
            self.assertTrue(inside(scene.vf_title, box), frame)
            golds = [
                (line.vf_cents.text, line.vf_gold)
                for row in scene.vf_rows
                for line in row.vf_lines
            ]
            renamed = [
                (line.vf_cents.text, line.vf_gold)
                for row in opened.vf_rows
                for line in row.vf_lines
            ]
            self.assertIn(("100", True), renamed, frame)
            self.assertIn(("130", True), golds, frame)
            self.assertIn(("80", False), golds, frame)

            def horizontal_gaps(mob):
                kids = [child for child in mob.submobjects if float(child.width) > 0.001]
                if len(kids) < 2:
                    return []
                ys = [float(child.get_center()[1]) for child in kids]
                if max(ys) - min(ys) > float(kids[0].height) * 0.45:
                    found = []
                    for child in kids:
                        found.extend(horizontal_gaps(child))
                    return found
                ordered = sorted(kids, key=lambda child: float(child.get_left()[0]))
                return [
                    float(ordered[index + 1].get_left()[0]) - float(ordered[index].get_right()[0])
                    for index in range(len(ordered) - 1)
                ]

            def gap_ratios(drawn):
                ratios = []
                for row in drawn.vf_rows:
                    for line in row.vf_lines:
                        height = float(line.vf_dollars.height) or 1.0
                        ratios.extend(gap / height for gap in horizontal_gaps(line))
                return ratios

            count_scene, count_floor, count_box = render(counted, *frame, [0.4, 0.4, 0.4])
            zh_spend, _, _ = render(spend, *frame, [0.4, 0.4, 0.4], "zh")
            for drawn in (opened, scene, count_scene):
                ratios = gap_ratios(drawn)
                self.assertTrue(ratios, frame)
                self.assertGreater(min(ratios), 0.45, frame)
                self.assertGreaterEqual(min(float(m.height) for m in (
                    item for row in drawn.vf_rows for item in row.get_family()
                    if hasattr(item, "text") and str(item.text) not in {"−", "=", "+", "-"}
                )), count_floor - 0.01, frame)
                self.assertTrue(inside(drawn.vf_picture, count_box), frame)
            self.assertLess(max(gap_ratios(zh_spend)), 0.45, frame)
            hop_text = " ".join(
                getattr(mob, "original_text", "") or str(getattr(mob, "text", ""))
                for row in count_scene.vf_rows
                for mob in row.get_family()
                if getattr(mob, "original_text", "") or getattr(mob, "text", "")
            )
            self.assertIn("+ 20 cents.", hop_text)
            self.assertIn("Now", hop_text)
            self.assertIn("Paid", hop_text)
            signs = [
                line.vf_sign
                for row in scene.vf_rows
                for line in row.vf_lines
                if getattr(line, "vf_sign", None) is not None
            ]
            self.assertGreaterEqual(len(signs), 4, frame)
            digit = scene.vf_rows[0].vf_lines[0].vf_dollars
            for sign in signs:
                self.assertLess(float(sign.height), float(digit.height) * 0.75, (frame, sign.text))
                if sign.text == "−":
                    self.assertGreater(float(sign.width), float(sign.height) * 2.5, frame)
            equals = next(sign for sign in signs if sign.text == "=")
            self.assertLess(float(equals.height), float(digit.height) * 0.7, frame)
            self.assertGreater(float(equals.height), float(next(sign for sign in signs if sign.text == "−").height))
            share_scene, share_floor, share_box = render(shared, *frame, [0.4, 0.4, 0.4])
            counts = [sum(in_box(dot, tray) for dot in share_scene.vf_dots) for tray in share_scene.vf_trays]
            self.assertEqual(counts, [4, 4, 4], frame)
            self.assertEqual(len(share_scene.vf_loose), 2, frame)
            self.assertTrue(all(not any(in_box(dot, tray) for tray in share_scene.vf_trays) for dot in share_scene.vf_loose))
            self.assertGreaterEqual(float(share_scene.vf_line_a.height), share_floor - 0.01, frame)
            self.assertTrue(inside(share_scene.vf_picture, share_box), frame)
            self.assertTrue(inside(share_scene.vf_footer, share_box), frame)
            group_scene, _gfloor, _gbox = render(grouped, *frame, [0.4, 0.4, 0.4])
            per_ring = [
                sum(
                    float(ring.get_left()[0]) <= float(dot.get_center()[0]) <= float(ring.get_right()[0])
                    and float(ring.get_bottom()[1]) <= float(dot.get_center()[1]) <= float(ring.get_top()[1])
                    for dot in group_scene.vf_dots
                )
                for ring in group_scene.vf_rings
            ]
            self.assertEqual(per_ring, [3, 3, 3, 3], frame)
            self.assertTrue(all(
                not any(
                    float(ring.get_left()[0]) <= float(dot.get_center()[0]) <= float(ring.get_right()[0])
                    and float(ring.get_bottom()[1]) <= float(dot.get_center()[1]) <= float(ring.get_top()[1])
                    for ring in group_scene.vf_rings
                )
                for dot in group_scene.vf_loose
            ))
            hidden, _, _ = render(grouped, *frame, [0.4, 0, 0])
            self.assertEqual([round(float(ring.get_stroke_opacity()), 2) for ring in hidden.vf_rings], [0.0, 0.0, 0.0, 0.0])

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

    def test_shape_scenes_draw_points_flats_joins_and_solids(self):
        """New shape scenes stay readable, and a circle has no straight sides."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def line_spec(part, n=3):
            return {
                "scene": "shape_line",
                "lang": "en",
                "part": part,
                "n": n,
                "labels": {
                    "title": "Points and lines",
                    "part": part,
                    "n": n,
                    "straight": "Straight",
                    "curve": "Curved",
                },
            }

        wide = {
            "pixel_width": 1920, "pixel_height": 1080,
            "frame_width": 8 * 16 / 9, "frame_height": 8, "frame_rate": 15,
        }
        with tempconfig(wide):
            marks = _make_scene(line_spec("marks"), [0.6, 0.8, 0.6], [[], [0.1, 0.35, 0.6], []])
            marks.render(preview=False)
            unit = 1080 / 8
            self.assertGreaterEqual(float(marks.vf_title.height) * unit, 47)
            self.assertEqual(len(marks.vf_dots), 3)
            self.assertGreaterEqual(float(marks.vf_count.get_fill_opacity()), 0.9)
            flat = _make_scene({
                "scene": "flat_shape",
                "lang": "en",
                "part": "one",
                "kind": "triangle",
                "labels": {"title": "Three straight sides", "part": "one", "kind": "triangle", "name": "Triangle", "turn": 20},
            }, [0.5, 0.8, 0.5], [[], [0.1, 0.35, 0.6], []])
            flat.render(preview=False)
            self.assertEqual(flat.vf_sides, 3)
            self.assertEqual(len(flat.vf_edges), 3)
            circle = _make_scene({
                "scene": "flat_shape",
                "lang": "en",
                "part": "one",
                "kind": "circle",
                "labels": {"title": "Round", "part": "one", "kind": "circle", "name": "Round", "turn": 0},
            }, [0.4, 0.4, 0.4])
            circle.render(preview=False)
            self.assertEqual(circle.vf_sides, 0)
            joined = _make_scene({
                "scene": "shape_join",
                "lang": "en",
                "result": "quad",
                "labels": {"title": "Put shapes together", "result": "quad"},
            }, [0.4, 0.5, 0.5])
            joined.render(preview=False)
            self.assertEqual(joined.vf_sides, 4)
            self.assertEqual(len(joined.vf_pieces), 2)
            solid = _make_scene({
                "scene": "solid_shape",
                "lang": "en",
                "part": "pair",
                "items": ["prism", "cylinder"],
                "labels": {
                    "title": "A box and a can",
                    "part": "pair",
                    "items": ["prism", "cylinder"],
                    "names": ["Prism", "Cylinder"],
                    "turn": 25,
                },
            }, [0.4, 0.4, 0.4])
            solid.render(preview=False)
            self.assertEqual(solid.vf_kinds, ["prism", "cylinder"])
            self.assertEqual(len(solid.vf_cards), 2)
            stacked = _make_scene({
                "scene": "solid_shape",
                "lang": "en",
                "part": "stack",
                "items": ["prism", "prism"],
                "labels": {
                    "title": "Flat faces stack",
                    "part": "stack",
                    "items": ["prism", "prism"],
                    "names": ["Prism", "Prism"],
                    "turn": 25,
                },
            }, [0.4, 0.5, 0.4])
            stacked.render(preview=False)
            self.assertEqual(stacked.vf_kinds, ["prism", "prism"])
            self.assertEqual(len(stacked.vf_cards), 2)
            placed = _make_scene({
                "scene": "object_place",
                "lang": "en",
                "layout": "row",
                "items": ["ball", "book"],
                "focus": 0,
                "labels": {
                    "title": "The ball is on the left",
                    "layout": "row",
                    "items": ["ball", "book"],
                    "names": ["Ball", "Book"],
                    "focus": 0,
                },
            }, [0.4, 0.5, 0.4])
            placed.render(preview=False)
            unit = 1080 / 8
            self.assertGreaterEqual(float(placed.vf_title.height) * unit, 47)
            self.assertEqual(len(placed.vf_objects), 2)
            self.assertGreaterEqual(float(placed.vf_ring.get_stroke_opacity()), 0.9)
            between = _make_scene({
                "scene": "object_place",
                "lang": "zh_hk",
                "layout": "depth",
                "items": ["book", "ball"],
                "focus": 0,
                "labels": {
                    "title": "書喺前面",
                    "layout": "depth",
                    "items": ["book", "ball"],
                    "names": ["書", "波"],
                    "focus": 0,
                },
            }, [0.3, 0.4, 0.3])
            between.render(preview=False)
            self.assertEqual(between.vf_layout, "depth")
            self.assertIsNotNone(between.vf_arrow)
            near = between.vf_objects[0]
            self.assertLess(between.vf_ring.get_right()[0], near[1].get_left()[0] - 0.02)
        with tempconfig({
            "pixel_width": 1080, "pixel_height": 1920,
            "frame_width": 8, "frame_height": 8 * 16 / 9, "frame_rate": 15,
        }):
            tall = _make_scene(line_spec("lines"), [0.4, 0.4, 0.4])
            tall.render(preview=False)
            unit = 1920 / (8 * 16 / 9)
            self.assertGreaterEqual(float(tall.vf_title.height) * unit, 47)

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

    def test_metre_pictures_stay_out_of_the_centimetre_scene(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render(beat, w, h):
            spec = scene_spec(beat, "en")
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False,
                "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4, 0.45, 0.5])
                scene.render(preview=False)
                return scene

        def texts(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text.replace(" ", ""))
            return "".join(found)

        def low_labels(scene, floor):
            unit = scene.camera.pixel_height / 8
            lows = []
            for piece in scene.vf_picture.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    px = float(piece.height) * unit
                    if px < floor - 1:
                        lows.append((round(px), text))
            return lows

        aligned = render(self._spoken(
            scene="measure_line", mode="length", action="align", a=4, b=8,
            title_en="Line up the ends",
        ), 1280, 720)
        self.assertFalse(list(getattr(aligned.vf_picture, "vf_last", None) or []))
        strips = render(self._spoken(
            scene="measure_line", mode="metre", action="strips", n=10,
            title_en="Ten strips",
        ), 1280, 720)
        self.assertEqual(len(strips.vf_picture.vf_bars), 10)
        self.assertIn("100", texts(strips.vf_picture.vf_equation))
        self.assertGreater(float(strips.vf_picture.vf_equation.get_fill_opacity()), 0.8)
        parts = render(self._spoken(
            scene="measure_line", mode="metre", action="parts", m=2, cm=5,
            title_en="Do not write 25 cm",
        ), 1280, 720)
        flat = texts(parts.vf_picture.vf_result)
        self.assertIn("205", flat)
        self.assertNotIn("25cm", flat)
        whole = render(self._spoken(
            scene="measure_line", mode="metre", action="parts", m=3, cm=0,
            title_en="3 m is 300 cm",
        ), 1280, 720)
        self.assertEqual(len(whole.vf_picture.vf_bars), 3)
        self.assertIn("300", texts(whole.vf_picture.vf_result))
        one = render(self._spoken(
            scene="measure_line", mode="metre", action="parts", m=1, cm=0,
            title_en="1 m = 100 cm",
        ), 1280, 720)
        one_bits = []
        for piece in one.vf_picture.get_family():
            text = getattr(piece, "text", None)
            if isinstance(text, str) and text.strip():
                one_bits.append(text.replace(" ", ""))
        self.assertIn("1m=100cm", "".join(one_bits))
        self.assertNotIn("100", one_bits)
        mixed = render(self._spoken(
            scene="measure_line", mode="metre", action="parts", m=1, cm=10,
            title_en="1 m 10 cm",
        ), 1280, 720)
        widths = [round(float(box.width), 3) for box in mixed.vf_picture.vf_bars]
        self.assertEqual(len(set(widths)), 1, widths)
        straight = render(self._spoken(
            scene="measure_line", mode="metre", action="scale", m=4, context="distance",
            title_en="Straight",
        ), 1280, 720)
        self.assertFalse(straight.vf_picture.vf_route)
        self.assertFalse(list(straight.vf_picture.vf_last or []))
        for w, h, floor in ((1920, 1080, 48), (1080, 1920, 56)):
            walked = render(self._spoken(
                scene="measure_line", mode="metre", action="scale", m=4,
                context="distance", route=True, title_en="Which distance?",
            ), w, h)
            self.assertTrue(walked.vf_picture.vf_route)
            self.assertTrue(list(walked.vf_picture.vf_last or []))
            self.assertEqual(low_labels(walked, floor), [], (w, h))

        def bits(scene):
            found = []
            for piece in scene.mobjects:
                for item in piece.get_family():
                    text = getattr(item, "text", None)
                    if isinstance(text, str) and text.strip():
                        found.append(text.replace(" ", ""))
            return found

        ribbon = render(self._spoken(
            scene="lesson_hook", motif="measure", kind="ribbon", grade="P2",
            title_en="How long is this ribbon?", title_zh="丝带", title_zh_hk="絲帶",
            s1_en="How long?", s1_zh="多长？", s1_zh_hk="幾長呀？",
        ), 1280, 720)
        ribbon_bits = bits(ribbon)
        self.assertNotIn("S", ribbon_bits)
        self.assertTrue(any("3" in text for text in ribbon_bits), ribbon_bits)
        kept = render(self._spoken(
            scene="lesson_hook", motif="measure", kind="distance",
            title_en="Which is nearer?", title_zh="哪条近？", title_zh_hk="邊條近呀？",
            s1_en="Which?", s1_zh="哪条？", s1_zh_hk="邊條呀？",
        ), 1280, 720)
        self.assertIn("S", bits(kept))
        recap = load_lesson(P2 / "P2-EVY-02.yaml")["beats"][-1]
        spec = scene_spec(recap, "en")
        cfg = {
            "pixel_width": 1080, "pixel_height": 1920,
            "frame_width": 8.0 * 1080 / 1920, "frame_height": 8.0,
            "frame_rate": 8, "disable_caching": True, "preview": False,
            "write_to_movie": False,
        }
        with tempconfig(cfg):
            scene = _make_scene(spec, [0.35, 0.35, 0.35, 0.4])
            scene.render(preview=False)
        unit = 1920 / 8
        names = []
        for piece in scene.mobjects:
            for item in piece.get_family():
                text = getattr(item, "text", None)
                if isinstance(text, str) and text.replace(" ", "") in {
                    "Metre", "ruler", "Tape", "Trundle", "wheel",
                }:
                    names.append((text, float(item.height) * unit))
        self.assertEqual({name for name, _px in names}, {"Metre", "ruler", "Tape", "Trundle", "wheel"})
        self.assertGreaterEqual(min(px for _name, px in names), 40, names)
        # Neighbouring tool names keep a gap. A stacked portrait card does not.
        placed = []
        for piece in scene.mobjects:
            for item in piece.get_family():
                text = getattr(item, "text", None)
                if isinstance(text, str) and text.replace(" ", "") in {"ruler", "Tape", "wheel"}:
                    placed.append((float(item.get_left()[0]), float(item.get_right()[0]), text))
        placed.sort()
        for left, right in zip(placed, placed[1:]):
            self.assertGreater(right[0] - left[1], 0.04, placed)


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

    def test_pair_labels_keep_a_gap(self):
        """Adjacent pair labels stay at least 12px apart, in every language and aspect."""
        import shutil
        import subprocess
        import tempfile

        from PIL import Image

        from anim import render_animated_clip

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is optional")

        frames = ((1280, 720), (720, 1280))
        with tempfile.TemporaryDirectory(prefix="vf-pair-gap-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "4", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for n in (8, 19):
                beat = self._beat(n)
                for lang in ("en", "zh", "zh_hk"):
                    for frame in frames:
                        dest = root / f"{n}-{lang}-{frame[0]}.mp4"
                        render_animated_clip(
                            beat, {"format": "9:16" if frame[1] > frame[0] else "16:9"},
                            label_lang_code=lang,
                            holds=[0.35, 1.5, 0.45], still_idx=[0, 1, 2],
                            pages=["a", "b", "c"],
                            audio=audio, dest=dest, cache_dir=root / "cache",
                            captions=False, progress_bar=False, frame=frame, fps=8,
                        )
                        silent = max((root / "cache" / lang).glob("*.mp4"), key=lambda p: p.stat().st_mtime)
                        shot = root / f"{n}-{lang}-{frame[0]}.png"
                        duration = float(subprocess.check_output(
                            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                             "-of", "csv=p=0", str(silent)],
                            text=True,
                        ))
                        last = max(0, int(duration * 8) - 1)
                        subprocess.check_call(
                            ["ffmpeg", "-y", "-i", str(silent),
                             "-vf", f"select=eq(n\\,{last})", "-frames:v", "1", str(shot)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        )
                        need = 12.0 * frame[0] / (1080.0 if frame[1] > frame[0] else 1920.0)
                        gaps = self._pair_label_gaps(shot, n // 2)
                        self.assertTrue(gaps, shot.name)
                        self.assertGreaterEqual(min(gaps), need, f"{shot.name} {gaps}")
                        if lang in {"zh", "zh_hk"}:
                            for row in _label_row_centres(shot):
                                self.assertGreaterEqual(len(row), 2, shot.name)
                                self.assertLessEqual(
                                    max(row) - min(row), 1.0,
                                    f"{shot.name} centres {row}",
                                )
                        if n == 8 and lang == "en" and frame == (1280, 720):
                            early = root / "early.png"
                            late = root / "late.png"
                            subprocess.check_call(
                                ["ffmpeg", "-y", "-i", str(silent),
                                 "-vf", "select=eq(n\\,6)", "-frames:v", "1", str(early)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            )
                            subprocess.check_call(
                                ["ffmpeg", "-y", "-i", str(silent),
                                 "-vf", "select=eq(n\\,14)", "-frames:v", "1", str(late)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            )
                            self.assertLess(self._gold_x(early), self._gold_x(late) - 8)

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
            for (a0, a1), (b0, _b1) in zip(merged, merged[1:]):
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


class PartWholeRenderTest(unittest.TestCase):
    """Part labels stay inside the frame, clear of each other, and on one centre line."""

    def test_part_labels_align_and_stay_inside(self):
        import shutil
        import subprocess
        import tempfile

        from anim import render_animated_clip

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is optional")

        frames = ((1280, 720), (720, 1280))
        cases = []
        for lang in ("en", "zh", "zh_hk"):
            for frame in frames:
                cases.append((1, 2, None, "", lang, frame))
        for frame in frames:
            cases.append((4, 8, None, "", "en", frame))
        cases.append((3, 4, 5, "", "en", (1280, 720)))
        cases.append((3, 4, 5, "", "en", (720, 1280)))
        cases.append((4, 8, None, "b", "zh", (1280, 720)))
        with tempfile.TemporaryDirectory(prefix="vf-part-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "4", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for a, b, also, cover, lang, frame in cases:
                beat = self._beat(a, b, also, cover)
                dest = root / f"{a}-{b}-{also}-{cover}-{lang}-{frame[0]}.mp4"
                render_animated_clip(
                    beat, {"format": "9:16" if frame[1] > frame[0] else "16:9"},
                    label_lang_code=lang,
                    holds=[0.4, 1.6, 0.5], still_idx=[0, 1, 2],
                    pages=["a", "b", "c"],
                    audio=audio, dest=dest, cache_dir=root / "cache",
                    captions=False, progress_bar=False, frame=frame, fps=8,
                )
                silent = max((root / "cache" / lang).glob("*.mp4"), key=lambda p: p.stat().st_mtime)
                shot = root / f"{a}-{b}-{cover}-{lang}-{frame[0]}.png"
                duration = float(subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "csv=p=0", str(silent)],
                    text=True,
                ))
                last = max(0, int(duration * 8) - 1)
                subprocess.check_call(
                    ["ffmpeg", "-y", "-i", str(silent),
                     "-vf", f"select=eq(n\\,{last})", "-frames:v", "1", str(shot)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self._assert_inside(shot)
                if not cover:
                    need = 12.0 * frame[0] / (1080.0 if frame[1] > frame[0] else 1920.0)
                    gaps = self._label_gaps(shot)
                    self.assertTrue(gaps, shot.name)
                    self.assertGreaterEqual(min(gaps), need, f"{shot.name} {gaps}")
                if lang in {"zh", "zh_hk"} and not cover:
                    centres = _label_row_centres(shot)
                    self.assertTrue(centres, shot.name)
                    for row in centres:
                        self.assertGreaterEqual(len(row), 2, shot.name)
                        self.assertLessEqual(max(row) - min(row), 1.0, f"{shot.name} centres {row}")
                if also is not None:
                    self._assert_counters_one_row(shot, greens=also, golds=a + b - also)
                if cover:
                    self._assert_minus_matches_equals(shot)
                if a == 1 and lang == "en" and frame == (1280, 720):
                    early = root / "early.png"
                    late = root / "late.png"
                    subprocess.check_call(
                        ["ffmpeg", "-y", "-i", str(silent),
                         "-vf", "select=eq(n\\,8)", "-frames:v", "1", str(early)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    subprocess.check_call(
                        ["ffmpeg", "-y", "-i", str(silent),
                         "-vf", "select=eq(n\\,14)", "-frames:v", "1", str(late)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    self.assertLess(self._highlight_x(early), self._highlight_x(late) - 8)

    def _beat(self, a, b, also, cover):
        beat = {
            "visual": "animated",
            "scene": "part_whole",
            "a": a,
            "b": b,
            "s1_en": "Two mats.",
            "s2_en": "One. Two.",
            "s3_en": "Together.",
            "s1_zh": "两个圆片。",
            "s2_zh": "一，二。",
            "s3_zh": "合在一起。",
            "s1_zh_hk": "兩個圓片。",
            "s2_zh_hk": "一，二。",
            "s3_zh_hk": "合埋一齊。",
        }
        if also is not None:
            beat["also"] = also
        if cover:
            beat["cover"] = cover
        return beat

    def _assert_inside(self, path):
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()
        inset = 2

        def cream(x, y):
            r, g, b = px[x, y]
            return abs(r - 247) < 18 and abs(g - 244) < 18 and abs(b - 238) < 18

        for x, y in (
            *[(x, y) for x in range(w) for y in range(inset)],
            *[(x, y) for x in range(w) for y in range(h - inset, h)],
            *[(x, y) for y in range(h) for x in range(inset)],
            *[(x, y) for y in range(h) for x in range(w - inset, w)],
        ):
            self.assertTrue(cream(x, y), f"{path.name} ink at {x},{y}")

    def _label_gaps(self, path):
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

        y = 0
        y0 = None
        while y < h:
            if sum(1 for x in range(0, w, 3) if green(x, y)) >= 4:
                y0 = y
                break
            y += 1
        self.assertIsNotNone(y0, path.name)
        window = max(24, int(46 * h / 720))
        band_bot = max(0, y0 - 6)
        band_top = max(0, y0 - window)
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
            if merged and run[0] - merged[-1][1] <= 16:
                merged[-1] = (merged[-1][0], run[1])
            else:
                merged.append(run)
        return [b0 - a1 - 1 for (a0, a1), (b0, _b1) in zip(merged, merged[1:])]

    def _highlight_x(self, path):
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()

        def green(x, y):
            r, g, b = px[x, y]
            return g > 120 and g > r + 40 and g > b + 20

        y = 0
        y0 = None
        while y < h:
            if sum(1 for x in range(0, w, 3) if green(x, y)) >= 4:
                y0 = y
                break
            y += 1
        window = max(24, int(46 * h / 720))
        band_bot = max(0, y0 - 6)
        band_top = max(0, y0 - window)
        pts = []
        for yy in range(band_top, band_bot + 1):
            for x in range(w):
                r, g, b = px[x, yy]
                if r > 190 and r > g + 12 and g > b + 30:
                    pts.append(x)
        self.assertGreater(len(pts), 8, path.name)
        return sum(pts) / len(pts)

    def test_leaving_counters_follow_the_words_and_leave_empty_circles(self):
        import shutil
        import subprocess
        import tempfile

        from anim import render_animated_clip

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is optional")
        beat = self._beat(3, 2, None, "")
        beat["leave"] = "b"
        beat["s2_en"] = "Three. Two."
        beat["s3_en"] = "Take two away, three are left."
        words = [
            {"text": "Three", "start": 0.55},
            {"text": "Two", "start": 0.9},
            {"text": "Take", "start": 1.4},
            {"text": "two", "start": 1.9},
            {"text": "away", "start": 2.2},
            {"text": "three", "start": 2.7},
            {"text": "are", "start": 3.0},
            {"text": "left", "start": 3.3},
        ]
        holds = [0.4, 0.8, 2.4]
        with tempfile.TemporaryDirectory(prefix="vf-leave-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "4", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for frame in ((1280, 720), (720, 1280)):
                dest = root / f"leave-{frame[0]}.mp4"
                render_animated_clip(
                    beat, {"format": "9:16" if frame[1] > frame[0] else "16:9"},
                    label_lang_code="en",
                    holds=holds, still_idx=[0, 1, 2], pages=["a", "b", "c"],
                    audio=audio, dest=dest, cache_dir=root / "cache",
                    captions=False, progress_bar=False, frame=frame, fps=8,
                    words=words,
                )
                silent = max((root / "cache" / "en").glob("*.mp4"), key=lambda p: p.stat().st_mtime)
                early = root / f"early-{frame[0]}.png"
                shot = root / f"leave-{frame[0]}.png"
                duration = float(subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "csv=p=0", str(silent)],
                    text=True,
                ))
                last = max(0, int(duration * 8) - 1)
                for n, path in ((10, early), (last, shot)):
                    subprocess.check_call(
                        ["ffmpeg", "-y", "-i", str(silent),
                         "-vf", f"select=eq(n\\,{n})", "-frames:v", "1", str(path)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                self._assert_inside(early)
                self._assert_inside(shot)
                self._assert_counters_one_row(early, greens=3, golds=2)
                self._assert_counters_one_row(shot, greens=3, golds=0)
                if frame[0] > frame[1]:
                    self._assert_minus_matches_equals(shot)
                self._assert_empty_circles(shot, 2)

        recap = {
            "visual": "animated",
            "scene": "lesson_takeaway",
            "motif": "parts",
            "bonds": [[3, -2]],
            "title_en": "Five stays five?",
            "s1_en": "Five minus two is three.",
            "s2_en": "Three stay.",
            "s3_en": "Two are gone.",
            "s1_zh": "五减二是三。",
            "s2_zh": "剩下三个。",
            "s3_zh": "拿走两个。",
            "s1_zh_hk": "五減二係三。",
            "s2_zh_hk": "剩低三個。",
            "s3_zh_hk": "拿走兩個。",
        }
        with tempfile.TemporaryDirectory(prefix="vf-gone-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "2", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for frame in ((1280, 720), (720, 1280)):
                dest = root / f"gone-{frame[0]}.mp4"
                render_animated_clip(
                    recap, {"format": "9:16" if frame[1] > frame[0] else "16:9"},
                    label_lang_code="en",
                    holds=[0.4, 0.4, 0.5], still_idx=[0, 1, 2], pages=["a", "b", "c"],
                    audio=audio, dest=dest, cache_dir=root / "cache",
                    captions=False, progress_bar=False, frame=frame, fps=8,
                )
                silent = max((root / "cache" / "en").glob("*.mp4"), key=lambda p: p.stat().st_mtime)
                shot = root / f"gone-{frame[0]}.png"
                last = max(0, int(float(subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "csv=p=0", str(silent)],
                    text=True,
                )) * 8) - 1)
                subprocess.check_call(
                    ["ffmpeg", "-y", "-i", str(silent),
                     "-vf", f"select=eq(n\\,{last})", "-frames:v", "1", str(shot)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self._assert_inside(shot)
                self._assert_counters_one_row(shot, greens=3, golds=0)
                self._assert_empty_circles(shot, 2)

    def _assert_empty_circles(self, path, count: int):
        """Empty circles sit on the green row: a cream centre between two strokes."""
        from PIL import Image

        def green(rgb):
            r, g, b = rgb
            return g > 130 and g > r + 45 and g > b + 25

        def cream(rgb):
            r, g, b = rgb
            return abs(r - 247) < 22 and abs(g - 244) < 22 and abs(b - 238) < 22

        gblobs, w, h = self._blobs(path, green)
        self.assertEqual(len(gblobs), 3, path.name)
        diam = max(blob[3] for blob in gblobs)
        mean_y = int(sum(blob[1] for blob in gblobs) / len(gblobs))
        right = max(blob[0] + blob[2] / 2 for blob in gblobs)
        img = Image.open(path).convert("RGB")
        px = img.load()
        dark_runs = []
        x = int(right + diam * 0.25)
        limit = min(w, int(right + diam * (count + 2) * 1.8))
        while x < limit:
            if cream(px[x, mean_y]) or green(px[x, mean_y]):
                x += 1
                continue
            x0 = x
            while x < limit and not cream(px[x, mean_y]) and not green(px[x, mean_y]):
                x += 1
            if x - x0 > diam * 0.45:
                break
            dark_runs.append((x0, x - 1))
        pairs = 0
        used = set()
        for i, (a0, a1) in enumerate(dark_runs):
            if i in used:
                continue
            for j in range(i + 1, len(dark_runs)):
                b0, b1 = dark_runs[j]
                gap = b0 - a1 - 1
                if diam * 0.35 <= gap <= diam * 1.35:
                    mid = (a1 + b0) // 2
                    if cream(px[mid, mean_y]):
                        pairs += 1
                        used.add(i)
                        used.add(j)
                        break
        self.assertGreaterEqual(pairs, count, f"{path.name} strokes {dark_runs} diam {diam:.0f}")

    def test_zero_part_is_a_mat_and_taking_all_leaves_empty_circles(self):
        """Zero is an empty mat. Taking nothing leaves the four. Taking all leaves empty circles."""
        import shutil
        import subprocess
        import tempfile

        from anim import render_animated_clip

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is optional")

        def render(beat, frame, lang, holds, words=None):
            dest = root / f"out-{frame[0]}-{lang}.mp4"
            render_animated_clip(
                beat, {"format": "9:16" if frame[1] > frame[0] else "16:9"},
                label_lang_code=lang,
                holds=holds, still_idx=list(range(len(holds))),
                pages=[str(i) for i in range(len(holds))],
                audio=audio, dest=dest, cache_dir=root / "cache",
                captions=False, progress_bar=False, frame=frame, fps=8,
                words=words,
            )
            silent = max((root / "cache" / lang).glob("*.mp4"), key=lambda p: p.stat().st_mtime)
            duration = float(subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", str(silent)],
                text=True,
            ))
            return silent, max(0, int(duration * 8) - 1)

        def grab(silent, n, path):
            subprocess.check_call(
                ["ffmpeg", "-y", "-i", str(silent),
                 "-vf", f"select=eq(n\\,{n})", "-frames:v", "1", str(path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )

        join = self._beat(0, 4, None, "")
        join["s2_en"] = "Zero. Four."
        join["s2_zh"] = "零，四。"
        join["s2_zh_hk"] = "零，四。"
        stay = self._beat(4, 0, None, "")
        stay["leave"] = "b"
        stay["s3_en"] = "Take away zero. Four are left."
        gone = self._beat(4, 0, None, "")
        gone["leave"] = "a"
        gone["s3_en"] = "Take four away, zero are left."
        words = [
            {"text": "Four", "start": 0.55},
            {"text": "Zero", "start": 0.95},
            {"text": "Take", "start": 1.45},
            {"text": "four", "start": 1.9},
            {"text": "away", "start": 2.2},
            {"text": "zero", "start": 2.7},
            {"text": "are", "start": 3.0},
            {"text": "left", "start": 3.3},
        ]
        with tempfile.TemporaryDirectory(prefix="vf-zero-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "4", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for frame in ((1280, 720), (720, 1280)):
                silent, last = render(join, frame, "en", [0.4, 1.2, 0.6])
                shot = root / f"join-{frame[0]}.png"
                grab(silent, last, shot)
                self._assert_inside(shot)
                self._assert_gold_row(shot, 4)
                self._assert_white_mat(shot)
            added = self._beat(4, 0, None, "")
            for frame in ((1280, 720), (720, 1280)):
                silent, last = render(added, frame, "zh", [0.4, 1.2, 0.6])
                shot = root / f"add-zh-{frame[0]}.png"
                grab(silent, last, shot)
                self._assert_inside(shot)
                self._assert_counters_one_row(shot, greens=4, golds=0)
                self._assert_white_mat(shot)
                # The empty mat's top stroke sits in the usual label band.
                centres = _label_row_centres(shot, clearance=18)
                self.assertTrue(centres, shot.name)
                for row in centres:
                    self.assertGreaterEqual(len(row), 2, shot.name)
                    self.assertLessEqual(max(row) - min(row), 1.0, f"{shot.name} centres {row}")
            for frame in ((1280, 720), (720, 1280)):
                silent, last = render(stay, frame, "en", [0.4, 0.8, 1.6])
                shot = root / f"stay-{frame[0]}.png"
                grab(silent, last, shot)
                self._assert_inside(shot)
                self._assert_counters_one_row(shot, greens=4, golds=0)
                self._assert_white_mat(shot)
                if frame[0] > frame[1]:
                    self._assert_minus_matches_equals(shot)
            for frame in ((1280, 720), (720, 1280)):
                silent, last = render(gone, frame, "en", [0.4, 0.8, 2.4], words=words)
                shot = root / f"all-{frame[0]}.png"
                grab(silent, last, shot)
                self._assert_inside(shot)
                self._assert_no_green(shot)
                self.assertGreaterEqual(self._ring_pairs(shot), 4, shot.name)

    def _assert_gold_row(self, path, count: int):
        def gold(rgb):
            r, g, b = rgb
            return r > 180 and r > g + 15 and g > 90 and b < 150

        blobs, _w, _h = self._blobs(path, gold)
        rounds = [blob for blob in blobs if blob[3] >= 8 and 0.65 <= blob[2] / max(blob[3], 1) <= 1.55]
        self.assertGreaterEqual(len(rounds), count, path.name)
        best = []
        for blob in rounds:
            # The highlight around a one-digit label is nearly square and sits
            # above the row. Counters are the largest cluster on one line.
            group = [
                other for other in rounds
                if abs(other[1] - blob[1]) <= max(8.0, blob[3] * 0.45)
            ]
            if len(group) > len(best):
                best = group
        self.assertEqual(len(best), count, path.name)
        ys = [blob[1] for blob in best]
        diam = max(blob[3] for blob in best)
        self.assertLessEqual(max(ys) - min(ys), max(6.0, diam * 0.35), path.name)

    def _assert_white_mat(self, path):
        def white(rgb):
            r, g, b = rgb
            return r > 248 and g > 248 and b > 248

        blobs, _w, _h = self._blobs(path, white)
        mats = [blob for blob in blobs if blob[2] > 16 and blob[2] > blob[3] * 1.15]
        self.assertGreaterEqual(len(mats), 1, path.name)

    def _assert_no_green(self, path):
        def green(rgb):
            r, g, b = rgb
            return g > 130 and g > r + 45 and g > b + 25

        blobs, _w, _h = self._blobs(path, green)
        self.assertEqual(blobs, [], path.name)

    def _ring_pairs(self, path) -> int:
        """How many cream-centred rings share one horizontal line."""
        from PIL import Image

        def cream(rgb):
            r, g, b = rgb
            return abs(r - 247) < 22 and abs(g - 244) < 22 and abs(b - 238) < 22

        def navy(rgb):
            r, g, b = rgb
            return r < 80 and g < 100 and b < 130 and not cream(rgb)

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()
        best = 0
        for y in range(int(h * 0.30), int(h * 0.72), 2):
            runs = []
            x = 0
            while x < w:
                if not navy(px[x, y]):
                    x += 1
                    continue
                x0 = x
                while x < w and navy(px[x, y]):
                    x += 1
                if 2 <= x - x0 <= 18:
                    runs.append((x0, x - 1))
            pairs = 0
            used = set()
            for i, (a0, a1) in enumerate(runs):
                if i in used:
                    continue
                for j in range(i + 1, min(i + 4, len(runs))):
                    b0, b1 = runs[j]
                    gap = b0 - a1 - 1
                    if 6 <= gap <= 48 and cream(px[(a1 + b0) // 2, y]):
                        pairs += 1
                        used.add(i)
                        used.add(j)
                        break
            best = max(best, pairs)
        return best

    def test_parts_hook_title_fills_the_frame(self):
        """9:16 English hook title stays at the takeaway floor, on two lines, with a full-width motif."""
        import shutil
        import subprocess
        import tempfile

        from anim import render_animated_clip

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is optional")
        beat = {
            "visual": "animated",
            "scene": "lesson_hook",
            "motif": "parts",
            "a": 3,
            "b": 4,
            "title_en": "Make parts before adding",
            "title_zh": "先分开，再加",
            "title_zh_hk": "先分開，再加",
            "s1_en": "What parts make seven?",
            "s1_zh": "七可以分成哪两部分？",
            "s1_zh_hk": "七可以分成邊兩部分？",
        }
        with tempfile.TemporaryDirectory(prefix="vf-hook-") as tmp:
            root = Path(tmp)
            audio = root / "silent.wav"
            subprocess.check_call(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                 "-t", "2", "-c:a", "pcm_s16le", str(audio)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            for frame in ((1280, 720), (720, 1280)):
                dest = root / f"hook-{frame[0]}.mp4"
                render_animated_clip(
                    beat, {"format": "9:16" if frame[1] > frame[0] else "16:9"},
                    label_lang_code="en",
                    holds=[1.2], still_idx=[0], pages=["a"],
                    audio=audio, dest=dest, cache_dir=root / "cache",
                    captions=False, progress_bar=False, frame=frame, fps=8,
                )
                silent = max((root / "cache" / "en").glob("*.mp4"), key=lambda p: p.stat().st_mtime)
                shot = root / f"hook-{frame[0]}.png"
                last = max(0, int(float(subprocess.check_output(
                    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "csv=p=0", str(silent)],
                    text=True,
                )) * 8) - 1)
                subprocess.check_call(
                    ["ffmpeg", "-y", "-i", str(silent),
                     "-vf", f"select=eq(n\\,{last})", "-frames:v", "1", str(shot)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self._assert_hook(shot, frame)

    def _blobs(self, path, pred):
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()
        seen = set()
        blobs = []
        step = 2
        for y in range(0, h, step):
            for x in range(0, w, step):
                if (x, y) in seen or not pred(px[x, y]):
                    continue
                stack = [(x, y)]
                xs, ys = [], []
                while stack:
                    cx, cy = stack.pop()
                    if cx < 0 or cy < 0 or cx >= w or cy >= h or (cx, cy) in seen:
                        continue
                    if not pred(px[cx, cy]):
                        continue
                    seen.add((cx, cy))
                    xs.append(cx)
                    ys.append(cy)
                    stack.extend(((cx + step, cy), (cx - step, cy), (cx, cy + step), (cx, cy - step)))
                if len(xs) < 18:
                    continue
                blobs.append(
                    (sum(xs) / len(xs), sum(ys) / len(ys), max(xs) - min(xs), max(ys) - min(ys))
                )
        return blobs, w, h

    def _assert_counters_one_row(self, path, greens: int, golds: int):
        def green(rgb):
            r, g, b = rgb
            return g > 130 and g > r + 45 and g > b + 25

        def gold(rgb):
            r, g, b = rgb
            return r > 180 and r > g + 15 and g > 90 and b < 150

        gblobs, _w, _h = self._blobs(path, green)
        yblobs, _w, _h = self._blobs(path, gold)
        self.assertEqual(len(gblobs), greens, f"{path.name} green {[(round(b[0]), round(b[1])) for b in gblobs]}")
        ys = [blob[1] for blob in gblobs]
        diam = max(blob[3] for blob in gblobs)
        self.assertLessEqual(max(ys) - min(ys), max(6.0, diam * 0.35), path.name)
        mean_y = sum(ys) / len(ys)
        near = [
            blob for blob in yblobs
            if abs(blob[1] - mean_y) <= max(8.0, diam * 0.45) and blob[3] >= diam * 0.55
        ]
        self.assertEqual(len(near), golds, f"{path.name} gold {[(round(b[0]), round(b[1])) for b in yblobs]}")
        if golds == 0:
            return
        gold_y = [blob[1] for blob in near]
        self.assertLessEqual(max(gold_y) - min(gold_y), max(6.0, diam * 0.35), path.name)
        self.assertLessEqual(abs(sum(gold_y) / len(gold_y) - mean_y), max(6.0, diam * 0.35), path.name)

    def _assert_minus_matches_equals(self, path):
        """The minus is a short horizontal bar as wide as each bar of '='."""
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()

        def navy(x, y):
            r, g, b = px[x, y]
            return r < 80 and g < 100 and b < 140 and (r + g + b) < 260

        seen = set()
        widths = []
        for y in range(h):
            for x in range(w):
                if (x, y) in seen or not navy(x, y):
                    continue
                stack = [(x, y)]
                xs, ys = [], []
                while stack:
                    cx, cy = stack.pop()
                    if cx < 0 or cy < 0 or cx >= w or cy >= h or (cx, cy) in seen or not navy(cx, cy):
                        continue
                    seen.add((cx, cy))
                    xs.append(cx)
                    ys.append(cy)
                    stack.extend(((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)))
                bw = max(xs) - min(xs) + 1
                bh = max(ys) - min(ys) + 1
                # Operator bars only. The cover card and the bracket are much wider.
                if bh <= max(6, int(0.012 * h)) and 0.02 * w <= bw <= 0.08 * w:
                    widths.append(bw)
        self.assertGreaterEqual(len(widths), 3, f"{path.name} operator bars {widths}")
        self.assertGreaterEqual(min(widths), 0.8 * max(widths), f"{path.name} bar widths {widths}")

    def _assert_hook(self, path, frame):
        from PIL import Image

        img = Image.open(path).convert("RGB")
        w, h = img.size
        px = img.load()
        portrait = frame[1] > frame[0]
        floor = (52.0 if portrait else 44.0) * (h / (1920.0 if portrait else 1080.0))

        def text_ink(x, y):
            r, g, b = px[x, y]
            if not (r < 80 and g < 100 and b < 140 and (r + g + b) < 260):
                return False
            for dy in (-4, 0, 4):
                for dx in (-4, 0, 4):
                    xx, yy = x + dx, y + dy
                    if xx < 0 or yy < 0 or xx >= w or yy >= h:
                        continue
                    rr, gg, bb = px[xx, yy]
                    if gg > 120 and gg > rr + 40:
                        return False
                    if rr > 180 and rr > gg + 15 and bb < 150:
                        return False
            return True

        bands = []
        y = 0
        while y < int(h * 0.72):
            xs = [x for x in range(0, w, 2) if text_ink(x, y)]
            if len(xs) >= 8:
                y0 = y
                left, right = min(xs), max(xs)
                while y < int(h * 0.72):
                    xs = [x for x in range(0, w, 2) if text_ink(x, y)]
                    if len(xs) < 8:
                        break
                    left = min(left, min(xs))
                    right = max(right, max(xs))
                    y += 1
                bands.append((y0, y - 1, left, right))
            else:
                y += 1
        # Drop a hairline gap inside one glyph.
        merged = []
        for band in bands:
            if merged and band[0] - merged[-1][1] <= 3:
                prev = merged[-1]
                merged[-1] = (prev[0], band[1], min(prev[2], band[2]), max(prev[3], band[3]))
            else:
                merged.append(band)
        self.assertGreaterEqual(len(merged), 2, f"{path.name} bands {merged}")
        title_bands = sorted(merged, key=lambda band: band[3] - band[2], reverse=True)
        if portrait:
            title_bands = title_bands[:2]
            self.assertGreaterEqual(len(merged), 3, f"{path.name} expected a tag and two title lines {merged}")
        else:
            title_bands = title_bands[:1]
        for band in title_bands:
            self.assertGreaterEqual(band[1] - band[0] + 1, floor - 2, f"{path.name} title {band} floor {floor:.1f}")
        if portrait and len(title_bands) == 2:
            mid_a = (title_bands[0][2] + title_bands[0][3]) / 2
            mid_b = (title_bands[1][2] + title_bands[1][3]) / 2
            self.assertLessEqual(abs(mid_a - mid_b), 8, path.name)
            tag = min(merged, key=lambda band: band[0])
            title_h = min(band[1] - band[0] + 1 for band in title_bands)
            self.assertGreaterEqual(tag[1] - tag[0] + 1, title_h * 0.7, f"{path.name} tag {tag}")
        def coloured(x, y):
            r, g, b = px[x, y]
            green = g > 130 and g > r + 45 and g > b + 25
            gold = r > 180 and r > g + 15 and g > 90 and b < 150 and y > h * 0.2
            return green or gold
        xs = [x for y in range(0, h, 2) for x in range(0, w, 2) if coloured(x, y)]
        self.assertGreater(len(xs), 20, path.name)
        span = max(xs) - min(xs)
        self.assertGreaterEqual(span, int(w * (0.74 if portrait else 0.82)), f"{path.name} motif span {span} of {w}")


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

    def test_drawings_keep_labels_off_the_solid(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        def render(beat, w, h):
            spec = {"scene": "solid_faces", "lang": "en", "labels": labels_for(beat, "en")}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4, 0.5, 0.45])
                scene.render(preview=False)
                return scene

        cases = [
            self._spoken(scene="solid_faces", family="prism", n=4, outline=True),
            self._spoken(scene="solid_faces", family="prism", n=3, turn=90, outline=True, view=True, named=True),
            self._spoken(scene="solid_faces", family="pyramid", n=4, part="L"),
            self._spoken(scene="solid_faces", family="sphere", outline=True),
            self._spoken(scene="solid_faces", family="cylinder"),
            self._spoken(scene="solid_faces", family="cone", outline=True),
        ]
        for beat in cases:
            for size in ((960, 540), (540, 960)):
                scene = render(beat, *size)
                self.assertEqual(len(scene.vf_solids), 1)
                solid = scene.vf_solids[0]
                for tag in scene.vf_tags:
                    self.assertGreater(float(tag.get_height()), 0)
                    self.assertFalse(boxes_overlap(tag, solid), beat.get("family"))
                for left, right in zip(scene.vf_tags, scene.vf_tags[1:]):
                    self.assertFalse(boxes_overlap(left, right), beat.get("family"))
                for outline in scene.vf_outlines:
                    self.assertFalse(boxes_overlap(outline, solid, pad=0.08))
                    for tag in scene.vf_tags:
                        self.assertFalse(
                            boxes_overlap(tag, outline, pad=0.02),
                            (beat.get("family"), size),
                        )
                    trace = outline.vf_trace
                    self.assertGreater(len(list(trace)), 2)
                    for piece in trace:
                        self.assertEqual(piece.__class__.__name__, "Line")
                if beat.get("family") == "sphere":
                    texts = " ".join(str(getattr(tag, "text", "") or "") for tag in scene.vf_tags)
                    self.assertNotIn("B′", texts)
                    self.assertIn("C", texts)
                if beat.get("turn"):
                    self.assertTrue(scene.vf_tags)
                    base = scene.vf_tags[0]
                    self.assertLess(float(base.get_center()[0]), float(solid.get_center()[0]))

        pair = self._spoken(scene="solid_faces", items=[
            {"family": "prism", "n": 5, "outline": True},
            {"family": "pyramid", "n": 5, "outline": True},
        ])
        tall = render(pair, 540, 960)
        self.assertIsNotNone(tall.vf_divider)
        divider_y = float(tall.vf_divider.get_center()[1])
        self.assertGreater(float(tall.vf_cards[0].get_center()[1]), divider_y)
        self.assertLess(float(tall.vf_cards[1].get_center()[1]), divider_y)
        for tag in tall.vf_cards[0].vf_tags:
            self.assertGreater(float(tag.get_bottom()[1]), divider_y)
        for tag in tall.vf_cards[1].vf_tags:
            self.assertLess(float(tag.get_top()[1]), divider_y)
        for card in tall.vf_cards:
            if card.vf_outline is None:
                continue
            for tag in card.vf_tags:
                self.assertFalse(boxes_overlap(tag, card.vf_outline, pad=0.02))

        rounds = self._spoken(scene="solid_faces", items=[
            {"family": "cylinder"},
            {"family": "cone"},
        ])
        cans = render(rounds, 540, 960)
        self.assertEqual(len(cans.vf_solids), 2)
        for card, solid in zip(cans.vf_cards, cans.vf_solids):
            texts = " ".join(str(getattr(tag, "text", "") or "") for tag in card.vf_tags)
            self.assertIn("B", texts)
            self.assertIn("C", texts)
            for tag in card.vf_tags:
                self.assertFalse(boxes_overlap(tag, solid))
        cylinder_text = " ".join(str(getattr(tag, "text", "") or "") for tag in cans.vf_cards[0].vf_tags)
        cone_text = " ".join(str(getattr(tag, "text", "") or "") for tag in cans.vf_cards[1].vf_tags)
        self.assertIn("B′", cylinder_text)
        self.assertNotIn("B′", cone_text)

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

    def test_read_pictures_draw_in_both_frames(self):
        """New pictures stay in the caption box. Omitting read still draws the old trays."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def limits():
            from manim import config
            from mux import caption_safe_top

            ph = int(config.pixel_height)
            pw = int(config.pixel_width)
            portrait = ph > pw
            floor = ((56.0 if portrait else 48.0) * (ph / (1920.0 if portrait else 1080.0))) / (
                ph / float(config.frame_height)
            )
            fh = float(config.frame_height)
            fw = float(config.frame_width)
            safe_px = caption_safe_top(ph)
            bottom = fh / 2 - (safe_px / float(ph)) * fh + 0.12
            top = fh / 2 - 0.28
            return floor, (-fw / 2 + 0.4, fw / 2 - 0.4, bottom, top)

        def render(spec, w, h, lang="en"):
            with tempconfig({
                "pixel_width": w,
                "pixel_height": h,
                "frame_width": 8.0 * w / h,
                "frame_height": 8.0,
                "frame_rate": 8,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                floor, box = limits()
                scene = _make_scene(
                    {"scene": spec["scene"], "lang": lang, "labels": labels_for(spec, lang)},
                    [0.4, 0.4, 0.4],
                )
                scene.render(preview=False)
            return scene, floor, box

        def inside(mob, box):
            left, right, bot, top = box
            return (
                float(mob.get_left()[0]) >= left - 0.08
                and float(mob.get_right()[0]) <= right + 0.08
                and float(mob.get_bottom()[1]) >= bot - 0.08
                and float(mob.get_top()[1]) <= top + 0.08
            )

        def family_text(root):
            found = []
            if str(getattr(root, "text", "") or ""):
                found.append(root)
            for child in getattr(root, "submobjects", []) or []:
                found.extend(family_text(child))
            return found

        def shown(mob):
            return float(getattr(mob, "fill_opacity", 1) or 0) > 0.4 or float(getattr(mob, "stroke_opacity", 0) or 0) > 0.4

        def overlaps(a, b):
            return (
                float(a.get_left()[0]) < float(b.get_right()[0]) - 0.02
                and float(b.get_left()[0]) < float(a.get_right()[0]) - 0.02
                and float(a.get_bottom()[1]) < float(b.get_top()[1]) - 0.02
                and float(b.get_bottom()[1]) < float(a.get_top()[1]) - 0.02
            )

        def in_box(dot, tray):
            return (
                float(tray.get_left()[0]) - 0.02 <= float(dot.get_center()[0]) <= float(tray.get_right()[0]) + 0.02
                and float(tray.get_bottom()[1]) - 0.02 <= float(dot.get_center()[1]) <= float(tray.get_top()[1]) + 0.02
            )

        cases = {
            "plain": self._spoken(scene="share_groups", mode="share", part="left", n=14, d=3),
            "names": self._spoken(scene="share_groups", read="names", mode="group", part="left", n=14, d=3),
            "open": self._spoken(scene="share_groups", read="open", mode="group", part="left", n=14, d=3),
            "none": self._spoken(scene="share_groups", read="names", mode="group", part="left", n=3, d=5),
            "zero": self._spoken(scene="share_groups", read="names", mode="group", part="fair", n=24, d=6),
            "empty": self._spoken(scene="share_groups", read="names", mode="share", part="fair", n=0, d=4),
            "ones": self._spoken(scene="share_groups", read="names", mode="group", part="fair", n=7, d=1),
            "each": self._spoken(scene="share_groups", read="names", mode="share", part="fair", n=7, d=7),
            "check": self._spoken(scene="share_groups", read="check", mode="group", part="left", n=17, d=5),
            "array": self._spoken(scene="share_groups", read="array", mode="group", part="fair", n=12, d=4),
            "pair": self._spoken(scene="share_groups", read="pair", mode="group", n=8, d=2, also=[2, 8]),
            "seats": self._spoken(scene="share_groups", read="seats", mode="group", part="left", n=17, d=5),
        }
        for frame in ((1920, 1080), (1080, 1920)):
            drawn = {}
            floors = {}
            boxes = {}
            for key, spec in cases.items():
                scene, floor, box = render(spec, *frame)
                drawn[key] = scene
                floors[key] = floor
                boxes[key] = box
                self.assertTrue(inside(scene.vf_title, box), (key, frame))
                self.assertTrue(inside(scene.vf_picture, box), (key, frame))
                self.assertTrue(inside(scene.vf_footer, box), (key, frame))
                words = [mob for mob in family_text(scene.vf_footer) + family_text(scene.vf_title) if shown(mob)]
                self.assertTrue(words, (key, frame))
                for mob in words:
                    if str(mob.text) in {"÷", "×", "=", "+", "−"}:
                        self.assertGreater(float(mob.height), float(mob.width) * 0.35, (key, frame, mob.text))
                        continue
                    self.assertGreaterEqual(float(mob.height), floor - 0.02, (key, frame, mob.text))
                for i, a in enumerate(words):
                    for b in words[i + 1:]:
                        self.assertFalse(overlaps(a, b), (key, frame, a.text, b.text))
            plain = drawn["plain"]
            self.assertEqual(getattr(plain, "vf_read", ""), "")
            joined = " ".join(mob.text for mob in family_text(plain))
            self.assertNotIn("remainder", joined.lower())
            counts = [sum(in_box(dot, tray) for dot in plain.vf_dots) for tray in plain.vf_trays]
            self.assertEqual(counts, [4, 4, 4], frame)
            self.assertEqual(len(plain.vf_loose), 2, frame)
            opened = drawn["open"]
            self.assertEqual(len(opened.vf_rings), 4, frame)
            self.assertTrue(all(float(ring.get_stroke_opacity()) > 0.9 for ring in opened.vf_rings), frame)
            def covered(dot, ring):
                return (
                    float(ring.get_left()[0]) <= float(dot.get_center()[0]) <= float(ring.get_right()[0])
                    and float(ring.get_bottom()[1]) <= float(dot.get_center()[1]) <= float(ring.get_top()[1])
                )

            per_ring = [
                sum(covered(dot, ring) for dot in opened.vf_dots)
                for ring in opened.vf_rings
            ]
            self.assertEqual(per_ring, [3, 3, 3, 3], frame)
            self.assertEqual(len(opened.vf_loose), 2, frame)
            self.assertTrue(all(
                not any(covered(dot, ring) for ring in opened.vf_rings)
                for dot in opened.vf_loose
            ), frame)
            empty = drawn["empty"]
            self.assertEqual(len(empty.vf_trays), 4, frame)
            self.assertEqual(empty.vf_dots, [], frame)
            ones = drawn["ones"]
            self.assertEqual(len(ones.vf_rings), 7, frame)
            self.assertEqual([sum(in_box(dot, ring) for dot in ones.vf_dots) for ring in ones.vf_rings], [1] * 7, frame)
            for i, a in enumerate(ones.vf_rings):
                for b in ones.vf_rings[i + 1:]:
                    self.assertFalse(overlaps(a, b), frame)
            self.assertEqual(len(drawn["each"].vf_trays), 7, frame)
            self.assertEqual(len(drawn["array"].vf_dots), 12, frame)
            self.assertEqual(len(drawn["array"].vf_row_rings), 3, frame)
            self.assertEqual(len(drawn["array"].vf_col_rings), 4, frame)
            self.assertTrue(all(float(ring.get_stroke_opacity()) > 0.9 for ring in drawn["array"].vf_rings), frame)
            pair = drawn["pair"]
            self.assertEqual(len(pair.vf_left_dots), 8, frame)
            self.assertEqual(len(pair.vf_right_dots), 2, frame)

            def raw(mob):
                return str(getattr(mob, "original_text", "") or getattr(mob, "text", "") or "")

            if frame[0] > frame[1]:
                self.assertLess(
                    sum(float(dot.get_center()[0]) for dot in pair.vf_left_dots) / 8,
                    sum(float(dot.get_center()[0]) for dot in pair.vf_right_dots) / 2,
                    frame,
                )
                left_edge = max(float(dot.get_center()[0]) for dot in pair.vf_left_dots)
                right_edge = min(float(dot.get_center()[0]) for dot in pair.vf_right_dots)
                self.assertGreater(right_edge, left_edge + 0.3, frame)
            else:
                left_y = sum(float(dot.get_center()[1]) for dot in pair.vf_left_dots) / 8
                right_y = sum(float(dot.get_center()[1]) for dot in pair.vf_right_dots) / 2
                self.assertGreater(left_y, right_y, frame)
                above = [
                    mob for mob in family_text(pair.vf_footer)
                    if "remainder 0" in raw(mob)
                ]
                below = [
                    mob for mob in family_text(pair.vf_footer)
                    if "remainder 2" in raw(mob)
                ]
                self.assertTrue(above, frame)
                self.assertTrue(below, frame)
                fact_y = float(above[0].get_center()[1])
                other_y = float(below[0].get_center()[1])
                div_y = float(pair.vf_divider.get_center()[1])
                self.assertGreater(left_y, fact_y, frame)
                self.assertGreater(fact_y, div_y, frame)
                self.assertGreater(div_y, right_y, frame)
                self.assertGreater(right_y, other_y, frame)
                right_bottom = min(float(dot.get_bottom()[1]) for dot in pair.vf_right_dots)
                fact_top = max(float(mob.get_top()[1]) for mob in below)
                self.assertGreater(right_bottom, fact_top + 0.04, frame)
                for dot in list(pair.vf_left_dots) + list(pair.vf_right_dots):
                    for mob in family_text(pair.vf_footer):
                        if shown(mob):
                            self.assertFalse(overlaps(dot, mob), (frame, raw(mob)))
            for key in ("names", "open", "zero", "pair"):
                lines = [raw(mob) for mob in family_text(drawn[key].vf_footer)]
                self.assertFalse(any(line.rstrip().endswith("= 4") or line.rstrip().endswith("= 3") for line in lines), (key, frame, lines))
                self.assertFalse(any(line in {"remainder 2", "2 remainder", "remainder 0", "0 remainder"} for line in lines), (key, frame, lines))
            seats = drawn["seats"]
            self.assertGreaterEqual(float(seats.vf_extra_box.get_fill_opacity()), 0.9, frame)
            seated = [
                sum(in_box(dot, tray) for dot in seats.vf_dots)
                for tray in seats.vf_trays
            ]
            self.assertEqual(seated, [5, 5, 5], frame)
            self.assertEqual(sum(in_box(dot, seats.vf_extra_box) for dot in seats.vf_dots), 2, frame)
            def wording(mob):
                return str(getattr(mob, "original_text", "") or getattr(mob, "text", "") or "")

            seat_words = " ".join(wording(mob) for mob in family_text(seats.vf_footer) + family_text(seats.vf_title))
            self.assertIn("4 tables", seat_words)
            self.assertIn("17 ÷ 5 = 3 remainder 2", seat_words)
            zh_names, _, _ = render(cases["names"], *frame, "zh")
            zh_joined = "".join(wording(mob) for mob in family_text(zh_names.vf_footer))
            self.assertIn("14÷3=4余2", zh_joined)
            self.assertNotIn("2余数", zh_joined)
            self.assertNotIn("余2", zh_joined.replace("14÷3=4余2", ""))
            check_words = " ".join(
                wording(mob) for mob in family_text(drawn["check"].vf_footer) + family_text(drawn["check"].vf_title)
            )
            self.assertIn("×", check_words)
            self.assertIn("=", check_words)
            zh, zh_floor, _zh_box = render(cases["check"], *frame, "zh")
            zh_face = family_text(zh.vf_title) + family_text(zh.vf_footer)
            zh_ops = [mob for mob in zh_face if str(getattr(mob, "text", "")) in {"×", "=", "+", "÷"}]
            self.assertTrue(zh_ops, frame)
            self.assertIn("×", " ".join(wording(mob) for mob in zh_face))
            for mob in zh_ops:
                self.assertGreater(float(mob.width), float(mob.height) * 0.35, (frame, mob.text))
                self.assertLess(float(mob.height), zh_floor * 1.15, (frame, mob.text))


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

    def test_drawings_keep_the_opening_and_the_labels(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from angle_draw import measure_opening, measure_radius, reference_headings, side_heading, side_length
        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        def render(beat, w, h):
            spec = {"scene": "shape_angle", "lang": "en", "labels": labels_for(beat, "en")}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4, 0.5, 0.45])
                scene.render(preview=False)
                return scene

        def near(value, expected, tol=8):
            self.assertLess(abs(value - expected), tol, (value, expected))

        def fits(group):
            arms = reference_headings(group)
            self.assertEqual(len(arms), 2)
            rays = [side_heading(group, 0), side_heading(group, 1)]
            matched = 0
            for arm in arms:
                gaps = [abs(math.degrees(math.atan2(math.sin(arm - ray), math.cos(arm - ray)))) for ray in rays]
                if min(gaps) < 10:
                    matched += 1
            return matched

        import math

        hinge = render(self._spoken(scene="shape_angle", mode="hinge", a=60, len=95, title_en="Open"), 960, 540)
        near(measure_opening(hinge.vf_angles[0]), 60)
        same = self._spoken(
            scene="shape_angle", mode="pair", a=60, b=60, turn=120, lengths=[65, 110], title_en="Same",
        )
        wide = render(same, 960, 540)
        tall = render(same, 540, 960)
        for scene in (wide, tall):
            openings = [measure_opening(angle) for angle in scene.vf_angles]
            near(openings[0], 60)
            near(openings[1], 60)
            radii = [measure_radius(angle) for angle in scene.vf_angles]
            self.assertLess(abs(radii[0] - radii[1]) / max(radii), 0.08)
            short = side_length(scene.vf_angles[0], 0)
            long = side_length(scene.vf_angles[1], 0)
            self.assertGreater(long, short * 1.35)
        self.assertIsNotNone(tall.vf_divider)
        divider_y = float(tall.vf_divider.get_center()[1])
        self.assertGreater(float(tall.vf_angles[0].get_center()[1]), divider_y)
        self.assertLess(float(tall.vf_angles[1].get_center()[1]), divider_y)
        for label in tall.vf_labels:
            self.assertFalse(boxes_overlap(label, tall.vf_divider))
        for left, right in zip(tall.vf_labels, tall.vf_labels[1:]):
            self.assertFalse(boxes_overlap(left, right))

        over = render(self._spoken(
            scene="shape_angle", mode="pair", a=125, b=55, turn=30,
            lengths=[70, 110], overlay=True, title_en="Short",
        ), 540, 960)
        near(measure_opening(over.vf_angles[0]), 125)
        near(measure_opening(over.vf_angles[1]), 55)
        self.assertLess(side_length(over.vf_angles[0], 0), side_length(over.vf_angles[1], 0))
        gap = over.vf_angles[0].vf_dot.get_center() - over.vf_angles[1].vf_dot.get_center()
        self.assertLess(float(gap[0] ** 2 + gap[1] ** 2) ** 0.5, 0.35)
        self.assertNotEqual(over.vf_angles[0].vf_color, over.vf_angles[1].vf_color)

        equal = render(self._spoken(
            scene="shape_angle", mode="pair", a=90, b=90, turn=135,
            lengths=[70, 110], overlay=True, title_en="Equal",
        ), 960, 540)
        for index in (0, 1):
            delta = side_heading(equal.vf_angles[0], index) - side_heading(equal.vf_angles[1], index)
            near(abs(math.degrees(math.atan2(math.sin(delta), math.cos(delta)))), 0, tol=12)
        self.assertGreater(
            side_length(equal.vf_angles[1], 0),
            side_length(equal.vf_angles[0], 0) * 1.2,
        )

        upright = render(self._spoken(
            scene="shape_angle", mode="one", a=90, len=100, reference=True, title_en="Fit",
        ), 960, 540)
        near(measure_opening(upright.vf_angles[0]), 90)
        self.assertEqual(fits(upright.vf_angles[0]), 2)

        tilted = render(self._spoken(
            scene="shape_angle", mode="one", a=90, turn=135, len=90, reference=True, title_en="Tilt",
        ), 540, 960)
        near(measure_opening(tilted.vf_angles[0]), 90)
        self.assertEqual(fits(tilted.vf_angles[0]), 2)
        for index in (0, 1):
            heading = abs(math.degrees(side_heading(tilted.vf_angles[0], index))) % 180
            level = min(heading, 180 - heading)
            self.assertGreater(level, 20)

        miss = render(self._spoken(
            scene="shape_angle", mode="one", a=120, turn=20, len=100, reference=True, title_en="Miss",
        ), 960, 540)
        near(measure_opening(miss.vf_angles[0]), 120)
        self.assertLess(fits(miss.vf_angles[0]), 2)

        kinds = render(self._spoken(
            scene="shape_angle", mode="kinds", openings=[45, 90, 130],
            lengths=[80, 120, 70], title_en="Kinds",
        ), 540, 960)
        for angle, expected in zip(kinds.vf_angles, (45, 90, 130)):
            near(measure_opening(angle), expected, tol=10)
        self.assertEqual(fits(kinds.vf_angles[1]), 2)
        self.assertIsNotNone(kinds.vf_divider)
        for label in kinds.vf_labels:
            for angle in kinds.vf_angles:
                for parts in angle.vf_sides:
                    for ray in parts:
                        self.assertFalse(boxes_overlap(label, ray), "label on a side")
            for other in kinds.vf_labels:
                if other is not label:
                    self.assertFalse(boxes_overlap(label, other))

        marks = self._spoken(scene="shape_line", part="marks", n=3, title_en="Points")
        spec = {"scene": "shape_line", "lang": "en", "labels": labels_for(marks, "en")}
        cfg = {
            "pixel_width": 960, "pixel_height": 540,
            "frame_width": 8.0 * 960 / 540, "frame_height": 8.0,
            "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
        }
        with tempconfig(cfg):
            line = _make_scene(spec, [0.4, 0.5, 0.45])
            line.render(preview=False)
        self.assertEqual(len(line.vf_dots), 3)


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

    def test_drawings_keep_the_right_angle_and_the_names(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        import math

        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        def length(line):
            dx = float(line.get_end()[0] - line.get_start()[0])
            dy = float(line.get_end()[1] - line.get_start()[1])
            return math.hypot(dx, dy)

        def heading(line):
            dx = float(line.get_end()[0] - line.get_start()[0])
            dy = float(line.get_end()[1] - line.get_start()[1])
            return math.atan2(dy, dx)

        def undirected_gap(left, right):
            delta = abs(heading(left) - heading(right)) % math.pi
            return min(delta, math.pi - delta)

        def near_deg(value, expected, tol=8):
            gap = abs(math.degrees(math.atan2(math.sin(value - expected), math.cos(value - expected))))
            self.assertLess(gap, tol, (math.degrees(value), expected))

        def render(scene_name, beat, w, h, lang="en"):
            spec = {"scene": scene_name, "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4, 0.5, 0.45])
                scene.render(preview=False)
                return scene

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def misses(label, line, pad=0.02):
            return not _segment_hits_box(
                float(line.get_start()[0]), float(line.get_start()[1]),
                float(line.get_end()[0]), float(line.get_end()[1]),
                float(label.get_left()[0]) - pad, float(label.get_right()[0]) + pad,
                float(label.get_bottom()[1]) - pad, float(label.get_top()[1]) + pad,
            )

        def assert_floor(scene, w, h):
            portrait = h > w
            # The floor is 48px at 1080p and 56px on a 1920-tall 9:16 frame.
            floor = 56.0 * (h / 1920.0) if portrait else 48.0 * (h / 1080.0)
            unit = h / 8.0
            for label in scene.vf_labels:
                pixels = float(label.height) * unit
                self.assertGreaterEqual(pixels, floor * 0.90, (label_text(label), pixels, floor))

        def assert_no_measure(scene):
            blob = "".join(label_text(label) for label in scene.vf_labels)
            self.assertNotIn("°", blob)
            self.assertFalse(any(ch.isdigit() for ch in blob), blob)

        # 540p keeps a full-size caption chip, so the picture is squeezed
        # below the type floor. 720p still fits the same drawings.
        for w, h in ((1280, 720), (720, 1280)):
            cross = render("shape_perp", self._spoken(
                scene="shape_perp", mode="cross", turn=35, reference=True, title_en="Cross",
            ), w, h)
            self.assertAlmostEqual(math.degrees(undirected_gap(cross.vf_lines[0], cross.vf_lines[1])), 90, delta=6)
            for line in cross.vf_lines:
                raw = abs(heading(line)) % math.pi
                level = min(raw, abs(raw - math.pi / 2), math.pi - raw)
                self.assertGreater(math.degrees(level), 18)
            arms = cross.vf_reference.vf_arms
            matched = 0
            for arm in arms:
                if any(math.degrees(undirected_gap(arm, line)) < 12 for line in cross.vf_lines):
                    matched += 1
            self.assertEqual(matched, 2)
            self.assertLess(length(arms[0]), length(cross.vf_lines[0]) * 0.45)
            fills = []
            for piece in cross.vf_reference.get_family():
                try:
                    fills.append(float(piece.get_fill_opacity()))
                except Exception:
                    continue
            self.assertGreater(max(fills or [0.0]), 0.5)

            built = render("shape_perp", self._spoken(
                scene="shape_perp", mode="off", title_en="Off",
            ), w, h)
            corner = built.vf_tool.vf_corner_dot.get_center()
            base = built.vf_lines[0]
            self.assertLess(abs(float(corner[1]) - float(base.get_center()[1])), 0.12)
            edge = built.vf_tool.vf_edge
            point = built.vf_points[0].get_center()
            self.assertLess(abs(float(point[0]) - float(edge.get_center()[0])), 0.12)
            self.assertGreater(float(point[1]), float(corner[1]) + 0.2)
            self.assertLess(float(point[1]), float(edge.get_end()[1]) + 0.05)
            for label in built.vf_labels:
                for line in built.vf_lines:
                    self.assertTrue(misses(label, line), label_text(label))
            assert_floor(built, w, h)
            assert_no_measure(built)

            far = render("shape_distance", self._spoken(
                scene="shape_distance", part="compare", foot=1, turn=0, title_en="Compare",
            ), w, h)
            perp_len = length(far.vf_perp)
            self.assertGreater(min(length(slope) for slope in far.vf_slopes), perp_len * 1.4)
            self.assertAlmostEqual(math.degrees(undirected_gap(far.vf_perp, far.vf_lines[0])), 90, delta=6)
            for label in far.vf_labels:
                for line in far.vf_lines:
                    self.assertTrue(misses(label, line), label_text(label))
            assert_floor(far, w, h)
            assert_no_measure(far)

            spun = render("shape_distance", self._spoken(
                scene="shape_distance", part="spin", foot=2, turn=90, reference=True, title_en="Spin",
            ), w, h)
            self.assertAlmostEqual(math.degrees(undirected_gap(spun.vf_perp, spun.vf_lines[0])), 90, delta=6)
            self.assertGreater(min(length(slope) for slope in spun.vf_slopes), length(spun.vf_perp) * 1.4)
            mark = length(spun.vf_reference.vf_arms[0])
            self.assertLess(mark, length(spun.vf_perp) * 0.45)
            for label in spun.vf_labels:
                for line in spun.vf_lines:
                    self.assertTrue(misses(label, line), label_text(label))
            figure_top = max(float(mob.get_top()[1]) for mob in list(spun.vf_labels) + list(spun.vf_lines))
            self.assertLess(figure_top, float(spun.vf_title.get_bottom()[1]) - 0.04)
            for left, right in zip(spun.vf_labels, spun.vf_labels[1:]):
                self.assertFalse(boxes_overlap(left, right, pad=0.04), (label_text(left), label_text(right)))
            assert_floor(spun, w, h)

            rose = render("shape_compass", self._spoken(
                scene="shape_compass", mode="rose", part="turn", turn=1, title_en="Rose",
            ), w, h, lang="en")
            hub = rose.vf_hub.get_center()
            expect = (0.0, -math.pi / 2, math.pi, math.pi / 2)
            for (letter, name), aim in zip(rose.vf_pairs, expect):
                delta = letter.get_center() - hub
                near_deg(math.atan2(float(delta[1]), float(delta[0])), aim, tol=12)
                letter_d = math.hypot(float(delta[0]), float(delta[1]))
                name_d = math.hypot(*(float(v) for v in (name.get_center() - hub)[:2]))
                self.assertGreater(name_d, letter_d + 0.05)
                own = math.hypot(*(float(v) for v in (name.get_center() - letter.get_center())[:2]))
                for other, _other_name in rose.vf_pairs:
                    if other is letter:
                        continue
                    away = math.hypot(*(float(v) for v in (name.get_center() - other.get_center())[:2]))
                    self.assertLess(own, away)
                self.assertTrue(misses(letter, rose.vf_north.vf_shaft))
                self.assertTrue(misses(name, rose.vf_north.vf_shaft))
            north = rose.vf_north.vf_shaft
            near_deg(heading(north), 0.0, tol=12)
            self.assertGreater(length(north), 0.4)
            assert_floor(rose, w, h)
            assert_no_measure(rose)
            for letter, name in rose.vf_pairs:
                self.assertFalse(boxes_overlap(letter, name, pad=0.05))
            for label in rose.vf_labels:
                for line in rose.vf_lines:
                    self.assertTrue(misses(label, line), label_text(label))
            for left, right in zip(rose.vf_labels, rose.vf_labels[1:]):
                self.assertFalse(boxes_overlap(left, right))

            zh = render("shape_compass", self._spoken(
                scene="shape_compass", mode="rose", part="names", turn=0, title_en="Names",
            ), w, h, lang="zh")
            texts = [label_text(label) for label in zh.vf_labels]
            for word in ("N", "E", "S", "W", "北", "东", "南", "西"):
                self.assertIn(word, texts)
            up = zh.vf_pairs[0][0].get_center() - zh.vf_hub.get_center()
            near_deg(math.atan2(float(up[1]), float(up[0])), math.pi / 2, tol=12)
            assert_floor(zh, w, h)

            page = render("shape_compass", self._spoken(
                scene="shape_compass", mode="map", part="turn", direction=0, turn=1, title_en="Map",
            ), w, h)
            top = page.vf_page_top
            self.assertLess(abs(float(top.get_end()[1] - top.get_start()[1])), 0.08)
            self.assertGreater(float(top.get_center()[1]), float(page.vf_o.get_center()[1]))
            near_deg(heading(page.vf_north.vf_shaft), 0.0, tol=12)
            step = page.vf_p.get_center() - page.vf_o.get_center()
            near_deg(math.atan2(float(step[1]), float(step[0])), heading(page.vf_north.vf_shaft), tol=12)
            self.assertGreater(float(step[0]), 0.25)
            for label in page.vf_labels:
                self.assertTrue(misses(label, page.vf_north.vf_shaft), label_text(label))
                self.assertTrue(misses(label, page.vf_lines[1]), label_text(label))
            # The gold edge is the top of the page. N stays under it.
            self.assertLess(
                float(page.vf_north_label.get_top()[1]),
                float(top.get_center()[1]) - 0.04,
            )
            letters = [label for label in page.vf_labels if label_text(label) in {"O", "P", "N"}]
            for left, right in zip(letters, letters[1:]):
                self.assertFalse(boxes_overlap(left, right, pad=0.04), (label_text(left), label_text(right)))
            assert_floor(page, w, h)
            assert_no_measure(page)

            east = render("shape_compass", self._spoken(
                scene="shape_compass", mode="map", part="model", direction=1, turn=1, title_en="East",
            ), w, h)
            near_deg(heading(east.vf_north.vf_shaft), 0.0, tol=12)
            step = east.vf_p.get_center() - east.vf_o.get_center()
            gap = heading(east.vf_north.vf_shaft) - math.atan2(float(step[1]), float(step[0]))
            near_deg(gap, math.pi / 2, tol=14)
            self.assertLess(float(step[1]), -0.25)
            self.assertLess(
                float(east.vf_north_label.get_top()[1]),
                float(east.vf_page_top.get_center()[1]) - 0.04,
            )
            kept = [label for label in east.vf_labels if label_text(label) in {"O", "P", "N"}]
            for left, right in zip(kept, kept[1:]):
                self.assertFalse(boxes_overlap(left, right, pad=0.04), (label_text(left), label_text(right)))
            faded = [label for label in east.vf_labels if label_text(label) in {"E", "S", "W"}]
            self.assertGreaterEqual(len(faded), 3)
            for label in faded:
                self.assertLess(float(label.get_fill_opacity()), 0.15)
            assert_floor(east, w, h)

    def test_opt_in_direction_pictures_keep_the_old_ones_still(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        import math

        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render(beat, w, h, lang="en"):
            spec = {"scene": beat["scene"], "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4, 0.5, 0.45])
                scene.render(preview=False)
                return scene

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def heading(line):
            dx = float(line.get_end()[0] - line.get_start()[0])
            dy = float(line.get_end()[1] - line.get_start()[1])
            return math.atan2(dy, dx)

        def near_deg(value, expected, tol=12):
            gap = abs(math.degrees(math.atan2(math.sin(value - expected), math.cos(value - expected))))
            self.assertLess(gap, tol, (math.degrees(value), expected))

        def centre(mob):
            point = mob.get_center()
            return (float(point[0]), float(point[1]))

        def misses(label, line, pad=0.02):
            return not _segment_hits_box(
                float(line.get_start()[0]), float(line.get_start()[1]),
                float(line.get_end()[0]), float(line.get_end()[1]),
                float(label.get_left()[0]) - pad, float(label.get_right()[0]) + pad,
                float(label.get_bottom()[1]) - pad, float(label.get_top()[1]) + pad,
            )

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        for w, h in ((1280, 720), (720, 1280)):
            plain = render(self._spoken(
                scene="shape_compass", mode="map", part="start", direction=1, turn=0,
                title_en="East",
            ), w, h)
            swapped = render(self._spoken(
                scene="shape_compass", mode="map", part="start", direction=1, turn=0,
                reverse=True, title_en="West",
            ), w, h)
            near_deg(heading(plain.vf_north.vf_shaft), math.pi / 2, tol=12)
            step = plain.vf_p.get_center() - plain.vf_o.get_center()
            self.assertGreater(float(step[0]), 0.35)
            self.assertLess(abs(float(step[1])), 0.2)
            same = swapped.vf_p.get_center() - swapped.vf_o.get_center()
            self.assertAlmostEqual(float(step[0]), float(same[0]), delta=0.05)
            self.assertAlmostEqual(float(step[1]), float(same[1]), delta=0.05)
            self.assertLess(math.dist(centre(plain.vf_ring), centre(plain.vf_o)), 0.12)
            self.assertLess(math.dist(centre(swapped.vf_ring), centre(swapped.vf_p)), 0.12)
            self.assertLess(float(plain.vf_ring.get_fill_opacity()), 0.05)
            self.assertGreater(float(plain.vf_ring.get_stroke_opacity()), 0.8)
            self.assertGreater(math.dist(centre(plain.vf_finger), centre(plain.vf_o)), 0.2)
            self.assertGreater(math.dist(centre(swapped.vf_finger), centre(swapped.vf_p)), 0.2)
            self.assertGreater(float(plain.vf_finger.get_fill_opacity()), 0.8)
            self.assertGreater(float(swapped.vf_finger.get_fill_opacity()), 0.8)
            for scene in (plain, swapped):
                self.assertLess(
                    float(scene.vf_north_label.get_top()[1]),
                    float(scene.vf_page_top.get_center()[1]) - 0.04,
                )
                for label in scene.vf_labels:
                    self.assertTrue(misses(label, scene.vf_north.vf_shaft), label_text(label))
                    self.assertTrue(misses(label, scene.vf_lines[1]), label_text(label))
                letters = [label for label in scene.vf_labels if label_text(label) in {"O", "P", "N"}]
                for left, right in zip(letters, letters[1:]):
                    self.assertFalse(boxes_overlap(left, right, 0.03))

            turned = render(self._spoken(
                scene="shape_compass", mode="map", part="start", direction=1, turn=3,
                reverse=True, title_en="Turned",
            ), w, h)
            near_deg(heading(turned.vf_north.vf_shaft), math.pi, tol=14)
            risen = turned.vf_p.get_center() - turned.vf_o.get_center()
            self.assertGreater(float(risen[1]), 0.35)
            self.assertLess(abs(float(risen[0])), 0.25)
            self.assertLess(math.dist(centre(turned.vf_ring), centre(turned.vf_p)), 0.15)
            self.assertLess(
                float(turned.vf_north_label.get_top()[1]),
                float(turned.vf_page_top.get_center()[1]) - 0.02,
            )
            for label in turned.vf_labels:
                self.assertTrue(misses(label, turned.vf_north.vf_shaft), label_text(label))

            faced = render(self._spoken(
                scene="shape_compass", mode="rose", part="face", facing=0, turn=0,
                title_en="Face",
            ), w, h)
            near_deg(heading(faced.vf_north.vf_shaft), math.pi / 2, tol=12)
            near_deg(heading(faced.vf_facing.vf_shaft), math.pi, tol=14)
            self.assertLess(
                math.hypot(
                    float(faced.vf_facing.vf_shaft.get_end()[0] - faced.vf_facing.vf_shaft.get_start()[0]),
                    float(faced.vf_facing.vf_shaft.get_end()[1] - faced.vf_facing.vf_shaft.get_start()[1]),
                ),
                math.hypot(
                    float(faced.vf_north.vf_shaft.get_end()[0] - faced.vf_north.vf_shaft.get_start()[0]),
                    float(faced.vf_north.vf_shaft.get_end()[1] - faced.vf_north.vf_shaft.get_start()[1]),
                ) * 0.85,
            )
            texts = [label_text(label) for label in faced.vf_labels]
            for word in ("N", "E", "S", "W", "North", "East", "South", "West"):
                self.assertIn(word, texts)
            for label in faced.vf_labels:
                self.assertTrue(misses(label, faced.vf_facing.vf_shaft), label_text(label))
                self.assertTrue(misses(label, faced.vf_north.vf_shaft), label_text(label))

            outward = render(self._spoken(
                scene="shape_compass", mode="route", part="out", title_en="Out",
            ), w, h)
            back = render(self._spoken(
                scene="shape_compass", mode="route", part="back", title_en="Back",
            ), w, h)
            near_deg(heading(outward.vf_north.vf_shaft), math.pi / 2, tol=12)
            self.assertGreater(float(outward.vf_a.get_center()[1] - outward.vf_o.get_center()[1]), 0.4)
            self.assertLess(abs(float(outward.vf_a.get_center()[0] - outward.vf_o.get_center()[0])), 0.15)
            self.assertGreater(float(outward.vf_b.get_center()[0] - outward.vf_a.get_center()[0]), 0.4)
            self.assertLess(abs(float(outward.vf_b.get_center()[1] - outward.vf_a.get_center()[1])), 0.15)
            for name in ("vf_o", "vf_a", "vf_b"):
                self.assertLess(
                    math.dist(centre(getattr(outward, name)), centre(getattr(back, name))),
                    0.08,
                )
            near_deg(heading(outward.vf_outbound[0].vf_shaft), math.pi / 2, tol=12)
            near_deg(heading(outward.vf_outbound[1].vf_shaft), 0.0, tol=12)
            near_deg(heading(back.vf_return[0].vf_shaft), math.pi, tol=12)
            near_deg(heading(back.vf_return[1].vf_shaft), -math.pi / 2, tol=12)
            for mob in outward.vf_return:
                self.assertLess(float(mob.get_fill_opacity()) + float(getattr(mob.vf_shaft, "get_stroke_opacity", lambda: 1)()), 0.2)
            self.assertGreater(float(back.vf_return[0].vf_shaft.get_stroke_opacity()), 0.8)
            names = [label_text(label) for label in outward.vf_labels]
            for word in ("O", "A", "B", "N"):
                self.assertIn(word, names)
            for scene in (outward, back):
                self.assertLess(
                    float(scene.vf_north_label.get_top()[1]),
                    float(scene.vf_page_top.get_center()[1]) - 0.02,
                )
                for label in scene.vf_labels:
                    for line in (scene.vf_outbound[0].vf_shaft, scene.vf_outbound[1].vf_shaft):
                        self.assertTrue(misses(label, line), label_text(label))
                letters = [label for label in scene.vf_labels if label_text(label) in {"O", "A", "B", "N"}]
                for index, left in enumerate(letters):
                    self.assertTrue(misses(left, scene.vf_north.vf_shaft), label_text(left))
                    for right in letters[index + 1:]:
                        self.assertFalse(
                            boxes_overlap(left, right, 0.08),
                            (label_text(left), label_text(right), w, h),
                        )
                for label in scene.vf_labels:
                    for line in (scene.vf_return[0].vf_shaft, scene.vf_return[1].vf_shaft):
                        self.assertTrue(misses(label, line), label_text(label))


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
        import math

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

    def test_pictures_keep_the_segment_and_the_corners(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        import math

        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render(beat, w, h, lang="en"):
            spec = {"scene": beat["scene"], "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.45, 0.5, 0.55])
                scene.render(preview=False)
                return scene

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def misses(label, line, pad=0.02):
            return not _segment_hits_box(
                float(line.get_start()[0]), float(line.get_start()[1]),
                float(line.get_end()[0]), float(line.get_end()[1]),
                float(label.get_left()[0]) - pad, float(label.get_right()[0]) + pad,
                float(label.get_bottom()[1]) - pad, float(label.get_top()[1]) + pad,
            )

        def line_length(line):
            return math.dist(line.get_start(), line.get_end())

        def lines_of(group):
            found = []
            for piece in group.get_family():
                if piece.submobjects:
                    continue
                try:
                    start, end = piece.get_start(), piece.get_end()
                except Exception:
                    continue
                if math.dist(start, end) > 0.05:
                    found.append(piece)
            return found

        for w, h in ((1280, 720), (720, 1280)):
            join = render(self._spoken(
                scene="shape_line", part="links", straight=0, turn=0, story="join", title_en="Join",
            ), w, h)
            short = render(self._spoken(
                scene="shape_line", part="links", straight=1, turn=45, story="short", title_en="Short",
            ), w, h)
            tilt = render(self._spoken(
                scene="shape_line", part="links", straight=2, turn=90, story="tilt", title_en="Tilt",
            ), w, h)
            for scene, which in ((join, 0), (short, 1), (tilt, 2)):
                self.assertEqual(scene.vf_which, which)
                names = {label_text(label) for label in scene.vf_labels}
                for word in ("A", "B", "C", "P", "Q"):
                    self.assertIn(word, names, (which, w, h))
                straight = line_length(scene.vf_straight)
                others = [line_length(line) for line in lines_of(scene.vf_paths[1])]
                curve = sum(line_length(line) for line in lines_of(scene.vf_paths[2]))
                bent = sum(others)
                self.assertLess(straight, bent - 0.05, (which, w, h))
                self.assertLess(straight, curve - 0.05, (which, w, h))
                named = [
                    label for label in scene.vf_labels
                    if label_text(label) in {"A", "B", "C", "P", "Q"}
                ]
                for label in named:
                    for line in lines_of(scene.vf_paths[0]) + lines_of(scene.vf_paths[1]) + lines_of(scene.vf_paths[2]):
                        self.assertTrue(misses(label, line), (label_text(label), which, w, h))
                for left_i, left in enumerate(named):
                    for right in named[left_i + 1:]:
                        self.assertFalse(
                            float(left.get_right()[0]) > float(right.get_left()[0]) - 0.02
                            and float(right.get_right()[0]) > float(left.get_left()[0]) - 0.02
                            and float(left.get_top()[1]) > float(right.get_bottom()[1]) - 0.02
                            and float(right.get_top()[1]) > float(left.get_bottom()[1]) - 0.02,
                            (label_text(left), label_text(right), which, w, h),
                        )
            self.assertAlmostEqual(line_length(join.vf_straight), line_length(short.vf_straight), delta=0.08)
            self.assertAlmostEqual(line_length(join.vf_straight), line_length(tilt.vf_straight), delta=0.08)
            self.assertIsNotNone(short.vf_bars)
            bar_widths = sorted(float(row.width) for row in short.vf_bars)
            self.assertGreater(bar_widths[-1] - bar_widths[0], 0.15)

            square = render(self._spoken(
                scene="flat_shape", part="check", w=110, h=110, a=90, labels=True, checks=True,
                title_en="Square",
            ), w, h)
            bigger = render(self._spoken(
                scene="flat_shape", part="check", w=130, h=130, a=90, turn=45, labels=True, checks=True,
                title_en="Bigger",
            ), w, h)
            square_len = line_length(square.vf_lines[0])
            bigger_len = line_length(bigger.vf_lines[0])
            self.assertAlmostEqual(bigger_len / square_len, 130 / 110, delta=0.08)
            for scene in (square, bigger):
                lengths = [line_length(line) for line in scene.vf_lines]
                self.assertLess(max(lengths) - min(lengths), 0.05)
                self.assertEqual(len(scene.vf_checks), 4)
                letters = {label_text(label): label for label in scene.vf_labels}
                for word in "ABCD":
                    self.assertIn(word, letters)
                for label in letters.values():
                    for line in scene.vf_lines:
                        self.assertTrue(misses(label, line), (label_text(label), w, h))
                    for group in scene.vf_ticks:
                        for mark in group:
                            self.assertTrue(misses(label, mark), (label_text(label), w, h))
                    for check in scene.vf_checks:
                        for edge in lines_of(check):
                            self.assertTrue(misses(label, edge, 0.0), (label_text(label), w, h))
                placed = list(letters.values())
                for left_i, left in enumerate(placed):
                    for right in placed[left_i + 1:]:
                        self.assertFalse(
                            float(left.get_right()[0]) > float(right.get_left()[0]) - 0.02
                            and float(right.get_right()[0]) > float(left.get_left()[0]) - 0.02
                            and float(left.get_top()[1]) > float(right.get_bottom()[1]) - 0.02
                            and float(right.get_top()[1]) > float(left.get_bottom()[1]) - 0.02,
                            (label_text(left), label_text(right), w, h),
                        )

            rect = render(self._spoken(
                scene="flat_shape", part="check", w=150, h=75, a=90, labels=True, checks=True,
                title_en="Rectangle",
            ), w, h)
            rect_turn = render(self._spoken(
                scene="flat_shape", part="check", w=150, h=75, a=90, turn=110, labels=True, checks=True,
                title_en="Turned",
            ), w, h)
            for scene in (rect, rect_turn):
                lengths = [line_length(line) for line in scene.vf_lines]
                self.assertAlmostEqual(lengths[0], lengths[2], delta=0.05)
                self.assertAlmostEqual(lengths[1], lengths[3], delta=0.05)
                self.assertGreater(abs(lengths[0] - lengths[1]), 0.2)
                self.assertEqual(len(scene.vf_checks), 4)
            self.assertAlmostEqual(line_length(rect.vf_lines[0]), line_length(rect_turn.vf_lines[0]), delta=0.08)

            adjacent = render(self._spoken(
                scene="flat_shape", part="sides", w=140, h=90, a=65, highlight=[0, 1], also=[3],
                labels=True, title_en="Adjacent",
            ), w, h)
            opposite = render(self._spoken(
                scene="flat_shape", part="sides", w=140, h=90, a=65, turn=70,
                highlight=[0, 2], also=[1, 3], labels=True, title_en="Opposite",
            ), w, h)
            self.assertTrue(_same_turn(
                [tuple(float(v) for v in line.get_center()[:2]) for line in adjacent.vf_lines],
                [tuple(float(v) for v in line.get_center()[:2]) for line in opposite.vf_lines],
                70,
                tol=0.12,
            ))
            def shares_end(left, right):
                ends_a = (left.get_start(), left.get_end())
                ends_b = (right.get_start(), right.get_end())
                return any(math.dist(a, b) < 0.08 for a in ends_a for b in ends_b)

            # AB meets BC and DA. AB does not meet CD.
            self.assertTrue(shares_end(adjacent.vf_lines[0], adjacent.vf_lines[1]))
            self.assertTrue(shares_end(adjacent.vf_lines[0], adjacent.vf_lines[3]))
            self.assertFalse(shares_end(adjacent.vf_lines[0], adjacent.vf_lines[2]))
            self.assertFalse(shares_end(opposite.vf_lines[0], opposite.vf_lines[2]))
            self.assertTrue(shares_end(opposite.vf_lines[1], opposite.vf_lines[2]))
            for scene in (adjacent, opposite):
                for label in scene.vf_labels:
                    for line in scene.vf_lines:
                        self.assertTrue(misses(label, line), (label_text(label), w, h))
            # AB stays the named side. BC and DA, its two neighbours, match.
            self.assertEqual(_stroke_rgb(adjacent.vf_highlight[0]), _stroke_rgb_of("gold"))
            self.assertEqual(_stroke_rgb(adjacent.vf_highlight[1]), _stroke_rgb_of("green"))
            self.assertEqual(_stroke_rgb(adjacent.vf_highlight[2]), _stroke_rgb_of("green"))
            # Opposite pairs keep their two colours through the turn.
            self.assertEqual(_stroke_rgb(opposite.vf_highlight[0]), _stroke_rgb_of("gold"))
            self.assertEqual(_stroke_rgb(opposite.vf_highlight[1]), _stroke_rgb_of("gold"))
            self.assertEqual(_stroke_rgb(opposite.vf_highlight[2]), _stroke_rgb_of("green"))
            for scene in (opposite, bigger, rect_turn):
                for label in scene.vf_labels:
                    self.assertLess(
                        _letter_tilt(label), 0.15,
                        (label_text(label), w, h),
                    )

            pushed = render(self._spoken(
                scene="flat_shape", part="model", w=110, h=110, a=60, repair=True, title_en="Repair",
            ), w, h)
            lengths = [line_length(line) for line in pushed.vf_lines]
            self.assertLess(max(lengths) - min(lengths), 0.08)
            for angle in pushed.vf_angles:
                self.assertAlmostEqual(angle, 90, delta=4)
            wide = render(self._spoken(
                scene="flat_shape", part="model", w=150, h=75, a=60, repair=True, title_en="Wide",
            ), w, h)
            wide_lengths = [line_length(line) for line in wide.vf_lines]
            self.assertAlmostEqual(wide_lengths[0], wide_lengths[2], delta=0.08)
            self.assertAlmostEqual(wide_lengths[1], wide_lengths[3], delta=0.08)
            self.assertGreater(abs(wide_lengths[0] - wide_lengths[1]), 0.2)
            for angle in wide.vf_angles:
                self.assertAlmostEqual(angle, 90, delta=4)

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

    def test_event_and_note_pictures(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        import calendar as calendar_mod

        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render_beat(beat, lang, w, h):
            spec = scene_spec(beat, lang)
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4] * step_count(beat))
                scene.render(preview=False)
                return scene

        def texts(scene):
            found = []
            for mob in scene.mobjects:
                for piece in mob.get_family():
                    if isinstance(getattr(piece, "text", None), str) and piece.text.strip():
                        found.append(piece.text)
            return found

        def low_labels(scene, floor):
            unit = scene.camera.pixel_height / 8
            lows = []
            picture = getattr(scene, "vf_picture", None)
            if picture is None:
                return lows
            for piece in picture.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip() and text.strip() not in {
                    ".", "·", "…", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun",
                } and not getattr(piece, "vf_blank_note", False):
                    px = float(piece.height) * unit
                    if px < floor - 1:
                        lows.append((round(px), text.replace(" ", "")))
            return lows

        def weekday_of(year, month, day):
            # Monday-first columns, matching calendar.Calendar(firstweekday=0).
            return calendar_mod.weekday(year, month, day)

        seventeen = load_lesson(P2 / "P2-EVY-17.yaml")
        eighteen = load_lesson(P2 / "P2-EVY-18.yaml")
        for beat_id, lesson, expect_days in (
            ("both", seventeen, [10, 11, 12]),
            ("across", seventeen, [30, 31, 1, 2]),
            ("last", eighteen, [29, 30, 1, 2]),
            ("back", eighteen, [28, 1, 2]),
            ("year", eighteen, [29, 1, 2]),
        ):
            beat = next(item for item in lesson["beats"] if item["id"] == beat_id)
            scene = render_beat(beat, "en", 1920, 1080)
            picture = scene.vf_picture
            self.assertTrue(getattr(picture, "vf_event", False), beat_id)
            self.assertIsNone(getattr(picture.vf_sheets[0], "vf_badge", None), beat_id)
            joined = "".join(texts(scene))
            self.assertNotIn("31 days", joined, beat_id)
            for sheet in picture.vf_sheets:
                heads = []
                for cell in sheet.vf_header:
                    label = next(
                        piece for piece in cell.get_family()
                        if isinstance(getattr(piece, "text", None), str) and piece.text.strip()
                    )
                    heads.append(label)
                self.assertEqual(
                    [label.text for label in heads],
                    ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                    beat_id,
                )
                for left, right in zip(heads, heads[1:]):
                    self.assertLess(
                        float(left.get_right()[0]) + 0.02,
                        float(right.get_left()[0]),
                        beat_id,
                    )
                self.assertEqual(weekday_of(sheet.vf_year, sheet.vf_month, 1), None if False else calendar_mod.weekday(sheet.vf_year, sheet.vf_month, 1))
                opening = calendar_mod.weekday(sheet.vf_year, sheet.vf_month, 1)
                first = sheet.vf_by_day[1]
                # Column 0 is Monday. The first date sits that many cells from the left.
                self.assertAlmostEqual(
                    float(first.get_center()[0]),
                    float(sheet.vf_header[opening].get_center()[0]),
                    places=2,
                    msg=beat_id,
                )
                for cell in sheet.get_family():
                    if getattr(cell, "vf_blank", False) is True:
                        self.assertFalse(any(
                            isinstance(getattr(piece, "text", None), str) and piece.text.strip().isdigit()
                            for piece in cell.get_family()
                        ), beat_id)
            if len(picture.vf_sheets) > 1:
                tops = [float(sheet.vf_title.get_top()[1]) for sheet in picture.vf_sheets]
                self.assertLess(max(tops) - min(tops), 0.05, beat_id)
            marked_days = []
            for sheet in picture.vf_sheets:
                for day, cell in sheet.vf_by_day.items():
                    if cell.vf_gold is not None:
                        marked_days.append(day)
            self.assertEqual(sorted(marked_days), sorted(expect_days), beat_id)
            self.assertEqual(low_labels(scene, 48), [], beat_id)
            portrait = render_beat(beat, "en", 1080, 1920)
            self.assertEqual(low_labels(portrait, 56), [], (beat_id, "portrait"))
            band = getattr(portrait.vf_picture, "vf_band", None)
            if band is not None:
                lowest = min(float(sheet.get_bottom()[1]) for sheet in portrait.vf_picture.vf_sheets)
                self.assertLessEqual(
                    float(band.get_top()[1]), lowest + 0.02, (beat_id, "portrait"),
                )
            if beat_id == "across":
                for label, drawn in (("landscape", scene), ("portrait", portrait)):
                    note = drawn.vf_picture.vf_blank_note
                    owner = next(sheet for sheet in drawn.vf_picture.vf_sheets if sheet.vf_blank is not None)
                    blank = owner.vf_blank
                    self.assertIsNotNone(note, label)
                    self.assertLess(float(note.get_right()[0]), float(blank.get_left()[0]) + 0.02, label)
                    self.assertGreater(float(note.get_center()[1]), float(blank.get_bottom()[1]) - 0.25, label)
                    self.assertLess(float(note.get_center()[1]), float(blank.get_top()[1]) + 0.25, label)
                self.assertTrue(portrait.vf_picture.vf_sheets[0].vf_ellipsis)
                mark = portrait.vf_picture.vf_sheets[0].vf_ellipsis[0]
                from manim import Circle

                dots = [piece for piece in mark.get_family() if isinstance(piece, Circle)]
                self.assertEqual(len(dots), 3, "portrait ellipsis")
                self.assertGreater(float(mark.height) * (1920 / 8.0), 18, "portrait ellipsis")
                self.assertLess(
                    abs(float(dots[0].width) - float(dots[0].height)),
                    float(dots[0].height) * 0.15,
                    "portrait ellipsis",
                )
                rgb = [float(channel) for channel in dots[0].get_fill_color().to_rgb()]
                self.assertGreater(min(rgb), 0.75, "portrait ellipsis")
                weeks = portrait.vf_picture.vf_sheets[0].vf_weeks
                above = min(
                    (row for row in weeks if float(row.get_bottom()[1]) > float(mark.get_center()[1])),
                    key=lambda row: float(row.get_bottom()[1]),
                )
                below = max(
                    (row for row in weeks if float(row.get_top()[1]) < float(mark.get_center()[1])),
                    key=lambda row: float(row.get_top()[1]),
                )
                self.assertGreater(float(above.get_bottom()[1]) - float(mark.get_top()[1]), 0.03)
                self.assertGreater(float(mark.get_bottom()[1]) - float(below.get_top()[1]), 0.03)
                note_rgb = [float(channel) for channel in note.get_color().to_rgb()]
                self.assertGreater(min(note_rgb), 0.75, "portrait blank note")
                self.assertLess(float(note.get_right()[0]) + 0.12, float(blank.get_left()[0]))
            if beat_id == "last":
                picture_p = portrait.vf_picture
                april = picture_p.vf_sheets[0]
                self.assertTrue(april.vf_ellipsis)
                self.assertIn(1, april.vf_by_day)
                day = next(
                    piece for piece in picture_p.get_family()
                    if getattr(piece, "vf_reading", None) == "Day 1"
                )
                cell = april.vf_by_day[29]
                self.assertLess(abs(float(day.get_center()[0]) - float(cell.get_center()[0])), 0.55)
                self.assertLess(float(day.get_top()[1]), float(cell.get_bottom()[1]))
                may = picture_p.vf_sheets[1]
                self.assertGreater(float(day.get_bottom()[1]), float(may.get_top()[1]) - 0.02)

        year = render_beat(next(item for item in eighteen["beats"] if item["id"] == "year"), "en", 1920, 1080)
        feb = next(sheet for sheet in year.vf_picture.vf_sheets if sheet.vf_month == 2)
        self.assertEqual(feb.vf_last_number, 29)
        self.assertNotIn(30, feb.vf_by_day)
        self.assertIn(29, feb.vf_by_day)

        nineteen = load_lesson(P2 / "P2-EVY-19.yaml")
        values = render_beat(next(item for item in nineteen["beats"] if item["id"] == "values"), "en", 1920, 1080)
        shown = " ".join(texts(values))
        for amount in ("$10", "$20", "$50", "$100", "$500", "$1000"):
            self.assertIn(amount, shown)
        self.assertEqual(
            sorted(int(token.vf_value) for token in values.vf_picture.vf_tokens),
            [10, 20, 50, 100, 500, 1000],
        )
        self.assertIn("Notarealnote", shown.replace(" ", ""))
        same = render_beat(next(item for item in nineteen["beats"] if item["id"] == "same"), "en", 1920, 1080)
        same_text = " ".join(texts(same))
        self.assertEqual(same_text.count("$10"), 2)
        self.assertNotIn("$20", same_text)
        self.assertEqual(low_labels(values, 48), [])
        self.assertEqual(low_labels(render_beat(
            next(item for item in nineteen["beats"] if item["id"] == "values"), "en", 1080, 1920,
        ), 56), [])

        twenty = load_lesson(P2 / "P2-EVY-20.yaml")
        book = render_beat(next(item for item in twenty["beats"] if item["id"] == "book"), "en", 1920, 1080)
        book_text = "".join(texts(book)).replace(" ", "")
        self.assertIn("$23", book_text)
        self.assertIn("50", book_text)
        self.assertIn("twenty-threedollars", book_text)
        self.assertIn("fiftycents", book_text)
        bag = render_beat(next(item for item in twenty["beats"] if item["id"] == "bag"), "en", 1920, 1080)
        self.assertIn("nocents", "".join(texts(bag)).replace(" ", ""))
        desk = render_beat(next(item for item in twenty["beats"] if item["id"] == "desk"), "en", 1920, 1080)
        desk_text = "".join(texts(desk)).replace(" ", "")
        self.assertIn("onethousanddollars", desk_text)
        self.assertNotIn("nocents", desk_text)
        self.assertEqual(low_labels(book, 48), [])
        self.assertEqual(low_labels(render_beat(
            next(item for item in twenty["beats"] if item["id"] == "book"), "zh", 1080, 1920,
        ), 56), [])
        self.assertIn("$23.50", book_text)
        self.assertNotIn(".", [piece.text for piece in book.vf_picture.get_family() if getattr(piece, "text", None) == "."])

        def line_texts(scene):
            found = []
            for mob in scene.mobjects:
                for piece in mob.get_family():
                    if isinstance(getattr(piece, "text", None), str) and piece.text.strip():
                        found.append(piece.text.strip())
            return found

        prices = render_beat(next(item for item in twenty["beats"] if item["id"] == "takeaway"), "en", 1920, 1080)
        price_lines = line_texts(prices)
        self.assertTrue(any("$23.50" in line for line in price_lines), price_lines)
        self.assertTrue(any("$205.00" in line for line in price_lines), price_lines)
        self.assertTrue(any("$1000.00" in line for line in price_lines), price_lines)
        self.assertFalse(any(line.endswith("$23.") or line.endswith("$205.") or line.endswith("$1000.") for line in price_lines), price_lines)
        portrait_prices = render_beat(next(item for item in twenty["beats"] if item["id"] == "takeaway"), "en", 1080, 1920)
        portrait_lines = line_texts(portrait_prices)
        self.assertTrue(any("$1000.00" in line for line in portrait_lines), portrait_lines)
        self.assertFalse(any(line.endswith("$1000.") for line in portrait_lines), portrait_lines)
        zh_prices = render_beat(next(item for item in twenty["beats"] if item["id"] == "takeaway"), "zh", 1920, 1080)
        self.assertTrue(any("$23.50" in line for line in line_texts(zh_prices)))
        days = render_beat(next(item for item in seventeen["beats"] if item["id"] == "takeaway"), "en", 1920, 1080)
        day_lines = line_texts(days)
        # Manim's Text.text omits spaces, so the date stays visible as one word.
        self.assertTrue(any("January12" in line for line in day_lines), day_lines)
        self.assertTrue(any("February2" in line for line in day_lines), day_lines)
        self.assertFalse(any(line.endswith("January") or line.endswith("January,") for line in day_lines), day_lines)
        self.assertFalse(any(line.endswith("February") or line.endswith("February,") for line in day_lines), day_lines)
        self.assertIn("Notadate", day_lines)
        self.assertEqual(sum(1 for line in day_lines if line == "3days"), 1)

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

    def test_count_exchange_payment_pictures(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render_beat(beat, lang, w, h):
            spec = scene_spec(beat, lang)
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4] * step_count(beat))
                scene.render(preview=False)
                return scene

        def texts(scene):
            found = []
            for mob in scene.mobjects:
                for piece in mob.get_family():
                    if isinstance(getattr(piece, "text", None), str) and piece.text.strip():
                        found.append(piece.text)
            return found

        def low_labels(scene, floor):
            unit = scene.camera.pixel_height / 8
            lows = []
            picture = getattr(scene, "vf_picture", None)
            if picture is None:
                return lows
            for piece in picture.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip() and text.strip() not in {".", "·", "…"}:
                    px = float(piece.height) * unit
                    if px < floor - 1:
                        lows.append((round(px), text.replace(" ", "")))
            return lows

        lessons = {
            name: load_lesson(P2 / f"{name}.yaml")
            for name in ("P2-EVY-21", "P2-EVY-22", "P2-EVY-23")
        }
        for name, lesson in lessons.items():
            for beat in lesson["beats"]:
                if beat.get("scene") != "note_value":
                    continue
                for lang, w, h, floor in (
                    ("en", 1920, 1080, 48),
                    ("en", 1080, 1920, 56),
                    ("zh_hk", 1080, 1920, 56),
                ):
                    scene = render_beat(beat, lang, w, h)
                    self.assertEqual(low_labels(scene, floor), [], (name, beat["id"], lang, w))
                    joined = "".join(texts(scene))
                    self.assertNotIn("$1.50", joined, (name, beat["id"]))
                    self.assertFalse(
                        any(piece.strip() == "." for piece in texts(scene)),
                        (name, beat["id"]),
                    )
        tray = render_beat(next(b for b in lessons["P2-EVY-21"]["beats"] if b["id"] == "tray"), "en", 1920, 1080)
        tray_lines = texts(tray)
        self.assertTrue(any("$133.80" in line for line in tray_lines), tray_lines)
        cents = render_beat(next(b for b in lessons["P2-EVY-21"]["beats"] if b["id"] == "cents"), "en", 1920, 1080)
        cent_text = "".join(texts(cents)).replace(" ", "")
        self.assertIn("100cents", cent_text)
        self.assertIn("1dollar", cent_text)
        self.assertNotIn("1.50", cent_text)
        gap = render_beat(next(b for b in lessons["P2-EVY-22"]["beats"] if b["id"] == "gap"), "en", 1920, 1080)
        gap_text = " ".join(texts(gap))
        self.assertEqual(getattr(gap.vf_picture.vf_count, "vf_reading", ""), "2")
        self.assertEqual([int(token.vf_value) for token in gap.vf_picture.vf_gap], [20, 20])
        self.assertIn("$50+$10+$20+$20=$100", gap_text.replace(" ", ""))
        book = render_beat(next(b for b in lessons["P2-EVY-23"]["beats"] if b["id"] == "book"), "en", 1920, 1080)
        book_lines = texts(book)
        self.assertTrue(any("$23.50" in line for line in book_lines), book_lines)
        self.assertTrue(any("Oneway" in line.replace(" ", "") for line in book_lines), book_lines)
        portrait = render_beat(next(b for b in lessons["P2-EVY-22"]["beats"] if b["id"] == "gap"), "en", 1080, 1920)
        # Portrait stacks the trays. Landscape keeps them side by side.
        self.assertLess(
            float(portrait.vf_picture.get_width()),
            float(gap.vf_picture.get_width()),
        )

        def coin_widths(scene):
            return [
                round(float(token.vf_coin.width), 3)
                for token in scene.vf_picture.vf_tokens
                if getattr(token, "vf_coin", None) is not None
            ]

        def overlaps(a, b, pad=0.0):
            return not (
                float(a.get_right()[0]) < float(b.get_left()[0]) + pad
                or float(a.get_left()[0]) > float(b.get_right()[0]) - pad
                or float(a.get_top()[1]) < float(b.get_bottom()[1]) + pad
                or float(a.get_bottom()[1]) > float(b.get_top()[1]) - pad
            )

        widths = coin_widths(tray)
        self.assertGreaterEqual(len(widths), 5, widths)
        self.assertEqual(len(set(widths)), 1, widths)
        for frame in ((1920, 1080), (1080, 1920)):
            counted = render_beat(
                next(b for b in lessons["P2-EVY-21"]["beats"] if b["id"] == "cents"),
                "en", *frame,
            )
            coins = counted.vf_picture.vf_tokens
            settle = counted.vf_picture.vf_ring_settle
            self.assertIsNotNone(settle, frame)
            self.assertGreater(float(settle.get_stroke_opacity()), 0.9, frame)
            self.assertLess(float(counted.vf_picture.vf_ring.get_stroke_opacity()), 0.05, frame)
            self.assertTrue(overlaps(settle, coins[0]), frame)
            self.assertTrue(overlaps(settle, coins[1]), frame)
            self.assertFalse(overlaps(settle, coins[2], pad=0.02), frame)
            self.assertEqual([int(coin.vf_cents) for coin in coins[:2]], [50, 50], frame)
        gap_notes = gap.vf_picture.vf_gap
        marks = list(gap.vf_picture.vf_gap_marks)
        self.assertEqual(len(marks), 2)
        receive = [token for token in gap.vf_picture.vf_tokens if int(getattr(token, "vf_value", 0)) == 50]
        self.assertTrue(receive)
        held = receive[0].vf_box.get_fill_color().to_hex().lower()
        for note, mark in zip(gap_notes, marks):
            self.assertTrue(overlaps(mark, note))
            self.assertGreater(float(mark.get_stroke_opacity()), 0.9)
            self.assertNotEqual(note.vf_box.get_fill_color().to_hex().lower(), held)
            self.assertFalse(overlaps(mark, receive[0], pad=0.02))

        def cue_text(scene):
            return [piece.replace(" ", "") for piece in texts(scene)]

        take_21 = render_beat(next(b for b in lessons["P2-EVY-21"]["beats"] if b["id"] == "takeaway"), "en", 1920, 1080)
        shown_21 = " ".join(cue_text(take_21))
        for token in ("$100", "$20", "$10", "$2", "$1", "50¢", "20¢", "10¢"):
            self.assertIn(token, shown_21, token)
        take_22 = render_beat(next(b for b in lessons["P2-EVY-22"]["beats"] if b["id"] == "takeaway"), "en", 1920, 1080)
        shown_22 = cue_text(take_22)
        joined_22 = " ".join(shown_22)
        for token in ("$100", "$50", "$20", "$10"):
            self.assertIn(token, joined_22, token)
        self.assertNotIn("4", shown_22)
        self.assertNotIn("2", shown_22)
        take_23 = render_beat(next(b for b in lessons["P2-EVY-23"]["beats"] if b["id"] == "takeaway"), "en", 1920, 1080)
        shown_23 = " ".join(cue_text(take_23))
        for token in ("$1000", "$500", "$100", "$23.50", "$20", "$2", "$1", "50¢", "Book"):
            self.assertIn(token, shown_23, token)
        self.assertNotIn("5", cue_text(take_23))

    def test_calendar_pictures_keep_the_date_and_the_period(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render_beat(beat, lang, w, h):
            spec = scene_spec(beat, lang)
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4] * step_count(beat))
                scene.render(preview=False)
                return scene

        def texts(scene):
            found = []
            for mob in scene.mobjects:
                for piece in mob.get_family():
                    if isinstance(getattr(piece, "text", None), str) and piece.text.strip():
                        found.append(piece.text)
            return found

        day = render_beat(next(
            beat for beat in load_lesson(P2 / "P2-EVY-13.yaml")["beats"] if beat["id"] == "wholeday"
        ), "en", 960, 540)
        shown = " ".join(texts(day))
        self.assertIn("12", shown)
        self.assertIn("24", shown)
        self.assertNotIn("13:00", shown)
        self.assertNotIn("24:00", shown)

        morning = render_beat(next(
            beat for beat in load_lesson(P2 / "P2-EVY-13.yaml")["beats"] if beat["id"] == "morning"
        ), "en", 960, 540)
        centre = morning.vf_face.get_center()
        minute = morning.vf_minute.get_end()
        hour = morning.vf_hour.get_end()
        self.assertGreater(minute[0], centre[0] + 0.05)
        self.assertGreater(minute[1], centre[1] + 0.05)
        self.assertLess(hour[0], centre[0] - 0.05)
        self.assertLess(hour[1], centre[1] - 0.05)
        morning_text = " ".join(texts(morning))
        self.assertIn("8:05", morning_text)
        self.assertIn("a.m.", morning_text)
        self.assertIn("p.m.", morning_text)

        last = render_beat(next(
            beat for beat in load_lesson(P2 / "P2-EVY-15.yaml")["beats"] if beat["id"] == "last"
        ), "en", 960, 540)
        sheets = last.vf_picture.vf_sheets
        self.assertEqual([sheet.vf_last_number for sheet in sheets], [31, 30])
        self.assertEqual([(sheet.vf_year, sheet.vf_month) for sheet in sheets], [(2027, 1), (2027, 4)])
        blank = sheets[0].vf_blank
        self.assertTrue(blank.vf_blank)
        self.assertFalse(any(
            isinstance(getattr(piece, "text", None), str) and piece.text.strip().isdigit()
            for piece in blank.get_family()
        ))
        self.assertIn("Notadate", "".join(texts(last)))
        note = last.vf_picture.vf_blank_note
        self.assertIsNotNone(note)
        self.assertLess(float(note.get_right()[0]), float(blank.get_left()[0]))
        self.assertLess(abs(float(note.get_center()[1]) - float(blank.get_center()[1])), float(blank.height) * 0.6)
        self.assertGreater(float(note.get_bottom()[1]), float(sheets[0].vf_badge.get_top()[1]))

        compared = render_beat(next(
            beat for beat in load_lesson(P2 / "P2-EVY-16.yaml")["beats"] if beat["id"] == "compare"
        ), "en", 960, 540)
        self.assertEqual(compared.vf_picture.vf_last_dates, [28, 28, 29])
        self.assertEqual(compared.vf_picture.vf_years, [2026, 2027, 2028])
        self.assertNotIn("Notadate", "".join(texts(compared)))
        self.assertIsNone(getattr(compared.vf_picture, "vf_blank_note", None))
        header_tops = [float(sheet.vf_header.get_top()[1]) for sheet in compared.vf_picture.vf_sheets]
        self.assertLess(max(header_tops) - min(header_tops), 0.04)

        unit = 1920 / 8.0
        for name in ("P2-EVY-13.yaml", "P2-EVY-14.yaml", "P2-EVY-15.yaml", "P2-EVY-16.yaml"):
            scene = render_beat(load_lesson(P2 / name)["beats"][-1], "en", 1080, 1920)
            heading = scene.vf_takeaway_heading
            rows = scene.vf_takeaway_rows
            gap = (float(heading.get_bottom()[1]) - float(rows[0][0].get_top()[1])) * unit
            self.assertGreater(gap, 28.0, name)
            for index, row in enumerate(rows):
                cue, word = row[0], row[1]
                self.assertGreater(float(cue.get_bottom()[1]), float(word.get_top()[1]) + 0.02, (name, index))
                if index:
                    self.assertGreater(
                        float(rows[index - 1][1].get_bottom()[1]),
                        float(cue.get_top()[1]) + 0.02,
                        (name, index),
                    )
                chips = list(getattr(cue, "vf_chips", None) or [])
                if len(chips) >= 2:
                    ys = [float(chip.get_center()[1]) for chip in chips]
                    self.assertLess(max(ys) - min(ys), 0.08, (name, index))
                for chip in chips:
                    reading = str(getattr(chip, "vf_reading", "") or "")
                    if ":" not in reading and not any(ch.isdigit() for ch in reading):
                        continue
                    heights = [
                        float(piece.height) * unit for piece in chip.get_family()
                        if isinstance(getattr(piece, "text", None), str) and piece.text.strip()
                    ]
                    if heights:
                        self.assertGreater(max(heights), 36.0, (name, reading, heights))

    def test_minute_ticks_are_opt_in_and_miss_the_numerals(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        import math

        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render(beat, w, h):
            spec = scene_spec(beat, "en")
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4, 0.45, 0.4])
                scene.render(preview=False)
                return scene

        def clockwise(hand, centre):
            dx = float(hand.get_end()[0] - centre[0])
            dy = float(hand.get_end()[1] - centre[1])
            return (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0

        def near(got, want):
            return abs((got - want + 180.0) % 360.0 - 180.0) < 4.0

        old = render(self._spoken(
            scene="day_time", mode="clock", hour=3, minute=0, hand="hour", title_en="Three",
        ), 960, 540)
        self.assertEqual(len(old.vf_picture.vf_ticks), 12)
        self.assertIsNone(getattr(old.vf_picture, "vf_span", None))
        cases = {
            (3, 7): (42.0, 93.5),
            (8, 42): (252.0, 261.0),
            (11, 58): (348.0, 359.0),
            (12, 1): (6.0, 0.5),
        }
        for (hour, minute), (minute_deg, hour_deg) in cases.items():
            for size in ((960, 540), (540, 960)):
                scene = render(self._spoken(
                    scene="day_time", mode="clock", hour=hour, minute=minute,
                    ticks=True, hand="minute", title_en=f"{hour}:{minute:02d}",
                ), *size)
                picture = scene.vf_picture
                self.assertEqual(len(picture.vf_ticks), 60, (hour, minute, size))
                self.assertTrue(_ticks_miss_the_numerals(picture), (hour, minute, size))
                centre = picture.vf_face.get_center()
                self.assertTrue(near(clockwise(picture.vf_minute, centre), minute_deg), (hour, minute, size))
                self.assertTrue(near(clockwise(picture.vf_hour, centre), hour_deg), (hour, minute, size))
        for size in ((960, 540), (540, 960)):
            fives = render(self._spoken(
                scene="day_time", mode="clock", hour=3, minute=0, ticks=True, fives=True, title_en="Ticks",
            ), *size)
            self.assertIsNotNone(fives.vf_picture.vf_span, size)
            self.assertIsNotNone(fives.vf_picture.vf_sixty, size)
            self.assertTrue(_ticks_miss_the_numerals(fives.vf_picture), size)

    def test_portrait_takeaway_cues_stay_readable(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render_beat(beat, lang, w, h):
            spec = scene_spec(beat, lang)
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.4] * step_count(beat))
                scene.render(preview=False)
                return scene

        def clocks(scene):
            found = []

            def walk(mob):
                ticks = getattr(mob, "vf_ticks", None)
                if ticks is not None and len(ticks) == 60:
                    found.append(mob)
                    return
                for sub in getattr(mob, "submobjects", []) or []:
                    walk(sub)

            for mob in scene.mobjects:
                walk(mob)
            return found

        def label_px(card, unit):
            heights = [
                float(piece.height) for piece in card.get_family()
                if isinstance(getattr(piece, "text", None), str) and piece.text.strip()
            ]
            return max(heights) * unit if heights else 0.0

        # 1080x1920 matches the stills. A half-size frame changes the 36px title inset.
        w, h = 1080, 1920
        unit = h / 8.0
        five = load_lesson(P2 / "P2-EVY-05.yaml")
        for lang in ("en", "zh", "zh_hk"):
            scene = render_beat(five["beats"][-1], lang, w, h)
            cards = scene.vf_takeaway_rows[0][0].vf_cards
            self.assertEqual(len(cards), 3, lang)
            ys = [float(card.get_center()[1]) for card in cards]
            xs = [float(card.get_center()[0]) for card in cards]
            self.assertLess(max(ys) - min(ys), 0.04, lang)
            self.assertLess(xs[0], xs[1], lang)
            self.assertLess(xs[1], xs[2], lang)
            gap = float(cards[1].get_left()[0] - cards[0].get_right()[0]) * unit
            self.assertGreater(gap, 8.0, lang)
            self.assertGreater(label_px(cards[0], unit), 40.0, lang)

        stacked = render_beat(five["beats"][1], "en", w, h)
        teaching = stacked.vf_picture.vf_cards
        self.assertEqual(len(teaching), 3)
        teach_y = [float(card.get_center()[1]) for card in teaching]
        teach_x = [float(card.get_center()[0]) for card in teaching]
        self.assertGreater(max(teach_y) - min(teach_y), 0.8)
        self.assertLess(max(teach_x) - min(teach_x), 0.4)

        six = load_lesson(P2 / "P2-EVY-06.yaml")
        for lang in ("en", "zh", "zh_hk"):
            scene = render_beat(six["beats"][-1], lang, w, h)
            heading = scene.vf_takeaway_heading
            bar = scene.vf_takeaway_rows[0][0].vf_bars[0]
            gap = (float(heading.get_bottom()[1]) - float(bar.get_top()[1])) * unit
            self.assertGreater(gap, 28.0, lang)
            word = scene.vf_takeaway_rows[0][1]
            cue = scene.vf_takeaway_rows[0][0]
            self.assertGreater(float(cue.get_bottom()[1]), float(word.get_top()[1]), lang)
            bars = scene.vf_takeaway_rows[1][0].vf_bars
            self.assertEqual(len(bars), 4, lang)
            bar_y = [float(piece.get_center()[1]) for piece in bars]
            bar_x = [float(piece.get_center()[0]) for piece in bars]
            self.assertLess(max(bar_y) - min(bar_y), 0.03, lang)
            self.assertEqual(bar_x, sorted(bar_x), lang)

        copies = render_beat(six["beats"][2], "en", w, h)
        copy_bars = copies.vf_picture.vf_bars
        self.assertEqual(len(copy_bars), 4)
        copy_y = [float(piece.get_center()[1]) for piece in copy_bars]
        copy_x = [float(piece.get_center()[0]) for piece in copy_bars]
        self.assertLess(max(copy_y) - min(copy_y), 0.05)
        self.assertEqual(copy_x, sorted(copy_x))

        for name in ("P2-EVY-07.yaml", "P2-EVY-08.yaml"):
            lesson = load_lesson(P2 / name)
            scene = render_beat(lesson["beats"][-1], "en", w, h)
            faces = clocks(scene)
            self.assertGreaterEqual(len(faces), 4, name)
            for face in faces:
                self.assertEqual(len(face.vf_ticks), 60, name)
                short = min(face.vf_ticks, key=lambda tick: float(tick.get_length()))
                long = max(face.vf_ticks, key=lambda tick: float(tick.get_length()))
                self.assertGreater(float(short.get_length()) * unit, 6.0, name)
                self.assertGreater(float(long.get_length()), float(short.get_length()) * 1.4, name)
                self.assertLess(float(face.vf_minute.stroke_width), float(face.vf_hour.stroke_width), name)
                self.assertLess(float(face.vf_hour.stroke_width), 5.0, name)

    def test_digital_order_and_forward_cues_stay_one_row(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render_beat(beat, lang, w, h):
            spec = scene_spec(beat, lang)
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.45] * step_count(beat))
                scene.render(preview=False)
                return scene

        def family(scene):
            found = []
            for mob in scene.mobjects:
                for piece in mob.get_family():
                    found.append(piece)
            return found

        def texts(scene):
            return [
                piece.text for piece in family(scene)
                if isinstance(getattr(piece, "text", None), str) and piece.text.strip()
            ]

        def clocks(scene):
            found = []

            def walk(mob):
                ticks = getattr(mob, "vf_ticks", None)
                if ticks is not None and len(ticks) == 60:
                    found.append(mob)
                    return
                for sub in getattr(mob, "submobjects", []) or []:
                    walk(sub)

            for mob in scene.mobjects:
                walk(mob)
            return found

        read = render_beat(load_lesson(P2 / "P2-EVY-09.yaml")["beats"][1], "en", 960, 540)
        shown = "".join(texts(read))
        self.assertIn("09", shown)
        self.assertIn("06", shown)
        colon = next(piece for piece in family(read) if getattr(piece, "text", None) == ":")
        rings = [piece for piece in family(read) if getattr(piece, "vf_stroke_only", False)]
        self.assertGreaterEqual(len(rings), 2)
        self.assertTrue(all(
            float(colon.get_right()[0]) < float(ring.get_left()[0]) + 0.02
            or float(colon.get_left()[0]) > float(ring.get_right()[0]) - 0.02
            for ring in rings
        ))
        cross = render_beat(next(
            beat for beat in load_lesson(P2 / "P2-EVY-11.yaml")["beats"] if beat["id"] == "cross"
        ), "en", 960, 540)
        cross_text = texts(cross)
        self.assertIn("4:10", cross_text)
        self.assertIn("3:70", cross_text)
        self.assertIn("+10", cross_text)
        time_tops = [
            float(piece.get_top()[1]) for piece in family(cross)
            if getattr(piece, "vf_reading", None) and ":" in str(piece.vf_reading)
        ]
        for piece in family(cross):
            if getattr(piece, "text", None) == "+10":
                self.assertGreater(float(piece.get_bottom()[1]), max(time_tops) + 0.04)
        sixty = render_beat(next(
            beat for beat in load_lesson(P2 / "P2-EVY-12.yaml")["beats"] if beat["id"] == "sixty"
        ), "en", 960, 540)
        sixty_text = texts(sixty)
        self.assertTrue(any("60" in item for item in sixty_text), sixty_text)
        self.assertIn("0", sixty_text)
        zero = next(piece for piece in family(sixty) if getattr(piece, "text", None) == "0")
        strikes = [piece for piece in family(sixty) if getattr(piece, "vf_strike", False)]
        self.assertGreaterEqual(len(strikes), 2)
        for line in strikes:
            self.assertLessEqual(float(line.get_stroke_width()), 2.5)
            self.assertLess(float(line.width), float(zero.width) * 0.85)
            self.assertLess(float(line.height), float(zero.height) * 0.85)

        w, h = 1080, 1920
        unit = h / 8.0
        for name in ("P2-EVY-09.yaml", "P2-EVY-10.yaml", "P2-EVY-11.yaml", "P2-EVY-12.yaml"):
            lesson = load_lesson(P2 / name)
            scene = render_beat(lesson["beats"][-1], "en", w, h)
            heading = scene.vf_takeaway_heading
            rows = scene.vf_takeaway_rows
            gap = (float(heading.get_bottom()[1]) - float(rows[0][0].get_top()[1])) * unit
            self.assertGreater(gap, 28.0, name)
            for index, row in enumerate(rows):
                cue, word = row[0], row[1]
                self.assertGreater(float(cue.get_bottom()[1]), float(word.get_top()[1]), (name, index))
                if index:
                    self.assertGreater(
                        float(rows[index - 1][1].get_bottom()[1]),
                        float(cue.get_top()[1]),
                        (name, index),
                    )
                chips = list(getattr(cue, "vf_chips", None) or [])
                if len(chips) >= 2:
                    ys = [float(chip.get_center()[1]) for chip in chips]
                    xs = [float(chip.get_center()[0]) for chip in chips]
                    self.assertLess(max(ys) - min(ys), 0.06, (name, index))
                    self.assertEqual(xs, sorted(xs), (name, index))
                for chip in chips:
                    reading = str(getattr(chip, "vf_reading", "") or "")
                    if ":" not in reading:
                        continue
                    heights = [
                        float(piece.height) * unit for piece in chip.get_family()
                        if isinstance(getattr(piece, "text", None), str) and piece.text.strip()
                    ]
                    self.assertGreater(max(heights), 36.0, (name, reading, heights))
            for row in rows:
                mark = getattr(row[0], "vf_wrong", None)
                label = getattr(mark, "vf_label", None)
                if label is None or label.text not in {"3:70", "10-35", "0"}:
                    continue
                self.assertLess(
                    float(mark.get_center()[1]),
                    float(row[0].vf_one_row.get_bottom()[1]),
                    (name, label.text),
                )
                self.assertGreater(float(label.height) * unit, 28.0, (name, label.text))
            if name == "P2-EVY-12.yaml":
                readings = [
                    str(getattr(piece, "vf_reading", "") or "")
                    for piece in rows[-1][0].get_family()
                ]
                self.assertTrue(any(item.endswith("min") or "min" in item for item in readings), readings)
            if name == "P2-EVY-10.yaml":
                faces = clocks(scene)
                self.assertGreaterEqual(len(faces), 1, name)
                face = faces[0]
                self.assertEqual(len(face.vf_ticks), 60)
                self.assertLess(float(face.vf_minute.stroke_width), float(face.vf_hour.stroke_width))
                self.assertLess(float(face.vf_hour.stroke_width), 5.0)
                short = min(face.vf_ticks, key=lambda tick: float(tick.get_length()))
                self.assertGreater(float(short.get_length()) * unit, 6.0)

        land = 1080 / 8.0
        for name, reading in (("P2-EVY-11.yaml", "3:70"), ("P2-EVY-12.yaml", "10-35")):
            scene = render_beat(load_lesson(P2 / name)["beats"][-1], "en", 1920, 1080)
            found = None
            for row in scene.vf_takeaway_rows:
                mark = getattr(row[0], "vf_wrong", None)
                label = getattr(mark, "vf_label", None)
                if label is None or label.text != reading:
                    continue
                found = (row[0], mark)
            self.assertIsNotNone(found, name)
            cue, mark = found
            self.assertLess(float(mark.get_center()[1]), float(cue.vf_one_row.get_bottom()[1]), name)
            self.assertGreater(float(mark.vf_label.height) * land, 28.0, (name, reading))

        wide = render_beat(load_lesson(P2 / "P2-EVY-09.yaml")["beats"][-1], "en", 960, 540)
        for row in wide.vf_takeaway_rows:
            self.assertFalse(getattr(row[0], "vf_title_clearance", False))

    def test_construction_and_push_keep_the_corners(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        import math

        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render(beat, w, h, lang="en"):
            spec = {"scene": beat["scene"], "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.45, 0.5, 0.55])
                scene.render(preview=False)
                return scene

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def opacity(mob):
            return float(mob.get_stroke_opacity())

        def line_length(line):
            return math.dist(line.get_start(), line.get_end())

        def misses(label, line, pad=0.02):
            return not _segment_hits_box(
                float(line.get_start()[0]), float(line.get_start()[1]),
                float(line.get_end()[0]), float(line.get_end()[1]),
                float(label.get_left()[0]) - pad, float(label.get_right()[0]) + pad,
                float(label.get_bottom()[1]) - pad, float(label.get_top()[1]) + pad,
            )

        for w, h in ((1280, 720), (720, 1280)):
            base = render(self._spoken(
                scene="flat_shape", part="build", stage=1, title_en="Base",
            ), w, h)
            self.assertGreater(opacity(base.vf_ab), 0.8)
            self.assertLess(opacity(base.vf_bc), 0.15)
            self.assertLess(opacity(base.vf_cd), 0.15)
            self.assertAlmostEqual(line_length(base.vf_ab) / max(line_length(base.vf_da), 0.01), 2.0, delta=0.08)
            raised = render(self._spoken(
                scene="flat_shape", part="build", stage=2, title_en="Raise",
            ), w, h)
            self.assertGreater(opacity(raised.vf_da), 0.8)
            self.assertGreater(opacity(raised.vf_bc), 0.8)
            self.assertLess(opacity(raised.vf_cd), 0.15)
            self.assertGreater(float(raised.vf_tool.get_fill_opacity()), 0.5)
            closed = render(self._spoken(
                scene="flat_shape", part="build", stage=3, title_en="Close",
            ), w, h)
            self.assertGreater(opacity(closed.vf_cd), 0.8)
            self.assertLess(float(closed.vf_tool.get_fill_opacity()), 0.15)
            lengths = [line_length(line) for line in closed.vf_lines]
            self.assertAlmostEqual(lengths[0], lengths[2], delta=0.08)
            self.assertAlmostEqual(lengths[1], lengths[3], delta=0.08)
            self.assertAlmostEqual(lengths[0] / lengths[1], 2.0, delta=0.08)
            for angle in closed.vf_angles:
                self.assertAlmostEqual(angle, 90, delta=4)
            names = {label_text(label): label for label in closed.vf_labels}
            for word in "ABCD":
                self.assertIn(word, names)
            corners = [line.get_start() for line in closed.vf_lines]
            for index, word in enumerate("ABCD"):
                dists = [math.dist(names[word].get_center(), corner) for corner in corners]
                self.assertEqual(dists.index(min(dists)), index, (word, w, h))
                self.assertLess(_letter_tilt(names[word]), 0.2, (word, w, h))
            for label in names.values():
                for line in closed.vf_lines:
                    self.assertTrue(misses(label, line), (label_text(label), w, h))
            pushed = render(self._spoken(
                scene="flat_shape", part="model", w=150, h=75, a=90, push=True, repair=False,
                title_en="Push",
            ), w, h)
            wide = [line_length(line) for line in pushed.vf_lines]
            self.assertAlmostEqual(wide[0], wide[2], delta=0.08)
            self.assertAlmostEqual(wide[1], wide[3], delta=0.08)
            self.assertGreater(abs(wide[0] - wide[1]), 0.2)
            self.assertTrue(any(abs(angle - 90) > 20 for angle in pushed.vf_angles))
            self.assertLess(float(pushed.vf_misfit[0].get_fill_opacity()), 0.15)
            self.assertLess(float(pushed.vf_misfit[0].get_stroke_opacity()), 0.15)
            turned = render(self._spoken(
                scene="flat_shape", part="check", w=145, h=80, a=90, turn=30,
                labels=True, checks=True, title_en="Turned",
            ), w, h)
            letters = {label_text(label): label for label in turned.vf_labels}
            turned_corners = [line.get_start() for line in turned.vf_lines]
            for index, word in enumerate("ABCD"):
                dists = [math.dist(letters[word].get_center(), corner) for corner in turned_corners]
                self.assertEqual(dists.index(min(dists)), index, (word, w, h))
                self.assertLess(_letter_tilt(letters[word]), 0.2, (word, w, h))
            for label in letters.values():
                for line in turned.vf_lines:
                    self.assertTrue(misses(label, line), (label_text(label), w, h))

        square = render(self._spoken(
            scene="flat_shape", part="model", w=110, h=110, a=90, repair=False,
            title_en="Square",
        ), 1280, 720)
        self.assertGreater(float(square.vf_misfit[0].get_fill_opacity()), 0.5)

        from quad_draw import _quad_cue

        def write(text, size=28):
            from manim import Text
            return Text(str(text), font_size=size)

        slanted = ("quad", 150, 75, 60, 0, (), (), False, True, False)
        with tempconfig({"pixel_width": 640, "pixel_height": 360, "preview": False}):
            marked = _quad_cue(slanted, write, 0.4)
            quiet = _quad_cue(slanted + (False,), write, 0.4)
        self.assertEqual(len(marked), 5)
        self.assertEqual(len(quiet), 4)

        def opening(shown):
            beat = self._spoken(
                scene="lesson_takeaway", motif="shapes",
                cues=[
                    {"kind": "quad", "w": 110, "h": 110, "a": 90, "checks": True},
                    {"kind": "quad", "w": 150, "h": 75, "a": 60, "model": True, "mark": False},
                    {"kind": "quad", "w": 145, "h": 80, "a": 90, "turn": 30, "checks": True},
                ],
            )
            if shown:
                beat["shown"] = True
            spec = {"scene": "lesson_takeaway", "lang": "en", "labels": labels_for(beat, "en")}
            cfg = {
                "pixel_width": 640, "pixel_height": 360,
                "frame_width": 8.0 * 640 / 360, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False,
                "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [1.2, 1.0, 1.0])
                order = []
                scene.add = lambda *args, **kwargs: order.append("add")
                scene.play = lambda *args, **kwargs: order.append("play")
                scene.wait = lambda *args, **kwargs: order.append("wait")
                scene.construct()
                return order

        self.assertEqual(opening(True)[0], "add")
        self.assertEqual(opening(False)[0], "play")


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


def _stroke_rgb_of(name: str):
    from quad_draw import GOLD, GREEN

    from manim import VMobject

    probe = VMobject()
    probe.set_color({"gold": GOLD, "green": GREEN}[name])
    return _stroke_rgb(probe)


def _letter_tilt(mob) -> float:
    """How far a corner letter has turned from an upright copy of the same glyph."""
    import math

    from manim import Text

    piece = None
    for part in mob.get_family():
        points = getattr(part, "points", None)
        if getattr(part, "font", None) and points is not None and len(points) >= 2:
            piece = part
            break
    if piece is None:
        return 0.0

    def angle(target):
        delta = target.points[1] - target.points[0]
        return math.atan2(float(delta[1]), float(delta[0]))

    sample = Text(str(piece.text)[:1] or "A", font=piece.font, font_size=48)
    turned = angle(piece) - angle(sample)
    return abs((turned + math.pi) % (2 * math.pi) - math.pi)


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

    def test_pictogram_pictures_keep_equal_symbols_and_empty_labels(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render_beat(beat, lang, w, h):
            spec = scene_spec(beat, lang)
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.25] * step_count(beat))
                scene.render(preview=False)
                return scene

        def texts(scene):
            found = []
            picture = getattr(scene, "vf_picture", None)
            if picture is None:
                return found
            for piece in picture.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text.replace(" ", ""))
            return found

        def overlaps(scene):
            picture = scene.vf_picture
            items = []
            for piece in picture.get_family():
                text = getattr(piece, "text", None)
                role = getattr(piece, "vf_role", "")
                if getattr(piece, "vf_empty", False):
                    continue
                if isinstance(text, str) and text.strip():
                    items.append(piece)
                elif role == "symbol" and not getattr(piece, "vf_key_example", False):
                    items.append(piece)
            hits = 0
            for i, left in enumerate(items):
                for right in items[i + 1:]:
                    if (
                        left.get_left()[0] < right.get_right()[0] - 0.04
                        and right.get_left()[0] < left.get_right()[0] - 0.04
                        and left.get_bottom()[1] < right.get_top()[1] - 0.04
                        and right.get_bottom()[1] < left.get_top()[1] - 0.04
                    ):
                        hits += 1
            return hits

        samples = [
            ("P2-EVY-24", "rows", "en", 1920, 1080),
            ("P2-EVY-25", "key", "zh_hk", 1080, 1920),
            ("P2-EVY-26", "tie", "zh", 1920, 1080),
            ("P2-EVY-27", "columns", "en", 1080, 1920),
            ("P2-EVY-28", "check", "en", 1920, 1080),
        ]
        for name, beat_id, lang, w, h in samples:
            lesson = load_lesson(P2 / f"{name}.yaml")
            beat = next(item for item in lesson["beats"] if item["id"] == beat_id)
            scene = render_beat(beat, lang, w, h)
            picture = scene.vf_picture
            symbols = [
                mob for mob in getattr(picture, "vf_symbols", [])
                if not getattr(mob, "vf_key_example", False)
            ]
            widths = {round(float(mob.width), 2) for mob in symbols}
            # Two charts may each use one size. One chart uses one size.
            self.assertLessEqual(len(widths), 2, (name, widths))
            self.assertGreaterEqual(len(symbols), 1, name)
            if 0 in beat["counts"] or 0 in beat.get("also", []):
                joined = "".join(texts(scene))
                self.assertTrue(
                    any(word in joined for word in ("Book", "书本", "書本", "Ball", "球")),
                    (name, joined),
                )
            self.assertEqual(overlaps(scene), 0, name)
            key = getattr(picture, "vf_key_circle", None)
            if key is not None:
                self.assertTrue(getattr(key, "vf_key_example", False), name)
                self.assertNotIn(key, symbols, name)

    def test_column_name_highlight_leaves_a_gap(self):
        """The Pencil box stays on that name. It must not meet Book."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import config, tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()
        lesson = load_lesson(P2 / "P2-EVY-27.yaml")
        beat = next(item for item in lesson["beats"] if item["id"] == "columns")
        frames = (("en", 1920, 1080), ("zh", 1920, 1080), ("zh_hk", 1920, 1080),
                  ("en", 1080, 1920), ("zh", 1080, 1920), ("zh_hk", 1080, 1920))
        for lang, w, h in frames:
            spec = scene_spec(beat, lang)
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.25] * step_count(beat))
                scene.render(preview=False)
                picture = scene.vf_picture
                labels = list(picture.vf_cat_labels)
                focus = int(beat["focus"])
                owner = labels[focus]
                ring = next(mob for mob in picture.vf_rings if getattr(mob, "vf_owner", None) is owner)
                nxt = labels[focus + 1]
                unit = float(config.pixel_height) / float(config.frame_height)
                # The stroke sits outside the path. Count it, or the box looks closer.
                stroke = float(getattr(ring, "stroke_width", 0) or 0) / 2.0
                gap = (float(nxt.get_left()[0]) - float(ring.get_right()[0])) * unit - stroke
                cover = (
                    float(ring.get_left()[0]) < float(owner.get_left()[0])
                    and float(ring.get_right()[0]) > float(owner.get_right()[0])
                )
            self.assertTrue(cover, (lang, w))
            # The old box reached the next name. A few pixels of cream must remain.
            self.assertGreaterEqual(gap, 8.0, (lang, w, round(gap, 1)))


if __name__ == "__main__":
    unittest.main()
