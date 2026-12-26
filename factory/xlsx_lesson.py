#!/usr/bin/env python3
"""YAML stays the source. This file is the faculty/RA edit sheet.

Export a lesson to xlsx. Edit speech and on-screen labels. Import merges
those cells back, writes a .bak once, and refuses the write if validate fails.

  python3 factory/xlsx_lesson.py export lessons/STAT/STAT-M01-DE.yaml
  python3 factory/xlsx_lesson.py import lessons/STAT/STAT-DE-01.yaml sheet.xlsx
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_FACTORY = Path(__file__).resolve().parent
sys.path.insert(0, str(_FACTORY))

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from quiz import merge_quiz_rows, quiz_fields, QUIZ_LANGS
from validate import ALLOWED_VISUALS, load_lesson, validate

LANGS = ("en", "zh", "zh_hk")
TRIO_STEMS = (
    "kicker", "title",
    "left", "right",
    "col1", "col2", "col3",
    "step1", "step2", "step3",
    "setup", "result", "q1", "q2",
    "formula", "gloss", "footer", "note", "unit", "values", "labels", "span",
    "name_a", "name_b", "tag", "tag1", "tag2", "tag3",
    "v1", "v2", "v3", "v4", "v5", "v6",
    "l1", "l2", "l3", "l4", "l5", "l6",
    "row1", "row2", "row3",
    "item1", "item2", "item3", "item4",
    "claim", "next",
    "c11", "c12", "c13", "c21", "c22", "c23", "c31", "c32", "c33",
)
SCALAR = ("highlight", "rows", "cols", "chart", "number", "order", "mark", "span", "break", "mean", "q1", "q3", "median", "fences", "power", "values_b", "signed_first", "standardize", "means", "sds", "xs", "ys", "mean_x", "mean_y", "mode", "r", "value", "layout")
SKIP_IMPORT = {"beat_id", "words_en", "chars_zh"}
LABEL_STEMS = {
    "kicker", "title", "formula", "sentence", "body", "stamp", "what", "not",
    "rule", "caption", "source", "image",
    "video", "video_en", "video_zh", "video_zh_hk",
    "clip_start", "clip_end", "clip_fit", "clip_audio",
}
NUMERIC_BEAT_KEYS = {"seconds", "clip_start", "clip_end"}
VISUALS_SHEET = "_visuals"
_TRUE = {"true"}
_FALSE = {"false"}

NAVY = "1B3A4B"
GOLD = "C4A35A"
YELLOW = "FFF4CC"
GREY = "F0EBE3"
WHITE = "FFFFFF"
INK = "1A1A1A"

# Single source of truth: faculty dropdown and import both follow validate.py.
VISUALS = tuple(sorted(ALLOWED_VISUALS))


def _text(value) -> str:
    """Header, id, and flag text. Surrounding space is not significant here."""
    return _exact(value).strip()


def _exact(value) -> str:
    """Cell text with leading and trailing spaces kept."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _blank(value) -> bool:
    """Empty spreadsheet cells stay absent. Space-only text is kept."""
    return _exact(value) == ""


def _lang_stem(key: str) -> str | None:
    for lang in LANGS:
        suffix = f"_{lang}"
        if key.endswith(suffix) and len(key) > len(suffix):
            return key[: -len(suffix)]
    if key.endswith("_zh_cn") and len(key) > 6:
        return key[:-6]
    return None


def _speech_stage(key: str) -> int | None:
    if not key.startswith("s") or "_" not in key:
        return None
    stage, lang = key[1:].split("_", 1)
    if stage.isdigit() and lang in {*LANGS, "zh_cn"}:
        return int(stage)
    return None


def _is_speech(name: str) -> bool:
    return name in {*LANGS, "zh_cn"} or _speech_stage(name) is not None


def _speech_columns(beats: list[dict]) -> list[str]:
    max_stage = 3
    for beat in beats:
        for key in beat:
            stage = _speech_stage(str(key))
            if stage is not None:
                max_stage = max(max_stage, stage)
    cols = list(LANGS)
    for stage in range(1, max_stage + 1):
        cols.extend(f"s{stage}_{lang}" for lang in LANGS)
    return cols


def _append_stem(cols: list[str], stem: str, present: set[str]) -> None:
    has_lang = any(f"{stem}_{lang}" in present for lang in LANGS) or f"{stem}_zh_cn" in present
    if has_lang:
        for lang in LANGS:
            name = f"{stem}_{lang}"
            if name not in cols:
                cols.append(name)
    if stem in present and stem not in cols:
        cols.append(stem)


def _add_unique(cols: list[str], name: str) -> None:
    if name not in cols:
        cols.append(name)


def _beat_columns(beats: list[dict]) -> list[str]:
    present: set[str] = set()
    for beat in beats:
        present.update(str(key) for key in beat.keys())
    cols = ["beat_id", "visual", "seconds"]
    for stem in ("kicker", "title"):
        for lang in LANGS:
            _add_unique(cols, f"{stem}_{lang}")
    for name in _speech_columns(beats):
        _add_unique(cols, name)
    for name in ("words_en", "chars_zh"):
        _add_unique(cols, name)
    for stem in TRIO_STEMS:
        if stem in {"kicker", "title"}:
            continue
        has_lang = any(f"{stem}_{lang}" in present for lang in LANGS) or f"{stem}_zh_cn" in present
        if has_lang:
            for lang in LANGS:
                _add_unique(cols, f"{stem}_{lang}")
        elif stem in present:
            _add_unique(cols, stem)
    for stem in SCALAR:
        if stem in present:
            _add_unique(cols, stem)
    covered = set(cols) | {"id"}
    extra_stems: set[str] = set()
    extra_keys: set[str] = set()
    for key in present:
        if key in covered or _is_speech(key):
            continue
        lang_stem = _lang_stem(key)
        if lang_stem:
            extra_stems.add(lang_stem)
        else:
            extra_keys.add(key)
    for stem in sorted(extra_stems):
        _append_stem(cols, stem, present)
    for key in sorted(extra_keys):
        _add_unique(cols, key)
    return cols


def _sheet_value(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def _cell_value(beat: dict, col: str):
    if col == "beat_id":
        return beat.get("id") or ""
    if col in {"words_en", "chars_zh"}:
        return None
    val = beat.get(col)
    if val is None:
        if col == "zh":
            val = beat.get("zh_cn")
        elif col.endswith("_zh"):
            val = beat.get(f"{col}_cn")
    return _sheet_value(val)


def _style_header(ws, ncols: int) -> None:
    fill = PatternFill("solid", fgColor=NAVY)
    font = Font(name="Arial", bold=True, color="F7F4EE", size=11)
    for col in range(1, ncols + 1):
        cell = ws.cell(1, col)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(ncols)}1"
    ws.sheet_properties.tabColor = NAVY


def _write_readme(wb: Workbook, lesson_id: str) -> None:
    ws = wb.active
    ws.title = "Read me"
    lines = [
        "Faculty edit sheet",
        f"Lesson {lesson_id}. The YAML file remains the source. This workbook is a copy for editing.",
        "Edit yellow cells. Do not rename column headers or the beat_id. Do not add a sheet.",
        "Speech sits in en / zh / zh_hk. If a card reveals in steps, use s1, s2, s3 instead of the single en column.",
        "words_en and chars_zh count as you type. They are not imported.",
        "Empty glossary or quiz sheets are ignored. A filled sheet replaces that block.",
        "Beats missing from the Beats sheet are kept. A new beat_id is appended.",
        "Import writes a .bak once, then refuses the save if the lesson no longer validates.",
    ]
    ws["A1"] = lines[0]
    ws["A1"].font = Font(name="Arial", bold=True, size=16, color=NAVY)
    for i, line in enumerate(lines[1:], start=3):
        ws.cell(i, 1, line).font = Font(name="Arial", size=12, color=INK)
        ws.cell(i, 1).alignment = Alignment(wrap_text=True)
    ws.column_dimensions["A"].width = 110
    ws.sheet_properties.tabColor = GOLD


def _write_lesson(wb: Workbook, lesson: dict) -> None:
    ws = wb.create_sheet("Lesson")
    headers = ["field", "en", "zh", "zh_hk"]
    col: int | str
    for col, name in enumerate(headers, start=1):
        ws.cell(1, col, name)
    def _lesson_zh(stem: str):
        val = lesson.get(f"{stem}_zh")
        return lesson.get(f"{stem}_zh_cn") if val is None else val

    rows = [
        ("title", lesson.get("title_en"), _lesson_zh("title"), lesson.get("title_zh_hk")),
        ("objective", lesson.get("objective_en"), _lesson_zh("objective"), lesson.get("objective_zh_hk")),
        ("course", lesson.get("course_en") or lesson.get("course"), _lesson_zh("course"), lesson.get("course_zh_hk")),
        ("audience", lesson.get("audience_en") or lesson.get("audience"), _lesson_zh("audience"), lesson.get("audience_zh_hk")),
        ("duration_target_s", lesson.get("duration_target_s"), "", ""),
    ]
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(r, c, "" if value is None else value)
            cell.font = Font(name="Arial", size=11, color=INK)
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            cell.number_format = "@"
            if c > 1:
                cell.fill = PatternFill("solid", fgColor=YELLOW)
        ws.row_dimensions[r].height = 36
    _style_header(ws, 4)
    ws.column_dimensions["A"].width = 22
    for col in ("B", "C", "D"):
        ws.column_dimensions[col].width = 56


def _write_visuals(wb: Workbook) -> None:
    ws = wb.create_sheet(VISUALS_SHEET)
    for index, name in enumerate(VISUALS, start=1):
        ws.cell(index, 1, name)
    ws.sheet_state = "hidden"


def _write_beats(wb: Workbook, lesson: dict, visual_formula: str) -> None:
    ws = wb.create_sheet("Beats")
    beats = lesson.get("beats") or []
    cols = _beat_columns(beats)
    for c, name in enumerate(cols, start=1):
        ws.cell(1, c, name)
    speech_en = [name for name in cols if name == "en" or (_speech_stage(name) is not None and name.endswith("_en"))]
    speech_zh = [name for name in cols if name == "zh" or (_speech_stage(name) is not None and name.endswith("_zh"))]
    speech_at: dict[str, int] = {name: cols.index(name) + 1 for name in speech_en + speech_zh if name in cols}
    for r, beat in enumerate(beats, start=2):
        for c, name in enumerate(cols, start=1):
            if name == "words_en":
                bits = []
                for src_name in speech_en:
                    src = speech_at.get(src_name)
                    if src:
                        ref = f"{get_column_letter(src)}{r}"
                        bits.append(f'IF({ref}="",0,LEN(TRIM({ref}))-LEN(SUBSTITUTE(TRIM({ref})," ",""))+1)')
                cell = ws.cell(r, c, "=" + "+".join(bits) if bits else "")
            elif name == "chars_zh":
                bits = []
                for src_name in speech_zh:
                    src = speech_at.get(src_name)
                    if src:
                        ref = f"{get_column_letter(src)}{r}"
                        bits.append(f'IF({ref}="",0,LEN({ref}))')
                cell = ws.cell(r, c, "=" + "+".join(bits) if bits else "")
            else:
                cell = ws.cell(r, c, _cell_value(beat, name))
                cell.number_format = "@"
            cell.font = Font(name="Arial", size=11, color=INK)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if name == "beat_id":
                cell.fill = PatternFill("solid", fgColor=GREY)
            elif (
                _is_speech(name)
                or name.endswith(("_en", "_zh", "_zh_hk", "_zh_cn"))
                or name in LABEL_STEMS
            ):
                cell.fill = PatternFill("solid", fgColor=YELLOW)
        ws.row_dimensions[r].height = 48
    _style_header(ws, len(cols))
    widths = {"beat_id": 16, "visual": 18, "seconds": 12, "words_en": 12, "chars_zh": 12}
    for c, name in enumerate(cols, start=1):
        ws.column_dimensions[get_column_letter(c)].width = widths.get(
            name, 28 if _is_speech(name) or name.endswith("_en") else 18
        )
    if beats:
        dv = DataValidation(type="list", formula1=visual_formula, allow_blank=False)
        dv.error = "Pick a card type the factory knows."
        dv.errorTitle = "Visual"
        ws.add_data_validation(dv)
        dv.add(f"B2:B{len(beats)+1}")


GLOSSARY_CORE = ("en", "zh", "zh_hk", "lock")


def _glossary_headers(rows: list) -> list[str]:
    extra: set[str] = set()
    for row in rows:
        if isinstance(row, dict):
            extra.update(str(key) for key in row if str(key) not in GLOSSARY_CORE)
    return [*GLOSSARY_CORE, *sorted(extra)]


def _write_glossary(wb: Workbook, lesson: dict) -> None:
    ws = wb.create_sheet("Glossary")
    rows = [row for row in (lesson.get("glossary") or []) if isinstance(row, dict)]
    headers = _glossary_headers(rows)
    for c, name in enumerate(headers, start=1):
        ws.cell(1, c, name)
    for r, row in enumerate(rows, start=2):
        values: list[object] = []
        for name in headers:
            if name == "lock":
                values.append("yes" if row.get("lock") else "")
            else:
                raw = row.get(name)
                values.append("" if raw is None else raw)
        for c, value in enumerate(values, start=1):
            cell = ws.cell(r, c, _sheet_value(value))
            cell.font = Font(name="Arial", size=11)
            cell.fill = PatternFill("solid", fgColor=YELLOW)
            cell.number_format = "@"
    _style_header(ws, len(headers))
    widths = {"en": 28, "zh": 28, "zh_hk": 28, "lock": 12}
    for c, name in enumerate(headers, start=1):
        ws.column_dimensions[get_column_letter(c)].width = widths.get(name, 28)


def _write_quiz(wb: Workbook, lesson: dict) -> None:
    ws = wb.create_sheet("Quiz")
    headers = ["id", "type", "en", "zh", "zh_hk", "answer_en", "answer_zh", "answer_zh_hk", "original_id"]
    for c, name in enumerate(headers, start=1):
        ws.cell(1, c, name)
    for r, row in enumerate(lesson.get("quiz") or [], start=2):
        fields = quiz_fields(row)
        values = [row.get("id") or f"Q{r - 1}", fields["type"]]
        values.extend(fields[f"{stem}_{lang}"] for stem in ("prompt", "answer") for lang in QUIZ_LANGS)
        values.append(values[0])
        for c, value in enumerate(values, start=1):
            cell = ws.cell(r, c, "" if value is None else value)
            cell.font = Font(name="Arial", size=11)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.fill = PatternFill("solid", fgColor=YELLOW)
            cell.number_format = "@"
        ws.row_dimensions[r].height = 48
    _style_header(ws, len(headers))
    ws.column_dimensions["I"].hidden = True
    for c, width in enumerate([12, 16, 42, 42, 42, 42, 42, 42], start=1):
        ws.column_dimensions[get_column_letter(c)].width = width


def export_lesson(lesson: dict, dest: Path) -> Path:
    wb = Workbook()
    try:
        _write_readme(wb, str(lesson.get("id") or "lesson"))
        _write_lesson(wb, lesson)
        visual_formula = f"={VISUALS_SHEET}!$A$1:$A${len(VISUALS)}"
        _write_beats(wb, lesson, visual_formula)
        _write_glossary(wb, lesson)
        _write_quiz(wb, lesson)
        _write_visuals(wb)
        dest.parent.mkdir(parents=True, exist_ok=True)
        wb.save(dest)
        return dest
    finally:
        wb.close()


def _rows(ws) -> list[dict]:
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    header = [_text(c) for c in rows[0]]
    out = []
    for raw in rows[1:]:
        if all(_blank(c) for c in raw):
            continue
        out.append({header[i]: raw[i] for i in range(min(len(header), len(raw))) if header[i]})
    return out


def _parse_bool(value, text: str) -> bool | None:
    if isinstance(value, bool):
        return value
    lowered = text.lower()
    if lowered in _TRUE:
        return True
    if lowered in _FALSE:
        return False
    return None


def _parse_json(text: str):
    if not text or text[0] not in "{[":
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, (dict, list)):
        return parsed
    return None


def _restore_number(text: str, original):
    try:
        number = float(text)
    except ValueError:
        return text
    if isinstance(original, int) and not isinstance(original, bool) and number.is_integer():
        return int(number)
    if isinstance(original, float):
        return number
    if number.is_integer():
        return int(number)
    return number


def _put(beat: dict, key: str, value) -> None:
    if key == "zh" and "zh_cn" in beat and "zh" not in beat:
        key = "zh_cn"
    elif key.endswith("_zh") and f"{key}_cn" in beat and key not in beat:
        key = f"{key}_cn"
    exact = _exact(value)
    if exact == "":
        beat.pop(key, None)
        return
    text = exact.strip()
    original = beat.get(key)
    if key in NUMERIC_BEAT_KEYS:
        # Keep integer YAML numbers as ints. json.dumps(44) and json.dumps(44.0)
        # differ, so a no-op Excel import must not rewrite 44 as 44.0 and bust
        # the slide stamp. clip_start / clip_end follow the same rule.
        if original is None:
            try:
                number = float(text)
            except ValueError:
                beat[key] = exact
                return
            beat[key] = int(number) if number.is_integer() else number
        else:
            beat[key] = _restore_number(text, original)
        return
    parsed_json = _parse_json(text)
    if parsed_json is not None and (
        isinstance(original, (dict, list)) or original is None or key in {"cues", "bonds", "items"}
    ):
        beat[key] = parsed_json
        return
    parsed_bool = _parse_bool(value, text)
    if isinstance(original, bool) or isinstance(value, bool):
        beat[key] = parsed_bool if parsed_bool is not None else exact
        return
    if key in {"rows", "cols"}:
        if parsed_bool is not None and text.lower() in _TRUE | _FALSE:
            beat[key] = parsed_bool
            return
        beat[key] = int(float(text))
        return
    if isinstance(original, (int, float)) and not isinstance(original, bool):
        beat[key] = _restore_number(text, original)
        return
    if original is None and parsed_bool is not None and not _is_speech(key) and _lang_stem(key) is None:
        beat[key] = parsed_bool
        return
    beat[key] = exact


def _glossary_original(existing: list, index: int, term: str) -> dict:
    if 0 <= index < len(existing) and isinstance(existing[index], dict):
        if _exact(existing[index].get("en")) == term:
            return existing[index]
    for row in existing:
        if isinstance(row, dict) and _exact(row.get("en")) == term:
            return row
    return {}


def _restore_glossary_value(value, original):
    if isinstance(original, bool) or isinstance(value, bool):
        parsed = _parse_bool(value, _text(value))
        return parsed if parsed is not None else _exact(value)
    if isinstance(original, (dict, list)):
        parsed = _parse_json(_text(value))
        if parsed is not None:
            return parsed
    if isinstance(original, (int, float)) and not isinstance(original, bool):
        return _restore_number(_text(value), original)
    return _exact(value)


def _merge_glossary(existing: list, rows: list[dict]) -> list[dict]:
    merged = []
    kept = [row for row in existing if isinstance(row, dict)]
    for index, row in enumerate(rows):
        term = _exact(row.get("en"))
        if term == "":
            continue
        original = _glossary_original(kept, index, term)
        item = {
            "en": term,
            "zh": _exact(row.get("zh")),
            "zh_hk": _exact(row.get("zh_hk")),
            "lock": _text(row.get("lock")).lower() in {"1", "yes", "true", "y", "lock"},
        }
        extra_cols = [key for key in row if key not in GLOSSARY_CORE]
        if extra_cols:
            for key in extra_cols:
                value = row.get(key)
                if _blank(value):
                    continue
                item[key] = _restore_glossary_value(value, original.get(key))
        else:
            for key, value in original.items():
                if key not in GLOSSARY_CORE:
                    item[key] = value
        merged.append(item)
    return merged


def merge_lesson(lesson: dict, book: Path) -> tuple[dict, list[str]]:
    wb = load_workbook(book, data_only=False)
    try:
        notes: list[str] = []
        if "Lesson" in wb.sheetnames:
            for row in _rows(wb["Lesson"]):
                field = _text(row.get("field"))
                if field == "duration_target_s" and _text(row.get("en")):
                    lesson["duration_target_s"] = int(float(row["en"]))
                elif field in {"title", "objective", "course", "audience"}:
                    for lang, suffix in (("en", "_en"), ("zh", "_zh"), ("zh_hk", "_zh_hk")):
                        if lang in row:
                            _put(lesson, f"{field}{suffix}", row.get(lang))
        if "Beats" in wb.sheetnames:
            by_id = {str(b.get("id")): b for b in lesson.get("beats") or []}
            order = [str(b.get("id")) for b in lesson.get("beats") or []]
            seen = []
            for row in _rows(wb["Beats"]):
                bid = _text(row.get("beat_id"))
                if not bid:
                    notes.append("Skipped a Beats row with no beat_id.")
                    continue
                beat = by_id.get(bid)
                if beat is None:
                    beat = {"id": bid, "visual": _text(row.get("visual")) or "title_card"}
                    by_id[bid] = beat
                    order.append(bid)
                    notes.append(f"Appended beat {bid}.")
                seen.append(bid)
                for key, value in row.items():
                    if key in SKIP_IMPORT or key == "beat_id" or not key:
                        continue
                    _put(beat, key, value)
                beat["id"] = bid
            lesson["beats"] = [by_id[i] for i in order if i in by_id]
            missing = [i for i in order if i not in seen and i in {str(b.get("id")) for b in lesson["beats"]}]
            if missing:
                notes.append("Kept beats not on the sheet: " + ", ".join(missing))
        if "Glossary" in wb.sheetnames:
            rows = _rows(wb["Glossary"])
            if rows:
                lesson["glossary"] = _merge_glossary(lesson.get("glossary") or [], rows)
        if "Quiz" in wb.sheetnames:
            rows = _rows(wb["Quiz"])
            if rows:
                quiz_rows = []
                existing = lesson.get("quiz") or []
                original_ids = {str(item.get("id") or f"Q{i}")
                                for i, item in enumerate(existing, 1) if isinstance(item, dict)}
                for i, row in enumerate(rows, 1):
                    qid = _text(row.get("id")) or f"Q{i}"
                    original_id = _text(row.get("original_id")) or qid
                    if original_id not in original_ids and not any(_exact(row.get(lang)) for lang in QUIZ_LANGS):
                        continue
                    # Older workbooks left multiple-choice prompt/answer cells blank.
                    legacy_mc = _text(row.get("type")) == "multiple_choice"
                    quiz_rows.append({
                        "id": qid,
                        "original_id": original_id,
                        "type": _text(row.get("type")),
                        **{f"{stem}_{lang}": _exact(row[key])
                           for stem in ("prompt", "answer") for lang in QUIZ_LANGS
                           if (key := lang if stem == "prompt" else f"answer_{lang}") in row
                           and (_exact(row[key]) or not legacy_mc)},
                    })
                lesson["quiz"] = merge_quiz_rows(existing, quiz_rows)
        return lesson, notes
    finally:
        wb.close()


def import_workbook(yaml_path: Path, book: Path, dump) -> dict:
    lesson = load_lesson(yaml_path)
    merged, notes = merge_lesson(lesson, book)
    errors = validate(merged, glyphs=False, source=yaml_path)
    if errors:
        return {"ok": False, "error": "Import refused. The sheet no longer validates.", "errors": errors, "notes": notes}
    bak = yaml_path.with_suffix(yaml_path.suffix + ".bak")
    if not bak.exists():
        bak.write_text(yaml_path.read_text(encoding="utf-8"), encoding="utf-8")
    yaml_path.write_text(dump(merged), encoding="utf-8")
    return {"ok": True, "file": yaml_path.name, "backup": bak.name, "notes": notes}


def main() -> int:
    if len(sys.argv) < 3 or sys.argv[1] not in {"export", "import"}:
        print("Usage: xlsx_lesson.py export LESSON.yaml [out.xlsx]", file=sys.stderr)
        print("       xlsx_lesson.py import LESSON.yaml sheet.xlsx", file=sys.stderr)
        return 2
    src = Path(sys.argv[2])
    if sys.argv[1] == "export":
        lesson = load_lesson(src)
        dest = Path(sys.argv[3]) if len(sys.argv) > 3 else src.with_suffix(".xlsx")
        export_lesson(lesson, dest)
        print(dest)
        return 0
    if len(sys.argv) < 4:
        print("import needs the xlsx path", file=sys.stderr)
        return 2
    from app import _dump_yaml
    result = import_workbook(src, Path(sys.argv[3]), _dump_yaml)
    print(result)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
