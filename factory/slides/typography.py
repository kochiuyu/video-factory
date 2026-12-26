"""Font loading, mixed CJK/Latin painting, wrapping, and fitting."""

from __future__ import annotations

import os
import re
import threading
import unicodedata

from collections import OrderedDict
from functools import lru_cache as _lru_cache
from pathlib import Path
from typing import TypedDict, cast
from PIL import (
    ImageDraw,
    ImageFont,
)
from glyphs import (
    font_path_for_char,
    is_cjk,
    paints,
    sanitize,
)
from langs import (
    field,
    field_native,
)
from paths import (
    _font_env,
    active_font_overrides,
    cjk_bold,
    cjk_regular,
    latin_bold,
    latin_regular,
)
from slides.spec import (
    LIVE_DUAL as DUAL,
    LIVE_SCALE as SCALE,
    _SLIDE_LANG,
    _SLIDE_SECOND,
    frame_is_portrait,
    frame_scale,
    readable_floor,
)
from slides.fit import (
    _fit_sink,
    _record_landscape_fit,
    _record_layout_overflow,
    _secondary_role,
)


FONT_LATIN = latin_regular()
FONT_LATIN_B = latin_bold()
FONT_CJK = cjk_regular()
FONT_CJK_B = cjk_bold()


def _active_font_for(env_key: str, default: str) -> str:
    override = active_font_overrides().get(env_key)
    if override:
        return override
    env = os.environ.get(env_key)
    if env and Path(env).is_file():
        return env
    return default


def active_font_latin() -> str:
    return _active_font_for("VF_FONT_LATIN", FONT_LATIN)


def active_font_latin_bold() -> str:
    return _active_font_for("VF_FONT_LATIN_BOLD", FONT_LATIN_B)


def active_font_cjk() -> str:
    return _active_font_for("VF_FONT_CJK", FONT_CJK)


def active_font_cjk_bold() -> str:
    return _active_font_for("VF_FONT_CJK_BOLD", FONT_CJK_B)


def _measure_font_sig(bold: bool) -> tuple[str, str, str, str]:
    lat = active_font_latin_bold() if bold else active_font_latin()
    cjk = active_font_cjk_bold() if bold else active_font_cjk()
    return (lat, cjk, _font_env("VF_FONT_CJK_EXTRA") or "", _font_env("VF_FONTSDIR") or "")


_MEASURE_LOCK = threading.Lock()
_font_cache: dict = {}

# Bounded measurement caches. Keys are font identity/size + text, never the
# ImageDraw instance: Pillow textlength is a property of the face and cluster.
_MIXED_LEN_MAX = 4096
_ADVANCE_MAX = 8192
_WRAP_MAX = 2048
_TOKEN_MAX = 2048
_FACE_HAS_MAX = 2048
_MISS = object()
_MIXED_LEN_CACHE: OrderedDict[tuple, float] = OrderedDict()
_ADVANCE_CACHE: OrderedDict[tuple, float] = OrderedDict()
_WRAP_CACHE: OrderedDict[tuple, tuple[str, ...]] = OrderedDict()
_TOKEN_CACHE: OrderedDict[str, tuple[str, ...]] = OrderedDict()
_FACE_HAS_CACHE: OrderedDict[tuple, bool] = OrderedDict()
# Per-thread reusable probe so measurement never shares an ImageDraw across threads.
_PROBE_LOCAL = threading.local()


def _lru_get(cache: OrderedDict, key):
    with _MEASURE_LOCK:
        try:
            value = cache[key]
        except KeyError:
            return _MISS
        cache.move_to_end(key)
        return value


def _lru_put(cache: OrderedDict, key, value, maxsize: int) -> None:
    with _MEASURE_LOCK:
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > maxsize:
            cache.popitem(last=False)


def clear_measure_caches() -> None:
    """Drop wrap/measure caches. Tests use this to prove cache safety."""
    with _MEASURE_LOCK:
        _MIXED_LEN_CACHE.clear()
        _ADVANCE_CACHE.clear()
        _WRAP_CACHE.clear()
        _TOKEN_CACHE.clear()
        _FACE_HAS_CACHE.clear()


def measure_cache_sizes() -> dict[str, int]:
    with _MEASURE_LOCK:
        return {
            "mixed_length": len(_MIXED_LEN_CACHE),
            "advance": len(_ADVANCE_CACHE),
            "wrap": len(_WRAP_CACHE),
            "tokens": len(_TOKEN_CACHE),
            "face_has": len(_FACE_HAS_CACHE),
        }


def measure_cache_limits() -> dict[str, int]:
    return {
        "mixed_length": _MIXED_LEN_MAX,
        "advance": _ADVANCE_MAX,
        "wrap": _WRAP_MAX,
        "tokens": _TOKEN_MAX,
        "face_has": _FACE_HAS_MAX,
    }


def _probe_draw() -> ImageDraw.ImageDraw:
    probe = getattr(_PROBE_LOCAL, "draw", None)
    if probe is None:
        from PIL import Image

        probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        _PROBE_LOCAL.draw = probe
    return probe


def _advance(draw, shown: str, font) -> float:
    """Cluster advance, keyed by font identity + glyph text."""
    key = (id(font), shown)
    hit = _lru_get(_ADVANCE_CACHE, key)
    if hit is not _MISS:
        return float(hit)
    measurer = draw if draw is not None else _probe_draw()
    width = float(measurer.textlength(shown, font=font))
    _lru_put(_ADVANCE_CACHE, key, width, _ADVANCE_MAX)
    return width


def _font(path, size: int) -> ImageFont.FreeTypeFont:
    key = (str(path), int(size))
    with _MEASURE_LOCK:
        hit = _font_cache.get(key)
    if hit is not None:
        return hit
    try:
        font = ImageFont.truetype(str(path), int(size)) if path else ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()
    with _MEASURE_LOCK:
        cached = _font_cache.get(key)
        if cached is not None:
            return cached
        _font_cache[key] = font
    return cast(ImageFont.FreeTypeFont, font)


def font_for(text: str, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    if any(is_cjk(ch) for ch in (text or "")):
        return _font(active_font_cjk_bold() if bold else active_font_cjk(), size)
    return _font(active_font_latin_bold() if bold else active_font_latin(), size)


def font_for_char(ch: str, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = font_path_for_char(ch, bold=bold)
    return _font(path, size) if path else font_for(ch, size, bold=bold)


def _script_chunks(text: str) -> list[tuple[str, str]]:
    raw = sanitize(text or "")
    out: list[tuple[str, str]] = []
    i = 0
    while i < len(raw):
        if raw[i] == "_" and i + 1 < len(raw):
            j = i + 1
            buf = []
            while j < len(raw) and raw[j] != "_":
                buf.append(raw[j]); j += 1
            if j < len(raw) and raw[j] == "_" and buf:
                out.append(("sub", "".join(buf))); i = j + 1; continue
        out.append(("norm", raw[i])); i += 1
    return out


def _match_cjk_digit(ch: str, text: str) -> str:
    """Digits and operators stay ASCII in every line.

    The old full-width swap made numbers in Chinese lines wide, spaced out,
    and unlike the same number on a pure-math line. Kept as a hook.
    """
    return ch


def _clusters(chunk: str) -> list[str]:
    """Group a base character with its combining marks (X + macron = X̄).

    Drawing a combining mark on its own makes the shaper paint a dotted circle.
    """
    out: list[str] = []
    for ch in chunk:
        if ch in "\n\r":
            continue
        if out and unicodedata.combining(ch):
            out[-1] += ch
        else:
            out.append(ch)
    return out


def _runs(text: str) -> list[tuple[str, str]]:
    """_script_chunks merged into runs of one kind, so a mark stays with its base."""
    out: list[tuple[str, str]] = []
    for kind, chunk in _script_chunks(text):
        if out and out[-1][0] == kind:
            out[-1] = (kind, out[-1][1] + chunk)
        else:
            out.append((kind, chunk))
    return out


def _one_line(text: str) -> str:
    """A bilingual pair painted on one line keeps a visible gap, not a run-on."""
    return re.sub(r"\s*\n\s*", "   ", text or "")


_PAIR_GAP = re.compile(r"(\s{2,})")


def _cjk_pieces(text: str) -> list[tuple[str, bool]]:
    """Split a painted line at the bilingual joiner (2+ spaces).

    Each piece says whether it holds CJK. Latin inside a CJK piece is drawn to
    match the CJK face; an English piece of a one-line pair keeps its own face.
    """
    return [(p, any(is_cjk(c) for c in p)) for p in _PAIR_GAP.split(text) if p]


def _equation_piece(piece: str) -> bool:
    """An equation with a unit word ("1,400 / 4 = 350 杯") keeps the Latin face,
    so it matches the pure-math line above it; only its baseline moves."""
    return any(op in piece for op in "=≈") and sum(1 for c in piece if is_cjk(c)) <= 3


def _cjk_face_path(bold: bool) -> str:
    return font_path_for_char("\u56fd", bold=bold)


def _cjk_face_has(ch: str, bold: bool) -> bool:
    """Printable ASCII the CJK face itself can paint (YaHei / Noto digits)."""
    if not ch or len(ch) != 1 or not ch.isascii() or not ch.isprintable() or ch.isspace():
        return False
    path = _cjk_face_path(bold)
    key = (path, ch)
    hit = _lru_get(_FACE_HAS_CACHE, key)
    if hit is not _MISS:
        return bool(hit)
    ok = bool(path) and paints(path, ch)
    _lru_put(_FACE_HAS_CACHE, key, ok, _FACE_HAS_MAX)
    return ok


_LATIN_K: dict = {}


def _latin_k(bold: bool) -> float:
    """Scale for a Latin fallback face inside CJK text, so digit height matches
    the CJK face's own digit-to-ideograph ratio (about 0.93 of the ideograph top)."""
    latin_path = active_font_latin_bold() if bold else active_font_latin()
    cjk_path = _cjk_face_path(bold)
    key = (bool(bold), latin_path, cjk_path)
    with _MEASURE_LOCK:
        hit = _LATIN_K.get(key)
    if hit is not None:
        return hit
    k = 1.0
    try:
        cjk = _font(cjk_path, 100)
        lat = _font(font_path_for_char("0", bold=bold), 100)
        ideo = -cjk.getbbox("\u56fd", anchor="ls")[1]
        digit = -lat.getbbox("0", anchor="ls")[1]
        if ideo > 0 and digit > 0:
            k = max(0.85, min(1.0, 0.93 * ideo / digit))
    except Exception:
        k = 1.0
    with _MEASURE_LOCK:
        _LATIN_K[key] = k
    return k


def _mixed_face(cl: str, size: int, bold: bool, line_cjk: bool, piece_cjk: bool, equation: bool = False):
    """(font, dy) for one cluster of a painted line.

    In a line with CJK, Latin is put on the CJK baseline (not top-aligned on its
    own ascent, which floats digits up). Inside a CJK piece, digits and letters
    use the CJK face when it has them, else the Latin face scaled to match.
    """
    ch = cl[0]
    if not line_cjk or is_cjk(ch):
        return font_for_char(ch, size, bold), 0.0
    cjk_path = _cjk_face_path(bold)
    if piece_cjk and not equation and _cjk_face_has(ch, bold) and all(_cjk_face_has(c, bold) or unicodedata.combining(c) for c in cl[1:]):
        return _font(cjk_path, size), 0.0
    sz = max(10, int(round(size * (_latin_k(bold) if piece_cjk and not equation else 1.0))))
    font = font_for_char(ch, sz, bold)
    try:
        cjk_asc = _font(cjk_path, size).getmetrics()[0]
        dy = max(0.0, float(cjk_asc - font.getmetrics()[0]))
    except Exception:
        dy = size * 0.10
    return font, dy


def latin_baseline_dy(cl: str, size: int, bold: bool, line_cjk: bool, piece_cjk: bool, equation: bool = False) -> float:
    """Vertical shift that puts a Latin cluster on the CJK baseline of a mixed line."""
    _font_used, dy = _mixed_face(cl, size, bold, line_cjk, piece_cjk, equation)
    return float(dy)


def mixed_length(draw: ImageDraw.ImageDraw, text: str, size: int, bold: bool = False) -> float:
    is_bold = bool(bold)
    key = (text or "", int(size), is_bold, _measure_font_sig(is_bold))
    hit = _lru_get(_MIXED_LEN_CACHE, key)
    if hit is not _MISS:
        return float(hit)
    width = 0.0
    painted = _one_line(text)
    line_cjk = any(is_cjk(c) for c in painted)
    measurer = draw if draw is not None else _probe_draw()
    for piece, piece_cjk in _cjk_pieces(painted):
        eq = _equation_piece(piece)
        for kind, chunk in _runs(piece):
            sub = max(10, int(size * 0.62)) if kind == "sub" else size
            for cl in _clusters(chunk):
                shown = _match_cjk_digit(cl, painted)
                if kind == "sub":
                    font = font_for_char(shown[0], sub, bold)
                else:
                    font, _ = _mixed_face(shown, size, bold, line_cjk, piece_cjk, eq)
                width += _advance(measurer, shown, font)
    _lru_put(_MIXED_LEN_CACHE, key, width, _MIXED_LEN_MAX)
    return width


def draw_mixed(draw, xy, text, size, fill, bold: bool = False) -> None:
    x, y = xy
    text = _one_line(text)
    line_cjk = any(is_cjk(c) for c in text)
    for piece, piece_cjk in _cjk_pieces(text):
        eq = _equation_piece(piece)
        for kind, chunk in _runs(piece):
            if kind == "sub":
                sub = max(10, int(size * 0.62))
                yy = y + size * 0.32
                for cl in _clusters(chunk):
                    shown = _match_cjk_digit(cl, text)
                    font = font_for_char(shown[0], sub, bold)
                    draw.text((x, yy), shown, font=font, fill=fill)
                    x += _advance(draw, shown, font)
                continue
            for cl in _clusters(chunk):
                shown = _match_cjk_digit(cl, text)
                font, dy = _mixed_face(shown, size, bold, line_cjk, piece_cjk, eq)
                draw.text((x, y + dy), shown, font=font, fill=fill)
                x += _advance(draw, shown, font)


_MATH_KEEP = frozenset("0123456789=+-−×÷/*^()%.,<>≤≥±√²³⁴₁₂₃₄ᵢ")


def _math_skeleton(text: str) -> tuple[str, int]:
    """Digits and operators of a line, plus how many word characters it had."""
    keep, words = [], 0
    for ch in str(text or ""):
        if ch in _MATH_KEEP:
            keep.append(ch)
        elif ch.isalpha() or is_cjk(ch):
            words += 1
    return "".join(keep).strip(".,"), words


def same_math(a: str, b: str) -> bool:
    """Two lines are the same equation when only a unit word differs.

    "1,400 / 4 = 350 cups" and "1,400 / 4 = 350 杯" print once on a bilingual card.
    """
    if "\n" in (a or "") or "\n" in (b or ""):
        # a multi-line formula prints once when every line is the same
        # (or the same equation up to a unit word) in both languages
        la, lb = (a or "").split("\n"), (b or "").split("\n")
        if len(la) != len(lb):
            return False
        hit = False
        for x, y in zip(la, lb):
            if x.strip() == y.strip():
                continue
            if not same_math(x, y):
                return False
            hit = True
        return hit or la == lb
    sa, wa = _math_skeleton(a)
    sb, wb = _math_skeleton(b)
    if not sa or sa != sb or "=" not in sa or not any(c.isdigit() for c in sa):
        return False
    return wa <= 8 and wb <= 8


def field2(obj: dict, stem: str, code: str, second: str | None = None) -> str:
    primary = field_native(obj, stem, code) or (field(obj, stem, code) if code == "en" else "")
    if not second or second == code:
        return primary
    other = field_native(obj, stem, second) or (field(obj, stem, second) if second == "en" else "")
    if not other or other == primary or (primary and same_math(primary, other)):
        return primary
    if not primary:
        return other
    return primary + "\n" + other


_CJK_NO_START = frozenset("，。、．·？！；：…—～％‰°℃」』）】》〉’”" + ",.;:!?)]}%\"'")
_CJK_NO_END = frozenset("「『（【《〈“‘([{")

_CJK_COMPOUNDS = frozenset({
    "门店", "門店", "店面",
    "平均数", "平均數", "方差", "标准差", "標準差",
    "偏度", "峰度", "合计", "合計", "天数", "日數",
    # M01 topic names + frequent speech compounds (caption atomicity)
    "中位数", "中位數", "众数", "眾數",
    "极差", "全距", "离散", "離散",
    "百分位", "百分位数", "百分位數", "分位数", "分位數",
    "四分位", "四分位距", "四分位数", "四分位數",
    "协方差", "協方差", "相关系数", "相關係數",
    "异常值", "異常值", "离群值", "離群值",
    "变异系数", "變異係數", "超额峰度", "超額峰度",
    "杯盖", "杯蓋", "高峰", "开方", "開方",
    "平方根", "方杯", "正态", "正態",
})


def _glue_char(ch: str) -> bool:
    """Characters that belong to one unbreakable Latin / number token:
    letters, digits, decimal points, thousands commas, %, units, sub/superscripts,
    combining marks (x̄)."""
    if not ch or ch.isspace() or is_cjk(ch):
        return False
    if unicodedata.combining(ch):
        return True
    if ch.isascii():
        return ch.isalnum() or ch in ".,%'_/$-+#&"
    cat = unicodedata.category(ch)
    return cat[0] in ("L", "N") or ch in "×−·°℃‰€£¥₹’"


_BREAK_AFTER = frozenset("，。、；：？！…—）」』】》〉,.;:!?) ")


def _cjk_tokens(text: str) -> list[str]:
    key = text or ""
    hit = _lru_get(_TOKEN_CACHE, key)
    if hit is not _MISS:
        return list(hit)
    tokens = _cjk_tokens_uncached(key)
    _lru_put(_TOKEN_CACHE, key, tuple(tokens), _TOKEN_MAX)
    return tokens


def _cjk_tokens_uncached(text: str) -> list[str]:
    """Split mixed CJK text into wrap tokens.

    * a run of Latin letters / digits / commas / decimal points / units is one token,
      so '4,000', '12.5%', 'x̄' and 'Shop' never split;
    * each CJK character is its own token;
    * a space sticks to the token before it (a break after it is allowed);
    * closing punctuation never starts a line (kinsoku): it sticks to the token
      before it; opening brackets stick to the token after them.
    """
    raw: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if _glue_char(ch):
            j = i + 1
            while j < n and (_glue_char(text[j]) or (text[j] in ".," and j + 1 < n and text[j + 1].isdigit())):
                j += 1
            # A number keeps its one-character CJK unit or measure word (250杯, 5天, 4間).
            if any(c.isdigit() for c in text[i:j]) and j < n and is_cjk(text[j]):
                j += 1
            raw.append(text[i:j]); i = j
        elif is_cjk(ch):
            matched = None
            # Longest-first so 相关系数 / 百分位数 beat shorter prefixes.
            for length in (5, 4, 3, 2):
                piece = text[i : i + length]
                if piece in _CJK_COMPOUNDS:
                    matched = piece
                    break
            if matched:
                raw.append(matched)
                i += len(matched)
            else:
                raw.append(ch)
                i += 1
        else:
            raw.append(ch); i += 1
    tokens: list[str] = []
    pending_open = ""
    for tok in raw:
        if tok.isspace() or tok in _CJK_NO_START:
            if tokens:
                tokens[-1] += tok
            elif not tok.isspace():
                pending_open += tok
            continue
        if tok in _CJK_NO_END:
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


def _wrap_tokens(draw, tokens: list[str], size: int, max_w: int, bold: bool) -> list[str]:
    """Greedy fill, but when a line overflows, step back to the last space or
    punctuation break in the back 45% of the line rather than splitting two CJK
    characters of one phrase."""
    lines: list[str] = []
    cur: list[str] = []
    cur_text = ""
    for tok in tokens:
        trial = cur_text + tok
        if cur and mixed_length(draw, trial.rstrip(), size, bold) > max_w:
            cut = len(cur)
            floor = max(1, int(len(cur) * 0.55))
            for k in range(len(cur) - 1, floor - 1, -1):
                if cur[k - 1][-1:] in _BREAK_AFTER or cur[k - 1][-1:].isspace():
                    cut = k
                    break
            lines.append("".join(cur[:cut]).strip())
            cur = cur[cut:] + [tok]
            cur_text = "".join(cur)
            while len(cur) > 1 and mixed_length(draw, cur_text.rstrip(), size, bold) > max_w:
                lines.append("".join(cur[:-1]).strip())
                cur = cur[-1:]
                cur_text = cur[0]
        else:
            cur.append(tok)
            cur_text = trial
    if cur:
        lines.append(cur_text.strip())
    return [ln for ln in lines if ln]


def _starts_with_number(text: str) -> bool:
    raw = (text or "").lstrip()
    return bool(raw) and (raw[0].isdigit() or raw[0] in "−-+")


def _join_wrap_token(left: str, right: str) -> str:
    if not left:
        return right
    if not right:
        return left
    if left[-1].isspace() or right[0].isspace() or is_cjk(left[-1]) or is_cjk(right[0]):
        return left + right
    return left + " " + right


def _keep_number_with_lead(draw, lines: list[str], size: int, max_w: int, bold: bool) -> list[str]:
    """Do not start a wrapped line with a bare number when the previous token can join it."""
    if len(lines) < 2:
        return lines
    out = [lines[0]]
    for line in lines[1:]:
        prev = out[-1]
        if prev and _starts_with_number(line):
            if any(is_cjk(ch) for ch in prev):
                tokens = _cjk_tokens(prev)
                lead = "".join(tokens[:-1]).strip() if len(tokens) >= 2 else ""
                moved = tokens[-1] if tokens else ""
            else:
                words = prev.split()
                lead = " ".join(words[:-1]).strip() if len(words) >= 2 else ""
                moved = words[-1] if words else ""
            joined = _join_wrap_token(moved, line).strip()
            if lead and joined and mixed_length(draw, joined, size, bold) <= max_w:
                out[-1] = lead
                out.append(joined)
                continue
        out.append(line)
    return [ln for ln in out if ln]


def _single_line_if_fits(draw, text: str, size: int, max_w: int, bold: bool) -> list[str] | None:
    """If wrap would keep one normalized line, return it without the token loop.

    Width is treated as overflowing-prefix safe only after the same candidate
    wrap would emit already fits. Callers still run the original loops when the
    candidate is wider than max_w, so break decisions stay bit-identical.
    """
    if any(is_cjk(ch) for ch in text):
        joined = "".join(_cjk_tokens(text))
        candidate = joined.strip()
        if not candidate:
            return None
        if mixed_length(draw, joined.rstrip(), size, bold) <= max_w:
            return [candidate]
        return None
    words = text.split()
    if not words:
        return None
    candidate = " ".join(words)
    if mixed_length(draw, candidate, size, bold) <= max_w:
        return [candidate]
    return None


def wrap(draw, text: str, font, max_w: int, bold: bool = False) -> list[str]:
    text = sanitize(text or "")
    if not text:
        return []
    if "\n" in text:
        lines: list[str] = []
        for part in text.split("\n"):
            lines.extend(wrap(draw, part, font, max_w, bold=bold) or ([part] if part else []))
        return lines
    size = int(getattr(font, "size", 32) or 32)
    is_bold = bool(bold)
    cache_key = (text, size, int(max_w), is_bold, _measure_font_sig(is_bold))
    cached = _lru_get(_WRAP_CACHE, cache_key)
    if cached is not _MISS:
        return list(cached)
    # Short equations stay one unbreakable line. The fitter shrinks before wrap.
    if _equation_line(text):
        lines = [text]
    else:
        fitted = _single_line_if_fits(draw, text, size, max_w, bold)
        if fitted is not None:
            lines = fitted
        elif any(is_cjk(ch) for ch in text):
            raw_tokens = _cjk_tokens(text)
            lines = _wrap_tokens(draw, raw_tokens, size, max_w, bold) or [text]
            glued = _maybe_glue_wrap(draw, text, raw_tokens, size, max_w, bold, True, plain_lines=lines)
            if glued is not None:
                lines = glued
        else:
            raw_tokens = text.split()
            lines = _wrap_latin_tokens(draw, raw_tokens, size, max_w, bold) or [text]
            glued = _maybe_glue_wrap(draw, text, raw_tokens, size, max_w, bold, False, plain_lines=lines)
            if glued is not None:
                lines = glued
        lines = _keep_number_with_lead(draw, lines, size, max_w, bold) or [text]
    _lru_put(_WRAP_CACHE, cache_key, tuple(lines), _WRAP_MAX)
    return lines


_REL_OPS = frozenset({"=", "≈"})
_SHORT_UNIT = re.compile(r"^[A-Za-z]{1,5}$")
_CLAUSE_OPEN = frozenset("([（")
_CLAUSE_CLOSE = frozenset(")]）")
_SENTENCE_PUNCT = frozenset("?？!！;；")
_MATH_OPS_BESIDES_REL = frozenset("+-−×÷/*^()[]")


def _token_core(tok: str) -> str:
    return (tok or "").strip()


def _trailing_space(tok: str) -> str:
    raw = tok or ""
    stripped = raw.rstrip()
    return raw[len(stripped):]


def _relation_count(text: str) -> int:
    return sum((text or "").count(op) for op in "=≈")


def _wrap_latin_tokens(draw, tokens: list[str], size: int, max_w: int, bold: bool) -> list[str]:
    lines, cur = [], ""
    for word in tokens:
        trial = word if not cur else cur + " " + word
        if cur and mixed_length(draw, trial, size, bold) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return [ln for ln in lines if ln]


def _maybe_glue_wrap(
    draw,
    text: str,
    raw_tokens: list[str],
    size: int,
    max_w: int,
    bold: bool,
    cjk: bool,
    *,
    plain_lines: list[str] | None = None,
) -> list[str] | None:
    """Glue a single embedded equation, unless that wrap needs more lines."""
    if _relation_count(text) != 1:
        return None
    glued_tokens = _glue_relation_tokens(raw_tokens, draw, size, max_w, bold)
    if glued_tokens == raw_tokens:
        return None
    if cjk:
        glued = _wrap_tokens(draw, glued_tokens, size, max_w, bold) or [text]
        plain = plain_lines if plain_lines is not None else (_wrap_tokens(draw, raw_tokens, size, max_w, bold) or [text])
    else:
        glued = _wrap_latin_tokens(draw, glued_tokens, size, max_w, bold) or [text]
        plain = plain_lines if plain_lines is not None else (_wrap_latin_tokens(draw, raw_tokens, size, max_w, bold) or [text])
    if len(glued) > len(plain):
        return None
    if any(mixed_length(draw, ln, size, bold) > max_w for ln in glued):
        return None
    return glued


def _glue_relation_tokens(
    tokens: list[str],
    draw=None,
    size: int = 32,
    max_w: int | None = None,
    bold: bool = False,
) -> list[str]:
    """Keep an embedded `lhs = rhs` (and a short unit) as one wrap token.

    Prose that merely contains an equation can still wrap at word boundaries,
    without splitting `p = 0.035` or `HK$1 = 1 point` across lines. If the
    glued clause itself is wider than the box, leave the original tokens so
    wrap can still break inside the clause rather than overflow.
    """
    if not tokens:
        return tokens
    out: list[str] = []
    i, n = 0, len(tokens)
    while i < n:
        if (
            i + 2 < n
            and _token_core(tokens[i + 1]) in _REL_OPS
            and _token_core(tokens[i])
            and _token_core(tokens[i + 2])
        ):
            left = tokens[i].rstrip()
            op = _token_core(tokens[i + 1])
            right_tok = tokens[i + 2]
            chunk = f"{left} {op} {_token_core(right_tok)}"
            last = right_tok
            next_i = i + 3
            if next_i < n and _SHORT_UNIT.match(_token_core(tokens[next_i])):
                last = tokens[next_i]
                chunk = f"{chunk} {_token_core(last)}"
                next_i += 1
            if max_w is not None and mixed_length(draw, chunk, size, bold) > max_w:
                out.append(tokens[i])
                i += 1
                continue
            out.append(chunk + _trailing_space(last))
            i = next_i
            continue
        out.append(tokens[i])
        i += 1
    return out


def _has_clause_comma(line: str) -> bool:
    """True when a comma is prose punctuation, not a thousands separator or interval."""
    depth = 0
    for i, ch in enumerate(line):
        if ch in _CLAUSE_OPEN:
            depth += 1
        elif ch in _CLAUSE_CLOSE:
            depth = max(0, depth - 1)
        elif ch in ",，" and depth == 0:
            prev_digit = i > 0 and line[i - 1].isdigit()
            next_digit = i + 1 < len(line) and line[i + 1].isdigit()
            if not (prev_digit and next_digit):
                return True
    return False


def _has_glued_relation(line: str) -> bool:
    for i, ch in enumerate(line):
        if ch in _REL_OPS:
            left_space = i > 0 and line[i - 1].isspace()
            right_space = i + 1 < len(line) and line[i + 1].isspace()
            if not left_space and not right_space:
                return True
    return False


def _prose_with_embedded_equation(line: str) -> bool:
    """A title, claim, or cell that contains `=` / `≈` but is still a sentence."""
    if any(ch in _SENTENCE_PUNCT for ch in line):
        return True
    if _has_clause_comma(line):
        return True
    # `t=0` inside "Order at t=0: …" is a clause, not a standalone formula.
    # Compact formulas such as `n=(Z* σ / E)^2` keep their math operators.
    if _has_glued_relation(line) and " " in line:
        return not any(op in line for op in _MATH_OPS_BESIDES_REL)
    return False


def _equation_line(line: str) -> bool:
    """A short equation ("10,900 / 5 = 2,180", "平方之和 = 10,900") is one
    unbreakable unit: the font shrinks before the line is allowed to wrap.

    Prose titles and claims that merely contain an embedded equation stay
    wrappable, so a 9:16 title such as "Ten headlines, one raw p = 0.035"
    can break at word boundaries instead of overflowing as one math line.
    """
    line = (line or "").strip()
    if not line or len(line) > 40 or sum(line.count(op) for op in "=≈") != 1:
        return False
    if sum(1 for c in line if is_cjk(c)) > 6:
        return False
    rhs = re.split(r"[=≈]", line, maxsplit=1)[1]
    # the right side is a result (a number, maybe a short unit), not a sentence
    if not (any(c.isdigit() for c in rhs) and sum(1 for c in rhs if c.isascii() and c.isalpha()) <= 5):
        return False
    return not _prose_with_embedded_equation(line)


_EQ_SHRINK = 0.7  # an equation may shrink to 70% of the fitted size to stay on one line


def _equations_fit(draw, text: str, size: int, max_w: int, bold: bool) -> bool:
    for part in (text or "").split("\n"):
        for piece in _PAIR_GAP.split(part):
            if _equation_line(piece) and mixed_length(draw, piece.strip(), size, bold) > max_w:
                return False
    return True


def _face_overflow_reasons(draw, text, font, max_w, bold, max_lines, max_h) -> list[str]:
    size = int(getattr(font, "size", 32) or 32)
    lines = wrap(draw, text, font, max_w, bold=bold) or ([text] if text else [])
    widest = max((mixed_length(draw, ln, size, bold) for ln in lines), default=0)
    tall = int(size * 1.18) * max(1, len(lines))
    reasons: list[str] = []
    if widest > max_w:
        reasons.append("width")
    if max_lines is not None and len(lines) > int(max_lines):
        reasons.append("lines")
    if max_h is not None and tall > max_h:
        reasons.append("height")
    # A wrapped equation is readable when every painted line fits. Keep the
    # equation warning only when a piece still has to stay on one overflowing line.
    if text and not _equations_fit(draw, text, size, max_w, bold):
        if widest > max_w or (max_lines is not None and int(max_lines) <= 1):
            reasons.append("equation")
    return reasons


def fit_font(draw, text, size, max_w, bold=True, min_size=28, max_lines=3, max_h=None, *, role=None):
    text = sanitize(text or "")
    size = max(12, int(size))
    floor = max(18, int(min_size), readable_floor(role, min_size) if role else 0)
    best = font_for(text, floor, bold=bold)

    def finish(font, *, fits: bool = False):
        if _fit_sink() is None:
            return font
        drawn = int(getattr(font, "size", size) or size)
        _record_landscape_fit(role, drawn)
        if not fits:
            reasons = _face_overflow_reasons(draw, text, font, max_w, bold, max_lines, max_h)
            if reasons:
                _record_layout_overflow(role, "+".join(reasons), drawn)
        return font

    while size >= floor:
        font = font_for(text, size, bold=bold)
        lines = wrap(draw, text, font, max_w, bold=bold)
        widest = max((mixed_length(draw, ln, size, bold) for ln in lines), default=0)
        tall = int(size * 1.18) * max(1, len(lines))
        if widest <= max_w and len(lines) <= max_lines and (max_h is None or tall <= max_h):
            if _equations_fit(draw, text, size, max_w, bold):
                return finish(font, fits=True)
            # Prefer one line by shrinking toward the floor, then wrap at the floor.
            lo = max(floor, int(size * _EQ_SHRINK))
            for alt in range(size - 2, lo - 1, -2):
                if _equations_fit(draw, text, alt, max_w, bold):
                    return finish(font_for(text, alt, bold=bold))
            for alt in range(lo - 2, floor - 1, -2):
                if _equations_fit(draw, text, alt, max_w, bold):
                    return finish(font_for(text, alt, bold=bold))
            return finish(font)
        best = font
        size -= 2
    return finish(best)


def _pair_lines(text: str) -> list[str]:
    return [ln.strip() for ln in str(text or "").split("\n") if ln.strip()]


def _same_equation_line(left: str, right: str) -> bool:
    a = (left or "").strip()
    b = (right or "").strip()
    if not a or not b:
        return False
    return a == b or same_math(a, b)


def _equation_once_pair(primary: str, secondary: str) -> tuple[str, str]:
    """Drop a secondary line that repeats a shared equation already on the primary."""
    primary = (primary or "").strip()
    secondary = (secondary or "").strip()
    if not secondary:
        return primary, ""
    if not primary:
        return secondary, ""
    if _same_equation_line(primary, secondary):
        return primary, ""
    primary_lines = _pair_lines(primary)
    kept: list[str] = []
    for line in _pair_lines(secondary):
        if any(_same_equation_line(line, other) for other in primary_lines):
            continue
        kept.append(line)
    return primary, "\n".join(kept)


def _split_pair(text: str) -> tuple[str, str]:
    raw = sanitize(text or "").strip()
    if "\n" not in raw:
        return raw, ""
    a, b = raw.split("\n", 1)
    return _equation_once_pair(a.strip(), b.strip())


class PairLayout(TypedDict):
    size: int
    ssz: int
    p: list[str]
    s: list[str]
    p_lh: int
    s_lh: int
    gap: int
    h: int
    w: float
    bold: bool
    primary: str
    secondary: str
    equation_once: bool
    role: str | None


def _mostly_cjk(text: str) -> bool:
    chars = [ch for ch in text or "" if not ch.isspace()]
    if not chars:
        return False
    return sum(1 for ch in chars if "\u4e00" <= ch <= "\u9fff") * 3 >= len(chars)


def _center(draw, box, text, font, fill, bold: bool = True, *, role=None):
    x0, y0, x1, y1 = box
    max_w = max(40, int(x1 - x0))
    box_h = max(40, int(y1 - y0))
    primary, secondary = _split_pair(text)
    if not secondary:
        size = int(getattr(font, "size", SCALE["claim"]) or SCALE["claim"])
        body = sanitize(primary or "")
        floor = readable_floor(role, 16) if role else 16
        # Pure numbers / short equations stay on one line while they fit at the
        # readable floor. Below that, wrap rather than shrink under the floor.
        numeric = body and (_equation_line(body) or (any(c.isdigit() for c in body) and not any(is_cjk(c) for c in body) and body.count(" ") <= 4))
        if numeric:
            if mixed_length(draw, body, size, bold) <= max_w:
                lines = [body]
            else:
                wrapped = wrap(draw, body, font_for(body, size, bold), max_w, bold=bold) or [body]
                wrap_h = int(size * 1.18) * max(1, len(wrapped))
                wrap_fits = (
                    len(wrapped) > 1
                    and wrap_h <= box_h + 4
                    and all(mixed_length(draw, ln, size, bold) <= max_w for ln in wrapped)
                )
                if wrap_fits:
                    lines = wrapped
                else:
                    while size > floor and mixed_length(draw, body, size, bold) > max_w:
                        size -= 1
                    if mixed_length(draw, body, size, bold) > max_w:
                        lines = wrap(draw, body, font_for(body, size, bold), max_w, bold=bold) or [body]
                    else:
                        lines = [body]
        else:
            lines = wrap(draw, body, font_for(body, size, bold), max_w, bold=bold) or [body]
        _record_landscape_fit(role, size)
        line_h = int(size * 1.18)
        total = line_h * len(lines)
        if total > box_h and len(lines) > 1:
            line_h = max(int(size * 1.02), box_h // max(1, len(lines)))
            total = line_h * len(lines)
        ty = y0 + max(0, (box_h - total) / 2)
        widest = 0.0
        for ln in lines:
            tw = mixed_length(draw, ln, size, bold)
            widest = max(widest, tw)
            draw_mixed(draw, (x0 + (max_w - tw) / 2, ty), ln, size, fill, bold)
            ty += line_h
        if widest > max_w:
            _record_layout_overflow(role, "width", size)
        elif len(lines) == 1 and size > box_h + 2:
            _record_layout_overflow(role, "height", size)
        elif len(lines) > 1 and total > box_h + 4:
            _record_layout_overflow(role, "height", size)
        return
    given = int(getattr(font, "size", 24) or 24)
    # A bilingual line is capped at the claim pair. That cap is the designed
    # size, so a face that still fits there is not a shrink under the floor.
    main = min(given, DUAL["claim"][0])
    sub = max(18, min(DUAL["claim"][1], int(main * 0.72)))
    second_role = _secondary_role(role)
    p_min = readable_floor(role, 24) if role else 24
    s_min = readable_floor(second_role, 18) if second_role else 18
    p_font = fit_font(draw, primary, main, max_w, bold=True, min_size=p_min, max_lines=8, role=role)
    main_drawn = int(getattr(p_font, "size", main) or main)
    if main_drawn < main:
        _record_landscape_fit(role, main_drawn)
    main = main_drawn
    p_lines = wrap(draw, primary, p_font, max_w, bold=True) or [primary]
    s_font = fit_font(draw, secondary, sub, max_w, bold=False, min_size=s_min, max_lines=8, role=second_role)
    sub_drawn = int(getattr(s_font, "size", sub) or sub)
    second_lang = _SLIDE_SECOND.get() or _SLIDE_LANG.get() or "?"
    if sub_drawn < sub:
        _record_landscape_fit(second_role, sub_drawn, lang=second_lang)
    sub = sub_drawn
    s_lines = wrap(draw, secondary, s_font, max_w, bold=False) or [secondary]
    p_lh = int(main * max(1.12, _line_factor(primary) - 0.04))
    s_lh = int(sub * 1.08)
    block = p_lh * len(p_lines) + 10 + s_lh * len(s_lines)
    if block > box_h:
        p_lh = max(int(main * 1.02), p_lh - 4)
        s_lh = max(int(sub * 1.02), s_lh - 2)
        block = p_lh * len(p_lines) + 8 + s_lh * len(s_lines)
    widest = 0.0
    for ln in p_lines:
        widest = max(widest, mixed_length(draw, ln, main, True))
    for ln in s_lines:
        widest = max(widest, mixed_length(draw, ln, sub, False))
    lay = fitted_pair_layout(
        p_lines, s_lines, main, sub, p_lh, s_lh, 8, True,
        role=role, primary=primary, secondary=secondary, width=widest,
    )
    lay["h"] = int(block)
    paint_pair(draw, box, lay, fill, fill, align="center", valign="center")
    if widest > max_w:
        _record_layout_overflow(role, "width", main)
    elif block > box_h + 4:
        _record_layout_overflow(role, "height", main)


def _line_factor(text: str) -> float:
    """CJK fills the em box. Latin does not, so the same size needs less band."""
    return 1.28 if any(is_cjk(ch) for ch in (text or "")) else 1.08


TITLE_CAP_SINGLE = 84  # CJK title cap in draw_title; Latin titles may go to SCALE["title"]
BODY_TO_TITLE = 0.65


def typography_level(theme) -> int:
    """1 = original (bold body, body as large as the title). 2 = hierarchy:
    regular-weight body capped at ~0.65x the title. Theme key `typography`,
    overridable with VF_TYPOGRAPHY. Default 1 so old lessons re-render unchanged."""
    raw = os.environ.get("VF_TYPOGRAPHY", "").strip()
    if not raw and isinstance(theme, dict):
        raw = str(theme.get("typography") or "").strip()
    try:
        return max(1, int(float(raw))) if raw else 1
    except ValueError:
        return 1


def _body_cap(theme, cap: int, dual: bool) -> int:
    if typography_level(theme) < 2:
        return cap
    if dual:
        title = DUAL["title"][0]
    elif frame_is_portrait():
        title = frame_scale()["title"]
    else:
        title = TITLE_CAP_SINGLE
    return min(int(cap), int(round(title * BODY_TO_TITLE)))


def _body_bold(theme) -> bool:
    return typography_level(theme) < 2


FONT_SAMPLE = "统计样本平均数概率數據機會點歸類AaBbXyZz0123456789%=.,"


@_lru_cache(maxsize=64)
def _font_covers_cached(path: str, mtime_ns: int, size: int, sample: str) -> tuple[str, ...]:
    del mtime_ns, size
    from glyphs import paints

    return tuple(ch for ch in sample if not ch.isspace() and not paints(path, ch))


def font_covers(path: str, sample: str = FONT_SAMPLE) -> list[str]:
    """Characters of `sample` the font at `path` cannot paint (empty = OK)."""
    if not path:
        return list(sample)
    target = Path(path)
    try:
        st = target.stat()
    except OSError:
        return list(sample)
    if not target.is_file():
        return list(sample)
    return list(_font_covers_cached(str(target), st.st_mtime_ns, st.st_size, sample))


def _is_cjk_text(text: str) -> bool:
    return any(is_cjk(ch) for ch in (text or ""))


def measure_pair(draw, text, max_w, max_h, cap, floor=24, sub_ratio=0.66, max_lines=3, sub_max_lines=2, bold=True, _shrinking=False, *, role=None) -> PairLayout:
    """Largest primary size <= cap whose wrapped block (primary, then the second
    language below at sub_ratio) fits max_w x max_h. Returns a layout dict.

    Primary and secondary share one measure path. A shared equation prints once.
    Role tracking stays on so readable floors and overflow warnings stay intact.
    """
    raw = sanitize(text or "").strip()
    if "\n" in raw:
        plain_primary, plain_secondary = raw.split("\n", 1)
        plain_primary, plain_secondary = plain_primary.strip(), plain_secondary.strip()
    else:
        plain_primary, plain_secondary = raw, ""
    primary, secondary = _equation_once_pair(plain_primary, plain_secondary)
    equation_once = bool(plain_secondary) and secondary != plain_secondary
    primary = sanitize(primary or "")
    primary_cjk = _is_cjk_text(primary)
    secondary_cjk = _is_cjk_text(secondary) if secondary else False
    second_role = (_secondary_role(role) or role) if role else None
    if role:
        floor = max(int(floor), readable_floor(role, floor))
    size = max(floor, int(cap))

    def finish(lay):
        if not _shrinking:
            _record_landscape_fit(role, int(lay["size"]))
            if lay.get("ssz"):
                sec_lang = None
                if _secondary_role(role):
                    from slides.spec import _SLIDE_LANG as _lang, _SLIDE_SECOND as _second
                    sec_lang = _second.get() or _lang.get() or "?"
                _record_landscape_fit(second_role or role, int(lay["ssz"]), lang=sec_lang)
            overflow = (
                lay["w"] > max_w
                or lay["h"] > max_h
                or len(lay["p"]) > max_lines
                or len(lay["s"]) > sub_max_lines
            )
            if overflow:
                reasons = []
                if lay["w"] > max_w:
                    reasons.append("width")
                if len(lay["p"]) > max_lines or len(lay["s"]) > sub_max_lines:
                    reasons.append("lines")
                if lay["h"] > max_h:
                    reasons.append("height")
                _record_layout_overflow(role, "+".join(reasons) or "box", int(lay["size"]))
        return lay

    p_factor = 1.24 if primary_cjk else 1.12
    s_factor = 1.24 if secondary_cjk else 1.14
    while True:
        ssz = max(16, int(size * sub_ratio)) if secondary else 0
        if secondary and second_role:
            ssz = max(ssz, readable_floor(second_role, ssz))
        p_lines = wrap(draw, primary, font_for(primary, size, bold), max_w, bold) or ([primary] if primary else [])
        s_lines = (wrap(draw, secondary, font_for(secondary, ssz, False), max_w, False) or [secondary]) if secondary else []
        p_lh = int(size * p_factor)
        s_lh = int(ssz * s_factor) if secondary else 0
        gap = max(8, int(size * 0.2)) if (secondary and p_lines) else 0
        h = p_lh * len(p_lines) + gap + s_lh * len(s_lines)
        dims_ok = len(p_lines) <= max_lines and len(s_lines) <= sub_max_lines and h <= max_h
        if not dims_ok and size > floor:
            size -= 2
            continue
        widest = max([mixed_length(draw, ln, size, bold) for ln in p_lines] + [mixed_length(draw, ln, ssz, False) for ln in s_lines] + [0])
        ok = dims_ok and widest <= max_w
        if ok and not _shrinking and not (_equations_fit(draw, primary, size, max_w, bold) and (not secondary or _equations_fit(draw, secondary, ssz, max_w, False))):
            lo = floor
            for alt in range(size - 2, lo - 1, -2):
                a_ssz = max(16, int(alt * sub_ratio)) if secondary else 0
                if secondary and second_role:
                    a_ssz = max(a_ssz, readable_floor(second_role, a_ssz))
                if _equations_fit(draw, primary, alt, max_w, bold) and (not secondary or _equations_fit(draw, secondary, a_ssz, max_w, False)):
                    trial = measure_pair(draw, text, max_w, max_h, alt, alt, sub_ratio, max_lines, sub_max_lines, bold, _shrinking=True, role=role)
                    if trial["w"] <= max_w and trial["h"] <= max_h:
                        return finish(trial)
                    break
        if ok or size <= floor:
            lay: PairLayout = {
                "size": size,
                "ssz": ssz,
                "p": p_lines,
                "s": s_lines,
                "p_lh": p_lh,
                "s_lh": s_lh,
                "gap": gap,
                "h": h,
                "w": widest,
                "bold": bold,
                "primary": primary,
                "secondary": secondary,
                "equation_once": equation_once,
                "role": role,
            }
            if ok and len(p_lines) > 1 and not _shrinking:
                # Up to ~18% smaller if that removes a wrapped line (no orphan '0' or a
                # one-word last line). Siblings then share the smaller size via min().
                lo = max(floor, int(size * 0.82))
                for alt in range(size - 2, lo - 1, -2):
                    trial = measure_pair(draw, text, max_w, max_h, alt, alt, sub_ratio, len(p_lines) - 1, sub_max_lines, bold, _shrinking=True, role=role)
                    if len(trial["p"]) < len(p_lines) and trial["w"] <= max_w and trial["h"] <= max_h:
                        return finish(trial)
            return finish(lay)
        size -= 2


def _block_layout(draw, text, max_w, max_h, cap, floor=24, sub_ratio=0.66, max_lines=3, sub_max_lines=2, bold=True, _shrinking=False, *, role=None):
    """Compatibility wrapper around the shared pair measure path."""
    return measure_pair(
        draw, text, max_w, max_h, cap, floor, sub_ratio, max_lines, sub_max_lines, bold, _shrinking, role=role,
    )


def paint_pair(draw, box, lay, fill, sub_fill=None, align="center", valign="center"):
    """Paint a measured bilingual pair. Primary and secondary share one path."""
    if not lay:
        return
    x0, y0, x1, y1 = box
    max_w = x1 - x0
    ty = y0 + (max(0, (y1 - y0) - lay["h"]) / 2 if valign == "center" else 0)
    for ln in lay["p"]:
        tw = mixed_length(draw, ln, lay["size"], lay["bold"])
        tx = x0 + (max_w - tw) / 2 if align == "center" else x0
        draw_mixed(draw, (tx, ty), ln, lay["size"], fill, lay["bold"])
        ty += lay["p_lh"]
    ty += lay["gap"]
    for ln in lay["s"]:
        tw = mixed_length(draw, ln, lay["ssz"], False)
        tx = x0 + (max_w - tw) / 2 if align == "center" else x0
        draw_mixed(draw, (tx, ty), ln, lay["ssz"], sub_fill or fill, False)
        ty += lay["s_lh"]


def _paint_block(draw, box, lay, fill, sub_fill=None, align="center", valign="center"):
    """Compatibility wrapper around the shared pair paint path."""
    return paint_pair(draw, box, lay, fill, sub_fill, align=align, valign=valign)


def paint_pair_at(
    draw,
    xy,
    text,
    max_w,
    size,
    fill,
    sub_fill=None,
    bold: bool = True,
    align: str = "left",
    role: str | None = None,
    max_h: int = 160,
    floor: int = 18,
) -> int:
    """Measure and paint a possibly bilingual field from a top-left origin."""
    x, y = xy
    if not text:
        return 0
    primary, secondary = _split_pair(text)
    if not secondary:
        body = primary or sanitize(text)
        tw = mixed_length(draw, body, size, bold)
        tx = x + (max(40, int(max_w)) - tw) / 2 if align == "center" else x
        draw_mixed(draw, (tx, y), body, size, fill, bold)
        return int(size * 1.18)
    lay = measure_pair(
        draw, text, max(40, int(max_w)), max(40, int(max_h)),
        int(size), int(floor), 0.72, 2, 2, bold, role=role,
    )
    box_h = max(int(lay["h"]), 1)
    paint_pair(
        draw, (x, y, x + max(40, int(max_w)), y + box_h),
        lay, fill, sub_fill or fill, align=align, valign="top",
    )
    return box_h


def fitted_pair_layout(
    primary_lines: list[str],
    secondary_lines: list[str],
    size: int,
    sub_size: int,
    p_lh: int,
    s_lh: int,
    gap: int,
    bold: bool = True,
    *,
    role: str | None = None,
    primary: str = "",
    secondary: str = "",
    equation_once: bool = False,
    width: float = 0.0,
) -> PairLayout:
    """Build a paint layout from already-fitted title or hook lines."""
    p_lines = list(primary_lines or [])
    s_lines = list(secondary_lines or [])
    height = p_lh * max(1, len(p_lines) if p_lines else 0)
    if s_lines:
        height += gap + s_lh * len(s_lines)
    return {
        "size": int(size),
        "ssz": int(sub_size or 0),
        "p": p_lines,
        "s": s_lines,
        "p_lh": int(p_lh),
        "s_lh": int(s_lh or 0),
        "gap": int(gap or 0),
        "h": int(height),
        "w": float(width),
        "bold": bool(bold),
        "primary": primary,
        "secondary": secondary,
        "equation_once": bool(equation_once),
        "role": role,
    }


def _shared_layouts(draw, texts, max_w, max_h, cap, floor, sub_ratio, max_lines, sub_max_lines=2, bold=True, role=None):
    """Fit every text, then lay all of them out at the smallest fitted size so
    sibling panels share one type size."""
    # Probe pass: do not record. The painted pass below records the shared size.
    lays = [measure_pair(draw, t, max_w, max_h, cap, floor, sub_ratio, max_lines, sub_max_lines, bold, _shrinking=True) if t else None for t in texts]
    sizes = [l["size"] for l in lays if l]
    if not sizes:
        return lays, 0
    common = min(sizes)
    lays = [measure_pair(draw, t, max_w, max_h, common, floor, sub_ratio, max_lines, sub_max_lines, bold, role=role) if t else None for t in texts]
    return lays, max(l["h"] for l in lays if l)


def _tight_height(block_h, avail, floor, fill=0.56, pad=0):
    """Panel height so the text block fills about `fill` of it, never under floor
    and never past the content area."""
    want = int(block_h / fill) + pad if block_h else floor
    return max(min(avail, floor), min(avail, max(floor, want)))
