"""Windows-safe handle cleanup, probe timeouts, and worker defaults."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import yaml
from PIL import Image, ImageDraw

import build
import cover
import diagnose
import ff
import focus_preview
import glyphs
import paths
import pdfexport
from mux import _caption_card
from preview import _preview_workers
from slides import render_beat
from slides.fit import measure_landscape_fit
from slides.pipeline import _paint_one, _slide_workers
from theme import load_theme
from validate import load_lesson


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "factory" / "fixtures" / "still_image.yaml"
STILL_IMAGE = ROOT / "factory" / "fixtures" / "still_image.png"

LESSON = {
    "id": "HYGIENE-SLIDE",
    "title_en": "Mean",
    "title_zh": "均值",
    "beats": [{
        "id": "hook",
        "visual": "title_card",
        "seconds": 8,
        "kicker_en": "STAT",
        "title_en": "What the mean keeps",
        "title_zh": "平均数留下什么",
        "en": "The mean is a balance point.",
        "zh": "平均数是平衡点。",
    }],
}


def _closed(image: Image.Image) -> bool:
    try:
        image.load()
    except ValueError:
        return True
    return False


def _deprecation_messages(caught) -> list[str]:
    hits = []
    for item in caught:
        if issubclass(item.category, DeprecationWarning) and "getdata" in str(item.message):
            hits.append(str(item.message))
    return hits


class PixelHelperTests(unittest.TestCase):
    def test_image_pixels_prefers_flattened_data_and_falls_back(self) -> None:
        img = Image.new("RGB", (2, 1), (10, 20, 30))
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                pixels = list(paths.image_pixels(img))
            self.assertEqual(pixels, [(10, 20, 30), (10, 20, 30)])
            self.assertEqual(_deprecation_messages(caught), [])
        finally:
            img.close()

        class Legacy:
            def getdata(self):
                return [(1, 2, 3)]

        self.assertEqual(list(paths.image_pixels(Legacy())), [(1, 2, 3)])


class PaintHandleTests(unittest.TestCase):
    def test_paint_fit_cover_and_probes_close_images_without_getdata_warnings(self) -> None:
        theme = load_theme(None)
        opened: list[Image.Image] = []
        real_new = Image.new
        real_open = Image.open

        def track_new(*args, **kwargs):
            image = real_new(*args, **kwargs)
            opened.append(image)
            return image

        def track_open(*args, **kwargs):
            image = real_open(*args, **kwargs)
            opened.append(image)
            return image

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            slide_path = root / "slides" / "01_hook.png"
            cover_yaml = root / "lesson.yaml"
            cover_yaml.write_text(yaml.safe_dump(LESSON, allow_unicode=True), encoding="utf-8")
            cover_png = root / "covers" / "cover.png"
            glyphs._missing_ink.cache_clear()
            glyphs._font.cache_clear()
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                with patch("PIL.Image.new", side_effect=track_new), patch("PIL.Image.open", side_effect=track_open):
                    path, err = _paint_one((
                        LESSON["beats"][0], LESSON, 1, 1, "en", theme, slide_path, None, None,
                    ))
                    self.assertIsNone(err, err)
                    self.assertTrue(path.is_file())
                    measure_landscape_fit(LESSON, theme, "en")
                    written = cover.write_cover(cover_yaml, "en", "en", cover_png)
                    self.assertTrue(written.is_file())
                    latin = paths.bundled_latin()
                    self.assertTrue(latin)
                    self.assertTrue(paths._renders_latin(latin))
                    self.assertTrue(glyphs.paints(latin, "A"))
                    self.assertTrue(glyphs._missing_ink(latin))
            self.assertEqual(_deprecation_messages(caught), [])
            leaked = [image for image in opened if not _closed(image)]
            self.assertEqual(leaked, [], f"{len(leaked)} PIL image(s) stayed open")
            self.assertTrue(slide_path.is_file())
            self.assertTrue(cover_png.is_file())
            self.assertTrue(FIXTURE.is_file())

    def test_caption_card_probe_image_is_closed(self) -> None:
        from mux import _caption_card

        opened: list[Image.Image] = []
        real_new = Image.new

        def track_new(*args, **kwargs):
            image = real_new(*args, **kwargs)
            opened.append(image)
            return image

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "card.png"
            with patch("PIL.Image.new", side_effect=track_new):
                _caption_card("Mean", dest)
            self.assertTrue(dest.is_file())
            leaked = [image for image in opened if not _closed(image)]
            self.assertEqual(leaked, [])

    def test_diagnose_probe_png_is_written_and_closed_before_unlink(self) -> None:
        opened: list[Image.Image] = []
        real_new = Image.new

        def track_new(*args, **kwargs):
            image = real_new(*args, **kwargs)
            opened.append(image)
            return image

        lesson = {
            "id": "ONE",
            "title_en": "Mean",
            "title_zh": "均值",
            "beats": [{
                "id": "hook",
                "visual": "title_card",
                "seconds": 8,
                "title_en": "Mean",
                "title_zh": "均值",
                "en": "A balance point.",
                "zh": "平衡点。",
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lessons = root / "lessons"
            nested = lessons / "STAT" / "ONE.yaml"
            nested.parent.mkdir(parents=True)
            nested.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            out_dir = root / "out"
            probe = out_dir / "cjk_probe.png"
            with patch.object(diagnose, "LESSONS", lessons), patch.dict(
                os.environ, {"VF_OUT": str(out_dir)},
            ), patch("PIL.Image.new", side_effect=track_new), redirect_stdout(io.StringIO()):
                diagnose.main()
            self.assertTrue(probe.is_file())
            leaked = [image for image in opened if not _closed(image)]
            self.assertEqual(leaked, [], f"{len(leaked)} PIL image(s) stayed open")
            probe.unlink()
            self.assertFalse(probe.exists())


class PdfAndFocusHandleTests(unittest.TestCase):
    def _save_closed(self, image: Image.Image, path: Path) -> None:
        try:
            image.save(path)
        finally:
            image.close()

    def test_to_rgb_closes_opened_file_and_keeps_pixels(self) -> None:
        opened: list[Image.Image] = []
        real_open = Image.open

        def track_open(*args, **kwargs):
            image = real_open(*args, **kwargs)
            opened.append(image)
            return image

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rgba_path = root / "rgba.png"
            rgb_path = root / "rgb.png"
            self._save_closed(Image.new("RGBA", (6, 4), (10, 20, 30, 128)), rgba_path)
            self._save_closed(Image.new("RGB", (6, 4), (40, 50, 60)), rgb_path)
            for path in (rgba_path, rgb_path):
                opened.clear()
                source = Image.open(path)
                try:
                    expected = source.convert("RGB")
                finally:
                    source.close()
                try:
                    with patch("PIL.Image.open", side_effect=track_open):
                        got = pdfexport._to_rgb(path)
                    try:
                        self.assertEqual(got.mode, "RGB")
                        self.assertEqual(got.size, expected.size)
                        self.assertEqual(got.tobytes(), expected.tobytes())
                        leaked = [image for image in opened if not _closed(image)]
                        self.assertEqual(leaked, [], f"{path.name} left {len(leaked)} handle(s) open")
                    finally:
                        got.close()
                finally:
                    expected.close()
                path.unlink()

    def test_stamp_caption_closes_slide_and_bar_handles(self) -> None:
        opened: list[Image.Image] = []
        real_open = Image.open

        def track_open(*args, **kwargs):
            image = real_open(*args, **kwargs)
            opened.append(image)
            return image

        source = Image.new("RGB", (1920, 1080), (247, 244, 238))
        stamped = None
        expected = None
        try:
            with patch("PIL.Image.open", side_effect=track_open):
                stamped = focus_preview.stamp_caption(source, "Mean")
            leaked = [image for image in opened if not _closed(image)]
            self.assertEqual(leaked, [], f"{len(leaked)} PIL image(s) stayed open")
            self.assertGreaterEqual(len(opened), 2)
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                slide = root / "slide.png"
                bar = root / "bar.png"
                self._save_closed(source.convert("RGB"), slide)
                _caption_card("Mean", bar)
                opened_slide = Image.open(slide)
                opened_bar = Image.open(bar)
                try:
                    base = opened_slide.convert("RGBA")
                    overlay = opened_bar.convert("RGBA")
                    try:
                        base.paste(overlay, (0, 0), overlay)
                        expected = base.convert("RGB")
                    finally:
                        overlay.close()
                        base.close()
                finally:
                    opened_slide.close()
                    opened_bar.close()
                self.assertEqual(stamped.mode, "RGB")
                self.assertEqual(stamped.size, expected.size)
                self.assertEqual(stamped.tobytes(), expected.tobytes())
                slide.unlink()
                bar.unlink()
        finally:
            source.close()
            if stamped is not None:
                stamped.close()
            if expected is not None:
                expected.close()


class StillImageHandleTests(unittest.TestCase):
    def test_still_image_paint_closes_buffers_and_keeps_pixels(self) -> None:
        opened: list[Image.Image] = []
        real_new = Image.new
        real_open = Image.open

        def track_new(*args, **kwargs):
            image = real_new(*args, **kwargs)
            opened.append(image)
            return image

        def track_open(*args, **kwargs):
            image = real_open(*args, **kwargs)
            opened.append(image)
            return image

        canvas = None
        reference = None
        with tempfile.TemporaryDirectory(dir=ROOT / "factory" / "fixtures") as tmp:
            root = Path(tmp)
            yaml_path = root / "still_image.yaml"
            image_path = root / "still_image.png"
            shutil.copyfile(FIXTURE, yaml_path)
            shutil.copyfile(STILL_IMAGE, image_path)
            lesson = load_lesson(yaml_path)
            lesson["_yaml"] = str(yaml_path)
            theme = load_theme("cuhk-navy")
            try:
                reference = render_beat(
                    lesson["beats"][0], lesson, 1, 1, "en", theme,
                )
                with patch("PIL.Image.new", side_effect=track_new), patch(
                    "PIL.Image.open", side_effect=track_open,
                ):
                    canvas = render_beat(
                        lesson["beats"][0], lesson, 1, 1, "en", theme,
                    )
                leaked = [
                    image for image in opened
                    if image is not canvas and not _closed(image)
                ]
                self.assertEqual(leaked, [], f"{len(leaked)} PIL image(s) stayed open")
                self.assertIsNotNone(canvas)
                self.assertFalse(_closed(canvas))
                self.assertEqual(canvas.mode, reference.mode)
                self.assertEqual(canvas.size, reference.size)
                self.assertEqual(canvas.tobytes(), reference.tobytes())
            finally:
                if canvas is not None:
                    canvas.close()
                if reference is not None:
                    reference.close()
                for image in opened:
                    if not _closed(image):
                        image.close()
            yaml_path.unlink()
            image_path.unlink()


def _measure_punct_frac(ch: str) -> tuple[float, float]:
    from slides.typography import font_for_char

    size = 200
    font = font_for_char(ch, size, True)
    img = Image.new("L", (size + 24, size + 48), 255)
    try:
        ImageDraw.Draw(img).text((8, 8), ch, font=font, fill=0)
        px = img.load()
        cols = [x for x in range(size + 24) if any(px[x, y] < 180 for y in range(size + 48))]
        return (0.0, 1.0) if not cols else ((cols[0] - 8) / size, (cols[-1] - 8) / size)
    finally:
        img.close()


class WhatisPunctHandleTests(unittest.TestCase):
    def test_punct_frac_closes_probe_and_keeps_cached_fractions(self) -> None:
        from slides import _PUNCT_FRAC, _punct_frac

        mark = "，"
        opened: list[Image.Image] = []
        real_new = Image.new
        previous = dict(_PUNCT_FRAC)

        def track_new(*args, **kwargs):
            image = real_new(*args, **kwargs)
            opened.append(image)
            return image

        try:
            _PUNCT_FRAC.pop(mark, None)
            expected = _measure_punct_frac(mark)
            with patch("PIL.Image.new", side_effect=track_new):
                got = _punct_frac(mark)
                cached = _punct_frac(mark)
            self.assertEqual(got, expected)
            self.assertEqual(cached, expected)
            self.assertEqual(_PUNCT_FRAC.get(mark), expected)
            probes = [image for image in opened if image.mode == "L" and image.size == (224, 248)]
            self.assertEqual(len(probes), 1)
            leaked = [image for image in opened if not _closed(image)]
            self.assertEqual(leaked, [], f"{len(leaked)} PIL image(s) stayed open")
        finally:
            _PUNCT_FRAC.clear()
            _PUNCT_FRAC.update(previous)
            for image in opened:
                if not _closed(image):
                    image.close()

    def test_punct_frac_closes_probe_when_measurement_raises(self) -> None:
        from slides import _PUNCT_FRAC, _punct_frac

        mark = "。"
        opened: list[Image.Image] = []
        real_new = Image.new
        previous = dict(_PUNCT_FRAC)

        def track_new(*args, **kwargs):
            image = real_new(*args, **kwargs)
            opened.append(image)
            return image

        def probe_closed(image: Image.Image) -> bool:
            try:
                real_load(image)
            except ValueError:
                return True
            return False

        def boom_load(image, *args, **kwargs):
            if image.mode == "L" and image.size == (224, 248):
                raise RuntimeError("punct measure failed")
            return real_load(image, *args, **kwargs)

        real_load = Image.Image.load
        try:
            _PUNCT_FRAC.pop(mark, None)
            with patch("PIL.Image.new", side_effect=track_new), patch(
                "PIL.Image.Image.load", boom_load,
            ):
                with self.assertRaises(RuntimeError):
                    _punct_frac(mark)
            self.assertNotIn(mark, _PUNCT_FRAC)
            probes = [image for image in opened if image.mode == "L" and image.size == (224, 248)]
            self.assertEqual(len(probes), 1)
            leaked = [image for image in probes if not probe_closed(image)]
            self.assertEqual(leaked, [], f"{len(leaked)} PIL image(s) stayed open")
        finally:
            _PUNCT_FRAC.clear()
            _PUNCT_FRAC.update(previous)
            for image in opened:
                if not probe_closed(image):
                    image.close()

    def test_whatis_paint_closes_punct_probe_and_keeps_pixels(self) -> None:
        from slides import _PUNCT_FRAC, render_beat

        lesson = load_lesson(ROOT / "lessons" / "LAE-W" / "LAE-W-T01-LAE.yaml")
        beat = next(item for item in lesson["beats"] if item.get("visual") == "whatis_definition")
        theme = load_theme("cuhk-navy")
        opened: list[Image.Image] = []
        real_new = Image.new
        real_open = Image.open
        previous = dict(_PUNCT_FRAC)
        canvas = None
        reference = None

        def track_new(*args, **kwargs):
            image = real_new(*args, **kwargs)
            opened.append(image)
            return image

        def track_open(*args, **kwargs):
            image = real_open(*args, **kwargs)
            opened.append(image)
            return image

        try:
            _PUNCT_FRAC.clear()
            reference = render_beat(beat, lesson, 2, len(lesson["beats"]), "zh", theme)
            _PUNCT_FRAC.clear()
            with patch("PIL.Image.new", side_effect=track_new), patch(
                "PIL.Image.open", side_effect=track_open,
            ):
                canvas = render_beat(beat, lesson, 2, len(lesson["beats"]), "zh", theme)
            leaked = [
                image for image in opened
                if image is not canvas and not _closed(image)
            ]
            self.assertEqual(leaked, [], f"{len(leaked)} PIL image(s) stayed open")
            self.assertGreaterEqual(len(opened), 1)
            self.assertIsNotNone(canvas)
            self.assertFalse(_closed(canvas))
            self.assertEqual(canvas.mode, reference.mode)
            self.assertEqual(canvas.size, reference.size)
            self.assertEqual(canvas.tobytes(), reference.tobytes())
            with tempfile.TemporaryDirectory() as tmp:
                slide = Path(tmp) / "whatis.png"
                canvas.save(slide)
                canvas.close()
                canvas = None
                reference.close()
                reference = None
                self.assertTrue(slide.is_file())
                slide.unlink()
                self.assertFalse(slide.exists())
        finally:
            _PUNCT_FRAC.clear()
            _PUNCT_FRAC.update(previous)
            if canvas is not None:
                canvas.close()
            if reference is not None:
                reference.close()
            for image in opened:
                if not _closed(image):
                    image.close()


class ProbeTimeoutTests(unittest.TestCase):
    def test_probe_duration_timeout_raises_clear_error(self) -> None:
        timeout = subprocess.TimeoutExpired(cmd=["ffmpeg", "-i", "clip.mp3"], timeout=7)
        with patch.object(ff, "ffmpeg_exe", return_value="ffmpeg"), patch.object(
            ff.subprocess, "run", side_effect=timeout,
        ) as run:
            with self.assertRaises(RuntimeError) as raised:
                ff.probe_duration(Path("clip.mp3"), timeout=7)
        self.assertIn("ffmpeg timed out after 7s", str(raised.exception))
        self.assertEqual(run.call_args.kwargs.get("timeout"), 7)

    def test_probe_duration_reads_env_timeout(self) -> None:
        timeout = subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=9)
        with patch.dict(os.environ, {"VF_FFMPEG_TIMEOUT": "9"}), patch.object(
            ff, "ffmpeg_exe", return_value="ffmpeg",
        ), patch.object(ff.subprocess, "run", side_effect=timeout) as run:
            with self.assertRaises(RuntimeError) as raised:
                ff.probe_duration(Path("clip.mp3"))
        self.assertIn("ffmpeg timed out after 9s", str(raised.exception))
        self.assertEqual(run.call_args.kwargs.get("timeout"), 9)

    def test_check_call_reads_env_timeout_when_omitted(self) -> None:
        timeout = subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=9)
        with patch.dict(os.environ, {"VF_FFMPEG_TIMEOUT": "9"}), patch.object(
            ff, "ffmpeg_exe", return_value="ffmpeg",
        ), patch.object(ff.subprocess, "run", side_effect=timeout) as run:
            with self.assertRaises(RuntimeError) as raised:
                ff.check_call(["-y", "-i", "clip.mp3", "out.mp3"])
        self.assertIn("ffmpeg timed out after 9s", str(raised.exception))
        self.assertEqual(run.call_args.kwargs.get("timeout"), 9)

    def test_check_call_explicit_timeout_overrides_env(self) -> None:
        timeout = subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=7)
        with patch.dict(os.environ, {"VF_FFMPEG_TIMEOUT": "9"}), patch.object(
            ff, "ffmpeg_exe", return_value="ffmpeg",
        ), patch.object(ff.subprocess, "run", side_effect=timeout) as run:
            with self.assertRaises(RuntimeError) as raised:
                ff.check_call(["-y", "-i", "clip.mp3", "out.mp3"], timeout=7)
        self.assertIn("ffmpeg timed out after 7s", str(raised.exception))
        self.assertEqual(run.call_args.kwargs.get("timeout"), 7)

    def test_check_call_falls_back_when_env_timeout_is_invalid(self) -> None:
        timeout = subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=180)
        for raw in ("nope", "0", "-3", ""):
            with self.subTest(raw=raw), patch.dict(
                os.environ, {"VF_FFMPEG_TIMEOUT": raw},
            ), patch.object(ff, "ffmpeg_exe", return_value="ffmpeg"), patch.object(
                ff.subprocess, "run", side_effect=timeout,
            ) as run:
                with self.assertRaises(RuntimeError) as raised:
                    ff.check_call(["-y", "-i", "clip.mp3", "out.mp3"])
                self.assertIn("ffmpeg timed out after 180s", str(raised.exception))
                self.assertEqual(run.call_args.kwargs.get("timeout"), 180)

    def test_audio_ok_returns_false_for_probe_errors_and_keeps_interrupts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.mp3"
            path.write_bytes(b"x" * 300)
            with patch.object(ff, "probe_duration", side_effect=RuntimeError("bad probe")):
                self.assertFalse(ff.audio_ok(path))
            with patch.object(ff, "probe_duration", side_effect=OSError("locked")):
                self.assertFalse(ff.audio_ok(path))
            with patch.object(ff, "probe_duration", side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    ff.audio_ok(path)
            with patch.object(ff, "probe_duration", side_effect=SystemExit(2)):
                with self.assertRaises(SystemExit):
                    ff.audio_ok(path)
            with patch.object(ff, "probe_duration", side_effect=TypeError("bug")):
                with self.assertRaises(TypeError):
                    ff.audio_ok(path)


class WorkerDefaultTests(unittest.TestCase):
    def _cleared_job_env(self) -> dict[str, str]:
        env = {key: value for key, value in os.environ.items() if key not in {
            "VF_SLIDE_JOBS", "VF_PREVIEW_JOBS", "VF_CLIP_JOBS",
        }}
        return env

    def test_windows_defaults_to_one_worker_and_honors_env_override(self) -> None:
        with patch.dict(os.environ, self._cleared_job_env(), clear=True), patch.object(
            paths.os, "name", "nt",
        ), patch("os.cpu_count", return_value=8):
            self.assertEqual(paths.default_worker_jobs(), "1")
            self.assertEqual(_slide_workers(), 1)
            self.assertEqual(_preview_workers(), 1)
        with patch.dict(os.environ, {**self._cleared_job_env(), "VF_SLIDE_JOBS": "3"}, clear=True), patch.object(
            paths.os, "name", "nt",
        ), patch("os.cpu_count", return_value=8):
            self.assertEqual(_slide_workers(), 3)
        with patch.dict(os.environ, {**self._cleared_job_env(), "VF_PREVIEW_JOBS": "2"}, clear=True), patch.object(
            paths.os, "name", "nt",
        ), patch("os.cpu_count", return_value=8):
            self.assertEqual(_preview_workers(), 2)

    def test_posix_defaults_stay_at_three_workers(self) -> None:
        with patch.dict(os.environ, self._cleared_job_env(), clear=True), patch.object(
            paths.os, "name", "posix",
        ), patch("os.cpu_count", return_value=8):
            self.assertEqual(paths.default_worker_jobs(), "3")
            self.assertEqual(_slide_workers(), 3)
            self.assertEqual(_preview_workers(), 3)


class BuildLogCleanupTests(unittest.TestCase):
    def test_attach_log_closes_handles_and_restores_streams(self) -> None:
        previous = (sys.stdout, sys.stderr)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lesson = root / "lessons" / "ZZ-LOG"
            try:
                log_path = build._attach_log(lesson, "ZZ-LOG", root)
                handles = list(build._LOG_HANDLES)
                self.assertEqual(len(handles), 2)
                self.assertTrue(all(not handle.closed for handle in handles))
                self.assertIsNot(sys.stdout, previous[0])
                self.assertTrue(log_path.is_file())
                self.assertTrue((root / "last_build.log").is_file())
            finally:
                build._detach_log()
            self.assertIs(sys.stdout, previous[0])
            self.assertIs(sys.stderr, previous[1])
            self.assertTrue(all(handle.closed for handle in handles))
            self.assertEqual(build._LOG_HANDLES, [])
            leftover = lesson / "build.log"
            leftover.write_text(leftover.read_text(encoding="utf-8") + "closed\n", encoding="utf-8")

    def test_in_process_slides_only_build_releases_log_handles(self) -> None:
        previous = (sys.stdout, sys.stderr)
        lesson = {
            "id": "HYGIENE-BUILD",
            "title_en": "Mean",
            "title_zh": "均值",
            "title_zh_hk": "均值",
            "duration_target_s": 8,
            "beats": [{
                "id": "hook",
                "visual": "title_card",
                "seconds": 8,
                "title_en": "Mean",
                "title_zh": "均值",
                "en": "A balance point.",
                "zh": "平衡点。",
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "lesson.yaml"
            source.write_text(yaml.safe_dump(lesson, allow_unicode=True), encoding="utf-8")
            try:
                build.build(
                    source, root, "en", tts=False, slides_only=True, wanted_cells=["en"],
                    write_pdfs=False,
                )
            finally:
                build._detach_log()
            self.assertIs(sys.stdout, previous[0])
            self.assertIs(sys.stderr, previous[1])
            self.assertEqual(build._LOG_HANDLES, [])
            log_path = root / "lessons" / "HYGIENE-BUILD" / "build.log"
            self.assertTrue(log_path.is_file())
            log_path.write_text(log_path.read_text(encoding="utf-8") + "closed\n", encoding="utf-8")
