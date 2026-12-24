# Day 01: Push Guard

A small command-line tool that looks for passwords, API keys and other secrets in a project **before** they are pushed to GitHub.

Once a secret is pushed to a public repository, deleting it later is not enough, because it stays in the Git history. Push Guard catches it earlier.

## Features

- Detects AWS keys, GitHub tokens, Google API keys, private keys and hard-coded passwords
- Flags files that should stay private, such as `.env` and `.pem`
- Reports the file and line number, but never prints the secret
- Can run as a Git hook that blocks an unsafe commit
- Ignores obvious placeholders such as `your-token-here`

## Tech stack

Python 3.9+ (standard library only), `unittest` and Git.

## Installation

```bash
git clone https://github.com/mumtahina-tushi/daily-builds.git
cd daily-builds/DAY-01
```

There are no packages to install.

## Usage

Scan a folder:

```bash
python3 push_guard.py path/to/project
```

Scan only the files staged for the next commit:

```bash
python3 push_guard.py path/to/project --staged
```

Example output:

```text
[!] config.py:1  AWS access key

Scanned 2 file(s), found 1 possible problem(s).
```

| Exit code | Meaning |
| --- | --- |
| 0 | Nothing found |
| 1 | Possible secrets found |
| 2 | The scan could not run |

### Run it before every commit

From the root of `daily-builds`, create the file `.git/hooks/pre-commit` containing:

```sh
#!/bin/sh
exec python3 DAY-01/push_guard.py --staged
```

Then make it executable:

```bash
chmod +x .git/hooks/pre-commit
```

Git cancels a commit when this hook returns a non-zero exit code.

## Tests

```bash
python3 -m unittest -v
```

The 12 tests cover every detection rule, placeholders, file names, exit codes and staged files.

## How it works

1. Collect files from a folder, or from Git's staging area with `--staged`.
2. Check each file name against a list of sensitive names.
3. Compare each line with a set of regular expressions.
4. Print the findings and return an exit code.

## Limitations

- It can miss secrets, including unquoted ones and unfamiliar formats. A clean result is not a guarantee.
- It does not scan old commits, binary files or files over 1 MB.
- Folder mode also checks files that `.gitignore` excludes, so a local `.env` is reported.

## Learning outcomes

- Reading files and folders with Python
- Writing regular expressions with named groups
- Using exit codes so that other programs can react to a result
- Testing with `unittest` and temporary folders
- Understanding the staging area and Git hooks

## Future improvements

- Scan the full Git history
- Add an ignore file for known false alarms
- Detect random-looking strings by measuring entropy

Built with Claude as a coding mentor.
