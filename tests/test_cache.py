import tempfile
import unittest
from pathlib import Path

from app.explore.cache import DiskCache


class FakeClock:
    def __init__(self, now: float = 1_000_000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


class DiskCacheTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.clock = FakeClock()
        self.cache = DiskCache(self.folder.name, clock=self.clock)

    def tearDown(self):
        self.folder.cleanup()

    def test_returns_what_was_stored(self):
        self.cache.set("GET https://api.mangadex.org/manga?title=x", b"dados")
        self.assertEqual(self.cache.get("GET https://api.mangadex.org/manga?title=x", max_age=60), b"dados")

    def test_missing_key(self):
        self.assertIsNone(self.cache.get("nada", max_age=60))

    def test_expired_entry_is_ignored_but_kept_for_stale_reads(self):
        self.cache.set("chave", b"antigo")
        self.clock.now += 61
        self.assertIsNone(self.cache.get("chave", max_age=60))
        self.assertEqual(self.cache.get("chave"), b"antigo")

    def test_overwrite_renews_the_entry(self):
        self.cache.set("chave", b"um")
        self.clock.now += 100
        self.cache.set("chave", b"dois")
        self.assertEqual(self.cache.get("chave", max_age=60), b"dois")

    def test_prune_removes_only_old_entries(self):
        self.cache.set("velha", b"1")
        self.clock.now += 1000
        self.cache.set("nova", b"2")
        self.assertEqual(self.cache.prune(max_age=500), 1)
        self.assertIsNone(self.cache.get("velha"))
        self.assertEqual(self.cache.get("nova"), b"2")

    def test_unwritable_folder_does_not_raise(self):
        blocker = Path(self.folder.name) / "arquivo"
        blocker.write_text("não é uma pasta")
        cache = DiskCache(blocker, clock=self.clock)
        cache.set("chave", b"x")
        self.assertIsNone(cache.get("chave"))


if __name__ == "__main__":
    unittest.main()
