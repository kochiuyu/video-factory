#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
import os
import re
from pathlib import Path

import yaml

from fit_check_pool import map_lesson_checks, resolve_validate_jobs
from glyphs import scan_lesson
from langs import beat_text, declared_languages, has_hk_speech
from youtube import load_series_links, youtube_errors, youtube_warnings

try:
    from yaml import CSafeLoader as _YamlLoader
except ImportError:  # pragma: no cover — PyYAML builds without LibYAML
    from yaml import SafeLoader as _YamlLoader

_THEME_CACHE: dict[str, dict] = {}

# Lesson format tokens accepted by slides.spec.frame_spec_for_lesson and
# anim.frame_size. Empty / omitted stays on the default 16:9 landscape frame.
ALLOWED_FORMATS = frozenset({"16:9", "9:16", "landscape", "portrait"})
# slides render_beat treats only "focus" as a non-default layout.
ALLOWED_SLIDE_STYLES = frozenset({"focus"})
# Beat ids become audio / slide filenames: no spaces, separators, or traversal.
BEAT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# SCHEMA: validate.py errors only when |sum(beat seconds) - duration_target_s| > 20.
# prepare_short treats those "Beat seconds" lines as notes, not build failures.
DURATION_SUM_TOLERANCE_S = 20.0
FIT_WARNING_PREFIXES = (
    "landscape fit:",
    "portrait fit:",
    "landscape overflow:",
    "portrait overflow:",
    "landscape caption:",
    "portrait caption:",
    "landscape collision:",
    "portrait collision:",
)
_STRICT_FIT_TRUE = frozenset({"1", "true", "yes", "on"})
ALLOWED_QUIZ_TYPES = frozenset({"multiple_choice", "comprehension", "transfer"})
_QUIZ_PROMPT_KEYS = (
    "en",
    "zh",
    "zh_cn",
    "zh_hk",
    "question_en",
    "question_zh",
    "question_zh_cn",
    "question_zh_hk",
    "prompt_en",
    "prompt_zh",
    "prompt_zh_cn",
    "prompt_zh_hk",
)


def _stem(beat: dict, name: str) -> str:
    if name == "number":
        return "" if beat.get("number") is None else str(beat.get("number")).strip()
    if name.startswith("c") and len(name) == 3 and name[1:].isdigit():
        return str(
            beat.get(name)
            or beat.get(f"{name}_en")
            or beat.get(f"{name}_zh")
            or beat.get(f"{name}_zh_hk")
            or ""
        ).strip()
    if name == "formula" and (
        beat.get("formula_tex")
        or beat.get("formula_tex_en")
        or beat.get("formula_tex_zh")
        or beat.get("formula_tex_zh_hk")
    ):
        return "tex"
    return (
        beat.get(f"{name}_en")
        or beat.get(name)
        or beat.get(f"{name}_zh")
        or beat.get(f"{name}_zh_cn")
        or beat.get(f"{name}_zh_hk")
        or ""
    ).strip()


def _has(beat: dict, *names: str) -> bool:
    return all(_stem(beat, n) for n in names)


# Every listed stem must be present. example / big_number have extra branches below.
REQUIRED_STEMS = {
    "title_card": ("title",),
    "definition_card": ("formula",),
    "formula": ("formula",),
    "two_column": ("left", "right"),
    "takeaway": ("q1", "q2"),
    "three_column": ("col1", "col2", "col3"),
    "steps": ("step1", "step2"),
    "module_open": ("item1",),
    "module_close": ("claim",),
    "payoff_matrix": ("row1", "col1", "c11"),
    "table_grid": ("row1", "col1", "c11"),
    "series": ("row1", "col1", "c11"),
    "pair": ("left", "right", "lc11"),
    "pair_chart": ("left", "right"),
    "pair_box": ("left", "right"),
    "pair_slope": ("left", "right"),
    # What-is cards are opt-in. Old visuals keep the stems above.
    "whatis_title": ("title",),
    "whatis_definition": ("sentence",),
    "whatis_example": ("body", "stamp"),
    "whatis_contrast": ("what", "not"),
    "whatis_takeaway": ("rule",),
    # Official still art. Title is the stem; image is checked separately.
    "still_image": ("title",),
}


ALLOWED_VISUALS = {
    "title_card",
    "definition_card",
    "two_column",
    "formula",
    "takeaway",
    "example",
    "three_column",
    "big_number",
    "steps",
    "module_open",
    "module_close",
    "payoff_matrix",
    "table_grid",
    "series",
    "rank_line",
    "freq_bars",
    "balance_line",
    "box_line",
    "dev_bars",
    "ratio_bars",
    "quad_scatter",
    "pair",
    "pair_chart",
    "pair_box",
    "pair_slope",
    "redraw",
    "turns",
    "shrink",
    "mix",
    "coin",
    "schematic_chart",
    "dag",
    "whatis_title",
    "whatis_definition",
    "whatis_example",
    "whatis_contrast",
    "whatis_takeaway",
    "still_image",
    "deck_slide",
    "video_clip",
    "animated",
}


def _steps_rows(beat: dict) -> int:
    n = 0
    for i in range(1, 7):
        if any(str(beat.get(f"step{i}{sfx}") or "").strip() for sfx in ("", "_en", "_zh", "_zh_hk")):
            n = i
    return n


def _speech_stages(beat: dict) -> int:
    n = 0
    for i in range(1, 9):
        if any(str(beat.get(f"s{i}_{lg}") or "").strip() for lg in ("en", "zh", "zh_hk")):
            n = i
    return n


def steps_stage_problems(beat: dict) -> list[str]:
    """A steps card shows 3 columns, or a 4-5 row stack with one still per row.

    The voice follows s1, s2, ...; each still needs its own spoken stage, or the
    speech runs ahead of the rows and the extra rows sit silent.
    """
    if beat.get("visual") != "steps" or beat.get("stage") is False:
        return []
    rows = _steps_rows(beat)
    stages = _speech_stages(beat)
    if not stages:
        return []  # whole-card speech is split automatically
    if rows >= 4 and stages != rows:
        return [f"steps has {rows} rows but {stages} speech stages (s1..s{rows} needed, one per row)."]
    if rows <= 3 and stages > 3:
        return [f"steps has {rows} rows but {stages} speech stages (a 3-column steps card takes s1..s3)."]
    return []


# Bilingual on-screen budgets: (Latin chars for _en, CJK chars for _zh / _zh_hk).
# Warnings only. Long fields crowd a two-language card (zh+en, hk+en).
TEXT_BUDGETS = {
    "title": (32, 14),
    "left": (28, 12),
    "right": (28, 12),
    "step_stack": (30, 14),
    "step_cols": (40, 18),
    "chip": (10, 4),
    "footer": (36, 16),
    "formula": (40, 18),
    "q1": (45, 20),
    "q2": (45, 20),
    "gloss": (40, 18),
    "item": (30, 14),
    "setup": (40, 18),
    "result": (40, 18),
    "col": (40, 18),
    "claim": (45, 20),
    "next": (45, 20),
    # What-is prose is one sentence, not a formula chip. Warnings only.
    "sentence": (240, 120),
    "body": (220, 110),
    "stamp": (140, 70),
    "what": (180, 90),
    "not": (360, 180),
    "rule": (260, 130),
}

_LANG_SFX = (("_en", 0), ("_zh", 1), ("_zh_hk", 1))


def _cjk_len(text: str) -> int:
    return sum(1 for ch in str(text) if "\u2e80" <= ch <= "\u9fff" or "\uf900" <= ch <= "\ufaff" or "\uff00" <= ch <= "\uffef")


def _measure(text: str, cjk: int) -> int:
    return _cjk_len(text) if cjk else len(str(text))


def text_length_warnings(lesson: dict) -> list[str]:
    warns: list[str] = []
    for i, beat in enumerate(lesson.get("beats") or [], start=1):
        bid = beat.get("id", i)
        vis = beat.get("visual")

        def check(
            stem: str,
            budget_key: str,
            split_lines: bool = False,
            split_chips: bool = False,
            *,
            beat: dict = beat,
            bid=bid,
        ):
            lat, cjk_cap = TEXT_BUDGETS[budget_key]
            for sfx, cjk in _LANG_SFX:
                raw = beat.get(f"{stem}{sfx}")
                if raw is None and sfx == "_en":
                    raw = beat.get(stem)
                if raw is None or isinstance(raw, (int, float)):
                    continue
                parts = [str(raw)]
                if split_lines:
                    parts = [p for p in str(raw).splitlines() if p.strip()]
                if split_chips:
                    parts = [p for p in (raw if isinstance(raw, list) else str(raw).split(";")) if str(p).strip()]
                cap = cjk_cap if cjk else lat
                for part in parts:
                    n = _measure(part, cjk)
                    if n > cap:
                        warns.append(f"Beat {bid} {stem}{sfx} is {n} {'CJK' if cjk else 'Latin'} chars (bilingual budget {cap}).")

        check("title", "title")
        if vis in ("two_column", "pair", "pair_chart", "pair_box", "pair_slope", "coin", "mix", "redraw"):
            check("left", "left")
            check("right", "right")
        if vis == "steps":
            stack = _steps_rows(beat) >= 4
            for k in range(1, 7):
                check(f"step{k}", "step_stack" if stack else "step_cols")
        if vis == "three_column":
            for k in (1, 2, 3):
                check(f"col{k}", "col")
        if vis in ("definition_card", "formula"):
            check("formula", "formula", split_lines=True)
            check("gloss", "gloss")
        if vis == "takeaway":
            check("q1", "q1")
            check("q2", "q2")
        if vis == "example":
            check("setup", "setup")
            check("result", "result")
        if vis == "whatis_definition":
            check("sentence", "sentence")
        if vis == "whatis_example":
            check("body", "body")
            check("stamp", "stamp")
        if vis == "whatis_contrast":
            check("what", "what")
            check("not", "not")
        if vis == "whatis_takeaway":
            check("rule", "rule")
        if vis == "module_open":
            for k in range(1, 6):
                check(f"item{k}", "item")
        if vis == "module_close":
            check("claim", "claim")
            check("next", "next")
        if vis in ("rank_line", "freq_bars", "balance_line", "box_line", "dev_bars", "ratio_bars", "quad_scatter", "turns"):
            for stem in ("values", "labels", "days"):
                check(stem, "chip", split_chips=True)
            for k in range(1, 7):
                check(f"v{k}", "chip")
                check(f"l{k}", "chip")
        if beat.get("footer_en") or beat.get("footer"):
            check("footer", "footer")
        if vis in ("rank_line", "box_line") and (beat.get("span_en") or beat.get("span_zh")):
            check("span", "footer")
    return warns


STEP_NUM_RE = re.compile(r"^\s*\d{1,2}\s*[.、)）．](?!\d)\s*")
_DIGIT_RE = re.compile(r"\d")
# Rough speech rates for the hold estimate (build.py measures the real audio).
_RATE_WORDS_EN = 2.3
_RATE_CJK = 4.2


def _lang_fields(beat: dict, stem: str):
    for sfx in ("", "_en", "_zh", "_zh_cn", "_zh_hk"):
        val = beat.get(f"{stem}{sfx}")
        if isinstance(val, str) and val.strip():
            yield sfx or "_", val


def _speech_seconds(text: str) -> float:
    cjk = _cjk_len(text)
    if cjk:
        return cjk / _RATE_CJK
    return len(str(text).split()) / _RATE_WORDS_EN


def qa_warnings(lesson: dict) -> list[str]:
    """Layout QA (warnings only): numbered step text, numbers in two_column,
    stage scripts long enough to hold one still > 20 s."""
    warns: list[str] = []
    try:
        hold_warn = float(os.environ.get("VF_HOLD_WARN") or 20)
    except ValueError:
        hold_warn = 20.0
    for i, beat in enumerate(lesson.get("beats") or [], start=1):
        bid = beat.get("id", i)
        vis = beat.get("visual")
        if vis == "steps":
            for k in range(1, 7):
                for sfx, val in _lang_fields(beat, f"step{k}"):
                    if STEP_NUM_RE.match(val):
                        warns.append(
                            f"Beat {bid} step{k}{sfx.strip('_') and sfx} starts with a typed number ({val.strip()[:16]!r}); "
                            "the row badge already numbers it, drop the prefix."
                        )
        if vis == "two_column":
            left = [v for _s, v in _lang_fields(beat, "left")]
            right = [v for _s, v in _lang_fields(beat, "right")]
            if any(_DIGIT_RE.search(v) for v in left) and any(_DIGIT_RE.search(v) for v in right):
                warns.append(
                    f"Beat {bid} two_column has numbers on both sides; a chart "
                    "(rank_line, freq_bars or ratio_bars) usually compares them better."
                )
        for k in range(1, 9):
            for sfx, val in _lang_fields(beat, f"s{k}"):
                if sfx in ("_", ""):
                    continue
                secs = _speech_seconds(val)
                if secs > hold_warn:
                    warns.append(
                        f"Beat {bid} s{k}{sfx} reads ~{secs:.0f}s on one still (> {hold_warn:.0f}s); "
                        "split it into two stages."
                    )
    return warns


def load_lesson(path: Path) -> dict:
    data = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_YamlLoader)
    if not isinstance(data, dict):
        raise ValueError("Lesson file must be a mapping.")
    return data


def _cached_theme(theme: dict | None, theme_name: str | None) -> dict:
    """Reuse a resolved paint theme inside this process."""
    if isinstance(theme, dict):
        return theme
    from theme import load_theme

    key = "" if theme_name is None else str(theme_name)
    hit = _THEME_CACHE.get(key)
    if hit is None:
        hit = load_theme(theme_name)
        _THEME_CACHE[key] = hit
    return hit


def _optional_token(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _is_positive_seconds(value: object) -> bool:
    """True for a positive int/float. Booleans are ints in Python and must fail."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    number = float(value)
    return math.isfinite(number) and number > 0


def beat_seconds_sum(lesson: dict) -> float:
    """Sum of positive numeric beat seconds. Shared with the duration-target check."""
    total = 0.0
    for beat in lesson.get("beats") or []:
        if not isinstance(beat, dict):
            continue
        seconds = beat.get("seconds")
        if isinstance(seconds, (int, float)) and _is_positive_seconds(seconds):
            total += float(seconds)
    return total


def _duration_target_omitted(lesson: dict) -> bool:
    """True when SCHEMA-required duration_target_s is absent or blank."""
    if "duration_target_s" not in lesson:
        return True
    raw = lesson.get("duration_target_s")
    return raw is None or raw == ""


def duration_target_seconds(lesson: dict) -> float | None:
    """Parsed duration_target_s, or None when omitted or unusable."""
    if _duration_target_omitted(lesson):
        return None
    raw = lesson.get("duration_target_s")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    number = float(raw)
    if not math.isfinite(number):
        return None
    return number


def duration_sum_errors(lesson: dict) -> list[str]:
    """Hard error when duration_target_s is omitted, unusable, or more than 20s off.

    The message prefix stays ``Beat seconds`` so prepare_short can keep treating
    the gap as a build note, matching the historical CLI-vs-build split.
    Omitted duration_target_s is a missing-field error, not a Beat seconds note.
    """
    if _duration_target_omitted(lesson):
        return ["Missing field: duration_target_s"]
    target = duration_target_seconds(lesson)
    if target is None:
        return [f"duration_target_s must be a number, not {lesson.get('duration_target_s')!r}."]
    total = beat_seconds_sum(lesson)
    if target and total and abs(total - target) > DURATION_SUM_TOLERANCE_S:
        return [f"Beat seconds sum to {total}, target is {target}."]
    return []


def _quiz_has_prompt(item: dict) -> bool:
    for key in _QUIZ_PROMPT_KEYS:
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return True
    return False


def quiz_errors(lesson: dict) -> list[str]:
    """Optional quiz block: absent / empty stays valid. Present items must be mappings."""
    if "quiz" not in lesson or lesson.get("quiz") is None:
        return []
    quiz = lesson.get("quiz")
    if not isinstance(quiz, list):
        return [f"quiz must be a list of question mappings, not {type(quiz).__name__}."]
    errors: list[str] = []
    for i, item in enumerate(quiz, start=1):
        loc = f"quiz[{i}]"
        if not isinstance(item, dict):
            errors.append(f"{loc} must be a mapping, not {type(item).__name__}.")
            continue
        qid = item.get("id") or i
        loc = f"quiz {qid}"
        raw_type = item.get("type")
        qtype = str(raw_type).strip() if raw_type not in (None, "") else "comprehension"
        if qtype not in ALLOWED_QUIZ_TYPES:
            errors.append(
                f"{loc} type must be multiple_choice, comprehension, or transfer, not {raw_type!r}."
            )
        if not _quiz_has_prompt(item):
            errors.append(f"{loc} needs a prompt (en / zh / zh_hk or question_* / prompt_*).")
        if qtype == "multiple_choice":
            answer = item.get("answer")
            if not (isinstance(answer, str) and answer.strip()) and not (
                isinstance(answer, (int, float)) and not isinstance(answer, bool)
            ):
                errors.append(f"{loc} multiple_choice needs an answer key.")
            for lang in ("en", "zh", "zh_hk"):
                key = f"options_{lang}"
                options = item.get(key)
                if options is None and lang == "zh":
                    options = item.get("options_zh_cn")
                if not isinstance(options, list) or not options:
                    errors.append(f"{loc} multiple_choice needs a non-empty {key} list.")
    return errors


def caption_lines_errors(lesson: dict) -> list[str]:
    """Optional caption_lines must be an integer in 1..3 when set."""
    if "caption_lines" not in lesson:
        return []
    raw = lesson.get("caption_lines")
    if raw is None or raw == "":
        return []
    if isinstance(raw, bool) or not isinstance(raw, int) or raw not in (1, 2, 3):
        return [f"caption_lines must be an integer in 1..3, not {raw!r}."]
    return []


def beat_id_errors(beat: dict, index: int) -> list[str]:
    if "id" not in beat:
        return [f"Beat {index} has no id."]
    bid = beat.get("id")
    if not isinstance(bid, str) or not BEAT_ID_RE.match(bid):
        return [
            f"Beat {index} id must be filesystem-safe "
            f"(^[A-Za-z0-9][A-Za-z0-9._-]*$), not {bid!r}."
        ]
    return []


def structure_errors(lesson: dict) -> list[str]:
    """Hard errors for format, slide_style, beat seconds, quiz, and caption_lines.

    Duplicate beat IDs stay warnings: one legacy lesson still reuses an id.
    """
    errors: list[str] = []
    fmt = _optional_token(lesson.get("format"))
    if fmt and fmt.lower() not in ALLOWED_FORMATS:
        errors.append(
            f"format must be 16:9, 9:16, landscape, or portrait, not {lesson.get('format')!r}."
        )
    style = _optional_token(lesson.get("slide_style"))
    if style and style.lower() not in ALLOWED_SLIDE_STYLES:
        errors.append(f"slide_style must be focus or omitted, not {lesson.get('slide_style')!r}.")
    errors.extend(caption_lines_errors(lesson))
    errors.extend(quiz_errors(lesson))
    for i, beat in enumerate(lesson.get("beats") or [], start=1):
        if not isinstance(beat, dict):
            continue
        # SCHEMA requires beat seconds. An omitted key used to skip this check,
        # so a lesson whose beats had no seconds still validated.
        if "seconds" not in beat or not _is_positive_seconds(beat.get("seconds")):
            bid = beat.get("id", i)
            errors.append(f"Beat {bid} seconds must be a positive number, not {beat.get('seconds')!r}.")
    return errors


def structure_warnings(lesson: dict) -> list[str]:
    """Non-fatal structural notes. Duplicate beat IDs exist in one legacy YAML."""
    warns: list[str] = []
    seen: dict[str, int] = {}
    for i, beat in enumerate(lesson.get("beats") or [], start=1):
        if not isinstance(beat, dict) or "id" not in beat:
            continue
        key = str(beat.get("id"))
        if key in seen:
            warns.append(f"Beat id {beat.get('id')!r} is duplicated (beats {seen[key]} and {i}).")
        else:
            seen[key] = i
    return warns


def _close_image(image: object) -> None:
    closer = getattr(image, "close", None)
    if callable(closer):
        closer()


def fit_check_warnings(
    lesson: dict,
    theme: dict | None = None,
    theme_name: str | None = None,
) -> list[str]:
    """Paint beat slides in memory and collect landscape / portrait fit warnings.

    Paints each mono script language and every bilingual pair those scripts can
    form, including cells such as zh+en. Never writes the lesson output
    directory, and never calls TTS, ffmpeg, or Manim. Warnings do not fail
    validation unless strict fit is enabled.
    """
    beats = [beat for beat in (lesson.get("beats") or []) if isinstance(beat, dict)]
    n = len(beats)
    if not any(str(beat.get("visual") or "") != "animated" for beat in beats):
        return []

    from slides import capture_landscape_fit_warnings, render_beat, stage_plan
    from slides.fit import fit_paint_targets

    paint_theme = _cached_theme(theme, theme_name)
    found: list[str] = []
    with capture_landscape_fit_warnings() as captured:
        for code, second in fit_paint_targets(lesson):
            for i, beat in enumerate(beats, start=1):
                if str(beat.get("visual") or "") == "animated":
                    continue
                image = render_beat(
                    beat, lesson, i, n, lang_labels=code, theme=paint_theme, second_lang=second,
                )
                _close_image(image)
                seconds = beat.get("seconds")
                dur = 20.0
                if isinstance(seconds, (int, float)) and _is_positive_seconds(seconds):
                    dur = float(seconds)
                plan = stage_plan(beat, dur, force=False)
                if plan == [0]:
                    continue
                for stage in plan:
                    staged = render_beat(
                        beat, lesson, i, n, lang_labels=code, theme=paint_theme,
                        stage=stage, second_lang=second,
                    )
                    _close_image(staged)
        found.extend(captured)
    return found


def validate(lesson: dict, glyphs: bool = True, source: Path | str | None = None) -> list[str]:
    errors: list[str] = []
    try:
        declared = declared_languages(lesson)
    except ValueError as exc:
        return [str(exc)]
    titles = declared or ["en", "zh", "zh_hk"]
    speech = declared or ["en", "zh"]
    for key in ("id", *(f"title_{lang}" for lang in titles), "beats"):
        if key not in lesson:
            errors.append(f"Missing field: {key}")
    if "clock" in lesson and lesson.get("clock") is not None:
        flag = str(lesson.get("clock")).strip().lower()
        if flag not in {"own", "shared"}:
            errors.append(f"clock must be own or shared, not {lesson.get('clock')!r}.")
    beats = lesson.get("beats") or []
    errors.extend(youtube_errors(lesson))
    errors.extend(structure_errors(lesson))
    if not beats:
        errors.append("No beats.")
        return errors
    still_yaml = None
    still_checked = False
    for i, beat in enumerate(beats, start=1):
        if not isinstance(beat, dict):
            errors.append(f"Beat {i} must be a mapping.")
            continue
        errors.extend(beat_id_errors(beat, i))
        if beat.get("visual") not in ALLOWED_VISUALS:
            errors.append(f"Beat {beat.get('id', i)} has unknown visual {beat.get('visual')!r}.")
        if "en" in speech and not beat_text(beat, "en"):
            errors.append(f"Beat {beat.get('id', i)} missing English speech (en or s1_en).")
        if "zh" in speech and not beat_text(beat, "zh"):
            errors.append(f"Beat {beat.get('id', i)} missing 简体 speech (zh or s1_zh).")
        if "zh_hk" in speech and not has_hk_speech(beat):
            errors.append(f"Beat {beat.get('id', i)} missing 繁體 speech (zh_hk or s1_zh_hk).")
        vis = beat.get("visual")
        bid = beat.get("id", i)
        if vis == "example":
            if not (_has(beat, "setup", "result") or _has(beat, "left", "right")):
                errors.append(f"Beat {bid} example needs setup+result or left+right.")
        elif vis == "dag":
            if not (_has(beat, "n1") or _has(beat, "n1_label") or str(beat.get("n1_id") or "").strip() or str(beat.get("nodes") or "").strip()):
                errors.append(f"Beat {bid} dag needs n1 / n1_id or nodes.")
        elif vis == "schematic_chart":
            if not (_has(beat, "x") or _has(beat, "y") or str(beat.get("chart") or beat.get("kind") or "").strip()):
                errors.append(f"Beat {bid} schematic_chart needs chart/kind or x/y labels.")
        elif vis == "big_number":
            if not (_stem(beat, "number") or _stem(beat, "formula")):
                errors.append(f"Beat {bid} big_number needs number or formula.")
            if not _stem(beat, "unit"):
                errors.append(f"Beat {bid} big_number needs unit.")
        elif vis == "rank_line":
            from slides import rank_line_problems

            for msg in rank_line_problems(beat):
                errors.append(f"Beat {bid} {msg}")
        elif vis == "freq_bars":
            from slides import freq_bars_problems

            for msg in freq_bars_problems(beat):
                errors.append(f"Beat {bid} {msg}")
        elif vis == "balance_line":
            from slides import balance_problems

            for msg in balance_problems(beat):
                errors.append(f"Beat {bid} {msg}")
        elif vis == "box_line":
            from slides import box_line_problems

            for msg in box_line_problems(beat):
                errors.append(f"Beat {bid} {msg}")
        elif vis == "dev_bars":
            from slides import dev_bars_problems

            for msg in dev_bars_problems(beat):
                errors.append(f"Beat {bid} {msg}")
        elif vis == "ratio_bars":
            from slides import ratio_bars_problems

            for msg in ratio_bars_problems(beat):
                errors.append(f"Beat {bid} {msg}")
        elif vis == "quad_scatter":
            from slides import quad_scatter_problems

            for msg in quad_scatter_problems(beat):
                errors.append(f"Beat {bid} {msg}")
        elif vis == "animated":
            from anim import scene_problems

            for msg in scene_problems(beat):
                errors.append(f"Beat {bid} {msg}")
        elif vis == "video_clip":
            pass
        else:
            stems = REQUIRED_STEMS.get(vis, ()) if isinstance(vis, str) else ()
            missing = [s for s in stems if not _stem(beat, s)]
            if missing:
                errors.append(f"Beat {bid} {vis} missing {', '.join(missing)}.")
        for msg in steps_stage_problems(beat):
            errors.append(f"Beat {bid} {msg}")
        if vis in ("still_image", "deck_slide"):
            if not still_checked:
                from slides import deck_slide_problems, lesson_yaml, still_image_problems

                still_yaml = lesson_yaml(lesson, source)
                still_checked = True
            check_image = deck_slide_problems if vis == "deck_slide" else still_image_problems
            for msg in check_image(beat, still_yaml):
                errors.append(f"Beat {bid} {msg}")
        if vis == "video_clip":
            if not still_checked:
                from slides import lesson_yaml

                still_yaml = lesson_yaml(lesson, source)
                still_checked = True
            from video_clip import video_clip_problems

            for msg in video_clip_problems(beat, lesson, still_yaml):
                errors.append(f"Beat {bid} {msg}")
    if declared is None:
        hk_beats = [has_hk_speech(beat) for beat in beats if isinstance(beat, dict)]
        if any(hk_beats) and not all(hk_beats):
            errors.append("Some beats have zh_hk and others do not; fill every beat.")
    errors.extend(duration_sum_errors(lesson))
    if glyphs:
        errors.extend(scan_lesson(lesson))
    return errors


# Title-tag fixture: ids and YouTube fields only, no beats. It lives in
# factory/fixtures/youtube_titles.yaml and is not a lesson. Directory walks
# skip that filename, matching the old factory-tests.yml fixture loop.
# An explicit path is still validated.
SKIP_DIR_WALK_NAMES = frozenset({"youtube_titles.yaml"})


def env_flag_enabled(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in _STRICT_FIT_TRUE


def strict_fit_requested(flag: bool = False) -> bool:
    """True when ``--strict-fit`` or ``VF_STRICT_FIT=1`` asks for fail-on-warning."""
    return bool(flag) or env_flag_enabled("VF_STRICT_FIT")


def painted_fit_failures(warnings: list[str]) -> list[str]:
    """Landscape / portrait fit, overflow, caption, and collision warnings from ``--fit-check``."""
    return [str(row) for row in warnings if str(row).startswith(FIT_WARNING_PREFIXES)]


def _load_and_check(path: Path, *, fit_check: bool) -> tuple[dict, list[str], list[str], list[str]]:
    lesson = load_lesson(path)
    errors = validate(lesson, source=path)
    warns = text_length_warnings(lesson)
    warns.extend(youtube_warnings(lesson, None, load_series_links(path, str(lesson.get("id") or ""))))
    warns.extend(qa_warnings(lesson))
    warns.extend(structure_warnings(lesson))
    fit_warns: list[str] = []
    if fit_check:
        fit_warns = fit_check_warnings(lesson, theme=_cached_theme(None, None))
        warns.extend(fit_warns)
    return lesson, errors, warns, fit_warns


def _print_invalid(
    header: str,
    errors: list[str],
    warns: list[str],
    *,
    fit_check: bool,
    fit_warns: list[str],
) -> None:
    print(header)
    for error in errors:
        print(" -", error)
    for warning in warns:
        print(" ~ WARN", warning)
    if fit_check:
        print(f"fit-check: {len(fit_warns)} warning(s)")


def _print_ok(
    lesson: dict,
    warns: list[str],
    *,
    fit_check: bool,
    fit_warns: list[str],
) -> None:
    print("OK", lesson["id"], f"{len(lesson['beats'])} beats")
    for warning in warns:
        print(" ~ WARN", warning)
    if fit_check:
        print(f"fit-check: {len(fit_warns)} warning(s)")
        for warning in fit_warns:
            print("fit-check:", warning)


def _print_strict_fit(header: str, fit_warns: list[str], warns: list[str]) -> None:
    print(header)
    for warning in fit_warns:
        print(" -", warning)
    for warning in warns:
        if warning not in fit_warns:
            print(" ~ WARN", warning)
    print(f"fit-check: {len(fit_warns)} warning(s)")
    print(f"strict-fit: {len(fit_warns)} warning(s)")


def collect_yaml_targets(raw_paths: list[Path]) -> list[tuple[str, Path]]:
    """Expand files and directories into ``("file"|"missing", path)`` targets.

    Directories are walked recursively for ``*.yaml`` in sorted order.
    ``youtube_titles.yaml`` is skipped on that walk only. The same resolved
    path is kept once, in first-seen order.
    """
    targets: list[tuple[str, Path]] = []
    seen: set[Path] = set()

    def add(kind: str, path: Path) -> None:
        key = path.resolve()
        if key in seen:
            return
        seen.add(key)
        targets.append((kind, path))

    for raw in raw_paths:
        path = Path(raw)
        if path.is_dir():
            found = sorted(item for item in path.rglob("*.yaml") if item.is_file())
            for item in found:
                if item.name in SKIP_DIR_WALK_NAMES:
                    continue
                add("file", item)
            continue
        if path.is_file():
            add("file", path)
            continue
        add("missing", path)
    return targets


def _summary_line(checked: int, invalid: int) -> str:
    return f"validated {checked} lesson YAML file(s), {invalid} INVALID"


def _warning_totals_line(warning_count: int, warned_lessons: int) -> str:
    return f"warnings: {warning_count} in {warned_lessons} lesson(s)"


def _validate_one_legacy(path: Path, *, fit_check: bool, strict_fit: bool = False) -> int:
    """Single explicit file, no ``--quiet``: historical stdout and exit code."""
    lesson, errors, warns, fit_warns = _load_and_check(path, fit_check=fit_check)
    if errors:
        _print_invalid("INVALID", errors, warns, fit_check=fit_check, fit_warns=fit_warns)
        return 1
    failures = painted_fit_failures(fit_warns) if strict_fit else []
    if failures:
        _print_strict_fit("INVALID", failures, warns)
        return 1
    _print_ok(lesson, warns, fit_check=fit_check, fit_warns=fit_warns)
    return 0


def _validate_batch(
    targets: list[tuple[str, Path]],
    *,
    quiet: bool,
    fit_check: bool,
    strict_fit: bool = False,
    jobs: int | None = None,
) -> int:
    """Check every target. One failure does not stop the rest."""
    label_path = len(targets) > 1
    invalid = 0
    checked = 0
    warning_count = 0
    warned_lessons = 0
    strict_failed = 0
    file_paths = [path for kind, path in targets if kind == "file"]
    workers = resolve_validate_jobs(jobs, fit_check=fit_check, file_count=len(file_paths))
    checked_rows = map_lesson_checks(file_paths, fit_check=fit_check, jobs=workers)
    checked_iter = iter(checked_rows)
    for kind, path in targets:
        header = f"INVALID {path}" if label_path else "INVALID"
        if kind == "missing":
            _print_invalid(
                header,
                [f"No such file or directory: {path}"],
                [],
                fit_check=False,
                fit_warns=[],
            )
            invalid += 1
            continue
        checked += 1
        row = next(checked_iter)
        if row.get("kind") != "checked":
            _print_invalid(header, [str(row.get("message") or "error")], [], fit_check=False, fit_warns=[])
            invalid += 1
            continue
        lesson = row["lesson"]
        errors = list(row["errors"])
        warns = list(row["warns"])
        fit_warns = list(row["fit_warns"])
        if warns:
            warning_count += len(warns)
            warned_lessons += 1
        if errors:
            _print_invalid(header, errors, warns, fit_check=fit_check, fit_warns=fit_warns)
            invalid += 1
            continue
        failures = painted_fit_failures(fit_warns) if strict_fit else []
        if failures:
            strict_header = f"STRICT-FIT {path}" if label_path else "STRICT-FIT"
            _print_strict_fit(strict_header, failures, warns)
            strict_failed += 1
            continue
        if not quiet:
            _print_ok(lesson, warns, fit_check=fit_check, fit_warns=fit_warns)
    print(_summary_line(checked, invalid))
    # --quiet still hides per-lesson OK and WARN lines. One totals line keeps
    # the warning count visible in CI without turning warnings into errors.
    if quiet:
        print(_warning_totals_line(warning_count, warned_lessons))
    if strict_fit:
        print(f"strict-fit: {strict_failed} lesson(s) failed")
    if invalid or strict_failed or checked == 0:
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="validate.py",
        description="Validate lesson YAML files. A directory is walked recursively for *.yaml.",
    )
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Lesson YAML file or directory. Directories are walked for *.yaml in sorted order; youtube_titles.yaml is skipped on that walk.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Suppress per-file OK lines. Still print INVALID details, then a summary and a warning totals line. Exit 1 if any file is invalid or none are found.",
    )
    parser.add_argument(
        "--fit-check",
        action="store_true",
        help="Paint beat slides in memory and report landscape/portrait fit warnings.",
    )
    parser.add_argument(
        "--strict-fit",
        action="store_true",
        help="Fail validation when painted fit, overflow, caption, or collision warnings remain. Implies --fit-check. Same as VF_STRICT_FIT=1.",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=None,
        metavar="N",
        help="Worker processes for a multi-file run. Default is sequential, except --fit-check which uses the factory paint-pool size. Same as VF_VALIDATE_JOBS.",
    )
    args = parser.parse_args(argv)
    strict_fit = strict_fit_requested(args.strict_fit)
    fit_check = bool(args.fit_check) or strict_fit
    # One explicit file and no --quiet keeps the historical stdout exactly:
    # "OK <id> N beats" or "INVALID", warnings, and the same exit code.
    # Strict fit is opt-in and may change the exit code when warnings remain.
    if not args.quiet and len(args.paths) == 1 and not args.paths[0].is_dir():
        return _validate_one_legacy(args.paths[0], fit_check=fit_check, strict_fit=strict_fit)
    return _validate_batch(
        collect_yaml_targets(args.paths),
        quiet=args.quiet,
        fit_check=fit_check,
        strict_fit=strict_fit,
        jobs=args.jobs,
    )


if __name__ == "__main__":
    raise SystemExit(main())
