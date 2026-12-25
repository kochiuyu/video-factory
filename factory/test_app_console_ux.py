"""Console UX: single-language lessons, staged overlay narration, deck-slide caption preview, import errors, favicon."""

from __future__ import annotations

import http.client
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app
import catalog
from slides.staging import list_slide_pngs
from test_import_deck import make_pdf


def _deck_yaml(languages: str | None) -> str:
    head = "id: UX-DECK\n"
    if languages is not None:
        head += f"languages: [{languages}]\n"
    return head + (
        "title_en: UX Deck\n"
        "beats:\n"
        "- id: slide-01\n"
        "  visual: deck_slide\n"
        "  seconds: 8\n"
        "  image: slides/slide-001.png\n"
        "  en: Welcome to the deck.\n"
        "- id: slide-02\n"
        "  visual: deck_slide\n"
        "  seconds: 8\n"
        "  image: slides/slide-002.png\n"
        "  en: Here is the main point.\n"
    )


class ConsoleUxBase(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory(prefix="vf-console-ux-")
        self.root = Path(self._temp.name)
        self.lessons = self.root / "lessons"
        self.lessons.mkdir()
        self.out = self.root / "out"
        self._patches = [
            patch.object(app, "LESSONS", self.lessons),
            patch.object(catalog, "LESSONS", self.lessons),
            patch.dict("os.environ", {"VF_OUT": str(self.out)}),
        ]
        for item in self._patches:
            item.start()
        app.invalidate_list_cache()

    def tearDown(self) -> None:
        for item in reversed(self._patches):
            item.stop()
        app.invalidate_list_cache()
        self._temp.cleanup()

    def deck(self, languages: str | None = "en", name: str = "UX-DECK") -> Path:
        folder = self.lessons / name
        (folder / "slides").mkdir(parents=True)
        pdf = self.root / "src.pdf"
        make_pdf(pdf, 2)
        # Render two slide pictures from a tiny PDF through Pillow if possible;
        # otherwise write plain PNGs.
        from PIL import Image

        for i in (1, 2):
            img = Image.new("RGB", (640, 360), "white")
            img.save(folder / "slides" / f"slide-00{i}.png")
            img.close()
        text = _deck_yaml(languages).replace("UX-DECK", name)
        if languages is None:
            text += "  zh: 欢迎。\n"
        path = folder / f"{name}.yaml"
        path.write_text(text, encoding="utf-8")
        return path


class SingleLanguageLessons(ConsoleUxBase):
    def test_catalog_row_reports_declared_languages(self) -> None:
        self.deck("en")
        self.deck(None, "UX-LEGACY")
        rows = {row["id"]: row for row in app.list_lessons()}
        self.assertEqual(rows["UX-DECK"]["declared"], ["en"])
        self.assertIsNone(rows["UX-LEGACY"]["declared"])

    def test_check_ignores_languages_the_lesson_excludes(self) -> None:
        self.deck("en")
        data = app.lesson_inspect("UX-DECK.yaml")
        self.assertTrue(data["ok"], data)
        self.assertEqual(data["declared"], ["en"])
        lang_gaps = [g for g in data["gaps"] if app._gap_language(g)]
        self.assertEqual(lang_gaps, [], data["gaps"])
        self.assertTrue(data["optional_gaps"])
        self.assertTrue(all("(简)" in g or "(繁)" in g for g in data["optional_gaps"]), data["optional_gaps"])

    def test_check_keeps_legacy_language_gaps(self) -> None:
        self.deck(None, "UX-LEGACY")
        data = app.lesson_inspect("UX-LEGACY.yaml")
        self.assertIsNone(data["declared"])
        self.assertTrue(any("(繁)" in g for g in data["gaps"]), data["gaps"])

    def test_covers_follow_declared_languages(self) -> None:
        self.deck("en")
        result = app.make_covers("UX-DECK.yaml")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["count"], 1)
        names = sorted(p.name for p in (self.out / "lessons" / "UX-DECK" / "covers").glob("*.png"))
        self.assertEqual(names, ["UX-DECK_en.png"])

    def test_covers_for_two_declared_languages(self) -> None:
        self.deck("en, zh")
        result = app.make_covers("UX-DECK.yaml")
        self.assertEqual(result["count"], 4, result)

    def test_cover_grid_filter(self) -> None:
        self.assertTrue(app._cover_within("en", ["en"]))
        self.assertFalse(app._cover_within("en+hk", ["en"]))
        self.assertFalse(app._cover_within("hk", ["en", "zh"]))
        self.assertTrue(app._cover_within("zh+en", ["en", "zh"]))


class DeckSlideListing(unittest.TestCase):
    def test_base_slides_named_slide_are_listed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("01_slide-01.png", "02_slide-02.png", "02_slide-02_s1.png", "02_slide-02_s2_c1.png", "03_hook_c2.png"):
                (folder / name).write_bytes(b"x")
            self.assertEqual(
                [p.name for p in list_slide_pngs(folder)],
                ["01_slide-01.png", "02_slide-02.png"],
            )


class FailureSummary(unittest.TestCase):
    def test_failed_line_reason_and_next_step(self) -> None:
        log = (
            "output root: /tmp/x\n"
            "FAILED DECK.yaml: Cut 'zh_cn' requires a narration track this lesson does not have.\n"
            "1 lesson build(s) failed: DECK.yaml\n\n(exit 1)"
        )
        text = app.failure_summary(log)
        self.assertIn("requires a narration track", text)
        self.assertIn("Untick", text)
        self.assertNotIn("(exit 1)", text)

    def test_no_slides_reason(self) -> None:
        text = app.failure_summary("slides: reuse x (0 png)\nFAILED D.yaml: No slides were rendered.\n(exit 1)")
        self.assertTrue(text.startswith("No slides were rendered."), text)

    def test_exit_code_only_falls_back(self) -> None:
        text = app.failure_summary("(exit 1)")
        self.assertNotEqual(text.strip(), "(exit 1)")


class ImportErrorsArePlain(ConsoleUxBase):
    def test_broken_pdf_error_has_no_temp_path_or_library_names(self) -> None:
        status, payload = app.deck_import_request({}, {"deck": [("broken.pdf", b"%PDF-1.4 garbage")]})
        self.assertEqual(status, 400, payload)
        error = payload["error"]
        self.assertIn("PDF could not be opened", error)
        for bad in ("vf-console-deck-", "/tmp", "PyMuPDF", "pdfium", "PDFium"):
            self.assertNotIn(bad, error)
        self.assertFalse((self.lessons / "BROKEN").exists())

    def test_broken_pptx_error_is_plain(self) -> None:
        status, payload = app.deck_import_request({}, {"deck": [("broken.pptx", b"not a zip")]})
        self.assertEqual(status, 400, payload)
        self.assertIn("PowerPoint", payload["error"])
        self.assertNotIn("vf-console-deck-", payload["error"])

    def test_windows_temp_path_with_spaces_is_stripped(self) -> None:
        text = app._plain_deck_text(r"Could not open C:\Users\Jane Doe\AppData\Local\Temp\vf-console-deck-x\deck\a.pdf")
        self.assertEqual(text, "Could not open a.pdf")

    def test_library_names_are_replaced(self) -> None:
        text = app.plain_deck_error("Slide export failed in pypdfium2 for deck", ".tex")
        self.assertNotIn("pypdfium2", text)
        self.assertIn("the PDF reader", text)

    def test_missing_sty_is_not_reported_as_missing_latex(self) -> None:
        text = app.plain_deck_error("LaTeX compilation failed: pdflatex exited with status 1\n! LaTeX Error: File `foo.sty' not found.", ".tex")
        self.assertIn("did not compile", text)
        self.assertNotIn("not installed", text)

    def test_plain_text_strips_paths(self) -> None:
        text = app._plain_deck_text("Could not read /tmp/vf-console-deck-abc/deck/x.pdf: bad")
        self.assertNotIn("vf-console-deck", text)
        self.assertNotIn("/tmp", text)


class FaviconAndPage(ConsoleUxBase):
    def test_favicon_and_console_markup(self) -> None:
        from http.server import ThreadingHTTPServer

        server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
            conn.request("GET", "/favicon.ico")
            res = conn.getresponse()
            body = res.read()
            conn.close()
            self.assertEqual(res.status, 200)
            self.assertEqual(res.getheader("Content-Type"), "image/svg+xml")
            self.assertIn(b"<svg", body)

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
            conn.request("GET", "/")
            page = conn.getresponse().read().decode("utf-8")
            conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)
        self.assertIn('rel="icon"', page)
        self.assertIn(".deck-field[hidden]", page)
        self.assertIn('id="deck-preview"', page.replace("'", '"')) if 'id="deck-preview"' in page else self.assertIn("deck-preview", page)
        self.assertIn('id="catalogtoggle"', page)
        self.assertIn(".drop {\n    display:block;", page)


def _staged_yaml(stages: int, speech: bool = False) -> str:
    lines = [
        "id: UX-STAGED",
        "languages: [en]",
        "title_en: UX Staged",
        "beats:",
        "- id: slide-01",
        "  visual: deck_slide",
        "  seconds: 8",
        "  image: slides/slide-001.png",
        '  en: ""',
        "- id: slide-02",
        "  visual: deck_slide",
        "  seconds: 8",
    ]
    for i in range(1, stages + 1):
        lines.append(f"  s{i}_image: slides/slide-{i + 1:03d}.png")
    lines.append('  en: ""')
    if speech:
        for i in range(1, stages + 1):
            lines.append(f"  s{i}_en: Stage {i} from the notes.")
    return "\n".join(lines) + "\n"


class StagedOverlayNarration(ConsoleUxBase):
    def write_staged(self, stages: int, speech: bool = False) -> Path:
        folder = self.lessons / "UX-STAGED"
        (folder / "slides").mkdir(parents=True)
        path = folder / "UX-STAGED.yaml"
        path.write_text(_staged_yaml(stages, speech), encoding="utf-8")
        return path

    def test_empty_overlay_stages_are_offered_for_editing(self) -> None:
        self.write_staged(6)
        data = app.lesson_inspect("UX-STAGED.yaml")
        self.assertTrue(data["ok"], data)
        beats = {b["id"]: b for b in data["beats"]}
        self.assertNotIn("stages", beats["slide-01"])
        staged = beats["slide-02"]
        self.assertEqual(staged["stages"], ["s1", "s2", "s3", "s4", "s5", "s6"])
        for stem in staged["stages"]:
            self.assertEqual(staged[stem], {"en": "", "zh": "", "zh_hk": ""})

    def test_author_card_renders_every_stage_and_hides_combined_speech(self) -> None:
        page = app.HTML
        self.assertIn("stageKeys", page)
        self.assertIn("stagedSpeech ? '' : trioBlock('speech'", page)
        self.assertIn("s8: ['Speech", page)

    def _save(self, payload: dict) -> dict:
        from http.server import ThreadingHTTPServer

        server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=30)
            conn.request(
                "POST",
                "/api/lesson/save",
                body=json.dumps(payload),
                headers={"Content-Type": "application/json"},
            )
            res = conn.getresponse()
            data = json.loads(res.read().decode("utf-8"))
            conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)
        return data

    def test_save_persists_stage_speech_through_s8(self) -> None:
        import yaml

        path = self.write_staged(8)
        fields = {
            f"s{i}": {"en": f"English stage {i}.", "zh": f"普通话第{i}段。", "zh_hk": f"廣東話第{i}段。"}
            for i in range(1, 9)
        }
        result = self._save({
            "file": "UX-STAGED.yaml",
            "beats": [
                {
                    "id": "slide-01",
                    "visual": "deck_slide",
                    "seconds": "8",
                    "title": {"en": "", "zh": "", "zh_hk": ""},
                    "script": {"en": "Welcome.", "zh": "", "zh_hk": ""},
                    "fields": {},
                },
                {
                    "id": "slide-02",
                    "visual": "deck_slide",
                    "seconds": "8",
                    "title": {"en": "", "zh": "", "zh_hk": ""},
                    "script": {"en": "", "zh": "", "zh_hk": ""},
                    "fields": fields,
                },
            ],
        })
        self.assertTrue(result["ok"], result)
        saved = yaml.safe_load(path.read_text(encoding="utf-8"))
        beats = {b["id"]: b for b in saved["beats"]}
        self.assertEqual(beats["slide-01"]["en"], "Welcome.")
        self.assertEqual(beats["slide-01"]["image"], "slides/slide-001.png")
        staged = beats["slide-02"]
        for i in range(1, 9):
            self.assertEqual(staged[f"s{i}_en"], f"English stage {i}.")
            self.assertEqual(staged.get(f"s{i}_zh") or staged.get(f"s{i}_zh_cn"), f"普通话第{i}段。")
            self.assertEqual(staged[f"s{i}_zh_hk"], f"廣東話第{i}段。")
            self.assertEqual(staged[f"s{i}_image"], f"slides/slide-{i + 1:03d}.png")
        for key in ("en", "zh", "zh_cn", "zh_hk"):
            self.assertNotIn(key, staged)

    def test_author_keeps_deck_slide_visual_and_saved_message(self) -> None:
        page = app.HTML
        self.assertIn("VISUALS.includes(vis) ? VISUALS : [vis].concat(VISUALS)", page)
        self.assertIn("redrawn.textContent = savedText", page)
        self.assertIn("fields.sort((a, b) => stageNo(a) - stageNo(b))", page)

    def test_save_without_typing_keeps_empty_stages_editable(self) -> None:
        import yaml

        path = self.write_staged(3)
        result = self._save({
            "file": "UX-STAGED.yaml",
            "beats": [
                {
                    "id": "slide-02",
                    "visual": "deck_slide",
                    "seconds": "8",
                    "title": {"en": "", "zh": "", "zh_hk": ""},
                    "script": {},
                    "fields": {f"s{i}": {"en": "", "zh": "", "zh_hk": ""} for i in range(1, 4)},
                },
            ],
        })
        self.assertTrue(result["ok"], result)
        saved = yaml.safe_load(path.read_text(encoding="utf-8"))
        staged = next(b for b in saved["beats"] if b["id"] == "slide-02")
        self.assertEqual([staged[f"s{i}_image"] for i in range(1, 4)], [f"slides/slide-{i + 1:03d}.png" for i in range(1, 4)])
        data = app.lesson_inspect("UX-STAGED.yaml")
        again = next(b for b in data["beats"] if b["id"] == "slide-02")
        self.assertEqual(again["stages"], ["s1", "s2", "s3"])


class AuthorExcelImportDirty(unittest.TestCase):
    def test_dirty_tracker_ignores_excel_file_picker(self) -> None:
        page = app.HTML
        self.assertIn("function authorControlIsEdit(target)", page)
        self.assertIn("target.id === 'xlsx-file' || target.type === 'file'", page)
        self.assertIn("box.oninput = box.onchange = markAuthorDirty;", page)
        self.assertIn('id="xlsx-file"', page)
        self.assertIn("if (authorDirty && !confirm(\"Discard unsaved edits?\")) return;", page)

    def test_import_asks_before_overwrite_and_reloads_clean(self) -> None:
        page = app.HTML
        self.assertIn("if (authorDirty && !confirm(\"Discard unsaved edits?\"))", page)
        self.assertRegex(page, r"authorDirty = false;\s+selectLesson\(file\);")

    def test_author_edit_helper_treats_fields_as_edits(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node is required to evaluate the Author dirty helper")
        page = app.HTML
        start = page.index("function authorControlIsEdit(target)")
        end = page.index("function setupEditor(data)")
        helper = page[start:end]
        script = helper + """
const file = {nodeType:1, id:'xlsx-file', type:'file', tagName:'INPUT'};
const otherFile = {nodeType:1, id:'other', type:'file', tagName:'INPUT'};
const textarea = {nodeType:1, id:'', type:'textarea', tagName:'TEXTAREA'};
const title = {nodeType:1, id:'ed-duration', type:'number', tagName:'INPUT'};
const visual = {nodeType:1, id:'', type:'select-one', tagName:'SELECT'};
const button = {nodeType:1, id:'ul-xlsx', type:'button', tagName:'BUTTON'};
if (authorControlIsEdit(file) || authorControlIsEdit(otherFile) || authorControlIsEdit(button)) {
  throw new Error('non-edit Author controls must not mark dirty');
}
if (!authorControlIsEdit(textarea) || !authorControlIsEdit(title) || !authorControlIsEdit(visual)) {
  throw new Error('Author fields must still mark dirty');
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "author-dirty.js"
            path.write_text(script, encoding="utf-8")
            ran = subprocess.run([node, str(path)], check=False, capture_output=True, text=True)
        self.assertEqual(ran.returncode, 0, ran.stderr or ran.stdout)


if __name__ == "__main__":
    unittest.main()
