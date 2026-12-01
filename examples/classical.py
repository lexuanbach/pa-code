"""Classical bit-vector equations on a finite, graph-reachable CFG.

Facts mean graph-path facts: value feasibility is not modeled. Boundary
handling assumes the entry has no predecessors and normal exits have none.
"""
from examples.fixedpoint import solve


def analyze(successors, entry, gen, kill, boundary=frozenset(),
            direction='forward', must=False, universe=frozenset()):
    if direction not in ('forward', 'backward'):
        raise ValueError('invalid direction')
    nodes = tuple(successors)
    if entry not in successors:
        raise ValueError('missing entry')
    pred = {n: [] for n in nodes}
    for n, targets in successors.items():
        for target in targets:
            if target not in pred:
                raise ValueError('missing successor')
            pred[target].append(n)
    if pred[entry]:
        raise ValueError('use a synthetic entry without predecessors')
    reachable, work = set(), [entry]
    while work:
        n = work.pop()
        if n not in reachable:
            reachable.add(n)
            work.extend(successors[n])
    if reachable != set(nodes):
        raise ValueError('remove graph-unreachable nodes before analysis')
    gen = {n: frozenset(gen.get(n, ())) for n in nodes}
    kill = {n: frozenset(kill.get(n, ())) for n in nodes}
    boundary, universe = frozenset(boundary), frozenset(universe)
    if must and any(not (gen[n] | kill[n] | boundary) <= universe for n in nodes):
        raise ValueError('must-analysis facts outside universe')
    bottom = universe if must else frozenset()
    join = (lambda a, b: a & b) if must else (lambda a, b: a | b)
    leq = (lambda a, b: a >= b) if must else (lambda a, b: a <= b)
    sources = pred if direction == 'forward' else successors
    dependents = successors if direction == 'forward' else pred

    def incoming(n, values):
        if not sources[n]:
            return boundary
        acc = bottom
        for p in sources[n]:
            acc = join(acc, values[p])
        return acc

    equations = {n: (lambda values, n=n:
                    gen[n] | (incoming(n, values) - kill[n])) for n in nodes}
    result = solve(equations, dependents, bottom, join, leq)
    merged = {n: incoming(n, result.values) for n in nodes}
    if direction == 'forward':
        return result, merged, result.values
    return result, result.values, merged
