"""Finite distributive summary algebra over shared may-facts.

This is not an IFDS tabulation engine or a procedure-language interpreter.
Bodies are alternatives of finite flow/call sequences; their branches are
nondeterministic. Relations summarize all finite normal-return paths.
"""
from dataclasses import dataclass
from itertools import combinations

ZERO = '<generation>'  # Distinguished reachability symbol, not a program fact.


def subsets(domain):
    ordered = sorted(domain)
    return [frozenset(xs) for size in range(len(ordered) + 1)
            for xs in combinations(ordered, size)]


def identity(domain):
    return frozenset((x, x) for x in set(domain) | {ZERO})


def encode(domain, transfer):
    """Exhaustively validate a small distributive problem, then encode it.

    Enumerating 2**|D| sets is intentional for the tiny teaching domain.
    It is not a scalable way to construct a production analyzer.
    """
    domain = frozenset(domain)
    if ZERO in domain:
        raise ValueError('generation symbol cannot be a program fact')
    values = {s: frozenset(transfer(s)) for s in subsets(domain)}
    if any(not value <= domain for value in values.values()):
        raise ValueError('transfer produces an unknown fact')
    generated = values[frozenset()]
    for s, actual in values.items():
        expected = generated.union(*(values[frozenset({d})] for d in s))
        if actual != expected:
            raise ValueError('transfer is not union-distributive')
    edges = {(ZERO, ZERO)} | {(ZERO, d) for d in generated}
    for d in domain:
        edges.update((d, out) for out in values[frozenset({d})])
    return frozenset(edges)


def compose(first, second):
    """Relation composition in execution order: first; second."""
    return frozenset((a, c) for a, b in first for b2, c in second if b == b2)


def apply(relation, facts):
    reached = {b for a, b in relation if a in set(facts) | {ZERO}}
    # None is no normal return; empty frozenset is a return with no may-facts.
    return None if ZERO not in reached else frozenset(reached - {ZERO})


def evaluate_body(alternatives, summaries, domain):
    result = frozenset()
    for sequence in alternatives:
        path = identity(domain)
        for kind, value in sequence:
            step = value if kind == 'flow' else summaries[value]
            path = compose(path, step)
        result |= path
    return result


@dataclass(frozen=True)
class SummaryResult:
    status: str
    summaries: dict
    rounds: int


def solve(procedures, domain, max_rounds=100):
    """Solve mutually recursive equations; audit before reporting convergence."""
    domain = frozenset(domain)
    if ZERO in domain or max_rounds < 0:
        raise ValueError('invalid domain or iteration budget')
    universe = domain | {ZERO}
    for alternatives in procedures.values():
        for sequence in alternatives:
            for kind, value in sequence:
                if kind == 'call':
                    if value not in procedures:
                        raise ValueError('unknown callee')
                elif kind == 'flow':
                    if (ZERO, ZERO) not in value or any(
                        a not in universe or b not in universe or
                        (b == ZERO and a != ZERO) for a, b in value):
                        raise ValueError('invalid ordinary flow relation')
                else:
                    raise ValueError('unsupported summary operation')
    summaries = {name: frozenset() for name in procedures}
    for rounds in range(1, max_rounds + 1):
        next_values = {name: evaluate_body(body, summaries, domain)
                       for name, body in procedures.items()}
        if not all(summaries[name] <= next_values[name] for name in procedures):
            return SummaryResult('invalid', summaries, rounds)
        if next_values == summaries:
            audited = all(evaluate_body(body, summaries, domain) <= summaries[name]
                          for name, body in procedures.items())
            return SummaryResult('converged' if audited else 'invalid', summaries, rounds)
        summaries = next_values
    return SummaryResult('budget', summaries, max_rounds)


def relay_problem():
    domain = frozenset({'x', 'y', 'z'})
    copy = encode(domain, lambda s: (s - {'y'}) | ({'y'} if 'x' in s else set()))
    source = encode(domain, lambda s: s | {'x'})
    procedures = {'relay': [[('flow', copy)],
                            [('flow', source), ('call', 'relay')]]}
    return domain, copy, source, procedures


if __name__ == '__main__':
    domain, copy, source, procedures = relay_problem()
    result = solve(procedures, domain)
    print('status:', result.status, 'rounds including stability check:', result.rounds)
    if result.status == 'converged':
        for incoming in (frozenset(), frozenset({'z'})):
            outgoing = apply(result.summaries['relay'], incoming)
            print('input:', sorted(incoming), 'output:', sorted(outgoing))
