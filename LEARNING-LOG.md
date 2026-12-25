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

## Day 02: Pocket Database (2026-12-25)

**Project:** [A key-value database that survives crashes](DAY-02/)

**New topics:** Databases, append-only logs, crash recovery, checksums, indexes, file locks

**Key ideas**

- Overwriting a file is risky. If you only add to the end, a crash can damage only the last record.
- Writing is not the same as saving. `fsync` asks the operating system to put the data on the disk now.
- An index maps each key to its newest record, so reading does not search the whole file.
- Replacing a file with `os.replace` is all or nothing, so a crash never leaves a mixture of old and new.

**Link to Day 01:** Both projects treat a failure as something to report clearly, through exit codes and tests that cause the failure on purpose.

**Questions to review**

1. Why does `delete` add a record instead of erasing the old one?
2. Why is an unfinished last line removed, while a damaged line in the middle stops the program?
3. What could go wrong if `set` printed "Saved" before calling `fsync`?

## Day 03: Kotha (2026-12-26)

**Project:** [A tiny programming language with variables, loops, functions and closures](DAY-03/)

**New topics:** Lexers, tokens, grammars, recursive descent parsing, syntax trees, interpreters, scopes, closures

**Key ideas**

- Running code happens in three stages: a lexer turns text into tokens, a parser turns tokens into a tree, and an interpreter walks the tree.
- Operator precedence comes from the grammar. The rule for `*` sits below the rule for `+`, so `*` ends up deeper in the tree and runs first.
- A scope is a table of names with a link to the scope around it. Finding a variable means walking outwards until the name turns up.
- A closure is a function that keeps the scope where it was made, so it can still use those variables after the outer function has returned.
- A good error message says where the problem is and how to fix it, not only that something failed.

**Link to Days 01 and 02:** Day 01 used regular expressions to find patterns in text, and Day 02 designed a file format. Today's lexer reads text character by character, which is what a regular expression engine does inside, and the parser enforces a format much stricter than Day 02's log lines.

**Questions to review**

1. Why does `1 + 2 * 3` give 7 and not 9? Point to the parser methods that decide it.
2. Why does `return` use an exception instead of an ordinary Python `return`?
3. In `counter.kotha`, why do `tick` and `other` count separately?
4. Why does `false and missing()` give no error, even though `missing` does not exist?

