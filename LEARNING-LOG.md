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


## Day 04: Squeeze (2026-12-28)

**Project:** [A file compressor that uses Huffman coding](DAY-04/)

**New topics:** Compression, Huffman coding, greedy algorithms, heaps, bit operations, binary file formats, entropy

**Key ideas**

- Common bytes get short codes and rare bytes get long ones, so the average byte needs fewer than 8 bits.
- No code is the start of another code, so the reader knows where each one ends without separators.
- Always joining the two smallest groups gives the best possible codes. A heap finds those two quickly.
- Entropy is the limit when bytes are coded one by one. zlib beats it because it also looks for repeated phrases.
- Compression has a cost. The header and code table can make a tiny file bigger, and random data cannot shrink at all.

**Link to Days 01 to 03:** The checksum and the safe `os.replace` come from Day 02. Day 03 built a syntax tree from the top down, while today's tree is built from the bottom up.

**Questions to review**

1. Why would `a = 0`, `b = 01`, `n = 1` be a broken set of codes?
2. Why does the file store the original size, when the packed data is already there?
3. Why does `abcdefgh` repeated 2,500 times still need 3 bits per letter here, while zlib needs almost nothing?
4. Would compressing a `.sqz` file again make it smaller? Why?

## Day 05: Fluke (2026-12-31)

**Project:** [A web page that shows whether an A/B test result is real or luck](DAY-05/)

**New topics:** Probability, p-values, Monte Carlo simulation, A/B testing, seeded random numbers, HTML, CSS, JavaScript, SVG charts

**Key ideas**

- Two identical pages still give different results. Before trusting a gap, ask how often luck alone would make one that big.
- Shuffling the labels answers that question without a formula. The share of shuffles with a gap as big as the real one is the p-value.
- A p-value over 5% does not prove there is no difference. The test may have been too small to notice it.
- Checking every day and stopping at the first good result raised false alarms from about 5% to 22% over 14 days. Choose the end date first.
- Code that uses random numbers can still be tested. Fix the seed, and compare the results with an exact answer.

**Link to Days 01 to 04:** The earlier tools always give the same output for the same input. Today the input itself is partly luck, so the answer is a probability. As on Day 04, small cases are checked by trying every possibility.

**Questions to review**

1. Why does pretending that A and B are identical allow us to shuffle the visitors?
2. A test gives a p-value of 18%. Why is "the pages are equally good" the wrong conclusion?
3. Why does checking every day raise the number of false alarms, when each single check has only a 5% risk?
4. 50 and 65 sign-ups could be luck with 1,000 visitors each, but 500 and 650 with 10,000 are not. The rates are the same, so what changed?

## Day 06: Fixture (2027-01-01)

**Project:** [A tournament scheduler that finds a timetable that keeps every rule](DAY-06/)

**New topics:** Constraint solving, search, backtracking, forward checking, heuristics, proving something impossible

**Key ideas**

- Describe a problem as choices and rules, and a general search can find the answer. The program is never told how to build the timetable.
- Backtracking undoes the last choice when it gets stuck. One bad early choice rules out millions of timetables at once.
- Looking ahead and placing the hardest match first cut the work from 744,982 placements to 245 on a tight league.
- A heuristic is a good guess, not a guarantee. On another league, hardest first was about ten times slower.
- A finished search proves that no answer exists. A search that ran out of time proves nothing, so the program must not mix up the two.

**Link to Days 01 to 05:** Day 04's greedy choice was always the best one, so it never had to go back. Here a choice that looks good can fail later, so the program must be able to undo it. As on Days 04 and 05, small cases are checked by trying every possibility.

**Questions to review**

1. Why does placing the hardest match first usually save work?
2. The search stops after 20,000 placements without an answer. Why is "no timetable exists" the wrong conclusion?
3. Why does the search choose only times and leave the court numbers until the end?
4. Why does `broken_rules` avoid using the solver's own code?

## Day 07: Inkling (2027-01-02)

**Project:** [A neural network that learns to read handwritten digits](DAY-07/)

**New topics:** Machine learning, neural networks, loss, backpropagation, gradient descent, overfitting, data augmentation, data leakage

**Key ideas**

- Nobody writes the rules. The network guesses, measures its mistake, and moves every weight a tiny step in the direction that makes the mistake smaller.
- Backpropagation finds how much each weight is to blame. Nudging a weight and measuring the loss again checks that the formula is right.
- A perfect practice score proves nothing. The network memorised 200 pictures with mixed-up answers, then scored 9.3% on new ones.
- The exam must be truly new. Mixing each writer's digits into both sides raised the score from 91.9% to 97.2% without making the network any better.
- Doing well in the exam is not the same as working in real use. The page misread a simple 1 until its drawings looked like the practice pictures.

**Link to Days 01 to 06:** On Day 06 the program searched through choices and could prove its answer. Here it slides downhill towards good weights, and its answer is only a strong guess. As on Day 05, a good result can fool you if the test is not fair.

**Questions to review**

1. What would happen if every weight started at 0 instead of at a random number?
2. Why does the network score 100% on mixed-up answers, but about 10% in the exam?
3. Why is 95.0% a more honest result here than 97.2%?
4. Why does the network give an answer for a drawing of a heart?
