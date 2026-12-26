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
    from cache import atomic_write_bytes
    from paths import replace_file

    atomic_write_bytes(dest, data, replace_fn=replace_file)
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

_CONSOLE_UI_PATH = Path(__file__).resolve().parent / "console_ui.html"
HTML = _CONSOLE_UI_PATH.read_text(encoding="utf-8")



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

            from utf8io import load_yaml_file

            lesson = load_yaml_file(yaml_path, encoding="utf-8") or {}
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
                from utf8io import load_yaml_text

                decoded = data.decode("utf-8")
                parsed_yaml = load_yaml_text(decoded)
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
