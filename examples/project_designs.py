"""Small checks behind Chapter 14's proposed projects; not completed projects.

Uses existing DBM operations for a local loop proof and core execution for an
inlined summary-change example. The invalidation graph is supplied explicitly.
"""
from collections import deque
import json
from examples.difference_bounds import top, constrain, assign_offset
from examples.pebble import execute


def affected(changed, users):
    reached, pending = set(changed), deque(changed)
    while pending:
        dependency = pending.popleft()
        for user in users.get(dependency, ()):
            if user not in reached:
                reached.add(user)
                pending.append(user)
    return reached


def checks():
    # Matrix indices are zero, i, n. All finite bounds below are exact integers.
    header = top(3)
    for a, b, bound in [(0, 1, 0), (1, 2, 0), (2, 0, 6)]:
        header = constrain(header, a, b, bound)
    entry = constrain(constrain(top(3), 0, 2, 0), 2, 0, 6)
    initialized = assign_offset(entry, 1, 0, 0)
    body = constrain(header, 1, 2, -1)
    after = assign_offset(body, 1, 1, 1)
    exit_state = constrain(header, 2, 1, 0)
    faulty_after = assign_offset(body, 1, 1, 2)
    def included(left, right):
        return all(a <= b for x, y in zip(left, right) for a, b in zip(x, y))
    assert included(initialized, header)
    assert included(after, header)
    assert not included(faulty_after, header)
    assert exit_state[1][2] == exit_state[2][1] == 0
    users = {'H': ('F',), 'F': ('R',), 'G': ('R',), 'R': ()}
    invalidated = affected({'H'}, users)
    assert invalidated == {'H', 'F', 'R'}
    old = [('assign', 'r', ('+', 'n', 1)), ('assert', ('<', 0, 'r'))]
    new = [('assign', 'r', ('-', 'n', 1)), ('assert', ('<', 0, 'r'))]
    old_status, new_status = execute(old, {'n': 0}).status, execute(new, {'n': 0}).status
    assert (old_status, new_status) == ('done', 'error')
    return {'scope': 'local checks for proposed projects, not a relational analyzer or call-summary engine',
            'dbm': {'header': header, 'body': body, 'after': after, 'exit': exit_state,
                    'entry_included': True, 'preservation_included': True, 'exit_equality': True,
                    'increment_two_preserves_header': False, 'increment_two_i_minus_n_bound': faulty_after[1][2]},
            'invalidation': {'affected': sorted(invalidated), 'reusable_unaffected': ['G'],
                             'old_inline_status': old_status, 'new_inline_status': new_status}}


if __name__ == '__main__':
    print(json.dumps(checks(), indent=2, sort_keys=True, allow_nan=False))
