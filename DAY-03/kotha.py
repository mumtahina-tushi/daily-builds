#!/usr/bin/env python3
"""Kotha: a tiny programming language, built from scratch.

"Kotha" (কথা) means "words" in Bangla. A Kotha program goes through
three stages, and each one is a section of this file:

    1. Lexer        text    -> tokens         "let x = 2"  ->  let, x, =, 2
    2. Parser       tokens  -> syntax tree    Let(x, Number(2))
    3. Interpreter  tree    -> result         x now holds 2

Usage:
    python3 kotha.py program.kotha          run a file
    python3 kotha.py -e 'print(1 + 2)'      run code typed on the command line
    python3 kotha.py                        open the interactive prompt
    python3 kotha.py --tokens program.kotha show the tokens
    python3 kotha.py --ast program.kotha    show the syntax tree

Exit codes: 0 = success, 1 = the program has an error, 2 = the file could not be read.
"""

import argparse
import sys
from dataclasses import dataclass, fields
from pathlib import Path


class KothaError(Exception):
    """A mistake in a Kotha program, with the place where it happened."""

    def __init__(self, message, line, column):
        super().__init__(message)
        self.message = message
        self.line = line
        self.column = column

    def show(self, source):
        """Explain the error and point at it in the code."""
        text = f"Error on line {self.line}, column {self.column}: {self.message}"
        lines = source.splitlines()
        if 1 <= self.line <= len(lines):
            code = lines[self.line - 1]
            # Keep tabs, so the arrow lines up under the right character.
            gap = "".join("\t" if c == "\t" else " " for c in code[: self.column - 1])
            text += f"\n    {code}\n    {gap}^"
        return text


# --------------------------------------------------------------------------
# 1. Lexer: split the text into tokens
# --------------------------------------------------------------------------

@dataclass
class Token:
    kind: str       # "number", "string", "name", "end", "eof", or the keyword or symbol itself
    value: object
    line: int
    column: int


KEYWORDS = {"let", "if", "else", "while", "fun", "return", "true", "false", "and", "or", "not"}
TWO_CHAR_SYMBOLS = {"==", "!=", "<=", ">="}
ONE_CHAR_SYMBOLS = set("+-*/%(){},=<>;")
DIGITS = "0123456789"
ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


def starts_name(char):
    return char.isidentifier()          # letters (Bangla too) and _


def continues_name(char):
    return ("a" + char).isidentifier()  # letters, digits, _ and vowel signs


def tokenize(source):
    """Turn source code into a list of tokens."""
    tokens = []
    i = 0
    line = 1
    line_start = 0      # index where the current line begins
    depth = 0           # open "(" count: a line break inside ( ) does not end a statement

    while i < len(source):
        char = source[i]
        column = i - line_start + 1

        if char == "\n":
            if depth == 0:
                tokens.append(Token("end", "\\n", line, column))
            i += 1
            line += 1
            line_start = i
        elif char in " \t\r":
            i += 1
        elif char == "#":                           # comment until the end of the line
            while i < len(source) and source[i] != "\n":
                i += 1
        elif char in DIGITS:
            start = i
            while i < len(source) and source[i] in DIGITS:
                i += 1
            if source[i : i + 1] == "." and source[i + 1 : i + 2] in tuple(DIGITS):
                i += 1
                while i < len(source) and source[i] in DIGITS:
                    i += 1
                value = float(source[start:i])
            else:
                value = int(source[start:i])
            tokens.append(Token("number", value, line, column))
        elif starts_name(char):
            start = i
            while i < len(source) and continues_name(source[i]):
                i += 1
            word = source[start:i]
            kind = word if word in KEYWORDS else "name"
            tokens.append(Token(kind, word, line, column))
        elif char == '"':
            i += 1
            chars = []
            while True:
                if i >= len(source) or source[i] == "\n":
                    raise KothaError("this text has no closing quote", line, column)
                if source[i] == '"':
                    i += 1
                    break
                if source[i] == "\\":
                    code = source[i + 1 : i + 2]
                    if code not in ESCAPES:
                        raise KothaError(f"unknown escape '\\{code}'", line, i - line_start + 1)
                    chars.append(ESCAPES[code])
                    i += 2
                else:
                    chars.append(source[i])
                    i += 1
            tokens.append(Token("string", "".join(chars), line, column))
        elif source[i : i + 2] in TWO_CHAR_SYMBOLS:
            symbol = source[i : i + 2]
            tokens.append(Token(symbol, symbol, line, column))
            i += 2
        elif char in ONE_CHAR_SYMBOLS:
            if char == "(":
                depth += 1
            elif char == ")":
                depth = max(0, depth - 1)
            kind = "end" if char == ";" else char    # ";" ends a statement, like a line break
            tokens.append(Token(kind, char, line, column))
            i += 1
        else:
            raise KothaError(f"unexpected character {char!r}", line, column)

    tokens.append(Token("eof", None, line, i - line_start + 1))
    return tokens


# --------------------------------------------------------------------------
# 2. Parser: build a syntax tree from the tokens
# --------------------------------------------------------------------------

@dataclass
class Node:
    line: int
    column: int


# Expressions produce a value.
@dataclass
class Number(Node):
    value: object

@dataclass
class String(Node):
    value: str

@dataclass
class Boolean(Node):
    value: bool

@dataclass
class Name(Node):
    name: str

@dataclass
class Unary(Node):
    op: str
    operand: Node

@dataclass
class Binary(Node):
    op: str
    left: Node
    right: Node

@dataclass
class Call(Node):
    callee: Node
    args: list


# Statements do something.
@dataclass
class Let(Node):
    name: str
    value: Node

@dataclass
class Assign(Node):
    name: str
    value: Node

@dataclass
class Block(Node):
    statements: list

@dataclass
class If(Node):
    condition: Node
    then: Block
    otherwise: object        # a Block, another If (for "else if"), or None

@dataclass
class While(Node):
    condition: Node
    body: Block

@dataclass
class FunDef(Node):
    name: str
    params: list
    body: Block

@dataclass
class Return(Node):
    value: object            # an expression, or None

@dataclass
class ExprStmt(Node):
    expression: Node

@dataclass
class Program(Node):
    statements: list


COMPARISONS = ("==", "!=", "<", "<=", ">", ">=")


def describe(token):
    """Name a token in an error message."""
    if token.kind == "eof":
        return "the end of the file"
    if token.kind == "end":
        return "the end of the line" if token.value != ";" else "';'"
    if token.kind == "string":
        return "text"
    if token.kind == "number":
        return f"the number {token.value}"
    if token.kind == "name":
        return f"the name '{token.value}'"
    return f"'{token.value}'"


class Parser:
    """A recursive descent parser: one method for each rule of the grammar.

    Rules lower in the list bind more tightly, which is how 1 + 2 * 3 becomes
    1 + (2 * 3):

        expression  ->  or
        or          ->  and ( "or" and )*
        and         ->  not ( "and" not )*
        not         ->  "not" not  |  comparison
        comparison  ->  sum ( ("==" | "<" | ...) sum )?
        sum         ->  product ( ("+" | "-") product )*
        product     ->  unary ( ("*" | "/" | "%") unary )*
        unary       ->  "-" unary  |  call
        call        ->  primary ( "(" arguments ")" )*
        primary     ->  number | text | true | false | name | "(" expression ")"
    """

    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0
        self.function_depth = 0

    # Helpers for moving through the tokens
    def peek(self, offset=0):
        return self.tokens[min(self.pos + offset, len(self.tokens) - 1)]

    def check(self, *kinds):
        return self.peek().kind in kinds

    def advance(self):
        token = self.peek()
        if token.kind != "eof":
            self.pos += 1
        return token

    def match(self, *kinds):
        return self.advance() if self.check(*kinds) else None

    def expect(self, kind, message):
        if self.check(kind):
            return self.advance()
        token = self.peek()
        raise KothaError(f"{message}, but found {describe(token)}", token.line, token.column)

    def skip_line_ends(self):
        while self.match("end"):
            pass

    def finish_statement(self):
        """A simple statement must end with a line break, ';', '}' or the end of the file."""
        if self.match("end") or self.check("}", "eof"):
            return
        token = self.peek()
        raise KothaError(
            f"expected the end of the line, but found {describe(token)}", token.line, token.column
        )

    # Statements
    def parse_program(self):
        statements = []
        self.skip_line_ends()
        while not self.check("eof"):
            statements.append(self.statement())
            self.skip_line_ends()
        return Program(1, 1, statements)

    def statement(self):
        token = self.peek()
        if token.kind == "let":
            return self.let_statement()
        if token.kind == "if":
            return self.if_statement()
        if token.kind == "while":
            return self.while_statement()
        if token.kind == "fun":
            return self.fun_definition()
        if token.kind == "return":
            return self.return_statement()
        if token.kind == "name" and self.peek(1).kind == "=":
            name = self.advance()
            self.advance()                                  # the "="
            value = self.expression()
            self.finish_statement()
            return Assign(name.line, name.column, name.value, value)
        expression = self.expression()
        self.finish_statement()
        return ExprStmt(expression.line, expression.column, expression)

    def let_statement(self):
        keyword = self.advance()
        name = self.expect("name", "expected a name after 'let'")
        self.expect("=", f"expected '=' after '{name.value}'")
        value = self.expression()
        self.finish_statement()
        return Let(keyword.line, keyword.column, name.value, value)

    def block(self):
        opening = self.expect("{", "expected '{' to start a block")
        statements = []
        self.skip_line_ends()
        while not self.check("}"):
            if self.check("eof"):
                raise KothaError("this '{' is never closed with '}'", opening.line, opening.column)
            statements.append(self.statement())
            self.skip_line_ends()
        self.advance()                                      # the "}"
        return Block(opening.line, opening.column, statements)

    def if_statement(self):
        keyword = self.advance()
        condition = self.expression()
        then = self.block()
        otherwise = None
        saved = self.pos
        self.skip_line_ends()                               # allow "else" on the next line
        if self.match("else"):
            otherwise = self.if_statement() if self.check("if") else self.block()
        else:
            self.pos = saved
        return If(keyword.line, keyword.column, condition, then, otherwise)

    def while_statement(self):
        keyword = self.advance()
        condition = self.expression()
        body = self.block()
        return While(keyword.line, keyword.column, condition, body)

    def fun_definition(self):
        keyword = self.advance()
        name = self.expect("name", "expected a function name after 'fun'")
        self.expect("(", f"expected '(' after '{name.value}'")
        params = []
        if not self.check(")"):
            while True:
                param = self.expect("name", "expected a parameter name")
                if param.value in params:
                    raise KothaError(
                        f"the parameter '{param.value}' is used twice", param.line, param.column
                    )
                params.append(param.value)
                if not self.match(","):
                    break
        self.expect(")", "expected ')' after the parameters")
        self.function_depth += 1
        body = self.block()
        self.function_depth -= 1
        return FunDef(keyword.line, keyword.column, name.value, params, body)

    def return_statement(self):
        keyword = self.advance()
        if self.function_depth == 0:
            raise KothaError("'return' can only be used inside a function", keyword.line, keyword.column)
        value = None if self.check("end", "}", "eof") else self.expression()
        self.finish_statement()
        return Return(keyword.line, keyword.column, value)

    # Expressions, from the loosest rule to the tightest
    def expression(self):
        return self.or_expression()

    def or_expression(self):
        left = self.and_expression()
        while self.check("or"):
            op = self.advance()
            left = Binary(op.line, op.column, "or", left, self.and_expression())
        return left

    def and_expression(self):
        left = self.not_expression()
        while self.check("and"):
            op = self.advance()
            left = Binary(op.line, op.column, "and", left, self.not_expression())
        return left

    def not_expression(self):
        if self.check("not"):
            op = self.advance()
            return Unary(op.line, op.column, "not", self.not_expression())
        return self.comparison()

    def comparison(self):
        left = self.sum()
        if self.check(*COMPARISONS):
            op = self.advance()
            left = Binary(op.line, op.column, op.kind, left, self.sum())
            if self.check(*COMPARISONS):
                token = self.peek()
                raise KothaError(
                    "comparisons cannot be chained; join them with 'and'", token.line, token.column
                )
        return left

    def sum(self):
        left = self.product()
        while self.check("+", "-"):
            op = self.advance()
            left = Binary(op.line, op.column, op.kind, left, self.product())
        return left

    def product(self):
        left = self.unary()
        while self.check("*", "/", "%"):
            op = self.advance()
            left = Binary(op.line, op.column, op.kind, left, self.unary())
        return left

    def unary(self):
        if self.check("-"):
            op = self.advance()
            return Unary(op.line, op.column, "-", self.unary())
        return self.call()

    def call(self):
        expression = self.primary()
        while self.check("("):
            paren = self.advance()
            args = []
            if not self.check(")"):
                while True:
                    args.append(self.expression())
                    if not self.match(","):
                        break
            self.expect(")", "expected ')' after the arguments")
            expression = Call(paren.line, paren.column, expression, args)
        return expression

    def primary(self):
        token = self.peek()
        if token.kind == "number":
            self.advance()
            return Number(token.line, token.column, token.value)
        if token.kind == "string":
            self.advance()
            return String(token.line, token.column, token.value)
        if token.kind in ("true", "false"):
            self.advance()
            return Boolean(token.line, token.column, token.kind == "true")
        if token.kind == "name":
            self.advance()
            return Name(token.line, token.column, token.value)
        if token.kind == "(":
            self.advance()
            inner = self.expression()
            self.expect(")", f"expected ')' to close the '(' on line {token.line}")
            return inner
        raise KothaError(f"expected a value, but found {describe(token)}", token.line, token.column)


def parse(source):
    return Parser(tokenize(source)).parse_program()


def show_tree(node, indent=0):
    """Draw a syntax tree as indented text."""
    pad = "  " * indent
    details = []
    children = []
    for field in fields(node):
        if field.name in ("line", "column"):
            continue
        value = getattr(node, field.name)
        if isinstance(value, Node) or (value and isinstance(value, list) and isinstance(value[0], Node)):
            children.append((field.name, value))
        elif value is not None:
            details.append(f"{field.name}={value!r}")
    lines = [f"{pad}{type(node).__name__} {' '.join(details)}".rstrip()]
    for name, child in children:
        if isinstance(child, Node):
            text = show_tree(child, indent + 1)
            lines.append(f"{pad}  {name}: {text.lstrip()}")
        else:
            if name != "statements":
                lines.append(f"{pad}  {name}:")
            for item in child:
                lines.append(show_tree(item, indent + (1 if name == "statements" else 2)))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 3. Interpreter: walk the tree and run it
# --------------------------------------------------------------------------

class Environment:
    """The variables of one scope, plus a link to the scope around it."""

    def __init__(self, parent=None):
        self.values = {}
        self.parent = parent

    def find(self, name):
        """Return the nearest scope that has this name, or None."""
        scope = self
        while scope is not None:
            if name in scope.values:
                return scope
            scope = scope.parent
        return None


class Function:
    """A function written in Kotha. It remembers the scope it was made in."""

    def __init__(self, definition, closure):
        self.definition = definition
        self.closure = closure


class Builtin:
    """A function written in Python, such as print."""

    def __init__(self, name, arity, run):
        self.name = name
        self.arity = arity          # None means any number of values
        self.run = run


class ReturnSignal(Exception):
    """Carries a return value out of a function, however deep it is."""

    def __init__(self, value):
        super().__init__()
        self.value = value


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def type_name(value):
    if value is None:
        return "nothing"
    if isinstance(value, bool):
        return "a boolean"
    if is_number(value):
        return "a number"
    if isinstance(value, str):
        return "text"
    return "a function"


def show(value):
    """Turn a value into the text that print shows."""
    if value is None:
        return "nothing"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Function):
        return f"<fun {value.definition.name}>"
    if isinstance(value, Builtin):
        return f"<built-in fun {value.name}>"
    return str(value)


def equal(a, b):
    if is_number(a) and is_number(b):
        return a == b
    return type(a) is type(b) and a == b


class Interpreter:
    MAX_DEPTH = 200     # how many function calls may be waiting at once

    def __init__(self, output=None):
        self.output = output
        self.depth = 0
        self.globals = Environment()
        for builtin in (
            Builtin("print", None, self.builtin_print),
            Builtin("len", 1, self.builtin_len),
            Builtin("str", 1, lambda args, node: show(args[0])),
            Builtin("num", 1, self.builtin_num),
        ):
            self.globals.values[builtin.name] = builtin

    def write(self, text):
        (self.output or sys.stdout).write(text + "\n")

    def run(self, source, echo=False):
        """Run a program. With echo, show the value of each bare expression."""
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 10_000))
        try:
            program = parse(source)
            for statement in program.statements:
                value = self.execute(statement, self.globals)
                if echo and isinstance(statement, ExprStmt) and value is not None:
                    self.write(show(value))
        except RecursionError:
            self.depth = 0
            raise KothaError("the program is nested too deeply", 1, 1) from None

    # Statements: one method per kind of node
    def execute(self, node, scope):
        return getattr(self, "exec_" + type(node).__name__)(node, scope)

    def exec_ExprStmt(self, node, scope):
        return self.evaluate(node.expression, scope)

    def exec_Let(self, node, scope):
        scope.values[node.name] = self.evaluate(node.value, scope)

    def exec_Assign(self, node, scope):
        value = self.evaluate(node.value, scope)
        owner = scope.find(node.name)
        if owner is None:
            raise KothaError(
                f"'{node.name}' does not exist yet; create it with 'let {node.name} = ...'",
                node.line, node.column,
            )
        owner.values[node.name] = value

    def exec_Block(self, node, scope):
        inner = Environment(scope)          # names made inside a block stay inside it
        for statement in node.statements:
            self.execute(statement, inner)

    def exec_If(self, node, scope):
        if self.condition(node.condition, scope, "if"):
            self.exec_Block(node.then, scope)
        elif node.otherwise is not None:
            self.execute(node.otherwise, scope)

    def exec_While(self, node, scope):
        while self.condition(node.condition, scope, "while"):
            self.exec_Block(node.body, scope)

    def exec_FunDef(self, node, scope):
        scope.values[node.name] = Function(node, scope)

    def exec_Return(self, node, scope):
        value = None if node.value is None else self.evaluate(node.value, scope)
        raise ReturnSignal(value)

    def condition(self, expression, scope, word):
        value = self.evaluate(expression, scope)
        if not isinstance(value, bool):
            raise KothaError(
                f"the condition after '{word}' must be true or false, not {type_name(value)}",
                expression.line, expression.column,
            )
        return value

    # Expressions: one method per kind of node, each returns a value
    def evaluate(self, node, scope):
        return getattr(self, "eval_" + type(node).__name__)(node, scope)

    def eval_Number(self, node, scope):
        return node.value

    eval_String = eval_Boolean = eval_Number

    def eval_Name(self, node, scope):
        owner = scope.find(node.name)
        if owner is None:
            raise KothaError(f"'{node.name}' is not defined", node.line, node.column)
        return owner.values[node.name]

    def eval_Unary(self, node, scope):
        value = self.evaluate(node.operand, scope)
        if node.op == "-":
            if not is_number(value):
                raise KothaError(f"cannot use '-' on {type_name(value)}", node.line, node.column)
            return -value
        if not isinstance(value, bool):
            raise KothaError(f"'not' needs true or false, not {type_name(value)}", node.line, node.column)
        return not value

    def eval_Binary(self, node, scope):
        op = node.op
        left = self.evaluate(node.left, scope)

        if op in ("and", "or"):
            self.need_boolean(left, op, node.left)
            if op == "and" and not left:
                return False            # short circuit: the right side never runs
            if op == "or" and left:
                return True
            right = self.evaluate(node.right, scope)
            self.need_boolean(right, op, node.right)
            return right

        right = self.evaluate(node.right, scope)
        if op == "==":
            return equal(left, right)
        if op == "!=":
            return not equal(left, right)
        if op == "+" and isinstance(left, str) and isinstance(right, str):
            return left + right

        both_numbers = is_number(left) and is_number(right)
        both_text = isinstance(left, str) and isinstance(right, str)
        if op in ("<", "<=", ">", ">=") and (both_numbers or both_text):
            return {"<": left < right, "<=": left <= right, ">": left > right, ">=": left >= right}[op]
        if not both_numbers or op in ("<", "<=", ">", ">="):
            message = f"cannot use '{op}' with {type_name(left)} and {type_name(right)}"
            if op == "+" and (isinstance(left, str) or isinstance(right, str)):
                message += "; turn the number into text with str()"
            raise KothaError(message, node.line, node.column)

        if op in ("/", "%") and right == 0:
            raise KothaError("cannot divide by zero", node.line, node.column)
        if op == "+":
            return left + right
        if op == "-":
            return left - right
        if op == "*":
            return left * right
        if op == "%":
            return left % right
        if isinstance(left, int) and isinstance(right, int) and left % right == 0:
            return left // right        # 6 / 3 is 2, not 2.0
        return left / right

    def need_boolean(self, value, op, node):
        if not isinstance(value, bool):
            raise KothaError(f"'{op}' needs true or false, not {type_name(value)}", node.line, node.column)

    def eval_Call(self, node, scope):
        callee = self.evaluate(node.callee, scope)
        args = [self.evaluate(arg, scope) for arg in node.args]

        if isinstance(callee, Builtin):
            if callee.arity is not None and len(args) != callee.arity:
                raise KothaError(
                    f"{callee.name} needs {callee.arity} value(s) but got {len(args)}", node.line, node.column
                )
            return callee.run(args, node)

        if not isinstance(callee, Function):
            raise KothaError(f"{type_name(callee)} cannot be called like a function", node.line, node.column)

        definition = callee.definition
        if len(args) != len(definition.params):
            raise KothaError(
                f"{definition.name} needs {len(definition.params)} value(s) but got {len(args)}",
                node.line, node.column,
            )
        if self.depth >= self.MAX_DEPTH:
            raise KothaError(
                f"more than {self.MAX_DEPTH} calls are waiting at once; "
                "does a function keep calling itself?",
                node.line, node.column,
            )

        # The new scope's parent is where the function was MADE, not where it is
        # called. That is what lets a function remember variables (a closure).
        local = Environment(callee.closure)
        local.values.update(zip(definition.params, args))
        self.depth += 1
        try:
            for statement in definition.body.statements:
                self.execute(statement, local)
        except ReturnSignal as signal:
            return signal.value
        finally:
            self.depth -= 1
        return None

    # Built-in functions
    def builtin_print(self, args, node):
        self.write(" ".join(show(arg) for arg in args))

    def builtin_len(self, args, node):
        if not isinstance(args[0], str):
            raise KothaError(f"len needs text, not {type_name(args[0])}", node.line, node.column)
        return len(args[0])

    def builtin_num(self, args, node):
        value = args[0]
        if is_number(value):
            return value
        if isinstance(value, str):
            for convert in (int, float):
                try:
                    return convert(value.strip())
                except ValueError:
                    pass
        raise KothaError(f"cannot turn {show(value)!r} into a number", node.line, node.column)


# --------------------------------------------------------------------------
# Command line and interactive prompt
# --------------------------------------------------------------------------

def needs_more(source):
    """True if the code has an unclosed '{' or '(' and the prompt should keep reading."""
    try:
        tokens = tokenize(source)
    except KothaError:
        return False
    opened = sum(t.kind in ("{", "(") for t in tokens)
    closed = sum(t.kind in ("}", ")") for t in tokens)
    return opened > closed


def repl(read=input, output=None):
    """Read, Evaluate, Print, Loop: run code one piece at a time."""
    out = output or sys.stdout
    interpreter = Interpreter(output)
    out.write("Kotha prompt. Type code and press Enter. Type 'exit' or press Ctrl+D to leave.\n")
    while True:
        try:
            source = read("kotha> ")
            while needs_more(source):
                source += "\n" + read("...    ")
        except EOFError:
            out.write("\n")
            return 0
        except KeyboardInterrupt:
            out.write("\n")
            continue
        if source.strip() == "exit":
            return 0
        try:
            interpreter.run(source, echo=True)
        except KothaError as error:
            out.write(error.show(source) + "\n")
        except KeyboardInterrupt:
            interpreter.depth = 0
            out.write("Stopped.\n")


def show_tokens(source):
    lines = []
    for token in tokenize(source):
        shown = repr(token.value) if token.kind in ("number", "string", "name") else ""
        lines.append(f"{token.line:>3}:{token.column:<4} {token.kind:<8} {shown}".rstrip())
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run programs written in Kotha, a tiny language.")
    parser.add_argument("file", nargs="?", help="a .kotha file to run (leave out to open the prompt)")
    parser.add_argument("-e", "--execute", metavar="CODE", help="run CODE instead of a file")
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument("--tokens", action="store_true", help="show the tokens instead of running")
    stage.add_argument("--ast", action="store_true", help="show the syntax tree instead of running")
    args = parser.parse_args(argv)

    if args.execute is not None and args.file:
        parser.error("give a file or -e, not both")
    if args.execute is not None:
        source = args.execute
    elif args.file:
        try:
            source = Path(args.file).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            print(f"Could not read {args.file}: {error}", file=sys.stderr)
            return 2
    elif args.tokens or args.ast:
        parser.error("--tokens and --ast need a file or -e")
    else:
        return repl()

    try:
        if args.tokens:
            print(show_tokens(source))
        elif args.ast:
            print(show_tree(parse(source)))
        else:
            Interpreter().run(source)
    except KothaError as error:
        print(error.show(source), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
