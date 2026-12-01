"""Finite simple types, monomorphic inference, and a separate effect-set lab.

Expression AST: int/bool literals, strings for variables, and tagged tuples
('add',a,b), ('if',c,a,b), ('lam',name,body), ('app',fn,arg), ('pair',a,b),
('let',name,value,body). Let is deliberately monomorphic. No references,
recursive terms, subtyping, or polymorphic schemes are implemented.
"""
from dataclasses import dataclass
from collections import deque


class TypeFailure(ValueError):
    def __init__(self, message, origin=None):
        super().__init__(message)
        self.origin = origin


@dataclass(frozen=True)
class Origin:
    """Tuple indices from the root expression, independent of source spans."""
    path: tuple
    description: str

    def __str__(self):
        location = 'root' + ''.join(f'[{i}]' for i in self.path)
        return f'{location}: {self.description}'


@dataclass(frozen=True)
class Variable:
    number: int


@dataclass(frozen=True)
class Constructor:
    name: str
    arguments: tuple = ()


INT = Constructor('Int')
BOOL = Constructor('Bool')


def arrow(left, right):
    return Constructor('Arrow', (left, right))


def pair(left, right):
    return Constructor('Pair', (left, right))


def validate_type(ty):
    if isinstance(ty, Variable) and type(ty.number) is int and ty.number >= 0:
        return
    if isinstance(ty, Constructor):
        arity = {'Int': 0, 'Bool': 0, 'Arrow': 2, 'Pair': 2}.get(ty.name)
        if arity is not None and len(ty.arguments) == arity:
            for child in ty.arguments:
                validate_type(child)
            return
    raise TypeFailure(f'unsupported type {ty!r}')


def variables(ty):
    if isinstance(ty, Variable):
        return {ty}
    return set().union(*(variables(t) for t in ty.arguments))


def substitute(ty, bindings):
    if isinstance(ty, Variable):
        return substitute(bindings[ty], bindings) if ty in bindings else ty
    return Constructor(ty.name, tuple(substitute(t, bindings) for t in ty.arguments))


def show(ty):
    if isinstance(ty, Variable):
        return f't{ty.number}'
    if not ty.arguments:
        return ty.name
    left, right = map(show, ty.arguments)
    return f'({left} {"->" if ty.name == "Arrow" else "*"} {right})'


def unify(constraints):
    pending = deque(constraints)
    for left, right, _ in pending:
        validate_type(left)
        validate_type(right)
    bindings = {}
    while pending:
        # Generated child equations precede their parent. Finish each equation
        # before consuming the next one so diagnostics retain that ordering.
        left, right, origin = pending.popleft()
        left, right = substitute(left, bindings), substitute(right, bindings)
        if left == right:
            continue
        if isinstance(right, Variable) and not isinstance(left, Variable):
            left, right = right, left
        if isinstance(left, Variable):
            if left in variables(right):
                raise TypeFailure(f'{origin}: occurs check {show(left)} in {show(right)}', origin)
            bindings[left] = right
        elif isinstance(right, Constructor) and left.name == right.name:
            pending.extendleft(reversed([(a, b, origin)
                                         for a, b in zip(left.arguments, right.arguments)]))
        else:
            raise TypeFailure(f'{origin}: cannot unify {show(left)} with {show(right)}', origin)
    return {variable: substitute(ty, bindings) for variable, ty in bindings.items()}


@dataclass(frozen=True)
class Inference:
    type: object
    constraints: tuple
    substitution: dict


def infer(expression, environment=None):
    environment = dict(environment or {})
    for ty in environment.values():
        validate_type(ty)
    used = set().union(*(variables(t) for t in environment.values()))
    counter = max((v.number for v in used), default=-1) + 1
    constraints = []

    def fresh():
        nonlocal counter
        result = Variable(counter)
        counter += 1
        return result

    def check_name(name):
        if not isinstance(name, str) or not name:
            raise TypeFailure('invalid binding name')

    def generate(expr, env, path=()):
        if type(expr) is bool:
            return BOOL
        if type(expr) is int:
            return INT
        if isinstance(expr, str):
            if expr not in env:
                raise TypeFailure(f'unbound variable {expr}')
            return env[expr]
        if not isinstance(expr, tuple) or not expr:
            raise TypeFailure(f'unsupported expression {expr!r}')
        kind = expr[0]
        if kind in ('add', 'pair', 'app') and len(expr) == 3:
            left, right = generate(expr[1], env, path + (1,)), generate(expr[2], env, path + (2,))
            if kind == 'add':
                constraints.extend([(left, INT, Origin(path + (1,), 'left operand of addition')),
                                    (right, INT, Origin(path + (2,), 'right operand of addition'))])
                return INT
            if kind == 'pair':
                return pair(left, right)
            result = fresh()
            constraints.append((left, arrow(right, result), Origin(path, 'function application')))
            return result
        if kind == 'lam' and len(expr) == 3:
            check_name(expr[1])
            parameter = fresh()
            body = generate(expr[2], {**env, expr[1]: parameter}, path + (2,))
            return arrow(parameter, body)
        if kind == 'if' and len(expr) == 4:
            guard = generate(expr[1], env, path + (1,))
            yes, no = generate(expr[2], env, path + (2,)), generate(expr[3], env, path + (3,))
            constraints.extend([(guard, BOOL, Origin(path + (1,), 'conditional guard')),
                                (yes, no, Origin(path, 'conditional arms'))])
            return yes
        if kind == 'let' and len(expr) == 4:
            check_name(expr[1])
            value = generate(expr[2], env, path + (2,))
            return generate(expr[3], {**env, expr[1]: value}, path + (3,))
        raise TypeFailure(f'unsupported expression {expr!r}')

    inferred = generate(expression, environment)
    bindings = unify(constraints)
    return Inference(substitute(inferred, bindings), tuple(constraints), bindings)


@dataclass(frozen=True)
class Effects:
    status: str
    summaries: dict
    rounds: int


def solve_effects(direct, calls, max_rounds=100):
    """May-effects of all finite executed prefixes, including before divergence."""
    direct = {name: frozenset(effects) for name, effects in direct.items()}
    calls = {name: frozenset(targets) for name, targets in calls.items()}
    if max_rounds < 0 or not calls.keys() <= direct.keys():
        raise ValueError('invalid effect problem')
    if any(not targets <= direct.keys() for targets in calls.values()):
        raise ValueError('unknown callee requires an explicit effect model')
    summaries = {name: frozenset() for name in direct}

    def step(old):
        return {name: effects.union(*(old[c] for c in calls.get(name, ())))
                for name, effects in direct.items()}

    for rounds in range(1, max_rounds + 1):
        candidate = step(summaries)
        if candidate == summaries:
            audited = all(v <= summaries[k] for k, v in step(summaries).items())
            return Effects('converged' if audited else 'invalid', summaries, rounds)
        summaries = candidate
    return Effects('budget', summaries, max_rounds)


if __name__ == '__main__':
    term = ('lam', 'f', ('lam', 'x', ('pair', ('app', 'f', 'x'),
                                    ('app', 'f', ('add', 'x', 1)))))
    print('higher-order type:', show(infer(term).type))
    for title, expr in [('self application', ('lam', 'x', ('app', 'x', 'x'))),
                        ('mixed arms', ('if', True, 3, False))]:
        try:
            print(title, show(infer(expr).type))
        except TypeFailure as error:
            print(title, 'rejected:', error)
    result = solve_effects({'readStep': {'Read(g)'}, 'writeStep': {'Write(h)'}},
                           {'readStep': {'writeStep'}, 'writeStep': {'readStep'}})
    print('effects:', result.status, result.rounds,
          {name: sorted(e) for name, e in result.summaries.items()})
