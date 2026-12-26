"""Module and minicourse discovery, YAML loading, ordering, and stamp helpers.

These tests stay on temporary trees and close every handle they open, so the
same cases run on Ubuntu and Windows.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cache import (
    atomic_write_text,
    folder_stamp_ok,
    read_stamp_text,
    sha256_obj,
    stamp_ok,
    write_folder_stamp,
    write_mark,
)
from catalog import (
    area_for_id,
    is_module_id,
    iter_minicourse_paths,
    iter_module_paths,
    lesson_path,
    out_dir,
)
from modules import (
    _add,
    _concat_srts,
    _shift_srt,
    build_minicourse,
    build_module,
    is_minicourse,
    is_module,
    list_modules,
    load_module,
    module_errors,
)

ROOT = Path(__file__).resolve().parents[1]
GAME_M01 = ROOT / "modules" / "GAME-M01.yaml"
STAT_M01 = ROOT / "minicourses" / "STAT-M01.yaml"
GAME_IN = "GAME-M01-IN"
GAME_GI = "GAME-M01-GI"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _capture(fn, *args, **kwargs):
    buf = StringIO()
    with redirect_stdout(buf):
        result = fn(*args, **kwargs)
    return result, buf.getvalue()


def _module_yaml(
    mid: str = "TMP-M01",
    lessons: list[str] | None = None,
    *,
    kind: str = "module",
    title: str = "Temp module",
) -> str:
    members = lessons if lessons is not None else [GAME_IN, GAME_GI]
    body = {
        "id": mid,
        "kind": kind,
        "title_en": title,
        "lessons": members,
    }
    return yaml.safe_dump(body, allow_unicode=True, sort_keys=False)


class DiscoveryAndLoadingTests(unittest.TestCase):
    def test_live_module_and_minicourse_discovery_is_sorted(self) -> None:
        modules = list_modules()
        catalog_modules = iter_module_paths()
        minis = iter_minicourse_paths()
        self.assertTrue(modules)
        self.assertTrue(minis)
        self.assertEqual(modules, catalog_modules)
        self.assertEqual(modules, sorted(modules, key=lambda path: (path.name, path.as_posix())))
        self.assertEqual(minis, sorted(minis, key=lambda path: (path.name, path.as_posix())))
        self.assertIn(GAME_M01, modules)
        self.assertIn(STAT_M01, minis)
        self.assertTrue(all(path.suffix == ".yaml" for path in modules + minis))
        self.assertTrue(all("\\" not in path.as_posix() for path in modules + minis))

    def test_list_modules_creates_missing_directory_and_sorts_by_name(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vf-modules-") as tmp:
            folder = Path(tmp) / "modules"
            with patch("modules.MODULES", folder):
                found = list_modules()
            self.assertTrue(folder.is_dir())
            self.assertEqual(found, [])
            _write(folder / "b.yaml", "id: B\n")
            _write(folder / "A.yaml", "id: A\n")
            # Case-insensitive volumes treat A.yaml and a.yaml as one file.
            case_sensitive = not (folder / "a.yaml").exists()
            expected = ["A.yaml", "b.yaml"]
            if case_sensitive:
                _write(folder / "a.yaml", "id: a\n")
                expected = ["A.yaml", "a.yaml", "b.yaml"]
            _write(folder / "skip.yml", "id: YML\n")
            with patch("modules.MODULES", folder):
                found = list_modules()
            self.assertEqual([path.name for path in found], expected)
            self.assertEqual(found, sorted(found, key=lambda path: (path.name, path.as_posix())))

    def test_load_module_reads_mapping_and_records_path(self) -> None:
        data = load_module(GAME_M01)
        self.assertEqual(data["id"], "GAME-M01")
        self.assertEqual(data["kind"], "module")
        self.assertEqual(data["_path"], GAME_M01)
        self.assertEqual(data["lessons"][0], GAME_IN)
        mini = load_module(STAT_M01)
        self.assertEqual(mini["id"], "STAT-M01")
        self.assertEqual(mini["kind"], "minicourse")
        self.assertGreaterEqual(len(mini["lessons"]), 2)

    def test_load_module_accepts_utf8_bom(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vf-mod-bom-") as tmp:
            path = Path(tmp) / "BOM-M01.yaml"
            path.write_bytes(b"\xef\xbb\xbf" + _module_yaml("BOM-M01").encode("utf-8"))
            data = load_module(path)
            self.assertEqual(data["id"], "BOM-M01")
            self.assertEqual(data["_path"], path)

    def test_missing_and_malformed_yaml(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vf-mod-bad-") as tmp:
            missing = Path(tmp) / "gone.yaml"
            with self.assertRaises(FileNotFoundError):
                load_module(missing)
            empty = _write(Path(tmp) / "empty.yaml", "")
            with self.assertRaises(ValueError):
                load_module(empty)
            listed = _write(Path(tmp) / "list.yaml", "- just\n- a list\n")
            with self.assertRaises(ValueError):
                load_module(listed)
            broken = Path(tmp) / "broken.yaml"
            broken.write_text("id: [\n", encoding="utf-8")
            with self.assertRaises(yaml.YAMLError):
                load_module(broken)
            self.assertFalse(is_module(broken))
            self.assertFalse(is_minicourse(broken))
            self.assertFalse(is_module(missing))
            self.assertFalse(is_minicourse(missing))


class KindAndIdResolutionTests(unittest.TestCase):
    def test_live_paths_classify_as_module_or_minicourse(self) -> None:
        self.assertTrue(is_module(GAME_M01))
        self.assertFalse(is_minicourse(GAME_M01))
        self.assertTrue(is_minicourse(STAT_M01))
        self.assertFalse(is_module(STAT_M01))
        lesson = lesson_path(GAME_IN)
        self.assertIsNotNone(lesson)
        assert lesson is not None
        self.assertFalse(is_module(lesson))
        self.assertFalse(is_minicourse(lesson))

    def test_kind_flags_and_lessons_list_classify_mappings(self) -> None:
        self.assertTrue(is_module({"kind": "module", "id": "X"}))
        self.assertTrue(is_module({"lessons": ["A", "B"]}))
        self.assertFalse(is_module({"kind": "minicourse", "lessons": ["A", "B"]}))
        self.assertFalse(is_module({"id": "LESSON", "beats": []}))
        self.assertTrue(is_minicourse({"kind": "minicourse"}))
        self.assertFalse(is_minicourse({"kind": "module", "lessons": ["A"]}))
        self.assertFalse(is_minicourse(["not", "a", "mapping"]))

    def test_folder_name_overrides_yaml_kind_for_collections(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vf-mod-kind-") as tmp:
            mini = _write(Path(tmp) / "minicourses" / "LOOKS-MOD.yaml", _module_yaml("LOOKS-MOD"))
            module = _write(
                Path(tmp) / "modules" / "LOOKS-MINI.yaml",
                _module_yaml("LOOKS-MINI", kind="minicourse"),
            )
            self.assertTrue(is_minicourse(mini))
            self.assertFalse(is_module(mini))
            self.assertTrue(is_module(module))
            self.assertFalse(is_minicourse(module))

    def test_lesson_id_normalization_and_area(self) -> None:
        found = lesson_path(GAME_IN)
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(lesson_path(f"{GAME_IN}.yaml"), found)
        self.assertEqual(lesson_path(f"{GAME_IN}.yml"), found)
        self.assertEqual(lesson_path(str(found)), found)
        self.assertEqual(area_for_id(GAME_IN), "GAME")
        self.assertEqual(area_for_id(f"{GAME_IN}.yaml"), "GAME")
        self.assertIsNone(lesson_path("NO-SUCH-LESSON-ID"))
        self.assertTrue(is_module_id("GAME-M01"))
        self.assertTrue(is_module_id("GAME-M01.yaml"))
        self.assertFalse(is_module_id("STAT-M01"))
        self.assertFalse(is_module_id(GAME_IN))

    def test_output_paths_separate_lessons_and_modules(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vf-mod-out-") as tmp:
            root = Path(tmp)
            lesson_dir = out_dir(GAME_IN, module=False, root=root)
            module_dir = out_dir("GAME-M01", module=True, root=root)
            auto_module = out_dir("GAME-M01.yaml", root=root)
            self.assertEqual(lesson_dir, root / "lessons" / GAME_IN)
            self.assertEqual(module_dir, root / "modules" / "GAME-M01")
            self.assertEqual(auto_module, module_dir)
            self.assertEqual(lesson_dir.as_posix(), (root / "lessons" / GAME_IN).as_posix())
            self.assertNotIn("\\", lesson_dir.as_posix())
            self.assertNotIn("\\", module_dir.as_posix())


class ModuleErrorAndOrderTests(unittest.TestCase):
    def test_live_game_module_has_no_fatal_errors(self) -> None:
        errors = module_errors(load_module(GAME_M01))
        fatal = [item for item in errors if "Stacked target" not in item]
        self.assertEqual(fatal, [], fatal)

    def test_missing_fields_short_lists_duplicates_and_unknown_lessons(self) -> None:
        errors = module_errors({"lessons": [GAME_IN]})
        joined = "\n".join(errors)
        self.assertIn("Missing field: id", joined)
        self.assertIn("Missing field: title_en", joined)
        self.assertIn("at least two lessons", joined)
        dup = module_errors({
            "id": "TMP-M01",
            "title_en": "Dup",
            "lessons": [GAME_IN, GAME_IN],
        })
        self.assertTrue(any("Duplicate lesson" in item for item in dup), dup)
        missing = module_errors({
            "id": "TMP-M01",
            "title_en": "Missing",
            "lessons": [GAME_IN, "NO-SUCH-LESSON-ID"],
        })
        self.assertTrue(any("Lesson not found: NO-SUCH-LESSON-ID.yaml" in item for item in missing), missing)

    def test_lessons_must_be_a_list_and_ids_must_be_hashable(self) -> None:
        as_text = module_errors({
            "id": "TMP-M01",
            "title_en": "Text",
            "lessons": "AB",
        })
        self.assertTrue(any("lessons must be a list" in item for item in as_text), as_text)
        self.assertFalse(any("Lesson not found: A.yaml" in item for item in as_text), as_text)
        nested = module_errors({
            "id": "TMP-M01",
            "title_en": "Nested",
            "lessons": [GAME_IN, ["GAME-M01-GI"]],
        })
        self.assertTrue(any("Invalid lesson id" in item for item in nested), nested)

    def test_lesson_order_is_preserved(self) -> None:
        data = load_module(GAME_M01)
        self.assertEqual(
            data["lessons"],
            ["GAME-M01-IN", "GAME-M01-GI", "GAME-M01-PL", "GAME-M01-ST", "GAME-M01-PO", "GAME-M01-OUT"],
        )
        mini = load_module(STAT_M01)
        self.assertEqual(mini["lessons"][0], "STAT-M01-T01-INTRO")
        self.assertEqual(mini["lessons"][-1], "STAT-M01-T15-RECAP")
        self.assertEqual(mini["lessons"], list(mini["lessons"]))


class StampAndSrtHelperTests(unittest.TestCase):
    def test_preview_stamp_helpers_round_trip_and_reject_corrupt_marks(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vf-mod-stamp-") as tmp:
            dest = Path(tmp) / "GAME-M01_en.mp4"
            dest.write_bytes(b"clip")
            write_mark(dest, "join-key")
            self.assertTrue(stamp_ok(dest, "join-key"))
            self.assertFalse(stamp_ok(dest, "other"))
            mark = dest.with_name(dest.name + ".stamp")
            mark.write_bytes(b"\xff\xfe not-a-stamp")
            self.assertEqual(read_stamp_text(mark), "")
            self.assertFalse(stamp_ok(dest, "join-key"))
            folder = Path(tmp) / "preview"
            write_folder_stamp(folder, "folder-key")
            self.assertTrue(folder_stamp_ok(folder, "folder-key"))
            atomic_write_text(folder / ".stamp", "changed\n")
            self.assertFalse(folder_stamp_ok(folder, "folder-key"))
            leftovers = list(Path(tmp).rglob("*.tmp"))
            self.assertEqual(leftovers, [])

    def test_preview_payload_digest_is_stable_across_key_order(self) -> None:
        first = {
            "kind": "preview-pdf",
            "lid": "GAME-M01",
            "members": [GAME_IN, GAME_GI],
            "force": False,
        }
        second = {
            "force": False,
            "members": [GAME_IN, GAME_GI],
            "lid": "GAME-M01",
            "kind": "preview-pdf",
        }
        self.assertEqual(sha256_obj(first), sha256_obj(second))
        mutated = dict(first)
        mutated["force"] = True
        self.assertNotEqual(sha256_obj(first), sha256_obj(mutated))

    def test_srt_shift_carries_rounded_milliseconds(self) -> None:
        self.assertEqual(_add("00:00:01,999", 0.0006), "00:00:02,000")
        self.assertEqual(_add("00:00:59,999", 0.0006), "00:01:00,000")
        self.assertEqual(_add("00:59:59,999", 0.0006), "01:00:00,000")
        self.assertEqual(_add("00:00:01,000", -2), "00:00:00,000")
        self.assertEqual(_add("00:00:01.250", 0.5), "00:00:01,750")

    def test_shift_srt_renumbers_and_concat_writes_lf(self) -> None:
        body, nxt = _shift_srt(
            "1\n00:00:00,000 --> 00:00:01,000\nHello\n\n2\n00:00:01,000 --> 00:00:02,000\nNext\n",
            1.5,
            3,
        )
        self.assertEqual(nxt, 5)
        self.assertIn("3\n00:00:01,500 --> 00:00:02,500\nHello", body)
        self.assertIn("4\n00:00:02,500 --> 00:00:03,500\nNext", body)
        with tempfile.TemporaryDirectory(prefix="vf-mod-srt-") as tmp:
            first = Path(tmp) / "a.srt"
            second = Path(tmp) / "b.srt"
            # Bytes keep the CRLF fixture intact on Windows text-mode writes.
            first.write_bytes(b"1\r\n00:00:00,000 --> 00:00:01,000\r\nOne\r\n")
            second.write_bytes(b"1\n00:00:00,000 --> 00:00:01,250\nTwo\n")
            dest = Path(tmp) / "out" / "en.srt"
            written = _concat_srts([(first, 1.0), (second, 1.25)], dest)
            self.assertEqual(written, dest)
            text = dest.read_text(encoding="utf-8")
            self.assertNotIn("\r", text)
            self.assertTrue(text.endswith("\n"))
            self.assertIn("1\n00:00:00,000 --> 00:00:01,000\nOne", text)
            self.assertIn("2\n00:00:01,000 --> 00:00:02,250\nTwo", text)
            missing = _concat_srts([(Path(tmp) / "nope.srt", 1.0)], Path(tmp) / "empty.srt")
            self.assertIsNone(missing)


class BuildForwardingTests(unittest.TestCase):
    def test_minicourse_forwards_language_track_and_force(self) -> None:
        calls: list[dict] = []

        def fake_build(child, out_root, **kwargs):
            calls.append({"child": Path(child).name, "out_root": Path(out_root), **kwargs})
            dest = Path(out_root) / "lessons" / Path(child).stem / "cells" / f"{Path(child).stem}_zh.mp4"
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"clip")
            return [dest]

        with tempfile.TemporaryDirectory(prefix="vf-mini-build-") as tmp:
            course = _write(
                Path(tmp) / "minicourses" / "TMP-MINI.yaml",
                _module_yaml("TMP-MINI", kind="minicourse", title="Mini"),
            )
            out_root = Path(tmp) / "out"
            with patch("build.build", side_effect=fake_build):
                videos, log = _capture(
                    build_minicourse,
                    course,
                    out_root,
                    label_lang="zh",
                    wanted_cells=["zh+en"],
                    force=True,
                    slides_only=True,
                    tts=False,
                )
            self.assertEqual(len(videos), 2)
            self.assertEqual([row["child"] for row in calls], [f"{GAME_IN}.yaml", f"{GAME_GI}.yaml"])
            for row in calls:
                self.assertEqual(row["label_lang"], "zh")
                self.assertEqual(row["wanted_cells"], ["zh+en"])
                self.assertTrue(row["force"])
                self.assertTrue(row["slides_only"])
            self.assertIn("mini-course: TMP-MINI", log)
            self.assertIn("not joined", log)

    def test_minicourse_rejects_non_list_lessons_and_duplicates(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vf-mini-bad-") as tmp:
            bad = _write(
                Path(tmp) / "BAD.yaml",
                "id: BAD\nkind: minicourse\nlessons: AB\n",
            )
            with self.assertRaises(ValueError):
                _capture(build_minicourse, bad, Path(tmp) / "out")
            dup = _write(
                Path(tmp) / "DUP.yaml",
                _module_yaml("DUP", [GAME_IN, GAME_IN], kind="minicourse"),
            )
            with self.assertRaises(ValueError):
                _capture(build_minicourse, dup, Path(tmp) / "out")

    def test_module_slides_only_forwards_filters_and_force_to_preview_pdfs(self) -> None:
        calls: list[dict] = []
        pdf_calls: list[tuple] = []

        def fake_build(child, out_root, **kwargs):
            calls.append({"child": Path(child).stem, **kwargs})
            folder = Path(out_root) / "lessons" / Path(child).stem / "slides" / "en"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "01_hook.png").write_bytes(b"png")
            return []

        def fake_pdfs(lid, out_root, kind, force=False):
            pdf_calls.append((lid, Path(out_root), kind, force))
            return []

        with tempfile.TemporaryDirectory(prefix="vf-mod-build-") as tmp:
            out_root = Path(tmp) / "out"
            with (
                patch("modules.export_module_quiz", return_value=[]),
                patch("build.build", side_effect=fake_build),
                patch("pdfexport.export_preview_pdfs", side_effect=fake_pdfs),
            ):
                videos, log = _capture(
                    build_module,
                    GAME_M01,
                    out_root,
                    label_lang="zh_hk",
                    wanted_cells=["hk"],
                    force=True,
                    slides_only=True,
                    tts=False,
                )
            self.assertEqual(videos, [])
            self.assertEqual([row["child"] for row in calls], load_module(GAME_M01)["lessons"])
            for row in calls:
                self.assertEqual(row["label_lang"], "zh_hk")
                self.assertEqual(row["wanted_cells"], ["hk"])
                self.assertTrue(row["force"])
                self.assertTrue(row["slides_only"])
            self.assertEqual(pdf_calls, [("GAME-M01", out_root, ("slides",), True)])
            self.assertIn("skip module mux", log)

    def test_module_caption_preview_asks_for_caption_pdfs(self) -> None:
        pdf_calls: list[tuple] = []

        def fake_build(child, out_root, **kwargs):
            folder = Path(out_root) / "lessons" / Path(child).stem / "preview" / "en"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "01_hook.png").write_bytes(b"png")
            return []

        def fake_pdfs(lid, out_root, kind, force=False):
            pdf_calls.append((lid, kind, force))
            return []

        with tempfile.TemporaryDirectory(prefix="vf-mod-preview-") as tmp:
            with (
                patch("modules.export_module_quiz", return_value=[]),
                patch("build.build", side_effect=fake_build),
                patch("pdfexport.export_preview_pdfs", side_effect=fake_pdfs),
            ):
                videos, log = _capture(
                    build_module,
                    GAME_M01,
                    Path(tmp) / "out",
                    caption_preview=True,
                    force=False,
                    tts=False,
                )
            self.assertEqual(videos, [])
            self.assertEqual(pdf_calls, [("GAME-M01", ("captions",), False)])
            self.assertIn("caption-preview", log)

    def test_invalid_module_does_not_start_member_builds(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vf-mod-invalid-") as tmp:
            path = _write(
                Path(tmp) / "modules" / "BAD-M01.yaml",
                "id: BAD-M01\ntitle_en: Bad\nlessons:\n- NO-SUCH-LESSON-ID\n- GAME-M01-IN\n",
            )
            with patch("build.build") as build_mock:
                with self.assertRaises(ValueError):
                    _capture(build_module, path, Path(tmp) / "out")
            build_mock.assert_not_called()

    def test_shift_and_concat_srt_preserve_cue_one_with_utf8_bom(self) -> None:
        raw = "\ufeff1\n00:00:00,000 --> 00:00:01,000\nBOM cue\n"
        body, nxt = _shift_srt(raw, 0.5, 1)
        self.assertEqual(nxt, 2)
        self.assertIn("1\n00:00:00,500 --> 00:00:01,500\nBOM cue", body)
        with tempfile.TemporaryDirectory(prefix="vf-mod-bom-") as tmp:
            src = Path(tmp) / "bom.srt"
            src.write_bytes(raw.encode("utf-8"))
            dest = Path(tmp) / "out.srt"
            _concat_srts([(src, 1.0)], dest)
            self.assertIn("1\n00:00:00,000 --> 00:00:01,000\nBOM cue", dest.read_text(encoding="utf-8"))

    def test_module_pack_nocap_joins_twins_and_sets_shared_slide_label(self) -> None:
        import csv
        import build_report

        child_calls: list[dict] = []
        srt_calls: list[Path] = []
        video_calls: list[tuple] = []

        def fake_build(child, out_root, **kwargs):
            lid = Path(child).stem
            child_calls.append({"lid": lid, **kwargs})
            cell_dir = Path(out_root) / "lessons" / lid / "cells"
            cell_dir.mkdir(parents=True, exist_ok=True)
            cap = cell_dir / f"{lid}_zh.mp4"
            nocap = cell_dir / f"{lid}_zh_nocap.mp4"
            cap.write_bytes(b"cap")
            nocap.write_bytes(b"nocap")
            return [cap, nocap]

        class FakeReport:
            def run(self, child, fn, *args, **kwargs):
                return fn(child, *args, **kwargs)

            def video(self, name, dest, duration, reused=False):
                video_calls.append((name, Path(dest).name, reused))

            def phase(self, name, elapsed):
                pass

        with tempfile.TemporaryDirectory(prefix="vf-mod-nocap-") as tmp:
            out_root = Path(tmp) / "out"
            with (
                patch("modules.export_module_quiz", return_value=[]),
                patch("build.build", side_effect=fake_build),
                patch("modules.concat_clips", side_effect=lambda clips, dest: Path(dest).write_bytes(b"joined")),
                patch("modules.video_ok", return_value=True),
                patch("modules.probe_duration", return_value=2.0),
                patch("modules._concat_srts", side_effect=lambda parts, dest: srt_calls.append(Path(dest))),
                patch("pack.speed_copy", side_effect=lambda src, dest, speed: Path(dest).write_bytes(Path(src).read_bytes())),
                patch("pack.format_for_video", return_value="16:9"),
                patch("pack.probe_duration", return_value=2.0),
            ):
                videos, _log = _capture(
                    build_module,
                    GAME_M01,
                    out_root,
                    label_lang="zh_hk",
                    wanted_cells=["zh"],
                    match_titles=False,
                    experiment_pack=True,
                    pack_speeds=[1.0],
                    pack_nocap=True,
                    tts=False,
                    report=FakeReport(),
                )
            self.assertTrue(all(call["nocap_cells"] for call in child_calls))
            self.assertTrue(all(not call["experiment_pack"] for call in child_calls))
            self.assertEqual([p.name for p in srt_calls], ["zh.srt"])
            self.assertTrue(any(name == "zh_nocap" for name, _f, _r in video_calls))
            self.assertTrue(all(reused is False for _n, _f, reused in video_calls if _n.endswith("_nocap") or _n == "zh"))
            csv_path = out_root / "modules" / "GAME-M01" / "pack" / "treatments.csv"
            with csv_path.open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            modes = {row["caption_mode"] for row in rows}
            self.assertEqual(modes, {"burned", "none"})
            self.assertTrue(all(row["slides"] == "zhhk" for row in rows), rows)
            self.assertTrue(any(p.name.endswith("cap-off__1p00x.mp4") for p in videos))
        del build_report

    def test_build_and_contact_sheet_accept_labels_zh_hk(self) -> None:
        import build
        import contact_sheet

        with patch.object(sys, "argv", ["build.py", "--labels", "zh_hk", "--bundle", "GAME"]), patch(
            "bundle.write_course_zip", return_value=Path("fake.zip")
        ):
            _capture(build.main)
        with patch.object(sys, "argv", ["contact_sheet.py", "--labels", "zh_hk", "nonexistent.yaml"]):
            with self.assertRaises(FileNotFoundError):
                _capture(contact_sheet.main)


if __name__ == "__main__":
    unittest.main()
