"""Tests for the learning half of Inkling. Run with: python3 -m unittest -v"""

import contextlib
import io
import json
import math
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import inkling
from inkling import InklingError, Network, accuracy, load_pictures, softmax, split, train, wobble


class TheNetwork(unittest.TestCase):
    def setUp(self):
        rng = random.Random(3)
        self.network = Network.new(6, rng)
        self.pixels = [rng.random() for _ in range(64)]

    def test_probabilities_add_up_to_one(self):
        chances = self.network.forward(self.pixels)[1]
        self.assertAlmostEqual(sum(chances), 1)
        self.assertTrue(all(c > 0 for c in chances))

    def test_softmax_by_hand(self):
        for got, want in zip(softmax([math.log(1), math.log(3)]), [0.25, 0.75]):
            self.assertAlmostEqual(got, want)

    def test_softmax_survives_huge_scores(self):
        self.assertEqual(softmax([5000.0, 0.0]), [1.0, 0.0])

    def test_a_guess_by_hand(self):
        # One hidden neuron reads pixel 0 and doubles it. Digit 3 likes that neuron.
        first = [[2.0] + [0.0] * 63]
        second = [[1.0] if d == 3 else [0.0] for d in range(10)]
        network = Network(first, [0.0], second, [0.0] * 10)
        hidden, chances = network.forward([1.0] + [0.0] * 63)
        self.assertEqual(hidden, [2.0])
        self.assertAlmostEqual(chances[3], math.exp(2) / (math.exp(2) + 9))
        self.assertEqual(network.guess([1.0] + [0.0] * 63), 3)

    def test_backpropagation_matches_nudging_every_weight(self):
        """The key test: nudge each weight by hand and see how the loss really changes."""
        nudge, answer = 1e-5, 4
        n = self.network
        hidden, digit_blame, hidden_blame = n.blame(self.pixels, answer)
        self.assertIn(0.0, hidden)  # make sure that silent neurons are covered
        checked = 0
        for weights, biases, blames, inputs in [(n.weights1, n.bias1, hidden_blame, self.pixels),
                                                (n.weights2, n.bias2, digit_blame, hidden)]:
            for row, blame in zip([*weights, biases],
                                  [*([b * x for x in inputs] for b in blames), blames]):
                for i, expected in enumerate(blame):
                    original = row[i]
                    row[i] = original + nudge
                    up = n.loss(self.pixels, answer)
                    row[i] = original - nudge
                    down = n.loss(self.pixels, answer)
                    row[i] = original
                    self.assertAlmostEqual((up - down) / (2 * nudge), expected, places=6)
                    checked += 1
        self.assertEqual(checked, 64 * 6 + 6 + 6 * 10 + 10)

    def test_learning_moves_each_weight_by_step_times_slope(self):
        n, step = self.network, 0.1
        hidden, digit_blame, hidden_blame = n.blame(self.pixels, 4)
        want1 = [[w - step * b * x for w, x in zip(row, self.pixels)]
                 for row, b in zip(n.weights1, hidden_blame)]
        want2 = [[w - step * b * x for w, x in zip(row, hidden)]
                 for row, b in zip(n.weights2, digit_blame)]
        n.learn(self.pixels, 4, step)
        for got, want in [(n.weights1, want1), (n.weights2, want2),
                          ([n.bias1], [[-step * b for b in hidden_blame]]),
                          ([n.bias2], [[-step * b for b in digit_blame]])]:
            for got_row, want_row in zip(got, want):
                for a, b in zip(got_row, want_row):
                    self.assertAlmostEqual(a, b)

    def test_one_lesson_makes_that_mistake_smaller(self):
        before = self.network.loss(self.pixels, 4)
        self.network.learn(self.pixels, 4, 0.01)
        self.assertLess(self.network.loss(self.pixels, 4), before)


class Learning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pictures = load_pictures()
        cls.practice, cls.exam = split(cls.pictures)

    def test_the_exam_is_kept_apart(self):
        self.assertEqual((len(self.practice), len(self.exam)), (1400, 397))
        seen = {tuple(pixels) for _, pixels in self.practice}
        self.assertFalse(any(tuple(pixels) in seen for _, pixels in self.exam))

    def test_same_seed_same_network(self):
        lesson = self.practice[:30]
        one, two, other = (train(lesson, rounds=2, seed=s) for s in (1, 1, 2))
        self.assertEqual(vars(one), vars(two))
        self.assertNotEqual(vars(one), vars(other))

    def test_it_learns_something_it_can_use_on_new_writing(self):
        network = train(self.practice[:400], rounds=10, wobbly=False)
        self.assertGreater(accuracy(network, self.exam), 0.8)  # blind guessing gives 0.1

    def test_memorising_nonsense_does_not_help_in_the_exam(self):
        answers = [answer for answer, _ in self.practice[:60]]
        random.Random(1).shuffle(answers)
        nonsense = [(a, pixels) for a, (_, pixels) in zip(answers, self.practice)]
        network = train(nonsense, rounds=300, wobbly=False)
        self.assertGreater(accuracy(network, nonsense), 0.9)
        self.assertLess(accuracy(network, self.exam), 0.3)

    def test_the_saved_network_passes_the_exam(self):
        self.assertGreater(accuracy(inkling.load(), self.exam), 0.93)


class Wobbling(unittest.TestCase):
    def still(self, **changes):
        """A random generator that gives no wobble, except for the changes."""
        values = {"lean": 0, "width": 1, "height": 1, "right": 0, "down": 0, **changes}
        return mock.Mock(uniform=mock.Mock(side_effect=list(values.values())))

    def test_no_wobble_changes_nothing(self):
        pixels = load_pictures()[0][1]
        self.assertEqual(wobble(pixels, self.still()), pixels)

    def test_a_whole_step_moves_the_picture_one_pixel(self):
        pixels = [0.0] * 64
        pixels[3 * 8 + 4] = 1.0
        moved = wobble(pixels, self.still(right=1, down=1))
        self.assertEqual([i for i, p in enumerate(moved) if p], [2 * 8 + 3])

    def test_half_a_step_shares_the_ink(self):
        pixels = [0.0] * 64
        pixels[3 * 8 + 4] = 1.0
        moved = wobble(pixels, self.still(right=0.5))
        self.assertEqual({i: p for i, p in enumerate(moved) if p}, {27: 0.5, 28: 0.5})

    def test_pixels_stay_between_white_and_black(self):
        rng = random.Random(5)
        for _, pixels in load_pictures()[:100]:
            self.assertTrue(all(0 <= p <= 1 + 1e-9 for p in wobble(pixels, rng)))


class Files(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "file"

    def test_saving_and_loading_gives_the_same_guesses(self):
        network = Network.new(5, random.Random(1))
        inkling.save(network, path=self.path)
        copy = inkling.load(self.path)
        for _, pixels in load_pictures()[:20]:
            for a, b in zip(network.forward(pixels)[1], copy.forward(pixels)[1]):
                self.assertAlmostEqual(a, b, places=2)

    def test_exam_pictures_are_saved_exactly(self):
        exam = load_pictures()[:5]
        inkling.save(Network.new(2, random.Random(1)), exam, self.path)
        line = self.path.read_text().splitlines()[1]
        saved = json.loads(line.removeprefix("const EXAM = ").rstrip(";"))
        self.assertEqual([(a, [int(c, 17) / 16 for c in text]) for a, text in saved], exam)

    def test_bad_picture_files_are_explained(self):
        good = "1" + ",0" * 64
        for bad in ["hello", "1,2,3", "12" + ",0" * 64, "1" + ",17" * 64, ""]:
            self.path.write_text(good + "\n" + bad + "\n")
            with self.assertRaisesRegex(InklingError, "line 2"):
                load_pictures(self.path)

    def test_missing_or_damaged_network_is_explained(self):
        with self.assertRaisesRegex(InklingError, "no trained network"):
            inkling.load(self.path)
        for text in ["", "const MODEL = {", 'const MODEL = {"a": 1};', "const MODEL = 5;"]:
            self.path.write_text(text)
            with self.assertRaisesRegex(InklingError, "damaged"):
                inkling.load(self.path)

    def test_exam_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(inkling.main(["exam"]), 0)
        self.assertIn("of 397 right", out.getvalue())


if __name__ == "__main__":
    unittest.main()
