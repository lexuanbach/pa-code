import itertools
import unittest
from examples.optimization import optimize, compare, example, optimize_stages, compare_stages
from examples.pebble import execute


class OptimizationTests(unittest.TestCase):
    def assert_matches(self, program, outputs, stores, inputs=((),)):
        stages = optimize_stages(program, outputs)
        target = stages.optimized
        for store in stores:
            for tape in inputs:
                result = compare(program, target, outputs, store, tape)
                self.assertEqual(result.status, 'match', (program, target, store, tape))
                boundaries = compare_stages(program, stages.simplified, target, outputs, store, tape)
                self.assertTrue(all(r.status == 'match' for _, r in boundaries.boundaries))
                # The structured interpreter is an independent execution path.
                old, middle, new = (execute(p, store, tape) for p in (program, stages.simplified, target))
                self.assertEqual(old.status, middle.status)
                self.assertEqual(old.status, new.status)
                if old.status == 'done':
                    self.assertEqual([old.store[x] for x in outputs], [middle.store[x] for x in outputs])
                    self.assertEqual([old.store[x] for x in outputs], [new.store[x] for x in outputs])
        return target

    def test_diagnostic_localizes_wrong_read_deletion_at_either_boundary(self):
        source = [('input', 'unused'), ('input', 'x'), ('assert', ('==', 'x', 9))]
        stages = optimize_stages(source, [])
        initial = {'unused': 0, 'x': 0}
        for faulty_first in (False, True):
            middle = stages.simplified[1:] if faulty_first else stages.simplified
            final = stages.optimized[1:]
            result = compare_stages(source, middle, final, [], initial, (2, 9))
            expected = 'simplification' if faulty_first else 'dead-assignment elimination'
            self.assertEqual(result.first_mismatch, expected)
            mismatch = dict(result.boundaries)[expected]
            self.assertEqual(mismatch.source.inputs, (2, 9))
            self.assertEqual(mismatch.target.inputs, (2,))
            self.assertEqual((mismatch.source.status, mismatch.target.status), ('done', 'error'))

    def test_exhaustion_remains_inconclusive_at_each_pass_boundary(self):
        for source, initial, tape, budget in [
            ([('input', 'x')], {'x': 0}, (), 10),
            ([('while', True, [('assign', 'dead', 1)])], {'dead': 0}, (), 3)]:
            stages = optimize_stages(source, [])
            result = compare_stages(source, stages.simplified, stages.optimized, [], initial, tape, budget)
            self.assertEqual([r.status for _, r in result.boundaries], ['inconclusive', 'inconclusive'])
            self.assertIsNone(result.first_mismatch)

    def test_example_preserves_outputs_and_reduces_work(self):
        program = example()
        initial = {'x': 0, 'scale': 0, 'waste': 0, 'y': 0, 'out': 0}
        target = self.assert_matches(program, ['out'], [initial], [(x,) for x in range(-5, 6)])
        self.assertFalse(any(c[0] == 'if' or c[:2] == ('assign', 'waste') for c in target))
        for x in (-2, 0, 5):
            result = compare(program, target, ['out'], initial, [x])
            self.assertEqual(result.target.store['out'], 3 * x + 1)
            self.assertEqual((len(result.source.events), len(result.target.events)), (7, 4))

    def test_declared_outputs_control_which_stores_matter(self):
        program = [('assign', 'x', 7), ('assign', 'temporary', 99)]
        initial = {'x': -1, 'temporary': 0}
        target = self.assert_matches(program, ['x'], [initial])
        result = compare(program, target, ['x'], initial)
        self.assertNotEqual(result.source.store['temporary'], result.target.store['temporary'])
        self.assertEqual(compare(program, target, ['x', 'temporary'], initial).status, 'mismatch')
        self.assert_matches(program, ['x', 'temporary'], [initial])

    def test_dead_input_is_preserved_and_deleting_it_changes_the_witness(self):
        program = [('input', 'unused'), ('input', 'x'), ('assert', ('==', 'x', 9))]
        initial = {'unused': 0, 'x': 0}
        target = self.assert_matches(program, [], [initial], [(2, 9), (9, 2)])
        self.assertEqual(sum(c[0] == 'input' for c in target), 2)
        result = compare(program, program[1:], [], initial, [2, 9])
        self.assertEqual(result.status, 'mismatch')
        self.assertEqual((result.source.status, result.target.status), ('done', 'error'))
        self.assertEqual(result.source.inputs, (2, 9))
        self.assertEqual(result.target.inputs, (2,))

    def test_error_and_blocking_outcomes_are_not_discarded(self):
        for program in [[('assign', 'dead', 1), ('assert', False), ('assume', False)],
                        [('assume', False), ('assert', False)]]:
            self.assert_matches(program, [], [{'dead': 0}])
        self.assertEqual(compare([('assert', False)], [('assume', False)], [], {}).status, 'mismatch')

    def test_branch_join_keeps_only_agreeing_constants(self):
        base = [('if', ('==', 'x', 0), [('assign', 'k', 1)], [('assign', 'k', 2)]),
                ('assign', 'out', 'k')]
        stores = [{'x': x, 'k': 0, 'out': 0} for x in (-1, 0, 1)]
        target = self.assert_matches(base, ['out'], stores)
        self.assertTrue(any(c[0] == 'if' for c in target))
        same = [('if', ('==', 'x', 0), [('assign', 'k', 1)], [('assign', 'k', 1)]),
                ('assign', 'out', 'k')]
        target = self.assert_matches(same, ['out'], stores)
        self.assertEqual(target, [('assign', 'out', 1)])

    def test_initially_true_loop_guard_is_not_frozen(self):
        program = [('assign', 'i', 0), ('assign', 'n', 3),
                   ('while', ('<', 'i', 'n'), [('assign', 'i', ('+', 'i', 1))]),
                   ('assert', ('==', 'i', 'n'))]
        target = self.assert_matches(program, ['i'], [{'i': 7, 'n': -1}])
        loops = [c for c in target if c[0] == 'while']
        self.assertEqual(len(loops), 1)
        self.assertEqual(loops[0][1], ('<', 'i', 3))

    def test_loop_kills_changed_constants_for_body_and_exit(self):
        program = [('assign', 'x', 7), ('while', ('<', 0, 'n'),
                   [('assign', 'x', 9), ('assign', 'n', ('-', 'n', 1))]),
                   ('assign', 'out', 'x')]
        self.assert_matches(program, ['out'], [{'n': n, 'x': 0, 'out': 0} for n in (0, 1, 3)])

    def test_initially_false_loop_has_no_input_or_error(self):
        program = [('assign', 'i', 5), ('while', ('<', 'i', 0),
                   [('input', 'x'), ('assert', False)]), ('assign', 'out', 'i')]
        target = self.assert_matches(program, ['out'], [{'i': 0, 'x': 0, 'out': 0}])
        self.assertEqual(target, [('assign', 'out', 5)])

    def test_loop_liveness_reaches_dependencies_across_iterations(self):
        program = [('assign', 'i', 0), ('assign', 'a', 0), ('assign', 'b', 1),
                   ('while', ('<', 'i', 'n'), [('assign', 'a', 'b'),
                    ('assign', 'b', ('+', 'b', 1)), ('assign', 'dead', 12),
                    ('assign', 'i', ('+', 'i', 1))]), ('assign', 'out', 'a')]
        stores = [{'i': 0, 'a': 0, 'b': 0, 'dead': 0, 'out': 0, 'n': n} for n in range(5)]
        self.assert_matches(program, ['out'], stores)

    def test_nested_loops_preserve_inner_progress_and_outer_result(self):
        program = [('assign', 'i', 0), ('assign', 'total', 0),
                   ('while', ('<', 'i', 'n'), [('assign', 'j', 0),
                    ('while', ('<', 'j', 2), [('assign', 'total', ('+', 'total', 'i')),
                     ('assign', 'j', ('+', 'j', 1))]), ('assign', 'i', ('+', 'i', 1))])]
        stores = [{'i': 0, 'j': 0, 'total': 0, 'n': n} for n in range(4)]
        self.assert_matches(program, ['total'], stores)

    def test_dead_loop_body_does_not_remove_divergence(self):
        program = [('while', True, [('assign', 'dead', 1)])]
        target = optimize(program, [])
        self.assertEqual(target, [('while', True, [])])
        self.assertEqual(compare(program, target, [], {'dead': 0}, max_steps=10).status, 'inconclusive')
        self.assertEqual(compare(program, [], [], {'dead': 0}, max_steps=10).status, 'inconclusive')

    def test_input_invalidates_a_constant_fact(self):
        program = [('assign', 'x', 3), ('input', 'x'), ('assign', 'out', ('+', 'x', 1))]
        self.assert_matches(program, ['out'], [{'x': 0, 'out': 0}], [(x,) for x in (-3, 0, 3, 10)])

    def test_algebraic_identities_are_exact_for_unbounded_integers(self):
        program = [('assign', 'out', ('+', ('*', 0, ('*', 'x', 'x')), ('-', 'x', 'x')))]
        target = self.assert_matches(program, ['out'], [{'x': x, 'out': -1} for x in (-10**100, 0, 10**100)])
        self.assertEqual(target, [('assign', 'out', 0)])

    def test_validation_precedes_dead_code_simplification(self):
        bad = [('assign', 'unused', ('*', 0, ('/', 1, 0)))]
        with self.assertRaises(ValueError): optimize(bad, [])
        with self.assertRaises(ValueError): optimize([('if', False, [('mystery',)], [])], [])
        with self.assertRaises(ValueError): optimize([], [''])

    def test_bounded_or_input_incomplete_runs_are_not_certified(self):
        self.assertEqual(compare([('input', 'x')], [('input', 'x')], [], {'x': 0}).status, 'inconclusive')
        source = [('assign', 'dead', 0)] * 5 + [('assign', 'out', 1)]
        target = optimize(source, ['out'])
        result = compare(source, target, ['out'], {'dead': 0, 'out': 0}, max_steps=2)
        self.assertEqual((result.source.status, result.target.status), ('fuel', 'done'))
        self.assertEqual(result.status, 'inconclusive')
        self.assertEqual(compare(source, target, ['out'], {'dead': 0, 'out': 0}, max_steps=20).status, 'match')

    def test_small_program_family_agrees_on_selected_outputs(self):
        # Cross control choices with data dependencies and input resets.
        for left, right, op in itertools.product(('x', 2), ('x', 3), ('+', '-', '*')):
            program = [('assign', 'k', 2), ('input', 'x'),
                       ('if', ('<', 'x', 0), [('assign', 'a', (op, left, right))],
                        [('assign', 'a', ('+', 'x', 'k'))]),
                       ('assign', 'junk', ('*', 'a', 'x')), ('assign', 'out', ('+', 'a', 1))]
            self.assert_matches(program, ['out'], [{'k': 0, 'x': 0, 'a': 0, 'junk': 0, 'out': 0}],
                                [(x,) for x in range(-2, 3)])
