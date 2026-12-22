"""Slide stamps follow theme pixels, slide_style, and painted lesson source.

The default cuhk-navy digest stays the historical payload so cached lessons
are not repainted when nothing visual changed. A lesson with no source keeps
the same beat stamps and staged reuse.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml
from PIL import Image

from build import build
from cache import digest_obj
from slides import (
    LAYOUT_VERSION,
    beat_stamp,
    layout_flags,
    lesson_stamp,
    list_slide_pngs,
    stage_plan,
    stamp_cache_reusable,
    stamp_matches,
    write_stage_slides,
)
from theme import DEFAULTS, load_theme, resolve
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "factory" / "fixtures" / "still_image.yaml"
FIXTURE_STAMP = "b3001b527aa6d8d5f62f"


def _beat() -> dict:
    return {
        "id": "vs",
        "visual": "two_column",
        "seconds": 12,
        "kicker_en": "COMPARE",
        "title_en": "Two views",
        "title_zh": "两种看法",
        "left_en": "The mean uses every value.",
        "left_zh": "均值用到每一个数。",
        "right_en": "The median ignores the gap.",
        "right_zh": "中位数不管差距。",
        "en": "Mean versus median.",
        "zh": "均值对中位数。",
    }


def _lesson() -> dict:
    return {
        "id": "STAMP-STAGE",
        "title_en": "Stages",
        "title_zh": "阶段",
        "beats": [_beat()],
    }


def _whatis_contrast_beat() -> dict:
    return {
        "id": "contrast",
        "visual": "whatis_contrast",
        "seconds": 12,
        "what_en": "A boundary.",
        "what_zh": "一条界限。",
        "not_en": "Not awareness.",
        "not_zh": "不是察觉。",
        "s1_en": "First sandbox example.",
        "s1_zh": "第一期例子。",
        "s2_en": "Not a general rule.",
        "s2_zh": "不是普遍规则。",
        "en": "Contrast.",
        "zh": "对照。",
    }


def _whatis_lesson(**source) -> dict:
    lesson = {
        "id": "STAMP-WHATIS",
        "title_en": "What is a geo-fence?",
        "title_zh": "什么是电子围栏？",
        "beats": [_whatis_contrast_beat()],
    }
    lesson.update(source)
    return lesson


def _legacy_lesson_digest(lesson, theme, code, second, stage_cards) -> str:
    """Digest lesson_stamp produced before theme pixels joined the payload."""
    theme_id = (theme or {}).get("id") if isinstance(theme, dict) else theme
    payload = {
        "v": LAYOUT_VERSION,
        "id": lesson.get("id"),
        "code": code,
        "second": second,
        "stage": bool(stage_cards),
        "theme": theme_id,
        "flags": layout_flags(theme),
        "beats": digest_obj(lesson.get("beats") or []),
    }
    fmt = str(lesson.get("format") or "").strip()
    if fmt and fmt not in {"16:9", "landscape"}:
        payload["format"] = fmt
    style = str(lesson.get("slide_style") or "").strip().lower()
    if style:
        payload["slide_style"] = style
    source_keys = ("source", "source_en", "source_zh", "source_zh_cn", "source_zh_hk")
    source_payload = {
        key: str(lesson.get(key)).strip()
        for key in source_keys
        if str(lesson.get(key) or "").strip()
    }
    if source_payload:
        payload["source"] = source_payload
    return digest_obj(payload)


def _legacy_beat_digest(beat, code, second, theme, stage, fmt=None) -> str:
    """Digest beat_stamp produced before theme pixels and slide_style."""
    payload = {
        "v": LAYOUT_VERSION,
        "beat": beat,
        "code": code,
        "second": second,
        "stage": stage,
        "flags": layout_flags(theme),
    }
    text = str(fmt or "").strip()
    if text and text not in {"16:9", "landscape"}:
        payload["format"] = text
    return digest_obj(payload)


def _copy_themes(dest: Path) -> Path:
    shutil.copytree(ROOT / "themes", dest)
    return dest


def _tint_theme_yaml(path: Path, *, key: str, value: str) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    data[key] = value
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def _png_bytes(slide_dir: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in sorted(slide_dir.glob("*.png"))}


class LessonStampLegacyDigest(unittest.TestCase):
    def test_default_cuhk_navy_matches_frozen_legacy_digest(self):
        os.environ.pop("VF_LEGACY_REVEAL", None)
        os.environ.pop("VF_TYPOGRAPHY", None)
        lesson = load_lesson(FIXTURE)
        loaded = load_theme("cuhk-navy")
        themes = (
            None,
            {},
            "cuhk-navy",
            loaded,
            resolve(None),
            resolve(dict(DEFAULTS)),
            {
                "id": "renamed-but-same-pixels",
                "label": "same paint",
                "bg": "#F7F4EE",
                "ink": "#141C28",
                "muted": "#5A6473",
                "white": "#FFFFFF",
                "navy": "#0B1F3A",
                "gold": "#C4A35A",
                "emerald": "#1F6F5B",
                "wash": "#ECE4D2",
                "wash2": "#E8E0CE",
                "blobs": True,
                "corner": "yes",
            },
        )
        self.assertEqual(lesson_stamp(lesson, loaded, "en", None, True), FIXTURE_STAMP)
        self.assertEqual(lesson_stamp(lesson, "cuhk-navy", "en", None, True), FIXTURE_STAMP)
        self.assertEqual(lesson_stamp(lesson, resolve(None), "en", None, True), FIXTURE_STAMP)
        for theme in themes:
            with self.subTest(theme=type(theme).__name__):
                got = lesson_stamp(lesson, theme, "en", None, True)
                self.assertEqual(got, _legacy_lesson_digest(lesson, theme, "en", None, True))

    def test_same_id_theme_with_modified_hex_changes_lesson_stamp(self):
        lesson = _lesson()
        theme = load_theme("cuhk-navy")
        base = lesson_stamp(lesson, theme, "en", None, True)
        self.assertEqual(base, _legacy_lesson_digest(lesson, theme, "en", None, True))
        tinted_navy = dict(theme)
        tinted_navy["navy"] = "#112233"
        tinted_gold = dict(theme)
        tinted_gold["gold"] = "#AABBCC"
        self.assertEqual(tinted_navy["id"], "cuhk-navy")
        self.assertEqual(tinted_gold["id"], "cuhk-navy")
        self.assertNotEqual(lesson_stamp(lesson, tinted_navy, "en", None, True), base)
        self.assertNotEqual(lesson_stamp(lesson, tinted_gold, "en", None, True), base)
        self.assertNotEqual(
            lesson_stamp(lesson, tinted_navy, "en", None, True),
            lesson_stamp(lesson, tinted_gold, "en", None, True),
        )


class LessonStampBuildRepaint(unittest.TestCase):
    def test_slides_only_repaints_when_same_id_theme_colour_changes(self):
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            themes = _copy_themes(root / "themes")
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out = root / "out"
            previous = sys.stdout, sys.stderr
            try:
                with mock.patch("theme.THEMES", themes):
                    build(
                        source, out, "en",
                        tts=False, slides_only=True, wanted_cells=["en"],
                        theme_name="cuhk-navy", progress_bar=False,
                        stage_cards=True, write_pdfs=False,
                    )
                    slide_dir = out / "lessons" / lesson["id"] / "slides" / "en"
                    theme = load_theme("cuhk-navy")
                    stamp = lesson_stamp(lesson, theme, "en", None, True)
                    self.assertTrue(stamp_matches(slide_dir, stamp))
                    before = _png_bytes(slide_dir)
                    self.assertTrue(before)

                    build(
                        source, out, "en",
                        tts=False, slides_only=True, wanted_cells=["en"],
                        theme_name="cuhk-navy", progress_bar=False,
                        stage_cards=True, write_pdfs=False,
                    )
                    self.assertTrue(stamp_matches(slide_dir, stamp))
                    self.assertEqual(_png_bytes(slide_dir), before)

                    _tint_theme_yaml(themes / "cuhk-navy.yaml", key="gold", value="#1A2B3C")
                    tinted = load_theme("cuhk-navy")
                    self.assertEqual(tinted["id"], "cuhk-navy")
                    tinted_stamp = lesson_stamp(lesson, tinted, "en", None, True)
                    self.assertNotEqual(tinted_stamp, stamp)
                    self.assertFalse(stamp_matches(slide_dir, tinted_stamp))

                    build(
                        source, out, "en",
                        tts=False, slides_only=True, wanted_cells=["en"],
                        theme_name="cuhk-navy", progress_bar=False,
                        stage_cards=True, write_pdfs=False,
                    )
                    self.assertTrue(stamp_matches(slide_dir, tinted_stamp))
                    self.assertNotEqual(_png_bytes(slide_dir), before)
            finally:
                sys.stdout, sys.stderr = previous


def _cache_lesson() -> dict:
    return {
        "id": "STAMP-CACHE",
        "title_en": "Cache",
        "title_zh": "缓存",
        "beats": [
            {
                "id": "open",
                "visual": "title_card",
                "seconds": 8,
                "kicker_en": "STAT",
                "title_en": "What the mean keeps",
                "title_zh": "平均数留下什么",
                "en": "The mean is a balance point.",
                "zh": "平均数是平衡点。",
            },
            {
                "id": "why",
                "visual": "two_column",
                "seconds": 12,
                "kicker_en": "COMPARE",
                "title_en": "Two views",
                "title_zh": "两种看法",
                "left_en": "The mean uses every value.",
                "left_zh": "均值用到每一个数。",
                "right_en": "The median ignores the gap.",
                "right_zh": "中位数不管差距。",
                "en": "Mean versus median.",
                "zh": "均值对中位数。",
            },
        ],
    }


def _unlink_png(path: Path) -> None:
    """Drop a cached still. Callers must close any PIL handle first."""
    path.unlink()


def _base_png_count(lesson: dict) -> int:
    return sum(
        1
        for beat in lesson.get("beats") or []
        if str((beat or {}).get("visual") or "") != "animated"
    )


def _last_build_log(log: str) -> str:
    marker = "===== "
    if marker not in log:
        return log
    return log.rsplit(marker, 1)[-1]


def _slides_only_count(log: str) -> int:
    found = None
    for line in _last_build_log(log).splitlines():
        if line.startswith("slides-only: wrote "):
            found = int(line.split()[2])
    if found is None:
        raise AssertionError(f"slides-only count missing from log:\n{log}")
    return found


def _assert_png(path: Path) -> None:
    with Image.open(path) as image:
        image.load()
        if image.size[0] < 1 or image.size[1] < 1:
            raise AssertionError(f"empty PNG: {path}")


class SlideCacheCompleteness(unittest.TestCase):
    def _build(self, source: Path, out: Path) -> str:
        previous = sys.stdout, sys.stderr
        try:
            build(
                source, out, "en",
                tts=False, slides_only=True, wanted_cells=["en"],
                theme_name="cuhk-navy", progress_bar=False,
                stage_cards=True, write_pdfs=False,
            )
        finally:
            sys.stdout, sys.stderr = previous
        log_path = out / "lessons" / "STAMP-CACHE" / "build.log"
        return log_path.read_text(encoding="utf-8")

    def _prepare(self, root: Path) -> tuple[dict, Path, Path, Path]:
        lesson = _cache_lesson()
        source = root / f"{lesson['id']}.yaml"
        source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
        out = root / "out"
        self._build(source, out)
        slide_dir = out / "lessons" / lesson["id"] / "slides" / "en"
        return lesson, source, out, slide_dir

    def test_stamp_text_alone_does_not_reuse_a_missing_base_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            lesson, _source, _out, slide_dir = self._prepare(Path(tmp))
            theme = load_theme("cuhk-navy")
            stamp = lesson_stamp(lesson, theme, "en", None, True)
            holds = [float(beat.get("seconds") or 12) for beat in lesson["beats"]]
            missing = slide_dir / "02_why.png"
            self.assertTrue(missing.is_file())
            _unlink_png(missing)
            self.assertTrue(stamp_matches(slide_dir, stamp))
            self.assertFalse(stamp_cache_reusable(
                slide_dir, stamp, lesson, stage_cards=True, durations=holds,
            ))
            self.assertEqual(len(list_slide_pngs(slide_dir)), _base_png_count(lesson) - 1)

    def test_slides_only_repaints_a_deleted_base_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            lesson, source, out, slide_dir = self._prepare(Path(tmp))
            missing = slide_dir / "02_why.png"
            self.assertTrue(missing.is_file())
            _unlink_png(missing)
            log = self._build(source, out)
            self.assertTrue(missing.is_file())
            _assert_png(missing)
            self.assertEqual(len(list_slide_pngs(slide_dir)), _base_png_count(lesson))
            self.assertEqual(_slides_only_count(log), _base_png_count(lesson))
            self.assertNotIn("progress: slides 1/1 en reuse", _last_build_log(log))
            self.assertIn("slides: paint", _last_build_log(log))

    def test_slides_only_repaints_a_deleted_staged_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            lesson, source, out, slide_dir = self._prepare(Path(tmp))
            beat = lesson["beats"][1]
            self.assertEqual(stage_plan(beat, 12.0, force=True), [1, 2, 3])
            missing = slide_dir / "02_why_s2.png"
            self.assertTrue(missing.is_file())
            _unlink_png(missing)
            log = self._build(source, out)
            self.assertTrue(missing.is_file())
            _assert_png(missing)
            self.assertEqual(len(list_slide_pngs(slide_dir)), _base_png_count(lesson))
            self.assertEqual(_slides_only_count(log), _base_png_count(lesson))
            self.assertNotIn("progress: slides 1/1 en reuse", _last_build_log(log))
            self.assertIn("slides: paint", _last_build_log(log))

    def test_intact_cache_reuse_keeps_png_mtimes(self):
        with tempfile.TemporaryDirectory() as tmp:
            lesson, source, out, slide_dir = self._prepare(Path(tmp))
            theme = load_theme("cuhk-navy")
            stamp = lesson_stamp(lesson, theme, "en", None, True)
            holds = [float(beat.get("seconds") or 12) for beat in lesson["beats"]]
            self.assertTrue(stamp_cache_reusable(
                slide_dir, stamp, lesson, stage_cards=True, durations=holds,
            ))
            pngs = sorted(slide_dir.glob("*.png"))
            self.assertTrue(pngs)
            frozen = 1_700_000_000
            for path in pngs:
                os.utime(path, (frozen, frozen))
            log = self._build(source, out)
            self.assertIn("progress: slides 1/1 en reuse", _last_build_log(log))
            self.assertEqual(_slides_only_count(log), _base_png_count(lesson))
            for path in pngs:
                self.assertEqual(int(path.stat().st_mtime), frozen, path.name)
            self.assertEqual(lesson_stamp(lesson, theme, "en", None, True), stamp)


class BeatStampLegacyDigest(unittest.TestCase):
    def test_default_cuhk_navy_and_empty_style_match_legacy_digest(self):
        beat = _beat()
        loaded = load_theme("cuhk-navy")
        themes = (
            None,
            {},
            "cuhk-navy",
            loaded,
            resolve(None),
            resolve(dict(DEFAULTS)),
            {
                "id": "renamed-but-same-pixels",
                "label": "same paint",
                "bg": "#F7F4EE",
                "ink": "#141C28",
                "muted": "#5A6473",
                "white": "#FFFFFF",
                "navy": "#0B1F3A",
                "gold": "#C4A35A",
                "emerald": "#1F6F5B",
                "wash": "#ECE4D2",
                "wash2": "#E8E0CE",
                "blobs": True,
                "corner": "yes",
            },
        )
        styles = (None, "", "   ", "\n")
        for theme in themes:
            legacy = _legacy_beat_digest(beat, "en", None, theme, 1)
            for style in styles:
                with self.subTest(theme=type(theme).__name__, style=style):
                    got = beat_stamp(beat, "en", None, theme, 1, slide_style=style)
                    self.assertEqual(got, legacy)
                    self.assertEqual(got, beat_stamp(beat, "en", None, theme, 1, format="16:9", slide_style=style))
                    self.assertEqual(got, beat_stamp(beat, "en", None, theme, 1, format="landscape"))

    def test_portrait_format_still_changes_the_digest(self):
        beat = _beat()
        theme = load_theme("cuhk-navy")
        land = beat_stamp(beat, "en", None, theme, 0)
        self.assertEqual(land, _legacy_beat_digest(beat, "en", None, theme, 0))
        self.assertNotEqual(land, beat_stamp(beat, "en", None, theme, 0, format="9:16"))


class BeatStampThemePixels(unittest.TestCase):
    def test_each_non_default_pixel_or_decoration_changes_the_digest(self):
        beat = _beat()
        theme = resolve(None)
        base = beat_stamp(beat, "en", None, theme, 2)
        self.assertEqual(base, _legacy_beat_digest(beat, "en", None, theme, 2))
        colours = ("bg", "ink", "muted", "white", "navy", "gold", "emerald", "wash", "wash2")
        for key in colours:
            custom = dict(theme)
            custom[key] = (1, 2, 3)
            with self.subTest(field=key):
                stamped = beat_stamp(beat, "en", None, custom, 2)
                self.assertNotEqual(stamped, base)
                again = dict(theme)
                again[key] = (4, 5, 6)
                self.assertNotEqual(stamped, beat_stamp(beat, "en", None, again, 2))
        for key in ("blobs", "corner"):
            custom = dict(theme)
            custom[key] = False
            with self.subTest(field=key):
                self.assertNotEqual(beat_stamp(beat, "en", None, custom, 2), base)
                text = dict(theme)
                text[key] = "off"
                self.assertNotEqual(beat_stamp(beat, "en", None, text, 2), base)

    def test_same_pixel_value_in_hex_or_tuple_keeps_the_digest(self):
        beat = _beat()
        theme = resolve(None)
        base = beat_stamp(beat, "en", None, theme, 1)
        same = dict(theme)
        same["gold"] = "#C4A35A"
        same["blobs"] = "true"
        self.assertEqual(base, beat_stamp(beat, "en", None, same, 1))

    def test_shipped_custom_themes_do_not_share_the_default_digest(self):
        beat = _beat()
        default = beat_stamp(beat, "en", None, load_theme("cuhk-navy"), 1)
        contrast = beat_stamp(beat, "en", None, load_theme("high-contrast"), 1)
        slate = beat_stamp(beat, "en", None, load_theme("slate-minimal"), 1)
        self.assertNotEqual(default, contrast)
        self.assertNotEqual(default, slate)
        self.assertNotEqual(contrast, slate)


class BeatStampSlideStyle(unittest.TestCase):
    def test_setting_or_changing_slide_style_changes_the_digest(self):
        beat = _beat()
        theme = load_theme("cuhk-navy")
        base = beat_stamp(beat, "en", None, theme, 1)
        focus = beat_stamp(beat, "en", None, theme, 1, slide_style="focus")
        folded = beat_stamp(beat, "en", None, theme, 1, slide_style=" Focus ")
        other = beat_stamp(beat, "en", None, theme, 1, slide_style="compact")
        self.assertNotEqual(base, focus)
        self.assertEqual(focus, folded)
        self.assertNotEqual(focus, other)
        portrait = beat_stamp(beat, "en", None, theme, 1, format="9:16", slide_style="focus")
        self.assertNotEqual(portrait, focus)
        self.assertNotEqual(portrait, beat_stamp(beat, "en", None, theme, 1, format="9:16"))


class BeatStampLessonSource(unittest.TestCase):
    def test_missing_source_keeps_the_legacy_beat_digest(self):
        beat = _whatis_contrast_beat()
        theme = load_theme("cuhk-navy")
        legacy = _legacy_beat_digest(beat, "en", None, theme, 1)
        lesson = _whatis_lesson()
        self.assertEqual(beat_stamp(beat, "en", None, theme, 1), legacy)
        self.assertEqual(beat_stamp(beat, "en", None, theme, 1, lesson=lesson), legacy)
        self.assertEqual(beat_stamp(beat, "en", None, theme, 1, lesson={}), legacy)
        blank = _whatis_lesson(source_en="  ", source_zh="")
        self.assertEqual(beat_stamp(beat, "en", None, theme, 1, lesson=blank), legacy)
        two_column = _beat()
        sourced = _lesson()
        sourced["source_en"] = "Packet-backed glossary drafts, lae-companion"
        self.assertEqual(
            beat_stamp(two_column, "en", None, theme, 1, lesson=sourced),
            _legacy_beat_digest(two_column, "en", None, theme, 1),
        )

    def test_painted_lesson_source_changes_the_whatis_beat_digest(self):
        beat = _whatis_contrast_beat()
        theme = load_theme("cuhk-navy")
        lesson = _whatis_lesson(source_en="Packet-backed glossary drafts, lae-companion")
        base = beat_stamp(beat, "en", None, theme, 1)
        painted = beat_stamp(beat, "en", None, theme, 1, lesson=lesson)
        self.assertEqual(base, _legacy_beat_digest(beat, "en", None, theme, 1))
        self.assertNotEqual(painted, base)
        changed = dict(lesson)
        changed["source_en"] = "Changed glossary drafts, lae-companion"
        self.assertNotEqual(beat_stamp(beat, "en", None, theme, 1, lesson=changed), painted)
        self.assertEqual(beat_stamp(beat, "en", None, theme, 1, lesson=lesson), painted)

    def test_beat_source_override_keeps_the_legacy_digest(self):
        beat = _whatis_contrast_beat()
        beat["source_en"] = "Beat citation"
        theme = load_theme("cuhk-navy")
        lesson = _whatis_lesson(source_en="Lesson citation")
        lesson["beats"] = [beat]
        self.assertEqual(
            beat_stamp(beat, "en", None, theme, 1, lesson=lesson),
            _legacy_beat_digest(beat, "en", None, theme, 1),
        )
        changed = dict(lesson)
        changed["source_en"] = "Other lesson citation"
        self.assertEqual(
            beat_stamp(beat, "en", None, theme, 1, lesson=changed),
            beat_stamp(beat, "en", None, theme, 1, lesson=lesson),
        )


class StageSlideRepaint(unittest.TestCase):
    def test_slide_style_and_theme_pixels_repaint_staged_pngs(self):
        lesson = _lesson()
        beat = lesson["beats"][0]
        theme = load_theme("cuhk-navy")
        plan = stage_plan(beat, 12.0)
        self.assertEqual(plan, [1, 2, 3])
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "slides"
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            staged = [dest / f"01_vs_s{stage}.png" for stage in plan]
            self._expect(staged, beat, theme, plan, None, fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme, slide_style="")
            self._expect(staged, beat, theme, plan, None, fresh=False)

            lesson["slide_style"] = "focus"
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            self._expect(staged, beat, theme, plan, "focus", fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme, slide_style=" Focus ")
            self._expect(staged, beat, theme, plan, "focus", fresh=False)

            write_stage_slides(lesson, dest, "en", [12.0], theme=theme, slide_style="compact")
            self._expect(staged, beat, theme, plan, "compact", fresh=True)

            tinted = dict(theme)
            tinted["gold"] = (9, 8, 7)
            tinted["blobs"] = False
            write_stage_slides(lesson, dest, "en", [12.0], theme=tinted, slide_style="compact")
            self._expect(staged, beat, tinted, plan, "compact", fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=tinted, slide_style="compact")
            self._expect(staged, beat, tinted, plan, "compact", fresh=False)

    def _freeze(self, paths) -> None:
        for path in paths:
            os.utime(path, (1_700_000_000, 1_700_000_000))

    def _expect(self, paths, beat, theme, plan, style, fresh: bool) -> None:
        for path, stage in zip(paths, plan):
            self.assertTrue(path.is_file(), path)
            mark = path.with_name(path.name + ".stamp")
            expected = beat_stamp(beat, "en", None, theme, stage, slide_style=style)
            self.assertEqual(mark.read_text(encoding="utf-8").strip(), expected, path.name)
            stamped_at = int(path.stat().st_mtime)
            if fresh:
                self.assertNotEqual(stamped_at, 1_700_000_000, path.name)
            else:
                self.assertEqual(stamped_at, 1_700_000_000, path.name)


class StageSlideLessonSource(unittest.TestCase):
    def test_changed_lesson_source_rebuilds_whatis_staged_pngs(self):
        lesson = _whatis_lesson(source_en="Packet-backed glossary drafts, lae-companion")
        beat = lesson["beats"][0]
        theme = load_theme("cuhk-navy")
        plan = stage_plan(beat, 12.0)
        self.assertEqual(plan, [1, 2])
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "slides"
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            staged = [dest / f"01_contrast_s{stage}.png" for stage in plan]
            before = {path.name: path.read_bytes() for path in staged}
            self._expect(staged, beat, theme, plan, lesson, fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            self._expect(staged, beat, theme, plan, lesson, fresh=False)
            self.assertEqual({path.name: path.read_bytes() for path in staged}, before)

            lesson["source_en"] = "Changed glossary drafts, lae-companion"
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            self._expect(staged, beat, theme, plan, lesson, fresh=True)
            after = {path.name: path.read_bytes() for path in staged}
            self.assertNotEqual(after, before)

    def test_lesson_without_source_still_reuses_staged_pngs(self):
        lesson = _lesson()
        beat = lesson["beats"][0]
        theme = load_theme("cuhk-navy")
        plan = stage_plan(beat, 12.0)
        self.assertEqual(plan, [1, 2, 3])
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "slides"
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            staged = [dest / f"01_vs_s{stage}.png" for stage in plan]
            self._expect_plain(staged, beat, theme, plan, fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            self._expect_plain(staged, beat, theme, plan, fresh=False)
            for path, stage in zip(staged, plan):
                mark = path.with_name(path.name + ".stamp")
                self.assertEqual(
                    mark.read_text(encoding="utf-8").strip(),
                    _legacy_beat_digest(beat, "en", None, theme, stage),
                    path.name,
                )

    def _freeze(self, paths) -> None:
        for path in paths:
            os.utime(path, (1_700_000_000, 1_700_000_000))

    def _expect(self, paths, beat, theme, plan, lesson, fresh: bool) -> None:
        for path, stage in zip(paths, plan):
            self.assertTrue(path.is_file(), path)
            mark = path.with_name(path.name + ".stamp")
            expected = beat_stamp(beat, "en", None, theme, stage, lesson=lesson)
            self.assertEqual(mark.read_text(encoding="utf-8").strip(), expected, path.name)
            stamped_at = int(path.stat().st_mtime)
            if fresh:
                self.assertNotEqual(stamped_at, 1_700_000_000, path.name)
            else:
                self.assertEqual(stamped_at, 1_700_000_000, path.name)

    def _expect_plain(self, paths, beat, theme, plan, fresh: bool) -> None:
        for path, stage in zip(paths, plan):
            self.assertTrue(path.is_file(), path)
            mark = path.with_name(path.name + ".stamp")
            expected = beat_stamp(beat, "en", None, theme, stage)
            self.assertEqual(mark.read_text(encoding="utf-8").strip(), expected, path.name)
            stamped_at = int(path.stat().st_mtime)
            if fresh:
                self.assertNotEqual(stamped_at, 1_700_000_000, path.name)
            else:
                self.assertEqual(stamped_at, 1_700_000_000, path.name)


if __name__ == "__main__":
    unittest.main()
