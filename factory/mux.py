#!/usr/bin/env python3
"""Build silent master from slides + durations; burn captions; attach audio."""

from __future__ import annotations

import json
import os
import shutil
import unicodedata
from contextvars import ContextVar
from pathlib import Path
from typing import Any, NamedTuple

from ff import atomic_replace, check_call, concat_escape, probe_duration, video_ok  # noqa: F401

_CAPTION_LINES_OVERRIDE: ContextVar[int | None] = ContextVar("vf_caption_lines_override", default=None)


def _unlink_quiet(*paths: Path) -> None:
    """Remove ffmpeg scratch files. A missing path is already cleaned up."""
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def _require_same_len(left, right, left_name: str, right_name: str) -> None:
    if len(left) != len(right):
        raise ValueError(
            f"{left_name} and {right_name} lengths differ: {len(left)} != {len(right)}"
        )


def write_concat(slides: list[Path], durations: list[float], concat_path: Path) -> None:
    if not slides:
        raise ValueError("write_concat needs at least one slide")
    _require_same_len(slides, durations, "slides", "durations")
    lines = []
    for slide, dur in zip(slides, durations):
        lines.append(f"file '{concat_escape(slide)}'")
        lines.append(f"duration {dur:.3f}")
    lines.append(f"file '{concat_escape(slides[-1])}'")
    concat_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def beat_progress_graph(durations: list[float]) -> str:
    """Gold rail plus a fill that wipes left to right over each beat."""
    total = max(sum(max(float(d), 0.05) for d in durations), 0.05)
    n = max(1, len(durations))
    parts = [
        f"[0:v]fps={clip_fps()},format=yuv420p[base]",
        f"color=c=0xC4A35A@0.28:s=1920x8:d={total:.3f},format=rgba[rail]",
        f"color=c=0xC4A35A:s=1920x8:d={total:.3f},format=rgba[gold]",
    ]
    if n == 1:
        parts.append("[gold]copy[g0]")
    else:
        labels = "".join(f"[g{i}]" for i in range(n))
        parts.append(f"[gold]split={n}{labels}")
    parts.append("[base][rail]overlay=0:0[v0]")
    t0 = 0.0
    for i, dur in enumerate(durations):
        span = max(float(dur), 0.05)
        t1 = t0 + span
        nxt = "vout" if i == n - 1 else f"v{i + 1}"
        parts.append(
            f"[v{i}][g{i}]overlay=x='-1920+1920*(t-{t0:.3f})/{span:.3f}':y=0:"
            f"enable='between(t,{t0:.3f},{t1:.3f})'[{nxt}]"
        )
        t0 = t1
    parts.append("[vout]format=yuv420p[vout2]")
    return ";".join(parts)


def make_silent_master(
    slides: list[Path],
    durations: list[float],
    out_path: Path,
    progress_bar: bool = True,
    beat_durations: list[float] | None = None,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    concat_path = out_path.with_suffix(".concat.txt")
    tmp = out_path.with_suffix(".tmp.mp4")
    try:
        write_concat(slides, durations, concat_path)
        cmd = ["-y", "-f", "concat", "-safe", "0", "-i", str(concat_path)]
        bar_times = beat_durations or durations
        if progress_bar and bar_times:
            cmd += ["-filter_complex", beat_progress_graph(bar_times), "-map", "[vout2]"]
        else:
            cmd += ["-vf", f"fps={clip_fps()},format=yuv420p"]
        cmd += [
            "-c:v",
            "libx264",
            "-crf",
            "20",
            "-preset",
            "medium",
            "-threads",
            "4",
            "-movflags",
            "+faststart",
            str(tmp),
        ]
        check_call(cmd)
        return atomic_replace(tmp, out_path)
    finally:
        _unlink_quiet(concat_path, tmp)


def caption_srt_pages(
    text: str,
    keep_units: bool = False,
    frame_size: tuple[int, int] | None = None,
    max_width: float | None = None,
) -> list[str]:
    """Burn-in caption cards for the SRT sidecar.

    Same pixel wrap, frame width, ``VF_CAPTION_SIZE``, and ``caption_lines``
    as :func:`caption_pages`. Callers that already hold burned pages should
    pass those pages to :func:`write_srt` unchanged.
    """
    return caption_pages(
        text,
        keep_units=keep_units,
        frame_size=frame_size,
        max_width=max_width,
    )


def _srt_cue_body(text: str) -> str:
    """Keep the burned card text and line breaks on the matching SRT cue.

    ``build.py`` already pages speech with :func:`caption_pages` (frame width,
    font size, ``caption_lines``, ``caption_keep``). A second wrap here would
    disagree with the video frame. Character-count wrapping is not used.
    """
    return "" if not text else str(text)


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds as HH:MM:SS,mmm with full millisecond/second/minute carry."""
    total_ms = int(round(max(0.0, float(seconds)) * 1000.0))
    total_s, ms = divmod(total_ms, 1000)
    total_m, s = divmod(total_s, 60)
    h, m = divmod(total_m, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(cues: list[tuple[float, float, str]], path: Path) -> Path:
    chunks = []
    for i, (start, end, text) in enumerate(cues, start=1):
        wrapped = _srt_cue_body(text)
        chunks.append(
            f"{i}\n{format_srt_timestamp(start)} --> {format_srt_timestamp(end)}\n{wrapped}\n"
        )
    path.write_text("\n".join(chunks) + "\n", encoding="utf-8")
    return path


CAPTION_SIZE_DEFAULT = "42"
CAPTION_LINES_DEFAULT = "1"
CAPTION_PILL_MAX = 1180
CAPTION_PAD_X = 28
CAPTION_SIZE_MIN = 24
CAPTION_SIZE_MAX = 56
CAPTION_LINES_MAX = 3
CAPTION_BOTTOM_PAD = 28
CAPTION_VERTICAL_PAD = 12


def caption_safe_top(
    frame_height: int,
    *,
    size: int = CAPTION_SIZE_MAX,
    lines: int = CAPTION_LINES_MAX,
) -> int:
    """Top edge of a caption chip with this size and line count.

    The default arguments are the largest chip `_caption_card` can draw.
    A shorter chip starts lower, so content kept above this line stays clear.
    """
    line_h = max(30, int(size * 1.28))
    pill_h = 2 * CAPTION_VERTICAL_PAD + line_h * max(1, int(lines))
    return int(frame_height) - CAPTION_BOTTOM_PAD - pill_h


_CAPTION_FONT_LOCK = None
_CAPTION_FONT_PATH_CACHE: dict[tuple[bool, tuple[tuple[str, str], ...], str, str], str] = {}
_CAPTION_FONT_OBJ_CACHE: dict[tuple[str, int], object] = {}


def _caption_font_lock():
    global _CAPTION_FONT_LOCK
    if _CAPTION_FONT_LOCK is None:
        import threading

        _CAPTION_FONT_LOCK = threading.Lock()
    return _CAPTION_FONT_LOCK


def _caption_font(text: str, size: int):
    from PIL import ImageFont

    from paths import active_font_overrides, cjk_regular, latin_regular

    cjk = any("\u4e00" <= ch <= "\u9fff" for ch in (text or ""))
    overrides = tuple(sorted(active_font_overrides().items()))
    env_key = os.environ.get("VF_FONT_CJK" if cjk else "VF_FONT_LATIN", "")
    fonts_dir = os.environ.get("VF_FONTSDIR", "")
    path_key = (cjk, overrides, env_key, fonts_dir)
    lock = _caption_font_lock()
    with lock:
        path = _CAPTION_FONT_PATH_CACHE.get(path_key)
    if path is None:
        path = (cjk_regular() if cjk else latin_regular()) or ""
        with lock:
            if len(_CAPTION_FONT_PATH_CACHE) >= 64:
                _CAPTION_FONT_PATH_CACHE.clear()
            _CAPTION_FONT_PATH_CACHE[path_key] = path
    if not path:
        return ImageFont.load_default()
    obj_key = (path, int(size))
    with lock:
        cached = _CAPTION_FONT_OBJ_CACHE.get(obj_key)
        if cached is not None:
            return cached
    try:
        loaded = ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()
    with lock:
        if len(_CAPTION_FONT_OBJ_CACHE) >= 128:
            _CAPTION_FONT_OBJ_CACHE.clear()
        _CAPTION_FONT_OBJ_CACHE[obj_key] = loaded
    return loaded


def _greedy_caption_line(text: str, font, max_w: float) -> list[str]:
    """Legacy greedy pixel fill (VF_CAPTION_GREEDY=1). Kept to reproduce old builds.

    CJK uses slide tokens (compounds like 门店 stay atomic). On overflow, step
    back to the last punctuation/space in the back half of the line so a word
    is not split across caption frames when a nearby break exists.
    """
    from PIL import Image, ImageDraw

    from slides import _BREAK_AFTER, _cjk_tokens

    body = (text or "").replace("\n", " ").strip()
    if not body:
        return [" "]
    probe = Image.new("RGB", (8, 8))
    try:
        draw = ImageDraw.Draw(probe)
        lines: list[str] = []
        if any("\u4e00" <= ch <= "\u9fff" for ch in body):
            cur: list[str] = []
            for tok in _cjk_tokens(body):
                trial = "".join(cur + [tok])
                if cur and draw.textlength(trial, font=font) > max_w:
                    cut = len(cur)
                    floor = max(1, int(len(cur) * 0.55))
                    for k in range(len(cur) - 1, floor - 1, -1):
                        if cur[k - 1][-1:] in _BREAK_AFTER or cur[k - 1][-1:].isspace():
                            cut = k
                            break
                    lines.append("".join(cur[:cut]))
                    cur = cur[cut:] + [tok]
                    while len(cur) > 1 and draw.textlength("".join(cur), font=font) > max_w:
                        lines.append("".join(cur[:-1]))
                        cur = cur[-1:]
                else:
                    cur.append(tok)
            if cur:
                lines.append("".join(cur))
        else:
            buf = ""
            for word in body.split():
                trial = (buf + " " + word).strip()
                if buf and draw.textlength(trial, font=font) > max_w:
                    lines.append(buf)
                    buf = word
                else:
                    buf = trial
            if buf:
                lines.append(buf)
        return lines or [body]
    finally:
        probe.close()


# Balanced caption breaking ------------------------------------------------
# A sentence that does not fit one card is cut into the fewest cards that fit,
# then the cut points are chosen to even out the card widths, prefer a break
# after Chinese / English clause punctuation and at word boundaries (jieba when
# importable), and never leave a short last card (an "orphan").

CAP_MIN_CJK = 4  # a card should carry at least this many CJK letters
CAP_MIN_WORDS = 3  # ... or this many English words
_CAP_CLAUSE = set("，、；：,;:—")
_CAP_STOP = set("。？！?!.…")
_CAP_WEAK_END = {
    "a", "an", "the", "of", "to", "in", "on", "at", "for", "and", "or", "but", "with", "by",
    "is", "are", "was", "be", "as", "that", "its", "your", "their", "his", "her", "our", "from",
}
_JIEBA = None


def _jieba():
    """jieba.cut when installed (optional dependency), else None."""
    global _JIEBA
    if _JIEBA is None:
        if os.environ.get("VF_NO_JIEBA", "").strip() in {"1", "true", "yes"}:
            _JIEBA = False
        else:
            try:
                import logging

                import jieba  # type: ignore

                jieba.setLogLevel(logging.ERROR)
                _JIEBA = jieba
            except Exception:  # noqa: BLE001
                _JIEBA = False
    return _JIEBA or None


def _word_ends(text: str) -> set[int] | None:
    seg = _jieba()
    if not seg:
        return None
    ends, pos = set(), 0
    try:
        for word in seg.cut(text, HMM=True):
            pos += len(word)
            ends.add(pos)
    except Exception:  # noqa: BLE001
        return None
    return ends if pos == len(text) else None


def _cjk_letters(text: str) -> int:
    return sum(1 for ch in (text or "") if ch.isalnum())


def _caption_units(body: str, keep_units: bool = False) -> tuple[list[str], bool]:
    """Unbreakable pieces of one sentence. Joining them gives the sentence back."""
    from slides import _cjk_tokens

    if any("\u4e00" <= ch <= "\u9fff" for ch in body):
        toks = _cjk_tokens(body)
        if "".join(toks) != body:
            return list(body), True
        ends = _word_ends(body)
        if not ends:
            return toks, True
        units: list[str] = []
        buf, pos = "", 0
        for tok in toks:
            buf += tok
            pos += len(tok)
            tail = tok.rstrip()
            if pos in ends or (tail and tail[-1] in _CAP_CLAUSE | _CAP_STOP) or tok != tail:
                units.append(buf)
                buf = ""
        if buf:
            units.append(buf)
        return units, True
    words = body.split()
    if keep_units:
        # "Cap. 448G" is one caption unit. The period is an abbreviation.
        glued: list[str] = []
        i = 0
        while i < len(words):
            word = words[i]
            nxt = words[i + 1] if i + 1 < len(words) else ""
            if word == "Cap." and nxt[:1].isdigit():
                glued.append(word + " " + nxt)
                i += 2
            else:
                glued.append(word)
                i += 1
        words = glued
    return [w + " " for w in words[:-1]] + words[-1:], False


def _card_short(piece: str, cjk: bool) -> bool:
    if cjk:
        return _cjk_letters(piece) < CAP_MIN_CJK
    return len(piece.split()) < CAP_MIN_WORDS


def balanced_cards(units: list[str], width, max_w: float, cjk: bool, max_cards: int = 0) -> list[str]:
    """Cut `units` into the fewest pieces with width(piece) <= max_w, choosing the
    cut points by dynamic programming: even widths, clause-punctuation breaks,
    no weak English line ends, no short (orphan) cards. `width` maps str -> float."""
    m = len(units)
    if m == 0:
        return []
    whole = "".join(units).strip()
    if m == 1 or width(whole) <= max_w:
        return [whole]
    pre = [""]
    for u in units:
        pre.append(pre[-1] + u)

    def piece(i: int, j: int) -> str:
        return pre[j][len(pre[i]):].strip()

    wcache: dict[tuple[int, int], float] = {}

    def w(i: int, j: int) -> float:
        key = (i, j)
        if key not in wcache:
            wcache[key] = width(piece(i, j))
        return wcache[key]

    # fewest cards that can fit (greedy count is optimal for the minimum)
    k, i = 0, 0
    while i < m:
        j = i + 1
        while j < m and w(i, j + 1) <= max_w:
            j += 1
        k += 1
        i = j
    if max_cards and k > max_cards:
        k = max_cards
    INF = float("inf")

    def cost(i: int, j: int, last: bool) -> float:
        span = w(i, j)
        if span > max_w and j - i > 1:
            return INF
        c = (1.0 - min(span, max_w) / max_w) ** 2
        text = piece(i, j)
        if _card_short(text, cjk):
            c += 6.0 if last else 3.0
        if not last:
            stripped = text.rstrip()
            tail = stripped[-1:] if stripped else ""
            if tail in _CAP_CLAUSE:
                c -= 0.12
            elif cjk:
                c += 0.06
            else:
                parts = text.split()
                if parts and parts[-1].lower().strip(",.;:") in _CAP_WEAK_END:
                    c += 0.10
        return c

    best = [[INF] * (m + 1) for _ in range(k + 1)]
    back = [[-1] * (m + 1) for _ in range(k + 1)]
    best[0][0] = 0.0
    for p in range(1, k + 1):
        is_last = p == k
        for j in range(p, m + 1):
            for i in range(j - 1, p - 2, -1):
                if j - i > 1 and w(i, j) > max_w:
                    break
                if best[p - 1][i] == INF:
                    continue
                c = cost(i, j, is_last)
                if c == INF:
                    continue
                total = best[p - 1][i] + c
                if total < best[p][j]:
                    best[p][j] = total
                    back[p][j] = i
    if best[k][m] == INF:
        return [whole]
    cuts, j = [], m
    for p in range(k, 0, -1):
        i = back[p][j]
        cuts.append((i, j))
        j = i
    return [piece(i, j) for i, j in reversed(cuts) if piece(i, j)]


def _wrap_caption_line(
    text: str,
    font,
    max_w: float,
    keep_units: bool = False,
    *,
    draw=None,
) -> list[str]:
    """One sentence -> single-line caption cards (balanced; VF_CAPTION_GREEDY=1 for legacy)."""
    from PIL import Image, ImageDraw

    if os.environ.get("VF_CAPTION_GREEDY", "").strip() in {"1", "true", "yes"}:
        return _greedy_caption_line(text, font, max_w)
    body = (text or "").replace("\n", " ").strip()
    if not body:
        return [" "]
    owned_probe = None
    try:
        if draw is None:
            owned_probe = Image.new("RGB", (8, 8))
            draw = ImageDraw.Draw(owned_probe)
        units, cjk = _caption_units(body, keep_units)
        out = balanced_cards(units, lambda s: draw.textlength(s, font=font), max_w, cjk)
        if any(draw.textlength(p, font=font) > max_w for p in out if len(p) > 1) and len(out) > 0:
            # a unit wider than a card (very long word): fall back to the legacy fill
            return _greedy_caption_line(text, font, max_w)
        return out or [body]
    finally:
        if owned_probe is not None:
            owned_probe.close()


def caption_wrap_width(
    frame_size: tuple[int, int] | None = None,
    max_width: float | None = None,
) -> float:
    """Inner caption-card width used to wrap a line.

    Landscape stays ``CAPTION_PILL_MAX - 2 * CAPTION_PAD_X`` (1124 px). A
    1080-wide portrait card uses the same pill math as ``_caption_card`` (960 px).
    """
    if max_width is not None:
        return float(max_width)
    frame_w = 1920 if frame_size is None else int(frame_size[0])
    max_pill_w = (
        CAPTION_PILL_MAX
        if frame_w >= 1920
        else max(280, min(CAPTION_PILL_MAX, frame_w - 64))
    )
    return float(max_pill_w - 2 * CAPTION_PAD_X)


def caption_orphans(
    text: str,
    frame_size: tuple[int, int] | None = None,
    max_width: float | None = None,
) -> list[str]:
    """Sentences whose last caption card is short (<=2 EN words / <=3 CJK letters)."""
    from PIL import Image, ImageDraw

    size = int(os.environ.get("VF_CAPTION_SIZE", CAPTION_SIZE_DEFAULT) or CAPTION_SIZE_DEFAULT)
    body = (text or "").replace("\n", " ").strip()
    if not body:
        return []
    font = _caption_font(body, max(CAPTION_SIZE_MIN, min(CAPTION_SIZE_MAX, size)))
    max_w = caption_wrap_width(frame_size, max_width)
    bad = []
    probe = Image.new("RGB", (8, 8))
    try:
        draw = ImageDraw.Draw(probe)
        for sent in _sentences(body):
            bits = [b for b in _wrap_caption_line(sent, font, max_w, draw=draw) if b.strip()]
            if len(bits) < 2:
                continue
            last = bits[-1]
            short = _cjk_letters(last) <= 3 if _is_cjk(last) else len(last.split()) <= 2
            if short:
                bad.append(" | ".join(bits))
    finally:
        probe.close()
    return bad


def caption_line_count() -> int:
    """How many wrapped lines one caption card may hold.

    The default is one line, so existing lessons keep one card per wrap piece.
    ``VF_CAPTION_LINES`` may raise that to two or three. A lesson may also set
    ``caption_lines``; :func:`caption_lines_for` applies it for that build only.
    """
    override = _CAPTION_LINES_OVERRIDE.get()
    if override is not None:
        return max(1, min(3, int(override)))
    raw = os.environ.get("VF_CAPTION_LINES", CAPTION_LINES_DEFAULT) or CAPTION_LINES_DEFAULT
    try:
        count = int(raw)
    except ValueError:
        count = 1
    return max(1, min(3, count))


def caption_lines_env_value() -> str:
    """Effective caption_lines string for cache keys without mutating os.environ."""
    override = _CAPTION_LINES_OVERRIDE.get()
    if override is not None:
        return str(max(1, min(3, int(override))))
    return os.environ.get("VF_CAPTION_LINES", "")


def caption_lines_for(lesson: dict | None):
    """Apply a lesson's ``caption_lines`` for the current context, then restore.

    Omitting the field leaves ``VF_CAPTION_LINES`` and the active override untouched.
    """
    from contextlib import contextmanager

    @contextmanager
    def scope():
        raw = None if not isinstance(lesson, dict) else lesson.get("caption_lines")
        if raw is None or str(raw).strip() == "":
            yield
            return
        token = _CAPTION_LINES_OVERRIDE.set(max(1, min(3, int(raw))))
        try:
            yield
        finally:
            _CAPTION_LINES_OVERRIDE.reset(token)

    return scope()


def caption_pages(
    text: str,
    keep_units: bool = False,
    frame_size: tuple[int, int] | None = None,
    max_width: float | None = None,
) -> list[str]:
    """Sentence-first cards. Default one line; extra wrap pieces become new cards.

    ``frame_size`` defaults to landscape ``(1920, 1080)`` so existing 16:9
    callers keep the 1124 px wrap. Portrait ``(1080, 1920)`` wraps at 960 px.
    """
    from PIL import Image, ImageDraw

    size = int(os.environ.get("VF_CAPTION_SIZE", CAPTION_SIZE_DEFAULT) or CAPTION_SIZE_DEFAULT)
    size = max(CAPTION_SIZE_MIN, min(CAPTION_SIZE_MAX, size))
    max_lines = caption_line_count()
    body = (text or "").replace("\n", " ").strip()
    if not body:
        return [" "]
    font = _caption_font(body, size)
    max_w = caption_wrap_width(frame_size, max_width)
    pages: list[str] = []
    probe = Image.new("RGB", (8, 8))
    try:
        draw = ImageDraw.Draw(probe)
        for sent in _sentences(body, keep_units):
            bits = _wrap_caption_line(sent, font, max_w, keep_units, draw=draw)
            if max_lines <= 1:
                pages.extend(bits)
            else:
                for i in range(0, len(bits), max_lines):
                    pages.append("\n".join(bits[i : i + max_lines]))
    finally:
        probe.close()
    glued: list[str] = []
    punct = set("，。、．；：？！…—～,.;:!?")
    for page in pages:
        piece = page.strip()
        if not piece:
            continue
        if glued and all(ch in punct for ch in piece):
            glued[-1] = glued[-1] + piece
        else:
            glued.append(page)
    return glued or [body]


def _is_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def shield_clock_abbr(text: str) -> str:
    """Hide the period inside a.m. and p.m. so it is not read as a sentence end.

    The period after the m still ends the sentence: "Write a.m. Then stop."
    A decimal point is a different case and is left untouched.
    """
    import re

    return re.sub(r"([AaPp])\.(?=[Mm](?![A-Za-z]))", "\\1\uE000", text or "")


def restore_clock_abbr(text: str) -> str:
    return (text or "").replace("\uE000", ".")


def _sentences(text: str, keep_units: bool = False) -> list[str]:
    import re

    body = (text or "").replace("\n", " ").strip()
    if not body:
        return [""]
    # Opt-in for What-is speech. Other lessons keep the old breaks.
    # A period glued to a closing quote is not a sentence end ("drone.").
    # "Cap." before a chapter number is an abbreviation, not a sentence end.
    if keep_units:
        body = re.sub(r"\.(?=[\"'”’])", "\uE000", body)
        body = re.sub(r"\bCap\.\s+(?=\d)", "Cap\uE001", body)
    # A full stop between digits is a decimal point (0.10, 3.5), not a sentence end.
    # The period inside a.m. / p.m. is shielded first, then restored.
    shielded = shield_clock_abbr(body)
    parts = re.split(r"(?<=[。？！?!])\s*|(?<=\.)(?!\d)\s*", shielded)
    out = []
    for part in parts:
        piece = restore_clock_abbr(part.strip())
        if keep_units:
            piece = piece.replace("\uE001", ". ").replace("\uE000", ".")
        if piece:
            out.append(piece)
    return out or [body]


def _halve(text: str) -> list[str]:
    import re

    body = (text or "").strip()
    if len(body) < 8:
        return [body]
    bits = [p.strip() for p in re.split(r"(?<=[，,;；、])\s*", body) if p.strip()]
    if len(bits) >= 2:
        mid = max(1, len(bits) // 2)
        join = "" if _is_cjk(body) else " "
        return [join.join(bits[:mid]).strip(), join.join(bits[mid:]).strip()]
    cut = max(1, len(body) // 2)
    if not _is_cjk(body):
        sp = body.rfind(" ", 0, cut)
        if sp >= 4:
            cut = sp
    else:
        # Prefer a nearby punctuation break; never cut inside digits or a kept compound.
        from slides import _CJK_COMPOUNDS

        best = None
        lo, hi = max(1, cut - 8), min(len(body) - 1, cut + 8)
        for i in range(lo, hi + 1):
            if body[i - 1] in "，、；; ":
                dist = abs(i - cut)
                if best is None or dist < best[0]:
                    best = (dist, i)
        if best:
            cut = best[1]
        # Nudge out of a digit run or a known compound straddling the cut.
        for _ in range(4):
            if cut < len(body) and body[cut - 1 : cut + 1] in _CJK_COMPOUNDS:
                cut += 1
                continue
            if cut < len(body) and body[cut].isdigit() and body[cut - 1].isdigit():
                cut += 1
                continue
            if cut > 1 and body[cut - 1].isdigit() and cut < len(body) and (body[cut].isdigit() or body[cut] in ",."):
                cut += 1
                continue
            break
    left, right = body[:cut].strip(), body[cut:].strip()
    return [p for p in (left, right) if p] or [body]


def script_chunks(text: str, n: int) -> list[str]:
    """Cut a spoken line into n pieces with similar content weight.

    Used so each stage card gets its own caption, and English / Chinese
    advance through the argument together instead of by pixel wrap.
    """
    body = (text or "").replace("\n", " ").strip()
    n = max(1, int(n))
    if n == 1:
        return [body or " "]
    parts = _sentences(body)
    while len(parts) < n:
        i = max(range(len(parts)), key=lambda k: len(parts[k]))
        split = _halve(parts[i])
        if len(split) < 2:
            break
        parts[i : i + 1] = split
    join = "" if _is_cjk(body) else " "
    if len(parts) <= n:
        while len(parts) < n:
            parts.append(parts[-1] if parts else " ")
        return [p.strip() or " " for p in parts[:n]]
    q, r = divmod(len(parts), n)
    out: list[str] = []
    k = 0
    for i in range(n):
        take = q + (1 if i < r else 0)
        out.append(join.join(parts[k : k + take]).strip() or " ")
        k += take
    return out


def split_beat_cues(
    start: float,
    duration: float,
    text: str,
    pages: list[str] | None = None,
    holds: list[float] | None = None,
    frame_size: tuple[int, int] | None = None,
) -> list[tuple[float, float, str]]:
    """One cue per caption page, timed across the beat or given stage holds."""
    pages = list(pages) if pages else caption_pages(text, frame_size=frame_size)
    if holds and len(holds) == len(pages):
        t = start
        held: list[tuple[float, float, str]] = []
        for hold, page in zip(holds, pages):
            h = max(float(hold), 0.001)
            span = max(h - 0.02, min(h, 0.35))
            held.append((t, t + span, page))
            t += float(hold)
        return held
    usable = max(float(duration) - 0.05, 0.4 * len(pages))
    if len(pages) == 1:
        return [(start, start + usable, pages[0])]
    weights = [max(len(p.replace("\n", "")), 1) for p in pages]
    total_w = sum(weights)
    t = start
    out: list[tuple[float, float, str]] = []
    for i, (page, weight) in enumerate(zip(pages, weights)):
        if i == len(pages) - 1:
            end = start + usable
        else:
            end = t + usable * weight / total_w
        if end <= t:
            end = t + 0.4
        out.append((t, end, page))
        t = end
    return out


def _break_caption(text: str, width: int = 22) -> str:
    """SRT line breaks for one card, using the same pixel wrap as burn-in.

    ``width`` is kept so existing callers stay valid. Wrapping follows
    :func:`caption_pages` (frame width, ``VF_CAPTION_SIZE``, ``caption_lines``).
    Legacy character-count hard cut: VF_CAPTION_GREEDY=1 still uses ``width``.
    """
    text = (text or "").strip()
    if os.environ.get("VF_CAPTION_GREEDY", "").strip() in {"1", "true", "yes"}:
        return _break_caption_legacy(text, width)
    if not text:
        return text
    pages = caption_srt_pages(text)
    if not pages:
        return text
    if len(pages) == 1:
        return pages[0]
    return "\n".join(pages)


def _break_caption_legacy(text: str, width: int = 22) -> str:
    text = text.strip()
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        lines = []
        buf = ""
        for ch in text:
            buf += ch
            if len(buf) >= width:
                lines.append(buf)
                buf = ""
        if buf:
            lines.append(buf)
        return "\n".join(lines[:3])
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if len(trial) <= 42:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return "\n".join(lines[:3])


def mux_cell(
    silent: Path,
    audio: Path,
    srt: Path,
    out_path: Path,
    fontsdir: str,
    cues: list[tuple[float, float, str]] | None = None,
    size: tuple[int, int] | None = None,
) -> Path:
    """Mux audio onto the silent master and burn captions via PNG overlays.

    Avoids ffmpeg's subtitles filter. imageio-ffmpeg on Windows often
    ships without libass, and Windows path escaping for subtitles= fails.
    """
    del fontsdir
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if cues is None:
        cues = _parse_srt(srt)
    cap_dir = out_path.parent.parent / "captions" / out_path.stem
    cap_dir.mkdir(parents=True, exist_ok=True)
    frame_w, frame_h = (1920, 1080) if size is None else (int(size[0]), int(size[1]))
    cards = [
        _caption_card(text, cap_dir / f"{i:02d}.png", frame_w, frame_h)
        for i, (*_, text) in enumerate(cues)
    ]
    tmp = out_path.with_suffix(".tmp.mp4")
    cmd: list[str] = ["-y", "-i", str(silent), "-i", str(audio)]
    for card in cards:
        cmd += ["-loop", "1", "-i", str(card)]
    filter_parts = []
    last = "0:v"
    for i, (start, end, _text) in enumerate(cues):
        src = f"{i + 2}:v"
        nxt = "vout" if i == len(cues) - 1 else f"v{i}"
        filter_parts.append(
            f"[{last}][{src}]overlay=0:H-h:enable='between(t,{start:.3f},{end:.3f})'[{nxt}]"
        )
        last = nxt
    cmd += [
        "-filter_complex",
        ";".join(filter_parts) if filter_parts else "null",
        "-map",
        "[vout]" if filter_parts else "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-crf",
        "20",
        "-preset",
        "medium",
        "-threads",
        "4",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-shortest",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    try:
        check_call(cmd)
        return atomic_replace(tmp, out_path)
    finally:
        _unlink_quiet(tmp)


def _render_caption_card(text: str, frame_w: int = 1920, frame_h: int = 1080):
    """Render a full-frame transparent RGBA overlay with a bottom caption chip."""
    from PIL import Image, ImageDraw

    size = int(os.environ.get("VF_CAPTION_SIZE", CAPTION_SIZE_DEFAULT) or CAPTION_SIZE_DEFAULT)
    size = max(CAPTION_SIZE_MIN, min(CAPTION_SIZE_MAX, size))
    align = (os.environ.get("VF_CAPTION_ALIGN", "center") or "center").lower()
    opacity = int(os.environ.get("VF_CAPTION_OPACITY", "72") or 72)
    opacity = max(30, min(90, opacity))
    line_h = max(30, int(size * 1.28))
    frame_w, frame_h = int(frame_w), int(frame_h)
    pad_x, pad_y = CAPTION_PAD_X, CAPTION_VERTICAL_PAD
    # Landscape keeps the factory 1180 px pill. A 1080-wide phone card cannot.
    max_w = caption_wrap_width((frame_w, frame_h))
    max_pill_w = max_w + 2 * pad_x
    from slides import draw_mixed, mixed_length

    raw = (text or "").strip() or " "
    given = [ln.strip() for ln in raw.splitlines() if ln.strip()] or [" "]
    probe_img = Image.new("RGBA", (8, 8))
    img = None
    try:
        probe = ImageDraw.Draw(probe_img)
        fitted = list(given)
        while size > 24:
            if all(mixed_length(probe, ln, size) <= max_w for ln in fitted):
                break
            size -= 2
            line_h = max(30, int(size * 1.28))
        text_w = max(mixed_length(probe, ln, size) for ln in fitted)
        pill_w = int(min(max_pill_w, max(280, text_w + 2 * pad_x)))
        pill_h = int(2 * pad_y + line_h * len(fitted))
        img = Image.new("RGBA", (frame_w, frame_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        x0 = (frame_w - pill_w) // 2
        y0 = frame_h - pill_h - CAPTION_BOTTOM_PAD
        alpha = int(round(255 * opacity / 100))
        draw.rounded_rectangle([x0, y0, x0 + pill_w, y0 + pill_h], radius=18, fill=(16, 15, 10, alpha))
        y = y0 + pad_y
        for ln in fitted:
            tw = mixed_length(draw, ln, size)
            x: float
            if align == "left":
                x = float(x0 + pad_x)
            elif align == "right":
                x = float(x0 + pill_w - pad_x) - tw
            else:
                x = x0 + (pill_w - tw) / 2
            draw_mixed(draw, (x, y), ln, size, (255, 255, 255, 255), False)
            y += line_h
        result = img
        img = None
        return result
    finally:
        probe_img.close()
        if img is not None:
            img.close()


def _caption_card(text: str, dest: Path, frame_w: int = 1920, frame_h: int = 1080) -> Path:
    """Full-frame transparent overlay with a compact caption chip at the bottom."""
    img = _render_caption_card(text, frame_w, frame_h)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.save(dest)
        return dest
    finally:
        img.close()


def _parse_srt(path: Path) -> list[tuple[float, float, str]]:
    def to_s(stamp: str) -> float:
        left, ms = stamp.replace(",", ".").rsplit(".", 1)
        h, m, s = left.split(":")
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000

    cues: list[tuple[float, float, str]] = []
    for block in path.read_text(encoding="utf-8").strip().split("\n\n"):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if len(lines) < 2 or "-->" not in lines[1]:
            continue
        start_s, end_s = [p.strip() for p in lines[1].split("-->")]
        cues.append((to_s(start_s), to_s(end_s), "\n".join(lines[2:])))
    return cues


def clip_fps() -> int:
    """Still slides do not need 30 fps. Default 15; set VF_FPS=30 for the old look."""
    raw = os.environ.get("VF_FPS", "15")
    try:
        fps = int(float(str(raw).strip() or "15"))
    except ValueError:
        fps = 15
    if fps < 10:
        return 15
    if fps > 30:
        return 30
    return fps


def clip_v_args() -> list[str]:
    fps = clip_fps()
    return [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-r",
        str(fps),
        "-pix_fmt",
        "yuv420p",
        "-video_track_timescale",
        str(fps * 1000),
    ]


# Prefer clip_v_args() so VF_FPS is read at encode time.
CLIP_A = [
    "-c:a",
    "aac",
    "-ar",
    "48000",
    "-ac",
    "2",
    "-b:a",
    "128k",
]


def caption_stamp_key(
    slide: Path,
    text: str,
    frame_w: int,
    frame_h: int,
) -> str:
    """Content-addressed stamp for a captioned still. Ignores mtime."""
    import os

    from cache import digest_obj, file_fingerprint

    key_payload = {
        "slide": file_fingerprint(slide),
        "text": text,
        "size": os.environ.get("VF_CAPTION_SIZE", CAPTION_SIZE_DEFAULT),
        "align": os.environ.get("VF_CAPTION_ALIGN", "center"),
        "lines": str(caption_line_count()),
        "pill": CAPTION_PILL_MAX,
        "opacity": os.environ.get("VF_CAPTION_OPACITY", "72"),
        "bar": os.environ.get("VF_CAPTION_BAR", ""),
        "v": "2026-09-19-mixed-caption",
    }
    # Existing 16:9 caption stamps stay unchanged. Portrait cards add the frame.
    if (int(frame_w), int(frame_h)) != (1920, 1080):
        key_payload["frame"] = [int(frame_w), int(frame_h)]
    return digest_obj(key_payload)


def stamp_caption(
    slide: Path,
    text: str,
    dest: Path,
    frame_w: int | None = None,
    frame_h: int | None = None,
) -> Path:
    from PIL import Image

    from cache import png_readable, stamp_ok, write_mark

    if frame_w is None or frame_h is None:
        with Image.open(slide) as probe:
            slide_w, slide_h = probe.size
        frame_w = int(frame_w or slide_w)
        frame_h = int(frame_h or slide_h)
    else:
        frame_w, frame_h = int(frame_w), int(frame_h)

    key = caption_stamp_key(slide, text, frame_w, frame_h)
    if stamp_ok(dest, key) and png_readable(dest):
        return dest

    opened_slide = None
    base = None
    overlay = None
    try:
        overlay = _render_caption_card(text, frame_w, frame_h)
        opened_slide = Image.open(slide)
        base = opened_slide.convert("RGBA")
        if overlay.size != base.size:
            resized = overlay.resize(base.size)
            overlay.close()
            overlay = resized
        base.alpha_composite(overlay)
        dest.parent.mkdir(parents=True, exist_ok=True)
        rgb = base.convert("RGB")
        try:
            rgb.save(dest, "PNG")
        finally:
            rgb.close()
        write_mark(dest, key)
        return dest
    finally:
        for image in (opened_slide, base, overlay):
            if image is not None:
                image.close()


def page_speech_weight(page: str) -> float:
    """Same units as the voice estimate: English words / CJK characters."""
    body = (page or "").replace("\n", " ").strip()
    if not body:
        return 1.0
    if any("\u4e00" <= ch <= "\u9fff" for ch in body):
        return max(len(body), 1) / 4.2
    return max(len(body.split()), 1) / 2.3


def page_holds(duration: float, pages: list[str]) -> list[float]:
    """Split the beat audio across pages by spoken weight. Holds sum to duration."""
    duration = max(float(duration), 0.05)
    n = max(1, len(pages))
    if n == 1:
        return [duration]
    weights = [page_speech_weight(p) for p in pages]
    total_w = sum(weights)
    raw = [duration * w / total_w for w in weights]
    floor = min(0.9, duration / (n * 1.2))
    raw = [max(h, floor) for h in raw]
    scale = duration / max(sum(raw), 0.05)
    holds = [h * scale for h in raw]
    holds[-1] = duration - sum(holds[:-1])
    return holds


def _caption_letters(text: str) -> str:
    """Alphanumerics used to align caption cards with spoken words.

    TTS word text may drop punctuation, so a script comma or period
    must not fail the match. CJK characters count as alphanumeric.
    """
    return "".join(ch for ch in (text or "") if ch.isalnum())


def _align_letter(ch: str) -> str:
    """Compare letters after NFKC and case folding. One character in, one out."""
    folded = unicodedata.normalize("NFKC", ch).lower()
    return folded[:1] if folded else ch


def _letters_match(left: str, right: str) -> bool:
    return left == right or _align_letter(left) == _align_letter(right)


CAP_TIME_WORDS = "tts-words"
CAP_TIME_WEIGHT = "speech-weight"

ALIGN_EMPTY_PAGES = "empty_pages"
ALIGN_EMPTY_WORDS = "empty_words"
ALIGN_INVALID_WORDS = "invalid_words"
ALIGN_BLANK_PAGE = "blank_page"
ALIGN_LETTER_MISMATCH = "letter_mismatch"
ALIGN_LEFTOVER_WORDS = "leftover_words"
ALIGN_NON_MONOTONIC = "non_monotonic"
ALIGN_TOLERANCE_EXCEEDED = "tolerance_exceeded"
ALIGN_AMBIGUOUS = "ambiguous"
ALIGN_DEGENERATE = "degenerate_holds"

# Fuzzy recovery stays inside a few edits. A whole extra sentence is leftover
# speech or a slide onto the next card, and must fall back.
_ALIGN_BUDGET_CAP = 8
_ALIGN_PAGE_CAP = 3
_ALIGN_MIN_MATCH_RATIO = 0.6


class WordTimeAlign(NamedTuple):
    """Caption holds from word times, or a structured fallback reason."""

    holds: list[float] | None
    reason: str | None
    edits: int = 0


def _letter_starts(words: list[dict]) -> list[tuple[str, float]] | None:
    """One (character, start-second) per spoken letter.

    Letters inside a single Edge word share that word's span evenly, so a
    caption wrap can cut a CJK token without losing the match.
    """
    out: list[tuple[str, float]] = []
    for word in words:
        if not isinstance(word, dict):
            return None
        try:
            start = float(word["start"])
            end = float(word["end"])
        except (KeyError, TypeError, ValueError):
            return None
        if start < 0 or end < start:
            return None
        letters = _caption_letters(str(word.get("text") or ""))
        if not letters:
            continue
        step = (end - start) / len(letters)
        for i, ch in enumerate(letters):
            out.append((ch, start + i * step))
    return out


def _align_budget(n_caption: int, n_spoken: int) -> int:
    n = max(int(n_caption), int(n_spoken), 1)
    return max(1, min(_ALIGN_BUDGET_CAP, (n + 9) // 10))


def _page_edit_cap(page_len: int, remain_budget: int) -> int:
    local = 1 if page_len < 6 else max(1, min(_ALIGN_PAGE_CAP, (page_len + 4) // 5))
    return max(0, min(int(remain_budget), local))


def _fold_letters(text: str) -> str:
    return "".join(_align_letter(ch) for ch in text)


def _edit_matrix(target: str, spoken: str, *, _folded: bool = False) -> list[list[int]]:
    t = target if _folded else _fold_letters(target)
    s = spoken if _folded else _fold_letters(spoken)
    n, m = len(t), len(s)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = i
    for j in range(1, m + 1):
        dp[0][j] = j
    for i, tch in enumerate(t, start=1):
        row = dp[i]
        prev = dp[i - 1]
        for j, sch in enumerate(s, start=1):
            cost = 0 if tch == sch else 1
            row[j] = min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + cost)
    return dp


def _trace_align(
    target: str,
    spoken: str,
    dp: list[list[int]],
    end: int,
    *,
    _folded: bool = False,
) -> tuple[int, int, int | None]:
    """Walk one alignment. Returns (edits, exact matches, first mapped spoken index)."""
    t = target if _folded else _fold_letters(target)
    s = spoken if _folded else _fold_letters(spoken)
    i, j = len(t), int(end)
    matches = 0
    first_mapped: int | None = None
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            cost = 0 if t[i - 1] == s[j - 1] else 1
            if dp[i][j] == dp[i - 1][j - 1] + cost:
                if cost == 0:
                    matches += 1
                first_mapped = j - 1
                i -= 1
                j -= 1
                continue
        if i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            i -= 1
            continue
        if j > 0 and dp[i][j] == dp[i][j - 1] + 1:
            j -= 1
            continue
        break
    return dp[len(t)][int(end)], matches, first_mapped


def _best_prefix_cost(target: str, spoken: str, cap: int, *, _folded: bool = False) -> int:
    if not target:
        return 0
    if not spoken:
        return len(target)
    window = min(len(spoken), len(target) + cap)
    dp = _edit_matrix(target, spoken[:window], _folded=_folded)
    return min(dp[len(target)][end] for end in range(1, window + 1))


def _choose_prefix_end(
    target: str,
    remain: str,
    cap: int,
    next_target: str | None,
    next_cap: int,
    *,
    dp: list[list[int]] | None = None,
    _folded: bool = False,
) -> tuple[int, int] | None:
    """Best spoken prefix for a non-final card.

    Lowest edit cost wins. Ties look at the next card so a skipped letter
    does not pull the following sentence onto this one. Distant prefixes
    with the same combined cost are ambiguous.
    """
    t = target if _folded else _fold_letters(target)
    r = remain if _folded else _fold_letters(remain)
    nt = (_fold_letters(next_target) if not _folded else next_target) if next_target else None
    window = min(len(r), len(t) + cap)
    if dp is None:
        dp = _edit_matrix(t, r[:window], _folded=True)
    scored: list[tuple[int, int, int, int]] = []
    for end in range(1, window + 1):
        dist = dp[len(t)][end]
        if dist > cap:
            continue
        look = 0
        if nt:
            look = _best_prefix_cost(nt, r[end:], next_cap, _folded=True)
        scored.append((dist + look, dist, abs(end - len(t)), end))
    if not scored:
        return None
    scored.sort()
    best_total, dist, _gap, end = scored[0]
    rivals = [other for total, _d, _g, other in scored[1:] if total == best_total and abs(other - end) > 1]
    if rivals:
        return None
    return end, dist


def _page_alignment_ok(page_len: int, edits: int, matches: int, cap: int) -> bool:
    if page_len <= 0 or edits > cap:
        return False
    if matches < 1:
        return False
    need = max(1, int(page_len * _ALIGN_MIN_MATCH_RATIO + 0.999), page_len - cap)
    return matches >= min(page_len, need)


def _holds_from_page_starts(
    duration: float,
    pages: list[str],
    page_starts: list[float],
) -> tuple[list[float] | None, str | None]:
    duration = max(float(duration), 0.05)
    if any(t < -0.02 for t in page_starts):
        return None, ALIGN_NON_MONOTONIC
    if any(page_starts[i] + 1e-3 < page_starts[i - 1] for i in range(1, len(page_starts))):
        return None, ALIGN_NON_MONOTONIC
    if len(pages) == 1:
        return [duration], None
    if any(t > duration + 1e-3 for t in page_starts[1:]):
        return None, ALIGN_DEGENERATE
    bounds = [0.0]
    for raw in page_starts[1:]:
        t = min(max(raw, bounds[-1]), duration)
        if t <= bounds[-1] + 1e-3:
            return None, ALIGN_DEGENERATE
        bounds.append(t)
    holds = [bounds[i + 1] - bounds[i] for i in range(len(bounds) - 1)]
    holds.append(duration - bounds[-1])
    if holds[-1] <= 1e-3 or any(h < 0 for h in holds):
        return None, ALIGN_DEGENERATE
    return holds, None


def _exact_page_starts(
    pages: list[str],
    letters: list[tuple[str, float]],
) -> list[float] | None:
    cursor = 0
    page_starts: list[float] = []
    for page in pages:
        chars = _caption_letters(page)
        if not chars:
            return None
        first_t: float | None = None
        for ch in chars:
            if cursor >= len(letters) or letters[cursor][0] != ch:
                return None
            if first_t is None:
                first_t = letters[cursor][1]
            cursor += 1
        if first_t is None:
            return None
        page_starts.append(first_t)
    if cursor != len(letters):
        return None
    return page_starts


def _tolerant_page_starts(
    pages: list[str],
    letters: list[tuple[str, float]],
) -> tuple[list[float] | None, str | None, int]:
    spoken = "".join(ch for ch, _t in letters)
    spoken_folded = _fold_letters(spoken)
    folded_pages = [_fold_letters(_caption_letters(page)) for page in pages]
    caption_len = sum(len(p) for p in folded_pages)
    budget = _align_budget(caption_len, len(spoken_folded))
    cursor = 0
    used = 0
    page_starts: list[float] = []
    last_index = len(pages) - 1
    for index in range(len(pages)):
        target = folded_pages[index]
        if not target:
            return None, ALIGN_BLANK_PAGE, used
        remain = spoken_folded[cursor:]
        if not remain:
            return None, ALIGN_LETTER_MISMATCH, used
        cap = _page_edit_cap(len(target), budget - used)
        if index < last_index:
            window = min(len(remain), len(target) + cap)
            dp = _edit_matrix(target, remain[:window], _folded=True)
            next_target = folded_pages[index + 1]
            next_cap = _page_edit_cap(len(next_target), budget - used)
            chosen = _choose_prefix_end(
                target,
                remain,
                cap,
                next_target,
                next_cap,
                dp=dp,
                _folded=True,
            )
            if chosen is None:
                # No prefix stayed inside the card budget, or two distant
                # prefixes scored the same. Either way, do not guess.
                best = min((dp[len(target)][end] for end in range(1, window + 1)), default=cap + 1)
                if best > cap:
                    return None, ALIGN_TOLERANCE_EXCEEDED, used
                return None, ALIGN_AMBIGUOUS, used
            end, dist = chosen
        else:
            dp = _edit_matrix(target, remain, _folded=True)
            end, dist = len(remain), dp[len(target)][len(remain)]
            extra = len(remain) - len(target)
            if extra > budget and dist > cap:
                return None, ALIGN_LEFTOVER_WORDS, used
        edits, matches, first_mapped = _trace_align(target, remain, dp, end, _folded=True)
        if first_mapped is None or not _page_alignment_ok(len(target), edits, matches, cap):
            if index == last_index and len(remain) > len(target) + cap:
                return None, ALIGN_LEFTOVER_WORDS, used
            if edits > cap or dist > cap:
                return None, ALIGN_TOLERANCE_EXCEEDED, used
            return None, ALIGN_LETTER_MISMATCH, used
        used += edits
        if used > budget:
            return None, ALIGN_TOLERANCE_EXCEEDED, used
        start_at = cursor + first_mapped
        if start_at < 0 or start_at >= len(letters):
            return None, ALIGN_LETTER_MISMATCH, used
        # A later card must start after the previous card's first letter, and
        # the consumed span must stay next to the sequential cursor.
        if page_starts and letters[start_at][1] + 1e-3 < page_starts[-1]:
            return None, ALIGN_NON_MONOTONIC, used
        if first_mapped > cap:
            return None, ALIGN_AMBIGUOUS, used
        page_starts.append(letters[start_at][1])
        cursor += end
        if index < last_index and cursor >= len(letters):
            return None, ALIGN_LETTER_MISMATCH, used
    leftover = len(letters) - cursor
    if leftover > 0:
        return None, ALIGN_LEFTOVER_WORDS, used
    return page_starts, None, used


def align_word_times(duration: float, pages: list[str], words: list[dict] | None) -> WordTimeAlign:
    """Align spoken word times to caption pages.

    Exact letter matches keep the previous holds. Minor punctuation,
    case, NFKC, skipped, extra, or substituted letters can still recover
    when the edit cost stays inside a bounded budget and each card stays
    on its own sequential span. Anything larger, ambiguous, or
    non-monotonic falls back with a structured reason.
    """
    if not pages:
        return WordTimeAlign(None, ALIGN_EMPTY_PAGES)
    if not words:
        return WordTimeAlign(None, ALIGN_EMPTY_WORDS)
    letters = _letter_starts(words)
    if letters is None:
        return WordTimeAlign(None, ALIGN_INVALID_WORDS)
    if not letters:
        return WordTimeAlign(None, ALIGN_EMPTY_WORDS)
    if any(letters[i][1] + 1e-6 < letters[i - 1][1] for i in range(1, len(letters))):
        return WordTimeAlign(None, ALIGN_NON_MONOTONIC)
    if any(not _caption_letters(page) for page in pages):
        return WordTimeAlign(None, ALIGN_BLANK_PAGE)

    exact = _exact_page_starts(pages, letters)
    if exact is not None:
        holds, reason = _holds_from_page_starts(duration, pages, exact)
        if holds is not None:
            return WordTimeAlign(holds, None, 0)
        return WordTimeAlign(None, reason or ALIGN_DEGENERATE, 0)

    starts, reason, edits = _tolerant_page_starts(pages, letters)
    if starts is None:
        return WordTimeAlign(None, reason or ALIGN_LETTER_MISMATCH, edits)
    holds, hold_reason = _holds_from_page_starts(duration, pages, starts)
    if holds is None:
        return WordTimeAlign(None, hold_reason or ALIGN_DEGENERATE, edits)
    return WordTimeAlign(holds, None, edits)


def holds_from_word_times(duration: float, pages: list[str], words: list[dict]) -> list[float] | None:
    """Tile `duration` by caption pages using word times.

    Returns None when the word letter stream does not match the pages.
    The first card owns any leading silence. The last card runs through
    trailing and pad silence to the full beat length.
    """
    return align_word_times(duration, pages, words).holds


def holds_for_pages(
    duration: float,
    pages: list[str],
    words: list[dict] | None = None,
) -> tuple[list[float], str]:
    """Prefer TTS word times. Fall back to speech-weight when they do not fit."""
    if words:
        timed = holds_from_word_times(duration, pages, words)
        if timed is not None:
            return timed, CAP_TIME_WORDS
    return page_holds(duration, pages), CAP_TIME_WEIGHT


def _split_sentences(text: str) -> list[str]:
    raw = shield_clock_abbr((text or "").strip())
    if not raw:
        return []
    parts: list[str] = []
    buf = []
    for i, ch in enumerate(raw):
        buf.append(ch)
        if ch == "." and 0 < i < len(raw) - 1 and raw[i - 1].isdigit() and raw[i + 1].isdigit():
            continue  # decimal point (0.10), not a sentence end
        if ch in ".!?。！？":
            bit = restore_clock_abbr("".join(buf).strip())
            if bit:
                parts.append(bit)
            buf = []
    tail = restore_clock_abbr("".join(buf).strip())
    if tail:
        parts.append(tail)
    return parts or [restore_clock_abbr(raw)]


def stage_scripts(beat: dict, lang: str, n: int) -> list[str]:
    """One spoken chunk per visual stage. Uses s1/s2/… when present.

    A series card with reveal: cells has one stage per cell, then the
    later speech. Every sentence of the first chunk stays in the captions.
    Extra sentences land on the last cell, so the voice and the bar match.

    reveal: row_cells does not use that splitter. The author supplies one
    spoken stage per cell. Automatic sentence breaks put the opening
    sentence on the first shop and the last shops share the remainder,
    which is not a per-shop alignment.
    """
    from langs import beat_text, stage_lines

    n = max(1, int(n))
    full = stage_lines(beat, lang, n)
    written = [p for p in full if p]
    reveal = (
        beat.get("visual") == "series"
        and str(beat.get("reveal") or "").strip().lower() == "cells"
    )
    if reveal and written and n > len(written):
        try:
            cols = int(beat.get("cols") or 4)
        except (TypeError, ValueError):
            cols = 4
        cols = max(2, min(cols, n - 1))
        lead = _split_sentences(written[0]) or [written[0]]
        buckets: list[list[str]] = [[] for _ in range(cols)]
        for i, sent in enumerate(lead):
            buckets[min(i, cols - 1)].append(sent)
        cells = [" ".join(bits) for bits in buckets]
        rest = written[1:]
        out = cells + rest
        while len(out) < n:
            out.append(" ")
        return out[:n]
    if written:
        out = []
        for i in range(n):
            line = full[i] if i < len(full) else ""
            out.append((line or " ").strip() or " ")
        return out
    body = beat_text(beat, lang)
    return script_chunks(body, n) if n > 1 else [body or " "]


def pages_for_stages(
    text: str,
    total_dur: float,
    n_stages: int = 1,
    chunks: list[str] | None = None,
    words: list[dict] | None = None,
    keep_units: bool = False,
    frame_size: tuple[int, int] | None = None,
) -> tuple[list[str], list[float], list[int], str]:
    """Caption cards follow the spoken line across the whole beat.

    Stage stills change when the script reaches that chunk. Timing is not
    trapped inside the visual stage clock, which made captions race ahead.
    Word timestamps time the pages when `words` matches; otherwise the
    holds stay on speech-weight.
    """
    n = max(1, int(n_stages))
    chunks = list(chunks) if chunks else (script_chunks(text, n) if n > 1 else [text])
    pages: list[str] = []
    stills: list[int] = []
    for i, chunk in enumerate(chunks):
        bits = caption_pages(chunk, keep_units, frame_size=frame_size)
        pages.extend(bits)
        stills.extend([i] * len(bits))
    src = _caption_letters(text or "".join(chunks))
    got = _caption_letters("".join(pages))
    if src and got != src:
        print("caption coverage miss:", len(got), "of", len(src), "chars")
    shown = pages or [" "]
    holds, how = holds_for_pages(total_dur, shown, words)
    return shown, holds, stills or [0], how


def _env_seconds(name: str, default: float, cap: float) -> float:
    import os

    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        val = float(raw)
    except ValueError:
        return default
    return max(0.0, min(cap, val))


def _still_chain(n: int, durations: list[float], fade: float) -> tuple[str, str]:
    """Join caption cards inside a beat.

    xfade drops later inputs once a beat has more than a couple of pages.
    Concat keeps every card and lasts exactly sum(durations).
    A short fade is only used when there are two stills.
    """
    prepared = []
    for i in range(n):
        prepared.append(f"[{i}:v]fps={clip_fps()},scale=1920:1080,format=yuv420p,setsar=1[s{i}]")
    if n == 1:
        return ";".join(prepared), "s0"
    if fade > 0 and n == 2:
        hold = max(float(durations[0]), 0.05)
        span = min(fade, max(0.06, hold - 0.08))
        offset = max(hold - span, 0.0)
        prepared.append(f"[s0][s1]xfade=transition=fade:duration={span:.3f}:offset={offset:.3f}[scat]")
        return ";".join(prepared), "scat"
    labels = "".join(f"[s{i}]" for i in range(n))
    prepared.append(f"{labels}concat=n={n}:v=1:a=0[scat]")
    return ";".join(prepared), "scat"


def slide_frame_filter(width: int = 1920, height: int = 1080) -> str:
    """Fit a 16:9 slide onto the lesson frame without stretching it.

    1920×1080 keeps the factory scale. A 9:16 frame letterboxes the slide
    on the cream field and sets a square pixel aspect.
    """
    if int(width) == 1920 and int(height) == 1080:
        return "scale=1920:1080,format=yuv420p,setsar=1"
    w, h = int(width), int(height)
    return (
        f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0xF7F4EE,"
        f"format=yuv420p,setsar=1"
    )


def make_beat_clip(
    slides: list[Path],
    durations: list[float],
    audio: Path,
    out_path: Path,
    progress_bar: bool = True,
    size: tuple[int, int] | None = None,
) -> Path:
    """Encode one beat: captioned stills + gold bar + that beat's audio.

    ``audio`` may be the padded PCM WAV for this beat or a source MP3.
    AAC is written once here (CLIP_A: 48 kHz stereo 128k). Many stills as
    separate -loop inputs hang imageio-ffmpeg on Windows (GAME-APP-01
    compare, 8 caption pages). Concat demuxer is one video input.
    ``size`` is the lesson frame. The default is 1920×1080. A portrait lesson
    fits the same still inside that frame.
    """
    width, height = (1920, 1080) if size is None else (int(size[0]), int(size[1]))
    fit = slide_frame_filter(width, height)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    _require_same_len(slides, durations, "slides", "durations")
    pair = list(zip(slides, durations))
    if not pair:
        raise RuntimeError(f"no stills for {out_path}")
    durations = [max(float(d), 0.05) for _, d in pair]
    slides = [p for p, _ in pair]
    total = max(sum(durations), 0.05)
    beat_fade = _env_seconds("VF_BEAT_FADE", 0.0, 0.5)
    concat_path = out_path.with_suffix(".concat.txt")
    tmp = out_path.with_suffix(".tmp.mp4")
    try:
        write_concat(slides, durations, concat_path)
        cmd: list[str] = [
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_path),
            "-i",
            str(audio),
        ]
        extra = ""
        vout = "vout2"
        if beat_fade > 0 and total > 2 * beat_fade + 0.25:
            start_out = max(total - beat_fade, beat_fade)
            extra = (
                f";[vout2]fade=t=in:st=0:d={beat_fade:.3f},"
                f"fade=t=out:st={start_out:.3f}:d={beat_fade:.3f}[vout3]"
            )
            vout = "vout3"
        fps = clip_fps()
        if progress_bar:
            graph = (
                f"[0:v]fps={fps},{fit}[base];"
                f"color=c=0xC4A35A@0.28:s={width}x8:d={total:.3f},format=rgba[rail];"
                f"color=c=0xC4A35A:s={width}x8:d={total:.3f},format=rgba[gold];"
                f"[base][rail]overlay=0:0[v0];"
                f"[v0][gold]overlay=x='-{width}+{width}*t/{total:.3f}':y=0[vout2]"
                f"{extra}"
            )
            cmd += ["-filter_complex", graph, "-map", f"[{vout}]", "-map", "1:a:0"]
        elif extra:
            cmd += [
                "-filter_complex",
                f"[0:v]fps={fps},{fit}[vout2]{extra}",
                "-map",
                f"[{vout}]",
                "-map",
                "1:a:0",
            ]
        else:
            cmd += [
                "-vf",
                f"fps={fps},{fit}",
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
            ]
        af = f"aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur={total:.3f}"
        if beat_fade > 0 and total > 2 * beat_fade + 0.25:
            start_out = max(total - beat_fade, beat_fade)
            af += f",afade=t=in:st=0:d={beat_fade:.3f},afade=t=out:st={start_out:.3f}:d={beat_fade:.3f}"
        cmd += [
            "-af",
            af,
            *clip_v_args(),
            *CLIP_A,
            "-t",
            f"{total:.3f}",
            "-movflags",
            "+faststart",
            str(tmp),
        ]
        check_call(cmd)
        return atomic_replace(tmp, out_path)
    finally:
        _unlink_quiet(concat_path, tmp)


def concat_clips_key(clips: list[Path]) -> str:
    """Stamp payload for a joined movie. Clip order is part of the key.

    This is the single source of truth for lesson-cell and module joins.
    ``build.join_key`` returns the same digest. Fingerprints use size and
    SHA-256, so touching mtime without changing bytes keeps the stamp warm.
    """
    from cache import digest_obj, file_fingerprint

    return digest_obj({"clips": [file_fingerprint(p) for p in clips], "join": "concat"})


def concat_clips(clips: list[Path], out_path: Path, *, key: str | None = None) -> Path:
    """Join beat MP4s with stream copy — no second encode."""
    from cache import stamp_ok, write_mark

    if not clips:
        raise ValueError("No beat clips to concatenate")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if key is None:
        key = concat_clips_key(clips)
    if stamp_ok(out_path, key) and video_ok(out_path):
        print(f"concat: reuse {out_path.name}")
        return out_path
    if len(clips) == 1:
        src = clips[0]
        if src.resolve() == out_path.resolve():
            write_mark(out_path, key)
            return out_path
        tmp = out_path.with_suffix(".tmp.mp4")
        try:
            shutil.copy2(src, tmp)
            written = atomic_replace(tmp, out_path)
            write_mark(written, key)
            return written
        finally:
            _unlink_quiet(tmp)
    listing = out_path.with_suffix(".concat.txt")
    tmp = out_path.with_suffix(".tmp.mp4")
    try:
        listing.write_text(
            "".join(f"file '{concat_escape(p)}'\n" for p in clips),
            encoding="utf-8",
        )
        try:
            check_call(
                [
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(listing),
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(tmp),
                ]
            )
        except RuntimeError:
            check_call(
                [
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(listing),
                    *clip_v_args(),
                    *CLIP_A,
                    "-movflags",
                    "+faststart",
                    str(tmp),
                ]
            )
        written = atomic_replace(tmp, out_path)
        write_mark(written, key)
        return written
    finally:
        _unlink_quiet(listing, tmp)


# Caption QA ----------------------------------------------------------------
# Reading-rate gates sit well above normal factory speech so ordinary lessons
# do not fail. page_speech_weight() estimates English at 2.3 words/s and CJK
# at 4.2 characters/s. Sampled STAT/ACC/P1/LAE lessons peak near 2.3 words/s
# and 4.0 characters/s on planned beat clocks. Broadcast captions are often
# judged around 160-180 English words/min (~3 words/s). The warn line is a
# little above that; the fail line is unreadable on a teaching still.
QA_EN_WPS_WARN = 3.5
QA_EN_WPS_FAIL = 5.0
QA_CJK_CPS_WARN = 7.0
QA_CJK_CPS_FAIL = 10.0
QA_MIN_HOLD_S = 0.35  # same floor build.py uses when writing SRT cues

ALIGN_MODE_WORDS = "word_timepoints"
ALIGN_MODE_ESTIMATED = "estimated"
ALIGN_MODE_FALLBACK = "fallback"

_CJK_LANGS = frozenset({"zh", "zh_cn", "zhcn", "zh_hk", "zhhk", "hk"})


def caption_alignment_mode(words_json: bool, how: str) -> str:
    """Map mux timing (`tts-words` / `speech-weight`) onto the QA source names."""
    if not words_json:
        return ALIGN_MODE_ESTIMATED
    if how == CAP_TIME_WORDS:
        return ALIGN_MODE_WORDS
    return ALIGN_MODE_FALLBACK


def caption_rate_unit(lang: str, text: str = "") -> str:
    """CJK tracks count characters per second; English counts words per second."""
    code = str(lang or "").strip().lower()
    if code in _CJK_LANGS or _is_cjk(text):
        return "chars_per_sec"
    return "words_per_sec"


def caption_page_units(page: str, lang: str = "") -> tuple[float, str]:
    """Readable units on one card: CJK letters, otherwise English words."""
    body = (page or "").replace("\n", " ").strip()
    unit = caption_rate_unit(lang, body)
    if not body:
        return 0.0, unit
    if unit == "chars_per_sec":
        return float(max(_cjk_letters(body), 1)), unit
    return float(max(len(body.split()), 1)), unit


def caption_page_rate(page: str, hold: float, lang: str = "") -> tuple[float, str, float]:
    """Return (rate, unit, units) for one caption card."""
    units, unit = caption_page_units(page, lang)
    rate = units / max(float(hold), 0.05)
    return rate, unit, units


def _qa_issue(
    severity: str,
    code: str,
    message: str,
    *,
    beat: str = "",
    lang: str = "",
    cell: str = "",
) -> dict[str, str]:
    row = {"severity": severity, "code": code, "message": message}
    if beat:
        row["beat"] = beat
    if lang:
        row["lang"] = lang
    if cell:
        row["cell"] = cell
    return row


def analyze_caption_beat(
    *,
    lang: str,
    beat_id: str,
    text: str,
    pages: list[str],
    holds: list[float],
    duration: float,
    alignment: str,
    words_json: bool,
    fallback_reason: str | None = None,
    cell: str = "",
    frame_size: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Score one beat's caption cards. Deterministic; no filesystem access."""
    issues: list[dict[str, str]] = []
    clean_pages = list(pages or [])
    clean_holds = [float(h) for h in (holds or [])]
    duration = max(float(duration), 0.0)
    unit = caption_rate_unit(lang, text)
    warn_rate = QA_CJK_CPS_WARN if unit == "chars_per_sec" else QA_EN_WPS_WARN
    fail_rate = QA_CJK_CPS_FAIL if unit == "chars_per_sec" else QA_EN_WPS_FAIL

    if not clean_pages:
        issues.append(_qa_issue(
            "error", "empty_pages",
            f"{beat_id} ({lang}) has no caption pages",
            beat=beat_id, lang=lang, cell=cell,
        ))
    if clean_pages and len(clean_pages) != len(clean_holds):
        issues.append(_qa_issue(
            "error", "hold_mismatch",
            f"{beat_id} ({lang}) has {len(clean_pages)} pages but {len(clean_holds)} holds",
            beat=beat_id, lang=lang, cell=cell,
        ))

    max_rate = 0.0
    empty_pages = 0
    short_holds = 0
    page_rows: list[dict[str, Any]] = []
    for index, page in enumerate(clean_pages):
        hold = clean_holds[index] if index < len(clean_holds) else 0.0
        body = (page or "").replace("\n", " ").strip()
        rate, page_unit, units = caption_page_rate(page, hold, lang)
        max_rate = max(max_rate, rate)
        page_rows.append({
            "index": index + 1,
            "text": page,
            "hold": round(hold, 3),
            "units": units,
            "rate": round(rate, 3),
            "unit": page_unit,
        })
        if not body:
            empty_pages += 1
            issues.append(_qa_issue(
                "error", "empty_page",
                f"{beat_id} ({lang}) page {index + 1} is empty",
                beat=beat_id, lang=lang, cell=cell,
            ))
            continue
        if hold <= 0:
            issues.append(_qa_issue(
                "error", "broken_hold",
                f"{beat_id} ({lang}) page {index + 1} has a non-positive hold",
                beat=beat_id, lang=lang, cell=cell,
            ))
        elif hold < QA_MIN_HOLD_S:
            short_holds += 1
            issues.append(_qa_issue(
                "warning", "short_hold",
                f"{beat_id} ({lang}) page {index + 1} holds {hold:.2f}s (< {QA_MIN_HOLD_S:.2f}s)",
                beat=beat_id, lang=lang, cell=cell,
            ))
        if rate >= fail_rate:
            issues.append(_qa_issue(
                "error", "reading_rate",
                f"{beat_id} ({lang}) page {index + 1} reads at {rate:.2f} {page_unit} "
                f"(fail >= {fail_rate:.1f})",
                beat=beat_id, lang=lang, cell=cell,
            ))
        elif rate >= warn_rate:
            issues.append(_qa_issue(
                "warning", "reading_rate",
                f"{beat_id} ({lang}) page {index + 1} reads at {rate:.2f} {page_unit} "
                f"(warn >= {warn_rate:.1f})",
                beat=beat_id, lang=lang, cell=cell,
            ))

    src = _caption_letters(text)
    got = _caption_letters("".join(clean_pages))
    if src and got != src:
        issues.append(_qa_issue(
            "error", "coverage",
            f"{beat_id} ({lang}) caption letters {len(got)} of {len(src)}",
            beat=beat_id, lang=lang, cell=cell,
        ))

    orphans = caption_orphans(text, frame_size=frame_size)
    if clean_pages:
        last = clean_pages[-1]
        last_body = (last or "").replace("\n", " ").strip()
        if last_body and len(clean_pages) > 1 and _card_short(last_body, _is_cjk(last_body) or unit == "chars_per_sec"):
            tag = " | ".join(p.replace("\n", " ").strip() for p in clean_pages[-2:])
            if tag not in orphans:
                orphans = list(orphans) + [tag]
    for row in orphans:
        issues.append(_qa_issue(
            "warning", "orphan",
            f"{beat_id} ({lang}) tiny trailing fragment: {row}",
            beat=beat_id, lang=lang, cell=cell,
        ))

    if duration > 0 and len(clean_pages) > max(1, int(duration / QA_MIN_HOLD_S) + 1):
        issues.append(_qa_issue(
            "warning", "page_count",
            f"{beat_id} ({lang}) has {len(clean_pages)} pages in {duration:.1f}s",
            beat=beat_id, lang=lang, cell=cell,
        ))
    if text.strip() and duration <= 0:
        issues.append(_qa_issue(
            "error", "page_count",
            f"{beat_id} ({lang}) has captions but duration {duration:.2f}s",
            beat=beat_id, lang=lang, cell=cell,
        ))

    if words_json and alignment == ALIGN_MODE_FALLBACK:
        reason = fallback_reason or "speech-weight"
        issues.append(_qa_issue(
            "error", "alignment_fallback",
            f"{beat_id} ({lang}) .words.json present but alignment fell back ({reason})",
            beat=beat_id, lang=lang, cell=cell,
        ))

    errors = [row for row in issues if row["severity"] == "error"]
    warnings = [row for row in issues if row["severity"] == "warning"]
    return {
        "cell": cell,
        "lang": lang,
        "beat": beat_id,
        "duration": round(duration, 3),
        "pages": len(clean_pages),
        "alignment": alignment,
        "words_json": bool(words_json),
        "fallback_reason": fallback_reason,
        "max_rate": round(max_rate, 3),
        "rate_unit": unit,
        "empty_pages": empty_pages,
        "short_holds": short_holds,
        "orphans": orphans,
        "page_rows": page_rows,
        "issues": issues,
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }


def summarize_caption_qa(
    lesson_id: str,
    beats: list[dict[str, Any]],
    *,
    strict: bool = False,
    preview: bool = False,
) -> dict[str, Any]:
    """Roll beat rows into the machine-readable caption QA summary."""
    alignment = {ALIGN_MODE_WORDS: 0, ALIGN_MODE_ESTIMATED: 0, ALIGN_MODE_FALLBACK: 0}
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    fallback_count = 0
    words_json_beats = 0
    orphan_count = 0
    max_rate = 0.0
    rate_unit = "words_per_sec"
    max_rate_by_lang: dict[str, float] = {}
    for row in beats:
        mode = str(row.get("alignment") or ALIGN_MODE_ESTIMATED)
        alignment[mode] = alignment.get(mode, 0) + 1
        if row.get("words_json"):
            words_json_beats += 1
        if mode == ALIGN_MODE_FALLBACK:
            fallback_count += 1
        orphan_count += len(row.get("orphans") or [])
        lang = str(row.get("lang") or "")
        row_rate = float(row.get("max_rate") or 0.0)
        max_rate_by_lang[lang] = max(max_rate_by_lang.get(lang, 0.0), row_rate)
        max_rate = max(max_rate, row_rate)
        if row.get("rate_unit") == "chars_per_sec":
            rate_unit = "chars_per_sec"
        errors.extend(row.get("errors") or [])
        warnings.extend(row.get("warnings") or [])
    return {
        "lesson_id": lesson_id,
        "ok": not errors,
        "strict": bool(strict),
        "preview": bool(preview),
        "thresholds": {
            "en_words_per_sec_warn": QA_EN_WPS_WARN,
            "en_words_per_sec_fail": QA_EN_WPS_FAIL,
            "cjk_chars_per_sec_warn": QA_CJK_CPS_WARN,
            "cjk_chars_per_sec_fail": QA_CJK_CPS_FAIL,
            "min_hold_s": QA_MIN_HOLD_S,
            "notes": (
                "English uses words/sec; zh and zh_hk use chars/sec. "
                "Fail lines sit well above normal lesson speech "
                "(~2.3 words/s, ~4.2 chars/s) so ordinary captions pass."
            ),
        },
        "alignment": alignment,
        "words_json_beats": words_json_beats,
        "fallback_count": fallback_count,
        "orphan_count": orphan_count,
        "max_rate": round(max_rate, 3),
        "max_rate_by_lang": {lang: round(rate, 3) for lang, rate in max_rate_by_lang.items()},
        "rate_unit": rate_unit,
        "errors": errors,
        "warnings": warnings,
        "beats": beats,
    }


def format_caption_qa_console(summary: dict[str, Any]) -> list[str]:
    """Concise lines for --caption-preview and --strict-captions."""
    alignment = summary.get("alignment") or {}
    lines = [
        "caption-qa: {lesson} words={words} estimated={estimated} fallback={fallback} "
        "orphans={orphans} max_rate={rate:.2f} {unit} errors={errors} warnings={warnings}".format(
            lesson=summary.get("lesson_id") or "",
            words=int(alignment.get(ALIGN_MODE_WORDS) or 0),
            estimated=int(alignment.get(ALIGN_MODE_ESTIMATED) or 0),
            fallback=int(summary.get("fallback_count") or 0),
            orphans=int(summary.get("orphan_count") or 0),
            rate=float(summary.get("max_rate") or 0.0),
            unit=summary.get("rate_unit") or "words_per_sec",
            errors=len(summary.get("errors") or []),
            warnings=len(summary.get("warnings") or []),
        )
    ]
    sources: dict[str, set[str]] = {}
    for row in summary.get("beats") or []:
        lang = str(row.get("lang") or "")
        sources.setdefault(lang, set()).add(str(row.get("alignment") or ALIGN_MODE_ESTIMATED))
    by_lang = summary.get("max_rate_by_lang") or {}
    for lang in sorted(sources):
        used = ",".join(sorted(sources[lang]))
        unit = "chars_per_sec" if lang in _CJK_LANGS else "words_per_sec"
        rate = float(by_lang.get(lang) or 0.0)
        lines.append(f"caption-qa: {lang} timing {used} max_rate={rate:.2f} {unit}")
    for row in (summary.get("errors") or [])[:8]:
        lines.append(f"caption-qa error: {row.get('message')}")
    extra_err = len(summary.get("errors") or []) - 8
    if extra_err > 0:
        lines.append(f"caption-qa error: {extra_err} more")
    if summary.get("ok"):
        lines.append("caption-qa: ok")
    elif summary.get("strict"):
        lines.append(f"caption-qa: FAIL {len(summary.get('errors') or [])} error(s)")
    else:
        lines.append(f"caption-qa: {len(summary.get('errors') or [])} error(s) (strict off)")
    return lines


def write_caption_qa(summary: dict[str, Any], path: Path) -> Path:
    """Write caption_qa.json. Parent folders are created as needed."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return dest
