"""Tests for Spam Filter. Run with: python3 -m unittest -v"""

import contextlib
import io
import math
import tempfile
import unittest
from pathlib import Path

import spam_filter
from spam_filter import DataError, Results, SpamFilter

EXAMPLES = [
    ("spam", "win a free prize"),
    ("spam", "free cash call 0912345678"),
    ("ham", "lunch at noon"),
    ("ham", "are you free for lunch"),
    ("ham", "see you at home"),
    ("ham", "call me at home"),
]


class TokenizeTests(unittest.TestCase):
    def test_ignores_case_punctuation_and_repeats(self):
        self.assertEqual(spam_filter.tokenize("FREE!!! free, Free."), {"free"})

    def test_keeps_apostrophes_inside_words(self):
        self.assertEqual(spam_filter.tokenize("I'll 'go' I’ll"), {"i'll", "go"})

    def test_numbers_become_shared_clues(self):
        self.assertEqual(
            spam_filter.tokenize("£100 call 0912345678"),
            {"£", "<short number>", "call", "<long number>"},
        )

    def test_empty_message(self):
        self.assertEqual(spam_filter.tokenize(" ... "), set())


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.filter = SpamFilter().train(EXAMPLES)

    def test_probability_matches_a_calculation_by_hand(self):
        # 2 spam and 4 ham messages. "free" is in 2 spam and 1 ham.
        in_spam = (2 + 2 / 6) / (2 + 2 / 6)
        in_ham = (1 + 4 / 6) / (4 + 4 / 6)
        odds = (2 / 4) * (in_spam / in_ham)
        self.assertAlmostEqual(
            self.filter.spam_probability("free"), odds / (1 + odds)
        )

    def test_unknown_words_leave_the_starting_belief(self):
        self.assertAlmostEqual(self.filter.spam_probability("zebra"), 2 / 6)
        self.assertAlmostEqual(self.filter.weight("zebra"), 0)

    def test_word_seen_only_in_ham_is_a_sign_of_ham(self):
        # The first version failed this. It added 1 to both groups, so a rare
        # word looked like spam simply because spam is the smaller group.
        examples = [("spam", "win")] * 10 + [("ham", "hello")] * 90
        trained = SpamFilter().train([*examples, ("ham", "goodo")])
        self.assertLess(trained.weight("goodo"), 0)

    def test_strongest_clue_comes_first(self):
        weights = [abs(weight) for _, weight in self.filter.clues("free lunch call")]
        self.assertEqual(len(weights), 3)
        self.assertEqual(weights, sorted(weights, reverse=True))

    def test_very_long_message_does_not_overflow(self):
        words = [f"w{chr(97 + i // 26)}{chr(97 + i % 26)}" for i in range(600)]
        for label, expected in (("spam", 1), ("ham", 0)):
            other = "ham" if label == "spam" else "spam"
            trained = SpamFilter().train([(label, " ".join(words)), (other, "hi")])
            result = trained.spam_probability(" ".join(words))
            self.assertTrue(math.isclose(result, expected, abs_tol=1e-9))

    def test_training_needs_both_labels(self):
        with self.assertRaises(DataError):
            SpamFilter().train([("ham", "hello")])


class MeasureTests(unittest.TestCase):
    def test_scores(self):
        results = Results(caught=8, missed=2, false_alarms=4, passed=86)
        self.assertAlmostEqual(results.accuracy, 0.94)
        self.assertAlmostEqual(results.baseline, 0.90)
        self.assertAlmostEqual(results.precision, 8 / 12)
        self.assertAlmostEqual(results.recall, 0.8)

    def test_no_spam_flagged_does_not_divide_by_zero(self):
        results = Results(caught=0, missed=0, false_alarms=0, passed=5)
        self.assertEqual((results.precision, results.recall), (0, 0))

    def test_split_is_repeatable_and_loses_nothing(self):
        training, testing = spam_filter.split(range(100), seed=1)
        self.assertEqual((len(training), len(testing)), (80, 20))
        self.assertEqual(sorted(training + testing), list(range(100)))
        self.assertEqual(spam_filter.split(range(100), seed=1), (training, testing))


class RealDataTests(unittest.TestCase):
    """Check the filter on the real messages."""

    @classmethod
    def setUpClass(cls):
        cls.examples = spam_filter.load_messages()

    def test_training_and_test_messages_never_overlap(self):
        training, testing = spam_filter.split(self.examples, seed=3)
        self.assertFalse(set(training) & set(testing))

    def test_beats_the_useless_filter_on_different_shuffles(self):
        for seed in range(5):
            with self.subTest(seed=seed):
                training, testing = spam_filter.split(self.examples, seed)
                results = spam_filter.evaluate(
                    SpamFilter().train(training), testing, spam_filter.THRESHOLD
                )
                self.assertGreater(results.accuracy, results.baseline + 0.05)
                self.assertGreater(results.precision, 0.8)
                self.assertGreater(results.recall, 0.9)


class CommandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name, "messages.tsv")

    def run_tool(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = spam_filter.main([*args])
        return code, output.getvalue()

    def test_check_spam_and_ham(self):
        code, output = self.run_tool("check", "You won a free prize, call 09061234567")
        self.assertEqual(code, 1)
        self.assertTrue(output.startswith("SPAM"))
        code, output = self.run_tool("check", "Are we still meeting for lunch?")
        self.assertEqual(code, 0)
        self.assertTrue(output.startswith("NOT SPAM"))

    def test_check_says_when_it_knows_no_words(self):
        code, output = self.run_tool("check", "আজ দেখা হবে?")
        self.assertEqual(code, 0)
        self.assertIn("No known words", output)

    def test_evaluate_and_words(self):
        self.assertIn("Precision:", self.run_tool("evaluate")[1])
        self.assertIn("Strongest signs of ham", self.run_tool("words")[1])

    def test_repeated_messages_and_codes_are_cleaned(self):
        self.data.write_text("ham\ta &lt; b\nham\ta &lt; b\nspam\twin\n", encoding="utf-8")
        self.assertEqual(
            spam_filter.load_messages(self.data), [("ham", "a < b"), ("spam", "win")]
        )

    def test_bad_data_returns_two(self):
        self.assertEqual(self.run_tool("--data", str(self.data), "words")[0], 2)
        self.data.write_text("ham\thello\nmaybe\twhat\n", encoding="utf-8")
        code, output = self.run_tool("--data", str(self.data), "words")
        self.assertEqual(code, 2)
        self.assertIn("line 2", output)


if __name__ == "__main__":
    unittest.main()
