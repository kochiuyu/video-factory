#!/usr/bin/env python3
"""Make series_links.json (prev / next / playlist URLs) from upload results.

Input TSV: a header row, first column ``topic`` (T01) or ``id``/``lesson_id``
(full lesson id), then one column per cell (zh, hk+en, zh+en, en+zh ...)
holding the YouTube video id. Empty cells are skipped.

    python series_links.py results.tsv --module STAT-M03 \
        --lessons-dir ../lessons/STAT --playlist zh=PL... --playlist hk+en=PL... \
        -o ../lessons/STAT/series_links.json

The output is merged into an existing file (other modules are kept).
build.py and validate.py read ``series_links.json`` from the lesson folder,
or the path in ``VF_SERIES_LINKS``.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import tempfile
import threading
import time
import weakref
from pathlib import Path
from urllib.parse import parse_qs, urlparse

_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]+$")
_PLAYLIST_ID = re.compile(r"^[A-Za-z0-9_-]+$")
_YOUTUBE_HOSTS = {
    "youtu.be",
    "www.youtu.be",
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}


def video_url(video_id: str) -> str:
    return f"https://youtu.be/{video_id}"


def playlist_url(playlist_id: str) -> str:
    return f"https://www.youtube.com/playlist?list={playlist_id}"


class _LockBox:
    __slots__ = ("lock", "__weakref__")

    def __init__(self) -> None:
        self.lock = threading.Lock()


_DEST_LOCKS: weakref.WeakValueDictionary[str, _LockBox] = weakref.WeakValueDictionary()
_DEST_LOCKS_GUARD = threading.Lock()


def _dest_lock(dest: Path) -> threading.Lock:
    key = os.path.normcase(str(dest.resolve()))
    with _DEST_LOCKS_GUARD:
        box = _DEST_LOCKS.get(key)
        if box is None:
            box = _LockBox()
            _DEST_LOCKS[key] = box
        return box.lock


def _replace_with_retry(src: Path, dest: Path, attempts: int = 8) -> None:
    """``os.replace`` with retries for Windows sharing violations."""
    last: OSError | None = None
    for i in range(attempts):
        try:
            os.replace(src, dest)
            return
        except OSError as exc:
            last = exc
            time.sleep(0.05 * (i + 1))
    assert last is not None
    raise last


def atomic_write_text(path: Path, text: str) -> Path:
    """Write ``text`` via a sibling temp file and ``os.replace``.

    Parallel workers never observe a partial destination file. The temp
    file is created in the same directory so the replace stays on one
    filesystem, including Windows. Same-process writers serialize on the
    destination, and ``os.replace`` retries WinError 5 / 32.
    """
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{dest.name}.",
        suffix=".tmp",
        dir=str(dest.parent),
    )
    tmp = Path(tmp_name)
    owned = True
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            owned = False
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        with _dest_lock(dest):
            _replace_with_retry(tmp, dest)
    except Exception:
        if owned:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return dest


def is_video_id(value: str) -> bool:
    token = str(value or "").strip()
    return bool(token) and _VIDEO_ID.fullmatch(token) is not None


def is_playlist_id(value: str) -> bool:
    token = str(value or "").strip()
    return bool(token) and _PLAYLIST_ID.fullmatch(token) is not None


def youtube_url_kind(url: str) -> str | None:
    """``video``, ``playlist``, or ``None`` when the URL is malformed."""
    raw = str(url or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return None
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        return None
    host = (parsed.hostname or "").lower()
    if host not in _YOUTUBE_HOSTS:
        return None
    path = parsed.path or ""
    query = parse_qs(parsed.query)
    if host in {"youtu.be", "www.youtu.be"}:
        video_id = path.lstrip("/")
        return "video" if is_video_id(video_id) else None
    if path.rstrip("/") == "/playlist":
        playlist_id = (query.get("list") or [""])[0]
        return "playlist" if is_playlist_id(playlist_id) else None
    if path.rstrip("/") == "/watch":
        video_id = (query.get("v") or [""])[0]
        return "video" if is_video_id(video_id) else None
    parts = [part for part in path.split("/") if part]
    if len(parts) >= 2 and parts[0] in {"shorts", "embed", "live"} and is_video_id(parts[1]):
        return "video"
    return None


def _resolve(key: str, module: str, lesson_ids: list[str]) -> str:
    key = key.strip()
    if re.match(r"^T\d+$", key):
        prefix = f"{module}-T{int(key[1:]):02d}"
        for lid in lesson_ids:
            if lid == prefix or lid.startswith(prefix + "-"):
                return lid
        return prefix
    return key


def series_links_issues(
    data: dict,
    known_lesson_ids: list[str] | set[str] | None = None,
) -> list[str]:
    """Duplicate / malformed URLs and unknown lesson ids in a links mapping."""
    issues: list[str] = []
    if not isinstance(data, dict):
        return ["series_links must be a mapping of module id to link data."]
    known = {str(item).strip() for item in (known_lesson_ids or []) if str(item).strip()}
    for module, entry in data.items():
        module_id = str(module)
        if not isinstance(entry, dict):
            issues.append(f"{module_id}: module entry must be a mapping.")
            continue
        order = entry.get("order") or []
        if order and not isinstance(order, list):
            issues.append(f"{module_id}: order must be a list of lesson ids.")
            order = []
        seen_order: set[str] = set()
        for raw in order:
            lid = str(raw).strip()
            if not lid:
                issues.append(f"{module_id}: empty lesson id in order.")
                continue
            if lid in seen_order:
                issues.append(f"{module_id}: duplicate lesson id {lid} in order.")
            seen_order.add(lid)
            if known and lid not in known:
                issues.append(f"{module_id}: unknown lesson id {lid}.")
        for cell, cell_entry in entry.items():
            if cell in {"total", "order", "module_title"}:
                continue
            if not isinstance(cell_entry, dict):
                continue
            cell_order = cell_entry.get("order")
            if cell_order is not None:
                if not isinstance(cell_order, list):
                    issues.append(f"{module_id} {cell}: order must be a list of lesson ids.")
                else:
                    seen_cell_order: set[str] = set()
                    for raw in cell_order:
                        lid = str(raw).strip()
                        if not lid:
                            issues.append(f"{module_id} {cell}: empty lesson id in order.")
                            continue
                        if lid in seen_cell_order:
                            issues.append(f"{module_id} {cell}: duplicate lesson id {lid} in order.")
                        seen_cell_order.add(lid)
                        if known and lid not in known:
                            issues.append(f"{module_id} {cell}: unknown lesson id {lid}.")
            playlist = cell_entry.get("playlist_url")
            if playlist is not None:
                kind = youtube_url_kind(str(playlist))
                if kind != "playlist":
                    issues.append(f"{module_id} {cell}: malformed playlist URL {playlist!r}.")
            urls = cell_entry.get("urls") or {}
            if urls and not isinstance(urls, dict):
                issues.append(f"{module_id} {cell}: urls must be a mapping.")
                continue
            seen_urls: dict[str, str] = {}
            for lid, url in urls.items():
                lesson_id = str(lid).strip()
                href = str(url).strip() if url is not None else ""
                if known and lesson_id not in known:
                    issues.append(f"{module_id} {cell}: unknown lesson id {lesson_id}.")
                if youtube_url_kind(href) != "video":
                    issues.append(f"{module_id} {cell}: malformed video URL for {lesson_id}: {href!r}.")
                    continue
                previous = seen_urls.get(href)
                if previous and previous != lesson_id:
                    issues.append(
                        f"{module_id} {cell}: duplicate URL {href} for {previous} and {lesson_id}."
                    )
                else:
                    seen_urls[href] = lesson_id
    return issues


def build_links(tsv: Path, module: str, lesson_ids: list[str], playlists: dict[str, str]) -> dict:
    with open(tsv, encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh, delimiter="\t"))
    header, body = rows[0], [r for r in rows[1:] if r and r[0].strip()]
    order = [_resolve(r[0], module, lesson_ids) for r in body]
    entry: dict = {"total": len(lesson_ids) or len(order), "order": sorted(set(order) | set(lesson_ids))}
    for col, cell in enumerate(header[1:], start=1):
        cell = cell.strip()
        urls = {}
        for lid, row in zip(order, body):
            vid = row[col].strip() if col < len(row) else ""
            if vid:
                urls[lid] = video_url(vid)
        entry[cell] = {"urls": urls}
        if playlists.get(cell):
            entry[cell]["playlist_url"] = playlist_url(playlists[cell])
    return {module: entry}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tsv", type=Path)
    ap.add_argument("--module", required=True, help="e.g. STAT-M03")
    ap.add_argument("--lessons-dir", type=Path, help="folder with <module>-Txx-*.yaml (sets ids and total)")
    ap.add_argument("--playlist", action="append", default=[], help="cell=PLAYLIST_ID")
    ap.add_argument("-o", "--out", type=Path, required=True)
    args = ap.parse_args()
    lesson_ids = []
    if args.lessons_dir:
        lesson_ids = sorted(p.stem for p in args.lessons_dir.glob(f"{args.module}-T*.yaml"))
    playlists = dict(item.split("=", 1) for item in args.playlist)
    data = json.loads(args.out.read_text(encoding="utf-8")) if args.out.is_file() else {}
    built = build_links(args.tsv, args.module, lesson_ids, playlists)
    data.update(built)
    issues = series_links_issues(built, lesson_ids or None)
    atomic_write_text(args.out, json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    print("wrote", args.out)
    for issue in issues:
        print("warn:", issue)


if __name__ == "__main__":
    main()
