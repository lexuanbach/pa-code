"""Optimization of pure integer Pebble under an explicit observation contract.

One constant-simplification pass, then structured dead-assignment elimination.
Normal outputs, assertion/blocking outcomes, input consumption, and divergence
matter; private temporaries and dispatch counts do not. No heap, calls, machine
arithmetic, code motion, or compiler-correctness certificate is implemented.
"""
from dataclasses import dataclass
from examples.interval_analyzer import compile_program, variables
from examples.dynamic import trace


def arithmetic(expr, constants):
    if type(expr) is int:
        return expr
    if isinstance(expr, str):
        return constants.get(expr, expr)
    op, left, right = expr
    a, b = arithmetic(left, constants), arithmetic(right, constants)
    if type(a) is int and type(b) is int:
        return {'+': lambda: a + b, '-': lambda: a - b, '*': lambda: a * b}[op]()
    if op == '+':
        if a == 0: return b
        if b == 0: return a
    if op == '-':
        if b == 0: return a
        if a == b: return 0
    if op == '*':
        if a == 0 or b == 0: return 0
        if a == 1: return b
        if b == 1: return a
    return op, a, b


def condition(expr, constants):
    if type(expr) is bool:
        return expr
    op = expr[0]
    if op == 'not':
        a = condition(expr[1], constants)
        return not a if type(a) is bool else ('not', a)
    if op in ('and', 'or'):
        a, b = condition(expr[1], constants), condition(expr[2], constants)
        if op == 'and':
            if a is False or b is False: return False
            if a is True: return b
            if b is True: return a
        else:
            if a is True or b is True: return True
            if a is False: return b
            if b is False: return a
        return op, a, b
    a, b = arithmetic(expr[1], constants), arithmetic(expr[2], constants)
    if type(a) is int and type(b) is int:
        return {'==': a == b, '<': a < b, '<=': a <= b}[op]
    if a == b:
        return op != '<'
    return op, a, b


def written(program):
    result = set()
    for command in program:
        if command[0] in ('assign', 'input'):
            result.add(command[1])
        elif command[0] == 'if':
            result.update(written(command[2])); result.update(written(command[3]))
        elif command[0] == 'while':
            result.update(written(command[2]))
    return result


def simplify(program, constants=None):
    """Internal pass over already validated syntax; no external entry facts."""
    constants, result = dict(constants or {}), []
    for command in program:
        op = command[0]
        if op == 'skip':
            continue
        if op == 'assign':
            name, expr = command[1], arithmetic(command[2], constants)
            result.append(('assign', name, expr))
            if type(expr) is int: constants[name] = expr
            else: constants.pop(name, None)
        elif op == 'input':
            constants.pop(command[1], None)
            result.append(command)
        elif op in ('assert', 'assume'):
            result.append((op, condition(command[1], constants)))
        elif op == 'if':
            guard = condition(command[1], constants)
            if type(guard) is bool:
                branch, constants = simplify(command[2] if guard else command[3], constants)
                result.extend(branch)
            else:
                yes, yes_facts = simplify(command[2], constants)
                no, no_facts = simplify(command[3], constants)
                constants = {x: v for x, v in yes_facts.items() if x in no_facts and no_facts[x] == v}
                result.append(('if', guard, yes, no))
        elif op == 'while':
            if condition(command[1], constants) is False:
                continue  # Guard is false on the initial visit; body never executes.
            constants = {x: v for x, v in constants.items() if x not in written(command[2])}
            guard = condition(command[1], constants)
            body, _ = simplify(command[2], constants)
            result.append(('while', guard, body))
        else:
            raise ValueError('unsupported instruction')
    return result, constants


def eliminate(program, live_after):
    live, reversed_result = set(live_after), []
    for command in reversed(program):
        op = command[0]
        if op == 'skip':
            continue
        if op == 'assign':
            if command[1] not in live:
                continue
            live = (live - {command[1]}) | variables(command[2])
            kept = command
        elif op == 'input':
            live.discard(command[1])
            kept = command  # Consuming an input is observable even when its value is dead.
        elif op in ('assert', 'assume'):
            live.update(variables(command[1]))
            kept = command
        elif op == 'if':
            yes, yes_live = eliminate(command[2], live)
            no, no_live = eliminate(command[3], live)
            if not yes and not no:
                continue  # The pure, total guard has no observation by itself.
            live = yes_live | no_live | variables(command[1])
            kept = ('if', command[1], yes, no)
        elif op == 'while':
            base = live | variables(command[1])
            header = set(base)
            while True:
                body, before = eliminate(command[2], header)
                candidate = header | base | before
                if candidate == header:
                    break
                header = candidate
            live = header
            kept = ('while', command[1], body)  # Even an empty loop can diverge.
        else:
            raise ValueError('unsupported instruction')
        reversed_result.append(kept)
    return list(reversed(reversed_result)), live


@dataclass(frozen=True)
class Stages:
    simplified: list
    optimized: list


def optimize_stages(program, outputs):
    compile_program(program)  # Validate dead syntax before any simplification.
    outputs = frozenset(outputs)
    if any(not isinstance(name, str) or not name for name in outputs):
        raise ValueError('outputs must be nonempty variable names')
    simplified, _ = simplify(program)
    result, _ = eliminate(simplified, outputs)
    compile_program(result)
    return Stages(simplified, result)


def optimize(program, outputs):
    return optimize_stages(program, outputs).optimized


@dataclass(frozen=True)
class Comparison:
    status: str
    source: object
    target: object


def compare(source, target, outputs, initial, inputs=(), max_steps=1000):
    """Finite execution evidence, never a universal validation certificate.

    A fuel/input cutoff makes this comparison inconclusive. On complete runs,
    compare statuses and consumed input values, plus outputs on normal exit.
    Error/blocking stores and dispatch counts are outside the contract.
    """
    outputs = tuple(outputs)
    if any(name not in initial for name in outputs):
        raise ValueError('the total initial store must include output variables')
    tape = tuple(inputs)
    before = trace(source, initial, tape, max_steps=max_steps)
    after = trace(target, initial, tape, max_steps=max_steps)
    if before.status in ('fuel', 'input') or after.status in ('fuel', 'input'):
        return Comparison('inconclusive', before, after)
    def observation(run):
        values = tuple(run.store[x] for x in outputs) if run.status == 'done' else ()
        return run.status, run.inputs, values
    return Comparison('match' if observation(before) == observation(after) else 'mismatch', before, after)


@dataclass(frozen=True)
class StageComparison:
    boundaries: tuple

    @property
    def first_mismatch(self):
        """First observed mismatch; an earlier inconclusive boundary stays unknown."""
        return next((name for name, result in self.boundaries if result.status == 'mismatch'), None)


def compare_stages(source, simplified, optimized, outputs, initial, inputs=(), max_steps=1000):
    """Retain observations at both pass boundaries under one finite-run contract."""
    outputs, inputs = tuple(outputs), tuple(inputs)
    return StageComparison(tuple(
        (name, compare(before, after, outputs, initial, inputs, max_steps))
        for name, before, after in [('simplification', source, simplified),
                                    ('dead-assignment elimination', simplified, optimized)]))


def example():
    return [('input', 'x'), ('assign', 'scale', 3),
            ('assign', 'waste', ('*', 'x', 'x')),
            ('assign', 'y', ('+', ('*', 'scale', 'x'), 0)),
            ('if', ('==', 'scale', 3), [('assign', 'out', ('+', 'y', 1))],
             [('assign', 'out', ('-', 'y', 1))]),
            ('assert', ('==', 'out', ('+', ('*', 3, 'x'), 1)))]


if __name__ == '__main__':
    program = example()
    optimized = optimize(program, {'out'})
    print('source:', program)
    print('optimized:', optimized)
    for x in (-2, 0, 5):
        comparison = compare(program, optimized, {'out'},
                             {'x': 0, 'scale': 0, 'waste': 0, 'y': 0, 'out': 0}, [x])
        print('input', x, comparison.status, 'out', comparison.target.store['out'],
              'commands', len(comparison.source.events), '->', len(comparison.target.events))
