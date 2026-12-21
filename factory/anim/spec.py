"""Frame size and palette for animated scenes."""

from __future__ import annotations

from pathlib import Path

CREAM = "#F7F4EE"
NAVY = "#0B1F3A"
GREEN = "#1F8A4C"
GOLD = "#E0A83A"
WHITE = "#FFFFFF"

def frame_size(lesson: dict | None) -> tuple[int, int]:
    """Pixel size from the lesson. Same aliases as ``frame_spec_for_lesson``.

    ``9:16`` and ``portrait`` (case-insensitive, whitespace-stripped) select
    1080×1920. Anything else, including a missing format, stays 1920×1080.
    """
    from slides.spec import frame_spec_for_lesson

    spec = frame_spec_for_lesson(lesson if isinstance(lesson, dict) else {})
    return int(spec.width), int(spec.height)


def anim_cache_dir(out_dir: Path, lesson: dict | None) -> Path:
    root = Path(out_dir)
    if frame_size(lesson) == (1080, 1920):
        return root / "9x16" / "anim"
    return root / "anim"
