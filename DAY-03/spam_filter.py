#!/usr/bin/env python3
"""Spam Filter: learn to recognise spam from examples, using Naive Bayes.

Usage:
    python3 spam_filter.py check "You won a free prize"   judge one message
    python3 spam_filter.py evaluate                       measure how good it is
    python3 spam_filter.py words                          show the strongest clues

Exit codes: 0 = success (for check: not spam), 1 = spam, 2 = could not run.
"""

import argparse
import html
import math
import random
import re
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple

DATA_FILE = Path(__file__).with_name("messages.tsv")
LABELS = ("ham", "spam")  # "ham" is the usual name for a normal message

# Hiding a real message is worse than letting one spam through, so the filter
# must be quite sure (90%) before it calls something spam.
THRESHOLD = 0.9

# A token is a clue: a number, a currency sign or a word.
TOKEN = re.compile(r"(?P<number>\d+)|[£$€]|[^\W\d_]+(?:'[^\W\d_]+)*")


class DataError(Exception):
    """Raised when the examples cannot be used."""


class Results(NamedTuple):
    """Counts of the four things that can happen to a message."""

    caught: int  # spam, and we said spam
    missed: int  # spam, but we said ham
    false_alarms: int  # ham, but we said spam
    passed: int  # ham, and we said ham

    @property
    def accuracy(self):
        return (self.caught + self.passed) / sum(self)

    @property
    def baseline(self):
        """Accuracy of a useless filter that always answers "ham"."""
        return (self.passed + self.false_alarms) / sum(self)

    @property
    def precision(self):
        flagged = self.caught + self.false_alarms
        return self.caught / flagged if flagged else 0.0

    @property
    def recall(self):
        spam = self.caught + self.missed
        return self.caught / spam if spam else 0.0


def tokenize(text):
    """Turn a message into a set of clues.

    Exact numbers rarely repeat, so "87121" on its own teaches nothing. What
    matters is that a long number is there at all, so each becomes one clue.
    """
    clues = set()
    for match in TOKEN.finditer(text.lower().replace("’", "'")):
        number = match["number"]
        if number is None:
            clues.add(match[0])
        else:
            clues.add("<long number>" if len(number) >= 5 else "<short number>")
    return clues


class SpamFilter:
    """Counts how many spam and ham messages contain each word."""

    def __init__(self):
        self.messages = Counter()  # label -> number of messages
        self.words = {label: Counter() for label in LABELS}

    def train(self, examples):
        """Learn from (label, text) pairs. All the learning is counting."""
        for label, text in examples:
            self.messages[label] += 1
            self.words[label].update(tokenize(text))
        if not all(self.messages[label] for label in LABELS):
            raise DataError("training needs at least one spam and one ham message")
        return self

    def share(self, word, label):
        """Estimate the share of `label` messages that contain `word`.

        A word never seen in ham would have a share of 0, and that one word
        would then decide everything. To prevent this we pretend to have seen
        the word in one extra message. This is called smoothing.

        That message is divided between spam and ham in proportion to their
        sizes. Adding a full 1 to each side looks fair, but spam is the smaller
        group, so it would make every rare word look like spam.
        """
        extra = self.messages[label] / sum(self.messages.values())
        return (self.words[label][word] + extra) / (self.messages[label] + extra)

    def weight(self, word):
        """Return how strongly a word points to spam (+) or ham (-)."""
        return math.log(self.share(word, "spam") / self.share(word, "ham"))

    def clues(self, text):
        """Return (word, weight) pairs, strongest first. Skip unknown words."""
        known = [w for w in tokenize(text) if any(self.words[l][w] for l in LABELS)]
        return sorted(
            ((word, self.weight(word)) for word in known),
            key=lambda clue: (-abs(clue[1]), clue[0]),
        )

    def spam_probability(self, text):
        """Combine the starting belief with every clue."""
        # Multiplying many small numbers would reach 0, because computers have
        # limited precision. Adding their logarithms gives the same answer.
        score = math.log(self.messages["spam"] / self.messages["ham"])
        score += sum(weight for _, weight in self.clues(text))
        score = max(-700.0, min(700.0, score))  # math.exp fails beyond about 709
        return 1 / (1 + math.exp(-score))


def load_messages(path=DATA_FILE):
    """Read "label<TAB>message" lines and drop repeated messages.

    Spam is often sent many times. If one copy was used for training and
    another for testing, the filter would be tested on something it had seen.
    """
    try:
        lines = Path(path).read_text(encoding="utf-8").split("\n")
    except (OSError, UnicodeDecodeError) as error:
        raise DataError(f"cannot read {path}: {error}") from error

    examples = {}  # a dict keeps its order and holds each key only once
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        label, tab, text = line.partition("\t")
        if not tab or label not in LABELS:
            raise DataError(f"{path}, line {number}: expected ham or spam, then a tab")
        # The file stores "<" as "&lt;", which would teach the filter a fake
        # word, "lt". html.unescape turns such codes back into characters.
        examples[label, html.unescape(text).strip()] = None
    return list(examples)


def split(examples, seed):
    """Shuffle, then keep 80% for training and 20% for testing."""
    shuffled = list(examples)
    # A fixed seed gives the same shuffle every time, so results can be repeated.
    random.Random(seed).shuffle(shuffled)
    cut = len(shuffled) * 8 // 10
    return shuffled[:cut], shuffled[cut:]


def evaluate(spam_filter, examples, threshold):
    """Compare the filter's answers with the true labels."""
    counts = Counter(
        (label, spam_filter.spam_probability(text) >= threshold)
        for label, text in examples
    )
    return Results(
        caught=counts["spam", True],
        missed=counts["spam", False],
        false_alarms=counts["ham", True],
        passed=counts["ham", False],
    )


def command_check(args):
    spam_filter = SpamFilter().train(load_messages(args.data))
    probability = spam_filter.spam_probability(args.message)
    is_spam = probability >= args.threshold
    print(f"{'SPAM' if is_spam else 'NOT SPAM'} (score {probability:.1%})")

    clues = spam_filter.clues(args.message)[:5]
    print("\nStrongest clues:" if clues else "\nNo known words to judge by.")
    for word, weight in clues:
        # math.exp turns a weight back into "how many times more common".
        print(f"  {word:<15} {describe(weight)}")
    return 1 if is_spam else 0


def describe(weight):
    side = "spam" if weight > 0 else "ham"
    return f"{math.exp(abs(weight)):.1f}x more common in {side}"


def command_evaluate(args):
    training, testing = split(load_messages(args.data), args.seed)
    results = evaluate(SpamFilter().train(training), testing, args.threshold)
    print(f"Trained on {len(training)} messages, tested on {len(testing)} new ones.\n")
    print(f"Spam caught:   {results.caught}")
    print(f"Spam missed:   {results.missed}")
    print(f"False alarms:  {results.false_alarms}")
    print(f"Ham passed:    {results.passed}\n")
    print(f"Accuracy:   {results.accuracy:.1%}  (always saying ham: {results.baseline:.1%})")
    print(f"Precision:  {results.precision:.1%}  of flagged messages were spam")
    print(f"Recall:     {results.recall:.1%}  of spam was caught")
    return 0


def command_words(args):
    spam_filter = SpamFilter().train(load_messages(args.data))
    vocabulary = set().union(*spam_filter.words.values())
    ranked = sorted(vocabulary, key=lambda word: (spam_filter.weight(word), word))
    for title, words in (("spam", ranked[:-11:-1]), ("ham", ranked[:10])):
        print(f"Strongest signs of {title}:")
        for word in words:
            print(f"  {word:<15} {describe(spam_filter.weight(word))}")
    return 0


def probability(text):
    """Check a --threshold value typed by the user."""
    value = float(text)
    if not 0 <= value <= 1:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description="Learn to recognise spam.")
    parser.add_argument("--data", default=DATA_FILE, help="file of labelled messages")
    parser.add_argument(
        "--threshold",
        type=probability,
        default=THRESHOLD,
        help=f"score needed to call a message spam, 0 to 1 (default: {THRESHOLD})",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="judge one message")
    check.add_argument("message")
    check.set_defaults(run=command_check)
    measure = commands.add_parser("evaluate", help="test on unseen messages")
    measure.add_argument("--seed", type=int, default=3, help="shuffle number")
    measure.set_defaults(run=command_evaluate)
    commands.add_parser("words", help="show strongest clues").set_defaults(
        run=command_words
    )
    args = parser.parse_args(argv)

    try:
        return args.run(args)
    except DataError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
