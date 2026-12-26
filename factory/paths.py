#!/usr/bin/env python3
"""OS-specific font and tool locations (Windows, macOS, Linux)."""

from __future__ import annotations

import errno
import os
import shutil
import sys
import tempfile
import time
from contextvars import ContextVar, Token
from pathlib import Path

IS_WIN = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")

_FONT_OVERRIDES: ContextVar[dict[str, str] | None] = ContextVar("vf_font_overrides", default=None)


def active_font_overrides() -> dict[str, str]:
    """Return a copy of the active thread/context-scoped font override mapping."""
    return dict(_FONT_OVERRIDES.get() or {})


def set_font_overrides(overrides: dict[str, str] | None) -> Token[dict[str, str] | None]:
    """Set scoped font overrides for the current context."""
    cleaned = {str(k): str(v) for k, v in overrides.items() if v} if overrides else None
    return _FONT_OVERRIDES.set(cleaned)


def reset_font_overrides(token: Token[dict[str, str] | None]) -> None:
    """Restore scoped font overrides from a previous token."""
    _FONT_OVERRIDES.reset(token)


def _font_env(key: str, *, use_env: bool = True) -> str | None:
    if not use_env:
        return None
    overrides = _FONT_OVERRIDES.get()
    if overrides and key in overrides:
        return overrides[key]
    return os.environ.get(key)


def _file(path: Path | str) -> str | None:
    p = Path(path)
    return str(p) if p.is_file() else None


def _dir(path: Path | str) -> str | None:
    p = Path(path)
    return str(p) if p.is_dir() else None


def _home_fonts() -> list[Path]:
    home = Path.home()
    return [
        home / "Library" / "Fonts",
        home / ".fonts",
        home / ".local" / "share" / "fonts",
    ]


def font_search_dirs(*, use_env: bool = True) -> list[Path]:
    dirs: list[Path] = []
    extra = _font_env("VF_FONTSDIR", use_env=use_env)
    if extra:
        dirs.append(Path(extra))
    if IS_WIN:
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        dirs.append(windir / "Fonts")
    elif IS_MAC:
        dirs.extend(
            [
                Path("/System/Library/Fonts"),
                Path("/System/Library/Fonts/Supplemental"),
                Path("/Library/Fonts"),
                Path.home() / "Library" / "Fonts",
                Path("/opt/homebrew/share/fonts"),
                Path("/usr/local/share/fonts"),
            ]
        )
    else:
        dirs.extend(
            [
                Path("/usr/share/fonts"),
                Path("/usr/share/fonts/opentype/noto"),
                Path("/usr/share/fonts/truetype/noto"),
                Path("/usr/share/fonts/truetype/dejavu"),
                Path("/usr/local/share/fonts"),
                Path.home() / ".fonts",
                Path.home() / ".local" / "share" / "fonts",
            ]
        )
    return [d for d in dirs if d.is_dir()]


def _named(names: list[str], *, use_env: bool = True) -> str | None:
    for folder in font_search_dirs(use_env=use_env):
        for name in names:
            hit = _file(folder / name)
            if hit:
                return hit
    return None


def bundled_latin() -> str:
    p = Path(__file__).resolve().parents[1] / "fonts" / "LatinFallback.ttf"
    return str(p) if p.is_file() else ""


def bundled_latin_bold() -> str:
    p = Path(__file__).resolve().parents[1] / "fonts" / "LatinFallback-Bold.ttf"
    return str(p) if p.is_file() else ""


def default_worker_jobs() -> str:
    """Default paint and preview pool size. Windows stays at one worker."""
    return "1" if os.name == "nt" else "3"


def image_pixels(img):
    """Flattened pixel sequence. Pillow 13+ prefers get_flattened_data()."""
    getter = getattr(img, "get_flattened_data", None)
    if callable(getter):
        return getter()
    return img.getdata()


def _renders_latin(path: str) -> bool:
    if not path:
        return False
    try:
        from PIL import Image, ImageDraw, ImageFont

        font = ImageFont.truetype(path, 48)
        img = Image.new("RGB", (80, 80), "white")
        try:
            draw = ImageDraw.Draw(img)
            draw.text((4, 4), "Ag", font=font, fill="black")
            # Reject empty/tofu: at least some dark pixels must appear.
            return any(px[0] < 250 for px in image_pixels(img))
        finally:
            img.close()
    except Exception:
        return False


def latin_regular(*, use_env: bool = True) -> str:
    env = _font_env("VF_FONT_LATIN", use_env=use_env)
    if env and _renders_latin(env):
        return env
    bundled = bundled_latin()
    if bundled and _renders_latin(bundled):
        return bundled
    for name in (
        "segoeui.ttf",
        "arial.ttf",
        "Arial.ttf",
        "calibri.ttf",
        "DejaVuSans.ttf",
        "Helvetica.ttc",
        "NotoSans-Regular.ttf",
        "NotoSans-Regular.otf",
    ):
        hit = _named([name], use_env=use_env)
        if hit and _renders_latin(hit):
            return hit
    return bundled or ""


def latin_bold(*, use_env: bool = True) -> str:
    env = _font_env("VF_FONT_LATIN_BOLD", use_env=use_env)
    if env and _renders_latin(env):
        return env
    bundled = bundled_latin_bold()
    if bundled and _renders_latin(bundled):
        return bundled
    for name in (
        "segoeuib.ttf",
        "arialbd.ttf",
        "Arial Bold.ttf",
        "calibrib.ttf",
        "DejaVuSans-Bold.ttf",
        "NotoSans-Bold.ttf",
    ):
        hit = _named([name], use_env=use_env)
        if hit and _renders_latin(hit):
            return hit
    return latin_regular(use_env=use_env)


def bundled_cjk() -> str:
    bundled = Path(__file__).resolve().parents[1] / "fonts" / "CJKFallback.ttf"
    return str(bundled) if bundled.is_file() else ""


def extra_cjk(*, use_env: bool = True) -> str:
    """System CJK face used after the bundle for punctuation and rare marks."""
    env = _font_env("VF_FONT_CJK_EXTRA", use_env=use_env)
    if env and Path(env).is_file():
        return env
    return (
        _named(
            [
                "NotoSansCJK-Regular.ttc",
                "NotoSansCJK-Regular.otf",
                "NotoSansCJKsc-Regular.otf",
                "NotoSansSC-Regular.otf",
                "NotoSansSC-Regular.ttf",
                "NotoSansCJKtc-Regular.otf",
                "SourceHanSansSC-Regular.otf",
                "msyh.ttc",
                "msyh.ttf",
                "PingFang.ttc",
                "PingFang SC.ttc",
            ],
            use_env=use_env,
        )
        or ""
    )


def cjk_regular(*, use_env: bool = True) -> str:
    env = _font_env("VF_FONT_CJK", use_env=use_env)
    if env and Path(env).is_file():
        return env
    bundled = bundled_cjk()
    if bundled:
        return bundled
    return (
        _named(
            [
                "NotoSansCJK-Regular.ttc",
                "NotoSansCJK-Regular.otf",
                "NotoSansCJKsc-Regular.otf",
                "NotoSansSC-Regular.otf",
                "NotoSansSC-Regular.ttf",
                "msyh.ttc",
                "msyh.ttf",
                "simhei.ttf",
                "Deng.ttf",
                "simsun.ttc",
                "mingliu.ttc",
                "PingFang.ttc",
                "PingFang SC.ttc",
                "STHeiti Light.ttc",
                "STHeiti Medium.ttc",
                "Hiragino Sans GB.ttc",
                "Songti.ttc",
                "Songti SC.ttc",
                "Arial Unicode.ttf",
            ],
            use_env=use_env,
        )
        or ""
    )


def cjk_bold(*, use_env: bool = True) -> str:
    env = _font_env("VF_FONT_CJK_BOLD", use_env=use_env)
    if env and Path(env).is_file():
        return env
    return (
        _named(
            [
                "NotoSansCJK-Bold.ttc",
                "msyhbd.ttc",
                "msyhbd.ttf",
                "simhei.ttf",
                "STHeiti Medium.ttc",
                "PingFang.ttc",
            ],
            use_env=use_env,
        )
        or cjk_regular(use_env=use_env)
    )


def fonts_dir(*, use_env: bool = True) -> str:
    env = _font_env("VF_FONTSDIR", use_env=use_env)
    if env and Path(env).is_dir():
        return env
    if IS_WIN:
        return str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts")
    if IS_MAC:
        for candidate in (
            Path("/System/Library/Fonts/Supplemental"),
            Path("/Library/Fonts"),
            Path("/System/Library/Fonts"),
        ):
            if candidate.is_dir():
                return str(candidate)
    for candidate in (
        Path("/usr/share/fonts/opentype/noto"),
        Path("/usr/share/fonts"),
    ):
        if candidate.is_dir():
            return str(candidate)
    dirs = font_search_dirs(use_env=use_env)
    return str(dirs[0]) if dirs else ""


def caption_font_name() -> str:
    env = os.environ.get("VF_CAPTION_FONT")
    if env:
        return env
    if IS_WIN:
        return "Microsoft YaHei"
    if IS_MAC:
        return "PingFang SC"
    return "Noto Sans CJK SC"


def ffmpeg_candidates() -> list[Path]:
    home = Path.home()
    raw = os.environ.get("FFMPEG") or os.environ.get("VF_FFMPEG") or ""
    items = [
        Path(raw) if raw.strip() else None,
        Path("/opt/homebrew/bin/ffmpeg"),
        Path("/usr/local/bin/ffmpeg"),
        Path("/usr/bin/ffmpeg"),
        Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
        Path(r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"),
        home / "scoop" / "apps" / "ffmpeg" / "current" / "bin" / "ffmpeg.exe",
        home / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe",
    ]
    return [p for p in items if p is not None and p.is_file()]


def replace_file(src: Path, dest: Path, attempts: int = 8) -> Path:
    """Atomically replace dest with src. Retries WinError 32 (Dropbox / Defender / preview lock)."""
    src = Path(src)
    dest = Path(dest)
    if not src.exists():
        raise FileNotFoundError(src)
    if dest.exists():
        try:
            if src.resolve() == dest.resolve():
                return dest
        except OSError:
            pass
    dest.parent.mkdir(parents=True, exist_ok=True)
    tries = max(1, int(attempts))
    last: OSError | None = None
    tmp: Path | None = None
    try:
        for i in range(tries):
            active = tmp if tmp is not None else src
            try:
                os.replace(active, dest)
                if tmp is not None:
                    tmp = None
                    try:
                        src.unlink(missing_ok=True)
                    except OSError:
                        pass
                return dest
            except OSError as exc:
                if exc.errno == errno.EXDEV and tmp is None:
                    fd, tmp_name = tempfile.mkstemp(
                        prefix=f".{dest.name}.",
                        suffix=".tmp",
                        dir=str(dest.parent),
                    )
                    os.close(fd)
                    tmp = Path(tmp_name)
                    shutil.copy2(src, tmp)
                    try:
                        os.replace(tmp, dest)
                        tmp = None
                        try:
                            src.unlink(missing_ok=True)
                        except OSError:
                            pass
                        return dest
                    except OSError as inner_exc:
                        last = inner_exc
                else:
                    last = exc
                if i + 1 < tries:
                    time.sleep(0.2 * (i + 1))
        assert last is not None
        raise last
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
