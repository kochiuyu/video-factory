#!/usr/bin/env python3
"""Local web console for the video factory.

After a YAML file exists, open this page and click Build.
No further typing is required for production.

  python3 factory/app.py
  # then open http://127.0.0.1:8765
"""

from __future__ import annotations

import sys
from pathlib import Path as _PathForBoot

_FACTORY = _PathForBoot(__file__).resolve().parent
sys.path.insert(0, str(_FACTORY))
try:
    from utf8io import force_utf8  # noqa: E402
except ModuleNotFoundError:
    import os as _os

    def force_utf8() -> None:
        _os.environ.setdefault("PYTHONUTF8", "1")
        _os.environ.setdefault("PYTHONIOENCODING", "utf-8")
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            reconf = getattr(stream, "reconfigure", None)
            if reconf is None:
                continue
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass

force_utf8()

import argparse
import hmac
import html
import io
import json
import mimetypes
import os
import secrets
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
import re
import yaml
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
FACTORY = Path(__file__).resolve().parent
LESSONS = ROOT / "lessons"
MODULES = ROOT / "modules"
MINICOURSES = ROOT / "minicourses"
sys.path.insert(0, str(FACTORY))


def _rel_to_root(path: Path | str) -> str:
    """Project-relative POSIX path so a Dropbox copy works on another PC."""
    raw = Path(path)
    try:
        return raw.resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:
        name = raw.name
        if raw.parent.name and raw.parent.name != ".":
            return f"{raw.parent.name}/{name}"
        return name

from langs import (  # noqa: E402
    beat_text,
    bilingual_pair,
    cells_for,
    declared_languages,
    is_tri,
    script_langs,
    selected_cells,
)
from build import write_cell_covers  # noqa: E402
from modules import is_minicourse, is_module, load_module, module_errors  # noqa: E402
from catalog import existing_out_dir as lesson_out_dir, media_href, out_root  # noqa: E402
from quiz import export_lesson_quiz, export_module_quiz, merge_quiz_rows, quiz_fields, QUIZ_LANGS  # noqa: E402
from pdfexport import export_preview_pdfs  # noqa: E402
from bundle import COURSES, course_of, write_course_zip, write_ra_zip, write_sop  # noqa: E402
from glyphs import scan_lesson  # noqa: E402
from validate import load_lesson, validate  # noqa: E402
from xlsx_lesson import export_lesson, import_workbook  # noqa: E402
from theme import list_themes  # noqa: E402

CELL_LABELS = {
    "en": "English · matched",
    "zh": "Putonghua · matched",
    "hk": "Cantonese · matched",
    "en+zh": "English · 简 slides",
    "en+hk": "English · 繁 slides",
    "zh+en": "Putonghua · EN slides",
    "zh+hk": "Putonghua · 繁 slides",
    "hk+en": "Cantonese · EN slides",
    "hk+zh": "Cantonese · 简 slides",
}

HOST = "127.0.0.1"
PORT = 8765

_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_CSRF_TOKEN = secrets.token_urlsafe(24)
JSON_POST_MAX_BYTES = 16 * 1024 * 1024
YAML_UPLOAD_MAX_BYTES = 5 * 1024 * 1024
XLSX_UPLOAD_MAX_BYTES = 25 * 1024 * 1024
_MEDIA_CHUNK_BYTES = 64 * 1024
_UPLOAD_STEM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")

_job_lock = threading.Lock()
_list_cache_lock = threading.Lock()
_yaml_write_lock = threading.Lock()


def _parse_host_header(raw: str | None) -> tuple[str | None, int | None]:
    text = (raw or "").strip()
    if not text or any(ch.isspace() for ch in text):
        return None, None
    if text.startswith("["):
        end = text.find("]")
        if end < 0:
            return None, None
        host = text[1:end].lower()
        rest = text[end + 1 :]
        if not rest:
            return host, None
        if not rest.startswith(":") or not rest[1:].isdigit():
            return None, None
        port = int(rest[1:])
        return (host, port) if 1 <= port <= 65535 else (None, None)
    if text.count(":") > 1:
        return None, None
    if ":" in text:
        host, port_txt = text.rsplit(":", 1)
        if not host or not port_txt.isdigit():
            return None, None
        port = int(port_txt)
        return (host.lower(), port) if 1 <= port <= 65535 else (None, None)
    return text.lower(), None


def _is_allowed_host(raw: str | None) -> bool:
    if raw is None or not raw.strip():
        return True
    host, _port = _parse_host_header(raw)
    return host in _ALLOWED_HOSTS


def _same_origin_url(raw_url: str, expected_port: int | None) -> bool:
    text = (raw_url or "").strip()
    if not text or text.lower() == "null":
        return False
    parsed = urlparse(text)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").lower()
    if host not in _ALLOWED_HOSTS:
        return False
    if expected_port is not None:
        default_port = 443 if scheme == "https" else 80
        if (parsed.port or default_port) != expected_port:
            return False
    return True


def _parse_byte_range(header: str, size: int) -> tuple[str, tuple[int, int] | None]:
    raw = (header or "").strip()
    if not raw.lower().startswith("bytes="):
        return "ignore", None
    spec = raw[6:].strip()
    if size <= 0 or not spec or "," in spec or "-" not in spec:
        return "unsatisfiable", None
    start_s, end_s = spec.split("-", 1)
    start_s = start_s.strip()
    end_s = end_s.strip()
    if not start_s and not end_s:
        return "unsatisfiable", None
    if not start_s:
        if not end_s.isdigit():
            return "unsatisfiable", None
        suffix = int(end_s)
        if suffix <= 0:
            return "unsatisfiable", None
        start = max(0, size - suffix)
        return "ok", (start, size - 1)
    if not start_s.isdigit():
        return "unsatisfiable", None
    start = int(start_s)
    if start >= size:
        return "unsatisfiable", None
    if not end_s:
        return "ok", (start, size - 1)
    if not end_s.isdigit():
        return "unsatisfiable", None
    end = min(int(end_s), size - 1)
    if start > end:
        return "unsatisfiable", None
    return "ok", (start, end)


def _write_bytes_atomic(dest: Path, data: bytes) -> None:
    import tempfile
    from paths import replace_file

    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=str(dest.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        replace_file(tmp, dest)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
_job: dict[str, Any] = {
    "status": "idle",
    "log": "",
    "step": "Idle",
    "detail": "",
    "pct": 0,
    "lesson": None,
    "cells": [],
    "slides": [],
    "previews": [],
    "log_url": "/media/last_build.log",
    "latest_url": "/media/last_build.log",
    "log_path": "",
    "elapsed": "0:00",
    "elapsed_s": 0,
    "timing": "",
}


def _member_ids(lid: str) -> list[str]:
    from catalog import MINICOURSES
    path = MODULES / f"{lid}.yaml"
    if not path.exists():
        path = MINICOURSES / f"{lid}.yaml"
    if not path.exists():
        return []
    try:
        mod = load_module(path)
    except Exception:
        return []
    return [str(x) for x in (mod.get("lessons") or []) if x]


def _preview_urls(lid: str) -> list[str]:
    folder = lesson_out_dir(lid) / "preview"
    lang_order = {"en": 0, "zh_cn": 1, "zh": 1, "zh_hk": 2}
    rows = []
    if folder.is_dir():
        for lang_dir in folder.iterdir():
            if not lang_dir.is_dir() or lang_dir.name == "_bars":
                continue
            names = _drop_base_if_staged(sorted(p.name for p in lang_dir.glob("*.png")))
            for name in names:
                rows.append((name, lang_order.get(lang_dir.name, 9), lang_dir.name))
    rows.sort()
    base_href = media_href(lid)
    urls = [f"{base_href}/preview/{lang}/{fname}" for fname, _rank, lang in rows]
    for child in _member_ids(lid):
        if child != lid:
            urls.extend(_preview_urls(child))
    return urls


def _cell_urls(lid: str) -> list[str]:
    urls: list[str] = []
    base_href = media_href(lid)
    folder = lesson_out_dir(lid) / "cells"
    if folder.is_dir():
        urls.extend(f"{base_href}/cells/{p.name}" for p in sorted(folder.glob("*.mp4")))
    pack = lesson_out_dir(lid) / "pack"
    if pack.is_dir():
        urls.extend(f"{base_href}/pack/{p.name}" for p in sorted(pack.glob("*.mp4")))
    for child in _member_ids(lid):
        if child != lid:
            urls.extend(_cell_urls(child))
    return urls


def _drop_base_if_staged(names: list[str]) -> list[str]:
    import re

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


def _slide_urls(lid: str) -> list[str]:
    root = lesson_out_dir(lid) / "slides"
    rank = {"en": 0, "zh": 1, "zh_cn": 1, "zh_hk": 2}
    rows = []
    if root.is_dir():
        for folder in root.iterdir():
            if not folder.is_dir():
                continue
            names = _drop_base_if_staged(sorted(p.name for p in folder.glob("*.png")))
            for name in names:
                rows.append((rank.get(folder.name, 8), folder.name, name))
    rows.sort()
    base_href = media_href(lid)
    urls = [f"{base_href}/slides/{lang}/{fname}" for _rank, lang, fname in rows]
    for child in _member_ids(lid):
        if child != lid:
            urls.extend(_slide_urls(child))
    return urls


def _cover_urls(lid: str) -> list[str]:
    urls: list[str] = []
    folder = lesson_out_dir(lid) / "covers"
    if folder.is_dir():
        base_href = media_href(lid)
        urls.extend(f"{base_href}/covers/{item.name}" for item in sorted(folder.glob("*.png")))
    for child in _member_ids(lid):
        if child != lid:
            urls.extend(_cover_urls(child))
    return urls


def resolve_yaml(filename: str) -> Path | None:
    from catalog import lesson_path

    name = Path(filename).name
    found = lesson_path(name)
    if found is not None:
        return found
    path = MODULES / name
    if path.suffix in {".yaml", ".yml"} and path.exists():
        return path
    from catalog import MINICOURSES
    path = MINICOURSES / name
    if path.suffix in {".yaml", ".yml"} and path.exists():
        return path
    return None


def _speech_errors(errors: list[str], lesson: dict) -> list[str]:
    """Drop stale missing-speech flags when s1/s2 speech is present."""
    beats = {str(b.get("id")): b for b in (lesson.get("beats") or [])}
    out = []
    for err in errors:
        text = str(err)
        match = re.match(
            r"Beat (\S+) missing ("
            r"English speech(?: \(en or s1_en\))?"
            r"|简体 speech(?: \(zh or s1_zh\))?"
            r"|en narration"
            r"|zh / zh_cn narration"
            r")",
            text,
        )
        if match:
            token = match.group(2)
            lang = "en" if token.startswith(("English", "en ")) else "zh"
            if beat_text(beats.get(match.group(1), {}), lang):
                continue
        if text.startswith("Some beats have zh_hk") and all(
            beat_text(b, "zh_hk") for b in (lesson.get("beats") or [])
        ):
            continue
        out.append(err)
    return out


def _is_collection_yaml(path: Path) -> bool:
    return is_minicourse(path) or is_module(path)


def _load_console_yaml(path: Path) -> dict:
    """Load a lesson, module, or minicourse YAML with the matching reader."""
    if _is_collection_yaml(path):
        return load_module(path)
    return load_lesson(path)


def lesson_inspect(filename: str) -> dict:
    path = resolve_yaml(filename)
    if path is None:
        return {"ok": False, "error": "Lesson file not found."}
    try:
        raw = path.read_text(encoding="utf-8")
        if path.parent.name == "minicourses":
            mod = load_module(path)
            errors = []
            if not mod.get("id"):
                errors.append("Missing field: id")
            ids = list(mod.get("lessons") or [])
            if len(ids) < 2:
                errors.append("A mini-course needs at least two lessons.")
            members = []
            for i, lid in enumerate(ids, start=1):
                from catalog import lesson_path as _lesson_path
                child = _lesson_path(lid)
                title = lid
                seconds = ""
                if child is None:
                    errors.append(f"Lesson not found: {lid}.yaml")
                else:
                    les = load_lesson(child)
                    title = les.get("title_en") or lid
                    seconds = les.get("duration_target_s") or ""
                members.append({"n": i, "id": lid, "title": {"en": title, "zh": "", "zh_hk": ""}, "seconds": seconds, "visual": "lesson", "formula": {}, "gloss": {}, "script": {"en": "", "zh": "", "zh_hk": ""}})
            return {
                "ok": True,
                "file": path.name,
                "kind": "minicourse",
                "id": mod.get("id") or path.stem,
                "title": {"en": mod.get("title_en") or "", "zh": mod.get("title_zh") or "", "zh_hk": mod.get("title_zh_hk") or ""},
                "course": {"en": mod.get("course_en") or "", "zh": mod.get("course_zh") or "", "zh_hk": mod.get("course_zh_hk") or ""},
                "audience": {"en": "", "zh": "", "zh_hk": ""},
                "objective": {"en": mod.get("objective_en") or "", "zh": mod.get("objective_zh") or "", "zh_hk": mod.get("objective_zh_hk") or ""},
                "duration": mod.get("duration_target_s") or "",
                "children": [
                    {"file": f"{m['id']}.yaml", "id": m["id"], "title": m["title"]["en"]}
                    for m in members
                ],
                "used": [],
                "gaps": list(errors),
                "errors": errors,
                "valid": not errors,
                "beats": members,
                "glossary": [],
                "quiz": [],
                "raw": raw,
                "yaml": raw,
            }
        if path.parent.name == "modules":
            mod = load_module(path)
            errors = module_errors(mod)
            members = []
            for i, lid in enumerate(mod.get("lessons") or [], start=1):
                from catalog import lesson_path as _lesson_path

                child = _lesson_path(lid)
                title = lid
                seconds = ""
                if child is not None:
                    les = load_lesson(child)
                    title = les.get("title_en") or lid
                    seconds = les.get("duration_target_s") or ""
                members.append({"n": i, "id": lid, "title": {"en": title, "zh": "", "zh_hk": ""}, "seconds": seconds, "visual": "lesson", "formula": {}, "gloss": {}, "script": {"en": "", "zh": "", "zh_hk": ""}})
            return {
                "ok": True,
                "file": path.name,
                "id": mod.get("id") or path.stem,
                "kind": "module",
                "title": {
                    "en": mod.get("title_en") or "",
                    "zh": mod.get("title_zh") or "",
                    "zh_hk": mod.get("title_zh_hk") or "",
                },
                "course": {
                    "en": mod.get("course_en") or mod.get("course") or "",
                    "zh": mod.get("course_zh") or "",
                    "zh_hk": mod.get("course_zh_hk") or "",
                },
                "audience": {},
                "children": [
                    {"file": f"{m['id']}.yaml", "id": m["id"], "title": m["title"]["en"]}
                    for m in members
                ],
                "objective": {
                    "en": mod.get("objective_en") or "",
                    "zh": mod.get("objective_zh") or "",
                    "zh_hk": mod.get("objective_zh_hk") or "",
                },
                "duration": mod.get("duration_target_s") or "",
                "beats": members,
                "used": [],
                "gaps": [e for e in errors if "Stacked target" not in e],
                "errors": errors,
                "valid": not [e for e in errors if "Stacked target" not in e],
                "yaml": raw,
            }
        lesson = load_lesson(path)
        lesson["_yaml"] = str(path.resolve())
        errors = _speech_errors(validate(lesson, glyphs=False, source=path), lesson)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}

    langs = (("en", "EN"), ("zh", "简"), ("zh_hk", "繁"))

    def trio(obj: dict, stem: str) -> dict:
        return {
            "en": (obj.get(f"{stem}_en") or "").strip(),
            "zh": (obj.get(f"{stem}_zh") or obj.get(f"{stem}_zh_cn") or "").strip(),
            "zh_hk": (obj.get(f"{stem}_zh_hk") or "").strip(),
        }

    def need(values: dict, where: str, label: str, required: bool = False) -> None:
        if required or any(values.values()):
            for key, lab in langs:
                if not values.get(key):
                    gaps.append(f"{where}: missing {label} ({lab})")

    beats: list[dict[str, Any]] = []
    gaps: list[str] = []
    need(trio(lesson, "title"), "lesson", "title", required=True)
    for stem in ("course", "audience", "objective", "kicker"):
        need(trio(lesson, stem), "lesson", stem)
    extra = ("left", "right", "mid", "setup", "result", "q1", "q2",
             "col1", "col2", "col3", "step1", "step2", "step3", "unit", "caption",
             "claim", "body", "note", "row_player", "col_player", "row1", "row2",
             "item1", "item2", "item3", "item4", "next", "s1", "s2", "s3", "s4", "s5")
    used = set()
    known = ["kicker", "formula", "gloss", "left", "right", "mid", "setup", "result",
             "col1", "col2", "col3", "step1", "step2", "step3", "q1", "q2",
             "number", "unit", "caption", "claim", "body", "note"]

    def stems_of(obj: dict) -> list[str]:
        found = []
        for key in obj:
            if not isinstance(key, str):
                continue
            for suf in ("_zh_hk", "_zh_cn", "_en", "_zh"):
                if key.endswith(suf):
                    stem = key[: -len(suf)]
                    if stem and stem not in {"title"} and stem not in found:
                        found.append(stem)
                    break
        return found
    for i, beat in enumerate(lesson.get("beats") or [], start=1):
        titles = trio(beat, "title")
        scripts = {
            "en": (beat.get("en") or "").strip(),
            "zh": (beat.get("zh") or beat.get("zh_cn") or "").strip(),
            "zh_hk": (beat.get("zh_hk") or "").strip(),
        }
        if not any(scripts.values()):
            from langs import beat_text as _beat_text, stage_lines as _stage_lines
            if not any(_stage_lines(beat, lang) for lang in ("en", "zh", "zh_hk")):
                scripts = {
                    "en": _beat_text(beat, "en"),
                    "zh": _beat_text(beat, "zh"),
                    "zh_hk": _beat_text(beat, "zh_hk"),
                }
        formula = {
            "en": (beat.get("formula_en") or beat.get("formula") or "").strip(),
            "zh": (beat.get("formula_zh") or beat.get("formula_zh_cn") or "").strip(),
            "zh_hk": (beat.get("formula_zh_hk") or "").strip(),
        }
        gloss = trio(beat, "gloss")
        kicker = trio(beat, "kicker")
        bid = beat.get("id") or f"beat-{i}"
        row: dict[str, Any] = {
            "n": i,
            "id": bid,
            "visual": beat.get("visual") or "",
            "seconds": beat.get("seconds") or "",
            "kicker": kicker,
            "title": titles,
            "formula": formula,
            "gloss": gloss,
            "script": scripts,
            "number": "" if beat.get("number") is None else str(beat.get("number")),
        }
        for stem in extra:
            row[stem] = trio(beat, stem)
            if any(row[stem].values()):
                used.add(stem)
        for stem in stems_of(beat):
            if stem in {"en", "zh", "zh_cn", "zh_hk"}:
                continue
            # video_en / video_zh are path overrides, not spoken trios.
            if stem == "video":
                continue
            if stem not in row:
                row[stem] = trio(beat, stem)
            if any(row[stem].values()):
                used.add(stem)
        stages = _overlay_stages(beat)
        if stages:
            row["stages"] = stages
            for stem in stages:
                row.setdefault(stem, trio(beat, stem))
        if beat.get("visual") == "video_clip":
            for key in (
                "video", "video_en", "video_zh", "video_zh_hk",
                "clip_start", "clip_end", "clip_fit", "clip_audio",
            ):
                if key in beat:
                    row[key] = beat.get(key)
        local = []
        if any(kicker.values()):
            used.add("kicker")
            local.append("kicker")
        if any(formula.values()):
            used.add("formula")
            local.append("formula")
        if any(gloss.values()):
            used.add("gloss")
            local.append("gloss")
        if row["number"]:
            used.add("number")
        beats.append(row)
        # deck_slide and untitled video_clip beats carry no painted title.
        need(
            titles,
            bid,
            "title",
            required=beat.get("visual") not in {"deck_slide", "video_clip"},
        )
        if any(scripts.values()):
            need(scripts, bid, "speech", required=True)
        elif not any((row.get("s1") or {}).values()):
            need(scripts, bid, "speech", required=True)
        if beat.get("visual") == "takeaway":
            need(row.get("q1") or {}, bid, "q1", required=True)
            need(row.get("q2") or {}, bid, "q2", required=True)
        for stem in local:
            need(row[stem], bid, stem)
        for stem in extra:
            stem_values = row.get(stem)
            if stem in row and isinstance(stem_values, dict) and any(stem_values.values()):
                need(stem_values, bid, stem)
    glossary = []
    for gi, raw_g in enumerate(lesson.get("glossary") or [], start=1):
        if not isinstance(raw_g, dict):
            continue
        item = {
            "en": (raw_g.get("en") or "").strip(),
            "zh": (raw_g.get("zh") or raw_g.get("zh_cn") or "").strip(),
            "zh_hk": (raw_g.get("zh_hk") or "").strip(),
        }
        glossary.append(item)
        need(item, f"glossary {gi}", "term", required=True)
    quiz_rows = []
    for qi, qraw in enumerate(lesson.get("quiz") or [], start=1):
        if not isinstance(qraw, dict):
            continue
        qid = str(qraw.get("id") or f"Q{qi}")
        fields = quiz_fields(qraw)
        prompt = {lang: fields[f"prompt_{lang}"] for lang in QUIZ_LANGS}
        answer = {lang: fields[f"answer_{lang}"] for lang in QUIZ_LANGS}
        need(prompt, f"quiz {qid}", "prompt", required=True)
        if any(answer.values()):
            need(answer, f"quiz {qid}", "answer")
        quiz_rows.append({"id": qid, "type": fields["type"], "prompt": prompt, "answer": answer,
                          "correct": fields["answer"],
                          "options": {lang: fields[f"options_{lang}"] for lang in QUIZ_LANGS},
                          "explanation": {lang: fields[f"explanation_{lang}"] for lang in QUIZ_LANGS}})
    declared = _declared_console_langs(lesson)
    all_gaps = list(dict.fromkeys(list(errors) + gaps))
    optional_gaps: list[str] = []
    if declared is not None:
        kept = []
        for gap in all_gaps:
            lang = _gap_language(gap)
            if lang is not None and lang not in declared:
                optional_gaps.append(gap)
            else:
                kept.append(gap)
        all_gaps = kept
    return {
        "ok": True,
        "file": path.name,
        "kind": "lesson",
        "declared": declared,
        "optional_gaps": optional_gaps,
        "id": lesson.get("id") or path.stem,
        "title": trio(lesson, "title"),
        "course": trio(lesson, "course"),
        "audience": trio(lesson, "audience"),
        "objective": trio(lesson, "objective"),
        "duration": lesson.get("duration_target_s") or "",
        "beats": beats,
        "columns": known,
        "used": sorted(used, key=lambda s: known.index(s) if s in known else 80 + len(s)),
        "quiz": quiz_rows,
        "glossary": glossary,
        "gaps": all_gaps,
        "errors": errors,
        "has_backup": path.with_suffix(path.suffix + ".bak").exists(),
        "valid": not [e for e in errors if not str(e).startswith("Beat seconds")],
        "yaml": raw,
    }


def _represent_yaml_str(dumper: Any, value: str) -> Any:
    style = "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


class _YamlDumper(yaml.SafeDumper):
    pass


_YamlDumper.add_representer(str, _represent_yaml_str)


def _dump_yaml(data: dict) -> str:
    return yaml.dump(
        data,
        Dumper=_YamlDumper,
        allow_unicode=True,
        default_flow_style=False,
        sort_keys=False,
        width=92,
    )


def _keep_clip_number(original: Any, value: Any) -> Any:
    """Keep YAML int/float types for clip_start and clip_end across Author save."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and not isinstance(original, float):
        return int(value)
    if isinstance(value, float):
        if isinstance(original, int) and not isinstance(original, bool) and float(value).is_integer():
            return int(value)
        return float(value)
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    if isinstance(original, int) and not isinstance(original, bool) and number.is_integer():
        return int(number)
    if isinstance(original, float):
        return number
    if number.is_integer():
        return int(number)
    return number


def _apply_trio(obj: dict, stem: str, values: dict | None, *, plain: dict | None = None) -> None:
    if not values:
        return
    mapping = plain or {
        "en": f"{stem}_en",
        "zh": f"{stem}_zh",
        "zh_hk": f"{stem}_zh_hk",
    }
    for lang, key in mapping.items():
        if lang not in values:
            continue
        text = values[lang]
        if text is None:
            continue
        obj[key] = text
        cn_key = f"{stem}_zh_cn" if stem else "zh_cn"
        if lang == "zh" and cn_key in obj:
            obj[cn_key] = text


def restore_lesson_backup(filename: str) -> dict:
    path = resolve_yaml(filename)
    if path is None:
        return {"ok": False, "error": "Lesson file not found."}
    bak = path.with_suffix(path.suffix + ".bak")
    if not bak.exists():
        return {"ok": False, "error": "No backup yet. Save once in Author to create a .bak."}
    path.write_text(bak.read_text(encoding="utf-8"), encoding="utf-8")
    invalidate_list_cache()
    invalidate_paint_cache(path.stem)
    return {"ok": True, "file": path.name, "restored": bak.name}


_STAGE_SUFFIXES = ("image", "en", "zh", "zh_cn", "zh_hk")
MAX_OVERLAY_STAGES = 8


def _overlay_stages(beat: dict) -> list[str]:
    """Stage names s1..sN of a beat split into overlay stages (up to 8).

    A beat is staged when it carries per-stage slide pictures (s1_image ...)
    or per-stage speech keys (s1_en ...), even when every stage's speech is
    still empty, so the Author tab can offer one speech box per stage.
    """
    last = 0
    for i in range(1, MAX_OVERLAY_STAGES + 1):
        keys = [f"{prefix}{i}_{suf}" for prefix in ("s", "stage") for suf in _STAGE_SUFFIXES]
        if any(key in beat for key in keys):
            last = i
    return [f"s{i}" for i in range(1, last + 1)]


def _has_nonempty_trio(values: Any) -> bool:
    return isinstance(values, dict) and any(str(v or "").strip() for v in values.values())


def _beat_has_stage_speech_keys(beat: dict, stem: str) -> bool:
    if not re.fullmatch(r"s[1-8]", stem):
        return False
    idx = stem[1:]
    keys = [f"{prefix}{idx}_{suf}" for prefix in ("s", "stage") for suf in ("en", "zh", "zh_cn", "zh_hk")]
    return any(key in beat for key in keys)


def _beat_has_whole_speech(beat: dict) -> bool:
    return any(str(beat.get(key) or "").strip() for key in ("en", "zh", "zh_cn", "zh_hk"))


def save_light_edits(filename: str, payload: dict) -> dict:
    path = resolve_yaml(filename)
    if path is None:
        return {"ok": False, "error": "Lesson file not found."}
    if payload.get("restore"):
        return restore_lesson_backup(filename)
    if path.parent.name in {"modules", "minicourses"} or _is_collection_yaml(path):
        data = load_module(path)
        data.pop("_path", None)
        _apply_trio(data, "title", payload.get("title"))
        _apply_trio(data, "objective", payload.get("objective"))
        bak = path.with_suffix(path.suffix + ".bak")
        if not bak.exists():
            bak.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        path.write_text(_dump_yaml(data), encoding="utf-8")
        invalidate_list_cache()
        invalidate_paint_cache(data.get("id") or path.stem)
        kind = "minicourse" if (path.parent.name == "minicourses" or data.get("kind") == "minicourse") else "module"
        return {"ok": True, "file": path.name, "kind": kind, "backup": bak.name}

    lesson = load_lesson(path)
    _apply_trio(lesson, "title", payload.get("title"))
    _apply_trio(lesson, "objective", payload.get("objective"))
    _apply_trio(lesson, "course", payload.get("course"))
    _apply_trio(lesson, "audience", payload.get("audience"))
    if payload.get("duration") not in (None, ""):
        try:
            lesson["duration_target_s"] = int(float(payload["duration"]))
        except (TypeError, ValueError):
            pass
    by_id: dict[str, list[dict[str, Any]]] = {}
    for existing in lesson.get("beats") or []:
        if isinstance(existing, dict):
            by_id.setdefault(str(existing.get("id") or ""), []).append(dict(existing))
    rebuilt: list[dict[str, Any]] = []
    for row in payload.get("beats") or []:
        bid = str(row.get("id") or "").strip() or f"beat-{len(rebuilt)+1}"
        orig_id = str(row.get("original_id") or "").strip()
        pool = by_id.get(orig_id) if orig_id else None
        if not pool:
            pool = by_id.get(bid)
        beat: dict[str, Any] = pool.pop(0) if pool else {"id": bid}
        beat["id"] = bid
        visual = (row.get("visual") or beat.get("visual") or "title_card").strip()
        beat["visual"] = visual
        title_values = row.get("title")
        title_optional = visual in {"deck_slide", "video_clip"}
        if title_optional and not any((title_values or {}).values()):
            # Untitled deck_slide / video_clip beats stay untitled. Do not invent
            # empty title_* keys that were never on the YAML.
            pass
        else:
            _apply_trio(beat, "title", title_values)
        fields = row.get("fields") or {}
        has_submitted_stage = any(
            _has_nonempty_trio(fields.get(f"s{i}"))
            for i in range(1, MAX_OVERLAY_STAGES + 1)
        )
        script = row.get("script") or {}
        has_submitted_whole = _has_nonempty_trio(script)
        zh_key = "zh_cn" if "zh_cn" in beat else "zh"
        if has_submitted_stage:
            for key in ("en", "zh", "zh_cn", "zh_hk"):
                beat.pop(key, None)
        elif has_submitted_whole:
            _apply_trio(
                beat,
                "",
                script,
                plain={"en": "en", "zh": zh_key, "zh_hk": "zh_hk"},
            )
        elif _overlay_stages(beat):
            if _beat_has_whole_speech(beat):
                if script:
                    _apply_trio(
                        beat,
                        "",
                        script,
                        plain={"en": "en", "zh": zh_key, "zh_hk": "zh_hk"},
                    )
            else:
                for key in ("en", "zh", "zh_cn", "zh_hk"):
                    beat.pop(key, None)
        else:
            _apply_trio(
                beat,
                "",
                script,
                plain={"en": "en", "zh": zh_key, "zh_hk": "zh_hk"},
            )
        if row.get("seconds") not in (None, ""):
            try:
                raw_seconds = float(row["seconds"])
            except (TypeError, ValueError):
                pass
            else:
                original_seconds = beat.get("seconds")
                if (
                    isinstance(original_seconds, int)
                    and not isinstance(original_seconds, bool)
                    and raw_seconds.is_integer()
                ):
                    beat["seconds"] = int(raw_seconds)
                elif isinstance(original_seconds, float):
                    beat["seconds"] = raw_seconds
                elif raw_seconds.is_integer():
                    beat["seconds"] = int(raw_seconds)
                else:
                    beat["seconds"] = raw_seconds
        for stem, values in fields.items():
            if stem in {"en", "zh", "zh_cn", "zh_hk", "id", "visual"}:
                continue
            if stem in {
                "video", "video_en", "video_zh", "video_zh_hk",
                "clip_start", "clip_end", "clip_fit", "clip_audio",
            }:
                if values in (None, ""):
                    beat.pop(stem, None)
                elif stem in {"clip_start", "clip_end"}:
                    beat[stem] = _keep_clip_number(beat.get(stem), values)
                else:
                    beat[stem] = values
                continue
            if not isinstance(values, dict):
                beat[stem] = values
                continue
            if (
                re.fullmatch(r"s[1-8]", stem)
                and not _has_nonempty_trio(values)
                and not _beat_has_stage_speech_keys(beat, stem)
            ):
                continue
            _apply_trio(beat, stem, values)
        if visual == "video_clip":
            for key in (
                "video", "video_en", "video_zh", "video_zh_hk",
                "clip_start", "clip_end", "clip_fit", "clip_audio",
            ):
                if key in row and key not in (row.get("fields") or {}):
                    value = row.get(key)
                    if value in (None, ""):
                        continue
                    if key in {"clip_start", "clip_end"}:
                        beat[key] = _keep_clip_number(beat.get(key), value)
                    else:
                        beat[key] = value
        rebuilt.append(beat)
    if rebuilt:
        lesson["beats"] = rebuilt
    if payload.get("quiz") is not None:
        quiz_rows = []
        for i, row in enumerate(payload["quiz"], start=1):
            if not isinstance(row, dict):
                continue
            quiz_rows.append({
                "id": str(row.get("id") or f"Q{i}").strip() or f"Q{i}",
                "original_id": row.get("original_id"),
                "type": row.get("type"),
                **({"correct": row["correct"]} if "correct" in row else {}),
                **{f"{stem}_{lang}": value
                   for stem in ("prompt", "answer", "options", "explanation")
                   for lang, value in (row.get(stem) or {}).items() if lang in QUIZ_LANGS},
            })
        lesson["quiz"] = merge_quiz_rows(lesson.get("quiz") or [], quiz_rows)
        for question in lesson["quiz"]:
            if question.get("type") != "multiple_choice":
                continue
            fields = quiz_fields(question)
            if question.get("answer") not in ("A", "B", "C", "D"):
                return {"ok": False, "error": "Choose the correct answer A–D for " + question["id"]}
            for lang in QUIZ_LANGS:
                choices = fields[f"options_{lang}"]
                if not isinstance(choices, list) or len(choices) != 4 or not all(str(c).strip() for c in choices):
                    return {"ok": False, "error": f"Enter four choices for {question['id']} ({lang})."}
    if payload.get("glossary") is not None:
        original_gloss = [row for row in (lesson.get("glossary") or []) if isinstance(row, dict)]
        gloss_out = []
        for index, row in enumerate(payload.get("glossary") or []):
            if not isinstance(row, dict):
                continue
            term = row.get("en") or ""
            prior = None
            if index < len(original_gloss) and str(original_gloss[index].get("en") or "") == str(term):
                prior = original_gloss[index]
            else:
                prior = next(
                    (item for item in original_gloss if str(item.get("en") or "") == str(term)),
                    None,
                )
            item = {}
            if prior:
                # Author inspect/save only edits the spoken trio. Keep lock and
                # extra keys such as zh_zh_hk that Excel roundtrip already preserves.
                item.update({
                    key: value
                    for key, value in prior.items()
                    if key not in {"en", "zh", "zh_hk", "zh_cn"}
                })
            item["en"] = term
            item["zh"] = row.get("zh") or ""
            item["zh_hk"] = row.get("zh_hk") or ""
            if row.get("lock"):
                item["lock"] = True
            elif "lock" in row and not row.get("lock"):
                item.pop("lock", None)
            gloss_out.append(item)
        lesson["glossary"] = gloss_out
    lesson["_yaml"] = str(path.resolve())
    errors = validate(lesson, glyphs=False, source=path)
    lesson.pop("_yaml", None)
    bak = path.with_suffix(path.suffix + ".bak")
    if not bak.exists():
        bak.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    path.write_text(_dump_yaml(lesson), encoding="utf-8")
    invalidate_list_cache()
    invalidate_paint_cache(lesson.get("id") or path.stem)
    return {
        "ok": True,
        "file": path.name,
        "kind": "lesson",
        "backup": bak.name,
        "errors": errors,
        "valid": not [e for e in errors if not e.startswith("Beat seconds")],
    }


def export_quiz_now(filename: str) -> dict:
    path = resolve_yaml(filename)
    if path is None:
        return {"ok": False, "error": "Select a lesson first."}
    if _is_collection_yaml(path):
        mod = load_module(path)
        lid = mod.get("id") or path.stem
        files = export_module_quiz(mod, lesson_out_dir(lid, module=(path.parent.name == "modules")))
    else:
        lesson = load_lesson(path)
        lid = lesson.get("id") or path.stem
        files = export_lesson_quiz(lesson, lesson_out_dir(lid, module=False))
    base_href = media_href(lid)
    urls = [f"{base_href}/quiz/{p.name}" for p in files]
    return {"ok": True, "id": lid, "files": urls, "count": len(files)}


def export_pdf_now(filename: str, kind: str = "") -> dict:
    path = resolve_yaml(filename)
    if path is None:
        return {"ok": False, "error": "Select a lesson or module first."}
    data = _load_console_yaml(path)
    lid = data.get("id") or path.stem
    try:
        kinds = ("slides",) if kind == "slides" else (("captions",) if kind == "captions" else ("slides", "captions"))
        files = export_preview_pdfs(lid, out_root(), kinds)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
    if not files:
        return {"ok": False, "error": "No slide or caption PNGs yet. Preview first."}
    base_href = media_href(lid)
    urls = [f"{base_href}/pdf/{p.name}" for p in files]
    return {"ok": True, "id": lid, "files": urls, "count": len(files)}


def _quiz_urls(lid: str) -> list[str]:
    folder = lesson_out_dir(lid) / "quiz"
    urls: list[str] = []
    if folder.is_dir():
        base_href = media_href(lid)
        urls.extend(f"{base_href}/quiz/{p.name}" for p in sorted(folder.iterdir()) if p.is_file())
    for child in _member_ids(lid):
        if child != lid:
            urls.extend(_quiz_urls(child))
    return urls


def _wipe_paint_tree(root: Path) -> list[str]:
    """Delete painted outputs only. Do not walk audio/."""
    if not root.is_dir():
        return []
    removed = []
    for name in ("slides", "preview", "clips", "pack", "captions", "srt", "covers"):
        target = root / name
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
            removed.append(name)
    cells = root / "cells"
    if cells.is_dir():
        for mp4 in list(cells.glob("*.mp4")):
            mp4.unlink(missing_ok=True)
            removed.append(mp4.name)
    return removed


def clear_lesson_cache(filename: str) -> dict:
    path = resolve_yaml(filename)
    if path is None:
        return {"ok": False, "error": "Select a lesson first."}
    try:
        data = _load_console_yaml(path)
        lid = data.get("id") or path.stem
    except Exception:
        lid = path.stem
        data = {}
    removed = _wipe_paint_tree(lesson_out_dir(lid))
    for child in _member_ids(lid):
        if child != lid:
            extra = _wipe_paint_tree(lesson_out_dir(child))
            removed.extend(f"{child}/{n}" for n in extra)
    invalidate_list_cache()
    invalidate_paint_cache(lid)
    return {"ok": True, "id": lid, "cleared": removed or ["(already empty)"]}


_LIST_CACHE: dict = {"key": None, "rows": []}
_FILE_PARSE_CACHE: dict[tuple[str, int, int], tuple[dict, list[str]]] = {}


_LANG_MARK = {
    "en": "EN",
    "zh": "简",
    "zh_cn": "简",
    "zhcn": "简",
    "hk": "繁",
    "zh_hk": "繁",
    "zhhk": "繁",
}


_CONSOLE_LANG_ORDER = ("en", "zh", "zh_hk")
_GAP_LANG_LABEL = {"EN": "en", "简": "zh", "繁": "zh_hk"}


def _declared_console_langs(lesson: dict) -> list[str] | None:
    """Explicit languages: in console codes (en, zh, zh_hk), or None for legacy lessons."""
    try:
        declared = declared_languages(lesson)
    except ValueError:
        return None
    if declared is None:
        return None
    return [code for code in _CONSOLE_LANG_ORDER if code in declared]


def _gap_language(gap: str) -> str | None:
    match = re.search(r"\((EN|简|繁)\)\s*$", str(gap))
    return _GAP_LANG_LABEL.get(match.group(1)) if match else None


def _lang_marks(names: list[str]) -> list[str]:
    seen: list[str] = []
    for raw in names:
        key = (raw or "").replace(".mp4", "")
        token = ""
        if "+" in key:
            token = "+".join(_LANG_MARK.get(p, p) for p in key.split("+"))
        elif key in _LANG_MARK:
            token = _LANG_MARK[key]
        elif "_" in key and key.rsplit("_", 1)[-1] in _LANG_MARK:
            token = _LANG_MARK[key.rsplit("_", 1)[-1]]
        elif "-" in key:
            head = key.split("-")[0]
            token = _LANG_MARK.get(head, "")
        if token and token not in seen:
            seen.append(token)
    order = {"EN": 0, "简": 1, "繁": 2}
    seen.sort(key=lambda t: (0 if t in order else 1, order.get(t, 9), t))
    return seen


def _folder_langs(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    names = [
        child.name
        for child in root.iterdir()
        if child.is_dir() and child.name != "_bars" and any(child.glob("*.png"))
    ]
    return _lang_marks(names)


def _video_langs(root: Path, cells_mp4s: list[str] | None = None) -> list[str]:
    if cells_mp4s is not None:
        return _lang_marks([Path(name).stem for name in cells_mp4s])
    cells = root / "cells"
    if not cells.is_dir():
        return []
    return _lang_marks([p.stem for p in cells.glob("*.mp4")])


def _paint_langs(
    lid: str,
    *,
    member_ids: list[str] | None = None,
    cells_mp4s: list[str] | None = None,
    root: Path | None = None,
) -> tuple[list[str], list[str], list[str]]:
    ldir = lesson_out_dir(lid, root=root)
    slides = list(_folder_langs(ldir / "slides"))
    caps = list(_folder_langs(ldir / "preview"))
    videos = list(_video_langs(ldir, cells_mp4s=cells_mp4s))
    members = _member_ids(lid) if member_ids is None else member_ids
    for child in members:
        if child == lid:
            continue
        cr = lesson_out_dir(child, root=root)
        for bucket, extra in (
            (slides, _folder_langs(cr / "slides")),
            (caps, _folder_langs(cr / "preview")),
            (videos, _video_langs(cr)),
        ):
            for token in extra:
                if token not in bucket:
                    bucket.append(token)
    return slides, caps, videos


def _list_cache_key() -> tuple[tuple[str, int, int] | tuple[str, int, str], ...]:
    parts: list[tuple[str, int, int] | tuple[str, int, str]] = []
    from catalog import iter_lesson_paths, iter_minicourse_paths, iter_module_paths

    for path in list(iter_lesson_paths()) + list(iter_module_paths()) + list(iter_minicourse_paths()):
        st = path.stat()
        parts.append((str(path), st.st_mtime_ns, st.st_size))
    root = out_root()
    for kind in ("lessons", "modules"):
        base = root / kind
        if not base.is_dir():
            continue
        for folder in base.iterdir():
            if not folder.is_dir():
                continue
            for sub in ("cells", "pack", "slides", "preview", "covers"):
                target = folder / sub
                if target.is_dir():
                    parts.append((str(target), target.stat().st_mtime_ns, target.name))
                    if sub in ("slides", "preview"):
                        for lang_dir in target.iterdir():
                            if lang_dir.is_dir() and lang_dir.name != "_bars":
                                parts.append((str(lang_dir), lang_dir.stat().st_mtime_ns, lang_dir.name))
    return tuple(parts)


def lesson_glyphs(filename: str) -> dict:
    path = resolve_yaml(filename)
    if path is None:
        return {"ok": False, "gaps": [], "error": "Lesson file not found."}
    if _is_collection_yaml(path):
        return {"ok": True, "file": path.name, "gaps": []}
    try:
        lesson = load_lesson(path)
        return {"ok": True, "file": path.name, "gaps": scan_lesson(lesson)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "gaps": [], "error": str(exc)}



_COVER_SPEECH = {"en": "en", "zh": "zh", "hk": "zh_hk"}


def _cover_within(name: str, declared: list[str]) -> bool:
    """True when a cover cell's speech and slide languages are both declared."""
    speech, _, slide = name.partition("+")
    langs = [_COVER_SPEECH.get(speech, speech)]
    if slide:
        langs.append(_COVER_SPEECH.get(slide, slide))
    return all(lang in declared for lang in langs)


def make_covers(filename: str, wanted: list[str] | None = None) -> dict:
    """Paint the YouTube covers for one short. No slides, no speech, no video."""
    path = resolve_yaml(filename)
    if path is None:
        return {"ok": False, "error": "Pick a short first. Covers are per video."}
    if path.parent.name in {"modules", "minicourses"}:
        return {"ok": False, "error": "Pick a short, not the mini-course. Covers are a few pictures for one video."}
    lesson = load_lesson(path)
    # Covers are a few pictures. Always paint the full speech x slides grid,
    # including the off-diagonal mixes. The video checkboxes do not apply.
    grid = [
        "en", "en+zh", "en+hk",
        "zh+en", "zh", "zh+hk",
        "hk+en", "hk+zh", "hk",
    ]
    declared = _declared_console_langs(lesson)
    if declared is not None:
        grid = [name for name in grid if _cover_within(name, declared)]
    cells = selected_cells(lesson, grid, allow_unavailable=True)
    cell_slides = {name: bilingual_pair(voice, cap, slide) for name, (voice, cap, slide) in cells.items()}
    out_dir = lesson_out_dir(lesson.get("id") or path.stem)
    cover_dir = out_dir / "covers"
    if cover_dir.is_dir():
        for old in cover_dir.glob("*.png"):
            old.unlink()
    write_cell_covers(path, lesson, cells, cell_slides, out_dir)
    covers = _cover_urls(lesson.get("id") or path.stem)
    return {"ok": True, "covers": covers, "count": len(covers), "languages": declared}


def lesson_outputs(filename: str) -> dict:
    path = resolve_yaml(filename)
    if path is None:
        return {"ok": False, "slides": [], "previews": [], "covers": [], "quiz": [], "cells": [], "pack": []}
    try:
        data = _load_console_yaml(path)
        lid = data.get("id") or path.stem
    except Exception:
        lid = path.stem
    return {
        "ok": True,
        "id": lid,
        "slides": _slide_urls(lid),
        "previews": _preview_urls(lid),
        "covers": _cover_urls(lid),
        "quiz": _quiz_urls(lid),
        "cells": _cell_urls(lid),
    }


def list_lessons() -> list[dict]:
    LESSONS.mkdir(exist_ok=True)
    MODULES.mkdir(exist_ok=True)
    key = _list_cache_key()
    with _list_cache_lock:
        if _LIST_CACHE["key"] == key and _LIST_CACHE["rows"]:
            return list(_LIST_CACHE["rows"])
    rows = []
    from catalog import iter_lesson_paths, iter_module_paths, iter_minicourse_paths, lesson_path as _lp

    root = out_root()
    lesson_files = iter_lesson_paths()
    module_files = iter_module_paths()
    minicourse_files = iter_minicourse_paths()
    parsed: dict[str, dict] = {}
    parsed_errors: dict[str, list[str]] = {}
    for path in lesson_files:
        try:
            st = path.stat()
            fkey = (str(path), st.st_mtime_ns, st.st_size)
        except OSError:
            fkey = (str(path), 0, 0)
        cached = _FILE_PARSE_CACHE.get(fkey)
        if cached is not None:
            parsed[path.stem], parsed_errors[path.stem] = cached
            continue
        try:
            les = load_lesson(path)
            errs = [e for e in _speech_errors(validate(les, glyphs=False), les) if not e.startswith("Beat seconds")]
        except Exception as exc:  # noqa: BLE001
            les, errs = {"id": path.stem, "title_en": path.name}, [str(exc)]
        parsed[path.stem] = les
        parsed_errors[path.stem] = errs
        if fkey[1]:
            _FILE_PARSE_CACHE[fkey] = (les, errs)
    files = lesson_files + module_files + minicourse_files
    for path in files:
        try:
            if path.parent.name in {"modules", "minicourses"}:
                lesson = load_module(path)
                errors = []
                if not lesson.get("id"):
                    errors.append("Missing field: id")
                ids = list(lesson.get("lessons") or [])
                if len(ids) < 2:
                    errors.append("A module needs at least two lessons.")
                for lid0 in ids:
                    if lid0 not in parsed and _lp(lid0) is None:
                        errors.append(f"Lesson not found: {lid0}.yaml")
            else:
                lesson = parsed[path.stem]
                errors = list(parsed_errors[path.stem])
        except Exception as exc:  # noqa: BLE001
            lesson, errors = {"id": path.stem, "title_en": path.name}, [str(exc)]
        lid = lesson.get("id") or path.stem
        kind = "module" if path.parent.name == "modules" else ("minicourse" if path.parent.name == "minicourses" else "lesson")
        ldir = lesson_out_dir(lid, root=root)
        cell_dir = ldir / "cells"
        cells = sorted(p.name for p in cell_dir.glob("*.mp4")) if cell_dir.exists() else []
        pack_dir = ldir / "pack"
        packs = sorted(p.name for p in pack_dir.glob("*.mp4")) if pack_dir.is_dir() else []
        member_ids = [str(x) for x in (lesson.get("lessons") or []) if x] if kind in {"module", "minicourse"} else []
        slide_langs, cap_langs, video_langs = _paint_langs(
            lid, member_ids=member_ids, cells_mp4s=cells, root=root,
        )
        children = []
        if kind in {"module", "minicourse"}:
            child_mode = "cross"
            for lid0 in lesson.get("lessons") or []:
                child_les = parsed.get(lid0)
                if child_les:
                    child_mode = "tri" if is_tri(child_les) else "cross"
                    children.append({
                        "file": f"{lid0}.yaml",
                        "id": lid0,
                        "title_en": child_les.get("title_en") or lid0,
                    })
                else:
                    children.append({"file": f"{lid0}.yaml", "id": lid0, "title_en": lid0})
            mode = child_mode
        else:
            mode = "tri" if is_tri(lesson) else "cross"
        rows.append(
            {
                "file": path.name,
                "id": lid,
                "title_en": lesson.get("title_en", ""),
                "title_zh": lesson.get("title_zh", ""),
                "title_zh_hk": lesson.get("title_zh_hk", ""),
                "kind": kind,
                "area": (lid.split("-")[0] if lid else path.stem.split("-")[0]),
                "children": children,
                "beats": len(lesson.get("lessons") or lesson.get("beats") or []),
                "valid": not errors,
                "errors": errors,
                "cells": cells,
                "slide_langs": slide_langs,
                "cap_langs": cap_langs,
                "video_langs": video_langs,
                "pack": packs,
                "slides": [],
                "previews": [],
                "quiz": [],
                "mode": mode,
                "tracks": script_langs(lesson),
                "declared": _declared_console_langs(lesson) if kind == "lesson" else None,
                "expected_cells": list(cells_for(lesson).keys()),
            }
        )
    with _list_cache_lock:
        _LIST_CACHE["key"] = key
        _LIST_CACHE["rows"] = rows
    return list(rows)


def invalidate_list_cache() -> None:
    with _list_cache_lock:
        _LIST_CACHE["key"] = None
        _LIST_CACHE["rows"] = []
        _FILE_PARSE_CACHE.clear()


def invalidate_paint_cache(lid: str) -> None:
    """Drop slide/preview stamps so the next preview paints from the saved YAML."""
    root = lesson_out_dir(lid)
    if not root.is_dir():
        return
    for folder in (root / "slides", root / "preview"):
        if not folder.is_dir():
            continue
        for stamp in folder.rglob("*.stamp"):
            stamp.unlink(missing_ok=True)
        mark = folder / ".stamp"
        if mark.is_file():
            mark.unlink(missing_ok=True)
        for sidecar in folder.rglob(".fit-warnings.json"):
            sidecar.unlink(missing_ok=True)


_CELL_LAB = {
    "en": "EN",
    "zh": "简",
    "hk": "繁",
    "zh_cn": "简",
    "zh_hk": "繁",
    "en+zh": "EN · 简 slides",
    "en+hk": "EN · 繁 slides",
    "zh+en": "简 · EN slides",
    "zh+hk": "简 · 繁 slides",
    "hk+en": "繁 · EN slides",
    "hk+zh": "繁 · 简 slides",
    "en+zh_hk": "EN · 繁 slides",
    "zh_hk+en": "繁 · EN slides",
}


_DUR_TAIL = re.compile(r"((?:\d+h\s+)?(?:\d+m\s+)?[\d.]+s)$")


def _split_timing_line(body: str) -> tuple[str, str] | None:
    raw = (body or "").strip()
    match = _DUR_TAIL.search(raw)
    if not match:
        return None
    name = raw[: match.start()].strip()
    if not name or name.startswith("total") or name.startswith("breakdown"):
        return None
    return name, match.group(1).strip()


def _timing_label(name: str) -> str:
    if name.startswith("video "):
        return _CELL_LAB.get(name[6:].strip(), name[6:].strip())
    if name.startswith("slides "):
        folder = name[7:].strip()
        return "slides · " + _CELL_LAB.get(folder, folder)
    if name.startswith("captions ") or name.startswith("caption "):
        folder = name.split(" ", 1)[-1].strip()
        if folder in {"preview", ""}:
            return "captions"
        return "captions · " + _CELL_LAB.get(folder, folder)
    return name


def _timing_report(log: str, fallback: str = "") -> str:
    """Group factory timing lines by short, then by language / version."""
    current = (fallback or "lesson").replace(".yaml", "")
    parts: list[tuple[str, list[tuple[str, str]]]] = []
    rows: list[tuple[str, str]] = []

    def flush() -> None:
        nonlocal rows
        if rows:
            parts.append((current, rows))
            rows = []

    for raw in (log or "").splitlines():
        line = raw.strip()
        if line.startswith("########"):
            flush()
            current = line.strip("# ").split()[0].replace(".yaml", "")
            continue
        if not line.lower().startswith("timing:"):
            continue
        parsed = _split_timing_line(line.split(":", 1)[-1])
        if not parsed:
            continue
        name, dur = parsed
        label = _timing_label(name)
        if label == current or label in {"slides", "caption preview", "captions"}:
            continue
        rows.append((label, dur))
    flush()
    if not parts:
        return ""
    by_lang: dict[str, list[str]] = {}
    lines = []
    for pid, items in parts:
        lines.append(pid)
        for name, dur in items:
            lines.append(f"  {name:<22} {dur}")
            if name in {"EN", "简", "繁"} or "voice" in name:
                by_lang.setdefault(name, []).append(dur)
        lines.append("")
    if by_lang:
        lines.append("By version")
        for name, durs in by_lang.items():
            lines.append(f"  {name:<22} {', '.join(durs)}")
    return "\n".join(lines).rstrip()


def _fmt_elapsed(seconds: float) -> str:
    seconds = max(0, int(seconds))
    minutes, sec = divmod(seconds, 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return f"{hours}:{minutes:02d}:{sec:02d}"
    return f"{minutes}:{sec:02d}"


def _parse_frac(text: str) -> tuple[int, int] | None:
    bits = (text or "").split()
    for bit in bits:
        if "/" in bit:
            a, b = bit.split("/", 1)
            if a.isdigit() and b.isdigit() and int(b) > 0:
                return int(a), int(b)
    return None


def _blend(lo: int, hi: int, a: int, b: int) -> int:
    return lo + int(round((hi - lo) * min(1.0, max(0.0, a / b))))


class ProgressMeter:
    """Map build-log lines onto a monotonic percent that matches real work."""

    def __init__(self, slides_only: bool = False, caption_preview: bool = False) -> None:
        self.slides_only = slides_only
        self.caption_preview = caption_preview
        self.pct = 2
        self.label = "Starting"
        self.detail = ""
        self.module_i = 1
        self.module_n = 1
        self.part = ""
        self.folder = ""

    def _bump(self, value: int) -> None:
        cap = 99 if self.module_n > 1 and self.module_i < self.module_n else 99
        self.pct = max(self.pct, min(cap, int(value)))

    def _band(self) -> tuple[int, int]:
        n = max(1, self.module_n)
        i = min(max(1, self.module_i), n)
        span = 90
        lo = 4 + int(span * (i - 1) / n)
        hi = 4 + int(span * i / n)
        return lo, max(lo + 1, hi)

    def _where(self) -> str:
        bits = []
        if self.module_n > 1:
            bits.append(f"{self.module_i}/{self.module_n}")
        if self.part:
            bits.append(self.part)
        if self.folder:
            bits.append(_CELL_LAB.get(self.folder, self.folder))
        return " · ".join(bits)

    def _set(self, label: str, detail: str = "") -> None:
        self.label = label
        self.detail = detail or self._where()

    def eat(self, line: str, friendly: tuple[str, str, int] | None) -> None:
        raw = (line or "").strip()
        low = raw.lower()
        if low.startswith("progress: module"):
            frac = _parse_frac(low)
            if frac:
                self.module_i, self.module_n = frac[0], max(1, frac[1])
            bits = raw.split()
            if "build" in bits:
                self.part = bits[bits.index("build") + 1]
            elif "part" in low:
                self.part = bits[-1]
            lo, _hi = self._band()
            self._bump(lo)
            self._set("Building section", self._where())
            return
        if raw.startswith("########"):
            token = raw.strip("# ").split()[0]
            if token:
                self.part = token
            self._set("Opening section", self._where())
            return
        if low.startswith("progress: slides"):
            frac = _parse_frac(low)
            folder = ""
            bits = raw.split()
            if len(bits) >= 4 and bits[2] not in {"start", "reuse"}:
                folder = bits[3] if bits[2].count("/") else bits[2]
            if "/" in (bits[2] if len(bits) > 2 else ""):
                folder = bits[3] if len(bits) > 3 else ""
            self.folder = folder or self.folder
            lo, hi = self._band()
            sub_hi = lo + int((hi - lo) * (0.55 if self.slides_only else 0.25))
            if frac:
                self._bump(_blend(lo + 1, sub_hi, frac[0], frac[1]))
            self._set("Painting slides", self._where() + (f" · folder {frac[0]}/{frac[1]}" if frac else ""))
            return
        if low.startswith("progress: preview"):
            frac = _parse_frac(low)
            bits = raw.split()
            if len(bits) >= 4:
                self.folder = bits[3]
            lo, hi = self._band()
            if frac:
                self._bump(_blend(lo + int((hi - lo) * 0.45), hi - 1, frac[0], frac[1]))
            self._set("Stamping captions", self._where() + (f" · {frac[0]}/{frac[1]}" if frac else ""))
            return
        if low.startswith("progress: speech"):
            frac = _parse_frac(low)
            lo, hi = self._band()
            if frac:
                self._bump(_blend(lo + int((hi - lo) * 0.25), lo + int((hi - lo) * 0.45), frac[0], frac[1]))
            self._set("Recording speech", self._where())
            return
        if low.startswith("progress: clip"):
            parts = [p for p in low.split() if "/" in p]
            lo, hi = self._band()
            if len(parts) >= 2:
                c = _parse_frac(parts[0])
                b = _parse_frac(parts[1])
                if c and b:
                    total = c[1] * b[1]
                    done = (c[0] - 1) * b[1] + b[0]
                    self._bump(_blend(lo + int((hi - lo) * 0.45), hi - 2, done, total))
            self._set("Encoding video", self._where() + " · " + raw.replace("progress:", "").strip())
            return
        if low.startswith("progress: concat") or low.startswith("progress: module-join"):
            frac = _parse_frac(low)
            lo, hi = self._band()
            if frac:
                self._bump(_blend(hi - 4, hi - 1, frac[0], frac[1]))
            name = raw.split()[-1]
            self._set("Joining video", name)
            return
        last_child = self.module_n <= 1 or self.module_i >= self.module_n
        if low.startswith("slides-only") or low.startswith("caption-preview") or low.startswith("timing: total"):
            if last_child:
                self._bump(99)
                self._set("Finishing", self._where())
            else:
                _, hi = self._band()
                self._bump(hi)
                self._set("Next section", self._where())
            return
        if friendly and friendly[0] not in {"Painting slides", "Build time", "Time by step", "Slides ready", "Caption preview ready"}:
            self._set(friendly[0], self._where() or friendly[1])


def _friendly_step(line: str) -> tuple[str, str, int] | None:
    text = (line or "").strip()
    if not text:
        return None
    rules = (
        ("########", "Opening lesson", 5),
        ("slide fonts", "Checking fonts", 10),
        ("glyph:", "Checking slide text", 12),
        ("slides-only", "Slides ready", 99),
        ("caption-preview", "Caption preview ready", 99),
        ("timing: total", "Section time", 0),
        ("timing: breakdown", "Section time", 0),
        ("tts retry", "Speech service hiccup; retrying", 42),
        ("replacing broken", "Re-recording a damaged audio file", 42),
        ("tts:", "Recording speech", 40),
        ("Could not read duration", "A leftover audio file is damaged", 40),
        ("titles:", "Choosing slide language", 20),
        ("silent master", "Building the picture", 70),
        ("motion:", "Setting dissolve and fade", 58),
        ("stage stills", "Drawing reveal frames", 55),
        ("clip:", "Encoding a section", 75),
        ("concat:", "Joining sections", 88),
        ("cell:", "Version ready", 90),
        ("experiment-pack", "Experiment pack ready", 100),
        ("pack:", "Writing experiment pack", 95),
        ("module concat", "Joining lessons", 90),
        ("module:", "Building module", 20),
        ("Skip cell", "Waiting on speech files", 60),
        ("FAILED", "This lesson failed", 0),
        ("INVALID", "The YAML did not pass checks", 0),
        ("speech.platform", "Speech service is unreachable", 40),
        ("ClientConnectorError", "Speech service is unreachable", 40),
        ("ConnectionReset", "Speech service dropped the connection", 40),
        ("Speech service dropped", "Speech service dropped the connection", 40),
    )
    low = text.lower()
    for needle, label, pct in rules:
        if needle.lower() in low:
            return label, text[:160], pct
    return None


def read_build_report(relative: str, root: Path) -> tuple[str, dict]:
    path = (root / relative).resolve()
    if not path.is_relative_to(root / "reports") or path.suffix != ".json":
        raise ValueError("Build report path must be within the reports folder.")
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data["items"]
    return "/media/" + quote(path.relative_to(root).as_posix()), {
        "mode": data["mode"],
        "verified": sum(a["kind"] == "video" for item in items for a in item["artifacts"]),
        "failed": sum(item["status"] == "failed" for item in items),
        "warnings": sum(len(item["warnings"]) for item in items),
        "problems": [f"{item['source']}: {item['error']}" for item in items if item.get("error")][:8],
        "cuts": [
            f"{item.get('lesson_id') or item['source']} / {name}: {cut['status']}"
            for item in items for name, cut in item["cuts"].items()
        ][:30],
    }


_FAIL_NEXT_STEPS = (
    ("requires a narration track", "Untick the videos for languages this lesson does not have, then try again."),
    ("no slides were rendered", "Run Preview slides only first, then Preview captions."),
    ("yaml file not found", "Pick the lesson again from the catalog on the left."),
)


def failure_summary(log: str) -> str:
    """Plain reason for a failed console job, plus a next step when one is known.

    The raw log ends with ``(exit N)``; that code alone tells a teacher nothing.
    """
    lines = [line.strip() for line in (log or "").splitlines() if line.strip()]
    lines = [line for line in lines if not re.fullmatch(r"\(exit -?\d+\)", line)]
    reason = ""
    for line in lines:
        if line.startswith("FAILED "):
            reason = line.split(": ", 1)[1] if ": " in line else line
            break
    if not reason:
        for line in reversed(lines):
            if "error" in line.lower() or "exception" in line.lower() or line.lower().startswith("traceback"):
                reason = line
                break
    if not reason:
        skip = re.compile(r"^(\d+ lesson build\(s\) failed|lesson-report:|build-report:|timing:|progress:)")
        useful = [line for line in lines if not skip.match(line)]
        reason = useful[-1] if useful else "See the log for details."
    reason = re.sub(r"^[A-Za-z]*Error: ", "", reason).strip()
    low = reason.lower()
    for needle, step in _FAIL_NEXT_STEPS:
        if needle in low:
            return f"{reason} {step}"
    return f"{reason} Open the log below for details."


def run_build(
    filename: str,
    force_tts: bool,
    labels: str,
    slides_only: bool = False,
    caption_preview: bool = False,
    options: dict | None = None,
    all_lessons: bool = False,
    preflight: bool = False,
) -> None:
    opts = options or {}
    path = resolve_yaml(filename) if filename else None
    if not all_lessons and path is None:
        with _job_lock:
            _job.update(status="error", log="YAML file not found.", step="Build failed", detail="YAML file not found.", pct=0, cells=[])
        return
    cmd = [sys.executable, str(FACTORY / "build.py"), "--out", str(out_root())]
    if all_lessons:
        cmd.append("--all")
    else:
        cmd.append(str(path))
    cmd += ["--labels", labels]
    if preflight:
        cmd.append("--preflight")
    if opts.get("local_audio"):
        cmd.append("--no-tts")
    if force_tts and not slides_only and not caption_preview and not opts.get("local_audio"):
        cmd.append("--force-tts")
    if slides_only:
        cmd.append("--slides-only")
    if caption_preview:
        cmd.append("--caption-preview")
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    cells = opts.get("cells")
    if isinstance(cells, list) and cells:
        cmd += ["--cells", ",".join(str(c) for c in cells)]
    elif isinstance(cells, str) and cells.strip():
        cmd += ["--cells", cells.strip()]
    if opts.get("match_titles"):
        cmd.append("--match-titles")
    if opts.get("theme"):
        cmd += ["--theme", str(opts["theme"])]
    mapping = {
        "voice_en": "VF_VOICE_EN",
        "voice_zh_cn": "VF_VOICE_ZH_CN",
        "voice_zh_hk": "VF_VOICE_ZH_HK",
        "tts_backend": "VF_TTS",
        "tts_rate": "VF_TTS_RATE",
        "tts_volume": "VF_TTS_VOLUME",
        "tts_pitch": "VF_TTS_PITCH",
        "caption_size": "VF_CAPTION_SIZE",
        "caption_align": "VF_CAPTION_ALIGN",
        "caption_lines": "VF_CAPTION_LINES",
        "caption_opacity": "VF_CAPTION_OPACITY",
        "caption_bar": "VF_CAPTION_BAR",
        "progress_bar": "VF_PROGRESS_BAR",
        "stage_cards": "VF_STAGE_CARDS",
        "experiment_pack": "VF_EXPERIMENT_PACK",
        "pack_speeds": "VF_PACK_SPEEDS",
        "pack_nocap": "VF_PACK_NOCAP",
        "still_fade": "VF_STILL_FADE",
        "beat_fade": "VF_BEAT_FADE",
    }
    for key, var in mapping.items():
        val = opts.get(key)
        if val is not None and str(val) != "":
            env[var] = str(val)
    with _job_lock:
        _job.update(
            status="running",
            log="Starting batch…" if all_lessons else "Starting build…\n",
            step="Starting",
            detail=path.name if path else "all lessons",
            pct=2,
            lesson="--all" if all_lessons else (path.name if path is not None else ""),
            cells=[],
            elapsed="0:00",
            elapsed_s=0,
            timing="",
            timing_total="",
            report_url="",
            report_summary={},
        )
    started = time.time()
    lesson = None
    meter = ProgressMeter(slides_only=slides_only, caption_preview=caption_preview)
    try:
        env["PYTHONUNBUFFERED"] = "1"
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
        )
        chunks: list[str] = []
        tail = ""
        assert proc.stdout is not None
        videos: list[str] = []
        report_url = ""
        report_summary: dict[str, Any] = {}
        output_root = out_root().resolve()
        for raw in proc.stdout:
            chunks.append(raw)
            tail = (tail + raw)[-12000:]
            if raw.startswith("build-video: "):
                relative = Path(json.loads(raw.removeprefix("build-video: ")))
                published = (output_root / relative).resolve()
                if published.is_relative_to(output_root) and published.is_file():
                    videos.append("/media/" + quote(published.relative_to(output_root).as_posix()))
            if raw.startswith("build-report: "):
                relative = json.loads(raw.removeprefix("build-report: "))
                report_url, report_summary = read_build_report(relative, output_root)
            parsed = _friendly_step(raw)
            elapsed_s = time.time() - started
            low = raw.strip().lower()
            with _job_lock:
                _job["log"] = tail
                _job["elapsed_s"] = elapsed_s
                _job["elapsed"] = _fmt_elapsed(elapsed_s)
                if low.startswith("timing: breakdown"):
                    _job["timing"] = raw.strip().split("breakdown", 1)[-1].strip()
                if low.startswith("timing: total"):
                    _job["timing_total"] = raw.strip().split("total", 1)[-1].strip()
                meter.eat(raw, parsed)
                _job["step"] = meter.label
                _job["detail"] = meter.detail
                _job["pct"] = meter.pct
        proc.wait()
        log = "".join(chunks) + ("" if proc.returncode == 0 else f"\n(exit {proc.returncode})")
        if all_lessons:
            lid = "batch"
            lesson_name = "--all"
        else:
            if path is None:
                with _job_lock:
                    _job.update(status="error", log="YAML file not found.", step="Build failed", detail="YAML file not found.", pct=0, cells=[])
                return
            try:
                lesson = _load_console_yaml(path)
            except Exception:
                if proc.returncode == 0:
                    raise
                lesson = {}
            lid = lesson.get("id") or path.stem
            lesson_name = path.name
        lesson_log = lesson_out_dir(lid) / "build.log" if lid != "batch" else out_root() / "last_build.log"
        latest = out_root() / "last_build.log"
        latest.parent.mkdir(parents=True, exist_ok=True)
        lesson_log.parent.mkdir(parents=True, exist_ok=True)
        stamp = f"\n===== console {lesson_name} =====\n"
        with latest.open("a", encoding="utf-8") as handle:
            handle.write(stamp + log)
        if not lesson_log.exists():
            lesson_log.write_text(stamp + log, encoding="utf-8")
        cell_urls = list(dict.fromkeys(videos))
        slides, previews = [], []
        if not all_lessons and not preflight:
            if path is None or not isinstance(lesson, dict):
                ids = [lid]
            else:
                ids = (lesson.get("lessons") or []) if _is_collection_yaml(path) else [lid]
            for child in ids:
                slides.extend(_slide_urls(child))
                previews.extend(_preview_urls(child))
        if preflight:
            has_output = bool(report_url)
        elif caption_preview:
            has_output = all_lessons or bool(previews)
        elif slides_only:
            has_output = all_lessons or bool(slides)
        else:
            has_output = bool(cell_urls)
        ok = proc.returncode == 0 and has_output
        invalidate_list_cache()
        elapsed_s = time.time() - started
        elapsed = _fmt_elapsed(elapsed_s)
        timing_total = elapsed
        report = _timing_report(log, lesson_name)
        done_step = ("Preflight passed" if ok else "Preflight failed") if preflight else (
            f"Done in {elapsed}" if ok else "Build failed"
        )
        done_detail = "Open Timing for a per-short, per-version split." if (ok and report) else (
            log.strip().splitlines()[-1] if log.strip() else "See the log"
        )
        if not ok:
            done_detail = failure_summary(log)
        with _job_lock:
            _job.update(
                status="ok" if ok else "error",
                log=log,
                step=done_step,
                detail=done_detail,
                pct=100 if ok else int(_job.get("pct") or 0),
                elapsed=elapsed,
                elapsed_s=elapsed_s,
                timing=report,
                timing_total=timing_total,
                report_url=report_url,
                report_summary=report_summary,
                lesson=lesson_name,
                cells=cell_urls,
                slides=slides,
                previews=previews,
                log_url="/media/last_build.log" if all_lessons else media_href(lid, "build.log"),
                latest_url="/media/last_build.log",
                log_path=_rel_to_root(latest if all_lessons else lesson_log),
                mode="batch" if all_lessons or lesson is None else ("tri" if is_tri(lesson) else "cross"),
            )
    except Exception as exc:  # noqa: BLE001
        elapsed_s = time.time() - started
        with _job_lock:
            _job.update(
                status="error",
                log=str(exc),
                step="Build failed",
                detail=str(exc),
                pct=int(_job.get("pct") or 0),
                elapsed=_fmt_elapsed(elapsed_s),
                elapsed_s=elapsed_s,
                cells=[],
            )


FAVICON_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    b'<rect width="32" height="32" rx="7" fill="#0b1f3a"/>'
    b'<text x="16" y="22" font-family="Arial,sans-serif" font-size="14" font-weight="700"'
    b' text-anchor="middle" fill="#d9b25f">VF</text></svg>'
)

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="vf-csrf" content="__CSRF_TOKEN__">
<link rel="icon" href="/favicon.ico" type="image/svg+xml">
<title>Video factory</title>
<style>
  :root {
    --navy:#0b1f3a;
    --navy-2:#16345a;
    --gold:#c4a35a;
    --gold-deep:#a4843d;
    --gold-soft:#e8d7a8;
    --gold-wash:#f6edd8;
    --cream:#f3eee6;
    --paper:#fffcf8;
    --ink:#141c28;
    --muted:#5a6473;
    --line:#ddd4c4;
    --ok:#1f6f5b;
    --ok-wash:#e8f2ee;
    --bad:#9b2c2c;
    --bad-wash:#f6e8e8;
    --shadow: 0 12px 28px rgba(11,31,58,.07);
    color-scheme: light;
  }
  * { box-sizing: border-box; }
  html, body { margin:0; }
  body {
    font-family: "Segoe UI", "Noto Sans", "Helvetica Neue", Arial, sans-serif;
    background:
      radial-gradient(820px 380px at 0% -8%, rgba(196,163,90,.16), transparent 58%),
      radial-gradient(640px 320px at 100% 0%, rgba(11,31,58,.07), transparent 52%),
      var(--cream);
    color: var(--ink);
    min-height: 100vh;
  }
  header.appbar {
    background: linear-gradient(180deg, var(--navy) 0%, #0a1a31 100%);
    color: #fff;
    padding: 22px 36px 20px;
    border-bottom: 3px solid var(--gold);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 24px;
  }
  .brand { display:flex; align-items:center; gap:16px; min-width:0; }
  .mark {
    width:44px; height:44px; border-radius:12px;
    background: linear-gradient(145deg, var(--gold), #a4843d);
    color: var(--navy);
    display:grid; place-items:center;
    font-weight:700; letter-spacing:.04em; font-size:15px;
    flex: 0 0 auto;
  }
  header h1 { margin:0; font-size:22px; font-weight:650; letter-spacing:.01em; }
  header .lede { margin:4px 0 0; color:rgba(255,255,255,.72); font-size:13px; line-height:1.45; }
  .status-chip {
    display:inline-flex; align-items:center; gap:8px;
    background: rgba(255,255,255,.08);
    border: 1px solid rgba(196,163,90,.35);
    color: var(--gold-soft);
    border-radius: 999px;
    padding: 8px 14px;
    font-size: 12px;
    letter-spacing: .04em;
    text-transform: uppercase;
    white-space: nowrap;
  }
  .status-chip i {
    width:8px; height:8px; border-radius:50%; background: var(--gold); display:block;
  }
  .status-chip.run i { background:#7ec8b4; box-shadow:0 0 0 4px rgba(126,200,180,.18); }
  .status-chip.ok i { background:#7ec8b4; }
  .status-chip.err i { background:#e08a8a; }
  main {
    display:grid;
    grid-template-columns: 320px minmax(0,1fr);
    gap: 22px;
    padding: 24px 28px 56px;
    align-items: start;
  }
  .sidebar { position: sticky; top: 18px; max-height: calc(100vh - 36px); overflow:auto; }
  .list-filter { display:flex; flex-wrap:wrap; gap:6px; margin:0 0 8px; }
  .list-filter button {
    flex:1; border:1px solid var(--line); background:#fff; color:var(--navy);
    border-radius:999px; padding:5px 8px; font-size:12px; font-weight:650; cursor:pointer;
  }
  .list-filter.areas button { flex:0 0 auto; padding:4px 10px; font-size:11px; letter-spacing:.04em; }
  .list-filter button.on { background:var(--navy); color:#fff; border-color:var(--navy); }
  #listsearch {
    width:100%; margin:0 0 10px; padding:7px 10px; border:1px solid var(--line);
    border-radius:8px; font:13px/1.3 inherit; background:#fff;
  }
  .list-head {
    font-size:11px; letter-spacing:.08em; text-transform:uppercase; color:#6b7380;
    font-weight:700; margin:12px 0 6px;
  }
  .child-link {
    display:inline-block; margin:0 6px 6px 0; padding:4px 8px; border-radius:8px;
    border:1px solid var(--line); background:#fff; font-size:12px; cursor:pointer; color:var(--navy);
  }
  .workspace { min-width: 0; }
  .wshead {
    background:#fff; border:1px solid var(--line); border-radius:12px;
    padding:12px 16px; margin:0 0 10px; font-size:15px;
    border-left:4px solid var(--gold);
  }
  .wshead b { color:var(--navy); }
  .wshead span { color:var(--muted); margin-left:8px; font-size:13px; }
  .wshead #mode { margin:4px 0 0; }
  .painted-row { display:flex; flex-wrap:wrap; gap:6px; margin:8px 0 0; }
  .painted-row[hidden] { display:none; }
  .painted-row .pill { font-size:12px; }
  .crumb-row { display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin:0 0 8px; font-size:13px; }
  .crumb-row[hidden] { display:none; }
  .crumb {
    border:1px solid var(--line); background:#fff; color:var(--navy);
    border-radius:999px; padding:3px 10px; font-size:12px; font-weight:700; cursor:pointer;
  }
  .crumb:hover { border-color:var(--navy); }
  .crumb-sep { color:var(--muted); font-weight:700; }
  .lesson.ctx { box-shadow: inset 3px 0 0 var(--gold); }
  .modnav { display:flex; flex-wrap:wrap; gap:6px; margin:8px 0 0; }
  .modnav[hidden] { display:none; }
  .modnav button {
    border:1px solid var(--line); background:#fff; color:var(--navy);
    border-radius:8px; padding:4px 9px; font-size:12px; font-weight:650; cursor:pointer;
  }
  .modnav button.on { background:var(--navy); color:#fff; border-color:var(--navy); }
  .modnav .modnav-mod { border-radius:999px; font-weight:700; }
  .dock {
    position: sticky; top: 0; z-index: 6;
    background: var(--cream);
    padding: 0 0 10px;
  }
  .tabs {
    display:flex; flex-wrap:wrap; gap:6px;
    background: #fff;
    border: 1px solid var(--line);
    border-radius: 12px;
    margin: 0;
    padding: 10px 12px;
    box-shadow: 0 8px 18px rgba(11,31,58,.05);
  }
  .tabs button {
    border:1px solid var(--line); background:#fff; color:var(--navy);
    border-radius:999px; padding:7px 13px; font-size:13px; font-weight:650;
    cursor:pointer;
  }
  .tabs button.on {
    background:var(--navy); color:#fff; border-color:var(--navy);
    box-shadow: 0 1px 0 var(--gold-deep);
  }
  .tabs button .count {
    display:inline-block; min-width:1.2em; margin-left:6px;
    font-size:11px; color:var(--gold-deep); font-weight:700;
  }
  .tabs button.on .count { color:var(--gold-soft); }
  .tab-panel { display:none; }
  .tab-panel.on { display:block; }
  .tab-panel > .card { margin-top:0; }
  section.card {
    background: var(--paper);
    border: 1px solid var(--line);
    border-radius: 16px;
    padding: 20px 20px 18px;
    box-shadow: var(--shadow);
  }
  section.card + section.card { margin-top: 16px; }
  .sec-head {
    display:flex; align-items:baseline; justify-content:space-between; gap:12px;
    margin: 0 0 14px;
  }
  h2 {
    margin:0;
    font-size:12px;
    letter-spacing:.14em;
    text-transform:uppercase;
    color:#6b7380;
    font-weight:700;
  }
  .hint { color:var(--muted); font-size:13px; line-height:1.5; margin:0 0 14px; }
  .howto { margin:0 0 16px; padding:12px 14px; background:var(--gold-wash); border-radius:12px; border:1px solid var(--line); }
  .howto ol { margin:8px 0 0; padding-left:18px; color:#3d4754; font-size:13px; line-height:1.55; }
  .howto li { margin:0 0 4px; }
  .def-note { font-size:12px; color:var(--muted); margin:4px 0 10px; }
  .badge-def {
    display:inline-block; margin-left:6px; padding:1px 7px; border-radius:999px;
    background:#eef6f1; color:#2f6b55; font-size:10px; letter-spacing:.04em;
    text-transform:uppercase; font-weight:700; vertical-align:middle;
  }
  .motion-grid { display:grid; grid-template-columns:1fr 1fr; gap:12px; width:100%; }
  .mix-grid {
    display:grid;
    grid-template-columns: minmax(92px, 120px) 1fr 1fr 1fr;
    gap:8px;
    align-items:center;
    margin-top:8px;
  }
  .mix-grid .mh, .mix-grid .rh {
    font-size:11px; color:#6a7380; font-weight:650; letter-spacing:.03em;
    text-transform:uppercase;
  }
  .mix-grid .mh { text-align:center; }
  .mix-grid label.cell {
    display:flex; align-items:center; justify-content:center; gap:6px;
    margin:0; padding:8px 6px; background:var(--paper); border-radius:10px;
    border:1px solid var(--line); font-size:12px; cursor:pointer;
  }
  .mix-grid label.cell.on { background:var(--gold-wash); border-color:var(--gold); }
  .mix-grid label.cell input { margin:0; }
  .speed-row {
    display:flex; flex-wrap:wrap; gap:8px; align-items:center;
    margin:8px 0 4px; font-size:13px;
  }
  .speed-row .lbl { color:#6a7380; font-size:11px; font-weight:650; letter-spacing:.04em; text-transform:uppercase; margin-right:4px; }
  .speed-row label.cell {
    display:flex; gap:6px; align-items:center;
    border:1px solid var(--line); border-radius:8px; padding:6px 10px; background:#fff;
  }
  .speed-row label.cell.on { background:var(--gold-wash); border-color:var(--gold); }
  .motion-field label { display:block; font-size:12px; font-weight:650; margin:0 0 6px; color:var(--ink); }
  .motion-field input[type=number] {
    width:100%; border:1px solid var(--line); border-radius:8px;
    padding:8px 10px; font:inherit; background:#fff;
  }
  .presets { display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; }
  .presets button {
    border:1px solid var(--line); background:#fff; border-radius:999px;
    padding:3px 9px; font-size:11px; cursor:pointer; color:var(--muted);
  }
  .presets button:hover, .presets button.on { border-color:var(--gold); color:var(--navy); background:#fff8ea; }
  .muted { color:var(--muted); font-size:12px; }
  .drop {
    display:block;
    box-sizing:border-box;
    border:1px dashed #c9bda8;
    background: #faf6ee;
    border-radius:12px;
    padding:18px 14px;
    text-align:center;
    margin-bottom:14px;
    color: var(--muted);
    font-size:13px;
    cursor:pointer;
    transition: border-color .15s, background .15s;
  }
  .drop:hover, .drop.over { border-color: var(--gold); background:#fff8ea; }
  .drop input { display:block; margin:10px auto 0; font-size:12px; max-width:100%; min-width:0; }
  .drop input::file-selector-button { max-width:100%; }
  .lesson {
    border:1px solid var(--line);
    background:#fff;
    border-radius:12px;
    padding:12px 13px 11px;
    margin:0 0 8px;
    cursor:pointer;
    transition: border-color .15s, box-shadow .15s, transform .15s;
  }
  .lesson:hover { border-color:#d3c4a2; box-shadow:0 4px 14px rgba(11,31,58,.06); }
  .lesson.on {
    border-color: var(--gold);
    background: linear-gradient(180deg, #fffaf0, #f7eed8);
    box-shadow: inset 3px 0 0 var(--gold);
  }
  .lesson-top { display:flex; align-items:center; justify-content:space-between; gap:8px; }
  .lesson b { display:block; font-size:14px; letter-spacing:.01em; }
  .lesson-title { margin:4px 0 8px; font-size:13px; color:#3d4754; line-height:1.35; }
  .meta-row { display:flex; flex-wrap:wrap; gap:6px; }
  .pill {
    display:inline-flex; align-items:center;
    border-radius:999px; padding:2px 8px;
    font-size:11px; letter-spacing:.02em;
    background:#eef1f4; color:#44505e;
  }
  .pill.ok { background:#e5f3ee; color:var(--ok); }
  .pill.bad { background:#f8e8e8; color:var(--bad); }
  .pill.gold { background:#f4ead3; color:#7a5d20; }
  .ok { color:var(--ok); } .bad { color:var(--bad); }
  .selected-box {
    background:var(--gold-wash);
    border:1px solid var(--line);
    border-radius:12px;
    padding:12px 14px;
    margin-bottom:14px;
  }
  .selected-box #sel { margin:0; font-size:14px; color:var(--ink); font-weight:600; }
  .selected-box #mode { margin:4px 0 0; }
  .group {
    border:1px solid var(--line);
    border-radius:12px;
    padding:12px 14px 8px;
    margin:0 0 12px;
    background:#fff;
  }
  .group h3 {
    margin:0 0 8px;
    font-size:11px;
    letter-spacing:.12em;
    text-transform:uppercase;
    color:#7a8492;
  }
  .checks { display:grid; grid-template-columns:1fr 1fr; gap:4px 16px; }
  .checks .span2 { grid-column: 1 / -1; }
  label.row {
    display:flex; gap:8px; align-items:center;
    margin:7px 0; font-size:13.5px; color:#243040;
  }
  label.field {
    display:flex; flex-direction:column; gap:5px;
    margin:0; font-size:12px; color:var(--muted); font-weight:600;
  }
  .fields { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
  select {
    width:100%;
    border:1px solid #d7d0c4;
    background:#fff;
    border-radius:8px;
    padding:8px 10px;
    font-size:13px;
    color:var(--ink);
  }
  select:focus { outline:2px solid rgba(196,163,90,.35); border-color:var(--gold); }
  .hint { margin:4px 0 8px; font-size:12px; color:var(--muted); line-height:1.45; }
  #shared_labels_wrap { margin:8px 0 0; }
  details.options {
    border:1px solid var(--line);
    border-radius:12px;
    background:#fff;
    padding:4px 14px 10px;
    margin: 0 0 14px;
  }
  details.options summary {
    cursor:pointer;
    list-style:none;
    padding:10px 0;
    font-size:13px;
    font-weight:650;
    color:var(--navy);
  }
  details.options summary::-webkit-details-marker { display:none; }
  details.options summary::after { content:" ▾"; color:var(--gold); }
  .opt-grid { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:12px 14px; }
  .actions {
    display:flex; flex-wrap:wrap; gap:8px;
    margin: 2px 0 10px;
  }
  .actions.primary { margin-top: 12px; }
  .actions.more { margin: 0 0 14px; }
  button, .btn {
    border:0; border-radius:10px;
    padding:10px 14px;
    font-size:13.5px;
    font-weight:650;
    cursor:pointer;
    letter-spacing:.01em;
  }
  button:disabled { opacity:.45; cursor:not-allowed; }
  #build {
    background: var(--navy);
    color:#fff;
    padding:12px 22px;
    font-size:15px;
    box-shadow: 0 6px 16px rgba(11,31,58,.18);
  }
  #build:hover { background: var(--navy-2); }
  .actions.more button {
    background:#fff;
    color:var(--navy);
    border:1px solid #d4cbb8;
    padding:7px 12px;
    font-size:12.5px;
    font-weight:600;
  }
  .progress {
    margin: 8px 0 0;
    padding: 12px 16px;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: #fff;
  }
  .progress-top {
    display:flex; justify-content:space-between; gap:12px; align-items:baseline;
    margin-bottom:8px;
  }
  .progress-top strong { font-size:15px; color:var(--ink); }
  .progress-top span { font-size:12px; color:var(--muted); }
  .progress-bar {
    height:8px; border-radius:99px; background:#ece6da; overflow:hidden;
  }
  body.busy { cursor: progress; }
  body.busy .workspace { pointer-events: none; }
  body.busy .dock { pointer-events: auto; }
  .dock.busy .progress { border-color: var(--gold); }
  .dock.busy #progstep::after { content: ""; }
  @keyframes vfpulse { 50% { opacity: .55; } }
  .dock.busy .progress-bar i { animation: vfpulse 1.2s ease-in-out infinite; }
  .progress-bar i {
    display:block; height:100%; width:0%;
    background: linear-gradient(90deg, var(--gold-deep), var(--gold));
    transition: width .25s ease;
  }
  .progress-detail {
    margin:8px 0 0; font-size:12px; color:var(--muted); line-height:1.4;
    min-height:1.2em;
  }
  .progress-timing {
    margin:6px 0 0;
    font-size:12px;
    color:var(--ink);
  }
  .progress-timing summary {
    cursor:pointer;
    font-weight:700;
    color:var(--navy);
  }
  .progress-timing pre {
    margin:8px 0 0;
    padding:10px 12px;
    background:#fff;
    color:#141c28;
    border:1px solid var(--line);
    border-radius:8px;
    font-size:13px;
    line-height:1.5;
    font-weight:550;
    white-space:pre-wrap;
    max-height:220px;
    overflow:auto;
  }
  .logbox {
    border:1px solid #1b2430;
    border-radius:12px;
    overflow:hidden;
    background:#111820;
  }
  .logbar {
    display:flex; justify-content:space-between; align-items:center; gap:12px;
    padding:8px 12px;
    background:#0c121a;
    color:#cfc6b4;
    font-size:11px;
    letter-spacing:.06em;
    text-transform:uppercase;
  }
  .logbar a { color:var(--gold-soft); text-decoration:none; }
  .logbar a:hover { text-decoration:underline; }
  pre {
    margin:0;
    background:#111820;
    color:#e8e0d0;
    padding:12px 14px;
    max-height:220px;
    overflow:auto;
    font-size:12px;
    line-height:1.45;
  }
  #logpath { margin:8px 0 0; }
  .grid { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
  .video-board { display:grid; gap:10px; align-items:start; margin:0 0 18px; }
  .video-board .head, .video-board .beat { display:contents; }
  .video-board .lbl {
    font-size:11px; color:#6a7380; padding-top:8px;
    letter-spacing:.04em; text-transform:uppercase; font-weight:650;
  }
  .video-block h3 {
    margin:0 0 8px; font-size:11px; letter-spacing:.12em; text-transform:uppercase; color:#7a8492;
  }
  .cell-card {
    background:#0d1520;
    border-radius:12px;
    overflow:hidden;
    border:1px solid #1c2734;
  }
  .cell-card header {
    padding:10px 12px 8px;
    background:#121b27;
    color:#d9d1c2;
  }
  .cell-card header strong { display:block; font-size:13px; }
  .cell-card header span { font-size:11px; color:#8b93a0; }
  video { width:100%; background:#000; display:block; }
  .slides, .preview-table { display:grid; gap:10px; align-items:start; }
  .slides .head, .slides .beat,
  .preview-table .head, .preview-table .beat { display:contents; }
  .slides .lbl, .preview-table .lbl {
    font-size:11px; color:#6a7380; padding-top:8px;
    letter-spacing:.04em; text-transform:uppercase; font-weight:650;
  }
  .slides figure, .preview-table figure {
    margin:0; background:#101820; border-radius:10px; overflow:hidden;
    border:1px solid #1d2834;
    transition: transform .15s ease, box-shadow .15s ease;
  }
  .slides figure:hover, .preview-table figure:hover {
    transform: translateY(-2px);
    box-shadow: 0 10px 22px rgba(11,31,58,.16);
  }
  .slides img, .preview-table img { width:100%; display:block; cursor:zoom-in; }
  #lightbox {
    position:fixed; inset:0; z-index:80; background:rgba(8,14,24,.88);
    display:flex; align-items:center; justify-content:center; padding:28px 72px 48px;
  }
  #lightbox[hidden] { display:none; }
  #lightbox img {
    max-width:min(1600px, calc(100vw - 160px)); max-height:calc(100vh - 88px);
    object-fit:contain; border-radius:8px; box-shadow:0 16px 40px rgba(0,0,0,.4);
  }
  #lightbox .lb-nav, #lightbox .lb-close {
    position:absolute; border:0; background:rgba(255,255,255,.12); color:#fff;
    font-size:28px; width:48px; height:48px; border-radius:999px; cursor:pointer;
  }
  #lightbox .lb-close { top:16px; right:16px; font-size:26px; }
  #lightbox .lb-prev { left:16px; }
  #lightbox .lb-next { right:16px; }
  #lightbox .lb-nav:hover, #lightbox .lb-close:hover { background:rgba(255,255,255,.28); }
  #lblabel { position:absolute; bottom:14px; left:0; right:0; text-align:center; color:#fff; font-size:13px; letter-spacing:.04em; }
  #lblangs { position:absolute; top:16px; left:50%; transform:translateX(-50%); display:flex; gap:6px; }
  #lblangs button {
    border:1px solid rgba(255,255,255,.28); background:rgba(255,255,255,.08); color:#fff;
    border-radius:999px; padding:4px 12px; font-size:12px; font-weight:700; cursor:pointer;
  }
  #lblangs button.on { background:#fff; color:#102038; }
  .slides figure.stack, .preview-table figure.stack { display:flex; flex-direction:column; gap:6px; padding:6px; background:#101820; }
  .slides figure.stack a, .preview-table figure.stack a { display:block; border-radius:8px; overflow:hidden; }
  .slides .lb-gap, .preview-table .lb-gap {
    min-height:72px; border-radius:8px; background:rgba(16,24,32,.35);
    border:1px dashed rgba(255,255,255,.12);
  }
  .slides figcaption, .preview-table figcaption {
    color:#c9c1b3; font-size:11px; padding:6px 8px; background:#161f2a;
  }
  .inspect-head { border:1px solid var(--line); border-radius:12px; background:#fff; padding:12px 14px; margin:0 0 12px; }
  .inspect-head .who { display:flex; flex-wrap:wrap; align-items:baseline; gap:8px 12px; margin:0 0 8px; }
  .inspect-head .who strong { font-size:15px; letter-spacing:.02em; }
  .inspect-head .who .ename { font-size:15px; font-weight:650; }
  .inspect-head .chips { display:flex; flex-wrap:wrap; gap:6px; }
  .inspect-head .chip {
    font-size:11px; font-weight:650; color:#4b5563; background:#f3eee6;
    border:1px solid var(--line); border-radius:999px; padding:2px 8px;
  }
  .inspect-dl { display:flex; flex-direction:column; }
  .inspect-dl .inspect-field:first-child { border-top:0; padding-top:2px; }
  .inspect-gaps { background:#f8eee6; border:1px solid #e4d0bc; border-radius:10px; padding:8px 12px; margin:0 0 12px; font-size:12px; color:#6a3b16; }
  .inspect-ok { background:var(--ok-wash); border:1px solid #b7c9ae; border-radius:10px; padding:8px 12px; margin:0 0 12px; font-size:12px; color:var(--ok); }
  .inspect-table { width:100%; border-collapse:collapse; font-size:12px; }
  .inspect-table th, .inspect-table td { border-bottom:1px solid var(--line); padding:8px 8px; vertical-align:top; text-align:left; }
  .inspect-table th { color:#6a7380; font-weight:650; letter-spacing:.03em; text-transform:uppercase; font-size:11px; }
  .inspect-table .lang { display:block; margin:0 0 4px; }
  .inspect-table .lang b { color:#6a7380; font-weight:650; margin-right:6px; }
  .inspect-table .miss { color:#9a3412; }
  .lang.opt { color:var(--muted); font-style:italic; }
  .inspect-beats { display:flex; flex-direction:column; gap:10px; max-height:min(70vh, 720px); overflow:auto; padding-right:4px; }
  .inspect-beat { border:1px solid var(--line); border-radius:12px; background:#fff; padding:10px 12px; }
  .inspect-beat h4 { margin:0 0 6px; font-size:13px; }
  .inspect-beat h4 span { color:var(--muted); font-weight:600; margin-left:8px; font-size:12px; }
  .inspect-field { display:grid; grid-template-columns: 88px minmax(0,1fr); gap:4px 10px; padding:6px 0; border-top:1px solid var(--line); font-size:12px; }
  .inspect-field .fname { color:#6a7380; font-weight:700; letter-spacing:.03em; text-transform:uppercase; font-size:11px; padding-top:2px; }
  .inspect-field .lang { display:block; margin:0 0 3px; }
  .edit-grid { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:8px 10px; margin:0; }
  .edit-grid.named { grid-template-columns:148px repeat(3, minmax(0,1fr)); align-items:start; }
  .edit-row { margin:0 0 14px; }
  .edit-name { padding-top:2px; }
  .edit-name strong { display:block; font-size:13px; color:var(--navy); font-weight:750; }
  .edit-name span { display:block; margin-top:3px; font-size:11px; color:var(--muted); font-weight:500; line-height:1.35; }
  .edit-label { font-size:12px; font-weight:700; color:var(--navy); }
  .edit-help { margin:2px 0 6px; font-size:12px; color:var(--muted); }
  @media (max-width: 900px) {
    .edit-grid.named { grid-template-columns:repeat(3, minmax(0,1fr)); }
    .edit-name { grid-column:1 / -1; }
  }
  .edit-card { border:1px solid var(--line); border-radius:10px; padding:10px 12px; margin:0 0 10px; background:#fff; }
  .edit-card h4 { margin:0 0 8px; font-size:13px; color:var(--navy); }
  .edit-card textarea {
    width:100%; min-height:54px; resize:vertical; border:1px solid #d7d0c4;
    border-radius:8px; padding:6px 8px; font:13px/1.4 ui-sans-serif, system-ui, sans-serif;
  }
  .edit-card textarea.tall { min-height:78px; }
  #saveedits { margin-top:4px; }
  .author-bar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:0 0 12px; }
  .author-bar .hint { margin:0; }
  .count-ok { color:var(--ok); font-size:11px; }
  .count-warn { color:#9a3412; font-size:11px; font-weight:650; }
  .beat-tools { display:flex; flex-wrap:wrap; gap:6px; margin:0 0 8px; }
  .beat-tools button, .ghost-btn {
    background:#fff; border:1px solid var(--line); border-radius:8px;
    padding:4px 8px; font-size:12px; cursor:pointer;
  }
  details.edit-card > summary {
    cursor:pointer; font-weight:650; color:var(--navy); list-style:none;
  }
  details.edit-card > summary::-webkit-details-marker { display:none; }
  .yaml-view { max-height:280px; overflow:auto; background:#121b27; color:#d9d1c2; padding:12px; border-radius:10px; font-size:11px; line-height:1.45; }
  .empty {
    border:1px dashed var(--line);
    border-radius:12px;
    padding:22px 16px;
    text-align:center;
    color:var(--muted);
    background:#faf7f1;
    font-size:13px;
  }
  .empty .empty-go {
    margin-top:12px;
    background:var(--navy);
    color:#fff;
    border:0;
    border-radius:10px;
    padding:8px 14px;
    font-size:13px;
    font-weight:650;
    cursor:pointer;
  }
  .catalog-toggle { display:none; }
  @media (max-width: 1080px) {
    main { grid-template-columns: 1fr; }
    .sidebar { position:static; max-height:none; }
    .opt-grid, .fields, .checks { grid-template-columns:1fr; }
    /* Keep the catalog short so the workspace stays in view; the list scrolls inside. */
    .sidebar #list { max-height:30vh; overflow:auto; overscroll-behavior:contain; padding-right:4px; }
    .sidebar.catalog-collapsed #list, .sidebar.catalog-collapsed #listsearch,
    .sidebar.catalog-collapsed #listfilter, .sidebar.catalog-collapsed #listarea { display:none; }
    .catalog-toggle { display:inline-flex; align-items:center; gap:6px; margin-left:auto; border:1px solid var(--line);
      background:#fff; color:var(--navy); border-radius:999px; padding:3px 10px; font-size:12px; cursor:pointer; }
    .sidebar .sec-head { display:flex; align-items:center; }
    .sidebar .drop { padding:10px 12px; margin-bottom:10px; }
  }
     .author-bar {position:sticky;top:0;z-index:8;background:#fffdf8;padding:14px;border-bottom:1px solid #ddd;}
 .editor-layout {display:grid;grid-template-columns:180px minmax(0,1fr);gap:20px;margin-top:16px;}
 .editor-nav {position:sticky;top:85px;align-self:start;max-height:75vh;overflow:auto;}
 .editor-nav button {display:block;text-align:left;width:100%;margin:6px 0;}
 .editor-nav button.active {background:#e8dfc7;}
 #beat-list {min-width:0;}
 #author [data-beat] {scroll-margin-top:100px;}
 #author textarea {min-height:85px;line-height:1.6;resize:vertical;font-size:15px;}
 #author .edit-grid.named {grid-template-columns:110px repeat(3,minmax(0,1fr));}
 #author [hidden] {display:none!important;}
 body.editing-wide [data-panel="author"] {position:fixed;inset:0;z-index:50;background:#f7f4ee;overflow:auto;padding:20px;}
 @media(max-width:1000px) {.editor-layout{grid-template-columns:1fr}.editor-nav{position:static;max-height:180px}#author .edit-grid.named{grid-template-columns:repeat(3,minmax(0,1fr))}#author .edit-name{grid-column:1/-1}}
 @media(max-width:650px) {#author .edit-grid,#author .edit-grid.named{grid-template-columns:1fr}}
  details.deck-import {
    border:1px solid var(--line); border-radius:12px; background:#fff;
    padding:4px 12px 10px; margin:0 0 14px;
  }
  details.deck-import > summary { cursor:pointer; padding:8px 0; font-size:13px; font-weight:650; color:var(--navy); }
  details.deck-import .hint { margin:4px 0 8px; }
  .deck-field { display:block; font-size:12px; margin:6px 0; color:var(--navy); }
  .deck-field[hidden], #deck-fallback-wrap[hidden], #deck-busy[hidden] { display:none !important; }
  #deck-busy { display:flex; align-items:center; gap:8px; font-size:12px; color:var(--navy); margin-top:8px; }
  #deck-busy .spin { width:12px; height:12px; border:2px solid #d9cdb6; border-top-color:var(--navy); border-radius:50%; animation:deckspin .8s linear infinite; }
  @keyframes deckspin { to { transform:rotate(360deg); } }
  .deck-result .deck-actions { display:flex; flex-wrap:wrap; gap:6px; margin-top:6px; }
  .deck-result .deck-actions button { margin-top:0; }
  details.deck-import.busy { opacity:.85; }
  #mixnote { margin:6px 0 0; }
  #mixnote:empty { display:none; }
  #sel span + span::before { content:''; }
  .head-kind::after { content:' '; white-space:pre; }
  .head-title { margin-left:6px; }
  .head-title + .head-title { margin-left:10px; color:var(--muted); }
  .deck-field input[type=file], .deck-field input[type=text] {
    display:block; width:100%; box-sizing:border-box; margin-top:3px; font-size:12px;
  }
  .deck-field input[type=text] { padding:5px 8px; border:1px solid var(--line); border-radius:8px; font:12px/1.3 inherit; }
  fieldset.deck-langs { border:0; padding:0; margin:8px 0 4px; font-size:12px; }
  fieldset.deck-langs legend { padding:0; font-weight:650; color:var(--navy); }
  fieldset.deck-langs label, .deck-check { display:inline-flex; align-items:center; gap:4px; font-size:12px; margin-right:8px; }
  .deck-check { display:flex; margin:4px 0; }
  #deck-go { margin-top:8px; width:100%; }
  .deck-result { font-size:12px; margin-top:8px; }
  .deck-result:empty { display:none; }
  .deck-result .deck-error { color:#a3261b; white-space:pre-wrap; }
  .deck-result ul { margin:4px 0 6px 16px; padding:0; }
  .deck-result li.deck-missing { color:#8a5a00; font-weight:650; }
  .deck-result button { margin-top:4px; }
</style>
</head>
<body>
<header class="appbar">
  <div class="brand">
    <div class="mark">VF</div>
    <div>
      <h1>Video factory</h1>
      <p class="lede">One lesson, three videos: English, Putonghua + Simplified, Cantonese + Traditional.</p>
    </div>
  </div>
  <div class="status-chip" id="jobchip"><i></i><span id="joblabel">Idle</span></div>
</header>
<main>
  <aside class="sidebar">
    <section class="card">
      <div class="sec-head"><h2>Catalog</h2><button type="button" class="catalog-toggle" id="catalogtoggle" aria-expanded="false">Show lessons</button></div>
      <label class="drop" id="drop">
        Drop a lesson file here, or choose a file
        <input type="file" id="file" accept=".yaml,.yml">
      </label>
      <details class="deck-import" id="deckimport">
        <summary>Import deck (Beamer / PowerPoint)</summary>
        <p class="hint">Turn a Beamer <code>.tex</code> or <code>.pdf</code>, or a PowerPoint <code>.pptx</code>, into an editable lesson under <code>lessons/</code>. Speaker notes become narration; nothing is invented and nothing is built.</p>
        <label class="deck-field">Deck file
          <input type="file" id="deck-file" accept=".pptx,.pdf,.tex">
        </label>
        <label class="deck-field" id="deck-tex-wrap" hidden>Beamer notes <code>.tex</code> (optional, for a PDF deck)
          <input type="file" id="deck-tex" accept=".tex">
        </label>
        <div id="deck-fallback-wrap" hidden>
          <label class="deck-field">Exported PDF (optional, if LaTeX or PowerPoint is unavailable)
            <input type="file" id="deck-pdf" accept=".pdf">
          </label>
          <label class="deck-field">Or slide images (optional PNG/JPEG files, or one .zip)
            <input type="file" id="deck-slides" accept=".png,.jpg,.jpeg,.zip" multiple>
          </label>
        </div>
        <label class="deck-field">Lesson id (optional)
          <input type="text" id="deck-id" placeholder="auto from file name" autocomplete="off" spellcheck="false">
        </label>
        <fieldset class="deck-langs">
          <legend>Languages</legend>
          <label><input type="checkbox" name="deck-lang" value="en" checked> English</label>
          <label><input type="checkbox" name="deck-lang" value="zh"> 普通话</label>
          <label><input type="checkbox" name="deck-lang" value="zh_hk"> 廣東話</label>
        </fieldset>
        <label class="deck-check"><input type="checkbox" id="deck-group"> Group overlays into staged slides</label>
        <label class="deck-check"><input type="checkbox" id="deck-xlsx"> Also export Excel workbook</label>
        <button type="button" id="deck-go">Import deck</button>
        <div id="deck-busy" role="status" aria-live="polite" hidden><span class="spin" aria-hidden="true"></span><span id="deck-busy-text">Importing…</span></div>
        <div id="deck-result" class="deck-result" role="status" aria-live="polite"></div>
      </details>
      <div class="list-filter" id="listfilter">
        <button type="button" data-filter="all" class="on">All</button>
        <button type="button" data-filter="lesson">Shorts</button>
        <button type="button" data-filter="module">Modules</button>
        <button type="button" data-filter="minicourse">Mini-courses</button>
      </div>
      <div class="list-filter areas" id="listarea"></div>
      <input id="listsearch" type="search" placeholder="Search id or title…" autocomplete="off">
      <div id="list"></div>
    </section>
  </aside>
  <div class="workspace">
    <div class="wshead" id="wshead">
      <div id="crumb" class="crumb-row" hidden></div>
      <div id="sel">Pick a short or a module on the left.</div>
      <div id="painted" class="painted-row" hidden></div>
      <div id="modnav" class="modnav" hidden></div>
      <p id="mode" class="muted"></p>
    </div>
    <div class="dock">
    <nav class="tabs" id="tabs">
      <button type="button" data-tab="build" class="on">Build</button>
      <button type="button" data-tab="author">Author</button>
      <button type="button" data-tab="check">Check</button>
      <button type="button" data-tab="slides">Slides <span class="count" id="tab-slides-n"></span></button>
      <button type="button" data-tab="covers">Covers <span class="count" id="tab-covers-n"></span></button>
      <button type="button" data-tab="captions">Captions <span class="count" id="tab-caps-n"></span></button>
      <button type="button" data-tab="quiz">Quiz <span class="count" id="tab-quiz-n"></span></button>
      <button type="button" data-tab="videos">Videos <span class="count" id="tab-vids-n"></span></button>
    </nav>
    <div class="progress" id="progress">
      <div class="progress-top">
        <strong id="progstep">Idle</strong>
        <span><span id="progelapsed">0:00</span> · <span id="progpct">0%</span></span>
      </div>
      <div class="progress-bar"><i id="progbar"></i></div>
      <p class="progress-detail" id="prognow">Choose a lesson, then make slides or build the videos.</p>
      <details class="progress-timing" id="buildreport" hidden>
        <summary id="reportsummary">Build report</summary>
        <p><a id="reportlink" target="_blank" rel="noopener">Open detailed report (JSON)</a></p>
        <pre id="reportdetail"></pre>
      </details>
      <details class="progress-timing" id="progtiming" hidden>
        <summary>Timing by short and version</summary>
        <pre id="progdetail"></pre>
      </details>
    </div>
    </div>
    <section class="tab-panel on" data-panel="build">
    <section class="card">
      <div class="howto" id="howto">
        <strong>Usual path</strong>
        <ol>
          <li>Pick a lesson on the left.</li>
          <li>Leave the three matched boxes ticked (the diagonal).</li>
          <li>Run preflight, preview the lesson, and build the selected videos.</li>
        </ol>
      </div>
      <div class="actions primary">
        <button id="preflight" type="button">Run preflight</button>
        <button id="build">Build this lesson</button>
      </div>
      <label><input type="checkbox" id="local_audio"> Use existing narration audio</label>
      <div class="actions more">
        <button id="slidesonly" type="button" title="Paint slides only. No speech, no video.">Preview slides only</button>
        <button id="captionpreview" type="button" title="Stamp caption chips on slides. No speech, no video.">Preview captions</button>
        <button id="makecovers" type="button" title="Paint the YouTube covers only. A few pictures, no speech, no video.">Make covers</button>
        <button id="exportquiz" type="button" title="Write student HTML, answer key, and CSV.">Export quiz</button>
        <button id="clearcache" type="button" title="Delete cached slides, caption previews, clips, and videos. Speech stays.">Paint this lesson from scratch</button>
      </div>
      <div class="group">
        <h3>Versions to make <span class="badge-def">default: matched diagonal</span></h3>
        <div class="mix-grid" id="mixgrid">
          <div></div>
          <div class="mh">Slides EN</div>
          <div class="mh">Slides 简</div>
          <div class="mh">Slides 繁</div>
          <div class="rh">Speech EN</div>
          <label class="cell"><input type="checkbox" data-cell="en" checked> EN</label>
          <label class="cell"><input type="checkbox" data-cell="en+zh"> 简</label>
          <label class="cell"><input type="checkbox" data-cell="en+hk"> 繁</label>
          <div class="rh">Speech 简</div>
          <label class="cell"><input type="checkbox" data-cell="zh+en"> EN</label>
          <label class="cell"><input type="checkbox" data-cell="zh" checked> 简</label>
          <label class="cell"><input type="checkbox" data-cell="zh+hk"> 繁</label>
          <div class="rh">Speech 繁</div>
          <label class="cell"><input type="checkbox" data-cell="hk+en"> EN</label>
          <label class="cell"><input type="checkbox" data-cell="hk+zh"> 简</label>
          <label class="cell"><input type="checkbox" data-cell="hk" checked> 繁</label>
        </div>
        <p class="hint" id="mixnote"></p>
      </div>
      <details class="options">
        <summary>Experiment pack, RA zip, faculty zip</summary>
      <div class="group">
        <h3>Experiment pack <span class="badge-def">grant treatments</span></h3>
        <p class="def-note">After the videos exist, write labelled copies for the trial: playback speed and a no-caption twin. Does not re-record speech. Uses ffmpeg atempo. A treatments.csv lists every file.</p>
        <label class="row"><input type="checkbox" id="experiment_pack"> Write experiment pack after this build</label>
        <div class="speed-row" id="packspeeds">
          <span class="lbl">Speeds</span>
          <label class="cell on"><input type="checkbox" data-speed="1" checked> 1×</label>
          <label class="cell on"><input type="checkbox" data-speed="1.25" checked> 1.25×</label>
          <label class="cell on"><input type="checkbox" data-speed="1.5" checked> 1.5×</label>
          <label class="cell on"><input type="checkbox" data-speed="2" checked> 2×</label>
        </div>
        <label class="row"><input type="checkbox" id="pack_nocap" checked> Also make a no-caption twin of each video</label>
      </div>
      <div class="group">
        <h3>RA review zip <span class="badge-def">one sitting</span></h3>
        <p class="def-note">YAML, Excel edit sheets, slide PDFs, caption PDFs, and built videos for the short or module now selected. No experiment-speed twins. Build slides and video first if the zip looks thin.</p>
        <div class="actions" style="margin:8px 0 0">
          <button id="bundle-ra" type="button">Zip this for RA</button>
        </div>
        <p class="hint" id="rahint">Lands in __OUT_ROOT__/_packs/ as RA-&lt;id&gt;.zip.</p>
        <h3>Course pack for faculty <span class="badge-def">pilots</span></h3>
        <p class="def-note">One A4 SOP plus videos, quizzes, and treatments already built for that course. No source YAML. Build the modules first if the zip looks thin.</p>
        <div class="actions" style="margin:8px 0 0">
          <button id="bundle-econ" type="button">Zip Economics</button>
          <button id="bundle-acc" type="button">Zip Accounting</button>
          <button id="bundle-gba" type="button">Zip GBA</button>
          <button id="bundle-lae" type="button">Zip LAE</button>
          <button id="bundle-game" type="button">Zip Game</button>
        </div>
        <p class="hint" id="bundlehint">Lands in __OUT_ROOT__/_packs/ as CUHK-VF-ECON.zip and the other course names.</p>
      </div>
      </details>
      <details class="options">
        <summary>Advanced — leave closed unless you need to change a default</summary>
        <p class="def-note" style="margin-top:10px">Recommended: progress bar on, card reveal on, dissolve 0.18s, no fade-to-black between sections, slide language follows the video, do not re-record speech if audio already exists.</p>
        <div class="checks">
          <label class="row span2"><input type="checkbox" id="force"> Re-record speech <span class="badge-def">off</span></label>
          <label class="row span2"><input type="checkbox" id="progress_bar" checked> Gold progress bar at the top <span class="badge-def">on</span></label>
          <label class="row span2"><input type="checkbox" id="stage_cards" checked> Reveal cards one by one in a section <span class="badge-def">on</span></label>
          <div class="motion-grid span2">
            <div class="motion-field">
              <label for="still_fade">Card dissolve (seconds) <span class="badge-def">0.18</span></label>
              <input id="still_fade" type="number" min="0" max="0.5" step="0.02" value="0.18">
              <div class="presets" data-for="still_fade">
                <button type="button" data-v="0">cut</button>
                <button type="button" data-v="0.12">0.12</button>
                <button type="button" data-v="0.18" class="on">0.18</button>
                <button type="button" data-v="0.30">0.30</button>
              </div>
            </div>
            <div class="motion-field">
              <label for="beat_fade">Fade to black between sections (seconds) <span class="badge-def">off</span></label>
              <input id="beat_fade" type="number" min="0" max="0.5" step="0.02" value="0">
              <div class="presets" data-for="beat_fade">
                <button type="button" data-v="0" class="on">cut</button>
                <button type="button" data-v="0.08">0.08</button>
                <button type="button" data-v="0.12">0.12</button>
                <button type="button" data-v="0.20">0.20</button>
              </div>
            </div>
          </div>
        </div>
        <div class="group" style="margin-top:14px">
          <h3>Slide titles</h3>
          <label class="row"><input type="checkbox" id="match_titles" checked> Slide language follows the video <span class="badge-def">on</span></label>
          <p class="hint" id="titles_hint">Speech and captions stay on their own languages. This only changes words painted on the slide.</p>
          <div class="fields" id="shared_labels_wrap">
            <label class="field">Same title language on every video
              <select id="labels">
                <option value="en">English on all slides</option>
                <option value="zh">Simplified Chinese on all slides</option>
                <option value="zh_hk">Traditional Chinese on all slides</option>
              </select>
            </label>
          </div>
        </div>
        <div class="fields">
          <label class="field">Slide theme <span class="badge-def">cuhk-navy</span>
            <select id="theme"></select>
          </label>
        </div>
        <h3 style="margin-top:16px">Voice and captions</h3>
        <div class="opt-grid" style="margin-top:6px">
        <label class="field">Speech service
          <select id="tts_backend">
            <option value="edge" selected>Edge (free)</option>
            <option value="google">Google Cloud TTS</option>
            <option value="edge-then-google">Edge, then Google if Edge fails</option>
          </select>
        </label>
        <p class="hint span2" id="tts_hint">Edge is free and needs no key. Google needs an API key in VF_GOOGLE_TTS_KEY, GOOGLE_API_KEY, a .env in the video-factory root, or secrets/google-tts-key.txt. A service-account JSON is not an API key. Restart the console after you set the key.</p>
        <label class="field">English voice
          <select id="voice_en">
            <option value="en-US-GuyNeural">Guy (US male)</option>
            <option value="en-US-JennyNeural">Jenny (US female)</option>
            <option value="en-GB-RyanNeural">Ryan (UK male)</option>
            <option value="en-GB-SoniaNeural">Sonia (UK female)</option>
            <option value="en-HK-SamNeural">Sam (HK English male)</option>
            <option value="en-HK-YanNeural">Yan (HK English female)</option>
          </select>
        </label>
        <label class="field">Putonghua voice
          <select id="voice_zh_cn">
            <option value="zh-CN-YunxiNeural">Yunxi (male)</option>
            <option value="zh-CN-YunyangNeural">Yunyang (male, news)</option>
            <option value="zh-CN-XiaoxiaoNeural">Xiaoxiao (female)</option>
            <option value="zh-CN-XiaoyiNeural">Xiaoyi (female)</option>
          </select>
        </label>
        <label class="field">Cantonese voice
          <select id="voice_zh_hk">
            <option value="zh-HK-WanLungNeural">WanLung (male)</option>
            <option value="zh-HK-HiuMaanNeural">HiuMaan (female)</option>
            <option value="zh-HK-HiuGaaiNeural">HiuGaai (female)</option>
          </select>
        </label>
        <label class="field">Speech rate
          <select id="tts_rate">
            <option value="-20%">−20%</option>
            <option value="-10%">−10%</option>
            <option value="+0%" selected>normal</option>
            <option value="+10%">+10%</option>
            <option value="+20%">+20%</option>
          </select>
        </label>
        <label class="field">Speech volume
          <select id="tts_volume">
            <option value="-20%">−20%</option>
            <option value="-10%">−10%</option>
            <option value="+0%" selected>normal</option>
            <option value="+10%">+10%</option>
            <option value="+20%">+20%</option>
          </select>
        </label>
        <label class="field">Speech pitch
          <select id="tts_pitch">
            <option value="-20Hz">−20 Hz</option>
            <option value="-10Hz">−10 Hz</option>
            <option value="+0Hz" selected>normal</option>
            <option value="+10Hz">+10 Hz</option>
            <option value="+20Hz">+20 Hz</option>
          </select>
        </label>
        <label class="field">Caption size
          <select id="caption_size">
            <option value="34">small 34</option>
            <option value="42" selected>chip 42</option>
            <option value="48">large 48</option>
          </select>
        </label>
        <label class="field">Caption align
          <select id="caption_align">
            <option value="left">left</option>
            <option value="center" selected>center</option>
          </select>
        </label>
        <label class="field">Caption max lines
          <select id="caption_lines">
            <option value="1" selected>1</option>
            <option value="2">2</option>
            <option value="3">3</option>
          </select>
        </label>
        <label class="field">Caption opacity
          <select id="caption_opacity">
            <option value="60">60%</option>
            <option value="72" selected>72%</option>
            <option value="88">88%</option>
          </select>
        </label>
        </div>
      </details>
      <details class="options">
        <summary>Show log</summary>
      <div class="logbox">
        <div class="logbar">
          <span>Raw build output</span>
          <span>
            <a id="loglink" href="/media/last_build.log" target="_blank">last_build.log</a>
            ·
            <a id="lessonlog" href="#" target="_blank">lesson log</a>
          </span>
        </div>
        <pre id="log">Idle.</pre>
      </div>
      <p class="muted" id="logpath">Logs: <a href="/media/last_build.log" id="logpathlink">__OUT_ROOT__/last_build.log</a></p>
      </details>
    </section>
    </section>
    <section class="tab-panel" data-panel="author">
    <section class="card">
      <div class="sec-head"><h2>Author</h2></div>
      <p class="hint">RA workspace. Fix speech here, or download Excel, edit the yellow cells, and import. YAML stays the file the factory builds from. Save and import keep a one-time .bak.</p>
      <div id="author"><div class="empty">Pick a short on the left.</div></div>
    </section>
    </section>
    <section class="tab-panel" data-panel="check">
    <section class="card">
      <div class="sec-head"><h2>Check</h2></div>
      <p class="hint">Read-only audit. Gaps, field table, raw YAML. Edit in Author.</p>
      <div id="inspect"><div class="empty">Pick a short or a module on the left.</div></div>
    </section>
    </section>
    <section class="tab-panel" data-panel="slides">
    <section class="card">
      <div class="sec-head"><h2>Slides</h2></div>
      <p class="hint">One frame per section and language. Click a frame to open it full size.</p>
      <div class="slides" id="slides"><div class="empty">Slides appear here after a preview or a build.<p><button type="button" class="empty-go" data-run="slidesonly">Preview slides only</button></p></div></div>
    </section>
    </section>
    <section class="tab-panel" data-panel="covers">
    <section class="card">
      <div class="sec-head"><h2>Covers</h2></div>
      <p class="hint">One 1920×1080 YouTube cover per cell. The title is the lesson title. The panels say the slide language and the speech language.</p>
      <div class="slides" id="covers"><div class="empty">No covers yet.<p><button type="button" class="empty-go" data-run="makecovers">Make covers</button></p></div></div>
    </section>
    </section>
    <section class="tab-panel" data-panel="captions">
    <section class="card">
      <div class="sec-head"><h2>Captions</h2></div>
      <p class="hint">The spoken line is split across the section. With card reveal on, each step gets its own caption chip.</p>
      <div class="preview-table" id="previews"><div class="empty">No caption previews yet.<p><button type="button" class="empty-go" data-run="captionpreview">Preview captions</button></p></div></div>
    </section>
    </section>
    <section class="tab-panel" data-panel="quiz">
    <section class="card">
      <div class="sec-head"><h2>Quiz</h2></div>
      <p class="hint">100 points from the YAML quiz block and takeaway q1/q2. Student sheet has no answers. The key is for marking.</p>
      <div id="quizbox"><div class="empty">No quiz files yet.<p><button type="button" class="empty-go" data-run="exportquiz">Export quiz</button></p></div></div>
    </section>
    </section>
    <section class="tab-panel" data-panel="videos">
    <section class="card">
      <div class="sec-head"><h2>Videos</h2></div>
      <p class="hint">One column per language. On a module: combined unit first, then each short in lesson order.</p>
      <div id="cells"><div class="empty">No videos yet.<p><button type="button" class="empty-go" data-run="build">Build this lesson</button></p></div></div>
    </section>
    </section>
  </div>
</main>
<div id="lightbox" hidden>
  <button type="button" class="lb-close" data-lb="close" aria-label="Close">×</button>
  <button type="button" class="lb-nav lb-prev" data-lb="prev" aria-label="Previous">‹</button>
  <img id="lbimg" alt="">
  <button type="button" class="lb-nav lb-next" data-lb="next" aria-label="Next">›</button>
  <div id="lblangs"></div>
  <div id="lblabel"></div>
</div>
<script>
let selected = null;
let selectedMeta = null;
let moduleContext = null;
function showTab(name) {
  document.querySelectorAll('#tabs [data-tab]').forEach(b => b.classList.toggle('on', b.dataset.tab === name));
  document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('on', p.dataset.panel === name));
  try { localStorage.setItem('vf-tab', name); } catch (e) {}
}
function tabCount(id, n) {
  const el = document.getElementById(id);
  if (el) el.textContent = n ? String(n) : '';
}
const TAB_STATUS = {
  slides: ['Slides', 'tab-slides-n', 'slide'],
  covers: ['Covers', 'tab-covers-n', 'cover'],
  captions: ['Captions', 'tab-caps-n', 'caption frame'],
  quiz: ['Quiz', 'tab-quiz-n', 'quiz file'],
  videos: ['Videos', 'tab-vids-n', 'video']
};
document.getElementById('tabs').onclick = (ev) => {
  const btn = ev.target.closest('[data-tab]');
  if (!btn) return;
  showTab(btn.dataset.tab);
  if (document.body.classList.contains('busy')) return;
  const tab = btn.dataset.tab;
  const info = TAB_STATUS[tab];
  const names = {build:'Build', author:'Author', check:'Check'};
  if (!info) {
    if (!selected) { setJob('', 'Idle'); setProgress('Idle', 0, 'Choose a lesson, then make slides or build the videos.'); return; }
    setJob('', 'Selected');
    setProgress(names[tab] || 'Idle', 0, lessonLabel(selectedMeta, selected) + ' selected.');
    return;
  }
  if (!selected) { setProgress('Idle', 0, 'Choose a lesson, then make slides or build the videos.'); return; }
  const countEl = document.getElementById(info[1]);
  const n = countEl ? (parseInt(countEl.textContent, 10) || 0) : 0;
  const id = lessonLabel(selectedMeta, selected);
  setJob(n ? 'ok' : '', n ? info[0] + ' ready' : 'Selected');
  setProgress(info[0], n ? 100 : 0, id + ' · ' + (n ? n + ' ' + info[2] + (n === 1 ? '' : 's') : 'none yet'));
};
document.querySelector('.workspace').addEventListener('click', (ev) => {
  const go = ev.target.closest('[data-run]');
  if (go) {
    if (go.dataset.run === 'makecovers') { makeCovers(); return; }
    const target = document.getElementById(go.dataset.run);
    if (target) target.click();
    return;
  }
  const a = ev.target.closest('a.lb-open');
  if (!a) return;
  ev.preventDefault();
  const box = a.closest('#slides, #previews, #covers');
  openLightboxFrom(a, box);
});
const LB_LANG = {en:'English', zh:'简体', hk:'繁體', zh_cn:'简体', zh_hk:'繁體', 'en+zh':'EN · 简', 'zh+en':'简 · EN', 'en+hk':'EN · 繁', 'hk+en':'繁 · EN', 'zh+hk':'简 · 繁', 'hk+zh':'繁 · 简'};
let lbByLang = {};
let lbLangs = [];
let lbLang = '';
let lbIdx = 0;
function lbItems() { return lbByLang[lbLang] || []; }
function paintLightbox() {
  const items = lbItems();
  const img = document.getElementById('lbimg');
  const lab = document.getElementById('lblabel');
  const chips = document.getElementById('lblangs');
  if (!img || !items.length) return;
  img.src = items[lbIdx].url;
  const name = (items[lbIdx].url.split('/').pop() || '').split('?')[0];
  if (lab) lab.textContent = (LB_LANG[lbLang]||lbLang) + '  ·  ' + (lbIdx + 1) + ' / ' + items.length + '  ·  ' + name + '   ← →  same language   ↑ ↓  language';
  if (chips) {
    chips.innerHTML = lbLangs.map(l => '<button type="button" class="'+(l===lbLang?'on':'')+'" data-lb-lang="'+l+'">'+(LB_LANG[l]||l)+'</button>').join('');
  }
}
function openLightboxFrom(anchor, box) {
  const nodes = Array.from((box || document).querySelectorAll('a.lb-open'));
  lbByLang = {};
  nodes.forEach(n => {
    const lang = n.dataset.lang || 'en';
    (lbByLang[lang] = lbByLang[lang] || []).push({url: n.getAttribute('href'), core: n.dataset.core || ''});
  });
  lbLangs = Object.keys(lbByLang);
  lbLang = anchor.dataset.lang || lbLangs[0] || 'en';
  const url = anchor.getAttribute('href');
  const list = lbItems();
  lbIdx = Math.max(0, list.findIndex(it => it.url === url));
  const overlay = document.getElementById('lightbox');
  if (overlay) overlay.hidden = false;
  paintLightbox();
}
function closeLightbox() {
  const box = document.getElementById('lightbox');
  if (box) box.hidden = true;
  lbByLang = {};
  lbLangs = [];
}
function stepLightbox(d) {
  const items = lbItems();
  if (!items.length) return;
  lbIdx = (lbIdx + d + items.length) % items.length;
  paintLightbox();
}
function switchLbLang(lang) {
  if (!lang || !lbByLang[lang]) return;
  const cur = (lbItems()[lbIdx] || {}).core;
  lbLang = lang;
  const list = lbItems();
  let i = list.findIndex(it => it.core === cur);
  if (i < 0) i = Math.min(lbIdx, list.length - 1);
  lbIdx = Math.max(0, i);
  paintLightbox();
}
function cycleLbLang(d) {
  if (!lbLangs.length) return;
  const i = lbLangs.indexOf(lbLang);
  switchLbLang(lbLangs[(i + d + lbLangs.length) % lbLangs.length]);
}
document.getElementById('lightbox').addEventListener('click', (ev) => {
  const langBtn = ev.target.closest('[data-lb-lang]');
  if (langBtn) { switchLbLang(langBtn.dataset.lbLang); return; }
  const act = ev.target.closest('[data-lb]');
  if (act && act.dataset.lb === 'prev') { stepLightbox(-1); return; }
  if (act && act.dataset.lb === 'next') { stepLightbox(1); return; }
  if (act && act.dataset.lb === 'close') { closeLightbox(); return; }
  if (ev.target.id === 'lightbox') closeLightbox();
});
document.addEventListener('keydown', (ev) => {
  const box = document.getElementById('lightbox');
  if (!box || box.hidden) return;
  if (ev.key === 'Escape') { closeLightbox(); ev.preventDefault(); }
  if (ev.key === 'ArrowRight' || ev.key === 'j') { stepLightbox(1); ev.preventDefault(); }
  if (ev.key === 'ArrowLeft' || ev.key === 'k') { stepLightbox(-1); ev.preventDefault(); }
  if (ev.key === 'ArrowDown' || ev.key === ']') { cycleLbLang(1); ev.preventDefault(); }
  if (ev.key === 'ArrowUp' || ev.key === '[') { cycleLbLang(-1); ev.preventDefault(); }
  if (ev.key >= '1' && ev.key <= '9') {
    const pick = lbLangs[Number(ev.key) - 1];
    if (pick) { switchLbLang(pick); ev.preventDefault(); }
  }
});
try {
  const saved = localStorage.getItem('vf-tab');
  if (saved && document.querySelector('[data-panel="'+saved+'"]')) showTab(saved);
} catch (e) {}
const CELL_LABELS = {
  en: 'English · matched',
  zh: 'Putonghua · matched',
  hk: 'Cantonese · matched',
  'en+zh': 'English · 简 slides',
  'en+hk': 'English · 繁 slides',
  'zh+en': 'Putonghua · EN slides',
  'zh+hk': 'Putonghua · 繁 slides',
  'hk+en': 'Cantonese · EN slides',
  'hk+zh': 'Cantonese · 简 slides'
};
const MIX_WORD = {en:'EN', zh:'简', hk:'繁'};
function mixLabel(key) {
  if (CELL_LABELS[key]) return CELL_LABELS[key];
  if (key.includes('__')) {
    const bits = key.split('__').filter(Boolean);
    return bits.slice(1).join(' · ') || key;
  }
  if (key.includes('+')) {
    const p = key.split('+');
    return (MIX_WORD[p[0]]||p[0]) + ' · ' + (MIX_WORD[p[1]]||p[1]) + ' slides';
  }
  return key;
}
function cellKey(url) {
  const name = (url.split('/').pop() || '').replace(/[.]mp4$/,'');
  if (name.includes('__')) return name;
  const bits = String(url).split('/').filter(Boolean);
  const mi = bits.indexOf('media');
  let oi = mi >= 0 ? mi + 1 : -1;
  if (oi >= 0 && (bits[oi] === 'lessons' || bits[oi] === 'modules')) oi += 1;
  const owner = oi >= 0 && bits[oi] ? bits[oi] : '';
  if (owner && name.indexOf(owner + '_') === 0) return name.slice(owner.length + 1);
  const parts = name.split('_');
  return parts.slice(1).join('_') || name;
}
function setJob(state, label) {
  const chip = document.getElementById('jobchip');
  const text = document.getElementById('joblabel');
  if (text) text.textContent = label;
  if (chip) chip.className = 'status-chip' + (state ? ' ' + state : '');
}
function setBusy(on, label) {
  document.body.classList.toggle('busy', !!on);
  const dock = document.querySelector('.dock');
  if (dock) dock.classList.toggle('busy', !!on);
  const ids = ['build','preflight','slidesonly','captionpreview','makecovers','clearcache','exportquiz'];
  ids.forEach(id => { const el = document.getElementById(id); if (el) el.disabled = !!on; });
  const btn = document.getElementById('build');
  if (on) {
    if (btn) btn.textContent = label || 'Working…';
  } else if (selectedMeta) {
    applyMeta(selectedMeta);
  } else if (btn) {
    btn.textContent = 'Build this lesson';
  }
}
function setProgress(step, pct, detail, elapsed, report) {
  const s = document.getElementById('progstep');
  const p = document.getElementById('progpct');
  const e = document.getElementById('progelapsed');
  const b = document.getElementById('progbar');
  const now = document.getElementById('prognow');
  const d = document.getElementById('progdetail');
  const box = document.getElementById('progtiming');
  if (s) s.textContent = step || 'Idle';
  const n = Math.max(0, Math.min(100, Number(pct) || 0));
  if (p) p.textContent = n + '%';
  if (e) e.textContent = elapsed || '0:00';
  if (b) b.style.width = n + '%';
  if (now) now.textContent = detail || '';
  if (box && d) {
    const text = (report || '').trim();
    if (text) {
      box.hidden = false;
      d.textContent = text;
    } else if (!text && step && String(step).startsWith('Done')) {
      box.hidden = !d.textContent;
    }
  }
}
function showQuiz(urls) {
  const box = document.getElementById('quizbox');
  tabCount('tab-quiz-n', (urls || []).length);
  if (!box) return;
  if (!urls || !urls.length) {
    box.innerHTML = '<div class="empty">No quiz files yet.<p><button type="button" class="empty-go" data-run="exportquiz">Export quiz</button></p></div>';
    return;
  }
  box.innerHTML = urls.map(u => {
    const name = u.split('/').pop() || '';
    const kind = name.endsWith('_key.html') ? 'Answer key' : name.endsWith('.html') ? 'Student sheet' : name.endsWith('.csv') ? 'CSV' : 'File';
    return `<a class="btn" href="${safeHref(u)}" target="_blank" rel="noopener" style="margin:0 8px 8px 0;display:inline-block">${esc(kind)} · ${esc(name)}</a>`;
  }).join('');
}
function showCells(urls) {
  tabCount('tab-vids-n', (urls || []).length);
  const g = document.getElementById('cells');
  if (!g) return;
  if (!urls || !urls.length) {
    g.innerHTML = '<div class="empty">No videos yet.<p><button type="button" class="empty-go" data-run="build">Build this lesson</button></p></div>';
    return;
  }
  const COL_RANK = {en:0, zh:1, hk:2};
  const COL_NAME = {en:'English', zh:'Putonghua / 简', hk:'Cantonese / 繁'};
  function ownerOf(u) {
    const bits = String(u).split('/').filter(Boolean);
    const i = bits.indexOf('media');
    if (i < 0) return '';
    let j = i + 1;
    if (bits[j] === 'lessons' || bits[j] === 'modules') j += 1;
    return bits[j] || '';
  }
  function colOf(u) {
    return cellKey(u).replace(/_nocap$/,'');
  }
  function card(u) {
    const key = cellKey(u);
    return `<article class="cell-card"><header><strong>${esc(mixLabel(key))}</strong><span>${esc(u.split('/').pop()||'')}</span></header><video controls preload="metadata" src="${safeHref(u)}"></video></article>`;
  }
  function grid(rows) {
    const cols = [];
    rows.forEach(r => Object.keys(r.byCol).forEach(c => { if (!cols.includes(c)) cols.push(c); }));
    cols.sort((a,b) => (COL_RANK[a] ?? 8) - (COL_RANK[b] ?? 8) || a.localeCompare(b));
    const html = ['<div class="video-board" style="grid-template-columns:108px '+cols.map(()=> '1fr').join(' ')+'">'];
    html.push('<div class="head"><div></div>'+cols.map(c => '<div class="lbl">'+esc(COL_NAME[c]||mixLabel(c))+'</div>').join('')+'</div>');
    rows.forEach(r => {
      html.push('<div class="beat"><div class="lbl">'+esc(r.label)+'</div>');
      cols.forEach(c => {
        html.push(r.byCol[c] ? card(r.byCol[c]) : '<div></div>');
      });
      html.push('</div>');
    });
    html.push('</div>');
    return html.join('');
  }
  const byOwner = {};
  urls.forEach(u => {
    if (u.indexOf('/pack/') >= 0) return;
    const owner = ownerOf(u);
    const col = colOf(u);
    (byOwner[owner] = byOwner[owner] || {})[col] = u;
  });
  const mid = selectedMeta && selectedMeta.kind === 'module' ? selectedMeta.id : '';
  const children = ((selectedMeta && selectedMeta.children) || []).map(c => String(c.id || '').replace(/[.]ya?ml$/,''));
  const parts = [];
  if (mid && byOwner[mid]) {
    parts.push('<div class="video-block"><h3>Combined unit</h3>'+grid([{label: mid, byCol: byOwner[mid]}])+'</div>');
  }
  const shortIds = children.length ? children.filter(id => id !== mid) : Object.keys(byOwner).filter(id => id !== mid);
  const shortRows = shortIds.filter(id => byOwner[id]).map(id => ({
    label: id.replace(/^[A-Z]+-/, ''),
    byCol: byOwner[id]
  }));
  if (shortRows.length && mid) {
    parts.push('<div class="video-block"><h3>Shorts</h3>'+grid(shortRows)+'</div>');
  } else if (!mid) {
    const id = Object.keys(byOwner)[0];
    parts.push(grid([{label: (selectedMeta && selectedMeta.id) || id || 'Lesson', byCol: byOwner[id] || {}}]));
  }
  const packs = urls.filter(u => u.indexOf('/pack/') >= 0);
  if (packs.length) {
    parts.push('<div class="video-block"><h3>Experiment pack</h3><div class="grid">'+packs.map(u => card(u)).join('')+'</div></div>');
  }
  g.innerHTML = parts.join('') || '<div class="empty">No videos yet.</div>';
}
function declaredTracks(row) {
  if (!row || row.kind !== 'lesson' || !Array.isArray(row.declared) || !row.declared.length) return null;
  return row.declared;
}
function cellLangs(name) {
  const code = c => (c === 'hk' ? 'zh_hk' : (c === 'zh' ? 'zh' : 'en'));
  const bits = String(name || 'en').split('+');
  const speech = code(bits[0]);
  return [speech, bits.length > 1 ? code(bits[1]) : speech];
}
function applyMeta(row) {
  selectedMeta = row || null;
  const mode = document.getElementById('mode');
  const btn = document.getElementById('build');
  const painted = document.getElementById('painted');
  if (!row) {
    mode.textContent = '';
    btn.textContent = 'Build this lesson';
    if (painted) { painted.hidden = true; painted.innerHTML = ''; }
    return;
  }
  if (painted) {
    const bits = [
      langPill('slides', row.slide_langs),
      langPill('caps', row.cap_langs),
      langPill('vid', row.video_langs)
    ].join('');
    painted.innerHTML = bits;
    painted.hidden = !bits;
  }
  const declared = declaredTracks(row);
  const note = document.getElementById('mixnote');
  const names = {en:'English', zh:'Putonghua (简)', zh_hk:'Cantonese (繁)'};
  if (declared) {
    // Lessons with explicit languages: only declared narration tracks (rows) and
    // declared slide languages (columns) can be built.
    document.querySelectorAll('#mixgrid [data-cell]').forEach(el => {
      const pair = cellLangs(el.dataset.cell || '');
      const off = declared.indexOf(pair[0]) < 0 || declared.indexOf(pair[1]) < 0;
      const wasDisabled = el.disabled;
      if (off) el.checked = false;
      else if ((wasDisabled || el.dataset.lessonOff === '1') && pair[0] === pair[1]) el.checked = true;
      el.disabled = off;
      el.dataset.lessonOff = off ? '1' : '0';
      el.parentElement.classList.toggle('on', el.checked);
      el.parentElement.classList.toggle('off', off);
    });
    const on = declared.map(c => names[c]).join(', ');
    const offNames = ['en','zh','zh_hk'].filter(c => declared.indexOf(c) < 0).map(c => names[c]);
    const text = 'This lesson declares ' + on + ' only.'
      + (offNames.length ? ' ' + offNames.join(' and ') + ' ' + (offNames.length > 1 ? 'are' : 'is') + ' not in its languages list, so those rows and columns are off.' : '')
      + ' Add languages in the lesson YAML (or with the Excel workbook) to enable them.';
    mode.textContent = text;
    if (note) note.textContent = '';
  } else {
    const hkOff = row.mode !== 'tri';
    document.querySelectorAll('#mixgrid [data-cell]').forEach(el => {
      const usesHk = (el.dataset.cell || '').includes('hk');
      if (el.dataset.lessonOff === '1') {
        // Coming back from a lesson with declared languages: restore the defaults.
        const pair = cellLangs(el.dataset.cell || '');
        el.checked = pair[0] === pair[1];
      }
      el.dataset.lessonOff = '0';
      el.disabled = hkOff && usesHk;
      if (el.disabled) el.checked = false;
      el.parentElement.classList.toggle('on', el.checked);
      el.parentElement.classList.toggle('off', el.disabled);
    });
    if (row.mode === 'tri') {
      mode.textContent = 'Tick any of the nine speech × slide pairs. Diagonal = one language.';
    } else {
      mode.textContent = 'This lesson has no Cantonese track. The 繁 row and column are off.';
    }
    if (note) note.textContent = '';
  }
  btn.textContent = row.kind === 'module' ? 'Build this module' : 'Build this lesson';
  if (row.kind === 'module') {
    const n = (row.children || []).length;
    mode.textContent = 'Module: Preview slides / Preview captions paints every child (open, shorts, close) and shows them here. Build this module then joins the videos.';
    if (n) mode.textContent += ' ' + n + ' parts in this unit.';
  }
  if (row.kind === 'minicourse') {
    const n = (row.children || []).length;
    btn.textContent = 'Build these shorts';
    mode.textContent = 'Mini-course: ' + n + ' standalone shorts. Build paints each short and does not join the videos.';
  }
}
function showLangGrid(box, urls, emptyMsg, actionId, actionLabel) {
  if (!box) return;
  if (!urls || !urls.length) {
    const go = actionId
      ? `<p><button type="button" class="empty-go" data-run="${esc(actionId)}">${esc(actionLabel)}</button></p>`
      : '';
    box.innerHTML = `<div class="empty">${esc(emptyMsg)}${go}</div>`;
    box.style.gridTemplateColumns = '';
    return;
  }
  const stamp = Date.now();
  const LABELS = {
    en:'English', zh:'Putonghua / 简', hk:'Cantonese / 繁',
    zh_cn:'Putonghua / 简', zh_hk:'Cantonese / 繁',
    'en+zh':'EN · 简 slides', 'zh+en':'简 · EN slides',
    'en+hk':'EN · 繁 slides', 'hk+en':'繁 · EN slides',
    'zh+hk':'简 · 繁 slides', 'hk+zh':'繁 · 简 slides',
    'en+zh_hk':'EN · 繁 slides', 'zh_hk+en':'繁 · EN slides'
  };
  const RANK = {en:0, zh:1, zh_cn:1, hk:2, zh_hk:2};
  const byBeat = {};
  const langsSeen = new Set();
  function fileName(u) {
    return ((u.split('/').pop() || '').split('?')[0] || '');
  }
  function stageKey(u) {
    const name = fileName(u).replace(/[.]png$/,'');
    const s = name.match(/_s(\\d+)/);
    const c = name.match(/_c(\\d+)/);
    return String(s ? Number(s[1]) : 0) + '.' + String(c ? Number(c[1]) : 0);
  }
  function beatCore(u) {
    const bits = u.split('/');
    const lang = bits[bits.length-2];
    const file = fileName(u);
    const owner = bits.length >= 5 ? bits[bits.length-4] : '';
    const stem = file.replace(/_c\\d+(?=\\.png$)/,'');
    const core = (owner && owner !== 'slides' && owner !== 'preview' ? owner + '/' : '') + stem;
    return {lang, core};
  }
  urls.forEach(u => {
    const {lang, core} = beatCore(u);
    langsSeen.add(lang);
    const pack = (byBeat[core] = byBeat[core] || {});
    (pack[lang] = pack[lang] || []).push(u);
  });
  const cols = Array.from(langsSeen).sort((a,b) => (RANK[a] ?? 8) - (RANK[b] ?? 8) || a.localeCompare(b));
  const memberOrder = ((selectedMeta && selectedMeta.children) || []).map(c => String(c.id || c.file || '').replace(/[.]ya?ml$/,''));
  function ownerOf(core) {
    const owner = String(core).split('/')[0] || '';
    return owner.replace(/[.]png$/,'');
  }
  function baseStem(core) {
    return (String(core).split('/').pop() || core).replace(/_s\\d+$/,'').replace(/[.]png$/,'');
  }
  function stageOf(core) {
    const name = (String(core).split('/').pop() || core).replace(/[.]png$/,'');
    const m = name.match(/_s(\\d+)$/);
    return m ? Number(m[1]) : 0;
  }
  const beats = Object.keys(byBeat).sort((a,b) => {
    const oa = ownerOf(a), ob = ownerOf(b);
    const ia = memberOrder.indexOf(oa);
    const ib = memberOrder.indexOf(ob);
    const ra = ia < 0 ? 50 : ia;
    const rb = ib < 0 ? 50 : ib;
    if (ra !== rb) return ra - rb;
    const ba = baseStem(a), bb = baseStem(b);
    if (ba !== bb) return ba.localeCompare(bb);
    const sa = stageOf(a), sb = stageOf(b);
    if (sa !== sb) return sa - sb;
    return a.localeCompare(b);
  });
  box.style.gridTemplateColumns = (memberOrder.length ? '108px ' : '72px ') + cols.map(() => '1fr').join(' ');
  let html = '<div class="head"><div></div>' + cols.map(l => `<div class="lbl">${esc(LABELS[l]||l)}</div>`).join('') + '</div>';
  beats.forEach(file => {
    const clean = file.replace(/[.]png$/,'');
    const bits = clean.split('/');
    const stem = bits.pop() || clean;
    const owner = bits[0] || '';
    const beat = stem.replace(/^[0-9]+_/, '').replace(/[.]png$/,'');
    const sm = beat.match(/^(.*)_s(\\d+)$/);
    const shown = sm ? (sm[1] + ' · s' + sm[2]) : beat;
    const lbl = (memberOrder.length && owner)
      ? owner.replace(/^[A-Z]+-/,'') + ' · ' + shown
      : shown;
    html += `<div class="beat"><div class="lbl">${esc(lbl)}</div>`;
    const keys = [];
    cols.forEach(l => {
      (byBeat[file][l] || []).forEach(u => {
        const k = stageKey(u);
        if (keys.indexOf(k) < 0) keys.push(k);
      });
    });
    keys.sort((a,b) => {
      const pa = a.split('.').map(Number), pb = b.split('.').map(Number);
      return (pa[0]-pb[0]) || (pa[1]-pb[1]);
    });
    const beatHasStage = keys.some(k => Number(k.split('.')[0]) > 0);
    cols.forEach(l => {
      const raw = (byBeat[file][l] || []).slice();
      const byKey = {};
      raw.forEach(u => { byKey[stageKey(u)] = u; });
      const list = keys.map(k => {
        if (beatHasStage && k === '0.0') return null;
        return byKey[k] || null;
      }).filter((u, i, arr) => {
        if (u) return true;
        return arr.some(Boolean);
      });
      if (!list.some(Boolean)) { html += '<div></div>'; return; }
      const thumbs = list.map(u => {
        if (!u) return '<div class="lb-gap"></div>';
        return `<a class="lb-open" href="${safeHref(u)}?t=${stamp}" data-lang="${esc(l)}" data-core="${esc(file)}"><img src="${safeHref(u)}?t=${stamp}" alt="${esc(l)}"></a>`;
      }).join('');
      const n = list.filter(Boolean).length;
      const extras = n > 1 ? `<figcaption>${n} cards · aligned by stage</figcaption>` : `<figcaption>${esc(l)}</figcaption>`;
      html += `<figure class="stack">${thumbs}${extras}</figure>`;
    });
    html += '</div>';
  });
  box.innerHTML = html;
}
const CSRF_TOKEN = (document.querySelector('meta[name="vf-csrf"]') || {}).content || '';
function csrfHeaders(extra) {
  return Object.assign(CSRF_TOKEN ? {'X-VF-CSRF': CSRF_TOKEN} : {}, extra || {});
}
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function safeHref(u) {
  const s = String(u || '').trim();
  if (!s) return '#';
  if (s.startsWith('/') && !s.startsWith('//')) return esc(s);
  if (/^https?:\\/\\//i.test(s)) return esc(s);
  return '#';
}
function langBlock(obj) {
  if (!obj) return '';
  return ['en','zh','zh_hk'].map(k => {
    const lab = {en:'EN', zh:'简', zh_hk:'繁'}[k];
    const v = obj[k] || '';
    const declared = inspectData && Array.isArray(inspectData.declared) ? inspectData.declared : null;
    const optional = !v && declared && declared.indexOf(k) < 0;
    return `<span class="lang ${v?'':(optional?'opt':'miss')}"><b>${lab}</b>${v?esc(v):(optional?'optional':'—')}</span>`;
  }).join('');
}
let inspectData = null;
const CHECK_LANG_NAMES = {en:'English', zh:'简体', zh_hk:'繁體'};
function checkOkText(data) {
  const declared = data && Array.isArray(data.declared) && data.declared.length ? data.declared : null;
  if (!declared) return 'Every listed field has English, 简体, and 繁體.';
  const names = declared.map(c => CHECK_LANG_NAMES[c] || c);
  const list = names.length > 1 ? names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1] : names[0];
  const optional = (data.optional_gaps || []).length;
  return 'Every listed field has ' + list + ' (the language' + (declared.length > 1 ? 's' : '')
    + ' this lesson declares).'
    + (optional ? ' ' + optional + ' field' + (optional > 1 ? 's' : '') + ' in other languages '
      + (optional > 1 ? 'are' : 'is') + ' optional and not counted.' : '');
}
async function showInspect(file) {
  const box = document.getElementById('inspect');
  if (!file) { box.innerHTML = '<div class="empty">Pick a short or a module on the left.</div>'; return; }
  let data;
  try {
    const res = await fetch('/api/lesson?file='+encodeURIComponent(file)+'&t='+Date.now());
    data = await res.json();
  } catch (err) {
    box.innerHTML = '<div class="empty">Could not load check. '+esc(err && err.message || err)+'</div>';
    return;
  }
  if (selected && selected !== file) return;
  if (!data.ok) { box.innerHTML = '<div class="empty">'+esc(data.error||'Could not read lesson')+'</div>'; return; }
  inspectData = data;
  const allGaps = data.gaps || [];
  const gaps = allGaps.slice(0, 20).map(g => esc(g)).join('<br>');
  const langGaps = allGaps.filter(g => /\\(EN\\)|\\(简\\)|\\(繁\\)/.test(String(g)));
  const otherN = allGaps.length - langGaps.length;
  const gapLabel = langGaps.length
    ? (langGaps.length + ' language gap' + (langGaps.length>1?'s':''))
    : 'Check flags';
  const gapBox = allGaps.length
    ? `<div class="inspect-gaps"><strong>${gapLabel}${otherN ? ' · ' + otherN + ' other' : ''}</strong><br>${gaps}${allGaps.length>20?'<br>…':''}</div>`
    : '<div class="inspect-ok">' + esc(checkOkText(data)) + '</div>';
  const labels = {kicker:'Kicker',formula:'Formula',gloss:'Gloss',left:'Left',right:'Right',
    mid:'Mid',setup:'Setup',result:'Result',col1:'Col 1',col2:'Col 2',col3:'Col 3',
    step1:'Step 1',step2:'Step 2',step3:'Step 3',q1:'Q1',q2:'Q2',
    number:'Number',unit:'Unit',caption:'Caption',claim:'Claim',body:'Body',note:'Note',
    row_player:'Row player',col_player:'Col player',row1:'Row 1',row2:'Row 2',
    item1:'Item 1',item2:'Item 2',item3:'Item 3',item4:'Item 4',next:'Next'};
  const extraCols = data.used || [];
  const fieldOrder = ['title','script'].concat(extraCols.filter(c => c !== 'title' && c !== 'script' && c !== 'speech'));
  const fieldName = Object.assign({title:'Title', script:'Speech'}, labels, {s1:'Speech s1',s2:'Speech s2',s3:'Speech s3',s4:'Speech s4',s5:'Speech s5',s6:'Speech s6',s7:'Speech s7',s8:'Speech s8'});
  function filled(val) {
    if (val == null || val === '') return false;
    if (typeof val === 'object') return !!(val.en || val.zh || val.zh_hk);
    return String(val).trim() !== '';
  }
  const beatCards = (data.beats||[]).map(b => {
    const rows = fieldOrder.map(c => {
      if (c === 'number') {
        if (!b.number) return '';
        return `<div class="inspect-field"><div class="fname">Number</div><div>${esc(b.number)}</div></div>`;
      }
      const val = c === 'script' ? (b.script||{}) : (c === 'title' ? (b.title||{}) : (b[c]||{}));
      if (!filled(val)) return '';
      return `<div class="inspect-field"><div class="fname">${esc(fieldName[c]||c)}</div><div>${langBlock(val)}</div></div>`;
    }).join('');
    return `<article class="inspect-beat"><h4>${esc(b.id)}<span>${esc(b.visual||'')}${b.seconds? ' · '+esc(String(b.seconds))+'s':''}</span></h4>${rows}</article>`;
  }).join('');
  const chips = [
    data.duration ? data.duration + 's' : '',
    (data.beats||[]).length ? (data.beats||[]).length + ' sections' : '',
    data.kind === 'module' ? 'module' : (data.kind === 'minicourse' ? 'minicourse' : 'short')
  ].filter(Boolean);
  box.innerHTML = `
    <div class="inspect-head">
      <div class="who">
        <strong>${esc(data.id)}</strong>
        <span class="ename">${esc((data.title && data.title.en) || '')}</span>
        <div class="chips">${chips.map(c => `<span class="chip">${esc(c)}</span>`).join('')}</div>
      </div>
      <div class="inspect-dl">
        <div class="inspect-field"><div class="fname">Title</div><div>${langBlock(data.title||{})}</div></div>
        <div class="inspect-field"><div class="fname">Course</div><div>${langBlock(data.course||{})}</div></div>
        <div class="inspect-field"><div class="fname">Audience</div><div>${langBlock(data.audience||{})}</div></div>
        <div class="inspect-field"><div class="fname">Objective</div><div>${langBlock(data.objective||{})}</div></div>
      </div>
    </div>
    <div id="inspect-gapbox">${gapBox}</div>
    <p class="hint">Edit wording in the Author tab. This page is the audit.</p>
    <div>${(data.children||[]).map(c => `<button type="button" class="child-link" data-open="${esc(c.file || (c.id+'.yaml'))}">${esc(c.id || c.file)} · ${esc((c.title && c.title.en) || c.title || '')}</button>`).join('')}</div>
    <details class="options" style="margin-top:12px"><summary>Field table</summary>
    ${(data.glossary||[]).length ? `<h3 style="margin:12px 0 6px">Glossary · ${data.glossary.length}</h3>
    <div style="overflow:auto"><table class="inspect-table">
      <thead><tr><th>#</th><th>Term</th></tr></thead>
      <tbody>${data.glossary.map((g,i)=>`<tr><td>${i+1}</td><td>${langBlock(g)}</td></tr>`).join('')}</tbody>
    </table></div>` : ''}
    <div class="inspect-beats">${beatCards}</div>
    ${(data.quiz||[]).length ? `<h3 style="margin:16px 0 8px">Quiz · ${(data.quiz||[]).length} items</h3>
    <div style="overflow:auto"><table class="inspect-table">
      <thead><tr><th>Item</th><th>Prompt</th><th>Answer</th></tr></thead>
      <tbody>${(data.quiz||[]).map(q => `<tr>
        <td><b>${esc(q.id)}</b><div class="muted">${esc(q.type||'')}</div></td>
        <td>${langBlock(q.prompt||{})}</td>
        <td>${langBlock(q.answer||{})}</td>
      </tr>`).join('')}</tbody></table></div>` : ''}
    </details>
    <details class="options" style="margin-top:12px"><summary>Raw YAML</summary><pre class="yaml-view">${esc(data.yaml)}</pre></details>`;
  document.querySelectorAll('#inspect .child-link[data-open]').forEach(btn => {
    btn.onclick = () => selectLesson(btn.dataset.open);
  });
  loadGlyphs(file);
  showAuthor(file, data, extraCols, labels);
}
function paintGapBox(allGaps) {
  const host = document.getElementById('inspect-gapbox');
  if (!host) return;
  if (!allGaps.length) {
    host.innerHTML = '<div class="inspect-ok">' + esc(checkOkText(inspectData)) + ' Slide fonts can paint the on-screen text.</div>';
    return;
  }
  host.innerHTML = `<div class="inspect-gaps"><strong>${allGaps.length} check note${allGaps.length>1?'s':''}</strong><br>${allGaps.slice(0,20).map(g=>esc(g)).join('<br>')}${allGaps.length>20?'<br>…':''}</div>`;
}
async function loadGlyphs(file) {
  try {
    const g = await (await fetch('/api/glyphs?file='+encodeURIComponent(file)+'&t='+Date.now())).json();
    if (selected !== file || !g.ok) return;
    const extra = g.gaps || [];
    if (!extra.length) return;
    const base = (inspectData && Array.isArray(inspectData.gaps)) ? inspectData.gaps : [];
    const merged = Array.from(new Set(base.concat(extra)));
    paintGapBox(merged);
  } catch (e) {}
}
const VISUALS = ['title_card','definition_card','two_column','formula','takeaway','example','three_column','big_number','steps','module_open','module_close','payoff_matrix','table_grid','series','rank_line','pair','pair_chart','pair_box','schematic_chart','dag'];
const VISUAL_NAMES = {
  title_card:'Title card',
  definition_card:'Definition card',
  two_column:'Two columns',
  formula:'Formula card',
  takeaway:'Takeaway card',
  example:'Example card',
  three_column:'Three columns',
  big_number:'Big number',
  steps:'Steps card',
  module_open:'Module open',
  module_close:'Module close',
  payoff_matrix:'Payoff table',
  table_grid:'Table grid',
  series:'Five-day series',
  rank_line:'Rank line',
  pair:'Pair of tables',
  pair_chart:'Pair of histograms',
  pair_box:'Pair of boxplots',
  schematic_chart:'Schematic chart',
  dag:'DAG'
};
const VISUAL_FIELDS = {
  title_card: ['kicker'],
  definition_card: ['kicker','formula','gloss','s1','s2'],
  two_column: ['kicker','left','right','s1','s2','s3'],
  formula: ['kicker','formula','s1','s2'],
  takeaway: ['kicker','q1','q2','s1','s2','s3'],
  example: ['kicker','setup','result','s1','s2','s3'],
  three_column: ['kicker','col1','col2','col3','s1','s2','s3'],
  steps: ['kicker','step1','step2','step3','step4','step5','ex1','s1','s2','s3'],
  big_number: ['kicker','unit'],
  module_open: ['kicker','item1','item2','item3','item4'],
  module_close: ['kicker','claim','next'],
  payoff_matrix: ['kicker','row_player','col_player','row1','row2','col1','col2','note','s1','s2','s3','s4','s5'],
  table_grid: ['kicker','row1','row2','row3','row4','col1','col2','footer','s1','s2','s3'],
  series: ['kicker','row1','row2','col1','col2','col3','col4','col5','footer','s1','s2','s3'],
  rank_line: ['kicker','values','footer','s1','s2','s3'],
  pair: ['kicker','left','right','footer','s1','s2','s3'],
  pair_chart: ['kicker','left','right','footer','s1','s2','s3'],
  pair_box: ['kicker','left','right','footer','s1','s2','s3'],
  schematic_chart: ['kicker','x','y','note','event','s1','s2','s3'],
  dag: ['kicker','n1','n2','n3','role','s1','s2','s3']
};
const FIELD_META = {
  title: ['Lesson title', 'Name of this short. Students see a shorter on-screen title in each section.'],
  objective: ['Objective', 'One sentence: what they can do after this short.'],
  course: ['Course label', 'Shown in the factory list. Usually Game Theory / 博弈论.'],
  audience: ['Audience', 'Who the short is for.'],
  'on-title': ['Title', 'Large line on the card. Keep it short.'],
  speech: ['Speech', 'Whole-card voice if you do not split by stage. A 20s card is comfortable near 70 English words or 140 简/繁 characters; longer is allowed.'],
  s1: ['Speech · stage 1', 'What is said while the first stage of this card is on screen.'],
  s2: ['Speech · stage 2', 'What is said when the second stage appears.'],
  s3: ['Speech · stage 3', 'What is said when the third stage appears.'],
  s4: ['Speech · stage 4', 'What is said when the fourth stage appears.'],
  s5: ['Speech · stage 5', 'What is said when the fifth stage appears.'],
  s6: ['Speech · stage 6', 'What is said when the sixth stage appears.'],
  s7: ['Speech · stage 7', 'What is said when the seventh stage appears.'],
  s8: ['Speech · stage 8', 'What is said when the eighth stage appears.'],
  kicker: ['Kicker', 'Small label at the top left of the card. Example: This part.'],
  formula: ['Formula or definition line', 'The sentence or equation in the middle of a definition card.'],
  gloss: ['Gloss', 'One short line under the formula.'],
  left: ['Left column', 'Left box on a two-column card.'],
  right: ['Right column', 'Right box on a two-column card.'],
  mid: ['Middle column', 'Centre box on a three-column card.'],
  setup: ['Setup', 'The situation before the result.'],
  result: ['Result', 'What follows from the setup.'],
  col1: ['Column 1', 'First box on a three-column card, or left strategy label in a payoff table.'],
  col2: ['Column 2', 'Second box on a three-column card, or right strategy label in a payoff table.'],
  col3: ['Column 3', 'Third box on a three-column card.'],
  step1: ['Step 1', 'First line of a steps card.'],
  step2: ['Step 2', 'Second line of a steps card.'],
  step3: ['Step 3', 'Third line of a steps card.'],
  step4: ['Step 4', 'Fourth line. Four or five steps stack down the card.'],
  step5: ['Step 5', 'Fifth line of a stacked steps card.'],
  ex1: ['Example under step 1', 'Short coffee example. ex2 … ex5 match the other steps.'],
  q1: ['Takeaway 1', 'First recap line on a takeaway card.'],
  q2: ['Takeaway 2', 'Second recap line on a takeaway card.'],
  number: ['Number', 'The big figure on a number card.'],
  unit: ['Unit', 'What the number is measured in.'],
  caption: ['On-card caption', 'Small line under the main claim.'],
  claim: ['Closing claim', 'The sentence on a module-close card.'],
  body: ['Body', 'Supporting line on the card.'],
  note: ['Table note', 'Small line under a payoff table.'],
  row_player: ['Row player', 'Name of the player who chooses the row. Usually A or You.'],
  col_player: ['Column player', 'Name of the player who chooses the column.'],
  row1: ['Row 1 label', 'Top strategy name. Example: Left, Yield, High.'],
  row2: ['Row 2 label', 'Bottom strategy name.'],
  item1: ['Agenda item 1', 'First bullet on a module-open card.'],
  item2: ['Agenda item 2', 'Second bullet on a module-open card.'],
  item3: ['Agenda item 3', 'Third bullet on a module-open card.'],
  item4: ['Agenda item 4', 'Fourth bullet on a module-open card.'],
  next: ['Next-unit line', 'What the close card says comes next.'],
  values: ['Values', 'Semicolon list of 3 to 6 chips. Example: 80;200;120. The same numbers can sit in every language. v1 … v6 is the other shape, one chip per line.'],
  footer: ['Footer', 'Gold line on the last stage. Example: Middle = 120, or Share 200 and 300.'],
  term: ['Locked term', 'Word the voice must keep. Same in all three languages.'],
  prompt: ['Question students see', 'The quiz stem. No answer here.'],
  answer: ['Answer key', 'For the marking sheet. Not shown to students.']
};
function trioAreas(prefix, obj, rows, tall) {
  const labs = [['en','EN'],['zh','简'],['zh_hk','繁']];
  return labs.map(([k,lab]) =>
    `<label class="field">${lab}<textarea data-trio="${esc(prefix)}" data-lang="${k}" rows="${rows}" class="${tall?'tall':''}">${esc((obj&&obj[k])||'')}</textarea></label>`
  ).join('');
}
function fieldLabel(key) {
  return (FIELD_META[key] && FIELD_META[key][0]) || key;
}
function fieldHelp(key) {
  return (FIELD_META[key] && FIELD_META[key][1]) || '';
}
function trioBlock(key, prefix, obj, rows, tall) {
  const help = fieldHelp(key);
  return `<div class="edit-row">
    <div class="edit-grid named">
      <div class="edit-name"><strong>${esc(fieldLabel(key))}</strong>${help ? `<span>${esc(help)}</span>` : ''}</div>
      ${trioAreas(prefix, obj||{}, rows, tall)}
    </div>
  </div>`;
}
function readTrio(prefix, root) {
  const o = {};
  Array.from((root || document).querySelectorAll('[data-trio]')).filter(el => el.dataset.trio === prefix).forEach(el => { o[el.dataset.lang] = el.value; });
  return o;
}
function speechCount(text, lang) {
  text = (text || '').trim();
  if (!text) return {n:0, ok:true, label:'0'};
  if (lang === 'en') {
    const n = text.split(/\\s+/).filter(Boolean).length;
    return {n, ok: n <= 120, label: n + ' words'};
  }
  const n = text.replace(/\\s+/g,'').length;
  return {n, ok: n <= 240, label: n + ' chars'};
}
function bindSpeechCounts(root) {
  root.querySelectorAll('textarea[data-trio^="bs-"]').forEach(el => {
    const paint = () => {
      const host = el.closest('label');
      if (!host) return;
      let tag = host.querySelector('.count-ok, .count-warn');
      if (!tag) { tag = document.createElement('span'); host.appendChild(tag); }
      const c = speechCount(el.value, el.dataset.lang);
      tag.className = c.ok ? 'count-ok' : 'count-warn';
      tag.textContent = c.label + (c.ok ? '' : (el.dataset.lang==='en' ? ' · split this section' : ' · too long'));
    };
    el.addEventListener('input', paint);
    paint();
  });
}
function beatCard(b, extraCols, labels, open) {
  extraCols = extraCols || [];
  const vis = b.visual || 'title_card';
  const want = VISUAL_FIELDS[vis] || ['kicker'];
  const stageKeys = Array.isArray(b.stages) ? b.stages.filter(c => /^s[1-8]$/.test(c)) : [];
  const fields = Array.from(new Set(want.concat(extraCols.filter(c => c !== 'number' && b[c] && (b[c].en || b[c].zh || b[c].zh_hk)), stageKeys)));
  const hasWholeSpeech = Boolean(b.script && (b.script.en || b.script.zh || b.script.zh_hk));
  const hasStageSpeech = Array.from(new Set(want.concat(stageKeys, extraCols))).some(c => /^s[1-8]$/.test(c) && b[c] && (b[c].en || b[c].zh || b[c].zh_hk));
  const stagedSpeech = (stageKeys.length > 0 || fields.some(c => /^s[1-8]$/.test(c))) && (!hasWholeSpeech || hasStageSpeech);
  // Show stage speech in stage order (s1, s2, ... s8), after the card's other fields.
  const stageNo = c => /^s[1-8]$/.test(c) ? Number(c.slice(1)) : 0;
  fields.sort((a, b) => stageNo(a) - stageNo(b));
  // Keep visuals the picker does not list (deck_slide, animated, ...) so saving never rewrites them.
  const choices = VISUALS.includes(vis) ? VISUALS : [vis].concat(VISUALS);
  const opts = choices.map(v => `<option value="${esc(v)}" ${v===vis?'selected':''}>${esc(VISUAL_NAMES[v]||v)}</option>`).join('');
  return `<details class="edit-card" data-beat="${esc(b.id)}" ${open?'open':''}>
    <summary>${esc(b.id)} · ${esc(VISUAL_NAMES[vis]||vis)}${b.seconds? ' · '+esc(String(b.seconds))+'s':''}</summary>
    <div class="beat-tools">
      <label class="field">Id <input data-beat-id type="text" value="${esc(b.id)}"></label>
      <label class="field">Card <select data-visual>${opts}</select></label>
      <label class="field">Seconds <input data-seconds type="number" min="4" step="1" value="${esc(String(b.seconds||''))}"></label>
      <button type="button" data-up>Up</button>
      <button type="button" data-down>Down</button>
      <button type="button" data-del>Remove</button>
    </div>
    ${trioBlock('on-title', 'bt-'+b.id, b.title||{}, 2)}
    ${stagedSpeech ? '' : trioBlock('speech', 'bs-'+b.id, b.script||{}, 3, true)}
    ${fields.map(c => trioBlock(c, 'bf-'+b.id+'-'+c, b[c]||{}, /^s\\d$/.test(c) ? 3 : 2, /^s\\d$/.test(c))).join('')}
  </details>`;
}

let authorDirty = false;
window.addEventListener('beforeunload', event => {
  if (authorDirty) { event.preventDefault(); event.returnValue = ''; }
});
function editorButton(label, action) {
  const button = document.createElement('button');
  button.type = 'button'; button.textContent = label; button.onclick = action;
  return button;
}
function authorControlIsEdit(target) {
  // Import Excel uses a hidden file input inside #author. Picking a workbook
  // fires input/change, which must not count as an unsaved lesson edit.
  if (!target || target.nodeType !== 1) return false;
  if (target.id === 'xlsx-file' || target.type === 'file') return false;
  const tag = target.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
}
function markAuthorDirty(event) {
  if (!authorControlIsEdit(event && event.target)) return;
  authorDirty = true;
  document.getElementById('editstatus').textContent = 'Unsaved changes';
}
function setupEditor(data) {
  const box = document.getElementById('author');
  authorDirty = false;
  box.oninput = box.onchange = markAuthorDirty;
  box.querySelector('.author-bar').prepend(editorButton('Expand workspace', event => {
    document.body.classList.toggle('editing-wide');
    event.currentTarget.textContent = document.body.classList.contains('editing-wide') ? 'Normal workspace' : 'Expand workspace';
  }));
  const list = document.getElementById('beat-list');
  const layout = document.createElement('div'); layout.className = 'editor-layout';
  const nav = document.createElement('aside'); nav.className = 'editor-nav';
  nav.setAttribute('aria-label','Scene navigation');
  list.before(layout); layout.append(nav,list);
  const rebuild = () => {
    nav.replaceChildren();
    const title = document.createElement('h3'); title.textContent = 'Scenes'; nav.append(title);
    const cards = Array.from(list.querySelectorAll('[data-beat]'));
    cards.forEach((card,index) => {
      const button = editorButton((index+1)+'. '+card.querySelector('[data-beat-id]').value, () => {
        cards.forEach(other => other.open = other === card);
        nav.querySelectorAll('button').forEach(b => b.classList.toggle('active',b===button));
        card.scrollIntoView({behavior:'smooth',block:'start'});
      }); nav.append(button);
    });
    nav.append(editorButton('Open all scenes',()=>cards.forEach(card=>card.open=true)));
    nav.append(editorButton('Questions',()=>document.getElementById('quiz-list').scrollIntoView({behavior:'smooth'})));
  };
  new MutationObserver(rebuild).observe(list,{childList:true});
  list.addEventListener('change',rebuild); rebuild();
  const names = {en:'English',zh:'Putonghua · 简体',zh_hk:'Cantonese · 繁體'};
  box.querySelectorAll('textarea[data-lang]').forEach(area => {
    if(area.parentElement.firstChild.nodeType === Node.TEXT_NODE) area.parentElement.firstChild.textContent = names[area.dataset.lang];
  });
  (data.quiz||[]).forEach(q => {
    const card = Array.from(box.querySelectorAll('[data-quiz]')).find(c=>c.dataset.quiz===q.id);
    if (!card || q.type !== 'multiple_choice') return;
    card.querySelectorAll('[data-trio]').forEach(el => {
      if (el.dataset.trio.startsWith('qa-')) el.closest('.edit-row').hidden = true;
    });
    for (const stem of ['options','explanation']) {
      const grid = document.createElement('div'); grid.className = 'edit-grid';
      for (const lang of ['en','zh','zh_hk']) {
        const label = document.createElement('label'); label.className='field';
        label.textContent = names[lang]+' '+(stem==='options'?'choices — four lines':'explanation');
        const area = document.createElement('textarea'); area.rows = stem==='options'?4:3;
        area.dataset[stem]=lang;
        const value = (q[stem]||{})[lang];
        area.value = stem==='options' ? (value||[]).join('\\n') : value||'';
        label.append(area); grid.append(label);
      }
      card.append(grid);
    }
    const label = document.createElement('label'); label.className='field'; label.textContent='Correct choice';
    const key = document.createElement('select'); key.dataset.correct='';
    ['', 'A','B','C','D'].forEach(v=>key.add(new Option(v||'Select',v)));
    key.value=q.correct||''; label.append(key); card.append(label);
  });
}

function showAuthor(file, data, extraCols, labels) {
  const box = document.getElementById('author');
  if (!box) return;
  if (!data || !data.ok) {
    box.innerHTML = '<div class="empty">Pick a short on the left.</div>';
    return;
  }
  // Redrawing the same lesson (after Save lesson) keeps the scenes that were open.
  const sameLesson = box.dataset.file === file;
  const openBefore = sameLesson ? new Set(Array.from(box.querySelectorAll('#beat-list details[data-beat]')).filter(d => d.open).map(d => d.dataset.beat)) : null;
  box.dataset.file = file;
  if (data.kind === 'module' || data.kind === 'minicourse') {
    box.innerHTML = `<p class="hint">A module only names children. Open a short to edit speech.</p>
      <div>${(data.children||[]).map(c => `<button type="button" class="child-link" data-open="${esc(c.file || (c.id+'.yaml'))}">${esc(c.id || c.file)} · ${esc((c.title && c.title.en) || c.title || '')}</button>`).join('')}</div>`;
    box.querySelectorAll('[data-open]').forEach(btn => btn.onclick = () => selectLesson(btn.dataset.open));
    return;
  }
  extraCols = extraCols || data.used || [];
  labels = labels || {};
  box.innerHTML = `
    <div class="author-bar">
      <button id="saveedits" type="button">Save lesson</button>
      <button id="restoreedits" type="button" class="ghost-btn" ${data.has_backup?'':'disabled'}>Restore .bak</button>
      <button id="dl-yaml" type="button" class="ghost-btn">Download YAML</button>
      <button id="dl-xlsx" type="button" class="ghost-btn">Download Excel</button>
      <button id="ul-xlsx" type="button" class="ghost-btn">Import Excel</button>
      <input id="xlsx-file" type="file" accept=".xlsx" hidden>
      <span class="hint" id="editstatus"></span>
    </div>
    <div class="edit-card">
      <h4>Lesson</h4>
      <label class="field">Target seconds <input id="ed-duration" type="number" min="30" max="900" step="1" value="${esc(String(data.duration||''))}"></label>
      ${trioBlock('title', 'title', data.title||{}, 2)}
      ${trioBlock('objective', 'objective', data.objective||{}, 2)}
      ${trioBlock('course', 'course', data.course||{}, 1)}
      ${trioBlock('audience', 'audience', data.audience||{}, 1)}
    </div>
    <div id="gloss-list">${(data.glossary||[]).map((g,i)=>`<div class="edit-card" data-gloss="${i}"><h4>Glossary ${i+1} <button type="button" class="ghost-btn" data-del-gloss>Remove</button></h4>${trioBlock('term', 'gloss-'+i, g, 2)}</div>`).join('')}</div>
    <button type="button" class="ghost-btn" id="add-gloss">Add glossary row</button>
    <div id="quiz-list">${(data.quiz||[]).map(q=>`<div class="edit-card" data-quiz="${esc(q.id)}"><h4>Quiz <input data-qid value="${esc(q.id)}" style="width:6em"> <button type="button" class="ghost-btn" data-del-quiz>Remove</button></h4>
      ${trioBlock('prompt', 'qp-'+q.id, q.prompt||{}, 3)}
      ${trioBlock('answer', 'qa-'+q.id, q.answer||{}, 2)}
    </div>`).join('')}</div>
    <button type="button" class="ghost-btn" id="add-quiz">Add quiz item</button>
    <div id="beat-list">${(data.beats||[]).map((b,i)=>beatCard(b, extraCols, labels, openBefore && openBefore.size ? openBefore.has(String(b.id)) : i===0)).join('')}</div>
    <button type="button" class="ghost-btn" id="add-beat">Add section</button>`;
  bindSpeechCounts(box);
  const saveBtn = document.getElementById('saveedits');
  if (saveBtn) saveBtn.onclick = () => saveLightEdits(file, extraCols);
  const rest = document.getElementById('restoreedits');
  if (rest) rest.onclick = () => restoreEdits(file);
  const dl = document.getElementById('dl-yaml');
  if (dl) dl.onclick = () => {
    const blob = new Blob([data.yaml||''], {type:'text/yaml'});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = file;
    a.click();
  };
  const xlsx = document.getElementById('dl-xlsx');
  if (xlsx) xlsx.onclick = () => { window.location = '/api/lesson/xlsx?file=' + encodeURIComponent(file); };
  const xfile = document.getElementById('xlsx-file');
  const xbtn = document.getElementById('ul-xlsx');
  if (xbtn && xfile) {
    xbtn.onclick = () => xfile.click();
    xfile.onchange = async () => {
      const picked = xfile.files && xfile.files[0];
      xfile.value = '';
      if (!picked) return;
      const status = document.getElementById('editstatus');
      // Import replaces the YAML. Ask before uploading when Author already has edits.
      if (authorDirty && !confirm("Discard unsaved edits?")) {
        if (status) status.textContent = 'Unsaved changes';
        return;
      }
      if (status) status.textContent = 'Importing…';
      const res = await fetch('/api/lesson/xlsx-import?file=' + encodeURIComponent(file), {method:'POST', headers: csrfHeaders(), body: picked});
      const body = await res.json();
      if (!body.ok) {
        if (status) status.textContent = body.error || 'Import refused.';
        alert((body.error || 'Import refused.') + (body.errors ? '\\n' + body.errors.join('\\n') : ''));
        return;
      }
      if (status) status.textContent = 'Imported. ' + (body.notes || []).join(' ');
      authorDirty = false;
      selectLesson(file);
    };
  }
  document.getElementById('add-gloss').onclick = () => {
    const list = document.getElementById('gloss-list');
    const i = list.querySelectorAll('[data-gloss]').length;
    const wrap = document.createElement('div');
    wrap.innerHTML = `<div class="edit-card" data-gloss="${i}"><h4>Glossary ${i+1} <button type="button" class="ghost-btn" data-del-gloss>Remove</button></h4>${trioBlock('term', 'gloss-'+i, {}, 2)}</div>`;
    list.appendChild(wrap.firstChild);
  };
  document.getElementById('add-quiz').onclick = () => {
    const list = document.getElementById('quiz-list');
    const id = 'Q' + (list.querySelectorAll('[data-quiz]').length + 1);
    const wrap = document.createElement('div');
    wrap.innerHTML = `<div class="edit-card" data-quiz="${id}"><h4>Quiz <input data-qid value="${id}" style="width:6em"> <button type="button" class="ghost-btn" data-del-quiz>Remove</button></h4>
      ${trioBlock('prompt', 'qp-'+id, {}, 3)}
      ${trioBlock('answer', 'qa-'+id, {}, 2)}</div>`;
    list.appendChild(wrap.firstChild);
  };
  document.getElementById('add-beat').onclick = () => {
    const list = document.getElementById('beat-list');
    const id = 'beat-' + (list.querySelectorAll('[data-beat]').length + 1);
    const wrap = document.createElement('div');
    wrap.innerHTML = beatCard({id, visual:'title_card', seconds:24, title:{}, script:{}}, extraCols, labels, true);
    const card = wrap.firstChild;
    list.appendChild(card);
    bindSpeechCounts(card);
  };
  box.onclick = (ev) => {
    const card = ev.target.closest('[data-beat]');
    if (ev.target.closest('[data-del-gloss]')) { ev.target.closest('[data-gloss]').remove(); return; }
    if (ev.target.closest('[data-del-quiz]')) { ev.target.closest('[data-quiz]').remove(); return; }
    if (!card) return;
    if (ev.target.closest('[data-del]')) {
      if (document.querySelectorAll('#beat-list [data-beat]').length < 2) return;
      if (confirm('Remove this section?')) card.remove();
      return;
    }
    const list = document.getElementById('beat-list');
    if (ev.target.closest('[data-up]') && card.previousElementSibling) list.insertBefore(card, card.previousElementSibling);
    if (ev.target.closest('[data-down]') && card.nextElementSibling) list.insertBefore(card.nextElementSibling, card);
  };
  setupEditor(data);
}
async function saveLightEdits(file, extraCols) {
  extraCols = extraCols || [];
  const beats = Array.from(document.querySelectorAll('#beat-list [data-beat]')).map(card => {
    const oldId = card.dataset.beat;
    const id = ((card.querySelector('[data-beat-id]')||{}).value || oldId).trim() || oldId;
    const fields = {};
    card.querySelectorAll('[data-trio^="bf-"]').forEach(el => {
      const stem = el.dataset.trio.slice(('bf-'+oldId+'-').length);
      if (stem && !fields[stem]) fields[stem] = readTrio(el.dataset.trio, card);
    });
    extraCols.forEach(c => {
      if (c === 'number') return;
      if (card.querySelector('[data-trio="bf-'+oldId+'-'+c+'"]')) fields[c] = readTrio('bf-'+oldId+'-'+c, card);
    });
    return {
      id,
      original_id: oldId,
      visual: (card.querySelector('[data-visual]')||{}).value || '',
      seconds: (card.querySelector('[data-seconds]')||{}).value || '',
      title: readTrio('bt-'+oldId, card),
      script: readTrio('bs-'+oldId, card),
      fields
    };
  });
  const quiz = Array.from(document.querySelectorAll('#quiz-list [data-quiz]')).map(card => {
    const oldId = card.dataset.quiz;
    const id = ((card.querySelector('[data-qid]')||{}).value || oldId).trim() || oldId;
    const row = {id, original_id: oldId, prompt: readTrio('qp-'+oldId, card), answer: readTrio('qa-'+oldId, card)};
    if (card.querySelector('[data-correct]')) {
      row.correct = card.querySelector('[data-correct]').value;
      row.options = Object.fromEntries(Array.from(card.querySelectorAll('[data-options]')).map(a=>[a.dataset.options,a.value.split(/\\r?\\n/).map(s=>s.trim()).filter(Boolean)]));
      row.explanation = Object.fromEntries(Array.from(card.querySelectorAll('[data-explanation]')).map(a=>[a.dataset.explanation,a.value]));
    }
    return row;
  });
  const glossary = Array.from(document.querySelectorAll('#gloss-list [data-gloss]')).map(card => {
    const i = card.dataset.gloss;
    return readTrio('gloss-'+i, card);
  });
  const status = document.getElementById('editstatus');
  if (status) status.textContent = 'Saving…';
  const res = await fetch('/api/lesson/save', {
    method:'POST',
    headers: csrfHeaders({'Content-Type':'application/json'}),
    body: JSON.stringify({
      file,
      title: readTrio('title'),
      objective: readTrio('objective'),
      course: readTrio('course'),
      audience: readTrio('audience'),
      duration: (document.getElementById('ed-duration')||{}).value || '',
      beats, quiz, glossary
    })
  });
  const data = await res.json();
  if (!data.ok) {
    if (status) status.textContent = data.error || 'Save failed';
    alert(data.error || 'Save failed');
    return;
  }
  const savedText = 'Saved. Backup: ' + (data.backup||'') + (data.valid===false ? ' · checker still has notes.' : '');
  if (status) status.textContent = savedText;
  authorDirty = false;
  await showInspect(file);
  // showInspect redraws the Author tab, so put the saved message back.
  const redrawn = document.getElementById('editstatus');
  if (redrawn) redrawn.textContent = savedText;
  refresh();
}
async function restoreEdits(file) {
  if (!confirm('Replace the current YAML with the .bak from the first save?')) return;
  const status = document.getElementById('editstatus');
  if (status) status.textContent = 'Restoring…';
  const res = await fetch('/api/lesson/save', {
    method:'POST',
    headers: csrfHeaders({'Content-Type':'application/json'}),
    body: JSON.stringify({file, restore:true})
  });
  const data = await res.json();
  if (!data.ok) {
    if (status) status.textContent = data.error || 'Restore failed';
    alert(data.error || 'Restore failed');
    return;
  }
  if (status) status.textContent = 'Restored from ' + (data.restored||'.bak');
  showInspect(file);
  refresh();
}
function showPreviews(urls) {
  tabCount('tab-caps-n', (urls || []).length);
  showLangGrid(document.getElementById('previews'), urls, 'No caption previews yet.', 'captionpreview', 'Preview captions');
}
function showSlides(urls) {
  tabCount('tab-slides-n', (urls || []).length);
  showLangGrid(document.getElementById('slides'), urls, 'No slides yet for this lesson.', 'slidesonly', 'Preview slides only');
}
function showCovers(urls) {
  tabCount('tab-covers-n', (urls || []).length);
  const box = document.getElementById('covers');
  if (!box) return;
  if (!urls || !urls.length) {
    box.innerHTML = '<div class="empty">No covers yet.<p><button type="button" class="empty-go" data-run="makecovers">Make covers</button></p></div>';
    box.style.gridTemplateColumns = '';
    return;
  }
  const labels = {
    en:'English · matched',
    zh:'Putonghua · matched',
    hk:'Cantonese · matched',
    'en+zh':'English · 简 slides',
    'en+hk':'English · 繁 slides',
    'zh+en':'Putonghua · EN slides',
    'zh+hk':'Putonghua · 繁 slides',
    'hk+en':'Cantonese · EN slides',
    'hk+zh':'Cantonese · 简 slides'
  };
  const stamp = Date.now();
  box.style.gridTemplateColumns = 'repeat(auto-fill, minmax(320px, 1fr))';
  box.innerHTML = urls.map(u => {
    const name = ((u.split('/').pop() || '').split('?')[0] || '');
    const stem = name.replace(/\\.png$/, '');
    const cell = stem.split('_').pop() || stem;
    const label = labels[cell] || cell;
    return '<figure><a class="lb-open" data-lang="'+esc(cell)+'" href="'+safeHref(u)+'?t='+stamp+'"><img src="'+safeHref(u)+'?t='+stamp+'" alt="'+esc(label)+'"></a><figcaption>'+esc(label)+'</figcaption></figure>';
  }).join('');
}
async function loadThemes() {
  const sel = document.getElementById('theme');
  if (!sel || sel.options.length) return;
  const rows = await (await fetch('/api/themes')).json();
  sel.innerHTML = rows.map(t =>
    `<option value="${esc(t.id)}">${esc(t.label || t.id)}</option>`
  ).join('');
}
let lessonRows = [];
let listFilter = 'all';
let listArea = 'all';
let listQuery = '';
const AREA_ORDER = ['ECON','ACC','AUD','GBA','GAME'];
function renderAreaFilters() {
  const box = document.getElementById('listarea');
  if (!box) return;
  const seen = {};
  lessonRows.forEach(r => { if (r.area) seen[r.area] = true; });
  const areas = AREA_ORDER.filter(a => seen[a]).concat(Object.keys(seen).filter(a => AREA_ORDER.indexOf(a) < 0).sort());
  const chips = ['all'].concat(areas);
  box.innerHTML = chips.map(a => {
    const label = a === 'all' ? 'All areas' : a;
    const on = listArea === a ? ' on' : '';
    return '<button type="button" data-area="'+esc(a)+'" class="'+on.trim()+'">'+esc(label)+'</button>';
  }).join('');
}
function langPill(label, langs) {
  const bits = langs || [];
  if (!bits.length) return '';
  return '<span class="pill">'+esc(label)+' '+esc(bits.join(' '))+'</span>';
}
const TRACK_PILL = {en:'EN', zh:'普', zh_cn:'普', zh_hk:'粵'};
function langPillText(r) {
  if (Array.isArray(r.declared) && r.declared.length) {
    return r.declared.map(c => TRACK_PILL[c] || c).join(' + ');
  }
  return r.mode === 'tri' ? 'EN / 普 / 粵' : 'EN + 普';
}
function cardHtml(r) {
  const on = selected===r.file ? ' on' : '';
  const ctx = (moduleContext && r.file===moduleContext && selected!==r.file) ? ' ctx' : '';
  return `<div class="lesson${on}${ctx}" data-file="${esc(r.file)}">
      <div class="lesson-top">
        <b>${esc(r.id)}</b>
        <span class="pill ${r.valid?'ok':'bad'}">${r.valid?'Valid':'Invalid'}</span>
      </div>
      <div class="lesson-title">${esc(r.title_en || r.file)}</div>
      <div class="meta-row">
        <span class="pill">${r.kind==='lesson' ? esc(r.beats)+' sections' : esc(r.beats)+' shorts'}</span>
        <span class="pill gold">${r.kind==='module'?'Module':(r.kind==='minicourse'?'Mini-course':esc(langPillText(r)))}</span>
      </div>
    </div>`;
}
(function setupCatalogToggle() {
  const side = document.querySelector('.sidebar');
  const btn = document.getElementById('catalogtoggle');
  if (!side || !btn) return;
  side.classList.add('catalog-collapsed');
  btn.onclick = () => {
    const collapsed = side.classList.toggle('catalog-collapsed');
    btn.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
    btn.textContent = collapsed ? 'Show lessons' : 'Hide lessons';
  };
})();
function collapseCatalogOnNarrow() {
  if (!window.matchMedia('(max-width: 1080px)').matches) return;
  const side = document.querySelector('.sidebar');
  const btn = document.getElementById('catalogtoggle');
  if (side) side.classList.add('catalog-collapsed');
  if (btn) { btn.setAttribute('aria-expanded', 'false'); btn.textContent = 'Show lessons'; }
}
function renderList() {
  const box = document.getElementById('list');
  const q = (listQuery || '').trim().toLowerCase();
  const rows = lessonRows.filter(r => {
    if (listFilter !== 'all' && r.kind !== listFilter) return false;
    if (listArea !== 'all' && r.area !== listArea) return false;
    if (!q) return true;
    const hay = [r.id, r.file, r.title_en, r.title_zh, r.title_zh_hk, ...(r.children||[]).map(c => c.id+' '+(c.title_en||''))].join(' ').toLowerCase();
    return hay.includes(q);
  });
  const mods = rows.filter(r => r.kind === 'module');
  const minis = rows.filter(r => r.kind === 'minicourse');
  const shorts = rows.filter(r => r.kind === 'lesson');
  if (!rows.length) {
    box.innerHTML = '<div class="empty">'+(q ? 'No match for “'+esc(listQuery)+'”.' : 'Nothing in this filter.')+'</div>';
    return;
  }
  if (listFilter === 'all') {
    box.innerHTML =
      (minis.length ? '<div class="list-head">Mini-courses · standalone shorts, not joined</div>' + minis.map(cardHtml).join('') : '') +
      (mods.length ? '<div class="list-head">Modules · 5–10 min units</div>' + mods.map(cardHtml).join('') : '') +
      (shorts.length ? '<div class="list-head">Shorts · 1–3 min lessons</div>' + shorts.map(cardHtml).join('') : '');
  } else {
    box.innerHTML = rows.map(cardHtml).join('');
  }
}
function parentModuleOf(file) {
  if (!file) return null;
  const id = String(file).replace(/\\.ya?ml$/,'');
  const hits = lessonRows.filter(r => r.kind === 'module' && (r.children||[]).some(c => c.file === file || c.id === file || c.id === id));
  if (moduleContext) {
    const hold = hits.find(r => r.file === moduleContext || r.id === moduleContext);
    if (hold) return hold;
  }
  return hits.length ? hits[0] : null;
}
function setWorkspace(row, file) {
  const sel = document.getElementById('sel');
  const crumb = document.getElementById('crumb');
  const howto = document.getElementById('howto');
  if (howto) howto.hidden = !!(row || file);
  if (!sel) return;
  if (row && row.kind === 'module') moduleContext = row.file;
  const parent = (row && row.kind === 'module') ? null : parentModuleOf(file);
  if (parent) moduleContext = parent.file;
  if (crumb) {
    if (parent) {
      crumb.hidden = false;
      crumb.innerHTML =
        '<button type="button" class="crumb" data-back="'+esc(parent.file)+'">← '+esc(parent.id)+'</button>' +
        '<span class="crumb-sep">in module</span>' +
        '<span>'+esc(parent.title_en || '')+'</span>';
    } else if (row && row.kind === 'module') {
      crumb.hidden = false;
      crumb.innerHTML = '<span class="crumb-sep">Module</span><span>'+esc(row.id)+'</span>';
    } else {
      crumb.hidden = true;
      crumb.innerHTML = '';
    }
  }
  if (!row) {
    sel.textContent = file ? ('Selected ' + file) : 'Pick a short or a module on the left.';
    renderModuleNav(null, file);
    return;
  }
  const kind = row.kind === 'module' ? 'Module' : (row.kind === 'minicourse' ? 'Mini-course' : 'Short');
  sel.innerHTML = '<b>'+esc(row.id)+'</b> · <span class="head-kind">'+esc(kind)+'</span>'
    + (row.title_en ? '<span class="head-title">'+esc(row.title_en)+'</span>' : '')
    + (row.title_zh ? '<span class="head-title">'+esc(row.title_zh)+'</span>' : '');
  renderModuleNav(row, file);
}
function partLabel(modId, childId) {
  const id = String(childId || '');
  if (modId && id.indexOf(modId + '-') === 0) return id.slice(modId.length + 1);
  const bits = id.split('-');
  return bits.length > 1 ? bits.slice(1).join('-') : id;
}
function renderModuleNav(row, file) {
  const nav = document.getElementById('modnav');
  if (!nav) return;
  const parent = (row && row.kind === 'module') ? row : parentModuleOf(file);
  const kids = (parent && parent.children) || [];
  if (!parent || !kids.length) {
    nav.hidden = true;
    nav.innerHTML = '';
    return;
  }
  const curFile = (row && row.file) || file || '';
  const curId = (row && row.id) || String(curFile).replace(/\\.ya?ml$/,'');
  const onMod = row && row.kind === 'module';
  let html = '<button type="button" class="modnav-mod'+(onMod?' on':'')+'" data-open="'+esc(parent.file)+'">'+esc(parent.id)+'</button>';
  kids.forEach(c => {
    const f = c.file || (c.id + '.yaml');
    const on = (!onMod && (f === curFile || c.id === curId)) ? ' on' : '';
    html += '<button type="button" class="modnav-part'+on+'" data-open="'+esc(f)+'" title="'+esc(c.title_en || c.id)+'">'+esc(partLabel(parent.id, c.id))+'</button>';
  });
  nav.hidden = false;
  nav.innerHTML = html;
}
function lessonLabel(row, file) {
  return (row && row.id) || String(file || '').replace(/[.]ya?ml$/, '');
}
function resetLessonStatus(row, file) {
  // Status, progress and reports belong to the previous lesson; start clean.
  if (document.body.classList.contains('busy')) return;
  const id = lessonLabel(row, file);
  setJob('', id ? 'Selected' : 'Idle');
  setProgress('Idle', 0, id ? (id + ' selected. Make slides, preview captions, or build the videos.') : '', '0:00', '');
  const report = document.getElementById('buildreport');
  if (report) report.hidden = true;
  const timing = document.getElementById('progtiming');
  if (timing) timing.hidden = true;
  const detail = document.getElementById('progdetail');
  if (detail) detail.textContent = '';
  const log = document.getElementById('log');
  if (log) log.textContent = '';
}
function selectLesson(file) {
  if (!file) return;
  if (authorDirty && !confirm("Discard unsaved edits?")) return;
  authorDirty = false;
  const switched = selected !== file;
  selected = file;
  const row = lessonRows.find(r => r.file === file || r.id === file);
  if (switched) resetLessonStatus(row, file);
  collapseCatalogOnNarrow();
  setWorkspace(row, file);
  if (row) applyMeta(row);
  showInspect(file);
  loadOutputs(file);
  renderList();
}
async function loadOutputs(file) {
  const j = await (await fetch('/api/outputs?file='+encodeURIComponent(file)+'&t='+Date.now())).json();
  if (selected !== file) return;
  showSlides(j.slides || []);
  showCovers(j.covers || []);
  showPreviews(j.previews || []);
  showQuiz(j.quiz || []);
  showCells(j.cells || []);
}
async function refresh() {
  await loadThemes();
  lessonRows = await (await fetch('/api/lessons')).json();
  renderAreaFilters();
  renderList();
}
document.getElementById('wshead').addEventListener('click', (ev) => {
  const back = ev.target.closest('[data-back]');
  if (back) { selectLesson(back.dataset.back); return; }
  const open = ev.target.closest('[data-open]');
  if (open) selectLesson(open.dataset.open);
});
document.getElementById('list').onclick = (ev) => {
  const el = ev.target.closest('.lesson');
  if (!el || !el.dataset.file) return;
  selectLesson(el.dataset.file);
};
document.getElementById('listfilter').onclick = (ev) => {
  const btn = ev.target.closest('[data-filter]');
  if (!btn) return;
  listFilter = btn.dataset.filter;
  document.querySelectorAll('#listfilter [data-filter]').forEach(b => b.classList.toggle('on', b === btn));
  renderList();
};
document.getElementById('listarea').onclick = (ev) => {
  const btn = ev.target.closest('[data-area]');
  if (!btn) return;
  listArea = btn.dataset.area;
  document.querySelectorAll('#listarea [data-area]').forEach(b => b.classList.toggle('on', b === btn));
  renderList();
};
async function uploadYaml(f) {
  if (!f) return;
  const body = new FormData();
  body.append('file', f);
  const res = await fetch('/api/upload', {method:'POST', headers: csrfHeaders(), body});
  const data = await res.json();
  if (!data.ok) { alert(data.error); return; }
  await refresh();
  selectLesson(data.file);
}
document.getElementById('file').onchange = (e) => uploadYaml(e.target.files[0]);
const drop = document.getElementById('drop');
;['dragenter','dragover'].forEach(ev => drop.addEventListener(ev, e => {
  e.preventDefault(); drop.classList.add('over');
}));
;['dragleave','drop'].forEach(ev => drop.addEventListener(ev, e => {
  e.preventDefault(); drop.classList.remove('over');
}));
drop.addEventListener('drop', e => {
  const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
  uploadYaml(f);
});
function syncTitleControls() {
  const match = document.getElementById('match_titles').checked;
  const wrap = document.getElementById('shared_labels_wrap');
  const hint = document.getElementById('titles_hint');
  wrap.style.display = match ? 'none' : 'block';
  hint.textContent = match
    ? 'Each video paints titles in its own language. Speech and captions stay on their own languages.'
    : 'Every video uses the same slide language below. Use this only if you want one shared picture.';
}
document.getElementById('match_titles').addEventListener('change', syncTitleControls);
syncTitleControls();
function clampFade(el) {
  let n = Number(el.value);
  if (!Number.isFinite(n)) n = 0;
  n = Math.max(0, Math.min(0.5, n));
  el.value = String(Math.round(n * 100) / 100);
  if (el.value === '') el.value = '0';
  document.querySelectorAll('.presets[data-for="'+el.id+'"] button').forEach(b => {
    b.classList.toggle('on', Number(b.dataset.v) === Number(el.value));
  });
}
['still_fade','beat_fade'].forEach(id => {
  const el = document.getElementById(id);
  if (!el) return;
  el.addEventListener('change', () => clampFade(el));
});
document.querySelectorAll('.presets button').forEach(b => {
  b.addEventListener('click', () => {
    const el = document.getElementById(b.parentElement.dataset.for);
    if (!el) return;
    el.value = b.dataset.v;
    clampFade(el);
  });
});
document.getElementById('mixgrid').addEventListener('change', (e) => {
  const box = e.target.closest('label.cell');
  if (box) box.classList.toggle('on', e.target.checked);
});
document.getElementById('packspeeds').addEventListener('change', (e) => {
  const box = e.target.closest('label.cell');
  if (box) box.classList.toggle('on', e.target.checked);
});
document.querySelectorAll('#mixgrid [data-cell]').forEach(el => {
  el.parentElement.classList.toggle('on', el.checked);
});
function selectedCells() {
  return Array.from(document.querySelectorAll('#mixgrid [data-cell]:checked'))
    .filter(el => !el.disabled)
    .map(el => el.dataset.cell);
}
async function startJob(slidesOnly, captionPreview, preflight = false) {
  if (!selected) { alert('Pick a short or a module first.'); return; }
  const cells = selectedCells();
  if (!cells.length) { alert('Tick a matched video, or tick both Speech and Slides under Mix languages.'); return; }
  if (cells.length > 12 && !confirm('This will build '+cells.length+' videos. Continue?')) return;
  document.getElementById('buildreport').hidden = true;
  const runningMsg = preflight ? 'Checking inputs.' : captionPreview ? 'Stamping captions…' : (slidesOnly ? 'Painting slides…' : 'Building…');
  document.getElementById('log').textContent = runningMsg;
  setBusy(true, runningMsg);
  setJob('run', runningMsg.replace('…',''));
  const timingBox = document.getElementById('progtiming');
  if (timingBox) timingBox.hidden = true;
  setProgress(runningMsg.replace('…',''), 4, selected || '', '0:00', '');
  if (captionPreview) showTab('captions');
  else if (slidesOnly) showTab('slides');
  try {
  const response = await fetch('/api/build', {
    method:'POST',
    headers: csrfHeaders({'Content-Type':'application/json'}),
    body: JSON.stringify({
      file: selected,
      force_tts: document.getElementById('force').checked,
      labels: document.getElementById('labels').value,
      slides_only: slidesOnly,
      caption_preview: captionPreview,
      preflight,
      all: false,
      options: {
        local_audio: document.getElementById("local_audio").checked,
        voice_en: document.getElementById('voice_en').value,
        voice_zh_cn: document.getElementById('voice_zh_cn').value,
        voice_zh_hk: document.getElementById('voice_zh_hk').value,
        tts_backend: document.getElementById('tts_backend').value,
        tts_rate: document.getElementById('tts_rate').value,
        tts_volume: document.getElementById('tts_volume').value,
        tts_pitch: document.getElementById('tts_pitch').value,
        caption_size: document.getElementById('caption_size').value,
        caption_align: document.getElementById('caption_align').value,
        caption_lines: document.getElementById('caption_lines').value,
        caption_opacity: document.getElementById('caption_opacity').value,
        cells: cells,
        match_titles: document.getElementById('match_titles').checked,
        theme: document.getElementById('theme').value,
        progress_bar: document.getElementById('progress_bar').checked ? '1' : '0',
        stage_cards: document.getElementById('stage_cards').checked ? '1' : '0',
        experiment_pack: document.getElementById('experiment_pack').checked ? '1' : '0',
        pack_speeds: Array.from(document.querySelectorAll('#packspeeds [data-speed]:checked')).map(el => el.dataset.speed).join(','),
        pack_nocap: document.getElementById('pack_nocap').checked ? '1' : '0',
        still_fade: document.getElementById('still_fade').value,
        beat_fade: document.getElementById('beat_fade').value
      }
    })
  });
  if (!response.ok) throw new Error((await response.json()).error || 'Could not start the job.');
  } catch (err) {
    setBusy(false);
    setJob('err', 'Error');
    document.getElementById('log').textContent = String(err && err.message || err);
    return;
  }
  const poll = setInterval(async () => {
    const j = await (await fetch('/api/job')).json();
    document.getElementById('log').textContent = j.log || j.status;
    setProgress(j.step || j.status, j.pct, j.detail || '', j.elapsed || '0:00', j.timing || '');
    if (j.log_path) {
      const box = document.getElementById('logpath');
      const href = j.log_url || ('/media/' + String(j.log_path).replace(/^out\\//,''));
      if (box) box.innerHTML = 'Log: <a href="'+safeHref(href)+'" target="_blank" rel="noopener">'+esc(j.log_path)+'</a>';
    }
    if (j.log_url) {
      const a = document.getElementById('lessonlog');
      if (a) a.href = j.log_url;
    }
    if (j.status === 'running') return;
    clearInterval(poll);
    setBusy(false);
    if (j.status === 'ok') {
      setJob('ok', preflight ? 'Preflight passed' : captionPreview ? 'Captions ready' : slidesOnly ? 'Slides ready' : 'Videos ready');
    } else {
      setJob('err', preflight ? 'Preflight failed' : captionPreview ? 'Captions failed' : slidesOnly ? 'Slides failed' : 'Build failed');
    }
    if (j.report_url) {
      const summary = j.report_summary;
      document.getElementById('buildreport').hidden = false;
      document.getElementById('reportlink').href = j.report_url;
      const label = summary.mode === 'preflight' ? 'Preflight report' : 'Build report';
      document.getElementById('reportsummary').textContent =
        label + ' | ' + summary.verified + ' verified videos | ' + summary.failed + ' failed | ' + summary.warnings + ' warnings';
      document.getElementById('reportdetail').textContent = [...summary.problems, ...summary.cuts].join('\\n');
    }
    if (preflight) return;
    showCells(j.cells || []);
    showSlides(j.slides || []);
    showPreviews(j.previews || []);
    if (j.status === 'ok') {
      if (captionPreview) showTab('captions');
      else if (slidesOnly) showTab('slides');
      else if ((j.cells || []).length) showTab('videos');
      else if ((j.previews || []).length) showTab('captions');
      else if ((j.slides || []).length) showTab('slides');
    }
    refresh();
    if (selected) loadOutputs(selected);
  }, 1000);
}
document.getElementById('preflight').onclick = () => startJob(false, false, true);
document.getElementById('build').onclick = () => startJob(false, false);
document.getElementById('slidesonly').onclick = () => startJob(true, false);
document.getElementById('captionpreview').onclick = () => startJob(false, true);
document.getElementById('makecovers').onclick = () => makeCovers();
const VOICE_SETS = {
  edge: {
    en: [
      ['en-US-GuyNeural', 'Guy (US male)'],
      ['en-US-JennyNeural', 'Jenny (US female)'],
      ['en-GB-RyanNeural', 'Ryan (UK male)'],
      ['en-GB-SoniaNeural', 'Sonia (UK female)'],
      ['en-HK-SamNeural', 'Sam (HK English male)'],
      ['en-HK-YanNeural', 'Yan (HK English female)']
    ],
    zh: [
      ['zh-CN-YunxiNeural', 'Yunxi (male)'],
      ['zh-CN-YunyangNeural', 'Yunyang (male, news)'],
      ['zh-CN-XiaoxiaoNeural', 'Xiaoxiao (female)'],
      ['zh-CN-XiaoyiNeural', 'Xiaoyi (female)']
    ],
    hk: [
      ['zh-HK-WanLungNeural', 'WanLung (male)'],
      ['zh-HK-HiuMaanNeural', 'HiuMaan (female)'],
      ['zh-HK-HiuGaaiNeural', 'HiuGaai (female)']
    ]
  },
  google: {
    en: [
      ['en-US-Neural2-D', 'Neural2 D (US male)'],
      ['en-US-Neural2-C', 'Neural2 C (US female)'],
      ['en-US-Neural2-J', 'Neural2 J (US male)'],
      ['en-GB-Neural2-B', 'Neural2 B (UK male)'],
      ['en-GB-Neural2-A', 'Neural2 A (UK female)']
    ],
    zh: [
      ['cmn-CN-Neural2-C', 'Neural2 C (male)'],
      ['cmn-CN-Neural2-B', 'Neural2 B (male)'],
      ['cmn-CN-Neural2-A', 'Neural2 A (female)'],
      ['cmn-CN-Neural2-D', 'Neural2 D (female)']
    ],
    hk: [
      ['yue-HK-Neural2-D', 'Neural2 D (male)'],
      ['yue-HK-Neural2-A', 'Neural2 A (female)'],
      ['yue-HK-Neural2-B', 'Neural2 B (male)'],
      ['yue-HK-Neural2-C', 'Neural2 C (female)']
    ]
  }
};
function fillVoices(selectId, pairs, prefer) {
  const el = document.getElementById(selectId);
  if (!el) return;
  const keep = prefer || el.value;
  el.innerHTML = pairs.map(([v, label]) => '<option value="'+esc(v)+'">'+esc(label)+'</option>').join('');
  if (pairs.some(([v]) => v === keep)) el.value = keep;
}
function applyTtsBackend() {
  const backend = document.getElementById('tts_backend').value;
  const set = backend === 'google' ? VOICE_SETS.google : VOICE_SETS.edge;
  fillVoices('voice_en', set.en);
  fillVoices('voice_zh_cn', set.zh);
  fillVoices('voice_zh_hk', set.hk);
  const hint = document.getElementById('tts_hint');
  if (hint) {
    hint.textContent = backend === 'edge'
      ? 'Edge is free and needs no key.'
      : 'Google needs an API key in VF_GOOGLE_TTS_KEY, GOOGLE_API_KEY, a .env in the video-factory root, or secrets/google-tts-key.txt. Restart the console after you set the key.';
  }
}
const ttsBackend = document.getElementById('tts_backend');
if (ttsBackend) ttsBackend.addEventListener('change', applyTtsBackend);
async function makeCovers() {
  if (!selected) { alert('Pick a short first.'); return; }
  const box = document.getElementById('covers');
  setBusy(true, 'Making covers…');
  setProgress('Making covers', 40, selected || '');
  showTab('covers');
  if (box) box.innerHTML = '<div class="empty">Making the covers…</div>';
  try {
    const res = await fetch('/api/covers', {
      method:'POST',
      headers: csrfHeaders({'Content-Type':'application/json'}),
      body: JSON.stringify({file: selected})
    });
    const raw = await res.text();
    let data = {};
    try { data = JSON.parse(raw); } catch (e) { data = {ok:false, error: raw.slice(0, 240) || ('HTTP '+res.status)}; }
    if (!data.ok) {
      setJob('err', 'Covers failed');
      setProgress('Covers failed', 0, data.error || 'Could not make covers');
      if (box) box.innerHTML = '<div class="empty">'+esc(data.error || 'Could not make covers')+'</div>';
      alert(data.error || 'Could not make covers');
      return;
    }
    showCovers(data.covers || []);
    showTab('covers');
    const n = data.count || (data.covers || []).length || 0;
    setJob('ok', 'Covers ready');
    setProgress('Covers ready', 100, n + (n === 1 ? ' cover' : ' covers')
      + (Array.isArray(data.languages) && data.languages.length ? ' for ' + data.languages.map(c => TRACK_PILL[c] || c).join(' + ') : ''));
  } catch (err) {
    setJob('err', 'Covers failed');
    setProgress('Covers failed', 0, String(err));
    if (box) box.innerHTML = '<div class="empty">'+esc(String(err))+'</div>';
    alert(String(err));
  } finally {
    setBusy(false);
  }
}
const listSearch = document.getElementById('listsearch');
if (listSearch) listSearch.addEventListener('input', (ev) => {
  listQuery = ev.target.value || '';
  renderList();
});
async function zipCourse(course) {
  setBusy(true, 'Writing course zip…');
  setProgress('Writing zip', 30, course);
  const res = await fetch('/api/bundle', {
    method:'POST',
    headers: csrfHeaders({'Content-Type':'application/json'}),
    body: JSON.stringify({course})
  });
  const data = await res.json();
  setBusy(false);
  const hint = document.getElementById('bundlehint');
  if (!data.ok) {
    if (hint) hint.textContent = data.error || 'Could not write zip';
    alert(data.error || 'Could not write zip');
    return;
  }
  const mb = ((data.bytes || 0)/1048576).toFixed(1);
  const zipName = String(data.zip || '').split('/').pop();
  if (hint) hint.innerHTML = 'Wrote <a href="'+safeHref(data.zip)+'" download> '+esc(zipName)+'</a> ('+mb+' MB). <a href="'+safeHref(data.sop)+'" target="_blank" rel="noopener">SOP</a>';
  document.getElementById('log').textContent = 'Course pack ' + data.course + ' → ' + data.zip;
}
async function zipRa() {
  if (!selected) { alert('Pick a short or a module first.'); return; }
  setBusy(true, 'Writing RA zip…');
  setProgress('Writing RA zip', 30, selected);
  const res = await fetch('/api/ra-zip', {
    method:'POST',
    headers: csrfHeaders({'Content-Type':'application/json'}),
    body: JSON.stringify({file: selected})
  });
  const data = await res.json();
  setBusy(false);
  const hint = document.getElementById('rahint');
  if (!data.ok) {
    if (hint) hint.textContent = data.error || 'Could not write RA zip';
    alert(data.error || 'Could not write RA zip');
    return;
  }
  const mb = ((data.bytes || 0)/1048576).toFixed(1);
  const miss = (data.missing && data.missing.length) ? ' Missing: ' + data.missing.length + '.' : '';
  const zipName = String(data.zip || '').split('/').pop();
  if (hint) hint.innerHTML = 'Wrote <a href="'+safeHref(data.zip)+'" download>'+esc(zipName)+'</a> ('+mb+' MB).'+esc(miss);
  document.getElementById('log').textContent = 'RA pack ' + data.id + ' → ' + data.zip;
}
document.getElementById('bundle-ra').onclick = zipRa;
document.getElementById('bundle-econ').onclick = () => zipCourse('ECON');
document.getElementById('bundle-acc').onclick = () => zipCourse('ACC');
document.getElementById('bundle-gba').onclick = () => zipCourse('GBA');
document.getElementById('bundle-lae').onclick = () => zipCourse('LAE');
document.getElementById('bundle-game').onclick = () => zipCourse('GAME');
document.getElementById('exportquiz').onclick = async () => {
  if (!selected) { alert('Pick a short or a module first.'); return; }
  setBusy(true, 'Exporting quiz…');
  setProgress('Exporting quiz', 20, selected);
  const res = await fetch('/api/quiz', {
    method:'POST',
    headers: csrfHeaders({'Content-Type':'application/json'}),
    body: JSON.stringify({file: selected})
  });
  const data = await res.json();
  setBusy(false);
  if (!data.ok) {
    setJob('err', 'Quiz failed');
    setProgress('Quiz failed', 0, data.error || 'Could not export quiz');
    alert(data.error || 'Could not export quiz'); return;
  }
  document.getElementById('log').textContent = 'Wrote quiz for ' + data.id + ' (' + data.count + ' files).';
  setJob('ok', 'Quiz ready');
  setProgress('Quiz ready', 100, data.id + ' · ' + data.count + (data.count === 1 ? ' file' : ' files'));
  showTab('quiz');
  showQuiz(data.files || []);
  refresh();
};
document.getElementById('clearcache').onclick = async () => {
  if (!selected) { alert('Pick a short or a module first.'); return; }
  if (!confirm('Delete cached slides, caption previews, clips, and videos for this lesson? Speech files stay.')) return;
  setBusy(true, 'Clearing cache…');
  const res = await fetch('/api/clear', {
    method:'POST',
    headers: csrfHeaders({'Content-Type':'application/json'}),
    body: JSON.stringify({file: selected})
  });
  const data = await res.json();
  setBusy(false);
  if (!data.ok) { alert(data.error || 'Could not clear cache'); return; }
  document.getElementById('log').textContent = 'Cleared ' + (data.cleared||[]).join(', ') + ' for ' + data.id + '. Next preview or build will paint from scratch.';
  setProgress('Cache cleared', 100, data.id);
  showSlides([]);
  showPreviews([]);
  showCells([]);
  await refresh();
  if (selected) loadOutputs(selected);
};
function deckSuffix(name) {
  const i = (name || '').lastIndexOf('.');
  return i < 0 ? '' : name.slice(i).toLowerCase();
}
function deckSyncFields() {
  const f = document.getElementById('deck-file').files[0];
  const suffix = f ? deckSuffix(f.name) : '';
  document.getElementById('deck-tex-wrap').hidden = suffix !== '.pdf';
  document.getElementById('deck-fallback-wrap').hidden = !(suffix === '.pptx' || suffix === '.tex');
}
function deckClearResult() {
  deckShowResult('');
}
function deckSetBusy(on, name) {
  const busy = document.getElementById('deck-busy');
  const panel = document.getElementById('deckimport');
  const button = document.getElementById('deck-go');
  if (busy) {
    busy.hidden = !on;
    const text = document.getElementById('deck-busy-text');
    const suffix = deckSuffix(name || '');
    if (text) text.textContent = suffix === '.tex'
      ? 'Importing ' + name + '… compiling the Beamer slides with LaTeX can take a minute.'
      : 'Importing ' + (name || 'deck') + '…';
  }
  if (panel) {
    panel.classList.toggle('busy', !!on);
    panel.querySelectorAll('input, button').forEach(el => { el.disabled = !!on; });
  }
  if (button) button.textContent = on ? 'Importing…' : 'Import deck';
}
async function deckPreviewSlides(file) {
  await selectLesson(file);
  const row = lessonRows.find(r => r.file === file || r.id === file);
  if (selected !== file && !(row && selected === row.file)) return; // unsaved-edits prompt was cancelled
  showTab('build');
  const btn = document.getElementById('slidesonly');
  if (btn) btn.click();
}
function deckShowResult(html) {
  document.getElementById('deck-result').innerHTML = html;
}
async function importDeck() {
  const button = document.getElementById('deck-go');
  const deck = document.getElementById('deck-file').files[0];
  if (!deck) { deckShowResult('<div class="deck-error">Choose a deck file (.pptx, .pdf or .tex).</div>'); return; }
  const suffix = deckSuffix(deck.name);
  if (!['.pptx', '.pdf', '.tex'].includes(suffix)) {
    deckShowResult('<div class="deck-error">The deck must be a .pptx, .pdf or .tex file.</div>'); return;
  }
  const langs = [...document.querySelectorAll('input[name="deck-lang"]:checked')].map(c => c.value);
  if (!langs.length) { deckShowResult('<div class="deck-error">Pick at least one language.</div>'); return; }
  const body = new FormData();
  body.append('deck', deck);
  if (suffix === '.pdf') {
    const tex = document.getElementById('deck-tex').files[0];
    if (tex) body.append('tex', tex);
  } else {
    const pdf = document.getElementById('deck-pdf').files[0];
    const slides = [...document.getElementById('deck-slides').files];
    if (pdf && slides.length) { deckShowResult('<div class="deck-error">Attach either an exported PDF or slide images, not both.</div>'); return; }
    if (pdf) body.append('pdf', pdf);
    slides.forEach(s => body.append(deckSuffix(s.name) === '.zip' ? 'slides_zip' : 'slides', s));
  }
  const id = document.getElementById('deck-id').value.trim();
  if (id) body.append('lesson_id', id);
  body.append('languages', langs.join(','));
  if (document.getElementById('deck-group').checked) body.append('group_overlays', '1');
  if (document.getElementById('deck-xlsx').checked) body.append('xlsx', '1');
  deckSetBusy(true, deck.name);
  deckShowResult('');
  let res, data;
  try {
    res = await fetch('/api/deck-import', {method:'POST', headers: csrfHeaders(), body});
    data = await res.json();
  } catch (err) {
    deckSetBusy(false);
    button.disabled = false;
    deckShowResult('<div class="deck-error">Import failed: ' + esc(err && err.message || err) + '</div>');
    return;
  }
  deckSetBusy(false);
  button.disabled = false;
  const warnings = (data.warnings || []).map(w =>
    '<li' + (/missing narration/i.test(w) ? ' class="deck-missing"' : '') + '>' + esc(w) + '</li>').join('');
  if (!data.ok) {
    deckShowResult('<div class="deck-error">' + esc(data.error || ('Import refused (' + res.status + ').')) + '</div>'
      + (warnings ? '<ul>' + warnings + '</ul>' : ''));
    return;
  }
  await refresh();
  const verrs = (data.validation_errors || []).map(e => '<li>' + esc(e) + '</li>').join('');
  deckShowResult('<div><strong>Imported ' + esc(data.id) + '</strong> · ' + esc(data.beats) + ' beat(s)</div>'
    + '<div class="muted">' + esc(data.path) + (data.xlsx ? ' · ' + esc(data.xlsx) : '') + '</div>'
    + (warnings ? '<ul>' + warnings + '</ul>' : '')
    + (verrs && !warnings ? '<div>Validation:</div><ul>' + verrs + '</ul>' : '')
    + '<div class="deck-actions"><button type="button" id="deck-preview" data-file="' + esc(data.file) + '">Preview slides</button>'
    + '<button type="button" id="deck-open" data-file="' + esc(data.file) + '">Open in editor</button></div>');
  const open = document.getElementById('deck-open');
  if (open) open.onclick = () => { selectLesson(open.dataset.file); showTab('author'); };
  const preview = document.getElementById('deck-preview');
  if (preview) preview.onclick = () => deckPreviewSlides(preview.dataset.file);
}
document.getElementById('deck-file').onchange = () => { deckSyncFields(); deckClearResult(); };
['deck-tex', 'deck-pdf', 'deck-slides', 'deck-id', 'deck-group', 'deck-xlsx'].forEach(id => {
  const el = document.getElementById(id);
  if (el) el.addEventListener(el.type === 'text' ? 'input' : 'change', deckClearResult);
});
document.querySelectorAll('input[name="deck-lang"]').forEach(el => el.addEventListener('change', deckClearResult));
document.getElementById('deck-go').onclick = importDeck;
refresh();
</script>
</body>
</html>
"""



# ---------------------------------------------------------------------------
# Deck import (Beamer .tex / .pdf, PowerPoint .pptx) from the console
# ---------------------------------------------------------------------------

DECK_IMPORT_MAX_BYTES = 200 * 1024 * 1024
DECK_IMPORT_MAX_SLIDES = 500
DECK_SUFFIXES = {".pptx", ".pdf", ".tex"}
DECK_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
_DECK_FILE_FIELDS = {"deck", "tex", "pdf", "slides", "slides_zip"}
_DECK_TRUE = {"1", "true", "on", "yes"}
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_deck_import_lock = threading.Lock()


class DeckImportRequestError(Exception):
    """A rejected deck-import request, with the HTTP status to return."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


_RAW_FILENAME_RE = re.compile(
    r'(?:^|;)\s*filename\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^;\s]*)|(".*))',
    re.IGNORECASE,
)


def _parse_multipart(content_type: str, raw: bytes) -> tuple[dict[str, str], dict[str, list[tuple[str, bytes]]]]:
    """Parse a browser multipart/form-data body into text fields and file parts."""
    from email.parser import BytesParser
    from email.policy import HTTP

    if "multipart/form-data" not in content_type or "boundary=" not in content_type:
        raise DeckImportRequestError("expected a multipart form upload")
    message = BytesParser(policy=HTTP).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1", "replace") + b"\r\n\r\n" + raw
    )
    if not message.is_multipart():
        raise DeckImportRequestError("could not read the multipart form upload")
    fields: dict[str, str] = {}
    files: dict[str, list[tuple[str, bytes]]] = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not isinstance(name, str) or not name:
            continue
        payload = part.get_payload(decode=True)
        data = payload if isinstance(payload, bytes) else b""
        filename = part.get_filename()
        if filename is None:
            charset = part.get_content_charset() or "utf-8"
            fields[name] = data.decode(charset, "replace")
        elif filename == "" and not data:
            continue  # an empty optional file input
        else:
            # email.policy.HTTP applies RFC 5322 quoted-pair unescaping, which
            # silently strips single backslashes from filename="sub\evil.yaml".
            raw_disp = next(
                (val for key, val in part.raw_items() if key.lower() == "content-disposition"),
                "",
            )
            for match in _RAW_FILENAME_RE.finditer(raw_disp):
                raw_fn = next((g for g in match.groups() if g is not None), "")
                if "\\" in raw_fn:
                    raise DeckImportRequestError(f"unsafe file name {raw_fn!r}")
            files.setdefault(name, []).append((filename, data))
    return fields, files


def _safe_upload_name(filename: str, allowed: set[str], label: str) -> str:
    """Return a bare filename, rejecting traversal, absolute paths and other extensions."""
    name = filename or ""
    if (
        not name.strip()
        or name in {".", ".."}
        or "/" in name
        or "\\" in name
        or ":" in name
        or "\x00" in name
        or name.startswith("~")
        or Path(name).name != name
        or Path(name).is_absolute()
    ):
        raise DeckImportRequestError(f"{label}: unsafe file name {filename!r}.")
    if Path(name).suffix.lower() not in allowed:
        allowed_text = ", ".join(sorted(allowed))
        raise DeckImportRequestError(f"{label}: {name} is not a supported file type ({allowed_text}).")
    return name


def _deck_flag(fields: dict[str, str], name: str) -> bool:
    return (fields.get(name) or "").strip().lower() in _DECK_TRUE


def _extract_slide_zip(data: bytes, target: Path, budget: list[int]) -> None:
    """Extract PNG/JPEG slides from an uploaded zip, rejecting unsafe members."""
    import stat
    import zipfile

    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise DeckImportRequestError("Slide images zip is not a valid zip file.") from exc
    with archive:
        for info in archive.infolist():
            member = info.filename
            parts = [p for p in member.replace("\\", "/").split("/") if p not in ("", ".")]
            if (
                member.startswith(("/", "\\"))
                or "\\" in member
                or ":" in member
                or "\x00" in member
                or ".." in parts
            ):
                raise DeckImportRequestError(f"Slide images zip contains an unsafe path: {member!r}.")
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise DeckImportRequestError(f"Slide images zip contains a link: {member!r}.")
            if info.is_dir() or not parts:
                continue
            base = parts[-1]
            if parts[0] == "__MACOSX" or base.startswith("."):
                continue
            if Path(base).suffix.lower() not in DECK_IMAGE_SUFFIXES:
                continue
            budget[0] -= 1
            budget[1] -= info.file_size
            if budget[0] < 0:
                raise DeckImportRequestError(f"Too many slide images (limit {DECK_IMPORT_MAX_SLIDES}).")
            if budget[1] < 0:
                raise DeckImportRequestError("Slide images are too large when uncompressed.")
            if Path(base).stem.upper() in _WINDOWS_RESERVED:
                raise DeckImportRequestError(f"Slide images zip contains a reserved name: {member!r}.")
            dest = target / base
            if dest.resolve().parent != target.resolve():
                raise DeckImportRequestError(f"Slide images zip contains an unsafe path: {member!r}.")
            if dest.exists():
                raise DeckImportRequestError(f"Two slide images share the name {base!r}.")
            with archive.open(info) as src:
                content = src.read(info.file_size + 1)
            if len(content) > info.file_size:
                raise DeckImportRequestError("Slide images zip is inconsistent.")
            dest.write_bytes(content)


def _lesson_id_taken(lesson_id: str) -> str | None:
    """Where an existing lesson or folder already uses this id (case-insensitive), if any."""
    from catalog import iter_lesson_paths

    wanted = lesson_id.casefold()
    folder = LESSONS / lesson_id
    if folder.exists() or folder.is_symlink():
        return _rel_to_root(folder)
    if LESSONS.is_dir():
        for child in LESSONS.iterdir():
            if child.name.casefold() == wanted:
                return _rel_to_root(child)
    for path in iter_lesson_paths(include_hidden=True):
        if path.stem.casefold() == wanted:
            return _rel_to_root(path)
    for root in (MODULES, MINICOURSES):
        if root.is_dir():
            for path in root.glob("*.y*ml"):
                if path.stem.casefold() == wanted:
                    return _rel_to_root(path)
    return None


def deck_import_request(
    fields: dict[str, str],
    files: dict[str, list[tuple[str, bytes]]],
) -> tuple[int, dict[str, Any]]:
    """Import an uploaded deck into lessons/<ID>/ and return (HTTP status, JSON payload)."""
    import contextlib
    import import_deck
    import tempfile

    try:
        unknown = sorted(set(files) - _DECK_FILE_FIELDS)
        if unknown:
            raise DeckImportRequestError(f"Unexpected upload field: {unknown[0]}.")
        decks = files.get("deck") or []
        if len(decks) != 1:
            raise DeckImportRequestError("Choose one deck file (.pptx, .pdf or .tex).")
        deck_name = _safe_upload_name(decks[0][0], DECK_SUFFIXES, "Deck")
        deck_suffix = Path(deck_name).suffix.lower()
        for key in ("tex", "pdf", "slides_zip"):
            if len(files.get(key) or []) > 1:
                raise DeckImportRequestError(f"Attach only one {key} file.")
        tex_parts = files.get("tex") or []
        pdf_parts = files.get("pdf") or []
        slide_parts = files.get("slides") or []
        zip_parts = files.get("slides_zip") or []
        if tex_parts and deck_suffix != ".pdf":
            raise DeckImportRequestError("A Beamer notes .tex file can only accompany a .pdf deck.")
        if (pdf_parts or slide_parts or zip_parts) and deck_suffix == ".pdf":
            raise DeckImportRequestError("An exported PDF or slide images can only accompany a .pptx or .tex deck.")
        if pdf_parts and (slide_parts or zip_parts):
            raise DeckImportRequestError("Attach either an exported PDF or slide images, not both.")
        if len(slide_parts) > DECK_IMPORT_MAX_SLIDES:
            raise DeckImportRequestError(f"Too many slide images (limit {DECK_IMPORT_MAX_SLIDES}).")

        languages = (fields.get("languages") or "en").strip() or "en"
        try:
            import_deck.parse_languages(languages)
        except import_deck.ImportDeckError as exc:
            raise DeckImportRequestError(str(exc).replace("--languages", "Languages")) from exc
        lesson_id = (fields.get("lesson_id") or "").strip() or import_deck.default_lesson_id(Path(deck_name))
        if not import_deck.LESSON_ID_RE.fullmatch(lesson_id) or lesson_id.upper() in _WINDOWS_RESERVED:
            raise DeckImportRequestError(
                "Invalid lesson id. Use only letters, digits, underscores, and hyphens."
            )
        title = (fields.get("title") or "").strip() or None

        lessons_root = LESSONS.resolve()
        out = LESSONS / lesson_id
        if out.resolve().parent != lessons_root:
            raise DeckImportRequestError("The lesson folder must stay inside lessons/.")

        with _deck_import_lock:
            taken = _lesson_id_taken(lesson_id)
            if taken is not None:
                return 409, {
                    "ok": False,
                    "error": (
                        f"A lesson or folder named {lesson_id} already exists ({taken}). "
                        "Nothing was overwritten. Enter a different lesson id and import again."
                    ),
                    "conflict": True,
                    "id": lesson_id,
                }
            with tempfile.TemporaryDirectory(prefix="vf-console-deck-") as temp:
                work = Path(temp)
                deck_path = work / "deck" / deck_name
                deck_path.parent.mkdir()
                deck_path.write_bytes(decks[0][1])
                tex_path = None
                if tex_parts:
                    tex_name = _safe_upload_name(tex_parts[0][0], {".tex"}, "Beamer notes")
                    tex_path = work / "tex" / tex_name
                    tex_path.parent.mkdir()
                    tex_path.write_bytes(tex_parts[0][1])
                pdf_path = None
                if pdf_parts:
                    pdf_name = _safe_upload_name(pdf_parts[0][0], {".pdf"}, "Exported PDF")
                    pdf_path = work / "pdf" / pdf_name
                    pdf_path.parent.mkdir()
                    pdf_path.write_bytes(pdf_parts[0][1])
                slides_dir = None
                if slide_parts or zip_parts:
                    slides_dir = work / "slides"
                    slides_dir.mkdir()
                    budget = [DECK_IMPORT_MAX_SLIDES, DECK_IMPORT_MAX_BYTES]
                    for filename, data in slide_parts:
                        image_name = _safe_upload_name(filename, DECK_IMAGE_SUFFIXES, "Slide image")
                        budget[0] -= 1
                        if (slides_dir / image_name).exists():
                            raise DeckImportRequestError(f"Two slide images share the name {image_name!r}.")
                        (slides_dir / image_name).write_bytes(data)
                    if zip_parts:
                        _safe_upload_name(zip_parts[0][0], {".zip"}, "Slide images zip")
                        _extract_slide_zip(zip_parts[0][1], slides_dir, budget)

                args = argparse.Namespace(
                    input=deck_path,
                    out=out,
                    lesson_id=lesson_id,
                    title=title,
                    tex=tex_path,
                    slides_dir=slides_dir,
                    pdf=pdf_path,
                    latex_engine=None,
                    languages=languages,
                    notes_lang=None,
                    seconds=15,
                    dpi=None,
                    group_overlays=_deck_flag(fields, "group_overlays"),
                    xlsx=_deck_flag(fields, "xlsx"),
                    theme=None,
                    force=False,
                    quiet=False,
                )
                LESSONS.mkdir(exist_ok=True)
                stdout, stderr = io.StringIO(), io.StringIO()
                failure: str | None = None
                try:
                    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                        yaml_path = import_deck.import_deck(args)
                except (import_deck.ImportDeckError, OSError, ValueError, yaml.YAMLError) as exc:
                    failure = str(exc) or exc.__class__.__name__
                    yaml_path = None
                if failure is not None or yaml_path is None or not yaml_path.is_file():
                    if out.is_dir():
                        shutil.rmtree(out, ignore_errors=True)
                    elif out.exists():
                        out.unlink(missing_ok=True)
                    detail = failure or "The importer did not write a lesson."
                    warnings = [_plain_deck_text(w, work) for w in _deck_warnings(stderr.getvalue())]
                    return 400, {
                        "ok": False,
                        "error": plain_deck_error(detail, deck_suffix, work),
                        "warnings": warnings,
                    }

            lesson = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
            beats = lesson.get("beats") if isinstance(lesson, dict) else None
            errors = validate(lesson, source=yaml_path) if isinstance(lesson, dict) else []
            xlsx_path = out / f"{lesson_id}.xlsx"
            invalidate_list_cache()
            return 200, {
                "ok": True,
                "id": lesson_id,
                "file": yaml_path.name,
                "path": _rel_to_root(yaml_path),
                "beats": len(beats) if isinstance(beats, list) else 0,
                "warnings": _deck_warnings(stderr.getvalue()),
                "log": [line for line in stdout.getvalue().splitlines() if line.strip()],
                "xlsx": _rel_to_root(xlsx_path) if xlsx_path.is_file() else None,
                "validation_errors": list(errors),
            }
    except DeckImportRequestError as exc:
        return exc.status, {"ok": False, "error": str(exc)}


_DECK_TEMP_DIR_RE = re.compile(
    # Temp roots may contain spaces on Windows (C:\\Users\\Jane Doe\\...\\Temp\\vf-console-deck-x).
    r"""(?:(?:[A-Za-z]:[/\\]|(?<![\w/\\])/)(?:(?!vf-console-deck-|vf-deck-)[^'"\n])*?"""
    r"""|[^\s'"()]*?)(?:vf-console-deck-|vf-deck-)[^\s'"()/\\]*[/\\]"""
    r"""(?:(?:deck|tex|pdf|slides|latex)[/\\])?"""
)
_DECK_QUOTED_PATH_RE = re.compile(r"""(['"])(?:[A-Za-z]:)?(?:[^'"/\\]*[/\\])+([^'"/\\]+)\1""")
_DECK_ABS_PATH_RE = re.compile(r"""(?<!\w)(?:[A-Za-z]:)?(?:[/\\][^\s'"():/\\]+)+[/\\]([^\s'"()/\\:]+)""")
_LATEX_ERROR_RE = re.compile(r"^!\s*(.+)$", re.M)


def _plain_deck_text(text: str, work: Path | None = None) -> str:
    """Drop temporary upload folders and absolute paths from importer messages."""
    out = str(text or "")
    if work is not None:
        out = out.replace(str(work), "").replace(work.as_posix(), "")
    out = _DECK_TEMP_DIR_RE.sub("", out)
    out = _DECK_QUOTED_PATH_RE.sub(lambda m: m.group(1) + m.group(2) + m.group(1), out)
    out = _DECK_ABS_PATH_RE.sub(lambda m: m.group(1), out)
    out = re.sub(r"\s{2,}", " ", out)
    out = re.sub(r"\s+([:.,])", r"\1", out)
    return out.strip()


def plain_deck_error(detail: str, suffix: str = "", work: Path | None = None) -> str:
    """Turn an importer failure into one plain sentence a teacher can act on."""
    raw = str(detail or "")
    low = raw.lower()
    kind = {".pdf": "PDF", ".pptx": "PowerPoint", ".tex": "Beamer"}.get(suffix, "deck")
    if "latex compilation failed" in low or "latexmk" in low or "pdflatex" in low:
        errors = [e.strip() for e in _LATEX_ERROR_RE.findall(raw)]
        hint = ""
        if errors:
            hint = " LaTeX said: " + _plain_deck_text(errors[0], work).rstrip(".") + "."
        if ("latexmk" in low or "pdflatex" in low) and ("not found" in low or "no such file" in low) \
            and "exited" not in low and "!" not in raw:
            return (
                "LaTeX is not installed on this computer, so the .tex deck cannot be compiled here. "
                "Compile it elsewhere and import the PDF, or attach slide images."
            )
        return (
            "The Beamer .tex file did not compile." + hint
            + " Fix the LaTeX error (or compile it yourself and import the PDF), then import again."
        )
    if suffix == ".pdf" and (
        "could not render pdf" in low
        or "failed to open" in low
        or "pdf" in low and any(word in low for word in ("cannot", "could not", "invalid", "broken", "corrupt"))
    ):
        return (
            "This PDF could not be opened. It may be damaged or not a real PDF. "
            "Export the slides to PDF again and import that file."
        )
    if suffix == ".pptx" and ("invalid pptx" in low or "archive" in low or "zip" in low or "package" in low):
        return (
            "This PowerPoint file could not be opened. It may be damaged or not a real .pptx. "
            "Open it in PowerPoint, save it again as .pptx, and import that file."
        )
    cleaned = _plain_deck_text(raw, work)
    cleaned = re.sub(r"(?i)\b(pypdfium2|pdfium|pymupdf|pdftoppm|poppler)\b", "the PDF reader", cleaned)
    if not cleaned:
        cleaned = f"The {kind} file could not be imported."
    return cleaned


_ACCESS_LOG_RE = re.compile(r' - "(?:GET|POST|HEAD|PUT|DELETE|OPTIONS|PATCH) "')


def _deck_warnings(text: str) -> list[str]:
    """Importer warnings and validation lines, without console access-log lines."""
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or _ACCESS_LOG_RE.search(line):
            continue
        lines.append(stripped[len("Warning: "):] if stripped.startswith("Warning: ") else stripped)
    return lines


class Handler(BaseHTTPRequestHandler):
    def _send_security_headers(self, *, is_html: bool = False) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if is_html:
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                "media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'",
            )

    def _json(self, code: int, payload: Any) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _bytes(self, code: int, data: bytes, mime: str, *, is_html: bool = False, head_only: bool = False) -> None:
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self._send_security_headers(is_html=is_html)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if not head_only:
            self.wfile.write(data)

    def _check_host(self) -> bool:
        if not _is_allowed_host(self.headers.get("Host")):
            self._json(403, {"ok": False, "error": "Forbidden host."})
            return False
        return True

    def _check_post_csrf(self) -> bool:
        addr = getattr(self.server, "server_address", None)
        server_port = addr[1] if isinstance(addr, tuple) and len(addr) >= 2 and isinstance(addr[1], int) else None
        sec_fetch_site = self.headers.get("Sec-Fetch-Site")
        if sec_fetch_site is not None and sec_fetch_site.strip().lower() not in {"same-origin", "none"}:
            self._json(403, {"ok": False, "error": "Cross-site request blocked."})
            return False
        origin = self.headers.get("Origin")
        referer = self.headers.get("Referer")
        if origin is not None:
            if not _same_origin_url(origin, server_port):
                self._json(403, {"ok": False, "error": "Cross-origin request blocked."})
                return False
        elif referer is not None:
            if not _same_origin_url(referer, server_port):
                self._json(403, {"ok": False, "error": "Cross-origin request blocked."})
                return False
        token = self.headers.get("X-VF-CSRF")
        if token is not None:
            if not hmac.compare_digest(token.strip(), _CSRF_TOKEN):
                self._json(403, {"ok": False, "error": "Invalid CSRF token."})
                return False
        has_browser_context = any(
            self.headers.get(name) is not None
            for name in ("Origin", "Referer", "Sec-Fetch-Site", "Sec-Fetch-Mode")
        )
        if has_browser_context and (token is None or not hmac.compare_digest(token.strip(), _CSRF_TOKEN)):
            self._json(403, {"ok": False, "error": "Missing or invalid CSRF token."})
            return False
        return True

    def _read_json_body(self, raw: bytes) -> dict[str, Any] | None:
        try:
            text = raw.decode("utf-8")
            parsed = json.loads(text or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._json(400, {"ok": False, "error": "Invalid JSON body."})
            return None
        if not isinstance(parsed, dict):
            self._json(400, {"ok": False, "error": "Invalid JSON body."})
            return None
        return parsed

    def _serve_media(self, rel: str, *, head_only: bool = False) -> None:
        if "\x00" in rel:
            self._json(403, {"error": "forbidden"})
            return
        root = out_root().resolve()
        target = (root / rel).resolve()
        if not target.is_relative_to(root):
            self._json(403, {"error": "forbidden"})
            return
        if not target.is_file():
            self._json(404, {"error": "missing"})
            return
        size = target.stat().st_size
        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        range_hdr = self.headers.get("Range")
        if range_hdr:
            status, bounds = _parse_byte_range(range_hdr, size)
            if status == "unsatisfiable":
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self._send_security_headers()
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if status == "ok" and bounds is not None:
                start, end = bounds
                count = end - start + 1
                self.send_response(206)
                self.send_header("Content-Type", mime)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self._send_security_headers()
                self.send_header("Content-Length", str(count))
                self.end_headers()
                if not head_only:
                    try:
                        with target.open("rb") as handle:
                            handle.seek(start)
                            remaining = count
                            while remaining > 0:
                                chunk = handle.read(min(_MEDIA_CHUNK_BYTES, remaining))
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                remaining -= len(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Accept-Ranges", "bytes")
        self._send_security_headers()
        self.send_header("Content-Length", str(size))
        self.end_headers()
        if not head_only:
            try:
                with target.open("rb") as handle:
                    while True:
                        chunk = handle.read(_MEDIA_CHUNK_BYTES)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def do_HEAD(self) -> None:  # noqa: N802
        if not self._check_host():
            return
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/favicon.ico":
            self._bytes(200, FAVICON_SVG, "image/svg+xml", head_only=True)
            return
        if path in {"/", "/index.html"}:
            page = (
                HTML.replace("__OUT_ROOT__", html.escape(str(out_root())))
                .replace("__CSRF_TOKEN__", html.escape(_CSRF_TOKEN, quote=True))
            )
            self._bytes(200, page.encode("utf-8"), "text/html; charset=utf-8", is_html=True, head_only=True)
            return
        if path.startswith("/media/"):
            self._serve_media(path[len("/media/") :], head_only=True)
            return
        self.send_response(404)
        self._send_security_headers()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        if not self._check_host():
            return
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/favicon.ico":
            self._bytes(200, FAVICON_SVG, "image/svg+xml")
            return
        if path in {"/", "/index.html"}:
            page = (
                HTML.replace("__OUT_ROOT__", html.escape(str(out_root())))
                .replace("__CSRF_TOKEN__", html.escape(_CSRF_TOKEN, quote=True))
            )
            self._bytes(200, page.encode("utf-8"), "text/html; charset=utf-8", is_html=True)
            return
        if path == "/api/lessons":
            self._json(200, list_lessons())
            return
        if path == "/api/lesson":
            file = (parse_qs(parsed.query).get("file") or [""])[0]
            try:
                self._json(200, lesson_inspect(file))
            except Exception as exc:  # noqa: BLE001
                self._json(200, {"ok": False, "error": str(exc)})
            return
        if path == "/api/outputs":
            file = (parse_qs(parsed.query).get("file") or [""])[0]
            self._json(200, lesson_outputs(file))
            return
        if path == "/api/lesson/xlsx":
            file = (parse_qs(parsed.query).get("file") or [""])[0]
            yaml_path = resolve_yaml(file)
            if yaml_path is None or yaml_path.parent.name in {"modules", "minicourses"}:
                self._json(404, {"ok": False, "error": "Pick a short, not a module or mini-course."})
                return
            dest = out_root() / "_packs" / f"{yaml_path.stem}.xlsx"
            export_lesson(load_lesson(yaml_path), dest)
            data = dest.read_bytes()
            safe_stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", yaml_path.stem) or "lesson"
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", f'attachment; filename="{safe_stem}.xlsx"')
            self._send_security_headers()
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/api/glyphs":
            file = (parse_qs(parsed.query).get("file") or [""])[0]
            self._json(200, lesson_glyphs(file))
            return
        if path == "/api/themes":
            rows = [{"id": t["id"], "label": t["label"]} for t in list_themes()]
            self._json(200, rows)
            return
        if path == "/api/job":
            with _job_lock:
                self._json(200, dict(_job))
            return
        if path.startswith("/media/"):
            self._serve_media(path[len("/media/") :], head_only=False)
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if not self._check_host():
            return
        if not self._check_post_csrf():
            return
        parsed = urlparse(self.path)
        if parsed.path == "/api/deck-import":
            limit = DECK_IMPORT_MAX_BYTES
        elif parsed.path == "/api/lesson/xlsx-import":
            limit = XLSX_UPLOAD_MAX_BYTES
        elif parsed.path == "/api/upload":
            limit = YAML_UPLOAD_MAX_BYTES
        else:
            limit = JSON_POST_MAX_BYTES
        header_length = self.headers.get("Content-Length")
        if parsed.path == "/api/deck-import" and header_length is None:
            self._json(411, {"ok": False, "error": "Content-Length is required."})
            return
        length = 0
        if header_length is not None:
            try:
                length = int(header_length.strip())
            except ValueError:
                self._json(400, {"ok": False, "error": "Invalid Content-Length."})
                return
            if length < 0:
                self._json(400, {"ok": False, "error": "Invalid Content-Length."})
                return
        if length > limit:
            limit_mb = limit // (1024 * 1024)
            self.close_connection = True
            self._json(413, {"ok": False, "error": f"The upload is too large (limit {limit_mb} MB)."})
            return
        raw = self.rfile.read(length) if length else b""
        if parsed.path == "/api/covers":
            body = self._read_json_body(raw)
            if body is None:
                return
            try:
                wanted = body.get("cells") if isinstance(body.get("cells"), list) else None
                self._json(200, make_covers(body.get("file", ""), wanted))
            except Exception as exc:  # noqa: BLE001
                self._json(200, {"ok": False, "error": str(exc)})
            return
        if parsed.path == "/api/build":
            body = self._read_json_body(raw)
            if body is None:
                return
            detail = str(body.get("file") or ("all lessons" if body.get("all") else ""))
            with _job_lock:
                if _job["status"] == "running":
                    self._json(409, {"error": "a build is already running"})
                    return
                _job.update(
                    status="running",
                    step="Starting",
                    detail=detail,
                    pct=1,
                    log="Starting build…\n",
                    cells=[],
                )
            t = threading.Thread(
                target=run_build,
                args=(
                    body.get("file", ""),
                    bool(body.get("force_tts")),
                    body.get("labels") or "en",
                    bool(body.get("slides_only")),
                    bool(body.get("caption_preview")),
                    body.get("options") or {},
                    bool(body.get("all")),
                    bool(body.get("preflight")),
                ),
                daemon=True,
            )
            try:
                t.start()
            except Exception as exc:  # noqa: BLE001
                with _job_lock:
                    _job.update(status="error", step="Build failed", detail=str(exc), log=str(exc))
                self._json(500, {"ok": False, "error": str(exc)})
                return
            self._json(200, {"ok": True})
            return
        if parsed.path == "/api/bundle":
            body = self._read_json_body(raw)
            if body is None:
                return
            cid = (body.get("course") or "").upper()
            if not cid and body.get("file"):
                stem = Path(body["file"]).stem.upper()
                cid = course_of(stem) or ""
            if cid not in COURSES:
                self._json(400, {"ok": False, "error": "Pick ECON, ACC, GBA, LAE, or GAME."})
                return
            zpath = write_course_zip(cid, out_root())
            sop = write_sop(out_root() / "_packs" / f"SOP-{cid}.html", cid)
            self._json(200, {
                "ok": True,
                "course": cid,
                "zip": f"/media/_packs/{zpath.name}",
                "sop": f"/media/_packs/{sop.name}",
                "bytes": zpath.stat().st_size,
            })
            return
        if parsed.path == "/api/ra-zip":
            body = self._read_json_body(raw)
            if body is None:
                return
            stem = Path(body.get("file") or "").stem
            if not stem:
                self._json(400, {"ok": False, "error": "Pick a short or a module first."})
                return
            zpath, meta = write_ra_zip(stem, out_root())
            self._json(200, {
                "ok": True,
                "id": meta.get("id") or stem,
                "zip": f"/media/_packs/{zpath.name}",
                "bytes": zpath.stat().st_size,
                "missing": meta.get("missing") or [],
                "members": meta.get("members") or [],
            })
            return
        if parsed.path == "/api/lesson/xlsx-import":
            import tempfile

            with _job_lock:
                if _job["status"] == "running":
                    self._json(409, {"ok": False, "error": "a build is already running"})
                    return
            file = (parse_qs(parsed.query).get("file") or [""])[0]
            yaml_path = resolve_yaml(file)
            if yaml_path is None or yaml_path.parent.name in {"modules", "minicourses"}:
                self._json(400, {"ok": False, "error": "Pick a short, not a module or mini-course."})
                return
            if not raw:
                self._json(400, {"ok": False, "error": "No workbook uploaded."})
                return
            with tempfile.TemporaryDirectory(prefix="vf-xlsx-import-") as temp_dir:
                tmp = Path(temp_dir) / f"{yaml_path.stem}.import.xlsx"
                tmp.write_bytes(raw)
                with _yaml_write_lock:
                    result = import_workbook(yaml_path, tmp, _dump_yaml)
            if result.get("ok"):
                invalidate_list_cache()
                invalidate_paint_cache(yaml_path.stem)
            self._json(200, result)
            return
        if parsed.path == "/api/lesson/save":
            body = self._read_json_body(raw)
            if body is None:
                return
            with _job_lock:
                if _job["status"] == "running":
                    self._json(409, {"ok": False, "error": "a build is already running"})
                    return
            with _yaml_write_lock:
                self._json(200, save_light_edits(body.get("file") or "", body))
            return
        if parsed.path == "/api/quiz":
            body = self._read_json_body(raw)
            if body is None:
                return
            self._json(200, export_quiz_now(body.get("file") or ""))
            return
        if parsed.path == "/api/pdf":
            body = self._read_json_body(raw)
            if body is None:
                return
            self._json(200, export_pdf_now(body.get("file") or "", body.get("kind") or ""))
            return
        if parsed.path == "/api/clear":
            body = self._read_json_body(raw)
            if body is None:
                return
            with _job_lock:
                if _job["status"] == "running":
                    self._json(409, {"ok": False, "error": "a build is already running"})
                    return
            self._json(200, clear_lesson_cache(body.get("file") or ""))
            return
        if parsed.path == "/api/deck-import":
            ctype = self.headers.get("Content-Type", "")
            try:
                deck_fields, deck_files = _parse_multipart(ctype, raw)
            except DeckImportRequestError as exc:
                self._json(exc.status, {"ok": False, "error": str(exc)})
                return
            status, payload = deck_import_request(deck_fields, deck_files)
            self._json(status, payload)
            return
        if parsed.path == "/api/upload":
            with _job_lock:
                if _job["status"] == "running":
                    self._json(409, {"ok": False, "error": "a build is already running"})
                    return
            ctype = self.headers.get("Content-Type", "")
            if "multipart/form-data" not in ctype:
                self._json(400, {"ok": False, "error": "expected multipart upload"})
                return
            try:
                name, data = _parse_upload(ctype, raw)
                safe_name = _safe_upload_name(name, {".yaml", ".yml"}, "Lesson YAML")
            except (ValueError, DeckImportRequestError) as exc:
                self._json(400, {"ok": False, "error": str(exc)})
                return
            stem = Path(safe_name).stem
            if not _UPLOAD_STEM_RE.fullmatch(stem) or stem.upper() in _WINDOWS_RESERVED:
                self._json(400, {"ok": False, "error": f"Invalid lesson file name {safe_name!r}."})
                return
            try:
                decoded = data.decode("utf-8")
                parsed_yaml = yaml.safe_load(decoded)
            except (UnicodeDecodeError, yaml.YAMLError) as exc:
                self._json(400, {"ok": False, "error": f"Invalid YAML file: {exc}"})
                return
            if not isinstance(parsed_yaml, dict):
                self._json(400, {"ok": False, "error": "Uploaded YAML must be a valid mapping."})
                return
            from catalog import lesson_dest

            dest = lesson_dest(safe_name)
            if not dest.resolve().is_relative_to(LESSONS.resolve()):
                self._json(400, {"ok": False, "error": "Invalid lesson destination."})
                return
            with _yaml_write_lock:
                _write_bytes_atomic(dest, data)
            invalidate_list_cache()
            invalidate_paint_cache(dest.stem)
            self._json(200, {"ok": True, "file": dest.name})
            return
        self._json(404, {"error": "not found"})

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write(f"{self.address_string()} - {fmt % args}\n")


def _parse_upload(content_type: str, raw: bytes) -> tuple[str, bytes]:
    try:
        _fields, files = _parse_multipart(content_type, raw)
    except DeckImportRequestError as exc:
        raise ValueError(str(exc)) from exc
    for parts in files.values():
        if parts:
            name, data = parts[0]
            return name, data
    raise ValueError("no file part")


def main() -> None:
    parser = argparse.ArgumentParser(description="Local web console for the video factory.")
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Lesson output root. Default: $VF_OUT if set, otherwise <Downloads>/video-factory-out (fallback <repo>/out).",
    )
    args = parser.parse_args()
    if args.out is not None:
        os.environ["VF_OUT"] = str(Path(args.out).expanduser())
    root = out_root()
    LESSONS.mkdir(exist_ok=True)
    root.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}"
    print(f"Video factory console: {url}")
    print(f"Output root: {root}")
    print("Leave this terminal open. Choose a YAML in the browser and click Build.")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    server.serve_forever()


if __name__ == "__main__":
    main()
