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
import threading
import unittest
from pathlib import Path
from typing import Any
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


    def test_definition_card_whole_speech_survives_two_saves_and_js_keeps_box(self) -> None:
        node = shutil.which("node")
        if node:
            page = app.HTML
            start = page.index("const VISUALS = ")
            end = page.index("let authorDirty = false;")
            helper = page[start:end]
            script = helper + """
function esc(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
const html = beatCard({
  id: 'define',
  visual: 'definition_card',
  seconds: 12,
  title: {en: 'Mean', zh: '均值', zh_hk: '均值'},
  script: {en: 'Whole card narration.', zh: '整卡旁白。', zh_hk: '整卡旁白。'},
  formula: {en: 'x = 1', zh: 'x = 1', zh_hk: 'x = 1'},
  s1: {en: '', zh: '', zh_hk: ''},
  s2: {en: '', zh: '', zh_hk: ''},
}, ['formula', 's1', 's2'], ['en', 'zh', 'zh_hk'], true);
if (!html.includes('data-trio="bs-define"')) {
  throw new Error('bs-define speech box was hidden on definition_card');
}
const overlayHtml = beatCard({
  id: 'slide-02',
  visual: 'deck_slide',
  seconds: 8,
  title: {en: '', zh: '', zh_hk: ''},
  script: {en: 'Frame note.', zh: '', zh_hk: ''},
  stages: ['s1', 's2'],
  s1: {en: '', zh: '', zh_hk: ''},
  s2: {en: '', zh: '', zh_hk: ''},
}, ['s1', 's2'], ['en', 'zh', 'zh_hk'], true);
if (!overlayHtml.includes('data-trio="bs-slide-02"')) {
  throw new Error('bs-slide-02 speech box was hidden on overlay deck_slide with whole-card note');
}
"""
            with tempfile.TemporaryDirectory() as tmp:
                js = Path(tmp) / "beatcard.js"
                js.write_text(script, encoding="utf-8")
                ran = subprocess.run([node, str(js)], check=False, capture_output=True, text=True)
            self.assertEqual(ran.returncode, 0, ran.stderr or ran.stdout)

        path = self.lessons / "WHOLE-SPEECH.yaml"
        path.write_text(
            "\n".join([
                "id: WHOLE-SPEECH",
                "title_en: Whole speech",
                "title_zh: 整卡",
                "title_zh_hk: 整卡",
                "duration_target_s: 12",
                "beats:",
                "- id: define",
                "  visual: definition_card",
                "  seconds: 12",
                "  title_en: Mean",
                "  title_zh: 均值",
                "  title_zh_hk: 均值",
                "  formula_en: x = 1",
                "  formula_zh: x = 1",
                "  en: Keep English.",
                "  zh: 保留简体。",
                "  zh_hk: 保留繁體。",
            ]) + "\n",
            encoding="utf-8",
        )
        for _attempt in range(2):
            inspected = app.lesson_inspect("WHOLE-SPEECH.yaml")
            beat = inspected["beats"][0]
            result = app.save_light_edits("WHOLE-SPEECH.yaml", {
                "beats": [{
                    "id": beat["id"],
                    "original_id": beat["id"],
                    "visual": beat["visual"],
                    "seconds": str(beat["seconds"]),
                    "title": beat["title"],
                    "script": beat["script"],
                    "fields": {
                        "formula": beat["formula"],
                        "s1": {"en": "", "zh": "", "zh_hk": ""},
                        "s2": {"en": "", "zh": "", "zh_hk": ""},
                    },
                }],
            })
            self.assertTrue(result["ok"], result)
            after = load_lesson(path)["beats"][0]
            self.assertEqual(after["en"], "Keep English.")
            self.assertEqual(after["zh"], "保留简体。")
            self.assertEqual(after["zh_hk"], "保留繁體。")
            self.assertNotIn("s1_en", after)
            self.assertNotIn("s1_zh", after)
            self.assertNotIn("s2_en", after)

    def test_overlay_deck_slide_with_whole_note_survives_save(self) -> None:
        folder = self.lessons / "OVL-NOTE"
        _png(folder / "slides" / "slide-001.png")
        _png(folder / "slides" / "slide-002.png")
        path = folder / "OVL-NOTE.yaml"
        path.write_text(
            "\n".join([
                "id: OVL-NOTE",
                "languages: [en]",
                "title_en: Overlay note",
                "beats:",
                "- id: slide-01",
                "  visual: deck_slide",
                "  seconds: 8",
                "  image: slides/slide-001.png",
                "  s1_image: slides/slide-001.png",
                "  s2_image: slides/slide-002.png",
                "  en: Frame note narration.",
            ]) + "\n",
            encoding="utf-8",
        )
        result = app.save_light_edits("OVL-NOTE.yaml", {
            "beats": [{
                "id": "slide-01",
                "original_id": "slide-01",
                "visual": "deck_slide",
                "seconds": "8",
                "title": {"en": "", "zh": "", "zh_hk": ""},
                "script": {},
                "fields": {
                    "s1": {"en": "", "zh": "", "zh_hk": ""},
                    "s2": {"en": "", "zh": "", "zh_hk": ""},
                },
            }],
        })
        self.assertTrue(result["ok"], result)
        after = load_lesson(path)["beats"][0]
        self.assertEqual(after["en"], "Frame note narration.")
        self.assertEqual(after["s1_image"], "slides/slide-001.png")
        self.assertEqual(after["s2_image"], "slides/slide-002.png")

    def test_beat_rename_preserves_extra_fields_and_duplicate_ids(self) -> None:
        path = self.lessons / "RENAME-KEEP.yaml"
        path.write_text(
            "\n".join([
                "id: RENAME-KEEP",
                "languages: [en]",
                "title_en: Rename",
                "beats:",
                "- id: old",
                "  visual: still_image",
                "  seconds: 8",
                "  image: art/one.png",
                "  formula_tex: x^2",
                "  en: First.",
                "- id: dup",
                "  visual: definition_card",
                "  seconds: 8",
                "  formula_en: a = 1",
                "  en: Dup one.",
                "- id: dup",
                "  visual: definition_card",
                "  seconds: 8",
                "  formula_en: b = 2",
                "  en: Dup two.",
            ]) + "\n",
            encoding="utf-8",
        )
        result = app.save_light_edits("RENAME-KEEP.yaml", {
            "beats": [
                {
                    "id": "renamed",
                    "original_id": "old",
                    "visual": "still_image",
                    "seconds": "8",
                    "title": {"en": "", "zh": "", "zh_hk": ""},
                    "script": {"en": "First.", "zh": "", "zh_hk": ""},
                    "fields": {},
                },
                {
                    "id": "dup",
                    "original_id": "dup",
                    "visual": "definition_card",
                    "seconds": "8",
                    "title": {"en": "", "zh": "", "zh_hk": ""},
                    "script": {"en": "Dup one.", "zh": "", "zh_hk": ""},
                    "fields": {},
                },
                {
                    "id": "dup-2",
                    "original_id": "dup",
                    "visual": "definition_card",
                    "seconds": "8",
                    "title": {"en": "", "zh": "", "zh_hk": ""},
                    "script": {"en": "Dup two.", "zh": "", "zh_hk": ""},
                    "fields": {},
                },
            ],
        })
        self.assertTrue(result["ok"], result)
        beats = load_lesson(path)["beats"]
        self.assertEqual(beats[0]["id"], "renamed")
        self.assertEqual(beats[0]["image"], "art/one.png")
        self.assertEqual(beats[0]["formula_tex"], "x^2")
        self.assertEqual(beats[1]["formula_en"], "a = 1")
        self.assertEqual(beats[2]["id"], "dup-2")
        self.assertEqual(beats[2]["formula_en"], "b = 2")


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


class HttpSecurityAndStreamingTests(unittest.TestCase):
    def setUp(self) -> None:
        import catalog
        from http.server import ThreadingHTTPServer

        self._tmp = tempfile.TemporaryDirectory(prefix="vf-http-sec-")
        self.root = Path(self._tmp.name)
        self.lessons = self.root / "lessons"
        self.out = self.root / "out"
        self.lessons.mkdir()
        self.out.mkdir()
        (self.out / "sample.bin").write_bytes(b"0123456789abcdefghij")
        self._patches = [
            patch.object(app, "LESSONS", self.lessons),
            patch.object(catalog, "LESSONS", self.lessons),
            patch.dict(os.environ, {"VF_OUT": str(self.out)}),
        ]
        for p in self._patches:
            p.start()
        self._saved_job = dict(app._job)
        with app._job_lock:
            app._job["status"] = "idle"
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=10)
        with app._job_lock:
            app._job.clear()
            app._job.update(self._saved_job)
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _req(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        raw_content_length: str | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        import http.client

        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            if raw_content_length is not None:
                conn.putrequest(method, path)
                for k, v in (headers or {}).items():
                    conn.putheader(k, v)
                conn.putheader("Content-Length", raw_content_length)
                conn.endheaders()
                if body:
                    conn.send(body)
            else:
                conn.request(method, path, body=body, headers=headers or {})
            res = conn.getresponse()
            data = res.read()
            hdrs = {k.lower(): v for k, v in res.getheaders()}
            return res.status, hdrs, data
        finally:
            conn.close()

    def _multipart(self, filename: str, content: bytes, boundary: str = "----vfsec") -> tuple[str, bytes]:
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            "Content-Type: application/x-yaml\r\n\r\n"
        ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
        return f"multipart/form-data; boundary={boundary}", body

    def test_host_origin_csrf_and_security_headers(self) -> None:
        import re as _re

        status, hdrs, page = self._req("GET", "/")
        self.assertEqual(status, 200)
        self.assertEqual(hdrs.get("x-content-type-options"), "nosniff")
        self.assertEqual(hdrs.get("x-frame-options"), "DENY")
        self.assertIn("default-src 'self'", hdrs.get("content-security-policy", ""))
        m = _re.search(rb'<meta name="vf-csrf" content="([^"]+)">', page)
        assert m is not None
        csrf = m.group(1).decode("utf-8")

        status, _h, _d = self._req("GET", "/", headers={"Host": "evil.example:8765"})
        self.assertEqual(status, 403)
        status, _h, _d = self._req(
            "POST",
            "/api/quiz",
            body=b"{}",
            headers={"Host": "evil.example:8765", "Content-Type": "application/json"},
        )
        self.assertEqual(status, 403)

        status, _h, _d = self._req(
            "POST",
            "/api/quiz",
            body=b"{}",
            headers={"Origin": "https://evil.example", "Content-Type": "application/json"},
        )
        self.assertEqual(status, 403)
        status, _h, _d = self._req(
            "POST",
            "/api/quiz",
            body=b"{}",
            headers={"Sec-Fetch-Site": "cross-site", "Content-Type": "application/json"},
        )
        self.assertEqual(status, 403)

        origin = f"http://127.0.0.1:{self.port}"
        status, _h, _d = self._req(
            "POST",
            "/api/quiz",
            body=b"{}",
            headers={"Origin": origin, "Content-Type": "application/json"},
        )
        self.assertEqual(status, 403)
        status, _h, _d = self._req(
            "POST",
            "/api/quiz",
            body=b"{}",
            headers={"Origin": origin, "X-VF-CSRF": "wrong", "Content-Type": "application/json"},
        )
        self.assertEqual(status, 403)
        status, _h, _d = self._req(
            "POST",
            "/api/quiz",
            body=b"{}",
            headers={"Origin": origin, "X-VF-CSRF": csrf, "Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)

    def test_content_length_and_json_validation(self) -> None:
        for bad_len in ("abc", "-5"):
            status, _h, _d = self._req(
                "POST",
                "/api/quiz",
                headers={"Content-Type": "application/json"},
                raw_content_length=bad_len,
            )
            self.assertEqual(status, 400, bad_len)
        status, _h, _d = self._req(
            "POST",
            "/api/quiz",
            headers={"Content-Type": "application/json"},
            raw_content_length=str(app.JSON_POST_MAX_BYTES + 1),
        )
        self.assertEqual(status, 413)
        status, _h, _d = self._req(
            "POST",
            "/api/quiz",
            body=b"{not-json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        status, _h, _d = self._req(
            "POST",
            "/api/quiz",
            body=b"[1, 2, 3]",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)

    def test_upload_rejects_traversal_reserved_and_invalid_yaml_and_accepts_valid(self) -> None:
        valid = b"id: UP-OK\ntitle_en: Uploaded\nbeats: []\n"
        for bad_name in ("../evil.yaml", "sub\\evil.yaml", "CON.yaml", "notyaml.txt"):
            ctype, body = self._multipart(bad_name, valid)
            status, _h, _d = self._req("POST", "/api/upload", body=body, headers={"Content-Type": ctype})
            self.assertEqual(status, 400, bad_name)
        for bad_body in (b"- just\n- a\n- list\n", b": [unclosed", b"\xff\xfe"):
            ctype, body = self._multipart("UP-BAD.yaml", bad_body)
            status, _h, _d = self._req("POST", "/api/upload", body=body, headers={"Content-Type": ctype})
            self.assertEqual(status, 400)
        ctype, body = self._multipart("UP-OK.yaml", valid)
        status, _h, data = self._req("POST", "/api/upload", body=body, headers={"Content-Type": ctype})
        self.assertEqual(status, 200, data)
        saved = self.lessons / "UP" / "UP-OK.yaml"
        self.assertTrue(saved.is_file())
        self.assertEqual(saved.read_bytes(), valid)

    def test_media_head_and_byte_ranges(self) -> None:
        status, hdrs, data = self._req("HEAD", "/media/sample.bin")
        self.assertEqual(status, 200)
        self.assertEqual(hdrs.get("accept-ranges"), "bytes")
        self.assertEqual(hdrs.get("content-length"), "20")
        self.assertEqual(data, b"")

        status, hdrs, data = self._req("GET", "/media/sample.bin", headers={"Range": "bytes=0-9"})
        self.assertEqual(status, 206)
        self.assertEqual(hdrs.get("content-range"), "bytes 0-9/20")
        self.assertEqual(data, b"0123456789")

        status, hdrs, data = self._req("GET", "/media/sample.bin", headers={"Range": "bytes=-5"})
        self.assertEqual(status, 206)
        self.assertEqual(hdrs.get("content-range"), "bytes 15-19/20")
        self.assertEqual(data, b"fghij")

        status, hdrs, data = self._req("GET", "/media/sample.bin", headers={"Range": "bytes=10-"})
        self.assertEqual(status, 206)
        self.assertEqual(hdrs.get("content-range"), "bytes 10-19/20")
        self.assertEqual(data, b"abcdefghij")

        status, hdrs, data = self._req("GET", "/media/sample.bin", headers={"Range": "bytes=99999-"})
        self.assertEqual(status, 416)
        self.assertEqual(hdrs.get("content-range"), "bytes */20")
        self.assertEqual(data, b"")

    def test_concurrent_api_build_returns_409(self) -> None:
        entered = threading.Event()
        release = threading.Event()

        def fake_build(*_args: Any, **_kwargs: Any) -> None:
            entered.set()
            release.wait(timeout=5)
            with app._job_lock:
                app._job["status"] = "idle"

        with patch.object(app, "run_build", side_effect=fake_build):
            results: list[int] = []
            barrier = threading.Barrier(2)

            def fire() -> None:
                barrier.wait(timeout=5)
                st, _h, _d = self._req(
                    "POST",
                    "/api/build",
                    body=b'{"file":"X.yaml"}',
                    headers={"Content-Type": "application/json"},
                )
                results.append(st)

            t1 = threading.Thread(target=fire)
            t2 = threading.Thread(target=fire)
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)
            entered.wait(timeout=5)
            release.set()
        self.assertEqual(sorted(results), [200, 409])


class ConsoleXssEscapingTests(unittest.TestCase):
    def test_js_helpers_escape_xss_and_block_javascript_urls(self) -> None:
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("node is required to evaluate console JS helpers")

        def extract_fn(src: str, sig: str) -> str:
            start = src.index(sig)
            depth = 0
            started = False
            for i in range(start, len(src)):
                ch = src[i]
                if ch == "{":
                    depth += 1
                    started = True
                elif ch == "}":
                    depth -= 1
                    if started and depth == 0:
                        return src[start : i + 1]
            raise AssertionError(f"Unclosed JS function: {sig}")

        page = app.HTML
        snippet = "\n".join([
            "const selected = ''; const moduleContext = '';",
            "const TRACK_PILL = {en:'EN'};",
            "const els = {};",
            "const document = { getElementById: (id) => (els[id] = els[id] || { innerHTML: '', style: {}, textContent: '' }) };",
            "function tabCount() {}",
            extract_fn(page, "function esc(s)"),
            extract_fn(page, "function safeHref(u)"),
            extract_fn(page, "function langPillText(r)"),
            extract_fn(page, "function cardHtml(r)"),
            extract_fn(page, "function showQuiz(urls)"),
            extract_fn(page, "function showCovers(urls)"),
            """
const payload = '<img src=x onerror=alert(1)>';
if (esc(payload).includes('<img')) throw new Error('esc failed');
if (!esc("a'b").includes('&#39;')) throw new Error('esc single quote failed');
if (safeHref('javascript:alert(1)') !== '#') throw new Error('safeHref allowed javascript:');
if (safeHref('//evil.example/x') !== '#') throw new Error('safeHref allowed protocol-relative');
if (safeHref('/media/a.mp4') !== '/media/a.mp4') throw new Error('safeHref broke relative media path');
const card = cardHtml({file: payload, id: payload, title_en: payload, kind: 'lesson', beats: 1, valid: true});
if (card.includes('<img')) throw new Error('cardHtml unescaped');
showQuiz(['javascript:alert(1)', '/media/<img src=x onerror=alert(1)>.html']);
if (!els.quizbox.innerHTML.includes('href="#"') || els.quizbox.innerHTML.includes('href="javascript:') || els.quizbox.innerHTML.includes('<img')) {
  throw new Error('showQuiz unescaped');
}
showCovers(['javascript:alert(1)/a_<img src=x>.png']);
if (els.covers.innerHTML.includes('javascript:') || els.covers.innerHTML.includes('<img src=x>')) {
  throw new Error('showCovers unescaped');
}
""",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            js = Path(tmp) / "xss-check.js"
            js.write_text(snippet, encoding="utf-8")
            ran = subprocess.run([node, str(js)], capture_output=True, text=True, check=False)
        self.assertEqual(ran.returncode, 0, ran.stderr or ran.stdout)


class Batch3MinicourseAndJsInvariants(unittest.TestCase):
    def test_minicourse_endpoints_return_expected_shape(self) -> None:
        import yaml

        with tempfile.TemporaryDirectory(prefix="vf-mc-inv-") as tmp:
            root = Path(tmp)
            lessons_dir = root / "lessons"
            modules_dir = root / "modules"
            minis_dir = root / "minicourses"
            out_dir = root / "out"
            lessons_dir.mkdir()
            modules_dir.mkdir()
            minis_dir.mkdir()
            out_dir.mkdir()

            lesson_yaml = lessons_dir / "MC-L01.yaml"
            lesson_yaml.write_text(
                yaml.safe_dump(
                    {
                        "id": "MC-L01",
                        "title_en": "Child Lesson",
                        "title_zh": "子课程",
                        "title_zh_hk": "子課程",
                        "duration_target_s": 20,
                        "beats": [
                            {
                                "id": "hook",
                                "visual": "title_card",
                                "seconds": 20,
                                "title_en": "Intro",
                                "title_zh": "开场",
                                "title_zh_hk": "開場",
                                "en": "Hello.",
                                "zh": "你好。",
                                "zh_hk": "你好。",
                            }
                        ],
                        "quiz": [
                            {
                                "id": "Q1",
                                "prompt_en": "Check?",
                                "prompt_zh": "检查？",
                                "prompt_zh_hk": "檢查？",
                                "answer_en": "Yes.",
                                "answer_zh": "是。",
                                "answer_zh_hk": "係。",
                            }
                        ],
                    },
                    allow_unicode=True,
                ),
                encoding="utf-8",
            )
            mc_yaml = minis_dir / "MC-TEST.yaml"
            mc_yaml.write_text(
                yaml.safe_dump(
                    {
                        "id": "MC-TEST",
                        "kind": "minicourse",
                        "title_en": "Mini Test",
                        "title_zh": "迷你课程",
                        "title_zh_hk": "迷你課程",
                        "lessons": ["MC-L01"],
                    },
                    allow_unicode=True,
                ),
                encoding="utf-8",
            )

            with (
                patch.object(app, "LESSONS", lessons_dir),
                patch.object(app, "MODULES", modules_dir),
                patch.object(app, "MINICOURSES", minis_dir),
                patch.object(catalog, "LESSONS", lessons_dir),
                patch.object(catalog, "MODULES", modules_dir),
                patch.object(catalog, "MINICOURSES", minis_dir),
                patch.object(app, "out_root", return_value=out_dir),
                patch.object(app, "lesson_out_dir", side_effect=lambda lid, module=False: out_dir / ("modules" if module else "lessons") / lid),
                patch.object(app, "media_href", side_effect=lambda lid: f"/media/lessons/{lid}"),
            ):
                inspected = app.lesson_inspect("MC-TEST.yaml")
                self.assertTrue(inspected["ok"])
                self.assertEqual(inspected["kind"], "minicourse")
                for key in ("yaml", "children", "gaps", "valid", "duration", "used"):
                    self.assertIn(key, inspected)
                self.assertEqual(len(inspected["children"]), 1)

                saved = app.save_light_edits("MC-TEST.yaml", {"title": {"en": "Mini Updated"}})
                self.assertTrue(saved["ok"], saved)
                self.assertIn("Mini Updated", mc_yaml.read_text(encoding="utf-8"))

                glyphs = app.lesson_glyphs("MC-TEST.yaml")
                self.assertTrue(glyphs["ok"])
                self.assertEqual(glyphs["gaps"], [])

                outputs = app.lesson_outputs("MC-TEST.yaml")
                self.assertTrue(outputs["ok"])
                self.assertEqual(outputs["id"], "MC-TEST")

                quiz_res = app.export_quiz_now("MC-TEST.yaml")
                self.assertTrue(quiz_res["ok"])
                self.assertEqual(quiz_res["id"], "MC-TEST")

    def test_js_batch3_invariants(self) -> None:
        page = app.HTML
        # Source invariants
        self.assertIn("data.kind === 'minicourse' ? 'minicourse' : 'short'", page)
        self.assertIn("const base = (inspectData && Array.isArray(inspectData.gaps)) ? inspectData.gaps : [];", page)
        self.assertIn("const merged = Array.from(new Set(base.concat(extra)));", page)
        self.assertIn("const card = wrap.firstChild;\n    list.appendChild(card);\n    bindSpeechCounts(card);", page)
        self.assertIn("await refresh();\n  selectLesson(data.file);", page)

        # No duplicate col1 / col2 keys in FIELD_META
        fm_start = page.index("const FIELD_META = {")
        fm_end = page.index("};", fm_start)
        field_meta = page[fm_start:fm_end]
        self.assertEqual(field_meta.count("\n  col1:"), 1)
        self.assertEqual(field_meta.count("\n  col2:"), 1)

        node = shutil.which("node")
        if not node:
            self.skipTest("node is required to execute cellKey")
        start = page.index("function cellKey(url)")
        end = page.index("function setJob(state, label)")
        snippet = page[start:end] + """
if (cellKey('/media/lessons/foo/cells/foo_en.mp4') !== 'en') throw new Error('lessons cellKey failed');
if (cellKey('/media/modules/bar/cells/bar_zh+en.mp4') !== 'zh+en') throw new Error('modules cellKey failed');
if (cellKey('/media/baz/cells/baz_hk.mp4') !== 'hk') throw new Error('legacy cellKey failed');
"""
        with tempfile.TemporaryDirectory() as tmp:
            js = Path(tmp) / "cellkey-check.js"
            js.write_text(snippet, encoding="utf-8")
            ran = subprocess.run([node, str(js)], capture_output=True, text=True, check=False)
        self.assertEqual(ran.returncode, 0, ran.stderr or ran.stdout)


class Batch4ConsoleUiTests(unittest.TestCase):
    def test_console_ui_html_matches_app_html_and_js_parses(self) -> None:
        import re

        ui_path = Path(app.__file__).resolve().parent / "console_ui.html"
        self.assertTrue(ui_path.is_file(), ui_path)
        self.assertEqual(ui_path.read_text(encoding="utf-8"), app.HTML)
        node = shutil.which("node")
        if not node:
            self.skipTest("node is required to syntax-check console UI JS")
        scripts = re.findall(r"<script[^>]*>(.*?)</script>", app.HTML, re.S)
        self.assertTrue(scripts)
        with tempfile.TemporaryDirectory() as tmp:
            for idx, body in enumerate(scripts):
                js = Path(tmp) / f"console-{idx}.js"
                js.write_text(body, encoding="utf-8")
                ran = subprocess.run([node, "--check", str(js)], capture_output=True, text=True, check=False)
                self.assertEqual(ran.returncode, 0, ran.stderr or ran.stdout)


if __name__ == "__main__":
    unittest.main()
