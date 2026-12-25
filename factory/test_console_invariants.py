"""Author-console invariants for dirty tracking, stages, languages, and save.

These lock the bug classes behind the recent Author Excel dirty-bit fix,
empty s1–s8 overlay editing, deck_slide visual preservation, single-language
Build/Covers/Check, and glossary extras that Excel already keeps.
"""

from __future__ import annotations

import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

FACTORY = Path(__file__).resolve().parent
if str(FACTORY) not in sys.path:
    sys.path.insert(0, str(FACTORY))

import app  # noqa: E402
import catalog  # noqa: E402
from langs import cells_for, declared_languages, script_langs  # noqa: E402
from validate import ALLOWED_VISUALS, load_lesson  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "lessons" / "GAME" / "GAME-M01-GI.yaml"
STAT_M07 = ROOT / "lessons" / "STAT" / "STAT-M07-T01-TWOVR.yaml"
SEED = 20261225
EDIT_TAGS = ("INPUT", "TEXTAREA", "SELECT")
NON_EDIT_TAGS = ("BUTTON", "DETAILS", "SUMMARY", "DIV", "SPAN", "LABEL", "A")


def _png(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with Image.new("RGB", (32, 18), "white") as picture:
        picture.save(path)


class AuthorDirtyControlInvariant(unittest.TestCase):
    def test_author_control_is_edit_matches_the_dirty_tracking_rule(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node is required to evaluate the Author dirty helper")
        page = app.HTML
        start = page.index("function authorControlIsEdit(target)")
        end = page.index("function setupEditor(data)")
        helper = page[start:end]
        rng = random.Random(SEED)
        cases = []
        for tag in EDIT_TAGS + NON_EDIT_TAGS:
            for typ in ("text", "number", "file", "button", "checkbox", ""):
                ident = rng.choice(("", "xlsx-file", "ed-duration", "ul-xlsx", "deck-file"))
                cases.append({"tagName": tag, "type": typ, "id": ident, "nodeType": 1})
        cases.extend([
            {"tagName": "INPUT", "type": "file", "id": "xlsx-file", "nodeType": 1},
            {"tagName": "INPUT", "type": "file", "id": "other-file", "nodeType": 1},
            {"nodeType": 3, "tagName": "TEXTAREA", "type": "", "id": ""},
            None,
        ])
        script = helper + "\nconst cases = " + repr(cases).replace("None", "null") + ";\n"
        script += """
function expected(target) {
  if (!target || target.nodeType !== 1) return false;
  if (target.id === 'xlsx-file' || target.type === 'file') return false;
  return target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT';
}
for (const target of cases) {
  const got = authorControlIsEdit(target);
  const want = expected(target);
  if (got !== want) {
    throw new Error(JSON.stringify({target, got, want}));
  }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "author-dirty-invariant.js"
            path.write_text(script, encoding="utf-8")
            ran = subprocess.run([node, str(path)], check=False, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 0, ran.stderr or ran.stdout)

    def test_every_author_file_input_is_ignored_by_dirty_tracking(self) -> None:
        page = app.HTML
        self.assertIn("target.id === 'xlsx-file' || target.type === 'file'", page)
        self.assertGreaterEqual(page.count('type="file"'), 1)


class OverlayStageInvariant(unittest.TestCase):
    def test_overlay_stages_are_s1_through_sn_for_every_supported_count(self) -> None:
        rng = random.Random(SEED)
        for last in range(1, 9):
            beat = {"id": "slide-02", "visual": "deck_slide"}
            kind = rng.choice(("image", "speech", "both", "stage_alias"))
            for index in range(1, last + 1):
                if kind in {"image", "both"}:
                    beat[f"s{index}_image"] = f"slides/slide-{index:03d}.png"
                if kind in {"speech", "both"}:
                    beat[f"s{index}_en"] = ""
                if kind == "stage_alias":
                    beat[f"stage{index}_zh_hk"] = ""
            with self.subTest(last=last, kind=kind):
                self.assertEqual(app._overlay_stages(beat), [f"s{i}" for i in range(1, last + 1)])
        self.assertEqual(app._overlay_stages({"id": "hook", "en": "Hello."}), [])
        self.assertEqual(
            app._overlay_stages({"s9_image": "slides/slide-009.png", "s8_image": "slides/slide-008.png"}),
            [f"s{i}" for i in range(1, 9)],
        )


class AuthorSaveInvariant(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory(prefix="vf-console-inv-")
        self.root = Path(self._temp.name)
        self.lessons = self.root / "lessons"
        self.lessons.mkdir()
        self._patches = [
            patch.object(app, "LESSONS", self.lessons),
            patch.object(catalog, "LESSONS", self.lessons),
        ]
        for item in self._patches:
            item.start()
        app.invalidate_list_cache()

    def tearDown(self) -> None:
        for item in reversed(self._patches):
            item.stop()
        app.invalidate_list_cache()
        self._temp.cleanup()

    def _inspect_save(self, filename: str) -> dict:
        data = app.lesson_inspect(filename)
        self.assertTrue(data["ok"], data)
        beats = []
        for beat in data["beats"]:
            fields = {}
            for stem in beat.get("stages") or []:
                fields[stem] = beat.get(stem) or {"en": "", "zh": "", "zh_hk": ""}
            beats.append({
                "id": beat["id"],
                "visual": beat["visual"],
                "seconds": str(beat.get("seconds") or ""),
                "title": beat.get("title") or {},
                "script": beat.get("script") or {},
                "fields": fields,
            })
        payload = {
            "title": data.get("title"),
            "objective": data.get("objective"),
            "course": data.get("course"),
            "audience": data.get("audience"),
            "duration": data.get("duration"),
            "beats": beats,
            "glossary": data.get("glossary"),
            "quiz": data.get("quiz"),
        }
        result = app.save_light_edits(filename, payload)
        self.assertTrue(result["ok"], result)
        return result

    def test_noop_save_keeps_integer_seconds_lock_and_glossary_extras(self) -> None:
        for src in (GAME, STAT_M07):
            with self.subTest(lesson=src.name):
                dest = self.lessons / src.name
                shutil.copyfile(src, dest)
                original = load_lesson(dest)
                self._inspect_save(src.name)
                after = load_lesson(dest)
                self.assertEqual(after.get("glossary"), original.get("glossary"))
                self.assertEqual(
                    [type(beat.get("seconds")).__name__ for beat in after["beats"]],
                    [type(beat.get("seconds")).__name__ for beat in original["beats"]],
                )
                self.assertEqual(
                    [beat.get("visual") for beat in after["beats"]],
                    [beat.get("visual") for beat in original["beats"]],
                )

    def test_save_keeps_declared_languages_and_every_allowed_visual(self) -> None:
        folder = self.lessons / "VIS-KEEP"
        slides = folder / "slides"
        visuals = sorted(ALLOWED_VISUALS)
        beats_yaml = ["id: VIS-KEEP", "languages: [en]", "title_en: Visuals", "beats:"]
        payload_beats = []
        for index, visual in enumerate(visuals, start=1):
            bid = f"beat-{index:02d}"
            beats_yaml.extend([
                f"- id: {bid}",
                f"  visual: {visual}",
                "  seconds: 8",
                "  title_en: Card",
                "  en: Spoken line.",
            ])
            if visual == "deck_slide":
                _png(slides / "slide-001.png")
                beats_yaml.append("  image: slides/slide-001.png")
            if visual == "still_image":
                _png(slides / "still.png")
                beats_yaml.append("  image: slides/still.png")
            payload_beats.append({
                "id": bid,
                "visual": visual,
                "seconds": "8",
                "title": {"en": "Card", "zh": "", "zh_hk": ""},
                "script": {"en": "Spoken line.", "zh": "", "zh_hk": ""},
                "fields": {},
            })
        path = folder / "VIS-KEEP.yaml"
        path.write_text("\n".join(beats_yaml) + "\n", encoding="utf-8")
        result = app.save_light_edits("VIS-KEEP.yaml", {"beats": payload_beats, "duration": "80"})
        self.assertTrue(result["ok"], result)
        after = load_lesson(path)
        self.assertEqual(after["languages"], ["en"])
        self.assertEqual([beat["visual"] for beat in after["beats"]], visuals)
        self.assertTrue(all(isinstance(beat["seconds"], int) for beat in after["beats"]))

    def test_empty_overlay_save_keeps_stage_order_and_images(self) -> None:
        folder = self.lessons / "STAGE-KEEP"
        for index in range(1, 9):
            _png(folder / "slides" / f"slide-{index:03d}.png")
        lines = [
            "id: STAGE-KEEP",
            "languages: [en]",
            "title_en: Stages",
            "beats:",
            "- id: slide-01",
            "  visual: deck_slide",
            "  seconds: 8",
            "  image: slides/slide-001.png",
            "  en: Welcome.",
            "- id: slide-02",
            "  visual: deck_slide",
            "  seconds: 8",
            "  image: slides/slide-002.png",
        ]
        fields = {}
        for index in range(1, 9):
            lines.append(f"  s{index}_image: slides/slide-{index:03d}.png")
            lines.append(f'  s{index}_en: ""')
            fields[f"s{index}"] = {"en": "", "zh": "", "zh_hk": ""}
        path = folder / "STAGE-KEEP.yaml"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        inspected = app.lesson_inspect("STAGE-KEEP.yaml")
        staged = next(beat for beat in inspected["beats"] if beat["id"] == "slide-02")
        self.assertEqual(staged["stages"], [f"s{i}" for i in range(1, 9)])
        result = app.save_light_edits("STAGE-KEEP.yaml", {
            "beats": [
                {
                    "id": "slide-01",
                    "visual": "deck_slide",
                    "seconds": "8",
                    "title": {"en": "", "zh": "", "zh_hk": ""},
                    "script": {"en": "Welcome.", "zh": "", "zh_hk": ""},
                    "fields": {},
                },
                {
                    "id": "slide-02",
                    "visual": "deck_slide",
                    "seconds": "8",
                    "title": {"en": "", "zh": "", "zh_hk": ""},
                    "script": {"en": "", "zh": "", "zh_hk": ""},
                    "fields": fields,
                },
            ],
        })
        self.assertTrue(result["ok"], result)
        after = load_lesson(path)
        staged_after = next(beat for beat in after["beats"] if beat["id"] == "slide-02")
        self.assertEqual(staged_after["visual"], "deck_slide")
        self.assertEqual(app._overlay_stages(staged_after), [f"s{i}" for i in range(1, 9)])
        for index in range(1, 9):
            self.assertEqual(staged_after[f"s{index}_image"], f"slides/slide-{index:03d}.png")
        again = app.lesson_inspect("STAGE-KEEP.yaml")
        restaged = next(beat for beat in again["beats"] if beat["id"] == "slide-02")
        self.assertEqual(restaged["stages"], [f"s{i}" for i in range(1, 9)])

    def test_video_clip_inspect_and_save_keep_clip_keys(self) -> None:
        from ff import check_call, ffmpeg_exe

        try:
            ffmpeg_exe()
        except FileNotFoundError:
            self.skipTest("ffmpeg is required to synthesize a video_clip source")
        folder = self.lessons
        clip = folder / "tray.mp4"
        check_call(
            [
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=blue:s=160x90:d=1.000:r=15",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(clip),
            ]
        )
        path = self.lessons / "CLIP-KEEP.yaml"
        path.write_text(
            "\n".join([
                "id: CLIP-KEEP",
                "languages: [en]",
                "title_en: Clips",
                "duration_target_s: 16",
                "beats:",
                "- id: titled",
                "  visual: video_clip",
                "  seconds: 8",
                "  title_en: Watch the tray",
                "  note_en: Hold still",
                "  video: tray.mp4",
                "  video_en: tray.mp4",
                "  video_zh: tray.mp4",
                "  video_zh_hk: tray.mp4",
                "  clip_start: 0",
                "  clip_end: 1",
                "  clip_fit: hold",
                "  clip_audio: mute",
                "  en: Watch the tray.",
                "- id: full",
                "  visual: video_clip",
                "  seconds: 8",
                "  note_en: Full frame",
                "  video: tray.mp4",
                "  clip_start: 0.0",
                "  clip_end: 0.8",
                "  clip_fit: loop",
                "  clip_audio: duck",
                "  en: Watch again.",
            ])
            + "\n",
            encoding="utf-8",
        )
        original = load_lesson(path)
        with patch.dict(os.environ, {"VF_MEDIA_ROOT": str(folder)}):
            inspected = app.lesson_inspect("CLIP-KEEP.yaml")
            self.assertTrue(inspected["ok"], inspected)
            untitled = next(beat for beat in inspected["beats"] if beat["id"] == "full")
            self.assertFalse(any("full: missing title" in gap for gap in inspected.get("gaps") or []))
            self.assertEqual(untitled["video"], "tray.mp4")
            self.assertEqual(untitled["clip_fit"], "loop")
            self.assertEqual(untitled["clip_audio"], "duck")
            self.assertEqual(untitled["note"]["en"], "Full frame")
            titled = next(beat for beat in inspected["beats"] if beat["id"] == "titled")
            self.assertEqual(titled["video_zh"], "tray.mp4")
            self.assertIs(type(titled["clip_start"]), int)
            self.assertIs(type(untitled["clip_start"]), float)
            beats = []
            for beat in inspected["beats"]:
                beats.append({
                    "id": beat["id"],
                    "visual": beat["visual"],
                    "seconds": str(beat.get("seconds") or ""),
                    "title": beat.get("title") or {},
                    "script": beat.get("script") or {},
                    "fields": {"note": beat.get("note") or {"en": "", "zh": "", "zh_hk": ""}},
                    "video": beat.get("video"),
                    "video_en": beat.get("video_en"),
                    "video_zh": beat.get("video_zh"),
                    "video_zh_hk": beat.get("video_zh_hk"),
                    "clip_start": beat.get("clip_start"),
                    "clip_end": beat.get("clip_end"),
                    "clip_fit": beat.get("clip_fit"),
                    "clip_audio": beat.get("clip_audio"),
                })
            result = app.save_light_edits("CLIP-KEEP.yaml", {"beats": beats, "duration": "16"})
        self.assertTrue(result["ok"], result)
        after = load_lesson(path)
        self.assertEqual(after["beats"][0]["visual"], "video_clip")
        self.assertEqual(after["beats"][1]["visual"], "video_clip")
        self.assertEqual(after["beats"][0]["video"], original["beats"][0]["video"])
        self.assertEqual(after["beats"][0]["video_en"], original["beats"][0]["video_en"])
        self.assertEqual(after["beats"][0]["video_zh"], original["beats"][0]["video_zh"])
        self.assertEqual(after["beats"][0]["video_zh_hk"], original["beats"][0]["video_zh_hk"])
        self.assertEqual(after["beats"][0]["clip_start"], original["beats"][0]["clip_start"])
        self.assertEqual(after["beats"][0]["clip_end"], original["beats"][0]["clip_end"])
        self.assertEqual(after["beats"][0]["clip_fit"], original["beats"][0]["clip_fit"])
        self.assertEqual(after["beats"][0]["clip_audio"], original["beats"][0]["clip_audio"])
        self.assertEqual(after["beats"][0]["note_en"], original["beats"][0]["note_en"])
        self.assertEqual(after["beats"][1]["video"], original["beats"][1]["video"])
        self.assertEqual(after["beats"][1]["clip_start"], original["beats"][1]["clip_start"])
        self.assertEqual(after["beats"][1]["clip_end"], original["beats"][1]["clip_end"])
        self.assertEqual(after["beats"][1]["clip_fit"], original["beats"][1]["clip_fit"])
        self.assertEqual(after["beats"][1]["clip_audio"], original["beats"][1]["clip_audio"])
        self.assertEqual(after["beats"][1]["note_en"], original["beats"][1]["note_en"])
        self.assertNotIn("title_en", after["beats"][1])
        self.assertIs(type(after["beats"][0]["clip_start"]), int)
        self.assertIs(type(after["beats"][1]["clip_start"]), float)
        self.assertIs(type(after["beats"][0]["seconds"]), int)


class SingleLanguageConsoleInvariant(unittest.TestCase):
    def test_declared_language_subsets_drive_script_cells(self) -> None:
        allowed = ("en", "zh", "zh_hk")
        subsets = []
        for mask in range(1, 8):
            subsets.append([code for index, code in enumerate(allowed) if mask & (1 << index)])
        for languages in subsets:
            lesson = {"languages": languages, "beats": []}
            with self.subTest(languages=languages):
                self.assertEqual(declared_languages(lesson), [code for code in allowed if code in languages])
                tracks = script_langs(lesson)
                cells = cells_for(lesson)
                self.assertEqual(len(cells), len(tracks))
                for cell, triple in cells.items():
                    self.assertIn(triple[0], tracks)
                    if languages == ["en"]:
                        self.assertEqual(cell, "en")
                        self.assertEqual(tracks, ["en"])


if __name__ == "__main__":
    unittest.main()
