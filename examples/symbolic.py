"""Exact per-path symbolic execution for core integer Pebble, with explicit limits.

Requires z3-solver; see requirements-examples.txt. Uses the same validated CFG
as the interval analyzer. Completeness and replayed failures are separate.
Unknown solver results and budget frontiers are never interpreted as infeasible.
"""
from collections import deque
from dataclasses import dataclass
import z3
from examples.interval_analyzer import compile_program
from examples.pebble import execute
from examples.dynamic import trace


def term(expr, store):
    if type(expr) is int:
        return z3.IntVal(expr)
    if isinstance(expr, str):
        return store[expr]
    op, left, right = expr
    a, b = term(left, store), term(right, store)
    if op == '+':
        return a + b
    if op == '-':
        return a - b
    if op == '*':
        return a * b
    raise ValueError(f'unsupported arithmetic {expr!r}')


def formula(expr, store):
    if type(expr) is bool:
        return z3.BoolVal(expr)
    op = expr[0]
    if op == 'not':
        return z3.Not(formula(expr[1], store))
    if op in ('and', 'or'):
        a, b = formula(expr[1], store), formula(expr[2], store)
        return z3.And(a, b) if op == 'and' else z3.Or(a, b)
    a, b = term(expr[1], store), term(expr[2], store)
    if op == '==':
        return a == b
    if op == '<':
        return a < b
    if op == '<=':
        return a <= b
    raise ValueError(f'unsupported condition {expr!r}')


@dataclass(frozen=True)
class Query:
    status: str
    model: object = None
    reason: str = ''


def query(condition, timeout_ms=2000):
    solver = z3.Solver()
    solver.set(timeout=timeout_ms)
    solver.add(condition)
    status = solver.check()
    if status == z3.sat:
        return Query('sat', solver.model())
    if status == z3.unsat:
        return Query('unsat')
    return Query('unknown', reason=solver.reason_unknown())


@dataclass(frozen=True)
class State:
    node: int
    store: dict
    condition: object
    inputs: tuple
    trace: tuple
    steps: int


@dataclass(frozen=True)
class Witness:
    error_node: int
    initial: dict
    inputs: tuple
    trace: tuple
    replay_status: str


@dataclass(frozen=True)
class Unresolved:
    node: int
    reason: str
    steps: int


@dataclass(frozen=True)
class Report:
    complete: bool
    failures: tuple
    unresolved: tuple
    processed: int
    normal_paths: int
    infeasible: int

    @property
    def safe(self):
        return self.complete and not self.failures


def explore(program, initial=None, max_steps=80, max_states=10000,
            timeout_ms=2000, query_fn=None):
    if any(type(v) is not int or v < 0 for v in (max_steps, max_states, timeout_ms)):
        raise ValueError('budgets must be nonnegative integers')
    graph = compile_program(program)  # Validate the whole syntax, even dead code.
    initial = dict(initial or {})
    if not initial.keys() <= graph.variables or any(type(v) is not int for v in initial.values()):
        raise ValueError('initial values must be integers for declared graph variables')
    initial_terms = {name: z3.IntVal(initial[name]) if name in initial else
                     z3.FreshInt(prefix=f'entry_{name}') for name in sorted(graph.variables)}
    ask = query_fn or (lambda condition: query(condition, timeout_ms))
    pending = deque([State(graph.entry, dict(initial_terms), z3.BoolVal(True), (), (), 0)])
    failures, unresolved = [], []
    processed = normal = infeasible = 0
    while pending:
        if processed >= max_states:
            unresolved.extend(Unresolved(s.node, 'state budget', s.steps) for s in pending)
            break
        state = pending.popleft()
        processed += 1
        answer = ask(state.condition)
        if answer.status == 'unsat':
            infeasible += 1
            continue
        if answer.status == 'unknown':
            unresolved.append(Unresolved(state.node, 'solver unknown: ' + answer.reason, state.steps))
            continue
        if answer.status != 'sat' or answer.model is None:
            raise ValueError('query adapter must return sat/model, unsat, or unknown')
        node = graph.nodes[state.node]
        if node.kind == 'error':
            concrete_initial = {name: answer.model.eval(value, model_completion=True).as_long()
                                for name, value in initial_terms.items()}
            concrete_inputs = tuple(answer.model.eval(value, model_completion=True).as_long()
                                    for value in state.inputs)
            replay = execute(program, concrete_initial, concrete_inputs,
                             fuel=max(100, 4 * (state.steps + 1)))
            traced = trace(program, concrete_initial, concrete_inputs,
                           max_steps=state.steps + 1)
            decisions = tuple((event.node, event.truth) for event in traced.events)
            reached_error = (traced.status == 'error' and state.node in traced.visited)
            witness = Witness(state.node, concrete_initial, concrete_inputs,
                              state.trace, replay.status)
            if (replay.status == 'error' and reached_error and decisions == state.trace
                    and traced.inputs == concrete_inputs):
                failures.append(witness)
            else:
                unresolved.append(Unresolved(state.node,
                                             'replay mismatch: status, assertion, trace, or inputs',
                                             state.steps))
            continue
        if node.kind == 'exit':
            normal += 1
            continue
        if state.steps >= max_steps:
            unresolved.append(Unresolved(state.node, 'step budget', state.steps))
            continue
        store, inputs = state.store, state.inputs
        if node.kind == 'branch':
            guard = formula(node.args[0], store)
            for target, truth in node.edges:
                condition = z3.And(state.condition, guard if truth else z3.Not(guard))
                pending.append(State(target, store, condition, inputs,
                                     state.trace + ((state.node, truth),), state.steps + 1))
            continue
        if node.kind == 'assign':
            name, expression = node.args
            store = {**store, name: z3.simplify(term(expression, store))}
        elif node.kind == 'input':
            name, = node.args
            fresh = z3.FreshInt(prefix='input')
            store, inputs = {**store, name: fresh}, inputs + (fresh,)
        elif node.kind != 'skip':
            raise ValueError(f'unsupported CFG node {node.kind}')
        target, = (edge[0] for edge in node.edges)
        pending.append(State(target, store, state.condition, inputs,
                             state.trace + ((state.node, None),), state.steps + 1))
    return Report(not unresolved, tuple(failures), tuple(unresolved),
                  processed, normal, infeasible)


def branch_example(nonnegative=False):
    program = [('input', 'x')]
    if nonnegative:
        program.append(('assume', ('<=', 0, 'x')))
    return program + [('assign', 'y', ('+', 'x', 2)),
                      ('if', ('<', 'y', 5), [('assign', 'z', ('*', 2, 'y'))],
                       [('assign', 'z', ('-', 'y', 1))]),
                      ('assert', ('<=', 0, 'z'))]


def counter_example(bound=None, increment=1):
    condition = ('<=', 0, 'n')
    if bound is not None:
        condition = ('and', condition, ('<=', 'n', bound))
    return [('input', 'n'), ('assume', condition), ('assign', 'i', 0),
            ('while', ('<', 'i', 'n'), [('assign', 'i', ('+', 'i', increment))]),
            ('assert', ('==', 'i', 'n'))]


if __name__ == '__main__':
    for title, program in [('branch', branch_example()),
                           ('nonnegative branch', branch_example(True)),
                           ('unbounded counter', counter_example()),
                           ('bounded counter', counter_example(3)),
                           ('step-two counter', counter_example(3, 2))]:
        result = explore(program, max_steps=20)
        print(title, 'complete:', result.complete, 'safe:', result.safe,
              'replayed failures:', len(result.failures), 'unresolved:', len(result.unresolved))
        for witness in result.failures[:2]:
            print('  inputs:', witness.inputs, 'replay:', witness.replay_status)
