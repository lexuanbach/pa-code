"""Contents updates under explicitly supplied valid-target/singleton facts.

Finite integer sets are the value domain. This laboratory neither infers
singleton metadata nor checks pointer validity. Each heap key is one abstract
field cell, not necessarily an entire object. Inputs describe live target cells.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Update:
    contents: dict
    kind: str


def store(contents, targets, values, singletons=frozenset()):
    heap = {cell: frozenset(vs) for cell, vs in contents.items()}
    targets, values, singletons = map(frozenset, (targets, values, singletons))
    if not targets or not values:
        raise ValueError('this interface requires nonempty normal targets and values')
    if not targets <= heap.keys() or not singletons <= heap.keys():
        raise ValueError('target or singleton metadata mentions an unknown cell')
    if any(type(v) is not int for vs in list(heap.values()) + [values] for v in vs):
        raise ValueError('contents domain consists of integer sets')
    if len(targets) == 1 and targets <= singletons:
        cell = next(iter(targets))
        heap[cell] = values
        return Update(heap, 'strong')
    for cell in targets:
        heap[cell] |= values
    return Update(heap, 'weak')


def abstract_heap(concrete, abstraction):
    result = {}
    for cell, value in concrete.items():
        abstract = abstraction[cell]
        result.setdefault(abstract, set()).add(value)
    return {cell: frozenset(values) for cell, values in result.items()}


if __name__ == '__main__':
    cases = [('one summarized target', {'A': {0}}, {'A'}, set()),
             ('one unique target', {'A': {0}}, {'A'}, {'A'}),
             ('two possible unique targets', {'A': {0}, 'B': {0}},
              {'A', 'B'}, {'A', 'B'})]
    for title, heap, targets, unique in cases:
        result = store(heap, targets, {1}, unique)
        print(title, result.kind, {a: sorted(v) for a, v in result.contents.items()})
