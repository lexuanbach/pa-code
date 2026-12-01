"""Finite flow-insensitive inclusion constraints for non-null pointer targets.

An empty target set is not an unreachable state. This component does not prove
null safety. Locations and initial non-null edges are explicit client inputs.
"""
from dataclasses import dataclass


def consequences(constraint, points):
    kind, destination, source = constraint
    if kind == 'addr':
        return {destination: {source}}
    if kind == 'copy':
        return {destination: set(points[source])}
    if kind == 'load':
        targets = set().union(*(points[a] for a in points[source]))
        return {destination: targets}
    if kind == 'store':
        return {a: set(points[source]) for a in points[destination]}
    raise ValueError('unsupported constraint')


def audit(constraints, points, seeds):
    return (all(set(targets) <= points[cell] for cell, targets in seeds.items()) and
            all(targets <= points[cell] for c in constraints
                for cell, targets in consequences(c, points).items()))


@dataclass(frozen=True)
class PointsToResult:
    status: str
    points: dict
    rounds: int
    inserted_edges: int


def solve(locations, constraints, seeds=None, max_rounds=10000):
    locations = frozenset(locations)
    constraints = tuple(constraints)
    seeds = {} if seeds is None else {a: frozenset(bs) for a, bs in seeds.items()}
    if max_rounds < 0 or any(not isinstance(x, str) or not x for x in locations):
        raise ValueError('invalid locations or budget')
    for c in constraints:
        if (not isinstance(c, tuple) or len(c) != 3 or
            c[0] not in {'addr', 'copy', 'load', 'store'} or
            c[1] not in locations or c[2] not in locations):
            raise ValueError(f'invalid constraint {c!r}')
    if any(a not in locations or not bs <= locations for a, bs in seeds.items()):
        raise ValueError('seed mentions unknown locations')
    points = {a: set(seeds.get(a, ())) for a in locations}
    inserted = 0
    for rounds in range(1, max_rounds + 1):
        changed = False
        for c in constraints:
            for cell, targets in consequences(c, points).items():
                new = targets - points[cell]
                points[cell].update(new)
                inserted += len(new)
                changed |= bool(new)
        if not changed:
            status = 'converged' if audit(constraints, points, seeds) else 'invalid'
            return PointsToResult(status, {a: frozenset(bs) for a, bs in points.items()},
                                  rounds, inserted)
    return PointsToResult('budget', {a: frozenset(bs) for a, bs in points.items()},
                          max_rounds, inserted)


def indirect_write_problem():
    return set('abpqrs'), [('addr', 'p', 'a'), ('addr', 'q', 'b'),
                           ('addr', 'r', 'p'), ('store', 'r', 'q'),
                           ('load', 's', 'r')]


if __name__ == '__main__':
    locations, constraints = indirect_write_problem()
    result = solve(locations, constraints)
    print('status:', result.status, 'inserted edges:', result.inserted_edges)
    for cell in sorted(result.points):
        print(cell, '->', sorted(result.points[cell]))
