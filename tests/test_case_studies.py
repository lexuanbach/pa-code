import importlib.util
import itertools
import json
import unittest
from examples.case_studies import (source, reservation_case, resource_product, cleanup_protocol,
                                  resource_case, partition_case, information_case)
from examples.frontend import parse
from examples.interval_analyzer import compile_program
from examples.pebble import execute
from examples.dynamic import check_resource_events
from examples.modelchecking import reachability
from examples.partitions import contains

HAS_Z3 = importlib.util.find_spec('z3') is not None


class CaseStudyTests(unittest.TestCase):
    @unittest.skipUnless(HAS_Z3, 'requires z3-solver')
    def test_case_identity_changes_with_guard_even_when_interval_status_does_not(self):
        from examples.provenance import digest, fingerprint
        from examples.case_studies import CODE
        correct, faulty = reservation_case(), reservation_case(True)
        self.assertEqual(correct['interval_status'], faulty['interval_status'])
        self.assertNotEqual(correct['provenance']['model_sha256'], faulty['provenance']['model_sha256'])
        for report in (correct, faulty):
            data = json.loads(json.dumps(report, allow_nan=False))['provenance']
            self.assertEqual(data['code_sha256'], fingerprint(CODE))
            for item in data['sources'].values():
                self.assertEqual(digest(item['text'].encode()), item['sha256'])
            self.assertEqual(data['configuration']['symbolic']['max_steps'], 80)

    def test_serialized_event_model_reconstructs_the_checked_graph(self):
        identities = []
        for faulty in (False, True):
            original = resource_case(faulty)
            archive = json.loads(json.dumps(original, allow_nan=False))
            model = archive['provenance']['model']
            identities.append(archive['provenance']['model_sha256'])
            graph, initial, bad, goals, _ = resource_product(model['control_graph'], model['entry'])
            rerun = reachability(graph, [initial], bad)
            self.assertEqual(rerun.status, archive['status'])
            self.assertEqual([list(s) for s in rerun.path], archive['witness_path'])
            self.assertEqual(model['initial_resource'], initial[1])
            self.assertEqual(model['completion'], 'control node with no outgoing edges')
        self.assertNotEqual(*identities)

    def test_reservation_all_allowed_pairs_match_independent_arithmetic(self):
        for faulty in (False, True):
            program = parse(source('reservation-bug' if faulty else 'reservation')).program
            initial = {x: -17 for x in compile_program(program).variables}
            for request, used in itertools.product(range(9), repeat=2):
                run = execute(program, initial, [request, used])
                if faulty and request + used > 8:
                    self.assertEqual(run.status, 'error')
                else:
                    self.assertEqual(run.status, 'done')
                    self.assertEqual(run.store['accepted'], int(faulty or request + used <= 8))
        for tape in [(-1, 0), (0, 9), (9, 0)]:
            self.assertEqual(execute(parse(source('reservation')).program, {}, tape).status, 'blocked')

    @unittest.skipUnless(HAS_Z3, 'requires z3-solver')
    def test_interval_warning_is_resolved_or_replayed_by_other_engines(self):
        correct, faulty = reservation_case(), reservation_case(True)
        self.assertEqual(correct['interval_status'], 'unproved')
        self.assertTrue(correct['symbolic_safe'])
        self.assertTrue(correct['deductive_proved'])
        self.assertTrue(faulty['symbolic_complete'])
        self.assertFalse(faulty['symbolic_safe'])
        self.assertTrue(faulty['failures'])
        self.assertTrue(all(w['replay'] == 'error' for w in faulty['failures']))
        self.assertFalse(faulty['deductive_proved'])
        self.assertEqual(faulty['manual_input_1_8']['status'], 'error')

    @unittest.skipUnless(HAS_Z3, 'requires z3-solver')
    def test_unknown_remains_unresolved_across_combined_report(self):
        from examples.symbolic import Query
        report = reservation_case(query_fn=lambda _: Query('unknown', reason='test timeout'))
        self.assertFalse(report['symbolic_complete'])
        self.assertFalse(report['symbolic_safe'])
        self.assertFalse(report['deductive_proved'])
        self.assertEqual(report['deductive_checks'], ['unknown'])
        self.assertTrue(report['unresolved'])

    def test_resource_leak_replays_and_repair_does_not_prove_termination(self):
        bad, repaired = resource_case(True), resource_case()
        self.assertEqual(bad['status'], 'unsafe')
        self.assertEqual(bad['witness_path'], [['start', 'closed'], ['active', 'open'], ['done', 'open']])
        self.assertEqual(bad['witness_events'], ['open'])
        self.assertEqual(bad['witness_monitor'], ['violation', 1])
        self.assertEqual(repaired['status'], 'safe')
        self.assertEqual(repaired['discovered_states'], 4)
        self.assertFalse(repaired['eventual_closed_completion'])
        self.assertFalse(bad['eventual_closed_completion'])

    def test_product_states_agree_with_monitor_on_all_bounded_control_paths(self):
        for faulty in (False, True):
            protocol = cleanup_protocol(faulty)
            graph, initial, bad, _, _ = resource_product(protocol, 'start')
            pending = [(initial, (), 0)]
            checked = 0
            while pending:
                state, events, steps = pending.pop()
                final = not protocol[state[0]]
                monitored = check_resource_events(events, final=final)[0]
                self.assertEqual(state in bad, monitored == 'violation')
                checked += 1
                if steps == 6: continue
                for action, target_pc in protocol[state[0]]:
                    # The test's independent trace monitor determines the resource state.
                    next_events = events + (() if action is None else (action,))
                    prefix_status = check_resource_events(next_events, final=False)[0]
                    if prefix_status == 'violation': resource = 'bad'
                    else: resource = 'open' if next_events and next_events[-1] != 'close' else 'closed'
                    successor = target_pc, resource
                    self.assertIn(successor, graph[state])
                    pending.append((successor, next_events, steps + 1))
            self.assertGreater(checked, 10)

    def test_product_catches_use_before_open_and_duplicate_close(self):
        for protocol in [
            {'start': [('use', 'done')], 'done': []},
            {'start': [('open', 'a')], 'a': [('close', 'b')], 'b': [('close', 'done')], 'done': []}]:
            graph, initial, bad, _, _ = resource_product(protocol, 'start')
            self.assertEqual(reachability(graph, [initial], bad).status, 'unsafe')
        with self.assertRaises(ValueError): resource_product({'start': [('read', 'start')]}, 'start')
        with self.assertRaises(ValueError): resource_product({'start': [('open', 'missing')]}, 'start')

    def test_partition_history_preserves_pairs_and_retains_real_failure(self):
        for broken in (False, True):
            parts, report = partition_case(broken)
            self.assertEqual(report['partition_warnings'], int(broken))
            self.assertEqual(report['collapsed_warnings'], 1)
            program = parse(source('mode-cost-bug' if broken else 'mode-cost')).program
            for mode in [-100, -1, 0, 1, 100]:
                run = execute(program, {'mode': 0, 'cost': 0, 'limit': 0}, [mode])
                self.assertTrue(contains(parts, run.store))
                self.assertEqual(run.status, 'error' if broken and mode == 0 else 'done')

    def test_numeric_range_does_not_prevent_a_one_bit_leak(self):
        report = information_case()
        self.assertEqual(report['bit_numeric_status'], 'safe')
        self.assertEqual(report['bit_flow_violations'], 2)
        self.assertEqual(report['bit_results'], [1, 0])

    def test_constant_propagation_exposes_a_secure_public_output(self):
        report = information_case()
        self.assertEqual(report['constant_before_violations'], 1)
        self.assertEqual(report['constant_after_violations'], 0)
        self.assertEqual(report['constant_target'], [('assign', 'result', 7)])
        self.assertEqual(report['finite_output_comparisons'], ['match'] * 3)
        program = parse(source('constant-release')).program
        for secret in [-10**100, 0, 10**100]:
            self.assertEqual(execute(program, {'secret': secret, 'temporary': 9, 'result': -3}).store['result'], 7)
