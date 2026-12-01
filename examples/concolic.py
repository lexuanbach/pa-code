"""A small concrete-guided branch-flip laboratory using Z3.

Fixed concrete entry store; only input events are symbolic. Newly reached
reads use explicit zero fill. Queue exhaustion is not a safety certificate.
"""
from collections import deque
from dataclasses import dataclass
import z3
from examples.dynamic import trace
from examples.interval_analyzer import compile_program
from examples.pebble import execute
from examples.symbolic import term, formula, query


@dataclass(frozen=True)
class Decision:
    node: int
    truth: bool
    predicate: object
    kind: str


@dataclass(frozen=True)
class Shadow:
    decisions: tuple
    input_symbols: tuple


def shadow(program, initial, run):
    graph = compile_program(program)
    store = {name: z3.IntVal(value) for name, value in initial.items()}
    decisions, symbols, bindings = [], [], []
    for event in run.events:
        node = graph.nodes[event.node]
        if event.kind == 'input':
            fresh = z3.FreshInt(prefix='read')
            store[node.args[0]] = fresh
            symbols.append(fresh)
            bindings.append((fresh, z3.IntVal(event.value)))
        elif event.kind == 'assign':
            name, expr = node.args
            store[name] = term(expr, store)
        elif event.kind in ('control', 'assume', 'assert'):
            guard = formula(node.args[0], store)
            actual = z3.simplify(z3.substitute(guard, *bindings))
            if not (z3.is_true(actual) if event.truth else z3.is_false(actual)):
                raise ValueError('concrete/symbolic decision mismatch')
            decisions.append(Decision(event.node, event.truth, guard, event.kind))
        for name, value in event.after.items():
            represented = z3.simplify(z3.substitute(store[name], *bindings))
            if not z3.is_int_value(represented) or represented.as_long() != value:
                raise ValueError('concrete/symbolic store mismatch')
    return Shadow(tuple(decisions), tuple(symbols))


def flip_condition(decisions, index):
    if type(index) is not int or not 0 <= index < len(decisions):
        raise ValueError('invalid decision index')
    prefix = [d.predicate if d.truth else z3.Not(d.predicate)
              for d in decisions[:index]]
    target = decisions[index]
    return z3.And(*prefix, z3.Not(target.predicate) if target.truth else target.predicate)


def decision_signature(run):
    return tuple((e.node, e.truth) for e in run.events
                 if e.kind in ('control', 'assume', 'assert'))


@dataclass(frozen=True)
class Attempt:
    target: tuple
    status: str
    inputs: tuple = ()
    reason: str = ''


@dataclass(frozen=True)
class Campaign:
    status: str
    runs: tuple
    attempts: tuple
    pending: int
    replayed_failures: tuple
    unresolved: tuple


def explore(program, initial, seed=(), max_runs=20, max_steps=100,
            timeout_ms=2000, query_fn=None):
    if any(type(v) is not int or v < 0 for v in (max_runs, max_steps, timeout_ms)):
        raise ValueError('budgets must be nonnegative integers')
    # Validate even if the run budget is zero.
    trace(program, initial, seed, max_steps=0, fill=0)
    ask = query_fn or (lambda condition: query(condition, timeout_ms))
    queue = deque([(tuple(seed), None)])
    scheduled = {tuple(seed)}
    attempted = set()
    runs, attempts, failures, unresolved = [], [], [], []
    while queue and len(runs) < max_runs:
        inputs, target = queue.popleft()
        run = trace(program, initial, inputs, max_steps=max_steps, fill=0)
        runs.append(run)
        signature = decision_signature(run)
        if target is not None and signature[:len(target)] != target:
            unresolved.append(('target mismatch', target, run.inputs))
        if run.status == 'fuel':
            unresolved.append(('step budget', signature, run.inputs))
        else:
            replay = execute(program, initial, run.inputs, fuel=max(10, 4 * max_steps + 10))
            if replay.status != run.status or replay.store != run.store:
                unresolved.append(('interpreter mismatch', signature, run.inputs))
            elif run.status == 'error':
                failures.append(run.inputs)
        symbolic = shadow(program, initial, run)
        for index, d in enumerate(symbolic.decisions):
            wanted = signature[:index] + ((d.node, not d.truth),)
            if wanted in attempted:
                continue
            attempted.add(wanted)
            answer = ask(flip_condition(symbolic.decisions, index))
            if answer.status == 'unsat':
                attempts.append(Attempt(wanted, 'unsat'))
            elif answer.status == 'unknown':
                attempts.append(Attempt(wanted, 'unknown', reason=answer.reason))
                unresolved.append(('solver unknown', wanted, answer.reason))
            elif answer.status == 'sat' and answer.model is not None:
                candidate = tuple(answer.model.eval(s, model_completion=True).as_long()
                                  for s in symbolic.input_symbols)
                attempts.append(Attempt(wanted, 'sat', candidate))
                if candidate not in scheduled:
                    scheduled.add(candidate)
                    queue.append((candidate, wanted))
            else:
                raise ValueError('invalid query adapter response')
    status = 'budget' if queue else 'unresolved' if unresolved else 'exhausted'
    return Campaign(status, tuple(runs), tuple(attempts), len(queue),
                    tuple(failures), tuple(unresolved))


def gate_example():
    return [('input', 'x'), ('input', 'y'),
            ('if', ('==', 'x', 4),
             [('if', ('==', ('+', 'x', 'y'), 11), [('assert', False)], [])], [])]


if __name__ == '__main__':
    from examples.dynamic import coverage_example, branch_universe
    for title, program, initial, seed in [
        ('gate', gate_example(), {'x': 0, 'y': 0}, (0, 0)),
        ('coverage', coverage_example(), {'x': 0, 'y': 0}, (-1,))]:
        campaign = explore(program, initial, seed)
        covered = set().union(*(r.covered for r in campaign.runs))
        print(title, campaign.status, 'runs', len(campaign.runs),
              'control outcomes', len(covered), '/', len(branch_universe(program)),
              'replayed failures', campaign.replayed_failures)
