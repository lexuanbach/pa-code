"""A small worklist solver for finite-height, immutable abstract values.

Callers supply monotone equations, bottom, join, and order. The solver does
not prove those contracts. A final inequality audit detects missing updates.
"""
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Solution:
    status: str
    values: dict
    updates: int
    evaluations: int


def postfixed(equations, values, leq):
    return all(leq(equation(values), values[node])
               for node, equation in equations.items())


def solve(equations, dependents, bottom, join, leq, update_limit=100000):
    if update_limit < 0:
        raise ValueError('update_limit must be nonnegative')
    nodes = tuple(equations)
    if set(dependents) != set(nodes):
        raise ValueError('dependents must contain exactly the equation nodes')
    if any(n not in equations for ds in dependents.values() for n in ds):
        raise ValueError('dependency refers to a missing equation')
    values = {n: bottom for n in nodes}
    work = deque(nodes)
    queued = set(nodes)
    updates = evaluations = 0
    while work:
        n = work.popleft()
        queued.remove(n)
        candidate = join(values[n], equations[n](values))
        evaluations += 1
        if candidate != values[n]:
            if updates == update_limit:
                return Solution('budget', values, updates, evaluations)
            if not leq(values[n], candidate):
                raise ValueError('join violated the ascending-update contract')
            values[n] = candidate
            updates += 1
            for user in dependents[n]:
                if user not in queued:
                    queued.add(user)
                    work.append(user)
    status = 'converged' if postfixed(equations, values, leq) else 'invalid'
    return Solution(status, values, updates, evaluations)


def reachability_equations(successors, entry):
    """Return a one-equation powerset reachability instance."""
    if entry not in successors:
        raise ValueError('missing entry')
    if any(v not in successors for vs in successors.values() for v in vs):
        raise ValueError('missing successor')

    def reachable(values):
        seen = values['reachable']
        return frozenset({entry} | {v for u in seen for v in successors[u]})

    return {'reachable': reachable}, {'reachable': ('reachable',)}


if __name__ == '__main__':
    graph = {'a': ('b',), 'b': ('c',), 'c': ('b', 'd'),
             'd': (), 'e': ('e',)}
    equations, dependencies = reachability_equations(graph, 'a')
    result = solve(equations, dependencies, frozenset(),
                   lambda a, b: a | b, lambda a, b: a <= b)
    print(result.status, sorted(result.values['reachable']), result.updates)
