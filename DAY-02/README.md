# Day 02: Pocket Database

A small key-value database that keeps your saved data even if the program is killed while writing.

It is built from scratch around an **append-only log**, an idea that many real databases rely on.

## Features

- Saves, reads, deletes and lists text values
- Recovers by itself after a crash in the middle of a write
- Detects damaged data with a checksum on every record
- Finds values quickly with an index kept in memory
- Removes old data with `compact`
- Makes other programs wait their turn, so records never mix

## Tech stack

Python 3.9+ (standard library only) and `unittest`. It runs on macOS and Linux. Windows is not supported, because the file lock uses `fcntl`.

## Installation

```bash
git clone https://github.com/mumtahina-tushi/daily-builds.git
cd daily-builds/DAY-02
```

There are no packages to install.

## Usage

```bash
python3 pocket_db.py set city Dhaka
python3 pocket_db.py set city Sylhet
python3 pocket_db.py get city
python3 pocket_db.py list
python3 pocket_db.py delete city
python3 pocket_db.py stats
python3 pocket_db.py compact
```

Data is stored in `pocket.db`. To use another file, put `--db` before the command:

```bash
python3 pocket_db.py --db notes.db set todo "Revise sockets"
```

You can also use it in your own Python code:

```python
from pocket_db import PocketDB

with PocketDB("notes.db") as db:
    db.set("city", "Dhaka")
    print(db.get("city"))
```

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Key not found |
| 2 | The database could not be used |

### See it survive a crash

```bash
python3 crash_demo.py
```

This kills a program five times while it is saving, then checks the file. Your numbers will differ, but nothing should be lost:

```text
Crash 1: 801 saved before the kill, 0 lost
Crash 2: 1523 saved before the kill, 0 lost
```

## Tests

```bash
python3 -m unittest -v
```

The 16 tests cover normal use, compaction, damaged files, locking and crashes. One test cuts the file at every possible byte and checks that the database recovers each time.

## How it works

Open `pocket.db` in a text editor to see the log. Each line is a checksum followed by a record:

```text
2e7883fe ["set", "city", "Sylhet"]
```

1. **Writing** adds a line to the end, then calls `fsync` before reporting success.
2. **Opening** reads the log once and builds an index of where each key's newest record is.
3. **Reading** jumps straight to that position.
4. **Deleting** adds a `delete` record, because old lines are never changed.
5. **Recovering** removes an unfinished last line. A damaged complete line stops the program instead, so that good data is not lost by guessing.
6. **Compacting** writes current values to a new file, then swaps it in with one step.

## Limitations

- The tests kill the program, but they cannot cut the power. On macOS, `fsync` may leave data in the drive's own cache.
- All keys must fit in memory, and opening the database reads the whole file.
- Values are stored as plain text, so do not save passwords in it.
- Compaction must be started by hand.

## Learning outcomes

- Designing a file format that survives interruptions
- Understanding the difference between writing data and saving it
- Using checksums, file locks and atomic file replacement
- Building an index for fast lookups
- Testing failures on purpose

## Future improvements

- Save a group of changes together as one transaction
- Compact automatically when most of the file is old data
- Search for all keys that start with some text

Built with Claude as a coding mentor.
