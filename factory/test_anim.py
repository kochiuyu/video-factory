"""Manim render tests for animated scenes. Skipped when Manim is absent."""

import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

from anim import (
    ManimNotInstalled,
    require_manim,
)
from scene_registry import (
    labels_for,
    scene_problems,
    step_count,
    takeaway_cue_picture,
    column_calc_plan,
    column_hop_script,
    column_div_plan,
    column_mul_plan,
    chain_plan,
    scene_spec,
    equal_groups_counts,
    equal_groups_moves,
    equal_groups_plan,
)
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

                    def near(px, cream=cream):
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

        from anim import render_animated_clip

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


class SceneRegistryTest(unittest.TestCase):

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
        plain = beat(mode="groups", groups=3, each=6)
        self.assertEqual(scene_problems(plain), [])
        self.assertNotIn("kinds", equal_groups_plan(plain))
        self.assertNotIn("kinds", labels_for(plain, "en"))
        split = beat(mode="groups", groups=3, each=6, kinds="two", round=4, square=2)
        self.assertEqual(scene_problems(split), [])
        self.assertEqual(equal_groups_plan(split)["round"], 4)
        self.assertEqual(equal_groups_plan(split)["square"], 2)
        self.assertEqual(labels_for(split, "en")["kinds"], "two")
        self.assertIn(
            "equal_groups kinds two needs round plus square to equal each.",
            scene_problems(beat(mode="groups", groups=3, each=6, kinds="two", round=4, square=1)),
        )
        self.assertIn(
            "equal_groups mode groups uses round and square only with kinds: two.",
            scene_problems(beat(mode="groups", groups=3, each=6, round=4, square=2)),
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
        from manim import Circle, Square
        self.assertTrue(all(isinstance(dot, Circle) for dot in groups.vf_dots))
        self.assertFalse(any(isinstance(dot, Square) for dot in groups.vf_dots))
        two = render(beat(mode="groups", groups=3, each=6, kinds="two", round=4, square=2), 1920, 1080)
        self.assertEqual(len(two.vf_dots), 18)
        self.assertEqual(sum(isinstance(dot, Circle) for dot in two.vf_dots), 12)
        self.assertEqual(sum(isinstance(dot, Square) for dot in two.vf_dots), 6)
        tall_two = render(beat(mode="groups", groups=3, each=6, kinds="two", round=4, square=2), 1080, 1920)
        self.assertEqual(sum(isinstance(dot, Circle) for dot in tall_two.vf_dots), 12)
        self.assertEqual(sum(isinstance(dot, Square) for dot in tall_two.vf_dots), 6)
        assert_clear(two, 1920, 1080)
        assert_clear(tall_two, 1080, 1920)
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
            self.assertEqual(labels_for(samples[3], "en")["title"], "Which is larger?")
            near = render(
                spoken(scene="number_blocks", mode="compare", a=198, b=200, symbol=True, heading="near"),
                w, h,
            )
            inside(near, w, h)
            self.assertEqual(str(getattr(near.vf_title, "text", "") or "").replace(" ", ""), "Nearbynumbers")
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


    def test_five_digit_blocks_stay_in_frame(self):
        """Ten-thousand exchange, five places, hops across 10000, and five-digit compares stay readable."""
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
            ("exchange", spoken(scene="number_blocks", mode="tens", count=10000, exchange=True)),
            ("42613", spoken(scene="number_blocks", mode="tens", count=42613, focus="ten_thousands")),
            ("50206", spoken(scene="number_blocks", mode="tens", count=50206)),
            ("wrong", spoken(scene="number_blocks", mode="numeral", n=50206, also=5026)),
            ("61042", spoken(scene="number_blocks", mode="numeral", n=61042)),
            ("repair", spoken(scene="number_blocks", mode="numeral", n=40509, also=4509)),
            ("ones", spoken(scene="number_blocks", mode="hop", start=9997, end=10001)),
            ("thousands", spoken(scene="number_blocks", mode="hop", start=13250, end=9250, step=1000)),
            ("lt", spoken(scene="number_blocks", mode="compare", a=46152, b=46812, symbol=True)),
            ("order", spoken(scene="number_blocks", mode="order", a=52170, b=52701, n=52710)),
            ("hook", spoken(
                scene="lesson_hook", motif="ten_frame", grade="P3",
                title_en="Build ten thousand", title_zh="组成一万", title_zh_hk="組成一萬",
                s1_en="How many?", s1_zh="多少？", s1_zh_hk="幾多呀？",
            )),
        ]
        for w, h in ((1920, 1080), (1080, 1920)):
            for name, beat in samples:
                scene = render(beat, w, h)
                inside(scene, w, h, f"{name} {w}x{h}")
                if name == "exchange":
                    self.assertEqual(getattr(scene.vf_sign, "text", "").replace(" ", ""), "=")
                    written = []

                    def texts_under(mob, found):
                        text = getattr(mob, "text", None)
                        if text:
                            found.append(str(text))
                        children = list(getattr(mob, "mobjects", []) or []) + list(getattr(mob, "submobjects", []) or [])
                        for sub in children:
                            texts_under(sub, found)

                    texts_under(scene, written)
                    self.assertIn("10000", written)
                    self.assertIn("1000", written)
                if name == "42613":
                    self.assertIsNotNone(scene.vf_focus)
                    self.assertGreater(float(scene.vf_focus.get_stroke_opacity()), 0.9)
                    self.assertEqual(scene.vf_picture.vf_counts, (4, 2, 6, 1, 3))
                if name == "50206":
                    self.assertEqual(scene.vf_picture.vf_counts, (5, 0, 2, 0, 6))
                if name == "wrong":
                    written = []

                    def texts_under(mob, found):
                        text = getattr(mob, "text", None)
                        if text:
                            found.append(str(text).replace(" ", ""))
                        children = list(getattr(mob, "mobjects", []) or []) + list(getattr(mob, "submobjects", []) or [])
                        for sub in children:
                            texts_under(sub, found)

                    texts_under(scene, written)
                    # Digits are separate cells. Place headings such as 10000
                    # are not part of the written number. The wrong record
                    # stays four digits, not 05026.
                    blob = "".join(text for text in written if len(text) == 1 and text.isdigit())
                    self.assertIn("50206", blob)
                    self.assertIn("5026", blob)
                    self.assertNotIn("05026", blob)
                if name == "lt":
                    self.assertEqual(len(scene.vf_place_rings), 2)
                    self.assertEqual(getattr(scene.vf_sign, "text", "").replace(" ", ""), "<")
                if name == "hook":
                    self.assertEqual(scene.vf_grade, "P3")

        kept = render(
            spoken(scene="lesson_hook", motif="ten_frame", title_en="Tens", title_zh="十", title_zh_hk="十",
                   s1_en="How many?", s1_zh="多少？", s1_zh_hk="幾多呀？"),
            1920, 1080, lang="zh",
        )
        self.assertEqual(kept.vf_grade, "小一")
        older = render(
            spoken(
                scene="lesson_hook", motif="ten_frame", grade="P2",
                title_en="Build a hundred", title_zh="建立一百的概念", title_zh_hk="建立一百的概念",
                s1_en="How many?", s1_zh="多少？", s1_zh_hk="幾多呀？",
            ),
            1920, 1080, lang="zh",
        )
        self.assertEqual(older.vf_grade, "小二")
        zh_hook = render(samples[-1][1], 1080, 1920, lang="zh")
        self.assertEqual(zh_hook.vf_grade, "小三")

        for lang in ("zh", "zh_hk"):
            for w, h in ((1920, 1080), (1080, 1920)):
                unit = h / 8.0
                floor = 46 if w > h else 52
                scene = render(samples[1][1], w, h, lang)
                inside(scene, w, h, f"42613 {lang} {w}x{h}")
                heads = [getattr(head, "text", "") for head in (getattr(scene, "vf_place_heads", []) or [])]
                ones = "个" if lang == "zh" else "個"
                self.assertEqual(heads, ["万" if lang == "zh" else "萬", "千", "百", "十", ones], f"42613 {lang} {w}x{h}")
                self.assertNotIn("十位", heads, f"42613 {lang} {w}x{h}")
                for head in scene.vf_place_heads:
                    self.assertGreaterEqual(float(head.height) * unit, floor - 1, f"42613 {lang} {w}x{h}")

        takeaway = spoken(
            scene="lesson_takeaway",
            motif="ten_frame",
            title_en="Ten thousands",
            title_zh="一万",
            title_zh_hk="一萬",
            cues=[
                {"kind": "tens", "count": 10000},
                {"kind": "tens", "count": 42613},
                {"kind": "compare", "a": 46152, "b": 46812},
            ],
            s1_en="Ten 1,000 cards make 10,000.",
            s2_en="In 42613, the 4 is worth 40000.",
            s3_en="46152 is less than 46812.",
            s1_zh="十张1000的卡组成10000。",
            s2_zh="42613的4，值是40000。",
            s3_zh="46152小于46812。",
            s1_zh_hk="十張1000嘅卡組成10000。",
            s2_zh_hk="42613嘅4，值係40000。",
            s3_zh_hk="46152細過46812。",
        )
        for w, h in ((1920, 1080), (1080, 1920)):
            scene = render(takeaway, w, h, "en")
            inside(scene, w, h, f"takeaway {w}x{h}")
            written = []

            def texts_under(mob, found):
                text = getattr(mob, "text", None)
                if text:
                    found.append(str(text))
                children = list(getattr(mob, "mobjects", []) or []) + list(getattr(mob, "submobjects", []) or [])
                for sub in children:
                    texts_under(sub, found)

            texts_under(scene, written)
            self.assertIn("10000", written, f"takeaway {w}x{h}")
            self.assertIn("42613", written, f"takeaway {w}x{h}")


    def test_five_digit_place_headings_keep_a_clear_gap(self):
        """46217 headings stay apart, including 100 beside a narrow 10."""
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

        def render(beat, w, h, lang):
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

        def pictures(scene):
            found = []
            seen = set()

            def walk(mob):
                if id(mob) in seen:
                    return
                seen.add(id(mob))
                if len(getattr(mob, "vf_names", []) or []) >= 5 and getattr(mob, "vf_columns", None):
                    found.append(mob)
                children = list(getattr(mob, "submobjects", []) or []) + list(getattr(mob, "mobjects", []) or [])
                for sub in children:
                    walk(sub)

            for mob in scene.mobjects:
                walk(mob)
            # A tens reveal can regroup the columns, so the picture itself
            # may no longer sit under scene.mobjects. The scene still keeps it.
            for pic in (getattr(scene, "vf_picture", None), getattr(scene, "vf_other", None)):
                if pic is not None and pic not in found and getattr(pic, "vf_columns", None):
                    if len(getattr(pic, "vf_names", []) or []) >= 5:
                        found.append(pic)
            return found

        samples = [
            spoken(scene="number_blocks", mode="tens", count=46217),
            spoken(scene="number_blocks", mode="compare", a=42617, b=46217, symbol=True),
        ]
        for lang in ("en", "zh", "zh_hk"):
            for w, h in ((1920, 1080), (1080, 1920)):
                unit = h / 8.0
                floor = 24
                for beat in samples:
                    scene = render(beat, w, h, lang)
                    pics = pictures(scene)
                    self.assertTrue(pics, f"{beat.get('mode')} {lang} {w}x{h}")
                    kinds = ("ten_thousands", "thousands", "hundreds", "tens", "ones")
                    rows = (kinds[:3], kinds[3:]) if h > w else (kinds,)
                    for pic in pics:
                        for row in rows:
                            prev = None
                            prev_name = ""
                            for kind in row:
                                column = pic.vf_columns[kind]
                                head = getattr(column, "vf_head", None)
                                self.assertIsNotNone(head, f"{kind} {lang} {w}x{h}")
                                if prev is not None:
                                    gap = float(head.get_left()[0]) - float(prev.get_right()[0])
                                    self.assertGreaterEqual(
                                        gap * unit,
                                        floor,
                                        f"{prev_name}->{getattr(head, 'text', kind)} {lang} {w}x{h}",
                                    )
                                prev = head
                                prev_name = getattr(head, "text", kind)
                        fw = 8.0 * w / h
                        self.assertGreaterEqual(float(pic.get_left()[0]), -fw / 2 - 0.05)
                        self.assertLessEqual(float(pic.get_right()[0]), fw / 2 + 0.05)

    def test_column_mul_split_carry_zero_and_four_digits(self):
        """Split, written columns, a zero tens place, and a four-digit product stay readable."""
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

        self.assertEqual(column_mul_plan(32, 3)["product"], 96)
        self.assertEqual(column_mul_plan(28, 4)["product"], 112)
        self.assertEqual(column_mul_plan(206, 4)["places"][1]["digit"], 0)
        self.assertEqual(column_mul_plan(364, 4)["product"], 1456)
        self.assertEqual(scene_problems(beat(mode="column", a=32, b=3)), [])
        self.assertIn(
            "column_calc op must be add, sub, pair, or chain.",
            scene_problems({
                "visual": "animated", "scene": "column_calc", "op": "mul", "a": 32, "b": 3,
                "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
                "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            }),
        )

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render(row, w, h, lang="en"):
            spec = scene_spec(row, lang)
            scene = _make_scene(spec, [0.3] * step_count(row))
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

        samples = [
            ("split", beat(mode="split", a=32, b=3)),
            ("column96", beat(mode="column", a=32, b=3)),
            ("swap", beat(mode="swap", a=32, b=3)),
            ("carry", beat(mode="column", a=28, b=4)),
            ("ones", beat(mode="ones", a=37, b=4)),
            ("zero", beat(mode="column", a=206, b=4)),
            ("four", beat(mode="column", a=364, b=4)),
            ("zh", beat(mode="column", a=206, b=4)),
        ]
        for name, row in samples:
            lang = "zh" if name == "zh" else "en"
            wide = render(row, 1920, 1080, lang)
            inside(wide, 1920, 1080, name + " 16:9")
            tall = render(row, 1080, 1920, lang)
            inside(tall, 1080, 1920, name + " 9:16")
            if row.get("mode") != "ones":
                self.assertEqual(int(wide.vf_total), int(labels_for(row, lang)["product"]), name)
            else:
                self.assertEqual(int(wide.vf_total), int(labels_for(row, lang)["ones_tens"]), name)

        carry = render(beat(mode="column", a=28, b=4), 1920, 1080)
        self.assertEqual(carry.vf_total, 112)
        self.assertGreaterEqual(len(carry.vf_answers), 3)
        four = render(beat(mode="column", a=364, b=4), 1920, 1080)
        self.assertEqual(four.vf_total, 1456)
        self.assertEqual(len(four.vf_answers), 4)
        zero = render(beat(mode="column", a=206, b=4), 1080, 1920)
        self.assertEqual(zero.vf_total, 824)
        self.assertIn(1, zero.vf_digits)

        def contains(box, mob, slop=0.02):
            return (
                float(mob.get_left()[0]) >= float(box.get_left()[0]) - slop
                and float(mob.get_right()[0]) <= float(box.get_right()[0]) + slop
                and float(mob.get_bottom()[1]) >= float(box.get_bottom()[1]) - slop
                and float(mob.get_top()[1]) <= float(box.get_top()[1]) + slop
            )

        def finished_box(scene):
            box = getattr(scene, "vf_product_box", None)
            if box is not None and float(box.get_stroke_opacity()) > 0.8:
                return box
            shown_boxes = [
                item for item in scene.vf_boxes.values()
                if float(item.get_stroke_opacity()) > 0.8
            ]
            self.assertEqual(len(shown_boxes), 1)
            return shown_boxes[0]

        for product_a, product_b, product in (
            (364, 4, 1456), (28, 4, 112), (305, 5, 1525), (206, 4, 824),
            (18, 4, 72), (24, 5, 120), (23, 5, 115), (300, 3, 900), (297, 3, 891), (412, 2, 824),
        ):
            row = beat(mode="column", a=product_a, b=product_b)
            for w, h in ((1920, 1080), (1080, 1920)):
                scene = render(row, w, h)
                self.assertEqual(scene.vf_total, product)
                box = finished_box(scene)
                for place, digit in scene.vf_answers.items():
                    self.assertGreater(float(digit.get_fill_opacity()), 0.8, (product, place, w, h))
                    self.assertTrue(contains(box, digit), (product, place, getattr(digit, "text", ""), w, h))
                # The ones step still marks only that place. Its box must not
                # already cover the highest digit of the factor.
                ones = scene.vf_boxes[0]
                highest = scene.vf_digits[max(scene.vf_digits)]
                self.assertFalse(contains(ones, highest, slop=-0.02), (product, w, h))
                if scene.vf_product_box is not None:
                    for place_box in scene.vf_boxes.values():
                        self.assertLess(float(place_box.get_stroke_opacity()), 0.1, (product, w, h))

        # The product sentence is spoken during the last step. The finished
        # box has to be up, and the place box gone, before that step writes
        # the last digits.
        row = beat(mode="column", a=364, b=4)
        spec = scene_spec(row, "en")
        scene = _make_scene(spec, [0.4] * step_count(row))
        seen = {}
        original = scene.spend_each

        def watch(index, moves, original=original, scene=scene, seen=seen):
            if index == step_count(row) - 1 and moves:
                first = moves[0]
                built = first() if callable(first) else first
                seen["product"] = float(scene.vf_product_box.get_stroke_opacity())
                seen["places"] = [float(box.get_stroke_opacity()) for box in scene.vf_boxes.values()]
                moves = [lambda built=built: built, *moves[1:]]
            return original(index, moves)

        scene.spend_each = watch
        with tempconfig({
            "pixel_width": 1920,
            "pixel_height": 1080,
            "frame_width": 8.0 * 1920 / 1080,
            "frame_height": 8.0,
            "frame_rate": 15,
            "disable_caching": True,
            "preview": False,
            "write_to_movie": False,
        }):
            scene.render(preview=False)
        self.assertGreater(seen.get("product", 0), 0.8)
        self.assertTrue(seen.get("places"))
        for opacity in seen["places"]:
            self.assertLess(opacity, 0.1)

        # 5 × 305 = 1525 names the product earlier in the last step than
        # 364 × 4. Every product digit has to be fully written before that
        # sentence, including the new leading 1.
        row = beat(mode="column", a=305, b=5)
        spec = scene_spec(row, "en")
        scene = _make_scene(spec, [8.0] * step_count(row))
        written = {"plays": 0, "ready": False}
        original_play = scene.play
        original_spend = scene.spend_each

        def watch_spend(index, moves, original_spend=original_spend, written=written):
            written["last"] = index == step_count(row) - 1
            written["plays"] = 0
            return original_spend(index, moves)

        def watch_play(*args, original_play=original_play, scene=scene, written=written, **kwargs):
            result = original_play(*args, **kwargs)
            if written.get("last"):
                written["plays"] += 1
                if written["plays"] == 2:
                    written["ready"] = all(
                        float(digit.get_fill_opacity()) > 0.8
                        for digit in scene.vf_answers.values()
                    )
                    written["box"] = float(scene.vf_product_box.get_stroke_opacity())
                    written["places"] = [
                        float(box.get_stroke_opacity()) for box in scene.vf_boxes.values()
                    ]
            return result

        scene.spend_each = watch_spend
        scene.play = watch_play
        with tempconfig({
            "pixel_width": 1920,
            "pixel_height": 1080,
            "frame_width": 8.0 * 1920 / 1080,
            "frame_height": 8.0,
            "frame_rate": 15,
            "disable_caching": True,
            "preview": False,
            "write_to_movie": False,
        }):
            scene.render(preview=False)
        self.assertTrue(written.get("ready"))
        self.assertGreater(written.get("box", 0), 0.8)
        for opacity in written.get("places") or []:
            self.assertLess(opacity, 0.1)

        # A product that stays inside the places of a used to write its last
        # digit later in the last step, after the product sentence. 72, 900,
        # 891 and 824 have to be fully written, inside the finished box, by
        # the same early move that already finishes 120 and 115.
        for product_a, product_b in ((18, 4), (300, 3), (297, 3), (412, 2), (24, 5), (23, 5)):
            row = beat(mode="column", a=product_a, b=product_b)
            spec = scene_spec(row, "en")
            scene = _make_scene(spec, [8.0] * step_count(row))
            written = {"plays": 0, "ready": False}
            original_play = scene.play
            original_spend = scene.spend_each

            def watch_spend(index, moves, original_spend=original_spend, written=written, row=row):
                written["last"] = index == step_count(row) - 1
                written["plays"] = 0
                return original_spend(index, moves)

            def watch_play(*args, original_play=original_play, scene=scene, written=written, **kwargs):
                result = original_play(*args, **kwargs)
                if written.get("last"):
                    written["plays"] += 1
                    if written["plays"] == 2:
                        written["ready"] = all(
                            float(digit.get_fill_opacity()) > 0.8
                            for digit in scene.vf_answers.values()
                        )
                        written["box"] = float(scene.vf_product_box.get_stroke_opacity())
                        written["places"] = [
                            float(box.get_stroke_opacity()) for box in scene.vf_boxes.values()
                        ]
                return result

            scene.spend_each = watch_spend
            scene.play = watch_play
            with tempconfig({
                "pixel_width": 1920,
                "pixel_height": 1080,
                "frame_width": 8.0 * 1920 / 1080,
                "frame_height": 8.0,
                "frame_rate": 15,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene.render(preview=False)
            self.assertTrue(written.get("ready"), (product_a, product_b))
            self.assertGreater(written.get("box", 0), 0.8, (product_a, product_b))
            for opacity in written.get("places") or []:
                self.assertLess(opacity, 0.1, (product_a, product_b))

    def test_column_div_share_exchange_zero_and_remainder(self):
        """Share, exchange, a zero quotient place, and a remainder stay readable."""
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

        self.assertEqual(column_div_plan(68, 2)["quotient"], 34)
        self.assertEqual(column_div_plan(72, 3)["quotient"], 24)
        self.assertEqual(column_div_plan(432, 4)["written"][1], 0)
        self.assertEqual(column_div_plan(257, 6)["remainder"], 5)
        self.assertEqual(scene_problems(beat(mode="column", a=68, b=2)), [])
        self.assertIn(
            "share_groups mode must be share or group.",
            scene_problems({
                "visual": "animated", "scene": "share_groups", "mode": "column", "part": "fair",
                "n": 12, "d": 3,
                "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
                "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            }),
        )

        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render(row, w, h, lang="en"):
            spec = scene_spec(row, lang)
            scene = _make_scene(spec, [0.3] * step_count(row))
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
            for digit in (getattr(scene, "vf_answers", {}) or {}).values():
                self.assertGreaterEqual(float(digit.height) * unit, floor - 1, label)
            rem = getattr(scene, "vf_remainder", None)
            if rem is not None:
                self.assertGreaterEqual(float(rem.height) * unit, floor - 1, label)

        samples = [
            ("share", beat(mode="share", a=68, b=2)),
            ("column68", beat(mode="column", a=68, b=2)),
            ("exchange", beat(mode="column", a=72, b=3)),
            ("zero", beat(mode="column", a=432, b=4)),
            ("lead", beat(mode="column", a=156, b=3)),
            ("remain", beat(mode="column", a=257, b=6)),
            ("check", beat(mode="check", a=257, b=6)),
            ("unfinished", beat(mode="unfinished", a=257, b=6, q=41, r=11)),
            ("zh", beat(mode="column", a=432, b=4)),
        ]
        for name, row in samples:
            lang = "zh" if name == "zh" else "en"
            wide = render(row, 1920, 1080, lang)
            inside(wide, 1920, 1080, name + " 16:9")
            tall = render(row, 1080, 1920, lang)
            inside(tall, 1080, 1920, name + " 9:16")

        zero = render(beat(mode="column", a=432, b=4), 1920, 1080)
        self.assertEqual(zero.vf_total, 108)
        self.assertEqual(str(zero.vf_answers[1].text), "0")
        remain = render(beat(mode="column", a=257, b=6), 1080, 1920)
        self.assertEqual(remain.vf_total, 42)
        self.assertEqual(str(remain.vf_remainder.text), "5")

        def ready_digits(scene):
            answers = getattr(scene, "vf_answers", {}) or {}
            if not answers:
                return False
            if not all(float(digit.get_fill_opacity()) > 0.8 for digit in answers.values()):
                return False
            rem = getattr(scene, "vf_remainder", None)
            if rem is not None and float(rem.get_fill_opacity()) <= 0.8:
                return False
            return True

        for a, b in ((68, 2), (72, 3), (432, 4), (156, 3), (257, 6), (615, 3), (79, 3), (326, 4)):
            row = beat(mode="column", a=a, b=b)
            spec = scene_spec(row, "en")
            scene = _make_scene(spec, [8.0] * step_count(row))
            written = {"plays": 0, "ready": False}
            original_play = scene.play
            original_spend = scene.spend_each

            def watch_spend(index, moves, original_spend=original_spend, written=written, row=row):
                written["last"] = index == step_count(row) - 1
                written["plays"] = 0
                return original_spend(index, moves)

            def watch_play(*args, original_play=original_play, scene=scene, written=written, **kwargs):
                result = original_play(*args, **kwargs)
                if written.get("last"):
                    written["plays"] += 1
                    if written["plays"] == 1:
                        written["ready"] = ready_digits(scene)
                        fact = getattr(scene, "vf_fact", None)
                        written["fact"] = fact is None or float(fact.get_fill_opacity()) > 0.8
                        rem_row = getattr(scene, "vf_rem_row", None)
                        written["rem_row"] = rem_row is None or float(rem_row.get_fill_opacity()) > 0.8
                        written["box"] = float(scene.vf_quot_box.get_stroke_opacity())
                return result

            scene.spend_each = watch_spend
            scene.play = watch_play
            with tempconfig({
                "pixel_width": 1920,
                "pixel_height": 1080,
                "frame_width": 8.0 * 1920 / 1080,
                "frame_height": 8.0,
                "frame_rate": 15,
                "disable_caching": True,
                "preview": False,
                "write_to_movie": False,
            }):
                scene.render(preview=False)
            self.assertTrue(written.get("ready"), (a, b))
            self.assertTrue(written.get("fact"), (a, b))
            self.assertTrue(written.get("rem_row"), (a, b))
            self.assertGreater(written.get("box", 0), 0.8, (a, b))
            for digit in scene.vf_answers.values():
                self.assertGreater(float(digit.get_fill_opacity()), 0.8, (a, b))
            self.assertGreater(float(scene.vf_remainder.get_fill_opacity()), 0.8, (a, b))

    def test_p3_multiply_takeaway_chips_keep_one_size(self):
        """P3-NUM-08's last takeaway row keeps the same chip size as the rows above."""
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()
        lesson = load_lesson(P3 / "P3-NUM-08.yaml")
        takeaway = next(item for item in lesson["beats"] if item["id"] == "takeaway")
        self.assertEqual(
            takeaway_cue_picture(takeaway["cues"][-1]),
            ("tiles", (213, 3, 639, 305, 5, 1525), "split"),
        )

        def chips_of(cue):
            found = []

            def walk(mob):
                kids = list(getattr(mob, "submobjects", []) or [])
                texts = [getattr(kid, "text", None) for kid in kids]
                if any(text for text in texts) and len(kids) == 2:
                    found.append(mob)
                    return
                for kid in kids:
                    walk(kid)

            walk(cue)
            return found

        for lang in ("en", "zh", "zh_hk"):
            spec = scene_spec(takeaway, lang)
            for w, h in ((1920, 1080), (1080, 1920)):
                scene = _make_scene(spec, [0.3] * step_count(takeaway))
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
                rows = [row[0] for row in scene.vf_takeaway_rows]
                heights = []
                for cue in rows:
                    chips = chips_of(cue)
                    self.assertTrue(chips, lang)
                    heights.append(min(float(chip.height) for chip in chips))
                last = chips_of(rows[-1])
                self.assertEqual(len(last), 6, lang)
                labels = []
                for chip in last:
                    labels.extend(getattr(kid, "text", "") for kid in chip.submobjects if getattr(kid, "text", ""))
                self.assertEqual(labels, ["213", "3", "639", "305", "5", "1525"], lang)
                # Two rows of three, one calculation on each line.
                self.assertGreater(float(last[0].get_center()[1]), float(last[3].get_center()[1]) + 0.05, lang)
                self.assertAlmostEqual(float(last[0].get_center()[1]), float(last[2].get_center()[1]), places=2)
                self.assertAlmostEqual(float(last[3].get_center()[1]), float(last[5].get_center()[1]), places=2)
                above = min(heights[:-1])
                self.assertGreaterEqual(heights[-1], above * 0.92, (lang, w, h, heights))
                self.assertLessEqual(heights[-1], max(heights[:-1]) * 1.05, (lang, w, h, heights))
                prev_bottom = float(scene.vf_takeaway_rows[2].get_bottom()[1])
                self.assertGreater(prev_bottom, float(rows[-1].get_top()[1]) + 0.02, (lang, w, h))
                if h > w:
                    word = scene.vf_takeaway_rows[3][1]
                    self.assertGreater(float(rows[-1].get_bottom()[1]), float(word.get_top()[1]) + 0.02, (lang, w, h))

    def test_five_digit_polish_lines_up_compares_and_chips(self):
        """Compare icons, heading rows, Chinese places, and numeral chips."""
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

        def render(beat, w, h, lang):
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

        def texts_under(mob, found, seen=None):
            if seen is None:
                seen = set()
            if id(mob) in seen:
                return
            seen.add(id(mob))
            text = getattr(mob, "text", None)
            if text:
                found.append(str(text).replace(" ", ""))
            children = list(getattr(mob, "submobjects", []) or []) + list(getattr(mob, "mobjects", []) or [])
            for sub in children:
                texts_under(sub, found, seen)

        def pictures(scene):
            found = []
            seen = set()

            def walk(mob):
                if id(mob) in seen:
                    return
                seen.add(id(mob))
                if len(getattr(mob, "vf_names", []) or []) >= 5 and getattr(mob, "vf_columns", None):
                    found.append(mob)
                children = list(getattr(mob, "submobjects", []) or []) + list(getattr(mob, "mobjects", []) or [])
                for sub in children:
                    walk(sub)

            for mob in scene.mobjects:
                walk(mob)
            return found

        compare = spoken(scene="number_blocks", mode="compare", a=42617, b=46217, symbol=True)
        four = spoken(scene="number_blocks", mode="compare", a=2034, b=9999, symbol=True)
        for lang in ("en", "zh", "zh_hk"):
            scene = render(compare, 1920, 1080, lang)
            left_num, right_num = scene.vf_numbers
            self.assertLess(
                abs(float(left_num.get_center()[1]) - float(right_num.get_center()[1])),
                0.03,
                lang,
            )
            pics = sorted(pictures(scene), key=lambda pic: float(pic.get_center()[0]))
            self.assertEqual(len(pics), 2, lang)
            for kind in ("ten_thousands", "thousands", "hundreds", "tens", "ones"):
                left_head = pics[0].vf_columns[kind].vf_head
                right_head = pics[1].vf_columns[kind].vf_head
                self.assertLess(
                    abs(float(left_head.get_center()[1]) - float(right_head.get_center()[1])),
                    0.04,
                    f"{kind} {lang}",
                )
            if lang != "en":
                expected = ["万", "千", "百", "十", "个"] if lang == "zh" else ["萬", "千", "百", "十", "個"]
                for pic in pics:
                    shown = [pic.vf_columns[kind].vf_head.text for kind in (
                        "ten_thousands", "thousands", "hundreds", "tens", "ones",
                    )]
                    self.assertEqual(shown, expected, lang)
                    self.assertNotIn("十位", shown, lang)
        uneven = render(four, 1920, 1080, "en")
        old_left, old_right = uneven.vf_numbers
        self.assertGreater(
            abs(float(old_left.get_center()[1]) - float(old_right.get_center()[1])),
            0.08,
        )

        takeaway = spoken(
            scene="lesson_takeaway",
            motif="track",
            title_en="Compare",
            title_zh="比较",
            title_zh_hk="比較",
            cues=[
                {"kind": "compare", "a": 46152, "b": 46812},
                {"kind": "compare", "a": 42617, "b": 46217},
                {"kind": "tiles", "values": [52170, 52701, 52710]},
                {"kind": "tiles", "values": [4509, 40509]},
            ],
            s1_en="Hundreds.",
            s2_en="Thousands.",
            s3_en="Order.",
            s4_en="Repair.",
            s1_zh="百。",
            s2_zh="千。",
            s3_zh="次序。",
            s4_zh="改正。",
            s1_zh_hk="百。",
            s2_zh_hk="千。",
            s3_zh_hk="次序。",
            s4_zh_hk="改正。",
        )
        tight = spoken(
            scene="lesson_takeaway",
            motif="track",
            title_en="Tiles",
            title_zh="数",
            title_zh_hk="數",
            cues=[
                {"kind": "tiles", "values": [1200, 3400]},
                {"kind": "tiles", "values": [12]},
                {"kind": "tiles", "values": [34]},
            ],
            s1_en="Two.",
            s1_zh="两个。",
            s1_zh_hk="兩個。",
        )
        for lang in ("en", "zh", "zh_hk"):
            for w, h in ((1920, 1080), (1080, 1920)):
                unit = h / 8.0
                scene = render(takeaway, w, h, lang)
                rows = scene.vf_takeaway_rows
                compared = []
                chips = []
                for row in rows:
                    cue = row[0]
                    cards = getattr(cue, "vf_compare_cards", None)
                    if cards:
                        compared.append(cards)
                    else:
                        chips.append(cue)
                self.assertEqual(len(compared), 2, f"{lang} {w}x{h}")
                for cards in compared:
                    for card in cards:
                        written = []
                        texts_under(card, written)
                        numeral = str(card.vf_value)
                        self.assertEqual(written.count(numeral), 1, f"{numeral} {lang} {w}x{h}")
                        self.assertGreater(
                            float(card.vf_number.get_bottom()[1]),
                            float(card.vf_bundles.get_top()[1]) - 0.02,
                            f"{numeral} {lang} {w}x{h}",
                        )
                self.assertEqual(len(chips), 2, f"{lang} {w}x{h}")
                order_gap = None
                for cue, expected in (
                    (chips[0], ["52170", "52701", "52710"]),
                    (chips[1], ["4509", "40509"]),
                ):
                    labels = []
                    texts_under(cue, labels)
                    self.assertEqual(labels, expected, f"{lang} {w}x{h}")
                    tiles = list(cue.submobjects)
                    self.assertEqual(len(tiles), len(expected))
                    gaps = [
                        (float(right.get_left()[0]) - float(left.get_right()[0])) * unit
                        for left, right in zip(tiles, tiles[1:])
                    ]
                    for gap in gaps:
                        self.assertGreaterEqual(gap, 16, f"{expected} {lang} {w}x{h}")
                    if expected[0] == "52170":
                        order_gap = min(gaps)
                small = render(tight, w, h, lang)
                short = small.vf_takeaway_rows[0][0]
                pair = list(short.submobjects)
                old_gap = (float(pair[1].get_left()[0]) - float(pair[0].get_right()[0])) * unit
                self.assertLess(old_gap, order_gap, f"{lang} {w}x{h}")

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

    def test_wide_columns_and_mixed_calc_stay_clear_in_both_frames(self):
        """Four-digit columns and mixed calculations stay inside both frames."""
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

        def mixed(**extra):
            row = {
                "visual": "animated", "scene": "mixed_calc",
                "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
                "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
                "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
            }
            row.update(extra)
            return row

        plain = column(op="add", a=248, b=176)
        self.assertNotIn("wide", scene_spec(plain, "en"))
        self.assertEqual(scene_spec(plain, "en")["width"], 3)
        across = column(op="sub", a=4052, b=1768, wide=True)
        self.assertEqual(scene_problems(across), [])
        self.assertEqual(step_count(across), 5)
        chained = column(op="chain", a=4052, b=1768, c=839, signs="-+", wide=True)
        self.assertEqual(scene_problems(chained), [])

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
            ink = [mob for mob in group.get_family() if getattr(mob, "text", "") and shown(mob)]
            for i, a in enumerate(ink):
                for b in ink[i + 1:]:
                    self.assertFalse(overlaps(a, b), f"{a.text} overlaps {b.text}")

        wide = (1920, 1080)
        tall = (1080, 1920)
        kept = render(plain, "en", *wide, [0.3, 0.4, 0.4, 0.5])
        self.assertEqual([kept.vf_headers[i].text for i in (2, 1, 0)], ["H", "T", "O"])
        self.assertEqual(kept.vf_total, 424)
        borrowed = render(across, "zh", *wide, [0.25, 0.35, 0.45, 0.35, 0.4])
        self.assertEqual([borrowed.vf_headers[i].text for i in (3, 2, 1, 0)], ["千", "百", "十", "个"])
        self.assertEqual([borrowed.vf_answers[i].text for i in range(4)], ["4", "8", "2", "2"])
        self.assertEqual(borrowed.vf_total, 2284)
        hong = render(across, "zh_hk", *tall, [0.25, 0.35, 0.45, 0.35, 0.4])
        self.assertEqual(hong.vf_headers[3].text, "千")
        self.assertEqual(hong.vf_headers[0].text, "個")
        chain = render(chained, "en", *tall, [0.3, 0.4, 0.5])
        self.assertEqual(chain.vf_first_result.text, "2284")
        self.assertEqual(chain.vf_final_result.text, "3123")

        grouped = mixed(mode="brackets", a=18, b=6, c=3, inner="+", outer="×", group="left")
        opened = render(grouped, "en", *wide, [0.4, 0.0, 0.0])
        self.assertGreaterEqual(float(opened.vf_box.get_stroke_opacity()), 0.0)
        collapsed = render(grouped, "zh", *tall, [0.3, 0.5, 0.0])
        self.assertEqual(collapsed.vf_mid.vf_mobs[0].text, "24")
        self.assertGreaterEqual(float(collapsed.vf_box.get_stroke_opacity()), 0.9)
        finished = render(grouped, "zh_hk", *wide, [0.25, 0.35, 0.5])
        self.assertEqual(finished.vf_finish.vf_mobs[-1].text, "72")
        self.assertEqual(finished.vf_total, 72)
        right = render(
            mixed(mode="brackets", a=48, b=16, c=8, inner="+", outer="-", group="right"),
            "en", *tall, [0.25, 0.35, 0.5],
        )
        self.assertEqual(right.vf_total, 24)
        twins = render(
            mixed(mode="twins", a=2, b=3, c=4, d=2, left="+", right="+", join="×"),
            "zh", *wide, [0.25, 0.35, 0.5],
        )
        self.assertEqual(twins.vf_total, 30)
        compare = render(mixed(mode="compare", a=18, b=6, c=3), "en", *wide, [0.25, 0.35, 0.5])
        self.assertEqual(compare.vf_plain.vf_mid.vf_mobs[-1].text, "36")
        self.assertEqual(compare.vf_grouped.vf_mid.vf_mobs[-1].text, "72")
        stacked = render(mixed(mode="compare", a=18, b=6, c=3), "zh_hk", *tall, [0.25, 0.35, 0.5])
        self.assertGreater(
            float(stacked.vf_plain.get_bottom()[1]),
            float(stacked.vf_grouped.get_top()[1]) - 0.02,
        )
        priority = render(
            mixed(mode="priority", a=45, b=12, c=3, op="+"),
            "en", *tall, [0.25, 0.35, 0.5],
        )
        self.assertEqual(priority.vf_mid.vf_mobs[2].text, "36")
        self.assertEqual(priority.vf_total, 81)
        products = render(
            mixed(mode="products", a=24, b=3, c=16, d=2, op="-"),
            "zh", *wide, [0.25, 0.35, 0.5],
        )
        self.assertEqual(products.vf_total, 40)
        for scene, w, h in (
            (kept, *wide),
            (borrowed, *wide),
            (hong, *tall),
            (chain, *tall),
            (finished, *wide),
            (collapsed, *tall),
            (right, *tall),
            (twins, *wide),
            (compare, *wide),
            (stacked, *tall),
            (priority, *tall),
            (products, *wide),
        ):
            inside(scene, w, h)
            unit = h / 8.0
            floor = 46 if w > h else 52
            self.assertGreaterEqual(float(scene.vf_title.height) * unit, floor - 1)

    def test_fraction_model_stays_clear_in_both_frames(self):
        """Fraction strips, sets, and same-size overlays stay inside both frames."""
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
            ink = [mob for mob in group.get_family() if getattr(mob, "text", "") and shown(mob)]
            for i, a in enumerate(ink):
                for b in ink[i + 1:]:
                    self.assertFalse(overlaps(a, b), f"{a.text} overlaps {b.text}")

        wide = (1920, 1080)
        tall = (1080, 1920)
        equal = render(
            fraction(mode="equal", widths=[1, 3], marked=1, numerals=False, ask=True),
            "en", *wide, [0.3, 0.4, 0.5],
        )
        self.assertEqual(equal.vf_answer.text, "No")
        sheets = render(
            fraction(mode="equal", widths=[1, 1], also_widths=[1, 1], marked=1, numerals=False),
            "zh", *tall, [0.3, 0.4, 0.5],
        )
        marked = render(fraction(mode="mark", parts=4, marked=3), "zh_hk", *wide, [0.3, 0.4, 0.5])
        self.assertEqual(marked.vf_answer.text, "3/4")
        whole_set = render(fraction(mode="set", total=12, marked=3, also_total=6), "en", *tall, [0.3, 0.4, 0.5])
        self.assertEqual(whole_set.vf_answer.text, "3/6")
        none = render(fraction(mode="bounds", parts=5, marked=0, kind="bar"), "zh", *wide, [0.3, 0.4, 0.5])
        self.assertEqual(none.vf_answer.text, "零")
        full = render(fraction(mode="bounds", parts=5, marked=5, kind="set"), "zh_hk", *tall, [0.3, 0.4, 0.5])
        self.assertEqual(full.vf_answer.text, "一個整體")
        overlay = render(
            fraction(mode="overlay", a_marked=1, a_parts=2, b_marked=2, b_parts=4, c_marked=3, c_parts=6, ask=True),
            "en", *wide, [0.3, 0.4, 0.5],
        )
        self.assertEqual(overlay.vf_answer.text, "Yes")
        mismatch = render(
            fraction(mode="overlay", a_marked=1, a_parts=3, b_marked=3, b_parts=6, ask=True),
            "zh_hk", *tall, [0.3, 0.4, 0.5],
        )
        self.assertEqual(mismatch.vf_answer.text, "唔係")
        joined = render(fraction(mode="join", parts=8, a=2, b=3), "en", *wide, [0.3, 0.4, 0.5])
        self.assertEqual(joined.vf_answer.text, "5")
        triple = render(fraction(mode="join", parts=6, a=1, b=2, c=2), "zh", *tall, [0.3, 0.4, 0.5])
        self.assertEqual(triple.vf_answer.text, "5")
        letters = [mob.text for mob in triple.vf_joined.vf_letters]
        self.assertEqual(letters, ["A", "B", "B", "C", "C"])
        outline_top = float(triple.vf_joined.vf_outline.get_top()[1])
        for tag in triple.vf_joined.vf_letters:
            self.assertGreater(float(tag.get_bottom()[1]), outline_top)
        removed = render(fraction(mode="remove", parts=8, marked=7, removed=2), "zh_hk", *wide, [0.3, 0.4, 0.5])
        self.assertEqual(removed.vf_answer.text, "5")
        two_groups = render(
            fraction(mode="remove", parts=8, marked=7, removed=2, removed_b=3),
            "en", *tall, [0.3, 0.4, 0.5],
        )
        self.assertEqual(two_groups.vf_answer.text, "2")
        remain_letters = [mob.text for mob in two_groups.vf_remain.vf_letters]
        self.assertEqual(remain_letters, ["A", "A", "B", "B", "B"])
        two_groups_wide = render(
            fraction(mode="remove", parts=8, marked=7, removed=2, removed_b=3),
            "zh", *wide, [0.3, 0.4, 0.5],
        )
        two_groups_hk = render(
            fraction(mode="remove", parts=8, marked=7, removed=2, removed_b=3),
            "zh_hk", *wide, [0.3, 0.4, 0.5],
        )

        def title_gap(scene):
            letter_top = max(float(tag.get_top()[1]) for tag in scene.vf_remain.vf_letters)
            return float(scene.vf_title.get_bottom()[1]) - letter_top

        join_gap = float(joined.vf_title.get_bottom()[1]) - max(
            float(tag.get_top()[1]) for tag in joined.vf_joined.vf_letters
        )
        self.assertGreater(join_gap, 0.12)
        for scene in (two_groups, two_groups_wide, two_groups_hk):
            self.assertGreaterEqual(title_gap(scene), join_gap - 0.02)
            self.assertGreater(
                float(scene.vf_title.get_bottom()[1]),
                float(scene.vf_remain.vf_outline.get_top()[1]) + 0.2,
            )
        stacked = marked.vf_fraction
        self.assertGreater(float(stacked.vf_numerator.get_bottom()[1]), float(stacked.vf_bar.get_top()[1]))
        self.assertLess(float(stacked.vf_denominator.get_top()[1]), float(stacked.vf_bar.get_bottom()[1]))
        for scene, w, h in (
            (equal, *wide),
            (sheets, *tall),
            (marked, *wide),
            (whole_set, *tall),
            (none, *wide),
            (full, *tall),
            (overlay, *wide),
            (mismatch, *tall),
            (joined, *wide),
            (triple, *tall),
            (removed, *wide),
            (two_groups, *tall),
            (two_groups_wide, *wide),
            (two_groups_hk, *wide),
        ):
            inside(scene, w, h)
            unit = h / 8.0
            floor = 46 if w > h else 52
            self.assertGreaterEqual(float(scene.vf_title.height) * unit, floor - 1)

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

    def test_kilometre_and_millimetre_pictures_stay_opt_in(self):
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
                    found.append(text.replace(" ", "").replace("\n", ""))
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
        self.assertFalse(hasattr(aligned.vf_picture, "vf_spaces"))
        sections = render(self._spoken(
            scene="measure_line", mode="kilometre", action="sections", n=10,
            title_en="Ten sections",
        ), 1280, 720)
        self.assertEqual(sections.vf_picture.vf_spaces, 10)
        self.assertEqual(len(sections.vf_picture.vf_bars), 10)
        self.assertIn("1000", texts(sections.vf_picture.vf_equation))
        less = render(self._spoken(
            scene="measure_line", mode="kilometre", action="compare", a=2, b=5,
            context="length", kind="tunnel", title_en="Tunnels",
        ), 1280, 720)
        self.assertIn("2<5", texts(less.vf_picture.vf_verdict))
        widths = [round(float(card.width), 3) for card in less.vf_picture.vf_cards]
        self.assertEqual(len(set(widths)), 1, widths)
        more = render(self._spoken(
            scene="measure_line", mode="kilometre", action="compare", a=7, b=4,
            context="distance", kind="route", title_en="Routes",
        ), 1280, 720)
        self.assertIn("7>4", texts(more.vf_picture.vf_verdict))
        zoom = render(self._spoken(
            scene="measure_line", mode="millimetre", action="zoom", cm=1,
            title_en="Ten spaces",
        ), 1280, 720)
        self.assertEqual(len(zoom.vf_picture.vf_spaces), 10)
        self.assertEqual(len(zoom.vf_picture.vf_ticks), 11)
        away = render(self._spoken(
            scene="measure_line", mode="millimetre", action="strip", a=6, b=23,
            title_en="Not 23",
        ), 1280, 720)
        self.assertEqual(away.vf_picture.vf_length, 17)
        self.assertIn("17mm", texts(away.vf_picture.vf_answer))
        self.assertNotIn("23mm", texts(away.vf_picture.vf_answer))
        dots = render(self._spoken(
            scene="measure_line", mode="millimetre", action="dots", a=5, b=22,
            title_en="Dots",
        ), 1280, 720)
        self.assertEqual(dots.vf_picture.vf_length, 17)
        for w, h, floor in ((1920, 1080, 48), (1080, 1920, 56)):
            for beat in (
                dict(scene="measure_line", mode="kilometre", action="sections", n=10, title_en="Ten sections"),
                dict(scene="measure_line", mode="kilometre", action="compare", a=4, b=3, context="length", kind="tunnel", title_en="Compare"),
                dict(scene="measure_line", mode="millimetre", action="zoom", cm=1, title_en="Zoom"),
                dict(scene="measure_line", mode="millimetre", action="strip", a=0, b=18, title_en="Zero"),
                dict(scene="measure_line", mode="millimetre", action="compound", cm=2, mm=7, title_en="Compound"),
                dict(scene="measure_line", mode="millimetre", action="units", n=3, item="screw", unit="mm", title_en="Units"),
            ):
                drawn = render(self._spoken(**beat), w, h)
                self.assertEqual(low_labels(drawn, floor), [], (beat["action"], w, h))

    def test_seconds_timing_and_meridiem_forward_stay_opt_in(self):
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
                    found.append(text.replace(" ", "").replace("\n", ""))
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

        plain = render(self._spoken(
            scene="day_time", mode="forward", hour=3, minute=50, duration=20, ask="finish",
            title_en="Finish",
        ), 1280, 720)
        self.assertNotIn("a.m.", texts(plain.vf_picture))
        zero = render(self._spoken(
            scene="day_time", mode="seconds", part="zero", title_en="Start at zero",
        ), 1280, 720)
        self.assertEqual(zero.vf_picture.vf_start, 0)
        self.assertIn("0", texts(zero.vf_picture))
        symbol = render(self._spoken(
            scene="day_time", mode="seconds", part="symbol", title_en="Symbol",
        ), 1280, 720)
        self.assertIn("Second", texts(symbol.vf_picture.vf_answer))
        minute = render(self._spoken(
            scene="day_time", mode="seconds", part="minute", title_en="Sixty",
        ), 1280, 720)
        self.assertEqual(len(minute.vf_picture.vf_ticks), 60)
        self.assertIn("60seconds=1minute", texts(minute.vf_picture.vf_equation))
        fair = render(self._spoken(
            scene="day_time", mode="timing", part="fair", title_en="Fair",
        ), 1280, 720)
        self.assertIn("No", texts(fair.vf_picture.vf_verdict))
        compare = render(self._spoken(
            scene="day_time", mode="timing", part="compare", a=27, b=26, title_en="Compare",
        ), 1280, 720)
        self.assertIn("B", texts(compare.vf_picture.vf_verdict))
        bridge = render(self._spoken(
            scene="day_time", mode="forward", hour=8, minute=45, duration=30, ask="finish",
            meridiem="am", bridge=True, title_en="Bridge",
        ), 1280, 720)
        drawn = texts(bridge.vf_picture)
        self.assertIn("8:45a.m.", drawn)
        self.assertIn("9:00a.m.", drawn)
        self.assertIn("9:15a.m.", drawn)
        self.assertIn("8:75", drawn)
        for w, h, floor in ((1920, 1080, 48), (1080, 1920, 56)):
            for beat in (
                dict(scene="day_time", mode="seconds", part="zero", title_en="Zero"),
                dict(scene="day_time", mode="seconds", part="symbol", title_en="Symbol"),
                dict(scene="day_time", mode="seconds", part="minute", title_en="Minute"),
                dict(scene="day_time", mode="timing", part="fair", title_en="Fair"),
                dict(scene="day_time", mode="timing", part="estimate", title_en="Estimate"),
                dict(scene="day_time", mode="timing", part="compare", a=27, b=26, title_en="Compare"),
                dict(
                    scene="day_time", mode="forward", hour=8, minute=45, duration=30,
                    ask="finish", meridiem="am", bridge=True, title_en="Bridge",
                ),
                dict(
                    scene="day_time", mode="forward", hour=10, minute=45, duration=35,
                    ask="elapsed", meridiem="am", bridge=True, title_en="Elapsed",
                ),
                dict(
                    scene="day_time", mode="forward", hour=9, minute=10, duration=35,
                    ask="start", meridiem="am", bridge=True, title_en="Start",
                ),
                dict(
                    scene="day_time", mode="hours", ask="elapsed",
                    hour=8, minute=0, period="am", end_hour=1, end_minute=0,
                    end_period="pm", duration=5, title_en="Hours",
                ),
            ):
                shown = render(self._spoken(**beat), w, h)
                self.assertEqual(low_labels(shown, floor), [], (beat.get("part") or beat.get("mode"), w, h))
        elapsed = render(self._spoken(
            scene="day_time", mode="forward", hour=10, minute=45, duration=35,
            ask="elapsed", meridiem="am", bridge=True, title_en="Elapsed",
        ), 1280, 720)
        drawn = texts(elapsed.vf_picture)
        self.assertIn("10:45a.m.", drawn)
        self.assertIn("11:00a.m.", drawn)
        self.assertIn("11:20a.m.", drawn)
        self.assertIn("+15", drawn)
        self.assertIn("+20", drawn)
        start = render(self._spoken(
            scene="day_time", mode="forward", hour=9, minute=10, duration=35,
            ask="start", meridiem="am", bridge=True, title_en="Start",
        ), 1280, 720)
        drawn_start = texts(start.vf_picture)
        self.assertIn("9:10a.m.", drawn_start)
        self.assertIn("8:35a.m.", drawn_start)
        hours = render(self._spoken(
            scene="day_time", mode="hours", ask="elapsed",
            hour=8, minute=0, period="am", end_hour=1, end_minute=0,
            end_period="pm", duration=5, title_en="Hours",
        ), 1280, 720)
        drawn_hours = texts(hours.vf_picture)
        self.assertIn("8:00a.m.", drawn_hours)
        self.assertIn("12noon", drawn_hours)
        self.assertIn("1:00p.m.", drawn_hours)

    def test_clock24_stays_opt_in_and_draws_the_clock24_parts(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts

        prepare_fonts()

        def render(beat, w, h, lang="en"):
            spec = scene_spec(beat, lang)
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
                    found.append(text.replace(" ", "").replace("\n", ""))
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

        def overlaps(a, b, slop=0.02):
            return not (
                float(a.get_right()[0]) < float(b.get_left()[0]) + slop
                or float(b.get_right()[0]) < float(a.get_left()[0]) + slop
                or float(a.get_top()[1]) < float(b.get_bottom()[1]) + slop
                or float(b.get_top()[1]) < float(a.get_bottom()[1]) + slop
            )

        plain = render(self._spoken(
            scene="day_time", mode="clock", hour=3, minute=0, hand="hour",
            title_en="Three",
        ), 1280, 720)
        self.assertNotIn("Unclear", texts(plain.vf_picture))
        self.assertNotIn("07:05", texts(plain.vf_picture))
        context = render(self._spoken(
            scene="day_time", mode="clock24", part="context", title_en="Day part",
        ), 1280, 720)
        drawn = texts(context.vf_picture)
        self.assertIn("7:30", drawn)
        self.assertIn("1:00", drawn)
        self.assertIn("Unclear", drawn)
        self.assertIn("07:30", drawn)
        self.assertIn("19:30", drawn)
        self.assertIn("02:07", drawn)
        self.assertIn("14:07", drawn)
        self.assertIn("Different", drawn)
        pairs = render(self._spoken(
            scene="day_time", mode="clock24", part="pairs", title_en="Pairs",
        ), 1280, 720)
        drawn_pairs = texts(pairs.vf_picture)
        self.assertIn("HH:MM", drawn_pairs)
        self.assertIn("09:07", drawn_pairs)
        self.assertIn("9:7", drawn_pairs)
        self.assertIn("00:05", drawn_pairs)
        self.assertIn("12:05", drawn_pairs)
        self.assertIn("07:05", drawn_pairs)
        self.assertIn("16:07", drawn_pairs)
        to24 = render(self._spoken(
            scene="day_time", mode="clock24", part="to24", title_en="To 24",
        ), 1280, 720)
        drawn_to24 = texts(to24.vf_picture)
        self.assertIn("07:05", drawn_to24)
        self.assertIn("16:08", drawn_to24)
        self.assertIn("16:07", drawn_to24)
        self.assertIn("12:00", drawn_to24)
        self.assertIn("24:00", drawn_to24)
        self.assertIn("00:00", drawn_to24)
        self.assertIn("00:15", drawn_to24)
        self.assertIn("12:15", drawn_to24)
        to12 = render(self._spoken(
            scene="day_time", mode="clock24", part="to12", title_en="To 12",
        ), 1280, 720)
        drawn_to12 = texts(to12.vf_picture)
        self.assertIn("20:09", drawn_to12)
        self.assertIn("8:09", drawn_to12)
        self.assertIn("07:05", drawn_to12)
        self.assertIn("7:05", drawn_to12)
        self.assertIn("16:07", drawn_to12)
        self.assertIn("4:07", drawn_to12)
        self.assertIn("00:00", drawn_to12)
        self.assertIn("12:00", drawn_to12)
        dayends = render(self._spoken(
            scene="day_time", mode="clock24", part="dayends", title_en="Day ends",
        ), 1280, 720)
        drawn_ends = texts(dayends.vf_picture)
        self.assertIn("00:00", drawn_ends)
        self.assertIn("24:00", drawn_ends)
        self.assertIn("24:05", drawn_ends)
        self.assertIn("00:05", drawn_ends)
        self.assertIn("12:00", drawn_ends)
        zh_to12 = render(self._spoken(
            scene="day_time", mode="clock24", part="to12", title_en="To 12",
            title_zh="读出", title_zh_hk="讀出",
        ), 1280, 720, "zh")
        drawn_zh = texts(zh_to12.vf_picture)
        self.assertIn("晚上8:09", drawn_zh)
        self.assertIn("上午7:05", drawn_zh)
        self.assertIn("下午4:07", drawn_zh)
        zh_bits = [
            piece.text.replace(" ", "")
            for piece in zh_to12.vf_picture.get_family()
            if isinstance(getattr(piece, "text", None), str)
        ]
        for bit in zh_bits:
            self.assertNotIn("8:09晚上", bit)
            self.assertNotIn("7:05上午", bit)
            self.assertNotIn("4:07下午", bit)
        for lang in ("en", "zh", "zh_hk"):
            for w, h, floor in ((1920, 1080, 48), (1080, 1920, 56)):
                for part in ("context", "pairs", "to24", "to12", "dayends"):
                    shown = render(self._spoken(
                        scene="day_time", mode="clock24", part=part, title_en=part,
                        title_zh=part, title_zh_hk=part,
                    ), w, h, lang)
                    self.assertEqual(low_labels(shown, floor), [], (part, lang, w, h))
                    labels = [
                        piece for piece in shown.vf_picture.get_family()
                        if isinstance(getattr(piece, "text", None), str) and piece.text.strip()
                    ]
                    for index, left in enumerate(labels):
                        for right in labels[index + 1:]:
                            if left is right:
                                continue
                            self.assertFalse(
                                overlaps(left, right),
                                (part, lang, w, h, left.text, right.text),
                            )
                reading = load_lesson(P3 / "P3-EVY-21.yaml")
                bounds = load_lesson(P3 / "P3-EVY-22.yaml")
                for lesson in (reading, bounds):
                    for beat in lesson["beats"]:
                        if beat.get("scene") != "day_time":
                            continue
                        shown = render(beat, w, h, lang)
                        self.assertEqual(low_labels(shown, floor), [], (beat.get("id"), lang, w, h))
                        labels = [
                            piece for piece in shown.vf_picture.get_family()
                            if isinstance(getattr(piece, "text", None), str) and piece.text.strip()
                        ]
                        for index, left in enumerate(labels):
                            for right in labels[index + 1:]:
                                if left is right:
                                    continue
                                self.assertFalse(
                                    overlaps(left, right),
                                    (beat.get("id"), lang, w, h, left.text, right.text),
                                )
                                for line in str(left.text).split("\n"):
                                    if line.strip():
                                        self.assertNotEqual(len(line.strip()), 1, (beat.get("id"), lang, left.text))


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


    def test_pair_labels_keep_a_gap(self):
        """Adjacent pair labels stay at least 12px apart, in every language and aspect."""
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
        for i, (_a0, a1) in enumerate(dark_runs):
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
            for i, (_a0, a1) in enumerate(runs):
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


class ParallelQuadLayoutTest(unittest.TestCase):
    """parallel_quad stays caption-safe in 16:9 and 9:16 for en, zh, and zh_hk."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_parallel_quad_layout_both_frames_and_languages(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from mux import caption_safe_top

        prepare_fonts()

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def render(beat, w, h, lang):
            spec = {"scene": "parallel_quad", "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.35, 0.4, 0.4])
                scene.render(preview=False)
                return scene

        beats = (
            self._spoken(
                scene="parallel_quad", mode="lines", short=True,
                points=[[[0, 0], [10, -2]], [[0, 3], [10, 1]]],
                title_en="Same gap", title_zh="间距相同", title_zh_hk="間距相同",
            ),
            self._spoken(
                scene="parallel_quad", mode="lines", short=True,
                points=[[[0, 0], [10, 0]], [[0, 4], [10, -2]]],
                title_en="They meet", title_zh="它们相交", title_zh_hk="佢哋相交",
            ),
            self._spoken(
                scene="parallel_quad", mode="slide", slope=0,
                title_en="Slide", title_zh="滑动", title_zh_hk="滑動",
            ),
            self._spoken(
                scene="parallel_quad", mode="slide", slope=1,
                title_en="Sloping pair", title_zh="倾斜一组", title_zh_hk="傾斜一組",
            ),
            self._spoken(
                scene="parallel_quad", mode="quad",
                points=[[0, 0], [5, 0], [7, 3], [2, 3]],
                parallel="both", ticks=True,
                lengths={"AB": "7 cm", "BC": "3 cm", "CD": "?", "DA": "3 cm"},
                reveal={"CD": "7 cm"},
                title_en="ABCD", title_zh="四边形ABCD", title_zh_hk="四邊形ABCD",
            ),
            self._spoken(
                scene="parallel_quad", mode="quad",
                points=[[0, 6], [-4, 6], [-4, 0], [0, 0]],
                parallel="both", right_angles=True, highlight_pair="BC-DA",
                title_en="Rectangle", title_zh="长方形", title_zh_hk="長方形",
            ),
        )
        frames = ((1280, 720), (720, 1280), (1920, 1080), (1080, 1920))
        for beat in beats:
            for lang in ("en", "zh", "zh_hk"):
                for w, h in frames:
                    scene = render(beat, w, h, lang)
                    portrait = h > w
                    floor = 56.0 * (h / 1920.0) if portrait else 48.0 * (h / 1080.0)
                    unit = h / 8.0
                    fh = 8.0
                    fw = 8.0 * w / h
                    safe_px = caption_safe_top(h)
                    bottom = fh / 2 - (safe_px / float(h)) * fh + 0.08
                    top = fh / 2 - 0.12
                    left, right = -fw / 2 + 0.12, fw / 2 - 0.12
                    title = scene.vf_title
                    self.assertGreaterEqual(float(title.get_left()[0]), left - 0.08, (lang, w, h))
                    self.assertLessEqual(float(title.get_right()[0]), right + 0.08, (lang, w, h))
                    self.assertLessEqual(float(title.get_top()[1]), top + 0.12, (lang, w, h))
                    labels = [mob for mob in scene.vf_labels if float(getattr(mob, "fill_opacity", 1) or 0) > 0.2]
                    for label in labels:
                        pixels = float(label.height) * unit
                        self.assertGreaterEqual(pixels, floor * 0.90, (label_text(label), pixels, floor, lang, w, h))
                        self.assertGreaterEqual(float(label.get_bottom()[1]), bottom - 0.06, (label_text(label), lang, w, h))
                        self.assertGreaterEqual(float(label.get_left()[0]), left - 0.08, (label_text(label), lang, w, h))
                        self.assertLessEqual(float(label.get_right()[0]), right + 0.08, (label_text(label), lang, w, h))
                        self.assertFalse(
                            boxes_overlap(title, label, pad=0.04),
                            (label_text(label), lang, w, h, "title"),
                        )
                    for index, first in enumerate(labels):
                        for second in labels[index + 1:]:
                            self.assertFalse(
                                boxes_overlap(first, second, pad=0.03),
                                (label_text(first), label_text(second), lang, w, h),
                            )
                    if beat["mode"] == "lines":
                        self.assertEqual(len(scene.vf_lines), 2)
                        if scene.vf_parallel:
                            self.assertGreaterEqual(len(scene.vf_gaps), 3)
                            self.assertIsNone(scene.vf_meet)
                        else:
                            self.assertIsNotNone(scene.vf_meet)
                    elif beat["mode"] == "slide":
                        self.assertIsNotNone(scene.vf_tool)
                        self.assertIsNotNone(scene.vf_ruler)
                        self.assertGreaterEqual(len(scene.vf_gaps), 2)
                    else:
                        letters = "".join(label_text(letter) for letter in scene.vf_letters)
                        self.assertEqual(letters, "ABCD")
                        self.assertEqual(len(scene.vf_sides), 4)
                        arrows = {int(group.vf_side): group for group in scene.vf_arrows}
                        ticks = {int(group.vf_side): group for group in scene.vf_ticks}
                        for side, group in arrows.items():
                            opposite = arrows.get((side + 2) % 4)
                            if opposite is None:
                                continue
                            heading = group.vf_dir
                            other = opposite.vf_dir
                            self.assertGreater(
                                heading[0] * other[0] + heading[1] * other[1],
                                0.99,
                                (side, heading, other, lang, w, h),
                            )
                        if arrows and ticks:
                            for side, arrow in arrows.items():
                                tick = ticks.get(side)
                                if tick is None:
                                    continue
                                self.assertAlmostEqual(float(arrow.vf_along), 0.34, places=2)
                                self.assertAlmostEqual(float(tick.vf_along), 0.66, places=2)
                                self.assertFalse(
                                    boxes_overlap(arrow, tick, pad=0.02),
                                    (side, lang, w, h, "arrow-tick"),
                                )
                        elif arrows:
                            for group in arrows.values():
                                self.assertAlmostEqual(float(group.vf_along), 0.5, places=2)
                        elif ticks:
                            for group in ticks.values():
                                self.assertAlmostEqual(float(group.vf_along), 0.5, places=2)
                        for mark in list(scene.vf_arrows) + list(scene.vf_ticks):
                            for label in labels:
                                self.assertFalse(
                                    boxes_overlap(mark, label, pad=0.02),
                                    (label_text(label), lang, w, h, "mark-label"),
                                )


class TriangleCheckLayoutTest(unittest.TestCase):
    """triangle_check stays caption-safe in 16:9 and 9:16 for en, zh, and zh_hk."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_triangle_check_layout_both_frames_and_languages(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from mux import caption_safe_top

        prepare_fonts()

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def render(beat, w, h, lang):
            spec = {"scene": "triangle_check", "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.35, 0.4, 0.4])
                scene.render(preview=False)
                return scene

        beats = (
            self._spoken(
                scene="triangle_check", mode="check", kind="equilateral",
                ticks=True, vertices=True, reveal=True, badges=True,
                title_en="Equal sides", title_zh="等边", title_zh_hk="等邊",
            ),
            self._spoken(
                scene="triangle_check", mode="check", kind="iso_right",
                turn=1, reflect=True, ticks=True, right_angle=True,
                ask="iso_right", verdict=True,
                title_en="Right and equal", title_zh="直角及等边", title_zh_hk="直角及等邊",
            ),
            self._spoken(
                scene="triangle_check", mode="check", kind="iso_right",
                turn=1, reflect=True, ticks=True, right_angle=True,
                reveal=True, badges=True,
                title_en="Every name", title_zh="所有名称", title_zh_hk="所有名稱",
            ),
            self._spoken(
                scene="triangle_check", mode="check", kind="scalene",
                ticks=True, ask="equilateral", verdict=True,
                title_en="Not equilateral", title_zh="不是等边", title_zh_hk="唔係等邊",
            ),
            self._spoken(
                scene="triangle_check", mode="strips", lengths=[3, 4, 5],
                title_en="Close", title_zh="围合", title_zh_hk="圍合",
            ),
            self._spoken(
                scene="triangle_check", mode="strips", lengths=[2, 3, 5],
                title_en="Flat", title_zh="平躺", title_zh_hk="平躺",
            ),
            self._spoken(
                scene="triangle_check", mode="strips", lengths=[2, 3, 6],
                title_en="Gap", title_zh="空隙", title_zh_hk="空隙",
            ),
            self._spoken(
                scene="triangle_check", mode="collinear",
                title_en="Three corners", title_zh="三个顶点", title_zh_hk="三個頂點",
            ),
        )
        frames = ((1280, 720), (720, 1280), (1920, 1080), (1080, 1920))
        for beat in beats:
            for lang in ("en", "zh", "zh_hk"):
                for w, h in frames:
                    scene = render(beat, w, h, lang)
                    portrait = h > w
                    floor = 56.0 * (h / 1920.0) if portrait else 48.0 * (h / 1080.0)
                    unit = h / 8.0
                    fh = 8.0
                    fw = 8.0 * w / h
                    safe_px = caption_safe_top(h)
                    bottom = fh / 2 - (safe_px / float(h)) * fh + 0.08
                    top = fh / 2 - 0.12
                    left, right = -fw / 2 + 0.12, fw / 2 - 0.12
                    title = scene.vf_title
                    self.assertGreaterEqual(float(title.get_left()[0]), left - 0.08, (lang, w, h))
                    self.assertLessEqual(float(title.get_right()[0]), right + 0.08, (lang, w, h))
                    self.assertLessEqual(float(title.get_top()[1]), top + 0.12, (lang, w, h))
                    labels = [mob for mob in scene.vf_labels if float(getattr(mob, "fill_opacity", 1) or 0) > 0.2]
                    for label in labels:
                        pixels = float(label.height) * unit
                        self.assertGreaterEqual(pixels, floor * 0.90, (label_text(label), pixels, floor, lang, w, h))
                        self.assertGreaterEqual(float(label.get_bottom()[1]), bottom - 0.06, (label_text(label), lang, w, h))
                        self.assertGreaterEqual(float(label.get_left()[0]), left - 0.08, (label_text(label), lang, w, h))
                        self.assertLessEqual(float(label.get_right()[0]), right + 0.08, (label_text(label), lang, w, h))
                        self.assertFalse(
                            boxes_overlap(title, label, pad=0.04),
                            (label_text(label), lang, w, h, "title"),
                        )
                    for index, first in enumerate(labels):
                        for second in labels[index + 1:]:
                            self.assertFalse(
                                boxes_overlap(first, second, pad=0.03),
                                (label_text(first), label_text(second), lang, w, h),
                            )
                    marks = list(getattr(scene, "vf_ticks", []) or [])
                    if getattr(scene, "vf_square", None) is not None:
                        marks.append(scene.vf_square)
                    for mark in marks:
                        for label in labels:
                            self.assertFalse(
                                boxes_overlap(mark, label, pad=0.02),
                                (label_text(label), lang, w, h, "mark-label"),
                            )
                    if beat["mode"] == "check" and beat.get("kind") == "iso_right":
                        self.assertIsNotNone(scene.vf_square)
                    if beat["mode"] == "check" and beat.get("badges"):
                        badge_text = " ".join(label_text(mob) for mob in scene.vf_badges)
                        compact = badge_text.replace(" ", "")
                        if beat.get("kind") == "equilateral":
                            self.assertIn("isosceles" if lang == "en" else "等腰", compact)
                            self.assertIn("equilateral" if lang == "en" else ("等边" if lang == "zh" else "等邊"), compact)
                        if beat.get("kind") == "iso_right":
                            self.assertIn("isosceles" if lang == "en" else "等腰", compact)
                            self.assertIn("right-angled" if lang == "en" else "直角", compact)
                            self.assertIn(
                                "isoscelesright-angled" if lang == "en" else "等腰直角",
                                compact,
                            )
                            self.assertIn("," if lang == "en" else "、", compact)
                    if beat["mode"] == "strips":
                        self.assertEqual(len(scene.vf_strips), 2)
                        self.assertIsNotNone(scene.vf_check)
                        left_tip = scene.vf_strips[0].get_end()
                        right_tip = scene.vf_strips[1].get_end()
                        gap = ((left_tip[0] - right_tip[0]) ** 2 + (left_tip[1] - right_tip[1]) ** 2) ** 0.5
                        if beat["lengths"] == [3, 4, 5]:
                            self.assertLess(gap, 0.18, (lang, w, h, "close"))
                        elif beat["lengths"] == [2, 3, 5]:
                            self.assertLess(abs(float(left_tip[1]) - float(scene.vf_lines[0].get_start()[1])), 0.12)
                            self.assertLess(gap, 0.18, (lang, w, h, "flat"))
                        else:
                            self.assertGreater(gap, 0.16, (lang, w, h, "gap"))
                    if beat["mode"] == "check" and beat.get("verdict"):
                        self.assertIsNotNone(scene.vf_verdict)
                        self.assertGreater(float(scene.vf_verdict.get_fill_opacity()), 0.8)
                    if beat["mode"] == "collinear":
                        self.assertEqual(len(scene.vf_sides), 2)
                        self.assertIsNotNone(scene.vf_lift)
                        corner = scene.vf_lift.get_center()
                        left, right = scene.vf_sides
                        self.assertLess(_point_gap(left.get_end(), corner), 0.06, (lang, w, h, "AB-B"))
                        self.assertLess(_point_gap(right.get_start(), corner), 0.06, (lang, w, h, "BC-B"))
                        self.assertGreater(float(left.get_stroke_opacity()), 0.8)
                        self.assertGreater(float(right.get_stroke_opacity()), 0.8)
                        base_y = float(scene.vf_lines[0].get_center()[1])
                        self.assertGreater(float(corner[1]), base_y + 0.35, (lang, w, h, "lifted"))

    def test_collinear_sides_stay_attached_while_corner_lifts(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import prepare_fonts
        from triangle_draw import attach_collinear_sides, triangle_picture

        prepare_fonts()

        def write(text, size=48):
            from manim import Text

            return Text(str(text), font_size=size)

        with tempconfig({
            "pixel_width": 1280, "pixel_height": 720,
            "frame_width": 8.0 * 1280 / 720, "frame_height": 8.0,
            "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
        }):
            picture = triangle_picture({"mode": "collinear"}, write, 0.35)
            attach_collinear_sides(picture)
            start, corner, end = picture.vf_dots
            left, right = picture.vf_sides
            home = corner.get_center().copy()
            lifted = picture.vf_lift_mark.get_center()
            mid = (home + lifted) / 2.0
            corner.move_to(mid)
            left.update()
            right.update()
            self.assertLess(_point_gap(left.get_start(), start.get_center()), 0.04)
            self.assertLess(_point_gap(left.get_end(), corner.get_center()), 0.04)
            self.assertLess(_point_gap(right.get_start(), corner.get_center()), 0.04)
            self.assertLess(_point_gap(right.get_end(), end.get_center()), 0.04)
            self.assertGreater(float(corner.get_center()[1]), float(home[1]) + 0.2)
            self.assertGreater(float(left.get_length()), 0.4)
            self.assertGreater(float(right.get_length()), 0.4)


def _point_gap(left, right) -> float:
    return float(((left[0] - right[0]) ** 2 + (left[1] - right[1]) ** 2) ** 0.5)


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



class PictogramLessonTest(unittest.TestCase):
    """Official pictogram batch. Opt-in, so earlier money lessons stay put."""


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

class CapacityJugLayoutTest(unittest.TestCase):
    """capacity_jug stays caption-safe in 16:9 and 9:16 for en, zh, and zh_hk."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_capacity_jug_layout_both_frames_and_languages(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from mux import caption_safe_top

        prepare_fonts()

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def render(beat, w, h, lang):
            spec = {"scene": "capacity_jug", "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.35, 0.4, 0.4])
                scene.render(preview=False)
                return scene

        beats = (
            self._spoken(
                scene="capacity_jug", mode="meaning", part="full", full_ml=400, now_ml=50,
                title_en="Capacity", title_zh="容量", title_zh_hk="容量",
            ),
            self._spoken(
                scene="capacity_jug", mode="meaning", part="shape",
                title_en="Shape", title_zh="形状", title_zh_hk="形狀",
            ),
            self._spoken(
                scene="capacity_jug", mode="pour", outcome="space",
                title_en="Pour", title_zh="倒水", title_zh_hk="倒水",
            ),
            self._spoken(
                scene="capacity_jug", mode="pour", outcome="equal",
                title_en="Equal", title_zh="相等", title_zh_hk="一樣大",
            ),
            self._spoken(
                scene="capacity_jug", mode="pour", outcome="leftover",
                title_en="Left", title_zh="余水", title_zh_hk="餘水",
            ),
            self._spoken(
                scene="capacity_jug", mode="pour", outcome="unfair",
                title_en="Unfair", title_zh="重来", title_zh_hk="再試",
            ),
            self._spoken(
                scene="capacity_jug", mode="cups", a_cups=3, b_cups=5, same=False,
                title_en="Cups", title_zh="杯", title_zh_hk="杯",
            ),
            self._spoken(
                scene="capacity_jug", mode="cups", a_cups=4, b_cups=6, same=True,
                title_en="Same cup", title_zh="同杯", title_zh_hk="同杯",
            ),
            self._spoken(
                scene="capacity_jug", mode="litres", part="symbol",
                title_en="Litres", title_zh="升", title_zh_hk="升",
            ),
            self._spoken(
                scene="capacity_jug", mode="litres", part="portions",
                title_en="Portions", title_zh="份量", title_zh_hk="份量",
            ),
            self._spoken(
                scene="capacity_jug", mode="litres", part="convert", litres=2,
                title_en="Convert", title_zh="换算", title_zh_hk="換算",
            ),
            self._spoken(
                scene="capacity_jug", mode="scale", part="eye", max_ml=200, step_ml=20, water_ml=20,
                title_en="Eye level", title_zh="平视", title_zh_hk="平視",
            ),
            self._spoken(
                scene="capacity_jug", mode="scale", part="read", max_ml=200, step_ml=20, water_ml=20,
                title_en="Read 20", title_zh="读20", title_zh_hk="讀20",
            ),
            self._spoken(
                scene="capacity_jug", mode="scale", part="read", max_ml=500, step_ml=50, water_ml=100,
                title_en="Read 100", title_zh="读100", title_zh_hk="讀100",
            ),
            self._spoken(
                scene="capacity_jug", mode="scale", part="capacity", max_ml=200, step_ml=20, water_ml=20,
                title_en="Capacity", title_zh="容量", title_zh_hk="容量",
            ),
            self._spoken(
                scene="capacity_jug", mode="records", part="unit",
                title_en="Units", title_zh="单位", title_zh_hk="單位",
            ),
            self._spoken(
                scene="capacity_jug", mode="records", part="mixed", litres=1, ml=30,
                title_en="1030", title_zh="1030", title_zh_hk="1030",
            ),
            self._spoken(
                scene="capacity_jug", mode="records", part="mixed", litres=2, ml=52,
                title_en="2052", title_zh="2052", title_zh_hk="2052",
            ),
        )
        frames = ((1920, 1080), (1080, 1920))
        for beat in beats:
            for lang in ("en", "zh", "zh_hk"):
                for w, h in frames:
                    scene = render(beat, w, h, lang)
                    portrait = h > w
                    floor = 56.0 * (h / 1920.0) if portrait else 48.0 * (h / 1080.0)
                    unit = h / 8.0
                    fh = 8.0
                    fw = 8.0 * w / h
                    safe_px = caption_safe_top(h)
                    bottom = fh / 2 - (safe_px / float(h)) * fh + 0.08
                    top = fh / 2 - 0.12
                    left, right = -fw / 2 + 0.12, fw / 2 - 0.12
                    title = scene.vf_title
                    self.assertGreaterEqual(float(title.get_left()[0]), left - 0.08, (lang, w, h))
                    self.assertLessEqual(float(title.get_right()[0]), right + 0.08, (lang, w, h))
                    self.assertLessEqual(float(title.get_top()[1]), top + 0.12, (lang, w, h))
                    labels = [
                        mob for mob in scene.vf_labels
                        if float(getattr(mob, "fill_opacity", 1) or 0) > 0.2
                    ]
                    for label in labels:
                        pixels = float(label.height) * unit
                        self.assertGreaterEqual(
                            pixels, floor * 0.90, (label_text(label), pixels, floor, lang, w, h),
                        )
                        self.assertGreaterEqual(float(label.get_bottom()[1]), bottom - 0.06, (label_text(label), lang, w, h))
                        self.assertGreaterEqual(float(label.get_left()[0]), left - 0.08, (label_text(label), lang, w, h))
                        self.assertLessEqual(float(label.get_right()[0]), right + 0.08, (label_text(label), lang, w, h))
                        self.assertFalse(boxes_overlap(title, label, pad=0.04), (label_text(label), lang, w, h, "title"))
                    for index, first in enumerate(labels):
                        for second in labels[index + 1:]:
                            self.assertFalse(
                                boxes_overlap(first, second, pad=0.03),
                                (label_text(first), label_text(second), lang, w, h),
                            )
                    drawn = "".join(label_text(mob) for mob in labels)
                    if beat.get("part") == "full":
                        self.assertIn("400", drawn)
                        self.assertIn("50", drawn)
                    if beat.get("part") == "shape":
                        self.assertIn("No" if lang == "en" else ("否" if lang == "zh" else "唔一定"), drawn)
                    if beat.get("outcome") == "equal":
                        self.assertIn("Equal" if lang == "en" else ("相等" if lang == "zh" else "一樣大"), drawn)
                    if beat.get("same") is False:
                        self.assertIn("Unknown" if lang == "en" else ("无法比较" if lang == "zh" else "比較唔到"), drawn)
                    if beat.get("same") is True:
                        self.assertIn("6", drawn)
                        self.assertIn("4", drawn)
                    if beat.get("part") == "symbol":
                        self.assertIn("L", drawn)
                        self.assertIn("mL", drawn)
                    if beat.get("part") == "portions":
                        self.assertIn("1000", drawn)
                    if beat.get("part") == "convert":
                        self.assertIn("2000", drawn)
                    if beat.get("mode") == "scale" and beat.get("water_ml") == 20:
                        self.assertIn("20", drawn)
                    if beat.get("mode") == "scale" and beat.get("water_ml") == 100:
                        self.assertIn("100", drawn)
                    if beat.get("part") == "unit":
                        self.assertIn("200", drawn)
                        self.assertIn("8", drawn)
                    if beat.get("part") == "mixed" and beat.get("ml") == 30:
                        self.assertIn("1030", drawn)
                    if beat.get("part") == "mixed" and beat.get("ml") == 52:
                        self.assertIn("2052", drawn)


class WeightScaleLayoutTest(unittest.TestCase):
    """weight_scale stays caption-safe in 16:9 and 9:16 for en, zh, and zh_hk."""

    def _spoken(self, **extra):
        row = {
            "visual": "animated",
            "s1_en": "One.", "s2_en": "Two.", "s3_en": "Three.",
            "s1_zh": "一。", "s2_zh": "二。", "s3_zh": "三。",
            "s1_zh_hk": "一。", "s2_zh_hk": "二。", "s3_zh_hk": "三。",
        }
        row.update(extra)
        return row

    def test_weight_scale_layout_both_frames_and_languages(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from mux import caption_safe_top

        prepare_fonts()

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def render(beat, w, h, lang):
            spec = {"scene": "weight_scale", "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.35, 0.4, 0.4])
                scene.render(preview=False)
                return scene

        beats = (
            self._spoken(
                scene="weight_scale", mode="meaning", part="hands",
                title_en="Hands", title_zh="双手", title_zh_hk="雙手",
            ),
            self._spoken(
                scene="weight_scale", mode="meaning", part="size",
                title_en="Size", title_zh="大小", title_zh_hk="大細",
            ),
            self._spoken(
                scene="weight_scale", mode="meaning", part="look",
                title_en="Looks", title_zh="外观", title_zh_hk="外觀",
            ),
            self._spoken(
                scene="weight_scale", mode="meaning", part="compare", a_g=62, b_g=53,
                title_en="Grams", title_zh="克", title_zh_hk="克",
            ),
            self._spoken(
                scene="weight_scale", mode="balance", part="empty",
                title_en="Empty", title_zh="空盘", title_zh_hk="空盤",
            ),
            self._spoken(
                scene="weight_scale", mode="balance", part="ready",
                title_en="Ready", title_zh="放好", title_zh_hk="放好",
            ),
            self._spoken(
                scene="weight_scale", mode="balance", part="tilt", a=300, b=100, swapped=False,
                title_en="Tilt", title_zh="倾斜", title_zh_hk="傾斜",
            ),
            self._spoken(
                scene="weight_scale", mode="balance", part="equal", a=200, b=200, swapped=False,
                title_en="Equal", title_zh="一样重", title_zh_hk="一樣重",
            ),
            self._spoken(
                scene="weight_scale", mode="balance", part="swap", a=100, b=300, swapped=True,
                title_en="Swap", title_zh="交换", title_zh_hk="交換",
            ),
            self._spoken(
                scene="weight_scale", mode="balance", part="invalid",
                title_en="Invalid", title_zh="无效", title_zh_hk="無效",
            ),
            self._spoken(
                scene="weight_scale", mode="units", part="choose",
                title_en="Choose", title_zh="选单位", title_zh_hk="揀單位",
            ),
            self._spoken(
                scene="weight_scale", mode="units", part="same", a_units=4, b_units=6,
                title_en="Same units", title_zh="相同单位", title_zh_hk="相同單位",
            ),
            self._spoken(
                scene="weight_scale", mode="units", part="diff", a_units=3, b_units=5,
                title_en="Different", title_zh="不同单位", title_zh_hk="不同單位",
            ),
            self._spoken(
                scene="weight_scale", mode="units", part="range", low=4, high=5,
                title_en="Range", title_zh="范围", title_zh_hk="範圍",
            ),
            self._spoken(
                scene="weight_scale", mode="units", part="note",
                title_en="Note", title_zh="单位", title_zh_hk="單位",
            ),
            self._spoken(
                scene="weight_scale", mode="grams", part="symbol",
                title_en="Units", title_zh="单位", title_zh_hk="單位",
            ),
            self._spoken(
                scene="weight_scale", mode="grams", part="equal",
                title_en="Equal", title_zh="等于", title_zh_hk="等於",
            ),
            self._spoken(
                scene="weight_scale", mode="grams", part="tens",
                title_en="Tens", title_zh="十个", title_zh_hk="十個",
            ),
            self._spoken(
                scene="weight_scale", mode="grams", part="examples",
                title_en="Examples", title_zh="例子", title_zh_hk="例子",
            ),
            self._spoken(
                scene="weight_scale", mode="grams", part="compare", a_kg=2, b_g=900,
                title_en="Compare", title_zh="比较", title_zh_hk="比較",
            ),
            self._spoken(
                scene="weight_scale", mode="grams", part="convert", kg=2,
                title_en="Convert", title_zh="换算", title_zh_hk="換算",
            ),
            self._spoken(
                scene="weight_scale", mode="scales", part="choose",
                title_en="Choose", title_zh="选秤", title_zh_hk="揀秤",
            ),
            self._spoken(
                scene="weight_scale", mode="scales", part="zero",
                title_en="Zero", title_zh="零位", title_zh_hk="零位",
            ),
            self._spoken(
                scene="weight_scale", mode="scales", part="ready",
                title_en="Ready", title_zh="放好", title_zh_hk="放好",
            ),
            self._spoken(
                scene="weight_scale", mode="scales", part="interval", step=20, index=1, max=200,
                title_en="Interval", title_zh="间隔", title_zh_hk="間隔",
            ),
            self._spoken(
                scene="weight_scale", mode="scales", part="read", step=20, index=1, max=200,
                title_en="Read 20", title_zh="读20", title_zh_hk="讀20",
            ),
            self._spoken(
                scene="weight_scale", mode="scales", part="read", step=50, index=2, max=500,
                title_en="Read 100", title_zh="读100", title_zh_hk="讀100",
            ),
            self._spoken(
                scene="weight_scale", mode="scales", part="units",
                title_en="Units", title_zh="单位", title_zh_hk="單位",
            ),
            self._spoken(
                scene="weight_scale", mode="scales", part="picture",
                title_en="Picture", title_zh="图画", title_zh_hk="圖畫",
            ),
            self._spoken(
                scene="weight_scale", mode="records", part="reference",
                title_en="Reference", title_zh="参考", title_zh_hk="參考",
            ),
            self._spoken(
                scene="weight_scale", mode="records", part="estimate",
                title_en="Estimate", title_zh="估计", title_zh_hk="估計",
            ),
            self._spoken(
                scene="weight_scale", mode="records", part="unit",
                title_en="Unit", title_zh="单位", title_zh_hk="單位",
            ),
            self._spoken(
                scene="weight_scale", mode="records", part="mixed", kg=1, g=30,
                title_en="Mixed", title_zh="复名数", title_zh_hk="複名數",
            ),
            self._spoken(
                scene="weight_scale", mode="records", part="mixed", kg=2, g=52,
                title_en="Grams only", title_zh="只记克", title_zh_hk="只記克",
            ),
        )
        frames = ((1920, 1080), (1080, 1920))
        for beat in beats:
            for lang in ("en", "zh", "zh_hk"):
                for w, h in frames:
                    scene = render(beat, w, h, lang)
                    portrait = h > w
                    floor = 56.0 * (h / 1920.0) if portrait else 48.0 * (h / 1080.0)
                    unit = h / 8.0
                    fh = 8.0
                    fw = 8.0 * w / h
                    safe_px = caption_safe_top(h)
                    bottom = fh / 2 - (safe_px / float(h)) * fh + 0.08
                    top = fh / 2 - 0.12
                    left, right = -fw / 2 + 0.12, fw / 2 - 0.12
                    title = scene.vf_title
                    self.assertGreaterEqual(float(title.get_left()[0]), left - 0.08, (lang, w, h))
                    self.assertLessEqual(float(title.get_right()[0]), right + 0.08, (lang, w, h))
                    self.assertLessEqual(float(title.get_top()[1]), top + 0.12, (lang, w, h))
                    labels = []
                    for mob in scene.vf_labels:
                        pieces = [
                            piece for piece in mob.get_family()
                            if isinstance(getattr(piece, "text", None), str) and str(piece.text).strip()
                        ] or [mob]
                        for piece in pieces:
                            if float(getattr(piece, "fill_opacity", 1) or 0) > 0.2:
                                labels.append(piece)
                    for label in labels:
                        pixels = float(label.height) * unit
                        self.assertGreaterEqual(
                            pixels, floor * 0.90, (label_text(label), pixels, floor, lang, w, h),
                        )
                        self.assertGreaterEqual(float(label.get_bottom()[1]), bottom - 0.06, (label_text(label), lang, w, h))
                        self.assertGreaterEqual(float(label.get_left()[0]), left - 0.08, (label_text(label), lang, w, h))
                        self.assertLessEqual(float(label.get_right()[0]), right + 0.08, (label_text(label), lang, w, h))
                        self.assertFalse(boxes_overlap(title, label, pad=0.04), (label_text(label), lang, w, h, "title"))
                    for index, first in enumerate(labels):
                        for second in labels[index + 1:]:
                            self.assertFalse(
                                boxes_overlap(first, second, pad=0.03),
                                (label_text(first), label_text(second), lang, w, h),
                            )
                    drawn = "".join(label_text(mob) for mob in labels)
                    if beat.get("mode") == "meaning" and beat.get("part") == "size":
                        self.assertIn("No" if lang == "en" else ("否" if lang == "zh" else "唔一定"), drawn)
                    if beat.get("mode") == "meaning" and beat.get("part") == "compare":
                        self.assertIn("62", drawn)
                        self.assertIn("53", drawn)
                    if beat.get("mode") == "balance" and beat.get("part") == "tilt":
                        self.assertIn("A", drawn)
                    if beat.get("mode") == "balance" and beat.get("part") == "swap":
                        self.assertIn("B", drawn)
                    if beat.get("mode") == "units" and beat.get("part") == "same":
                        self.assertIn("4", drawn)
                        self.assertIn("6", drawn)
                    if beat.get("mode") == "units" and beat.get("part") == "diff":
                        self.assertIn(
                            "Cannottell" if lang == "en" else ("判断不了" if lang == "zh" else "判斷唔到"),
                            drawn,
                        )
                    if beat.get("mode") == "units" and beat.get("part") == "range":
                        self.assertIn("4", drawn)
                        self.assertIn("5", drawn)
                    if beat.get("mode") == "grams" and beat.get("part") == "compare":
                        self.assertIn("2", drawn)
                        self.assertIn("900", drawn)
                    if beat.get("mode") == "grams" and beat.get("part") == "convert":
                        self.assertIn("2000", drawn)
                    if beat.get("mode") == "scales" and beat.get("part") == "read" and beat.get("index") == 1:
                        self.assertIn("20", drawn)
                    if beat.get("mode") == "scales" and beat.get("part") == "read" and beat.get("index") == 2:
                        self.assertIn("100", drawn)
                    if beat.get("mode") == "records" and beat.get("part") == "mixed" and beat.get("g") == 30:
                        self.assertIn("1030", drawn)
                    if beat.get("mode") == "records" and beat.get("part") == "mixed" and beat.get("g") == 52:
                        self.assertIn("2052", drawn)


class BarChartLayoutTest(unittest.TestCase):
    """bar_chart stays caption-safe, and bar ends match interval count times scale."""

    def test_bar_chart_layout_both_frames_and_languages(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from bar_chart_draw import intervals_for, reading
        from mux import caption_safe_top
        from validate import load_lesson

        prepare_fonts()

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def render(beat, w, h, lang):
            spec = {"scene": "bar_chart", "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.35, 0.4, 0.4])
                scene.render(preview=False)
                return scene

        beats = []
        for name in ("P3-EVY-29", "P3-EVY-30", "P3-EVY-31"):
            lesson = load_lesson(Path(__file__).resolve().parents[1] / "lessons" / "P3" / f"{name}.yaml")
            beats.extend(beat for beat in lesson["beats"] if beat.get("scene") == "bar_chart")
        frames = ((1920, 1080), (1080, 1920))
        for beat in beats:
            for lang in ("en", "zh", "zh_hk"):
                for w, h in frames:
                    scene = render(beat, w, h, lang)
                    portrait = h > w
                    floor = 56.0 * (h / 1920.0) if portrait else 48.0 * (h / 1080.0)
                    unit = h / 8.0
                    fh = 8.0
                    fw = 8.0 * w / h
                    safe_px = caption_safe_top(h)
                    bottom = fh / 2 - (safe_px / float(h)) * fh + 0.08
                    left, right = -fw / 2 + 0.12, fw / 2 - 0.12
                    title = scene.vf_title
                    labels = []
                    for mob in scene.vf_labels:
                        pieces = [
                            piece for piece in mob.get_family()
                            if isinstance(getattr(piece, "text", None), str) and str(piece.text).strip()
                        ] or [mob]
                        for piece in pieces:
                            if float(getattr(piece, "fill_opacity", 1) or 0) > 0.2:
                                labels.append(piece)
                    self.assertTrue(labels, (beat.get("id"), lang, w, h))
                    for label in labels:
                        pixels = float(label.height) * unit
                        self.assertGreaterEqual(
                            pixels, floor * 0.90, (label_text(label), pixels, floor, lang, w, h, beat.get("id")),
                        )
                        self.assertGreaterEqual(float(label.get_bottom()[1]), bottom - 0.06, (label_text(label), lang, w, h))
                        self.assertGreaterEqual(float(label.get_left()[0]), left - 0.08, (label_text(label), lang, w, h))
                        self.assertLessEqual(float(label.get_right()[0]), right + 0.08, (label_text(label), lang, w, h))
                        self.assertFalse(boxes_overlap(title, label, pad=0.04), (label_text(label), lang, w, h, "title"))
                    for index, first in enumerate(labels):
                        for second in labels[index + 1:]:
                            self.assertFalse(
                                boxes_overlap(first, second, pad=0.03),
                                (label_text(first), label_text(second), lang, w, h, beat.get("id")),
                            )
                    axis_nums = [
                        label for label in labels
                        if label_text(label).isdigit()
                    ]
                    axis_nums.sort(key=lambda mob: float(mob.get_center()[0]))
                    for first, second in zip(axis_nums, axis_nums[1:]):
                        same_row = abs(float(first.get_center()[1]) - float(second.get_center()[1])) < 0.08
                        if not same_row:
                            continue
                        gap = float(second.get_left()[0]) - float(first.get_right()[0])
                        self.assertGreaterEqual(
                            gap, 0.08,
                            (label_text(first), label_text(second), gap, lang, w, h, beat.get("id")),
                        )
                    picture = scene.vf_picture
                    lengths = list(getattr(picture, "vf_bar_lengths", []) or [])
                    values = tuple(getattr(picture, "vf_values", ()) or ())
                    scale = int(getattr(picture, "vf_scale", 1) or 1)
                    interval = float(getattr(picture, "vf_interval", 0.0) or 0.0)
                    if lengths and values and interval > 0:
                        for value, length in zip(values, lengths):
                            expected = intervals_for(int(value), scale) * interval
                            self.assertAlmostEqual(float(length), expected, places=5)
                            self.assertEqual(reading(intervals_for(int(value), scale), scale), int(value))
                    drawn = "".join(label_text(mob) for mob in labels)
                    if beat.get("part") == "pictures":
                        self.assertIn("5", drawn)
                    if beat.get("id") == "read-walk" and beat.get("scale") == 1:
                        self.assertIn("1", drawn)
                    if beat.get("id") == "read-bus" and beat.get("scale") == 5:
                        self.assertIn("25", drawn)

    def test_bar_chart_compare_tally_build_layout_and_fractional_ends(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim import _make_scene, prepare_fonts
        from bar_chart_draw import bar_length, intervals_for
        from mux import caption_safe_top
        from validate import load_lesson

        prepare_fonts()
        self.assertAlmostEqual(bar_length(7, 2, 2.0), 3.5 * 2.0)
        self.assertEqual(intervals_for(7, 2) * 2.0, 6.0)

        def boxes_overlap(left, right, pad=0.02):
            return not (
                float(left.get_right()[0]) < float(right.get_left()[0]) - pad
                or float(right.get_right()[0]) < float(left.get_left()[0]) - pad
                or float(left.get_top()[1]) < float(right.get_bottom()[1]) - pad
                or float(right.get_top()[1]) < float(left.get_bottom()[1]) - pad
            )

        def label_text(mob):
            found = []
            for piece in mob.get_family():
                text = getattr(piece, "text", None)
                if isinstance(text, str) and text.strip():
                    found.append(text)
            return "".join(found)

        def render(beat, w, h, lang):
            spec = {"scene": "bar_chart", "lang": lang, "labels": labels_for(beat, lang)}
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                scene = _make_scene(spec, [0.35, 0.4, 0.4])
                scene.render(preview=False)
                return scene

        beats = []
        for name in ("P3-EVY-32", "P3-EVY-33", "P3-EVY-34"):
            lesson = load_lesson(Path(__file__).resolve().parents[1] / "lessons" / "P3" / f"{name}.yaml")
            beats.extend(beat for beat in lesson["beats"] if beat.get("scene") == "bar_chart")
        frames = ((1920, 1080), (1080, 1920))
        for beat in beats:
            for lang in ("en", "zh", "zh_hk"):
                for w, h in frames:
                    scene = render(beat, w, h, lang)
                    portrait = h > w
                    floor = 56.0 * (h / 1920.0) if portrait else 48.0 * (h / 1080.0)
                    unit = h / 8.0
                    fh = 8.0
                    fw = 8.0 * w / h
                    safe_px = caption_safe_top(h)
                    bottom = fh / 2 - (safe_px / float(h)) * fh + 0.08
                    left, right = -fw / 2 + 0.12, fw / 2 - 0.12
                    title = scene.vf_title
                    labels = []
                    for mob in scene.vf_labels:
                        pieces = [
                            piece for piece in mob.get_family()
                            if isinstance(getattr(piece, "text", None), str) and str(piece.text).strip()
                        ] or [mob]
                        for piece in pieces:
                            if float(getattr(piece, "fill_opacity", 1) or 0) > 0.2:
                                labels.append(piece)
                    self.assertTrue(labels, (beat.get("id"), lang, w, h))
                    for label in labels:
                        pixels = float(label.height) * unit
                        self.assertGreaterEqual(
                            pixels, floor * 0.90, (label_text(label), pixels, floor, lang, w, h, beat.get("id")),
                        )
                        self.assertGreaterEqual(float(label.get_bottom()[1]), bottom - 0.06, (label_text(label), lang, w, h))
                        self.assertGreaterEqual(float(label.get_left()[0]), left - 0.08, (label_text(label), lang, w, h))
                        self.assertLessEqual(float(label.get_right()[0]), right + 0.08, (label_text(label), lang, w, h))
                        self.assertFalse(boxes_overlap(title, label, pad=0.04), (label_text(label), lang, w, h, "title"))
                    for index, first in enumerate(labels):
                        for second in labels[index + 1:]:
                            self.assertFalse(
                                boxes_overlap(first, second, pad=0.03),
                                (label_text(first), label_text(second), lang, w, h, beat.get("id")),
                            )
                    picture = scene.vf_picture
                    lengths = list(getattr(picture, "vf_bar_lengths", []) or [])
                    values = tuple(getattr(picture, "vf_values", ()) or ())
                    scale = int(getattr(picture, "vf_scale", 1) or 1)
                    interval = float(getattr(picture, "vf_interval", 0.0) or 0.0)
                    if lengths and values and interval > 0:
                        for value, length in zip(values, lengths):
                            expected = bar_length(value, scale, interval)
                            self.assertAlmostEqual(float(length), expected, places=5)
                            if int(value) % scale == 0:
                                self.assertAlmostEqual(
                                    float(length), intervals_for(int(value), scale) * interval, places=5,
                                )
                    drawn = "".join(label_text(mob) for mob in labels)
                    if beat.get("id") == "between-ticks":
                        self.assertAlmostEqual(float(lengths[0]), 3.5 * interval, places=5)
                    if beat.get("id") == "altogether":
                        self.assertIn("6", drawn)
                    if beat.get("id") == "how-many-more":
                        self.assertIn("8", drawn)
                    if beat.get("id") == "walk-count":
                        self.assertIn("2", drawn)
                    if beat.get("id") == "bus-count":
                        self.assertIn("5", drawn)
                    if beat.get("id") == "check-total":
                        self.assertIn("22", drawn)
                    if beat.get("part") in {"table", "check"} and beat.get("mode") in {"tally", "build"}:
                        header = picture.vf_header
                        rule = picture.vf_rule
                        first = picture.vf_first_row
                        self.assertGreater(
                            float(header.get_bottom()[1]), float(rule.get_y()),
                            (beat.get("id"), lang, w, h, "header-rule"),
                        )
                        self.assertGreater(
                            float(rule.get_y()), float(first.get_top()[1]),
                            (beat.get("id"), lang, w, h, "rule-first-row"),
                        )
                    if beat.get("part") == "fit":
                        status = {
                            "en": ("Willnotfit", "Fits"),
                            "zh": ("放不下", "放得下"),
                            "zh_hk": ("放唔落", "放得落"),
                        }[lang]
                        compact = drawn.replace(" ", "")
                        for word in status:
                            self.assertIn(word, compact, (beat.get("id"), lang, w, h, word, drawn))
                        if portrait and lang == "en":
                            texts = [label_text(mob).replace(" ", "") for mob in labels]
                            self.assertTrue(
                                any("1→6·Willnotfit" in text for text in texts),
                                (beat.get("id"), lang, w, h, texts),
                            )

    def test_bar_chart_cjk_chips_wrap_on_phrase_boundaries(self):
        try:
            require_manim()
        except ManimNotInstalled:
            self.skipTest("Manim is optional")
        from manim import tempconfig

        from anim.fonts import prepare_fonts
        from anim.primitives import styled
        from bar_chart_draw import _copy, _note_font, _note_width, _wrap_lines, bar_cue

        latin, cjk = prepare_fonts()

        def write(text, size=28, latin=latin, cjk=cjk):
            return styled(str(text), latin, cjk, size)

        def lines_of(mob):
            text = getattr(mob, "text", None)
            if isinstance(text, str) and text.strip():
                return [text]
            found = []
            for sub in getattr(mob, "submobjects", []) or []:
                found.extend(lines_of(sub))
            return found

        expected = {
            ("zh", "沿棒形末端读数轴"): ["沿棒形末端", "读数轴"],
            ("zh_hk", "沿棒形末端讀數軸"): ["沿棒形末端", "讀數軸"],
            ("zh", "由零数间隔，不数格线"): ["由零数间隔，", "不数格线"],
            ("zh_hk", "由零數間隔，唔數格線"): ["由零數間隔，", "唔數格線"],
            ("zh", "每格数值差和距离都相等"): ["每格数值差和", "距离都相等"],
            ("zh_hk", "每格數值差同距離都相等"): ["每格數值差同", "距離都相等"],
        }
        frames = ((1080, 1920), (1920, 1080))
        for w, h in frames:
            cfg = {
                "pixel_width": w, "pixel_height": h,
                "frame_width": 8.0 * w / h, "frame_height": 8.0,
                "frame_rate": 8, "disable_caching": True, "preview": False, "write_to_movie": False,
            }
            with tempconfig(cfg):
                size = _note_font()
                max_w = _note_width()
                for (lang, text), want in expected.items():
                    lines = lines_of(_wrap_lines(text, write, size, max_w))
                    self.assertEqual(lines, want, (lang, text, w, h, lines))
                    self.assertEqual("".join(lines), text)
                    self.assertTrue(all(len(line) > 1 for line in lines), lines)
                    for word in ("读数轴", "讀數軸", "距离", "距離"):
                        if word in text:
                            self.assertTrue(any(word in line for line in lines), (word, lines))
                rules = bar_cue(("bars", "parts", "rules", 1, "v", (1, 2, 3), 0), write, "en")
                feature = bar_cue(("bars", "parts", "feature", 1, "v", (1, 2, 3), 1), write, "en")
                vertical = bar_cue(("bars", "build", "vertical", 2, "v", (4, 8, 10), 0), write, "en")
                self.assertIn("Verticalandhorizontal", "".join(lines_of(vertical)).replace(" ", ""))
                # Manim drops the space glyphs from Text.text. The words stay in order.
                self.assertIn("Startatzero", "".join(lines_of(rules)))
                self.assertNotIn("Lengthshowsthenumber", "".join(lines_of(rules)))
                self.assertIn("Lengthshowsthenumber", "".join(lines_of(feature)))
                self.assertEqual(_copy("zh")["start_zero"], "由零开始")
                self.assertEqual(_copy("zh_hk")["start_zero"], "由零開始")
                protected = (
                    "读数轴", "讀數軸", "距离", "距離", "间隔", "間隔", "格线", "格線",
                    "次数", "次數", "两刻度", "兩刻度",
                )
                hk_between = lines_of(_wrap_lines(_copy("zh_hk")["between_ticks"], write, size, max_w))
                self.assertEqual("".join(hk_between), "末端可以喺兩刻度之間")
                self.assertTrue(any("兩刻度" in line for line in hk_between), hk_between)
                self.assertFalse(any(line.endswith("兩") for line in hk_between), hk_between)
                for lang in ("zh", "zh_hk"):
                    for key, value in _copy(lang).items():
                        if key == "cats" or not isinstance(value, str) or len(value) <= 1:
                            continue
                        lines = lines_of(_wrap_lines(value, write, size, max_w))
                        self.assertEqual("".join(lines), value, (lang, key, lines))
                        self.assertTrue(all(len(line) > 1 for line in lines), (lang, key, lines))
                        for word in protected:
                            if word in value:
                                self.assertTrue(any(word in line for line in lines), (lang, key, word, lines))


if __name__ == "__main__":
    unittest.main()
