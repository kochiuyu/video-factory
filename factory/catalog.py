"""Where lesson YAML lives.

Ids stay stable (GAME-GI-01). Files sit in lessons/<AREA>/ with a flat
lessons/*.yaml fallback so old trees still build.
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LESSONS = ROOT / "lessons"
MODULES = ROOT / "modules"
MINICOURSES = ROOT / "minicourses"
# In-repo fallback when Downloads cannot be used. Call out_root() for the live root.
OUT = ROOT / "out"
OUT_LESSONS = OUT / "lessons"
OUT_MODULES = OUT / "modules"
OUT_RESERVED = {"lessons", "modules", "reports", "_packs", "_mathtex"}
HIDDEN_DIRS = {"_inbox", "_attic", "_drafts"}
# Per-user default: ~/Downloads/video-factory-out (Windows: %USERPROFILE%\Downloads\...).
DOWNLOADS_OUT_NAME = "video-factory-out"


def _is_inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def _unsafe_out_message(path: Path) -> str:
    return (
        f"Refusing output root {path}. Point VF_OUT or --out at a directory outside the repo, "
        "or leave both unset to use <Downloads>/video-factory-out. "
        "The repo root, its parents, and other in-repo folders are refused so a "
        "build cannot move lesson YAML."
    )


def _allowed_out_root(resolved: Path) -> bool:
    """Allow <repo>/out or any directory outside the repo."""
    repo = ROOT.resolve()
    if resolved == repo or resolved in repo.parents or _is_inside(repo, resolved):
        return False
    if _is_inside(resolved, repo):
        default = OUT.resolve()
        if resolved != default and not _is_inside(resolved, default):
            return False
    return True


def _ensure_safe_out_root(path: Path) -> Path:
    """Allow <repo>/out or any directory outside the repo. Refuse everything else."""
    resolved = path.resolve()
    if not _allowed_out_root(resolved):
        raise SystemExit(_unsafe_out_message(resolved))
    return resolved


def _user_downloads() -> Path | None:
    """``~/Downloads``. ``Path.home()`` is ``%USERPROFILE%`` on Windows."""
    try:
        home = Path.home()
    except (RuntimeError, OSError):
        return None
    if not home.is_absolute():
        return None
    return home / "Downloads"


def _downloads_out() -> Path | None:
    """``<Downloads>/video-factory-out``, created if missing. None when unusable."""
    downloads = _user_downloads()
    if downloads is None:
        return None
    dest = downloads / DOWNLOADS_OUT_NAME
    try:
        resolved = dest.resolve()
    except OSError:
        return None
    if not _allowed_out_root(resolved):
        return None
    try:
        resolved.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    if not resolved.is_dir():
        return None
    return resolved


def _out_path(value: Path | str) -> Path:
    """Absolute output directory. Relative values are rooted at the repo."""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    return _ensure_safe_out_root(path)


def out_root(override: Path | str | None = None) -> Path:
    """Lesson output root (slides, audio, cells, packs, logs).

    Precedence: explicit override (CLI ``--out``), then ``VF_OUT``, then
    ``<Downloads>/video-factory-out``, then ``<repo>/out`` when Downloads
    cannot be resolved or created. Lesson YAML is not affected. Relative
    overrides are resolved from the repo root so the console and
    ``build.py`` agree even when their working directories differ.
    """
    if override is not None and str(override).strip():
        return _out_path(override)
    env = os.environ.get("VF_OUT", "").strip()
    if env:
        return _out_path(env)
    downloads = _downloads_out()
    if downloads is not None:
        return downloads
    return OUT


def area_for_id(lid: str) -> str:
    stem = Path(str(lid)).stem
    return stem.split("-", 1)[0] if stem else "MISC"


def _yaml_name(lid_or_file: str) -> str:
    name = Path(str(lid_or_file)).name
    if name.endswith(".yml"):
        name = name[:-4] + ".yaml"
    if not name.endswith(".yaml"):
        name = f"{name}.yaml"
    return name


def _name_sort_key(path: Path) -> tuple[str, str]:
    """Case-sensitive name, then POSIX path. Stable on Windows and POSIX."""
    return (path.name, path.as_posix())


def _sorted_subdirs(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted((path for path in folder.iterdir() if path.is_dir()), key=_name_sort_key)


def lesson_path(lid_or_file: str) -> Path | None:
    name = _yaml_name(lid_or_file)
    area = area_for_id(name)
    candidates = [
        LESSONS / area / name,
        LESSONS / name,
    ]
    if LESSONS.is_dir():
        for sub in _sorted_subdirs(LESSONS):
            if sub.name.startswith(".") or sub.name in HIDDEN_DIRS:
                continue
            candidates.append(sub / name)
    seen: set[Path] = set()
    for path in candidates:
        if path in seen:
            continue
        seen.add(path)
        if path.is_file():
            return path
    return None


def lesson_dest(lid_or_file: str) -> Path:
    name = _yaml_name(lid_or_file)
    folder = LESSONS / area_for_id(name)
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


def iter_lesson_paths(*, include_hidden: bool = False) -> list[Path]:
    found: dict[str, Path] = {}
    if not LESSONS.is_dir():
        return []
    for path in sorted(LESSONS.glob("*.yaml"), key=_name_sort_key):
        found[path.name] = path
    for sub in _sorted_subdirs(LESSONS):
        if sub.name.startswith("."):
            continue
        if sub.name in HIDDEN_DIRS and not include_hidden:
            continue
        for path in sorted(sub.glob("*.yaml"), key=_name_sort_key):
            found[path.name] = path
    return sorted(found.values(), key=_name_sort_key)


def iter_module_paths() -> list[Path]:
    if not MODULES.is_dir():
        return []
    return sorted(MODULES.glob("*.yaml"), key=_name_sort_key)


def iter_minicourse_paths() -> list[Path]:
    """Collections of standalone shorts. Not concatenated modules."""
    if not MINICOURSES.is_dir():
        return []
    return sorted(MINICOURSES.glob("*.yaml"), key=_name_sort_key)


def _rel_posix(path: Path, root: Path | None = None) -> str:
    if root is None:
        return path.as_posix()
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _report_root(
    lessons_dir: Path | None,
    modules_dir: Path | None,
    minicourses_dir: Path | None,
) -> Path | None:
    if lessons_dir is None and modules_dir is None and minicourses_dir is None:
        return ROOT
    lesson_root = LESSONS if lessons_dir is None else Path(lessons_dir)
    module_root = MODULES if modules_dir is None else Path(modules_dir)
    mini_root = MINICOURSES if minicourses_dir is None else Path(minicourses_dir)
    try:
        if (
            lesson_root.resolve() == LESSONS.resolve()
            and module_root.resolve() == MODULES.resolve()
            and mini_root.resolve() == MINICOURSES.resolve()
        ):
            return ROOT
    except OSError:
        return None
    return None


def _read_yaml_mapping(path: Path) -> dict | None:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _lesson_yaml_files(
    lessons_dir: Path,
    *,
    include_hidden: bool = False,
) -> list[Path]:
    """Every lesson YAML, including duplicate filenames in different folders."""
    found: list[Path] = []
    if not lessons_dir.is_dir():
        return []
    found.extend(path for path in lessons_dir.glob("*.yaml") if path.is_file())
    for sub in _sorted_subdirs(lessons_dir):
        if sub.name.startswith("."):
            continue
        if sub.name in HIDDEN_DIRS and not include_hidden:
            continue
        found.extend(path for path in sub.glob("*.yaml") if path.is_file())
    return sorted(found, key=_name_sort_key)


def _collection_yaml_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted((path for path in folder.glob("*.yaml") if path.is_file()), key=_name_sort_key)


def _lesson_file_in(lessons_dir: Path, lid_or_file: str) -> Path | None:
    """Resolve a lesson id against ``lessons_dir`` with the same candidate order as ``lesson_path``."""
    name = _yaml_name(lid_or_file)
    area = area_for_id(name)
    candidates = [
        lessons_dir / area / name,
        lessons_dir / name,
    ]
    if lessons_dir.is_dir():
        for sub in _sorted_subdirs(lessons_dir):
            if sub.name.startswith(".") or sub.name in HIDDEN_DIRS:
                continue
            candidates.append(sub / name)
    seen: set[Path] = set()
    for path in candidates:
        if path in seen:
            continue
        seen.add(path)
        if path.is_file():
            return path
    return None


def find_duplicate_lesson_ids(
    *,
    lessons_dir: Path | None = None,
    modules_dir: Path | None = None,
    minicourses_dir: Path | None = None,
    include_hidden: bool = False,
) -> dict[str, list[str]]:
    """Duplicate YAML ``id`` values mapped to sorted POSIX paths.

    Lessons, modules, and minicourses share one id namespace. An empty dict
    means every discovered file has a unique id.
    """
    lesson_root = LESSONS if lessons_dir is None else Path(lessons_dir)
    module_root = MODULES if modules_dir is None else Path(modules_dir)
    mini_root = MINICOURSES if minicourses_dir is None else Path(minicourses_dir)
    by_id: dict[str, list[str]] = {}
    files = (
        _lesson_yaml_files(lesson_root, include_hidden=include_hidden)
        + _collection_yaml_files(module_root)
        + _collection_yaml_files(mini_root)
    )
    report_root = _report_root(lessons_dir, modules_dir, minicourses_dir)
    for path in files:
        data = _read_yaml_mapping(path)
        if not data:
            continue
        lid = data.get("id")
        if not isinstance(lid, str) or not lid.strip():
            continue
        key = lid.strip()
        by_id.setdefault(key, []).append(_rel_posix(path, report_root))
    duplicates = {
        lid: sorted(paths)
        for lid, paths in sorted(by_id.items())
        if len(paths) > 1
    }
    return duplicates


def catalog_integrity_issues(
    *,
    lessons_dir: Path | None = None,
    modules_dir: Path | None = None,
    minicourses_dir: Path | None = None,
    include_hidden: bool = False,
) -> list[str]:
    """Deterministic corpus issues: duplicate ids, broken members, ambiguous names.

    Discovery helpers stay unchanged: this scan reports problems that
    ``iter_lesson_paths()`` would otherwise collapse by filename.
    """
    lesson_root = LESSONS if lessons_dir is None else Path(lessons_dir)
    module_root = MODULES if modules_dir is None else Path(modules_dir)
    mini_root = MINICOURSES if minicourses_dir is None else Path(minicourses_dir)
    report_root = _report_root(lessons_dir, modules_dir, minicourses_dir)
    issues: list[str] = []

    lesson_files = _lesson_yaml_files(lesson_root, include_hidden=include_hidden)
    module_files = _collection_yaml_files(module_root)
    mini_files = _collection_yaml_files(mini_root)

    by_name: dict[str, list[Path]] = {}
    for path in lesson_files:
        by_name.setdefault(path.name, []).append(path)
    for name, paths in sorted(by_name.items()):
        if len(paths) < 2:
            continue
        listed = ", ".join(_rel_posix(path, report_root) for path in sorted(paths, key=_name_sort_key))
        issues.append(f"Ambiguous lesson filename {name}: {listed}")

    for path in lesson_files + module_files + mini_files:
        data = _read_yaml_mapping(path)
        rel = _rel_posix(path, report_root)
        if data is None:
            issues.append(f"Unreadable YAML mapping: {rel}")
            continue
        lid = data.get("id")
        if not isinstance(lid, str) or not lid.strip():
            issues.append(f"Missing id in {rel}")
            continue
        if lid.strip() != path.stem:
            issues.append(f"Id {lid.strip()} does not match filename {path.name} ({rel})")

    for lid, dup_paths in find_duplicate_lesson_ids(
        lessons_dir=lesson_root,
        modules_dir=module_root,
        minicourses_dir=mini_root,
        include_hidden=include_hidden,
    ).items():
        issues.append(f"Duplicate id {lid}: {', '.join(dup_paths)}")

    def _member_exists(member: str) -> bool:
        if lessons_dir is None:
            return lesson_path(member) is not None
        return _lesson_file_in(lesson_root, member) is not None

    for path in module_files + mini_files:
        data = _read_yaml_mapping(path)
        if not data:
            continue
        rel = _rel_posix(path, report_root)
        members = data.get("lessons")
        if members is None:
            issues.append(f"Missing lessons list in {rel}")
            continue
        if not isinstance(members, list):
            issues.append(f"lessons must be a list in {rel}")
            continue
        seen_members: set[str] = set()
        for raw in members:
            member = str(raw).strip() if raw is not None else ""
            if not member:
                issues.append(f"Empty lesson reference in {rel}")
                continue
            if member in seen_members:
                issues.append(f"Duplicate lesson reference {member} in {rel}")
            seen_members.add(member)
            if not _member_exists(member):
                issues.append(f"Broken lesson reference {member} in {rel}")

    return issues


def is_module_id(lid: str) -> bool:
    stem = Path(str(lid)).stem
    return (MODULES / f"{stem}.yaml").is_file()


def out_dir(lid: str, *, module: bool | None = None, root: Path | None = None) -> Path:
    """Painted outputs: <root>/lessons/<id> or <root>/modules/<id>."""
    stem = Path(str(lid)).stem
    use_mod = is_module_id(stem) if module is None else bool(module)
    base = Path(root) if root is not None else out_root()
    return (base / "modules" if use_mod else base / "lessons") / stem


def existing_out_dir(lid: str, *, module: bool | None = None, root: Path | None = None) -> Path:
    """Prefer out/lessons|modules/<id>; fall back to a leftover out/<id>."""
    modern = out_dir(lid, module=module, root=root)
    if modern.exists():
        return modern
    base = Path(root) if root is not None else out_root()
    legacy = base / Path(str(lid)).stem
    if legacy.exists() and legacy.name not in OUT_RESERVED:
        return legacy
    return modern


def media_href(lid: str, *parts: str, module: bool | None = None, root: Path | None = None) -> str:
    dest = existing_out_dir(lid, module=module, root=root)
    base = Path(root) if root is not None else out_root()
    try:
        rel = dest.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        rel = dest.name
    extra = "/".join(str(p).replace("\\", "/") for p in parts if p)
    return f"/media/{rel}/{extra}" if extra else f"/media/{rel}"


def _legacy_artifacts(folder: Path) -> bool:
    for name, pattern in (
        ("cells", f"{folder.name}_*.mp4"),
        ("slides", "*/*.png"),
        ("preview", "*/*.png"),
    ):
        subdir = folder / name
        if subdir.resolve() == subdir and any(
            path.is_file() and path.is_relative_to(folder) and path.resolve() == path
            for path in subdir.glob(pattern)
        ):
            return True
    return False


def migrate_out_layout(root: Path | None = None) -> list[str]:
    """Move verified flat outputs into the current layout on explicit request."""
    base = _ensure_safe_out_root(Path(root) if root is not None else out_root())
    if not base.is_dir():
        return []
    messages = []
    for child in sorted(base.iterdir()):
        if child.name in OUT_RESERVED or child.name.startswith("."):
            continue
        if not child.is_dir() or child.resolve() != child:
            continue
        is_module = is_module_id(child.name)
        if not is_module and lesson_path(child.name) is None:
            continue
        if not _legacy_artifacts(child):
            continue
        dest = out_dir(child.name, module=is_module, root=base)
        if dest.resolve() != dest or dest.exists():
            messages.append(f"Skipped {child.name}: destination already exists or redirects")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        child.rename(dest)
        messages.append(f"{child.name} → {dest.relative_to(base).as_posix()}")
    return messages
