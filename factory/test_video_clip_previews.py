"""Poster-frame contact sheets and handout PDFs for video_clip beats."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

FACTORY = Path(__file__).resolve().parent
ROOT = FACTORY.parent
if str(FACTORY) not in sys.path:
    sys.path.insert(0, str(FACTORY))

from contact_sheet import write_lesson_sheets  # noqa: E402
from ff import check_call  # noqa: E402
from pdfexport import _poster_page, export_preview_pdfs, pdf_readable  # noqa: E402
from slides import render_lesson_slides  # noqa: E402
from theme import load_theme  # noqa: E402
from video_clip import (  # noqa: E402
    compose_video_clip_poster,
    paint_video_clip_backdrop,
    poster_seek_seconds,
    video_clip_target_box,
)


def _ffmpeg_ok() -> bool:
    try:
        from ff import ffmpeg_exe, ffprobe_exe

        ffmpeg_exe()
        ffprobe_exe()
        return True
    except FileNotFoundError:
        return False


def write_split_clip(dest: Path, *, seconds: float = 1.0, size: str = "320x240") -> Path:
    """Red first half, blue second half. Midpoint poster should be blue."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    half = max(0.2, float(seconds) / 2.0)
    check_call(
        [
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c=red:s={size}:d={half:.3f}:r=15",
            "-f",
            "lavfi",
            "-i",
            f"color=c=blue:s={size}:d={half:.3f}:r=15",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(dest),
        ]
    )
    return dest


def _open_rgb(path: Path) -> Image.Image:
    with Image.open(path) as image:
        copied = image.convert("RGB")
        copied.load()
        return copied


def _center_pixel(image: Image.Image, box: tuple[int, int, int, int]) -> tuple[int, int, int]:
    x, y, w, h = box
    return image.getpixel((x + w // 2, y + h // 2))[:3]


def _is_blue(pixel: tuple[int, int, int]) -> bool:
    red, green, blue = pixel
    return blue > 140 and red < 90 and green < 90


def _lesson(root: Path, *, portrait: bool, titled: bool, video: str) -> tuple[dict, Path]:
    beat = {
        "id": "clip",
        "visual": "video_clip",
        "seconds": 8,
        "video": video,
        "clip_start": 0,
        "clip_end": 1,
        "clip_fit": "hold",
        "clip_audio": "mute",
        "en": "Watch the tray.",
        "zh": "看托盘。",
        "note_en": "Hold still",
    }
    if titled:
        beat["title_en"] = "Watch the tray"
        beat["title_zh"] = "看托盘"
    lesson = {
        "id": "CLIP-PREVIEW",
        "languages": ["en", "zh"],
        "title_en": "Clip preview",
        "title_zh": "片段预览",
        "duration_target_s": 8,
        "beats": [beat],
    }
    if portrait:
        lesson["format"] = "9:16"
        lesson["id"] = "CLIP-PREVIEW-PORT"
    yaml_path = root / f"{lesson['id']}.yaml"
    yaml_path.write_text("id: placeholder\n", encoding="utf-8")
    lesson["_yaml"] = str(yaml_path)
    return lesson, yaml_path


@unittest.skipUnless(_ffmpeg_ok(), "ffmpeg/ffprobe required")
class VideoClipPosterHelperTests(unittest.TestCase):
    def test_poster_seek_uses_trim_midpoint(self) -> None:
        beat = {"clip_start": 0, "clip_end": 1}
        self.assertAlmostEqual(poster_seek_seconds(beat, 1.0), 0.5, places=3)
        start_only = {"clip_start": 0.2}
        self.assertAlmostEqual(poster_seek_seconds(start_only, None), 0.2, places=3)

    def test_compose_paints_midpoint_frame_in_target_box(self) -> None:
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            write_split_clip(root / "split.mp4")
            for portrait, titled in ((False, True), (False, False), (True, True), (True, False)):
                with self.subTest(portrait=portrait, titled=titled):
                    lesson, yaml_path = _lesson(
                        root, portrait=portrait, titled=titled, video="split.mp4",
                    )
                    frame = (1080, 1920) if portrait else (1920, 1080)
                    image, placeholder, source = compose_video_clip_poster(
                        lesson["beats"][0],
                        lesson,
                        code="en",
                        theme=theme,
                        frame=frame,
                        yaml_path=yaml_path,
                        lang="en",
                    )
                    try:
                        self.assertFalse(placeholder)
                        self.assertTrue(str(source).endswith("split.mp4"))
                        box = video_clip_target_box(
                            lesson["beats"][0], lesson, code="en", theme=theme, frame=frame,
                        )
                        self.assertTrue(_is_blue(_center_pixel(image, box)), _center_pixel(image, box))
                    finally:
                        image.close()

    def test_missing_clip_labels_backdrop_without_raising(self) -> None:
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            lesson, yaml_path = _lesson(
                root, portrait=False, titled=True, video="missing-tray.mp4",
            )
            image, placeholder, source = compose_video_clip_poster(
                lesson["beats"][0],
                lesson,
                code="en",
                theme=theme,
                frame=(1920, 1080),
                yaml_path=yaml_path,
            )
            try:
                self.assertTrue(placeholder)
                self.assertIsNone(source)
                backdrop, box = paint_video_clip_backdrop(
                    lesson["beats"][0], lesson, code="en", theme=theme, frame=(1920, 1080),
                )
                try:
                    self.assertEqual(image.size, backdrop.size)
                    labeled = False
                    x, y, w, h = box
                    for px in range(x, x + w, 4):
                        for py in range(y, y + h, 4):
                            if image.getpixel((px, py))[:3] != backdrop.getpixel((px, py))[:3]:
                                labeled = True
                                break
                        if labeled:
                            break
                    self.assertTrue(labeled, "missing clip should label the painted box")
                finally:
                    backdrop.close()
            finally:
                image.close()


@unittest.skipUnless(_ffmpeg_ok(), "ffmpeg/ffprobe required")
class VideoClipContactSheetAndPdfTests(unittest.TestCase):
    def _paint(self, lesson: dict, slide_dir: Path) -> None:
        theme = load_theme(None)
        render_lesson_slides(lesson, slide_dir, label_lang="en", theme=theme)

    def test_contact_sheet_and_pdf_show_poster_for_titled_and_untitled(self) -> None:
        theme = load_theme("cuhk-navy")
        for portrait in (False, True):
            for titled in (True, False):
                with self.subTest(portrait=portrait, titled=titled):
                    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                        root = Path(tmp)
                        write_split_clip(root / "split.mp4")
                        lesson, yaml_path = _lesson(
                            root, portrait=portrait, titled=titled, video="split.mp4",
                        )
                        out_dir = root / "out" / "lessons" / lesson["id"]
                        self._paint(lesson, out_dir / "slides" / "en")
                        write_lesson_sheets(
                            lesson,
                            out_dir,
                            yaml_path=yaml_path,
                            wanted_cells=["en"],
                            match_titles=True,
                            out_root=root / "out",
                        )
                        payload = json.loads(
                            (out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8")
                        )
                        tile = payload["cells"]["en"]["tiles"][0]
                        self.assertFalse(tile["placeholder"], tile)
                        self.assertTrue(str(tile.get("source") or "").endswith("split.mp4"))
                        sheet = _open_rgb(out_dir / "contact-sheets" / "en.png")
                        try:
                            box = tile["box"]
                            sample = sheet.getpixel(
                                ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)
                            )[:3]
                            self.assertTrue(_is_blue(sample), sample)
                        finally:
                            sheet.close()

                        frame = (1080, 1920) if portrait else (1920, 1080)
                        slide = out_dir / "slides" / "en" / "01_clip.png"
                        page = _poster_page(
                            slide,
                            frame,
                            lesson=lesson,
                            folder="en",
                            yaml_path=yaml_path,
                            theme=theme,
                        )
                        try:
                            box = video_clip_target_box(
                                lesson["beats"][0], lesson, code="en", theme=theme, frame=frame,
                            )
                            self.assertTrue(_is_blue(_center_pixel(page, box)), _center_pixel(page, box))
                        finally:
                            page.close()
                        written = export_preview_pdfs(
                            lesson["id"], root / "out", ("slides",), lesson=lesson,
                        )
                        self.assertEqual(len(written), 1)
                        self.assertTrue(pdf_readable(written[0]))

    def test_missing_clip_does_not_crash_sheet_or_pdf(self) -> None:
        theme = load_theme("cuhk-navy")
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            lesson, yaml_path = _lesson(
                root, portrait=False, titled=False, video="gone.mp4",
            )
            out_dir = root / "out" / "lessons" / lesson["id"]
            self._paint(lesson, out_dir / "slides" / "en")
            write_lesson_sheets(
                lesson,
                out_dir,
                yaml_path=yaml_path,
                wanted_cells=["en"],
                match_titles=True,
                out_root=root / "out",
            )
            payload = json.loads(
                (out_dir / "contact-sheets" / "manifest.json").read_text(encoding="utf-8")
            )
            tile = payload["cells"]["en"]["tiles"][0]
            self.assertTrue(tile["placeholder"])
            self.assertTrue((out_dir / "contact-sheets" / "en.png").is_file())
            slide = out_dir / "slides" / "en" / "01_clip.png"
            page = _poster_page(
                slide,
                (1920, 1080),
                lesson=lesson,
                folder="en",
                yaml_path=yaml_path,
                theme=theme,
            )
            try:
                self.assertEqual(page.size, (1920, 1080))
            finally:
                page.close()
            written = export_preview_pdfs(
                lesson["id"], root / "out", ("slides",), lesson=lesson,
            )
            self.assertEqual(len(written), 1)
            self.assertTrue(pdf_readable(written[0]))


if __name__ == "__main__":
    unittest.main()
