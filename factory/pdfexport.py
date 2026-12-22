#!/usr/bin/env python3
"""Write slide + caption preview PNGs to frame-sized PDFs for RA review.

Default landscape pages stay 1920×1080. A lesson ``format`` of ``9:16`` or
``portrait``, or a portrait slide PNG, sizes banners and handout pages to
1080×1920.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, ImageDraw

from catalog import lesson_path, out_dir as lesson_out_dir
from modules import load_module
from slides import draw_mixed, mixed_length

LANDSCAPE_SIZE = (1920, 1080)
PORTRAIT_SIZE = (1080, 1920)
PAGE_BG = "#F3EEE6"

LANG_ORDER = ("en", "zh", "zh_cn", "zh_hk", "zh+en", "en+zh", "zh_hk+en", "en+zh_hk")
LANG_LABEL = {
    "en": "EN",
    "zh": "简",
    "zh_cn": "简",
    "zh_hk": "繁",
    "zh+en": "简+EN",
    "en+zh": "EN+简",
    "zh_hk+en": "繁+EN",
    "en+zh_hk": "EN+繁",
}


def _drop_base_if_staged(names: list[str]) -> list[str]:
    staged = {
        re.sub(r"_s\d+$", "", Path(n).stem)
        for n in names
        if re.search(r"_s\d+$", Path(n).stem)
    }
    out = []
    for name in names:
        stem = Path(name).stem
        if re.search(r"_s\d+$", stem) or re.search(r"_c\d+$", stem):
            out.append(name)
            continue
        if stem in staged:
            continue
        out.append(name)
    return out


def _pngs(folder: Path) -> list[Path]:
    if not folder.is_file() and folder.is_dir():
        names = _drop_base_if_staged(sorted(p.name for p in folder.glob("*.png")))
        return [folder / n for n in names]
    return []


def _as_size(size: tuple[int, int] | None) -> tuple[int, int] | None:
    if size is None:
        return None
    return int(size[0]), int(size[1])


def _banner(title: str, subtitle: str, size: tuple[int, int] = LANDSCAPE_SIZE) -> Image.Image:
    width, height = int(size[0]), int(size[1])
    if (width, height) == LANDSCAPE_SIZE:
        img = Image.new("RGB", (1920, 1080), "#F3EEE6")
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, 18, 1080], fill="#0B1F3A")
        draw.rectangle([1902, 0, 1920, 1080], fill="#0B1F3A")
        draw.rectangle([0, 1062, 1920, 1080], fill="#0B1F3A")
        draw.rectangle([0, 0, 1920, 160], fill="#0B1F3A")
        draw_mixed(draw, (64, 40), title[:80], 64, "#F7F1E3", bold=True)
        draw_mixed(draw, (64, 220), subtitle[:120], 36, "#0B1F3A", bold=False)
        draw_mixed(draw, (64, 980), "Video factory preview pack", 28, "#5A6473", bold=False)
        return img
    return _portrait_banner(title, subtitle, width, height)


def _wrap_banner_line(draw: ImageDraw.ImageDraw, text: str, size: int, width: int, bold: bool) -> list[str]:
    words = text.split()
    if not words:
        return [text]
    lines: list[str] = []
    cur = ""
    for word in words:
        trial = word if not cur else f"{cur} {word}"
        if mixed_length(draw, trial, size, bold) <= width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        cur = word
    if cur:
        lines.append(cur)
    return lines or [text]


def _portrait_banner(title: str, subtitle: str, width: int, height: int) -> Image.Image:
    img = Image.new("RGB", (width, height), PAGE_BG)
    draw = ImageDraw.Draw(img)
    rail = 16
    header_h = 240
    footer_h = 28
    draw.rectangle([0, 0, rail, height], fill="#0B1F3A")
    draw.rectangle([width - rail, 0, width, height], fill="#0B1F3A")
    draw.rectangle([0, height - footer_h, width, height], fill="#0B1F3A")
    draw.rectangle([0, 0, width, header_h], fill="#0B1F3A")
    margin_x = 56
    wrap_w = width - 2 * margin_x
    title_size = 44
    title_lines = _wrap_banner_line(draw, title[:80], title_size, wrap_w, True)[:3]
    y = 40
    for line in title_lines:
        draw_mixed(draw, (margin_x, y), line, title_size, "#F7F1E3", bold=True)
        y += 56
    sub_size = 32
    sub_lines = _wrap_banner_line(draw, subtitle[:120], sub_size, wrap_w, False)[:3]
    y = header_h + 56
    for line in sub_lines:
        draw_mixed(draw, (margin_x, y), line, sub_size, "#0B1F3A", bold=False)
        y += 44
    draw_mixed(
        draw,
        (margin_x, height - 96),
        "Video factory preview pack",
        26,
        "#5A6473",
        bold=False,
    )
    return img


def _to_rgb(path: Path) -> Image.Image:
    im = Image.open(path)
    try:
        rgb = im.convert("RGB")
        rgb.load()
        return rgb
    finally:
        im.close()


def _handout_page(path: Path, size: tuple[int, int]) -> Image.Image:
    """RGB page at ``size``. Matching slides stay unscaled; others letterbox."""
    rgb = _to_rgb(path)
    if rgb.size == size:
        return rgb
    canvas = Image.new("RGB", size, PAGE_BG)
    src_w, src_h = rgb.size
    dst_w, dst_h = size
    scale = min(dst_w / src_w, dst_h / src_h)
    new_w = max(1, int(round(src_w * scale)))
    new_h = max(1, int(round(src_h * scale)))
    fitted = rgb.resize((new_w, new_h), Image.Resampling.LANCZOS)
    try:
        canvas.paste(fitted, ((dst_w - new_w) // 2, (dst_h - new_h) // 2))
    finally:
        fitted.close()
        rgb.close()
    return canvas


def _png_size(path: Path) -> tuple[int, int] | None:
    try:
        with Image.open(path) as im:
            return int(im.size[0]), int(im.size[1])
    except OSError:
        return None


def _load_lesson_dict(lid: str) -> dict | None:
    path = lesson_path(lid)
    if path is None or not path.is_file():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    return data if isinstance(data, dict) else None


def resolve_export_frame(
    lid: str,
    lids: list[str] | None = None,
    *,
    lesson: dict | None = None,
    size: tuple[int, int] | None = None,
    frame_spec: Any = None,
    sample_png: Path | None = None,
) -> tuple[int, int]:
    """Pick the PDF page size from explicit args, lesson format, or a PNG."""
    explicit = _as_size(size)
    if explicit is not None:
        return explicit
    if frame_spec is not None:
        return int(frame_spec.width), int(frame_spec.height)
    from slides.spec import frame_spec_for_lesson

    if isinstance(lesson, dict):
        spec = frame_spec_for_lesson(lesson)
        return int(spec.width), int(spec.height)
    for candidate in [lid, *(lids or [])]:
        loaded = _load_lesson_dict(str(candidate))
        if loaded is not None:
            spec = frame_spec_for_lesson(loaded)
            return int(spec.width), int(spec.height)
    if sample_png is not None:
        png_size = _png_size(sample_png)
        if png_size == PORTRAIT_SIZE or (png_size is not None and png_size[1] > png_size[0]):
            return PORTRAIT_SIZE
    return LANDSCAPE_SIZE


def _write_pdf(pages: list[Image.Image], dest: Path) -> Path | None:
    if not pages:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    first, rest = pages[0], pages[1:]
    first.save(
        dest,
        "PDF",
        save_all=bool(rest),
        append_images=rest,
        resolution=120,
    )
    for im in pages:
        im.close()
    return dest


def _member_ids(out_root: Path, lid: str) -> list[str]:
    root = Path(__file__).resolve().parents[1]
    path = root / "modules" / f"{lid}.yaml"
    if not path.is_file():
        return [lid]
    try:
        mod = load_module(path)
    except Exception:
        return [lid]
    ids = [str(x) for x in (mod.get("lessons") or []) if x]
    return ids or [lid]


def _folders_for(out_root: Path, lids: list[str], kind: str) -> list[str]:
    found: list[str] = []
    for lid in lids:
        root = lesson_out_dir(lid, root=out_root) / kind
        if not root.is_dir():
            continue
        for child in root.iterdir():
            if child.is_dir() and child.name != "_bars" and child.name not in found:
                found.append(child.name)
    order = {name: i for i, name in enumerate(LANG_ORDER)}
    found.sort(key=lambda n: (order.get(n, 50), n))
    return found


def pdf_readable(path: Path) -> bool:
    """True when ``path`` is a complete PDF with a reachable xref.

    Existence and a matching stamp are not enough: truncated or junk bytes
    must not count as a reusable preview PDF. The handle is closed before
    this returns, including on Windows.
    """
    if not path.is_file():
        return False
    try:
        with path.open("rb") as fh:
            header = fh.read(8)
            if not header.startswith(b"%PDF-"):
                return False
            fh.seek(0, 2)
            size = fh.tell()
            if size < 32:
                return False
            fh.seek(0)
            data = fh.read()
    except OSError:
        return False
    eof = data.rfind(b"%%EOF")
    if eof < 0:
        return False
    start = data.rfind(b"startxref", 0, eof)
    if start < 0:
        return False
    token = data[start + len(b"startxref"):eof].strip().split()
    if not token:
        return False
    try:
        offset = int(token[0])
    except ValueError:
        return False
    if offset < 0 or offset >= size:
        return False
    marker = data[offset:offset + 32].lstrip()
    if marker.startswith(b"xref"):
        return True
    return bool(re.match(rb"\d+\s+\d+\s+obj", marker))


def _pdf_key(
    out_root: Path,
    lids: list[str],
    folder: str,
    root_name: str,
    frame: tuple[int, int] = LANDSCAPE_SIZE,
) -> str:
    parts: list[str] = []
    for child in lids:
        for path in _pngs(lesson_out_dir(child, module=False, root=out_root) / root_name / folder):
            try:
                st = path.stat()
            except OSError:
                continue
            parts.append(f"{child}/{path.name}:{st.st_mtime_ns}:{st.st_size}")
    raw = "v2-cjk\n" + "\n".join(parts)
    if frame != LANDSCAPE_SIZE:
        raw += f"\nframe:{frame[0]}x{frame[1]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def export_preview_pdfs(
    lid: str,
    out_root: Path,
    kinds: tuple[str, ...] = ("slides", "captions"),
    *,
    lesson: dict | None = None,
    size: tuple[int, int] | None = None,
    frame_spec: Any = None,
) -> list[Path]:
    """Write slides PDFs, caption PDFs, or both."""
    lids = _member_ids(out_root, lid)
    langs = _folders_for(out_root, lids, "slides")
    for name in _folders_for(out_root, lids, "preview"):
        if name not in langs:
            langs.append(name)
    written: list[Path] = []
    dest_dir = lesson_out_dir(lid, root=out_root) / "pdf"
    dest_dir.mkdir(parents=True, exist_ok=True)

    sample_png: Path | None = None
    for folder in langs:
        for child in lids:
            files = _pngs(lesson_out_dir(child, module=False, root=out_root) / "slides" / folder)
            if not files:
                files = _pngs(lesson_out_dir(child, module=False, root=out_root) / "preview" / folder)
            if files:
                sample_png = files[0]
                break
        if sample_png is not None:
            break
    frame = resolve_export_frame(
        lid, lids, lesson=lesson, size=size, frame_spec=frame_spec, sample_png=sample_png,
    )

    def pack(folder: str, kind: str, title: str, root_name: str) -> None:
        label = LANG_LABEL.get(folder, folder)
        pages: list[Image.Image] = [_banner(f"{lid}  ·  {label}", title, frame)]
        total = 0
        for child in lids:
            files = _pngs(lesson_out_dir(child, module=False, root=out_root) / root_name / folder)
            if not files:
                continue
            pages.append(_banner(child, f"{title} · {label} · {len(files)} cards", frame))
            pages.extend(_handout_page(p, frame) for p in files)
            total += len(files)
        if total == 0:
            for im in pages:
                im.close()
            return
        dest = dest_dir / f"{lid}_{folder.replace('+', '-')}_{kind}.pdf"
        key = _pdf_key(out_root, lids, folder, root_name, frame)
        mark = dest.with_name(dest.name + ".stamp")
        if (
            dest.is_file()
            and mark.is_file()
            and mark.read_text(encoding="utf-8").strip() == key
            and pdf_readable(dest)
        ):
            written.append(dest)
            print(f"pdf: reuse {dest.name}")
            for im in pages:
                im.close()
            return
        path = _write_pdf(pages, dest)
        if path:
            mark.write_text(key + "\n", encoding="utf-8")
            written.append(path)
            print(f"pdf: {path.name}")

    wanted = {k for k in kinds if k in {"slides", "captions"}}
    if not wanted:
        wanted = {"slides", "captions"}
    for folder in langs:
        if "slides" in wanted:
            pack(folder, "slides", "Slides", "slides")
        if "captions" in wanted:
            pack(folder, "captions", "Captions", "preview")
    return written
