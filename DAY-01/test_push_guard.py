"""Tests for Push Guard. Run with: python3 -m unittest -v

Fake secrets are assembled from pieces ("AKIA" + ...) so this file never
contains anything that looks like a real key.
"""

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

import push_guard

FAKE_AWS_KEY = "AKIA" + "A1B2" * 4
FAKE_VALUE = "hunter2" + "hunter2"


def assignment(name, value):
    return f'{name} = "{value}"'


class RuleTests(unittest.TestCase):
    def rules_found(self, text):
        return [item.rule for item in push_guard.scan_text("file", text)]

    def test_each_rule_finds_its_secret(self):
        samples = {
            "AWS access key": FAKE_AWS_KEY,
            "GitHub token": "ghp_" + "a1B2" * 9,
            "Google API key": "AIza" + "a1B2c" * 7,
            "Private key": "-----BEGIN RSA " + "PRIVATE KEY-----",
            "Hard-coded secret": assignment("db_password", FAKE_VALUE),
        }
        self.assertEqual(set(samples), set(push_guard.RULES))
        for rule, text in samples.items():
            with self.subTest(rule=rule):
                self.assertEqual(self.rules_found(text), [rule])

    def test_json_style_secret_is_found(self):
        text = '{"api_key"' + f': "{FAKE_VALUE}"}}'
        self.assertEqual(self.rules_found(text), ["Hard-coded secret"])

    def test_ordinary_code_is_ignored(self):
        self.assertEqual(self.rules_found('password = input("Password: ")'), [])
        self.assertEqual(self.rules_found(assignment("token", "your-token-here")), [])

    def test_placeholder_does_not_hide_a_real_secret(self):
        line = (
            assignment("token", "your-token-here")
            + "; "
            + assignment("password", FAKE_VALUE)
        )
        self.assertEqual(self.rules_found(line), ["Hard-coded secret"])

    def test_line_number_is_reported(self):
        self.assertEqual(push_guard.scan_text("a", "ok\n" + FAKE_AWS_KEY)[0].line, 2)

    def test_risky_filenames(self):
        for name in (".env", "app/.env.local", "server.PEM"):
            self.assertTrue(push_guard.is_risky_filename(name), name)
        for name in (".env.example", "environment.py", "keyboard.js"):
            self.assertFalse(push_guard.is_risky_filename(name), name)


class CommandTests(unittest.TestCase):
    def setUp(self):
        # Every test gets its own temporary folder, deleted afterwards.
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def run_tool(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = push_guard.main([str(self.folder), *args])
        return code, output.getvalue()

    def git(self, *args):
        subprocess.run(
            ["git", "-C", str(self.folder), *args], check=True, capture_output=True
        )

    def test_clean_folder_returns_zero(self):
        (self.folder / "app.py").write_text("print('hi')\n")
        self.assertEqual(self.run_tool()[0], 0)

    def test_secret_returns_one_and_is_never_printed(self):
        (self.folder / "app.py").write_text(FAKE_AWS_KEY)
        code, output = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("app.py:1", output)
        self.assertNotIn(FAKE_AWS_KEY, output)

    def test_missing_folder_returns_two(self):
        self.folder = self.folder / "missing"
        self.assertEqual(self.run_tool()[0], 2)

    def test_binary_files_are_reported_as_skipped(self):
        (self.folder / "image.bin").write_bytes(b"\0\1\2")
        self.assertIn("image.bin  not scanned", self.run_tool()[1])

    def test_staged_reads_the_staged_copy(self):
        self.git("init")
        file = self.folder / "my app.py"
        file.write_text(FAKE_AWS_KEY)
        self.git("add", ".")
        file.write_text("fixed on disk, but not staged again")
        self.assertEqual(self.run_tool("--staged")[0], 1)
        self.git("add", ".")
        self.assertEqual(self.run_tool("--staged")[0], 0)

    def test_staged_outside_a_repository_returns_two(self):
        self.assertEqual(self.run_tool("--staged")[0], 2)


if __name__ == "__main__":
    unittest.main()
