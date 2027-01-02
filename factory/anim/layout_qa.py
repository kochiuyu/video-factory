"""Offline animated layout and caption-safe probe.

Validates animated scene specs against 16:9 and 9:16 frames without rendering
Manim movies. Importing this module does not import Manim.

``python -m factory.anim.layout_qa --all`` sweeps every animated lesson.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

LANDSCAPE_FRAME = (1920, 1080)
PORTRAIT_FRAME = (1080, 1920)
DEFAULT_FRAMES = (LANDSCAPE_FRAME, PORTRAIT_FRAME)
DEFAULT_LANGS = ("en", "zh", "zh_hk")

# Same caption-safe box ``anim.primitives._safe_limits`` uses, in Manim units.
_FRAME_HEIGHT = 8.0
_SIDE = 0.4
_TOP_PAD = 0.28
_CAPTION_GAP = 0.12
# settle() / _place_shape() may shrink a picture. Below this, labels miss the floor.
_MIN_FIT_SCALE = 0.55
_SKIP_YAML = frozenset({"youtube_titles.yaml"})


def _factory_dir() -> Path:
    return Path(__file__).resolve().parent.parent


def _repo_root() -> Path:
    return _factory_dir().parent


_SYS_PATH_READY = False
_COVERED_SCENES: frozenset[str] | None = None


def _prepare_sys_path() -> None:
    """Factory imports expect ``factory/`` on ``sys.path``."""
    global _SYS_PATH_READY
    if _SYS_PATH_READY:
        return
    for folder in (_factory_dir(), _repo_root()):
        text = str(folder)
        if text not in sys.path:
            sys.path.insert(0, text)
    _SYS_PATH_READY = True


def covered_scenes() -> frozenset[str]:
    """Registered animated scene names this offline probe estimates."""
    global _COVERED_SCENES
    if _COVERED_SCENES is not None:
        return _COVERED_SCENES
    _prepare_sys_path()
    from scene_manifest import SCENE_NAMES

    _COVERED_SCENES = frozenset(SCENE_NAMES)
    return _COVERED_SCENES


def _as_frame(frame: tuple[int, int] | list[int] | None) -> tuple[int, int]:
    if frame is None:
        return LANDSCAPE_FRAME
    width, height = int(frame[0]), int(frame[1])
    return width, height


def frame_geometry(frame: tuple[int, int] | list[int] | None = None) -> dict[str, Any]:
    """Caption-safe teaching box for one pixel frame. Does not import Manim."""
    _prepare_sys_path()
    from mux import caption_safe_top

    width, height = _as_frame(frame)
    portrait = height > width
    fw = _FRAME_HEIGHT * width / float(max(height, 1))
    fh = _FRAME_HEIGHT
    safe_px = int(caption_safe_top(height))
    bottom = fh / 2 - (safe_px / float(max(height, 1))) * fh + _CAPTION_GAP
    top = fh / 2 - _TOP_PAD
    left = -fw / 2 + _SIDE
    right = fw / 2 - _SIDE
    return {
        "width": width,
        "height": height,
        "portrait": portrait,
        "frame_width": fw,
        "frame_height": fh,
        "caption_safe_top": safe_px,
        "left": left,
        "right": right,
        "bottom": bottom,
        "top": top,
        "safe_width": right - left,
        "safe_height": top - bottom,
        "caption_band": height - safe_px,
    }


def _fit_scale(est_w: float, est_h: float, box: dict[str, Any]) -> float:
    safe_w = float(box["safe_width"])
    safe_h = float(box["safe_height"])
    scale = 1.0
    if est_w > safe_w > 0:
        scale = min(scale, safe_w / est_w)
    if est_h > safe_h > 0:
        scale = min(scale, safe_h / est_h)
    return scale


def _pick(params: dict[str, Any], labels: dict[str, Any], key: str, default: Any = None) -> Any:
    if key in params and params[key] not in (None, ""):
        return params[key]
    if key in labels and labels[key] not in (None, ""):
        return labels[key]
    return default


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    return []


def _count_objects_extent(count: int, mode: str) -> tuple[float, float]:
    if mode == "zero" or count <= 0:
        # Tray is 5.4 wide. Portrait settle() scales it into the safe width.
        return (5.4, 3.4)
    radius = 0.34 if count >= 10 else 0.30
    dx = radius * 2 + 0.24
    cols = min(5, count)
    rows_n = max(1, (count + cols - 1) // cols)
    width = dx * max(cols - 1, 0) + radius * 2 + 0.9
    height = dx * max(rows_n - 1, 0) + radius * 2 + 0.85 + 1.4
    return (width, height)


def _number_blocks_extent(count: int, portrait: bool) -> tuple[float, float]:
    count = max(0, int(count))
    ten_thousands = count // 10000
    thousands = (count // 1000) % 10
    hundreds = (count // 100) % 10
    tens = (count // 10) % 10
    ones = count % 10
    cards = max(ten_thousands, thousands, 1)
    if portrait:
        cols = min(5, cards) if cards > 5 else cards
        rows = max(1, (cards + cols - 1) // cols)
        width = 0.72 * cols + 0.12 * max(cols - 1, 0) + 1.2
        height = 0.9 * rows + 0.55 * (1 if hundreds or tens or ones else 0) + 1.6
    else:
        width = 0.72 * cards + 0.12 * max(cards - 1, 0) + 1.6
        height = 2.4
    if hundreds:
        width = max(width, 1.8)
        height += 0.4
    return (width, height)


def _shape_line_extent(part: str, n: int, portrait: bool) -> tuple[float, float]:
    part = str(part or "marks")
    n = max(1, int(n or 3))
    if part == "marks":
        if portrait:
            return (1.2, 0.55 * n + 0.9)
        return (0.55 * n + 0.9, 1.4)
    if part == "lines":
        # Straight and curved strokes are about 3.2 units wide.
        if portrait:
            return (3.4, 3.6)
        return (7.4, 2.2)
    if part == "links":
        # A tilted locked picture can fill the teaching room.
        return (3.6, 4.0) if portrait else (5.4, 5.2)
    # routes: two points, a straight stroke, and a curve.
    if portrait:
        return (2.4, 3.4)
    return (3.0, 2.4)


def _flat_shape_extent(part: str, items: list[Any], portrait: bool) -> tuple[float, float]:
    part = str(part or "one")
    n = max(1, len(items) or 1)
    if part == "row":
        if portrait:
            # Stacked cards. Pictures shrink; labels stay at the floor.
            return (3.2, min(5.6, 1.85 * n + 0.4))
        return (2.6 * n + 0.4 * max(n - 1, 0), 3.2)
    if part in {"outline", "sides", "check", "model", "build"}:
        return (3.4, 4.4) if portrait else (6.0, 3.6)
    return (2.8, 3.2)


def _solid_shape_extent(part: str, items: list[Any], portrait: bool) -> tuple[float, float]:
    part = str(part or "pair")
    n = max(1, len(items) or 1)
    if part == "stack":
        return (3.0, 4.4)
    if part == "turn" or n == 1:
        return (2.8, 3.2)
    if portrait:
        return (2.8, min(5.4, 2.5 * n + 0.4))
    return (2.7 * n + 0.7 * max(n - 1, 0), 2.8)


def _object_place_extent(layout: str, items: list[Any], portrait: bool) -> tuple[float, float]:
    layout = str(layout or "row")
    n = max(1, len(items) or 2)
    if layout == "column":
        return (2.6, 5.0)
    if layout == "depth":
        return (2.8, 4.2)
    if portrait:
        return (2.6, min(5.6, 2.3 * n + 0.4))
    return (2.2 * n + 0.42 * max(n - 1, 0), 2.6)


def _board_extent(portrait: bool, land: tuple[float, float], port: tuple[float, float]) -> tuple[float, float]:
    return port if portrait else land


def _svg_reveal_clearance(
    spec: dict[str, Any],
    labels: dict[str, Any],
    box: dict[str, Any],
    where: str,
    est_w: float,
    est_h: float,
) -> list[str]:
    """Title and caption clearance for a contain-fitted SVG."""
    problems: list[str] = []
    title = str(_pick(spec, labels, "title", "") or "").strip()
    cards = labels.get("cards") if isinstance(labels.get("cards"), list) else spec.get("cards")
    room_h = float(box["safe_height"])
    if title and not cards:
        room_h = max(0.6, room_h - 0.85)
        if est_h > room_h + 0.02:
            problems.append(
                f"{where}: svg_reveal picture height {est_h:.2f} does not clear the title band."
            )
    if est_w > float(box["safe_width"]) + 0.02:
        problems.append(
            f"{where}: svg_reveal picture width {est_w:.2f} exceeds the caption-safe width."
        )
    if est_h > float(box["safe_height"]) + 0.02:
        problems.append(
            f"{where}: svg_reveal picture height {est_h:.2f} exceeds the caption-safe box."
        )
    if float(box["caption_band"]) < 48:
        problems.append(f"{where}: svg_reveal caption band is only {box['caption_band']} px.")
    if cards:
        problems.extend(_svg_reveal_card_clearance(spec, labels, box, where))
    return problems


def _card_font_paths() -> tuple[str, str]:
    _prepare_sys_path()
    from paths import bundled_cjk, bundled_latin

    latin = bundled_latin() or "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    cjk = bundled_cjk() or latin
    return latin, cjk


def _text_width_px(text: str, size: int, latin: str, cjk: str) -> float:
    from PIL import ImageFont

    raw = str(text or "")
    if not raw:
        return 0.0
    cjk_heavy = sum(1 for ch in raw if "\u4e00" <= ch <= "\u9fff") * 3 >= max(1, len([ch for ch in raw if not ch.isspace()]))
    path = cjk if cjk_heavy else latin
    font: Any
    try:
        font = ImageFont.truetype(path, max(8, int(size)))
    except OSError:
        font = ImageFont.load_default()
    box = font.getbbox(raw)
    return float(box[2] - box[0]) if box is not None else 0.0


def _wrap_card_lines_offline(text: str, size: int, cap_px: float, latin: str, cjk: str) -> list[str]:
    _prepare_sys_path()
    from scene_registry.scenes_svg import card_text_is_cjk_heavy, wrap_svg_card_lines

    def width_of(sample: str) -> float:
        return _text_width_px(sample, size, latin, cjk)

    return wrap_svg_card_lines(
        text,
        cap_px,
        width_of,
        cjk_heavy=card_text_is_cjk_heavy(text),
    )


def _wrap_card_body_lines_offline(text: str, size: int, cap_px: float, latin: str, cjk: str) -> list[str]:
    _prepare_sys_path()
    from scene_registry.scenes_svg import wrap_svg_card_body_lines

    def width_of(sample: str) -> float:
        return _text_width_px(sample, size, latin, cjk)

    rows = wrap_svg_card_body_lines(text, cap_px, width_of)
    return [f"{marker}{piece}" for marker, piece, _continuation in rows]


def _offline_block_height(
    line_count: int,
    size: int,
    px_per_unit: float,
    portrait: bool = False,
    buff: float = 0.08,
) -> float:
    lines = max(1, int(line_count))
    # Manim Text is taller than the nominal point size; portrait cards need the
    # conservative measure so QA follows the rendered floor and band heights.
    factor = 3.20 if portrait else 1.15
    line_h = (size * factor) / px_per_unit
    if lines <= 1:
        return line_h
    return line_h * lines + float(buff) * (lines - 1)


def _contain_fit_plate(plate_w: float, plate_h: float, room_w: float, room_h: float) -> tuple[float, float]:
    width = max(float(plate_w), 0.01)
    height = max(float(plate_h), 0.01)
    factor = 1.0
    if width > room_w > 0:
        factor = min(factor, room_w / width)
    if height > room_h > 0:
        factor = min(factor, room_h / height)
    grow = min(
        room_w / width if width > 0 else 1.0,
        room_h / height if height > 0 else 1.0,
    )
    if grow > 1.01:
        factor = grow * 0.92
    return width * factor, height * factor


def estimate_svg_card_layout(
    labels: dict[str, Any],
    frame: tuple[int, int] | list[int],
    plate_w: float,
    plate_h: float,
) -> dict[str, Any]:
    """Manim-free card and plate boxes for svg_reveal cards, in Manim units."""
    box = frame_geometry(frame)
    raw_cards = labels.get("cards")
    cards: list[Any] = raw_cards if isinstance(raw_cards, list) else []
    latin, cjk = _card_font_paths()
    portrait = bool(box["portrait"])
    floor_px = 56.0 if portrait else 48.0
    px_per_unit = float(box["height"]) / _FRAME_HEIGHT
    cap = float(box["safe_width"]) * 0.92
    cap_px = cap * px_per_unit
    title_top = float(box["top"])
    floor = floor_px / px_per_unit
    if portrait:
        return _estimate_portrait_card_bands(
            cards, box, latin, cjk, cap_px, px_per_unit, floor, plate_w, plate_h
        )
    plate_top_today = title_top - 0.85 - 0.10
    # Today's titled plate is centred in the remaining box.
    room_top_today = title_top - 0.85
    plate_top = (float(box["bottom"]) + room_top_today) / 2.0 + plate_h / 2.0
    room_above = max(0.4, title_top - plate_top - 0.10)
    chosen_h = 0.0
    chosen_size = 54
    line_h_units = 0.0
    body_size = 48
    for size in range(54, 15, -2):
        worst = 0.0
        min_line = 99.0
        body_size = max(16, size - 6)
        for card in cards:
            if not isinstance(card, dict):
                continue
            head_lines = _wrap_card_lines_offline(str(card.get("headline") or ""), size, cap_px, latin, cjk)
            body_text = str(card.get("body") or "").strip()
            body_lines = _wrap_card_body_lines_offline(body_text, body_size, cap_px, latin, cjk) if body_text else []
            line_h = (size * 1.15) / px_per_unit
            min_line = min(min_line, line_h)
            height = _offline_block_height(len(head_lines) or 1, size, px_per_unit)
            if body_lines:
                height += 0.12 + _offline_block_height(len(body_lines), body_size, px_per_unit)
            worst = max(worst, height)
        line_h_units = (size * 1.15) / px_per_unit
        # Keep the headline on the readable floor. A tall card refits the plate
        # instead of shrinking the type past that floor.
        if line_h_units + 1e-3 < floor:
            break
        chosen_h = worst
        chosen_size = size
        if worst <= room_above + 0.02:
            break
    line_h_units = (chosen_size * 1.15) / px_per_unit
    collide = chosen_h > room_above + 0.02
    if collide:
        room_top = title_top - chosen_h - 0.28
        plate_h_fit = plate_h
        plate_w_fit = plate_w
        room_h = max(0.4, room_top - float(box["bottom"]))
        if plate_h_fit > room_h > 0:
            scale = room_h / plate_h_fit
            plate_h_fit *= scale
            plate_w_fit *= scale
        plate_top = (float(box["bottom"]) + room_top) / 2.0 + plate_h_fit / 2.0
        plate_bottom = plate_top - plate_h_fit
        plate_w = plate_w_fit
        plate_h = plate_h_fit
    else:
        plate_bottom = plate_top - plate_h
    card_top = title_top - 0.04
    card_bottom = card_top - chosen_h
    return {
        "size": chosen_size,
        "body_size": body_size,
        "line_height": line_h_units,
        "floor": floor,
        "portrait_bands": False,
        "headline": {
            "top": card_top,
            "bottom": card_top - _offline_block_height(1, chosen_size, px_per_unit),
        },
        "body": {
            "top": card_bottom + 0.2,
            "bottom": card_bottom,
        },
        "card": {
            "left": float(box["left"]),
            "right": float(box["right"]),
            "top": card_top,
            "bottom": card_bottom,
            "height": chosen_h,
        },
        "plate": {
            "width": plate_w,
            "height": plate_h,
            "top": plate_top,
            "bottom": plate_bottom,
        },
        "safe": box,
        "collide_kept_plate": collide,
    }


def _estimate_portrait_card_bands(
    cards: list[Any],
    box: dict[str, Any],
    latin: str,
    cjk: str,
    cap_px: float,
    px_per_unit: float,
    floor: float,
    plate_w: float,
    plate_h: float,
) -> dict[str, Any]:
    title_top = float(box["top"])
    bot = float(box["bottom"])
    safe_h = max(0.8, title_top - bot)
    min_plate = 1.0
    chosen_size = 54
    body_size = 48
    head_h = 0.0
    body_h = 0.0
    line_h_units = 0.0
    floor_ok_size = None

    def _portrait_heights(size: int, body_size: int) -> tuple[bool, float, float]:
        worst_head = 0.0
        worst_body = 0.0
        line_h_units = (size * 3.20) / px_per_unit
        body_line = (body_size * 3.20) / px_per_unit
        fits = line_h_units + 1e-3 >= floor and body_line + 1e-3 >= floor * 0.92
        for card in cards:
            if not isinstance(card, dict):
                continue
            # Bold headlines measure a little wider than the offline regular face.
            head_lines = _wrap_card_lines_offline(str(card.get("headline") or ""), size, cap_px * 0.94, latin, cjk)
            body_text = str(card.get("body") or "").strip()
            body_lines = _wrap_card_body_lines_offline(body_text, body_size, cap_px, latin, cjk) if body_text else []
            worst_head = max(worst_head, _offline_block_height(len(head_lines) or 1, size, px_per_unit, portrait=True))
            if body_lines:
                body_buff = 0.04 if len(body_lines) > 1 and (
                    "\n" in body_text or body_text.lstrip().startswith(("•", "-", "–", "*"))
                ) else 0.08
                worst_body = max(
                    worst_body,
                    _offline_block_height(
                        len(body_lines), body_size, px_per_unit, portrait=True, buff=body_buff
                    ),
                )
        return fits, worst_head, worst_body

    # Headline size follows the previous body and padding budget. The smaller
    # portrait body is applied afterward so the saved height stays in the band.
    for size in range(54, 15, -2):
        legacy_body = max(16, size - 6)
        fits, worst_head, worst_body = _portrait_heights(size, legacy_body)
        # Short keyword bodies must not buy a larger headline.
        worst_body = max(
            worst_body,
            _offline_block_height(2, legacy_body, px_per_unit, portrait=True),
        )
        chosen_size = size
        head_h = worst_head
        line_h_units = (size * 3.20) / px_per_unit
        if fits and floor_ok_size is None:
            floor_ok_size = size
        budget = worst_head + worst_body + 0.32 + min_plate + 0.08
        if fits and budget <= safe_h + 0.02:
            break
        if not fits:
            if floor_ok_size is not None:
                chosen_size = floor_ok_size
                line_h_units = (chosen_size * 3.20) / px_per_unit
            break
    def _portrait_body_size(head_size: int) -> int:
        body_size = 20
        while body_size + 2 < head_size:
            body_fits, _head_h, _body_h = _portrait_heights(head_size, body_size)
            if body_fits:
                return body_size
            body_size += 2
        return max(16, head_size - 2)

    body_size = _portrait_body_size(chosen_size)
    target_band = max(1.0, safe_h * 0.52)
    while chosen_size > 32:
        body_size = _portrait_body_size(chosen_size)
        body_fits, head_h, body_h = _portrait_heights(chosen_size, body_size)
        band = safe_h - head_h - body_h - 0.12 - 0.02
        if body_fits and band + 1e-3 >= target_band:
            break
        chosen_size -= 2
        line_h_units = (chosen_size * 3.20) / px_per_unit

    def _short_headlines_fit_one_line(size: int) -> bool:
        # Offline faces run narrow. Scale the portrait headline cap so a short
        # title wraps on the same sizes the Manim card uses.
        head_cap = (cap_px * 0.94) / 3.70
        for card in cards:
            if not isinstance(card, dict):
                continue
            headline = str(card.get("headline") or "").strip() or " "
            floor_lines = _wrap_card_lines_offline(headline, 32, head_cap, latin, cjk)
            if len(floor_lines) > 1:
                continue
            if len(_wrap_card_lines_offline(headline, size, head_cap, latin, cjk)) > 1:
                return False
        return True

    while chosen_size > 32:
        if _short_headlines_fit_one_line(chosen_size):
            break
        chosen_size -= 2
        line_h_units = (chosen_size * 3.20) / px_per_unit
    body_size = _portrait_body_size(chosen_size)
    _fits, head_h, body_h = _portrait_heights(chosen_size, body_size)
    headline_top = title_top - 0.01
    headline_bottom = headline_top - head_h
    body_bottom = bot + 0.01
    body_top = body_bottom + body_h
    gap = 0.06
    band_top = headline_bottom - gap
    band_bot = (body_top + gap) if body_h > 0 else (bot + gap)
    if band_top - band_bot < 0.4:
        band_top = headline_bottom - 0.08
        band_bot = (body_top + 0.08) if body_h > 0 else (bot + 0.08)
    room_w = float(box["safe_width"]) * 0.92
    room_h = max(0.4, band_top - band_bot)
    plate_w_fit, plate_h_fit = _contain_fit_plate(plate_w, plate_h, room_w, room_h)
    plate_mid = (band_bot + band_top) / 2.0
    plate_top = plate_mid + plate_h_fit / 2.0
    plate_bottom = plate_mid - plate_h_fit / 2.0
    card_top = headline_top
    card_bottom = body_bottom if body_h > 0 else headline_bottom
    return {
        "size": chosen_size,
        "body_size": body_size,
        "line_height": line_h_units,
        "floor": floor,
        "portrait_bands": True,
        "headline": {
            "top": headline_top,
            "bottom": headline_bottom,
            "height": head_h,
        },
        "body": {
            "top": body_top,
            "bottom": body_bottom,
            "height": body_h,
        },
        "card": {
            "left": float(box["left"]),
            "right": float(box["right"]),
            "top": card_top,
            "bottom": card_bottom,
            "height": card_top - card_bottom,
        },
        "plate": {
            "width": plate_w_fit,
            "height": plate_h_fit,
            "top": plate_top,
            "bottom": plate_bottom,
        },
        "safe": box,
        "collide_kept_plate": False,
        "band_top": band_top,
        "band_bot": band_bot,
    }


def _svg_reveal_card_clearance(
    spec: dict[str, Any],
    labels: dict[str, Any],
    box: dict[str, Any],
    where: str,
) -> list[str]:
    problems: list[str] = []
    raw_cards = labels.get("cards")
    cards: list[Any] = raw_cards if isinstance(raw_cards, list) else []
    if not cards:
        problems.append(f"{where}: svg_reveal cards are missing from the scene labels.")
        return problems
    plate_w, plate_h = _svg_reveal_extent(spec, labels, (int(box["width"]), int(box["height"])))
    layout = estimate_svg_card_layout(labels, (int(box["width"]), int(box["height"])), plate_w, plate_h)
    card = layout["card"]
    plate = layout["plate"]
    headline = layout.get("headline") or {}
    body = layout.get("body") or {}
    if card["top"] > float(box["top"]) + 0.02:
        problems.append(f"{where}: svg_reveal card text sits above the caption-safe top.")
    if card["bottom"] < float(box["bottom"]) - 0.02:
        problems.append(f"{where}: svg_reveal card text enters the caption band.")
    if card["left"] < float(box["left"]) - 0.02 or card["right"] > float(box["right"]) + 0.02:
        problems.append(f"{where}: svg_reveal card text exceeds the caption-safe width.")
    if float(layout.get("line_height") or 0.0) + 1e-3 < float(layout.get("floor") or 0.0):
        problems.append(f"{where}: svg_reveal card headline is below the readable title floor.")
    if layout.get("portrait_bands"):
        if float(headline.get("bottom") or 0.0) <= float(plate["top"]) + 0.02:
            problems.append(f"{where}: svg_reveal headline overlaps the SVG plate.")
        if float(body.get("height") or 0.0) > 0 and float(plate["bottom"]) <= float(body.get("top") or 0.0) + 0.02:
            problems.append(f"{where}: svg_reveal body overlaps the SVG plate.")
        if float(body.get("height") or 0.0) > 0 and float(body.get("bottom") or 0.0) < float(box["bottom"]) - 0.02:
            problems.append(f"{where}: svg_reveal body enters the caption band.")
        if float(headline.get("top") or 0.0) > float(box["top"]) + 0.02:
            problems.append(f"{where}: svg_reveal headline sits above the caption-safe top.")
    elif card["bottom"] < plate["top"] + 0.04 and card["top"] > plate["bottom"]:
        problems.append(f"{where}: svg_reveal card text overlaps the SVG plate.")
    if plate["bottom"] < float(box["bottom"]) - 0.02:
        problems.append(f"{where}: svg_reveal plate enters the caption band.")
    if plate["top"] > float(box["top"]) + 0.02:
        problems.append(f"{where}: svg_reveal plate sits above the caption-safe top.")
    return problems


def _svg_reveal_extent(params: dict[str, Any], labels: dict[str, Any], frame: tuple[int, int] | list[int]) -> tuple[float, float]:
    """Contain-fit the SVG viewBox into the caption-safe box, with title clearance."""
    _prepare_sys_path()
    box = frame_geometry(frame)
    view_w = float(_pick(params, labels, "view_width", 220) or 220)
    view_h = float(_pick(params, labels, "view_height", 250) or 250)
    svg_rel = str(_pick(params, labels, "svg", "") or "")
    if svg_rel:
        try:
            from scene_registry.scenes_svg import parse_svg_document, resolve_svg_path, svg_viewbox_size

            resolved, _normalized, problems = resolve_svg_path(svg_rel)
            if resolved is not None and not problems:
                root, xml_problems, _ids, _draw = parse_svg_document(resolved)
                if root is not None and not xml_problems:
                    view_w, view_h = svg_viewbox_size(root)
        except Exception:
            pass
    if view_w <= 0:
        view_w = 1.0
    if view_h <= 0:
        view_h = 1.0
    safe_w = float(box["safe_width"]) * 0.92
    safe_h = float(box["safe_height"])
    title = str(_pick(params, labels, "title", "") or "").strip()
    cards = labels.get("cards") if isinstance(labels.get("cards"), list) else params.get("cards")
    if title or cards:
        # Title sits in the top band, matching _shape_title clearance.
        safe_h = max(0.6, safe_h - 0.85)
    aspect = view_w / view_h
    height = safe_h * 0.92
    width = height * aspect
    if width > safe_w > 0:
        width = safe_w
        height = width / aspect if aspect else height
    return (max(width, 0.4), max(height, 0.4))


def estimate_scene_extent(spec: dict[str, Any], frame: tuple[int, int] | list[int]) -> tuple[float, float]:
    """Conservative picture size in Manim units for one scene spec and frame."""
    _prepare_sys_path()
    from scene_registry import group_columns, ordinal_columns, track_columns

    width, height = _as_frame(frame)
    portrait = height > width
    scene = str((spec or {}).get("scene") or "")
    raw_labels = spec.get("labels") if isinstance(spec, dict) else None
    labels: dict[str, Any] = raw_labels if isinstance(raw_labels, dict) else {}
    params: dict[str, Any] = spec if isinstance(spec, dict) else {}

    if scene == "count_objects":
        count = _as_int(_pick(params, labels, "count"), 0)
        mode = str(_pick(params, labels, "mode", "count") or "count")
        return _count_objects_extent(count, mode)
    if scene == "number_blocks":
        count = _as_int(_pick(params, labels, "count"), 0)
        return _number_blocks_extent(count, portrait)
    if scene == "number_track":
        low = _as_int(_pick(params, labels, "low"), 0)
        high = _as_int(_pick(params, labels, "high"), 20)
        span = max(1, high - low + 1)
        cols = track_columns(span, width, height)
        rows = max(1, (span + cols - 1) // cols)
        cell = 0.46
        return (cols * cell + 0.8, rows * cell + 1.6)
    if scene == "ordinal_row":
        n = _as_int(_pick(params, labels, "n"), 1)
        cols = ordinal_columns(n, width, height, one_row=bool(_pick(params, labels, "one_row")))
        rows = max(1, (n + cols - 1) // cols)
        return (cols * 0.7 + 0.6, rows * 0.9 + 1.4)
    if scene == "equal_groups":
        boxes = _as_int(_pick(params, labels, "groups"), 1)
        size = _as_int(_pick(params, labels, "each"), 1)
        cols = group_columns(boxes, size, portrait)
        rows = max(1, (boxes + cols - 1) // cols)
        return (cols * 1.4 + 0.6, rows * 1.6 + 1.2)
    if scene == "shape_line":
        part = str(_pick(params, labels, "part", "marks") or "marks")
        n = _as_int(_pick(params, labels, "n"), 3)
        return _shape_line_extent(part, n, portrait)
    if scene == "ten_and_ones":
        count = _as_int(_pick(params, labels, "count"), 10)
        if count >= 20 and portrait:
            return (3.2, 5.4)
        if count >= 20:
            return (7.2, 3.2)
        extras = max(0, count - 10)
        if portrait and extras:
            return (3.4, 4.6)
        return (4.8 + 0.72 * extras, 3.2)
    if scene == "lesson_takeaway":
        from .takeaway import takeaway_grid

        n = 3
        cues = labels.get("cues") or params.get("cues")
        if isinstance(cues, list) and cues:
            n = len(cues)
        grid = takeaway_grid(width, height, n)
        safe_w = float(grid["right"]) - float(grid["left"])
        rows_h = float(grid["rows_top"]) - float(grid["rows_bottom"])
        return (safe_w, rows_h + float(grid["heading_h"]))
    if scene == "lesson_hook":
        return (3.6, 3.2) if portrait else (5.0, 3.0)
    if scene == "one_ten":
        return _board_extent(portrait, (5.0, 3.2), (3.2, 4.0))
    if scene == "make_ten":
        b = _as_int(_pick(params, labels, "b"), 4)
        if portrait:
            return (3.4, 4.4 + 0.2 * max(0, b - 4))
        return (6.2, 3.4)
    if scene == "pair_counters":
        n = _as_int(_pick(params, labels, "n"), 8)
        slots = max(1, (n + 1) // 2)
        if portrait:
            cols = min(3, slots)
            rows = max(1, (slots + cols - 1) // cols)
            return (3.4, 1.3 * rows + 1.8)
        cols = min(5, slots)
        rows = max(1, (slots + cols - 1) // cols)
        return (1.6 * cols + 1.2, 1.4 * rows + 1.8)
    if scene == "part_whole":
        return _board_extent(portrait, (7.2, 3.4), (3.4, 4.6))
    if scene == "estimate_group":
        count = _as_int(_pick(params, labels, "count"), 23)
        if portrait:
            return (3.5, 4.2 + (0.4 if count >= 20 else 0.0))
        return (7.2, 3.4)
    if scene == "row_match":
        return _board_extent(portrait, (8.0, 3.2), (3.5, 4.2))
    if scene == "place_sum":
        return _board_extent(portrait, (7.6, 3.6), (3.5, 4.6))
    if scene in {"column_calc", "column_mul", "column_div"}:
        return _board_extent(portrait, (6.2, 4.2), (3.4, 5.0))
    if scene == "fraction_model":
        mode = str(_pick(params, labels, "mode", "mark") or "mark")
        if mode in {"overlay", "compare", "set"}:
            return _board_extent(portrait, (6.6, 4.0), (3.5, 5.2))
        return _board_extent(portrait, (6.8, 3.6), (3.5, 4.8))
    if scene == "mixed_calc":
        # Compare stacks two readings in 9:16. Other modes keep three short rows.
        mode = str(_pick(params, labels, "mode", "") or "")
        if mode == "compare":
            return _board_extent(portrait, (6.4, 3.6), (3.5, 4.8))
        return _board_extent(portrait, (6.2, 4.2), (3.4, 4.6))
    if scene == "share_groups":
        groups = _as_int(_pick(params, labels, "groups"), 2)
        if portrait:
            return (3.5, min(5.4, 1.4 * max(groups, 2) + 2.0))
        return (1.6 * max(groups, 2) + 2.4, 3.6)
    if scene == "flat_shape":
        part = str(_pick(params, labels, "part", "one") or "one")
        items = _as_list(_pick(params, labels, "items", []))
        return _flat_shape_extent(part, items, portrait)
    if scene == "shape_join":
        # Portrait separates the pieces vertically. Landscape keeps left/right.
        return (2.6, 3.4) if portrait else (4.0, 2.4)
    if scene == "solid_shape":
        part = str(_pick(params, labels, "part", "pair") or "pair")
        items = _as_list(_pick(params, labels, "items", []))
        return _solid_shape_extent(part, items, portrait)
    if scene == "solid_faces":
        items = _as_list(_pick(params, labels, "items", []))
        if portrait and len(items) > 1:
            return (3.4, 5.2)
        return _board_extent(portrait, (7.0, 3.4), (3.4, 4.2))
    if scene == "shape_angle":
        return _board_extent(portrait, (7.2, 3.6), (3.4, 4.6))
    if scene == "shape_perp":
        return _board_extent(portrait, (6.4, 3.6), (3.4, 4.4))
    if scene == "parallel_quad":
        return _board_extent(portrait, (6.8, 3.8), (3.4, 4.8))
    if scene == "triangle_check":
        return _board_extent(portrait, (6.8, 4.0), (3.4, 5.0))
    if scene == "shape_distance":
        return _board_extent(portrait, (6.4, 3.6), (3.4, 4.4))
    if scene == "shape_compass":
        return _board_extent(portrait, (6.8, 3.8), (3.4, 4.6))
    if scene == "object_place":
        layout = str(_pick(params, labels, "layout", "row") or "row")
        items = _as_list(_pick(params, labels, "items", []))
        return _object_place_extent(layout, items, portrait)
    if scene == "measure_line":
        mode = str(_pick(params, labels, "mode", "") or "")
        if mode in {"kilometre", "millimetre"}:
            return _board_extent(portrait, (8.0, 3.8), (3.5, 5.0))
        return _board_extent(portrait, (8.0, 3.4), (3.5, 4.4))
    if scene == "coin_row":
        return _board_extent(portrait, (8.0, 3.2), (3.5, 4.2))
    if scene == "money_change":
        return _board_extent(portrait, (7.5, 3.4), (3.5, 4.4))
    if scene == "note_value":
        part = str(_pick(params, labels, "part", "") or "")
        if part == "tray":
            return (3.5, 5.0) if portrait else (9.0, 4.8)
        return _board_extent(portrait, (8.0, 3.6), (3.5, 4.6))
    if scene == "capacity_jug":
        mode = str(_pick(params, labels, "mode", "") or "")
        if mode in {"litres", "scale", "records"}:
            return _board_extent(portrait, (8.0, 5.0), (3.5, 5.8))
        return _board_extent(portrait, (8.0, 4.6), (3.5, 5.4))
    if scene == "weight_scale":
        mode = str(_pick(params, labels, "mode", "") or "")
        if mode in {"grams", "scales", "records"}:
            return _board_extent(portrait, (8.0, 5.2), (3.5, 6.0))
        return _board_extent(portrait, (8.0, 5.0), (3.5, 5.8))
    if scene == "day_time":
        mode = str(_pick(params, labels, "mode", "") or "")
        if mode == "clock24":
            return _board_extent(portrait, (8.0, 5.0), (3.5, 5.8))
        if mode in {"seconds", "timing", "hours"} or (
            mode == "forward" and (
                _pick(params, labels, "meridiem", "")
                or str(_pick(params, labels, "ask", "") or "") == "start"
            )
        ):
            return _board_extent(portrait, (8.0, 4.4), (3.5, 5.2))
        return _board_extent(portrait, (8.0, 4.0), (3.5, 4.8))
    if scene == "pictogram":
        return _board_extent(portrait, (8.0, 3.6), (3.5, 4.6))
    if scene == "bar_chart":
        return _board_extent(portrait, (8.0, 5.2), (3.5, 6.2))
    if scene == "svg_reveal":
        return _svg_reveal_extent(params, labels, frame)
    # Unknown scenes are not assumed to fit.
    return (12.0, 8.0) if portrait else (16.0, 8.0)


def _speech_lines(beat: dict[str, Any], lang: str, steps: int) -> list[str]:
    suffix = {"en": "en", "zh": "zh", "zh_hk": "zh_hk"}.get(lang, "en")
    lines: list[str] = []
    for index in range(1, max(1, int(steps)) + 1):
        text = str(beat.get(f"s{index}_{suffix}") or "").strip()
        if text:
            lines.append(text)
    return lines


def _probe_beat_impl(
    beat: dict[str, Any],
    lang: str,
    frame: tuple[int, int] | list[int] | None,
    *,
    box: dict[str, Any] | None = None,
    spec_problems: list[str] | None = None,
    spec: dict[str, Any] | None = None,
    steps: int | None = None,
    max_lines: int | None = None,
) -> list[str]:
    _prepare_sys_path()
    from mux import caption_line_count, caption_pages
    from scene_registry import label_lang, scene_problems, scene_spec, step_count

    problems: list[str] = []
    if str((beat or {}).get("visual") or "") != "animated":
        return problems
    width, height = _as_frame(frame)
    lang_code = label_lang(lang)
    beat_id = str(beat.get("id") or beat.get("scene") or "?")
    where = f"{beat_id} {width}x{height} {lang_code}"

    if width <= 0 or height <= 0:
        problems.append(f"{where}: frame size must be positive.")
        return problems
    ratio = width / float(height)
    landscape = abs(ratio - 16 / 9) < 0.02
    portrait = abs(ratio - 9 / 16) < 0.02
    if not landscape and not portrait:
        problems.append(f"{where}: animated frames must be 16:9 or 9:16.")

    if box is None:
        box = frame_geometry((width, height))
    if box["caption_safe_top"] <= 0 or box["caption_safe_top"] >= height:
        problems.append(f"{where}: caption-safe top {box['caption_safe_top']} is outside the frame.")
    if box["safe_width"] <= 0.5 or box["safe_height"] <= 0.5:
        problems.append(
            f"{where}: caption-safe teaching box is too small "
            f"({box['safe_width']:.2f} x {box['safe_height']:.2f})."
        )
    if box["caption_band"] < 48:
        problems.append(f"{where}: caption band is only {box['caption_band']} px.")

    if spec_problems is None:
        spec_problems = scene_problems(beat)
    for row in spec_problems:
        problems.append(f"{where}: {row}")
    if spec_problems:
        return problems

    if spec is None:
        spec = scene_spec(beat, lang)
    raw_labels = spec.get("labels") if isinstance(spec, dict) else None
    labels: dict[str, Any] = raw_labels if isinstance(raw_labels, dict) else {}
    if not labels:
        problems.append(f"{where}: scene spec has no labels.")
    if steps is None:
        steps = step_count(beat)
    if steps < 1:
        problems.append(f"{where}: animated scene needs at least one step.")

    scene = str(spec.get("scene") or beat.get("scene") or "")
    if scene not in covered_scenes():
        problems.append(f"{where}: scene {scene!r} has no offline geometry probe.")

    est_w, est_h = estimate_scene_extent(spec, (width, height))
    scale = _fit_scale(est_w, est_h, box)
    if scale < _MIN_FIT_SCALE:
        problems.append(
            f"{where}: estimated picture {est_w:.2f}x{est_h:.2f} fits at scale "
            f"{scale:.2f}, below {_MIN_FIT_SCALE:.2f}."
        )
    if scene == "svg_reveal":
        problems.extend(_svg_reveal_clearance(spec, labels, box, where, est_w, est_h))

    if max_lines is None:
        max_lines = caption_line_count()
    for text in _speech_lines(beat, lang_code, steps):
        pages = caption_pages(text, frame_size=(width, height))
        if not pages:
            problems.append(f"{where}: caption wrap produced no cards.")
            continue
        for page in pages:
            lines = [line for line in str(page).split("\n") if line.strip()]
            if len(lines) > max_lines:
                problems.append(
                    f"{where}: caption card has {len(lines)} lines, max {max_lines}."
                )
    return problems


def probe_beat(
    beat: dict[str, Any],
    lang: str = "en",
    frame: tuple[int, int] | list[int] | None = None,
) -> list[str]:
    """Problems for one animated beat on one frame. Empty means caption-safe."""
    return _probe_beat_impl(beat, lang, frame)


def probe_lesson(
    lesson: dict[str, Any],
    frames: tuple[tuple[int, int], ...] | list[tuple[int, int]] | None = None,
    langs: tuple[str, ...] | list[str] | None = None,
) -> list[str]:
    """Problems for every animated beat on each frame and language."""
    _prepare_sys_path()
    from mux import caption_line_count
    from scene_registry import scene_problems, scene_spec, step_count

    frames = tuple(frames) if frames is not None else DEFAULT_FRAMES
    langs = tuple(langs) if langs is not None else DEFAULT_LANGS
    problems: list[str] = []
    beats = lesson.get("beats") if isinstance(lesson, dict) else None
    if not isinstance(beats, list):
        return ["lesson has no beats."]
    animated = [beat for beat in beats if isinstance(beat, dict) and beat.get("visual") == "animated"]
    if not animated:
        return problems
    max_lines = caption_line_count()
    beat_meta = [(beat, scene_problems(beat), step_count(beat)) for beat in animated]
    spec_cache: dict[tuple[int, str], dict[str, Any]] = {}
    for lang in langs:
        for idx, (beat, spec_probs, _steps) in enumerate(beat_meta):
            if not spec_probs:
                spec_cache[(idx, lang)] = scene_spec(beat, lang)
    for frame in frames:
        box = frame_geometry(frame)
        if box["safe_height"] <= 0:
            problems.append(f"{frame[0]}x{frame[1]}: caption-safe teaching height is empty.")
        for lang in langs:
            for idx, (beat, spec_probs, steps) in enumerate(beat_meta):
                problems.extend(
                    _probe_beat_impl(
                        beat,
                        lang,
                        frame,
                        box=box,
                        spec_problems=spec_probs,
                        spec=spec_cache.get((idx, lang)),
                        steps=steps,
                        max_lines=max_lines,
                    )
                )
    return problems


def probe_lesson_path(
    path: str | Path,
    frames: tuple[tuple[int, int], ...] | list[tuple[int, int]] | None = None,
    langs: tuple[str, ...] | list[str] | None = None,
) -> list[str]:
    """Load a lesson YAML and run :func:`probe_lesson`."""
    _prepare_sys_path()
    from validate import load_lesson

    lesson = load_lesson(Path(path))
    found = probe_lesson(lesson, frames=frames, langs=langs)
    lesson_id = str(lesson.get("id") or Path(path).stem)
    return [f"{lesson_id}: {row}" if not row.startswith(f"{lesson_id}:") else row for row in found]


def iter_lesson_yamls(root: Path) -> list[Path]:
    """Lesson YAML files under ``root``, skipping title-tag fixtures."""
    if root.is_file():
        return [root]
    if not root.is_dir():
        return []
    found: list[Path] = []
    for path in sorted(root.rglob("*.yaml")):
        if path.is_file() and path.name not in _SKIP_YAML:
            found.append(path)
    return found


def _iter_animated_lessons(root: Path | None = None) -> list[tuple[Path, dict[str, Any]]]:
    _prepare_sys_path()
    from validate import load_lesson

    base = Path(root) if root is not None else _repo_root() / "lessons"
    found: list[tuple[Path, dict[str, Any]]] = []
    for path in iter_lesson_yamls(base):
        try:
            raw = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if "animated" not in raw:
            continue
        try:
            lesson = load_lesson(path)
        except (OSError, ValueError):
            continue
        beats = lesson.get("beats") if isinstance(lesson, dict) else None
        if not isinstance(beats, list):
            continue
        if any(isinstance(beat, dict) and beat.get("visual") == "animated" for beat in beats):
            found.append((path, lesson))
    return found


def animated_lesson_paths(root: Path | None = None) -> list[Path]:
    """YAML paths whose beats include at least one animated scene."""
    return [path for path, _lesson in _iter_animated_lessons(root)]


def corpus_inventory(root: Path | None = None) -> dict[str, Any]:
    """Counts of animated lessons, beats, and scene names in the corpus."""
    lessons = 0
    beats = 0
    scenes: set[str] = set()
    for _path, lesson in _iter_animated_lessons(root):
        lessons += 1
        for beat in lesson.get("beats") or []:
            if isinstance(beat, dict) and beat.get("visual") == "animated":
                beats += 1
                scene = str(beat.get("scene") or "")
                if scene:
                    scenes.add(scene)
    return {"lessons": lessons, "beats": beats, "scenes": sorted(scenes)}


def probe_paths(
    paths: list[Path],
    frames: tuple[tuple[int, int], ...] | list[tuple[int, int]] | None = None,
    langs: tuple[str, ...] | list[str] | None = None,
) -> tuple[int, list[str]]:
    """Probe each YAML path. Returns ``(animated_lesson_count, problems)``."""
    _prepare_sys_path()
    from validate import load_lesson

    problems: list[str] = []
    animated = 0
    seen: set[Path] = set()
    for raw in paths:
        path = Path(raw)
        targets = iter_lesson_yamls(path) if path.is_dir() else [path]
        if path.is_file() and not targets:
            targets = [path]
        if not path.exists():
            problems.append(f"{path}: lesson path does not exist.")
            continue
        for target in targets:
            key = target.resolve()
            if key in seen:
                continue
            seen.add(key)
            try:
                lesson = load_lesson(target)
            except (OSError, ValueError) as exc:
                problems.append(f"{target}: {exc}")
                continue
            beats = lesson.get("beats") if isinstance(lesson, dict) else None
            if not isinstance(beats, list):
                continue
            if not any(isinstance(beat, dict) and beat.get("visual") == "animated" for beat in beats):
                continue
            animated += 1
            found = probe_lesson(lesson, frames=frames, langs=langs)
            lesson_id = str(lesson.get("id") or target.stem)
            problems.extend(
                f"{lesson_id}: {row}" if not row.startswith(f"{lesson_id}:") else row
                for row in found
            )
    return animated, problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m factory.anim.layout_qa",
        description="Offline 16:9 and 9:16 caption-safe probe for animated lessons.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Lesson YAML files or directories. Omit when using --all.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Sweep every animated lesson under lessons/.",
    )
    parser.add_argument(
        "--lessons-root",
        type=Path,
        default=None,
        help="Root used by --all. Defaults to <repo>/lessons.",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Print only the summary line.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _prepare_sys_path()
    parser = build_parser()
    args = parser.parse_args(argv)
    paths: list[Path] = list(args.paths)
    if args.all:
        root = Path(args.lessons_root) if args.lessons_root is not None else _repo_root() / "lessons"
        paths.append(root)
    if not paths:
        parser.error("pass --all or one or more lesson paths")
    animated, problems = probe_paths(paths)
    if not args.quiet:
        for row in problems:
            sys.stdout.write(row + "\n")
    sys.stdout.write(
        f"{animated} animated lessons, {len(problems)} layout QA violations\n"
    )
    if animated == 0 and not problems:
        sys.stdout.write("no animated lessons found\n")
        return 1
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
