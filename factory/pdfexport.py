#!/usr/bin/env python3
"""Write slide + caption preview PNGs to frame-sized PDFs for RA review.

Default landscape pages stay 1920×1080. A lesson ``format`` of ``9:16`` or
``portrait``, or a portrait slide PNG, sizes banners and handout pages to
1080×1920.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, ImageDraw

from cache import (
    file_fingerprint,
    read_stamp_text,
    sha256_obj,
    write_mark,
)
from catalog import lesson_path, out_dir as lesson_out_dir
from modules import load_module
from slides import LAYOUT_VERSION, draw_mixed, mixed_length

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


def _beat_from_png_name(name: str, lesson: dict | None) -> tuple[int, dict] | None:
    """Map ``01_hook.png`` / ``01_hook_s2.png`` to ``(index, beat)``."""
    if not isinstance(lesson, dict):
        return None
    stem = Path(name).stem
    match = re.match(r"^(\d+)_(.+?)(?:_s\d+|_c\d+)?$", stem)
    if not match:
        return None
    index = int(match.group(1))
    beat_id = match.group(2)
    beats = lesson.get("beats") or []
    if 1 <= index <= len(beats) and isinstance(beats[index - 1], dict):
        beat = beats[index - 1]
        if str(beat.get("id") or index) == beat_id or str(beat.get("id") or "") == beat_id:
            return index, beat
    for i, beat in enumerate(beats, start=1):
        if isinstance(beat, dict) and str(beat.get("id") or "") == beat_id:
            return i, beat
    return None


def _folder_langs(folder: str) -> tuple[str, str | None]:
    token = str(folder or "en")
    if "+" in token:
        first, second = token.split("+", 1)
        return first, second
    if token in {"hk", "zh_hk", "zhhk"}:
        return "zh_hk", None
    return token, None


def _lesson_yaml_path(lid: str, lesson: dict | None) -> Path | None:
    if isinstance(lesson, dict) and lesson.get("_yaml"):
        path = Path(str(lesson.get("_yaml")))
        if path.is_file():
            return path
    found = lesson_path(lid)
    if found is not None and found.is_file():
        return found
    return None


def _video_clip_fingerprints(lesson: dict | None, yaml_path: Path | None) -> list[dict[str, Any]]:
    from video_clip import video_clip_fingerprint

    found: list[dict[str, Any]] = []
    if not isinstance(lesson, dict):
        return found
    for beat in lesson.get("beats") or []:
        if not isinstance(beat, dict) or str(beat.get("visual") or "") != "video_clip":
            continue
        found.append({
            "id": str(beat.get("id") or ""),
            "en": video_clip_fingerprint(beat, lesson, "en", yaml_path),
            "zh": video_clip_fingerprint(beat, lesson, "zh", yaml_path),
            "zh_hk": video_clip_fingerprint(beat, lesson, "zh_hk", yaml_path),
            "clip_start": beat.get("clip_start"),
            "clip_end": beat.get("clip_end"),
        })
    return found


def _poster_page(
    path: Path,
    size: tuple[int, int],
    *,
    lesson: dict | None,
    folder: str,
    yaml_path: Path | None,
    theme: dict | str | None,
) -> Image.Image:
    """Handout page, compositing a video_clip poster when the beat needs one."""
    matched = _beat_from_png_name(path.name, lesson)
    if matched is None or str(matched[1].get("visual") or "") != "video_clip":
        return _handout_page(path, size)
    index, beat = matched
    from theme import load_theme
    from video_clip import compose_video_clip_poster

    native = _to_rgb(path)
    code, second = _folder_langs(folder)
    resolved_theme = theme if isinstance(theme, dict) else load_theme(
        theme if isinstance(theme, str) else None
    )
    n = len((lesson or {}).get("beats") or []) or 1
    poster = native
    try:
        poster, _placeholder, _source = compose_video_clip_poster(
            beat,
            lesson,
            code=code,
            second=second,
            theme=resolved_theme,
            frame=(int(native.size[0]), int(native.size[1])),
            yaml_path=yaml_path,
            lang=code,
            index=index,
            n=n,
            backdrop=native,
        )
        if poster.size == size:
            if poster is not native:
                native.close()
            return poster
        fitted = _handout_from_image(poster, size)
        if poster is not native:
            poster.close()
        native.close()
        return fitted
    except Exception:
        if poster is not native:
            try:
                poster.close()
            except Exception:
                pass
        if native.size == size:
            return native
        try:
            return _handout_from_image(native, size)
        finally:
            native.close()


def _handout_from_image(rgb: Image.Image, size: tuple[int, int]) -> Image.Image:
    if rgb.size == size:
        copied = rgb.copy()
        copied.load()
        return copied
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
    return canvas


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


_YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _load_lesson_dict(lid: str) -> dict | None:
    path = lesson_path(lid)
    if path is None or not path.is_file():
        return None
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=_YAML_LOADER)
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
    lesson_loader: Any = None,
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
    loader = lesson_loader or _load_lesson_dict
    for candidate in [lid, *(lids or [])]:
        loaded = loader(str(candidate))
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
    import os
    import tempfile

    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.stem}.", suffix=".tmp.pdf", dir=str(dest.parent))
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        first, rest = pages[0], pages[1:]
        first.save(
            tmp,
            "PDF",
            save_all=bool(rest),
            append_images=rest,
            resolution=120,
        )
        os.replace(tmp, dest)
        return dest
    finally:
        for im in pages:
            try:
                im.close()
            except Exception:
                pass
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _member_ids(out_root: Path, lid: str) -> list[str]:
    del out_root
    root = Path(__file__).resolve().parents[1]
    path = root / "modules" / f"{lid}.yaml"
    if not path.is_file():
        path = root / "minicourses" / f"{lid}.yaml"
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
    tail_window = 65536
    try:
        with path.open("rb") as fh:
            header = fh.read(8)
            if not header.startswith(b"%PDF-"):
                return False
            fh.seek(0, 2)
            size = fh.tell()
            if size < 32:
                return False
            read_from = max(0, size - tail_window)
            fh.seek(read_from)
            tail = fh.read(size - read_from)
            eof = tail.rfind(b"%%EOF")
            if eof < 0:
                return False
            start = tail.rfind(b"startxref", 0, eof)
            if start < 0:
                return False
            token = tail[start + len(b"startxref"):eof].strip().split()
            if not token:
                return False
            try:
                offset = int(token[0])
            except ValueError:
                return False
            if offset < 0 or offset >= size:
                return False
            fh.seek(offset)
            marker = fh.read(32).lstrip()
    except OSError:
        return False
    if marker.startswith(b"xref"):
        return True
    return bool(re.match(rb"\d+\s+\d+\s+obj", marker))


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, Path):
        return value.name
    return value


def _theme_record(theme: dict | str | None) -> dict[str, Any]:
    if isinstance(theme, dict):
        payload = {key: theme[key] for key in sorted(theme) if key != "file"}
        return {"id": str(theme.get("id") or ""), "theme": _jsonable(payload)}
    name = (theme or "").strip() if isinstance(theme, str) else ""
    if name in {"", "default", "cuhk", "navy"}:
        name = "cuhk-navy"
    record: dict[str, Any] = {"name": name}
    theme_path = Path(__file__).resolve().parents[1] / "themes" / f"{name}.yaml"
    if theme_path.is_file():
        record["file"] = file_fingerprint(theme_path)
    return record


def _lesson_yaml_record(lid: str, lesson: dict | None) -> dict[str, Any]:
    record: dict[str, Any] = {"id": lid}
    path = lesson_path(lid)
    if path is not None and path.is_file():
        record["yaml"] = file_fingerprint(path)
    loaded = lesson if isinstance(lesson, dict) else _load_lesson_dict(lid)
    if isinstance(loaded, dict):
        public = {
            key: loaded[key]
            for key in loaded
            if not str(key).startswith("_")
        }
        record["spec"] = _jsonable(public)
    return record


def _banner_record(frame: tuple[int, int]) -> dict[str, Any]:
    return {
        "page_bg": PAGE_BG,
        "landscape": list(LANDSCAPE_SIZE),
        "portrait": list(PORTRAIT_SIZE),
        "frame": [int(frame[0]), int(frame[1])],
        "footer": "Video factory preview pack",
    }


def _pdf_key(
    out_root: Path,
    lids: list[str],
    folder: str,
    root_name: str,
    frame: tuple[int, int] = LANDSCAPE_SIZE,
    *,
    lid: str | None = None,
    kind: str | None = None,
    kinds: tuple[str, ...] | None = None,
    lesson: dict | None = None,
    theme: dict | str | None = None,
    size: tuple[int, int] | None = None,
    _yaml_records: list[dict[str, Any]] | None = None,
    _theme_rec: dict[str, Any] | None = None,
    _video_clips: list[dict[str, Any]] | None = None,
    _png_lookup: Any = None,
) -> str:
    assets: list[dict[str, Any]] = []
    yaml_records: list[dict[str, Any]] = []
    png_fn = _png_lookup or _pngs
    for child in lids:
        if _yaml_records is None:
            yaml_records.append(_lesson_yaml_record(child, lesson if child == (lid or child) else None))
        for path in png_fn(lesson_out_dir(child, module=False, root=out_root) / root_name / folder):
            fingerprint = file_fingerprint(path)
            fingerprint["lesson"] = child
            fingerprint["folder"] = folder
            fingerprint["root"] = root_name
            assets.append(fingerprint)
    payload = {
        "kind": "preview-pdf",
        "layout_version": LAYOUT_VERSION,
        "lid": lid or (lids[0] if lids else ""),
        "members": list(lids),
        "folder": folder,
        "language": folder,
        "pdf_kind": kind or root_name,
        "root_name": root_name,
        "kinds": list(kinds or ()),
        "frame": [int(frame[0]), int(frame[1])],
        "size": [int(size[0]), int(size[1])] if size is not None else None,
        "theme": _theme_rec if _theme_rec is not None else _theme_record(theme),
        "banner": _banner_record(frame),
        "yaml": _yaml_records if _yaml_records is not None else yaml_records,
        "assets": assets,
        "video_clips": _video_clips if _video_clips is not None else [
            {
                "lesson": child,
                "clips": _video_clip_fingerprints(
                    lesson if child == (lid or child) else _load_lesson_dict(child),
                    _lesson_yaml_path(child, lesson if child == (lid or child) else None),
                ),
            }
            for child in lids
        ],
    }
    return sha256_obj(payload)


def _stamp_matches(dest: Path, key: str) -> bool:
    return dest.is_file() and read_stamp_text(dest.with_name(dest.name + ".stamp")) == key


def export_preview_pdfs(
    lid: str,
    out_root: Path,
    kinds: tuple[str, ...] = ("slides", "captions"),
    *,
    lesson: dict | None = None,
    size: tuple[int, int] | None = None,
    frame_spec: Any = None,
    theme: dict | str | None = None,
    force: bool = False,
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

    lesson_cache: dict[str, dict | None] = {}
    pngs_cache: dict[Path, list[Path]] = {}
    yaml_path_cache: dict[str, Path | None] = {}

    def _get_lesson(child: str) -> dict | None:
        if child not in lesson_cache:
            if child == lid and isinstance(lesson, dict):
                lesson_cache[child] = lesson
            else:
                lesson_cache[child] = _load_lesson_dict(child)
        return lesson_cache[child]

    def _get_pngs(folder_path: Path) -> list[Path]:
        if folder_path not in pngs_cache:
            pngs_cache[folder_path] = _pngs(folder_path)
        return pngs_cache[folder_path]

    def _get_yaml_path(child: str) -> Path | None:
        if child not in yaml_path_cache:
            yaml_path_cache[child] = _lesson_yaml_path(child, _get_lesson(child))
        return yaml_path_cache[child]

    need_sample = size is None and frame_spec is None and not isinstance(lesson, dict) and all(
        _get_lesson(str(candidate)) is None for candidate in [lid, *lids]
    )
    sample_png: Path | None = None
    if need_sample:
        for folder in langs:
            for child in lids:
                files = _get_pngs(lesson_out_dir(child, module=False, root=out_root) / "slides" / folder)
                if not files:
                    files = _get_pngs(lesson_out_dir(child, module=False, root=out_root) / "preview" / folder)
                if files:
                    sample_png = files[0]
                    break
            if sample_png is not None:
                break
    frame = resolve_export_frame(
        lid,
        lids,
        lesson=lesson,
        size=size,
        frame_spec=frame_spec,
        sample_png=sample_png,
        lesson_loader=_get_lesson,
    )
    theme_rec = _theme_record(theme)
    resolved_theme: dict | None = theme if isinstance(theme, dict) else None
    yaml_records = [_lesson_yaml_record(child, _get_lesson(child)) for child in lids]
    video_clips_cache: list[dict[str, Any]] | None = None

    def _get_video_clips() -> list[dict[str, Any]]:
        nonlocal video_clips_cache
        if video_clips_cache is None:
            video_clips_cache = [
                {
                    "lesson": child,
                    "clips": _video_clip_fingerprints(_get_lesson(child), _get_yaml_path(child)),
                }
                for child in lids
            ]
        return video_clips_cache

    def pack(folder: str, kind: str, title: str, root_name: str) -> None:
        nonlocal resolved_theme
        files_exist = False
        for child in lids:
            if _get_pngs(lesson_out_dir(child, module=False, root=out_root) / root_name / folder):
                files_exist = True
                break
        if not files_exist:
            return
        dest = dest_dir / f"{lid}_{folder.replace('+', '-')}_{kind}.pdf"
        key = _pdf_key(
            out_root,
            lids,
            folder,
            root_name,
            frame,
            lid=lid,
            kind=kind,
            kinds=kinds,
            lesson=lesson,
            theme=theme,
            size=size,
            _yaml_records=yaml_records,
            _theme_rec=theme_rec,
            _video_clips=_get_video_clips(),
            _png_lookup=_get_pngs,
        )
        if not force and _stamp_matches(dest, key) and pdf_readable(dest):
            written.append(dest)
            print(f"pdf: reuse {dest.name}")
            return
        label = LANG_LABEL.get(folder, folder)
        pages: list[Image.Image] = [_banner(f"{lid}  ·  {label}", title, frame)]
        total = 0
        for child in lids:
            files = _get_pngs(lesson_out_dir(child, module=False, root=out_root) / root_name / folder)
            if not files:
                continue
            pages.append(_banner(child, f"{title} · {label} · {len(files)} cards", frame))
            child_lesson = _get_lesson(child)
            yaml_for_child = _get_yaml_path(child)
            if resolved_theme is None and any(
                isinstance(b, dict) and str(b.get("visual") or "") == "video_clip"
                for b in ((child_lesson or {}).get("beats") or [])
            ):
                from theme import load_theme

                resolved_theme = load_theme(theme if isinstance(theme, str) else None)
            pages.extend(
                _poster_page(
                    p,
                    frame,
                    lesson=child_lesson,
                    folder=folder,
                    yaml_path=yaml_for_child,
                    theme=resolved_theme if resolved_theme is not None else theme,
                )
                for p in files
            )
            total += len(files)
        if total == 0:
            for im in pages:
                im.close()
            return
        path = _write_pdf(pages, dest)
        if path:
            write_mark(path, key)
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
