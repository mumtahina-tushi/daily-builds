#!/usr/bin/env python3
"""Kill a program while it is saving, then check that nothing was lost.

Usage:
    python3 crash_demo.py
"""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

from pocket_db import PocketDB

# The victim saves numbers for ever. It prints each one only after set()
# returns, so a printed number is a promise that it was saved.
VICTIM = """
import itertools, sys
from pocket_db import PocketDB
with PocketDB(sys.argv[1]) as db:
    for number in itertools.count():
        db.set(str(number), "x" * 500)
        print(number, flush=True)
"""


def crash_once(path, seconds):
    """Return (promised, found): two sets of keys."""
    victim = subprocess.Popen(
        [sys.executable, "-c", VICTIM, str(path)],
        cwd=Path(__file__).parent,
        stdout=subprocess.PIPE,
        text=True,
    )
    first = victim.stdout.readline()  # wait until it is really saving
    time.sleep(seconds)
    victim.kill()  # like "Force Quit": the program gets no chance to tidy up
    rest, _ = victim.communicate()

    promised = set((first + rest).split())
    with PocketDB(path) as db:
        found = {key for key in db.keys() if db.get(key) == "x" * 500}
    return promised, found


def main():
    with tempfile.TemporaryDirectory() as folder:
        for attempt in range(1, 6):
            path = Path(folder, f"crash{attempt}.db")
            promised, found = crash_once(path, seconds=attempt * 0.1)
            lost = len(promised - found)
            print(f"Crash {attempt}: {len(promised)} saved before the kill, {lost} lost")


if __name__ == "__main__":
    main()
