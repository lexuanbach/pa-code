"""An educational CFG interval analyzer for structured Pebble ASTs.

Core semantics: mathematical integers, pure expressions, arbitrary integer
input, blocking assume, observable assertion failure. Widening is applied
at every structured loop header. Narrowing starts only from a checked
post-fixpoint. Unsupported syntax raises an error.
"""
from collections import deque
from dataclasses import dataclass, field
from math import inf
from examples.intervals import Interval, BOTTOM, TOP, interval, evaluate


def join_env(left, right):
    if left is None:
        return None if right is None else dict(right)
    if right is None:
        return dict(left)
    return {x: left[x].join(right[x]) for x in left}


def leq_env(left, right):
    return left is None or (right is not None and
                           all(left[x].leq(right[x]) for x in left))


def _normalize(store):
    return None if any(v.bottom for v in store.values()) else store


def filter_env(condition, store, truth=True):
    if store is None:
        return None
    if type(condition) is bool:
        return dict(store) if condition == truth else None
    op = condition[0]
    if op == 'not':
        return filter_env(condition[1], store, not truth)
    if op in ('and', 'or'):
        left, right = condition[1:]
        conjunctive = (op == 'and' and truth) or (op == 'or' and not truth)
        if conjunctive:
            return filter_env(right, filter_env(left, store, truth), truth)
        return join_env(filter_env(left, store, truth), filter_env(right, store, truth))
    if op not in ('==', '<', '<='):
        raise ValueError(f'unsupported condition {condition!r}')
    left, right = condition[1:]
    # Same pure expression has the same value in the same store.
    if left == right:
        actual = op != '<'
        return dict(store) if actual == truth else None
    if not truth:
        if op == '<':
            return filter_env(('<=', right, left), store, True)
        if op == '<=':
            return filter_env(('<', right, left), store, True)
    a, b = evaluate(left, store), evaluate(right, store)
    if op == '==':
        possible = not a.meet(b).bottom
        definite = a.lo == a.hi == b.lo == b.hi
    elif op == '<':
        possible, definite = a.lo < b.hi, a.hi < b.lo
    else:
        possible, definite = a.lo <= b.hi, a.hi <= b.lo
    if (truth and not possible) or (not truth and definite):
        return None
    result = dict(store)
    simple_left = isinstance(left, str)
    simple_right = isinstance(right, str)
    if op == '==' and not truth:
        if simple_left and b.lo == b.hi:
            result[left] = a.without(b.lo)
        if simple_right and a.lo == a.hi:
            result[right] = b.without(a.lo)
    elif op == '==':
        overlap = a.meet(b)
        if simple_left:
            result[left] = overlap
        if simple_right:
            result[right] = overlap
    else:
        delta = 1 if op == '<' else 0
        if simple_left:
            result[left] = a.meet(interval(-inf, b.hi - delta))
        if simple_right:
            result[right] = b.meet(interval(a.lo + delta, inf))
    return _normalize(result)


def validate_arithmetic(expr):
    if type(expr) is int or (isinstance(expr, str) and expr):
        return
    if isinstance(expr, tuple) and len(expr) == 3 and expr[0] in ('+', '-', '*'):
        validate_arithmetic(expr[1])
        validate_arithmetic(expr[2])
        return
    raise ValueError(f'unsupported arithmetic expression {expr!r}')


def validate_boolean(expr):
    if type(expr) is bool:
        return
    if not isinstance(expr, tuple) or not expr:
        raise ValueError(f'invalid condition {expr!r}')
    if expr[0] == 'not' and len(expr) == 2:
        validate_boolean(expr[1])
        return
    if expr[0] in ('and', 'or') and len(expr) == 3:
        validate_boolean(expr[1])
        validate_boolean(expr[2])
        return
    if expr[0] in ('==', '<', '<=') and len(expr) == 3:
        validate_arithmetic(expr[1])
        validate_arithmetic(expr[2])
        return
    raise ValueError(f'unsupported condition {expr!r}')


def variables(expr):
    if isinstance(expr, str):
        return {expr}
    if isinstance(expr, tuple):
        return set().union(*(variables(e) for e in expr[1:]))
    return set()


@dataclass(frozen=True)
class Node:
    kind: str
    args: tuple
    edges: tuple


@dataclass(frozen=True)
class Graph:
    nodes: dict
    entry: int
    headers: frozenset
    variables: frozenset
    sources: dict = field(default_factory=dict)


def compile_program(program, locations=None):
    nodes = {0: Node('exit', (), ())}
    headers, names, sources = set(), set(), {}
    locations = locations or {}

    def new(kind, args, edges, path):
        number = len(nodes)
        nodes[number] = Node(kind, args, tuple(edges))
        if path in locations:
            sources[number] = locations[path]
        return number

    def sequence(commands, continuation, prefix=()):
        for index in reversed(range(len(commands))):
            command = commands[index]
            path = prefix + (index,)
            if not isinstance(command, tuple) or not command:
                raise ValueError('invalid command node')
            op = command[0]
            if op == 'skip' and len(command) == 1:
                continuation = new('skip', (), [(continuation, None)], path)
            elif op == 'assign' and len(command) == 3:
                name, expr = command[1:]
                if not isinstance(name, str) or not name:
                    raise ValueError('invalid assignment target')
                validate_arithmetic(expr)
                names.add(name)
                names.update(variables(expr))
                continuation = new('assign', (name, expr), [(continuation, None)], path)
            elif op == 'input' and len(command) == 2:
                if not isinstance(command[1], str) or not command[1]:
                    raise ValueError('invalid input target')
                names.add(command[1])
                continuation = new('input', (command[1],), [(continuation, None)], path)
            elif op in ('assume', 'assert') and len(command) == 2:
                condition = command[1]
                validate_boolean(condition)
                names.update(variables(condition))
                edges = [(continuation, True)]
                if op == 'assert':
                    error = new('error', (condition,), [], path)
                    edges.append((error, False))
                continuation = new('branch', (condition,), edges, path)
            elif op == 'if' and len(command) == 4:
                condition, yes, no = command[1:]
                validate_boolean(condition)
                names.update(variables(condition))
                yes_entry = sequence(yes, continuation, path + ('then',))
                no_entry = sequence(no, continuation, path + ('else',))
                continuation = new('branch', (condition,),
                                   [(yes_entry, True), (no_entry, False)], path)
            elif op == 'while' and len(command) == 3:
                condition, body = command[1:]
                validate_boolean(condition)
                names.update(variables(condition))
                header = new('branch', (condition,), [], path)
                body_entry = sequence(body, header, path + ('body',))
                nodes[header] = Node('branch', (condition,),
                                     ((body_entry, True), (continuation, False)))
                headers.add(header)
                continuation = header
            else:
                raise ValueError(f'unsupported command {command!r}')
        return continuation

    entry = sequence(program, 0)
    return Graph(nodes, entry, frozenset(headers), frozenset(names), sources)


def outgoing(node, state):
    if state is None:
        return []
    if node.kind in ('error', 'exit'):
        return []
    if node.kind == 'branch':
        return [(target, filter_env(node.args[0], state, truth))
                for target, truth in node.edges]
    result = dict(state)
    if node.kind == 'assign':
        name, expr = node.args
        result[name] = evaluate(expr, state)
    elif node.kind == 'input':
        result[node.args[0]] = TOP
    elif node.kind != 'skip':
        raise ValueError(f'unsupported node kind {node.kind}')
    return [(target, result) for target, _ in node.edges]


def audit(graph, states, entry_state):
    return leq_env(entry_state, states[graph.entry]) and all(
        leq_env(value, states[target])
        for n, node in graph.nodes.items()
        for target, value in outgoing(node, states[n]))


@dataclass(frozen=True)
class Analysis:
    status: str
    graph: Graph
    states: dict
    updates: int
    warnings: tuple


def analyze(program, initial=None, delay=2, thresholds=(),
            narrowing_rounds=2, update_limit=10000, locations=None):
    if min(delay, narrowing_rounds, update_limit) < 0:
        raise ValueError('iteration limits must be nonnegative')
    graph = compile_program(program, locations)
    entry_state = {x: TOP for x in graph.variables}
    if initial:
        if not set(initial) <= graph.variables:
            raise ValueError('initial state contains an unknown variable')
        entry_state.update(initial)
    entry_state = _normalize(entry_state)
    states = {n: None for n in graph.nodes}
    states[graph.entry] = entry_state
    work, queued = deque([graph.entry]), {graph.entry}
    changes = {n: 0 for n in graph.nodes}
    updates = 0
    while work:
        source = work.popleft()
        queued.remove(source)
        for target, value in outgoing(graph.nodes[source], states[source]):
            old = states[target]
            candidate = join_env(old, value)
            if target in graph.headers and old is not None and candidate is not None:
                if changes[target] >= delay:
                    candidate = {x: old[x].widen(candidate[x], thresholds) for x in old}
            if candidate != old:
                if updates >= update_limit:
                    return Analysis('budget', graph, states, updates, ())
                states[target] = candidate
                changes[target] += 1
                updates += 1
                if target not in queued:
                    queued.add(target)
                    work.append(target)
    if not audit(graph, states, entry_state):
        return Analysis('invalid', graph, states, updates, ())
    # Each synchronous narrowing step lies between F(X) and X. Monotonicity
    # therefore preserves inductiveness; finite rounds are a precision budget.
    for _ in range(narrowing_rounds):
        incoming = {n: None for n in graph.nodes}
        incoming[graph.entry] = entry_state
        for n, node in graph.nodes.items():
            for target, value in outgoing(node, states[n]):
                incoming[target] = join_env(incoming[target], value)
        refined = {}
        for n, old in states.items():
            candidate = incoming[n]
            if not leq_env(candidate, old):
                return Analysis('invalid', graph, states, updates, ())
            if n in graph.headers and old is not None and candidate is not None:
                refined[n] = {x: old[x].narrow(candidate[x]) for x in old}
            else:
                refined[n] = candidate
        states = refined
    status = 'converged' if audit(graph, states, entry_state) else 'invalid'
    warnings = tuple(n for n, node in graph.nodes.items()
                     if node.kind == 'error' and states[n] is not None)
    return Analysis(status, graph, states, updates, warnings)


if __name__ == '__main__':
    program = [('assign', 'i', 0),
               ('while', ('<', 'i', 1000000), [('assign', 'i', ('+', 'i', 1))]),
               ('assert', ('==', 'i', 1000000))]
    for rounds in (0, 2, 8):
        result = analyze(program, narrowing_rounds=rounds)
        print('narrowing rounds:', rounds, 'status:', result.status,
              'updates:', result.updates, 'warnings:', len(result.warnings))
        for header in sorted(result.graph.headers):
            print('header:', {x: str(v) for x, v in result.states[header].items()})
