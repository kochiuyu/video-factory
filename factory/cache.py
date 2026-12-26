#!/usr/bin/env python3
"""Tiny content stamps so a step can skip when its inputs did not change."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
import tempfile
from collections.abc import Callable, Mapping
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

# Streaming chunk size keeps fingerprinting memory-safe for large clips and WAVs.
_HASH_CHUNK = 64 * 1024
_ADDR_RE = re.compile(r" at 0x[0-9a-fA-F]+")


def _json_scalar_key(key: Any) -> str | None:
    """Return the object-key spelling ``json.dumps`` uses for JSON scalar keys."""
    if isinstance(key, str):
        return key
    if key is None:
        return "null"
    if isinstance(key, bool):
        return "true" if key else "false"
    if isinstance(key, int):
        return str(int(key))
    if isinstance(key, float):
        if math.isnan(key):
            return "NaN"
        if math.isinf(key):
            return "Infinity" if key > 0 else "-Infinity"
        if key == 0.0:
            key = 0.0
        return float.__repr__(key)
    return None


def _canonical_sort_token(item: Any) -> str:
    return json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def canonical_obj(obj: Any, _seen: set[int] | None = None) -> Any:
    """Convert ``obj`` into a JSON-native tree with a stable shape.

    Dict keys become strings, mappings keep sorted-key dumps, tuples become
    lists, sets become sorted lists, ``Path`` values become POSIX strings,
    dataclasses become mappings, and ``-0.0`` collapses to ``0.0``. Nested
    values are walked so cache keys stay the same across key order, host
    path separators, and process-specific ``repr()`` / memory addresses.
    """
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        if math.isnan(obj):
            return "NaN"
        if math.isinf(obj):
            return "Infinity" if obj > 0 else "-Infinity"
        if obj == 0.0:
            return 0.0
        return obj
    if isinstance(obj, Path):
        return obj.as_posix()
    if isinstance(obj, (datetime, date, time)):
        return str(obj)
    if isinstance(obj, (bytes, bytearray)):
        return str(bytes(obj))

    seen = _seen if _seen is not None else set()
    track = isinstance(obj, (Mapping, list, tuple, set, frozenset)) or (
        is_dataclass(obj) and not isinstance(obj, type)
    )
    marker = id(obj)
    if track:
        if marker in seen:
            raise ValueError("Circular reference in digest payload")
        seen.add(marker)
    try:
        if is_dataclass(obj) and not isinstance(obj, type):
            return {f.name: canonical_obj(getattr(obj, f.name), seen) for f in fields(obj)}
        if isinstance(obj, Mapping):
            out: dict[str, Any] = {}
            for raw_key, raw_value in obj.items():
                key = _json_scalar_key(raw_key)
                if key is None:
                    canon_key = canonical_obj(raw_key, seen)
                    key = canon_key if isinstance(canon_key, str) else _canonical_sort_token(canon_key)
                if key in out:
                    raise ValueError(f"Duplicate digest key after canonicalization: {key}")
                out[key] = canonical_obj(raw_value, seen)
            return out
        if isinstance(obj, (list, tuple)):
            return [canonical_obj(item, seen) for item in obj]
        if isinstance(obj, (set, frozenset)):
            items = [canonical_obj(item, seen) for item in obj]
            items.sort(key=_canonical_sort_token)
            return items
        text = str(obj)
        if _ADDR_RE.search(text):
            raise TypeError(
                f"Cannot digest {type(obj).__name__} without a stable representation"
            )
        return text
    finally:
        if track:
            seen.discard(marker)


def digest_obj(obj) -> str:
    raw = json.dumps(canonical_obj(obj), sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def sha256_obj(obj: Any) -> str:
    """Full SHA-256 hex digest of a JSON-serializable payload."""
    raw = json.dumps(
        canonical_obj(obj),
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    """SHA-256 hex digest of ``path``, streamed with ``hashlib.file_digest``.

    The handle is closed before this returns.
    """
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def file_fingerprint(path: Path) -> dict:
    """Content-addressed identity: file name, size, and SHA-256 of the bytes.

    Copying a build directory, unzipping an artifact, or restoring a CI cache
    changes ``mtime_ns`` without changing content, so mtime is not part of the
    fingerprint. A same-size rewrite still misses because the digest changes.
    """
    try:
        with path.open("rb") as handle:
            st = os.fstat(handle.fileno())
            if not stat.S_ISREG(st.st_mode):
                return {"path": path.name, "missing": True}
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
            return {"path": path.name, "size": st.st_size, "sha256": digest}
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return {"path": path.name, "missing": True}


def mark_path(target: Path) -> Path:
    return target.with_name(target.name + ".stamp")


def folder_mark_path(folder: Path) -> Path:
    return Path(folder) / ".stamp"


def read_stamp_text(path: Path) -> str:
    """Return a stamp file's stripped text, or ``""`` when missing or unreadable."""
    mark = Path(path)
    if not mark.is_file():
        return ""
    try:
        return mark.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return ""


def stamp_ok(target: Path, expected: str) -> bool:
    if not target.is_file() or not expected:
        return False
    return read_stamp_text(mark_path(target)) == expected


def folder_stamp_ok(folder: Path, expected: str) -> bool:
    if not expected:
        return False
    return read_stamp_text(folder_mark_path(folder)) == expected


def png_readable(path: Path) -> bool:
    """True when ``path`` opens as an image Pillow can verify.

    Existence alone is not enough: truncated or junk bytes must not count as a
    reusable cached PNG. The handle is closed before this returns.
    """
    if not path.is_file():
        return False
    try:
        from PIL import Image

        with Image.open(path) as image:
            image.verify()
        return True
    except Exception:
        return False


def atomic_write_bytes(
    path: Path,
    data: bytes,
    *,
    prefix: str | None = None,
    suffix: str = ".tmp",
    replace_fn: Callable[[Path, Path], Any] | None = None,
) -> Path:
    """Write ``data`` to ``path`` via a same-directory temp file and replace."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd: int | None = None
    tmp_path: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            prefix=prefix if prefix is not None else f".{dest.name}.",
            suffix=suffix,
            dir=str(dest.parent),
        )
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "wb") as handle:
            fd = None
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        (replace_fn or os.replace)(tmp_path, dest)
        tmp_path = None
        return dest
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def atomic_write_text(
    path: Path,
    text: str,
    *,
    encoding: str = "utf-8",
    newline: str | None = "\n",
    prefix: str | None = None,
    suffix: str = ".tmp",
    replace_fn: Callable[[Path, Path], Any] | None = None,
) -> Path:
    """Write ``text`` to ``path`` via a same-directory temp file and replace.

    ``os.replace`` is atomic on POSIX and Windows when source and destination
    share a volume. The temp handle is closed before the replace so Windows
    can rename the file.
    """
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd: int | None = None
    tmp_path: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            prefix=prefix if prefix is not None else f".{dest.name}.",
            suffix=suffix,
            dir=str(dest.parent),
        )
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding=encoding, newline=newline) as handle:
            fd = None
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        (replace_fn or os.replace)(tmp_path, dest)
        tmp_path = None
        return dest
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass


def unlink_quiet(*paths: Path) -> None:
    """Remove scratch files on a best-effort basis; missing paths are ignored."""
    for path in paths:
        try:
            Path(path).unlink(missing_ok=True)
        except OSError:
            pass


def write_mark(target: Path, digest: str) -> None:
    atomic_write_text(mark_path(target), digest + "\n")


def write_folder_stamp(folder: Path, digest: str) -> None:
    Path(folder).mkdir(parents=True, exist_ok=True)
    atomic_write_text(folder_mark_path(folder), digest + "\n")
