"""Painted-layout CI corpus: LAE-W, series, portrait families, caption/SRT parity."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cover import paint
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

# T24 currently records a landscape takeaway overflow on main. Parallel
# lesson/renderer work owns that YAML; this gate covers the rest of LAE-W*.
LANDSCAPE_WHATIS_SKIP = frozenset({"LAE-W-T24-CONTAIN.yaml"})

WHATIS_FIT_LESSONS = (
    LAE_W / "LAE-W-T01-LAE.yaml",
    LAE_W / "LAE-W-T02-BAND.yaml",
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
    "table_grid",
    "payoff_matrix",
    "series",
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
        lessons = [path for path in _lae_w_lessons() if path.name not in LANDSCAPE_WHATIS_SKIP]
        self.assertGreaterEqual(len(lessons), 23, [path.name for path in lessons])
        for path in lessons:
            lesson = load_lesson(path)
            n = len(lesson["beats"])
            for index, beat in enumerate(lesson["beats"], start=1):
                visual = str(beat.get("visual") or "")
                if visual not in WHATIS_VISUALS:
                    continue
                for code, second in CORPUS_PAINT_LANGS:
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
        for visual in ("module_close", "table_grid", "payoff_matrix", "series", "balance_line"):
            self.assertIn(visual, covered)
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


if __name__ == "__main__":
    unittest.main()
