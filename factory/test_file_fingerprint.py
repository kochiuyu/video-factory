"""File fingerprints use size and nanosecond mtime so same-second rewrites miss cache."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cache import digest_obj, file_fingerprint


def _set_mtime_ns(path: Path, mtime_ns: int) -> None:
    os.utime(path, ns=(mtime_ns, mtime_ns))


class FileFingerprintTests(unittest.TestCase):
    def test_missing_file_stays_marked_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "gone.mp4"
            self.assertEqual(
                file_fingerprint(missing),
                {"path": "gone.mp4", "missing": True},
            )

    def test_identical_size_and_mtime_ns_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.mp4"
            path.write_bytes(b"same-bytes")
            stamped = 1_700_000_000_123_456_789
            _set_mtime_ns(path, stamped)
            first = file_fingerprint(path)
            self.assertEqual(first["path"], "clip.mp4")
            self.assertEqual(first["size"], len(b"same-bytes"))
            self.assertEqual(first["mtime_ns"], path.stat().st_mtime_ns)
            self.assertNotIn("mtime", first)
            self.assertNotIn("missing", first)
            path.write_bytes(b"same-bytes")
            _set_mtime_ns(path, stamped)
            second = file_fingerprint(path)
            self.assertEqual(first, second)
            self.assertEqual(digest_obj(first), digest_obj(second))

    def test_same_size_and_second_with_different_nanoseconds_differ(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.mp4"
            path.write_bytes(b"rewrite-me")
            first_ns = 1_700_000_000_100_000_000
            second_ns = 1_700_000_000_900_000_000
            _set_mtime_ns(path, first_ns)
            first = file_fingerprint(path)
            path.write_bytes(b"rewrite-me")
            _set_mtime_ns(path, second_ns)
            second = file_fingerprint(path)
            self.assertEqual(first["size"], second["size"])
            self.assertEqual(first["mtime_ns"] // 1_000_000_000, second["mtime_ns"] // 1_000_000_000)
            self.assertNotEqual(first["mtime_ns"], second["mtime_ns"])
            self.assertNotEqual(first, second)
            self.assertNotEqual(digest_obj(first), digest_obj(second))
            self.assertEqual(int(path.stat().st_mtime), second_ns // 1_000_000_000)


if __name__ == "__main__":
    unittest.main()
