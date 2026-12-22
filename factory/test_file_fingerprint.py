"""File fingerprints follow size and SHA-256 so copies stay warm and rewrites miss."""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cache import digest_obj, file_fingerprint, file_sha256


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

    def test_fingerprint_uses_size_and_sha256_not_mtime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.mp4"
            payload = b"same-bytes"
            path.write_bytes(payload)
            stamped = 1_700_000_000_123_456_789
            _set_mtime_ns(path, stamped)
            first = file_fingerprint(path)
            self.assertEqual(first["path"], "clip.mp4")
            self.assertEqual(first["size"], len(payload))
            self.assertEqual(first["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(first["sha256"], file_sha256(path))
            self.assertNotIn("mtime_ns", first)
            self.assertNotIn("mtime", first)
            self.assertNotIn("missing", first)
            path.write_bytes(payload)
            _set_mtime_ns(path, stamped)
            second = file_fingerprint(path)
            self.assertEqual(first, second)
            self.assertEqual(digest_obj(first), digest_obj(second))

    def test_same_bytes_with_new_mtime_ns_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.mp4"
            path.write_bytes(b"rewrite-me")
            first_ns = 1_700_000_000_100_000_000
            second_ns = 1_700_000_000_900_000_000
            _set_mtime_ns(path, first_ns)
            first = file_fingerprint(path)
            before = path.stat().st_mtime_ns
            _set_mtime_ns(path, second_ns)
            second = file_fingerprint(path)
            self.assertNotEqual(path.stat().st_mtime_ns, before)
            self.assertEqual(first, second)
            self.assertEqual(digest_obj(first), digest_obj(second))
            copied = Path(tmp) / "copy" / "clip.mp4"
            copied.parent.mkdir()
            copied.write_bytes(path.read_bytes())
            _set_mtime_ns(copied, first_ns)
            self.assertEqual(file_fingerprint(copied), first)

    def test_same_size_different_bytes_with_restored_mtime_differ(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "clip.mp4"
            path.write_bytes(b"rewrite-aa")
            # Windows stores mtimes in 100 ns units, so restore the value the
            # filesystem actually kept rather than the requested nanoseconds.
            _set_mtime_ns(path, 1_700_000_000_123_456_700)
            stamped = path.stat().st_mtime_ns
            first = file_fingerprint(path)
            path.write_bytes(b"rewrite-bb")
            _set_mtime_ns(path, stamped)
            second = file_fingerprint(path)
            self.assertEqual(first["size"], second["size"])
            self.assertEqual(path.stat().st_mtime_ns, stamped)
            self.assertNotEqual(first["sha256"], second["sha256"])
            self.assertNotEqual(first, second)
            self.assertNotEqual(digest_obj(first), digest_obj(second))

    def test_streaming_hash_matches_full_read_for_chunked_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "large.bin"
            payload = (b"chunk-0123456789abcdef" * 8000) + b"tail"
            self.assertGreater(len(payload), 64 * 1024)
            path.write_bytes(payload)
            self.assertEqual(file_sha256(path), hashlib.sha256(payload).hexdigest())
            self.assertEqual(file_fingerprint(path)["sha256"], hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    unittest.main()
