"""Finite explicit graph laboratories: safety, AF goal, bounds, abstraction.

The caller supplies every modeled state and transition. Graph validation cannot
repair missing source-language behavior. AF uses deadlock self-loop totalization
and no fairness assumptions. The bounded helper is explicit, not a SAT solver.
"""
from collections import deque
from dataclasses import dataclass


def normalize(graph):
    copied = {state: tuple(dict.fromkeys(successors)) for state, successors in graph.items()}
    states = set(copied)
    if any(target not in states for targets in copied.values() for target in targets):
        raise ValueError('transition target is not a declared state')
    return copied


def checked_set(values, graph, name):
    values = frozenset(values)
    if not values <= graph.keys():
        raise ValueError(f'{name} includes an undeclared state')
    return values


@dataclass(frozen=True)
class Reachability:
    status: str
    path: tuple
    visited: frozenset
    processed: int


def reachability(graph, initial, bad, max_states=None):
    graph = normalize(graph)
    initial = checked_set(initial, graph, 'initial set')
    bad = checked_set(bad, graph, 'bad set')
    if max_states is not None and (type(max_states) is not int or max_states < 0):
        raise ValueError('state budget must be a nonnegative integer or None')
    root = object()
    previous = {s: root for s in initial}
    pending = deque(initial)
    processed = 0
    while pending:
        if max_states is not None and processed >= max_states:
            return Reachability('incomplete', (), frozenset(previous), processed)
        current = pending.popleft()
        processed += 1
        if current in bad:
            path, cursor = [], current
            while cursor is not root:
                path.append(cursor)
                cursor = previous[cursor]
            return Reachability('unsafe', tuple(reversed(path)), frozenset(previous), processed)
        for successor in graph[current]:
            if successor not in previous:
                previous[successor] = current
                pending.append(successor)
    visited = frozenset(previous)
    audited = (initial <= visited and not visited & bad and
               all(set(graph[s]) <= visited for s in visited))
    return Reachability('safe' if audited else 'invalid', (), visited, processed)


def eventual_goal(graph, goal):
    graph = normalize(graph)
    reached = checked_set(goal, graph, 'goal set')
    successors = {s: targets or (s,) for s, targets in graph.items()}
    while True:
        candidate = reached | {s for s, targets in successors.items() if set(targets) <= reached}
        if candidate == reached:
            return frozenset(reached)
        reached = frozenset(candidate)


def bounded_bad(graph, initial, bad, bound):
    """Return bad states reachable at a distance <= bound, not an unbounded verdict."""
    graph = normalize(graph)
    frontier = checked_set(initial, graph, 'initial set')
    bad = checked_set(bad, graph, 'bad set')
    if type(bound) is not int or bound < 0:
        raise ValueError('bound must be a nonnegative integer')
    visited, found = set(frontier), set(frontier & bad)
    for _ in range(bound):
        successors = {t for s in frontier for t in graph[s]}
        frontier = successors - visited
        visited.update(frontier)
        found.update(frontier & bad)
        if not frontier:
            break
    return frozenset(found)


def abstract_graph(graph, initial, bad, partition):
    graph = normalize(graph)
    initial = checked_set(initial, graph, 'initial set')
    bad = checked_set(bad, graph, 'bad set')
    if set(partition) != set(graph):
        raise ValueError('partition must map every concrete state exactly once')
    result = {abstract: set() for abstract in partition.values()}
    for source, targets in graph.items():
        result[partition[source]].update(partition[t] for t in targets)
    return ({s: tuple(targets) for s, targets in result.items()},
            frozenset(partition[s] for s in initial),
            frozenset(partition[s] for s in bad))


def occupancy(faulty=False):
    graph = {0: (1,), 1: (0, 2), 2: (1,)}
    if faulty:
        graph[2] = (1, 3)
        graph[3] = ()
    return graph


if __name__ == '__main__':
    for faulty in (False, True):
        graph = occupancy(faulty)
        bad = {3} if faulty else set()
        result = reachability(graph, {0}, bad)
        print('faulty:', faulty, 'status:', result.status, 'path:', result.path)
        print('  bad by depth 2:', sorted(bounded_bad(graph, {0}, bad, 2)),
              'by depth 3:', sorted(bounded_bad(graph, {0}, bad, 3)))
    waiting = {'Requested': ('Waiting',), 'Waiting': ('Waiting', 'Granted'), 'Granted': ()}
    print('AF Granted:', sorted(eventual_goal(waiting, {'Granted'})))
    concrete = {'s': ('a',), 'a': ('a',), 'b': ('e',), 'e': ('e',)}
    abstract, initial, bad = abstract_graph(concrete, {'s'}, {'e'},
                                            {'s': 's', 'a': 'A', 'b': 'A', 'e': 'e'})
    print('concrete:', reachability(concrete, {'s'}, {'e'}).status)
    print('abstract:', reachability(abstract, initial, bad).path)
