#!/usr/bin/env python3
"""Font coverage and per-character face selection for slides.

PIL reports a bbox for .notdef boxes, so a glyph is accepted only when its
ink differs from a known missing character.
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from paths import _font_env, cjk_bold, cjk_regular, extra_cjk, image_pixels, latin_bold, latin_regular

# Painted text stems. Language suffixes (_en / _zh / _zh_cn / _zh_hk) are
# scanned with each stem. Table cells use c11 / lc11 / rc11 keys instead.
ON_SCREEN_STEMS = (
    "title",
    "kicker",
    "gloss",
    "left",
    "right",
    "mid",
    "setup",
    "result",
    "q1",
    "q2",
    "col1",
    "col2",
    "col3",
    "col4",
    "col5",
    "col6",
    "step1",
    "step2",
    "step3",
    "step4",
    "step5",
    "step6",
    "ex1",
    "ex2",
    "ex3",
    "ex4",
    "ex5",
    "ex6",
    "unit",
    "caption",
    "caption_s1",
    "caption_s2",
    "caption_s3",
    "row_player",
    "col_player",
    "row1",
    "row2",
    "row3",
    "row4",
    "note",
    "values",
    "v1",
    "v2",
    "v3",
    "v4",
    "v5",
    "v6",
    "l1",
    "l2",
    "l3",
    "l4",
    "l5",
    "l6",
    "labels",
    "span",
    "footer",
    "formula_tex",
    "claim",
    "next",
    "next_label",
    "item1",
    "item2",
    "item3",
    "item4",
    "item5",
    "tag",
    "days",
    "sentence",
    "body",
    "stamp",
    "what",
    "not",
    "rule",
    "source",
)

ON_SCREEN_PLAIN = ("formula", "number", "kicker")

# table_grid / series / payoff_matrix cells, plus pair mini-table lc* / rc*.
# Language suffixes are included; format keys such as c21_fmt are not.
_TABLE_CELL_KEY = re.compile(r"^(?:[lr])?c\d+(?:_(?:en|zh|zh_cn|zh_hk))?$")
_LANG_SUFFIXES = ("", "_en", "_zh", "_zh_cn", "_zh_hk")

# Only used when no face in the stack can paint the original mark.
SAFE_AFTER_SANITIZE = {
    "\u00b7": " / ",
    "\u2022": " / ",
    "\u2219": " / ",
    "\u22c5": " / ",
    "\u30fb": " / ",
    "\uff65": " / ",
    "\u2013": "-",
    "\u2014": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
}

CJK_RANGES = (
    (0x3000, 0x303F),
    (0x3040, 0x30FF),
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0xFE30, 0xFE4F),
    (0xFF00, 0xFFEF),
    (0x20000, 0x2FA1F),
)


def is_cjk(ch: str) -> bool:
    if not ch:
        return False
    code = ord(ch)
    return any(lo <= code <= hi for lo, hi in CJK_RANGES)


def face_paths(bold: bool = False) -> list[str]:
    reg, bld, _latin_faces, _all_faces = _resolved_glyph_faces(_font_env_signature())
    return list(bld if bold else reg)


@lru_cache(maxsize=32)
def _font(path: str, size: int = 48) -> ImageFont.FreeTypeFont | None:
    if not path:
        return None
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        try:
            return ImageFont.truetype(path, size, index=0)
        except OSError:
            return None


@lru_cache(maxsize=32)
def _missing_ink(path: str) -> tuple[int, ...]:
    font = _font(path)
    if font is None:
        return tuple()
    img = Image.new("L", (72, 72), 255)
    try:
        ImageDraw.Draw(img).text((8, 8), "\ufffe", font=font, fill=0)
        return tuple(image_pixels(img))
    finally:
        img.close()


def _ink(path: str, ch: str) -> tuple[int, ...]:
    font = _font(path)
    if font is None:
        return tuple()
    img = Image.new("L", (72, 72), 255)
    try:
        ImageDraw.Draw(img).text((8, 8), ch, font=font, fill=0)
        return tuple(image_pixels(img))
    finally:
        img.close()


@lru_cache(maxsize=8192)
def paints(path: str, ch: str) -> bool:
    if not path or not ch or ch.isspace():
        return bool(ch and ch.isspace())
    ink = _ink(path, ch)
    if not ink or all(px > 248 for px in ink):
        return False
    missing = _missing_ink(path)
    return not (missing and ink == missing)


_GLYPH_FONT_ENVS = (
    "VF_FONT_LATIN",
    "VF_FONT_LATIN_BOLD",
    "VF_FONT_CJK",
    "VF_FONT_CJK_BOLD",
    "VF_FONT_CJK_EXTRA",
    "VF_FONTSDIR",
)


def _font_env_signature() -> tuple[str | None, ...]:
    return tuple(_font_env(key) for key in _GLYPH_FONT_ENVS)


@lru_cache(maxsize=32)
def _resolved_glyph_faces(
    env_sig: tuple[str | None, ...],
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    del env_sig
    lat = latin_regular()
    lat_b = latin_bold()
    reg = tuple(dict.fromkeys(p for p in (cjk_regular(), extra_cjk(), lat) if p))
    bld = tuple(dict.fromkeys(p for p in (cjk_bold(), extra_cjk(), lat_b) if p))
    all_faces = tuple(dict.fromkeys(reg + bld))
    return reg, bld, (lat, lat_b), all_faces


def _clear_glyph_font_cache() -> None:
    _resolved_glyph_faces.cache_clear()
    _font_path_for_char_cached.cache_clear()


def _clear_char_ok_cache() -> None:
    _resolved_glyph_faces.cache_clear()
    _char_ok_cached.cache_clear()


@lru_cache(maxsize=8192)
def _font_path_for_char_cached(
    ch: str,
    bold: bool,
    paths: tuple[str, ...],
    latin_faces: tuple[str, ...],
) -> str:
    if not paths:
        return ""
    latin_set = set(latin_faces)
    if is_cjk(ch):
        ranked = [p for p in paths if p not in latin_set] + [
            p for p in paths if p in latin_set
        ]
    else:
        ranked = [p for p in paths if p in latin_set] + [
            p for p in paths if p not in latin_set
        ]
    for path in ranked:
        if paints(path, ch):
            return path
    return paths[0]


def font_path_for_char(ch: str, bold: bool = False) -> str:
    reg, bld, latin_faces, _all_faces = _resolved_glyph_faces(_font_env_signature())
    paths = bld if bold else reg
    return _font_path_for_char_cached(ch, bool(bold), paths, latin_faces)


font_path_for_char.cache_clear = _clear_glyph_font_cache  # type: ignore[attr-defined]


@lru_cache(maxsize=8192)
def _char_ok_cached(ch: str, faces: tuple[str, ...]) -> bool:
    if not ch or ch.isspace():
        return True
    return any(paints(path, ch) for path in faces)


def char_ok(ch: str) -> bool:
    if not ch or ch.isspace():
        return True
    _reg, _bld, _latin_faces, all_faces = _resolved_glyph_faces(_font_env_signature())
    return _char_ok_cached(ch, all_faces)


char_ok.cache_clear = _clear_char_ok_cache  # type: ignore[attr-defined]


# Directional marks and embeddings. Faces may "paint" them as empty ink.
BIDI_STRIP = frozenset(
    "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)


def sanitize(text: str) -> str:
    """Drop bidi controls; keep a character if some face can paint it."""
    if not text:
        return ""
    _reg, _bld, _latin_faces, all_faces = _resolved_glyph_faces(_font_env_signature())
    out: list[str] = []
    for ch in text:
        if ch in BIDI_STRIP:
            continue
        if _char_ok_cached(ch, all_faces):
            out.append(ch)
            continue
        out.append(SAFE_AFTER_SANITIZE.get(ch, ch))
    return "".join(out).replace("  /  ", " / ").replace("  ", " ")


def missing_chars(text: str) -> list[str]:
    if not text:
        return []
    _reg, _bld, _latin_faces, all_faces = _resolved_glyph_faces(_font_env_signature())
    seen: list[str] = []
    seen_set: set[str] = set()
    for ch in sanitize(text):
        if ch not in seen_set and not _char_ok_cached(ch, all_faces):
            seen_set.add(ch)
            seen.append(ch)
    return seen


def _painted_texts(val: object) -> list[str]:
    """Normalize a YAML scalar or chip list into painted strings."""
    if val is None or isinstance(val, bool):
        return []
    if isinstance(val, (list, tuple)):
        out: list[str] = []
        for item in val:
            out.extend(_painted_texts(item))
        return out
    text = str(val).strip()
    return [text] if text else []


def on_screen_strings(lesson: dict) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(loc: str, val: object) -> None:
        for text in _painted_texts(val):
            item = (loc, text)
            if item not in seen:
                seen.add(item)
                rows.append(item)

    for stem in ("title_en", "title_zh", "title_zh_hk", "source", "source_en", "source_zh", "source_zh_hk"):
        add(f"lesson.{stem}", lesson.get(stem))
    for i, beat in enumerate(lesson.get("beats") or [], start=1):
        if not isinstance(beat, dict):
            continue
        bid = beat.get("id") or i
        for key in ON_SCREEN_PLAIN:
            add(f"{bid}.{key}", beat.get(key))
        for stem in ON_SCREEN_STEMS:
            for suffix in _LANG_SUFFIXES:
                key = f"{stem}{suffix}"
                add(f"{bid}.{key}", beat.get(key))
        for key, val in beat.items():
            if _TABLE_CELL_KEY.match(str(key)):
                add(f"{bid}.{key}", val)
    return rows


def scan_lesson(lesson: dict) -> list[str]:
    errors: list[str] = []
    for loc, text in on_screen_strings(lesson):
        bad = missing_chars(text)
        if bad:
            shown = " ".join(f"{ch!r} U+{ord(ch):04X}" for ch in bad)
            errors.append(f"{loc} uses glyphs the slide fonts cannot paint: {shown}")
    return errors


# --- Opt-in cmap coverage QA. Slide painting still uses paints() / scan_lesson(). ---

# Format controls that captions may carry but fonts do not paint as ink.
_COVERAGE_SKIP = BIDI_STRIP | frozenset(
    "\u200b\u200c\u200d\ufeff"
    + "".join(chr(cp) for cp in range(0xFE00, 0xFE10))
)

_CAPTION_LANGS = (
    ("en", "en"),
    ("zh", "zh"),
    ("zh_hk", "zh_hk"),
)


def _skip_coverage_char(ch: str) -> bool:
    return (not ch) or ch.isspace() or ch in _COVERAGE_SKIP


def _u16(data: bytes, offset: int) -> int:
    return struct.unpack_from(">H", data, offset)[0]


def _i16(data: bytes, offset: int) -> int:
    return struct.unpack_from(">h", data, offset)[0]


def _u32(data: bytes, offset: int) -> int:
    return struct.unpack_from(">I", data, offset)[0]


def _sfnt_offset(data: bytes, font_number: int = 0) -> int | None:
    if len(data) < 12:
        return None
    if data[:4] == b"ttcf":
        if len(data) < 12:
            return None
        count = _u32(data, 8)
        if font_number < 0 or font_number >= count:
            return None
        entry = 12 + 4 * font_number
        if entry + 4 > len(data):
            return None
        offset = _u32(data, entry)
        return offset if offset + 12 <= len(data) else None
    return 0


def _table_dir(data: bytes, sfnt: int) -> dict[bytes, tuple[int, int]]:
    if sfnt + 12 > len(data):
        return {}
    count = _u16(data, sfnt + 4)
    tables: dict[bytes, tuple[int, int]] = {}
    cursor = sfnt + 12
    for _ in range(count):
        if cursor + 16 > len(data):
            break
        tag = data[cursor : cursor + 4]
        offset = _u32(data, cursor + 8)
        length = _u32(data, cursor + 12)
        tables[tag] = (offset, length)
        cursor += 16
    return tables


def _parse_cmap_format0(data: bytes, offset: int) -> set[int]:
    if offset + 262 > len(data):
        return set()
    return {cp for cp in range(256) if data[offset + 6 + cp]}


def _parse_cmap_format4(data: bytes, offset: int) -> set[int]:
    if offset + 14 > len(data):
        return set()
    length = _u16(data, offset + 2)
    end = min(len(data), offset + length)
    seg_count = _u16(data, offset + 6) // 2
    if seg_count <= 0:
        return set()
    end_codes = offset + 14
    start_codes = end_codes + 2 * seg_count + 2
    deltas = start_codes + 2 * seg_count
    range_offsets = deltas + 2 * seg_count
    if range_offsets + 2 * seg_count > end:
        return set()
    covered: set[int] = set()
    for i in range(seg_count):
        start = _u16(data, start_codes + 2 * i)
        stop = _u16(data, end_codes + 2 * i)
        delta = _i16(data, deltas + 2 * i)
        range_offset = _u16(data, range_offsets + 2 * i)
        if start > stop:
            continue
        for cp in range(start, stop + 1):
            if cp == 0xFFFF:
                continue
            if range_offset == 0:
                glyph = (cp + delta) & 0xFFFF
            else:
                gid_at = range_offsets + 2 * i + range_offset + 2 * (cp - start)
                if gid_at + 2 > end:
                    continue
                glyph = _u16(data, gid_at)
                if glyph:
                    glyph = (glyph + delta) & 0xFFFF
            if glyph:
                covered.add(cp)
    return covered


def _parse_cmap_format6(data: bytes, offset: int) -> set[int]:
    if offset + 10 > len(data):
        return set()
    first = _u16(data, offset + 6)
    count = _u16(data, offset + 8)
    covered: set[int] = set()
    for i in range(count):
        at = offset + 10 + 2 * i
        if at + 2 > len(data):
            break
        if _u16(data, at):
            covered.add(first + i)
    return covered


def _parse_cmap_format12(data: bytes, offset: int) -> set[int]:
    if offset + 16 > len(data):
        return set()
    groups = _u32(data, offset + 12)
    covered: set[int] = set()
    cursor = offset + 16
    for _ in range(groups):
        if cursor + 12 > len(data):
            break
        start = _u32(data, cursor)
        stop = _u32(data, cursor + 4)
        start_glyph = _u32(data, cursor + 8)
        if start_glyph and start <= stop:
            covered.update(range(start, stop + 1))
        cursor += 12
    return covered


def _parse_cmap_subtable(data: bytes, offset: int) -> set[int]:
    if offset + 2 > len(data):
        return set()
    fmt = _u16(data, offset)
    if fmt == 0:
        return _parse_cmap_format0(data, offset)
    if fmt == 4:
        return _parse_cmap_format4(data, offset)
    if fmt == 6:
        return _parse_cmap_format6(data, offset)
    if fmt == 12:
        return _parse_cmap_format12(data, offset)
    return set()


def _cmap_rank(platform: int, encoding: int, fmt: int) -> int:
    # Prefer a full Unicode map, then BMP, matching fontTools getBestCmap.
    if platform == 3 and encoding == 10:
        return 50
    if platform == 0 and encoding in {4, 6} and fmt == 12:
        return 45
    if platform == 0 and encoding in {3, 4, 6}:
        return 40
    if platform == 3 and encoding == 1:
        return 30
    if platform == 0:
        return 20
    if platform == 3:
        return 10
    return 1


def _cmap_from_tables(path: str, font_number: int = 0) -> frozenset[int] | None:
    """Read Unicode cmap code points from a TTF/OTF/TTC without extra packages."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    sfnt = _sfnt_offset(data, font_number)
    if sfnt is None:
        return None
    tables = _table_dir(data, sfnt)
    cmap_info = tables.get(b"cmap")
    if not cmap_info:
        return None
    cmap_off, cmap_len = cmap_info
    if cmap_off + 4 > len(data) or cmap_len < 4:
        return None
    n_tables = _u16(data, cmap_off + 2)
    best: set[int] = set()
    best_rank = -1
    for i in range(n_tables):
        rec = cmap_off + 4 + 8 * i
        if rec + 8 > len(data):
            break
        platform = _u16(data, rec)
        encoding = _u16(data, rec + 2)
        sub_off = cmap_off + _u32(data, rec + 4)
        if sub_off + 2 > len(data):
            continue
        fmt = _u16(data, sub_off)
        rank = _cmap_rank(platform, encoding, fmt)
        if rank < best_rank:
            continue
        covered = _parse_cmap_subtable(data, sub_off)
        if not covered:
            continue
        if rank > best_rank or len(covered) > len(best):
            best = covered
            best_rank = rank
    return frozenset(best) if best else None


def _cmap_from_fonttools(path: str) -> frozenset[int] | None:
    try:
        from fontTools.ttLib import TTFont
    except Exception:
        return None
    font = None
    try:
        font = TTFont(path, fontNumber=0, lazy=True)
        cmap = font.getBestCmap() or {}
        return frozenset(int(cp) for cp in cmap)
    except Exception:
        return None
    finally:
        if font is not None:
            try:
                font.close()
            except Exception:
                pass


@lru_cache(maxsize=32)
def _cmap_codepoints(path: str) -> frozenset[int] | None:
    """Unicode cmap for ``path``. ``None`` means the cmap could not be read."""
    if not path:
        return None
    hit = _cmap_from_fonttools(path)
    if hit is not None:
        return hit
    return _cmap_from_tables(path)


def _font_covers_codepoint(path: str, ch: str) -> bool:
    cmap = _cmap_codepoints(path)
    if cmap is not None:
        return ord(ch) in cmap
    return paints(path, ch)


def find_missing_glyphs(text: str, font_path: str) -> list[str]:
    """Unique characters in ``text`` that ``font_path`` has no cmap entry for.

    Order is first appearance. Whitespace and bidi/format controls are skipped.
    A missing or unreadable font reports every remaining unique character.
    Uses fontTools when installed, otherwise a local cmap reader, and only
    falls back to Pillow ink probes when the cmap cannot be read.
    """
    path = str(font_path or "")
    missing: list[str] = []
    seen: set[str] = set()
    readable = bool(path) and Path(path).is_file()
    for ch in text or "":
        if ch in seen or _skip_coverage_char(ch):
            continue
        seen.add(ch)
        if not readable or not _font_covers_codepoint(path, ch):
            missing.append(ch)
    return missing


def _stack_paths() -> list[str]:
    _reg, _bld, _latin_faces, all_faces = _resolved_glyph_faces(_font_env_signature())
    return list(all_faces)


def _stack_missing_with_paths(text: str, paths: list[str] | tuple[str, ...]) -> list[str]:
    missing: list[str] = []
    seen: set[str] = set()
    for ch in text or "":
        if ch in seen or _skip_coverage_char(ch):
            continue
        seen.add(ch)
        if not any(_font_covers_codepoint(path, ch) for path in paths):
            missing.append(ch)
    return missing


def stack_missing_glyphs(text: str) -> list[str]:
    """Characters that no face in the slide/caption font stack can cover."""
    return _stack_missing_with_paths(text, _stack_paths())


def _lang_for_loc(loc: str) -> str:
    if loc.endswith("_zh_hk") or loc.endswith(".zh_hk") or ".zh_hk" in loc:
        return "zh_hk"
    if loc.endswith("_zh_cn") or loc.endswith(".zh_cn") or loc.endswith("_zh") or loc.endswith(".zh"):
        return "zh"
    if loc.endswith("_en") or loc.endswith(".en"):
        return "en"
    return ""


def caption_strings(lesson: dict) -> list[tuple[str, str]]:
    """Spoken caption lines for en / zh / zh_hk, including staged s1..s8 text."""
    from langs import beat_text, stage_lines

    rows: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(loc: str, text: str) -> None:
        cleaned = (text or "").strip()
        item = (loc, cleaned)
        if cleaned and item not in seen:
            seen.add(item)
            rows.append(item)

    for i, beat in enumerate(lesson.get("beats") or [], start=1):
        if not isinstance(beat, dict):
            continue
        bid = beat.get("id") or i
        for lang, code in _CAPTION_LANGS:
            add(f"{bid}.caption_{lang}", beat_text(beat, code if code != "zh" else "zh"))
            for stage_i, line in enumerate(stage_lines(beat, code if code != "zh" else "zh"), start=1):
                add(f"{bid}.caption_{lang}_s{stage_i}", line)
    return rows


def lesson_coverage_strings(lesson: dict) -> list[tuple[str, str]]:
    """Slide strings plus caption strings used by :func:`check_lesson_glyphs`."""
    rows = list(on_screen_strings(lesson))
    seen = set(rows)
    for item in caption_strings(lesson):
        if item not in seen:
            seen.add(item)
            rows.append(item)
    return rows


def check_lesson_glyphs(lesson: dict) -> list[str]:
    """Cmap coverage errors for slide and caption text in en, zh, and zh_hk.

    Unlike :func:`scan_lesson`, this does not rasterize glyphs and is not
    called during normal painting or ``validate.py``.
    """
    _reg, _bld, _latin_faces, all_faces = _resolved_glyph_faces(_font_env_signature())
    errors: list[str] = []
    for loc, text in lesson_coverage_strings(lesson):
        bad = _stack_missing_with_paths(text, all_faces)
        if not bad:
            continue
        lang = _lang_for_loc(loc)
        shown = " ".join(f"{ch!r} U+{ord(ch):04X}" for ch in bad)
        prefix = f"{loc} [{lang}]" if lang else loc
        errors.append(f"{prefix} uses glyphs the slide fonts cannot cover: {shown}")
    return errors


def _load_lesson_yaml(path: Path) -> dict:
    from utf8io import load_yaml_file

    data = load_yaml_file(path, encoding="utf-8")
    if not isinstance(data, dict):
        raise ValueError("Lesson file must be a mapping.")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="glyphs.py",
        description="Report cmap glyph coverage for a font sample or lesson YAML.",
    )
    parser.add_argument("lessons", nargs="*", type=Path, help="Lesson YAML files to scan.")
    parser.add_argument("--text", default="", help="Sample text to check against --font or the slide stack.")
    parser.add_argument("--font", default="", help="Font file for --text. Omit to use the slide font stack.")
    parser.add_argument("-q", "--quiet", action="store_true", help="Print only failures.")
    args = parser.parse_args(argv)

    failures = 0
    if args.text:
        missing = find_missing_glyphs(args.text, args.font) if args.font else stack_missing_glyphs(args.text)
        if missing:
            shown = " ".join(f"{ch!r} U+{ord(ch):04X}" for ch in missing)
            print(f"MISSING {shown}")
            failures += 1
        elif not args.quiet:
            print("OK text")

    for path in args.lessons:
        try:
            lesson = _load_lesson_yaml(path)
            hits = check_lesson_glyphs(lesson)
        except Exception as exc:
            print(f"FAIL {path}: {exc}")
            failures += 1
            continue
        if hits:
            print(f"FAIL {path}")
            for hit in hits:
                print(f" - {hit}")
            failures += 1
        elif not args.quiet:
            print(f"OK {path}")

    if not args.text and not args.lessons:
        parser.print_help()
        return 2
    return 1 if failures else 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())

