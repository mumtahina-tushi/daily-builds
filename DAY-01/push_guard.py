#!/usr/bin/env python3
"""Push Guard: find secrets in a project before they reach GitHub.

Usage:
    python3 push_guard.py [folder]            scan a folder (default: current)
    python3 push_guard.py [folder] --staged   scan only what `git commit` would save

Exit codes: 0 = clean, 1 = possible secrets found, 2 = the scan could not run.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

# Each rule is a name plus a regular expression (a text pattern).
# re.compile prepares a pattern once so it can be reused on every line.
RULES = {
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "GitHub token": re.compile(
        r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})"
    ),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_-]{35}"),
    "Private key": re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"),
    # Matches  password = "value",  API_KEY: 'value'  and  "token": "value".
    # The named group (?P<value>...) lets us pick out just the quoted value.
    "Hard-coded secret": re.compile(
        r"""(?:password|passwd|secret|token|api_?key)["']?\s*[:=]\s*"""
        r"""["'](?P<value>[^"']{8,})["']""",
        re.IGNORECASE,
    ),
}

# Values containing these words are examples, not real secrets.
PLACEHOLDERS = ("your", "example", "changeme", "placeholder", "xxxx", "<", "${")

# Files that should not be published, whatever they contain.
RISKY_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
SAFE_ENV_FILES = {".env.example", ".env.sample", ".env.template"}

SKIPPED_FOLDERS = {".git", "node_modules", "venv", ".venv", "__pycache__"}
MAX_FILE_SIZE = 1_000_000  # bytes


class ScanError(Exception):
    """Raised when a scan cannot be completed."""


class Finding(NamedTuple):
    """One problem. Line 0 means the problem is the file itself."""

    path: str
    line: int
    rule: str


def is_risky_filename(path):
    """Return True for files such as .env or server.pem."""
    name = Path(path).name.lower()
    if name in SAFE_ENV_FILES:
        return False
    is_env = name == ".env" or name.startswith(".env.")
    return is_env or Path(name).suffix in RISKY_SUFFIXES


def scan_text(path, text):
    """Check text line by line and return a list of findings."""
    findings = []
    for number, line in enumerate(text.splitlines(), start=1):
        for rule, pattern in RULES.items():
            # finditer returns every match, so a harmless placeholder
            # cannot hide a real secret later on the same line.
            for match in pattern.finditer(line):
                value = match.groupdict().get("value")
                if value and any(word in value.lower() for word in PLACEHOLDERS):
                    continue
                findings.append(Finding(path, number, rule))
                break  # one report per rule per line is enough
    return findings


def run_git(folder, *args):
    """Run a git command and return its raw output."""
    try:
        # A list of arguments (not one string) keeps odd file names safe.
        result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True)
    except FileNotFoundError:
        raise ScanError("git is not installed") from None
    if result.returncode != 0:
        raise ScanError(result.stderr.decode(errors="replace").strip())
    return result.stdout


def staged_files(folder):
    """Yield (path, bytes) for files that are ready to be committed."""
    root = os.fsdecode(run_git(folder, "rev-parse", "--show-toplevel")).rstrip("\n")
    # ACMR = Added, Copied, Modified, Renamed. -z separates names with a
    # zero byte, so names containing spaces are read correctly.
    names = run_git(
        root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"
    )
    for raw_name in names.split(b"\0"):
        if raw_name:
            name = os.fsdecode(raw_name)
            # ":name" is the staged copy, which can differ from the one on disk.
            yield name, run_git(root, "show", f":{name}")


def folder_files(folder):
    """Yield (path, bytes) for files in a folder and its subfolders."""
    for current, subfolders, names in os.walk(folder):
        # Changing this list in place tells os.walk what not to enter.
        subfolders[:] = sorted(set(subfolders) - SKIPPED_FOLDERS)
        for name in sorted(names):
            path = Path(current, name)
            if not path.is_file():
                continue  # for example, a broken shortcut
            try:
                yield str(path.relative_to(folder)), path.read_bytes()
            except OSError as error:
                raise ScanError(f"cannot read {path}: {error.strerror}") from error


def scan(files):
    """Scan (path, bytes) pairs. Return (findings, scanned, skipped)."""
    findings, scanned, skipped = [], 0, []
    for path, data in files:
        if is_risky_filename(path):
            findings.append(Finding(path, 0, "Sensitive file"))
        # A zero byte is a strong sign of a binary file, such as an image.
        if len(data) > MAX_FILE_SIZE or b"\0" in data:
            skipped.append(path)
            continue
        scanned += 1
        findings.extend(scan_text(path, data.decode("utf-8", errors="replace")))
    return findings, scanned, skipped


def main(argv=None):
    parser = argparse.ArgumentParser(description="Find secrets before you push.")
    parser.add_argument("folder", nargs="?", default=".", help="folder to scan")
    parser.add_argument(
        "--staged", action="store_true", help="scan only files staged in Git"
    )
    args = parser.parse_args(argv)

    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"Error: {folder} is not a folder", file=sys.stderr)
        return 2

    try:
        files = staged_files(folder) if args.staged else folder_files(folder)
        findings, scanned, skipped = scan(files)
    except ScanError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    # Report where a secret is but never print it: terminal output gets shared.
    for item in findings:
        place = f"{item.path}:{item.line}" if item.line else item.path
        print(f"[!] {place}  {item.rule}")
    for path in skipped:
        print(f"[-] {path}  not scanned (binary or over 1 MB)")

    print(f"\nScanned {scanned} file(s), found {len(findings)} possible problem(s).")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
