r"""Import a PDF or PowerPoint deck as an editable Video Factory lesson.

Examples:
    python factory/import_deck.py lecture.pdf --tex lecture.tex
    python factory/import_deck.py lecture.pdf --group-overlays --xlsx
    python factory/import_deck.py lecture.pptx --slides-dir exported
    python factory/import_deck.py lecture.pptx --pdf exported.pdf --languages en,zh

Overlay detection, when requested, uses these strategies in order:

1. Group consecutive identical PDF /PageLabels. Optional pypdf supports
   complex PDF structures; a stdlib fallback handles simple /Nums trees.
2. If labels produced no groups, compare consecutive rendered slides using
   a conservative additive-reveal heuristic. Require an almost unchanged
   header and predominantly background-to-foreground pixel changes.
3. If neither method finds groups, retain one page per beat.

Groups larger than eight pages are split into consecutive beats because
deck_slide supports at most eight staged images.

PPTX metadata and speaker notes are read using zipfile and ElementTree.
PDF rasterization prefers Poppler's pdftoppm, with optional pypdfium2 and
PyMuPDF fallbacks. None of these external tools or optional Python packages
is needed to import a deck with --slides-dir.

Narration is never generated. Missing speech is deliberately left empty
so that teachers can complete the YAML or companion Excel workbook.
"""

from __future__ import annotations

import argparse
import importlib
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import unquote
from xml.etree import ElementTree as ET

import yaml
from PIL import Image, ImageChops

import validate
import xlsx_lesson

LANGUAGES = ("en", "zh", "zh_hk")
MAX_STAGES = 8
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
LESSON_ID_RE = re.compile(r"[A-Za-z0-9_-]+")
NUMBER_RE = re.compile(r"(\d+)")

P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
DC_NS = "http://purl.org/dc/elements/1.1/"

FRAME_RE = re.compile(
    r"\\begin\s*\{frame\}(.*?)\\end\s*\{frame\}",
    re.DOTALL,
)
FRAME_COMMAND_RE = re.compile(
    r"\\frame(?![A-Za-z])\s*(?:<[^>]*>\s*)?(?:\[[^\]]*\]\s*)*\{"
)
NOTE_RE = re.compile(
    r"\\note(?![A-Za-z])\s*"
    r"(?:<(?P<overlay>[^>]*)>\s*)?"
    r"(?:\[[^\]]*\]\s*)?"
    r"(?:<(?P<overlay_after>[^>]*)>\s*)?\{"
)


class ImportDeckError(Exception):
    """An actionable deck import error."""


@dataclass
class FrameNotes:
    """Narration belonging to one source frame."""

    text: str = ""
    overlays: dict[int, str] = field(default_factory=dict)


@dataclass(frozen=True)
class PageGroup:
    """Zero-based source pages and their original frame position."""

    pages: tuple[int, ...]
    frame: int
    offset: int = 0


def natural_key(path: str | Path) -> tuple[tuple[int, int | str], ...]:
    """Sort slide-2 before slide-10, including mixed numeric filenames."""
    name = str(path).casefold()
    parts: list[tuple[int, int | str]] = []
    for token in NUMBER_RE.split(name):
        if token.isdigit():
            parts.append((0, int(token)))
        else:
            parts.append((1, token))
    return tuple(parts)


def find_tool(env_name: str, *names: str) -> str | None:
    """Resolve an explicit tool override before searching PATH."""
    override = os.environ.get(env_name, "").strip()
    if override:
        return override
    for name in names:
        executable = shutil.which(name)
        if executable:
            return executable
    return None


def _run(command: list[str]) -> None:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            creationflags=flags,
        )
    except OSError as exc:
        raise ImportDeckError(f"Could not run {command[0]}: {exc}") from exc

    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise ImportDeckError(
            f"{command[0]} exited with status {result.returncode}: "
            f"{detail or 'no diagnostic output'}"
        )


def _optional_module(name: str) -> Any:
    """Load an optional dependency only when its functionality is needed."""
    try:
        return importlib.import_module(name)
    except (ImportError, OSError):
        return None


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a positive integer") from exc
    if number <= 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def parse_languages(value: str) -> list[str]:
    requested = [item.strip() for item in value.split(",")]
    invalid = [item for item in requested if item not in LANGUAGES]
    if invalid:
        raise ImportDeckError(
            "Invalid --languages value. Use a comma-separated subset of "
            "en,zh,zh_hk."
        )
    return [language for language in LANGUAGES if language in requested]


def default_lesson_id(path: Path) -> str:
    value = re.sub(r"[^A-Za-z0-9_-]+", "-", path.stem.upper())
    return value.strip("-_") or "DECK"


def humanize_stem(path: Path) -> str:
    return re.sub(r"[-_\s]+", " ", path.stem).strip() or "Deck"


def _join_text(*parts: str) -> str:
    return "\n\n".join(part.strip() for part in parts if part.strip())


# ---------------------------------------------------------------------------
# PowerPoint metadata and notes
# ---------------------------------------------------------------------------


def _xml(archive: zipfile.ZipFile, name: str) -> ET.Element:
    try:
        return ET.fromstring(archive.read(name))
    except (KeyError, ET.ParseError) as exc:
        raise ImportDeckError(f"Invalid PPTX XML part {name}: {exc}") from exc


def _relationships(
    archive: zipfile.ZipFile,
    part: str,
) -> dict[str, tuple[str, str]]:
    folder, filename = posixpath.split(part)
    rels_name = posixpath.join(folder, "_rels", filename + ".rels")
    if rels_name not in archive.namelist():
        return {}

    root = _xml(archive, rels_name)
    result: dict[str, tuple[str, str]] = {}
    for rel in root:
        if rel.get("TargetMode") == "External":
            continue
        rel_id = rel.get("Id", "")
        rel_type = rel.get("Type", "")
        target = unquote(rel.get("Target", "")).replace("\\", "/")
        if not rel_id or not target:
            continue
        if target.startswith("/"):
            resolved = posixpath.normpath(target.lstrip("/"))
        else:
            resolved = posixpath.normpath(posixpath.join(folder, target))
        if resolved == ".." or resolved.startswith("../"):
            continue
        result[rel_id] = (rel_type, resolved)
    return result


def _pptx_slide_order(archive: zipfile.ZipFile) -> list[str]:
    names = set(archive.namelist())
    presentation = "ppt/presentation.xml"
    ordered: list[str] = []

    if presentation in names:
        root = _xml(archive, presentation)
        relationships = _relationships(archive, presentation)
        for slide in root.findall(f".//{{{P_NS}}}sldId"):
            rel_id = slide.get(f"{{{R_NS}}}id", "")
            rel_type, target = relationships.get(rel_id, ("", ""))
            if rel_type.endswith("/slide") and target in names:
                ordered.append(target)

    if ordered:
        return ordered

    return sorted(
        (
            name
            for name in names
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        ),
        key=natural_key,
    )


def _notes_text(root: ET.Element) -> str:
    paragraphs: list[str] = []
    for shape in root.iter(f"{{{P_NS}}}sp"):
        placeholder = shape.find(f".//{{{P_NS}}}ph")
        if placeholder is not None and placeholder.get("type") == "sldNum":
            continue

        for paragraph in shape.iter(f"{{{A_NS}}}p"):
            fragments: list[str] = []
            for node in paragraph.iter():
                if node.tag == f"{{{A_NS}}}t":
                    fragments.append(node.text or "")
                elif node.tag == f"{{{A_NS}}}br":
                    fragments.append("\n")
            text = "".join(fragments).strip()
            if text:
                paragraphs.append(text)

    return "\n".join(paragraphs)


def read_pptx(path: Path) -> tuple[str, list[FrameNotes]]:
    """Read the deck title and notes in presentation order."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            title = ""
            if "docProps/core.xml" in names:
                core = _xml(archive, "docProps/core.xml")
                title = (core.findtext(f".//{{{DC_NS}}}title") or "").strip()

            slides = _pptx_slide_order(archive)
            if not slides:
                raise ImportDeckError("No slides found in the PPTX presentation.")

            notes: list[FrameNotes] = []
            for slide in slides:
                text = ""
                for rel_type, target in _relationships(archive, slide).values():
                    if rel_type.endswith("/notesSlide") and target in names:
                        text = _notes_text(_xml(archive, target))
                        break
                notes.append(FrameNotes(text=text))
            return title, notes
    except zipfile.BadZipFile as exc:
        raise ImportDeckError(f"Invalid PPTX archive: {path}") from exc


def convert_pptx(path: Path, work: Path) -> Path:
    soffice = find_tool("VF_SOFFICE", "soffice", "libreoffice")
    if not soffice:
        raise ImportDeckError(
            "LibreOffice was not found. Install LibreOffice and put soffice "
            "on PATH, set VF_SOFFICE, or pass --pdf <exported.pdf> or "
            "--slides-dir <png_dir>."
        )

    profile = work / "libreoffice-profile"
    profile.mkdir(parents=True, exist_ok=True)
    output = work / "converted"
    output.mkdir(parents=True, exist_ok=True)

    _run(
        [
            soffice,
            f"-env:UserInstallation={profile.resolve().as_uri()}",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            str(output.resolve()),
            str(path.resolve()),
        ]
    )

    pdf = output / f"{path.stem}.pdf"
    if not pdf.is_file():
        raise ImportDeckError(
            "LibreOffice did not produce a PDF. Export the presentation "
            "manually and pass --pdf <exported.pdf> or --slides-dir <png_dir>."
        )
    return pdf


# ---------------------------------------------------------------------------
# PDF metadata and page labels
# ---------------------------------------------------------------------------


def _pdf_reader(path: Path) -> Any:
    module = _optional_module("pypdf")
    if module is None:
        return None
    return module.PdfReader(str(path), strict=False)


def _pdf_string(token: bytes) -> str:
    if token.startswith(b"<"):
        raw_hex = re.sub(rb"\s+", b"", token[1:-1])
        if len(raw_hex) % 2:
            raw_hex += b"0"
        try:
            raw = bytes.fromhex(raw_hex.decode("ascii"))
        except ValueError:
            return ""
    else:
        data = token[1:-1]

        def replace_escape(match: re.Match[bytes]) -> bytes:
            escaped = match.group(1)
            if re.fullmatch(rb"[0-7]{1,3}", escaped):
                return bytes([int(escaped, 8) & 255])
            return {
                b"n": b"\n",
                b"r": b"\r",
                b"t": b"\t",
                b"b": b"\b",
                b"f": b"\f",
                b"\n": b"",
                b"\r": b"",
                b"\r\n": b"",
            }.get(escaped, escaped)

        raw = re.sub(
            rb"\\([0-7]{1,3}|\r\n|.)",
            replace_escape,
            data,
            flags=re.DOTALL,
        )

    if raw.startswith((b"\xfe\xff", b"\xff\xfe")):
        return raw.decode("utf-16", errors="replace").strip()
    try:
        return raw.decode("utf-8").strip()
    except UnicodeDecodeError:
        return raw.decode("latin-1").strip()


PDF_STRING = rb"(?:\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>)"


def _pdf_objects(data: bytes) -> dict[tuple[int, int], bytes]:
    return {
        (int(match.group(1)), int(match.group(2))): match.group(3)
        for match in re.finditer(
            rb"(?m)^\s*(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj\b",
            data,
            re.DOTALL,
        )
    }


def pdf_title(path: Path) -> str:
    try:
        reader = _pdf_reader(path)
        if reader is not None and reader.metadata:
            title = reader.metadata.title
            if title and str(title).strip():
                return str(title).strip()
    except Exception:
        # Metadata is optional; malformed or unsupported PDFs may still render.
        pass

    data = path.read_bytes()
    info = re.search(rb"/Info\s+(\d+)\s+(\d+)\s+R\b", data)
    if info:
        objects = _pdf_objects(data)
        data = objects.get((int(info.group(1)), int(info.group(2))), b"")

    match = re.search(rb"/Title\s*(" + PDF_STRING + rb")", data, re.DOTALL)
    return _pdf_string(match.group(1)) if match else ""


def _roman(number: int) -> str:
    parts: list[str] = []
    for value, symbol in (
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    ):
        count, number = divmod(number, value)
        parts.append(symbol * count)
    return "".join(parts)


def _label_number(number: int, style: str) -> str:
    if style == "D":
        return str(number)
    if style in {"R", "r"}:
        value = _roman(number)
        return value if style == "R" else value.lower()
    if style in {"A", "a"}:
        repeat, index = divmod(number - 1, 26)
        letter = chr(ord("A") + index)
        value = letter * (repeat + 1)
        return value if style == "A" else value.lower()
    return ""


def _simple_pdf_labels(data: bytes, count: int) -> list[str] | None:
    """Read simple, uncompressed /PageLabels /Nums trees without a PDF SDK."""
    marker = re.search(rb"/PageLabels\b\s*", data)
    if not marker:
        return None

    objects = _pdf_objects(data)
    tree = data[marker.end() :]
    reference = re.match(rb"(\d+)\s+(\d+)\s+R\b", tree)
    if reference:
        tree = objects.get(
            (int(reference.group(1)), int(reference.group(2))),
            b"",
        )

    nums = re.search(rb"/Nums\s*\[(.*?)\]", tree, re.DOTALL)
    if not nums:
        return None

    entries: list[tuple[int, str, str, int]] = []
    entry_re = re.compile(
        rb"(\d+)\s+(?:(<<.*?>>)|(\d+)\s+(\d+)\s+R\b)",
        re.DOTALL,
    )
    for entry in entry_re.finditer(nums.group(1)):
        index = int(entry.group(1))
        body = entry.group(2)
        if body is None:
            body = objects.get(
                (int(entry.group(3)), int(entry.group(4))),
                b"",
            )
        if not body:
            return None

        prefix_match = re.search(
            rb"/P\b\s*(" + PDF_STRING + rb")",
            body,
            re.DOTALL,
        )
        prefix = _pdf_string(prefix_match.group(1)) if prefix_match else ""
        style_match = re.search(rb"/S\s*/([DRrAa])\b", body)
        style = style_match.group(1).decode("ascii") if style_match else ""
        start_match = re.search(rb"/St\s+(\d+)", body)
        start = int(start_match.group(1)) if start_match else 1
        if not 1 <= start <= 100000:
            return None
        entries.append((index, prefix, style, start))

    entries.sort()
    if not entries or entries[0][0] != 0:
        return None

    labels: list[str] = []
    position = 0
    for page in range(count):
        while (
            position + 1 < len(entries)
            and entries[position + 1][0] <= page
        ):
            position += 1
        index, prefix, style, start = entries[position]
        labels.append(prefix + _label_number(start + page - index, style))
    return labels


def pdf_page_labels(path: Path, count: int) -> list[str] | None:
    try:
        reader = _pdf_reader(path)
        if reader is not None:
            root = reader.trailer["/Root"]
            if "/PageLabels" in root:
                labels = [str(value) for value in reader.page_labels]
                if len(labels) == count:
                    return labels
    except Exception:
        # Fall back when pypdf cannot decode this particular number tree.
        pass

    return _simple_pdf_labels(path.read_bytes(), count)


# ---------------------------------------------------------------------------
# Rasterization
# ---------------------------------------------------------------------------


def _save_png(source: Path, destination: Path) -> None:
    try:
        with Image.open(source) as image:
            image.load()
            if image.mode in {"RGB", "RGBA", "L", "LA", "P"}:
                image.save(destination, format="PNG")
            else:
                converted = image.convert("RGB")
                try:
                    converted.save(destination, format="PNG")
                finally:
                    converted.close()
    except (OSError, ValueError) as exc:
        raise ImportDeckError(f"Cannot read slide image {source}: {exc}") from exc


def _rasterize_pdfium(
    module: Any,
    pdf: Path,
    output: Path,
    dpi: int | None,
) -> list[Path]:
    paths: list[Path] = []
    document = module.PdfDocument(str(pdf))
    try:
        for index in range(len(document)):
            page = document[index]
            try:
                scale = dpi / 72 if dpi is not None else 1080 / page.get_height()
                bitmap = page.render(scale=scale)
                try:
                    image = bitmap.to_pil()
                    try:
                        path = output / f"page-{index + 1}.png"
                        image.save(path, format="PNG")
                        paths.append(path)
                    finally:
                        image.close()
                finally:
                    bitmap.close()
            finally:
                page.close()
    finally:
        document.close()
    return paths


def _rasterize_fitz(
    module: Any,
    pdf: Path,
    output: Path,
    dpi: int | None,
) -> list[Path]:
    paths: list[Path] = []
    with module.open(str(pdf)) as document:
        for index, page in enumerate(document):
            scale = dpi / 72 if dpi is not None else 1080 / page.rect.height
            pixmap = page.get_pixmap(
                matrix=module.Matrix(scale, scale),
                alpha=False,
            )
            path = output / f"page-{index + 1}.png"
            pixmap.save(str(path))
            paths.append(path)
    return paths


def rasterize_pdf(
    pdf: Path,
    output: Path,
    dpi: int | None = None,
) -> list[Path]:
    """Rasterize a PDF into a temporary directory in natural page order."""
    output.mkdir(parents=True, exist_ok=True)
    tool = find_tool("VF_PDFTOPPM", "pdftoppm")

    if tool:
        command = [tool, "-png"]
        if dpi is None:
            command.extend(["-scale-to-x", "-1", "-scale-to-y", "1080"])
        else:
            command.extend(["-r", str(dpi)])
        command.extend([str(pdf.resolve()), str((output / "page").resolve())])
        _run(command)
        paths = sorted(output.glob("page-*.png"), key=natural_key)
    else:
        pdfium = _optional_module("pypdfium2")
        fitz = None
        if pdfium is None:
            fitz = _optional_module("pymupdf")
            if fitz is None:
                fitz = _optional_module("fitz")
            if fitz is not None and not all(
                hasattr(fitz, attr) for attr in ("open", "Matrix")
            ):
                fitz = None

        try:
            if pdfium is not None:
                paths = _rasterize_pdfium(pdfium, pdf, output, dpi)
            elif fitz is not None:
                paths = _rasterize_fitz(fitz, pdf, output, dpi)
            else:
                raise ImportDeckError(
                    "PDF rendering requires pdftoppm. Install poppler-utils "
                    "on Linux, run 'brew install poppler' on macOS, or install "
                    "Poppler on Windows and add its bin directory to PATH. "
                    "Alternatively set VF_PDFTOPPM, install pypdfium2 or "
                    "PyMuPDF, or pass --slides-dir <png_dir>."
                )
        except ImportDeckError:
            raise
        except Exception as exc:
            raise ImportDeckError(f"Could not render PDF {pdf}: {exc}") from exc

    if not paths:
        raise ImportDeckError(f"No slide images were rendered from {pdf}.")
    return paths


def _slide_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        raise ImportDeckError(f"Slide image directory not found: {directory}")
    files = sorted(
        (
            path
            for path in directory.iterdir()
            if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
        ),
        key=lambda path: (natural_key(path.name), path.name),
    )
    if not files:
        raise ImportDeckError(
            f"No PNG or JPEG slide images found in {directory}."
        )
    return files


# ---------------------------------------------------------------------------
# Beamer notes
# ---------------------------------------------------------------------------


def _strip_tex_comments(text: str) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        for index, character in enumerate(line):
            if character != "%":
                continue
            backslashes = 0
            cursor = index - 1
            while cursor >= 0 and line[cursor] == "\\":
                backslashes += 1
                cursor -= 1
            if backslashes % 2 == 0:
                line = line[:index]
                break
        lines.append(line)
    return "\n".join(lines)


def _balanced_body(text: str, opening: int) -> tuple[str, int]:
    """Return the body and position just after a balanced opening brace."""
    depth = 1
    cursor = opening + 1
    while cursor < len(text):
        char = text[cursor]
        if char == "\\":
            cursor += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[opening + 1 : cursor], cursor + 1
        cursor += 1
    raise ImportDeckError("Unbalanced braces in the companion Beamer .tex file.")


def _clean_note(text: str) -> str:
    text = re.sub(r"\\(?:quad|qquad|enspace)\b", " ", text)
    text = re.sub(r"\\[,;:! ]", " ", text)
    text = text.replace(r"\%", "%").replace(r"\&", "&")
    text = text.replace(r"\_", "_").replace(r"\#", "#")
    text = text.replace("~", " ")
    text = re.sub(r"\\\\(?:\[[^\]]*\])?", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*\n\s*", "\n\n", text)
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)
    return text.strip()


def _overlay_numbers(spec: str) -> list[int]:
    """Handle explicit overlay numbers, comma lists, and finite ranges.

    An open-ended specification such as <2-> starts narration at stage 2
    rather than repeating the narration on every subsequent stage.
    """
    result: list[int] = []
    for part in spec.split(","):
        match = re.fullmatch(r"\s*(\d+)(?:-(\d*))?\s*", part)
        if not match:
            continue
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else start
        if 1 <= start <= end <= 10000:
            result.extend(range(start, end + 1))
    return list(dict.fromkeys(result))


def _extract_notes(text: str) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    cursor = 0
    while match := NOTE_RE.search(text, cursor):
        body, cursor = _balanced_body(text, match.end() - 1)
        spec = match.group("overlay") or match.group("overlay_after") or ""
        result.append((spec, _clean_note(body)))
    return result


def _frame_notes(text: str) -> FrameNotes:
    frame = FrameNotes()
    for spec, note in _extract_notes(text):
        numbers = _overlay_numbers(spec)
        if not numbers:
            frame.text = _join_text(frame.text, note)
        else:
            for number in numbers:
                frame.overlays[number] = _join_text(
                    frame.overlays.get(number, ""),
                    note,
                )
    return frame


def parse_beamer_notes(text: str) -> list[FrameNotes]:
    """Parse the common frame and note forms without executing TeX."""
    text = _strip_tex_comments(text)
    blocks = FRAME_RE.findall(text)
    if blocks:
        return [_frame_notes(block) for block in blocks]

    frames: list[FrameNotes] = []
    cursor = 0
    while match := FRAME_COMMAND_RE.search(text, cursor):
        body, cursor = _balanced_body(text, match.end() - 1)
        frames.append(_frame_notes(body))
    if frames:
        return frames

    for spec, note in _extract_notes(text):
        numbers = _overlay_numbers(spec)
        if numbers:
            if not frames:
                frames.append(FrameNotes())
            for number in numbers:
                previous = frames[-1].overlays.get(number, "")
                frames[-1].overlays[number] = _join_text(previous, note)
        else:
            frames.append(FrameNotes(text=note))
    return frames


# ---------------------------------------------------------------------------
# Overlay grouping
# ---------------------------------------------------------------------------


def _rgb_pixel(image: Image.Image, x: int, y: int) -> tuple[int, int, int]:
    pixel = image.getpixel((x, y))
    if isinstance(pixel, tuple) and len(pixel) >= 3:
        return (int(pixel[0]), int(pixel[1]), int(pixel[2]))
    if isinstance(pixel, (int, float)):
        v = int(pixel)
        return (v, v, v)
    return (0, 0, 0)


def _border_background(image: Image.Image) -> tuple[int, int, int]:
    width, height = image.size
    pixels: list[tuple[int, int, int]] = []
    for x in range(width):
        pixels.append(_rgb_pixel(image, x, 0))
        pixels.append(_rgb_pixel(image, x, height - 1))
    for y in range(1, height - 1):
        pixels.append(_rgb_pixel(image, 0, y))
        pixels.append(_rgb_pixel(image, width - 1, y))
    return Counter(pixels).most_common(1)[0][0]


def _max_channel_difference(
    first: Image.Image,
    second: Image.Image,
) -> Image.Image:
    difference = ImageChops.difference(first, second)
    try:
        red, green, blue = difference.split()
        try:
            maximum = ImageChops.lighter(red, green)
            try:
                return ImageChops.lighter(maximum, blue)
            finally:
                maximum.close()
        finally:
            red.close()
            green.close()
            blue.close()
    finally:
        difference.close()


def _threshold(image: Image.Image, threshold: int) -> Image.Image:
    return image.point([0 if value <= threshold else 255 for value in range(256)])


def _is_additive_rgb(first: Image.Image, second: Image.Image) -> bool:
    if first.size != second.size:
        return False

    width, height = first.size
    total = width * height
    header_height = max(1, round(height * 0.18))
    background_color = _border_background(first)

    difference = _max_channel_difference(first, second)
    try:
        header = difference.crop((0, 0, width, header_height))
        try:
            header_changed = sum(header.histogram()[9:])
        finally:
            header.close()
        if header_changed > width * header_height * 0.01:
            return False

        changed = _threshold(difference, 20)
        try:
            changed_count = changed.histogram()[255]
            if not total * 0.0015 <= changed_count <= total * 0.45:
                return False

            background = Image.new("RGB", first.size, background_color)
            try:
                first_diff = _max_channel_difference(first, background)
                second_diff = _max_channel_difference(second, background)
                try:
                    first_foreground = _threshold(first_diff, 20)
                    second_foreground = _threshold(second_diff, 20)
                    try:
                        added = ImageChops.subtract(
                            second_foreground,
                            first_foreground,
                        )
                        try:
                            reveal = ImageChops.multiply(added, changed)
                            try:
                                added_count = reveal.histogram()[255]
                            finally:
                                reveal.close()
                        finally:
                            added.close()
                    finally:
                        first_foreground.close()
                        second_foreground.close()
                finally:
                    first_diff.close()
                    second_diff.close()
            finally:
                background.close()
            return added_count >= changed_count * 0.92
        finally:
            changed.close()
    finally:
        difference.close()


def is_additive_reveal(first: Path, second: Path) -> bool:
    """Test whether the second image conservatively extends the first."""
    with Image.open(first) as source_a, Image.open(second) as source_b:
        if source_a.size != source_b.size:
            return False
        rgb_a = source_a.convert("RGB")
        try:
            rgb_b = source_b.convert("RGB")
            try:
                return _is_additive_rgb(rgb_a, rgb_b)
            finally:
                rgb_b.close()
        finally:
            rgb_a.close()


def _consecutive_groups(
    count: int,
    same_frame: Callable[[int, int], bool],
) -> list[tuple[int, ...]]:
    if not count:
        return []
    groups: list[tuple[int, ...]] = []
    current = [0]
    for index in range(1, count):
        if same_frame(index - 1, index):
            current.append(index)
        else:
            groups.append(tuple(current))
            current = [index]
    groups.append(tuple(current))
    return groups


def detect_groups(
    images: Sequence[Path],
    pdf: Path | None,
    report: Callable[[str], None],
) -> list[tuple[int, ...]]:
    report(
        "Overlay detection: trying consecutive identical PDF /PageLabels, "
        "then the conservative additive-reveal image heuristic."
    )
    labels = pdf_page_labels(pdf, len(images)) if pdf is not None else None
    if labels:
        groups = _consecutive_groups(
            len(images),
            lambda a, b: bool(labels[a]) and labels[a] == labels[b],
        )
        if any(len(group) > 1 for group in groups):
            report("Overlay groups detected using PDF /PageLabels.")
            return groups

    groups = _consecutive_groups(
        len(images),
        lambda a, b: is_additive_reveal(images[a], images[b]),
    )
    if any(len(group) > 1 for group in groups):
        report("Overlay groups detected using the additive-reveal heuristic.")
    else:
        report(
            "No overlay groups were detected; keeping one page per beat."
        )
    return groups


def _chunk_groups(
    groups: Sequence[tuple[int, ...]],
    warn: Callable[[str], None],
) -> list[PageGroup]:
    result: list[PageGroup] = []
    for frame, pages in enumerate(groups):
        if len(pages) > MAX_STAGES:
            warn(
                f"Frame {frame + 1} has {len(pages)} overlay pages; "
                f"splitting into chunks of at most {MAX_STAGES} stages."
            )
        for offset in range(0, len(pages), MAX_STAGES):
            result.append(
                PageGroup(
                    pages=pages[offset : offset + MAX_STAGES],
                    frame=frame,
                    offset=offset,
                )
            )
    return result


def _image_name(index: int) -> str:
    return f"slides/slide-{index + 1:03d}.png"


def _speech_fields(
    group: PageGroup,
    notes: Sequence[FrameNotes],
    languages: Sequence[str],
    notes_lang: str,
    page_aligned: bool,
) -> tuple[dict[str, str], bool]:
    fields: dict[str, str] = {}
    missing = False
    frame = notes[group.frame] if group.frame < len(notes) else FrameNotes()

    if page_aligned:
        page_notes = [
            notes[index].text if index < len(notes) else ""
            for index in group.pages
        ]
        staged = len(group.pages) > 1 and any(page_notes)
        single_text = page_notes[0]
    else:
        page_notes = []
        for position in range(len(group.pages)):
            overlay = group.offset + position + 1
            text = frame.overlays.get(overlay, "")
            if overlay == 1:
                text = _join_text(frame.text, text)
            page_notes.append(text)
        staged = len(group.pages) > 1 and bool(frame.overlays)
        single_text = page_notes[0] if frame.overlays else (
            frame.text if group.offset == 0 else ""
        )

    for language in languages:
        if staged:
            for stage, text in enumerate(page_notes, start=1):
                value = text if language == notes_lang else ""
                fields[f"s{stage}_{language}"] = value
                if not value.strip():
                    missing = True
        else:
            value = single_text if language == notes_lang else ""
            fields[language] = value
            if not value.strip():
                missing = True
    return fields, missing


def build_lesson(
    *,
    lesson_id: str,
    title: str,
    languages: list[str],
    notes_lang: str,
    seconds: int,
    theme: str | None,
    groups: Sequence[PageGroup],
    notes: Sequence[FrameNotes],
    page_aligned: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    beats: list[dict[str, Any]] = []
    missing: list[str] = []
    width = max(2, len(str(len(groups))))

    for index, group in enumerate(groups, start=1):
        beat_id = f"slide-{index:0{width}d}"
        beat: dict[str, Any] = {
            "id": beat_id,
            "visual": "deck_slide",
            "seconds": seconds,
        }
        if len(group.pages) == 1:
            beat["image"] = _image_name(group.pages[0])
        else:
            for stage, page in enumerate(group.pages, start=1):
                beat[f"s{stage}_image"] = _image_name(page)

        speech, incomplete = _speech_fields(
            group,
            notes,
            languages,
            notes_lang,
            page_aligned,
        )
        beat.update(speech)
        if incomplete:
            missing.append(beat_id)
        beats.append(beat)

    lesson: dict[str, Any] = {"id": lesson_id, "languages": languages}
    for language in languages:
        lesson[f"title_{language}"] = title
    lesson["duration_target_s"] = sum(beat["seconds"] for beat in beats)
    if theme is not None:
        lesson["theme"] = theme
    lesson["beats"] = beats
    return lesson, missing


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Import a PDF or PPTX deck as an editable video lesson."
    )
    parser.add_argument("input", type=Path, help="Source .pdf or .pptx deck")
    parser.add_argument("--out", type=Path, help="Output lesson directory")
    parser.add_argument("--id", dest="lesson_id", help="Lesson identifier")
    parser.add_argument("--title", help="Title for all declared languages")
    parser.add_argument("--tex", type=Path, help="Companion Beamer .tex source")
    parser.add_argument(
        "--slides-dir",
        type=Path,
        help="Directory of pre-exported PNG or JPEG slides",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        help="Pre-exported PDF accompanying a PPTX input",
    )
    parser.add_argument("--languages", default="en", help="Subset of en,zh,zh_hk")
    parser.add_argument("--notes-lang", help="Language receiving extracted notes")
    parser.add_argument("--seconds", type=_positive_int, default=15)
    parser.add_argument(
        "--dpi",
        type=_positive_int,
        help="Explicit PDF rasterization DPI (default: scale to 1080px high)",
    )
    parser.add_argument(
        "--group-overlays",
        action="store_true",
        help="Group consecutive overlays into up to eight stages per beat",
    )
    parser.add_argument("--xlsx", action="store_true", help="Export an Excel workbook")
    parser.add_argument("--theme", help="Optional lesson theme")
    parser.add_argument("--force", action="store_true", help="Overwrite existing output")
    parser.add_argument("--quiet", action="store_true", help="Suppress progress messages")
    return parser


def _require_file(path: Path, description: str) -> None:
    if not path.is_file():
        raise ImportDeckError(f"{description} not found: {path}")


def _warn(message: str) -> None:
    print(f"Warning: {message}", file=sys.stderr)


def _check_destinations(
    out: Path,
    files: Sequence[Path],
    force: bool,
) -> None:
    if out.exists() and not out.is_dir():
        raise ImportDeckError(f"Output path is not a directory: {out}")
    slides = out / "slides"
    if slides.exists() and not slides.is_dir():
        raise ImportDeckError(f"Slide output path is not a directory: {slides}")

    for path in files:
        if path.exists():
            if not path.is_file():
                raise ImportDeckError(f"Output path is not a file: {path}")
            if not force:
                raise ImportDeckError(
                    f"Output file already exists: {path}. "
                    "Pass --force to overwrite existing files."
                )


def import_deck(args: argparse.Namespace) -> Path:
    source: Path = args.input
    _require_file(source, "Input deck")
    suffix = source.suffix.lower()
    if suffix not in {".pdf", ".pptx"}:
        raise ImportDeckError("Input must be a .pdf or .pptx file.")

    if args.pdf is not None:
        if suffix != ".pptx":
            raise ImportDeckError("--pdf is only valid with a .pptx input.")
        if args.pdf.suffix.lower() != ".pdf":
            raise ImportDeckError("--pdf must name a .pdf file.")
        _require_file(args.pdf, "Exported PDF")

    if args.tex is not None:
        _require_file(args.tex, "Companion Beamer source")

    lesson_id = (
        args.lesson_id
        if args.lesson_id is not None
        else default_lesson_id(source)
    )
    if not LESSON_ID_RE.fullmatch(lesson_id):
        raise ImportDeckError(
            "Invalid lesson ID. Use only letters, digits, underscores, and hyphens."
        )

    languages = parse_languages(args.languages)
    notes_lang = args.notes_lang if args.notes_lang is not None else languages[0]
    if notes_lang not in languages:
        raise ImportDeckError("--notes-lang must be one of the declared --languages.")

    if args.title is not None and not args.title.strip():
        raise ImportDeckError("--title must not be empty.")
    if args.theme is not None and not args.theme.strip():
        raise ImportDeckError("--theme must not be empty.")

    out: Path = args.out if args.out is not None else source.parent / lesson_id
    yaml_path = out / f"{lesson_id}.yaml"
    xlsx_path = out / f"{lesson_id}.xlsx"

    def report(message: str) -> None:
        if not args.quiet:
            print(message)

    notes: list[FrameNotes] = []
    metadata_title = ""
    pdf: Path | None = None
    if suffix == ".pptx":
        metadata_title, notes = read_pptx(source)
        pdf = args.pdf
    else:
        pdf = source
        if args.title is None:
            metadata_title = pdf_title(source)

    if args.tex is not None:
        notes = parse_beamer_notes(args.tex.read_text(encoding="utf-8-sig"))

    title = (
        args.title.strip()
        if args.title is not None
        else metadata_title or humanize_stem(source)
    )

    with tempfile.TemporaryDirectory(prefix="vf-deck-") as temp:
        work = Path(temp)

        if args.slides_dir is not None:
            report(f"Reading pre-exported slides from {args.slides_dir}")
            images = _slide_files(args.slides_dir)
        else:
            if pdf is None:
                report("Converting PPTX to PDF with LibreOffice...")
                pdf = convert_pptx(source, work)
            report(f"Rasterizing {pdf.name}...")
            images = rasterize_pdf(pdf, work / "rendered", args.dpi)

        if not images:
            raise ImportDeckError("The deck contains no slide images.")

        # Normalize all images before touching the destination. This also
        # allows --slides-dir to point at an existing output slides directory.
        normalized_dir = work / "normalized"
        normalized_dir.mkdir()
        normalized: list[Path] = []
        for index, image in enumerate(images, start=1):
            path = normalized_dir / f"slide-{index:03d}.png"
            _save_png(image, path)
            normalized.append(path)

        report(f"Found {len(normalized)} slide page(s).")

        if args.group_overlays:
            raw_groups = detect_groups(normalized, pdf, report)
        else:
            raw_groups = [(index,) for index in range(len(normalized))]

        page_aligned = (
            len(notes) == len(normalized)
            and len(raw_groups) < len(normalized)
            and not any(note.overlays for note in notes)
        )

        if (
            not args.group_overlays
            and args.tex is not None
            and notes
            and len(notes) < len(normalized)
        ):
            # Keep individual beats, but use frame boundaries if available
            # so frame-level and overlay-specific notes remain aligned.
            inferred = detect_groups(normalized, pdf, lambda _: None)
            if len(inferred) == len(notes):
                groups = [
                    PageGroup((page,), frame, offset)
                    for frame, pages in enumerate(inferred)
                    for offset, page in enumerate(pages)
                ]
            else:
                groups = _chunk_groups(raw_groups, _warn)
                _warn(
                    f"Found {len(notes)} Beamer frames for "
                    f"{len(normalized)} pages; exact frame alignment could "
                    "not be determined. Check the narration assignments."
                )
        else:
            groups = _chunk_groups(raw_groups, _warn)
            if notes and not page_aligned and len(notes) != len(raw_groups):
                _warn(
                    f"Found {len(notes)} source note frames for "
                    f"{len(raw_groups)} detected slide frames. "
                    "Check the narration assignments."
                )

        lesson, missing = build_lesson(
            lesson_id=lesson_id,
            title=title,
            languages=languages,
            notes_lang=notes_lang,
            seconds=args.seconds,
            theme=args.theme,
            groups=groups,
            notes=notes,
            page_aligned=page_aligned,
        )

        destinations = [
            out / _image_name(index) for index in range(len(normalized))
        ]
        files = [yaml_path, *destinations]
        if args.xlsx:
            files.append(xlsx_path)
        _check_destinations(out, files, args.force)

        out.mkdir(parents=True, exist_ok=True)
        (out / "slides").mkdir(exist_ok=True)
        for image, destination in zip(normalized, destinations, strict=True):
            shutil.copyfile(image, destination)

        yaml_path.write_text(
            yaml.safe_dump(
                lesson,
                allow_unicode=True,
                sort_keys=False,
                default_flow_style=False,
                width=100,
            ),
            encoding="utf-8",
        )

        repo_root = Path(__file__).resolve().parents[1]
        try:
            out.resolve().relative_to(repo_root.resolve())
            inside_repo = True
        except (ValueError, OSError):
            inside_repo = False

        errors = validate.validate(lesson, source=yaml_path)
        if not inside_repo:
            repo_path_errors = [
                e for e in errors
                if "deck_slide" in e and ("not found" in e or "stay inside the repo" in e)
            ]
            if repo_path_errors:
                errors = [e for e in errors if e not in repo_path_errors]
                _warn(
                    "Output directory is outside the video-factory repository; "
                    "move it under lessons/ before running factory/validate.py or factory/build.py."
                )

        if args.xlsx:
            xlsx_lesson.export_lesson(lesson, xlsx_path)
            report(f"Wrote {xlsx_path}")

        report(f"Wrote {yaml_path} ({len(groups)} beats).")

        if missing:
            _warn(
                "Missing narration for beat(s): "
                + ", ".join(missing)
                + ". Fill in the empty speech fields in the YAML"
                + (" or Excel workbook." if args.xlsx else ".")
            )

        if errors:
            summary = f"Validation: {len(errors)} error(s)."
            if missing:
                _warn(summary)
                for error in errors:
                    print(f"  {error}", file=sys.stderr)
            else:
                raise ImportDeckError(
                    summary + "\n" + "\n".join(f"  {error}" for error in errors)
                )
        elif missing:
            _warn("Validation: 0 error(s).")
        else:
            report("Validation: 0 error(s).")

    return yaml_path


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2

    try:
        import_deck(args)
    except (ImportDeckError, OSError, ValueError, yaml.YAMLError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
