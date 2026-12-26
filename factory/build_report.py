"""Structured results for one CLI build or preflight invocation."""
from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

SCHEMA_VERSION = 2
LEGACY_SCHEMA_VERSION = 1
BEAT_STATUSES = frozenset({"ok", "failed", "skipped"})
_OK_ITEM_STATUSES = frozenset({"complete", "passed", "ok"})
_COVER_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_QUIZ_SUFFIXES = frozenset({".csv", ".html", ".json"})
_SKIP_DIR_NAMES = frozenset({"__pycache__", ".git"})
_SKIP_FILE_SUFFIXES = (".stamp", ".concat.txt", ".tmp.mp4", ".tmp.mp3", ".tmp.wav")


def normalize_posix_path(value: str | Path) -> str:
    """Return ``value`` with POSIX separators and no leading ``./``."""
    text = str(value).replace("\\", "/")
    while "//" in text:
        text = text.replace("//", "/")
    if text.startswith("./"):
        text = text[2:]
    return text


def _skip_sidecar_file(path: Path) -> bool:
    name = path.name
    if name.startswith("."):
        return True
    lowered = name.lower()
    return any(lowered.endswith(suffix) for suffix in _SKIP_FILE_SUFFIXES)


def classify_sidecar(rel_posix: str) -> str | None:
    """Map a lesson-relative POSIX path to a sidecar kind, or None to skip."""
    rel = normalize_posix_path(rel_posix).lstrip("/")
    parts = [part for part in rel.split("/") if part and part != "."]
    if not parts:
        return None
    if any(part in _SKIP_DIR_NAMES for part in parts[:-1]):
        return None
    name = parts[-1]
    lowered = name.lower()
    suffix = Path(name).suffix.lower()
    if lowered.endswith(".words.json"):
        return "words"
    if suffix == ".srt":
        return "srt"
    if suffix == ".pdf":
        return "pdf"
    if "quiz" in parts[:-1] and suffix in _QUIZ_SUFFIXES:
        return "quiz"
    if "covers" in parts[:-1] and suffix in _COVER_SUFFIXES:
        return "cover"
    if lowered == "manifest.json" or lowered.endswith(".manifest.json"):
        return "manifest"
    if suffix == ".mp4" and "anim" in parts[:-1]:
        return "silent_movie"
    return None


def discover_lesson_sidecars(lesson_out_dir: Path) -> list[dict[str, str]]:
    """Discover sidecar artifacts under a lesson output directory.

    Paths are lesson-relative POSIX strings. Missing directories yield [].
    """
    import os

    root = Path(lesson_out_dir)
    if not root.is_dir():
        return []
    found: list[dict[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIR_NAMES]
        base = Path(dirpath)
        for name in filenames:
            path = base / name
            if _skip_sidecar_file(path):
                continue
            try:
                relative = path.relative_to(root)
            except ValueError:
                continue
            rel_posix = normalize_posix_path(relative.as_posix())
            kind = classify_sidecar(rel_posix)
            if kind is None:
                continue
            found.append({"kind": kind, "path": rel_posix})
    found.sort(key=lambda item: (item["path"], item["kind"]))
    return found


def _as_report_dict(report: Mapping[str, Any] | BuildReport) -> dict[str, Any]:
    if isinstance(report, BuildReport):
        return report.data
    if not isinstance(report, Mapping):
        raise TypeError("report must be a mapping or BuildReport")
    return dict(report)


def _ensure_item_slots(item: dict[str, Any]) -> dict[str, Any]:
    item.setdefault("warnings", [])
    item.setdefault("phases", [])
    item.setdefault("cuts", {})
    item.setdefault("artifacts", [])
    item.setdefault("sidecars", [])
    item.setdefault("beats", {})
    item.setdefault("diagnostics", {})
    return item


def _normalize_report(data: Mapping[str, Any]) -> dict[str, Any]:
    report = deepcopy(dict(data))
    version = report.get("schema_version", LEGACY_SCHEMA_VERSION)
    try:
        report["schema_version"] = int(version)
    except (TypeError, ValueError):
        report["schema_version"] = LEGACY_SCHEMA_VERSION
    items = report.get("items")
    if not isinstance(items, list):
        items = []
    normalized_items: list[dict[str, Any]] = []
    for raw in items:
        if isinstance(raw, dict):
            normalized_items.append(_ensure_item_slots(dict(raw)))
    report["items"] = normalized_items
    report.setdefault("failed_sources", [])
    return report


def load_report(path: str | Path) -> dict[str, Any]:
    """Load a build report JSON file. Legacy v1 reports load cleanly."""
    report_path = Path(path)
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Build report must be a JSON object: {report_path}")
    return _normalize_report(payload)


def _beat_rows(item: Mapping[str, Any]) -> list[dict[str, Any]]:
    beats = item.get("beats") or {}
    if isinstance(beats, Mapping):
        rows = list(beats.values())
    elif isinstance(beats, list):
        rows = beats
    else:
        rows = []
    return [row for row in rows if isinstance(row, dict)]


def _item_failed_or_incomplete(item: Mapping[str, Any]) -> bool:
    if item.get("error"):
        return True
    status = item.get("status")
    if status not in _OK_ITEM_STATUSES:
        return True
    cuts = item.get("cuts") or {}
    if isinstance(cuts, Mapping):
        for cut in cuts.values():
            if isinstance(cut, Mapping) and cut.get("status") == "failed":
                return True
    for beat in _beat_rows(item):
        if beat.get("status") == "failed":
            return True
    return False


def failed_lesson_paths(report: Mapping[str, Any] | BuildReport) -> list[str]:
    """Return failed or incomplete lesson sources, deduplicated in report order."""
    data = _as_report_dict(report)
    raw_items = data.get("items")
    items = raw_items if isinstance(raw_items, list) else []
    failed: list[str] = []
    seen: set[str] = set()
    succeeded: set[str] = set()
    for item in items:
        if not isinstance(item, Mapping):
            continue
        source = item.get("source")
        if not isinstance(source, str) or not source:
            continue
        if _item_failed_or_incomplete(item):
            if source not in seen:
                seen.add(source)
                failed.append(source)
        else:
            succeeded.add(source)
    raw_failed = data.get("failed_sources")
    for source in raw_failed if isinstance(raw_failed, list) else ():
        if not isinstance(source, str) or not source or source in seen or source in succeeded:
            continue
        seen.add(source)
        failed.append(source)
    return failed


def _item_key(item: Mapping[str, Any]) -> tuple[Any, Any]:
    return (item.get("parent"), item.get("source"))


def merge_resumed_report(
    prior: Mapping[str, Any] | BuildReport,
    rerun: Mapping[str, Any] | BuildReport,
) -> dict[str, Any]:
    """Replace retried lesson entries from ``rerun`` and keep untouched prior items."""
    prior_raw = _as_report_dict(prior)
    rerun_raw = _as_report_dict(rerun)
    prior_items = [item for item in (prior_raw.get("items") or []) if isinstance(item, dict)]
    rerun_items = [item for item in (rerun_raw.get("items") or []) if isinstance(item, dict)]
    replacements = {_item_key(item): item for item in rerun_items}
    merged_items: list[dict[str, Any]] = []
    seen: set[tuple[Any, Any]] = set()
    for item in prior_items:
        key = _item_key(item)
        src_item = replacements[key] if key in replacements else item
        merged_items.append(_ensure_item_slots(deepcopy(src_item)))
        seen.add(key)
    for item in rerun_items:
        key = _item_key(item)
        if key not in seen:
            merged_items.append(_ensure_item_slots(deepcopy(item)))
            seen.add(key)
    merged: dict[str, Any] = {
        k: deepcopy(v) for k, v in prior_raw.items() if k != "items"
    }
    merged["schema_version"] = SCHEMA_VERSION
    merged["items"] = merged_items
    failed = failed_lesson_paths(merged)
    merged["failed_sources"] = failed
    merged["status"] = "failed" if failed else "complete"
    if rerun_raw.get("run_id"):
        merged["resume_run_id"] = rerun_raw["run_id"]
    return merged


class BuildReport:
    def __init__(self, root: Path, mode: str, settings: dict) -> None:
        self.root = root.resolve()
        self.started = perf_counter()
        self.run_id = uuid4().hex
        self.items: list[dict[str, Any]] = []
        self.active: list[dict[str, Any]] = []
        self.data: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "run_id": self.run_id,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "mode": mode,
            "settings": settings,
            "items": self.items,
        }

    @property
    def item(self) -> dict[str, Any]:
        return self.active[-1]

    def run(self, source: Path, runner: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        row: dict[str, Any] = {
            "source": source.name,
            "source_sha256": None,
            "parent": self.item["source"] if self.active else None,
            "warnings": [],
            "phases": [],
            "cuts": {},
            "artifacts": [],
            "sidecars": [],
            "beats": {},
            "diagnostics": {},
        }
        self.items.append(row)
        self.active.append(row)
        started = perf_counter()
        try:
            if source.is_file():
                row["source_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
            result = runner(source, *args, report=self, **kwargs)
            row["status"] = "passed" if self.data["mode"] == "preflight" else "complete"
            return result
        except Exception as exc:
            row["status"] = "failed"
            row["error"] = str(exc)
            for cut in row["cuts"].values():
                if cut["status"] in {"pending", "checked", "preview"}:
                    cut["status"] = "failed"
            raise
        finally:
            row["elapsed_s"] = round(perf_counter() - started, 3)
            self.active.pop()

    def cuts(self, cuts: dict) -> None:
        state = {"preflight": "checked", "video": "pending"}.get(self.data["mode"], "preview")
        for name, (voice, captions, slides) in cuts.items():
            self.item["cuts"][name] = {
                "voice": voice, "captions": captions, "slides": slides, "status": state,
            }

    def phase(self, name: str, seconds: float) -> None:
        self.item["phases"].append({"phase": name, "elapsed_s": round(seconds, 3)})

    def warn(self, message: str) -> None:
        self.item["warnings"].append(message)

    def artifact(self, path: Path, kind: str) -> str:
        if not path.is_file():
            raise FileNotFoundError(path)
        relative = path.resolve().relative_to(self.root).as_posix()
        self.item["artifacts"].append({"kind": kind, "path": relative})
        return relative

    def video(self, name: str, path: Path, duration: float, reused: bool = False) -> None:
        relative = self.artifact(path, "video")
        self.item["cuts"].setdefault(name, {}).update(
            status="reused" if reused else "built", path=relative, duration_s=duration,
        )
        print("build-video:", json.dumps(relative), flush=True)

    def _root_relative(self, path: Path, fallback: str) -> str:
        try:
            return normalize_posix_path(path.resolve().relative_to(self.root).as_posix())
        except ValueError:
            return normalize_posix_path(fallback)

    def record_sidecars(self, lesson_out_dir: Path) -> list[dict[str, str]]:
        """Discover sidecars under ``lesson_out_dir`` and register them on the active item."""
        lesson_root = Path(lesson_out_dir)
        recorded: list[dict[str, str]] = []
        existing = {
            (row.get("kind"), row.get("path"))
            for row in self.item.setdefault("sidecars", [])
            if isinstance(row, dict)
        }
        artifact_keys = {
            (row.get("kind"), row.get("path"))
            for row in self.item.setdefault("artifacts", [])
            if isinstance(row, dict)
        }
        for row in discover_lesson_sidecars(lesson_root):
            source = lesson_root / Path(row["path"])
            relative = self._root_relative(source, row["path"])
            entry = {"kind": row["kind"], "path": relative}
            recorded.append(entry)
            key = (entry["kind"], entry["path"])
            if key not in existing:
                self.item["sidecars"].append(entry)
                existing.add(key)
            if key not in artifact_keys:
                self.item["artifacts"].append(dict(entry))
                artifact_keys.add(key)
        return recorded

    def record_beat_status(
        self,
        beat_id: str,
        status: str,
        *,
        lang: str | None = None,
        error: str | None = None,
        tts_backend: str | None = None,
        tts_sidecar: str | None = None,
        loudness: Mapping[str, Any] | None = None,
        diagnostics: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Record per-beat ``ok`` / ``failed`` / ``skipped`` status and diagnostics."""
        if status not in BEAT_STATUSES:
            raise ValueError(f"beat status must be one of {sorted(BEAT_STATUSES)}, not {status!r}")
        key = f"{lang}/{beat_id}" if lang else str(beat_id)
        record: dict[str, Any] = {
            "beat_id": str(beat_id),
            "status": status,
            "diagnostics": dict(diagnostics or {}),
        }
        if lang:
            record["lang"] = lang
        if error:
            record["error"] = error
        if tts_backend is not None:
            record["tts_backend"] = tts_backend
        if tts_sidecar is not None:
            record["tts_sidecar"] = tts_sidecar
        if loudness is not None:
            record["loudness"] = dict(loudness)
        beats = self.item.setdefault("beats", {})
        if not isinstance(beats, dict):
            beats = {}
            self.item["beats"] = beats
        beats[key] = record
        slot = self.item.setdefault("diagnostics", {})
        if not isinstance(slot, dict):
            slot = {}
            self.item["diagnostics"] = slot
        slot.setdefault("beats", {})
        if isinstance(slot["beats"], dict):
            slot["beats"][key] = {
                field: record[field]
                for field in ("tts_backend", "tts_sidecar", "loudness", "diagnostics", "error")
                if field in record
            }
        return record

    def write(self, failures: list[str]) -> Path:
        self.data.update(
            status="failed" if failures else "complete",
            failed_sources=failures,
            elapsed_s=round(perf_counter() - self.started, 3),
        )
        destination = self.root / "reports" / f"{self.run_id}.json"
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp = destination.with_suffix(".tmp")
        temp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(destination)
        return destination
