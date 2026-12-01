import unittest
from examples.interval_analyzer import analyze, filter_env, compile_program
from examples.intervals import Interval, TOP
from examples.pebble import execute


def counter(bound, increment=1):
    return [('assign', 'i', 0),
            ('while', ('<', 'i', bound), [('assign', 'i', ('+', 'i', increment))]),
            ('assert', ('==', 'i', bound))]


class IntervalAnalyzerTests(unittest.TestCase):
    def test_large_bound_narrowing_recovers_assertion(self):
        wide = analyze(counter(1000000), narrowing_rounds=0)
        narrow = analyze(counter(1000000), narrowing_rounds=8)
        self.assertEqual(wide.status, 'converged')
        self.assertTrue(wide.warnings)
        self.assertEqual(narrow.status, 'converged')
        self.assertFalse(narrow.warnings)
        self.assertLess(narrow.updates, 30)
        self.assertEqual(narrow.states[0]['i'], Interval(1000000, 1000000))

    def test_real_failure_not_removed_by_narrowing(self):
        program = counter(3, increment=2)
        concrete = execute(program, {})
        abstract = analyze(program, narrowing_rounds=12)
        self.assertEqual(concrete.status, 'error')
        self.assertEqual(abstract.status, 'converged')
        self.assertTrue(abstract.warnings)

    def test_request_capacity_and_lost_relation(self):
        prefix = [('input', 'length'),
                  ('assume', ('and', ('<=', 0, 'length'), ('<=', 'length', 16))),
                  ('input', 'cursor'),
                  ('assume', ('and', ('<=', 0, 'cursor'), ('<', 'cursor', 'length')))]
        capacity = analyze(prefix + [('assert', ('<', 'cursor', 16))], narrowing_rounds=12)
        relation = analyze(prefix + [('assert', ('<', 'cursor', 'length'))], narrowing_rounds=12)
        self.assertFalse(capacity.warnings)
        self.assertTrue(relation.warnings)

    def test_guard_membership_over_small_rectangles(self):
        conditions = [('<', 'x', 'y'), ('<=', 'x', 'y'), ('==', 'x', 'y'),
                      ('and', ('<', 'x', 2), ('<=', 0, 'y')),
                      ('or', ('<', 'x', 0), ('<', 1, 'y'))]
        from examples.pebble import boolean
        for condition in conditions:
            for truth in [False, True]:
                result = filter_env(condition, {'x': Interval(-2, 3), 'y': Interval(-1, 2)}, truth)
                for x in range(-2, 4):
                    for y in range(-1, 3):
                        if boolean(condition, {'x': x, 'y': y}) == truth:
                            self.assertIsNotNone(result)
                            self.assertTrue(result['x'].contains(x))
                            self.assertTrue(result['y'].contains(y))

    def test_false_assumption_and_assertion_distinct(self):
        blocked = analyze([('assume', False), ('assert', False)])
        failed = analyze([('assert', False)])
        self.assertIsNone(blocked.states[0])
        self.assertFalse(blocked.warnings)
        self.assertTrue(failed.warnings)

    def test_bottom_and_empty_program(self):
        self.assertIsNone(filter_env(('<', 'x', 0), None))
        result = analyze([])
        self.assertEqual(result.status, 'converged')
        self.assertEqual(result.states[0], {})

    def test_budget_is_explicit(self):
        result = analyze(counter(1000), update_limit=1)
        self.assertEqual(result.status, 'budget')

    def test_nested_loop_precision_depends_on_thresholds(self):
        program = [('assign', 'i', 0),
                   ('while', ('<', 'i', 3), [
                       ('assign', 'j', 0),
                       ('while', ('<', 'j', 2), [('assign', 'j', ('+', 'j', 1))]),
                       ('assign', 'i', ('+', 'i', 1))]),
                   ('assert', ('==', 'i', 3))]
        plain = analyze(program, narrowing_rounds=25)
        result = analyze(program, narrowing_rounds=25, thresholds=(0, 2, 3))
        self.assertEqual(execute(program, {}).status, 'done')
        self.assertEqual(plain.status, 'converged')
        # Widening i at the inner header creates a circularly supported bound.
        # Basic narrowing cannot recover it; fixed thresholds retain it.
        self.assertTrue(plain.warnings)
        self.assertEqual(result.status, 'converged')
        self.assertFalse(result.warnings)
        self.assertEqual(len(result.graph.headers), 2)

    def test_unreachable_unsupported_arithmetic_rejected(self):
        with self.assertRaises(ValueError):
            compile_program([('if', False, [('assign', 'x', ('/', 1, 0))], [])])

    def test_concrete_exit_membership(self):
        program = [('if', ('<', 'x', 0), [('assign', 'y', ('-', 0, 'x'))],
                     [('assign', 'y', ('+', 'x', 1))])]
        result = analyze(program, initial={'x': Interval(-5, 5)})
        for x in range(-5, 6):
            concrete = execute(program, {'x': x})
            self.assertTrue(result.states[0]['y'].contains(concrete.store['y']))


if __name__ == '__main__':
    unittest.main()
