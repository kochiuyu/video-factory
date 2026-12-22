#!/usr/bin/env python3
"""Tiny content stamps so a step can skip when its inputs did not change."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

# Streaming chunk size keeps fingerprinting memory-safe for large clips and WAVs.
_HASH_CHUNK = 64 * 1024


def digest_obj(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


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


def stamp_ok(target: Path, expected: str) -> bool:
    if not target.is_file() or not expected:
        return False
    mark = mark_path(target)
    return mark.is_file() and mark.read_text(encoding="utf-8").strip() == expected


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


def write_mark(target: Path, digest: str) -> None:
    mark_path(target).write_text(digest + "\n", encoding="utf-8")
