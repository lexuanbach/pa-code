"""A concrete interpreter for the book's integer-only Pebble core.

AST nodes are tuples. This interpreter follows one supplied input stream;
it is an execution oracle, not an exhaustive analyzer. Errors in the AST
raise ValueError. Finite fuel or exhausted input returns an explicit status.
"""
from dataclasses import dataclass
from typing import Mapping, Iterable


def arithmetic(expr, store):
    if type(expr) is int:
        return expr
    if isinstance(expr, str):
        if expr not in store:
            raise ValueError(f"Initial store omits variable {expr!r}")
        return store[expr]
    if not isinstance(expr, tuple) or len(expr) != 3:
        raise ValueError(f"Invalid arithmetic expression: {expr!r}")
    op, left, right = expr
    a, b = arithmetic(left, store), arithmetic(right, store)
    if op == '+':
        return a + b
    if op == '-':
        return a - b
    if op == '*':
        return a * b
    raise ValueError(f"Unsupported arithmetic operator {op!r}")


def boolean(expr, store):
    if type(expr) is bool:
        return expr
    if not isinstance(expr, tuple) or not expr:
        raise ValueError(f"Invalid Boolean expression: {expr!r}")
    op = expr[0]
    if op == 'not' and len(expr) == 2:
        return not boolean(expr[1], store)
    if op in ('and', 'or') and len(expr) == 3:
        # Pure and total expressions make short-circuiting observationally inert.
        a, b = boolean(expr[1], store), boolean(expr[2], store)
        return a and b if op == 'and' else a or b
    if op in ('==', '<', '<=') and len(expr) == 3:
        a, b = arithmetic(expr[1], store), arithmetic(expr[2], store)
        return {'==': a == b, '<': a < b, '<=': a <= b}[op]
    raise ValueError(f"Unsupported Boolean expression {expr!r}")


@dataclass(frozen=True)
class Result:
    status: str
    store: dict
    steps: int


def execute(program: list, initial: Mapping[str, int],
            inputs: Iterable[int] = (), fuel: int = 10000) -> Result:
    """Run a command list. Status: done, error, blocked, fuel, or input.

    Fuel counts command dispatches, including loop-condition tests.
    A blocked assumption is a discarded trace, not successful termination.
    """
    if type(fuel) is not int or fuel < 0:
        raise ValueError('fuel must be a nonnegative integer')
    if any(type(v) is not int for v in initial.values()):
        raise ValueError('store values must be mathematical integers')
    store = dict(initial)
    stream = iter(inputs)
    pending = list(reversed(program))
    steps = 0
    while pending:
        if steps == fuel:
            return Result('fuel', dict(store), steps)
        command = pending.pop()
        if not isinstance(command, tuple) or not command:
            raise ValueError(f'Invalid command {command!r}')
        steps += 1
        op = command[0]
        if op == 'skip' and len(command) == 1:
            continue
        if op == 'assign' and len(command) == 3:
            _, name, expr = command
            store[name] = arithmetic(expr, store)
        elif op == 'input' and len(command) == 2:
            try:
                value = next(stream)
            except StopIteration:
                return Result('input', dict(store), steps)
            if type(value) is not int:
                raise ValueError('inputs must be integers')
            store[command[1]] = value
        elif op in ('assume', 'assert') and len(command) == 2:
            if not boolean(command[1], store):
                return Result('blocked' if op == 'assume' else 'error',
                              dict(store), steps)
        elif op == 'if' and len(command) == 4:
            chosen = command[2] if boolean(command[1], store) else command[3]
            pending.extend(reversed(chosen))
        elif op == 'while' and len(command) == 3:
            if boolean(command[1], store):
                pending.append(command)
                pending.extend(reversed(command[2]))
        else:
            raise ValueError(f'Unsupported command {command!r}')
    return Result('done', dict(store), steps)


def counter_program():
    return [('input', 'n'), ('assume', ('<=', 0, 'n')),
            ('assign', 'i', 0),
            ('while', ('<', 'i', 'n'), [('assign', 'i', ('+', 'i', 1))]),
            ('assert', ('==', 'i', 'n'))]


if __name__ == '__main__':
    for n in [-1, 0, 1, 5]:
        result = execute(counter_program(), {'i': 0, 'n': 0}, [n])
        print(n, result.status, result.store)
