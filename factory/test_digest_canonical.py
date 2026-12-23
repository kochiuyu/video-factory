"""Canonical digests for nested cache payloads and drawing keys.

These tests do not import Manim. Temporary files are closed before the
directory is removed, so the same cases run on Ubuntu and Windows.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from anim.cache import cache_key, drawing_digest
from cache import canonical_obj, digest_obj, sha256_obj
from manifest import _drawing_digest


FACTORY = Path(__file__).resolve().parent


@dataclass
class _Stamp:
    path: Path
    weight: float
    tags: tuple[str, ...]


class _Unstable:
    pass


def _legacy_digest(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _legacy_sha256(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class CanonicalDigestTests(unittest.TestCase):
    def test_json_native_payloads_keep_historical_digests(self) -> None:
        payloads = [
            {"b": 1, "a": [1, 2.5, "x", True, None]},
            {"spec": {"scene": "shape_line", "lang": "en"}, "drawing": "abc"},
            [1, {"z": 2, "a": 3}],
            {1: "a", 2: "b"},
            {"t": (1, 2)},
        ]
        for payload in payloads:
            self.assertEqual(digest_obj(payload), _legacy_digest(payload), payload)
            self.assertEqual(sha256_obj(payload), _legacy_sha256(payload), payload)

    def test_key_reordering_and_nested_structures_are_stable(self) -> None:
        first = {"b": {"z": [1, {"k": 2, "a": 3}], "a": 1}, "a": 0}
        second = {"a": 0, "b": {"a": 1, "z": [1, {"a": 3, "k": 2}]}}
        self.assertEqual(digest_obj(first), digest_obj(second))
        self.assertEqual(sha256_obj(first), sha256_obj(second))
        self.assertEqual(canonical_obj(first), canonical_obj(second))

    def test_non_string_keys_tuples_sets_paths_and_dataclasses(self) -> None:
        nested = {
            2: ("x", Path("slides") / "en" / "01.png"),
            "meta": {
                "flags": {"b", "a"},
                "frozen": frozenset([3, 1, 2]),
                "stamp": _Stamp(Path("lessons") / "ACC" / "ACC-01.yaml", -0.0, ("en", "zh")),
            },
        }
        twin = {
            "meta": {
                "stamp": _Stamp(Path("lessons/ACC/ACC-01.yaml"), 0.0, ("en", "zh")),
                "frozen": frozenset([2, 3, 1]),
                "flags": {"a", "b"},
            },
            2: ["x", "slides/en/01.png"],
        }
        digest = digest_obj(nested)
        self.assertEqual(digest, digest_obj(twin))
        self.assertEqual(sha256_obj(nested), sha256_obj(twin))
        canon = canonical_obj(nested)
        self.assertEqual(canon["2"][1], "slides/en/01.png")
        self.assertEqual(canon["meta"]["flags"], ["a", "b"])
        self.assertEqual(canon["meta"]["frozen"], [1, 2, 3])
        self.assertEqual(canon["meta"]["stamp"]["path"], "lessons/ACC/ACC-01.yaml")
        self.assertEqual(canon["meta"]["stamp"]["weight"], 0.0)
        self.assertNotIn("\\", json.dumps(canon))

    def test_path_and_str_share_a_digest_and_mutation_changes_it(self) -> None:
        as_path = {"file": Path("factory") / "cache.py", "n": 1}
        as_str = {"n": 1, "file": "factory/cache.py"}
        self.assertEqual(digest_obj(as_path), digest_obj(as_str))
        changed = {"file": Path("factory") / "modules.py", "n": 1}
        self.assertNotEqual(digest_obj(as_path), digest_obj(changed))
        self.assertNotEqual(digest_obj({"n": 1}), digest_obj({"n": 2}))

    def test_signed_zero_nan_and_infinities_are_stable(self) -> None:
        self.assertEqual(digest_obj({"x": -0.0}), digest_obj({"x": 0.0}))
        self.assertEqual(digest_obj({"x": float("nan")}), digest_obj({"x": math.nan}))
        self.assertEqual(digest_obj({"x": float("inf")}), digest_obj({"x": math.inf}))
        self.assertNotEqual(digest_obj({"x": float("inf")}), digest_obj({"x": float("-inf")}))
        self.assertEqual(canonical_obj(-0.0), 0.0)

    def test_unstable_repr_and_cycles_do_not_hash_memory_addresses(self) -> None:
        with self.assertRaises(TypeError):
            digest_obj({"obj": _Unstable()})
        cycle: dict = {}
        cycle["self"] = cycle
        with self.assertRaises(ValueError):
            digest_obj(cycle)
        first = digest_obj({"label": "same"})
        second = digest_obj({"label": "same"})
        self.assertEqual(first, second)
        self.assertNotIn("0x", first)

    def test_drawing_digest_matches_manifest_and_cache_key_ignores_spec_key_order(self) -> None:
        digest = drawing_digest()
        self.assertEqual(len(digest), 20)
        self.assertEqual(digest, drawing_digest())
        self.assertEqual(digest, _drawing_digest())
        spec_a = {"scene": "shape_line", "lang": "en", "labels": {"b": "B", "a": "A"}}
        spec_b = {"labels": {"a": "A", "b": "B"}, "lang": "en", "scene": "shape_line"}
        key_a = cache_key(spec_a, [1.0, 2.0], "en", (1920, 1080), "0.0")
        key_b = cache_key(spec_b, [1.0, 2.0], "en", (1920, 1080), "0.0")
        self.assertEqual(key_a, key_b)
        mutated = cache_key({**spec_a, "scene": "shape_circle"}, [1.0, 2.0], "en", (1920, 1080), "0.0")
        self.assertNotEqual(key_a, mutated)

    def test_drawing_digest_uses_posix_relative_names_in_a_temp_tree(self) -> None:
        with tempfile.TemporaryDirectory(prefix="vf-digest-canon-") as tmp:
            root = Path(tmp)
            (root / "anim").mkdir()
            (root / "scene_registry").mkdir()
            (root / "anim" / "cache.py").write_text("CACHE = 1\n", encoding="utf-8")
            (root / "scene_registry" / "__init__.py").write_text("REG = 1\n", encoding="utf-8")
            (root / "everyday_draw.py").write_text("DRAW = 1\n", encoding="utf-8")
            before = drawing_digest(root)
            self.assertEqual(before, drawing_digest(root))
            (root / "everyday_draw.py").write_text("DRAW = 2\n", encoding="utf-8")
            self.assertNotEqual(drawing_digest(root), before)


class LayoutVersionUnchangedTests(unittest.TestCase):
    def test_layout_version_is_not_bumped_by_digest_canonicalization(self) -> None:
        from slides.stamps import LAYOUT_VERSION

        self.assertEqual(LAYOUT_VERSION, "2026-12-23-wave7-full-portrait-fit-v1")
        stamps = (FACTORY / "slides" / "stamps.py").read_text(encoding="utf-8")
        self.assertIn('LAYOUT_VERSION = "2026-12-23-wave7-full-portrait-fit-v1"', stamps)


if __name__ == "__main__":
    unittest.main()
