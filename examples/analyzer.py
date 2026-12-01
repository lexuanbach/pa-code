"""A source-to-diagnostic interval analyzer; JSON reports separate evidence levels."""
import argparse
from dataclasses import asdict
import hashlib
import json
from math import inf
from pathlib import Path
import sys

from examples.frontend import parse, ParseError
from examples.interval_analyzer import analyze, audit, compile_program
from examples.intervals import interval, TOP
from examples.provenance import fingerprint, ANALYZER_CODE


EXIT = {'safe': 0, 'unproved': 1, 'incomplete': 2, 'invalid_input': 3, 'internal_error': 3}


def bound(value):
    return '-inf' if value == -inf else '+inf' if value == inf else value


def encode_state(state):
    return None if state is None else {x: [bound(v.lo), bound(v.hi)] for x, v in sorted(state.items())}


def analyze_source(text, filename='<string>', initial=None, delay=2, thresholds=(),
                   narrowing_rounds=2, update_limit=10000, include_facts=False):
    parsed = parse(text)
    graph = compile_program(parsed.program, parsed.locations)
    initial = dict(initial or {})
    if not initial.keys() <= graph.variables:
        raise ValueError('entry restriction names a variable absent from the program')
    if any(v.bottom for v in initial.values()):
        raise ValueError('empty entry intervals are not accepted by this interface')
    result = analyze(parsed.program, initial, delay, thresholds, narrowing_rounds,
                     update_limit, parsed.locations)
    entry = {x: initial.get(x, TOP) for x in graph.variables}
    closed = result.status == 'converged' and audit(result.graph, result.states, entry)
    if result.status == 'budget': status = 'incomplete'
    elif not closed: status = 'internal_error'
    else: status = 'unproved' if result.warnings else 'safe'
    assertions = []
    for number, node in sorted(result.graph.nodes.items()):
        if node.kind != 'error': continue
        check = next(n for n, pred in result.graph.nodes.items()
                     if any(target == number for target, _ in pred.edges))
        if not closed: evidence = 'incomplete'
        elif result.states[check] is None: evidence = 'unreachable'
        else: evidence = 'warning' if result.states[number] is not None else 'proved'
        assertions.append({'node': number, 'location': asdict(result.graph.sources[number]),
                           'status': evidence, 'possible_error_state': encode_state(result.states[number])})
    report = {'schema': 1, 'file': str(filename), 'source_sha256': hashlib.sha256(text.encode()).hexdigest(),
              'status': status, 'engine_status': result.status, 'postfixpoint_checked': closed,
              'model': 'core-pebble-mathematical-integers',
              'entry': encode_state(entry),
              'configuration': {'delay': delay, 'thresholds': list(thresholds),
                                'narrowing_rounds': narrowing_rounds, 'update_limit': update_limit},
              'statistics': {'nodes': len(graph.nodes), 'ascending_updates': result.updates,
                             'assertions': len(assertions)},
              'assertions': assertions}
    if include_facts:
        report['facts'] = [{'node': n, 'kind': node.kind, 'edges': list(node.edges),
                            'location': asdict(graph.sources[n]) if n in graph.sources else None,
                            'before': encode_state(result.states[n])}
                           for n, node in sorted(graph.nodes.items())]
    return report


def entry_restriction(value):
    try:
        name, endpoints = value.split('='); lo, hi = endpoints.split(':')
        def endpoint(s):
            if s == '-inf': return -inf
            if s in ('inf', '+inf'): return inf
            return int(s)
        low, high = endpoint(lo), endpoint(hi)
        if not name or low > high or low == inf or high == -inf: raise ValueError()
        return name, interval(low, high)
    except (ValueError, TypeError):
        raise ValueError('entry syntax is NAME=LOW:HIGH with a nonempty integer interval') from None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--entry', action='append', default=[], metavar='NAME=LOW:HIGH')
    parser.add_argument('--delay', type=int, default=2)
    parser.add_argument('--threshold', type=int, action='append', default=[])
    parser.add_argument('--narrowing', type=int, default=2)
    parser.add_argument('--updates', type=int, default=10000)
    parser.add_argument('--facts', action='store_true')
    parser.add_argument('--implementation', action='store_true',
                        help='attach component SHA-256 fingerprints outside analysis facts')
    args = parser.parse_args(argv)
    try:
        initial = {}
        for value in args.entry:
            name, restriction = entry_restriction(value)
            if name in initial: raise ValueError(f'duplicate entry restriction: {name}')
            initial[name] = restriction
        # Decode bytes directly: preserve the exact UTF-8 source for hashing.
        source = args.source.read_bytes().decode('utf-8')
        report = analyze_source(source, str(args.source), initial, args.delay,
                                tuple(args.threshold), args.narrowing, args.updates, args.facts)
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        report = {'schema': 1, 'file': str(args.source), 'status': 'invalid_input', 'message': str(error)}
        if isinstance(error, ParseError):
            report['location'] = {'line': error.line, 'column': error.column}
    if args.implementation:
        report['implementation'] = {'code_sha256': fingerprint(ANALYZER_CODE)}
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    return EXIT[report['status']]


if __name__ == '__main__':
    sys.exit(main())
