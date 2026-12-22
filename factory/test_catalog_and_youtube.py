#!/usr/bin/env python3
"""Catalog integrity, YouTube sidecar limits, chapters, Shorts, and series links."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from catalog import (
    catalog_integrity_issues,
    find_duplicate_lesson_ids,
    iter_lesson_paths,
    iter_minicourse_paths,
    iter_module_paths,
    lesson_path,
)
from series_links import (
    atomic_write_text,
    build_links,
    series_links_issues,
    youtube_url_kind,
)
from youtube import (
    TITLE_GUIDE,
    YOUTUBE_DESCRIPTION_MAX,
    chapter_issues,
    parse_chapter_timestamp,
    sidecar_issues,
    write_youtube_sidecars,
    youtube_errors,
    youtube_title,
    youtube_warnings,
)

ROOT = Path(__file__).resolve().parents[1]


def _write_yaml(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class CatalogIntegrity(unittest.TestCase):
    def test_live_corpus_has_unique_ids_and_intact_members(self) -> None:
        duplicates = find_duplicate_lesson_ids()
        self.assertEqual(duplicates, {}, duplicates)
        issues = catalog_integrity_issues()
        self.assertEqual(issues, [], issues)

    def test_discovery_helpers_are_sorted_and_posix_stable(self) -> None:
        lessons = iter_lesson_paths()
        modules = iter_module_paths()
        minis = iter_minicourse_paths()
        self.assertTrue(lessons)
        self.assertEqual(lessons, sorted(lessons, key=lambda path: (path.name, path.as_posix())))
        self.assertEqual(modules, sorted(modules, key=lambda path: (path.name, path.as_posix())))
        self.assertEqual(minis, sorted(minis, key=lambda path: (path.name, path.as_posix())))
        self.assertEqual([path.name for path in lessons], sorted(path.name for path in lessons))
        found = lesson_path("STAT-M01-T02-MEAN")
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.name, "STAT-M01-T02-MEAN.yaml")
        self.assertTrue(found.as_posix().endswith("lessons/STAT/STAT-M01-T02-MEAN.yaml"))

    def test_duplicate_ids_ambiguous_names_and_broken_members(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lessons = root / "lessons"
            modules = root / "modules"
            minis = root / "minicourses"
            _write_yaml(lessons / "STAT" / "STAT-M01-T01-INTRO.yaml", "id: STAT-M01-T01-INTRO\n")
            _write_yaml(lessons / "ACC" / "STAT-M01-T01-INTRO.yaml", "id: OTHER-ID\n")
            _write_yaml(lessons / "STAT" / "DUP.yaml", "id: SHARED\n")
            _write_yaml(modules / "MOD-A.yaml", "id: SHARED\nlessons:\n- STAT-M01-T01-INTRO\n- MISSING-LESSON\n")
            _write_yaml(minis / "MINI-A.yaml", "id: MINI-A\nlessons:\n- STAT-M01-T01-INTRO\n")
            duplicates = find_duplicate_lesson_ids(
                lessons_dir=lessons,
                modules_dir=modules,
                minicourses_dir=minis,
            )
            self.assertIn("SHARED", duplicates)
            self.assertEqual(len(duplicates["SHARED"]), 2)
            issues = catalog_integrity_issues(
                lessons_dir=lessons,
                modules_dir=modules,
                minicourses_dir=minis,
            )
            joined = "\n".join(issues)
            self.assertIn("Duplicate id SHARED", joined)
            self.assertIn("Ambiguous lesson filename STAT-M01-T01-INTRO.yaml", joined)
            self.assertIn("Broken lesson reference MISSING-LESSON", joined)
            self.assertTrue(all("\\" not in issue for issue in issues), issues)


class YoutubeLimitsAndSidecars(unittest.TestCase):
    def test_title_and_description_limits_across_languages(self) -> None:
        long_title = "T" * (TITLE_GUIDE + 5)
        lesson = {
            "id": "YT-LIMIT",
            "title_en": long_title,
            "title_zh": long_title,
            "title_zh_hk": long_title,
            "youtube": {
                "description_en": "e" * (YOUTUBE_DESCRIPTION_MAX + 1),
                "description_zh": "中" * (YOUTUBE_DESCRIPTION_MAX + 1),
                "description_zh_hk": "繁" * (YOUTUBE_DESCRIPTION_MAX + 1),
            },
        }
        warnings = youtube_warnings(lesson, ["en", "zh", "hk"])
        joined = "\n".join(warnings)
        self.assertTrue("guidance 100" in joined or "limit 100" in joined, joined)
        self.assertTrue(any("description_en" in item and "5000" in item for item in warnings), warnings)
        self.assertTrue(any("description_zh" in item and "5000" in item for item in warnings), warnings)
        self.assertTrue(any("description_zh_hk" in item and "5000" in item for item in warnings), warnings)
        errors = youtube_errors(lesson)
        self.assertTrue(any("description_en" in item for item in errors))
        ok = {
            "id": "YT-OK",
            "title_en": "Mean",
            "title_zh": "平均数",
            "title_zh_hk": "平均數",
            "youtube": {
                "description_en": "Short English body.",
                "description_zh": "短正文。",
                "description_zh_hk": "短正文。",
            },
        }
        self.assertEqual(youtube_warnings(ok, ["en", "zh", "hk"]), [])
        for cell in ("en", "zh", "hk"):
            self.assertLessEqual(len(youtube_title(ok, cell)), TITLE_GUIDE)
            self.assertEqual(sidecar_issues(ok, cell), [])

    def test_chapter_timestamps_start_increase_and_need_titles(self) -> None:
        self.assertEqual(parse_chapter_timestamp("0:00"), 0)
        self.assertEqual(parse_chapter_timestamp("00:00"), 0)
        self.assertEqual(parse_chapter_timestamp("1:02:03"), 3723)
        self.assertIsNone(parse_chapter_timestamp("0:99"))
        good = {
            "id": "YT-CH",
            "title_en": "Mean",
            "title_zh": "平均数",
            "youtube": {
                "description_en": "Body\n0:00 Intro\n1:05 Mean\n2:10 Close\n",
                "chapters": [
                    {"time": "0:00", "title": "Intro"},
                    {"time": "1:05", "title": "Mean"},
                    {"time": "02:10", "title": "Close"},
                ],
            },
        }
        self.assertEqual(youtube_errors(good), [])
        self.assertEqual(chapter_issues(good, good["youtube"]["description_en"]), [])
        bad = {
            "id": "YT-CH",
            "title_en": "Mean",
            "title_zh": "平均数",
            "youtube": {
                "chapters": [
                    {"time": "0:10", "title": "Late start"},
                    {"time": "0:10", "title": ""},
                    {"time": "0:05", "title": "Backwards"},
                ]
            },
        }
        issues = chapter_issues(bad)
        joined = "\n".join(issues)
        self.assertIn("0:00", joined)
        self.assertIn("empty title", joined)
        self.assertIn("strictly increasing", joined)
        warnings = youtube_warnings(bad, ["en"])
        self.assertTrue(any("chapters must start" in item for item in warnings), warnings)

    def test_portrait_shorts_metadata_does_not_affect_landscape(self) -> None:
        landscape = {
            "id": "YT-LAND",
            "title_en": "Mean",
            "title_zh": "平均数",
            "format": "16:9",
            "youtube": {"description_en": "Landscape body."},
        }
        self.assertEqual(youtube_warnings(landscape, ["en"]), [])
        portrait = {
            "id": "YT-PORT",
            "title_en": "Mean",
            "title_zh": "平均数",
            "format": "9:16",
            "youtube": {"description_en": "Portrait body."},
        }
        missing = youtube_warnings(portrait, ["en"])
        self.assertTrue(any("#Shorts" in item for item in missing), missing)
        tagged = dict(portrait)
        tagged["youtube"] = {"description_en": "Portrait body.\n#Shorts"}
        self.assertFalse(any("#Shorts" in item for item in youtube_warnings(tagged, ["en"])))
        alias = dict(portrait, format="portrait")
        alias["youtube"] = {"description_en": "Portrait body. #Shorts"}
        self.assertFalse(any("#Shorts" in item for item in youtube_warnings(alias, ["en"])))

    def test_atomic_sidecar_write_replaces_and_leaves_no_temp(self) -> None:
        lesson = {
            "id": "YT-ATOMIC",
            "title_en": "Mean",
            "title_zh": "平均数",
            "youtube": {"description_en": "Atomic body."},
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            paths = write_youtube_sidecars(lesson, {"en": ("en", "en", "en")}, out)
            dest = paths[0]
            self.assertTrue(dest.is_file())
            self.assertEqual(
                dest.read_text(encoding="utf-8"),
                "Mean (English)\n\nAtomic body.\n",
            )
            leftovers = [path.name for path in dest.parent.iterdir() if path.name.endswith(".tmp")]
            self.assertEqual(leftovers, [])
            dest.write_text("stale\n", encoding="utf-8")
            write_youtube_sidecars(lesson, {"en": ("en", "en", "en")}, out)
            self.assertIn("Atomic body.", dest.read_text(encoding="utf-8"))

            target = out / "cells" / "atomic-direct.txt"
            atomic_write_text(target, "one\n")
            seen: list[str] = []

            def boom(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
                seen.append(Path(dst).read_text(encoding="utf-8") if Path(dst).exists() else "")
                raise OSError("replace failed")

            with patch("series_links.os.replace", side_effect=boom):
                with self.assertRaises(OSError):
                    atomic_write_text(target, "two\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "one\n")
            self.assertTrue(seen)
            self.assertTrue(all(item == "one\n" for item in seen), seen)
            leftovers = [path.name for path in target.parent.iterdir() if path.suffix == ".tmp"]
            self.assertEqual(leftovers, [])

    def test_parallel_sidecar_writes_keep_complete_files(self) -> None:
        lesson = {
            "id": "YT-PAR",
            "title_en": "Mean",
            "title_zh": "平均数",
            "youtube": {"description_en": "Parallel body."},
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            errors: list[BaseException] = []

            def worker() -> None:
                try:
                    write_youtube_sidecars(lesson, {"en": ("en", "en", "en")}, out)
                except BaseException as exc:  # noqa: BLE001 — collect worker failures
                    errors.append(exc)

            threads = [threading.Thread(target=worker) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            self.assertEqual(errors, [])
            text = (out / "cells" / "YT-PAR_en.youtube.txt").read_text(encoding="utf-8")
            self.assertEqual(text, "Mean (English)\n\nParallel body.\n")


class SeriesLinksValidation(unittest.TestCase):
    def test_duplicate_malformed_and_unknown_ids(self) -> None:
        self.assertEqual(youtube_url_kind("https://youtu.be/ccc"), "video")
        self.assertEqual(youtube_url_kind("https://www.youtube.com/playlist?list=PLz"), "playlist")
        self.assertIsNone(youtube_url_kind("notaurl"))
        self.assertIsNone(youtube_url_kind("https://example.com/watch?v=ccc"))
        data = {
            "STAT-M01": {
                "total": 2,
                "order": ["STAT-M01-T01-INTRO", "STAT-M01-T02-MEAN", "UNKNOWN-LESSON"],
                "zh": {
                    "playlist_url": "https://example.com/playlist?list=PLz",
                    "urls": {
                        "STAT-M01-T01-INTRO": "https://youtu.be/aaa",
                        "STAT-M01-T02-MEAN": "https://youtu.be/aaa",
                        "UNKNOWN-LESSON": "not-a-url",
                    },
                },
            }
        }
        issues = series_links_issues(
            data,
            ["STAT-M01-T01-INTRO", "STAT-M01-T02-MEAN"],
        )
        joined = "\n".join(issues)
        self.assertIn("unknown lesson id UNKNOWN-LESSON", joined)
        self.assertIn("malformed playlist URL", joined)
        self.assertIn("malformed video URL", joined)
        self.assertIn("duplicate URL", joined)
        warnings = youtube_warnings(
            {"id": "STAT-M01-T02-MEAN", "title_en": "Mean", "title_zh": "平均数"},
            ["en"],
            data,
        )
        self.assertTrue(any("duplicate URL" in item or "unknown lesson id" in item for item in warnings), warnings)

    def test_build_links_and_atomic_json_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tsv = Path(tmp) / "r.tsv"
            tsv.write_text("topic\tzh\ten+zh\nT01\taaa\tbbb\nT02\tccc\t\n", encoding="utf-8")
            data = build_links(
                tsv,
                "STAT-M01",
                ["STAT-M01-T01-INTRO", "STAT-M01-T02-MEAN"],
                {"zh": "PLz"},
            )
            issues = series_links_issues(data, ["STAT-M01-T01-INTRO", "STAT-M01-T02-MEAN"])
            self.assertEqual(issues, [])
            dest = Path(tmp) / "series_links.json"
            atomic_write_text(dest, json.dumps(data, ensure_ascii=False, indent=1) + "\n")
            loaded = json.loads(dest.read_text(encoding="utf-8"))
            self.assertEqual(loaded["STAT-M01"]["zh"]["urls"]["STAT-M01-T02-MEAN"], "https://youtu.be/ccc")
            leftovers = [path.name for path in dest.parent.iterdir() if path.name.endswith(".tmp")]
            self.assertEqual(leftovers, [])

    def test_malformed_series_url_on_lesson_warns(self) -> None:
        lesson = {
            "id": "STAT-M01-T09-CV",
            "title_en": "Which is more spread out?",
            "title_zh": "哪个更分散？",
            "youtube": {"series": {"prev_url_en": "notaurl"}},
        }
        warnings = youtube_warnings(lesson, ["en"])
        self.assertTrue(any("malformed" in item for item in warnings), warnings)


if __name__ == "__main__":
    unittest.main()
