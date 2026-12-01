import unittest
try:
    import z3
except ImportError:
    z3 = None
if z3 is not None:
    from examples.symbolic import explore, Query, branch_example, counter_example
    from examples.pebble import execute


@unittest.skipIf(z3 is None, 'install requirements-examples.txt for solver laboratories')
class SymbolicTests(unittest.TestCase):
    def test_wrong_assertion_replay_is_unresolved(self):
        from examples.dynamic import trace
        from examples.interval_analyzer import compile_program
        program = [('if', ('<', 'x', 0), [('assert', False)], [('assert', False)])]
        correct = explore(program)
        self.assertEqual(len({w.error_node for w in correct.failures}), 2)
        # Deliberately dishonest adapter: ignores every requested path predicate.
        solver = z3.Solver()
        solver.check()
        broken = explore(program, query_fn=lambda _: Query('sat', solver.model()))
        self.assertFalse(broken.complete)
        self.assertEqual(len(broken.failures), 1)
        self.assertEqual(len(broken.unresolved), 1)
        self.assertIn('replay mismatch', broken.unresolved[0].reason)
        witness, = broken.failures
        replay = trace(program, witness.initial, witness.inputs)
        self.assertIn(witness.error_node, replay.visited)
        self.assertEqual(tuple((e.node, e.truth) for e in replay.events), witness.trace)
        self.assertEqual(compile_program(program).nodes[witness.error_node].kind, 'error')
        self.assertNotEqual(witness.error_node, broken.unresolved[0].node)

    def test_wrong_path_to_same_assertion_is_unresolved(self):
        program = [('if', ('<', 'x', 0), [('skip',)], [('skip',)]), ('assert', False)]
        solver = z3.Solver()
        solver.check()
        report = explore(program, query_fn=lambda _: Query('sat', solver.model()))
        self.assertEqual(len(report.failures), 1)
        self.assertEqual(len(report.unresolved), 1)
        self.assertEqual(report.failures[0].error_node, report.unresolved[0].node)
        self.assertFalse(report.safe)

    def test_branch_failure_replays_and_safe_restriction_completes(self):
        result = explore(branch_example())
        self.assertTrue(result.complete)
        self.assertFalse(result.safe)
        self.assertEqual(len(result.failures), 1)
        witness, = result.failures
        self.assertLessEqual(witness.inputs[0], -3)
        self.assertEqual(execute(branch_example(), witness.initial, witness.inputs).status, 'error')
        safe = explore(branch_example(True))
        self.assertTrue(safe.safe)
        self.assertEqual(safe.normal_paths, 2)

    def test_independent_inputs_and_overwritten_history(self):
        program = [('input', 'a'), ('input', 'b'), ('assert', ('==', 'a', 'b'))]
        result = explore(program)
        self.assertTrue(result.complete)
        witness, = result.failures
        self.assertEqual(len(witness.inputs), 2)
        self.assertNotEqual(*witness.inputs)
        overwritten = [('input', 'a'), ('input', 'a'), ('assert', ('==', 'a', 0))]
        failure, = explore(overwritten).failures
        self.assertEqual(len(failure.inputs), 2)
        self.assertNotEqual(failure.inputs[1], 0)
        self.assertEqual(execute(overwritten, failure.initial, failure.inputs).status, 'error')

    def test_old_store_substitution_and_initial_values(self):
        program = [('assign', 'x', ('+', 'x', 'y')),
                   ('assign', 'y', ('-', 'x', 'y')),
                   ('assert', ('==', 'y', 4))]
        self.assertTrue(explore(program, initial={'x': 4}).safe)
        result = explore([('assert', ('==', 'a', 'b'))])
        self.assertTrue(result.failures)  # Initial variables are independent too.

    def test_loop_bound_and_failing_increment(self):
        unbounded = explore(counter_example(), max_steps=15)
        self.assertFalse(unbounded.complete)
        self.assertFalse(unbounded.safe)
        self.assertFalse(unbounded.failures)
        self.assertTrue(any(u.reason == 'step budget' for u in unbounded.unresolved))
        bounded = explore(counter_example(3), max_steps=20)
        self.assertTrue(bounded.safe)
        self.assertEqual(bounded.normal_paths, 4)
        buggy = explore(counter_example(3, 2), max_steps=20)
        self.assertTrue(buggy.complete)
        self.assertTrue(buggy.failures)
        self.assertTrue(all(w.replay_status == 'error' for w in buggy.failures))

    def test_unknown_and_state_budget_never_prove_safety(self):
        unknown = explore([('assert', True)], query_fn=lambda _: Query('unknown', reason='forced'))
        self.assertFalse(unknown.complete)
        self.assertFalse(unknown.safe)
        self.assertIn('unknown', unknown.unresolved[0].reason)
        budget = explore([('assert', True)], max_states=0)
        self.assertFalse(budget.safe)
        self.assertEqual(budget.processed, 0)
        self.assertEqual(budget.unresolved[0].reason, 'state budget')

    def test_assumptions_block_but_assertions_fail(self):
        self.assertTrue(explore([('assume', False), ('assert', False)]).safe)
        failure = explore([('assert', False)])
        self.assertFalse(failure.safe)
        self.assertEqual(len(failure.failures), 1)
        self.assertEqual(failure.normal_paths, 0)

    def test_branch_specific_input_sequences(self):
        program = [('input', 'choice'), ('if', ('==', 'choice', 0),
                    [('input', 'x')], [('input', 'unused'), ('input', 'x')]),
                   ('assert', ('==', 'x', 0))]
        result = explore(program)
        self.assertTrue(result.complete)
        self.assertEqual(sorted(len(w.inputs) for w in result.failures), [2, 3])
        for w in result.failures:
            self.assertEqual(execute(program, w.initial, w.inputs).status, 'error')

    def test_false_branch_not_constrained_by_sibling(self):
        program = [('if', ('<', 'x', 0), [('assert', ('<', 'x', 0))], [('assert', False)])]
        result = explore(program)
        self.assertTrue(result.complete)
        self.assertEqual(len(result.failures), 1)
        self.assertGreaterEqual(result.failures[0].initial['x'], 0)

    def test_unsupported_dead_syntax_is_rejected(self):
        with self.assertRaises(ValueError):
            explore([('if', False, [('assign', 'x', ('/', 1, 0))], [])])
        with self.assertRaises(ValueError):
            explore([('assert', True)], initial={'missing': 1})


if __name__ == '__main__':
    unittest.main()
