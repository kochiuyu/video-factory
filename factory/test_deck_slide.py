"""Imported slide passthrough and explicit narration tracks."""

import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import yaml
from PIL import Image, ImageChops

from langs import cells_for, is_tri, script_langs, selected_cells
from mux import caption_safe_top
from slides import beat_stamp, lesson_stamp, render_beat, stage_count
from theme import load_theme
from validate import validate

ROOT = Path(__file__).resolve().parents[1]
BASE = (201, 16, 137)
FIRST = (17, 193, 73)
LAST = (43, 89, 231)
STRIP = (247, 101, 21)


def _write(path: Path, colour: tuple, size=(320, 180), *, strip: bool = False) -> None:
    with closing(Image.new("RGB", size, colour)) as picture:
        if strip:
            picture.paste(STRIP, (0, size[1] - 16, size[0], size[1]))
        picture.save(path)


class DeckSlideTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.source = self.folder / "draft.yaml"
        self.source.touch()
        _write(self.folder / "base.png", BASE)
        self.beat = {
            "id": "page", "visual": "deck_slide", "seconds": 12,
            "en": "An imported slide.", "image": "base.png",
        }
        self.lesson = {
            "_yaml": str(self.source), "id": f"DECK-{uuid4().hex[:12].upper()}",
            "languages": ["en"], "title_en": "Imported slides",
            "duration_target_s": 12, "beats": [self.beat],
        }
        self.theme = load_theme("cuhk-navy")

    def _paint(self, stage: int | None = None, **extra) -> Image.Image:
        return render_beat(self.beat, {**self.lesson, **extra}, 1, 1, "en", self.theme, stage=stage)

    def test_contain_caption_clearance_and_chrome_free_focus(self):
        self.assertEqual(validate(self.lesson, glyphs=False, source=self.source), [])
        self.beat.update(title_en="Do not paint", kicker_en="Do not paint", footer_en="Do not paint")
        for size in ((320, 180), (320, 240)):
            _write(self.folder / "base.png", BASE, size, strip=True)
            for fmt, frame in (("16:9", (1920, 1080)), ("9:16", (1080, 1920))):
                with self.subTest(size=size, fmt=fmt), closing(self._paint(format=fmt)) as slide:
                    self.assertEqual(slide.size, frame)
                    w, h = frame
                    safe = caption_safe_top(h)
                    bg = self.theme["bg"]
                    for pos in ((0, 0), (8, 400), (w - 8, 400), (w - 40, 40), (w - 1, h - 1)):
                        self.assertEqual(slide.getpixel(pos), bg)
                    with closing(slide.crop((0, safe, w, h))) as band:
                        self.assertEqual(band.getcolors(1), [(w * (h - safe), bg)])
                    with closing(Image.new("RGB", frame, bg)) as plain:
                        with closing(ImageChops.difference(slide, plain)) as diff:
                            box = diff.getbbox()
                    self.assertIsNotNone(box)
                    left, top, right, bottom = box
                    self.assertGreaterEqual(min(left, top, w - right, safe - bottom), 23)
                    self.assertAlmostEqual(left + right, w, delta=1)
                    self.assertAlmostEqual(top + bottom, safe, delta=1)
                    self.assertAlmostEqual((right - left - 2) / (bottom - top - 2), size[0] / size[1], delta=0.01)
                    self.assertEqual(slide.getpixel((w // 2, safe // 2)), BASE)
                    self.assertEqual(slide.getpixel((w // 2, bottom - 2)), STRIP)
                    with closing(self._paint(format=fmt, slide_style="focus")) as focus:
                        self.assertEqual(slide.tobytes(), focus.tobytes())

    def test_overlays_base_fallback_and_speech_stage_count(self):
        _write(self.folder / "first.png", FIRST)
        _write(self.folder / "last.png", LAST)
        self.beat.update(s1_image="first.png", s2_image="last.png")
        self.assertEqual(stage_count(self.beat), 2)
        self.beat.update(s1_en="One.", s2_en="Two.", s3_en="Three.")
        self.assertEqual(validate(self.lesson, glyphs=False), [])
        self.assertEqual(stage_count(self.beat), 3)
        self.assertEqual(stage_count({**self.beat, "stage": False}), 1)
        self.assertEqual(stage_count({**self.beat, "s8_image": "last.png"}), 8)
        self.assertEqual(stage_count({**self.beat, "stage5_zh_hk": "五。"}), 5)
        for stage, colour in ((None, LAST), (0, LAST), (1, FIRST), (2, LAST), (3, BASE)):
            with self.subTest(stage=stage), closing(self._paint(stage)) as slide:
                self.assertEqual(slide.getpixel((960, 400)), colour)
        del self.beat["image"]
        self.assertEqual(validate(self.lesson, glyphs=False), [])
        with closing(self._paint(3)) as slide:
            self.assertEqual(slide.getpixel((960, 400)), FIRST)

    def test_path_safety_missing_and_undecodable_overlays(self):
        (self.folder / "bad.png").write_bytes(b"not a PNG")
        for raw, needle in (
            ("../x.png", "stay inside"),
            ("https://example.org/picture.png", "URL"),
            ("picture.gif", ".jpg"),
            ("absent.png", "not found"),
            ("bad.png", "could not be read"),
        ):
            with self.subTest(raw=raw):
                self.beat["s8_image"] = raw
                errors = validate(self.lesson, glyphs=False, source=self.source)
                self.assertTrue(any("deck_slide s8_image" in e and needle in e for e in errors), errors)
                self.assertFalse(any("still_image" in e for e in errors), errors)
        self.beat.pop("s8_image")
        self.beat.pop("image")
        self.assertIn("Beat page deck_slide missing image.", validate(self.lesson, glyphs=False))

    def test_both_cache_stamps_follow_every_picture(self):
        _write(self.folder / "first.png", FIRST)
        _write(self.folder / "last.png", LAST)
        self.beat.update(s1_image="first.png", s2_image="last.png")

        def stamps() -> tuple[str, str]:
            return (
                lesson_stamp(self.lesson, self.theme, "en", None, True),
                beat_stamp(self.beat, "en", None, self.theme, 1, lesson=self.lesson),
            )

        for name in ("base.png", "first.png", "last.png"):
            before = stamps()
            _write(self.folder / name, STRIP)
            after = stamps()
            self.assertNotEqual(before[0], after[0], name)
            self.assertNotEqual(before[1], after[1], name)

    def test_declared_tracks_and_default_cells(self):
        en = ("en", "en", "en")
        zh = ("zh", "zh", "zh")
        cn = ("zh_cn", "zh_cn", "zh")
        hk = ("zh_hk", "zh_hk", "zh_hk")
        cases = (
            (["en"], {"en": en}),
            (["zh"], {"zh": zh}),
            (["zh_hk"], {"hk": hk}),
            (["zh_hk", "zh"], {"zh": cn, "hk": hk}),
            (["zh_hk", "en"], {"en": en, "hk": hk}),
            (["zh_hk", "en", "zh"], {"en": en, "zh": cn, "hk": hk}),
        )
        for languages, expected in cases:
            with self.subTest(languages=languages):
                lesson = {k: v for k, v in self.lesson.items() if k != "title_en"}
                beat = {k: v for k, v in self.beat.items() if k != "en"}
                for lang in languages:
                    lesson[f"title_{lang}"] = "Title"
                    beat[f"s1_{lang}"] = "Speech."
                lesson.update(languages=languages, beats=[beat])
                self.assertEqual(validate(lesson, glyphs=False), [])
                self.assertEqual(script_langs(lesson), [triple[0] for triple in expected.values()])
                self.assertEqual(cells_for(lesson), expected)
                self.assertEqual(selected_cells(lesson, None), expected)
                self.assertEqual(selected_cells(lesson, list(expected)), expected)
                self.assertEqual(is_tri(lesson), len(expected) == 3)
        with self.assertRaisesRegex(ValueError, "requires a narration track"):
            selected_cells(self.lesson, ["hk"])
        self.assertEqual(selected_cells(self.lesson, ["hk"], allow_unavailable=True), {"hk": hk})

    def test_invalid_languages_and_required_native_speech(self):
        for raw in ([], ["fr"], ["en", "en"], "en", None, [["en"]]):
            errors = validate({**self.lesson, "languages": raw}, glyphs=False)
            self.assertTrue(any("languages" in e for e in errors), (raw, errors))
        lesson = {**self.lesson, "languages": ["zh_hk"]}
        errors = validate(lesson, glyphs=False)
        self.assertIn("Missing field: title_zh_hk", errors)
        self.assertIn("Beat page missing 繁體 speech (zh_hk or s1_zh_hk).", errors)
        self.beat["s1_zh"] = "简体。"
        self.assertIn("Beat page missing 繁體 speech (zh_hk or s1_zh_hk).", validate(lesson, glyphs=False))
        self.beat["s1_zh_hk"] = "繁體。"
        self.lesson["beats"].append({"id": "next", "visual": "deck_slide", "image": "base.png", "en": "Next.", "seconds": 5})
        self.assertEqual(validate(self.lesson, glyphs=False), [])

    def test_legacy_language_requirements_and_production_fixture(self):
        del self.lesson["languages"]
        self.lesson.update(title_zh="简体", title_zh_hk="繁體")
        self.assertIn("Beat page missing 简体 speech (zh or s1_zh).", validate(self.lesson, glyphs=False))
        self.assertEqual(script_langs(self.lesson), ["en", "zh"])
        mean = ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml"
        digest = sha256(mean.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        self.assertEqual(digest, "55e7d014230d1687de559f34b60707f1aee16a44757758ec103b32b45abad121")

    def test_build_slides_only_defaults_to_english(self):
        lesson = dict(self.lesson)
        del lesson["_yaml"]
        lesson_id = lesson["id"]
        out_dir = tempfile.TemporaryDirectory()
        self.addCleanup(out_dir.cleanup)
        self.source.write_text(yaml.safe_dump(lesson), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(ROOT / "factory" / "build.py"), str(self.source), "--slides-only", "--out", out_dir.name],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120, check=False,
        )
        folders = list(Path(out_dir.name).glob(f"**/{lesson_id}/slides"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(folders), 1, result.stdout)
        self.assertTrue((folders[0] / "en" / "01_page.png").is_file())
        self.assertFalse((folders[0] / "zh").exists())


if __name__ == "__main__":
    unittest.main()
