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

_LATEXISH = re.compile(r"[\\^_{}]|\\frac|\\sum|\\int|\\sqrt|\\cdot|\\times|\\leq|\\geq")

# Bump when raster output changes so stale shared PNGs are not reused.
RENDERER_VERSION = "2"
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
    return bool(_LATEXISH.search(raw))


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
    else:
        source, hex_color, size, width, height, dots = normalized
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
    try:
        import matplotlib.pyplot as plt

        plt.close(fig)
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


def _cache_png_path(key: str) -> Path | None:
    try:
        folder = cache_dir()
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
    converted: Image.Image | None = None
    cropped: Image.Image | None = None
    bands: tuple[Image.Image, ...] | None = None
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
        # Copy the Agg buffer so the returned PNG does not alias matplotlib memory.
        flat = np.frombuffer(memoryview(canvas.buffer_rgba()), dtype=np.uint8)
        pixels = flat.reshape((height, width, 4)).copy()
        converted = Image.fromarray(pixels, mode="RGBA")
        current = converted
        if current.width <= 2 or current.height <= 2:
            return None
        bands = current.split()
        box = bands[-1].getbbox()
        if box:
            pad = 8
            box = (
                max(0, box[0] - pad),
                max(0, box[1] - pad),
                min(current.width, box[2] + pad),
                min(current.height, box[3] + pad),
            )
            cropped = current.crop(box)
            current = cropped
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
        if bands:
            for band in bands:
                _close_image(band)
        _close_image(cropped)
        if converted is not cropped:
            _close_image(converted)
        _close_figure(fig)


@lru_cache(maxsize=128)
def _cached_png(
    source: str,
    color: str,
    fontsize: int,
    max_w: int,
    max_h: int,
    dpi: int,
) -> bytes | None:
    key = cache_key(source, color=color, fontsize=fontsize, max_w=max_w, max_h=max_h, dpi=dpi)
    path = _cache_png_path(key)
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
    data = _cached_png(source, hex_color, size, width, height, dots)
    if not data:
        return None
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
