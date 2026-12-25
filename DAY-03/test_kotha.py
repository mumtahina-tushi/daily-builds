"""Tests for Kotha. Run with: python3 -m unittest -v"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import kotha
from kotha import Interpreter, KothaError, parse, tokenize

EXAMPLES = Path(__file__).parent / "examples"


def run(source):
    """Run a program and return what it printed."""
    output = io.StringIO()
    Interpreter(output).run(source)
    return output.getvalue()


class KothaTestCase(unittest.TestCase):
    def assertPrints(self, source, expected):
        self.assertEqual(run(source), expected)

    def assertError(self, source, words, line=None, column=None):
        """Check that the program fails with a message containing `words`."""
        with self.assertRaises(KothaError) as caught:
            run(source)
        self.assertIn(words, caught.exception.message)
        if line is not None:
            self.assertEqual((caught.exception.line, caught.exception.column), (line, column))
        return caught.exception


class LexerTests(KothaTestCase):
    def kinds(self, source):
        return [token.kind for token in tokenize(source)]

    def test_basic_tokens(self):
        self.assertEqual(
            self.kinds("let x = 2.5 # a comment"), ["let", "name", "=", "number", "eof"]
        )
        self.assertEqual(tokenize("2.5")[0].value, 2.5)
        self.assertEqual(tokenize("42")[0].value, 42)

    def test_two_character_symbols(self):
        self.assertEqual(self.kinds("a <= b != c"), ["name", "<=", "name", "!=", "name", "eof"])

    def test_text_with_escapes(self):
        self.assertEqual(tokenize(r'"say \"hi\"\n"')[0].value, 'say "hi"\n')

    def test_line_break_inside_brackets_does_not_end_statement(self):
        self.assertEqual(self.kinds("f(1,\n2)\n"), ["name", "(", "number", ",", "number", ")", "end", "eof"])

    def test_bangla_names(self):
        token = tokenize("নাম")[0]
        self.assertEqual((token.kind, token.value), ("name", "নাম"))

    def test_lexer_errors(self):
        self.assertError('let a = 1\nlet b = "oops', "no closing quote", 2, 9)
        self.assertError("let a = 5 @ 2", "unexpected character '@'", 1, 11)


class ParserTests(KothaTestCase):
    def test_multiplication_binds_tighter_than_addition(self):
        tree = parse("1 + 2 * 3").statements[0].expression
        self.assertEqual(tree.op, "+")
        self.assertEqual(tree.right.op, "*")

    def test_subtraction_groups_from_the_left(self):
        tree = parse("10 - 3 - 2").statements[0].expression
        self.assertEqual(tree.left.op, "-")         # (10 - 3) - 2

    def test_syntax_errors_point_at_the_problem(self):
        self.assertError("print(1 + 2", "expected ')' after the arguments", 1, 12)
        self.assertError("let x = 1 2", "expected the end of the line", 1, 11)
        self.assertError("let = 5", "expected a name after 'let'", 1, 5)
        self.assertError("if true {\n  print(1)\n", "never closed", 1, 9)
        self.assertError("1 < 2 < 3", "cannot be chained", 1, 7)
        self.assertError("return 5", "only be used inside a function", 1, 1)

    def test_else_may_start_on_the_next_line(self):
        self.assertPrints('if false {\n  print("a")\n}\nelse {\n  print("b")\n}', "b\n")


class InterpreterTests(KothaTestCase):
    def test_arithmetic(self):
        self.assertPrints(
            "print(1 + 2 * 3, (1 + 2) * 3, 10 - 3 - 2, 7 / 2, 6 / 3, 7 % 3, -2 * 3)",
            "7 9 5 3.5 2 1 -6\n",
        )

    def test_text_and_booleans(self):
        self.assertPrints('print("Dha" + "ka", len("Dhaka"), 3 > 2, not true)', "Dhaka 5 true false\n")

    def test_equality_is_strict_about_types(self):
        self.assertPrints('print(1 == 1.0, 1 == "1", true == 1, "a" != "b")', "true false false true\n")

    def test_and_or_stop_early(self):
        # missing() is never called, so there is no error.
        self.assertPrints("print(false and missing(), true or missing())", "false true\n")

    def test_variables_and_blocks(self):
        self.assertPrints("let x = 1\nif true {\n  x = x + 1\n}\nprint(x)", "2\n")
        self.assertError("if true {\n  let secret = 1\n}\nprint(secret)", "'secret' is not defined", 4, 7)
        self.assertError("y = 3", "does not exist yet", 1, 1)

    def test_while_loop(self):
        self.assertPrints("let i = 0\nlet total = 0\nwhile i < 5 {\n  i = i + 1\n  total = total + i\n}\nprint(total)", "15\n")

    def test_functions_and_recursion(self):
        source = "fun fact(n) {\n  if n <= 1 { return 1 }\n  return n * fact(n - 1)\n}\nprint(fact(10))"
        self.assertPrints(source, "3628800\n")

    def test_function_without_return_gives_nothing(self):
        self.assertPrints("fun hi() {\n  let a = 1\n}\nprint(hi())", "nothing\n")

    def test_closures_remember_their_variables(self):
        self.assertPrints((EXAMPLES / "counter.kotha").read_text(encoding="utf-8"), "1 2 3\n1\n")

    def test_builtins(self):
        self.assertPrints('print(str(5) + "!", num("2.5") * 2, num(" 7 ") + 1)', "5! 5.0 8\n")
        self.assertError('num("abc")', "cannot turn 'abc' into a number")

    def test_runtime_errors(self):
        self.assertError('print(1 + "a")', "turn the number into text with str()", 1, 9)
        self.assertError("print(5 / 0)", "cannot divide by zero", 1, 9)
        self.assertError("if 1 { print(1) }", "must be true or false, not a number", 1, 4)
        self.assertError("fun f(a) { return a }\nf(1, 2)", "f needs 1 value(s) but got 2", 2, 2)
        self.assertError("let x = 3\nx()", "a number cannot be called", 2, 2)
        self.assertError('-"a"', "cannot use '-' on text")

    def test_endless_recursion_is_stopped(self):
        self.assertError("fun forever(n) {\n  return forever(n + 1)\n}\nforever(0)", "calls are waiting at once")

    def test_error_message_shows_the_line(self):
        source = "let a = 1\nprint(a + b)"
        error = self.assertError(source, "'b' is not defined")
        self.assertEqual(
            error.show(source),
            "Error on line 2, column 11: 'b' is not defined\n    print(a + b)\n              ^",
        )


class ExampleTests(KothaTestCase):
    EXPECTED = {
        "hello": "Hello, Tushi!\nThis is day 3 of the Daily Build Challenge.\nYour name has 5 letters.\n",
        "fizzbuzz": "1\n2\nFizz\n4\nBuzz\nFizz\n7\n8\nFizz\nBuzz\n11\nFizz\n13\n14\nFizzBuzz\n",
        "fibonacci": "fib(10) = 55\nfib_fast(50) = 12586269025\n",
        "counter": "1 2 3\n1\n",
        "bangla": "শহর: ঢাকা\nআর দুই দিন পরে হবে দিন 5\n",
    }

    def test_every_example_runs(self):
        for name, expected in self.EXPECTED.items():
            with self.subTest(name):
                self.assertPrints((EXAMPLES / f"{name}.kotha").read_text(encoding="utf-8"), expected)


class CommandLineTests(unittest.TestCase):
    def main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = kotha.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_exit_codes(self):
        self.assertEqual(self.main("-e", "print(2 + 2)"), (0, "4\n", ""))
        code, _, err = self.main("-e", "print(nope)")
        self.assertEqual(code, 1)
        self.assertIn("'nope' is not defined", err)
        with tempfile.TemporaryDirectory() as folder:
            code, _, err = self.main(str(Path(folder, "missing.kotha")))
        self.assertEqual(code, 2)
        self.assertIn("Could not read", err)

    def test_runs_a_file(self):
        code, out, _ = self.main(str(EXAMPLES / "counter.kotha"))
        self.assertEqual((code, out), (0, "1 2 3\n1\n"))

    def test_shows_tokens_and_tree(self):
        _, tokens, _ = self.main("--tokens", "-e", "let x = 1")
        self.assertIn("name     'x'", tokens)
        _, tree, _ = self.main("--ast", "-e", "let x = 1 + 2")
        self.assertIn("value: Binary op='+'", tree)


class PromptTests(unittest.TestCase):
    def test_prompt_keeps_variables_and_reads_multiple_lines(self):
        lines = iter(["let x = 5", "x * 2", "fun sq(n) {", "  return n * n", "}", "sq(x)", "print(y)", "exit"])
        output = io.StringIO()
        code = kotha.repl(read=lambda prompt: next(lines), output=output)
        self.assertEqual(code, 0)
        text = output.getvalue()
        self.assertIn("10\n", text)
        self.assertIn("25\n", text)
        self.assertIn("'y' is not defined", text)

    def test_needs_more(self):
        self.assertTrue(kotha.needs_more("fun f() {"))
        self.assertFalse(kotha.needs_more("fun f() { return 1 }"))


if __name__ == "__main__":
    unittest.main()
