#!/usr/bin/env python3
"""Which narration tracks a lesson carries."""

from __future__ import annotations


def _lang_value(beat: dict, stem: str, lang: str) -> str:
    if lang in {"zh_cn", "zhcn"}:
        return (beat.get(f"{stem}_zh_cn") or beat.get(f"{stem}_zh") or "").strip()
    if lang == "zh_hk":
        return (beat.get(f"{stem}_zh_hk") or beat.get(f"{stem}_zh") or "").strip()
    if lang == "zh":
        return (beat.get(f"{stem}_zh") or beat.get(f"{stem}_zh_cn") or "").strip()
    if stem == "":
        return (beat.get(lang) or beat.get("en") or "").strip()
    return (beat.get(f"{stem}_en") or "").strip()


def stage_lines(beat: dict, lang: str, n: int = 8) -> list[str]:
    """Speech written on s1 / s2 / … for each visual stage."""
    lines: list[str] = []
    for i in range(1, max(1, int(n)) + 1):
        text = _lang_value(beat, f"s{i}", lang) or _lang_value(beat, f"stage{i}", lang)
        lines.append(text)
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _join_staged(parts: list[str], whatis: bool) -> str:
    """Join stage lines into the spoken line.

    What-is Chinese stages meet at a full stop with no extra space, so the
    joined speech matches the approved line. Other lessons keep a space.
    """
    if not whatis:
        return " ".join(parts)
    out = parts[0]
    for nxt in parts[1:]:
        if not nxt:
            continue
        prev = out[-1:]
        first = nxt[:1]
        if prev.isspace() or first.isspace():
            out += nxt
        elif prev in ".!?" and first.isascii():
            out += " " + nxt
        elif prev.isascii() and first.isascii():
            out += " " + nxt
        else:
            out += nxt
    return out


def beat_text(beat: dict, lang: str) -> str:
    staged = [p for p in stage_lines(beat, lang) if p]
    if staged:
        whatis = str(beat.get("visual") or "").startswith("whatis_")
        return _join_staged(staged, whatis)
    if lang == "zh_cn":
        return (beat.get("zh_cn") or beat.get("zh") or "").strip()
    return (beat.get(lang) or "").strip()


def has_hk_speech(beat: dict) -> bool:
    return any(str(beat.get(key) or "").strip() for key in (
        "zh_hk", *(f"{prefix}{i}_zh_hk" for prefix in ("s", "stage") for i in range(1, 9)),
    ))


def declared_languages(lesson: dict) -> list[str] | None:
    """Explicit narration languages in canonical order, or None for legacy inference."""
    if "languages" not in lesson:
        return None
    allowed = ("en", "zh", "zh_hk")
    raw = lesson["languages"]
    if (
        not isinstance(raw, list)
        or not raw
        or any(code not in allowed for code in raw)
        or len(set(raw)) != len(raw)
    ):
        raise ValueError("languages must be a non-empty list of distinct codes: en, zh, zh_hk.")
    return [code for code in allowed if code in raw]


def script_langs(lesson: dict) -> list[str]:
    declared = declared_languages(lesson)
    if declared is not None:
        return ["zh_cn" if code == "zh" and "zh_hk" in declared else code for code in declared]
    beats = lesson.get("beats") or []
    if any(has_hk_speech(beat) for beat in beats):
        return ["en", "zh_cn", "zh_hk"]
    return ["en", "zh"]


def is_tri(lesson: dict) -> bool:
    return script_langs(lesson) == ["en", "zh_cn", "zh_hk"]


def cells_for(lesson: dict) -> dict[str, tuple[str, str, str]]:
    """cell name -> (voice, caption, slide).

    Primary language sets voice, captions, and primary slide labels.
    A name with +second (en+zh) adds that language on the slides.
    """
    return {cell_name(voice): (voice, voice, label_code(voice)) for voice in script_langs(lesson)}


# Console checkbox ids and short names -> internal language.
TRACK_ALIASES = {
    "en": "en",
    "zh": "zh_cn",
    "zhcn": "zh_cn",
    "zh_cn": "zh_cn",
    "hk": "zh_hk",
    "zhhk": "zh_hk",
    "zh_hk": "zh_hk",
}

# Short token used in cell names: en, zh, hk, en+zh, zh+en, …
_PRIMARY = {
    "en": "en",
    "zh": "zh_cn",
    "zh_cn": "zh_cn",
    "zhcn": "zh_cn",
    "hk": "zh_hk",
    "zh_hk": "zh_hk",
    "zhhk": "zh_hk",
}
_SHORT = {
    "en": "en",
    "zh": "zh",
    "zh_cn": "zh",
    "zhcn": "zh",
    "hk": "hk",
    "zh_hk": "hk",
    "zhhk": "hk",
}


def slide_folder(lang: str) -> str:
    return label_code(lang)


def bilingual_pair(voice: str, caption: str, slide: str) -> tuple[str, str | None]:
    """Primary slide language follows the voice. A different slide language is the second."""
    primary = slide_folder(voice)
    second = None
    for lang in (caption, slide):
        folder = slide_folder(lang)
        if folder != primary:
            second = folder
            break
    return primary, second


def cell_name(voice: str, second: str | None = None) -> str:
    """primary, or primary+second when slides are bilingual."""
    p = _SHORT.get(voice, voice)
    if not second:
        return p
    s = _SHORT.get(second, second)
    if s == p:
        return p
    return f"{p}+{s}"


def parse_cell(token: str) -> tuple[str, str, str] | None:
    """Parse primary or primary+second into (voice, caption, slide).

    Voice equals caption equals the primary slide language.
    The part after + is the second slide language.
    """
    raw = (token or "").strip().lower().replace("/", "+")
    raw = {
        "en-en": "en", "zh-zh": "zh", "zh-hk": "hk",
        "en-en-zh": "en+zh", "en-en-hk": "en+hk",
        "zh-zh-en": "zh+en", "zh-zh-hk": "zh+hk",
        "hk-hk-en": "hk+en", "hk-hk-zh": "hk+zh",
    }.get(raw, raw)
    if not raw:
        return None
    if "+" in raw:
        parts = [p for p in raw.split("+") if p]
        if len(parts) != 2:
            return None
        voice = _PRIMARY.get(parts[0])
        second = _PRIMARY.get(parts[1])
        if not voice or not second or voice == second:
            return None
        return voice, voice, label_code(second)
    voice = _PRIMARY.get(raw)
    if not voice:
        return None
    return voice, voice, label_code(voice)


def mix_name(voice: str, caption: str, slide: str) -> str:
    """Backward-compatible name from a triple. Caption is ignored; slide is the second if different."""
    primary = slide_folder(voice)
    second = slide_folder(slide)
    if second == primary:
        return cell_name(voice)
    return cell_name(voice, second)


def parse_mix(token: str) -> tuple[str, str, str] | None:
    """Accept primary+second. Old three-part voice-caption-slide is not used."""
    return parse_cell(token)


def parse_wanted(raw) -> list[str] | None:
    if raw is None or raw == "" or raw == []:
        return None
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.replace(";", ",").split(",") if p.strip()]
    else:
        parts = [str(p).strip() for p in raw if str(p).strip()]
    out: list[str] = []
    for part in parts:
        key = TRACK_ALIASES.get(part, part)
        if key not in out:
            out.append(key)
    return out or None


def selected_cells(
    lesson: dict,
    wanted: list[str] | None,
    *,
    allow_unavailable: bool = False,
) -> dict[str, tuple[str, str, str]]:
    cells = cells_for(lesson)
    if not wanted:
        return cells
    available = {voice for voice, _, _ in cells.values()}
    out = {}
    for token in wanted:
        parsed = parse_cell(token)
        if not parsed:
            raise ValueError(f"Unknown cut {token!r}. Use en, zh, hk, or a bilingual cut such as zh+en.")
        voice, caption, slide = parsed
        if voice == caption == "zh_cn" and "zh" in available:
            voice = caption = "zh"
        if voice not in available and not allow_unavailable:
            raise ValueError(f"Cut {token!r} requires a narration track this lesson does not have.")
        second = None if slide_folder(slide) == slide_folder(voice) else slide
        out[cell_name(voice, second)] = (voice, caption, slide)
    return out


def label_code(lang: str) -> str:
    """Which slide-field suffix to use for a narration track."""
    if lang in {"zh_hk", "zhhk"}:
        return "zh_hk"
    if lang in {"zh", "zh_cn", "zhcn"}:
        return "zh"
    return "en"


def _as_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def field(obj: dict, stem: str, code: str) -> str:
    bare = _as_text(obj.get(stem))
    if code == "zh_hk":
        return _as_text(
            obj.get(f"{stem}_zh_hk") or obj.get(f"{stem}_zh") or obj.get(f"{stem}_en") or bare
        ).strip()
    if code == "zh":
        return _as_text(
            obj.get(f"{stem}_zh_cn") or obj.get(f"{stem}_zh") or obj.get(f"{stem}_en") or bare
        ).strip()
    return _as_text(obj.get(f"{stem}_en") or bare).strip()


def field_native(obj: dict, stem: str, code: str) -> str:
    """Same as field() but do not fall back to English on a Chinese slide."""
    bare = _as_text(obj.get(stem))
    if code == "zh_hk":
        return _as_text(obj.get(f"{stem}_zh_hk") or obj.get(f"{stem}_zh") or bare).strip()
    if code == "zh":
        return _as_text(obj.get(f"{stem}_zh_cn") or obj.get(f"{stem}_zh") or bare).strip()
    return _as_text(obj.get(f"{stem}_en") or bare).strip()


# --- Language labels (YouTube title tag, cover chip, playlist names) ------

def _legacy_lang_tag() -> bool:
    import os

    return os.environ.get("VF_LEGACY_LANG_TAG", "").strip().lower() in {"1", "true", "yes", "on"}


_SPEECH_NAME = {"en": "English", "zh": "普通话", "zh_hk": "粵語"}
_SCRIPT_NAME = {"en": "English", "zh": "简体", "zh_hk": "繁體"}


def language_label(voice: str, second: str | None = None, kind: str = "tag") -> str:
    """One wording for a cell's language, used everywhere it is shown.

    kind="tag"      text inside the title brackets
    kind="title"    the bracketed suffix to append to a base title
    kind="chip"     the cover chip line
    kind="playlist" a suggested playlist suffix (not applied to YouTube)

    zh+en -> 普通话讲解 · 中英双语画面;  hk+en -> 粵語講解 · 中英雙語畫面;
    en+zh / en+hk -> English narration · bilingual slides 中英.
    Mono cells keep English / 普通话 / 粵語. Two Chinese scripts (zh+hk) keep
    the speech / picture form. VF_LEGACY_LANG_TAG=1 restores the old tags.
    """
    v = "zh" if voice in {"zh", "zh_cn"} else ("zh_hk" if voice in {"hk", "zh_hk"} else "en")
    s = None if not second else ("zh" if second in {"zh", "zh_cn"} else ("zh_hk" if second in {"hk", "zh_hk"} else "en"))
    if s == v:
        s = None
    cjk = v != "en"
    if not s:
        text = _SPEECH_NAME[v]
    elif _legacy_lang_tag() or (cjk and s != "en"):
        if v == "en":
            text = f"Speech: English · Slides: {_SCRIPT_NAME[s]}"
        else:
            picture = "画面" if v == "zh" else "畫面"
            text = f"旁白：{_SPEECH_NAME[v]} · {picture}：{_SCRIPT_NAME[s]}"
    elif v == "zh":
        text = "普通话讲解 · 中英双语画面"
    elif v == "zh_hk":
        text = "粵語講解 · 中英雙語畫面"
    else:
        text = "English narration · bilingual slides 中英"
    if kind == "tag" or kind == "chip":
        return text
    if kind == "playlist":
        return text if not s else text.replace("旁白：", "").replace("Speech: ", "")
    # title suffix: mono and English tags use halfwidth brackets after a space
    if not s or v == "en":
        return f" ({text})"
    return f"（{text}）"


def playlist_name(course: str, voice: str, second: str | None = None) -> str:
    """Suggested playlist title for a course + cell, e.g.
    'STAT M01 · 普通话讲解 · 中英双语画面'. Printed only; nothing is renamed."""
    return f"{course.strip()} · {language_label(voice, second, 'playlist')}"
