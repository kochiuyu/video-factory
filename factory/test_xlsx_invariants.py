"""Excel round-trip invariants mined from recent lossless-import and deck fixes.

A no-op export/import must keep YAML types, declared languages, deck_slide
visuals, overlay pictures, glossary extras, and slide-cache stamps. Blank
cells still clear a field; that existing rule is asserted separately.
"""

from __future__ import annotations

import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

FACTORY = Path(__file__).resolve().parent
if str(FACTORY) not in sys.path:
    sys.path.insert(0, str(FACTORY))

import app  # noqa: E402
import catalog  # noqa: E402
import xlsx_lesson  # noqa: E402
from cache import digest_obj  # noqa: E402
from slides.stamps import lesson_stamp  # noqa: E402
from theme import load_theme  # noqa: E402
from validate import load_lesson, validate  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]
MEAN = ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml"
STAT_M07 = ROOT / "lessons" / "STAT" / "STAT-M07-T01-TWOVR.yaml"
GAME = ROOT / "lessons" / "GAME" / "GAME-M01-GI.yaml"
SEED = 20261225


def _close_book(book: Path) -> None:
    book.unlink()
    if book.exists():
        raise AssertionError(f"workbook still present: {book}")


def _write_png(path: Path, colour: tuple[int, int, int] = (240, 240, 240)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with Image.new("RGB", (48, 27), colour) as picture:
        picture.save(path)


def _types_match(before, after, path: str = "") -> list[str]:
    """Return paths whose Python types changed, treating 8 and 8.0 as a mismatch."""
    diffs: list[str] = []
    if type(before) is not type(after):
        diffs.append(f"{path or '<root>'}: {type(before).__name__} -> {type(after).__name__}")
        return diffs
    if isinstance(before, dict):
        for key in before:
            if key not in after:
                diffs.append(f"{path}.{key}: dropped")
            else:
                diffs.extend(_types_match(before[key], after[key], f"{path}.{key}"))
        for key in after:
            if key not in before:
                diffs.append(f"{path}.{key}: added")
        return diffs
    if isinstance(before, list):
        if len(before) != len(after):
            diffs.append(f"{path}: length {len(before)} -> {len(after)}")
            return diffs
        for index, (left, right) in enumerate(zip(before, after)):
            diffs.extend(_types_match(left, right, f"{path}[{index}]"))
        return diffs
    if before != after:
        diffs.append(f"{path}: {before!r} -> {after!r}")
    return diffs


class IntegerSecondsRoundTrip(unittest.TestCase):
    def test_noop_import_keeps_integer_seconds_and_slide_stamp(self) -> None:
        original = load_lesson(MEAN)
        self.assertTrue(all(isinstance(beat.get("seconds"), int) for beat in original["beats"]))
        theme = load_theme("cuhk-navy")
        stamped = dict(original)
        stamped["_yaml"] = str(MEAN)
        before_stamp = lesson_stamp(stamped, theme, "en", None, True)
        before_digest = digest_obj(original["beats"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = root / MEAN.name
            shutil.copyfile(MEAN, lesson)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            merged, _notes = xlsx_lesson.merge_lesson(load_lesson(lesson), book)
            self.assertEqual(
                [type(beat.get("seconds")).__name__ for beat in merged["beats"]],
                ["int"] * len(original["beats"]),
            )
            self.assertEqual(_types_match(original["beats"], merged["beats"], "beats"), [])
            after = dict(merged)
            after["_yaml"] = str(MEAN)
            self.assertEqual(digest_obj(merged["beats"]), before_digest)
            self.assertEqual(lesson_stamp(after, theme, "en", None, True), before_stamp)
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            dumped = lesson.read_text(encoding="utf-8")
            self.assertNotIn("seconds: 44.0", dumped)
            reloaded = load_lesson(lesson)
            self.assertEqual(_types_match(original, reloaded), [])
            _close_book(book)

    def test_seeded_integer_and_fractional_seconds_keep_their_types(self) -> None:
        rng = random.Random(SEED)
        original = load_lesson(MEAN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson_data = load_lesson(MEAN)
            for beat in lesson_data["beats"]:
                if rng.random() < 0.5:
                    beat["seconds"] = rng.randint(8, 90)
                else:
                    beat["seconds"] = rng.choice((8.5, 12.25, 15.0))
            path = root / "MEAN.yaml"
            path.write_text(app._dump_yaml(lesson_data), encoding="utf-8")
            loaded = load_lesson(path)
            book = xlsx_lesson.export_lesson(loaded, root / "lesson.xlsx")
            merged, _notes = xlsx_lesson.merge_lesson(load_lesson(path), book)
            for before, after in zip(loaded["beats"], merged["beats"]):
                self.assertIs(type(after["seconds"]), type(before["seconds"]), before["id"])
                self.assertEqual(after["seconds"], before["seconds"])
            _close_book(book)
        del original


class GlossaryAndLockRoundTrip(unittest.TestCase):
    def test_lock_and_zh_zh_hk_survive_noop_import(self) -> None:
        for src in (GAME, STAT_M07):
            with self.subTest(lesson=src.name):
                original = load_lesson(src)
                self.assertTrue(original.get("glossary"), src.name)
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    lesson = root / src.name
                    shutil.copyfile(src, lesson)
                    book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
                    result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
                    self.assertTrue(result["ok"], result)
                    after = load_lesson(lesson)
                    self.assertEqual(after["glossary"], original["glossary"])
                    _close_book(book)


class DeckSlideRoundTrip(unittest.TestCase):
    def _lesson(self, root: Path, *, languages: list[str], stages: int, speech: bool) -> Path:
        slides = root / "slides"
        for index in range(1, stages + 2):
            _write_png(slides / f"slide-{index:03d}.png", (20 * index, 40, 80))
        beats = [{
            "id": "slide-01",
            "visual": "deck_slide",
            "seconds": 8,
            "image": "slides/slide-001.png",
            "en": "Welcome to the deck.",
        }]
        staged = {
            "id": "slide-02",
            "visual": "deck_slide",
            "seconds": 10,
            "image": "slides/slide-002.png",
        }
        for index in range(1, stages + 1):
            staged[f"s{index}_image"] = f"slides/slide-{index + 1:03d}.png"
            if speech:
                staged[f"s{index}_en"] = f"Stage {index} narration."
            else:
                staged[f"s{index}_en"] = ""
        beats.append(staged)
        lesson = {
            "id": "DECK-XLSX",
            "languages": languages,
            "title_en": "Deck workbook",
            "duration_target_s": 18,
            "beats": beats,
        }
        if "zh" in languages:
            lesson["title_zh"] = "课件"
            beats[0]["zh"] = "欢迎。"
            if speech:
                for index in range(1, stages + 1):
                    staged[f"s{index}_zh"] = f"第{index}段。"
        path = root / "DECK-XLSX.yaml"
        path.write_text(app._dump_yaml(lesson), encoding="utf-8")
        return path

    def test_languages_visual_images_and_stage_pictures_survive(self) -> None:
        cases = (
            (["en"], 1, True),
            (["en"], 8, False),
            (["en", "zh"], 3, True),
            (["zh_hk"], 2, True),
        )
        for languages, stages, speech in cases:
            with self.subTest(languages=languages, stages=stages, speech=speech):
                with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                    root = Path(tmp)
                    path = self._lesson(root, languages=languages, stages=stages, speech=speech)
                    original = load_lesson(path)
                    if languages == ["zh_hk"]:
                        original["title_zh_hk"] = "課件"
                        original["beats"][0]["zh_hk"] = "歡迎。"
                        if speech:
                            for index in range(1, stages + 1):
                                original["beats"][1][f"s{index}_zh_hk"] = f"第{index}段。"
                        path.write_text(app._dump_yaml(original), encoding="utf-8")
                        original = load_lesson(path)
                    if speech:
                        self.assertEqual(validate(original, glyphs=False, source=path), [])
                    book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
                    headers = []
                    workbook = xlsx_lesson.load_workbook(book)
                    try:
                        headers = [cell.value for cell in workbook["Beats"][1]]
                    finally:
                        workbook.close()
                    self.assertIn("image", headers)
                    self.assertIn("visual", headers)
                    for index in range(1, stages + 1):
                        self.assertIn(f"s{index}_image", headers)
                        self.assertIn(f"s{index}_en", headers)
                    if speech:
                        result = xlsx_lesson.import_workbook(path, book, app._dump_yaml)
                        self.assertTrue(result["ok"], result)
                        after = load_lesson(path)
                    else:
                        after, _notes = xlsx_lesson.merge_lesson(load_lesson(path), book)
                    self.assertEqual(after["languages"], original["languages"])
                    self.assertEqual(
                        [beat.get("visual") for beat in after["beats"]],
                        [beat.get("visual") for beat in original["beats"]],
                    )
                    self.assertEqual(after["beats"][0]["image"], original["beats"][0]["image"])
                    for index in range(1, stages + 1):
                        self.assertEqual(
                            after["beats"][1][f"s{index}_image"],
                            original["beats"][1][f"s{index}_image"],
                        )
                    self.assertEqual(
                        [type(beat["seconds"]).__name__ for beat in after["beats"]],
                        ["int", "int"],
                    )
                    if speech:
                        self.assertEqual(_types_match(original, after), [])
                    _close_book(book)

    def test_import_resolves_deck_images_beside_the_yaml_not_the_corpus_id(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            path = self._lesson(root, languages=["en"], stages=2, speech=True)
            original = load_lesson(path)
            self.assertIsNone(catalog.lesson_path("DECK-XLSX"))
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            result = xlsx_lesson.import_workbook(path, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            _close_book(book)

    def test_blank_stage_speech_cells_still_clear_empty_strings(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            path = self._lesson(root, languages=["en"], stages=2, speech=False)
            original = load_lesson(path)
            self.assertEqual(original["beats"][1]["s1_en"], "")
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            merged, _notes = xlsx_lesson.merge_lesson(load_lesson(path), book)
            # Empty spreadsheet cells still clear a field. Overlay pictures keep
            # the beat staged even after the empty sN_en keys disappear.
            self.assertNotIn("s1_en", merged["beats"][1])
            self.assertEqual(merged["beats"][1]["s1_image"], original["beats"][1]["s1_image"])
            self.assertEqual(app._overlay_stages(merged["beats"][1]), ["s1", "s2"])
            _close_book(book)


def _write_silent_mp4(path: Path) -> None:
    from ff import check_call

    path.parent.mkdir(parents=True, exist_ok=True)
    check_call(
        [
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=160x90:d=1.000:r=15",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(path),
        ]
    )


class VideoClipRoundTrip(unittest.TestCase):
    def test_video_clip_keys_types_and_stamp_survive_noop_import(self) -> None:
        from ff import ffmpeg_exe

        try:
            ffmpeg_exe()
        except FileNotFoundError:
            self.skipTest("ffmpeg is required to synthesize a video_clip source")
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            _write_silent_mp4(root / "tray.mp4")
            _write_silent_mp4(root / "tray-zh.mp4")
            lesson = {
                "id": "CLIP-XLSX",
                "languages": ["en", "zh"],
                "title_en": "Clip workbook",
                "title_zh": "片段表",
                "duration_target_s": 16,
                "beats": [
                    {
                        "id": "titled",
                        "visual": "video_clip",
                        "seconds": 8,
                        "title_en": "Watch the tray",
                        "title_zh": "看托盘",
                        "note_en": "Hold still",
                        "note_zh": "停住",
                        "video": "tray.mp4",
                        "video_en": "tray.mp4",
                        "video_zh": "tray-zh.mp4",
                        "video_zh_hk": "tray.mp4",
                        "clip_start": 0,
                        "clip_end": 1,
                        "clip_fit": "hold",
                        "clip_audio": "mute",
                        "en": "Watch the tray.",
                        "zh": "看托盘。",
                    },
                    {
                        "id": "full",
                        "visual": "video_clip",
                        "seconds": 8,
                        "video": "tray.mp4",
                        "clip_start": 0.0,
                        "clip_end": 0.8,
                        "clip_fit": "loop",
                        "clip_audio": "duck",
                        "en": "Watch again.",
                        "zh": "再看一次。",
                    },
                ],
            }
            path = root / "CLIP-XLSX.yaml"
            path.write_text(app._dump_yaml(lesson), encoding="utf-8")
            original = load_lesson(path)
            self.assertEqual(validate(original, glyphs=False, source=path), [])
            stamped = dict(original)
            stamped["_yaml"] = str(path)
            before_stamp = lesson_stamp(stamped, theme, "en", None, True)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            headers = []
            workbook = xlsx_lesson.load_workbook(book)
            try:
                headers = [cell.value for cell in workbook["Beats"][1]]
            finally:
                workbook.close()
            for name in (
                "visual", "video", "video_en", "video_zh", "video_zh_hk",
                "clip_start", "clip_end", "clip_fit", "clip_audio", "note_en",
            ):
                self.assertIn(name, headers)
            result = xlsx_lesson.import_workbook(path, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(path)
            self.assertEqual(_types_match(original, after), [])
            self.assertEqual(after["beats"][0]["visual"], "video_clip")
            self.assertEqual(after["beats"][1]["visual"], "video_clip")
            self.assertIs(type(after["beats"][0]["clip_start"]), int)
            self.assertIs(type(after["beats"][0]["clip_end"]), int)
            self.assertIs(type(after["beats"][1]["clip_start"]), float)
            self.assertIs(type(after["beats"][1]["clip_end"]), float)
            restamped = dict(after)
            restamped["_yaml"] = str(path)
            self.assertEqual(lesson_stamp(restamped, theme, "en", None, True), before_stamp)
            _close_book(book)


class TouchedFieldDoesNotRewriteUntouchedKeys(unittest.TestCase):
    def test_editing_one_speech_cell_keeps_other_beats_and_top_level_keys(self) -> None:
        original = load_lesson(MEAN)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = root / MEAN.name
            shutil.copyfile(MEAN, lesson)
            book = xlsx_lesson.export_lesson(original, root / "lesson.xlsx")
            workbook = xlsx_lesson.load_workbook(book)
            try:
                headers = [cell.value for cell in workbook["Beats"][1]]
                col = headers.index("en") + 1
                workbook["Beats"].cell(2, col).value = "Edited opening line."
                workbook.save(book)
            finally:
                workbook.close()
            result = xlsx_lesson.import_workbook(lesson, book, app._dump_yaml)
            self.assertTrue(result["ok"], result)
            after = load_lesson(lesson)
            self.assertEqual(after["beats"][0]["en"], "Edited opening line.")
            self.assertEqual(after["id"], original["id"])
            self.assertEqual(after.get("languages"), original.get("languages"))
            self.assertEqual(after["title_en"], original["title_en"])
            for before, got in zip(original["beats"][1:], after["beats"][1:]):
                self.assertEqual(got.get("visual"), before.get("visual"))
                self.assertEqual(got.get("en"), before.get("en"))
                self.assertIs(type(got.get("seconds")), type(before.get("seconds")))
            _close_book(book)


if __name__ == "__main__":
    unittest.main()
