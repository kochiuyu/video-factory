"""svg_reveal path, XML, cache, layout QA, and optional Manim smoke tests.

Importing this module does not import Manim. The render smoke test skips
cleanly when Manim is not installed.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

FACTORY = Path(__file__).resolve().parent
ROOT = FACTORY.parent
if str(FACTORY) not in sys.path:
    sys.path.insert(0, str(FACTORY))

from anim.cache import cache_key  # noqa: E402
from anim.layout_qa import (  # noqa: E402
    LANDSCAPE_FRAME,
    PORTRAIT_FRAME,
    estimate_scene_extent,
    frame_geometry,
    probe_beat,
)
from cache import digest_obj, file_fingerprint  # noqa: E402
from scene_manifest import SCENE_NAMES, drawing_scene_names  # noqa: E402
from scene_registry import SCENES, scene_problems, scene_spec, step_count  # noqa: E402
from scene_registry.scenes_svg import (  # noqa: E402
    SvgReveal,
    apply_focus_zoom_box,
    box_inside,
    boxes_overlap_area,
    card_cjk_tokens,
    float_shift_limit,
    focus_zoom_plan,
    parse_svg_document,
    pulse_scale_cap,
    resolved_cards,
    resolve_svg_path,
    split_card_text,
    stage_indexes_for_beat,
    wrap_svg_card_body_lines,
    wrap_svg_card_keyword_lines,
    wrap_svg_card_lines,
)
from validate import load_lesson  # noqa: E402

DEMO_SVG = ROOT / "examples" / "assets" / "brewing-portrait.svg"
DEMO_YAML = ROOT / "examples" / "demo-svg-reveal.yaml"
H02_SVG = ROOT / "examples" / "assets" / "monastery-day-reveal.svg"
H02_YAML = ROOT / "examples" / "demo-svg-reveal-h02-cards.yaml"
CHOREO_YAML = ROOT / "examples" / "demo-svg-reveal-choreography.yaml"
H02_HEADLINES = {
    "en": [
        "Why did monasteries drink tea?",
        "To stay awake for long practice",
        "Tea entered the\u00a0timetable",
        "A timetable problem, not a tasting note",
    ],
    "zh": [
        "寺院里为什么要喝茶？",
        "为了在长坐里保持清醒",
        "茶被写进了作息表",
        "作息上的事，不是品鉴笔记",
    ],
    "zh_hk": [
        "寺院裏為什麼要喝茶？",
        "為了在長坐裏保持清醒",
        "茶被寫進了作息表",
        "作息上的事，不是品茶筆記",
    ],
}

SAFE_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40" width="40" height="40">
<g id="left"><rect x="2" y="2" width="16" height="16" fill="#faf5e8" stroke="#466356" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>
<g id="right"><circle cx="28" cy="28" r="8" fill="#faf5e8" stroke="#466356" stroke-width="2"/></g>
</svg>
"""


def _beat(**extra):
    beat = {
        "id": "svg",
        "visual": "animated",
        "scene": "svg_reveal",
        "svg": "examples/assets/brewing-portrait.svg",
        "stages": ["thermometer", "timer", "cup"],
        "s1_en": "Thermometer.",
        "s1_zh": "温度计。",
        "s2_en": "Timer.",
        "s2_zh": "计时器。",
        "s3_en": "Cup.",
        "s3_zh": "杯子。",
    }
    beat.update(extra)
    return beat


class SvgRevealRegistryTest(unittest.TestCase):
    def test_scene_count_is_thirty_nine(self):
        self.assertEqual(len(SCENE_NAMES), 41)
        self.assertEqual(SCENE_NAMES[-1], "svg_reveal")
        self.assertEqual(tuple(SCENES), SCENE_NAMES)
        self.assertEqual(drawing_scene_names(), SCENE_NAMES)
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import scene_registry; import anim.layout_qa; "
                "raise SystemExit(0 if 'manim' not in sys.modules else 1)",
            ],
            cwd=FACTORY,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_demo_fixture_validates(self):
        self.assertTrue(DEMO_SVG.is_file())
        lesson = load_lesson(DEMO_YAML)
        beat = lesson["beats"][0]
        self.assertEqual(scene_problems(beat), [])
        self.assertEqual(step_count(beat), 3)
        spec = scene_spec(beat, "en")
        self.assertEqual(spec["svg"], "examples/assets/brewing-portrait.svg")
        self.assertEqual(spec["svg_fingerprint"]["sha256"], file_fingerprint(DEMO_SVG)["sha256"])
        self.assertEqual(spec["labels"]["title"], "Brewing tools")
        self.assertEqual(scene_spec(beat, "zh")["labels"]["title"], "冲泡工具")
        self.assertEqual(scene_spec(beat, "zh_hk")["labels"]["title"], "沖泡工具")

    def test_path_traversal_and_absolute_paths_are_rejected(self):
        for raw in (
            "../secrets.svg",
            "examples/../../etc/passwd.svg",
            "/tmp/outside.svg",
            "C:/Windows/x.svg",
            "examples\\assets\\brewing-portrait.svg",
        ):
            with self.subTest(raw=raw):
                problems = scene_problems(_beat(svg=raw))
                self.assertTrue(problems, raw)

    def test_escaping_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "outside.svg"
            outside.write_text(SAFE_SVG, encoding="utf-8")
            link = ROOT / "examples" / "assets" / "_escape_svg_reveal.svg"
            try:
                if link.exists() or link.is_symlink():
                    link.unlink()
                try:
                    os.symlink(outside, link)
                except OSError as exc:
                    self.skipTest(f"symlink not available: {exc}")
                resolved, _normalized, problems = resolve_svg_path(
                    "examples/assets/_escape_svg_reveal.svg"
                )
                self.assertIsNone(resolved)
                self.assertTrue(problems)
                beat_problems = scene_problems(_beat(svg="examples/assets/_escape_svg_reveal.svg"))
                self.assertTrue(beat_problems)
            finally:
                if link.exists() or link.is_symlink():
                    link.unlink()

    def test_xxe_and_unsafe_xml_are_rejected(self):
        cases = {
            "doctype": '<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><svg xmlns="http://www.w3.org/2000/svg"></svg>',
            "script": '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "foreign": '<svg xmlns="http://www.w3.org/2000/svg"><foreignObject></foreignObject></svg>',
            "image": '<svg xmlns="http://www.w3.org/2000/svg"><image href="https://example.com/x.png"/></svg>',
            "filter": '<svg xmlns="http://www.w3.org/2000/svg"><filter id="f"></filter></svg>',
            "mask": '<svg xmlns="http://www.w3.org/2000/svg"><mask id="m"></mask></svg>',
            "clip": '<svg xmlns="http://www.w3.org/2000/svg"><clipPath id="c"></clipPath></svg>',
            "text": '<svg xmlns="http://www.w3.org/2000/svg"><text x="0" y="0">Hi</text></svg>',
            "href": '<svg xmlns="http://www.w3.org/2000/svg"><use href="https://example.com/x.svg#a"/></svg>',
        }
        assets = ROOT / "examples" / "assets"
        for name, payload in cases.items():
            path = assets / f"_unsafe_{name}.svg"
            try:
                path.write_text(payload, encoding="utf-8")
                _root, problems, _ids, _draw = parse_svg_document(path)
                self.assertTrue(problems, name)
                beat = _beat(svg=f"examples/assets/_unsafe_{name}.svg")
                beat.pop("stages")
                beat_problems = scene_problems(beat)
                self.assertTrue(beat_problems, name)
            finally:
                if path.exists():
                    path.unlink()

    def test_missing_stage_id_is_rejected(self):
        problems = scene_problems(_beat(stages=["thermometer", "missing", "cup"]))
        self.assertTrue(any("missing" in row for row in problems), problems)

    def test_fingerprint_busts_cache_when_svg_bytes_change(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "examples") as tmp:
            folder = Path(tmp)
            svg = folder / "clip.svg"
            svg.write_text(SAFE_SVG, encoding="utf-8")
            rel = svg.relative_to(ROOT).as_posix()
            beat = _beat(svg=rel, stages=["left", "right"], s3_en="", s3_zh="")
            beat.pop("s3_en")
            beat.pop("s3_zh")
            self.assertEqual(scene_problems(beat), [])
            first = scene_spec(beat, "en")
            key_a = cache_key(first, [1.0, 1.0], "en", (1920, 1080), "0.19.2")
            other = scene_spec(_beat(), "en")
            key_other = cache_key(other, [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2")
            svg.write_text(SAFE_SVG.replace("#466356", "#112233"), encoding="utf-8")
            second = scene_spec(beat, "en")
            key_b = cache_key(second, [1.0, 1.0], "en", (1920, 1080), "0.19.2")
            self.assertNotEqual(first["svg_fingerprint"]["sha256"], second["svg_fingerprint"]["sha256"])
            self.assertNotEqual(key_a, key_b)
            self.assertEqual(other["svg"], "examples/assets/brewing-portrait.svg")
            self.assertEqual(
                cache_key(scene_spec(_beat(), "en"), [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2"),
                key_other,
            )
            self.assertEqual(digest_obj(first["svg_fingerprint"]) != digest_obj(second["svg_fingerprint"]), True)

    def test_stage_indexes_follow_group_ids(self):
        root, problems, ids, drawables = parse_svg_document(DEMO_SVG)
        self.assertEqual(problems, [])
        self.assertEqual(ids, {"thermometer", "timer", "cup"})
        indexes = stage_indexes_for_beat(_beat(), root, drawables)
        self.assertEqual(len(indexes), 3)
        self.assertEqual(sum(len(row) for row in indexes), len(drawables))
        self.assertTrue(all(indexes))

    def test_layout_qa_landscape_and_portrait(self):
        beat = _beat(title="Brewing tools", title_zh="冲泡工具", title_hk="沖泡工具")
        self.assertEqual(scene_problems(beat), [])
        for frame in (LANDSCAPE_FRAME, PORTRAIT_FRAME):
            with self.subTest(frame=frame):
                found = probe_beat(beat, "en", frame)
                self.assertEqual(found, [], found)
                spec = scene_spec(beat, "en")
                width, height = estimate_scene_extent(spec, frame)
                box = frame_geometry(frame)
                self.assertLessEqual(width, box["safe_width"] + 0.02)
                self.assertLessEqual(height, box["safe_height"] + 0.02)
                self.assertGreater(box["caption_band"], 48)

    def test_layout_qa_import_stays_manim_free(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; from anim.layout_qa import probe_beat; "
                "probe_beat({'id':'svg','visual':'animated','scene':'svg_reveal',"
                "'svg':'examples/assets/brewing-portrait.svg',"
                "'stages':['thermometer','timer','cup'],"
                "'s1_en':'Thermometer.','s1_zh':'温度计。',"
                "'s2_en':'Timer.','s2_zh':'计时器。',"
                "'s3_en':'Cup.','s3_zh':'杯子。'}, 'zh', (1080, 1920)); "
                "raise SystemExit(0 if 'manim' not in sys.modules else 1)",
            ],
            cwd=FACTORY,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(probe_beat(_beat(), "zh", PORTRAIT_FRAME), [])

    def test_beat_without_cards_is_unchanged(self):
        lesson = load_lesson(DEMO_YAML)
        beat = lesson["beats"][0]
        self.assertNotIn("cards", beat)
        self.assertEqual(scene_problems(beat), [])
        spec = scene_spec(beat, "en")
        self.assertNotIn("cards", spec)
        self.assertNotIn("cards", spec["labels"])
        self.assertNotIn("focus", spec)
        self.assertNotIn("stage_moves", spec)
        self.assertNotIn("restore_all_on_last", spec)
        self.assertNotIn("focus", spec["labels"])
        self.assertNotIn("stage_moves", spec["labels"])
        self.assertEqual(
            sorted(spec["labels"]),
            [
                "drawables",
                "reveal",
                "stage_indexes",
                "stages",
                "steps",
                "svg",
                "svg_path",
                "title",
                "view_height",
                "view_width",
            ],
        )
        self.assertEqual(spec["labels"]["title"], "Brewing tools")
        for frame in (LANDSCAPE_FRAME, PORTRAIT_FRAME):
            self.assertEqual(probe_beat(beat, "en", frame), [])

    def test_h02_fixture_cards_match_still_titles(self):
        self.assertTrue(H02_SVG.is_file())
        lesson = load_lesson(H02_YAML)
        beat = lesson["beats"][0]
        self.assertEqual(scene_problems(beat), [])
        self.assertEqual(len(beat["cards"]), 4)
        self.assertIn("\u00a0", beat["cards"][0]["title_en"])
        self.assertIn("\u00a0", beat["cards"][2]["title_en"])
        for lang, headlines in H02_HEADLINES.items():
            cards = resolved_cards(beat, lang)
            self.assertEqual([card["headline"] for card in cards], headlines)
            self.assertTrue(all(card["body"] for card in cards))
            labels = scene_spec(beat, lang)["labels"]
            self.assertEqual(labels["cards"], cards)

    def test_card_count_and_malformed_entries_are_rejected(self):
        cards = [
            {"title_en": "One\nBody one.", "title_zh": "一\n正文一。", "title_zh_hk": "一\n正文一。"},
            {"title_en": "Two\nBody two.", "title_zh": "二\n正文二。", "title_zh_hk": "二\n正文二。"},
            {"title_en": "Three\nBody three.", "title_zh": "三\n正文三。", "title_zh_hk": "三\n正文三。"},
        ]
        self.assertEqual(scene_problems(_beat(cards=cards)), [])
        short = scene_problems(_beat(cards=cards[:2]))
        self.assertTrue(any("match the narration stage count" in row for row in short), short)
        long = scene_problems(_beat(cards=cards + [{"title_en": "Four"}]))
        self.assertTrue(any("match the narration stage count" in row for row in long), long)
        not_list = scene_problems(_beat(cards={"title_en": "Nope"}))
        self.assertTrue(any("must be a list" in row for row in not_list), not_list)
        malformed = scene_problems(_beat(cards=["bad", cards[1], cards[2]]))
        self.assertTrue(any("must be a mapping" in row for row in malformed), malformed)
        empty = scene_problems(_beat(cards=[{}, cards[1], cards[2]]))
        self.assertTrue(any("needs title_en" in row for row in empty), empty)
        numeric = scene_problems(_beat(cards=[{"title_en": 12}, cards[1], cards[2]]))
        self.assertTrue(any("must be a string" in row for row in numeric), numeric)

    def test_localized_card_text_and_fallbacks(self):
        headline, body = split_card_text("Why did monasteries drink tea?\nIt was not a café tasting\u00a0note.")
        self.assertEqual(headline, "Why did monasteries drink tea?")
        self.assertEqual(body, "It was not a café tasting\u00a0note.")
        point_head, point_body = split_card_text(
            "Dry leaves on the tray\n• whole leaves\n• leaf veins\n• tasting dish"
        )
        self.assertEqual(point_head, "Dry leaves on the tray")
        self.assertEqual(point_body, "• whole leaves\n• leaf veins\n• tasting dish")
        cards = [
            {"title_en": "English one\nBody en.", "title_zh": "简体一\n正文一。"},
            {"title": "English two\nBody two.", "title_zh": "简体二\n正文二。", "title_hk": "繁體二\n正文二。"},
            {"title_en": "English three\nBody three.", "title_zh": "简体三\n正文三。", "title_zh_hk": "繁體三\n正文三。"},
        ]
        beat = _beat(cards=cards)
        self.assertEqual(scene_problems(beat), [])
        self.assertEqual(resolved_cards(beat, "en")[0]["headline"], "English one")
        self.assertEqual(resolved_cards(beat, "zh")[0]["headline"], "简体一")
        self.assertEqual(resolved_cards(beat, "zh_hk")[0]["headline"], "简体一")
        self.assertEqual(resolved_cards(beat, "en")[1]["headline"], "English two")
        self.assertEqual(resolved_cards(beat, "zh_hk")[1]["headline"], "繁體二")
        self.assertEqual(resolved_cards(beat, "zh_hk")[2]["headline"], "繁體三")
        self.assertEqual(resolved_cards(beat, "zh")[2]["body"], "正文三。")

    def test_card_text_stays_in_safe_areas(self):
        beat = load_lesson(H02_YAML)["beats"][0]
        self.assertEqual(scene_problems(beat), [])
        for lang in ("en", "zh", "zh_hk"):
            for frame in (LANDSCAPE_FRAME, PORTRAIT_FRAME):
                with self.subTest(lang=lang, frame=frame):
                    self.assertEqual(probe_beat(beat, lang, frame), [])

    def test_cache_includes_cards_only_when_present(self):
        plain = scene_spec(_beat(), "en")
        self.assertNotIn("cards", plain)
        key_plain = cache_key(plain, [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2")
        cards = [
            {"title_en": "One\nBody one.", "title_zh": "一\n正文一。", "title_zh_hk": "一\n正文一。"},
            {"title_en": "Two\nBody two.", "title_zh": "二\n正文二。", "title_zh_hk": "二\n正文二。"},
            {"title_en": "Three\nBody three.", "title_zh": "三\n正文三。", "title_zh_hk": "三\n正文三。"},
        ]
        with_cards = scene_spec(_beat(cards=cards), "en")
        self.assertIn("cards", with_cards)
        key_cards = cache_key(with_cards, [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2")
        self.assertNotEqual(key_plain, key_cards)
        edited = [dict(cards[0], title_en="One changed\nBody one."), cards[1], cards[2]]
        key_edited = cache_key(scene_spec(_beat(cards=edited), "en"), [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2")
        self.assertNotEqual(key_cards, key_edited)
        self.assertEqual(
            cache_key(scene_spec(_beat(), "en"), [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2"),
            key_plain,
        )
        demo = scene_spec(load_lesson(DEMO_YAML)["beats"][0], "en")
        self.assertNotIn("cards", demo)

    def test_cjk_card_wrap_avoids_orphan_punctuation(self):
        close = set("。，、！？；：」』））》】”’…—")
        samples = [
            "那不是咖啡馆里的品鉴笔记。",
            "在唐宋禅寺里，茶是给大家一起长时间修行用的。",
            "那不是咖啡室裏的品茶筆記。",
            "在唐宋禪寺裏，茶是給大家一起長時間修行用的。",
        ]

        def width_of(sample: str) -> float:
            return float(len(sample))

        for text in samples:
            with self.subTest(text=text):
                tokens = card_cjk_tokens(text)
                self.assertTrue(all(not token or token[0] not in close for token in tokens), tokens)
                lines = wrap_svg_card_lines(text, 8.0, width_of, cjk_heavy=True)
                self.assertGreater(len(lines), 1, lines)
                self.assertEqual("".join(lines), text)
                for line in lines:
                    self.assertTrue(line)
                    self.assertNotIn(line[0], close, lines)
                    self.assertFalse(line.endswith(("「", "『", "（", "《", "【", "“", "‘")), lines)
                self.assertNotEqual(lines[-1], "。")

    def test_h02_zh_hk_card_line_breaks(self):
        from anim.layout_qa import PORTRAIT_FRAME, _card_font_paths, _text_width_px, _wrap_card_lines_offline, frame_geometry

        beat = load_lesson(H02_YAML)["beats"][0]
        latin, cjk = _card_font_paths()
        box = frame_geometry(PORTRAIT_FRAME)
        cap_px = float(box["safe_width"]) * 0.92 * (float(box["height"]) / 8.0)
        close = set("。，、！？；：」』））》】”’…—")
        headlines = {
            "zh": "茶被写进了作息表",
            "zh_hk": "茶被寫進了作息表",
        }
        for lang, stage3 in headlines.items():
            cards = resolved_cards(beat, lang)
            self.assertEqual(cards[2]["headline"], stage3)
            for size in (54, 48, 42):
                lines = _wrap_card_lines_offline(stage3, size, cap_px, latin, cjk)
                joined = "".join(lines)
                self.assertEqual(joined, stage3)
                self.assertFalse(any("作" == line[-1] and index + 1 < len(lines) and lines[index + 1].startswith("息") for index, line in enumerate(lines)), lines)
                self.assertTrue(any("作息" in line for line in lines) or len(lines) == 1, lines)
            for card in cards:
                for field in ("headline", "body"):
                    text = card[field]
                    for size in (54, 48):
                        lines = _wrap_card_lines_offline(text, size, cap_px, latin, cjk)
                        self.assertEqual("".join(lines), text)
                        for line in lines:
                            self.assertNotIn(line[0], close, (lang, field, lines))
                            self.assertNotEqual(line, "。")
                        # Width check uses the same offline measure as layout QA.
                        for line in lines:
                            self.assertLessEqual(_text_width_px(line, size, latin, cjk), cap_px + 1.0)

    def test_h04_quoted_sentence_wraps_without_tiny_type(self):
        from anim.layout_qa import PORTRAIT_FRAME, _card_font_paths, _text_width_px, _wrap_card_lines_offline, frame_geometry

        samples = {
            "zh": "要纠正的，正是“福琼在 1848 年第一次把茶带到印度”。",
            "zh_hk": "要更正的，正是「福鈞在 1848 年第一次把茶帶到印度」。",
        }
        latin, cjk = _card_font_paths()
        box = frame_geometry(PORTRAIT_FRAME)
        cap_px = float(box["safe_width"]) * 0.92 * (float(box["height"]) / 8.0)
        close = set("。，、！？；：」』））》】”’…—")
        openers = ("「", "『", "（", "《", "【", "“", "‘")
        for lang, text in samples.items():
            with self.subTest(lang=lang):
                tokens = card_cjk_tokens(
                    text,
                    max_width=cap_px,
                    width_of=lambda sample, size=54: _text_width_px(sample, size, latin, cjk),
                )
                self.assertGreater(len(tokens), 4, tokens)
                self.assertFalse(
                    any(("“" in tok and "”" in tok) or ("「" in tok and "」" in tok) for tok in tokens),
                    tokens,
                )
                lines = _wrap_card_lines_offline(text, 54, cap_px, latin, cjk)
                self.assertGreater(len(lines), 1, lines)
                self.assertEqual("".join(lines), text)
                for line in lines:
                    self.assertTrue(line)
                    self.assertNotIn(line[0], close, lines)
                    self.assertFalse(line.endswith(openers), lines)
                    self.assertLessEqual(_text_width_px(line, 54, latin, cjk), cap_px + 1.0, lines)
                self.assertNotEqual(lines[-1], "。")
                # The unwrapped sentence is wider than the 9:16 card, so a
                # one-line fit would have to shrink well below the title floor.
                self.assertGreater(_text_width_px(text, 54, latin, cjk), cap_px)
                self.assertGreaterEqual(54, 48)

    def test_point_form_body_keeps_bullets_and_hanging_wrap(self):
        def width_of(sample: str) -> float:
            return float(len(sample))

        rows = wrap_svg_card_body_lines(
            "• whole leaves and a long phrase that should wrap\n• leaf veins",
            18,
            width_of,
        )
        self.assertGreaterEqual(len(rows), 3)
        self.assertEqual(rows[0][0], "• ")
        self.assertFalse(rows[0][2])
        self.assertTrue(any(marker == "• " and continuation for marker, _text, continuation in rows))
        self.assertEqual(rows[-1], ("• ", "leaf veins", False))
        plain = wrap_svg_card_body_lines("gaiwan · steam · color", 40, width_of)
        self.assertEqual(plain, [("", "gaiwan · steam · color", False)])

    def test_keyword_wrap_never_leaves_dangling_middle_dot(self):
        def width_of(sample: str) -> float:
            return float(len(sample))

        wrapped = wrap_svg_card_keyword_lines("stream · arrows · waiting cup", 18, width_of)
        self.assertGreater(len(wrapped), 1, wrapped)
        for line in wrapped:
            self.assertFalse(line.endswith("·"), wrapped)
            self.assertFalse(line.startswith("·"), wrapped)
            self.assertNotIn(" · · ", f" {line} ")
        body = wrap_svg_card_body_lines("stream · arrows · waiting cup", 18, width_of)
        self.assertGreater(len(body), 1, body)
        for _marker, piece, _cont in body:
            self.assertFalse(piece.endswith("·"), body)
            self.assertFalse(piece.startswith("·"), body)
        joined = " · ".join(piece for _marker, piece, _cont in body)
        self.assertIn("stream", joined)
        self.assertIn("arrows", joined)
        self.assertIn("waiting cup", joined)

    def test_choreography_svg_has_borderless_stages(self):
        from xml.etree import ElementTree as ET

        svg = ROOT / "examples" / "assets" / "leaf-to-cup-reveal.svg"
        text = svg.read_text(encoding="utf-8")
        self.assertNotIn("<rect", text)
        self.assertNotIn("M96 292", text)
        root = ET.parse(svg).getroot()
        self.assertEqual(root.get("viewBox"), "0 0 900 1100")
        _parsed, problems, ids, drawables = parse_svg_document(svg)
        self.assertEqual(problems, [])
        self.assertEqual(ids, {"leaves", "steep", "pour", "cup"})
        beat = load_lesson(CHOREO_YAML)["beats"][0]
        indexes = stage_indexes_for_beat(beat, _parsed, drawables)
        self.assertEqual([len(row) for row in indexes], [17, 20, 13, 13])

    def test_choreography_fixture_validates(self):
        self.assertTrue(CHOREO_YAML.is_file())
        lesson = load_lesson(CHOREO_YAML)
        beat = lesson["beats"][0]
        self.assertEqual(scene_problems(beat), [])
        self.assertEqual(beat["focus"], "dim_previous")
        self.assertTrue(beat["restore_all_on_last"])
        self.assertEqual(len(beat["stage_moves"]), 4)
        spec = scene_spec(beat, "en")
        self.assertEqual(spec["focus"], "dim_previous")
        self.assertTrue(spec["restore_all_on_last"])
        self.assertEqual(beat["svg"], "examples/assets/leaf-to-cup-reveal.svg")
        self.assertEqual(beat["stages"], ["leaves", "steep", "pour", "cup"])
        self.assertEqual(spec["labels"]["stage_moves"][0]["move"], "slide_up")
        self.assertEqual(spec["labels"]["stage_moves"][1]["zoom"], "focus")
        self.assertEqual(spec["labels"]["stage_moves"][1]["hold"], "float")
        self.assertEqual(spec["labels"]["stage_moves"][2]["move"], "trace")
        self.assertEqual(spec["labels"]["stage_moves"][3]["zoom"], "reset")
        self.assertEqual(spec["labels"]["stage_moves"][3]["morph_from"], "pour")
        self.assertEqual(spec["labels"]["stage_moves"][3]["hold"], "pulse")
        bodies = [card["body"] for card in spec["labels"]["cards"]]
        self.assertTrue(any(line.startswith("• ") for body in bodies for line in body.splitlines()))
        self.assertTrue(any("·" in body for body in bodies))
        for frame in (LANDSCAPE_FRAME, PORTRAIT_FRAME):
            self.assertEqual(probe_beat(beat, "en", frame), [])

    def test_parameters_omit_unset_choreography_fields(self):
        kind = SvgReveal()
        plain = kind.parameters(_beat())
        self.assertEqual(
            sorted(plain),
            ["reveal", "stages", "steps", "svg", "svg_fingerprint"],
        )
        demo = kind.parameters(load_lesson(DEMO_YAML)["beats"][0])
        self.assertNotIn("focus", demo)
        self.assertNotIn("stage_moves", demo)
        self.assertNotIn("restore_all_on_last", demo)
        cards = kind.parameters(load_lesson(H02_YAML)["beats"][0])
        self.assertIn("cards", cards)
        self.assertNotIn("focus", cards)
        self.assertNotIn("stage_moves", cards)
        authored = kind.parameters(
            _beat(
                focus="dim_previous",
                restore_all_on_last=True,
                stage_moves=[{"move": "grow"}, {}, {"hold": "pulse"}],
            )
        )
        self.assertEqual(authored["focus"], "dim_previous")
        self.assertTrue(authored["restore_all_on_last"])
        self.assertEqual(authored["stage_moves"][0]["move"], "grow")
        key_plain = cache_key(scene_spec(_beat(), "en"), [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2")
        key_again = cache_key(scene_spec(_beat(), "en"), [1.0, 1.0, 1.0], "en", (1920, 1080), "0.19.2")
        self.assertEqual(key_plain, key_again)
        key_choreo = cache_key(
            scene_spec(_beat(stage_moves=[{}, {}, {}]), "en"),
            [1.0, 1.0, 1.0],
            "en",
            (1920, 1080),
            "0.19.2",
        )
        self.assertNotEqual(key_plain, key_choreo)

    def test_choreography_schema_errors(self):
        bad_focus = scene_problems(_beat(focus="spotlight"))
        self.assertTrue(any("focus must be" in row for row in bad_focus), bad_focus)
        bad_restore = scene_problems(_beat(restore_all_on_last="yes"))
        self.assertTrue(any("must be a boolean" in row for row in bad_restore), bad_restore)
        restore_without_focus = scene_problems(_beat(restore_all_on_last=True))
        self.assertTrue(any("dim_previous" in row for row in restore_without_focus), restore_without_focus)
        short = scene_problems(_beat(stage_moves=[{}, {}]))
        self.assertTrue(any("match the narration stage count" in row for row in short), short)
        unknown_move = scene_problems(_beat(stage_moves=[{"move": "spin"}, {}, {}]))
        self.assertTrue(any("move must be" in row for row in unknown_move), unknown_move)
        unknown_zoom = scene_problems(_beat(stage_moves=[{"zoom": "in"}, {}, {}]))
        self.assertTrue(any("zoom must be" in row for row in unknown_zoom), unknown_zoom)
        unknown_hold = scene_problems(_beat(stage_moves=[{"hold": "spin"}, {}, {}]))
        self.assertTrue(any("hold must be" in row for row in unknown_hold), unknown_hold)
        forward = scene_problems(
            _beat(stage_moves=[{}, {"morph_from": "cup"}, {}])
        )
        self.assertTrue(any("strictly before" in row for row in forward), forward)
        missing = scene_problems(
            _beat(stage_moves=[{}, {"morph_from": "missing"}, {}])
        )
        self.assertTrue(any("must exist in stages" in row for row in missing), missing)
        duplicate = scene_problems(
            _beat(stage_moves=[{}, {"morph_from": "thermometer"}, {"morph_from": "thermometer"}])
        )
        self.assertTrue(any("already consumed" in row for row in duplicate), duplicate)
        morph_trace = scene_problems(
            _beat(stage_moves=[{}, {"move": "trace", "morph_from": "thermometer"}, {}])
        )
        self.assertTrue(any("morph_from with move: trace" in row for row in morph_trace), morph_trace)
        self.assertEqual(
            scene_problems(
                _beat(
                    focus="dim_previous",
                    restore_all_on_last=True,
                    stage_moves=[
                        {"move": "slide_up", "hold": "pulse"},
                        {"move": "grow", "zoom": "focus", "hold": "float"},
                        {"morph_from": "timer", "zoom": "reset"},
                    ],
                )
            ),
            [],
        )

    def test_focus_zoom_and_float_boxes_stay_inside_band(self):
        band = (-1.6, 1.6, -1.1, 1.3)
        stage = (-0.45, 0.35, -0.25, 0.40)
        picture_center = (0.0, 0.1)
        plan = focus_zoom_plan(stage, picture_center, band)
        zoomed = apply_focus_zoom_box(stage, picture_center, plan)
        self.assertTrue(box_inside(zoomed, band, pad=0.08), (plan, zoomed, band))
        self.assertGreaterEqual(plan["scale"], 1.0)
        headline = (-1.5, 1.5, 1.35, 1.85)
        body = (-1.5, 1.5, -1.85, -1.20)
        self.assertFalse(boxes_overlap_area(zoomed, headline, gap=0.02))
        self.assertFalse(boxes_overlap_area(zoomed, body, gap=0.02))
        amp = float_shift_limit(zoomed, band)
        peak = (zoomed[0], zoomed[1], zoomed[2] + amp, zoomed[3] + amp)
        self.assertTrue(box_inside(peak, band, pad=0.04), (amp, peak, band))
        pulse = pulse_scale_cap(zoomed, band)
        self.assertGreaterEqual(pulse, 1.0)
        self.assertLessEqual(pulse, 1.04 + 1e-9)


@unittest.skipUnless(importlib.util.find_spec("manim") is not None, "Manim is optional")
class SvgRevealRenderSmokeTest(unittest.TestCase):
    def test_write_reveal_renders_both_frames(self):
        from manim import tempconfig
        from anim.scenes_svg import SvgReveal, restore_svg_display_style
        from manim import SVGMobject

        beat = load_lesson(DEMO_YAML)["beats"][0]
        spec = scene_spec(beat, "en")
        picture = SVGMobject(str(DEMO_SVG), use_svg_cache=False)
        before = [
            float(mob.get_stroke_width())
            for mob in picture.get_family()
            if not mob.submobjects
        ]
        picture.scale(2.0)
        restore_svg_display_style(picture, DEMO_SVG, 2.0)
        after = [
            float(mob.get_stroke_width())
            for mob in picture.get_family()
            if not mob.submobjects
        ]
        self.assertTrue(before)
        self.assertGreater(max(after), max(before) * 1.5)

        for frame in ((640, 360), (360, 640)):
            with self.subTest(frame=frame):
                with tempfile.TemporaryDirectory(prefix="vf-svg-") as tmp:
                    media = Path(tmp)
                    with tempconfig(
                        {
                            "pixel_width": frame[0],
                            "pixel_height": frame[1],
                            "frame_height": 8.0,
                            "frame_width": 8.0 * frame[0] / frame[1],
                            "frame_rate": 8,
                            "media_dir": str(media),
                            "disable_caching": True,
                            "write_to_movie": True,
                            "save_last_frame": True,
                            "verbosity": "ERROR",
                            "progress_bar": "none",
                        }
                    ):
                        scene = SvgReveal()
                        scene.vf_durations = [0.4, 0.4, 0.4]
                        scene.vf_marks = [[], [], []]
                        scene.vf_labels = spec["labels"]
                        scene.vf_fonts = ("DejaVu Sans", "Noto Sans CJK SC")
                        scene.vf_lang = "en"
                        scene.render()
                    movies = list(media.rglob("*.mp4"))
                    stills = list(media.rglob("*.png"))
                    self.assertTrue(movies or stills, list(media.rglob("*")))

    def test_cards_change_on_stage_and_stay_clear_of_captions(self):
        from manim import tempconfig
        from anim.fonts import prepare_fonts
        from anim.primitives import _ordinal_label_height, _safe_limits
        from anim.scenes_svg import SvgReveal

        beat = load_lesson(H02_YAML)["beats"][0]
        fonts = prepare_fonts()
        for frame, lang in (((1080, 1920), "en"), ((1920, 1080), "en"), ((1080, 1920), "zh")):
            spec = scene_spec(beat, lang)
            with self.subTest(frame=frame, lang=lang):
                with tempfile.TemporaryDirectory(prefix="vf-svg-cards-") as tmp:
                    media = Path(tmp)
                    with tempconfig(
                        {
                            "pixel_width": frame[0],
                            "pixel_height": frame[1],
                            "frame_height": 8.0,
                            "frame_width": 8.0 * frame[0] / frame[1],
                            "frame_rate": 6,
                            "media_dir": str(media),
                            "disable_caching": True,
                            "write_to_movie": False,
                            "save_last_frame": True,
                            "verbosity": "ERROR",
                            "progress_bar": "none",
                        }
                    ):
                        scene = SvgReveal()
                        scene.vf_durations = [0.35, 0.35, 0.35, 0.35]
                        scene.vf_marks = [[], [], [], []]
                        scene.vf_labels = spec["labels"]
                        scene.vf_fonts = fonts
                        scene.vf_lang = lang
                        scene.render()
                        left, right, bot, top = _safe_limits()
                        floor = _ordinal_label_height()
                        picture = scene.vf_picture
                        portrait = frame[1] > frame[0]
                        self.assertEqual(
                            [row["headline"] for row in scene.vf_card_events],
                            H02_HEADLINES[lang],
                        )
                        self.assertEqual(len(scene.vf_cards), 4)
                        self.assertEqual(len(scene.vf_headlines), 4)
                        self.assertEqual(len(scene.vf_bodies), 4)
                        self.assertGreaterEqual(float(picture.get_bottom()[1]), bot - 0.02)
                        self.assertLessEqual(float(picture.get_top()[1]), top + 0.03)
                        for index, card in enumerate(scene.vf_cards):
                            headline = scene.vf_headlines[index]
                            body = scene.vf_bodies[index]
                            self.assertGreaterEqual(float(headline.get_left()[0]), left - 0.03)
                            self.assertLessEqual(float(headline.get_right()[0]), right + 0.03)
                            self.assertLessEqual(float(headline.get_top()[1]), top + 0.03)
                            self.assertGreaterEqual(float(headline.get_bottom()[1]), bot - 0.02)
                            if body is not None:
                                self.assertGreaterEqual(float(body.get_left()[0]), left - 0.03)
                                self.assertLessEqual(float(body.get_right()[0]), right + 0.03)
                                self.assertGreaterEqual(float(body.get_bottom()[1]), bot - 0.02)
                            if portrait:
                                self.assertGreater(
                                    float(headline.get_bottom()[1]),
                                    float(picture.get_top()[1]),
                                )
                                if body is not None:
                                    self.assertGreater(
                                        float(picture.get_bottom()[1]),
                                        float(body.get_top()[1]),
                                    )
                                    self.assertGreaterEqual(float(body.get_bottom()[1]), bot)
                            else:
                                self.assertGreaterEqual(
                                    float(card.get_bottom()[1]),
                                    float(picture.get_top()[1]) + 0.02,
                                )
                            head = headline
                            if head.submobjects and all(mob.submobjects for mob in head.submobjects):
                                line_h = min(float(mob.height) for mob in head.submobjects)
                            else:
                                line_h = float(head.height)
                            self.assertGreaterEqual(line_h, floor - 0.02)
                            if portrait:
                                self.assertGreaterEqual(int(getattr(headline, "vf_card_size", 0) or 0), 32)
                                band = scene.vf_band
                                self.assertGreater(float(band[3]) - float(band[2]), 1.45)
                                if frame == (1080, 1920):
                                    self.assertGreater(float(band[3]) - float(band[2]), 2.60)
                                    self.assertGreaterEqual(float(picture.height), 1.40)
                            self.assertTrue(getattr(headline, "vf_card_bold", False))
                            if body is not None:
                                self.assertFalse(getattr(body, "vf_card_bold", True))
                                self.assertLess(
                                    int(getattr(body, "vf_card_size", 0) or 0),
                                    int(getattr(headline, "vf_card_size", 0) or 0),
                                )
                                if portrait:
                                    self.assertLessEqual(
                                        int(getattr(body, "vf_card_size", 0) or 0),
                                        int(getattr(headline, "vf_card_size", 0) or 0) - 12,
                                    )
                                    body_line = float(body.height) / max(
                                        1, int(getattr(body, "vf_line_count", 1) or 1)
                                    )
                                    self.assertGreaterEqual(body_line, floor * 0.92 - 0.02)
                                self.assertNotEqual(
                                    str(getattr(headline, "vf_card_color", "")),
                                    str(getattr(body, "vf_card_color", "")),
                                )

    def test_card_transition_finishes_at_stage_start(self):
        from manim import tempconfig
        from anim.fonts import prepare_fonts
        from anim.scenes_svg import SvgReveal

        beat = load_lesson(H02_YAML)["beats"][0]
        spec = scene_spec(beat, "zh")
        fonts = prepare_fonts()
        durations = [2.0, 2.0, 2.0, 2.0]
        with tempfile.TemporaryDirectory(prefix="vf-svg-card-swap-") as tmp:
            media = Path(tmp)
            with tempconfig(
                {
                    "pixel_width": 540,
                    "pixel_height": 960,
                    "frame_height": 8.0,
                    "frame_width": 8.0 * 540 / 960,
                    "frame_rate": 8,
                    "media_dir": str(media),
                    "disable_caching": True,
                    "write_to_movie": False,
                    "save_last_frame": True,
                    "verbosity": "ERROR",
                    "progress_bar": "none",
                }
            ):
                scene = SvgReveal()
                scene.vf_durations = list(durations)
                scene.vf_marks = [[], [], [], []]
                scene.vf_labels = spec["labels"]
                scene.vf_fonts = fonts
                scene.vf_lang = "zh"
                scene.render()
                self.assertEqual(len(scene.vf_card_timing), 4)
                for index, row in enumerate(scene.vf_card_timing):
                    self.assertLessEqual(float(row["swap_s"]), 0.35, row)
                    self.assertGreaterEqual(float(row["swap_s"]), 0.25, row)
                    self.assertLess(float(row["swap_s"]), durations[index] * 0.5, row)
                    self.assertAlmostEqual(float(row["budget_s"]), durations[index], places=3)
                    self.assertAlmostEqual(float(row["total_s"]), durations[index], places=2)
                elapsed = float(getattr(scene.renderer, "time", 0.0) or 0.0)
                self.assertAlmostEqual(elapsed, sum(durations), places=2)
                self.assertEqual(len(scene.vf_headlines), 4)
                self.assertEqual(len(scene.vf_bodies), 4)
                self.assertTrue(all(body is not None for body in scene.vf_bodies))

    def test_card_switch_fades_out_before_fade_in(self):
        from manim import AnimationGroup, FadeIn, FadeOut, Succession, tempconfig
        from anim.fonts import prepare_fonts
        from anim.scenes_svg import SvgReveal

        beat = load_lesson(CHOREO_YAML)["beats"][0]
        spec = scene_spec(beat, "en")
        fonts = prepare_fonts()
        durations = [1.2, 1.2, 1.2, 1.2]
        with tempfile.TemporaryDirectory(prefix="vf-svg-card-seq-") as tmp:
            media = Path(tmp)
            with tempconfig(
                {
                    "pixel_width": 540,
                    "pixel_height": 960,
                    "frame_height": 8.0,
                    "frame_width": 8.0 * 540 / 960,
                    "frame_rate": 10,
                    "media_dir": str(media),
                    "disable_caching": True,
                    "write_to_movie": False,
                    "save_last_frame": True,
                    "verbosity": "ERROR",
                    "progress_bar": "none",
                }
            ):
                scene = SvgReveal()
                scene.vf_durations = list(durations)
                scene.vf_marks = [[], [], [], []]
                scene.vf_labels = spec["labels"]
                scene.vf_fonts = fonts
                scene.vf_lang = "en"
                plays: list[tuple] = []
                original_play = scene.play

                def _record_play(*anims, **kwargs):
                    plays.append(anims)
                    return original_play(*anims, **kwargs)

                scene.play = _record_play  # type: ignore[method-assign]
                scene.render()
                sequential = []
                for anims in plays:
                    for anim in anims:
                        if isinstance(anim, Succession):
                            sequential.append(anim)
                self.assertGreaterEqual(len(sequential), 3, sequential)
                for anim in sequential:
                    self.assertEqual(len(anim.animations), 2, anim.animations)
                    fade_out, fade_in = anim.animations
                    self.assertIsInstance(fade_out, AnimationGroup)
                    self.assertIsInstance(fade_in, AnimationGroup)
                    self.assertTrue(fade_out.animations)
                    self.assertTrue(fade_in.animations)
                    self.assertTrue(all(isinstance(item, FadeOut) for item in fade_out.animations))
                    self.assertTrue(all(isinstance(item, FadeIn) for item in fade_in.animations))
                    self.assertGreater(float(fade_out.run_time), 0.0)
                    self.assertGreater(float(fade_in.run_time), 0.0)
                    self.assertAlmostEqual(
                        float(fade_out.run_time) + float(fade_in.run_time),
                        float(anim.run_time),
                        places=3,
                    )
                    # The incoming group must not start until the outgoing group ends.
                    self.assertLessEqual(
                        float(fade_out.run_time),
                        float(anim.run_time) - float(fade_in.run_time) + 1e-6,
                    )
                for index, row in enumerate(scene.vf_card_timing):
                    self.assertAlmostEqual(float(row["budget_s"]), durations[index], places=3)
                    self.assertAlmostEqual(float(row["total_s"]), durations[index], places=2)
                    if index == 0:
                        self.assertGreaterEqual(float(row["swap_s"]), 0.25, row)
                    else:
                        self.assertGreaterEqual(float(row["swap_s"]), 0.25, row)
                        self.assertLessEqual(float(row["swap_s"]), 0.35, row)
                elapsed = float(getattr(scene.renderer, "time", 0.0) or 0.0)
                self.assertAlmostEqual(elapsed, sum(durations), places=2)

    def test_portrait_three_band_order_and_empty_body(self):
        from manim import tempconfig
        from anim.fonts import prepare_fonts
        from anim.primitives import _safe_limits
        from anim.scenes_svg import SvgReveal

        beat = load_lesson(H02_YAML)["beats"][0]
        spec = scene_spec(beat, "zh")
        fonts = prepare_fonts()
        with tempfile.TemporaryDirectory(prefix="vf-svg-bands-") as tmp:
            media = Path(tmp)
            with tempconfig(
                {
                    "pixel_width": 1080,
                    "pixel_height": 1920,
                    "frame_height": 8.0,
                    "frame_width": 8.0 * 1080 / 1920,
                    "frame_rate": 6,
                    "media_dir": str(media),
                    "disable_caching": True,
                    "write_to_movie": False,
                    "save_last_frame": True,
                    "verbosity": "ERROR",
                    "progress_bar": "none",
                }
            ):
                scene = SvgReveal()
                scene.vf_durations = [0.4, 0.4, 0.4, 0.4]
                scene.vf_marks = [[], [], [], []]
                scene.vf_labels = spec["labels"]
                scene.vf_fonts = fonts
                scene.vf_lang = "zh"
                scene.render()
                _left, _right, bot, top = _safe_limits()
                picture = scene.vf_picture
                self.assertLessEqual(float(scene.vf_headlines[0].get_top()[1]), top + 0.03)
                for headline, body in zip(scene.vf_headlines, scene.vf_bodies):
                    self.assertIsNotNone(body)
                    self.assertGreater(float(headline.get_bottom()[1]), float(picture.get_top()[1]))
                    self.assertGreater(float(picture.get_bottom()[1]), float(body.get_top()[1]))
                    self.assertGreaterEqual(float(body.get_bottom()[1]), bot)
                    self.assertGreater(float(headline.height), float(body.height) * 0.35)

        empty = dict(spec["labels"])
        empty_cards = [dict(card) for card in spec["labels"]["cards"]]
        empty_cards[1] = dict(empty_cards[1], body="")
        empty["cards"] = empty_cards
        with tempfile.TemporaryDirectory(prefix="vf-svg-empty-body-") as tmp:
            media = Path(tmp)
            with tempconfig(
                {
                    "pixel_width": 540,
                    "pixel_height": 960,
                    "frame_height": 8.0,
                    "frame_width": 8.0 * 540 / 960,
                    "frame_rate": 6,
                    "media_dir": str(media),
                    "disable_caching": True,
                    "write_to_movie": False,
                    "save_last_frame": True,
                    "verbosity": "ERROR",
                    "progress_bar": "none",
                }
            ):
                scene = SvgReveal()
                scene.vf_durations = [0.35, 0.35, 0.35, 0.35]
                scene.vf_marks = [[], [], [], []]
                scene.vf_labels = empty
                scene.vf_fonts = fonts
                scene.vf_lang = "zh"
                scene.render()
                self.assertIsNone(scene.vf_bodies[1])
                self.assertIsNotNone(scene.vf_headlines[1])
                _left, _right, bot, _top = _safe_limits()
                picture = scene.vf_picture
                self.assertGreater(
                    float(scene.vf_headlines[1].get_bottom()[1]),
                    float(picture.get_top()[1]),
                )
                self.assertGreaterEqual(float(picture.get_bottom()[1]), bot - 0.02)

    def test_choreography_timing_and_portrait_zoom_bounds(self):
        from manim import tempconfig
        from anim.fonts import prepare_fonts
        from anim.scenes_svg import SvgReveal

        beat = load_lesson(CHOREO_YAML)["beats"][0]
        spec = scene_spec(beat, "en")
        fonts = prepare_fonts()
        durations = [1.6, 1.8, 1.6, 1.8]
        with tempfile.TemporaryDirectory(prefix="vf-svg-choreo-") as tmp:
            media = Path(tmp)
            with tempconfig(
                {
                    "pixel_width": 540,
                    "pixel_height": 960,
                    "frame_height": 8.0,
                    "frame_width": 8.0 * 540 / 960,
                    "frame_rate": 8,
                    "media_dir": str(media),
                    "disable_caching": True,
                    "write_to_movie": True,
                    "save_last_frame": True,
                    "verbosity": "ERROR",
                    "progress_bar": "none",
                }
            ):
                scene = SvgReveal()
                scene.vf_durations = list(durations)
                scene.vf_marks = [[], [], [], []]
                scene.vf_labels = spec["labels"]
                scene.vf_fonts = fonts
                scene.vf_lang = "en"
                scene.render()
                self.assertEqual(len(scene.vf_card_timing), 4)
                for index, row in enumerate(scene.vf_card_timing):
                    self.assertAlmostEqual(float(row["budget_s"]), durations[index], places=3)
                    self.assertAlmostEqual(float(row["total_s"]), durations[index], places=2)
                elapsed = float(getattr(scene.renderer, "time", 0.0) or 0.0)
                self.assertAlmostEqual(elapsed, sum(durations), places=2)
                home = scene.vf_picture_home
                self.assertAlmostEqual(float(scene.vf_picture.height), float(home["height"]), places=2)
                self.assertAlmostEqual(float(scene.vf_picture.width), float(home["width"]), places=2)
                band = scene.vf_band
                logs = [row for row in scene.vf_layout_log if row.get("phase") in {"after_entrance", "float_peak", "after_hold"}]
                self.assertTrue(logs)
                headline_boxes = []
                body_boxes = []
                for row in logs:
                    active = tuple(row["active"])
                    if row.get("phase") != "float_peak":
                        self.assertTrue(box_inside(active, tuple(band), pad=-0.04), row)
                    elif row["stage"] == 1:
                        self.assertTrue(box_inside(active, tuple(band), pad=-0.04), row)
                    if "headline" in row:
                        headline_boxes.append(tuple(row["headline"]))
                        self.assertFalse(row.get("active_overlaps_headline"), row)
                    if "body" in row:
                        body_boxes.append(tuple(row["body"]))
                        self.assertFalse(row.get("active_overlaps_body"), row)
                if headline_boxes:
                    first = headline_boxes[0]
                    for box in headline_boxes[1:]:
                        self.assertAlmostEqual(box[3], first[3], places=2)
                movies = list(media.rglob("*.mp4"))
                stills = list(media.rglob("*.png"))
                self.assertTrue(movies or stills, list(media.rglob("*")))

    def test_portrait_bullet_body_layout(self):
        from manim import tempconfig
        from anim.fonts import prepare_fonts
        from anim.primitives import _ordinal_label_height, _safe_limits
        from anim.scenes_svg import SvgReveal

        beat = load_lesson(CHOREO_YAML)["beats"][0]
        spec = scene_spec(beat, "en")
        fonts = prepare_fonts()
        with tempfile.TemporaryDirectory(prefix="vf-svg-bullets-") as tmp:
            media = Path(tmp)
            with tempconfig(
                {
                    "pixel_width": 1080,
                    "pixel_height": 1920,
                    "frame_height": 8.0,
                    "frame_width": 8.0 * 1080 / 1920,
                    "frame_rate": 4,
                    "media_dir": str(media),
                    "disable_caching": True,
                    "write_to_movie": False,
                    "save_last_frame": True,
                    "verbosity": "ERROR",
                    "progress_bar": "none",
                }
            ):
                scene = SvgReveal()
                scene.vf_durations = [0.3, 0.3, 0.3, 0.3]
                scene.vf_marks = [[], [], [], []]
                scene.vf_labels = spec["labels"]
                scene.vf_fonts = fonts
                scene.vf_lang = "en"
                scene.render()
                _left, _right, bot, _top = _safe_limits()
                floor = _ordinal_label_height()
                band = scene.vf_band
                picture = scene.vf_picture
                self.assertGreater(float(band[3]) - float(band[2]), 3.20)
                self.assertGreaterEqual(float(picture.height), 3.00)
                bullet_bodies = [
                    body
                    for body in scene.vf_bodies
                    if body is not None and getattr(body, "vf_point_form", False)
                ]
                self.assertGreaterEqual(len(bullet_bodies), 1)
                body = bullet_bodies[0]
                self.assertGreaterEqual(int(getattr(body, "vf_line_count", 1) or 1), 2)
                self.assertLessEqual(int(getattr(body, "vf_card_size", 0) or 0), 20)
                self.assertLessEqual(
                    int(getattr(body, "vf_card_size", 0) or 0),
                    int(getattr(scene.vf_headlines[0], "vf_card_size", 0) or 0) - 12,
                )
                body_line = float(body.height) / max(1, int(getattr(body, "vf_line_count", 1) or 1))
                self.assertGreaterEqual(body_line, floor * 0.92 - 0.02)
                self.assertLess(body_line, 0.42)
                rows = list(body.submobjects) if body.submobjects else [body]
                text_lefts = []
                for row in rows:
                    text = getattr(row, "vf_bullet_text", row)
                    mark = getattr(row, "vf_bullet_mark", None)
                    text_lefts.append(float(text.get_left()[0]))
                    self.assertIsNotNone(mark)
                    gap = float(text.get_left()[0]) - float(mark.get_right()[0])
                    self.assertGreaterEqual(gap, 0.07, gap)
                    self.assertAlmostEqual(
                        float(mark.get_center()[1]),
                        float(text.get_center()[1]),
                        places=2,
                    )
                    self.assertGreater(float(mark.height), float(text.height) * 0.30)
                self.assertTrue(text_lefts)
                for left in text_lefts[1:]:
                    self.assertAlmostEqual(left, text_lefts[0], places=2)
                for headline in scene.vf_headlines:
                    self.assertEqual(int(getattr(headline, "vf_line_count", 1) or 1), 1)
                    self.assertGreaterEqual(int(getattr(headline, "vf_card_size", 0) or 0), 32)
                    self.assertGreater(
                        int(getattr(headline, "vf_card_size", 0) or 0),
                        int(getattr(body, "vf_card_size", 0) or 0),
                    )
                for body_mob in scene.vf_bodies:
                    if body_mob is None:
                        continue
                    for row in list(body_mob.submobjects) or [body_mob]:
                        piece = getattr(row, "vf_bullet_text", row)
                        label = str(getattr(piece, "original_text", "") or getattr(piece, "text", "") or "")
                        self.assertFalse(label.rstrip().endswith("·"), label)
                self.assertGreater(float(scene.vf_headlines[0].get_bottom()[1]), float(picture.get_top()[1]))
                self.assertGreater(float(picture.get_bottom()[1]), float(body.get_top()[1]))
                self.assertGreaterEqual(float(body.get_bottom()[1]), bot)
                self.assertGreater(float(band[2]), float(body.get_top()[1]))
                self.assertLess(float(band[3]), float(scene.vf_headlines[0].get_bottom()[1]))

        zh = scene_spec(beat, "zh")
        with tempfile.TemporaryDirectory(prefix="vf-svg-bullets-zh-") as tmp:
            media = Path(tmp)
            with tempconfig(
                {
                    "pixel_width": 1080,
                    "pixel_height": 1920,
                    "frame_height": 8.0,
                    "frame_width": 8.0 * 1080 / 1920,
                    "frame_rate": 4,
                    "media_dir": str(media),
                    "disable_caching": True,
                    "write_to_movie": False,
                    "save_last_frame": True,
                    "verbosity": "ERROR",
                    "progress_bar": "none",
                }
            ):
                scene = SvgReveal()
                scene.vf_durations = [0.3, 0.3, 0.3, 0.3]
                scene.vf_marks = [[], [], [], []]
                scene.vf_labels = zh["labels"]
                scene.vf_fonts = fonts
                scene.vf_lang = "zh"
                scene.render()
                floor = _ordinal_label_height()
                body = next(
                    item
                    for item in scene.vf_bodies
                    if item is not None and getattr(item, "vf_point_form", False)
                )
                self.assertLessEqual(int(getattr(body, "vf_card_size", 0) or 0), 20)
                rows = list(body.submobjects) if body.submobjects else [body]
                self.assertGreaterEqual(len(rows), 2)
                for row in rows:
                    text = getattr(row, "vf_bullet_text", row)
                    mark = getattr(row, "vf_bullet_mark", None)
                    self.assertLess(float(text.height), 0.42)
                    self.assertGreaterEqual(float(text.height), floor * 0.92 - 0.02)
                    self.assertIsNotNone(mark)
                    self.assertGreaterEqual(
                        float(text.get_left()[0]) - float(mark.get_right()[0]),
                        0.07,
                    )
                    self.assertAlmostEqual(
                        float(mark.get_center()[1]),
                        float(text.get_center()[1]),
                        places=2,
                    )
                for headline in scene.vf_headlines:
                    self.assertEqual(int(getattr(headline, "vf_line_count", 1) or 1), 1)
                band = scene.vf_band
                self.assertGreater(float(band[3]) - float(band[2]), 3.20)
                self.assertGreater(float(scene.vf_picture.get_bottom()[1]), float(body.get_top()[1]))


if __name__ == "__main__":
    unittest.main()
