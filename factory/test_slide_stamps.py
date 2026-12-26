"""Slide stamps follow theme pixels, slide_style, painted lesson source, painted lesson titles, and font overrides.

The default cuhk-navy digest stays stable when nothing visual changed.
Painted lesson titles join the payload, so the frozen still-image digest
includes those keys. A lesson with no source keeps the same beat stamps
when the title is not footered. VF_FONT_* overrides join the stamp
only when the resolved face path actually changes. A usable override also
follows that face's file bytes, so rewriting the same path invalidates cache.
"""

from __future__ import annotations

import hashlib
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
FIXTURE_IMAGE = ROOT / "factory" / "fixtures" / "still_image.png"
FIXTURE_STAMP = "593c6d63d25c87c4a748"
_FONT_OVERRIDE_ENVS = (
    "VF_FONT_LATIN",
    "VF_FONT_LATIN_BOLD",
    "VF_FONT_CJK",
    "VF_FONT_CJK_BOLD",
    "VF_FONT_CJK_EXTRA",
    "VF_FONTSDIR",
)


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
        "title_zh_hk": "階段",
        "duration_target_s": 12,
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
        "title_zh_hk": "咩係電子圍欄？",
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
    from slides.stamps import _lesson_painted_titles

    title_payload = _lesson_painted_titles(lesson, code, second)
    if title_payload:
        payload["titles"] = title_payload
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


def _pop_font_overrides() -> dict[str, str]:
    saved: dict[str, str] = {}
    for key in _FONT_OVERRIDE_ENVS:
        if key in os.environ:
            saved[key] = os.environ.pop(key)
    return saved


def _restore_font_overrides(saved: dict[str, str]) -> None:
    for key in _FONT_OVERRIDE_ENVS:
        os.environ.pop(key, None)
    os.environ.update(saved)


def _copy_font(src: str, dest: Path) -> Path:
    dest.write_bytes(Path(src).read_bytes())
    return dest


def _rewrite_font(path: Path, payload: bytes) -> None:
    """Replace font bytes in place. Callers must not hold the file open."""
    path.write_bytes(payload)


class LessonStampLegacyDigest(unittest.TestCase):
    def test_default_cuhk_navy_matches_frozen_legacy_digest(self):
        os.environ.pop("VF_LEGACY_REVEAL", None)
        os.environ.pop("VF_TYPOGRAPHY", None)
        saved_fonts = _pop_font_overrides()
        self.addCleanup(_restore_font_overrides, saved_fonts)
        lesson = load_lesson(FIXTURE)
        lesson["_yaml"] = str(FIXTURE)
        plain = _lesson()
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
                got = lesson_stamp(plain, theme, "en", None, True)
                self.assertEqual(got, _legacy_lesson_digest(plain, theme, "en", None, True))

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
        "title_zh_hk": "快取",
        "duration_target_s": 20,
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


def _junk_png(path: Path) -> None:
    """Replace a cached still with unreadable bytes. Close any PIL handle first."""
    path.write_bytes(b"not-a-png")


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

    def test_matching_stamp_does_not_reuse_a_junk_base_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            lesson, _source, _out, slide_dir = self._prepare(Path(tmp))
            theme = load_theme("cuhk-navy")
            stamp = lesson_stamp(lesson, theme, "en", None, True)
            holds = [float(beat.get("seconds") or 12) for beat in lesson["beats"]]
            junk = slide_dir / "02_why.png"
            self.assertTrue(junk.is_file())
            _assert_png(junk)
            _junk_png(junk)
            self.assertTrue(stamp_matches(slide_dir, stamp))
            self.assertTrue(junk.is_file())
            self.assertFalse(stamp_cache_reusable(
                slide_dir, stamp, lesson, stage_cards=True, durations=holds,
            ))

    def test_slides_only_repaints_a_junk_base_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            lesson, source, out, slide_dir = self._prepare(Path(tmp))
            junk = slide_dir / "02_why.png"
            self.assertTrue(junk.is_file())
            _assert_png(junk)
            _junk_png(junk)
            log = self._build(source, out)
            self.assertTrue(junk.is_file())
            _assert_png(junk)
            self.assertEqual(len(list_slide_pngs(slide_dir)), _base_png_count(lesson))
            self.assertEqual(_slides_only_count(log), _base_png_count(lesson))
            self.assertNotIn("progress: slides 1/1 en reuse", _last_build_log(log))
            self.assertIn("slides: paint", _last_build_log(log))

    def test_slides_only_repaints_a_junk_staged_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            lesson, source, out, slide_dir = self._prepare(Path(tmp))
            beat = lesson["beats"][1]
            self.assertEqual(stage_plan(beat, 12.0, force=True), [1, 2, 3])
            junk = slide_dir / "02_why_s2.png"
            self.assertTrue(junk.is_file())
            _assert_png(junk)
            _junk_png(junk)
            log = self._build(source, out)
            self.assertTrue(junk.is_file())
            _assert_png(junk)
            self.assertEqual(len(list_slide_pngs(slide_dir)), _base_png_count(lesson))
            self.assertEqual(_slides_only_count(log), _base_png_count(lesson))
            self.assertNotIn("progress: slides 1/1 en reuse", _last_build_log(log))
            self.assertIn("slides: paint", _last_build_log(log))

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


class LessonStampPaintedTitles(unittest.TestCase):
    def test_changing_only_title_en_changes_lesson_and_beat_stamps(self):
        lesson = _cache_lesson()
        beat = lesson["beats"][0]
        theme = load_theme("cuhk-navy")
        lesson_before = lesson_stamp(lesson, theme, "en", None, True)
        beat_before = beat_stamp(beat, "en", None, theme, 0, lesson=lesson)
        lesson["title_en"] = "Cache renamed"
        self.assertNotEqual(lesson_stamp(lesson, theme, "en", None, True), lesson_before)
        self.assertNotEqual(
            beat_stamp(beat, "en", None, theme, 0, lesson=lesson),
            beat_before,
        )

    def test_changing_objective_en_does_not_change_stamps(self):
        lesson = _cache_lesson()
        lesson["objective_en"] = "Keep the cache honest."
        beat = lesson["beats"][0]
        theme = load_theme("cuhk-navy")
        lesson_before = lesson_stamp(lesson, theme, "en", None, True)
        beat_before = beat_stamp(beat, "en", None, theme, 0, lesson=lesson)
        lesson["objective_en"] = "A different objective that slides never paint."
        self.assertEqual(lesson_stamp(lesson, theme, "en", None, True), lesson_before)
        self.assertEqual(
            beat_stamp(beat, "en", None, theme, 0, lesson=lesson),
            beat_before,
        )

    def test_empty_beat_title_fallback_still_follows_lesson_title(self):
        lesson = _cache_lesson()
        lesson["beats"][0]["title_en"] = ""
        lesson["beats"][0]["title_zh"] = ""
        beat = lesson["beats"][0]
        theme = load_theme("cuhk-navy")
        before = beat_stamp(beat, "en", None, theme, 0, lesson=lesson)
        lesson["title_en"] = "Fallback title"
        self.assertNotEqual(beat_stamp(beat, "en", None, theme, 0, lesson=lesson), before)

    def test_whatis_contrast_does_not_hash_an_unpainted_lesson_title(self):
        beat = _whatis_contrast_beat()
        theme = load_theme("cuhk-navy")
        lesson = _whatis_lesson()
        legacy = _legacy_beat_digest(beat, "en", None, theme, 1)
        self.assertEqual(beat_stamp(beat, "en", None, theme, 1, lesson=lesson), legacy)
        lesson["title_en"] = "A different What-is title"
        self.assertEqual(beat_stamp(beat, "en", None, theme, 1, lesson=lesson), legacy)

    def test_rebuild_after_title_change_does_not_reuse_old_slides(self):
        lesson = _cache_lesson()
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / f"{lesson['id']}.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out = root / "out"
            previous = sys.stdout, sys.stderr
            try:
                build(
                    source, out, "en",
                    tts=False, slides_only=True, wanted_cells=["en"],
                    theme_name="cuhk-navy", progress_bar=False,
                    stage_cards=True, write_pdfs=False,
                )
                slide_dir = out / "lessons" / lesson["id"] / "slides" / "en"
                stamp = lesson_stamp(lesson, theme, "en", None, True)
                self.assertTrue(stamp_matches(slide_dir, stamp))
                before = _png_bytes(slide_dir)
                self.assertTrue(before)
                pngs = sorted(slide_dir.glob("*.png"))
                frozen = 1_700_000_000
                for path in pngs:
                    os.utime(path, (frozen, frozen))

                build(
                    source, out, "en",
                    tts=False, slides_only=True, wanted_cells=["en"],
                    theme_name="cuhk-navy", progress_bar=False,
                    stage_cards=True, write_pdfs=False,
                )
                log_path = out / "lessons" / lesson["id"] / "build.log"
                reuse_log = log_path.read_text(encoding="utf-8")
                self.assertIn("progress: slides 1/1 en reuse", _last_build_log(reuse_log))
                self.assertEqual(_png_bytes(slide_dir), before)
                for path in pngs:
                    self.assertEqual(int(path.stat().st_mtime), frozen, path.name)

                lesson["title_en"] = "Cache renamed"
                source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
                changed = lesson_stamp(lesson, theme, "en", None, True)
                self.assertNotEqual(changed, stamp)
                self.assertFalse(stamp_matches(slide_dir, changed))
                build(
                    source, out, "en",
                    tts=False, slides_only=True, wanted_cells=["en"],
                    theme_name="cuhk-navy", progress_bar=False,
                    stage_cards=True, write_pdfs=False,
                )
                after_log = log_path.read_text(encoding="utf-8")
                self.assertNotIn("progress: slides 1/1 en reuse", _last_build_log(after_log))
                self.assertIn("slides: paint", _last_build_log(after_log))
                self.assertTrue(stamp_matches(slide_dir, changed))
                self.assertNotEqual(_png_bytes(slide_dir), before)
            finally:
                sys.stdout, sys.stderr = previous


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
        unsourced = _lesson()
        self.assertEqual(
            beat_stamp(two_column, "en", None, theme, 1, lesson=sourced),
            beat_stamp(two_column, "en", None, theme, 1, lesson=unsourced),
        )
        self.assertNotEqual(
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
            self._expect(staged, beat, theme, plan, None, lesson, fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme, slide_style="")
            self._expect(staged, beat, theme, plan, None, lesson, fresh=False)

            lesson["slide_style"] = "focus"
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            self._expect(staged, beat, theme, plan, "focus", lesson, fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme, slide_style=" Focus ")
            self._expect(staged, beat, theme, plan, "focus", lesson, fresh=False)

            write_stage_slides(lesson, dest, "en", [12.0], theme=theme, slide_style="compact")
            self._expect(staged, beat, theme, plan, "compact", lesson, fresh=True)

            tinted = dict(theme)
            tinted["gold"] = (9, 8, 7)
            tinted["blobs"] = False
            write_stage_slides(lesson, dest, "en", [12.0], theme=tinted, slide_style="compact")
            self._expect(staged, beat, tinted, plan, "compact", lesson, fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=tinted, slide_style="compact")
            self._expect(staged, beat, tinted, plan, "compact", lesson, fresh=False)

    def test_junk_staged_png_is_repainted_and_intact_stills_reuse(self):
        lesson = _lesson()
        beat = lesson["beats"][0]
        theme = load_theme("cuhk-navy")
        plan = stage_plan(beat, 12.0)
        self.assertEqual(plan, [1, 2, 3])
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "slides"
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            staged = [dest / f"01_vs_s{stage}.png" for stage in plan]
            for path in staged:
                _assert_png(path)
            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            self._expect(staged, beat, theme, plan, None, lesson, fresh=False)

            junk = dest / "01_vs_s2.png"
            mark = junk.with_name(junk.name + ".stamp")
            stamp_before = mark.read_text(encoding="utf-8")
            _junk_png(junk)
            self.assertEqual(mark.read_text(encoding="utf-8"), stamp_before)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            _assert_png(junk)
            self.assertNotEqual(int(junk.stat().st_mtime), 1_700_000_000)
            for path in staged:
                if path == junk:
                    continue
                _assert_png(path)

    def _freeze(self, paths) -> None:
        for path in paths:
            os.utime(path, (1_700_000_000, 1_700_000_000))

    def _expect(self, paths, beat, theme, plan, style, lesson, fresh: bool) -> None:
        for path, stage in zip(paths, plan):
            self.assertTrue(path.is_file(), path)
            mark = path.with_name(path.name + ".stamp")
            expected = beat_stamp(
                beat, "en", None, theme, stage, slide_style=style, lesson=lesson,
            )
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
            self._expect_plain(staged, beat, theme, plan, lesson, fresh=True)

            self._freeze(staged)
            write_stage_slides(lesson, dest, "en", [12.0], theme=theme)
            self._expect_plain(staged, beat, theme, plan, lesson, fresh=False)
            for path, stage in zip(staged, plan):
                mark = path.with_name(path.name + ".stamp")
                self.assertEqual(
                    mark.read_text(encoding="utf-8").strip(),
                    beat_stamp(beat, "en", None, theme, stage, lesson=lesson),
                    path.name,
                )
                self.assertNotEqual(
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

    def _expect_plain(self, paths, beat, theme, plan, lesson, fresh: bool) -> None:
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


class LayoutFlagsFontOverrides(unittest.TestCase):
    def setUp(self):
        self._saved_fonts = _pop_font_overrides()
        self.addCleanup(_restore_font_overrides, self._saved_fonts)
        os.environ.pop("VF_LEGACY_REVEAL", None)
        os.environ.pop("VF_TYPOGRAPHY", None)

    def _stamps(self):
        lesson = _lesson()
        beat = lesson["beats"][0]
        theme = load_theme("cuhk-navy")
        return (
            lesson_stamp(lesson, theme, "en", None, True),
            beat_stamp(beat, "en", None, theme, 1),
        )

    def test_default_digest_matches_frozen_legacy_payload(self):
        lesson = load_lesson(FIXTURE)
        lesson["_yaml"] = str(FIXTURE)
        plain = _lesson()
        loaded = load_theme("cuhk-navy")
        flags = layout_flags(loaded)
        for key in (
            "font_latin",
            "font_latin_bold",
            "font_cjk",
            "font_cjk_bold",
            "font_cjk_extra",
            "fontsdir",
            "font_latin_sha256",
            "font_latin_bold_sha256",
            "font_cjk_sha256",
            "font_cjk_bold_sha256",
            "font_cjk_extra_sha256",
        ):
            self.assertNotIn(key, flags)
        self.assertEqual(lesson_stamp(lesson, loaded, "en", None, True), FIXTURE_STAMP)
        self.assertEqual(
            lesson_stamp(plain, loaded, "en", None, True),
            _legacy_lesson_digest(plain, loaded, "en", None, True),
        )
        beat = _beat()
        self.assertEqual(
            beat_stamp(beat, "en", None, loaded, 1),
            _legacy_beat_digest(beat, "en", None, loaded, 1),
        )

    def test_each_usable_override_changes_lesson_and_beat_stamps(self):
        from paths import cjk_regular, latin_bold, latin_regular

        lesson_base, beat_base = self._stamps()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            latin = _copy_font(latin_regular(), root / "override-latin.ttf")
            latin_b = _copy_font(latin_bold(), root / "override-latin-bold.ttf")
            cjk = _copy_font(cjk_regular(), root / "override-cjk.ttf")
            cjk_b = _copy_font(cjk_regular(), root / "override-cjk-bold.ttf")
            extra = _copy_font(cjk_regular(), root / "override-cjk-extra.ttf")
            fontsdir = root / "override-fonts"
            fontsdir.mkdir()
            cases = (
                ("VF_FONT_LATIN", str(latin), "font_latin"),
                ("VF_FONT_LATIN_BOLD", str(latin_b), "font_latin_bold"),
                ("VF_FONT_CJK", str(cjk), "font_cjk"),
                ("VF_FONT_CJK_BOLD", str(cjk_b), "font_cjk_bold"),
                ("VF_FONT_CJK_EXTRA", str(extra), "font_cjk_extra"),
                ("VF_FONTSDIR", str(fontsdir), "fontsdir"),
            )
            for env_key, value, flag_key in cases:
                with self.subTest(env=env_key):
                    os.environ[env_key] = value
                    try:
                        flags = layout_flags(load_theme("cuhk-navy"))
                        self.assertIn(flag_key, flags)
                        self.assertEqual(flags[flag_key], value)
                        self.assertNotIn("mtime", flags)
                        self.assertNotIn("size", flags)
                        if flag_key == "fontsdir":
                            self.assertNotIn("fontsdir_sha256", flags)
                        else:
                            digest = hashlib.sha256(Path(value).read_bytes()).hexdigest()
                            self.assertEqual(flags[f"{flag_key}_sha256"], digest)
                        lesson_got, beat_got = self._stamps()
                        self.assertNotEqual(lesson_got, lesson_base)
                        self.assertNotEqual(beat_got, beat_base)
                    finally:
                        os.environ.pop(env_key, None)
                    lesson_restored, beat_restored = self._stamps()
                    self.assertEqual(lesson_restored, lesson_base)
                    self.assertEqual(beat_restored, beat_base)
                    self.assertEqual(lesson_restored, _legacy_lesson_digest(
                        _lesson(), load_theme("cuhk-navy"), "en", None, True,
                    ))

    def test_missing_or_unusable_override_leaves_the_stamp_unchanged(self):
        lesson_base, beat_base = self._stamps()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            junk = root / "not-a-font.ttf"
            junk.write_text("not a font", encoding="utf-8")
            missing = root / "missing.ttf"
            missing_dir = root / "missing-fonts"
            cases = (
                ("VF_FONT_LATIN", str(missing)),
                ("VF_FONT_LATIN", str(junk)),
                ("VF_FONT_LATIN_BOLD", str(missing)),
                ("VF_FONT_LATIN_BOLD", str(junk)),
                ("VF_FONT_CJK", str(missing)),
                ("VF_FONT_CJK_BOLD", str(missing)),
                ("VF_FONT_CJK_EXTRA", str(missing)),
                ("VF_FONTSDIR", str(missing_dir)),
            )
            for env_key, value in cases:
                with self.subTest(env=env_key, value=Path(value).name):
                    os.environ[env_key] = value
                    try:
                        flags = layout_flags(load_theme("cuhk-navy"))
                        for key in (
                            "font_latin",
                            "font_latin_bold",
                            "font_cjk",
                            "font_cjk_bold",
                            "font_cjk_extra",
                            "fontsdir",
                        ):
                            self.assertNotIn(key, flags)
                            self.assertNotIn(f"{key}_sha256", flags)
                        lesson_got, beat_got = self._stamps()
                        self.assertEqual(lesson_got, lesson_base)
                        self.assertEqual(beat_got, beat_base)
                    finally:
                        os.environ.pop(env_key, None)

    def test_rewriting_override_font_in_place_changes_lesson_and_beat_stamps(self):
        from paths import latin_bold, latin_regular

        lesson = load_lesson(FIXTURE)
        lesson["_yaml"] = str(FIXTURE)
        theme = load_theme("cuhk-navy")
        lesson_base, beat_base = self._stamps()
        first_bytes = Path(latin_regular()).read_bytes()
        second_bytes = Path(latin_bold()).read_bytes()
        self.assertNotEqual(first_bytes, second_bytes)
        with tempfile.TemporaryDirectory() as tmp:
            override = _copy_font(latin_regular(), Path(tmp) / "override-latin.ttf")
            os.environ["VF_FONT_LATIN"] = str(override)
            try:
                flags = layout_flags(theme)
                self.assertEqual(flags["font_latin"], str(override))
                self.assertEqual(
                    flags["font_latin_sha256"],
                    hashlib.sha256(first_bytes).hexdigest(),
                )
                self.assertNotIn("mtime", flags)
                self.assertNotIn("size", flags)
                lesson_first, beat_first = self._stamps()
                self.assertNotEqual(lesson_first, lesson_base)
                self.assertNotEqual(beat_first, beat_base)

                stamped_ns = override.stat().st_mtime_ns
                _rewrite_font(override, first_bytes)
                os.utime(override, ns=(stamped_ns, stamped_ns))
                self.assertEqual(override.read_bytes(), first_bytes)
                lesson_same, beat_same = self._stamps()
                self.assertEqual(lesson_same, lesson_first)
                self.assertEqual(beat_same, beat_first)

                _rewrite_font(override, second_bytes)
                flags_after = layout_flags(theme)
                self.assertEqual(flags_after["font_latin"], str(override))
                self.assertEqual(
                    flags_after["font_latin_sha256"],
                    hashlib.sha256(second_bytes).hexdigest(),
                )
                self.assertNotEqual(flags_after["font_latin_sha256"], flags["font_latin_sha256"])
                lesson_second, beat_second = self._stamps()
                self.assertNotEqual(lesson_second, lesson_first)
                self.assertNotEqual(beat_second, beat_first)
                self.assertEqual(self._stamps(), (lesson_second, beat_second))
            finally:
                os.environ.pop("VF_FONT_LATIN", None)
            lesson_cleared, beat_cleared = self._stamps()
            self.assertEqual(lesson_cleared, lesson_base)
            self.assertEqual(beat_cleared, beat_base)
            self.assertEqual(lesson_stamp(lesson, theme, "en", None, True), FIXTURE_STAMP)
            self.assertEqual(
                lesson_stamp(_lesson(), theme, "en", None, True),
                _legacy_lesson_digest(_lesson(), theme, "en", None, True),
            )


def _save_solid(path: Path, size, color) -> None:
    image = Image.new("RGB", size, color)
    try:
        image.save(path)
    finally:
        image.close()


def _copy_still_fixture(folder: Path) -> tuple[dict, Path, Path]:
    yaml_path = folder / "still_image.yaml"
    image_path = folder / "still_image.png"
    shutil.copyfile(FIXTURE, yaml_path)
    shutil.copyfile(FIXTURE_IMAGE, image_path)
    lesson = load_lesson(yaml_path)
    lesson["_yaml"] = str(yaml_path)
    return lesson, yaml_path, image_path


class StillImageStampBytes(unittest.TestCase):
    def test_replacing_the_fixture_picture_changes_lesson_and_beat_stamps(self):
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory(dir=ROOT / "factory" / "fixtures") as tmp:
            lesson, _yaml_path, image_path = _copy_still_fixture(Path(tmp))
            beat = lesson["beats"][0]
            before = lesson_stamp(lesson, theme, "en", None, True)
            before_beat = beat_stamp(beat, "en", None, theme, 0, lesson=lesson)
            _save_solid(image_path, (18, 30), (12, 180, 90))
            after = lesson_stamp(lesson, theme, "en", None, True)
            after_beat = beat_stamp(beat, "en", None, theme, 0, lesson=lesson)
            self.assertNotEqual(after, before)
            self.assertNotEqual(after_beat, before_beat)
            self.assertEqual(lesson_stamp(lesson, theme, "en", None, True), after)
            self.assertEqual(beat_stamp(beat, "en", None, theme, 0, lesson=lesson), after_beat)

    def test_same_bytes_with_new_mtime_keeps_stamps(self):
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory(dir=ROOT / "factory" / "fixtures") as tmp:
            lesson, _yaml_path, image_path = _copy_still_fixture(Path(tmp))
            beat = lesson["beats"][0]
            before = lesson_stamp(lesson, theme, "en", None, True)
            before_beat = beat_stamp(beat, "en", None, theme, 0, lesson=lesson)
            os.utime(image_path, ns=(1_700_000_000_123_456_789, 1_700_000_000_123_456_789))
            self.assertEqual(lesson_stamp(lesson, theme, "en", None, True), before)
            self.assertEqual(beat_stamp(beat, "en", None, theme, 0, lesson=lesson), before_beat)

    def test_same_size_rewrite_with_different_bytes_changes_stamps(self):
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory(dir=ROOT / "factory" / "fixtures") as tmp:
            lesson, _yaml_path, image_path = _copy_still_fixture(Path(tmp))
            beat = lesson["beats"][0]
            original = image_path.read_bytes()
            before = lesson_stamp(lesson, theme, "en", None, True)
            before_beat = beat_stamp(beat, "en", None, theme, 0, lesson=lesson)
            stamped_ns = image_path.stat().st_mtime_ns
            rewritten = bytearray(original)
            rewritten[-1] ^= 0xFF
            image_path.write_bytes(bytes(rewritten))
            os.utime(image_path, ns=(stamped_ns, stamped_ns))
            self.assertEqual(image_path.stat().st_size, len(original))
            self.assertEqual(image_path.read_bytes(), bytes(rewritten))
            after = lesson_stamp(lesson, theme, "en", None, True)
            after_beat = beat_stamp(beat, "en", None, theme, 0, lesson=lesson)
            self.assertNotEqual(after, before)
            self.assertNotEqual(after_beat, before_beat)

    def test_missing_picture_is_fingerprinted_without_crashing(self):
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory(dir=ROOT / "factory" / "fixtures") as tmp:
            lesson, _yaml_path, image_path = _copy_still_fixture(Path(tmp))
            present = lesson_stamp(lesson, theme, "en", None, True)
            image_path.unlink()
            missing = lesson_stamp(lesson, theme, "en", None, True)
            self.assertNotEqual(missing, present)
            beat = lesson["beats"][0]
            stamped = beat_stamp(beat, "en", None, theme, 0, lesson=lesson)
            self.assertTrue(stamped)

    def test_lesson_with_no_still_image_keeps_the_legacy_digest(self):
        lesson = _lesson()
        theme = load_theme("cuhk-navy")
        self.assertEqual(
            lesson_stamp(lesson, theme, "en", None, True),
            _legacy_lesson_digest(lesson, theme, "en", None, True),
        )
        beat = lesson["beats"][0]
        self.assertEqual(
            beat_stamp(beat, "en", None, theme, 1),
            _legacy_beat_digest(beat, "en", None, theme, 1),
        )

    def test_slides_only_repaints_after_the_picture_is_replaced(self):
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory(dir=ROOT / "factory" / "fixtures") as tmp:
            root = Path(tmp)
            lesson, source, image_path = _copy_still_fixture(root)
            out = root / "out"
            previous = sys.stdout, sys.stderr
            try:
                build(
                    source, out, "en",
                    tts=False, slides_only=True, wanted_cells=["en"],
                    theme_name="cuhk-navy", progress_bar=False,
                    stage_cards=True, write_pdfs=False,
                )
                slide_dir = out / "lessons" / lesson["id"] / "slides" / "en"
                stamp = lesson_stamp(lesson, theme, "en", None, True)
                self.assertTrue(stamp_matches(slide_dir, stamp))
                before = _png_bytes(slide_dir)
                self.assertTrue(before)
                pngs = sorted(slide_dir.glob("*.png"))
                frozen = 1_700_000_000
                for path in pngs:
                    os.utime(path, (frozen, frozen))

                build(
                    source, out, "en",
                    tts=False, slides_only=True, wanted_cells=["en"],
                    theme_name="cuhk-navy", progress_bar=False,
                    stage_cards=True, write_pdfs=False,
                )
                self.assertTrue(stamp_matches(slide_dir, stamp))
                self.assertEqual(_png_bytes(slide_dir), before)
                for path in pngs:
                    self.assertEqual(int(path.stat().st_mtime), frozen, path.name)

                _save_solid(image_path, (22, 34), (200, 40, 80))
                replaced = lesson_stamp(lesson, theme, "en", None, True)
                self.assertNotEqual(replaced, stamp)
                self.assertFalse(stamp_matches(slide_dir, replaced))
                build(
                    source, out, "en",
                    tts=False, slides_only=True, wanted_cells=["en"],
                    theme_name="cuhk-navy", progress_bar=False,
                    stage_cards=True, write_pdfs=False,
                )
                self.assertTrue(stamp_matches(slide_dir, replaced))
                self.assertNotEqual(_png_bytes(slide_dir), before)
            finally:
                sys.stdout, sys.stderr = previous


class ScopedThemeFontIsolationTests(unittest.TestCase):
    def test_use_theme_fonts_and_layout_flags_do_not_mutate_os_environ(self) -> None:
        import threading
        from unittest.mock import patch
        from paths import active_font_overrides, latin_regular
        from slides import typography, use_theme_fonts

        with tempfile.TemporaryDirectory() as tmp:
            override = _copy_font(latin_regular(), Path(tmp) / "theme-title.ttf")
            env_before = dict(os.environ)
            custom_theme = {**load_theme("cuhk-navy"), "title_font": str(override)}
            default_theme = load_theme("cuhk-navy")
            barrier = threading.Barrier(2)
            seen: dict[str, str] = {}
            errors: list[BaseException] = []

            def worker(name: str, theme: dict) -> None:
                try:
                    with use_theme_fonts(theme):
                        barrier.wait(timeout=5)
                        seen[name] = typography.active_font_latin_bold()
                        flags = layout_flags(theme)
                        seen[f"{name}_flag"] = flags.get("font_latin_bold", "")
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)

            with patch("slides.canvas.font_covers", return_value=[]):
                t1 = threading.Thread(target=worker, args=("custom", custom_theme))
                t2 = threading.Thread(target=worker, args=("default", default_theme))
                t1.start()
                t2.start()
                t1.join(timeout=5)
                t2.join(timeout=5)
            self.assertEqual(errors, [])
            self.assertEqual(seen["custom"], str(override))
            self.assertEqual(seen["custom_flag"], str(override))
            self.assertNotEqual(seen["default"], str(override))
            self.assertEqual(seen["default_flag"], "")
            self.assertEqual(active_font_overrides(), {})
            self.assertEqual(dict(os.environ), env_before)


if __name__ == "__main__":
    unittest.main()
