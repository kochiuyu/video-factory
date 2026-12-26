"""Quiz HTML/CSV safety, pack/bundle atomic archives, and Windows handle hygiene."""

from __future__ import annotations

import csv
import io
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bundle
import pack
import quiz
from catalog import iter_lesson_paths
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
LESSONS = {
    "STAT": ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml",
    "ACC": ROOT / "lessons" / "ACC" / "ACC-01.yaml",
    "LAE-W": ROOT / "lessons" / "LAE-W" / "LAE-W-T02-BAND.yaml",
    "P1": ROOT / "lessons" / "P1" / "P1-EVY-01.yaml",
}
STAT_INEQ = ROOT / "lessons" / "STAT" / "STAT-M03-T03-DICDF.yaml"


def _quiet():
    return redirect_stdout(io.StringIO())


def _tmp_leftovers(folder: Path) -> list[Path]:
    if not folder.exists():
        return []
    return [path for path in folder.rglob("*") if path.is_file() and path.name.endswith(".tmp")]


class QuizHtmlEscapeTests(unittest.TestCase):
    def _escape_lesson(self, lesson_id: str) -> dict:
        return {
            "id": lesson_id,
            "title_en": 'Mean <script>alert(1)</script> & "quoted"',
            "title_zh": "平均数 <&> \"引号\"",
            "title_zh_hk": "平均數 <&> 「引號」",
            "quiz": [{
                "id": "Q1",
                "type": "multiple_choice",
                "question_en": "Is 3 < 5 & 5 > 1?",
                "question_zh": "是否 3 < 5 且 5 > 1？",
                "question_zh_hk": "係咪 3 < 5 同 5 > 1？",
                "options_en": ['A: yes <ok> & "sure"', "B: no"],
                "options_zh": ["A: 是 <可以>", "B: 否"],
                "options_zh_hk": ["A: 係 <可以>", "B: 唔係"],
                "answer": "A",
                "explanation_en": "Because 3 < 5 & 5 > 1.",
                "explanation_zh": "因为 3 < 5 且 5 > 1。",
                "explanation_zh_hk": "因為 3 < 5 同 5 > 1。",
            }],
        }

    def _assert_escaped(self, blob: str, stem: str) -> None:
        self.assertIn("Mean &lt;script&gt;alert(1)&lt;/script&gt; &amp; &quot;quoted&quot;", blob)
        self.assertIn("平均数 &lt;&amp;&gt; &quot;引号&quot;", blob)
        self.assertIn("平均數 &lt;&amp;&gt; 「引號」", blob)
        self.assertIn("Is 3 &lt; 5 &amp; 5 &gt; 1?", blob)
        self.assertIn("是否 3 &lt; 5 且 5 &gt; 1？", blob)
        self.assertIn("係咪 3 &lt; 5 同 5 &gt; 1？", blob)
        self.assertIn("A: yes &lt;ok&gt; &amp; &quot;sure&quot;", blob)
        self.assertNotIn("<script>", blob)
        self.assertNotIn("<unsafe>", blob)
        self.assertNotIn("3 < 5", blob)
        self.assertIn(stem, blob)

    def test_html_escapes_markup_quotes_and_bilingual_cjk(self) -> None:
        lesson = self._escape_lesson("ESC-quiz")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            with _quiet():
                csv_path, student, key = quiz.export_lesson_quiz(lesson, out)
            self.assertEqual(csv_path.name, "ESC-quiz_quiz.csv")
            self.assertEqual(student.name, "ESC-quiz_quiz.html")
            sheet = student.read_text(encoding="utf-8")
            keyed = key.read_text(encoding="utf-8")
            for blob in (sheet, keyed):
                self._assert_escaped(blob, "ESC-quiz")
            self.assertIn("Because 3 &lt; 5 &amp; 5 &gt; 1.", keyed)
            self.assertNotIn("Because 3 < 5", keyed)

    def test_render_quiz_html_escapes_script_stem_without_illegal_filenames(self) -> None:
        lesson = self._escape_lesson("ESC-<script>")
        items = quiz.assign_points(quiz.collect_items(lesson))
        title = {
            "en": lesson["title_en"],
            "zh": lesson["title_zh"],
            "zh_hk": lesson["title_zh_hk"],
        }
        sheet = quiz.render_quiz_html(lesson["id"], title, items, answers=False)
        keyed = quiz.render_quiz_html(lesson["id"], title, items, answers=True)
        for blob in (sheet, keyed):
            self._assert_escaped(blob, "ESC-&lt;script&gt;")
        self.assertIn("Because 3 &lt; 5 &amp; 5 &gt; 1.", keyed)
        self.assertEqual(quiz.safe_quiz_stem("ESC-<script>"), "ESC-_script_")
        self.assertEqual(quiz.safe_quiz_stem("STAT-M01-T02-MEAN"), "STAT-M01-T02-MEAN")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            with _quiet():
                csv_path, student, key = quiz.export_lesson_quiz(lesson, out)
            for path in (csv_path, student, key):
                self.assertTrue(path.is_file(), path)
                self.assertNotIn("<", path.name)
                self.assertNotIn(">", path.name)
            self.assertEqual(csv_path.name, "ESC-_script__quiz.csv")
            self._assert_escaped(student.read_text(encoding="utf-8"), "ESC-&lt;script&gt;")

    def test_real_stat_inequality_text_is_escaped(self) -> None:
        lesson = load_lesson(STAT_INEQ)
        with tempfile.TemporaryDirectory() as tmp:
            with _quiet():
                _csv, student, key = quiz.export_lesson_quiz(lesson, Path(tmp))
            keyed = key.read_text(encoding="utf-8")
            student.read_text(encoding="utf-8")
            self.assertIn("P(X &lt;= 1)", keyed)
            self.assertIn("P(X &gt; 1)", keyed)
            self.assertNotIn("P(X <= 1)", keyed)
            self.assertNotIn("P(X > 1)", keyed)


class QuizCsvAndAtomicTests(unittest.TestCase):
    def test_csv_round_trip_keeps_cjk_quotes_and_json_options(self) -> None:
        lesson = load_lesson(LESSONS["STAT"])
        with tempfile.TemporaryDirectory() as tmp:
            with _quiet():
                csv_path, _student, _key = quiz.export_lesson_quiz(lesson, Path(tmp))
            raw = csv_path.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
            with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertGreaterEqual(len(rows), 2)
            first = rows[0]
            self.assertEqual(first["source"], "STAT-M01-T02-MEAN")
            self.assertEqual(first["answer"], "A")
            self.assertIn("平均数", first["prompt_zh"] + first["explanation_zh"])
            options = first["options_en"]
            self.assertTrue(options.startswith("["))
            parsed = __import__("json").loads(options)
            self.assertEqual(parsed[0], lesson["quiz"][0]["options_en"][0])
            rewritten = quiz.render_quiz_csv("STAT-M01-T02-MEAN", quiz.assign_points(quiz.collect_items(lesson)))
            with io.StringIO(rewritten) as handle:
                again = list(csv.DictReader(handle))
            self.assertEqual([row["prompt_en"] for row in again], [row["prompt_en"] for row in rows])

    def test_atomic_write_keeps_previous_quiz_files_when_replace_fails(self) -> None:
        lesson = load_lesson(LESSONS["STAT"])
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            with _quiet():
                csv_path, student, key = quiz.export_lesson_quiz(lesson, out)
            before = {path: path.read_bytes() for path in (csv_path, student, key)}
            with patch("quiz.os.replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    with _quiet():
                        quiz.export_lesson_quiz(lesson, out)
            for path, data in before.items():
                self.assertEqual(path.read_bytes(), data)
            self.assertEqual(_tmp_leftovers(out / "quiz"), [])

    def test_csv_quotes_commas_and_embedded_quotes(self) -> None:
        items = quiz.assign_points([{
            "id": "Q1",
            "source": "QUOTE",
            "type": "comprehension",
            "prompt_en": 'Say "mean, median" clearly',
            "prompt_zh": "请说明，平均数",
            "prompt_zh_hk": "請說明，平均數",
            "answer_en": "",
            "answer_zh": "",
            "answer_zh_hk": "",
        }])
        text = quiz.render_quiz_csv("QUOTE", items)
        self.assertIn('"Say ""mean, median"" clearly"', text)
        with io.StringIO(text) as handle:
            row = next(csv.DictReader(handle))
        self.assertEqual(row["prompt_en"], 'Say "mean, median" clearly')
        self.assertEqual(row["prompt_zh"], "请说明，平均数")


class QuizCorpusCompatibilityTests(unittest.TestCase):
    def test_representative_lessons_export_and_validate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for label, path in LESSONS.items():
                lesson = load_lesson(path)
                self.assertEqual(quiz.validate_lesson_quiz(lesson), [], label)
                with _quiet():
                    written = quiz.export_lesson_quiz(lesson, root / label)
                self.assertEqual(len(written), 3, label)
                for item in written:
                    self.assertTrue(item.is_file(), item)
                    self.assertGreater(item.stat().st_size, 0, item)

    def test_full_corpus_choice_answer_consistency(self) -> None:
        checked = 0
        failures: list[str] = []
        for path in iter_lesson_paths():
            lesson = load_lesson(path)
            issues = quiz.validate_lesson_quiz(lesson)
            checked += 1
            if issues:
                failures.append(f"{path.name}: {issues}")
        self.assertEqual(checked, 658)
        self.assertEqual(failures, [])

    def test_helper_flags_mismatched_choice_without_touching_yaml(self) -> None:
        issues = quiz.validate_quiz_items([{
            "id": "Q9",
            "type": "multiple_choice",
            "answer": "D",
            "options_en": ["A: one", "B: two"],
            "options_zh": ["A: 一", "B: 二"],
            "options_zh_hk": ["A: 一", "B: 二"],
        }])
        self.assertTrue(any("does not match" in row for row in issues), issues)


class PackExportTests(unittest.TestCase):
    def _cell(self, root: Path, name: str = "PACK-01_en.mp4") -> Path:
        cells = root / "cells"
        cells.mkdir(parents=True, exist_ok=True)
        src = cells / name
        src.write_bytes(b"fake-mp4-bytes")
        return src

    def test_treatments_csv_is_deterministic_and_records_format(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = self._cell(root)
            cells = {"en": ("en", "en", "en")}
            with _quiet():
                csv_path = pack.write_experiment_pack(
                    root, "PACK-01", cells, [1.0], sources=[src], lesson_format="9:16",
                )
            with csv_path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["format"], "9:16")
            self.assertEqual(rows[0]["file"], "PACK-01__en__cap-burn__1p00x.mp4")
            first = csv_path.read_text(encoding="utf-8")
            with _quiet():
                pack.write_experiment_pack(
                    root, "PACK-01", cells, [1.0], sources=[src], lesson_format="9:16",
                )
            self.assertEqual(csv_path.read_text(encoding="utf-8"), first)
            self.assertEqual(pack.pack_videos(csv_path)[0].name, rows[0]["file"])

    def test_missing_sources_are_skipped_and_csv_stays_readable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            present = self._cell(root, "PACK-02_en.mp4")
            missing = root / "cells" / "PACK-02_zh.mp4"
            with _quiet():
                csv_path = pack.write_experiment_pack(
                    root,
                    "PACK-02",
                    {"en": ("en", "en", "en"), "zh": ("zh", "zh", "zh")},
                    [1.0],
                    sources=[missing, present],
                )
            videos = pack.pack_videos(csv_path)
            self.assertEqual(len(videos), 1)
            self.assertTrue(videos[0].is_file())
            self.assertEqual(pack.pack_videos(root / "pack" / "missing.csv"), [])

    def test_atomic_csv_replace_and_handle_hygiene(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = self._cell(root, "PACK-03_en.mp4")
            cells = {"en": ("en", "en", "en")}
            with _quiet():
                csv_path = pack.write_experiment_pack(
                    root, "PACK-03", cells, [1.0], sources=[src], lesson_format="16:9",
                )
            before = csv_path.read_bytes()
            with patch("pack.os.replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    with _quiet():
                        pack.write_experiment_pack(
                            root, "PACK-03", cells, [1.0], sources=[src], lesson_format="16:9",
                        )
            self.assertEqual(csv_path.read_bytes(), before)
            self.assertEqual(_tmp_leftovers(root / "pack"), [])
            moved = csv_path.with_name("treatments-moved.csv")
            csv_path.replace(moved)
            self.assertTrue(moved.is_file())
            packed = pack.pack_videos(moved)
            self.assertEqual(len(packed), 1)
            packed[0].unlink()

    def test_srt_scale_missing_source_returns_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out.srt"
            self.assertIsNone(pack.scale_srt(Path(tmp) / "nope.srt", dest, 1.25))
            self.assertFalse(dest.exists())


class BundleExportTests(unittest.TestCase):
    def _seed_lesson_out(self, out_root: Path, lid: str, fmt_marker: str = "clip") -> None:
        lesson_dir = out_root / "lessons" / lid
        for folder, name, payload in (
            ("cells", f"{lid}_en.mp4", b"cell-" + fmt_marker.encode()),
            ("pack", f"{lid}__en__cap-burn__1p00x.mp4", b"pack"),
            ("quiz", f"{lid}_quiz.html", b"<html>quiz</html>"),
            ("srt", "en.srt", b"1\n00:00:00,000 --> 00:00:01,000\nHi\n"),
        ):
            dest = lesson_dir / folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(payload)
        (lesson_dir / "cells" / "skip.tmp").write_bytes(b"tmp")
        (lesson_dir / "cells" / ".stamp").write_bytes(b"stamp")

    def test_course_zip_entry_order_is_deterministic_and_posix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp)
            self._seed_lesson_out(out_root, "ACC-01")
            self._seed_lesson_out(out_root, "ACC-02")
            with _quiet():
                first = bundle.write_course_zip("ACC", out_root)
            with zipfile.ZipFile(first) as zf:
                names = zf.namelist()
                manifest = zf.read("MANIFEST.csv").decode("utf-8")
            self.assertEqual(names[0], "SOP.html")
            self.assertEqual(names[1], "README.txt")
            self.assertEqual(names[-1], "MANIFEST.csv")
            self.assertTrue(all("\\" not in name for name in names))
            self.assertTrue(all(not name.startswith("/") for name in names))
            lesson_entries = [name for name in names if name.startswith("lessons/ACC-01/")]
            self.assertEqual(lesson_entries, sorted(lesson_entries))
            self.assertNotIn("lessons/ACC-01/cells/skip.tmp", names)
            self.assertIn("format", manifest.splitlines()[0])
            with _quiet():
                second = bundle.write_course_zip("ACC", out_root)
            with zipfile.ZipFile(second) as zf:
                self.assertEqual(zf.namelist(), names)
            moved = second.with_name("moved.zip")
            second.replace(moved)
            self.assertTrue(moved.is_file())
            moved.unlink()

    def test_atomic_zip_keeps_previous_archive_when_replace_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp)
            self._seed_lesson_out(out_root, "ACC-01")
            with _quiet():
                zip_path = bundle.write_course_zip("ACC", out_root)
            before = zip_path.read_bytes()
            with patch("bundle.os.replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    with _quiet():
                        bundle.write_course_zip("ACC", out_root)
            self.assertEqual(zip_path.read_bytes(), before)
            self.assertTrue(zipfile.is_zipfile(zip_path))
            leftovers = [path for path in (out_root / "_packs").iterdir() if path.suffix == ".tmp" or path.name.endswith(".tmp")]
            self.assertEqual(leftovers, [])

    def test_missing_outputs_still_write_readable_course_and_ra_zips(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp)
            with _quiet():
                zip_path = bundle.write_course_zip("GAME", out_root)
            with zipfile.ZipFile(zip_path) as zf:
                names = zf.namelist()
                self.assertEqual(names[:2], ["SOP.html", "README.txt"])
                self.assertEqual(names[-1], "MANIFEST.csv")
                manifest = zf.read("MANIFEST.csv").decode("utf-8")
            self.assertIn("path,kind,id,files,format", manifest.splitlines()[0])
            with _quiet():
                ra_path, meta = bundle.write_ra_zip("NO-SUCH-LESSON", out_root)
            self.assertTrue(ra_path.is_file())
            self.assertTrue(any("missing yaml" in row for row in meta["missing"]))
            with zipfile.ZipFile(ra_path) as zf:
                names = zf.namelist()
            self.assertTrue(any(name.endswith("MANIFEST.txt") for name in names))
            self.assertTrue(all("\\" not in name for name in names))
            ra_path.unlink()
            zip_path.unlink()

    def test_sop_write_is_atomic_and_releases_handles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "SOP-ACC.html"
            bundle.write_sop(dest, "ACC")
            text = dest.read_text(encoding="utf-8")
            self.assertIn("Introductory Accounting and Auditing", text)
            before = dest.read_bytes()
            with patch("bundle.os.replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    bundle.write_sop(dest, "ACC")
            self.assertEqual(dest.read_bytes(), before)
            dest.unlink()

    def test_posix_arcname_strips_windows_separators_and_parents(self) -> None:
        self.assertEqual(
            bundle.posix_arcname("lessons\\ACC-01", "..", "cells/en.mp4"),
            "lessons/ACC-01/cells/en.mp4",
        )

    def test_course_and_ra_zips_skip_tmp_mp4_partial_and_dotfiles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp)
            self._seed_lesson_out(out_root, "ACC-01")
            lesson_dir = out_root / "lessons" / "ACC-01"
            for folder, name in (
                ("cells", "ACC-01_en.tmp.mp4"),
                ("cells", "ACC-01_en.partial"),
                ("cells", ".hidden.mp4"),
                ("pack", "ACC-01__en__cap-burn__1p00x.tmp.mp4"),
            ):
                (lesson_dir / folder / name).write_bytes(b"junk")
            with _quiet():
                course_zip = bundle.write_course_zip("ACC", out_root)
                ra_zip, _meta = bundle.write_ra_zip("ACC-01", out_root)
            for zpath in (course_zip, ra_zip):
                with zipfile.ZipFile(zpath) as zf:
                    names = zf.namelist()
                self.assertFalse(any(".tmp.mp4" in n or n.endswith(".partial") or "/.hidden" in n for n in names), names)

    def test_srt_rollover_bom_arrow_text_and_short_hold_non_overlap(self) -> None:
        import mux

        self.assertEqual(mux.format_srt_timestamp(59.9996), "00:01:00,000")
        self.assertEqual(mux.format_srt_timestamp(3599.9996), "01:00:00,000")
        with tempfile.TemporaryDirectory() as tmp:
            srt_path = Path(tmp) / "roll.srt"
            mux.write_srt([(59.9996, 60.5, "A --> B")], srt_path)
            text = srt_path.read_text(encoding="utf-8")
            self.assertIn("00:01:00,000 --> 00:01:00,500", text)
            self.assertNotIn("00:00:60", text)

            bom_src = Path(tmp) / "bom.srt"
            bom_src.write_bytes(
                "\ufeff1\n00:00:01,999 --> 00:00:03,000\nRule: A --> B\n".encode("utf-8")
            )
            scaled = Path(tmp) / "scaled.srt"
            pack.scale_srt(bom_src, scaled, 1.0001)
            out_txt = scaled.read_text(encoding="utf-8")
            self.assertIn("Rule: A --> B", out_txt)
            self.assertNotIn(",1000", out_txt)
            self.assertFalse(out_txt.startswith("\ufeff"))

            roll_src = Path(tmp) / "exact.srt"
            roll_src.write_text("1\n00:00:01,9996 --> 00:00:03,000\nHi\n", encoding="utf-8")
            rolled = Path(tmp) / "rolled.srt"
            pack.scale_srt(roll_src, rolled, 0.5)
            self.assertNotIn(",1000", rolled.read_text(encoding="utf-8"))

        cues = mux.split_beat_cues(0.0, 0.6, "a b c", pages=["a", "b", "c"], holds=[0.2, 0.2, 0.2])
        self.assertLessEqual(cues[0][1], cues[1][0] + 1e-9)
        self.assertLessEqual(cues[1][1], cues[2][0] + 1e-9)


class Batch3PackagingExportTests(unittest.TestCase):
    def test_write_course_zip_uses_stored_for_mp4_and_deflated_for_html_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp) / "out"
            cells_dir = out_root / "lessons" / "TINY-ZIP" / "cells"
            cells_dir.mkdir(parents=True)
            (cells_dir / "tiny.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"x" * 64)
            fake_spec = {
                "title_en": "Test Econ",
                "title_zh": "测试经济",
                "modules": [],
                "lessons": ["TINY-ZIP"],
            }
            with (
                patch.object(bundle, "course_members", return_value=fake_spec),
                patch.object(bundle, "sop_html", return_value="<html><body>SOP</body></html>"),
                patch.object(bundle, "lesson_export_format", return_value="landscape"),
                _quiet(),
            ):
                zip_path = bundle.write_course_zip("ECON", out_root)
            with zipfile.ZipFile(zip_path, "r") as zf:
                infos = {info.filename: info.compress_type for info in zf.infolist()}
            self.assertEqual(infos["lessons/TINY-ZIP/cells/tiny.mp4"], zipfile.ZIP_STORED)
            self.assertEqual(infos["SOP.html"], zipfile.ZIP_DEFLATED)
            self.assertEqual(infos["MANIFEST.csv"], zipfile.ZIP_DEFLATED)

    def test_pdf_readable_valid_and_truncated_via_tail_read(self) -> None:
        import pdfexport

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            valid = root / "valid.pdf"
            body = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n"
            pad = b"%" + b"0" * (70 * 1024) + b"\n"
            xref_offset = len(body) + len(pad)
            valid.write_bytes(
                body
                + pad
                + b"xref\n0 1\n0000000000 65535 f \n"
                + b"trailer\n<< /Size 1 >>\nstartxref\n"
                + f"{xref_offset}\n".encode("ascii")
                + b"%%EOF\n"
            )
            self.assertTrue(pdfexport.pdf_readable(valid))

            truncated = root / "truncated.pdf"
            truncated.write_bytes(body + b"xref\n0 1\nstartxref\n29\n")
            self.assertFalse(pdfexport.pdf_readable(truncated))

            bad_offset = root / "bad_offset.pdf"
            bad_offset.write_bytes(body + b"startxref\n999999\n%%EOF\n")
            self.assertFalse(pdfexport.pdf_readable(bad_offset))

    def test_quiz_collect_items_zh_hk_and_merge_type_to_multiple_choice(self) -> None:
        lesson = {
            "id": "HK-ONLY",
            "beats": [
                {
                    "id": "b1",
                    "q1_zh_hk": "點解要比較邊際成本？",
                }
            ],
        }
        items = quiz.collect_items(lesson)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["prompt_zh_hk"], "點解要比較邊際成本？")

        existing = [{"id": "Q1", "type": "short_answer"}]
        merged = quiz.merge_quiz_rows(
            existing,
            [{"id": "Q1", "original_id": "Q1", "type": "multiple_choice", "prompt_en": "Pick one?"}],
        )
        self.assertEqual(merged[0]["type"], "multiple_choice")
        self.assertEqual(merged[0]["question_en"], "Pick one?")

    def test_series_links_issues_flags_malformed_per_cell_order(self) -> None:
        import series_links

        bad_type = series_links.series_links_issues({"MOD-1": {"en": {"order": "not-a-list"}}})
        self.assertTrue(any("order must be a list" in msg for msg in bad_type), bad_type)

        bad_entries = series_links.series_links_issues(
            {"MOD-1": {"en": {"order": ["", "L1", "L1", "MISS"]}}},
            known_lesson_ids={"L1"},
        )
        self.assertTrue(any("empty lesson id" in msg for msg in bad_entries), bad_entries)
        self.assertTrue(any("duplicate lesson id L1" in msg for msg in bad_entries), bad_entries)
        self.assertTrue(any("unknown lesson id MISS" in msg for msg in bad_entries), bad_entries)


class Batch4SharedHelpersTests(unittest.TestCase):
    def test_cache_atomic_helpers_and_unlink_quiet(self) -> None:
        import cache

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            b_dest = root / "blob.bin"
            cache.atomic_write_bytes(b_dest, b"v1")
            self.assertEqual(b_dest.read_bytes(), b"v1")

            def fail_replace(_src: Path, _dst: Path) -> None:
                raise OSError("boom")

            with self.assertRaises(OSError):
                cache.atomic_write_bytes(b_dest, b"v2", replace_fn=fail_replace)
            self.assertEqual(b_dest.read_bytes(), b"v1")
            self.assertEqual(_tmp_leftovers(root), [])

            t_dest = root / "note.txt"
            cache.atomic_write_text(t_dest, "alpha\n")
            self.assertEqual(t_dest.read_text(encoding="utf-8"), "alpha\n")
            with self.assertRaises(OSError):
                cache.atomic_write_text(t_dest, "beta\n", replace_fn=fail_replace)
            self.assertEqual(t_dest.read_text(encoding="utf-8"), "alpha\n")
            self.assertEqual(_tmp_leftovers(root), [])

            cache.unlink_quiet(t_dest, root / "missing.txt")
            self.assertFalse(t_dest.exists())

    def test_utf8io_yaml_helpers_handle_utf8_and_bom(self) -> None:
        import utf8io

        parsed = utf8io.load_yaml_text("title: 均值\n")
        self.assertEqual(parsed, {"title": "均值"})
        with tempfile.TemporaryDirectory() as tmp:
            bom_yaml = Path(tmp) / "bom.yaml"
            bom_yaml.write_bytes("\ufeffid: BOM-1\ntitle: 測試\n".encode("utf-8"))
            self.assertEqual(utf8io.load_yaml_file(bom_yaml), {"id": "BOM-1", "title": "測試"})


if __name__ == "__main__":
    unittest.main()
