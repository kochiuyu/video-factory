#!/usr/bin/env python3
"""Tiny content stamps so a step can skip when its inputs did not change."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

# Streaming chunk size keeps fingerprinting memory-safe for large clips and WAVs.
_HASH_CHUNK = 64 * 1024


def digest_obj(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def sha256_obj(obj: Any) -> str:
    """Full SHA-256 hex digest of a JSON-serializable payload."""
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    """SHA-256 hex digest of ``path``, read in 64 KiB chunks.

    The handle is closed before this returns.
    """
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_HASH_CHUNK)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def file_fingerprint(path: Path) -> dict:
    """Content-addressed identity: file name, size, and SHA-256 of the bytes.

    Copying a build directory, unzipping an artifact, or restoring a CI cache
    changes ``mtime_ns`` without changing content, so mtime is not part of the
    fingerprint. A same-size rewrite still misses because the digest changes.
    """
    if not path.is_file():
        return {"path": path.name, "missing": True}
    st = path.stat()
    return {"path": path.name, "size": st.st_size, "sha256": file_sha256(path)}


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


def atomic_write_text(path: Path, text: str) -> None:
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
            prefix=f".{dest.name}.",
            suffix=".tmp",
            dir=str(dest.parent),
        )
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            fd = None
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, dest)
        tmp_path = None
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


def write_mark(target: Path, digest: str) -> None:
    atomic_write_text(mark_path(target), digest + "\n")


def write_folder_stamp(folder: Path, digest: str) -> None:
    Path(folder).mkdir(parents=True, exist_ok=True)
    atomic_write_text(folder_mark_path(folder), digest + "\n")
