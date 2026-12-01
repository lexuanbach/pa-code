"""Historical partitions of interval environments for straight-line labs.

Keys never imply current-state predicates. Transfers update the environments.
There is no loop solver or automatic refinement in this module.
"""
from math import inf
from examples.intervals import TOP, interval, evaluate
from examples.interval_analyzer import (filter_env, join_env,
                                       validate_arithmetic, validate_boolean)


def _copy(parts):
    """Normalize unreachable components; require a common variable universe."""
    result = {}
    names = None
    for key, env in parts.items():
        if env is None or any(value.bottom for value in env.values()):
            continue
        if not isinstance(key, tuple):
            raise ValueError('historical keys must be tuples')
        if names is None:
            names = set(env)
        if set(env) != names:
            raise ValueError('partition environments must share variables')
        result[key] = dict(env)
    return result


def guard(parts, condition, truth=True):
    validate_boolean(condition)
    return _copy({key: filter_env(condition, env, truth)
                  for key, env in _copy(parts).items()})


def assign(parts, target, expression):
    validate_arithmetic(expression)
    if not isinstance(target, str) or not target:
        raise ValueError('invalid target')
    result = {}
    for key, env in _copy(parts).items():
        if target not in env:
            raise ValueError('target outside the variable universe')
        result[key] = {**env, target: evaluate(expression, env)}
    return result


def split(parts, name, condition):
    """Create both branch histories; union covers every represented state."""
    validate_boolean(condition)
    if not isinstance(name, str):
        raise ValueError('split name must be a string')
    result = {}
    for key, env in _copy(parts).items():
        for truth in (True, False):
            result[key + ((name, truth),)] = filter_env(condition, env, truth)
    return _copy(result)


def coarsen(parts, mapping):
    """Map every live key to a new tuple key and join collisions."""
    result = {}
    for key, env in _copy(parts).items():
        new_key = mapping[key]  # Missing mappings are errors, never dropped paths.
        if not isinstance(new_key, tuple):
            raise ValueError('destination keys must be tuples')
        result[new_key] = join_env(result.get(new_key), env)
    return result


def collapse(parts):
    return coarsen(parts, {key: () for key in parts})


def contains(parts, concrete):
    return any(all(value.contains(concrete[name]) for name, value in env.items())
               for env in _copy(parts).values())


def assertion_failures(parts, condition):
    """Return possible failing components, not concrete counterexamples."""
    return guard(parts, condition, False)


def request_partitions(sign_split=False):
    start = {(): {'mode': TOP, 'length': TOP}}
    parts = split(start, 'short', ('==', 'mode', 0))
    result = {}
    for key, env in parts.items():
        short = key[-1][1]
        bounded = guard({key: env}, ('and', ('<=', 0, 'length'),
                                    ('<=', 'length', 4 if short else 9)))
        if sign_split and not short:
            bounded = split(bounded, 'negative', ('<', 'mode', 0))
            # No intervening assignment: reapply the current nonzero guard.
            # On the nonnegative interval, zero is now an excluded endpoint.
            bounded = guard(bounded, ('==', 'mode', 0), False)
        result.update(bounded)
    return result


def request_warnings(parts):
    short = guard(parts, ('==', 'mode', 0))
    long = guard(parts, ('==', 'mode', 0), False)
    return (bool(assertion_failures(short, ('<=', 'length', 4))),
            bool(assertion_failures(long, ('<=', 'length', 9))))


if __name__ == '__main__':
    two = request_partitions()
    three = request_partitions(sign_split=True)
    cases = [('joined', collapse(two)), ('two histories', two),
             ('three sign histories', three),
             ('three histories, mode reset', assign(three, 'mode', 0))]
    for name, parts in cases:
        print(name, 'components:', len(parts),
              'possible assertion failures:', request_warnings(parts))
