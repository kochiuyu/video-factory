"""Stage counts, plans, slice durations, and still listing."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

STAGEABLE: dict[Any, int] = {
    "deck_slide": 8,
    "definition_card": 2, "formula": 2, "two_column": 3, "example": 3,
    "takeaway": 3, "three_column": 3, "steps": 3, "payoff_matrix": 5,
    "table_grid": 3, "series": 3, "rank_line": 3, "freq_bars": 3, "balance_line": 3, "box_line": 3, "dev_bars": 3, "ratio_bars": 3, "quad_scatter": 3, "schematic_chart": 3, "dag": 3, "pair": 3, "pair_chart": 3, "pair_box": 3, "pair_slope": 3, "redraw": 3, "turns": 3, "shrink": 3, "mix": 3, "coin": 3,
}
# still_image is one unstaged still. It stays out of STAGEABLE on purpose.
# animated is a Manim scene. It stays out of STAGEABLE so the slide painter does not stage it.
MIN_STAGE_BEAT = 5.0
MIN_SLICE = 1.2


def list_slide_pngs(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    # Staged ``_sN`` and caption-page ``_cN`` suffixes sit at the end of the stem.
    # A bare ``"_s" in stem`` test also dropped base slides whose beat id starts
    # with "s" (imported decks use slide-01, slide-02, ...).
    return sorted(
        p for p in folder.glob("*.png")
        if not re.search(r"_[sc]\d+$", p.stem)
    )


def _whatis_contrast_stages(beat: dict) -> int:
    """How many authored contrast stages. Zero means the single finished card."""
    if beat.get("visual") != "whatis_contrast":
        return 0
    n = 0
    for i in range(1, 9):
        if any(str(beat.get(f"s{i}{sfx}") or "").strip() for sfx in ("_en", "_zh", "_zh_hk", "_zh_cn", "")):
            n = i
    return n if n >= 2 else 0


def deck_images(beat: dict) -> dict[int, Any]:
    """Non-blank image references in reveal order, with zero for the base."""
    pictures: dict[int, Any] = {}
    for i in range(9):
        raw = beat.get(f"s{i}_image" if i else "image")
        if raw is not None and (not isinstance(raw, str) or raw.strip()):
            pictures[i] = raw
    return pictures


def stage_count(beat: dict) -> int:
    if beat.get("stage") is False:
        return 1
    if beat.get("visual") == "deck_slide":
        from langs import stage_lines

        speech = max(len(stage_lines(beat, lang)) for lang in ("en", "zh", "zh_hk"))
        return max(1, speech, max(deck_images(beat), default=0))
    contrast = _whatis_contrast_stages(beat)
    if contrast:
        return contrast
    reveal = str(beat.get("reveal") or "").strip().lower()
    if beat.get("visual") == "series" and reveal in {"cells", "row_cells"}:
        try:
            cols = int(beat.get("cols") or 4)
        except (TypeError, ValueError):
            cols = 4
        cols = max(2, min(cols, 6))
        # row_cells is one spoken stage per row-1 cell. It has no footer stage.
        # cells keeps the extra stages for the later speech.
        return cols if reveal == "row_cells" else cols + 2
    if beat.get("visual") == "steps":
        n = 0
        for i in range(1, 7):
            if any(str(beat.get(f"step{i}{suffix}") or "").strip() for suffix in ("", "_en", "_zh", "_zh_hk")):
                n = i
        if n >= 4:
            return n
    return STAGEABLE.get(beat.get("visual"), 1)


def stage_plan(beat: dict, duration: float, force: bool = False) -> list[int]:
    n = stage_count(beat)
    if n <= 1:
        return [0]
    if force:
        return list(range(1, n + 1))
    if float(duration) < MIN_STAGE_BEAT:
        return [0]
    if n == 2 and duration < MIN_SLICE * 2:
        return [0]
    if n == 3 and duration < MIN_SLICE * 3:
        return [1, n] if duration >= MIN_SLICE * 2 else [0]
    return list(range(1, n + 1))


def slice_durations(duration: float, stages: list[int]) -> list[float]:
    n = max(1, len(stages))
    if n == 1:
        return [float(duration)]
    weights: tuple[float, ...]
    if n == 2:
        weights = (0.45, 0.55)
    elif n == 3:
        weights = (0.30, 0.35, 0.35)
    else:
        weights = tuple(1.0 / n for _ in range(n))
    raw = [float(duration) * w for w in weights]
    return _clamp_slices(raw, float(duration))


def _clamp_slices(parts: list[float], total: float) -> list[float]:
    parts = [max(MIN_SLICE, p) for p in parts]
    s = sum(parts)
    parts = [p * total / s for p in parts]
    parts[-1] = total - sum(parts[:-1])
    if parts[-1] < MIN_SLICE:
        return [total]
    return parts


def stills_for_beat(slide_dir: Path, index: int, beat: dict, plan: list[int]) -> list[Path]:
    slide_dir = Path(slide_dir)
    bid = beat.get("id") or index
    base = slide_dir / f"{index:02d}_{bid}.png"
    if not plan or plan == [0]:
        return [base] if base.is_file() else []
    out = []
    for st in plan:
        staged = slide_dir / f"{index:02d}_{bid}_s{st}.png"
        if not staged.is_file():
            return []
        out.append(staged)
    return out
