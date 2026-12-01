"""Check untrusted invariant data against a fixed mathematical-integer loop.

No LLM is invoked. JSON fixtures illustrate possible proposals. This is a small
Z3-backed checker, not a certified verifier for arbitrary source programs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import z3

PROGRAM = 'assume(n >= 0); i := 0; while (i < n) { i := i + STEP; } assert(i == n);'


def strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key: ' + key)
        result[key] = value
    return result


def integer(value):
    if type(value) is not int or abs(value) > 1000000:
        raise ValueError('expected a small integer coefficient or bound')
    return value


def predicate(candidate, i, n):
    if not isinstance(candidate, dict) or set(candidate) != {'name', 'constraints'}:
        raise ValueError('candidate requires exactly name and constraints')
    if not isinstance(candidate['name'], str) or len(candidate['name']) > 80:
        raise ValueError('invalid candidate name')
    clauses = candidate['constraints']
    if not isinstance(clauses, list) or len(clauses) > 16:
        raise ValueError('expected at most 16 conjuncts')
    formulas = []
    variables = {'i': i, 'n': n}
    for clause in clauses:
        if not isinstance(clause, dict) or set(clause) != {'coefficients', 'op', 'rhs'}:
            raise ValueError('invalid constraint fields')
        coefficients = clause['coefficients']
        if not isinstance(coefficients, dict) or not set(coefficients) <= set(variables):
            raise ValueError('only i and n are accepted')
        term = z3.IntVal(0)
        for name, coefficient in coefficients.items():
            term = term + integer(coefficient) * variables[name]
        bound = integer(clause['rhs'])
        if clause['op'] == '<=':
            formulas.append(term <= bound)
        elif clause['op'] == '==':
            formulas.append(term == bound)
        else:
            raise ValueError('only <= and == constraints are accepted')
    return z3.And(*formulas)


def query(formula):
    solver = z3.Solver()
    solver.set(timeout=5000)
    solver.add(formula)
    result = solver.check()
    record = {'result': str(result)}
    if result == z3.sat:
        record['countermodel'] = str(solver.model())
    elif result == z3.unknown:
        record['reason'] = solver.reason_unknown()
    return record


def validate(candidate, step=1, check=query):
    if step not in (1, 2):
        raise ValueError('this tutorial provides only the unit and stride-two loops')
    i, n = z3.Ints('i n')
    invariant = predicate(candidate, i, n)
    after = z3.substitute(invariant, (i, i + step))
    obligations = {
        'initialization': z3.And(n >= 0, z3.Not(z3.substitute(invariant, (i, z3.IntVal(0))))),
        'preservation': z3.And(invariant, i < n, z3.Not(after)),
        'exit': z3.And(invariant, z3.Not(i < n), i != n),
    }
    results = {name: check(formula) for name, formula in obligations.items()}
    statuses = [item['result'] for item in results.values()]
    # Unknown or malformed checker responses can never be accepted.
    accepted = all(status == 'unsat' for status in statuses)
    disposition = 'accepted' if accepted else ('rejected' if 'sat' in statuses else 'unresolved')
    return {'candidate': candidate['name'], 'step': step,
            'disposition': disposition, 'obligations': results}


def replay_stride_two():
    """Execute the fixed n=1 mutant independently of the SMT encoding."""
    n, i = 1, 0
    trace = [i]
    while i < n:
        i += 2
        trace.append(i)
    return {'n': n, 'i_values': trace, 'assertion_holds': i == n}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidates', type=Path,
                        default=Path(__file__).with_name('candidates.json'))
    args = parser.parse_args()
    raw = args.candidates.read_bytes()
    if len(raw) > 65536:
        raise ValueError('candidate file exceeds tutorial size limit')
    candidates = json.loads(raw, object_pairs_hook=strict_object)
    if not isinstance(candidates, list) or len(candidates) > 32:
        raise ValueError('expected at most 32 candidates')
    report = {'proposal_origin': 'handwritten illustrative fixtures; no LLM execution',
              'z3_version': z3.get_version_string(), 'model': PROGRAM,
              'candidate_sha256': hashlib.sha256(raw).hexdigest(),
              'checker_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'runs': []}
    for candidate in candidates:
        try:
            report['runs'].append(validate(candidate))
        except ValueError as error:
            report['runs'].append({'disposition': 'invalid_candidate', 'reason': str(error)})
    strong = {'name': 'bounded counter', 'constraints': [
        {'coefficients': {'i': -1}, 'op': '<=', 'rhs': 0},
        {'coefficients': {'i': 1, 'n': -1}, 'op': '<=', 'rhs': 0}]}
    report['stride_two_mutation'] = validate(strong, step=2)
    report['stride_two_replay'] = replay_stride_two()
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
