"""Cache-key and stamp invariants: content hashes, path spelling, line endings.

Recent rebuild work keyed fingerprints by size and SHA-256 rather than mtime,
and canonical digests treat Windows and POSIX path spellings as the same
cache identity. These properties lock that whole class.
"""

from __future__ import annotations

import hashlib
import os
import random
import tempfile
import unittest
from pathlib import Path

from cache import canonical_obj, digest_obj, file_fingerprint, file_sha256, sha256_obj
from slides.stamps import beat_stamp, lesson_stamp
from theme import load_theme


SEED = 20261225


def _lesson(**extra) -> dict:
    lesson = {
        "id": "STAMP-INV",
        "title_en": "Stamp",
        "title_zh": "戳",
        "title_zh_hk": "戳",
        "beats": [{
            "id": "opening",
            "visual": "title_card",
            "seconds": 8,
            "title_en": "Stamp",
            "title_zh": "戳",
            "title_zh_hk": "戳",
            "en": "Keep the clip.",
            "zh": "留下片段。",
            "zh_hk": "留低片段。",
        }],
    }
    lesson.update(extra)
    return lesson


class FingerprintInvariant(unittest.TestCase):
    def test_fingerprint_tracks_bytes_across_mtime_and_crlf(self) -> None:
        rng = random.Random(SEED)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(8):
                path = root / f"clip-{index}.bin"
                payload = bytes(rng.randrange(256) for _ in range(rng.randint(8, 400)))
                path.write_bytes(payload)
                first = file_fingerprint(path)
                os.utime(path, ns=(1_700_000_000_000_000_000 + index, 1_700_000_000_000_000_000 + index))
                second = file_fingerprint(path)
                self.assertEqual(first, second)
                self.assertEqual(first["sha256"], hashlib.sha256(payload).hexdigest())
                mutated = payload[:-1] + bytes([(payload[-1] + 1) % 256])
                path.write_bytes(mutated)
                self.assertNotEqual(file_fingerprint(path)["sha256"], first["sha256"])

            lf = root / "lesson.yaml"
            crlf = root / "lesson-crlf.yaml"
            lf.write_bytes(b"id: A\nbeats: []\n")
            crlf.write_bytes(b"id: A\r\nbeats: []\r\n")
            self.assertNotEqual(file_sha256(lf), file_sha256(crlf))
            self.assertNotEqual(file_fingerprint(lf), file_fingerprint(crlf))

    def test_missing_fingerprint_uses_the_file_name_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nested" / "gone.wav"
            stamped = file_fingerprint(missing)
            self.assertEqual(stamped, {"path": "gone.wav", "missing": True})
            self.assertNotIn("\\", stamped["path"])
            self.assertNotIn("/", stamped["path"])


class CanonicalDigestInvariant(unittest.TestCase):
    def test_seeded_key_order_and_path_spelling_do_not_change_the_digest(self) -> None:
        rng = random.Random(SEED)
        for _ in range(20):
            keys = [f"k{index}" for index in range(rng.randint(2, 6))]
            rng.shuffle(keys)
            payload = {key: rng.randint(0, 50) for key in keys}
            shuffled = {key: payload[key] for key in reversed(list(payload))}
            self.assertEqual(digest_obj(payload), digest_obj(shuffled))
            self.assertEqual(sha256_obj(payload), sha256_obj(shuffled))
        posix = {"file": Path("slides") / "en" / "01_slide-01.png"}
        mixed = {"file": "slides/en/01_slide-01.png"}
        self.assertEqual(canonical_obj(posix)["file"], "slides/en/01_slide-01.png")
        self.assertEqual(digest_obj(posix), digest_obj(mixed))
        self.assertNotIn("\\", canonical_obj(posix)["file"])

    def test_integer_and_float_seconds_are_distinct_digest_inputs(self) -> None:
        self.assertNotEqual(digest_obj({"seconds": 8}), digest_obj({"seconds": 8.0}))
        self.assertNotEqual(sha256_obj({"seconds": 44}), sha256_obj({"seconds": 44.0}))


class LessonStampInvariant(unittest.TestCase):
    def setUp(self) -> None:
        self.theme = load_theme("cuhk-navy")

    def test_stamp_changes_when_paint_inputs_change_and_ignores_mtime(self) -> None:
        lesson = _lesson()
        baseline = lesson_stamp(lesson, self.theme, "en", None, True)
        beat = lesson["beats"][0]
        beat_base = beat_stamp(beat, "en", None, self.theme, 0, lesson=lesson)
        mutations = (
            {"title_en": "Changed"},
            {"format": "9:16"},
            {"slide_style": "focus"},
        )
        for extra in mutations:
            with self.subTest(extra=extra):
                changed = _lesson(**extra)
                self.assertNotEqual(lesson_stamp(changed, self.theme, "en", None, True), baseline)
        spoken = _lesson()
        spoken["beats"][0]["en"] = "Different speech."
        self.assertNotEqual(lesson_stamp(spoken, self.theme, "en", None, True), baseline)
        timed = _lesson()
        timed["beats"][0]["seconds"] = 9
        self.assertNotEqual(
            beat_stamp(timed["beats"][0], "en", None, self.theme, 0, lesson=timed),
            beat_base,
        )
        floated = _lesson()
        floated["beats"][0]["seconds"] = 8.0
        self.assertNotEqual(
            lesson_stamp(floated, self.theme, "en", None, True),
            baseline,
        )
        self.assertEqual(lesson_stamp(lesson, self.theme, "en", None, True), baseline)
        self.assertNotEqual(lesson_stamp(lesson, self.theme, "zh", None, True), baseline)

    def test_declared_languages_do_not_need_to_bust_an_unchanged_english_stamp(self) -> None:
        plain = _lesson()
        declared = _lesson(languages=["en"])
        # languages selects which tracks to build; the English paint payload is
        # the beat list. The stamp follows beats, so adding the same English
        # declaration must not invent a second cache identity for those beats.
        self.assertEqual(
            lesson_stamp(plain, self.theme, "en", None, True),
            lesson_stamp(declared, self.theme, "en", None, True),
        )


if __name__ == "__main__":
    unittest.main()
