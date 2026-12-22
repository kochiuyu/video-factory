#!/usr/bin/env python3
"""Write a labelled experiment pack: speed variants, caption-off twins, CSV."""

from __future__ import annotations

import csv
import io
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ff import atomic_replace, check_call, ffmpeg_exe, probe_duration, video_ok

DEFAULT_SPEEDS = (1.0, 1.25, 1.5, 2.0)
VOICE_LABEL = {
    "en": "en",
    "zh_cn": "zhcn",
    "zh": "zhcn",
    "zh_hk": "zhhk",
}
SLIDE_LABEL = {
    "en": "en",
    "zh": "zh",
    "zh_cn": "zh",
    "zh_hk": "zhhk",
}
TREATMENT_FIELDS = [
    "cell_id",
    "file",
    "lesson",
    "voice",
    "captions",
    "slides",
    "caption_mode",
    "speed",
    "duration_s",
    "srt",
    "source_cell",
    "format",
]


def parse_speeds(raw: str | None) -> list[float]:
    if not raw:
        return list(DEFAULT_SPEEDS)
    out: list[float] = []
    for part in str(raw).replace(";", ",").split(","):
        part = part.strip().lower().replace("×", "").replace("x", "")
        if not part:
            continue
        try:
            val = float(part)
        except ValueError:
            continue
        if 0.5 <= val <= 2.0:
            out.append(val)
    return out or list(DEFAULT_SPEEDS)


def speed_tag(speed: float) -> str:
    return f"{speed:.2f}".replace(".", "p") + "x"


def pack_stem(lesson_id: str, cell: str, caption_mode: str, speed: float) -> str:
    cap = "cap-burn" if caption_mode == "burned" else "cap-off"
    return f"{lesson_id}__{cell}__{cap}__{speed_tag(speed)}"


def describe_cell(name: str, triple: tuple[str, str, str] | None) -> dict:
    nocap = name.endswith("_nocap")
    base = name[:-6] if nocap else name
    if triple:
        voice, cap, slide = triple
    else:
        voice = cap = slide = base.split("-")[0] if base else "en"
    return {
        "cell": base,
        "voice": VOICE_LABEL.get(voice, voice),
        "captions": "" if nocap else VOICE_LABEL.get(cap, cap),
        "slides": SLIDE_LABEL.get(slide, slide),
        "caption_mode": "none" if nocap else "burned",
    }


def normalize_format(raw: object) -> str:
    """Return 9:16 or 16:9. Missing / landscape values stay 16:9."""
    fmt = str(raw or "").strip().lower()
    if fmt in {"9:16", "portrait"}:
        return "9:16"
    return "16:9"


def probe_frame_size(path: Path) -> tuple[int, int] | None:
    """Read width x height from ffmpeg stderr. None when the file is not a video."""
    if not path.is_file():
        return None
    try:
        proc = subprocess.run(
            [ffmpeg_exe(), "-i", str(path)],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (proc.stderr or "") + (proc.stdout or "")
    match = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def format_for_video(path: Path, fallback: str = "16:9") -> str:
    size = probe_frame_size(path)
    if size is None:
        return normalize_format(fallback)
    width, height = size
    return "9:16" if height > width else "16:9"


def lesson_format(lesson_id: str, explicit: str | None = None) -> str:
    if explicit:
        return normalize_format(explicit)
    try:
        from catalog import MODULES, lesson_path
        from validate import load_lesson
    except Exception:
        return "16:9"
    path = lesson_path(lesson_id)
    if path is None:
        module = MODULES / f"{Path(str(lesson_id)).stem}.yaml"
        path = module if module.is_file() else None
    if path is None:
        return "16:9"
    try:
        lesson = load_lesson(path)
    except Exception:
        return "16:9"
    return normalize_format(lesson.get("format") if isinstance(lesson, dict) else "")


def _atomic_write_bytes(dest: Path, data: bytes) -> Path:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=str(dest.parent))
    tmp = Path(tmp_name)
    owned = True
    try:
        with os.fdopen(fd, "wb") as handle:
            owned = False
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, dest)
        return dest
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


def _atomic_write_text(dest: Path, text: str, encoding: str = "utf-8") -> Path:
    return _atomic_write_bytes(dest, text.encode(encoding))


def speed_copy(src: Path, dest: Path, speed: float) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    from cache import digest_obj, file_fingerprint, stamp_ok, write_mark

    if not src.is_file():
        raise FileNotFoundError(f"pack source missing: {src}")
    key = digest_obj({"src": file_fingerprint(src), "speed": round(float(speed), 4)})
    if stamp_ok(dest, key) and video_ok(dest):
        print(f"pack: reuse {dest.name}")
        return dest
    if abs(speed - 1.0) < 1e-6:
        if src.resolve() != dest.resolve():
            tmp = dest.with_suffix(".tmp.mp4")
            try:
                shutil.copy2(src, tmp)
                atomic_replace(tmp, dest)
            finally:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
        write_mark(dest, key)
        return dest
    tmp = dest.with_suffix(".tmp.mp4")
    try:
        check_call(
            [
                "-y",
                "-i",
                str(src),
                "-filter:v",
                f"setpts=PTS/{speed:.4f}",
                "-filter:a",
                f"atempo={speed:.4f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-movflags",
                "+faststart",
                str(tmp),
            ]
        )
        out = atomic_replace(tmp, dest)
        write_mark(out, key)
        return out
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def scale_srt(src: Path, dest: Path, speed: float) -> Path | None:
    if not src.is_file():
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    if abs(speed - 1.0) < 1e-6:
        _atomic_write_bytes(dest, src.read_bytes())
        return dest
    text = src.read_text(encoding="utf-8")

    def shift(stamp: str) -> str:
        hh, mm, rest = stamp.split(":")
        ss, ms = rest.split(",")
        total = int(hh) * 3600 + int(mm) * 60 + int(ss) + int(ms) / 1000.0
        total = max(0.0, total / speed)
        h = int(total // 3600)
        m = int(total % 3600 // 60)
        s = int(total % 60)
        milli = int(round((total - int(total)) * 1000))
        return f"{h:02d}:{m:02d}:{s:02d},{milli:03d}"

    lines = []
    for line in text.splitlines():
        if " --> " in line:
            a, b = line.split(" --> ", 1)
            lines.append(f"{shift(a.strip())} --> {shift(b.strip())}")
        else:
            lines.append(line)
    _atomic_write_text(dest, "\n".join(lines) + "\n")
    return dest


def _sorted_sources(sources: list[Path]) -> list[Path]:
    return sorted((Path(src) for src in sources), key=lambda path: path.name)


def write_experiment_pack(
    out_dir: Path,
    lesson_id: str,
    cells: dict[str, tuple[str, str, str]],
    speeds: list[float] | None = None,
    *,
    sources: list[Path] | None = None,
    lesson_format: str | None = None,
) -> Path:
    """Copy each built cell at each speed into out/<id>/pack/ plus treatments.csv."""
    speeds = [s for s in (speeds or list(DEFAULT_SPEEDS)) if 0.5 <= s <= 2.0]
    pack_dir = out_dir / "pack"
    pack_dir.mkdir(parents=True, exist_ok=True)
    cell_dir = out_dir / "cells"
    srt_dir = out_dir / "srt"
    if sources is None:
        sources = list(cell_dir.glob("*.mp4")) if cell_dir.is_dir() else []
    sources = _sorted_sources(sources)
    fallback_format = lesson_format if lesson_format else lesson_format_lookup(lesson_id)
    rows: list[dict] = []
    present = [src for src in sources if src.is_file()]
    total = max(1, len(present) * max(1, len(speeds)))
    done = 0
    for src in sources:
        if not src.is_file():
            print(f"pack: skip missing {src.name}")
            continue
        raw = src.stem
        prefix = f"{lesson_id}_"
        name = raw[len(prefix) :] if raw.startswith(prefix) else raw
        base = name[:-6] if name.endswith("_nocap") else name
        meta = describe_cell(name, cells.get(base))
        srt_src = srt_dir / f"{base}.srt"
        for speed in speeds:
            done += 1
            stem = pack_stem(lesson_id, meta["cell"], meta["caption_mode"], speed)
            dest = pack_dir / f"{stem}.mp4"
            print(f"progress: pack {done}/{total} {dest.name}")
            print(f"pack: {dest.name}")
            speed_copy(src, dest, speed)
            srt_path = ""
            if meta["caption_mode"] == "burned" and srt_src.is_file():
                written = scale_srt(srt_src, pack_dir / f"{stem}.srt", speed)
                srt_path = written.name if written else ""
            try:
                dur = probe_duration(dest)
            except Exception:
                dur = 0.0
            rows.append(
                {
                    "cell_id": stem,
                    "file": dest.name,
                    "lesson": lesson_id,
                    "voice": meta["voice"],
                    "captions": meta["captions"],
                    "slides": meta["slides"],
                    "caption_mode": meta["caption_mode"],
                    "speed": f"{speed:.2f}",
                    "duration_s": f"{dur:.2f}",
                    "srt": srt_path,
                    "source_cell": src.name,
                    "format": format_for_video(dest, fallback_format),
                }
            )
    csv_path = pack_dir / "treatments.csv"
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=TREATMENT_FIELDS,
        extrasaction="ignore",
        restval="",
        quoting=csv.QUOTE_MINIMAL,
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(rows)
    _atomic_write_text(csv_path, buf.getvalue(), encoding="utf-8")
    print(f"pack: wrote {len(rows)} treatments -> {csv_path}")
    return csv_path


def lesson_format_lookup(lesson_id: str) -> str:
    return lesson_format(lesson_id)


def pack_videos(csv_path: Path) -> list[Path]:
    if not csv_path.is_file():
        return []
    videos: list[Path] = []
    with csv_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            name = (row.get("file") or "").strip()
            if not name:
                continue
            path = csv_path.parent / name
            if path.is_file():
                videos.append(path)
    return videos
