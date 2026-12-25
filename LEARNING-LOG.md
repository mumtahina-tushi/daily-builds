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

## Day 03: Spam Filter (2026-12-26)

**Project:** [A program that learns to recognise spam from examples](DAY-03/)

**New topics:** Machine learning, Naive Bayes, probability, smoothing, training and test data, precision and recall

**Key ideas**

- A program can learn rules from labelled examples instead of being given them. Here, learning is just counting words.
- Accuracy alone can mislead. If 87% of messages are normal, always saying "not spam" is already 87% accurate.
- Test only on examples the program has never seen, and remove repeated ones first.
- Precision asks how many flagged messages were really spam. Recall asks how much of the spam was caught. Improving one often hurts the other.

**Mistake that taught me something:** The first version was worse than always saying "not spam". The smoothing added the same amount to both groups, which made every rare word look like spam.

**Link to Day 01:** Push Guard uses patterns written by hand, which suits keys with a fixed shape. Spam has no fixed shape, so learning from examples works better.

**Questions to review**

1. Why is an accuracy of 84.5% a bad result for this data?
2. What would happen to a message containing a word never seen in ham if there were no smoothing?
3. If the threshold goes up from 50% to 90%, what happens to precision and recall, and why?
