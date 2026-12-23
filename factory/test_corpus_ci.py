"""Painted-layout CI corpus: LAE-W, series, portrait families, caption/SRT parity."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cover import paint
from fit_check_pool import init_validate_worker, map_lesson_checks, resolve_validate_jobs
from langs import beat_text
from mux import (
    _caption_card,
    caption_lines_for,
    caption_pages,
    caption_srt_pages,
    write_srt,
)
from pdfexport import _banner, resolve_export_frame
from slides import WHATIS_VISUALS, capture_landscape_fit_warnings, render_beat
from theme import load_theme
from validate import fit_check_warnings, load_lesson, painted_fit_failures


ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "lessons"
LAE_W = LESSONS / "LAE-W"
THEME_NAME = "cuhk-navy"
LANDSCAPE = (1920, 1080)
PORTRAIT = (1080, 1920)
FRAMES = (LANDSCAPE, PORTRAIT)
PAINT_LANGS = (("en", None), ("zh", None), ("zh_hk", None), ("zh", "en"), ("zh_hk", "en"))
CORPUS_PAINT_LANGS = (("en", None), ("zh", None), ("zh_hk", None), ("zh", "en"))
CAPTION_LANGS = ("en", "zh", "zh_hk")
COVER_CELLS = (("en", "en"), ("zh", "zh"), ("zh_hk", "zh_hk"), ("en+zh", "en"))
OVERFLOW_MARKERS = ("overflow:", "collision:")

WHATIS_FIT_LESSONS = (
    LAE_W / "LAE-W-T01-LAE.yaml",
    LAE_W / "LAE-W-T02-BAND.yaml",
    LAE_W / "LAE-W-T24-CONTAIN.yaml",
)
SERIES_FIT_LESSONS = (
    LESSONS / "STAT" / "STAT-M01-T14-CORR.yaml",
)

CHART_VISUALS = frozenset({
    "rank_line",
    "freq_bars",
    "balance_line",
    "box_line",
    "dev_bars",
    "ratio_bars",
    "quad_scatter",
    "quad_ruler",
    "pair",
    "pair_chart",
    "pair_box",
    "pair_slope",
    "redraw",
    "turns",
    "shrink",
    "mix",
    "coin",
    "schematic_chart",
    "dag",
})
PORTRAIT_READY = CHART_VISUALS | WHATIS_VISUALS | frozenset({
    "module_close",
    "module_open",
    "table_grid",
    "payoff_matrix",
    "series",
    "steps",
})
PORTRAIT_LESSONS = (
    LESSONS / "STAT" / "STAT-M01-T02-MEAN.yaml",
    LESSONS / "STAT" / "STAT-M01-T04-MODE.yaml",
    LESSONS / "STAT" / "STAT-M01-T08-VARSTD.yaml",
    LESSONS / "STAT" / "STAT-M01-T09-CV.yaml",
    LESSONS / "STAT" / "STAT-M01-T10-OUTLIER.yaml",
    LESSONS / "STAT" / "STAT-M01-T13-COV.yaml",
    LESSONS / "STAT" / "STAT-M01-T14-CORR.yaml",
    LAE_W / "LAE-W-T01-LAE.yaml",
    LAE_W / "LAE-W-T02-BAND.yaml",
    LESSONS / "LAE" / "LAE-M01-OUT.yaml",
    LESSONS / "ACC" / "ACC-01.yaml",
    LESSONS / "GAME" / "GAME-M02-PD-02.yaml",
)
WAVE5_PORTRAIT_FAMILIES = (
    ("title_band", LESSONS / "STAT" / "STAT-M10-T01-COUNT.yaml"),
    ("title_band", LESSONS / "STAT" / "STAT-M09-T12-ARDLM.yaml"),
    ("table_grid", LESSONS / "ACC" / "ACC-01.yaml"),
    ("steps", LESSONS / "STAT" / "STAT-M02-T05-ADDIT.yaml"),
    ("ledger", LESSONS / "ACC" / "ACC-45.yaml"),
    ("module_open", LESSONS / "STAT" / "STAT-M03-T15-RECAP.yaml"),
    ("portrait_charts", LESSONS / "STAT" / "STAT-M01-T11-SKEW.yaml"),
)
CORPUS_LESSON_COUNT = 636
STAT_ACC_LESSON_COUNT = 210
# Landscape 16:9 across all 636 lessons is the locked clean baseline.
LANDSCAPE_FIT_ALLOWLIST: dict[str, tuple[str, ...]] = {}
# Synthetic 9:16 STAT+ACC remainder after Wave 5 painted-layout upgrades.
PORTRAIT_STAT_ACC_ALLOWLIST = {
    "STAT-M05-T14-ABTEST": (
        "portrait overflow: beat=ledger lang=en role=title size=52 reason=width+equation",
    ),
}
FULL_CORPUS_FIT_ENV = "VF_FULL_CORPUS_FIT"
CAPTION_LESSONS = (
    LAE_W / "LAE-W-T02-BAND.yaml",
    LESSONS / "STAT" / "STAT-M01-T02-MEAN.yaml",
    LESSONS / "STAT" / "STAT-M01-T14-CORR.yaml",
    LESSONS / "ACC" / "ACC-01.yaml",
    LESSONS / "GAME" / "GAME-M02-PD-02.yaml",
    LESSONS / "LAE" / "LAE-M01-OUT.yaml",
    LESSONS / "P1" / "P1-EVY-01.yaml",
    LESSONS / "P2" / "P2-EVY-09.yaml",
    LESSONS / "P3" / "P3-NUM-01.yaml",
)
PACKAGING_LESSONS = (
    LAE_W / "LAE-W-T02-BAND.yaml",
    LESSONS / "STAT" / "STAT-M01-T14-CORR.yaml",
    LESSONS / "ACC" / "ACC-01.yaml",
    LESSONS / "GAME" / "GAME-M02-PD-02.yaml",
    LESSONS / "LAE" / "LAE-M01-OUT.yaml",
)


def _close(*images) -> None:
    for image in images:
        closer = getattr(image, "close", None)
        if callable(closer):
            closer()


def _theme():
    return load_theme(THEME_NAME)


def _portrait_lesson(lesson: dict) -> dict:
    painted = dict(lesson)
    painted["format"] = "9:16"
    return painted


def _overflow_rows(warnings) -> list[str]:
    return [row for row in warnings if any(marker in row for marker in OVERFLOW_MARKERS)]


def _lae_w_lessons() -> list[Path]:
    return sorted(LAE_W.glob("LAE-W-*.yaml"))


def _all_lesson_paths() -> list[Path]:
    return sorted(path for path in LESSONS.rglob("*.yaml") if path.is_file())


def _stat_acc_paths() -> list[Path]:
    found: list[Path] = []
    for folder in ("STAT", "ACC"):
        found.extend(sorted(path for path in (LESSONS / folder).rglob("*.yaml") if path.is_file()))
    return found


def _full_corpus_fit_enabled() -> bool:
    return os.environ.get(FULL_CORPUS_FIT_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


def _portrait_fit_row(path_str: str) -> dict:
    """Spawn-safe synthetic 9:16 fit-check for one lesson YAML path."""
    path = Path(path_str)
    lesson = dict(load_lesson(path))
    lesson["format"] = "9:16"
    warnings = painted_fit_failures(fit_check_warnings(lesson))
    return {
        "id": str(lesson.get("id") or path.stem),
        "path": path_str,
        "warnings": list(warnings),
    }


def _map_portrait_fit(paths: list[Path]) -> list[dict]:
    payloads = [str(path) for path in paths]
    workers = resolve_validate_jobs(None, fit_check=True, file_count=len(payloads) or 1)
    if workers <= 1 or len(payloads) <= 1:
        init_validate_worker()
        return [_portrait_fit_row(item) for item in payloads]
    ctx = get_context("spawn")
    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=ctx,
        initializer=init_validate_worker,
    ) as pool:
        return list(pool.map(_portrait_fit_row, payloads, chunksize=1))


def _unexpected_fit_warnings(lesson_id: str, warnings: list[str], allowlist: dict[str, tuple[str, ...]]) -> list[str]:
    allowed = set(allowlist.get(lesson_id) or ())
    return [row for row in warnings if row not in allowed]


_SERIES_BEATS: list[tuple[Path, dict, dict]] | None = None


def _series_beats() -> list[tuple[Path, dict, dict]]:
    global _SERIES_BEATS
    if _SERIES_BEATS is not None:
        return _SERIES_BEATS
    found = []
    for path in sorted(LESSONS.rglob("*.yaml")):
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if "visual: series" not in raw and "visual: 'series'" not in raw:
            continue
        try:
            lesson = load_lesson(path)
        except Exception:
            continue
        if not isinstance(lesson, dict):
            continue
        for beat in lesson.get("beats") or []:
            if str((beat or {}).get("visual") or "") == "series":
                found.append((path, lesson, beat))
    _SERIES_BEATS = found
    return found


def _paint_beat(beat, lesson, index, n, code, second, theme):
    image = None
    try:
        with capture_landscape_fit_warnings() as warnings:
            image = render_beat(
                beat, lesson, index, n, code, theme, second_lang=second,
            )
        return image.size, list(warnings)
    finally:
        _close(image)


def _read_srt_bodies(path: Path) -> list[str]:
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    bodies: list[str] = []
    for block in raw.split("\n\n"):
        lines = block.splitlines()
        if len(lines) < 2 or "-->" not in lines[1]:
            continue
        bodies.append("\n".join(lines[2:]))
    return bodies


def _cues_from_pages(pages: list[str]) -> list[tuple[float, float, str]]:
    cues: list[tuple[float, float, str]] = []
    stamp = 0.0
    for page in pages:
        cues.append((stamp, stamp + 0.9, page))
        stamp += 1.0
    return cues


def _lesson_caption_pages(lesson: dict, text: str, frame: tuple[int, int]) -> list[str]:
    keep_units = bool(lesson.get("caption_keep"))
    with caption_lines_for(lesson):
        burned = caption_pages(text, keep_units, frame_size=frame)
        sidecar = caption_srt_pages(text, keep_units, frame_size=frame)
    if burned != sidecar:
        raise AssertionError(f"burned pages {burned!r} != SRT pages {sidecar!r}")
    return burned


class CorpusDiscovery(unittest.TestCase):
    def test_lae_w_and_series_lessons_are_present(self):
        whatis = _lae_w_lessons()
        self.assertGreaterEqual(len(whatis), 24, [path.name for path in whatis])
        visuals = set()
        for path in whatis:
            lesson = load_lesson(path)
            visuals.update(str(beat.get("visual") or "") for beat in lesson.get("beats") or [])
        self.assertTrue(WHATIS_VISUALS.issubset(visuals), visuals)
        series = _series_beats()
        self.assertGreaterEqual(len(series), 10, [path.name for path, _lesson, _beat in series])
        ids = {path.stem for path, _lesson, _beat in series}
        self.assertIn("STAT-M01-T02-MEAN", ids)
        self.assertIn("STAT-M01-T14-CORR", ids)
        self.assertNotIn("manim", sys.modules)


class LandscapeWhatisAndSeries(unittest.TestCase):
    def test_representative_whatis_and_series_lessons_pass_fit_check(self):
        theme = _theme()
        for path in WHATIS_FIT_LESSONS + SERIES_FIT_LESSONS:
            self.assertTrue(path.is_file(), path)
            lesson = load_lesson(path)
            with self.subTest(lesson=path.name):
                warnings = fit_check_warnings(lesson, theme=theme)
                self.assertEqual(painted_fit_failures(warnings), [], warnings)

    def test_lae_w_whatis_beats_paint_without_overflow_or_collision(self):
        theme = _theme()
        checked = 0
        failures = []
        lessons = _lae_w_lessons()
        self.assertGreaterEqual(len(lessons), 24, [path.name for path in lessons])
        self.assertTrue(any(path.name == "LAE-W-T24-CONTAIN.yaml" for path in lessons))
        for path in lessons:
            lesson = load_lesson(path)
            n = len(lesson["beats"])
            for index, beat in enumerate(lesson["beats"], start=1):
                visual = str(beat.get("visual") or "")
                if visual not in WHATIS_VISUALS:
                    continue
                for code, second in PAINT_LANGS:
                    checked += 1
                    size, warnings = _paint_beat(
                        beat, lesson, index, n, code, second, theme,
                    )
                    bad = _overflow_rows(warnings)
                    if size != LANDSCAPE or bad:
                        failures.append(
                            f"{path.name}:{beat.get('id')} {visual} {code}+{second or '-'} "
                            f"size={size} {bad[:2]}"
                        )
        self.assertGreater(checked, 0)
        self.assertEqual(failures, [])

    def test_series_beats_paint_without_overflow_or_collision(self):
        theme = _theme()
        beats = _series_beats()
        self.assertEqual(len(beats), 10)
        failures = []
        checked = 0
        for path, lesson, beat in beats:
            n = len(lesson["beats"])
            index = lesson["beats"].index(beat) + 1
            for code, second in CORPUS_PAINT_LANGS:
                checked += 1
                size, warnings = _paint_beat(
                    beat, lesson, index, n, code, second, theme,
                )
                bad = _overflow_rows(warnings)
                if size != LANDSCAPE or bad:
                    failures.append(
                        f"{path.name}:{beat.get('id')} {code}+{second or '-'} "
                        f"size={size} {bad[:2]}"
                    )
        self.assertEqual(checked, 10 * len(CORPUS_PAINT_LANGS))
        self.assertEqual(failures, [])


LONG_TAKEAWAY_RULE = {
    "en": (
        "Containment is the overall task of keeping the aircraft inside. "
        "A fence, an awareness function, or a return-to-home setting is not, "
        "by itself, containment. The glossary wording is about sandbox areas or routes."
    ),
    "zh": "Containment 是把飞行器留在范围内的整体任务。围栏、察觉功能或自动返航设置，本身都不是 containment。词汇表的表述针对的是沙盒区域或航线。",
    "zh_hk": "Containment 係把飛行器留喺範圍內嘅整體任務。圍欄、察覺功能或自動返航設定，本身都唔係 containment。詞彙表嘅表述針對嘅係沙盒區域或航線。",
}


def _long_takeaway_lesson() -> dict:
    return {
        "id": "LAE-W-LONG-RULE",
        "title_en": "What is containment?",
        "title_zh": "什么是 containment？",
        "title_zh_hk": "咩係 containment？",
        "duration_target_s": 12,
        "beats": [{
            "id": "rule",
            "visual": "whatis_takeaway",
            "seconds": 12,
            "rule_en": LONG_TAKEAWAY_RULE["en"],
            "rule_zh": LONG_TAKEAWAY_RULE["zh"],
            "rule_zh_hk": LONG_TAKEAWAY_RULE["zh_hk"],
            "en": "Remember the rule.",
            "zh": "记住这条规则。",
            "zh_hk": "記住呢條規則。",
        }],
    }


class LandscapeWhatisTakeawayFit(unittest.TestCase):
    def _assert_clean(self, lesson, beat, frame, label):
        theme = _theme()
        n = len(lesson["beats"])
        index = lesson["beats"].index(beat) + 1
        failures = []
        for code, second in PAINT_LANGS:
            image = None
            try:
                with capture_landscape_fit_warnings() as warnings:
                    image = render_beat(
                        beat, lesson, index, n, code, theme, second_lang=second,
                    )
                bad = painted_fit_failures(list(warnings)) or _overflow_rows(warnings)
                if image.size != frame or bad:
                    failures.append(
                        f"{label} {code}+{second or '-'} size={image.size} {bad[:3]}"
                    )
            finally:
                _close(image)
        self.assertEqual(failures, [])

    def test_t24_takeaway_fits_landscape_and_portrait(self):
        path = LAE_W / "LAE-W-T24-CONTAIN.yaml"
        lesson = load_lesson(path)
        beat = next(item for item in lesson["beats"] if item.get("id") == "rule")
        self.assertEqual(beat.get("visual"), "whatis_takeaway")
        self._assert_clean(lesson, beat, LANDSCAPE, "T24 landscape")
        portrait = _portrait_lesson(lesson)
        portrait_beat = next(item for item in portrait["beats"] if item.get("id") == "rule")
        self._assert_clean(portrait, portrait_beat, PORTRAIT, "T24 portrait")

    def test_long_takeaway_prose_fits_both_frames(self):
        lesson = _long_takeaway_lesson()
        beat = lesson["beats"][0]
        self._assert_clean(lesson, beat, LANDSCAPE, "long landscape")
        portrait = _portrait_lesson(lesson)
        self._assert_clean(portrait, portrait["beats"][0], PORTRAIT, "long portrait")

    def test_t24_png_closes_before_unlink(self):
        path = LAE_W / "LAE-W-T24-CONTAIN.yaml"
        lesson = load_lesson(path)
        beat = next(item for item in lesson["beats"] if item.get("id") == "rule")
        image = None
        try:
            image = render_beat(beat, lesson, 4, len(lesson["beats"]), "en", _theme())
            self.assertEqual(image.size, LANDSCAPE)
            with tempfile.TemporaryDirectory() as folder:
                dest = Path(folder) / "t24-rule.png"
                image.save(dest)
                _close(image)
                image = None
                self.assertTrue(dest.is_file())
                with Image.open(dest) as saved:
                    saved.load()
                    self.assertEqual(saved.size, LANDSCAPE)
                dest.unlink()
                self.assertFalse(dest.exists())
        finally:
            _close(image)


class PortraitReadyFamilies(unittest.TestCase):
    def test_representative_lessons_paint_clean_in_synthetic_portrait(self):
        theme = _theme()
        covered = set()
        failures = []
        checked = 0
        for path in PORTRAIT_LESSONS:
            self.assertTrue(path.is_file(), path)
            lesson = _portrait_lesson(load_lesson(path))
            n = len(lesson["beats"])
            for index, beat in enumerate(lesson["beats"], start=1):
                visual = str(beat.get("visual") or "")
                if visual not in PORTRAIT_READY:
                    continue
                covered.add(visual)
                for code, second in PAINT_LANGS:
                    checked += 1
                    size, warnings = _paint_beat(
                        beat, lesson, index, n, code, second, theme,
                    )
                    bad = painted_fit_failures(warnings) or _overflow_rows(warnings)
                    if size != PORTRAIT or bad:
                        failures.append(
                            f"{path.name}:{beat.get('id')} {visual} {code}+{second or '-'} "
                            f"size={size} {bad[:2]}"
                        )
        self.assertGreater(checked, 0)
        self.assertTrue(WHATIS_VISUALS.issubset(covered), covered)
        for visual in ("module_close", "table_grid", "payoff_matrix", "series", "balance_line", "steps"):
            self.assertIn(visual, covered)
        self.assertEqual(failures, [])

    def test_wave5_families_fit_check_clean_in_synthetic_portrait(self):
        theme = _theme()
        covered = set()
        failures = []
        for family, path in WAVE5_PORTRAIT_FAMILIES:
            self.assertTrue(path.is_file(), path)
            lesson = _portrait_lesson(load_lesson(path))
            covered.add(family)
            with self.subTest(family=family, lesson=path.name):
                warnings = painted_fit_failures(fit_check_warnings(lesson, theme=theme))
                if warnings:
                    failures.append(f"{path.name} {family}: {warnings[:3]}")
        self.assertEqual(
            covered,
            {"title_band", "table_grid", "steps", "ledger", "module_open", "portrait_charts"},
        )
        self.assertEqual(failures, [])

    def test_portrait_covers_and_pdf_banners_match_real_lesson_frames(self):
        for path in PACKAGING_LESSONS:
            lesson = _portrait_lesson(load_lesson(path))
            frame = resolve_export_frame(str(lesson.get("id") or path.stem), lesson=lesson)
            self.assertEqual(frame, PORTRAIT, path.name)
            for slide, speech in COVER_CELLS:
                cover = banner = None
                try:
                    with self.subTest(lesson=path.name, slide=slide):
                        cover = paint(lesson, slide, speech)
                        banner = _banner(f"{lesson['id']}  ·  {slide}", "Slides", frame)
                        self.assertEqual(cover.size, PORTRAIT)
                        self.assertEqual(banner.size, PORTRAIT)
                finally:
                    _close(cover, banner)


class CaptionBurnSrtParity(unittest.TestCase):
    def test_multi_family_sample_keeps_burn_in_and_srt_wrap_in_lockstep(self):
        mismatches: list[str] = []
        checked = 0
        burned_cards = 0
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            srt_path = root / "cues.srt"
            for path in CAPTION_LESSONS:
                self.assertTrue(path.is_file(), path)
                lesson = load_lesson(path)
                beats = [beat for beat in (lesson.get("beats") or []) if isinstance(beat, dict)]
                sample_ids = {beats[0].get("id"), beats[-1].get("id")} if beats else set()
                for beat in beats:
                    for lang in CAPTION_LANGS:
                        text = beat_text(beat, lang)
                        if not text:
                            continue
                        for frame in FRAMES:
                            pages = _lesson_caption_pages(lesson, text, frame)
                            checked += len(pages)
                            if beat.get("id") not in sample_ids:
                                continue
                            image = None
                            card_path = root / "card.png"
                            try:
                                write_srt(_cues_from_pages(pages), srt_path)
                                bodies = _read_srt_bodies(srt_path)
                                if bodies != pages:
                                    mismatches.append(
                                        f"{path.name} {beat.get('id')} {lang} {frame}: "
                                        f"{bodies!r} != {pages!r}"
                                    )
                                _caption_card(pages[0], card_path, frame[0], frame[1])
                                image = Image.open(card_path)
                                image.load()
                                self.assertEqual(image.size, frame)
                                burned_cards += 1
                            finally:
                                _close(image)
                                card_path.unlink(missing_ok=True)
                                srt_path.unlink(missing_ok=True)
        self.assertGreater(checked, 0)
        self.assertGreater(burned_cards, 0)
        self.assertEqual(mismatches, [], f"{len(mismatches)} mismatches across {checked} pages")


@unittest.skipUnless(
    _full_corpus_fit_enabled(),
    f"set {FULL_CORPUS_FIT_ENV}=1 to paint the 636-lesson landscape and STAT+ACC portrait corpora",
)
class FullCorpusPaintedFit(unittest.TestCase):
    def test_landscape_636_lessons_match_clean_fit_baseline(self):
        paths = _all_lesson_paths()
        self.assertEqual(len(paths), CORPUS_LESSON_COUNT, [path.name for path in paths[:5]])
        workers = resolve_validate_jobs(None, fit_check=True, file_count=len(paths))
        rows = map_lesson_checks(paths, fit_check=True, jobs=workers)
        unexpected = []
        warned = []
        for path, row in zip(paths, rows):
            self.assertEqual(row.get("kind"), "checked", row)
            lesson = row.get("lesson") or {}
            lesson_id = str(lesson.get("id") or path.stem)
            warnings = painted_fit_failures(list(row.get("fit_warns") or []))
            extra = _unexpected_fit_warnings(lesson_id, warnings, LANDSCAPE_FIT_ALLOWLIST)
            if extra:
                unexpected.append(f"{lesson_id}: {extra[:3]}")
            if warnings:
                warned.append(lesson_id)
        self.assertEqual(LANDSCAPE_FIT_ALLOWLIST, {})
        self.assertEqual(unexpected, [])
        self.assertEqual(warned, [])

    def test_stat_acc_synthetic_portrait_matches_allowlisted_baseline(self):
        paths = _stat_acc_paths()
        self.assertEqual(len(paths), STAT_ACC_LESSON_COUNT, [path.name for path in paths[:5]])
        rows = _map_portrait_fit(paths)
        unexpected = []
        warned = []
        seen_allowlisted = set()
        for row in rows:
            lesson_id = str(row.get("id") or "")
            warnings = list(row.get("warnings") or [])
            extra = _unexpected_fit_warnings(lesson_id, warnings, PORTRAIT_STAT_ACC_ALLOWLIST)
            if extra:
                unexpected.append(f"{lesson_id}: {extra[:3]}")
            if warnings:
                warned.append(lesson_id)
            if lesson_id in PORTRAIT_STAT_ACC_ALLOWLIST:
                seen_allowlisted.add(lesson_id)
                missing = [
                    item for item in PORTRAIT_STAT_ACC_ALLOWLIST[lesson_id]
                    if item not in warnings
                ]
                if missing:
                    unexpected.append(f"{lesson_id} missing allowlisted warning(s): {missing}")
        self.assertEqual(sorted(PORTRAIT_STAT_ACC_ALLOWLIST), ["STAT-M05-T14-ABTEST"])
        self.assertEqual(seen_allowlisted, set(PORTRAIT_STAT_ACC_ALLOWLIST))
        self.assertEqual(unexpected, [])
        self.assertEqual(sorted(warned), ["STAT-M05-T14-ABTEST"])


if __name__ == "__main__":
    unittest.main()
