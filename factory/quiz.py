#!/usr/bin/env python3
"""Export a 100-point quiz from lesson.quiz and takeaway q1/q2 fields."""

from __future__ import annotations

import csv
import html
import io
import json
import os
import re
import tempfile
from pathlib import Path

from catalog import lesson_path
from validate import load_lesson

ROOT = Path(__file__).resolve().parents[1]


def _pick(obj: dict, stem: str, lang: str) -> str:
    keys: tuple[str, ...]
    if lang == "zh":
        keys = (f"{stem}_zh", f"{stem}_zh_cn", stem)
    elif lang == "zh_hk":
        keys = (f"{stem}_zh_hk", f"{stem}_zh", stem)
    else:
        keys = (f"{stem}_en", stem)
    for key in keys:
        val = obj.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


QUIZ_LANGS = ("en", "zh", "zh_hk")
_UNSAFE_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
CSV_FIELDS = [
    "item",
    "source",
    "type",
    "points",
    "prompt_en",
    "prompt_zh",
    "prompt_zh_hk",
    "answer_en",
    "answer_zh",
    "answer_zh_hk",
    *(f"options_{lang}" for lang in QUIZ_LANGS),
    "answer",
    *(f"explanation_{lang}" for lang in QUIZ_LANGS),
]


def _prompt_keys(lang: str) -> tuple[str, ...]:
    aliases = ("zh", "zh_cn") if lang == "zh" else (lang,)
    return tuple(key for code in aliases for key in (f"question_{code}", code, f"prompt_{code}"))


def quiz_fields(raw: dict) -> dict:
    """Read the current quiz format and legacy short-answer field names."""
    fields = {"type": raw.get("type") or "comprehension", "answer": raw.get("answer") or ""}
    for lang in QUIZ_LANGS:
        fields[f"prompt_{lang}"] = next((raw[key] for key in _prompt_keys(lang) if raw.get(key)), "")
        for stem, default in (("answer", ""), ("explanation", ""), ("options", [])):
            value = raw.get(f"{stem}_{lang}")
            if value is None and lang == "zh":
                value = raw.get(f"{stem}_zh_cn")
            fields[f"{stem}_{lang}"] = default if value is None else value
    return fields


def merge_quiz_rows(existing: list[dict], rows: list[dict]) -> list[dict]:
    """Apply only editable fields. Retain choices, keys, explanations and extensions."""
    by_id = {str(item.get("id") or f"Q{i}"): item
             for i, item in enumerate(existing, 1) if isinstance(item, dict)}
    result = []
    for row in rows:
        qid = row["id"]
        original = by_id.get(row.get("original_id") or qid, {})
        item = dict(original)
        if not original or str(original.get("id") or row.get("original_id") or qid) != qid:
            item["id"] = qid
        fields = quiz_fields(original)
        if row.get("type") and row["type"] != fields["type"]:
            item["type"] = row["type"]
        elif not original:
            item["type"] = fields["type"]
        for lang in QUIZ_LANGS:
            for stem in ("prompt", "answer"):
                field = f"{stem}_{lang}"
                if field not in row or row[field] == fields[field]:
                    continue
                if stem == "prompt":
                    keys = _prompt_keys(lang)
                    key = next((key for key in keys if original.get(key)),
                               f"question_{lang}" if fields["type"] == "multiple_choice" else lang)
                    if not row[field]:
                        for alias in keys:
                            item.pop(alias, None)
                        continue
                else:
                    key = ("answer_zh_cn" if lang == "zh" and f"answer_{lang}" not in original
                           and "answer_zh_cn" in original else field)
                item[key] = row[field]
        for stem in ("options", "explanation"):
            for lang in QUIZ_LANGS:
                key = f"{stem}_{lang}"
                if key in row:
                    item[key] = row[key]
        if "correct" in row:
            item["answer"] = row["correct"]
        result.append(item)
    return result


def _norm(text: str) -> str:
    return " ".join((text or "").lower().split())


def _as_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return str(value)


def html_text(value: object) -> str:
    """Escape quiz text for HTML bodies and titles, including quotes."""
    return html.escape(_as_text(value), quote=True)


def safe_quiz_stem(lesson_id: object) -> str:
    """Return a Windows-safe filename stem. Existing corpus ids stay unchanged."""
    stem = _UNSAFE_FILENAME.sub("_", _as_text(lesson_id) or "lesson").strip(" .")
    return stem or "lesson"


def _temp_prefix(name: str) -> str:
    return f".{safe_quiz_stem(name)}."


def collect_items(lesson: dict, source_id: str | None = None) -> list[dict]:
    items: list[dict] = []
    seen: set[str] = set()
    src = source_id or lesson.get("id") or ""
    for raw in lesson.get("quiz") or []:
        if not isinstance(raw, dict):
            continue
        qid = str(raw.get("id") or f"Q{len(items)+1}")
        row = {"id": qid, "source": src, **quiz_fields(raw)}
        key = _norm(row["prompt_en"] or row["prompt_zh"])
        if key and key not in seen:
            seen.add(key)
            items.append(row)
    for beat in lesson.get("beats") or []:
        if not (beat.get("q1_en") or beat.get("q1_zh") or beat.get("q2_en")):
            continue
        for stem, kind in (("q1", "check"), ("q2", "transfer")):
            prompt_en = _pick(beat, stem, "en")
            if not prompt_en and not _pick(beat, stem, "zh"):
                continue
            key = _norm(prompt_en or _pick(beat, stem, "zh"))
            if key in seen:
                continue
            seen.add(key)
            items.append(
                {
                    "id": f"{beat.get('id') or 'takeaway'}-{stem}",
                    "source": src,
                    "type": kind,
                    "prompt_en": prompt_en,
                    "prompt_zh": _pick(beat, stem, "zh"),
                    "prompt_zh_hk": _pick(beat, stem, "zh_hk"),
                    "answer_en": "",
                    "answer_zh": "",
                    "answer_zh_hk": "",
                }
            )
    return items


def assign_points(items: list[dict], total: int = 100) -> list[dict]:
    n = max(1, len(items))
    base, rem = divmod(total, n)
    out = []
    for i, item in enumerate(items):
        row = dict(item)
        row["points"] = base + (1 if i >= n - rem else 0)
        out.append(row)
    return out


def collect_module(member_ids: list[str]) -> list[dict]:
    items: list[dict] = []
    for lid in member_ids:
        path = lesson_path(lid)
        if path is None:
            continue
        lesson = load_lesson(path)
        items.extend(collect_items(lesson, lid))
    return items


def _choice_letter(option: object) -> str:
    text = _as_text(option).strip()
    if not text:
        return ""
    first = text[0].upper()
    if first.isalpha() and (len(text) == 1 or text[1] in {":", ".", ")", " ", "、", "．"}):
        return first
    return ""


def _option_list(item: dict, lang: str) -> list:
    raw = item.get(f"options_{lang}")
    if raw is None and lang == "zh":
        raw = item.get("options_zh_cn")
    if isinstance(raw, list):
        return raw
    return []


def validate_quiz_items(items: list[dict]) -> list[str]:
    """Check choice/answer consistency. Existing valid lesson quizzes return []."""
    issues: list[str] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            issues.append(f"item {index} is not a mapping")
            continue
        qid = _as_text(item.get("id") or index)
        qtype = _as_text(item.get("type") or "comprehension").strip() or "comprehension"
        options_by_lang = {lang: _option_list(item, lang) for lang in QUIZ_LANGS}
        present = {lang: opts for lang, opts in options_by_lang.items() if opts}
        if qtype != "multiple_choice" and not present:
            continue
        lengths = {len(opts) for opts in present.values()}
        if len(lengths) > 1:
            issues.append(f"{qid} option lists have different lengths across languages")
        answer = _as_text(item.get("answer")).strip()
        if qtype == "multiple_choice" and not answer:
            issues.append(f"{qid} multiple_choice is missing an answer key")
            continue
        if not answer or not present:
            continue
        matched = False
        answer_letter = answer.upper() if len(answer) == 1 and answer.isalpha() else ""
        for opts in present.values():
            texts = [_as_text(opt).strip() for opt in opts]
            letters = [_choice_letter(opt) for opt in opts]
            if answer in texts or (answer_letter and answer_letter in letters):
                matched = True
                break
            if answer.isdigit():
                idx = int(answer)
                if 1 <= idx <= len(opts) or 0 <= idx < len(opts):
                    matched = True
                    break
        if not matched:
            issues.append(f"{qid} answer {answer!r} does not match any listed choice")
    return issues


def validate_lesson_quiz(lesson: dict) -> list[str]:
    """Validate collected quiz rows for one lesson mapping."""
    return validate_quiz_items(collect_items(lesson))


def _atomic_replace(tmp: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    os.replace(tmp, dest)
    return dest


def atomic_write_bytes(dest: Path, data: bytes) -> Path:
    """Write bytes to a sibling temp file, then replace dest."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=_temp_prefix(dest.name), suffix=".tmp", dir=str(dest.parent))
    tmp = Path(tmp_name)
    owned = True
    try:
        with os.fdopen(fd, "wb") as handle:
            owned = False
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        return _atomic_replace(tmp, dest)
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


def atomic_write_text(dest: Path, text: str, encoding: str = "utf-8", newline: str | None = None) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=_temp_prefix(dest.name), suffix=".tmp", dir=str(dest.parent))
    tmp = Path(tmp_name)
    owned = True
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline=newline) as handle:
            owned = False
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        return _atomic_replace(tmp, dest)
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


def _csv_cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return _as_text(value)


def quiz_csv_rows(lesson_id: str, items: list[dict]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for i, item in enumerate(items, start=1):
        row = {
            "item": str(i),
            "source": _csv_cell(item.get("source") or lesson_id),
            "type": _csv_cell(item.get("type") or ""),
            "points": _csv_cell(item.get("points") or 0),
            "prompt_en": _csv_cell(item.get("prompt_en") or ""),
            "prompt_zh": _csv_cell(item.get("prompt_zh") or ""),
            "prompt_zh_hk": _csv_cell(item.get("prompt_zh_hk") or ""),
            "answer_en": _csv_cell(item.get("answer_en") or ""),
            "answer_zh": _csv_cell(item.get("answer_zh") or ""),
            "answer_zh_hk": _csv_cell(item.get("answer_zh_hk") or ""),
            "answer": _csv_cell(item.get("answer") or ""),
        }
        for lang in QUIZ_LANGS:
            options = item.get(f"options_{lang}")
            row[f"options_{lang}"] = (
                json.dumps(options, ensure_ascii=False) if options else ""
            )
            row[f"explanation_{lang}"] = _csv_cell(item.get(f"explanation_{lang}") or "")
        rows.append(row)
    return rows


def render_quiz_csv(lesson_id: str, items: list[dict]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=CSV_FIELDS,
        extrasaction="ignore",
        restval="",
        quoting=csv.QUOTE_MINIMAL,
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(quiz_csv_rows(lesson_id, items))
    return buf.getvalue()


def write_quiz_files(
    out_dir: Path,
    lesson_id: str,
    title: dict,
    items: list[dict],
) -> list[Path]:
    items = assign_points(items)
    quiz_dir = out_dir / "quiz"
    quiz_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    stem = safe_quiz_stem(lesson_id)
    csv_path = quiz_dir / f"{stem}_quiz.csv"
    atomic_write_text(csv_path, render_quiz_csv(lesson_id, items), encoding="utf-8-sig", newline="")
    written.append(csv_path)
    student = quiz_dir / f"{stem}_quiz.html"
    key = quiz_dir / f"{stem}_quiz_key.html"
    atomic_write_text(student, render_quiz_html(lesson_id, title, items, answers=False), encoding="utf-8")
    atomic_write_text(key, render_quiz_html(lesson_id, title, items, answers=True), encoding="utf-8")
    written.extend([student, key])
    print(f"quiz: {len(items)} items, {sum(i.get('points') or 0 for i in items)} points -> {quiz_dir}")
    return written


def export_lesson_quiz(lesson: dict, out_dir: Path) -> list[Path]:
    title = {
        "en": lesson.get("title_en") or lesson.get("id") or "",
        "zh": lesson.get("title_zh") or "",
        "zh_hk": lesson.get("title_zh_hk") or "",
    }
    return write_quiz_files(out_dir, lesson.get("id") or "lesson", title, collect_items(lesson))


def export_module_quiz(mod: dict, out_dir: Path) -> list[Path]:
    title = {
        "en": mod.get("title_en") or mod.get("id") or "",
        "zh": mod.get("title_zh") or "",
        "zh_hk": mod.get("title_zh_hk") or "",
    }
    items = collect_module(list(mod.get("lessons") or []))
    return write_quiz_files(out_dir, mod.get("id") or "module", title, items)


def render_quiz_html(lesson_id: str, title: dict, items: list[dict], answers: bool = False) -> str:
    """Render a student sheet or answer key. All lesson text is HTML-escaped."""
    return _html_page(lesson_id, title, items, answers)


def _html_page(lesson_id: str, title: dict, items: list[dict], answers: bool) -> str:
    heading = html_text(title.get("en") or lesson_id)
    sub = " · ".join(html_text(t) for t in (title.get("zh"), title.get("zh_hk")) if t)
    total = sum(int(i.get("points") or 0) for i in items)
    kind = "Answer key" if answers else "Student sheet"
    blocks = []
    for i, item in enumerate(items, start=1):
        pts = int(item.get("points") or 0)
        prompts = []
        for lang, label in (("en", "EN"), ("zh", "简"), ("zh_hk", "繁")):
            text = item.get(f"prompt_{lang}") or ""
            if text:
                prompts.append(f'<p class="q"><span class="lang">{label}</span> {html_text(text)}</p>')
            options = item.get(f"options_{lang}") or []
            if options:
                if not isinstance(options, list):
                    options = [options]
                choices = "".join(f"<li>{html_text(option)}</li>" for option in options)
                prompts.append(f'<ul class="options">{choices}</ul>')
        ans = ""
        if answers:
            lines = []
            if item.get("answer"):
                lines.append(f'<p class="a"><strong>{html_text(item["answer"])}</strong></p>')
            for lang, label in (("en", "EN"), ("zh", "简"), ("zh_hk", "繁")):
                text = item.get(f"answer_{lang}") or ""
                text = text or item.get(f"explanation_{lang}") or ""
                if text:
                    lines.append(f'<p class="a"><span class="lang">{label}</span> {html_text(text)}</p>')
            if not lines:
                lines.append('<p class="a muted">No keyed answer — mark from the spoken takeaway.</p>')
            ans = '<div class="key">' + "".join(lines) + "</div>"
        elif not any(item.get(f"options_{lang}") for lang in QUIZ_LANGS):
            ans = '<div class="lines"><i></i><i></i><i></i></div>'
        blocks.append(
            f'<article class="item"><header><strong>{i}.</strong> '
            f'<span class="type">{html_text(item.get("type") or "")}</span> '
            f'<span class="pts">{pts} / {total}</span></header>'
            + "".join(prompts)
            + ans
            + "</article>"
        )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{heading} — {kind}</title>
<style>
  body {{ margin:0; font:16px/1.45 "Segoe UI", "Noto Sans", sans-serif; color:#1b2430; background:#f4efe6; }}
  main {{ max-width:820px; margin:24px auto 48px; background:#fff; padding:28px 32px; border-radius:14px; box-shadow:0 8px 24px rgba(12,28,48,.08); }}
  h1 {{ margin:0 0 4px; font-size:22px; color:#0b1f3a; }}
  .sub {{ color:#5c6672; margin:0 0 8px; }}
  .meta {{ font-size:13px; color:#7a8492; margin:0 0 20px; }}
  .item {{ border-top:1px solid #e6e0d4; padding:16px 0; }}
  .item header {{ display:flex; gap:10px; align-items:baseline; margin-bottom:8px; }}
  .type {{ font-size:11px; letter-spacing:.04em; text-transform:uppercase; color:#8a7340; }}
  .pts {{ margin-left:auto; font-size:13px; color:#0b1f3a; font-weight:650; }}
  .q {{ margin:4px 0; }}
  .a {{ margin:4px 0; color:#1d4a32; }}
  .lang {{ display:inline-block; min-width:2em; font-size:11px; color:#7a8492; font-weight:650; }}
  .lines i {{ display:block; height:28px; border-bottom:1px solid #d7d0c4; margin:6px 0 0; }}
  .muted {{ color:#7a8492; }}
  @media print {{ body {{ background:#fff; }} main {{ box-shadow:none; margin:0; padding:0; }} }}
</style>
</head>
<body>
<main>
  <h1>{heading}</h1>
  <p class="sub">{sub}</p>
  <p class="meta">{html_text(lesson_id)} · {kind} · {len(items)} items · {total} points</p>
  {"".join(blocks)}
</main>
</body>
</html>
"""
