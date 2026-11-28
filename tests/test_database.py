import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from app.database.database import SCHEMA_V1, SCHEMA_V2, SCHEMA_VERSION, Library
from app.library.scanner import Comic


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.db_path = Path(self.folder.name) / "library.db"

    def tearDown(self):
        self.folder.cleanup()

    def test_reading_mode_is_saved_per_comic(self):
        library = Library(self.db_path)
        a, b = Path("/hqs/a.cbz"), Path("/hqs/b.cbz")
        library.sync([Comic("a", a, 1, 1.0), Comic("b", b, 1, 1.0)])
        self.assertFalse(library.get(a).right_to_left)

        library.save_reading_mode(a, right_to_left=True, double_page=True)
        record = library.get(a)
        self.assertEqual((record.right_to_left, record.double_page), (True, True))
        self.assertEqual((library.get(b).right_to_left, library.get(b).double_page), (False, False))
        library.close()

    def test_upgrade_from_version_2_keeps_progress(self):
        db = sqlite3.connect(self.db_path)
        db.executescript(f"{SCHEMA_V1} {SCHEMA_V2} PRAGMA user_version = 2;")
        db.execute("INSERT INTO comics (path, size, modified, last_page) VALUES ('/hqs/a.cbz', 1, 1.0, 7)")
        db.commit()
        db.close()

        library = Library(self.db_path)
        record = library.get(Path("/hqs/a.cbz"))
        self.assertEqual((record.last_page, record.right_to_left), (7, False))
        version = library._db.execute("PRAGMA user_version").fetchone()[0]
        self.assertEqual(version, SCHEMA_VERSION)
        library.close()

    def test_manga_list(self):
        library = Library(self.db_path)
        self.assertIsNone(library.manga_entry("m1"))

        library.save_manga_entry("m1", "One Piece", "https://capa/1", "reading", " 1090 ")
        time.sleep(0.01)
        library.save_manga_entry("m2", "Berserk", "", "plan")
        entry = library.manga_entry("m1")
        self.assertEqual((entry.title, entry.status_name, entry.last_chapter), ("One Piece", "Lendo", "1090"))
        self.assertEqual([entry.manga_id for entry in library.manga_list()], ["m2", "m1"])
        self.assertEqual([entry.manga_id for entry in library.manga_list("reading")], ["m1"])

        added = entry.added_at
        library.save_manga_entry("m1", "One Piece", "https://capa/1", "completed", "1100")
        entry = library.manga_entry("m1")
        self.assertEqual((entry.status, entry.last_chapter, entry.added_at), ("completed", "1100", added))

        library.remove_manga_entry("m1")
        self.assertIsNone(library.manga_entry("m1"))
        library.close()

    def test_invalid_status(self):
        library = Library(self.db_path)
        with self.assertRaises(ValueError):
            library.save_manga_entry("m1", "x", "", "lendo")
        library.close()


if __name__ == "__main__":
    unittest.main()
