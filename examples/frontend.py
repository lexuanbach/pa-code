"""Strict source parser for core Pebble, with statement source spans.

No host-language eval, implicit casts, division, calls, declarations, or recovery
that silently drops input. Desugaring produces the existing tuple AST.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Span:
    line: int
    column: int
    end_line: int
    end_column: int


class ParseError(ValueError):
    def __init__(self, message, line, column):
        self.line, self.column = line, column
        super().__init__(f'{line}:{column}: {message}')


@dataclass(frozen=True)
class Token:
    text: str
    line: int
    column: int
    end_line: int
    end_column: int


@dataclass(frozen=True)
class Source:
    program: list
    locations: dict


TOKEN = re.compile(r'//[^\n]*|\s+|[0-9]+|[A-Za-z_][A-Za-z_0-9]*|:=|==|!=|<=|>=|&&|\|\||[+*\-<>(){};!]')
RESERVED = frozenset(('if', 'else', 'while', 'input', 'skip', 'assert', 'assume',
                      'true', 'false', 'and', 'or', 'not'))
IDENTIFIER = re.compile(r'[A-Za-z_][A-Za-z_0-9]*\Z')


def tokenize(text):
    tokens, offset, line, column = [], 0, 1, 1
    while offset < len(text):
        match = TOKEN.match(text, offset)
        if match is None:
            raise ParseError(f'unsupported character {text[offset]!r}', line, column)
        word = match.group()
        start_line, start_column = line, column
        if '\n' in word:
            line += word.count('\n'); column = len(word.rsplit('\n', 1)[1]) + 1
        else:
            column += len(word)
        if not word.isspace() and not word.startswith('//'):
            tokens.append(Token(word, start_line, start_column, line, column))
        offset = match.end()
    tokens.append(Token('<eof>', line, column, line, column))
    return tokens


class Parser:
    precedence = {'or': 1, '||': 1, 'and': 2, '&&': 2,
                  '==': 3, '!=': 3, '<': 3, '<=': 3, '>': 3, '>=': 3,
                  '+': 4, '-': 4, '*': 5}

    def __init__(self, text):
        self.tokens, self.index, self.locations = tokenize(text), 0, {}

    @property
    def current(self):
        return self.tokens[self.index]

    def fail(self, message, token=None):
        token = token or self.current
        raise ParseError(message, token.line, token.column)

    def take(self, text=None):
        token = self.current
        if text is not None and token.text != text:
            self.fail(f'expected {text!r}, found {token.text!r}')
        if token.text != '<eof>':
            self.index += 1
        return token

    def expression(self, minimum=1):
        token = self.take()
        word = token.text
        if word == '(':
            value, kind = self.expression()
            self.take(')')
        elif word in ('-', 'not', '!'):
            value, kind = self.expression(6)
            required = 'integer' if word == '-' else 'Boolean'
            if kind != required: self.fail(f'{word!r} requires a {required} operand', token)
            value = ('-', 0, value) if word == '-' else ('not', value)
        elif word in ('true', 'false'):
            value, kind = word == 'true', 'Boolean'
        elif word.isascii() and word.isdecimal():
            value, kind = int(word), 'integer'
        elif IDENTIFIER.fullmatch(word) and word not in RESERVED:
            value, kind = word, 'integer'
        else:
            self.fail(f'expected an expression, found {word!r}', token)
        while self.precedence.get(self.current.text, 0) >= minimum:
            op_token = self.take(); op = op_token.text
            right, right_kind = self.expression(self.precedence[op] + 1)
            required = 'Boolean' if op in ('and', 'or', '&&', '||') else 'integer'
            if kind != required or right_kind != required:
                self.fail(f'{op!r} requires two {required} operands', op_token)
            if op in ('and', '&&', 'or', '||'):
                value, kind = ('and' if op in ('and', '&&') else 'or', value, right), 'Boolean'
            elif op in ('+', '-', '*'):
                value, kind = (op, value, right), 'integer'
            else:
                if op == '!=': value = ('not', ('==', value, right))
                elif op == '>': value = ('<', right, value)
                elif op == '>=': value = ('<=', right, value)
                else: value = (op, value, right)
                kind = 'Boolean'
        return value, kind

    def boolean(self):
        start = self.current
        value, kind = self.expression()
        if kind != 'Boolean': self.fail('a condition must be Boolean', start)
        return value

    def block(self, path):
        self.take('{')
        result = self.sequence(path, '}')
        self.take('}')
        return result

    def statement(self, path):
        start = self.current
        word = self.take().text
        if word == 'skip':
            result = ('skip',); self.take(';')
        elif word in ('assert', 'assume'):
            self.take('('); guard = self.boolean(); self.take(')'); self.take(';')
            result = (word, guard)
        elif word in ('if', 'while'):
            self.take('('); guard = self.boolean(); self.take(')')
            body = self.block(path + ('then' if word == 'if' else 'body',))
            if word == 'if':
                self.take('else'); other = self.block(path + ('else',))
                result = ('if', guard, body, other)
            else:
                result = ('while', guard, body)
        elif IDENTIFIER.fullmatch(word) and word not in RESERVED:
            self.take(':=')
            if self.current.text == 'input':
                self.take('input'); self.take('('); self.take(')')
                result = ('input', word)
            else:
                value, kind = self.expression()
                if kind != 'integer': self.fail('assignment requires an integer expression', start)
                result = ('assign', word, value)
            self.take(';')
        else:
            self.fail(f'unsupported statement {word!r}', start)
        end = self.tokens[self.index - 1]
        self.locations[path] = Span(start.line, start.column, end.end_line, end.end_column)
        return result

    def sequence(self, path=(), stop='<eof>'):
        result = []
        while self.current.text != stop:
            if self.current.text == '<eof>': self.fail(f'expected {stop!r} before end of input')
            result.append(self.statement(path + (len(result),)))
        return result


def parse(text):
    parser = Parser(text)
    program = parser.sequence()
    parser.take('<eof>')
    return Source(program, parser.locations)
