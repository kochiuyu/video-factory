#!/usr/bin/env python3
"""YouTube title and description sidecars for each cell.

The lesson ``title_*`` fields stay the short cover title. This module appends
the language tag, picks the description for the speech language, and writes
one paste file next to the cell MP4. It does not call the YouTube API.

Series numbering: ids like ``STAT-M01-T09-CV`` get a ``STAT 1.09 · `` title
prefix and a ``Series: …`` first description line, plus previous / next /
playlist links when known (lesson ``youtube.series`` or ``series_links.json``).
``VF_LEGACY_YT_SERIES=1`` turns this off.

YouTube Studio rejects ASCII ``<`` and ``>`` in the title and the description.
``normalize_description`` and ``sidecar_text`` replace them with fullwidth
``＜`` and ``＞`` so the paste file can be saved. Lesson YAML is left as written.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from langs import is_tri, language_label, parse_cell, slide_folder
from series_links import atomic_write_text, series_links_issues, youtube_url_kind

TITLE_GUIDE = 100
# Exclusive ceiling. len(description) >= DESCRIPTION_MAX is an error:
# the body must be strictly less than 2500 so mixed-language uploads
# keep headroom. Counted after normalize_description (newline normalize,
# trim, and ASCII angle-bracket replacement). The replacement does not
# change the count.
DESCRIPTION_MAX = 2500
# YouTube Studio hard limit for a description.
YOUTUBE_DESCRIPTION_MAX = 5000
DESCRIPTION_KEYS = ("description_en", "description_zh", "description_zh_hk")
# Built description (series header + links + body) above this is a warning.
DESCRIPTION_WARN = 2300
SERIES_FILE_NAMES = ("series_links.json", "series_links.yaml", "series_links.yml")
PORTRAIT_FORMATS = frozenset({"9:16", "portrait"})
_CHAPTER_LINE = re.compile(
    r"^\s*(?:(?P<hours>\d{1,2}):)?(?P<minutes>\d{1,3}):(?P<seconds>\d{2})(?:\s+(?P<title>.*))?$"
)
_SHORTS_TAG = re.compile(r"#shorts\b", re.IGNORECASE)

# ---------------------------------------------------------------------------
# Series numbering (title prefix, description header, prev/next links).
# VF_LEGACY_YT_SERIES=1 turns all of it off and restores the old output.
# ---------------------------------------------------------------------------
_SERIES_ID = re.compile(r"^([A-Za-z]+)-M(\d{1,3})-T(\d{1,3})(?:-|$)")


def legacy_series() -> bool:
    return os.environ.get("VF_LEGACY_YT_SERIES", "").strip().lower() not in {"", "0", "false", "no"}


def series_parts(lesson_id: str) -> tuple[str, int, int] | None:
    """``STAT-M01-T09-CV`` -> ``("STAT", 1, 9)``. Odd ids give ``None``."""
    m = _SERIES_ID.match(str(lesson_id or "").strip())
    if not m:
        return None
    return m.group(1).upper(), int(m.group(2)), int(m.group(3))


def series_number(lesson_id: str) -> str:
    """``"1.09"`` for STAT-M01-T09-CV; empty when the id does not match."""
    parts = series_parts(lesson_id)
    if not parts:
        return ""
    _course, module, topic = parts
    return f"{module}.{topic:02d}"


# Course word in the title prefix, by course code and speech voice key.
# Unknown course (or voice) -> the course code itself.
COURSE_WORDS: dict[str, dict[str, str]] = {
    "STAT": {"en": "STAT", "zh": "统计", "zh_hk": "統計"},
}


def course_word(course: str, voice: str = "en") -> str:
    words = COURSE_WORDS.get(str(course or "").upper()) or {}
    return words.get(_voice_key(voice)) or str(course or "").upper()


def series_prefix(lesson_id: str, voice: str = "en") -> str:
    """The one place the title prefix format lives: ``"STAT 1.09 · "``
    (English speech), ``"统计 1.09 · "`` (Putonghua), ``"統計 1.09 · "``
    (Cantonese). The cover chip stays numeric (``series_number``)."""
    parts = series_parts(lesson_id)
    if not parts or legacy_series():
        return ""
    return f"{course_word(parts[0], voice)} {series_number(lesson_id)} · "


# ---------------------------------------------------------------------------
# Module title from minicourses/<COURSE>-M<mm>.yaml (title_en / _zh / _zh_hk).
# ---------------------------------------------------------------------------
_MODULE_CACHE: dict[tuple[str, int, int], dict[str, str]] = {}
_SERIES_LINKS_CACHE: dict[tuple[str, int, int], dict[str, Any]] = {}


def _minicourse_dirs(lesson_path: str | Path | None = None) -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("VF_MINICOURSES", "").strip()
    if env:
        dirs.append(Path(env))
    if lesson_path is not None:
        # Walk up from the lesson file: <root>/lessons/STAT/x.yaml -> <root>/minicourses
        for parent in Path(lesson_path).resolve().parents:
            dirs.append(parent / "minicourses")
    dirs.append(Path(__file__).resolve().parent.parent / "minicourses")  # repo root
    seen: set[Path] = set()
    out: list[Path] = []
    for d in dirs:
        if d not in seen:
            seen.add(d)
            out.append(d)
    return out


def module_titles(lesson_id: str, lesson_path: str | Path | None = None) -> dict[str, str]:
    """``{"en": ..., "zh": ..., "zh_hk": ...}`` (non-empty only); ``{}`` when
    the minicourse file is missing, broken or has no title."""
    key = _module_key(lesson_id)
    if not key:
        return {}
    for folder in _minicourse_dirs(lesson_path):
        path = folder / f"{key}.yaml"
        if not path.is_file():
            continue
        try:
            st = path.stat()
            cache_key = (str(path), st.st_mtime_ns, st.st_size)
        except OSError:
            continue
        if cache_key not in _MODULE_CACHE:
            try:
                import yaml

                loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
                data = yaml.load(path.read_text(encoding="utf-8"), Loader=loader) or {}
            except Exception:
                data = {}
            titles: dict[str, str] = {}
            if isinstance(data, dict):
                for voice, field in (("en", "title_en"), ("zh", "title_zh"), ("zh_hk", "title_zh_hk")):
                    value = data.get(field)
                    if isinstance(value, str) and value.strip():
                        titles[voice] = value.strip()
            _MODULE_CACHE[cache_key] = titles
        return dict(_MODULE_CACHE[cache_key])
    return {}


def module_title(
    lesson_id: str,
    voice: str,
    titles: dict[str, Any] | None = None,
    lesson_path: str | Path | None = None,
) -> str:
    """Module title in the speech language. ``zh_hk`` falls back to ``zh``."""
    if titles is None:
        titles = module_titles(lesson_id, lesson_path)
    vk = _voice_key(voice)
    if vk == "zh_hk":
        return titles.get("zh_hk") or titles.get("zh") or ""
    return titles.get(vk) or ""


# Slide-script names. Speech labels are separate: English / 普通话 / 粵語.
_SLIDE_LABEL: dict[str, str] = {
    "en": "English",
    "zh": "简体",
    "zh_hk": "繁體",
}


def _voice_and_second(cell: str) -> tuple[str, str | None]:
    parsed = parse_cell(cell)
    if not parsed:
        raise ValueError(f"Unknown cell {cell!r}.")
    voice, _caption, slide = parsed
    primary = slide_folder(voice)
    second = slide_folder(slide)
    if second == primary:
        return voice, None
    return voice, second


def base_title(lesson: dict[str, Any], voice: str) -> str:
    """Cover title for the speech language. Traditional falls back to 简体."""
    if voice == "zh_hk":
        return str(lesson.get("title_zh_hk") or lesson.get("title_zh") or "").strip()
    if voice in {"zh", "zh_cn"}:
        return str(lesson.get("title_zh") or "").strip()
    return str(lesson.get("title_en") or "").strip()


def youtube_title(lesson: dict[str, Any], cell: str) -> str:
    """Base title plus a language tag.

    Mono cells name the speech language only. Mixed cells name speech and
    the extra slide language. English tags use halfwidth parentheses.
    Chinese tags use fullwidth parentheses. Putonghua tags stay in 简体
    (画面); Cantonese tags stay in 繁體 (畫面). ASCII ``<`` and ``>`` in the
    base title are replaced with fullwidth forms.
    """
    return sanitize_youtube_text(
        series_prefix(lesson.get("id", ""), _voice_and_second(cell)[0])
        + unprefixed_title(lesson, cell)
    )


def unprefixed_title(lesson: dict[str, Any], cell: str) -> str:
    """Base title plus language tag, without the series prefix."""
    voice, second = _voice_and_second(cell)
    base = base_title(lesson, voice)
    return sanitize_youtube_text(base + language_label(voice, second, "title"))


def sanitize_youtube_text(value: str) -> str:
    """Replace ASCII ``<`` and ``>`` with fullwidth ``＜`` and ``＞``.

    YouTube Studio will not save a title or description that contains the
    ASCII brackets. Fullwidth forms keep an arrow such as ``->`` readable
    as ``-＞``. The swap is one character for one character.
    """
    if "<" not in value and ">" not in value:
        return value
    return value.replace("<", "＜").replace(">", "＞")


def normalize_description(value: str) -> str:
    """Trim the body and make it safe to paste into YouTube Studio.

    Newlines are normalized and surrounding whitespace is removed. ASCII
    ``<`` and ``>`` become fullwidth ``＜`` and ``＞``. Length is counted
    after this step; the bracket swap does not change it.
    """
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    return sanitize_youtube_text(text)


def _description_key(voice: str) -> str:
    if voice == "zh_hk":
        return "description_zh_hk"
    if voice in {"zh", "zh_cn"}:
        return "description_zh"
    return "description_en"


def description_body(lesson: dict[str, Any], cell: str) -> str:
    """Description of the primary speech language. Missing text is empty."""
    block = lesson.get("youtube")
    if not isinstance(block, dict):
        return ""
    voice, _second = _voice_and_second(cell)
    raw = block.get(_description_key(voice))
    if not isinstance(raw, str):
        return ""
    return normalize_description(raw)


_SERIES_WORDS: dict[str, tuple[str, str, str, str, str, str]] = {
    # voice: (series, lesson fmt with total, lesson fmt, prev, next, playlist)
    "en": ("Series: ", "Lesson {t}/{n}", "Lesson {t}", "Previous: ", "Next: ", "Playlist: "),
    "zh": ("系列：", "第 {t}/{n} 课", "第 {t} 课", "上一课：", "下一课：", "播放列表："),
    "zh_hk": ("系列：", "第 {t}/{n} 課", "第 {t} 課", "上一課：", "下一課：", "播放清單："),
}


def _voice_key(voice: str) -> str:
    if voice in {"zh", "zh_cn"}:
        return "zh"
    if voice in {"hk", "zh_hk"}:
        return "zh_hk"
    return "en"


def load_series_links(lesson_path: str | Path | None = None, lesson_id: str = "") -> dict[str, Any]:
    """Links file plus, when the file gives no total, a total counted from
    ``<COURSE>-M<mm>-T*.yaml`` siblings of the lesson."""
    data = _read_series_links(lesson_path)
    key = _module_key(lesson_id)
    if key and lesson_path is not None:
        raw = data.get(key)
        entry = raw if isinstance(raw, dict) else {}
        if not isinstance(entry.get("total"), int):
            count = len(list(Path(lesson_path).parent.glob(f"{key}-T*.yaml")))
            if count:
                data = dict(data, **{key: dict(entry, total=count)})
    if key and lesson_path is not None:
        raw = data.get(key)
        entry = raw if isinstance(raw, dict) else {}
        if not isinstance(entry.get("module_title"), dict):
            titles = module_titles(lesson_id, lesson_path)
            if titles:
                data = dict(data, **{key: dict(entry, module_title=titles)})
    return data


def _read_series_links(lesson_path: str | Path | None = None) -> dict[str, Any]:
    """Read ``series_links.json`` (or .yaml). ``VF_SERIES_LINKS`` wins, then
    the lesson's folder. Missing or broken file -> ``{}``."""
    candidates: list[Path] = []
    env = os.environ.get("VF_SERIES_LINKS", "").strip()
    if env:
        candidates.append(Path(env))
    if lesson_path is not None:
        folder = Path(lesson_path).parent
        candidates.extend(folder / name for name in SERIES_FILE_NAMES)
    for path in candidates:
        if not path.is_file():
            continue
        try:
            st = path.stat()
            cache_key = (str(path), st.st_mtime_ns, st.st_size)
        except OSError:
            return {}
        cached = _SERIES_LINKS_CACHE.get(cache_key)
        if cached is not None:
            return dict(cached)
        try:
            text = path.read_text(encoding="utf-8")
            if path.suffix == ".json":
                data = json.loads(text)
            else:
                import yaml

                loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
                data = yaml.load(text, Loader=loader)
        except Exception:
            return {}
        parsed = data if isinstance(data, dict) else {}
        _SERIES_LINKS_CACHE[cache_key] = parsed
        return dict(parsed)
    return {}


def _module_key(lesson_id: str) -> str:
    parts = series_parts(lesson_id)
    return f"{parts[0]}-M{parts[1]:02d}" if parts else ""


def series_info(lesson: dict[str, Any], cell: str, links: dict[str, Any] | None = None) -> dict[str, Any]:
    """``total``, ``prev``, ``next``, ``playlist`` for one cell (same mix only).

    Lesson ``youtube.series`` (``prev_url_<cell>`` etc., ``total``) wins over
    the links file. Unknown values are left out, never blank.
    """
    lid = str(lesson.get("id") or "")
    info: dict[str, Any] = {}
    entry = (links or {}).get(_module_key(lid)) or {}
    if isinstance(entry, dict):
        if isinstance(entry.get("total"), int):
            info["total"] = entry["total"]
        if isinstance(entry.get("module_title"), dict):
            info["module_title"] = entry["module_title"]
        cell_entry = entry.get(cell) or {}
        if isinstance(cell_entry, dict):
            urls = cell_entry.get("urls") or {}
            order = list(entry.get("order") or cell_entry.get("order") or [])
            if cell_entry.get("playlist_url"):
                info["playlist"] = str(cell_entry["playlist_url"])
            if lid in order:
                i = order.index(lid)
                if i > 0 and urls.get(order[i - 1]):
                    info["prev"] = str(urls[order[i - 1]])
                if i + 1 < len(order) and urls.get(order[i + 1]):
                    info["next"] = str(urls[order[i + 1]])
    block = lesson.get("youtube")
    series = block.get("series") if isinstance(block, dict) else None
    if isinstance(series, dict):
        if isinstance(series.get("total"), int):
            info["total"] = series["total"]
        for key in ("prev", "next", "playlist"):
            value = series.get(f"{key}_url_{cell}")
            if isinstance(value, str) and value.strip():
                info[key] = value.strip()
    return info


def series_header(
    lesson: dict[str, Any],
    cell: str,
    total: int | None = None,
    titles: dict[str, Any] | None = None,
) -> str:
    """``Series: STAT M01 · <module title> · English · Lesson 09/15`` in the
    speech language. ``titles`` comes from the links dict (``load_series_links``);
    otherwise the repo-root ``minicourses/`` file is read. No title -> omitted."""
    parts = series_parts(lesson.get("id", ""))
    if not parts or legacy_series():
        return ""
    course, module, topic = parts
    voice, second = _voice_and_second(cell)
    words = _SERIES_WORDS[_voice_key(voice)]
    t = f"{topic:02d}"
    lesson_part = words[1].format(t=t, n=f"{total:02d}") if total else words[2].format(t=t)
    label = language_label(voice, second, "tag")
    mtitle = module_title(str(lesson.get("id") or ""), voice, titles)
    mpart = f" · {mtitle}" if mtitle else ""
    return sanitize_youtube_text(f"{words[0]}{course} M{module:02d}{mpart} · {label} · {lesson_part}")


def series_block(lesson: dict[str, Any], cell: str, links: dict[str, Any] | None = None) -> str:
    info = series_info(lesson, cell, links)
    header = series_header(lesson, cell, info.get("total"), info.get("module_title"))
    if not header:
        return ""
    voice, _second = _voice_and_second(cell)
    words = _SERIES_WORDS[_voice_key(voice)]
    lines = [header]
    for key, label in (("prev", words[3]), ("next", words[4]), ("playlist", words[5])):
        if info.get(key):
            lines.append(label + info[key])
    return sanitize_youtube_text("\n".join(lines))


def description_for_cell(lesson: dict[str, Any], cell: str, links: dict[str, Any] | None = None) -> str:
    """Series block (unless legacy), a blank line, then the speech-language body."""
    body = description_body(lesson, cell)
    block = series_block(lesson, cell, links)
    if block and body:
        return f"{block}\n\n{body}"
    return block or body


def sidecar_text(title: str, description: str) -> str:
    """Line 1 is the title, then a blank line, then the description body.

    The title and the body are both sanitized, so the paste file contains
    no ASCII ``<`` or ``>`` even when the caller passes raw lesson text.
    """
    safe_title = sanitize_youtube_text(title)
    body = normalize_description(description) if description else ""
    if body:
        return f"{safe_title}\n\n{body}\n"
    return f"{safe_title}\n\n"


def _uses_hk(lesson: dict[str, Any]) -> bool:
    if str(lesson.get("title_zh_hk") or "").strip():
        return True
    beats = lesson.get("beats")
    if isinstance(beats, list) and beats and all(isinstance(b, dict) for b in beats):
        return is_tri(lesson)
    return False


def cells_to_check(lesson: dict[str, Any]) -> list[str]:
    """Mono cells, plus mixed pairs, for length checks."""
    names = ["en", "zh"]
    if _uses_hk(lesson):
        names.append("hk")
    out = list(names)
    for voice in names:
        for slide in names:
            if voice != slide:
                out.append(f"{voice}+{slide}")
    return out


def title_issue(lesson: dict[str, Any], cell: str) -> tuple[str, str]:
    """``ok``, ``warn``, or ``error`` for one cell's YouTube title.

    Over 100 characters is an error for a mono cell whose base title still
    fits in 100. It is a warning when the base title is already over 100,
    and a warning for every mixed cell: the speech/slides tag is longer,
    and existing English cover titles plus that tag already pass 100.
    """
    title = youtube_title(lesson, cell)
    if len(title) <= TITLE_GUIDE:
        return "ok", ""
    voice, _second = _voice_and_second(cell)
    base = base_title(lesson, voice)
    message = (
        f"YouTube title for {cell} is {len(title)} characters"
        f" (guidance {TITLE_GUIDE}): {title}"
    )
    if "+" in cell or len(base) > TITLE_GUIDE:
        return "warn", message
    if len(unprefixed_title(lesson, cell)) <= TITLE_GUIDE:
        # Only the series prefix pushed it over: shorten, but do not fail.
        return "warn", message
    return "error", message


def youtube_errors(lesson: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    raw = lesson.get("youtube", None)
    if raw is not None:
        if not isinstance(raw, dict):
            errors.append(
                "youtube must be a mapping with description_en, description_zh,"
                " and description_zh_hk."
            )
        else:
            known = set(DESCRIPTION_KEYS) | {"chapters"}
            for key, value in raw.items():
                if key == "series":
                    if value is not None and not isinstance(value, dict):
                        errors.append("youtube.series must be a mapping of prev_url_<cell>, next_url_<cell>, playlist_url_<cell>, total.")
                    elif isinstance(value, dict):
                        for sk, sv in value.items():
                            if sk == "total":
                                if not isinstance(sv, int):
                                    errors.append("youtube.series.total must be an integer.")
                            elif not re.match(r"^(prev|next|playlist)_url_.+$", str(sk)):
                                errors.append(f"youtube.series has unknown field {sk}.")
                            elif sv is not None and not isinstance(sv, str):
                                errors.append(f"youtube.series.{sk} must be a string URL.")
                    continue
                if key == "chapters":
                    if value is not None and not isinstance(value, (str, list)):
                        errors.append("youtube.chapters must be a string or a list of chapter rows.")
                    continue
                if key not in known:
                    errors.append(f"youtube has unknown field {key}.")
                    continue
                if value is None:
                    continue
                if not isinstance(value, str):
                    errors.append(f"youtube.{key} must be a string.")
                    continue
                body = normalize_description(value)
                if len(body) >= DESCRIPTION_MAX:
                    errors.append(
                        f"youtube.{key} is {len(body)} characters;"
                        f" it must be strictly less than {DESCRIPTION_MAX}."
                    )
    for cell in cells_to_check(lesson):
        status, message = title_issue(lesson, cell)
        if status == "error":
            errors.append(message)
    return errors


def parse_chapter_timestamp(value: str) -> int | None:
    """Seconds from ``0:00``, ``00:00``, ``1:02``, or ``1:02:03``. ``None`` if invalid."""
    text = str(value or "").strip()
    match = re.match(
        r"^(?:(?P<hours>\d{1,2}):)?(?P<minutes>\d{1,3}):(?P<seconds>\d{2})$",
        text,
    )
    if not match:
        line = _CHAPTER_LINE.match(text)
        if not line:
            return None
        match = line
    hours_raw = match.group("hours")
    hours = int(hours_raw or 0)
    minutes = int(match.group("minutes"))
    seconds = int(match.group("seconds"))
    if seconds > 59:
        return None
    if hours_raw is not None and minutes > 59:
        return None
    return hours * 3600 + minutes * 60 + seconds


def _chapter_rows_from_text(text: str) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        match = _CHAPTER_LINE.match(line)
        if not match:
            continue
        stamp_end = match.start("title") if match.group("title") is not None else len(line)
        stamp = line[:stamp_end].strip()
        title = (match.group("title") or "").strip()
        if parse_chapter_timestamp(stamp) is None:
            continue
        rows.append((stamp, title))
    return rows


def chapter_rows(lesson: dict[str, Any], description: str = "") -> list[tuple[str, str]]:
    """Chapter rows from ``youtube.chapters`` or timestamp lines in the description."""
    block = lesson.get("youtube")
    raw = block.get("chapters") if isinstance(block, dict) else None
    rows: list[tuple[str, str]] = []
    if isinstance(raw, str) and raw.strip():
        rows = _chapter_rows_from_text(raw)
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                parsed = _chapter_rows_from_text(item)
                if parsed:
                    rows.extend(parsed)
                else:
                    rows.append((item.strip(), ""))
            elif isinstance(item, dict):
                stamp = str(item.get("time") or item.get("start") or item.get("timestamp") or "").strip()
                title = str(item.get("title") or item.get("title_en") or "").strip()
                rows.append((stamp, title))
            else:
                rows.append((str(item), ""))
    if rows:
        return rows
    extracted = _chapter_rows_from_text(description)
    if extracted and any(parse_chapter_timestamp(stamp) == 0 for stamp, _title in extracted):
        return extracted
    return []


def chapter_issues(lesson: dict[str, Any], description: str = "", *, label: str = "") -> list[str]:
    """Start at 0:00, strictly increasing timestamps, and non-empty titles."""
    rows = chapter_rows(lesson, description)
    if not rows:
        block = lesson.get("youtube")
        raw = block.get("chapters") if isinstance(block, dict) else None
        if raw in (None, "", []):
            return []
        prefix = f"{label}: " if label else ""
        return [f"{prefix}YouTube chapters are present but no valid timestamp rows were found."]
    issues: list[str] = []
    prefix = f"{label}: " if label else ""
    first_seconds = parse_chapter_timestamp(rows[0][0])
    if first_seconds != 0:
        issues.append(f"{prefix}YouTube chapters must start at 0:00 or 00:00.")
    previous = -1
    for stamp, title in rows:
        seconds = parse_chapter_timestamp(stamp)
        if seconds is None:
            issues.append(f"{prefix}YouTube chapter timestamp {stamp!r} is invalid.")
            continue
        if not str(title).strip():
            issues.append(f"{prefix}YouTube chapter at {stamp} has an empty title.")
        if seconds <= previous:
            issues.append(
                f"{prefix}YouTube chapter timestamps must be strictly increasing;"
                f" {stamp} is not after the previous chapter."
            )
        previous = seconds
    return issues


def lesson_format(lesson: dict[str, Any]) -> str:
    return str(lesson.get("format") or "").strip().lower()


def is_portrait_lesson(lesson: dict[str, Any]) -> bool:
    return lesson_format(lesson) in PORTRAIT_FORMATS


def shorts_issues(lesson: dict[str, Any], cell: str, title: str, description: str) -> list[str]:
    """Portrait / 9:16 Shorts metadata. Landscape 16:9 lessons stay unchanged."""
    fmt = lesson_format(lesson)
    tagged = bool(_SHORTS_TAG.search(title) or _SHORTS_TAG.search(description))
    if fmt in PORTRAIT_FORMATS:
        issues: list[str] = []
        if not tagged:
            issues.append(
                f"Portrait 9:16 YouTube metadata for {cell} should include #Shorts"
                " in the title or description."
            )
        if len(title) > TITLE_GUIDE:
            issues.append(
                f"Portrait 9:16 YouTube title for {cell} is {len(title)} characters"
                f" (limit {TITLE_GUIDE})."
            )
        return issues
    return []


def sidecar_issues(
    lesson: dict[str, Any],
    cell: str,
    links: dict[str, Any] | None = None,
) -> list[str]:
    """Title, description, chapter, and Shorts checks for one sidecar."""
    issues: list[str] = []
    try:
        title = youtube_title(lesson, cell)
        description = description_for_cell(lesson, cell, links)
    except ValueError as exc:
        return [str(exc)]
    if len(title) > TITLE_GUIDE:
        issues.append(
            f"YouTube title for {cell} is {len(title)} characters (limit {TITLE_GUIDE})."
        )
    if len(description) > YOUTUBE_DESCRIPTION_MAX:
        issues.append(
            f"YouTube description for {cell} is {len(description)} characters"
            f" (limit {YOUTUBE_DESCRIPTION_MAX})."
        )
    issues.extend(chapter_issues(lesson, description, label=cell))
    issues.extend(shorts_issues(lesson, cell, title, description))
    return issues


def _language_limit_warnings(lesson: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    block = lesson.get("youtube")
    if isinstance(block, dict):
        for key in DESCRIPTION_KEYS:
            raw = block.get(key)
            if not isinstance(raw, str):
                continue
            body = normalize_description(raw)
            if len(body) > YOUTUBE_DESCRIPTION_MAX:
                warnings.append(
                    f"youtube.{key} is {len(body)} characters;"
                    f" YouTube descriptions must be <= {YOUTUBE_DESCRIPTION_MAX}."
                )
    return warnings


def _series_url_warnings(lesson: dict[str, Any]) -> list[str]:
    block = lesson.get("youtube")
    series = block.get("series") if isinstance(block, dict) else None
    if not isinstance(series, dict):
        return []
    warnings: list[str] = []
    for key, value in series.items():
        if key == "total" or not isinstance(value, str) or not value.strip():
            continue
        expected = "playlist" if str(key).startswith("playlist_url_") else "video"
        kind = youtube_url_kind(value)
        if kind != expected:
            warnings.append(f"youtube.series.{key} is a malformed {expected} URL: {value!r}.")
    return warnings


def youtube_warnings(
    lesson: dict[str, Any],
    cells: Any = None,
    links: dict[str, Any] | None = None,
) -> list[str]:
    """Title-length warnings. ``cells`` limits the check to a build selection."""
    if cells is None:
        names = cells_to_check(lesson)
    elif isinstance(cells, dict):
        names = list(cells)
    else:
        names = list(cells)
    warnings: list[str] = []
    seen: set[str] = set()

    def add(message: str) -> None:
        if message and message not in seen:
            seen.add(message)
            warnings.append(message)

    for message in _language_limit_warnings(lesson):
        add(message)
    for message in _series_url_warnings(lesson):
        add(message)
    if links:
        known: list[str] = []
        if isinstance(links, dict):
            for entry in links.values():
                if isinstance(entry, dict):
                    known.extend(str(item) for item in (entry.get("order") or []) if item)
        for message in series_links_issues(links, known or None):
            add(message)
    checked_descriptions: set[str] = set()
    for name in names:
        try:
            voice, _second = _voice_and_second(name)
            title = youtube_title(lesson, name)
            body = description_body(lesson, name)
            block = series_block(lesson, name, links)
        except ValueError:
            continue
        if len(title) > TITLE_GUIDE:
            base = base_title(lesson, voice)
            message = (
                f"YouTube title for {name} is {len(title)} characters"
                f" (guidance {TITLE_GUIDE}): {title}"
            )
            if "+" in name or len(base) > TITLE_GUIDE or len(unprefixed_title(lesson, name)) <= TITLE_GUIDE:
                add(message)
        built = f"{block}\n\n{body}" if (block and body) else (block or body)
        if len(built) > DESCRIPTION_WARN:
            add(
                f"YouTube description for {name} is {len(built)} characters with the"
                f" series header and links (warning above {DESCRIPTION_WARN},"
                f" limit {DESCRIPTION_MAX})."
            )
        if len(built) > YOUTUBE_DESCRIPTION_MAX:
            add(
                f"YouTube description for {name} is {len(built)} characters"
                f" (limit {YOUTUBE_DESCRIPTION_MAX})."
            )
        chapter_key = body or name
        if chapter_key not in checked_descriptions:
            checked_descriptions.add(chapter_key)
            for issue in chapter_issues(lesson, built, label=name):
                add(issue)
        for issue in shorts_issues(lesson, name, title, built):
            add(issue)
    if not names:
        for issue in chapter_issues(lesson, "", label=""):
            add(issue)
    return warnings


def write_youtube_sidecars(
    lesson: dict[str, Any],
    cells: dict[str, Any],
    out_dir: Path,
    links: dict[str, Any] | None = None,
) -> list[Path]:
    """Write ``<id>_<cell>.youtube.txt`` beside each requested cell MP4."""
    folder = Path(out_dir) / "cells"
    folder.mkdir(parents=True, exist_ok=True)
    lid = str(lesson.get("id") or "lesson").strip() or "lesson"
    written: list[Path] = []
    for name in cells:
        title = youtube_title(lesson, name)
        body = description_for_cell(lesson, name, links)
        path = folder / f"{lid}_{name}.youtube.txt"
        atomic_write_text(path, sidecar_text(title, body))
        written.append(path)
    return written
