"""Offline, cross-platform tests for the PDF/PPTX/Beamer lesson importer."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch
from xml.sax.saxutils import escape

import openpyxl
import yaml
from PIL import Image, ImageDraw

import diagnose
import import_deck
import validate
import xlsx_lesson

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
DC_NS = "http://purl.org/dc/elements/1.1/"
CORE_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"

REPO_ROOT = Path(__file__).resolve().parents[1]


def make_pdf(
    path: Path,
    count: int = 3,
    *,
    labels: list[str] | None = None,
    title: str = "Synthetic PDF Lecture",
) -> None:
    """Write a small valid PDF with a conventional xref table.

    Each page contains a colored rectangle rather than an empty content
    stream so the real PDF renderer integration tests exercise rendering.
    """
    if labels is not None and len(labels) != count:
        raise ValueError("The number of labels must equal the page count.")

    objects: list[bytes] = []
    page_ids = [3 + index * 2 for index in range(count)]
    info_id = 3 + count * 2

    label_tree = ""
    if labels is not None:
        entries = " ".join(
            f"{index} << /P ({label}) >>"
            for index, label in enumerate(labels)
        )
        label_tree = f" /PageLabels << /Nums [ {entries} ] >>"

    objects.append(
        f"<< /Type /Catalog /Pages 2 0 R{label_tree} >>".encode("ascii")
    )

    kids = " ".join(f"{number} 0 R" for number in page_ids)
    objects.append(
        f"<< /Type /Pages /Kids [ {kids} ] /Count {count} >>".encode("ascii")
    )

    for index, page_id in enumerate(page_ids):
        objects.append(
            (
                "<< /Type /Page /Parent 2 0 R "
                "/MediaBox [0 0 320 180] /Resources << >> "
                f"/Contents {page_id + 1} 0 R >>"
            ).encode("ascii")
        )
        stream = (
            f"q 0.2 0.4 0.7 rg {20 + index * 12} 30 70 40 re f Q\n"
        ).encode("ascii")
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"endstream"
        )

    escaped_title = (
        title.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    )
    objects.append(f"<< /Title ({escaped_title}) >>".encode("ascii"))

    data = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode("ascii"))
        data.extend(obj)
        data.extend(b"\nendobj\n")

    xref = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    data.extend(b"0000000000 65535 f \n")
    for offset in offsets:
        data.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    data.extend(
        (
            "trailer\n"
            f"<< /Size {len(objects) + 1} /Root 1 0 R /Info {info_id} 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n"
        ).encode("ascii")
    )
    path.write_bytes(data)


def _rels(entries: list[tuple[str, str, str]]) -> str:
    body = "".join(
        f'<Relationship Id="{rel_id}" Type="{kind}" Target="{target}"/>'
        for rel_id, kind, target in entries
    )
    return f'<Relationships xmlns="{REL_NS}">{body}</Relationships>'


def _notes_xml(paragraphs: list[str]) -> str:
    body = "".join(
        f"<a:p><a:r><a:t>{escape(text)}</a:t></a:r></a:p>"
        for text in paragraphs
    )
    return (
        f'<p:notes xmlns:p="{P_NS}" xmlns:a="{A_NS}">'
        "<p:cSld><p:spTree>"
        "<p:sp><p:nvSpPr><p:nvPr>"
        '<p:ph type="sldNum"/>'
        "</p:nvPr></p:nvSpPr>"
        "<p:txBody><a:p><a:r><a:t>987654</a:t></a:r></a:p></p:txBody>"
        "</p:sp>"
        "<p:sp><p:nvSpPr><p:nvPr>"
        '<p:ph type="body"/>'
        "</p:nvPr></p:nvSpPr>"
        f"<p:txBody>{body}</p:txBody></p:sp>"
        "</p:spTree></p:cSld></p:notes>"
    )


def make_pptx(
    path: Path,
    *,
    notes: list[list[str] | None] | None = None,
    order: list[int] | None = None,
    title: str = "Synthetic PowerPoint Lecture",
) -> None:
    """Create a minimal OOXML package with nontrivial slide relationships."""
    if notes is None:
        notes = [
            ["First slide.", "A second paragraph."],
            ["Second slide."],
            ["Third slide."],
        ]
    if order is None:
        order = list(range(1, len(notes) + 1))

    slide_refs = "".join(
        f'<p:sldId id="{255 + number}" r:id="rId{number}"/>'
        for number in order
    )
    presentation = (
        f'<p:presentation xmlns:p="{P_NS}" xmlns:r="{R_NS}">'
        f"<p:sldIdLst>{slide_refs}</p:sldIdLst>"
        "</p:presentation>"
    )
    presentation_rels = [
        (f"rId{number}", f"{R_NS}/slide", f"slides/slide{number}.xml")
        for number in range(1, len(notes) + 1)
    ]

    overrides = [
        (
            '<Override PartName="/ppt/presentation.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'presentationml.presentation.main+xml"/>'
        ),
        (
            '<Override PartName="/docProps/core.xml" '
            'ContentType="application/vnd.openxmlformats-package.'
            'core-properties+xml"/>'
        ),
    ]

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "_rels/.rels",
            _rels(
                [
                    ("rId1", f"{R_NS}/officeDocument", "ppt/presentation.xml"),
                    (
                        "rId2",
                        f"{REL_NS}/metadata/core-properties",
                        "docProps/core.xml",
                    ),
                ]
            ),
        )
        archive.writestr("ppt/presentation.xml", presentation)
        archive.writestr(
            "ppt/_rels/presentation.xml.rels",
            _rels(presentation_rels),
        )
        archive.writestr(
            "docProps/core.xml",
            (
                f'<cp:coreProperties xmlns:cp="{CORE_NS}" xmlns:dc="{DC_NS}">'
                f"<dc:title>{escape(title)}</dc:title>"
                "</cp:coreProperties>"
            ),
        )

        for number, paragraphs in enumerate(notes, start=1):
            archive.writestr(
                f"ppt/slides/slide{number}.xml",
                (
                    f'<p:sld xmlns:p="{P_NS}" xmlns:a="{A_NS}">'
                    "<p:cSld><p:spTree/></p:cSld></p:sld>"
                ),
            )
            overrides.append(
                f'<Override PartName="/ppt/slides/slide{number}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.'
                'presentationml.slide+xml"/>'
            )

            if paragraphs is None:
                continue

            # Deliberately avoid assuming slideN -> notesSlideN.
            notes_number = number + 10
            archive.writestr(
                f"ppt/slides/_rels/slide{number}.xml.rels",
                _rels(
                    [
                        (
                            "rIdNotes",
                            f"{R_NS}/notesSlide",
                            f"../notesSlides/notesSlide{notes_number}.xml",
                        )
                    ]
                ),
            )
            archive.writestr(
                f"ppt/notesSlides/notesSlide{notes_number}.xml",
                _notes_xml(paragraphs),
            )
            archive.writestr(
                f"ppt/notesSlides/_rels/notesSlide{notes_number}.xml.rels",
                _rels(
                    [
                        (
                            "rIdSlide",
                            f"{R_NS}/slide",
                            f"../slides/slide{number}.xml",
                        )
                    ]
                ),
            )
            overrides.append(
                f'<Override PartName="/ppt/notesSlides/notesSlide{notes_number}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.'
                'presentationml.notesSlide+xml"/>'
            )

        archive.writestr(
            "[Content_Types].xml",
            (
                '<Types xmlns="http://schemas.openxmlformats.org/package/'
                '2006/content-types">'
                '<Default Extension="rels" ContentType="application/'
                'vnd.openxmlformats-package.relationships+xml"/>'
                '<Default Extension="xml" ContentType="application/xml"/>'
                + "".join(overrides)
                + "</Types>"
            ),
        )


def make_image(
    path: Path,
    *,
    color: str = "white",
    header: str | None = None,
    reveals: int = 0,
    size: tuple[int, int] = (320, 180),
) -> None:
    image = Image.new("RGB", size, color)
    try:
        draw = ImageDraw.Draw(image)
        if header:
            draw.rectangle((12, 6, size[0] - 12, 24), fill=header)
        for index in range(reveals):
            top = 40 + index * 11
            draw.rectangle((30, top, 185, top + 6), fill="black")
        image.save(path)
    finally:
        image.close()


def make_slides(
    directory: Path,
    count: int = 3,
    *,
    additive: bool = False,
) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    colors = ["navy", "darkgreen", "maroon", "purple"]
    for index in range(count):
        path = directory / f"page-{index + 1}.png"
        if additive:
            make_image(path, header="navy", reveals=index + 1)
        else:
            make_image(
                path,
                header=colors[index % len(colors)],
                reveals=1,
            )
        paths.append(path)
    return paths


def make_tex(path: Path) -> None:
    path.write_text(
        r"""
\documentclass{beamer}
\begin{document}
% \note{This commented note must not appear.}
\begin{frame}{One}
  \note{Recall $\frac{1}{n}$ and use 50\%.} % ignored
\end{frame}
\begin{frame}{Two}
  \note[item]{Second frame narration.}
\end{frame}
\begin{frame}{Three}
  \note{Third frame narration.}
\end{frame}
\end{document}
""",
        encoding="utf-8",
    )


class ImportDeckTests(unittest.TestCase):
    def setUp(self) -> None:
        overrides = patch.dict(
            os.environ,
            {"VF_LATEX": "", "VF_SOFFICE": "", "VF_PDFTOPPM": ""},
        )
        overrides.start()
        self.addCleanup(overrides.stop)
        temporary = tempfile.TemporaryDirectory(dir=REPO_ROOT)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.pdf = self.root / "my deck.pdf"
        self.pptx = self.root / "my deck.pptx"
        self.tex = self.root / "lecture.tex"
        self.slides = self.root / "exported"
        self.out = self.root / "lesson"
        make_pdf(self.pdf)
        make_pptx(self.pptx)
        make_tex(self.tex)

    def run_cli(self, *args: str | Path) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = import_deck.main([str(arg) for arg in args])
        return code, stdout.getvalue(), stderr.getvalue()

    def load_lesson(
        self,
        lesson_id: str = "MY-DECK",
        out: Path | None = None,
    ) -> tuple[dict[str, Any], Path]:
        directory = self.out if out is None else out
        path = directory / f"{lesson_id}.yaml"
        lesson = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertIsInstance(lesson, dict)
        return lesson, path

    def assert_valid(self, lesson: dict[str, Any], path: Path) -> None:
        self.assertEqual(validate.validate(lesson, source=path), [])

    @staticmethod
    def fake_rasterizer(
        pdf: Path,
        output: Path,
        dpi: int | None = None,
    ) -> list[Path]:
        del pdf, dpi
        return make_slides(output)

    def test_pdf_mocked_rasterization_missing_speech(self) -> None:
        with patch.object(
            import_deck,
            "rasterize_pdf",
            side_effect=self.fake_rasterizer,
        ) as rasterizer:
            code, stdout, stderr = self.run_cli(
                self.pdf,
                "--out",
                self.out,
                "--seconds",
                "12",
            )

        self.assertEqual(code, 0, stderr)
        rasterizer.assert_called_once()
        self.assertIn("3 beats", stdout)
        self.assertIn("Missing narration", stderr)
        self.assertIn("slide-01", stderr)
        self.assertIn("slide-02", stderr)
        self.assertIn("slide-03", stderr)

        lesson, path = self.load_lesson()
        self.assertEqual(lesson["id"], "MY-DECK")
        self.assertEqual(lesson["languages"], ["en"])
        self.assertEqual(lesson["title_en"], "Synthetic PDF Lecture")
        self.assertEqual(lesson["duration_target_s"], 36)
        self.assertNotIn("theme", lesson)
        self.assertEqual(len(lesson["beats"]), 3)

        for number, beat in enumerate(lesson["beats"], start=1):
            self.assertEqual(beat["id"], f"slide-{number:02d}")
            self.assertEqual(beat["visual"], "deck_slide")
            self.assertEqual(beat["seconds"], 12)
            self.assertEqual(beat["image"], f"slides/slide-{number:03d}.png")
            self.assertEqual(beat["en"], "")
            self.assertNotIn("\\", beat["image"])
            image_path = self.out / beat["image"]
            self.assertTrue(image_path.is_file())
            with Image.open(image_path) as image:
                self.assertEqual(image.format, "PNG")

        errors = validate.validate(lesson, source=path)
        self.assertTrue(errors)
        self.assertIn(f"Validation: {len(errors)} error(s).", stderr)
        for error in errors:
            self.assertIn(str(error), stderr)

        for beat in lesson["beats"]:
            beat["en"] = "Teacher-supplied narration."
        self.assert_valid(lesson, path)

    def test_pdf_with_beamer_notes_validates(self) -> None:
        with patch.object(
            import_deck,
            "rasterize_pdf",
            side_effect=self.fake_rasterizer,
        ):
            code, stdout, stderr = self.run_cli(
                self.pdf,
                "--out",
                self.out,
                "--tex",
                self.tex,
                "--seconds",
                "18",
            )

        self.assertEqual(code, 0, stderr)
        self.assertIn("Validation: 0 error(s).", stdout)
        self.assertNotIn("Missing narration", stderr)
        lesson, path = self.load_lesson()
        self.assertEqual(lesson["duration_target_s"], 54)
        self.assertEqual(
            lesson["beats"][0]["en"],
            r"Recall $\frac{1}{n}$ and use 50%.",
        )
        self.assertEqual(lesson["beats"][1]["en"], "Second frame narration.")
        self.assertEqual(lesson["beats"][2]["en"], "Third frame narration.")
        self.assertNotIn("commented", str(lesson))
        self.assert_valid(lesson, path)

    def test_tex_auto_latexmk_and_compiled_page_labels(self) -> None:
        def compile_deck(
            command: list[str],
            **kwargs: Any,
        ) -> subprocess.CompletedProcess[str]:
            self.assertEqual(kwargs["cwd"], self.tex.parent)
            env = kwargs.get("env") or {}
            self.assertEqual(env.get("openin_any"), "p")
            self.assertEqual(env.get("openout_any"), "p")
            self.assertEqual(env.get("shell_escape"), "f")
            self.assertEqual(env.get("shell_escape_commands"), "")
            output = Path(command[5].removeprefix("-outdir="))
            self.assertTrue(output.is_absolute())
            self.assertTrue(output.parent.name.startswith("vf-deck-"))
            self.assertEqual(
                command,
                [
                    "latexmk",
                    "-pdf",
                    "-no-shell-escape",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    f"-outdir={output}",
                    f"-auxdir={output}",
                    str(self.tex),
                ],
            )
            make_pdf(output / "lecture.pdf", labels=["1", "1", "2"])
            return subprocess.CompletedProcess(command, 0, "", "")

        with (
            patch.object(shutil, "which", side_effect=lambda name: name) as which,
            patch.object(subprocess, "run", side_effect=compile_deck) as run,
            patch.object(
                import_deck,
                "rasterize_pdf",
                side_effect=self.fake_rasterizer,
            ) as render,
        ):
            code, stdout, stderr = self.run_cli(
                self.tex, "--out", self.out, "--group-overlays"
            )
        self.assertEqual(code, 0, stderr)
        run.assert_called_once()
        which.assert_called_once_with("latexmk")
        pdf = render.call_args.args[0]
        self.assertEqual(pdf.name, "lecture.pdf")
        self.assertFalse(pdf.exists())
        self.assertIn("PDF /PageLabels", stdout)
        lesson, path = self.load_lesson("LECTURE")
        self.assertEqual(lesson["title_en"], "Synthetic PDF Lecture")
        self.assertEqual(len(lesson["beats"]), 2)
        self.assertEqual(lesson["beats"][0]["s2_en"], "Second frame narration.")
        self.assert_valid(lesson, path)

    def test_tex_explicit_pdflatex_runs_twice(self) -> None:
        def invoke(
            command: list[str],
            *,
            cwd: Path,
            env: dict[str, str] | None = None,
        ) -> None:
            self.assertEqual(cwd, self.tex.parent)
            assert env is not None
            self.assertEqual(env.get("openin_any"), "p")
            self.assertEqual(env.get("openout_any"), "p")
            self.assertEqual(env.get("shell_escape"), "f")
            self.assertEqual(env.get("shell_escape_commands"), "")
            output = Path(command[4].removeprefix("-output-directory="))
            self.assertTrue(output.is_absolute())
            self.assertTrue(output.parent.name.startswith("vf-deck-"))
            self.assertEqual(
                command,
                [
                    "pdflatex",
                    "-no-shell-escape",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    f"-output-directory={output}",
                    str(self.tex),
                ],
            )
            make_pdf(output / "lecture.pdf")

        with (
            patch.object(shutil, "which", return_value="pdflatex") as which,
            patch.object(import_deck, "_run", side_effect=invoke) as run,
            patch.object(
                import_deck,
                "rasterize_pdf",
                side_effect=self.fake_rasterizer,
            ),
        ):
            code, _, stderr = self.run_cli(
                self.tex, "--latex-engine", "pdflatex", "--out", self.out
            )
        self.assertEqual(code, 0, stderr)
        which.assert_called_once_with("pdflatex")
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args_list[0], run.call_args_list[1])
        lesson, path = self.load_lesson("LECTURE")
        self.assertEqual(lesson["beats"][1]["en"], "Second frame narration.")
        self.assert_valid(lesson, path)

    def test_beamer_parser_overlay_nested_braces_and_comments(self) -> None:
        notes = import_deck.parse_beamer_notes(
            r"""
% \note{Ignored.}
\begin{frame}
  \note{Recall $\frac{1}{n}$.}
  \note<2>{Now reveal {the next} result.}
  \note<3>[item]{Use 25\% here.} % trailing comment
\end{frame}
\begin{frame}
  No notes here.
\end{frame}
"""
        )
        self.assertEqual(len(notes), 2)
        self.assertEqual(notes[0].text, r"Recall $\frac{1}{n}$.")
        self.assertEqual(notes[0].overlays[2], "Now reveal {the next} result.")
        self.assertEqual(notes[0].overlays[3], "Use 25% here.")
        self.assertEqual(notes[1].text, "")
        self.assertEqual(notes[1].overlays, {})

    def test_beamer_frame_command_and_top_level_notes(self) -> None:
        frames = import_deck.parse_beamer_notes(
            r"\frame{\note{First {nested} note.}}\frame{\note{Second note.}}"
        )
        self.assertEqual(
            [frame.text for frame in frames],
            ["First {nested} note.", "Second note."],
        )
        standalone = import_deck.parse_beamer_notes(
            r"\note{First.}\note[item]{Second.}\note<2>{Reveal.}"
        )
        self.assertEqual(len(standalone), 2)
        self.assertEqual(standalone[0].text, "First.")
        self.assertEqual(standalone[1].text, "Second.")
        self.assertEqual(standalone[1].overlays, {2: "Reveal."})

    def test_beamer_unbalanced_note_is_actionable(self) -> None:
        with self.assertRaisesRegex(import_deck.ImportDeckError, "Unbalanced"):
            import_deck.parse_beamer_notes(r"\note{Missing closing brace")

    def test_tex_precompiled_pdf_and_images_skip_compilation(self) -> None:
        make_slides(self.slides)
        with (
            patch.object(import_deck, "_run") as run,
            patch.object(import_deck, "compile_tex") as compile_tex,
            patch.object(
                import_deck,
                "rasterize_pdf",
                side_effect=self.fake_rasterizer,
            ) as render,
        ):
            code, _, stderr = self.run_cli(
                self.tex, "--pdf", self.pdf, "--out", self.out
            )
            self.assertEqual(code, 0, stderr)
            self.assertEqual(render.call_args.args[0], self.pdf)
            lesson, path = self.load_lesson("LECTURE")
            self.assertEqual(lesson["beats"][1]["en"], "Second frame narration.")
            self.assert_valid(lesson, path)

            code, _, stderr = self.run_cli(
                self.tex,
                "--tex",
                self.tex,
                "--slides-dir",
                self.slides,
                "--out",
                self.out,
                "--force",
            )
            self.assertEqual(code, 0, stderr)
            lesson, path = self.load_lesson("LECTURE")
            self.assertEqual(lesson["title_en"], "lecture")
            self.assertEqual(lesson["beats"][2]["en"], "Third frame narration.")
            self.assert_valid(lesson, path)
        render.assert_called_once()
        compile_tex.assert_not_called()
        run.assert_not_called()

    def test_tex_rejects_conflicting_source_and_unused_engine(self) -> None:
        other = self.root / "other.tex"
        make_tex(other)
        with patch.object(import_deck, "_run") as run:
            code, _, stderr = self.run_cli(self.tex, "--tex", other)
            self.assertEqual(code, 1)
            self.assertIn("--tex must refer to the same file", stderr)
            for args in (
                (self.pdf,),
                (self.pptx,),
                (self.tex, "--pdf", self.pdf),
                (self.tex, "--slides-dir", self.slides),
            ):
                with self.subTest(args=args):
                    code, _, stderr = self.run_cli(*args, "--latex-engine", "auto")
                    self.assertEqual(code, 1)
                    self.assertIn("--latex-engine", stderr)
        run.assert_not_called()

    def test_tex_missing_latex_lists_engines_and_alternatives(self) -> None:
        with (
            patch.object(shutil, "which", return_value=None) as which,
            patch.object(subprocess, "run") as run,
        ):
            code, _, stderr = self.run_cli(self.tex, "--out", self.out)
        self.assertEqual(code, 1)
        self.assertEqual(
            [item.args[0] for item in which.call_args_list],
            ["latexmk", "pdflatex", "xelatex", "lualatex"],
        )
        run.assert_not_called()
        for hint in (
            "TinyTeX",
            "MiKTeX",
            "TeX Live",
            "MacTeX",
            "VF_LATEX",
            "--pdf",
            "--slides-dir",
        ):
            self.assertIn(hint, stderr)

    def test_tex_compile_failure_keeps_output_tail_and_stops(self) -> None:
        result = subprocess.CompletedProcess(
            ["latexmk"], 1, "x" * 5000 + "Undefined control sequence", "failed"
        )
        with (
            patch.object(shutil, "which", side_effect=lambda name: name) as which,
            patch.object(subprocess, "run", return_value=result) as run,
        ):
            code, _, stderr = self.run_cli(self.tex, "--out", self.out)
        self.assertEqual(code, 1)
        self.assertIn("LaTeX compilation failed", stderr)
        self.assertIn("Undefined control sequence", stderr)
        which.assert_called_once_with("latexmk")
        run.assert_called_once()

    def test_latex_override_detects_exe_and_checks_missing_pdf(self) -> None:
        tool = str(self.root / "My Tools" / "LATEXMK.EXE")
        with (
            patch.dict(os.environ, {"VF_LATEX": tool}),
            patch.object(shutil, "which") as which,
            patch.object(import_deck, "_run") as run,
        ):
            code, _, stderr = self.run_cli(self.tex, "--out", self.out)
        self.assertEqual(code, 1)
        self.assertIn("did not produce", stderr)
        self.assertIn("lecture.pdf", stderr)
        which.assert_not_called()
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][:2], [tool, "-pdf"])

    def test_pptx_notes_slide_order_and_preexported_images(self) -> None:
        make_pptx(self.pptx, order=[2, 1, 3])
        self.slides.mkdir()
        make_image(self.slides / "Slide10.png", color="blue")
        make_image(self.slides / "Slide2.jpg", color="green")
        make_image(self.slides / "Slide1.PNG", color="red")
        (self.slides / "ignore.txt").write_text("not a slide", encoding="utf-8")

        with (
            patch.object(import_deck, "convert_pptx") as convert,
            patch.object(import_deck, "rasterize_pdf") as rasterize,
        ):
            code, _, stderr = self.run_cli(
                self.pptx,
                "--out",
                self.out,
                "--slides-dir",
                self.slides,
            )

        self.assertEqual(code, 0, stderr)
        convert.assert_not_called()
        rasterize.assert_not_called()

        lesson, path = self.load_lesson()
        self.assertEqual(lesson["title_en"], "Synthetic PowerPoint Lecture")
        self.assertEqual(lesson["beats"][0]["en"], "Second slide.")
        self.assertEqual(
            lesson["beats"][1]["en"],
            "First slide.\nA second paragraph.",
        )
        self.assertEqual(lesson["beats"][2]["en"], "Third slide.")
        self.assertNotIn("987654", str(lesson))

        with Image.open(self.out / "slides/slide-001.png") as first:
            self.assertEqual(first.getpixel((0, 0)), (255, 0, 0))
        with Image.open(self.out / "slides/slide-002.png") as second:
            self.assertEqual(second.format, "PNG")
            self.assertGreater(second.getpixel((0, 0))[1], 100)
        with Image.open(self.out / "slides/slide-003.png") as third:
            self.assertEqual(third.getpixel((0, 0)), (0, 0, 255))

        self.assert_valid(lesson, path)

    def test_pptx_missing_notes_preserve_slide_alignment(self) -> None:
        make_pptx(
            self.pptx,
            notes=[["First."], None, ["Third."]],
        )
        make_slides(self.slides)

        code, _, stderr = self.run_cli(
            self.pptx,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
        )

        self.assertEqual(code, 0, stderr)
        lesson, path = self.load_lesson()
        self.assertEqual(
            [beat["en"] for beat in lesson["beats"]],
            ["First.", "", "Third."],
        )
        self.assertIn("slide-02", stderr)
        self.assertTrue(validate.validate(lesson, source=path))

    def test_pptx_pair_with_exported_pdf_bypasses_soffice(self) -> None:
        with (
            patch.object(import_deck, "convert_pptx") as convert,
            patch.object(
                import_deck,
                "rasterize_pdf",
                side_effect=self.fake_rasterizer,
            ) as rasterize,
        ):
            code, _, stderr = self.run_cli(
                self.pptx,
                "--out",
                self.out,
                "--pdf",
                self.pdf,
            )
        self.assertEqual(code, 0, stderr)
        convert.assert_not_called()
        self.assertEqual(rasterize.call_args.args[0], self.pdf)
        lesson, path = self.load_lesson()
        self.assert_valid(lesson, path)

    def test_windows_powerpoint_export_uses_com_and_safe_paths(self) -> None:
        source = self.root / "O'Brien $test & 2.pptx"
        make_pptx(source)

        def export(command: list[str], **kwargs: Any) -> None:
            self.assertEqual(command[0], "powershell.exe")
            self.assertIn("-NoProfile", command)
            self.assertIn("-NonInteractive", command)
            self.assertIn("-Command", command)
            script = command[-1]
            self.assertNotIn(source.name, script)
            self.assertIn("New-Object -ComObject PowerPoint.Application", script)
            self.assertIn("Presentations.Open($env:VF_PPT_SOURCE, -1, 0, 0)", script)
            self.assertIn("SaveAs($env:VF_PPT_PDF, 32)", script)
            self.assertIn("finally", script)
            self.assertIn("$deck.Close()", script)
            self.assertIn("$app.Quit()", script)
            env = kwargs["env"]
            self.assertEqual(env["VF_PPT_SOURCE"], str(source.resolve()))
            make_pdf(Path(env["VF_PPT_PDF"]))

        with (
            patch.object(import_deck.sys, "platform", "win32"),
            patch.object(import_deck, "_run", side_effect=export) as run,
            patch.object(import_deck, "_convert_libreoffice") as libreoffice,
        ):
            pdf = import_deck.convert_pptx(source, self.root)
        run.assert_called_once()
        libreoffice.assert_not_called()
        self.assertTrue(pdf.is_file())
        self.assertEqual(pdf.name, source.with_suffix(".pdf").name)

    def test_macos_powerpoint_export_uses_script_arguments(self) -> None:
        def export(command: list[str]) -> None:
            self.assertEqual(command[:2], ["osascript", "-e"])
            script = command[2]
            self.assertIn('tell application "Microsoft PowerPoint"', script)
            self.assertIn("save as PDF", script)
            self.assertIn("close deck saving no", script)
            self.assertNotIn(self.pptx.name, script)
            self.assertEqual(command[3], str(self.pptx.resolve()))
            self.assertTrue(Path(command[4]).is_absolute())
            make_pdf(Path(command[4]))

        with (
            patch.object(import_deck.sys, "platform", "darwin"),
            patch.object(Path, "exists", return_value=True),
            patch.object(import_deck, "_run", side_effect=export) as run,
            patch.object(import_deck, "_convert_libreoffice") as libreoffice,
        ):
            pdf = import_deck.convert_pptx(self.pptx, self.root)
        run.assert_called_once()
        libreoffice.assert_not_called()
        self.assertTrue(pdf.is_file())

    def test_powerpoint_failure_or_absence_uses_libreoffice(self) -> None:
        for platform, installed, native_calls in (
            ("win32", True, 1),
            ("darwin", True, 1),
            ("darwin", False, 0),
            ("linux", False, 0),
        ):
            with (
                self.subTest(platform=platform, installed=installed),
                patch.object(import_deck.sys, "platform", platform),
                patch.object(Path, "exists", return_value=installed),
                patch.object(
                    import_deck,
                    "_run",
                    side_effect=import_deck.ImportDeckError("Export failed"),
                ) as run,
                patch.object(
                    import_deck, "_convert_libreoffice", return_value=self.pdf
                ) as libreoffice,
            ):
                result = import_deck.convert_pptx(self.pptx, self.root)
                self.assertEqual(result, self.pdf)
                self.assertEqual(run.call_count, native_calls)
                libreoffice.assert_called_once_with(self.pptx, self.root)

    def test_powerpoint_zero_exit_without_pdf_falls_back(self) -> None:
        with (
            patch.object(import_deck.sys, "platform", "win32"),
            patch.object(import_deck, "_run") as run,
            patch.object(
                import_deck, "_convert_libreoffice", return_value=self.pdf
            ) as libreoffice,
        ):
            result = import_deck.convert_pptx(self.pptx, self.root)
        self.assertEqual(result, self.pdf)
        run.assert_called_once()
        libreoffice.assert_called_once()

    def test_pptx_mocked_soffice_and_pdftoppm(self) -> None:
        commands: list[list[str]] = []

        def fake_run(
            command: list[str],
            **kwargs: Any,
        ) -> subprocess.CompletedProcess[str]:
            commands.append(command)
            self.assertEqual(kwargs["encoding"], "utf-8")
            self.assertIn("creationflags", kwargs)

            if command[0] == "mock-soffice":
                output = Path(command[command.index("--outdir") + 1])
                make_pdf(output / f"{self.pptx.stem}.pdf")
            elif command[0] == "mock-pdftoppm":
                prefix = Path(command[-1])
                for index in (3, 1, 2):
                    make_image(
                        prefix.parent / f"{prefix.name}-{index}.png",
                        color="white",
                        header="navy",
                    )
            else:
                self.fail(f"Unexpected external command: {command}")

            return subprocess.CompletedProcess(command, 0, "", "")

        with (
            patch.dict(
                os.environ,
                {
                    "VF_SOFFICE": "mock-soffice",
                    "VF_PDFTOPPM": "mock-pdftoppm",
                },
            ),
            patch.object(import_deck.sys, "platform", "win32"),
            patch.object(import_deck, "_export_powerpoint") as native,
            patch.object(import_deck.subprocess, "run", side_effect=fake_run),
        ):
            code, _, stderr = self.run_cli(self.pptx, "--out", self.out)

        self.assertEqual(code, 0, stderr)
        native.assert_not_called()
        self.assertEqual(len(commands), 2)
        self.assertIn("--headless", commands[0])
        self.assertIn("--convert-to", commands[0])
        self.assertIn("pdf", commands[0])
        self.assertTrue(
            any(
                arg.startswith("-env:UserInstallation=file:")
                for arg in commands[0]
            )
        )
        self.assertEqual(
            commands[1][1:6],
            ["-png", "-scale-to-x", "-1", "-scale-to-y", "1080"],
        )
        lesson, path = self.load_lesson()
        self.assert_valid(lesson, path)

    def test_pdf_renderer_priority(self) -> None:
        output = self.root / "rendered"
        page = output / "page-1.png"
        pdfium = object()
        fitz = Mock()
        modules = {"pypdfium2": pdfium, "pymupdf": fitz, "fitz": fitz}

        def render_poppler(command: list[str]) -> None:
            self.assertEqual(command[:2], ["path-pdftoppm", "-png"])
            make_image(page)

        with (
            patch.object(shutil, "which", return_value="path-pdftoppm") as which,
            patch.object(import_deck, "_optional_module", side_effect=modules.get) as load,
            patch.object(import_deck, "_rasterize_pdfium", return_value=[page]) as first,
            patch.object(import_deck, "_rasterize_fitz", return_value=[page]) as second,
            patch.object(import_deck, "_run", side_effect=render_poppler) as run,
        ):
            import_deck.rasterize_pdf(self.pdf, output)
            first.assert_called_once_with(pdfium, self.pdf, output, None)
            load.assert_called_once_with("pypdfium2")
            second.assert_not_called()
            which.assert_not_called()

            del modules["pypdfium2"]
            import_deck.rasterize_pdf(self.pdf, output, 144)
            second.assert_called_once_with(fitz, self.pdf, output, 144)
            del modules["pymupdf"]
            import_deck.rasterize_pdf(self.pdf, output)
            self.assertEqual(second.call_count, 2)
            which.assert_not_called()
            run.assert_not_called()

            modules.clear()
            self.assertEqual(import_deck.rasterize_pdf(self.pdf, output), [page])
            which.assert_called_once_with("pdftoppm")
            run.assert_called_once()

    def test_real_pdfium_integration(self) -> None:
        if import_deck._optional_module("pypdfium2") is None:
            self.skipTest("pypdfium2 is not installed")
        make_pdf(self.pdf, count=1)
        with patch.object(import_deck, "_run") as run:
            for dpi, size in ((None, (1920, 1080)), (144, (640, 360))):
                paths = import_deck.rasterize_pdf(
                    self.pdf,
                    self.root / f"pdfium-{dpi}",
                    dpi,
                )
                self.assertEqual(len(paths), 1)
                with Image.open(paths[0]) as image:
                    self.assertEqual(image.format, "PNG")
                    self.assertEqual(image.size, size)
        run.assert_not_called()

    def test_explicit_dpi_and_natural_pdftoppm_order(self) -> None:
        def fake_run(command: list[str]) -> None:
            self.assertEqual(command[1:4], ["-png", "-r", "144"])
            self.assertNotIn("-scale-to-y", command)
            output = Path(command[-1]).parent
            for index in (10, 2, 1):
                make_image(output / f"page-{index}.png")

        with (
            patch.dict(os.environ, {"VF_PDFTOPPM": "pdftoppm"}),
            patch.object(import_deck, "_optional_module") as load,
            patch.object(import_deck, "_run", side_effect=fake_run),
        ):
            result = import_deck.rasterize_pdf(
                self.pdf,
                self.root / "raster",
                dpi=144,
            )
        load.assert_not_called()
        self.assertEqual(
            [path.name for path in result],
            ["page-1.png", "page-2.png", "page-10.png"],
        )

    def test_missing_pdf_tools_have_actionable_error(self) -> None:
        with (
            patch.object(import_deck, "find_tool", return_value=None),
            patch.object(import_deck, "_optional_module", return_value=None),
        ):
            with self.assertRaises(import_deck.ImportDeckError) as captured:
                import_deck.rasterize_pdf(self.pdf, self.root / "rendered")

            code, _, stderr = self.run_cli(self.pdf, "--out", self.out)

        message = str(captured.exception)
        self.assertIn("pip install pypdfium2", message)
        self.assertIn("VF_PDFTOPPM", message)
        self.assertIn("pdftoppm", message)
        self.assertIn("poppler-utils", message)
        self.assertIn("brew install poppler", message)
        self.assertIn("Windows", message)
        self.assertIn("--slides-dir", message)
        self.assertEqual(code, 1)
        self.assertIn("--slides-dir", stderr)
        self.assertFalse(self.out.exists())

    def test_missing_soffice_has_actionable_error(self) -> None:
        with (
            patch.object(import_deck.sys, "platform", "linux"),
            patch.object(import_deck, "find_tool", return_value=None),
            patch.object(subprocess, "run") as run,
        ):
            with self.assertRaises(import_deck.ImportDeckError) as captured:
                import_deck.convert_pptx(self.pptx, self.root)

            code, _, stderr = self.run_cli(self.pptx, "--out", self.out)

        run.assert_not_called()
        message = str(captured.exception)
        self.assertIn("PowerPoint", message)
        self.assertIn("LibreOffice", message)
        self.assertIn("--pdf", message)
        self.assertIn("--slides-dir", message)
        self.assertEqual(code, 1)
        self.assertIn("LibreOffice", stderr)
        self.assertFalse(self.out.exists())

    def test_pdf_page_labels_without_optional_pypdf(self) -> None:
        make_pdf(self.pdf, count=4, labels=["1", "1", "2", "3"])
        with patch.object(import_deck, "_optional_module", return_value=None):
            self.assertEqual(
                import_deck.pdf_page_labels(self.pdf, 4),
                ["1", "1", "2", "3"],
            )
            self.assertEqual(
                import_deck.pdf_title(self.pdf),
                "Synthetic PDF Lecture",
            )

    def test_pdf_labels_group_overlays_and_staged_notes(self) -> None:
        make_pdf(self.pdf, count=3, labels=["1", "1", "2"])
        make_slides(self.slides)
        self.tex.write_text(
            r"""
\begin{frame}
  \note{Introduce the first result.}
  \note<2>{Explain the revealed result.}
\end{frame}
\begin{frame}
  \note{Conclude the example.}
\end{frame}
""",
            encoding="utf-8",
        )

        with (
            patch.object(import_deck, "_optional_module", return_value=None),
            patch.object(import_deck, "is_additive_reveal") as heuristic,
        ):
            code, stdout, stderr = self.run_cli(
                self.pdf,
                "--out",
                self.out,
                "--slides-dir",
                self.slides,
                "--tex",
                self.tex,
                "--group-overlays",
            )

        self.assertEqual(code, 0, stderr)
        heuristic.assert_not_called()
        self.assertIn("PDF /PageLabels", stdout)
        lesson, path = self.load_lesson()
        self.assertEqual(len(lesson["beats"]), 2)
        self.assertEqual(lesson["duration_target_s"], 30)

        first, second = lesson["beats"]
        self.assertNotIn("image", first)
        self.assertEqual(first["s1_image"], "slides/slide-001.png")
        self.assertEqual(first["s2_image"], "slides/slide-002.png")
        self.assertEqual(first["s1_en"], "Introduce the first result.")
        self.assertEqual(first["s2_en"], "Explain the revealed result.")
        self.assertNotIn("en", first)
        self.assertEqual(second["image"], "slides/slide-003.png")
        self.assertEqual(second["en"], "Conclude the example.")
        self.assert_valid(lesson, path)

    def test_grouped_frame_level_narration_remains_unstaged(self) -> None:
        make_pdf(self.pdf, count=2, labels=["1", "1"])
        make_slides(self.slides, count=2)
        self.tex.write_text(
            r"\begin{frame}\note{One continuous explanation.}\end{frame}",
            encoding="utf-8",
        )

        code, _, stderr = self.run_cli(
            self.pdf,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
            "--tex",
            self.tex,
            "--group-overlays",
        )

        self.assertEqual(code, 0, stderr)
        lesson, path = self.load_lesson()
        self.assertEqual(len(lesson["beats"]), 1)
        beat = lesson["beats"][0]
        self.assertEqual(beat["en"], "One continuous explanation.")
        self.assertNotIn("s1_en", beat)
        self.assertIn("s2_image", beat)
        self.assert_valid(lesson, path)

    def test_heuristic_groups_reveals_and_keeps_distinct_slides(self) -> None:
        make_pdf(self.pdf, count=4)
        images = make_slides(self.slides, count=3, additive=True)
        distinct = self.slides / "page-4.png"
        make_image(distinct, header="darkgreen", reveals=1)

        self.assertTrue(import_deck.is_additive_reveal(images[0], images[1]))
        self.assertTrue(import_deck.is_additive_reveal(images[1], images[2]))
        self.assertFalse(import_deck.is_additive_reveal(images[2], distinct))

        self.tex.write_text(
            r"""
\begin{frame}
  \note{One frame with three visible stages.}
\end{frame}
\begin{frame}
  \note{A separate frame.}
\end{frame}
""",
            encoding="utf-8",
        )
        code, stdout, stderr = self.run_cli(
            self.pdf,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
            "--tex",
            self.tex,
            "--group-overlays",
        )

        self.assertEqual(code, 0, stderr)
        self.assertIn("additive-reveal heuristic", stdout)
        lesson, path = self.load_lesson()
        self.assertEqual(len(lesson["beats"]), 2)
        self.assertEqual(
            lesson["beats"][0]["s3_image"],
            "slides/slide-003.png",
        )
        self.assertEqual(
            lesson["beats"][1]["image"],
            "slides/slide-004.png",
        )
        self.assert_valid(lesson, path)

    def test_heuristic_rejects_deletions_identical_and_size_changes(self) -> None:
        self.slides.mkdir()
        first = self.slides / "a.png"
        second = self.slides / "b.png"
        other_size = self.slides / "c.png"
        make_image(first, header="navy", reveals=2)
        make_image(second, header="navy", reveals=1)
        make_image(other_size, header="navy", reveals=3, size=(400, 220))

        self.assertFalse(import_deck.is_additive_reveal(first, second))
        self.assertFalse(import_deck.is_additive_reveal(first, first))
        self.assertFalse(import_deck.is_additive_reveal(first, other_size))

    def test_heuristic_splits_more_than_eight_overlays(self) -> None:
        make_pdf(self.pdf, count=10)
        make_slides(self.slides, count=10, additive=True)
        overlay_notes = "\n".join(
            rf"\note<{number}>{{Narration for stage {number}.}}"
            for number in range(1, 11)
        )
        self.tex.write_text(
            "\\begin{frame}\n" + overlay_notes + "\n\\end{frame}",
            encoding="utf-8",
        )

        code, stdout, stderr = self.run_cli(
            self.pdf,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
            "--tex",
            self.tex,
            "--group-overlays",
        )

        self.assertEqual(code, 0, stderr)
        self.assertIn("additive-reveal heuristic", stdout)
        self.assertIn("10 overlay pages", stderr)
        self.assertIn("8 stages", stderr)

        lesson, path = self.load_lesson()
        self.assertEqual(len(lesson["beats"]), 2)
        first, second = lesson["beats"]
        self.assertEqual(first["s8_image"], "slides/slide-008.png")
        self.assertNotIn("s9_image", first)
        self.assertEqual(second["s1_image"], "slides/slide-009.png")
        self.assertEqual(second["s2_image"], "slides/slide-010.png")
        self.assertEqual(second["s1_en"], "Narration for stage 9.")
        self.assertEqual(second["s2_en"], "Narration for stage 10.")
        self.assertEqual(lesson["duration_target_s"], 30)
        self.assert_valid(lesson, path)

    def test_no_overlay_groups_reports_fallback(self) -> None:
        make_pdf(self.pdf, labels=["1", "2", "3"])
        make_slides(self.slides)

        code, stdout, stderr = self.run_cli(
            self.pdf,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
            "--tex",
            self.tex,
            "--group-overlays",
        )

        self.assertEqual(code, 0, stderr)
        self.assertIn("No overlay groups were detected", stdout)
        self.assertIn("one page per beat", stdout)
        lesson, path = self.load_lesson()
        self.assertEqual(len(lesson["beats"]), 3)
        for beat in lesson["beats"]:
            self.assertIn("image", beat)
            self.assertNotIn("s1_image", beat)
        self.assert_valid(lesson, path)

    def test_overlays_without_grouping_keep_individual_beats(self) -> None:
        make_pdf(self.pdf, count=3, labels=["1", "1", "2"])
        make_slides(self.slides)
        self.tex.write_text(
            r"""
\begin{frame}
  \note{Initial explanation.}
  \note<2>{Additional explanation.}
\end{frame}
\begin{frame}
  \note{Separate explanation.}
\end{frame}
""",
            encoding="utf-8",
        )

        code, _, stderr = self.run_cli(
            self.pdf,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
            "--tex",
            self.tex,
        )
        self.assertEqual(code, 0, stderr)
        lesson, path = self.load_lesson()
        self.assertEqual(
            [beat["en"] for beat in lesson["beats"]],
            [
                "Initial explanation.",
                "Additional explanation.",
                "Separate explanation.",
            ],
        )
        self.assert_valid(lesson, path)

    def test_xlsx_companion_export_and_merge(self) -> None:
        make_slides(self.slides)
        with patch.object(
            xlsx_lesson,
            "export_lesson",
            wraps=xlsx_lesson.export_lesson,
        ) as export:
            code, _, stderr = self.run_cli(
                self.pptx,
                "--out",
                self.out,
                "--slides-dir",
                self.slides,
                "--xlsx",
            )

        self.assertEqual(code, 0, stderr)
        export.assert_called_once()
        lesson, yaml_path = self.load_lesson()
        workbook_path = self.out / "MY-DECK.xlsx"
        self.assertTrue(workbook_path.is_file())

        workbook = openpyxl.load_workbook(workbook_path, read_only=True)
        try:
            values = [
                value
                for sheet in workbook.worksheets
                for row in sheet.iter_rows(values_only=True)
                for value in row
                if value is not None
            ]
        finally:
            workbook.close()

        self.assertIn("deck_slide", values)
        self.assertIn("image", values)
        self.assertIn("slides/slide-001.png", values)

        merged, _ = xlsx_lesson.merge_lesson(lesson, workbook_path)
        self.assertEqual(merged["id"], lesson["id"])
        self.assertEqual(merged["languages"], lesson["languages"])
        self.assertEqual(merged["beats"], lesson["beats"])
        self.assert_valid(merged, yaml_path)

    def test_languages_canonical_order_and_missing_translation(self) -> None:
        make_slides(self.slides)
        code, _, stderr = self.run_cli(
            self.pptx,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
            "--languages",
            "zh,en",
        )

        self.assertEqual(code, 0, stderr)
        lesson, path = self.load_lesson()
        self.assertEqual(lesson["languages"], ["en", "zh"])
        self.assertEqual(lesson["title_en"], "Synthetic PowerPoint Lecture")
        self.assertEqual(lesson["title_zh"], lesson["title_en"])
        self.assertNotIn("title_zh_hk", lesson)

        for beat in lesson["beats"]:
            self.assertTrue(beat["en"])
            self.assertEqual(beat["zh"], "")
            self.assertNotIn("zh_hk", beat)
        self.assertIn("Missing narration", stderr)
        self.assertTrue(validate.validate(lesson, source=path))

        for beat in lesson["beats"]:
            beat["zh"] = "教師提供的旁白。"
        self.assert_valid(lesson, path)

    def test_explicit_notes_language_and_unicode_title(self) -> None:
        make_slides(self.slides)

        code, _, stderr = self.run_cli(
            self.pptx,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
            "--languages",
            "zh_hk,zh,en",
            "--notes-lang",
            "zh_hk",
            "--title",
            "統計學門",
        )

        self.assertEqual(code, 0, stderr)
        lesson, path = self.load_lesson()
        self.assertEqual(lesson["languages"], ["en", "zh", "zh_hk"])
        for language in lesson["languages"]:
            self.assertEqual(lesson[f"title_{language}"], "統計學門")
        self.assertIn("統計學門", path.read_text(encoding="utf-8"))
        for beat in lesson["beats"]:
            self.assertTrue(beat["zh_hk"])
            self.assertEqual(beat["zh"], "")
            self.assertEqual(beat["en"], "")

    def test_invalid_cli_options_are_rejected(self) -> None:
        make_slides(self.slides)
        for arguments in (
            ("--languages", "en,fr"),
            ("--languages", "en,,zh"),
            ("--languages", ""),
            ("--languages", "en", "--notes-lang", "zh"),
            ("--id", "../bad"),
            ("--id", "bad id"),
            ("--seconds", "0"),
            ("--seconds", "-3"),
            ("--dpi", "0"),
            ("--pdf", str(self.pdf)),
        ):
            with self.subTest(arguments=arguments):
                code, _, stderr = self.run_cli(
                    self.pdf,
                    "--out",
                    self.out,
                    "--slides-dir",
                    self.slides,
                    *arguments,
                )
                self.assertNotEqual(code, 0)
                self.assertTrue(stderr)
                self.assertFalse(self.out.exists())

    def test_default_directory_title_id_and_force(self) -> None:
        make_slides(self.slides)
        source = self.root / "intro to-statistics.pdf"
        make_pdf(source, title="")

        code, _, stderr = self.run_cli(
            source,
            "--slides-dir",
            self.slides,
            "--tex",
            self.tex,
        )
        self.assertEqual(code, 0, stderr)

        directory = self.root / "INTRO-TO-STATISTICS"
        lesson, path = self.load_lesson("INTRO-TO-STATISTICS", directory)
        self.assertEqual(lesson["title_en"], "intro to statistics")
        self.assert_valid(lesson, path)
        previous = path.read_bytes()

        code, _, stderr = self.run_cli(
            source,
            "--slides-dir",
            self.slides,
            "--tex",
            self.tex,
            "--title",
            "Replacement title",
        )
        self.assertEqual(code, 1)
        self.assertIn("--force", stderr)
        self.assertEqual(path.read_bytes(), previous)

        code, _, stderr = self.run_cli(
            source,
            "--slides-dir",
            self.slides,
            "--tex",
            self.tex,
            "--title",
            "Replacement title",
            "--force",
        )
        self.assertEqual(code, 0, stderr)
        updated, _ = self.load_lesson("INTRO-TO-STATISTICS", directory)
        self.assertEqual(updated["title_en"], "Replacement title")

    def test_quiet_suppresses_progress_but_not_missing_notes(self) -> None:
        make_slides(self.slides)
        code, stdout, stderr = self.run_cli(
            self.pdf,
            "--out",
            self.out,
            "--slides-dir",
            self.slides,
            "--quiet",
        )
        self.assertEqual(code, 0)
        self.assertEqual(stdout, "")
        self.assertIn("Missing narration", stderr)

    def test_beat_number_width_and_theme(self) -> None:
        groups = [
            import_deck.PageGroup((index,), index)
            for index in range(100)
        ]
        lesson, missing = import_deck.build_lesson(
            lesson_id="LARGE-DECK",
            title="Large deck",
            languages=["en"],
            notes_lang="en",
            seconds=10,
            theme="example-theme",
            groups=groups,
            notes=[],
        )
        self.assertEqual(lesson["theme"], "example-theme")
        self.assertEqual(lesson["beats"][0]["id"], "slide-001")
        self.assertEqual(lesson["beats"][-1]["id"], "slide-100")
        self.assertEqual(lesson["duration_target_s"], 1000)
        self.assertEqual(len(missing), 100)

    @unittest.skipUnless(
        shutil.which("pdftoppm"),
        "Poppler pdftoppm is not installed",
    )
    def test_real_pdftoppm_integration(self) -> None:
        executable = shutil.which("pdftoppm")
        self.assertIsNotNone(executable)
        assert executable is not None

        with patch.dict(os.environ, {"VF_PDFTOPPM": executable}):
            code, _, stderr = self.run_cli(
                self.pdf,
                "--out",
                self.out,
                "--tex",
                self.tex,
            )

        self.assertEqual(code, 0, stderr)
        lesson, path = self.load_lesson()
        self.assertEqual(len(lesson["beats"]), 3)
        self.assert_valid(lesson, path)

        for beat in lesson["beats"]:
            image_path = self.out / beat["image"]
            with Image.open(image_path) as image:
                self.assertEqual(image.format, "PNG")
                self.assertEqual(image.height, 1080)
                self.assertGreater(image.width, image.height)
                extrema = image.getextrema()
                self.assertTrue(any(low != high for low, high in extrema))

    def test_diagnostics_deck_tools_are_optional(self) -> None:
        with patch.object(
            diagnose,
            "_deck_import_tools",
            return_value={"pdftoppm": None, "soffice": None},
        ):
            unavailable = diagnose.collect_diagnostics()

        with patch.object(
            diagnose,
            "_deck_import_tools",
            return_value={
                "pdftoppm": "mock-pdftoppm",
                "soffice": "mock-soffice",
            },
        ):
            available = diagnose.collect_diagnostics()

        self.assertIn("deck_import", unavailable)
        self.assertIn("pdftoppm", unavailable["deck_import"])
        self.assertIn("soffice", unavailable["deck_import"])
        self.assertEqual(available["ok"], unavailable["ok"])
        self.assertEqual(
            available["deck_import"]["pdftoppm"],
            "mock-pdftoppm",
        )

    def test_diagnostics_respect_tool_environment_overrides(self) -> None:
        with patch.dict(
            os.environ,
            {
                "VF_PDFTOPPM": "custom-pdftoppm",
                "VF_SOFFICE": "custom-soffice",
                "VF_LATEX": "custom-latex",
            },
        ):
            tools = diagnose._deck_import_tools()

        self.assertEqual(tools["pdftoppm"], "custom-pdftoppm")
        self.assertEqual(tools["soffice"], "custom-soffice")
        self.assertEqual(tools["VF_LATEX"], "custom-latex")

    def test_diagnostics_report_optional_deck_dependencies(self) -> None:
        versions = {"pypdfium2": "5.16.0", "PyMuPDF": None}
        with (
            patch.object(diagnose, "_package_version", side_effect=versions.get),
            patch.object(diagnose, "_powerpoint_installation", return_value="COM"),
            patch.object(shutil, "which", side_effect=lambda name: f"mock-{name}"),
        ):
            tools = diagnose._deck_import_tools()

        self.assertEqual(tools["pypdfium2"], "5.16.0")
        self.assertIsNone(tools["pymupdf"])
        self.assertEqual(tools["powerpoint"], "COM")
        self.assertIsNone(tools["VF_LATEX"])
        for engine in import_deck.LATEX_ENGINES:
            self.assertEqual(tools[engine], f"mock-{engine}")
        self.assertEqual(tools["pdftoppm"], "mock-pdftoppm")
        self.assertEqual(tools["soffice"], "mock-soffice")

    def test_existing_lesson_still_validates(self) -> None:
        path = REPO_ROOT / "lessons" / "STAT" / "STAT-M01-T02-MEAN.yaml"
        self.assertTrue(path.is_file(), f"Regression lesson not found: {path}")
        lesson = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.assertEqual(validate.validate(lesson, source=path), [])


class ImportDeckSecurityTests(unittest.TestCase):
    def test_compile_tex_refuses_write18_and_piped_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work"
            work.mkdir()
            for name, body in (
                ("w18.tex", r"\documentclass{beamer}\begin{document}\write18{echo hi}\end{document}"),
                ("pipe.tex", r"\documentclass{beamer}\begin{document}\input{|id}\end{document}"),
            ):
                tex = root / name
                tex.write_text(body, encoding="utf-8")
                with (
                    self.subTest(case=name),
                    patch.object(shutil, "which", return_value="pdflatex"),
                    patch.object(import_deck, "_run") as run,
                ):
                    with self.assertRaisesRegex(import_deck.ImportDeckError, "Refusing to compile"):
                        import_deck.compile_tex(tex, work, engine="pdflatex")
                    run.assert_not_called()

    def test_compile_tex_ignores_commented_write18(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work"
            work.mkdir()
            tex = root / "safe.tex"
            tex.write_text(
                "% \\write18{echo hi}\n\\documentclass{beamer}\\begin{document}\\end{document}\n",
                encoding="utf-8",
            )

            def fake_run(command: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> None:
                output = Path(command[4].removeprefix("-output-directory="))
                make_pdf(output / "safe.pdf")

            with (
                patch.object(shutil, "which", return_value="pdflatex"),
                patch.object(import_deck, "_run", side_effect=fake_run) as run,
            ):
                pdf = import_deck.compile_tex(tex, work, engine="pdflatex")
            self.assertTrue(pdf.is_file())
            self.assertEqual(run.call_count, 2)

    def test_run_timeout_raises_import_deck_error(self) -> None:
        with patch.object(
            subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(cmd=["pdflatex"], timeout=5),
        ):
            with self.assertRaisesRegex(import_deck.ImportDeckError, "timed out after 5s"):
                import_deck._run(["pdflatex"], timeout=5)

    def test_pptx_xml_rejects_doctype_and_oversized_part(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_dtd = Path(tmp) / "dtd.pptx"
            with zipfile.ZipFile(bad_dtd, "w") as archive:
                archive.writestr(
                    "docProps/core.xml",
                    '<!DOCTYPE foo [<!ENTITY x "boom">]><core/>',
                )
            with zipfile.ZipFile(bad_dtd) as archive:
                with self.assertRaisesRegex(import_deck.ImportDeckError, "Unsafe XML declaration"):
                    import_deck._xml(archive, "docProps/core.xml")

            huge = Path(tmp) / "huge.pptx"
            with zipfile.ZipFile(huge, "w") as archive:
                archive.writestr("docProps/core.xml", "<core>" + ("a" * 64) + "</core>")
            with zipfile.ZipFile(huge) as archive, patch.object(import_deck, "MAX_PPTX_XML_BYTES", 32):
                with self.assertRaisesRegex(import_deck.ImportDeckError, "exceeds size limit"):
                    import_deck._xml(archive, "docProps/core.xml")


if __name__ == "__main__":
    unittest.main()
