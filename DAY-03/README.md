# Day 03: Kotha, a tiny programming language

A small programming language built from scratch in Python, with variables, loops, functions and error messages that point at the mistake.

"Kotha" (কথা) means "words" in Bangla. The goal is to answer a question every programmer meets sooner or later: **what actually happens when you run a program?**

```text
fun fib(n) {
    if n < 2 {
        return n
    }
    return fib(n - 1) + fib(n - 2)
}

print("fib(10) =", fib(10))
```

## The concept: from text to result

To a computer, source code starts as plain text, just a list of characters. Kotha turns it into a result in three stages. Python, JavaScript and Java all use the same three ideas.

| Stage | Input | Output | Example |
| --- | --- | --- | --- |
| 1. Lexer | characters | tokens | `let x = 2 * 3` becomes `let`, `x`, `=`, `2`, `*`, `3` |
| 2. Parser | tokens | syntax tree | the tree below |
| 3. Interpreter | syntax tree | the result | `x` now holds `6` |

**1. The lexer** reads characters one by one and groups them into words called tokens, the way you see words in a sentence rather than single letters. It also drops spaces and comments, and remembers the line and column of each token for error messages.

**2. The parser** checks the grammar and builds a **syntax tree**. The tree shows which part belongs to which, so `1 + 2 * 3` becomes:

```text
Binary op='+'
  left: Number value=1
  right: Binary op='*'
    left: Number value=2
    right: Number value=3
```

The `*` sits deeper in the tree, so it runs first. That is how operator precedence works. Kotha uses a **recursive descent parser**: one function for each grammar rule, and the rules for tighter operators are called from the looser ones.

**3. The interpreter** walks the tree. To find the value of a `+` node, it first finds the values of its two children, then adds them. A **scope** (environment) holds the variables, and each block or function call gets a new scope linked to the one around it.

## Features

- Numbers, text, `true` and `false`
- Variables with `let`, and blocks with their own scope
- `if`, `else if`, `else` and `while`
- Functions, recursion and closures
- Built-in functions: `print`, `len`, `str` and `num`
- Error messages with the line, the column and an arrow
- An interactive prompt that remembers your variables
- `--tokens` and `--ast` to watch each stage at work
- Names can be written in Bangla, such as `let শহর = "ঢাকা"`

## Tech stack

Python 3.9+ (standard library only) and `unittest`.

## Installation

```bash
git clone https://github.com/mumtahina-tushi/daily-builds.git
cd daily-builds/DAY-03
```

There are no packages to install.

## Usage

Run a program:

```bash
python3 kotha.py examples/fizzbuzz.kotha
```

Run a line of code. Use `;` to put several statements on one line:

```bash
python3 kotha.py -e 'let x = 7; print(x * 6)'
```

Open the interactive prompt. Type `exit` or press Ctrl+D to leave:

```text
$ python3 kotha.py
kotha> let price = 120
kotha> price * 3
360
```

See each stage:

```bash
python3 kotha.py --tokens -e 'let x = 2 * (3 + 4)'
python3 kotha.py --ast examples/fibonacci.kotha
```

| Exit code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | The program has an error |
| 2 | The file could not be read |

### Example error

```text
Error on line 2, column 11: 'b' is not defined
    print(a + b)
              ^
```

## The language

```text
# A comment
let name = "Tushi"            # create a variable
name = "Tushi Rahman"         # change it

if score >= 80 and passed {
    print("A")
} else if score >= 60 {
    print("B")
} else {
    print("Try again")
}

while i < 10 {
    i = i + 1
}

fun add(a, b) {
    return a + b
}
```

| Operators | Meaning |
| --- | --- |
| `+ - * / %` | arithmetic (`+` also joins text) |
| `== != < <= > >=` | comparison |
| `and or not` | logic |

A few rules are stricter than Python, so that mistakes show up early:

- A condition must be `true` or `false`. `if 1 { }` is an error.
- Text and numbers do not mix. Use `str(5)` or `num("5")` to convert.
- `let` creates a variable. Plain `x = 1` only changes one that already exists.
- Comparisons cannot be chained. Write `0 < x and x < 10`.

## Examples

| File | Shows |
| --- | --- |
| [hello.kotha](examples/hello.kotha) | variables, text and `print` |
| [fizzbuzz.kotha](examples/fizzbuzz.kotha) | loops and `else if` |
| [fibonacci.kotha](examples/fibonacci.kotha) | recursion compared with a loop |
| [counter.kotha](examples/counter.kotha) | closures |
| [bangla.kotha](examples/bangla.kotha) | names written in Bangla |

## Tests

```bash
python3 -m unittest -v
```

The 29 tests cover the lexer, operator precedence, syntax errors, scopes, functions, closures, runtime errors, every example, the command line and the prompt.

## How it works

Everything is in [kotha.py](kotha.py), in three sections:

1. **`tokenize`** walks through the text and returns a list of `Token` objects. A line break ends a statement, except inside `( )`, so long function calls can span lines.
2. **`Parser`** has one method per grammar rule, from `or_expression` (loosest) down to `primary` (tightest). Each node of the tree is a small dataclass such as `Binary` or `If`.
3. **`Interpreter`** has one method per kind of node: `exec_If`, `eval_Binary` and so on.
   - `Environment` stores variables and points to its parent scope. Looking up a name walks outwards until it is found.
   - A `Function` keeps the scope where it was **made**. Calls use that scope as the parent, which is why `counter.kotha` remembers `count`.
   - `return` raises a small exception that carries the value back to the call, however deep inside loops it was.
   - `and` and `or` skip the right side when the left side already decides the answer.
   - A limit of 200 waiting calls turns endless recursion into a clear error instead of a crash.

## Limitations

- It is a tree-walking interpreter, so it is much slower than Python. Every step walks the tree again.
- There are no lists, dictionaries or loops over a range yet.
- An endless `while` loop runs until you press Ctrl+C.
- In the prompt, `else` must be on the same line as the `}` before it.

## Learning outcomes

- How lexers, parsers and interpreters fit together
- Writing a grammar, and using it to set operator precedence
- Building and walking a tree with recursion
- Scopes, closures and how a function call works
- Writing error messages that help people fix their code

## Future improvements

- Add lists and a `for` loop
- Compile the tree into bytecode and run it on a small virtual machine
- Suggest a name when a variable is misspelled ("did you mean `total`?")

Built with Claude as a coding mentor.
