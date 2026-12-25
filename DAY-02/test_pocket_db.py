"""Tests for Pocket Database. Run with: python3 -m unittest -v"""

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import crash_demo
import pocket_db
from pocket_db import DatabaseError, PocketDB


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name, "test.db")

    def contents(self):
        """Open the database again and return everything in it."""
        with PocketDB(self.path) as db:
            return {key: db.get(key) for key in db.keys()}


class BasicTests(DatabaseTestCase):
    def test_values_survive_closing(self):
        with PocketDB(self.path) as db:
            db.set("city", "Dhaka")
            self.assertEqual(db.get("city"), "Dhaka")
        self.assertEqual(self.contents(), {"city": "Dhaka"})

    def test_newest_value_wins(self):
        with PocketDB(self.path) as db:
            db.set("city", "Dhaka")
            db.set("city", "Sylhet")
        self.assertEqual(self.contents(), {"city": "Sylhet"})

    def test_deleted_key_stays_deleted(self):
        with PocketDB(self.path) as db:
            db.set("a", "1")
            db.delete("a")
            with self.assertRaises(KeyError):
                db.get("a")
            with self.assertRaises(KeyError):
                db.delete("a")
        self.assertEqual(self.contents(), {})

    def test_unusual_text(self):
        data = {"": "empty key", "two\nlines": "a\r\nb\n", "ভাষা": "বাংলা 🙂", "e": ""}
        with PocketDB(self.path) as db:
            for key, value in data.items():
                db.set(key, value)
        self.assertEqual(self.contents(), data)


class CrashTests(DatabaseTestCase):
    def test_file_cut_at_every_possible_byte(self):
        # states maps a file size to what the database held at that size.
        states = {0: {}}
        with PocketDB(self.path) as db:
            for action, *fields in (
                ("set", "a", "1"),
                ("set", "b", "2"),
                ("set", "a", "3"),
                ("delete", "b"),
                ("set", "c", "4"),
            ):
                getattr(db, action)(*fields)
                states[db.end] = {key: db.get(key) for key in db.keys()}
        full = self.path.read_bytes()

        for size in range(len(full) + 1):
            with self.subTest(size=size):
                self.path.write_bytes(full[:size])
                last_complete = max(end for end in states if end <= size)
                self.assertEqual(self.contents(), states[last_complete])

    def test_writing_works_after_recovery(self):
        with PocketDB(self.path) as db:
            db.set("a", "1")
        with open(self.path, "ab") as file:
            file.write(pocket_db.encode("set", "b", "2")[:-5])
        with PocketDB(self.path) as db:
            self.assertGreater(db.recovered, 0)
            db.set("c", "3")
        self.assertEqual(self.contents(), {"a": "1", "c": "3"})

    def test_killed_program_loses_nothing_it_promised(self):
        promised, found = crash_demo.crash_once(self.path, seconds=0.2)
        self.assertTrue(promised)
        self.assertLessEqual(promised, found)

    def test_every_change_is_synced_to_disk(self):
        with PocketDB(self.path) as db:
            with mock.patch("pocket_db.os.fsync") as fsync:
                db.set("a", "1")
                db.delete("a")
        self.assertEqual(fsync.call_count, 2)

    def test_failed_write_leaves_no_trace(self):
        with PocketDB(self.path) as db:
            db.set("a", "1")
            with mock.patch("pocket_db.os.fsync", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    db.set("a", "2")
            self.assertEqual(db.get("a"), "1")
            db.set("b", "3")
        self.assertEqual(self.contents(), {"a": "1", "b": "3"})

    def test_damaged_line_is_reported(self):
        with PocketDB(self.path) as db:
            db.set("a", "100")
            db.set("b", "2")
        self.path.write_bytes(self.path.read_bytes().replace(b"100", b"900"))
        before = self.path.read_bytes()
        with self.assertRaisesRegex(DatabaseError, "line 1 is damaged"):
            PocketDB(self.path)
        self.assertEqual(self.path.read_bytes(), before)


class CompactTests(DatabaseTestCase):
    def test_compact_keeps_current_values(self):
        with PocketDB(self.path) as db:
            for number in range(100):
                db.set("counter", str(number))
            db.set("old", "x")
            db.delete("old")
            self.assertGreater(db.compact(), 0)
            self.assertEqual(db.end, db.live_bytes())
            db.set("after", "works")
        self.assertEqual(self.contents(), {"counter": "99", "after": "works"})

    def test_crash_before_the_swap_keeps_the_old_file(self):
        with PocketDB(self.path) as db:
            db.set("a", "1")
            with mock.patch("pocket_db.os.replace", side_effect=OSError("crash")):
                with self.assertRaises(OSError):
                    db.compact()
        self.assertEqual(self.contents(), {"a": "1"})


class CommandTests(DatabaseTestCase):
    def run_tool(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = pocket_db.main(["--db", str(self.path), *args])
        return code, output.getvalue()

    def test_commands(self):
        self.assertEqual(self.run_tool("set", "city", "Dhaka"), (0, "Saved.\n"))
        self.assertEqual(self.run_tool("get", "city"), (0, "Dhaka\n"))
        self.assertEqual(self.run_tool("list"), (0, "city = Dhaka\n"))
        self.assertIn("Keys:       1", self.run_tool("stats")[1])
        self.assertEqual(self.run_tool("delete", "city"), (0, "Deleted.\n"))
        self.assertIn("Removed", self.run_tool("compact")[1])

    def test_missing_key_returns_one(self):
        self.assertEqual(self.run_tool("get", "nope"), (1, "Not found: nope\n"))

    def test_damaged_file_returns_two(self):
        self.path.write_text("this is not a database\n")
        self.assertEqual(self.run_tool("list")[0], 2)

    def test_second_program_waits_for_the_first(self):
        tool = [sys.executable, pocket_db.__file__, "--db", str(self.path)]
        with PocketDB(self.path) as db:
            second = subprocess.Popen([*tool, "set", "b", "2"], stdout=subprocess.DEVNULL)
            self.addCleanup(second.wait)
            with self.assertRaises(subprocess.TimeoutExpired):
                second.wait(timeout=0.7)
            db.set("a", "1")
        self.assertEqual(second.wait(timeout=5), 0)
        self.assertEqual(self.contents(), {"a": "1", "b": "2"})


if __name__ == "__main__":
    unittest.main()
