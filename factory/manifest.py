#!/usr/bin/env python3
"""Deterministic, content-addressed lesson and corpus build manifests.

``python -m factory.manifest build`` hashes a lesson output directory into a
versioned JSON document. ``python -m factory.manifest diff`` compares two
manifest files or directories and can fail CI with ``--fail-on-diff``.

Hashable payloads use POSIX relative paths, sorted keys, and streaming
SHA-256 from ``factory.cache``. Host paths, mtimes, and timestamps stay out.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
MANIFEST_KIND_LESSON = "lesson"
MANIFEST_KIND_CORPUS = "corpus"

REASON_YAML = "yaml_changed"
REASON_ENGINE = "engine_changed"
REASON_SLIDE = "slide_changed"
REASON_AUDIO = "audio_changed"
REASON_CAPTION = "caption_changed"
REASON_VIDEO = "video_changed"
REASON_SIDECAR = "sidecar_changed"
REASON_PDF = "pdf_changed"
REASON_COVER = "cover_changed"
REASON_CLIP = "clip_changed"
REASON_LOUDNESS = "loudness_changed"
REASON_LESSON_ADDED = "lesson_added"
REASON_LESSON_REMOVED = "lesson_removed"
REASON_ARTIFACT_ADDED = "artifact_added"
REASON_ARTIFACT_REMOVED = "artifact_removed"

KIND_REASON: dict[str, str] = {
    "slide": REASON_SLIDE,
    "audio": REASON_AUDIO,
    "caption": REASON_CAPTION,
    "video": REASON_VIDEO,
    "sidecar": REASON_SIDECAR,
    "pdf": REASON_PDF,
    "cover": REASON_COVER,
    "clip": REASON_CLIP,
}

LESSON_MARKERS = ("slides", "audio", "cells", "clips", "srt", "pdf", "covers", "captions")
SKIP_DIR_NAMES = {
    "__pycache__",
    ".git",
    "preview",
    "_bars",
    "contact-sheets",
}
SKIP_FILE_SUFFIXES = (".stamp", ".concat.txt", ".tmp.mp4", ".tmp.mp3", ".tmp.wav")
LOUDNESS_KEYS = (
    "loudness_enabled",
    "loudness_gain_db",
    "loudness_limited",
    "loudness_skipped",
    "loudness_version",
    "target_lufs",
    "true_peak_dbtp",
)
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
AUDIO_SUFFIXES = {".wav", ".mp3"}

_FACTORY_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _FACTORY_DIR.parent


def _prepare_sys_path() -> None:
    for folder in (_FACTORY_DIR, _REPO_ROOT):
        text = str(folder)
        if text not in sys.path:
            sys.path.insert(0, text)


def _import_factory(module: str) -> Any:
    """Import ``cache`` / ``slides.stamps`` from package or factory-on-path layouts."""
    _prepare_sys_path()
    try:
        return importlib.import_module(f"factory.{module}")
    except ImportError:
        return importlib.import_module(module)


_CACHED_FILE_FINGERPRINT: Callable[[Path], Any] | None = None


def _file_fingerprint(path: Path) -> dict[str, Any]:
    global _CACHED_FILE_FINGERPRINT
    if _CACHED_FILE_FINGERPRINT is None:
        _CACHED_FILE_FINGERPRINT = _import_factory("cache").file_fingerprint
    return dict(_CACHED_FILE_FINGERPRINT(path))


def posix_relpath(path: Path, root: Path) -> str:
    """Return ``path`` relative to ``root`` with POSIX separators."""
    relative = Path(path).resolve().relative_to(Path(root).resolve())
    return relative.as_posix()


def canonical_dumps(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n"


def content_digest(payload: Mapping[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _read_layout_version() -> str:
    stamps = _FACTORY_DIR / "slides" / "stamps.py"
    if stamps.is_file():
        for line in stamps.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("LAYOUT_VERSION"):
                _, _, value = stripped.partition("=")
                return value.strip().strip("\"'")
    try:
        stamps_mod = _import_factory("slides.stamps")
        return str(stamps_mod.LAYOUT_VERSION)
    except Exception:
        return ""


def _drawing_digest() -> str:
    try:
        cache_mod = _import_factory("anim.cache")
        digest = cache_mod.drawing_digest()
        if digest:
            return str(digest)
    except Exception:
        pass
    hasher = hashlib.sha256()
    anim_dir = _FACTORY_DIR / "anim"
    if anim_dir.is_dir():
        for path in sorted(anim_dir.glob("*.py"), key=lambda item: item.name):
            hasher.update(path.name.encode("utf-8"))
            hasher.update(b"\0")
            hasher.update(path.read_bytes().replace(b"\r\n", b"\n"))
            hasher.update(b"\0")
    return hasher.hexdigest()[:20]


def engine_record() -> dict[str, str]:
    payload = {
        "drawing_digest": _drawing_digest(),
        "layout_version": _read_layout_version(),
    }
    record = dict(payload)
    record["digest"] = content_digest(payload)
    return record


def _skip_file(path: Path) -> bool:
    name = path.name
    if name.startswith("."):
        return True
    lowered = name.lower()
    return any(lowered.endswith(suffix) for suffix in SKIP_FILE_SUFFIXES)


def classify_artifact(rel_posix: str) -> str | None:
    """Map a lesson-relative POSIX path to an artifact kind, or None to skip."""
    rel = rel_posix.replace("\\", "/").lstrip("./")
    parts = rel.split("/")
    if any(part in SKIP_DIR_NAMES for part in parts[:-1]):
        return None
    name = parts[-1]
    suffix = Path(name).suffix.lower()
    if name.endswith(".words.json"):
        return "sidecar"
    if parts[0] == "slides" and suffix == ".png":
        return "slide"
    if parts[0] == "audio" and suffix in AUDIO_SUFFIXES:
        return "audio"
    if parts[0] == "clips" and suffix == ".mp4":
        return "clip"
    if parts[0] == "cells" and suffix == ".mp4":
        return "video"
    if suffix == ".srt" or (parts[0] == "srt" and suffix == ".srt"):
        return "caption"
    if parts[0] == "captions" and suffix == ".png":
        return "caption"
    if suffix == ".pdf" or parts[0] == "pdf":
        return "pdf" if suffix == ".pdf" else None
    if parts[0] == "covers" and suffix in IMAGE_SUFFIXES:
        return "cover"
    return None


def _iter_files(root: Path) -> Iterable[Path]:
    import os

    if not root.is_dir():
        return
    entries: list[tuple[str, Path]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIR_NAMES]
        base = Path(dirpath)
        for name in filenames:
            path = base / name
            if _skip_file(path):
                continue
            entries.append((path.as_posix().replace("\\", "/"), path))
    entries.sort(key=lambda item: item[0])
    for _key, path in entries:
        yield path


def _artifact_record(path: Path, root: Path, kind: str, *, rel: str | None = None) -> dict[str, Any]:
    fingerprint = _file_fingerprint(path)
    record: dict[str, Any] = {
        "kind": kind,
        "path": rel if rel is not None else posix_relpath(path, root),
        "sha256": fingerprint.get("sha256"),
        "size": fingerprint.get("size"),
    }
    if fingerprint.get("missing"):
        record["missing"] = True
        record.pop("sha256", None)
        record.pop("size", None)
    return record


def _collect_artifacts_and_loudness(
    lesson_dir: Path,
    *,
    include_loudness: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    import os

    root = lesson_dir.resolve()
    artifacts: list[dict[str, Any]] = []
    loudness: dict[str, Any] = {}
    if not root.is_dir():
        return artifacts, loudness
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIR_NAMES]
        base = Path(dirpath)
        for name in filenames:
            path = base / name
            if _skip_file(path):
                continue
            rel = path.relative_to(root).as_posix()
            kind = classify_artifact(rel)
            if kind is not None:
                artifacts.append(_artifact_record(path, root, kind, rel=rel))
            elif include_loudness and name.endswith(".wav.src") and rel.startswith("audio/padded/"):
                stats = _loudness_from_mark(path)
                if stats:
                    loudness[rel] = stats
    artifacts.sort(key=lambda item: (item["path"], item["kind"]))
    return artifacts, dict(sorted(loudness.items()))


def collect_artifacts(lesson_dir: Path) -> list[dict[str, Any]]:
    artifacts, _loudness = _collect_artifacts_and_loudness(Path(lesson_dir), include_loudness=False)
    return artifacts


def _loudness_from_mark(path: Path) -> dict[str, Any] | None:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(saved, dict):
        return None
    stats = {key: saved[key] for key in LOUDNESS_KEYS if key in saved}
    return stats or None


def collect_loudness(lesson_dir: Path) -> dict[str, Any]:
    """Optional loudness stats from padded-WAV ``.src`` marks, keyed by POSIX path."""
    root = Path(lesson_dir).resolve()
    padded = root / "audio" / "padded"
    found: dict[str, Any] = {}
    if not padded.is_dir():
        return found
    for path in _iter_files(padded):
        if not path.name.endswith(".wav.src"):
            continue
        stats = _loudness_from_mark(path)
        if not stats:
            continue
        found[path.relative_to(root).as_posix()] = stats
    return dict(sorted(found.items()))


def _yaml_record(yaml_path: Path | None) -> dict[str, Any]:
    if yaml_path is None:
        return {"missing": True}
    fingerprint = _file_fingerprint(yaml_path)
    record: dict[str, Any] = {"path": yaml_path.name}
    if fingerprint.get("missing") or not yaml_path.is_file():
        record["missing"] = True
        return record
    record["sha256"] = fingerprint["sha256"]
    record["size"] = fingerprint["size"]
    return record


def find_lesson_yaml(
    lesson_dir: Path,
    *,
    yaml_path: Path | None = None,
    lessons_root: Path | None = None,
    lesson_id: str | None = None,
) -> Path | None:
    if yaml_path is not None:
        return Path(yaml_path)
    lid = lesson_id or lesson_dir.name
    for direct in (lesson_dir / f"{lid}.yaml", lesson_dir / "lesson.yaml"):
        if direct.is_file():
            return direct
    if lessons_root is not None:
        root = Path(lessons_root)
        direct_root = root / f"{lid}.yaml"
        if direct_root.is_file():
            return direct_root
        for candidate in sorted(root.glob(f"*/{lid}.yaml")):
            if candidate.is_file():
                return candidate
    repo_lessons = _REPO_ROOT / "lessons"
    if repo_lessons.is_dir():
        for candidate in sorted(repo_lessons.glob(f"*/{lid}.yaml")):
            if candidate.is_file():
                return candidate
    return None


def looks_like_lesson_dir(path: Path) -> bool:
    if not path.is_dir():
        return False
    return any((path / marker).exists() for marker in LESSON_MARKERS)


def looks_like_manifest_file(path: Path) -> bool:
    if not path.is_file() or path.suffix.lower() != ".json":
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return False
    return isinstance(payload, dict) and payload.get("kind") in {
        MANIFEST_KIND_LESSON,
        MANIFEST_KIND_CORPUS,
    }


def _hashable_lesson_payload(manifest: Mapping[str, Any]) -> dict[str, Any]:
    payload = {
        "artifacts": list(manifest.get("artifacts") or []),
        "engine": dict(manifest.get("engine") or {}),
        "kind": MANIFEST_KIND_LESSON,
        "lesson_id": manifest.get("lesson_id"),
        "loudness": dict(manifest.get("loudness") or {}),
        "schema_version": manifest.get("schema_version", SCHEMA_VERSION),
        "yaml": dict(manifest.get("yaml") or {}),
    }
    return payload


def build_lesson_manifest(
    lesson_dir: Path,
    *,
    yaml_path: Path | None = None,
    lessons_root: Path | None = None,
    lesson_id: str | None = None,
    engine: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build a deterministic lesson manifest from a build directory."""
    lesson_dir = Path(lesson_dir)
    if not lesson_dir.is_dir():
        raise FileNotFoundError(f"lesson build directory not found: {lesson_dir}")
    lid = lesson_id or lesson_dir.name
    resolved_yaml = find_lesson_yaml(
        lesson_dir,
        yaml_path=yaml_path,
        lessons_root=lessons_root,
        lesson_id=lid,
    )
    if yaml_path is not None and not Path(yaml_path).is_file():
        raise FileNotFoundError(f"lesson YAML not found: {yaml_path}")
    artifacts, loudness = _collect_artifacts_and_loudness(lesson_dir, include_loudness=True)
    manifest: dict[str, Any] = {
        "artifacts": artifacts,
        "engine": dict(engine) if engine is not None else engine_record(),
        "kind": MANIFEST_KIND_LESSON,
        "lesson_id": lid,
        "loudness": loudness,
        "schema_version": SCHEMA_VERSION,
        "yaml": _yaml_record(resolved_yaml),
    }
    manifest["content_digest"] = content_digest(_hashable_lesson_payload(manifest))
    return manifest


def _lesson_child_dirs(root: Path) -> list[Path]:
    children: list[Path] = []
    for child in sorted(root.iterdir(), key=lambda item: item.name):
        if child.is_dir() and child.name not in SKIP_DIR_NAMES and looks_like_lesson_dir(child):
            children.append(child)
    return children


def corpus_lesson_dirs(root: Path) -> list[Path]:
    root = Path(root)
    nested = root / "lessons"
    if nested.is_dir():
        found = _lesson_child_dirs(nested)
        if found:
            return found
    if looks_like_lesson_dir(root):
        return [root]
    return _lesson_child_dirs(root)


def _build_corpus_from_dirs(
    lesson_dirs: Iterable[Path],
    *,
    lessons_root: Path | None = None,
    engine: Mapping[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    manifests: dict[str, dict[str, Any]] = {}
    shared_engine = dict(engine) if engine is not None else engine_record()
    for lesson_dir in lesson_dirs:
        manifest = build_lesson_manifest(
            lesson_dir,
            lessons_root=lessons_root,
            lesson_id=lesson_dir.name,
            engine=shared_engine,
        )
        manifests[str(manifest["lesson_id"])] = manifest
    return dict(sorted(manifests.items()))


def build_corpus_manifests(
    root: Path,
    *,
    lessons_root: Path | None = None,
    engine: Mapping[str, str] | None = None,
) -> dict[str, dict[str, Any]]:
    return _build_corpus_from_dirs(
        corpus_lesson_dirs(root),
        lessons_root=lessons_root,
        engine=engine,
    )


def corpus_document(lessons: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    ordered = {key: dict(lessons[key]) for key in sorted(lessons)}
    payload = {
        "kind": MANIFEST_KIND_CORPUS,
        "lessons": ordered,
        "schema_version": SCHEMA_VERSION,
    }
    document = dict(payload)
    document["content_digest"] = content_digest(payload)
    return document


def write_json(path: Path, payload: Mapping[str, Any]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical_dumps(payload), encoding="utf-8")
    return path


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def _manifest_map_from_document(payload: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    kind = payload.get("kind")
    if kind == MANIFEST_KIND_CORPUS:
        lessons = payload.get("lessons") or {}
        if not isinstance(lessons, dict):
            raise ValueError("corpus manifest lessons must be an object")
        return {str(key): dict(value) for key, value in lessons.items()}
    if kind == MANIFEST_KIND_LESSON or "artifacts" in payload:
        lesson_id = str(payload.get("lesson_id") or "lesson")
        return {lesson_id: dict(payload)}
    raise ValueError("JSON is not a lesson or corpus manifest")


def load_manifest_source(
    path: Path,
    *,
    yaml_path: Path | None = None,
    lessons_root: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Load lesson manifests from a JSON file, manifest dir, or build tree."""
    path = Path(path)
    if path.is_file():
        return _manifest_map_from_document(load_json(path))
    if not path.is_dir():
        raise FileNotFoundError(f"manifest source not found: {path}")

    loaded_docs: list[dict[str, Any]] = []
    for child in sorted(path.iterdir()):
        if not child.is_file() or child.suffix.lower() != ".json":
            continue
        try:
            payload = json.loads(child.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(payload, dict) and payload.get("kind") in {
            MANIFEST_KIND_LESSON,
            MANIFEST_KIND_CORPUS,
        }:
            loaded_docs.append(payload)
    lesson_dirs = corpus_lesson_dirs(path)
    if loaded_docs and not lesson_dirs:
        loaded: dict[str, dict[str, Any]] = {}
        for doc in loaded_docs:
            loaded.update(_manifest_map_from_document(doc))
        return dict(sorted(loaded.items()))
    if looks_like_lesson_dir(path) and not lesson_dirs[1:]:
        manifest = build_lesson_manifest(
            path,
            yaml_path=yaml_path,
            lessons_root=lessons_root,
        )
        return {str(manifest["lesson_id"]): manifest}
    if lesson_dirs:
        return _build_corpus_from_dirs(lesson_dirs, lessons_root=lessons_root)
    if loaded_docs:
        fallback: dict[str, dict[str, Any]] = {}
        for doc in loaded_docs:
            fallback.update(_manifest_map_from_document(doc))
        return dict(sorted(fallback.items()))
    raise ValueError(f"{path} is not a manifest file, manifest directory, or lesson build tree")


def _index_artifacts(manifest: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    indexed: dict[str, dict[str, Any]] = {}
    for item in manifest.get("artifacts") or []:
        if isinstance(item, dict) and item.get("path"):
            indexed[str(item["path"])] = dict(item)
    return indexed


def _artifact_changed(before: Mapping[str, Any], after: Mapping[str, Any]) -> bool:
    keys = ("kind", "sha256", "size", "missing")
    return any(before.get(key) != after.get(key) for key in keys)


def _reason_for_kind(kind: str | None) -> str:
    if not kind:
        return REASON_ARTIFACT_ADDED
    return KIND_REASON.get(kind, f"{kind}_changed")


def diff_lesson_manifests(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
) -> dict[str, Any]:
    reasons: list[str] = []
    changes: list[dict[str, Any]] = []
    artifacts_added: list[str] = []
    artifacts_removed: list[str] = []
    artifacts_changed: list[str] = []
    artifacts_unchanged: list[str] = []

    if dict(before.get("yaml") or {}) != dict(after.get("yaml") or {}):
        reasons.append(REASON_YAML)
        changes.append(
            {
                "after": after.get("yaml"),
                "before": before.get("yaml"),
                "path": "yaml",
                "reason": REASON_YAML,
            }
        )
    if dict(before.get("engine") or {}) != dict(after.get("engine") or {}):
        reasons.append(REASON_ENGINE)
        changes.append(
            {
                "after": after.get("engine"),
                "before": before.get("engine"),
                "path": "engine",
                "reason": REASON_ENGINE,
            }
        )
    if dict(before.get("loudness") or {}) != dict(after.get("loudness") or {}):
        reasons.append(REASON_LOUDNESS)
        reasons.append(REASON_AUDIO)
        changes.append(
            {
                "after": after.get("loudness"),
                "before": before.get("loudness"),
                "path": "loudness",
                "reason": REASON_LOUDNESS,
            }
        )

    left = _index_artifacts(before)
    right = _index_artifacts(after)
    for path in sorted(set(left) | set(right)):
        if path not in left:
            artifacts_added.append(path)
            kind = str(right[path].get("kind") or "")
            reason = _reason_for_kind(kind)
            reasons.append(reason)
            reasons.append(REASON_ARTIFACT_ADDED)
            changes.append(
                {
                    "after": right[path],
                    "kind": kind,
                    "path": path,
                    "reason": reason,
                    "status": "added",
                }
            )
            continue
        if path not in right:
            artifacts_removed.append(path)
            kind = str(left[path].get("kind") or "")
            reason = _reason_for_kind(kind)
            reasons.append(reason)
            reasons.append(REASON_ARTIFACT_REMOVED)
            changes.append(
                {
                    "before": left[path],
                    "kind": kind,
                    "path": path,
                    "reason": reason,
                    "status": "removed",
                }
            )
            continue
        if _artifact_changed(left[path], right[path]):
            artifacts_changed.append(path)
            kind = str(right[path].get("kind") or left[path].get("kind") or "")
            reason = _reason_for_kind(kind)
            reasons.append(reason)
            changes.append(
                {
                    "after": right[path],
                    "before": left[path],
                    "kind": kind,
                    "path": path,
                    "reason": reason,
                    "status": "changed",
                }
            )
            continue
        artifacts_unchanged.append(path)

    unique_reasons = sorted(set(reasons))
    identical = not unique_reasons and before.get("content_digest") == after.get("content_digest")
    if before.get("lesson_id") != after.get("lesson_id"):
        identical = False
    return {
        "artifacts": {
            "added": artifacts_added,
            "changed": artifacts_changed,
            "removed": artifacts_removed,
            "unchanged": artifacts_unchanged,
        },
        "changes": changes,
        "identical": identical,
        "lesson_id": after.get("lesson_id") or before.get("lesson_id"),
        "reasons": unique_reasons,
    }


def diff_manifest_maps(
    before: Mapping[str, Mapping[str, Any]],
    after: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    left_ids = set(before)
    right_ids = set(after)
    added = sorted(right_ids - left_ids)
    removed = sorted(left_ids - right_ids)
    shared = sorted(left_ids & right_ids)
    unchanged: list[str] = []
    changed: list[str] = []
    lesson_diffs: dict[str, Any] = {}
    reasons: list[str] = []
    artifacts: dict[str, list[str]] = {
        "added": [],
        "changed": [],
        "removed": [],
        "unchanged": [],
    }

    for lesson_id in added:
        reasons.append(REASON_LESSON_ADDED)
        lesson_diffs[lesson_id] = {
            "identical": False,
            "lesson_id": lesson_id,
            "reasons": [REASON_LESSON_ADDED],
            "status": "added",
        }
    for lesson_id in removed:
        reasons.append(REASON_LESSON_REMOVED)
        lesson_diffs[lesson_id] = {
            "identical": False,
            "lesson_id": lesson_id,
            "reasons": [REASON_LESSON_REMOVED],
            "status": "removed",
        }
    for lesson_id in shared:
        lesson_diff = diff_lesson_manifests(before[lesson_id], after[lesson_id])
        lesson_diff["status"] = "unchanged" if lesson_diff["identical"] else "changed"
        lesson_diffs[lesson_id] = lesson_diff
        if lesson_diff["identical"]:
            unchanged.append(lesson_id)
        else:
            changed.append(lesson_id)
            reasons.extend(lesson_diff["reasons"])
        for bucket in artifacts:
            for path in lesson_diff["artifacts"][bucket]:
                artifacts[bucket].append(f"{lesson_id}/{path}")

    unique_reasons = sorted(set(reasons))
    identical = not added and not removed and not changed
    return {
        "artifacts": {key: sorted(value) for key, value in artifacts.items()},
        "identical": identical,
        "lesson_diffs": {key: lesson_diffs[key] for key in sorted(lesson_diffs)},
        "lessons": {
            "added": added,
            "changed": changed,
            "removed": removed,
            "unchanged": unchanged,
        },
        "reasons": unique_reasons,
        "schema_version": SCHEMA_VERSION,
    }


def format_diff_summary(diff: Mapping[str, Any]) -> str:
    lessons = diff.get("lessons") or {}
    lines = [
        "identical" if diff.get("identical") else "differs",
        (
            "lessons: "
            f"added={len(lessons.get('added') or [])} "
            f"removed={len(lessons.get('removed') or [])} "
            f"changed={len(lessons.get('changed') or [])} "
            f"unchanged={len(lessons.get('unchanged') or [])}"
        ),
    ]
    artifacts = diff.get("artifacts") or {}
    lines.append(
        "artifacts: "
        f"added={len(artifacts.get('added') or [])} "
        f"removed={len(artifacts.get('removed') or [])} "
        f"changed={len(artifacts.get('changed') or [])} "
        f"unchanged={len(artifacts.get('unchanged') or [])}"
    )
    reasons = list(diff.get("reasons") or [])
    lines.append("reasons: " + (", ".join(reasons) if reasons else "(none)"))
    for lesson_id in lessons.get("added") or []:
        lines.append(f"  + {lesson_id} ({REASON_LESSON_ADDED})")
    for lesson_id in lessons.get("removed") or []:
        lines.append(f"  - {lesson_id} ({REASON_LESSON_REMOVED})")
    for lesson_id in lessons.get("changed") or []:
        lesson_diff = (diff.get("lesson_diffs") or {}).get(lesson_id) or {}
        lesson_reasons = ", ".join(lesson_diff.get("reasons") or [])
        lines.append(f"  ~ {lesson_id} ({lesson_reasons})")
        for change in lesson_diff.get("changes") or []:
            status = change.get("status") or "changed"
            mark = {"added": "+", "removed": "-", "changed": "~"}.get(status, "~")
            lines.append(f"      {mark} {change.get('path')} ({change.get('reason')})")
    for lesson_id in lessons.get("unchanged") or []:
        lines.append(f"  = {lesson_id}")
    return "\n".join(lines) + "\n"


def _cmd_build(args: argparse.Namespace) -> int:
    source = Path(args.path)
    engine = engine_record()
    if source.is_file():
        raise SystemExit("build expects a lesson or corpus directory, not a file")
    lesson_dirs = corpus_lesson_dirs(source)
    single_lesson = looks_like_lesson_dir(source) and (
        not lesson_dirs or lesson_dirs == [source]
    )
    if single_lesson:
        manifest = build_lesson_manifest(
            source,
            yaml_path=Path(args.yaml) if args.yaml else None,
            lessons_root=Path(args.lessons_root) if args.lessons_root else None,
            lesson_id=args.lesson_id,
            engine=engine,
        )
        if args.out:
            write_json(Path(args.out), manifest)
            print(f"wrote {Path(args.out).as_posix()}")
        elif args.out_dir:
            dest = Path(args.out_dir) / f"{manifest['lesson_id']}.json"
            write_json(dest, manifest)
            print(f"wrote {dest.as_posix()}")
        else:
            sys.stdout.write(canonical_dumps(manifest))
        return 0

    manifests = _build_corpus_from_dirs(
        lesson_dirs,
        lessons_root=Path(args.lessons_root) if args.lessons_root else None,
        engine=engine,
    )
    if not manifests:
        raise SystemExit(f"no lesson build directories found under {source}")
    if args.out_dir:
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for lesson_id, manifest in manifests.items():
            write_json(out_dir / f"{lesson_id}.json", manifest)
        print(f"wrote {len(manifests)} manifest(s) to {out_dir.as_posix()}")
        return 0
    document = corpus_document(manifests)
    if args.out:
        write_json(Path(args.out), document)
        print(f"wrote {Path(args.out).as_posix()}")
    else:
        sys.stdout.write(canonical_dumps(document))
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    left = load_manifest_source(
        Path(args.left),
        yaml_path=Path(args.yaml_left) if args.yaml_left else None,
        lessons_root=Path(args.lessons_root) if args.lessons_root else None,
    )
    right = load_manifest_source(
        Path(args.right),
        yaml_path=Path(args.yaml_right) if args.yaml_right else None,
        lessons_root=Path(args.lessons_root) if args.lessons_root else None,
    )
    diff = diff_manifest_maps(left, right)
    if args.json:
        sys.stdout.write(canonical_dumps(diff))
    else:
        sys.stdout.write(format_diff_summary(diff))
    if args.fail_on_diff and not diff["identical"]:
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m factory.manifest",
        description="Build and diff deterministic content-addressed lesson manifests.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="Write a lesson or corpus manifest")
    build.add_argument("path", type=Path, help="Lesson build directory or corpus root")
    build.add_argument("--yaml", type=Path, default=None, help="Lesson YAML to fingerprint")
    build.add_argument("--lesson-id", default=None, help="Override the lesson id")
    build.add_argument(
        "--lessons-root",
        type=Path,
        default=None,
        help="Root used to find <AREA>/<id>.yaml when --yaml is omitted",
    )
    build.add_argument("-o", "--out", type=Path, default=None, help="Write one JSON file")
    build.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Write one <lesson_id>.json per lesson",
    )
    build.set_defaults(func=_cmd_build)

    diff = sub.add_parser("diff", help="Diff two manifests, directories, or build trees")
    diff.add_argument("left", type=Path)
    diff.add_argument("right", type=Path)
    diff.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    diff.add_argument(
        "--fail-on-diff",
        action="store_true",
        help="Exit 1 when the two sides are not identical",
    )
    diff.add_argument("--lessons-root", type=Path, default=None)
    diff.add_argument("--yaml-left", type=Path, default=None)
    diff.add_argument("--yaml-right", type=Path, default=None)
    diff.set_defaults(func=_cmd_diff)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        return int(args.func(args))
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
