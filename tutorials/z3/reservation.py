"""One original tutorial: encode a guard and ask for a violating state."""
import json
import z3


def check_guard(repaired=True):
    requested, used = z3.Ints('requested used')
    capacity = 8
    guard = requested <= capacity - used if repaired else requested <= capacity
    solver = z3.Solver()
    solver.set(timeout=5000)
    solver.add(0 <= requested, requested <= capacity,
               0 <= used, used <= capacity, guard,
               used + requested > capacity)
    result = solver.check()
    out = {'version': z3.get_version_string(), 'repaired': repaired,
           'query_result': str(result)}
    if result == z3.sat:
        model = solver.model()
        req = model.eval(requested, model_completion=True).as_long()
        current = model.eval(used, model_completion=True).as_long()
        # Independently replay this bounded arithmetic example in Python.
        admitted = 0 <= req <= capacity and 0 <= current <= capacity
        accepted = req <= (capacity - current if repaired else capacity)
        out['witness'] = {'requested': req, 'used': current}
        out['replayed_failure'] = admitted and accepted and current + req > capacity
        assert out['replayed_failure']
    elif result == z3.unknown:
        out['reason'] = solver.reason_unknown()
    return out


if __name__ == '__main__':
    print(json.dumps([check_guard(True), check_guard(False)], indent=2))
