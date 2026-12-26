#!/usr/bin/env python3
"""One-page faculty SOP and a zip per pilot course."""

from __future__ import annotations

import csv
import html
import io
import os
import shutil
import tempfile
import zipfile
from collections.abc import Callable
from pathlib import Path

from catalog import (
    MODULES,
    is_module_id,
    iter_lesson_paths,
    lesson_path,
    existing_out_dir as lesson_out_dir,
    out_root as default_out_root,
)

ROOT = Path(__file__).resolve().parents[1]
ZIP_DATE = (1980, 1, 1, 0, 0, 0)
_ZIP_COPY_BYTES = 1024 * 1024
_INCOMPRESSIBLE_SUFFIXES = frozenset(
    {".mp4", ".mov", ".webm", ".mp3", ".m4a", ".png", ".jpg", ".jpeg", ".webp", ".zip", ".xlsx"}
)

COURSES = {
    "ECON": {
        "id": "ECON",
        "title_en": "Principles of Economics",
        "title_zh": "经济学原理",
        "title_zh_hk": "經濟學原理",
        "dept": "Economics",
        "prefixes": ("ECON-",),
    },
    "ACC": {
        "id": "ACC",
        "title_en": "Introductory Accounting and Auditing",
        "title_zh": "会计与审计入门",
        "title_zh_hk": "會計與審計入門",
        "dept": "Accounting",
        "prefixes": ("ACC-", "AUD-"),
    },
    "GBA": {
        "id": "GBA",
        "title_en": "Greater Bay Area",
        "title_zh": "粤港澳大湾区",
        "title_zh_hk": "粵港澳大灣區",
        "dept": "GBA / area studies",
        "prefixes": ("GBA-",),
    },
    "LAE": {
        "id": "LAE",
        "title_en": "Low-Altitude Economy",
        "title_zh": "低空经济",
        "title_zh_hk": "低空經濟",
        "dept": "Economics / LAE",
        "prefixes": ("LAE-",),
    },
    "GAME": {
        "id": "GAME",
        "title_en": "Game Theory",
        "title_zh": "博弈论",
        "title_zh_hk": "博弈論",
        "dept": "Economics / GAME",
        "prefixes": ("GAME-",),
    },
}


def course_of(lesson_id: str) -> str | None:
    lid = (lesson_id or "").upper()
    for cid, spec in COURSES.items():
        if any(lid.startswith(p) for p in spec["prefixes"]):
            return cid
    return None


def course_members(course_id: str) -> dict:
    spec = COURSES[course_id]
    lessons = sorted(
        p.stem
        for p in iter_lesson_paths()
        if any(p.stem.upper().startswith(pref) for pref in spec["prefixes"])
    )
    modules = sorted(
        p.stem
        for p in MODULES.glob("*.yaml")
        if any(p.stem.upper().startswith(pref) for pref in spec["prefixes"])
    )
    return {"lessons": lessons, "modules": modules, **spec}


def _esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def sop_html(course_id: str | None = None, *, members: dict | None = None) -> str:
    spec = COURSES.get(course_id or "", {})
    heading = spec.get("title_en") or "AI bilingual teaching videos"
    zh = spec.get("title_zh") or "双语教学短片"
    if members is None:
        members = course_members(course_id) if course_id in COURSES else {"modules": [], "lessons": []}
    mod_line = ", ".join(members["modules"]) or "ACC-M01 / ECON-M01 / GBA-M01"
    les_n = len(members["lessons"]) or "—"
    heading_html = _esc(heading)
    zh_html = _esc(zh)
    mod_html = _esc(mod_line)
    les_html = _esc(les_n)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>SOP — {heading_html}</title>
<style>
  @page {{ size: A4; margin: 14mm; }}
  body {{ margin:0; font: 12.5px/1.35 "Segoe UI", "Noto Sans CJK SC", sans-serif; color:#1b2430; }}
  main {{ max-width: 780px; margin: 0 auto; padding: 16px 20px 24px; }}
  h1 {{ font-size: 20px; margin: 0 0 2px; color:#0b1f3a; }}
  .zh {{ color:#5c6672; margin: 0 0 8px; }}
  .banner {{ background:#0b1f3a; color:#f4efe6; padding:8px 10px; border-radius:8px; font-size:12px; }}
  h2 {{ font-size: 13px; letter-spacing:.04em; text-transform:uppercase; color:#8a7340; margin:14px 0 6px; }}
  ol.steps {{ margin:0; padding-left:18px; }}
  ol.steps li {{ margin: 0 0 5px; }}
  table {{ width:100%; border-collapse:collapse; font-size:12px; }}
  th, td {{ border:1px solid #d7d0c4; padding:5px 7px; text-align:left; vertical-align:top; }}
  th {{ background:#f4efe6; color:#0b1f3a; }}
  .grid {{ display:grid; grid-template-columns:1fr 1fr; gap:8px 16px; }}
  .note {{ font-size:11.5px; color:#5c6672; }}
  .box {{ border:1px solid #d7d0c4; border-radius:8px; padding:8px 10px; }}
  @media print {{ .banner {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }} }}
</style>
</head>
<body>
<main>
  <h1>Faculty SOP — one page</h1>
  <p class="zh">{zh_html} · CUHK bilingual video factory · {heading_html}</p>
  <p class="banner">This pack is ready for a pilot course. You do not need ffmpeg, Python, or the factory console to teach with it.</p>

  <h2>What you received</h2>
  <div class="grid">
    <div class="box">Modules (5–10 min units): <strong>{mod_html}</strong></div>
    <div class="box">Short lessons in this zip: <strong>{les_html}</strong></div>
    <div class="box">Each unit has EN / 简 / 繁 speech, optional bilingual slides, optional no-caption twin, speeds 1× 1.25× 1.5× 2×.</div>
    <div class="box">Quiz: 100-point student sheet + answer key + CSV. Do not put the key on the LMS.</div>
  </div>

  <h2>Six steps</h2>
  <ol class="steps">
    <li><strong>Pick one module</strong> for the week, not every short. Students watch the module; shorts are backup.</li>
    <li><strong>Assign one treatment</strong> from <em>treatments.csv</em>. File names look like <code>ECON-M01__en__cap-burn__1p00x.mp4</code> — lesson, speech, captions on/off, speed. Do not rename.</li>
    <li><strong>Upload the MP4</strong> to Blackboard / Moodle / KEEP. Attach the matching <code>.srt</code> if the player can turn captions on. Soft captions = Year 2 / SEN option.</li>
    <li><strong>Release the student quiz HTML or CSV</strong> after the video. Mark with the key. Scores are out of 100.</li>
    <li><strong>Do not mix speeds in one cell.</strong> A student in the 1.5× arm only sees the 1p50x file. Log the <code>cell_id</code> from the CSV next to the student id.</li>
    <li><strong>If a file is missing</strong>, send the operator the module id. Faculty do not rebuild videos. Operators use the console: select the module → tick languages → Build. Experiment pack is optional.</li>
  </ol>

  <h2>Recommended first assignment</h2>
  <table>
    <tr><th>Arm</th><th>File to post</th><th>Why</th></tr>
    <tr><td>A · matched EN</td><td><code>…__en__cap-burn__1p00x.mp4</code></td><td>Baseline, English-medium section</td></tr>
    <tr><td>B · matched 简</td><td><code>…__zh__cap-burn__1p00x.mp4</code></td><td>Putonghua section</td></tr>
    <tr><td>C · matched 繁</td><td><code>…__hk__cap-burn__1p00x.mp4</code></td><td>Cantonese section</td></tr>
    <tr><td>D · bilingual slides</td><td><code>…__en+zh__cap-burn__1p00x.mp4</code></td><td>EN speech, bilingual slides</td></tr>
    <tr><td>E · speed</td><td>same cell at <code>1p50x</code> or <code>2p00x</code></td><td>Grant playback-speed arm; fall back to 1.25× if 2× is too fast</td></tr>
    <tr><td>F · no caption</td><td><code>…__cap-off__1p00x.mp4</code></td><td>Year-2 subtitle-off / accessibility contrast</td></tr>
  </table>

  <h2>Do / do not</h2>
  <div class="grid">
    <div class="box"><strong>Do</strong> keep burned-in and soft SRT together. Do print this page. Do record completion and quiz score.</div>
    <div class="box"><strong>Do not</strong> re-export from PowerPoint. Do not hand students the answer key. Do not edit YAML unless you are the drafter.</div>
  </div>
  <p class="note">Ethics: informed consent and anonymised scores. Operator docs: SETUP.md, SCHEMA.md. This page is the only sheet faculty need in class.</p>
</main>
</body>
</html>
"""


def _atomic_write_bytes(dest: Path, data: bytes) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=str(dest.parent))
    tmp = Path(tmp_name)
    owned = True
    try:
        with os.fdopen(fd, "wb") as handle:
            owned = False
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, dest)
        return dest
    except Exception:
        if owned:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _atomic_write_text(dest: Path, text: str, encoding: str = "utf-8") -> Path:
    return _atomic_write_bytes(dest, text.encode(encoding))


def write_sop(dest: Path, course_id: str | None = None) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    _atomic_write_text(dest, sop_html(course_id), encoding="utf-8")
    return dest


def posix_arcname(*parts: str) -> str:
    """Join archive parts as a clean relative POSIX path."""
    bits: list[str] = []
    for part in parts:
        text = str(part).replace("\\", "/").strip("/")
        if not text:
            continue
        for piece in text.split("/"):
            if piece in {"", ".", ".."}:
                continue
            bits.append(piece)
    return "/".join(bits)


def _is_temp_or_meta(path: Path) -> bool:
    name = path.name
    low = name.lower()
    return (
        name.startswith(".")
        or ".tmp." in low
        or low.endswith((".tmp", ".partial", ".stamp", ".concat.txt"))
    )


def _skip_pack_file(path: Path) -> bool:
    return _is_temp_or_meta(path)


def _zip_writestr(zf: zipfile.ZipFile, arc: str, data: bytes | str) -> None:
    name = posix_arcname(arc)
    if not name:
        return
    payload = data.encode("utf-8") if isinstance(data, str) else data
    info = zipfile.ZipInfo(filename=name, date_time=ZIP_DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, payload)


def _zip_write_file(zf: zipfile.ZipFile, src: Path, arc: str) -> int:
    name = posix_arcname(arc)
    if not name or not src.is_file() or _skip_pack_file(src):
        return 0
    info = zipfile.ZipInfo(filename=name, date_time=ZIP_DATE)
    info.compress_type = (
        zipfile.ZIP_STORED if src.suffix.lower() in _INCOMPRESSIBLE_SUFFIXES else zipfile.ZIP_DEFLATED
    )
    info.external_attr = 0o644 << 16
    with src.open("rb") as src_fh, zf.open(info, "w") as dest_fh:
        shutil.copyfileobj(src_fh, dest_fh, _ZIP_COPY_BYTES)
    return 1


def _add_tree(zf: zipfile.ZipFile, src: Path, arc: str) -> int:
    if not src.exists():
        return 0
    n = 0
    if src.is_file():
        return _zip_write_file(zf, src, arc)
    files = sorted(
        (path for path in src.rglob("*") if path.is_file() and not _skip_pack_file(path)),
        key=lambda path: path.relative_to(src).as_posix(),
    )
    for path in files:
        rel = path.relative_to(src).as_posix()
        n += _zip_write_file(zf, path, posix_arcname(arc, rel))
    return n


def normalize_format(raw: object) -> str:
    fmt = str(raw or "").strip().lower()
    if fmt in {"9:16", "portrait"}:
        return "9:16"
    return "16:9"


def lesson_export_format(lid: str) -> str:
    path = lesson_path(lid)
    if path is None:
        module = MODULES / f"{Path(str(lid)).stem}.yaml"
        path = module if module.is_file() else None
    if path is None or not path.is_file():
        return "16:9"
    try:
        from validate import load_lesson

        lesson = load_lesson(path)
    except Exception:
        return "16:9"
    if not isinstance(lesson, dict):
        return "16:9"
    return normalize_format(lesson.get("format"))


def _atomic_zip(zip_path: Path, writer: Callable[[zipfile.ZipFile], None]) -> Path:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{zip_path.name}.", suffix=".tmp", dir=str(zip_path.parent))
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            writer(zf)
        os.replace(tmp, zip_path)
        return zip_path
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    finally:
        try:
            if tmp.exists() and tmp.resolve() != zip_path.resolve():
                tmp.unlink(missing_ok=True)
        except OSError:
            pass


def write_course_zip(course_id: str, out_root: Path | None = None) -> Path:
    if course_id not in COURSES:
        raise ValueError(f"Unknown course {course_id}")
    out_root = Path(out_root) if out_root is not None else default_out_root()
    spec = course_members(course_id)
    pack_dir = out_root / "_packs"
    pack_dir.mkdir(parents=True, exist_ok=True)
    zip_path = pack_dir / f"CUHK-VF-{course_id}.zip"
    manifest_rows: list[dict] = []

    def _fill(zf: zipfile.ZipFile) -> None:
        _zip_writestr(zf, "SOP.html", sop_html(course_id, members=spec))
        readme = (
            f"{spec['title_en']}\n{spec['title_zh']}\n\n"
            "Open SOP.html first.\n"
            "Videos: modules/*/cells and pack.\n"
            "Quizzes: */quiz (student HTML + key + CSV).\n"
            "Do not upload *_quiz_key.html to the LMS.\n"
        )
        _zip_writestr(zf, "README.txt", readme)
        for mid in spec["modules"]:
            root = lesson_out_dir(mid, module=True, root=out_root)
            if not root.is_dir():
                continue
            fmt: str | None = None
            for folder, label in (("cells", "video"), ("pack", "treatment"), ("quiz", "quiz"), ("srt", "subtitle")):
                n = _add_tree(zf, root / folder, f"modules/{mid}/{folder}")
                if n:
                    if fmt is None:
                        fmt = lesson_export_format(mid)
                    manifest_rows.append({
                        "path": f"modules/{mid}/{folder}/",
                        "kind": label,
                        "id": mid,
                        "files": n,
                        "format": fmt,
                    })
        for lid in spec["lessons"]:
            root = lesson_out_dir(lid, module=False, root=out_root)
            if not root.is_dir():
                continue
            fmt = None
            for folder, label in (("cells", "video"), ("pack", "treatment"), ("quiz", "quiz"), ("srt", "subtitle")):
                n = _add_tree(zf, root / folder, f"lessons/{lid}/{folder}")
                if n:
                    if fmt is None:
                        fmt = lesson_export_format(lid)
                    manifest_rows.append({
                        "path": f"lessons/{lid}/{folder}/",
                        "kind": label,
                        "id": lid,
                        "files": n,
                        "format": fmt,
                    })
        man = io.StringIO()
        writer = csv.DictWriter(
            man,
            fieldnames=["path", "kind", "id", "files", "format"],
            extrasaction="ignore",
            restval="",
            quoting=csv.QUOTE_MINIMAL,
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(manifest_rows)
        _zip_writestr(zf, "MANIFEST.csv", man.getvalue())

    _atomic_zip(zip_path, _fill)
    print(f"bundle: {zip_path} ({zip_path.stat().st_size} bytes, {len(manifest_rows)} folders)")
    return zip_path


_RA_SKIP_SUFFIX = {".tmp", ".wav", ".stamp"}
_RA_SKIP_NAME = {".stamp", "treatments.csv"}


def _ra_members(lid: str) -> tuple[str, list[str], Path | None]:
    stem = Path(str(lid)).stem
    mod_path = MODULES / f"{stem}.yaml"
    if mod_path.is_file():
        try:
            from modules import load_module

            mod = load_module(mod_path)
            kids = [str(x) for x in (mod.get("lessons") or []) if x]
        except Exception:
            kids = []
        return stem, kids or [stem], mod_path
    return stem, [stem], None


def _add_ra_file(zf: zipfile.ZipFile, src: Path, arc: str) -> int:
    if not src.is_file():
        return 0
    if _is_temp_or_meta(src) or src.suffix in _RA_SKIP_SUFFIX or src.name in _RA_SKIP_NAME:
        return 0
    return _zip_write_file(zf, src, arc)


def write_ra_zip(lid: str, out_root: Path | None = None) -> tuple[Path, dict]:
    """YAML + edit sheets + slide/caption PDFs + cells for one short or one module. No experiment pack."""
    from pdfexport import export_preview_pdfs
    from validate import load_lesson
    from xlsx_lesson import export_lesson

    out_root = Path(out_root) if out_root is not None else default_out_root()
    stem, members, mod_path = _ra_members(lid)
    pack_dir = out_root / "_packs"
    pack_dir.mkdir(parents=True, exist_ok=True)
    zip_path = pack_dir / f"RA-{stem}.zip"
    missing: list[str] = []
    added: list[str] = []
    try:
        export_preview_pdfs(stem, out_root, ("slides", "captions"))
    except Exception as exc:  # noqa: BLE001
        missing.append(f"pdf export failed: {exc}")

    def _fill(zf: zipfile.ZipFile) -> None:
        lines = [
            f"RA review pack  {stem}",
            "Input YAML, Excel edit sheets, slide PDFs, caption PDFs, and built videos.",
            "Not a faculty course pack. No experiment-speed twins.",
            f"Format: {lesson_export_format(stem)}",
            "",
        ]
        if mod_path and mod_path.is_file():
            if _add_ra_file(zf, mod_path, f"{stem}/yaml/{mod_path.name}"):
                added.append(mod_path.name)
        elif is_module_id(stem):
            missing.append(f"no module yaml for {stem}")
        for child in members:
            src = lesson_path(child)
            if src and src.is_file():
                if _add_ra_file(zf, src, f"{stem}/yaml/{src.name}"):
                    added.append(src.name)
                try:
                    with tempfile.TemporaryDirectory() as tmp:
                        xlsx_path = Path(tmp) / f"{child}.xlsx"
                        export_lesson(load_lesson(src), xlsx_path)
                        if _add_ra_file(zf, xlsx_path, f"{stem}/xlsx/{child}.xlsx"):
                            added.append(f"{child}.xlsx")
                except Exception as exc:  # noqa: BLE001
                    missing.append(f"xlsx export failed for {child}: {exc}")
            else:
                missing.append(f"missing yaml {child}")
            root = lesson_out_dir(child, module=False, root=out_root)
            pdf_n = 0
            pdf_dir = root / "pdf"
            if pdf_dir.is_dir():
                for path in sorted(pdf_dir.glob("*.pdf")):
                    pdf_n += _add_ra_file(zf, path, f"{stem}/pdf/{child}/{path.name}")
            cells = root / "cells"
            vid_n = 0
            if cells.is_dir():
                for path in sorted(cells.rglob("*.mp4"), key=lambda item: item.relative_to(cells).as_posix()):
                    rel = path.relative_to(cells).as_posix()
                    vid_n += _add_ra_file(zf, path, f"{stem}/video/{child}/{rel}")
            srt_n = 0
            srt_dir = root / "srt"
            if srt_dir.is_dir():
                for path in sorted(srt_dir.glob("*.srt")):
                    srt_n += _add_ra_file(zf, path, f"{stem}/srt/{child}/{path.name}")
            if pdf_n == 0:
                missing.append(f"no pdf for {child}")
            if vid_n == 0:
                missing.append(f"no video for {child}")
            added.append(f"{child}: {pdf_n} pdf, {vid_n} mp4, {srt_n} srt")
        mod_root = lesson_out_dir(stem, module=True, root=out_root) if is_module_id(stem) else None
        if mod_root and mod_root.is_dir():
            for path in sorted(mod_root.rglob("*.mp4"), key=lambda item: item.relative_to(mod_root).as_posix()):
                rel_path = path.relative_to(mod_root)
                if "pack" in rel_path.parts:
                    continue
                rel = rel_path.as_posix()
                _add_ra_file(zf, path, f"{stem}/video/_module/{rel}")
            pdf_dir = mod_root / "pdf"
            if pdf_dir.is_dir():
                for path in sorted(pdf_dir.glob("*.pdf")):
                    _add_ra_file(zf, path, f"{stem}/pdf/_module/{path.name}")
        lines.append("Included:")
        lines.extend(f"  {row}" for row in added)
        lines.append("")
        if missing:
            lines.append("Missing (build that lesson first):")
            lines.extend(f"  {row}" for row in missing)
        _zip_writestr(zf, f"{stem}/MANIFEST.txt", "\n".join(lines) + "\n")

    _atomic_zip(zip_path, _fill)
    print(f"ra-zip: {zip_path} ({zip_path.stat().st_size} bytes)")
    return zip_path, {"id": stem, "members": members, "missing": missing}
