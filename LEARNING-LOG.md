# Learning Log

## Day 01: Push Guard (2026-12-24)

**Project:** [A command-line tool that finds secrets before they are pushed](DAY-01/)

**New topics:** Python, regular expressions, automated tests, exit codes, Git hooks

**Key ideas**

- A regular expression describes the shape of text, so one pattern can find many different keys.
- An exit code tells other programs what happened. Git cancels a commit when a pre-commit hook returns anything except 0.
- The staged copy of a file can differ from the copy on disk, so a commit check must read the staged one.
- A security tool should report where a secret is without printing it.

**Questions to review**

1. Why does `--staged` read files through Git instead of opening them from disk?
2. What would go wrong if the tool always returned exit code 0?
3. Why do the tests build fake keys from smaller pieces?
