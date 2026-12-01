"""Concrete CFG tracing for integer Pebble; observation is not a safety proof.

Uses only the standard library. Branch coverage counts syntactic if/while
outcomes, excluding assertion and assumption checks. Filled inputs are explicit.
"""
from dataclasses import dataclass
from examples.interval_analyzer import compile_program
from examples.pebble import arithmetic, boolean


def branch_kind(graph, node):
    if node.kind != 'branch':
        return node.kind
    if len(node.edges) == 1:
        return 'assume'
    if any(graph.nodes[target].kind == 'error' for target, _ in node.edges):
        return 'assert'
    return 'control'


def branch_universe(program):
    graph = compile_program(program)
    return frozenset((number, truth) for number, node in graph.nodes.items()
                     if branch_kind(graph, node) == 'control' for truth in (False, True))


@dataclass(frozen=True)
class Event:
    node: int
    kind: str
    before: dict
    after: dict
    truth: object = None
    value: object = None


@dataclass(frozen=True)
class Run:
    status: str
    store: dict
    inputs: tuple
    filled: int
    events: tuple
    covered: frozenset
    visited: frozenset


def trace(program, initial, inputs=(), max_steps=1000, fill=None):
    graph = compile_program(program)
    if type(max_steps) is not int or max_steps < 0:
        raise ValueError('max_steps must be a nonnegative integer')
    if fill is not None and type(fill) is not int:
        raise ValueError('fill must be an integer or None')
    store = dict(initial)
    if not graph.variables <= store.keys() or any(type(v) is not int for v in store.values()):
        raise ValueError('initial store must supply integers for all program variables')
    tape = tuple(inputs)
    if any(type(v) is not int for v in tape):
        raise ValueError('inputs must be integers')
    current, supplied, filled = graph.entry, 0, 0
    used, events, covered, visited = [], [], set(), set()

    def result(status):
        return Run(status, dict(store), tuple(used), filled, tuple(events),
                   frozenset(covered), frozenset(visited))

    while True:
        node = graph.nodes[current]
        visited.add(current)
        if node.kind in ('exit', 'error'):
            return result('done' if node.kind == 'exit' else 'error')
        if len(events) >= max_steps:
            return result('fuel')
        before = dict(store)
        kind = branch_kind(graph, node)
        truth = value = None
        if kind in ('control', 'assume', 'assert'):
            truth = boolean(node.args[0], store)
            if kind == 'control':
                covered.add((current, truth))
            targets = [target for target, choice in node.edges if choice == truth]
            events.append(Event(current, kind, before, dict(store), truth))
            if not targets:
                return result('blocked')
            current, = targets
            continue
        if kind == 'assign':
            name, expr = node.args
            store[name] = arithmetic(expr, store)
        elif kind == 'input':
            if supplied < len(tape):
                value = tape[supplied]
                supplied += 1
            elif fill is None:
                return result('input')
            else:
                value = fill
                filled += 1
            used.append(value)
            store[node.args[0]] = value
        elif kind != 'skip':
            raise ValueError(f'unsupported node {node.kind}')
        events.append(Event(current, kind, before, dict(store), value=value))
        current, = (target for target, _ in node.edges)


def check_resource_events(events, final=True):
    """One-resource event model: open; any number of uses; close, repeat.

    Returns (valid | pending | violation, first_bad_index_or_None).
    The caller supplies events; this does not instrument pointer programs.
    """
    events = tuple(events)
    opened = False
    for index, event in enumerate(events):
        if event not in ('open', 'use', 'close'):
            raise ValueError('unknown resource event')
        if event == 'open':
            if opened:
                return 'violation', index
            opened = True
        elif not opened:
            return 'violation', index
        elif event == 'close':
            opened = False
    if opened:
        return ('violation', len(events)) if final else ('pending', None)
    return ('valid' if final else 'pending'), None


def coverage_example():
    return [('input', 'x'), ('assign', 'y', 0),
            ('if', ('<', 'x', 0), [('assign', 'y', 1)], []),
            ('if', ('<=', 'x', 0), [('assign', 'y', ('+', 'y', 1))], []),
            ('assert', ('not', ('==', 'x', 0)))]


if __name__ == '__main__':
    program = coverage_example()
    runs = [trace(program, {'x': 0, 'y': 0}, (x,)) for x in (-1, 1)]
    covered = set().union(*(r.covered for r in runs))
    print('control outcomes:', len(covered), '/', len(branch_universe(program)))
    print('seed statuses:', [r.status for r in runs])
    print('unseen zero:', trace(program, {'x': 0, 'y': 0}, (0,)).status)
