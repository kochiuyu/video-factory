"""Console deck import: POST /api/deck-import and the Import deck panel."""

from __future__ import annotations

import http.client
import io
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app
import catalog
from test_import_deck import make_image, make_pdf, make_pptx


class ConsoleDeckImport(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory(prefix="vf-console-deck-test-")
        self.root = Path(self._temp.name)
        self.lessons = self.root / "lessons"
        self.lessons.mkdir()
        self.sources = self.root / "sources"
        self.sources.mkdir()
        self._patches = [
            patch.object(app, "LESSONS", self.lessons),
            patch.object(catalog, "LESSONS", self.lessons),
        ]
        for item in self._patches:
            item.start()
        app.invalidate_list_cache()

    def tearDown(self) -> None:
        for item in reversed(self._patches):
            item.stop()
        app.invalidate_list_cache()
        self._temp.cleanup()

    def pdf(self, name: str = "Lecture One.pdf", count: int = 3) -> tuple[str, bytes]:
        path = self.sources / name
        make_pdf(path, count)
        return name, path.read_bytes()

    def image(self, name: str, color: str = "white") -> tuple[str, bytes]:
        path = self.sources / name
        make_image(path, color=color)
        return name, path.read_bytes()

    def run_import(self, fields: dict[str, str], files: dict[str, list[tuple[str, bytes]]]):
        return app.deck_import_request(fields, files)

    def test_pdf_import_creates_lesson_folder_with_warnings(self) -> None:
        status, payload = self.run_import({"languages": "en"}, {"deck": [self.pdf()]})
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["id"], "LECTURE-ONE")
        self.assertEqual(payload["file"], "LECTURE-ONE.yaml")
        yaml_path = self.lessons / "LECTURE-ONE" / "LECTURE-ONE.yaml"
        self.assertTrue(yaml_path.is_file())
        self.assertTrue((yaml_path.parent / "slides" / "slide-001.png").is_file())
        lesson = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        self.assertEqual(lesson["languages"], ["en"])
        self.assertEqual(payload["beats"], 3)
        self.assertEqual(len(lesson["beats"]), 3)
        self.assertTrue(any("Missing narration" in w for w in payload["warnings"]), payload)
        self.assertIsNone(payload["xlsx"])
        names = [row.get("file") for row in app.list_lessons()]
        self.assertIn("LECTURE-ONE.yaml", names)

    def test_lesson_id_languages_and_xlsx(self) -> None:
        status, payload = self.run_import(
            {"lesson_id": "DECK-DEMO", "languages": "zh,en", "xlsx": "1"},
            {"deck": [self.pdf()]},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["id"], "DECK-DEMO")
        lesson = yaml.safe_load((self.lessons / "DECK-DEMO" / "DECK-DEMO.yaml").read_text(encoding="utf-8"))
        self.assertEqual(lesson["languages"], ["en", "zh"])
        self.assertTrue((self.lessons / "DECK-DEMO" / "DECK-DEMO.xlsx").is_file())
        self.assertTrue(str(payload["xlsx"]).endswith("DECK-DEMO.xlsx"))

    def test_pptx_with_slide_images_uses_speaker_notes(self) -> None:
        pptx = self.sources / "talk.pptx"
        make_pptx(pptx)
        slides = [self.image(f"Slide{i}.png", color) for i, color in enumerate(("red", "green", "blue"), start=1)]
        with patch("import_deck.convert_pptx") as convert:
            status, payload = self.run_import({}, {"deck": [("talk.pptx", pptx.read_bytes())], "slides": slides})
        self.assertEqual(status, 200, payload)
        convert.assert_not_called()
        lesson = yaml.safe_load((self.lessons / "TALK" / "TALK.yaml").read_text(encoding="utf-8"))
        self.assertEqual(lesson["beats"][0]["en"], "First slide.\nA second paragraph.")
        self.assertFalse(any("Missing narration" in w for w in payload["warnings"]), payload)

    def test_pptx_with_slide_zip(self) -> None:
        pptx = self.sources / "zipped.pptx"
        make_pptx(pptx)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for i in (1, 2, 3):
                name, data = self.image(f"Slide{i}.png")
                archive.writestr(f"exported/{name}", data)
            archive.writestr("__MACOSX/._Slide1.png", b"junk")
        status, payload = self.run_import(
            {}, {"deck": [("zipped.pptx", pptx.read_bytes())], "slides_zip": [("slides.zip", buffer.getvalue())]}
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["beats"], 3)

    def test_zip_slip_is_rejected(self) -> None:
        pptx = self.sources / "slip.pptx"
        make_pptx(pptx)
        for member in ("../slide-1.png", "/slide-1.png", "a/../../slide-1.png", "..\\slide-1.png"):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr(member, self.image("Slide1.png")[1])
            status, payload = self.run_import(
                {}, {"deck": [("slip.pptx", pptx.read_bytes())], "slides_zip": [("s.zip", buffer.getvalue())]}
            )
            self.assertEqual(status, 400, (member, payload))
            self.assertFalse(payload["ok"])
        self.assertEqual(list(self.lessons.iterdir()), [])
        self.assertFalse((self.root / "slide-1.png").exists())

    def test_rejected_extensions(self) -> None:
        for name in ("notes.docx", "deck.exe", "lesson.yaml", "noextension"):
            status, payload = self.run_import({}, {"deck": [(name, b"x")]})
            self.assertEqual(status, 400, (name, payload))
            self.assertIn("not a supported file type", payload["error"])
        status, payload = self.run_import({}, {"deck": [self.pdf()], "tex": [("notes.txt", b"x")]})
        self.assertEqual(status, 400, payload)
        status, payload = self.run_import({}, {})
        self.assertEqual(status, 400, payload)
        self.assertEqual(list(self.lessons.iterdir()), [])

    def test_path_traversal_and_absolute_names_are_rejected(self) -> None:
        _, data = self.pdf()
        bad = [
            "../evil.pdf",
            "..\\evil.pdf",
            "sub/evil.pdf",
            "sub\\evil.pdf",
            "/tmp/evil.pdf",
            "C:\\evil.pdf",
            "..",
        ]
        for name in bad:
            status, payload = self.run_import({}, {"deck": [(name, data)]})
            self.assertEqual(status, 400, (name, payload))
            self.assertIn("unsafe file name", payload["error"])
        for lesson_id in ("../OUT", "a/b", "a\\b", "/abs", "C:", "CON", ".."):
            status, payload = self.run_import({"lesson_id": lesson_id}, {"deck": [("ok.pdf", data)]})
            self.assertEqual(status, 400, (lesson_id, payload))
        self.assertEqual(list(self.lessons.iterdir()), [])
        self.assertFalse((self.root / "OUT").exists())

    def test_existing_lesson_conflict_does_not_overwrite(self) -> None:
        status, payload = self.run_import({"lesson_id": "KEEP-ME"}, {"deck": [self.pdf()]})
        self.assertEqual(status, 200, payload)
        yaml_path = self.lessons / "KEEP-ME" / "KEEP-ME.yaml"
        before = yaml_path.read_bytes()
        status, payload = self.run_import({"lesson_id": "keep-me"}, {"deck": [self.pdf(count=2)]})
        self.assertEqual(status, 409, payload)
        self.assertTrue(payload["conflict"])
        self.assertIn("already exists", payload["error"])
        self.assertEqual(yaml_path.read_bytes(), before)

        other = self.lessons / "STAT"
        other.mkdir()
        (other / "STAT-M01-T01.yaml").write_text("id: STAT-M01-T01\n", encoding="utf-8")
        status, payload = self.run_import({"lesson_id": "STAT-M01-T01"}, {"deck": [self.pdf()]})
        self.assertEqual(status, 409, payload)
        self.assertEqual((other / "STAT-M01-T01.yaml").read_text(encoding="utf-8"), "id: STAT-M01-T01\n")

        (self.lessons / "EMPTY-DIR").mkdir()
        status, payload = self.run_import({"lesson_id": "EMPTY-DIR"}, {"deck": [self.pdf()]})
        self.assertEqual(status, 409, payload)

    def test_failed_import_leaves_no_partial_folder(self) -> None:
        status, payload = self.run_import({"lesson_id": "BROKEN"}, {"deck": [("broken.pdf", b"not a pdf")]})
        self.assertEqual(status, 400, payload)
        self.assertFalse(payload["ok"])
        self.assertFalse((self.lessons / "BROKEN").exists())

    def test_companion_rules(self) -> None:
        status, payload = self.run_import({}, {"deck": [self.pdf()], "pdf": [("x.pdf", b"%PDF")]})
        self.assertEqual(status, 400, payload)
        pptx = self.sources / "both.pptx"
        make_pptx(pptx)
        status, payload = self.run_import(
            {},
            {
                "deck": [("both.pptx", pptx.read_bytes())],
                "pdf": [("x.pdf", b"%PDF")],
                "slides": [self.image("Slide1.png")],
            },
        )
        self.assertEqual(status, 400, payload)
        status, payload = self.run_import({}, {"deck": [("both.pptx", pptx.read_bytes())], "tex": [("n.tex", b"")]})
        self.assertEqual(status, 400, payload)

    def test_multipart_parser_reads_fields_and_files(self) -> None:
        boundary = "----vfboundary"
        body = b""
        for name, value in (("languages", "en,zh"), ("group_overlays", "1")):
            body += (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n"
            ).encode()
        body += (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"tex\"; filename=\"\"\r\n"
            "Content-Type: application/octet-stream\r\n\r\n\r\n"
        ).encode()
        body += (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"deck\"; filename=\"Lecture.pdf\"\r\n"
            "Content-Type: application/pdf\r\n\r\n"
        ).encode() + b"%PDF-1.4\r\nbinary" + f"\r\n--{boundary}--\r\n".encode()
        fields, files = app._parse_multipart(f"multipart/form-data; boundary={boundary}", body)
        self.assertEqual(fields, {"languages": "en,zh", "group_overlays": "1"})
        self.assertEqual(files, {"deck": [("Lecture.pdf", b"%PDF-1.4\r\nbinary")]})

    def test_http_round_trip_and_size_limits(self) -> None:
        from http.server import ThreadingHTTPServer

        server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            boundary = "----vfhttp"
            _, data = self.pdf("Http Deck.pdf", 2)
            body = (
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"deck\"; filename=\"Http Deck.pdf\"\r\n"
                "Content-Type: application/pdf\r\n\r\n"
            ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            conn.request("POST", "/api/deck-import", body=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
            response = conn.getresponse()
            import json

            payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200, payload)
            self.assertEqual(payload["id"], "HTTP-DECK")
            conn.close()

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            conn.putrequest("POST", "/api/deck-import")
            conn.putheader("Content-Type", f"multipart/form-data; boundary={boundary}")
            conn.putheader("Content-Length", str(app.DECK_IMPORT_MAX_BYTES + 1))
            conn.endheaders()
            response = conn.getresponse()
            self.assertEqual(response.status, 413)
            response.read()
            conn.close()

            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            conn.request("GET", "/")
            page = conn.getresponse().read().decode("utf-8")
            conn.close()
            self.assertIn("Import deck (Beamer / PowerPoint)", page)
            self.assertIn("/api/deck-import", page)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=10)


if __name__ == "__main__":
    unittest.main()
