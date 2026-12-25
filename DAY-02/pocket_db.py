#!/usr/bin/env python3
"""Pocket Database: a key-value store that survives crashes.

Usage:
    python3 pocket_db.py set KEY VALUE     save a value
    python3 pocket_db.py get KEY           print a value
    python3 pocket_db.py delete KEY        remove a key
    python3 pocket_db.py list              print every key and value
    python3 pocket_db.py stats             show how much space is wasted
    python3 pocket_db.py compact           remove old records

Exit codes: 0 = success, 1 = key not found, 2 = the database could not be used.
"""

import argparse
import fcntl
import json
import os
import sys
import zlib
from pathlib import Path


class DatabaseError(Exception):
    """Raised when the database file is damaged."""


def encode(*fields):
    """Turn ("set", "city", "Sylhet") into one line of bytes.

    The line looks like:  2e7883fe ["set", "city", "Sylhet"]
    JSON writes a line break inside a value as \\n, so a record is always
    exactly one line.
    """
    payload = json.dumps(fields).encode("ascii")
    return b"%08x %s\n" % (zlib.crc32(payload), payload)


def decode(line):
    """Turn a line back into its fields, or raise ValueError if damaged."""
    checksum, _, payload = line.rstrip(b"\n").partition(b" ")
    if checksum != b"%08x" % zlib.crc32(payload):
        raise ValueError("checksum does not match")
    return json.loads(payload)


def sync_folder(path):
    """Save the folder's list of names, so a new or renamed file is kept."""
    folder = os.open(path, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


class PocketDB:
    """A database stored in one file. Use it in a `with` block."""

    def __init__(self, path):
        self.path = Path(path)
        self.index = {}  # key -> (position, length) of its newest record
        self.end = 0  # where the next record will start
        self.recovered = 0  # bytes of an unfinished record that were removed

        # Only one program may use the database at a time; others wait here.
        # The lock is a separate file because compact() replaces the main one.
        self.lock = open(f"{self.path}.lock", "w")
        self.file = None
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX)
            is_new = not self.path.exists()
            self.file = self.open_file()
            if is_new:
                sync_folder(self.path.parent)
            self.load()
        except BaseException:
            self.close()
            raise

    def open_file(self):
        # "a" always writes at the end. buffering=0 means Python keeps nothing
        # back: each write goes straight to the operating system.
        return open(self.path, "a+b", buffering=0)

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        self.close()

    def close(self):
        if self.file:
            self.file.close()
        self.lock.close()  # closing the file also releases the lock

    def load(self):
        """Read the whole log once to rebuild the index."""
        with open(self.path, "rb") as log:
            for number, line in enumerate(log, start=1):
                if not line.endswith(b"\n"):
                    # Only the last line can lack a line break. A crash
                    # interrupted it, so it was never reported as saved.
                    self.recovered = len(line)
                    self.file.truncate(self.end)
                    os.fsync(self.file.fileno())
                    break
                try:
                    action, key, *_value = decode(line)
                except ValueError as error:
                    # A complete line should never be wrong. Stop, because
                    # guessing could silently lose good data.
                    raise DatabaseError(f"line {number} is damaged: {error}") from None
                self.remember(action, key, len(line))

    def remember(self, action, key, length):
        """Update the index for a record that starts at self.end."""
        if action == "set":
            self.index[key] = (self.end, length)
        else:
            self.index.pop(key, None)
        self.end += length

    def append(self, *fields):
        """Add a record. When this returns, the record is on the disk."""
        record = encode(*fields)
        try:
            remaining = record
            while remaining:  # one write may save only part of the data
                remaining = remaining[self.file.write(remaining) :]
            os.fsync(self.file.fileno())
        except OSError:
            # For example, the disk is full. Remove the half-written record
            # so that the next one starts on a clean line.
            self.file.truncate(self.end)
            raise
        action, key = fields[:2]
        self.remember(action, key, len(record))

    def set(self, key, value):
        self.append("set", key, value)

    def get(self, key):
        """Return the value. Raises KeyError if the key does not exist."""
        position, length = self.index[key]
        self.file.seek(position)
        try:
            return decode(self.file.read(length))[2]
        except ValueError as error:
            raise DatabaseError(f"cannot read {key!r}: {error}") from None

    def delete(self, key):
        if key not in self.index:
            raise KeyError(key)
        # We cannot erase the old record, so we add one that cancels it.
        self.append("delete", key)

    def keys(self):
        return sorted(self.index)

    def live_bytes(self):
        """Return the size of the records that still matter."""
        return sum(length for _position, length in self.index.values())

    def compact(self):
        """Rewrite the file with current values only. Return bytes saved."""
        old_size = self.end
        temporary = Path(f"{self.path}.tmp")
        with open(temporary, "wb") as new_file:
            for key in self.keys():
                new_file.write(encode("set", key, self.get(key)))
            new_file.flush()
            os.fsync(new_file.fileno())
        # os.replace swaps the files in one step. After a crash we find either
        # the complete old file or the complete new one, never a mixture.
        os.replace(temporary, self.path)
        sync_folder(self.path.parent)

        self.file.close()
        self.file = self.open_file()
        self.index, self.end = {}, 0
        self.load()
        return old_size - self.end


def run(db, args):
    """Carry out one command."""
    if args.command == "set":
        db.set(args.key, args.value)
        print("Saved.")
    elif args.command == "get":
        print(db.get(args.key))
    elif args.command == "delete":
        db.delete(args.key)
        print("Deleted.")
    elif args.command == "list":
        for key in db.keys():
            print(f"{key} = {db.get(key)}")
    elif args.command == "stats":
        print(f"Keys:       {len(db.index)}")
        print(f"File size:  {db.end} bytes")
        print(f"Old data:   {db.end - db.live_bytes()} bytes")
    elif args.command == "compact":
        print(f"Removed {db.compact()} bytes of old data.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="A crash-safe key-value store.")
    parser.add_argument("--db", default="pocket.db", help="default: pocket.db")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("set", "get", "delete", "list", "stats", "compact"):
        command = commands.add_parser(name)
        if name in ("set", "get", "delete"):
            command.add_argument("key")
        if name == "set":
            command.add_argument("value")
    args = parser.parse_args(argv)

    try:
        with PocketDB(args.db) as db:
            if db.recovered:
                print("Note: removed one unfinished record.", file=sys.stderr)
            run(db, args)
    except KeyError:
        print(f"Not found: {args.key}", file=sys.stderr)
        return 1
    except (DatabaseError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
