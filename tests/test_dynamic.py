import unittest
from examples.dynamic import trace, branch_universe, coverage_example, check_resource_events
from examples.pebble import execute


class DynamicTests(unittest.TestCase):
    def test_full_control_coverage_still_misses_error(self):
        program = coverage_example()
        initial = {'x': 0, 'y': 0}
        runs = [trace(program, initial, [x]) for x in (-1, 1)]
        self.assertEqual([r.status for r in runs], ['done', 'done'])
        self.assertEqual([r.store['y'] for r in runs], [2, 0])
        self.assertEqual(set().union(*(r.covered for r in runs)), branch_universe(program))
        self.assertEqual(len(branch_universe(program)), 4)
        failure = trace(program, initial, [0])
        self.assertEqual(failure.status, 'error')
        self.assertEqual(failure.store['y'], 1)
        self.assertEqual(execute(program, initial, [0]).status, 'error')

    def test_instrumented_outcomes_and_stores_match_interpreter(self):
        program = [('input', 'n'), ('assume', ('<=', 0, 'n')), ('assign', 'i', 0),
                   ('while', ('<', 'i', 'n'), [('assign', 'i', ('+', 'i', 1))]),
                   ('assert', ('<', 'i', 4))]
        for n in range(-2, 7):
            run = trace(program, {'n': 0, 'i': -1}, [n])
            oracle = execute(program, {'n': 0, 'i': -1}, [n])
            self.assertEqual((run.status, run.store), (oracle.status, oracle.store))
            self.assertEqual(run.inputs, (n,))

    def test_input_exhaustion_and_explicit_fill(self):
        program = [('input', 'a'), ('input', 'b'), ('assert', ('==', 'b', 0))]
        run = trace(program, {'a': 0, 'b': 1}, [7])
        self.assertEqual(run.status, 'input')
        self.assertEqual(run.inputs, (7,))
        filled = trace(program, {'a': 0, 'b': 1}, [7], fill=0)
        self.assertEqual(filled.status, 'done')
        self.assertEqual((filled.inputs, filled.filled), ((7, 0), 1))
        self.assertEqual(execute(program, {'a': 0, 'b': 1}, filled.inputs).status, 'done')

    def test_budget_is_not_normal_completion(self):
        program = [('while', True, [('skip',)])]
        run = trace(program, {}, max_steps=5)
        self.assertEqual(run.status, 'fuel')
        self.assertEqual(len(run.events), 5)
        self.assertEqual(trace([], {}, max_steps=0).status, 'done')
        self.assertEqual(trace([('assert', False)], {}, max_steps=0).status, 'fuel')

    def test_snapshots_are_at_the_documented_points(self):
        initial = {'x': 2}
        run = trace([('assign', 'x', ('+', 'x', 3)), ('assign', 'x', ('*', 'x', 2))], initial)
        self.assertEqual([(e.before['x'], e.after['x']) for e in run.events], [(2, 5), (5, 10)])
        self.assertEqual(initial, {'x': 2})
        run.store['x'] = -99
        self.assertEqual(run.events[-1].after['x'], 10)

    def test_dead_outcomes_stay_in_syntactic_denominator(self):
        program = [('if', True, [], [])]
        run = trace(program, {})
        self.assertEqual(len(run.covered), 1)
        self.assertEqual(len(branch_universe(program)), 2)
        self.assertEqual(branch_universe([('assert', True), ('assume', True)]), frozenset())

    def test_resource_monitor_needs_trace_completion(self):
        self.assertEqual(check_resource_events(['open', 'use'], final=False), ('pending', None))
        self.assertEqual(check_resource_events(['open', 'use']), ('violation', 2))
        self.assertEqual(check_resource_events(['open', 'use', 'close']), ('valid', None))
        self.assertEqual(check_resource_events(['open', 'close', 'use']), ('violation', 2))
        self.assertEqual(check_resource_events(['open', 'open']), ('violation', 1))
        self.assertEqual(check_resource_events([], final=False), ('pending', None))
        with self.assertRaises(ValueError):
            check_resource_events(['mystery'])

    def test_invalid_inputs_and_dead_syntax_rejected(self):
        with self.assertRaises(ValueError):
            trace([('assign', 'x', 1)], {})
        with self.assertRaises(ValueError):
            trace([], {}, [True])
        with self.assertRaises(ValueError):
            trace([], {}, fill=False)
        with self.assertRaises(ValueError):
            trace([('if', False, [('mystery',)], [])], {})
