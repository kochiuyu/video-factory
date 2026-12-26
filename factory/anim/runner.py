"""Render one animated clip and mux captions onto the silent movie.

Manim is imported only when a lesson actually renders a scene. The movie is
built in-process with ``scene.render()``; there is no ``manim`` CLI entrypoint
and no ``Path(__file__)`` script path.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
from pathlib import Path

from scene_registry import label_lang, scene_spec, schedule_marks, step_count

from .cache import _silent_path, cache_key, step_durations
from .fonts import _manim_version, cjk_family, latin_family, require_manim
from .scenes import _scene_types
from .spec import CREAM, frame_size

_SILENT_RENDER_LOCK = threading.Lock()


def _silent_movie_ok(path: Path) -> bool:
    """True when the silent cache is a readable movie with duration > 0."""
    from ff import probe_duration

    try:
        if not path.is_file() or path.stat().st_size < 256:
            return False
        return float(probe_duration(path)) > 0
    except (OSError, RuntimeError, ValueError):
        return False


def render_animated_clip(
    beat: dict,
    lesson: dict,
    *,
    label_lang_code: str,
    holds: list[float],
    still_idx: list[int],
    pages: list[str],
    audio: Path,
    dest: Path,
    cache_dir: Path,
    captions: bool = True,
    progress_bar: bool = True,
    frame: tuple[int, int] | None = None,
    fps: int | None = None,
    words: list | None = None,
) -> Path:
    """Render one language's moving scene and mux that language's audio onto it.

    The silent movie is cached by spec, step durations, language, frame size,
    and Manim version. Caption cards are overlaid afterwards, using the same
    holds as the slide pipeline. The output is at least as long as the audio.
    """
    from ff import probe_duration
    from mux import clip_fps

    require_manim()
    frame = frame or frame_size(lesson)
    fps = int(fps if fps is not None else clip_fps())
    n = step_count(beat)
    durs = step_durations(holds, still_idx, n)
    marks = schedule_marks(beat, durs, words)
    spec = scene_spec(beat, label_lang_code)
    key = cache_key(spec, durs, label_lang_code, frame, _manim_version(), marks)
    silent = _silent_path(cache_dir, label_lang_code, str(beat.get("id") or "beat"), key)
    if _silent_movie_ok(silent):
        print(f"anim: reuse {silent.name}", flush=True)
    else:
        with _SILENT_RENDER_LOCK:
            if _silent_movie_ok(silent):
                print(f"anim: reuse {silent.name}", flush=True)
            else:
                if silent.exists():
                    try:
                        silent.unlink()
                    except OSError:
                        pass
                silent.parent.mkdir(parents=True, exist_ok=True)
                print(
                    f"anim: render {beat.get('id')} {label_lang(label_lang_code)} "
                    f"{frame[0]}x{frame[1]} steps {', '.join(f'{d:.2f}s' for d in durs)}",
                    flush=True,
                )
                _render_silent(beat, spec, durs, marks, frame, fps, silent)
                silent.with_suffix(".json").write_text(
                    json.dumps(
                        {"steps": durs, "frame": list(frame), "scene": spec.get("scene"), "lang": spec.get("lang")},
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )
    audio_len = probe_duration(Path(audio))
    total = max(audio_len, sum(durs), 0.05)
    _mux(silent, Path(audio), pages if captions else [], holds if captions else [], dest, frame, fps, total, progress_bar)
    return dest


def _render_silent(beat, spec, durs, marks, frame, fps, dest: Path, media_dir=None) -> None:
    import logging

    from manim import tempconfig

    logging.getLogger("manim").setLevel(logging.ERROR)
    w, h = frame
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Manim's frame is 8 units tall. Width follows the pixel aspect.
    frame_h = 8.0
    frame_w = 8.0 * (w / h)
    partial = dest.with_name(f".{dest.name}.{os.getpid()}.{threading.get_ident()}.partial")
    owned_tmp = None
    try:
        if media_dir is None:
            owned_tmp = tempfile.TemporaryDirectory(prefix="vf-manim-")
            tmp = owned_tmp.name
        else:
            tmp = str(media_dir)
            Path(tmp).mkdir(parents=True, exist_ok=True)
        with tempconfig(
            {
                "pixel_width": int(w),
                "pixel_height": int(h),
                "frame_width": frame_w,
                "frame_height": frame_h,
                "frame_rate": int(fps),
                "background_color": CREAM,
                "media_dir": tmp,
                "output_file": "scene",
                "format": "mp4",
                "write_to_movie": True,
                "save_last_frame": False,
                "disable_caching": True,
                "preview": False,
                "progress_bar": "none",
            }
        ):
            scene = _make_scene(spec, durs, marks)
            scene.render(preview=False)
            movie = Path(scene.renderer.file_writer.movie_file_path)
        if not movie.is_file():
            found = list(Path(tmp).rglob("*.mp4"))
            if not found:
                raise RuntimeError(f"Manim did not write a movie for {beat.get('id')}")
            movie = found[0]
        shutil.copy2(movie, partial)
        if not partial.is_file() or partial.stat().st_size < 256:
            raise RuntimeError(f"Manim did not write a movie for {beat.get('id')}")
        from ff import atomic_replace

        atomic_replace(partial, dest)
    finally:
        if owned_tmp is not None:
            owned_tmp.cleanup()
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass


def _make_scene(spec: dict, durs: list[float], marks: list | None = None):
    classes = _scene_types()
    scene_name = spec.get("scene")
    cls = classes[scene_name]
    scene = cls()
    scene.vf_durations = list(durs)
    scene.vf_marks = [list(row) for row in (marks or [])]
    scene.vf_labels = spec.get("labels") or {}
    scene.vf_fonts = (latin_family(), cjk_family(str(spec.get("lang") or "en")))
    scene.vf_lang = label_lang(str(spec.get("lang") or "en"))
    raw_count = spec.get("count", None)
    scene.vf_count = int(raw_count) if raw_count is not None else 13
    scene.vf_a = int(spec.get("a") or 9)
    scene.vf_b = int(spec.get("b") or 8)
    scene.vf_mode = str(spec.get("mode") or "")
    scene.vf_n = spec.get("n")
    scene.vf_mark = spec.get("mark")
    scene.vf_direction = str(spec.get("direction") or "")
    scene.vf_low = spec.get("low")
    scene.vf_high = spec.get("high")
    scene.vf_start = spec.get("start")
    scene.vf_end = spec.get("end")
    return scene


def _write_caption_overlay(text: str, dest: Path, frame: tuple[int, int]) -> Path:
    """Paint one caption overlay with the shared mux card for this frame."""
    from mux import _caption_card

    w, h = int(frame[0]), int(frame[1])
    return _caption_card(text, dest, w, h)


def _mux(video, audio, pages, holds, dest, frame, fps, total, progress_bar: bool) -> None:
    from ff import atomic_replace, check_call
    from mux import CLIP_A, clip_v_args

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    w, h = int(frame[0]), int(frame[1])
    overlay_dir = dest.parent / f".cap-{dest.stem}"
    if overlay_dir.exists():
        shutil.rmtree(overlay_dir, ignore_errors=True)
    overlay_dir.mkdir(parents=True, exist_ok=True)
    overlays: list[Path] = []
    spans: list[tuple[float, float]] = []
    t = 0.0
    for i, (page, hold) in enumerate(zip(pages, holds)):
        hold = max(float(hold), 0.0)
        start, end = t, t + hold
        t = end
        if hold <= 0:
            continue
        png = overlay_dir / f"{i:02d}.png"
        _write_caption_overlay(page, png, (w, h))
        overlays.append(png)
        spans.append((start, end))
    cmd: list[str] = ["-y", "-i", str(video), "-i", str(audio)]
    for png in overlays:
        cmd += ["-loop", "1", "-i", str(png)]
    pad = max(total, 0.05) + 1.0
    parts = [
        f"[0:v]scale={w}:{h}:flags=bicubic,fps={int(fps)},setsar=1,format=yuv420p,"
        f"tpad=stop_mode=clone:stop_duration={pad:.3f}[base]"
    ]
    current = "base"
    for i, (start, end) in enumerate(spans):
        parts.append(f"[{i + 2}:v]format=rgba[ov{i}]")
        nxt = f"c{i}"
        parts.append(
            f"[{current}][ov{i}]overlay=0:0:enable='between(t,{start:.3f},{end:.3f})'[{nxt}]"
        )
        current = nxt
    if progress_bar and total > 0:
        parts.append(f"color=c=0xC4A35A@0.28:s={w}x8:d={total + 1:.3f},format=rgba[rail]")
        parts.append(f"color=c=0xC4A35A:s={w}x8:d={total + 1:.3f},format=rgba[gold]")
        parts.append(f"[{current}][rail]overlay=0:0[vrail]")
        parts.append(f"[vrail][gold]overlay=x='-{w}+{w}*t/{total:.3f}':y=0[vout]")
        vout = "vout"
    else:
        parts.append(f"[{current}]format=yuv420p[vout]")
        vout = "vout"
    tmp = dest.with_suffix(".tmp.mp4")
    cmd += [
        "-filter_complex",
        ";".join(parts),
        "-map",
        f"[{vout}]",
        "-map",
        "1:a:0",
        "-af",
        f"aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur={total:.3f}",
        *clip_v_args(),
        *CLIP_A,
        "-t",
        f"{total:.3f}",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    try:
        check_call(cmd, timeout=300)
        atomic_replace(tmp, dest)
    finally:
        shutil.rmtree(overlay_dir, ignore_errors=True)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass

