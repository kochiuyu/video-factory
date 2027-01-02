#!/usr/bin/env python3
"""Print font/ffmpeg status and write a CJK probe PNG."""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PIL import Image, ImageDraw, ImageFont

from catalog import out_root
from glyphs import char_ok, face_paths, scan_lesson
from paths import (
    bundled_cjk,
    bundled_latin,
    caption_font_name,
    cjk_regular,
    extra_cjk,
    font_search_dirs,
    fonts_dir,
    latin_regular,
)
from validate import collect_yaml_targets, load_lesson

LESSONS = Path(__file__).resolve().parents[1] / "lessons"

REQUIRED_ENCODERS = ("libx264", "aac", "pcm_s16le")
REQUIRED_FILTERS = ("loudnorm",)
_GOOGLE_KEY_ENV = ("VF_GOOGLE_TTS_KEY", "GOOGLE_API_KEY", "GOOGLE_CLOUD_API_KEY")
_GOOGLE_SA_ENV = ("VF_GOOGLE_TTS_CREDENTIALS", "GOOGLE_APPLICATION_CREDENTIALS")
_GOOGLE_TTS_ALIASES = frozenset({
    "google",
    "gcloud",
    "google-cloud",
    "gcp",
    "google-chirp3",
    "chirp3",
    "google-chirp3-hd",
    "chirp3-hd",
})
_HK_FONT_NAMES = (
    "NotoSansCJKhk-Regular.otf",
    "NotoSansHK-Regular.otf",
    "NotoSansHK-Regular.ttf",
    "NotoSansCJK-Regular.ttc",
    "msjh.ttc",
    "msjh.ttf",
    "mingliu.ttc",
    "PingFang HK.ttc",
    "PingFangHK.ttc",
)


def lesson_yaml_paths(lessons: Path | None = None) -> list[Path]:
    """Lesson YAML files under ``lessons/``, walked like validate directory targets."""
    root = LESSONS if lessons is None else Path(lessons)
    return [path for kind, path in collect_yaml_targets([root]) if kind == "file"]


def write_probe(dest: Path, latin: str, cjk: str) -> Path:
    """Paint the CJK probe PNG and close the image after save."""
    img = Image.new("RGB", (960, 280), (247, 244, 238))
    try:
        draw = ImageDraw.Draw(img)
        if latin:
            draw.text((40, 40), "Incentives  Ag", font=ImageFont.truetype(latin, 48), fill=(11, 31, 58))
        draw.text((40, 140), "激励，沉没。機會？", font=ImageFont.truetype(cjk, 48), fill=(11, 31, 58))
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.save(dest)
    finally:
        img.close()
    return dest


def cjk_hk_regular() -> str:
    """Best-effort Traditional Chinese / Hong Kong face, else the factory CJK font."""
    env = (os.environ.get("VF_FONT_CJK_HK") or "").strip()
    if env and Path(env).is_file():
        return env
    for folder in font_search_dirs():
        for name in _HK_FONT_NAMES:
            hit = folder / name
            if hit.is_file():
                return str(hit)
    return cjk_regular() or extra_cjk() or ""


def _secret_present_in_env(names: tuple[str, ...]) -> bool:
    return any((os.environ.get(name) or "").strip() for name in names)


def _google_key_file_present() -> bool:
    """True when a Google TTS key file exists and is non-empty. Never returns the key."""
    root = Path(__file__).resolve().parents[1]
    named = (os.environ.get("VF_GOOGLE_TTS_KEY_FILE") or "").strip()
    candidates: list[Path] = []
    if named:
        candidates.append(Path(named))
    candidates.extend(
        [
            root / "secrets" / "google-tts-key.txt",
            root / ".google-tts-key",
            root / "google-tts-key.txt",
        ]
    )
    dotenv = root / ".env"
    if dotenv.is_file():
        try:
            lines = dotenv.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            if key.strip() in _GOOGLE_KEY_ENV and val.strip().strip('"').strip("'"):
                return True
    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if text:
            return True
    return False


def _dotenv_values() -> dict[str, str]:
    """Parse the project .env without returning it to callers that print diagnostics."""
    root = Path(__file__).resolve().parents[1]
    dotenv = root / ".env"
    values: dict[str, str] = {}
    if not dotenv.is_file():
        return values
    try:
        lines = dotenv.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        name = key.strip()
        if name:
            values[name] = val.strip().strip('"').strip("'")
    return values


def _sa_path_is_file(raw: str) -> bool:
    text = (raw or "").strip().strip('"').strip("'")
    if not text:
        return False
    try:
        return Path(text).is_file()
    except OSError:
        return False


def _google_sa_credentials_present() -> bool:
    """True when a service-account JSON path is configured and the file exists."""
    dotenv = _dotenv_values()
    for name in _GOOGLE_SA_ENV:
        if _sa_path_is_file(os.environ.get(name) or "") or _sa_path_is_file(dotenv.get(name) or ""):
            return True
    return False


def google_tts_credentials_present() -> bool:
    """Boolean presence of Google TTS credentials. Secrets and paths are never returned."""
    return (
        _secret_present_in_env(_GOOGLE_KEY_ENV)
        or _google_key_file_present()
        or _google_sa_credentials_present()
    )


def _tts_backend_name() -> str:
    raw = os.environ.get("VF_TTS", "edge").strip().lower()
    if raw in _GOOGLE_TTS_ALIASES:
        return "google"
    if raw in {"edge-then-google", "edge+google", "fallback"}:
        return "edge-then-google"
    return "edge"


def _module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, ModuleNotFoundError):
        return False


def _hidden_run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "stdin": subprocess.DEVNULL,
    }
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(cmd, **kwargs)


def _tool_version(exe: str, timeout: int) -> dict[str, Any]:
    try:
        proc = _hidden_run([exe, "-hide_banner", "-version"], timeout)
    except FileNotFoundError:
        return {"found": False, "path": exe, "version": None, "error": f"{exe} was not found"}
    except subprocess.TimeoutExpired:
        return {"found": True, "path": exe, "version": None, "error": f"{exe} -version timed out"}
    except OSError as exc:
        return {"found": False, "path": exe, "version": None, "error": str(exc)}
    text = (proc.stdout or "") + (proc.stderr or "")
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return {
        "found": proc.returncode == 0 or bool(first),
        "path": exe,
        "version": first or None,
        "error": None if first else f"{exe} -version exited {proc.returncode}",
    }


def _ffmpeg_listing(exe: str, flag: str, timeout: int) -> str:
    proc = _hidden_run([exe, "-hide_banner", flag], timeout)
    return (proc.stdout or "") + (proc.stderr or "")


def _listed_names(listing: str, names: tuple[str, ...]) -> dict[str, bool]:
    found = dict.fromkeys(names, False)
    for line in listing.splitlines():
        tokens = line.split()
        for name in names:
            if name in tokens:
                found[name] = True
    return found


def _pillow_info() -> dict[str, Any]:
    try:
        import PIL

        version = getattr(PIL, "__version__", None)
        return {"available": True, "version": version, "error": None}
    except Exception as exc:
        return {"available": False, "version": None, "error": str(exc)}


def _manim_info(*, import_manim: bool) -> dict[str, Any]:
    available = _module_available("manim")
    info: dict[str, Any] = {
        "available": available,
        "imported": False,
        "version": None,
        "error": None,
    }
    if not import_manim:
        return info
    if not available:
        info["error"] = "manim is not installed"
        return info
    try:
        import manim

        info["imported"] = True
        info["version"] = str(getattr(manim, "__version__", "unknown"))
    except Exception as exc:
        info["error"] = str(exc)
    return info


def _output_root_info(override: Path | str | None = None) -> dict[str, Any]:
    info: dict[str, Any] = {
        "path": None,
        "writable": False,
        "disk_free_bytes": None,
        "disk_total_bytes": None,
        "error": None,
    }
    try:
        root = out_root(override)
    except SystemExit as exc:
        info["error"] = str(exc)
        return info
    except Exception as exc:
        info["error"] = str(exc)
        return info
    info["path"] = str(root)
    probe = root / f".vf-diagnose-write-{os.getpid()}"
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe.write_text("ok", encoding="utf-8")
        info["writable"] = probe.is_file()
    except OSError as exc:
        info["writable"] = False
        info["error"] = str(exc)
    finally:
        try:
            probe.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        usage = shutil.disk_usage(root)
        info["disk_free_bytes"] = int(usage.free)
        info["disk_total_bytes"] = int(usage.total)
    except OSError as exc:
        if not info["error"]:
            info["error"] = str(exc)
    return info


def _package_version(name: str) -> str | None:
    """Read package metadata without importing native PDF libraries."""
    try:
        return importlib.metadata.version(name)
    except (importlib.metadata.PackageNotFoundError, OSError, ValueError):
        return None


def _powerpoint_installation() -> str | None:
    """Probe PowerPoint registration without launching the application."""
    if sys.platform == "win32":
        try:
            import winreg

            key = r"PowerPoint.Application\CLSID"
            if winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, key):
                return "PowerPoint.Application (COM)"
        except (ImportError, OSError):
            return None
    elif sys.platform == "darwin":
        app = Path("/Applications/Microsoft PowerPoint.app")
        if app.exists():
            return str(app)
    return None


def _deck_import_tools() -> dict[str, str | None]:
    """Report optional deck-import dependencies without affecting build readiness."""
    pdftoppm = os.environ.get("VF_PDFTOPPM", "").strip()
    soffice = os.environ.get("VF_SOFFICE", "").strip()
    return {
        "pypdfium2": _package_version("pypdfium2"),
        "pymupdf": _package_version("PyMuPDF"),
        "pdftoppm": pdftoppm or shutil.which("pdftoppm"),
        "VF_LATEX": os.environ.get("VF_LATEX", "").strip() or None,
        "latexmk": shutil.which("latexmk"),
        "pdflatex": shutil.which("pdflatex"),
        "xelatex": shutil.which("xelatex"),
        "lualatex": shutil.which("lualatex"),
        "powerpoint": _powerpoint_installation(),
        "soffice": soffice or shutil.which("soffice") or shutil.which("libreoffice"),
    }


def collect_diagnostics(
    *,
    import_manim: bool = False,
    out: Path | str | None = None,
) -> dict[str, Any]:
    """Machine-readable factory environment report. Secret values are never included."""
    from ff import ffmpeg_timeout

    timeout = ffmpeg_timeout()
    ffmpeg_info: dict[str, Any] = {
        "found": False,
        "path": None,
        "version": None,
        "error": None,
        "encoders": dict.fromkeys(REQUIRED_ENCODERS, False),
        "filters": dict.fromkeys(REQUIRED_FILTERS, False),
    }
    ffprobe_info: dict[str, Any] = {
        "found": False,
        "path": None,
        "version": None,
        "error": None,
    }
    try:
        from ff import ffmpeg_exe, ffprobe_exe

        try:
            ffmpeg_path = ffmpeg_exe()
            version = _tool_version(ffmpeg_path, timeout)
            ffmpeg_info.update(version)
            if version.get("found"):
                try:
                    encoders = _listed_names(
                        _ffmpeg_listing(ffmpeg_path, "-encoders", timeout),
                        REQUIRED_ENCODERS,
                    )
                    filters = _listed_names(
                        _ffmpeg_listing(ffmpeg_path, "-filters", timeout),
                        REQUIRED_FILTERS,
                    )
                    ffmpeg_info["encoders"] = encoders
                    ffmpeg_info["filters"] = filters
                except (OSError, subprocess.SubprocessError, subprocess.TimeoutExpired) as exc:
                    ffmpeg_info["error"] = str(exc)
        except FileNotFoundError as exc:
            ffmpeg_info["error"] = str(exc)
        try:
            probe_path = ffprobe_exe()
            ffprobe_info.update(_tool_version(probe_path, timeout))
        except FileNotFoundError as exc:
            ffprobe_info["error"] = str(exc)
    except Exception as exc:
        ffmpeg_info["error"] = str(exc)

    backend = _tts_backend_name()
    edge_available = _module_available("edge_tts")
    google_credentials = google_tts_credentials_present()
    if backend == "google":
        tts_ready = google_credentials
    elif backend == "edge-then-google":
        tts_ready = edge_available or google_credentials
    else:
        tts_ready = edge_available

    latin = latin_regular()
    cjk = cjk_regular()
    extra = extra_cjk()
    fonts = {
        "en": latin or None,
        "zh": cjk or None,
        "zh_hk": cjk_hk_regular() or None,
        "latin": latin or None,
        "cjk": cjk or None,
        "cjk_extra": extra or None,
        "bundled_latin": bundled_latin() or None,
        "bundled_cjk": bundled_cjk() or None,
        "fonts_dir": fonts_dir() or None,
        "caption": caption_font_name(),
        "stack": face_paths(),
    }
    payload: dict[str, Any] = {
        "python": {
            "version": sys.version.split()[0],
            "executable": sys.executable,
            "platform": sys.platform,
            "platform_detail": platform.platform(),
        },
        "ffmpeg": ffmpeg_info,
        "ffprobe": ffprobe_info,
        "pillow": _pillow_info(),
        "fonts": fonts,
        "manim": _manim_info(import_manim=import_manim),
        "tts": {
            "backend": backend,
            "edge_tts_available": edge_available,
            "google_credentials_present": google_credentials,
            "ready": tts_ready,
        },
        "output": _output_root_info(out),
        "deck_import": _deck_import_tools(),
    }
    payload["ok"] = bool(
        ffmpeg_info.get("found")
        and all(ffmpeg_info.get("encoders", {}).get(name) for name in REQUIRED_ENCODERS)
        and all(ffmpeg_info.get("filters", {}).get(name) for name in REQUIRED_FILTERS)
        and fonts.get("zh")
        and payload["output"].get("writable")
        and payload["pillow"].get("available")
    )
    return payload


def _cli_argv(argv: list[str] | None) -> list[str]:
    if argv is not None:
        return list(argv)
    # Tests and library callers invoke main() with no args. Do not consume
    # unittest's sys.argv unless this file is the process entry point.
    if __name__ != "__main__":
        return []
    return sys.argv[1:]


def _parse_cli(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Factory font, FFmpeg, and environment diagnostics")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable diagnostics")
    parser.add_argument(
        "--import-manim",
        action="store_true",
        help="Import Manim when collecting diagnostics (off by default)",
    )
    return parser.parse_args(argv)


def _print_human_diagnose(*, import_manim: bool = False) -> None:
    latin = latin_regular()
    cjk = cjk_regular()
    extra = extra_cjk()
    print("platform:", sys.platform)
    print("latin   :", latin or "(none)")
    print("cjk     :", cjk or "(none)")
    print("cjk extra:", extra or "(none)")
    print("stack   :", " | ".join(face_paths()) or "(none)")
    print("bundled cjk  :", bundled_cjk() or "(missing fonts/CJKFallback.ttf)")
    print("bundled latin:", bundled_latin() or "(missing fonts/LatinFallback.ttf)")
    print("fontsdir:", fonts_dir() or "(none)")
    print("caption :", caption_font_name())
    if import_manim:
        manim = _manim_info(import_manim=True)
        if manim.get("imported"):
            print("manim   :", f"ok ({manim.get('version')})")
        else:
            print("manim   :", f"unavailable ({manim.get('error') or 'import failed'})")
    if not cjk:
        print("FAIL: no CJK font.")
        raise SystemExit(2)
    out = write_probe(out_root() / "cjk_probe.png", latin, cjk)
    print("probe   :", out)
    print("Open that PNG. Top line English, bottom line Chinese.")
    sample = "Ag / 激励，沉没。機會？！：；、《》「」"
    bad = [ch for ch in sample if ch.strip() and not char_ok(ch)]
    if bad:
        print("FAIL glyphs:", " ".join(f"{ch!r}" for ch in bad))
    else:
        print("glyphs  : mixed Latin/CJK sample ok after sanitize")
    for path in lesson_yaml_paths():
        try:
            hits = scan_lesson(load_lesson(path))
        except Exception as exc:
            print("FAIL", path.name, exc)
            continue
        if hits:
            print("FAIL", path.name)
            for h in hits:
                print(" -", h)
        else:
            print("glyphs  :", path.name, "ok")


def main(argv: list[str] | None = None) -> None:
    opts = _parse_cli(_cli_argv(argv))
    if opts.json:
        payload = collect_diagnostics(import_manim=opts.import_manim)
        print(json.dumps(payload, indent=2, sort_keys=True))
        return
    _print_human_diagnose(import_manim=opts.import_manim)


if __name__ == "__main__":
    main()
