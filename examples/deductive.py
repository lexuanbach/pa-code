"""Safety-aware partial-correctness VCs for annotated integer Pebble.

Every loop needs an invariant keyed by its syntax path, e.g. (1,) or
(1, 'body', 0). All auxiliary loop obligations are checked universally,
even in unreachable branches. This is sufficient but can be conservative.
No termination, procedure, heap, or invariant-inference implementation.
"""
from dataclasses import dataclass
import z3
from examples.interval_analyzer import compile_program, validate_boolean, variables
from examples.symbolic import term, formula, query


@dataclass(frozen=True)
class Obligation:
    label: str
    condition: object


@dataclass(frozen=True)
class Conditions:
    store: dict
    required: object
    obligations: tuple


@dataclass(frozen=True)
class Checked:
    label: str
    status: str
    valuation: dict
    reason: str = ''


@dataclass(frozen=True)
class Report:
    checks: tuple

    @property
    def proved(self):
        return bool(self.checks) and all(c.status == 'valid' for c in self.checks)


def loop_paths(program, prefix=()):
    found = set()
    for index, command in enumerate(program):
        path = prefix + (index,)
        if command[0] == 'while':
            found.add(path)
            found.update(loop_paths(command[2], path + ('body',)))
        elif command[0] == 'if':
            found.update(loop_paths(command[2], path + ('then',)))
            found.update(loop_paths(command[3], path + ('else',)))
    return found


def generate(program, pre=True, post=True, invariants=None):
    graph = compile_program(program)  # Validate every command before translation.
    invariants = dict(invariants or {})
    expected = loop_paths(program)
    if set(invariants) != expected:
        raise ValueError(f'invariant paths must exactly match {expected!r}')
    names = set(graph.variables)
    for predicate in [pre, post, *invariants.values()]:
        validate_boolean(predicate)
        names.update(variables(predicate))
    store = {name: z3.FreshInt(prefix='vc_' + name) for name in sorted(names)}
    obligations = []

    def sequence(commands, after, prefix=()):
        result = after
        for index in reversed(range(len(commands))):
            command = commands[index]
            op, path = command[0], prefix + (index,)
            if op == 'skip':
                pass
            elif op == 'assign':
                result = z3.substitute(result, (store[command[1]], term(command[2], store)))
            elif op == 'input':
                fresh = z3.FreshInt(prefix='input')
                result = z3.ForAll([fresh], z3.substitute(result, (store[command[1]], fresh)))
            elif op in ('assert', 'assume'):
                condition = formula(command[1], store)
                result = (z3.And(condition, result) if op == 'assert' else
                          z3.Implies(condition, result))
            elif op == 'if':
                condition = formula(command[1], store)
                yes = sequence(command[2], result, path + ('then',))
                no = sequence(command[3], result, path + ('else',))
                result = z3.And(z3.Implies(condition, yes),
                                z3.Implies(z3.Not(condition), no))
            elif op == 'while':
                invariant = formula(invariants[path], store)
                guard = formula(command[1], store)
                body_pre = sequence(command[2], invariant, path + ('body',))
                obligations.append(Obligation(f'{path}: preserve',
                    z3.Implies(z3.And(invariant, guard), body_pre)))
                obligations.append(Obligation(f'{path}: exit',
                    z3.Implies(z3.And(invariant, z3.Not(guard)), result)))
                result = invariant
            else:
                raise ValueError(f'unsupported command {command!r}')
        return z3.simplify(result)

    required = sequence(program, formula(post, store))
    obligations.insert(0, Obligation('entry', z3.Implies(formula(pre, store), required)))
    return Conditions(store, required, tuple(obligations))


def check(conditions, timeout_ms=2000, query_fn=None):
    if type(timeout_ms) is not int or timeout_ms < 0:
        raise ValueError('timeout must be a nonnegative integer')
    ask = query_fn or (lambda condition: query(condition, timeout_ms))
    checked = []
    for obligation in conditions.obligations:
        answer = ask(z3.Not(obligation.condition))
        if answer.status == 'unsat':
            checked.append(Checked(obligation.label, 'valid', {}))
        elif answer.status == 'sat' and answer.model is not None:
            valuation = {name: answer.model.eval(value, model_completion=True).as_long()
                         for name, value in conditions.store.items()}
            checked.append(Checked(obligation.label, 'invalid', valuation))
        elif answer.status == 'unknown':
            checked.append(Checked(obligation.label, 'unknown', {}, answer.reason))
        else:
            raise ValueError('invalid query result')
    return Report(tuple(checked))


def counter_example(increment=1):
    program = [('assign', 'i', 0),
               ('while', ('<', 'i', 'n'), [('assign', 'i', ('+', 'i', increment))]),
               ('assert', ('==', 'i', 'n'))]
    invariant = ('and', ('<=', 0, 'i'), ('<=', 'i', 'n'))
    return program, ('<=', 0, 'n'), {(1,): invariant}


def triangular_example():
    program = [('assign', 'i', 0), ('assign', 's', 0),
               ('while', ('<', 'i', 'n'), [('assign', 's', ('+', 's', 'i')),
                                           ('assign', 'i', ('+', 'i', 1))])]
    invariant = ('and', ('and', ('<=', 0, 'i'), ('<=', 'i', 'n')),
                 ('==', ('*', 2, 's'), ('*', 'i', ('-', 'i', 1))))
    post = ('==', ('*', 2, 's'), ('*', 'n', ('-', 'n', 1)))
    return program, ('<=', 0, 'n'), post, {(2,): invariant}


if __name__ == '__main__':
    for increment in (1, 2):
        program, pre, invariants = counter_example(increment)
        result = check(generate(program, pre, invariants=invariants))
        print('counter increment', increment, 'proved', result.proved)
        for c in result.checks:
            print(' ', c.label, c.status, c.valuation)
    program, pre, post, invariants = triangular_example()
    result = check(generate(program, pre, post, invariants))
    print('triangular sum proved', result.proved)
