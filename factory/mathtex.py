#!/usr/bin/env python3
"""Render a LaTeX math fragment to a transparent PNG (matplotlib mathtext)."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

# TeX commands, escaped tokens, or math scripts. Bare braces alone are not enough:
# prose such as "S = {All atomic outcomes}; P(S) = 1.0" must stay unclassified.
_TEX_COMMAND = re.compile(r"\\(?:[A-Za-z]+|[^A-Za-z\s])")
_MATH_SCRIPT = re.compile(
    r"(?:[A-Za-z0-9)\]}]|\\[A-Za-z]+)\s*[_^]\s*(?:\{|[A-Za-z0-9*]|\\[A-Za-z]+)"
)
_SIZE_PREFIX = re.compile(r"\\(?:Bigg|bigg|Big|big)[lrm]?(?![A-Za-z])")
_MACRO_REWRITE = (
    (re.compile(r"\\le(?![A-Za-z])"), r"\\leq"),
    (re.compile(r"\\ge(?![A-Za-z])"), r"\\geq"),
    (re.compile(r"\\implies(?![A-Za-z])"), r"\\Rightarrow"),
    (re.compile(r"\\impliedby(?![A-Za-z])"), r"\\Leftarrow"),
    (re.compile(r"\\iff(?![A-Za-z])"), r"\\Leftrightarrow"),
    (re.compile(r"\\bmod(?![A-Za-z])"), r"\\operatorname{mod}"),
    (re.compile(r"\\mod(?![A-Za-z])"), r"\\operatorname{mod}"),
    (re.compile(r"\\&"), r"\\text{\\&}"),
    (re.compile(r"\\gets(?![A-Za-z])"), r"\\leftarrow"),
    (re.compile(r"\\dotsb(?![A-Za-z])"), r"\\ldots"),
    (re.compile(r"\\dotsc(?![A-Za-z])"), r"\\ldots"),
    (re.compile(r"\\dotsi(?![A-Za-z])"), r"\\cdots"),
    (re.compile(r"\\dotsm(?![A-Za-z])"), r"\\cdots"),
    (re.compile(r"\\dotso(?![A-Za-z])"), r"\\ldots"),
    (re.compile(r"\\lvert(?![A-Za-z])"), r"|"),
    (re.compile(r"\\rvert(?![A-Za-z])"), r"|"),
    (re.compile(r"\\lVert(?![A-Za-z])"), r"\\|"),
    (re.compile(r"\\rVert(?![A-Za-z])"), r"\\|"),
    (re.compile(r"\\land(?![A-Za-z])"), r"\\wedge"),
    (re.compile(r"\\lor(?![A-Za-z])"), r"\\vee"),
)
_FRAC_MACROS = ("\\dfrac", "\\tfrac", "\\frac")
_BRACE_MACROS = (
    ("\\underbrace", "_"),
    ("\\overbrace", "^"),
)

# Bump when raster output changes so stale shared PNGs are not reused.
RENDERER_VERSION = "3"
DEFAULT_DPI = 160
_MIN_DPI = 36
_MAX_DPI = 400
_MIN_FONTSIZE = 8
_MAX_FONTSIZE = 256
_MIN_BOUND = 8
_MAX_BOUND = 4096
_MAX_TEX_LEN = 2000
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_RENDER_LOCK = threading.Lock()


def cache_dir() -> Path:
    """Math-PNG directory under the lesson output root."""
    from catalog import out_root

    return out_root() / "_mathtex"


def looks_like_tex(text: str) -> bool:
    raw = (text or "").strip()
    if not raw:
        return False
    if any("\u3400" <= ch <= "\u9fff" or "\uf900" <= ch <= "\ufaff" for ch in raw) and not raw.startswith(("$", r"\(", r"\[")):
        return False  # prose with CJK is not TeX; mathtext has no CJK glyphs
    if raw.startswith("$") or raw.startswith(r"\(") or raw.startswith(r"\["):
        return True
    if _TEX_COMMAND.search(raw):
        return True
    return bool(_MATH_SCRIPT.search(raw))


def wrap_tex(text: str) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    if raw.startswith("$$") and raw.endswith("$$"):
        return raw
    if raw.startswith("$") and raw.endswith("$") and len(raw) > 2:
        return raw
    if raw.startswith(r"\(") or raw.startswith(r"\["):
        return raw
    return f"${raw}$"


def tex_field(beat: dict, code: str) -> str:
    if not isinstance(beat, dict):
        return ""
    aliases = {
        "en": ("formula_tex_en", "formula_tex"),
        "zh": ("formula_tex_zh", "formula_tex_zh_cn", "formula_tex"),
        "zh_cn": ("formula_tex_zh", "formula_tex_zh_cn", "formula_tex"),
        "zh_hk": ("formula_tex_zh_hk", "formula_tex_zh", "formula_tex"),
    }
    for key in aliases.get(code, ("formula_tex",)):
        val = (beat.get(key) or "").strip()
        if val:
            return val
    return ""


def _hex(color) -> str:
    if isinstance(color, str) and color.startswith("#") and len(color) >= 7:
        return color[:7]
    if isinstance(color, (tuple, list)) and len(color) >= 3:
        return f"#{int(color[0]):02x}{int(color[1]):02x}{int(color[2]):02x}"
    return "#F7F1E3"


def _clamp_int(value: object, default: int, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, number))


def _skip_spaces(source: str, index: int) -> int:
    while index < len(source) and source[index].isspace():
        index += 1
    return index


def _command_at(source: str, index: int, command: str) -> bool:
    if not source.startswith(command, index):
        return False
    end = index + len(command)
    if command[-1].isalpha() and end < len(source) and source[end].isalpha():
        return False
    return True


def _read_balanced(source: str, index: int) -> tuple[str, int] | None:
    if index >= len(source) or source[index] != "{":
        return None
    depth = 0
    escaped = False
    start = index
    while index < len(source):
        ch = source[index]
        if escaped:
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1], index + 1
        index += 1
    return None


def _read_tex_atom(source: str, index: int) -> tuple[str, int] | None:
    """Read one TeX argument: a braced group, a command, or a single character."""
    index = _skip_spaces(source, index)
    if index >= len(source):
        return None
    if source[index] == "{":
        group = _read_balanced(source, index)
        if group is None:
            return None
        return group[0][1:-1], group[1]
    if source[index] == "\\":
        if index + 1 < len(source) and source[index + 1].isalpha():
            end = index + 2
            while end < len(source) and source[end].isalpha():
                end += 1
            return source[index:end], end
        if index + 1 < len(source):
            return source[index : index + 2], index + 2
        return None
    return source[index], index + 1


def _rewrite_underbrace(source: str) -> str:
    """Turn \\underbrace{body}_{label} into {body}_{label} for mathtext."""
    out: list[str] = []
    index = 0
    while index < len(source):
        matched: tuple[str, str] | None = None
        for command, joiner in _BRACE_MACROS:
            if _command_at(source, index, command):
                matched = (command, joiner)
                break
        if matched is None:
            out.append(source[index])
            index += 1
            continue
        command, joiner = matched
        cursor = _skip_spaces(source, index + len(command))
        body = _read_tex_atom(source, cursor)
        if body is None:
            out.append(source[index])
            index += 1
            continue
        cursor = _skip_spaces(source, body[1])
        if cursor >= len(source) or source[cursor] != joiner:
            out.append("{" + _rewrite_underbrace(body[0]) + "}")
            index = body[1]
            continue
        label = _read_tex_atom(source, cursor + 1)
        if label is None:
            out.append(source[index])
            index += 1
            continue
        out.append(
            "{"
            + _rewrite_underbrace(body[0])
            + "}"
            + joiner
            + "{"
            + _rewrite_underbrace(label[0])
            + "}"
        )
        index = label[1]
    return "".join(out)


def _rewrite_fracs(source: str) -> str:
    """Brace TeX shorthand such as \\frac1n and map \\tfrac to \\frac."""
    out: list[str] = []
    index = 0
    while index < len(source):
        matched = next((macro for macro in _FRAC_MACROS if _command_at(source, index, macro)), None)
        if matched is None:
            out.append(source[index])
            index += 1
            continue
        numerator = _read_tex_atom(source, index + len(matched))
        if numerator is None:
            out.append(source[index])
            index += 1
            continue
        denominator = _read_tex_atom(source, numerator[1])
        if denominator is None:
            out.append(source[index])
            index += 1
            continue
        command = "\\frac" if matched == "\\tfrac" else matched
        out.append(
            command
            + "{"
            + _rewrite_fracs(numerator[0])
            + "}{"
            + _rewrite_fracs(denominator[0])
            + "}"
        )
        index = denominator[1]
    return "".join(out)


def _rewrite_sqrts(source: str) -> str:
    """Brace unbraced \\sqrt arguments such as \\sqrt2."""
    out: list[str] = []
    index = 0
    command = "\\sqrt"
    while index < len(source):
        if not _command_at(source, index, command):
            out.append(source[index])
            index += 1
            continue
        cursor = _skip_spaces(source, index + len(command))
        if cursor < len(source) and source[cursor] == "[":
            # Optional root index is left intact; mathtext may still reject it.
            out.append(source[index])
            index += 1
            continue
        atom = _read_tex_atom(source, cursor)
        if atom is None:
            out.append(source[index])
            index += 1
            continue
        out.append(command + "{" + _rewrite_sqrts(atom[0]) + "}")
        index = atom[1]
    return "".join(out)


def _rewrite_pmod(source: str) -> str:
    out: list[str] = []
    index = 0
    command = "\\pmod"
    while index < len(source):
        if not _command_at(source, index, command):
            out.append(source[index])
            index += 1
            continue
        atom = _read_tex_atom(source, index + len(command))
        if atom is None:
            out.append(source[index])
            index += 1
            continue
        out.append("(\\operatorname{mod}\\ " + _rewrite_pmod(atom[0]) + ")")
        index = atom[1]
    return "".join(out)


def normalize_mathtext(source: str) -> str:
    """Rewrite matplotlib-unsupported TeX into mathtext-safe equivalents."""
    raw = source or ""
    if not raw:
        return ""
    rewritten = _rewrite_underbrace(raw)
    rewritten = _rewrite_fracs(rewritten)
    rewritten = _rewrite_sqrts(rewritten)
    rewritten = _rewrite_pmod(rewritten)
    rewritten = _SIZE_PREFIX.sub("", rewritten)
    for pattern, replacement in _MACRO_REWRITE:
        rewritten = pattern.sub(replacement, rewritten)
    return rewritten


def _braces_balanced(source: str) -> bool:
    depth = 0
    escaped = False
    for ch in source:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _normalize_render_args(
    tex: str,
    color: str,
    fontsize: int,
    max_w: int,
    max_h: int,
    dpi: int,
) -> tuple[str, str, int, int, int, int] | None:
    source = wrap_tex(tex)
    if source:
        source = normalize_mathtext(source)
    if not source or len(source) > _MAX_TEX_LEN or not _braces_balanced(source):
        return None
    return (
        source,
        _hex(color),
        _clamp_int(fontsize, 36, _MIN_FONTSIZE, _MAX_FONTSIZE),
        _clamp_int(max_w, 1600, _MIN_BOUND, _MAX_BOUND),
        _clamp_int(max_h, 280, _MIN_BOUND, _MAX_BOUND),
        _clamp_int(dpi, DEFAULT_DPI, _MIN_DPI, _MAX_DPI),
    )


def _cache_key_normalized(
    source: str,
    hex_color: str,
    size: int,
    width: int,
    height: int,
    dots: int,
) -> str:
    payload = {
        "tex": source,
        "color": hex_color,
        "fontsize": size,
        "max_w": width,
        "max_h": height,
        "dpi": dots,
        "renderer": RENDERER_VERSION,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def cache_key(
    tex: str,
    color: str = "#F7F1E3",
    fontsize: int = 36,
    max_w: int = 1600,
    max_h: int = 280,
    dpi: int = DEFAULT_DPI,
) -> str:
    """Stable digest of every input that changes a math PNG."""
    normalized = _normalize_render_args(tex, color, fontsize, max_w, max_h, dpi)
    if normalized is None:
        source = wrap_tex(tex) or (tex or "")
        payload = {
            "tex": source,
            "color": _hex(color),
            "fontsize": fontsize,
            "max_w": max_w,
            "max_h": max_h,
            "dpi": dpi,
            "renderer": RENDERER_VERSION,
            "invalid": True,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
    source, hex_color, size, width, height, dots = normalized
    return _cache_key_normalized(source, hex_color, size, width, height, dots)


def _close_image(image: Image.Image | None) -> None:
    if image is None:
        return
    try:
        image.close()
    except Exception:
        pass


def _close_figure(fig) -> None:
    if fig is None:
        return
    try:
        fig.clf()
    except Exception:
        pass
    canvas = getattr(fig, "canvas", None)
    if canvas is not None:
        try:
            canvas.figure = None
        except Exception:
            pass


def _image_from_png_bytes(data: bytes) -> Image.Image | None:
    buf = io.BytesIO(data)
    opened: Image.Image | None = None
    try:
        opened = Image.open(buf)
        opened.load()
        converted = opened.convert("RGBA")
        return converted
    except Exception:
        return None
    finally:
        _close_image(opened)
        buf.close()


def _png_readable_bytes(path: Path) -> bytes | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) < 8 or not data.startswith(_PNG_MAGIC):
        return None
    image = _image_from_png_bytes(data)
    if image is None:
        return None
    _close_image(image)
    return data


def _cache_png_path(key: str, root: Path | None = None) -> Path | None:
    try:
        folder = root if root is not None else cache_dir()
        folder.mkdir(parents=True, exist_ok=True)
        return folder / f"{key}.png"
    except (OSError, SystemExit, ValueError):
        return None


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.stem}.", suffix=".tmp.png", dir=str(dest.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            from paths import replace_file

            replace_file(tmp, dest)
        except Exception:
            os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _render_png_bytes(
    source: str,
    color: str,
    fontsize: int,
    max_w: int,
    max_h: int,
    dpi: int,
) -> bytes | None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
    except Exception:
        return None

    fig = None
    current: Image.Image | None = None
    try:
        fig = Figure(figsize=(14, 3.2), dpi=dpi)
        fig.patch.set_alpha(0.0)
        canvas = FigureCanvasAgg(fig)
        ax = fig.add_axes((0, 0, 1, 1))
        ax.set_axis_off()
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.text(
            0.5,
            0.5,
            source,
            ha="center",
            va="center",
            color=color,
            fontsize=fontsize,
            usetex=False,
        )
        canvas.draw()
        width, height = (int(v) for v in canvas.get_width_height())
        if width <= 2 or height <= 2:
            return None
        raw = np.frombuffer(memoryview(canvas.buffer_rgba()), dtype=np.uint8).reshape((height, width, 4))
        alpha = raw[:, :, 3]
        rows = np.flatnonzero(alpha.any(axis=1))
        cols = np.flatnonzero(alpha.any(axis=0))
        if rows.size and cols.size:
            pad = 8
            y0 = max(0, int(rows[0]) - pad)
            y1 = min(height, int(rows[-1]) + 1 + pad)
            x0 = max(0, int(cols[0]) - pad)
            x1 = min(width, int(cols[-1]) + 1 + pad)
            # Copy the cropped Agg slice so the returned PNG does not alias matplotlib memory.
            pixels = raw[y0:y1, x0:x1].copy()
        else:
            pixels = raw.copy()
        current = Image.fromarray(pixels, mode="RGBA")
        if current.width > max_w or current.height > max_h:
            current.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        try:
            current.save(out, format="PNG")
            return out.getvalue()
        finally:
            out.close()
    except Exception:
        return None
    finally:
        _close_image(current)
        _close_figure(fig)


@lru_cache(maxsize=128)
def _cached_png(
    source: str,
    color: str,
    fontsize: int,
    max_w: int,
    max_h: int,
    dpi: int,
    cache_root: str = "",
) -> bytes | None:
    key = _cache_key_normalized(source, color, fontsize, max_w, max_h, dpi)
    path = _cache_png_path(key, Path(cache_root) if cache_root else None)
    if path is not None:
        cached = _png_readable_bytes(path)
        if cached is not None:
            return cached
    with _RENDER_LOCK:
        if path is not None:
            cached = _png_readable_bytes(path)
            if cached is not None:
                return cached
        data = _render_png_bytes(source, color, fontsize, max_w, max_h, dpi)
        if data and path is not None:
            try:
                _atomic_write_bytes(path, data)
            except OSError:
                pass
        return data


def clear_render_cache() -> None:
    """Drop the in-process math PNG cache. Disk files stay until the next key miss."""
    _cached_png.cache_clear()


def render_math(
    tex: str,
    color: str = "#F7F1E3",
    fontsize: int = 36,
    max_w: int = 1600,
    max_h: int = 280,
    dpi: int = DEFAULT_DPI,
) -> Image.Image | None:
    """Return an RGBA image of the equation, or None if mathtext fails."""
    normalized = _normalize_render_args(tex, color, fontsize, max_w, max_h, dpi)
    if normalized is None:
        return None
    source, hex_color, size, width, height, dots = normalized
    try:
        cache_root = str(cache_dir())
    except (OSError, SystemExit, ValueError):
        cache_root = ""
    data = _cached_png(source, hex_color, size, width, height, dots, cache_root)
    if not data:
        return None
    # _image_from_png_bytes decodes into a fresh RGBA image owned by the caller.
    return _image_from_png_bytes(data)


def paste_math(draw, box: tuple[int, int, int, int], tex: str, color, fontsize: int = 36) -> bool:
    canvas = getattr(draw, "_vf_img", None)
    if canvas is None or not tex:
        return False
    x0, y0, x1, y1 = (int(v) for v in box)
    piece = render_math(tex, color=_hex(color), fontsize=fontsize, max_w=max(80, x1 - x0), max_h=max(40, y1 - y0))
    if piece is None:
        return False
    try:
        x = x0 + max(0, (x1 - x0 - piece.width) // 2)
        y = y0 + max(0, (y1 - y0 - piece.height) // 2)
        if canvas.mode != "RGBA" and piece.mode == "RGBA":
            canvas.paste(piece, (x, y), piece)
        else:
            canvas.paste(piece, (x, y), piece if piece.mode == "RGBA" else None)
        return True
    finally:
        _close_image(piece)
