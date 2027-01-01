#!/usr/bin/env python3
"""Inkling: a neural network that learns to read handwritten digits, from scratch."""

import argparse
import json
import math
import random
import sys
from collections import Counter
from operator import mul
from pathlib import Path

HERE = Path(__file__).parent
DATA = HERE / "digits.csv"
MODEL = HERE / "model.js"
MODEL_START = "const MODEL = "

PRACTICE = 1400  # the first 1,400 pictures are for learning, the other 397 are the exam
PIXELS, DIGITS = 64, 10


class InklingError(Exception):
    """A problem the user can fix, explained in plain words."""


# ---------- The network ----------

def dot(a, b):
    return sum(map(mul, a, b))


def softmax(scores):
    """Turn any ten scores into ten probabilities that add up to 1."""
    top = max(scores)  # taking away the largest score keeps exp() from overflowing
    powers = [math.exp(s - top) for s in scores]
    total = sum(powers)
    return [p / total for p in powers]


class Network:
    """64 pixels -> hidden neurons -> 10 digits.

    weights1[h][p] says how much hidden neuron h cares about pixel p.
    weights2[d][h] says how much digit d cares about hidden neuron h.
    """

    def __init__(self, weights1, bias1, weights2, bias2):
        self.weights1, self.bias1 = weights1, bias1
        self.weights2, self.bias2 = weights2, bias2

    @classmethod
    def new(cls, hidden, rng):
        """Start with small random weights, so that the neurons can become different."""
        def table(rows, columns):
            size = math.sqrt(2 / columns)
            return [[rng.gauss(0, size) for _ in range(columns)] for _ in range(rows)]
        return cls(table(hidden, PIXELS), [0.0] * hidden, table(DIGITS, hidden), [0.0] * DIGITS)

    def forward(self, pixels):
        """Make a guess. Returns what the hidden neurons said, and the probabilities."""
        # max(0, ...) lets a neuron stay silent. Without it, two layers of weights
        # could do no more than one.
        hidden = [max(0.0, dot(row, pixels) + b) for row, b in zip(self.weights1, self.bias1)]
        scores = [dot(row, hidden) + b for row, b in zip(self.weights2, self.bias2)]
        return hidden, softmax(scores)

    def guess(self, pixels):
        chances = self.forward(pixels)[1]
        return chances.index(max(chances))

    def loss(self, pixels, answer):
        """How bad the guess is: near 0 when sure and right, large when sure and wrong."""
        return -math.log(max(self.forward(pixels)[1][answer], 1e-300))

    def blame(self, pixels, answer):
        """Backpropagation: how much does each score push the loss up?

        Returns the hidden outputs, the blame for each digit's score and the blame
        for each hidden neuron. The slope of any weight is then
        (blame of the neuron it feeds) x (the value it was multiplied by).
        """
        hidden, chances = self.forward(pixels)
        digit_blame = [c - (d == answer) for d, c in enumerate(chances)]
        hidden_blame = [
            dot(digit_blame, column) if h > 0 else 0.0  # a silent neuron had no part in it
            for h, column in zip(hidden, zip(*self.weights2))
        ]
        return hidden, digit_blame, hidden_blame

    def learn(self, pixels, answer, step):
        """Gradient descent: move every weight a little way downhill."""
        hidden, digit_blame, hidden_blame = self.blame(pixels, answer)
        for weights, biases, blames, inputs in [
            (self.weights2, self.bias2, digit_blame, hidden),
            (self.weights1, self.bias1, hidden_blame, pixels),
        ]:
            for n, blame in enumerate(blames):
                if blame:
                    move = step * blame
                    weights[n] = [w - move * x for w, x in zip(weights[n], inputs)]
                    biases[n] -= move


def wobble(pixels, rng):
    """Lean, stretch and shift a picture a little. A wobbly 7 is still a 7."""
    lean = rng.uniform(-0.3, 0.3)
    width, height = rng.uniform(0.75, 1.25), rng.uniform(0.9, 1.1)
    right, down = rng.uniform(-1, 1), rng.uniform(-0.5, 0.5)
    middle = 3.5
    picture = []
    for y in range(8):
        for x in range(8):
            # Where in the old picture does this new pixel come from?
            from_x = (x - middle) / width + lean * (y - middle) + right + middle
            from_y = (y - middle) / height + down + middle
            column, row = math.floor(from_x), math.floor(from_y)
            # It usually falls between four old pixels, so mix them: nearer ones count more.
            value = 0.0
            for r, c in ((row, column), (row, column + 1), (row + 1, column), (row + 1, column + 1)):
                if 0 <= r < 8 and 0 <= c < 8:
                    value += pixels[r * 8 + c] * (1 - abs(from_y - r)) * (1 - abs(from_x - c))
            picture.append(value)
    return picture


def train(pictures, hidden=32, rounds=40, step=0.02, seed=7, wobbly=True, report=None):
    """Show the network every picture, in a new order and a new wobble each round."""
    rng = random.Random(seed)
    network = Network.new(hidden, rng)
    order = list(pictures)
    for done in range(rounds):
        rng.shuffle(order)
        now = step * (1 - done / rounds)  # big steps first, small careful ones at the end
        for answer, pixels in order:
            network.learn(wobble(pixels, rng) if wobbly else pixels, answer, now)
        if report:
            report(done + 1, network)
    return network


def accuracy(network, pictures):
    return sum(network.guess(pixels) == answer for answer, pixels in pictures) / len(pictures)


# ---------- Files ----------

def load_pictures(path=DATA):
    """Each line is the right answer, then 64 pixels from 0 (white) to 16 (black)."""
    pictures = []
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise InklingError(f"Cannot read {path}: {error.strerror}") from None
    for number, line in enumerate(lines, 1):
        try:
            answer, *pixels = map(int, line.split(","))
        except ValueError:
            raise InklingError(f"{path}, line {number}: expected whole numbers") from None
        if len(pixels) != PIXELS or not 0 <= answer < DIGITS or not all(0 <= p <= 16 for p in pixels):
            raise InklingError(f"{path}, line {number}: expected a digit, then 64 pixels from 0 to 16")
        pictures.append((answer, [p / 16 for p in pixels]))
    return pictures


def split(pictures):
    return pictures[:PRACTICE], pictures[PRACTICE:]


def save(network, exam=(), path=MODEL):
    """Save as JavaScript, so that the page works by double-clicking it.

    The exam pictures go in too, for the page to show. Each pixel is one letter, 0 to g.
    """
    def short(value):
        return [short(v) for v in value] if isinstance(value, list) else round(value, 4)
    data = {name: short(value) for name, value in vars(network).items()}
    pictures = [[answer, "".join("0123456789abcdefg"[round(p * 16)] for p in pixels)]
                for answer, pixels in exam]
    Path(path).write_text(MODEL_START + json.dumps(data) + ";\n"
                          "const EXAM = " + json.dumps(pictures) + ";\n"
                          "if (typeof module !== \"undefined\") module.exports = { MODEL, EXAM };\n",
                          encoding="utf-8", newline="\n")


def load(path=MODEL):
    try:
        first = Path(path).read_text(encoding="utf-8").splitlines()[0]
        return Network(**json.loads(first.removeprefix(MODEL_START).rstrip(";")))
    except OSError:
        raise InklingError("There is no trained network yet. Run: python3 inkling.py train") from None
    except (ValueError, IndexError, TypeError):
        raise InklingError(f"{path} is damaged. Run: python3 inkling.py train") from None


# ---------- Commands ----------

def as_text(pixels):
    rows = [pixels[i:i + 8] for i in range(0, PIXELS, 8)]
    return "\n".join("  " + "".join(" .:-=+*#@"[round(p * 8)] * 2 for p in row) for row in rows)


def command_train(_):
    practice, exam = split(load_pictures())

    def report(done, network):
        if done in (1, 2, 3, 5) or done % 10 == 0:
            loss = sum(network.loss(pixels, answer) for answer, pixels in practice) / len(practice)
            print(f"{done:>5}  {loss:>7.4f}  {accuracy(network, practice):>8.1%}  {accuracy(network, exam):>6.1%}")

    print(f"Learning from {len(practice)} pictures. The exam has {len(exam)} others.\n")
    print("Round     Loss  Practice    Exam")
    save(train(practice, report=report), exam)
    print(f"\nSaved {MODEL.name}. Open index.html to try it.")


def command_exam(_):
    network, exam = load(), split(load_pictures())[1]
    wrong = [(answer, network.guess(pixels), pixels) for answer, pixels in exam
             if network.guess(pixels) != answer]
    print(f"{len(exam) - len(wrong)} of {len(exam)} right ({1 - len(wrong) / len(exam):.1%})")
    if wrong:
        print("\nMost common mistakes:")
        for (answer, guess), count in Counter(w[:2] for w in wrong).most_common(5):
            print(f"  {answer} read as {guess}: {count}")
        answer, guess, pixels = wrong[0]
        print(f"\nThe first mistake is a {answer} that it read as {guess}:\n\n{as_text(pixels)}")


def command_experiment(_):
    pictures = load_pictures()
    practice, exam = split(pictures)
    rng = random.Random(1)

    def show(name, lesson, test, **settings):
        network = train(lesson, **settings)
        print(f"{name:<36}{accuracy(network, lesson):>8.1%}  {accuracy(network, test):>6.1%}", flush=True)

    print(f"{'Learning from':<36}Practice    Exam")
    for size in (20, 100, 400, PRACTICE):
        show(f"{size:,} pictures", practice[:size], exam, wobbly=False)
    show(f"{PRACTICE:,} pictures, wobbled", practice, exam)

    answers = [answer for answer, _ in practice[:200]]
    rng.shuffle(answers)
    nonsense = [(answer, pixels) for answer, (_, pixels) in zip(answers, practice)]
    show("200 pictures with mixed-up answers", nonsense, exam, wobbly=False, rounds=400)

    rng.shuffle(pictures)  # now the same person's writing lands on both sides
    show(f"{PRACTICE:,} pictures, leaky exam", *split(pictures), wobbly=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, job, text in [
        ("train", command_train, "teach a new network and save it"),
        ("exam", command_exam, "mark the saved network on pictures it has never seen"),
        ("experiment", command_experiment, "compare learning with memorising"),
    ]:
        commands.add_parser(name, help=text).set_defaults(job=job)
    args = parser.parse_args(argv)
    try:
        args.job(args)
        return 0
    except InklingError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
