#!/usr/bin/env python3
"""Tiny content stamps so a step can skip when its inputs did not change."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def digest_obj(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def file_fingerprint(path: Path) -> dict:
    if not path.is_file():
        return {"path": path.name, "missing": True}
    st = path.stat()
    return {"path": path.name, "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def audio_content_fingerprint(path: Path) -> dict:
    """Size/mtime plus a content hash.

    PCM WAV size depends on duration, not sample values. Loudness mastering
    can rewrite a padded beat without changing size or the source mtime
    copied onto it, so clip and concat stamps also hash the bytes.
    """
    payload = file_fingerprint(path)
    if not path.is_file():
        return payload
    payload = dict(payload)
    payload["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()[:20]
    return payload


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
