"""Caption QA: cached word times, reading-rate gates, and --strict-captions."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build
from mux import (
    ALIGN_MODE_ESTIMATED,
    ALIGN_MODE_FALLBACK,
    ALIGN_MODE_WORDS,
    CAP_TIME_WEIGHT,
    CAP_TIME_WORDS,
    QA_CJK_CPS_FAIL,
    QA_EN_WPS_FAIL,
    analyze_caption_beat,
    caption_alignment_mode,
    caption_page_rate,
    caption_pages,
    format_caption_qa_console,
    holds_for_pages,
    page_holds,
    summarize_caption_qa,
    write_caption_qa,
)
from tts import write_words_sidecar


ROOT = Path(__file__).resolve().parents[1]
FACTORY = Path(__file__).resolve().parent

CLEAN_EN = "The mean is a balance point."
CLEAN_ZH = "平均数是平衡点。"
CLEAN_HK = "平均數係平衡點。"
FAST_EN = (
    "If you treat the quietest row as the whole chain, the busy shop runs out "
    "of stock before lunch on most weekdays and the weekend rush starts early."
)
FAST_ZH = "要是把最清闲的那一行当成整条连锁，忙店中午前就会断货，周末还会更早断货。"
FAST_HK = "要是把最清閒嗰一行當成成條連鎖，忙店中午前就會斷貨，週末仲會更早斷貨。"
def _release_build_logs(previous):
    stdout, stderr = previous
    for stream in (sys.stdout, sys.stderr):
        if stream is stdout or stream is stderr:
            continue
        for handle in getattr(stream, "streams", [])[1:]:
            handle.close()
    sys.stdout, sys.stderr = stdout, stderr


def _lesson(*, seconds: float = 8.0, en: str = CLEAN_EN, zh: str = CLEAN_ZH, hk: str = CLEAN_HK) -> dict:
    return {
        "id": "CAPTION-QA",
        "title_en": "Mean",
        "title_zh": "均值",
        "title_zh_hk": "均值",
        "duration_target_s": 16,
        "beats": [{
            "id": "hook",
            "visual": "title_card",
            "seconds": seconds,
            "kicker_en": "STAT",
            "title_en": "What the mean keeps",
            "title_zh": "平均数留下什么",
            "title_zh_hk": "平均數留下什麼",
            "en": en,
            "zh": zh,
            "zh_hk": hk,
        }],
    }


def _write_lesson(folder: Path, lesson: dict) -> Path:
    path = folder / f"{lesson['id']}.yaml"
    path.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
    return path


def _tokens(text: str) -> list[str]:
    body = (text or "").strip()
    if any("\u4e00" <= ch <= "\u9fff" for ch in body):
        return [ch for ch in body if ch.isalnum()]
    return [part for part in body.split() if part]


def _words_for(text: str, start: float = 0.12, step: float = 0.28) -> list[dict]:
    words = []
    t = start
    for token in _tokens(text):
        words.append({"text": token, "start": round(t, 3), "end": round(t + step * 0.8, 3)})
        t += step
    return words


def _write_sidecar(audio_root: Path, lang: str, beat_id: str, words: list[dict]) -> Path:
    dest = audio_root / lang / f"{beat_id}.mp3"
    dest.parent.mkdir(parents=True, exist_ok=True)
    return write_words_sidecar(dest, words, backend="google")


def _preview(source: Path, out_root: Path, *, cells: list[str], strict: bool = False) -> str:
    previous = sys.stdout, sys.stderr
    log = StringIO()
    try:
        with redirect_stdout(log):
            build.build(
                source, out_root, "en",
                tts=False, caption_preview=True, wanted_cells=cells,
                match_titles=True, progress_bar=False, write_pdfs=False,
                strict_captions=strict,
            )
    finally:
        _release_build_logs(previous)
    return log.getvalue()


def _qa_json(out_root: Path, lesson_id: str = "CAPTION-QA") -> dict:
    path = out_root / "lessons" / lesson_id / "preview" / "caption_qa.json"
    return json.loads(path.read_text(encoding="utf-8"))


class CaptionQaMetrics(unittest.TestCase):
    def test_english_rate_uses_words_per_second(self) -> None:
        rate, unit, units = caption_page_rate("The mean is a balance point.", 4.0, "en")
        self.assertEqual(unit, "words_per_sec")
        self.assertEqual(units, 6)
        self.assertAlmostEqual(rate, 1.5)

    def test_zh_and_zh_hk_rates_use_chars_per_second(self) -> None:
        zh_rate, zh_unit, zh_units = caption_page_rate(CLEAN_ZH, 4.0, "zh")
        hk_rate, hk_unit, hk_units = caption_page_rate(CLEAN_HK, 4.0, "zh_hk")
        self.assertEqual(zh_unit, "chars_per_sec")
        self.assertEqual(hk_unit, "chars_per_sec")
        self.assertGreaterEqual(zh_units, 6)
        self.assertGreaterEqual(hk_units, 6)
        self.assertLess(zh_rate, QA_CJK_CPS_FAIL)
        self.assertLess(hk_rate, QA_CJK_CPS_FAIL)
        self.assertAlmostEqual(zh_rate, zh_units / 4.0)
        self.assertAlmostEqual(hk_rate, hk_units / 4.0)

    def test_clean_pages_pass_for_en_zh_zh_hk(self) -> None:
        cases = (
            ("en", CLEAN_EN, 8.0),
            ("zh", CLEAN_ZH, 8.0),
            ("zh_hk", CLEAN_HK, 8.0),
        )
        rows = []
        for lang, text, dur in cases:
            pages = caption_pages(text)
            holds = page_holds(dur, pages)
            row = analyze_caption_beat(
                lang=lang, beat_id="hook", text=text, pages=pages, holds=holds,
                duration=dur, alignment=ALIGN_MODE_ESTIMATED, words_json=False,
            )
            self.assertTrue(row["ok"], row["errors"])
            self.assertEqual(row["alignment"], ALIGN_MODE_ESTIMATED)
            self.assertFalse(row["orphans"])
            rows.append(row)
        summary = summarize_caption_qa("CAPTION-QA", rows)
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["fallback_count"], 0)
        self.assertEqual(summary["alignment"][ALIGN_MODE_ESTIMATED], 3)
        self.assertIn("en", summary["max_rate_by_lang"])
        self.assertIn("zh", summary["max_rate_by_lang"])
        self.assertIn("zh_hk", summary["max_rate_by_lang"])

    def test_unreadable_reading_rate_is_an_error(self) -> None:
        pages = caption_pages(FAST_EN)
        holds = [0.2] * len(pages)
        row = analyze_caption_beat(
            lang="en", beat_id="hook", text=FAST_EN, pages=pages, holds=holds,
            duration=0.2 * len(pages), alignment=ALIGN_MODE_ESTIMATED, words_json=False,
        )
        self.assertFalse(row["ok"])
        self.assertGreaterEqual(row["max_rate"], QA_EN_WPS_FAIL)
        self.assertTrue(any(item["code"] == "reading_rate" for item in row["errors"]))

        for lang, text in (("zh", FAST_ZH), ("zh_hk", FAST_HK)):
            pages = caption_pages(text)
            holds = [0.15] * len(pages)
            row = analyze_caption_beat(
                lang=lang, beat_id="hook", text=text, pages=pages, holds=holds,
                duration=0.15 * len(pages), alignment=ALIGN_MODE_ESTIMATED, words_json=False,
            )
            self.assertFalse(row["ok"], lang)
            self.assertGreaterEqual(row["max_rate"], QA_CJK_CPS_FAIL)
            self.assertEqual(row["rate_unit"], "chars_per_sec")

    def test_empty_page_and_orphan_fragment_are_reported(self) -> None:
        empty = analyze_caption_beat(
            lang="en", beat_id="hook", text=CLEAN_EN, pages=[" "], holds=[2.0],
            duration=2.0, alignment=ALIGN_MODE_ESTIMATED, words_json=False,
        )
        self.assertFalse(empty["ok"])
        self.assertTrue(any(item["code"] == "empty_page" for item in empty["errors"]))

        pages = ["The busy shop runs out of stock before lunch", "today."]
        holds = [3.0, 1.2]
        orphan = analyze_caption_beat(
            lang="en", beat_id="hook",
            text="The busy shop runs out of stock before lunch today.",
            pages=pages, holds=holds, duration=4.2,
            alignment=ALIGN_MODE_ESTIMATED, words_json=False,
        )
        self.assertTrue(orphan["orphans"])
        self.assertTrue(any(item["code"] == "orphan" for item in orphan["warnings"]))
        self.assertTrue(orphan["ok"])

        zh_orphan = analyze_caption_beat(
            lang="zh", beat_id="hook",
            text="忙店中午前就会断货。",
            pages=["忙店中午前就会", "断货。"],
            holds=[2.0, 1.0],
            duration=3.0,
            alignment=ALIGN_MODE_ESTIMATED, words_json=False,
        )
        self.assertTrue(zh_orphan["orphans"])

        hk_orphan = analyze_caption_beat(
            lang="zh_hk", beat_id="hook",
            text="忙店中午前就會斷貨。",
            pages=["忙店中午前就會", "斷貨。"],
            holds=[2.0, 1.0],
            duration=3.0,
            alignment=ALIGN_MODE_ESTIMATED, words_json=False,
        )
        self.assertTrue(hk_orphan["orphans"])

    def test_alignment_fallback_is_an_error_when_words_json_exists(self) -> None:
        pages = caption_pages(CLEAN_EN)
        holds = page_holds(8.0, pages)
        row = analyze_caption_beat(
            lang="en", beat_id="hook", text=CLEAN_EN, pages=pages, holds=holds,
            duration=8.0, alignment=ALIGN_MODE_FALLBACK, words_json=True,
            fallback_reason="letter_mismatch",
        )
        self.assertFalse(row["ok"])
        self.assertTrue(any(item["code"] == "alignment_fallback" for item in row["errors"]))
        self.assertEqual(caption_alignment_mode(True, CAP_TIME_WORDS), ALIGN_MODE_WORDS)
        self.assertEqual(caption_alignment_mode(True, CAP_TIME_WEIGHT), ALIGN_MODE_FALLBACK)
        self.assertEqual(caption_alignment_mode(False, CAP_TIME_WEIGHT), ALIGN_MODE_ESTIMATED)

        summary = summarize_caption_qa("CAPTION-QA", [row], strict=True)
        self.assertFalse(summary["ok"])
        self.assertEqual(summary["fallback_count"], 1)
        text = "\n".join(format_caption_qa_console(summary))
        self.assertIn("fallback=1", text)
        self.assertIn("FAIL", text)

    def test_write_caption_qa_roundtrip(self) -> None:
        pages = caption_pages(CLEAN_EN)
        holds = page_holds(8.0, pages)
        row = analyze_caption_beat(
            lang="en", beat_id="hook", text=CLEAN_EN, pages=pages, holds=holds,
            duration=8.0, alignment=ALIGN_MODE_WORDS, words_json=True,
        )
        summary = summarize_caption_qa("CAPTION-QA", [row], preview=True)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "preview" / "caption_qa.json"
            write_caption_qa(summary, dest)
            loaded = json.loads(dest.read_text(encoding="utf-8"))
            self.assertEqual(loaded["lesson_id"], "CAPTION-QA")
            self.assertTrue(loaded["ok"])
            self.assertEqual(loaded["beats"][0]["alignment"], ALIGN_MODE_WORDS)


class CaptionPreviewWordTimes(unittest.TestCase):
    def test_preview_uses_cached_words_json_and_reports_source(self) -> None:
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _write_lesson(root, lesson)
            out_root = root / "out"
            audio_root = out_root / "lessons" / lesson["id"] / "audio"
            for lang, text in (("en", CLEAN_EN), ("zh_cn", CLEAN_ZH), ("zh_hk", CLEAN_HK)):
                _write_sidecar(audio_root, lang, "hook", _words_for(text))
            log = _preview(source, out_root, cells=["en", "zh", "hk"])
            summary = _qa_json(out_root)
            self.assertTrue(summary["ok"], summary["errors"])
            self.assertEqual(summary["fallback_count"], 0)
            self.assertEqual(summary["words_json_beats"], 3)
            langs = {row["lang"]: row for row in summary["beats"]}
            self.assertEqual(set(langs), {"en", "zh_cn", "zh_hk"})
            for row in summary["beats"]:
                self.assertEqual(row["alignment"], ALIGN_MODE_WORDS, row)
                self.assertTrue(row["words_json"])
            self.assertIn("caption-qa:", log)
            self.assertIn("word_timepoints", log)
            self.assertIn("timing word_timepoints", log)

            pages, holds, _plan, _idx, how = build.preview_beat_pages_and_holds(
                lesson, lesson["beats"][0], 8.0, "en", "en",
                audio_root=audio_root, quiet=True,
            )
            self.assertEqual(how, CAP_TIME_WORDS)
            timed, how_direct = holds_for_pages(8.0, pages, _words_for(CLEAN_EN))
            self.assertEqual(how_direct, CAP_TIME_WORDS)
            self.assertEqual([round(h, 3) for h in holds], [round(h, 3) for h in timed])

    def test_preview_falls_back_to_estimated_without_words_json(self) -> None:
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _write_lesson(root, lesson)
            out_root = root / "out"
            log = _preview(source, out_root, cells=["en", "zh", "hk"])
            summary = _qa_json(out_root)
            self.assertTrue(summary["ok"], summary["errors"])
            self.assertEqual(summary["words_json_beats"], 0)
            self.assertEqual(summary["fallback_count"], 0)
            self.assertTrue(all(row["alignment"] == ALIGN_MODE_ESTIMATED for row in summary["beats"]))
            self.assertIn("estimated", log)
            pages, holds, _plan, _idx, how = build.preview_beat_pages_and_holds(
                lesson, lesson["beats"][0], 8.0, "zh_hk", "zh_hk", quiet=True,
            )
            self.assertEqual(how, CAP_TIME_WEIGHT)
            self.assertEqual(holds, page_holds(8.0, pages))

    def test_preview_reports_fallback_when_sidecar_does_not_match(self) -> None:
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _write_lesson(root, lesson)
            out_root = root / "out"
            audio_root = out_root / "lessons" / lesson["id"] / "audio"
            _write_sidecar(audio_root, "en", "hook", [{"text": "zzzz", "start": 0.1, "end": 0.4}])
            log = _preview(source, out_root, cells=["en"])
            summary = _qa_json(out_root)
            self.assertFalse(summary["ok"])
            self.assertEqual(summary["fallback_count"], 1)
            self.assertEqual(summary["beats"][0]["alignment"], ALIGN_MODE_FALLBACK)
            self.assertTrue(any(item["code"] == "alignment_fallback" for item in summary["errors"]))
            self.assertIn("fallback", log)
            self.assertIn("strict off", log)


class StrictCaptionsGate(unittest.TestCase):
    def test_strict_captions_passes_on_clean_preview(self) -> None:
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _write_lesson(root, lesson)
            out_root = root / "out"
            log = _preview(source, out_root, cells=["en"], strict=True)
            summary = _qa_json(out_root)
            self.assertTrue(summary["ok"], summary["errors"])
            self.assertTrue(summary["strict"])
            self.assertIn("caption-qa: ok", log)

    def test_strict_captions_fails_on_unreadable_preview(self) -> None:
        lesson = _lesson(seconds=1.0, en=FAST_EN, zh=FAST_ZH, hk=FAST_HK)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _write_lesson(root, lesson)
            out_root = root / "out"
            previous = sys.stdout, sys.stderr
            try:
                with redirect_stdout(StringIO()):
                    with self.assertRaises(RuntimeError) as raised:
                        build.build(
                            source, out_root, "en",
                            tts=False, caption_preview=True, wanted_cells=["en"],
                            match_titles=True, progress_bar=False, write_pdfs=False,
                            strict_captions=True,
                        )
            finally:
                _release_build_logs(previous)
            self.assertIn("strict-captions", str(raised.exception))
            summary = _qa_json(out_root)
            self.assertFalse(summary["ok"])
            self.assertTrue(any(item["code"] == "reading_rate" for item in summary["errors"]))

    def test_strict_captions_fails_on_alignment_fallback(self) -> None:
        lesson = _lesson()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = _write_lesson(root, lesson)
            out_root = root / "out"
            audio_root = out_root / "lessons" / lesson["id"] / "audio"
            _write_sidecar(audio_root, "en", "hook", [{"text": "zzzz", "start": 0.1, "end": 0.4}])
            previous = sys.stdout, sys.stderr
            try:
                with redirect_stdout(StringIO()):
                    with self.assertRaises(RuntimeError):
                        build.build(
                            source, out_root, "en",
                            tts=False, caption_preview=True, wanted_cells=["en"],
                            match_titles=True, progress_bar=False, write_pdfs=False,
                            strict_captions=True,
                        )
            finally:
                _release_build_logs(previous)
            summary = _qa_json(out_root)
            self.assertEqual(summary["beats"][0]["alignment"], ALIGN_MODE_FALLBACK)

    def test_cli_strict_captions_exit_codes(self) -> None:
        clean = _lesson()
        bad = _lesson(seconds=1.0, en=FAST_EN, zh=FAST_ZH, hk=FAST_HK)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean_yaml = _write_lesson(root, clean)
            bad_dir = root / "bad"
            bad_dir.mkdir()
            bad_yaml = _write_lesson(bad_dir, bad)
            env = os.environ.copy()
            env["PYTHONUTF8"] = "1"
            env.pop("VF_STRICT_CAPTIONS", None)
            clean_run = subprocess.run(
                [
                    sys.executable, str(FACTORY / "build.py"), str(clean_yaml),
                    "--caption-preview", "--strict-captions", "--cells", "en",
                    "--match-titles", "--out", str(root / "out-clean"),
                ],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(clean_run.returncode, 0, clean_run.stdout + clean_run.stderr)
            self.assertIn("caption-qa: ok", clean_run.stdout)

            help_run = subprocess.run(
                [sys.executable, str(FACTORY / "build.py"), "--help"],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(help_run.returncode, 0, help_run.stderr)
            self.assertIn("--strict-captions", help_run.stdout)

            bad_run = subprocess.run(
                [
                    sys.executable, str(FACTORY / "build.py"), str(bad_yaml),
                    "--caption-preview", "--strict-captions", "--cells", "en",
                    "--match-titles", "--out", str(root / "out-bad"),
                ],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertNotEqual(bad_run.returncode, 0, bad_run.stdout + bad_run.stderr)
            self.assertIn("strict-captions", bad_run.stdout + bad_run.stderr)

            compat = subprocess.run(
                [
                    sys.executable, str(FACTORY / "build.py"), str(bad_yaml),
                    "--caption-preview", "--cells", "en",
                    "--match-titles", "--out", str(root / "out-compat"),
                ],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(compat.returncode, 0, compat.stdout + compat.stderr)


class StillFadeCacheKey(unittest.TestCase):
    def test_vf_still_fade_does_not_change_clip_cache_key(self) -> None:
        audio = Path("missing.mp3")
        holds = [1.0, 3.0]
        with patch.dict(os.environ, {"VF_STILL_FADE": "0.18"}):
            first = build._clip_key([], holds, audio, True, "on")
        with patch.dict(os.environ, {"VF_STILL_FADE": "0.42"}):
            second = build._clip_key([], holds, audio, True, "on")
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
