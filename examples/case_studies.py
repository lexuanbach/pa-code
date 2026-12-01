"""Connect existing laboratories under explicit case-specific semantic contracts.

Resource events form a supplied finite protocol, not instrumentation of a heap
program. Information flow observes final LOW stores, not timing or trace output.
The numeric sources share the core parser/CFG with interval and SMT analyses.
"""
from itertools import product
import json
import platform
from pathlib import Path

from examples.analyzer import analyze_source
from examples.frontend import parse
from examples.interval_analyzer import compile_program
from examples.intervals import TOP
from examples import partitions
from examples.dynamic import check_resource_events
from examples.information_flow import check as check_flow, LOW, HIGH
from examples.modelchecking import reachability, eventual_goal
from examples.optimization import optimize, compare
from examples.pebble import execute
from examples.provenance import digest, fingerprint

ROOT = Path(__file__).resolve().parents[1]
CODE = ('case_studies.py', 'provenance.py', 'analyzer.py', 'frontend.py',
        'interval_analyzer.py', 'intervals.py', 'symbolic.py', 'deductive.py',
        'dynamic.py', 'information_flow.py', 'modelchecking.py', 'optimization.py',
        'partitions.py', 'pebble.py')
INTERVAL_OPTIONS = dict(delay=2, thresholds=(), narrowing_rounds=2, update_limit=10000)
SYMBOLIC_OPTIONS = dict(max_steps=80, max_states=10000, timeout_ms=2000)


def evidence(sources, model, configuration):
    """Embed exact inputs; fingerprints identify content, not its correctness."""
    inputs = {name: {'text': text, 'sha256': digest(text.encode('utf-8'))}
              for name, text in sources.items()}
    identity = {'sources': inputs, 'model': model}
    encoded = json.dumps(identity, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return {'schema': 1, 'python': platform.python_version(), 'sources': inputs,
            'model': model, 'model_sha256': digest(encoded),
            'configuration': configuration, 'code_sha256': fingerprint(CODE)}


def source(name):
    return (ROOT / 'examples/cases' / (name + '.pebble')).read_bytes().decode('utf-8')


def reservation_case(faulty=False, query_fn=None):
    from examples.symbolic import explore
    from examples.deductive import generate, check
    import z3
    name = 'reservation-bug' if faulty else 'reservation'
    text = source(name)
    program = parse(text).program
    intervals = analyze_source(text, **INTERVAL_OPTIONS)
    symbolic = explore(program, query_fn=query_fn, **SYMBOLIC_OPTIONS)
    deductive = check(generate(program), query_fn=query_fn, timeout_ms=2000)
    graph = compile_program(program)
    replay = execute(program, {x: 0 for x in graph.variables}, [1, 8], fuel=1000)
    return {'provenance': evidence({name + '.pebble': text},
                {'semantics': 'core Pebble mathematical integers', 'property': 'all assertions',
                 'entry': 'unrestricted integer store; assumptions are in the source'},
                {'interval': intervals['configuration'], 'symbolic': SYMBOLIC_OPTIONS,
                 'deductive': {'timeout_ms': 2000, 'pre': True, 'post': True},
                 'manual_replay': {'inputs': [1, 8], 'fuel': 1000, 'initial': {x: 0 for x in sorted(graph.variables)}},
                 'query_adapter': 'default Z3' if query_fn is None else 'caller supplied; not archived',
                 'z3': z3.get_version_string()}),
            'interval_status': intervals['status'],
            'symbolic_complete': symbolic.complete, 'symbolic_safe': symbolic.safe,
            'failures': [{'inputs': list(w.inputs), 'replay': w.replay_status} for w in symbolic.failures],
            'unresolved': [u.reason for u in symbolic.unresolved],
            'deductive_proved': deductive.proved,
            'deductive_checks': [c.status for c in deductive.checks],
            'manual_input_1_8': {'status': replay.status, 'store': replay.store}}


def resource_product(protocol, entry):
    """A finite control graph times a one-resource protocol state.

    Transitions carry open/use/close or None (an internal control action).
    Every control node with no outgoing actions is a completed execution.
    """
    if entry not in protocol: raise ValueError('missing entry')
    if any(action not in (None, 'open', 'use', 'close') or target not in protocol
           for edges in protocol.values() for action, target in edges):
        raise ValueError('invalid protocol edge')
    states = list(product(protocol, ('closed', 'open', 'bad')))
    graph, events = {}, {}
    for pc, resource in states:
        successors = []
        for action, target in protocol[pc]:
            after = resource
            if resource != 'bad' and action is not None:
                if action == 'open': after = 'open' if resource == 'closed' else 'bad'
                elif action == 'use': after = 'open' if resource == 'open' else 'bad'
                else: after = 'closed' if resource == 'open' else 'bad'
            successor = target, after
            successors.append(successor)
            events.setdefault(((pc, resource), successor), action)
        graph[pc, resource] = tuple(dict.fromkeys(successors))
    bad = {state for state in states if state[1] == 'bad' or
           (not protocol[state[0]] and state[1] == 'open')}
    goals = {state for state in states if not protocol[state[0]] and state[1] == 'closed'}
    return graph, (entry, 'closed'), bad, goals, events


def cleanup_protocol(faulty=False):
    return {'start': [('open', 'active')],
            'active': [('use', 'active'), (None, 'cleanup'), (None, 'done' if faulty else 'cleanup')],
            'cleanup': [('close', 'done')], 'done': []}


def resource_case(faulty=False):
    protocol = cleanup_protocol(faulty)
    graph, initial, bad, goals, events = resource_product(protocol, 'start')
    result = reachability(graph, [initial], bad)
    emitted = [events[a, b] for a, b in zip(result.path, result.path[1:]) if events[a, b] is not None]
    final = bool(result.path) and not graph[result.path[-1]]
    return {'provenance': evidence({},
                {'schema': 1, 'control_graph': protocol, 'entry': 'start', 'initial_resource': 'closed',
                 'events': {'open': 'closed to open; otherwise bad',
                            'use': 'open to open; otherwise bad',
                            'close': 'open to closed; otherwise bad',
                            'null': 'internal action; resource unchanged'},
                 'bad_state': 'absorbing', 'completion': 'control node with no outgoing edges',
                 'property': 'no invalid event; resource closed on completion',
                 'progress': 'eventual closed completion checked separately; no fairness assumed'},
                {'reachability_max_states': None, 'eventual_goal': 'finite graph least fixed point'}),
            'status': result.status, 'discovered_states': len(result.visited),
            'witness_path': [list(s) for s in result.path], 'witness_events': emitted,
            'witness_monitor': list(check_resource_events(emitted, final=final)) if result.path else None,
            'eventual_closed_completion': initial in eventual_goal(graph, goals)}


def partition_case(broken=False):
    parts = {(): {'mode': TOP, 'limit': TOP, 'cost': TOP}}
    split = partitions.split(parts, 'zero-mode', ('==', 'mode', 0))
    assigned = {}
    for key, env in split.items():
        zero = key[-1][1]
        arm = {key: env}
        arm = partitions.assign(arm, 'limit', 2 if zero else 9)
        arm = partitions.assign(arm, 'cost', 1 if zero else 8)
        if broken and zero: arm = partitions.assign(arm, 'cost', ('+', 'cost', 2))
        assigned.update(arm)
    guard = ('<', 'cost', 'limit')
    collapsed = partitions.collapse(assigned)
    name = 'mode-cost-bug' if broken else 'mode-cost'
    text = source(name)
    return assigned, {'provenance': evidence({name + '.pebble': text},
                         {'semantics': 'core Pebble mathematical integers', 'property': 'cost < limit',
                          'entry': 'mode, limit, cost unrestricted', 'split': 'mode == 0',
                          'partition_limit': None}, {'interval': INTERVAL_OPTIONS}),
                      'partition_warnings': len(partitions.assertion_failures(assigned, guard)),
                      'collapsed_warnings': len(partitions.assertion_failures(collapsed, guard)),
                      'interval_status': analyze_source(text, **INTERVAL_OPTIONS)['status']}


def information_case():
    bit_source = source('public-bit')
    bit = parse(bit_source).program
    labels = {'secret': HIGH, 'result': LOW}
    runs = [execute(bit, {'secret': s, 'result': 0}, fuel=1000) for s in (0, 1)]
    bounded_source = bit_source + '\nassert(0 <= result and result <= 1);'
    bounded = analyze_source(bounded_source, **INTERVAL_OPTIONS)
    constant = parse(source('constant-release')).program
    constant_labels = {'secret': HIGH, 'temporary': HIGH, 'result': LOW}
    transformed = optimize(constant, {'result'})
    comparisons = [compare(constant, transformed, {'result'}, {'secret': s, 'temporary': -4, 'result': 0}).status
                   for s in (-1, 0, 1)]
    return {'provenance': evidence({'public-bit.pebble': bit_source,
                                   'bounded-public-bit.pebble': bounded_source,
                                   'constant-release.pebble': source('constant-release')},
                {'semantics': 'core Pebble mathematical integers', 'property': 'final LOW stores',
                 'bit_labels': labels, 'constant_labels': constant_labels,
                 'excluded_observations': ['timing', 'trace output'], 'outputs': ['result']},
                {'interval': bounded['configuration'], 'comparison_max_steps': 1000,
                 'bit_inputs': [0, 1], 'constant_inputs': [-1, 0, 1],
                 'bit_initial_other': {'result': 0},
                 'constant_initial_other': {'temporary': -4, 'result': 0}, 'concrete_fuel': 1000}),
            'bit_numeric_status': bounded['status'], 'bit_flow_violations': len(check_flow(bit, labels)),
            'bit_results': [run.store['result'] for run in runs],
            'constant_before_violations': len(check_flow(constant, constant_labels)),
            'constant_after_violations': len(check_flow(transformed, constant_labels)),
            'constant_target': transformed, 'finite_output_comparisons': comparisons}


def main():
    _, partition = partition_case()
    _, broken_partition = partition_case(True)
    print(json.dumps({'reservation': reservation_case(), 'reservation_bug': reservation_case(True),
                      'resource': resource_case(), 'resource_bug': resource_case(True),
                      'partition': partition, 'partition_bug': broken_partition,
                      'information': information_case()}, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
