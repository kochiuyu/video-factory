"""File-driven SVG reveal: Manim-free path, XML, and YAML checks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from cache import file_fingerprint

from .core import SceneKind, label_lang

_SVG_SUFFIX = ".svg"
_MAX_STEPS = 12
_REVEAL_MODES = frozenset({"write", "fade"})
_STAGE_MOVE_KINDS = frozenset({
    "write",
    "fade",
    "grow",
    "slide_up",
    "slide_left",
    "slide_right",
    "trace",
})
_FOCUS_MODES = frozenset({"none", "dim_previous"})
_ZOOM_MODES = frozenset({"none", "focus", "reset"})
_HOLD_MODES = frozenset({"none", "pulse", "float", "indicate"})
_STAGE_MOVE_KEYS = frozenset({"move", "morph_from", "zoom", "hold"})
_CHOREO_KEYS = ("focus", "restore_all_on_last", "stage_moves")
_FOCUS_FILL = 0.76
_FOCUS_MAX_SCALE = 1.65
_FOCUS_PAD = 0.10
_FLOAT_DESIRED = 0.08
_PULSE_SCALE = 1.04
_UNSAFE_MARKERS = ("<!DOCTYPE", "<!ENTITY")
_UNSUPPORTED_TAGS = frozenset({
    "script",
    "foreignobject",
    "image",
    "filter",
    "mask",
    "clippath",
    "text",
})
_SKIP_CONTAINERS = frozenset({
    "defs",
    "symbol",
    "clippath",
    "mask",
    "filter",
    "marker",
    "pattern",
    "lineargradient",
    "radialgradient",
    "style",
    "title",
    "desc",
    "metadata",
})
_DRAWABLE_TAGS = frozenset({
    "path",
    "line",
    "rect",
    "circle",
    "ellipse",
    "polygon",
    "polyline",
})
_HREF_KEYS = frozenset({"href", "xlink:href"})


def repo_root() -> Path:
    """Repository root that holds ``factory/`` and ``examples/``."""
    return Path(__file__).resolve().parents[2]


def _local_name(tag: str) -> str:
    text = str(tag or "")
    if "}" in text:
        return text.rsplit("}", 1)[-1].lower()
    if ":" in text:
        return text.rsplit(":", 1)[-1].lower()
    return text.lower()


def _attr_map(element: ET.Element) -> dict[str, str]:
    found: dict[str, str] = {}
    for key, value in element.attrib.items():
        found[_local_name(key) if "}" not in str(key) else str(key).split("}", 1)[-1].lower()] = str(value)
        raw = str(key)
        if raw.startswith("{http://www.w3.org/1999/xlink}"):
            found["xlink:href"] = str(value)
        found[raw.lower()] = str(value)
    style = str(element.attrib.get("style") or "")
    if style:
        for part in style.split(";"):
            if ":" not in part:
                continue
            name, val = part.split(":", 1)
            found[name.strip().lower()] = val.strip()
    return found


def narration_steps(beat: dict) -> int:
    """Consecutive ``sN_en`` lines, at least 1 so missing speech still reports."""
    highest = 0
    index = 1
    while index <= _MAX_STEPS and str((beat or {}).get(f"s{index}_en") or "").strip():
        highest = index
        index += 1
    return max(1, highest)


def svg_title(beat: dict, lang: str) -> str:
    """Localized title. ``title`` is the English fallback; ``title_hk`` aliases ``title_zh_hk``."""
    code = label_lang(lang)
    beat = beat or {}
    if code == "zh_hk":
        return str(
            beat.get("title_hk")
            or beat.get("title_zh_hk")
            or beat.get("title_zh")
            or beat.get("title")
            or beat.get("title_en")
            or ""
        ).strip()
    if code == "zh":
        return str(beat.get("title_zh") or beat.get("title") or beat.get("title_en") or "").strip()
    return str(beat.get("title") or beat.get("title_en") or "").strip()


_CARD_TEXT_KEYS = ("title_en", "title_zh", "title_zh_hk", "title", "title_hk")
_CARD_NO_LINE_START = frozenset(
    "。，、．·！？；：」』）)》】〉”’…—～％‰°℃"
    ",.;:!?)]}%\"'"
)
_CARD_NO_LINE_END = frozenset("「『（(《〈【〔“‘[{")
_CARD_BRACKET_CLOSE = {
    "「": "」",
    "『": "』",
    "（": "）",
    "(": ")",
    "《": "》",
    "〈": "〉",
    "【": "】",
    "〔": "〕",
    "“": "”",
    "‘": "’",
    "[": "]",
    "{": "}",
}
_CARD_BREAK_AFTER = frozenset("，、；：。！？,.!?;:")
_CARD_COMPOUNDS = frozenset({
    "作息", "寺院", "喝茶", "笔记", "筆記", "长坐", "長坐", "保持", "清醒",
    "禅寺", "禪寺", "修行", "日程", "茶礼", "茶禮", "清规", "清規",
    "咖啡", "品鉴", "品鑒", "品茶", "风味", "風味", "一起", "时间", "時間",
    "大众", "大眾", "共同", "为了", "為了", "为什么", "為什麼",
    "进入", "進入", "走入", "写进", "寫進", "咖啡馆", "咖啡館", "咖啡室",
    "长时间", "長時間", "大家", "不是", "要解决", "要解決",
})


def split_card_text(text: str) -> tuple[str, str]:
    """First non-empty line is the headline; remaining lines are the body."""
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    if not lines:
        return "", ""
    return lines[0], "\n".join(lines[1:])


def card_list(beat: dict) -> list | None:
    """Return the raw ``cards`` value, or None when the beat omits cards."""
    if "cards" not in (beat or {}):
        return None
    return (beat or {}).get("cards")


def resolved_cards(beat: dict, lang: str) -> list[dict[str, str]]:
    """Localized headline and body for each card, using svg_reveal title fallback."""
    raw = card_list(beat)
    if not isinstance(raw, list):
        return []
    found: list[dict[str, str]] = []
    for item in raw:
        text = svg_title(item, lang) if isinstance(item, dict) else ""
        headline, body = split_card_text(text)
        found.append({"text": text, "headline": headline, "body": body})
    return found


def card_cache_payload(beat: dict) -> list[dict[str, str]] | None:
    """Stable card fields for the cache key. None when ``cards`` is omitted."""
    raw = card_list(beat)
    if raw is None:
        return None
    if not isinstance(raw, list):
        return []
    payload: list[dict[str, str]] = []
    for item in raw:
        row: dict[str, str] = {}
        if isinstance(item, dict):
            for key in _CARD_TEXT_KEYS:
                value = item.get(key)
                if value is None:
                    continue
                text = str(value).strip()
                if text:
                    row[key] = text
        payload.append(row)
    return payload


def card_body_source_lines(text: str) -> list[str]:
    """Authored body lines. Blank lines are dropped; order is kept."""
    return [line.strip() for line in str(text or "").splitlines() if line.strip()]


def card_bullet_marker(line: str) -> str:
    """Return the bullet prefix, including its trailing space, or empty."""
    raw = str(line or "").lstrip()
    for prefix in ("• ", "- ", "– ", "* "):
        if raw.startswith(prefix):
            return prefix
    if raw.startswith("•"):
        return "• "
    return ""


def card_bullet_glyph(marker: str) -> str:
    """Visible bullet character without the authored trailing space."""
    raw = str(marker or "").strip()
    return raw[:1] if raw else ""


def card_bullet_hang_width(width_of: Any) -> float:
    """Width reserved for a bullet plus a visible gap before the words."""
    bullet = float(width_of("•"))
    gap = max(bullet * 0.95, float(width_of("n")) * 0.55)
    return bullet + gap


def strip_dangling_middle_dot(line: str) -> str:
    """Drop a leftover middle-dot separator at either end of a wrapped line."""
    text = str(line or "").strip()
    while text.endswith("·"):
        text = text[:-1].rstrip()
    while text.startswith("·"):
        text = text[1:].lstrip()
    return text


def wrap_svg_card_keyword_lines(text: str, cap: float, width_of: Any) -> list[str]:
    """Wrap a keyword line on `` · `` boundaries and never leave a dangling dot."""
    raw = str(text or "").strip()
    if not raw:
        return []
    if "·" not in raw:
        return wrap_svg_card_lines(raw, cap, width_of)
    parts = [part.strip() for part in raw.split("·") if part.strip()]
    if not parts:
        return [strip_dangling_middle_dot(raw) or raw]
    measure = _cached_width(width_of)
    lines: list[str] = []
    current = ""
    for part in parts:
        trial = part if not current else f"{current} · {part}"
        if not current or float(measure(trial)) <= float(cap) + 1e-6:
            current = trial
            continue
        if current:
            lines.append(current)
        if float(measure(part)) > float(cap) + 1e-6:
            wrapped = wrap_svg_card_lines(part, cap, width_of) or [part]
            lines.extend(wrapped[:-1])
            current = wrapped[-1]
        else:
            current = part
    if current:
        lines.append(current)
    cleaned = [strip_dangling_middle_dot(line) for line in lines]
    return [line for line in cleaned if line] or [strip_dangling_middle_dot(raw) or raw]


def card_text_is_cjk_heavy(text: str) -> bool:
    chars = [ch for ch in str(text or "") if not ch.isspace()]
    if not chars:
        return False
    return sum(1 for ch in chars if "\u4e00" <= ch <= "\u9fff") * 3 >= len(chars)


def _card_latin_or_digit(ch: str) -> bool:
    return bool(ch) and ch.isascii() and (ch.isalnum() or ch in ".,%'-")


def card_cjk_tokens(
    text: str,
    max_width: float | None = None,
    width_of: Any = None,
) -> list[str]:
    """Wrap tokens that keep closing punctuation off the start of a line.

    Short quoted spans stay one token. When ``max_width`` and ``width_of`` are
    set, a quoted span wider than the line cap is tokenized inside the quotes
    so a long sentence can wrap. Opening marks still cannot end a line, and
    closing marks still cannot start one.
    """
    raw: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            j = i + 1
            while j < n and text[j].isspace():
                j += 1
            raw.append(text[i:j])
            i = j
            continue
        closer = _CARD_BRACKET_CLOSE.get(ch)
        if closer:
            j = text.find(closer, i + 1)
            if j != -1:
                span = text[i : j + 1]
                too_wide = False
                if max_width is not None and width_of is not None:
                    too_wide = float(width_of(span)) > float(max_width) + 1e-6
                if not too_wide:
                    raw.append(span)
                    i = j + 1
                    continue
        if _card_latin_or_digit(ch):
            j = i + 1
            while j < n and _card_latin_or_digit(text[j]):
                j += 1
            raw.append(text[i:j])
            i = j
            continue
        matched = ""
        for length in (3, 2):
            piece = text[i : i + length]
            if piece in _CARD_COMPOUNDS:
                matched = piece
                break
        if matched:
            raw.append(matched)
            i += len(matched)
            continue
        raw.append(ch)
        i += 1
    tokens: list[str] = []
    pending_open = ""
    for tok in raw:
        if tok.isspace():
            if tokens:
                tokens[-1] += tok
            continue
        if tok and all(mark in _CARD_NO_LINE_START for mark in tok):
            if tokens:
                tokens[-1] += tok
            elif pending_open:
                pending_open += tok
            else:
                tokens.append(tok)
            continue
        if tok in _CARD_NO_LINE_END:
            pending_open += tok
            continue
        tokens.append(pending_open + tok)
        pending_open = ""
    if pending_open:
        if tokens:
            tokens[-1] += pending_open
        else:
            tokens.append(pending_open)
    return tokens


def _cached_width(width_of: Any) -> Any:
    cache: dict[str, float] = {}

    def measure(sample: str) -> float:
        if sample not in cache:
            cache[sample] = float(width_of(sample))
        return cache[sample]

    return measure


def _greedy_card_tokens(tokens: list[str], cap: float, width_of: Any) -> list[str]:
    lines: list[str] = []
    current = ""
    for tok in tokens:
        trial = tok if not current else current + tok
        if not current or float(width_of(trial)) <= cap:
            current = trial
        else:
            lines.append(current)
            current = tok
    if current:
        lines.append(current)
    return lines


def _balance_card_tokens(tokens: list[str], line_count: int, cap: float, width_of: Any) -> list[str]:
    n = len(tokens)
    if n == 0 or line_count <= 1:
        joined = "".join(tokens).strip()
        return [joined] if joined else []
    prefix = [""]
    prefix_w = [0.0]
    for tok in tokens:
        prefix.append(prefix[-1] + tok)
        prefix_w.append(prefix_w[-1] + float(width_of(tok)))
    target = prefix_w[-1] / float(line_count)
    inf = 1e18
    best = [[inf] * (n + 1) for _ in range(line_count + 1)]
    prev = [[-1] * (n + 1) for _ in range(line_count + 1)]
    best[0][0] = 0.0
    for used in range(1, line_count + 1):
        for end in range(1, n + 1):
            for start in range(used - 1, end):
                if best[used - 1][start] >= inf:
                    continue
                width = prefix_w[end] - prefix_w[start]
                if width > cap + 1e-6 and end - start > 1:
                    continue
                cost = (width - target) ** 2
                stripped = prefix[end][len(prefix[start]) :].rstrip()
                if stripped and stripped[-1] in _CARD_BREAK_AFTER:
                    cost -= 1.50 * (target ** 2)
                if used == line_count and end == n:
                    content = [tok for tok in tokens[start:end] if tok.strip()]
                    visible = "".join(content)
                    cjk_chars = [ch for ch in visible if "\u4e00" <= ch <= "\u9fff"]
                    if n >= 2 and (len(content) < 2 or len(cjk_chars) < 2):
                        cost += 8.0 * (target ** 2)
                total = best[used - 1][start] + cost
                if total < best[used][end]:
                    best[used][end] = total
                    prev[used][end] = start
    if best[line_count][n] >= inf:
        return []
    lines: list[str] = []
    end = n
    for used in range(line_count, 0, -1):
        start = prev[used][end]
        if start < 0:
            return []
        piece = prefix[end][len(prefix[start]) :].strip()
        if piece:
            lines.append(piece)
        end = start
    lines.reverse()
    return lines


def wrap_svg_card_lines(text: str, cap: float, width_of: Any, cjk_heavy: bool | None = None) -> list[str]:
    """Wrap a card headline or body. CJK uses kinsoku and balanced breaks."""
    raw = str(text or "").strip()
    if not raw:
        return []
    measure = _cached_width(width_of)
    if cjk_heavy is None:
        cjk_heavy = card_text_is_cjk_heavy(raw)
    if not cjk_heavy:
        tokens = raw.split(" ")
        lines: list[str] = []
        current = ""
        for token in tokens:
            trial = token if not current else current + " " + token
            if not current or float(measure(trial)) <= cap:
                current = trial
            else:
                lines.append(current)
                current = token
        if current:
            lines.append(current)
        return lines or [raw]
    tokens = card_cjk_tokens(raw, max_width=cap, width_of=measure)
    if not tokens:
        return [raw]
    if float(measure(raw)) <= cap:
        return [raw]
    greedy = _greedy_card_tokens(tokens, cap, measure)
    balanced = _balance_card_tokens(tokens, max(1, len(greedy)), cap, measure)
    chosen = balanced or greedy
    if chosen and any(float(measure(line)) > cap + 0.02 and len(line) > 1 for line in chosen):
        chosen = greedy
    return [line for line in chosen if line] or [raw]


def wrap_svg_card_body_lines(
    text: str,
    cap: float,
    width_of: Any,
    cjk_heavy: bool | None = None,
) -> list[tuple[str, str, bool]]:
    """Wrap a card body, keeping authored lines and bullet hanging indents.

    Each item is ``(marker, text, continuation)``. A single plain paragraph
    keeps the ordinary card wrap. Multi-line keywords and lines starting with
    ``• `` or ``- `` stay on their own rows.
    """
    source = card_body_source_lines(text)
    if not source:
        return []
    plain = len(source) == 1 and not card_bullet_marker(source[0])
    if plain:
        if "·" in source[0]:
            wrapped = wrap_svg_card_keyword_lines(source[0], cap, width_of)
        else:
            wrapped = wrap_svg_card_lines(source[0], cap, width_of, cjk_heavy=cjk_heavy)
        return [("", strip_dangling_middle_dot(line) or line, False) for line in wrapped]
    rows: list[tuple[str, str, bool]] = []
    measure = _cached_width(width_of)
    for item in source:
        marker = card_bullet_marker(item)
        content = item[len(marker):].strip() if marker else item
        if marker and item.startswith("•") and not item.startswith("• "):
            content = item[1:].strip()
        hang = card_bullet_hang_width(measure) if marker else 0.0
        inner = max(0.2, float(cap) - hang)
        heavy = card_text_is_cjk_heavy(content) if cjk_heavy is None else cjk_heavy
        if "·" in content:
            wrapped = wrap_svg_card_keyword_lines(content, inner, width_of) or [content or " "]
        else:
            wrapped = wrap_svg_card_lines(content, inner, width_of, cjk_heavy=heavy) or [content or " "]
        for index, piece in enumerate(wrapped):
            rows.append((marker, strip_dangling_middle_dot(piece) or piece, index > 0))
    return rows


def card_problems(beat: dict) -> list[str]:
    """Validate optional per-stage cards. Empty when ``cards`` is omitted."""
    raw = card_list(beat)
    if raw is None:
        return []
    problems: list[str] = []
    steps = narration_steps(beat)
    if not isinstance(raw, list):
        return ["svg_reveal cards must be a list, one entry per narration stage."]
    if len(raw) != steps:
        problems.append(
            f"svg_reveal cards must match the narration stage count ({steps}), not {len(raw)}."
        )
    for index, item in enumerate(raw, start=1):
        where = f"svg_reveal cards[{index}]"
        if not isinstance(item, dict):
            problems.append(f"{where} must be a mapping with title_en, title_zh, or title_zh_hk.")
            continue
        unknown = [
            str(key)
            for key in item
            if str(key) not in _CARD_TEXT_KEYS
        ]
        if unknown:
            problems.append(
                f"{where} uses still-image title fields only; unexpected {', '.join(unknown)}."
            )
        texts = []
        malformed = False
        for key in _CARD_TEXT_KEYS:
            if key not in item or item.get(key) is None:
                continue
            value = item.get(key)
            if not isinstance(value, str):
                problems.append(f"{where} {key} must be a string.")
                malformed = True
                continue
            if value.strip():
                texts.append(value)
        if malformed:
            continue
        if not texts:
            problems.append(
                f"{where} needs title_en, title_zh, or title_zh_hk (title / title_hk also work)."
            )
            continue
        for lang, label in (("en", "English"), ("zh", "简体"), ("zh_hk", "Cantonese")):
            headline, _body = split_card_text(svg_title(item, lang))
            if not headline:
                problems.append(f"{where} needs a {label} headline on the first line.")
                break
    return problems


def normalize_svg_relpath(raw: Any) -> tuple[str, list[str]]:
    """Return a POSIX repo-relative path, or validation problems."""
    problems: list[str] = []
    if raw is None or str(raw).strip() == "":
        return "", ["svg_reveal needs svg, a repo-relative POSIX path to a .svg file."]
    text = str(raw).strip()
    if "\\" in text:
        problems.append("svg must be a repo-relative POSIX path using '/' separators.")
    if text.startswith("/") or text.startswith("~") or re.match(r"^[A-Za-z]:", text):
        problems.append("svg must be a repo-relative POSIX path, not an absolute path.")
    parts = [part for part in text.split("/") if part not in {"", "."}]
    if any(part == ".." for part in parts) or text.startswith(".."):
        problems.append("svg path must not contain '..' segments.")
    if not text.lower().endswith(_SVG_SUFFIX):
        problems.append("svg must use a .svg extension.")
    normalized = "/".join(parts)
    return normalized, problems


def resolve_svg_path(raw: Any, root: Path | None = None) -> tuple[Path | None, str, list[str]]:
    """Resolve ``svg`` under the repository root. Rejects escapes and missing files."""
    normalized, problems = normalize_svg_relpath(raw)
    if problems:
        return None, normalized, problems
    base = (root or repo_root()).resolve()
    candidate = base / normalized
    try:
        resolved = candidate.resolve()
        resolved.relative_to(base)
    except (OSError, RuntimeError, ValueError):
        return None, normalized, ["svg path escapes the repository root."]
    if not resolved.is_file():
        return None, normalized, [f"svg file is missing: {normalized}."]
    if resolved.suffix.lower() != _SVG_SUFFIX:
        return None, normalized, ["svg must use a .svg extension."]
    return resolved, normalized, []


def _href_problem(value: str) -> str | None:
    text = str(value or "").strip()
    if not text or text.startswith("#"):
        return None
    lowered = text.lower()
    if lowered.startswith(("http://", "https://", "file:", "data:", "javascript:")):
        return f"svg rejects external href {text!r}."
    if "://" in text or text.startswith("/") or text.startswith("\\"):
        return f"svg rejects external href {text!r}."
    return f"svg rejects external href {text!r}."


def _walk_svg(element: ET.Element, problems: list[str], group_ids: set[str], drawables: list[dict[str, Any]], inherited: dict[str, str], inside_skip: bool) -> None:
    name = _local_name(element.tag)
    attrs = _attr_map(element)
    style = dict(inherited)
    for key in ("stroke-linecap", "stroke-linejoin", "stroke-width", "stroke", "fill"):
        if key in attrs and attrs[key]:
            style[key] = attrs[key]
    if name in _UNSUPPORTED_TAGS:
        if name == "text":
            problems.append("svg rejects unoutlined <text>; convert lettering to paths.")
        else:
            problems.append(f"svg rejects unsupported <{name}> elements.")
    for key, value in list(element.attrib.items()):
        local = str(key)
        if local.startswith("{http://www.w3.org/1999/xlink}"):
            local_name = "xlink:href"
        else:
            local_name = local.split("}", 1)[-1].lower() if "}" in local else local.lower()
        if local_name in _HREF_KEYS or local_name.endswith("href"):
            issue = _href_problem(str(value))
            if issue:
                problems.append(issue)
    skip_here = inside_skip or name in _SKIP_CONTAINERS
    if name == "g":
        gid = str(element.attrib.get("id") or "").strip()
        if gid:
            group_ids.add(gid)
    if not skip_here and name in _DRAWABLE_TAGS:
        drawables.append({
            "tag": name,
            "stroke_width": style.get("stroke-width") or "1",
            "linecap": (style.get("stroke-linecap") or "butt").lower(),
            "linejoin": (style.get("stroke-linejoin") or "miter").lower(),
            "ancestors": [],
        })
    child_skip = skip_here
    for child in list(element):
        before = len(drawables)
        _walk_svg(child, problems, group_ids, drawables, style, child_skip)
        if name == "g":
            gid = str(element.attrib.get("id") or "").strip()
            if gid:
                for item in drawables[before:]:
                    item["ancestors"].append(gid)


def parse_svg_document(path: Path) -> tuple[ET.Element | None, list[str], set[str], list[dict[str, Any]]]:
    """Parse SVG XML with XXE and unsupported-element guards. Does not import Manim."""
    problems: list[str] = []
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return None, [f"svg file could not be read: {exc}."], set(), []
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return None, ["svg file must be UTF-8 XML."], set(), []
    upper = text.upper()
    for marker in _UNSAFE_MARKERS:
        if marker.upper() in upper:
            problems.append("svg rejects <!DOCTYPE> and <!ENTITY> declarations (XXE protection).")
            break
    if problems:
        return None, problems, set(), []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        return None, [f"svg XML is not well-formed: {exc}."], set(), []
    if _local_name(root.tag) != "svg":
        return None, ["svg root element must be <svg>."], set(), []
    group_ids: set[str] = set()
    drawables: list[dict[str, Any]] = []
    _walk_svg(root, problems, group_ids, drawables, {}, False)
    # Deduplicate while keeping order.
    unique: list[str] = []
    seen: set[str] = set()
    for row in problems:
        if row not in seen:
            unique.append(row)
            seen.add(row)
    return root, unique, group_ids, drawables


def svg_viewbox_size(root: ET.Element | None) -> tuple[float, float]:
    """Width and height from viewBox, else width/height attributes."""
    if root is None:
        return 1.0, 1.0
    view = str(root.attrib.get("viewBox") or root.attrib.get("viewbox") or "").replace(",", " ").split()
    if len(view) == 4:
        try:
            width = float(view[2])
            height = float(view[3])
            if width > 0 and height > 0:
                return width, height
        except ValueError:
            pass
    def _length(raw: str) -> float | None:
        text = str(raw or "").strip().lower().replace("px", "")
        try:
            value = float(text)
        except ValueError:
            return None
        return value if value > 0 else None
    attr_w = _length(str(root.attrib.get("width") or ""))
    attr_h = _length(str(root.attrib.get("height") or ""))
    return float(attr_w or 1.0), float(attr_h or 1.0)


def top_level_reveal_units(root: ET.Element | None) -> list[str]:
    """Top-level group ids, or synthetic ids for ungrouped shapes."""
    if root is None:
        return []
    units: list[str] = []
    unnamed = 0
    for child in list(root):
        name = _local_name(child.tag)
        if name in _SKIP_CONTAINERS:
            continue
        if name == "g":
            gid = str(child.attrib.get("id") or "").strip()
            if not gid:
                unnamed += 1
                gid = f"__auto_g{unnamed}"
            units.append(gid)
        elif name in _DRAWABLE_TAGS:
            unnamed += 1
            units.append(f"__auto_s{unnamed}")
    return units


def stage_ids_for_beat(beat: dict, root: ET.Element | None) -> list[str]:
    raw = (beat or {}).get("stages")
    if isinstance(raw, list) and raw:
        return [str(item).strip() for item in raw]
    return top_level_reveal_units(root)


def drawable_stage_indexes(
    drawables: list[dict[str, Any]],
    stage_ids: list[str],
    root: ET.Element | None,
    *,
    explicit: bool | None = None,
) -> list[list[int]]:
    """Map each stage id to drawable indexes in document order."""
    buckets: list[list[int]] = [[] for _ in stage_ids]
    if explicit is None:
        explicit = bool(stage_ids) and not all(str(item).startswith("__auto_") for item in stage_ids)
    if explicit:
        index_of = {name: i for i, name in enumerate(stage_ids)}
        for i, item in enumerate(drawables):
            owners = [name for name in item.get("ancestors") or [] if name in index_of]
            if owners:
                buckets[index_of[owners[-1]]].append(i)
        return buckets
    units = top_level_reveal_units(root)
    if not units:
        if drawables and stage_ids:
            buckets[0] = list(range(len(drawables)))
        return buckets
    # Spread top-level units across the requested stage count.
    n = max(1, len(stage_ids))
    assignment: dict[str, int] = {}
    for i, unit in enumerate(units):
        assignment[unit] = min(n - 1, (i * n) // max(len(units), 1))
    # Rebuild ancestor names for unnamed top-level groups using the same synthetic ids.
    unnamed_g = 0
    unnamed_s = 0
    child_units: list[tuple[ET.Element, str]] = []
    if root is not None:
        for child in list(root):
            name = _local_name(child.tag)
            if name in _SKIP_CONTAINERS:
                continue
            if name == "g":
                gid = str(child.attrib.get("id") or "").strip()
                if not gid:
                    unnamed_g += 1
                    gid = f"__auto_g{unnamed_g}"
                child_units.append((child, gid))
            elif name in _DRAWABLE_TAGS:
                unnamed_s += 1
                child_units.append((child, f"__auto_s{unnamed_s}"))
    # Walk drawables in order and assign by nearest top-level unit.
    drawable_i = 0
    for child, unit in child_units:
        count = _count_drawables(child)
        stage = assignment.get(unit, 0)
        for _ in range(count):
            if drawable_i < len(drawables):
                buckets[stage].append(drawable_i)
                drawable_i += 1
    while drawable_i < len(drawables):
        buckets[-1].append(drawable_i)
        drawable_i += 1
    return buckets


def _count_drawables(element: ET.Element) -> int:
    name = _local_name(element.tag)
    if name in _SKIP_CONTAINERS:
        return 0
    total = 1 if name in _DRAWABLE_TAGS else 0
    for child in list(element):
        total += _count_drawables(child)
    return total


def stage_indexes_for_beat(beat: dict, root: ET.Element | None, drawables: list[dict[str, Any]]) -> list[list[int]]:
    """Drawable indexes for each narration step."""
    steps = narration_steps(beat)
    explicit = stage_list(beat)
    if explicit:
        buckets = drawable_stage_indexes(drawables, explicit, root, explicit=True)
        if len(buckets) < steps:
            buckets.extend([[] for _ in range(steps - len(buckets))])
        return buckets[:steps]
    auto_ids = [f"__auto_step{i}" for i in range(steps)]
    return drawable_stage_indexes(drawables, auto_ids, root, explicit=False)


def reveal_mode(beat: dict) -> str:
    raw = str((beat or {}).get("reveal") or "write").strip().lower() or "write"
    return raw


def stage_list(beat: dict) -> list[str] | None:
    raw = (beat or {}).get("stages")
    if raw is None:
        return None
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw]


def choreography_present(beat: dict) -> bool:
    """True when any opt-in choreography field is authored on the beat."""
    beat = beat or {}
    return any(key in beat for key in _CHOREO_KEYS)


def _token(raw: Any, default: str = "") -> str:
    if raw is None:
        return default
    text = str(raw).strip().lower()
    return text or default


def focus_mode(beat: dict) -> str:
    if "focus" not in (beat or {}):
        return "none"
    return _token((beat or {}).get("focus"), "none")


def restore_all_on_last_flag(beat: dict) -> bool:
    return bool((beat or {}).get("restore_all_on_last") is True)


def _authored_stage_move(item: Any) -> dict[str, str]:
    if not isinstance(item, dict):
        return {}
    row: dict[str, str] = {}
    if "move" in item and item.get("move") is not None:
        row["move"] = _token(item.get("move"))
    if "morph_from" in item and item.get("morph_from") is not None:
        row["morph_from"] = str(item.get("morph_from") or "").strip()
    if "zoom" in item and item.get("zoom") is not None:
        row["zoom"] = _token(item.get("zoom"))
    if "hold" in item and item.get("hold") is not None:
        row["hold"] = _token(item.get("hold"))
    return row


def stage_moves_cache_payload(beat: dict) -> list[dict[str, str]] | None:
    """Authored stage_moves for the cache key. None when the field is omitted."""
    if "stage_moves" not in (beat or {}):
        return None
    raw = (beat or {}).get("stage_moves")
    if not isinstance(raw, list):
        return []
    return [_authored_stage_move(item) for item in raw]


def resolved_stage_moves(beat: dict) -> list[dict[str, str]]:
    """Per-stage entrance, morph, zoom, and hold with reveal-mode defaults."""
    beat = beat or {}
    steps = narration_steps(beat)
    default_move = reveal_mode(beat) if reveal_mode(beat) in _REVEAL_MODES else "write"
    raw = beat.get("stage_moves")
    rows = raw if isinstance(raw, list) else []
    resolved: list[dict[str, str]] = []
    for index in range(steps):
        authored = _authored_stage_move(rows[index]) if index < len(rows) else {}
        move = authored.get("move") or default_move
        if move not in _STAGE_MOVE_KINDS:
            move = default_move
        zoom = authored.get("zoom") or "none"
        if zoom not in _ZOOM_MODES:
            zoom = "none"
        hold = authored.get("hold") or "none"
        if hold not in _HOLD_MODES:
            hold = "none"
        entry = {"move": move, "zoom": zoom, "hold": hold}
        morph = authored.get("morph_from") or ""
        if morph:
            entry["morph_from"] = morph
        resolved.append(entry)
    return resolved


def choreography_labels(beat: dict) -> dict[str, Any]:
    """Resolved choreography for Manim labels. Empty when every field is omitted."""
    if not choreography_present(beat):
        return {}
    labels: dict[str, Any] = {}
    if "focus" in (beat or {}):
        mode = focus_mode(beat)
        labels["focus"] = mode if mode in _FOCUS_MODES else "none"
    if "restore_all_on_last" in (beat or {}):
        labels["restore_all_on_last"] = restore_all_on_last_flag(beat)
    if "stage_moves" in (beat or {}) or choreography_present(beat):
        labels["stage_moves"] = resolved_stage_moves(beat)
    if "focus" not in labels:
        labels["focus"] = "none"
    if "restore_all_on_last" not in labels:
        labels["restore_all_on_last"] = False
    return labels


def choreography_cache_payload(beat: dict) -> dict[str, Any]:
    """Opt-in cache fields. Empty when the beat authors no choreography keys."""
    beat = beat or {}
    payload: dict[str, Any] = {}
    if "focus" in beat:
        mode = focus_mode(beat)
        payload["focus"] = mode if mode in _FOCUS_MODES else _token(beat.get("focus"), "none")
    if "restore_all_on_last" in beat:
        value = beat.get("restore_all_on_last")
        payload["restore_all_on_last"] = value if isinstance(value, bool) else value
    moves = stage_moves_cache_payload(beat)
    if moves is not None:
        payload["stage_moves"] = moves
    return payload


def choreography_problems(beat: dict, stage_ids: list[str] | None = None) -> list[str]:
    """Validate opt-in svg_reveal choreography. Empty when every field is omitted."""
    beat = beat or {}
    if not choreography_present(beat):
        return []
    problems: list[str] = []
    steps = narration_steps(beat)
    if "focus" in beat:
        raw = beat.get("focus")
        if not isinstance(raw, str) or _token(raw) not in _FOCUS_MODES:
            problems.append('svg_reveal focus must be "none" or "dim_previous".')
    if "restore_all_on_last" in beat:
        flag = beat.get("restore_all_on_last")
        if not isinstance(flag, bool):
            problems.append("svg_reveal restore_all_on_last must be a boolean.")
        elif flag and focus_mode(beat) != "dim_previous":
            problems.append(
                'svg_reveal restore_all_on_last needs focus: "dim_previous".'
            )
    raw_moves = beat.get("stage_moves") if "stage_moves" in beat else None
    if "stage_moves" in beat:
        if not isinstance(raw_moves, list):
            problems.append("svg_reveal stage_moves must be a list, one mapping per narration stage.")
            raw_moves = []
        elif len(raw_moves) != steps:
            problems.append(
                f"svg_reveal stage_moves must match the narration stage count ({steps}), not {len(raw_moves)}."
            )
    ids = [str(item).strip() for item in (stage_ids or stage_list(beat) or []) if str(item).strip()]
    consumed: set[str] = set()
    if isinstance(raw_moves, list):
        for index, item in enumerate(raw_moves, start=1):
            where = f"svg_reveal stage_moves[{index}]"
            if not isinstance(item, dict):
                problems.append(f"{where} must be a mapping.")
                continue
            unknown = [str(key) for key in item if str(key) not in _STAGE_MOVE_KEYS]
            if unknown:
                problems.append(f"{where} has unexpected {', '.join(unknown)}.")
            if "move" in item and item.get("move") is not None:
                if not isinstance(item.get("move"), str) or _token(item.get("move")) not in _STAGE_MOVE_KINDS:
                    problems.append(
                        f'{where} move must be "write", "fade", "grow", "slide_up", '
                        '"slide_left", "slide_right", or "trace".'
                    )
            if "zoom" in item and item.get("zoom") is not None:
                if not isinstance(item.get("zoom"), str) or _token(item.get("zoom")) not in _ZOOM_MODES:
                    problems.append(f'{where} zoom must be "none", "focus", or "reset".')
            if "hold" in item and item.get("hold") is not None:
                if not isinstance(item.get("hold"), str) or _token(item.get("hold")) not in _HOLD_MODES:
                    problems.append(f'{where} hold must be "none", "pulse", "float", or "indicate".')
            if "morph_from" not in item or item.get("morph_from") is None:
                continue
            morph = item.get("morph_from")
            if not isinstance(morph, str) or not str(morph).strip():
                problems.append(f"{where} morph_from must be a stage id string.")
                continue
            morph_id = str(morph).strip()
            explicit = stage_list(beat)
            if explicit is None:
                problems.append(f"{where} morph_from needs an explicit stages list.")
                continue
            if morph_id not in ids:
                problems.append(f"{where} morph_from {morph_id!r} must exist in stages.")
                continue
            prev_index = ids.index(morph_id)
            current_index = index - 1
            if prev_index >= current_index:
                problems.append(
                    f"{where} morph_from {morph_id!r} must name a stage that appears strictly before this stage."
                )
                continue
            if morph_id in consumed:
                problems.append(
                    f"{where} morph_from {morph_id!r} is already consumed by an earlier morph."
                )
                continue
            consumed.add(morph_id)
            move = _token(item.get("move")) if item.get("move") is not None else ""
            if move == "trace":
                problems.append(f"{where} cannot combine morph_from with move: trace.")
    return problems


def _box_tuple(box: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    left, right, bot, top = (float(box[0]), float(box[1]), float(box[2]), float(box[3]))
    if right < left:
        left, right = right, left
    if top < bot:
        bot, top = top, bot
    return left, right, bot, top


def focus_zoom_plan(
    stage_box: tuple[float, float, float, float],
    picture_center: tuple[float, float],
    band: tuple[float, float, float, float],
    *,
    fill_frac: float = _FOCUS_FILL,
    max_scale: float = _FOCUS_MAX_SCALE,
    pad: float = _FOCUS_PAD,
) -> dict[str, float]:
    """Scale and shift that keep the active stage box inside the center band."""
    sl, sr, sb, st = _box_tuple(stage_box)
    bl, br, bb, bt = _box_tuple(band)
    inner_l = bl + pad
    inner_r = br - pad
    inner_b = bb + pad
    inner_t = bt - pad
    if inner_r <= inner_l:
        inner_l, inner_r = bl, br
    if inner_t <= inner_b:
        inner_b, inner_t = bb, bt
    sw = max(sr - sl, 1e-6)
    sh = max(st - sb, 1e-6)
    inner_w = max(inner_r - inner_l, 1e-6)
    inner_h = max(inner_t - inner_b, 1e-6)
    fit = min(inner_w / sw, inner_h / sh)
    target = min((fill_frac * inner_w) / sw, (fill_frac * inner_h) / sh)
    if fit < 1.0:
        scale = fit
    else:
        scale = min(max_scale, fit, max(1.0, target))
    scale = max(0.15, float(scale))
    pcx, pcy = float(picture_center[0]), float(picture_center[1])
    scx = (sl + sr) / 2.0
    scy = (sb + st) / 2.0
    ncx = pcx + scale * (scx - pcx)
    ncy = pcy + scale * (scy - pcy)
    nsw = sw * scale
    nsh = sh * scale
    dx = ((inner_l + inner_r) / 2.0) - ncx
    dy = ((inner_b + inner_t) / 2.0) - ncy
    new_l = ncx + dx - nsw / 2.0
    new_r = ncx + dx + nsw / 2.0
    new_b = ncy + dy - nsh / 2.0
    new_t = ncy + dy + nsh / 2.0
    if new_l < inner_l:
        dx += inner_l - new_l
        new_l = ncx + dx - nsw / 2.0
        new_r = ncx + dx + nsw / 2.0
    if new_r > inner_r:
        dx -= new_r - inner_r
    if new_b < inner_b:
        dy += inner_b - new_b
        new_b = ncy + dy - nsh / 2.0
        new_t = ncy + dy + nsh / 2.0
    if new_t > inner_t:
        dy -= new_t - inner_t
    return {"scale": scale, "dx": dx, "dy": dy}


def apply_focus_zoom_box(
    stage_box: tuple[float, float, float, float],
    picture_center: tuple[float, float],
    plan: dict[str, float],
) -> tuple[float, float, float, float]:
    """Stage box after scaling around the picture center, then shifting."""
    sl, sr, sb, st = _box_tuple(stage_box)
    scale = float(plan.get("scale") or 1.0)
    dx = float(plan.get("dx") or 0.0)
    dy = float(plan.get("dy") or 0.0)
    pcx, pcy = float(picture_center[0]), float(picture_center[1])

    def mapped(x: float, y: float) -> tuple[float, float]:
        return pcx + scale * (x - pcx) + dx, pcy + scale * (y - pcy) + dy

    left, bot = mapped(sl, sb)
    right, top = mapped(sr, st)
    return _box_tuple((left, right, bot, top))


def float_shift_limit(
    stage_box: tuple[float, float, float, float],
    band: tuple[float, float, float, float],
    *,
    desired: float = _FLOAT_DESIRED,
    pad: float = 0.06,
) -> float:
    """Largest vertical bob that keeps the stage box inside the center band."""
    _sl, _sr, sb, st = _box_tuple(stage_box)
    _bl, _br, bb, bt = _box_tuple(band)
    up_room = (bt - pad) - st
    down_room = sb - (bb + pad)
    room = min(up_room, down_room)
    if room <= 0:
        return 0.0
    return max(0.0, min(float(desired), float(room)))


def pulse_scale_cap(
    stage_box: tuple[float, float, float, float],
    band: tuple[float, float, float, float],
    *,
    desired: float = _PULSE_SCALE,
    pad: float = 0.06,
) -> float:
    """Pulse scale that keeps the grown stage box inside the center band."""
    sl, sr, sb, st = _box_tuple(stage_box)
    bl, br, bb, bt = _box_tuple(band)
    sw = max(sr - sl, 1e-6)
    sh = max(st - sb, 1e-6)
    cx = (sl + sr) / 2.0
    cy = (sb + st) / 2.0
    inner_l, inner_r = bl + pad, br - pad
    inner_b, inner_t = bb + pad, bt - pad
    max_w = min(cx - inner_l, inner_r - cx) * 2.0
    max_h = min(cy - inner_b, inner_t - cy) * 2.0
    cap = min(max_w / sw, max_h / sh) if max_w > 0 and max_h > 0 else 1.0
    if cap <= 1.0:
        return 1.0
    return max(1.0, min(float(desired), float(cap)))


def box_inside(
    inner: tuple[float, float, float, float],
    outer: tuple[float, float, float, float],
    pad: float = 0.0,
) -> bool:
    il, ir, ib, it = _box_tuple(inner)
    ol, orr, ob, ot = _box_tuple(outer)
    return (
        il + 1e-6 >= ol + pad
        and ir - 1e-6 <= orr - pad
        and ib + 1e-6 >= ob + pad
        and it - 1e-6 <= ot - pad
    )


def boxes_overlap_area(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
    gap: float = 0.0,
) -> bool:
    al, ar, ab, at = _box_tuple(a)
    bl, br, bb, bt = _box_tuple(b)
    return not (
        ar + gap <= bl
        or br + gap <= al
        or at + gap <= bb
        or bt + gap <= ab
    )


class SvgReveal(SceneKind):
    """Progressive reveal of a repo-relative SVG, one narration stage at a time."""

    name = "svg_reveal"
    steps = 1

    def step_count(self, beat: dict) -> int:
        return narration_steps(beat)

    def problems(self, beat: dict) -> list[str]:
        beat = beat or {}
        problems: list[str] = []
        steps = self.step_count(beat)
        if steps > _MAX_STEPS or str(beat.get(f"s{_MAX_STEPS + 1}_en") or "").strip():
            problems.append(f"svg_reveal supports at most {_MAX_STEPS} narration stages.")
        mode = reveal_mode(beat)
        if mode not in _REVEAL_MODES:
            problems.append('svg_reveal reveal must be "write" or "fade".')
        resolved, _normalized, path_problems = resolve_svg_path(beat.get("svg"))
        problems.extend(path_problems)
        root = None
        group_ids: set[str] = set()
        if resolved is not None:
            root, xml_problems, group_ids, drawables = parse_svg_document(resolved)
            problems.extend(xml_problems)
            if root is not None and not drawables and not xml_problems:
                problems.append("svg has no drawable shapes to reveal.")
        stages = stage_list(beat)
        if stages is not None:
            if not stages or any(not item for item in stages):
                problems.append("svg_reveal stages must be a list of <g id> names.")
            elif len(stages) != steps:
                problems.append(
                    f"svg_reveal stages must match the narration stage count ({steps}), not {len(stages)}."
                )
            missing = [item for item in stages if item not in group_ids]
            if missing and resolved is not None and root is not None:
                problems.append(
                    "svg_reveal stages must exist as <g id=\"...\"> in the SVG: "
                    + ", ".join(missing)
                    + "."
                )
        problems.extend(card_problems(beat))
        resolved_ids = stages if stages else stage_ids_for_beat(beat, root)
        problems.extend(choreography_problems(beat, resolved_ids))
        return problems

    def labels(self, beat: dict, lang: str) -> dict:
        beat = beat or {}
        resolved, normalized, _problems = resolve_svg_path(beat.get("svg"))
        root = None
        drawables: list[dict[str, Any]] = []
        if resolved is not None:
            root, _xml, _ids, drawables = parse_svg_document(resolved)
        stages = stage_ids_for_beat(beat, root)
        width, height = svg_viewbox_size(root)
        title = svg_title(beat, lang)
        indexes = stage_indexes_for_beat(beat, root, drawables)
        labels = {
            "title": title,
            "svg": normalized,
            "svg_path": str(resolved) if resolved is not None else "",
            "stages": stages,
            "stage_indexes": indexes,
            "reveal": reveal_mode(beat) if reveal_mode(beat) in _REVEAL_MODES else "write",
            "view_width": width,
            "view_height": height,
            "drawables": len(drawables),
            "steps": self.step_count(beat),
        }
        cards = resolved_cards(beat, lang)
        if card_list(beat) is not None and cards:
            labels["cards"] = cards
        labels.update(choreography_labels(beat))
        return labels

    def parameters(self, beat: dict) -> dict:
        beat = beat or {}
        resolved, normalized, _problems = resolve_svg_path(beat.get("svg"))
        fingerprint = file_fingerprint(resolved) if resolved is not None else {"path": Path(normalized or "missing.svg").name, "missing": True}
        stages = stage_list(beat)
        params: dict[str, Any] = {
            "svg": normalized,
            "svg_fingerprint": fingerprint,
            "reveal": reveal_mode(beat) if reveal_mode(beat) in _REVEAL_MODES else "write",
            "steps": self.step_count(beat),
        }
        if stages is not None:
            params["stages"] = stages
        title = str(beat.get("title") or beat.get("title_en") or "").strip()
        title_zh = str(beat.get("title_zh") or "").strip()
        title_hk = str(beat.get("title_hk") or beat.get("title_zh_hk") or "").strip()
        if title:
            params["title"] = title
        if title_zh:
            params["title_zh"] = title_zh
        if title_hk:
            params["title_hk"] = title_hk
        cards = card_cache_payload(beat)
        if cards is not None:
            params["cards"] = cards
        params.update(choreography_cache_payload(beat))
        return params
